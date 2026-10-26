"""Sliding-mode twist controller with a boundary layer (per axis, batched).

The plant is first order in the twist, so the sliding surface is the integral-type surface of the tracking error
``e = target - current``::

    s = e + lam * z,       z = integral(e) dt,       s' = e' + lam * e = -(gain * u - damping * twist) + lam * e

The control is the nominal equivalent control plus a reaching term with the sign function replaced by a saturation::

    u = (damping * twist + lam * e + k * sat(s / phi)) / gain              ->     s' = -k * sat(s / phi) - disturbance

Outside the boundary layer ``|s| > phi`` the surface is reached at rate ``k`` (robust to disturbances bounded by
``k``); inside, ``s`` decays like ``exp(-k / phi * t)`` towards ``|s| <= phi * D / k`` for a disturbance bound
``D < k``, and the integral term makes the error itself vanish. ``z`` starts at ``-e0 / lam`` after ``reset`` so that
``s = 0`` from the first sample (no reaching phase at start; a later target step is a reaching phase).

Sampled-data note: the smooth slope ``k / phi`` must satisfy ``k / phi * dt < 1`` or the layer itself chatters, and a
plant gain above the nominal one multiplies that product, so the layer actually used is ``max(phi, 2 * k * dt)``
(:meth:`boundary_layer`; measured stable up to about 1.5x the nominal actuator gain over dt = 0.05..0.25).
``discrete_layer=False`` disables that widening (a near-sign law, kept for chattering comparisons).
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from planners.types import RobotLimits

from .base import BaseController
from .pid import _check_dt, _per_axis
from .plant import NOMINAL_PLANT, PlantParams, clip_control


class SMCController(BaseController):
    """Integral sliding-mode control with boundary-layer saturation.

    Parameters (scalars or length-3 per-axis): ``k`` reaching gain [acceleration units, must exceed the disturbance
    bound], ``lam`` surface slope [1/s], ``phi`` boundary-layer half width [velocity units], ``integral_limit`` bound
    on ``|lam * z|`` in velocity units (default ``(v_max, v_max, w_max)``); together with conditional integration while
    saturated it is the anti-windup of the error integral.
    """

    name = "smc"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, *, k=3.0, lam=3.0,
                 phi=0.2, integral_limit=None, discrete_layer: bool = True, **params: object) -> None:
        super().__init__(limits=limits, plant=plant, **params)
        self.k = _per_axis(k, "k")
        self.lam = _per_axis(lam, "lam")
        self.phi = _per_axis(phi, "phi")
        if integral_limit is None:
            integral_limit = (self.limits.v_max, self.limits.v_max, self.limits.w_max)
        self.integral_limit = _per_axis(integral_limit, "integral_limit")
        if np.any(self.k <= 0.0) or np.any(self.lam <= 0.0) or np.any(self.phi <= 0.0):
            raise ValueError("k, lam and phi must be positive")
        if np.any(self.integral_limit <= 0.0):
            raise ValueError("integral_limit must be positive")
        self.discrete_layer = bool(discrete_layer)
        gain = _per_axis(plant.gain, "plant.gain")
        if np.any(gain <= 0.0):
            raise ValueError("nominal plant gain must be positive")
        self._inv_gain = 1.0 / gain
        self._damp = _per_axis(plant.damping, "plant.damping")
        self._z_max = self.integral_limit / self.lam
        self._batch: Optional[int] = None
        self.reset()

    def boundary_layer(self, dt: float) -> np.ndarray:
        """Boundary-layer half width per axis actually used at step ``dt``."""
        dt = _check_dt(dt)
        return np.maximum(self.phi, 2.0 * self.k * dt) if self.discrete_layer else self.phi.copy()

    # -- state -----------------------------------------------------------------------------------------------------
    def reset(self, batch_size: Optional[int] = None) -> None:
        """Clear the error integrals. ``None`` re-sizes lazily on the next call."""
        self._batch = None
        self._started = False
        if batch_size is not None:
            if int(batch_size) < 1:
                raise ValueError(f"batch_size must be >= 1; got {batch_size}")
            self._alloc(int(batch_size))

    def _alloc(self, n: int) -> None:
        self._batch = n
        self._started = False
        self._z = np.zeros((n, 3))
        self._s = np.zeros((n, 3))

    def _prepare(self, n: int) -> None:
        if self._batch is None:
            self._alloc(n)
        elif n != self._batch:
            raise ValueError(f"batch size changed from {self._batch} to {n}; call reset() first")

    @property
    def surface(self) -> np.ndarray:
        """Sliding variable ``s`` at the last call ``[B, 3]`` (copy); empty before the first call."""
        return np.zeros((0, 3)) if self._batch is None else self._s.copy()

    @property
    def integral(self) -> np.ndarray:
        """Error integrals ``z`` ``[B, 3]`` (copy); empty before the first call."""
        return np.zeros((0, 3)) if self._batch is None else self._z.copy()

    # -- control law -----------------------------------------------------------------------------------------------
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        dt = _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        e = t - c
        if not self._started:
            self._z = np.clip(-e / self.lam, -self._z_max, self._z_max)
            self._started = True
        s = e + self.lam * self._z
        u_eq = self._damp * c + self.lam * e
        u = (u_eq + self.k * np.clip(s / self.boundary_layer(dt), -1.0, 1.0)) * self._inv_gain
        sat_u = clip_control(u, self.limits)
        # frozen only where saturated and the error pushes the output further out
        aggravating = (np.abs(u) > np.abs(sat_u) + 1e-12) & (e * u > 0.0)
        z_new = np.where(aggravating, self._z, self._z + dt * e)
        self._z = np.clip(z_new, -self._z_max, self._z_max)
        self._s = s
        return self._finish(u, squeeze)
