"""Fresh-process checkpoint load and three-scenario TASK-018 validation."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import random
import shutil
import sys
from types import ModuleType

import numpy as np
import torch


ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "isaac_marl/isaac_marl"
NAMESPACE = "task018_validation_runtime"
ENVIRONMENT_ROOT = ROOT / "environment"
VENDOR_SNAPSHOT = ROOT / "docs/vendor/environment_snapshot.sha256"
V2_PATH = ROOT / "isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v2.json"
V2_SHA256 = "192024c3dfc6b7d4b05591b6e6c136d9e7040cd7f6dc41563ca72d589c1d13c4"
RUNTIME_PARENT = ROOT / "isaac_marl/.task_runtime"
ENVIRONMENT_SEED = 2026072010
VALIDATION_SEED = 2026072121


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name); module.__path__ = [str(path)]; module.__package__ = name; sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None: raise RuntimeError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module); return module


def _modules() -> dict[str, ModuleType]:
    _namespace(NAMESPACE, PROJECT)
    for package in ("goal_assignment", "integrations", "learning", "training"): _namespace(f"{NAMESPACE}.{package}", PROJECT / package)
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


def _verify_vendor() -> dict[str, object]:
    expected = {}; duplicate = malformed = 0
    for line in VENDOR_SNAPSHOT.read_text(encoding="utf-8-sig").splitlines():
        if not line: continue
        parts = line.split("  ", 1)
        if len(parts) != 2 or len(parts[0]) != 64: malformed += 1; continue
        if parts[1] in expected: duplicate += 1
        expected[parts[1]] = parts[0]
    paths = sorted(path.relative_to(ROOT).as_posix() for path in ENVIRONMENT_ROOT.rglob("*") if path.is_file())
    missing = sorted(set(expected) - set(paths)); extra = sorted(set(paths) - set(expected)); mismatch = [p for p in sorted(set(paths) & set(expected)) if _sha(ROOT / p) != expected[p]]
    return {"snapshot_sha256": _sha(VENDOR_SNAPSHOT), "file_count": len(paths), "total_bytes": sum((ROOT / p).stat().st_size for p in paths), "missing": missing, "extra": extra, "duplicate_count": duplicate, "malformed_count": malformed, "mismatch": mismatch, "issue_count": len(missing) + len(extra) + duplicate + malformed + len(mismatch)}


def _write_json_atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True); temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists(): raise RuntimeError(f"validation artifact exists: {path}")
    temporary.write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n"); os.replace(temporary, path)


def _reset_seed() -> None:
    random.seed(ENVIRONMENT_SEED); np.random.seed(ENVIRONMENT_SEED); torch.manual_seed(ENVIRONMENT_SEED); torch.cuda.manual_seed_all(ENVIRONMENT_SEED)


def _cleanup(path: Path) -> None:
    resolved = path.resolve(strict=False); parent = RUNTIME_PARENT.resolve(strict=False)
    if os.path.commonpath((str(resolved), str(parent))) != str(parent): raise RuntimeError("unsafe sandbox cleanup")
    if resolved.exists(): shutil.rmtree(resolved)
    if RUNTIME_PARENT.exists() and not any(RUNTIME_PARENT.iterdir()): RUNTIME_PARENT.rmdir()


def _vendor_modules() -> list[str]: return sorted(name for name in sys.modules if name == "marl_explore" or name.startswith("marl_explore."))


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--experiment-id", required=True); parser.add_argument("--smoke-token", required=True)
    args = parser.parse_args()
    if args.experiment_id != "EXP-004" or not args.smoke_token.endswith("Z"): raise RuntimeError("invalid experiment/token")
    if not sys.dont_write_bytecode or os.environ.get("PYTHONDONTWRITEBYTECODE") != "1" or os.environ.get("PYTHONHASHSEED") != str(ENVIRONMENT_SEED): raise RuntimeError("runtime seed/bytecode contract failed")
    if not torch.cuda.is_available(): raise RuntimeError("CUDA is required")
    run_root = ROOT / f"runs/active_exploration/factorized_joint_q_smoke/EXP-004_{args.smoke_token}"
    result_root = ROOT / f"results/active_exploration/factorized_joint_q_smoke/EXP-004_{args.smoke_token}"
    if not run_root.is_dir() or result_root.exists(): raise RuntimeError("run root missing or validation root exists")
    expected_run_files = sorted(["training_plan.json", "transition_trace.jsonl", "update_trace.jsonl", "training_summary.json", "checkpoint_final.pt", "checkpoint_manifest.json"])
    if sorted(path.name for path in run_root.iterdir()) != expected_run_files: raise RuntimeError("run root has unexpected files")
    if _sha(V2_PATH) != V2_SHA256: raise RuntimeError("V2 hash mismatch")
    pre_vendor = _verify_vendor()
    if pre_vendor["issue_count"] or pre_vendor["file_count"] != 207 or pre_vendor["total_bytes"] != 190884990: raise RuntimeError("vendor pre-validation integrity failed")
    modules = _modules(); smoke = modules["smoke"]
    plan_path = run_root / "training_plan.json"; plan = json.loads(plan_path.read_text(encoding="utf-8")); plan_sha = _sha(plan_path)
    if plan["smoke_token"] != args.smoke_token or plan["split_provenance"]["file_sha256"] != V2_SHA256: raise RuntimeError("plan provenance mismatch")
    model_config = modules["network"].FactorizedJointQNetworkConfig(**plan["model_config"])
    smoke_values = dict(plan["smoke_config"]["values"]); smoke_values["adam_betas"] = tuple(smoke_values["adam_betas"])
    smoke_config = smoke.FactorizedJointQSmokeConfig(**smoke_values)
    device = torch.device("cuda:0")
    online = modules["network"].FactorizedJointQNetwork(model_config).to(device)
    target = modules["learning"].create_frozen_target_network(online)
    optimizer = torch.optim.Adam(online.parameters(), lr=smoke_config.learning_rate, betas=smoke_config.adam_betas, eps=smoke_config.adam_epsilon, weight_decay=smoke_config.weight_decay)
    loaded = smoke.load_factorized_joint_q_checkpoint(run_root / "checkpoint_final.pt", online, target, optimizer, expected_model_config=asdict(model_config), expected_learning_config=plan["learning_config"], expected_smoke_config=smoke.config_as_dict(smoke_config), expected_v2_file_sha256=V2_SHA256, expected_training_plan_sha256=plan_sha)
    manifest = json.loads((run_root / "checkpoint_manifest.json").read_text(encoding="utf-8"))
    if _sha(run_root / "checkpoint_final.pt") != manifest["checkpoint"]["sha256"]: raise RuntimeError("checkpoint file hash mismatch")
    expected_probe = loaded.payload["checkpoint_probe"]; observed_probe = smoke.build_checkpoint_probe(online, seed=expected_probe["seed"])
    probe_valid = observed_probe["input_fingerprint"] == expected_probe["input_fingerprint"] and observed_probe["candidate_q_sha256"] == expected_probe["candidate_q_sha256"] and observed_probe["idle_q_sha256"] == expected_probe["idle_q_sha256"] and observed_probe["selected_matching_columns"] == expected_probe["selected_matching_columns"] and torch.allclose(torch.tensor(observed_probe["selected_joint_q"]), torch.tensor(expected_probe["selected_joint_q"]), rtol=1e-5, atol=1e-6)
    if not probe_valid: raise RuntimeError("checkpoint probe reproduction failed")
    online_before = smoke.fingerprint_model_state(online); target_before = smoke.fingerprint_model_state(target)
    validation_generator = torch.Generator(device="cuda").manual_seed(VALIDATION_SEED)
    v2 = json.loads(V2_PATH.read_text(encoding="utf-8")); map_pgm = ROOT / v2["map"]["pgm"]; map_yaml = ROOT / v2["map"]["yaml"]
    records = []; integrity_checks = []; counters = {"invalid_selection_count": 0, "duplicate_matching_column_count": 0, "duplicate_real_action_count": 0, "wrong_private_idle_count": 0, "nan_inf_count": 0}
    for episode_index, scenario in enumerate(plan["validation_scenarios"]):
        sandbox = RUNTIME_PARENT / f"TASK-018_{args.smoke_token}_validation_{episode_index:02d}_{scenario['scenario_id']}_{os.getpid()}"
        outputs = modules["boundary"].MutableOutputRoots(cache=sandbox / "cache", runs=sandbox / "runs", checkpoints=sandbox / "checkpoints", results=sandbox / "results", plots=sandbox / "plots", temporary=sandbox / "temporary")
        boundary = modules["boundary"].VendorAdapterConfig(repository_root=ROOT, environment_root=ENVIRONMENT_ROOT, map_inputs=(map_pgm, map_yaml), mutable_outputs=outputs).resolve_and_validate()
        config = modules["reset"].VendorResetConfig(boundary=boundary, map_pgm=map_pgm, map_yaml=map_yaml, spawns=tuple(tuple(float(x) for x in point) for point in scenario["spawns"]), num_envs=1, device="cuda:0", cell=0.10, expected_robot_count=4, expected_candidate_count=32)
        decisions = 0; team_return = distance = 0.0; collisions = real_count = idle_count = 0; final_coverage = 0.0; end_reason = "collector_horizon"; error = None
        try:
            _reset_seed()
            with modules["session"].open_vendor_environment_session(config) as session:
                decision = session.current_decision
                if smoke.fingerprint_candidate_decision_snapshot(decision.snapshot) != scenario["expected_initial_decision_fingerprint"]: raise RuntimeError(f"validation fingerprint mismatch {scenario['scenario_id']}")
                for step_index in range(12):
                    online.eval()
                    with torch.no_grad():
                        output = online(decision.snapshot)
                    if not bool(torch.isfinite(output.candidate_q).all() and torch.isfinite(output.idle_q).all()): raise RuntimeError("non-finite validation Q")
                    selection = modules["learning"].select_joint_epsilon_greedy_action(online, decision.snapshot, epsilon=0.0, generator=validation_generator)
                    counts = smoke.validate_selected_matching_columns(decision.snapshot, selection.selected_matching_columns)
                    counters["invalid_selection_count"] += counts["invalid_selected_edge_count"]
                    counters["duplicate_matching_column_count"] += counts["duplicate_matching_column_count"]
                    counters["duplicate_real_action_count"] += counts["duplicate_real_action_count"]
                    counters["wrong_private_idle_count"] += counts["wrong_private_idle_count"]
                    if any(counts.values()): raise RuntimeError(f"invalid validation selection: {counts}")
                    decoded = modules["matching"].DecodedExternalActions(selection.decoded_external_actions, selection.decoded_idle_mask)
                    result = session.step(decision_id=decision.decision_id, decoded_actions=decoded)
                    decisions += 1; team_return += float(result.reward.sum().item()); distance += float(result.metrics.distance.sum().item()); collisions += int(result.metrics.collided.sum().item()); final_coverage = float(result.metrics.coverage.item())
                    real_count += int((selection.selected_matching_columns < 32).sum().item()); idle_count += int((selection.selected_matching_columns >= 32).sum().item())
                    if bool((result.terminated | result.truncated).item()): end_reason = "environment_done"; break
                    decision = result.next_decision
        except BaseException as exc:
            error = exc
        finally:
            _cleanup(sandbox)
        if _vendor_modules(): raise RuntimeError(f"vendor modules remained after validation {episode_index}")
        check = _verify_vendor(); integrity_checks.append({"stage": f"after_validation_episode_{episode_index}", "issue_count": check["issue_count"], "file_count": check["file_count"], "total_bytes": check["total_bytes"]})
        if check["issue_count"] or error is not None:
            if error is not None: raise error
            raise RuntimeError("vendor integrity failed during validation")
        records.append({"episode_index": episode_index, "symbol": scenario["symbol"], "scenario_id": scenario["scenario_id"], "scenario_sha256": scenario["scenario_sha256"], "stratum": scenario["stratum"], "decisions": decisions, "end_reason": end_reason, "final_coverage": final_coverage, "team_return": team_return, "distance": distance, "collision_robot_events": collisions, "real_selections": real_count, "idle_selections": idle_count})
    online_after = smoke.fingerprint_model_state(online); target_after = smoke.fingerprint_model_state(target)
    if online_after != online_before or target_after != target_before or any(counters.values()): raise RuntimeError("validation mutation/selection contract failed")
    post_vendor = _verify_vendor()
    validation = {
        "execution_valid": True, "experiment_id": "EXP-004", "smoke_token": args.smoke_token,
        "checkpoint_round_trip_valid": True,
        "checkpoint_provenance": {"path": (run_root / "checkpoint_final.pt").relative_to(ROOT).as_posix(), "sha256": manifest["checkpoint"]["sha256"], "bytes": manifest["checkpoint"]["bytes"], "training_plan_sha256": plan_sha, "online_state_fingerprint": loaded.online_fingerprint, "target_state_fingerprint": loaded.target_fingerprint, "optimizer_state_fingerprint": loaded.optimizer_fingerprint},
        "probe_reproduction": {"valid": probe_valid, "expected": expected_probe, "observed": observed_probe},
        "optimizer_steps_during_validation": 0, "optimizer_objects": 1, "checkpoint_loads": 1,
        "scenario_records": records,
        "aggregate_descriptive_metrics": {"episodes": 3, "decisions": sum(x["decisions"] for x in records), "mean_final_coverage": sum(x["final_coverage"] for x in records) / 3, "total_team_return": sum(x["team_return"] for x in records), "total_distance": sum(x["distance"] for x in records), "collision_robot_events": sum(x["collision_robot_events"] for x in records), "real_selections": sum(x["real_selections"] for x in records), "idle_selections": sum(x["idle_selections"] for x in records)},
        **counters,
        "online_parameter_fingerprint_before_validation": online_before, "online_parameter_fingerprint_after_validation": online_after,
        "target_parameter_fingerprint_before_validation": target_before, "target_parameter_fingerprint_after_validation": target_after,
        "all_sandboxes_removed": not RUNTIME_PARENT.exists(), "vendor_modules_remaining": _vendor_modules(),
        "vendor_integrity": {"pre": pre_vendor, "per_episode": integrity_checks, "post": post_vendor},
        "execution_counts": {"validation_environments_constructed": 3, "constructor_internal_resets": 3, "explicit_resets": 0, "validation_external_steps": sum(x["decisions"] for x in records), "validation_episodes": 3, "optimizer_steps": 0, "checkpoints_loaded": 1},
        "scientific_limitations": ["model-selection-validation inference only", "no checkpoint selection", "no held-out evaluation", "no baseline comparison", "no performance-improvement or convergence claim", "one fixed map and three scenarios"],
    }
    if post_vendor["issue_count"] or not validation["all_sandboxes_removed"]: raise RuntimeError("final validation cleanup/integrity failed")
    _write_json_atomic(result_root / "validation.json", validation)
    if sorted(path.name for path in result_root.iterdir()) != ["validation.json"]: raise RuntimeError("unexpected validation artifact")
    print(json.dumps({"status": "PASS", "experiment_id": "EXP-004", "smoke_token": args.smoke_token, "validation_root": result_root.relative_to(ROOT).as_posix(), "episodes": 3, "external_steps": validation["aggregate_descriptive_metrics"]["decisions"], "invalid_selection_count": 0, "checkpoint_round_trip_valid": True}, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__": raise SystemExit(main())
