"""Shared frontier candidates and the exact eight-field TASK-006 snapshot contract."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from typing import Sequence

import numpy as np
import torch

from ..rrt_marl_vendor.observation_snapshot import CandidateDecisionSnapshot
from .errors import Isaac3DCandidateError
from .occupancy_projection import FREE, OCCUPIED, UNKNOWN, GroundPlaneOccupancy


PAIR_DIM = 6
CANDIDATE_DIM = 4
MAP_SHAPE = (4, 128, 128)
SCALAR_DIM = 3
SCAN_DIM = 16


@dataclass(frozen=True)
class CandidateBatch:
    snapshot: CandidateDecisionSnapshot
    candidate_world_xy: np.ndarray
    candidate_cells: tuple[tuple[int, int] | None, ...]
    paths: tuple[tuple[tuple[tuple[int, int], ...] | None, ...], ...]
    information_gain_cells: np.ndarray
    path_steps: np.ndarray


def _neighbors4(row: int, col: int, height: int, width: int):
    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        nr, nc = row + dr, col + dc
        if 0 <= nr < height and 0 <= nc < width:
            yield nr, nc


def _neighbors8(row: int, col: int, height: int, width: int):
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            nr, nc = row + dr, col + dc
            if 0 <= nr < height and 0 <= nc < width:
                yield nr, nc


def _frontier_mask(belief: np.ndarray) -> np.ndarray:
    free = belief == FREE
    unknown = belief == UNKNOWN
    adjacent_unknown = np.zeros_like(free)
    adjacent_unknown[1:, :] |= unknown[:-1, :]
    adjacent_unknown[:-1, :] |= unknown[1:, :]
    adjacent_unknown[:, 1:] |= unknown[:, :-1]
    adjacent_unknown[:, :-1] |= unknown[:, 1:]
    return free & adjacent_unknown


def _frontier_clusters(mask: np.ndarray) -> list[list[tuple[int, int]]]:
    height, width = mask.shape
    seen = np.zeros_like(mask)
    clusters: list[list[tuple[int, int]]] = []
    for row, col in zip(*np.where(mask)):
        if seen[row, col]:
            continue
        seen[row, col] = True
        queue: deque[tuple[int, int]] = deque([(int(row), int(col))])
        cluster: list[tuple[int, int]] = []
        while queue:
            cell = queue.popleft()
            cluster.append(cell)
            for neighbor in _neighbors8(*cell, height, width):
                if mask[neighbor] and not seen[neighbor]:
                    seen[neighbor] = True
                    queue.append(neighbor)
        clusters.append(cluster)
    return clusters


def _representative(cluster: Sequence[tuple[int, int]]) -> tuple[int, int]:
    center_row = sum(cell[0] for cell in cluster) / len(cluster)
    center_col = sum(cell[1] for cell in cluster) / len(cluster)
    return min(
        cluster,
        key=lambda cell: (
            (cell[0] - center_row) ** 2 + (cell[1] - center_col) ** 2,
            cell[0],
            cell[1],
        ),
    )


def _local_counts(
    belief: np.ndarray, cell: tuple[int, int], radius: int
) -> tuple[int, int, int]:
    row, col = cell
    row0, row1 = max(0, row - radius), min(belief.shape[0], row + radius + 1)
    col0, col1 = max(0, col - radius), min(belief.shape[1], col + radius + 1)
    block = belief[row0:row1, col0:col1]
    return (
        int(np.count_nonzero(block == UNKNOWN)),
        int(np.count_nonzero(block == FREE)),
        int(block.size),
    )


def _shortest_paths(
    traversable: np.ndarray, start: tuple[int, int]
) -> tuple[np.ndarray, dict[tuple[int, int], tuple[int, int]]]:
    height, width = traversable.shape
    distances = np.full((height, width), -1, dtype=np.int32)
    previous: dict[tuple[int, int], tuple[int, int]] = {}
    if not (0 <= start[0] < height and 0 <= start[1] < width and traversable[start]):
        return distances, previous
    distances[start] = 0
    queue: deque[tuple[int, int]] = deque([start])
    while queue:
        cell = queue.popleft()
        for neighbor in _neighbors4(*cell, height, width):
            if traversable[neighbor] and distances[neighbor] < 0:
                distances[neighbor] = distances[cell] + 1
                previous[neighbor] = cell
                queue.append(neighbor)
    return distances, previous


def _reconstruct_path(
    previous: dict[tuple[int, int], tuple[int, int]],
    start: tuple[int, int],
    goal: tuple[int, int],
) -> tuple[tuple[int, int], ...] | None:
    if goal == start:
        return (start,)
    if goal not in previous:
        return None
    path = [goal]
    while path[-1] != start:
        path.append(previous[path[-1]])
    path.reverse()
    return tuple(path)


def _as_tensor(array: np.ndarray, *, device: torch.device) -> torch.Tensor:
    return torch.from_numpy(np.ascontiguousarray(array)).to(device=device)


class FrontierCandidateProvider:
    """Deterministic shared frontier provider over the current RayCaster-derived belief."""

    def __init__(self, *, candidate_count: int = 32, max_goal_cost_m: float = 18.0) -> None:
        if candidate_count != 32:
            raise Isaac3DCandidateError("TASK-019 requires exactly K=32 candidates")
        if not math.isfinite(max_goal_cost_m) or max_goal_cost_m <= 0:
            raise Isaac3DCandidateError("max_goal_cost_m must be finite and positive")
        self.candidate_count = candidate_count
        self.max_goal_cost_m = float(max_goal_cost_m)

    def build(
        self,
        occupancy: GroundPlaneOccupancy,
        *,
        robot_xy: np.ndarray,
        robot_yaw: np.ndarray,
        robot_types: Sequence[int],
        scan: np.ndarray,
        decision_index: int,
        decision_limit: int,
        device: str | torch.device,
    ) -> CandidateBatch:
        robot_xy = np.asarray(robot_xy, dtype=np.float64)
        robot_yaw = np.asarray(robot_yaw, dtype=np.float64)
        scan = np.asarray(scan, dtype=np.float32)
        robots = int(robot_xy.shape[0])
        if robot_xy.shape != (4, 2) or robot_yaw.shape != (4,) or scan.shape != (4, 16):
            raise Isaac3DCandidateError(
                "TASK-019 requires robot_xy (4,2), robot_yaw (4,), and scan (4,16)"
            )
        if len(robot_types) != robots or any(value not in (0, 1) for value in robot_types):
            raise Isaac3DCandidateError("robot_types must contain four binary type ids")
        if not np.isfinite(robot_xy).all() or not np.isfinite(robot_yaw).all() or not np.isfinite(scan).all():
            raise Isaac3DCandidateError("robot poses and scan must be finite")
        if np.any(scan < 0) or np.any(scan > 1):
            raise Isaac3DCandidateError("scan must lie in [0,1]")
        if decision_limit < 1 or not (0 <= decision_index < decision_limit):
            raise Isaac3DCandidateError("decision index is outside the configured budget")

        frontier = _frontier_mask(occupancy.belief)
        clusters = [cluster for cluster in _frontier_clusters(frontier) if len(cluster) >= 1]
        ranked = []
        for cluster in clusters:
            cell = _representative(cluster)
            unknown, free, total = _local_counts(occupancy.belief, cell, radius=5)
            ranked.append((unknown, len(cluster), free / max(total, 1), cell))
        ranked.sort(key=lambda item: (-item[0], -item[1], item[3][0], item[3][1]))

        traversable = (occupancy.belief == FREE) & occupancy.reachable_mask
        path_searches = []
        for robot in range(robots):
            start = occupancy.world_to_cell(robot_xy[robot], clip=True)
            distances, previous = _shortest_paths(traversable, start)
            path_searches.append((start, distances, previous))

        def valid_for_any_robot(cell: tuple[int, int]) -> bool:
            return any(
                int(distances[cell]) >= 0
                and int(distances[cell]) * occupancy.cell <= self.max_goal_cost_m
                for _, distances, _ in path_searches
            )

        selected = [item for item in ranked if valid_for_any_robot(item[3])][
            : self.candidate_count
        ]

        candidate_cells: list[tuple[int, int] | None] = [item[3] for item in selected]
        candidate_cells.extend([None] * (self.candidate_count - len(candidate_cells)))
        candidate_world = np.zeros((self.candidate_count, 2), dtype=np.float32)
        information_gain_cells = np.zeros(self.candidate_count, dtype=np.float32)
        candidate_features = np.zeros((self.candidate_count, CANDIDATE_DIM), dtype=np.float32)
        slot_mask = np.zeros(self.candidate_count, dtype=np.bool_)
        for index, cell in enumerate(candidate_cells):
            if cell is None:
                continue
            world_xy = occupancy.cell_to_world(cell)
            candidate_world[index] = world_xy
            unknown, free, total = _local_counts(occupancy.belief, cell, radius=5)
            information_gain_cells[index] = float(unknown)
            nearest = float(np.linalg.norm(robot_xy - candidate_world[index], axis=1).min())
            candidate_features[index] = (
                min(1.0, unknown / 121.0),
                1.0,
                min(1.0, nearest / self.max_goal_cost_m),
                min(1.0, free / max(total, 1)),
            )
            slot_mask[index] = True

        pair_features = np.zeros((robots, self.candidate_count, PAIR_DIM), dtype=np.float32)
        valid_mask = np.zeros((robots, self.candidate_count), dtype=np.bool_)
        paths: list[list[tuple[tuple[int, int], ...] | None]] = [
            [None] * self.candidate_count for _ in range(robots)
        ]
        path_steps = np.full((robots, self.candidate_count), -1, dtype=np.int32)
        normalized_costs = np.ones((robots, self.candidate_count), dtype=np.float32)
        for robot in range(robots):
            start, distances, previous = path_searches[robot]
            for candidate, cell in enumerate(candidate_cells):
                if cell is None:
                    continue
                delta = candidate_world[candidate] - robot_xy[robot]
                bearing = math.atan2(float(delta[1]), float(delta[0])) - float(robot_yaw[robot])
                steps = int(distances[cell])
                path_steps[robot, candidate] = steps
                cost_m = steps * occupancy.cell if steps >= 0 else math.inf
                reachable = steps >= 0 and cost_m <= self.max_goal_cost_m
                normalized = min(1.0, cost_m / self.max_goal_cost_m) if reachable else 1.0
                normalized_costs[robot, candidate] = normalized
                pair_features[robot, candidate] = (
                    float(delta[0]) / self.max_goal_cost_m,
                    float(delta[1]) / self.max_goal_cost_m,
                    normalized,
                    float(reachable),
                    math.cos(bearing),
                    math.sin(bearing),
                )
                if reachable:
                    paths[robot][candidate] = _reconstruct_path(previous, start, cell)
                    valid_mask[robot, candidate] = paths[robot][candidate] is not None

        scalars = np.zeros((robots, SCALAR_DIM), dtype=np.float32)
        budget_fraction = decision_index / max(decision_limit - 1, 1)
        for robot in range(robots):
            valid_cost = normalized_costs[robot, valid_mask[robot]]
            scalars[robot] = (
                budget_fraction,
                float(valid_mask[robot].sum() / self.candidate_count),
                float(valid_cost.min()) if valid_cost.size else 1.0,
            )
        robot_type = np.zeros((robots, 2), dtype=np.float32)
        robot_type[np.arange(robots), np.asarray(robot_types, dtype=np.int64)] = 1.0
        map_features = occupancy.map_features(robot_xy=robot_xy, output_shape=(128, 128))

        torch_device = torch.device(device)
        snapshot = CandidateDecisionSnapshot(
            pair_features=_as_tensor(pair_features[None], device=torch_device),
            candidate_features=_as_tensor(candidate_features[None], device=torch_device),
            candidate_slot_mask=_as_tensor(slot_mask[None], device=torch_device),
            candidate_valid_mask=_as_tensor(valid_mask[None], device=torch_device),
            map_features=_as_tensor(map_features[None], device=torch_device),
            scalars=_as_tensor(scalars[None], device=torch_device),
            robot_type=_as_tensor(robot_type[None], device=torch_device),
            scan=_as_tensor(scan[None], device=torch_device),
        )
        return CandidateBatch(
            snapshot=snapshot,
            candidate_world_xy=candidate_world,
            candidate_cells=tuple(candidate_cells),
            paths=tuple(tuple(row) for row in paths),
            information_gain_cells=information_gain_cells,
            path_steps=path_steps,
        )


__all__ = ["CandidateBatch", "FrontierCandidateProvider"]
