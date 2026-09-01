"""Capture one TASK-016B reserve candidate in a fresh reset-only CUDA process."""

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
PACKAGE = "task016b_repair_capture"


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
    for relative in (
        "goal_assignment", "integrations", "integrations.rrt_marl_vendor",
        "evaluation", "training",
    ):
        _namespace(f"{PACKAGE}.{relative}", PACKAGE_ROOT.joinpath(*relative.split(".")))
    loaded: dict[str, ModuleType] = {}
    for short in ("exact_matching", "greedy_sequential"):
        loaded[short] = _load(
            f"{PACKAGE}.goal_assignment.{short}", ASSIGNMENT_DIR / f"{short}.py"
        )
    for short in ("boundary", "observation_snapshot", "runtime_reset"):
        loaded[short] = _load(
            f"{PACKAGE}.integrations.rrt_marl_vendor.{short}", ADAPTER_DIR / f"{short}.py"
        )
    loaded["assignment_strategy"] = _load(
        f"{PACKAGE}.evaluation.assignment_strategy", EVALUATION_DIR / "assignment_strategy.py"
    )
    loaded["spawn_suite"] = _load(
        f"{PACKAGE}.evaluation.spawn_suite", EVALUATION_DIR / "spawn_suite.py"
    )
    loaded["spawn_split"] = _load(
        f"{PACKAGE}.training.spawn_split", TRAINING_DIR / "spawn_split.py"
    )
    loaded["spawn_split_repair"] = _load(
        f"{PACKAGE}.training.spawn_split_repair", TRAINING_DIR / "spawn_split_repair.py"
    )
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
    current = {
        path.relative_to(ROOT).as_posix(): path
        for path in (ROOT / "environment").rglob("*") if path.is_file()
    }
    missing = set(expected) - set(current)
    extra = set(current) - set(expected)
    mismatch = [
        relative for relative in set(expected) & set(current)
        if _sha256(current[relative]) != expected[relative]
    ]
    return {
        "snapshot_sha256": _sha256(snapshot),
        "file_count": len(current),
        "total_bytes": sum(path.stat().st_size for path in current.values()),
        "missing_count": len(missing), "extra_count": len(extra),
        "duplicate_count": duplicate, "malformed_count": malformed,
        "mismatch_count": len(mismatch),
        "issue_count": len(missing) + len(extra) + duplicate + malformed + len(mismatch),
    }


def _same_or_descendant(candidate: Path, root: Path) -> bool:
    try:
        candidate_text = os.path.normcase(str(candidate.resolve(strict=False)))
        root_text = os.path.normcase(str(root.resolve(strict=False)))
        return os.path.commonpath((candidate_text, root_text)) == root_text
    except ValueError:
        return False


def _vendor_modules() -> list[str]:
    return sorted(
        name for name in sys.modules
        if name == "marl_explore" or name.startswith("marl_explore.")
    )


def _tensor_fingerprint(tensor: torch.Tensor) -> str:
    with torch.no_grad():
        canonical = tensor.to(device="cpu", copy=True).contiguous()
    digest = hashlib.sha256()
    dtype = str(canonical.dtype).encode("ascii")
    digest.update(len(dtype).to_bytes(8, "big"))
    digest.update(dtype)
    digest.update(canonical.ndim.to_bytes(8, "big"))
    for dimension in canonical.shape:
        digest.update(int(dimension).to_bytes(8, "big"))
    digest.update(bytes(canonical.untyped_storage()))
    return digest.hexdigest()


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True)
    parser.add_argument("--target-id", required=True)
    parser.add_argument("--reserve-rank", required=True, type=int)
    parser.add_argument("--capture-id", required=True)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--output", required=True)
    return parser.parse_args()


def _candidate_diagnostic(snapshot: object) -> dict[str, object]:
    real = snapshot.candidate_slot_mask[0].bool()
    valid = snapshot.candidate_valid_mask[0].bool()
    reachable = snapshot.pair_features[0, :, :, 3].bool()
    reachable_real = reachable & real[None, :]
    expected_valid = reachable_real
    per_robot = [int(value) for value in valid.sum(dim=1).cpu().tolist()]
    reachable_per_robot = [int(value) for value in reachable_real.sum(dim=1).cpu().tolist()]
    slots = int(real.sum().item())
    edges = int(valid.sum().item())
    reasons: list[str] = []
    if slots < 1:
        reasons.append("no_real_candidate_slots")
    if edges < 4:
        reasons.append("total_valid_candidate_edges_below_4")
    reasons.extend(
        f"robot_{index}_zero_valid_real_candidates"
        for index, value in enumerate(per_robot) if value < 1
    )
    return {
        "candidate_contract_passed": not reasons,
        "candidate_contract_failure_reasons": reasons,
        "candidate_slot_count": slots,
        "candidate_valid_edge_count": edges,
        "valid_candidate_count_per_robot": per_robot,
        "reachable_candidate_count_per_robot": reachable_per_robot,
        "zero_valid_robot_indices": [index for index, value in enumerate(per_robot) if value == 0],
        "zero_reachable_robot_indices": [index for index, value in enumerate(reachable_per_robot) if value == 0],
        "valid_mask_equals_real_and_reachable_check": {
            "matches": bool(torch.equal(valid, expected_valid)),
            "mismatch_count": int((valid != expected_valid).sum().item()),
        },
    }


def main() -> int:
    args = _args()
    if args.seed != 2026072010 or os.environ.get("PYTHONHASHSEED") != "2026072010":
        raise RuntimeError("capture requires seed and PYTHONHASHSEED 2026072010")
    if not sys.dont_write_bytecode or os.environ.get("PYTHONDONTWRITEBYTECODE") != "1":
        raise RuntimeError("capture requires python -B and PYTHONDONTWRITEBYTECODE=1")
    if _vendor_modules():
        raise RuntimeError("fresh capture process must begin without vendor modules")
    if not torch.cuda.is_available():
        raise RuntimeError("TASK-016B reset capture requires CUDA")

    plan_path = Path(args.plan).resolve(strict=True)
    output_path = Path(args.output).resolve(strict=False)
    raw_root = (ROOT / "docs" / "research" / "logs" / "raw").resolve(strict=True)
    task_root = output_path.parent.parent
    if (
        not _same_or_descendant(output_path, raw_root)
        or output_path.suffix != ".json"
        or output_path.parent.name not in ("attempts", "repeats")
        or not task_root.name.startswith("TASK-016B_training-validation-spawn-split-v2_")
        or plan_path.parent != task_root
    ):
        raise RuntimeError("capture and plan must be inside the one TASK-016B raw directory")
    if output_path.exists() or output_path.with_name(output_path.name + ".tmp").exists():
        raise RuntimeError(f"immutable capture path must be absent: {output_path}")

    modules = _load_modules()
    repair = modules["spawn_split_repair"]
    plan = repair.strict_load_json(plan_path)
    embedded_hash = plan.get("plan_sha256")
    canonical_plan = dict(plan)
    canonical_plan.pop("plan_sha256", None)
    if embedded_hash != repair._canonical_sha256(canonical_plan):
        raise RuntimeError("repair plan canonical hash mismatch")
    if args.target_id not in repair.TARGET_CONTRACT:
        raise RuntimeError("unexpected replacement target")
    _, expected_stratum = repair.TARGET_CONTRACT[args.target_id]
    matches = [
        item for item in plan["reserve_order"][expected_stratum]
        if int(item["reserve_rank"]) == args.reserve_rank
    ]
    if len(matches) != 1:
        raise RuntimeError("reserve rank must resolve exactly once in target stratum")
    candidate = matches[0]
    primary_capture_id = f"{args.target_id}_rank{args.reserve_rank:04d}"
    if output_path.parent.name == "attempts":
        if args.capture_id != primary_capture_id:
            raise RuntimeError("primary capture ID does not match target and reserve rank")
    elif args.capture_id != f"{args.target_id}_repeat" or args.target_id not in repair.REPEAT_IDS:
        raise RuntimeError("repeat capture ID must be TR102_repeat or VA048_repeat")

    pre_integrity = _verify_vendor()
    if pre_integrity["issue_count"] != 0:
        raise RuntimeError(f"vendor pre-integrity failed: {pre_integrity}")
    split = repair.strict_load_json(ROOT / plan["v1"]["path"])
    map_pgm = (ROOT / split["map"]["pgm"]).resolve(strict=True)
    map_yaml = (ROOT / split["map"]["yaml"]).resolve(strict=True)
    environment_root = (ROOT / "environment").resolve(strict=True)
    runtime_parent = (ROOT / "isaac_marl" / ".task_runtime").resolve(strict=False)
    sandbox = (runtime_parent / f"TASK-016B_{args.capture_id}_{os.getpid()}").resolve(strict=False)
    if sandbox.exists() or not _same_or_descendant(sandbox, runtime_parent):
        raise RuntimeError("transient sandbox must be fresh and bounded")

    boundary_module = modules["boundary"]
    reset_module = modules["runtime_reset"]
    assignment_module = modules["assignment_strategy"]
    outputs = boundary_module.MutableOutputRoots(
        cache=sandbox / "cache", runs=sandbox / "runs",
        checkpoints=sandbox / "checkpoints", results=sandbox / "results",
        plots=sandbox / "plots", temporary=sandbox / "temporary",
    )
    boundary = boundary_module.VendorAdapterConfig(
        repository_root=ROOT, environment_root=environment_root,
        map_inputs=(map_pgm, map_yaml), mutable_outputs=outputs,
    ).resolve_and_validate()
    reset_config = reset_module.VendorResetConfig(
        boundary=boundary, map_pgm=map_pgm, map_yaml=map_yaml,
        spawns=tuple(tuple(float(value) for value in point) for point in candidate["spawns"]),
        num_envs=1, device="cuda:0", cell=0.10,
        expected_robot_count=4, expected_candidate_count=32,
    )
    protected_paths = {
        "boundary.py": ADAPTER_DIR / "boundary.py",
        "observation_snapshot.py": ADAPTER_DIR / "observation_snapshot.py",
        "runtime_reset.py": ADAPTER_DIR / "runtime_reset.py",
        "assignment_strategy.py": EVALUATION_DIR / "assignment_strategy.py",
        "spawn_suite.py": EVALUATION_DIR / "spawn_suite.py",
        "spawn_split.py": TRAINING_DIR / "spawn_split.py",
        "spawn_split_repair.py": TRAINING_DIR / "spawn_split_repair.py",
        "capture_training_spawn_repair_candidate.py": Path(__file__).resolve(),
    }
    protected_hashes = {name: _sha256(path) for name, path in protected_paths.items()}
    original_sys_path = list(sys.path)
    original_marl_base = os.environ.get("MARL_BASE")
    original_bytecode = sys.dont_write_bytecode
    result = reachable = None
    cache_artifacts: list[dict[str, object]] = []
    error: BaseException | None = None
    try:
        result = reset_module.capture_vendor_reset_snapshot(reset_config)
        cache_files = sorted(path for path in Path(result.cache_root).rglob("*") if path.is_file())
        if len(cache_files) != 1 or cache_files[0].suffix != ".pt":
            raise RuntimeError(f"expected exactly one reachable cache tensor: {cache_files}")
        for path in cache_files:
            cache_artifacts.append({
                "path": path.relative_to(sandbox).as_posix(),
                "bytes": path.stat().st_size, "sha256": _sha256(path),
            })
        reachable = torch.load(cache_files[0], map_location="cpu", weights_only=True)
        if not isinstance(reachable, torch.Tensor) or reachable.dtype != torch.bool or reachable.ndim != 2:
            raise RuntimeError("reachable cache must contain one rank-2 boolean tensor")
    except BaseException as exc:
        error = exc

    payload = None
    if result is not None and reachable is not None:
        snapshot = result.snapshot
        fields = assignment_module.SNAPSHOT_FINGERPRINT_FIELDS
        payload = {
            "schema_version": repair.CAPTURE_SCHEMA_VERSION,
            "task_id": "TASK-016B", "split_id": repair.SPLIT_ID,
            "target_scenario_id": args.target_id,
            "scenario_id": args.target_id, "capture_id": args.capture_id,
            "split": repair.TARGET_CONTRACT[args.target_id][0], "stratum": expected_stratum,
            "reserve_rank": args.reserve_rank,
            "candidate_scenario_sha256": candidate["scenario_sha256"],
            "scenario_sha256": candidate["scenario_sha256"], "spawns": candidate["spawns"],
            "artifact_path": output_path.relative_to(ROOT).as_posix(),
            "protocol": {
                "scenario_id": args.target_id, "target_scenario_id": args.target_id,
                "capture_id": args.capture_id, "split": repair.TARGET_CONTRACT[args.target_id][0],
                "stratum": expected_stratum, "reserve_rank": args.reserve_rank,
                "spawns": candidate["spawns"], "seed": args.seed, "num_envs": 1,
                "expected_robot_count": 4, "expected_candidate_count": 32,
                "cell": 0.10, "device": "cuda:0", "device_type": "cuda",
                "constructor_internal_resets": 1, "explicit_resets": 0,
                "get_obs_calls": 1, "external_steps": 0,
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
                "gpu_name": torch.cuda.get_device_name(0), "selected_device": "cuda:0",
                "torch_num_threads": torch.get_num_threads(),
                "torch_num_interop_threads": torch.get_num_interop_threads(),
                "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
                "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
                "PYTHONHASHSEED": os.environ.get("PYTHONHASHSEED"),
                "bytecode_disabled": sys.dont_write_bytecode,
            },
            "initial_decision_fingerprint": assignment_module.fingerprint_candidate_decision_snapshot(snapshot),
            "field_fingerprints": {
                name: _tensor_fingerprint(getattr(snapshot, name)) for name in fields
            },
            "source_observation_schema": {
                "shapes": {name: list(shape) for name, shape in result.source_observation_shapes},
                "dtypes": {name: dtype for name, dtype in result.source_observation_dtypes},
                "device": result.source_observation_device,
            },
            "projected_snapshot_schema": {
                name: {
                    "shape": list(getattr(snapshot, name).shape),
                    "dtype": str(getattr(snapshot, name).dtype),
                    "device": str(getattr(snapshot, name).device),
                }
                for name in fields
            },
            "reachable_cache": {
                "shape": list(reachable.shape), "cell_count": int(reachable.sum().item()),
                "area_m2": float(reachable.sum().item() * 0.01),
                "tensor_sha256": hashlib.sha256(bytes(reachable.contiguous().untyped_storage())).hexdigest(),
                "artifact_metadata": cache_artifacts,
            },
            "module_origins": [
                {"module": name, "origin": origin} for name, origin in result.module_origins
            ],
            "vendor_pre_integrity": pre_integrity,
            **_candidate_diagnostic(snapshot),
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
        "sandbox_removed": not sandbox.exists(),
        "runtime_parent_removed_if_empty": not runtime_parent.exists(),
        "vendor_modules_after_close": _vendor_modules(),
        "sys_path_restored": sys.path == original_sys_path,
        "MARL_BASE_restored": os.environ.get("MARL_BASE") == original_marl_base,
        "bytecode_state_restored": sys.dont_write_bytecode == original_bytecode,
    }
    if (
        post_integrity["issue_count"] != 0
        or not all(cleanup[name] for name in (
            "sandbox_removed", "sys_path_restored", "MARL_BASE_restored", "bytecode_state_restored"
        ))
        or cleanup["vendor_modules_after_close"]
    ):
        error = RuntimeError(f"post-capture integrity or cleanup failed: {post_integrity}, {cleanup}")
    if error is not None or payload is None:
        print(json.dumps({
            "status": "FAILED", "target_scenario_id": args.target_id,
            "reserve_rank": args.reserve_rank,
            "error_type": type(error).__name__ if error else "UnknownError",
            "error_message": str(error) if error else "no capture payload",
            "sandbox_removed": cleanup["sandbox_removed"],
            "vendor_issue_count": post_integrity["issue_count"],
        }, sort_keys=True, allow_nan=False))
        return 1
    payload["vendor_post_integrity"] = post_integrity
    payload["cleanup"] = cleanup
    repair.atomic_write_json(output_path, payload)
    print(json.dumps({
        "status": "PASS", "target_scenario_id": args.target_id,
        "capture_id": args.capture_id, "reserve_rank": args.reserve_rank,
        "candidate_contract_passed": payload["candidate_contract_passed"],
        "candidate_contract_failure_reasons": payload["candidate_contract_failure_reasons"],
        "candidate_slot_count": payload["candidate_slot_count"],
        "candidate_valid_edge_count": payload["candidate_valid_edge_count"],
        "valid_candidate_count_per_robot": payload["valid_candidate_count_per_robot"],
        "complete_fingerprint": payload["initial_decision_fingerprint"],
        "output": output_path.relative_to(ROOT).as_posix(),
        "bytes": output_path.stat().st_size, "sha256": _sha256(output_path),
        "sandbox_removed": cleanup["sandbox_removed"],
        "vendor_issue_count": post_integrity["issue_count"],
    }, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
