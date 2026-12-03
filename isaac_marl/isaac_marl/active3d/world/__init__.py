"""OWNER: TERRA — 3D world reconstruction / layered occupancy (stub; not implemented).

Placeholder for the active3d ``world`` subpackage. Implement per the frozen contracts in
``docs/agents/contracts/``. Until implemented, any attribute access raises ``NotImplementedError``;
downstream roles develop against ``isaac_marl.active3d.synthetic``.
"""

__all__: list = []


def __getattr__(name: str):
    raise NotImplementedError(
        "active3d.world is a stub owned by TERRA; not implemented yet "
        "(see docs/agents/AGENT_ROSTER.md and docs/agents/contracts/)"
    )
