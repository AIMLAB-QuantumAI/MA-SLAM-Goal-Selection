"""Create the immutable TASK-015 EXP-003 evaluation plan exactly once."""

from __future__ import annotations

from datetime import datetime, timezone
import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "isaac_marl" / "isaac_marl" / "evaluation" / "spawn_suite_evaluation.py"
SUITE_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_spawn_suite_v1.json"
VALIDATION_PATH = ROOT / "docs" / "research" / "audits" / "TASK-014_FIXED_MAP_SPAWN_SUITE_VALIDATION.json"
TASK014_RAW = ROOT / "docs" / "research" / "logs" / "raw" / "TASK-014_fixed-map-spawn-suite_20260720-193310+0900"
RESULT_PARENT = ROOT / "results" / "active_exploration" / "assignment_strategy_spawn_suite"


def _load_module() -> object:
    spec = importlib.util.spec_from_file_location("task015_plan_module", MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if not sys.dont_write_bytecode:
        raise RuntimeError("TASK-015 plan builder requires python -B")
    module = _load_module()
    suite = module.strict_load_json(SUITE_PATH)
    validation = module.strict_load_json(VALIDATION_PATH)
    captures = {
        scenario_id: module.strict_load_json(TASK014_RAW / f"{scenario_id}.json")
        for scenario_id in module.SCENARIO_IDS
    }
    if RESULT_PARENT.exists() and any(RESULT_PARENT.glob("EXP-003_*")):
        raise RuntimeError("an EXP-003 result root already exists")
    # The suite token is generated in exactly this one expression and then reused.
    suite_token = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    result_root = RESULT_PARENT / f"EXP-003_{suite_token}"
    plan_path = result_root / "evaluation_plan.json"
    protected_paths = {
        "boundary.py": ROOT / "isaac_marl/isaac_marl/integrations/rrt_marl_vendor/boundary.py",
        "observation_snapshot.py": ROOT / "isaac_marl/isaac_marl/integrations/rrt_marl_vendor/observation_snapshot.py",
        "runtime_reset.py": ROOT / "isaac_marl/isaac_marl/integrations/rrt_marl_vendor/runtime_reset.py",
        "runtime_session.py": ROOT / "isaac_marl/isaac_marl/integrations/rrt_marl_vendor/runtime_session.py",
        "heuristic_utility.py": ROOT / "isaac_marl/isaac_marl/goal_assignment/heuristic_utility.py",
        "matching_problem.py": ROOT / "isaac_marl/isaac_marl/goal_assignment/matching_problem.py",
        "exact_matching.py": ROOT / "isaac_marl/isaac_marl/goal_assignment/exact_matching.py",
        "greedy_sequential.py": ROOT / "isaac_marl/isaac_marl/goal_assignment/greedy_sequential.py",
        "assignment_strategy.py": ROOT / "isaac_marl/isaac_marl/evaluation/assignment_strategy.py",
        "heuristic_rollout.py": ROOT / "isaac_marl/isaac_marl/evaluation/heuristic_rollout.py",
        "paired_qualification.py": ROOT / "isaac_marl/isaac_marl/evaluation/paired_qualification.py",
        "spawn_suite.py": ROOT / "isaac_marl/isaac_marl/evaluation/spawn_suite.py",
        "spawn_suite_evaluation.py": MODULE_PATH,
        "run_heuristic_rollout.py": ROOT / "isaac_marl/tools/run_heuristic_rollout.py",
        "run_assignment_strategy_qualification.py": ROOT / "isaac_marl/tools/run_assignment_strategy_qualification.py",
        "compare_assignment_strategy_pair.py": ROOT / "isaac_marl/tools/compare_assignment_strategy_pair.py",
        "build_fixed_map_spawn_suite.py": ROOT / "isaac_marl/tools/build_fixed_map_spawn_suite.py",
        "capture_spawn_scenario_reset.py": ROOT / "isaac_marl/tools/capture_spawn_scenario_reset.py",
        "validate_fixed_map_spawn_suite.py": ROOT / "isaac_marl/tools/validate_fixed_map_spawn_suite.py",
        "build_spawn_suite_evaluation_plan.py": Path(__file__).resolve(),
        "run_spawn_suite_strategy.py": ROOT / "isaac_marl/tools/run_spawn_suite_strategy.py",
        "compare_spawn_suite_pair.py": ROOT / "isaac_marl/tools/compare_spawn_suite_pair.py",
        "aggregate_spawn_suite_evaluation.py": ROOT / "isaac_marl/tools/aggregate_spawn_suite_evaluation.py",
    }
    absent = [name for name, path in protected_paths.items() if not path.is_file()]
    if absent:
        raise RuntimeError(f"protected plan code paths are absent: {absent}")
    protected = {
        path.relative_to(ROOT).as_posix(): module.sha256_file(path)
        for path in protected_paths.values()
    }
    plan = module.build_evaluation_plan(
        suite,
        validation,
        captures,
        suite_token=suite_token,
        suite_path=SUITE_PATH.relative_to(ROOT).as_posix(),
        suite_file_sha256=module.sha256_file(SUITE_PATH),
        validation_path=VALIDATION_PATH.relative_to(ROOT).as_posix(),
        validation_sha256=module.sha256_file(VALIDATION_PATH),
        vendor_snapshot_sha256=module.sha256_file(
            ROOT / "docs/vendor/environment_snapshot.sha256"
        ),
        protected_code_sha256=protected,
        result_root=result_root.relative_to(ROOT).as_posix(),
    )
    if result_root.exists():
        raise RuntimeError(f"result root already exists: {result_root}")
    result_root.mkdir(parents=True, exist_ok=False)
    try:
        module.atomic_write_json(plan_path, plan)
    except BaseException:
        if result_root.exists() and not any(result_root.iterdir()):
            result_root.rmdir()
        raise
    if sorted(path.name for path in result_root.iterdir()) != ["evaluation_plan.json"]:
        raise RuntimeError("new result root contains unexpected entries")
    print(
        json.dumps(
            {
                "status": "PASS",
                "suite_token": suite_token,
                "result_root": result_root.relative_to(ROOT).as_posix(),
                "evaluation_plan": plan_path.relative_to(ROOT).as_posix(),
                "bytes": plan_path.stat().st_size,
                "sha256": module.sha256_file(plan_path),
                "scenario_count": 16,
                "exact_first_count": 8,
                "greedy_first_count": 8,
            },
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
