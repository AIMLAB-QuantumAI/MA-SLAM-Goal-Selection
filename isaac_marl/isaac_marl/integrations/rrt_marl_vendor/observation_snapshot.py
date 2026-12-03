"""Validated, storage-isolated projection of one vendor decision observation.

This module is deliberately independent of the vendor runtime.  It accepts only
the source-declared tensor dictionary and returns the stable inputs for one
simultaneous candidate-assignment decision.
"""

from collections.abc import Mapping
from dataclasses import dataclass

import torch


REQUIRED_OBSERVATION_KEYS = frozenset(
    {"cand", "mask", "global_map", "scalars", "robot_type", "scan"}
)

PAIR_SOURCE_INDICES = (0, 1, 2, 4, 9, 10)
PAIR_FEATURE_NAMES = (
    "relative_x",
    "relative_y",
    "path_cost",
    "reachable",
    "bearing_cos",
    "bearing_sin",
)

CANDIDATE_SOURCE_INDICES = (3, 5, 8, 11)
CANDIDATE_FEATURE_NAMES = (
    "information_gain",
    "real_candidate",
    "nearest_robot_distance",
    "openness",
)

EXCLUDED_HISTORY_SOURCE_INDICES = (6, 7, 12)
EXCLUDED_HISTORY_FEATURE_NAMES = (
    "claimed_by_another_committed_goal",
    "matches_this_robot_committed_goal",
    "nearest_other_committed_goal_distance",
)

STABLE_MAP_CHANNELS = (0, 1, 2, 3)
STABLE_MAP_CHANNEL_NAMES = (
    "free",
    "unknown",
    "occupied",
    "robot_locations",
)
EXCLUDED_GOAL_MAP_CHANNEL = 4


class VendorObservationError(Exception):
    """Base class for public observation-snapshot errors."""


class VendorObservationInputError(VendorObservationError):
    """Raised when the public call arguments are invalid."""


class VendorObservationSchemaError(VendorObservationError):
    """Raised when the vendor observation violates its declared schema."""


@dataclass(frozen=True)
class CandidateDecisionSnapshot:
    """One validated decision snapshot with source-independent tensor storage.

    ``frozen=True`` prevents dataclass field rebinding.  It does not make the
    contained tensors deeply immutable.
    """

    pair_features: torch.Tensor
    candidate_features: torch.Tensor
    candidate_slot_mask: torch.Tensor
    candidate_valid_mask: torch.Tensor
    map_features: torch.Tensor
    scalars: torch.Tensor
    robot_type: torch.Tensor
    scan: torch.Tensor

    @property
    def batch_size(self) -> int:
        return int(self.pair_features.shape[0])

    @property
    def robot_count(self) -> int:
        return int(self.pair_features.shape[1])

    @property
    def candidate_count(self) -> int:
        return int(self.pair_features.shape[2])

    @property
    def dtype(self) -> torch.dtype:
        return self.pair_features.dtype

    @property
    def device(self) -> torch.device:
        return self.pair_features.device


def _format_indices(condition: torch.Tensor, *, limit: int = 8) -> str:
    indices = torch.nonzero(condition, as_tuple=False)
    shown = indices[:limit].cpu().tolist()
    suffix = "" if int(indices.shape[0]) <= limit else " ..."
    return f"{shown}{suffix}"


def _require_exact_shape(
    field: str, tensor: torch.Tensor, expected: tuple[int, ...]
) -> None:
    actual = tuple(tensor.shape)
    if actual != expected:
        raise VendorObservationSchemaError(
            f"{field} shape must be {expected}, got {actual}"
        )


def _require_finite(field: str, tensor: torch.Tensor) -> None:
    invalid = ~torch.isfinite(tensor)
    if bool(invalid.any()):
        raise VendorObservationSchemaError(
            f"{field} contains non-finite values at indices "
            f"{_format_indices(invalid)}"
        )


def _require_range(
    field: str, tensor: torch.Tensor, lower: float, upper: float
) -> None:
    invalid = (tensor < lower) | (tensor > upper)
    if bool(invalid.any()):
        raise VendorObservationSchemaError(
            f"{field} must be in [{lower}, {upper}]; offending indices "
            f"{_format_indices(invalid)}"
        )


def _require_binary(field: str, tensor: torch.Tensor) -> None:
    invalid = (tensor != 0) & (tensor != 1)
    if bool(invalid.any()):
        raise VendorObservationSchemaError(
            f"{field} must contain exact binary values 0 or 1; offending indices "
            f"{_format_indices(invalid)}"
        )


def _bitwise_difference_from_first_robot(tensor: torch.Tensor) -> torch.Tensor:
    reference = tensor[:, :1, :, :]
    value_difference = tensor != reference
    signed_zero_difference = (
        (tensor == 0)
        & (reference == 0)
        & (torch.signbit(tensor) != torch.signbit(reference))
    )
    return value_difference | signed_zero_difference


def build_candidate_decision_snapshot(
    observation: Mapping[str, torch.Tensor],
    *,
    expected_robot_count: int,
    expected_candidate_count: int,
) -> CandidateDecisionSnapshot:
    """Validate and project exactly one simultaneous decision observation."""

    if not isinstance(observation, Mapping):
        raise VendorObservationInputError(
            "observation must be a mapping from field names to torch.Tensor values"
        )
    if isinstance(expected_robot_count, bool) or not isinstance(
        expected_robot_count, int
    ):
        raise VendorObservationInputError(
            "expected_robot_count must be an integer greater than or equal to 1"
        )
    if expected_robot_count < 1:
        raise VendorObservationInputError(
            "expected_robot_count must be greater than or equal to 1"
        )
    if isinstance(expected_candidate_count, bool) or not isinstance(
        expected_candidate_count, int
    ):
        raise VendorObservationInputError(
            "expected_candidate_count must be an integer greater than or equal to 1"
        )
    if expected_candidate_count < 1:
        raise VendorObservationInputError(
            "expected_candidate_count must be greater than or equal to 1"
        )

    actual_keys = set(observation.keys())
    missing = REQUIRED_OBSERVATION_KEYS - actual_keys
    extra = actual_keys - REQUIRED_OBSERVATION_KEYS
    if missing or extra:
        raise VendorObservationSchemaError(
            "observation keys must be exactly "
            f"{sorted(REQUIRED_OBSERVATION_KEYS)}; "
            f"missing={sorted(missing, key=str)!r}, "
            f"extra={sorted(extra, key=str)!r}"
        )

    for field in sorted(REQUIRED_OBSERVATION_KEYS):
        if not isinstance(observation[field], torch.Tensor):
            raise VendorObservationSchemaError(
                f"{field} must be a torch.Tensor, got "
                f"{type(observation[field]).__name__}"
            )

    cand = observation["cand"]
    mask = observation["mask"]
    global_map = observation["global_map"]
    scalars = observation["scalars"]
    robot_type = observation["robot_type"]
    scan = observation["scan"]

    if cand.ndim != 4:
        raise VendorObservationSchemaError(
            f"cand rank must be 4, got rank {cand.ndim} with shape {tuple(cand.shape)}"
        )
    batch_size = int(cand.shape[0])
    if batch_size < 1:
        raise VendorObservationSchemaError("cand batch size E must be at least 1")

    robot_count = expected_robot_count
    candidate_count = expected_candidate_count
    _require_exact_shape(
        "cand", cand, (batch_size, robot_count, candidate_count, 13)
    )
    _require_exact_shape(
        "mask", mask, (batch_size, robot_count, candidate_count + 1)
    )
    _require_exact_shape("global_map", global_map, (batch_size, 5, 128, 128))
    _require_exact_shape("scalars", scalars, (batch_size, robot_count, 3))
    _require_exact_shape("robot_type", robot_type, (batch_size, robot_count, 2))
    _require_exact_shape("scan", scan, (batch_size, robot_count, 16))

    if mask.dtype != torch.bool:
        raise VendorObservationSchemaError(
            f"mask dtype must be torch.bool, got {mask.dtype}"
        )

    floating_fields = {
        "cand": cand,
        "global_map": global_map,
        "scalars": scalars,
        "robot_type": robot_type,
        "scan": scan,
    }
    source_dtype = cand.dtype
    if source_dtype not in (torch.float32, torch.float64):
        raise VendorObservationSchemaError(
            f"cand floating dtype must be torch.float32 or torch.float64, got {source_dtype}"
        )
    dtype_mismatches = {
        field: str(tensor.dtype)
        for field, tensor in floating_fields.items()
        if tensor.dtype != source_dtype
    }
    if dtype_mismatches:
        raise VendorObservationSchemaError(
            f"all floating tensors must use dtype {source_dtype}; "
            f"mismatches={dtype_mismatches}"
        )

    source_device = cand.device
    all_fields = {**floating_fields, "mask": mask}
    device_mismatches = {
        field: str(tensor.device)
        for field, tensor in all_fields.items()
        if tensor.device != source_device
    }
    if device_mismatches:
        raise VendorObservationSchemaError(
            f"all tensors must be on device {source_device}; "
            f"mismatches={device_mismatches}"
        )

    for field, tensor in floating_fields.items():
        _require_finite(field, tensor)

    _require_range("cand.path_cost[index=2]", cand[..., 2], 0.0, 1.0)
    _require_range("cand.information_gain[index=3]", cand[..., 3], 0.0, 1.0)
    _require_binary("cand.reachable[index=4]", cand[..., 4])
    _require_binary("cand.real_candidate[index=5]", cand[..., 5])
    _require_range(
        "cand.nearest_robot_distance[index=8]", cand[..., 8], 0.0, 1.0
    )
    _require_range("cand.bearing_cos[index=9]", cand[..., 9], -1.0, 1.0)
    _require_range("cand.bearing_sin[index=10]", cand[..., 10], -1.0, 1.0)
    _require_range("cand.openness[index=11]", cand[..., 11], 0.0, 1.0)
    _require_range("global_map", global_map, 0.0, 1.0)
    _require_range("scalars", scalars, 0.0, 1.0)
    _require_binary("robot_type", robot_type)
    one_hot_invalid = robot_type.sum(dim=-1) != 1
    if bool(one_hot_invalid.any()):
        raise VendorObservationSchemaError(
            "robot_type must be exact one-hot with last-dimension sum 1; "
            f"offending indices {_format_indices(one_hot_invalid)}"
        )
    _require_range("scan", scan, 0.0, 1.0)

    shared_source = cand[..., CANDIDATE_SOURCE_INDICES]
    shared_difference = _bitwise_difference_from_first_robot(shared_source)
    if bool(shared_difference.any()):
        raise VendorObservationSchemaError(
            "cand shared candidate features at source indices "
            f"{CANDIDATE_SOURCE_INDICES} must be bitwise equal across robot rows; "
            f"offending projected indices {_format_indices(shared_difference)}"
        )

    idle_invalid = ~mask[..., candidate_count]
    if bool(idle_invalid.any()):
        raise VendorObservationSchemaError(
            "mask external IDLE column must be true for every environment and robot; "
            f"offending indices {_format_indices(idle_invalid)}"
        )

    candidate_valid_source = mask[..., :candidate_count]
    reachable = cand[..., 4] == 1
    real_candidate = cand[..., 5] == 1
    implication_invalid = candidate_valid_source & ~(reachable & real_candidate)
    if bool(implication_invalid.any()):
        raise VendorObservationSchemaError(
            "mask candidate_valid_mask must be a subset of "
            "(cand.reachable & cand.real_candidate); offending indices "
            f"{_format_indices(implication_invalid)}"
        )

    pair_features = cand[..., PAIR_SOURCE_INDICES].clone()
    candidate_features = cand[:, 0, :, CANDIDATE_SOURCE_INDICES].clone()
    candidate_slot_mask = (candidate_features[..., 1] == 1).clone()
    candidate_valid_mask = candidate_valid_source.clone()
    map_features = global_map[:, STABLE_MAP_CHANNELS, :, :].clone()

    return CandidateDecisionSnapshot(
        pair_features=pair_features,
        candidate_features=candidate_features,
        candidate_slot_mask=candidate_slot_mask,
        candidate_valid_mask=candidate_valid_mask,
        map_features=map_features,
        scalars=scalars.clone(),
        robot_type=robot_type.clone(),
        scan=scan.clone(),
    )
