"""OWNER: PILOT — policy package: baseline / central joint-Q / CTDE.

Three policy paths over the single shared ``Decision3DSnapshot`` (contract C1):

- ``baseline``   — non-learned revenue-heuristic assigner (greedy_sequential / exact); the RRT-band
  reference floor. Reuses ``goal_assignment/`` verbatim.
- ``central_q``  — centralized exact-matching factorized joint-Q (reuses ``learning/`` unchanged).
- ``ctde``       — decentralized CTDE actors (masked pointer + project-owned MAPPO); uses C3.

Subpackages are imported explicitly by the caller (e.g. ``from ...policies.baseline import policy``)
so importing this package never drags in a policy path that is not yet implemented, and never touches
Isaac. Every policy consumes only the frozen contracts in :mod:`..contracts`.
"""

__all__: list = ["baseline", "central_q", "ctde"]
