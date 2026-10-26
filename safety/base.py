"""Safety layer between the local planner and the controller: filters a velocity command."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar, Sequence

import numpy as np

from planners.types import Obstacles, RobotLimits


class BaseSafetyFilter(ABC):
    """``filter(pose, twist_cmd, obstacles) -> (safe_twist, info)``.

    Returns the command closest to ``twist_cmd`` (in the linear part) that satisfies the safety constraints, so a safe
    command passes through unchanged. ``info`` reports at least ``active`` (number of active constraints),
    ``feasible`` (bool) and ``modified`` (bool). If the constraints are infeasible the filter must fall back to the
    safest available action (braking), never to the unfiltered command, and report ``feasible=False``.
    """

    name: ClassVar[str] = "base"

    def __init__(self, limits: RobotLimits | None = None, **_: object) -> None:
        self.limits = limits or RobotLimits()

    @abstractmethod
    def filter(self, pose, twist_cmd, obstacles: Obstacles) -> tuple[np.ndarray, dict]:
        """Filter one robot's command."""

    def filter_batch(self, poses: np.ndarray, twist_cmds: np.ndarray, obstacles: Sequence[Obstacles]) -> tuple[np.ndarray, dict]:
        """Filter ``B`` robots: ``[B, 3]`` in, ``[B, 3]`` out plus aggregate info (``feasible``/``modified`` as ``[B]``)."""
        poses, cmds = np.asarray(poses, dtype=np.float64), np.asarray(twist_cmds, dtype=np.float64)
        out = np.zeros_like(cmds)
        feasible = np.ones(len(cmds), dtype=bool)
        modified = np.zeros(len(cmds), dtype=bool)
        for i in range(len(cmds)):
            out[i], info = self.filter(poses[i], cmds[i], obstacles[i])
            feasible[i], modified[i] = info["feasible"], info["modified"]
        return out, {"feasible": feasible, "modified": modified}

    def reset(self) -> None:
        """Drop per-episode state."""
