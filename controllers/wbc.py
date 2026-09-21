"""Whole-body controller for a four-wheel omnidirectional (mecanum, X arrangement) base.

Wheel torques ``tau`` (4, FL FR RL RR) act on the body through the allocation matrix ``A`` (3x4): ``u = A tau`` is the
body acceleration ``(ax, ay, alpha)``. Derivation (x forward, y left, wheels at ``(+-lx, +-ly)``, ``L = lx + ly``,
radius ``rw``, mass ``m``, yaw inertia ``I``): the rim speeds are ``w = J v`` with

    J = 1/rw * [[1, -1, -L], [1, 1, L], [1, 1, -L], [1, -1, L]]          (rows FL, FR, RL, RR)

and power balance ``tau^T w = F^T v`` gives the body wrench ``F = J^T tau``; dividing by ``diag(m, m, I)`` yields

    A = diag(1/m, 1/m, 1/I) J^T.

``A`` has rank 3, so one wheel-torque direction produces no body motion (``n = (1, 1, -1, -1) / 2``: the internal
squeeze of front against rear wheels). The layer-3 interface carries no heading, so ``A`` is expressed in the frame of
the twist (the world axes); a heading-dependent rotation would only re-label the wheels. Units are normalised (mass
and inertia are relative). The default ``tau_max`` (0.35) is sized so that the minimum-norm allocation of every demand
inside the actuator envelope of :class:`planners.types.RobotLimits` (``|(ax, ay)| <= a_max``, ``|alpha| <= alpha_max``)
fits: the worst wheel needs 0.323. Nominal operation is therefore never wheel-limited; smaller ``tau_max`` values are
for studying saturation.

Task priority (solved as two exact stages instead of one regularised QP)
1. Primary task: ``min_tau 1/2 |A tau - a_des|_W^2  s.t. |tau_i| <= tau_max`` with the FISTA box-QP solver
   (:func:`controllers.qp_utils.solve_box_qp`), started from the clipped minimum-norm solution ``A^+ a_des`` (already the
   answer while the wheels have slack). The optimum body acceleration ``A tau*`` is unique because ``W`` is positive
   definite, even though ``tau*`` is not.
2. Secondary task: among all box-feasible torques that realise the same ``A tau*`` (a segment ``tau1 + s n``, since the
   null space is one-dimensional) take the one of minimum ``|tau|``: closed form ``s = -tau1.n`` clipped to the box.
This is the limit ``eps -> 0`` of the penalised problem ``|A tau - a_des|_W^2 + eps |tau|^2`` but without its ``O(eps)``
bias on the primary task and without its ``1/eps`` ill-conditioning (which would stall a first-order solver).

Desired acceleration: the nominal plant ``dv/dt = gain u - damping v`` is feedback-linearised so that the twist error
follows ``de/dt = -kp e``: ``a_des = (kp (target - current) + damping current) / gain`` (``kp`` is capped at ``1/dt``, the
dead-beat gain of the sampled loop). The output is the *achievable* body acceleration ``A tau`` passed through
``clip_control`` (a no-op for the default ``tau_max`` inside the actuator envelope).
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from planners.types import RobotLimits

from .base import BaseController
from .plant import NOMINAL_PLANT, PlantParams
from .qp_utils import estimate_lipschitz, solve_box_qp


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


def mecanum_allocation(wheel_radius: float = 0.1, half_length: float = 0.25, half_width: float = 0.2,
                       mass: float = 1.0, inertia: float = 0.06) -> np.ndarray:
    """Allocation matrix ``A`` (3x4) of a mecanum-X base: body acceleration ``(ax, ay, alpha) = A @ tau``."""
    if min(wheel_radius, half_length, half_width, mass, inertia) <= 0.0:
        raise ValueError("wheel geometry, mass and inertia must be > 0")
    span = half_length + half_width
    jac_t = np.array([[1.0, 1.0, 1.0, 1.0],
                      [-1.0, 1.0, 1.0, -1.0],
                      [-span, span, -span, span]]) / wheel_radius
    return jac_t / np.array([mass, mass, inertia])[:, None]


class WBCController(BaseController):
    """Task-prioritised wheel-torque allocation; ``step`` returns the achievable body acceleration.

    Parameters: ``kp`` (scalar or per axis) desired error decay rate [1/s]; wheel geometry ``wheel_radius``,
    ``half_length``, ``half_width``, ``mass``, ``inertia`` (see :func:`mecanum_allocation`); ``tau_max`` wheel torque
    bound; ``task_weights`` the diagonal of ``W`` (per axis); ``qp_tol`` / ``qp_max_iter`` for the primary-task solver.

    After a call: ``last_torque`` ``[B, 4]``, ``last_desired`` ``[B, 3]`` (``a_des``) and ``last_info`` with
    ``primary_error`` (``|A tau - a_des|_W``, per agent), ``saturated`` (any wheel at its bound) and ``iterations``.
    An agent whose target or current twist is not finite gets a NaN control and NaN report entries; the others are not
    affected. An empty batch ``(0, 3)`` returns ``(0, 3)``.
    """

    name = "wbc"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, *, kp=3.0,
                 wheel_radius: float = 0.1, half_length: float = 0.25, half_width: float = 0.2, mass: float = 1.0,
                 inertia: float = 0.06, tau_max: float = 0.35, task_weights=1.0, qp_tol: float = 1e-11,
                 qp_max_iter: int = 500, **params: object) -> None:
        super().__init__(limits=limits, plant=plant, **params)
        self.kp = _per_axis(kp, "kp")
        if np.any(self.kp <= 0.0):
            raise ValueError("kp must be > 0")
        if tau_max <= 0.0:
            raise ValueError("tau_max must be > 0")
        self.tau_max = float(tau_max)
        self.weights = _per_axis(task_weights, "task_weights")
        if np.any(self.weights <= 0.0):
            raise ValueError("task_weights must be > 0")
        self.qp_tol = float(qp_tol)
        self.qp_max_iter = int(qp_max_iter)
        self.A = mecanum_allocation(wheel_radius, half_length, half_width, mass, inertia)
        if np.linalg.matrix_rank(self.A) != 3:
            raise ValueError("allocation matrix must have rank 3")
        self._gain = np.asarray(self.plant.gain, dtype=np.float64)
        self._damp = np.asarray(self.plant.damping, dtype=np.float64)
        if np.any(self._gain <= 0.0):
            raise ValueError("nominal plant gain must be > 0")
        # constants of the two stages
        self._H = self.A.T @ (self.weights[:, None] * self.A)
        self._L = float(estimate_lipschitz(self._H))
        self._AtW = self.A.T * self.weights  # A^T W, [4, 3]
        self._pinv = np.linalg.pinv(self.A)  # [4, 3], minimum-norm solve of A tau = a
        _, _, vt = np.linalg.svd(self.A)
        n = vt[-1]
        self._null = n if n[np.argmax(np.abs(n))] > 0 else -n  # unit null vector, fixed sign
        self._bound = np.full(4, self.tau_max)
        self._batch: Optional[int] = None
        self.last_torque = np.zeros((0, 4))
        self.last_desired = np.zeros((0, 3))
        self.last_info: dict = {}
        self.reset()

    # -- state (none besides the batch size check) -----------------------------------------------------------------
    def reset(self, batch_size: Optional[int] = None) -> None:
        """The controller is memoryless; this only pins the batch size (``None`` = size chosen by the next call)."""
        self._batch = None
        if batch_size is not None:
            if int(batch_size) < 1:
                raise ValueError(f"batch_size must be >= 1; got {batch_size}")
            self._batch = int(batch_size)

    def _prepare(self, n: int) -> None:
        if self._batch is None:
            self._batch = n
        elif n != self._batch:
            raise ValueError(f"batch size changed from {self._batch} to {n}; call reset() first")

    # -- allocation ------------------------------------------------------------------------------------------------
    def allocate(self, a_des: np.ndarray) -> tuple[np.ndarray, dict]:
        """Wheel torques ``[B, 4]`` for desired body accelerations ``a_des`` ``[B, 3]`` (the two stages above)."""
        a_des = np.atleast_2d(np.asarray(a_des, dtype=np.float64))
        x0 = a_des @ self._pinv.T
        tau, info = solve_box_qp(self._H, -(a_des @ self._AtW.T), -self._bound, self._bound, x0=x0,
                                 max_iter=self.qp_max_iter, tol=self.qp_tol, lipschitz=self._L)
        n = self._null
        # feasible range of s in tau + s n (all |n_i| > 0 for a mecanum base)
        s_a, s_b = (-self._bound - tau) / n, (self._bound - tau) / n
        s_lo = np.minimum(s_a, s_b).max(axis=1)
        s_hi = np.maximum(s_a, s_b).min(axis=1)
        s = np.clip(-(tau @ n), np.minimum(s_lo, 0.0), np.maximum(s_hi, 0.0))
        tau = np.clip(tau + s[:, None] * n, -self._bound, self._bound)
        return tau, info

    # -- control law -----------------------------------------------------------------------------------------------
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        dt = _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        if t.shape[0] == 0:  # the solver has nothing to reduce over: answer directly
            self.last_torque, self.last_desired = np.zeros((0, 4)), np.zeros((0, 3))
            self.last_info = {"primary_error": np.zeros(0), "saturated": np.zeros(0, dtype=bool), "iterations": 0}
            return np.zeros((0, 3))
        # a non-finite twist would only make the solver spin on NaN (or clip an infinity into a plausible command):
        # allocate a placeholder for that agent and report NaN instead
        ok = np.isfinite(t).all(axis=1) & np.isfinite(c).all(axis=1)
        all_ok = bool(ok.all())
        if not all_ok:
            t, c = np.where(ok[:, None], t, 0.0), np.where(ok[:, None], c, 0.0)
        kp = np.minimum(self.kp, 1.0 / dt)
        a_des = (kp * (t - c) + self._damp * c) / self._gain
        tau, info = self.allocate(a_des)
        u = tau @ self.A.T
        err = u - a_des
        primary = np.sqrt((self.weights * err * err).sum(axis=1))
        saturated = (np.abs(tau) >= self.tau_max * (1.0 - 1e-9)).any(axis=1)
        if not all_ok:
            u, tau, a_des, primary = u.copy(), tau.copy(), a_des.copy(), primary.copy()
            u[~ok], tau[~ok], a_des[~ok], primary[~ok] = np.nan, np.nan, np.nan, np.nan
            saturated &= ok
        self.last_torque = tau
        self.last_desired = a_des
        self.last_info = {"primary_error": primary, "saturated": saturated, "iterations": info["iterations"]}
        return self._finish(u, squeeze)
