"""Pure verifier for persisted TASK-019 physical qualification evidence."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy as np


REQUIRED_ROOT = (
    "asset_contract.json",
    "decision_trace.jsonl",
    "physics_trace.jsonl",
    "summary.json",
    "diagnostic_arrays.npz",
)
REQUIRED_FIGURES = (
    "trajectory_xy.png",
    "coverage_and_known_area.png",
    "goal_distance_and_speed.png",
    "collision_timeline.png",
    "occupancy_frontiers.png",
)


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant: {value}")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)


def _load_jsonl(path: Path) -> list[Any]:
    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise ValueError(f"blank JSONL record at {path}:{line_number}")
        rows.append(json.loads(line, parse_constant=_reject_constant))
    return rows


def _finite_json(value: Any) -> bool:
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return True
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(_finite_json(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and _finite_json(item) for key, item in value.items())
    return False


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_result(result_root: Path, frozen_asset_contract: Path) -> dict[str, Any]:
    root = result_root.resolve(strict=True)
    contract_source = frozen_asset_contract.resolve(strict=True)
    errors: list[str] = []
    for name in REQUIRED_ROOT:
        if not (root / name).is_file():
            errors.append(f"missing root artifact: {name}")
    figure_root = root / "figures"
    for name in (*REQUIRED_FIGURES, "figure_manifest.json"):
        if not (figure_root / name).is_file():
            errors.append(f"missing figure artifact: {name}")
    if errors:
        return {"status": "FAILED", "errors": errors}

    summary = _load_json(root / "summary.json")
    asset_contract = _load_json(root / "asset_contract.json")
    decisions = _load_jsonl(root / "decision_trace.jsonl")
    physics = _load_jsonl(root / "physics_trace.jsonl")
    manifest = _load_json(figure_root / "figure_manifest.json")
    for name, value in (
        ("summary", summary),
        ("asset_contract", asset_contract),
        ("decision_trace", decisions),
        ("physics_trace", physics),
        ("figure_manifest", manifest),
    ):
        if not _finite_json(value):
            errors.append(f"{name} contains a non-finite or unsupported JSON value")

    if summary.get("status") != "PASS":
        errors.append("summary status is not PASS")
    checks = summary.get("checks", {})
    if not isinstance(checks, dict) or not checks or not all(value is True for value in checks.values()):
        errors.append("one or more physical qualification checks did not pass")
    if summary.get("high_level_decisions") != 2 or len(decisions) != 2:
        errors.append("qualification must persist exactly two high-level decisions")
    if not physics:
        errors.append("physics trace is empty")
    if asset_contract.get("status") != "PASS":
        errors.append("copied asset contract is not PASS")
    if _sha256(root / "asset_contract.json") != _sha256(contract_source):
        errors.append("copied asset contract differs from frozen audit")

    arrays = np.load(root / "diagnostic_arrays.npz", allow_pickle=False)
    required_arrays = {
        "trajectory_xy",
        "trajectory_time_s",
        "coverage",
        "known_free_area_m2",
        "known_occupied_area_m2",
        "goal_distance_m",
        "goal_distance_valid",
        "speed_mps",
        "contact_force_norm",
        "occupancy_belief",
        "reachable_mask",
        "frontier_xy",
        "occupancy_origin_xy",
        "occupancy_cell_m",
    }
    if set(arrays.files) != required_arrays:
        errors.append(f"NPZ members differ: {sorted(set(arrays.files) ^ required_arrays)}")
    for name in arrays.files:
        array = arrays[name]
        if array.dtype.kind not in "biuf" or not np.isfinite(array).all():
            errors.append(f"NPZ member {name} is non-numeric or non-finite")

    if manifest.get("raw_values") is not True or manifest.get("smoothing") is not None:
        errors.append("figure manifest does not declare raw unsmoothed values")
    for name in REQUIRED_FIGURES:
        record = manifest.get("figures", {}).get(name, {})
        if record.get("sha256") != _sha256(figure_root / name):
            errors.append(f"figure hash mismatch: {name}")
    for name in REQUIRED_ROOT:
        record = manifest.get("source_artifacts", {}).get(name, {})
        if record.get("sha256") != _sha256(root / name):
            errors.append(f"source trace hash mismatch: {name}")

    counts = summary.get("runtime_counts", {})
    for key in (
        "external_2d_vendor_environments",
        "optimizer_objects",
        "backward_calls",
        "training_updates",
        "checkpoints_loaded",
        "checkpoints_written",
        "root_pose_teleports_after_reset",
    ):
        if counts.get(key) != 0:
            errors.append(f"forbidden runtime count is nonzero: {key}")
    return {
        "schema_version": "task019-isaac3d-verification-v1",
        "status": "PASS" if not errors else "FAILED",
        "errors": errors,
        "decision_records": len(decisions),
        "physics_records": len(physics),
        "figure_count": len(REQUIRED_FIGURES),
        "summary_sha256": _sha256(root / "summary.json"),
        "figure_manifest_sha256": _sha256(figure_root / "figure_manifest.json"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-root", required=True)
    parser.add_argument("--asset-contract-json", required=True)
    args = parser.parse_args()
    result = verify_result(Path(args.result_root), Path(args.asset_contract_json))
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
