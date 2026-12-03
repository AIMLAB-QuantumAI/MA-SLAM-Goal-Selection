"""Discrete LQR twist controller designed on the nominal plant model (per axis, batched).

Nominal model per axis (the same explicit-Euler step :class:`controllers.plant.PlanarBody` takes)::

    x = twist - target,   w = u - u_eq,   u_eq = damping / gain * target        (equilibrium input of the nominal model)
    x[k+1] = (1 - damping*dt) * x[k] + gain*dt * w[k]

The continuous cost ``integral(Q x^2 + R w^2) dt`` is discretised as ``dt * (Q x^2 + R w^2)`` per step, so ``Q`` and
``R`` keep their meaning when ``dt`` changes. With ``integral_action=True`` the state is extended with
``z[k+1] = z[k] + dt * x[k]`` (weight ``Qi``), which removes the steady-state error under a constant disturbance or a
model mismatch. The law is ``u = u_eq - K [x; z]``; ``K`` comes from the discrete algebraic Riccati equation solved by
direct iteration of the Riccati recursion (no scipy) and is cached per ``dt``.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from planners.types import RobotLimits

from .base import BaseController
from .plant import NOMINAL_PLANT, PlantParams, clip_control
from .pid import _check_dt, _per_axis

_CACHE_MAX = 64


def solve_dare(A: np.ndarray, B: np.ndarray, Q: np.ndarray, R: np.ndarray, tol: float = 1e-13,
               max_iter: int = 200_000) -> tuple[np.ndarray, np.ndarray]:
    """Solve ``P = Q + A'PA - A'PB (R + B'PB)^-1 B'PA`` by iterating the Riccati recursion from ``P = Q``.

    Returns ``(P, K)`` with the optimal state feedback ``w = -K x``, ``K = (R + B'PB)^-1 B'PA``.
    """
    A, B, Q, R = (np.atleast_2d(np.asarray(m, dtype=np.float64)) for m in (A, B, Q, R))
    P = Q.copy()
    for _ in range(max_iter):
        BtP = B.T @ P
        K = np.linalg.solve(R + BtP @ B, BtP @ A)
        P_next = Q + A.T @ P @ (A - B @ K)
        P_next = 0.5 * (P_next + P_next.T)
        delta = np.max(np.abs(P_next - P))
        P = P_next
        if delta <= tol * max(1.0, float(np.max(np.abs(P)))):
            break
    else:
        raise RuntimeError("Riccati iteration did not converge (is (A, B) stabilisable?)")
    BtP = B.T @ P
    return P, np.linalg.solve(R + BtP @ B, BtP @ A)


class LQRController(BaseController):
    """LQR on the nominal twist dynamics ``d(twist)/dt = gain*u - damping*twist``.

    Parameters (scalars or length-3 per-axis): ``Q`` weight on the twist error, ``R`` weight on the control effort,
    ``Qi`` weight on the error integral (only with ``integral_action``); ``integral_limit`` bounds the integral
    feedback term ``|Kz * z|`` in acceleration units (default ``(a_max, a_max, alpha_max)``) and, together with
    conditional integration while saturated, is the anti-windup of the extended state.
    """

    name = "lqr"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, *, Q=1.0, R=0.05,
                 Qi=9.0, integral_action: bool = False, integral_limit=None, **params: object) -> None:
        super().__init__(limits=limits, plant=plant, **params)
        self.Q = _per_axis(Q, "Q")
        self.R = _per_axis(R, "R")
        self.Qi = _per_axis(Qi, "Qi")
        if np.any(self.Q <= 0.0) or np.any(self.R <= 0.0) or np.any(self.Qi <= 0.0):
            raise ValueError("Q, R and Qi must be positive")
        self.integral_action = bool(integral_action)
        if integral_limit is None:
            integral_limit = (self.limits.a_max, self.limits.a_max, self.limits.alpha_max)
        self.integral_limit = _per_axis(integral_limit, "integral_limit")
        self._nom_gain = _per_axis(plant.gain, "plant.gain")
        self._nom_damp = _per_axis(plant.damping, "plant.damping")
        if np.any(self._nom_gain == 0.0):
            raise ValueError("nominal plant gain must be non-zero")
        self._u_eq_scale = self._nom_damp / self._nom_gain
        self._designs: dict[float, tuple[np.ndarray, np.ndarray]] = {}
        self._batch: Optional[int] = None
        self.reset()

    # -- design ----------------------------------------------------------------------------------------------------
    def model(self, dt: float, axis: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Discrete nominal model ``(A, B, Qd, Rd)`` of one axis at step ``dt`` (with the integral state if enabled)."""
        a = 1.0 - self._nom_damp[axis] * dt
        b = self._nom_gain[axis] * dt
        if self.integral_action:
            return (np.array([[a, 0.0], [dt, 1.0]]), np.array([[b], [0.0]]),
                    dt * np.diag([self.Q[axis], self.Qi[axis]]), dt * np.array([[self.R[axis]]]))
        return np.array([[a]]), np.array([[b]]), dt * np.array([[self.Q[axis]]]), dt * np.array([[self.R[axis]]])

    def _design(self, dt: float) -> tuple[np.ndarray, np.ndarray]:
        hit = self._designs.get(dt)
        if hit is not None:
            return hit
        n = 2 if self.integral_action else 1
        K = np.zeros((3, n))
        P = np.zeros((3, n, n))
        for axis in range(3):
            P[axis], k = solve_dare(*self.model(dt, axis))
            K[axis] = k[0]
        K.flags.writeable = False
        P.flags.writeable = False
        if len(self._designs) >= _CACHE_MAX:
            self._designs.pop(next(iter(self._designs)))
        self._designs[dt] = (K, P)
        return K, P

    def gain(self, dt: float) -> np.ndarray:
        """Feedback gains ``K[axis, :]`` (columns: ``x`` and, with ``integral_action``, ``z``), cached per ``dt``."""
        return self._design(_check_dt(dt))[0]

    def riccati(self, dt: float) -> np.ndarray:
        """Riccati solutions ``P[axis]`` (cost-to-go matrices) of the design at ``dt``."""
        return self._design(_check_dt(dt))[1]

    # -- state -----------------------------------------------------------------------------------------------------
    def reset(self, batch_size: Optional[int] = None) -> None:
        """Clear the error integrals. ``None`` re-sizes lazily on the next call."""
        self._batch = None
        if batch_size is not None:
            if int(batch_size) < 1:
                raise ValueError(f"batch_size must be >= 1; got {batch_size}")
            self._alloc(int(batch_size))

    def _alloc(self, n: int) -> None:
        self._batch = n
        self._z = np.zeros((n, 3))

    def _prepare(self, n: int) -> None:
        if self._batch is None:
            self._alloc(n)
        elif n != self._batch:
            raise ValueError(f"batch size changed from {self._batch} to {n}; call reset() first")

    @property
    def integral(self) -> np.ndarray:
        """Integral state ``z`` of the extended model ``[B, 3]`` (copy); empty before the first call."""
        return np.zeros((0, 3)) if self._batch is None else self._z.copy()

    # -- control law -----------------------------------------------------------------------------------------------
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        dt = _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        K = self._design(dt)[0]
        x = c - t
        u = self._u_eq_scale * t - K[:, 0] * x
        if self.integral_action:
            kz = K[:, 1]
            u = u - kz * self._z
            z_new = self._z + dt * x
            sat_u = clip_control(u, self.limits)
            # frozen only where saturated and the extra integral would push the output further out
            aggravating = (np.abs(u) > np.abs(sat_u) + 1e-12) & ((u - sat_u) * (-kz * x) > 0.0)
            z_new = np.where(aggravating, self._z, z_new)
            z_max = np.where(kz != 0.0, self.integral_limit / np.where(kz != 0.0, np.abs(kz), 1.0), np.inf)
            self._z = np.clip(z_new, -z_max, z_max)
        return self._finish(u, squeeze)
