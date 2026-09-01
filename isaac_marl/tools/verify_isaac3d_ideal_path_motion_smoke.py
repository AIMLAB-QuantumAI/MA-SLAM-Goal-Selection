"""Independently verify one persisted TERRA-078 ideal-path motion smoke result."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any


def _load_json(path: Path) -> Any:
    def reject(value: str) -> None:
        raise ValueError(f"non-finite JSON constant {value}")
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=reject)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(result_root: Path) -> dict[str, Any]:
    expected_files = {
        "asset_contract.json", "inference_map_before.png", "manifest.json", "summary.json"
    }
    actual_files = {path.name for path in result_root.iterdir() if path.is_file()}
    summary = _load_json(result_root / "summary.json")
    manifest = _load_json(result_root / "manifest.json")
    errors: list[str] = []
    if actual_files != expected_files:
        errors.append("artifact set mismatch")
    if summary.get("schema_version") != "terra078-ideal-path-motion-smoke-v1":
        errors.append("summary schema mismatch")
    if manifest.get("schema_version") != "terra078-ideal-path-motion-smoke-manifest-v1":
        errors.append("manifest schema mismatch")
    if summary.get("status") != "PASS" or not summary.get("checks") or not all(
        summary["checks"].values()
    ):
        errors.append("runner checks are not all PASS")
    artifacts = manifest.get("artifacts", {})
    if set(artifacts) != expected_files - {"manifest.json"}:
        errors.append("manifest artifact set mismatch")
    for name, record in artifacts.items():
        path = result_root / name
        if (
            not path.is_file()
            or path.stat().st_size != record.get("bytes")
            or _sha256(path) != record.get("sha256")
        ):
            errors.append(f"artifact hash mismatch: {name}")
    motion = summary.get("motion_model", {})
    speed = float(motion.get("speed_mps", math.nan))
    if (
        motion.get("name") != "ideal_bfs_path_speed"
        or not math.isfinite(speed) or speed <= 0.0
        or motion.get("wheel_pd_control") is not False
        or motion.get("wall_collisions") != "ignored"
        or motion.get("robot_collisions") != "ignored"
        or motion.get("navigation_root_pose_writes") is not True
    ):
        errors.append("motion contract mismatch")
    try:
        lengths = [float(value) for value in summary["path_length_m"]]
        travelled = [float(value) for value in summary["path_distance_travelled_m"]]
        times = [float(value) for value in summary["path_travel_time_s"]]
        target_error = [float(value) for value in summary["target_error_m"]]
        duration = float(summary["option_duration_s"])
    except (KeyError, TypeError, ValueError):
        errors.append("motion telemetry malformed")
        lengths, travelled, times, target_error, duration = [], [], [], [], math.nan
    if not all(len(values) == 4 for values in (lengths, travelled, times, target_error)):
        errors.append("motion telemetry robot count mismatch")
    elif (
        any(not math.isclose(a, b, abs_tol=1e-8) for a, b in zip(lengths, travelled))
        or any(not math.isclose(distance, speed * time_s, abs_tol=1e-8)
               for distance, time_s in zip(travelled, times))
        or not math.isclose(duration, max(times), abs_tol=1e-8)
        or max(target_error) > 1e-5
    ):
        errors.append("constant-speed/path/pose telemetry mismatch")
    if (
        summary.get("physics_steps_before_navigation")
        != summary.get("physics_steps_after_navigation")
        or summary.get("ideal_navigation_pose_writes") != 4
    ):
        errors.append("navigation execution count mismatch")
    return {
        "schema_version": "terra078-ideal-path-motion-smoke-verification-v1",
        "status": "PASS" if not errors else "FAILED", "errors": errors,
        "run_id": summary.get("run_id"), "scenario_id": summary.get("scenario_id"),
        "speed_mps": speed, "option_duration_s": duration,
        "coverage_before": summary.get("coverage_before"),
        "coverage_after": summary.get("coverage_after"),
        "summary_sha256": _sha256(result_root / "summary.json"),
        "map_sha256": _sha256(result_root / "inference_map_before.png"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-root", required=True)
    args = parser.parse_args(argv)
    result = verify(Path(args.result_root).resolve(strict=True))
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
