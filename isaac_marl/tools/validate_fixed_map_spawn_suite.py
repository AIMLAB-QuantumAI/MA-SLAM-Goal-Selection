"""Pure TASK-014 suite and persisted reset-capture comparator."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "isaac_marl" / "isaac_marl" / "evaluation" / "spawn_suite.py"
VALIDATION_PATH = ROOT / "docs" / "research" / "audits" / "TASK-014_FIXED_MAP_SPAWN_SUITE_VALIDATION.json"
AUDIT_PATH = ROOT / "docs" / "research" / "audits" / "TASK-014_FIXED_MAP_SPAWN_SUITE.md"


def _load_module() -> object:
    spec = importlib.util.spec_from_file_location("task014_pure_validator", MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _strict_json(path: Path) -> dict[str, object]:
    value = json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=lambda item: (_ for _ in ()).throw(ValueError(item)),
    )
    if not isinstance(value, dict):
        raise RuntimeError(f"JSON root must be an object: {path}")
    return value


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _atomic_markdown(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise RuntimeError(f"audit path must be absent: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            if not text.endswith("\n"):
                stream.write("\n")
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", required=True)
    parser.add_argument("--captures", required=True)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if not sys.dont_write_bytecode:
        raise RuntimeError("TASK-014 validator requires python -B")
    if VALIDATION_PATH.exists() or AUDIT_PATH.exists():
        raise RuntimeError("TASK-014 audit artifacts must be absent")
    module = _load_module()
    suite_path = Path(args.suite).resolve(strict=True)
    capture_root = Path(args.captures).resolve(strict=True)
    suite = _strict_json(suite_path)
    capture_paths = sorted(capture_root.glob("*.json"))
    captures = [_strict_json(path) for path in capture_paths]
    failures: list[str] = []
    payload_without_hash = dict(suite)
    stored_suite_hash = payload_without_hash.pop("suite_sha256", None)
    recomputed_suite_hash = hashlib.sha256(
        json.dumps(payload_without_hash, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    if stored_suite_hash != recomputed_suite_hash:
        failures.append("suite SHA-256 does not match canonical content")
    if suite.get("schema_version") != "fixed-map-spawn-suite-v1" or suite.get("suite_id") != "POHANG-SPAWN-EVAL-V1":
        failures.append("suite identity mismatch")
    if suite.get("classification") != "held_out_evaluation" or suite.get("scenario_count") != 16:
        failures.append("suite classification or scenario count mismatch")
    scenarios = suite.get("scenarios", [])
    ids = [item.get("scenario_id") for item in scenarios]
    if ids != ["S00_baseline"] + [f"S{i:02d}" for i in range(1, 16)]:
        failures.append("scenario IDs or ordering mismatch")
    strata = {name: sum(item.get("stratum") == name for item in scenarios) for name in ("baseline","compact","medium","dispersed")}
    if strata != {"baseline":1,"compact":5,"medium":5,"dispersed":5}:
        failures.append(f"stratum counts mismatch: {strata}")
    metadata = module.load_fixed_vendor_map(ROOT / suite["map"]["pgm"], ROOT / suite["map"]["yaml"], cell=0.10)
    static_records = []
    scenario_hashes: set[str] = set()
    for item in scenarios:
        try:
            validated = module.validate_spawn_scenario(metadata, item["spawns"], scenario_id=item["scenario_id"], stratum=item["stratum"])
            if validated.scenario_sha256 != item["scenario_sha256"]:
                failures.append(f"scenario hash mismatch for {item['scenario_id']}")
            if validated.component_mask_sha256 != item["component_mask_sha256"] or validated.component_cell_count != item["component_cell_count"]:
                failures.append(f"component evidence mismatch for {item['scenario_id']}")
            scenario_hashes.add(validated.scenario_sha256)
            static_records.append({"scenario_id":item["scenario_id"],"scenario_sha256":validated.scenario_sha256,"stratum":item["stratum"],"minimum_pairwise_distance":validated.minimum_pairwise_distance,"clearance_per_robot":list(validated.clearance_per_robot),"component_id":validated.component_id,"component_cell_count":validated.component_cell_count,"component_area_m2":validated.component_area_m2,"component_mask_sha256":validated.component_mask_sha256,"static_validation_passed":True})
        except Exception as exc:
            failures.append(f"static validation failed for {item.get('scenario_id')}: {type(exc).__name__}: {exc}")
    if len(scenario_hashes) != 16:
        failures.append("scenario hashes are not unique")
    baseline = next((item for item in scenarios if item.get("scenario_id") == "S00_baseline"), None)
    if baseline is None or set(map(tuple, baseline["spawns"][:3])) != set(module.BASELINE_SPAWNS[:3]) or tuple(baseline["spawns"][3]) != module.BASELINE_SPAWNS[3]:
        failures.append("S00 baseline geometry differs from TASK-013")
    summary, capture_details = module.validate_capture_collection(suite, captures)
    failures.extend(summary.failures)
    validation_passed = not failures
    validation = {
        "schema_version": "task014-spawn-suite-validation-v1",
        "task_id": "TASK-014",
        "suite_id": suite.get("suite_id"),
        "suite_path": suite_path.relative_to(ROOT).as_posix(),
        "suite_file_sha256": _sha256(suite_path),
        "suite_sha256": stored_suite_hash,
        "suite_sha256_recomputed": recomputed_suite_hash,
        "validation_passed": validation_passed,
        "static_map_geometry_validation": {
            "passed": not any(text.startswith("static") or "scenario" in text or "stratum" in text for text in failures),
            "scenario_count": len(scenarios),
            "stratum_counts": strata,
            "unique_scenario_hash_count": len(scenario_hashes),
            "largest_component_id": metadata.largest_component_id,
            "component_cell_count": metadata.largest_component_cell_count,
            "component_area_m2": metadata.largest_component_area_m2,
            "component_mask_sha256": metadata.largest_component_mask_sha256,
            "scenario_records": static_records,
        },
        "real_vendor_reset_validation": {
            "passed": summary.validation_passed,
            "capture_count": len(captures),
            "primary_capture_count": summary.primary_capture_count,
            "repeat_capture_count": summary.repeat_capture_count,
            "capture_files": [{"path":path.relative_to(ROOT).as_posix(),"bytes":path.stat().st_size,"sha256":_sha256(path)} for path in capture_paths],
        },
        "reproducibility": {
            "passed": all(value for _, value in summary.repeated_capture_matches),
            "repeat_results": dict(summary.repeated_capture_matches),
        },
        "cross_scenario_uniqueness": {
            "passed": summary.unique_primary_fingerprint_count == 16,
            "unique_primary_initial_fingerprint_count": summary.unique_primary_fingerprint_count,
        },
        "reachable_component_equality": {
            "passed": len(capture_details["reachable_tensor_sha256_values"]) == 1 and len(capture_details["reachable_cell_count_values"]) == 1 and len(capture_details["reachable_area_m2_values"]) == 1,
            "tensor_sha256": summary.reachable_tensor_sha256,
            "cell_count": summary.reachable_cell_count,
            "area_m2": summary.reachable_area_m2,
        },
        "capture_contract_details": capture_details,
        "failures": failures,
        "unverified_full_episode_behavior": True,
        "limitations": [
            "No external step or full policy episode was executed.",
            "Reset-only uniqueness does not establish exploration performance or assignment-strategy effects.",
            "The suite is one immutable map with held-out deterministic spawn conditions.",
            "The local Isaac Lab Python/CUDA toolchain hosted the vendor direct 2D environment; Isaac Sim and PhysX were not launched.",
        ],
    }
    module.atomic_write_json(VALIDATION_PATH, validation)
    markdown = "\n".join([
        "# TASK-014 Fixed-Map Spawn Suite Validation",
        "",
        f"- Status: `{'PASS' if validation_passed else 'PARTIAL'}`",
        f"- Suite: `{validation['suite_path']}`",
        f"- Scenarios: `{len(scenarios)}` (`1` baseline, `5/5/5` compact/medium/dispersed)",
        f"- Static map/geometry validation: `{'PASS' if validation['static_map_geometry_validation']['passed'] else 'FAIL'}`",
        f"- Real vendor reset-only validation: `{'PASS' if summary.validation_passed else 'FAIL'}` ({len(captures)} fresh processes)",
        f"- Reproducibility: `{'PASS' if validation['reproducibility']['passed'] else 'FAIL'}`",
        f"- Cross-scenario initial-fingerprint uniqueness: `{summary.unique_primary_fingerprint_count}/16`",
        f"- Reachable component equality: `{'PASS' if validation['reachable_component_equality']['passed'] else 'FAIL'}`; `{summary.reachable_cell_count}` cells, `{summary.reachable_area_m2}` m2, `{summary.reachable_tensor_sha256}`",
        "",
        "## Evidence separation",
        "",
        "Static validation covers P2/YAML parsing, conservative resampling, clearance, pairwise separation, canonicalization, and largest-component membership. Real validation covers constructor-only reset, one get_obs capture, snapshot schemas/fingerprints, candidate availability, reachable-cache identity, cleanup, and vendor integrity.",
        "",
        "## Scientific limitation",
        "",
        "Full-episode behavior is unverified. No external step, assignment-policy comparison, model inference, training, statistical test, Isaac Sim, or PhysX execution occurred.",
        "",
        "## Failures",
        "",
        *( ["- None"] if not failures else [f"- {item}" for item in failures] ),
    ])
    _atomic_markdown(AUDIT_PATH, markdown)
    print(json.dumps({"status":"PASS" if validation_passed else "PARTIAL","validation_passed":validation_passed,"scenario_count":len(scenarios),"capture_count":len(captures),"unique_primary_fingerprint_count":summary.unique_primary_fingerprint_count,"repeat_results":dict(summary.repeated_capture_matches),"reachable_tensor_sha256":summary.reachable_tensor_sha256,"reachable_cell_count":summary.reachable_cell_count,"validation_path":VALIDATION_PATH.relative_to(ROOT).as_posix(),"validation_sha256":_sha256(VALIDATION_PATH),"audit_path":AUDIT_PATH.relative_to(ROOT).as_posix(),"audit_sha256":_sha256(AUDIT_PATH),"failure_count":len(failures)},sort_keys=True,allow_nan=False))
    return 0 if validation_passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
