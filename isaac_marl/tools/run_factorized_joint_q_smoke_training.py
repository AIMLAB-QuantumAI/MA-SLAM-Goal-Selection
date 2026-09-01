"""Execute the single bounded TASK-018 real-environment smoke training."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import random
import shutil
import sys
from types import ModuleType

import numpy as np
import torch


ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "isaac_marl/isaac_marl"
NAMESPACE = "task018_training_runtime"
V2_PATH = ROOT / "isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v2.json"
V2_SHA256 = "192024c3dfc6b7d4b05591b6e6c136d9e7040cd7f6dc41563ca72d589c1d13c4"
VENDOR_SNAPSHOT = ROOT / "docs/vendor/environment_snapshot.sha256"
ENVIRONMENT_ROOT = ROOT / "environment"
MODEL_CONFIG_PATH = ROOT / "isaac_marl/configs/active_exploration/factorized_joint_q_v1.json"
SMOKE_CONFIG_PATH = ROOT / "isaac_marl/configs/active_exploration/factorized_joint_q_smoke_v1.json"
RUNTIME_PARENT = ROOT / "isaac_marl/.task_runtime"
SEEDS = {
    "environment_reset": 2026072010,
    "model_initialization": 2026072118,
    "exploration": 2026072119,
    "replay": 2026072120,
    "validation_inference": 2026072121,
    "probe": 2026072122,
}
PROTECTED_PATHS = (
    "isaac_marl/isaac_marl/integrations/rrt_marl_vendor/boundary.py",
    "isaac_marl/isaac_marl/integrations/rrt_marl_vendor/observation_snapshot.py",
    "isaac_marl/isaac_marl/integrations/rrt_marl_vendor/runtime_reset.py",
    "isaac_marl/isaac_marl/integrations/rrt_marl_vendor/runtime_session.py",
    "isaac_marl/isaac_marl/goal_assignment/exact_matching.py",
    "isaac_marl/isaac_marl/goal_assignment/matching_problem.py",
    "isaac_marl/isaac_marl/goal_assignment/greedy_sequential.py",
    "isaac_marl/isaac_marl/evaluation/assignment_strategy.py",
    "isaac_marl/isaac_marl/evaluation/heuristic_rollout.py",
    "isaac_marl/isaac_marl/learning/factorized_joint_q.py",
    "isaac_marl/isaac_marl/learning/joint_q_learning.py",
    "isaac_marl/configs/active_exploration/factorized_joint_q_v1.json",
    "docs/research/audits/TASK-017_FACTORIZED_JOINT_Q_CONTRACT.md",
)


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name); module.__path__ = [str(path)]; module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None: raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module
    spec.loader.exec_module(module); return module


def _modules() -> dict[str, ModuleType]:
    _namespace(NAMESPACE, PROJECT)
    for package in ("goal_assignment", "integrations", "learning", "training"):
        _namespace(f"{NAMESPACE}.{package}", PROJECT / package)
    _namespace(f"{NAMESPACE}.integrations.rrt_marl_vendor", PROJECT / "integrations/rrt_marl_vendor")
    result = {}
    result["exact"] = _load(f"{NAMESPACE}.goal_assignment.exact_matching", PROJECT / "goal_assignment/exact_matching.py")
    result["matching"] = _load(f"{NAMESPACE}.goal_assignment.matching_problem", PROJECT / "goal_assignment/matching_problem.py")
    result["snapshot"] = _load(f"{NAMESPACE}.integrations.rrt_marl_vendor.observation_snapshot", PROJECT / "integrations/rrt_marl_vendor/observation_snapshot.py")
    result["boundary"] = _load(f"{NAMESPACE}.integrations.rrt_marl_vendor.boundary", PROJECT / "integrations/rrt_marl_vendor/boundary.py")
    result["reset"] = _load(f"{NAMESPACE}.integrations.rrt_marl_vendor.runtime_reset", PROJECT / "integrations/rrt_marl_vendor/runtime_reset.py")
    result["session"] = _load(f"{NAMESPACE}.integrations.rrt_marl_vendor.runtime_session", PROJECT / "integrations/rrt_marl_vendor/runtime_session.py")
    result["network"] = _load(f"{NAMESPACE}.learning.factorized_joint_q", PROJECT / "learning/factorized_joint_q.py")
    result["learning"] = _load(f"{NAMESPACE}.learning.joint_q_learning", PROJECT / "learning/joint_q_learning.py")
    result["smoke"] = _load(f"{NAMESPACE}.training.factorized_joint_q_smoke", PROJECT / "training/factorized_joint_q_smoke.py")
    return result


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""): digest.update(chunk)
    return digest.hexdigest()


def _json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists(): raise RuntimeError(f"artifact path exists: {path}")
    text = json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n"
    temporary.write_text(text, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


def _verify_vendor() -> dict[str, object]:
    expected: dict[str, str] = {}; duplicate = 0; malformed = 0
    for line in VENDOR_SNAPSHOT.read_text(encoding="utf-8-sig").splitlines():
        if not line: continue
        parts = line.split("  ", 1)
        if len(parts) != 2 or len(parts[0]) != 64: malformed += 1; continue
        digest, relative = parts
        if relative in expected: duplicate += 1
        expected[relative] = digest
    actual_paths = sorted(path.relative_to(ROOT).as_posix() for path in ENVIRONMENT_ROOT.rglob("*") if path.is_file())
    missing = sorted(set(expected) - set(actual_paths)); extra = sorted(set(actual_paths) - set(expected))
    mismatch = []
    for relative in sorted(set(expected) & set(actual_paths)):
        if _sha(ROOT / relative) != expected[relative]: mismatch.append(relative)
    total_bytes = sum((ROOT / relative).stat().st_size for relative in actual_paths)
    return {
        "snapshot_sha256": _sha(VENDOR_SNAPSHOT), "file_count": len(actual_paths),
        "total_bytes": total_bytes, "missing": missing, "extra": extra,
        "duplicate_count": duplicate, "malformed_count": malformed,
        "mismatch": mismatch,
        "issue_count": len(missing) + len(extra) + duplicate + malformed + len(mismatch),
    }


def _reset_environment_seed() -> None:
    seed = SEEDS["environment_reset"]
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.cuda.manual_seed_all(seed)


def _vendor_modules() -> list[str]:
    return sorted(name for name in sys.modules if name == "marl_explore" or name.startswith("marl_explore."))


def _cleanup_sandbox(path: Path) -> None:
    resolved = path.resolve(strict=False); parent = RUNTIME_PARENT.resolve(strict=False)
    if os.path.commonpath((str(resolved), str(parent))) != str(parent): raise RuntimeError("unsafe sandbox cleanup")
    if resolved.exists(): shutil.rmtree(resolved)
    if RUNTIME_PARENT.exists() and not any(RUNTIME_PARENT.iterdir()): RUNTIME_PARENT.rmdir()


def _aggregate(values: list[float]) -> dict[str, float]:
    if not values: return {"min": 0.0, "max": 0.0, "mean": 0.0, "first": 0.0, "last": 0.0}
    if not all(math.isfinite(x) for x in values): raise RuntimeError("non-finite aggregate")
    return {"min": min(values), "max": max(values), "mean": sum(values) / len(values), "first": values[0], "last": values[-1]}


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--experiment-id", required=True)
    args = parser.parse_args()
    if args.experiment_id != "EXP-004": raise RuntimeError("experiment-id must be EXP-004")
    if not sys.dont_write_bytecode or os.environ.get("PYTHONDONTWRITEBYTECODE") != "1": raise RuntimeError("bytecode must be disabled")
    if os.environ.get("PYTHONHASHSEED") != str(SEEDS["environment_reset"]): raise RuntimeError("PYTHONHASHSEED mismatch")
    if not torch.cuda.is_available(): raise RuntimeError("CUDA is required")
    if list((ROOT / "runs/active_exploration/factorized_joint_q_smoke").glob("EXP-004_*")) or list((ROOT / "results/active_exploration/factorized_joint_q_smoke").glob("EXP-004_*")):
        raise RuntimeError("EXP-004 output already exists")
    if _sha(V2_PATH) != V2_SHA256: raise RuntimeError("V2 hash mismatch")
    pre_vendor = _verify_vendor()
    if pre_vendor["issue_count"] or pre_vendor["file_count"] != 207 or pre_vendor["total_bytes"] != 190884990:
        raise RuntimeError(f"vendor pre-integrity failed: {pre_vendor}")
    modules = _modules(); smoke = modules["smoke"]; network_module = modules["network"]; learning = modules["learning"]
    v2 = _json(V2_PATH); selected = smoke.select_smoke_scenarios(v2)
    token = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    run_root = ROOT / f"runs/active_exploration/factorized_joint_q_smoke/EXP-004_{token}"
    result_root = ROOT / f"results/active_exploration/factorized_joint_q_smoke/EXP-004_{token}"
    if run_root.exists() or result_root.exists(): raise RuntimeError("selected output root exists")
    config = smoke.FactorizedJointQSmokeConfig()
    model_config = network_module.FactorizedJointQNetworkConfig()
    protected = {path: _sha(ROOT / path) for path in PROTECTED_PATHS}
    plan = {
        "schema_version": "factorized-joint-q-smoke-training-plan-v1",
        "task_id": "TASK-018", "experiment_id": "EXP-004", "smoke_token": token,
        "split_provenance": {"path": V2_PATH.relative_to(ROOT).as_posix(), "file_sha256": _sha(V2_PATH), "split_id": v2["split_id"], "split_sha256": v2["split_sha256"]},
        "vendor_snapshot": {"path": VENDOR_SNAPSHOT.relative_to(ROOT).as_posix(), **pre_vendor},
        "protected_code_hashes": protected,
        "factorized_q_config": {"path": MODEL_CONFIG_PATH.relative_to(ROOT).as_posix(), "sha256": _sha(MODEL_CONFIG_PATH)},
        "smoke_config": {"path": SMOKE_CONFIG_PATH.relative_to(ROOT).as_posix(), "sha256": _sha(SMOKE_CONFIG_PATH), "values": smoke.config_as_dict(config)},
        "model_config": asdict(model_config),
        "learning_config": {"gamma": 0.99, "loss": "mean_squared_td_error", "target_method": "standard_target_network_max", "double_dqn": False},
        "seed_roles": SEEDS,
        "training_scenarios": list(selected["training"]), "validation_scenarios": list(selected["validation"]),
        "training_episode_schedule": [{"episode_index": index, "cycle_index": index // 6, **scenario} for index, scenario in enumerate(selected["schedule"])],
        "collector_horizon": 12,
        "replay_contract": {"capacity": 256, "storage_device": "cpu", "sampling": "uniform_without_replacement", "replacement": "FIFO", "batch_size": 16, "warmup": 16, "stores_matching_columns": True},
        "optimizer_contract": {"name": "torch.optim.Adam", "learning_rate": 1e-4, "betas": [0.9, 0.999], "epsilon": 1e-8, "weight_decay": 0.0, "maximum_updates": 48, "updates_per_transition": 1, "gradient_clip_global_norm": 10.0},
        "epsilon_schedule": {"start": 1.0, "end": 0.2, "decay_transitions": 64, "formula": "1 + min(t/63,1)*(0.2-1)"},
        "target_schedule": {"hard_sync_interval_updates": 8, "sync_updates": [8, 16, 24, 32, 40, 48], "expected_syncs": 6},
        "checkpoint_schema": smoke.CHECKPOINT_SCHEMA,
        "validation_protocol": {"scenarios": list(smoke.VALIDATION_SYMBOLS), "maximum_decisions": 12, "epsilon": 0.0, "optimizer_steps": 0, "checkpoint_selection": False},
        "pass_criteria": {"minimum_transitions": 64, "optimizer_updates": 48, "target_syncs": 6, "invalid_assignments": 0, "finite": True},
        "limitations": ["smoke qualification only", "one fixed map", "small outcome-blind subset", "unary additive Q", "standard target-max overestimation risk", "no performance or convergence claim"],
        "no_held_out_policy": "TASK-014 and POHANG-SPAWN-EVAL-V1 are forbidden for training, validation, selection, and reporting",
        "runtime": {"python": sys.executable, "python_version": platform.python_version(), "torch": torch.__version__, "cuda": True, "gpu": torch.cuda.get_device_name(0), "device": "cuda:0", "torch_num_threads": torch.get_num_threads(), "torch_num_interop_threads": torch.get_num_interop_threads(), "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"), "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS")},
    }
    plan_path = run_root / "training_plan.json"; _write_json_atomic(plan_path, plan)
    plan_sha = _sha(plan_path)
    transition_path = run_root / "transition_trace.jsonl"; update_path = run_root / "update_trace.jsonl"
    transition_stream = transition_path.open("x", encoding="utf-8", newline="\n")
    update_stream = update_path.open("x", encoding="utf-8", newline="\n")
    torch.manual_seed(SEEDS["model_initialization"]); torch.cuda.manual_seed_all(SEEDS["model_initialization"])
    device = torch.device("cuda:0")
    online = network_module.FactorizedJointQNetwork(model_config).to(device)
    target = learning.create_frozen_target_network(online)
    optimizer = torch.optim.Adam(online.parameters(), lr=config.learning_rate, betas=config.adam_betas, eps=config.adam_epsilon, weight_decay=config.weight_decay)
    optimizer_objects = 1
    replay = smoke.FactorizedJointQReplayBuffer(capacity=config.replay_capacity, robot_count=4, candidate_count=32)
    exploration_generator = torch.Generator(device="cuda").manual_seed(SEEDS["exploration"])
    replay_generator = torch.Generator(device="cpu").manual_seed(SEEDS["replay"])
    initial_fp = smoke.fingerprint_model_state(online)
    map_pgm = ROOT / v2["map"]["pgm"]; map_yaml = ROOT / v2["map"]["yaml"]
    episodes = []; all_updates = []; integrity_checks = []
    try:
        for episode_index, scenario in enumerate(selected["schedule"]):
            sandbox = RUNTIME_PARENT / f"TASK-018_{token}_train_{episode_index:02d}_{scenario['scenario_id']}_{os.getpid()}"
            if sandbox.exists(): raise RuntimeError(f"sandbox exists: {sandbox}")
            outputs = modules["boundary"].MutableOutputRoots(cache=sandbox / "cache", runs=sandbox / "runs", checkpoints=sandbox / "checkpoints", results=sandbox / "results", plots=sandbox / "plots", temporary=sandbox / "temporary")
            boundary = modules["boundary"].VendorAdapterConfig(repository_root=ROOT, environment_root=ENVIRONMENT_ROOT, map_inputs=(map_pgm, map_yaml), mutable_outputs=outputs).resolve_and_validate()
            reset_config = modules["reset"].VendorResetConfig(boundary=boundary, map_pgm=map_pgm, map_yaml=map_yaml, spawns=tuple(tuple(float(x) for x in point) for point in scenario["spawns"]), num_envs=1, device="cuda:0", cell=0.10, expected_robot_count=4, expected_candidate_count=32)
            def factory(config_value: object = reset_config) -> object:
                _reset_environment_seed()
                return modules["session"].open_vendor_environment_session(config_value)
            error = None
            try:
                episode = smoke.run_factorized_joint_q_smoke_episode(factory, online, target, optimizer, replay, exploration_generator, replay_generator, scenario=scenario, cycle_index=episode_index // 6, episode_index=episode_index, global_transition_offset=sum(item["decisions"] for item in episodes), optimizer_update_offset=len(all_updates), device=device, config=config)
                for item in episode.transitions:
                    transition_stream.write(smoke.strict_json_dumps(item) + "\n"); transition_stream.flush()
                for local_update_index, update in enumerate(episode.updates):
                    transition_for_update = episode.transitions[len(episode.transitions) - len(episode.updates) + local_update_index]
                    record = asdict(update); record["global_transition_index"] = transition_for_update["global_transition_index"]; record["replay_size"] = transition_for_update["replay_size_after_append"]
                    update_stream.write(smoke.strict_json_dumps(record) + "\n"); update_stream.flush()
                all_updates.extend(episode.updates)
                episodes.append({"episode_index": episode_index, "cycle_index": episode_index // 6, "scenario_id": scenario["scenario_id"], "stratum": scenario["stratum"], "decisions": episode.decisions, "end_reason": "environment_done" if episode.environment_done else "collector_horizon", "team_return": episode.team_return, "final_coverage": episode.transitions[-1]["coverage"][0], "distance": sum(sum(item["distance_per_robot"]) for item in episode.transitions), "collision_robot_events": sum(sum(bool(x) for x in item["collision_mask"]) for item in episode.transitions)})
            except BaseException as exc:
                error = exc
            finally:
                _cleanup_sandbox(sandbox)
            if _vendor_modules(): raise RuntimeError(f"vendor modules remained after episode {episode_index}: {_vendor_modules()}")
            check = _verify_vendor(); integrity_checks.append({"stage": f"after_training_episode_{episode_index:02d}", "issue_count": check["issue_count"], "file_count": check["file_count"], "total_bytes": check["total_bytes"]})
            if check["issue_count"] or error is not None:
                if error is not None: raise error
                raise RuntimeError(f"vendor integrity failed after episode {episode_index}")
    finally:
        transition_stream.close(); update_stream.close()
    transitions = sum(item["decisions"] for item in episodes)
    syncs = sum(update.target_sync_occurred for update in all_updates)
    if len(episodes) != 18 or transitions < 64 or len(all_updates) != 48 or syncs != 6:
        raise RuntimeError(f"bounded smoke counts incomplete: episodes={len(episodes)}, transitions={transitions}, updates={len(all_updates)}, syncs={syncs}")
    final_fp = smoke.fingerprint_model_state(online); target_fp = smoke.fingerprint_model_state(target)
    if initial_fp == final_fp or final_fp != target_fp: raise RuntimeError("final parameter-change/target equality contract failed")
    optimizer_fp = smoke.fingerprint_optimizer_state(optimizer)
    probe = smoke.build_checkpoint_probe(online, seed=SEEDS["probe"])
    checkpoint_path = run_root / "checkpoint_final.pt"
    checkpoint_payload = {
        "schema_version": smoke.CHECKPOINT_SCHEMA, "task_id": "TASK-018", "experiment_id": "EXP-004", "model_id": "FACTORIZED-MATCHING-JOINT-Q-V1",
        "model_config": asdict(model_config), "learning_config": plan["learning_config"], "smoke_trainer_config": smoke.config_as_dict(config),
        "v2_split_provenance": plan["split_provenance"], "training_plan_sha256": plan_sha,
        "online_state_dict": online.state_dict(), "target_state_dict": target.state_dict(), "optimizer_state_dict": optimizer.state_dict(),
        "environment_transition_count": transitions, "optimizer_update_count": len(all_updates), "target_sync_count": syncs,
        "replay_metadata": replay.metadata(), "seed_roles": SEEDS, "scenario_schedule": [item["scenario_id"] for item in selected["schedule"]],
        "initial_online_parameter_fingerprint": initial_fp, "final_online_parameter_fingerprint": final_fp,
        "target_parameter_fingerprint": target_fp, "optimizer_state_fingerprint": optimizer_fp, "checkpoint_probe": probe,
    }
    checkpoint_file = smoke.save_factorized_joint_q_checkpoint(checkpoint_path, checkpoint_payload)
    checkpoint_manifest = {"schema_version": "factorized-joint-q-smoke-checkpoint-manifest-v1", "checkpoint": checkpoint_file, "online_state_fingerprint": final_fp, "target_state_fingerprint": target_fp, "optimizer_state_fingerprint": optimizer_fp, "training_plan_sha256": plan_sha, "probe": probe}
    _write_json_atomic(run_root / "checkpoint_manifest.json", checkpoint_manifest)
    losses = [item.loss for item in all_updates]
    summary = {
        "execution_valid": True, "task_id": "TASK-018", "experiment_id": "EXP-004", "smoke_token": token,
        "scenario_subset": {"training": list(selected["training"]), "validation": list(selected["validation"])},
        "episode_schedule": [item["scenario_id"] for item in selected["schedule"]], "episode_records": episodes,
        "episodes_completed": len(episodes), "environment_transitions": transitions,
        "replay": replay.metadata(), "optimizer_updates": len(all_updates), "optimizer_objects": optimizer_objects,
        "backward_calls": len(all_updates), "target_sync_count": syncs, "finite_update_count": sum(item.nan_inf_count == 0 for item in all_updates),
        "loss": _aggregate(losses),
        "q_td_statistics": {"predicted_joint_q_mean": _aggregate([item.predicted_joint_q["mean"] for item in all_updates]), "next_max_joint_q_mean": _aggregate([item.next_max_joint_q["mean"] for item in all_updates]), "td_target_mean": _aggregate([item.td_target["mean"] for item in all_updates]), "td_error_mean": _aggregate([item.td_error["mean"] for item in all_updates])},
        "gradient_norms": {"pre_clip": _aggregate([item.pre_clip_gradient_norm for item in all_updates]), "post_clip": _aggregate([item.post_clip_gradient_norm for item in all_updates])},
        "initial_online_parameter_fingerprint": initial_fp, "final_online_parameter_fingerprint": final_fp, "target_parameter_fingerprint": target_fp,
        "online_parameter_change_norm_sum": sum(item.online_parameter_change_norm for item in all_updates),
        "checkpoint": checkpoint_file, "checkpoint_manifest": "checkpoint_manifest.json",
        "sandbox_cleanup": {"all_removed": not RUNTIME_PARENT.exists(), "vendor_modules_remaining": _vendor_modules()},
        "vendor_integrity": {"pre": pre_vendor, "per_episode": integrity_checks, "post": _verify_vendor()},
        "execution_counts": {"training_environments_constructed": 18, "constructor_internal_resets": 18, "explicit_resets": 0, "training_external_steps": transitions, "training_episodes": 18, "optimizer_objects": 1, "optimizer_steps": 48, "backward_calls": 48, "target_syncs": 6, "checkpoints_saved": 1},
        "limitations": plan["limitations"],
    }
    if summary["vendor_integrity"]["post"]["issue_count"]: raise RuntimeError("final vendor integrity failed")
    _write_json_atomic(run_root / "training_summary.json", summary)
    exact_files = sorted(path.name for path in run_root.iterdir())
    expected = sorted(["training_plan.json", "transition_trace.jsonl", "update_trace.jsonl", "training_summary.json", "checkpoint_final.pt", "checkpoint_manifest.json"])
    if exact_files != expected: raise RuntimeError(f"unexpected run artifacts: {exact_files}")
    print(json.dumps({"status": "PASS", "experiment_id": "EXP-004", "smoke_token": token, "run_root": run_root.relative_to(ROOT).as_posix(), "transitions": transitions, "optimizer_updates": len(all_updates), "target_syncs": syncs, "checkpoint_sha256": checkpoint_file["sha256"]}, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
