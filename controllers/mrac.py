"""Model-reference adaptive twist controller (direct MRAC, per axis, batched).

Reference model (first order, time constant ``tau_ref``; ``a_m = 1 / tau_ref``)::

    v_m' = a_m * (target - v_m)

Control law with per-agent adaptive feedforward and feedback gains::

    u = theta_r * target + theta_v * twist

For a plant ``v' = g*u - d*v`` the matching gains are ``theta_r* = a_m / g`` and ``theta_v* = (d - a_m) / g``. They are
initialised from the nominal plant, so on the nominal plant the closed loop equals the reference model and nothing
adapts; on a plant with a different gain the gradient (Lyapunov, sign of the gain known) law::

    e_m = twist - v_m,      theta' = -gamma * sgn(g) * e_m * regressor / N - sigma * (theta - theta0)

drives ``e_m`` to zero. The regressors are ``target`` for ``theta_r`` and ``twist`` for ``theta_v``. The normalisation
``N = 1 + |reg|^2 + gamma * dt^2 * 2|g0| * |reg|^2`` keeps the update bounded whatever the signal size and, through its
last term, keeps the per-step loop gain of the sampled adaptation below one for plant gains up to about twice the
nominal one (without it the adaptation itself goes unstable at dt = 0.25). Robustness modifications: ``sigma`` leaks the gains back to their
nominal values (sigma-modification), the gains are projected onto a box (``gain_ratio`` is the assumed uncertainty of the
plant gain, see :attr:`theta_bounds`), and adaptation is frozen on axes whose previous output saturated (a saturated
actuator would otherwise look like a gain error and wind the parameters up).

The plant gain is assumed to keep the sign of the nominal one. The reference model is advanced with an explicit Euler
step (the same as the plant) limited to ``min(1, a_m * dt)`` per step, so it stays stable when ``dt > tau_ref``.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from planners.types import RobotLimits

from .base import BaseController
from .pid import _check_dt, _per_axis
from .plant import NOMINAL_PLANT, PlantParams, clip_control


class MRACController(BaseController):
    """Direct MRAC on the twist error with projection and sigma-modification.

    Parameters (scalars or length-3 per-axis): ``tau_ref`` reference model time constant [s], ``gamma`` adaptation
    rate, ``sigma`` leakage rate towards the nominal gains [1/s], ``gain_ratio`` (> 1) assumed plant-gain uncertainty
    range ``[g0 / gain_ratio, g0 * gain_ratio]`` that sets the projection box. ``gamma = 0`` freezes the gains at the
    nominal design (the fixed-gain baseline).
    """

    name = "mrac"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, *, tau_ref=0.4,
                 gamma=150.0, sigma=0.01, gain_ratio=4.0, **params: object) -> None:
        super().__init__(limits=limits, plant=plant, **params)
        self.tau_ref = _per_axis(tau_ref, "tau_ref")
        self.gamma = _per_axis(gamma, "gamma")
        self.sigma = _per_axis(sigma, "sigma")
        self.gain_ratio = _per_axis(gain_ratio, "gain_ratio")
        if np.any(self.tau_ref <= 0.0):
            raise ValueError("tau_ref must be positive")
        if np.any(self.gamma < 0.0) or np.any(self.sigma < 0.0):
            raise ValueError("gamma and sigma must be >= 0")
        if np.any(self.gain_ratio < 1.0):
            raise ValueError("gain_ratio must be >= 1")
        g0 = _per_axis(plant.gain, "plant.gain")
        d0 = _per_axis(plant.damping, "plant.damping")
        if np.any(g0 == 0.0):
            raise ValueError("nominal plant gain must be non-zero")
        self._sgn = np.sign(g0)
        self._g_hat = 2.0 * np.abs(g0)
        a_m = 1.0 / self.tau_ref
        self._a_m = a_m
        # nominal matching gains
        self._theta_r0 = a_m / g0
        self._theta_v0 = (d0 - a_m) / g0
        # projection box: theta_r spans the matching value for g in [g0/ratio, g0*ratio];
        # theta_v is bounded symmetrically by ratio * (a_m + d0) / |g0| (covers damping 0 .. a_m + d0)
        r_lo, r_hi = self._theta_r0 / self.gain_ratio, self._theta_r0 * self.gain_ratio
        self._r_lo, self._r_hi = np.minimum(r_lo, r_hi), np.maximum(r_lo, r_hi)
        v_bound = self.gain_ratio * (a_m + np.abs(d0)) / np.abs(g0)
        self._v_lo, self._v_hi = -v_bound, v_bound
        self._batch: Optional[int] = None
        self.reset()

    @property
    def theta_bounds(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Projection box ``(theta_r_lo, theta_r_hi, theta_v_lo, theta_v_hi)``, each of shape ``(3,)``."""
        return self._r_lo.copy(), self._r_hi.copy(), self._v_lo.copy(), self._v_hi.copy()

    @property
    def nominal_theta(self) -> tuple[np.ndarray, np.ndarray]:
        """Nominal-design gains ``(theta_r0, theta_v0)``, each of shape ``(3,)``."""
        return self._theta_r0.copy(), self._theta_v0.copy()

    # -- state -----------------------------------------------------------------------------------------------------
    def reset(self, batch_size: Optional[int] = None) -> None:
        """Restore the nominal gains and forget the reference state. ``None`` re-sizes lazily on the next call."""
        self._batch = None
        self._started = False
        if batch_size is not None:
            if int(batch_size) < 1:
                raise ValueError(f"batch_size must be >= 1; got {batch_size}")
            self._alloc(int(batch_size))

    def _alloc(self, n: int) -> None:
        self._batch = n
        self._started = False
        self._theta_r = np.tile(self._theta_r0, (n, 1))
        self._theta_v = np.tile(self._theta_v0, (n, 1))
        self._v_m = np.zeros((n, 3))
        self._frozen = np.zeros((n, 3), dtype=bool)

    def _prepare(self, n: int) -> None:
        if self._batch is None:
            self._alloc(n)
        elif n != self._batch:
            raise ValueError(f"batch size changed from {self._batch} to {n}; call reset() first")

    @property
    def theta_r(self) -> np.ndarray:
        """Adaptive feedforward gains ``[B, 3]`` (copy); empty before the first call."""
        return np.zeros((0, 3)) if self._batch is None else self._theta_r.copy()

    @property
    def theta_v(self) -> np.ndarray:
        """Adaptive feedback gains ``[B, 3]`` (copy); empty before the first call."""
        return np.zeros((0, 3)) if self._batch is None else self._theta_v.copy()

    @property
    def reference(self) -> np.ndarray:
        """Reference-model twist ``[B, 3]`` (copy); empty before the first call."""
        return np.zeros((0, 3)) if self._batch is None else self._v_m.copy()

    # -- control law -----------------------------------------------------------------------------------------------
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        dt = _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        if not self._started:
            self._v_m = c.copy()
            self._started = True
        e_m = c - self._v_m
        reg2 = t * t + c * c
        rate = np.where(self._frozen, 0.0, self.gamma)
        norm = 1.0 + reg2 + rate * dt * dt * self._g_hat * reg2
        d_r = -rate * self._sgn * e_m * t / norm - self.sigma * (self._theta_r - self._theta_r0)
        d_v = -rate * self._sgn * e_m * c / norm - self.sigma * (self._theta_v - self._theta_v0)
        self._theta_r = np.clip(self._theta_r + dt * d_r, self._r_lo, self._r_hi)
        self._theta_v = np.clip(self._theta_v + dt * d_v, self._v_lo, self._v_hi)
        u = self._theta_r * t + self._theta_v * c
        sat_u = clip_control(u, self.limits)
        self._frozen = np.abs(u) > np.abs(sat_u) + 1e-12
        self._v_m = self._v_m + np.minimum(1.0, self._a_m * dt) * (t - self._v_m)
        return self._finish(u, squeeze)
