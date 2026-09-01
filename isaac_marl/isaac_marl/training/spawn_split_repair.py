"""Pure deterministic TASK-016B spawn-split repair contracts.

This module reconstructs the protected TASK-016 geometry pool, validates persisted
reset evidence, and assembles a superseding registry.  It deliberately does not
import or execute the vendor runtime and consumes no policy-performance outcome.
"""

from __future__ import annotations

from dataclasses import dataclass
import copy
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from ..evaluation import spawn_suite as task014
from . import spawn_split as task016


SCHEMA_VERSION = "fixed-map-train-val-spawn-split-v2"
SPLIT_ID = "POHANG-SPAWN-TRAIN-VAL-V2"
SUPERSEDES_SPLIT_ID = "POHANG-SPAWN-TRAIN-VAL-V1"
PLAN_SCHEMA_VERSION = "task016b-spawn-split-repair-plan-v1"
CAPTURE_SCHEMA_VERSION = "task016b-spawn-repair-reset-capture-v1"
REUSE_SCHEMA_VERSION = "task016b-capture-reuse-manifest-v1"
TASK_ID = "TASK-016B"
FAILED_SCENARIO_IDS = ("TR102", "TR108", "TR150", "TR196", "TR224", "VA048", "VA056")
TARGET_CONTRACT = {
    "TR102": ("training", "medium"),
    "TR108": ("training", "medium"),
    "TR150": ("training", "medium"),
    "TR196": ("training", "dispersed"),
    "TR224": ("training", "dispersed"),
    "VA048": ("model_selection_validation", "dispersed"),
    "VA056": ("model_selection_validation", "dispersed"),
}
REPEAT_IDS = ("TR102", "VA048")
CORE_PROTECTED_KEYS = (
    "assignment_strategy.py",
    "boundary.py",
    "observation_snapshot.py",
    "runtime_reset.py",
    "spawn_split.py",
    "spawn_suite.py",
)
FINGERPRINT_FIELDS = task016.FINGERPRINT_FIELDS


class SpawnSplitRepairError(Exception):
    """Base error for public TASK-016B failures."""


class SpawnSplitRepairConfigError(SpawnSplitRepairError):
    """Raised when a frozen repair setting or input is invalid."""


class SpawnSplitRepairGenerationError(SpawnSplitRepairError):
    """Raised when the original pool or deterministic reserve cannot be reproduced."""


class SpawnSplitRepairCaptureError(SpawnSplitRepairError):
    """Raised for a runtime capture failure rather than an eligibility rejection."""


class SpawnSplitRepairValidationError(SpawnSplitRepairError):
    """Raised when persisted evidence or the repaired registry violates its contract."""


class SpawnSplitRepairArtifactError(SpawnSplitRepairError):
    """Raised for strict JSON or immutable artifact failures."""


@dataclass(frozen=True)
class RepairConfiguration:
    generator_seed: int = 2026072016
    reset_seed: int = 2026072010
    pool_per_stratum: int = 4000
    held_out_minimum_m: float = 1.50
    registry_minimum_m: float = 1.00
    maximum_fresh_attempts: int = 128

    def __post_init__(self) -> None:
        expected = (2026072016, 2026072010, 4000, 1.50, 1.00, 128)
        actual = (
            self.generator_seed, self.reset_seed, self.pool_per_stratum,
            self.held_out_minimum_m, self.registry_minimum_m,
            self.maximum_fresh_attempts,
        )
        if actual != expected:
            raise SpawnSplitRepairConfigError(
                "repair configuration is frozen at seeds 2026072016/2026072010, "
                "4000 candidates per stratum, distances 1.50/1.00 m, and 128 attempts"
            )


@dataclass(frozen=True)
class ReserveCandidate:
    reserve_rank: int
    stratum: str
    spawns: tuple[tuple[float, float], ...]
    scenario_sha256: str
    clearance_per_robot: tuple[float, ...]
    continued_farthest_distance: float


@dataclass(frozen=True)
class ReserveAttempt:
    target_scenario_id: str
    reserve_rank: int
    candidate_sha256: str
    spawns: tuple[tuple[float, float], ...]
    split: str
    stratum: str
    static_passed: bool
    capture_performed: bool
    capture_path: str | None
    candidate_contract_passed: bool | None
    accepted: bool
    rejection_reasons: tuple[str, ...]


@dataclass(frozen=True)
class AcceptedReplacement:
    scenario_id: str
    split: str
    stratum: str
    reserve_rank: int
    original_spawns: tuple[tuple[float, float], ...]
    original_scenario_sha256: str
    replacement_spawns: tuple[tuple[float, float], ...]
    replacement_scenario_sha256: str
    primary_capture_path: str
    primary_capture_sha256: str
    initial_decision_fingerprint: str


@dataclass(frozen=True)
class ReusedCapture:
    scenario_id: str
    original_path: str
    file_sha256: str
    bytes: int
    initial_decision_fingerprint: str
    field_fingerprints: Mapping[str, str]
    gates: Mapping[str, bool]


@dataclass(frozen=True)
class RepairedRegistry:
    schema_version: str
    split_id: str
    supersedes_split_id: str
    training_scenarios: tuple[Mapping[str, object], ...]
    validation_scenarios: tuple[Mapping[str, object], ...]
    accepted_replacements: tuple[AcceptedReplacement, ...]
    recomputed_distances: Mapping[str, Mapping[str, float]]
    split_sha256: str


@dataclass(frozen=True)
class ValidationSummary:
    validation_passed: bool
    training_count: int
    validation_count: int
    replaced_count: int
    unchanged_count: int
    unique_scenario_hash_count: int
    unique_primary_fingerprint_count: int
    reused_capture_count: int
    fresh_capture_count: int
    repeat_capture_count: int
    failures: tuple[str, ...]


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _canonical_sha256(value: object) -> str:
    return _sha256_bytes(
        json.dumps(_plain(value), sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    )


def _original_pools(
    metadata: task014.MapMetadata,
    held_out_scenarios: Sequence[Mapping[str, object]],
    config: RepairConfiguration,
) -> tuple[dict[str, list[object]], Mapping[str, object]]:
    held_out_spawns = task016._validate_generation_inputs(
        metadata, held_out_scenarios, config.generator_seed
    )
    stride_cells = int(round(task014.CANDIDATE_STRIDE_METRES / metadata.cell))
    if stride_cells != 5:
        raise SpawnSplitRepairConfigError("TASK-014 stride must resolve to five cells")
    largest = metadata.component_labels == metadata.largest_component_id
    locobot_cells = [
        (row, col)
        for row in range(0, metadata.raw_free_mask.shape[0], stride_cells)
        for col in range(0, metadata.raw_free_mask.shape[1], stride_cells)
        if largest[row, col] and metadata.locobot_safe_center_mask[row, col]
    ]
    stretch_cells = [cell for cell in locobot_cells if metadata.stretch_safe_center_mask[cell]]
    cell_clearance = {
        cell: task014._clearance_m(metadata, cell[0], cell[1])
        for cell in set(locobot_cells) | set(stretch_cells)
    }
    held_hashes = {str(item["scenario_sha256"]) for item in held_out_scenarios}
    rng = np.random.default_rng(config.generator_seed)
    pools: dict[str, list[object]] = {name: [] for name in task016.STRATA}
    observed: set[str] = set()
    rejected = {
        "duplicate_coordinate": 0,
        "pairwise_distance": 0,
        "duplicate_hash": 0,
        "exact_held_out_hash": 0,
        "evaluation_near_duplicate": 0,
    }
    attempts = 0
    while attempts < 250000 and any(
        len(pools[name]) < config.pool_per_stratum for name in task016.STRATA
    ):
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
        upper = np.linalg.norm(points[:, None, :] - points[None, :, :], axis=2)[
            np.triu_indices(4, 1)
        ]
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
        minimum_held = min(
            task016.type_aware_spawn_distance(canonical, held) for held in held_out_spawns
        )
        if minimum_held < config.held_out_minimum_m - 1e-12:
            rejected["evaluation_near_duplicate"] += 1
            continue
        stratum = task016._stratum(float(upper.mean()))
        if len(pools[stratum]) >= config.pool_per_stratum:
            continue
        canonical_cells = [task014._world_to_cell(metadata, point) for point in canonical]
        clearance = tuple(float(cell_clearance[cell]) for cell in canonical_cells)
        pools[stratum].append(task016._Candidate(canonical, scenario_hash, stratum, clearance))
        observed.add(scenario_hash)
    if any(len(pools[name]) != config.pool_per_stratum for name in task016.STRATA):
        raise SpawnSplitRepairGenerationError(
            f"original pool reconstruction incomplete after {attempts} attempts"
        )
    return pools, {
        "total_attempts": attempts,
        "pool_counts": {name: len(pools[name]) for name in task016.STRATA},
        "rejection_count_by_reason": rejected,
        "total_pool_size": sum(len(values) for values in pools.values()),
    }


def _selected_v1_candidates(
    pools: Mapping[str, Sequence[object]],
) -> tuple[dict[str, list[object]], int]:
    selected: dict[str, list[object]] = {}
    prior: list[object] = []
    near_rejections = 0
    for name in task016.STRATA:
        values, rejected = task016._select_farthest_separated(
            pools[name],
            count=task016.SELECT_PER_STRATUM,
            prior=prior,
            minimum_distance_m=1.00,
        )
        selected[name] = values
        prior.extend(values)
        near_rejections += rejected
    return selected, near_rejections


def _selected_id_map(selected: Mapping[str, Sequence[object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    train_index = validation_index = 0
    for name in task016.STRATA:
        for position, candidate in enumerate(selected[name]):
            if position % 5 == 0:
                scenario_id = f"VA{validation_index:03d}"
                validation_index += 1
            else:
                scenario_id = f"TR{train_index:03d}"
                train_index += 1
            result[scenario_id] = candidate
    return result


def _reserve_order(
    pools: Mapping[str, Sequence[object]],
    selected: Mapping[str, Sequence[object]],
    selected_by_id: Mapping[str, object],
) -> dict[str, tuple[ReserveCandidate, ...]]:
    failed_hashes = {
        selected_by_id[scenario_id].scenario_sha256 for scenario_id in FAILED_SCENARIO_IDS
    }
    result: dict[str, tuple[ReserveCandidate, ...]] = {}
    for name in task016.STRATA:
        complete = sorted(pools[name], key=lambda item: item.scenario_sha256)
        descriptors = np.asarray(
            [task014._descriptor(item.spawns, item.clearance) for item in complete],
            dtype=np.float64,
        )
        low = descriptors.min(axis=0)
        span = descriptors.max(axis=0) - low
        span[span == 0.0] = 1.0
        normalized = (descriptors - low) / span
        index_by_hash = {item.scenario_sha256: index for index, item in enumerate(complete)}
        selected_hashes = {item.scenario_sha256 for item in selected[name]}
        surviving_hashes = sorted(selected_hashes - failed_hashes)
        if not surviving_hashes:
            raise SpawnSplitRepairGenerationError(f"no surviving v1 scenario in {name}")
        minimum = np.full(len(complete), np.inf, dtype=np.float64)
        for scenario_hash in surviving_hashes:
            index = index_by_hash[scenario_hash]
            minimum = np.minimum(minimum, np.linalg.norm(normalized - normalized[index], axis=1))
        remaining = np.asarray(
            [item.scenario_sha256 not in selected_hashes for item in complete], dtype=bool
        )
        ordered: list[ReserveCandidate] = []
        while bool(remaining.any()):
            indices = np.flatnonzero(remaining)
            index = int(indices[int(np.argmax(minimum[indices]))])
            item = complete[index]
            ordered.append(ReserveCandidate(
                reserve_rank=len(ordered) + 1,
                stratum=name,
                spawns=tuple(tuple(float(value) for value in point) for point in item.spawns),
                scenario_sha256=str(item.scenario_sha256),
                clearance_per_robot=tuple(float(value) for value in item.clearance),
                continued_farthest_distance=float(minimum[index]),
            ))
            remaining[index] = False
            minimum = np.minimum(minimum, np.linalg.norm(normalized - normalized[index], axis=1))
        if len(ordered) != config_pool_reserve_count():
            raise SpawnSplitRepairGenerationError(
                f"{name} reserve count {len(ordered)} != {config_pool_reserve_count()}"
            )
        result[name] = tuple(ordered)
    return result


def config_pool_reserve_count() -> int:
    return task016.POOL_PER_STRATUM - task016.SELECT_PER_STRATUM


def reconstruct_v1_and_reserve_order(
    metadata: task014.MapMetadata,
    held_out_scenarios: Sequence[Mapping[str, object]],
    v1_artifact: Mapping[str, object],
    *,
    config: RepairConfiguration = RepairConfiguration(),
) -> tuple[Mapping[str, object], Mapping[str, tuple[ReserveCandidate, ...]]]:
    """Reconstruct all 12,000 candidates, exact v1 selection, and reserve order."""

    if v1_artifact.get("schema_version") != task016.SCHEMA_VERSION or v1_artifact.get("split_id") != task016.SPLIT_ID:
        raise SpawnSplitRepairConfigError("v1 artifact identity mismatch")
    pools, generation = _original_pools(metadata, held_out_scenarios, config)
    selected, near_rejections = _selected_v1_candidates(pools)
    selected_by_id = _selected_id_map(selected)
    v1_scenarios = list(v1_artifact["training_scenarios"]) + list(v1_artifact["validation_scenarios"])
    v1_by_id = {str(item["scenario_id"]): item for item in v1_scenarios}
    failures: list[str] = []
    if set(selected_by_id) != set(v1_by_id):
        failures.append("selected v1 scenario IDs differ")
    for scenario_id in sorted(set(selected_by_id) & set(v1_by_id)):
        candidate = selected_by_id[scenario_id]
        expected = v1_by_id[scenario_id]
        if candidate.scenario_sha256 != expected["scenario_sha256"]:
            failures.append(f"{scenario_id}: scenario hash differs")
        if _plain(candidate.spawns) != expected["spawns"]:
            failures.append(f"{scenario_id}: ordered spawns differ")
        if candidate.stratum != expected["stratum"]:
            failures.append(f"{scenario_id}: stratum differs")
        expected_split = "training" if scenario_id.startswith("TR") else "model_selection_validation"
        if expected["split"] != expected_split:
            failures.append(f"{scenario_id}: split classification differs")
    v1_generation = v1_artifact.get("generation", {})
    if generation["total_attempts"] != v1_generation.get("total_attempts"):
        failures.append("generation attempt count differs")
    if generation["pool_counts"] != v1_generation.get("stratum_pool_counts"):
        failures.append("pool counts differ")
    if generation["rejection_count_by_reason"] != v1_generation.get("rejection_count_by_reason"):
        failures.append("generation rejection counts differ")
    if near_rejections != v1_generation.get("registry_near_duplicate_rejection_count"):
        failures.append("v1 farthest-selection rejection count differs")
    if failures:
        raise SpawnSplitRepairGenerationError("; ".join(failures[:20]))
    reserve = _reserve_order(pools, selected, selected_by_id)
    selected_sequence = [
        selected_by_id[item["scenario_id"]].scenario_sha256
        for item in v1_artifact["training_scenarios"]
    ] + [
        selected_by_id[item["scenario_id"]].scenario_sha256
        for item in v1_artifact["validation_scenarios"]
    ]
    reproduction = {
        "passed": True,
        "generator_seed": config.generator_seed,
        "total_pool_size": generation["total_pool_size"],
        "pool_counts": generation["pool_counts"],
        "total_generation_attempts": generation["total_attempts"],
        "rejection_count_by_reason": generation["rejection_count_by_reason"],
        "registry_near_duplicate_rejection_count": near_rejections,
        "selected_count": len(selected_by_id),
        "selected_sequence_sha256": _canonical_sha256(selected_sequence),
        "reserve_counts": {name: len(reserve[name]) for name in task016.STRATA},
        "reserve_order_sha256": {
            name: _canonical_sha256([item.scenario_sha256 for item in reserve[name]])
            for name in task016.STRATA
        },
        "outcome_inputs_used": [],
    }
    return reproduction, reserve


def validate_repair_candidate_static_contract(
    candidate: ReserveCandidate,
    *,
    target_scenario_id: str,
    metadata: task014.MapMetadata,
    held_out_scenarios: Sequence[Mapping[str, object]],
    current_registry: Sequence[Mapping[str, object]],
    config: RepairConfiguration = RepairConfiguration(),
) -> Mapping[str, object]:
    """Return deterministic static eligibility evidence and exact rejection reasons."""

    if target_scenario_id not in TARGET_CONTRACT:
        raise SpawnSplitRepairConfigError(f"unexpected replacement ID {target_scenario_id}")
    expected_split, expected_stratum = TARGET_CONTRACT[target_scenario_id]
    reasons: list[str] = []
    if candidate.stratum != expected_stratum:
        reasons.append("wrong_stratum")
    actual_split = "training" if target_scenario_id.startswith("TR") else "model_selection_validation"
    if actual_split != expected_split:
        reasons.append("wrong_split")
    try:
        protected = task014.validate_spawn_scenario(
            metadata,
            candidate.spawns,
            scenario_id=target_scenario_id,
            stratum=expected_stratum,
        )
        if protected.scenario_sha256 != candidate.scenario_sha256:
            reasons.append("protected_scenario_hash_mismatch")
    except task014.SpawnSuiteError as exc:
        reasons.append(f"task014_static_geometry:{exc}")
    held_hashes = {str(item["scenario_sha256"]) for item in held_out_scenarios}
    registry_hashes = {str(item["scenario_sha256"]) for item in current_registry}
    if candidate.scenario_sha256 in held_hashes:
        reasons.append("held_out_scenario_hash_duplicate")
    if candidate.scenario_sha256 in registry_hashes:
        reasons.append("registry_scenario_hash_duplicate")
    held_distance = min(
        task016.type_aware_spawn_distance(candidate.spawns, item["spawns"])
        for item in held_out_scenarios
    )
    registry_distance = min(
        (task016.type_aware_spawn_distance(candidate.spawns, item["spawns"]) for item in current_registry),
        default=math.inf,
    )
    if held_distance < config.held_out_minimum_m - 1e-12:
        reasons.append("held_out_distance_below_1_50_m")
    if registry_distance < config.registry_minimum_m - 1e-12:
        reasons.append("registry_distance_below_1_00_m")
    return {
        "passed": not reasons,
        "target_scenario_id": target_scenario_id,
        "expected_split": expected_split,
        "expected_stratum": expected_stratum,
        "held_out_minimum_distance_m": float(held_distance),
        "registry_minimum_distance_m": float(registry_distance),
        "rejection_reasons": reasons,
        "thresholds": {"held_out_m": 1.50, "registry_m": 1.00},
    }


def capture_reference(payload: Mapping[str, object]) -> Mapping[str, object]:
    protocol = dict(payload["protocol"])
    for key in ("scenario_id", "spawns", "split"):
        protocol.pop(key, None)
    protected = payload["protected_code_sha256"]
    return {
        "map_provenance": copy.deepcopy(payload["map_provenance"]),
        "protocol": protocol,
        "core_protected_code_sha256": {key: protected[key] for key in CORE_PROTECTED_KEYS},
        "source_observation_schema": copy.deepcopy(payload["source_observation_schema"]),
        "projected_snapshot_schema": copy.deepcopy(payload["projected_snapshot_schema"]),
        "reachable_tensor_sha256": str(payload["reachable_cache"]["tensor_sha256"]),
        "reachable_area_m2": float(payload["reachable_cache"]["area_m2"]),
    }


def validate_capture_reuse(
    scenario: Mapping[str, object],
    capture: Mapping[str, object],
    *,
    original_path: str,
    file_sha256: str,
    bytes_count: int,
    reference: Mapping[str, object],
    expected: ReusedCapture | None = None,
) -> ReusedCapture:
    """Validate every frozen provenance gate for one unchanged TASK-016 capture."""

    gates: dict[str, bool] = {}
    scenario_id = str(scenario["scenario_id"])
    gates["scenario_id"] = capture.get("scenario_id") == scenario_id and capture.get("capture_id") == scenario_id
    gates["scenario_sha256"] = capture.get("scenario_sha256") == scenario["scenario_sha256"]
    gates["ordered_spawns"] = capture.get("protocol", {}).get("spawns") == scenario["spawns"]
    gates["split"] = capture.get("split") == scenario["split"] and capture.get("protocol", {}).get("split") == scenario["split"]
    gates["stratum_bound_by_canonical_v1"] = (
        capture.get("split_id") == task016.SPLIT_ID
        and capture.get("split_sha256") == "8c874244b1bb0db409da863bed53b2cd97725c17dacb47796b761db6036b3025"
        and scenario.get("stratum") in task016.STRATA
    )
    gates["map_hashes"] = capture.get("map_provenance") == reference["map_provenance"]
    protocol = dict(capture.get("protocol", {}))
    for key in ("scenario_id", "spawns", "split"):
        protocol.pop(key, None)
    gates["seed_and_protocol"] = protocol == reference["protocol"]
    protected = capture.get("protected_code_sha256", {})
    gates["code_hashes"] = all(
        protected.get(key) == reference["core_protected_code_sha256"][key]
        for key in CORE_PROTECTED_KEYS
    )
    gates["capture_schema"] = capture.get("schema_version") == "task016-training-spawn-reset-capture-v1"
    gates["observation_schema"] = (
        capture.get("source_observation_schema") == reference["source_observation_schema"]
        and capture.get("projected_snapshot_schema") == reference["projected_snapshot_schema"]
    )
    gates["reachable_component"] = (
        capture.get("reachable_cache", {}).get("tensor_sha256") == reference["reachable_tensor_sha256"]
        and float(capture.get("reachable_cache", {}).get("area_m2", -1.0)) == reference["reachable_area_m2"]
    )
    fingerprint = capture.get("initial_decision_fingerprint")
    fields = capture.get("field_fingerprints", {})
    gates["complete_fingerprint"] = isinstance(fingerprint, str) and len(fingerprint) == 64
    gates["all_field_fingerprints"] = (
        set(fields) == set(FINGERPRINT_FIELDS)
        and all(isinstance(value, str) and len(value) == 64 for value in fields.values())
    )
    gates["cleanup"] = (
        capture.get("cleanup", {}).get("sandbox_removed") is True
        and not capture.get("cleanup", {}).get("vendor_modules_after_close")
        and capture.get("vendor_pre_integrity", {}).get("issue_count") == 0
        and capture.get("vendor_post_integrity", {}).get("issue_count") == 0
    )
    if not all(gates.values()):
        failed = [name for name, passed in gates.items() if not passed]
        raise SpawnSplitRepairValidationError(
            f"{scenario_id}: capture reuse gates failed: {failed}"
        )
    result = ReusedCapture(
        scenario_id=scenario_id,
        original_path=original_path,
        file_sha256=file_sha256,
        bytes=bytes_count,
        initial_decision_fingerprint=str(fingerprint),
        field_fingerprints={str(key): str(value) for key, value in fields.items()},
        gates=gates,
    )
    if expected is not None and result != expected:
        raise SpawnSplitRepairValidationError(
            f"{scenario_id}: capture differs from immutable planned reuse evidence"
        )
    return result


def _fresh_capture_runtime_reasons(
    payload: Mapping[str, object],
    *,
    candidate: ReserveCandidate,
    target_scenario_id: str,
    reference: Mapping[str, object],
    held_out_fingerprints: set[str],
    current_fingerprints: set[str],
) -> list[str]:
    reasons: list[str] = []
    if payload.get("schema_version") != CAPTURE_SCHEMA_VERSION:
        raise SpawnSplitRepairCaptureError("fresh capture schema mismatch")
    if payload.get("target_scenario_id") != target_scenario_id:
        raise SpawnSplitRepairCaptureError("fresh capture target mismatch")
    if payload.get("candidate_scenario_sha256") != candidate.scenario_sha256:
        raise SpawnSplitRepairCaptureError("fresh capture candidate hash mismatch")
    if payload.get("spawns") != _plain(candidate.spawns):
        raise SpawnSplitRepairCaptureError("fresh capture spawns mismatch")
    if payload.get("cleanup", {}).get("sandbox_removed") is not True or payload.get("cleanup", {}).get("vendor_modules_after_close"):
        raise SpawnSplitRepairCaptureError("fresh capture cleanup failed")
    if payload.get("vendor_pre_integrity", {}).get("issue_count") != 0 or payload.get("vendor_post_integrity", {}).get("issue_count") != 0:
        raise SpawnSplitRepairCaptureError("fresh capture vendor integrity failed")
    if payload.get("protocol", {}).get("external_steps") != 0:
        raise SpawnSplitRepairCaptureError("fresh capture called external step")
    protocol = dict(payload.get("protocol", {}))
    for key in ("scenario_id", "target_scenario_id", "spawns", "split", "stratum", "reserve_rank", "capture_id"):
        protocol.pop(key, None)
    if protocol != reference["protocol"]:
        raise SpawnSplitRepairCaptureError("fresh capture protocol mismatch")
    if payload.get("map_provenance") != reference["map_provenance"]:
        raise SpawnSplitRepairCaptureError("fresh capture map mismatch")
    protected = payload.get("protected_code_sha256", {})
    if not all(
        protected.get(key) == reference["core_protected_code_sha256"][key]
        for key in CORE_PROTECTED_KEYS
    ):
        raise SpawnSplitRepairCaptureError("fresh capture protected core hash mismatch")
    if (
        payload.get("source_observation_schema") != reference["source_observation_schema"]
        or payload.get("projected_snapshot_schema") != reference["projected_snapshot_schema"]
    ):
        raise SpawnSplitRepairCaptureError("fresh capture observation schema mismatch")
    reachable = payload.get("reachable_cache", {})
    if (
        reachable.get("tensor_sha256") != reference["reachable_tensor_sha256"]
        or float(reachable.get("area_m2", -1.0)) != reference["reachable_area_m2"]
    ):
        reasons.append("reachable_component_mismatch")
    slots = int(payload.get("candidate_slot_count", 0))
    edges = int(payload.get("candidate_valid_edge_count", 0))
    per_robot = payload.get("valid_candidate_count_per_robot", [])
    if slots < 1:
        reasons.append("no_real_candidate_slots")
    if edges < 4:
        reasons.append("total_valid_candidate_edges_below_4")
    if not isinstance(per_robot, list) or len(per_robot) != 4:
        raise SpawnSplitRepairCaptureError("fresh capture per-robot validity schema mismatch")
    reasons.extend(
        f"robot_{index}_zero_valid_real_candidates"
        for index, value in enumerate(per_robot) if int(value) < 1
    )
    fingerprint = str(payload.get("initial_decision_fingerprint", ""))
    if len(fingerprint) != 64:
        raise SpawnSplitRepairCaptureError("fresh complete fingerprint malformed")
    fields = payload.get("field_fingerprints", {})
    if set(fields) != set(FINGERPRINT_FIELDS) or any(
        not isinstance(value, str) or len(value) != 64 for value in fields.values()
    ):
        raise SpawnSplitRepairCaptureError("fresh field fingerprints malformed")
    if fingerprint in held_out_fingerprints:
        reasons.append("held_out_fingerprint_overlap")
    if fingerprint in current_fingerprints:
        reasons.append("current_registry_fingerprint_overlap")
    return reasons


def evaluate_attempt_state(
    plan: Mapping[str, object],
    attempt_payloads: Sequence[Mapping[str, object]],
    *,
    metadata: task014.MapMetadata,
    held_out_scenarios: Sequence[Mapping[str, object]],
    v1_artifact: Mapping[str, object],
    config: RepairConfiguration = RepairConfiguration(),
) -> Mapping[str, object]:
    """Recompute accepted/rejected history and the next outcome-blind capture candidate."""

    if plan.get("schema_version") != PLAN_SCHEMA_VERSION:
        raise SpawnSplitRepairConfigError("repair plan schema mismatch")
    by_key: dict[tuple[str, int], Mapping[str, object]] = {}
    for payload in attempt_payloads:
        key = (str(payload.get("target_scenario_id")), int(payload.get("reserve_rank", -1)))
        if key in by_key:
            raise SpawnSplitRepairCaptureError(f"duplicate fresh attempt {key}")
        by_key[key] = payload
    v1_all = list(v1_artifact["training_scenarios"]) + list(v1_artifact["validation_scenarios"])
    v1_by_id = {str(item["scenario_id"]): item for item in v1_all}
    current_registry = [copy.deepcopy(item) for item in v1_all if item["scenario_id"] not in FAILED_SCENARIO_IDS]
    current_fingerprints = {
        str(item["initial_decision_fingerprint"]) for item in plan["reused_captures"]
    }
    held_fingerprints = set(str(value) for value in plan["held_out_fingerprints"])
    reserve = {
        name: [reserve_candidate_from_artifact(item) for item in plan["reserve_order"][name]]
        for name in task016.STRATA
    }
    cursor = {name: 0 for name in task016.STRATA}
    attempts: list[ReserveAttempt] = []
    accepted: list[AcceptedReplacement] = []
    runtime_attempts = 0
    for target_id in FAILED_SCENARIO_IDS:
        split, stratum = TARGET_CONTRACT[target_id]
        accepted_target = False
        while cursor[stratum] < len(reserve[stratum]):
            candidate = reserve[stratum][cursor[stratum]]
            cursor[stratum] += 1
            static = validate_repair_candidate_static_contract(
                candidate,
                target_scenario_id=target_id,
                metadata=metadata,
                held_out_scenarios=held_out_scenarios,
                current_registry=current_registry,
                config=config,
            )
            if not static["passed"]:
                attempts.append(ReserveAttempt(
                    target_scenario_id=target_id,
                    reserve_rank=candidate.reserve_rank,
                    candidate_sha256=candidate.scenario_sha256,
                    spawns=candidate.spawns,
                    split=split,
                    stratum=stratum,
                    static_passed=False,
                    capture_performed=False,
                    capture_path=None,
                    candidate_contract_passed=None,
                    accepted=False,
                    rejection_reasons=tuple(str(value) for value in static["rejection_reasons"]),
                ))
                continue
            payload = by_key.get((target_id, candidate.reserve_rank))
            if payload is None:
                if runtime_attempts >= config.maximum_fresh_attempts:
                    return {
                        "complete": False,
                        "bounded_out": True,
                        "next_attempt": None,
                        "attempts": attempts,
                        "accepted_replacements": accepted,
                        "runtime_attempt_count": runtime_attempts,
                    }
                return {
                    "complete": False,
                    "bounded_out": False,
                    "next_attempt": {
                        "target_scenario_id": target_id,
                        "split": split,
                        "stratum": stratum,
                        "reserve_rank": candidate.reserve_rank,
                        "candidate_scenario_sha256": candidate.scenario_sha256,
                        "spawns": _plain(candidate.spawns),
                        "static_evidence": static,
                    },
                    "attempts": attempts,
                    "accepted_replacements": accepted,
                    "runtime_attempt_count": runtime_attempts,
                }
            runtime_attempts += 1
            reasons = _fresh_capture_runtime_reasons(
                payload,
                candidate=candidate,
                target_scenario_id=target_id,
                reference=plan["reference_capture_contract"],
                held_out_fingerprints=held_fingerprints,
                current_fingerprints=current_fingerprints,
            )
            capture_path = str(payload.get("artifact_path", ""))
            passed_contract = not any(
                reason.startswith("robot_")
                or reason in ("no_real_candidate_slots", "total_valid_candidate_edges_below_4")
                for reason in reasons
            )
            is_accepted = not reasons
            attempts.append(ReserveAttempt(
                target_scenario_id=target_id,
                reserve_rank=candidate.reserve_rank,
                candidate_sha256=candidate.scenario_sha256,
                spawns=candidate.spawns,
                split=split,
                stratum=stratum,
                static_passed=True,
                capture_performed=True,
                capture_path=capture_path,
                candidate_contract_passed=passed_contract,
                accepted=is_accepted,
                rejection_reasons=tuple(reasons),
            ))
            if not is_accepted:
                if runtime_attempts >= config.maximum_fresh_attempts:
                    return {
                        "complete": False,
                        "bounded_out": True,
                        "next_attempt": None,
                        "attempts": attempts,
                        "accepted_replacements": accepted,
                        "runtime_attempt_count": runtime_attempts,
                    }
                continue
            original = v1_by_id[target_id]
            accepted_item = AcceptedReplacement(
                scenario_id=target_id,
                split=split,
                stratum=stratum,
                reserve_rank=candidate.reserve_rank,
                original_spawns=tuple(tuple(float(v) for v in point) for point in original["spawns"]),
                original_scenario_sha256=str(original["scenario_sha256"]),
                replacement_spawns=candidate.spawns,
                replacement_scenario_sha256=candidate.scenario_sha256,
                primary_capture_path=capture_path,
                primary_capture_sha256=str(payload.get("artifact_sha256", "")),
                initial_decision_fingerprint=str(payload["initial_decision_fingerprint"]),
            )
            accepted.append(accepted_item)
            current_registry.append({
                "scenario_id": target_id,
                "split": split,
                "stratum": stratum,
                "spawns": _plain(candidate.spawns),
                "scenario_sha256": candidate.scenario_sha256,
            })
            current_fingerprints.add(accepted_item.initial_decision_fingerprint)
            accepted_target = True
            break
        if not accepted_target:
            return {
                "complete": False,
                "bounded_out": True,
                "next_attempt": None,
                "attempts": attempts,
                "accepted_replacements": accepted,
                "runtime_attempt_count": runtime_attempts,
            }
    extra_keys = set(by_key) - {
        (item.target_scenario_id, item.reserve_rank)
        for item in attempts if item.capture_performed
    }
    if extra_keys:
        raise SpawnSplitRepairCaptureError(f"unconsumed attempt captures: {sorted(extra_keys)}")
    return {
        "complete": len(accepted) == 7,
        "bounded_out": False,
        "next_attempt": None,
        "attempts": attempts,
        "accepted_replacements": accepted,
        "runtime_attempt_count": runtime_attempts,
    }


def _scenario_record(
    metadata: task014.MapMetadata,
    accepted: AcceptedReplacement,
) -> dict[str, object]:
    protected = task014.validate_spawn_scenario(
        metadata,
        accepted.replacement_spawns,
        scenario_id=accepted.scenario_id,
        stratum=accepted.stratum,
    )
    return {
        "scenario_id": accepted.scenario_id,
        "split": accepted.split,
        "stratum": accepted.stratum,
        "spawns": _plain(protected.spawns),
        "scenario_sha256": protected.scenario_sha256,
        "minimum_distance_to_held_out_m": 0.0,
        "minimum_distance_to_other_registry_scenario_m": 0.0,
        "team_centroid": _plain(protected.team_centroid),
        "pairwise_distance_matrix": _plain(protected.pairwise_distance_matrix),
        "minimum_pairwise_distance": protected.minimum_pairwise_distance,
        "mean_pairwise_distance": protected.mean_pairwise_distance,
        "maximum_pairwise_distance": protected.maximum_pairwise_distance,
        "rms_spread": protected.rms_spread,
        "stretch_to_locobot_centroid_distance": protected.stretch_to_locobot_centroid_distance,
        "clearance_per_robot": _plain(protected.clearance_per_robot),
        "component_id": protected.component_id,
        "component_cell_count": protected.component_cell_count,
        "component_area_m2": protected.component_area_m2,
        "component_mask_sha256": protected.component_mask_sha256,
        "static_validation_passed": protected.static_validation_passed,
    }


def apply_accepted_replacements(
    v1_artifact: Mapping[str, object],
    accepted_replacements: Sequence[AcceptedReplacement],
    *,
    metadata: task014.MapMetadata,
    held_out_scenarios: Sequence[Mapping[str, object]],
) -> RepairedRegistry:
    """Apply exactly seven accepted records without mutating any v1 record."""

    if tuple(item.scenario_id for item in accepted_replacements) != FAILED_SCENARIO_IDS:
        raise SpawnSplitRepairValidationError("accepted replacement IDs/order must be exact")
    replacement_by_id = {item.scenario_id: item for item in accepted_replacements}
    training = [copy.deepcopy(item) for item in v1_artifact["training_scenarios"]]
    validation = [copy.deepcopy(item) for item in v1_artifact["validation_scenarios"]]
    collections = {"training": training, "model_selection_validation": validation}
    for scenario_id in FAILED_SCENARIO_IDS:
        accepted = replacement_by_id[scenario_id]
        items = collections[accepted.split]
        index = next(index for index, item in enumerate(items) if item["scenario_id"] == scenario_id)
        replacement = _scenario_record(metadata, accepted)
        items[index] = replacement
    all_items = training + validation
    held_out = [item["spawns"] for item in held_out_scenarios]
    recomputed: dict[str, Mapping[str, float]] = {}
    for index, item in enumerate(all_items):
        held_min = min(
            task016.type_aware_spawn_distance(item["spawns"], other) for other in held_out
        )
        registry_min = min(
            task016.type_aware_spawn_distance(item["spawns"], other["spawns"])
            for other_index, other in enumerate(all_items) if other_index != index
        )
        recomputed[str(item["scenario_id"])] = {
            "minimum_distance_to_held_out_m": float(held_min),
            "minimum_distance_to_other_registry_scenario_m": float(registry_min),
        }
        if item["scenario_id"] in replacement_by_id:
            item["minimum_distance_to_held_out_m"] = float(held_min)
            item["minimum_distance_to_other_registry_scenario_m"] = float(registry_min)
    return RepairedRegistry(
        schema_version=SCHEMA_VERSION,
        split_id=SPLIT_ID,
        supersedes_split_id=SUPERSEDES_SPLIT_ID,
        training_scenarios=tuple(training),
        validation_scenarios=tuple(validation),
        accepted_replacements=tuple(accepted_replacements),
        recomputed_distances=recomputed,
        split_sha256="",
    )


def _repeat_checks(primary: Mapping[str, object], repeat: Mapping[str, object]) -> Mapping[str, bool]:
    return {
        "complete_fingerprint": primary.get("initial_decision_fingerprint") == repeat.get("initial_decision_fingerprint"),
        "all_field_fingerprints": primary.get("field_fingerprints") == repeat.get("field_fingerprints"),
        "candidate_slot_count": primary.get("candidate_slot_count") == repeat.get("candidate_slot_count"),
        "valid_candidate_count_per_robot": primary.get("valid_candidate_count_per_robot") == repeat.get("valid_candidate_count_per_robot"),
        "reachable_tensor_sha256": primary.get("reachable_cache", {}).get("tensor_sha256") == repeat.get("reachable_cache", {}).get("tensor_sha256"),
        "reachable_area_m2": primary.get("reachable_cache", {}).get("area_m2") == repeat.get("reachable_cache", {}).get("area_m2"),
        "map": primary.get("map_provenance") == repeat.get("map_provenance"),
        "core_code": all(
            primary.get("protected_code_sha256", {}).get(key) == repeat.get("protected_code_sha256", {}).get(key)
            for key in CORE_PROTECTED_KEYS
        ),
        "protocol": {
            key: value for key, value in primary.get("protocol", {}).items() if key not in ("capture_id",)
        } == {
            key: value for key, value in repeat.get("protocol", {}).items() if key not in ("capture_id",)
        },
    }


def validate_repaired_split(
    registry: RepairedRegistry,
    *,
    metadata: task014.MapMetadata,
    v1_artifact: Mapping[str, object],
    held_out_scenarios: Sequence[Mapping[str, object]],
    primary_captures: Mapping[str, Mapping[str, object]],
    repeat_captures: Mapping[str, Mapping[str, object]],
    reused_captures: Sequence[ReusedCapture],
    held_out_fingerprints: Sequence[str],
) -> ValidationSummary:
    """Validate geometry, unchanged records, fingerprints, reuse, and repeats."""

    failures: list[str] = []
    training = list(registry.training_scenarios)
    validation = list(registry.validation_scenarios)
    if registry.schema_version != SCHEMA_VERSION or registry.split_id != SPLIT_ID or registry.supersedes_split_id != SUPERSEDES_SPLIT_ID:
        failures.append("v2 identity mismatch")
    if len(training) != 240 or len(validation) != 60:
        failures.append("v2 counts are not 240/60")
    for split, items, count in (("training", training, 80), ("model_selection_validation", validation, 20)):
        for name in task016.STRATA:
            if sum(item["stratum"] == name for item in items) != count:
                failures.append(f"{split}/{name} stratum count mismatch")
    all_items = training + validation
    v1_all = list(v1_artifact["training_scenarios"]) + list(v1_artifact["validation_scenarios"])
    current = {str(item["scenario_id"]): item for item in all_items}
    previous = {str(item["scenario_id"]): item for item in v1_all}
    changed = {scenario_id for scenario_id in current if current[scenario_id] != previous[scenario_id]}
    if changed != set(FAILED_SCENARIO_IDS):
        failures.append(f"changed scenario-record IDs differ: {sorted(changed)}")
    for scenario_id in set(current) - set(FAILED_SCENARIO_IDS):
        if current[scenario_id] != previous[scenario_id]:
            failures.append(f"{scenario_id}: unaffected record changed")
    if any(
        current[item["scenario_id"]] != item
        for item in v1_all if item["stratum"] == "compact"
    ):
        failures.append("compact scenario changed")
    hashes = [str(item["scenario_sha256"]) for item in all_items]
    held_hashes = {str(item["scenario_sha256"]) for item in held_out_scenarios}
    if len(set(hashes)) != 300:
        failures.append("v2 scenario hashes are not unique")
    if set(hashes) & held_hashes:
        failures.append("v2 scenario hash overlaps held-out")
    for index, item in enumerate(all_items):
        scenario_id = str(item["scenario_id"])
        try:
            protected = task014.validate_spawn_scenario(
                metadata,
                item["spawns"],
                scenario_id=scenario_id,
                stratum=str(item["stratum"]),
            )
            if protected.scenario_sha256 != item["scenario_sha256"]:
                failures.append(f"{scenario_id}: protected hash mismatch")
        except task014.SpawnSuiteError as exc:
            failures.append(f"{scenario_id}: static geometry {exc}")
        distances = registry.recomputed_distances.get(scenario_id)
        if distances is None:
            failures.append(f"{scenario_id}: recomputed distances missing")
            continue
        held_min = min(
            task016.type_aware_spawn_distance(item["spawns"], other["spawns"])
            for other in held_out_scenarios
        )
        registry_min = min(
            task016.type_aware_spawn_distance(item["spawns"], other["spawns"])
            for other_index, other in enumerate(all_items) if other_index != index
        )
        if held_min < 1.50 - 1e-12 or not math.isclose(held_min, float(distances["minimum_distance_to_held_out_m"]), abs_tol=1e-12):
            failures.append(f"{scenario_id}: held-out distance invalid")
        if registry_min < 1.00 - 1e-12 or not math.isclose(registry_min, float(distances["minimum_distance_to_other_registry_scenario_m"]), abs_tol=1e-12):
            failures.append(f"{scenario_id}: registry distance invalid")
    if len(primary_captures) != 300:
        failures.append("primary capture count is not 300")
    fingerprints: dict[str, str] = {}
    reachable_values: set[tuple[str, float]] = set()
    for item in all_items:
        scenario_id = str(item["scenario_id"])
        capture = primary_captures.get(scenario_id)
        if capture is None:
            failures.append(f"missing primary capture {scenario_id}")
            continue
        if capture.get("scenario_sha256", capture.get("candidate_scenario_sha256")) != item["scenario_sha256"]:
            failures.append(f"{scenario_id}: primary scenario hash mismatch")
        if int(capture.get("candidate_slot_count", 0)) < 1 or int(capture.get("candidate_valid_edge_count", 0)) < 4:
            failures.append(f"{scenario_id}: primary candidate contract failed")
        per_robot = capture.get("valid_candidate_count_per_robot", [])
        if len(per_robot) != 4 or min((int(value) for value in per_robot), default=0) < 1:
            failures.append(f"{scenario_id}: a robot has zero valid candidates")
        fingerprint = str(capture.get("initial_decision_fingerprint", ""))
        fingerprints[scenario_id] = fingerprint
        reachable_values.add((
            str(capture.get("reachable_cache", {}).get("tensor_sha256", "")),
            float(capture.get("reachable_cache", {}).get("area_m2", -1.0)),
        ))
    if len(set(fingerprints.values())) != 300:
        failures.append("primary fingerprints are not unique")
    if set(fingerprints.values()) & set(held_out_fingerprints):
        failures.append("primary fingerprint overlaps held-out")
    train_fp = {fingerprints[item["scenario_id"]] for item in training if item["scenario_id"] in fingerprints}
    val_fp = {fingerprints[item["scenario_id"]] for item in validation if item["scenario_id"] in fingerprints}
    if train_fp & val_fp:
        failures.append("training/validation fingerprints overlap")
    if len(reachable_values) != 1:
        failures.append("reachable component is not common")
    if len(reused_captures) != 293 or not all(all(item.gates.values()) for item in reused_captures):
        failures.append("293 strict capture reuses did not pass")
    for scenario_id in REPEAT_IDS:
        if scenario_id not in primary_captures or scenario_id not in repeat_captures:
            failures.append(f"missing repeat {scenario_id}")
            continue
        checks = _repeat_checks(primary_captures[scenario_id], repeat_captures[scenario_id])
        if not all(checks.values()):
            failures.append(f"{scenario_id} repeat mismatch: {[key for key,value in checks.items() if not value]}")
    return ValidationSummary(
        validation_passed=not failures,
        training_count=len(training),
        validation_count=len(validation),
        replaced_count=len(changed),
        unchanged_count=300 - len(changed),
        unique_scenario_hash_count=len(set(hashes)),
        unique_primary_fingerprint_count=len(set(fingerprints.values())),
        reused_capture_count=len(reused_captures),
        fresh_capture_count=sum(scenario_id in FAILED_SCENARIO_IDS for scenario_id in primary_captures),
        repeat_capture_count=len(repeat_captures),
        failures=tuple(failures),
    )


def reserve_candidate_from_artifact(item: Mapping[str, object]) -> ReserveCandidate:
    return ReserveCandidate(
        reserve_rank=int(item["reserve_rank"]),
        stratum=str(item["stratum"]),
        spawns=tuple(tuple(float(value) for value in point) for point in item["spawns"]),
        scenario_sha256=str(item["scenario_sha256"]),
        clearance_per_robot=tuple(float(value) for value in item["clearance_per_robot"]),
        continued_farthest_distance=float(item["continued_farthest_distance"]),
    )


def accepted_replacement_from_artifact(item: Mapping[str, object]) -> AcceptedReplacement:
    return AcceptedReplacement(
        scenario_id=str(item["scenario_id"]), split=str(item["split"]), stratum=str(item["stratum"]),
        reserve_rank=int(item["reserve_rank"]),
        original_spawns=tuple(tuple(float(v) for v in point) for point in item["original_spawns"]),
        original_scenario_sha256=str(item["original_scenario_sha256"]),
        replacement_spawns=tuple(tuple(float(v) for v in point) for point in item["replacement_spawns"]),
        replacement_scenario_sha256=str(item["replacement_scenario_sha256"]),
        primary_capture_path=str(item["primary_capture_path"]),
        primary_capture_sha256=str(item["primary_capture_sha256"]),
        initial_decision_fingerprint=str(item["initial_decision_fingerprint"]),
    )


def reused_capture_from_artifact(item: Mapping[str, object]) -> ReusedCapture:
    return ReusedCapture(
        scenario_id=str(item["scenario_id"]), original_path=str(item["original_path"]),
        file_sha256=str(item["file_sha256"]), bytes=int(item["bytes"]),
        initial_decision_fingerprint=str(item["initial_decision_fingerprint"]),
        field_fingerprints={str(k): str(v) for k, v in item["field_fingerprints"].items()},
        gates={str(k): bool(v) for k, v in item["gates"].items()},
    )


def repaired_registry_to_artifact(registry: RepairedRegistry) -> dict[str, object]:
    return _plain({
        "schema_version": registry.schema_version,
        "split_id": registry.split_id,
        "supersedes_split_id": registry.supersedes_split_id,
        "training_scenarios": registry.training_scenarios,
        "validation_scenarios": registry.validation_scenarios,
        "accepted_replacements": registry.accepted_replacements,
        "recomputed_distances": registry.recomputed_distances,
        "split_sha256": registry.split_sha256,
    })


def _plain(value: object) -> object:
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise SpawnSplitRepairArtifactError("artifact contains NaN or infinity")
        return value
    if isinstance(value, np.generic):
        return _plain(value.item())
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if hasattr(value, "__dataclass_fields__"):
        return {name: _plain(getattr(value, name)) for name in value.__dataclass_fields__}
    raise SpawnSplitRepairArtifactError(f"unsupported artifact value {type(value).__name__}")


def strict_load_json(path: Path) -> dict[str, object]:
    try:
        payload = json.loads(
            Path(path).read_text(encoding="utf-8"),
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise SpawnSplitRepairArtifactError(f"strict JSON load failed for {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise SpawnSplitRepairArtifactError("top-level JSON value must be an object")
    return payload


def atomic_write_json(path: Path, payload: Mapping[str, object]) -> None:
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise SpawnSplitRepairArtifactError(f"immutable artifact path must be absent: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        temporary.write_text(
            json.dumps(_plain(payload), sort_keys=True, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError) as exc:
        if temporary.exists():
            temporary.unlink()
        raise SpawnSplitRepairArtifactError(f"atomic JSON write failed for {path}: {exc}") from exc


__all__ = [
    "AcceptedReplacement", "RepairConfiguration", "RepairedRegistry", "ReserveAttempt",
    "ReserveCandidate", "ReusedCapture", "SpawnSplitRepairArtifactError",
    "SpawnSplitRepairCaptureError", "SpawnSplitRepairConfigError", "SpawnSplitRepairError",
    "SpawnSplitRepairGenerationError", "SpawnSplitRepairValidationError", "ValidationSummary",
    "apply_accepted_replacements", "atomic_write_json", "capture_reference",
    "evaluate_attempt_state", "reconstruct_v1_and_reserve_order",
    "repaired_registry_to_artifact", "strict_load_json",
    "validate_capture_reuse", "validate_repair_candidate_static_contract",
    "validate_repaired_split",
]
