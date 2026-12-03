"""OWNER: PILOT — decentralized CTDE actors + project_ctde, contract C3 (stub; not implemented).

Placeholder. Implements ``project_ctde(snap) -> CTDEObservation`` (a pure, deterministic function of
the snapshot; contract C3) and the CTDE actors/critic. Implement per
``docs/agents/contracts/C3_ctde_projection.md``. Until implemented, any attribute access raises
``NotImplementedError``.
"""

__all__: list = []


def __getattr__(name: str):
    raise NotImplementedError(
        "active3d.policies.ctde is a stub owned by PILOT; not implemented yet "
        "(see docs/agents/contracts/C3_ctde_projection.md)"
    )
