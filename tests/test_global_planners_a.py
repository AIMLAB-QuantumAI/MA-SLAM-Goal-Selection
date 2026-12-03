"""A*, Dijkstra and flow-field planners (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 2): optimality against a brute-force reference, path validity,
failure handling, the traversable-cost domain, determinism, batch/parallel equivalence (single-search and chunked paths
included), cache behaviour, pickling and the flow-field speed claim."""
import copy
import gc
import heapq
import math
import pickle
import sys
import time
import warnings

import numba
import numpy as np
import pytest

import planners
from planners.global_planners import AStarPlanner, BaseGlobalPlanner, DijkstraPlanner, FlowFieldPlanner
from planners.types import Costmap

SQRT2 = math.sqrt(2.0)
INF = float("inf")
ALL_CLASSES = (AStarPlanner, DijkstraPlanner, FlowFieldPlanner)
_NB = ((0, -1), (1, 0), (0, 1), (-1, 0), (1, -1), (1, 1), (-1, 1), (-1, -1))


# ---------------------------------------------------------------------------------------------------------------------
# Brute-force references, written independently of the planners (plain Python, dict/list based)
# ---------------------------------------------------------------------------------------------------------------------
def _free(cost, x, y):
    return 0 <= y < cost.shape[0] and 0 <= x < cost.shape[1] and math.isfinite(float(cost[y, x]))


def _moves(cost, x, y, conn):
    """Legal moves ``(nx, ny, step)`` from ``(x, y)``: 4 or 8 neighbours, diagonal only if it does not cut a corner."""
    out = []
    for k in range(conn):
        dx, dy = _NB[k]
        nx, ny = x + dx, y + dy
        if not _free(cost, nx, ny):
            continue
        if k >= 4:
            if not (_free(cost, nx, y) and _free(cost, x, ny)):
                continue
            out.append((nx, ny, SQRT2))
        else:
            out.append((nx, ny, 1.0))
    return out


def ref_cost(cost, s, g, conn):
    """Cheapest cost from ``s`` to ``g`` (sum over entered cells, start excluded) by heapq Dijkstra; ``inf`` if none."""
    best = {s: 0.0}
    heap = [(0.0, s)]
    while heap:
        d, (x, y) = heapq.heappop(heap)
        if d > best.get((x, y), INF):
            continue
        if (x, y) == g:
            return d
        for nx, ny, step in _moves(cost, x, y, conn):
            nd = d + step * float(cost[ny, nx])
            if nd < best.get((nx, ny), INF):
                best[(nx, ny)] = nd
                heapq.heappush(heap, (nd, (nx, ny)))
    return INF


def ref_field(cost, g, conn):
    """Cost-to-go field by Bellman-Ford style relaxation to a fixpoint (no heap, so independent of ``ref_cost``)."""
    H, W = cost.shape
    d = np.full((H, W), INF)
    if not _free(cost, *g):
        return d
    d[g[1], g[0]] = 0.0
    changed = True
    while changed:
        changed = False
        for y in range(H):
            for x in range(W):
                if not _free(cost, x, y):
                    continue
                for nx, ny, step in _moves(cost, x, y, conn):
                    cand = d[ny, nx] + step * float(cost[ny, nx])
                    if cand < d[y, x] - 1e-12:
                        d[y, x] = cand
                        changed = True
    return d


def bfs_field(free, g):
    """4-connected BFS distance to ``g`` over a boolean free mask (``inf`` where unreachable)."""
    H, W = free.shape
    d = np.full((H, W), INF)
    if not free[g[1], g[0]]:
        return d
    d[g[1], g[0]] = 0
    queue = [g]
    for x, y in queue:
        for dx, dy in _NB[:4]:
            nx, ny = x + dx, y + dy
            if 0 <= nx < W and 0 <= ny < H and free[ny, nx] and d[ny, nx] == INF:
                d[ny, nx] = d[y, x] + 1
                queue.append((nx, ny))
    return d


def ref_search_pops(free, s, g, manhattan):
    """Pops of a lazy-deletion heapq search on a 4-connected unit map, in the planners' documented order (f, h, flat index).

    Returns ``(pops until the goal was popped or the queue ran dry, goal reached)``; ``manhattan=False`` is Dijkstra.
    """
    H, W = free.shape

    def h(x, y):
        return abs(x - g[0]) + abs(y - g[1]) if manhattan else 0

    best = {s: 0}
    heap = [(h(*s), h(*s), s[1] * W + s[0], 0)]
    pops = 0
    while heap:
        _, _, idx, gv = heapq.heappop(heap)
        x, y = idx % W, idx // W
        if gv > best[(x, y)]:
            continue
        pops += 1
        if (x, y) == g:
            return pops, True
        for dx, dy in _NB[:4]:
            nx, ny = x + dx, y + dy
            if 0 <= nx < W and 0 <= ny < H and free[ny, nx] and gv + 1 < best.get((nx, ny), INF):
                best[(nx, ny)] = gv + 1
                heapq.heappush(heap, (gv + 1 + h(nx, ny), h(nx, ny), ny * W + nx, gv + 1))
    return pops, False


def random_cost_map(rng, kind):
    """Random small map. ``kind``: ``unit``, ``int`` weights 1..5, ``float`` weights 1..5, ``sub`` weights 0.25..1.5."""
    H, W = int(rng.integers(2, 13)), int(rng.integers(2, 13))
    density = rng.uniform(0.0, 0.45)
    if kind == "unit":
        cost = np.ones((H, W))
    elif kind == "int":
        cost = rng.integers(1, 6, size=(H, W)).astype(float)
    elif kind == "float":
        cost = 1.0 + 4.0 * rng.random((H, W))
    else:
        cost = 0.25 + 1.25 * rng.random((H, W))
    cost[rng.random((H, W)) < density] = INF
    return cost.astype(np.float32)


def random_endpoints(rng, cost):
    """Two cells, mostly free, sometimes arbitrary (so blocked endpoints are exercised)."""
    H, W = cost.shape
    free = np.argwhere(np.isfinite(cost))
    pts = []
    for _ in range(2):
        if len(free) and rng.random() < 0.9:
            y, x = free[int(rng.integers(len(free)))]
        else:
            y, x = int(rng.integers(H)), int(rng.integers(W))
        pts.append((int(x), int(y)))
    return pts[0], pts[1]


def assert_valid_path(cost, path, s, g, conn):
    """Endpoints, integer cells, legal adjacent steps over finite cells, no repeats, cost equal to the entered-cell sum."""
    assert path.success
    pts = path.points
    assert pts.ndim == 2 and pts.shape[1] == 2 and pts.dtype == np.float64
    assert np.array_equal(pts, np.round(pts))
    assert (pts[0] == s).all() and (pts[-1] == g).all()
    assert len({tuple(p) for p in pts.tolist()}) == len(pts)
    total = 0.0
    for a, b in zip(pts[:-1].astype(int), pts[1:].astype(int)):
        dx, dy = b[0] - a[0], b[1] - a[1]
        assert _free(cost, int(b[0]), int(b[1]))
        if abs(dx) + abs(dy) == 1:
            step = 1.0
        else:
            assert conn == 8 and abs(dx) == 1 and abs(dy) == 1
            assert _free(cost, int(b[0]), int(a[1])) and _free(cost, int(a[0]), int(b[1])), "corner cut"
            step = SQRT2
        total += step * float(cost[b[1], b[0]])
    assert path.cost == pytest.approx(total, rel=1e-9, abs=1e-9)


def make(cls, conn=4, **kw):
    return cls(connectivity=conn, **kw)


# ---------------------------------------------------------------------------------------------------------------------
# Optimality on random maps
# ---------------------------------------------------------------------------------------------------------------------
N_MAPS = 240


@pytest.mark.parametrize("conn", [4, 8])
def test_optimal_cost_equals_brute_force_on_random_maps(conn):
    heuristics = ["euclid", "octile"] + (["manhattan"] if conn == 4 else [])
    astars = [make(AStarPlanner, conn)] + [make(AStarPlanner, conn, heuristic=h) for h in heuristics]
    dijkstra, flow = make(DijkstraPlanner, conn), make(FlowFieldPlanner, conn)
    kinds = ["unit", "int", "float"]
    rng = np.random.default_rng(1234 + conn)
    reachable = unreachable = 0
    for i in range(N_MAPS):
        cost = random_cost_map(rng, kinds[i % 3])
        cm = Costmap(cost, version=i)
        s, g = random_endpoints(rng, cost)
        expected = ref_cost(cost, s, g, conn) if _free(cost, *s) and _free(cost, *g) else None
        for planner in astars + [dijkstra, flow]:
            path = planner.plan(s, g, cm)
            if expected is None:
                assert not path.success and path.info["reason"] in ("start_blocked", "goal_blocked")
            elif math.isinf(expected):
                assert not path.success and path.cost == INF and path.info["reason"] == "unreachable"
            else:
                assert_valid_path(cost, path, s, g, conn)
                assert path.cost == pytest.approx(expected, rel=1e-9, abs=1e-9), (planner.name, i, s, g)
        if expected is not None:
            reachable += math.isfinite(expected)
            unreachable += math.isinf(expected)
    assert reachable >= 120 and unreachable >= 10, (reachable, unreachable)  # the test is not vacuous


@pytest.mark.parametrize("conn", [4, 8])
def test_optimal_with_costs_below_one(conn):
    """The spec promises costs >= 1, but the heuristic is scaled so sub-unit costs stay optimal too."""
    rng = np.random.default_rng(99 + conn)
    for cls in (AStarPlanner, DijkstraPlanner):
        planner = make(cls, conn)
        for i in range(60):
            cost = random_cost_map(rng, "sub")
            s, g = random_endpoints(rng, cost)
            if not (_free(cost, *s) and _free(cost, *g)):
                continue
            expected = ref_cost(cost, s, g, conn)
            path = planner.plan(s, g, Costmap(cost))
            assert path.success == math.isfinite(expected)
            if path.success:
                assert path.cost == pytest.approx(expected, rel=1e-9)


@pytest.mark.parametrize("conn", [4, 8])
def test_optimal_on_larger_sparse_maps(conn):
    """Long routes on 30x50 / 60x80 maps with 3-8% obstacles. An overestimating heuristic (e.g. Manhattan while diagonal
    moves exist) returns detours here in 25-50 % of the cases; on the tiny maps above it hides."""
    rng = np.random.default_rng(600 + conn)
    heuristics = ["euclid", "octile"] + (["manhattan"] if conn == 4 else [])
    planners_ = [make(AStarPlanner, conn)] + [make(AStarPlanner, conn, heuristic=h) for h in heuristics]
    planners_ += [make(DijkstraPlanner, conn), make(FlowFieldPlanner, conn)]
    reachable = 0
    for i in range(24):
        H, W = ((30, 50), (60, 80))[i % 2]
        cost = np.ones((H, W)) if i % 3 else 1.0 + 2.0 * rng.random((H, W))       # two thirds unit cost
        cost[rng.random((H, W)) < rng.uniform(0.03, 0.08)] = INF
        cm = Costmap(cost, version=i)
        free = np.argwhere(np.isfinite(cm.cost))
        while True:
            (sy, sx), (gy, gx) = free[int(rng.integers(len(free)))], free[int(rng.integers(len(free)))]
            if abs(sx - gx) + abs(sy - gy) >= 20:
                break
        s, g = (int(sx), int(sy)), (int(gx), int(gy))
        expected = ref_cost(cm.cost, s, g, conn)
        for planner in planners_:
            path = planner.plan(s, g, cm)
            assert path.success == math.isfinite(expected), (planner.name, i)
            if path.success:
                assert path.cost == pytest.approx(expected, rel=1e-9), (planner.name, getattr(planner, "heuristic", ""), i)
        reachable += math.isfinite(expected)
    assert reachable >= 20, reachable


def test_heuristics_are_admissible_and_tight_on_open_maps():
    """Direct property of the heuristic kernel against exact open-map cost-to-go (Dijkstra field, no heuristic involved):
    never above the true cost, and equal to it for manhattan (4-connected) and octile (8-connected)."""
    astar_module = sys.modules[AStarPlanner.__module__]
    n = 17
    cm = Costmap(np.ones((n, n)))
    goal = (n // 2, n // 2)                                       # all sign combinations of dx, dy
    for conn, name, tight in ((4, "manhattan", True), (8, "octile", True), (4, "euclid", False), (8, "euclid", False)):
        code = astar_module.HEURISTIC_CODES[name]
        true = DijkstraPlanner(connectivity=conn).cost_to_go(goal, cm).astype(np.float64)
        for y in range(n):
            for x in range(n):
                h = astar_module._heuristic(x, y, goal[0], goal[1], code, 1.0)
                assert h <= true[y, x] * (1 + 1e-6) + 1e-9, (name, conn, x, y)
                if tight:
                    assert h == pytest.approx(true[y, x], rel=1e-6), (name, conn, x, y)
    assert astar_module._heuristic(3, 4, 0, 0, astar_module.HEURISTIC_CODES["octile"], 0.5) == pytest.approx(0.5 * (1 + 3 * SQRT2))


def test_unit_cost_four_connected_equals_bfs_distance():
    rng = np.random.default_rng(7)
    astar, flow = AStarPlanner(), FlowFieldPlanner()
    for i in range(80):
        cost = random_cost_map(rng, "unit")
        cm = Costmap(cost, version=i)
        s, g = random_endpoints(rng, cost)
        if not (_free(cost, *s) and _free(cost, *g)):
            continue
        d = bfs_field(np.isfinite(cost), g)[s[1], s[0]]
        for planner in (astar, flow):
            path = planner.plan(s, g, cm)
            assert path.success == math.isfinite(d)
            if path.success:
                assert path.cost == d and len(path) == d + 1


def test_matches_legacy_env_a_star_on_unit_maps():
    """The frozen legacy env's A* is the oracle for the 4-connected unit-cost case (used by the old env)."""
    from tests.legacy_env_reference import a_star_numba

    rng = np.random.default_rng(11)
    planner = AStarPlanner()
    checked = 0
    for _ in range(60):
        H, W = 25, 40
        free = rng.random((H, W)) > rng.uniform(0.05, 0.4)
        pts = np.argwhere(free)
        (sy, sx), (gy, gx) = pts[int(rng.integers(len(pts)))], pts[int(rng.integers(len(pts)))]
        legacy = a_star_numba(int(sx), int(sy), int(gx), int(gy), free.astype(np.int8), W, H)
        path = planner.plan((sx, sy), (gx, gy), Costmap.from_grid(free))
        assert path.success == (len(legacy) > 0)
        if path.success:
            assert path.cost == len(legacy) - 1
            checked += 1
    assert checked >= 30


# ---------------------------------------------------------------------------------------------------------------------
# Cost model, connectivity and options
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_path_cost_charges_entered_cells_not_the_start(cls):
    cm = Costmap(np.array([[9.0, 2.0, 3.0]]))
    path = cls().plan((0, 0), (2, 0), cm)
    assert path.points.tolist() == [[0, 0], [1, 0], [2, 0]] and path.cost == 5.0
    back = cls().plan((2, 0), (0, 0), cm)  # entering the expensive cell last
    assert back.cost == 11.0


@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_weighted_map_prefers_the_cheaper_detour(cls):
    cost = np.ones((3, 5))
    cost[1, :] = 10.0
    cost[1, 0] = 1.0  # cheap gap on the left edge, the rest of the middle row is expensive
    cm = Costmap(cost)
    path = cls().plan((4, 0), (4, 2), cm)
    assert path.cost == 10.0 == ref_cost(cm.cost, (4, 0), (4, 2), 4)  # 4 left + 2 down + 4 right beats 10 + 1 straight down
    assert (path.points[:, 0] == 0).any()


@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_eight_connectivity_uses_sqrt2_diagonals(cls):
    cm = Costmap(np.ones((5, 5)))
    p8 = cls(connectivity=8).plan((0, 0), (4, 4), cm)
    assert p8.cost == pytest.approx(4 * SQRT2) and len(p8) == 5
    p4 = cls(connectivity=4).plan((0, 0), (4, 4), cm)
    assert p4.cost == 8.0 and len(p4) == 9
    weighted = Costmap(np.full((3, 3), 2.0))
    assert cls(connectivity=8).plan((0, 0), (2, 2), weighted).cost == pytest.approx(2 * SQRT2 * 2.0)


@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_eight_connectivity_forbids_corner_cutting(cls):
    diag_gap = Costmap.from_grid(np.array([[True, False], [False, True]]))  # only a diagonal squeeze links the cells
    assert not cls(connectivity=8).plan((0, 0), (1, 1), diag_gap).success
    one_side = Costmap.from_grid(np.array([[True, False], [True, True]]))  # one orthogonal neighbour blocked
    path = cls(connectivity=8).plan((0, 0), (1, 1), one_side)
    assert path.success and path.cost == 2.0 and path.points.tolist() == [[0, 0], [0, 1], [1, 1]]


def test_option_validation():
    for bad in (0, 3, 6, "4"):
        for cls in ALL_CLASSES:
            with pytest.raises(ValueError):
                cls(connectivity=bad)
    with pytest.raises(ValueError):
        AStarPlanner(heuristic="chebyshev")
    with pytest.raises(ValueError):
        AStarPlanner(connectivity=8, heuristic="manhattan")  # inadmissible with diagonals
    assert AStarPlanner().heuristic == "manhattan" and AStarPlanner(connectivity=8).heuristic == "octile"
    assert AStarPlanner(heuristic="octile").plan((0, 0), (3, 0), Costmap(np.ones((1, 4)))).cost == 3.0
    with pytest.raises(ValueError):
        FlowFieldPlanner(capacity=0)


@pytest.mark.parametrize("conn", [4, 8])
def test_expansion_count_on_a_corridor_and_for_adjacent_cells(conn):
    """Popped cells include the start and the goal: a 1 x N corridor is N pops for every search, adjacent cells are 2."""
    corridor = Costmap(np.ones((1, 9)))
    for planner in (make(DijkstraPlanner, conn), make(AStarPlanner, conn), make(AStarPlanner, conn, heuristic="euclid")):
        assert planner.plan((0, 0), (8, 0), corridor).info["expansions"] == 9
        assert planner.plan((8, 0), (0, 0), corridor).info["expansions"] == 9
    for heuristic in (None, "euclid"):
        adjacent = make(AStarPlanner, conn, heuristic=heuristic).plan((3, 3), (4, 3), Costmap(np.ones((7, 7))))
        assert adjacent.info["expansions"] == 2 and adjacent.cost == 1.0


def test_expansion_counts_match_a_reference_search_order():
    """Dijkstra and manhattan-A* on unit 4-connected maps, incl. unreachable goals (every reachable cell is popped)."""
    rng = np.random.default_rng(17)
    astar, dijkstra = AStarPlanner(), DijkstraPlanner()
    goals_reached = goals_missed = 0
    for _ in range(60):
        H, W = int(rng.integers(3, 14)), int(rng.integers(3, 14))
        free = rng.random((H, W)) > rng.uniform(0.0, 0.4)
        pts = np.argwhere(free)
        if len(pts) < 2:
            continue
        (sy, sx), (gy, gx) = pts[int(rng.integers(len(pts)))], pts[int(rng.integers(len(pts)))]
        s, g = (int(sx), int(sy)), (int(gx), int(gy))
        if s == g:
            continue
        cm = Costmap.from_grid(free)
        for planner, manhattan in ((astar, True), (dijkstra, False)):
            pops, reached = ref_search_pops(free, s, g, manhattan)
            path = planner.plan(s, g, cm)
            assert path.success == reached
            assert path.info["expansions"] == pops, (planner.name, s, g)
        goals_reached += reached
        goals_missed += not reached
    assert goals_reached >= 20 and goals_missed >= 3, (goals_reached, goals_missed)


def test_astar_expands_far_fewer_cells_than_dijkstra_on_open_maps():
    cm = Costmap(np.ones((40, 40)))
    a = AStarPlanner().plan((0, 0), (39, 0), cm)
    d = DijkstraPlanner().plan((0, 0), (39, 0), cm)
    assert a.cost == d.cost == 39.0
    assert isinstance(a.info["expansions"], int) and 40 <= a.info["expansions"] < d.info["expansions"] / 4


# ---------------------------------------------------------------------------------------------------------------------
# Failure handling and endpoints
# ---------------------------------------------------------------------------------------------------------------------
def _walled():
    free = np.ones((5, 7), dtype=bool)
    free[:, 3] = False
    free[2, 5] = False
    return Costmap.from_grid(free)


@pytest.mark.parametrize("cls", ALL_CLASSES)
@pytest.mark.parametrize("conn", [4, 8])
def test_unreachable_goal_is_a_failure_not_an_exception(cls, conn):
    path = cls(connectivity=conn).plan((0, 0), (6, 4), _walled())
    assert not path.success and path.cost == INF and path.info["reason"] == "unreachable"
    assert path.points.shape == (1, 2) and path.points[0].tolist() == [0, 0]


@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_blocked_and_out_of_bounds_endpoints(cls):
    cm = _walled()
    planner = cls()
    cases = [
        ((3, 1), (0, 0), "start_blocked"), ((0, 0), (3, 1), "goal_blocked"),
        ((-1, 0), (0, 0), "start_out_of_bounds"), ((0, 0), (7, 0), "goal_out_of_bounds"),
        ((0, 5), (0, 0), "start_out_of_bounds"), ((0, 0), (0, -3), "goal_out_of_bounds"),
        ((float("nan"), 0), (0, 0), "invalid_start"), ((0, 0), (float("inf"), 0), "invalid_goal"),
        ((3, 1), (3, 1), "start_blocked"),  # equal but blocked: still a failure
    ]
    for s, g, reason in cases:
        path = planner.plan(s, g, cm)
        assert not path.success and path.cost == INF and path.info["reason"] == reason, (s, g, path.info)


@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_equal_endpoints_give_a_single_point_path(cls):
    cm = Costmap(np.full((4, 4), 3.0))
    path = cls().plan((2, 1), (2, 1), cm)
    assert path.success and path.points.tolist() == [[2, 1]] and path.cost == 0.0
    snapped = cls().plan((1.6, 1.2), (2.0, 0.8), cm)  # both snap to cell (2, 1)
    assert snapped.success and snapped.points.tolist() == [[2, 1]] and snapped.cost == 0.0


@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_points_are_snapped_and_poses_accepted(cls):
    cm = Costmap(np.ones((4, 6)))
    path = cls().plan((0.4, 0.6, 1.2), np.array([4.51, 2.4, 0.0]), cm)  # -> (0, 1) and (5, 2)
    assert path.points[0].tolist() == [0, 1] and path.points[-1].tolist() == [5, 2] and path.cost == 6.0


# ---------------------------------------------------------------------------------------------------------------------
# Cost domain: only 0 < cost < inf is traversable
# ---------------------------------------------------------------------------------------------------------------------
BAD_COSTS = [-INF, -1.0, 0.0, float("nan")]


@pytest.mark.parametrize("bad", BAD_COSTS, ids=["-inf", "-1", "0", "nan"])
@pytest.mark.parametrize("cls", ALL_CLASSES)
@pytest.mark.parametrize("conn", [4, 8])
def test_non_positive_and_non_finite_costs_are_blocked_like_inf(cls, conn, bad):
    """A malformed price must behave exactly like ``inf`` in every planner (and must never hang a search)."""
    rng = np.random.default_rng(71)
    planner = make(cls, conn)
    for i in range(20):
        cost = random_cost_map(rng, "sub" if i % 2 else "int")       # sub-unit prices: a zero must not poison the heuristic scale
        blocked = ~np.isfinite(cost)
        malformed = cost.copy()
        malformed[blocked] = bad
        cm_inf, cm_bad = Costmap(cost, version=i), Costmap(malformed, version=i)
        s, g = random_endpoints(rng, cost)
        starts, goals = [s, g, s], [g, s, s]
        for a, b in zip(make(cls, conn).plan_batch(starts, goals, cm_inf), planner.plan_batch(starts, goals, cm_bad)):
            assert _same(a, b) and a.info.get("expansions") == b.info.get("expansions")
        if hasattr(planner, "cost_to_go") and _free(cost, *g):
            assert np.array_equal(planner.cost_to_go(g, cm_bad), make(cls, conn).cost_to_go(g, cm_inf))


@pytest.mark.parametrize("bad", BAD_COSTS, ids=["-inf", "-1", "0", "nan"])
@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_a_malformed_cell_is_routed_around_and_never_an_endpoint(cls, bad):
    cost = np.ones((5, 7))
    cost[:4, 3] = bad                                   # wall with a single gap in the bottom row
    cm = Costmap(cost)
    path = cls().plan((0, 0), (6, 0), cm)
    assert path.success and path.cost == 14.0 and (path.points[:, 1] == 4).any()   # 4 down, 6 across, 4 up
    assert not ((path.points[:, 0] == 3) & (path.points[:, 1] < 4)).any()
    assert cls().plan((3, 1), (0, 0), cm).info["reason"] == "start_blocked"
    assert cls().plan((0, 0), (3, 1), cm).info["reason"] == "goal_blocked"
    if cls is FlowFieldPlanner:                        # an unusable goal answers "all inf" without computing or caching a field
        flow = FlowFieldPlanner()
        assert np.isinf(flow.cost_to_go((3, 1), cm)).all() and _stats(flow) == (0, 0, 0) and flow.cache_stats()["size"] == 0
    everything = Costmap(np.full((4, 4), bad))
    for start, goal in (((0, 0), (3, 3)), ((1, 1), (1, 1))):
        failed = cls().plan(start, goal, everything)
        assert not failed.success and failed.info["reason"] == "start_blocked"


# ---------------------------------------------------------------------------------------------------------------------
# Dijkstra cost_to_go and the flow-field fields
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("conn", [4, 8])
def test_cost_to_go_matches_bellman_reference_and_plan_costs(conn):
    rng = np.random.default_rng(2024 + conn)
    dij, flow = make(DijkstraPlanner, conn), make(FlowFieldPlanner, conn)
    kinds = ["unit", "int", "float"]
    for i in range(45):
        cost = random_cost_map(rng, kinds[i % 3])
        cm = Costmap(cost, version=i)
        free = np.argwhere(np.isfinite(cost))
        if not len(free):
            continue
        y, x = free[int(rng.integers(len(free)))]
        g = (int(x), int(y))
        f = dij.cost_to_go(g, cm)
        assert f.dtype == np.float32 and f.shape == cost.shape
        ref = ref_field(cost, g, conn)
        assert np.array_equal(np.isinf(f), np.isinf(ref))
        assert not np.isfinite(f[~np.isfinite(cost)]).any()
        fin = np.isfinite(ref)
        assert np.allclose(f[fin], ref[fin], rtol=1e-6)
        assert np.array_equal(flow.cost_to_go(g, cm), f)  # the flow-field field IS the Dijkstra field
        for sy, sx in free:  # cost_to_go[s] is what plan(s, goal) charges
            path = dij.plan((sx, sy), g, cm)
            assert path.success == bool(np.isfinite(f[sy, sx]))
            if path.success:
                assert path.cost == pytest.approx(float(f[sy, sx]), rel=1e-6)


def test_cost_to_go_equals_bfs_distance_on_unit_maps():
    rng = np.random.default_rng(31)
    dij = DijkstraPlanner()
    for _ in range(60):
        cost = random_cost_map(rng, "unit")
        free = np.isfinite(cost)
        pts = np.argwhere(free)
        if not len(pts):
            continue
        y, x = pts[int(rng.integers(len(pts)))]
        assert np.array_equal(dij.cost_to_go((x, y), Costmap(cost)), bfs_field(free, (int(x), int(y))).astype(np.float32))


@pytest.mark.parametrize("cls", [DijkstraPlanner, FlowFieldPlanner])
def test_cost_to_go_of_an_invalid_goal_is_all_inf(cls):
    cm = _walled()
    for goal in ((3, 0), (-1, 0), (99, 99), (float("nan"), 0)):
        f = cls().cost_to_go(goal, cm)
        assert f.shape == (5, 7) and f.dtype == np.float32 and np.isinf(f).all()
    f = cls().cost_to_go((0, 0), cm)
    assert np.isinf(f[:, 3]).all() and np.isinf(f[:, 4:]).all() and f[0, 0] == 0.0  # wall and the sealed-off side


@pytest.mark.parametrize("conn", [4, 8])
def test_frontier_field_is_the_minimum_over_single_source_fields(conn):
    rng = np.random.default_rng(55)
    flow = make(FlowFieldPlanner, conn)
    for i in range(40):
        cost = random_cost_map(rng, ["unit", "int", "float"][i % 3])
        cm = Costmap(cost, version=i)
        free = np.argwhere(np.isfinite(cost))
        if len(free) < 3:
            continue
        pick = free[rng.choice(len(free), size=int(rng.integers(1, 4)), replace=False)]
        sources = [(int(x), int(y)) for y, x in pick]
        ff = flow.frontier_field(np.asarray(sources, dtype=float), cm)
        singles = [flow.cost_to_go(src, cm) for src in sources]
        assert ff.dtype == np.float32 and np.array_equal(ff, np.minimum.reduce(singles))
        mask = np.zeros(cost.shape, dtype=bool)
        for x, y in sources:
            mask[y, x] = True
        assert np.array_equal(flow.frontier_field(mask, cm), ff)  # boolean-mask form


def test_frontier_field_ignores_unusable_sources():
    flow = FlowFieldPlanner()
    cm = _walled()
    assert np.isinf(flow.frontier_field(np.zeros((0, 2)), cm)).all()
    assert np.isinf(flow.frontier_field([[3, 1], [-2, 0], [50, 50], [float("nan"), 0]], cm)).all()
    f = flow.frontier_field([[3, 1], [0, 0]], cm)  # the blocked source is dropped, the good one remains
    assert f[0, 0] == 0.0 and f[0, 1] == 1.0


def test_frontier_field_accepts_points_poses_and_masks():
    cm = Costmap(np.ones((4, 6)))
    flow = FlowFieldPlanner()
    two = flow.frontier_field(np.array([[0.0, 0.0], [5.0, 3.0]]), cm)
    assert two[0, 0] == 0.0 and two[3, 5] == 0.0 and two[0, 5] == 3.0
    poses = np.array([[0, 0, 0.5], [5, 3, 0.1]])          # K = 2 poses: must not be reshaped into (x, y) pairs
    for src in (poses, [[0, 0], [5, 3]], [(0, 0, 1.0), (5, 3, 2.0)], np.array([[0, 0], [5, 3]]), ((0.2, 0.1), (4.8, 3.4))):
        assert np.array_equal(flow.frontier_field(src, cm), two)
    three = flow.frontier_field(np.array([[0, 0, 0.0], [5, 3, 0.0], [2, 2, 3.0]]), cm)       # odd K of poses
    assert np.array_equal(three, np.minimum.reduce([flow.cost_to_go(c, cm) for c in ((0, 0), (5, 3), (2, 2))]))
    for one in ((4, 1), np.array([4.0, 1.0]), np.array([4.0, 1.0, 2.0]), [[4, 1]]):           # a single point or pose
        assert np.array_equal(flow.frontier_field(one, cm), flow.cost_to_go((4, 1), cm))
    mask = np.zeros((4, 6), dtype=bool)
    mask[0, 0] = mask[3, 5] = True
    assert np.array_equal(flow.frontier_field(mask, cm), two)


def test_frontier_field_rejects_input_it_would_have_to_guess_about():
    cm = Costmap(np.ones((4, 6)))
    flow = FlowFieldPlanner()
    bad_inputs = [
        None, "points", 3.0, [[0, 0], [1]],                          # not an array of numbers
        np.eye(4, 6, dtype=int),                                     # an integer mask is not a boolean mask
        np.ones((5, 7), dtype=bool), np.ones((6, 4), dtype=bool),    # a boolean array must be exactly [H, W]
        np.array([[True, False]]),
        np.zeros((3, 4)), np.zeros((2, 2, 2)), np.zeros(5),          # neither [K, 2|3] nor a single point
    ]
    for bad in bad_inputs:
        with pytest.raises(ValueError):
            flow.frontier_field(bad, cm)


def test_frontier_field_survives_huge_and_non_finite_coordinates_without_warnings():
    cm = Costmap(np.ones((4, 6)))
    flow = FlowFieldPlanner()
    with warnings.catch_warnings():
        warnings.simplefilter("error")                              # e.g. "invalid value encountered in cast"
        nothing = flow.frontier_field([[1e300, 0], [-1e300, 2], [float("inf"), 1], [0, float("nan")], [0, 1e19]], cm)
        assert np.isinf(nothing).all()
        mixed = flow.frontier_field([[1e300, 0], [-1e300, 2], [2, 1], [1e19, 1e19]], cm)
    assert np.array_equal(mixed, flow.cost_to_go((2, 1), cm))


# ---------------------------------------------------------------------------------------------------------------------
# Flow-field cache
# ---------------------------------------------------------------------------------------------------------------------
def _stats(planner):
    s = planner.cache_stats()
    return s["hits"], s["misses"], s["evictions"]


def test_cache_hit_on_the_same_goal_and_miss_on_a_new_one():
    cm = Costmap(np.ones((8, 8)))
    flow = FlowFieldPlanner()
    assert _stats(flow) == (0, 0, 0)
    assert not flow.plan((0, 0), (7, 7), cm).info["cache_hit"]
    assert _stats(flow) == (0, 1, 0)
    assert flow.plan((3, 0), (7, 7), cm).info["cache_hit"]  # other start, same goal
    assert flow.plan((0, 5), (7, 7), cm).info["cache_hit"]
    assert _stats(flow) == (2, 1, 0)
    assert not flow.plan((0, 0), (6, 7), cm).info["cache_hit"]  # new goal
    assert _stats(flow) == (2, 2, 0) and flow.cache_stats()["size"] == 2


def test_cache_is_lru_and_evicts_the_least_recently_used_goal():
    cm = Costmap(np.ones((6, 6)))
    flow = FlowFieldPlanner(capacity=2)
    a, b, c = (5, 5), (5, 0), (0, 5)
    flow.plan((0, 0), a, cm)
    flow.plan((0, 0), b, cm)
    flow.plan((1, 1), a, cm)            # touch a: b is now the oldest
    assert _stats(flow) == (1, 2, 0)
    flow.plan((0, 0), c, cm)            # evicts b
    assert _stats(flow) == (1, 3, 1) and flow.cache_stats()["size"] == 2
    assert flow.plan((1, 1), a, cm).info["cache_hit"]        # a survived
    assert not flow.plan((1, 1), b, cm).info["cache_hit"]    # b was evicted (and now evicts c)
    assert _stats(flow) == (2, 4, 2)


def test_changed_version_never_serves_a_stale_field():
    cost = np.ones((6, 6), dtype=np.float32)
    cm = Costmap(cost, version=0)
    flow = FlowFieldPlanner()
    p0 = flow.plan((0, 0), (5, 0), cm)
    assert p0.cost == 5.0 and p0.points[:, 1].max() == 0
    assert flow.plan((0, 0), (5, 0), cm).info["cache_hit"]
    cm.cost[0, 2] = np.inf              # wall off part of the straight row, in place, as the env does
    cm.version += 1
    p1 = flow.plan((0, 0), (5, 0), cm)
    assert not p1.info["cache_hit"] and p1.cost == 7.0 and p1.points[:, 1].max() >= 1
    assert_valid_path(cm.cost, p1, (0, 0), (5, 0), 4)
    cm.cost[:, 2] = np.inf              # now the goal is sealed off
    cm.version += 1
    assert not flow.plan((0, 0), (5, 0), cm).success
    assert np.isinf(flow.cost_to_go((5, 0), cm)[:, :2]).all()
    cm.cost[:, :] = 2.0
    cm.version += 1
    assert flow.plan((0, 0), (5, 0), cm).cost == 10.0


def test_cache_key_includes_the_costmap_object():
    flow = FlowFieldPlanner()
    a = Costmap(np.ones((5, 5)), version=3)
    b = Costmap(np.full((5, 5), 2.0), version=3)   # same version, different object and content
    assert flow.plan((0, 0), (4, 4), a).cost == 8.0
    assert flow.plan((0, 0), (4, 4), b).cost == 16.0
    assert flow.plan((0, 0), (4, 4), a).cost == 8.0 and flow.cache_stats()["hits"] == 1


def test_recycled_costmap_address_cannot_serve_a_dead_costmap_field():
    flow = FlowFieldPlanner()
    for i in range(12):                              # id() reuse is likely but not guaranteed; correctness must not care
        cm = Costmap(np.full((5, 5), float(1 + i % 3)), version=0)
        assert flow.plan((0, 0), (4, 4), cm).cost == 8.0 * (1 + i % 3)
        del cm
        gc.collect()


def test_reset_clears_the_cache_and_statistics():
    cm = Costmap(np.ones((5, 5)))
    flow = FlowFieldPlanner()
    flow.plan((0, 0), (4, 4), cm)
    flow.plan((1, 0), (4, 4), cm)
    assert flow.cache_stats()["size"] == 1 and _stats(flow) == (1, 1, 0)
    flow.reset()
    assert flow.cache_stats()["size"] == 0 and _stats(flow) == (0, 0, 0)
    assert not flow.plan((0, 0), (4, 4), cm).info["cache_hit"]


def test_plan_batch_shares_one_field_per_distinct_goal():
    cm = Costmap(np.ones((12, 12)))
    flow = FlowFieldPlanner()
    rng = np.random.default_rng(3)
    goals_pool = [(11, 11), (0, 11), (11, 0)]
    starts = [tuple(rng.integers(0, 12, size=2)) for _ in range(30)]
    goals = [goals_pool[i % 3] for i in range(30)]
    paths = flow.plan_batch(starts, goals, cm)
    assert len(paths) == 30 and all(p.success for p in paths)
    assert _stats(flow) == (0, 3, 0)              # 30 agents, 3 distinct goals -> 3 fields
    flow.plan_batch(starts, goals, cm)
    assert _stats(flow) == (3, 3, 0)


def test_plan_batch_with_more_goals_than_capacity_is_still_correct():
    rng = np.random.default_rng(5)
    cost = 1.0 + rng.integers(0, 3, size=(9, 11)).astype(float)
    cost[rng.random(cost.shape) < 0.15] = INF
    cm = Costmap(cost)
    cells = [(int(x), int(y)) for y, x in np.argwhere(np.isfinite(cm.cost))]
    goals = cells[::2]
    starts = [cells[(7 * i + 3) % len(cells)] for i in range(len(goals))]
    flow = FlowFieldPlanner(capacity=3)
    ref = DijkstraPlanner()
    for got, s, g in zip(flow.plan_batch(starts, goals, cm), starts, goals):
        want = ref.plan(s, g, cm)
        assert got.success == want.success and got.cost == pytest.approx(want.cost, rel=1e-9)
        if got.success:
            assert_valid_path(cm.cost, got, s, g, 4)
    assert flow.cache_stats()["size"] == 3 and flow.cache_stats()["evictions"] > 0


def test_plan_batch_reports_cache_hits_per_goal_and_no_expansions():
    cm = Costmap(np.ones((10, 10)))
    flow = FlowFieldPlanner()
    a, b, c, d = (9, 9), (0, 9), (9, 0), (5, 9)
    flow.plan((0, 0), a, cm)                                        # only goal a is cached
    starts = [(0, 0), (1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (6, 6), (7, 7), (8, 8)]
    goals = [a, b, c, a, b, c, a, b, a]
    paths = flow.plan_batch(starts, goals, cm)
    assert [p.info["cache_hit"] for p in paths] == [g == a for g in goals]
    assert all(p.success and p.info["expansions"] == 0 for p in paths)
    assert _stats(flow) == (1, 3, 0)                                # one lookup per distinct goal: a hit, b and c misses
    again = flow.plan_batch(starts, goals, cm)
    assert all(p.info["cache_hit"] is True for p in again) and _stats(flow) == (4, 3, 0)
    one_new = flow.plan_batch(starts[:4], [a, d, b, d], cm)         # exactly one field is missing (a single-goal sweep)
    assert [p.info["cache_hit"] for p in one_new] == [True, False, True, False] and _stats(flow) == (6, 4, 0)
    trivial = flow.plan_batch([a], [a], cm)[0]                      # start == goal never touches a field
    assert trivial.success and trivial.info["cache_hit"] is False and _stats(flow) == (6, 4, 0)


def test_plan_batch_chunks_of_distinct_goals_are_correct(monkeypatch):
    """Goals are swept in chunks of ``min(capacity, _MAX_CHUNK)``: 5 goals in chunks of 2 end in a single-goal chunk."""
    rng = np.random.default_rng(12)
    cost = 1.0 + rng.integers(0, 4, size=(11, 13)).astype(float)
    cost[rng.random(cost.shape) < 0.1] = INF
    cm = Costmap(cost)
    cells = [(int(x), int(y)) for y, x in np.argwhere(np.isfinite(cm.cost))]
    goal_pool = [cells[i] for i in (0, 20, 40, 60, 80)]
    starts = [cells[(11 * i + 5) % len(cells)] for i in range(25)]
    goals = [goal_pool[i % 5] for i in range(25)]
    ref = DijkstraPlanner()
    module = sys.modules[FlowFieldPlanner.__module__]
    calls = {"sweep": 0, "single": 0}
    real_sweep, real_single = module._fields_batch, module.compute_field

    def counting_sweep(*args):
        calls["sweep"] += 1
        return real_sweep(*args)

    def counting_single(*args):
        calls["single"] += 1
        return real_single(*args)

    monkeypatch.setattr(module, "_fields_batch", counting_sweep)
    monkeypatch.setattr(module, "compute_field", counting_single)
    # (chunk limit, capacity) -> (parallel sweeps, single-goal sweeps): 2+2+1, 3+2, 1+1+1+1+1, 5
    for (max_chunk, capacity), expected in {(2, 256): (2, 1), (64, 3): (2, 0), (1, 256): (0, 5), (64, 256): (1, 0)}.items():
        monkeypatch.setattr(FlowFieldPlanner, "_MAX_CHUNK", max_chunk)
        flow = FlowFieldPlanner(capacity=capacity)
        calls.update(sweep=0, single=0)
        for got, s, g in zip(flow.plan_batch(starts, goals, cm), starts, goals):
            want = ref.plan(s, g, cm)
            assert got.success == want.success and got.cost == pytest.approx(want.cost, rel=1e-9), (max_chunk, capacity)
            if got.success:
                assert_valid_path(cm.cost, got, s, g, 4)
        assert (calls["sweep"], calls["single"]) == expected, (max_chunk, capacity)
        assert flow.cache_stats()["misses"] == 5 and flow.cache_stats()["hits"] == 0
        assert flow.cache_stats()["size"] == min(5, capacity)


# ---------------------------------------------------------------------------------------------------------------------
# Determinism, batch equivalence, no mutation
# ---------------------------------------------------------------------------------------------------------------------
def _batch_case(seed, conn, kind="float"):
    rng = np.random.default_rng(seed)
    cost = random_cost_map(rng, kind)
    starts, goals = [], []
    for _ in range(24):
        s, g = random_endpoints(rng, cost)
        starts.append(s)
        goals.append(g)
    starts.append((-1, 0))
    goals.append((0, 0))                     # a failing task in the middle of the batch
    starts.append(starts[0])
    goals.append(starts[0])                  # start == goal
    return Costmap(cost), starts, goals


def _same(a, b):
    return (a.success == b.success and a.cost == b.cost and np.array_equal(a.points, b.points)
            and a.info.get("reason") == b.info.get("reason"))


@pytest.mark.parametrize("cls", ALL_CLASSES)
@pytest.mark.parametrize("conn", [4, 8])
def test_plan_batch_equals_sequential_plan(cls, conn):
    for seed in range(12):
        cm, starts, goals = _batch_case(seed, conn)
        batch = make(cls, conn).plan_batch(starts, goals, cm)
        seq = make(cls, conn)
        singles = [seq.plan(s, g, cm) for s, g in zip(starts, goals)]
        assert len(batch) == len(starts)
        for a, b in zip(batch, singles):
            assert _same(a, b)
            if cls is not FlowFieldPlanner:
                assert a.info == b.info          # incl. the expansion count
    with pytest.raises(ValueError):
        make(cls).plan_batch([(0, 0)], [(1, 1), (2, 2)], cm)
    assert make(cls).plan_batch([], [], cm) == []


def _check_batch(cls, conn, cm, starts, goals):
    """``plan_batch`` equals sequential ``plan`` on a fresh planner, expansion counts included for the search planners."""
    batch = make(cls, conn).plan_batch(starts, goals, cm)
    seq = make(cls, conn)
    assert len(batch) == len(starts)
    for a, s, g in zip(batch, starts, goals):
        b = seq.plan(s, g, cm)
        assert _same(a, b), (cls.name, s, g)
        if cls is not FlowFieldPlanner:
            assert a.info == b.info, (cls.name, s, g)
    return batch


@pytest.mark.parametrize("cls", ALL_CLASSES)
@pytest.mark.parametrize("conn", [4, 8])
def test_plan_batch_with_a_single_search_equals_plan(cls, conn):
    """One valid task in the batch (alone, or between failing / trivial ones) takes the no-``prange`` path of the search
    planners; asymmetric costs make a swapped start and goal show up in both cost and points."""
    checked = 0
    for seed in range(10):
        cm, starts, goals = _batch_case(seed, conn, kind="float" if seed % 2 else "sub")
        seq = make(cls, conn)
        valid = [(s, g) for s, g in zip(starts, goals) if len(seq.plan(s, g, cm)) > 1]
        for s, g in valid[:3]:
            for pre in ([], [((-1, 0), (0, 0))], [(s, s), ((-1, 0), (0, 0))]):
                for post in ([], [((0, -5), s)]):
                    tasks = pre + [(s, g)] + post
                    batch = _check_batch(cls, conn, cm, [t[0] for t in tasks], [t[1] for t in tasks])
                    assert batch[len(pre)].success
                    checked += 1
    assert checked >= 60


@pytest.mark.parametrize("cls", ALL_CLASSES)
@pytest.mark.parametrize("conn", [4, 8])
def test_plan_batch_on_sub_unit_cost_maps_is_optimal_and_equals_plan(cls, conn):
    """Prices below 1 scale the heuristic (``hscale < 1``); the parallel batch must use the same scale as ``plan``."""
    scaled = 0
    for seed in range(8):
        cm, starts, goals = _batch_case(seed, conn, kind="sub")
        batch = _check_batch(cls, conn, cm, starts, goals)
        scaled += float(cm.cost[np.isfinite(cm.cost)].min(initial=1.0)) < 1.0
        for path, s, g in zip(batch, starts, goals):
            if path.success:
                assert path.cost == pytest.approx(ref_cost(cm.cost, s, g, conn), rel=1e-9)
    assert scaled >= 6


@pytest.mark.parametrize("cls", [AStarPlanner, DijkstraPlanner])
@pytest.mark.parametrize("conn", [4, 8])
def test_plan_batch_in_memory_bounded_chunks(cls, conn, monkeypatch):
    """A tiny ``_BATCH_BYTES`` splits the batch into chunks (the last one may hold a single search)."""
    module = sys.modules[AStarPlanner.__module__]
    calls = {"batch": 0, "single": 0}
    real_batch, real_core = module._astar_batch, module._astar_core

    def counting_batch(*args):
        calls["batch"] += 1
        return real_batch(*args)

    def counting_core(*args):
        calls["single"] += 1
        return real_core(*args)

    rng = np.random.default_rng(2)
    cm = Costmap(1.0 + rng.integers(0, 3, size=(8, 8)).astype(float))
    starts = [(0, 0), (7, 0), (0, 7), (3, 3), (5, 2), (2, 6), (6, 6)]
    goals = [(7, 7), (0, 7), (7, 0), (6, 1), (1, 1), (7, 3), (0, 0)]
    monkeypatch.setattr(cls, "_BATCH_BYTES", 4 * 64 * 3)               # three searches per chunk: 3 + 3 + 1
    monkeypatch.setattr(module, "_astar_batch", counting_batch)
    monkeypatch.setattr(module, "_astar_core", counting_core)
    batch = make(cls, conn).plan_batch(starts, goals, cm)
    assert calls == {"batch": 2, "single": 1}
    monkeypatch.setattr(module, "_astar_batch", real_batch)
    monkeypatch.setattr(module, "_astar_core", real_core)
    seq = make(cls, conn)
    assert all(_same(a, seq.plan(s, g, cm)) and a.info == seq.plan(s, g, cm).info for a, s, g in zip(batch, starts, goals))
    for chunk in (1, 2, 4, 5, 100):
        for seed in range(3):
            big, big_starts, big_goals = _batch_case(seed, conn, kind="sub")
            monkeypatch.setattr(cls, "_BATCH_BYTES", 4 * big.height * big.width * chunk)
            _check_batch(cls, conn, big, big_starts, big_goals)


def test_parallel_batches_do_not_depend_on_the_thread_count():
    rng = np.random.default_rng(8)
    H, W = 40, 60
    cost = 1.0 + 3.0 * rng.random((H, W))
    cost[rng.random((H, W)) < 0.2] = np.inf
    cm = Costmap(cost)
    free = np.argwhere(np.isfinite(cm.cost))
    starts = [tuple(free[int(rng.integers(len(free)))][::-1]) for _ in range(40)]
    goals = [tuple(free[int(rng.integers(len(free)))][::-1]) for _ in range(40)]
    original = numba.get_num_threads()
    runs = {}
    try:
        for n in sorted({1, min(3, original), original}):
            numba.set_num_threads(n)
            runs[n] = {cls.name: cls(connectivity=8).plan_batch(starts, goals, cm) for cls in ALL_CLASSES}
    finally:
        numba.set_num_threads(original)
    base = next(iter(runs.values()))
    for other in runs.values():
        for name in base:
            assert all(_same(a, b) for a, b in zip(base[name], other[name])), name


@pytest.mark.parametrize("cls", ALL_CLASSES)
@pytest.mark.parametrize("conn", [4, 8])
def test_plans_are_deterministic(cls, conn):
    rng = np.random.default_rng(21)
    for _ in range(15):
        cost = random_cost_map(rng, "int")
        cm = Costmap(cost)
        s, g = random_endpoints(rng, cost)
        first = make(cls, conn).plan(s, g, cm)
        for planner in (make(cls, conn), make(cls, conn)):
            for _ in range(2):
                assert _same(first, planner.plan(s, g, cm))


@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_ties_between_equal_cost_routes_resolve_identically(cls):
    cm = Costmap(np.ones((9, 9)))                 # a huge number of equally cheap 4-connected routes
    ref = cls().plan((0, 0), (8, 8), cm)
    assert ref.cost == 16.0
    for _ in range(5):
        assert np.array_equal(cls().plan((0, 0), (8, 8), cm).points, ref.points)


@pytest.mark.parametrize("cls", ALL_CLASSES)
def test_costmap_is_not_mutated(cls):
    rng = np.random.default_rng(4)
    cost = random_cost_map(rng, "float")
    cm = Costmap(cost.copy(), version=7)
    before = cm.cost.copy()
    planner = cls(connectivity=8)
    planner.plan((0, 0), (cost.shape[1] - 1, cost.shape[0] - 1), cm)
    planner.plan_batch([(0, 0), (1, 0)], [(cost.shape[1] - 1, cost.shape[0] - 1)] * 2, cm)
    if hasattr(planner, "cost_to_go"):
        planner.cost_to_go((0, 0), cm)
    if hasattr(planner, "frontier_field"):
        planner.frontier_field([[0, 0]], cm)
    assert cm.version == 7 and cm.cost.dtype == np.float32 and cm.cost.flags.c_contiguous
    assert np.array_equal(cm.cost, before)        # inf compares equal to inf


def test_returned_fields_and_paths_are_private_copies():
    cm = Costmap(np.ones((6, 6)))
    flow = FlowFieldPlanner()
    f = flow.cost_to_go((5, 5), cm)
    f[:] = -1.0                                    # scribbling on a returned field must not poison the cache
    assert np.array_equal(flow.cost_to_go((5, 5), cm)[0], np.arange(10, 4, -1, dtype=np.float32))
    p = flow.plan((0, 0), (5, 5), cm)
    p.points[:] = 0
    assert flow.plan((0, 0), (5, 5), cm).points[-1].tolist() == [5, 5]


@pytest.mark.parametrize("cls", ALL_CLASSES)
@pytest.mark.parametrize("copier", [lambda o: pickle.loads(pickle.dumps(o)), copy.deepcopy], ids=["pickle", "deepcopy"])
def test_used_planners_can_be_pickled_and_copied(cls, copier):
    """A planner is sent to worker processes / checkpointed after use; the flow-field cache (weakly bound to live costmaps
    by ``id()``) is not carried over, everything else is."""
    rng = np.random.default_rng(6)
    cm = Costmap(1.0 + rng.integers(0, 3, size=(9, 9)).astype(float), version=4)
    planner = cls(connectivity=8)
    goals = [(8, 8), (0, 8), (8, 0)]
    starts = [(0, 0), (4, 4), (2, 7)]
    first = planner.plan_batch(starts, goals, cm)
    before = planner.cache_stats() if cls is FlowFieldPlanner else None
    clone = copier(planner)
    assert type(clone) is cls and clone.connectivity == 8
    assert getattr(clone, "heuristic", None) == getattr(planner, "heuristic", None)
    for a, b in zip(first, clone.plan_batch(starts, goals, cm)):
        assert _same(a, b)
    if cls is FlowFieldPlanner:
        assert planner.cache_stats() == before                          # copying leaves the original alone
        assert planner.plan(starts[0], goals[0], cm).info["cache_hit"]
        assert clone.cache_stats()["capacity"] == planner.capacity
        assert clone.cache_stats()["misses"] == before["misses"] + 3    # the clone started cold and counts on from there


# ---------------------------------------------------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name,cls", [("astar", AStarPlanner), ("dijkstra", DijkstraPlanner), ("flow_field", FlowFieldPlanner)])
def test_registry_access(name, cls):
    p = planners.get_global_planner(name)
    assert type(p) is cls and isinstance(p, BaseGlobalPlanner) and p.name == name == cls.name
    assert planners.get_global_planner(name, connectivity=8).connectivity == 8
    assert getattr(planners.global_planners, cls.__name__) is cls
    assert p.plan((0, 0), (2, 2), Costmap(np.ones((3, 3)))).cost == 4.0
    p.reset()                                      # the base-class hook exists on every planner


@pytest.mark.parametrize("name", ["astar", "dijkstra", "flow_field"])
def test_registry_takes_the_same_options_for_every_grid_planner(name):
    """One kwargs dict configures all three (the heuristic only means something to A*)."""
    options = {"connectivity": 8, "heuristic": "octile"}
    p = planners.get_global_planner(name, **options)
    assert p.connectivity == 8 and getattr(p, "heuristic", "octile") == "octile"
    cm = Costmap(np.ones((5, 5)))
    assert p.plan((0, 0), (4, 4), cm).cost == pytest.approx(4 * SQRT2)
    assert type(planners.get_global_planner(name, connectivity=4, heuristic=None)) is type(p)


# ---------------------------------------------------------------------------------------------------------------------
# Speed claim: many agents converging on a few goals (250x150, 128 agents, 8 goals)
# ---------------------------------------------------------------------------------------------------------------------
def tiled_map(seed):
    """250x150: 5x5 rooms of 50x30 with wall seams (3 doors each), 8% random blocks and cost-2..4 patches."""
    rng = np.random.default_rng(seed)
    H, W = 150, 250
    cost = np.ones((H, W))
    for x in range(0, W, 50):
        cost[:, x] = np.inf
    for y in range(0, H, 30):
        cost[y, :] = np.inf
    cost[:, W - 1] = cost[H - 1, :] = np.inf
    for x in range(50, W, 50):
        for ys in range(0, H, 30):
            for d in rng.choice(np.arange(ys + 2, ys + 28), size=3, replace=False):
                cost[d, x] = 1.0
    for y in range(30, H, 30):
        for xs in range(0, W, 50):
            for d in rng.choice(np.arange(xs + 2, xs + 48), size=3, replace=False):
                cost[y, d] = 1.0
    blocks = (rng.random((H, W)) < 0.08) & np.isfinite(cost)
    cost[blocks] = np.inf
    patch = (rng.random((H, W)) < 0.15) & np.isfinite(cost)
    cost[patch] = rng.integers(2, 5, size=int(patch.sum()))
    return Costmap(cost.astype(np.float32))


def _agents_and_goals(cm, n_agents, n_goals, seed):
    rng = np.random.default_rng(seed)
    probe = DijkstraPlanner().cost_to_go((125, 75), cm) if cm.is_free(125, 75) else None
    if probe is None:
        y, x = np.argwhere(np.isfinite(cm.cost))[0]
        probe = DijkstraPlanner().cost_to_go((x, y), cm)
    cells = np.argwhere(np.isfinite(probe))[:, ::-1]                       # (x, y) of the main component
    goals = [tuple(int(v) for v in cells[int(rng.integers(len(cells)))]) for _ in range(n_goals)]
    starts = [tuple(int(v) for v in cells[int(rng.integers(len(cells)))]) for _ in range(n_agents)]
    return starts, [goals[i % n_goals] for i in range(n_agents)]


def _best_of(fn, repeats=3):
    best = INF
    for _ in range(repeats):
        t0 = time.perf_counter()
        out = fn()
        best = min(best, time.perf_counter() - t0)
    return best, out


def test_flow_field_batch_beats_independent_astar_for_shared_goals(capsys):
    cm = tiled_map(0)
    starts, goals = _agents_and_goals(cm, 128, 8, seed=1)
    astar = AStarPlanner()
    astar.plan(starts[0], goals[0], cm)                                    # warm up (JIT compile)
    astar.plan_batch(starts[:4], goals[:4], cm)
    t_astar, seq = _best_of(lambda: [astar.plan(s, g, cm) for s, g in zip(starts, goals)])

    def flow_cold():
        flow = FlowFieldPlanner()
        return flow.plan_batch(starts, goals, cm)

    flow_cold()                                                            # warm up
    t_flow, batch = _best_of(flow_cold)
    warm = FlowFieldPlanner()
    warm.plan_batch(starts, goals, cm)
    t_warm, _ = _best_of(lambda: warm.plan_batch(starts, goals, cm))
    t_par, par = _best_of(lambda: astar.plan_batch(starts, goals, cm))
    with capsys.disabled():
        print(f"\n[250x150, 128 agents, 8 goals] 128 x A*.plan {t_astar * 1e3:.1f} ms | A*.plan_batch (prange) "
              f"{t_par * 1e3:.1f} ms | flow_field.plan_batch cold {t_flow * 1e3:.1f} ms, warm cache {t_warm * 1e3:.1f} ms")
    assert all(_same(a, b) for a, b in zip(par, seq))
    for a, f in zip(seq, batch):
        assert a.success == f.success and a.cost == pytest.approx(f.cost, rel=1e-9)
    assert t_flow < t_astar
