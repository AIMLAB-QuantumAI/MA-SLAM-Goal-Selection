"""Planar rigid-body twist plant used to close the loop around a controller (tests and the kinematic backend).

    d(twist)/dt = gain * u - damping * twist + disturbance          twist = (vx, vy, omega), u = (ax, ay, alpha)

The nominal model is ``gain = 1`` (the control input is the commanded acceleration) with light viscous damping. Real
plants may deviate (worn actuators: ``gain != 1``; friction: ``damping``; pushes: ``disturbance``), which is what the
adaptive and disturbance-rejecting controllers are meant to absorb.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from planners.types import RobotLimits


@dataclass(frozen=True)
class PlantParams:
    gain: tuple = (1.0, 1.0, 1.0)
    damping: tuple = (0.3, 0.3, 0.3)
    disturbance: tuple = (0.0, 0.0, 0.0)


NOMINAL_PLANT = PlantParams()


def clip_control(u: np.ndarray, limits: RobotLimits) -> np.ndarray:
    """Limit ``u = (ax, ay, alpha)`` (last axis): ``|(ax, ay)| <= a_max`` and ``|alpha| <= alpha_max``."""
    u = np.array(u, dtype=np.float64, copy=True)
    lin = np.linalg.norm(u[..., :2], axis=-1, keepdims=True)
    scale = np.minimum(1.0, limits.a_max / np.maximum(lin, 1e-12))
    u[..., :2] *= scale
    u[..., 2] = np.clip(u[..., 2], -limits.alpha_max, limits.alpha_max)
    return u


def clip_twist(twist: np.ndarray, limits: RobotLimits) -> np.ndarray:
    """Limit a twist ``(vx, vy, omega)`` (last axis): ``|(vx, vy)| <= v_max`` and ``|omega| <= w_max``."""
    twist = np.array(twist, dtype=np.float64, copy=True)
    lin = np.linalg.norm(twist[..., :2], axis=-1, keepdims=True)
    scale = np.minimum(1.0, limits.v_max / np.maximum(lin, 1e-12))
    twist[..., :2] *= scale
    twist[..., 2] = np.clip(twist[..., 2], -limits.w_max, limits.w_max)
    return twist


class PlanarBody:
    """Batched plant. ``twist`` has shape ``(3,)`` (``batch=None``) or ``(B, 3)``."""

    def __init__(self, batch: Optional[int] = None, params: PlantParams = NOMINAL_PLANT,
                 limits: Optional[RobotLimits] = None, twist0=None) -> None:
        self.params = params
        self.limits = limits or RobotLimits()
        shape = (3,) if batch is None else (int(batch), 3)
        self.twist = np.zeros(shape) if twist0 is None else np.broadcast_to(np.asarray(twist0, float), shape).copy()

    def step(self, u, dt: float) -> np.ndarray:
        """Advance one step with control input ``u`` (clipped to the actuation limits); returns the new twist."""
        u = clip_control(np.asarray(u, dtype=np.float64), self.limits)
        p = self.params
        acc = np.asarray(p.gain) * u - np.asarray(p.damping) * self.twist + np.asarray(p.disturbance)
        self.twist = clip_twist(self.twist + dt * acc, self.limits)
        return self.twist
