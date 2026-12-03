"""Run and atomically persist the sole real TASK-010 qualification episode."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import sys
from types import ModuleType

import torch


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROJECT_PACKAGE_ROOT = REPOSITORY_ROOT / "isaac_marl" / "isaac_marl"
ADAPTER_DIR = PROJECT_PACKAGE_ROOT / "integrations" / "rrt_marl_vendor"
ASSIGNMENT_DIR = PROJECT_PACKAGE_ROOT / "goal_assignment"
EVALUATION_DIR = PROJECT_PACKAGE_ROOT / "evaluation"
ISOLATED_PACKAGE = "task010_real"
TASK_ID = "TASK-010"
SCHEMA_VERSION = "task010.1"
CANONICAL_GAIN_WEIGHT = 3.0
CANONICAL_COST_WEIGHT = 1.0
CANONICAL_IDLE_UTILITY = 0.0
SPAWNS = ((8.0, 0.0), (8.0, 2.7), (8.0, -2.5), (8.0, -5.0))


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
    _namespace(ISOLATED_PACKAGE, PROJECT_PACKAGE_ROOT)
    _namespace(f"{ISOLATED_PACKAGE}.goal_assignment", ASSIGNMENT_DIR)
    _namespace(f"{ISOLATED_PACKAGE}.integrations", PROJECT_PACKAGE_ROOT / "integrations")
    _namespace(f"{ISOLATED_PACKAGE}.integrations.rrt_marl_vendor", ADAPTER_DIR)
    _namespace(f"{ISOLATED_PACKAGE}.evaluation", EVALUATION_DIR)
    loaded: dict[str, ModuleType] = {}
    for short_name in ("exact_matching", "matching_problem", "heuristic_utility"):
        loaded[short_name] = _load(
            f"{ISOLATED_PACKAGE}.goal_assignment.{short_name}",
            ASSIGNMENT_DIR / f"{short_name}.py",
        )
    for short_name in (
        "boundary",
        "observation_snapshot",
        "runtime_reset",
        "runtime_session",
    ):
        loaded[short_name] = _load(
            f"{ISOLATED_PACKAGE}.integrations.rrt_marl_vendor.{short_name}",
            ADAPTER_DIR / f"{short_name}.py",
        )
    loaded["heuristic_rollout"] = _load(
        f"{ISOLATED_PACKAGE}.evaluation.heuristic_rollout",
        EVALUATION_DIR / "heuristic_rollout.py",
    )
    return loaded


def _same_or_descendant(candidate: Path, root: Path) -> bool:
    candidate_key = os.path.normcase(str(candidate.resolve(strict=False)))
    root_key = os.path.normcase(str(root.resolve(strict=False)))
    try:
        return os.path.commonpath((candidate_key, root_key)) == root_key
    except ValueError:
        return False


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_vendor_snapshot(environment_root: Path) -> dict[str, object]:
    snapshot_path = REPOSITORY_ROOT / "docs" / "vendor" / "environment_snapshot.sha256"
    expected: dict[str, str] = {}
    duplicate: list[str] = []
    malformed: list[int] = []
    for line_number, line in enumerate(
        snapshot_path.read_text(encoding="utf-8-sig").splitlines(), start=1
    ):
        if not line:
            continue
        parts = line.split("  ", 1)
        if len(parts) != 2 or len(parts[0]) != 64:
            malformed.append(line_number)
            continue
        digest, relative = parts
        if relative in expected:
            duplicate.append(relative)
        expected[relative] = digest
    current = {
        path.relative_to(REPOSITORY_ROOT).as_posix(): path
        for path in environment_root.rglob("*")
        if path.is_file()
    }
    missing = sorted(set(expected) - set(current))
    extra = sorted(set(current) - set(expected))
    mismatch = sorted(
        relative
        for relative in set(expected) & set(current)
        if _sha256_file(current[relative]) != expected[relative]
    )
    return {
        "snapshot_sha256": _sha256_file(snapshot_path),
        "entry_count": len(expected),
        "file_count": len(current),
        "total_bytes": sum(path.stat().st_size for path in current.values()),
        "malformed": malformed,
        "duplicate": duplicate,
        "missing": missing,
        "extra": extra,
        "mismatch": mismatch,
        "mismatch_count": (
            len(malformed) + len(duplicate) + len(missing) + len(extra) + len(mismatch)
        ),
    }


def _atomic_json(path: Path, payload: dict[str, object]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise RuntimeError(f"result path and temporary path must be absent: {path}")
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(
                payload,
                stream,
                sort_keys=True,
                indent=2,
                allow_nan=False,
            )
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def _vendor_modules() -> list[str]:
    return sorted(
        name
        for name in sys.modules
        if name == "marl_explore" or name.startswith("marl_explore.")
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--maximum-decisions", required=True, type=int)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    modules = _load_project_modules()
    boundary_module = modules["boundary"]
    reset_module = modules["runtime_reset"]
    heuristic_module = modules["heuristic_utility"]
    rollout_module = modules["heuristic_rollout"]

    if args.experiment_id != "EXP-001":
        raise RuntimeError(
            f"TASK-010 sole protocol requires experiment ID EXP-001; received {args.experiment_id}"
        )
    if args.seed != 2026072010:
        raise RuntimeError(
            f"TASK-010 sole protocol requires seed 2026072010; received {args.seed}"
        )
    if args.maximum_decisions != 60:
        raise RuntimeError(
            "TASK-010 sole protocol requires maximum_decisions=60; received "
            f"{args.maximum_decisions}"
        )
    if os.environ.get("PYTHONHASHSEED") != "2026072010":
        raise RuntimeError(
            "PYTHONHASHSEED must equal 2026072010 before process start"
        )
    if not sys.dont_write_bytecode:
        raise RuntimeError("TASK-010 requires -B and disabled bytecode writes")
    preloaded = _vendor_modules()
    if preloaded:
        raise RuntimeError(f"vendor modules were preloaded before the controlled session: {preloaded}")

    started = datetime.now(timezone.utc)
    timestamp = started.strftime("%Y%m%d-%H%M%SZ")
    start_timestamp = started.isoformat().replace("+00:00", "Z")
    environment_root = (REPOSITORY_ROOT / "environment").resolve(strict=True)
    pre_integrity = _verify_vendor_snapshot(environment_root)
    if int(pre_integrity["mismatch_count"]) != 0:
        raise RuntimeError(f"vendor preflight failed: {pre_integrity}")

    map_pgm = (environment_root / "rrt_marl" / "map_pohang_open.pgm").resolve(
        strict=True
    )
    map_yaml = (environment_root / "rrt_marl" / "map_pohang_open.yaml").resolve(
        strict=True
    )
    result_directory = (
        REPOSITORY_ROOT
        / "results"
        / "active_exploration"
        / "heuristic_revenue"
        / f"{args.experiment_id}_{timestamp}"
    ).resolve(strict=False)
    if result_directory.exists():
        raise RuntimeError(f"result directory must be absent: {result_directory}")
    result_directory.mkdir(parents=True, exist_ok=False)
    result_path = result_directory / "rollout.json"

    runtime_parent = (REPOSITORY_ROOT / "isaac_marl" / ".task_runtime").resolve(
        strict=False
    )
    sandbox = (runtime_parent / f"TASK-010_{timestamp}_{os.getpid()}").resolve(
        strict=False
    )
    if sandbox.exists():
        raise RuntimeError(f"transient sandbox must be absent: {sandbox}")
    if not _same_or_descendant(sandbox, runtime_parent):
        raise RuntimeError(f"transient sandbox escaped project runtime root: {sandbox}")
    if _same_or_descendant(sandbox, environment_root):
        raise RuntimeError(f"transient sandbox entered immutable vendor tree: {sandbox}")
    if _same_or_descendant(result_directory, environment_root):
        raise RuntimeError(f"persistent result entered immutable vendor tree: {result_directory}")

    mutable_outputs = boundary_module.MutableOutputRoots(
        cache=sandbox / "cache",
        runs=sandbox / "runs",
        checkpoints=sandbox / "checkpoints",
        results=sandbox / "results",
        plots=sandbox / "plots",
        temporary=sandbox / "temporary",
    )
    boundary = boundary_module.VendorAdapterConfig(
        repository_root=REPOSITORY_ROOT,
        environment_root=environment_root,
        map_inputs=(map_pgm, map_yaml),
        mutable_outputs=mutable_outputs,
    ).resolve_and_validate()
    selected_device = "cuda:0" if torch.cuda.is_available() else "cpu"
    reset_config = reset_module.VendorResetConfig(
        boundary=boundary,
        map_pgm=map_pgm,
        map_yaml=map_yaml,
        spawns=SPAWNS,
        num_envs=1,
        device=selected_device,
        cell=0.10,
        expected_robot_count=4,
        expected_candidate_count=32,
    )
    heuristic_config = heuristic_module.RevenueHeuristicConfig(
        information_gain_weight=CANONICAL_GAIN_WEIGHT,
        path_cost_weight=CANONICAL_COST_WEIGHT,
        idle_utility=CANONICAL_IDLE_UTILITY,
    )
    if (
        heuristic_config.information_gain_weight != CANONICAL_GAIN_WEIGHT
        or heuristic_config.path_cost_weight != CANONICAL_COST_WEIGHT
        or heuristic_config.idle_utility != CANONICAL_IDLE_UTILITY
    ):
        raise RuntimeError("real rollout heuristic configuration is not canonical")
    rollout_config = rollout_module.HeuristicRolloutConfig(
        reset_config=reset_config,
        heuristic_config=heuristic_config,
        seed=args.seed,
        maximum_decisions=args.maximum_decisions,
        experiment_id=args.experiment_id,
    )

    protected_paths = {
        "boundary.py": ADAPTER_DIR / "boundary.py",
        "observation_snapshot.py": ADAPTER_DIR / "observation_snapshot.py",
        "runtime_reset.py": ADAPTER_DIR / "runtime_reset.py",
        "runtime_session.py": ADAPTER_DIR / "runtime_session.py",
        "heuristic_utility.py": ASSIGNMENT_DIR / "heuristic_utility.py",
        "matching_problem.py": ASSIGNMENT_DIR / "matching_problem.py",
        "exact_matching.py": ASSIGNMENT_DIR / "exact_matching.py",
    }
    protected_hashes = {
        name: _sha256_file(path) for name, path in protected_paths.items()
    }
    runtime_configuration = {
        "python_executable": sys.executable,
        "python_version": platform.python_version(),
        "pytorch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "selected_device": selected_device,
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "torch_num_threads": torch.get_num_threads(),
        "torch_num_interop_threads": torch.get_num_interop_threads(),
        "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
        "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
        "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"),
        "MARL_BASE_before": os.environ.get("MARL_BASE"),
        "bytecode_disabled": sys.dont_write_bytecode,
        "deterministic_algorithms_enabled": torch.are_deterministic_algorithms_enabled(),
        "cudnn_deterministic": torch.backends.cudnn.deterministic,
        "cudnn_benchmark": torch.backends.cudnn.benchmark,
    }

    cache_artifacts: list[dict[str, object]] = []
    unused_roots: dict[str, bool] = {}
    rollout_result = None
    error: BaseException | None = None
    sandbox_removed = False
    runtime_parent_removed_if_empty = False
    try:
        rollout_result = rollout_module.run_revenue_heuristic_rollout(rollout_config)
        cache_root = Path(boundary.mutable_outputs.cache)
        if cache_root.exists():
            for path in sorted(cache_root.rglob("*")):
                if path.is_file():
                    if _same_or_descendant(path, environment_root):
                        raise RuntimeError(f"cache artifact entered vendor tree: {path}")
                    cache_artifacts.append(
                        {
                            "path": path.relative_to(sandbox).as_posix(),
                            "bytes": path.stat().st_size,
                            "sha256": _sha256_file(path),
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
            if not _same_or_descendant(sandbox, runtime_parent):
                error = RuntimeError(f"refused unsafe sandbox removal: {sandbox}")
            else:
                shutil.rmtree(sandbox)
        sandbox_removed = not sandbox.exists()
        if runtime_parent.exists() and not any(runtime_parent.iterdir()):
            runtime_parent.rmdir()
        runtime_parent_removed_if_empty = not runtime_parent.exists()

    post_integrity = _verify_vendor_snapshot(environment_root)
    modules_after = _vendor_modules()
    if int(post_integrity["mismatch_count"]) != 0:
        error = RuntimeError(f"vendor post-integrity failed: {post_integrity}")
    if not sandbox_removed:
        error = RuntimeError(f"transient sandbox remained: {sandbox}")
    if modules_after:
        error = RuntimeError(f"vendor modules remained after rollout: {modules_after}")
    if error is not None or rollout_result is None:
        if result_directory.exists():
            shutil.rmtree(result_directory)
        completion = {
            "status": "FAILED",
            "experiment_id": args.experiment_id,
            "error_type": type(error).__name__ if error is not None else "UnknownError",
            "error_message": str(error) if error is not None else "rollout returned no result",
            "sandbox_removed": sandbox_removed,
            "vendor_mismatch_count": post_integrity["mismatch_count"],
        }
        print(json.dumps(completion, sort_keys=True, allow_nan=False))
        return 1

    summary = asdict(rollout_result.summary)
    steps = [asdict(record) for record in rollout_result.steps]
    end_timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    artifact: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "experiment_id": args.experiment_id,
        "task_id": TASK_ID,
        "protocol_classification": "single-map fixed-spawn qualification experiment",
        "start_timestamp": start_timestamp,
        "end_timestamp": end_timestamp,
        "vendor_snapshot_sha256": pre_integrity["snapshot_sha256"],
        "vendor_pre_integrity": pre_integrity,
        "vendor_post_integrity": post_integrity,
        "protected_code_sha256": protected_hashes,
        "protocol": {
            "map_pgm": map_pgm.relative_to(REPOSITORY_ROOT).as_posix(),
            "map_yaml": map_yaml.relative_to(REPOSITORY_ROOT).as_posix(),
            "spawns": SPAWNS,
            "num_envs": 1,
            "expected_robot_count": 4,
            "expected_candidate_count": 32,
            "cell": 0.10,
            "device": selected_device,
            "seed": args.seed,
            "maximum_decisions": args.maximum_decisions,
        },
        "heuristic": {
            "formula": "3.0 * information_gain - 1.0 * path_cost",
            "information_gain_weight": CANONICAL_GAIN_WEIGHT,
            "path_cost_weight": CANONICAL_COST_WEIGHT,
            "idle_utility": CANONICAL_IDLE_UTILITY,
            "tie_perturbation": None,
        },
        "runtime": runtime_configuration,
        "module_origins": rollout_result.module_origins,
        "steps": steps,
        "summary": summary,
        "experiment_outcome": {
            "execution_valid": True,
            "episode_success": rollout_result.summary.episode_success,
            "episode_truncated": rollout_result.summary.episode_truncated,
            "end_reason": rollout_result.summary.end_reason,
        },
        "runtime_execution_counts": {
            "external_environments_constructed": 1,
            "constructor_internal_resets": 1,
            "explicit_resets": 0,
            "external_steps": rollout_result.summary.decisions_executed,
            "episodes": 1,
            "auto_reset_occurred": any(step.auto_reset for step in rollout_result.steps),
        },
        "rng_states_restored": rollout_result.rng_states_restored,
        "terminal_next_snapshot_was_post_auto_reset": (
            rollout_result.terminal_next_snapshot_was_post_auto_reset
        ),
        "simulated_time_available": False,
        "cache_artifacts": cache_artifacts,
        "unused_transient_roots_created": unused_roots,
        "cleanup": {
            "sandbox": str(sandbox),
            "sandbox_removed": sandbox_removed,
            "runtime_parent_removed_if_empty": runtime_parent_removed_if_empty,
            "vendor_modules_after_close": modules_after,
        },
        "result_path": result_path.relative_to(REPOSITORY_ROOT).as_posix(),
        "limitations": [
            "This is one single-map fixed-spawn qualification episode, not a final comparison.",
            "One deterministic seed does not establish generalization or statistical performance.",
            "Simulated exploration seconds are unavailable and were not reconstructed.",
            "No sequential, greedy, random, or learned-policy baseline comparison was run.",
            "No learned-policy evidence, training, tuning, or weight search is included.",
        ],
    }
    _atomic_json(result_path, artifact)
    result_bytes = result_path.stat().st_size
    result_sha256 = _sha256_file(result_path)
    remaining = sorted(path.name for path in result_directory.iterdir())
    if remaining != ["rollout.json"]:
        raise RuntimeError(f"result directory contains unexpected files: {remaining}")
    completion = {
        "status": "PASS",
        "experiment_id": args.experiment_id,
        "execution_valid": True,
        "episode_success": rollout_result.summary.episode_success,
        "end_reason": rollout_result.summary.end_reason,
        "decisions_executed": rollout_result.summary.decisions_executed,
        "final_coverage": rollout_result.summary.final_transition_coverage,
        "trajectory_fingerprint": rollout_result.summary.trajectory_fingerprint,
        "result_path": result_path.relative_to(REPOSITORY_ROOT).as_posix(),
        "result_bytes": result_bytes,
        "result_sha256": result_sha256,
        "sandbox_removed": sandbox_removed,
        "vendor_mismatch_count": post_integrity["mismatch_count"],
    }
    print(json.dumps(completion, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
