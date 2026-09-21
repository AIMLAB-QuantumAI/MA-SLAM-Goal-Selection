"""Global planners. ``global`` is a keyword: import through :mod:`planners.global_planners` or ``get_global_planner``."""
from __future__ import annotations

import importlib
from typing import Any

from .base import BaseGlobalPlanner

_LAZY = {
    "AStarPlanner": "astar",
    "DijkstraPlanner": "dijkstra",
    "RRTPlanner": "rrt",
    "RRTStarPlanner": "rrt",
    "CBSPlanner": "cbs",
    "FlowFieldPlanner": "flow_field",
}

__all__ = ["BaseGlobalPlanner", *sorted(_LAZY)]


def __getattr__(name: str) -> Any:
    if name in _LAZY:
        return getattr(importlib.import_module(f".{_LAZY[name]}", __name__), name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
