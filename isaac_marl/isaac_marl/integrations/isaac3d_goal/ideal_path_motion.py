"""Deterministic kinematic travel along current FREE-only four-neighbour BFS paths."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Sequence

import numpy as np

from .errors import Isaac3DNavigationError
from .goal_follower import NavigationStatus
from .occupancy_projection import FREE, GroundPlaneOccupancy


IDEAL_PATH_MOTION_MODEL = "ideal_bfs_path_speed"


@dataclass(frozen=True)
class IdealPathMotionPlan:
    """One simultaneous, collision-agnostic high-level path execution result."""

    speed_mps: float
    option_duration_s: float
    target_xy: np.ndarray
    target_yaw_rad: np.ndarray
    path_length_m: np.ndarray
    travelled_distance_m: np.ndarray
    travel_time_s: np.ndarray
    euclidean_displacement_m: np.ndarray
    status: tuple[NavigationStatus, ...]
    selected_path_unknown_cells: int
    selected_path_occupied_cells: int
    start_xy: np.ndarray
    start_yaw_rad: np.ndarray
    world_polylines: tuple[tuple[tuple[float, float], ...] | None, ...]


@dataclass(frozen=True)
class IdealPathPoseSample:
    """One presentation-time sample on a validated simultaneous ideal-path plan."""

    elapsed_s: float
    target_xy: np.ndarray
    target_yaw_rad: np.ndarray
    travelled_distance_m: np.ndarray


def _finite_positive(value: float, name: str) -> float:
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise Isaac3DNavigationError(f"{name} must be finite and positive")
    return result


def _point_at_distance(
    points: Sequence[tuple[float, float]], distance_m: float, fallback_yaw: float
) -> tuple[np.ndarray, float]:
    remaining = max(0.0, float(distance_m))
    current = np.asarray(points[0], dtype=np.float64)
    yaw = float(fallback_yaw)
    for endpoint_tuple in points[1:]:
        endpoint = np.asarray(endpoint_tuple, dtype=np.float64)
        delta = endpoint - current
        segment = float(np.linalg.norm(delta))
        if segment <= 1e-12:
            current = endpoint
            continue
        yaw = math.atan2(float(delta[1]), float(delta[0]))
        if remaining < segment:
            return current + delta * (remaining / segment), yaw
        remaining -= segment
        current = endpoint
    return current.copy(), yaw


def plan_ideal_path_motion(
    occupancy: GroundPlaneOccupancy,
    *,
    start_xy: np.ndarray,
    start_yaw_rad: np.ndarray,
    goals_xy: Sequence[Sequence[float] | None],
    paths: Sequence[Sequence[tuple[int, int]] | None],
    speed_mps: float,
    time_budget_s: float,
) -> IdealPathMotionPlan:
    """Plan simultaneous constant-speed travel without wheel or collision dynamics.

    The path is not replanned here. Every active robot must receive the exact current-belief BFS
    path selected by the candidate provider. Paths are checked to start at the robot cell, end at
    the selected goal, use contiguous four-neighbour cells, and contain reachable FREE cells only.
    """

    speed = _finite_positive(speed_mps, "speed_mps")
    budget = _finite_positive(time_budget_s, "time_budget_s")
    starts = np.asarray(start_xy, dtype=np.float64)
    yaws = np.asarray(start_yaw_rad, dtype=np.float64)
    robots = len(goals_xy)
    if robots != 4 or starts.shape != (robots, 2) or yaws.shape != (robots,):
        raise Isaac3DNavigationError("ideal path motion requires four start XY poses and yaws")
    if len(paths) != robots or not np.isfinite(starts).all() or not np.isfinite(yaws).all():
        raise Isaac3DNavigationError("ideal path inputs are inconsistent or non-finite")

    polylines: list[tuple[tuple[float, float], ...] | None] = []
    lengths = np.zeros(robots, dtype=np.float64)
    unknown_cells = 0
    occupied_cells = 0
    for robot, (goal_value, path_value) in enumerate(zip(goals_xy, paths)):
        if goal_value is None:
            if path_value is not None:
                raise Isaac3DNavigationError("IDLE robot must not carry a selected path")
            polylines.append(None)
            continue
        if path_value is None or len(path_value) < 1:
            raise Isaac3DNavigationError("active robot requires a non-empty BFS path")
        goal = np.asarray(goal_value, dtype=np.float64)
        if goal.shape != (2,) or not np.isfinite(goal).all():
            raise Isaac3DNavigationError("goal must be finite XY")
        path = tuple((int(cell[0]), int(cell[1])) for cell in path_value)
        if path[0] != occupancy.world_to_cell(starts[robot], clip=True):
            raise Isaac3DNavigationError("selected path does not start at the robot belief cell")
        if any(
            abs(after[0] - before[0]) + abs(after[1] - before[1]) != 1
            for before, after in zip(path, path[1:])
        ):
            raise Isaac3DNavigationError("selected path is not contiguous four-neighbour BFS")
        for row, col in path:
            if not (0 <= row < occupancy.shape[0] and 0 <= col < occupancy.shape[1]):
                raise Isaac3DNavigationError("selected path cell is outside the occupancy grid")
            value = occupancy.belief[row, col]
            unknown_cells += int(value < FREE)
            occupied_cells += int(value > FREE)
            if value != FREE or not occupancy.reachable_mask[row, col]:
                raise Isaac3DNavigationError("selected path contains non-reachable-FREE cells")
        world_path = tuple(occupancy.cell_to_world(cell) for cell in path)
        if not np.allclose(np.asarray(world_path[-1]), goal, rtol=0.0, atol=1e-5):
            raise Isaac3DNavigationError("selected path endpoint does not match the selected goal")
        points = (tuple(float(v) for v in starts[robot]), *world_path)
        lengths[robot] = sum(math.dist(a, b) for a, b in zip(points, points[1:]))
        polylines.append(points)

    required_time = lengths / speed
    option_duration = min(float(required_time.max(initial=0.0)), budget)
    travelled = np.minimum(lengths, speed * option_duration)
    travel_time = travelled / speed
    targets = starts.copy()
    target_yaws = yaws.copy()
    statuses: list[NavigationStatus] = []
    for robot, polyline in enumerate(polylines):
        if polyline is None:
            statuses.append(NavigationStatus.IDLE)
            continue
        targets[robot], target_yaws[robot] = _point_at_distance(
            polyline, float(travelled[robot]), float(yaws[robot])
        )
        statuses.append(
            NavigationStatus.ARRIVED
            if travelled[robot] + 1e-9 >= lengths[robot]
            else NavigationStatus.TIMED_OUT
        )
    displacement = np.linalg.norm(targets - starts, axis=1)
    if np.any(displacement > travelled + 1e-8):
        raise Isaac3DNavigationError("ideal pose displacement exceeds charged path distance")
    return IdealPathMotionPlan(
        speed_mps=speed,
        option_duration_s=option_duration,
        target_xy=targets,
        target_yaw_rad=target_yaws,
        path_length_m=lengths,
        travelled_distance_m=travelled,
        travel_time_s=travel_time,
        euclidean_displacement_m=displacement,
        status=tuple(statuses),
        selected_path_unknown_cells=unknown_cells,
        selected_path_occupied_cells=occupied_cells,
        start_xy=starts.copy(),
        start_yaw_rad=yaws.copy(),
        world_polylines=tuple(polylines),
    )


def sample_ideal_path_pose(
    plan: IdealPathMotionPlan, *, elapsed_s: float
) -> IdealPathPoseSample:
    """Sample the validated path without changing its execution, sensing, or timing contract."""

    elapsed = float(elapsed_s)
    if not math.isfinite(elapsed) or elapsed < 0.0:
        raise Isaac3DNavigationError("ideal path sample elapsed_s must be finite and non-negative")
    elapsed = min(elapsed, plan.option_duration_s)
    travelled = np.minimum(
        plan.travelled_distance_m,
        plan.speed_mps * elapsed,
    )
    targets = plan.start_xy.copy()
    yaws = plan.start_yaw_rad.copy()
    for robot, polyline in enumerate(plan.world_polylines):
        if polyline is None:
            continue
        targets[robot], yaws[robot] = _point_at_distance(
            polyline,
            float(travelled[robot]),
            float(plan.start_yaw_rad[robot]),
        )
    if elapsed + 1e-12 >= plan.option_duration_s:
        targets = plan.target_xy.copy()
        yaws = plan.target_yaw_rad.copy()
        travelled = plan.travelled_distance_m.copy()
    return IdealPathPoseSample(
        elapsed_s=elapsed,
        target_xy=targets,
        target_yaw_rad=yaws,
        travelled_distance_m=travelled,
    )


__all__ = [
    "IDEAL_PATH_MOTION_MODEL",
    "IdealPathMotionPlan",
    "IdealPathPoseSample",
    "plan_ideal_path_motion",
    "sample_ideal_path_pose",
]
