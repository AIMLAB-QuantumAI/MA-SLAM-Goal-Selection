"""Tests of the learning-style controllers: DRL (analytic-initialised MLP), GP (online residual GP), Diffusion policy.

None of these controllers is trained here, so nothing below claims learned performance: the tests check the structure,
the analytic initialisations (closed loop on the nominal plant, exactness of the closed-form noise predictor, accuracy of
the P-law approximation), the online GP against an independent reference implementation, determinism and batching.
"""
import time

import numpy as np
import pytest

import controllers
import controllers.diffusion as diffusion_module
from controllers.diffusion import DiffusionPolicyController
from controllers.drl import DRLController, p_law
from controllers.gp import GPController
from controllers.plant import NOMINAL_PLANT, PlanarBody, PlantParams, clip_control
from planners.types import RobotLimits

NAMES = ("drl", "gp", "diffusion")
DOC_TARGETS = ((1.0, 0.0, 0.0), (0.0, -1.0, 0.5))          # docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 5
ACC = np.array([8.0, 8.0, 12.0])                             # default (a_max, a_max, alpha_max)
HEAVY = PlantParams(damping=(1.2, 1.2, 1.2))                 # damping 0.3 -> 1.2


def run_loop(ctrl, target, *, plant=NOMINAL_PLANT, dt=0.05, horizon=6.0, batch=None, twist0=None):
    """Close the loop on ``PlanarBody``; returns the error norms and the controls, one row per step."""
    body = PlanarBody(batch=batch, params=plant, twist0=twist0)
    ctrl.reset(batch)
    target = np.broadcast_to(np.asarray(target, dtype=float), body.twist.shape).copy()
    errs, us = [], []
    for _ in range(int(round(horizon / dt))):
        u = ctrl.step(target, body.twist, dt)
        body.step(u, dt)
        errs.append(np.linalg.norm(body.twist - target, axis=-1))
        us.append(u)
    return np.array(errs), np.array(us)


def after(errs, dt, t0=3.0):
    """Error norms from time ``t0`` on."""
    return errs[int(round(t0 / dt)) - 1:]


def within_limits(u, limits=RobotLimits()):
    u = np.asarray(u)
    return bool(np.all(np.linalg.norm(u[..., :2], axis=-1) <= limits.a_max + 1e-9) and np.all(np.abs(u[..., 2]) <= limits.alpha_max + 1e-9))


# -- registry and common contract ------------------------------------------------------------------------------------
@pytest.mark.parametrize("name,cls", [("drl", DRLController), ("gp", GPController), ("diffusion", DiffusionPolicyController)])
def test_registry_returns_the_documented_classes(name, cls):
    ctrl = controllers.get_controller(name)
    assert isinstance(ctrl, cls) and type(ctrl).name == name and ctrl.name == name
    assert name in controllers.available_controllers()


@pytest.mark.parametrize("name", NAMES)
def test_shapes_bounds_and_input_immutability(name):
    rng = np.random.default_rng(3)
    ctrl = controllers.get_controller(name)
    t = rng.normal(0, 30.0, (7, 3))                      # far beyond the limits on purpose
    c = rng.normal(0, 30.0, (7, 3))
    t0, c0 = t.copy(), c.copy()
    u = ctrl.step(t, c, 0.05)
    assert u.shape == (7, 3) and np.all(np.isfinite(u)) and within_limits(u)
    assert np.array_equal(t, t0) and np.array_equal(c, c0)
    single = controllers.get_controller(name).step(t[0], c[0], 0.05)
    assert single.shape == (3,) and within_limits(single)


@pytest.mark.parametrize("name", NAMES)
def test_batch_size_change_raises_and_reset_clears(name):
    ctrl = controllers.get_controller(name)
    ctrl.step(np.ones((4, 3)), np.zeros((4, 3)), 0.05)
    with pytest.raises(ValueError, match="batch size"):
        ctrl.step(np.ones((5, 3)), np.zeros((5, 3)), 0.05)
    with pytest.raises(ValueError, match="batch size"):
        ctrl.step(np.ones(3), np.zeros(3), 0.05)
    ctrl.reset()
    assert ctrl.step(np.ones((5, 3)), np.zeros((5, 3)), 0.05).shape == (5, 3)
    ctrl.reset(2)
    with pytest.raises(ValueError, match="batch size"):
        ctrl.step(np.ones((3, 3)), np.zeros((3, 3)), 0.05)
    assert ctrl.step(np.ones((2, 3)), np.zeros((2, 3)), 0.05).shape == (2, 3)
    with pytest.raises(ValueError):
        ctrl.reset(0)


@pytest.mark.parametrize("name", NAMES)
def test_invalid_arguments_are_rejected(name):
    ctrl = controllers.get_controller(name)
    with pytest.raises(ValueError):
        ctrl.step(np.zeros(3), np.zeros(4), 0.05)
    with pytest.raises(ValueError):
        ctrl.step(np.zeros((2, 2)), np.zeros((2, 2)), 0.05)
    for bad_dt in (0.0, -0.1, float("nan")):
        with pytest.raises(ValueError):
            ctrl.step(np.zeros(3), np.zeros(3), bad_dt)
    with pytest.raises(ValueError):
        controllers.get_controller(name, kp=-1.0)


@pytest.mark.parametrize("name", NAMES)
def test_custom_limits_are_respected(name):
    lim = RobotLimits(v_max=2.0, w_max=1.0, a_max=3.0, alpha_max=4.0)
    ctrl = controllers.get_controller(name, limits=lim)
    u = ctrl.step(np.full((5, 3), 50.0), np.zeros((5, 3)), 0.05)
    assert within_limits(u, lim) and np.linalg.norm(u[:, :2], axis=1).max() > 2.9


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("dt", (0.02, 0.05, 0.1, 0.25))
def test_nominal_plant_converges_for_the_docs_targets(name, dt):
    """Acceptance: error norm < 0.05 within 3 s on the nominal plant (checked from t = 3 s to 6 s), for several dt."""
    for target in DOC_TARGETS:
        for seed in ((0, 1, 2) if name == "diffusion" else (0,)):
            errs, us = run_loop(controllers.get_controller(name, seed=seed), target, dt=dt)
            tail = after(errs, dt)
            assert tail.max() < 0.05, (name, dt, target, seed, tail.max())
            assert within_limits(us)


@pytest.mark.parametrize("name", NAMES)
def test_the_nominal_model_argument_is_used(name):
    """The reference law follows the *nominal* plant (gain 0.5, damping 0.6): on that plant the loop converges."""
    plant = PlantParams(gain=(0.5, 0.5, 0.5), damping=(0.6, 0.6, 0.6))
    for target in DOC_TARGETS:
        errs, _ = run_loop(controllers.get_controller(name, plant=plant), target, plant=plant, dt=0.05)
        assert after(errs, 0.05).max() < 0.05, (name, target)


# -- DRL -------------------------------------------------------------------------------------------------------------
def _random_pairs(rng, n):
    t = rng.uniform(-1, 1, (n, 3)) * np.array([4.0, 4.0, 3.0])
    c = rng.uniform(-1, 1, (n, 3)) * np.array([4.0, 4.0, 3.0])
    return t, c


def test_analytic_init_error_report():
    """Approximation error of the analytic init against clip(P law), default (64, 64) network.

    Measured (400k target/current pairs per region): where every axis of the unclipped law stays within 90 % of its
    limit the max error is 1.2 % of the limit (0.14 acceleration units, rms 0.19 %), within 50 % it is 0.19 % (0.022
    units), within 10 % it is 0.03 % (0.0035 units). Over the whole +/-v_max box the max error is 47 % of the limit:
    beyond the box the network saturates per axis while ``clip_control`` scales the (ax, ay) vector, so the direction
    differs (angle up to 31 degrees), the magnitude does not.
    """
    ctrl = DRLController()
    rng = np.random.default_rng(0)
    for frac, bound in ((0.9, 0.02), (0.5, 0.004), (0.1, 0.001)):
        box = frac * np.array([1.0, 1.0, 1.5])
        t, c = rng.uniform(-1, 1, (100_000, 3)) * box, rng.uniform(-1, 1, (100_000, 3)) * box
        raw = p_law(t, c, ctrl.kp, ctrl.plant, True)
        region = np.all(np.abs(raw) <= frac * ACC, axis=1)
        ctrl.reset()
        err = np.abs(ctrl.step(t, c, 0.05) - ctrl.reference_action(t, c)) / ACC
        assert region.sum() > 90_000
        assert err[region].max() < bound, (frac, err[region].max())
    # steady state on the nominal plant (u* = damping * target): essentially exact
    ctrl.reset()
    hold = ctrl.step(np.array([1.0, 0, 0]), np.array([1.0, 0, 0]), 0.05)
    assert abs(hold[0] - 0.3) < 0.005 and np.abs(hold[1:]).max() < 1e-9
    # whole +/-v_max box (full-speed manoeuvres, raw law up to ~17 against a_max = 8): per-axis saturation of the network
    # against vector scaling of clip_control. Measured on 200k pairs: 47 % of the limit per axis, magnitudes within
    # 0.29 units, direction of (ax, ay) up to 31.3 deg
    t, c = _random_pairs(rng, 100_000)
    ctrl.reset()
    u, ref = ctrl.step(t, c, 0.05), ctrl.reference_action(t, c)
    nu, nr = np.linalg.norm(u[:, :2], axis=1), np.linalg.norm(ref[:, :2], axis=1)
    cos = (u[:, :2] * ref[:, :2]).sum(axis=1) / np.maximum(nu * nr, 1e-12)
    both = (nu > 1e-3) & (nr > 1e-3)
    assert (np.abs(u - ref) / ACC).max() < 0.5 and np.abs(nu - nr).max() < 0.3
    assert np.degrees(np.arccos(np.clip(cos[both], -1.0, 1.0))).max() < 32.0


@pytest.mark.parametrize("hidden", [(64,), (32, 32), (64, 64, 64), (16, 16)])
def test_analytic_init_works_for_other_layer_sizes(hidden):
    ctrl = DRLController(hidden=hidden)
    rng = np.random.default_rng(1)
    box = 0.5 * np.array([1.0, 1.0, 1.5])
    t, c = rng.uniform(-1, 1, (20_000, 3)) * box, rng.uniform(-1, 1, (20_000, 3)) * box
    raw = p_law(t, c, ctrl.kp, ctrl.plant, True)
    region = np.all(np.abs(raw) <= 0.5 * ACC, axis=1)
    err = np.abs(ctrl.step(t, c, 0.05) - ctrl.reference_action(t, c)) / ACC
    assert region.sum() > 15_000
    assert err[region].max() < 0.06                      # narrower feature layers fit the atanh less tightly
    for target in DOC_TARGETS:
        errs, _ = run_loop(ctrl, target)
        assert after(errs, 0.05).max() < 0.05


def test_analytic_init_without_feature_layer_is_soft_saturating_but_stable():
    ctrl = DRLController(hidden=(8, 8))                  # last layer < 9 units: no atanh pre-distortion
    for target in DOC_TARGETS:
        assert after(run_loop(ctrl, target)[0], 0.05).max() < 0.05
    with pytest.raises(ValueError):
        DRLController(hidden=(2, 8))                     # cannot carry three axes
    assert DRLController(hidden=()).step(np.zeros(3), np.zeros(3), 0.05).shape == (3,)


def test_pure_p_law_needs_high_gain_that_breaks_the_coarse_step():
    """Why the reference law carries the nominal feed-forward: pure P leaves damping * |target| / (kp + damping)."""
    e_lo = after(run_loop(DRLController(feedforward=False, kp=4.0), DOC_TARGETS[1])[0], 0.05).max()
    assert 0.06 < e_lo < 0.1                             # 1.118 * 0.3 / 4.3 = 0.078
    e_hi = after(run_loop(DRLController(feedforward=False, kp=8.0), DOC_TARGETS[1], dt=0.05)[0], 0.05).max()
    assert e_hi < 0.05                                   # enough gain on a fine step ...
    e_coarse = after(run_loop(DRLController(feedforward=False, kp=8.0), DOC_TARGETS[1], dt=0.25)[0], 0.25).max()
    assert e_coarse > 0.05                               # ... but kp = 8 does not settle at dt = 0.25
    # kp = 6.5 is stable (dt * (kp + damping) = 1.7 < 2) and its steady state is below 0.05, but the -0.7 error factor of
    # the coarse explicit-Euler step rings: worst error over t >= 3 s is 0.064 (0.157 at kp = 7, 0.63 at 7.5)
    ring = run_loop(DRLController(feedforward=False, kp=6.5), DOC_TARGETS[1], dt=0.25)[0]
    assert ring[-1] < 0.05 < after(ring, 0.25).max() < 0.08
    assert after(run_loop(DRLController(feedforward=False, kp=7.0), DOC_TARGETS[1], dt=0.25)[0], 0.25).max() > 0.1
    e_ff = after(run_loop(DRLController(), DOC_TARGETS[1], dt=0.25)[0], 0.25).max()
    assert e_ff < 0.05


def test_random_init_is_orthogonal_and_deterministic_per_seed():
    a = DRLController(init="random", seed=5)
    b = DRLController(init="random", seed=5)
    c = DRLController(init="random", seed=6)
    for wa, wb in zip(a.weights, b.weights):
        assert np.array_equal(wa, wb)
    assert not np.array_equal(a.weights[0], c.weights[0])
    assert np.allclose(a.weights[0].T @ a.weights[0], 2.0 * np.eye(9), atol=1e-12)          # tall: orthonormal columns
    assert np.allclose(a.weights[1] @ a.weights[1].T, 2.0 * np.eye(64), atol=1e-12)         # square: orthogonal
    assert np.allclose(a.weights[2] @ a.weights[2].T, 1e-4 * np.eye(3), atol=1e-14)         # wide, output gain 0.01
    x = np.random.default_rng(0).normal(size=(6, 3))
    assert np.array_equal(a.step(x, x[::-1].copy(), 0.05), b.step(x, x[::-1].copy(), 0.05))
    assert not np.array_equal(a.step(x, x[::-1].copy(), 0.05), c.step(x, x[::-1].copy(), 0.05))


def test_drl_inference_is_deterministic_and_exploration_is_opt_in():
    t, c = _random_pairs(np.random.default_rng(2), 8)
    quiet = DRLController()
    assert np.array_equal(quiet.step(t, c, 0.05), quiet.step(t, c, 0.05))
    a = DRLController(explore=True, explore_std=0.1, seed=3)
    b = DRLController(explore=True, explore_std=0.1, seed=3)
    ua1, ua2 = a.step(t, c, 0.05), a.step(t, c, 0.05)
    assert np.array_equal(ua1, b.step(t, c, 0.05)) and not np.array_equal(ua1, ua2)
    assert not np.array_equal(ua1, quiet.step(t, c, 0.05)) and within_limits(ua1) and within_limits(ua2)
    a.reset()
    assert np.array_equal(a.step(t, c, 0.05), ua1)       # reset replays the stream


def test_drl_batch_equals_independent_runs():
    rng = np.random.default_rng(4)
    t, c = _random_pairs(rng, 12)
    batch = DRLController().step(t, c, 0.05)
    singles = np.stack([DRLController().step(t[i], c[i], 0.05) for i in range(12)])
    assert np.allclose(batch, singles, atol=1e-12, rtol=0)


def test_drl_weight_round_trip_is_exact(tmp_path):
    src = DRLController(init="random", seed=11, hidden=(24, 16))
    path = src.save_weights(tmp_path / "policy")
    assert path.suffix == ".npz" and path.exists()
    dst = DRLController(init="random", seed=99, hidden=(24, 16))
    t, c = _random_pairs(np.random.default_rng(5), 32)
    assert not np.array_equal(src.step(t, c, 0.05), dst.step(t, c, 0.05))
    dst.reset()
    dst.load_weights(path)
    src.reset()
    assert np.array_equal(src.step(t, c, 0.05), dst.step(t, c, 0.05))
    for k, v in src.get_weights().items():
        assert np.array_equal(v, dst.get_weights()[k])
    # analytic init round-trips through a file too
    a = DRLController()
    a.save_weights(tmp_path / "analytic.npz")
    b = DRLController(init="random")
    b.load_weights(tmp_path / "analytic.npz")
    assert np.array_equal(a.step(t, c, 0.05), b.step(t, c, 0.05))


def test_drl_load_validates_shapes_and_kind(tmp_path):
    ctrl = DRLController(hidden=(16, 16))
    path = ctrl.save_weights(tmp_path / "small.npz")
    with pytest.raises(ValueError, match="sizes"):
        DRLController(hidden=(32, 16)).load_weights(path)
    weights = ctrl.get_weights()
    weights["W1"] = np.zeros((16, 15))
    with pytest.raises(ValueError, match="layer 1"):
        ctrl.set_weights(weights)
    weights = ctrl.get_weights()
    del weights["b2"]
    with pytest.raises(ValueError, match="missing"):
        ctrl.set_weights(weights)
    weights = ctrl.get_weights()
    weights["W0"][0, 0] = np.nan
    with pytest.raises(ValueError, match="non-finite"):
        ctrl.set_weights(weights)
    np.savez(tmp_path / "other.npz", kind=np.array("diffusion"))
    with pytest.raises(ValueError, match="not a DRL"):
        ctrl.load_weights(tmp_path / "other.npz")
    # a failed load must not leave a half-replaced network behind
    before = ctrl.get_weights()
    with pytest.raises(ValueError):
        ctrl.set_weights({**before, "W2": np.zeros((3, 3))})
    assert all(np.array_equal(before[k], v) for k, v in ctrl.get_weights().items())


class _FakeTensor:
    """Stands in for a torch tensor (detach/cpu/numpy)."""

    def __init__(self, a):
        self._a = a

    def detach(self):
        return self

    def cpu(self):
        return self

    def numpy(self):
        return self._a


def test_drl_loads_a_torch_style_state_dict():
    rng = np.random.default_rng(6)
    sizes = (9, 20, 12, 3)
    sd = {}
    for i, (n_in, n_out) in enumerate(zip(sizes[:-1], sizes[1:])):
        sd[f"net.{2 * i}.weight"] = _FakeTensor(rng.normal(size=(n_out, n_in)).astype(np.float32))
        sd[f"net.{2 * i}.bias"] = _FakeTensor(rng.normal(size=n_out).astype(np.float32))
    ctrl = DRLController(hidden=(20, 12), init="random")
    ctrl.load_state_dict(sd)
    assert ctrl.weights[0].dtype == np.float64 and np.array_equal(ctrl.weights[1], sd["net.2.weight"].numpy().astype(np.float64))
    with pytest.raises(ValueError):
        DRLController(hidden=(20, 13), init="random").load_state_dict(sd)
    with pytest.raises(ValueError):
        ctrl.load_state_dict({"foo": np.zeros(3)})


def test_drl_matches_a_real_torch_forward_pass():
    torch = pytest.importorskip("torch")
    torch.manual_seed(0)
    net = torch.nn.Sequential(torch.nn.Linear(9, 16), torch.nn.Tanh(), torch.nn.Linear(16, 3)).double()
    ctrl = DRLController(hidden=(16,), init="random")
    ctrl.load_state_dict(net.state_dict())
    t, c = _random_pairs(np.random.default_rng(7), 10)
    obs = ctrl.observation(t, c)
    want = clip_control(torch.tanh(net(torch.from_numpy(obs))).detach().numpy() * ACC, RobotLimits())
    assert np.allclose(ctrl.step(t, c, 0.05), want, atol=1e-10, rtol=0)


# -- GP --------------------------------------------------------------------------------------------------------------
def _reference_gp(x, r, xq, sf, ell, nv):
    """Textbook GP regression for one scalar sequence: posterior mean and latent variance at ``xq``."""
    k = sf * np.exp(-0.5 * ((x[:, None] - x[None, :]) / ell) ** 2) + nv * np.eye(len(x))
    ks = sf * np.exp(-0.5 * ((x - xq) / ell) ** 2)
    sol = np.linalg.solve(k, np.stack([r, ks], axis=1))
    return float(ks @ sol[:, 0]), float(sf - ks @ sol[:, 1])


def _synthetic_transitions(ctrl, rng, n, b, dt=0.05):
    """Explicit ``update`` calls whose residual is a known smooth function of the velocity (plus small noise)."""
    twists, resid = [], []
    for _ in range(n):
        tp = rng.uniform(-1.5, 1.5, (b, 3))
        u = rng.uniform(-1, 1, (b, 3))
        r = 0.4 * np.sin(1.3 * tp) + 0.02 * rng.normal(size=(b, 3))
        tn = tp + dt * (ctrl.nominal_acceleration(tp, u) + r)
        ctrl.update(tp, u, tn, dt)
        twists.append(tp)
        resid.append(r)
    return np.array(twists), np.array(resid)


def test_gp_posterior_matches_reference_gp_and_window_holds_the_latest_samples():
    """Ring buffer + incremental kernel + Cholesky against a textbook solve, with the window full and wrapped."""
    rng = np.random.default_rng(8)
    ctrl = GPController(window=12, auto_update=False, length_scale=0.3, signal_var=2.0, noise_var=0.02)
    ctrl.reset(2)
    tw, rs = _synthetic_transitions(ctrl, rng, 31, 2)                    # 31 > 12: wrapped several times
    assert ctrl.n_samples == 12
    x, r = ctrl.window_data()
    scale = np.array([4.0, 4.0, 3.0])
    assert np.allclose(x, np.moveaxis(tw[-12:] / scale, 0, -1)) and np.allclose(r, np.moveaxis(rs[-12:], 0, -1))
    cq = rng.uniform(-1.2, 1.2, (2, 3))
    u = ctrl.step(cq, cq, 0.05)                                          # target == current: base law = damping * target
    base = ctrl.reference_action(cq, cq)
    comp = base - u
    var = ctrl.last_variance
    for b in range(2):
        for ax in range(3):
            mean, v = _reference_gp(x[b, ax], r[b, ax], cq[b, ax] / scale[ax], 2.0, 0.3, 0.02)
            assert comp[b, ax] == pytest.approx(mean, abs=1e-9), (b, ax)
            assert var[b, ax] == pytest.approx(v, abs=1e-9), (b, ax)
    assert np.all(var >= 0.0) and np.all(var < 2.0)


def test_gp_below_min_samples_equals_the_base_law_and_variance_is_the_prior():
    ctrl = GPController(min_samples=5)
    base = GPController(compensate=False)
    body = PlanarBody(params=HEAVY)
    target = np.array(DOC_TARGETS[0])
    assert np.array_equal(ctrl.last_variance, np.full(3, ctrl.signal_var)) and ctrl.n_samples == 0
    for i in range(6):
        u, ub = ctrl.step(target, body.twist, 0.05), base.step(target, body.twist, 0.05)
        if i < 5:                                        # first call has no pair; pair i is added at call i
            assert np.array_equal(u, ub), i
            assert np.array_equal(ctrl.last_variance, np.full(3, ctrl.signal_var))
        body.step(u, 0.05)
    assert ctrl.n_samples == 5 and not np.array_equal(u, ub)
    assert np.all(ctrl.last_variance < ctrl.signal_var)


def test_gp_compensate_false_is_the_pure_base_law_and_learns_nothing():
    ctrl = GPController(compensate=False)
    errs, us = run_loop(ctrl, DOC_TARGETS[0], plant=HEAVY)
    ref = GPController(compensate=False)
    assert ctrl.n_samples == 0 and not ctrl.info["active"]
    body = PlanarBody(params=HEAVY)
    for u in us[:20]:
        assert np.array_equal(u, ref.reference_action(np.array(DOC_TARGETS[0]), body.twist))
        body.step(u, 0.05)


def test_gp_adds_nothing_when_the_model_is_right():
    plant_errs, us = run_loop(GPController(), DOC_TARGETS[1])
    _, base_us = run_loop(GPController(compensate=False), DOC_TARGETS[1])
    assert np.abs(us - base_us).max() < 1e-9             # residual is exactly zero, so is the compensation


@pytest.mark.parametrize("target", DOC_TARGETS)
def test_gp_learns_a_damping_mismatch(target):
    """Damping 0.3 -> 1.2. Base law: steady-state error 0.9 |target| / (kp + 1.2) = 0.173 / 0.194. With the GP: ~0.
    Measured (dt = 0.05): error at 3 s 0.00094 / 0.00115 (GP) against 0.1731 / 0.1935 (base); time-integrated error over
    6 s 0.19 / 0.22 against 1.16 / 1.29. (At dt = 0.25 the GP error at 3 s is 0.00025 / 0.00036.)"""
    dt = 0.05
    e_base, _ = run_loop(GPController(compensate=False), target, plant=HEAVY, dt=dt)
    e_gp, _ = run_loop(GPController(), target, plant=HEAVY, dt=dt)
    at3 = int(round(3 / dt)) - 1
    assert e_base[at3] > 0.15
    assert e_gp[at3] < 0.01 and e_gp[at3] < e_base[at3] / 20
    assert e_gp[-1] < 0.005
    assert e_gp.sum() * dt < 0.3 * e_base.sum() * dt     # transient too, not only the steady state
    assert e_gp[at3:].max() < 0.05                       # meets the nominal-plant acceptance level on the wrong plant


def test_gp_learns_a_constant_disturbance():
    plant = PlantParams(disturbance=(1.0, -0.5, 0.0))
    e_base, _ = run_loop(GPController(compensate=False), DOC_TARGETS[0], plant=plant)
    e_gp, _ = run_loop(GPController(), DOC_TARGETS[0], plant=plant)
    assert e_base[-1] > 0.2 and e_gp[-1] < 0.01


def test_gp_window_bound_is_respected():
    for window in (7, 50):
        ctrl = GPController(window=window)
        run_loop(ctrl, DOC_TARGETS[0], plant=HEAVY, horizon=6.0)     # 120 calls
        assert ctrl.n_samples == window
        x, r = ctrl.window_data()
        assert x.shape == (1, 3, window) and ctrl._k.shape == (1, 3, window, window)
    ctrl = GPController()                                # default window is 50
    assert ctrl.window == 50
    run_loop(ctrl, DOC_TARGETS[0], plant=HEAVY, batch=3, horizon=1.0)
    assert ctrl.n_samples == 19                          # 20 calls -> 19 pairs, below the bound


def test_gp_variance_is_small_near_data_and_prior_far_away():
    ctrl = GPController(auto_update=False, length_scale=0.2, signal_var=4.0)
    ctrl.reset()
    rng = np.random.default_rng(9)
    for _ in range(20):
        tp = np.array([1.0, 0.0, 0.0]) + 0.05 * rng.normal(size=3)
        ctrl.update(tp, np.zeros(3), tp + 0.05 * (ctrl.nominal_acceleration(tp, np.zeros(3)) - 0.9 * tp), 0.05)
    ctrl.step(np.array([1.0, 0, 0]), np.array([1.0, 0, 0]), 0.05)
    near = ctrl.last_variance[0]
    ctrl.step(np.array([-3.5, 0, 0]), np.array([-3.5, 0, 0]), 0.05)
    far = ctrl.last_variance[0]
    assert near < 0.1 * 4.0 and far == pytest.approx(4.0, abs=1e-6)


def test_gp_explicit_update_route_equals_the_implicit_route():
    dt = 0.05
    auto = GPController()
    manual = GPController(auto_update=False)
    body_a, body_m = PlanarBody(params=HEAVY), PlanarBody(params=HEAVY)
    target = np.array(DOC_TARGETS[1])
    prev = None
    for _ in range(40):
        ua = auto.step(target, body_a.twist, dt)
        if prev is not None:
            manual.update(*prev, body_m.twist, dt)
        um = manual.step(target, body_m.twist, dt)
        assert np.array_equal(ua, um)
        prev = (body_m.twist.copy(), um.copy())
        body_a.step(ua, dt)
        body_m.step(um, dt)
    assert auto.n_samples == manual.n_samples == 39
    with pytest.raises(ValueError):
        manual.update(np.zeros(3), np.zeros((2, 3)), np.zeros(3), dt)


def test_gp_ignores_corrupt_transitions():
    ctrl = GPController(auto_update=False)
    ctrl.update(np.zeros(3), np.zeros(3), np.array([0.1, 0.0, 0.0]), 0.05)
    assert ctrl.n_samples == 1
    r = ctrl.update(np.zeros(3), np.zeros(3), np.array([np.nan, 0.0, 0.0]), 0.05)
    assert np.isnan(r[0]) and ctrl.n_samples == 1
    assert np.all(np.isfinite(ctrl.window_data()[1]))


def test_gp_batch_equals_independent_runs():
    rng = np.random.default_rng(10)
    b = 5
    targets = rng.uniform(-1.5, 1.5, (b, 3)) * np.array([1.0, 1.0, 0.5])
    start = rng.uniform(-0.5, 0.5, (b, 3))
    _, batch_u = run_loop(GPController(), targets, plant=HEAVY, batch=b, twist0=start, horizon=4.0)
    for j in range(b):
        _, single_u = run_loop(GPController(), targets[j], plant=HEAVY, twist0=start[j], horizon=4.0)
        assert np.allclose(batch_u[:, j], single_u, atol=1e-9, rtol=0), j


def test_gp_reset_forgets_everything():
    ctrl = GPController()
    run_loop(ctrl, DOC_TARGETS[0], plant=HEAVY, horizon=2.0)
    assert ctrl.n_samples > 0
    ctrl.reset()
    assert ctrl.n_samples == 0 and np.array_equal(ctrl.last_variance, np.full(3, ctrl.signal_var))
    ctrl.reset(4)
    assert ctrl.n_samples == 0 and ctrl.window_data()[0].shape == (4, 3, 0)
    with pytest.raises(ValueError):
        GPController(window=0)
    with pytest.raises(ValueError):
        GPController(noise_var=0.0)


def run_varying_dt(ctrl, target, dts, *, plant=HEAVY):
    """Closed loop with one step size per call; returns the controls, the raw (unclipped) base law, the ``active`` flags
    and the twists the controller saw."""
    body = PlanarBody(params=plant)
    ctrl.reset()
    target = np.asarray(target, dtype=float)
    us, raws, active, twists = [], [], [], []
    for dt in dts:
        u = ctrl.step(target, body.twist, dt)
        raws.append(p_law(target, body.twist, ctrl.kp, ctrl.plant, True))
        active.append(ctrl.info["active"])
        twists.append(body.twist.copy())
        body.step(u, dt)
        us.append(u)
    return np.array(us), np.array(raws), np.array(active), np.array(twists)


def _saturating(raws):
    return np.linalg.norm(raws[:, :2], axis=1) > 8.0


def test_gp_output_respects_the_limits_while_the_compensation_is_active_and_saturating():
    """Damping 0.3 -> 1.2 and a target (3.9, 0, 0) that the base law can only approach with a saturated control.

    The compensation (about -0.9 * twist, i.e. it *adds* acceleration) is subtracted before the limit is applied. Applied
    after it, the control would reach 14 against the limit 8 (docs/large_scale/SPEC_HIERARCHICAL_STACK.md 'limit compliance')."""
    us, raws, active, _ = run_varying_dt(GPController(), (3.9, 0.0, 0.0), [0.05] * 100)
    sat = _saturating(raws) & active
    assert sat.sum() >= 3, "the GP must be active on saturating steps for this test to mean anything"      # 4 measured
    assert within_limits(us)
    assert np.linalg.norm(us[sat, :2], axis=1).max() == pytest.approx(8.0, abs=1e-9)   # it does saturate, and stops there
    # the learned compensation is what lets it reach the target on the wrong plant (the base law stops 0.7 short)
    errs_base, _ = run_loop(GPController(compensate=False), (3.9, 0.0, 0.0), plant=HEAVY, horizon=5.0)
    errs_gp, _ = run_loop(GPController(), (3.9, 0.0, 0.0), plant=HEAVY, horizon=5.0)
    assert errs_base[-1] > 0.5 and errs_gp[-1] < 0.02


def test_gp_compensation_is_subtracted_before_clipping():
    """Exact value: u = clip_control(base - comp) with comp from an independent textbook GP; saturating on every axis."""
    dt = 0.05
    ctrl = GPController(auto_update=False)
    ctrl.reset()
    rng = np.random.default_rng(31)
    for _ in range(12):                                   # residual -2 on every axis near twist 0
        tp, u_prev = 0.1 * rng.normal(size=3), rng.uniform(-1, 1, 3)
        ctrl.update(tp, u_prev, tp + dt * (ctrl.nominal_acceleration(tp, u_prev) - 2.0), dt)
    target, cur = np.array([3.0, 3.0, 3.0]), np.zeros(3)
    u = ctrl.step(target, cur, dt)
    x, r = ctrl.window_data()
    mean = np.array([_reference_gp(x[0, a], r[0, a], 0.0, 4.0, 0.4, 1e-2)[0] for a in range(3)])
    comp = np.clip(mean, -0.75 * ACC, 0.75 * ACC)
    raw = p_law(target, cur, ctrl.kp, ctrl.plant, True)
    assert np.all(mean < -1.5)                            # the compensation adds acceleration
    assert np.linalg.norm(raw[:2]) > 8.0 and raw[2] > 12.0                          # every axis saturates
    later = clip_control(raw, RobotLimits()) - comp                                 # what clipping first would give
    assert np.linalg.norm(later[:2]) > 9.0 and later[2] > 13.0                      # ... breaks both limits
    assert within_limits(u) and np.allclose(u, clip_control(raw - comp, RobotLimits()), atol=1e-9, rtol=0)


@pytest.mark.parametrize("comp_limit,expected", [(0.75, (6.0, 0.0, 9.0)), (0.25, (2.0, 0.0, 3.0)), (5.0, (8.0, 0.0, 12.0))])
def test_gp_compensation_is_bounded_by_comp_limit_times_the_actuation_limit(comp_limit, expected):
    """A huge residual (-20 on x and alpha): the compensation saturates at ``comp_limit * (a_max, ., alpha_max)``, and
    for ``comp_limit`` above 1 the final clip to the actuation limits takes over."""
    dt = 0.05
    ctrl = GPController(auto_update=False, comp_limit=comp_limit)
    ctrl.reset()
    rng = np.random.default_rng(32)
    huge = np.array([-20.0, 0.0, -20.0])
    for _ in range(12):
        tp = 0.05 * rng.normal(size=3)
        ctrl.update(tp, np.zeros(3), tp + dt * (ctrl.nominal_acceleration(tp, np.zeros(3)) + huge), dt)
    u = ctrl.step(np.zeros(3), np.zeros(3), dt)           # base law is exactly zero at target = current = 0
    x, r = ctrl.window_data()
    mean = [_reference_gp(x[0, a], r[0, a], 0.0, 4.0, 0.4, 1e-2)[0] for a in (0, 2)]
    assert mean[0] < -15.0 and mean[1] < -15.0            # the unbounded compensation is far beyond the bound
    assert u == pytest.approx(expected, abs=1e-9)


DT_PATTERN = np.tile([0.02, 0.1, 0.05, 0.04, 0.08], 8)    # 40 calls -> 39 training pairs, below the window of 50


def test_gp_learning_uses_the_applied_clipped_control_and_the_dt_of_the_previous_call():
    """Every stored residual is exactly the damping mismatch ``-0.9 * twist`` when the window is fed with the *clipped*
    control that the plant applied and the step size of the call that produced the transition."""
    ctrl = GPController()
    us, raws, active, twists = run_varying_dt(ctrl, (3.9, 0.0, 0.0), DT_PATTERN)
    assert np.linalg.norm(twists[:, :2], axis=1).max() < 3.99            # the plant's own speed limit stays out of play
    assert _saturating(raws).sum() >= 3 and within_limits(us)
    x, r = ctrl.window_data()
    assert ctrl.n_samples == 39
    assert np.allclose(r[0], -0.9 * x[0] * np.array([4.0, 4.0, 3.0])[:, None], atol=1e-9, rtol=0)


def test_gp_saturated_controls_add_no_spurious_residual_on_the_nominal_plant():
    """Nominal plant, saturating target: the residual is exactly zero, so the GP output must equal the base law."""
    _, us = run_loop(GPController(), (3.9, 0.0, 0.0), dt=0.05, horizon=5.0)
    _, base = run_loop(GPController(compensate=False), (3.9, 0.0, 0.0), dt=0.05, horizon=5.0)
    assert np.linalg.norm(base[:5, :2], axis=1).min() > 7.999                      # it really saturates
    assert np.abs(us - base).max() < 1e-9 and within_limits(us)


def test_gp_implicit_route_equals_the_explicit_route_with_varying_dt():
    auto, manual = GPController(), GPController(auto_update=False)
    body_a, body_m = PlanarBody(params=HEAVY), PlanarBody(params=HEAVY)
    target = np.array(DOC_TARGETS[1])
    prev = None
    for dt in DT_PATTERN:
        ua = auto.step(target, body_a.twist, dt)
        if prev is not None:
            manual.update(prev[0], prev[1], body_m.twist, prev[2])       # the dt of the call that applied prev[1]
        um = manual.step(target, body_m.twist, dt)
        assert np.array_equal(ua, um)
        prev = (body_m.twist.copy(), um.copy(), dt)
        body_a.step(ua, dt)
        body_m.step(um, dt)
    assert auto.n_samples == manual.n_samples == len(DT_PATTERN) - 1


def _nan_fleet_run(nan_from, nan_until, b=3, dt=0.05, n=40):
    """Heavy-plant closed loop; agent 1 reports a NaN vx to the controller on calls ``nan_from .. nan_until - 1``."""
    ctrl = GPController()
    ctrl.reset(b)
    body = PlanarBody(batch=b, params=HEAVY)
    target = np.tile(DOC_TARGETS[0], (b, 1))
    seen, us, var = [], [], []
    for i in range(n):
        cur = body.twist.copy()
        if nan_from <= i < nan_until:
            cur[1, 0] = np.nan
        u = ctrl.step(target, cur, dt)
        body.step(np.nan_to_num(u), dt)                   # the plant itself never sees NaN
        seen.append(cur)
        us.append(u)
        var.append(ctrl.last_variance)
    return ctrl, np.array(seen), np.array(us), np.array(var)


@pytest.mark.parametrize("nan_until", (11, 40))
def test_gp_one_corrupt_agent_does_not_affect_the_others(nan_until):
    """A non-finite twist of agent 1 (once, or from call 10 on) drops only *its* transitions: the healthy agents of the
    fleet learn and act exactly as in the clean run, and agent 1 equals a single controller fed only its valid pairs."""
    dt = 0.05
    clean, _, clean_us, clean_var = _nan_fleet_run(0, 0)
    ctrl, seen, us, var = _nan_fleet_run(10, nan_until)
    healthy = [0, 2]
    assert np.allclose(us[:, healthy], clean_us[:, healthy], atol=1e-12, rtol=0)
    assert np.allclose(var[:, healthy], clean_var[:, healthy], atol=1e-12, rtol=0)
    assert ctrl.n_samples == clean.n_samples == 39        # the slot index is shared, healthy agents keep filling it
    assert np.all(np.isnan(us[10:nan_until, 1, :2])) and np.all(np.isfinite(us[:10])) and np.all(np.isfinite(us[nan_until:]))
    ref = GPController(auto_update=False)                 # agent 1 alone, given only the transitions of a finite twist
    ref.reset()
    target = np.array(DOC_TARGETS[0])
    for i in range(len(us)):
        if i:
            ref.update(seen[i - 1, 1], us[i - 1, 1], seen[i, 1], dt)     # NaN transitions are dropped by update()
        assert np.allclose(ref.step(target, seen[i, 1], dt), us[i, 1], atol=1e-9, rtol=0, equal_nan=True), i
        assert np.allclose(ref.last_variance, var[i, 1], atol=1e-9, rtol=0, equal_nan=True), i     # masked slots add no data


# -- Diffusion policy------------------------------------------------------------------------------------------------
def _closed_form_eps(ctrl, t, c, x, k, delta_axis=None):
    """Independent E[eps | x_k] of a Gaussian (or symmetric two-Gaussian) action distribution centred on the P law."""
    mu = p_law(t, c, ctrl.kp, ctrl.plant, ctrl.feedforward) / ACC
    ab = ctrl.abar[k]
    v = ab * ctrl.sigma ** 2 + 1.0 - ab
    m = np.broadcast_to(mu[:, None, :], x.shape).copy()
    if delta_axis is not None:
        j, d = delta_axis, ctrl.mode_offset
        m[..., j] += d * np.tanh(d * np.sqrt(ab) / v[j] * (x[..., j] - np.sqrt(ab) * mu[:, None, j]))
    return np.sqrt(1.0 - ab) / v * (x - np.sqrt(ab) * m)


@pytest.mark.parametrize("modes", (1, 2))
@pytest.mark.parametrize("plant", (NOMINAL_PLANT, PlantParams(gain=(0.7, 1.1, 0.9), damping=(0.5, 0.2, 0.4), disturbance=(0.3, -0.2, 0.1))))
def test_diffusion_noise_predictor_is_the_exact_closed_form(modes, plant):
    rng = np.random.default_rng(12)
    ctrl = DiffusionPolicyController(mixture_modes=modes, plant=plant, sigma=(0.01, 0.03, 0.05), kp=(3.0, 4.0, 5.0),
                                     mode_axis=1, mode_offset=0.3)
    t, c = rng.uniform(-1, 1, (6, 3)), rng.uniform(-1, 1, (6, 3))
    x = rng.normal(size=(6, 5, 3))
    worst = 0.0
    for k in range(ctrl.K):
        want = _closed_form_eps(ctrl, t, c, x, k, delta_axis=1 if modes == 2 else None)
        worst = max(worst, np.abs(ctrl.noise_prediction(t, c, x, k) - want).max())
    assert worst < 1e-11, worst
    with pytest.raises(ValueError):
        ctrl.noise_prediction(t, c, x, ctrl.K)


def test_diffusion_sample_mean_and_std_match_the_p_law():
    """Analytic init: the reverse process concentrates on u* with the designed std (20 000 draws).
    Measured: mean error 0.0009 acceleration units (of u* = 4.3), std / (sigma a) = 1.00 within 1 %."""
    ctrl = DiffusionPolicyController(seed=1)
    t, c = np.array([1.0, 0.0, 0.0]), np.zeros(3)
    s = ctrl.sample_actions(t, c, n=20_000)
    star = ctrl.reference_action(t, c)
    se = s.std(axis=0) / np.sqrt(len(s))
    assert np.all(np.abs(s.mean(axis=0) - star) < np.maximum(5 * se, 0.003 * ACC)), (s.mean(axis=0), star)
    assert np.allclose(s.std(axis=0), ctrl.sigma * ACC, rtol=0.05)
    # a different operating point (all three axes active, current != 0)
    t2, c2 = np.array([-0.5, 0.8, -0.4]), np.array([0.3, 0.2, 0.1])
    s2 = DiffusionPolicyController(seed=2).sample_actions(t2, c2, n=20_000)
    assert np.all(np.abs(s2.mean(axis=0) - ctrl.reference_action(t2, c2)) < 0.003 * ACC)
    # The selected action (lowest one-step cost of 8 candidates, 1500 independent agents) is biased on purpose: far from
    # the target the cost prefers the largest acceleration (max of 8 draws ~ +1.4 sigma); measured +0.115 on u_x = 4.3
    # (1.43 sigma * a), +0.001 / -0.001 on the other axes.
    fleet = DiffusionPolicyController(seed=3)
    picked = fleet.step(np.tile(t, (1500, 1)), np.tile(c, (1500, 1)), 0.05)
    bias = picked.mean(axis=0) - star
    assert 0.0 < bias[0] < 2.0 * ctrl.sigma[0] * ACC[0] and np.abs(bias[1:]).max() < 0.02, bias


def test_diffusion_standard_variance_choices_under_and_overshoot_the_std():
    t, c = np.array([1.0, 0.0, 0.0]), np.zeros(3)
    std = {v: DiffusionPolicyController(variance=v, seed=4).sample_actions(t, c, n=8000).std(axis=0)[0] / 8.0
           for v in ("analytic", "posterior", "beta")}
    assert std["analytic"] == pytest.approx(0.01, rel=0.05)
    assert std["posterior"] < 0.6 * 0.01                 # coarse K = 10 steps: posterior variance under-disperses
    for v in ("posterior", "beta"):                      # the mean is unaffected
        m = DiffusionPolicyController(variance=v, seed=4).sample_actions(t, c, n=8000).mean(axis=0)
        assert abs(m[0] - 4.3) < 0.03


@pytest.mark.parametrize("dt", (0.02, 0.05, 0.1, 0.25))
def test_diffusion_closed_loop_is_close_to_the_p_law_loop(dt):
    """Selected action tracks on the nominal plant. Measured worst error after 3 s over 5 seeds x 2 targets: 0.005
    (dt 0.02), 0.008 (0.05), 0.015 (0.1), 0.038 (0.25); over 40 seeds x 2 targets at dt 0.25 the worst is 0.0383."""
    worst = 0.0
    for seed in range(5):
        for target in DOC_TARGETS:
            errs, us = run_loop(DiffusionPolicyController(seed=seed), target, dt=dt)
            worst = max(worst, after(errs, dt).max())
            assert within_limits(us)
    assert worst < 0.05, worst


def _modes_trial(seed, n=16):
    rng = np.random.default_rng(1000 + seed)
    t = np.concatenate([rng.uniform(-0.6, 0.6, 2), rng.uniform(-0.3, 0.3, 1)])
    c = rng.uniform(-0.3, 0.3, 3)
    ctrl = DiffusionPolicyController(mixture_modes=2, n_candidates=n, seed=seed)
    u = ctrl.step(t, c, 0.05)
    mu = p_law(t, c, ctrl.kp, ctrl.plant, True) / ACC
    return ctrl, t, c, u, mu


def test_two_mode_target_yields_candidates_near_both_modes_and_never_the_mean():
    """Symmetric modes mu +/- 0.4 (normalised y acceleration). Over 100 random conditions with 16 candidates each:
    both modes are covered every time; the chosen action is near a mode, never the mean-collapse action."""
    both, chosen_far_from_mean, mean_free = 0, 0, 0
    trials = 100
    for seed in range(trials):
        ctrl, t, c, u, mu = _modes_trial(seed)
        cand = ctrl.last_candidates / ACC
        up = np.abs(cand[:, 1] - (mu[1] + 0.4)) < 0.1
        down = np.abs(cand[:, 1] - (mu[1] - 0.4)) < 0.1
        assert np.all(np.abs(cand[:, 0] - mu[0]) < 0.1)                # x acceleration is not multimodal
        both += bool(up.any() and down.any())
        mean_collapse = ctrl.reference_action(t, c) / ACC              # what a mean-regression policy would output
        chosen_far_from_mean += bool(abs(u[1] / ACC[1] - mean_collapse[1]) > 0.25)
        mean_free += bool(np.min(np.abs(cand[:, 1] - mu[1])) > 0.2)    # no candidate sits between the modes
    assert both == trials, both
    assert chosen_far_from_mean >= 0.98 * trials, chosen_far_from_mean
    assert mean_free >= 0.95 * trials, mean_free


def test_two_mode_sampler_is_balanced_and_diversity_reflects_the_modes():
    t, c = np.array([1.0, 0.0, 0.0]), np.zeros(3)
    ctrl = DiffusionPolicyController(mixture_modes=2, seed=5)
    y = ctrl.sample_actions(t, c, n=20_000)[:, 1] / 8.0
    assert 0.47 < np.mean(y > 0) < 0.53
    assert np.mean(np.minimum(np.abs(y - 0.4), np.abs(y + 0.4)) < 0.1) > 0.98
    # K = 10 linear-schedule ancestral steps blur the modes inwards: measured mean of the upper mode 0.383 (std 0.028)
    assert abs(y[y > 0].mean() - 0.4) < 0.03 and abs(y[y < 0].mean() + 0.4) < 0.03
    # the geometric schedule (dense at low noise) resolves them: measured 0.3997 with std 0.0104 (= sigma)
    yg = DiffusionPolicyController(mixture_modes=2, seed=5, schedule="geometric", beta_start=0.003, beta_end=0.9)        .sample_actions(t, c, n=20_000)[:, 1] / 8.0
    assert abs(yg[yg > 0].mean() - 0.4) < 0.005 and yg[yg > 0].std() < 0.015 and 0.47 < np.mean(yg > 0) < 0.53
    multi = DiffusionPolicyController(mixture_modes=2, n_candidates=32, seed=6)
    single = DiffusionPolicyController(n_candidates=32, seed=6)
    assert multi.candidate_diversity is None
    multi.step(t, c, 0.05)
    single.step(t, c, 0.05)
    assert multi.candidate_diversity > 0.3 and single.candidate_diversity < 0.03     # ~ mode spacing vs ~ 1.6 sigma
    # a one-mode controller collapses to a single cluster around the P law, a two-mode one does not
    assert np.ptp(single.last_candidates[:, 1] / 8.0) < 0.1 < np.ptp(multi.last_candidates[:, 1] / 8.0)
    with pytest.raises(ValueError):
        DiffusionPolicyController(mixture_modes=3)


def test_diffusion_seed_reproducibility_and_call_order():
    t = np.random.default_rng(13).uniform(-1, 1, (4, 3))
    c = np.random.default_rng(14).uniform(-1, 1, (4, 3))

    def run(seed, calls=4):
        ctrl = DiffusionPolicyController(seed=seed)
        return [(ctrl.step(t, c, 0.05), ctrl.last_candidates.copy()) for _ in range(calls)], ctrl

    a, ctrl_a = run(7)
    b, _ = run(7)
    d, _ = run(8)
    for (ua, ca), (ub, cb), (ud, cd) in zip(a, b, d):
        assert np.array_equal(ua, ub) and np.array_equal(ca, cb)
        assert not np.array_equal(ca, cd)
    assert not np.array_equal(a[0][1], a[1][1])          # successive calls draw fresh samples
    ctrl_a.reset()                                       # reset replays the episode
    assert np.array_equal(ctrl_a.step(t, c, 0.05), a[0][0])


def test_diffusion_batch_equals_independent_controllers():
    """Agent j of a batch owns stream j: it equals a single-agent controller built with ``agent_index=j`` (row 0 equals
    a plain single controller)."""
    rng = np.random.default_rng(15)
    t, c = rng.uniform(-1, 1, (5, 3)), rng.uniform(-1, 1, (5, 3))
    batch = DiffusionPolicyController(seed=9)
    singles = [DiffusionPolicyController(seed=9, agent_index=j) for j in range(5)]
    for _ in range(3):
        ub = batch.step(t, c, 0.05)
        for j, s in enumerate(singles):
            uj = s.step(t[j], c[j], 0.05)
            assert np.allclose(ub[j], uj, atol=1e-12, rtol=0), j
            assert np.allclose(batch.last_candidates[j], s.last_candidates, atol=1e-12, rtol=0)
    plain = DiffusionPolicyController(seed=9)
    assert np.allclose(DiffusionPolicyController(seed=9).step(t, c, 0.05)[0], plain.step(t[0], c[0], 0.05), atol=1e-12)


def test_diffusion_outputs_are_bounded_and_candidates_exposed():
    rng = np.random.default_rng(16)
    ctrl = DiffusionPolicyController(n_candidates=6)
    t, c = rng.normal(0, 50.0, (9, 3)), rng.normal(0, 50.0, (9, 3))
    u = ctrl.step(t, c, 0.25)
    assert u.shape == (9, 3) and within_limits(u) and np.all(np.isfinite(u))
    assert ctrl.last_candidates.shape == (9, 6, 3) and within_limits(ctrl.last_candidates)
    assert ctrl.last_costs.shape == (9, 6) and ctrl.last_index.shape == (9,)
    assert np.array_equal(u, ctrl.last_candidates[np.arange(9), ctrl.last_index])
    ctrl.reset()
    u1 = ctrl.step(t[0], c[0], 0.25)
    assert ctrl.last_candidates.shape == (6, 3) and ctrl.last_costs.shape == (6,) and u1.shape == (3,)
    assert set(ctrl.info) == {"candidates", "costs", "index"}
    ctrl.reset()
    assert ctrl.sample_actions(t[0], c[0], n=3).shape == (3, 3)
    ctrl.reset()
    assert ctrl.sample_actions(t[:2], c[:2], n=4).shape == (2, 4, 3)


def test_diffusion_selects_the_lowest_one_step_cost_candidate():
    rng = np.random.default_rng(17)
    plant = PlantParams(gain=(0.8, 0.9, 1.0), damping=(0.4, 0.3, 0.2), disturbance=(0.1, 0.0, -0.1))
    ctrl = DiffusionPolicyController(plant=plant, lam=0.02, sigma=0.15, n_candidates=12, seed=3)   # wide spread: real choice
    t, c = rng.uniform(-1, 1, (6, 3)), rng.uniform(-1, 1, (6, 3))
    dt = 0.1
    u = ctrl.step(t, c, dt)
    cand = ctrl.last_candidates
    nxt = c[:, None, :] + dt * (np.asarray(plant.gain) * cand - np.asarray(plant.damping) * c[:, None, :] + np.asarray(plant.disturbance))
    cost = ((nxt - t[:, None, :]) ** 2).sum(-1) + 0.02 * (cand ** 2).sum(-1)
    assert np.allclose(cost, ctrl.last_costs, atol=1e-12)
    assert np.array_equal(ctrl.last_index, cost.argmin(axis=1)) and np.array_equal(u, cand[np.arange(6), cost.argmin(axis=1)])
    assert np.all(cost.min(axis=1) <= cost.mean(axis=1))
    assert np.any(np.abs(cand - cand.mean(axis=1, keepdims=True)).max(axis=(1, 2)) > 1.0)      # candidates really differ


def test_diffusion_weight_round_trip_and_validation(tmp_path):
    rng = np.random.default_rng(18)
    src = DiffusionPolicyController(seed=2, beta_end=0.4, hidden=(20, 4))
    w = src.get_weights()
    w["W1"] = w["W1"] + 0.05 * rng.normal(size=w["W1"].shape)              # a "trained" variation
    w["gamma2"] = w["gamma2"] + 0.1
    src.set_weights(w)
    path = src.save_weights(tmp_path / "diffusion")
    assert path.suffix == ".npz"
    dst = DiffusionPolicyController(seed=2, hidden=(20, 4))                # default schedule, analytic weights
    t, c = rng.uniform(-1, 1, (4, 3)), rng.uniform(-1, 1, (4, 3))
    assert not np.array_equal(dst.sample_actions(t, c, 5), src.sample_actions(t, c, 5))
    src.reset()
    dst.reset()
    dst.load_weights(path)
    assert np.array_equal(dst.betas, src.betas) and np.array_equal(dst.rev_var, src.rev_var)
    assert np.array_equal(dst.step(t, c, 0.05), src.step(t, c, 0.05))
    assert np.array_equal(dst.last_candidates, src.last_candidates)
    for k, v in src.get_weights().items():
        assert np.array_equal(v, dst.get_weights()[k])
    with pytest.raises(ValueError, match="K/hidden"):
        DiffusionPolicyController(K=8, hidden=(20, 4)).load_weights(path)
    with pytest.raises(ValueError, match="K/hidden"):
        DiffusionPolicyController(hidden=(24, 4)).load_weights(path)
    good = src.get_weights()
    for key in ("W1", "gamma1", "Wo2", "rev_var"):
        bad = {k: v.copy() for k, v in good.items()}
        bad[key] = bad[key][..., :-1]
        with pytest.raises(ValueError):
            dst.set_weights(bad)
    bad = {k: v.copy() for k, v in good.items()}
    bad["betas"][0] = 1.5
    with pytest.raises(ValueError):
        dst.set_weights(bad)
    del good["bo"]
    with pytest.raises(ValueError, match="missing"):
        dst.set_weights(good)
    np.savez(tmp_path / "drl.npz", kind=np.array("drl"))
    with pytest.raises(ValueError, match="not a diffusion"):
        dst.load_weights(tmp_path / "drl.npz")


def test_diffusion_random_init_configuration_and_validation():
    a = DiffusionPolicyController(init="random", seed=1)
    b = DiffusionPolicyController(init="random", seed=1)
    assert all(np.array_equal(a.params[k], b.params[k]) for k in a.params)
    assert not np.array_equal(a.params["W1"], DiffusionPolicyController(init="random", seed=2).params["W1"])
    x = np.random.default_rng(19).uniform(-1, 1, (3, 3))
    assert np.array_equal(a.step(x, x[::-1].copy(), 0.05), b.step(x, x[::-1].copy(), 0.05))
    g = DiffusionPolicyController(schedule="geometric", beta_start=0.003, beta_end=0.9)
    assert g.abar[-1] < 0.05 and np.all(np.diff(g.betas) > 0)
    for kwargs in ({"K": 0}, {"n_candidates": 0}, {"sigma": 0.0}, {"hidden": (8, 1)}, {"hidden": (32,)}, {"schedule": "cosine"},
                   {"variance": "x"}, {"init": "x"}, {"beta_end": 1.0}, {"mode_axis": 3}, {"seed": -1}, {"lam": -1.0}):
        with pytest.raises(ValueError):
            DiffusionPolicyController(**kwargs)
    assert DiffusionPolicyController(K=3, n_candidates=1).step(np.ones(3), np.zeros(3), 0.05).shape == (3,)


def test_diffusion_samples_are_clipped_to_the_actuation_box_per_axis():
    """The reverse chain is unbounded; the samples are limited per axis to +/-(a_max, a_max, alpha_max). Far targets put
    the mean of the Gaussian at 15 x the limit, so without the clip the samples would sit near 120."""
    ctrl = DiffusionPolicyController(seed=3)
    t = np.array([[30.0, -30.0, 30.0], [1.0, 0.0, 0.0]])
    s = ctrl.sample_actions(t, np.zeros((2, 3)), n=200)
    assert np.all(np.abs(s) <= ACC + 1e-12)
    assert np.array_equal(s[0], np.tile(ACC * np.array([1.0, -1.0, 1.0]), (200, 1)))       # fully saturated
    assert np.abs(s[1, :, 0]).max() < ACC[0] and np.abs(s[1, :, 0] - 4.3).max() < 0.5      # an interior target is not


def test_diffusion_rejects_schedules_that_leak_the_prior_into_the_samples(monkeypatch):
    """K = 1 (or a schedule that ends too early) leaves ``N(0, I)`` start noise in the sample: std about 25 x too large."""
    for kwargs in ({"K": 1}, {"K": 2, "beta_end": 0.001}, {"K": 2, "beta_end": 0.01}):
        with pytest.raises(ValueError, match="ends too close"):
            DiffusionPolicyController(**kwargs)
    t, c = np.array([1.0, 0.0, 0.0]), np.zeros(3)
    ok = ({"K": 2}, {"K": 3}, {"K": 5}, {"K": 20}, {"K": 3, "beta_end": 0.2},
          {"K": 10, "schedule": "geometric", "beta_start": 0.003, "beta_end": 0.9})
    for kwargs in ok:                                    # accepted schedules give the designed std (within 6 %)
        ctrl = DiffusionPolicyController(seed=1, **kwargs)
        assert np.all(ctrl.prior_leak() <= 0.25 * ctrl.sigma), kwargs
        ratio = ctrl.sample_actions(t, c, n=6000).std(axis=0) / (ctrl.sigma * ACC)
        assert np.all(np.abs(ratio - 1.0) < 0.06), (kwargs, ratio)
    for k in range(2, 41):                               # the default betas: leak below 0.02 sigma for every K >= 2
        assert np.all(DiffusionPolicyController(K=k).prior_leak() < 0.02 * 0.01), k
    # prior_leak() is the actual inflation factor: with the check disabled the measured std ratio matches it
    monkeypatch.setattr(diffusion_module, "_MAX_LEAK", 1e9)
    for kwargs in ({"K": 1}, {"K": 2, "beta_end": 0.001}):
        ctrl = DiffusionPolicyController(seed=1, **kwargs)
        predicted = np.sqrt(1.0 + (ctrl.prior_leak() / ctrl.sigma) ** 2)
        ratio = ctrl.sample_actions(t, c, n=6000).std(axis=0) / (ctrl.sigma * ACC)
        assert np.all(predicted > 5.0) and np.allclose(ratio, predicted, rtol=0.05), (kwargs, ratio, predicted)


def test_diffusion_acceptance_is_statistical_and_the_tail_is_rare():
    """'Error < 0.05 within 3 s' is a property of the fixed test seeds, not a guarantee: the selected action carries the
    sampling noise. Measured on 20 000 independent agents at dt = 0.25 (target (1, 0, 0), seed 77): worst 0.0581, one agent
    in 20 000 above 0.05, 99.99th percentile 0.048; at dt = 0.1 the worst is 0.022. Here: 512 agents per target."""
    n = 512
    for dt, worst_bound in ((0.25, 0.065), (0.1, 0.03)):
        for target in DOC_TARGETS:
            errs, _ = run_loop(DiffusionPolicyController(seed=77), target, dt=dt, batch=n)
            worst = after(errs, dt).max(axis=0)          # per agent, from t = 3 s on
            assert np.mean(worst >= 0.05) <= 0.005, (dt, target, np.mean(worst >= 0.05))
            assert worst.max() < worst_bound, (dt, target, worst.max())


# -- weight files -----------------------------------------------------------------------------------------------------
def test_weight_files_load_with_the_name_they_were_saved_under(tmp_path):
    """``save_weights("policy")`` writes ``policy.npz``; the same string must load it (DRL and diffusion)."""
    t, c = _random_pairs(np.random.default_rng(21), 6)
    for make in (lambda init: DRLController(init=init, seed=1, hidden=(8, 8)),
                 lambda init: DiffusionPolicyController(init=init, seed=1, hidden=(20, 4))):
        src, dst = make("random"), make("analytic")      # same seed (same random streams), different weights
        name = tmp_path / f"policy_{type(src).__name__}"
        assert src.save_weights(name) == tmp_path / f"policy_{type(src).__name__}.npz"
        assert not np.array_equal(src.step(t, c, 0.05), dst.step(t, c, 0.05))
        dst.load_weights(name)                           # without the suffix
        dst.load_weights(str(name) + ".npz")             # and with it
        src.reset()
        dst.reset()
        assert np.array_equal(src.step(t, c, 0.05), dst.step(t, c, 0.05))
        with pytest.raises(FileNotFoundError):
            dst.load_weights(tmp_path / "does_not_exist")


@pytest.mark.parametrize("make", (lambda: DRLController(hidden=(8, 8)), lambda: DiffusionPolicyController()), ids=("drl", "diffusion"))
def test_malformed_weight_files_raise_value_error(make, tmp_path):
    ctrl = make()
    kind = "drl" if isinstance(ctrl, DRLController) else "diffusion"
    (tmp_path / "empty.npz").write_bytes(b"")
    (tmp_path / "junk.npz").write_bytes(b"PK\x03\x04 this is not a zip archive")
    (tmp_path / "text.npz").write_text("hello")
    for name in ("empty.npz", "junk.npz", "text.npz"):
        with pytest.raises(ValueError):
            ctrl.load_weights(tmp_path / name)
    np.savez(tmp_path / "kind_only.npz", kind=np.array(kind))                 # right kind, nothing else
    with pytest.raises(ValueError, match="missing"):
        ctrl.load_weights(tmp_path / "kind_only.npz")
    np.savez(tmp_path / "no_kind.npz", sizes=np.array([9, 3]))
    with pytest.raises(ValueError, match="not a"):
        ctrl.load_weights(tmp_path / "no_kind.npz")
    before = ctrl.get_weights()
    ctrl.save_weights(tmp_path / "good.npz")
    ctrl.load_weights(tmp_path / "good.npz")                                  # a valid file still loads
    assert all(np.array_equal(before[k], v) for k, v in ctrl.get_weights().items())


# -- constructor validation -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", NAMES)
def test_kp_and_seed_are_validated(name):
    for kp in (float("nan"), float("inf"), 0.0, -1.0, (1.0, float("nan"), 1.0)):
        with pytest.raises(ValueError):
            controllers.get_controller(name, kp=kp)
    for seed in (None, -1, float("nan"), "x"):
        with pytest.raises(ValueError):
            controllers.get_controller(name, seed=seed)
    with pytest.raises(ValueError):
        controllers.get_controller(name, plant=PlantParams(gain=(1.0, float("nan"), 1.0)))
    assert controllers.get_controller(name, kp=(3.0, 4.0, 5.0), seed=3).seed == 3


def test_gp_hyper_parameters_are_validated():
    with pytest.raises(ValueError, match="min_samples"):
        GPController(window=2)                           # default min_samples = 3 could never be reached
    with pytest.raises(ValueError, match="min_samples"):
        GPController(window=5, min_samples=6)
    for bad in ({"length_scale": float("nan")}, {"signal_var": float("inf")}, {"noise_var": float("nan")},
                {"comp_limit": float("nan")}, {"comp_limit": 0.0}, {"min_samples": 0}, {"window": 0}):
        with pytest.raises(ValueError):
            GPController(**bad)
    ctrl = GPController(window=2, min_samples=2)         # a small window is fine when min_samples fits in it
    us, _, active, _ = run_varying_dt(ctrl, DOC_TARGETS[0], [0.05] * 12)
    assert active[-1] and ctrl.n_samples == 2 and within_limits(us)


def test_diffusion_and_drl_scalar_parameters_are_validated():
    for bad in ({"sigma": float("nan")}, {"sigma": float("inf")}, {"mode_offset": float("nan")}, {"lam": float("nan")},
                {"agent_index": None}, {"agent_index": -1}):
        with pytest.raises(ValueError):
            DiffusionPolicyController(**bad)
    for bad in ({"explore_std": float("nan")}, {"explore_std": -0.1}):
        with pytest.raises(ValueError):
            DRLController(**bad)


# -- speed: regression guard, ~12-15 x above the measured best-of-10 times on a loaded shared machine ------------------
STEP_BUDGET = {"drl": 0.005, "gp": 0.15, "diffusion": 0.04}      # seconds per call for 128 agents; measured 0.3 / 10-14 / 3.3-5 ms


@pytest.mark.parametrize("name", NAMES)
def test_step_time_for_128_agents_is_reasonable(name):
    rng = np.random.default_rng(20)
    t, c = rng.uniform(-1, 1, (128, 3)), rng.uniform(-1, 1, (128, 3))
    ctrl = controllers.get_controller(name, **({"auto_update": False} if name == "gp" else {}))
    ctrl.reset(128)
    if name == "gp":                                     # fill the window so the timed call does the full Cholesky work
        _synthetic_transitions(ctrl, rng, 50, 128)
    ctrl.step(t, c, 0.05)
    times = []
    for _ in range(10):
        t0 = time.perf_counter()
        ctrl.step(t, c, 0.05)
        times.append(time.perf_counter() - t0)
    assert min(times) < STEP_BUDGET[name], (name, min(times))          # best of 10: robust against load spikes
