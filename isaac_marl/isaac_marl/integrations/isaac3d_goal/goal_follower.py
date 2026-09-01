"""Deterministic simultaneous differential-drive goal follower for TASK-019."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Sequence

import numpy as np

from .errors import Isaac3DNavigationError
from .occupancy_projection import OCCUPIED, GroundPlaneOccupancy


class NavigationStatus(str, Enum):
    ACTIVE = "active"
    ARRIVED = "arrived"
    IDLE = "idle"
    BLOCKED = "blocked"
    TIMED_OUT = "timed_out"
    COLLISION_STOP = "collision_stop"


TERMINAL_STATUSES = frozenset(
    {
        NavigationStatus.ARRIVED,
        NavigationStatus.IDLE,
        NavigationStatus.BLOCKED,
        NavigationStatus.TIMED_OUT,
        NavigationStatus.COLLISION_STOP,
    }
)
OPTION_TIMEOUT_ABS_TOL_S = 1e-9


@dataclass(frozen=True)
class WheelCommand:
    robot_index: int
    status: NavigationStatus
    body_v_mps: float
    body_w_radps: float
    left_wheel_radps: float
    right_wheel_radps: float
    joint_ids: tuple[int, int]
    goal_distance_m: float | None


@dataclass(frozen=True)
class FollowerConfig:
    goal_tolerance_m: float
    lookahead_m: float
    heading_gain: float
    linear_gain: float
    option_timeout_s: float
    linear_speed_limits: tuple[float, ...]
    angular_speed_limits: tuple[float, ...]
    wheel_radii: tuple[float, ...]
    wheel_bases: tuple[float, ...]
    stop_on_obstacle_contact: bool = False

    def __post_init__(self) -> None:
        for name in (
            "goal_tolerance_m",
            "lookahead_m",
            "heading_gain",
            "linear_gain",
            "option_timeout_s",
        ):
            value = float(getattr(self, name))
            if not math.isfinite(value) or value <= 0:
                raise Isaac3DNavigationError(f"{name} must be finite and positive")
        lengths = {
            len(self.linear_speed_limits),
            len(self.angular_speed_limits),
            len(self.wheel_radii),
            len(self.wheel_bases),
        }
        if len(lengths) != 1 or next(iter(lengths)) < 1:
            raise Isaac3DNavigationError("per-robot controller tuples must share a positive length")
        if not isinstance(self.stop_on_obstacle_contact, bool):
            raise Isaac3DNavigationError("stop_on_obstacle_contact must be bool")


def wrap_angle(angle: float) -> float:
    return (float(angle) + math.pi) % (2.0 * math.pi) - math.pi


def option_timeout_reached(elapsed_s: float, timeout_s: float) -> bool:
    elapsed = float(elapsed_s)
    timeout = float(timeout_s)
    if not math.isfinite(elapsed) or elapsed < 0.0:
        raise Isaac3DNavigationError("elapsed_s must be finite and non-negative")
    if not math.isfinite(timeout) or timeout <= 0.0:
        raise Isaac3DNavigationError("timeout_s must be finite and positive")
    return elapsed >= timeout or math.isclose(
        elapsed, timeout, rel_tol=0.0, abs_tol=OPTION_TIMEOUT_ABS_TOL_S
    )


def clamp_body_command(
    v_mps: float, w_radps: float, *, v_limit: float, w_limit: float
) -> tuple[float, float]:
    return (
        min(max(float(v_mps), -float(v_limit)), float(v_limit)),
        min(max(float(w_radps), -float(w_limit)), float(w_limit)),
    )


def differential_drive_wheels(
    v_mps: float, w_radps: float, *, wheel_radius_m: float, wheel_base_m: float
) -> tuple[float, float]:
    if wheel_radius_m <= 0 or wheel_base_m <= 0:
        raise Isaac3DNavigationError("wheel radius and base must be positive")
    left = (float(v_mps) - 0.5 * float(w_radps) * wheel_base_m) / wheel_radius_m
    right = (float(v_mps) + 0.5 * float(w_radps) * wheel_base_m) / wheel_radius_m
    return left, right


def heading_control(
    position_xy: Sequence[float],
    yaw_rad: float,
    target_xy: Sequence[float],
    *,
    linear_gain: float,
    heading_gain: float,
    v_limit: float,
    w_limit: float,
) -> tuple[float, float, float]:
    delta_x = float(target_xy[0]) - float(position_xy[0])
    delta_y = float(target_xy[1]) - float(position_xy[1])
    distance = math.hypot(delta_x, delta_y)
    desired = math.atan2(delta_y, delta_x)
    error = wrap_angle(desired - float(yaw_rad))
    w = heading_gain * error
    alignment = max(0.0, math.cos(error))
    v = linear_gain * distance * alignment
    if abs(error) > math.pi / 2.0:
        v = 0.0
    v, w = clamp_body_command(v, w, v_limit=v_limit, w_limit=w_limit)
    return v, w, error


class DeterministicGoalFollower:
    """Stateful simultaneous option follower that never writes root poses."""

    def __init__(
        self,
        config: FollowerConfig,
        *,
        occupancy: GroundPlaneOccupancy,
        goals_xy: Sequence[Sequence[float] | None],
        paths: Sequence[Sequence[tuple[int, int]] | None],
        joint_ids: Sequence[Sequence[int]],
    ) -> None:
        self.config = config
        self.occupancy = occupancy
        self.goals_xy = tuple(
            None if value is None else (float(value[0]), float(value[1])) for value in goals_xy
        )
        self.paths = tuple(None if path is None else tuple(path) for path in paths)
        self.joint_ids = tuple((int(ids[0]), int(ids[1])) for ids in joint_ids)
        robots = len(self.goals_xy)
        if not (
            robots
            == len(self.paths)
            == len(self.joint_ids)
            == len(self.config.linear_speed_limits)
        ):
            raise Isaac3DNavigationError("goals, paths, joints, and config robot counts must match")
        if any(left == right or min(left, right) < 0 for left, right in self.joint_ids):
            raise Isaac3DNavigationError("every robot requires two distinct non-negative joint IDs")
        self.status = [
            NavigationStatus.IDLE if goal is None else NavigationStatus.ACTIVE
            for goal in self.goals_xy
        ]

    def _path_valid(self, path: tuple[tuple[int, int], ...] | None) -> bool:
        if not path:
            return False
        return not any(
            0 <= row < self.occupancy.shape[0]
            and 0 <= col < self.occupancy.shape[1]
            and self.occupancy.belief[row, col] == OCCUPIED
            for row, col in path
        )

    def _lookahead(
        self, position_xy: np.ndarray, path: tuple[tuple[int, int], ...]
    ) -> tuple[float, float]:
        points = [self.occupancy.cell_to_world(cell) for cell in path]
        for point in points:
            if math.dist((float(position_xy[0]), float(position_xy[1])), point) >= self.config.lookahead_m:
                return point
        return points[-1]

    def commands(
        self,
        *,
        position_xy: np.ndarray,
        yaw_rad: np.ndarray,
        contact_state: np.ndarray,
        elapsed_s: float,
    ) -> tuple[WheelCommand, ...]:
        positions = np.asarray(position_xy, dtype=np.float64)
        yaws = np.asarray(yaw_rad, dtype=np.float64)
        contacts = np.asarray(contact_state, dtype=np.bool_)
        robots = len(self.goals_xy)
        if positions.shape != (robots, 2) or yaws.shape != (robots,) or contacts.shape != (robots,):
            raise Isaac3DNavigationError("follower state shapes do not match the robot count")
        commands: list[WheelCommand] = []
        for robot in range(robots):
            goal = self.goals_xy[robot]
            distance = None if goal is None else math.dist(tuple(positions[robot]), goal)
            if self.status[robot] == NavigationStatus.ACTIVE:
                if distance is not None and distance <= self.config.goal_tolerance_m:
                    self.status[robot] = NavigationStatus.ARRIVED
                elif self.config.stop_on_obstacle_contact and contacts[robot]:
                    self.status[robot] = NavigationStatus.COLLISION_STOP
                elif option_timeout_reached(elapsed_s, self.config.option_timeout_s):
                    self.status[robot] = NavigationStatus.TIMED_OUT
                elif not self._path_valid(self.paths[robot]):
                    self.status[robot] = NavigationStatus.BLOCKED

            if self.status[robot] != NavigationStatus.ACTIVE:
                v, w, left, right = 0.0, 0.0, 0.0, 0.0
            else:
                assert self.paths[robot] is not None
                target = self._lookahead(positions[robot], self.paths[robot])
                v, w, _ = heading_control(
                    positions[robot],
                    float(yaws[robot]),
                    target,
                    linear_gain=self.config.linear_gain,
                    heading_gain=self.config.heading_gain,
                    v_limit=self.config.linear_speed_limits[robot],
                    w_limit=self.config.angular_speed_limits[robot],
                )
                left, right = differential_drive_wheels(
                    v,
                    w,
                    wheel_radius_m=self.config.wheel_radii[robot],
                    wheel_base_m=self.config.wheel_bases[robot],
                )
            commands.append(
                WheelCommand(
                    robot_index=robot,
                    status=self.status[robot],
                    body_v_mps=v,
                    body_w_radps=w,
                    left_wheel_radps=left,
                    right_wheel_radps=right,
                    joint_ids=self.joint_ids[robot],
                    goal_distance_m=distance,
                )
            )
        return tuple(commands)

    @property
    def done(self) -> bool:
        return all(status in TERMINAL_STATUSES for status in self.status)


__all__ = [
    "DeterministicGoalFollower",
    "FollowerConfig",
    "NavigationStatus",
    "OPTION_TIMEOUT_ABS_TOL_S",
    "TERMINAL_STATUSES",
    "WheelCommand",
    "clamp_body_command",
    "differential_drive_wheels",
    "heading_control",
    "option_timeout_reached",
    "wrap_angle",
]
