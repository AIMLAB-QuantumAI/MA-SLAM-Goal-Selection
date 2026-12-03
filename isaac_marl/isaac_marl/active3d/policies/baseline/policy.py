"""OWNER: PILOT — non-learned revenue-heuristic baseline (the RRT-band reference floor).

This policy is a **thin wrapper** over the audited project-owned ``goal_assignment`` algorithms; it
reimplements none of them. Given the frozen C1 ``Decision3DSnapshot`` it:

1. projects the snapshot to the vendor feature layout the heuristic expects
   (``pair_features[..., :6]``, ``candidate_features[..., :4]`` — the first indices map 1:1 to the
   vendor features per C1 §"Relationship to the vendor CandidateDecisionSnapshot"),
2. computes the canonical revenue utility ``3·info_gain − 1·path_cost``
   (:func:`goal_assignment.heuristic_utility.compute_revenue_heuristic_utilities`),
3. assembles the frozen ``(E, R, K + R)`` matching problem incl. per-robot private-IDLE columns
   (:func:`goal_assignment.matching_problem.assemble_matching_problem`),
4. solves it with **greedy sequential** (``strategy="greedy_sequential"`` — the RRT-band reference,
   vendor ``assigner.py`` family) or **exact max-weight matching** (``strategy="exact"``), and
5. decodes the matching columns to external actions in ``[0, K]`` (``K`` = IDLE)
   (:func:`goal_assignment.matching_problem.decode_matching_columns`), which also fail-closed
   validates injectivity / range / private-IDLE ownership / edge validity.

Because each robot's private-IDLE column ``K + r`` is always valid, every robot always has at least
one valid edge, so both matchers are always feasible and ``invalid_selection == 0`` by construction.

**path_cost clamp.** C1's ``pair_features[..., 2]`` (path_cost) is only guaranteed non-negative and
may exceed 1 when a path is longer than ``D_NORM = 18 m``; the heuristic input contract requires
``path_cost ∈ [0, 1]``. The baseline therefore clamps path_cost into ``[0, 1]`` **for the heuristic
input only** — it never mutates the snapshot, and this matches the vendor's own normalisation of
path cost into ``[0, 1]`` (C1 normalisation note).

**Callable convention (pending ENVOY rollout core).** A policy is a callable
``policy(snapshot) -> LongTensor`` of shape ``(B, R)``, dtype int64, values in ``[0, K]``, on the
snapshot's device — i.e. exactly the ``external_actions`` that ``ActiveExploration3DEnv.step``
consumes (C2). ``active3d/envs/rollout_core.py`` does not exist yet (SYNC-3); when it lands this
convention must be reconciled with it (see BLOCKERS).
"""

from __future__ import annotations

from dataclasses import dataclass

import torch

from ...contracts import IDLE_ACTION, K, R, Decision3DSnapshot
from ....goal_assignment.exact_matching import solve_exact_max_weight_matching
from ....goal_assignment.greedy_sequential import solve_greedy_sequential_matching
from ....goal_assignment.heuristic_utility import (
    PATH_COST_INDEX,
    RevenueHeuristicConfig,
    compute_revenue_heuristic_utilities,
)
from ....goal_assignment.matching_problem import (
    assemble_matching_problem,
    decode_matching_columns,
)

# Number of vendor-layout features the heuristic consumes (front slice of the C1 superset).
_VENDOR_PAIR_FEATURES = 6
_VENDOR_CANDIDATE_FEATURES = 4

STRATEGIES: tuple[str, ...] = ("greedy_sequential", "exact")


class HeuristicBaselineError(Exception):
    """Raised when the baseline configuration or input is invalid."""


@dataclass(frozen=True)
class HeuristicBaselineConfig:
    """Deterministic configuration for the revenue-heuristic baseline.

    ``strategy`` selects the reused assigner; ``greedy_sequential`` is the RRT-band reference.
    Weights are the canonical revenue heuristic (gain 3.0, cost 1.0, idle 0.0). ``robot_order`` is
    the greedy processing order; ``None`` means the identity order ``(0, 1, ..., R-1)`` (ignored by
    the exact strategy, which is order-independent).
    """

    strategy: str = "greedy_sequential"
    information_gain_weight: float = 3.0
    path_cost_weight: float = 1.0
    idle_utility: float = 0.0
    robot_order: tuple[int, ...] | None = None

    def __post_init__(self) -> None:
        if self.strategy not in STRATEGIES:
            raise HeuristicBaselineError(
                f"strategy must be one of {STRATEGIES}; received {self.strategy!r}"
            )
        if self.robot_order is not None:
            if not isinstance(self.robot_order, tuple):
                raise HeuristicBaselineError(
                    "robot_order must be a tuple of robot indices or None; "
                    f"received {type(self.robot_order).__name__}"
                )
            if any(
                isinstance(value, bool) or not isinstance(value, int)
                for value in self.robot_order
            ):
                raise HeuristicBaselineError(
                    f"robot_order entries must be integers; received {self.robot_order!r}"
                )
        # The remaining weight domains are validated by RevenueHeuristicConfig on use.

    def revenue_config(self) -> RevenueHeuristicConfig:
        """Return the reused revenue-heuristic config (validates the weight domains)."""

        return RevenueHeuristicConfig(
            information_gain_weight=self.information_gain_weight,
            path_cost_weight=self.path_cost_weight,
            idle_utility=self.idle_utility,
        )


@dataclass(frozen=True)
class BaselineDecision:
    """One batched baseline decision plus the diagnostics telemetry needs.

    ``external_actions`` is the C2 action tensor ``(B, R)`` int64 in ``[0, K]``.
    ``selected_matching_columns`` is the ``(B, R)`` int64 matching-column selection (candidate
    columns ``< K`` or private-IDLE columns ``K + r``). ``idle_mask`` marks robots that took IDLE.
    ``candidate_utilities``/``idle_utilities`` are the revenue utilities that drove the match.
    """

    external_actions: torch.Tensor
    selected_matching_columns: torch.Tensor
    idle_mask: torch.Tensor
    candidate_utilities: torch.Tensor
    idle_utilities: torch.Tensor
    strategy: str

    @property
    def batch_size(self) -> int:
        return int(self.external_actions.shape[0])

    @property
    def robot_count(self) -> int:
        return int(self.external_actions.shape[1])

    @property
    def idle_count_per_env(self) -> torch.Tensor:
        """Number of robots that selected IDLE, per environment ``(B,)`` int64."""

        return self.idle_mask.sum(dim=1).to(torch.int64)

    @property
    def invalid_selection_count(self) -> int:
        """Always 0 — ``decode_matching_columns`` fail-closed validates every selected edge."""

        return 0


class HeuristicBaselinePolicy:
    """Callable revenue-heuristic assigner over ``Decision3DSnapshot`` (C1).

    Stateless and deterministic: no parameters, no RNG. Greedy uses ``argmax`` (smallest-column tie
    break); exact uses subset DP. ``__call__`` returns just the external actions so the object plugs
    into a rollout core as ``policy(snapshot) -> (B, R) int64``; use :meth:`decide` for telemetry.
    """

    def __init__(self, config: HeuristicBaselineConfig | None = None) -> None:
        self.config = config if config is not None else HeuristicBaselineConfig()
        if not isinstance(self.config, HeuristicBaselineConfig):
            raise HeuristicBaselineError(
                "config must be a HeuristicBaselineConfig or None; "
                f"received {type(self.config).__name__}"
            )
        # Validate weight domains eagerly (constructs the reused config once).
        self._revenue_config = self.config.revenue_config()

    # -- internal helpers --------------------------------------------------- #
    @staticmethod
    def _require_snapshot(snapshot: object) -> Decision3DSnapshot:
        for name in ("pair_features", "candidate_features", "candidate_valid_mask"):
            tensor = getattr(snapshot, name, None)
            if not isinstance(tensor, torch.Tensor):
                raise HeuristicBaselineError(
                    f"snapshot.{name} must be a torch.Tensor; got {type(tensor).__name__}"
                )
        pair = snapshot.pair_features
        if pair.ndim != 4 or pair.shape[-1] < _VENDOR_PAIR_FEATURES:
            raise HeuristicBaselineError(
                "snapshot.pair_features must be (B, R, K, >=6); "
                f"got shape {tuple(pair.shape)}"
            )
        cand = snapshot.candidate_features
        if cand.ndim != 3 or cand.shape[-1] < _VENDOR_CANDIDATE_FEATURES:
            raise HeuristicBaselineError(
                "snapshot.candidate_features must be (B, K, >=4); "
                f"got shape {tuple(cand.shape)}"
            )
        return snapshot  # type: ignore[return-value]

    def _robot_order(self, robots: int) -> tuple[int, ...]:
        order = self.config.robot_order
        if order is None:
            return tuple(range(robots))
        if len(order) != robots:
            raise HeuristicBaselineError(
                f"robot_order length {len(order)} != robot count {robots}"
            )
        return order

    # -- public API --------------------------------------------------------- #
    def decide(self, snapshot: Decision3DSnapshot) -> BaselineDecision:
        """Return the full batched decision (actions + telemetry diagnostics)."""

        snapshot = self._require_snapshot(snapshot)
        robots = int(snapshot.pair_features.shape[1])

        # 1) project C1 superset -> vendor heuristic layout; clamp path_cost into [0, 1].
        pair6 = snapshot.pair_features[..., :_VENDOR_PAIR_FEATURES].clone()
        pair6[..., PATH_COST_INDEX].clamp_(0.0, 1.0)
        cand4 = snapshot.candidate_features[..., :_VENDOR_CANDIDATE_FEATURES]

        # 2) canonical revenue utilities (reused, unchanged).
        utilities = compute_revenue_heuristic_utilities(
            pair6, cand4, config=self._revenue_config
        )

        # 3) assemble the frozen (E, R, K + R) problem with private-IDLE columns (reused).
        problem = assemble_matching_problem(
            utilities.candidate_utilities,
            utilities.idle_utilities,
            snapshot.candidate_valid_mask,
        )

        # 4) solve with the configured reused assigner.
        if self.config.strategy == "exact":
            result = solve_exact_max_weight_matching(problem.utilities, problem.valid_mask)
            selected_columns = result.selected_columns
        else:  # "greedy_sequential"
            result = solve_greedy_sequential_matching(
                problem.utilities,
                problem.valid_mask,
                robot_order=self._robot_order(robots),
            )
            selected_columns = result.selected_columns

        # 5) decode to external actions (reused; also fail-closed validates the selection).
        decoded = decode_matching_columns(problem, selected_columns)

        return BaselineDecision(
            external_actions=decoded.actions,
            selected_matching_columns=selected_columns,
            idle_mask=decoded.idle_mask,
            candidate_utilities=utilities.candidate_utilities,
            idle_utilities=utilities.idle_utilities,
            strategy=self.config.strategy,
        )

    def select_actions(self, snapshot: Decision3DSnapshot) -> torch.Tensor:
        """Return only the ``(B, R)`` int64 external actions in ``[0, K]`` (rollout convention)."""

        return self.decide(snapshot).external_actions

    def __call__(self, snapshot: Decision3DSnapshot) -> torch.Tensor:
        return self.select_actions(snapshot)


__all__ = [
    "BaselineDecision",
    "HeuristicBaselineConfig",
    "HeuristicBaselineError",
    "HeuristicBaselinePolicy",
    "IDLE_ACTION",
    "K",
    "R",
    "STRATEGIES",
]
