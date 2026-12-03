"""Acceptance tests of the sampling-based planners (RRT, RRT*) and Conflict-Based Search (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 2).

RRT / RRT*: success rate on solvable random maps, exact segment-vs-wall checks that do not reuse the planner's traversal,
seed determinism, endpoint handling, cost comparison and the effect of rewiring.
CBS: independent conflict verification, optimal sum of costs against an exhaustive joint search on tiny instances,
corridor / junction scenarios, limits, invalid input and the 6-agents-on-8x8 timing.
"""
import heapq
import importlib
import itertools
import math
import time
from collections import deque
from fractions import Fraction

import numpy as np
import pytest

import planners
from planners.global_planners import CBSPlanner, RRTPlanner, RRTStarPlanner
from planners.types import Costmap, Path

rrt_mod = importlib.import_module("planners.global.rrt")   # ``global`` is a keyword: no plain import statement


# ====================================================================================================================
# Shared helpers
# ====================================================================================================================
def _bfs_distance(free, s, g):
    """4-connected BFS length from cell ``s`` to cell ``g`` (both ``(x, y)``), or None."""
    h, w = free.shape
    dist = {s: 0}
    queue = deque([s])
    while queue:
        x, y = queue.popleft()
        if (x, y) == g:
            return dist[(x, y)]
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = x + dx, y + dy
            if 0 <= a < w and 0 <= b < h and free[b, a] and (a, b) not in dist:
                dist[(a, b)] = dist[(x, y)] + 1
                queue.append((a, b))
    return None


def _random_obstacle_map(seed, h=40, w=40, density=0.18):
    rng = np.random.default_rng(seed)
    while True:
        free = rng.random((h, w)) > density
        cells = np.argwhere(free)
        s = tuple(int(v) for v in cells[rng.integers(len(cells))][::-1])
        g = tuple(int(v) for v in cells[rng.integers(len(cells))][::-1])
        if abs(s[0] - g[0]) + abs(s[1] - g[1]) >= 25 and _bfs_distance(free, s, g) is not None:
            return Costmap.from_grid(free), s, g


def _room_map(seed, h=30, w=50):
    """Three vertical walls with two random 2-cell doors each plus 5% random clutter; start left, goal right."""
    rng = np.random.default_rng(seed)
    while True:
        free = rng.random((h, w)) > 0.05
        for x in (12, 25, 38):
            free[:, x] = False
            for _ in range(2):
                r = int(rng.integers(1, h - 3))
                free[r:r + 2, x] = True
        s = (int(rng.integers(1, 10)), int(rng.integers(0, h)))
        g = (int(rng.integers(40, 50)), int(rng.integers(0, h)))
        if free[s[1], s[0]] and free[g[1], g[0]] and _bfs_distance(free, s, g) is not None:
            return Costmap.from_grid(free), s, g


def _map_suite():
    """50 solvable maps: 26 random-obstacle maps (density 0.18 / 0.20) and 24 walled rooms. Fixed seeds."""
    suite = []
    for k in range(26):
        suite.append(_random_obstacle_map(500 + k, density=0.18 if k % 2 == 0 else 0.20))
    for k in range(24):
        suite.append(_room_map(900 + k))
    return suite


def _touched_cells_exact(p, q):
    """Cells whose closed unit square meets the segment ``p -> q``, by exact rational clipping.

    A float distance pre-filter (the circumscribed radius of a cell is 0.7071) keeps the exact test to a few cells.
    """
    (x0, y0), (x1, y1) = p, q
    fx0, fy0, fx1, fy1 = (Fraction(float(v)) for v in (x0, y0, x1, y1))
    half = Fraction(1, 2)
    d = np.array([x1 - x0, y1 - y0], dtype=float)
    dd = float(d @ d)
    cells = set()
    for cx in range(int(math.floor(min(x0, x1))) - 1, int(math.ceil(max(x0, x1))) + 2):
        for cy in range(int(math.floor(min(y0, y1))) - 1, int(math.ceil(max(y0, y1))) + 2):
            t = 0.0 if dd == 0.0 else min(1.0, max(0.0, ((cx - x0) * d[0] + (cy - y0) * d[1]) / dd))
            if math.hypot(x0 + t * d[0] - cx, y0 + t * d[1] - cy) > 0.72:
                continue
            t0, t1 = Fraction(0), Fraction(1)
            ok = True
            for a, delta, lo, hi in ((fx0, fx1 - fx0, cx - half, cx + half), (fy0, fy1 - fy0, cy - half, cy + half)):
                if delta == 0:
                    if a < lo or a > hi:
                        ok = False
                        break
                else:
                    ta, tb = (lo - a) / delta, (hi - a) / delta
                    if ta > tb:
                        ta, tb = tb, ta
                    t0, t1 = max(t0, ta), min(t1, tb)
            if ok and t0 <= t1:
                cells.add((cx, cy))
    return cells


def _segment_clear_exact(cm, p, q):
    for cx, cy in _touched_cells_exact(p, q):
        if not cm.in_bounds(cx, cy) or not np.isfinite(cm.cost[cy, cx]):
            return False
    return True


def _segment_clear_sampled(cm, p, q, step=0.02):
    """Dense point sampling: a second, independent (weaker) wall check."""
    p, q = np.asarray(p, float), np.asarray(q, float)
    n = max(2, int(np.linalg.norm(q - p) / step) + 2)
    pts = p + np.linspace(0.0, 1.0, n)[:, None] * (q - p)
    cells = np.floor(pts + 0.5).astype(int)
    if (cells[:, 0] < 0).any() or (cells[:, 0] >= cm.width).any() or (cells[:, 1] < 0).any() or (cells[:, 1] >= cm.height).any():
        return False
    return bool(np.isfinite(cm.cost[cells[:, 1], cells[:, 0]]).all())


def _assert_path_valid(cm, path, s, g):
    assert path.success
    assert path.points[0].tolist() == [float(s[0]), float(s[1])]
    assert path.points[-1].tolist() == [float(g[0]), float(g[1])]
    assert path.cost == pytest.approx(path.length(), abs=1e-9)
    for p, q in zip(path.points[:-1], path.points[1:]):
        assert _segment_clear_sampled(cm, p, q)
        assert _segment_clear_exact(cm, p, q), f"segment {p} -> {q} touches a blocked cell"


# ====================================================================================================================
# Segment collision test
# ====================================================================================================================
def test_segment_free_matches_exact_supercover_on_random_segments():
    rng = np.random.default_rng(3)
    agree_free = agree_blocked = 0
    for _ in range(6):
        free = rng.random((14, 14)) > 0.3
        cm = Costmap.from_grid(free)
        for _ in range(250):
            p = rng.uniform(-0.6, 13.6, size=2)
            q = p + rng.uniform(-4.0, 4.0, size=2)
            got = bool(rrt_mod._seg_free(cm.cost, p[0], p[1], q[0], q[1]))
            want = _segment_clear_exact(cm, p, q)
            assert got == want, (p, q)
            agree_free += want
            agree_blocked += not want
    assert agree_free > 100 and agree_blocked > 100     # the sample exercises both outcomes


def test_segment_free_corner_and_boundary_cases():
    free = np.ones((5, 5), bool)
    cm = Costmap.from_grid(free)
    f = lambda a, b: bool(rrt_mod._seg_free(cm.cost, a[0], a[1], b[0], b[1]))   # noqa: E731
    assert f((1, 1), (3, 3)) and f((0, 0), (4, 4)) and f((0, 2), (4, 2)) and f((2, 0), (2, 4))
    assert not f((-0.6, 2), (2, 2)) and not f((2, 2), (2, 4.6))          # leaves the map
    cost = cm.cost.copy()
    cost[1, 2] = np.inf                                                  # cell (x=2, y=1)
    cm1 = Costmap(cost=cost)
    g1 = lambda a, b: bool(rrt_mod._seg_free(cm1.cost, a[0], a[1], b[0], b[1]))  # noqa: E731
    # the diagonal (1,1)-(2,2) passes through the corner shared with the blocked cell: not free
    assert not g1((1, 1), (2, 2)) and not g1((2, 2), (1, 1))
    assert g1((1, 2), (2, 2)) and g1((1, 1), (1, 2))
    # a segment on the boundary between a blocked and a free column touches the blocked cell
    assert not g1((2.5, 0), (2.5, 3)) and not g1((1.5, 0), (1.5, 3))
    assert g1((1.4, 0), (1.4, 3))
    # a non-finite cost (NaN) is blocked as well
    cost[1, 2] = np.nan
    assert not bool(rrt_mod._seg_free(cost, 0.0, 1.0, 4.0, 1.0))


def test_shortcut_never_lengthens_and_keeps_segments_free():
    cm, s, g = _room_map(901)
    raw = RRTPlanner(seed=4, shortcut=False).plan(s, g, cm)
    cut = RRTPlanner(seed=4, shortcut=True).plan(s, g, cm)
    assert raw.success and cut.success
    assert cut.cost <= raw.cost + 1e-9 and len(cut) <= len(raw)
    _assert_path_valid(cm, cut, s, g)


# ====================================================================================================================
# RRT / RRT* on solvable random maps
# ====================================================================================================================
@pytest.fixture(scope="module")
def suite():
    return _map_suite()


@pytest.fixture(scope="module")
def runs(suite):
    """{'rrt' | 'rrt_star' | 'rrt_noshort': [(map index, Path)]} with one fixed seed per map."""
    out = {"rrt": [], "rrt_star": [], "rrt_noshort": []}
    for k, (cm, s, g) in enumerate(suite):
        out["rrt"].append(RRTPlanner(seed=k).plan(s, g, cm))
        out["rrt_star"].append(RRTStarPlanner(seed=k).plan(s, g, cm))
        out["rrt_noshort"].append(RRTPlanner(seed=k, shortcut=False).plan(s, g, cm))
    return out


def test_suite_has_at_least_forty_solvable_maps(suite):
    assert len(suite) >= 40
    for cm, s, g in suite:
        assert _bfs_distance(np.isfinite(cm.cost), s, g) is not None


@pytest.mark.parametrize("name", ["rrt", "rrt_star"])
def test_success_rate_and_paths_never_cross_walls(name, suite, runs):
    paths = runs[name]
    ok = sum(p.success for p in paths)
    assert ok / len(suite) >= 0.95, f"{name}: {ok}/{len(suite)} solved"
    for (cm, s, g), p in zip(suite, paths):
        if p.success:
            _assert_path_valid(cm, p, s, g)
        else:
            assert p.info["reason"] == "max_iter_exhausted" and p.info["iterations"] == 3000


def test_registry_names_and_types():
    assert planners.get_global_planner("rrt").name == "rrt" == RRTPlanner.name
    assert planners.get_global_planner("rrt_star").name == "rrt_star" == RRTStarPlanner.name
    assert planners.get_global_planner("cbs").name == "cbs" == CBSPlanner.name
    assert isinstance(planners.get_global_planner("rrt_star", seed=3, max_iter=50), RRTPlanner)
    assert RRTPlanner().shortcut is True and RRTStarPlanner().shortcut is False
    assert RRTPlanner().step_size == 3.0 and RRTPlanner().goal_bias == 0.1 and RRTPlanner().max_iter == 3000


def test_constructor_validation():
    for kwargs in ({"step_size": 0}, {"goal_bias": 1.5}, {"max_iter": 0}, {"goal_tolerance": -1}):
        with pytest.raises(ValueError):
            RRTPlanner(**kwargs)
    for kwargs in ({"radius_factor": 0}, {"gamma": -1}, {"refine_iters": -3}):
        with pytest.raises(ValueError):
            RRTStarPlanner(**kwargs)


@pytest.mark.parametrize("cls", [RRTPlanner, RRTStarPlanner])
def test_same_seed_same_path_and_seeds_differ(cls):
    cm, s, g = _random_obstacle_map(77)
    a = cls(seed=5).plan(s, g, cm)
    b = cls(seed=5).plan(s, g, cm)
    assert a.success and np.array_equal(a.points, b.points) and a.cost == b.cost
    # repeating a query on the same object, with other queries in between, gives the same path
    planner = cls(seed=5)
    other = _random_obstacle_map(78)
    first = planner.plan(s, g, cm)
    planner.plan(other[1], other[2], other[0])
    again = planner.plan(s, g, cm)
    assert np.array_equal(first.points, a.points) and np.array_equal(again.points, a.points)
    # different seeds give (almost always) different paths
    distinct = {tuple(cls(seed=k).plan(s, g, cm).points.ravel().round(9)) for k in range(12)}
    assert len(distinct) >= 10


def test_plan_batch_matches_single_plans():
    cm, s, g = _random_obstacle_map(12)
    planner = RRTStarPlanner(seed=2, max_iter=1500)
    batch = planner.plan_batch([s, g], [g, s], cm)
    singles = [planner.plan(s, g, cm), planner.plan(g, s, cm)]
    for x, y in zip(batch, singles):
        assert x.success == y.success and np.array_equal(x.points, y.points)


@pytest.mark.parametrize("cls", [RRTPlanner, RRTStarPlanner, CBSPlanner])
def test_blocked_and_out_of_bounds_endpoints_give_failures(cls):
    free = np.ones((12, 12), bool)
    free[5, 5] = False
    free[8, 3] = False
    cm = Costmap.from_grid(free)
    planner = cls() if cls is CBSPlanner else cls(max_iter=100)
    cases = {
        "start_blocked": ((5, 5), (10, 10)),
        "goal_blocked": ((1, 1), (3, 8)),
        "start_out_of_bounds": ((-3, 4), (10, 10)),
        "goal_out_of_bounds": ((1, 1), (12, 3)),
    }
    for reason, (s, g) in cases.items():
        p = planner.plan(s, g, cm)
        assert isinstance(p, Path) and not p.success and p.info["reason"] == reason and p.cost == float("inf")
    nan = planner.plan((float("nan"), 1.0), (3.0, 3.0), cm)
    assert not nan.success and nan.info["reason"] == "invalid_endpoint"
    # snapping: 4.6 -> 5 is the blocked cell
    assert planner.plan((4.6, 5.2), (10, 10), cm).info["reason"] == "start_blocked"


@pytest.mark.parametrize("cls", [RRTPlanner, RRTStarPlanner])
def test_unreachable_goal_exhausts_max_iter_with_reason(cls):
    free = np.ones((15, 15), bool)
    free[6:9, 6:9] = False
    free[7, 7] = True                                        # goal cell walled in
    cm = Costmap.from_grid(free)
    p = cls(max_iter=200).plan((1, 1), (7, 7), cm)
    assert not p.success and p.info["reason"] == "max_iter_exhausted" and p.info["iterations"] == 200


@pytest.mark.parametrize("cls", [RRTPlanner, RRTStarPlanner])
def test_start_equals_goal_and_snapping(cls):
    cm = Costmap.from_grid(np.ones((10, 10), bool))
    p = cls().plan((3.2, 4.4), (3, 4), cm)
    assert p.success and p.cost == 0.0 and p.points.tolist() == [[3.0, 4.0]]
    q = cls(seed=1).plan((0.3, 0.2), (8.6, 7.4), cm)             # snapped to (0,0) -> (9,7)
    assert q.success and q.points[0].tolist() == [0.0, 0.0] and q.points[-1].tolist() == [9.0, 7.0]


@pytest.mark.parametrize("cls", [RRTPlanner, RRTStarPlanner])
def test_full_goal_bias_in_open_space_is_a_straight_line(cls):
    cm = Costmap.from_grid(np.ones((30, 30), bool))
    p = cls(goal_bias=1.0, shortcut=False, max_iter=50).plan((2, 3), (25, 20), cm)
    dist = math.hypot(23, 17)
    assert p.success and p.cost == pytest.approx(dist, abs=1e-9)
    # every waypoint lies on the straight line start -> goal (RRT* may skip collinear intermediate nodes)
    rel = p.points - p.points[0]
    assert np.abs(rel[:, 0] * 17 - rel[:, 1] * 23).max() < 1e-9
    assert len(p) <= math.ceil(dist / 3.0) + 1
    if cls is RRTPlanner:
        assert len(p) == math.ceil(dist / 3.0) + 1                     # root, one node per step, goal


def test_costmap_weights_are_only_a_free_blocked_mask():
    free = np.ones((20, 20), bool)
    cm1 = Costmap.from_grid(free)
    heavy = Costmap(cost=np.where(np.arange(20)[:, None] % 2 == 0, 9.0, 1.0) * np.ones((20, 20)))
    a = RRTPlanner(seed=3).plan((1, 1), (18, 17), cm1)
    b = RRTPlanner(seed=3).plan((1, 1), (18, 17), heavy)
    assert np.array_equal(a.points, b.points)


def test_planners_do_not_mutate_the_costmap():
    cm, s, g = _room_map(902)
    before = cm.cost.copy()
    for planner in (RRTPlanner(seed=1), RRTStarPlanner(seed=1)):
        planner.plan(s, g, cm)
    assert np.array_equal(cm.cost, before) and cm.version == 0


def test_rrt_star_mean_cost_not_worse_than_rrt(suite, runs):
    both = [(a, b, c) for a, b, c in zip(runs["rrt"], runs["rrt_star"], runs["rrt_noshort"])
            if a.success and b.success and c.success]
    assert len(both) >= 40
    rrt = np.mean([a.cost for a, _, _ in both])
    star = np.mean([b.cost for _, b, _ in both])
    raw = np.mean([c.cost for _, _, c in both])
    print(f"mean cost over {len(both)} maps: rrt(shortcut)={rrt:.2f} rrt(raw)={raw:.2f} rrt*={star:.2f}")
    assert star <= rrt                       # against RRT with its default shortcut
    assert star <= raw                       # and against the raw RRT tree path
    assert sum(b.cost <= a.cost + 1e-9 for a, b, _ in both) / len(both) >= 0.7


def test_rrt_star_rewiring_lowers_cost_versus_first_solution(suite, runs):
    solved = [p for p in runs["rrt_star"] if p.success]
    first = np.array([p.info["first_solution_cost"] for p in solved])
    final = np.array([p.cost for p in solved])
    assert (final <= first + 1e-9).all()                         # never worse than the first solution
    improved = final < first - 1e-6
    assert improved.mean() >= 0.9, f"only {improved.sum()}/{len(solved)} improved"
    assert np.mean(1.0 - final / first) >= 0.05
    assert all(p.info["rewires"] > 0 for p in solved)
    # the cost bookkeeping of the tree matches the geometry of the returned polyline (no shortcut)
    for p in solved:
        assert p.info["tree_cost"] == pytest.approx(p.cost, abs=1e-6)
        assert p.info["first_solution_iter"] <= p.info["iterations"]


def test_rrt_star_without_refinement_returns_the_first_solution(suite):
    for k in range(6):
        cm, s, g = suite[k]
        p = RRTStarPlanner(seed=k, refine_iters=0).plan(s, g, cm)
        assert p.success and p.cost == pytest.approx(p.info["first_solution_cost"], abs=1e-9)
        assert p.info["iterations"] == p.info["first_solution_iter"] + 1 or p.info["iterations"] == p.info["first_solution_iter"]
        full = RRTStarPlanner(seed=k, refine_iters=None).plan(s, g, cm)
        assert full.cost <= p.cost + 1e-9 and full.info["iterations"] >= p.info["iterations"]


# ====================================================================================================================
# CBS: independent verification and an exhaustive reference
# ====================================================================================================================
def _cells_of(path):
    return [(int(x), int(y)) for x, y in path.points]


def _verify_solution(cm, starts, goals, paths):
    """Independent check: endpoints, unit moves on free cells, no vertex or swap conflicts (goals stay occupied)."""
    n = len(starts)
    assert len(paths) == n
    seqs = []
    for a, p in enumerate(paths):
        assert p.success
        cells = _cells_of(p)
        assert cells[0] == tuple(starts[a]) and cells[-1] == tuple(goals[a])
        assert p.cost == len(cells) - 1 and p.info["arrival"] == len(cells) - 1
        for c, d in zip(cells[:-1], cells[1:]):
            assert abs(c[0] - d[0]) + abs(c[1] - d[1]) <= 1
        for c in cells:
            assert cm.is_free(*c)
        seqs.append(cells)
    horizon = max(len(s) for s in seqs)
    at = lambda a, t: seqs[a][min(t, len(seqs[a]) - 1)]     # noqa: E731  (agents stay on their final cell)
    for t in range(horizon + 1):
        for a, b in itertools.combinations(range(n), 2):
            assert at(a, t) != at(b, t), f"vertex conflict agents {a},{b} t={t}"
            assert not (at(a, t) == at(b, t + 1) and at(a, t + 1) == at(b, t) and at(a, t) != at(a, t + 1)), \
                f"swap conflict agents {a},{b} t={t}"
    return sum(len(s) - 1 for s in seqs)


def _exhaustive_soc(free, starts, goals):
    """Optimal sum of costs by Dijkstra over (joint position, set of agents declared finished).

    An unfinished agent may take any of the 5 moves and pays 1 per step; an agent standing on its goal may be declared
    finished (free), after which it stays put forever. Vertex and swap conflicts are forbidden. Returns None if unsolvable.
    """
    h, w = free.shape
    nbrs = {}
    for y in range(h):
        for x in range(w):
            if free[y, x]:
                nbrs[(x, y)] = [(x, y)] + [(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                                          if 0 <= x + dx < w and 0 <= y + dy < h and free[y + dy, x + dx]]
    n = len(starts)
    full = (1 << n) - 1
    goals = [tuple(g) for g in goals]

    def closures(pos, mask):
        cand = [a for a in range(n) if not (mask >> a) & 1 and pos[a] == goals[a]]
        for r in range(len(cand) + 1):
            for sub in itertools.combinations(cand, r):
                m = mask
                for a in sub:
                    m |= 1 << a
                yield m

    start = tuple(tuple(s) for s in starts)
    best = {}
    heap = []
    for m in closures(start, 0):
        best[(start, m)] = 0
        heapq.heappush(heap, (0, start, m))
    while heap:
        cost, pos, mask = heapq.heappop(heap)
        if best.get((pos, mask), math.inf) < cost:
            continue
        if mask == full:
            return cost
        step = n - bin(mask).count("1")
        options = [[pos[a]] if (mask >> a) & 1 else nbrs[pos[a]] for a in range(n)]
        for new in itertools.product(*options):
            if len(set(new)) < n:
                continue
            if any(new[a] == pos[b] and new[b] == pos[a] and new[a] != pos[a]
                   for a, b in itertools.combinations(range(n), 2)):
                continue
            for m in closures(new, mask):
                key = (new, m)
                if cost + step < best.get(key, math.inf):
                    best[key] = cost + step
                    heapq.heappush(heap, (cost + step, new, m))
    return None


def _grid_from_rows(rows):
    """``'#'`` blocked, anything else free; returns (Costmap, bool free mask)."""
    free = np.array([[c != "#" for c in row] for row in rows])
    return Costmap.from_grid(free), free


def _tiny_instance(rng, h, w, n, n_blocked):
    while True:
        free = np.ones((h, w), bool)
        cells = [(x, y) for y in range(h) for x in range(w)]
        for i in rng.choice(len(cells), n_blocked, replace=False):
            free[cells[i][1], cells[i][0]] = False
        open_cells = [c for c in cells if free[c[1], c[0]]]
        if len(open_cells) < n + 1:
            continue
        starts = [open_cells[i] for i in rng.choice(len(open_cells), n, replace=False)]
        goals = [open_cells[i] for i in rng.choice(len(open_cells), n, replace=False)]
        if all(_bfs_distance(free, s, g) is not None for s, g in zip(starts, goals)):
            return free, starts, goals


def test_tiny_random_instances_match_exhaustive_search():
    rng = np.random.default_rng(2024)
    planner = CBSPlanner(max_expansions=2000, max_time=20.0)
    solved = unsolvable = gave_up = 0
    counts = {2: 0, 3: 0}
    t0 = time.perf_counter()
    for n, h, w, blocked, trials in ((2, 4, 4, 3, 90), (2, 3, 4, 2, 50), (3, 4, 4, 2, 30), (3, 3, 4, 1, 24), (3, 4, 4, 3, 16)):
        for _ in range(trials):
            free, starts, goals = _tiny_instance(rng, h, w, n, blocked)
            cm = Costmap.from_grid(free)
            want = _exhaustive_soc(free, starts, goals)
            paths = planner.plan_multi(starts, goals, cm)
            if want is None:
                # an unsolvable instance must never produce a plan; CBS gives up on a limit
                assert paths is None and planner.last_info["reason"] in ("max_expansions", "no_solution")
                unsolvable += 1
                continue
            if paths is None:
                # a solvable instance may exceed the expansion budget (CBS is exponential in the cost gap) but must
                # never be declared empty by the search itself
                assert planner.last_info["reason"] == "max_expansions", (free, starts, goals, planner.last_info)
                gave_up += 1
                continue
            got = _verify_solution(cm, starts, goals, paths)
            assert got == want, f"CBS {got} vs exhaustive {want}: {starts} -> {goals}\n{free.astype(int)}"
            assert planner.last_info["sum_of_costs"] == want
            solved += 1
            counts[n] += 1
    print(f"exhaustive comparison: {solved} equal to the optimum {counts}, {gave_up} over budget, "
          f"{unsolvable} unsolvable, {time.perf_counter() - t0:.1f}s")
    assert counts[2] >= 100 and counts[3] >= 40
    assert gave_up <= 0.05 * (solved + gave_up)


def test_lower_bound_and_conflict_free_case():
    cm = Costmap.from_grid(np.ones((6, 6), bool))
    starts, goals = [(0, 0), (0, 2), (0, 4)], [(5, 0), (5, 2), (5, 4)]
    planner = CBSPlanner()
    paths = planner.plan_multi(starts, goals, cm)
    assert _verify_solution(cm, starts, goals, paths) == 15 and planner.last_info["expansions"] == 0
    assert all(p.info["moves"] == 5 for p in paths)


def test_corridor_swap_needs_a_side_pocket():
    # 1-wide corridor along the bottom row with a pocket above the middle cell
    rows = ["###.###",
            "......."]
    cm, free = _grid_from_rows(rows)
    starts, goals = [(0, 1), (6, 1)], [(6, 1), (0, 1)]
    planner = CBSPlanner()
    paths = planner.plan_multi(starts, goals, cm)
    assert paths is not None
    soc = _verify_solution(cm, starts, goals, paths)
    assert soc == _exhaustive_soc(free, starts, goals) == 15          # 6 + 6 + one wait + enter/leave the pocket
    assert any((3, 0) in _cells_of(p) for p in paths)                 # somebody really uses the pocket
    assert planner.last_info["reason"] is None and planner.last_info["solved"]
    # the same swap without the pocket is impossible: CBS must give up with a reason, not return a plan
    no_pocket, _ = _grid_from_rows(["#######", "......."])
    assert CBSPlanner(max_expansions=200).plan_multi(starts, goals, no_pocket) is None


def test_crossing_junction():
    plus = ["#.#",
            "...",
            "#.#"]
    cm, free = _grid_from_rows(plus)
    # two agents crossing through the single junction cell: one waits a step
    starts, goals = [(0, 1), (1, 0)], [(2, 1), (1, 2)]
    paths = CBSPlanner().plan_multi(starts, goals, cm)
    assert _verify_solution(cm, starts, goals, paths) == 5 == _exhaustive_soc(free, starts, goals)
    # four agents that all have to swap through the junction are stuck (no goal cell is ever free): no plan
    s4, g4 = [(0, 1), (2, 1), (1, 0), (1, 2)], [(2, 1), (0, 1), (1, 2), (1, 0)]
    assert _exhaustive_soc(free, s4, g4) is None
    assert CBSPlanner(max_expansions=150).plan_multi(s4, g4, cm) is None
    # two agents crossing through the centre of a bigger cross: one has to wait a step
    big = ["##.##",
           "##.##",
           ".....",
           "##.##",
           "##.##"]
    cm2, free2 = _grid_from_rows(big)
    s2, g2 = [(0, 2), (2, 0)], [(4, 2), (2, 4)]
    p2 = CBSPlanner().plan_multi(s2, g2, cm2)
    assert _verify_solution(cm2, s2, g2, p2) == 9 == _exhaustive_soc(free2, s2, g2)
    # four agents through the big junction: conflict-free and optimal against the exhaustive search
    s4, g4 = [(0, 2), (4, 2), (2, 0), (2, 4)], [(4, 2), (0, 2), (2, 4), (2, 0)]
    p4 = CBSPlanner().plan_multi(s4, g4, cm2)
    assert p4 is not None
    _verify_solution(cm2, s4, g4, p4)


def test_goals_that_coincide_with_other_agents_starts():
    open_map = Costmap.from_grid(np.ones((1, 6), bool))
    planner = CBSPlanner()
    # a's goal is b's start and b moves away in the same direction: nobody waits
    paths = planner.plan_multi([(0, 0), (2, 0)], [(2, 0), (5, 0)], open_map)
    assert _verify_solution(open_map, [(0, 0), (2, 0)], [(2, 0), (5, 0)], paths) == 2 + 3
    # rotation of four agents on a 2x2 ring (every goal is somebody's start)
    ring = Costmap.from_grid(np.ones((2, 2), bool))
    starts, goals = [(0, 0), (1, 0), (1, 1), (0, 1)], [(1, 0), (1, 1), (0, 1), (0, 0)]
    assert _verify_solution(ring, starts, goals, planner.plan_multi(starts, goals, ring)) == 4
    # the goal is occupied by an agent that is already parked on its own goal: the parked agent has to leave and return
    rows = ["###.###",
            "......."]
    cm, free = _grid_from_rows(rows)
    starts, goals = [(0, 1), (3, 1)], [(6, 1), (3, 1)]
    paths = planner.plan_multi(starts, goals, cm)
    soc = _verify_solution(cm, starts, goals, paths)
    assert soc == _exhaustive_soc(free, starts, goals) and soc > 6
    assert paths[1].cost > 0                                               # the parked agent had to move
    # the same without a pocket cannot be solved
    assert CBSPlanner(max_expansions=200).plan_multi(starts, goals, _grid_from_rows(["#######", "......."])[0]) is None


def test_path_convention_rows_per_time_step_and_wait_moves():
    cm, _ = _grid_from_rows(["###.###", "......."])
    starts, goals = [(0, 1), (6, 1)], [(6, 1), (0, 1)]
    paths = CBSPlanner().plan_multi(starts, goals, cm)
    for p in paths:
        assert p.points.shape == (int(p.cost) + 1, 2)
        assert p.info["arrival"] == p.cost and p.info["moves"] <= p.cost
    waits = [int(p.cost - p.info["moves"]) for p in paths]
    assert sum(waits) >= 1                                                 # somebody waits at least once
    assert len({len(p) for p in paths}) == 2                               # not padded to a common length
    parked = CBSPlanner().plan_multi([(2, 1)], [(2, 1)], cm)
    assert len(parked[0]) == 1 and parked[0].cost == 0.0


def test_invalid_instances_raise_value_error():
    free = np.ones((5, 5), bool)
    free[2, 2] = False
    cm = Costmap.from_grid(free)
    planner = CBSPlanner()
    with pytest.raises(ValueError):
        planner.plan_multi([(2, 2), (0, 0)], [(4, 4), (4, 0)], cm)         # blocked start
    with pytest.raises(ValueError):
        planner.plan_multi([(0, 0), (1, 0)], [(4, 4), (2, 2)], cm)         # blocked goal
    with pytest.raises(ValueError):
        planner.plan_multi([(0, 0), (9, 0)], [(4, 4), (4, 0)], cm)         # start outside the map
    with pytest.raises(ValueError):
        planner.plan_multi([(0, 0), (1, 0)], [(4, 4), (5, 5)], cm)         # goal outside the map
    with pytest.raises(ValueError):
        planner.plan_multi([(0, 0), (0.2, 0.3)], [(4, 4), (4, 0)], cm)     # duplicate starts after snapping
    with pytest.raises(ValueError):
        planner.plan_multi([(0, 0), (1, 0)], [(4, 4), (4.1, 3.9)], cm)     # duplicate goals
    with pytest.raises(ValueError):
        planner.plan_multi([(0, 0), (1, 0)], [(4, 4)], cm)                 # length mismatch
    assert planner.plan_multi([], [], cm) == []


def test_limits_return_none_with_reason():
    swap = ["#######", "......."]
    cm, _ = _grid_from_rows(swap)
    starts, goals = [(0, 1), (6, 1)], [(6, 1), (0, 1)]
    planner = CBSPlanner(max_expansions=25)
    assert planner.plan_multi(starts, goals, cm) is None
    assert planner.last_info["reason"] == "max_expansions" and planner.last_info["expansions"] == 25
    assert not planner.last_info["solved"]
    # per-call override beats the constructor value
    assert planner.plan_multi(starts, goals, cm, max_expansions=7) is None and planner.last_info["expansions"] == 7
    # zero expansions: a conflict-free root still solves, a conflicting one does not
    assert CBSPlanner(max_expansions=0).plan_multi([(0, 1)], [(6, 1)], cm) is not None
    assert CBSPlanner(max_expansions=0).plan_multi(starts, goals, cm) is None
    # the time limit
    timed = CBSPlanner()
    assert timed.plan_multi(starts, goals, cm, max_time=1e-9) is None
    assert timed.last_info["reason"] == "max_time"
    slow = CBSPlanner(max_time=0.05)
    t = time.perf_counter()
    assert slow.plan_multi(starts, goals, cm) is None and slow.last_info["reason"] == "max_time"
    assert time.perf_counter() - t < 3.0
    # an unreachable goal is reported, not raised
    walled = np.ones((5, 5), bool)
    walled[:, 2] = False
    unreachable = CBSPlanner()
    assert unreachable.plan_multi([(0, 0)], [(4, 4)], Costmap.from_grid(walled)) is None
    assert unreachable.last_info["reason"] == "unreachable" and unreachable.last_info["unreachable_agent"] == 0


def _six_agent_instances():
    """Adversarial layouts on an empty 8x8 grid plus 21 random ones (0 / 10 / 15 % obstacles); each is (free, starts, goals)."""
    empty = np.ones((8, 8), bool)
    yield empty, [(0, y) for y in range(6)], [(7, y) for y in range(5, -1, -1)]              # mirrored columns
    yield empty, [(0, 0), (0, 1), (0, 2), (7, 0), (7, 1), (7, 2)], [(7, 0), (7, 1), (7, 2), (0, 0), (0, 1), (0, 2)]
    yield empty, [(3, 3), (4, 3), (3, 4), (4, 4), (2, 3), (5, 4)], [(4, 4), (3, 4), (4, 3), (3, 3), (5, 4), (2, 3)]
    rng = np.random.default_rng(11)
    for k in range(21):
        density = (0.0, 0.10, 0.15)[k % 3]
        while True:
            free = rng.random((8, 8)) > density
            open_cells = [(x, y) for y in range(8) for x in range(8) if free[y, x]]
            if len(open_cells) < 20:
                continue
            starts = [open_cells[i] for i in rng.choice(len(open_cells), 6, replace=False)]
            goals = [open_cells[i] for i in rng.choice(len(open_cells), 6, replace=False)]
            if all(_bfs_distance(free, s, g) is not None for s, g in zip(starts, goals)):
                break
        yield free, starts, goals


def test_six_agents_on_8x8_within_a_few_seconds():
    planner = CBSPlanner(max_time=20.0)
    times, expansions = [], []
    for free, starts, goals in _six_agent_instances():
        cm = Costmap.from_grid(free)
        t0 = time.perf_counter()
        paths = planner.plan_multi(starts, goals, cm)
        times.append(time.perf_counter() - t0)
        expansions.append(planner.last_info["expansions"])
        assert paths is not None, planner.last_info
        soc = _verify_solution(cm, starts, goals, paths)
        assert soc >= sum(_bfs_distance(free, s, g) for s, g in zip(starts, goals))     # never below the independent bound
        assert planner.last_info["sum_of_costs"] == soc
    print(f"6 agents on 8x8, {len(times)} instances: max {max(times):.2f}s, total {sum(times):.2f}s, "
          f"max expansions {max(expansions)}")
    assert len(times) == 24 and max(times) < 5.0 and sum(times) < 15.0


def test_cbs_is_deterministic():
    free = np.ones((6, 6), bool)
    free[2, 1:5] = False
    cm = Costmap.from_grid(free)
    starts, goals = [(0, 0), (5, 0), (0, 5), (5, 5)], [(5, 5), (0, 5), (5, 0), (0, 0)]
    a = CBSPlanner().plan_multi(starts, goals, cm)
    b = CBSPlanner().plan_multi(starts, goals, cm)
    assert a is not None and all(np.array_equal(x.points, y.points) for x, y in zip(a, b))


# ====================================================================================================================
# CBS single-agent plan()
# ====================================================================================================================
def _dijkstra_entering_cost(cost, s, g):
    h, w = cost.shape
    best = {s: 0.0}
    heap = [(0.0, s)]
    while heap:
        c, (x, y) = heapq.heappop(heap)
        if best.get((x, y), math.inf) < c:
            continue
        if (x, y) == g:
            return c
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            a, b = x + dx, y + dy
            if 0 <= a < w and 0 <= b < h and np.isfinite(cost[b, a]):
                nc = c + float(cost[b, a])
                if nc < best.get((a, b), math.inf):
                    best[(a, b)] = nc
                    heapq.heappush(heap, (nc, (a, b)))
    return None


def test_single_agent_plan_is_a_shortest_path_including_weights():
    rng = np.random.default_rng(5)
    planner = CBSPlanner()
    checked = 0
    for k in range(40):
        cost = np.where(rng.random((12, 12)) < 0.25, np.inf, 1.0 + 3.0 * (rng.random((12, 12)) < 0.3) * rng.random((12, 12)))
        if k % 2 == 0:
            cost[np.isfinite(cost)] = 1.0
        cm = Costmap(cost=cost)
        free = np.argwhere(np.isfinite(cm.cost))
        s = tuple(int(v) for v in free[rng.integers(len(free))][::-1])
        g = tuple(int(v) for v in free[rng.integers(len(free))][::-1])
        want = _dijkstra_entering_cost(cm.cost, s, g)
        p = planner.plan(s, g, cm)
        if want is None:
            assert not p.success and p.info["reason"] == "no_path"
            continue
        assert p.success and p.cost == pytest.approx(want, rel=1e-6)
        cells = _cells_of(p)
        assert cells[0] == s and cells[-1] == g
        assert all(abs(a[0] - b[0]) + abs(a[1] - b[1]) == 1 for a, b in zip(cells[:-1], cells[1:]))
        assert all(cm.is_free(*c) for c in cells)
        checked += 1
    assert checked >= 25
    both = planner.plan_multi([(0, 0)], [(3, 3)], Costmap.from_grid(np.ones((5, 5), bool)))
    assert both[0].cost == planner.plan((0, 0), (3, 3), Costmap.from_grid(np.ones((5, 5), bool))).cost == 6.0


# ====================================================================================================================
# CBS low level against a time-expanded breadth-first search
# ====================================================================================================================
def _spacetime_bfs(free, start, goal, vertex, edge, goal_block, horizon):
    """Smallest arrival time at ``goal`` such that no vertex constraint on ``goal`` applies at or after it."""
    h, w = free.shape
    frontier = {start}
    for t in range(horizon + 1):
        if goal in frontier and t > goal_block:
            return t
        nxt = set()
        for (x, y) in frontier:
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = x + dx, y + dy
                if not (0 <= a < w and 0 <= b < h and free[b, a]):
                    continue
                if (a, b, t + 1) in vertex or ((x, y), (a, b), t) in edge:
                    continue
                nxt.add((a, b))
        frontier = nxt
    return None


def test_low_level_search_is_optimal_under_random_constraints():
    cbs_mod = importlib.import_module("planners.global.cbs")
    rng = np.random.default_rng(8)
    dirs = {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}
    compared = with_goal_block = 0
    for _ in range(150):
        h, w = int(rng.integers(3, 6)), int(rng.integers(3, 6))
        free = rng.random((h, w)) > 0.2
        cells = [(x, y) for y in range(h) for x in range(w) if free[y, x]]
        if len(cells) < 3:
            continue
        i, j = rng.choice(len(cells), 2, replace=False)
        start, goal = cells[i], cells[j]
        if _bfs_distance(free, start, goal) is None:
            continue
        n_cells = h * w
        vertex, edge = set(), set()
        for _ in range(int(rng.integers(0, 14))):
            t = int(rng.integers(1, 9))
            c = cells[int(rng.integers(len(cells)))]
            if rng.random() < 0.6 and (c != start or t > 0):
                vertex.add((c[0], c[1], t))
            else:
                d = list(dirs)[int(rng.integers(4))]
                nb = (c[0] + d[0], c[1] + d[1])
                if 0 <= nb[0] < w and 0 <= nb[1] < h and free[nb[1], nb[0]]:
                    edge.add((c, nb, t - 1))
        goal_block = max([t for (x, y, t) in vertex if (x, y) == goal], default=-1)
        keys = [((t * n_cells + y * w + x) << 3) for (x, y, t) in vertex]
        keys += [((((t * n_cells) + c[1] * w + c[0]) << 3) | (1 + dirs[(nb[0] - c[0], nb[1] - c[1])]))
                 for (c, nb, t) in edge]
        tmax = max([t for (_, _, t) in vertex] + [t for (_, _, t) in edge] + [0])
        horizon = tmax + 2 * n_cells
        hgoal = cbs_mod._bfs_dist(free.reshape(-1), w, h, goal[1] * w + goal[0])
        others = np.full((1, 1), -1, np.int32)
        path, _ = cbs_mod._low_level(free.reshape(-1), w, h, start[1] * w + start[0], goal[1] * w + goal[0], hgoal,
                                     np.sort(np.array(keys, dtype=np.int64)), goal_block, others, 0, horizon)
        want = _spacetime_bfs(free, start, goal, vertex, edge, goal_block, horizon)
        if want is None:
            assert path.size == 0
            continue
        assert path.size == want + 1, (start, goal, vertex, edge, path, want)
        cells_t = [(int(c % w), int(c // w)) for c in path]
        assert cells_t[0] == start and cells_t[-1] == goal
        for t, (a, b) in enumerate(zip(cells_t[:-1], cells_t[1:])):
            assert abs(a[0] - b[0]) + abs(a[1] - b[1]) <= 1 and (b[0], b[1], t + 1) not in vertex and (a, b, t) not in edge
        compared += 1
        with_goal_block += goal_block >= 0
    assert compared >= 100 and with_goal_block >= 15
