"""Gaussian-process residual control: nominal-model base law plus an online-learned compensation.

    u = clip( u_base(target, current) - r_hat(current) / gain_nominal )

``u_base`` is the P law with the nominal feed-forward of :mod:`controllers.drl` (``kp * e + damping * target / gain``).
``r_hat`` is the GP posterior mean of the *residual acceleration*, i.e. what the real plant did beyond the nominal model:

    r = (twist_now - twist_prev) / dt - (gain_nom * u_prev - damping_nom * twist_prev + disturbance_nom)

There is one independent GP per agent and per axis, with the scalar input ``twist_prev[axis] / s`` (``s = v_max`` or
``w_max``) and the scalar output ``r[axis]``: a friction/damping mismatch or a constant push is a function of the
velocity, which is what this input captures. A gain mismatch makes the residual depend on the applied ``u`` as well; it is
only partially absorbed (use MRAC for that). The plant limits the twist to ``v_max``/``w_max``; a transition that ends at
that limit shows a smaller acceleration than the model predicts and would be learned as a spurious residual, so keep the
target twists inside the speed limits.

GP model: zero mean, kernel ``signal_var * exp(-(x - x')^2 / (2 * length_scale^2))``, observation noise ``noise_var``.
Exact regression via a Cholesky factor of the ``(n, n)`` window kernel (numpy, batched over agents and axes); the
window (subset-of-data) keeps the most recent ``window`` samples (default 50) per agent and axis, so the cost is bounded
and stale dynamics are forgotten. The kernel matrix is stored per ring slot and updated by one row/column per sample.

Data collection: *implicit* by default (``auto_update=True``). Each ``step`` call turns the previous call into a training
pair: it remembers ``(current, returned u, dt)`` and, on the next call, uses the new ``current`` as ``twist_now`` (so
``dt`` of a call is taken as the time its control was applied for). Call :meth:`update` yourself (with
``auto_update=False``) when the applied control differs from the returned one, e.g. behind a safety filter.

A transition with a non-finite twist is dropped *per agent*: its ring slot stays allocated (the slot index is shared by the
fleet) but is masked out of that agent's GP, so healthy agents are unaffected and learn exactly as they would alone. Such
an agent therefore keeps up to one sample fewer per corrupt transition in its window; a step where every agent is corrupt
adds no slot at all.

Graceful degradation: below ``min_samples`` training pairs the compensation is exactly zero (the controller *is* the base
law). The posterior mean then shrinks towards zero away from the data, so unexplored velocities are not compensated.
The compensation is limited to ``comp_limit`` times the actuation limit per axis. ``last_variance`` holds the latent
predictive variance ``signal_var - k*^T (K + noise I)^-1 k*`` per axis (the prior ``signal_var`` without data).
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from planners.types import RobotLimits

from .drl import _LearnedController, _check_dt, _check_positive, p_law
from .plant import NOMINAL_PLANT, PlantParams, clip_control


def _forward_substitute(chol: np.ndarray, rhs: np.ndarray) -> np.ndarray:
    """Solve ``L z = rhs`` for lower-triangular ``chol[N, n, n]`` and ``rhs[N, n, m]`` (batched, loop over rows)."""
    z = np.empty_like(rhs)
    for i in range(chol.shape[1]):
        acc = rhs[:, i, :]
        if i:
            acc = acc - np.einsum("nj,njm->nm", chol[:, i, :i], z[:, :i, :])
        z[:, i, :] = acc / chol[:, i, i][:, None]
    return z


class GPController(_LearnedController):
    """Base law + GP compensation of the residual acceleration (see the module docstring).

    Parameters: ``window`` max samples kept per agent and axis (default 50); ``length_scale`` (normalised velocity
    units), ``signal_var`` (acceleration^2), ``noise_var`` RBF-GP hyper-parameters; ``min_samples`` samples needed before
    the compensation is applied (at most ``window``); ``comp_limit`` compensation bound as a fraction of the actuation limit;
    ``compensate=False`` returns the pure base law and learns nothing (baseline); ``auto_update`` implicit data
    collection from consecutive ``step`` calls.
    """

    name = "gp"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, seed: int = 0, *,
                 kp=4.0, feedforward: bool = True, window: int = 50, length_scale: float = 0.4, signal_var: float = 4.0,
                 noise_var: float = 1e-2, min_samples: int = 3, comp_limit: float = 0.75, compensate: bool = True,
                 auto_update: bool = True, **params: object) -> None:
        super().__init__(limits=limits, plant=plant, seed=seed, kp=kp, feedforward=feedforward, **params)
        if int(window) < 1:
            raise ValueError(f"window must be >= 1; got {window}")
        if int(min_samples) < 1 or int(min_samples) > int(window):
            raise ValueError(f"min_samples must lie in [1, window]; got {min_samples} with window {window}")
        self.window = int(window)
        self.length_scale = _check_positive(length_scale, "length_scale")
        self.signal_var = _check_positive(signal_var, "signal_var")
        self.noise_var = _check_positive(noise_var, "noise_var")
        self.min_samples = int(min_samples)
        self.comp_limit = _check_positive(comp_limit, "comp_limit")
        self.compensate = bool(compensate)
        self.auto_update = bool(auto_update)
        self._gain = np.asarray(plant.gain, dtype=np.float64)
        self._damping = np.asarray(plant.damping, dtype=np.float64)
        self._dist = np.asarray(plant.disturbance, dtype=np.float64)
        self.reset()

    # -- state -----------------------------------------------------------------------------------------------------
    def _alloc(self, n: Optional[int]) -> None:
        self._batch = n
        self._n = 0
        self._head = 0
        self._prev: Optional[tuple[np.ndarray, np.ndarray, float]] = None
        self._squeeze = False
        self._var = None
        if n is None:
            self._x = self._r = self._k = self._ok = None
            return
        w = self.window
        self._ok = np.zeros((n, 1, w))      # 1 where the slot holds a real sample of that agent, 0 if empty or corrupt
        self._x = np.zeros((n, 3, w))       # normalised twist inputs, one ring buffer per agent and axis
        self._r = np.zeros((n, 3, w))       # residual accelerations
        self._k = np.zeros((n, 3, w, w))    # noise-free kernel matrix by ring slot (noise is added on the diagonal)
        self._var = np.full((n, 3), self.signal_var)

    @property
    def n_samples(self) -> int:
        """Window slots in use (identical for every agent; never above ``window``). An agent whose transition was corrupt
        has the corresponding slot masked, so it holds fewer real training pairs than this."""
        return self._n if self._batch is not None else 0

    @property
    def last_variance(self) -> np.ndarray:
        """Latent predictive variance of the residual GP at the last query, ``(3,)`` or ``(B, 3)`` like the output."""
        if self._var is None:
            return np.full(3, self.signal_var)
        return self._var[0].copy() if self._squeeze else self._var.copy()

    def window_data(self) -> tuple[np.ndarray, np.ndarray]:
        """Copies of the window as ``(x[B, 3, n], r[B, 3, n])``, oldest sample first (normalised twist, residual).

        A slot masked because that agent's transition was corrupt reads as zeros in both arrays.
        """
        if self._batch is None:
            return np.zeros((0, 3, 0)), np.zeros((0, 3, 0))
        order = (self._head + np.arange(self._n)) % self.window if self._n == self.window else np.arange(self._n)
        return self._x[:, :, order].copy(), self._r[:, :, order].copy()

    @property
    def info(self) -> dict:
        """``{"n_samples", "variance", "active"}`` of the last step (``active``: compensation was applied)."""
        return {"n_samples": self.n_samples, "variance": self.last_variance,
                "active": self.compensate and self.n_samples >= self.min_samples}

    # -- data ------------------------------------------------------------------------------------------------------
    def nominal_acceleration(self, twist: np.ndarray, u: np.ndarray) -> np.ndarray:
        """Acceleration the nominal model predicts for control ``u`` at ``twist``."""
        return self._gain * u - self._damping * twist + self._dist

    def update(self, twist_prev, u_prev, twist_now, dt: float) -> np.ndarray:
        """Add one training pair from an observed transition; returns the residual acceleration (input shape).

        Use with ``auto_update=False``; with the implicit route on, every ``step`` already feeds the window.
        """
        dt = _check_dt(dt)
        tp, tn, squeeze = self._as_batch(twist_prev, twist_now)
        up = np.atleast_2d(np.asarray(u_prev, dtype=np.float64))
        if up.shape != tp.shape:
            raise ValueError(f"u_prev must match the twists; got {up.shape} and {tp.shape}")
        self._prepare(tp.shape[0])
        r = self._insert(tp, up, tn, dt)
        return r[0] if squeeze else r

    def _insert(self, twist_prev: np.ndarray, u_prev: np.ndarray, twist_now: np.ndarray, dt: float) -> np.ndarray:
        r = (twist_now - twist_prev) / dt - self.nominal_acceleration(twist_prev, u_prev)
        ok = np.all(np.isfinite(r), axis=1)           # per agent: a corrupt transition must not poison the Cholesky factor
        if not ok.any():
            return r
        x = np.where(ok[:, None], twist_prev / self._twist_scale, 0.0)
        slot = self._head
        n_new = min(self._n + 1, self.window)
        self._x[:, :, slot] = x
        self._r[:, :, slot] = np.where(ok[:, None], r, 0.0)
        self._ok[:, 0, slot] = ok
        kv = self.signal_var * np.exp(-0.5 * ((self._x[:, :, :n_new] - x[:, :, None]) / self.length_scale) ** 2)
        kv *= self._ok[:, :, :n_new] * self._ok[:, :, slot:slot + 1]   # a masked slot (older or new) is decoupled from the rest
        self._k[:, :, slot, :n_new] = kv
        self._k[:, :, :n_new, slot] = kv
        self._head = (slot + 1) % self.window
        self._n = n_new
        return r

    # -- prediction ------------------------------------------------------------------------------------------------
    def _predict(self, x_query: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Posterior mean and latent variance of the residual at ``x_query[B, 3]`` (exact GP, Cholesky)."""
        n = self._n
        b = x_query.shape[0]
        kmat = np.ascontiguousarray(self._k[:, :, :n, :n]).reshape(b * 3, n, n)   # own copy: the diagonal is modified
        diag = kmat.reshape(b * 3, n * n)[:, ::n + 1]                             # strided view of the diagonals
        diag += self.noise_var
        jitter = 0.0
        for _ in range(6):
            try:
                chol = np.linalg.cholesky(kmat)
                break
            except np.linalg.LinAlgError:            # numerically indefinite window: add diagonal jitter and retry
                jitter = max(10.0 * jitter, 1e-9 * self.signal_var)
                diag += jitter
        else:
            return np.zeros((b, 3)), np.full((b, 3), self.signal_var)
        xw = self._x[:, :, :n].reshape(b * 3, n)
        kstar = self.signal_var * np.exp(-0.5 * ((xw - x_query.reshape(b * 3, 1)) / self.length_scale) ** 2)
        kstar = kstar * np.broadcast_to(self._ok[:, :, :n], (b, 3, n)).reshape(b * 3, n)     # masked slots carry no data
        rhs = np.stack([self._r[:, :, :n].reshape(b * 3, n), kstar], axis=-1)
        z = _forward_substitute(chol, rhs)
        mean = np.einsum("ni,ni->n", z[:, :, 0], z[:, :, 1])
        var = np.maximum(self.signal_var - np.einsum("ni,ni->n", z[:, :, 1], z[:, :, 1]), 0.0)
        return mean.reshape(b, 3), var.reshape(b, 3)

    def base_law(self, target_twist, current_twist) -> np.ndarray:
        """The compensation-free law (same as ``reference_action``)."""
        return self.reference_action(target_twist, current_twist)

    # -- control law -----------------------------------------------------------------------------------------------
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        dt = _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self._prepare(t.shape[0])
        self._squeeze = squeeze
        u = p_law(t, c, self.kp, self.plant, self.feedforward)
        if not self.compensate:
            return self._finish(u, squeeze)
        if self.auto_update and self._prev is not None:
            prev_c, prev_u, prev_dt = self._prev
            self._insert(prev_c, prev_u, c, prev_dt)
        if self._n >= self.min_samples:
            mean, self._var = self._predict(c / self._twist_scale)
            comp = np.clip(mean / self._gain, -self.comp_limit * self._accel_scale, self.comp_limit * self._accel_scale)
            u = u - comp
        else:
            self._var = np.full(c.shape, self.signal_var)
        u_out = clip_control(u, self.limits)
        self._prev = (c.copy(), u_out.copy(), dt)
        return u_out[0] if squeeze else u_out
