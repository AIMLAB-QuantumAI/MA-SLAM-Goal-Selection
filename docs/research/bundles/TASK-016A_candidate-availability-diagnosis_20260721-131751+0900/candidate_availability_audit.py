"""Pure TASK-016A candidate-availability evidence and diagnosis contracts.

The module consumes persisted JSON primitives only.  It deliberately has no
vendor-runtime, rollout, model, optimizer, or experiment-result dependency.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
from typing import Mapping, Sequence


SCHEMA_VERSION = "task016a-candidate-availability-diagnostic-v1"
DIAGNOSIS_SCHEMA_VERSION = "task016a-candidate-availability-diagnosis-v1"
REPAIR_SCHEMA_VERSION = "fixed-map-train-val-spawn-repair-contract-v1"
TASK_ID = "TASK-016A"
V1_SPLIT_ID = "POHANG-SPAWN-TRAIN-VAL-V1"
V2_SPLIT_ID = "POHANG-SPAWN-TRAIN-VAL-V2"
FAILED_SCENARIO_IDS = ("TR102", "TR108", "TR150", "TR196", "TR224", "VA048", "VA056")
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
VERDICTS = (
    "CONFIRMED_PER_ROBOT_REACHABILITY_STARVATION",
    "CANDIDATE_SLOT_GENERATION_FAILURE",
    "NONDETERMINISTIC_RESET_FAILURE",
    "UNRESOLVED",
)
REPLACEMENT_QUOTAS = {
    "training": {"medium": 3, "dispersed": 2},
    "model_selection_validation": {"dispersed": 2},
}


class CandidateAvailabilityAuditError(Exception):
    """Base error for all public TASK-016A audit failures."""


class CandidateAvailabilityAuditConfigError(CandidateAvailabilityAuditError):
    """Raised for an invalid immutable protocol configuration."""


class CandidateAvailabilityAuditArtifactError(CandidateAvailabilityAuditError):
    """Raised for invalid strict JSON or artifact persistence."""


class CandidateAvailabilityAuditMismatchError(CandidateAvailabilityAuditError):
    """Raised when evidence conflicts with its declared scenario contract."""


@dataclass(frozen=True)
class ScenarioDiagnostic:
    scenario_id: str
    capture_id: str
    split: str
    stratum: str
    scenario_sha256: str
    initial_decision_fingerprint: str
    field_fingerprints: Mapping[str, str]
    candidate_contract_passed: bool
    candidate_contract_failure_reasons: tuple[str, ...]
    candidate_slot_count: int
    real_candidate_slot_count: int
    candidate_valid_edge_count: int
    valid_candidate_count_per_robot: tuple[int, ...]
    reachable_candidate_count_per_robot: tuple[int, ...]
    unreachable_real_candidate_count_per_robot: tuple[int, ...]
    zero_valid_robot_indices: tuple[int, ...]
    zero_reachable_robot_indices: tuple[int, ...]
    valid_mask_equals_real_and_reachable: bool
    reset_ban_state_consistent: bool
    reachable_tensor_sha256: str
    reachable_area_m2: float
    payload: Mapping[str, object]


@dataclass(frozen=True)
class RepeatedCaptureComparison:
    scenario_id: str
    capture_a: str
    capture_b: str
    reproducible: bool
    checks: Mapping[str, bool]
    mismatches: tuple[str, ...]


@dataclass(frozen=True)
class DiagnosisSummary:
    verdict: str
    scenario_count: int
    capture_count: int
    comparisons: tuple[RepeatedCaptureComparison, ...]
    zero_valid_robot_indices: Mapping[str, tuple[int, ...]]
    zero_reachable_robot_indices: Mapping[str, tuple[int, ...]]
    candidate_contract_failure_reasons: Mapping[str, tuple[str, ...]]
    failures: tuple[str, ...]


@dataclass(frozen=True)
class FrozenRepairContract:
    schema_version: str
    source_task: str
    diagnosis_verdict: str
    v1_split_id: str
    v1_artifact_policy: str
    proposed_v2_path: str
    proposed_v2_split_id: str
    replacement_scenario_ids: tuple[str, ...]
    replacement_quotas: Mapping[str, Mapping[str, int]]
    unaffected_scenario_count: int
    contract: Mapping[str, object]
    limitations: tuple[str, ...]
    contract_sha256: str


def _require_mapping(value: object, field: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise CandidateAvailabilityAuditArtifactError(f"{field} must be a JSON object")
    return value


def _require_int(value: object, field: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise CandidateAvailabilityAuditArtifactError(
            f"{field} must be an integer >= {minimum}; received {value!r}"
        )
    return value


def _require_finite_json(value: object, field: str = "payload") -> None:
    if value is None or isinstance(value, (bool, str)):
        return
    if isinstance(value, int) and not isinstance(value, bool):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise CandidateAvailabilityAuditArtifactError(f"{field} contains NaN or infinity")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _require_finite_json(item, f"{field}[{index}]")
        return
    if isinstance(value, Mapping):
        for key, item in value.items():
            if not isinstance(key, str):
                raise CandidateAvailabilityAuditArtifactError(f"{field} contains a non-string key")
            _require_finite_json(item, f"{field}.{key}")
        return
    raise CandidateAvailabilityAuditArtifactError(
        f"{field} contains non-JSON type {type(value).__name__}"
    )


def validate_scenario_diagnostic(payload: Mapping[str, object]) -> ScenarioDiagnostic:
    """Validate one strict failure-preserving reset diagnostic."""

    payload = _require_mapping(payload, "payload")
    _require_finite_json(payload)
    required = {
        "schema_version", "task_id", "scenario_id", "capture_id", "split", "stratum",
        "scenario_sha256", "spawns", "map_provenance", "protected_code_sha256",
        "runtime", "protocol", "initial_decision_fingerprint", "field_fingerprints",
        "source_observation_schema", "projected_snapshot_schema", "candidate_contract_passed",
        "candidate_contract_failure_reasons", "candidate_slot_count", "real_candidate_slot_count",
        "candidate_valid_edge_count", "valid_candidate_count_per_robot",
        "reachable_candidate_count_per_robot", "unreachable_real_candidate_count_per_robot",
        "zero_valid_robot_indices", "zero_reachable_robot_indices",
        "candidate_valid_for_any_robot_count", "candidate_valid_for_all_robots_count",
        "per_candidate_valid_robot_count_histogram", "per_candidate_reachable_robot_count_histogram",
        "normalized_path_cost_per_robot", "candidate_information_gain", "candidate_openness",
        "valid_mask_equals_real_and_reachable_check", "reset_ban_state_expectation",
        "reachable_cache", "candidate_table", "module_origins", "cleanup",
        "vendor_pre_integrity", "vendor_post_integrity",
    }
    missing = sorted(required - set(payload))
    extra = sorted(set(payload) - required - {"split_id", "split_sha256", "split_file_sha256"})
    if missing or extra:
        raise CandidateAvailabilityAuditArtifactError(
            f"diagnostic keys mismatch; missing={missing}, extra={extra}"
        )
    if payload["schema_version"] != SCHEMA_VERSION or payload["task_id"] != TASK_ID:
        raise CandidateAvailabilityAuditArtifactError("diagnostic schema or task ID mismatch")
    scenario_id = str(payload["scenario_id"])
    if scenario_id not in FAILED_SCENARIO_IDS:
        raise CandidateAvailabilityAuditConfigError(f"unexpected failed scenario ID {scenario_id}")
    capture_id = str(payload["capture_id"])
    if capture_id not in (f"{scenario_id}-a", f"{scenario_id}-b"):
        raise CandidateAvailabilityAuditConfigError(f"invalid capture ID {capture_id}")
    fingerprints = _require_mapping(payload["field_fingerprints"], "field_fingerprints")
    if set(fingerprints) != set(FINGERPRINT_FIELDS) or any(
        not isinstance(value, str) or len(value) != 64 for value in fingerprints.values()
    ):
        raise CandidateAvailabilityAuditArtifactError("all eight field fingerprints are required")
    complete = payload["initial_decision_fingerprint"]
    if not isinstance(complete, str) or len(complete) != 64:
        raise CandidateAvailabilityAuditArtifactError("complete fingerprint must be lowercase SHA-256")
    slot_count = _require_int(payload["candidate_slot_count"], "candidate_slot_count")
    real_count = _require_int(payload["real_candidate_slot_count"], "real_candidate_slot_count")
    edge_count = _require_int(payload["candidate_valid_edge_count"], "candidate_valid_edge_count")
    if slot_count > 32 or real_count > 32 or slot_count != real_count:
        raise CandidateAvailabilityAuditArtifactError("candidate slot counts must agree in [0,32]")
    table = payload["candidate_table"]
    if not isinstance(table, list) or len(table) > 32:
        raise CandidateAvailabilityAuditArtifactError("candidate table must contain at most 32 rows")
    if len(table) != 32:
        raise CandidateAvailabilityAuditArtifactError("diagnostic candidate table must cover K=32 slots")
    for index, row in enumerate(table):
        row = _require_mapping(row, f"candidate_table[{index}]")
        if set(row) != {"slot_index", "real", "information_gain", "openness", "valid_robot_indices", "reachable_robot_indices"}:
            raise CandidateAvailabilityAuditArtifactError(f"candidate_table[{index}] keys mismatch")
        if row["slot_index"] != index or not isinstance(row["real"], bool):
            raise CandidateAvailabilityAuditArtifactError(f"candidate_table[{index}] identity mismatch")
    def vector(name: str) -> tuple[int, ...]:
        values = payload[name]
        if not isinstance(values, list) or len(values) != 4:
            raise CandidateAvailabilityAuditArtifactError(f"{name} must contain four integers")
        return tuple(_require_int(value, f"{name}[{index}]") for index, value in enumerate(values))
    valid = vector("valid_candidate_count_per_robot")
    reachable = vector("reachable_candidate_count_per_robot")
    unreachable = vector("unreachable_real_candidate_count_per_robot")
    zero_valid = tuple(int(value) for value in payload["zero_valid_robot_indices"])
    zero_reachable = tuple(int(value) for value in payload["zero_reachable_robot_indices"])
    if zero_valid != tuple(index for index, value in enumerate(valid) if value == 0):
        raise CandidateAvailabilityAuditArtifactError("zero-valid indices disagree with valid counts")
    if zero_reachable != tuple(index for index, value in enumerate(reachable) if value == 0):
        raise CandidateAvailabilityAuditArtifactError("zero-reachable indices disagree with reachable counts")
    if any(reachable[index] + unreachable[index] != real_count for index in range(4)):
        raise CandidateAvailabilityAuditArtifactError("reachable/unreachable counts do not partition real slots")
    expected_pass = slot_count >= 1 and edge_count >= 4 and min(valid) >= 1
    if bool(payload["candidate_contract_passed"]) != expected_pass:
        raise CandidateAvailabilityAuditArtifactError("candidate contract pass flag is inconsistent")
    reasons = payload["candidate_contract_failure_reasons"]
    if not isinstance(reasons, list) or (expected_pass and reasons) or (not expected_pass and not reasons):
        raise CandidateAvailabilityAuditArtifactError("candidate failure reasons are inconsistent")
    equality = _require_mapping(
        payload["valid_mask_equals_real_and_reachable_check"],
        "valid_mask_equals_real_and_reachable_check",
    )
    if set(equality) != {"matches", "mismatch_count"}:
        raise CandidateAvailabilityAuditArtifactError("valid-mask equality schema mismatch")
    if bool(equality["matches"]) != (_require_int(equality["mismatch_count"], "mismatch_count") == 0):
        raise CandidateAvailabilityAuditArtifactError("valid-mask equality values disagree")
    ban = _require_mapping(payload["reset_ban_state_expectation"], "reset_ban_state_expectation")
    if set(ban) != {"source_expected_active_ban_count", "mask_difference_count", "consistent_with_no_active_ban"}:
        raise CandidateAvailabilityAuditArtifactError("reset-ban expectation schema mismatch")
    if ban["source_expected_active_ban_count"] != 0:
        raise CandidateAvailabilityAuditArtifactError("reset source must expect zero active bans")
    reachable_cache = _require_mapping(payload["reachable_cache"], "reachable_cache")
    reachable_sha = str(reachable_cache.get("tensor_sha256", ""))
    if len(reachable_sha) != 64:
        raise CandidateAvailabilityAuditArtifactError("reachable tensor SHA-256 is required")
    return ScenarioDiagnostic(
        scenario_id=scenario_id,
        capture_id=capture_id,
        split=str(payload["split"]),
        stratum=str(payload["stratum"]),
        scenario_sha256=str(payload["scenario_sha256"]),
        initial_decision_fingerprint=complete,
        field_fingerprints={str(key): str(value) for key, value in fingerprints.items()},
        candidate_contract_passed=bool(payload["candidate_contract_passed"]),
        candidate_contract_failure_reasons=tuple(str(value) for value in reasons),
        candidate_slot_count=slot_count,
        real_candidate_slot_count=real_count,
        candidate_valid_edge_count=edge_count,
        valid_candidate_count_per_robot=valid,
        reachable_candidate_count_per_robot=reachable,
        unreachable_real_candidate_count_per_robot=unreachable,
        zero_valid_robot_indices=zero_valid,
        zero_reachable_robot_indices=zero_reachable,
        valid_mask_equals_real_and_reachable=bool(equality["matches"]),
        reset_ban_state_consistent=bool(ban["consistent_with_no_active_ban"]),
        reachable_tensor_sha256=reachable_sha,
        reachable_area_m2=float(reachable_cache["area_m2"]),
        payload=dict(payload),
    )


def compare_repeated_diagnostics(
    first: Mapping[str, object], second: Mapping[str, object]
) -> RepeatedCaptureComparison:
    """Compare the declared reproducibility gates for one a/b pair."""

    a = validate_scenario_diagnostic(first)
    b = validate_scenario_diagnostic(second)
    if a.scenario_id != b.scenario_id:
        raise CandidateAvailabilityAuditMismatchError(
            f"capture pair scenario mismatch: {a.scenario_id} != {b.scenario_id}"
        )
    checks = {
        "scenario_sha256": a.scenario_sha256 == b.scenario_sha256,
        "complete_fingerprint": a.initial_decision_fingerprint == b.initial_decision_fingerprint,
        "all_field_fingerprints": dict(a.field_fingerprints) == dict(b.field_fingerprints),
        "candidate_slot_count": a.candidate_slot_count == b.candidate_slot_count,
        "real_candidate_slot_count": a.real_candidate_slot_count == b.real_candidate_slot_count,
        "valid_candidate_count_per_robot": a.valid_candidate_count_per_robot == b.valid_candidate_count_per_robot,
        "reachable_candidate_count_per_robot": a.reachable_candidate_count_per_robot == b.reachable_candidate_count_per_robot,
        "zero_valid_robot_indices": a.zero_valid_robot_indices == b.zero_valid_robot_indices,
        "candidate_table": a.payload["candidate_table"] == b.payload["candidate_table"],
        "reachable_cache": (
            a.reachable_tensor_sha256 == b.reachable_tensor_sha256
            and a.reachable_area_m2 == b.reachable_area_m2
        ),
        "protocol": a.payload["protocol"] == b.payload["protocol"],
        "protected_code_sha256": a.payload["protected_code_sha256"] == b.payload["protected_code_sha256"],
        "map_provenance": a.payload["map_provenance"] == b.payload["map_provenance"],
    }
    mismatches = tuple(name for name, passed in checks.items() if not passed)
    return RepeatedCaptureComparison(
        scenario_id=a.scenario_id,
        capture_a=a.capture_id,
        capture_b=b.capture_id,
        reproducible=not mismatches,
        checks=checks,
        mismatches=mismatches,
    )


def diagnose_candidate_availability(
    captures: Sequence[Mapping[str, object]],
) -> DiagnosisSummary:
    """Issue exactly one source-constrained verdict from 14 persisted captures."""

    failures: list[str] = []
    diagnostics: dict[str, ScenarioDiagnostic] = {}
    for payload in captures:
        try:
            item = validate_scenario_diagnostic(payload)
        except CandidateAvailabilityAuditError as exc:
            failures.append(str(exc))
            continue
        if item.capture_id in diagnostics:
            failures.append(f"duplicate capture ID {item.capture_id}")
        diagnostics[item.capture_id] = item
    expected = {f"{scenario_id}-{suffix}" for scenario_id in FAILED_SCENARIO_IDS for suffix in ("a", "b")}
    missing = sorted(expected - set(diagnostics))
    extra = sorted(set(diagnostics) - expected)
    if missing or extra:
        failures.append(f"capture set mismatch; missing={missing}, extra={extra}")
    comparisons: list[RepeatedCaptureComparison] = []
    for scenario_id in FAILED_SCENARIO_IDS:
        if f"{scenario_id}-a" not in diagnostics or f"{scenario_id}-b" not in diagnostics:
            continue
        comparisons.append(
            compare_repeated_diagnostics(
                diagnostics[f"{scenario_id}-a"].payload,
                diagnostics[f"{scenario_id}-b"].payload,
            )
        )
    if failures or len(comparisons) != 7:
        verdict = "UNRESOLVED"
    elif any(not comparison.reproducible for comparison in comparisons):
        verdict = "NONDETERMINISTIC_RESET_FAILURE"
    else:
        primary = [diagnostics[f"{scenario_id}-a"] for scenario_id in FAILED_SCENARIO_IDS]
        if any(item.candidate_slot_count < 1 or item.real_candidate_slot_count < 1 for item in primary):
            verdict = "CANDIDATE_SLOT_GENERATION_FAILURE"
        elif all(
            not item.candidate_contract_passed
            and item.zero_valid_robot_indices
            and item.zero_valid_robot_indices == item.zero_reachable_robot_indices
            and item.valid_mask_equals_real_and_reachable
            and item.reset_ban_state_consistent
            and all(
                item.unreachable_real_candidate_count_per_robot[index] == item.real_candidate_slot_count
                for index in item.zero_reachable_robot_indices
            )
            for item in primary
        ):
            verdict = "CONFIRMED_PER_ROBOT_REACHABILITY_STARVATION"
        else:
            verdict = "UNRESOLVED"
            failures.append("source-backed starvation predicates were not all satisfied")
    zero_valid = {
        scenario_id: diagnostics[f"{scenario_id}-a"].zero_valid_robot_indices
        for scenario_id in FAILED_SCENARIO_IDS if f"{scenario_id}-a" in diagnostics
    }
    zero_reachable = {
        scenario_id: diagnostics[f"{scenario_id}-a"].zero_reachable_robot_indices
        for scenario_id in FAILED_SCENARIO_IDS if f"{scenario_id}-a" in diagnostics
    }
    reasons = {
        scenario_id: diagnostics[f"{scenario_id}-a"].candidate_contract_failure_reasons
        for scenario_id in FAILED_SCENARIO_IDS if f"{scenario_id}-a" in diagnostics
    }
    return DiagnosisSummary(
        verdict=verdict,
        scenario_count=len(zero_valid),
        capture_count=len(diagnostics),
        comparisons=tuple(comparisons),
        zero_valid_robot_indices=zero_valid,
        zero_reachable_robot_indices=zero_reachable,
        candidate_contract_failure_reasons=reasons,
        failures=tuple(failures),
    )


def build_frozen_repair_contract(verdict: str) -> FrozenRepairContract:
    """Freeze the future v2 replacement rules without selecting a replacement."""

    if verdict not in VERDICTS:
        raise CandidateAvailabilityAuditConfigError(f"unknown diagnosis verdict {verdict}")
    if verdict != "CONFIRMED_PER_ROBOT_REACHABILITY_STARVATION":
        raise CandidateAvailabilityAuditConfigError(
            "the 3/2/2 starvation repair contract may be frozen only after confirmed starvation"
        )
    contract = {
        "v1_history": {
            "path": "isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json",
            "split_id": V1_SPLIT_ID,
            "status": "PARTIAL",
            "policy": "immutable historical evidence; never overwrite",
        },
        "v2_proposal": {
            "path": "isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v2.json",
            "split_id": V2_SPLIT_ID,
            "created_by_task016a": False,
        },
        "replacement": {
            "scenario_ids": list(FAILED_SCENARIO_IDS),
            "quotas": REPLACEMENT_QUOTAS,
            "unaffected_scenario_count": 293,
            "unaffected_fields_immutable": ["scenario_id", "spawns", "scenario_sha256", "split"],
            "compact_scenarios_unchanged": True,
            "removed_geometries_retained_as_starvation_evidence": True,
        },
        "eligibility": {
            "task014_static_geometry_contracts": True,
            "held_out_minimum_m": 1.50,
            "v2_registry_minimum_m": 1.00,
            "correct_stratum_required": True,
            "same_split_classification_required": True,
            "minimum_real_candidate_slots": 1,
            "minimum_valid_candidates_per_robot": 1,
            "minimum_total_valid_candidate_edges": 4,
            "held_out_fingerprint_overlap_forbidden": True,
            "train_validation_fingerprint_overlap_forbidden": True,
        },
        "selection": {
            "regenerate_original_pool_size": 12000,
            "immutable_deterministic_reserve_ordering": True,
            "policy_outcome_inputs": [],
            "reset_candidate_availability_is_eligibility_only": True,
            "record_every_rejected_reserve_candidate": True,
            "threshold_relaxation_forbidden": True,
            "recompute_all_registry_minimum_distances": True,
            "recompute_v2_split_sha256": True,
        },
        "capture_reuse": {
            "maximum_existing_captures": 293,
            "required_exact_gates": [
                "scenario_id", "scenario_sha256", "spawns", "map", "seed", "code",
                "schema", "reachable_component", "fingerprint",
            ],
            "edit_or_relabel_existing_capture_forbidden": True,
            "fresh_capture_required_for_each_replacement": True,
            "repeat_requirements": {
                "minimum_training_replacements": 1,
                "minimum_validation_replacements": 1,
            },
        },
    }
    base = {
        "schema_version": REPAIR_SCHEMA_VERSION,
        "source_task": TASK_ID,
        "diagnosis_verdict": verdict,
        "v1_split_id": V1_SPLIT_ID,
        "v1_artifact_policy": "immutable historical PARTIAL evidence",
        "proposed_v2_path": "isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v2.json",
        "proposed_v2_split_id": V2_SPLIT_ID,
        "replacement_scenario_ids": list(FAILED_SCENARIO_IDS),
        "replacement_quotas": REPLACEMENT_QUOTAS,
        "unaffected_scenario_count": 293,
        "contract": contract,
        "limitations": [
            "TASK-016A diagnoses and freezes rules only; it does not create or select v2 replacements.",
            "Reset candidate availability is a validity gate, not a policy-performance outcome.",
            "The seven v1 failure geometries remain preserved as diagnostic evidence.",
        ],
    }
    digest = hashlib.sha256(
        json.dumps(base, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    return FrozenRepairContract(
        schema_version=REPAIR_SCHEMA_VERSION,
        source_task=TASK_ID,
        diagnosis_verdict=verdict,
        v1_split_id=V1_SPLIT_ID,
        v1_artifact_policy="immutable historical PARTIAL evidence",
        proposed_v2_path=base["proposed_v2_path"],
        proposed_v2_split_id=V2_SPLIT_ID,
        replacement_scenario_ids=FAILED_SCENARIO_IDS,
        replacement_quotas=REPLACEMENT_QUOTAS,
        unaffected_scenario_count=293,
        contract=contract,
        limitations=tuple(base["limitations"]),
        contract_sha256=digest,
    )


def repair_contract_to_artifact(contract: FrozenRepairContract) -> dict[str, object]:
    return {
        "schema_version": contract.schema_version,
        "source_task": contract.source_task,
        "diagnosis_verdict": contract.diagnosis_verdict,
        "v1_split_id": contract.v1_split_id,
        "v1_artifact_policy": contract.v1_artifact_policy,
        "proposed_v2_path": contract.proposed_v2_path,
        "proposed_v2_split_id": contract.proposed_v2_split_id,
        "replacement_scenario_ids": list(contract.replacement_scenario_ids),
        "replacement_quotas": contract.replacement_quotas,
        "unaffected_scenario_count": contract.unaffected_scenario_count,
        "contract": contract.contract,
        "limitations": list(contract.limitations),
        "contract_sha256": contract.contract_sha256,
    }


def strict_load_json(path: Path) -> dict[str, object]:
    try:
        payload = json.loads(
            Path(path).read_text(encoding="utf-8"),
            parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
        )
    except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
        raise CandidateAvailabilityAuditArtifactError(
            f"strict JSON load failed for {path}: {exc}"
        ) from exc
    if not isinstance(payload, dict):
        raise CandidateAvailabilityAuditArtifactError("top-level JSON value must be an object")
    _require_finite_json(payload)
    return payload


def atomic_write_json(path: Path, payload: Mapping[str, object]) -> None:
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise CandidateAvailabilityAuditArtifactError(
            f"immutable artifact path must be absent: {path}"
        )
    _require_finite_json(payload)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        temporary.write_text(
            json.dumps(payload, sort_keys=True, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        os.replace(temporary, path)
    except (OSError, TypeError, ValueError) as exc:
        if temporary.exists():
            temporary.unlink()
        raise CandidateAvailabilityAuditArtifactError(
            f"atomic JSON write failed for {path}: {exc}"
        ) from exc


__all__ = [
    "CandidateAvailabilityAuditArtifactError",
    "CandidateAvailabilityAuditConfigError",
    "CandidateAvailabilityAuditError",
    "CandidateAvailabilityAuditMismatchError",
    "DiagnosisSummary",
    "FrozenRepairContract",
    "RepeatedCaptureComparison",
    "ScenarioDiagnostic",
    "atomic_write_json",
    "build_frozen_repair_contract",
    "compare_repeated_diagnostics",
    "diagnose_candidate_availability",
    "repair_contract_to_artifact",
    "strict_load_json",
    "validate_scenario_diagnostic",
]
