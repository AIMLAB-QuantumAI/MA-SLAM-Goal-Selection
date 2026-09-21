"""MPC, WBC and DOB controllers plus the box-QP solver they share (controllers/qp_utils.py).

The QP solver is checked against an exact active-set enumeration written here; the controllers are checked against
references built in this file from their documented cost / allocation model (not from their internals) and against the
common acceptance criteria of docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 5.
"""
from __future__ import annotations

import itertools
import warnings

import numpy as np
import pytest

import controllers
from controllers import get_controller
from controllers.base import BaseController
from controllers.dob import DOBController
from controllers.mpc import MPCController
from controllers import mpc as mpc_module
from controllers.plant import NOMINAL_PLANT, PlanarBody, PlantParams, clip_control, clip_twist
from controllers.qp_utils import estimate_lipschitz, solve_box_qp
from controllers.wbc import WBCController, mecanum_allocation
from planners.types import RobotLimits

NAMES = ["mpc", "wbc", "dob"]
TARGETS = [(1.0, 0.0, 0.0), (0.0, -1.0, 0.5)]
DISTURBANCE = PlantParams(disturbance=(0.5, -0.3, 0.0))


# ------------------------------------------------------------------------------------------------ helpers
def rollout(ctrl, target, *, dt=0.25, steps=12, plant=NOMINAL_PLANT, limits=None, twist0=None, batch=None):
    """Closed loop on PlanarBody; returns (error norms [steps, ...], controls [steps, ...], final twist)."""
    body = PlanarBody(batch=batch, params=plant, limits=limits, twist0=twist0)
    ctrl.reset(batch)
    target = np.broadcast_to(np.asarray(target, dtype=np.float64), body.twist.shape)
    errs, us = [], []
    for _ in range(steps):
        u = ctrl.step(target, body.twist, dt)
        body.step(u, dt)
        us.append(u)
        errs.append(np.linalg.norm(body.twist - target, axis=-1))
    return np.array(errs), np.array(us), body.twist


def box_qp_reference(H, g, lb, ub):
    """Exact solution of min 0.5 x'Hx + g'x on a box by enumerating which variables sit at lb / ub / are free.

    Every optimum is a stationary point of the problem restricted to its free variables, so the best feasible
    candidate over all 3^n patterns is the global minimum (convex problem). Returns (objective, x)."""
    n = len(g)
    best = None
    for pat in itertools.product((0, 1, 2), repeat=n):
        pat = np.array(pat)
        free = np.flatnonzero(pat == 0)
        fixed = np.flatnonzero(pat != 0)
        x = np.where(pat == 1, lb, ub).astype(np.float64)
        if free.size:
            rhs = -g[free] - H[np.ix_(free, fixed)] @ x[fixed]
            x[free] = np.linalg.lstsq(H[np.ix_(free, free)], rhs, rcond=None)[0]
        if np.all(x >= lb - 1e-9) and np.all(x <= ub + 1e-9):
            f = 0.5 * x @ H @ x + g @ x
            if best is None or f < best[0]:
                best = (f, x)
    return best


def random_psd(rng, n, rank=None, ridge=0.0):
    M = rng.normal(size=(n, rank or n))
    return M @ M.T + ridge * np.eye(n)


class _PLaw(BaseController):
    """P law with nominal damping compensation (the internal law of DOB, written out here as an external inner)."""

    name = "p_inner"

    def __init__(self, kp=3.0, **kw):
        super().__init__(**kw)
        self.kp = kp
        self.calls = 0
        self.resets = []

    def step(self, target_twist, current_twist, dt):
        t, c, squeeze = self._as_batch(target_twist, current_twist)
        self.calls += 1
        return self._finish(self.kp * (t - c) + np.asarray(self.plant.damping) * c, squeeze)

    def reset(self, batch_size=None):
        self.resets.append(batch_size)


# ------------------------------------------------------------------------------------------------ qp_utils
def test_qp_matches_exact_active_set_reference():
    rng = np.random.default_rng(0)
    for n in (1, 2, 3, 4):
        for kind in ("pd", "singular"):
            B = 40
            Hs, gs, los, his = [], [], [], []
            for _ in range(B):
                rank = None if kind == "pd" else max(1, n - 1)
                Hs.append(random_psd(rng, n, rank, ridge=0.05 if kind == "pd" else 0.0))
                gs.append(rng.normal(size=n) * 3.0)
                los.append(-rng.uniform(0.2, 2.0, n))
                his.append(rng.uniform(0.2, 2.0, n))
            H, g, lo, hi = map(np.array, (Hs, gs, los, his))
            x, info = solve_box_qp(H, g, lo, hi, tol=1e-9, max_iter=20000)
            assert info["converged"].all(), (n, kind, info["iters"].max())
            assert np.all(x >= lo - 1e-12) and np.all(x <= hi + 1e-12)
            for b in range(B):
                f_ref, x_ref = box_qp_reference(H[b], g[b], lo[b], hi[b])
                f = 0.5 * x[b] @ H[b] @ x[b] + g[b] @ x[b]
                assert f == pytest.approx(f_ref, abs=1e-8 * (1 + abs(f_ref))), (n, kind, b)
                if kind == "pd":  # strictly convex: the minimiser is unique
                    np.testing.assert_allclose(x[b], x_ref, atol=1e-5)


def test_qp_info_and_shapes():
    rng = np.random.default_rng(1)
    H = random_psd(rng, 5, ridge=0.1)
    g = rng.normal(size=5)
    x, info = solve_box_qp(H, g, -np.ones(5), np.ones(5), tol=1e-9)
    assert x.shape == (5,) and isinstance(info["iterations"], int) and isinstance(info["converged"], bool)
    assert info["converged"] and info["residual"] <= 1e-9 and info["iters"] == info["iterations"]
    assert info["kkt"] <= 1e-6  # projected-gradient residual (unscaled) at the solution
    xb, ib = solve_box_qp(H, np.stack([g, -g, 2 * g]), -np.ones(5), np.ones(5), tol=1e-9)
    assert xb.shape == (3, 5) and ib["iters"].shape == (3,) and ib["residual"].shape == (3,)
    np.testing.assert_allclose(xb[0], x, atol=1e-8)
    assert ib["iterations"] == ib["iters"].max()
    assert np.all(ib["iters"] <= ib["iterations"])


def test_qp_batch_is_independent_of_batch_composition():
    rng = np.random.default_rng(2)
    n, B = 12, 24
    H = random_psd(rng, n, ridge=0.02)
    g = rng.normal(size=(B, n)) * rng.uniform(0.1, 5.0, size=(B, 1))
    lo, hi = -rng.uniform(0.3, 1.5, (B, n)), rng.uniform(0.3, 1.5, (B, n))
    xb, ib = solve_box_qp(H, g, lo, hi, tol=1e-10)
    for b in range(B):
        xs, is_ = solve_box_qp(H, g[b], lo[b], hi[b], tol=1e-10)
        np.testing.assert_allclose(xb[b], xs, atol=1e-10)
        assert is_["iters"] == ib["iters"][b]
    # shared H equals the same H given per agent
    xh, _ = solve_box_qp(np.broadcast_to(H, (B, n, n)), g, lo, hi, tol=1e-10)
    np.testing.assert_allclose(xh, xb, atol=1e-10)


def test_qp_warm_start_reduces_iterations():
    rng = np.random.default_rng(3)
    n, B = 20, 16
    H = random_psd(rng, n, ridge=0.01)
    g = rng.normal(size=(B, n)) * 4.0
    lo, hi = -np.ones(n), np.ones(n)
    x1, i1 = solve_box_qp(H, g, lo, hi, tol=1e-9)
    assert i1["converged"].all()
    x_same, i_same = solve_box_qp(H, g, lo, hi, x0=x1, tol=1e-9)
    assert i_same["iterations"] == 0  # already optimal
    g2 = g + 1e-5 * rng.normal(size=g.shape)
    cold, ic = solve_box_qp(H, g2, lo, hi, tol=1e-9)
    warm, iw = solve_box_qp(H, g2, lo, hi, x0=x1, tol=1e-9)
    assert iw["iters"].sum() < 0.5 * ic["iters"].sum(), (iw["iters"].sum(), ic["iters"].sum())
    np.testing.assert_allclose(warm, cold, atol=1e-6)


def test_qp_bounds_edge_cases():
    rng = np.random.default_rng(4)
    H = random_psd(rng, 6, ridge=0.5)
    g = rng.normal(size=6)
    x, info = solve_box_qp(H, g, -np.inf, np.inf, tol=1e-11, max_iter=5000)
    np.testing.assert_allclose(x, np.linalg.solve(H, -g), atol=1e-7)
    lb = np.array([-1, -1, 0.5, -1, -1, -1.0])
    ub = np.array([1, 1, 0.5, 1, 1, 1.0])  # variable 2 is pinned
    x, _ = solve_box_qp(H, g, lb, ub, x0=np.full(6, 9.0), tol=1e-10)
    assert x[2] == pytest.approx(0.5)
    x, _ = solve_box_qp(H, g, lb, ub, x0=np.full(6, 9.0), max_iter=0)  # nothing iterated: the start is still projected
    np.testing.assert_array_equal(x, ub)
    with pytest.raises(ValueError):
        solve_box_qp(H, g, np.ones(6), np.zeros(6))
    with pytest.raises(ValueError):
        solve_box_qp(H, g[:5], -np.ones(6), np.ones(6))
    with pytest.raises(ValueError):
        solve_box_qp(np.zeros((3, 4)), np.zeros(3), -1.0, 1.0)


def test_lipschitz_estimate_is_a_valid_upper_bound():
    rng = np.random.default_rng(5)
    for n in (2, 5, 12, 30, 45):
        for _ in range(10):
            H = random_psd(rng, n, rank=int(rng.integers(1, n + 1)))
            lam = np.linalg.eigvalsh(H)[-1]
            lp, lg = float(estimate_lipschitz(H)), float(estimate_lipschitz(H, "gershgorin"))
            assert lam <= lp <= lg and lam <= lg
            assert lp <= 1.25 * lam  # the power estimate is tight (the Gershgorin bound is not)
    Hb = np.stack([random_psd(rng, 8) for _ in range(6)])
    L = estimate_lipschitz(Hb)
    assert L.shape == (6,) and np.all(L >= np.linalg.eigvalsh(Hb)[:, -1])
    m = MPCController()._model(0.25)  # the sign-patterned condensed MPC Hessian
    assert m.L0 >= np.linalg.eigvalsh(m.H0)[-1]
    with pytest.raises(ValueError):
        estimate_lipschitz(Hb, "nope")
    assert float(estimate_lipschitz(np.zeros((4, 4)))) == 0.0  # the zero matrix must not turn into NaN


def _fixed_start_power_bound(H, start):
    """A power-iteration estimate (30 iterations from a fixed start, Rayleigh quotient times 1.1): what a plain
    implementation would return. Used to show that the matrices below defeat it."""
    v = start / np.linalg.norm(start)
    for _ in range(30):
        w = H @ v
        v = w / np.linalg.norm(w)
    return 1.1 * (v @ H @ v)


def test_lipschitz_bound_holds_for_clustered_spectra_and_adversarial_eigenvectors():
    """The step 1/L is only safe if L never falls below lambda_max. Spectra with a dominant eigenvalue and a cluster just
    below it, with the dominant eigenvector orthogonal to the usual power-iteration start vectors, are the worst case."""
    rng = np.random.default_rng(6)
    defeated = total = 0
    for n in (4, 10, 30):
        ones = np.ones(n)
        ripple = 1.0 + 0.5 * np.sin(2.3 * np.arange(n) + 0.7)
        for start in (ones, ripple):
            for cluster in (0.3, 0.6, 0.8, 0.95, 1.0):
                for _ in range(8):
                    e1 = rng.normal(size=n)
                    e1 -= (e1 @ start) / (start @ start) * start  # exactly orthogonal to the start vector
                    e1 /= np.linalg.norm(e1)
                    Q, _ = np.linalg.qr(np.column_stack([e1, rng.normal(size=(n, n - 1))]))
                    Q[:, 0] *= np.sign(Q[:, 0] @ e1)
                    lam = np.full(n, cluster)
                    lam[0] = 1.0
                    H = Q @ np.diag(lam) @ Q.T
                    H = 0.5 * (H + H.T)
                    lam_max = np.linalg.eigvalsh(H)[-1]
                    bound = float(estimate_lipschitz(H))
                    # (1e-12: eigvalsh itself is only exact to rounding, e.g. for H = identity)
                    assert lam_max * (1.0 - 1e-12) <= bound <= 1.06 * lam_max, (n, cluster, bound / lam_max)
                    total += 1
                    defeated += _fixed_start_power_bound(H, start) < lam_max * (1.0 - 1e-9)
    assert defeated >= 0.4 * total, (defeated, total)  # the fixture really is adversarial for a power iteration
    # and the solver converges on the worst of them (a too small L makes FISTA overshoot and stall)
    n = 4
    e1 = np.array([1.0, -1.0, 1.0, -1.0]) / 2.0  # orthogonal to ones
    Q, _ = np.linalg.qr(np.column_stack([e1, rng.normal(size=(n, n - 1))]))
    Q[:, 0] *= np.sign(Q[:, 0] @ e1)
    H = Q @ np.diag([1.0, 0.3, 0.3, 0.3]) @ Q.T
    g = rng.normal(size=(20, n)) * 3.0
    _, info = solve_box_qp(H, g, -np.ones(n), np.ones(n), tol=1e-9, max_iter=5000)
    assert info["converged"].all() and info["lipschitz"] >= np.linalg.eigvalsh(H)[-1] * (1.0 - 1e-12)


def test_qp_reports_non_convergence_and_the_residual_is_the_true_gradient_mapping():
    rng = np.random.default_rng(7)
    n = 10
    H = random_psd(rng, n, ridge=0.01)
    g = rng.normal(size=(6, n)) * 5.0
    lo, hi = -np.ones(n), np.ones(n)
    x, info = solve_box_qp(H, g, lo, hi, max_iter=2, tol=1e-12)
    assert not info["converged"].any() and np.all(info["iters"] == 2) and info["iterations"] == 2
    L = info["lipschitz"]
    res = np.abs(x - np.clip(x - (x @ H + g) / L, lo, hi)).max(axis=1)  # recomputed here, independent of the solver
    np.testing.assert_allclose(info["residual"], res, rtol=1e-10)
    assert np.all(info["residual"] > 1e-12)
    _, one = solve_box_qp(H, g[0], lo, hi, max_iter=2, tol=1e-12)
    assert one["converged"] is False and one["iterations"] == 2 and one["residual"] > 1e-12
    # a mixed batch: the agent that starts at its optimum is converged at iteration 0, the other is not
    solved, _ = solve_box_qp(H, g[0], lo, hi, tol=1e-12, max_iter=5000)
    _, mixed = solve_box_qp(H, g[:2], lo, hi, x0=np.stack([solved, np.zeros(n)]), max_iter=2, tol=1e-10)
    assert list(mixed["converged"]) == [True, False] and list(mixed["iters"]) == [0, 2]


# ------------------------------------------------------------------------------------------------ common contract
@pytest.mark.parametrize("name", NAMES)
def test_registry_names_and_types(name):
    ctrl = get_controller(name)
    assert isinstance(ctrl, BaseController) and ctrl.name == name
    assert type(ctrl).name == name
    assert type(ctrl).__name__ == {"mpc": "MPCController", "wbc": "WBCController", "dob": "DOBController"}[name]
    lim = RobotLimits(a_max=2.0, alpha_max=3.0)
    ctrl = get_controller(name, limits=lim, plant=NOMINAL_PLANT)
    assert ctrl.limits is lim and ctrl.plant is NOMINAL_PLANT


@pytest.mark.parametrize("dt", [0.25, 0.1])
@pytest.mark.parametrize("target", TARGETS)
@pytest.mark.parametrize("name", NAMES)
def test_converges_within_3s_on_nominal_plant(name, target, dt):
    n3 = int(round(3.0 / dt))
    err, _, _ = rollout(get_controller(name), target, dt=dt, steps=int(round(5.0 / dt)))
    assert err[n3 - 1] < 0.05, f"error {err[n3 - 1]:.4f} at 3 s"
    assert err[n3 - 1:].max() < 0.05  # and it stays there
    assert err[-1] < 1e-3


@pytest.mark.parametrize("name", NAMES)
def test_batch_equals_independent_runs(name):
    rng = np.random.default_rng(10)
    B, steps = 6, 10
    targets = rng.uniform(-3, 3, size=(B, 3))
    twist0 = rng.uniform(-3, 3, size=(B, 3))
    plant = PlantParams(disturbance=(0.2, -0.1, 0.05))  # the true plant differs from the nominal one
    batch_ctrl = get_controller(name)
    err_b, u_b, tw_b = rollout(batch_ctrl, targets, steps=steps, twist0=twist0, batch=B, plant=plant)
    for b in range(B):
        err_i, u_i, tw_i = rollout(get_controller(name), targets[b], steps=steps, twist0=twist0[b], plant=plant)
        np.testing.assert_allclose(u_b[:, b], u_i, atol=1e-6, err_msg=f"agent {b}")  # 1e-6: QP tolerance of MPC
        np.testing.assert_allclose(tw_b[b], tw_i, atol=1e-6)


@pytest.mark.parametrize("limits", [None, RobotLimits(a_max=2.0, alpha_max=3.0, v_max=1.0, w_max=0.5)])
@pytest.mark.parametrize("name", NAMES)
def test_control_limits_respected(name, limits):
    rng = np.random.default_rng(11)
    ctrl = get_controller(name, limits=limits)
    lim = limits or RobotLimits()
    target = rng.uniform(-100, 100, size=(16, 3))
    current = rng.uniform(-50, 50, size=(16, 3))
    for _ in range(3):
        u = ctrl.step(target, current, 0.25)
        assert np.all(np.isfinite(u))
        assert np.all(np.linalg.norm(u[:, :2], axis=1) <= lim.a_max + 1e-9)
        assert np.all(np.abs(u[:, 2]) <= lim.alpha_max + 1e-9)
        current = current + 0.25 * u
    # the limits must actually bind for such demands
    assert np.linalg.norm(u[:, :2], axis=1).max() > 0.5 * lim.a_max


@pytest.mark.parametrize("name", NAMES)
def test_reset_clears_state(name):
    fresh = rollout(get_controller(name), (1.0, -0.5, 0.3), plant=DISTURBANCE, steps=8)[1]
    ctrl = get_controller(name)
    first = rollout(ctrl, (1.0, -0.5, 0.3), plant=DISTURBANCE, steps=8)[1]
    ctrl.step(np.array([2.0, 2.0, 2.0]), np.array([-1.0, 1.0, 0.0]), 0.25)  # leave the state dirty
    ctrl.reset()
    again = rollout(ctrl, (1.0, -0.5, 0.3), plant=DISTURBANCE, steps=8)[1]
    np.testing.assert_array_equal(first, fresh)
    np.testing.assert_array_equal(again, fresh)


@pytest.mark.parametrize("name", NAMES)
def test_shape_dtype_and_batch_contract(name):
    ctrl = get_controller(name)
    t, c = np.array([1.0, -2.0, 0.5]), np.array([0.1, 0.2, 0.3])
    t0, c0 = t.copy(), c.copy()
    u = ctrl.step(t, c, 0.25)
    assert u.shape == (3,) and u.dtype == np.float64
    np.testing.assert_array_equal(t, t0)
    np.testing.assert_array_equal(c, c0)
    ctrl.reset()
    for tt, cc in [(t.astype(np.float32), c.astype(np.float32)), (np.array([1, -2, 0]), np.array([0, 0, 1])),
                   ([1.0, 0.0, 0.0], [0.0, 0.0, 0.0])]:
        ctrl.reset()
        out = ctrl.step(tt, cc, 0.25)
        assert out.shape == (3,) and out.dtype == np.float64
    ctrl.reset()
    T, C = np.tile(t, (4, 1)), np.tile(c, (4, 1))
    T0 = T.copy()
    ub = ctrl.step(T, C, 0.25)
    assert ub.shape == (4, 3) and ub.dtype == np.float64
    np.testing.assert_array_equal(T, T0)
    np.testing.assert_allclose(ub, np.tile(u, (4, 1)), atol=1e-6)  # identical agents -> identical outputs
    with pytest.raises(ValueError):
        ctrl.step(np.zeros((5, 3)), np.zeros((5, 3)), 0.25)  # batch size change without reset
    ctrl.reset()
    assert ctrl.step(np.zeros((5, 3)), np.zeros((5, 3)), 0.25).shape == (5, 3)
    ctrl.reset(batch_size=2)
    with pytest.raises(ValueError):
        ctrl.step(np.zeros((3, 3)), np.zeros((3, 3)), 0.25)
    for bad in [(np.zeros(3), np.zeros((2, 3))), (np.zeros(4), np.zeros(4)), (np.zeros((2, 2, 3)), np.zeros((2, 2, 3)))]:
        with pytest.raises(ValueError):
            get_controller(name).step(bad[0], bad[1], 0.25)
    for dt in (0.0, -0.1, float("nan")):
        with pytest.raises(ValueError):
            get_controller(name).step(t, c, dt)


@pytest.mark.parametrize("name", NAMES)
def test_empty_batch_returns_an_empty_result(name):
    ctrl = get_controller(name)
    u = ctrl.step(np.zeros((0, 3)), np.zeros((0, 3)), 0.25)
    assert u.shape == (0, 3) and u.dtype == np.float64
    with pytest.raises(ValueError):
        ctrl.step(np.zeros((0, 3)), np.zeros((0, 3)), 0.0)  # the dt check still applies
    if name == "mpc":
        assert ctrl.last_plan.shape == (0, 10, 3) and ctrl.last_prediction.shape == (0, 10, 3)
    ctrl.reset()
    assert ctrl.step(np.ones((2, 3)), np.zeros((2, 3)), 0.25).shape == (2, 3)  # usable afterwards


@pytest.mark.parametrize("kind", ["current", "target"])
@pytest.mark.parametrize("name", NAMES)
def test_a_non_finite_input_of_one_agent_neither_poisons_it_nor_the_others(name, kind):
    """A sensor dropout (NaN / inf) of one agent gives that agent a NaN control for that call only: its stored state
    (warm start, remembered input, disturbance estimate) is not corrupted and the other agents are unaffected."""
    B, dt, bad_agent, bad_step, steps = 4, 0.25, 2, 5, 40
    target = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.5], [0.5, 0.5, -0.3], [-1.0, 0.2, 0.1]])

    kept = {}

    def run(poison):
        ctrl = get_controller(name)
        body = PlanarBody(batch=B)
        ctrl.reset(B)
        outs = []
        for k in range(steps):
            t, c = target.copy(), body.twist.copy()
            hit = poison and k == bad_step
            if hit:
                (c if kind == "current" else t)[bad_agent, 1] = np.nan if kind == "current" else np.inf
                if name == "mpc":
                    kept["before"] = (ctrl._U[bad_agent].copy(), ctrl._u_prev[bad_agent].copy())
            u = ctrl.step(t, c, dt)
            if hit and name == "mpc":
                kept["after"] = (ctrl._U[bad_agent].copy(), ctrl._u_prev[bad_agent].copy())
                kept["iters"] = ctrl.last_info["iters"][bad_agent]
            outs.append(u)
            body.step(np.nan_to_num(u), dt)  # the failed agent simply coasts for that step
        return np.array(outs), body.twist, ctrl

    clean, _, _ = run(False)
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # NaN must not reach the arithmetic (no invalid-value warnings)
        dirty, twist, ctrl = run(True)
    assert np.isnan(dirty[bad_step, bad_agent]).all()
    assert np.isfinite(dirty[bad_step, [0, 1, 3]]).all()
    assert np.isfinite(np.delete(dirty, bad_step, axis=0)).all()  # it answers again at the next call
    others = [0, 1, 3]
    np.testing.assert_allclose(dirty[:, others], clean[:, others], atol=1e-9)
    assert np.linalg.norm(twist - target, axis=1).max() < 1e-3  # everybody, the failed agent included, converges
    if name == "mpc":
        assert np.isfinite(ctrl.last_info["vel_violation"])
        np.testing.assert_array_equal(kept["after"][0], kept["before"][0])  # warm start untouched by the bad sample
        np.testing.assert_array_equal(kept["after"][1], kept["before"][1])  # and so is the remembered input
        assert kept["iters"] < 50  # the solver did not spin on the failed agent
    if name == "dob":
        assert np.isfinite(ctrl.disturbance_estimate).all()


@pytest.mark.parametrize("name", NAMES)
def test_deterministic_and_finite_for_a_large_fleet(name):
    rng = np.random.default_rng(12)
    t, c = rng.uniform(-3, 3, (128, 3)), rng.uniform(-3, 3, (128, 3))
    outs = []
    for _ in range(2):
        ctrl = get_controller(name)
        outs.append([ctrl.step(t, c, 0.25) for _ in range(3)])
    for a, b in zip(*outs):
        np.testing.assert_array_equal(a, b)
        assert a.shape == (128, 3) and np.all(np.isfinite(a))


# ------------------------------------------------------------------------------------------------ MPC
def mpc_residual_model(v0, vref, u_prev, dt, N, q, r, s, terminal, gain, damp, u_ff):
    """Stacked residuals R(u) = M u + m0 of the documented MPC cost for ONE axis (forward-Euler model)."""
    def resid(u):
        v, out = v0, []
        for k in range(N):
            v = v + dt * (gain * u[k] - damp * v)
            out.append(np.sqrt(q * (terminal if k == N - 1 else 1.0)) * (v - vref))
        out += [np.sqrt(r) * (u[k] - u_ff) for k in range(N)]
        out += [np.sqrt(s) * (u[k] - (u_prev if k == 0 else u[k - 1])) for k in range(N)]
        return np.array(out)

    m0 = resid(np.zeros(N))
    M = np.stack([resid(np.eye(N)[i]) - m0 for i in range(N)], axis=1)
    return M, m0


def mpc_reference_plan(v0, vref, u_prev, dt, N, lb=None, ub=None, q=10.0, r=0.05, s=0.05, terminal=5.0):
    """Optimal plan [N, 3] of the documented cost, unconstrained or with the input box (exact enumeration)."""
    plan = np.zeros((N, 3))
    for j in range(3):
        u_ff = NOMINAL_PLANT.damping[j] * vref[j] / NOMINAL_PLANT.gain[j]
        M, m0 = mpc_residual_model(v0[j], vref[j], u_prev[j], dt, N, q, r, s, terminal, NOMINAL_PLANT.gain[j],
                                   NOMINAL_PLANT.damping[j], u_ff)
        if lb is None:
            plan[:, j] = np.linalg.lstsq(M, -m0, rcond=None)[0]
        else:
            plan[:, j] = box_qp_reference(M.T @ M, M.T @ m0, np.full(N, -ub[j]), np.full(N, ub[j]))[1]
    return plan


def _loose(**kw):
    return RobotLimits(**{"a_max": 1e3, "alpha_max": 1e3, "v_max": 1e3, "w_max": 1e3, **kw})


def test_mpc_matches_unconstrained_reference_over_a_closed_loop():
    N, dt = 4, 0.25
    ctrl = MPCController(limits=_loose(), horizon=N, qp_tol=1e-10, qp_max_iter=3000)
    body = PlanarBody(limits=_loose(), twist0=(0.4, -0.7, 0.2))
    target = np.array([1.0, 0.5, -0.3])
    u_prev = NOMINAL_PLANT.damping[0] * body.twist / NOMINAL_PLANT.gain[0]  # the documented first-call guess
    for _ in range(4):
        v0 = body.twist.copy()
        u = ctrl.step(target, v0, dt)
        ref = mpc_reference_plan(v0, target, u_prev, dt, N)
        np.testing.assert_allclose(ctrl.last_plan[0], ref, atol=1e-6)
        np.testing.assert_allclose(u, ref[0], atol=1e-6)
        body.step(u, dt)
        u_prev = u


def test_mpc_matches_exact_input_box_solution():
    """Active input limits: compare with exact enumeration of the box QP built from the documented cost."""
    N, dt = 3, 0.25
    lim = _loose(a_max=1.2, alpha_max=0.9)
    ub = np.array([1.2, 1.2, 0.9])
    rng = np.random.default_rng(20)
    v0 = rng.uniform(-2, 2, size=(8, 3))
    tgt = rng.uniform(-3, 3, size=(8, 3))
    ctrl = MPCController(limits=lim, horizon=N, qp_tol=1e-10, qp_max_iter=5000)
    ctrl.step(tgt, v0, dt)
    n_active = 0
    for b in range(8):
        u_prev = NOMINAL_PLANT.damping[0] * v0[b] / NOMINAL_PLANT.gain[0]
        ref = mpc_reference_plan(v0[b], tgt[b], u_prev, dt, N, lb=-ub, ub=ub)
        np.testing.assert_allclose(ctrl.last_plan[b], ref, atol=1e-5, err_msg=f"agent {b}")
        n_active += int(np.any(np.abs(ref) > ub - 1e-9))
    assert n_active >= 4  # the limits are active in most cases, otherwise this test would be vacuous


def test_mpc_plan_is_a_local_and_therefore_global_optimum_of_its_cost():
    """Random feasible perturbations of the returned plan never lower the documented cost."""
    N, dt = 5, 0.25
    lim = _loose(a_max=3.0, alpha_max=3.0)
    ub = np.array([3.0, 3.0, 3.0])
    rng = np.random.default_rng(21)
    ctrl = MPCController(limits=lim, horizon=N, qp_tol=1e-9, qp_max_iter=5000)
    v0, tgt = rng.uniform(-2, 2, (10, 3)), rng.uniform(-3, 3, (10, 3))
    ctrl.step(tgt, v0, dt)
    for b in range(10):
        for j in range(3):
            u_ff = NOMINAL_PLANT.damping[j] * tgt[b, j] / NOMINAL_PLANT.gain[j]
            u_prev = NOMINAL_PLANT.damping[j] * v0[b, j] / NOMINAL_PLANT.gain[j]
            M, m0 = mpc_residual_model(v0[b, j], tgt[b, j], u_prev, dt, N, 10.0, 0.05, 0.05, 5.0, 1.0, 0.3, u_ff)
            cost = lambda u: 0.5 * np.sum((M @ u + m0) ** 2)
            u_star = ctrl.last_plan[b, :, j]
            assert np.all(np.abs(u_star) <= ub[j] + 1e-9)
            c_star = cost(u_star)
            for _ in range(60):
                trial = np.clip(u_star + rng.normal(size=N) * rng.choice([1e-3, 1e-1, 1.0]), -ub[j], ub[j])
                assert cost(trial) >= c_star - 1e-7 * (1 + c_star)


def test_mpc_input_box_and_clip_are_respected():
    lim = RobotLimits(a_max=2.0, alpha_max=3.0, v_max=50.0, w_max=50.0)
    ctrl = MPCController(limits=lim)
    rng = np.random.default_rng(22)
    t, c = rng.uniform(-10, 10, (32, 3)), rng.uniform(-10, 10, (32, 3))
    u = ctrl.step(t, c, 0.25)
    plan = ctrl.last_plan  # planned inputs, [B, N, 3]: the box a_max on ax, ay and alpha_max on alpha
    assert plan.shape == (32, 10, 3)
    assert np.all(np.abs(plan[..., :2]) <= 2.0 + 1e-9) and np.all(np.abs(plan[..., 2]) <= 3.0 + 1e-9)
    assert np.any(np.abs(plan[..., :2]) >= 2.0 - 1e-9)  # and it does saturate
    np.testing.assert_allclose(u, clip_control(plan[:, 0], lim), atol=1e-12)
    # the box circumscribes the circle: a corner (a_max, a_max) is rescaled onto the circle by clip_control
    corner = np.linalg.norm(plan[..., :2], axis=-1)
    assert corner.max() > 2.0 + 1e-6 and np.all(np.linalg.norm(u[:, :2], axis=1) <= 2.0 + 1e-9)


def test_mpc_predicted_velocity_stays_in_the_box_up_to_the_tolerance():
    lim = RobotLimits(v_max=1.0, w_max=0.5)
    bound = np.array([1.0, 1.0, 0.5])
    target = np.array([1.0, -1.0, 0.5])  # reference exactly at the bound: the free plan overshoots it
    tol = 1e-3
    enforced = MPCController(limits=lim, vel_tol=tol)
    free = MPCController(limits=lim, vel_tol=1e9)  # penalty never engaged
    worst_enf = worst_free = 0.0
    engaged = 0
    for ctrl in (enforced, free):
        body = PlanarBody(limits=lim)
        for _ in range(10):
            u = ctrl.step(target, body.twist, 0.25)
            body.step(u, 0.25)
            ratio = (np.abs(ctrl.last_prediction) / bound).max()
            if ctrl is enforced:
                worst_enf = max(worst_enf, ratio)
                engaged += ctrl.last_info["outer_iterations"] > 0
            else:
                worst_free = max(worst_free, ratio)
    assert worst_free > 1.005  # without the constraint the plan does violate the bound ...
    assert worst_enf <= 1.0 + tol + 1e-9  # ... with it the excess is below the stated tolerance
    assert engaged >= 2


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("axis", [0, 1, 2])
def test_mpc_predicted_velocity_stays_in_the_box_on_every_axis_and_side(axis, sign):
    """Each of the six one-sided bounds (+-vx, +-vy, +-omega) is enforced: a reference sitting on that bound makes the
    unconstrained plan overshoot it, the constrained plan stays within the tolerance."""
    lim = RobotLimits(v_max=1.0, w_max=0.5)
    bound = np.array([1.0, 1.0, 0.5])[axis]
    target = np.zeros(3)
    target[axis] = sign * bound
    tol = 1e-3
    worst, engaged = {}, {}
    for label, vel_tol in (("enforced", tol), ("free", 1e9)):
        ctrl = MPCController(limits=lim, vel_tol=vel_tol)
        body = PlanarBody(limits=lim)
        worst[label], engaged[label] = 0.0, 0
        for _ in range(10):
            u = ctrl.step(target, body.twist, 0.25)
            body.step(u, 0.25)
            worst[label] = max(worst[label], (sign * ctrl.last_prediction[..., axis]).max() / bound)
            engaged[label] += ctrl.last_info["outer_iterations"] > 0
    assert worst["free"] > 1.005  # the unconstrained plan violates this very bound ...
    assert engaged["free"] == 0
    assert worst["enforced"] <= 1.0 + tol + 1e-9  # ... the constrained one does not
    assert engaged["enforced"] >= 2


def test_mpc_batch_equals_independent_runs_with_the_velocity_penalty_engaged():
    """Agents that need different numbers of penalty rounds must not influence each other: with tight velocity limits
    the batch result equals every agent's own run (this failed while the rounds were shared by the whole batch)."""
    lim = RobotLimits(v_max=1.0, w_max=0.5, a_max=6.0, alpha_max=6.0)
    rng = np.random.default_rng(3)
    B, steps, dt = 32, 4, 0.25
    target = np.clip(rng.uniform(-1, 1, (B, 3)), [-0.7, -0.7, -0.5], [0.7, 0.7, 0.5])
    twist0 = rng.uniform(-1.4, 1.4, (B, 3))

    def run(ctrl, tgt, tw0, batch):
        body = PlanarBody(batch=batch, limits=lim, twist0=tw0)
        us, rounds = [], []
        for _ in range(steps):
            us.append(ctrl.step(tgt, body.twist, dt))
            rounds.append(np.atleast_1d(ctrl.last_info["outer_rounds"]).copy())
            body.step(us[-1], dt)
        return np.array(us), np.array(rounds)

    u_batch, rounds_batch = run(MPCController(limits=lim), target, twist0, B)
    solo_rounds = []
    for b in range(B):
        u_solo, rounds_solo = run(MPCController(limits=lim), target[b], twist0[b], None)
        np.testing.assert_allclose(u_batch[:, b], u_solo, atol=1e-6, err_msg=f"agent {b}")
        np.testing.assert_array_equal(rounds_batch[:, b], rounds_solo[:, 0], err_msg=f"agent {b}")
        solo_rounds.append(rounds_solo[0, 0])
    solo_rounds = np.array(solo_rounds)
    assert (solo_rounds > 0).sum() >= 8  # the penalty is engaged for many agents ...
    assert len(set(solo_rounds[solo_rounds > 0])) >= 2  # ... and they need different numbers of rounds


def test_mpc_reference_beyond_the_bound_is_clipped_and_the_bound_holds():
    lim = RobotLimits(v_max=1.0, w_max=0.5)
    ctrl = MPCController(limits=lim)
    body = PlanarBody(limits=lim)
    for _ in range(12):
        u = ctrl.step(np.array([10.0, -10.0, 8.0]), body.twist, 0.25)
        body.step(u, 0.25)
        assert (np.abs(ctrl.last_prediction) / np.array([1.0, 1.0, 0.5])).max() <= 1.0 + 1e-2 + 1e-9
    np.testing.assert_allclose(body.twist, [np.sqrt(0.5), -np.sqrt(0.5), 0.5], atol=1e-3)  # clip_twist keeps the direction


def test_mpc_reference_is_clipped_like_the_plant_clips_the_twist():
    lim = RobotLimits(v_max=1.0, w_max=0.5)
    wild = np.array([[10.0, -10.0, 8.0], [0.3, 0.4, -9.0], [-5.0, 0.0, 0.0]])
    current = np.array([[0.2, 0.1, 0.0], [0.0, 0.0, 0.1], [0.5, 0.0, -0.2]])
    a, b = MPCController(limits=lim), MPCController(limits=lim)
    ua = a.step(wild, current, 0.25)
    ub = b.step(clip_twist(wild, lim), current, 0.25)  # what the plant could reach at most
    np.testing.assert_array_equal(ua, ub)
    np.testing.assert_array_equal(a.last_plan, b.last_plan)


def test_mpc_rate_term_uses_the_applied_clipped_input():
    """The remembered input is what the plant received (after clip_control), not the planned corner of the input box."""
    N, dt = 3, 0.25
    lim = _loose(a_max=2.0, alpha_max=2.0)
    ub = np.array([2.0, 2.0, 2.0])
    ctrl = MPCController(limits=lim, horizon=N, qp_tol=1e-10, qp_max_iter=5000)
    target = np.array([0.6, 0.6, 0.0])  # the first move sits in a corner of the box, the later ones are interior
    body = PlanarBody(limits=lim)
    u1 = ctrl.step(target, body.twist, dt)
    planned = ctrl.last_plan[0, 0].copy()
    assert np.linalg.norm(planned[:2]) > 2.0 + 1e-3 and np.linalg.norm(u1[:2]) <= 2.0 + 1e-12  # the circle clipped a corner
    body.step(u1, dt)
    ctrl.step(target, body.twist, dt)
    with_applied = mpc_reference_plan(body.twist, target, u1, dt, N, lb=-ub, ub=ub)
    with_planned = mpc_reference_plan(body.twist, target, planned, dt, N, lb=-ub, ub=ub)
    assert np.abs(with_applied - with_planned).max() > 1e-2  # the two candidates are distinguishable
    np.testing.assert_allclose(ctrl.last_plan[0], with_applied, atol=1e-5)


def test_mpc_start_above_the_bound_is_braked_not_infeasible():
    lim = RobotLimits(v_max=1.0, w_max=0.5, a_max=8.0, alpha_max=12.0)
    ctrl = MPCController(limits=lim)
    u = ctrl.step(np.array([0.0, 0.0, 0.0]), np.array([3.0, -3.0, 2.0]), 0.25)
    assert np.all(np.isfinite(u)) and u[0] < 0 and u[1] > 0 and u[2] < 0
    assert np.all(np.abs(ctrl.last_prediction[0, 0]) < np.array([3.0, 3.0, 2.0]))
    # too weak to get below the bound in one step: the violation is reported, not hidden
    weak = MPCController(limits=RobotLimits(v_max=1.0, w_max=0.5, a_max=1.0, alpha_max=1.0))
    u = weak.step(np.zeros(3), np.array([3.0, 0.0, 0.0]), 0.25)
    assert u[0] < 0 and weak.last_info["vel_violation"] > 0.5


def test_mpc_warm_start_reduces_solver_iterations():
    rng = np.random.default_rng(23)
    B = 8
    tgt = rng.uniform(-1, 1, (B, 3))
    tw0 = rng.uniform(-1, 1, (B, 3))
    totals, outs = {}, {}
    for mode in ("off", "shift", "best"):
        ctrl = MPCController(warm_start=mode, qp_tol=1e-6)
        body = PlanarBody(batch=B, twist0=tw0)
        its, us = [], []
        for _ in range(12):
            u = ctrl.step(tgt, body.twist, 0.25)
            body.step(u, 0.25)
            its.append(ctrl.last_info["iters"].sum())
            us.append(u)
        totals[mode], outs[mode] = sum(its[1:]), np.array(us)  # the first call is cold for every mode
    assert totals["shift"] < 0.5 * totals["off"], totals
    assert totals["best"] <= totals["shift"], totals
    np.testing.assert_allclose(outs["shift"], outs["off"], atol=5e-3)  # same controller up to the solver tolerance
    np.testing.assert_allclose(outs["best"], outs["off"], atol=5e-3)


def test_mpc_horizon_and_weight_sensitivity():
    target, dt = np.array([1.0, 0.0, 0.5]), 0.25

    def first(**kw):
        ctrl = MPCController(**kw)
        return ctrl.step(target, np.zeros(3), dt)

    base = first()
    # effort and rate weights make the first move gentler, the tracking weight makes it harder
    for key in ("r", "s"):
        mags = [np.linalg.norm(first(**{key: w})) for w in (0.05, 0.5, 5.0, 50.0)]
        assert all(a > b for a, b in zip(mags, mags[1:])), (key, mags)
    mags = [np.linalg.norm(first(q=w)) for w in (1.0, 10.0, 100.0)]
    assert all(a < b for a, b in zip(mags, mags[1:])), mags
    # the response follows: heavier effort weight -> slower convergence
    slow = rollout(MPCController(r=5.0), target, steps=8)[0]
    fast = rollout(MPCController(r=0.05), target, steps=8)[0]
    assert np.all(slow[:6] > fast[:6]) and slow[3] > 0.1 > fast[3]
    # horizon: a one-step horizon cannot spread the rate/effort penalty and reacts much harder; the plan saturates in N
    u_n = {n: first(horizon=n) for n in (1, 2, 3, 5, 10, 20)}
    assert np.linalg.norm(u_n[1]) > np.linalg.norm(u_n[10]) + 0.3
    assert np.linalg.norm(u_n[10] - u_n[20]) < 1e-3 and np.linalg.norm(u_n[3] - u_n[20]) < 5e-3
    np.testing.assert_allclose(u_n[10], base, atol=1e-12)
    assert MPCController().horizon == 10


def test_mpc_condensed_model_is_built_once_per_dt():
    ctrl = MPCController()
    ctrl.step(np.ones(3), np.zeros(3), 0.25)
    m1 = ctrl._model(0.25)
    ctrl.step(np.ones(3), np.zeros(3), 0.25)
    assert ctrl._model(0.25) is m1 and len(ctrl._models) == 1
    ctrl.step(np.ones(3), np.zeros(3), 0.1)
    assert len(ctrl._models) == 2 and ctrl._model(0.25) is m1
    assert not np.allclose(ctrl._model(0.1).H0, m1.H0)
    # a fresh controller at dt=0.1 gives the same first move (no stale state from the cache)
    np.testing.assert_allclose(MPCController().step(np.ones(3), np.zeros(3), 0.1),
                               MPCController().step(np.ones(3), np.zeros(3), 0.1))


def test_mpc_model_cache_is_bounded_and_keeps_the_recently_used_step_sizes():
    """A jittered dt (real-time loop) must neither grow the cache without bound nor change the answer."""
    limit = mpc_module._MODEL_CACHE
    ctrl = MPCController()
    builds = []
    original = ctrl._build
    ctrl._build = lambda dt: (builds.append(dt), original(dt))[1]
    rng = np.random.default_rng(24)
    ctrl.step(np.ones(3), np.zeros(3), 0.25)
    for k in range(3 * limit):
        ctrl.step(np.ones(3), np.zeros(3), float(rng.uniform(0.05, 0.3)))
        assert len(ctrl._models) <= limit
        if k % 3 == 0:
            ctrl.step(np.ones(3), np.zeros(3), 0.25)  # in regular use: must survive the eviction of the one-off values
    assert len(ctrl._models) == limit and 0.25 in ctrl._models
    assert builds.count(0.25) == 1  # never evicted: use refreshes the entry
    # the cached model equals a freshly built one
    m_before = ctrl._model(0.25)
    fresh = MPCController()._model(0.25)
    np.testing.assert_array_equal(m_before.H0, fresh.H0)
    np.testing.assert_array_equal(m_before.Hinv, fresh.Hinv)


def test_mpc_zoh_discretisation_and_validation():
    zoh, eul = MPCController(discretization="zoh"), MPCController()
    assert not np.allclose(zoh._model(0.25).Phi, eul._model(0.25).Phi)
    assert zoh._model(0.25).Phi[0, 0] == pytest.approx((1 - np.exp(-0.3 * 0.25)) / 0.3)
    err = rollout(zoh, (1.0, 0.0, 0.5), steps=12)[0]
    assert err[-1] < 0.05
    zero_damp = MPCController(plant=PlantParams(damping=(0.0, 0.0, 0.0)), discretization="zoh")
    assert zero_damp._model(0.25).Phi[0, 0] == pytest.approx(0.25)  # damping -> 0 limit of the ZOH formula
    for bad in ({"horizon": 0}, {"discretization": "rk4"}, {"q": -1.0}, {"r": 0.0, "s": 0.0}, {"vel_tol": 0.0},
                {"warm_start": "cold"}, {"q": (1.0, 2.0)}, {"plant": PlantParams(gain=(0.0, 1.0, 1.0))}):
        with pytest.raises(ValueError):
            MPCController(**bad)


def test_mpc_per_axis_weights_and_plant_model():
    """Per-axis weights act per axis; the model uses the nominal plant it is given."""
    plant = PlantParams(gain=(2.0, 1.0, 1.0), damping=(0.6, 0.3, 0.3))
    ctrl = MPCController(plant=plant, q=(50.0, 10.0, 10.0))
    err, _, _ = rollout(ctrl, (1.0, 0.0, 0.0), plant=plant, steps=8)  # the true plant equals the nominal model
    assert err[-1] < 1e-3
    u_x = MPCController(plant=plant).step(np.array([1.0, 0.0, 0.0]), np.zeros(3), 0.25)[0]
    u_nominal = MPCController().step(np.array([1.0, 0.0, 0.0]), np.zeros(3), 0.25)[0]
    assert u_x < u_nominal  # gain 2 needs less input for the same acceleration


# ------------------------------------------------------------------------------------------------ WBC
def test_wbc_allocation_matrix_structure():
    A = mecanum_allocation()
    assert A.shape == (3, 4) and np.linalg.matrix_rank(A) == 3
    ctrl = WBCController()
    np.testing.assert_array_equal(ctrl.A, A)
    n = ctrl._null
    np.testing.assert_allclose(A @ n, 0.0, atol=1e-12)  # the internal squeeze produces no body motion
    np.testing.assert_allclose(np.abs(n), 0.5, atol=1e-12)
    assert n @ n == pytest.approx(1.0)
    # equal torques push forward, the (-,+,+,-) pattern pushes sideways, (-,+,-,+) turns
    fwd, lat, yaw = A @ [1, 1, 1, 1.0], A @ [-1, 1, 1, -1.0], A @ [-1, 1, -1, 1.0]
    assert fwd[0] > 0 and abs(fwd[1]) < 1e-12 and abs(fwd[2]) < 1e-12
    assert lat[1] > 0 and abs(lat[0]) < 1e-12 and abs(lat[2]) < 1e-12
    assert yaw[2] > 0 and abs(yaw[0]) < 1e-12 and abs(yaw[1]) < 1e-12
    # geometry scaling: A ~ 1/(mass * radius) for the linear rows, 1/(inertia * radius) for yaw
    A2 = mecanum_allocation(wheel_radius=0.2, mass=2.0, inertia=0.12)
    np.testing.assert_allclose(A2[:2], A[:2] / 4.0)
    np.testing.assert_allclose(A2[2], A[2] / 4.0)
    for bad in ({"wheel_radius": 0.0}, {"mass": -1.0}, {"inertia": 0.0}, {"half_length": 0.0}):
        with pytest.raises(ValueError):
            mecanum_allocation(**bad)
    # the default wheel limit covers the whole actuator envelope with the minimum-norm allocation
    lim, worst = RobotLimits(), 0.0
    for th in np.linspace(0.0, 2 * np.pi, 73):
        for al in (-lim.alpha_max, 0.0, lim.alpha_max):
            worst = max(worst, np.abs(np.linalg.pinv(A) @ [lim.a_max * np.cos(th), lim.a_max * np.sin(th), al]).max())
    assert worst <= ctrl.tau_max


def test_wbc_slack_gives_zero_primary_error_and_the_minimum_norm_torque():
    ctrl = WBCController()
    rng = np.random.default_rng(30)
    a_des = np.column_stack([rng.uniform(-4, 4, 200), rng.uniform(-4, 4, 200), rng.uniform(-6, 6, 200)])
    tau, _ = ctrl.allocate(a_des)
    ref = a_des @ np.linalg.pinv(ctrl.A).T
    assert np.abs(ref).max() < ctrl.tau_max  # every case has slack
    np.testing.assert_allclose(tau, ref, atol=1e-10)  # minimum-norm solution = pseudo-inverse
    np.testing.assert_allclose(tau @ ctrl.A.T, a_des, atol=1e-9)  # primary error ~ 0
    n = ctrl._null
    for s in (-0.05, 0.02, 0.1):  # any other exact solution has a larger torque norm
        other = tau + s * n
        assert np.all(np.linalg.norm(other, axis=1) > np.linalg.norm(tau, axis=1))


def test_wbc_secondary_task_uses_the_null_space_when_the_minimum_norm_torque_does_not_fit():
    """Minimum-norm torque exceeds one wheel's limit, but the demand is still exactly reachable by squeezing."""
    ctrl = WBCController(tau_max=0.2)
    A, n = ctrl.A, ctrl._null
    rng = np.random.default_rng(31)
    hits = 0
    for _ in range(300):
        tau_true = rng.uniform(-0.2, 0.2, 4)
        a = A @ tau_true  # reachable by construction
        tau, info = ctrl.allocate(a[None])
        tau = tau[0]
        np.testing.assert_allclose(A @ tau, a, atol=1e-7)
        assert np.all(np.abs(tau) <= 0.2 + 1e-12)
        pinv = np.linalg.pinv(A) @ a
        if np.abs(pinv).max() > 0.2:  # the case of interest
            hits += 1
            grid = np.linspace(-1.0, 1.0, 40001)  # brute force over the torques tau_p + s n that stay in the box
            cand = pinv[None] + grid[:, None] * n[None]
            ok = np.all(np.abs(cand) <= 0.2 + 1e-12, axis=1)
            best = np.linalg.norm(cand[ok], axis=1).min()
            assert np.linalg.norm(tau) <= best + 2e-4
            assert np.linalg.norm(tau) >= best - 2e-4
    assert hits >= 20


@pytest.mark.parametrize("weights", [1.0, (1.0, 1.0, 0.05), (4.0, 0.5, 2.0)])
def test_wbc_saturated_primary_task_is_the_least_squares_optimum_in_the_box(weights):
    tau_max = 0.06
    ctrl = WBCController(tau_max=tau_max, task_weights=weights)
    W = np.diag(np.broadcast_to(np.asarray(weights, float), 3))
    A = ctrl.A
    rng = np.random.default_rng(32)
    a_des = np.column_stack([rng.uniform(-8, 8, 120), rng.uniform(-8, 8, 120), rng.uniform(-12, 12, 120)])
    tau, info = ctrl.allocate(a_des)
    assert info["converged"].all()
    assert np.all(np.abs(tau) <= tau_max + 1e-12)
    n_sat = 0
    for b in range(120):
        H, g = A.T @ W @ A, -A.T @ W @ a_des[b]
        f_ref, tau_ref = box_qp_reference(H, g, np.full(4, -tau_max), np.full(4, tau_max))
        f = 0.5 * tau[b] @ H @ tau[b] + g @ tau[b]
        assert f == pytest.approx(f_ref, abs=1e-8 * (1 + abs(f_ref)))
        np.testing.assert_allclose(A @ tau[b], A @ tau_ref, atol=1e-6)  # the achieved acceleration is unique
        n_sat += int(np.abs(np.linalg.pinv(A) @ a_des[b]).max() > tau_max)
    assert n_sat >= 100  # nearly all demands saturate some wheel


def test_wbc_step_reports_and_outputs_the_achievable_acceleration():
    ctrl = WBCController()
    t, c = np.array([[1.0, 0.0, 0.0], [0.0, -1.0, 0.5]]), np.array([[0.2, 0.1, 0.0], [0.0, 0.0, 0.0]])
    u = ctrl.step(t, c, 0.25)
    a_des = (3.0 * (t - c) + 0.3 * c) / 1.0
    np.testing.assert_allclose(ctrl.last_desired, a_des)
    np.testing.assert_allclose(u, ctrl.last_torque @ ctrl.A.T, atol=1e-12)
    np.testing.assert_allclose(u, a_des, atol=1e-9)  # slack: the output equals the desired acceleration
    assert ctrl.last_info["primary_error"].max() < 1e-9 and not ctrl.last_info["saturated"].any()
    assert ctrl.last_torque.shape == (2, 4)
    # weak wheels: the achievable acceleration falls short and the report says so
    weak = WBCController(tau_max=0.05)
    u = weak.step(t, c, 0.25)
    assert weak.last_info["saturated"].all() and (weak.last_info["primary_error"] > 0.1).all()
    assert np.all(np.abs(weak.last_torque) <= 0.05 + 1e-12)
    assert np.all(np.linalg.norm(u[:, :2], axis=1) < np.linalg.norm(a_des[:, :2], axis=1))


def test_wbc_saturating_wheels_still_converge_and_never_exceed_the_torque_limit():
    ctrl = WBCController(tau_max=0.1)  # about a third of the default: acceleration limited to ~3 cells/s^2
    err, us, _ = rollout(ctrl, (2.0, 1.0, 1.0), steps=32, twist0=(-1.0, 0.0, 0.0))
    assert err[-1] < 0.05
    assert ctrl.last_info["saturated"].sum() == 0  # settled: no wheel at its bound any more
    ctrl.reset()
    ctrl.step(np.array([[3.0, 3.0, 3.0]]), np.zeros((1, 3)), 0.25)
    assert np.abs(ctrl.last_torque).max() <= 0.1 + 1e-12 and ctrl.last_info["saturated"].all()


def test_wbc_gain_is_capped_at_the_dead_beat_rate_for_long_steps():
    err, _, _ = rollout(WBCController(kp=50.0), (1.0, -1.0, 0.5), dt=0.5, steps=4)
    assert err[0] < 1e-9  # kp capped at 1/dt: dead beat on the nominal plant, no overshoot
    err, _, _ = rollout(WBCController(kp=50.0), (1.0, -1.0, 0.5), dt=1.0, steps=4)
    assert err[-1] < 1e-9


def test_wbc_divides_the_desired_dynamics_by_the_nominal_input_gain():
    nominal = PlantParams(gain=(2.0, 1.5, 0.7), damping=(0.6, 0.1, 0.9))
    gain, damp = np.array(nominal.gain), np.array(nominal.damping)
    t = np.array([[1.0, -1.0, 0.5], [0.3, 0.2, -0.4]])
    c = np.array([[0.2, 0.1, 0.0], [-0.5, 0.4, 0.3]])
    ctrl = WBCController(plant=nominal)
    u = ctrl.step(t, c, 0.25)
    expected = (3.0 * (t - c) + damp * c) / gain  # feedback linearisation of dv/dt = gain u - damping v
    np.testing.assert_allclose(ctrl.last_desired, expected, atol=1e-12)
    np.testing.assert_allclose(u, expected, atol=1e-9)
    err, _, _ = rollout(WBCController(plant=nominal), (1.0, -1.0, 0.5), plant=nominal, steps=12)
    assert err[-1] < 1e-6 and err[11] < 1e-6  # on the plant equal to the model the error decays as designed


def test_wbc_validation():
    for bad in ({"kp": 0.0}, {"tau_max": 0.0}, {"task_weights": (1.0, 0.0, 1.0)}, {"kp": (1.0, 2.0)},
                {"plant": PlantParams(gain=(1.0, 0.0, 1.0))}, {"wheel_radius": -1.0}):
        with pytest.raises(ValueError):
            WBCController(**bad)


# ------------------------------------------------------------------------------------------------ DOB
@pytest.mark.parametrize("dt", [0.25, 0.1])
@pytest.mark.parametrize("target", TARGETS)
def test_dob_rejects_a_constant_disturbance_at_least_5x_better_than_the_inner_controller(dt, target):
    steps = int(round(8.0 / dt))
    inner_only = rollout(_PLaw(), target, dt=dt, steps=steps, plant=DISTURBANCE)[0][-1]
    with_dob = rollout(DOBController(inner=_PLaw()), target, dt=dt, steps=steps, plant=DISTURBANCE)[0][-1]
    with_default = rollout(DOBController(), target, dt=dt, steps=steps, plant=DISTURBANCE)[0][-1]
    assert inner_only > 0.15  # |d| / kp = 0.583 / 3: the inner P law alone leaves a clear offset
    assert with_dob <= inner_only / 5.0
    assert with_dob < 1e-3
    assert with_default <= inner_only / 5.0


def test_dob_does_not_disturb_the_nominal_case():
    for dt in (0.25, 0.1):
        for target in TARGETS:
            dob, inner = DOBController(inner=_PLaw()), _PLaw()
            e_d, u_d, _ = rollout(dob, target, dt=dt, steps=int(round(4.0 / dt)))
            e_i, u_i, _ = rollout(inner, target, dt=dt, steps=int(round(4.0 / dt)))
            np.testing.assert_allclose(u_d, u_i, atol=1e-9)  # the nominal model explains everything: d_hat stays 0
            np.testing.assert_allclose(dob.disturbance_estimate, 0.0, atol=1e-9)
            assert e_d[int(round(3.0 / dt)) - 1] < 0.05 and e_d[-1] < 1e-3
    # also with saturation: the target is beyond the speed limit
    err, _, tw = rollout(DOBController(), (8.0, 0.0, 6.0), steps=24)
    assert np.allclose(tw, [4.0, 0.0, 3.0], atol=1e-6)


def test_dob_tolerates_moderate_gain_mismatch():
    for gain in (0.7, 0.8, 1.2):
        plant = PlantParams(gain=(gain,) * 3)
        err_dob = rollout(DOBController(), (1.0, -0.5, 0.5), steps=40, plant=plant)[0]
        err_in = rollout(_PLaw(), (1.0, -0.5, 0.5), steps=40, plant=plant)[0]
        assert err_dob[-1] < 1e-3 and err_dob[-1] < err_in[-1]
        assert err_dob.max() < np.linalg.norm((1.0, -0.5, 0.5))  # the transient never exceeds the initial error


def test_dob_estimate_follows_the_low_pass_recurrence_of_the_true_disturbance():
    dt, bw = 0.25, 8.0
    ctrl = DOBController(bandwidth=bw)
    body = PlanarBody(params=DISTURBANCE)
    alpha = 1.0 - np.exp(-bw * dt)
    true_d = np.array(DISTURBANCE.disturbance)
    assert ctrl.disturbance_estimate.shape == (0, 3) or np.allclose(ctrl.disturbance_estimate, 0.0)
    for k in range(1, 9):
        u = ctrl.step(np.array([1.0, 0.0, 0.0]), body.twist, dt)
        body.step(u, dt)
        expected = true_d * (1.0 - (1.0 - alpha) ** (k - 1))  # the first call has no previous sample
        np.testing.assert_allclose(ctrl.disturbance_estimate[0], expected, atol=1e-12)
    # bandwidth sets the speed of the estimate
    est = {}
    for w in (1.0, 4.0, 16.0):
        c = DOBController(bandwidth=w)
        b = PlanarBody(params=DISTURBANCE)
        for _ in range(4):
            b.step(c.step(np.zeros(3), b.twist, dt), dt)
        est[w] = c.disturbance_estimate[0, 0]
    assert 0.0 < est[1.0] < est[4.0] < est[16.0] <= 0.5 + 1e-12


def test_dob_wraps_any_inner_controller_and_forwards_reset():
    inner = _PLaw()
    dob = DOBController(inner=inner)
    dob.reset(batch_size=3)
    assert inner.resets[-1] == 3
    dob.reset()
    assert inner.resets[-1] is None
    t, c = np.array([[1.0, 0.0, 0.0]] * 3), np.zeros((3, 3))
    u1 = dob.step(t, c, 0.25)
    assert inner.calls == 1 and u1.shape == (3, 3)
    np.testing.assert_allclose(u1, 3.0 * t)  # no estimate yet: exactly the inner output
    u1s = DOBController(inner=_PLaw()).step(t[0], c[0], 0.25)
    assert u1s.shape == (3,)
    with pytest.raises(TypeError):
        DOBController(inner=lambda t, c, dt: t)
    # a model-based inner controller without integral action: the observer removes its disturbance offset
    for target in TARGETS:
        mpc_only = rollout(MPCController(), target, steps=32, plant=DISTURBANCE)[0][-1]
        mpc_dob = rollout(DOBController(inner=MPCController()), target, steps=32, plant=DISTURBANCE)[0][-1]
        assert mpc_only > 0.1 and mpc_dob <= mpc_only / 5.0 and mpc_dob < 1e-3
    # inner controllers see (3,) or (B, 3) exactly as the DOB was called
    seen = []

    class Spy(_PLaw):
        def step(self, target_twist, current_twist, dt):
            seen.append(np.shape(target_twist))
            return super().step(target_twist, current_twist, dt)

    DOBController(inner=Spy()).step(np.zeros(3), np.zeros(3), 0.25)
    DOBController(inner=Spy()).step(np.zeros((4, 3)), np.zeros((4, 3)), 0.25)
    assert seen == [(3,), (4, 3)]


def test_dob_gain_mismatch_limits_match_the_documented_trade_off():
    """With a wrong nominal gain the estimate contains the applied input and closes a loop (module docstring): the fast
    filter destabilises the loop at the 0.25 s step for gains above ~1.5, the default stays stable up to ~2."""
    def final(bandwidth, gain, dt=0.25, steps=80):
        plant = PlantParams(gain=(gain,) * 3)
        return rollout(DOBController(bandwidth=bandwidth), (1.0, -0.5, 0.5), dt=dt, steps=steps, plant=plant)[0][-1]

    default = DOBController().bandwidth
    assert default == 2.0
    for gain in (0.4, 0.7, 1.5, 1.8, 1.9):
        assert final(default, gain) < 1e-3, gain
    assert final(8.0, 1.4) < 1e-3 and final(8.0, 1.8) > 1.0  # documented limit of the fast filter (~1.5)
    assert final(default, 2.4) > 1.0  # and of the default (~2.0)
    assert final(1.0, 2.2) < 1e-2  # a slower filter reaches further
    assert final(8.0, 2.0, dt=0.1, steps=200) < 1e-3  # a shorter step tolerates the fast filter much longer
    # the same loop with the observer off is fine at these gains: the instability is the observer's, as documented
    assert final(1e-9, 1.8) < 0.2 and final(1e-9, 2.0) < 0.2


def test_dob_with_a_non_unit_nominal_plant():
    """The nominal gain enters both the estimate and the compensation (u = u_inner - d_hat / gain)."""
    nominal = PlantParams(gain=(2.0, 1.5, 0.7), damping=(0.6, 0.1, 0.9))
    gain = np.array(nominal.gain)
    target = np.array([1.0, -1.0, 0.5])
    # plant equal to the model: nothing to observe, and the output is the inner P law written out
    dob = DOBController(plant=nominal)
    _, us, _ = rollout(dob, target, plant=nominal, steps=16)
    np.testing.assert_allclose(dob.disturbance_estimate, 0.0, atol=1e-12)
    np.testing.assert_allclose(us[0], 3.0 * target / gain, atol=1e-12)  # first call, at rest
    # a push on that plant is estimated exactly and removed
    push = np.array([0.5, -0.3, 0.2])
    true = PlantParams(gain=nominal.gain, damping=nominal.damping, disturbance=tuple(push))
    dob = DOBController(plant=nominal)
    err, _, _ = rollout(dob, target, plant=true, steps=48)
    np.testing.assert_allclose(dob.disturbance_estimate[0], push, atol=1e-6)
    assert err[-1] < 1e-6
    off = DOBController(plant=nominal, bandwidth=1e-9)  # observer effectively off: the inner P law alone
    assert rollout(off, target, plant=true, steps=48)[0][-1] > 0.05


def test_dob_updates_with_the_previous_step_size_when_dt_varies():
    bw = 4.0
    dts = [0.25, 0.1, 0.5, 0.05, 0.25, 0.1, 0.1, 0.5, 0.25, 0.05, 0.1, 0.25]
    ctrl = DOBController(bandwidth=bw)
    body = PlanarBody(params=DISTURBANCE)
    push = np.array(DISTURBANCE.disturbance)
    expected = np.zeros(3)
    for k, dt in enumerate(dts):
        u = ctrl.step(np.array([0.2, 0.0, 0.0]), body.twist, dt)
        if k > 0:  # the sample delivered now spans the previous interval
            expected = expected + (1.0 - np.exp(-bw * dts[k - 1])) * (push - expected)
        np.testing.assert_allclose(ctrl.disturbance_estimate[0], expected, atol=1e-12, err_msg=f"call {k}")
        body.step(u, dt)
    assert np.abs(expected).max() > 0.1  # the estimate did move


def test_dob_estimate_is_bounded_by_the_actuator_envelope():
    lim = RobotLimits(a_max=1.0, alpha_max=1.0, v_max=1e3, w_max=1e3)
    plant = PlantParams(disturbance=(3.0, -3.0, 0.5))  # the first two components exceed what the actuators can counter
    ctrl = DOBController(limits=lim)
    body = PlanarBody(params=plant, limits=lim)
    for _ in range(40):
        body.step(ctrl.step(np.zeros(3), body.twist, 0.25), 0.25)
    np.testing.assert_allclose(ctrl.disturbance_estimate[0], [1.0, -1.0, 0.5], atol=1e-6)  # clipped, and exact below the bound


def test_dob_observes_with_the_applied_clipped_input_under_actuator_saturation():
    lim = RobotLimits(a_max=1.0, alpha_max=1.0, v_max=1e3, w_max=1e3)
    push = np.array([0.3, -0.2, 0.1])
    bw, dt = 4.0, 0.25
    alpha = 1.0 - np.exp(-bw * dt)
    ctrl = DOBController(limits=lim, bandwidth=bw)
    body = PlanarBody(params=PlantParams(disturbance=tuple(push)), limits=lim)
    for k in range(1, 9):
        u = ctrl.step(np.array([5.0, 5.0, 5.0]), body.twist, dt)  # demand far beyond the actuators
        assert np.linalg.norm(u[:2]) == pytest.approx(1.0) and abs(u[2]) == pytest.approx(1.0)  # saturated
        body.step(u, dt)
        np.testing.assert_allclose(ctrl.disturbance_estimate[0], push * (1.0 - (1.0 - alpha) ** (k - 1)), atol=1e-12)


def test_dob_holds_its_estimate_across_a_sensor_dropout_and_restarts_observing():
    """After a non-finite sample there is no valid previous sample: the estimate is held for that call and the next one
    (no observation spanning the gap), then the observer resumes; the neighbouring agent is untouched."""
    B, dt, bad_step, bw = 2, 0.25, 6, 4.0
    alpha = 1.0 - np.exp(-bw * dt)
    push = np.array(DISTURBANCE.disturbance)
    ctrl = DOBController(bandwidth=bw)
    body = PlanarBody(batch=B, params=DISTURBANCE)
    ctrl.reset(B)
    est = []
    for k in range(40):
        c = body.twist.copy()
        if k == bad_step:
            c[1] = np.nan
        u = ctrl.step(np.tile([0.2, 0.0, 0.0], (B, 1)), c, dt)
        assert np.isnan(u[1]).all() == (k == bad_step) and np.isfinite(u[0]).all()
        body.step(np.nan_to_num(u), dt)
        est.append(ctrl.disturbance_estimate.copy())
    est = np.array(est)
    np.testing.assert_allclose(est[:, 0], push * (1.0 - (1.0 - alpha) ** (np.arange(40)))[:, None], atol=1e-12)
    before = est[bad_step - 1, 1]
    assert np.abs(before).max() > 0.1
    np.testing.assert_array_equal(est[bad_step, 1], before)  # the bad sample changes nothing
    np.testing.assert_array_equal(est[bad_step + 1, 1], before)  # nothing to difference against yet
    assert np.abs(est[bad_step + 2, 1] - before).max() > 1e-4  # observing again
    np.testing.assert_allclose(est[-1, 1], push, atol=1e-4)


def test_dob_reset_clears_the_estimate():
    dob = DOBController()
    rollout(dob, (1.0, 0.0, 0.0), steps=6, plant=DISTURBANCE, batch=2)
    assert np.abs(dob.disturbance_estimate).max() > 0.1
    dob.reset(batch_size=2)
    assert np.all(dob.disturbance_estimate == 0.0)
    dob.reset()
    assert dob.disturbance_estimate.shape == (0, 3)


def test_dob_holds_its_estimate_on_the_speed_limit_and_recovers():
    """At the plant's speed clip the missing acceleration is not a disturbance: no wind-up, fast recovery."""
    lim = RobotLimits()
    dob = DOBController(limits=lim)
    body = PlanarBody(params=DISTURBANCE, limits=lim)
    dt, seen = 0.25, []
    for _ in range(24):  # drive into the 4 cells/s limit and stay there
        body.step(dob.step(np.array([8.0, 0.0, 0.0]), body.twist, dt), dt)
        seen.append(dob.disturbance_estimate[0].copy())
    assert np.linalg.norm(body.twist[:2]) == pytest.approx(lim.v_max)
    np.testing.assert_array_equal(seen[-1], seen[-5])  # held
    assert np.all(np.abs(seen[-1]) <= np.array([lim.a_max, lim.a_max, lim.alpha_max]) + 1e-12)
    err = []
    for _ in range(16):  # ask for rest again
        body.step(dob.step(np.zeros(3), body.twist, dt), dt)
        err.append(np.linalg.norm(body.twist))
    assert min(err) < 0.05 and err[-1] < 0.05
    assert int(np.argmax(np.array(err) < 0.05)) * dt <= 3.0


def test_dob_validation():
    for bad in ({"kp": 0.0}, {"bandwidth": 0.0}, {"bandwidth": float("inf")}, {"kp": (1.0, 2.0)},
                {"plant": PlantParams(gain=(1.0, 1.0, 0.0))}):
        with pytest.raises(ValueError):
            DOBController(**bad)
    with pytest.raises(ValueError):
        DOBController().step(np.zeros((2, 3)), np.zeros((3, 3)), 0.25)


def test_all_three_are_the_registered_classes():
    assert isinstance(controllers.get_controller("mpc"), MPCController)
    assert isinstance(controllers.get_controller("wbc"), WBCController)
    assert isinstance(controllers.get_controller("dob"), DOBController)
    assert {"mpc", "wbc", "dob"} <= set(controllers.available_controllers())
