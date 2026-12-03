"""Strictly verify a persisted TERRA-025 full physical train/validation result."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value}")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line, parse_constant=_reject_constant)
        for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _model_sha256(state_dict: dict[str, Any]) -> str:
    digest = hashlib.sha256(b"isaac3d-central-joint-q-state-v1\0")
    for name, tensor in sorted(state_dict.items()):
        digest.update(name.encode("utf-8") + b"\0")
        array = tensor.detach().to("cpu").contiguous().numpy()
        digest.update(str(array.dtype).encode("ascii") + b"\0")
        digest.update(json.dumps(list(array.shape)).encode("ascii") + b"\0")
        digest.update(array.tobytes())
    return digest.hexdigest()


def _reward_is_conserved(reward_sum_m2: float, team_area_reward_m2: float) -> bool:
    """Use the runner's frozen tolerance for float32 per-robot reward summation."""

    return math.isclose(
        float(reward_sum_m2),
        float(team_area_reward_m2),
        rel_tol=1e-6,
        abs_tol=1e-6,
    )


def _verify_manifest(root: Path, manifest: dict[str, Any], errors: list[str]) -> None:
    for name, record in manifest.get("artifacts", {}).items():
        path = root / name
        if (
            not path.is_file() or _sha256(path) != record.get("sha256")
            or path.stat().st_size != record.get("bytes")
        ):
            errors.append(f"manifest mismatch: {root.name}/{name}")


def verify(run_root: Path, validation_root: Path) -> dict[str, Any]:
    import torch

    run_required = (
        "asset_contract.json", "checkpoint.pt", "config.json", "manifest.json",
        "progress.json", "summary.json", "training_decisions.jsonl",
        "training_episodes.jsonl", "updates.jsonl",
    )
    validation_required = (
        "asset_contract.json", "manifest.json", "summary.json",
        "validation_decisions.jsonl", "validation_episodes.jsonl",
    )
    missing = [str(run_root / name) for name in run_required if not (run_root / name).is_file()]
    missing += [str(validation_root / name) for name in validation_required if not (validation_root / name).is_file()]
    if missing:
        raise ValueError(f"missing artifacts: {missing}")
    summary = _load_json(run_root / "summary.json")
    validation_summary = _load_json(validation_root / "summary.json")
    config = _load_json(run_root / "config.json")
    train_decisions = _load_jsonl(run_root / "training_decisions.jsonl")
    train_episodes = _load_jsonl(run_root / "training_episodes.jsonl")
    updates = _load_jsonl(run_root / "updates.jsonl")
    validation_decisions = _load_jsonl(validation_root / "validation_decisions.jsonl")
    validation_episodes = _load_jsonl(validation_root / "validation_episodes.jsonl")
    errors: list[str] = []
    if summary.get("schema_version") != "terra025-isaac3d-joint-q-full-training-v1":
        errors.append("summary schema mismatch")
    if summary.get("status") != "PASS" or validation_summary.get("status") != "PASS":
        errors.append("training/validation summary is not PASS")
    if not summary.get("checks") or not all(summary["checks"].values()):
        errors.append("not every summary check passes")
    expected = config.get("derived_counts", {})
    if len(train_decisions) != expected.get("training_transitions") or len(train_episodes) != 240:
        errors.append("training row counts mismatch")
    if len(updates) != expected.get("optimizer_updates"):
        errors.append("optimizer row count mismatch")
    if len(validation_decisions) != expected.get("validation_decisions") or len(validation_episodes) != 60:
        errors.append("validation row counts mismatch")
    if [row.get("update_index") for row in updates] != list(range(1, 466)):
        errors.append("optimizer indices are not exactly 1..465")
    train_ids = config.get("split", {}).get("training_scenario_ids", [])
    val_ids = config.get("split", {}).get("validation_scenario_ids", [])
    if [row.get("scenario_id") for row in train_episodes] != train_ids:
        errors.append("training episode order does not match frozen split")
    if [row.get("scenario_id") for row in validation_episodes] != val_ids:
        errors.append("validation episode order does not match frozen split")
    if set(train_ids).intersection(val_ids):
        errors.append("training and validation scenario IDs overlap")
    for name, rows in (("training", train_decisions), ("validation", validation_decisions)):
        if any(not row.get("matching_valid") for row in rows):
            errors.append(f"{name} contains invalid exact matching")
        if any(
            not _reward_is_conserved(row["reward_sum_m2"], row["team_area_reward_m2"])
            for row in rows
        ):
            errors.append(f"{name} reward conservation mismatch")
    if any(float(row.get("epsilon", -1.0)) != 0.0 or row.get("explored") is not False for row in validation_decisions):
        errors.append("held-out validation is not strictly greedy")
    finite_update_keys = (
        "loss", "td_error_mean", "td_error_abs_mean", "predicted_joint_q_mean",
        "td_target_mean", "next_max_joint_q_mean", "grad_norm_pre_clip", "grad_norm_post_clip",
    )
    if any(not math.isfinite(float(row[key])) for row in updates for key in finite_update_keys):
        errors.append("optimizer telemetry contains NaN/Inf")
    isolation = summary.get("validation_isolation", {})
    if isolation != {"optimizer_step_delta": 0, "replay_size_delta": 0, "transition_count_delta": 0}:
        errors.append("validation isolation counts are nonzero")
    checkpoint = torch.load(run_root / "checkpoint.pt", map_location="cpu", weights_only=False)
    counts = checkpoint.get("counts", {})
    if counts.get("updates") != 465 or counts.get("transitions_collected") != 480 or counts.get("replay_size") != 480:
        errors.append("checkpoint counts mismatch")
    checkpoint_state_sha256 = _model_sha256(checkpoint["online_state"])
    if checkpoint_state_sha256 != summary.get("final_model_sha256"):
        errors.append("checkpoint online state does not match summary")
    _verify_manifest(run_root, _load_json(run_root / "manifest.json"), errors)
    _verify_manifest(validation_root, _load_json(validation_root / "manifest.json"), errors)
    return {
        "schema_version": "terra025-full-training-verification-v1",
        "status": "PASS" if not errors else "FAILED", "errors": errors,
        "training_scenarios": len(train_episodes), "training_transitions": len(train_decisions),
        "optimizer_updates": len(updates), "validation_scenarios": len(validation_episodes),
        "validation_decisions": len(validation_decisions),
        "summary_sha256": _sha256(run_root / "summary.json"),
        "checkpoint_sha256": _sha256(run_root / "checkpoint.pt"),
        "checkpoint_state_sha256": checkpoint_state_sha256,
        "validation_summary_sha256": _sha256(validation_root / "summary.json"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True)
    parser.add_argument("--run-root", required=True)
    parser.add_argument("--validation-root", required=True)
    args = parser.parse_args(argv)
    repository_root = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repository_root / "isaac_marl").resolve(strict=True)))
    result = verify(
        Path(args.run_root).resolve(strict=True), Path(args.validation_root).resolve(strict=True)
    )
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
