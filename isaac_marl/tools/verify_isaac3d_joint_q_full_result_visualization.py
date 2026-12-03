"""Independently verify a TERRA-082 full-result visualization bundle."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from PIL import Image


FIGURES = (
    "coverage_and_return_curves.png",
    "held_out_coverage_distribution_ecdf.png",
    "success_action_option_summary.png",
    "ideal_path_motion.png",
    "optimizer_diagnostics.png",
)


def _reject(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value}")


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject)
    if not isinstance(value, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return value


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line, parse_constant=_reject) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(run_root: Path, validation_root: Path, result_root: Path) -> dict[str, Any]:
    run_root = run_root.resolve(strict=True)
    validation_root = validation_root.resolve(strict=True)
    result_root = result_root.resolve(strict=True)
    errors: list[str] = []
    expected_files = {"manifest.json", "summary.json", *FIGURES}
    actual_files = {path.name for path in result_root.iterdir() if path.is_file()}
    if actual_files != expected_files:
        errors.append(f"file set mismatch: {sorted(actual_files)}")
    manifest = _json(result_root / "manifest.json")
    summary = _json(result_root / "summary.json")
    if manifest.get("schema_version") != "terra082-isaac3d-full-result-visualization-manifest-v1":
        errors.append("manifest schema mismatch")
    if summary.get("schema_version") != "terra082-isaac3d-full-result-visualization-summary-v1":
        errors.append("summary schema mismatch")
    for name, declared in manifest.get("artifacts", {}).items():
        path = result_root / name
        if not path.is_file() or path.stat().st_size != int(declared["bytes"]) or _sha256(path) != declared["sha256"]:
            errors.append(f"artifact mismatch: {name}")
    source_paths = {
        "run_manifest.json": run_root / "manifest.json",
        "validation_manifest.json": validation_root / "manifest.json",
        "config.json": run_root / "config.json",
        "run_summary.json": run_root / "summary.json",
        "validation_summary.json": validation_root / "summary.json",
        "training_episodes.jsonl": run_root / "training_episodes.jsonl",
        "training_decisions.jsonl": run_root / "training_decisions.jsonl",
        "updates.jsonl": run_root / "updates.jsonl",
        "validation_episodes.jsonl": validation_root / "validation_episodes.jsonl",
        "validation_decisions.jsonl": validation_root / "validation_decisions.jsonl",
    }
    for name, path in source_paths.items():
        declared = manifest.get("source_artifacts", {}).get(name)
        if not declared or path.stat().st_size != int(declared["bytes"]) or _sha256(path) != declared["sha256"]:
            errors.append(f"source artifact mismatch: {name}")
    dimensions: dict[str, list[int]] = {}
    for name in FIGURES:
        try:
            with Image.open(result_root / name) as image:
                image.verify()
            with Image.open(result_root / name) as image:
                dimensions[name] = [int(image.width), int(image.height)]
                if image.format != "PNG" or image.width < 1200 or image.height < 600:
                    errors.append(f"invalid figure dimensions/format: {name}")
        except Exception as exc:  # independent artifact boundary
            errors.append(f"unreadable figure {name}: {type(exc).__name__}: {exc}")
    train_episodes = _jsonl(run_root / "training_episodes.jsonl")
    held_out_episodes = _jsonl(validation_root / "validation_episodes.jsonl")
    held_out_decisions = _jsonl(validation_root / "validation_decisions.jsonl")
    updates = _jsonl(run_root / "updates.jsonl")
    held_out_mean = sum(float(row["final_coverage"]) for row in held_out_episodes) / len(held_out_episodes)
    held_out_successes = sum(float(row["final_coverage"]) >= 0.99 for row in held_out_episodes)
    idle_actions = sum(int(action) == 32 for row in held_out_decisions for action in row["external_actions"])
    robot_actions = sum(len(row["external_actions"]) for row in held_out_decisions)
    all_idle = sum(all(int(action) == 32 for action in row["external_actions"]) for row in held_out_decisions)
    checks = {
        "complete_protocol": len(train_episodes) == 240 and len(held_out_episodes) == 60,
        "held_out_mean_exact": abs(summary["gates"]["held_out_mean_coverage"] - held_out_mean) <= 1e-12,
        "held_out_gate_pass_exact": summary["gates"]["held_out_mean_coverage_pass"] is (held_out_mean >= 0.80),
        "held_out_successes_exact": summary["held_out_episodes"]["coverage_ge_0_99"] == held_out_successes,
        "held_out_idle_rate_exact": abs(summary["held_out_decisions"]["idle_action_rate"] - idle_actions / robot_actions) <= 1e-12,
        "held_out_all_idle_exact": summary["held_out_decisions"]["all_idle_decisions"] == all_idle,
        "optimizer_count_exact": summary["optimizer"]["count"] == len(updates),
        "clip_hits_exact": summary["optimizer"]["clip_hits"] == sum(bool(row["clip_hit"]) for row in updates),
    }
    errors.extend(name for name, passed in checks.items() if not passed)
    return {
        "schema_version": "terra082-isaac3d-full-result-visualization-verification-v1",
        "status": "PASS" if not errors else "FAILED",
        "errors": errors,
        "checks": checks,
        "counts": {
            "figures": len(FIGURES),
            "training_episodes": len(train_episodes),
            "held_out_episodes": len(held_out_episodes),
            "held_out_decisions": len(held_out_decisions),
            "optimizer_updates": len(updates),
        },
        "held_out_mean_coverage": held_out_mean,
        "held_out_successes": held_out_successes,
        "figure_dimensions": dimensions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", required=True)
    parser.add_argument("--validation-root", required=True)
    parser.add_argument("--result-root", required=True)
    args = parser.parse_args()
    result = verify(Path(args.run_root), Path(args.validation_root), Path(args.result_root))
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
