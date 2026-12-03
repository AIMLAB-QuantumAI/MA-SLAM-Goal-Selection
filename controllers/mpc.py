"""Linear MPC on the twist dynamics (condensed QP, box constraints, FISTA solver).

Model: the nominal plant is diagonal, per axis ``j``: ``v+ = a_j v + b_j u`` with ``a_j = 1 - damping_j dt`` and
``b_j = gain_j dt`` (forward Euler, exactly what :class:`controllers.plant.PlanarBody` integrates) or, with
``discretization="zoh"``, the exact zero-order-hold values. Stacking the ``N`` predictions gives ``v = Phi u + psi v0``
and the cost

    J = 1/2 sum_k w_k (v_k - v_ref)^2  +  r/2 sum_i (u_i - u_ff)^2  +  s/2 sum_i (u_i - u_{i-1})^2

with ``w_k = q`` and ``w_N = terminal_weight * q``. ``u_ff = damping * v_ref / gain`` is the input that holds ``v_ref`` at
equilibrium: without it the effort term would bias the steady state (no integral action), with it a zero-offset
equilibrium is not penalised. ``u_{-1}`` is the control applied at the previous call (rate term). ``Phi`` is block
diagonal by axis, so the Hessian ``H = Phi^T W Phi + r I + s D^T D`` is built once per ``dt`` and cached; only the gradient
is rebuilt at every call.

Constraints
* Input: a box ``|ax|, |ay| <= a_max`` and ``|alpha| <= alpha_max`` on the decision variables. The box circumscribes the
  circular ``|(ax, ay)| <= a_max`` limit of :func:`controllers.plant.clip_control` (its corners are ``sqrt(2) a_max``
  long); the applied first input is passed through ``clip_control``, which rescales such a corner onto the circle
  (direction kept). The plan therefore may use a slightly larger diagonal acceleration than is finally applied.
* Predicted velocity: a box ``|v_x|, |v_y| <= v_max`` and ``|omega| <= w_max`` on every predicted step (again a box, so
  the diagonal reaches ``sqrt(2) v_max``; the plant's own ``clip_twist`` then bounds the norm). The reference is first
  passed through ``clip_twist`` (a target beyond the speed limit is not reachable as an equilibrium; its direction is
  kept), which also makes it lie inside the box. Because ``v`` is a linear
  function of ``u`` the bound is not a box on the decision variables, so it is enforced as an augmented-Lagrangian
  penalty: for the agents whose first solve exceeds a bound by more than ``vel_tol * bound`` (a relative tolerance) the
  violated rows are switched on, multipliers are updated and the QP is re-solved with a growing ``rho`` (at most
  ``max_outer`` extra solves) until the excess is below a tenth of that tolerance. The rounds are per agent: an agent
  leaves the loop as soon as its own excess is small enough, so its result never depends on the other agents of the
  batch (batch and independent runs agree to the solver tolerance). The guarantee is therefore
  ``|v_k| <= (1 + vel_tol) * bound`` for all predicted steps whenever the input limits allow it. The bound is soft: a start
  above the bound that the input limits cannot brake in time is not infeasible, it is reduced as fast as possible.
  ``last_info["vel_violation"]`` reports the largest remaining excess of the last call.

The QP is solved by :func:`controllers.qp_utils.solve_box_qp`, warm-started from the previous solution shifted by one
step (the last input repeated). ``warm_start="best"`` (default) additionally tries the unconstrained optimum
``-H^{-1} g`` clipped to the box (one cached inverse and one matrix product) and starts each agent from whichever of the
two has the lower cost: when no input limit is active the clipped point already is the solution and the solver stops at
iteration 0. Model mismatch and disturbances are not modelled (no integral action).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

from planners.types import RobotLimits

from .base import BaseController
from .plant import NOMINAL_PLANT, PlantParams, clip_twist
from .qp_utils import estimate_lipschitz, solve_box_qp


def _per_axis(value, name: str) -> np.ndarray:
    a = np.asarray(value, dtype=np.float64)
    if a.ndim == 0:
        return np.full(3, float(a))
    if a.shape != (3,):
        raise ValueError(f"{name} must be a scalar or have length 3; got shape {a.shape}")
    return a.copy()


_MODEL_CACHE = 16  # condensed models kept (least recently used out first): a jittered dt must not grow memory


def _check_dt(dt) -> float:
    dt = float(dt)
    if not (dt > 0.0 and np.isfinite(dt)):
        raise ValueError(f"dt must be positive and finite; got {dt}")
    return dt


@dataclass(frozen=True)
class _Condensed:
    """Condensed QP data for one ``dt`` (variable order: axis-major, ``index = axis * N + step``)."""

    Phi: np.ndarray    # [3N, 3N] block-diagonal prediction matrix, v = Phi u + psi * v0
    psi: np.ndarray    # [3N] free response of a unit initial velocity
    H0: np.ndarray     # [3N, 3N] Hessian without velocity penalty
    L0: float          # Lipschitz bound of H0
    Hinv: np.ndarray   # [3N, 3N] inverse of H0 (unconstrained optimum for the "best" warm start)
    c1: np.ndarray     # [3, N] gradient sensitivity to v0
    c2: np.ndarray     # [3, N] gradient sensitivity to v_ref


class MPCController(BaseController):
    """Receding-horizon controller; ``step`` returns the first input of the optimal plan.

    Parameters: ``horizon`` (``N``), ``q`` tracking, ``r`` effort about ``u_ff``, ``s`` control rate, ``terminal_weight``
    (multiplier of ``q`` on the last step); ``q``, ``r``, ``s`` are scalars or per-axis triples. ``discretization`` is
    ``"euler"`` (default) or ``"zoh"``. ``vel_penalty`` is the initial augmented-Lagrangian ``rho`` (multiplied by
    ``vel_growth`` each round), ``vel_tol`` the accepted relative velocity excess, ``max_outer`` the cap of
    penalty rounds. ``qp_tol`` / ``qp_max_iter`` control the FISTA solver (residual in acceleration units).
    ``warm_start`` is ``"best"`` (shift or clipped unconstrained optimum, default), ``"shift"`` (previous solution only)
    or ``"off"`` (every call starts from zero; used to measure the benefit).

    After a call: ``last_plan`` ``[B, N, 3]`` (planned inputs, before ``clip_control``), ``last_prediction`` ``[B, N, 3]``
    (predicted twists ``v_1..v_N``) and ``last_info`` (solver iterations, residual, ``vel_violation``, penalty rounds
    ``outer_rounds`` per agent and their maximum ``outer_iterations``, ...).

    An agent whose target or current twist is not finite gets a NaN control (and NaN plan) but keeps its warm start and
    remembered input, so it resumes normally when its input is finite again; the other agents are not affected. An empty
    batch ``(0, 3)`` returns ``(0, 3)``.
    """

    name = "mpc"

    def __init__(self, limits: Optional[RobotLimits] = None, plant: PlantParams = NOMINAL_PLANT, *, horizon: int = 10,
                 q=10.0, r=0.05, s=0.05, terminal_weight: float = 5.0, discretization: str = "euler",
                 vel_penalty: float = 100.0, vel_growth: float = 4.0, vel_tol: float = 1e-2, max_outer: int = 8,
                 qp_tol: float = 1e-5, qp_max_iter: int = 400, warm_start: str = "best", **params: object) -> None:
        super().__init__(limits=limits, plant=plant, **params)
        if int(horizon) < 1:
            raise ValueError(f"horizon must be >= 1; got {horizon}")
        if discretization not in ("euler", "zoh"):
            raise ValueError(f"discretization must be 'euler' or 'zoh'; got {discretization!r}")
        self.horizon = int(horizon)
        self.q = _per_axis(q, "q")
        self.r = _per_axis(r, "r")
        self.s = _per_axis(s, "s")
        if np.any(self.q < 0.0) or np.any(self.r < 0.0) or np.any(self.s < 0.0) or terminal_weight < 0.0:
            raise ValueError("weights must be >= 0")
        if np.any(self.r + self.s <= 0.0):
            raise ValueError("r + s must be > 0 (the Hessian must stay positive definite)")
        self.terminal_weight = float(terminal_weight)
        self.discretization = discretization
        if vel_penalty <= 0.0 or vel_tol <= 0.0 or vel_growth < 1.0:
            raise ValueError("vel_penalty and vel_tol must be > 0 and vel_growth >= 1")
        if warm_start not in ("best", "shift", "off"):
            raise ValueError(f"warm_start must be 'best', 'shift' or 'off'; got {warm_start!r}")
        self.vel_penalty = float(vel_penalty)
        self.vel_growth = float(vel_growth)
        self.vel_tol = float(vel_tol)
        self.max_outer = int(max_outer)
        self.qp_tol = float(qp_tol)
        self.qp_max_iter = int(qp_max_iter)
        self.warm_start = warm_start

        n = 3 * self.horizon
        u_bound = np.repeat([self.limits.a_max, self.limits.a_max, self.limits.alpha_max], self.horizon)
        v_bound = np.repeat([self.limits.v_max, self.limits.v_max, self.limits.w_max], self.horizon)
        self._ub = u_bound.astype(np.float64)
        self._vb = v_bound.astype(np.float64)
        self._gain = np.asarray(self.plant.gain, dtype=np.float64)
        self._damp = np.asarray(self.plant.damping, dtype=np.float64)
        if np.any(self._gain <= 0.0):
            raise ValueError("nominal plant gain must be > 0")
        self._models: dict[float, _Condensed] = {}
        self._n = n
        self._batch: Optional[int] = None
        self.last_plan = np.zeros((0, self.horizon, 3))
        self.last_prediction = np.zeros((0, self.horizon, 3))
        self.last_info: dict = {}
        self.reset()

    # -- state -----------------------------------------------------------------------------------------------------
    def reset(self, batch_size: Optional[int] = None) -> None:
        """Clear the warm start and the remembered input. ``None`` re-sizes lazily on the next call."""
        self._batch = None
        self._started = False
        if batch_size is not None:
            if int(batch_size) < 1:
                raise ValueError(f"batch_size must be >= 1; got {batch_size}")
            self._alloc(int(batch_size))

    def _alloc(self, n: int) -> None:
        self._batch = n
        self._started = False
        self._U = np.zeros((n, self._n))
        self._u_prev = np.zeros((n, 3))

    def _prepare(self, n: int) -> None:
        if self._batch is None:
            self._alloc(n)
        elif n != self._batch:
            raise ValueError(f"batch size changed from {self._batch} to {n}; call reset() first")

    # -- condensed model -------------------------------------------------------------------------------------------
    def _model(self, dt: float) -> _Condensed:
        m = self._models.pop(dt, None)
        if m is None:
            m = self._build(dt)
            while len(self._models) >= _MODEL_CACHE:
                del self._models[next(iter(self._models))]  # dicts keep insertion order: the oldest use goes first
        self._models[dt] = m  # (re)inserted last = most recently used
        return m

    def _build(self, dt: float) -> _Condensed:
        N, n = self.horizon, self._n
        if self.discretization == "euler":
            a = 1.0 - self._damp * dt
            b = self._gain * dt
        else:
            a = np.exp(-self._damp * dt)
            small = self._damp < 1e-9
            b = np.where(small, self._gain * dt, self._gain * (1.0 - a) / np.where(small, 1.0, self._damp))
        k = np.arange(N)
        lag = k[:, None] - k[None, :]
        low = lag >= 0
        diff = np.eye(N) - np.eye(N, k=-1)  # (D u)_i = u_i - u_{i-1}; u_{-1} enters the gradient
        Phi = np.zeros((n, n))
        psi = np.zeros(n)
        H0 = np.zeros((n, n))
        c1 = np.zeros((3, N))
        c2 = np.zeros((3, N))
        for j in range(3):
            sl = slice(j * N, (j + 1) * N)
            P = b[j] * np.where(low, a[j] ** np.where(low, lag, 0), 0.0)
            w = np.full(N, self.q[j])
            w[-1] *= self.terminal_weight
            p = a[j] ** (k + 1.0)
            Phi[sl, sl] = P
            psi[sl] = p
            H0[sl, sl] = P.T @ (w[:, None] * P) + self.r[j] * np.eye(N) + self.s[j] * diff.T @ diff
            c1[j] = P.T @ (w * p)
            c2[j] = P.T @ w
        return _Condensed(Phi=Phi, psi=psi, H0=H0, L0=float(estimate_lipschitz(H0)), Hinv=np.linalg.inv(H0), c1=c1, c2=c2)

    # -- control law -----------------------------------------------------------------------------------------------
    def step(self, target_twist, current_twist, dt: float) -> np.ndarray:
        dt = _check_dt(dt)
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        B, N = t.shape[0], self.horizon
        self._prepare(B)
        if B == 0:
            self.last_plan = np.zeros((0, N, 3))
            self.last_prediction = np.zeros((0, N, 3))
            self.last_info = {"iterations": 0, "iters": np.zeros(0, dtype=np.int64), "residual": np.zeros(0),
                              "converged": np.ones(0, dtype=bool), "outer_iterations": 0,
                              "outer_rounds": np.zeros(0, dtype=np.int64), "vel_violation": 0.0}
            return np.zeros((0, 3))
        # a non-finite input must not reach the solver or the stored state: solve a placeholder, report NaN, keep the state
        ok = np.isfinite(t).all(axis=1) & np.isfinite(c).all(axis=1)
        all_ok = bool(ok.all())
        if not all_ok:
            t, c = np.where(ok[:, None], t, 0.0), np.where(ok[:, None], c, 0.0)
        m = self._model(dt)
        t = clip_twist(t, self.limits)  # an unreachable reference is pulled onto the speed limit
        u_ff = self._damp * t / self._gain
        if not self._started:  # nothing applied yet: assume the input that holds the current speed
            self._u_prev = self._damp * c / self._gain

        g = c[:, :, None] * m.c1[None] - t[:, :, None] * m.c2[None] - (self.r * u_ff)[:, :, None]  # [B, 3, N]
        g[:, :, 0] -= self.s * self._u_prev  # rate term of the first input against the one applied last
        g = g.reshape(B, self._n)

        x0 = self._initial_guess(g, m)
        x, info = solve_box_qp(m.H0, g, -self._ub, self._ub, x0=x0, max_iter=self.qp_max_iter, tol=self.qp_tol,
                               lipschitz=m.L0)
        v0 = np.repeat(c, N, axis=1)  # [B, 3N]: v0 of the axis of every variable
        free = m.psi * v0
        x, outer = self._enforce_velocity(x, g, free, m)
        v_pred = x @ m.Phi.T + free
        excess = np.maximum(np.maximum(v_pred - self._vb, -v_pred - self._vb), 0.0)[ok]

        plan = x.reshape(B, 3, N)
        self.last_plan = plan.transpose(0, 2, 1).copy()
        self.last_prediction = v_pred.reshape(B, 3, N).transpose(0, 2, 1).copy()
        u = self._finish(plan[:, :, 0], False)
        if not all_ok:
            self.last_plan[~ok] = np.nan
            self.last_prediction[~ok] = np.nan
            u[~ok] = np.nan
        self.last_info = {"iterations": info["iterations"], "iters": info["iters"], "residual": info["residual"],
                          "converged": info["converged"], "outer_iterations": int(outer.max()), "outer_rounds": outer,
                          "vel_violation": float(excess.max()) if excess.size else 0.0}
        keep = ok[:, None]
        self._U = np.where(keep, x, self._U)
        self._u_prev = np.where(keep, u, self._u_prev)
        self._started = True
        return u[0] if squeeze else u

    def _initial_guess(self, g: np.ndarray, m: _Condensed) -> Optional[np.ndarray]:
        if self.warm_start == "off":
            return None
        B, N = g.shape[0], self.horizon
        shifted = None
        if self._started:
            U = self._U.reshape(B, 3, N)
            shifted = np.concatenate([U[:, :, 1:], U[:, :, -1:]], axis=2).reshape(B, self._n)
            if self.warm_start == "shift":
                return shifted
        elif self.warm_start == "shift":
            return None
        unc = np.clip(-(g @ m.Hinv), -self._ub, self._ub)  # H0 is symmetric
        if shifted is None:
            return unc
        cost = lambda z: 0.5 * np.einsum("bi,bi->b", z, z @ m.H0) + np.einsum("bi,bi->b", g, z)
        return np.where((cost(shifted) <= cost(unc))[:, None], shifted, unc)

    def _enforce_velocity(self, x: np.ndarray, g: np.ndarray, free: np.ndarray,
                          m: _Condensed) -> tuple[np.ndarray, np.ndarray]:
        """Augmented-Lagrangian rounds for the agents whose predicted velocity leaves the box.

        Returns the corrected plans and the number of rounds every agent used. Each agent follows its own sequence of
        rounds and leaves as soon as its own excess is small, so the result does not depend on the rest of the batch."""
        vb = self._vb
        tol = self.vel_tol * vb  # per-row absolute tolerance
        rounds_used = np.zeros(x.shape[0], dtype=np.int64)
        v = x @ m.Phi.T + free
        work = np.flatnonzero((np.maximum(v - vb, -v - vb) > tol).any(axis=1))  # agents still iterating
        if work.size == 0:
            return x, rounds_used
        x = x.copy()
        xs = x[work]
        lam_up = np.zeros_like(xs)
        lam_lo = np.zeros_like(xs)
        for rounds in range(1, self.max_outer + 1):
            rho = self.vel_penalty * self.vel_growth ** (rounds - 1)
            gs, fs = g[work], free[work]
            vs = xs @ m.Phi.T + fs
            on_up = lam_up + rho * (vs - vb) > 0.0
            on_lo = lam_lo + rho * (-vs - vb) > 0.0
            e = np.where(on_up, fs - vb + lam_up / rho, 0.0) + np.where(on_lo, fs + vb - lam_lo / rho, 0.0)
            act = (on_up | on_lo).astype(np.float64)
            Hs = m.H0[None] + rho * np.matmul(m.Phi.T[None] * act[:, None, :], m.Phi[None])
            gp = gs + rho * (e @ m.Phi)
            xs, _ = solve_box_qp(Hs, gp, -self._ub, self._ub, x0=xs, max_iter=self.qp_max_iter, tol=self.qp_tol)
            vs = xs @ m.Phi.T + fs
            lam_up = np.maximum(0.0, lam_up + rho * (vs - vb))
            lam_lo = np.maximum(0.0, lam_lo + rho * (-vs - vb))
            rounds_used[work] = rounds
            done = (np.maximum(vs - vb, -vs - vb) <= 0.1 * tol).all(axis=1)
            x[work[done]] = xs[done]
            work, xs, lam_up, lam_lo = work[~done], xs[~done], lam_up[~done], lam_lo[~done]
            if work.size == 0:
                break
        x[work] = xs  # agents that used up max_outer rounds keep their last iterate
        return x, rounds_used
