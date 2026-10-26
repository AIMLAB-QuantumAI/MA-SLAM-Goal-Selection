"""robots.py — articulation configs + diff-drive control for the LoCoBot/Stretch fleet.

Physical constants (radii, max speeds) come from the canonical Deploy spec via ``shared_spec``.

TODO(assets): point ``LOCOBOT_USD`` / ``STRETCH_USD`` at local robot USDs. The Omniverse asset
server is offline on this machine (Nucleus paths do not resolve), so convert the Interbotix LoCoBot
(Create3 base) and Hello-Robot Stretch URDFs with Isaac Lab's URDF importer and set the env vars
``LOCOBOT_USD`` / ``STRETCH_USD`` to the generated ``.usd`` files. Until then, the env constructs but
cannot spawn real articulations (the screenshot script uses primitive robots and needs no assets).
"""
from __future__ import annotations

import os

import torch

import isaaclab.sim as sim_utils
from isaaclab.actuators import ImplicitActuatorCfg
from isaaclab.assets import ArticulationCfg

from ...shared_spec import COSTMAP, TYPE_LOCOBOT, TYPE_STRETCH, V_MAX, W_MAX

LOCOBOT_USD: str = os.environ.get("LOCOBOT_USD", "")
STRETCH_USD: str = os.environ.get("STRETCH_USD", "")

# diff-drive base geometry. LoCoBot values are the real Interbotix/Create3 URDF figures
# (docs/equipment/LoCoBot/SPEC_MOBILE_BASE_CREATE3.md sect.2, Gazebo-verified 1st-party source);
# Stretch is still a placeholder pending the same treatment for that platform.
WHEEL_RADIUS = {TYPE_LOCOBOT: 0.03575, TYPE_STRETCH: 0.050}   # [m]
WHEEL_BASE = {TYPE_LOCOBOT: 0.233, TYPE_STRETCH: 0.340}       # track width [m]
WHEEL_JOINTS = {
    TYPE_LOCOBOT: ("left_wheel_joint", "right_wheel_joint"),
    TYPE_STRETCH: ("left_wheel_joint", "right_wheel_joint"),
}


def robot_usd(robot_type: int) -> str:
    usd = LOCOBOT_USD if robot_type == TYPE_LOCOBOT else STRETCH_USD
    if not usd:
        name = "LOCOBOT_USD" if robot_type == TYPE_LOCOBOT else "STRETCH_USD"
        raise FileNotFoundError(
            f"No robot USD for type {robot_type}. Set the {name} env var to a local .usd file "
            "(convert the robot URDF with Isaac Lab's URDF importer; cloud Nucleus assets are "
            "unavailable here). See isaac_marl/assets/README.md."
        )
    return usd


def make_robot_cfg(prim_path: str, robot_type: int, spawn_xy: tuple[float, float] = (0.0, 0.0)) -> ArticulationCfg:
    """ArticulationCfg for one robot, with wheel joints under velocity control."""
    lj, rj = WHEEL_JOINTS[robot_type]
    v_max = V_MAX[robot_type] / max(WHEEL_RADIUS[robot_type], 1e-6)  # rough wheel rad/s cap
    return ArticulationCfg(
        prim_path=prim_path,
        spawn=sim_utils.UsdFileCfg(
            usd_path=robot_usd(robot_type),
            rigid_props=sim_utils.RigidBodyPropertiesCfg(disable_gravity=False),
        ),
        init_state=ArticulationCfg.InitialStateCfg(pos=(spawn_xy[0], spawn_xy[1], 0.1)),
        actuators={
            "wheels": ImplicitActuatorCfg(
                joint_names_expr=[lj, rj],
                velocity_limit=2.0 * v_max,
                effort_limit=20.0,
                stiffness=0.0,      # velocity control
                damping=1.0e4,
            ),
        },
    )


def diff_drive_wheel_speeds(v: torch.Tensor, w: torch.Tensor, robot_type: int) -> tuple[torch.Tensor, torch.Tensor]:
    """Body twist (v[m/s], w[rad/s]) -> (left, right) wheel angular speeds [rad/s]."""
    r = WHEEL_RADIUS[robot_type]
    b = WHEEL_BASE[robot_type]
    left = (v - w * b * 0.5) / r
    right = (v + w * b * 0.5) / r
    return left, right


def clamp_twist(v: torch.Tensor, w: torch.Tensor, robot_type: int) -> tuple[torch.Tensor, torch.Tensor]:
    """Clamp a commanded twist to the per-type Deploy speed caps."""
    return v.clamp(-V_MAX[robot_type], V_MAX[robot_type]), w.clamp(-W_MAX[robot_type], W_MAX[robot_type])
