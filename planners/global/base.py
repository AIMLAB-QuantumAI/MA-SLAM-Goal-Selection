"""Layer 1 interface: global path planning on a costmap."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar, Sequence

from ..types import Costmap, Path


class BaseGlobalPlanner(ABC):
    """``plan(start, goal, costmap) -> Path``.

    ``start`` and ``goal`` are ``(x, y)`` points (a pose with a third element is accepted) that are snapped to the nearest
    cell. A planner never raises for an unreachable goal or a blocked endpoint; it returns ``Path.failure(...)`` with
    ``success=False``. Implementations must not mutate ``costmap``.
    """

    name: ClassVar[str] = "base"

    @abstractmethod
    def plan(self, start, goal, costmap: Costmap) -> Path:
        """Plan one path."""

    def plan_batch(self, starts: Sequence, goals: Sequence, costmap: Costmap) -> list[Path]:
        """Plan several independent paths on the same costmap. Override to parallelise or share work."""
        if len(starts) != len(goals):
            raise ValueError(f"starts and goals differ in length: {len(starts)} != {len(goals)}")
        return [self.plan(s, g, costmap) for s, g in zip(starts, goals)]

    def reset(self) -> None:
        """Drop caches and per-episode state."""
