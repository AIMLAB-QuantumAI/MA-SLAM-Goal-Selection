"""Agent identifiers: 0-based array index <-> ``"agent_001"`` ... ``"agent_128"`` (1-based, three digits)."""
from __future__ import annotations

import re

import numpy as np

MAX_AGENTS = 128

_ID_PATTERN = re.compile(r"agent_([0-9]{3})")


def _is_int(value: object) -> bool:
    # bool is an int subclass and np.bool_ is not, but neither is a meaningful count or index
    return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))


def format_agent_id(index: int) -> str:
    """``0 -> "agent_001"``. ``index`` must be an integer in ``[0, MAX_AGENTS)``."""
    if not _is_int(index) or not 0 <= int(index) < MAX_AGENTS:
        raise ValueError(f"agent index must be an integer in [0, {MAX_AGENTS - 1}], got {index!r}")
    return f"agent_{int(index) + 1:03d}"


def parse_agent_id(agent_id: str) -> int:
    """``"agent_001" -> 0``. Only the canonical spelling (three digits, 001..128) is accepted."""
    match = _ID_PATTERN.fullmatch(agent_id) if isinstance(agent_id, str) else None
    if match is None:
        raise ValueError(f"malformed agent id {agent_id!r}; expected 'agent_001' .. 'agent_{MAX_AGENTS:03d}'")
    number = int(match.group(1))
    if not 1 <= number <= MAX_AGENTS:
        raise ValueError(f"agent id {agent_id!r} is out of range; expected 'agent_001' .. 'agent_{MAX_AGENTS:03d}'")
    return number - 1


def agent_ids(num_agents: int) -> list[str]:
    """``["agent_001", ..., "agent_<n>"]`` for a validated fleet size."""
    return [format_agent_id(i) for i in range(validate_num_agents(num_agents))]


def validate_num_agents(num_agents: object) -> int:
    """Return ``num_agents`` as a plain ``int`` or raise ``ValueError`` unless ``1 <= num_agents <= MAX_AGENTS``.

    Accepted: Python/NumPy integers and NumPy floats that are exactly integral (e.g. taken out of a float array).
    Rejected: ``bool``, Python ``float`` (even ``4.0``: a count must not come from arithmetic by accident), NumPy floats
    with a fractional part, strings, ``None`` and everything else.
    """
    if isinstance(num_agents, np.floating):
        value = float(num_agents)
        if not value.is_integer():
            raise ValueError(f"num_agents must be an integer in [1, {MAX_AGENTS}], got non-integral {num_agents!r}")
        n = int(value)
    elif _is_int(num_agents):
        n = int(num_agents)
    else:
        raise ValueError(
            f"num_agents must be an integer in [1, {MAX_AGENTS}], got {num_agents!r} of type {type(num_agents).__name__}"
        )
    if not 1 <= n <= MAX_AGENTS:
        raise ValueError(f"num_agents must be in [1, {MAX_AGENTS}], got {n}")
    return n
