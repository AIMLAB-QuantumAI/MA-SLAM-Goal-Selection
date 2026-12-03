"""Run exactly one fresh-process member of the TASK-013 qualification pair."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import sys
from types import ModuleType

import torch


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
ASSIGNMENT_DIR = PACKAGE_ROOT / "goal_assignment"
ADAPTER_DIR = PACKAGE_ROOT / "integrations" / "rrt_marl_vendor"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
PACKAGE = "task013_strategy_run"
TASK_ID = "TASK-013"
SPAWNS = ((8.0, 0.0), (8.0, 2.7), (8.0, -2.5), (8.0, -5.0))
CANONICAL_ORDER = (0, 1, 2, 3)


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
    for short in (
        "exact_matching",
        "greedy_sequential",
        "matching_problem",
        "heuristic_utility",
    ):
        loaded[short] = _load(
            f"{PACKAGE}.goal_assignment.{short}", ASSIGNMENT_DIR / f"{short}.py"
        )
    for short in (
        "boundary",
        "observation_snapshot",
        "runtime_reset",
        "runtime_session",
    ):
        loaded[short] = _load(
            f"{PACKAGE}.integrations.rrt_marl_vendor.{short}",
            ADAPTER_DIR / f"{short}.py",
        )
    loaded["assignment_strategy"] = _load(
        f"{PACKAGE}.evaluation.assignment_strategy",
        EVALUATION_DIR / "assignment_strategy.py",
    )
    loaded["heuristic_rollout"] = _load(
        f"{PACKAGE}.evaluation.heuristic_rollout",
        EVALUATION_DIR / "heuristic_rollout.py",
    )
    loaded["paired_qualification"] = _load(
        f"{PACKAGE}.evaluation.paired_qualification",
        EVALUATION_DIR / "paired_qualification.py",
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
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_vendor(environment_root: Path) -> dict[str, object]:
    snapshot = ROOT / "docs" / "vendor" / "environment_snapshot.sha256"
    expected: dict[str, str] = {}
    duplicate: list[str] = []
    malformed: list[int] = []
    for number, line in enumerate(
        snapshot.read_text(encoding="utf-8-sig").splitlines(), 1
    ):
        if not line:
            continue
        parts = line.split("  ", 1)
        if len(parts) != 2 or len(parts[0]) != 64:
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
    missing = sorted(set(expected) - set(current))
    extra = sorted(set(current) - set(expected))
    mismatch = sorted(
        relative
        for relative in set(expected) & set(current)
        if _sha256(current[relative]) != expected[relative]
    )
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
        name
        for name in sys.modules
        if name == "marl_explore" or name.startswith("marl_explore.")
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--pair-token", required=True)
    parser.add_argument("--strategy", required=True, choices=("exact", "greedy_sequential"))
    parser.add_argument("--run-order-position", required=True, type=int, choices=(1, 2))
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--maximum-decisions", required=True, type=int)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if args.experiment_id != "EXP-002":
        raise RuntimeError("TASK-013 requires experiment ID EXP-002")
    if args.seed != 2026072010 or args.maximum_decisions != 60:
        raise RuntimeError("TASK-013 requires seed=2026072010 and maximum_decisions=60")
    expected_position = 1 if args.strategy == "exact" else 2
    if args.run_order_position != expected_position:
        raise RuntimeError(
            f"{args.strategy} requires run-order position {expected_position}"
        )
    if os.environ.get("PYTHONHASHSEED") != "2026072010":
        raise RuntimeError("PYTHONHASHSEED must equal 2026072010 before process start")
    if not sys.dont_write_bytecode:
        raise RuntimeError("TASK-013 requires python -B and PYTHONDONTWRITEBYTECODE=1")
    if _vendor_modules():
        raise RuntimeError("marl_explore modules must not be preloaded")

    modules = _load_project_modules()
    boundary_module = modules["boundary"]
    reset_module = modules["runtime_reset"]
    heuristic_module = modules["heuristic_utility"]
    strategy_module = modules["assignment_strategy"]
    rollout_module = modules["heuristic_rollout"]
    qualification_module = modules["paired_qualification"]

    environment_root = (ROOT / "environment").resolve(strict=True)
    pre_integrity = _verify_vendor(environment_root)
    if pre_integrity["issue_count"] != 0:
        raise RuntimeError(f"vendor pre-integrity failed: {pre_integrity}")
    map_pgm = (environment_root / "rrt_marl" / "map_pohang_open.pgm").resolve(strict=True)
    map_yaml = (environment_root / "rrt_marl" / "map_pohang_open.yaml").resolve(strict=True)
    pair_id = f"{args.experiment_id}_{args.pair_token}"
    pair_root = (
        ROOT / "results" / "active_exploration" / "assignment_strategy_pair" / pair_id
    ).resolve(strict=False)
    strategy_dir = (pair_root / args.strategy).resolve(strict=False)
    result_path = strategy_dir / "rollout.json"
    comparison_path = pair_root / "comparison.json"
    if args.strategy == "exact":
        if pair_root.exists():
            raise RuntimeError(f"pair root must be absent before exact run: {pair_root}")
        strategy_dir.mkdir(parents=True, exist_ok=False)
    else:
        exact_path = pair_root / "exact" / "rollout.json"
        if not pair_root.is_dir() or not exact_path.is_file():
            raise RuntimeError("greedy run requires one completed exact rollout artifact")
        if strategy_dir.exists() or comparison_path.exists():
            raise RuntimeError("greedy or comparison artifact already exists")
        if sorted(path.name for path in (pair_root / "exact").iterdir()) != ["rollout.json"]:
            raise RuntimeError("exact strategy directory contains unexpected files")
        strategy_dir.mkdir(exist_ok=False)
    if not _same_or_descendant(pair_root, ROOT / "results" / "active_exploration"):
        raise RuntimeError("result root escaped project results boundary")
    if _same_or_descendant(pair_root, environment_root):
        raise RuntimeError("result root entered immutable vendor tree")

    runtime_parent = (ROOT / "isaac_marl" / ".task_runtime").resolve(strict=False)
    sandbox = (
        runtime_parent
        / f"TASK-013_{args.pair_token}_{args.strategy}_{os.getpid()}"
    ).resolve(strict=False)
    if sandbox.exists() or not _same_or_descendant(sandbox, runtime_parent):
        raise RuntimeError("transient sandbox path is not fresh and bounded")
    if _same_or_descendant(sandbox, environment_root):
        raise RuntimeError("transient sandbox entered immutable vendor tree")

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
    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    reset_config = reset_module.VendorResetConfig(
        boundary=boundary,
        map_pgm=map_pgm,
        map_yaml=map_yaml,
        spawns=SPAWNS,
        num_envs=1,
        device=device,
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
    rich_config = rollout_module.StrategyNeutralHeuristicRolloutConfig(
        rollout_config=rollout_module.HeuristicRolloutConfig(
            reset_config=reset_config,
            heuristic_config=heuristic_config,
            seed=args.seed,
            maximum_decisions=args.maximum_decisions,
            experiment_id=args.experiment_id,
        ),
        assignment_config=strategy_module.AssignmentStrategyConfig(
            executed_strategy=kind,
            greedy_robot_order=CANONICAL_ORDER,
        ),
    )

    protected_paths = {
        "boundary.py": ADAPTER_DIR / "boundary.py",
        "observation_snapshot.py": ADAPTER_DIR / "observation_snapshot.py",
        "runtime_reset.py": ADAPTER_DIR / "runtime_reset.py",
        "runtime_session.py": ADAPTER_DIR / "runtime_session.py",
        "heuristic_utility.py": ASSIGNMENT_DIR / "heuristic_utility.py",
        "matching_problem.py": ASSIGNMENT_DIR / "matching_problem.py",
        "exact_matching.py": ASSIGNMENT_DIR / "exact_matching.py",
        "greedy_sequential.py": ASSIGNMENT_DIR / "greedy_sequential.py",
        "assignment_strategy.py": EVALUATION_DIR / "assignment_strategy.py",
        "heuristic_rollout.py": EVALUATION_DIR / "heuristic_rollout.py",
        "run_heuristic_rollout.py": ROOT / "isaac_marl" / "tools" / "run_heuristic_rollout.py",
        "paired_qualification.py": EVALUATION_DIR / "paired_qualification.py",
        "run_assignment_strategy_qualification.py": Path(__file__).resolve(),
    }
    protected_hashes = {name: _sha256(path) for name, path in protected_paths.items()}
    protocol = {
        "map_pgm": map_pgm.relative_to(ROOT).as_posix(),
        "map_yaml": map_yaml.relative_to(ROOT).as_posix(),
        "map_pgm_sha256": _sha256(map_pgm),
        "map_yaml_sha256": _sha256(map_yaml),
        "spawns": SPAWNS,
        "num_envs": 1,
        "expected_robot_count": 4,
        "expected_candidate_count": 32,
        "cell": 0.10,
        "device": device,
        "device_type": "cuda" if device.startswith("cuda") else "cpu",
        "seed": args.seed,
        "maximum_decisions": args.maximum_decisions,
    }
    heuristic = {
        "formula": "3.0 * information_gain - 1.0 * path_cost",
        "information_gain_weight": 3.0,
        "path_cost_weight": 1.0,
        "idle_utility": 0.0,
        "tie_perturbation": None,
    }
    started = datetime.now(timezone.utc)
    runtime = {
        "start_timestamp": started.isoformat().replace("+00:00", "Z"),
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "pytorch_version": str(torch.__version__),
        "cuda_available": torch.cuda.is_available(),
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "selected_device": device,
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
            rich_config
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
        if strategy_dir.exists():
            shutil.rmtree(strategy_dir)
        if pair_root.exists() and not any(pair_root.iterdir()):
            pair_root.rmdir()
        print(
            json.dumps(
                {
                    "status": "FAILED",
                    "experiment_id": args.experiment_id,
                    "pair_token": args.pair_token,
                    "strategy": args.strategy,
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
    runtime["execution_counts"] = {
        "external_environments_constructed": 1,
        "constructor_internal_resets": 1,
        "explicit_resets": 0,
        "external_steps": rollout_result.summary.legacy_summary.decisions_executed,
        "episodes": 1,
        "auto_reset_occurred": any(step.legacy_step.auto_reset for step in rollout_result.steps),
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
    relative_result = result_path.relative_to(ROOT).as_posix()
    config = qualification_module.StrategyRunQualificationConfig(
        pair_id=pair_id,
        pair_token=args.pair_token,
        experiment_id=args.experiment_id,
        strategy=args.strategy,
        run_order_position=args.run_order_position,
        fixed_protocol=protocol,
        result_path=relative_result,
    )
    artifact = qualification_module.serialize_strategy_run(
        rollout_result,
        config=config,
        heuristic=heuristic,
        runtime=runtime,
        vendor_provenance=vendor_provenance,
        protected_code_sha256=protected_hashes,
        cleanup=cleanup,
    )
    qualification_module.atomic_write_json(result_path, artifact)
    remaining = sorted(path.name for path in strategy_dir.iterdir())
    if remaining != ["rollout.json"]:
        raise RuntimeError(f"strategy directory contains unexpected files: {remaining}")
    completion = {
        "status": "PASS",
        "experiment_id": args.experiment_id,
        "pair_token": args.pair_token,
        "strategy": args.strategy,
        "run_order_position": args.run_order_position,
        "initial_decision_fingerprint": artifact["initial_decision_fingerprint"],
        "decisions_executed": artifact["realized_episode_summary"]["decisions_executed"],
        "episode_success": artifact["realized_episode_summary"]["episode_success"],
        "end_reason": artifact["realized_episode_summary"]["end_reason"],
        "final_coverage": artifact["realized_episode_summary"]["final_transition_coverage"],
        "external_steps": runtime["execution_counts"]["external_steps"],
        "auto_reset_occurred": runtime["execution_counts"]["auto_reset_occurred"],
        "result_path": relative_result,
        "result_bytes": result_path.stat().st_size,
        "result_sha256": _sha256(result_path),
        "sandbox_removed": cleanup["sandbox_removed"],
        "vendor_issue_count": post_integrity["issue_count"],
    }
    print(json.dumps(completion, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
