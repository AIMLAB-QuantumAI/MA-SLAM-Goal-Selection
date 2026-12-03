"""shared_spec.py — re-export the canonical physical constants from deploy/.../config.py.

Single source of truth for the robot fleet, LiDAR specs, max speeds, spawn poses, cell size, and
coverage threshold, so the Isaac Lab low-level env never re-declares physical reality. The
``/spec-sync`` skill verifies this link still holds.

Loads ``deploy/marl/marl_explore/config.py`` directly from file (stdlib only — no torch/numba), so
this module imports cleanly even outside Isaac.
"""
from __future__ import annotations

import importlib.util
import math
import os
from pathlib import Path

_HERE = Path(__file__).resolve()
_REPO = _HERE.parents[2]  # isaac_marl/isaac_marl/shared_spec.py -> repo root
_CONFIG_PY = Path(os.environ.get("MARL_CONFIG", _REPO / "deploy" / "marl" / "marl_explore" / "config.py"))


def _load_config():
    if not _CONFIG_PY.exists():
        raise FileNotFoundError(
            f"Canonical Deploy config not found: {_CONFIG_PY}\n"
            "Set the MARL_CONFIG env var to point at deploy/marl/marl_explore/config.py."
        )
    spec = importlib.util.spec_from_file_location("deploy_marl_config", _CONFIG_PY)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


_C = _load_config()

# ---- canonical physical constants (re-exported; never hardcode copies) -------------------------
R: int = _C.R
N_LOCOBOT: int = _C.N_LOCOBOT
N_STRETCH: int = _C.N_STRETCH
TYPE_LOCOBOT: int = _C.TYPE_LOCOBOT
TYPE_STRETCH: int = _C.TYPE_STRETCH
ROBOT_TYPE: list = list(_C.ROBOT_TYPE)
COSTMAP: dict = dict(_C.COSTMAP)        # per-type inscribed/inflation/radius
LIDAR: dict = dict(_C.LIDAR)            # per-type range/fov/n_beams/angle_min/angle_max
V_MAX: dict = dict(_C.V_MAX)            # per-type linear speed cap [m/s]
W_MAX: dict = dict(_C.W_MAX)            # per-type angular speed cap [rad/s]
SPAWNS_WORLD: list = list(_C.SPAWNS_WORLD)  # world-frame spawn (x, y) per robot
CELL: float = _C.CELL                  # occupancy cell size [m]
K: int = _C.K                          # frontier candidate slots (legacy semi-MDP)
MAX_GOAL_COST: float = _C.MAX_GOAL_COST
COVER_THRESH: float = _C.COVER_THRESH  # success coverage fraction

# ---- agent naming (must match deploy/.../env_skrl.AGENTS order) --------------------------------
AGENTS: list[str] = ["locobot_0", "locobot_1", "locobot_2", "stretch_0"]
assert len(AGENTS) == R == len(ROBOT_TYPE), "agent/robot-type count mismatch vs canonical config"


def agent_type(agent_index: int) -> int:
    """Robot type id (TYPE_LOCOBOT / TYPE_STRETCH) for an agent index."""
    return ROBOT_TYPE[agent_index]


def max_speeds(robot_type: int) -> tuple[float, float]:
    """(v_max, w_max) for a robot type."""
    return V_MAX[robot_type], W_MAX[robot_type]


def lidar_horizontal_res_deg(robot_type: int) -> float:
    """Horizontal angular resolution [deg] = FOV / n_beams, for Isaac LidarPatternCfg."""
    spec = LIDAR[robot_type]
    return math.degrees(spec["fov"]) / spec["n_beams"]


def lidar_horizontal_fov_deg(robot_type: int) -> tuple[float, float]:
    """(min, max) horizontal FOV in degrees for a robot type."""
    spec = LIDAR[robot_type]
    return (math.degrees(spec["angle_min"]), math.degrees(spec["angle_max"]))


if __name__ == "__main__":
    print(f"canonical config: {_CONFIG_PY}")
    print(f"R={R} types={ROBOT_TYPE} spawns={SPAWNS_WORLD}")
    for t in (TYPE_LOCOBOT, TYPE_STRETCH):
        print(f"  type {t}: v={V_MAX[t]} w={W_MAX[t]} lidar={LIDAR[t]['range']}m "
              f"{LIDAR[t]['n_beams']}beams res={lidar_horizontal_res_deg(t):.3f}deg")
