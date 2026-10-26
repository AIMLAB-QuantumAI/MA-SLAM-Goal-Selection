"""Acceptance tests of the local planners DWA, TEB and APF (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 3).

Closed-loop tests assume an ideal twist tracker: ``pose += twist * dt``, and the next call sees the last command as the
current velocity. Distances are in grid cells.

Safety distances used by the collision assertions (no relaxation, no margin):
- static point (a blocked cell, disc footprint of radius 0.5) : ``radius + 0.5 = 0.85``, below that body and cell overlap;
- other robot                                                 : ``radius + radius_other = 0.7``.
The planners aim for more (DWA ``safety_margin`` 0.03, TEB ``inflation`` 0.25, APF ``stop_gap`` 0.1); the tests only demand
that the bodies never overlap.
"""
import math
import time

import numpy as np
import pytest

from planners import get_global_planner, get_local_planner
from planners.local.base import BaseLocalPlanner
from planners.local.dwa import STATIC_POINT_RADIUS, heading_rate, limit_twist, wrap_angle
from planners.types import Costmap, Obstacles, Path, RobotLimits

NAMES = ["dwa", "teb", "apf"]
LIM = RobotLimits()
DT = 0.25
SAFE_POINT = LIM.radius + STATIC_POINT_RADIUS
SAFE_AGENT = 2.0 * LIM.radius
STRAIGHT = np.array([[0.0, 2.0], [20.0, 2.0]])
L_SHAPE = np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0]])


def make(name, **kw):
    return get_local_planner(name, **kw)


def closed_loop(planner, pts, start, obstacles=None, steps=100, theta0=0.0, dt=DT):
    """Run the planner with ideal tracking. ``obstacles`` is an ``Obstacles`` or a callable ``(k, pose, vel) -> Obstacles``."""
    pose = np.array([start[0], start[1], theta0], dtype=float)
    vel = np.zeros(3)
    path = Path(np.asarray(pts, dtype=float))
    poses, vels = [pose.copy()], []
    for k in range(steps):
        obs = obstacles(k, pose, vel) if callable(obstacles) else (obstacles or Obstacles())
        v = np.asarray(planner.compute_velocity(pose, vel, path, obs), dtype=float)
        pose = pose + dt * v
        pose[2] = wrap_angle(pose[2])
        vel = v
        poses.append(pose.copy())
        vels.append(v.copy())
    return np.array(poses), np.array(vels)


def corridor_walls(x0=-2, x1=32, width=3):
    """Rows of blocked cells at y = 0 and y = width + 1: ``width`` free rows (y = 1..width) between them."""
    xs = np.arange(x0, x1, dtype=float)
    return np.concatenate([np.stack([xs, np.zeros_like(xs)], 1), np.stack([xs, np.full_like(xs, width + 1.0)], 1)])


def min_dist(traj_xy, point):
    return float(np.linalg.norm(traj_xy - np.asarray(point)[None, :], axis=1).min())


def all_norms(vx, vy):
    """The largest of the usual ways to compute ``|(vx, vy)|`` (they differ by an ulp)."""
    return max(math.hypot(vx, vy), math.sqrt(vx * vx + vy * vy), float(np.hypot(vx, vy)), float(np.linalg.norm([vx, vy])))


def seg_distance(points, poly):
    """Distance of each point to the polyline ``poly``."""
    a, b = poly[:-1], poly[1:]
    ab = b - a
    out = np.full(len(points), np.inf)
    for i in range(len(a)):
        t = np.clip(((points - a[i]) @ ab[i]) / max(float(ab[i] @ ab[i]), 1e-12), 0.0, 1.0)
        out = np.minimum(out, np.linalg.norm(points - (a[i] + t[:, None] * ab[i]), axis=1))
    return out


# ---------------------------------------------------------------------------------------------------------------------
# interface
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", NAMES)
def test_registry_names_and_constructor(name):
    p = make(name)
    assert isinstance(p, BaseLocalPlanner) and p.name == name and type(p).name == name
    lim = RobotLimits(v_max=2.0, w_max=1.5, a_max=4.0, alpha_max=6.0, radius=0.4)
    q = make(name, limits=lim, dt=0.1, seed=7)
    assert q.limits is lim and q.dt == 0.1
    assert make(name).limits == RobotLimits()
    p.reset()  # per-episode state: nothing to drop, but the call must exist


def test_wrap_angle_range():
    a = np.array([-np.pi, np.pi, 0.0, 3 * np.pi, -3 * np.pi, 2 * np.pi, 0.1 + 2 * np.pi, -0.1 - 4 * np.pi])
    w = wrap_angle(a)
    assert np.all(w > -np.pi - 1e-12) and np.all(w <= np.pi + 1e-12)
    np.testing.assert_allclose(w[:6], [np.pi, np.pi, 0.0, np.pi, np.pi, 0.0], atol=1e-9)
    np.testing.assert_allclose(w[6:], [0.1, -0.1], atol=1e-9)


@pytest.mark.parametrize("name", NAMES)
def test_empty_and_failed_paths_give_zero(name):
    p = make(name)
    obs = Obstacles(points=[[3.0, 3.0]], agents=[[2.0, 2.0, 0.0, 0.0, 0.35, 1.0]])
    cases = [Path(points=np.zeros((0, 2))), Path.failure(), Path.failure(start=(1.0, 2.0), reason="blocked"),
             Path(points=[[5.0, 5.0], [9.0, 5.0]], success=False)]
    for path in cases:
        assert p.compute_velocity((1.0, 1.0, 0.3), (1.0, -1.0, 0.5), path, obs) == (0.0, 0.0, 0.0)
        assert p.compute_velocity((1.0, 1.0, 0.3), (0.0, 0.0, 0.0), path, Obstacles()) == (0.0, 0.0, 0.0)


@pytest.mark.parametrize("name", NAMES)
def test_output_is_plain_finite_floats(name):
    v = make(name).compute_velocity((0.0, 2.0, 0.0), (0.0, 0.0, 0.0), Path(STRAIGHT), Obstacles())
    assert isinstance(v, tuple) and len(v) == 3 and all(isinstance(x, float) and np.isfinite(x) for x in v)


@pytest.mark.parametrize("name", NAMES)
def test_batch_api_matches_single_calls(name):
    p = make(name)
    rng = np.random.default_rng(3)
    poses = np.c_[rng.uniform(0, 10, (4, 2)), rng.uniform(-3, 3, 4)]
    vels = rng.uniform(-1, 1, (4, 3))
    paths = [Path(np.array([[x, y], [x + 8, y + 3]])) for x, y, _ in poses]
    obs = [Obstacles(points=rng.uniform(0, 12, (3, 2))) for _ in range(4)]
    batch = p.compute_velocity_batch(poses, vels, paths, obs)
    single = np.array([make(name).compute_velocity(poses[i], vels[i], paths[i], obs[i]) for i in range(4)])
    np.testing.assert_array_equal(batch, single)


# ---------------------------------------------------------------------------------------------------------------------
# (1) free space: reach the end of the path and stop there
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("label,pts,start,steps", [("straight", STRAIGHT, (0.0, 2.0), 70), ("L", L_SHAPE, (0.0, 0.0), 70)])
def test_reaches_path_end_and_stops(name, label, pts, start, steps):
    poses, vels = closed_loop(make(name), pts, start, steps=steps)
    goal = pts[-1]
    d = np.linalg.norm(poses[:, :2] - goal, axis=1)
    arrived = np.flatnonzero(d < 0.1)
    assert len(arrived), f"{name}/{label}: never within 0.1 of the goal (closest {d.min():.3f})"
    k = arrived[0]
    assert k <= 45, f"{name}/{label}: arrival after {k} steps"
    assert np.all(d[k:] < 0.1), "leaves the goal neighbourhood again (oscillation / overshoot)"
    assert np.abs(vels[-10:]).max() < 1e-9, "not standing still at the end"
    assert np.abs(np.diff(poses[-10:, :2], axis=0)).max() < 1e-9
    assert seg_distance(poses[:, :2], pts).max() < 1.5, "strays from the path"


@pytest.mark.parametrize("name", NAMES)
def test_returns_to_the_path_from_a_lateral_offset(name):
    p = make(name)
    v = p.compute_velocity((5.0, 5.0, 0.0), (0.0, 0.0, 0.0), Path(STRAIGHT), Obstacles())
    assert v[0] > 0.2 and v[1] < -0.2, "must move along and towards the path"
    poses, _ = closed_loop(make(name), STRAIGHT, (3.0, 5.0), steps=80)
    assert np.linalg.norm(poses[-1, :2] - STRAIGHT[-1]) < 0.1
    assert abs(poses[40, 1] - 2.0) < 0.6, "should have merged onto the path by now"


@pytest.mark.parametrize("name", NAMES)
def test_single_point_path_and_duplicate_vertices(name):
    poses, vels = closed_loop(make(name), [[8.0, 3.0]], (2.0, 3.0), steps=50)
    assert np.linalg.norm(poses[-1, :2] - [8.0, 3.0]) < 0.1 and np.abs(vels[-5:]).max() < 1e-9
    dup = [[0.0, 2.0], [0.0, 2.0], [6.0, 2.0], [6.0, 2.0], [6.0, 2.0]]
    poses, vels = closed_loop(make(name), dup, (0.0, 2.0), steps=50)
    assert np.all(np.isfinite(poses)) and np.linalg.norm(poses[-1, :2] - [6.0, 2.0]) < 0.1


@pytest.mark.parametrize("name", NAMES)
def test_omega_turns_towards_direction_of_travel_and_wraps(name):
    west = Path(np.array([[10.0, 2.0], [0.0, 2.0]]))
    # heading just below +pi and just above -pi: the short way round is a small turn, of opposite sign
    w_pos = make(name).compute_velocity((10.0, 2.0, 3.0), (0.0, 0.0, 0.0), west, Obstacles())[2]
    w_neg = make(name).compute_velocity((10.0, 2.0, -3.0), (0.0, 0.0, 0.0), west, Obstacles())[2]
    assert w_pos > 0.0 and w_neg < 0.0
    assert abs(w_pos) < LIM.w_max and abs(w_neg) < LIM.w_max          # small error -> not saturated
    # closed loop: heading aligned with the direction of travel after the start-up
    poses, vels = closed_loop(make(name), STRAIGHT, (0.0, 2.0), steps=15, theta0=2.5)
    assert abs(wrap_angle(poses[12, 2] - 0.0)) < 0.25
    assert np.all(np.abs(poses[:, 2]) <= np.pi + 1e-9)


# ---------------------------------------------------------------------------------------------------------------------
# (2) static point obstacle on the path
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", NAMES)
def test_passes_static_point_on_the_path(name):
    obs = Obstacles(points=[[10.0, 2.0]])
    poses, vels = closed_loop(make(name), STRAIGHT, (0.0, 2.0), obs, steps=90)
    assert min_dist(poses[:, :2], (10.0, 2.0)) >= SAFE_POINT
    assert np.linalg.norm(poses[-1, :2] - STRAIGHT[-1]) < 0.15, "did not get to the end after the detour"
    assert poses[:, 0].max() > 10.5


@pytest.mark.parametrize("name", NAMES)
def test_passes_random_point_obstacles_near_the_path(name):
    rng = np.random.default_rng(11)
    worst = np.inf
    for _ in range(6):
        pt = np.array([rng.uniform(6.0, 14.0), 2.0 + rng.uniform(-0.6, 0.6)])
        poses, _ = closed_loop(make(name), STRAIGHT, (0.0, 2.0), Obstacles(points=[pt]), steps=90)
        worst = min(worst, min_dist(poses[:, :2], pt))
        assert np.linalg.norm(poses[-1, :2] - STRAIGHT[-1]) < 0.15, f"point {pt}: not at the goal"
    assert worst >= SAFE_POINT, f"closest approach {worst:.3f} < {SAFE_POINT}"


# ---------------------------------------------------------------------------------------------------------------------
# (3) static robot in a corridor of width 3
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("y_static", [2.0, 1.6, 2.4])
def test_goes_around_static_robot_in_corridor(name, y_static):
    walls = corridor_walls()
    agent = [10.0, y_static, 0.0, 0.0, LIM.radius, 1.0]
    obs = Obstacles(points=walls, agents=[agent])
    poses, _ = closed_loop(make(name), np.array([[0.0, 2.0], [24.0, 2.0]]), (0.0, 2.0), obs, steps=110)
    xy = poses[:, :2]
    assert min_dist(xy, agent[:2]) >= SAFE_AGENT, "overlaps the static robot"
    assert np.linalg.norm(walls[:, None, :] - xy[None, :, :], axis=2).min() >= SAFE_POINT, "touches a corridor wall"
    assert np.linalg.norm(xy[-1] - [24.0, 2.0]) < 0.15, "did not pass the static robot"


@pytest.mark.parametrize("name", NAMES)
def test_dead_end_corridor_is_not_run_into(name):
    """A door across the whole corridor: the robot may not touch it and must end up (nearly) standing still."""
    walls = np.concatenate([corridor_walls(), np.array([[12.0, y] for y in range(0, 5)], dtype=float)])
    poses, vels = closed_loop(make(name), np.array([[0.0, 2.0], [24.0, 2.0]]), (0.0, 2.0), Obstacles(points=walls), steps=80)
    assert np.linalg.norm(walls[:, None, :] - poses[None, :, :2], axis=2).min() >= SAFE_POINT
    assert poses[:, 0].max() < 12.0
    assert np.abs(vels[-10:, :2]).max() < 0.05, "still moving against the door at the end"
    assert np.abs(vels[-10:, 2]).max() < 0.05, "still turning in front of the door (yaw chatter)"


# ---------------------------------------------------------------------------------------------------------------------
# (4) limits, (5) determinism
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("lim", [RobotLimits(), RobotLimits(v_max=1.5, w_max=0.8, a_max=3.0, alpha_max=5.0, radius=0.45)])
def test_limits_respected_for_random_inputs(name, lim):
    p = make(name, limits=lim)
    rng = np.random.default_rng(5)
    for _ in range(40):
        pose = np.array([*rng.uniform(-5, 25, 2), rng.uniform(-10, 10)])
        vel = np.array([*rng.uniform(-9, 9, 2), rng.uniform(-8, 8)])        # may exceed the limits
        n = int(rng.integers(1, 6))
        pts = pose[:2] + np.cumsum(rng.uniform(-6, 6, (n, 2)), axis=0)
        obs = Obstacles(points=pose[:2] + rng.uniform(-6, 6, (int(rng.integers(0, 15)), 2)),
                        agents=np.c_[pose[:2] + rng.uniform(-5, 5, (3, 2)), rng.uniform(-3, 3, (3, 2)),
                                     rng.uniform(0.2, 0.6, 3), rng.integers(0, 2, 3)])
        v = p.compute_velocity(pose, vel, Path(pts), obs)
        assert np.all(np.isfinite(v))
        assert all_norms(v[0], v[1]) <= lim.v_max, "speed above v_max (no tolerance)"
        assert abs(v[2]) <= lim.w_max


@pytest.mark.parametrize("name", NAMES)
def test_deterministic_and_inputs_not_mutated(name):
    rng = np.random.default_rng(9)
    pose, vel = np.array([3.0, 2.2, 0.4]), np.array([1.0, -0.2, 0.3])
    path = Path(np.array([[0.0, 2.0], [10.0, 2.0], [10.0, 9.0]]))
    obs = Obstacles(points=np.array([[6.0, 2.1], [6.0, 3.1]]),
                    agents=np.c_[rng.uniform(4, 9, (3, 2)), rng.uniform(-1, 1, (3, 2)), np.full(3, 0.35), [0, 1, 0]])
    snap = (pose.copy(), vel.copy(), path.points.copy(), obs.points.copy(), obs.agents.copy())
    outs = [make(name, seed=s).compute_velocity(pose, vel, path, obs) for s in (0, 0, 1, 12345)]
    outs.append(make(name).compute_velocity(list(pose), list(vel), path, obs))
    for o in outs[1:]:
        assert o == outs[0], "result depends on instance / seed / call"
    same = make(name)
    assert same.compute_velocity(pose, vel, path, obs) == same.compute_velocity(pose, vel, path, obs)
    for a, b in zip(snap, (pose, vel, path.points, obs.points, obs.agents)):
        np.testing.assert_array_equal(a, b)
    cl = [closed_loop(make(name), STRAIGHT, (0.0, 2.0), Obstacles(points=[[9.0, 2.2]]), steps=40)[0] for _ in range(2)]
    np.testing.assert_array_equal(cl[0], cl[1])


# ---------------------------------------------------------------------------------------------------------------------
# DWA specifics
# ---------------------------------------------------------------------------------------------------------------------
def _sign_changes(x, thr=0.05):
    s = np.sign(x[np.abs(x) > thr])
    return int(np.sum(s[1:] != s[:-1]))


@pytest.mark.parametrize("y0", [2.5, 2.2, 2.9])
def test_dwa_does_not_oscillate_in_a_narrow_gap(y0):
    # wall x = 10 with a two-cell gap (free cells y = 2, 3): centre range 1.85 .. 3.15, i.e. 1.3 wide
    wall = np.array([[10.0, y] for y in list(range(-6, 2)) + list(range(4, 12))])
    poses, vels = closed_loop(make("dwa"), np.array([[0.0, 2.5], [20.0, 2.5]]), (0.0, y0), Obstacles(points=wall), steps=70)
    assert np.linalg.norm(wall[:, None, :] - poses[None, :, :2], axis=2).min() >= SAFE_POINT
    assert np.linalg.norm(poses[-1, :2] - [20.0, 2.5]) < 0.15, "did not get through the gap"
    assert _sign_changes(vels[:, 1]) <= 2, f"vy changes sign {_sign_changes(vels[:, 1])} times"
    assert _sign_changes(vels[:, 2], 0.2) <= 4, "yaw rate flips back and forth"


def test_dwa_brakes_when_every_rollout_collides():
    """Eight agents converge on the robot from all sides: no candidate is collision free, so DWA brakes inside its window."""
    p = make("dwa")
    ang = np.linspace(0.0, 2.0 * np.pi, 8, endpoint=False)
    agents = np.c_[5.0 + 3.0 * np.cos(ang), 5.0 + 3.0 * np.sin(ang), -3.0 * np.cos(ang), -3.0 * np.sin(ang),
                   np.full(8, LIM.radius), np.zeros(8)]
    vel = np.array([3.0, 0.0, 0.0])
    v = np.array(p.compute_velocity((5.0, 5.0, 0.0), vel, Path([[5.0, 5.0], [15.0, 5.0]]), Obstacles(agents=agents)))
    assert p.last_info["braking"] and p.last_info["feasible"] == 0
    assert np.hypot(*(v[:2] - vel[:2])) <= LIM.a_max * DT + 1e-9              # inside the dynamic window
    assert np.hypot(*v[:2]) < np.hypot(*vel[:2])                               # slower than before
    # from a speed the window can bring to zero in one step the command is exactly zero
    v0 = p.compute_velocity((5.0, 5.0, 0.0), (1.5, 0.0, 0.0), Path([[5.0, 5.0], [15.0, 5.0]]), Obstacles(agents=agents))
    assert v0[:2] == (0.0, 0.0)


def test_dwa_command_is_inside_the_dynamic_window():
    p = make("dwa")
    rng = np.random.default_rng(2)
    for _ in range(25):
        vel = np.array([*rng.uniform(-3, 3, 2), rng.uniform(-2, 2)])
        obs = Obstacles(points=rng.uniform(0, 10, (6, 2)))
        v = np.array(p.compute_velocity((5.0, 5.0, 0.5), vel, Path([[0.0, 0.0], [12.0, 9.0]]), obs))
        assert np.hypot(*(v[:2] - vel[:2])) <= LIM.a_max * DT + 1e-6
        assert abs(v[2] - vel[2]) <= LIM.alpha_max * DT + 1e-6


def test_dwa_rejects_colliding_moving_agent_rollouts():
    """An agent driving straight at the robot: the chosen command must not lead into it within the horizon."""
    p = make("dwa")
    agent = [[8.0, 2.0, -3.0, 0.0, LIM.radius, 0.0]]
    v = np.array(p.compute_velocity((2.0, 2.0, 0.0), (3.0, 0.0, 0.0), Path(STRAIGHT), Obstacles(agents=agent)))
    for t in np.arange(1, 5) * 0.25:
        rel = (np.array([2.0, 2.0]) + v[:2] * t) - (np.array(agent[0][:2]) + np.array(agent[0][2:4]) * t)
        assert np.linalg.norm(rel) >= SAFE_AGENT - 1e-9


# ---------------------------------------------------------------------------------------------------------------------
# TEB specifics
# ---------------------------------------------------------------------------------------------------------------------
TEB_SCENES = {
    "rest_free": (Path(STRAIGHT), (0.0, 2.0, 0.0), (0.0, 0.0, 0.0), Obstacles()),
    "point_ahead": (Path(STRAIGHT), (6.0, 2.0, 0.0), (2.0, 0.0, 0.0), Obstacles(points=[[8.0, 2.0]])),
    "corridor_agent": (Path(np.array([[0.0, 2.0], [24.0, 2.0]])), (6.0, 2.0, 0.0), (2.0, 0.0, 0.0),
                       Obstacles(points=corridor_walls(), agents=[[10.0, 2.0, 0.0, 0.0, 0.35, 1.0]])),
    "moving_agent": (Path(STRAIGHT), (4.0, 2.0, 0.0), (3.0, 0.0, 0.0), Obstacles(agents=[[9.0, 2.3, -2.0, 0.0, 0.35, 0.0]])),
    "near_goal": (Path(STRAIGHT), (18.5, 2.3, 0.0), (3.0, 0.0, 0.0), Obstacles()),
    "corner": (Path(np.array([[0.0, 0.0], [6.0, 0.0], [6.0, 8.0]])), (4.0, 0.0, 0.0), (3.0, 0.0, 0.0), Obstacles()),
    "reversing": (Path(STRAIGHT), (5.0, 2.0, 0.0), (-2.0, 0.0, 0.0), Obstacles()),
}
# the seeded band of a free start (acceleration-limited forward pass) is already close to what the optimiser reaches
SEED_ALREADY_GOOD = {"near_goal", "rest_free"}


@pytest.mark.parametrize("scene", sorted(TEB_SCENES))
def test_teb_band_cost_decreases(scene):
    path, pose, vel, obs = TEB_SCENES[scene]
    p = make("teb")
    p.compute_velocity(pose, vel, path, obs)
    info = p.last_info
    trace = np.asarray(info["cost_trace"])
    assert len(trace) >= 2 and info["iterations"] >= 1
    assert np.all(np.diff(trace) <= 1e-9), "cost went up during the optimisation"
    assert info["cost_final"] < info["cost_initial"], "no decrease at all"
    if scene in SEED_ALREADY_GOOD:
        # nothing much to gain, but the seed must really be that good (a jump to full speed from rest costs several times more)
        assert info["cost_final"] > 0.9 * info["cost_initial"] and info["cost_initial"] < 2.0
    else:                                       # everything else must gain clearly
        assert info["cost_final"] < 0.98 * info["cost_initial"], f"only {trace[0]:.4f} -> {trace[-1]:.4f}"
    assert info["cost_initial"] == trace[0] and info["cost_final"] == trace[-1]


def test_teb_band_structure_and_kinematic_terms():
    p = make("teb")
    p.compute_velocity((0.0, 2.0, 0.0), (0.0, 0.0, 0.0), Path(STRAIGHT), Obstacles())
    band, times = p.last_info["band"], p.last_info["times"]
    assert 8 <= len(band) <= 12 and len(times) == len(band) - 1
    assert np.all(times > 0) and np.all(np.isfinite(band))
    assert band[0].tolist() == [0.0, 2.0]                                  # the band starts at the robot
    speeds = np.linalg.norm(np.diff(band, axis=0), axis=1) / times
    assert speeds.max() <= LIM.v_max * 1.05
    # a start from rest cannot command more than the acceleration limit allows (soft term: small tolerance)
    v0 = p.compute_velocity((0.0, 2.0, 0.0), (0.0, 0.0, 0.0), Path(STRAIGHT), Obstacles())
    assert np.hypot(v0[0], v0[1]) <= LIM.a_max * DT * 1.3
    with pytest.raises(ValueError):
        make("teb", n_poses=2)
    for n in (8, 12):
        q = make("teb", n_poses=n)
        q.compute_velocity((0.0, 2.0, 0.0), (0.0, 0.0, 0.0), Path(STRAIGHT), Obstacles())
        assert len(q.last_info["band"]) == n


def test_teb_pins_the_band_to_the_goal_when_it_reaches_it():
    p = make("teb")
    p.compute_velocity((17.0, 2.0, 0.0), (2.0, 0.0, 0.0), Path(STRAIGHT), Obstacles())
    band = p.last_info["band"]
    assert band[-1].tolist() == [20.0, 2.0] and band[0].tolist() == [17.0, 2.0]


def test_teb_analytic_gradient_matches_finite_differences():
    p = make("teb")
    pose, vel = np.array([0.3, 0.2, 0.0]), np.array([2.0, 0.5, 0.0])
    obs = Obstacles(points=[[2.0, 0.2], [3.0, -0.5]])            # static obstacles only: the agent-time coupling is not differentiated
    for pts in (np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0]]), np.array([[0.0, 0.0], [3.0, 0.0]])):   # open and pinned band
        band, z0, _ = p._build(pose, vel, pts, obs)
        rng = np.random.default_rng(1)
        z = z0 + rng.normal(0.0, 0.05, z0.shape)
        _, g = p._cost_grad(z, band)
        num = np.zeros_like(z)
        for i in range(len(z)):
            e = np.zeros_like(z)
            e[i] = 1e-6
            num[i] = (p._cost_grad(z + e, band)[0] - p._cost_grad(z - e, band)[0]) / 2e-6
        n = band.n
        free = np.ones(len(z), bool)
        free[:2] = False                                          # the first pose is fixed (zero gradient by construction)
        if band.pin_end:
            free[2 * (n - 1):2 * n] = False
        assert np.abs(num - g)[free].max() < 1e-4 * max(1.0, np.abs(g).max())
        assert np.all(g[~free & (np.arange(len(z)) < 2 * n)] == 0.0)


# ---------------------------------------------------------------------------------------------------------------------
# APF specifics: local-minimum escape and head-on standoffs
# ---------------------------------------------------------------------------------------------------------------------
def head_on_standoff(name, seed, steps=200, length=20.0, jitter=0.15, width=3):
    """Two robots swap ends of a corridor of the given width. Returns ``(resolved, steps_used, min_separation)``."""
    rng = np.random.default_rng(seed)
    mid = 0.5 * (width + 1)
    pa = np.array([rng.uniform(-jitter, jitter), mid + rng.uniform(-jitter, jitter), 0.0])
    pb = np.array([length + rng.uniform(-jitter, jitter), mid + rng.uniform(-jitter, jitter), np.pi])
    ga, gb = np.array([length, mid]), np.array([0.0, mid])
    plan_a, plan_b = make(name), make(name)
    path_a, path_b = Path([pa[:2], ga]), Path([pb[:2], gb])
    walls = corridor_walls(-2, int(length) + 12, width)
    va, vb = np.zeros(3), np.zeros(3)
    sep = np.inf
    for k in range(steps):
        obs_a = Obstacles(points=walls, agents=[[pb[0], pb[1], vb[0], vb[1], LIM.radius, 0.0]])
        obs_b = Obstacles(points=walls, agents=[[pa[0], pa[1], va[0], va[1], LIM.radius, 0.0]])
        na = np.asarray(plan_a.compute_velocity(pa, va, path_a, obs_a))
        nb = np.asarray(plan_b.compute_velocity(pb, vb, path_b, obs_b))
        pa, pb, va, vb = pa + DT * na, pb + DT * nb, na, nb
        sep = min(sep, float(np.linalg.norm(pa[:2] - pb[:2])))
        if np.linalg.norm(pa[:2] - ga) < 0.2 and np.linalg.norm(pb[:2] - gb) < 0.2:
            return True, k + 1, sep
    return False, steps, sep


def test_apf_head_on_corridor_standoffs_resolve(record_property):
    """Two APF robots swap ends of a width-3 corridor, 20 jittered starts; DWA in the identical setup for comparison."""
    results = {}
    for name in ("apf", "dwa"):
        runs = [head_on_standoff(name, s) for s in range(20)]
        resolved = sum(r[0] for r in runs)
        clean = sum(r[0] and r[2] >= SAFE_AGENT for r in runs)
        results[name] = (resolved, clean, min(r[2] for r in runs), float(np.mean([r[1] for r in runs])))
        record_property(f"{name}_resolved_of_20", resolved)
        record_property(f"{name}_resolved_without_overlap_of_20", clean)
        record_property(f"{name}_min_separation", round(results[name][2], 3))
    print("\nhead-on corridor standoff (20 seeds): " + "; ".join(
        f"{n}: resolved {r[0]}/20, without overlap {r[1]}/20, min separation {r[2]:.2f}, mean steps {r[3]:.1f}"
        for n, r in results.items()))
    apf_resolved, apf_clean = results["apf"][:2]
    assert apf_resolved / 20 >= 0.9, f"APF resolved only {apf_resolved}/20 standoffs"
    assert apf_clean / 20 >= 0.9, f"APF resolved {apf_resolved}/20 but only {apf_clean}/20 without body overlap"
    assert results["dwa"][0] / 20 >= 0.9, f"DWA resolved only {results['dwa'][0]}/20 standoffs"


def test_apf_symmetric_standoff_without_jitter_still_resolves():
    for name in ("apf", "dwa"):
        ok, _, sep = head_on_standoff(name, 0, jitter=0.0)
        assert ok and sep >= SAFE_AGENT, f"{name}: exactly symmetric head-on standoff not resolved cleanly"


@pytest.mark.parametrize("dy,sign", [(0.15, 1.0), (-0.15, -1.0)])
def test_apf_escape_is_stable_and_takes_the_side_the_robot_is_on(dy, sign):
    """Static robot on the path, robot starts slightly to one side: it keeps to that side for the whole passage."""
    p = make("apf")
    agent = [10.0, 2.0, 0.0, 0.0, LIM.radius, 1.0]
    obs = Obstacles(points=corridor_walls(), agents=[agent])
    poses, _ = closed_loop(p, np.array([[0.0, 2.0 + dy], [24.0, 2.0 + dy]]), (0.0, 2.0 + dy), obs, steps=110)
    near = np.abs(poses[:, 0] - 10.0) < 1.0
    assert np.all(sign * (poses[near, 1] - 2.0) > 0.0), "switched sides while passing the obstacle"
    assert np.linalg.norm(poses[-1, :2] - [24.0, 2.0 + dy]) < 0.2


def test_apf_uses_the_tangential_escape_only_when_blocked():
    p = make("apf")
    agent = [10.0, 2.0, 0.0, 0.0, LIM.radius, 1.0]
    escape = []

    def obs_fn(k, pose, vel):
        return Obstacles(points=corridor_walls(), agents=[agent])

    pose, vel = np.array([0.0, 2.0, 0.0]), np.zeros(3)
    path = Path(np.array([[0.0, 2.0], [24.0, 2.0]]))
    for k in range(60):
        v = np.array(p.compute_velocity(pose, vel, path, obs_fn(k, pose, vel)))
        escape.append((pose[0], p.last_info["escape"], float(np.linalg.norm(p.last_info["f_tan"]))))
        pose, vel = pose + DT * v, v
    e = np.array(escape)
    assert e[e[:, 0] < 4.0, 1].max() == 0.0, "escape active far from any obstacle"
    assert e[:, 1].max() > 0.5 and e[:, 2].max() > 1.0, "escape never engaged in front of the blocking robot"
    assert e[e[:, 0] > 15.0, 1].max() == 0.0, "escape still active after the obstacle was passed"


def test_apf_repulsion_grows_towards_the_obstacle_and_stays_finite():
    p = make("apf")
    mags = []
    for gap in (1.2, 0.6, 0.3, 0.1, 0.0, -0.1):                   # surface gap to a static point 1.0 cells off the path axis
        pose = (5.0, 2.0 + SAFE_POINT + gap, 0.0)
        p.compute_velocity(pose, (0.0, 0.0, 0.0), Path(STRAIGHT), Obstacles(points=[[5.0, 2.0]]))
        f = p.last_info["f_rep"]
        assert np.all(np.isfinite(f)) and f[1] >= 0.0
        mags.append(float(f[1]))
    assert all(b >= a - 1e-12 for a, b in zip(mags, mags[1:])) and mags[-1] > mags[0]


# ---------------------------------------------------------------------------------------------------------------------
# goals next to obstacles: reach the end of the path and stop there (the clearance term must not win near the goal)
# ---------------------------------------------------------------------------------------------------------------------
GOAL_SCENES = {
    "point beside the goal": [[20, 3]],
    "wall along the goal": [[x, 3] for x in range(14, 25)],
    "point diagonally behind": [[21, 3]],
    "wall behind the goal": [[22, y] for y in range(5)],
    "pocket of three": [[21, 2], [20, 1], [20, 3]],
    "point right behind": [[21, 2]],
    "both sides": [[20, 3], [20, 1]],
    "three around the goal": [[21, 2.5], [22, 2], [20, 3.5]],
}


def path_dist(pt, poly=STRAIGHT):
    return float(seg_distance(np.asarray(pt, dtype=float)[None, :], poly)[0])


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("scene", sorted(GOAL_SCENES))
def test_reaches_and_stops_at_a_goal_next_to_an_obstacle(name, scene):
    pts = np.array(GOAL_SCENES[scene], dtype=float)
    poses, vels = closed_loop(make(name), STRAIGHT, (0.0, 2.0), Obstacles(points=pts), steps=120)
    d = np.linalg.norm(poses[:, :2] - STRAIGHT[-1], axis=1)
    assert d[-1] < 0.1, f"stops {d[-1]:.2f} cells short of the goal"
    assert np.abs(vels[-10:]).max() < 1e-9, "not standing still at the end"
    assert np.linalg.norm(pts[:, None, :] - poses[None, :, :2], axis=2).min() >= SAFE_POINT


@pytest.mark.parametrize("name,n_draws", [("dwa", 25), ("apf", 25), ("teb", 8)])
def test_reaches_and_stops_at_a_goal_in_random_clutter(name, n_draws):
    """Up to three obstacles 1.0 .. 2.4 cells from the goal (never closer than 1.0 to the path), in front of it, beside
    it or behind it: the goal always stays reachable with a clearance of at least 0.15 cells."""
    rng = np.random.default_rng(5)
    goal = STRAIGHT[-1]
    for i in range(n_draws):
        obs = []
        while len(obs) < int(rng.integers(1, 4)):
            ang, r = rng.uniform(0.0, 2.0 * np.pi), rng.uniform(1.0, 2.4)
            q = np.round((goal + r * np.array([np.cos(ang), np.sin(ang)])) * 2.0) / 2.0
            if path_dist(q) >= 1.0 - 1e-9:
                obs.append(q)
        obs = np.array(obs)
        poses, vels = closed_loop(make(name), STRAIGHT, (0.0, 2.0), Obstacles(points=obs), steps=100)
        d = np.linalg.norm(poses[-1, :2] - goal)
        assert d < 0.1 and np.abs(vels[-10:]).max() < 1e-9, f"draw {i}, obstacles {obs.tolist()}: ends {d:.2f} from the goal"
        assert np.linalg.norm(obs[:, None, :] - poses[None, :, :2], axis=2).min() >= SAFE_POINT, f"draw {i}: touches an obstacle"


# ---------------------------------------------------------------------------------------------------------------------
# weak brakes (v_max / a_max of a couple of seconds): still admissible, and TEB still gets going
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("a_max", [1.0, 1.5, 2.0, 3.0])
def test_point_obstacle_on_the_path_with_weak_brakes(name, a_max):
    lim = RobotLimits(a_max=a_max)                                     # v_max stays 4 cells/s
    point = np.array([10.0, 2.0])
    poses, _ = closed_loop(make(name, limits=lim), STRAIGHT, (0.0, 2.0), Obstacles(points=[point]), steps=320)
    assert min_dist(poses[:, :2], point) >= SAFE_POINT, f"drives into the point (closest {min_dist(poses[:, :2], point):.2f})"
    if name == "teb":       # the closing-speed governor brakes early enough to keep its 0.1 cell gap (the guard alone: touching)
        assert min_dist(poses[:, :2], point) >= SAFE_POINT + 0.15
    if name == "dwa" and a_max < 1.5:
        # with v_max / a_max of 4 s a one-step DWA cannot start steering early enough; it must at least stop in front
        assert poses[:, 0].max() < point[0] - SAFE_POINT
    else:
        assert np.linalg.norm(poses[-1, :2] - STRAIGHT[-1]) < 0.15, "did not get past the point"


@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("a_max", [1.0, 1.5, 2.0])
def test_free_space_with_weak_brakes_reaches_the_goal(name, a_max):
    lim = RobotLimits(a_max=a_max)
    poses, vels = closed_loop(make(name, limits=lim), STRAIGHT, (0.0, 2.0), steps=160)
    assert np.all(np.diff(poses[:12, 0]) > 0.0), "does not move forward from rest"
    assert np.linalg.norm(poses[-1, :2] - STRAIGHT[-1]) < 0.1 and np.abs(vels[-10:]).max() < 1e-9
    # the command follows the acceleration limit (up to what the soft terms of TEB allow) until the final stop at the goal,
    # which snaps to zero within 0.05 cells of it
    en_route = np.linalg.norm(poses[1:-1, :2] - STRAIGHT[-1], axis=1) > 0.3
    assert np.linalg.norm(np.diff(vels[:, :2], axis=0), axis=1)[en_route[:len(vels) - 1]].max() / DT <= 1.6 * a_max


def test_teb_starts_towards_the_goal_from_rest_with_weak_brakes():
    """Regression: with v_max / a_max >= 2 s the band used to fold back (pose 1 behind pose 0)."""
    for a_max in (1.5, 1.0):
        p = make("teb", limits=RobotLimits(a_max=a_max))
        v = p.compute_velocity((0.0, 2.0, 0.0), (0.0, 0.0, 0.0), Path(STRAIGHT), Obstacles())
        assert v[0] > 0.5 * a_max * DT and abs(v[1]) < 1e-6 and abs(v[2]) < 1e-6, f"a_max {a_max}: {v}"
        assert np.all(np.diff(p.last_info["band"][:, 0]) > 0.0), "band is not monotone along the path"


# ---------------------------------------------------------------------------------------------------------------------
# real global paths in random obstacle fields
# ---------------------------------------------------------------------------------------------------------------------
def astar_field(density, seed, size=30):
    """Random blocked-cell field with a 4-connected A* path between two free cells more than 20 cells apart.
    Returns ``(path, blocked_xy, start_xy)`` or ``None`` when the drawn cells are not connected."""
    rng = np.random.default_rng(seed)
    free = rng.random((size, size)) > density
    cells = np.argwhere(free)
    for _ in range(50):
        a, b = cells[rng.integers(len(cells))], cells[rng.integers(len(cells))]
        if np.abs(a - b).sum() > 20:
            break
    path = get_global_planner("astar", connectivity=4).plan((a[1], a[0]), (b[1], b[0]), Costmap.from_grid(free))
    if not path.success:
        return None
    return path, np.argwhere(~free)[:, ::-1].astype(float), np.array([a[1], a[0]], dtype=float)


def run_field(name, path, blocked, start, steps=400, sense=6.0):
    """Closed loop with the blocked cells within ``sense`` cells visible; stops early once the robot rests for 3 steps."""
    planner = make(name)
    pose, vel, rest, closest = np.array([start[0], start[1], 0.0]), np.zeros(3), 0, np.inf
    for k in range(steps):
        seen = blocked[np.linalg.norm(blocked - pose[:2], axis=1) <= sense]
        v = np.asarray(planner.compute_velocity(pose, vel, path, Obstacles(points=seen)), dtype=float)
        rest = rest + 1 if (np.abs(v).max() == 0.0 and np.abs(vel).max() == 0.0) else 0
        pose = pose + DT * v
        pose[2] = wrap_angle(pose[2])
        vel = v
        closest = min(closest, float(np.linalg.norm(blocked - pose[:2], axis=1).min()))
        if rest >= 3:
            break
    return float(np.linalg.norm(pose[:2] - path.points[-1])), closest, k + 1


# measured over seeds 0..29 (0..7 for TEB): APF and TEB arrive in every run of both densities, DWA misses one run at 15 %.
# Over seeds 100..299 DWA fails 0 / 6 / 22 % of the runs at 5 / 15 / 25 % blocked cells, APF 0 / 0 / 3 %; TEB 0 / 0 % (100 seeds).
@pytest.mark.parametrize("name,n_seeds,min_ok", [("dwa", 30, {0.05: 29, 0.15: 27}), ("apf", 30, {0.05: 30, 0.15: 29}),
                                                 ("teb", 8, {0.05: 8, 0.15: 7})])
@pytest.mark.parametrize("density", [0.05, 0.15])
def test_arrives_on_astar_paths_in_random_obstacle_fields(name, n_seeds, min_ok, density, record_property):
    ok, worst_steps, closest, failed = 0, 0, np.inf, []
    for seed in range(n_seeds):
        case = astar_field(density, seed)
        if case is None:
            continue
        d, close, steps = run_field(name, *case)
        closest = min(closest, close)
        if d <= 0.15:
            ok, worst_steps = ok + 1, max(worst_steps, steps)
        else:
            failed.append((seed, round(d, 2)))
    record_property("arrived", ok)
    print(f"\n{name} {density:.0%} blocked: arrived {ok}, failed {failed}, closest approach {closest:.3f}, slowest {worst_steps} steps")
    assert closest >= SAFE_POINT, f"a blocked cell was touched (closest {closest:.3f})"
    assert ok >= min_ok[density], f"arrived in {ok} runs, failed (seed, distance to goal): {failed}"
    assert worst_steps <= 160, "arrives, but only after a very long time"


# ---------------------------------------------------------------------------------------------------------------------
# doors, corners, input handling
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name", NAMES)
@pytest.mark.parametrize("free_rows", [[2], [2, 3]])
def test_passes_a_door_in_a_wall(name, free_rows):
    """Wall across x = 10 with a door of one or two cells (one cell leaves 0.15 cells to each side of the body)."""
    wall = np.array([[10.0, y] for y in range(-6, 12) if y not in free_rows])
    poses, vels = closed_loop(make(name), STRAIGHT, (0.0, 2.0), Obstacles(points=wall), steps=90)
    assert np.linalg.norm(wall[:, None, :] - poses[None, :, :2], axis=2).min() >= SAFE_POINT
    assert np.linalg.norm(poses[-1, :2] - STRAIGHT[-1]) < 0.1 and np.abs(vels[-10:]).max() < 1e-9


def test_teb_holds_in_front_of_a_closed_door_only():
    walls = np.concatenate([corridor_walls(), np.array([[12.0, y] for y in range(0, 5)], dtype=float)])
    path = Path(np.array([[0.0, 2.0], [24.0, 2.0]]))
    p = make("teb")
    assert p.compute_velocity((10.6, 2.0, 0.0), (0.0, 0.0, 0.0), path, Obstacles(points=walls)) == (0.0, 0.0, 0.0)
    assert p.last_info["blocked"], "a band through the door was not recognised as blocked"
    # the same wall with the door open (one cell free) is not a reason to stop, nor is a single point beside the path
    open_wall = walls[~((walls[:, 0] == 12.0) & (walls[:, 1] == 2.0))]
    v = p.compute_velocity((10.6, 2.0, 0.0), (0.0, 0.0, 0.0), path, Obstacles(points=open_wall))
    assert not p.last_info["blocked"] and v[0] > 0.5
    v = p.compute_velocity((5.0, 2.0, 0.0), (2.0, 0.0, 0.0), path, Obstacles(points=[[7.0, 3.0]]))
    assert not p.last_info["blocked"] and v[0] > 0.5


@pytest.mark.parametrize("name", NAMES)
def test_takes_the_corners_of_a_one_cell_corridor(name):
    """A staircase path in a corridor one cell wide (0.15 cells of room to each wall): the corners are where TEB used to fold
    its band through the walls and the others used to cut into them."""
    cells = [(0, 0), (1, 0), (2, 0), (3, 0), (3, 1), (3, 2), (4, 2), (5, 2), (5, 3), (5, 4), (6, 4), (7, 4)]
    path = np.array(cells, dtype=float)
    free = set(cells)
    walls = np.array([(x, y) for x in range(-2, 10) for y in range(-2, 7) if (x, y) not in free], dtype=float)
    poses, vels = closed_loop(make(name), path, (0.0, 0.0), Obstacles(points=walls), steps=110)
    assert np.linalg.norm(walls[:, None, :] - poses[None, :, :2], axis=2).min() >= SAFE_POINT
    assert np.linalg.norm(poses[-1, :2] - path[-1]) < 0.1 and np.abs(vels[-10:]).max() < 1e-9


@pytest.mark.parametrize("name", NAMES)
def test_non_finite_or_missing_inputs(name):
    p = make(name)
    path = Path(STRAIGHT)
    nan, inf = float("nan"), float("inf")
    garbled = [Obstacles(agents=[[5.0, 2.0, nan, 0.0, 0.35, 0.0]]), Obstacles(agents=[[5.0, 2.0, 0.0, 0.0, nan, 0.0]]),
               Obstacles(points=[[nan, 2.0]]), Obstacles(points=[[inf, 2.0]]), Obstacles(agents=[[5.0, inf, 0.0, 0.0, 0.35, 1.0]])]
    for obs in garbled:      # a garbled sensor reading must not pass for free space: hold position
        assert p.compute_velocity((3.0, 2.0, 0.0), (0.0, 0.0, 0.0), path, obs) == (0.0, 0.0, 0.0)
    assert p.compute_velocity((nan, 2.0, 0.0), (0.0, 0.0, 0.0), path, Obstacles()) == (0.0, 0.0, 0.0)
    assert p.compute_velocity((3.0, 2.0, 0.0), (0.0, inf, 0.0), path, Obstacles()) == (0.0, 0.0, 0.0)
    assert p.compute_velocity((3.0, 2.0, 0.0), (0.0, 0.0, 0.0), path, None) == \
        p.compute_velocity((3.0, 2.0, 0.0), (0.0, 0.0, 0.0), path, Obstacles())           # None: nothing in sight
    with pytest.raises(ValueError):
        p.compute_velocity((3.0, 2.0), (0.0, 0.0, 0.0), path, Obstacles())
    with pytest.raises(ValueError):
        p.compute_velocity((3.0, 2.0, 0.0), (0.0, 0.0), path, Obstacles())


@pytest.mark.parametrize("name", NAMES)
def test_rejects_settings_the_planners_divide_by(name):
    for dt in (0.0, -0.25, float("nan")):
        with pytest.raises(ValueError):
            make(name, dt=dt)
    for lim in (RobotLimits(a_max=0.0), RobotLimits(v_max=0.0), RobotLimits(a_max=-1.0)):
        with pytest.raises(ValueError):
            make(name, limits=lim)


@pytest.mark.parametrize("name", NAMES)
def test_speed_never_exceeds_v_max_by_a_rounding_error(name):
    lim = RobotLimits(v_max=1.5)
    p = make(name, limits=lim)
    rng = np.random.default_rng(1)
    for _ in range(100):
        pose = np.array([*rng.uniform(0, 10, 2), rng.uniform(-3, 3)])
        vel = np.array([*rng.uniform(-3, 3, 2), 0.0])
        path = Path(pose[:2] + np.cumsum(rng.uniform(-5, 5, (3, 2)), axis=0))
        v = p.compute_velocity(pose, vel, path, Obstacles(points=pose[:2] + rng.uniform(-4, 4, (5, 2))))
        assert all_norms(v[0], v[1]) <= 1.5
    for _ in range(2000):       # the shared clamp itself, on vectors of every length
        x, y = rng.uniform(-9, 9, 2)
        assert all_norms(*limit_twist(x, y, 0.0, lim)[:2]) <= 1.5


# ---------------------------------------------------------------------------------------------------------------------
# what the scoring terms and settings are for (each of these pins a documented behaviour)
# ---------------------------------------------------------------------------------------------------------------------
def test_dwa_clearance_term_keeps_its_distance():
    """A point 1.2 cells beside the path is passed with room to spare (the hard margin alone would allow 0.88)."""
    obs = Obstacles(points=[[10.0, 3.2]])
    poses, _ = closed_loop(make("dwa"), STRAIGHT, (0.0, 2.0), obs, steps=90)
    assert min_dist(poses[:, :2], (10.0, 3.2)) >= 1.7
    assert np.abs(poses[:, 1] - 2.0).max() >= 0.4, "does not lean away from the obstacle"
    assert np.linalg.norm(poses[-1, :2] - STRAIGHT[-1]) < 0.1


def test_dwa_speed_term_cruises_and_tapers():
    poses, vels = closed_loop(make("dwa"), STRAIGHT, (0.0, 2.0), steps=40)
    speed = np.linalg.norm(vels[:, :2], axis=1)
    assert np.all(speed[2:12] > 0.98 * LIM.v_max), "does not cruise at v_max"
    k = int(np.argmax(np.linalg.norm(poses[:, :2] - STRAIGHT[-1], axis=1) < 0.1))
    assert 0 < k <= 22, f"arrives only after {k} steps"
    assert np.all(np.diff(speed[k - 6:k]) <= 1e-9), "does not taper monotonically towards the goal"


def test_dwa_lookahead_keeps_it_near_the_path_at_a_corner():
    poses, _ = closed_loop(make("dwa"), L_SHAPE, (0.0, 0.0), steps=70)
    assert seg_distance(poses[:, :2], L_SHAPE).max() < 0.95, "cuts the corner"


def test_dwa_yaw_command_stays_inside_the_yaw_window():
    lim = RobotLimits(alpha_max=2.0)                                  # window 0.5 rad/s per step
    poses, vels = closed_loop(make("dwa", limits=lim), STRAIGHT, (0.0, 2.0), steps=20, theta0=2.5)
    steps = np.abs(np.diff(np.concatenate([[0.0], vels[:, 2]])))
    assert steps.max() <= lim.alpha_max * DT + 1e-9 and np.abs(vels[:, 2]).max() > 1.0
    assert abs(wrap_angle(poses[-1, 2])) < 0.5, "never turns to the direction of travel"


def test_dwa_moving_agents_get_the_wider_margin():
    """Clearance of a straight rollout beside an agent that keeps 0.9 cells of centre distance."""
    p = make("dwa")
    xy, cand = np.array([5.0, 2.0]), np.array([[1.0, 0.0]])
    moving = p._clearance(xy, cand, Obstacles(agents=[[5.0, 2.9, 1.0, 0.0, 0.35, 0.0]]))[0][0]     # keeps 0.9 all along
    fixed = p._clearance(xy, cand, Obstacles(agents=[[6.0, 2.9, 1.0, 0.0, 0.35, 1.0]]))[0][0]   # velocity of a static robot: ignored
    assert fixed == pytest.approx(0.9 - 2.0 * LIM.radius)
    assert moving == pytest.approx(0.9 - 2.0 * LIM.radius - (p.agent_margin - p.safety_margin))
    assert moving < 0.0 < fixed, "a 0.9 cell pass of a moving robot is not accepted, of a static one it is"


def test_dwa_stops_with_weak_brakes_in_front_of_a_wall():
    """Admissibility: the braking stretch behind the horizon is checked as well, so a robot that cannot stop in one second
    never runs into a wall it could only see coming with the stopping distance."""
    lim = RobotLimits(a_max=1.0)
    wall = np.array([[8.0, y] for y in range(-8, 13)])
    p = make("dwa", limits=lim)
    poses, vels = closed_loop(p, STRAIGHT, (0.0, 2.0), Obstacles(points=wall), steps=200)
    assert np.linalg.norm(wall[:, None, :] - poses[None, :, :2], axis=2).min() >= SAFE_POINT
    assert poses[:, 0].max() < 8.0 - SAFE_POINT
    assert np.abs(vels[-10:, :2]).max() < 1e-9


def test_teb_predicts_moving_agents_with_their_velocity():
    """The band keeps clear of where a crossing robot will be when the band gets there, not of where it is now."""
    p = make("teb")
    for pose, vel, ag in [((4.0, 2.0, 0.0), (3.0, 0.0, 0.0), [9.0, 4.0, 0.0, -2.0, 0.35, 0.0]),
                          ((4.0, 2.0, 0.0), (3.0, 0.0, 0.0), [8.0, 0.5, 0.0, 2.0, 0.35, 0.0]),
                          ((3.0, 2.0, 0.0), (3.0, 0.0, 0.0), [8.0, 3.5, 0.0, -1.5, 0.35, 0.0])]:
        p.compute_velocity(pose, vel, Path(STRAIGHT), Obstacles(agents=[ag]))
        band, times = p.last_info["band"], p.last_info["times"]
        t = np.concatenate([[0.0], np.cumsum(times)])
        agent_at_t = np.array(ag[:2])[None, :] + np.array(ag[2:4])[None, :] * t[:, None]
        assert np.linalg.norm(band - agent_at_t, axis=1).min() >= 0.8, "the band runs into the predicted agent"
        assert np.abs(band[:, 1] - 2.0).max() > 0.25, "the band does not yield at all"


def test_teb_yaw_command_follows_the_commanded_velocity():
    """omega turns towards the direction that is actually commanded (after the governor and the guard), not towards the
    direction the band had asked for."""
    p = make("teb")
    rng = np.random.default_rng(4)
    turned, checked = 0, 0
    for _ in range(60):
        pose = np.array([*rng.uniform(4, 8, 2), rng.uniform(-3, 3)])
        path = Path(np.array([pose[:2], pose[:2] + [8.0, rng.uniform(-1, 1)]]))
        vel = np.array([*rng.uniform(-2, 2, 2), 0.0])
        pts = pose[:2] + rng.uniform(-1.8, 1.8, (int(rng.integers(2, 6)), 2))
        pts = pts[np.linalg.norm(pts - pose[:2], axis=1) > 0.9]
        if len(pts) == 0:
            continue
        v = np.array(p.compute_velocity(pose, vel, path, Obstacles(points=pts)))
        if p.last_info["blocked"]:
            assert np.all(v == 0.0)
            continue
        checked += 1
        assert v[2] == pytest.approx(heading_rate(float(pose[2]), v[:2], p.heading_gain, LIM.w_max), abs=1e-12)
        band, times = p.last_info["band"], p.last_info["times"]
        asked = (band[1] - band[0]) / times[0]
        if np.hypot(*asked) > 1e-9 and np.hypot(*v[:2]) > 1e-9:
            turned += abs(np.arctan2(asked[0] * v[1] - asked[1] * v[0], asked @ v[:2])) > 1e-3
    assert checked >= 40 and turned >= 3, f"only {turned} of {checked} scenes had the governor change the direction"


def test_apf_repulsion_of_a_wall_does_not_grow_with_its_length():
    p = make("apf")
    f = {}
    for n in (1, 3, 9, 41):
        xs = np.arange(5 - n // 2, 5 - n // 2 + n, dtype=float)
        wall = np.stack([xs, np.full_like(xs, 3.0)], axis=1)
        p.compute_velocity((5.0, 3.0 - SAFE_POINT - 0.3, 0.0), (0.0, 0.0, 0.0), Path(STRAIGHT), Obstacles(points=wall))
        f[n] = float(np.linalg.norm(p.last_info["f_rep"]))
    assert f[41] == pytest.approx(f[9], rel=1e-6) and f[9] == pytest.approx(f[3], rel=1e-6)
    assert f[1] < f[3] < 2.0 * f[1], "a wall pushes about like three nearest points, not like all of its points"


def test_apf_influence_range_widens_with_the_closing_speed():
    p = make("apf")
    pose = (5.0, 3.0 - SAFE_POINT - 2.0, 0.0)                         # 2.0 cells of gap: outside the static range of 1.5
    push = []
    for v_close in (0.0, 1.0, 2.0, 3.0):
        p.compute_velocity(pose, (0.0, v_close, 0.0), Path(STRAIGHT), Obstacles(points=[[5.0, 3.0]]))
        push.append(float(np.linalg.norm(p.last_info["f_rep"])))
    assert push[0] == 0.0 and push[1] == 0.0 and push[3] > 0.02, f"no push at the closing speed of 3: {push}"
    assert push == sorted(push)


# ---------------------------------------------------------------------------------------------------------------------
# timing evidence
# ---------------------------------------------------------------------------------------------------------------------
# measured on a shared machine: DWA ~1.2 ms, TEB ~5 ms, APF ~0.5 ms; the limits leave a factor of 8 for a busy one
@pytest.mark.parametrize("name,limit_ms", [("dwa", 10.0), ("teb", 40.0), ("apf", 4.0)])
def test_mean_call_time_with_8_agents_and_20_static_points(name, limit_ms, record_property):
    rng = np.random.default_rng(0)
    path = Path(np.array([[0.0, 0.0], [10.0, 0.0], [10.0, 10.0]]))
    pts = rng.uniform(-3.0, 13.0, (20, 2))
    agents = np.c_[rng.uniform(0.0, 10.0, (8, 2)), rng.uniform(-1.0, 1.0, (8, 2)), np.full(8, 0.35), np.zeros(8)]
    obs = Obstacles(points=pts, agents=agents)
    p = make(name)
    for _ in range(3):                                            # warm-up
        p.compute_velocity((1.0, 0.1, 0.0), (1.0, 0.0, 0.0), path, obs)
    n = 30
    t0 = time.perf_counter()
    for i in range(n):
        p.compute_velocity((1.0 + 0.01 * i, 0.1, 0.0), (1.0, 0.0, 0.0), path, obs)
    ms = (time.perf_counter() - t0) / n * 1e3
    record_property("mean_ms_per_call", round(ms, 3))
    print(f"\n{name}: {ms:.2f} ms per call (8 agents, 20 static points)")
    assert ms < limit_ms
