"""Disturbance observer (DOB) wrapped around an inner controller.

The nominal plant is ``dv/dt = gain u - damping v + d`` with ``d`` the lumped disturbance (pushes, friction and gain
errors all end up in it). At every call the observer inverts the nominal dynamics over the interval since the previous
call, using the acceleration that was actually applied then,

    d_raw = (v_k - v_{k-1}) / dt_prev - (gain u_{k-1} - damping v_{k-1}),

and smooths it with a first-order low-pass filter of bandwidth ``bandwidth`` [rad/s],
``d_hat += (1 - exp(-bandwidth dt_prev)) (d_raw - d_hat)``. The control is the inner controller's output minus the
estimate mapped through the nominal input gain: ``u = u_inner - d_hat / gain``. For the plant of
:mod:`controllers.plant` (forward Euler) whose gain and damping equal the nominal ones, ``d_raw`` equals the true
disturbance exactly and does not depend on the controller: the observer then adds no feedback loop of its own, ``d_hat``
follows a constant disturbance as a first-order lag and the compensation removes its steady-state effect, whatever the
inner law is.

Model mismatch closes a loop. With true gain ``g`` and damping ``b`` (nominal ``gn``, ``bn``) the raw estimate is
``d_raw = d + (g - gn) u_{k-1} + (bn - b) v_{k-1}``: it contains the applied input, so the observer feeds ``u`` back
through a one-step delay. The steady state stays right (the loop makes the plant look nominal), but the loop can go
unstable when the filter is fast relative to the sample time. Measured on the internal P law (``kp = 3``, nominal
``gain = 1``, ``damping = 0.3``, checked with the closed-loop eigenvalues and by rollouts on :class:`PlanarBody`):

    dt = 0.25 s   bandwidth 8: stable for gain up to ~1.5   bandwidth 2 (default): up to ~2.0   bandwidth 1: up to ~2.3
    dt = 0.10 s   bandwidth 8: stable for gain up to ~2.6   bandwidth 2 (default): up to ~4.6

(the limit shrinks a little for large plant damping). The default of 2 rad/s (``bandwidth * dt = 0.5`` at the 0.25 s
micro-step) keeps a margin over the plausible ``+-50 %`` actuator gain error; the price is a slower estimate (time
constant 0.5 s) and about 3x instead of 6-10x attenuation of a slowly varying (sinusoidal) disturbance. Lower the
bandwidth further for larger gain uncertainty, raise it for faster disturbances on a well-identified plant.

* Default inner controller (``inner=None``): a P law with nominal damping compensation,
  ``u_inner = (kp (target - current) + damping current) / gain`` (``kp`` capped at ``1/dt``, the dead-beat gain), which has
  zero steady-state error on the nominal plant and ``|d| / kp`` under a constant disturbance. Any
  :class:`controllers.base.BaseController` can be passed instead; the observer only adds its compensation on top and
  forwards ``reset`` to it.
* ``d_hat`` is bounded by the actuator envelope ``gain * (a_max, a_max, alpha_max)`` (compensation beyond what the
  actuators can deliver is meaningless), and it is held while the twist sits on the plant's speed limit (there the
  missing acceleration is caused by the clipping, not by a disturbance, and following it would wind the input up).
* The estimate is updated with the interval of the *previous* call, so a non-constant ``dt`` is handled; the first call
  after ``reset`` has no previous sample and starts from ``d_hat = 0``.
* An agent whose target or current twist is not finite gets a NaN control; its observer state is not touched by that
  sample and it restarts (no previous sample, ``d_hat`` held) at its next finite input. Other agents are not affected.
  An empty batch ``(0, 3)`` returns ``(0, 3)``.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from planners.types import RobotLimits

from .base import BaseController
from .plant import NOMINAL_PLANT, PlantParams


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


class DOBController(BaseController):
    """Inner controller plus a disturbance observer.

    Parameters: ``inner`` (a ``BaseController`` or ``None`` for the internal P law with gain ``kp``, scalar or per axis),
    ``bandwidth`` of the low-pass filter [rad/s] (see the module docstring for the trade-off against gain mismatch).
    ``disturbance_estimate`` ``[B, 3]`` returns the current ``d_hat``.
    """

    name = "dob"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, *,
                 inner: Optional[BaseController] = None, kp=3.0, bandwidth: float = 2.0, **params: object) -> None:
        super().__init__(limits=limits, plant=plant, **params)
        if inner is not None and not isinstance(inner, BaseController):
            raise TypeError(f"inner must be a BaseController or None; got {type(inner).__name__}")
        self.inner = inner
        self.kp = _per_axis(kp, "kp")
        if np.any(self.kp <= 0.0):
            raise ValueError("kp must be > 0")
        if not (bandwidth > 0.0 and np.isfinite(bandwidth)):
            raise ValueError(f"bandwidth must be positive and finite; got {bandwidth}")
        self.bandwidth = float(bandwidth)
        self._gain = np.asarray(self.plant.gain, dtype=np.float64)
        self._damp = np.asarray(self.plant.damping, dtype=np.float64)
        if np.any(self._gain <= 0.0):
            raise ValueError("nominal plant gain must be > 0")
        self._d_max = self._gain * np.array([self.limits.a_max, self.limits.a_max, self.limits.alpha_max])
        self._batch: Optional[int] = None
        self.reset()

    # -- state -----------------------------------------------------------------------------------------------------
    def reset(self, batch_size: Optional[int] = None) -> None:
        """Clear the estimate (and the inner controller). ``None`` re-sizes lazily on the next call."""
        self._batch = None
        self._started = np.zeros(0, dtype=bool)
        if batch_size is not None:
            if int(batch_size) < 1:
                raise ValueError(f"batch_size must be >= 1; got {batch_size}")
            self._alloc(int(batch_size))
        if self.inner is not None:
            self.inner.reset(batch_size)

    def _alloc(self, n: int) -> None:
        self._batch = n
        self._started = np.zeros(n, dtype=bool)  # per agent: a valid previous sample exists
        self._d_hat = np.zeros((n, 3))
        self._v_prev = np.zeros((n, 3))
        self._u_prev = np.zeros((n, 3))
        self._dt_prev = 1.0

    def _prepare(self, n: int) -> None:
        if self._batch is None:
            self._alloc(n)
        elif n != self._batch:
            raise ValueError(f"batch size changed from {self._batch} to {n}; call reset() first")

    @property
    def disturbance_estimate(self) -> np.ndarray:
        """Current ``d_hat`` ``[B, 3]`` (copy); empty before the first call."""
        return np.zeros((0, 3)) if self._batch is None else self._d_hat.copy()

    # -- control law -----------------------------------------------------------------------------------------------
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        dt = _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        # a non-finite sample must not enter the observer state (or an inner controller's): use a placeholder, answer NaN
        ok = np.isfinite(t).all(axis=1) & np.isfinite(c).all(axis=1)
        all_ok = bool(ok.all())
        if not all_ok:
            t, c = np.where(ok[:, None], t, 0.0), np.where(ok[:, None], c, 0.0)
        watch = self._started & ok
        if watch.any():
            self._observe(c, watch)
        if self.inner is None:
            kp = np.minimum(self.kp, 1.0 / dt)
            u_in = (kp * (t - c) + self._damp * c) / self._gain
        else:
            if all_ok:
                t_in, c_in = np.asarray(target_twist, dtype=np.float64), np.asarray(current_twist, dtype=np.float64)
            else:
                t_in, c_in = (t[0], c[0]) if squeeze else (t, c)
            u_in = np.atleast_2d(self.inner.step(t_in, c_in, dt))
        u = self._finish(u_in - self._d_hat / self._gain, False)
        if not all_ok:
            u[~ok] = np.nan
        keep = ok[:, None]
        self._v_prev = np.where(keep, c, self._v_prev)
        self._u_prev = np.where(keep, u, self._u_prev)  # the applied (clipped) input, as the plant integrates it
        self._dt_prev = dt
        self._started = ok.copy()  # an agent with a bad sample restarts at its next good one
        return u[0] if squeeze else u

    def _observe(self, c: np.ndarray, watch: np.ndarray) -> None:
        """Update ``d_hat`` of the agents in ``watch`` (those with a valid previous and current sample)."""
        dt = self._dt_prev
        d_raw = (c - self._v_prev) / dt - (self._gain * self._u_prev - self._damp * self._v_prev)
        alpha = 1.0 - np.exp(-self.bandwidth * dt)
        d_new = np.clip(self._d_hat + alpha * (d_raw - self._d_hat), -self._d_max, self._d_max)
        # hold the estimate where the plant clips the twist (speed limit reached)
        at_limit = np.empty_like(c, dtype=bool)
        at_limit[:, :2] = (np.linalg.norm(c[:, :2], axis=1) >= self.limits.v_max * (1.0 - 1e-9))[:, None]
        at_limit[:, 2] = np.abs(c[:, 2]) >= self.limits.w_max * (1.0 - 1e-9)
        self._d_hat = np.where(at_limit | ~watch[:, None], self._d_hat, d_new)
