"""Acceptance tests of the CBF safety filter (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 4).

The constraint formulas and the QP oracle are re-implemented here from the specification (raw, un-normalised barrier
form and a brute-force candidate search), so the tests do not reuse the implementation under test.
"""
import json
import time

import numba
import numpy as np
import pytest

import safety
from planners.types import Obstacles, RobotLimits
from safety.base import BaseSafetyFilter
from safety.cbf import CBFSafetyFilter, filter_arrays, pack_obstacles

VMAX, GAMMA, MARGIN, SENSE, SHARE, STATIC_R = 4.0, 2.0, 0.15, 6.0, 0.5, 0.5
R0 = RobotLimits().radius
TOL = 1e-7


# --------------------------------------------------------------------------------------------- reference model
def ref_constraints(pos, r_self, agents, points, gamma=GAMMA, margin=MARGIN, sense=SENSE, share=SHARE, static_r=STATIC_R):
    """Constraints ``a . v >= rhs`` (raw barrier form) plus the barrier values of every sensed obstacle."""
    cons, hs = [], []
    for x, y, vx, vy, r, st in np.asarray(agents, dtype=float).reshape(-1, 6):
        d = np.asarray(pos, dtype=float) - (x, y)
        if np.linalg.norm(d) > sense:
            continue
        h = d @ d - (r_self + r + margin) ** 2
        rhs = -gamma * h if st > 0.5 else share * (-gamma * h + 2.0 * d @ np.array([vx, vy]))
        cons.append((2.0 * d, rhs))
        hs.append(h)
    for p in np.asarray(points, dtype=float).reshape(-1, 2):
        d = np.asarray(pos, dtype=float) - p
        if np.linalg.norm(d) > sense:
            continue
        h = d @ d - (r_self + static_r + margin) ** 2
        cons.append((2.0 * d, -gamma * h))
        hs.append(h)
    return cons, hs


def normalise(cons):
    return [(a / np.linalg.norm(a), rhs / np.linalg.norm(a)) for a, rhs in cons]


def violation(v, ncons, vmax=VMAX):
    """Largest violation (speed bound and normalised half-planes) at ``v``; <= 0 means satisfied."""
    v = np.asarray(v, dtype=float)
    return max([np.linalg.norm(v) - vmax] + [b - n @ v for n, b in ncons])


def oracle_qp(cmd, ncons, vmax=VMAX):
    """Brute-force optimum: enumerate every candidate of the 2-D active-set structure, keep the feasible nearest one."""
    cmd = np.asarray(cmd, dtype=float)
    cands = [cmd.copy(), cmd * min(1.0, vmax / max(np.linalg.norm(cmd), 1e-300))]
    if np.linalg.norm(cmd) > 0:
        cands.append(cmd * vmax / np.linalg.norm(cmd))
    for n, b in ncons:
        t = np.array([-n[1], n[0]])
        q = b * n
        cands.append(q + ((cmd - q) @ t) * t)
        if abs(b) <= vmax:
            s = np.sqrt(vmax ** 2 - b ** 2)
            cands += [q + s * t, q - s * t]
    for i in range(len(ncons)):
        for j in range(i + 1, len(ncons)):
            m = np.array([ncons[i][0], ncons[j][0]])
            if abs(np.linalg.det(m)) > 1e-12:
                cands.append(np.linalg.solve(m, [ncons[i][1], ncons[j][1]]))
    feas = [c for c in cands if violation(c, ncons, vmax) <= 1e-9]
    if not feas:
        return None
    return min(feas, key=lambda c: np.linalg.norm(c - cmd))


def grid_points(vmax=VMAX, step=0.04):
    g = np.arange(-vmax, vmax + step / 2, step)
    xx, yy = np.meshgrid(g, g)
    pts = np.c_[xx.ravel(), yy.ravel()]
    return pts[np.linalg.norm(pts, axis=1) <= vmax]


GRID = grid_points()


def grid_violation(ncons):
    v = np.linalg.norm(GRID, axis=1) - VMAX
    for n, b in ncons:
        v = np.maximum(v, b - GRID @ n)
    return v


def run_filter(f, pos, cmd, agents=(), points=()):
    obs = Obstacles(points=np.asarray(points, dtype=float).reshape(-1, 2), agents=np.asarray(agents, dtype=float).reshape(-1, 6))
    return f.filter((pos[0], pos[1], 0.3), (cmd[0], cmd[1], 0.5), obs)


@pytest.fixture(scope="module")
def cbf():
    return CBFSafetyFilter()


# -------------------------------------------------------------------------------------------------- basics
def test_registry_and_defaults(cbf):
    assert safety.available_safety_filters() == ["cbf"]
    f = safety.get_safety_filter("cbf")
    assert isinstance(f, CBFSafetyFilter) and isinstance(f, BaseSafetyFilter) and f.name == "cbf"
    assert (f.gamma, f.margin, f.sense_dist, f.static_radius, f.share) == (2.0, 0.15, 6.0, 0.5, 0.5)
    lim = RobotLimits(v_max=2.0, radius=0.4)
    assert CBFSafetyFilter(limits=lim).limits is lim
    for bad in ({"gamma": 0.0}, {"margin": -0.1}, {"sense_dist": 0.0}, {"share": 0.0}, {"share": 1.5}):
        with pytest.raises(ValueError):
            CBFSafetyFilter(**bad)


def test_omega_is_passed_through_and_clipped(cbf):
    out, info = cbf.filter((0, 0, 0), (1.0, 0.0, 0.7), Obstacles())
    assert out.tolist() == [1.0, 0.0, 0.7] and not info["modified"]
    out, info = cbf.filter((0, 0, 0), (1.0, 0.0, 10.0), Obstacles())
    assert out[2] == cbf.limits.w_max and info["modified"] and out[:2].tolist() == [1.0, 0.0]
    assert cbf.filter((0, 0, 0), (0, 0, -9.0), Obstacles())[0][2] == -cbf.limits.w_max


def test_speed_bound_is_enforced_without_obstacles(cbf):
    out, info = cbf.filter((0, 0, 0), (6.0, 8.0, 0.0), Obstacles())
    assert np.allclose(out[:2], (2.4, 3.2)) and info["modified"] and info["feasible"] and info["n_constraints"] == 0
    assert info["active"] == 1 and info["min_h"] == np.inf


def test_inputs_are_not_mutated(cbf):
    agents = np.array([[2.0, 0.0, -1.0, 0.0, 0.35, 0.0], [0.0, 2.5, 0.0, 0.0, 0.35, 1.0]])
    points = np.array([[1.5, 1.5]])
    obs = Obstacles(points=points.copy(), agents=agents.copy())
    pose, cmd = np.array([0.0, 0.0, 0.2]), np.array([4.0, 0.0, 1.0])
    pose0, cmd0 = pose.copy(), cmd.copy()
    cbf.filter(pose, cmd, obs)
    assert np.array_equal(pose, pose0) and np.array_equal(cmd, cmd0)
    assert np.array_equal(obs.agents, agents) and np.array_equal(obs.points, points)


def test_nonfinite_command_becomes_a_stop(cbf):
    out, info = cbf.filter((0, 0, 0), (np.nan, 1.0, np.nan), Obstacles())
    assert np.all(np.isfinite(out)) and out.tolist() == [0.0, 0.0, 0.0] and info["modified"]


# ----------------------------------------------------------------------------------------- constraint model
def test_static_point_constraint_matches_the_barrier_formula(cbf):
    # d = (-2, 0): h = 4 - (0.35 + 0.5 + 0.15)^2 = 3, bound: 2 d.v >= -gamma h  ->  vx <= gamma h / 4 = 1.5
    out, info = run_filter(cbf, (0.0, 0.0), (4.0, 0.0), points=[[2.0, 0.0]])
    assert out[0] == pytest.approx(1.5) and out[1] == pytest.approx(0.0)
    assert info["min_h"] == pytest.approx(3.0) and info["n_constraints"] == 1 and info["active"] == 1
    assert info["modified"] and info["feasible"]
    # a sideways component is untouched (closest point on the half-plane keeps the tangential part)
    out, _ = run_filter(cbf, (0.0, 0.0), (4.0, 1.0), points=[[2.0, 0.0]])
    assert out[0] == pytest.approx(1.5) and out[1] == pytest.approx(1.0)


def test_static_robot_takes_full_responsibility_and_moving_robot_half(cbf):
    static = [3.0, 0.0, 0.0, 0.0, 0.35, 1.0]
    moving = [3.0, 0.0, 0.0, 0.0, 0.35, 0.0]
    h = 9.0 - 0.85 ** 2
    out_s, _ = run_filter(cbf, (0.0, 0.0), (4.0, 0.0), agents=[static])
    out_m, _ = run_filter(cbf, (0.0, 0.0), (4.0, 0.0), agents=[moving])
    assert out_s[0] == pytest.approx(GAMMA * h / 6.0)               # full responsibility
    assert out_m[0] == pytest.approx(SHARE * GAMMA * h / 6.0)       # reciprocity share 0.5 scales the bound
    assert out_m[0] == pytest.approx(0.5 * out_s[0])
    # a static robot's reported velocity is ignored (it cannot move), a moving one's is used
    static_v = [3.0, 0.0, -3.0, 0.0, 0.35, 1.0]
    assert run_filter(cbf, (0.0, 0.0), (4.0, 0.0), agents=[static_v])[0][0] == pytest.approx(out_s[0])


def test_neighbour_velocity_enters_through_the_relative_velocity_term(cbf):
    h = 9.0 - 0.85 ** 2
    for vj in (-2.0, 0.0, 1.5):     # neighbour at +x moving with vx = vj (negative = towards the robot)
        out, _ = run_filter(cbf, (0.0, 0.0), (4.0, 0.0), agents=[[3.0, 0.0, vj, 0.0, 0.35, 0.0]])
        # raw form: 2 d.v_i >= share (-gamma h + 2 d.v_j) with d = (-3, 0)  ->  vx <= share (gamma h / 6 + vj)
        assert out[0] == pytest.approx(SHARE * (GAMMA * h / 6.0 + vj))
    # a fast approaching neighbour forces the robot to back off even though it commands a stop
    out, info = run_filter(cbf, (0.0, 0.0), (0.0, 0.0), agents=[[3.0, 0.0, -4.0, 0.0, 0.35, 0.0]])
    assert out[0] < 0.0 and info["modified"] and info["feasible"]


def test_neighbour_radius_and_margin_change_the_barrier(cbf):
    small = run_filter(cbf, (0, 0), (4, 0), agents=[[3.0, 0.0, 0, 0, 0.2, 1.0]])
    big = run_filter(cbf, (0, 0), (4, 0), agents=[[3.0, 0.0, 0, 0, 0.6, 1.0]])
    assert big[1]["min_h"] == pytest.approx(9.0 - (R0 + 0.6 + MARGIN) ** 2)
    assert small[1]["min_h"] == pytest.approx(9.0 - (R0 + 0.2 + MARGIN) ** 2)
    assert big[0][0] < small[0][0]
    wide = CBFSafetyFilter(margin=0.5)
    assert run_filter(wide, (0, 0), (4, 0), points=[[3.0, 0.0]])[1]["min_h"] == pytest.approx(9.0 - (R0 + 0.5 + 0.5) ** 2)


def test_sense_distance_limits_the_neighbourhood(cbf):
    far = run_filter(cbf, (0, 0), (4, 0), agents=[[6.5, 0.0, -4.0, 0.0, 0.35, 0.0]], points=[[0.0, 6.5]])
    assert far[1]["n_constraints"] == 0 and far[0].tolist() == [4.0, 0.0, 0.5] and not far[1]["modified"]
    near = run_filter(cbf, (0, 0), (4, 0), agents=[[5.9, 0.0, 0, 0, 0.35, 1.0]], points=[[0.0, 5.9]])
    assert near[1]["n_constraints"] == 2
    short = CBFSafetyFilter(sense_dist=3.0)
    assert run_filter(short, (0, 0), (4, 0), agents=[[3.5, 0.0, 0, 0, 0.35, 1.0]])[1]["n_constraints"] == 0
    assert run_filter(short, (0, 0), (4, 0), agents=[[2.5, 0.0, 0, 0, 0.35, 1.0]])[1]["n_constraints"] == 1


def test_min_h_is_the_smallest_barrier_value(cbf):
    agents = [[3.0, 0.0, 0, 0, 0.35, 1.0], [0.0, -2.0, 0.5, 0.0, 0.3, 0.0]]
    points = [[-1.5, 0.5]]
    cons, hs = ref_constraints((0.0, 0.0), R0, agents, points)
    _, info = run_filter(cbf, (0, 0), (1, 0), agents=agents, points=points)
    assert info["n_constraints"] == 3 and info["min_h"] == pytest.approx(min(hs))


# ---------------------------------------------------------------------------------- acceptance: safe / unsafe
def test_safe_commands_pass_unchanged(cbf):
    rng = np.random.default_rng(1)
    n_checked = 0
    for _ in range(300):
        pos = rng.uniform(-3, 3, 2)
        agents = np.c_[rng.uniform(-6, 6, (4, 2)) + pos, rng.uniform(-3, 3, (4, 2)), rng.uniform(0.25, 0.5, 4),
                       rng.integers(0, 2, 4)]
        points = rng.uniform(-6, 6, (3, 2)) + pos
        cons, hs = ref_constraints(pos, R0, agents, points)
        if hs and min(hs) < 0:
            continue    # start inside a margin: not a "safe start" case
        cmd = rng.uniform(-1, 1, 2) * VMAX / np.sqrt(2)
        if violation(cmd, normalise(cons)) > -1e-6:
            continue    # command is not strictly safe
        out, info = run_filter(cbf, pos, cmd, agents, points)
        assert out[:2].tolist() == cmd.tolist() and not info["modified"] and info["feasible"] and info["active"] == 0
        n_checked += 1
    assert n_checked >= 100


def test_zero_command_is_safe_whenever_all_barriers_are_nonnegative(cbf):
    # v = 0 satisfies grad_h . v >= -gamma h for static obstacles as long as h >= 0
    out, info = run_filter(cbf, (0, 0), (0, 0), agents=[[1.05, 0.0, 0, 0, 0.35, 1.0]], points=[[0.0, 1.05], [-1.05, 0.0]])
    assert out[:2].tolist() == [0.0, 0.0] and not info["modified"] and info["feasible"]


def _random_collision_case(rng):
    """Robot at a random point, one obstacle of a random kind ahead (or several), command straight at it at v_max."""
    pos = rng.uniform(-5, 5, 2)
    ang = rng.uniform(0, 2 * np.pi)
    u = np.array([np.cos(ang), np.sin(ang)])
    dist = rng.uniform(1.15, 4.0)
    kind = rng.integers(0, 3)
    agents, points = [], []
    if kind == 0:
        points.append(pos + dist * u)
    elif kind == 1:
        agents.append([*(pos + dist * u), 0.0, 0.0, rng.uniform(0.25, 0.5), 1.0])
    else:
        agents.append([*(pos + dist * u), *(rng.uniform(-3, 3, 2)), rng.uniform(0.25, 0.5), 0.0])
    if rng.random() < 0.5:   # extra clutter that is not necessarily binding
        points.append(pos + rng.uniform(-4, 4, 2))
    return pos, u * VMAX, np.array(agents).reshape(-1, 6), np.array(points).reshape(-1, 2)


def test_command_into_an_obstacle_is_modified_and_all_constraints_hold(cbf):
    rng = np.random.default_rng(2)
    n_mod = 0
    for _ in range(400):
        pos, cmd, agents, points = _random_collision_case(rng)
        cons, hs = ref_constraints(pos, R0, agents, points)
        if hs and min(hs) < 0:
            continue
        out, info = run_filter(cbf, pos, cmd, agents, points)
        ncons = normalise(cons)
        assert info["modified"] == (violation(cmd, ncons) > 1e-9)
        if oracle_qp(cmd, ncons) is None:            # e.g. a fast neighbour plus a wall in the escape direction
            assert not info["feasible"]
            continue
        assert info["feasible"]
        # independent verification with the raw (un-normalised) constraint form
        assert np.linalg.norm(out[:2]) <= VMAX + TOL
        for a, rhs in cons:
            assert a @ out[:2] - rhs >= -TOL * np.linalg.norm(a)
        n_mod += info["modified"]
    assert n_mod >= 250


def test_command_at_a_static_point_and_a_static_robot_is_cut_back(cbf):
    for kw in ({"points": [[2.0, 0.0]]}, {"agents": [[2.0, 0.0, 0.0, 0.0, 0.35, 1.0]]}):
        out, info = run_filter(cbf, (0, 0), (4.0, 0.0), **kw)
        assert info["modified"] and info["feasible"] and 0.0 <= out[0] < 4.0
    out, info = run_filter(cbf, (0, 0), (4.0, 0.0), points=[[1.05, 0.0]])   # h = 1.1025 - 1 = 0.1025
    assert out[0] == pytest.approx(GAMMA * (1.05 ** 2 - 1.0) / (2 * 1.05))  # creeps in at gamma h / (2 D), never crosses


# --------------------------------------------------------------------------------- acceptance: infeasibility
def test_boxed_in_robot_brakes_and_reports_infeasible(cbf):
    cage = [[0.8, 0.0], [-0.8, 0.0], [0.0, 0.8], [0.0, -0.8]]      # every barrier is negative: h = 0.64 - 1 = -0.36
    out, info = run_filter(cbf, (0, 0), (3.0, 2.0), points=cage)
    assert not info["feasible"] and info["modified"] and info["n_constraints"] == 4
    assert np.linalg.norm(out[:2]) < 1e-6 and out[2] == 0.5         # brake; omega still passes through
    assert not np.allclose(out[:2], (3.0, 2.0))                     # never the raw command
    # boxed in by two static robots in a corridor that is too narrow for the margin
    out, info = run_filter(cbf, (0, 0), (0.0, 4.0), agents=[[0.0, 0.7, 0, 0, 0.35, 1.0], [0.0, -0.7, 0, 0, 0.35, 1.0]])
    assert not info["feasible"] and np.linalg.norm(out[:2]) < 1e-6


def test_infeasible_fallback_is_the_minimum_violation_velocity(cbf):
    rng = np.random.default_rng(3)
    n_infeasible = 0
    for _ in range(80):
        k = rng.integers(2, 6)
        ang, dist = rng.uniform(0, 2 * np.pi, k), rng.uniform(0.4, 0.95, k)       # all inside the barrier radius 1.0
        pts = dist[:, None] * np.c_[np.cos(ang), np.sin(ang)]
        cmd = rng.uniform(-VMAX, VMAX, 2) / np.sqrt(2)
        out, info = run_filter(cbf, (0.0, 0.0), cmd, points=pts)
        ncons = normalise(ref_constraints((0.0, 0.0), R0, [], pts)[0])
        if oracle_qp(cmd, ncons) is not None:
            assert info["feasible"]
            continue
        n_infeasible += 1
        assert not info["feasible"] and info["modified"]
        v = out[:2]
        assert np.linalg.norm(v) <= VMAX + 1e-9
        v_cmd_violation = violation(cmd, ncons)
        assert violation(v, ncons) <= violation(np.zeros(2), ncons) + 1e-9      # no worse than braking to a stop
        assert violation(v, ncons) <= v_cmd_violation + 1e-9                    # nor worse than the raw command
        assert violation(v, ncons) <= grid_violation(ncons).min() + 1e-6        # nothing on the grid violates less
    assert n_infeasible >= 20


def test_single_deep_overlap_flees_at_full_speed(cbf):
    # static point 0.2 away: escaping needs gamma (R^2 - d^2) / (2 d) = 4.8 > v_max, so the set is infeasible;
    # the minimum-violation velocity is the fastest escape.
    out, info = run_filter(cbf, (0.0, 0.0), (0.0, 0.0), points=[[0.2, 0.0]])
    assert not info["feasible"] and out[0] == pytest.approx(-VMAX) and out[1] == pytest.approx(0.0, abs=1e-6)


def test_tight_but_feasible_corridor_stays_feasible(cbf):
    # walls exactly one cell to each side: h = 0 on both sides, sliding along the corridor is allowed
    walls = [[0.0, 1.0], [0.0, -1.0]]
    out, info = run_filter(cbf, (0, 0), (3.0, 0.0), points=walls)
    assert info["feasible"] and not info["modified"] and out[:2].tolist() == [3.0, 0.0]
    out, info = run_filter(cbf, (0, 0), (3.0, 3.0), points=walls)
    assert info["feasible"] and info["modified"] and out[1] == pytest.approx(0.0, abs=1e-6) and out[0] == pytest.approx(3.0)


# ------------------------------------------------------------------------------------- acceptance: optimality
def _random_constraint_problem(rng, k):
    pos = np.zeros(2)
    agents, points = [], []
    for _ in range(k):
        ang, dist = rng.uniform(0, 2 * np.pi), rng.uniform(0.9, 5.5)
        p = dist * np.array([np.cos(ang), np.sin(ang)])
        c = rng.integers(0, 3)
        if c == 0:
            points.append(p)
        elif c == 1:
            agents.append([*p, 0.0, 0.0, rng.uniform(0.25, 0.5), 1.0])
        else:
            agents.append([*p, *rng.uniform(-4, 4, 2), rng.uniform(0.25, 0.5), 0.0])
    cmd = rng.uniform(-1.1, 1.1, 2) * VMAX
    return pos, cmd, np.array(agents).reshape(-1, 6), np.array(points).reshape(-1, 2)


@pytest.mark.parametrize("k, n_cases", [(2, 500), (3, 250), (5, 250)])
def test_qp_matches_the_brute_force_optimum(cbf, k, n_cases):
    rng = np.random.default_rng(10 + k)
    n_feasible = n_infeasible = n_active = 0
    for _ in range(n_cases):
        pos, cmd, agents, points = _random_constraint_problem(rng, k)
        ncons = normalise(ref_constraints(pos, R0, agents, points)[0])
        best = oracle_qp(cmd, ncons)
        out, info = run_filter(cbf, pos, cmd, agents, points)
        if best is None:
            assert not info["feasible"]
            n_infeasible += 1
            continue
        assert info["feasible"]
        assert np.allclose(out[:2], best, atol=1e-6), (out[:2], best)
        assert violation(out[:2], ncons) <= TOL
        n_feasible += 1
        n_active += info["modified"]
    assert n_feasible >= n_cases // 2 and n_active >= n_cases // 6
    # both branches are exercised (k = 2 produces infeasible sets too, larger k more often)


def test_qp_result_is_not_beaten_by_any_grid_point(cbf):
    rng = np.random.default_rng(4)
    checked = 0
    for _ in range(120):
        pos, cmd, agents, points = _random_constraint_problem(rng, 2)
        ncons = normalise(ref_constraints(pos, R0, agents, points)[0])
        out, info = run_filter(cbf, pos, cmd, agents, points)
        if not info["feasible"]:
            continue
        ok = grid_violation(ncons) <= 1e-9
        assert np.linalg.norm(GRID[ok] - cmd, axis=1).min(initial=np.inf) >= np.linalg.norm(out[:2] - cmd) - 1e-9
        checked += 1
    assert checked >= 60


def test_parallel_and_duplicate_constraints_are_handled(cbf):
    # two static points on opposite sides give exactly anti-parallel lines; duplicates give identical lines
    pts = [[2.0, 0.0], [-2.5, 0.0], [2.0, 0.0], [2.0, 0.0]]
    for cmd in ((4.0, 0.0), (-4.0, 1.0), (1.0, 3.0)):
        out, info = run_filter(cbf, (0, 0), cmd, points=pts)
        ncons = normalise(ref_constraints((0.0, 0.0), R0, [], pts)[0])
        best = oracle_qp(np.array(cmd), ncons)
        assert info["feasible"] and np.allclose(out[:2], best, atol=1e-6)


# ------------------------------------------------------------------------------------------ batch / arrays
def _random_batch(rng, b):
    poses = np.c_[rng.uniform(-4, 4, (b, 2)), rng.uniform(-3, 3, b)]
    cmds = np.c_[rng.uniform(-1.2, 1.2, (b, 2)) * VMAX, rng.uniform(-4, 4, b)]
    obstacles = []
    for i in range(b):
        k, m = rng.integers(0, 7), rng.integers(0, 6)
        agents = np.c_[poses[i, :2] + rng.uniform(-5, 5, (k, 2)), rng.uniform(-3, 3, (k, 2)),
                       rng.uniform(0.25, 0.5, k), rng.integers(0, 2, k)]
        obstacles.append(Obstacles(points=poses[i, :2] + rng.uniform(-5, 5, (m, 2)), agents=agents))
    return poses, cmds, obstacles


def test_batch_equals_loop_bit_for_bit_and_is_thread_independent(cbf):
    rng = np.random.default_rng(5)
    poses, cmds, obstacles = _random_batch(rng, 96)
    out, info = cbf.filter_batch(poses, cmds, obstacles)
    assert out.shape == (96, 3)
    ref = [cbf.filter(poses[i], cmds[i], obstacles[i]) for i in range(96)]
    assert np.array_equal(out, np.array([r[0] for r in ref]))
    for key, dtype in (("active", int), ("feasible", bool), ("modified", bool), ("n_constraints", int), ("min_h", float)):
        assert info[key].shape == (96,)
        assert np.array_equal(info[key], np.array([r[1][key] for r in ref], dtype=dtype)), key
    assert info["modified"].sum() > 10
    original = numba.get_num_threads()
    try:
        for n in sorted({1, 2, min(3, numba.config.NUMBA_NUM_THREADS)}):
            numba.set_num_threads(n)
            out_n, info_n = cbf.filter_batch(poses, cmds, obstacles)
            assert np.array_equal(out_n, out) and all(np.array_equal(info_n[k], info[k]) for k in info)
    finally:
        numba.set_num_threads(original)


def test_batch_with_empty_neighbourhoods_and_the_array_api(cbf):
    out, info = cbf.filter_batch(np.zeros((3, 3)), np.array([[1.0, 0, 0], [0, 2.0, 9.0], [5.0, 0, 0]]), [Obstacles()] * 3)
    assert out.tolist() == [[1.0, 0, 0], [0, 2.0, cbf.limits.w_max], [4.0, 0, 0]]
    assert info["modified"].tolist() == [False, True, True] and info["feasible"].all()
    assert cbf.filter_batch(np.zeros((0, 3)), np.zeros((0, 3)), [])[0].shape == (0, 3)
    with pytest.raises(ValueError):
        cbf.filter_batch(np.zeros((2, 3)), np.zeros((2, 3)), [Obstacles()])
    # array API == batch API on the same packed data, also with the padded layout documented in filter_arrays
    rng = np.random.default_rng(6)
    poses, cmds, obstacles = _random_batch(rng, 32)
    neigh, pts = pack_obstacles(obstacles)
    assert neigh.shape[0] == 32 and neigh.shape[2] == 6 and pts.shape[2] == 2
    lin, info_a = cbf.filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts)
    out, info_b = cbf.filter_batch(poses, cmds, obstacles)
    assert np.array_equal(lin, out[:, :2]) and np.array_equal(info_a["feasible"], info_b["feasible"])
    lin2, _ = filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts, R0, VMAX, GAMMA, MARGIN, SENSE, STATIC_R, SHARE)
    assert np.array_equal(lin, lin2)
    lin3, info3 = cbf.filter_arrays(poses[:, :2], cmds[:, :2], None, None)             # no neighbours at all
    assert np.allclose(np.linalg.norm(lin3, axis=1), np.minimum(np.linalg.norm(cmds[:, :2], axis=1), VMAX))
    assert (info3["n_constraints"] == 0).all()
    per_robot_radius, _ = cbf.filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts, radius=np.full(32, R0))
    assert np.array_equal(per_robot_radius, lin)
    frozen = [a.copy() for a in (poses[:, :2], cmds[:, :2], neigh, pts)]
    for a in frozen:
        a.flags.writeable = False           # read-only inputs (e.g. views of shared state) must work
    assert np.array_equal(cbf.filter_arrays(*frozen)[0], lin)
    with pytest.raises(ValueError):
        cbf.filter_arrays(poses[:, :2], cmds[:, :1], neigh, pts)
    with pytest.raises(ValueError):
        cbf.filter_arrays(poses[:, :2], cmds[:, :2], neigh[:, :, :5], pts)


def test_timing_b128_with_8_neighbours(cbf, capsys):
    rng = np.random.default_rng(7)
    b = 128
    poses = np.c_[rng.uniform(0, 30, (b, 2)), np.zeros(b)]
    cmds = np.c_[rng.uniform(-1, 1, (b, 2)) * VMAX, np.zeros(b)]
    obstacles = []
    for i in range(b):
        agents = np.c_[poses[i, :2] + rng.uniform(-4, 4, (8, 2)), rng.uniform(-2, 2, (8, 2)), np.full(8, 0.35), np.zeros(8)]
        obstacles.append(Obstacles(points=poses[i, :2] + rng.uniform(-4, 4, (6, 2)), agents=agents))
    neigh, pts = pack_obstacles(obstacles)
    cbf.filter_batch(poses, cmds, obstacles)                     # warm-up (compilation / cache load)
    cbf.filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts)

    def timed(fn, n=40):
        """(best, median) in ms. The best run is what the assertions use: a loaded machine inflates the median (a busy
        thread pool most of all) but not the fastest of many runs."""
        ts = []
        for _ in range(n):
            t0 = time.perf_counter()
            fn()
            ts.append(time.perf_counter() - t0)
        return float(np.min(ts)) * 1e3, float(np.median(ts)) * 1e3

    def run_arrays():
        return cbf.filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts)

    def run_batch():
        return cbf.filter_batch(poses, cmds, obstacles)

    (t_arr, t_arr_med), (t_batch, t_batch_med) = timed(run_arrays), timed(run_batch)
    t_loop, _ = timed(lambda: [cbf.filter(poses[i], cmds[i], obstacles[i]) for i in range(b)], n=10)
    threads = numba.get_num_threads()
    numba.set_num_threads(1)
    try:
        (t_arr1, _), (t_batch1, _) = timed(run_arrays, n=60), timed(run_batch, n=60)
    finally:
        numba.set_num_threads(threads)
    n_mod = int(run_batch()[1]["modified"].sum())
    with capsys.disabled():
        print(f"\n[timing] B=128, 8 neighbours + 6 points, {n_mod}/128 modified, best (median) of N runs: "
              f"{threads} threads: filter_arrays {t_arr:.3f} ({t_arr_med:.3f}) ms, filter_batch incl. packing {t_batch:.3f} "
              f"({t_batch_med:.3f}) ms; 1 thread: {t_arr1:.3f} / {t_batch1:.3f} ms; python loop of filter() {t_loop:.2f} ms")
    assert t_arr < 20.0 and t_batch < 50.0
    # one thread has no pool hand-off to be disturbed by other jobs, so its bounds can be tight: about 15x above the
    # 0.13 / 0.28 ms measured on a quiet machine, i.e. a >= 15x regression of the kernel or of the packing fails
    assert t_arr1 < 2.0 and t_batch1 < 4.0
    assert 3.0 * t_arr1 < t_loop        # the array kernel stays several times cheaper than looping filter() (13x measured)


# -------------------------------------------------------------------- configurable parameters (all three APIs)
CONFIGS = {
    # every value differs from the defaults so that a hard-coded default changes the result
    "tight": dict(limits=RobotLimits(v_max=2.0, w_max=1.0, radius=0.5), gamma=1.0, margin=0.3, sense_dist=4.0,
                  static_radius=0.7, share=0.8),
    "wide": dict(limits=RobotLimits(v_max=6.0, w_max=0.4, radius=0.25), gamma=5.0, margin=0.05, sense_dist=9.0,
                 static_radius=0.3, share=1.0),
}


def cfg_reference(cfg, pos, agents, points):
    cons, hs = ref_constraints(pos, cfg["limits"].radius, agents, points, gamma=cfg["gamma"], margin=cfg["margin"],
                               sense=cfg["sense_dist"], share=cfg["share"], static_r=cfg["static_radius"])
    return normalise(cons), hs


def custom_case(rng, cfg):
    """Random robot with 0-3 neighbours and 0-2 static points, some beyond the sensing range, some inside a barrier;
    every fourth case is a crowd of static points inside the barrier radius (mostly infeasible)."""
    lim = cfg["limits"]
    pos = rng.uniform(-5, 5, 2)
    k, m = int(rng.integers(0, 4)), int(rng.integers(0, 3))
    lo, hi = lim.radius + 0.25 + cfg["margin"], cfg["sense_dist"] + 1.0

    def around(n, lo=lo, hi=hi):
        ang, dist = rng.uniform(0, 2 * np.pi, n), rng.uniform(lo, hi, n)
        return pos + dist[:, None] * np.c_[np.cos(ang), np.sin(ang)]

    agents = np.c_[around(k), rng.uniform(-0.75, 0.75, (k, 2)) * lim.v_max, rng.uniform(0.25, 0.5, k), rng.integers(0, 2, k)]
    cmd = np.r_[rng.uniform(-1.3, 1.3, 2) * lim.v_max, rng.uniform(-3.0, 3.0)]
    if rng.random() < 0.25:
        barrier = lim.radius + cfg["static_radius"] + cfg["margin"]
        return pos, cmd, agents[:0], around(int(rng.integers(3, 6)), 0.4 * barrier, 0.95 * barrier)
    return pos, cmd, agents, around(m)


@pytest.mark.parametrize("name", sorted(CONFIGS))
def test_configured_limits_and_barrier_parameters_are_honoured(name):
    """v_max, w_max, radius, gamma, margin, sense_dist, static_radius and share must reach filter(), filter_arrays()
    and filter_batch(); each is checked against the reference formula, not against the filter's own defaults."""
    cfg = CONFIGS[name]
    lim = cfg["limits"]
    f = CBFSafetyFilter(**cfg)
    rng = np.random.default_rng(30)
    cases = [custom_case(rng, cfg) for _ in range(160)]
    stats = {"feasible": 0, "infeasible": 0, "modified": 0, "speed_clamped": 0, "omega_clipped": 0, "moving": 0}
    singles = []
    for pos, cmd, agents, points in cases:
        ncons, hs = cfg_reference(cfg, pos, agents, points)
        out, info = f.filter((pos[0], pos[1], 0.0), cmd, Obstacles(points=points, agents=agents))
        singles.append((out, info))
        assert out[2] == pytest.approx(np.clip(cmd[2], -lim.w_max, lim.w_max), abs=1e-12)
        assert info["n_constraints"] == len(hs)
        assert (info["min_h"] == np.inf) if not hs else info["min_h"] == pytest.approx(min(hs))
        assert np.linalg.norm(out[:2]) <= lim.v_max + 1e-9
        best = oracle_qp(cmd[:2], ncons, vmax=lim.v_max)
        if best is None:
            assert not info["feasible"]
            stats["infeasible"] += 1
        else:
            assert info["feasible"] and np.allclose(out[:2], best, atol=1e-6), (out[:2], best)
            assert violation(out[:2], ncons, lim.v_max) <= TOL
            stats["feasible"] += 1
        stats["modified"] += info["modified"]
        stats["speed_clamped"] += np.linalg.norm(cmd[:2]) > lim.v_max
        stats["omega_clipped"] += abs(cmd[2]) > lim.w_max
        stats["moving"] += int((agents[:, 5] < 0.5).any())
    assert stats["feasible"] >= 100 and stats["infeasible"] >= 5 and stats["modified"] >= 60, stats
    assert stats["speed_clamped"] >= 30 and stats["omega_clipped"] >= 60 and stats["moving"] >= 40, stats

    poses = np.array([[c[0][0], c[0][1], 0.0] for c in cases])
    cmds = np.array([c[1] for c in cases])
    obstacles = [Obstacles(points=c[3], agents=c[2]) for c in cases]
    out_b, info_b = f.filter_batch(poses, cmds, obstacles)
    assert np.array_equal(out_b, np.array([o for o, _ in singles]))
    for key in ("active", "feasible", "modified", "n_constraints", "min_h"):
        assert np.array_equal(info_b[key], np.array([i[key] for _, i in singles])), key
    neigh, pts = pack_obstacles(obstacles)
    lin, info_a = f.filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts)
    assert np.array_equal(lin, out_b[:, :2])
    for key in ("active", "feasible", "n_constraints", "min_h"):
        assert np.array_equal(info_a[key], info_b[key]), key
    lin_fn, _ = filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts, lim.radius, lim.v_max, cfg["gamma"], cfg["margin"],
                              cfg["sense_dist"], cfg["static_radius"], cfg["share"])
    assert np.array_equal(lin_fn, lin)
    lin_r, _ = f.filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts, radius=np.full(len(cases), lim.radius))
    assert np.array_equal(lin_r, lin)
    lin_big, _ = f.filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts, radius=np.full(len(cases), lim.radius + 0.2))
    assert not np.array_equal(lin_big, lin)          # an explicit per-robot radius overrides limits.radius


def test_failed_verification_falls_back_to_braking(monkeypatch):
    """The solver result is re-checked against every constraint. A solver that claims success with a violating point
    must not get through: the filter brakes instead (0 satisfies these constraints, so the fallback is a certified stop)."""
    import safety.cbf as mod

    def lying_solve(tx, ty, nbuf, bbuf, cnt, vmax, relax):
        return 3.9, 0.0, True

    def call():
        return mod._filter_one.py_func(0.0, 0.0, 4.0, 0.0, R0, np.zeros((0, 6)), np.array([[2.0, 0.0]]), VMAX, GAMMA, MARGIN,
                                       SENSE, STATIC_R, SHARE, np.empty((1, 2)), np.empty(1))

    ox, oy, active, feasible, modified, min_h, sensed = call()          # real solver through the interpreter path
    assert (ox, oy) == pytest.approx((1.5, 0.0)) and feasible and modified and sensed == 1
    monkeypatch.setattr(mod, "_solve", lying_solve)
    ox, oy, active, feasible, modified, min_h, sensed = call()
    assert (ox, oy) == (0.0, 0.0) and modified and sensed == 1          # not the lying (3.9, 0)
    assert feasible                                                     # v = 0 is a verified point of the set
    ncons = normalise(ref_constraints((0.0, 0.0), R0, [], [[2.0, 0.0]])[0])
    assert violation((ox, oy), ncons) <= TOL and violation((3.9, 0.0), ncons) > 1.0


# ------------------------------------------------------------------------------------ invalid data and configuration
def test_info_uses_plain_python_types_and_is_json_serialisable(cbf):
    for cmd in ((1.0, 0.0, 0.0), (6.0, 0.0, 0.0), (1.0, 0.0, 9.0), (np.nan, 0.0, 0.0)):
        _, info = cbf.filter((0, 0, 0), cmd, Obstacles())
        assert type(info["modified"]) is bool and type(info["feasible"]) is bool
        assert type(info["active"]) is int and type(info["n_constraints"]) is int and type(info["min_h"]) is float
        json.dumps(info)
    _, info = cbf.filter((0, 0, 0), (1.0, 0.0, 0.0), Obstacles())
    assert info["modified"] is False
    _, info = cbf.filter_batch(np.zeros((2, 3)), np.array([[1.0, 0, 0], [9.0, 0, 0]]), [Obstacles()] * 2)
    assert info["modified"].dtype == bool and info["feasible"].dtype == bool and info["modified"].tolist() == [False, True]


def test_pose_and_command_shapes_are_validated(cbf):
    with pytest.raises(ValueError):
        cbf.filter(np.zeros((4, 3)), np.zeros(3), Obstacles())          # a batch of poses is not one pose
    with pytest.raises(ValueError):
        cbf.filter((0.0,), np.zeros(3), Obstacles())
    with pytest.raises(ValueError):
        cbf.filter((0.0, 0.0, 0.0, 0.0), np.zeros(3), Obstacles())
    with pytest.raises(ValueError):
        cbf.filter((0.0, 0.0), np.zeros(2), Obstacles())
    wall = Obstacles(points=[[2.0, 0.0]])
    assert np.array_equal(cbf.filter((0.0, 0.0), (4.0, 0.0, 0.0), wall)[0], cbf.filter((0.0, 0.0, 1.0), (4.0, 0.0, 0.0), wall)[0])


def test_invalid_own_state_fails_closed(cbf):
    wall = Obstacles(points=[[2.0, 0.0]])
    for pose in ((np.nan, 0.0, 0.0), (0.0, np.nan, 0.0), (np.inf, 0.0, 0.0)):
        out, info = cbf.filter(pose, (1.0, 0.0, 0.4), wall)             # used to return the raw command with feasible=True
        assert out.tolist() == [0.0, 0.0, 0.4] and not info["feasible"] and info["modified"]
        assert info["n_constraints"] == 0 and info["min_h"] == np.inf
    out, info = cbf.filter((np.nan, 0.0, 0.0), (0.0, 0.0, 0.0), wall)   # already a stop: not modified, still flagged
    assert out.tolist() == [0.0, 0.0, 0.0] and not info["feasible"] and not info["modified"]
    # arrays API: a NaN / negative own radius or a NaN position brakes that row only
    pos, cmd = np.array([[0.0, 0.0], [np.nan, 0.0], [0.0, 0.0], [0.0, 0.0]]), np.tile([3.0, 0.0], (4, 1))
    pts = np.tile([[[2.0, 0.0]]], (4, 1, 1))
    out, info = cbf.filter_arrays(pos, cmd, None, pts, radius=np.array([R0, R0, np.nan, -0.1]))
    assert out[0, 0] == pytest.approx(1.5) and out[1:].tolist() == [[0.0, 0.0]] * 3
    assert info["feasible"].tolist() == [True, False, False, False] and info["modified"].tolist() == [True] * 4
    out, info = cbf.filter_arrays(pos[:1], cmd[:1], None, pts[:1], radius=np.nan)
    assert out.tolist() == [[0.0, 0.0]] and info["feasible"].tolist() == [False]


def test_neighbour_without_a_usable_barrier_fails_closed(cbf):
    for bad in (np.nan, -0.2, np.inf):
        out, info = cbf.filter((0, 0, 0), (1.0, 0.0, 0.0), Obstacles(agents=[[2.0, 0.0, 0.0, 0.0, bad, 0.0]]))
        assert out.tolist() == [0.0, 0.0, 0.0] and not info["feasible"] and info["modified"] and info["n_constraints"] == 1
    # outside the sensing range the row is irrelevant, whatever it holds
    out, info = cbf.filter((0, 0, 0), (1.0, 0.0, 0.0), Obstacles(agents=[[9.0, 0.0, 0.0, 0.0, np.nan, 0.0]]))
    assert out.tolist() == [1.0, 0.0, 0.0] and info["feasible"] and info["n_constraints"] == 0
    # NaN padding rows are ignored, an unknown velocity of a moving neighbour counts as zero, a NaN flag as static
    agents = [[np.nan, np.nan, np.nan, np.nan, np.nan, np.nan], [3.0, 0.0, np.nan, np.nan, 0.35, 0.0]]
    h = 9.0 - 0.85 ** 2
    out, info = cbf.filter((0, 0, 0), (4.0, 0.0, 0.0), Obstacles(agents=agents))
    assert info["feasible"] and info["n_constraints"] == 1 and out[0] == pytest.approx(SHARE * GAMMA * h / 6.0)
    out, _ = cbf.filter((0, 0, 0), (4.0, 0.0, 0.0), Obstacles(agents=[[3.0, 0.0, 0.0, 0.0, 0.35, np.nan]]))
    assert out[0] == pytest.approx(GAMMA * h / 6.0)
    # the robot listed among its own neighbours: no direction, used to flee at full speed along +x whatever it was told
    out, info = cbf.filter((1.0, 1.0, 0.0), (4.0, 0.0, 0.0), Obstacles(agents=[[1.0, 1.0, 0.0, 0.0, R0, 0.0]]))
    assert out.tolist() == [0.0, 0.0, 0.0] and not info["feasible"] and info["modified"]
    # the valid constraints still bound the braking action: a fast neighbour closing in makes v = 0 unsafe
    closing = [3.0, 0.0, -4.0, 0.0, R0, 0.0]
    out, info = run_filter(cbf, (0, 0), (0.0, 0.0), agents=[closing, [0.0, 3.0, 0.0, 0.0, np.nan, 0.0]])
    ncons = normalise(ref_constraints((0.0, 0.0), R0, [closing], [])[0])
    assert not info["feasible"] and out[0] < 0.0 and violation(out[:2], ncons) <= TOL


def test_faults_are_row_independent_and_identical_in_every_api(cbf):
    rng = np.random.default_rng(31)
    poses, cmds, obstacles = _random_batch(rng, 40)
    poses[3, 0] = np.nan
    poses[11, 1] = np.inf
    n_bad = 2
    for i in range(12, 40):
        if len(obstacles[i].agents) and n_bad < 8:
            obstacles[i].agents[0, 4] = (np.nan, -1.0, np.inf)[n_bad % 3]
            obstacles[i].agents[0, :2] = poses[i, :2] + 1.5
            n_bad += 1
    obstacles[9] = Obstacles(agents=np.array([[*poses[9, :2], 0.0, 0.0, R0, 0.0]]))       # listed itself
    out, info = cbf.filter_batch(poses, cmds, obstacles)
    ref = [cbf.filter(poses[i], cmds[i], obstacles[i]) for i in range(40)]
    assert np.array_equal(out, np.array([r[0] for r in ref]))
    assert np.array_equal(info["feasible"], np.array([r[1]["feasible"] for r in ref]))
    assert np.array_equal(info["modified"], np.array([r[1]["modified"] for r in ref]))
    assert not info["feasible"][[3, 9, 11]].any() and np.isfinite(out).all() and (~info["feasible"]).sum() >= 8
    assert (out[[3, 9, 11], :2] == 0.0).all()


def test_invalid_configuration_is_rejected():
    nan, inf = np.nan, np.inf
    for bad in ({"gamma": nan}, {"gamma": inf}, {"gamma": -1.0}, {"margin": nan}, {"margin": inf}, {"sense_dist": nan},
                {"static_radius": nan}, {"static_radius": inf}, {"share": nan}, {"limits": RobotLimits(v_max=nan)},
                {"limits": RobotLimits(v_max=0.0)}, {"limits": RobotLimits(v_max=inf)}, {"limits": RobotLimits(w_max=nan)},
                {"limits": RobotLimits(w_max=-1.0)}, {"limits": RobotLimits(radius=nan)}, {"limits": RobotLimits(radius=-0.1)}):
        with pytest.raises(ValueError):
            CBFSafetyFilter(**bad)
    zeros = np.zeros((1, 2))
    for bad in ({"v_max": nan}, {"v_max": 0.0}, {"v_max": inf}, {"gamma": nan}, {"margin": nan}, {"sense_dist": nan},
                {"static_radius": nan}, {"share": nan}, {"share": 0.0}):
        with pytest.raises(ValueError):
            filter_arrays(zeros, zeros, None, None, R0, **{"v_max": VMAX, **bad})
    f = CBFSafetyFilter(sense_dist=np.inf, limits=RobotLimits(w_max=0.0))          # unlimited sensing and w_max = 0 are legitimate
    out, info = f.filter((0, 0, 0), (1.0, 0.0, 2.0), Obstacles(points=[[500.0, 0.0]]))
    assert info["n_constraints"] == 1 and out.tolist() == [1.0, 0.0, 0.0]


@pytest.mark.parametrize("mag", [1e9, 1e200, 1e300, 1.7e308])
def test_huge_command_is_clamped_along_its_direction(cbf, mag):
    """|cmd| beyond ~1e154 overflows a naive norm (the old code returned v = 0 without any warning)."""
    for ang in (0.3, 2.0, -2.5, 0.0, np.pi / 2):
        u = np.array([np.cos(ang), np.sin(ang)])
        cmd = mag * u
        out, info = cbf.filter((0, 0, 0), (cmd[0], cmd[1], 0.0), Obstacles())
        assert np.allclose(out[:2], VMAX * u, atol=1e-9) and info["modified"] and info["feasible"], (mag, ang, out)
        if mag < 1e300:     # the constrained optimum of a very far target is the same limit point (checked at 1e9)
            pts = [[1.2 * np.cos(ang + 0.4), 1.2 * np.sin(ang + 0.4)], [1.6 * np.cos(ang - 0.7), 1.6 * np.sin(ang - 0.7)]]
            ncons = normalise(ref_constraints((0.0, 0.0), R0, [], pts)[0])
            best = oracle_qp(1e9 * u, ncons)
            out, info = run_filter(cbf, (0, 0), cmd, points=pts)
            assert best is not None and info["feasible"] and np.allclose(out[:2], best, atol=1e-6), (mag, ang, out, best)
    lin, _ = cbf.filter_arrays(np.zeros((1, 2)), np.array([[mag, -mag]]), None, None)
    assert np.allclose(lin[0], VMAX * np.array([1.0, -1.0]) / np.sqrt(2.0), atol=1e-9)


# ---------------------------------------------------------------------------------- scope of the guarantee
def _charge_a_point(dt, sense=SENSE, start=5.9, gamma=GAMMA, horizon=12.0):
    """One robot commanded straight at a static point at v_max; returns the smallest disc clearance (centre distance
    minus r minus the footprint radius) over the closed loop p += v dt."""
    f = CBFSafetyFilter(gamma=gamma, sense_dist=sense)
    pos, obs, worst = np.array([-start, 0.0]), Obstacles(points=[[0.0, 0.0]]), np.inf
    for _ in range(int(round(horizon / dt))):
        out, _ = f.filter((pos[0], pos[1], 0.0), (VMAX, 0.0, 0.0), obs)
        pos = pos + dt * out[:2]
        worst = min(worst, np.linalg.norm(pos) - R0 - STATIC_R)
    return worst


def test_documented_step_size_and_sensing_conditions():
    # gamma * dt <= 1: h stays >= 0, i.e. the clearance never drops below the margin (the docstring's discrete-time argument)
    for dt in (0.05, 0.1, 0.25, 0.5):
        assert GAMMA * dt <= 1.0
        assert _charge_a_point(dt) >= MARGIN - 1e-9, dt
    # outside the condition the margin absorbs part of the step error, and eventually the barrier is jumped
    assert _charge_a_point(0.75) < MARGIN - 1e-3           # gamma dt = 1.5: 0.134
    assert _charge_a_point(1.0) < 0.0                      # gamma dt = 2.0: the robot ends inside the footprint
    # sensing: sense_dist > r + footprint + margin + v_max dt (= 2.0 here) is enough; a shorter range constrains too late
    assert _charge_a_point(0.25, sense=2.5, start=3.7) >= MARGIN - 1e-9
    assert _charge_a_point(0.25, sense=1.2, start=3.7) < 0.0


def _min_gap_to_cell_square(f, cell, dt=0.1, steps=120):
    """Charge a blocked cell (given as its centre point); return the smallest (distance to the unit square - r) and the
    smallest disc clearance (distance to the centre - r - 0.5)."""
    pos, c = np.zeros(2), np.asarray(cell, dtype=float)
    square, disc = np.inf, np.inf
    for _ in range(steps):
        d = c - pos
        cmd = d / np.linalg.norm(d) * VMAX
        out, _ = f.filter((pos[0], pos[1], 0.0), (cmd[0], cmd[1], 0.0), Obstacles(points=[c]))
        pos = pos + dt * out[:2]
        q = np.maximum(np.abs(pos - c) - 0.5, 0.0)
        square = min(square, float(np.hypot(*q)) - R0)
        disc = min(disc, float(np.linalg.norm(pos - c)) - R0 - 0.5)
    return square, disc


def test_static_footprint_is_a_disc_and_the_cell_corner_overlap_is_as_documented():
    corner = np.sqrt(2.0) / 2.0 - STATIC_R - MARGIN                  # 0.0571 for the defaults
    square, disc = _min_gap_to_cell_square(CBFSafetyFilter(), (3.0, 3.0))
    assert disc >= MARGIN - 1e-6                                     # what the barrier guarantees
    assert square == pytest.approx(-corner, abs=2e-3)                # what it does not: the diagonal corner is entered
    square, _ = _min_gap_to_cell_square(CBFSafetyFilter(), (3.0, 0.0))
    assert square >= MARGIN - 1e-6                                   # face-on approach keeps the full margin
    # static_radius >= sqrt(2)/2 - margin removes the overlap ...
    square, _ = _min_gap_to_cell_square(CBFSafetyFilter(static_radius=np.sqrt(2.0) / 2.0 - MARGIN + 1e-3), (3.0, 3.0))
    assert square >= -1e-6
    # ... at the price of a one-cell-wide corridor (walls one cell either side), which is feasible with the default
    walls = Obstacles(points=[[0.0, 1.0], [0.0, -1.0]])
    assert CBFSafetyFilter().filter((0, 0, 0), (3.0, 0.0, 0.0), walls)[1]["feasible"]
    out, info = CBFSafetyFilter(static_radius=0.6).filter((0, 0, 0), (3.0, 0.0, 0.0), walls)
    assert not info["feasible"] and out[:2].tolist() != [3.0, 0.0]


# ---------------------------------------------------------------------------------- acceptance: closed loop
DT_CHOICES = (0.05, 0.1, 0.15, 0.2, 0.25)


def make_scenario(seed):
    """Random multi-robot collision-course scenario; every start state satisfies all barrier constraints (h >= 0)."""
    rng = np.random.default_rng(1000 + seed)
    kind = seed % 5
    n = int(rng.integers(4, 17))
    dt = float(rng.choice(DT_CHOICES))
    rad = rng.uniform(0.3, 0.45, n)
    base = 2 * np.pi * np.arange(n) / n
    ring = 5.0 + 0.6 * n
    walls = np.zeros((0, 2))
    if kind == 0:       # antipodal exchange on a ring
        ang = base + rng.uniform(-0.3, 0.3, n) * 2 * np.pi / n
        pos = ring * np.c_[np.cos(ang), np.sin(ang)]
        goal = -pos + rng.normal(0, 0.3, (n, 2))
    elif kind == 1:     # two perpendicular streams crossing at the origin
        half = n // 2
        pos, goal = np.zeros((n, 2)), np.zeros((n, 2))
        for grp, cnt in ((0, half), (1, n - half)):
            lanes = (np.arange(cnt) - (cnt - 1) / 2) * 1.4 + rng.uniform(-0.1, 0.1, cnt)
            for m in range(cnt):
                i = m if grp == 0 else half + m
                pos[i] = (-ring, lanes[m]) if grp == 0 else (lanes[m], -ring)
                goal[i] = (ring, lanes[m]) if grp == 0 else (lanes[m], ring)
                goal[i] += rng.normal(0, 0.3, 2)
    elif kind == 2:     # scattered ring, goals across
        ang = base + rng.uniform(-0.35, 0.35, n) * 2 * np.pi / n
        pos = (ring + rng.uniform(-1.0, 1.0, n))[:, None] * np.c_[np.cos(ang), np.sin(ang)]
        goal = -pos * rng.uniform(0.5, 1.0, (n, 1)) + rng.normal(0, 1.0, (n, 2))
    elif kind == 3:     # head-on exchange in a corridor whose walls are static points
        n_l = n // 2
        pos, goal = np.zeros((n, 2)), np.zeros((n, 2))
        rows = np.array([-0.8, 0.0, 0.8])
        xs = -9.0 - 1.5 * np.arange(n)
        for i in range(n):
            left, m = i < n_l, (i if i < n_l else i - n_l)
            pos[i] = ((xs[m] if left else -xs[m]), rows[m % 3] + rng.uniform(-0.05, 0.05))
            goal[i] = ((-xs[m] if left else xs[m]), rows[(m + 1) % 3])
        walls = np.array([[x, s] for x in np.arange(-30, 31) for s in (-2.0, 2.0)], dtype=float)
    else:               # dense crowd on a small ring, tight spacing
        ring = 1.4 * n / (2 * np.pi) * 1.25 + 1.0
        ang = base + rng.uniform(-0.1, 0.1, n) * 2 * np.pi / n
        pos = ring * np.c_[np.cos(ang), np.sin(ang)]
        goal = -pos + rng.normal(0, 0.2, (n, 2))
    static_robots = np.zeros((0, 6))
    static_pts = walls
    if kind < 3:
        s = rng.integers(0, 4)
        cand = np.c_[rng.uniform(-3, 3, (s, 2)), np.zeros((s, 2)), rng.uniform(0.3, 0.45, s), np.ones(s)]
        keep = [c for c in cand if np.min(np.linalg.norm(pos - c[:2], axis=1) - rad - c[4]) > MARGIN + 0.05]
        static_robots = np.array(keep).reshape(-1, 6)
        cand = np.round(rng.uniform(-4, 4, (rng.integers(0, 13), 2)))
        static_pts = np.array([c for c in cand if np.min(np.linalg.norm(pos - c, axis=1) - rad - STATIC_R) > MARGIN + 0.05]).reshape(-1, 2)
    return {"seed": seed, "kind": kind, "n": n, "dt": dt, "rad": rad, "pos": pos, "goal": goal,
            "static_robots": static_robots, "static_pts": static_pts}


def _neighbour_arrays(pos, vel, rad, static_robots):
    """neigh[B, B-1+S, 6]: all other robots (previous-step velocity) followed by the static robots."""
    n, s = len(pos), len(static_robots)
    idx = np.array([[j for j in range(n) if j != i] for i in range(n)]).reshape(n, n - 1)
    neigh = np.zeros((n, n - 1 + s, 6))
    neigh[:, :n - 1, 0:2] = pos[idx]
    neigh[:, :n - 1, 2:4] = vel[idx]
    neigh[:, :n - 1, 4] = rad[idx]
    if s:
        neigh[:, n - 1:] = static_robots[None]
    return neigh


def run_scenario(sc, api="arrays", noise=0.0, horizon=12.0, filt=None):
    """Closed loop with p += v dt. All robots decide simultaneously from the state and the previous applied velocities."""
    f = filt or CBFSafetyFilter()
    n, dt, rad, goal = sc["n"], sc["dt"], sc["rad"], sc["goal"]
    pos, vel = sc["pos"].copy(), np.zeros((sc["n"], 2))
    rng = np.random.default_rng(sc["seed"])
    n_pts = len(sc["static_pts"])
    pts_b = np.broadcast_to(sc["static_pts"], (n, n_pts, 2)) if n_pts else None
    d0 = np.linalg.norm(goal - pos, axis=1)
    res = {"min_pair": np.inf, "min_srob": np.inf, "min_spt": np.inf, "infeasible": 0, "decisions": 0, "traj": []}
    for _ in range(int(round(horizon / dt))):
        to = goal - pos
        dist = np.linalg.norm(to, axis=1, keepdims=True)
        cmd = to / np.maximum(dist, 1e-9) * np.minimum(VMAX, dist / dt)          # aggressive: straight at the goal at v_max
        neigh = _neighbour_arrays(pos, vel, rad, sc["static_robots"])
        if api == "arrays":
            v, info = f.filter_arrays(pos, cmd, neigh, pts_b, radius=rad)
            feasible = info["feasible"]
        else:
            obs = [Obstacles(points=sc["static_pts"], agents=neigh[i]) for i in range(n)]
            poses3 = np.c_[pos, np.zeros(n)]
            cmd3 = np.c_[cmd, np.zeros(n)]
            if api == "batch":
                out, info = _radius_batch(f, poses3, cmd3, obs, rad)
                v, feasible = out[:, :2], info["feasible"]
            else:
                outs = [_radius_single(f, poses3[i], cmd3[i], obs[i], rad[i]) for i in range(n)]
                v = np.array([o[0][:2] for o in outs])
                feasible = np.array([o[1]["feasible"] for o in outs])
        res["infeasible"] += int((~feasible).sum())
        res["decisions"] += n
        pos = pos + dt * (v + (noise * rng.normal(size=v.shape) if noise else 0.0))
        vel = v
        gap = np.linalg.norm(pos[:, None] - pos[None], axis=2) - (rad[:, None] + rad[None])
        np.fill_diagonal(gap, np.inf)
        res["min_pair"] = min(res["min_pair"], gap.min())
        sr = sc["static_robots"]
        if len(sr):
            res["min_srob"] = min(res["min_srob"], (np.linalg.norm(pos[:, None] - sr[None, :, :2], axis=2) - rad[:, None] - sr[None, :, 4]).min())
        if n_pts:
            res["min_spt"] = min(res["min_spt"], (np.linalg.norm(pos[:, None] - sc["static_pts"][None], axis=2) - rad[:, None] - STATIC_R).min())
        res["traj"].append(pos.copy())
    res["progress"] = float(np.mean(1.0 - np.linalg.norm(goal - pos, axis=1) / d0))
    res["final"] = pos
    return res


def _radius_single(f, pose, cmd, obs, radius):
    g = CBFSafetyFilter(limits=RobotLimits(radius=float(radius)), gamma=f.gamma, margin=f.margin, sense_dist=f.sense_dist)
    return g.filter(pose, cmd, obs)


def _radius_batch(f, poses, cmds, obs, rad):
    # per-robot radii differ, the Obstacles-based batch API uses limits.radius: group the robots by radius
    out = np.zeros((len(poses), 3))
    feas = np.ones(len(poses), dtype=bool)
    for r in np.unique(rad):
        sel = np.flatnonzero(rad == r)
        g = CBFSafetyFilter(limits=RobotLimits(radius=float(r)), gamma=f.gamma, margin=f.margin, sense_dist=f.sense_dist)
        o, info = g.filter_batch(poses[sel], cmds[sel], [obs[i] for i in sel])
        out[sel], feas[sel] = o, info["feasible"]
    return out, {"feasible": feas}


def test_scenarios_start_feasible_and_cover_all_families():
    for seed in range(5):
        sc = make_scenario(seed)
        cons_ok = []
        for i in range(sc["n"]):
            others = np.delete(np.arange(sc["n"]), i)
            agents = np.r_[np.c_[sc["pos"][others], np.zeros((len(others), 2)), sc["rad"][others], np.zeros(len(others))],
                           sc["static_robots"]]
            _, hs = ref_constraints(sc["pos"][i], sc["rad"][i], agents, sc["static_pts"], sense=1e9)
            cons_ok.append(min(hs) >= 0.0)
        assert all(cons_ok), f"scenario {seed} does not start feasible"
        assert 4 <= sc["n"] <= 16 and sc["dt"] in DT_CHOICES


N_SCENARIOS = 60


def test_closed_loop_safety_over_random_crossing_scenarios(capsys):
    """>= 50 random collision-course scenarios with aggressive commands; report the infeasible-QP fraction."""
    results = [run_scenario(make_scenario(s)) for s in range(N_SCENARIOS)]
    pair = np.array([r["min_pair"] for r in results])
    srob = np.array([r["min_srob"] for r in results])
    spt = np.array([r["min_spt"] for r in results])
    infeasible = sum(r["infeasible"] for r in results)
    decisions = sum(r["decisions"] for r in results)
    progress = np.array([r["progress"] for r in results])
    with capsys.disabled():
        print(f"\n[closed loop] {N_SCENARIOS} scenarios (4-16 robots, dt 0.05-0.25, 12 s, families: ring exchange / crossing "
              f"streams / scatter / corridor / dense crowd), {decisions} robot-decisions:"
              f"\n  min pair clearance (centre distance - r_i - r_j) = {pair.min():.4f} (margin {MARGIN}), "
              f"static robots {np.nanmin(np.where(np.isfinite(srob), srob, np.nan)):.4f}, static points {np.nanmin(np.where(np.isfinite(spt), spt, np.nan)):.4f}"
              f"\n  infeasible QP fraction = {infeasible / decisions:.5f} ({infeasible}/{decisions}), "
              f"mean goal progress {progress.mean():.2f}")
    assert len(results) >= 50
    assert (pair >= 0.0).all(), f"robots overlapped in scenarios {np.flatnonzero(pair < 0.0).tolist()}: {pair.min()}"
    assert (srob >= 0.0).all() and (spt >= 0.0).all()
    # static obstacles are handled with full responsibility: h stays >= 0 exactly (gamma * dt <= 0.5 < 1), i.e. the
    # clearance never drops below the margin
    assert (srob[np.isfinite(srob)] >= MARGIN - 1e-6).all() and (spt[np.isfinite(spt)] >= MARGIN - 1e-6).all()
    # the filter must not be "safe" merely by freezing the fleet: on average robots get well on their way
    assert progress.mean() > 0.3 and (progress > 0.05).mean() > 0.9


class _PassThrough:
    """Stand-in filter that forwards the raw command (baseline showing that the scenarios are real collision courses)."""
    gamma, margin, sense_dist = GAMMA, MARGIN, SENSE

    def filter_arrays(self, pos, v_cmd, neigh, static_pts, radius=None):
        return np.array(v_cmd, dtype=float), {"feasible": np.ones(len(pos), dtype=bool)}


def test_closed_loop_scenarios_have_teeth(capsys):
    """The scenario set must be able to fail: raw commands collide, and so does a non-reciprocal share of 1.0."""
    seeds = range(20)
    raw = [run_scenario(make_scenario(s), filt=_PassThrough()) for s in seeds]
    assert all(r["min_pair"] < 0.0 for r in raw)                       # every scenario is a collision course
    full = [run_scenario(make_scenario(s), filt=CBFSafetyFilter(share=1.0)) for s in seeds]
    n_full = sum(r["min_pair"] < 0.0 for r in full)
    with capsys.disabled():
        print(f"\n[closed loop, baselines] raw commands overlap in {sum(r['min_pair'] < 0 for r in raw)}/20 scenarios; "
              f"share=1.0 (both robots assume the other does not yield) overlaps in {n_full}/20 with stale neighbour velocities")
    assert n_full >= 1      # why the reciprocal share 0.5 is the default when every robot runs the filter


def test_closed_loop_via_batch_and_single_apis_matches_the_array_api():
    for seed in (0, 1, 3, 4):
        sc = make_scenario(seed)
        ref = run_scenario(sc, api="arrays", horizon=4.0)
        for api in ("batch", "loop"):
            other = run_scenario(sc, api=api, horizon=4.0)
            assert np.array_equal(np.array(ref["traj"]), np.array(other["traj"])), (seed, api)
            assert ref["infeasible"] == other["infeasible"]


def test_closed_loop_with_unmodelled_disturbance_reports_the_limitation(capsys):
    """Outside the guarantee: the executed motion deviates from the commanded velocity (noise 0.4 cells/s per step)."""
    seeds = [s for s in range(N_SCENARIOS) if s % 5 in (2, 3, 4)][:24]
    results = [run_scenario(make_scenario(s), noise=0.4) for s in seeds]
    infeasible = sum(r["infeasible"] for r in results)
    decisions = sum(r["decisions"] for r in results)
    pair = min(r["min_pair"] for r in results)
    with capsys.disabled():
        print(f"\n[closed loop, limitation] {len(seeds)} scenarios with execution noise 0.4 cells/s: infeasible QP fraction "
              f"{infeasible / decisions:.5f} ({infeasible}/{decisions}), min pair clearance {pair:.4f} "
              f"(no guarantee outside the single-integrator model)")
    assert all(np.isfinite(r["final"]).all() for r in results)
