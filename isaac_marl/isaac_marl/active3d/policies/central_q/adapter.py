"""OWNER: PILOT — C1 ``Decision3DSnapshot`` -> vendor ``CandidateDecisionSnapshot`` adapter (V-18).

The centralized joint-Q path reuses the protected TASK-017/018 learning code **unchanged**. That
code (``learning/factorized_joint_q.py``) is written against the vendor
``integrations.rrt_marl_vendor.observation_snapshot.CandidateDecisionSnapshot`` and its
``_validate_snapshot_contract`` does an ``isinstance`` check against that exact class. So the adapter
must produce a genuine ``CandidateDecisionSnapshot`` instance.

**Discrepancy note.** The task brief referenced a helper ``to_candidate_decision_snapshot`` in
``active3d/contracts.py``; no such function exists (grep: 0 hits) and ``active3d/contracts.py`` is the
BOOTSTRAP-owned frozen layer PILOT may not edit. This adapter (PILOT-owned) provides the conversion
instead — approved by the maintainer to live here rather than via a CCR against the frozen contract.

**Copy-free.** Because C1 is a deliberate superset of the vendor snapshot with index-for-index
front-aligned features (C1 §"Relationship to the vendor CandidateDecisionSnapshot"), the conversion
is a pure **slice/repack** — no tensor is cloned. The resulting vendor snapshot shares storage with
the C1 snapshot:

| vendor field | C1 source | note |
|---|---|---|
| ``pair_features (B,R,K,6)``      | ``pair_features[..., :6]``      | rel_x, rel_y, path_cost, reachable, bearing_cos, bearing_sin (same order) |
| ``candidate_features (B,K,4)``   | ``candidate_features[..., :4]`` | info_gain, real_candidate, nearest_robot_dist, openness (same order) |
| ``candidate_slot_mask (B,K)``    | identical                        | bool |
| ``candidate_valid_mask (B,R,K)`` | identical                        | bool, subset of slot |
| ``map_features (B,4,128,128)``   | identical (**requires L=1**)     | free, unknown, occupied, robots |
| ``scalars (B,R,3)``              | ``scalars[..., :3]``            | drops C1 ``cur_layer_norm`` |
| ``robot_type (B,R,2)``, ``scan (B,R,16)`` | identical               | unchanged |

**L=1 requirement.** The vendor contract fixes ``map_features`` at 4 channels (one layer). The 3D
program's Q3=A decision fixes ``L=1``, so 3D-only layer features are constant and dropped. The
adapter asserts ``L==1`` and refuses otherwise (a clear failure, never a silent reshape).

The private ``_validate_snapshot_contract`` is imported for **contract self-validation only** (a
read-only use of a private symbol, documented per the task rules); it is never mutated and the
learning tree is not modified.
"""

from __future__ import annotations

import torch

from ...contracts import MAP_CHANNELS_PER_LAYER, Decision3DSnapshot
from ....integrations.rrt_marl_vendor.observation_snapshot import (
    CandidateDecisionSnapshot,
)
from ....learning.factorized_joint_q import _validate_snapshot_contract

# Vendor snapshot front-slice widths (the vendor consumes these many features).
_VENDOR_PAIR_FEATURES = 6
_VENDOR_CANDIDATE_FEATURES = 4
_VENDOR_SCALARS = 3


class CentralAdapterError(Exception):
    """Raised when a C1 snapshot cannot be adapted to the vendor contract."""


def to_candidate_decision_snapshot(
    snapshot: Decision3DSnapshot,
    *,
    validate: bool = True,
) -> CandidateDecisionSnapshot:
    """Repack a C1 ``Decision3DSnapshot`` into a vendor ``CandidateDecisionSnapshot`` (copy-free).

    Requires ``L == 1`` (``map_features`` must have exactly 4 channels). When ``validate`` is True
    the result is checked against the protected ``_validate_snapshot_contract`` before return, so any
    contract drift fails here rather than deep inside the network forward.
    """

    for name in ("pair_features", "candidate_features", "map_features", "scalars"):
        tensor = getattr(snapshot, name, None)
        if not isinstance(tensor, torch.Tensor):
            raise CentralAdapterError(
                f"snapshot.{name} must be a torch.Tensor; got {type(tensor).__name__}"
            )

    channels = int(snapshot.map_features.shape[1])
    if channels != MAP_CHANNELS_PER_LAYER:
        layers = channels / MAP_CHANNELS_PER_LAYER
        raise CentralAdapterError(
            "central joint-Q adapter requires L=1 (map_features must have exactly "
            f"{MAP_CHANNELS_PER_LAYER} channels); got {channels} channels (L={layers}). "
            "The vendor CandidateDecisionSnapshot contract is single-layer (Q3=A)."
        )

    vendor = CandidateDecisionSnapshot(
        pair_features=snapshot.pair_features[..., :_VENDOR_PAIR_FEATURES],
        candidate_features=snapshot.candidate_features[..., :_VENDOR_CANDIDATE_FEATURES],
        candidate_slot_mask=snapshot.candidate_slot_mask,
        candidate_valid_mask=snapshot.candidate_valid_mask,
        map_features=snapshot.map_features,
        scalars=snapshot.scalars[..., :_VENDOR_SCALARS],
        robot_type=snapshot.robot_type,
        scan=snapshot.scan,
    )

    if validate:
        try:
            _validate_snapshot_contract(vendor)
        except Exception as exc:  # surface as an adapter error with context
            raise CentralAdapterError(
                f"adapted snapshot violates the vendor learning contract: {exc}"
            ) from exc
    return vendor


__all__ = ["CentralAdapterError", "to_candidate_decision_snapshot"]
