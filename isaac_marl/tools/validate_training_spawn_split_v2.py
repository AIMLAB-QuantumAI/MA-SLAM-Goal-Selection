"""Pure validation and reporting for the TASK-016B superseding spawn split."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
from types import ModuleType


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
TRAINING_DIR = PACKAGE_ROOT / "training"
PACKAGE = "task016b_split_validate"
V1_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_train_val_spawn_split_v1.json"
V2_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_train_val_spawn_split_v2.json"
SUITE_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_spawn_suite_v1.json"
JSON_REPORT = ROOT / "docs" / "research" / "audits" / "TASK-016B_TRAINING_VALIDATION_SPAWN_SPLIT_V2.json"
MARKDOWN_REPORT = ROOT / "docs" / "research" / "audits" / "TASK-016B_TRAINING_VALIDATION_SPAWN_SPLIT_V2.md"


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


def _modules() -> tuple[ModuleType, ModuleType]:
    _namespace(PACKAGE, PACKAGE_ROOT)
    _namespace(f"{PACKAGE}.evaluation", EVALUATION_DIR)
    _namespace(f"{PACKAGE}.training", TRAINING_DIR)
    suite = _load(f"{PACKAGE}.evaluation.spawn_suite", EVALUATION_DIR / "spawn_suite.py")
    _load(f"{PACKAGE}.training.spawn_split", TRAINING_DIR / "spawn_split.py")
    repair = _load(
        f"{PACKAGE}.training.spawn_split_repair", TRAINING_DIR / "spawn_split_repair.py"
    )
    return suite, repair


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _canonical(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()


def _strict(path: Path) -> dict[str, object]:
    payload = json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
    )
    if not isinstance(payload, dict):
        raise RuntimeError(f"JSON root must be an object: {path}")
    return payload


def _atomic_text(path: Path, value: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise RuntimeError(f"immutable report path exists: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        temporary.write_text(value, encoding="utf-8", newline="\n")
        os.replace(temporary, path)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default=str(V2_PATH))
    parser.add_argument("--plan", required=True)
    parser.add_argument("--attempts", required=True)
    parser.add_argument("--repeats", required=True)
    parser.add_argument("--reuse-manifest", required=True)
    parser.add_argument("--json-output", default=str(JSON_REPORT))
    parser.add_argument("--markdown-output", default=str(MARKDOWN_REPORT))
    return parser.parse_args()


def main() -> int:
    args = _args()
    if not sys.dont_write_bytecode or os.environ.get("PYTHONDONTWRITEBYTECODE") != "1":
        raise RuntimeError("TASK-016B validator requires python -B and PYTHONDONTWRITEBYTECODE=1")
    suite_module, repair = _modules()
    split_path = Path(args.split).resolve(strict=True)
    plan_path = Path(args.plan).resolve(strict=True)
    reuse_path = Path(args.reuse_manifest).resolve(strict=True)
    attempts_dir = Path(args.attempts).resolve(strict=True)
    repeats_dir = Path(args.repeats).resolve(strict=True)
    json_output = Path(args.json_output).resolve(strict=False)
    markdown_output = Path(args.markdown_output).resolve(strict=False)
    if json_output.exists() or markdown_output.exists():
        raise RuntimeError("immutable TASK-016B validation report already exists")

    v1 = _strict(V1_PATH)
    v2 = _strict(split_path)
    suite = _strict(SUITE_PATH)
    plan = _strict(plan_path)
    reuse_manifest = _strict(reuse_path)
    if _sha256(V1_PATH) != "6084da5328ac4306fd625a6186d616ee3360c289930bfbafc6a010744370b082":
        raise RuntimeError("v1 file hash mismatch")
    if v1.get("split_sha256") != "8c874244b1bb0db409da863bed53b2cd97725c17dacb47796b761db6036b3025":
        raise RuntimeError("v1 canonical hash mismatch")
    plan_body = dict(plan)
    plan_sha = plan_body.pop("plan_sha256", None)
    if plan_sha != _canonical(plan_body):
        raise RuntimeError("repair plan canonical hash mismatch")
    split_body = dict(v2)
    split_sha = split_body.pop("split_sha256", None)
    if split_sha != _canonical(split_body):
        raise RuntimeError("v2 canonical hash mismatch")
    reuse_body = dict(reuse_manifest)
    reuse_sha = reuse_body.pop("manifest_sha256", None)
    if reuse_sha != _canonical(reuse_body):
        raise RuntimeError("reuse manifest canonical hash mismatch")
    if v2.get("repair_plan", {}).get("file_sha256") != _sha256(plan_path):
        raise RuntimeError("v2 repair-plan file provenance mismatch")
    if v2.get("reused_capture_manifest") != reuse_manifest:
        raise RuntimeError("embedded and standalone reuse manifests differ")

    metadata = suite_module.load_fixed_vendor_map(
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.pgm",
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.yaml",
        cell=0.10,
    )
    accepted = tuple(
        repair.accepted_replacement_from_artifact(item)
        for item in v2["replacement_manifest"]
    )
    registry = repair.RepairedRegistry(
        schema_version=str(v2["schema_version"]),
        split_id=str(v2["split_id"]),
        supersedes_split_id=str(v2["supersedes_split_id"]),
        training_scenarios=tuple(v2["training_scenarios"]),
        validation_scenarios=tuple(v2["validation_scenarios"]),
        accepted_replacements=accepted,
        recomputed_distances=v2["recomputed_distances"],
        split_sha256=str(split_sha),
    )
    reused = tuple(
        repair.reused_capture_from_artifact(item) for item in reuse_manifest["captures"]
    )
    all_v1 = list(v1["training_scenarios"]) + list(v1["validation_scenarios"])
    previous_by_id = {str(item["scenario_id"]): item for item in all_v1}
    reference = plan["reference_capture_contract"]
    planned_reuse = {
        str(item["scenario_id"]): repair.reused_capture_from_artifact(item)
        for item in plan["reused_captures"]
    }
    primary: dict[str, dict[str, object]] = {}
    reuse_rechecks = []
    for item in reused:
        source = (ROOT / item.original_path).resolve(strict=True)
        if _sha256(source) != item.file_sha256 or source.stat().st_size != item.bytes:
            raise RuntimeError(f"reused capture bytes changed: {item.scenario_id}")
        payload = _strict(source)
        checked = repair.validate_capture_reuse(
            previous_by_id[item.scenario_id], payload,
            original_path=item.original_path, file_sha256=item.file_sha256,
            bytes_count=item.bytes, reference=reference,
            expected=planned_reuse[item.scenario_id],
        )
        if checked != item:
            raise RuntimeError(f"reused capture manifest differs from revalidation: {item.scenario_id}")
        primary[item.scenario_id] = payload
        reuse_rechecks.append(item.scenario_id)

    attempt_paths = sorted(attempts_dir.glob("*.json"))
    attempt_payloads = [_strict(path) for path in attempt_paths]
    attempt_by_key = {
        (str(item["target_scenario_id"]), int(item["reserve_rank"])): (item, path)
        for item, path in zip(attempt_payloads, attempt_paths)
    }
    if len(attempt_by_key) != len(attempt_paths):
        raise RuntimeError("duplicate attempt target/rank evidence")
    state = repair.evaluate_attempt_state(
        plan, attempt_payloads, metadata=metadata,
        held_out_scenarios=suite["scenarios"], v1_artifact=v1,
    )
    if not state["complete"] or state["bounded_out"]:
        raise RuntimeError("replayed reserve state did not complete")
    if [item.scenario_id for item in state["accepted_replacements"]] != list(repair.FAILED_SCENARIO_IDS):
        raise RuntimeError("replayed accepted IDs differ")
    for item in accepted:
        payload, path = attempt_by_key[(item.scenario_id, item.reserve_rank)]
        if item.primary_capture_path != path.relative_to(ROOT).as_posix():
            raise RuntimeError(f"fresh capture path mismatch: {item.scenario_id}")
        if item.primary_capture_sha256 != _sha256(path):
            raise RuntimeError(f"fresh capture hash mismatch: {item.scenario_id}")
        payload = dict(payload)
        payload["scenario_sha256"] = payload["candidate_scenario_sha256"]
        primary[item.scenario_id] = payload

    repeat_paths = sorted(repeats_dir.glob("*.json"))
    repeat_payloads = [_strict(path) for path in repeat_paths]
    repeats = {str(item["target_scenario_id"]): item for item in repeat_payloads}
    if len(repeat_paths) != 2 or set(repeats) != set(repair.REPEAT_IDS):
        raise RuntimeError("exact TR102 and VA048 repeats required")
    summary = repair.validate_repaired_split(
        registry, metadata=metadata, v1_artifact=v1,
        held_out_scenarios=suite["scenarios"], primary_captures=primary,
        repeat_captures=repeats, reused_captures=reused,
        held_out_fingerprints=plan["held_out_fingerprints"],
    )
    if not summary.validation_passed:
        raise RuntimeError(f"v2 validation failed: {summary.failures[:20]}")

    all_v2 = list(v2["training_scenarios"]) + list(v2["validation_scenarios"])
    current_by_id = {str(item["scenario_id"]): item for item in all_v2}
    unchanged = [
        scenario_id for scenario_id in current_by_id
        if current_by_id[scenario_id] == previous_by_id[scenario_id]
    ]
    compact_unchanged = all(
        current_by_id[str(item["scenario_id"])] == item
        for item in all_v1 if item["stratum"] == "compact"
    )
    fingerprints = v2["primary_reset_fingerprints"]
    train_ids = {str(item["scenario_id"]) for item in v2["training_scenarios"]}
    validation_ids = {str(item["scenario_id"]) for item in v2["validation_scenarios"]}
    train_fingerprints = {fingerprints[item] for item in train_ids}
    validation_fingerprints = {fingerprints[item] for item in validation_ids}
    report_base = {
        "schema_version": "task016b-training-validation-spawn-split-v2-audit-v1",
        "task_id": "TASK-016B", "status": "PASS",
        "verdict": "REPAIRED_SPLIT_VALIDATED",
        "artifacts": {
            "v2_path": split_path.relative_to(ROOT).as_posix(),
            "v2_file_sha256": _sha256(split_path), "v2_split_sha256": split_sha,
            "plan_path": plan_path.relative_to(ROOT).as_posix(),
            "plan_file_sha256": _sha256(plan_path), "plan_sha256": plan_sha,
            "reuse_manifest_path": reuse_path.relative_to(ROOT).as_posix(),
            "reuse_manifest_file_sha256": _sha256(reuse_path),
            "reuse_manifest_sha256": reuse_sha,
        },
        "v1_reproduction": v2["v1_reproduction"],
        "counts": {
            "training": summary.training_count, "validation": summary.validation_count,
            "replaced": summary.replaced_count, "unchanged": summary.unchanged_count,
            "attempted_runtime_captures": int(v2["generation"]["runtime_attempt_count"]),
            "rejected_candidates": len(v2["rejected_reserve_candidates"]),
            "fresh_accepted_captures": summary.fresh_capture_count,
            "reused_captures": summary.reused_capture_count,
            "repeat_captures": summary.repeat_capture_count,
            "unique_scenario_hashes": summary.unique_scenario_hash_count,
            "unique_primary_fingerprints": summary.unique_primary_fingerprint_count,
        },
        "stratum_counts": v2["stratum_counts"],
        "accepted_replacements": v2["replacement_manifest"],
        "reserve_attempts": v2["reserve_attempts"],
        "rejected_reserve_candidates": v2["rejected_reserve_candidates"],
        "gates": {
            "exact_seven_replacements": summary.replaced_count == 7,
            "exact_293_unchanged_records": len(unchanged) == 293,
            "all_compact_records_unchanged": compact_unchanged,
            "v2_counts_240_60": (summary.training_count, summary.validation_count) == (240, 60),
            "scenario_hashes_unique": summary.unique_scenario_hash_count == 300,
            "primary_fingerprints_unique": summary.unique_primary_fingerprint_count == 300,
            "train_validation_fingerprints_disjoint": not (train_fingerprints & validation_fingerprints),
            "held_out_fingerprints_disjoint": not (set(fingerprints.values()) & set(plan["held_out_fingerprints"])),
            "one_common_reachable_component": len({
                (str(value["reachable_cache"]["tensor_sha256"]), float(value["reachable_cache"]["area_m2"]))
                for value in primary.values()
            }) == 1,
            "all_reuse_sources_revalidated": len(reuse_rechecks) == 293,
            "strict_finite_json": True,
            "validation_summary_passed": summary.validation_passed,
        },
        "runtime_totals": {
            "reserve_environment_constructions": int(v2["generation"]["runtime_attempt_count"]),
            "accepted_replacement_captures": 7,
            "rejected_candidate_captures": len(v2["rejected_reserve_candidates"]),
            "repeat_captures": 2,
            "constructor_internal_resets": int(v2["generation"]["runtime_attempt_count"]) + 2,
            "explicit_resets": 0,
            "get_obs_calls": int(v2["generation"]["runtime_attempt_count"]) + 2,
            "external_steps": 0, "policy_episodes": 0,
            "model_inference": 0, "training": 0,
        },
        "limitations": v2["limitations"],
    }
    if not all(report_base["gates"].values()):
        raise RuntimeError(f"audit gates failed: {report_base['gates']}")
    report = dict(report_base)
    report["audit_canonical_sha256"] = _canonical(report_base)
    repair.atomic_write_json(json_output, report)

    accepted_lines = "\n".join(
        f"| {item['scenario_id']} | {item['split']} | {item['stratum']} | {item['reserve_rank']} | `{item['replacement_scenario_sha256']}` |"
        for item in v2["replacement_manifest"]
    )
    markdown = f"""# TASK-016B Training/Validation Spawn Split V2 Validation

Status: **PASS**  
Verdict: `REPAIRED_SPLIT_VALIDATED`

## Result

`POHANG-SPAWN-TRAIN-VAL-V2` supersedes V1 by replacing exactly seven confirmed
reset-time candidate-starvation geometries. The other 293 scenario records are
byte-equivalent at the JSON-record level, and all compact records are unchanged.

## Counts

- Training / validation: {summary.training_count} / {summary.validation_count}
- Replaced / unchanged: {summary.replaced_count} / {summary.unchanged_count}
- Runtime attempts / rejected: {v2['generation']['runtime_attempt_count']} / {len(v2['rejected_reserve_candidates'])}
- Reused / fresh / repeat captures: 293 / 7 / 2
- Unique scenario hashes / primary fingerprints: 300 / 300

## Accepted replacements

| ID | Split | Stratum | Reserve rank | Replacement hash |
|---|---|---:|---:|---|
{accepted_lines}

## Validation gates

Every recorded gate in the companion JSON passed, including the 1.50 m held-out
minimum, 1.00 m registry minimum, exact stratum quotas, strict 293-capture reuse,
fresh candidate availability for every robot, repeat equality, and fingerprint
disjointness.

## Runtime boundary

Only bounded CUDA reset captures ran. No external step, policy episode, model
inference, evaluation episode, or training ran. No vendor behavior was modified.

## Scientific limitation

This repair validates reset-time geometry and candidate availability only. It does
not establish policy quality or episode-level performance. The original seven
starvation geometries remain preserved in TASK-016/TASK-016A evidence.

Companion JSON canonical SHA-256: `{report['audit_canonical_sha256']}`
"""
    _atomic_text(markdown_output, markdown)
    print(json.dumps({
        "status": "PASS", "verdict": report["verdict"],
        "json_output": json_output.relative_to(ROOT).as_posix(),
        "json_file_sha256": _sha256(json_output),
        "json_canonical_sha256": report["audit_canonical_sha256"],
        "markdown_output": markdown_output.relative_to(ROOT).as_posix(),
        "markdown_file_sha256": _sha256(markdown_output),
        "counts": report["counts"], "runtime_totals": report["runtime_totals"],
    }, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
