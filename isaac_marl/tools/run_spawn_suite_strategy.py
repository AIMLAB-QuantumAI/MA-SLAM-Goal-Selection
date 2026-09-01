"""Run one fresh-process TASK-015 strategy episode for one suite scenario."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import platform
import re
import shutil
import sys
from types import ModuleType

import torch


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
ASSIGNMENT_DIR = PACKAGE_ROOT / "goal_assignment"
ADAPTER_DIR = PACKAGE_ROOT / "integrations" / "rrt_marl_vendor"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
PACKAGE = "task015_strategy_run"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load project module {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_project_modules() -> dict[str, ModuleType]:
    _namespace(PACKAGE, PACKAGE_ROOT)
    _namespace(f"{PACKAGE}.goal_assignment", ASSIGNMENT_DIR)
    _namespace(f"{PACKAGE}.integrations", PACKAGE_ROOT / "integrations")
    _namespace(f"{PACKAGE}.integrations.rrt_marl_vendor", ADAPTER_DIR)
    _namespace(f"{PACKAGE}.evaluation", EVALUATION_DIR)
    loaded: dict[str, ModuleType] = {}
    for short in ("exact_matching", "greedy_sequential", "matching_problem", "heuristic_utility"):
        loaded[short] = _load(
            f"{PACKAGE}.goal_assignment.{short}", ASSIGNMENT_DIR / f"{short}.py"
        )
    for short in ("boundary", "observation_snapshot", "runtime_reset", "runtime_session"):
        loaded[short] = _load(
            f"{PACKAGE}.integrations.rrt_marl_vendor.{short}", ADAPTER_DIR / f"{short}.py"
        )
    loaded["assignment_strategy"] = _load(
        f"{PACKAGE}.evaluation.assignment_strategy",
        EVALUATION_DIR / "assignment_strategy.py",
    )
    loaded["heuristic_rollout"] = _load(
        f"{PACKAGE}.evaluation.heuristic_rollout", EVALUATION_DIR / "heuristic_rollout.py"
    )
    loaded["spawn_suite_evaluation"] = _load(
        f"{PACKAGE}.evaluation.spawn_suite_evaluation",
        EVALUATION_DIR / "spawn_suite_evaluation.py",
    )
    return loaded


def _same_or_descendant(candidate: Path, root: Path) -> bool:
    candidate_key = os.path.normcase(str(candidate.resolve(strict=False)))
    root_key = os.path.normcase(str(root.resolve(strict=False)))
    try:
        return os.path.commonpath((candidate_key, root_key)) == root_key
    except ValueError:
        return False


def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_vendor(environment_root: Path) -> dict[str, object]:
    snapshot = ROOT / "docs/vendor/environment_snapshot.sha256"
    expected: dict[str, str] = {}
    malformed: list[int] = []
    duplicate: list[str] = []
    for number, line in enumerate(snapshot.read_text(encoding="utf-8-sig").splitlines(), 1):
        parts = line.split("  ", 1)
        if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            malformed.append(number)
            continue
        digest, relative = parts
        if relative in expected:
            duplicate.append(relative)
        expected[relative] = digest
    current = {
        path.relative_to(ROOT).as_posix(): path
        for path in environment_root.rglob("*")
        if path.is_file()
    }
    missing = set(expected) - set(current)
    extra = set(current) - set(expected)
    mismatch = {
        relative
        for relative in set(expected) & set(current)
        if _sha256(current[relative]) != expected[relative]
    }
    return {
        "snapshot_sha256": _sha256(snapshot),
        "entry_count": len(expected),
        "file_count": len(current),
        "total_bytes": sum(path.stat().st_size for path in current.values()),
        "malformed_count": len(malformed),
        "duplicate_count": len(duplicate),
        "missing_count": len(missing),
        "extra_count": len(extra),
        "mismatch_count": len(mismatch),
        "issue_count": len(malformed) + len(duplicate) + len(missing) + len(extra) + len(mismatch),
    }


def _vendor_modules() -> list[str]:
    return sorted(
        name for name in sys.modules if name == "marl_explore" or name.startswith("marl_explore.")
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    parser.add_argument("--scenario-id", required=True)
    parser.add_argument("--strategy", required=True, choices=("exact", "greedy_sequential"))
    parser.add_argument("--run-order-position", required=True, type=int, choices=(1, 2))
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if os.environ.get("PYTHONHASHSEED") != "2026072010":
        raise RuntimeError("PYTHONHASHSEED must equal 2026072010 before process start")
    if os.environ.get("PYTHONDONTWRITEBYTECODE") != "1" or not sys.dont_write_bytecode:
        raise RuntimeError("TASK-015 requires PYTHONDONTWRITEBYTECODE=1 and python -B")
    if _vendor_modules():
        raise RuntimeError("marl_explore modules must not be preloaded")
    if not torch.cuda.is_available() or torch.cuda.device_count() < 1:
        raise RuntimeError("TASK-015 requires cuda:0")

    modules = _load_project_modules()
    evaluation = modules["spawn_suite_evaluation"]
    plan_path = (ROOT / args.plan).resolve(strict=True)
    plan = evaluation.strict_load_json(plan_path)
    validated_plan = evaluation.validate_evaluation_plan(plan)
    if args.scenario_id not in evaluation.SCENARIO_IDS:
        raise RuntimeError("scenario ID is outside POHANG-SPAWN-EVAL-V1")
    scenario = evaluation.scenario_from_plan(plan, args.scenario_id)
    expected_position = evaluation.strategy_position(args.scenario_id, args.strategy)
    if args.run_order_position != expected_position:
        raise RuntimeError(
            f"planned {args.strategy} position for {args.scenario_id} is {expected_position}"
        )
    result_root = (ROOT / validated_plan.result_root).resolve(strict=True)
    if plan_path != result_root / "evaluation_plan.json":
        raise RuntimeError("plan path does not equal the immutable result-root plan")
    if not _same_or_descendant(result_root, ROOT / "results/active_exploration"):
        raise RuntimeError("result root escaped project evaluation boundary")
    environment_root = (ROOT / "environment").resolve(strict=True)
    if _same_or_descendant(result_root, environment_root):
        raise RuntimeError("result root entered immutable vendor tree")
    args_plan_sha = _sha256(plan_path)
    # Recompute every code hash committed into the plan before constructing the environment.
    observed_protected = {
        relative: _sha256((ROOT / relative).resolve(strict=True))
        for relative in plan["protected_code_sha256"]
    }
    if observed_protected != plan["protected_code_sha256"]:
        raise RuntimeError("protected code differs from the immutable evaluation plan")
    suite_path = (ROOT / plan["suite_provenance"]["path"]).resolve(strict=True)
    if _sha256(suite_path) != plan["suite_provenance"]["file_sha256"]:
        raise RuntimeError("protected TASK-014 suite file hash mismatch")
    suite = evaluation.strict_load_json(suite_path)
    current_suite_scenario = next(
        item for item in suite["scenarios"] if item["scenario_id"] == args.scenario_id
    )
    if (
        current_suite_scenario["scenario_sha256"] != scenario["scenario_sha256"]
        or current_suite_scenario["spawns"] != scenario["spawns"]
    ):
        raise RuntimeError("plan scenario differs from the protected TASK-014 suite")
    pre_integrity = _verify_vendor(environment_root)
    if pre_integrity["issue_count"] != 0:
        raise RuntimeError(f"vendor pre-integrity failed: {pre_integrity}")
    if pre_integrity["snapshot_sha256"] != plan["vendor_snapshot_sha256"]:
        raise RuntimeError("vendor snapshot differs from the evaluation plan")

    scenario_root = result_root / "scenarios" / args.scenario_id
    strategy_dir = scenario_root / args.strategy
    result_path = strategy_dir / "rollout.json"
    comparison_path = scenario_root / "comparison.json"
    first_strategy, second_strategy = evaluation.strategy_order(args.scenario_id)
    if args.run_order_position == 1:
        if args.strategy != first_strategy or scenario_root.exists():
            raise RuntimeError("planned first strategy requires a fresh scenario directory")
        strategy_dir.mkdir(parents=True, exist_ok=False)
    else:
        first_artifact = scenario_root / first_strategy / "rollout.json"
        if args.strategy != second_strategy or not first_artifact.is_file():
            raise RuntimeError("planned second strategy requires the first rollout artifact")
        if strategy_dir.exists() or comparison_path.exists():
            raise RuntimeError("second strategy or comparison output already exists")
        entries = sorted(path.name for path in scenario_root.iterdir())
        if entries != [first_strategy]:
            raise RuntimeError(f"scenario directory has unexpected pre-second entries: {entries}")
        if sorted(path.name for path in (scenario_root / first_strategy).iterdir()) != ["rollout.json"]:
            raise RuntimeError("first strategy directory contains unexpected files")
        strategy_dir.mkdir(exist_ok=False)

    runtime_parent = (ROOT / "isaac_marl/.task_runtime").resolve(strict=False)
    sandbox = (
        runtime_parent
        / f"TASK-015_{validated_plan.suite_token}_{args.scenario_id}_{args.strategy}_{os.getpid()}"
    ).resolve(strict=False)
    if sandbox.exists() or not _same_or_descendant(sandbox, runtime_parent):
        raise RuntimeError("transient sandbox is not fresh and bounded")
    if _same_or_descendant(sandbox, environment_root):
        raise RuntimeError("transient sandbox entered immutable vendor tree")

    boundary_module = modules["boundary"]
    reset_module = modules["runtime_reset"]
    heuristic_module = modules["heuristic_utility"]
    strategy_module = modules["assignment_strategy"]
    rollout_module = modules["heuristic_rollout"]
    map_pgm = (ROOT / plan["map"]["pgm"]).resolve(strict=True)
    map_yaml = (ROOT / plan["map"]["yaml"]).resolve(strict=True)
    outputs = boundary_module.MutableOutputRoots(
        cache=sandbox / "cache",
        runs=sandbox / "runs",
        checkpoints=sandbox / "checkpoints",
        results=sandbox / "results",
        plots=sandbox / "plots",
        temporary=sandbox / "temporary",
    )
    boundary = boundary_module.VendorAdapterConfig(
        repository_root=ROOT,
        environment_root=environment_root,
        map_inputs=(map_pgm, map_yaml),
        mutable_outputs=outputs,
    ).resolve_and_validate()
    spawns = tuple(tuple(float(value) for value in point) for point in scenario["spawns"])
    reset_config = reset_module.VendorResetConfig(
        boundary=boundary,
        map_pgm=map_pgm,
        map_yaml=map_yaml,
        spawns=spawns,
        num_envs=1,
        device="cuda:0",
        cell=0.10,
        expected_robot_count=4,
        expected_candidate_count=32,
    )
    heuristic_config = heuristic_module.RevenueHeuristicConfig(
        information_gain_weight=3.0,
        path_cost_weight=1.0,
        idle_utility=0.0,
    )
    kind = (
        strategy_module.AssignmentStrategyKind.EXACT
        if args.strategy == "exact"
        else strategy_module.AssignmentStrategyKind.GREEDY_SEQUENTIAL
    )
    rollout_config = rollout_module.StrategyNeutralHeuristicRolloutConfig(
        rollout_config=rollout_module.HeuristicRolloutConfig(
            reset_config=reset_config,
            heuristic_config=heuristic_config,
            seed=2026072010,
            maximum_decisions=60,
            experiment_id="EXP-003",
        ),
        assignment_config=strategy_module.AssignmentStrategyConfig(
            executed_strategy=kind,
            greedy_robot_order=(0, 1, 2, 3),
        ),
    )
    runtime = {
        "start_timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "pytorch_version": str(torch.__version__),
        "cuda_available": torch.cuda.is_available(),
        "gpu_name": torch.cuda.get_device_name(0),
        "selected_device": "cuda:0",
        "torch_num_threads": torch.get_num_threads(),
        "torch_num_interop_threads": torch.get_num_interop_threads(),
        "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
        "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
        "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"),
        "bytecode_disabled": sys.dont_write_bytecode,
        "deterministic_algorithms_enabled": torch.are_deterministic_algorithms_enabled(),
        "cudnn_deterministic": torch.backends.cudnn.deterministic,
        "cudnn_benchmark": torch.backends.cudnn.benchmark,
    }
    cache_artifacts: list[dict[str, object]] = []
    unused_roots: dict[str, bool] = {}
    rollout_result = None
    error: BaseException | None = None
    try:
        rollout_result = rollout_module.run_strategy_neutral_revenue_heuristic_rollout(
            rollout_config
        )
        cache_root = Path(boundary.mutable_outputs.cache)
        if cache_root.exists():
            for path in sorted(cache_root.rglob("*")):
                if path.is_file():
                    cache_artifacts.append(
                        {
                            "path": path.relative_to(sandbox).as_posix(),
                            "bytes": path.stat().st_size,
                            "sha256": _sha256(path),
                        }
                    )
        unused_roots = {
            name: Path(getattr(boundary.mutable_outputs, name)).exists()
            for name in ("runs", "checkpoints", "results", "plots", "temporary")
        }
    except BaseException as exc:
        error = exc
    finally:
        if sandbox.exists():
            if _same_or_descendant(sandbox, runtime_parent):
                shutil.rmtree(sandbox)
            else:
                error = RuntimeError("refused unsafe sandbox cleanup")
        if runtime_parent.exists() and not any(runtime_parent.iterdir()):
            runtime_parent.rmdir()

    post_integrity = _verify_vendor(environment_root)
    modules_after = _vendor_modules()
    cleanup = {
        "transient_sandbox": str(sandbox),
        "sandbox_removed": not sandbox.exists(),
        "runtime_parent_removed_if_empty": not runtime_parent.exists(),
        "vendor_modules_after_close": modules_after,
        "cache_artifacts_before_removal": cache_artifacts,
        "unused_transient_roots_created": unused_roots,
        "temporary_result_file_remaining": result_path.with_name("rollout.json.tmp").exists(),
    }
    if post_integrity["issue_count"] != 0:
        error = RuntimeError(f"vendor post-integrity failed: {post_integrity}")
    if not cleanup["sandbox_removed"] or modules_after:
        error = RuntimeError(f"runtime cleanup failed: {cleanup}")
    if error is not None or rollout_result is None:
        print(
            json.dumps(
                {
                    "status": "FAILED",
                    "experiment_id": "EXP-003",
                    "suite_token": validated_plan.suite_token,
                    "scenario_id": args.scenario_id,
                    "strategy": args.strategy,
                    "run_order_position": args.run_order_position,
                    "error_type": type(error).__name__ if error else "UnknownError",
                    "error_message": str(error) if error else "no rollout result",
                    "sandbox_removed": cleanup["sandbox_removed"],
                    "vendor_issue_count": post_integrity["issue_count"],
                },
                sort_keys=True,
                allow_nan=False,
            )
        )
        return 1

    runtime["end_timestamp"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    steps = rollout_result.summary.legacy_summary.decisions_executed
    runtime["execution_counts"] = {
        "external_environments_constructed": 1,
        "constructor_internal_resets": 1,
        "explicit_resets": 0,
        "external_steps": steps,
        "episodes": 1,
        "auto_reset_count": sum(
            int(step.legacy_step.auto_reset) for step in rollout_result.steps
        ),
        "policy_model_inference": 0,
        "training_runs": 0,
    }
    vendor_provenance = {
        "snapshot_sha256": pre_integrity["snapshot_sha256"],
        "file_count": pre_integrity["file_count"],
        "total_bytes": pre_integrity["total_bytes"],
        "pre_issue_count": pre_integrity["issue_count"],
        "post_issue_count": post_integrity["issue_count"],
    }
    metadata = evaluation.ScenarioRunMetadata(
        suite_token=validated_plan.suite_token,
        scenario_id=args.scenario_id,
        scenario_sha256=scenario["scenario_sha256"],
        spawns=spawns,
        expected_initial_decision_fingerprint=scenario[
            "expected_initial_decision_fingerprint"
        ],
        strategy=args.strategy,
        run_order_position=args.run_order_position,
        result_path=result_path.relative_to(ROOT).as_posix(),
    )
    heuristic = {
        "formula": "3.0 * information_gain - 1.0 * path_cost",
        "information_gain_weight": 3.0,
        "path_cost_weight": 1.0,
        "idle_utility": 0.0,
        "tie_perturbation": None,
    }
    artifact = evaluation.serialize_strategy_run(
        rollout_result,
        metadata=metadata,
        evaluation_plan_sha256=args_plan_sha,
        fixed_protocol=plan["fixed_protocol"],
        heuristic=heuristic,
        runtime=runtime,
        vendor_provenance=vendor_provenance,
        protected_code_sha256=observed_protected,
        cleanup=cleanup,
    )
    artifact["execution_valid"] = bool(
        artifact["initial_fingerprint_match"]
        and cleanup["sandbox_removed"]
        and not modules_after
        and pre_integrity["issue_count"] == post_integrity["issue_count"] == 0
    )
    evaluation.atomic_write_json(result_path, artifact)
    if sorted(path.name for path in strategy_dir.iterdir()) != ["rollout.json"]:
        raise RuntimeError("strategy directory contains unexpected files")
    completion = {
        "status": "PASS" if artifact["execution_valid"] else "PARTIAL",
        "experiment_id": "EXP-003",
        "suite_token": validated_plan.suite_token,
        "scenario_id": args.scenario_id,
        "scenario_sha256": scenario["scenario_sha256"],
        "strategy": args.strategy,
        "run_order_position": args.run_order_position,
        "expected_initial_fingerprint": artifact[
            "expected_initial_decision_fingerprint"
        ],
        "observed_initial_fingerprint": artifact[
            "observed_initial_decision_fingerprint"
        ],
        "initial_fingerprint_match": artifact["initial_fingerprint_match"],
        "decisions_executed": steps,
        "episode_success": artifact["realized_episode_summary"]["episode_success"],
        "end_reason": artifact["realized_episode_summary"]["end_reason"],
        "final_coverage": artifact["realized_episode_summary"][
            "final_transition_coverage"
        ],
        "external_steps": steps,
        "auto_reset_count": runtime["execution_counts"]["auto_reset_count"],
        "result_path": result_path.relative_to(ROOT).as_posix(),
        "result_bytes": result_path.stat().st_size,
        "result_sha256": _sha256(result_path),
        "sandbox_removed": cleanup["sandbox_removed"],
        "vendor_issue_count": post_integrity["issue_count"],
    }
    print(json.dumps(completion, sort_keys=True, allow_nan=False))
    return 0 if artifact["execution_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
