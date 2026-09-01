"""Build the sole immutable TASK-016 fixed-map training/validation split."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import ModuleType


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
TRAINING_DIR = PACKAGE_ROOT / "training"
SUITE_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_spawn_suite_v1.json"
OUTPUT = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_train_val_spawn_split_v1.json"
TASK014_RAW = ROOT / "docs" / "research" / "logs" / "raw" / "TASK-014_fixed-map-spawn-suite_20260720-193310+0900"
PACKAGE = "task016_split_build"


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


def _modules() -> tuple[ModuleType, ModuleType]:
    _namespace(PACKAGE, PACKAGE_ROOT)
    _namespace(f"{PACKAGE}.evaluation", EVALUATION_DIR)
    _namespace(f"{PACKAGE}.training", TRAINING_DIR)
    spawn_suite = _load(f"{PACKAGE}.evaluation.spawn_suite", EVALUATION_DIR / "spawn_suite.py")
    spawn_split = _load(f"{PACKAGE}.training.spawn_split", TRAINING_DIR / "spawn_split.py")
    return spawn_suite, spawn_split


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _strict(path: Path) -> dict[str, object]:
    return json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
    )


def main() -> int:
    if not sys.dont_write_bytecode or os.environ.get("PYTHONDONTWRITEBYTECODE") != "1":
        raise RuntimeError("TASK-016 build requires python -B and PYTHONDONTWRITEBYTECODE=1")
    if OUTPUT.exists():
        raise RuntimeError(f"immutable split artifact must be absent: {OUTPUT}")
    spawn_suite, spawn_split = _modules()
    suite = _strict(SUITE_PATH)
    if _sha256(SUITE_PATH) != "a58e3a4c943e060600e49045ef5b05e4184fb51ce101936f026f87b919794cee":
        raise RuntimeError("protected TASK-014 suite file hash mismatch")
    if suite.get("suite_sha256") != "a50fd9918d8da0da72b167dffbf3d04cd669b5f9aa8c5e79efd55e6b90d47d24":
        raise RuntimeError("protected TASK-014 canonical suite hash mismatch")
    captures = [_strict(TASK014_RAW / f"{item['scenario_id']}.json") for item in suite["scenarios"]]
    held_out_fingerprints = [str(item["initial_decision_fingerprint"]) for item in captures]
    metadata = spawn_suite.load_fixed_vendor_map(
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.pgm",
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.yaml",
        cell=0.10,
    )
    registry = spawn_split.generate_training_validation_spawn_split(
        metadata,
        suite["scenarios"],
        held_out_suite_file_sha256=_sha256(SUITE_PATH),
        held_out_suite_sha256=suite["suite_sha256"],
        held_out_fingerprints=held_out_fingerprints,
        seed=2026072016,
    )
    artifact = spawn_split.registry_to_artifact(registry)
    spawn_split.atomic_write_json(OUTPUT, artifact)
    print(json.dumps({
        "status": "PASS",
        "split_id": artifact["split_id"],
        "training_count": artifact["training_count"],
        "validation_count": artifact["validation_count"],
        "stratum_counts": artifact["stratum_counts"],
        "generation": artifact["generation"],
        "minimum_held_out_distance_m": min(item["minimum_distance_to_held_out_m"] for key in ("training_scenarios", "validation_scenarios") for item in artifact[key]),
        "minimum_registry_distance_m": min(item["minimum_distance_to_other_registry_scenario_m"] for key in ("training_scenarios", "validation_scenarios") for item in artifact[key]),
        "split_sha256": artifact["split_sha256"],
        "file_sha256": _sha256(OUTPUT),
        "bytes": OUTPUT.stat().st_size,
        "output": OUTPUT.relative_to(ROOT).as_posix(),
    }, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
