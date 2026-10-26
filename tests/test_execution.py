"""Tests of the kinematic execution backend (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 7, ``sim2d/execution.py``).

The checks use independent numpy re-implementations (brute-force neighbour and static-point search, polyline projection,
swept closest approach) instead of the module's own kernels.

Measured on the crossing scenarios (30x30 open arena, random starts >= 1.5 cells apart and random goals, straight two-point
paths, one micro-step per ``run`` call, 70 micro-steps, see ``crossing_scenario``); "closest" is the smallest swept centre
distance of any pair, contact is 0.70 and the CBF barrier 0.85:
- default stack (ORCA tau 1.5 + CBF + PID kp 4, ki 0), 8 / 16 / 24 / 32 robots x seeds 0..799 = 3200 scenarios: no overlap, no
  ``agent_hits``, no wall hit, no infeasible QP in any robot-step, closest 0.847. The test runs seeds 0..39 of each size plus
  the regression seeds below; the sweep is what the claim rests on, so a failure of the test is a regression, not bad luck.
- the same stack with the PID library gains (kp 5, ki 6), which an earlier version of the backend used and which looked clean
  on seeds 0..15: 21 of 1000 scenarios with 24 robots and 35 of 1000 with 32 overlap (closest 0.325), and the executor reports
  the same pair every decision. The QP is not the cause (22 to 38 infeasible robot-steps in 1000 scenarios). A close pair falls
  into a 2-step limit cycle: the CBF modifies the command, the next step is unmodified (the pair moves apart, so the planner
  no longer avoids it), and the PID integrator, which kept the sign of the previous opposite error while the output was
  saturated (u = +-8), overshoots the flip by more than the command changes (a flip of 0.7 cells/s gives a velocity change of
  1.8), which pushes the pair together again. ``LIMIT_CYCLE_SEEDS`` are the seeds found in 0..299 (8 with 24 and 6 with 32
  robots).
- ORCA alone (filter off), 8 / 16 / 24 / 32 robots x 4 seeds: 0 / 2 / 1 / 3 scenarios overlap (closest 0.551); with the library
  PID gains 14 of these 16 did (closest 0.401).
- commands blind to everything (ORCA with zero neighbour and point budgets) behind the CBF only, 6 / 8 / 10 / 12 / 16 robots
  x 16 seeds: no overlap (closest 1.038 / 1.145 / 1.003 / 0.928 / 0.869), 0 infeasible robot-steps. Without the filter 9 / 14 / 16 /
  15 / 16 of the 16 scenarios overlap. (With the library gains the filter left 1 / 0 / 1 / 2 / 1 scenarios overlapping, which
  was read as the limit of a velocity-level filter behind a lagging plant; it was the limit cycle above.) The guarantee stays scoped
  as in the CBF module: single integrator, discretisation error in the margin, feasible QP; these are measurements.
- antipodal ring exchange (``run_ring``): no contact for 4 to 32 robots; liveness is limited, see the ring tests.
"""
from __future__ import annotations

import math
import warnings

import numba
import numpy as np
import pytest

from controllers.plant import NOMINAL_PLANT, PlanarBody, PlantParams
from planners.types import Costmap, Path, RobotLimits
from planners import get_global_planner
from sim2d.execution import ExecutionConfig, KinematicExecutor
from sim2d.faults import AgentStatus

R = 0.35
CONTACT = 2 * R
LIBRARY_PID = dict(kp=5.0, ki=6.0)      # gains of PIDController itself; the executor default is kp 4, ki 0 (see the docstring)
ACTIVE = AgentStatus.ACTIVE
ACT_FAIL = AgentStatus.ACTUATOR_FAILED
SHUT = AgentStatus.SHUTDOWN
BLIND = dict(max_neighbors=0, max_static=0)     # ORCA that sees nothing: straight commands, the filter is the only guard


@pytest.fixture(autouse=True, scope="module")
def _few_threads():
    """The ORCA / CBF / A* kernels are ``prange`` loops; on a machine shared with other jobs a small pool is much steadier.
    (The thread-independence test below sets other counts itself.)"""
    saved = numba.get_num_threads()
    numba.set_num_threads(min(2, saved))
    yield
    numba.set_num_threads(saved)


# --------------------------------------------------------------------------------------------------- helpers
def open_map(h: int, w: int) -> np.ndarray:
    g = np.zeros((h, w), dtype=np.int8)
    g[0, :] = g[-1, :] = -1
    g[:, 0] = g[:, -1] = -1
    return g


def make(n, gt, cells, **cfg) -> KinematicExecutor:
    ex = KinematicExecutor(ExecutionConfig(**cfg), n, gt)
    ex.reset(np.asarray(cells, dtype=np.int32).reshape(n, 2))
    return ex


def line(*pts) -> Path:
    return Path(points=np.asarray(pts, dtype=float))


def active(n) -> np.ndarray:
    return np.zeros(n, dtype=np.int8)


def swept_matrix(p0, p1) -> np.ndarray:
    """Closest approach of every pair during a step (both move on straight lines from p0 to p1), ``[N, N]`` (inf on the
    diagonal). Written with broadcasting so that the reference is cheap; it shares no code with the module's kernel."""
    r0 = p0[:, None, :] - p0[None, :, :]
    d = (p1[:, None, :] - p1[None, :, :]) - r0
    dd = (d * d).sum(axis=2)
    t = np.where(dd > 1e-18, -(r0 * d).sum(axis=2) / np.maximum(dd, 1e-18), 0.0).clip(0.0, 1.0)
    dist = np.linalg.norm(r0 + t[:, :, None] * d, axis=2)
    np.fill_diagonal(dist, np.inf)
    return dist


def swept_min(p0, p1) -> float:
    """Smallest centre distance of any pair during a step."""
    return float(swept_matrix(p0, p1).min()) if len(p0) > 1 else np.inf


def swept_pairs(p0, p1, dmax=CONTACT) -> set:
    dist = swept_matrix(p0, p1)
    i, j = np.nonzero(np.triu(dist < dmax, k=1))
    return {(int(a), int(b)) for a, b in zip(i, j)}


def polyline_arclength(pts, p) -> float:
    """Arc length of the projection of ``p`` on the polyline (first closest segment)."""
    best, s_best, acc = np.inf, 0.0, 0.0
    for a, b in zip(pts[:-1], pts[1:]):
        e = b - a
        ln = float(np.linalg.norm(e))
        t = float(np.clip(((p - a) @ e) / max(ln * ln, 1e-18), 0.0, 1.0))
        d = float(np.linalg.norm(p - (a + t * e)))
        if d < best - 1e-12:
            best, s_best = d, acc + t * ln
        acc += ln
    return s_best


def polyline_distance(pts, p) -> float:
    best = np.inf
    for a, b in zip(pts[:-1], pts[1:]):
        e = b - a
        t = float(np.clip(((p - a) @ e) / max(float(e @ e), 1e-18), 0.0, 1.0))
        best = min(best, float(np.linalg.norm(p - (a + t * e))))
    return best


def crossing_scenario(n: int, seed: int, size: int = 30):
    """Random starts and random goals in an open arena, every start >= 1.5 cells from the others (h >= 0 for the CBF)."""
    rng = np.random.default_rng(seed)

    def draw():
        pts = []
        while len(pts) < n:
            p = rng.integers(3, size - 3, 2)
            if all(np.hypot(*(p - q)) >= 1.5 for q in pts):
                pts.append(p)
        return np.array(pts, dtype=np.int32)

    return draw(), draw()


def run_crossing(n, seed, steps=70, size=30, **cfg):
    """One micro-step per ``run`` call. Returns ``(closest swept distance, pairs seen by the executor, pairs seen by the
    independent swept check, infeasible-filter count, wall hits)``."""
    starts, goals = crossing_scenario(n, seed, size)
    ex = make(n, open_map(size, size), starts, **cfg)
    paths = [line(s, g) for s, g in zip(starts, goals)]
    closest, exec_pairs, ref_pairs, infeasible, walls = np.inf, set(), set(), 0, 0
    for _ in range(steps):
        p0 = ex.positions
        res = ex.run(paths, 1, active(n))
        p1 = ex.positions
        closest = min(closest, swept_min(p0, p1))
        exec_pairs |= {tuple(int(v) for v in pr) for pr in res.agent_hits.pairs}
        ref_pairs |= swept_pairs(p0, p1)
        infeasible += int((res.safety_feasible_frac < 1.0).sum())
        walls += int(res.wall_hit.sum())
    return closest, exec_pairs, ref_pairs, infeasible, walls


# --------------------------------------------------------------------------------------------------- config / reset
def test_config_defaults_and_kwargs_resolution():
    cfg = ExecutionConfig()
    assert (cfg.global_planner, cfg.local_planner, cfg.safety_filter, cfg.controller) == ("astar", "orca", "cbf", "pid")
    assert cfg.dt == 0.25 and cfg.lookahead == 1.5 and cfg.sensing_radius == 6.0 and cfg.seed == 0
    assert cfg.plant is not None and cfg.plant.gain == (1.0, 1.0, 1.0)      # the true plant is nominal by default
    gt = open_map(8, 8)
    ex = KinematicExecutor(cfg, 2, gt)
    assert ex.local_planner.name == "orca" and ex.local_planner.tau == 1.5    # library default would be 3.0
    assert ex.safety is not None and ex.safety.name == "cbf"
    merged = KinematicExecutor(ExecutionConfig(local_planner_kwargs={"max_neighbors": 3}), 2, gt).local_planner
    assert merged.max_neighbors == 3 and merged.tau == 1.5                     # explicit kwargs merge over the default
    assert KinematicExecutor(ExecutionConfig(safety_filter=None), 2, gt).safety is None
    assert KinematicExecutor(ExecutionConfig(local_planner="dwa"), 2, gt).local_planner.name == "dwa"
    pid = ex.controller                                                        # executor default of the PID gains
    assert pid.name == "pid" and (pid.kp == 4.0).all() and (pid.ki == 0.0).all()
    merged = KinematicExecutor(ExecutionConfig(controller_kwargs={"ki": 2.0}), 2, gt).controller
    assert (merged.kp == 4.0).all() and (merged.ki == 2.0).all()               # explicit kwargs merge over the default
    library = KinematicExecutor(ExecutionConfig(controller_kwargs=LIBRARY_PID), 2, gt).controller
    assert (library.kp == 5.0).all() and (library.ki == 6.0).all()
    assert (KinematicExecutor(ExecutionConfig(controller="lqr"), 2, gt).controller.name == "lqr")      # no default kwargs
    for bad in (dict(dt=0.0), dict(lookahead=-1.0), dict(sensing_radius=float("nan")), dict(tracking_window=0)):
        with pytest.raises(ValueError):
            ExecutionConfig(**bad)
    with pytest.raises(KeyError):
        KinematicExecutor(ExecutionConfig(controller="nope"), 2, gt)
    with pytest.raises(ValueError):
        KinematicExecutor(cfg, 0, gt)


def test_seed_reaches_components():
    gt = open_map(8, 8)
    a = KinematicExecutor(ExecutionConfig(global_planner="rrt", seed=7), 1, gt)
    assert a.global_planner.seed == 7
    assert KinematicExecutor(ExecutionConfig(global_planner="astar", seed=7), 1, gt).global_planner.name == "astar"
    assert KinematicExecutor(ExecutionConfig(controller="gp", seed=3), 1, gt).controller.seed == 3


def test_reset_state_and_guards():
    gt = open_map(10, 12)
    ex = KinematicExecutor(ExecutionConfig(), 3, gt)
    with pytest.raises(RuntimeError):
        ex.run([Path.failure()] * 3, 1)
    cells = np.array([[2, 2], [5, 4], [9, 7]])
    ex.reset(cells)
    np.testing.assert_array_equal(ex.positions, cells.astype(float))
    np.testing.assert_array_equal(ex.cell_positions, cells)
    assert ex.cell_positions.dtype == np.int32 and not ex.twists.any()
    for bad in (np.array([[0, 2], [5, 4], [9, 7]]),          # on the outer wall
                np.array([[2, 2], [5, 4], [12, 7]]),         # outside the map
                np.array([[2, 2], [5, 4]])):                  # wrong shape
        with pytest.raises(ValueError):
            ex.reset(bad)
    with pytest.raises(ValueError):
        ex.run([Path.failure()] * 2, 1)                       # one path per robot
    with pytest.raises(ValueError):
        ex.run([Path.failure()] * 3, 1, status=np.zeros(2))


def test_reset_clears_motion():
    gt = open_map(12, 20)
    ex = make(1, gt, [[2, 5]])
    ex.run([line((2, 5), (15, 5))], 4, active(1))
    assert ex.twists.any() and ex.positions[0, 0] > 3.0
    ex.reset(np.array([[2, 5]]))
    assert not ex.twists.any() and ex.positions[0, 0] == 2.0 and ex.steps == 0


def test_reset_rejects_coincident_and_overlapping_starts():
    """The CBF needs h >= 0 at the start: coincident robots have no escape direction, the filter brakes forever and the pair
    overlaps in every decision. Distinct cells are >= 1 cell apart, above the barrier radius 2r + margin = 0.85."""
    gt = open_map(12, 20)
    with pytest.raises(ValueError, match="apart"):
        make(3, gt, [[3, 3], [6, 6], [3, 3]])
    make(2, gt, [[3, 3], [3, 4]])                                    # adjacent cells: 1.0 > 0.85
    with pytest.raises(ValueError, match="apart"):                    # a fat robot: barrier 2 * 0.5 + 0.15 > 1
        make(2, gt, [[3, 3], [3, 4]], limits=RobotLimits(radius=0.5))
    with pytest.raises(ValueError, match="apart"):                    # no filter: the contact distance 2r = 1.0 still counts
        make(2, gt, [[3, 3], [3, 4]], safety_filter=None, limits=RobotLimits(radius=0.6))
    make(2, gt, [[3, 3], [3, 4]], safety_filter=None)
    ex = make(2, gt, [[3, 3], [8, 8]])
    ex.run([line((3, 3), (9, 3)), Path.failure()], 3, active(2))
    before = ex.positions
    with pytest.raises(ValueError):
        ex.reset(np.array([[5, 5], [5, 5]]))
    np.testing.assert_array_equal(ex.positions, before)              # a rejected reset leaves the episode untouched


def test_reset_resets_every_layer_and_state():
    """``reset`` calls the reset of the global planner, the local planner, the filter and the controller (batch size = fleet)
    and clears the executor's own state, including the heading."""
    gt = open_map(16, 24)
    cells = np.array([[3, 3], [3, 9], [6, 13]])
    ex = make(3, gt, cells, global_planner="flow_field", controller_kwargs={"ki": 6.0})
    ex.run([line((3, 3), (3, 12)), line((3, 9), (3, 2)), Path.failure()], 6, active(3))
    assert ex.run([Path.failure()] * 3, 0).headings.any() and ex.controller.integral.any() and ex.twists.any()
    ex.plan(np.array([[20, 12], [20, 3], [18, 8]]), (gt != -1).astype(np.int8), 1)
    assert ex.global_planner.cache_stats()["misses"] > 0
    calls = []
    for layer in ("global_planner", "local_planner", "safety", "controller"):
        obj = getattr(ex, layer)
        orig = obj.reset

        def spy(*args, _layer=layer, _orig=orig, **kwargs):
            calls.append((_layer, args, kwargs))
            return _orig(*args, **kwargs)

        obj.reset = spy
    ex.reset(cells)
    assert sorted(c[0] for c in calls) == ["controller", "global_planner", "local_planner", "safety"]      # once each
    (_, args, kwargs), = [c for c in calls if c[0] == "controller"]
    assert (kwargs["batch_size"] if "batch_size" in kwargs else args[0]) == 3
    assert not ex.controller.integral.any()                                    # the integrators are gone
    stats = ex.global_planner.cache_stats()
    assert stats["hits"] == 0 and stats["misses"] == 0                         # the flow-field cache was dropped
    zero = ex.run([Path.failure()] * 3, 0)
    assert not zero.headings.any() and not zero.twists.any() and ex.steps == 0
    np.testing.assert_array_equal(zero.positions, cells.astype(float))


@pytest.mark.parametrize("cfg", [dict(controller_kwargs={"ki": 6.0}), dict(controller="gp"), dict(global_planner="flow_field")],
                         ids=["pid-with-integrator", "gp", "flow-field"])
def test_reset_makes_the_next_episode_identical_to_a_fresh_executor(cfg):
    """Nothing of the first episode (integrators, GP window, heading, twist, planner caches) may leak into the second."""
    gt = open_map(16, 24)
    gt[1:9, 12] = -1
    grid = (gt != -1).astype(np.int8)
    cells = np.array([[3, 3], [3, 9], [6, 13]])
    goals = np.array([[20, 12], [20, 3], [18, 8]])

    def episode(ex):
        paths = ex.plan(goals, grid, 1)
        out = []
        for _ in range(4):
            r = ex.run(paths, 4, active(3))
            out.append((r.cell_trace, r.positions, r.twists, r.headings, r.moved_cells, r.path_progress,
                        r.safety_modified_frac))
        return out

    fresh = episode(make(3, gt, cells, **cfg))
    used = make(3, gt, cells, **cfg)
    episode(used)
    assert used.run([Path.failure()] * 3, 0).headings.any()                  # the first episode left a heading behind
    used.reset(cells)
    for a, b in zip(fresh, episode(used)):
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)


# --------------------------------------------------------------------------------------------------- sensing
def brute_points(pos, gt, radius, m):
    h, w = gt.shape
    cand = []
    cx, cy = int(np.floor(pos[0] + 0.5)), int(np.floor(pos[1] + 0.5))
    for y in range(cy - 10, cy + 11):
        for x in range(cx - 10, cx + 11):
            blocked = not (0 <= x < w and 0 <= y < h) or gt[y, x] == -1
            d = float(np.hypot(x - pos[0], y - pos[1]))
            if blocked and d <= radius:
                cand.append((d, x, y))
    cand.sort()
    return cand[:m]


def test_sense_static_points_match_brute_force():
    gt = open_map(14, 16)
    gt[5:9, 8] = -1
    gt[3, 3] = -1
    ring_less = np.zeros((14, 16), dtype=np.int8)      # cells outside the map count as blocked
    ring_less[6, 6] = -1
    for grid, cells in ((gt, [[2, 2], [7, 6], [14, 12], [9, 4]]), (ring_less, [[0, 0], [15, 13], [7, 6], [3, 8]])):
        ex = make(len(cells), grid, cells, max_points=12)
        _, pts = ex.sense()
        assert pts.shape == (len(cells), 12, 2)
        for i in range(len(cells)):
            ref = brute_points(ex.positions[i], grid, ex.config.sensing_radius, 12)
            got = pts[i][np.isfinite(pts[i][:, 0])]
            assert len(got) == len(ref)
            d_got = np.hypot(got[:, 0] - ex.positions[i, 0], got[:, 1] - ex.positions[i, 1])
            np.testing.assert_allclose(d_got, [d for d, _, _ in ref], atol=1e-12)      # nearest first
            if len(ref) < 12:
                assert {tuple(p) for p in got} == {(x, y) for _, x, y in ref}
            assert np.isnan(pts[i][len(ref):]).all()                                    # NaN padding
            assert all(grid[int(y), int(x)] == -1 if (0 <= x < 16 and 0 <= y < 14) else True for x, y in got)


def test_sense_neighbours_rows_self_excluded_and_static_flags():
    gt = open_map(20, 30)
    cells = [[10, 10], [12, 10], [10, 14], [25, 15], [10, 11]]
    ex = make(5, gt, cells, max_neighbors=3)
    ex._plant.twist[:] = np.array([[1.0, 0.5, 0.1], [-2.0, 1.0, 0.0], [0.5, 0.5, 0.0], [1.0, 1.0, 0.0], [3.0, -1.0, 0.0]])
    status = np.array([ACTIVE, SHUT, ACT_FAIL, ACTIVE, ACTIVE], dtype=np.int8)
    neigh, _ = ex.sense(status)
    assert neigh.shape == (5, 3, 6)
    pos = ex.positions
    for i in range(5):
        rows = neigh[i][np.isfinite(neigh[i][:, 0])]
        assert not any(np.allclose(r[:2], pos[i]) for r in rows)                 # a robot never lists itself
        d = np.hypot(rows[:, 0] - pos[i, 0], rows[:, 1] - pos[i, 1])
        assert (d <= 6.0).all() and (np.diff(d) >= 0).all()                     # within the radius, nearest first
        assert (rows[:, 4] == R).all()
        ref = sorted(j for j in range(5) if j != i and np.hypot(*(pos[j] - pos[i])) <= 6.0)
        assert len(rows) == min(3, len(ref))
    rows0 = neigh[0][np.isfinite(neigh[0][:, 0])]
    by_pos = {tuple(r[:2]): r for r in rows0}
    assert len(rows0) == 3                                                     # the budget (max_neighbors)
    shut = by_pos[(12.0, 10.0)]                          # SHUTDOWN: static, velocity ignored (listed as zero)
    assert shut[5] == 1.0 and shut[2] == 0.0 and shut[3] == 0.0
    failed = by_pos[(10.0, 14.0)]                        # ACTUATOR_FAILED: static as well
    assert failed[5] == 1.0 and failed[2] == 0.0 and failed[3] == 0.0
    moving = by_pos[(10.0, 11.0)]                        # ACTIVE: carries the previous applied velocity
    assert moving[5] == 0.0 and (moving[2], moving[3]) == (3.0, -1.0)
    assert not np.isfinite(neigh[3][:, 0]).any()         # nothing within the sensing radius of robot 3
    stopped = ex.sense(stopped=np.array([False, False, False, False, True]))[0][0]
    row = stopped[(stopped[:, 0] == 10.0) & (stopped[:, 1] == 11.0)][0]      # a robot stopped by a wall hit is static too
    assert row[5] == 1.0 and row[2] == 0.0 and row[3] == 0.0


def test_single_robot_has_no_neighbour_rows():
    ex = make(1, open_map(8, 8), [[3, 3]])
    neigh, pts = ex.sense()
    assert neigh.shape == (1, 0, 6) and pts.shape[1] == ex.config.max_points
    res = ex.run([line((3, 3), (6, 5))], 3, active(1))
    assert res.agent_hits.pairs.shape == (0, 2)


# --------------------------------------------------------------------------------------------------- frozen robots
def test_frozen_agents_stay_frozen_and_are_avoided():
    gt = open_map(20, 34)
    cells = [[3, 8], [14, 8], [14, 13]]
    status = np.array([ACTIVE, SHUT, ACT_FAIL], dtype=np.int8)
    ex = make(3, gt, cells)
    ex._plant.twist[1:] = [[2.0, 1.0, 0.5], [-1.0, 3.0, 0.2]]           # stale motion of the robots that are frozen
    path0 = line((3, 8), (28, 8))                                        # straight through the shut-down robot
    paths = [path0, Path.failure(), Path.failure()]
    start = ex.positions.copy()
    closest = np.inf
    for _ in range(12):
        res = ex.run(paths, 5, status)
        assert (res.twists[1:] == 0.0).all()
        assert (res.positions[1:] == start[1:]).all()
        assert (res.cell_trace[:, 1:] == np.array(cells)[1:]).all()
        assert (res.moved_cells[1:] == 0).all() and not res.wall_hit.any()
        assert not (res.agent_hits.pairs == 1).any() and not (res.agent_hits.pairs == 2).any()
        closest = min(closest, np.linalg.norm(res.positions[0] - start[1]), np.linalg.norm(res.positions[0] - start[2]))
    assert closest >= CONTACT, closest                                    # the mover steers around the static robots
    assert ex.positions[0, 0] > 15.0                                      # ...and gets past them


def test_frozen_agents_are_listed_static_in_the_loop():
    """The rows the local planner and the filter get during ``run`` mark frozen robots static with a zero velocity."""
    gt = open_map(12, 20)
    ex = make(2, gt, [[5, 5], [8, 5]])
    seen = []
    orig = ex.local_planner.compute_velocity_arrays

    def spy(pos, vel, pref, neigh, points, heading=None, **kw):
        seen.append(np.array(neigh))
        return orig(pos, vel, pref, neigh, points, heading=heading, **kw)

    ex.local_planner.compute_velocity_arrays = spy
    ex._plant.twist[1] = [2.0, 2.0, 0.0]
    ex.run([line((5, 5), (12, 5)), Path.failure()], 3, np.array([ACTIVE, SHUT], dtype=np.int8))
    assert len(seen) == 3
    for neigh in seen:
        row = neigh[0][0]
        assert row[5] == 1.0 and row[2] == 0.0 and row[3] == 0.0 and (row[0], row[1]) == (8.0, 5.0)


def test_frozen_robots_leave_the_controller_state_alone():
    """A frozen robot is fed zero target and measurement, so its PID integrator stays where it was; the others go on."""
    gt = open_map(12, 30)
    ex = make(2, gt, [[2, 3], [2, 8]])
    paths = [line((2, 3), (25, 3)), line((2, 8), (25, 8))]
    for _ in range(2):
        ex.run(paths, 3, active(2))
    before = ex.controller.integral.copy()
    assert np.abs(before[1]).max() > 1e-4                        # there is something to preserve
    res = ex.run(paths, 5, np.array([ACTIVE, SHUT], dtype=np.int8))
    after = ex.controller.integral
    np.testing.assert_array_equal(after[1], before[1])
    assert np.abs(after[0] - before[0]).max() > 1e-6             # the active robot's state did move
    assert (res.twists[1] == 0.0).all()


@pytest.mark.parametrize("controller", ["pid", "gp"])
def test_controller_output_goes_through_the_true_plant_unchanged(controller):
    """The u the controller returns is applied to the TRUE plant as is (GP learns from exactly that transition), and the
    position advances with the new twist over dt."""
    true_plant = PlantParams(gain=(0.8, 0.8, 0.8), damping=(0.5, 0.5, 0.5), disturbance=(0.1, -0.05, 0.0))
    gt = open_map(14, 30)
    ex = make(3, gt, [[2, 3], [2, 7], [2, 11]], controller=controller, plant=true_plant)
    calls = []
    orig = ex.controller.step

    def spy(target, current, dt):
        u = orig(target, current, dt)
        calls.append((np.array(target), np.array(current), np.array(u), dt))
        return u

    ex.controller.step = spy
    paths = [line((2, y), (25, y)) for y in (3, 7, 11)]
    ref = PlanarBody(batch=3, params=true_plant, limits=ex.limits)
    for _ in range(6):
        p0 = ex.positions
        calls.clear()
        res = ex.run(paths, 1, active(3))
        assert len(calls) == 1
        target, current, u, dt = calls[0]
        assert dt == ex.dt and target.shape == current.shape == u.shape == (3, 3)      # one batched call per micro-step
        np.testing.assert_array_equal(current, ref.twist)                             # measured twist = plant state
        want = ref.step(u, dt)
        np.testing.assert_allclose(res.twists, want, atol=1e-12)
        np.testing.assert_allclose(res.positions, p0 + want[:, :2] * dt, atol=1e-12)
    assert np.linalg.norm(res.twists[:, :2], axis=1).min() > 0.5


# --------------------------------------------------------------------------------------------------- walls
def wall_map():
    gt = open_map(12, 20)
    gt[1:-1, 9] = -1                     # a wall across the arena at x = 9
    return gt


def test_wall_hit_reverts_position_zeroes_twist_and_aborts():
    gt = wall_map()
    cfg = dict(safety_filter=None, local_planner_kwargs=BLIND)
    ex = make(1, gt, [[2, 5]], **cfg)
    res = ex.run([line((2, 5), (15, 5))], 14, active(1))
    assert res.wall_hit[0] and res.aborted[0]
    k = int(res.wall_hit_step[0])
    assert 0 <= k < 14
    trace = res.cell_trace[:, 0]
    assert (gt[trace[:, 1], trace[:, 0]] != -1).all()                     # no micro-step ends inside a wall
    assert (trace[k:] == trace[k]).all()                                  # stopped for the rest of the decision
    assert (res.twists[0] == 0.0).all()
    assert res.positions[0, 0] < 8.5                                      # never passed the wall
    # the reverted position is the one before the hit: replaying only k micro-steps ends at the same point
    ex2 = make(1, gt, [[2, 5]], **cfg)
    res2 = ex2.run([line((2, 5), (15, 5))], k, active(1))
    assert not res2.wall_hit[0] and (res2.positions == res.positions).all()
    # the next decision is free again: a path away from the wall moves the robot
    res3 = ex.run([line((res.positions[0, 0], 5.0), (2, 5))], 6, active(1))
    assert not res3.wall_hit[0] and not res3.aborted[0] and res3.positions[0, 0] < res.positions[0, 0] - 0.5


def rushing_at_the_wall(n_steps, **cfg):
    """One robot 0.2 cells before the wall cell x = 9 (cells span 8.5..9.5) with velocity 4 towards it. The path leads AWAY
    from the wall, so only the hit itself can keep the robot from moving on: the plant gives up 2.3 cells/s per step, the
    robot still moves 0.425 and crosses x = 8.5 in the first micro-step."""
    ex = make(1, wall_map(), [[8, 5]], safety_filter=None, local_planner_kwargs=BLIND, **cfg)
    ex.pos[0, 0] = 8.3
    ex._plant.twist[0] = [4.0, 0.0, 0.0]
    res = ex.run([line((8.3, 5), (2, 5))], n_steps, active(1))
    return ex, res


@pytest.mark.parametrize("n_steps", [1, 5])
def test_wall_hit_zeroes_the_twist_and_stops_a_robot_whose_command_leads_away(n_steps):
    """The hit is on the LAST micro-step of the decision when ``n_steps == 1``: the twist must be zeroed by the hit itself,
    not by the stopped mask of a later step. With 5 steps the robot must stay stopped although its command now points away
    from the wall and would move it."""
    ex, res = rushing_at_the_wall(n_steps)
    assert res.wall_hit[0] and res.aborted[0] and res.wall_hit_step[0] == 0
    assert (res.twists[0] == 0.0).all() and (ex.twists == 0.0).all()
    np.testing.assert_array_equal(res.positions[0], [8.3, 5.0])                 # reverted to before the hit
    assert (res.cell_trace[:, 0] == [8, 5]).all()                               # and no move afterwards
    assert res.moved_cells[0] == 0
    # the next decision is free again and the robot leaves the wall
    res2 = ex.run([line((8.3, 5), (2, 5))], 4, active(1))
    assert not res2.wall_hit[0] and not res2.aborted[0] and res2.positions[0, 0] < 8.0


def test_a_robot_stopped_by_a_wall_is_static_for_the_others_within_the_decision():
    """Inside ``run`` the rows of the others mark a robot that hit a wall as static with a zero velocity from the next
    micro-step on; before the hit it is listed with its own velocity."""
    ex = make(2, wall_map(), [[8, 5], [5, 9]], safety_filter=None, local_planner_kwargs=BLIND)
    ex.pos[0, 0] = 8.3
    ex._plant.twist[0] = [4.0, 0.0, 0.0]
    seen = []
    orig = ex.local_planner.compute_velocity_arrays

    def spy(pos, vel, pref, neigh, points, heading=None, **kw):
        seen.append(np.array(neigh[1]))                                  # what robot 1 sees
        return orig(pos, vel, pref, neigh, points, heading=heading, **kw)

    ex.local_planner.compute_velocity_arrays = spy
    res = ex.run([line((8.3, 5), (2, 5)), Path.failure()], 4, active(2))
    assert res.wall_hit[0] and res.wall_hit_step[0] == 0 and len(seen) == 4
    row = seen[0][0]
    assert row[5] == 0.0 and (row[2], row[3]) == (4.0, 0.0)                  # still moving when the first step starts
    for rows in seen[1:]:
        row = rows[0]
        assert (row[0], row[1]) == (8.3, 5.0) and row[5] == 1.0 and row[2] == 0.0 and row[3] == 0.0


def test_a_long_step_cannot_jump_over_a_wall():
    """``v_max * dt`` = 4 cells against a one-cell wall: the move is sampled along its length, so the robot is caught."""
    ex = make(1, wall_map(), [[2, 5]], dt=1.0, safety_filter=None, local_planner_kwargs=BLIND)
    hits, furthest = 0, 0.0
    for _ in range(12):
        res = ex.run([line((2, 5), (18, 5))], 3, active(1))
        hits += int(res.wall_hit[0])
        furthest = max(furthest, float(ex.positions[0, 0]))
        assert (wall_map()[res.cell_trace[:, 0, 1], res.cell_trace[:, 0, 0]] != -1).all()
    assert hits >= 1 and furthest < 8.6                                     # never got past x = 8.5, the wall's near face


def wall_clearance(pos, gt):
    """Distance from each robot centre to the nearest blocked cell (the unit square around the cell centre) minus the body
    radius: negative when the disc of the robot overlaps a wall cell. This is what ``wall_hit`` does NOT look at (it tests the
    centre cell only)."""
    blocked = np.argwhere(gt == -1)[:, ::-1].astype(float)             # (x, y) cell centres
    out = np.full(len(pos), 3.0 - R)
    for i, p in enumerate(pos):
        near = blocked[(np.abs(blocked[:, 0] - p[0]) < 3) & (np.abs(blocked[:, 1] - p[1]) < 3)]
        if len(near):
            dx = np.maximum(np.abs(near[:, 0] - p[0]) - 0.5, 0.0)
            dy = np.maximum(np.abs(near[:, 1] - p[1]) - 0.5, 0.0)
            out[i] = float(np.hypot(dx, dy).min()) - R
    return out


def wander(n, seed, decisions=60):
    """``n`` robots on the 100 x 60 map of 2 x 2 tiles with new random goals every 20 decisions, planned decision by
    decision, 5 micro-steps of one ``run`` call each. Returns ``(clearance per robot-step, wall hits, executor pairs)``."""
    from sim2d.maps import build_map

    gt = build_map(tiles=(2, 2)).gt_map
    grid = (gt != -1).astype(np.int8)
    free = np.argwhere(gt != -1)[:, ::-1]
    rng = np.random.default_rng(seed)
    ex = make(n, gt, free[rng.choice(len(free), n, replace=False)].astype(np.int32))
    clearance, walls, pairs = [], 0, set()
    for d in range(decisions):
        if d % 20 == 0:
            goals = free[rng.choice(len(free), n, replace=False)].astype(np.int32)
        paths = ex.plan(goals, grid, 1)
        for _ in range(5):
            res = ex.run(paths, 1, active(n))
            clearance.append(wall_clearance(ex.positions, gt))
            walls += int(res.wall_hit.sum())
            pairs |= {tuple(int(v) for v in p) for p in res.agent_hits.pairs}
    return np.concatenate(clearance), walls, pairs


def test_the_body_stays_off_the_walls_for_one_robot():
    """``wall_hit`` is a centre-cell event; the body disc is the CBF's business. A lone robot on the tiled map (300
    micro-steps, random goals) keeps its whole disc out of the walls: measured worst clearance +0.150 cells."""
    clearance, walls, _ = wander(1, 0)
    print(f"one robot: worst body-to-wall clearance {clearance.min():.3f}")
    assert walls == 0 and clearance.min() >= 0.0


def test_the_body_overlaps_a_wall_only_by_the_documented_corner_effect_in_a_crowd():
    """64 robots on the same map (19200 robot-steps). The CBF models a wall cell as a disc of radius 0.5, so a robot passing a
    cell corner diagonally can overlap the square by ``sqrt(2)/2 - 0.5 - margin`` = 0.057 cells (its docstring). Measured
    with the executor: 0.8 % of the robot-steps with a disc overlap, worst 0.052, no ``wall_hit``, no robot contact."""
    clearance, walls, pairs = wander(64, 1)
    corner = math.sqrt(2.0) / 2.0 - 0.5 - 0.15
    inside = float((clearance < 0.0).mean())
    print(f"64 robots: worst clearance {clearance.min():.3f}, {100 * inside:.2f} % of robot-steps overlap a wall cell")
    assert walls == 0 and not pairs
    assert clearance.min() >= -(corner + 0.02) and inside < 0.02


def test_outside_the_map_is_a_wall():
    gt = np.zeros((10, 12), dtype=np.int8)                                # no outer ring at all
    ex = make(1, gt, [[2, 4]], safety_filter=None, local_planner_kwargs=BLIND)
    res = ex.run([line((2, 4), (-8, 4))], 12, active(1))
    assert res.wall_hit[0]
    assert (res.cell_trace[:, 0, 0] >= 0).all() and ex.positions[0, 0] >= -0.5
    assert res.wall_hit_step[0] >= 0 and (res.twists[0] == 0.0).all()


def test_cbf_keeps_the_robot_off_the_wall_it_is_sent_into():
    gt = wall_map()
    ex = make(1, gt, [[2, 5]])
    for _ in range(6):
        res = ex.run([line((2, 5), (15, 5))], 5, active(1))
        assert not res.wall_hit.any()
    assert ex.positions[0, 0] <= 9 - (R + 0.5)          # barrier radius r + static radius (+ margin) from the wall centre
    assert ex.positions[0, 0] > 6.5                     # it did go up to the wall
    assert res.safety_modified_frac[0] > 0.0


def test_no_wall_hit_without_a_wall_and_no_events_for_one_robot():
    ex = make(1, open_map(12, 20), [[2, 5]])
    res = ex.run([line((2, 5), (16, 5))], 5, active(1))
    assert not res.wall_hit.any() and (res.wall_hit_step == -1).all() and not res.aborted.any()
    assert res.agent_hits.pairs.shape == (0, 2) and res.agent_hits.impact.shape == (0,)


# --------------------------------------------------------------------------------------------------- tracking
@pytest.mark.parametrize("name,pts,tol_dev", [
    ("straight", [(2, 3), (20, 3)], 0.06),
    ("L", [(2, 3), (2, 14), (20, 14)], 0.25),
])
def test_lookahead_tracking_reaches_the_path_end(name, pts, tol_dev):
    """Measured: final error 0.010 (straight) and 0.007 (L) after 7 / 10 decisions; the largest distance to the polyline at
    the end of a decision is 0.034 (straight) and 0.173 (L: the look-ahead cuts the corner, the CBF slows the approach)."""
    gt = open_map(18, 24)
    pts = np.array(pts, dtype=float)
    ex = make(1, gt, [pts[0]])
    path = Path(points=pts)
    worst = 0.0
    for d in range(14):
        res = ex.run([path], 5, active(1))
        assert not res.wall_hit.any()
        assert np.linalg.norm(res.twists[0, :2]) <= ex.limits.v_max + 1e-9
        worst = max(worst, polyline_distance(pts, res.positions[0]))
    assert np.linalg.norm(res.positions[0] - pts[-1]) < 0.05, name
    assert np.linalg.norm(res.twists[0, :2]) < 0.1
    assert worst < tol_dev, (name, worst)
    assert tuple(res.cell_positions[0]) == tuple(int(v) for v in pts[-1])


def test_tracking_a_grid_path_from_the_planner():
    gt = open_map(16, 24)
    gt[1:10, 8] = -1
    gt[6:15, 15] = -1
    ex = make(1, gt, [[2, 2]])
    goal = np.array([[20, 13]])
    grid = (gt != -1).astype(np.int8)
    path = ex.plan(goal, grid, 1)[0]
    assert path.success and tuple(path.points[0]) == (2.0, 2.0) and tuple(path.points[-1]) == (20.0, 13.0)
    for _ in range(20):
        res = ex.run([path], 5, active(1))
        assert not res.wall_hit.any()
    assert np.linalg.norm(res.positions[0] - goal[0]) < 0.1


def test_robot_with_a_lagging_true_plant_still_arrives():
    """The controller assumes the nominal plant; the true one has weak actuators and strong friction."""
    plant = PlantParams(gain=(0.6, 0.6, 0.6), damping=(0.9, 0.9, 0.9))
    gt = open_map(14, 24)
    ex = make(1, gt, [[2, 6]], plant=plant)
    path = line((2, 6), (20, 6))
    for _ in range(14):
        res = ex.run([path], 5, active(1))
    assert np.linalg.norm(res.positions[0] - [20, 6]) < 0.15


def test_path_progress_and_moved_cells_are_consistent():
    gt = open_map(12, 30)
    ex = make(2, gt, [[2, 3], [2, 8]])
    straight = line((2, 3), (25, 3))
    holder = Path.failure()
    prev_cell = ex.cell_positions.copy()
    start_x = ex.positions[0, 0]
    total_progress = 0
    for _ in range(3):
        res = ex.run([straight, holder], 5, active(2))
        trace = np.concatenate([prev_cell[None], res.cell_trace])                   # [T + 1, N, 2]
        changes = (np.diff(trace, axis=0) != 0).any(axis=2).sum(axis=0)
        np.testing.assert_array_equal(res.moved_cells, changes)                    # cell changes of the trace
        prev_cell = res.cell_positions.copy()
        total_progress += int(res.path_progress[0])
        assert res.path_progress[1] == 0 and res.moved_cells[1] == 0               # a robot without a path stays
        assert res.path_progress.dtype == np.int32 and res.moved_cells.dtype == np.int32
    disp = ex.positions[0, 0] - start_x
    assert abs(total_progress - disp) <= 1.5                                         # progress = cells advanced (rounded)
    assert abs(total_progress - polyline_arclength(np.array([[2.0, 3.0], [25.0, 3.0]]), ex.positions[0])) <= 1.5


def test_path_progress_on_an_l_path_matches_the_arc_length():
    gt = open_map(16, 24)
    pts = np.array([[2, 2], [2, 10], [12, 10]], dtype=float)
    ex = make(1, gt, [[2, 2]])
    total = 0
    for _ in range(3):                                            # the second and third decision round the corner
        s0 = polyline_arclength(pts, ex.positions[0])
        res = ex.run([Path(points=pts)], 5, active(1))
        s1 = polyline_arclength(pts, res.positions[0])
        assert abs(int(res.path_progress[0]) - (s1 - s0)) <= 0.5 + 1e-9, (s0, s1, res.path_progress)
        total += int(res.path_progress[0])
    assert ex.positions[0, 0] > 2.5                               # it did round the corner
    assert abs(total - polyline_arclength(pts, ex.positions[0])) <= 1.5


def test_a_stopped_robot_reports_zero_progress_and_no_motion():
    gt = open_map(10, 14)
    ex = make(1, gt, [[4, 4]])
    res = ex.run([line((4, 4), (4, 4))], 5, active(1))              # single-point path: already there
    assert res.path_progress[0] == 0 and res.moved_cells[0] == 0
    assert np.linalg.norm(res.positions[0] - [4, 4]) < 1e-9
    res = ex.run([Path.failure(start=(4, 4), reason="unreachable")], 5, active(1))
    assert res.moved_cells[0] == 0 and res.path_progress[0] == 0


# --------------------------------------------------------------------------------------------------- shapes
def test_result_shapes_and_dtypes():
    n, t = 5, 3
    gt = open_map(14, 24)
    cells = [[2, 2], [2, 5], [2, 8], [2, 11], [20, 6]]
    ex = make(n, gt, cells)
    paths = [line(c, (c[0] + 8, c[1])) for c in cells[:4]] + [Path.failure()]
    res = ex.run(paths, t, np.array([0, 0, 0, 2, 0], dtype=np.int8))
    assert res.cell_trace.shape == (t, n, 2) and res.cell_trace.dtype == np.int32
    assert res.cell_positions.shape == (n, 2) and res.cell_positions.dtype == np.int32
    np.testing.assert_array_equal(res.cell_trace[-1], res.cell_positions)
    assert res.positions.shape == (n, 2) and res.positions.dtype == np.float64
    assert res.twists.shape == (n, 3) and res.twists.dtype == np.float64 and res.headings.shape == (n,)
    for name in ("moved_cells", "path_progress"):
        assert getattr(res, name).shape == (n,) and getattr(res, name).dtype == np.int32
    assert res.wall_hit.shape == (n,) and res.wall_hit.dtype == bool and res.aborted.dtype == bool
    assert res.wall_hit_step.shape == (n,) and res.wall_hit_step.dtype == np.int32
    h = res.agent_hits
    p = len(h.pairs)
    assert h.pairs.shape == (p, 2) and h.pairs.dtype == np.int32 and h.impact.shape == (p,) and h.impact.dtype == np.float32
    assert h.speeds.shape == (n,) and h.speeds.dtype == np.float32
    assert h.pair_speeds.shape == (p, 2) and h.pair_step.shape == (p,) and h.pair_new.shape == (p,)
    for name in ("safety_feasible_frac", "safety_modified_frac"):
        a = getattr(res, name)
        assert a.shape == (n,) and a.dtype == np.float32 and ((a >= 0) & (a <= 1)).all()
    assert set(res.timings) == {"neighbours", "track", "local", "safety", "controller", "integrate"}
    assert np.isfinite(res.positions).all() and np.isfinite(res.twists).all()
    zero = ex.run(paths, 0, active(n))
    assert zero.cell_trace.shape == (0, n, 2) and (zero.moved_cells == 0).all()
    unfiltered = make(2, gt, [[2, 2], [2, 5]], safety_filter=None).run([Path.failure()] * 2, 2, active(2))
    assert (unfiltered.safety_feasible_frac == 1.0).all() and (unfiltered.safety_modified_frac == 0.0).all()


def test_batch_of_one_hundred_twenty_eight_runs_on_the_tiled_map():
    from sim2d.maps import build_map

    gt = build_map(tiles=(5, 5)).gt_map
    rng = np.random.default_rng(0)
    free = np.argwhere(gt != -1)[:, ::-1]
    starts = free[rng.choice(len(free), 128, replace=False)].astype(np.int32)
    goals = np.array([free[rng.integers(len(free))] for _ in range(128)], dtype=np.int32)
    ex = make(128, gt, starts)
    paths = ex.plan(goals, (gt != -1).astype(np.int8), 1)
    assert len(paths) == 128 and all(p.success for p in paths)
    res = ex.run(paths, 5, active(128))
    assert res.cell_trace.shape == (5, 128, 2) and not res.wall_hit.any()
    assert np.isfinite(res.positions).all() and (res.moved_cells > 0).any()
    assert not (gt[res.cell_trace[..., 1], res.cell_trace[..., 0]] == -1).any()


@pytest.mark.parametrize("seed", [0, 2])
def test_a_128_robot_fleet_on_the_tiled_map_has_no_contacts(seed):
    """The env's use: 128 robots, new random goals every 6 decisions, A* paths, 5 micro-steps per decision, 60 decisions. The
    library PID gains gave 7 / 2 / 5 robot contacts (seeds 0 / 1 / 2, the same pair in consecutive decisions) and 8 / 6 / 21
    infeasible robot-steps; the executor default gives none of either, and no wall hit."""
    from sim2d.maps import build_map

    gt = build_map(tiles=(5, 5)).gt_map
    grid = (gt != -1).astype(np.int8)
    free = np.argwhere(gt != -1)[:, ::-1]
    rng = np.random.default_rng(seed)
    ex = make(128, gt, free[rng.choice(len(free), 128, replace=False)].astype(np.int32))
    contacts = walls = infeasible = moved = 0
    for d in range(60):
        if d % 6 == 0:
            goals = free[rng.integers(len(free), size=128)].astype(np.int32)
        res = ex.run(ex.plan(goals, grid, 1), 5, active(128))
        contacts += len(res.agent_hits.pairs)
        walls += int(res.wall_hit.sum())
        infeasible += int((res.safety_feasible_frac < 1.0).sum())
        moved += int((res.moved_cells > 0).sum())
    print(f"seed {seed}: contacts {contacts}, wall hits {walls}, infeasible robot-decisions {infeasible}")
    assert contacts == 0 and walls == 0 and infeasible == 0
    assert moved > 128 * 20                                   # the fleet did move (a stuck fleet would trivially have none)


# --------------------------------------------------------------------------------------------------- determinism
def crowd_run(**cfg):
    starts, goals = crossing_scenario(20, 3, 26)
    ex = make(20, open_map(26, 26), starts, **cfg)
    paths = ex.plan(goals, np.ones((26, 26), dtype=np.int8) * (open_map(26, 26) != -1), 1)
    out = []
    for _ in range(4):
        r = ex.run(paths, 5, active(20))
        out.append((r.cell_trace, r.positions, r.twists, r.moved_cells, r.path_progress, r.agent_hits.pairs,
                    r.agent_hits.impact, r.agent_hits.speeds, r.safety_feasible_frac, r.safety_modified_frac))
    return paths, out


def assert_runs_equal(a, b):
    pa, ra = a
    pb, rb = b
    assert len(pa) == len(pb) and all(x.success == y.success and np.array_equal(x.points, y.points) for x, y in zip(pa, pb))
    for ta, tb in zip(ra, rb):
        for x, y in zip(ta, tb):
            np.testing.assert_array_equal(x, y)


def test_determinism_per_seed():
    a = crowd_run(seed=5)
    b = crowd_run(seed=5)
    assert_runs_equal(a, b)
    # the seed reaches a randomised planner: another seed gives another RRT tree
    gt = open_map(30, 30)
    gt[1:20, 15] = -1
    paths = {}
    for seed in (0, 0, 1, 2):
        ex = make(1, gt, [[3, 3]], global_planner="rrt", seed=seed)
        paths.setdefault(seed, []).append(ex.plan(np.array([[26, 26]]), (gt != -1).astype(np.int8), 1)[0].points)
    assert np.array_equal(paths[0][0], paths[0][1])
    assert not (np.array_equal(paths[0][0], paths[1][0]) and np.array_equal(paths[0][0], paths[2][0]))


def test_results_do_not_depend_on_the_thread_count():
    saved = numba.get_num_threads()
    most = numba.config.NUMBA_NUM_THREADS
    if most < 2:
        pytest.skip("NUMBA_NUM_THREADS=1: there is no second thread count to compare with")
    try:
        outs = []
        for k in sorted({1, min(3, most), most}):
            numba.set_num_threads(k)
            outs.append(crowd_run(seed=1))
    finally:
        numba.set_num_threads(saved)
    assert len(outs) >= 2
    for other in outs[1:]:
        assert_runs_equal(outs[0], other)


# --------------------------------------------------------------------------------------------------- agent contacts
def head_on(n_steps, **cfg):
    gt = open_map(10, 24)
    ex = make(2, gt, [[4, 5], [16, 5]], safety_filter=None, local_planner_kwargs=BLIND, **cfg)
    return ex, [line((4, 5), (18, 5)), line((16, 5), (2, 5))]


def test_agent_hit_impact_is_the_relative_speed_and_deduplicated():
    n = 12
    ex, paths = head_on(n)
    ref = []
    for _ in range(n):                                        # one micro-step per call: the per-step ground truth
        p0 = ex.positions
        r = ex.run(paths, 1, active(2))
        ref.append((len(r.agent_hits.pairs), np.linalg.norm(r.twists[0, :2] - r.twists[1, :2]) * ex.dt,
                    r.agent_hits.impact.copy(), r.agent_hits.pair_step.copy()))
    assert sum(k for k, *_ in ref) >= 1                       # they do run into each other
    hit_steps = [t for t, (k, *_) in enumerate(ref) if k]
    for t in hit_steps:
        k, rel, impact, _ = ref[t]
        assert k == 1 and abs(float(impact[0]) - rel) < 1e-6      # impact = |v_i - v_j| * dt, in cells per micro-step
    # the same encounter in one decision: one record per pair with the largest impact
    ex2, paths2 = head_on(n)
    r = ex2.run(paths2, n, active(2))
    assert r.agent_hits.pairs.tolist() == [[0, 1]]
    assert abs(float(r.agent_hits.impact[0]) - max(float(ref[t][2][0]) for t in hit_steps)) < 1e-6
    assert int(r.agent_hits.pair_step[0]) in hit_steps and r.agent_hits.pair_new[0]
    assert r.agent_hits.impact[0] > 1.0                       # a fast head-on contact (cells per micro-step)
    assert r.agent_hits.speeds.shape == (2,) and (r.agent_hits.speeds > 0.5).all()
    np.testing.assert_allclose(r.agent_hits.pair_speeds[0], r.agent_hits.speeds, atol=1e-6)


def test_resting_overlap_is_reported_as_not_new():
    ex = make(2, open_map(10, 12), [[4, 5], [8, 5]], safety_filter=None, local_planner_kwargs=BLIND)
    ex.pos[1] = ex.pos[0] + [0.3, 0.0]                        # overlapping, both at rest
    r = ex.run([Path.failure(), Path.failure()], 2, active(2))
    assert r.agent_hits.pairs.tolist() == [[0, 1]] and not r.agent_hits.pair_new[0]
    assert r.agent_hits.impact[0] < 1e-6
    assert (r.positions == ex.positions).all() and np.linalg.norm(r.positions[0] - r.positions[1]) == pytest.approx(0.3)


def test_a_fast_pair_cannot_tunnel_through_each_other():
    """Both robots end a micro-step on opposite sides of each other; the swept check still sees the contact."""
    ex = make(2, open_map(8, 20), [[4, 4], [5, 4]], safety_filter=None, local_planner_kwargs=BLIND)
    ex._plant.twist[0] = [4.0, 0.0, 0.0]
    ex._plant.twist[1] = [-4.0, 0.0, 0.0]
    r = ex.run([line((4, 4), (14, 4)), line((5, 4), (0, 4))], 1, active(2))
    assert r.positions[0, 0] > r.positions[1, 0]              # they swapped sides within the step
    assert np.linalg.norm(r.positions[0] - r.positions[1]) > CONTACT     # both end points are clear of contact
    assert r.agent_hits.pairs.tolist() == [[0, 1]] and r.agent_hits.impact[0] > 1.5


def test_agent_hit_keeps_the_strongest_contact_of_the_decision_not_the_last():
    """Robot 0 rushes at a held robot 1 and brakes: the contact lasts several micro-steps and the impact FALLS after the
    first one, so a record that kept the last contact would report a much smaller impact and a later step."""
    def build():
        ex = make(2, open_map(10, 16), [[4, 4], [5, 4]], safety_filter=None, local_planner_kwargs=BLIND)
        ex._plant.twist[0] = [4.0, 0.0, 0.0]
        return ex, [Path.failure(start=(4, 4), reason="hold"), Path.failure(start=(5, 4), reason="hold")]

    ex, paths = build()
    per_step = []
    for _ in range(6):                                                   # ground truth: one micro-step per call
        r = ex.run(paths, 1, active(2))
        per_step.append(float(r.agent_hits.impact[0]) if len(r.agent_hits.pairs) else None)
    seen = [x for x in per_step if x is not None]
    assert len(seen) >= 3 and seen[0] == max(seen) and seen[-1] < 0.5 * seen[0]      # the impact decays after contact
    assert per_step[0] is not None and abs(per_step[0] - 1.7 * 0.25) < 0.02         # ~ (4 - 2.3) cells/s over dt
    ex2, paths2 = build()
    r = ex2.run(paths2, 6, active(2))
    assert r.agent_hits.pairs.tolist() == [[0, 1]]
    assert float(r.agent_hits.impact[0]) == pytest.approx(max(seen), abs=1e-6)
    assert int(r.agent_hits.pair_step[0]) == per_step.index(max(seen)) == 0
    np.testing.assert_allclose(r.agent_hits.pair_speeds[0], [max(seen), 0.0], atol=1e-6)      # robot 1 is held, robot 0 brakes


class StubFilter:
    """Safety filter stub with a known feasibility / modification pattern per call (a call = one micro-step)."""

    def __init__(self):
        self.calls = 0

    def filter_arrays(self, pos, cmd, neigh, pts):
        c = self.calls
        self.calls += 1
        n = len(pos)
        feasible = np.ones(n, dtype=bool)
        modified = np.zeros(n, dtype=bool)
        feasible[1] = c % 2 == 0                        # robot 1: infeasible on every odd call
        modified[0] = c >= 2                            # robot 0: modified from the third call on
        feasible[2], modified[2] = c == 0, c != 0       # robot 2 answers the opposite once it stands still after its hit
        feasible[3], modified[3] = False, True          # robot 3 (frozen) would look infeasible and modified if it counted
        return np.array(cmd, dtype=float), {"feasible": feasible, "modified": modified}

    def reset(self):
        self.calls = 0


def test_safety_fractions_count_the_micro_steps_in_which_a_robot_moves():
    """Robot 2 hits a wall in the first micro-step and stands still afterwards, robot 3 is frozen: only the micro-steps in
    which a robot is unfrozen and not stopped enter its shares (the stub's later answers for robot 2 must not count)."""
    ex = make(4, wall_map(), [[2, 3], [2, 8], [8, 5], [14, 9]], safety_filter=None, local_planner_kwargs=BLIND)
    ex.safety = StubFilter()
    ex.pos[2, 0] = 8.3
    ex._plant.twist[2] = [4.0, 0.0, 0.0]
    paths = [line((2, 3), (7, 3)), line((2, 8), (7, 8)), line((8.3, 5), (2, 5)), Path.failure()]
    res = ex.run(paths, 4, np.array([ACTIVE, ACTIVE, ACTIVE, SHUT], dtype=np.int8))
    assert ex.safety.calls == 4 and res.wall_hit[2] and res.wall_hit_step[2] == 0
    np.testing.assert_allclose(res.safety_feasible_frac, [1.0, 0.5, 1.0, 1.0])
    np.testing.assert_allclose(res.safety_modified_frac, [0.5, 0.0, 0.0, 0.0])
    assert res.safety_feasible_frac.dtype == np.float32


def test_an_infeasible_filter_brakes_and_is_reported():
    """A robot squeezed between two frozen robots inside the barrier radius has an infeasible QP in every micro-step: the
    filter brakes (never passes the command on) and the share of feasible micro-steps is 0."""
    ex = make(3, open_map(12, 20), [[5, 5], [8, 8], [3, 8]])
    ex.pos[1] = [5.8, 5.0]
    ex.pos[2] = [4.2, 5.0]                                              # 0.8 < 0.85 on both sides
    status = np.array([ACTIVE, SHUT, SHUT], dtype=np.int8)
    res = ex.run([line((5, 5), (5, 11)), Path.failure(), Path.failure()], 4, status)
    assert res.safety_feasible_frac[0] == 0.0 and (res.safety_feasible_frac[1:] == 1.0).all()
    assert res.safety_modified_frac[0] == 1.0                            # the command (up the corridor) was replaced
    assert np.linalg.norm(res.positions[0] - [5.0, 5.0]) < 0.05           # ...by a stop
    assert np.linalg.norm(res.twists[0, :2]) < 0.05                      # (the yaw rate is passed through, not filtered)


def test_headings_integrate_the_yaw_rate_and_wrap():
    """``headings`` after every micro-step = wrap(previous + omega * dt) with the omega of the returned twist, and the local
    planner is handed the heading of the previous micro-step. The robot turns towards its direction of motion."""
    ex = make(1, open_map(20, 30), [[20, 10]])
    seen = []
    orig = ex.local_planner.compute_velocity_arrays

    def spy(pos, vel, pref, neigh, points, heading=None, **kw):
        seen.append(np.array(heading))
        return orig(pos, vel, pref, neigh, points, heading=heading, **kw)

    ex.local_planner.compute_velocity_arrays = spy
    theta = 0.0
    path = line((20, 10), (3, 10))                                         # towards -x: the heading passes +-pi
    turned = []
    for k in range(24):
        res = ex.run([path], 1, active(1))
        assert seen[-1][0] == pytest.approx(theta, abs=1e-12)              # planner input = heading of the last step
        theta = (theta + res.twists[0, 2] * ex.dt + math.pi) % (2.0 * math.pi) - math.pi
        assert res.headings[0] == pytest.approx(theta, abs=1e-12) and -math.pi <= res.headings[0] <= math.pi
        turned.append(res.headings[0])
    assert max(abs(h) for h in turned) > 3.0                               # it did turn (through +-pi, so the wrap was used)
    assert abs(abs(turned[-1]) - math.pi) < 0.3                            # and now faces -x
    assert (np.abs(np.diff(turned)) > 3.0).any() or abs(turned[0]) > 2.0    # crossed the wrap or arrived on the far side


def test_the_controller_is_built_with_the_nominal_plant_while_the_robot_is_integrated_with_the_true_one():
    true_plant = PlantParams(gain=(0.5, 0.5, 0.5), damping=(0.9, 0.9, 0.9), disturbance=(0.1, 0.0, 0.0))
    ex = KinematicExecutor(ExecutionConfig(controller="lqr", plant=true_plant), 2, open_map(8, 8))
    assert ex.controller.plant == NOMINAL_PLANT and ex._plant.params == true_plant
    assert ex.config.plant == true_plant
    assert KinematicExecutor(ExecutionConfig(controller="lqr"), 2, open_map(8, 8)).controller.plant == NOMINAL_PLANT


def test_configurations_outside_the_cbf_assumptions_warn():
    gt = open_map(8, 8)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        KinematicExecutor(ExecutionConfig(), 2, gt)                        # the defaults are inside the assumptions
        KinematicExecutor(ExecutionConfig(dt=1.0, safety_filter=None), 2, gt)      # no filter, nothing to assume
    with pytest.warns(RuntimeWarning, match="gamma"):
        KinematicExecutor(ExecutionConfig(dt=0.6, sensing_radius=20.0, safety_kwargs={"sense_dist": 20.0}), 2, gt)
    with pytest.warns(RuntimeWarning, match="sensing range"):
        KinematicExecutor(ExecutionConfig(sensing_radius=2.5), 2, gt)


# --------------------------------------------------------------------------------------------------- the CBF in the loop
# Seeds of ``crossing_scenario`` in which the executor with the LIBRARY PID gains (kp 5, ki 6) ended in an overlap: the pair
# runs into a 2-step limit cycle (CBF-modified step, unmodified step, ...) because the integrator keeps the sign of the
# previous, opposite error while the output is saturated, so the plant overshoots every command flip by more than the command changes.
# Found by a sweep of seeds 0..299; the first two are the worst (closest 0.325 and 0.400). They are regression seeds of the
# executor's PID default and must stay clean.
LIMIT_CYCLE_SEEDS = {24: (16, 48, 54, 57, 58, 78, 188, 226), 32: (19, 31, 40, 62, 79, 143)}


@pytest.mark.parametrize("n", [8, 16, 24, 32])
def test_default_stack_never_overlaps_in_random_crossings(n):
    """ORCA + CBF + PID, seeds 0..39 per fleet size plus the regression seeds of the limit cycle. The measured sweep over
    seeds 0..799 (3200 scenarios, module docstring) has no overlap, so a failure here is a regression of the stack, not a
    seed that was left out: with the library PID gains 8 of the 300 24-robot and 6 of the 300 32-robot scenarios overlap."""
    worst, infeasible = np.inf, 0
    for seed in [*range(40), *LIMIT_CYCLE_SEEDS.get(n, ())]:
        closest, exec_pairs, ref_pairs, inf, walls = run_crossing(n, seed)
        # no tolerance below 2r: the barrier keeps 0.85 and the measured closest approach is 0.847
        assert closest >= CONTACT, (n, seed, closest)
        assert not exec_pairs and not ref_pairs and walls == 0, (n, seed)
        worst, infeasible = min(worst, closest), infeasible + inf
    print(f"n={n}: closest {worst:.3f}, infeasible filter robot-steps {infeasible}")
    assert infeasible == 0


def test_the_library_pid_gains_reproduce_the_limit_cycle_and_the_default_does_not():
    """The root cause of the overlaps that an earlier version of this backend showed in 24 / 32 robot crossings: with the
    library PID gains the same scenarios end in an overlap, with the executor default none does."""
    overlapping, worst_library, worst_default = 0, np.inf, np.inf
    cases = [(n, seed) for n, seeds in LIMIT_CYCLE_SEEDS.items() for seed in seeds]
    for n, seed in cases:
        library = run_crossing(n, seed, controller_kwargs=LIBRARY_PID)[0]
        default = run_crossing(n, seed)[0]
        overlapping += library < CONTACT
        worst_library, worst_default = min(worst_library, library), min(worst_default, default)
    print(f"{len(cases)} regression scenarios: library gains overlap in {overlapping} (closest {worst_library:.3f}), "
          f"default closest {worst_default:.3f}")
    assert overlapping >= len(cases) // 2 and worst_library < 0.5      # the failure is there ...
    assert worst_default >= CONTACT                                    # ... and the default removes it


def test_the_default_velocity_loop_follows_a_command_flip_without_overshoot():
    """The loop behind the safety filter: a robot whose filtered command flips (as a close pair's does, step after step) has
    to reach the new command in about one micro-step. Measured: after a step change of 1.1 cells/s the default settles
    within 0.08 of the command at the next micro-step; the library gains overshoot by more than 1.0 (u saturates at +-8
    because the integrator still holds the previous error)."""
    def worst_error(controller_kwargs):
        ex = KinematicExecutor(ExecutionConfig(controller_kwargs=controller_kwargs), 1, open_map(8, 8))
        ex.controller.reset(batch_size=1)
        body = PlanarBody(batch=1, params=NOMINAL_PLANT, limits=ex.limits)
        flip = np.array([[0.6, -1.0, 0.0], [-0.5, -1.0, 0.0]])
        worst = 0.0
        for k in range(40):
            target = flip[k % 2][None]
            body.step(ex.controller.step(target, body.twist.copy(), ex.dt), ex.dt)
            if k >= 4:
                worst = max(worst, float(np.abs(body.twist[0, :2] - target[0, :2]).max()))
        return worst

    default, library = worst_error({}), worst_error(LIBRARY_PID)
    print(f"tracking error after a command flip: default {default:.3f}, library gains {library:.3f}")
    assert default < 0.15 and library > 0.5


def test_cbf_alone_keeps_blind_commands_apart():
    """Commands that ignore every neighbour (straight to the goal): the CBF is the only guard. Measured over 6 / 8 / 10 robots
    x 16 seeds = 48 scenarios: none overlaps with the CBF (closest 1.003) against 39 without it. This is a measurement of
    these scenarios, not a proof: the guarantee is scoped in the CBF module (feasible QP, discretisation error in the
    margin)."""
    on, off = [], []
    for n in (6, 8, 10):
        for seed in range(16):
            on.append(run_crossing(n, seed, local_planner_kwargs=BLIND)[0])
            off.append(run_crossing(n, seed, safety_filter=None, local_planner_kwargs=BLIND)[0])
    viol_on = sum(d < CONTACT for d in on)
    viol_off = sum(d < CONTACT for d in off)
    print(f"blind, {len(on)} scenarios: overlapping with CBF {viol_on} (closest {min(on):.3f}), without {viol_off}")
    assert viol_off >= 30
    assert viol_on == 0 and min(on) > CONTACT


def test_cbf_alone_in_a_blind_crowd():
    """12 and 16 blind robots x 16 seeds = 32 scenarios: the filter turns 31 overlapping scenarios into none (closest 0.869,
    against 0.001 without it). Crowds are where the QP can become infeasible, so the infeasible robot-steps are asserted
    to stay rare instead of hidden (measured 0)."""
    on, off, infeasible = [], [], 0
    for n in (12, 16):
        for seed in range(16):
            closest, _, _, inf, _ = run_crossing(n, seed, local_planner_kwargs=BLIND)
            on.append(closest)
            infeasible += inf
            off.append(run_crossing(n, seed, safety_filter=None, local_planner_kwargs=BLIND)[0])
    viol_on = sum(d < CONTACT for d in on)
    viol_off = sum(d < CONTACT for d in off)
    print(f"blind crowd, {len(on)} scenarios: overlapping with CBF {viol_on} (closest {min(on):.3f}), "
          f"without {viol_off} (closest {min(off):.3f}), infeasible robot-steps {infeasible}")
    assert viol_off >= 28
    assert viol_on == 0 and min(on) > CONTACT and infeasible <= 5


def ring_scenario(n, radius, centre=15.0):
    """``n`` robots on a circle, every goal is the antipode of the start: the symmetric exchange of docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 3."""
    ang = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    unit = np.stack([np.cos(ang), np.sin(ang)], axis=1)
    return (np.round(centre + radius * unit).astype(np.int32), np.round(centre - radius * unit).astype(np.int32))


def run_ring(n, radius, steps=120, **cfg):
    """Returns ``(closest swept distance, executor pairs, final distance to the goals)``; one micro-step per call."""
    starts, goals = ring_scenario(n, radius)
    ex = make(n, open_map(32, 32), starts, **cfg)
    paths = [line(s, g) for s, g in zip(starts, goals)]
    closest, pairs = np.inf, set()
    for _ in range(steps):
        p0 = ex.positions
        res = ex.run(paths, 1, active(n))
        closest = min(closest, swept_min(p0, ex.positions))
        pairs |= {tuple(int(v) for v in p) for p in res.agent_hits.pairs}
    return closest, pairs, np.linalg.norm(ex.positions - goals, axis=1)


@pytest.mark.parametrize("n,radius", [(4, 6), (4, 12), (8, 8), (8, 12), (16, 12), (32, 14)])
def test_antipodal_ring_exchange_never_touches(n, radius):
    """The canonical ORCA acceptance case, symmetric to the last digit, against the default stack (tau = 1.5 + CBF with
    share 0.5 + PID, stale neighbour velocities). Safety is asserted: no overlap, no ``agent_hits`` (the closest approach is
    the barrier, 0.85). Liveness is NOT: the exchange is a deadlock-prone standoff. Only the 4 robot ring of radius 6
    completes; the others stop in the middle at the barrier distance, 8.5 to 16.9 cells short of their goals (measured for
    4 robots on R = 8, 12, 14 and 8 to 32 robots). ORCA alone finishes them but touches in most (closest down to 0.0),
    which the filter forbids. With the library PID gains the same rings collided (closest 0.23 to 0.72, up to 236 hit events).
    tau 2 lifts the standoff for the 4 and 8 robot rings and tau 3 for the 4 robot rings (safety unchanged). See the next
    test."""
    closest, pairs, err = run_ring(n, radius)
    print(f"ring n={n} R={radius}: closest {closest:.3f}, farthest robot from its goal {err.max():.2f}")
    assert closest >= CONTACT and not pairs


@pytest.mark.parametrize("n,radius", [(4, 8), (4, 12), (8, 8), (8, 12)])
def test_a_stronger_symmetry_breaker_lets_the_small_rings_finish(n, radius):
    """``pref_bias`` (ORCA's clockwise tilt of the preferred velocity, 0.02 rad by default) resolves the exact symmetry: with
    0.2 rad the 4 and 8 robot rings complete without contact (measured closest 1.3 to 1.9). 16 and 32 robots still stand
    off with any bias tried (0.02 to 0.35)."""
    closest, pairs, err = run_ring(n, radius, steps=160, local_planner_kwargs={"pref_bias": 0.2})
    assert closest >= CONTACT and not pairs and err.max() < 0.5, (closest, err.max())


@pytest.mark.parametrize("n", [8, 16])
def test_without_the_filter_aggressive_crossings_produce_agent_hits(n):
    """Blind commands and no filter. The event list equals the independent swept check in every scenario; with 16 robots
    every scenario has contacts, with 8 some random crossings happen to miss each other (measured: 2 of 3)."""
    with_hits = 0
    for seed in range(3):
        closest, exec_pairs, ref_pairs, _, _ = run_crossing(n, seed, steps=45, safety_filter=None,
                                                            local_planner_kwargs=BLIND)
        assert exec_pairs == ref_pairs, (n, seed)
        assert bool(exec_pairs) == (closest < CONTACT)
        with_hits += bool(exec_pairs)
    assert with_hits >= (1 if n == 8 else 3)


def test_a_holding_robot_is_steered_around_not_run_over():
    gt = open_map(16, 30)
    ex = make(2, gt, [[3, 8], [14, 8]])
    paths = [line((3, 8), (26, 8)), Path.failure(start=(14, 8), reason="hold")]
    closest = np.inf
    for _ in range(10):
        p0 = ex.positions
        r = ex.run(paths, 5, active(2))
        closest = min(closest, np.linalg.norm(r.positions[0] - r.positions[1]))
        assert not r.agent_hits.pairs.size
    assert closest >= CONTACT and ex.positions[0, 0] > 16


# --------------------------------------------------------------------------------------------------- plan()
def test_plan_matches_the_planner_and_marks_inactive_robots():
    gt = open_map(16, 24)
    gt[1:10, 8] = -1
    grid = (gt != -1).astype(np.int8)
    ex = make(3, gt, [[2, 2], [3, 12], [5, 5]])
    goals = np.array([[18, 12], [18, 2], [7, 7]], dtype=np.int32)
    paths = ex.plan(goals, grid, 1, active_mask=np.array([True, True, False]))
    ref = get_global_planner("astar").plan_batch([(2, 2), (3, 12)], goals[:2], Costmap.from_grid(grid == 1))
    for got, want in zip(paths[:2], ref):
        assert got.success and np.array_equal(got.points, want.points) and got.cost == want.cost
    assert not paths[2].success and paths[2].info["reason"] == "inactive"
    assert len(paths) == 3
    with pytest.raises(ValueError):
        ex.plan(goals[:2], grid, 1)
    with pytest.raises(ValueError):
        ex.plan(goals, grid[:5], 1)
    with pytest.raises(ValueError):
        ex.plan(goals, grid, 1, blocked_extra=np.zeros((3, 3), dtype=bool))


def test_plan_uses_the_overlay_and_frees_the_start_cell():
    gt = open_map(12, 20)
    grid = (gt != -1).astype(np.int8)
    ex = make(2, gt, [[2, 5], [2, 8]])
    goals = np.array([[16, 5], [16, 8]], dtype=np.int32)
    overlay = np.zeros(gt.shape, dtype=bool)
    overlay[1:-1, 9] = True
    overlay[5, 9] = False                                     # one gap in the overlay wall
    overlay[5, 2] = True                                      # the overlay marks the start cell of robot 0
    paths = ex.plan(goals, grid, 2, blocked_extra=overlay)
    assert paths[0].success and tuple(paths[0].points[0]) == (2.0, 5.0)
    cells = {tuple(map(int, p)) for path in paths for p in path.points if path.success}
    assert not any(overlay[y, x] for x, y in cells if (x, y) != (2, 5))
    assert (9, 5) in {tuple(map(int, p)) for p in paths[1].points}    # robot 1 detours through the only gap
    # without the forced start the same planner call would fail
    fail = get_global_planner("astar").plan((2, 5), (16, 5), Costmap.from_grid(grid == 1, overlay))
    assert not fail.success
    # a walled-off goal fails without raising, and the robot then holds
    sealed = overlay.copy()
    sealed[5, 9] = True
    paths = ex.plan(goals, grid, 3, blocked_extra=sealed)
    assert not paths[0].success and not paths[1].success
    res = ex.run(paths, 3, active(2))
    assert (res.moved_cells == 0).all() and np.linalg.norm(res.positions - ex.positions) == 0


def test_plan_reuses_the_costmap_while_the_version_stays():
    gt = open_map(14, 20)
    grid = (gt != -1).astype(np.int8)
    ex = make(2, gt, [[2, 3], [2, 9]], global_planner="flow_field")
    goals = np.array([[15, 3], [15, 9]], dtype=np.int32)
    ex.plan(goals, grid, 1)
    stats = ex.global_planner.cache_stats()
    ex.plan(goals, grid, 1)
    again = ex.global_planner.cache_stats()
    assert again["hits"] > stats["hits"] and again["misses"] == stats["misses"]
    ex.plan(goals, grid, 2)                                    # new version: fields are recomputed
    assert ex.global_planner.cache_stats()["misses"] > again["misses"]
    # an overlay change without a version bump is still noticed
    overlay = np.zeros(gt.shape, dtype=bool)
    overlay[7, 8] = True
    before = ex.global_planner.cache_stats()["misses"]
    ex.plan(goals, grid, 2, blocked_extra=overlay)
    assert ex.global_planner.cache_stats()["misses"] > before
