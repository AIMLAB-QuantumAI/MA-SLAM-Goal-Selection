#!/usr/bin/env python3
"""spec-sync checker.

Verifies that the *canonical physical constants* of the active-SLAM task agree across subsystems:

  - Deploy/marl/marl_explore/config.py   -> canonical source of truth
  - isaac_marl/isaac_marl/shared_spec.py -> must re-export, not re-declare

Physical constants (robot fleet, LiDAR specs, speeds, spawns, cell size, coverage threshold) must
match. Task-design constants (reward weights, grid size, obs layout) may differ and are only shown
for reference. Exits non-zero if a physical constant has drifted.

Stdlib only — safe to run with any Python (no torch / numba / isaac needed).
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
CONFIG_PY = REPO / "Deploy" / "marl" / "marl_explore" / "config.py"
SHARED_SPEC_PY = REPO / "isaac_marl" / "isaac_marl" / "shared_spec.py"
ROOT_ENV_PY = REPO / "env.py"
ROOT_TRAIN_PY = REPO / "train.py"

# Physical constants that MUST agree between config.py (canonical) and shared_spec.py.
CANONICAL_KEYS = [
    "R", "N_LOCOBOT", "N_STRETCH", "ROBOT_TYPE",
    "CELL", "K", "MAX_GOAL_COST", "COVER_THRESH",
    "COSTMAP", "LIDAR", "V_MAX", "W_MAX", "SPAWNS_WORLD",
]


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def approx_equal(a, b) -> bool:
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(approx_equal(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(approx_equal(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(float(a) - float(b)) < 1e-9
    return a == b


def fmt(value) -> str:
    s = repr(value)
    return s if len(s) <= 72 else s[:69] + "..."


def main() -> int:
    if not CONFIG_PY.exists():
        print(f"[spec-sync] canonical config not found: {CONFIG_PY}")
        return 2
    cfg = load_module(CONFIG_PY, "deploy_config")

    print("=" * 78)
    print("Canonical physical spec -- Deploy/marl/marl_explore/config.py")
    print("=" * 78)
    for k in CANONICAL_KEYS:
        print(f"  {k:<14} = {fmt(getattr(cfg, k, '<missing>'))}")

    # ---- compare against isaac_marl/shared_spec.py -------------------------------------------
    print()
    print("-" * 78)
    if not SHARED_SPEC_PY.exists():
        print(f"isaac_marl shared_spec.py not present yet ({SHARED_SPEC_PY.relative_to(REPO)}).")
        print("Nothing to compare. Create it to re-export the canonical constants above.")
        verdict_drift = []
    else:
        spec = load_module(SHARED_SPEC_PY, "isaac_marl_shared_spec")
        print("Comparing isaac_marl/shared_spec.py against canonical config.py")
        print("-" * 78)
        verdict_drift = []
        for k in CANONICAL_KEYS:
            cv = getattr(cfg, k, "<missing>")
            sv = getattr(spec, k, "<missing>")
            if sv == "<missing>":
                print(f"  {k:<14} MISSING in shared_spec")
                verdict_drift.append((k, cv, sv))
            elif approx_equal(cv, sv):
                print(f"  {k:<14} OK")
            else:
                print(f"  {k:<14} DRIFT  config={fmt(cv)}  shared_spec={fmt(sv)}")
                verdict_drift.append((k, cv, sv))

    # ---- root 2D sim: design constants (informational only) ---------------------------------
    print()
    print("-" * 78)
    print("Root 2D sim design constants (informational; intentional divergence is OK)")
    print("-" * 78)
    _show_root_constants()

    # ---- verdict ----------------------------------------------------------------------------
    print()
    print("=" * 78)
    if verdict_drift:
        print(f"RESULT: DRIFT - {len(verdict_drift)} physical constant(s) diverged.")
        print("Fix: make config.py canonical and update shared_spec.py to match (or move the value")
        print("out of shared_spec.py if the difference is an intentional task-design choice).")
        return 1
    print("RESULT: in sync - physical constants agree.")
    return 0


def _grep(path: Path, pattern: str):
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    return re.findall(pattern, text)


def _show_root_constants() -> None:
    for name, default in _grep(ROOT_TRAIN_PY, r"(num_agents|map_width|map_height)\s*:\s*int\s*=\s*(\d+)"):
        print(f"  PPOConfig.{name:<12} = {default}")
    rc = _grep(ROOT_ENV_PY, r"(step_penalty|invalid_goal_penalty|collision_penalty|"
                            r"free_cell_reward|success_bonus)\s*:\s*float\s*=\s*(-?[\d.]+)")
    for name, val in rc:
        print(f"  RewardConfig.{name:<22} = {val}")
    if not rc:
        print("  (no RewardConfig fields parsed — check env.py)")


if __name__ == "__main__":
    raise SystemExit(main())
