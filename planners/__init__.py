"""Layered path planning: global planners (``planners/global``) and local planners (``planners/local``).

``global`` is a Python keyword, so ``import planners.global`` is a SyntaxError even though the directory exists. Use the
registry functions below or the alias module :mod:`planners.global_planners`::

    from planners import get_global_planner
    planner = get_global_planner("astar")
    from planners.global_planners import AStarPlanner        # same module, importable name
"""
from __future__ import annotations

import importlib
import sys
from typing import Any

from .types import BLOCKED, Costmap, Obstacles, Path, RobotLimits, as_point, snap_to_cell

# name -> (module inside the package, class name)
_GLOBAL = {
    "astar": ("astar", "AStarPlanner"),
    "dijkstra": ("dijkstra", "DijkstraPlanner"),
    "rrt": ("rrt", "RRTPlanner"),
    "rrt_star": ("rrt", "RRTStarPlanner"),
    "cbs": ("cbs", "CBSPlanner"),
    "flow_field": ("flow_field", "FlowFieldPlanner"),
}
_LOCAL = {
    "dwa": ("dwa", "DWAPlanner"),
    "teb": ("teb", "TEBPlanner"),
    "apf": ("apf", "APFPlanner"),
    "orca": ("orca", "ORCAPlanner"),
}

global_planners = importlib.import_module(".global", __name__)
sys.modules[f"{__name__}.global_planners"] = global_planners


def _load(table: dict, package: str, name: str, kwargs: dict) -> Any:
    try:
        module_name, class_name = table[name]
    except KeyError:
        raise KeyError(f"unknown planner {name!r}; available: {sorted(table)}") from None
    module = importlib.import_module(f"{__name__}.{package}.{module_name}")
    return getattr(module, class_name)(**kwargs)


def available_global_planners() -> list[str]:
    return sorted(_GLOBAL)


def available_local_planners() -> list[str]:
    return sorted(_LOCAL)


def get_global_planner(name: str, **kwargs: Any):
    """Instantiate a global planner by registry name (see :func:`available_global_planners`)."""
    return _load(_GLOBAL, "global", name, kwargs)


def get_local_planner(name: str, **kwargs: Any):
    """Instantiate a local planner by registry name (see :func:`available_local_planners`)."""
    return _load(_LOCAL, "local", name, kwargs)
