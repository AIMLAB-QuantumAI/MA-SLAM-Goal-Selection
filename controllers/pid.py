"""PID twist controller (per axis, batched).

    u = kp * e + ki * integral(e) - kd * d(measurement)/dt          e = target - current

* The derivative acts on the (low-pass filtered) *measurement*, so a step in the target does not kick the output.
  ``tau_d`` is the time constant of the first-order derivative filter; the first sample after ``reset`` has no
  derivative (no previous measurement).
* Anti-windup = conditional integration (the integrator is frozen while the actuator is saturated and the error would
  push it further into saturation) plus a clamp on the integral *term* ``|ki * I| <= integral_limit``. Unwinding is
  never blocked. ``anti_windup=False`` gives the naive integrator (no freeze, no clamp), used as a test baseline.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from planners.types import RobotLimits

from .base import BaseController
from .plant import NOMINAL_PLANT, PlantParams, clip_control


def _per_axis(value, name: str) -> np.ndarray:
    a = np.asarray(value, dtype=np.float64)
    if a.ndim == 0:
        return np.full(3, float(a))
    if a.shape != (3,):
        raise ValueError(f"{name} must be a scalar or have length 3; got shape {a.shape}")
    return a.copy()


def _check_dt(dt) -> float:
    dt = float(dt)
    if not (dt > 0.0 and np.isfinite(dt)):
        raise ValueError(f"dt must be positive and finite; got {dt}")
    return dt


class PIDController(BaseController):
    """Per-axis PID on the twist error; the output is a commanded acceleration.

    Parameters (scalars or length-3 per-axis values): ``kp``, ``ki``, ``kd``; ``tau_d`` derivative filter time
    constant [s]; ``integral_limit`` bound on ``|ki * I|`` in acceleration units (default ``(a_max, a_max, alpha_max)``);
    ``anti_windup`` toggles conditional integration and the clamp.
    """

    name = "pid"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, *, kp=5.0, ki=6.0,
                 kd=0.05, tau_d=0.05, integral_limit=None, anti_windup: bool = True, **params: object) -> None:
        super().__init__(limits=limits, plant=plant, **params)
        self.kp = _per_axis(kp, "kp")
        self.ki = _per_axis(ki, "ki")
        self.kd = _per_axis(kd, "kd")
        self.tau_d = _per_axis(tau_d, "tau_d")
        if np.any(self.tau_d < 0.0):
            raise ValueError("tau_d must be >= 0")
        if integral_limit is None:
            integral_limit = (self.limits.a_max, self.limits.a_max, self.limits.alpha_max)
        self.integral_limit = _per_axis(integral_limit, "integral_limit")
        self.anti_windup = bool(anti_windup)
        # integral clamp in error-integral units; unbounded where ki == 0
        self._i_max = np.where(self.ki > 0.0, self.integral_limit / np.where(self.ki > 0.0, self.ki, 1.0), np.inf)
        self._batch: Optional[int] = None
        self.reset()

    # -- state -----------------------------------------------------------------------------------------------------
    def reset(self, batch_size: Optional[int] = None) -> None:
        """Clear the integrators and the derivative filter. ``None`` re-sizes lazily on the next call."""
        self._batch = None
        self._started = False
        if batch_size is not None:
            if int(batch_size) < 1:
                raise ValueError(f"batch_size must be >= 1; got {batch_size}")
            self._alloc(int(batch_size))

    def _alloc(self, n: int) -> None:
        self._batch = n
        self._started = False
        self._i = np.zeros((n, 3))
        self._prev = np.zeros((n, 3))
        self._d = np.zeros((n, 3))

    def _prepare(self, n: int) -> None:
        if self._batch is None:
            self._alloc(n)
        elif n != self._batch:
            raise ValueError(f"batch size changed from {self._batch} to {n}; call reset() first")

    @property
    def integral(self) -> np.ndarray:
        """Current error integrals ``[B, 3]`` (copy); empty before the first call."""
        return np.zeros((0, 3)) if self._batch is None else self._i.copy()

    # -- control law -----------------------------------------------------------------------------------------------
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        dt = _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        e = t - c
        if self._started:
            alpha = dt / (self.tau_d + dt)
            self._d += alpha * ((c - self._prev) / dt - self._d)
        i_new = self._i + e * dt
        u = self.kp * e + self.ki * i_new - self.kd * self._d
        if self.anti_windup:
            sat_u = clip_control(u, self.limits)
            # frozen only where saturated and the error pushes the output further out
            aggravating = (np.abs(u) > np.abs(sat_u) + 1e-12) & (e * u > 0.0)
            i_new = np.where(aggravating, self._i, i_new)
            i_new = np.clip(i_new, -self._i_max, self._i_max)
            u = self.kp * e + self.ki * i_new - self.kd * self._d
        self._i = i_new
        self._prev = c.copy()
        self._started = True
        return self._finish(u, squeeze)
