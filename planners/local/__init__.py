"""Local planners (DWA, TEB, APF, ORCA)."""
from __future__ import annotations

import importlib
from typing import Any

from .base import BaseLocalPlanner

_LAZY = {
    "DWAPlanner": "dwa",
    "TEBPlanner": "teb",
    "APFPlanner": "apf",
    "ORCAPlanner": "orca",
}

__all__ = ["BaseLocalPlanner", *sorted(_LAZY)]


def __getattr__(name: str) -> Any:
    if name in _LAZY:
        return getattr(importlib.import_module(f".{_LAZY[name]}", __name__), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
