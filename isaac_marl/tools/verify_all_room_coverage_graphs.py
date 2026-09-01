"""Independently verify TERRA-086 graph data, sources and PNG artifacts."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result-root", required=True)
    args = parser.parse_args(argv)
    root = Path(args.result_root).resolve(strict=True)
    summary = _json(root / "summary.json")
    manifest = _json(root / "manifest.json")
    errors: list[str] = []
    if summary.get("schema_version") != "terra086-all-room-coverage-graphs-v1":
        errors.append("summary schema mismatch")
    if manifest.get("schema_version") != "terra086-all-room-coverage-graphs-manifest-v1":
        errors.append("manifest schema mismatch")
    for record in summary.get("sources", {}).values():
        path = Path(record.get("path", ""))
        if not path.is_file() or path.stat().st_size != record.get("bytes") or _sha256(path) != record.get("sha256"):
            errors.append(f"source mismatch: {path}")
    for name, record in manifest.get("artifacts", {}).items():
        path = root / name
        if not path.is_file() or path.stat().st_size != record.get("bytes") or _sha256(path) != record.get("sha256"):
            errors.append(f"manifest mismatch: {name}")
    data = summary.get("data", {})
    counts = [int(value) for value in data.get("room_cell_counts", [])]
    areas = [float(value) for value in data.get("room_areas_m2", [])]
    global_weights = [float(value) for value in data.get("global_reward_weights", [])]
    balanced = [float(value) for value in data.get("balanced_reward_weights", [])]
    global_counter = [float(value) for value in data.get("counterexample_global_coverage", [])]
    room_counter = [float(value) for value in data.get("counterexample_min_room_coverage", [])]
    if len(counts) != 8 or sum(counts) != 22268 or any(value <= 0 for value in counts):
        errors.append("room denominator mismatch")
    if len(areas) != 8 or any(not math.isclose(area, count * 0.01, abs_tol=1e-12) for area, count in zip(areas, counts)):
        errors.append("room area mismatch")
    if len(global_weights) != 8 or not math.isclose(sum(global_weights), 1.0, abs_tol=1e-12):
        errors.append("global reward weights mismatch")
    if len(balanced) != 8 or any(not math.isclose(value, 0.125, abs_tol=1e-12) for value in balanced):
        errors.append("balanced reward weights mismatch")
    if len(global_counter) != 8 or len(room_counter) != 8 or any(value < 0.99 for value in global_counter) or any(value >= 0.99 for value in room_counter):
        errors.append("masking counterexample does not separate global and room gates")
    coverage = [float(value) for value in data.get("historical_global_coverage", [])]
    if len(coverage) != 13 or not math.isclose(coverage[0], 0.5183222561523262, abs_tol=1e-12) or not math.isclose(coverage[-1], 0.9201993892581283, abs_tol=1e-12):
        errors.append("historical replay coverage mismatch")
    frame_displacement = data.get("frame_displacement_m", [])
    if len(frame_displacement) != 604 or any(len(row) != 4 for row in frame_displacement):
        errors.append("frame displacement shape mismatch")
    computed_max = max(float(value) for row in frame_displacement for value in row)
    if not math.isclose(computed_max, float(data.get("max_frame_displacement_m", math.nan)), abs_tol=1e-12) or computed_max > 0.14:
        errors.append("frame displacement gate mismatch")
    try:
        from PIL import Image
        for name in ("all_room_objective_graphs.png", "smooth_replay_motion_graphs.png"):
            path = root / name
            with Image.open(path) as image:
                image.verify()
            with Image.open(path) as image:
                if image.width < 1800 or image.height < 900:
                    errors.append(f"plot dimensions too small: {name}")
    except Exception as exc:
        errors.append(f"PNG decode failed: {type(exc).__name__}: {exc}")
    result = {
        "schema_version": "terra086-all-room-coverage-graphs-verification-v1",
        "status": "PASS" if not errors else "FAIL",
        "errors": errors,
        "room_count": len(counts),
        "frame_count": len(frame_displacement),
        "maximum_frame_displacement_m": computed_max if frame_displacement else None,
    }
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
