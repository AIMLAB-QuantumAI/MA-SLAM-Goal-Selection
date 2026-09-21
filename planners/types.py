"""Shared data types of the hierarchical planning / control stack.

Conventions (identical for every layer)
- Length unit: one grid cell. Angles in radians. Time in seconds.
- A point is ``(x, y)`` with ``x`` = column and ``y`` = row, so a cell is addressed ``grid[y, x]``. The centre of cell
  ``(cx, cy)`` is the point ``(cx, cy)``. ``theta`` is measured from +x towards +y.
- Velocities and accelerations are expressed in the world frame: twist ``(vx, vy, omega)``.
- Arrays are ``float64`` unless a field says otherwise. Batched arguments add a leading agent dimension ``B``.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import numpy as np

BLOCKED = np.inf


@dataclass
class Costmap:
    """Planning grid. ``cost[y, x]`` is ``inf`` for blocked cells and ``>= 1.0`` for traversable ones.

    ``version`` must be bumped whenever ``cost`` changes; caches key on ``(id(costmap), version)``.
    """

    cost: np.ndarray
    version: int = 0

    def __post_init__(self) -> None:
        if self.cost.ndim != 2:
            raise ValueError(f"cost must be 2-D [H, W], got shape {self.cost.shape}")
        self.cost = np.ascontiguousarray(self.cost, dtype=np.float32)

    @property
    def height(self) -> int:
        return int(self.cost.shape[0])

    @property
    def width(self) -> int:
        return int(self.cost.shape[1])

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def is_free(self, x: int, y: int) -> bool:
        return self.in_bounds(x, y) and bool(np.isfinite(self.cost[y, x]))

    @classmethod
    def from_grid(cls, free: np.ndarray, blocked_extra: Optional[np.ndarray] = None, version: int = 0) -> "Costmap":
        """Unit-cost map from a boolean ``free[H, W]`` mask; ``blocked_extra`` (bool, same shape) blocks more cells."""
        cost = np.where(free, 1.0, BLOCKED).astype(np.float32)
        if blocked_extra is not None:
            cost[blocked_extra] = BLOCKED
        return cls(cost=cost, version=version)


@dataclass
class Path:
    """A planned path. ``points[0]`` is the (snapped) start and ``points[-1]`` the goal when ``success`` is true."""

    points: np.ndarray
    success: bool = True
    cost: float = 0.0
    info: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.points = np.asarray(self.points, dtype=np.float64).reshape(-1, 2)

    def __len__(self) -> int:
        return int(self.points.shape[0])

    @classmethod
    def failure(cls, start=None, **info) -> "Path":
        pts = np.zeros((0, 2)) if start is None else np.asarray([start], dtype=np.float64)
        return cls(points=pts, success=False, cost=float("inf"), info=dict(info))

    def length(self) -> float:
        """Euclidean length of the polyline."""
        if len(self) < 2:
            return 0.0
        return float(np.linalg.norm(np.diff(self.points, axis=0), axis=1).sum())


@dataclass
class Obstacles:
    """What a local planner may look at, already restricted to the robot's sensing neighbourhood.

    ``points``: ``[M, 2]`` static obstacle points (cell centres of blocked cells, or dead robots).
    ``agents``: ``[K, 6]`` other robots as ``(x, y, vx, vy, radius, is_static)``; ``is_static`` is 1.0 for robots that
    cannot move (shut down), which never yield; their velocity columns are ignored (treated as zero).
    Static points are discs of radius 0.5 cell (the square cell's corners are not fully covered).
    """

    points: np.ndarray = field(default_factory=lambda: np.zeros((0, 2)))
    agents: np.ndarray = field(default_factory=lambda: np.zeros((0, 6)))

    def __post_init__(self) -> None:
        self.points = np.asarray(self.points, dtype=np.float64).reshape(-1, 2)
        self.agents = np.asarray(self.agents, dtype=np.float64).reshape(-1, 6)


@dataclass(frozen=True)
class RobotLimits:
    """Kinematic and actuation limits of one robot (cells, seconds)."""

    v_max: float = 4.0        # linear speed [cells/s]; 4.0 cells/s = 1 cell per 0.25 s micro-step
    w_max: float = 3.0        # yaw rate [rad/s]
    a_max: float = 8.0        # linear acceleration [cells/s^2]
    alpha_max: float = 12.0   # yaw acceleration [rad/s^2]
    radius: float = 0.35      # body radius [cells]


def as_point(p) -> np.ndarray:
    """``(x, y)`` (or a pose ``(x, y, theta)``) as a float64 array of shape (2,)."""
    a = np.asarray(p, dtype=np.float64).reshape(-1)
    if a.size < 2:
        raise ValueError(f"expected at least 2 coordinates, got {p!r}")
    return a[:2].copy()


def snap_to_cell(p) -> tuple[int, int]:
    """Nearest cell ``(cx, cy)`` of a point."""
    a = as_point(p)
    return int(np.floor(a[0] + 0.5)), int(np.floor(a[1] + 0.5))
