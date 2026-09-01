"""Lift the production single-layer physical observation into frozen C1.

The physical candidate provider deliberately emits the compact protected TASK-006/vendor feature
layout.  This module is the project-owned boundary that appends the C1-only 3D fields before the
observation enters an active3d trainer.  It launches no simulator and mutates no input tensor.
"""
from __future__ import annotations

import math
from typing import Sequence

import torch

from ...active3d.contracts import (
    D_NORM,
    Decision3DSnapshot,
    validate_decision3d_snapshot,
)
from ..rrt_marl_vendor.observation_snapshot import CandidateDecisionSnapshot
from .errors import Isaac3DContractError


def _fraction(value: float, name: str) -> float:
    number = float(value)
    if not math.isfinite(number) or not 0.0 <= number <= 1.0:
        raise Isaac3DContractError(f"{name} must be finite and in [0,1]")
    return number


def build_physical_decision3d_snapshot(
    compact: CandidateDecisionSnapshot,
    *,
    known_fraction: float,
    elapsed_fraction: float,
    cumulative_distance_m: Sequence[float] | torch.Tensor,
) -> Decision3DSnapshot:
    """Return one validated L=1 C1 snapshot from a production physical observation.

    All robots and candidates are on the ground layer in this initial 3D phase, hence real
    candidates receive ``same_layer=1`` and all layer-transition, layer-index, portal, and current
    layer fields are zero.  C1 scalar fields are assembled explicitly instead of reusing the compact
    provider's qualification-only scalar diagnostics.
    """

    if not isinstance(compact, CandidateDecisionSnapshot):
        raise Isaac3DContractError("compact must be a CandidateDecisionSnapshot")
    expected = {
        "pair_features": (1, 4, 32, 6),
        "candidate_features": (1, 32, 4),
        "candidate_slot_mask": (1, 32),
        "candidate_valid_mask": (1, 4, 32),
        "map_features": (1, 4, 128, 128),
        "scalars": (1, 4, 3),
        "robot_type": (1, 4, 2),
        "scan": (1, 4, 16),
    }
    for name, shape in expected.items():
        value = getattr(compact, name, None)
        if not isinstance(value, torch.Tensor) or tuple(value.shape) != shape:
            actual = None if not isinstance(value, torch.Tensor) else tuple(value.shape)
            raise Isaac3DContractError(f"compact.{name} shape must be {shape}, got {actual}")

    dtype = compact.pair_features.dtype
    device = compact.pair_features.device
    pair = torch.zeros((1, 4, 32, 8), dtype=dtype, device=device)
    pair[..., :6] = compact.pair_features
    pair[..., 6] = compact.candidate_slot_mask[:, None, :].to(dtype)

    candidate = torch.zeros((1, 32, 6), dtype=dtype, device=device)
    candidate[..., :4] = compact.candidate_features

    distance = torch.as_tensor(cumulative_distance_m, dtype=dtype, device=device)
    if tuple(distance.shape) != (4,) or not bool(torch.isfinite(distance).all()):
        raise Isaac3DContractError("cumulative_distance_m must contain four finite values")
    if bool((distance < 0).any()):
        raise Isaac3DContractError("cumulative_distance_m must be non-negative")
    scalars = torch.zeros((1, 4, 4), dtype=dtype, device=device)
    scalars[..., 0] = _fraction(known_fraction, "known_fraction")
    scalars[..., 1] = _fraction(elapsed_fraction, "elapsed_fraction")
    scalars[0, :, 2] = (distance / D_NORM).clamp(max=1.0)

    snapshot = Decision3DSnapshot(
        pair_features=pair,
        candidate_features=candidate,
        candidate_slot_mask=compact.candidate_slot_mask,
        candidate_valid_mask=compact.candidate_valid_mask,
        map_features=compact.map_features,
        scalars=scalars,
        robot_type=compact.robot_type,
        scan=compact.scan,
    )
    try:
        validate_decision3d_snapshot(snapshot, layers=1)
    except Exception as exc:
        raise Isaac3DContractError(f"physical observation violates C1: {exc}") from exc
    return snapshot


__all__ = ["build_physical_decision3d_snapshot"]
