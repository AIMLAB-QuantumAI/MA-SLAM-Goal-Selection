"""Named reward, fault and communication presets and the override helper behind the ``--*-json`` options (docs/large_scale/SPEC_LARGE_SCALE_ENV.md §9).

``reward_preset``, ``fault_preset`` and ``comm_preset`` return a fresh config object on every call. ``apply_overrides``
lays a mapping of field values (typically parsed from a JSON option) on top of one. This module imports ``env`` for
``RewardConfig``; ``env`` never imports it.
"""
from __future__ import annotations

import dataclasses
from typing import Any, Callable, Dict, Mapping, Optional, Tuple, TypeVar

from env import RewardConfig
from sim2d.comm import CommConfig
from sim2d.faults import FaultConfig

T = TypeVar("T")

_REWARD_PRESETS: Dict[str, Callable[[], RewardConfig]] = {
    "legacy": RewardConfig.legacy,
    "v2": RewardConfig.v2,
    "v2.1": RewardConfig.v2_1,
}

_FAULT_PRESETS: Dict[str, Callable[[], Optional[FaultConfig]]] = {
    "none": lambda: None,
    "shutdown_light": lambda: FaultConfig(enabled=True, shutdown_rate=5e-4),
    "actuator_light": lambda: FaultConfig(enabled=True, actuator_rate=5e-4),
    "collision": lambda: FaultConfig(enabled=True, collision_breakdown=True),
    "mixed": lambda: FaultConfig(
        enabled=True, shutdown_rate=5e-4, actuator_rate=5e-4, collision_breakdown=True, max_failed_fraction=0.25
    ),
}

_COMM_PRESETS: Dict[str, Callable[[], CommConfig]] = {
    "ideal": lambda: CommConfig(enabled=False),
    "mesh": lambda: CommConfig(enabled=True, comm_range=30.0),
}

REWARD_PRESET_NAMES: Tuple[str, ...] = tuple(_REWARD_PRESETS)
FAULT_PRESET_NAMES: Tuple[str, ...] = tuple(_FAULT_PRESETS)
COMM_PRESET_NAMES: Tuple[str, ...] = tuple(_COMM_PRESETS)


def _build(kind: str, table: Mapping[str, Callable[[], T]], name: object) -> T:
    key = name.strip().lower() if isinstance(name, str) else name
    try:
        builder = table[key]
    except (KeyError, TypeError):  # TypeError: an unhashable name
        raise KeyError(f"unknown {kind} preset {name!r}; available: {list(table)}") from None
    return builder()


def reward_preset(name: str) -> RewardConfig:
    """``"legacy"`` (the original reward), ``"v2"`` (``RewardConfig.v2()``) or ``"v2.1"`` (``v2`` without the overlap
    between the near-proximity penalty and the social-margin bonus, ``RewardConfig.v2_1()``)."""
    return _build("reward", _REWARD_PRESETS, name)


def fault_preset(name: str) -> Optional[FaultConfig]:
    """``"none"`` (``None``), ``"shutdown_light"``, ``"actuator_light"``, ``"collision"`` or ``"mixed"``."""
    return _build("fault", _FAULT_PRESETS, name)


def comm_preset(name: str) -> CommConfig:
    """``"ideal"`` (communication off, complete graph) or ``"mesh"`` (range 30)."""
    return _build("comm", _COMM_PRESETS, name)


def apply_overrides(config: T, overrides: Optional[Mapping[str, Any]]) -> T:
    """Copy of the dataclass ``config`` with the fields named in ``overrides`` replaced.

    Unknown keys raise ``ValueError`` naming them and listing the valid fields. Integers given for a float field become
    floats (JSON has no float literal for ``20``). For ``FaultConfig`` the ``schedule`` entries may be lists; they are
    turned into tuples before the config validates them. The original is left untouched, and the config's own validation
    (``ValueError`` for out-of-range values) applies to the result.
    """
    if not dataclasses.is_dataclass(config) or isinstance(config, type):
        raise TypeError(f"apply_overrides needs a dataclass instance, got {type(config).__name__}")
    if overrides is None:
        overrides = {}
    if not isinstance(overrides, Mapping):
        raise TypeError(f"overrides must be a mapping of field names to values, got {type(overrides).__name__}")
    valid = [f.name for f in dataclasses.fields(config) if f.init]
    unknown = sorted(str(key) for key in overrides if key not in valid)
    if unknown:
        raise ValueError(f"unknown {type(config).__name__} field(s) {unknown}; valid fields: {sorted(valid)}")

    values: Dict[str, Any] = {}
    for key, value in overrides.items():
        if isinstance(config, FaultConfig) and key == "schedule":
            try:
                value = [tuple(entry) if isinstance(entry, (list, tuple)) else entry for entry in value]
            except TypeError:
                raise ValueError(f"schedule must be a list of (step, agent, kind) entries, got {value!r}") from None
        elif type(getattr(config, key)) is float and isinstance(value, int) and not isinstance(value, bool):
            value = float(value)
        values[key] = value
    return dataclasses.replace(config, **values)
