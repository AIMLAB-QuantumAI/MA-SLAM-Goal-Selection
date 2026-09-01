"""Capture one TASK-016 scenario through the protected CUDA reset-only API."""

from __future__ import annotations

import argparse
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


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
ADAPTER_DIR = PACKAGE_ROOT / "integrations" / "rrt_marl_vendor"
ASSIGNMENT_DIR = PACKAGE_ROOT / "goal_assignment"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
TRAINING_DIR = PACKAGE_ROOT / "training"
PACKAGE = "task016_reset_capture"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _load_modules() -> dict[str, ModuleType]:
    _namespace(PACKAGE, PACKAGE_ROOT)
    for relative in ("goal_assignment", "integrations", "integrations.rrt_marl_vendor", "evaluation", "training"):
        path = PACKAGE_ROOT.joinpath(*relative.split("."))
        _namespace(f"{PACKAGE}.{relative}", path)
    loaded: dict[str, ModuleType] = {}
    for short in ("exact_matching", "greedy_sequential"):
        loaded[short] = _load(f"{PACKAGE}.goal_assignment.{short}", ASSIGNMENT_DIR / f"{short}.py")
    for short in ("boundary", "observation_snapshot", "runtime_reset"):
        loaded[short] = _load(f"{PACKAGE}.integrations.rrt_marl_vendor.{short}", ADAPTER_DIR / f"{short}.py")
    loaded["assignment_strategy"] = _load(f"{PACKAGE}.evaluation.assignment_strategy", EVALUATION_DIR / "assignment_strategy.py")
    loaded["spawn_suite"] = _load(f"{PACKAGE}.evaluation.spawn_suite", EVALUATION_DIR / "spawn_suite.py")
    loaded["spawn_split"] = _load(f"{PACKAGE}.training.spawn_split", TRAINING_DIR / "spawn_split.py")
    return loaded


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _verify_vendor() -> dict[str, object]:
    snapshot = ROOT / "docs" / "vendor" / "environment_snapshot.sha256"
    expected: dict[str, str] = {}
    duplicate = malformed = 0
    for line in snapshot.read_text(encoding="utf-8-sig").splitlines():
        if not line:
            continue
        parts = line.split("  ", 1)
        if len(parts) != 2 or len(parts[0]) != 64:
            malformed += 1
            continue
        if parts[1] in expected:
            duplicate += 1
        expected[parts[1]] = parts[0]
    current = {path.relative_to(ROOT).as_posix(): path for path in (ROOT / "environment").rglob("*") if path.is_file()}
    missing = set(expected) - set(current)
    extra = set(current) - set(expected)
    mismatch = [relative for relative in set(expected) & set(current) if _sha256(current[relative]) != expected[relative]]
    return {
        "snapshot_sha256": _sha256(snapshot), "file_count": len(current),
        "total_bytes": sum(path.stat().st_size for path in current.values()),
        "missing_count": len(missing), "extra_count": len(extra),
        "duplicate_count": duplicate, "malformed_count": malformed,
        "mismatch_count": len(mismatch),
        "issue_count": len(missing) + len(extra) + duplicate + malformed + len(mismatch),
    }


def _same_or_descendant(candidate: Path, root: Path) -> bool:
    try:
        return os.path.commonpath((os.path.normcase(str(candidate.resolve(strict=False))), os.path.normcase(str(root.resolve(strict=False))))) == os.path.normcase(str(root.resolve(strict=False)))
    except ValueError:
        return False


def _vendor_modules() -> list[str]:
    return sorted(name for name in sys.modules if name == "marl_explore" or name.startswith("marl_explore."))


def _tensor_fingerprint(tensor: torch.Tensor) -> str:
    with torch.no_grad():
        canonical = tensor.to(device="cpu", copy=True).contiguous()
    digest = hashlib.sha256()
    dtype = str(canonical.dtype).encode("ascii")
    digest.update(len(dtype).to_bytes(8, "big")); digest.update(dtype)
    digest.update(canonical.ndim.to_bytes(8, "big"))
    for dimension in canonical.shape:
        digest.update(int(dimension).to_bytes(8, "big"))
    digest.update(bytes(canonical.untyped_storage()))
    return digest.hexdigest()


def _strict(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True)
    parser.add_argument("--scenario-id", required=True)
    parser.add_argument("--capture-id", required=True)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--output", required=True)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if args.seed != 2026072010 or os.environ.get("PYTHONHASHSEED") != "2026072010":
        raise RuntimeError("capture requires seed and PYTHONHASHSEED 2026072010")
    if not sys.dont_write_bytecode or os.environ.get("PYTHONDONTWRITEBYTECODE") != "1":
        raise RuntimeError("capture requires python -B and PYTHONDONTWRITEBYTECODE=1")
    if _vendor_modules():
        raise RuntimeError("fresh capture process must begin without marl_explore modules")
    if not torch.cuda.is_available():
        raise RuntimeError("TASK-016 real reset capture requires CUDA")
    split_path = Path(args.split).resolve(strict=True)
    output_path = Path(args.output).resolve(strict=False)
    raw_root = (ROOT / "docs" / "research" / "logs" / "raw").resolve(strict=True)
    if not _same_or_descendant(output_path, raw_root) or output_path.suffix != ".json" or not output_path.parent.name == "captures" or not output_path.parent.parent.name.startswith("TASK-016_training-validation-spawn-split_"):
        raise RuntimeError("capture output must be JSON in the one TASK-016 raw captures directory")
    if output_path.exists() or output_path.with_name(output_path.name + ".tmp").exists():
        raise RuntimeError(f"capture output must be absent: {output_path}")
    split = _strict(split_path)
    if split.get("schema_version") != "fixed-map-train-val-spawn-split-v1" or split.get("split_id") != "POHANG-SPAWN-TRAIN-VAL-V1":
        raise RuntimeError("invalid TASK-016 split artifact")
    all_scenarios = list(split["training_scenarios"]) + list(split["validation_scenarios"])
    matches = [item for item in all_scenarios if item["scenario_id"] == args.scenario_id]
    if len(matches) != 1:
        raise RuntimeError(f"scenario must resolve exactly once: {args.scenario_id}")
    scenario = matches[0]
    if args.capture_id not in (args.scenario_id, f"{args.scenario_id}_repeat"):
        raise RuntimeError("capture ID must be primary ID or its repeat ID")
    modules = _load_modules()
    boundary_module = modules["boundary"]
    reset_module = modules["runtime_reset"]
    assignment_module = modules["assignment_strategy"]
    spawn_split_module = modules["spawn_split"]
    pre_integrity = _verify_vendor()
    if pre_integrity["issue_count"] != 0:
        raise RuntimeError(f"vendor pre-integrity failed: {pre_integrity}")
    environment_root = (ROOT / "environment").resolve(strict=True)
    map_pgm = (ROOT / split["map"]["pgm"]).resolve(strict=True)
    map_yaml = (ROOT / split["map"]["yaml"]).resolve(strict=True)
    device = "cuda:0"
    runtime_parent = (ROOT / "isaac_marl" / ".task_runtime").resolve(strict=False)
    sandbox = (runtime_parent / f"TASK-016_{args.capture_id}_{os.getpid()}").resolve(strict=False)
    if sandbox.exists() or not _same_or_descendant(sandbox, runtime_parent):
        raise RuntimeError("transient sandbox must be fresh and bounded")
    outputs = boundary_module.MutableOutputRoots(
        cache=sandbox / "cache", runs=sandbox / "runs", checkpoints=sandbox / "checkpoints",
        results=sandbox / "results", plots=sandbox / "plots", temporary=sandbox / "temporary",
    )
    boundary = boundary_module.VendorAdapterConfig(
        repository_root=ROOT, environment_root=environment_root,
        map_inputs=(map_pgm, map_yaml), mutable_outputs=outputs,
    ).resolve_and_validate()
    reset_config = reset_module.VendorResetConfig(
        boundary=boundary, map_pgm=map_pgm, map_yaml=map_yaml,
        spawns=tuple(tuple(float(value) for value in point) for point in scenario["spawns"]),
        num_envs=1, device=device, cell=0.10, expected_robot_count=4, expected_candidate_count=32,
    )
    protected_paths = {
        "boundary.py": ADAPTER_DIR / "boundary.py",
        "observation_snapshot.py": ADAPTER_DIR / "observation_snapshot.py",
        "runtime_reset.py": ADAPTER_DIR / "runtime_reset.py",
        "assignment_strategy.py": EVALUATION_DIR / "assignment_strategy.py",
        "spawn_suite.py": EVALUATION_DIR / "spawn_suite.py",
        "spawn_split.py": TRAINING_DIR / "spawn_split.py",
        "capture_training_spawn_reset.py": Path(__file__).resolve(),
    }
    protected_hashes = {name: _sha256(path) for name, path in protected_paths.items()}
    original_sys_path = list(sys.path)
    original_marl_base = os.environ.get("MARL_BASE")
    original_bytecode = sys.dont_write_bytecode
    result = None
    reachable = None
    cache_artifacts: list[dict[str, object]] = []
    error: BaseException | None = None
    try:
        result = reset_module.capture_vendor_reset_snapshot(reset_config)
        cache_files = sorted(path for path in Path(result.cache_root).rglob("*") if path.is_file())
        if len(cache_files) != 1 or cache_files[0].suffix != ".pt":
            raise RuntimeError(f"expected exactly one reachable cache tensor: {cache_files}")
        for path in cache_files:
            cache_artifacts.append({"path": path.relative_to(sandbox).as_posix(), "bytes": path.stat().st_size, "sha256": _sha256(path)})
        reachable = torch.load(cache_files[0], map_location="cpu", weights_only=True)
        if not isinstance(reachable, torch.Tensor) or reachable.dtype != torch.bool or reachable.ndim != 2:
            raise RuntimeError("reachable cache must contain one rank-2 boolean tensor")
    except BaseException as exc:
        error = exc
    payload = None
    if result is not None and reachable is not None:
        snapshot = result.snapshot
        fields = assignment_module.SNAPSHOT_FINGERPRINT_FIELDS
        field_fingerprints = {name: _tensor_fingerprint(getattr(snapshot, name)) for name in fields}
        projected_schema = {name: {"shape": list(getattr(snapshot, name).shape), "dtype": str(getattr(snapshot, name).dtype), "device": str(getattr(snapshot, name).device)} for name in fields}
        valid_per_robot = [int(value) for value in snapshot.candidate_valid_mask.sum(dim=2)[0].cpu().tolist()]
        reachable_canonical = reachable.contiguous()
        payload = {
            "schema_version": "task016-training-spawn-reset-capture-v1", "task_id": "TASK-016",
            "split_id": split["split_id"], "split_sha256": split["split_sha256"], "split_file_sha256": _sha256(split_path),
            "scenario_id": args.scenario_id, "capture_id": args.capture_id, "split": scenario["split"],
            "scenario_sha256": scenario["scenario_sha256"],
            "protocol": {
                "scenario_id": args.scenario_id, "split": scenario["split"], "spawns": scenario["spawns"],
                "seed": args.seed, "num_envs": 1, "expected_robot_count": 4, "expected_candidate_count": 32,
                "cell": 0.10, "device": device, "device_type": "cuda",
                "constructor_internal_resets": 1, "explicit_resets": 0, "get_obs_calls": 1, "external_steps": 0,
            },
            "map_provenance": {
                "pgm": split["map"]["pgm"], "yaml": split["map"]["yaml"],
                "pgm_sha256": _sha256(map_pgm), "yaml_sha256": _sha256(map_yaml),
                "vendor_snapshot_sha256": pre_integrity["snapshot_sha256"],
            },
            "protected_code_sha256": protected_hashes,
            "runtime": {
                "python_executable": sys.executable, "python_version": platform.python_version(),
                "pytorch_version": str(torch.__version__), "cuda_available": torch.cuda.is_available(),
                "gpu_name": torch.cuda.get_device_name(0), "selected_device": device,
                "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"), "bytecode_disabled": sys.dont_write_bytecode,
            },
            "initial_decision_fingerprint": assignment_module.fingerprint_candidate_decision_snapshot(snapshot),
            "field_fingerprints": field_fingerprints,
            "source_observation_schema": {
                "shapes": {name: list(shape) for name, shape in result.source_observation_shapes},
                "dtypes": {name: dtype for name, dtype in result.source_observation_dtypes},
                "device": result.source_observation_device,
            },
            "projected_snapshot_schema": projected_schema,
            "candidate_slot_count": int(snapshot.candidate_slot_mask.sum().item()),
            "candidate_valid_edge_count": int(snapshot.candidate_valid_mask.sum().item()),
            "valid_candidate_count_per_robot": valid_per_robot,
            "module_origins": list(result.module_origins),
            "reachable_cache": {
                "shape": list(reachable_canonical.shape), "cell_count": int(reachable_canonical.sum().item()),
                "area_m2": float(reachable_canonical.sum().item() * 0.01),
                "tensor_sha256": hashlib.sha256(bytes(reachable_canonical.untyped_storage())).hexdigest(),
                "artifact_metadata": cache_artifacts,
            },
            "vendor_pre_integrity": pre_integrity,
        }
    if sandbox.exists():
        if _same_or_descendant(sandbox, runtime_parent):
            shutil.rmtree(sandbox)
        else:
            error = RuntimeError("refused unsafe sandbox removal")
    if runtime_parent.exists() and not any(runtime_parent.iterdir()):
        runtime_parent.rmdir()
    post_integrity = _verify_vendor()
    cleanup = {
        "sandbox_removed": not sandbox.exists(), "runtime_parent_removed_if_empty": not runtime_parent.exists(),
        "vendor_modules_after_close": _vendor_modules(), "sys_path_restored": sys.path == original_sys_path,
        "MARL_BASE_restored": os.environ.get("MARL_BASE") == original_marl_base,
        "bytecode_state_restored": sys.dont_write_bytecode == original_bytecode,
    }
    if post_integrity["issue_count"] != 0 or not all(cleanup[name] for name in ("sandbox_removed", "sys_path_restored", "MARL_BASE_restored", "bytecode_state_restored")) or cleanup["vendor_modules_after_close"]:
        error = RuntimeError(f"post-capture integrity or cleanup failed: {post_integrity}, {cleanup}")
    if error is not None or payload is None:
        print(json.dumps({"status": "FAILED", "scenario_id": args.scenario_id, "capture_id": args.capture_id, "error_type": type(error).__name__ if error else "UnknownError", "error_message": str(error) if error else "no payload", "sandbox_removed": cleanup["sandbox_removed"], "vendor_issue_count": post_integrity["issue_count"]}, sort_keys=True, allow_nan=False))
        return 1
    payload["vendor_post_integrity"] = post_integrity
    payload["cleanup"] = cleanup
    if payload["candidate_slot_count"] < 1 or payload["candidate_valid_edge_count"] < 4 or min(payload["valid_candidate_count_per_robot"]) < 1:
        raise RuntimeError("real reset candidate availability contract failed")
    spawn_split_module.atomic_write_json(output_path, payload)
    print(json.dumps({
        "status": "PASS", "scenario_id": args.scenario_id, "capture_id": args.capture_id,
        "initial_decision_fingerprint": payload["initial_decision_fingerprint"],
        "candidate_slot_count": payload["candidate_slot_count"], "candidate_valid_edge_count": payload["candidate_valid_edge_count"],
        "valid_candidate_count_per_robot": payload["valid_candidate_count_per_robot"],
        "reachable_tensor_sha256": payload["reachable_cache"]["tensor_sha256"],
        "output": output_path.relative_to(ROOT).as_posix(), "bytes": output_path.stat().st_size,
        "sha256": _sha256(output_path), "sandbox_removed": cleanup["sandbox_removed"],
        "vendor_issue_count": post_integrity["issue_count"],
    }, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
