"""Deterministic revenue heuristic over validated projected candidate features."""

from __future__ import annotations

from dataclasses import dataclass
import math

import torch


PATH_COST_INDEX = 2
INFORMATION_GAIN_INDEX = 0


class HeuristicUtilityError(Exception):
    """Base class for public revenue-heuristic failures."""


class HeuristicUtilityInputError(HeuristicUtilityError):
    """Raised when projected feature tensors violate the input contract."""


class HeuristicUtilityConfigError(HeuristicUtilityError):
    """Raised when a revenue-heuristic parameter is invalid."""


def _validate_numeric_parameter(name: str, value: object) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HeuristicUtilityConfigError(
            f"{name} must be a finite int or float, excluding bool; "
            f"received {type(value).__name__} {value!r}"
        )
    try:
        finite = math.isfinite(value)
    except (OverflowError, TypeError) as exc:
        raise HeuristicUtilityConfigError(
            f"{name} must be finite; received {value!r}"
        ) from exc
    if not finite:
        raise HeuristicUtilityConfigError(
            f"{name} must be finite; received {value!r}"
        )


@dataclass(frozen=True)
class RevenueHeuristicConfig:
    """Explicit deterministic weights for the revenue baseline."""

    information_gain_weight: float = 3.0
    path_cost_weight: float = 1.0
    idle_utility: float = 0.0

    def __post_init__(self) -> None:
        _validate_numeric_parameter(
            "information_gain_weight", self.information_gain_weight
        )
        _validate_numeric_parameter("path_cost_weight", self.path_cost_weight)
        _validate_numeric_parameter("idle_utility", self.idle_utility)
        if self.information_gain_weight <= 0:
            raise HeuristicUtilityConfigError(
                "information_gain_weight must be greater than 0; "
                f"received {self.information_gain_weight!r}"
            )
        if self.path_cost_weight < 0:
            raise HeuristicUtilityConfigError(
                "path_cost_weight must be greater than or equal to 0; "
                f"received {self.path_cost_weight!r}"
            )


@dataclass(frozen=True)
class HeuristicUtilityResult:
    """Candidate and constant private-IDLE utility inputs for TASK-005."""

    candidate_utilities: torch.Tensor
    idle_utilities: torch.Tensor


def _format_indices(condition: torch.Tensor, *, limit: int = 16) -> list[object]:
    indices = torch.nonzero(condition, as_tuple=False)
    return indices[:limit].cpu().tolist()


def _validate_inputs(
    pair_features: torch.Tensor,
    candidate_features: torch.Tensor,
    config: RevenueHeuristicConfig,
) -> tuple[int, int, int]:
    if not isinstance(config, RevenueHeuristicConfig):
        raise HeuristicUtilityConfigError(
            "config must be a RevenueHeuristicConfig; "
            f"received {type(config).__name__}"
        )
    config.__post_init__()

    if not isinstance(pair_features, torch.Tensor):
        raise HeuristicUtilityInputError(
            "pair_features must be a torch.Tensor; "
            f"received {type(pair_features).__name__}"
        )
    if not isinstance(candidate_features, torch.Tensor):
        raise HeuristicUtilityInputError(
            "candidate_features must be a torch.Tensor; "
            f"received {type(candidate_features).__name__}"
        )
    if pair_features.ndim != 4:
        raise HeuristicUtilityInputError(
            "pair_features must have rank 4 with shape (E, R, K, 6); "
            f"received shape {tuple(pair_features.shape)}"
        )
    if candidate_features.ndim != 3:
        raise HeuristicUtilityInputError(
            "candidate_features must have rank 3 with shape (E, K, 4); "
            f"received shape {tuple(candidate_features.shape)}"
        )
    if pair_features.shape[-1] != 6:
        raise HeuristicUtilityInputError(
            "pair_features last dimension must be exactly 6; "
            f"received shape {tuple(pair_features.shape)}"
        )
    if candidate_features.shape[-1] != 4:
        raise HeuristicUtilityInputError(
            "candidate_features last dimension must be exactly 4; "
            f"received shape {tuple(candidate_features.shape)}"
        )

    environments, robots, candidates, _ = pair_features.shape
    if environments < 1:
        raise HeuristicUtilityInputError(
            "batch size E must be at least 1; "
            f"received pair shape {tuple(pair_features.shape)}"
        )
    if robots < 1:
        raise HeuristicUtilityInputError(
            "robot count R must be at least 1; "
            f"received pair shape {tuple(pair_features.shape)}"
        )
    if candidates < 1:
        raise HeuristicUtilityInputError(
            "candidate count K must be at least 1; "
            f"received pair shape {tuple(pair_features.shape)}"
        )
    if candidate_features.shape[0] != environments:
        raise HeuristicUtilityInputError(
            "candidate_features batch dimension must match pair_features; "
            f"received {candidate_features.shape[0]} and {environments}"
        )
    if candidate_features.shape[1] != candidates:
        raise HeuristicUtilityInputError(
            "candidate_features candidate dimension must match pair_features; "
            f"received {candidate_features.shape[1]} and {candidates}"
        )
    if pair_features.dtype != candidate_features.dtype:
        raise HeuristicUtilityInputError(
            "pair_features and candidate_features must have identical dtypes; "
            f"received {pair_features.dtype} and {candidate_features.dtype}"
        )
    if pair_features.dtype not in (torch.float32, torch.float64):
        raise HeuristicUtilityInputError(
            "feature dtype must be exactly torch.float32 or torch.float64; "
            f"received {pair_features.dtype}"
        )
    if pair_features.device != candidate_features.device:
        raise HeuristicUtilityInputError(
            "pair_features and candidate_features must be on the same device; "
            f"received {pair_features.device} and {candidate_features.device}"
        )

    pair_nonfinite = ~torch.isfinite(pair_features)
    if bool(pair_nonfinite.any()):
        raise HeuristicUtilityInputError(
            "pair_features must contain only finite entries; offending indices "
            f"{_format_indices(pair_nonfinite)}"
        )
    candidate_nonfinite = ~torch.isfinite(candidate_features)
    if bool(candidate_nonfinite.any()):
        raise HeuristicUtilityInputError(
            "candidate_features must contain only finite entries; offending indices "
            f"{_format_indices(candidate_nonfinite)}"
        )

    path_cost = pair_features[..., PATH_COST_INDEX]
    invalid_path_cost = (path_cost < 0) | (path_cost > 1)
    if bool(invalid_path_cost.any()):
        raise HeuristicUtilityInputError(
            "pair_features.path_cost[index=2] must lie in [0, 1]; offending "
            f"(batch, robot, candidate) indices {_format_indices(invalid_path_cost)}"
        )
    information_gain = candidate_features[..., INFORMATION_GAIN_INDEX]
    invalid_information_gain = (information_gain < 0) | (information_gain > 1)
    if bool(invalid_information_gain.any()):
        raise HeuristicUtilityInputError(
            "candidate_features.information_gain[index=0] must lie in [0, 1]; "
            "offending (batch, candidate) indices "
            f"{_format_indices(invalid_information_gain)}"
        )
    return environments, robots, candidates


def compute_revenue_heuristic_utilities(
    pair_features: torch.Tensor,
    candidate_features: torch.Tensor,
    *,
    config: RevenueHeuristicConfig,
) -> HeuristicUtilityResult:
    """Compute ``gain_weight * information_gain - cost_weight * path_cost``."""

    environments, robots, _ = _validate_inputs(
        pair_features,
        candidate_features,
        config,
    )
    path_cost = pair_features[..., PATH_COST_INDEX]
    information_gain = candidate_features[..., INFORMATION_GAIN_INDEX]
    candidate_utilities = (
        config.information_gain_weight * information_gain[:, None, :]
        - config.path_cost_weight * path_cost
    )
    idle_utilities = torch.full(
        (environments, robots),
        config.idle_utility,
        dtype=pair_features.dtype,
        device=pair_features.device,
    )
    return HeuristicUtilityResult(
        candidate_utilities=candidate_utilities,
        idle_utilities=idle_utilities,
    )


__all__ = [
    "HeuristicUtilityConfigError",
    "HeuristicUtilityError",
    "HeuristicUtilityInputError",
    "HeuristicUtilityResult",
    "INFORMATION_GAIN_INDEX",
    "PATH_COST_INDEX",
    "RevenueHeuristicConfig",
    "compute_revenue_heuristic_utilities",
]
