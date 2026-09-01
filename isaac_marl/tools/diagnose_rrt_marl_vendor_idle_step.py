"""One-shot real-vendor persistent-session all-IDLE diagnostic for TASK-008."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import platform
import shutil
import sys
import time
from types import ModuleType

import torch


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROJECT_PACKAGE_ROOT = REPOSITORY_ROOT / "isaac_marl" / "isaac_marl"
ADAPTER_DIR = PROJECT_PACKAGE_ROOT / "integrations" / "rrt_marl_vendor"
ASSIGNMENT_DIR = PROJECT_PACKAGE_ROOT / "goal_assignment"
ISOLATED_PACKAGE = "task008_real"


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


def load_project_modules() -> dict[str, ModuleType]:
    _namespace(ISOLATED_PACKAGE, PROJECT_PACKAGE_ROOT)
    _namespace(f"{ISOLATED_PACKAGE}.goal_assignment", ASSIGNMENT_DIR)
    _namespace(f"{ISOLATED_PACKAGE}.integrations", PROJECT_PACKAGE_ROOT / "integrations")
    _namespace(f"{ISOLATED_PACKAGE}.integrations.rrt_marl_vendor", ADAPTER_DIR)
    loaded: dict[str, ModuleType] = {}
    for short_name in ("exact_matching", "matching_problem"):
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
    return loaded


def vendor_module_names() -> list[str]:
    return sorted(
        name
        for name in sys.modules
        if name == "marl_explore" or name.startswith("marl_explore.")
    )


def same_or_descendant(candidate: Path, root: Path) -> bool:
    candidate_key = os.path.normcase(str(candidate.resolve(strict=False)))
    root_key = os.path.normcase(str(root.resolve(strict=False)))
    try:
        return os.path.commonpath((candidate_key, root_key)) == root_key
    except ValueError:
        return False


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_vendor_snapshot(environment_root: Path) -> dict[str, object]:
    snapshot_path = REPOSITORY_ROOT / "docs" / "vendor" / "environment_snapshot.sha256"
    expected: dict[str, str] = {}
    duplicate: list[str] = []
    malformed: list[str] = []
    for line_number, line in enumerate(
        snapshot_path.read_text(encoding="utf-8-sig").splitlines(), start=1
    ):
        if not line:
            continue
        try:
            digest, relative = line.split("  ", 1)
        except ValueError:
            malformed.append(str(line_number))
            continue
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
        if sha256_file(current[relative]) != expected[relative]
    )
    result: dict[str, object] = {
        "snapshot_sha256": sha256_file(snapshot_path),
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
    return result


def snapshot_shapes(snapshot: object) -> dict[str, list[int]]:
    return {
        field: list(getattr(snapshot, field).shape)
        for field in (
            "pair_features",
            "candidate_features",
            "candidate_slot_mask",
            "candidate_valid_mask",
            "map_features",
            "scalars",
            "robot_type",
            "scan",
        )
    }


def main() -> int:
    modules = load_project_modules()
    boundary_module = modules["boundary"]
    reset_module = modules["runtime_reset"]
    session_module = modules["runtime_session"]
    matching_module = modules["matching_problem"]
    exact_module = modules["exact_matching"]

    environment_root = (REPOSITORY_ROOT / "environment").resolve(strict=True)
    pre_integrity = verify_vendor_snapshot(environment_root)
    if int(pre_integrity["mismatch_count"]) != 0:
        raise RuntimeError(f"vendor preflight failed: {pre_integrity}")

    map_pgm = (environment_root / "rrt_marl" / "map_pohang_open.pgm").resolve(
        strict=True
    )
    map_yaml = (environment_root / "rrt_marl" / "map_pohang_open.yaml").resolve(
        strict=True
    )
    runtime_parent = (REPOSITORY_ROOT / "isaac_marl" / ".task_runtime").resolve(
        strict=False
    )
    sandbox = (
        runtime_parent
        / (
            "TASK-008_"
            + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
            + f"_{os.getpid()}"
        )
    ).resolve(strict=False)
    if sandbox.exists():
        raise RuntimeError(f"TASK-008 sandbox must be absent: {sandbox}")
    if not same_or_descendant(sandbox, runtime_parent):
        raise RuntimeError(f"sandbox escaped project runtime root: {sandbox}")
    if same_or_descendant(sandbox, environment_root):
        raise RuntimeError(f"sandbox entered immutable vendor tree: {sandbox}")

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
    spawns = ((8.0, 0.0), (8.0, 2.7), (8.0, -2.5), (8.0, -5.0))
    config = reset_module.VendorResetConfig(
        boundary=boundary,
        map_pgm=map_pgm,
        map_yaml=map_yaml,
        spawns=spawns,
        num_envs=1,
        device=selected_device,
        cell=0.10,
        expected_robot_count=4,
        expected_candidate_count=32,
    )

    original_sys_path = list(sys.path)
    original_marl_base_present = "MARL_BASE" in os.environ
    original_marl_base = os.environ.get("MARL_BASE")
    original_bytecode = sys.dont_write_bytecode
    modules_before = vendor_module_names()
    if modules_before:
        raise RuntimeError(f"vendor modules were preloaded: {modules_before}")

    output: dict[str, object] = {
        "status": "FAILED",
        "python_version": platform.python_version(),
        "pytorch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "selected_device": selected_device,
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "thread_configuration": {
            "torch_num_threads": torch.get_num_threads(),
            "torch_num_interop_threads": torch.get_num_interop_threads(),
            "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
            "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
        },
        "vendor_pre_integrity": pre_integrity,
        "constructor_count": 0,
        "constructor_internal_reset_count": 0,
        "project_get_obs_count_during_open": 0,
        "external_step_count": 0,
        "explicit_reset_count": 0,
        "sandbox": str(sandbox),
        "sandbox_removed": False,
    }
    session = None
    close_attempted = False
    exit_code = 1
    cache_records: list[dict[str, object]] = []
    try:
        open_started = time.perf_counter()
        session = session_module.open_vendor_environment_session(config)
        output["elapsed_open_seconds"] = time.perf_counter() - open_started
        output["constructor_count"] = 1
        output["constructor_internal_reset_count"] = 1
        output["project_get_obs_count_during_open"] = 1

        initial = session.current_decision
        initial_shapes = snapshot_shapes(initial.snapshot)
        expected_shapes = {
            "pair_features": [1, 4, 32, 6],
            "candidate_features": [1, 32, 4],
            "candidate_slot_mask": [1, 32],
            "candidate_valid_mask": [1, 4, 32],
            "map_features": [1, 4, 128, 128],
            "scalars": [1, 4, 3],
            "robot_type": [1, 4, 2],
            "scan": [1, 4, 16],
        }
        if initial_shapes != expected_shapes:
            raise RuntimeError(f"initial snapshot shapes differ: {initial_shapes}")
        if initial.decision_id != 0:
            raise RuntimeError(f"initial decision ID differs: {initial.decision_id}")

        candidate_utilities = torch.full(
            (1, 4, 32),
            -1.0,
            dtype=initial.snapshot.dtype,
            device=initial.snapshot.device,
        )
        idle_utilities = torch.zeros(
            (1, 4), dtype=initial.snapshot.dtype, device=initial.snapshot.device
        )
        problem = matching_module.assemble_matching_problem(
            candidate_utilities,
            idle_utilities,
            initial.snapshot.candidate_valid_mask,
        )
        matching = exact_module.solve_exact_max_weight_matching(
            problem.utilities, problem.valid_mask
        )
        decoded = matching_module.decode_matching_columns(
            problem, matching.selected_columns
        )
        expected_columns = [[32, 33, 34, 35]]
        expected_actions = [[32, 32, 32, 32]]
        expected_idle = [[True, True, True, True]]
        selected_columns = matching.selected_columns.detach().cpu().tolist()
        decoded_actions = decoded.actions.detach().cpu().tolist()
        decoded_idle = decoded.idle_mask.detach().cpu().tolist()
        if selected_columns != expected_columns:
            raise RuntimeError(f"private IDLE columns differ: {selected_columns}")
        if decoded_actions != expected_actions or decoded_idle != expected_idle:
            raise RuntimeError(
                f"decoded all-IDLE action differs: {decoded_actions}, {decoded_idle}"
            )
        real_actions = decoded.actions[decoded.actions < 32]
        duplicate_real_count = int(real_actions.numel() - torch.unique(real_actions).numel())
        if duplicate_real_count != 0:
            raise RuntimeError(f"real candidate duplicates exist: {duplicate_real_count}")

        step_started = time.perf_counter()
        result = session.step(decision_id=initial.decision_id, decoded_actions=decoded)
        output["elapsed_step_seconds"] = time.perf_counter() - step_started
        output["external_step_count"] = 1
        next_shapes = snapshot_shapes(result.next_decision.snapshot)
        if next_shapes != expected_shapes:
            raise RuntimeError(f"next snapshot shapes differ: {next_shapes}")
        if result.consumed_decision_id != 0 or result.next_decision.decision_id != 1:
            raise RuntimeError(
                "decision IDs differ: "
                f"{result.consumed_decision_id}, {result.next_decision.decision_id}"
            )
        float_outputs = (
            result.reward,
            result.metrics.coverage,
            result.metrics.delta_area,
            result.metrics.distance,
        )
        if any(not bool(torch.isfinite(value).all().item()) for value in float_outputs):
            raise RuntimeError("one or more real transition float tensors are non-finite")
        if bool(torch.any(result.metrics.distance != 0).item()):
            raise RuntimeError(f"all-IDLE distance was nonzero: {result.metrics.distance}")
        if bool(torch.any(result.terminated).item()) or bool(torch.any(result.truncated).item()):
            raise RuntimeError(
                f"first all-IDLE step ended: {result.terminated}, {result.truncated}"
            )
        if bool(torch.any(result.auto_reset_mask).item()):
            raise RuntimeError(f"first all-IDLE step auto-reset: {result.auto_reset_mask}")
        map_equal = torch.equal(
            initial.snapshot.map_features, result.next_decision.snapshot.map_features
        )
        if not map_equal:
            raise RuntimeError("stable map features changed during first all-IDLE step")

        close_started = time.perf_counter()
        close_attempted = True
        session.close()
        output["elapsed_close_seconds"] = time.perf_counter() - close_started

        modules_after = vendor_module_names()
        sys_path_restored = sys.path == original_sys_path
        marl_base_restored = (
            ("MARL_BASE" in os.environ) == original_marl_base_present
            and os.environ.get("MARL_BASE") == original_marl_base
        )
        bytecode_restored = sys.dont_write_bytecode == original_bytecode
        if modules_after:
            raise RuntimeError(f"vendor modules remained after close: {modules_after}")
        if not (sys_path_restored and marl_base_restored and bytecode_restored):
            raise RuntimeError(
                "process state was not restored: "
                f"sys.path={sys_path_restored}, MARL_BASE={marl_base_restored}, "
                f"bytecode={bytecode_restored}"
            )

        cache_root = Path(boundary.mutable_outputs.cache)
        if not cache_root.is_dir():
            raise RuntimeError(f"project cache root was not created: {cache_root}")
        for path in sorted(cache_root.rglob("*")):
            if path.is_file():
                if same_or_descendant(path, environment_root):
                    raise RuntimeError(f"cache artifact entered vendor tree: {path}")
                cache_records.append(
                    {
                        "path": path.relative_to(sandbox).as_posix(),
                        "bytes": path.stat().st_size,
                        "sha256": sha256_file(path),
                    }
                )
        if not cache_records:
            raise RuntimeError("real construction produced no project cache artifact")
        unused_roots = {
            name: Path(getattr(boundary.mutable_outputs, name)).exists()
            for name in ("runs", "checkpoints", "results", "plots", "temporary")
        }
        if any(unused_roots.values()):
            raise RuntimeError(f"unused mutable roots were created: {unused_roots}")

        coverage_values = result.metrics.coverage.detach().cpu().tolist()
        output.update(
            {
                "status": "PASS",
                "initial_decision_id": initial.decision_id,
                "consumed_decision_id": result.consumed_decision_id,
                "next_decision_id": result.next_decision.decision_id,
                "selected_matching_columns": selected_columns,
                "decoded_external_actions": decoded_actions,
                "decoded_idle_mask": decoded_idle,
                "selected_real_candidate_duplicate_count": duplicate_real_count,
                "reward": result.reward.detach().cpu().tolist(),
                "terminated": result.terminated.detach().cpu().tolist(),
                "truncated": result.truncated.detach().cpu().tolist(),
                "auto_reset_mask": result.auto_reset_mask.detach().cpu().tolist(),
                "initial_snapshot_shapes": initial_shapes,
                "next_snapshot_shapes": next_shapes,
                "map_feature_equality": map_equal,
                "distance_values": result.metrics.distance.detach().cpu().tolist(),
                "delta_area": result.metrics.delta_area.detach().cpu().tolist(),
                "coverage_before": coverage_values,
                "coverage_after": coverage_values,
                "coverage_before_inference": (
                    "inferred from transition coverage because all-IDLE distance was zero, "
                    "delta_area was zero, and stable map features were unchanged"
                ),
                "frontier_existence_flag": (
                    result.metrics.frontiers_exist.detach().cpu().tolist()
                ),
                "collided": result.metrics.collided.detach().cpu().tolist(),
                "candidate_valid_counts": {
                    "before": int(initial.snapshot.candidate_valid_mask.sum().item()),
                    "after": int(
                        result.next_decision.snapshot.candidate_valid_mask.sum().item()
                    ),
                },
                "candidate_slot_counts": {
                    "before": int(initial.snapshot.candidate_slot_mask.sum().item()),
                    "after": int(
                        result.next_decision.snapshot.candidate_slot_mask.sum().item()
                    ),
                },
                "module_origins": session.metadata.module_origins,
                "vendor_modules_after_close": modules_after,
                "cache_artifacts": cache_records,
                "sys_path_restored": sys_path_restored,
                "MARL_BASE_restored": marl_base_restored,
                "bytecode_restored": bytecode_restored,
                "unused_mutable_roots_created": unused_roots,
            }
        )
        exit_code = 0
    except Exception as exc:
        output["error_type"] = type(exc).__name__
        output["error_message"] = str(exc)
        if exc.__cause__ is not None:
            output["cause_type"] = type(exc.__cause__).__name__
            output["cause_message"] = str(exc.__cause__)
    finally:
        if session is not None and not close_attempted:
            close_started = time.perf_counter()
            close_attempted = True
            try:
                session.close()
                output["elapsed_close_seconds"] = time.perf_counter() - close_started
            except Exception as close_error:
                output["close_error_type"] = type(close_error).__name__
                output["close_error_message"] = str(close_error)
                exit_code = 1
        output.setdefault("vendor_modules_after_close", vendor_module_names())
        output.setdefault("sys_path_restored", sys.path == original_sys_path)
        output.setdefault(
            "MARL_BASE_restored",
            ("MARL_BASE" in os.environ) == original_marl_base_present
            and os.environ.get("MARL_BASE") == original_marl_base,
        )
        output.setdefault("bytecode_restored", sys.dont_write_bytecode == original_bytecode)
        if sandbox.exists():
            if not same_or_descendant(sandbox, runtime_parent):
                output["cleanup_error"] = f"refused unsafe sandbox removal: {sandbox}"
                exit_code = 1
            else:
                shutil.rmtree(sandbox)
        output["sandbox_removed"] = not sandbox.exists()
        if runtime_parent.exists() and not any(runtime_parent.iterdir()):
            runtime_parent.rmdir()
        output["runtime_parent_removed_if_empty"] = not runtime_parent.exists()
        post_integrity = verify_vendor_snapshot(environment_root)
        output["vendor_post_integrity"] = post_integrity
        output["external_integrity_mismatch_count"] = int(
            post_integrity["mismatch_count"]
        )
        if (
            int(post_integrity["mismatch_count"]) != 0
            or not bool(output["sandbox_removed"])
            or output["vendor_modules_after_close"]
            or not bool(output["sys_path_restored"])
            or not bool(output["MARL_BASE_restored"])
            or not bool(output["bytecode_restored"])
        ):
            output["status"] = "FAILED"
            exit_code = 1
        print(json.dumps(output, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
