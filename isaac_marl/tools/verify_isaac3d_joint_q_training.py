"""Strictly verify one persisted TERRA-023 physical joint-Q training run."""
from __future__ import annotations

import argparse
import hashlib
import json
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
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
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


def verify(run_root: Path) -> dict[str, Any]:
    import torch

    required = (
        "asset_contract.json",
        "checkpoint.pt",
        "manifest.json",
        "physics_trace.jsonl",
        "summary.json",
        "transitions.jsonl",
        "updates.jsonl",
    )
    missing = [name for name in required if not (run_root / name).is_file()]
    if missing:
        raise ValueError(f"missing artifacts: {missing}")
    summary = _load_json(run_root / "summary.json")
    manifest = _load_json(run_root / "manifest.json")
    transitions = _load_jsonl(run_root / "transitions.jsonl")
    updates = _load_jsonl(run_root / "updates.jsonl")
    physics = _load_jsonl(run_root / "physics_trace.jsonl")
    errors: list[str] = []
    if summary.get("schema_version") != "terra023-isaac3d-joint-q-training-v1":
        errors.append("summary schema mismatch")
    if summary.get("status") != "PASS":
        errors.append("summary is not PASS")
    if not summary.get("checks") or not all(summary["checks"].values()):
        errors.append("not every summary check passes")
    if len(transitions) != 2 or len(updates) != 2 or len(physics) < 1:
        errors.append("trace counts are not 2 transitions / 2 updates / positive physics")
    if [row.get("optimizer_update_index") for row in transitions] != [1, 2]:
        errors.append("transition/update linkage mismatch")
    if [row.get("update_index") for row in updates] != [1, 2]:
        errors.append("optimizer update indices mismatch")
    if any(abs(sum(row["reward_per_robot"]) - row["team_area_reward_m2"]) > 1e-6 for row in transitions):
        errors.append("area reward is not conserved")
    artifacts = manifest.get("artifacts", {})
    for name, record in artifacts.items():
        path = run_root / name
        if not path.is_file() or _sha256(path) != record.get("sha256") or path.stat().st_size != record.get("bytes"):
            errors.append(f"manifest mismatch: {name}")
    checkpoint = torch.load(run_root / "checkpoint.pt", map_location="cpu", weights_only=False)
    if checkpoint.get("schema_version") != "central3d-joint-q-checkpoint-v1":
        errors.append("checkpoint schema mismatch")
    counts = checkpoint.get("counts", {})
    if counts.get("updates") != 2 or counts.get("transitions_collected") != 2 or counts.get("replay_size") != 2:
        errors.append("checkpoint counts mismatch")
    checkpoint_state_sha256 = _model_sha256(checkpoint["online_state"])
    if checkpoint_state_sha256 != summary.get("final_model_sha256"):
        errors.append("checkpoint online state does not match summary")
    result = {
        "schema_version": "terra023-training-verification-v1",
        "status": "PASS" if not errors else "FAILED",
        "errors": errors,
        "transitions": len(transitions),
        "optimizer_updates": len(updates),
        "physics_records": len(physics),
        "summary_sha256": _sha256(run_root / "summary.json"),
        "checkpoint_sha256": _sha256(run_root / "checkpoint.pt"),
        "checkpoint_state_sha256": checkpoint_state_sha256,
    }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True)
    parser.add_argument("--run-root", required=True)
    args = parser.parse_args(argv)
    repository_root = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repository_root / "isaac_marl").resolve(strict=True)))
    run_root = Path(args.run_root).resolve(strict=True)
    result = verify(run_root)
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
