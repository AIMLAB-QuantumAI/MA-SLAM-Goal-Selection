"""Deterministic fixed-map spawn-suite construction and validation.

The module reproduces the vendor map-loading semantics from text and arrays only.
It never imports or executes the external environment.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import struct
from typing import Mapping, Sequence

import numpy as np
import torch
import torch.nn.functional as torch_functional


SCHEMA_VERSION = "fixed-map-spawn-suite-v1"
SUITE_ID = "POHANG-SPAWN-EVAL-V1"
CLASSIFICATION = "held_out_evaluation"
SCENARIO_FINGERPRINT_VERSION = "fixed-map-spawn-scenario-v1"
GENERATOR_SEED = 2026072014
CELL = 0.10
CANDIDATE_STRIDE_METRES = 0.50
FREE_DOWNSAMPLE_THRESH = 0.75
ROBOT_TYPES = ("LoCoBot", "LoCoBot", "LoCoBot", "Stretch")
HEADINGS = (0.0, 0.0, 0.0, 0.0)
BASELINE_SPAWNS = ((8.0, 0.0), (8.0, 2.7), (8.0, -2.5), (8.0, -5.0))
MINIMUM_PAIRWISE_DISTANCE = 1.0


class SpawnSuiteError(Exception):
    """Base class for public TASK-014 failures."""


class SpawnSuiteMapError(SpawnSuiteError):
    """Raised when fixed-map parsing fails."""


class SpawnSuiteConfigError(SpawnSuiteError):
    """Raised when suite configuration is not the fixed contract."""


class SpawnSuiteValidationError(SpawnSuiteError):
    """Raised when a scenario or capture violates the contract."""


class SpawnSuiteGenerationError(SpawnSuiteError):
    """Raised when deterministic generation cannot produce the suite."""


class SpawnSuiteArtifactError(SpawnSuiteError):
    """Raised when strict artifact persistence fails."""


@dataclass(frozen=True)
class MapMetadata:
    pgm_path: Path
    yaml_path: Path
    pgm_sha256: str
    yaml_sha256: str
    image: str
    native_resolution: float
    origin: tuple[float, float, float]
    negate: int
    occupied_threshold: float
    free_threshold: float
    native_shape: tuple[int, int]
    resampled_shape: tuple[int, int]
    cell: float
    free_downsample_threshold: float
    raw_free_mask: np.ndarray
    component_labels: np.ndarray
    largest_component_id: int
    largest_component_cell_count: int
    largest_component_area_m2: float
    largest_component_mask_sha256: str
    locobot_safe_center_mask: np.ndarray
    stretch_safe_center_mask: np.ndarray


@dataclass(frozen=True)
class RobotGeometry:
    robot_type: str
    circumscribed_radius_m: float
    additional_margin_m: float
    clearance_radius_cells: int


@dataclass(frozen=True)
class SpawnScenario:
    scenario_id: str
    split: str
    spawns: tuple[tuple[float, float], ...]
    scenario_sha256: str
    stratum: str
    team_centroid: tuple[float, float]
    pairwise_distance_matrix: tuple[tuple[float, ...], ...]
    minimum_pairwise_distance: float
    mean_pairwise_distance: float
    maximum_pairwise_distance: float
    rms_spread: float
    stretch_to_locobot_centroid_distance: float
    clearance_per_robot: tuple[float, ...]
    bounding_box_width: float
    bounding_box_height: float
    component_id: int
    component_cell_count: int
    component_area_m2: float
    component_mask_sha256: str
    static_validation_passed: bool
    reset_validation: Mapping[str, object]


@dataclass(frozen=True)
class FixedMapSpawnSuite:
    schema_version: str
    suite_id: str
    classification: str
    map_metadata: MapMetadata
    cell: float
    robot_types: tuple[str, ...]
    heading_policy: str
    generation: Mapping[str, object]
    static_validation_contract: Mapping[str, object]
    scenarios: tuple[SpawnScenario, ...]
    suite_sha256: str
    limitations: tuple[str, ...]


@dataclass(frozen=True)
class ResetCaptureEvidence:
    scenario_id: str
    capture_id: str
    initial_decision_fingerprint: str
    field_fingerprints: tuple[tuple[str, str], ...]
    reachable_tensor_sha256: str
    reachable_cell_count: int
    reachable_area_m2: float
    candidate_slot_count: int
    candidate_valid_edge_count: int
    valid_candidate_count_per_robot: tuple[int, ...]


@dataclass(frozen=True)
class SuiteValidationSummary:
    validation_passed: bool
    primary_capture_count: int
    repeat_capture_count: int
    unique_primary_fingerprint_count: int
    repeated_capture_matches: tuple[tuple[str, bool], ...]
    reachable_tensor_sha256: str
    reachable_cell_count: int
    reachable_area_m2: float
    failures: tuple[str, ...]


LOCOBOT_GEOMETRY = RobotGeometry("LoCoBot", 0.198, 0.050, 3)
STRETCH_GEOMETRY = RobotGeometry("Stretch", 0.280, 0.050, 4)
ROBOT_GEOMETRIES = (
    LOCOBOT_GEOMETRY,
    LOCOBOT_GEOMETRY,
    LOCOBOT_GEOMETRY,
    STRETCH_GEOMETRY,
)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _parse_yaml_metadata(path: Path) -> dict[str, object]:
    values: dict[str, object] = {}
    for line_number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" not in line:
            raise SpawnSuiteMapError(f"YAML line {line_number} lacks ':'")
        key, text = (part.strip() for part in line.split(":", 1))
        if key == "image":
            values[key] = text.strip("'\"")
        elif key in ("resolution", "occupied_thresh", "free_thresh"):
            values[key] = float(text)
        elif key == "negate":
            values[key] = int(text)
        elif key == "origin":
            if not text.startswith("[") or not text.endswith("]"):
                raise SpawnSuiteMapError("YAML origin must be a three-value list")
            parts = tuple(float(item.strip()) for item in text[1:-1].split(","))
            if len(parts) != 3:
                raise SpawnSuiteMapError("YAML origin must contain three values")
            values[key] = parts
    required = {"image", "resolution", "origin", "negate", "occupied_thresh", "free_thresh"}
    missing = sorted(required - set(values))
    if missing:
        raise SpawnSuiteMapError(f"YAML metadata is missing keys {missing}")
    return values


def _parse_p2(path: Path) -> tuple[np.ndarray, int]:
    tokens: list[str] = []
    for raw in path.read_text(encoding="latin-1").splitlines():
        tokens.extend(raw.split("#", 1)[0].split())
    if len(tokens) < 4 or tokens[0] != "P2":
        raise SpawnSuiteMapError("fixed map must use ASCII P2 PGM")
    try:
        width, height, maximum = (int(value) for value in tokens[1:4])
        pixels = np.asarray([int(value) for value in tokens[4:]], dtype=np.int32)
    except ValueError as exc:
        raise SpawnSuiteMapError("PGM header or pixels are not integers") from exc
    if width < 1 or height < 1 or maximum != 255:
        raise SpawnSuiteMapError("PGM requires positive dimensions and max value 255")
    if pixels.size != width * height:
        raise SpawnSuiteMapError(
            f"PGM pixel count mismatch: expected {width * height}, found {pixels.size}"
        )
    if bool(((pixels < 0) | (pixels > maximum)).any()):
        raise SpawnSuiteMapError("PGM pixel lies outside [0,255]")
    return pixels.reshape(height, width), maximum


def _component_labels(mask: np.ndarray) -> tuple[np.ndarray, tuple[int, ...]]:
    if mask.ndim != 2 or mask.dtype != np.bool_:
        raise SpawnSuiteMapError("component input must be a rank-2 bool array")
    height, width = mask.shape
    labels = np.zeros(mask.shape, dtype=np.int32)
    sizes: list[int] = []
    component_id = 0
    for row, col in zip(*np.where(mask)):
        if labels[row, col] != 0:
            continue
        component_id += 1
        labels[row, col] = component_id
        queue: deque[tuple[int, int]] = deque([(int(row), int(col))])
        size = 0
        while queue:
            current_row, current_col = queue.popleft()
            size += 1
            for delta_row in (-1, 0, 1):
                for delta_col in (-1, 0, 1):
                    if delta_row == 0 and delta_col == 0:
                        continue
                    next_row = current_row + delta_row
                    next_col = current_col + delta_col
                    if (
                        0 <= next_row < height
                        and 0 <= next_col < width
                        and mask[next_row, next_col]
                        and labels[next_row, next_col] == 0
                    ):
                        labels[next_row, next_col] = component_id
                        queue.append((next_row, next_col))
        sizes.append(size)
    if not sizes:
        raise SpawnSuiteMapError("resampled map has no free connected component")
    return labels, tuple(sizes)


def _safe_center_mask(free_mask: np.ndarray, radius_cells: int) -> np.ndarray:
    occupied = torch.from_numpy((~free_mask).astype(np.float32))[None, None]
    kernel = 2 * radius_cells + 1
    dilated = torch_functional.max_pool2d(
        occupied, kernel_size=kernel, stride=1, padding=radius_cells
    )[0, 0].numpy() > 0.0
    safe = free_mask & ~dilated
    safe[:radius_cells, :] = False
    safe[-radius_cells:, :] = False
    safe[:, :radius_cells] = False
    safe[:, -radius_cells:] = False
    return np.ascontiguousarray(safe)


def load_fixed_vendor_map(
    pgm_path: Path,
    yaml_path: Path,
    *,
    cell: float = CELL,
) -> MapMetadata:
    """Parse the one fixed vendor map without importing vendor code."""

    pgm_path = Path(pgm_path).resolve(strict=True)
    yaml_path = Path(yaml_path).resolve(strict=True)
    if pgm_path.name != "map_pohang_open.pgm" or yaml_path.name != "map_pohang_open.yaml":
        raise SpawnSuiteConfigError("only map_pohang_open.pgm/.yaml are accepted")
    if not math.isclose(float(cell), CELL, rel_tol=0.0, abs_tol=1e-12):
        raise SpawnSuiteConfigError("fixed suite cell must equal 0.10 m")
    metadata = _parse_yaml_metadata(yaml_path)
    if metadata["image"] != pgm_path.name:
        raise SpawnSuiteMapError("YAML image does not name the fixed PGM")
    native, _ = _parse_p2(pgm_path)
    resolution = float(metadata["resolution"])
    if not math.isfinite(resolution) or resolution <= 0:
        raise SpawnSuiteMapError("YAML resolution must be finite and positive")
    occupancy_probability = (255.0 - native.astype(np.float64)) / 255.0
    if int(metadata["negate"]):
        occupancy_probability = 1.0 - occupancy_probability
    native_free = occupancy_probability < float(metadata["free_thresh"])
    native_free = np.flipud(native_free).copy()
    native_height, native_width = native_free.shape
    target_height = max(1, round(native_height * resolution / cell))
    target_width = max(1, round(native_width * resolution / cell))
    source = torch.from_numpy(native_free.astype(np.float32))[None, None]
    fraction_free = torch_functional.interpolate(
        source, size=(target_height, target_width), mode="area"
    )[0, 0]
    raw_free = np.ascontiguousarray(
        (fraction_free >= FREE_DOWNSAMPLE_THRESH).numpy().astype(np.bool_)
    )
    labels, sizes = _component_labels(raw_free)
    largest_id = int(np.argmax(np.asarray(sizes))) + 1
    largest_count = int(sizes[largest_id - 1])
    largest_mask = np.ascontiguousarray(labels == largest_id, dtype=np.bool_)
    return MapMetadata(
        pgm_path=pgm_path,
        yaml_path=yaml_path,
        pgm_sha256=_sha256_file(pgm_path),
        yaml_sha256=_sha256_file(yaml_path),
        image=str(metadata["image"]),
        native_resolution=resolution,
        origin=tuple(float(value) for value in metadata["origin"]),
        negate=int(metadata["negate"]),
        occupied_threshold=float(metadata["occupied_thresh"]),
        free_threshold=float(metadata["free_thresh"]),
        native_shape=(native_height, native_width),
        resampled_shape=(target_height, target_width),
        cell=float(cell),
        free_downsample_threshold=FREE_DOWNSAMPLE_THRESH,
        raw_free_mask=raw_free,
        component_labels=np.ascontiguousarray(labels),
        largest_component_id=largest_id,
        largest_component_cell_count=largest_count,
        largest_component_area_m2=float(largest_count * cell * cell),
        largest_component_mask_sha256=hashlib.sha256(largest_mask.tobytes()).hexdigest(),
        locobot_safe_center_mask=_safe_center_mask(raw_free, 3),
        stretch_safe_center_mask=_safe_center_mask(raw_free, 4),
    )


def canonicalize_spawns(
    spawns: Sequence[Sequence[float]],
) -> tuple[tuple[float, float], ...]:
    if len(spawns) != 4:
        raise SpawnSuiteValidationError("scenario must contain exactly four spawns")
    normalized: list[tuple[float, float]] = []
    for robot, coordinate in enumerate(spawns):
        if len(coordinate) != 2:
            raise SpawnSuiteValidationError(f"spawn {robot} must contain x and y")
        point = (float(coordinate[0]), float(coordinate[1]))
        if not all(math.isfinite(value) for value in point):
            raise SpawnSuiteValidationError(f"spawn {robot} is not finite")
        normalized.append(point)
    return tuple(sorted(normalized[:3])) + (normalized[3],)


def _framed(digest: object, value: bytes) -> None:
    digest.update(struct.pack(">Q", len(value)))
    digest.update(value)


def scenario_fingerprint(
    spawns: Sequence[Sequence[float]],
    *,
    map_pgm_sha256: str,
    map_yaml_sha256: str,
    cell: float = CELL,
) -> str:
    canonical = canonicalize_spawns(spawns)
    digest = hashlib.sha256()
    for text in (
        SCENARIO_FINGERPRINT_VERSION,
        map_pgm_sha256,
        map_yaml_sha256,
    ):
        _framed(digest, text.encode("ascii"))
    digest.update(struct.pack(">d", float(cell)))
    for robot_type in ROBOT_TYPES:
        _framed(digest, robot_type.encode("ascii"))
    for x, y in canonical:
        digest.update(struct.pack(">dd", x, y))
    for heading in HEADINGS:
        digest.update(struct.pack(">d", heading))
    return digest.hexdigest()


def _world_to_cell(metadata: MapMetadata, point: tuple[float, float]) -> tuple[int, int]:
    origin_x, origin_y, _ = metadata.origin
    col = math.floor((point[0] - origin_x) / metadata.cell)
    row = math.floor((point[1] - origin_y) / metadata.cell)
    return int(row), int(col)


def _cell_to_world(metadata: MapMetadata, row: int, col: int) -> tuple[float, float]:
    origin_x, origin_y, _ = metadata.origin
    return (
        float(origin_x + (col + 0.5) * metadata.cell),
        float(origin_y + (row + 0.5) * metadata.cell),
    )


def _clearance_m(metadata: MapMetadata, row: int, col: int) -> float:
    occupied_rows, occupied_cols = np.where(~metadata.raw_free_mask)
    obstacle_distance = float("inf")
    if occupied_rows.size:
        squared = (occupied_rows - row) ** 2 + (occupied_cols - col) ** 2
        obstacle_distance = float(math.sqrt(float(squared.min())) * metadata.cell)
    height, width = metadata.raw_free_mask.shape
    boundary_distance = min(
        (row + 0.5) * metadata.cell,
        (height - row - 0.5) * metadata.cell,
        (col + 0.5) * metadata.cell,
        (width - col - 0.5) * metadata.cell,
    )
    return float(min(obstacle_distance, boundary_distance))


def _descriptor(
    spawns: tuple[tuple[float, float], ...], clearance: tuple[float, ...]
) -> tuple[float, ...]:
    points = np.asarray(spawns, dtype=np.float64)
    centroid = points.mean(axis=0)
    distances = np.linalg.norm(points[:, None, :] - points[None, :, :], axis=2)
    upper = distances[np.triu_indices(4, 1)]
    rms = math.sqrt(float(np.mean(np.sum((points - centroid) ** 2, axis=1))))
    locobot_centroid = points[:3].mean(axis=0)
    return tuple(float(value) for value in points.reshape(-1)) + (
        float(centroid[0]),
        float(centroid[1]),
        float(upper.min()),
        float(upper.mean()),
        float(upper.max()),
        float(rms),
        float(np.linalg.norm(points[3] - locobot_centroid)),
        float(min(clearance[:3])),
        float(clearance[3]),
        float(points[:, 0].max() - points[:, 0].min()),
        float(points[:, 1].max() - points[:, 1].min()),
    )


def validate_spawn_scenario(
    metadata: MapMetadata,
    spawns: Sequence[Sequence[float]],
    *,
    scenario_id: str = "SYNTHETIC",
    stratum: str = "unassigned",
) -> SpawnScenario:
    """Validate and canonicalize one four-robot scenario."""

    if not isinstance(metadata, MapMetadata):
        raise SpawnSuiteConfigError("metadata must be MapMetadata")
    canonical = canonicalize_spawns(spawns)
    if len(set(canonical)) != 4:
        raise SpawnSuiteValidationError("spawn coordinates must be distinct")
    height, width = metadata.raw_free_mask.shape
    cells: list[tuple[int, int]] = []
    clearances: list[float] = []
    safe_masks = (
        metadata.locobot_safe_center_mask,
        metadata.locobot_safe_center_mask,
        metadata.locobot_safe_center_mask,
        metadata.stretch_safe_center_mask,
    )
    baseline_geometry = set(canonical[:3]) == set(BASELINE_SPAWNS[:3]) and canonical[3] == BASELINE_SPAWNS[3]
    for robot, point in enumerate(canonical):
        row, col = _world_to_cell(metadata, point)
        if not (0 <= row < height and 0 <= col < width):
            raise SpawnSuiteValidationError(f"spawn {robot} is out of bounds at {(row, col)}")
        if not metadata.raw_free_mask[row, col]:
            raise SpawnSuiteValidationError(f"spawn {robot} does not map to raw free space")
        if not safe_masks[robot][row, col]:
            raise SpawnSuiteValidationError(f"spawn {robot} violates type-specific clearance")
        if metadata.component_labels[row, col] != metadata.largest_component_id:
            raise SpawnSuiteValidationError(f"spawn {robot} is outside the largest component")
        # The transferred TASK-013 baseline is an authoritative legacy world-coordinate
        # set and is retained exactly. Newly generated variants must use cell centers.
        if not baseline_geometry:
            center = _cell_to_world(metadata, row, col)
            if not (
                math.isclose(point[0], center[0], rel_tol=0.0, abs_tol=1e-9)
                and math.isclose(point[1], center[1], rel_tol=0.0, abs_tol=1e-9)
            ):
                raise SpawnSuiteValidationError(
                    f"spawn {robot} must use its grid-cell center; point={point}, center={center}"
                )
        cells.append((row, col))
        clearances.append(_clearance_m(metadata, row, col))
    if len(set(cells)) != 4:
        raise SpawnSuiteValidationError("scenario must occupy four distinct grid cells")
    points = np.asarray(canonical, dtype=np.float64)
    distance_matrix = np.linalg.norm(points[:, None, :] - points[None, :, :], axis=2)
    upper = distance_matrix[np.triu_indices(4, 1)]
    if bool((upper < MINIMUM_PAIRWISE_DISTANCE - 1e-12).any()):
        raise SpawnSuiteValidationError("minimum pairwise center distance is below 1.0 m")
    for i in range(4):
        for j in range(i + 1, 4):
            required = (
                ROBOT_GEOMETRIES[i].circumscribed_radius_m
                + ROBOT_GEOMETRIES[j].circumscribed_radius_m
                + 0.10
            )
            if distance_matrix[i, j] < required - 1e-12:
                raise SpawnSuiteValidationError(
                    f"robots {i},{j} violate collision separation {required}"
                )
    centroid = points.mean(axis=0)
    locobot_centroid = points[:3].mean(axis=0)
    rms = math.sqrt(float(np.mean(np.sum((points - centroid) ** 2, axis=1))))
    return SpawnScenario(
        scenario_id=scenario_id,
        split=CLASSIFICATION,
        spawns=canonical,
        scenario_sha256=scenario_fingerprint(
            canonical,
            map_pgm_sha256=metadata.pgm_sha256,
            map_yaml_sha256=metadata.yaml_sha256,
            cell=metadata.cell,
        ),
        stratum=stratum,
        team_centroid=(float(centroid[0]), float(centroid[1])),
        pairwise_distance_matrix=tuple(
            tuple(float(value) for value in row) for row in distance_matrix
        ),
        minimum_pairwise_distance=float(upper.min()),
        mean_pairwise_distance=float(upper.mean()),
        maximum_pairwise_distance=float(upper.max()),
        rms_spread=float(rms),
        stretch_to_locobot_centroid_distance=float(
            np.linalg.norm(points[3] - locobot_centroid)
        ),
        clearance_per_robot=tuple(clearances),
        bounding_box_width=float(points[:, 0].max() - points[:, 0].min()),
        bounding_box_height=float(points[:, 1].max() - points[:, 1].min()),
        component_id=metadata.largest_component_id,
        component_cell_count=metadata.largest_component_cell_count,
        component_area_m2=metadata.largest_component_area_m2,
        component_mask_sha256=metadata.largest_component_mask_sha256,
        static_validation_passed=True,
        reset_validation={"status": "pending", "capture_id": scenario_id},
    )


def _select_farthest(
    candidates: list[SpawnScenario], count: int
) -> tuple[list[SpawnScenario], list[str]]:
    if len(candidates) < count:
        raise SpawnSuiteGenerationError(
            f"stratum has {len(candidates)} candidates but requires {count}"
        )
    candidates = sorted(candidates, key=lambda item: item.scenario_sha256)
    matrix = np.asarray(
        [_descriptor(item.spawns, item.clearance_per_robot) for item in candidates],
        dtype=np.float64,
    )
    minimum = matrix.min(axis=0)
    span = matrix.max(axis=0) - minimum
    span[span == 0.0] = 1.0
    normalized = (matrix - minimum) / span
    selected_indices = [0]
    remaining = set(range(1, len(candidates)))
    while len(selected_indices) < count:
        best_index = None
        best_distance = -1.0
        for index in sorted(remaining, key=lambda value: candidates[value].scenario_sha256):
            distance = min(
                float(np.linalg.norm(normalized[index] - normalized[chosen]))
                for chosen in selected_indices
            )
            if distance > best_distance + 1e-15:
                best_distance = distance
                best_index = index
        assert best_index is not None
        selected_indices.append(best_index)
        remaining.remove(best_index)
    selected = [candidates[index] for index in selected_indices]
    rejected = [
        item.scenario_sha256
        for index, item in enumerate(candidates)
        if index not in set(selected_indices)
    ]
    return selected, rejected


def generate_fixed_map_spawn_suite(
    metadata: MapMetadata,
    *,
    seed: int = GENERATOR_SEED,
) -> FixedMapSpawnSuite:
    """Generate baseline plus 15 deterministic geometry-diverse variants."""

    if seed != GENERATOR_SEED:
        raise SpawnSuiteConfigError(f"generator seed must equal {GENERATOR_SEED}")
    baseline = validate_spawn_scenario(
        metadata, BASELINE_SPAWNS, scenario_id="S00_baseline", stratum="baseline"
    )
    stride_cells = int(round(CANDIDATE_STRIDE_METRES / metadata.cell))
    if stride_cells != 5:
        raise SpawnSuiteGenerationError("candidate stride must resolve to five cells")
    largest = metadata.component_labels == metadata.largest_component_id
    locobot_cells = [
        (row, col)
        for row in range(0, metadata.raw_free_mask.shape[0], stride_cells)
        for col in range(0, metadata.raw_free_mask.shape[1], stride_cells)
        if largest[row, col] and metadata.locobot_safe_center_mask[row, col]
    ]
    stretch_cells = [
        cell
        for cell in locobot_cells
        if metadata.stretch_safe_center_mask[cell[0], cell[1]]
    ]
    if len(locobot_cells) < 4 or not stretch_cells:
        raise SpawnSuiteGenerationError("candidate grid has insufficient safe points")
    rng = np.random.default_rng(seed)
    target_pool_size = 3000
    maximum_attempts = 100000
    pool: list[SpawnScenario] = []
    observed = {baseline.scenario_sha256}
    rejected = {
        "duplicate_hash": 0,
        "duplicate_coordinate": 0,
        "pairwise_distance": 0,
        "static_validation": 0,
    }
    for _ in range(maximum_attempts):
        if len(pool) >= target_pool_size:
            break
        locobot_indices = rng.choice(len(locobot_cells), size=3, replace=False)
        chosen_cells = [locobot_cells[int(index)] for index in locobot_indices]
        chosen_cells.append(stretch_cells[int(rng.integers(0, len(stretch_cells)))])
        if len(set(chosen_cells)) != 4:
            rejected["duplicate_coordinate"] += 1
            continue
        spawns = tuple(_cell_to_world(metadata, row, col) for row, col in chosen_cells)
        points = np.asarray(spawns, dtype=np.float64)
        upper = np.linalg.norm(points[:, None, :] - points[None, :, :], axis=2)[
            np.triu_indices(4, 1)
        ]
        if bool((upper < MINIMUM_PAIRWISE_DISTANCE - 1e-12).any()):
            rejected["pairwise_distance"] += 1
            continue
        try:
            scenario = validate_spawn_scenario(metadata, spawns)
        except SpawnSuiteValidationError:
            rejected["static_validation"] += 1
            continue
        if scenario.scenario_sha256 in observed:
            rejected["duplicate_hash"] += 1
            continue
        observed.add(scenario.scenario_sha256)
        pool.append(scenario)
    if len(pool) < 15:
        raise SpawnSuiteGenerationError(
            f"deterministic candidate pool has only {len(pool)} valid scenarios"
        )
    means = np.asarray([item.mean_pairwise_distance for item in pool], dtype=np.float64)
    lower, upper = (float(value) for value in np.quantile(means, (1.0 / 3.0, 2.0 / 3.0)))
    strata = {
        "compact": [item for item in pool if item.mean_pairwise_distance < lower],
        "medium": [item for item in pool if lower <= item.mean_pairwise_distance < upper],
        "dispersed": [item for item in pool if item.mean_pairwise_distance >= upper],
    }
    selected_by_stratum: dict[str, list[SpawnScenario]] = {}
    unselected_hashes: dict[str, list[str]] = {}
    for name in ("compact", "medium", "dispersed"):
        selected, unselected = _select_farthest(strata[name], 5)
        selected_by_stratum[name] = selected
        unselected_hashes[name] = unselected
    scenarios = [baseline]
    next_id = 1
    for stratum in ("compact", "medium", "dispersed"):
        for candidate in selected_by_stratum[stratum]:
            scenarios.append(
                SpawnScenario(
                    **{
                        **candidate.__dict__,
                        "scenario_id": f"S{next_id:02d}",
                        "stratum": stratum,
                        "reset_validation": {
                            "status": "pending",
                            "capture_id": f"S{next_id:02d}",
                        },
                    }
                )
            )
            next_id += 1
    if len(scenarios) != 16 or len({item.scenario_sha256 for item in scenarios}) != 16:
        raise SpawnSuiteGenerationError("suite scenario count or hash uniqueness failed")
    generation = {
        "generator_seed": seed,
        "candidate_stride_m": CANDIDATE_STRIDE_METRES,
        "candidate_stride_cells": stride_cells,
        "candidate_pool_target": target_pool_size,
        "candidate_pool_size": len(pool),
        "generation_attempt_limit": maximum_attempts,
        "rejected_candidate_counts": rejected,
        "mean_pairwise_quantiles": {"one_third": lower, "two_thirds": upper},
        "stratum_pool_counts": {name: len(values) for name, values in strata.items()},
        "selection": "stable-hash anchor then normalized-descriptor farthest-point",
        "descriptor_fields": [
            "canonical_spawn_coordinates",
            "team_centroid",
            "minimum_pairwise_distance",
            "mean_pairwise_distance",
            "maximum_pairwise_distance",
            "rms_spread",
            "stretch_to_locobot_centroid_distance",
            "minimum_locobot_clearance",
            "stretch_clearance",
            "bounding_box_width",
            "bounding_box_height",
        ],
        "unselected_candidate_counts": {
            name: len(values) for name, values in unselected_hashes.items()
        },
    }
    contract = {
        "locobot_radius_m": LOCOBOT_GEOMETRY.circumscribed_radius_m,
        "stretch_radius_m": STRETCH_GEOMETRY.circumscribed_radius_m,
        "additional_margin_m": 0.050,
        "locobot_clearance_radius_cells": 3,
        "stretch_clearance_radius_cells": 4,
        "minimum_pairwise_center_distance_m": MINIMUM_PAIRWISE_DISTANCE,
        "collision_pair_margin_m": 0.10,
        "connectivity": 8,
        "largest_component_required": True,
        "map_boundary_treated_as_occupied": True,
        "generated_coordinates_are_cell_centers": True,
        "baseline_coordinates_retained_from_task013": True,
    }
    suite = FixedMapSpawnSuite(
        schema_version=SCHEMA_VERSION,
        suite_id=SUITE_ID,
        classification=CLASSIFICATION,
        map_metadata=metadata,
        cell=CELL,
        robot_types=ROBOT_TYPES,
        heading_policy="all_zero",
        generation=generation,
        static_validation_contract=contract,
        scenarios=tuple(scenarios),
        suite_sha256="",
        limitations=(
            "This suite validates fixed-map spawn geometry and reset-only observations, not full-episode behavior.",
            "The three homogeneous LoCoBot coordinates are canonicalized lexicographically for persistence and hashing.",
            "The transferred TASK-013 baseline world coordinates are retained exactly even though they are not resampled grid-cell centers; generated variants use cell centers.",
            "The suite is held-out evaluation material and must be excluded from future training spawn generation by scenario hash.",
        ),
    )
    payload = suite_to_artifact(suite, include_suite_hash=False)
    suite_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    return FixedMapSpawnSuite(**{**suite.__dict__, "suite_sha256": suite_hash})


def _plain(value: object) -> object:
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise SpawnSuiteArtifactError("artifact contains NaN or infinity")
        return value
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    raise SpawnSuiteArtifactError(f"unsupported artifact value {type(value).__name__}")


def suite_to_artifact(
    suite: FixedMapSpawnSuite, *, include_suite_hash: bool = True
) -> dict[str, object]:
    metadata = suite.map_metadata
    def project_path(path: Path) -> str:
        parts = path.parts
        if "environment" in parts:
            return Path(*parts[parts.index("environment"):]).as_posix()
        return path.as_posix()
    scenarios = []
    for item in suite.scenarios:
        scenarios.append(_plain(item.__dict__))
    result = {
        "schema_version": suite.schema_version,
        "suite_id": suite.suite_id,
        "classification": suite.classification,
        "map": {
            "pgm": project_path(metadata.pgm_path),
            "yaml": project_path(metadata.yaml_path),
            "pgm_sha256": metadata.pgm_sha256,
            "yaml_sha256": metadata.yaml_sha256,
            "image": metadata.image,
            "native_resolution": metadata.native_resolution,
            "origin": metadata.origin,
            "negate": metadata.negate,
            "occupied_threshold": metadata.occupied_threshold,
            "free_threshold": metadata.free_threshold,
            "native_shape": metadata.native_shape,
            "resampled_shape": metadata.resampled_shape,
            "free_downsample_threshold": metadata.free_downsample_threshold,
        },
        "cell": suite.cell,
        "robot_types": suite.robot_types,
        "heading_policy": suite.heading_policy,
        "generation": suite.generation,
        "static_validation_contract": suite.static_validation_contract,
        "scenario_count": len(suite.scenarios),
        "scenarios": scenarios,
        "limitations": suite.limitations,
    }
    if include_suite_hash:
        result["suite_sha256"] = suite.suite_sha256
    result = _plain(result)
    json.dumps(result, sort_keys=True, allow_nan=False)
    return result


def atomic_write_json(path: Path, payload: Mapping[str, object]) -> None:
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise SpawnSuiteArtifactError(f"artifact path must be absent: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(_plain(payload), stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def compare_reset_captures(
    original: Mapping[str, object], repeat: Mapping[str, object]
) -> dict[str, object]:
    fingerprint_equal = (
        original.get("initial_decision_fingerprint")
        == repeat.get("initial_decision_fingerprint")
    )
    fields_equal = original.get("field_fingerprints") == repeat.get("field_fingerprints")
    return {
        "initial_decision_fingerprint_equal": fingerprint_equal,
        "all_eight_field_fingerprints_equal": fields_equal,
        "reproducible": fingerprint_equal and fields_equal,
    }


def validate_capture_collection(
    suite: Mapping[str, object], captures: Sequence[Mapping[str, object]]
) -> tuple[SuiteValidationSummary, dict[str, object]]:
    """Pure cross-capture validation used by tests and the comparator tool."""

    failures: list[str] = []
    scenarios = suite.get("scenarios")
    if not isinstance(scenarios, list) or len(scenarios) != 16:
        raise SpawnSuiteValidationError("suite must contain 16 scenarios")
    by_capture = {str(item.get("capture_id")): item for item in captures}
    primary_ids = [str(item["scenario_id"]) for item in scenarios]
    expected_ids = set(primary_ids) | {"S00_baseline_repeat", "S08_repeat"}
    if set(by_capture) != expected_ids:
        failures.append(
            f"capture IDs mismatch: missing={sorted(expected_ids-set(by_capture))}, extra={sorted(set(by_capture)-expected_ids)}"
        )
    primary = [by_capture[item] for item in primary_ids if item in by_capture]
    scenario_hashes = [str(item["scenario_sha256"]) for item in scenarios]
    if len(set(scenario_hashes)) != 16:
        failures.append("primary scenario hashes are not unique")
    fingerprints = [str(item.get("initial_decision_fingerprint")) for item in primary]
    if len(primary) != 16 or len(set(fingerprints)) != 16:
        failures.append("primary initial decision fingerprints are not unique")
    for i in range(len(primary)):
        for j in range(i + 1, len(primary)):
            if primary[i].get("field_fingerprints") == primary[j].get("field_fingerprints"):
                failures.append(
                    f"distinct primary captures have identical per-field fingerprints: {primary_ids[i]},{primary_ids[j]}"
                )
    protocol_reference = None
    map_reference = None
    code_reference = None
    source_schema = None
    projected_schema = None
    reachable_hashes: set[str] = set()
    reachable_counts: set[int] = set()
    reachable_areas: set[float] = set()
    for capture in captures:
        protocol = dict(capture.get("protocol", {}))
        protocol.pop("spawns", None)
        protocol.pop("scenario_id", None)
        if protocol_reference is None:
            protocol_reference = protocol
            map_reference = capture.get("map_provenance")
            code_reference = capture.get("protected_code_sha256")
            source_schema = capture.get("source_observation_schema")
            projected_schema = capture.get("projected_snapshot_schema")
        if protocol != protocol_reference:
            failures.append(f"protocol mismatch for {capture.get('capture_id')}")
        if capture.get("map_provenance") != map_reference:
            failures.append(f"map provenance mismatch for {capture.get('capture_id')}")
        if capture.get("protected_code_sha256") != code_reference:
            failures.append(f"protected code mismatch for {capture.get('capture_id')}")
        if capture.get("source_observation_schema") != source_schema:
            failures.append(f"source schema mismatch for {capture.get('capture_id')}")
        if capture.get("projected_snapshot_schema") != projected_schema:
            failures.append(f"projected schema mismatch for {capture.get('capture_id')}")
        if int(capture.get("candidate_slot_count", 0)) < 1:
            failures.append(f"candidate-empty capture {capture.get('capture_id')}")
        valid_per_robot = capture.get("valid_candidate_count_per_robot", [])
        if len(valid_per_robot) != 4 or any(int(value) < 1 for value in valid_per_robot):
            failures.append(f"zero-valid-candidate robot in {capture.get('capture_id')}")
        if int(capture.get("candidate_valid_edge_count", 0)) < 4:
            failures.append(f"too few valid edges in {capture.get('capture_id')}")
        reachable = capture.get("reachable_cache", {})
        reachable_hashes.add(str(reachable.get("tensor_sha256")))
        reachable_counts.add(int(reachable.get("cell_count", -1)))
        reachable_areas.add(float(reachable.get("area_m2", -1.0)))
    if len(reachable_hashes) != 1:
        failures.append("reachable tensor hashes differ")
    if len(reachable_counts) != 1:
        failures.append("reachable cell counts differ")
    if len(reachable_areas) != 1:
        failures.append("reachable areas differ")
    repeat_results: list[tuple[str, bool]] = []
    for original_id, repeat_id in (
        ("S00_baseline", "S00_baseline_repeat"),
        ("S08", "S08_repeat"),
    ):
        if original_id in by_capture and repeat_id in by_capture:
            result = compare_reset_captures(by_capture[original_id], by_capture[repeat_id])
            repeat_results.append((repeat_id, bool(result["reproducible"])))
            if not result["reproducible"]:
                failures.append(f"repeat mismatch for {repeat_id}")
    reachable_hash = next(iter(reachable_hashes), "")
    reachable_count = next(iter(reachable_counts), -1)
    reachable_area = next(iter(reachable_areas), -1.0)
    summary = SuiteValidationSummary(
        validation_passed=not failures,
        primary_capture_count=len(primary),
        repeat_capture_count=len(captures) - len(primary),
        unique_primary_fingerprint_count=len(set(fingerprints)),
        repeated_capture_matches=tuple(repeat_results),
        reachable_tensor_sha256=reachable_hash,
        reachable_cell_count=reachable_count,
        reachable_area_m2=reachable_area,
        failures=tuple(failures),
    )
    details = {
        "validation_passed": not failures,
        "failures": failures,
        "scenario_hash_count": len(set(scenario_hashes)),
        "primary_initial_fingerprint_count": len(set(fingerprints)),
        "repeat_results": dict(repeat_results),
        "reachable_tensor_sha256_values": sorted(reachable_hashes),
        "reachable_cell_count_values": sorted(reachable_counts),
        "reachable_area_m2_values": sorted(reachable_areas),
        "source_observation_schema": source_schema,
        "projected_snapshot_schema": projected_schema,
    }
    return summary, _plain(details)


__all__ = [
    "BASELINE_SPAWNS",
    "CELL",
    "CLASSIFICATION",
    "FixedMapSpawnSuite",
    "MapMetadata",
    "ResetCaptureEvidence",
    "RobotGeometry",
    "SCHEMA_VERSION",
    "SUITE_ID",
    "SpawnScenario",
    "SpawnSuiteArtifactError",
    "SpawnSuiteConfigError",
    "SpawnSuiteError",
    "SpawnSuiteGenerationError",
    "SpawnSuiteMapError",
    "SpawnSuiteValidationError",
    "SuiteValidationSummary",
    "atomic_write_json",
    "canonicalize_spawns",
    "compare_reset_captures",
    "generate_fixed_map_spawn_suite",
    "load_fixed_vendor_map",
    "scenario_fingerprint",
    "suite_to_artifact",
    "validate_capture_collection",
    "validate_spawn_scenario",
]
