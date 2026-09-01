"""active3d — Isaac Lab 3D active-exploration stack (multi-agent workspace).

OWNER: BOOTSTRAP (package root; frozen interface layer).

Two policy paths are built on one shared observation (``Decision3DSnapshot``, contract C1):
centralized exact-matching joint-Q (PILOT ``policies.central_q``) and decentralized CTDE
(PILOT ``policies.ctde``). The frozen interface lives in :mod:`.contracts`; deterministic
contract-valid fake data for parallel development lives in :mod:`.synthetic`.

This module intentionally does **no** heavy import work (no Isaac, no torch at package import).
Import the submodules you need directly, e.g. ``from isaac_marl.active3d import contracts, synthetic``.

Subpackages (see ``docs/agents/AGENT_ROSTER.md`` for write-ownership):

- ``world``       (TERRA)  — 3D world reconstruction / layered occupancy
- ``isaac``       (TERRA)  — Isaac backend isolation (contract C7)
- ``perception``  (ENVOY)  — sensing / lidar / occupancy update
- ``envs``        (ENVOY)  — ActiveExploration3DEnv (contract C2) + rollout core
- ``policies``    (PILOT)  — baseline / central joint-Q / CTDE
- ``telemetry``   (SCRIBE) — run telemetry writer (contract C4)
- ``evaluation``  (SCRIBE) — 3D evaluation / metrics aggregation
"""

__all__ = ["contracts", "synthetic"]
