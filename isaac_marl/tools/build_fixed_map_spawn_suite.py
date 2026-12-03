"""Build the sole deterministic TASK-014 fixed-map spawn suite."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "isaac_marl" / "isaac_marl" / "evaluation" / "spawn_suite.py"
OUTPUT = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_spawn_suite_v1.json"


def _load() -> object:
    spec = importlib.util.spec_from_file_location("task014_build_spawn_suite", MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if not sys.dont_write_bytecode:
        raise RuntimeError("TASK-014 suite build requires python -B")
    if OUTPUT.exists():
        raise RuntimeError(f"suite artifact must be absent: {OUTPUT}")
    module = _load()
    metadata = module.load_fixed_vendor_map(
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.pgm",
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.yaml",
        cell=0.10,
    )
    suite = module.generate_fixed_map_spawn_suite(metadata, seed=2026072014)
    artifact = module.suite_to_artifact(suite)
    module.atomic_write_json(OUTPUT, artifact)
    print(
        json.dumps(
            {
                "status": "PASS",
                "suite_id": artifact["suite_id"],
                "scenario_count": artifact["scenario_count"],
                "strata": {
                    name: sum(item["stratum"] == name for item in artifact["scenarios"])
                    for name in ("baseline", "compact", "medium", "dispersed")
                },
                "candidate_pool_size": artifact["generation"]["candidate_pool_size"],
                "suite_sha256": artifact["suite_sha256"],
                "output": OUTPUT.relative_to(ROOT).as_posix(),
                "bytes": OUTPUT.stat().st_size,
                "file_sha256": module._sha256_file(OUTPUT),
            },
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
