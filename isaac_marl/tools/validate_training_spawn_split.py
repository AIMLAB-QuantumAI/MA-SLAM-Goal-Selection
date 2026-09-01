"""Pure persisted-evidence validator for the TASK-016 fixed-map split."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
TRAINING_DIR = PACKAGE_ROOT / "training"
SUITE_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_spawn_suite_v1.json"
TASK014_RAW = ROOT / "docs" / "research" / "logs" / "raw" / "TASK-014_fixed-map-spawn-suite_20260720-193310+0900"
JSON_OUTPUT = ROOT / "docs" / "research" / "audits" / "TASK-016_TRAINING_VALIDATION_SPAWN_SPLIT.json"
MD_OUTPUT = ROOT / "docs" / "research" / "audits" / "TASK-016_TRAINING_VALIDATION_SPAWN_SPLIT.md"
PACKAGE = "task016_split_validate"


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
    split = _load(f"{PACKAGE}.training.spawn_split", TRAINING_DIR / "spawn_split.py")
    return suite, split


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _strict(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True)
    parser.add_argument("--captures", required=True)
    return parser.parse_args()


def main() -> int:
    args = _args()
    if not sys.dont_write_bytecode:
        raise RuntimeError("validator requires python -B")
    if JSON_OUTPUT.exists() or MD_OUTPUT.exists():
        raise RuntimeError("TASK-016 audit artifacts must be absent before the one validator run")
    split_path = Path(args.split).resolve(strict=True)
    capture_root = Path(args.captures).resolve(strict=True)
    split_payload = _strict(split_path)
    suite_payload = _strict(SUITE_PATH)
    captures = [_strict(path) for path in sorted(capture_root.glob("*.json"))]
    suite_module, split_module = _modules()
    registry = split_module.registry_from_artifact(split_payload)
    failures: list[str] = []
    try:
        split_module.validate_training_validation_split(registry, suite_payload["scenarios"])
    except split_module.TrainingSpawnSplitError as exc:
        failures.append(f"static split validation: {exc}")
    metadata = suite_module.load_fixed_vendor_map(
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.pgm",
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.yaml",
        cell=0.10,
    )
    for scenario in tuple(registry.training_scenarios) + tuple(registry.validation_scenarios):
        try:
            protected = suite_module.validate_spawn_scenario(metadata, scenario.spawns, scenario_id=scenario.scenario_id, stratum=scenario.stratum)
            if protected.scenario_sha256 != scenario.scenario_sha256:
                failures.append(f"{scenario.scenario_id}: protected TASK-014 hash mismatch")
        except suite_module.SpawnSuiteError as exc:
            failures.append(f"{scenario.scenario_id}: protected static validation: {exc}")
    held_fingerprints = [
        str(_strict(TASK014_RAW / f"{item['scenario_id']}.json")["initial_decision_fingerprint"])
        for item in suite_payload["scenarios"]
    ]
    reset_summary = split_module.validate_reset_capture_collection(registry, captures, held_fingerprints)
    failures.extend(reset_summary.failures)
    all_scenarios = tuple(registry.training_scenarios) + tuple(registry.validation_scenarios)
    repeat_results = {
        scenario_id: split_module.compare_training_reset_captures(
            next(item for item in captures if item["capture_id"] == scenario_id),
            next(item for item in captures if item["capture_id"] == f"{scenario_id}_repeat"),
        )
        for scenario_id in ("TR000", "VA000")
        if any(item.get("capture_id") == scenario_id for item in captures)
        and any(item.get("capture_id") == f"{scenario_id}_repeat" for item in captures)
    }
    report = {
        "schema_version": "task016-training-validation-spawn-split-validation-v1",
        "task_id": "TASK-016",
        "status": "PASS" if not failures else "PARTIAL",
        "split_path": split_path.relative_to(ROOT).as_posix(),
        "split_file_sha256": _sha256(split_path),
        "split_sha256": registry.split_sha256,
        "held_out_suite_file_sha256": _sha256(SUITE_PATH),
        "held_out_suite_sha256": suite_payload["suite_sha256"],
        "static_geometry_valid": not any("static" in item or "protected" in item for item in failures),
        "held_out_leakage_exclusion_valid": reset_summary.held_out_leakage_exclusion_valid,
        "train_validation_separation_valid": reset_summary.train_validation_separation_valid,
        "real_reset_valid": reset_summary.real_reset_valid,
        "reset_reproducible": reset_summary.reset_reproducible,
        "training_count": len(registry.training_scenarios),
        "validation_count": len(registry.validation_scenarios),
        "primary_capture_count": reset_summary.primary_capture_count,
        "capture_file_count": len(captures),
        "unique_primary_fingerprint_count": reset_summary.unique_primary_fingerprint_count,
        "minimum_held_out_distance_m": min(item.minimum_distance_to_held_out_m for item in all_scenarios),
        "minimum_registry_distance_m": min(item.minimum_distance_to_other_registry_scenario_m for item in all_scenarios),
        "candidate_slot_distribution": reset_summary.candidate_slot_distribution,
        "candidate_valid_edge_distribution": reset_summary.candidate_valid_edge_distribution,
        "repeat_comparisons": repeat_results,
        "reachable_tensor_sha256_values": sorted({item["reachable_cache"]["tensor_sha256"] for item in captures}),
        "reachable_area_m2_values": sorted({float(item["reachable_cache"]["area_m2"]) for item in captures}),
        "failures": failures,
        "unverified": [
            "No learned policy was trained or evaluated.",
            "No policy generalization or performance inference follows from reset candidate counts.",
            "The registry varies spawn geometry on one fixed map only.",
        ],
    }
    split_module.atomic_write_json(JSON_OUTPUT, report)
    markdown = "\n".join((
        "# TASK-016 Training/Validation Spawn Split Validation",
        "",
        f"Status: **{report['status']}**",
        "",
        "## Static geometry validity",
        "",
        f"- Protected TASK-014 geometry validation: `{report['static_geometry_valid']}`",
        f"- Training/model-selection counts: `{report['training_count']}` / `{report['validation_count']}`",
        f"- Minimum held-out distance: `{report['minimum_held_out_distance_m']:.12f} m` (required `1.50 m`)",
        f"- Minimum registry distance: `{report['minimum_registry_distance_m']:.12f} m` (required `1.00 m`)",
        "",
        "## Held-out leakage and split separation",
        "",
        f"- Held-out hash/fingerprint exclusion: `{report['held_out_leakage_exclusion_valid']}`",
        f"- Training/validation hash and fingerprint separation: `{report['train_validation_separation_valid']}`",
        "",
        "## Real reset-only validity",
        "",
        f"- Primary captures: `{report['primary_capture_count']}`; all capture files: `{report['capture_file_count']}`",
        f"- Unique primary fingerprints: `{report['unique_primary_fingerprint_count']}`",
        f"- Real reset contract: `{report['real_reset_valid']}`",
        f"- TR000/VA000 repeat reproducibility: `{report['reset_reproducible']}`",
        f"- Candidate-slot distribution: `{json.dumps(report['candidate_slot_distribution'], sort_keys=True)}`",
        f"- Candidate-valid-edge distribution: `{json.dumps(report['candidate_valid_edge_distribution'], sort_keys=True)}`",
        "",
        "## Limitations",
        "",
        "- This validates fixed-map spawn geometry and reset-only observations, not learned-policy behavior.",
        "- Candidate availability is descriptive runtime evidence, not a performance metric.",
        "- The final POHANG-SPAWN-EVAL-V1 suite remains held out.",
        "",
        "## Failures",
        "",
        *(f"- {item}" for item in failures),
        "" if failures else "- None.",
    )) + "\n"
    MD_OUTPUT.write_text(markdown, encoding="utf-8", newline="\n")
    print(json.dumps({"status": report["status"], "validation_json": JSON_OUTPUT.relative_to(ROOT).as_posix(), "validation_md": MD_OUTPUT.relative_to(ROOT).as_posix(), "validation_json_sha256": _sha256(JSON_OUTPUT), "validation_md_sha256": _sha256(MD_OUTPUT), "failures": len(failures)}, sort_keys=True, allow_nan=False))
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
