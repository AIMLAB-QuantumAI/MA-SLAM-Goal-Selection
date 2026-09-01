"""Project Isaac RayCaster hit positions into a deduplicated 2D ground-plane belief."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from pathlib import Path
from typing import Iterable

import numpy as np

from .errors import Isaac3DContractError, Isaac3DSensorError


UNKNOWN: np.int8 = np.int8(-1)
FREE: np.int8 = np.int8(0)
OCCUPIED: np.int8 = np.int8(1)


@dataclass(frozen=True)
class OccupancyStats:
    known_free_area_m2: float
    known_occupied_area_m2: float
    unknown_area_m2: float
    reachable_denominator_cells: int
    reachable_denominator_area_m2: float
    coverage: float
    new_free_area_m2: float
    frame_token: int


@dataclass(frozen=True)
class ProjectedScan:
    origins_xyz: np.ndarray
    hit_positions_xyz: tuple[np.ndarray, ...]
    ray_directions_xy: tuple[np.ndarray, ...]
    max_ranges_m: tuple[float, ...]
    frame_token: int


def _bresenham(start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int]]:
    """Return inclusive integer row/column cells on a deterministic Bresenham line."""

    row0, col0 = start
    row1, col1 = end
    cells: list[tuple[int, int]] = []
    delta_col = abs(col1 - col0)
    step_col = 1 if col0 < col1 else -1
    delta_row = -abs(row1 - row0)
    step_row = 1 if row0 < row1 else -1
    error = delta_col + delta_row
    row, col = row0, col0
    while True:
        cells.append((row, col))
        if row == row1 and col == col1:
            break
        twice = 2 * error
        if twice >= delta_row:
            error += delta_row
            col += step_col
        if twice <= delta_col:
            error += delta_col
            row += step_row
    return cells


def _component_from_seed(mask: np.ndarray, seed: tuple[int, int]) -> np.ndarray:
    if mask.dtype != np.bool_ or mask.ndim != 2:
        raise Isaac3DContractError("reachable mask must be rank-2 bool")
    height, width = mask.shape
    row, col = seed
    if not (0 <= row < height and 0 <= col < width and mask[row, col]):
        raise Isaac3DContractError(f"reachable-component seed is not free: {seed}")
    seen = np.zeros_like(mask, dtype=np.bool_)
    seen[row, col] = True
    queue: deque[tuple[int, int]] = deque([(row, col)])
    while queue:
        current_row, current_col = queue.popleft()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                nr, nc = current_row + dr, current_col + dc
                if 0 <= nr < height and 0 <= nc < width and mask[nr, nc] and not seen[nr, nc]:
                    seen[nr, nc] = True
                    queue.append((nr, nc))
    return seen


def load_validated_reachable_component(
    pgm_path: str | Path,
    yaml_path: str | Path,
    *,
    occupancy_cell: float,
    seed_world_xy: tuple[float, float],
    expected_shape: tuple[int, int],
    expected_denominator: int | None = None,
) -> np.ndarray:
    """Reuse the project-owned V2 map parser and return the seed's reachable free component."""

    from ...evaluation.spawn_suite import load_fixed_vendor_map

    metadata = load_fixed_vendor_map(Path(pgm_path), Path(yaml_path), cell=occupancy_cell)
    if tuple(metadata.resampled_shape) != tuple(expected_shape):
        raise Isaac3DContractError(
            f"validated map shape {metadata.resampled_shape} != configured {expected_shape}"
        )
    origin_x, origin_y = metadata.origin[:2]
    seed_col = math.floor((seed_world_xy[0] - origin_x) / occupancy_cell)
    seed_row = math.floor((seed_world_xy[1] - origin_y) / occupancy_cell)
    component = _component_from_seed(metadata.raw_free_mask, (seed_row, seed_col))
    count = int(component.sum())
    if expected_denominator is not None and count != expected_denominator:
        raise Isaac3DContractError(
            f"reachable denominator {count} != validated expected {expected_denominator}"
        )
    return component


class GroundPlaneOccupancy:
    """Monotone UNKNOWN/FREE/OCCUPIED belief with sensor-frame deduplication."""

    def __init__(
        self,
        *,
        shape: tuple[int, int],
        cell: float,
        origin_xy: tuple[float, float],
        reachable_mask: np.ndarray,
    ) -> None:
        if len(shape) != 2 or min(shape) < 1:
            raise Isaac3DContractError("occupancy shape must contain two positive dimensions")
        if not math.isfinite(cell) or cell <= 0:
            raise Isaac3DContractError("occupancy cell must be finite and positive")
        if tuple(reachable_mask.shape) != tuple(shape) or reachable_mask.dtype != np.bool_:
            raise Isaac3DContractError("reachable_mask must be bool with the configured occupancy shape")
        self.shape = (int(shape[0]), int(shape[1]))
        self.cell = float(cell)
        self.origin_xy = (float(origin_xy[0]), float(origin_xy[1]))
        self.reachable_mask = np.ascontiguousarray(reachable_mask, dtype=np.bool_)
        self.belief = np.full(self.shape, UNKNOWN, dtype=np.int8)
        self._last_frame_token: int | None = None
        self._previous_reachable_free = 0

    @property
    def last_frame_token(self) -> int | None:
        return self._last_frame_token

    def world_to_cell(self, xy: Iterable[float], *, clip: bool = False) -> tuple[int, int]:
        x, y = (float(value) for value in xy)
        col = math.floor((x - self.origin_xy[0]) / self.cell)
        row = math.floor((y - self.origin_xy[1]) / self.cell)
        if clip:
            row = min(max(row, 0), self.shape[0] - 1)
            col = min(max(col, 0), self.shape[1] - 1)
        return row, col

    def cell_to_world(self, cell: tuple[int, int]) -> tuple[float, float]:
        row, col = cell
        return (
            self.origin_xy[0] + (col + 0.5) * self.cell,
            self.origin_xy[1] + (row + 0.5) * self.cell,
        )

    def _inside(self, cell: tuple[int, int]) -> bool:
        row, col = cell
        return 0 <= row < self.shape[0] and 0 <= col < self.shape[1]

    def integrate(self, scan: ProjectedScan) -> OccupancyStats:
        """Integrate one unique RayCaster frame for all four robots exactly once."""

        if isinstance(scan.frame_token, bool) or not isinstance(scan.frame_token, int):
            raise Isaac3DSensorError("frame_token must be an integer")
        if self._last_frame_token is not None and scan.frame_token <= self._last_frame_token:
            raise Isaac3DSensorError(
                f"sensor frame {scan.frame_token} was already integrated; last={self._last_frame_token}"
            )
        origins = np.asarray(scan.origins_xyz, dtype=np.float64)
        robot_count = len(scan.hit_positions_xyz)
        if origins.shape != (robot_count, 3):
            raise Isaac3DSensorError(
                f"origins_xyz must be ({robot_count},3), got {origins.shape}"
            )
        if len(scan.ray_directions_xy) != robot_count or len(scan.max_ranges_m) != robot_count:
            raise Isaac3DSensorError("hit/direction/range robot dimensions must match")

        for robot in range(robot_count):
            hits = np.asarray(scan.hit_positions_xyz[robot], dtype=np.float64)
            directions = np.asarray(scan.ray_directions_xy[robot], dtype=np.float64)
            if hits.ndim != 2 or hits.shape[1] != 3:
                raise Isaac3DSensorError(f"robot {robot} hit tensor must be (beams,3)")
            if directions.shape != (hits.shape[0], 2):
                raise Isaac3DSensorError(
                    f"robot {robot} direction tensor {directions.shape} != {(hits.shape[0], 2)}"
                )
            max_range = float(scan.max_ranges_m[robot])
            if not math.isfinite(max_range) or max_range <= 0:
                raise Isaac3DSensorError(f"robot {robot} max range must be finite and positive")
            origin_xy = origins[robot, :2]
            start = self.world_to_cell(origin_xy, clip=True)
            for beam in range(hits.shape[0]):
                hit_valid = bool(np.isfinite(hits[beam]).all())
                if hit_valid:
                    endpoint_xy = hits[beam, :2]
                else:
                    direction = directions[beam]
                    norm = float(np.linalg.norm(direction))
                    if not math.isfinite(norm) or norm <= 1e-9:
                        raise Isaac3DSensorError(
                            f"robot {robot} beam {beam} has invalid no-hit direction"
                        )
                    endpoint_xy = origin_xy + direction / norm * max_range
                end = self.world_to_cell(endpoint_xy, clip=True)
                line = _bresenham(start, end)
                free_cells = line[:-1] if hit_valid else line
                for cell in free_cells:
                    if self._inside(cell) and self.belief[cell] == UNKNOWN:
                        self.belief[cell] = FREE
                if hit_valid and self._inside(line[-1]):
                    self.belief[line[-1]] = OCCUPIED

        self._last_frame_token = scan.frame_token
        return self.stats(frame_token=scan.frame_token)

    def stats(self, *, frame_token: int | None = None) -> OccupancyStats:
        area = self.cell * self.cell
        reachable_free = int(np.count_nonzero((self.belief == FREE) & self.reachable_mask))
        denominator = int(self.reachable_mask.sum())
        new_free = max(0, reachable_free - self._previous_reachable_free)
        self._previous_reachable_free = reachable_free
        return OccupancyStats(
            known_free_area_m2=float(np.count_nonzero(self.belief == FREE) * area),
            known_occupied_area_m2=float(np.count_nonzero(self.belief == OCCUPIED) * area),
            unknown_area_m2=float(np.count_nonzero(self.belief == UNKNOWN) * area),
            reachable_denominator_cells=denominator,
            reachable_denominator_area_m2=float(denominator * area),
            coverage=float(reachable_free / max(denominator, 1)),
            new_free_area_m2=float(new_free * area),
            frame_token=int(self._last_frame_token if frame_token is None else frame_token),
        )

    def map_features(
        self,
        *,
        robot_xy: np.ndarray,
        output_shape: tuple[int, int] = (128, 128),
    ) -> np.ndarray:
        """Return binary free/unknown/occupied/robot channels at the TASK-006 shape."""

        rows = np.linspace(0, self.shape[0] - 1, output_shape[0]).round().astype(np.int64)
        cols = np.linspace(0, self.shape[1] - 1, output_shape[1]).round().astype(np.int64)
        sampled = self.belief[np.ix_(rows, cols)]
        channels = np.zeros((4, output_shape[0], output_shape[1]), dtype=np.float32)
        channels[0] = sampled == FREE
        channels[1] = sampled == UNKNOWN
        channels[2] = sampled == OCCUPIED
        for xy in np.asarray(robot_xy, dtype=np.float64):
            row, col = self.world_to_cell(xy, clip=True)
            out_row = int(round(row / max(self.shape[0] - 1, 1) * (output_shape[0] - 1)))
            out_col = int(round(col / max(self.shape[1] - 1, 1) * (output_shape[1] - 1)))
            channels[3, out_row, out_col] = 1.0
        return channels


def sector_scan_from_hits(
    origin_xyz: np.ndarray,
    hit_positions_xyz: np.ndarray,
    *,
    max_range_m: float,
    sectors: int = 16,
) -> np.ndarray:
    hits = np.asarray(hit_positions_xyz, dtype=np.float64)
    origin = np.asarray(origin_xyz, dtype=np.float64)
    if hits.ndim != 2 or hits.shape[1] != 3 or origin.shape != (3,):
        raise Isaac3DSensorError("sector scan requires origin (3,) and hits (beams,3)")
    distances = np.full(hits.shape[0], float(max_range_m), dtype=np.float64)
    valid = np.isfinite(hits).all(axis=1)
    distances[valid] = np.linalg.norm(hits[valid] - origin[None, :], axis=1)
    result = np.ones(sectors, dtype=np.float32)
    for sector, indices in enumerate(np.array_split(np.arange(hits.shape[0]), sectors)):
        if indices.size:
            result[sector] = np.float32(
                min(1.0, max(0.0, float(distances[indices].min()) / max_range_m))
            )
    return result


__all__ = [
    "FREE",
    "GroundPlaneOccupancy",
    "OCCUPIED",
    "OccupancyStats",
    "ProjectedScan",
    "UNKNOWN",
    "load_validated_reachable_component",
    "sector_scan_from_hits",
]
