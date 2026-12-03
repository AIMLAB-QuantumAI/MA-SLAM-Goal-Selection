"""One-shot real-vendor reset-only diagnostic for TASK-007."""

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
ADAPTER_DIR = (
    REPOSITORY_ROOT
    / "isaac_marl"
    / "isaac_marl"
    / "integrations"
    / "rrt_marl_vendor"
)
ISOLATED_PACKAGE = "task007_real_vendor_adapter"


def load_project_modules() -> tuple[ModuleType, ModuleType]:
    package = ModuleType(ISOLATED_PACKAGE)
    package.__path__ = [str(ADAPTER_DIR)]
    package.__package__ = ISOLATED_PACKAGE
    sys.modules[ISOLATED_PACKAGE] = package

    loaded: dict[str, ModuleType] = {}
    for short_name in ("boundary", "observation_snapshot", "runtime_reset"):
        name = f"{ISOLATED_PACKAGE}.{short_name}"
        path = ADAPTER_DIR / f"{short_name}.py"
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"could not load project module {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        loaded[short_name] = module
    return loaded["boundary"], loaded["runtime_reset"]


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
    boundary_module, runtime_module = load_project_modules()
    environment_root = (REPOSITORY_ROOT / "environment").resolve(strict=True)
    map_pgm = (
        environment_root / "rrt_marl" / "map_pohang_open.pgm"
    ).resolve(strict=True)
    map_yaml = (
        environment_root / "rrt_marl" / "map_pohang_open.yaml"
    ).resolve(strict=True)
    runtime_parent = (REPOSITORY_ROOT / "isaac_marl" / ".task_runtime").resolve(
        strict=False
    )
    sandbox_name = (
        "TASK-007_"
        + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
        + f"_{os.getpid()}"
    )
    sandbox = (runtime_parent / sandbox_name).resolve(strict=False)
    if sandbox.exists():
        raise RuntimeError(f"TASK-007 runtime sandbox must be absent: {sandbox}")
    if not same_or_descendant(sandbox, runtime_parent):
        raise RuntimeError(f"sandbox escaped the runtime parent: {sandbox}")
    if same_or_descendant(sandbox, environment_root):
        raise RuntimeError(f"sandbox entered the immutable external tree: {sandbox}")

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
    config = runtime_module.VendorResetConfig(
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
        raise RuntimeError(f"real smoke requires no preloaded vendor modules: {modules_before}")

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
        "external_step_called": False,
        "explicit_reset_called": False,
        "constructor_internal_reset_count": 1,
        "project_get_obs_call_count": 1,
        "sandbox": str(sandbox),
        "sandbox_removed": False,
    }
    exit_code = 1
    try:
        started = time.perf_counter()
        result = runtime_module.capture_vendor_reset_snapshot(config)
        elapsed = time.perf_counter() - started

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
        projected_shapes = snapshot_shapes(result.snapshot)
        if projected_shapes != expected_shapes:
            raise RuntimeError(
                f"real projected snapshot shapes differ: {projected_shapes}"
            )
        if result.snapshot.device.type != torch.device(selected_device).type:
            raise RuntimeError(
                f"snapshot device mismatch: {result.snapshot.device}, {selected_device}"
            )
        float_fields = (
            result.snapshot.pair_features,
            result.snapshot.candidate_features,
            result.snapshot.map_features,
            result.snapshot.scalars,
            result.snapshot.robot_type,
            result.snapshot.scan,
        )
        if any(tensor.dtype != result.snapshot.dtype for tensor in float_fields):
            raise RuntimeError("projected floating dtypes are inconsistent")
        if any(tensor.device != result.snapshot.device for tensor in float_fields):
            raise RuntimeError("projected floating devices are inconsistent")

        origins = dict(result.module_origins)
        for name, origin_text in origins.items():
            origin = Path(origin_text).resolve(strict=False)
            if not same_or_descendant(origin, boundary.marl_explore_root):
                raise RuntimeError(
                    f"reported module origin escaped vendor package: {name}={origin}"
                )
        env_skrl_imported = "marl_explore.env_skrl" in origins
        if env_skrl_imported:
            raise RuntimeError("marl_explore.env_skrl was imported")

        modules_after = vendor_module_names()
        if modules_after:
            raise RuntimeError(f"vendor modules remained after cleanup: {modules_after}")
        sys_path_restored = sys.path == original_sys_path
        marl_base_restored = (
            ("MARL_BASE" in os.environ) == original_marl_base_present
            and os.environ.get("MARL_BASE") == original_marl_base
        )
        bytecode_restored = sys.dont_write_bytecode == original_bytecode
        if not (sys_path_restored and marl_base_restored and bytecode_restored):
            raise RuntimeError(
                "process-global state was not restored: "
                f"sys_path={sys_path_restored}, MARL_BASE={marl_base_restored}, "
                f"bytecode={bytecode_restored}"
            )

        cache_root = Path(result.cache_root).resolve(strict=True)
        if cache_root != Path(boundary.mutable_outputs.cache).resolve(strict=True):
            raise RuntimeError(
                f"cache root mismatch: {cache_root}, {boundary.mutable_outputs.cache}"
            )
        if same_or_descendant(cache_root, environment_root):
            raise RuntimeError(f"cache root entered external tree: {cache_root}")
        cache_artifacts = sorted(cache_root.glob("reach_*.pt"))
        partial_cache_files = sorted(cache_root.rglob("*.tmp"))
        if not cache_artifacts:
            raise RuntimeError(f"no final reachable cache artifact exists in {cache_root}")
        if partial_cache_files:
            raise RuntimeError(
                f"temporary partial cache files remain: {partial_cache_files}"
            )
        cache_records = []
        for path in cache_artifacts:
            resolved = path.resolve(strict=True)
            if same_or_descendant(resolved, environment_root):
                raise RuntimeError(f"cache artifact entered external tree: {resolved}")
            data = resolved.read_bytes()
            cache_records.append(
                {
                    "path": resolved.relative_to(sandbox).as_posix(),
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
        unused_roots = {}
        for name in ("runs", "checkpoints", "results", "plots", "temporary"):
            path = Path(getattr(boundary.mutable_outputs, name))
            unused_roots[name] = path.exists()
        if any(unused_roots.values()):
            raise RuntimeError(f"unused sandbox roots were created: {unused_roots}")

        source_shapes = {
            name: list(shape) for name, shape in result.source_observation_shapes
        }
        source_dtypes = dict(result.source_observation_dtypes)
        output.update(
            {
                "status": "PASS",
                "external_module_origins": result.module_origins,
                "source_observation_shapes": source_shapes,
                "source_observation_dtypes": source_dtypes,
                "source_observation_device": result.source_observation_device,
                "projected_snapshot_shapes": projected_shapes,
                "projected_snapshot_dtype": str(result.snapshot.dtype),
                "projected_snapshot_device": str(result.snapshot.device),
                "candidate_valid_count": int(
                    result.snapshot.candidate_valid_mask.sum().item()
                ),
                "candidate_slot_count": int(
                    result.snapshot.candidate_slot_mask.sum().item()
                ),
                "cache_root": str(cache_root),
                "runs_root": str(result.runs_root),
                "cache_artifact_count": len(cache_records),
                "cache_artifact_total_bytes": sum(
                    int(record["bytes"]) for record in cache_records
                ),
                "cache_artifact_sha256_values": tuple(
                    (record["path"], record["sha256"]) for record in cache_records
                ),
                "cache_artifacts": cache_records,
                "unused_sandbox_roots_created": unused_roots,
                "env_skrl_imported": env_skrl_imported,
                "vendor_modules_after_cleanup_count": len(modules_after),
                "sys_path_restored": sys_path_restored,
                "MARL_BASE_restored": marl_base_restored,
                "bytecode_state_restored": bytecode_restored,
                "constructor_arguments": {
                    "num_envs": 1,
                    "device": selected_device,
                    "cell": 0.10,
                    "map_pgm": str(map_pgm),
                    "map_yaml": str(map_yaml),
                    "spawns": spawns,
                    "fixed_map": True,
                },
                "external_config_original_expected": {
                    "CACHE_DIR": str(boundary.rrt_marl_root / ".cache"),
                    "RUNS_DIR": str(boundary.rrt_marl_root / "runs"),
                    "EVAL_MAP_PGM": str(map_pgm),
                    "EVAL_MAP_YAML": str(map_yaml),
                    "SPAWNS_WORLD": spawns,
                },
                "external_config_patched": {
                    "CACHE_DIR": str(boundary.mutable_outputs.cache),
                    "RUNS_DIR": str(boundary.mutable_outputs.runs),
                    "EVAL_MAP_PGM": str(map_pgm),
                    "EVAL_MAP_YAML": str(map_yaml),
                    "SPAWNS_WORLD": spawns,
                },
                "construction_and_snapshot_elapsed_seconds": elapsed,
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
        if not output["sandbox_removed"]:
            exit_code = 1
            output["status"] = "FAILED"
        print(json.dumps(output, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
