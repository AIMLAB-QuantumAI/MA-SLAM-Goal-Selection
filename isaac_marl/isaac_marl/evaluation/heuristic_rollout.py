"""Bounded closed-loop orchestration for the canonical revenue heuristic."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import random
import time

import numpy as np
import torch

from ..goal_assignment.heuristic_utility import (
    RevenueHeuristicConfig,
    compute_revenue_heuristic_utilities,
)
from ..goal_assignment.matching_problem import (
    assemble_matching_problem,
    decode_matching_columns,
)
from ..integrations.rrt_marl_vendor import runtime_reset as _runtime_reset
from ..integrations.rrt_marl_vendor.runtime_reset import VendorResetConfig
from ..integrations.rrt_marl_vendor.runtime_session import (
    VendorSessionMetadata,
    open_vendor_environment_session,
)
from .assignment_strategy import (
    AssignmentStrategyConfig,
    AssignmentStrategyKind,
    fingerprint_candidate_decision_snapshot,
    solve_paired_assignment,
)


class HeuristicRolloutError(Exception):
    """Base class for public bounded-rollout failures."""


class HeuristicRolloutConfigError(HeuristicRolloutError):
    """Raised when the rollout protocol configuration is invalid."""


class HeuristicRolloutContractError(HeuristicRolloutError):
    """Raised when orchestration invariants fail before external execution."""


class HeuristicRolloutExecutionError(HeuristicRolloutError):
    """Raised when scoped process state cannot be restored exactly."""


@dataclass(frozen=True)
class HeuristicRolloutConfig:
    """Explicit bounded protocol for one environment episode."""

    reset_config: VendorResetConfig
    heuristic_config: RevenueHeuristicConfig
    seed: int
    maximum_decisions: int
    experiment_id: str = "SYNTHETIC"

    def __post_init__(self) -> None:
        if not isinstance(self.reset_config, VendorResetConfig):
            raise HeuristicRolloutConfigError(
                "reset_config must be a VendorResetConfig; received "
                f"{type(self.reset_config).__name__}"
            )
        if self.reset_config.num_envs != 1:
            raise HeuristicRolloutConfigError(
                "reset_config.num_envs must equal 1 for a bounded episode; "
                f"received {self.reset_config.num_envs!r}"
            )
        try:
            _runtime_reset._validate_config(self.reset_config)
        except Exception as exc:
            raise HeuristicRolloutConfigError(
                "reset_config failed the existing vendor runtime contract"
            ) from exc
        if not isinstance(self.heuristic_config, RevenueHeuristicConfig):
            raise HeuristicRolloutConfigError(
                "heuristic_config must be a RevenueHeuristicConfig; received "
                f"{type(self.heuristic_config).__name__}"
            )
        try:
            self.heuristic_config.__post_init__()
        except Exception as exc:
            raise HeuristicRolloutConfigError(
                "heuristic_config failed the TASK-009 parameter contract"
            ) from exc
        if isinstance(self.seed, bool) or not isinstance(self.seed, int):
            raise HeuristicRolloutConfigError(
                f"seed must be an integer excluding bool; received {self.seed!r}"
            )
        if not 0 <= self.seed < 2**63:
            raise HeuristicRolloutConfigError(
                f"seed must lie in [0, 2**63); received {self.seed}"
            )
        if isinstance(self.maximum_decisions, bool) or not isinstance(
            self.maximum_decisions, int
        ):
            raise HeuristicRolloutConfigError(
                "maximum_decisions must be an integer excluding bool; received "
                f"{self.maximum_decisions!r}"
            )
        if not 1 <= self.maximum_decisions <= 60:
            raise HeuristicRolloutConfigError(
                "maximum_decisions must lie in [1, 60]; received "
                f"{self.maximum_decisions}"
            )
        if not isinstance(self.experiment_id, str) or not self.experiment_id.strip():
            raise HeuristicRolloutConfigError(
                "experiment_id must be a non-empty string; received "
                f"{self.experiment_id!r}"
            )


@dataclass(frozen=True)
class HeuristicRolloutStepRecord:
    """Tensor-free metrics for one consumed external decision."""

    step_index: int
    consumed_decision_id: int
    next_decision_id: int
    selected_matching_columns: tuple[int, ...]
    decoded_external_actions: tuple[int, ...]
    decoded_idle_mask: tuple[bool, ...]
    real_selection_count: int
    idle_selection_count: int
    all_idle: bool
    valid_candidate_edge_count: int
    candidate_slot_count: int
    robots_with_valid_candidate: int
    idle_with_valid_candidate_count: int
    valid_candidate_utility_minimum: float | None
    valid_candidate_utility_maximum: float | None
    valid_candidate_utility_mean: float | None
    matching_total_utility: float
    independent_unconstrained_utility: float
    exclusivity_cost: float
    candidate_idle_tie_count: int
    multiple_best_candidate_tie_count: int
    selected_on_tie_count: int
    independent_duplicate_robot_excess: int
    independent_duplicate_exists: bool
    matching_differs_from_independent: bool
    reward_per_robot: tuple[float, ...]
    team_reward: float
    coverage: float
    delta_area: float
    distance_per_robot: tuple[float, ...]
    team_distance: float
    collision_mask: tuple[bool, ...]
    collision_robot_event_count: int
    frontiers_exist: bool
    terminated: bool
    truncated: bool
    auto_reset: bool
    scoring_latency_seconds: float
    assembly_latency_seconds: float
    solver_latency_seconds: float
    decode_latency_seconds: float
    external_step_latency_seconds: float
    total_decision_latency_seconds: float


@dataclass(frozen=True)
class HeuristicRolloutSummary:
    """Tensor-free aggregate for one bounded episode."""

    experiment_id: str
    seed: int
    decisions_executed: int
    end_reason: str
    episode_success: bool
    episode_truncated: bool
    final_transition_coverage: float
    maximum_transition_coverage: float
    first_decision_reaching_0_80: int | None
    first_decision_reaching_0_90: int | None
    first_decision_reaching_0_95: int | None
    total_delta_area: float
    cumulative_team_return: float
    per_robot_return: tuple[float, ...]
    total_distance: float
    per_robot_distance: tuple[float, ...]
    collision_robot_events: int
    collision_rounds: int
    real_selections: int
    idle_selections: int
    idle_fraction: float
    all_idle_rounds: int
    idle_with_valid_candidate_count: int
    mean_valid_edge_count: float
    mean_candidate_slot_count: float
    candidate_idle_tie_robot_decisions: int
    multiple_best_candidate_tie_robot_decisions: int
    selected_on_tie_robot_decisions: int
    independent_duplicate_pressure_rounds: int
    independent_duplicate_robot_excess: int
    cumulative_exact_matching_utility: float
    cumulative_exclusivity_cost: float
    wall_clock_open_seconds: float
    wall_clock_decision_seconds: float
    wall_clock_close_seconds: float
    wall_clock_total_seconds: float
    simulated_time_available: bool
    trajectory_fingerprint: str


@dataclass(frozen=True)
class HeuristicRolloutResult:
    """Immutable, tensor-free result retained after session cleanup."""

    steps: tuple[HeuristicRolloutStepRecord, ...]
    summary: HeuristicRolloutSummary
    module_origins: tuple[tuple[str, str], ...]
    source_observation_device: str
    terminal_next_snapshot_was_post_auto_reset: bool
    rng_states_restored: bool


@dataclass(frozen=True)
class StrategyNeutralHeuristicRolloutConfig:
    """One rollout protocol plus one explicit assignment strategy."""

    rollout_config: HeuristicRolloutConfig
    assignment_config: AssignmentStrategyConfig

    def __post_init__(self) -> None:
        if not isinstance(self.rollout_config, HeuristicRolloutConfig):
            raise HeuristicRolloutConfigError(
                "rollout_config must be a HeuristicRolloutConfig; received "
                f"{type(self.rollout_config).__name__}"
            )
        self.rollout_config.__post_init__()
        if not isinstance(self.assignment_config, AssignmentStrategyConfig):
            raise HeuristicRolloutConfigError(
                "assignment_config must be an AssignmentStrategyConfig; received "
                f"{type(self.assignment_config).__name__}"
            )
        try:
            self.assignment_config.__post_init__()
        except Exception as exc:
            raise HeuristicRolloutConfigError(
                "assignment_config failed the TASK-012 strategy contract"
            ) from exc
        robot_count = self.rollout_config.reset_config.expected_robot_count
        expected_order = tuple(range(robot_count))
        if (
            len(self.assignment_config.greedy_robot_order) != robot_count
            or tuple(sorted(self.assignment_config.greedy_robot_order))
            != expected_order
        ):
            raise HeuristicRolloutConfigError(
                "assignment_config.greedy_robot_order must be an exact permutation "
                f"of {expected_order}; received "
                f"{self.assignment_config.greedy_robot_order}"
            )


@dataclass(frozen=True)
class StrategyNeutralRolloutStepRecord:
    """Tensor-free executed transition plus paired assignment evidence."""

    legacy_step: HeuristicRolloutStepRecord
    executed_strategy: str
    greedy_robot_order: tuple[int, ...]
    exact_selected_matching_columns: tuple[int, ...]
    greedy_selected_matching_columns: tuple[int, ...]
    exact_total_utility: float
    greedy_total_utility: float
    exact_minus_greedy_utility: float
    exact_greedy_assignment_difference_count: int
    exact_greedy_assignments_differ: bool
    exact_greedy_utilities_tied: bool
    exact_solver_latency_seconds: float
    greedy_solver_latency_seconds: float


@dataclass(frozen=True)
class StrategyNeutralRolloutSummary:
    """Tensor-free legacy aggregate plus paired counterfactual aggregate."""

    legacy_summary: HeuristicRolloutSummary
    executed_strategy: str
    greedy_robot_order: tuple[int, ...]
    initial_decision_fingerprint: str
    cumulative_executed_assignment_utility: float
    cumulative_exact_assignment_utility: float
    cumulative_greedy_assignment_utility: float
    cumulative_exact_minus_greedy_utility: float
    exact_greedy_disagreement_rounds: int
    exact_greedy_robot_decision_differences: int


@dataclass(frozen=True)
class StrategyNeutralHeuristicRolloutResult:
    """Immutable rich result retaining no tensors or vendor runtime objects."""

    steps: tuple[StrategyNeutralRolloutStepRecord, ...]
    summary: StrategyNeutralRolloutSummary
    module_origins: tuple[tuple[str, str], ...]
    source_observation_device: str
    terminal_next_snapshot_was_post_auto_reset: bool
    rng_states_restored: bool


def _sync(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def _finite_float(value: float, field: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise HeuristicRolloutContractError(
            f"{field} must be finite; received {result!r}"
        )
    return result


def _timed_tensor_stage(device: torch.device, operation: object) -> tuple[object, float]:
    _sync(device)
    started = time.perf_counter()
    result = operation()
    _sync(device)
    return result, _finite_float(time.perf_counter() - started, "stage latency")


def _trajectory_fingerprint(
    steps: tuple[HeuristicRolloutStepRecord, ...],
) -> str:
    payload = [
        {
            "coverage": step.coverage,
            "decoded_actions": step.decoded_external_actions,
            "delta_area": step.delta_area,
            "distance": step.distance_per_robot,
            "selected_matching_columns": step.selected_matching_columns,
            "step_index": step.step_index,
            "terminated": step.terminated,
            "truncated": step.truncated,
        }
        for step in steps
    ]
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _numpy_state_equal(left: tuple[object, ...], right: tuple[object, ...]) -> bool:
    return (
        left[0] == right[0]
        and np.array_equal(left[1], right[1])
        and left[2:] == right[2:]
    )


def _capture_rng_state() -> tuple[
    object,
    tuple[object, ...],
    torch.Tensor,
    tuple[torch.Tensor, ...],
]:
    return (
        random.getstate(),
        np.random.get_state(),
        torch.get_rng_state().clone(),
        tuple(state.clone() for state in torch.cuda.get_rng_state_all())
        if torch.cuda.is_available()
        else (),
    )


def _restore_rng_state(
    state: tuple[object, tuple[object, ...], torch.Tensor, tuple[torch.Tensor, ...]],
) -> None:
    python_state, numpy_state, cpu_state, cuda_states = state
    random.setstate(python_state)
    np.random.set_state(numpy_state)
    torch.set_rng_state(cpu_state)
    if torch.cuda.is_available():
        torch.cuda.set_rng_state_all(list(cuda_states))


def _rng_state_matches(
    expected: tuple[object, tuple[object, ...], torch.Tensor, tuple[torch.Tensor, ...]],
) -> bool:
    current = _capture_rng_state()
    return (
        current[0] == expected[0]
        and _numpy_state_equal(current[1], expected[1])
        and torch.equal(current[2], expected[2])
        and len(current[3]) == len(expected[3])
        and all(torch.equal(a, b) for a, b in zip(current[3], expected[3]))
    )


def _validate_pipeline_and_metrics(
    *,
    snapshot: object,
    heuristic: object,
    problem: object,
    matching: object,
    decoded: object,
) -> dict[str, object]:
    candidates = snapshot.candidate_count
    robots = snapshot.robot_count
    columns = matching.selected_columns
    sorted_columns = columns.sort(dim=1).values
    if bool((sorted_columns[:, 1:] == sorted_columns[:, :-1]).any()):
        raise HeuristicRolloutContractError(
            "selected matching columns must be unique before external step"
        )
    selected_valid = problem.valid_mask.gather(2, columns.unsqueeze(2)).squeeze(2)
    if not bool(selected_valid.all()):
        raise HeuristicRolloutContractError(
            "every selected matching edge must be valid before external step"
        )
    real_actions = decoded.actions[decoded.actions < candidates]
    if int(torch.unique(real_actions).numel()) != int(real_actions.numel()):
        raise HeuristicRolloutContractError(
            "decoded real candidate actions must be unique before external step"
        )
    gathered = problem.utilities.gather(2, columns.unsqueeze(2)).squeeze(2).sum(1)
    tolerance = 1e-5 if problem.utilities.dtype == torch.float32 else 1e-12
    if not bool(
        torch.isclose(
            gathered,
            matching.total_utility,
            rtol=tolerance,
            atol=tolerance,
        ).all()
    ):
        raise HeuristicRolloutContractError(
            "gathered selected utility must equal the executed strategy total"
        )

    candidate_utilities = heuristic.candidate_utilities
    idle_utilities = heuristic.idle_utilities
    valid = snapshot.candidate_valid_mask
    robots_with_valid = valid.any(dim=2)
    masked = candidate_utilities.masked_fill(~valid, -torch.inf)
    maximum_candidate = masked.max(dim=2).values
    candidate_idle_ties = robots_with_valid & (maximum_candidate == idle_utilities)
    best_candidate_counts = (
        valid & (candidate_utilities == maximum_candidate.unsqueeze(2))
    ).sum(dim=2)
    multiple_best = robots_with_valid & (best_candidate_counts > 1)

    available = torch.cat((masked, idle_utilities.unsqueeze(2)), dim=2)
    independent_values, independent_choices = available.max(dim=2)
    independent_utility = independent_values.sum(dim=1)
    executed_utility = matching.total_utility
    exclusivity_cost = independent_utility - executed_utility
    if bool((exclusivity_cost < -tolerance).any()):
        raise HeuristicRolloutContractError(
            "executed matching utility exceeded independent unconstrained utility"
        )

    available_best = available.max(dim=2).values
    available_tie_count = (available == available_best.unsqueeze(2)).sum(dim=2)
    selected_external_utility = available.gather(
        2, decoded.actions.unsqueeze(2)
    ).squeeze(2)
    selected_on_tie = (
        (available_tie_count > 1)
        & (selected_external_utility == available_best)
    )

    independent_real = independent_choices < candidates
    real_choices = independent_choices[independent_real]
    duplicate_excess = int(real_choices.numel() - torch.unique(real_choices).numel())
    matching_differs = bool((decoded.actions != independent_choices).any())
    idle_with_valid = decoded.idle_mask & robots_with_valid
    valid_values = candidate_utilities[valid]
    return {
        "candidate_idle_tie_count": int(candidate_idle_ties.sum().item()),
        "multiple_best_candidate_tie_count": int(multiple_best.sum().item()),
        "selected_on_tie_count": int(selected_on_tie.sum().item()),
        "independent_duplicate_robot_excess": duplicate_excess,
        "independent_duplicate_exists": duplicate_excess > 0,
        "matching_differs_from_independent": matching_differs,
        "independent_unconstrained_utility": independent_utility[0].item(),
        "exclusivity_cost": exclusivity_cost[0].item(),
        "robots_with_valid_candidate": int(robots_with_valid.sum().item()),
        "idle_with_valid_candidate_count": int(idle_with_valid.sum().item()),
        "valid_candidate_edge_count": int(valid.sum().item()),
        "candidate_slot_count": int(snapshot.candidate_slot_mask.sum().item()),
        "valid_candidate_utility_minimum": (
            valid_values.min().item() if valid_values.numel() else None
        ),
        "valid_candidate_utility_maximum": (
            valid_values.max().item() if valid_values.numel() else None
        ),
        "valid_candidate_utility_mean": (
            valid_values.mean().item() if valid_values.numel() else None
        ),
        "matching_total_utility": executed_utility[0].item(),
        "real_selection_count": int((decoded.actions < candidates).sum().item()),
        "idle_selection_count": int(decoded.idle_mask.sum().item()),
        "all_idle": bool(decoded.idle_mask.all()),
        "selected_matching_columns": tuple(int(v) for v in columns[0].cpu().tolist()),
        "decoded_external_actions": tuple(
            int(v) for v in decoded.actions[0].cpu().tolist()
        ),
        "decoded_idle_mask": tuple(bool(v) for v in decoded.idle_mask[0].cpu().tolist()),
        "robot_count": robots,
    }


def _end_reason(terminated: bool, truncated: bool) -> str:
    if terminated and truncated:
        return "terminated_and_truncated"
    if terminated:
        return "terminated"
    if truncated:
        return "truncated"
    return "runner_horizon"


def _first_reaching(
    steps: tuple[HeuristicRolloutStepRecord, ...], threshold: float
) -> int | None:
    # Vendor coverage is float32 in the canonical runtime.  Preserve the
    # source-level threshold meaning after conversion to Python float.
    tolerance = 1e-6
    for step in steps:
        if step.coverage >= threshold - tolerance:
            return step.step_index
    return None


def _execute_strategy_neutral_seeded_rollout(
    config: StrategyNeutralHeuristicRolloutConfig,
) -> tuple[
    tuple[StrategyNeutralRolloutStepRecord, ...],
    VendorSessionMetadata,
    float,
    float,
    float,
    float,
    str,
]:
    rollout_config = config.rollout_config
    wall_started = time.perf_counter()
    open_started = time.perf_counter()
    session = open_vendor_environment_session(rollout_config.reset_config)
    open_seconds = _finite_float(time.perf_counter() - open_started, "open latency")
    metadata = session.metadata
    records: list[StrategyNeutralRolloutStepRecord] = []
    close_started = 0.0
    decision_seconds = 0.0
    initial_fingerprint = ""
    try:
        with session:
            current = session.current_decision
            initial_snapshot = current.snapshot
            initial_fingerprint = fingerprint_candidate_decision_snapshot(
                initial_snapshot
            )
            try:
                for step_index in range(rollout_config.maximum_decisions):
                    snapshot = (
                        initial_snapshot if step_index == 0 else current.snapshot
                    )
                    device = snapshot.device
                    decision_started = time.perf_counter()
                    with torch.no_grad():
                        heuristic, scoring_seconds = _timed_tensor_stage(
                            device,
                            lambda: compute_revenue_heuristic_utilities(
                                snapshot.pair_features,
                                snapshot.candidate_features,
                                config=rollout_config.heuristic_config,
                            ),
                        )
                        problem, assembly_seconds = _timed_tensor_stage(
                            device,
                            lambda: assemble_matching_problem(
                                heuristic.candidate_utilities,
                                heuristic.idle_utilities,
                                snapshot.candidate_valid_mask,
                            ),
                        )
                        matching = solve_paired_assignment(
                            problem.utilities,
                            problem.valid_mask,
                            config=config.assignment_config,
                        )
                        decoded, decode_seconds = _timed_tensor_stage(
                            device,
                            lambda: decode_matching_columns(
                                problem,
                                matching.selected_columns,
                            ),
                        )
                        diagnostics = _validate_pipeline_and_metrics(
                            snapshot=snapshot,
                            heuristic=heuristic,
                            problem=problem,
                            matching=matching,
                            decoded=decoded,
                        )

                    _sync(device)
                    external_started = time.perf_counter()
                    transition = session.step(
                        decision_id=current.decision_id,
                        decoded_actions=decoded,
                    )
                    _sync(device)
                    external_seconds = _finite_float(
                        time.perf_counter() - external_started,
                        "external step latency",
                    )
                    total_seconds = _finite_float(
                        time.perf_counter() - decision_started,
                        "total decision latency",
                    )
                    reward = tuple(
                        _finite_float(v, "reward")
                        for v in transition.reward[0].cpu().tolist()
                    )
                    distance = tuple(
                        _finite_float(v, "distance")
                        for v in transition.metrics.distance[0].cpu().tolist()
                    )
                    collision = tuple(
                        bool(v) for v in transition.metrics.collided[0].cpu().tolist()
                    )
                    terminated = bool(transition.terminated[0].item())
                    truncated = bool(transition.truncated[0].item())
                    auto_reset = bool(transition.auto_reset_mask[0].item())
                    executed_solver_seconds = (
                        matching.exact_solver_latency_seconds
                        if matching.executed_strategy
                        is AssignmentStrategyKind.EXACT
                        else matching.greedy_solver_latency_seconds
                    )
                    legacy_record = HeuristicRolloutStepRecord(
                        step_index=step_index,
                        consumed_decision_id=transition.consumed_decision_id,
                        next_decision_id=transition.next_decision.decision_id,
                        selected_matching_columns=diagnostics["selected_matching_columns"],
                        decoded_external_actions=diagnostics["decoded_external_actions"],
                        decoded_idle_mask=diagnostics["decoded_idle_mask"],
                        real_selection_count=diagnostics["real_selection_count"],
                        idle_selection_count=diagnostics["idle_selection_count"],
                        all_idle=diagnostics["all_idle"],
                        valid_candidate_edge_count=diagnostics[
                            "valid_candidate_edge_count"
                        ],
                        candidate_slot_count=diagnostics["candidate_slot_count"],
                        robots_with_valid_candidate=diagnostics[
                            "robots_with_valid_candidate"
                        ],
                        idle_with_valid_candidate_count=diagnostics[
                            "idle_with_valid_candidate_count"
                        ],
                        valid_candidate_utility_minimum=diagnostics[
                            "valid_candidate_utility_minimum"
                        ],
                        valid_candidate_utility_maximum=diagnostics[
                            "valid_candidate_utility_maximum"
                        ],
                        valid_candidate_utility_mean=diagnostics[
                            "valid_candidate_utility_mean"
                        ],
                        matching_total_utility=_finite_float(
                            diagnostics["matching_total_utility"],
                            "matching total utility",
                        ),
                        independent_unconstrained_utility=_finite_float(
                            diagnostics["independent_unconstrained_utility"],
                            "independent utility",
                        ),
                        exclusivity_cost=_finite_float(
                            diagnostics["exclusivity_cost"],
                            "exclusivity cost",
                        ),
                        candidate_idle_tie_count=diagnostics[
                            "candidate_idle_tie_count"
                        ],
                        multiple_best_candidate_tie_count=diagnostics[
                            "multiple_best_candidate_tie_count"
                        ],
                        selected_on_tie_count=diagnostics["selected_on_tie_count"],
                        independent_duplicate_robot_excess=diagnostics[
                            "independent_duplicate_robot_excess"
                        ],
                        independent_duplicate_exists=diagnostics[
                            "independent_duplicate_exists"
                        ],
                        matching_differs_from_independent=diagnostics[
                            "matching_differs_from_independent"
                        ],
                        reward_per_robot=reward,
                        team_reward=_finite_float(sum(reward), "team reward"),
                        coverage=_finite_float(
                            transition.metrics.coverage[0].item(), "coverage"
                        ),
                        delta_area=_finite_float(
                            transition.metrics.delta_area[0].item(), "delta area"
                        ),
                        distance_per_robot=distance,
                        team_distance=_finite_float(sum(distance), "team distance"),
                        collision_mask=collision,
                        collision_robot_event_count=sum(collision),
                        frontiers_exist=bool(
                            transition.metrics.frontiers_exist[0].item()
                        ),
                        terminated=terminated,
                        truncated=truncated,
                        auto_reset=auto_reset,
                        scoring_latency_seconds=scoring_seconds,
                        assembly_latency_seconds=assembly_seconds,
                        solver_latency_seconds=_finite_float(
                            executed_solver_seconds,
                            "executed solver latency",
                        ),
                        decode_latency_seconds=decode_seconds,
                        external_step_latency_seconds=external_seconds,
                        total_decision_latency_seconds=total_seconds,
                    )
                    exact_utility = _finite_float(
                        matching.exact_total_utility[0].item(),
                        "exact assignment utility",
                    )
                    greedy_utility = _finite_float(
                        matching.greedy_total_utility[0].item(),
                        "greedy assignment utility",
                    )
                    gap = _finite_float(
                        matching.exact_minus_greedy_utility[0].item(),
                        "exact-minus-greedy utility",
                    )
                    difference_count = int(
                        matching.assignment_difference_count[0].item()
                    )
                    tolerance = 1e-5 if snapshot.dtype == torch.float32 else 1e-12
                    records.append(
                        StrategyNeutralRolloutStepRecord(
                            legacy_step=legacy_record,
                            executed_strategy=matching.executed_strategy.value,
                            greedy_robot_order=matching.greedy_robot_order,
                            exact_selected_matching_columns=tuple(
                                int(value)
                                for value in matching.exact_selected_columns[0]
                                .cpu()
                                .tolist()
                            ),
                            greedy_selected_matching_columns=tuple(
                                int(value)
                                for value in matching.greedy_selected_columns[0]
                                .cpu()
                                .tolist()
                            ),
                            exact_total_utility=exact_utility,
                            greedy_total_utility=greedy_utility,
                            exact_minus_greedy_utility=gap,
                            exact_greedy_assignment_difference_count=(
                                difference_count
                            ),
                            exact_greedy_assignments_differ=(
                                difference_count > 0
                            ),
                            exact_greedy_utilities_tied=(
                                abs(exact_utility - greedy_utility) <= tolerance
                            ),
                            exact_solver_latency_seconds=_finite_float(
                                matching.exact_solver_latency_seconds,
                                "exact solver latency",
                            ),
                            greedy_solver_latency_seconds=_finite_float(
                                matching.greedy_solver_latency_seconds,
                                "greedy solver latency",
                            ),
                        )
                    )
                    if terminated or truncated:
                        break
                    current = transition.next_decision
            finally:
                decision_seconds = _finite_float(
                    sum(
                        record.legacy_step.total_decision_latency_seconds
                        for record in records
                    ),
                    "decision wall time",
                )
                close_started = time.perf_counter()
    finally:
        close_seconds = _finite_float(
            time.perf_counter() - close_started if close_started else 0.0,
            "close latency",
        )
    total_seconds = _finite_float(time.perf_counter() - wall_started, "total wall time")
    return (
        tuple(records),
        metadata,
        open_seconds,
        decision_seconds,
        close_seconds,
        total_seconds,
        initial_fingerprint,
    )


def _build_legacy_summary(
    config: HeuristicRolloutConfig,
    steps: tuple[HeuristicRolloutStepRecord, ...],
    *,
    open_seconds: float,
    decision_seconds: float,
    close_seconds: float,
    total_seconds: float,
) -> HeuristicRolloutSummary:
    final = steps[-1]
    end_reason = _end_reason(final.terminated, final.truncated)
    robot_count = len(final.reward_per_robot)
    per_robot_return = tuple(
        _finite_float(sum(step.reward_per_robot[r] for step in steps), "robot return")
        for r in range(robot_count)
    )
    per_robot_distance = tuple(
        _finite_float(
            sum(step.distance_per_robot[r] for step in steps), "robot distance"
        )
        for r in range(robot_count)
    )
    real_selections = sum(step.real_selection_count for step in steps)
    idle_selections = sum(step.idle_selection_count for step in steps)
    total_selections = real_selections + idle_selections
    return HeuristicRolloutSummary(
        experiment_id=config.experiment_id,
        seed=config.seed,
        decisions_executed=len(steps),
        end_reason=end_reason,
        episode_success=final.terminated,
        episode_truncated=final.truncated,
        final_transition_coverage=final.coverage,
        maximum_transition_coverage=max(step.coverage for step in steps),
        first_decision_reaching_0_80=_first_reaching(steps, 0.80),
        first_decision_reaching_0_90=_first_reaching(steps, 0.90),
        first_decision_reaching_0_95=_first_reaching(steps, 0.95),
        total_delta_area=_finite_float(
            sum(step.delta_area for step in steps), "total delta area"
        ),
        cumulative_team_return=_finite_float(
            sum(step.team_reward for step in steps), "cumulative team return"
        ),
        per_robot_return=per_robot_return,
        total_distance=_finite_float(
            sum(step.team_distance for step in steps), "total distance"
        ),
        per_robot_distance=per_robot_distance,
        collision_robot_events=sum(
            step.collision_robot_event_count for step in steps
        ),
        collision_rounds=sum(step.collision_robot_event_count > 0 for step in steps),
        real_selections=real_selections,
        idle_selections=idle_selections,
        idle_fraction=_finite_float(
            idle_selections / total_selections, "IDLE fraction"
        ),
        all_idle_rounds=sum(step.all_idle for step in steps),
        idle_with_valid_candidate_count=sum(
            step.idle_with_valid_candidate_count for step in steps
        ),
        mean_valid_edge_count=_finite_float(
            sum(step.valid_candidate_edge_count for step in steps) / len(steps),
            "mean valid edge count",
        ),
        mean_candidate_slot_count=_finite_float(
            sum(step.candidate_slot_count for step in steps) / len(steps),
            "mean candidate slot count",
        ),
        candidate_idle_tie_robot_decisions=sum(
            step.candidate_idle_tie_count for step in steps
        ),
        multiple_best_candidate_tie_robot_decisions=sum(
            step.multiple_best_candidate_tie_count for step in steps
        ),
        selected_on_tie_robot_decisions=sum(
            step.selected_on_tie_count for step in steps
        ),
        independent_duplicate_pressure_rounds=sum(
            step.independent_duplicate_exists for step in steps
        ),
        independent_duplicate_robot_excess=sum(
            step.independent_duplicate_robot_excess for step in steps
        ),
        cumulative_exact_matching_utility=_finite_float(
            sum(step.matching_total_utility for step in steps),
            "cumulative exact matching utility",
        ),
        cumulative_exclusivity_cost=_finite_float(
            sum(step.exclusivity_cost for step in steps),
            "cumulative exclusivity cost",
        ),
        wall_clock_open_seconds=open_seconds,
        wall_clock_decision_seconds=decision_seconds,
        wall_clock_close_seconds=close_seconds,
        wall_clock_total_seconds=total_seconds,
        simulated_time_available=False,
        trajectory_fingerprint=_trajectory_fingerprint(steps),
    )


def run_strategy_neutral_revenue_heuristic_rollout(
    config: StrategyNeutralHeuristicRolloutConfig,
) -> StrategyNeutralHeuristicRolloutResult:
    """Run one bounded episode while recording paired assignment evidence."""

    if not isinstance(config, StrategyNeutralHeuristicRolloutConfig):
        raise HeuristicRolloutConfigError(
            "config must be a StrategyNeutralHeuristicRolloutConfig; received "
            f"{type(config).__name__}"
        )
    config.__post_init__()
    rollout_config = config.rollout_config
    saved_rng = _capture_rng_state()
    execution: tuple[
        tuple[StrategyNeutralRolloutStepRecord, ...],
        VendorSessionMetadata,
        float,
        float,
        float,
        float,
        str,
    ] | None = None
    try:
        random.seed(rollout_config.seed)
        np.random.seed(rollout_config.seed % 2**32)
        torch.manual_seed(rollout_config.seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(rollout_config.seed)
        execution = _execute_strategy_neutral_seeded_rollout(config)
    finally:
        _restore_rng_state(saved_rng)
    if not _rng_state_matches(saved_rng):
        raise HeuristicRolloutExecutionError(
            "Python, NumPy, PyTorch CPU, or CUDA RNG state was not restored exactly"
        )
    assert execution is not None
    (
        steps,
        metadata,
        open_seconds,
        decision_seconds,
        close_seconds,
        total_seconds,
        initial_fingerprint,
    ) = execution
    if not steps:
        raise HeuristicRolloutExecutionError("rollout completed without a transition")
    legacy_steps = tuple(step.legacy_step for step in steps)
    legacy_summary = _build_legacy_summary(
        rollout_config,
        legacy_steps,
        open_seconds=open_seconds,
        decision_seconds=decision_seconds,
        close_seconds=close_seconds,
        total_seconds=total_seconds,
    )
    rich_summary = StrategyNeutralRolloutSummary(
        legacy_summary=legacy_summary,
        executed_strategy=config.assignment_config.executed_strategy.value,
        greedy_robot_order=config.assignment_config.greedy_robot_order,
        initial_decision_fingerprint=initial_fingerprint,
        cumulative_executed_assignment_utility=_finite_float(
            sum(step.legacy_step.matching_total_utility for step in steps),
            "cumulative executed assignment utility",
        ),
        cumulative_exact_assignment_utility=_finite_float(
            sum(step.exact_total_utility for step in steps),
            "cumulative exact assignment utility",
        ),
        cumulative_greedy_assignment_utility=_finite_float(
            sum(step.greedy_total_utility for step in steps),
            "cumulative greedy assignment utility",
        ),
        cumulative_exact_minus_greedy_utility=_finite_float(
            sum(step.exact_minus_greedy_utility for step in steps),
            "cumulative exact-minus-greedy utility",
        ),
        exact_greedy_disagreement_rounds=sum(
            step.exact_greedy_assignments_differ for step in steps
        ),
        exact_greedy_robot_decision_differences=sum(
            step.exact_greedy_assignment_difference_count for step in steps
        ),
    )
    final = legacy_steps[-1]
    return StrategyNeutralHeuristicRolloutResult(
        steps=steps,
        summary=rich_summary,
        module_origins=metadata.module_origins,
        source_observation_device=metadata.source_observation_device,
        terminal_next_snapshot_was_post_auto_reset=final.auto_reset,
        rng_states_restored=True,
    )


def run_revenue_heuristic_rollout(
    config: HeuristicRolloutConfig,
) -> HeuristicRolloutResult:
    """Run the legacy exact policy through the strategy-neutral core."""

    if not isinstance(config, HeuristicRolloutConfig):
        raise HeuristicRolloutConfigError(
            "config must be a HeuristicRolloutConfig; received "
            f"{type(config).__name__}"
        )
    config.__post_init__()
    rich = run_strategy_neutral_revenue_heuristic_rollout(
        StrategyNeutralHeuristicRolloutConfig(
            rollout_config=config,
            assignment_config=AssignmentStrategyConfig(
                executed_strategy=AssignmentStrategyKind.EXACT,
                greedy_robot_order=tuple(
                    range(config.reset_config.expected_robot_count)
                ),
            ),
        )
    )
    return HeuristicRolloutResult(
        steps=tuple(step.legacy_step for step in rich.steps),
        summary=rich.summary.legacy_summary,
        module_origins=rich.module_origins,
        source_observation_device=rich.source_observation_device,
        terminal_next_snapshot_was_post_auto_reset=(
            rich.terminal_next_snapshot_was_post_auto_reset
        ),
        rng_states_restored=rich.rng_states_restored,
    )


__all__ = [
    "HeuristicRolloutConfig",
    "HeuristicRolloutConfigError",
    "HeuristicRolloutContractError",
    "HeuristicRolloutError",
    "HeuristicRolloutExecutionError",
    "HeuristicRolloutResult",
    "HeuristicRolloutStepRecord",
    "HeuristicRolloutSummary",
    "StrategyNeutralHeuristicRolloutConfig",
    "StrategyNeutralHeuristicRolloutResult",
    "StrategyNeutralRolloutStepRecord",
    "StrategyNeutralRolloutSummary",
    "run_revenue_heuristic_rollout",
    "run_strategy_neutral_revenue_heuristic_rollout",
]
