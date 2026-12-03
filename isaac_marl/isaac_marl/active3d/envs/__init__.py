"""OWNER: ENVOY — ActiveExploration3DEnv (contract C2) + rollout core (stub; not implemented).

Placeholder for the active3d ``envs`` subpackage. The env takes an ``IsaacBackend`` (contract C7) as
a constructor argument, default ``NullIsaacBackend``, so CPU tests need no Isaac. Implement per the
frozen contracts in ``docs/agents/contracts/`` (C1 snapshot out, C2 env API, no auto-reset). Until
implemented, any attribute access raises ``NotImplementedError``.
"""

__all__: list = []


def __getattr__(name: str):
    raise NotImplementedError(
        "active3d.envs is a stub owned by ENVOY; not implemented yet "
        "(see docs/agents/AGENT_ROSTER.md and docs/agents/contracts/)"
    )
