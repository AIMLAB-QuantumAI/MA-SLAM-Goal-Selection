"""Pure persisted-artifact comparator for one TASK-015 scenario pair."""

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
    spec = importlib.util.spec_from_file_location("task015_pair_module", MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    parser.add_argument("--scenario-id", required=True)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if os.environ.get("PYTHONDONTWRITEBYTECODE") != "1" or not sys.dont_write_bytecode:
        raise RuntimeError("TASK-015 comparator requires PYTHONDONTWRITEBYTECODE=1 and python -B")
    module = _load_module()
    plan_path = (ROOT / args.plan).resolve(strict=True)
    plan = module.strict_load_json(plan_path)
    validated = module.validate_evaluation_plan(plan)
    if args.scenario_id not in module.SCENARIO_IDS:
        raise RuntimeError("scenario ID is outside POHANG-SPAWN-EVAL-V1")
    result_root = (ROOT / validated.result_root).resolve(strict=True)
    if plan_path != result_root / "evaluation_plan.json":
        raise RuntimeError("plan path is not the result-root immutable plan")
    scenario_root = result_root / "scenarios" / args.scenario_id
    exact_path = scenario_root / "exact" / "rollout.json"
    greedy_path = scenario_root / "greedy_sequential" / "rollout.json"
    comparison_path = scenario_root / "comparison.json"
    if comparison_path.exists():
        raise RuntimeError("comparison artifact already exists")
    if sorted(path.name for path in scenario_root.iterdir()) != ["exact", "greedy_sequential"]:
        raise RuntimeError("scenario root must contain only both strategy directories before comparison")
    if sorted(path.name for path in exact_path.parent.iterdir()) != ["rollout.json"]:
        raise RuntimeError("exact directory layout mismatch")
    if sorted(path.name for path in greedy_path.parent.iterdir()) != ["rollout.json"]:
        raise RuntimeError("greedy directory layout mismatch")
    exact = module.strict_load_json(exact_path)
    greedy = module.strict_load_json(greedy_path)
    comparison = module.build_scenario_pair_comparison(
        plan,
        exact,
        greedy,
        evaluation_plan_sha256=module.sha256_file(plan_path),
        exact_artifact_path=exact_path.relative_to(ROOT).as_posix(),
        greedy_artifact_path=greedy_path.relative_to(ROOT).as_posix(),
        exact_artifact_sha256=module.sha256_file(exact_path),
        greedy_artifact_sha256=module.sha256_file(greedy_path),
    )
    module.atomic_write_json(comparison_path, comparison)
    if sorted(path.name for path in scenario_root.iterdir()) != [
        "comparison.json",
        "exact",
        "greedy_sequential",
    ]:
        raise RuntimeError("scenario result layout mismatch after comparison")
    completion = {
        "status": "PASS" if comparison["pair_valid"] else "PARTIAL",
        "experiment_id": "EXP-003",
        "suite_token": validated.suite_token,
        "scenario_id": args.scenario_id,
        "pair_valid": comparison["pair_valid"],
        "mismatch_count": len(comparison["pair_validity_mismatches"]),
        "exact_initial_fingerprint": comparison[
            "exact_observed_initial_decision_fingerprint"
        ],
        "greedy_initial_fingerprint": comparison[
            "greedy_observed_initial_decision_fingerprint"
        ],
        "expected_initial_fingerprint": comparison[
            "expected_initial_decision_fingerprint"
        ],
        "comparison_path": comparison_path.relative_to(ROOT).as_posix(),
        "bytes": comparison_path.stat().st_size,
        "sha256": module.sha256_file(comparison_path),
    }
    print(json.dumps(completion, sort_keys=True, allow_nan=False))
    return 0 if comparison["pair_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
