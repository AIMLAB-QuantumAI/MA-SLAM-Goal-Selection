"""Pure persisted-artifact verifier for TASK-018; imports no vendor runtime."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""): digest.update(chunk)
    return digest.hexdigest()


def _reject_constant(value: str) -> object: raise ValueError(f"non-finite JSON constant: {value}")


def _read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    records = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line: raise RuntimeError(f"blank JSONL line {number} in {path}")
        value = json.loads(line, parse_constant=_reject_constant)
        if not isinstance(value, dict): raise RuntimeError(f"JSONL line {number} is not object")
        records.append(value)
    return records


def _aggregate(values: list[float]) -> dict[str, float]:
    if not values or not all(math.isfinite(x) for x in values): raise RuntimeError("empty/non-finite aggregate")
    return {"min": min(values), "max": max(values), "mean": sum(values) / len(values), "first": values[0], "last": values[-1]}


def _same_numbers(observed: dict[str, object], expected: dict[str, float]) -> bool:
    return all(math.isclose(float(observed[key]), value, rel_tol=1e-12, abs_tol=1e-12) for key, value in expected.items())


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--experiment-id", required=True); parser.add_argument("--smoke-token", required=True)
    args = parser.parse_args()
    if args.experiment_id != "EXP-004": raise RuntimeError("experiment-id must be EXP-004")
    run_root = ROOT / f"runs/active_exploration/factorized_joint_q_smoke/EXP-004_{args.smoke_token}"
    validation_root = ROOT / f"results/active_exploration/factorized_joint_q_smoke/EXP-004_{args.smoke_token}"
    expected_run = sorted(["training_plan.json", "transition_trace.jsonl", "update_trace.jsonl", "training_summary.json", "checkpoint_final.pt", "checkpoint_manifest.json"])
    if not run_root.is_dir() or sorted(path.name for path in run_root.iterdir()) != expected_run: raise RuntimeError("run artifact layout mismatch")
    if not validation_root.is_dir() or sorted(path.name for path in validation_root.iterdir()) != ["validation.json"]: raise RuntimeError("validation artifact layout mismatch")
    plan = _read_json(run_root / "training_plan.json"); transitions = _read_jsonl(run_root / "transition_trace.jsonl"); updates = _read_jsonl(run_root / "update_trace.jsonl"); summary = _read_json(run_root / "training_summary.json"); manifest = _read_json(run_root / "checkpoint_manifest.json"); validation = _read_json(validation_root / "validation.json")
    if any(not isinstance(x, dict) for x in (plan, summary, manifest, validation)): raise RuntimeError("top-level artifact schema mismatch")
    plan_sha = _sha(run_root / "training_plan.json")
    if plan["experiment_id"] != "EXP-004" or plan["smoke_token"] != args.smoke_token or len(plan["training_scenarios"]) != 6 or len(plan["validation_scenarios"]) != 3 or len(plan["training_episode_schedule"]) != 18: raise RuntimeError("plan count/identity mismatch")
    expected_schedule = ["TR000", "TR080", "TR160", "TR001", "TR081", "TR161"] * 3
    if [item["scenario_id"] for item in plan["training_episode_schedule"]] != expected_schedule: raise RuntimeError("training schedule mismatch")
    if [item["scenario_id"] for item in plan["validation_scenarios"]] != ["VA000", "VA020", "VA040"]: raise RuntimeError("validation subset mismatch")
    if len(transitions) < 64 or [item["global_transition_index"] for item in transitions] != list(range(len(transitions))): raise RuntimeError("transition trace index/count mismatch")
    if len(updates) != 48 or [item["update_index"] for item in updates] != list(range(1, 49)): raise RuntimeError("update trace count/index mismatch")
    sync_indices = [item["update_index"] for item in updates if item["target_sync_occurred"]]
    if sync_indices != [8, 16, 24, 32, 40, 48]: raise RuntimeError("target sync schedule mismatch")
    count_fields = ("invalid_selected_edge_count", "duplicate_matching_column_count", "duplicate_real_action_count", "wrong_private_idle_count")
    if any(int(item[field]) != 0 for item in transitions for field in count_fields): raise RuntimeError("invalid executed training assignment")
    if any(int(item["nan_inf_count"]) != 0 or int(item["target_gradient_tensor_count"]) != 0 for item in updates): raise RuntimeError("non-finite update or target gradient")
    if any(not math.isfinite(float(item[field])) for item in updates for field in ("loss", "pre_clip_gradient_norm", "post_clip_gradient_norm", "online_parameter_norm", "online_parameter_change_norm")): raise RuntimeError("non-finite scalar update trace")
    if any(float(item["online_parameter_change_norm"]) <= 0 or float(item["post_clip_gradient_norm"]) > 10.00001 for item in updates): raise RuntimeError("parameter-change/clip contract mismatch")
    losses = [float(item["loss"]) for item in updates]
    if not _same_numbers(summary["loss"], _aggregate(losses)): raise RuntimeError("summary loss recomputation mismatch")
    if summary["episodes_completed"] != 18 or summary["environment_transitions"] != len(transitions) or summary["optimizer_updates"] != 48 or summary["target_sync_count"] != 6 or summary["finite_update_count"] != 48: raise RuntimeError("summary execution counts mismatch")
    if summary["replay"]["append_count"] != len(transitions) or summary["replay"]["candidate_action_count"] != sum(item["candidate_action_count"] for item in transitions) or summary["replay"]["private_idle_action_count"] != sum(item["private_idle_action_count"] for item in transitions): raise RuntimeError("replay metadata recomputation mismatch")
    checkpoint = run_root / "checkpoint_final.pt"
    if _sha(checkpoint) != manifest["checkpoint"]["sha256"] or checkpoint.stat().st_size != manifest["checkpoint"]["bytes"] or manifest["training_plan_sha256"] != plan_sha: raise RuntimeError("checkpoint/plan hash mismatch")
    if manifest["online_state_fingerprint"] != manifest["target_state_fingerprint"] or manifest["online_state_fingerprint"] != summary["final_online_parameter_fingerprint"]: raise RuntimeError("final online/target fingerprint mismatch")
    if summary["initial_online_parameter_fingerprint"] == summary["final_online_parameter_fingerprint"]: raise RuntimeError("online parameters did not change")
    if not validation["execution_valid"] or not validation["checkpoint_round_trip_valid"] or not validation["probe_reproduction"]["valid"] or validation["optimizer_steps_during_validation"] != 0 or len(validation["scenario_records"]) != 3: raise RuntimeError("validation execution contract mismatch")
    for field in ("invalid_selection_count", "duplicate_matching_column_count", "duplicate_real_action_count", "wrong_private_idle_count", "nan_inf_count"):
        if validation[field] != 0: raise RuntimeError(f"validation {field} nonzero")
    if validation["online_parameter_fingerprint_before_validation"] != validation["online_parameter_fingerprint_after_validation"] or validation["target_parameter_fingerprint_before_validation"] != validation["target_parameter_fingerprint_after_validation"]: raise RuntimeError("validation mutated parameters")
    if validation["checkpoint_provenance"]["sha256"] != manifest["checkpoint"]["sha256"] or validation["checkpoint_provenance"]["training_plan_sha256"] != plan_sha: raise RuntimeError("validation checkpoint provenance mismatch")
    if not summary["sandbox_cleanup"]["all_removed"] or not validation["all_sandboxes_removed"] or summary["vendor_integrity"]["post"]["issue_count"] or validation["vendor_integrity"]["post"]["issue_count"]: raise RuntimeError("cleanup/vendor integrity artifact failed")
    result = {"status": "PASS", "experiment_id": "EXP-004", "smoke_token": args.smoke_token, "transition_count": len(transitions), "update_count": len(updates), "target_sync_count": len(sync_indices), "training_episode_count": summary["episodes_completed"], "validation_episode_count": len(validation["scenario_records"]), "validation_external_steps": validation["aggregate_descriptive_metrics"]["decisions"], "checkpoint_sha256": manifest["checkpoint"]["sha256"], "plan_sha256": plan_sha, "recomputed_aggregates_valid": True}
    print(json.dumps(result, sort_keys=True, allow_nan=False)); return 0


if __name__ == "__main__": raise SystemExit(main())
