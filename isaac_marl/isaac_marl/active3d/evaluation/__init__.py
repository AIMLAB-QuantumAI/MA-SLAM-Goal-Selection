"""OWNER: SCRIBE — 3D evaluation / metrics aggregation (stub; not implemented).

Placeholder. Aggregates per-episode metrics for model selection (validation 60) and final reporting
(held-out 16) per the C5 split discipline. Implement per ``docs/agents/contracts/``. Until
implemented, any attribute access raises ``NotImplementedError``.
"""

__all__: list = []


def __getattr__(name: str):
    raise NotImplementedError(
        "active3d.evaluation is a stub owned by SCRIBE; not implemented yet "
        "(see docs/agents/AGENT_ROSTER.md and docs/agents/contracts/)"
    )
