"""Paired assignment strategies and project-visible snapshot fingerprints.

The paired solver evaluates exact and fixed-order greedy assignment from the
same tensor objects.  Only the configured strategy is exposed through the
derived execution properties; decoding and environment execution belong to the
rollout layer.

The snapshot fingerprint establishes equality of the complete project-visible
TASK-006 initial state.  It does not establish identity of hidden vendor state.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
import struct
import time

import torch

from ..goal_assignment.exact_matching import solve_exact_max_weight_matching
from ..goal_assignment.greedy_sequential import solve_greedy_sequential_matching
from ..integrations.rrt_marl_vendor.observation_snapshot import (
    CandidateDecisionSnapshot,
)


SNAPSHOT_FINGERPRINT_VERSION = "candidate-decision-snapshot-v1"
SNAPSHOT_FINGERPRINT_FIELDS = (
    "pair_features",
    "candidate_features",
    "candidate_slot_mask",
    "candidate_valid_mask",
    "map_features",
    "scalars",
    "robot_type",
    "scan",
)


class AssignmentStrategyKind(str, Enum):
    """Supported assignment implementations."""

    EXACT = "exact"
    GREEDY_SEQUENTIAL = "greedy_sequential"


class AssignmentStrategyError(Exception):
    """Base class for public assignment-strategy failures."""


class AssignmentStrategyConfigError(AssignmentStrategyError):
    """Raised when strategy selection or greedy order is invalid."""


class AssignmentStrategyContractError(AssignmentStrategyError):
    """Raised when paired assignment violates its mathematical contract."""


@dataclass(frozen=True)
class AssignmentStrategyConfig:
    """Explicit executed strategy and paired greedy counterfactual order."""

    executed_strategy: AssignmentStrategyKind
    greedy_robot_order: tuple[int, ...]

    def __post_init__(self) -> None:
        if type(self.executed_strategy) is not AssignmentStrategyKind:
            raise AssignmentStrategyConfigError(
                "executed_strategy must be an AssignmentStrategyKind enum value; "
                f"received {self.executed_strategy!r}"
            )
        if not isinstance(self.greedy_robot_order, tuple):
            raise AssignmentStrategyConfigError(
                "greedy_robot_order must be an explicit tuple"
            )
        for position, robot in enumerate(self.greedy_robot_order):
            if isinstance(robot, bool) or not isinstance(robot, int):
                raise AssignmentStrategyConfigError(
                    "greedy_robot_order entries must be integers excluding bool; "
                    f"position={position}, value={robot!r}"
                )
        if len(set(self.greedy_robot_order)) != len(self.greedy_robot_order):
            raise AssignmentStrategyConfigError(
                "greedy_robot_order must not contain duplicate robot indices"
            )


@dataclass(frozen=True)
class PairedAssignmentResult:
    """Exact and greedy results computed from one shared matching problem."""

    executed_strategy: AssignmentStrategyKind
    greedy_robot_order: tuple[int, ...]
    exact_selected_columns: torch.Tensor
    exact_total_utility: torch.Tensor
    greedy_selected_columns: torch.Tensor
    greedy_total_utility: torch.Tensor
    exact_minus_greedy_utility: torch.Tensor
    assignment_difference_count: torch.Tensor
    exact_solver_latency_seconds: float
    greedy_solver_latency_seconds: float

    @property
    def selected_columns(self) -> torch.Tensor:
        if self.executed_strategy is AssignmentStrategyKind.EXACT:
            return self.exact_selected_columns
        return self.greedy_selected_columns

    @property
    def total_utility(self) -> torch.Tensor:
        if self.executed_strategy is AssignmentStrategyKind.EXACT:
            return self.exact_total_utility
        return self.greedy_total_utility


def _validate_order_for_robot_count(
    config: AssignmentStrategyConfig,
    robot_count: int,
) -> None:
    expected = tuple(range(robot_count))
    if len(config.greedy_robot_order) != robot_count:
        raise AssignmentStrategyConfigError(
            "greedy_robot_order length must equal the matching robot count; "
            f"expected={robot_count}, received={len(config.greedy_robot_order)}"
        )
    if tuple(sorted(config.greedy_robot_order)) != expected:
        raise AssignmentStrategyConfigError(
            "greedy_robot_order must be an exact permutation of robot indices "
            f"{expected}; received={config.greedy_robot_order}"
        )


def _synchronize(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def _timed_solver(device: torch.device, operation: object) -> tuple[object, float]:
    _synchronize(device)
    started = time.perf_counter()
    result = operation()
    _synchronize(device)
    return result, float(time.perf_counter() - started)


def solve_paired_assignment(
    utilities: torch.Tensor,
    valid_mask: torch.Tensor,
    *,
    config: AssignmentStrategyConfig,
) -> PairedAssignmentResult:
    """Compute exact and fixed-order greedy assignment from identical inputs."""

    if not isinstance(config, AssignmentStrategyConfig):
        raise AssignmentStrategyConfigError(
            "config must be an AssignmentStrategyConfig; received "
            f"{type(config).__name__}"
        )
    config.__post_init__()
    if not isinstance(utilities, torch.Tensor):
        raise AssignmentStrategyContractError(
            "utilities must be a torch.Tensor before paired assignment"
        )
    if utilities.ndim != 3:
        raise AssignmentStrategyContractError(
            "utilities rank must be 3 before paired assignment; "
            f"received rank {utilities.ndim}"
        )
    _validate_order_for_robot_count(config, int(utilities.shape[1]))

    with torch.no_grad():
        exact, exact_seconds = _timed_solver(
            utilities.device,
            lambda: solve_exact_max_weight_matching(utilities, valid_mask),
        )
        greedy, greedy_seconds = _timed_solver(
            utilities.device,
            lambda: solve_greedy_sequential_matching(
                utilities,
                valid_mask,
                robot_order=config.greedy_robot_order,
            ),
        )
        gap = exact.total_utility - greedy.total_utility
        tolerance = 1e-5 if utilities.dtype == torch.float32 else 1e-12
        below = gap < -tolerance
        if bool(below.any()):
            batches = torch.nonzero(below, as_tuple=False)[:16].cpu().flatten().tolist()
            raise AssignmentStrategyContractError(
                "exact total utility must not be below greedy total utility within "
                f"tolerance={tolerance}; failing batch indices={batches}"
            )
        difference_count = (
            exact.selected_columns != greedy.selected_columns
        ).sum(dim=1, dtype=torch.int64)

    return PairedAssignmentResult(
        executed_strategy=config.executed_strategy,
        greedy_robot_order=config.greedy_robot_order,
        exact_selected_columns=exact.selected_columns,
        exact_total_utility=exact.total_utility,
        greedy_selected_columns=greedy.selected_columns,
        greedy_total_utility=greedy.total_utility,
        exact_minus_greedy_utility=gap,
        assignment_difference_count=difference_count,
        exact_solver_latency_seconds=exact_seconds,
        greedy_solver_latency_seconds=greedy_seconds,
    )


def _update_framed(digest: object, value: bytes) -> None:
    digest.update(struct.pack(">Q", len(value)))
    digest.update(value)


def fingerprint_candidate_decision_snapshot(
    snapshot: CandidateDecisionSnapshot,
) -> str:
    """Hash all eight TASK-006 fields using canonical CPU raw bytes.

    The caller's tensors are neither mutated nor rebound.  Temporary CPU copies
    exist only for the duration of this function.
    """

    if not isinstance(snapshot, CandidateDecisionSnapshot):
        raise AssignmentStrategyContractError(
            "snapshot must be a CandidateDecisionSnapshot; received "
            f"{type(snapshot).__name__}"
        )
    digest = hashlib.sha256()
    _update_framed(digest, SNAPSHOT_FINGERPRINT_VERSION.encode("utf-8"))
    for field_name in SNAPSHOT_FINGERPRINT_FIELDS:
        tensor = getattr(snapshot, field_name)
        if not isinstance(tensor, torch.Tensor):
            raise AssignmentStrategyContractError(
                f"snapshot.{field_name} must be a torch.Tensor"
            )
        with torch.no_grad():
            canonical = tensor.to(device="cpu", copy=True).contiguous()
        _update_framed(digest, field_name.encode("utf-8"))
        _update_framed(digest, str(canonical.dtype).encode("ascii"))
        digest.update(struct.pack(">Q", canonical.ndim))
        for dimension in canonical.shape:
            digest.update(struct.pack(">Q", int(dimension)))
        raw = bytes(canonical.untyped_storage())
        _update_framed(digest, raw)
    return digest.hexdigest()


__all__ = [
    "AssignmentStrategyConfig",
    "AssignmentStrategyConfigError",
    "AssignmentStrategyContractError",
    "AssignmentStrategyError",
    "AssignmentStrategyKind",
    "PairedAssignmentResult",
    "SNAPSHOT_FINGERPRINT_FIELDS",
    "SNAPSHOT_FINGERPRINT_VERSION",
    "fingerprint_candidate_decision_snapshot",
    "solve_paired_assignment",
]
