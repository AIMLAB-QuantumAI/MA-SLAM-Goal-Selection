"""Acceptance tests for the ORCA local planner (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 3).

Scenario tests close the loop with an ideal twist follower (``p += v * dt``), the setting of the spec's common criteria.
The half-plane / LP property tests rebuild the ORCA constraints with an independent geometric construction (closest
boundary point of the truncated velocity obstacle from trigonometry, not the RVO2 leg formulas) and check the planner's
output against them by brute force.
"""
from __future__ import annotations

import math
import time

import numba
import numpy as np
import pytest

import planners
from planners.local.base import BaseLocalPlanner
from planners.local.orca import ORCAPlanner
from planners.types import Obstacles, Path, RobotLimits

DT = 0.25
RADIUS = 0.35
LIMITS = RobotLimits()
# Circle scenarios (32 robots swapping antipodally on a 12-cell circle). With the default horizon (tau = 3 s) the LP becomes
# infeasible in the crowded centre and the minimum-penetration fallback overlaps robots (informational print in the circle
# test). Two settings keep the LP feasible, and they cover different things:
# * CIRCLE_KW (tau 1 s, margin 0.1) is collision-free for the exactly symmetric swap only. It is knife-edge: the run sits on
#   the boundary of the constraints, and any jitter of the start positions makes it overlap (measured, printed by the jitter
#   test below).
# * DENSE_KW (tau 8 s, margin 0.5, every other robot in the neighbour budget) stays collision-free under jitter.
CIRCLE_KW = dict(tau=1.0, margin=0.1)
DENSE_KW = dict(tau=8.0, margin=0.5, max_neighbors=31)


# ----------------------------------------------------------------------------------------------------------- helpers
def corridor_points(x0: float = -3.0, x1: float = 34.0, y_lo: float = -1.0, y_hi: float = 3.0) -> np.ndarray:
    """Centres of the blocked cells above and below a corridor whose free cell rows are y_lo+1 .. y_hi-1 (width 3)."""
    xs = np.arange(x0, x1 + 1.0)
    return np.concatenate([np.column_stack([xs, np.full_like(xs, y_lo)]), np.column_stack([xs, np.full_like(xs, y_hi)])])


def continuous_min_pair(hist: np.ndarray) -> float:
    """Smallest centre distance between two robots over the straight segments between the samples ``hist [T+1, N, 2]``.

    The ideal follower moves at constant velocity within a micro-step, so this is the exact minimum of the trajectory;
    the sampled minimum can miss a dip between two steps.
    """
    if hist.shape[1] < 2:
        return float("inf")
    iu, ju = np.triu_indices(hist.shape[1], 1)
    d = hist[:, iu, :] - hist[:, ju, :]
    d0, e = d[:-1], d[1:] - d[:-1]
    ee = np.einsum("tpk,tpk->tp", e, e)
    t = np.clip(-np.einsum("tpk,tpk->tp", d0, e) / np.maximum(ee, 1e-30), 0.0, 1.0)
    return float(np.linalg.norm(d0 + t[..., None] * e, axis=2).min())


def run_closed_loop(planner, starts, goals, max_steps, points=None, static_agents=None, tol=0.05, paths=None,
                    radius=RADIUS, headings=None, track_lp3=False):
    """Simulate ``len(starts)`` robots with an ideal twist follower until all are within ``tol`` of their goal.

    Returns a dict with ``steps`` (None if not all arrived), ``pos_hist [T+1, N, 2]``, ``min_pair`` (smallest centre
    distance between two moving robots at the sampled steps), ``min_pair_cont`` (the same over the continuous
    trajectory), ``max_speed``, ``max_omega`` and the final state. With ``track_lp3`` also ``lp3_peak`` (largest fraction
    of robots in the minimum-penetration fallback in one step) and ``lp3_steps`` (steps with at least one such robot).
    """
    starts = np.asarray(starts, dtype=float)
    goals = np.asarray(goals, dtype=float)
    n = len(starts)
    pos = starts.copy()
    vel = np.zeros((n, 2))
    theta = np.zeros(n) if headings is None else np.asarray(headings, dtype=float).copy()
    paths = paths or [Path([starts[i], goals[i]]) for i in range(n)]
    points = np.zeros((0, 2)) if points is None else np.asarray(points, dtype=float)
    static_agents = np.zeros((0, 6)) if static_agents is None else np.asarray(static_agents, dtype=float)
    hist = [pos.copy()]
    min_pair, max_speed, max_omega, steps = np.inf, 0.0, 0.0, None
    lp3_peak, lp3_steps = 0.0, 0
    for step in range(max_steps):
        rows = np.column_stack([pos, vel, np.full(n, radius), np.zeros(n)])
        obs = [Obstacles(points=points, agents=np.vstack([np.delete(rows, i, axis=0), static_agents])) for i in range(n)]
        args = (np.column_stack([pos, theta]), np.column_stack([vel, np.zeros(n)]), paths, obs)
        if track_lp3:
            cmd, status = planner.compute_velocity_batch(*args, return_status=True)
            frac = float(np.mean(status == -1))
            lp3_peak = max(lp3_peak, frac)
            lp3_steps += int(frac > 0.0)
        else:
            cmd = planner.compute_velocity_batch(*args)
        vel = cmd[:, :2].copy()
        theta = theta + cmd[:, 2] * DT
        pos = pos + vel * DT
        hist.append(pos.copy())
        max_speed = max(max_speed, float(np.hypot(vel[:, 0], vel[:, 1]).max()))
        max_omega = max(max_omega, float(np.abs(cmd[:, 2]).max()))
        if n > 1:
            d = np.linalg.norm(pos[:, None] - pos[None], axis=2)
            d[np.arange(n), np.arange(n)] = np.inf
            min_pair = min(min_pair, float(d.min()))
        if np.all(np.linalg.norm(pos - goals, axis=1) < tol):
            steps = step + 1
            break
    hist = np.array(hist)
    return dict(steps=steps, pos_hist=hist, min_pair=min_pair, min_pair_cont=continuous_min_pair(hist), max_speed=max_speed,
                max_omega=max_omega, pos=pos, vel=vel, theta=theta, lp3_peak=lp3_peak, lp3_steps=lp3_steps)


def min_distance_to(hist: np.ndarray, targets: np.ndarray) -> float:
    """Smallest distance between any trajectory sample ``hist [T, 2]`` and any of the ``targets [M, 2]``."""
    return float(np.linalg.norm(hist[:, None, :] - np.asarray(targets, float)[None], axis=2).min())


# ------------------------------------------------------------------------------- independent ORCA reference (test only)
def ref_halfplane(p_rel, v_rel, rad, tau, dt):
    """Outward unit normal ``n`` of the truncated velocity obstacle and ``u = q - v_rel`` to its closest boundary point.

    Built from the geometry: VO_tau = cone through the disc ``(p/tau, rad/tau)`` minus the tip in front of the disc; its
    boundary is two tangent rays plus the near arc of the disc. Overlapping pairs use the disc ``(p/dt, rad/dt)``.
    """
    p, v = np.asarray(p_rel, float), np.asarray(v_rel, float)
    if p @ p > rad * rad:
        c, rho = p / tau, rad / tau
        cn = float(np.linalg.norm(c))
        phi0, th, tl = math.atan2(c[1], c[0]), math.asin(rho / cn), math.sqrt(cn * cn - rho * rho)
        cands = []
        for sgn in (1.0, -1.0):
            d = np.array([math.cos(phi0 + sgn * th), math.sin(phi0 + sgn * th)])
            tang = tl * d
            q = tang + max(0.0, float((v - tang) @ d)) * d
            nrm = np.array([-d[1], d[0]])
            if nrm @ (c - q) > 0.0:
                nrm = -nrm
            cands.append((float(np.linalg.norm(v - q)), q, nrm))
        w = v - c
        if np.linalg.norm(w) > 1e-15:
            e = w / np.linalg.norm(w)
            if math.acos(float(np.clip(e @ (-c / cn), -1.0, 1.0))) <= math.acos(rho / cn):
                q = c + rho * e
                cands.append((float(np.linalg.norm(v - q)), q, e))
        _, q, nrm = min(cands, key=lambda t: t[0])
        return nrm, q - v
    c, rho = p / dt, rad / dt
    e = (v - c) / np.linalg.norm(v - c)
    return e, c + rho * e - v


def ref_constraints(planner, pos, vel, agent_rows, points):
    """List of ``(P, n)``: velocity ``x`` is admissible for a constraint iff ``(x - P) @ n >= 0``."""
    out = []
    own_r = planner.limits.radius
    for x, y, vx, vy, r, st in agent_rows:
        if not r > 0.0:
            continue
        static = st >= 0.5
        n, u = ref_halfplane([x - pos[0], y - pos[1]], [vel[0] - vx, vel[1] - vy], own_r + r + planner.margin,
                             planner.tau_obstacle if static else planner.tau, planner.dt)
        out.append((np.asarray(vel, float) + (1.0 if static else 0.5) * u, n))
    for x, y in points:
        if not np.isfinite(x):
            continue
        n, u = ref_halfplane([x - pos[0], y - pos[1]], [vel[0], vel[1]], own_r + planner.point_radius + planner.margin,
                             planner.tau_obstacle, planner.dt)
        out.append((np.asarray(vel, float) + u, n))
    return out


def violation(x, cons):
    """Largest amount by which ``x`` breaks a constraint (0 when it satisfies all of them)."""
    return max([0.0] + [-float((x - P) @ n) for P, n in cons])


def ref_candidates(cons, pref, v_max):
    """Vertices of the feasible region (line/line, line/circle) plus the projections that can be the QP optimum."""
    cands = [np.array([0.0, 0.0]), np.array([v_max, 0.0]), np.array([0.0, v_max]), np.array([-v_max, 0.0]),
             np.array([0.0, -v_max])]
    pn = float(np.linalg.norm(pref))
    cands.append(pref.copy() if pn <= v_max else pref / pn * v_max)
    if pn > 0.0:
        cands.append(pref / pn * v_max)
    dirs = [np.array([-n[1], n[0]]) for _, n in cons]
    for i, (P, _) in enumerate(cons):
        d = dirs[i]
        cands.append(P + float((pref - P) @ d) * d)
        b = float(P @ d)
        disc = b * b + v_max * v_max - float(P @ P)
        if disc >= 0.0:
            for s in (-1.0, 1.0):
                cands.append(P + (-b + s * math.sqrt(disc)) * d)
        for j in range(i):
            den = d[0] * dirs[j][1] - d[1] * dirs[j][0]      # d x d_j
            if abs(den) > 1e-12:
                diff = cons[j][0] - P                         # solve P + t d = P_j + s d_j
                cands.append(P + (diff[0] * dirs[j][1] - diff[1] * dirs[j][0]) / den * d)
    return cands


def random_scene(rng, dense: bool):
    """One robot at the origin with random neighbours: rows ``[K, 6]`` (zero-radius padding), points ``[M, 2]`` (NaN)."""
    vel = rng.normal(0.0, 1.5, 2)
    vel *= min(1.0, 3.9 / max(np.linalg.norm(vel), 1e-9))
    pref = rng.normal(0.0, 2.0, 2) * (rng.uniform(0.3, 2.0))
    rows = np.zeros((8, 6))
    pts = np.full((6, 2), np.nan)
    n_dyn = int(rng.integers(0, 7 if not dense else 8))
    for k in range(n_dyn):
        ang = rng.uniform(0, 2 * np.pi)
        dist = rng.uniform(0.5, 9.0) if not dense else rng.uniform(0.9, 2.2)
        rows[k, 0:2] = dist * np.array([math.cos(ang), math.sin(ang)])
        if dense:
            rows[k, 2:4] = -rows[k, 0:2] / dist * rng.uniform(1.0, 3.5)
        else:
            rows[k, 2:4] = rng.normal(0.0, 1.5, 2)
        rows[k, 4] = rng.uniform(0.25, 0.5)
        rows[k, 5] = 1.0 if rng.uniform() < 0.2 else 0.0
        if rows[k, 5] >= 0.5:
            rows[k, 2:4] = 0.0
    for k in range(int(rng.integers(0, 6))):
        ang = rng.uniform(0, 2 * np.pi)
        dist = rng.uniform(0.9, 6.0)
        pts[k] = dist * np.array([math.cos(ang), math.sin(ang)])
    return vel, pref, rows, pts


# ------------------------------------------------------------------------------------------------------ registry / API
def test_registry_name_and_class():
    assert "orca" in planners.available_local_planners()
    p = planners.get_local_planner("orca")
    assert isinstance(p, ORCAPlanner) and p.name == "orca"
    q = planners.get_local_planner("orca", tau=2.0, max_neighbors=5, nh_tau=0.4)
    assert q.tau == 2.0 and q.max_neighbors == 5 and q.nh_tau == 0.4
    with pytest.raises(ValueError):
        ORCAPlanner(tau=0.0)
    with pytest.raises(ValueError):
        ORCAPlanner().compute_velocity_batch(np.zeros((2, 3)), np.zeros((2, 3)), [Path([[0, 0], [1, 0]])], [Obstacles()])


def test_empty_and_failed_paths_hold_position_but_do_not_disturb_neighbours():
    p = planners.get_local_planner("orca")
    for path in (Path(points=np.zeros((0, 2))), Path.failure(start=(1, 1), reason="blocked")):
        v = p.compute_velocity((1.0, 1.0, 0.3), (2.0, -1.0, 0.5), path, Obstacles(agents=[[3, 1, -1, 0, RADIUS, 0]]))
        assert v == (0.0, 0.0, 0.0)
    out = p.compute_velocity_batch(np.zeros((2, 3)), np.zeros((2, 3)), [Path.failure(), Path([[0, 0], [5, 0]])],
                                   [Obstacles(), Obstacles()])
    assert np.all(out[0] == 0.0) and out[1, 0] > 0.0


def test_speed_ramps_down_towards_the_end_of_the_path():
    p = ORCAPlanner()
    for d in (0.1, 0.2, 0.5):
        vx, vy, _ = p.compute_velocity((5.0 - d, 0.0, 0.0), (0.0, 0.0, 0.0), Path([[0, 0], [5, 0]]), Obstacles())
        assert math.hypot(vx, vy) == pytest.approx(p.goal_gain * d, rel=1e-9)
    vx, vy, _ = p.compute_velocity((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), Path([[0, 0], [50, 0]]), Obstacles())
    assert math.hypot(vx, vy) == pytest.approx(LIMITS.v_max)


# --------------------------------------------------------------------------------- common acceptance (free space etc.)
def test_free_space_polyline_reaches_the_end_and_stops():
    p = ORCAPlanner()
    path = Path([[0, 0], [10, 0], [10, 8], [3, 8]])
    r = run_closed_loop(p, [[0.0, 0.0]], [[3.0, 8.0]], 400, tol=0.02, paths=[path])
    assert r["steps"] is not None and r["steps"] < 200
    assert np.linalg.norm(r["vel"]) < 0.1
    assert r["max_speed"] <= LIMITS.v_max and r["max_omega"] <= LIMITS.w_max + 1e-12
    print(f"\nfree-space polyline: {r['steps']} steps, path length {path.length():.1f}")


def test_static_point_on_the_path_is_passed_without_collision():
    p = ORCAPlanner()
    clearance = 0.5 + RADIUS
    for lateral in (0.0, 0.2, -0.2, 0.45):
        obstacle = np.array([[10.0, lateral]])
        r = run_closed_loop(p, [[0.0, 0.0]], [[20.0, 0.0]], 300, points=obstacle)
        assert r["steps"] is not None, f"did not arrive (lateral={lateral})"
        assert min_distance_to(r["pos_hist"][:, 0, :], obstacle) >= clearance - 1e-6
        assert r["max_speed"] <= LIMITS.v_max


def test_gap_in_a_wall_of_points_is_threaded_without_collision():
    wall = np.array([[10.0, y] for y in list(range(-8, -1)) + list(range(2, 9))])  # gap at y = -1 .. 1 (3 free cells)
    p = ORCAPlanner()
    r = run_closed_loop(p, [[0.0, 0.5]], [[20.0, 0.0]], 400, points=wall)
    assert r["steps"] is not None
    assert min_distance_to(r["pos_hist"][:, 0, :], wall) >= 0.5 + RADIUS - 1e-6


@pytest.mark.parametrize("dead_y", [0.0, 0.6, -0.6, 1.5])
def test_shut_down_robot_in_an_open_field_is_bypassed(dead_y):
    dead = np.array([[10.0, dead_y, 0.0, 0.0, RADIUS, 1.0]])
    r = run_closed_loop(ORCAPlanner(), [[0.0, 0.0]], [[20.0, 0.0]], 300, static_agents=dead)
    assert r["steps"] is not None
    assert min_distance_to(r["pos_hist"][:, 0, :], dead[:, :2]) >= 2 * RADIUS - 1e-6


# ------------------------------------------------------------------------------------------------ multi-robot scenarios
def test_two_robots_head_on_pass_and_reach_their_goals():
    p = ORCAPlanner()
    r = run_closed_loop(p, [[0.0, 0.0], [20.0, 0.0]], [[20.0, 0.0], [0.0, 0.0]], 300)
    assert r["steps"] is not None
    assert r["min_pair"] >= 2 * RADIUS - 1e-6
    assert r["min_pair_cont"] >= 2 * RADIUS - 1e-6, "robots overlapped between two micro-steps"
    # they did not simply stay on the axis: both moved sideways to pass (to their own right, i.e. opposite sides)
    hist = r["pos_hist"]
    assert np.abs(hist[:, 0, 1]).max() > 0.2 and np.abs(hist[:, 1, 1]).max() > 0.2
    assert hist[:, 0, 1].mean() * hist[:, 1, 1].mean() < 0
    print(f"\nhead-on: {r['steps']} steps, min centre distance {r['min_pair']:.4f} (2r = {2 * RADIUS})")


def test_two_robots_head_on_with_offsets_pass():
    p = ORCAPlanner()
    for off in (0.05, 0.3, -0.3):
        r = run_closed_loop(p, [[0.0, 0.0], [20.0, off]], [[20.0, 0.0], [0.0, off]], 300)
        assert r["steps"] is not None and r["min_pair"] >= 2 * RADIUS - 1e-6
        assert r["min_pair_cont"] >= 2 * RADIUS - 1e-6


def test_four_robots_on_a_cross_swap():
    p = ORCAPlanner()
    starts = [[-10, 0], [10, 0], [0, -10], [0, 10]]
    goals = [[10, 0], [-10, 0], [0, 10], [0, -10]]
    r = run_closed_loop(p, starts, goals, 400)
    assert r["steps"] is not None
    assert r["min_pair"] >= 2 * RADIUS - 1e-6
    assert r["min_pair_cont"] >= 2 * RADIUS - 1e-6
    print(f"\ncross: {r['steps']} steps, min centre distance {r['min_pair']:.4f}")


def circle_swap(n: int, radius_cells: float, jitter: float = 0.0, seed: int = 0):
    """``n`` robots on a circle, each with the antipodal point as goal; ``jitter`` moves only the start positions."""
    ang = 2 * np.pi * np.arange(n) / n
    ring = radius_cells * np.column_stack([np.cos(ang), np.sin(ang)])
    starts = ring + (np.random.default_rng(seed).normal(0.0, jitter, ring.shape) if jitter > 0.0 else 0.0)
    return starts, -ring


def test_circle_32_antipodal_swap_has_zero_collisions_and_everyone_arrives():
    """The exactly symmetric swap (spec criterion). Knife-edge, see the jitter tests below for what it does not cover."""
    starts, goals = circle_swap(32, 12.0)
    p = ORCAPlanner(**CIRCLE_KW)
    t0 = time.perf_counter()
    r = run_closed_loop(p, starts, goals, 500, tol=0.1, track_lp3=True)
    wall = time.perf_counter() - t0
    assert r["steps"] is not None, "not every robot arrived"
    # Tolerance 1e-6: robots are steered onto the boundary of the ORCA half-planes, i.e. to a centre distance of exactly
    # 2r + margin, so the only slack needed is float64 rounding of the LP and of the distance (~1e-15; the measured
    # minimum is even 4e-11 above 2r + margin). 1e-6 is far above that and far below any real overlap. The margin
    # assertion says the planning clearance was never entered at the sampled steps. It does not say that the LP was
    # feasible everywhere: a few robots do use the minimum-penetration fallback (lp3_peak below) and still stay clear.
    assert r["min_pair"] >= 2 * RADIUS - 1e-6, f"collision: min centre distance {r['min_pair']:.4f}"
    assert r["min_pair"] >= 2 * RADIUS + p.margin - 1e-6
    assert r["min_pair_cont"] >= 2 * RADIUS - 1e-6, f"overlap between two steps: {r['min_pair_cont']:.4f}"
    assert r["max_speed"] <= LIMITS.v_max
    print(f"\ncircle-32 symmetric (tau=1.0, margin=0.1): {r['steps']} steps ({r['steps'] * DT:.1f} s), min centre distance "
          f"{r['min_pair']:.4f} sampled / {r['min_pair_cont']:.4f} continuous (2r = {2 * RADIUS}), LP3 fallback in "
          f"{r['lp3_steps']} steps with at most {r['lp3_peak']:.0%} of the robots, sim wall time {wall:.2f} s")
    default = run_closed_loop(ORCAPlanner(), starts, goals, 500, tol=0.1, track_lp3=True)
    print(f"circle-32 symmetric (default tau=3.0, informational): arrived in {default['steps']} steps, min centre distance "
          f"{default['min_pair']:.4f} sampled / {default['min_pair_cont']:.4f} continuous, LP3 fallback in "
          f"{default['lp3_steps']} steps with at most {default['lp3_peak']:.0%} of the robots")


@pytest.mark.parametrize("jitter,seed", [(0.02, 0), (0.02, 1), (0.1, 2), (0.3, 3)])
def test_circle_32_swap_with_jittered_starts_is_collision_free_with_the_dense_crowd_setting(jitter, seed):
    """A start jitter (Gaussian, sigma in cells) breaks the symmetry the tuned CIRCLE_KW run relies on; DENSE_KW holds."""
    starts, goals = circle_swap(32, 12.0, jitter, seed)
    p = ORCAPlanner(**DENSE_KW)
    r = run_closed_loop(p, starts, goals, 700, tol=0.1, track_lp3=True)
    assert r["steps"] is not None, "not every robot arrived"
    assert r["min_pair"] >= 2 * RADIUS - 1e-6, f"collision: min centre distance {r['min_pair']:.4f}"
    assert r["min_pair_cont"] >= 2 * RADIUS - 1e-6, f"overlap between two steps: {r['min_pair_cont']:.4f}"
    assert r["max_speed"] <= LIMITS.v_max
    print(f"\ncircle-32 jitter {jitter} seed {seed} (DENSE_KW): {r['steps']} steps, min centre distance "
          f"{r['min_pair_cont']:.3f} continuous, LP3 fallback in {r['lp3_steps']} steps with at most {r['lp3_peak']:.0%} of "
          f"the robots")


def test_circle_32_jitter_limit_of_the_symmetric_setting_is_reported():
    """Informational: the same 0.02-cell jitter with CIRCLE_KW and with the defaults. Only 'no deadlock, no NaN' is
    asserted on purpose; the overlap this prints is the documented limit of ORCA in a dense simultaneous crowd."""
    settings = (("CIRCLE_KW", CIRCLE_KW), ("defaults", {}), ("DENSE_KW, 8 neighbours", dict(DENSE_KW, max_neighbors=8)))
    for name, kw in settings:
        rows = []
        for seed in range(3):
            starts, goals = circle_swap(32, 12.0, 0.02, seed)
            r = run_closed_loop(ORCAPlanner(**kw), starts, goals, 700, tol=0.1, track_lp3=True)
            assert r["steps"] is not None and np.all(np.isfinite(r["pos_hist"]))
            rows.append(f"{r['min_pair_cont']:.3f} (LP3 {r['lp3_peak']:.0%})")
        print(f"\ncircle-32 jitter 0.02, {name}: closest continuous centre distance per seed = {', '.join(rows)}; "
              f"2r = {2 * RADIUS}")


@pytest.mark.parametrize("n", [3, 5, 6])
def test_small_antipodal_swaps_with_jittered_starts_are_collision_free_with_the_defaults(n):
    worst = np.inf
    for jitter in (0.02, 0.3):
        for seed in range(8):
            starts, goals = circle_swap(n, 10.0, jitter, seed)
            r = run_closed_loop(ORCAPlanner(), starts, goals, 400, tol=0.1)
            assert r["steps"] is not None, f"n={n} jitter={jitter} seed={seed}: not every robot arrived"
            assert r["min_pair_cont"] >= 2 * RADIUS - 1e-6, f"n={n} jitter={jitter} seed={seed}: {r['min_pair_cont']:.3f}"
            worst = min(worst, r["min_pair_cont"])
    print(f"\n{n} robots, 16 jittered swaps with default parameters: closest continuous centre distance {worst:.3f}")


def test_corridor_width_3_shut_down_robot_is_bypassed():
    walls = corridor_points()
    dead = np.array([[15.0, 1.0, 0.0, 0.0, RADIUS, 1.0]])
    r = run_closed_loop(ORCAPlanner(), [[0.0, 1.0]], [[30.0, 1.0]], 400, points=walls, static_agents=dead)
    assert r["steps"] is not None
    traj = r["pos_hist"][:, 0, :]
    assert min_distance_to(traj, dead[:, :2]) >= 2 * RADIUS - 1e-6
    assert min_distance_to(traj, walls) >= 0.5 + RADIUS - 1e-6
    assert np.abs(traj[:, 1] - 1.0).max() > 0.2, "went straight through the blocker's row"
    print(f"\ncorridor bypass: {r['steps']} steps, min distance to blocker {min_distance_to(traj, dead[:, :2]):.3f}")


@pytest.mark.parametrize("y_a,y_b", [(1.0, 1.0), (1.0, 1.1), (0.0, 2.0), (2.0, 0.0), (0.5, 1.5)])
def test_two_robots_swap_ends_of_a_width_3_corridor_without_deadlock(y_a, y_b):
    walls = corridor_points()
    p = ORCAPlanner()
    r = run_closed_loop(p, [[0.0, y_a], [30.0, y_b]], [[30.0, y_a], [0.0, y_b]], 250, points=walls)
    assert r["steps"] is not None, "deadlock: not both robots arrived within 250 steps"
    assert r["steps"] <= 120
    assert r["min_pair"] >= 2 * RADIUS - 1e-6
    assert r["min_pair_cont"] >= 2 * RADIUS - 1e-6
    for k in range(2):
        assert min_distance_to(r["pos_hist"][:, k, :], walls) >= 0.5 + RADIUS - 1e-6
    print(f"\ncorridor swap (y={y_a},{y_b}): {r['steps']} steps ({r['steps'] * DT:.2f} s), "
          f"min centre distance {r['min_pair']:.3f}")


# -------------------------------------------------------------------------------------- half-plane / LP property tests
@pytest.mark.parametrize("dense", [False, True])
def test_lp_solution_matches_independent_constraints_and_is_optimal(dense):
    rng = np.random.default_rng(7 if dense else 3)
    n_cases = 400
    planner = ORCAPlanner(pref_bias=0.0)
    scenes = [random_scene(rng, dense) for _ in range(n_cases)]
    pos = np.zeros((n_cases, 2))
    vel = np.array([s[0] for s in scenes])
    pref = np.array([s[1] for s in scenes])
    neigh = np.array([s[2] for s in scenes])
    pts = np.array([s[3] for s in scenes])
    out, status = planner.compute_velocity_arrays(pos, vel, pref, neigh, points=pts, return_status=True)
    v_max = planner.limits.v_max
    n_feasible = n_infeasible = 0
    for b in range(n_cases):
        cons = ref_constraints(planner, pos[b], vel[b], neigh[b], pts[b])
        assert np.hypot(*out[b]) <= v_max, "speed above v_max"
        cands = [c for c in ref_candidates(cons, pref[b], v_max)
                 if np.hypot(*c) <= v_max + 1e-9 and violation(c, cons) <= 1e-9]
        if cands:
            n_feasible += 1
            assert status[b] == 0, f"case {b}: independent check finds a feasible velocity, planner reports infeasible"
            assert violation(out[b], cons) <= 1e-7, f"case {b}: half-plane violated by {violation(out[b], cons):.2e}"
            best = min(float(np.linalg.norm(c - pref[b])) for c in cands)
            assert float(np.linalg.norm(out[b] - pref[b])) <= best + 1e-7, f"case {b}: not the closest feasible velocity"
        else:
            n_infeasible += 1
            assert status[b] == -1, f"case {b}: independent check finds no feasible velocity, planner reports feasible"
            # LP3: no sampled velocity may break the worst constraint by less than the planner's choice
            rr = np.linspace(0.0, v_max, 81)
            aa = np.linspace(0.0, 2 * np.pi, 181)[:-1]
            grid = np.array([[r_ * math.cos(a), r_ * math.sin(a)] for r_ in rr for a in aa])
            worst = np.max(np.stack([-((grid - P) @ n) for P, n in cons]), axis=0).clip(min=0.0)
            assert violation(out[b], cons) <= worst.min() + 1e-6, f"case {b}: LP3 result is not a minimum-penetration point"
    print(f"\nLP property ({'dense' if dense else 'sparse'}): {n_feasible} feasible, {n_infeasible} infeasible cases checked")
    assert n_feasible >= (150 if not dense else 30)
    if dense:
        assert n_infeasible >= 30, "the dense family must exercise the LP3 fallback"


def test_static_neighbour_takes_full_responsibility_and_moving_one_half():
    p = ORCAPlanner(pref_bias=0.0, tau=2.0, tau_obstacle=2.0)
    pos, vel = np.zeros((1, 2)), np.array([[3.0, 0.0]])
    pref = vel.copy()

    def new_velocity(is_static):
        neigh = np.array([[[6.0, 0.1, 0.0, 0.0, RADIUS, is_static]]])
        return p.compute_velocity_arrays(pos, vel, pref, neigh)[0]

    dyn, stat = new_velocity(0.0), new_velocity(1.0)
    change_dyn, change_stat = dyn - vel[0], stat - vel[0]
    assert np.linalg.norm(change_dyn) > 1e-3
    # pref == current velocity, so the result is v + resp * u: exactly twice the change for the immovable neighbour
    assert np.linalg.norm(change_stat) == pytest.approx(2.0 * np.linalg.norm(change_dyn), rel=1e-9)
    assert np.allclose(change_stat, 2.0 * change_dyn, atol=1e-9)


def test_neighbour_selection_distance_cutoff_budget_and_padding():
    p8 = ORCAPlanner(pref_bias=0.0)
    p9 = ORCAPlanner(pref_bias=0.0, max_neighbors=9)
    pos, vel, pref = np.zeros((1, 2)), np.array([[2.0, 0.0]]), np.array([[4.0, 0.0]])
    # eight resting robots behind us: the eight nearest, none of them restricts forward motion
    near = np.array([[-2.0 - 0.3 * k, 0.6 * (k - 3.5), 0.0, 0.0, RADIUS, 0.0] for k in range(8)])
    base = p8.compute_velocity_arrays(pos, vel, pref, near[None])
    assert np.allclose(base, [[4.0, 0.0]])
    # padding rows (radius 0) and NaN rows change nothing
    padded = np.vstack([near, np.zeros((3, 6)), np.full((1, 6), np.nan)])
    assert np.array_equal(p8.compute_velocity_arrays(pos, vel, pref, padded[None]), base)
    # The distance cut-off cannot be checked here: with the default neighbor_dist nothing beyond it could reach us within
    # tau, and the 8-neighbour budget would drop an extra robot whatever the cut-off does. See the dedicated test below.
    # a ninth robot, farther than the eight, is on a collision course: the 8-budget planner never sees it, a 9-budget
    # planner does
    ninth = np.array([[7.0, 0.0, -3.0, 0.0, RADIUS, 0.0]])
    with_ninth = np.vstack([near, ninth])[None]
    assert np.array_equal(p8.compute_velocity_arrays(pos, vel, pref, with_ninth), base)
    assert not np.allclose(p9.compute_velocity_arrays(pos, vel, pref, with_ninth), base, atol=1e-3)
    # rows are ranked by distance, not by position in the array: reversing the order changes nothing
    shuffled = np.vstack([ninth, near[::-1]])[None]
    assert np.array_equal(p9.compute_velocity_arrays(pos, vel, pref, shuffled),
                          p9.compute_velocity_arrays(pos, vel, pref, with_ninth))
    # static points have their own budget: with max_static=0 they are ignored, otherwise a point on the path deflects us
    point = np.array([[[3.0, 0.0]]])
    ahead = np.zeros((1, 0, 6))
    no_static = ORCAPlanner(pref_bias=0.0, max_static=0)
    assert np.allclose(no_static.compute_velocity_arrays(pos, vel, pref, ahead, points=point), [[4.0, 0.0]])
    assert not np.allclose(p8.compute_velocity_arrays(pos, vel, pref, ahead, points=point), [[4.0, 0.0]], atol=1e-3)


def test_neighbor_dist_cutoff_ignores_far_robots_and_points_and_keeps_near_ones():
    kw = dict(pref_bias=0.0, tau=3.0, tau_obstacle=3.0)
    p = ORCAPlanner(neighbor_dist=5.0, **kw)
    unlimited = ORCAPlanner(neighbor_dist=50.0, **kw)
    pos, vel, pref = np.zeros((1, 2)), np.array([[2.0, 0.0]]), np.array([[4.0, 0.0]])
    no_rows = np.zeros((1, 0, 6))

    def head_on(dist):  # one robot straight ahead, closing at 6 cells/s: well inside the horizon at either distance
        return np.array([[[dist, 0.0, -4.0, 0.0, RADIUS, 0.0]]])

    def wall_point(dist):  # one static point straight ahead
        return np.array([[[dist, 0.0]]])

    # robots: 5.1 > neighbor_dist is ignored (the result is exactly the preferred velocity), 4.9 is not
    assert np.array_equal(p.compute_velocity_arrays(pos, vel, pref, head_on(5.1)), pref)
    assert not np.allclose(p.compute_velocity_arrays(pos, vel, pref, head_on(4.9)), pref, atol=1e-3)
    # ... and it really is the cut-off that ignores the robot at 5.1: without it the same robot changes the result
    assert not np.allclose(unlimited.compute_velocity_arrays(pos, vel, pref, head_on(5.1)), pref, atol=1e-3)
    # static points obey the same cut-off
    assert np.array_equal(p.compute_velocity_arrays(pos, vel, pref, no_rows, points=wall_point(5.1)), pref)
    assert not np.allclose(p.compute_velocity_arrays(pos, vel, pref, no_rows, points=wall_point(4.9)), pref, atol=1e-3)
    assert not np.allclose(unlimited.compute_velocity_arrays(pos, vel, pref, no_rows, points=wall_point(5.1)), pref,
                           atol=1e-3)
    # the distance is measured from the robot, not from the origin: shifting robot and neighbour together changes nothing
    shift = np.array([[37.0, -12.0]])
    moved = head_on(4.9).copy()
    moved[0, 0, 0:2] += shift[0]
    assert np.allclose(p.compute_velocity_arrays(pos + shift, vel, pref, moved),
                       p.compute_velocity_arrays(pos, vel, pref, head_on(4.9)), atol=1e-9)
    # default cut-off = 2 v_max tau + 2 r (documented)
    assert ORCAPlanner().neighbor_dist == pytest.approx(2 * LIMITS.v_max * 3.0 + 2 * RADIUS)


def test_array_api_matches_object_api_when_the_preferred_velocity_is_identical():
    rng = np.random.default_rng(5)
    p = ORCAPlanner()
    b = 12
    pos = rng.uniform(0, 30, (b, 2))
    vel = rng.uniform(-2, 2, (b, 2))
    obs = []
    for i in range(b):
        k = int(rng.integers(0, 9))
        rows = np.zeros((k, 6))
        rows[:, 0:2] = pos[i] + rng.uniform(-5, 5, (k, 2))
        rows[:, 2:4] = rng.uniform(-2, 2, (k, 2))
        rows[:, 4] = RADIUS
        rows[:, 5] = (rng.uniform(size=k) < 0.2).astype(float)
        obs.append(Obstacles(points=pos[i] + rng.uniform(-4, 4, (int(rng.integers(0, 15)), 2)), agents=rows))
    # 100-cell straight paths keep the preferred velocity at v_max * unit direction
    dirs = rng.normal(size=(b, 2))
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    paths = [Path([pos[i], pos[i] + 100.0 * dirs[i]]) for i in range(b)]
    batch = p.compute_velocity_batch(np.column_stack([pos, np.zeros(b)]), np.column_stack([vel, np.zeros(b)]), paths, obs)
    kmax = max(len(o.agents) for o in obs)
    mmax = max(len(o.points) for o in obs)
    neigh = np.zeros((b, kmax, 6))
    pts = np.full((b, mmax, 2), np.nan)
    for i, o in enumerate(obs):
        neigh[i, :len(o.agents)] = o.agents
        pts[i, :len(o.points)] = o.points
    arr = p.compute_velocity_arrays(pos, vel, dirs * LIMITS.v_max, neigh, points=pts)
    assert np.allclose(arr, batch[:, :2], rtol=0.0, atol=1e-9)  # pref differs from v_max * dir by rounding only


# ------------------------------------------------------------------------------------ determinism / batch / threads
def make_scene(seed: int, b: int = 48):
    rng = np.random.default_rng(seed)
    pos = rng.uniform(0, 25, (b, 2))
    poses = np.column_stack([pos, rng.uniform(-np.pi, np.pi, b)])
    vels = np.column_stack([rng.uniform(-3, 3, (b, 2)), rng.uniform(-1, 1, b)])
    paths, obs = [], []
    for i in range(b):
        k = int(rng.integers(0, 12))
        rows = np.zeros((k, 6))
        rows[:, 0:2] = pos[i] + rng.uniform(-6, 6, (k, 2))
        rows[:, 2:4] = rng.uniform(-3, 3, (k, 2))
        rows[:, 4] = rng.uniform(0.3, 0.5, k)
        rows[:, 5] = (rng.uniform(size=k) < 0.15).astype(float)
        obs.append(Obstacles(points=pos[i] + rng.uniform(-5, 5, (int(rng.integers(0, 40)), 2)), agents=rows))
        kind = int(rng.integers(0, 5))
        if kind == 0:
            paths.append(Path(points=np.zeros((0, 2))))
        elif kind == 1:
            paths.append(Path.failure(start=pos[i]))
        elif kind == 2:
            paths.append(Path([pos[i] + rng.uniform(-1, 1, 2)]))
        else:
            paths.append(Path(np.cumsum(rng.uniform(-3, 3, (int(rng.integers(2, 9)), 2)), axis=0) + pos[i]))
    return poses, vels, paths, obs


def test_deterministic_across_calls_and_instances():
    poses, vels, paths, obs = make_scene(11)
    a = ORCAPlanner().compute_velocity_batch(poses, vels, paths, obs)
    b = ORCAPlanner().compute_velocity_batch(poses, vels, paths, obs)
    c = ORCAPlanner().compute_velocity_batch(poses, vels, paths, obs)
    assert np.array_equal(a, b) and np.array_equal(b, c)
    r1 = run_closed_loop(ORCAPlanner(**CIRCLE_KW), [[0, 0], [12, 0.0]], [[12, 0], [0, 0]], 100)
    r2 = run_closed_loop(ORCAPlanner(**CIRCLE_KW), [[0, 0], [12, 0.0]], [[12, 0], [0, 0]], 100)
    assert np.array_equal(r1["pos_hist"], r2["pos_hist"])


def test_inputs_are_not_modified():
    poses, vels, paths, obs = make_scene(12, b=10)
    snap = (poses.copy(), vels.copy(), [p.points.copy() for p in paths], [(o.points.copy(), o.agents.copy()) for o in obs])
    ORCAPlanner().compute_velocity_batch(poses, vels, paths, obs)
    assert np.array_equal(poses, snap[0]) and np.array_equal(vels, snap[1])
    assert all(np.array_equal(p.points, s) for p, s in zip(paths, snap[2]))
    assert all(np.array_equal(o.points, s[0]) and np.array_equal(o.agents, s[1]) for o, s in zip(obs, snap[3]))


@pytest.mark.parametrize("kwargs", [dict(), dict(nh_tau=0.4), dict(max_neighbors=3, max_static=2, tau=1.5)])
def test_batch_equals_loop_of_single_calls(kwargs):
    p = ORCAPlanner(**kwargs)
    poses, vels, paths, obs = make_scene(21)
    batch = p.compute_velocity_batch(poses, vels, paths, obs)
    loop = np.array([p.compute_velocity(poses[i], vels[i], paths[i], obs[i]) for i in range(len(poses))])
    assert batch.shape == (len(poses), 3)
    assert np.array_equal(batch, loop)
    # the base-class default loop (what a planner without a batch override would run) gives the same numbers
    assert np.array_equal(BaseLocalPlanner.compute_velocity_batch(p, poses, vels, paths, obs), batch)
    # robots are packed into shared flat arrays with per-robot offsets: a permuted batch must give the permuted result
    perm = np.random.default_rng(0).permutation(len(poses))
    shuffled = p.compute_velocity_batch(poses[perm], vels[perm], [paths[i] for i in perm], [obs[i] for i in perm])
    assert np.array_equal(shuffled, batch[perm])


def test_batch_result_is_independent_of_the_number_of_threads():
    if numba.config.NUMBA_NUM_THREADS < 2:
        pytest.skip("needs NUMBA_NUM_THREADS >= 2 to compare different thread counts")
    poses, vels, paths, obs = make_scene(31, b=96)
    p = ORCAPlanner()
    original = numba.get_num_threads()
    results = {}
    try:
        for n in sorted({1, 2, 3, numba.config.NUMBA_NUM_THREADS} & set(range(1, numba.config.NUMBA_NUM_THREADS + 1))):
            numba.set_num_threads(n)
            results[n] = p.compute_velocity_batch(poses, vels, paths, obs)
    finally:
        numba.set_num_threads(original)
    ref = results[1]
    assert len(results) >= 2
    for n, out in results.items():
        assert np.array_equal(out, ref), f"result differs with {n} threads"


def test_limits_are_respected_including_custom_limits():
    poses, vels, paths, obs = make_scene(41, b=96)
    for limits in (RobotLimits(), RobotLimits(v_max=1.5, w_max=0.7, radius=0.5)):
        for kwargs in (dict(), dict(nh_tau=0.3)):
            out = ORCAPlanner(limits=limits, **kwargs).compute_velocity_batch(poses, vels, paths, obs)
            assert np.all(np.isfinite(out))
            assert np.hypot(out[:, 0], out[:, 1]).max() <= limits.v_max
            assert np.abs(out[:, 2]).max() <= limits.w_max


def test_omega_turns_towards_the_velocity_and_is_rate_limited():
    p = ORCAPlanner()
    path = Path([[0, 0], [0, 20]])  # heading +y
    aligned = p.compute_velocity((0.0, 0.0, math.pi / 2), (0, 0, 0), path, Obstacles())
    assert aligned[2] == pytest.approx(0.0, abs=0.2)  # only the small clockwise preference bias remains
    left = p.compute_velocity((0.0, 0.0, 0.0), (0, 0, 0), path, Obstacles())
    right = p.compute_velocity((0.0, 0.0, math.pi), (0, 0, 0), path, Obstacles())
    assert left[2] == pytest.approx(LIMITS.w_max)    # error ~pi/2 x gain 4 saturates at +w_max
    assert right[2] == pytest.approx(-LIMITS.w_max)  # error ~-pi/2 saturates at -w_max
    small = p.compute_velocity((0.0, 0.0, math.pi / 2 - 0.1), (0, 0, 0), path, Obstacles())
    assert 0.0 < small[2] < LIMITS.w_max


# ------------------------------------------------------------------------------------------------ non-holonomic variant
def test_nh_variant_limits_the_lateral_component_to_a_wedge_around_the_heading():
    nh_tau = 0.2
    p = ORCAPlanner(nh_tau=nh_tau, pref_bias=0.0)
    phi = LIMITS.w_max * nh_tau
    heading = math.pi / 2
    pos = np.zeros((1, 2))
    # wants to go sideways (+x) while heading +y: must be pulled into the wedge |angle - heading| <= phi
    v = p.compute_velocity_arrays(pos, np.zeros((1, 2)), np.array([[4.0, 0.0]]), heading=np.array([heading]))[0]
    angle = math.atan2(v[1], v[0])
    assert abs(angle - heading) <= phi + 1e-9
    assert np.hypot(*v) > 0.5
    # heading already aligned: unchanged
    v2 = p.compute_velocity_arrays(pos, np.zeros((1, 2)), np.array([[0.0, 4.0]]), heading=np.array([heading]))[0]
    assert np.allclose(v2, [0.0, 4.0], atol=1e-9)
    # random headings and preferences: the wedge always holds
    rng = np.random.default_rng(2)
    n = 200
    th = rng.uniform(-np.pi, np.pi, n)
    pref = rng.normal(0, 3, (n, 2))
    out = p.compute_velocity_arrays(np.zeros((n, 2)), np.zeros((n, 2)), pref, heading=th)
    h = np.column_stack([np.cos(th), np.sin(th)])
    lat = out[:, 0] * -h[:, 1] + out[:, 1] * h[:, 0]
    fwd = np.sum(out * h, axis=1)
    assert np.all(fwd >= -1e-9)
    assert np.all(np.abs(lat) <= math.tan(phi) * fwd + 1e-9)
    with pytest.raises(ValueError):
        p.compute_velocity_arrays(pos, np.zeros((1, 2)), np.ones((1, 2)))  # heading required


def test_nh_variant_reaches_goal_and_avoids_head_on_collision():
    p = ORCAPlanner(nh_tau=0.5)
    r = run_closed_loop(p, [[0.0, 0.0]], [[6.0, 6.0]], 300, headings=[math.pi])
    assert r["steps"] is not None
    r = run_closed_loop(ORCAPlanner(nh_tau=0.5), [[0.0, 0.0], [20.0, 0.0]], [[20.0, 0.0], [0.0, 0.0]], 400,
                        headings=[0.0, math.pi])
    assert r["steps"] is not None and r["min_pair"] >= 2 * RADIUS - 1e-6
    print(f"\nNH head-on: {r['steps']} steps, min centre distance {r['min_pair']:.3f}")


def test_nh_variant_rotates_in_place_when_the_goal_is_behind_it():
    path = Path([[0, 0], [10, 0]])
    for nh_tau in (0.2, 0.5, 1.0):
        p = ORCAPlanner(nh_tau=nh_tau, pref_bias=0.0)
        # heading -x, goal +x: the wedge around the heading leaves only its apex, so the robot must turn without moving
        vx, vy, w = p.compute_velocity((0.0, 0.0, math.pi), (0.0, 0.0, 0.0), path, Obstacles())
        assert math.hypot(vx, vy) < 1e-9, f"nh_tau={nh_tau}: moved with the goal behind it"
        assert abs(w) == pytest.approx(LIMITS.w_max), f"nh_tau={nh_tau}: did not rotate (omega={w})"
    # it turns the short way round: heading just below +pi must decrease towards 0, just above -pi must increase
    p = ORCAPlanner(nh_tau=0.5, pref_bias=0.0)
    assert p.compute_velocity((0.0, 0.0, math.pi - 0.3), (0.0, 0.0, 0.0), path, Obstacles())[2] < 0.0
    assert p.compute_velocity((0.0, 0.0, -math.pi + 0.3), (0.0, 0.0, 0.0), path, Obstacles())[2] > 0.0
    # a goal that is only mildly off the heading is still approached while turning (no stop-and-turn)
    vx, vy, w = p.compute_velocity((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), Path([[0, 0], [0, 10]]), Obstacles())
    assert math.hypot(vx, vy) > 1.0 and w > 0.0


@pytest.mark.parametrize("nh_tau", [0.2, 0.5, 1.0])
@pytest.mark.parametrize("bias", [0.02, 0.0])
def test_nh_variant_reaches_a_goal_in_every_direction_relative_to_its_heading(nh_tau, bias):
    n = 16
    heads = -np.pi + 2 * np.pi * np.arange(n) / n  # includes straight away from the goal and every side
    starts = np.column_stack([np.zeros(n), 40.0 * np.arange(n)])  # 40 cells apart: out of each other's sensing range
    for dist in (10.0, 0.4):
        goals = starts + [dist, 0.0]
        r = run_closed_loop(ORCAPlanner(nh_tau=nh_tau, pref_bias=bias), starts, goals, 300, headings=heads)
        assert r["steps"] is not None, f"nh_tau={nh_tau} bias={bias} dist={dist}: some robot never arrived"
        assert r["max_omega"] <= LIMITS.w_max + 1e-12 and r["max_speed"] <= LIMITS.v_max


def test_holonomic_default_is_unconstrained_by_heading():
    p = ORCAPlanner(pref_bias=0.0)
    v = p.compute_velocity_arrays(np.zeros((1, 2)), np.zeros((1, 2)), np.array([[4.0, 0.0]]))[0]
    assert np.allclose(v, [4.0, 0.0])


# ------------------------------------------------------------------------------------------- robustness / input checks
NAN, INF = float("nan"), float("inf")


@pytest.mark.parametrize("pose,vel", [((NAN, 0.0, 0.0), (0.0, 0.0, 0.0)), ((0.0, INF, 0.0), (0.0, 0.0, 0.0)),
                                      ((-INF, NAN, 0.3), (0.0, 0.0, 0.0)), ((1.0, 1.0, 0.0), (NAN, 0.0, 0.0)),
                                      ((1.0, 1.0, 0.0), (0.0, -INF, 0.0))])
@pytest.mark.parametrize("kwargs", [dict(), dict(nh_tau=0.4)])
def test_non_finite_pose_or_velocity_holds_the_robot_instead_of_returning_nan(pose, vel, kwargs):
    p = ORCAPlanner(**kwargs)
    obs = Obstacles(points=[[3.0, 1.0]], agents=[[4.0, 1.0, -1.0, 0.0, RADIUS, 0.0]])
    assert p.compute_velocity(pose, vel, Path([[0, 0], [10, 0]]), obs) == (0.0, 0.0, 0.0)
    out, status = p.compute_velocity_batch(np.array([pose]), np.array([vel]), [Path([[0, 0], [10, 0]])], [obs],
                                           return_status=True)
    assert np.all(out == 0.0) and status.tolist() == [-2]


def test_non_finite_heading_keeps_the_linear_velocity_and_gives_zero_omega():
    path, obs = Path([[0, 0], [10, 0]]), Obstacles(agents=[[5.0, 0.2, -1.0, 0.0, RADIUS, 0.0]])
    p = ORCAPlanner()
    ref = p.compute_velocity((0.0, 0.0, 0.0), (0.0, 0.0, 0.0), path, obs)
    for bad in (NAN, INF, -INF):
        vx, vy, w = p.compute_velocity((0.0, 0.0, bad), (0.0, 0.0, 0.0), path, obs)
        assert (vx, vy) == ref[:2] and w == 0.0
        assert np.hypot(vx, vy) <= LIMITS.v_max
    # the non-holonomic wedge needs the heading: without a usable one the robot holds
    assert ORCAPlanner(nh_tau=0.4).compute_velocity((0.0, 0.0, NAN), (0.0, 0.0, 0.0), path, obs) == (0.0, 0.0, 0.0)


def test_non_finite_entries_do_not_disturb_the_other_robots_of_a_batch():
    poses, vels, paths, obs = make_scene(51, b=12)
    p = ORCAPlanner()
    ref = p.compute_velocity_batch(poses, vels, paths, obs)
    bad_poses, bad_vels = poses.copy(), vels.copy()
    bad_poses[3, 0] = NAN
    bad_vels[7, 1] = INF
    bad_poses[9, 2] = NAN
    out = p.compute_velocity_batch(bad_poses, bad_vels, paths, obs)
    assert np.all(np.isfinite(out))
    assert np.all(out[[3, 7]] == 0.0)
    keep = [i for i in range(12) if i not in (3, 7)]
    assert np.array_equal(out[keep, :2], ref[keep, :2])          # linear part untouched, also for the NaN-heading robot
    assert np.array_equal(out[[i for i in keep if i != 9], 2], ref[[i for i in keep if i != 9], 2])
    assert out[9, 2] == 0.0


def test_non_finite_preferred_velocity_and_neighbour_rows_are_handled_safely():
    p = ORCAPlanner(pref_bias=0.0)
    pos, vel = np.zeros((1, 2)), np.array([[1.0, 0.0]])
    rows = np.array([[[3.0, 0.0, -2.0, 0.0, RADIUS, 0.0]]])
    # an unknown preferred velocity counts as "stay put but yield"
    assert np.array_equal(p.compute_velocity_arrays(pos, vel, np.full((1, 2), NAN), rows),
                          p.compute_velocity_arrays(pos, vel, np.zeros((1, 2)), rows))
    assert np.array_equal(p.compute_velocity_arrays(pos, vel, np.array([[INF, 0.0]]), rows),
                          p.compute_velocity_arrays(pos, vel, np.zeros((1, 2)), rows))
    # a neighbour without a usable position, velocity or radius gives no constraint (and no NaN)
    pref = np.array([[4.0, 0.0]])
    clean = p.compute_velocity_arrays(pos, vel, pref, np.zeros((1, 0, 6)))
    for bad_row in ([NAN, 0.0, -2.0, 0.0, RADIUS, 0.0], [3.0, 0.0, NAN, 0.0, RADIUS, 0.0],
                    [3.0, 0.0, -2.0, INF, RADIUS, 0.0], [INF, 0.0, -2.0, 0.0, RADIUS, 0.0],
                    [3.0, 0.0, -2.0, 0.0, NAN, 0.0]):
        out = p.compute_velocity_arrays(pos, vel, pref, np.array([[bad_row]]))
        assert np.array_equal(out, clean), bad_row
    # ... and it does not use up a slot of the neighbour budget either: with room for one neighbour, an unusable row that is
    # nearer than a valid head-on robot must not push the valid one out
    one = ORCAPlanner(pref_bias=0.0, max_neighbors=1)
    valid_row = [3.0, 0.0, -2.0, 0.0, RADIUS, 0.0]
    only_valid = one.compute_velocity_arrays(pos, vel, pref, np.array([[valid_row]]))
    assert not np.allclose(only_valid, clean, atol=1e-3)  # the valid robot does constrain
    for bad_row in ([1.0, 0.5, NAN, 0.0, RADIUS, 0.0], [1.0, 0.5, 0.0, INF, RADIUS, 0.0]):
        both = one.compute_velocity_arrays(pos, vel, pref, np.array([[bad_row, valid_row]]))
        assert np.array_equal(both, only_valid), bad_row
    # the array API reports unusable input per robot
    out, status = p.compute_velocity_arrays(np.array([[0.0, 0.0], [NAN, 1.0]]), np.zeros((2, 2)), np.ones((2, 2)),
                                            return_status=True)
    assert status.tolist() == [0, -2] and np.all(out[1] == 0.0) and np.all(np.isfinite(out))


def test_constructor_rejects_nan_and_non_positive_parameters():
    for bad in (dict(tau=NAN), dict(tau=INF), dict(tau_obstacle=NAN), dict(dt=NAN), dict(dt=0.0), dict(neighbor_dist=-1.0),
                dict(neighbor_dist=0.0), dict(neighbor_dist=NAN), dict(nh_tau=NAN), dict(nh_tau=INF), dict(margin=NAN),
                dict(point_radius=-0.1), dict(lookahead=INF), dict(pref_bias=NAN), dict(max_neighbors=-1)):
        with pytest.raises(ValueError):
            ORCAPlanner(**bad)
    assert ORCAPlanner(neighbor_dist=INF).neighbor_dist == INF  # "no cut-off" stays available


def test_wrongly_shaped_inputs_raise_value_error():
    p = ORCAPlanner()
    path, obs = [Path([[0, 0], [1, 0]])] * 3, [Obstacles()] * 3
    with pytest.raises(ValueError, match="poses"):
        p.compute_velocity_batch(np.zeros((3, 4)), np.zeros((3, 3)), path, obs)
    with pytest.raises(ValueError, match="vels"):
        p.compute_velocity_batch(np.zeros((3, 3)), np.zeros((3, 2)), path, obs)
    with pytest.raises(ValueError, match="pose"):
        p.compute_velocity((0.0, 0.0), (0.0, 0.0, 0.0), path[0], obs[0])
    ok2 = np.zeros((3, 2))
    with pytest.raises(ValueError, match="pos"):
        p.compute_velocity_arrays(np.zeros((3, 3)), ok2, ok2)
    with pytest.raises(ValueError, match="vel"):
        p.compute_velocity_arrays(ok2, np.zeros((2, 3)), ok2)     # 6 elements: must not be silently reshaped to [3, 2]
    with pytest.raises(ValueError, match="pref"):
        p.compute_velocity_arrays(ok2, ok2, np.zeros((4, 2)))
    with pytest.raises(ValueError, match="heading"):
        ORCAPlanner(nh_tau=0.4).compute_velocity_arrays(ok2, ok2, ok2, heading=np.zeros(2))
    # a single (2,) row is still accepted
    assert p.compute_velocity_arrays(np.zeros(2), np.zeros(2), np.array([1.0, 0.0])).shape == (1, 2)


def test_batch_status_reports_fallback_hold_and_feasible_robots():
    p = ORCAPlanner()
    ok = Path([[0, 0], [20, 0]])
    # robot 0: free; robots 1 and 2 sit in the same squeeze, between four obstacles that all overlap them (opposite
    # half-planes cannot be met together -> LP3 fallback, status -1); robot 1 has no path, so it holds (zero twist) and its
    # avoidance result is not reported (status 0), robot 2 has a path
    box = Obstacles(points=[[0.6, 0.0], [-0.6, 0.0]],
                    agents=[[0.0, 0.6, 0.0, 0.0, RADIUS, 1.0], [0.0, -0.6, 0.0, 0.0, RADIUS, 1.0]])
    poses = np.array([[0.0, 30.0, 0.0], [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]])
    out, status = p.compute_velocity_batch(poses, np.zeros((3, 3)), [ok, Path.failure(), ok], [Obstacles(), box, box],
                                           return_status=True)
    assert status.dtype == np.int64 and status.tolist() == [0, 0, -1]
    assert np.all(out[1] == 0.0) and out[0, 0] > 0.0
    assert np.hypot(*out[2, :2]) <= LIMITS.v_max
    # the status of the batch call agrees with the array API on the same robot
    _, arr_status = p.compute_velocity_arrays(poses[2:, :2], np.zeros((1, 2)), np.array([[4.0, 0.0]]), box.agents[None],
                                              points=box.points[None], return_status=True)
    assert arr_status.tolist() == [-1]


# --------------------------------------------------------------------------------------------------------- performance
def test_performance_128_robots_8_neighbours():
    rng = np.random.default_rng(0)
    b, k = 128, 8
    pos = rng.uniform(0, 40, (b, 2))
    vel = rng.uniform(-2, 2, (b, 2))
    neigh = np.zeros((b, k, 6))
    neigh[:, :, 0:2] = pos[:, None, :] + rng.uniform(-4, 4, (b, k, 2))
    neigh[:, :, 2:4] = rng.uniform(-2, 2, (b, k, 2))
    neigh[:, :, 4] = RADIUS
    pref = rng.uniform(-4, 4, (b, 2))
    p = ORCAPlanner()
    paths = [Path([pos[i], pos[i] + rng.uniform(-20, 20, 2)]) for i in range(b)]
    obs = [Obstacles(points=pos[i] + rng.uniform(-3, 3, (20, 2)), agents=neigh[i]) for i in range(b)]
    poses, vels = np.column_stack([pos, np.zeros(b)]), np.column_stack([vel, np.zeros(b)])
    p.compute_velocity_arrays(pos, vel, pref, neigh)          # warm-up (compile / cache load)
    p.compute_velocity_batch(poses, vels, paths, obs)

    def timed(fn, reps=40):
        ts = []
        for _ in range(reps):
            t = time.perf_counter()
            fn()
            ts.append(time.perf_counter() - t)
        return float(np.median(ts)) * 1e3, float(np.min(ts)) * 1e3

    # the machine is shared: medians with all threads can be inflated by other jobs, so the assertions use the best of
    # 40 calls (what the code costs when it is not preempted) and the single-thread time is reported as well
    original = numba.get_num_threads()
    report = {}
    try:
        for threads in sorted({1, original}):
            numba.set_num_threads(threads)
            report[threads] = (timed(lambda: p.compute_velocity_arrays(pos, vel, pref, neigh)),
                               timed(lambda: p.compute_velocity_batch(poses, vels, paths, obs)))
    finally:
        numba.set_num_threads(original)
    for threads, ((am, an), (om, on)) in report.items():
        print(f"\n128 robots x 8 neighbours, {threads} thread(s): array API median {am:.3f} ms (best {an:.3f}); "
              f"object batch API incl. packing, path and 20 wall points each: median {om:.3f} ms (best {on:.3f})")
    for (_, an), (_, on) in report.values():
        assert an < 10.0 and on < 25.0
