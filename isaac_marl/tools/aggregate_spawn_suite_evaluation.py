"""Pure deterministic aggregate builder for TASK-015 EXP-003."""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "isaac_marl/isaac_marl/evaluation/spawn_suite_evaluation.py"


def _load_module() -> object:
    spec = importlib.util.spec_from_file_location("task015_aggregate_module", MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    return parser.parse_args()


def _record(module: object, path: Path) -> dict[str, object]:
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": module.sha256_file(path),
    }


def main() -> int:
    args = _parse_args()
    if os.environ.get("PYTHONDONTWRITEBYTECODE") != "1" or not sys.dont_write_bytecode:
        raise RuntimeError("TASK-015 aggregate requires PYTHONDONTWRITEBYTECODE=1 and python -B")
    module = _load_module()
    plan_path = (ROOT / args.plan).resolve(strict=True)
    plan = module.strict_load_json(plan_path)
    validated = module.validate_evaluation_plan(plan)
    result_root = (ROOT / validated.result_root).resolve(strict=True)
    if plan_path != result_root / "evaluation_plan.json":
        raise RuntimeError("plan path is not the immutable result-root plan")
    aggregate_path = result_root / "aggregate.json"
    if aggregate_path.exists():
        raise RuntimeError("aggregate artifact already exists")
    comparisons: dict[str, dict[str, object]] = {}
    comparison_manifest: list[dict[str, object]] = []
    rollout_manifest: list[dict[str, object]] = []
    missing_comparisons: list[str] = []
    for scenario_id in module.SCENARIO_IDS:
        scenario_root = result_root / "scenarios" / scenario_id
        comparison_path = scenario_root / "comparison.json"
        if not comparison_path.is_file():
            missing_comparisons.append(scenario_id)
            continue
        comparisons[scenario_id] = module.strict_load_json(comparison_path)
        comparison_manifest.append(_record(module, comparison_path))
        for strategy in module.STRATEGIES:
            rollout_path = scenario_root / strategy / "rollout.json"
            if rollout_path.is_file():
                rollout_manifest.append(_record(module, rollout_path))
    manifest = {
        "evaluation_plan": _record(module, plan_path),
        "comparison_artifacts": comparison_manifest,
        "rollout_artifacts": rollout_manifest,
        "missing_comparison_scenarios": missing_comparisons,
    }
    aggregate = module.build_aggregate_result(
        plan,
        comparisons,
        evaluation_plan_sha256=module.sha256_file(plan_path),
        artifact_manifest=manifest,
    )
    module.atomic_write_json(aggregate_path, aggregate)
    if sorted(path.name for path in result_root.iterdir()) != [
        "aggregate.json",
        "evaluation_plan.json",
        "scenarios",
    ]:
        raise RuntimeError("EXP-003 root layout differs from the exact contract")
    primary = aggregate.get("primary_analysis_n16")
    primary_summary = None
    if isinstance(primary, dict):
        primary_summary = primary["numeric_endpoint_summaries"][
            "restricted_coverage_auc_60"
        ]
    completion = {
        "status": aggregate["status"],
        "experiment_id": "EXP-003",
        "suite_token": validated.suite_token,
        "scenario_count": aggregate["scenario_count"],
        "pair_valid_count": aggregate["pair_valid_count"],
        "all_pairs_valid": aggregate["all_pairs_valid"],
        "primary_endpoint_summary": primary_summary,
        "aggregate_path": aggregate_path.relative_to(ROOT).as_posix(),
        "bytes": aggregate_path.stat().st_size,
        "sha256": module.sha256_file(aggregate_path),
    }
    print(json.dumps(completion, sort_keys=True, allow_nan=False))
    return 0 if aggregate["all_pairs_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
