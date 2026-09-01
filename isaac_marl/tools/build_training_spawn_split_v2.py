"""Plan, advance, and finalize the deterministic TASK-016B split repair."""

from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import ModuleType


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
TRAINING_DIR = PACKAGE_ROOT / "training"
PACKAGE = "task016b_split_build"
V1_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_train_val_spawn_split_v1.json"
V2_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_train_val_spawn_split_v2.json"
SUITE_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_spawn_suite_v1.json"
TASK014_RAW = ROOT / "docs" / "research" / "logs" / "raw" / "TASK-014_fixed-map-spawn-suite_20260720-193310+0900"
TASK016_RAW = ROOT / "docs" / "research" / "logs" / "raw" / "TASK-016_training-validation-spawn-split_20260720-230729+0900" / "captures"
DIAGNOSIS = ROOT / "docs" / "research" / "audits" / "TASK-016A_CANDIDATE_AVAILABILITY_DIAGNOSIS.json"
REPAIR_CONTRACT = ROOT / "docs" / "research" / "audits" / "TASK-016A_SPLIT_REPAIR_CONTRACT.json"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _modules() -> tuple[ModuleType, ModuleType, ModuleType]:
    _namespace(PACKAGE, PACKAGE_ROOT)
    _namespace(f"{PACKAGE}.evaluation", EVALUATION_DIR)
    _namespace(f"{PACKAGE}.training", TRAINING_DIR)
    suite = _load(f"{PACKAGE}.evaluation.spawn_suite", EVALUATION_DIR / "spawn_suite.py")
    split = _load(f"{PACKAGE}.training.spawn_split", TRAINING_DIR / "spawn_split.py")
    repair = _load(f"{PACKAGE}.training.spawn_split_repair", TRAINING_DIR / "spawn_split_repair.py")
    return suite, split, repair


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _strict(path: Path) -> dict[str, object]:
    return json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
    )


def _canonical(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()


def _plain(value: object) -> object:
    if value is None or type(value) in (bool, int, float, str):
        return value
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if hasattr(value, "__dataclass_fields__"):
        return {name: _plain(getattr(value, name)) for name in value.__dataclass_fields__}
    raise TypeError(type(value).__name__)


def _metadata(suite: ModuleType):
    return suite.load_fixed_vendor_map(
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.pgm",
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.yaml",
        cell=0.10,
    )


def _held_fingerprints(suite_payload: dict[str, object]) -> list[str]:
    return [
        str(_strict(TASK014_RAW / f"{item['scenario_id']}.json")["initial_decision_fingerprint"])
        for item in suite_payload["scenarios"]
    ]


def _load_attempts(path: Path) -> list[dict[str, object]]:
    return [_strict(item) for item in sorted(path.glob("*.json"))] if path.exists() else []


def _validate_plan_hash(plan: dict[str, object]) -> None:
    value = dict(plan)
    declared = value.pop("plan_sha256", None)
    if declared != _canonical(value):
        raise RuntimeError("repair plan canonical SHA-256 mismatch")


def _build_plan(args: argparse.Namespace, suite_module: ModuleType, repair_module: ModuleType) -> int:
    output = Path(args.output).resolve(strict=False)
    if output.exists():
        raise RuntimeError(f"immutable repair plan exists: {output}")
    if _sha256(V1_PATH) != "6084da5328ac4306fd625a6186d616ee3360c289930bfbafc6a010744370b082":
        raise RuntimeError("v1 file hash mismatch")
    if _sha256(DIAGNOSIS) != "365e010ab7131752aa647ce1fe3c82e45f6cf768d0761e146c4b23671ec385a8":
        raise RuntimeError("TASK-016A diagnosis hash mismatch")
    if _sha256(REPAIR_CONTRACT) != "ac79da6af1fef4401ce9e91cc788188f7225d71b2d1d982ff4af6d9f06a4a8a3":
        raise RuntimeError("TASK-016A repair-contract hash mismatch")
    v1 = _strict(V1_PATH)
    suite = _strict(SUITE_PATH)
    diagnosis = _strict(DIAGNOSIS)
    contract = _strict(REPAIR_CONTRACT)
    metadata = _metadata(suite_module)
    reproduction, reserve = repair_module.reconstruct_v1_and_reserve_order(
        metadata, suite["scenarios"], v1
    )
    held_fingerprints = _held_fingerprints(suite)
    all_scenarios = list(v1["training_scenarios"]) + list(v1["validation_scenarios"])
    scenario_by_id = {str(item["scenario_id"]): item for item in all_scenarios}
    reference_payload = _strict(TASK016_RAW / "TR000.json")
    reference = repair_module.capture_reference(reference_payload)
    reused = []
    for scenario in all_scenarios:
        scenario_id = str(scenario["scenario_id"])
        if scenario_id in repair_module.FAILED_SCENARIO_IDS:
            continue
        path = TASK016_RAW / f"{scenario_id}.json"
        capture = _strict(path)
        evidence = repair_module.validate_capture_reuse(
            scenario,
            capture,
            original_path=path.relative_to(ROOT).as_posix(),
            file_sha256=_sha256(path),
            bytes_count=path.stat().st_size,
            reference=reference,
        )
        reused.append(evidence)
    if len(reused) != 293:
        raise RuntimeError("strict v1 capture reuse count is not 293")
    reserve_artifact = {
        name: [_plain(item) for item in reserve[name]] for name in repair_module.task016.STRATA
    }
    base = {
        "schema_version": repair_module.PLAN_SCHEMA_VERSION,
        "task_id": "TASK-016B",
        "configuration": _plain(repair_module.RepairConfiguration()),
        "v1": {
            "path": V1_PATH.relative_to(ROOT).as_posix(),
            "file_sha256": _sha256(V1_PATH),
            "split_sha256": v1["split_sha256"],
            "split_id": v1["split_id"],
        },
        "task016a": {
            "diagnosis_path": DIAGNOSIS.relative_to(ROOT).as_posix(),
            "diagnosis_file_sha256": _sha256(DIAGNOSIS),
            "diagnosis_canonical_sha256": diagnosis["diagnosis_canonical_sha256"],
            "verdict": diagnosis["verdict"],
            "repair_contract_path": REPAIR_CONTRACT.relative_to(ROOT).as_posix(),
            "repair_contract_file_sha256": _sha256(REPAIR_CONTRACT),
            "repair_contract_canonical_sha256": contract["contract_sha256"],
        },
        "map": v1["map"],
        "cell": v1["cell"],
        "robot_types": v1["robot_types"],
        "headings": list(repair_module.task014.HEADINGS),
        "held_out_suite": {
            "path": SUITE_PATH.relative_to(ROOT).as_posix(),
            "file_sha256": _sha256(SUITE_PATH),
            "suite_sha256": suite["suite_sha256"],
            "scenario_hashes": [item["scenario_sha256"] for item in suite["scenarios"]],
        },
        "held_out_fingerprints": held_fingerprints,
        "target_contract": {
            key: {"split": value[0], "stratum": value[1], "original": scenario_by_id[key]}
            for key, value in repair_module.TARGET_CONTRACT.items()
        },
        "v1_reproduction": reproduction,
        "reserve_order": reserve_artifact,
        "reference_capture_contract": reference,
        "reused_captures": [_plain(item) for item in reused],
        "selection_contract": {
            "target_order": list(repair_module.FAILED_SCENARIO_IDS),
            "candidate_availability_is_eligibility_only": True,
            "policy_outcome_inputs": [],
            "threshold_relaxation_allowed": False,
            "maximum_fresh_attempts": 128,
        },
        "limitations": [
            "The immutable plan contains geometry and provenance only; it contains no runtime outcome.",
            "Candidate availability may accept or reject a fixed-order reserve item but never changes reserve ordering.",
            "The original seven starvation geometries remain in TASK-016/TASK-016A evidence.",
        ],
    }
    plan = dict(base)
    plan["plan_sha256"] = _canonical(base)
    repair_module.atomic_write_json(output, plan)
    print(json.dumps({
        "status": "PASS",
        "output": output.relative_to(ROOT).as_posix(),
        "bytes": output.stat().st_size,
        "file_sha256": _sha256(output),
        "plan_sha256": plan["plan_sha256"],
        "v1_reproduction": reproduction,
        "reused_capture_count": len(reused),
    }, sort_keys=True, allow_nan=False))
    return 0


def _next(args: argparse.Namespace, suite_module: ModuleType, repair_module: ModuleType) -> int:
    plan = _strict(Path(args.plan).resolve(strict=True))
    _validate_plan_hash(plan)
    v1 = _strict(V1_PATH)
    suite = _strict(SUITE_PATH)
    state = repair_module.evaluate_attempt_state(
        plan,
        _load_attempts(Path(args.attempts).resolve(strict=False)),
        metadata=_metadata(suite_module),
        held_out_scenarios=suite["scenarios"],
        v1_artifact=v1,
    )
    print(json.dumps(_plain(state), sort_keys=True, allow_nan=False))
    return 2 if state["bounded_out"] else 0


def _finalize(args: argparse.Namespace, suite_module: ModuleType, repair_module: ModuleType) -> int:
    output = Path(args.output).resolve(strict=False)
    reuse_output = Path(args.reuse_output).resolve(strict=False)
    if output.exists() or reuse_output.exists():
        raise RuntimeError("immutable v2 or reuse-manifest output already exists")
    plan_path = Path(args.plan).resolve(strict=True)
    plan = _strict(plan_path)
    _validate_plan_hash(plan)
    v1 = _strict(V1_PATH)
    suite = _strict(SUITE_PATH)
    metadata = _metadata(suite_module)
    attempt_paths = sorted(Path(args.attempts).resolve(strict=True).glob("*.json"))
    attempts_payload = [_strict(path) for path in attempt_paths]
    state = repair_module.evaluate_attempt_state(
        plan,
        attempts_payload,
        metadata=metadata,
        held_out_scenarios=suite["scenarios"],
        v1_artifact=v1,
    )
    if not state["complete"] or state["bounded_out"]:
        raise RuntimeError("seven replacements have not been accepted")
    attempt_by_key = {
        (str(item["target_scenario_id"]), int(item["reserve_rank"])): (item, path)
        for item, path in zip(attempts_payload, attempt_paths)
    }
    accepted = tuple(
        replace(
            item,
            primary_capture_path=attempt_by_key[(item.scenario_id, item.reserve_rank)][1]
            .relative_to(ROOT).as_posix(),
            primary_capture_sha256=_sha256(
                attempt_by_key[(item.scenario_id, item.reserve_rank)][1]
            ),
        )
        for item in state["accepted_replacements"]
    )
    repaired = repair_module.apply_accepted_replacements(
        v1,
        accepted,
        metadata=metadata,
        held_out_scenarios=suite["scenarios"],
    )
    all_v1 = list(v1["training_scenarios"]) + list(v1["validation_scenarios"])
    reference = plan["reference_capture_contract"]
    planned_reuse = {
        str(item["scenario_id"]): repair_module.reused_capture_from_artifact(item)
        for item in plan["reused_captures"]
    }
    reused = []
    primary: dict[str, Mapping[str, object]] = {}
    for scenario in all_v1:
        scenario_id = str(scenario["scenario_id"])
        if scenario_id in repair_module.FAILED_SCENARIO_IDS:
            continue
        path = TASK016_RAW / f"{scenario_id}.json"
        capture = _strict(path)
        reused.append(repair_module.validate_capture_reuse(
            scenario,
            capture,
            original_path=path.relative_to(ROOT).as_posix(),
            file_sha256=_sha256(path),
            bytes_count=path.stat().st_size,
            reference=reference,
            expected=planned_reuse[scenario_id],
        ))
        primary[scenario_id] = capture
    fresh_manifest = []
    for accepted_item in accepted:
        payload, path = attempt_by_key[(accepted_item.scenario_id, accepted_item.reserve_rank)]
        payload = dict(payload)
        payload["scenario_sha256"] = payload["candidate_scenario_sha256"]
        primary[accepted_item.scenario_id] = payload
        fresh_manifest.append({
            "scenario_id": accepted_item.scenario_id,
            "reserve_rank": accepted_item.reserve_rank,
            "path": path.relative_to(ROOT).as_posix(),
            "file_sha256": _sha256(path),
            "bytes": path.stat().st_size,
            "initial_decision_fingerprint": payload["initial_decision_fingerprint"],
            "field_fingerprints": payload["field_fingerprints"],
            "candidate_slot_count": payload["candidate_slot_count"],
            "candidate_valid_edge_count": payload["candidate_valid_edge_count"],
            "valid_candidate_count_per_robot": payload["valid_candidate_count_per_robot"],
            "reachable_cache": payload["reachable_cache"],
            "all_gates_passed": True,
        })
    repeat_paths = sorted(Path(args.repeats).resolve(strict=True).glob("*.json"))
    repeat_payloads = [_strict(path) for path in repeat_paths]
    repeat_by_target = {str(item["target_scenario_id"]): item for item in repeat_payloads}
    if set(repeat_by_target) != set(repair_module.REPEAT_IDS) or len(repeat_paths) != 2:
        raise RuntimeError("exact TR102/VA048 repeat capture set required")
    repeat_manifest = []
    for target_id in repair_module.REPEAT_IDS:
        primary_payload = primary[target_id]
        repeat_payload = repeat_by_target[target_id]
        checks = repair_module._repeat_checks(primary_payload, repeat_payload)
        if not all(checks.values()):
            raise RuntimeError(f"{target_id} repeat mismatch: {checks}")
        path = next(path for path, payload in zip(repeat_paths, repeat_payloads) if payload["target_scenario_id"] == target_id)
        repeat_manifest.append({
            "scenario_id": target_id,
            "path": path.relative_to(ROOT).as_posix(),
            "file_sha256": _sha256(path),
            "bytes": path.stat().st_size,
            "checks": checks,
            "reproducible": True,
        })
    summary = repair_module.validate_repaired_split(
        repaired,
        metadata=metadata,
        v1_artifact=v1,
        held_out_scenarios=suite["scenarios"],
        primary_captures=primary,
        repeat_captures=repeat_by_target,
        reused_captures=reused,
        held_out_fingerprints=plan["held_out_fingerprints"],
    )
    if not summary.validation_passed:
        raise RuntimeError(f"v2 validation failed: {summary.failures[:20]}")
    reuse_base = {
        "schema_version": repair_module.REUSE_SCHEMA_VERSION,
        "task_id": "TASK-016B",
        "source_v1_file_sha256": _sha256(V1_PATH),
        "capture_count": len(reused),
        "captures": [_plain(item) for item in reused],
    }
    reuse_manifest = dict(reuse_base)
    reuse_manifest["manifest_sha256"] = _canonical(reuse_base)
    attempts_artifact = [_plain(item) for item in state["attempts"]]
    rejected = [item for item in attempts_artifact if not item["accepted"]]
    base = {
        "schema_version": repair_module.SCHEMA_VERSION,
        "split_id": repair_module.SPLIT_ID,
        "supersedes_split_id": repair_module.SUPERSEDES_SPLIT_ID,
        "v1_provenance": plan["v1"],
        "task016a_provenance": plan["task016a"],
        "repair_plan": {
            "path": plan_path.relative_to(ROOT).as_posix(),
            "file_sha256": _sha256(plan_path),
            "plan_sha256": plan["plan_sha256"],
        },
        "map": v1["map"],
        "cell": v1["cell"],
        "robot_types": v1["robot_types"],
        "heading_policy": v1["heading_policy"],
        "generation": {
            "generator_seed": 2026072016,
            "candidate_pool_per_stratum": 4000,
            "total_candidate_pool": 12000,
            "held_out_minimum_m": 1.50,
            "registry_minimum_m": 1.00,
            "maximum_fresh_attempts": 128,
            "runtime_attempt_count": state["runtime_attempt_count"],
            "reserve_order": "immutable continued normalized TASK-014 descriptor farthest-point order",
            "outcome_inputs_used": [],
        },
        "v1_reproduction": plan["v1_reproduction"],
        "training_count": len(repaired.training_scenarios),
        "validation_count": len(repaired.validation_scenarios),
        "stratum_counts": {
            "training": {name: sum(item["stratum"] == name for item in repaired.training_scenarios) for name in repair_module.task016.STRATA},
            "model_selection_validation": {name: sum(item["stratum"] == name for item in repaired.validation_scenarios) for name in repair_module.task016.STRATA},
        },
        "training_scenarios": _plain(repaired.training_scenarios),
        "validation_scenarios": _plain(repaired.validation_scenarios),
        "replacement_manifest": [_plain(item) for item in accepted],
        "reserve_attempts": attempts_artifact,
        "rejected_reserve_candidates": rejected,
        "reused_capture_manifest": reuse_manifest,
        "fresh_capture_manifest": fresh_manifest,
        "repeat_capture_manifest": repeat_manifest,
        "recomputed_distances": _plain(repaired.recomputed_distances),
        "primary_reset_fingerprints": {key: value["initial_decision_fingerprint"] for key, value in sorted(primary.items())},
        "limitations": [
            "V2 repairs reset-time candidate feasibility only; it does not measure policy performance.",
            "The registry varies initial spawn geometry on one immutable fixed map.",
            "The seven original starvation geometries remain preserved in TASK-016/TASK-016A evidence.",
            "No policy episode, model inference, external step, or training was run.",
        ],
    }
    split_sha = _canonical(base)
    artifact = dict(base)
    artifact["split_sha256"] = split_sha
    final_registry = replace(repaired, split_sha256=split_sha)
    final_summary = repair_module.validate_repaired_split(
        final_registry,
        metadata=metadata,
        v1_artifact=v1,
        held_out_scenarios=suite["scenarios"],
        primary_captures=primary,
        repeat_captures=repeat_by_target,
        reused_captures=reused,
        held_out_fingerprints=plan["held_out_fingerprints"],
    )
    if not final_summary.validation_passed:
        raise RuntimeError(f"final v2 validation failed: {final_summary.failures[:20]}")
    repair_module.atomic_write_json(reuse_output, reuse_manifest)
    repair_module.atomic_write_json(output, artifact)
    print(json.dumps({
        "status": "PASS",
        "output": output.relative_to(ROOT).as_posix(),
        "file_sha256": _sha256(output),
        "bytes": output.stat().st_size,
        "split_sha256": split_sha,
        "replacement_count": len(accepted),
        "unchanged_count": final_summary.unchanged_count,
        "runtime_attempt_count": state["runtime_attempt_count"],
        "rejected_count": len(rejected),
        "reuse_manifest": reuse_output.relative_to(ROOT).as_posix(),
        "reuse_manifest_sha256": _sha256(reuse_output),
    }, sort_keys=True, allow_nan=False))
    return 0


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="mode", required=True)
    plan = sub.add_parser("plan")
    plan.add_argument("--output", required=True)
    next_parser = sub.add_parser("next")
    next_parser.add_argument("--plan", required=True)
    next_parser.add_argument("--attempts", required=True)
    final = sub.add_parser("finalize")
    final.add_argument("--plan", required=True)
    final.add_argument("--attempts", required=True)
    final.add_argument("--repeats", required=True)
    final.add_argument("--reuse-output", required=True)
    final.add_argument("--output", default=str(V2_PATH))
    return parser.parse_args()


def main() -> int:
    if not sys.dont_write_bytecode or os.environ.get("PYTHONDONTWRITEBYTECODE") != "1":
        raise RuntimeError("TASK-016B build requires python -B and PYTHONDONTWRITEBYTECODE=1")
    args = _args()
    suite, _, repair = _modules()
    if args.mode == "plan":
        return _build_plan(args, suite, repair)
    if args.mode == "next":
        return _next(args, suite, repair)
    return _finalize(args, suite, repair)


if __name__ == "__main__":
    raise SystemExit(main())
