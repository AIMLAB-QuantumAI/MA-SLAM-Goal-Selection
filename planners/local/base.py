"""Layer 2 interface: local path planning / velocity selection."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar, Sequence

import numpy as np

from ..types import Obstacles, Path, RobotLimits


class BaseLocalPlanner(ABC):
    """``compute_velocity(current_pose, current_vel, path, obstacles) -> (vx, vy, omega)``.

    ``current_pose`` is ``(x, y, theta)``, ``current_vel`` the world-frame twist ``(vx, vy, omega)``. The returned twist is
    a world-frame velocity command whose linear part has norm ``<= limits.v_max`` and ``|omega| <= limits.w_max``. It
    steers along ``path`` while avoiding ``obstacles``; an empty or failed path means "hold position" (zero twist).
    """

    name: ClassVar[str] = "base"

    def __init__(self, limits: RobotLimits | None = None, dt: float = 0.25, **_: object) -> None:
        self.limits = limits or RobotLimits()
        self.dt = float(dt)

    @abstractmethod
    def compute_velocity(self, current_pose, current_vel, path: Path, obstacles: Obstacles) -> tuple[float, float, float]:
        """Velocity command for one robot."""

    def compute_velocity_batch(self, poses: np.ndarray, vels: np.ndarray, paths: Sequence[Path],
                               obstacles: Sequence[Obstacles]) -> np.ndarray:
        """Commands for ``B`` robots as ``[B, 3]``. Override to vectorise / parallelise (see ORCA)."""
        poses, vels = np.asarray(poses, dtype=np.float64), np.asarray(vels, dtype=np.float64)
        if not (len(poses) == len(vels) == len(paths) == len(obstacles)):
            raise ValueError("poses, vels, paths and obstacles must have the same length")
        out = np.zeros((len(poses), 3))
        for i in range(len(poses)):
            out[i] = self.compute_velocity(poses[i], vels[i], paths[i], obstacles[i])
        return out

    def reset(self) -> None:
        """Drop per-episode state."""
