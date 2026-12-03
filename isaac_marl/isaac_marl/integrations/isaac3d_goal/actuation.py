"""Project-owned wheel-actuator selection for the Isaac 3D physical backend."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from .errors import Isaac3DContractError


LOCOBOT_EXPLICIT_WHEEL_DAMPING = 0.25
LOCOBOT_EXPLICIT_WHEEL_EFFORT_LIMIT = 1.0
LOCOBOT_EXPLICIT_WHEEL_ARMATURE = 0.01
STRETCH_EXPLICIT_WHEEL_DAMPING = 2.0
STRETCH_EXPLICIT_WHEEL_EFFORT_LIMIT = 2.0
STRETCH_EXPLICIT_WHEEL_ARMATURE = 0.01
WHEEL_SIM_VELOCITY_LIMIT = 100.0


def wheel_target_polarity(robot_key: str) -> tuple[float, float]:
    """Map body-centric left/right commands to the vendor joint-axis convention."""

    if robot_key == "locobot":
        return 1.0, 1.0
    if robot_key == "stretch":
        return 1.0, 1.0
    raise Isaac3DContractError(f"unknown robot binding key: {robot_key!r}")


def make_wheel_actuator_cfg(
    robot_key: str,
    wheel_names: Sequence[str],
    *,
    implicit_cfg_type: Callable[..., Any],
    ideal_pd_cfg_type: Callable[..., Any],
) -> Any:
    """Build the frozen per-robot wheel actuator without importing Isaac at module load."""

    names = [str(name) for name in wheel_names]
    if len(names) != 2 or any(not name for name in names) or len(set(names)) != 2:
        raise Isaac3DContractError("wheel actuator requires two distinct non-empty joint names")
    if robot_key == "locobot":
        return ideal_pd_cfg_type(
            joint_names_expr=names,
            effort_limit=LOCOBOT_EXPLICIT_WHEEL_EFFORT_LIMIT,
            effort_limit_sim=LOCOBOT_EXPLICIT_WHEEL_EFFORT_LIMIT,
            velocity_limit_sim=WHEEL_SIM_VELOCITY_LIMIT,
            stiffness=0.0,
            damping=LOCOBOT_EXPLICIT_WHEEL_DAMPING,
            armature=LOCOBOT_EXPLICIT_WHEEL_ARMATURE,
        )
    if robot_key == "stretch":
        return ideal_pd_cfg_type(
            joint_names_expr=names,
            effort_limit=STRETCH_EXPLICIT_WHEEL_EFFORT_LIMIT,
            effort_limit_sim=STRETCH_EXPLICIT_WHEEL_EFFORT_LIMIT,
            velocity_limit_sim=WHEEL_SIM_VELOCITY_LIMIT,
            stiffness=0.0,
            damping=STRETCH_EXPLICIT_WHEEL_DAMPING,
            armature=STRETCH_EXPLICIT_WHEEL_ARMATURE,
        )
    raise Isaac3DContractError(f"unknown robot binding key: {robot_key!r}")


__all__ = [
    "LOCOBOT_EXPLICIT_WHEEL_DAMPING",
    "LOCOBOT_EXPLICIT_WHEEL_EFFORT_LIMIT",
    "LOCOBOT_EXPLICIT_WHEEL_ARMATURE",
    "STRETCH_EXPLICIT_WHEEL_DAMPING",
    "STRETCH_EXPLICIT_WHEEL_EFFORT_LIMIT",
    "STRETCH_EXPLICIT_WHEEL_ARMATURE",
    "WHEEL_SIM_VELOCITY_LIMIT",
    "make_wheel_actuator_cfg",
    "wheel_target_polarity",
]
