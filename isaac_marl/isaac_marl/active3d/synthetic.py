"""OWNER: BOOTSTRAP (frozen interface layer; change only via a CCR).

Deterministic synthetic generators that emit **contract-valid** fake tensors for
C1-C3. Their purpose is parallel development: a downstream role (CENTRAL, CTDE,
EVAL, ...) can build and test against these fakes while the real upstream module
(WORLD / PERCEPT / SIM) is still unfinished.

Every generator is a pure function of its keyword arguments. The same ``seed``
always yields byte-identical tensors (draws happen on a seeded CPU generator in a
fixed order, then move to the requested device).

- :func:`make_synthetic_snapshot`        -> :class:`~.contracts.Decision3DSnapshot` (C1)
- :func:`make_synthetic_step_result`     -> :class:`~.contracts.Decision3DStepResult` (C2)
- :func:`make_synthetic_external_actions` -> ``(B, R)`` int64 actions in ``[0, K]`` (C2)
- :func:`make_synthetic_ctde_observation` -> :class:`~.contracts.CTDEObservation` (C3)
"""

from __future__ import annotations

import math

import torch

from . import contracts as C
from .contracts import (
    CTDEObservation,
    Decision3DSnapshot,
    Decision3DStepResult,
)


def _agent_keys(robots: int) -> list[str]:
    return [f"robot_{index}" for index in range(robots)]


def make_synthetic_snapshot(
    *,
    batch: int = 2,
    layers: int = C.DEFAULT_LAYERS,
    seed: int = 0,
    device: str | torch.device = "cpu",
    dtype: torch.dtype = torch.float32,
) -> Decision3DSnapshot:
    """Return a contract-valid :class:`Decision3DSnapshot` (C1).

    Deterministic: identical ``seed`` (and shape args) => identical tensors.
    Passes :func:`~.contracts.validate_decision3d_snapshot` for the given
    ``layers``.
    """

    if batch < 1:
        raise ValueError("batch must be >= 1")
    if layers < 1:
        raise ValueError("layers must be >= 1")

    generator = torch.Generator(device="cpu").manual_seed(int(seed))
    robots, candidates = C.R, C.K

    def rand(*shape: int) -> torch.Tensor:
        return torch.rand(shape, generator=generator, dtype=dtype)

    # ---- candidate_features (B, K, 6) ----
    info_gain = rand(batch, candidates)
    real = (rand(batch, candidates) > 0.15).to(dtype)
    real[:, 0] = 1.0  # guarantee at least one real candidate per env
    nearest = rand(batch, candidates)
    openness = rand(batch, candidates)
    candidate_layer = (rand(batch, candidates) * layers).floor().clamp_(0, layers - 1)
    layer_idx_norm = candidate_layer / max(layers - 1, 1)
    is_stair = (rand(batch, candidates) > 0.85).to(dtype)
    candidate_features = torch.stack(
        [info_gain, real, nearest, openness, layer_idx_norm, is_stair], dim=-1
    )

    slot = real == 1  # (B, K) bool
    candidate_slot_mask = slot.clone()

    # ---- candidate_valid_mask (B, R, K): subset of slot ----
    valid = slot.unsqueeze(1) & (rand(batch, robots, candidates) > 0.30)

    # ---- pair_features (B, R, K, 8) ----
    rel_x = rand(batch, robots, candidates) * 2 - 1
    rel_y = rand(batch, robots, candidates) * 2 - 1
    path_cost = rand(batch, robots, candidates)
    reachable = valid.to(dtype)
    theta = rand(batch, robots, candidates) * (2.0 * math.pi)
    bearing_cos = torch.cos(theta)
    bearing_sin = torch.sin(theta)
    robot_layer = (torch.arange(robots, dtype=dtype) % layers).view(1, robots, 1)
    same_layer = (candidate_layer.unsqueeze(1) == robot_layer).to(dtype)
    layer_transitions = (1.0 - same_layer) * 0.5  # one transition -> 1/2
    pair_features = torch.stack(
        [
            rel_x, rel_y, path_cost, reachable,
            bearing_cos, bearing_sin, same_layer, layer_transitions,
        ],
        dim=-1,
    )

    # ---- map_features (B, 4L, H, W) ----
    map_features = rand(batch, C.MAP_CHANNELS_PER_LAYER * layers, C.H, C.W)

    # ---- scalars (B, R, 4) ----
    scalars = rand(batch, robots, C.SCALAR_DIM)

    # ---- robot_type (B, R, 2): last robot is the Stretch (type 1), rest LoCoBot ----
    type_index = torch.zeros(robots, dtype=torch.long)
    type_index[-1] = 1
    robot_type = torch.zeros(batch, robots, C.ROBOT_TYPE_DIM, dtype=dtype)
    robot_type[:, torch.arange(robots), type_index] = 1.0

    # ---- scan (B, R, 16) ----
    scan = rand(batch, robots, C.SCAN_DIM)

    snapshot = Decision3DSnapshot(
        pair_features=pair_features.to(device=device),
        candidate_features=candidate_features.to(device=device),
        candidate_slot_mask=candidate_slot_mask.to(device=device),
        candidate_valid_mask=valid.to(device=device),
        map_features=map_features.to(device=device),
        scalars=scalars.to(device=device),
        robot_type=robot_type.to(device=device),
        scan=scan.to(device=device),
    )
    return snapshot


def make_synthetic_external_actions(
    *,
    batch: int = 2,
    robots: int = C.R,
    seed: int = 0,
    device: str | torch.device = "cpu",
) -> torch.Tensor:
    """Return a contract-valid ``(B, R)`` int64 action tensor in ``[0, K]`` (C2)."""

    generator = torch.Generator(device="cpu").manual_seed(int(seed))
    actions = torch.randint(
        0, C.K + 1, (batch, robots), generator=generator, dtype=torch.int64
    )
    return actions.to(device=device)


def make_synthetic_step_result(
    *,
    batch: int = 2,
    robots: int = C.R,
    seed: int = 0,
    device: str | torch.device = "cpu",
    dtype: torch.dtype = torch.float32,
) -> Decision3DStepResult:
    """Return a contract-valid :class:`Decision3DStepResult` (C2)."""

    generator = torch.Generator(device="cpu").manual_seed(int(seed))

    def rand(*shape: int) -> torch.Tensor:
        return torch.rand(shape, generator=generator, dtype=dtype)

    reward = (rand(batch, robots) * 2 - 1).to(device=device)
    terminated = (rand(batch) > 0.5).to(device=device)
    truncated = (rand(batch) > 0.5).to(device=device)
    metrics = {
        "coverage": rand(batch).to(device=device),
        "delta_area": rand(batch).to(device=device),
        "distance_per_robot": rand(batch, robots).to(device=device),
        "collision_per_robot": rand(batch, robots).to(device=device),
        "invalid_selection_per_robot": rand(batch, robots).to(device=device),
        "idle_per_robot": rand(batch, robots).to(device=device),
        "round_time": rand(batch).to(device=device),
        "layer_of_robot": torch.zeros(batch, robots, dtype=dtype, device=device),
    }
    return Decision3DStepResult(
        reward_per_robot=reward,
        terminated=terminated,
        truncated=truncated,
        metrics=metrics,
    )


def make_synthetic_ctde_observation(
    *,
    batch: int = 2,
    robots: int = C.R,
    obs_dim: int = 64,
    state_dim: int = 128,
    candidates: int = C.K,
    seed: int = 0,
    device: str | torch.device = "cpu",
    dtype: torch.dtype = torch.float32,
    snapshot: Decision3DSnapshot | None = None,
) -> CTDEObservation:
    """Return a contract-valid :class:`CTDEObservation` (C3).

    If ``snapshot`` is given, the per-robot candidate columns of ``action_mask``
    are copied from ``snapshot.candidate_valid_mask`` so the result cross-checks
    against that snapshot; otherwise a deterministic feasible mask is generated.
    """

    generator = torch.Generator(device="cpu").manual_seed(int(seed))

    def rand(*shape: int) -> torch.Tensor:
        return torch.rand(shape, generator=generator, dtype=dtype)

    keys = _agent_keys(robots)
    actor_obs = {key: rand(batch, obs_dim).to(device=device) for key in keys}
    state = rand(batch, state_dim).to(device=device)

    action_mask: dict[str, torch.Tensor] = {}
    for index, key in enumerate(keys):
        mask = torch.zeros(batch, candidates + 1, dtype=torch.bool)
        if snapshot is not None:
            mask[:, :candidates] = snapshot.candidate_valid_mask[:, index, :].to("cpu")
        else:
            mask[:, :candidates] = rand(batch, candidates) > 0.30
        mask[:, candidates] = True  # IDLE always feasible
        action_mask[key] = mask.to(device=device)

    return CTDEObservation(actor_obs=actor_obs, state=state, action_mask=action_mask)
