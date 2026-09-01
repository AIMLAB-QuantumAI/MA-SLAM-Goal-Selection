"""Pure persisted-artifact comparator for the TASK-013 pair."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "isaac_marl" / "isaac_marl" / "evaluation" / "paired_qualification.py"


def _load_module() -> object:
    spec = importlib.util.spec_from_file_location("task013_pure_comparison", MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _strict_load(path: Path) -> dict[str, object]:
    def reject(value: str) -> object:
        raise ValueError(f"non-finite JSON constant {value} in {path}")

    value = json.loads(path.read_text(encoding="utf-8"), parse_constant=reject)
    if not isinstance(value, dict):
        raise RuntimeError(f"artifact root must be an object: {path}")
    return value


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--pair-token", required=True)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if args.experiment_id != "EXP-002":
        raise RuntimeError("TASK-013 comparator requires EXP-002")
    if not sys.dont_write_bytecode or os.environ.get("PYTHONDONTWRITEBYTECODE") != "1":
        raise RuntimeError("TASK-013 comparator requires disabled bytecode")
    module = _load_module()
    pair_root = (
        ROOT
        / "results"
        / "active_exploration"
        / "assignment_strategy_pair"
        / f"{args.experiment_id}_{args.pair_token}"
    ).resolve(strict=True)
    exact_path = pair_root / "exact" / "rollout.json"
    greedy_path = pair_root / "greedy_sequential" / "rollout.json"
    comparison_path = pair_root / "comparison.json"
    if comparison_path.exists():
        raise RuntimeError(f"comparison artifact already exists: {comparison_path}")
    if sorted(path.name for path in pair_root.iterdir()) != ["exact", "greedy_sequential"]:
        raise RuntimeError("pair root has unexpected content before comparison")
    for strategy_dir, expected in (
        (pair_root / "exact", exact_path),
        (pair_root / "greedy_sequential", greedy_path),
    ):
        if sorted(path.name for path in strategy_dir.iterdir()) != ["rollout.json"]:
            raise RuntimeError(f"strategy directory has unexpected content: {strategy_dir}")
        if not expected.is_file():
            raise RuntimeError(f"missing rollout artifact: {expected}")
    exact = _strict_load(exact_path)
    greedy = _strict_load(greedy_path)
    comparison = module.build_pair_comparison(
        exact,
        greedy,
        exact_artifact_path=exact_path.relative_to(ROOT).as_posix(),
        greedy_artifact_path=greedy_path.relative_to(ROOT).as_posix(),
        exact_artifact_sha256=module.sha256_file(exact_path),
        greedy_artifact_sha256=module.sha256_file(greedy_path),
    )
    module.atomic_write_json(comparison_path, comparison)
    print(
        json.dumps(
            {
                "status": "PASS" if comparison["pair_valid"] else "PARTIAL",
                "experiment_id": args.experiment_id,
                "pair_token": args.pair_token,
                "pair_valid": comparison["pair_valid"],
                "mismatch_count": len(comparison["pair_validity_mismatches"]),
                "comparison_path": comparison_path.relative_to(ROOT).as_posix(),
                "comparison_bytes": comparison_path.stat().st_size,
                "comparison_sha256": module.sha256_file(comparison_path),
            },
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0 if comparison["pair_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
