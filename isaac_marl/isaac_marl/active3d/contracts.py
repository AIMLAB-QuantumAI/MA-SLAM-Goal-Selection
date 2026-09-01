"""OWNER: BOOTSTRAP (frozen interface layer; change only via a CCR).

Frozen data contracts C1-C3 for the Isaac Lab 3D active-exploration stack, as
dataclasses plus validators. This module is deliberately dependency-light: it
imports only ``torch`` and the standard library. It MUST NOT import ``isaaclab``
or any Isaac runtime, so it stays importable on a plain CPU environment and can
be used by every downstream role (CENTRAL, CTDE, SIM, WORLD, PERCEPT, ...).

Authoritative prose lives in ``docs/agents/contracts/`` (C1..C5). If code and doc
disagree, that is a bug: file a CCR, do not silently diverge.

- C1: :class:`Decision3DSnapshot` + :func:`validate_decision3d_snapshot`
- C2: :class:`Decision3DStepResult` + :func:`validate_step_result`
       (+ :class:`ActiveExploration3DEnvProtocol`, :data:`REQUIRED_METRIC_KEYS`)
- C3: :class:`CTDEObservation` + :func:`validate_ctde_observation`
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import torch


# --------------------------------------------------------------------------- #
# C1 constants (frozen)                                                         #
# --------------------------------------------------------------------------- #
R: int = 4          # robots per environment
K: int = 32         # candidate slots; action index K == IDLE
H: int = 128        # occupancy map height (cells)
W: int = 128        # occupancy map width (cells)
CELL3D: float = 0.20        # metres per 3D occupancy cell
DEFAULT_LAYERS: int = 1     # default number of vertical layers (floors)
D_NORM: float = 18.0        # canonical distance normaliser (metres)

IDLE_ACTION: int = K        # the IDLE action index

PAIR_FEATURE_DIM: int = 8
CANDIDATE_FEATURE_DIM: int = 6
MAP_CHANNELS_PER_LAYER: int = 4
SCALAR_DIM: int = 4
ROBOT_TYPE_DIM: int = 2
SCAN_DIM: int = 16

PAIR_FEATURE_NAMES: tuple[str, ...] = (
    "rel_x", "rel_y", "path_cost", "reachable",
    "bearing_cos", "bearing_sin", "same_layer", "layer_transitions",
)
CANDIDATE_FEATURE_NAMES: tuple[str, ...] = (
    "info_gain_norm", "real_candidate", "nearest_robot_dist",
    "openness", "layer_idx", "is_stair_portal",
)
MAP_LAYER_CHANNEL_NAMES: tuple[str, ...] = ("free", "unknown", "occupied", "robots")
SCALAR_NAMES: tuple[str, ...] = (
    "known_frac", "frac_time", "total_dist_norm", "cur_layer_norm",
)

# C2
REQUIRED_METRIC_KEYS: tuple[str, ...] = (
    "coverage",
    "delta_area",
    "distance_per_robot",
    "collision_per_robot",
    "invalid_selection_per_robot",
    "idle_per_robot",
    "round_time",
    "layer_of_robot",
)

CONTRACT_VERSIONS: dict[str, str] = {
    "C1": "v1", "C2": "v1", "C3": "v1", "C4": "v1", "C5": "v1",
    # C6 (robot_spec, TERRA) is DRAFT — field spec not yet provided (see docs C6_robot_spec.md).
    "C6": "draft", "C7": "v1",
}

_FLOAT_DTYPES = (torch.float32, torch.float64)


class ContractViolation(Exception):
    """Raised when a value violates a frozen C1-C3 contract."""


# --------------------------------------------------------------------------- #
# Small validation helpers                                                      #
# --------------------------------------------------------------------------- #
def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ContractViolation(message)


def _require_tensor(name: str, value: object) -> torch.Tensor:
    if not isinstance(value, torch.Tensor):
        raise ContractViolation(f"{name} must be a torch.Tensor, got {type(value).__name__}")
    return value


def _require_shape(name: str, tensor: torch.Tensor, expected: tuple[int, ...]) -> None:
    actual = tuple(tensor.shape)
    if actual != expected:
        raise ContractViolation(f"{name} shape must be {expected}, got {actual}")


def _require_finite(name: str, tensor: torch.Tensor) -> None:
    if not bool(torch.isfinite(tensor).all()):
        raise ContractViolation(f"{name} contains non-finite (NaN/Inf) values")


def _require_binary(name: str, tensor: torch.Tensor) -> None:
    if bool(((tensor != 0) & (tensor != 1)).any()):
        raise ContractViolation(f"{name} must contain only exact binary values 0 or 1")


def _require_range(name: str, tensor: torch.Tensor, lo: float, hi: float) -> None:
    if bool(((tensor < lo) | (tensor > hi)).any()):
        raise ContractViolation(f"{name} must lie in [{lo}, {hi}]")


def _require_nonneg(name: str, tensor: torch.Tensor) -> None:
    if bool((tensor < 0).any()):
        raise ContractViolation(f"{name} must be >= 0")


# --------------------------------------------------------------------------- #
# C1 - Decision3DSnapshot                                                       #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Decision3DSnapshot:
    """One shared 3D decision observation (contract C1).

    ``frozen=True`` prevents field rebinding; it does not deep-freeze the tensors.
    All floating fields share one dtype (float32 or float64) and one device; both
    masks are bool. See ``docs/agents/contracts/C1_decision_snapshot.md``.
    """

    pair_features: torch.Tensor        # (B, R, K, 8) float
    candidate_features: torch.Tensor   # (B, K, 6)    float
    candidate_slot_mask: torch.Tensor  # (B, K)       bool
    candidate_valid_mask: torch.Tensor # (B, R, K)    bool
    map_features: torch.Tensor         # (B, 4*L, H, W) float
    scalars: torch.Tensor              # (B, R, 4)    float
    robot_type: torch.Tensor           # (B, R, 2)    float
    scan: torch.Tensor                 # (B, R, 16)   float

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
    def layer_count(self) -> int:
        return int(self.map_features.shape[1]) // MAP_CHANNELS_PER_LAYER

    @property
    def dtype(self) -> torch.dtype:
        return self.pair_features.dtype

    @property
    def device(self) -> torch.device:
        return self.pair_features.device


def validate_decision3d_snapshot(snap: Decision3DSnapshot, *, layers: int) -> None:
    """Validate a :class:`Decision3DSnapshot` against contract C1.

    Checks (all raise :class:`ContractViolation` on failure): types, single
    device, single floating dtype, exact shapes for the inferred batch ``B`` and
    ``layers``, finiteness, the subset invariant
    ``candidate_valid_mask ⊆ candidate_slot_mask[:, None, :]``, and the documented
    per-field value domains. Feasibility is guaranteed by IDLE (C2), so an
    all-invalid ``(b, r)`` row is legal and is NOT rejected.
    """

    if not isinstance(snap, Decision3DSnapshot):
        raise ContractViolation(f"snap must be Decision3DSnapshot, got {type(snap).__name__}")
    if isinstance(layers, bool) or not isinstance(layers, int) or layers < 1:
        raise ContractViolation("layers must be an int >= 1")

    pair = _require_tensor("pair_features", snap.pair_features)
    cand = _require_tensor("candidate_features", snap.candidate_features)
    slot = _require_tensor("candidate_slot_mask", snap.candidate_slot_mask)
    valid = _require_tensor("candidate_valid_mask", snap.candidate_valid_mask)
    maps = _require_tensor("map_features", snap.map_features)
    scalars = _require_tensor("scalars", snap.scalars)
    robot_type = _require_tensor("robot_type", snap.robot_type)
    scan = _require_tensor("scan", snap.scan)

    batch = int(pair.shape[0])
    _require(batch >= 1, "batch size B must be >= 1")

    float_fields = {
        "pair_features": pair,
        "candidate_features": cand,
        "map_features": maps,
        "scalars": scalars,
        "robot_type": robot_type,
        "scan": scan,
    }
    bool_fields = {"candidate_slot_mask": slot, "candidate_valid_mask": valid}

    # device consistency
    device = pair.device
    for name, tensor in {**float_fields, **bool_fields}.items():
        if tensor.device != device:
            raise ContractViolation(f"{name} device {tensor.device} != {device}")

    # dtype consistency
    fdtype = pair.dtype
    if fdtype not in _FLOAT_DTYPES:
        raise ContractViolation(
            f"floating dtype must be float32 or float64, got {fdtype}"
        )
    for name, tensor in float_fields.items():
        if tensor.dtype != fdtype:
            raise ContractViolation(
                f"{name} dtype {tensor.dtype} != shared floating dtype {fdtype}"
            )
    for name, tensor in bool_fields.items():
        if tensor.dtype != torch.bool:
            raise ContractViolation(f"{name} dtype must be torch.bool, got {tensor.dtype}")

    # exact shapes
    _require_shape("pair_features", pair, (batch, R, K, PAIR_FEATURE_DIM))
    _require_shape("candidate_features", cand, (batch, K, CANDIDATE_FEATURE_DIM))
    _require_shape("candidate_slot_mask", slot, (batch, K))
    _require_shape("candidate_valid_mask", valid, (batch, R, K))
    _require_shape(
        "map_features", maps, (batch, MAP_CHANNELS_PER_LAYER * layers, H, W)
    )
    _require_shape("scalars", scalars, (batch, R, SCALAR_DIM))
    _require_shape("robot_type", robot_type, (batch, R, ROBOT_TYPE_DIM))
    _require_shape("scan", scan, (batch, R, SCAN_DIM))

    # finiteness
    for name, tensor in float_fields.items():
        _require_finite(name, tensor)

    # subset invariant: valid implies slot
    leak = valid & ~slot.unsqueeze(1)
    if bool(leak.any()):
        raise ContractViolation(
            "candidate_valid_mask must be a subset of candidate_slot_mask[:, None, :]"
        )

    # pair_features domains
    _require_nonneg("pair_features[path_cost]", pair[..., 2])
    _require_binary("pair_features[reachable]", pair[..., 3])
    _require_range("pair_features[bearing_cos]", pair[..., 4], -1.0, 1.0)
    _require_range("pair_features[bearing_sin]", pair[..., 5], -1.0, 1.0)
    _require_binary("pair_features[same_layer]", pair[..., 6])
    _require_nonneg("pair_features[layer_transitions]", pair[..., 7])

    # candidate_features domains
    _require_range("candidate_features[info_gain_norm]", cand[..., 0], 0.0, 1.0)
    _require_binary("candidate_features[real_candidate]", cand[..., 1])
    _require_range("candidate_features[nearest_robot_dist]", cand[..., 2], 0.0, 1.0)
    _require_range("candidate_features[openness]", cand[..., 3], 0.0, 1.0)
    _require_range("candidate_features[layer_idx]", cand[..., 4], 0.0, 1.0)
    _require_binary("candidate_features[is_stair_portal]", cand[..., 5])

    # candidate_slot_mask must equal (real_candidate == 1)
    if bool((slot != (cand[..., 1] == 1)).any()):
        raise ContractViolation(
            "candidate_slot_mask must equal (candidate_features[..., real_candidate] == 1)"
        )

    # remaining domains
    _require_range("map_features", maps, 0.0, 1.0)
    _require_range("scalars", scalars, 0.0, 1.0)
    _require_binary("robot_type", robot_type)
    if bool((robot_type.sum(dim=-1) != 1).any()):
        raise ContractViolation("robot_type must be exact one-hot (last-dim sum == 1)")
    _require_range("scan", scan, 0.0, 1.0)


# --------------------------------------------------------------------------- #
# C2 - env step result + env protocol                                          #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Decision3DStepResult:
    """Result of one 3D env step (contract C2)."""

    reward_per_robot: torch.Tensor  # (B, R) float
    terminated: torch.Tensor        # (B,)   bool
    truncated: torch.Tensor         # (B,)   bool
    metrics: Mapping[str, torch.Tensor]

    @property
    def batch_size(self) -> int:
        return int(self.reward_per_robot.shape[0])


@runtime_checkable
class ActiveExploration3DEnvProtocol(Protocol):
    """Structural interface for the 3D env (contract C2). Implemented by SIM.

    No auto-reset: a terminal step returns the terminal snapshot; the next
    episode begins only on an explicit ``reset``.
    """

    def reset(self, scenario_ids: object) -> Decision3DSnapshot:  # pragma: no cover
        ...

    def step(
        self, external_actions: torch.Tensor
    ) -> tuple[Decision3DSnapshot, Decision3DStepResult]:  # pragma: no cover
        ...


def validate_step_result(result: Decision3DStepResult, *, robots: int = R) -> None:
    """Validate a :class:`Decision3DStepResult` against contract C2."""

    if not isinstance(result, Decision3DStepResult):
        raise ContractViolation(
            f"result must be Decision3DStepResult, got {type(result).__name__}"
        )
    reward = _require_tensor("reward_per_robot", result.reward_per_robot)
    terminated = _require_tensor("terminated", result.terminated)
    truncated = _require_tensor("truncated", result.truncated)

    batch = int(reward.shape[0])
    _require(batch >= 1, "batch size B must be >= 1")

    if reward.dtype not in _FLOAT_DTYPES:
        raise ContractViolation(
            f"reward_per_robot dtype must be float32/float64, got {reward.dtype}"
        )
    _require_shape("reward_per_robot", reward, (batch, robots))
    _require_finite("reward_per_robot", reward)

    if terminated.dtype != torch.bool:
        raise ContractViolation(f"terminated dtype must be bool, got {terminated.dtype}")
    if truncated.dtype != torch.bool:
        raise ContractViolation(f"truncated dtype must be bool, got {truncated.dtype}")
    _require_shape("terminated", terminated, (batch,))
    _require_shape("truncated", truncated, (batch,))

    device = reward.device
    for name, tensor in {"terminated": terminated, "truncated": truncated}.items():
        if tensor.device != device:
            raise ContractViolation(f"{name} device {tensor.device} != {device}")

    if not isinstance(result.metrics, Mapping):
        raise ContractViolation("metrics must be a mapping of str -> torch.Tensor")
    missing = [key for key in REQUIRED_METRIC_KEYS if key not in result.metrics]
    if missing:
        raise ContractViolation(f"metrics missing required keys: {missing}")
    for key in REQUIRED_METRIC_KEYS:
        tensor = _require_tensor(f"metrics[{key!r}]", result.metrics[key])
        _require_finite(f"metrics[{key!r}]", tensor)
        if tensor.device != device:
            raise ContractViolation(f"metrics[{key!r}] device {tensor.device} != {device}")


# --------------------------------------------------------------------------- #
# C3 - CTDE projection                                                          #
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class CTDEObservation:
    """Per-actor observation, shared state, and action mask (contract C3)."""

    actor_obs: Mapping[str, torch.Tensor]    # each (B, OBS_DIM) float
    state: torch.Tensor                      # (B, STATE_DIM)    float
    action_mask: Mapping[str, torch.Tensor]  # each (B, K+1)     bool


def validate_ctde_observation(
    ctde: CTDEObservation,
    snap: Decision3DSnapshot | None = None,
    *,
    robots: int = R,
    candidates: int = K,
) -> None:
    """Validate a :class:`CTDEObservation` against contract C3.

    When ``snap`` is supplied, additionally cross-checks that each robot's
    ``action_mask[:, :K]`` equals that robot's ``candidate_valid_mask``. Actor
    keys are matched to robot indices ``0..robots-1`` in sorted-key order.
    """

    if not isinstance(ctde, CTDEObservation):
        raise ContractViolation(
            f"ctde must be CTDEObservation, got {type(ctde).__name__}"
        )
    if not isinstance(ctde.actor_obs, Mapping) or not isinstance(ctde.action_mask, Mapping):
        raise ContractViolation("actor_obs and action_mask must be mappings")

    obs_keys = sorted(ctde.actor_obs.keys())
    mask_keys = sorted(ctde.action_mask.keys())
    if obs_keys != mask_keys:
        raise ContractViolation(
            f"actor_obs keys {obs_keys} must equal action_mask keys {mask_keys}"
        )
    if len(obs_keys) != robots:
        raise ContractViolation(
            f"expected {robots} actor keys, got {len(obs_keys)}: {obs_keys}"
        )

    state = _require_tensor("state", ctde.state)
    if state.ndim != 2:
        raise ContractViolation(f"state must be 2-D (B, STATE_DIM), got shape {tuple(state.shape)}")
    if state.dtype not in _FLOAT_DTYPES:
        raise ContractViolation(f"state dtype must be float32/float64, got {state.dtype}")
    batch = int(state.shape[0])
    _require_finite("state", state)
    device = state.device

    for index, key in enumerate(obs_keys):
        obs = _require_tensor(f"actor_obs[{key!r}]", ctde.actor_obs[key])
        if obs.ndim != 2 or int(obs.shape[0]) != batch:
            raise ContractViolation(
                f"actor_obs[{key!r}] must be (B={batch}, OBS_DIM), got {tuple(obs.shape)}"
            )
        if obs.dtype not in _FLOAT_DTYPES:
            raise ContractViolation(f"actor_obs[{key!r}] dtype must be float, got {obs.dtype}")
        _require_finite(f"actor_obs[{key!r}]", obs)
        if obs.device != device:
            raise ContractViolation(f"actor_obs[{key!r}] device {obs.device} != {device}")

        mask = _require_tensor(f"action_mask[{key!r}]", ctde.action_mask[key])
        _require_shape(f"action_mask[{key!r}]", mask, (batch, candidates + 1))
        if mask.dtype != torch.bool:
            raise ContractViolation(f"action_mask[{key!r}] dtype must be bool, got {mask.dtype}")
        if mask.device != device:
            raise ContractViolation(f"action_mask[{key!r}] device {mask.device} != {device}")
        if not bool(mask[:, candidates].all()):
            raise ContractViolation(
                f"action_mask[{key!r}][:, K] (IDLE) must be True for every environment"
            )
        if snap is not None:
            expected = snap.candidate_valid_mask[:, index, :]
            if bool((mask[:, :candidates] != expected).any()):
                raise ContractViolation(
                    f"action_mask[{key!r}][:, :K] must equal candidate_valid_mask for robot {index}"
                )
