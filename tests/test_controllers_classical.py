"""Closed-loop tests of the classical low-level controllers (PID, LQR, SMC, MRAC) on ``controllers.plant.PlanarBody``.

Acceptance criteria come from docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 5: convergence on the nominal plant (targets (1, 0, 0) and (0, -1, 0.5),
error norm < 0.05 within 3 s), batch == independent runs, limits respected, ``reset`` clears state, plus the per-controller
criteria (PID steady-state error / anti-windup, LQR optimality, SMC boundary layer and chattering, MRAC vs a fixed gain).
"""
from __future__ import annotations

import numpy as np
import pytest

import controllers
import controllers.lqr as lqr_module
from controllers import BaseController, NOMINAL_PLANT, PlanarBody, PlantParams, clip_control, get_controller
from controllers.lqr import LQRController, solve_dare
from controllers.mrac import MRACController
from controllers.pid import PIDController
from controllers.smc import SMCController
from planners.types import RobotLimits

TARGETS = [(1.0, 0.0, 0.0), (0.0, -1.0, 0.5)]
DTS = [0.05, 0.1, 0.25]
CASES = {
    "pid": lambda **kw: get_controller("pid", **kw),
    "lqr": lambda **kw: get_controller("lqr", **kw),
    "lqr+I": lambda **kw: get_controller("lqr", integral_action=True, **kw),
    "smc": lambda **kw: get_controller("smc", **kw),
    "mrac": lambda **kw: get_controller("mrac", **kw),
}
BIG = RobotLimits(v_max=1e3, w_max=1e3, a_max=1e3, alpha_max=1e3)   # effectively unlimited actuation / speed


def simulate(ctrl, target, dt, duration, params=NOMINAL_PLANT, limits=None, twist0=None):
    """Close the loop on an unbatched ``PlanarBody``; ``target`` is a twist or ``callable(t) -> twist``.

    Returns ``(twists, controls)`` with ``twists[k]`` the twist after ``k`` steps (so ``twists[0]`` is the start).
    """
    body = PlanarBody(params=params, limits=limits, twist0=twist0)
    ctrl.reset()
    twists = [body.twist.copy()]
    controls = []
    for k in range(int(round(duration / dt))):
        tgt = target(k * dt) if callable(target) else target
        u = ctrl.step(tgt, body.twist, dt)
        body.step(u, dt)
        twists.append(body.twist.copy())
        controls.append(u)
    return np.array(twists), np.array(controls)


def err_norm(twists, target):
    return np.linalg.norm(np.asarray(target, dtype=float) - twists, axis=-1)


def chattering(u):
    """Sum of ``|delta u|`` over a control sequence ``[n, 3]`` (total variation of the input)."""
    return float(np.abs(np.diff(u, axis=0)).sum())


# ---------------------------------------------------------------------------------------------------------------------
# common criteria (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 5)
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name,cls", [("pid", PIDController), ("lqr", LQRController), ("smc", SMCController),
                                      ("mrac", MRACController)])
def test_registry_names_and_types(name, cls):
    c = controllers.get_controller(name)
    assert type(c) is cls and c.name == name == cls.name and isinstance(c, BaseController)
    assert name in controllers.available_controllers()


@pytest.mark.parametrize("case", list(CASES))
@pytest.mark.parametrize("dt", DTS)
@pytest.mark.parametrize("target", TARGETS)
def test_converges_on_nominal_plant_within_3s(case, dt, target):
    twists, _ = simulate(CASES[case](), target, dt, 5.0)
    err = err_norm(twists, target)
    k3 = int(round(3.0 / dt))
    assert err[k3:].max() < 0.05, f"{case} dt={dt}: |e|(3 s) = {err[k3]:.4g}, max over 3..5 s = {err[k3:].max():.4g}"


def _random_fleet(seed, n):
    rng = np.random.default_rng(seed)
    params = [PlantParams(gain=tuple(rng.uniform(0.5, 1.5, 3)), damping=tuple(rng.uniform(0.2, 0.5, 3)),
                          disturbance=tuple(rng.uniform(-0.5, 0.5, 3))) for _ in range(n)]
    targets = rng.uniform(-3.0, 3.0, (12, n, 3))            # piecewise constant every 8 steps
    twist0 = rng.uniform(-1.0, 1.0, (n, 3))
    return params, targets, twist0


@pytest.mark.parametrize("case", list(CASES))
def test_batch_matches_independent_runs(case):
    n, dt, steps = 5, 0.05, 96
    lim = RobotLimits(a_max=3.0, alpha_max=4.0)             # small enough that the saturation branches are exercised
    params, targets, twist0 = _random_fleet(7, n)
    batch_ctrl = CASES[case](limits=lim)
    batch_ctrl.reset(n)
    solo = [CASES[case](limits=lim) for _ in range(n)]
    bodies_b = [PlanarBody(params=p, limits=lim, twist0=w) for p, w in zip(params, twist0)]
    bodies_s = [PlanarBody(params=p, limits=lim, twist0=w) for p, w in zip(params, twist0)]
    saturated = 0
    for k in range(steps):
        tgt = targets[k // 8]
        u_b = batch_ctrl.step(tgt, np.stack([b.twist for b in bodies_b]), dt)
        assert u_b.shape == (n, 3)
        saturated += int(np.any(np.linalg.norm(u_b[:, :2], axis=1) > lim.a_max - 1e-9))
        for i in range(n):
            u_s = solo[i].step(tgt[i], bodies_s[i].twist, dt)
            assert u_s.shape == (3,)
            np.testing.assert_allclose(u_b[i], u_s, rtol=1e-12, atol=1e-12, err_msg=f"{case} agent {i} step {k}")
            bodies_b[i].step(u_b[i], dt)
            bodies_s[i].step(u_s, dt)
    assert saturated > 5, "scenario never saturated the actuators"


@pytest.mark.parametrize("case", list(CASES))
def test_limits_are_respected(case):
    lim = RobotLimits(a_max=2.0, alpha_max=3.0)
    rng = np.random.default_rng(3)
    ctrl = CASES[case](limits=lim)
    ctrl.reset(16)
    body = PlanarBody(batch=16, limits=lim)
    for _ in range(60):
        tgt = rng.uniform(-50.0, 50.0, (16, 3))
        u = ctrl.step(tgt, body.twist, 0.1)
        assert np.all(np.linalg.norm(u[:, :2], axis=1) <= lim.a_max + 1e-9)
        assert np.all(np.abs(u[:, 2]) <= lim.alpha_max + 1e-12)
        assert np.all(np.isfinite(u))
        body.step(u, 0.1)
    # the default limits apply when none are given
    u = CASES[case]().step((1e3, 1e3, 1e3), (0.0, 0.0, 0.0), 0.1)
    d = RobotLimits()
    assert np.linalg.norm(u[:2]) == pytest.approx(d.a_max) and abs(u[2]) == pytest.approx(d.alpha_max)


@pytest.mark.parametrize("case", list(CASES))
def test_reset_clears_state_and_batch_size_is_enforced(case):
    rng = np.random.default_rng(5)
    target, current = rng.uniform(-1, 1, 3), rng.uniform(-1, 1, 3)
    fresh = CASES[case]().step(target, current, 0.1)

    ctrl = CASES[case]()
    for _ in range(30):                                      # build up integrators / adapted gains / filters
        ctrl.step(rng.uniform(-2, 2, 3), rng.uniform(-2, 2, 3), 0.1)
    if case != "lqr":                                        # plain LQR is a static feedback: no state to clear
        assert not np.array_equal(ctrl.step(target, current, 0.1), fresh), "test needs a controller with state"
    ctrl.reset()
    np.testing.assert_array_equal(ctrl.step(target, current, 0.1), fresh)

    ctrl.reset(batch_size=4)
    out = ctrl.step(np.tile(target, (4, 1)), np.tile(current, (4, 1)), 0.1)
    assert out.shape == (4, 3)
    np.testing.assert_array_equal(out, np.tile(fresh, (4, 1)))
    with pytest.raises(ValueError):
        ctrl.step(np.zeros((3, 3)), np.zeros((3, 3)), 0.1)   # batch size changed without reset
    with pytest.raises(ValueError):
        ctrl.step(target, current, 0.1)                      # unbatched (B=1) after a B=4 reset
    ctrl.reset()                                             # reset(None) lets the next call decide the size
    assert ctrl.step(np.zeros((3, 3)), np.zeros((3, 3)), 0.1).shape == (3, 3)
    ctrl.reset(1)
    assert ctrl.step(target, current, 0.1).shape == (3,)     # unbatched input is a batch of one


@pytest.mark.parametrize("case", list(CASES))
def test_shapes_validation_and_input_immutability(case):
    ctrl = CASES[case]()
    t, c = np.array([1.0, -2.0, 0.5]), np.array([0.3, 0.1, -0.2])
    t0, c0 = t.copy(), c.copy()
    assert ctrl.step(t, c, 0.1).shape == (3,)
    np.testing.assert_array_equal(t, t0)
    np.testing.assert_array_equal(c, c0)
    ctrl.reset()
    assert ctrl.step([1, 0, 0], [0, 0, 0], 0.1).shape == (3,)   # plain lists are accepted
    for bad in (np.zeros(2), np.zeros((2, 2)), np.zeros((2, 3, 3))):
        with pytest.raises(ValueError):
            ctrl.step(bad, bad, 0.1)
    with pytest.raises(ValueError):
        ctrl.step(np.zeros(3), np.zeros((1, 3)), 0.1)
    for bad_dt in (0.0, -0.1, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            ctrl.step(t, c, bad_dt)


@pytest.mark.parametrize("case", list(CASES))
def test_deterministic_across_instances(case):
    runs = [simulate(CASES[case](), (1.0, -1.0, 0.5), 0.1, 3.0, params=PlantParams(gain=(0.7,) * 3))[1] for _ in range(2)]
    np.testing.assert_array_equal(runs[0], runs[1])


# ---------------------------------------------------------------------------------------------------------------------
# PID
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("dt", [0.05, 0.25])
def test_pid_zero_steady_state_error_under_constant_disturbance(dt):
    plant = PlantParams(disturbance=(0.6, -0.4, 0.3))
    target = (1.0, -0.5, 0.4)
    pid = err_norm(simulate(PIDController(), target, dt, 10.0, params=plant)[0], target)
    p_only = err_norm(simulate(PIDController(ki=0.0, kd=0.0), target, dt, 10.0, params=plant)[0], target)
    assert pid[-1] < 1e-3, f"PID steady-state error {pid[-1]:.3g}"
    assert p_only[-1] > 0.05, f"P-only steady-state error {p_only[-1]:.3g} (the disturbance must matter)"


def test_pid_anti_windup_prevents_integral_windup_during_saturation(record_property):
    lim = RobotLimits(a_max=1.0, alpha_max=1.0)
    target = (2.0, 0.0, 1.5)
    dt = 0.05
    results = {}
    for label, anti in (("anti-windup", True), ("naive", False)):
        ctrl = PIDController(limits=lim, anti_windup=anti)
        body = PlanarBody(limits=lim)
        peak = np.zeros(3)
        i_term = np.zeros(3)
        for _ in range(int(15.0 / dt)):
            body.step(ctrl.step(target, body.twist, dt), dt)
            peak = np.maximum(peak, body.twist - np.asarray(target))
            i_term = np.maximum(i_term, np.abs(ctrl.ki * ctrl.integral[0]))
        results[label] = dict(overshoot=peak.max(), i_term=i_term.max(), final_err=np.linalg.norm(target - body.twist))
    a, n = results["anti-windup"], results["naive"]
    record_property("pid_overshoot_antiwindup_vs_naive", (float(a["overshoot"]), float(n["overshoot"])))
    print(f"[pid windup] anti-windup {a}  naive {n}")
    assert n["overshoot"] > 0.3, "the naive integrator must wind up in this scenario"
    assert n["i_term"] > 2 * lim.a_max, "the naive integral term must exceed the actuator range"
    assert a["overshoot"] < 0.02
    assert a["i_term"] <= lim.a_max + 1e-9
    assert a["final_err"] < 0.05


def test_pid_integral_term_is_clamped_even_without_saturation():
    plant = PlantParams(gain=(0.0, 0.0, 0.0), damping=(0.0, 0.0, 0.0))     # error never shrinks
    ctrl = PIDController(kp=0.1, ki=6.0, kd=0.0, integral_limit=(1.0, 2.0, 3.0))
    naive = PIDController(kp=0.1, ki=6.0, kd=0.0, anti_windup=False)
    body = PlanarBody(params=plant)
    for _ in range(200):
        ctrl.step((0.5, 0.5, 0.5), body.twist, 0.1)
        naive.step((0.5, 0.5, 0.5), body.twist, 0.1)
    np.testing.assert_allclose(6.0 * ctrl.integral[0], [1.0, 2.0, 3.0])
    assert np.all(6.0 * naive.integral[0] > 50.0)


def test_pid_derivative_on_measurement_gives_no_kick_on_target_steps():
    dt = 0.1
    a, b = PIDController(kp=0.0, ki=0.0, kd=1.0), PIDController(kp=0.0, ki=0.0, kd=1.0)
    meas = [(0.0, 0.0, 0.0), (0.2, 0.0, 0.0), (0.5, 0.1, 0.0), (0.6, 0.2, 0.1)]
    for m, tgt in zip(meas, [(0, 0, 0), (5, -5, 5), (5, -5, 5), (-9, 9, 9)]):
        ua = a.step(tgt, m, dt)
        ub = b.step((0, 0, 0), m, dt)
        np.testing.assert_array_equal(ua, ub)                # the target never reaches the derivative term
    assert np.linalg.norm(ua) > 0.0
    p = PIDController(kp=2.0, ki=0.0, kd=50.0)               # a target step moves the output by exactly kp * step
    u0 = p.step((0, 0, 0), (0.3, 0.3, 0.3), dt)
    u1 = p.step((1, 0, 0), (0.3, 0.3, 0.3), dt)
    np.testing.assert_allclose(u1 - u0, [2.0, 0.0, 0.0], atol=1e-12)


def test_pid_derivative_filter_is_first_order():
    dt, tau = 0.1, 0.3
    alpha = dt / (tau + dt)
    ctrl = PIDController(kp=0.0, ki=0.0, kd=1.0, tau_d=tau, limits=RobotLimits(a_max=1e3, alpha_max=1e3))
    assert ctrl.step((0, 0, 0), (0, 0, 0), dt)[0] == 0.0     # first sample: no previous measurement
    d = 0.0
    for k in range(6):
        d = (1.0 - alpha) * d + alpha * (1.0 / dt if k == 0 else 0.0)
        u = ctrl.step((0, 0, 0), (1, 1, 1), dt)               # measurement steps 0 -> 1 once, then holds
        np.testing.assert_allclose(u, [-d] * 3, rtol=1e-12)
    raw = PIDController(kp=0.0, ki=0.0, kd=1.0, tau_d=0.0, limits=RobotLimits(a_max=1e3, alpha_max=1e3))
    raw.step((0, 0, 0), (0, 0, 0), dt)
    np.testing.assert_allclose(raw.step((0, 0, 0), (1, 1, 1), dt), [-1.0 / dt] * 3)


def test_pid_per_axis_gains():
    ctrl = PIDController(kp=(1.0, 2.0, 3.0), ki=0.0, kd=0.0)
    np.testing.assert_allclose(ctrl.step((1, 1, 1), (0, 0, 0), 0.1), [1.0, 2.0, 3.0])
    with pytest.raises(ValueError):
        PIDController(kp=(1.0, 2.0))
    with pytest.raises(ValueError):
        PIDController(tau_d=-1.0)


# ---------------------------------------------------------------------------------------------------------------------
# LQR
# ---------------------------------------------------------------------------------------------------------------------
def scalar_dare(a, b, q, r):
    """Closed-form positive root of b^2 P^2 + (r (1 - a^2) - q b^2) P - q r = 0."""
    lin = r * (1.0 - a * a) - q * b * b
    return (-lin + np.sqrt(lin * lin + 4.0 * b * b * q * r)) / (2.0 * b * b)


def test_solve_dare_matches_scalar_closed_form_and_satisfies_the_equation():
    rng = np.random.default_rng(11)
    for _ in range(50):
        a, b = rng.uniform(0.5, 1.2), rng.uniform(0.02, 1.0)
        q, r = 10.0 ** rng.uniform(-3, 1), 10.0 ** rng.uniform(-3, 1)
        P, K = solve_dare([[a]], [[b]], [[q]], [[r]])
        assert P[0, 0] == pytest.approx(scalar_dare(a, b, q, r), rel=1e-9)
        assert abs(a - b * K[0, 0]) < 1.0
    # 2-state (integral-augmented) case: residual of the DARE and stabilising closed loop
    A, B = np.array([[0.985, 0.0], [0.05, 1.0]]), np.array([[0.05], [0.0]])
    Q, R = 0.05 * np.diag([1.0, 9.0]), np.array([[0.05 * 0.05]])
    P, K = solve_dare(A, B, Q, R)
    residual = Q + A.T @ P @ A - A.T @ P @ B @ np.linalg.solve(R + B.T @ P @ B, B.T @ P @ A) - P
    assert np.abs(residual).max() < 1e-10
    assert np.abs(np.linalg.eigvals(A - B @ K)).max() < 1.0
    assert np.all(np.linalg.eigvalsh(P) > 0.0)


def _plant_model(gain, damping, dt, q, r, qi=None):
    """Independent construction of the documented nominal model of one axis (test-side, not from the controller)."""
    a, b = 1.0 - damping * dt, gain * dt
    if qi is None:
        return np.array([[a]]), np.array([[b]]), np.array([[q * dt]]), np.array([[r * dt]])
    return (np.array([[a, 0.0], [dt, 1.0]]), np.array([[b], [0.0]]), dt * np.diag([q, qi]), np.array([[r * dt]]))


def _infinite_horizon_cost(A, B, Q, R, K, x0):
    Acl = A - B @ K
    if np.abs(np.linalg.eigvals(Acl)).max() >= 1.0:
        return np.inf
    n = A.shape[0]
    M = Q + K.T @ R @ K
    P = np.linalg.solve(np.eye(n * n) - np.kron(Acl.T, Acl.T), M.reshape(-1)).reshape(n, n)
    return float(x0 @ P @ x0)


@pytest.mark.parametrize("integral", [False, True])
def test_lqr_gain_is_optimal_on_the_nominal_model(integral):
    """The LQR gain has a lower infinite-horizon cost than randomly perturbed gains (200 designs x perturbations)."""
    rng = np.random.default_rng(21 + integral)
    n_checked = 0
    for _ in range(40):
        gain, damp = rng.uniform(0.4, 2.0, 3), rng.uniform(0.0, 1.0, 3)
        dt = rng.choice([0.05, 0.1, 0.25])
        Q, R, Qi = 10.0 ** rng.uniform(-1, 1), 10.0 ** rng.uniform(-2.5, 0), 10.0 ** rng.uniform(-1, 1)
        ctrl = LQRController(plant=PlantParams(gain=tuple(gain), damping=tuple(damp)), Q=Q, R=R, Qi=Qi,
                             integral_action=integral)
        Kall = ctrl.gain(dt)
        for axis in range(3):
            A, B, Qd, Rd = _plant_model(gain[axis], damp[axis], dt, Q, R, Qi if integral else None)
            K = Kall[axis][None, :]
            # the controller's model is the documented one
            for got, want in zip(ctrl.model(dt, axis), (A, B, Qd, Rd)):
                np.testing.assert_allclose(got, want, rtol=1e-12, atol=1e-15)
            x0 = rng.normal(size=A.shape[0])
            j_star = _infinite_horizon_cost(A, B, Qd, Rd, K, x0)
            assert j_star == pytest.approx(x0 @ ctrl.riccati(dt)[axis] @ x0, rel=1e-7)
            for _ in range(5):
                scale = rng.choice([-1.0, 1.0]) * rng.uniform(0.03, 0.5)
                Kp = K * (1.0 + scale) if rng.random() < 0.5 else K + rng.normal(size=K.shape) * scale * np.abs(K).max()
                assert j_star < _infinite_horizon_cost(A, B, Qd, Rd, Kp, x0), (axis, dt, scale)
                n_checked += 1
    assert n_checked == 40 * 3 * 5


def test_lqr_optimality_in_closed_loop_simulation(record_property):
    """Same statement through PlanarBody: the controller's simulated cost equals x0' P x0 and beats perturbed gains."""
    dt, q, r = 0.1, 2.0, 0.1
    target = np.array([1.0, -1.0, 0.5])
    ctrl = LQRController(Q=q, R=r, limits=BIG)
    K = ctrl.gain(dt)[:, 0]
    u_eq = 0.3 * target                                       # damping / gain * target

    def cost(u, twists):
        x, w = twists[:-1] - target, u - u_eq
        return float(dt * (q * x * x + r * w * w).sum())

    twists, u = simulate(ctrl, target, dt, 30.0, limits=BIG)
    j_ctrl = cost(u, twists)
    j_theory = float(sum(ctrl.riccati(dt)[i][0, 0] * target[i] ** 2 for i in range(3)))
    assert j_ctrl == pytest.approx(j_theory, rel=1e-6)
    worse = []
    for scale in (0.5, 0.8, 0.95, 1.05, 1.25, 2.0):           # hand-rolled loop with a scaled gain on the same plant
        body = PlanarBody(limits=BIG)
        tw, us = [body.twist.copy()], []
        for _ in range(300):
            uk = u_eq - scale * K * (body.twist - target)
            body.step(uk, dt)
            us.append(uk)
            tw.append(body.twist.copy())
        worse.append(cost(np.array(us), np.array(tw)))
    record_property("lqr_cost_optimal_vs_perturbed", (j_ctrl, worse))
    print(f"[lqr cost] optimal {j_ctrl:.6g}, scaled gains {np.round(worse, 6).tolist()}")
    assert all(j_ctrl < w for w in worse)
    # scale = 1.0 reproduces the controller exactly (the hand-rolled loop really is the controller's law)
    np.testing.assert_allclose(u, np.array([u_eq - K * (tw - target) for tw in twists[:-1]]), rtol=1e-12, atol=1e-12)


def test_lqr_step_equals_the_documented_law_with_and_without_integral():
    dt = 0.1
    plant = PlantParams(gain=(0.8, 1.2, 1.0), damping=(0.3, 0.5, 0.1))
    rng = np.random.default_rng(2)
    for integral in (False, True):
        ctrl = LQRController(plant=plant, integral_action=integral, limits=BIG)
        K = ctrl.gain(dt)
        z = np.zeros(3)
        u_eq_scale = np.array(plant.damping) / np.array(plant.gain)
        for _ in range(40):
            t, c = rng.uniform(-1, 1, 3), rng.uniform(-1, 1, 3)
            x = c - t
            want = u_eq_scale * t - K[:, 0] * x - (K[:, 1] * z if integral else 0.0)
            np.testing.assert_allclose(ctrl.step(t, c, dt), want, rtol=1e-12, atol=1e-12)
            z = z + dt * x


def test_lqr_q_and_r_weights_shape_the_response():
    dt = 0.05
    target = (1.0, 0.0, 0.0)

    def run(**kw):
        ctrl = LQRController(**kw)
        twists, u = simulate(ctrl, target, dt, 3.0)
        rise = int(np.argmax(twists[:, 0] >= 0.9)) * dt
        return ctrl.gain(dt)[0, 0], rise, np.abs(u[:, 0]).max()

    k_lo, rise_lo, peak_lo = run(Q=0.5, R=0.05)
    k_hi, rise_hi, peak_hi = run(Q=8.0, R=0.05)               # heavier state weight: stiffer, faster, more effort
    k_cheap, rise_cheap, peak_cheap = run(Q=1.0, R=0.01)
    k_costly, rise_costly, peak_costly = run(Q=1.0, R=1.0)    # heavier control weight: gentler, slower, less effort
    assert k_hi > k_lo and rise_hi < rise_lo and peak_hi > peak_lo
    assert k_cheap > k_costly and rise_cheap < rise_costly and peak_cheap > peak_costly
    assert rise_costly > 2.0 * rise_cheap
    with pytest.raises(ValueError):
        LQRController(R=0.0)
    with pytest.raises(ValueError):
        LQRController(Q=(1.0, 2.0))


def test_lqr_integral_action_removes_steady_state_error():
    plant = PlantParams(gain=(0.7, 0.7, 0.7), damping=(0.6, 0.6, 0.6), disturbance=(0.5, -0.4, 0.3))
    target = (1.0, -0.5, 0.4)
    plain = err_norm(simulate(LQRController(), target, 0.1, 10.0, params=plant)[0], target)
    integ = err_norm(simulate(LQRController(integral_action=True), target, 0.1, 10.0, params=plant)[0], target)
    assert plain[-1] > 0.05, f"plain LQR steady-state error {plain[-1]:.3g} (mismatch must matter)"
    assert integ[-1] < 1e-3, f"LQR with integral action steady-state error {integ[-1]:.3g}"


def test_lqr_integral_state_is_bounded_while_the_actuator_saturates():
    lim = RobotLimits(a_max=1.0, alpha_max=1.0)
    ctrl = LQRController(integral_action=True, limits=lim)
    body = PlanarBody(limits=lim)
    kz = np.abs(ctrl.gain(0.05)[:, 1])
    peak_term, peak_over = np.zeros(3), np.zeros(3)
    for _ in range(300):
        body.step(ctrl.step((2.0, 0.0, 1.5), body.twist, 0.05), 0.05)
        peak_term = np.maximum(peak_term, kz * np.abs(ctrl.integral[0]))
        peak_over = np.maximum(peak_over, body.twist - np.array([2.0, 0.0, 1.5]))
    assert np.all(peak_term <= lim.a_max + 1e-9)
    assert peak_over.max() < 0.05, f"overshoot {peak_over.max():.3g}"
    assert np.linalg.norm(body.twist - np.array([2.0, 0.0, 1.5])) < 0.05


def test_lqr_gain_is_cached_per_dt_and_designed_on_the_nominal_model(monkeypatch):
    calls = []
    real = lqr_module.solve_dare
    monkeypatch.setattr(lqr_module, "solve_dare", lambda *a, **k: calls.append(1) or real(*a, **k))
    ctrl = LQRController(plant=PlantParams(gain=(2.0, 1.0, 0.5), damping=(0.1, 0.3, 0.9)))
    g1 = ctrl.gain(0.1)
    assert ctrl.gain(0.1) is g1 and len(calls) == 3
    for _ in range(5):
        ctrl.step((1, 0, 0), (0, 0, 0), 0.1)
    assert len(calls) == 3, "stepping at a cached dt must not re-solve"
    g2 = ctrl.gain(0.2)
    assert len(calls) == 6 and not np.allclose(g1, g2)
    assert not g1.flags.writeable
    # per-axis nominal gain / damping reach the design
    for axis, (g, d) in enumerate(zip((2.0, 1.0, 0.5), (0.1, 0.3, 0.9))):
        A, B, Q, R = _plant_model(g, d, 0.1, 1.0, 0.05)
        assert g1[axis, 0] == pytest.approx(solve_dare(A, B, Q, R)[1][0, 0], rel=1e-12)
    # on a plant that matches the design the loop converges
    twists, _ = simulate(ctrl, (1.0, -1.0, 0.5), 0.1, 4.0, params=PlantParams(gain=(2.0, 1.0, 0.5), damping=(0.1, 0.3, 0.9)))
    assert err_norm(twists[-1], (1.0, -1.0, 0.5)) < 1e-3


# ---------------------------------------------------------------------------------------------------------------------
# SMC
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("dt", DTS)
def test_smc_error_stays_inside_the_boundary_layer_under_bounded_disturbance(dt):
    dist = np.array([1.0, -0.8, 0.5])                        # |disturbance| < k = 3
    ctrl = SMCController()
    layer = ctrl.boundary_layer(dt)
    assert np.all(layer >= 2.0 * ctrl.k * dt - 1e-12) and np.all(layer >= ctrl.phi)
    body = PlanarBody(params=PlantParams(disturbance=tuple(dist)))
    t_step = 3.0
    s_hist, e_hist, times = [], [], []
    for k in range(int(round(8.0 / dt))):
        t = k * dt
        target = (1.0, 0.0, 0.0) if t < t_step else (-1.0, 0.5, 0.4)
        u = ctrl.step(target, body.twist, dt)
        s_hist.append(ctrl.surface[0].copy())
        e_hist.append(np.asarray(target) - body.twist)
        times.append(t)
        body.step(u, dt)
    s_hist, e_hist, times = np.array(s_hist), np.array(e_hist), np.array(times)
    inside = np.abs(s_hist) <= layer * (1.0 + 1e-9)
    # sliding from the first sample (z starts on the surface) until the target step
    assert inside[times < t_step].all(), f"|s|/phi max {np.abs(s_hist[times < t_step] / layer).max():.3g}"
    # a target step is a reaching phase: outside the layer, the surface is re-entered within (|s0| - phi) / (k - D) + margin
    t_reach = t_step + (2.0 - layer.min()) / (ctrl.k.min() - np.abs(dist).max()) + 3.0 * dt
    late = times >= t_reach
    assert late.any() and inside[late].all(), f"|s|/phi after reaching: {np.abs(s_hist[late] / layer).max():.3g}"
    # inside the layer s' = -(k / phi) s - D settles at s = -phi * D / k, and the error itself vanishes (integral action)
    np.testing.assert_allclose(s_hist[-1], -layer * dist / ctrl.k, atol=1e-3)
    assert np.abs(e_hist[-1]).max() < 1e-3
    assert np.abs(s_hist[0]).max() == 0.0


def test_smc_chattering_metric_boundary_layer_vs_sign_law(record_property):
    dt = 0.05
    plant = PlantParams(disturbance=(1.0, -0.8, 0.5))
    target = (1.0, 0.0, 0.0)
    smooth = simulate(SMCController(), target, dt, 6.0, params=plant)
    hard = simulate(SMCController(phi=1e-9, discrete_layer=False), target, dt, 6.0, params=plant)  # ~ sign(s)
    window = slice(int(2.0 / dt), None)                       # after the transient
    c_smooth, c_hard = chattering(smooth[1][window]), chattering(hard[1][window])
    e_smooth = err_norm(smooth[0][-1], target)
    e_hard = err_norm(hard[0][-1], target)
    record_property("smc_chattering_sum_abs_du", {"boundary_layer": c_smooth, "sign": c_hard})
    print(f"[smc chattering] dt={dt}: sum|du| boundary layer = {c_smooth:.4g}, sign law = {c_hard:.4g}; "
          f"final error {e_smooth:.3g} vs {e_hard:.3g}")
    assert c_hard > 100.0, "the sign law must chatter in this sampled loop"
    assert c_smooth < 0.01 * c_hard
    assert c_smooth < 0.1 * float(np.abs(smooth[1][window]).sum() + 1.0)      # and is small in absolute terms
    assert e_smooth < 1e-3 < e_hard


@pytest.mark.parametrize("gain", [0.5, 1.5])
@pytest.mark.parametrize("dt", [0.05, 0.1])
def test_smc_is_robust_to_actuator_gain_mismatch(gain, dt):
    target = (1.0, -1.0, 0.5)
    twists, _ = simulate(SMCController(), target, dt, 5.0, params=PlantParams(gain=(gain,) * 3))
    assert err_norm(twists, target)[int(round(3.0 / dt)):].max() < 0.05


def test_smc_parameter_validation_and_surface_definition():
    for bad in (dict(k=0.0), dict(lam=-1.0), dict(phi=0.0), dict(integral_limit=0.0)):
        with pytest.raises(ValueError):
            SMCController(**bad)
    with pytest.raises(ValueError):
        SMCController(plant=PlantParams(gain=(-1.0, 1.0, 1.0)))
    ctrl = SMCController(lam=2.0)
    assert ctrl.surface.shape == (0, 3)
    ctrl.step((1.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.1)
    np.testing.assert_allclose(ctrl.surface[0], 0.0, atol=1e-15)                 # z starts at -e0 / lam: s = 0
    assert ctrl.integral[0, 0] == pytest.approx(-0.5 + 0.1 * 1.0)                 # z += dt * e
    ctrl.step((2.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0.1)                             # target step: s = e + lam * z
    assert ctrl.surface[0, 0] == pytest.approx(2.0 + 2.0 * (-0.4))


# ---------------------------------------------------------------------------------------------------------------------
# MRAC
# ---------------------------------------------------------------------------------------------------------------------
def fixed_gain_baseline(plant, tau_ref, limits=None):
    """Fixed-gain controller from the same nominal design as MRAC: u = theta_r0 * r + theta_v0 * v (test-side)."""
    g0, d0, a_m = np.array(plant.gain), np.array(plant.damping), 1.0 / tau_ref

    class Fixed:
        def reset(self):
            pass

        def step(self, t, c, dt):
            u = (a_m / g0) * np.asarray(t) + ((d0 - a_m) / g0) * np.asarray(c)
            return clip_control(u, limits or RobotLimits())

    return Fixed()


@pytest.mark.parametrize("dt", DTS)
@pytest.mark.parametrize("target", TARGETS)
def test_mrac_on_weak_actuator_beats_the_fixed_gain_design(dt, target, record_property):
    tau_ref = 0.4
    plant = PlantParams(gain=(0.5, 0.5, 0.5))                 # true gain is half the nominal one
    mrac = MRACController(tau_ref=tau_ref)
    base = fixed_gain_baseline(NOMINAL_PLANT, tau_ref)
    e0 = float(np.linalg.norm(target))
    err_m = err_norm(simulate(mrac, target, dt, 8.0, params=plant)[0], target)
    err_b = err_norm(simulate(base, target, dt, 8.0, params=plant)[0], target)
    k = lambda t: int(round(t / dt))                          # noqa: E731
    record_property(f"mrac_final_error_dt{dt}_{target}", (float(err_m[-1]), float(err_b[-1])))
    print(f"[mrac gain 0.5] dt={dt} target={target}: e0={e0:.3f}  MRAC e(3 s)={err_m[k(3)]:.4f} e(8 s)={err_m[-1]:.5f}  "
          f"fixed-gain e(8 s)={err_b[-1]:.4f}")
    a_m = 1.0 / tau_ref
    assert err_b[-1] / e0 == pytest.approx(1.0 - a_m * 0.5 / (a_m * 0.5 + 0.3 * 0.5), abs=2e-3)   # analytic baseline offset
    assert err_m[-1] < 0.02 * e0 < 0.1 * e0                   # well below 0.1 x the initial error
    assert err_m[-1] < 0.1 * err_b[-1]                        # and far below the fixed-gain design
    assert err_m[k(8) - 1] < err_m[k(1.5)]                    # decreasing with time
    assert err_m[k(3):].max() < 0.1 * e0


def test_mrac_gain_baseline_is_the_same_design_as_gamma_zero():
    tau_ref = 0.4
    plant = PlantParams(gain=(0.5, 0.5, 0.5))
    a = simulate(MRACController(tau_ref=tau_ref, gamma=0.0), (1.0, -1.0, 0.5), 0.1, 3.0, params=plant)
    b = simulate(fixed_gain_baseline(NOMINAL_PLANT, tau_ref), (1.0, -1.0, 0.5), 0.1, 3.0, params=plant)
    np.testing.assert_allclose(a[1], b[1], rtol=1e-12, atol=1e-12)


@pytest.mark.parametrize("dt", DTS)
def test_mrac_adapts_to_gain_and_damping_mismatch_per_axis(dt):
    plant = PlantParams(gain=(2.0, 0.5, 0.8), damping=(0.3, 0.6, 0.15))
    target = (1.0, -1.0, 0.5)
    ctrl = MRACController()
    twists, _ = simulate(ctrl, target, dt, 8.0, params=plant)
    err = err_norm(twists, target)
    base = err_norm(simulate(fixed_gain_baseline(NOMINAL_PLANT, 0.4), target, dt, 8.0, params=plant)[0], target)
    assert err[-1] < 0.02 * np.linalg.norm(target)
    assert err[-1] < 0.25 * base[-1]
    assert np.abs(err[int(round(3.0 / dt)):]).max() < 0.2 * np.linalg.norm(target)


def test_mrac_on_the_nominal_plant_equals_the_reference_model_and_does_not_adapt():
    dt = 0.1
    ctrl = MRACController()
    body = PlanarBody()
    target = (1.0, -1.0, 0.5)
    worst = 0.0
    for _ in range(60):
        body.step(ctrl.step(target, body.twist, dt), dt)
        worst = max(worst, np.abs(body.twist - ctrl.reference[0]).max())
    th_r0, th_v0 = ctrl.nominal_theta
    assert worst < 1e-12, f"plant vs reference model {worst:.3g}"
    np.testing.assert_allclose(ctrl.theta_r[0], th_r0, atol=1e-10)
    np.testing.assert_allclose(ctrl.theta_v[0], th_v0, atol=1e-10)
    np.testing.assert_allclose(th_r0, 2.5)                    # a_m / g = 1 / 0.4
    np.testing.assert_allclose(th_v0, 0.3 - 2.5)              # (d - a_m) / g


def test_mrac_gains_stay_inside_the_projection_box():
    lim = RobotLimits(a_max=1e3, alpha_max=1e3, v_max=1e3, w_max=1e3)
    ctrl = MRACController(gamma=500.0, sigma=0.0, limits=lim)
    r_lo, r_hi, v_lo, v_hi = ctrl.theta_bounds
    hit_bound = False
    for gain in (-1.0, 40.0, 0.02):                          # wrong sign, far too strong, far too weak
        body = PlanarBody(params=PlantParams(gain=(gain,) * 3), limits=lim)
        ctrl.reset()
        for k in range(200):
            body.step(ctrl.step((1.0, -1.0, 0.5), body.twist, 0.05), 0.05)
            th_r, th_v = ctrl.theta_r[0], ctrl.theta_v[0]
            assert np.all(np.isfinite(th_r)) and np.all(np.isfinite(th_v)) and np.all(np.isfinite(body.twist))
            assert np.all(th_r >= r_lo) and np.all(th_r <= r_hi) and np.all(th_v >= v_lo) and np.all(th_v <= v_hi)
            hit_bound |= bool(np.any((th_r == r_lo) | (th_r == r_hi) | (th_v == v_lo) | (th_v == v_hi)))
    assert hit_bound, "the scenario must actually drive the gains into the box"
    np.testing.assert_allclose(r_lo, 2.5 / 4.0)
    np.testing.assert_allclose(r_hi, 2.5 * 4.0)


def test_mrac_sigma_modification_leaks_gains_towards_the_nominal_design():
    dt, sigma = 0.1, 0.5
    plant = PlantParams(gain=(0.5, 0.5, 0.5))
    target = (1.0, -1.0, 0.5)
    for s in (sigma, 0.0):
        ctrl = MRACController(sigma=s)
        simulate(ctrl, target, dt, 2.0, params=plant)
        th_r0, th_v0 = ctrl.nominal_theta
        before_r, before_v = ctrl.theta_r[0].copy(), ctrl.theta_v[0].copy()
        assert np.abs(before_r - th_r0).max() > 0.5, "gains must have adapted"
        ctrl.step(target, ctrl.reference[0], dt)              # twist == reference model: e_m = 0, only the leak acts
        after_r, after_v = ctrl.theta_r[0], ctrl.theta_v[0]
        np.testing.assert_allclose(after_r - th_r0, (1.0 - dt * s) * (before_r - th_r0), rtol=1e-12, atol=1e-14)
        np.testing.assert_allclose(after_v - th_v0, (1.0 - dt * s) * (before_v - th_v0), rtol=1e-12, atol=1e-14)


def test_mrac_gains_are_kept_per_agent_and_adaptation_freezes_while_saturated():
    dt, n = 0.1, 3
    gains = (0.5, 1.0, 2.0)
    ctrl = MRACController()
    ctrl.reset(n)
    bodies = [PlanarBody(params=PlantParams(gain=(g,) * 3)) for g in gains]
    for _ in range(40):
        u = ctrl.step(np.tile((1.0, -1.0, 0.5), (n, 1)), np.stack([b.twist for b in bodies]), dt)
        for b, uk in zip(bodies, u):
            b.step(uk, dt)
    th_r = ctrl.theta_r[:, 0]
    assert th_r[0] > th_r[1] > th_r[2]                        # weaker actuator -> larger feedforward gain
    np.testing.assert_allclose(th_r[1], 2.5, atol=1e-9)       # the nominal agent did not adapt
    for i, body in enumerate(bodies):                         # every agent ended up on its reference model
        assert np.abs(body.twist - ctrl.reference[i]).max() < 0.02

    lim = RobotLimits(a_max=0.5, alpha_max=0.5)               # actuator saturated all the time
    sat = MRACController(limits=lim)
    body = PlanarBody(limits=lim)
    for _ in range(100):
        body.step(sat.step((2.0, 0.0, 0.0), body.twist, dt), dt)
    np.testing.assert_allclose(sat.theta_r[0], sat.nominal_theta[0], atol=1e-12)  # no parameter windup
    np.testing.assert_allclose(sat.theta_v[0], sat.nominal_theta[1], atol=1e-12)


def test_mrac_parameter_validation():
    for bad in (dict(tau_ref=0.0), dict(gamma=-1.0), dict(sigma=-0.1), dict(gain_ratio=0.5)):
        with pytest.raises(ValueError):
            MRACController(**bad)
    with pytest.raises(ValueError):
        MRACController(plant=PlantParams(gain=(0.0, 1.0, 1.0)))
