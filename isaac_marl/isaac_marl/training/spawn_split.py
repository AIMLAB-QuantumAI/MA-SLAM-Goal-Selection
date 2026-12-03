"""Deterministic TASK-016 training/model-selection spawn split logic.

This module is deliberately outcome blind.  It consumes fixed-map geometry, the
protected TASK-014 spawn-suite geometry contract, and reset fingerprints only.
It does not import or execute the vendor runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from ..evaluation import spawn_suite as task014


SCHEMA_VERSION = "fixed-map-train-val-spawn-split-v1"
SPLIT_ID = "POHANG-SPAWN-TRAIN-VAL-V1"
GENERATOR_SEED = 2026072016
RESET_SEED = 2026072010
TRAINING_COUNT = 240
VALIDATION_COUNT = 60
POOL_PER_STRATUM = 4000
SELECT_PER_STRATUM = 100
COMPACT_MEDIUM_BOUNDARY_M = 10.256505676987873
MEDIUM_DISPERSED_BOUNDARY_M = 12.005209612959716
STRATA = ("compact", "medium", "dispersed")
ROBOT_TYPES = task014.ROBOT_TYPES
HEADINGS = task014.HEADINGS
LOCOBOT_PERMUTATIONS = tuple(itertools.permutations(range(3)))
FINGERPRINT_FIELDS = (
    "pair_features",
    "candidate_features",
    "candidate_slot_mask",
    "candidate_valid_mask",
    "map_features",
    "scalars",
    "robot_type",
    "scan",
)


class TrainingSpawnSplitError(Exception):
    """Base error for all TASK-016 public failures."""


class TrainingSpawnSplitConfigError(TrainingSpawnSplitError):
    """Raised for an invalid fixed protocol or input configuration."""


class TrainingSpawnSplitGenerationError(TrainingSpawnSplitError):
    """Raised when the bounded deterministic generator cannot fill the split."""


class TrainingSpawnSplitValidationError(TrainingSpawnSplitError):
    """Raised when static or reset evidence violates the split contract."""


class TrainingSpawnSplitArtifactError(TrainingSpawnSplitError):
    """Raised for strict JSON or immutable-artifact failures."""


@dataclass(frozen=True)
class NearDuplicateConfig:
    held_out_minimum_m: float = 1.50
    registry_minimum_m: float = 1.00

    def __post_init__(self) -> None:
        if self.held_out_minimum_m != 1.50 or self.registry_minimum_m != 1.00:
            raise TrainingSpawnSplitConfigError(
                "near-duplicate thresholds must remain held_out=1.50 m and registry=1.00 m"
            )


@dataclass(frozen=True)
class SplitScenario:
    scenario_id: str
    split: str
    stratum: str
    spawns: tuple[tuple[float, float], ...]
    scenario_sha256: str
    minimum_distance_to_held_out_m: float
    minimum_distance_to_other_registry_scenario_m: float
    team_centroid: tuple[float, float]
    pairwise_distance_matrix: tuple[tuple[float, ...], ...]
    minimum_pairwise_distance: float
    mean_pairwise_distance: float
    maximum_pairwise_distance: float
    rms_spread: float
    stretch_to_locobot_centroid_distance: float
    clearance_per_robot: tuple[float, ...]
    component_id: int
    component_cell_count: int
    component_area_m2: float
    component_mask_sha256: str
    static_validation_passed: bool


@dataclass(frozen=True)
class TrainingValidationRegistry:
    schema_version: str
    split_id: str
    map: Mapping[str, object]
    cell: float
    robot_types: tuple[str, ...]
    heading_policy: str
    generation: Mapping[str, object]
    held_out_exclusion: Mapping[str, object]
    near_duplicate_contract: Mapping[str, object]
    training_scenarios: tuple[SplitScenario, ...]
    validation_scenarios: tuple[SplitScenario, ...]
    limitations: tuple[str, ...]
    split_sha256: str


@dataclass(frozen=True)
class ResetCaptureEvidence:
    scenario_id: str
    capture_id: str
    split: str
    scenario_sha256: str
    initial_decision_fingerprint: str
    field_fingerprints: Mapping[str, str]
    candidate_slot_count: int
    candidate_valid_edge_count: int
    valid_candidate_count_per_robot: tuple[int, ...]
    reachable_tensor_sha256: str
    reachable_area_m2: float


@dataclass(frozen=True)
class ValidationSummary:
    validation_passed: bool
    static_geometry_valid: bool
    held_out_leakage_exclusion_valid: bool
    train_validation_separation_valid: bool
    real_reset_valid: bool
    reset_reproducible: bool
    primary_capture_count: int
    unique_primary_fingerprint_count: int
    candidate_slot_distribution: Mapping[str, object]
    candidate_valid_edge_distribution: Mapping[str, object]
    failures: tuple[str, ...]


@dataclass(frozen=True)
class _Candidate:
    spawns: tuple[tuple[float, float], ...]
    scenario_sha256: str
    stratum: str
    clearance: tuple[float, ...]


def _as_spawn_array(spawns: Sequence[Sequence[float]], *, field: str) -> np.ndarray:
    try:
        canonical = task014.canonicalize_spawns(spawns)
    except task014.SpawnSuiteError as exc:
        raise TrainingSpawnSplitConfigError(f"{field}: {exc}") from exc
    values = np.asarray(canonical, dtype=np.float64)
    if values.shape != (4, 2) or not np.isfinite(values).all():
        raise TrainingSpawnSplitConfigError(f"{field} must be finite shape (4,2)")
    return values


def type_aware_spawn_distance(
    first: Sequence[Sequence[float]], second: Sequence[Sequence[float]]
) -> float:
    """Return the LoCoBot-permutation-invariant bottleneck distance in metres."""

    a = _as_spawn_array(first, field="first spawns")
    b = _as_spawn_array(second, field="second spawns")
    stretch = float(np.linalg.norm(a[3] - b[3]))
    best = math.inf
    for permutation in LOCOBOT_PERMUTATIONS:
        distances = [float(np.linalg.norm(a[index] - b[permutation[index]])) for index in range(3)]
        best = min(best, max(stretch, *distances))
    return float(best)


def validate_held_out_exclusion(
    spawns: Sequence[Sequence[float]],
    held_out_spawns: Sequence[Sequence[Sequence[float]]],
    *,
    minimum_distance_m: float = 1.50,
) -> float:
    """Validate one scenario against every final held-out spawn geometry."""

    if minimum_distance_m != 1.50:
        raise TrainingSpawnSplitConfigError("held-out threshold must equal 1.50 m")
    if not held_out_spawns:
        raise TrainingSpawnSplitConfigError("held-out geometry must not be empty")
    minimum = min(type_aware_spawn_distance(spawns, item) for item in held_out_spawns)
    if minimum < minimum_distance_m - 1e-12:
        raise TrainingSpawnSplitValidationError(
            f"held-out near duplicate: distance={minimum:.12f} m, required={minimum_distance_m:.2f} m"
        )
    return float(minimum)


def _stratum(mean_pairwise_distance: float) -> str:
    if mean_pairwise_distance < COMPACT_MEDIUM_BOUNDARY_M:
        return "compact"
    if mean_pairwise_distance < MEDIUM_DISPERSED_BOUNDARY_M:
        return "medium"
    return "dispersed"


def _candidate_distances(candidates: np.ndarray, chosen: np.ndarray) -> np.ndarray:
    stretch = np.linalg.norm(candidates[:, 3, :] - chosen[3], axis=1)
    best = np.full(candidates.shape[0], np.inf, dtype=np.float64)
    for permutation in LOCOBOT_PERMUTATIONS:
        per_robot = [
            np.linalg.norm(candidates[:, index, :] - chosen[permutation[index]], axis=1)
            for index in range(3)
        ]
        best = np.minimum(best, np.maximum.reduce([stretch, *per_robot]))
    return best


def _select_farthest_separated(
    candidates: Sequence[_Candidate],
    *,
    count: int,
    prior: Sequence[_Candidate],
    minimum_distance_m: float,
) -> tuple[list[_Candidate], int]:
    ordered = sorted(candidates, key=lambda item: item.scenario_sha256)
    if len(ordered) < count:
        raise TrainingSpawnSplitGenerationError(
            f"stratum has {len(ordered)} candidates but requires {count}"
        )
    spawns = np.asarray([item.spawns for item in ordered], dtype=np.float64)
    descriptors = np.asarray(
        [task014._descriptor(item.spawns, item.clearance) for item in ordered],
        dtype=np.float64,
    )
    low = descriptors.min(axis=0)
    span = descriptors.max(axis=0) - low
    span[span == 0.0] = 1.0
    normalized = (descriptors - low) / span
    eligible = np.ones(len(ordered), dtype=bool)
    rejected_near = 0
    for item in prior:
        before = int(eligible.sum())
        eligible &= _candidate_distances(spawns, np.asarray(item.spawns, dtype=np.float64)) >= minimum_distance_m - 1e-12
        rejected_near += before - int(eligible.sum())
    selected: list[_Candidate] = []
    min_descriptor_distance = np.full(len(ordered), np.inf, dtype=np.float64)
    while len(selected) < count:
        indices = np.flatnonzero(eligible)
        if indices.size == 0:
            raise TrainingSpawnSplitGenerationError(
                f"separated farthest-point selection stopped at {len(selected)}/{count}"
            )
        if not selected:
            index = int(indices[0])
        else:
            index = int(indices[int(np.argmax(min_descriptor_distance[indices]))])
        selected.append(ordered[index])
        eligible[index] = False
        descriptor_distance = np.linalg.norm(normalized - normalized[index], axis=1)
        min_descriptor_distance = np.minimum(min_descriptor_distance, descriptor_distance)
        before = int(eligible.sum())
        eligible &= _candidate_distances(spawns, spawns[index]) >= minimum_distance_m - 1e-12
        rejected_near += before - int(eligible.sum())
    return selected, rejected_near


def _validate_generation_inputs(
    metadata: task014.MapMetadata,
    held_out_scenarios: Sequence[Mapping[str, object]],
    seed: int,
) -> tuple[tuple[tuple[float, float], ...], ...]:
    if seed != GENERATOR_SEED:
        raise TrainingSpawnSplitConfigError(f"generator seed must equal {GENERATOR_SEED}")
    if not isinstance(metadata, task014.MapMetadata):
        raise TrainingSpawnSplitConfigError("metadata must come from protected TASK-014 parser")
    if metadata.pgm_path.name != "map_pohang_open.pgm" or metadata.yaml_path.name != "map_pohang_open.yaml":
        raise TrainingSpawnSplitConfigError("only the fixed Pohang map is allowed")
    if metadata.cell != 0.10 or ROBOT_TYPES != ("LoCoBot", "LoCoBot", "LoCoBot", "Stretch"):
        raise TrainingSpawnSplitConfigError("fixed cell or robot sequence changed")
    if HEADINGS != (0.0, 0.0, 0.0, 0.0):
        raise TrainingSpawnSplitConfigError("all-zero heading contract changed")
    if len(held_out_scenarios) != 16:
        raise TrainingSpawnSplitConfigError("exactly 16 held-out scenarios are required")
    geometries = []
    for item in held_out_scenarios:
        geometries.append(tuple(tuple(float(v) for v in point) for point in task014.canonicalize_spawns(item["spawns"])))
    return tuple(geometries)


def generate_training_validation_spawn_split(
    metadata: task014.MapMetadata,
    held_out_scenarios: Sequence[Mapping[str, object]],
    *,
    held_out_suite_file_sha256: str,
    held_out_suite_sha256: str,
    held_out_fingerprints: Sequence[str],
    seed: int = GENERATOR_SEED,
    maximum_attempts: int = 250000,
) -> TrainingValidationRegistry:
    """Generate the one deterministic outcome-blind 240/60 fixed-map registry."""

    held_out_spawns = _validate_generation_inputs(metadata, held_out_scenarios, seed)
    if len(set(held_out_fingerprints)) != 16 or any(len(value) != 64 for value in held_out_fingerprints):
        raise TrainingSpawnSplitConfigError("exactly 16 unique held-out reset fingerprints are required")
    if maximum_attempts < 12000:
        raise TrainingSpawnSplitConfigError("maximum_attempts is too small")
    config = NearDuplicateConfig()
    stride_cells = int(round(task014.CANDIDATE_STRIDE_METRES / metadata.cell))
    if stride_cells != 5:
        raise TrainingSpawnSplitConfigError("TASK-014 candidate stride must resolve to five cells")
    largest = metadata.component_labels == metadata.largest_component_id
    locobot_cells = [
        (row, col)
        for row in range(0, metadata.raw_free_mask.shape[0], stride_cells)
        for col in range(0, metadata.raw_free_mask.shape[1], stride_cells)
        if largest[row, col] and metadata.locobot_safe_center_mask[row, col]
    ]
    stretch_cells = [item for item in locobot_cells if metadata.stretch_safe_center_mask[item]]
    if len(locobot_cells) < 4 or not stretch_cells:
        raise TrainingSpawnSplitGenerationError("fixed map has insufficient TASK-014 safe cells")
    cell_clearance = {
        cell: task014._clearance_m(metadata, cell[0], cell[1])
        for cell in set(locobot_cells) | set(stretch_cells)
    }
    held_hashes = {str(item["scenario_sha256"]) for item in held_out_scenarios}
    rng = np.random.default_rng(seed)
    pools: dict[str, list[_Candidate]] = {name: [] for name in STRATA}
    observed: set[str] = set()
    rejected = {
        "duplicate_coordinate": 0,
        "pairwise_distance": 0,
        "duplicate_hash": 0,
        "exact_held_out_hash": 0,
        "evaluation_near_duplicate": 0,
    }
    attempts = 0
    while attempts < maximum_attempts and any(len(pools[name]) < POOL_PER_STRATUM for name in STRATA):
        attempts += 1
        locobot_indices = rng.choice(len(locobot_cells), size=3, replace=False)
        cells = [locobot_cells[int(index)] for index in locobot_indices]
        cells.append(stretch_cells[int(rng.integers(0, len(stretch_cells)))])
        if len(set(cells)) != 4:
            rejected["duplicate_coordinate"] += 1
            continue
        canonical = task014.canonicalize_spawns(
            tuple(task014._cell_to_world(metadata, row, col) for row, col in cells)
        )
        points = np.asarray(canonical, dtype=np.float64)
        upper = np.linalg.norm(points[:, None, :] - points[None, :, :], axis=2)[np.triu_indices(4, 1)]
        if bool((upper < task014.MINIMUM_PAIRWISE_DISTANCE - 1e-12).any()):
            rejected["pairwise_distance"] += 1
            continue
        scenario_hash = task014.scenario_fingerprint(
            canonical,
            map_pgm_sha256=metadata.pgm_sha256,
            map_yaml_sha256=metadata.yaml_sha256,
            cell=metadata.cell,
        )
        if scenario_hash in held_hashes:
            rejected["exact_held_out_hash"] += 1
            continue
        if scenario_hash in observed:
            rejected["duplicate_hash"] += 1
            continue
        minimum_held = min(type_aware_spawn_distance(canonical, held) for held in held_out_spawns)
        if minimum_held < config.held_out_minimum_m - 1e-12:
            rejected["evaluation_near_duplicate"] += 1
            continue
        stratum = _stratum(float(upper.mean()))
        if len(pools[stratum]) >= POOL_PER_STRATUM:
            continue
        canonical_cells = [task014._world_to_cell(metadata, point) for point in canonical]
        clearance = tuple(float(cell_clearance[cell]) for cell in canonical_cells)
        pools[stratum].append(_Candidate(canonical, scenario_hash, stratum, clearance))
        observed.add(scenario_hash)
    if any(len(pools[name]) < POOL_PER_STRATUM for name in STRATA):
        raise TrainingSpawnSplitGenerationError(
            f"bounded pool incomplete after {attempts} attempts: "
            + ", ".join(f"{name}={len(pools[name])}" for name in STRATA)
        )
    selected_by_stratum: dict[str, list[_Candidate]] = {}
    prior: list[_Candidate] = []
    registry_near_rejections = 0
    for name in STRATA:
        selected, count = _select_farthest_separated(
            pools[name], count=SELECT_PER_STRATUM, prior=prior,
            minimum_distance_m=config.registry_minimum_m,
        )
        selected_by_stratum[name] = selected
        prior.extend(selected)
        registry_near_rejections += count
    selected_all = [item for name in STRATA for item in selected_by_stratum[name]]
    if len(selected_all) != 300:
        raise TrainingSpawnSplitGenerationError("selection did not produce 300 scenarios")
    internal_minimum: dict[str, float] = {}
    held_minimum: dict[str, float] = {}
    for index, item in enumerate(selected_all):
        held_minimum[item.scenario_sha256] = min(
            type_aware_spawn_distance(item.spawns, held) for held in held_out_spawns
        )
        internal_minimum[item.scenario_sha256] = min(
            type_aware_spawn_distance(item.spawns, other.spawns)
            for other_index, other in enumerate(selected_all) if other_index != index
        )
    training: list[SplitScenario] = []
    validation: list[SplitScenario] = []
    train_index = validation_index = 0
    for name in STRATA:
        for position, candidate in enumerate(selected_by_stratum[name]):
            split = "model_selection_validation" if position % 5 == 0 else "training"
            if split == "training":
                scenario_id = f"TR{train_index:03d}"
                train_index += 1
            else:
                scenario_id = f"VA{validation_index:03d}"
                validation_index += 1
            protected = task014.validate_spawn_scenario(
                metadata, candidate.spawns, scenario_id=scenario_id, stratum=name
            )
            converted = SplitScenario(
                scenario_id=scenario_id,
                split=split,
                stratum=name,
                spawns=protected.spawns,
                scenario_sha256=protected.scenario_sha256,
                minimum_distance_to_held_out_m=held_minimum[candidate.scenario_sha256],
                minimum_distance_to_other_registry_scenario_m=internal_minimum[candidate.scenario_sha256],
                team_centroid=protected.team_centroid,
                pairwise_distance_matrix=protected.pairwise_distance_matrix,
                minimum_pairwise_distance=protected.minimum_pairwise_distance,
                mean_pairwise_distance=protected.mean_pairwise_distance,
                maximum_pairwise_distance=protected.maximum_pairwise_distance,
                rms_spread=protected.rms_spread,
                stretch_to_locobot_centroid_distance=protected.stretch_to_locobot_centroid_distance,
                clearance_per_robot=protected.clearance_per_robot,
                component_id=protected.component_id,
                component_cell_count=protected.component_cell_count,
                component_area_m2=protected.component_area_m2,
                component_mask_sha256=protected.component_mask_sha256,
                static_validation_passed=protected.static_validation_passed,
            )
            (training if split == "training" else validation).append(converted)
    generation = {
        "generator_seed": seed,
        "candidate_stride_m": task014.CANDIDATE_STRIDE_METRES,
        "candidate_stride_cells": stride_cells,
        "generation_attempt_limit": maximum_attempts,
        "total_attempts": attempts,
        "accepted_candidates": sum(len(values) for values in pools.values()),
        "candidate_pool_minimum": 12000,
        "candidate_pool_per_stratum": POOL_PER_STRATUM,
        "stratum_pool_counts": {name: len(pools[name]) for name in STRATA},
        "rejection_count_by_reason": rejected,
        "evaluation_near_duplicate_rejection_count": rejected["evaluation_near_duplicate"],
        "registry_near_duplicate_rejection_count": registry_near_rejections,
        "selection": "stable scenario hash then normalized TASK-014 descriptor farthest-point with 1.0 m bottleneck separation",
        "validation_positions_within_each_stratum": list(range(0, 100, 5)),
        "compact_medium_boundary_m": COMPACT_MEDIUM_BOUNDARY_M,
        "medium_dispersed_boundary_m": MEDIUM_DISPERSED_BOUNDARY_M,
        "outcome_inputs_used": [],
    }
    held_out_exclusion = {
        "classification": "held_out_evaluation",
        "suite_id": "POHANG-SPAWN-EVAL-V1",
        "suite_file_sha256": held_out_suite_file_sha256,
        "suite_sha256": held_out_suite_sha256,
        "scenario_hashes": sorted(held_hashes),
        "reset_fingerprints": sorted(str(value) for value in held_out_fingerprints),
        "minimum_distance_m": config.held_out_minimum_m,
    }
    registry = TrainingValidationRegistry(
        schema_version=SCHEMA_VERSION,
        split_id=SPLIT_ID,
        map={
            "pgm": "environment/rrt_marl/map_pohang_open.pgm",
            "yaml": "environment/rrt_marl/map_pohang_open.yaml",
            "pgm_sha256": metadata.pgm_sha256,
            "yaml_sha256": metadata.yaml_sha256,
            "component_mask_sha256": metadata.largest_component_mask_sha256,
        },
        cell=metadata.cell,
        robot_types=ROBOT_TYPES,
        heading_policy="all_zero",
        generation=generation,
        held_out_exclusion=held_out_exclusion,
        near_duplicate_contract={
            "distance": "minimum over 3! LoCoBot correspondences of maximum paired Euclidean distance, with Stretch paired only to Stretch",
            "held_out_minimum_m": config.held_out_minimum_m,
            "registry_minimum_m": config.registry_minimum_m,
            "locobot_permutation_invariant": True,
            "stretch_identity_preserved": True,
        },
        training_scenarios=tuple(training),
        validation_scenarios=tuple(validation),
        limitations=(
            "The only variation is initial spawn geometry on one immutable fixed map.",
            "Training spawns may produce gradient updates; model-selection validation spawns may select checkpoints or early stopping.",
            "The POHANG-SPAWN-EVAL-V1 scenarios and fingerprints remain held out from all training and model-selection decisions.",
            "Reset candidate counts describe runtime validity and are not policy-performance measurements.",
            "TASK-016 does not verify learned-policy behavior or generalization beyond this map.",
        ),
        split_sha256="",
    )
    payload = registry_to_artifact(registry, include_split_hash=False)
    split_hash = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    final = TrainingValidationRegistry(**{**registry.__dict__, "split_sha256": split_hash})
    validate_training_validation_split(final, held_out_scenarios)
    return final


def _plain(value: object) -> object:
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise TrainingSpawnSplitArtifactError("artifact contains NaN or infinity")
        return value
    if isinstance(value, np.generic):
        return _plain(value.item())
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if hasattr(value, "__dataclass_fields__"):
        return {name: _plain(getattr(value, name)) for name in value.__dataclass_fields__}
    raise TrainingSpawnSplitArtifactError(f"unsupported artifact value {type(value).__name__}")


def registry_to_artifact(
    registry: TrainingValidationRegistry, *, include_split_hash: bool = True
) -> dict[str, object]:
    payload = {
        "schema_version": registry.schema_version,
        "split_id": registry.split_id,
        "map": registry.map,
        "cell": registry.cell,
        "robot_types": registry.robot_types,
        "heading_policy": registry.heading_policy,
        "generation": registry.generation,
        "held_out_exclusion": registry.held_out_exclusion,
        "near_duplicate_contract": registry.near_duplicate_contract,
        "training_count": len(registry.training_scenarios),
        "validation_count": len(registry.validation_scenarios),
        "stratum_counts": {
            "training": {name: sum(item.stratum == name for item in registry.training_scenarios) for name in STRATA},
            "model_selection_validation": {name: sum(item.stratum == name for item in registry.validation_scenarios) for name in STRATA},
        },
        "training_scenarios": registry.training_scenarios,
        "validation_scenarios": registry.validation_scenarios,
        "limitations": registry.limitations,
    }
    if include_split_hash:
        payload["split_sha256"] = registry.split_sha256
    return _plain(payload)


def registry_from_artifact(payload: Mapping[str, object]) -> TrainingValidationRegistry:
    def scenario(item: Mapping[str, object]) -> SplitScenario:
        return SplitScenario(
            scenario_id=str(item["scenario_id"]), split=str(item["split"]), stratum=str(item["stratum"]),
            spawns=tuple(tuple(float(v) for v in point) for point in item["spawns"]),
            scenario_sha256=str(item["scenario_sha256"]),
            minimum_distance_to_held_out_m=float(item["minimum_distance_to_held_out_m"]),
            minimum_distance_to_other_registry_scenario_m=float(item["minimum_distance_to_other_registry_scenario_m"]),
            team_centroid=tuple(float(v) for v in item["team_centroid"]),
            pairwise_distance_matrix=tuple(tuple(float(v) for v in row) for row in item["pairwise_distance_matrix"]),
            minimum_pairwise_distance=float(item["minimum_pairwise_distance"]),
            mean_pairwise_distance=float(item["mean_pairwise_distance"]),
            maximum_pairwise_distance=float(item["maximum_pairwise_distance"]),
            rms_spread=float(item["rms_spread"]),
            stretch_to_locobot_centroid_distance=float(item["stretch_to_locobot_centroid_distance"]),
            clearance_per_robot=tuple(float(v) for v in item["clearance_per_robot"]),
            component_id=int(item["component_id"]), component_cell_count=int(item["component_cell_count"]),
            component_area_m2=float(item["component_area_m2"]),
            component_mask_sha256=str(item["component_mask_sha256"]),
            static_validation_passed=bool(item["static_validation_passed"]),
        )
    return TrainingValidationRegistry(
        schema_version=str(payload["schema_version"]), split_id=str(payload["split_id"]),
        map=dict(payload["map"]), cell=float(payload["cell"]), robot_types=tuple(payload["robot_types"]),
        heading_policy=str(payload["heading_policy"]), generation=dict(payload["generation"]),
        held_out_exclusion=dict(payload["held_out_exclusion"]), near_duplicate_contract=dict(payload["near_duplicate_contract"]),
        training_scenarios=tuple(scenario(item) for item in payload["training_scenarios"]),
        validation_scenarios=tuple(scenario(item) for item in payload["validation_scenarios"]),
        limitations=tuple(str(item) for item in payload["limitations"]), split_sha256=str(payload["split_sha256"]),
    )


def validate_training_validation_split(
    registry: TrainingValidationRegistry,
    held_out_scenarios: Sequence[Mapping[str, object]],
) -> None:
    """Strictly validate all static split, leakage, and canonical-hash contracts."""

    failures: list[str] = []
    if registry.schema_version != SCHEMA_VERSION or registry.split_id != SPLIT_ID:
        failures.append("schema_version or split_id mismatch")
    if registry.cell != 0.10 or registry.robot_types != ROBOT_TYPES or registry.heading_policy != "all_zero":
        failures.append("fixed map robot/cell/heading protocol mismatch")
    training = registry.training_scenarios
    validation = registry.validation_scenarios
    if len(training) != TRAINING_COUNT or len(validation) != VALIDATION_COUNT:
        failures.append("split counts are not 240/60")
    expected_training_ids = tuple(f"TR{index:03d}" for index in range(TRAINING_COUNT))
    expected_validation_ids = tuple(f"VA{index:03d}" for index in range(VALIDATION_COUNT))
    if tuple(item.scenario_id for item in training) != expected_training_ids:
        failures.append("training IDs/order are not stable")
    if tuple(item.scenario_id for item in validation) != expected_validation_ids:
        failures.append("validation IDs/order are not stable")
    for split, items, target in (("training", training, 80), ("model_selection_validation", validation, 20)):
        if any(item.split != split for item in items):
            failures.append(f"{split} classification mismatch")
        for name in STRATA:
            if sum(item.stratum == name for item in items) != target:
                failures.append(f"{split}/{name} count mismatch")
    all_items = tuple(training) + tuple(validation)
    hashes = [item.scenario_sha256 for item in all_items]
    held_hashes = {str(item["scenario_sha256"]) for item in held_out_scenarios}
    if len(set(hashes)) != 300:
        failures.append("registry scenario hashes are not unique")
    if set(hashes) & held_hashes:
        failures.append("registry hash overlaps held-out suite")
    held_spawns = [item["spawns"] for item in held_out_scenarios]
    for item in all_items:
        if tuple(tuple(v for v in p) for p in task014.canonicalize_spawns(item.spawns)) != item.spawns:
            failures.append(f"{item.scenario_id}: LoCoBot coordinates are not canonical")
        computed_hash = task014.scenario_fingerprint(
            item.spawns,
            map_pgm_sha256=str(registry.map["pgm_sha256"]),
            map_yaml_sha256=str(registry.map["yaml_sha256"]),
            cell=registry.cell,
        )
        if computed_hash != item.scenario_sha256:
            failures.append(f"{item.scenario_id}: scenario hash mismatch")
        minimum_held = min(type_aware_spawn_distance(item.spawns, other) for other in held_spawns)
        if minimum_held < 1.50 - 1e-12 or not math.isclose(minimum_held, item.minimum_distance_to_held_out_m, abs_tol=1e-12):
            failures.append(f"{item.scenario_id}: held-out distance invalid")
        if not item.static_validation_passed:
            failures.append(f"{item.scenario_id}: static validation flag false")
    for left in range(len(all_items)):
        minimum = math.inf
        for right in range(len(all_items)):
            if left == right:
                continue
            distance = type_aware_spawn_distance(all_items[left].spawns, all_items[right].spawns)
            minimum = min(minimum, distance)
            if distance < 1.00 - 1e-12:
                failures.append(f"registry near duplicate: {all_items[left].scenario_id}/{all_items[right].scenario_id}")
        if not math.isclose(minimum, all_items[left].minimum_distance_to_other_registry_scenario_m, abs_tol=1e-12):
            failures.append(f"{all_items[left].scenario_id}: registry minimum distance mismatch")
    payload = registry_to_artifact(registry, include_split_hash=False)
    expected_hash = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()
    if registry.split_sha256 != expected_hash:
        failures.append("split SHA-256 mismatch")
    if failures:
        raise TrainingSpawnSplitValidationError("; ".join(failures[:20]))


def _capture_evidence(payload: Mapping[str, object]) -> ResetCaptureEvidence:
    try:
        return ResetCaptureEvidence(
            scenario_id=str(payload["scenario_id"]), capture_id=str(payload["capture_id"]),
            split=str(payload["split"]), scenario_sha256=str(payload["scenario_sha256"]),
            initial_decision_fingerprint=str(payload["initial_decision_fingerprint"]),
            field_fingerprints={str(k): str(v) for k, v in payload["field_fingerprints"].items()},
            candidate_slot_count=int(payload["candidate_slot_count"]),
            candidate_valid_edge_count=int(payload["candidate_valid_edge_count"]),
            valid_candidate_count_per_robot=tuple(int(v) for v in payload["valid_candidate_count_per_robot"]),
            reachable_tensor_sha256=str(payload["reachable_cache"]["tensor_sha256"]),
            reachable_area_m2=float(payload["reachable_cache"]["area_m2"]),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise TrainingSpawnSplitValidationError(f"invalid reset capture schema: {exc}") from exc


def compare_training_reset_captures(
    first: Mapping[str, object], second: Mapping[str, object]
) -> dict[str, object]:
    """Compare primary/repeat reset evidence without loading tensors."""

    a = _capture_evidence(first)
    b = _capture_evidence(second)
    checks = {
        "scenario_sha256": a.scenario_sha256 == b.scenario_sha256,
        "complete_fingerprint": a.initial_decision_fingerprint == b.initial_decision_fingerprint,
        "all_field_fingerprints": dict(a.field_fingerprints) == dict(b.field_fingerprints),
        "candidate_slot_count": a.candidate_slot_count == b.candidate_slot_count,
        "candidate_valid_edge_count": a.candidate_valid_edge_count == b.candidate_valid_edge_count,
        "valid_candidate_count_per_robot": a.valid_candidate_count_per_robot == b.valid_candidate_count_per_robot,
        "reachable_tensor_sha256": a.reachable_tensor_sha256 == b.reachable_tensor_sha256,
        "reachable_area_m2": a.reachable_area_m2 == b.reachable_area_m2,
    }
    return {"reproducible": all(checks.values()), "checks": checks}


def validate_reset_capture_collection(
    registry: TrainingValidationRegistry,
    captures: Sequence[Mapping[str, object]],
    held_out_fingerprints: Sequence[str],
) -> ValidationSummary:
    failures: list[str] = []
    by_capture = {str(item.get("capture_id")): item for item in captures}
    if len(by_capture) != 302 or len(captures) != 302:
        failures.append("capture collection must contain exactly 302 unique capture IDs")
    all_scenarios = tuple(registry.training_scenarios) + tuple(registry.validation_scenarios)
    primary: list[ResetCaptureEvidence] = []
    common_protocol = common_map = common_code = common_schema = common_reachable = None
    for scenario in all_scenarios:
        payload = by_capture.get(scenario.scenario_id)
        if payload is None:
            failures.append(f"missing primary capture {scenario.scenario_id}")
            continue
        evidence = _capture_evidence(payload)
        primary.append(evidence)
        if evidence.scenario_sha256 != scenario.scenario_sha256 or evidence.split != scenario.split:
            failures.append(f"{scenario.scenario_id}: scenario identity mismatch")
        if evidence.candidate_slot_count < 1 or evidence.candidate_valid_edge_count < 4:
            failures.append(f"{scenario.scenario_id}: candidate availability failed")
        if len(evidence.valid_candidate_count_per_robot) != 4 or min(evidence.valid_candidate_count_per_robot, default=0) < 1:
            failures.append(f"{scenario.scenario_id}: a robot has zero valid candidates")
        protocol = dict(payload.get("protocol", {})); protocol.pop("scenario_id", None); protocol.pop("spawns", None); protocol.pop("split", None)
        values = (
            ("protocol", protocol), ("map", payload.get("map_provenance")),
            ("code", payload.get("protected_code_sha256")),
            ("schema", (payload.get("source_observation_schema"), payload.get("projected_snapshot_schema"))),
            ("reachable", (evidence.reachable_tensor_sha256, evidence.reachable_area_m2)),
        )
        for name, value in values:
            current_name = f"common_{name}"
            previous = {"common_protocol":common_protocol,"common_map":common_map,"common_code":common_code,"common_schema":common_schema,"common_reachable":common_reachable}[current_name]
            if previous is not None and value != previous:
                failures.append(f"{scenario.scenario_id}: common {name} mismatch")
            if name == "protocol" and common_protocol is None: common_protocol = value
            elif name == "map" and common_map is None: common_map = value
            elif name == "code" and common_code is None: common_code = value
            elif name == "schema" and common_schema is None: common_schema = value
            elif name == "reachable" and common_reachable is None: common_reachable = value
        cleanup = payload.get("cleanup", {})
        if not cleanup.get("sandbox_removed") or cleanup.get("vendor_modules_after_close"):
            failures.append(f"{scenario.scenario_id}: cleanup failed")
        if payload.get("protocol", {}).get("external_steps") != 0:
            failures.append(f"{scenario.scenario_id}: external step count is not zero")
    fingerprints = [item.initial_decision_fingerprint for item in primary]
    if len(set(fingerprints)) != 300:
        failures.append("primary complete fingerprints are not unique")
    if set(fingerprints) & set(held_out_fingerprints):
        failures.append("primary fingerprint overlaps held-out evaluation")
    train_fp = {item.initial_decision_fingerprint for item in primary if item.split == "training"}
    validation_fp = {item.initial_decision_fingerprint for item in primary if item.split == "model_selection_validation"}
    if train_fp & validation_fp:
        failures.append("training and validation fingerprints overlap")
    repeat_results = []
    for scenario_id in ("TR000", "VA000"):
        if scenario_id not in by_capture or f"{scenario_id}_repeat" not in by_capture:
            failures.append(f"missing repeat for {scenario_id}")
        else:
            result = compare_training_reset_captures(by_capture[scenario_id], by_capture[f"{scenario_id}_repeat"])
            repeat_results.append(result["reproducible"])
            if not result["reproducible"]:
                failures.append(f"{scenario_id} repeat is not reproducible")
    slots = [item.candidate_slot_count for item in primary]
    edges = [item.candidate_valid_edge_count for item in primary]
    def distribution(values: Sequence[int]) -> dict[str, object]:
        return {
            "count": len(values), "minimum": min(values) if values else None,
            "maximum": max(values) if values else None,
            "mean": float(np.mean(values)) if values else None,
            "histogram": {str(value): values.count(value) for value in sorted(set(values))},
        }
    return ValidationSummary(
        validation_passed=not failures,
        static_geometry_valid=True,
        held_out_leakage_exclusion_valid=not bool(set(fingerprints) & set(held_out_fingerprints)),
        train_validation_separation_valid=not bool(train_fp & validation_fp),
        real_reset_valid=len(primary) == 300 and not any("candidate" in item or "common" in item or "cleanup" in item or "step" in item for item in failures),
        reset_reproducible=len(repeat_results) == 2 and all(repeat_results),
        primary_capture_count=len(primary),
        unique_primary_fingerprint_count=len(set(fingerprints)),
        candidate_slot_distribution=distribution(slots),
        candidate_valid_edge_distribution=distribution(edges),
        failures=tuple(failures),
    )


def strict_load_json(path: Path) -> dict[str, object]:
    try:
        payload = json.loads(
            path.read_text(encoding="utf-8"),
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise TrainingSpawnSplitArtifactError(f"strict JSON load failed for {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise TrainingSpawnSplitArtifactError("top-level JSON value must be an object")
    return payload


def atomic_write_json(path: Path, payload: Mapping[str, object]) -> None:
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise TrainingSpawnSplitArtifactError(f"immutable artifact path must be absent: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        text = json.dumps(_plain(payload), sort_keys=True, indent=2, allow_nan=False) + "\n"
        temporary.write_text(text, encoding="utf-8", newline="\n")
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError) as exc:
        if temporary.exists():
            temporary.unlink()
        raise TrainingSpawnSplitArtifactError(f"atomic JSON write failed for {path}: {exc}") from exc
