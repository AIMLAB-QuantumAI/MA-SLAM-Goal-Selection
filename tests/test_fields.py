"""Tests of ``sim2d.fields``: batch A* (identity with the legacy A*), BFS cost fields, LRU cache, descent, frontier flow field
and windowed BFS. The legacy env module is only used as an oracle."""
import numba
import numpy as np
import pytest

from sim2d.fields import (
    FieldCache,
    astar_path,
    batch_astar,
    batch_local_bfs,
    bfs_distance_field,
    descend_field,
    frontier_flow_field,
    goal_distance_field,
    local_bfs,
    nearest_frontier_hint,
)
from tests.legacy_env_reference import a_star_numba, reachable_free_from_numba

FREE, OCC, UNK = 1, -1, 0
UP, DOWN, LEFT, RIGHT = (0, -1), (0, 1), (-1, 0), (1, 0)
STEPS = (UP, DOWN, LEFT, RIGHT)


# ---------------------------------------------------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------------------------------------------------

def random_grid(rng, h, w, density, unknown=0.0):
    grid = np.where(rng.random((h, w)) < density, OCC, FREE).astype(np.int8)
    if unknown:
        grid[rng.random((h, w)) < unknown] = UNK
    return grid


def legacy_tile():
    """The 50x30 obstacle layout of the legacy env as a planning grid (FREE = 1, OCCUPIED = -1)."""
    gt = np.zeros((30, 50), dtype=np.int8)
    gt[0, :] = gt[-1, :] = gt[:, 0] = gt[:, -1] = OCC
    # the three blocks of the legacy layout, written out as in the legacy _build_obstacles
    gt[6, 10:16] = OCC
    gt[6:10, 10] = OCC
    gt[12:17, 10] = OCC
    gt[14, 11:16] = OCC
    gt[19:24, 10] = OCC
    gt[23, 11:16] = OCC
    gt[6, 18:31] = OCC
    gt[6:10, 24] = OCC
    gt[12:17, 24] = OCC
    gt[14, 18:31] = OCC
    gt[19:24, 24] = OCC
    gt[23, 18:31] = OCC
    gt[6, 33:39] = OCC
    gt[6:10, 38] = OCC
    gt[12:17, 38] = OCC
    gt[14, 33:38] = OCC
    gt[19:24, 38] = OCC
    gt[23, 33:39] = OCC
    return np.where(gt == OCC, OCC, FREE).astype(np.int8)


def tiled_map(tx=5, ty=5, doors=False):
    """Tile the legacy layout by copying (every tile keeps its outer ring); ``doors`` opens two 2-wide gaps per seam."""
    tile = legacy_tile()
    grid = np.tile(tile, (ty, tx))
    if doors:
        for k in range(1, tx):
            for y_local in (3, 26):
                for ty_i in range(ty):
                    grid[30 * ty_i + y_local, 50 * k - 1:50 * k + 1] = FREE
        for k in range(1, ty):
            for x_local in (3, 46):
                for tx_i in range(tx):
                    grid[30 * k - 1:30 * k + 1, 50 * tx_i + x_local] = FREE
    return grid


def brute_dist(grid, sources):
    """Reference multi-source distance by repeated neighbour relaxation (no queue, so independent of the BFS kernel)."""
    h, w = grid.shape
    free = grid == FREE
    d = np.full((h, w), np.inf)
    for x, y in sources:
        if 0 <= x < w and 0 <= y < h and free[y, x]:
            d[y, x] = 0.0
    while True:
        m = d.copy()
        m[1:, :] = np.minimum(m[1:, :], d[:-1, :] + 1)
        m[:-1, :] = np.minimum(m[:-1, :], d[1:, :] + 1)
        m[:, 1:] = np.minimum(m[:, 1:], d[:, :-1] + 1)
        m[:, :-1] = np.minimum(m[:, :-1], d[:, 1:] + 1)
        m[~free] = np.inf
        if np.array_equal(m, d):
            return d
        d = m


def legacy_path(grid, s, g):
    h, w = grid.shape
    return a_star_numba(int(s[0]), int(s[1]), int(g[0]), int(g[1]), grid, w, h)


def random_pairs(rng, h, w, n):
    return rng.integers(0, [w, h, w, h], size=(n, 4)).astype(np.int32)


def snake_grid(n_rows=17, w=40):
    """Serpentine corridor: the only route from the top-left to the bottom-right cell winds through every row."""
    grid = np.full((2 * n_rows - 1, w), OCC, dtype=np.int8)
    for r in range(n_rows):
        grid[2 * r, :] = FREE
        if r < n_rows - 1:
            grid[2 * r + 1, w - 1 if r % 2 == 0 else 0] = FREE
    return grid


# ---------------------------------------------------------------------------------------------------------------------
# A*
# ---------------------------------------------------------------------------------------------------------------------

RANDOM_GRID_SPECS = [  # (h, w, density, unknown fraction)
    (18, 24, 0.0, 0.0),    # open map: nothing but tie-breaking decides the path
    (30, 40, 0.05, 0.0),
    (30, 40, 0.20, 0.03),
    (21, 33, 0.35, 0.0),
    (25, 25, 0.45, 0.05),  # dense: many unreachable pairs
]


def test_astar_identical_to_legacy_on_random_grids():
    rng = np.random.default_rng(12345)
    total = zero_len = single = 0
    for h, w, density, unknown in RANDOM_GRID_SPECS:
        grid = random_grid(rng, h, w, density, unknown)
        pairs = random_pairs(rng, h, w, 90)
        free_cells = np.argwhere(grid == FREE)[:, ::-1]
        blocked_cells = np.argwhere(grid != FREE)[:, ::-1]
        extra = []
        for c in free_cells[rng.integers(0, len(free_cells), 6)]:
            extra.append((*c, *c))                                           # equal free endpoints
        for c in blocked_cells[rng.integers(0, max(len(blocked_cells), 1), 3)] if len(blocked_cells) else []:
            extra.append((*c, *c))                                           # equal blocked endpoints
            extra.append((*c, *free_cells[0]))                               # blocked start
            extra.append((*free_cells[-1], *c))                              # blocked goal
        pairs = np.concatenate([pairs, np.asarray(extra, dtype=np.int32).reshape(-1, 4)])
        starts, goals = np.ascontiguousarray(pairs[:, :2]), np.ascontiguousarray(pairs[:, 2:])
        paths, lengths = batch_astar(starts, goals, grid)
        assert paths.shape == (len(pairs), int(lengths.max()), 2)
        dist_cache = {}
        for i in range(len(pairs)):
            ref = legacy_path(grid, starts[i], goals[i])
            one = astar_path(int(starts[i, 0]), int(starts[i, 1]), int(goals[i, 0]), int(goals[i, 1]), grid)
            assert one.dtype == np.int32 and one.shape == ref.shape
            assert np.array_equal(one, ref), (h, w, starts[i], goals[i])
            assert lengths[i] == len(ref)
            assert np.array_equal(paths[i, :lengths[i]], ref), (h, w, starts[i], goals[i])
            total += 1
            zero_len += len(ref) == 0
            single += len(ref) == 1
            if len(ref) > 1:  # valid and shortest: adjacent free cells, length = BFS distance + 1
                assert np.all(np.abs(np.diff(ref, axis=0)).sum(axis=1) == 1)
                assert np.all(grid[ref[:, 1], ref[:, 0]] == FREE)
                g = (int(goals[i, 0]), int(goals[i, 1]))
                if g not in dist_cache:
                    dist_cache[g] = goal_distance_field(grid, g)
                assert len(ref) == dist_cache[g][starts[i, 1], starts[i, 0]] + 1
    assert total >= 300
    assert zero_len >= 20 and single >= 10  # the sample really contains unreachable / blocked and equal-endpoint pairs


def test_astar_identical_to_legacy_on_legacy_layout_and_tiled_map():
    rng = np.random.default_rng(7)
    tile = legacy_tile()
    for grid, n in ((tile, 60), (tiled_map(2, 2, doors=True), 40), (tiled_map(5, 5, doors=True), 48), (tiled_map(5, 5), 24)):
        h, w = grid.shape
        free = np.argwhere(grid == FREE)[:, ::-1].astype(np.int32)
        starts = free[rng.integers(0, len(free), n)]
        goals = free[rng.integers(0, len(free), n)]
        paths, lengths = batch_astar(starts, goals, grid)
        for i in range(n):
            ref = legacy_path(grid, starts[i], goals[i])
            assert lengths[i] == len(ref)
            assert np.array_equal(paths[i, :lengths[i]], ref)


def test_astar_edge_cases_match_legacy():
    grid = np.full((6, 8), FREE, dtype=np.int8)
    grid[:, 4] = OCC                     # a full wall splits the map
    grid[2, 1] = UNK
    cases = {
        "equal": ((1, 1), (1, 1)),
        "equal on blocked": ((4, 3), (4, 3)),
        "equal on unknown": ((1, 2), (1, 2)),
        "blocked start": ((4, 0), (6, 5)),
        "blocked goal": ((0, 0), (4, 5)),
        "unknown goal": ((0, 0), (1, 2)),
        "unreachable": ((0, 0), (7, 5)),
        "neighbours": ((2, 2), (3, 2)),
        "corner to corner": ((0, 0), (3, 5)),
    }
    for name, (s, g) in cases.items():
        ref = legacy_path(grid, s, g)
        got = astar_path(s[0], s[1], g[0], g[1], grid)
        assert np.array_equal(got, ref) and got.dtype == np.int32, name
    assert legacy_path(grid, (1, 1), (1, 1)).tolist() == [[1, 1]]
    assert astar_path(4, 3, 4, 3, grid).tolist() == [[4, 3]]            # start == goal is the single cell even if blocked
    assert astar_path(0, 0, 7, 5, grid).shape == (0, 2)                  # unreachable
    # coordinates outside the map (undefined in the legacy code) give an empty path, never an out-of-bounds read
    assert astar_path(-1, 0, 2, 2, grid).shape == (0, 2)
    assert astar_path(0, 0, 8, 2, grid).shape == (0, 2)
    assert astar_path(0, 0, 2, 6, grid).shape == (0, 2)
    paths, lengths = batch_astar([[-3, 0], [0, 0]], [[2, 2], [40, 40]], grid)
    assert lengths.tolist() == [0, 0] and paths.shape == (2, 0, 2)


def test_batch_astar_long_paths_take_the_exact_size_second_pass():
    grid = snake_grid()
    h, w = grid.shape
    cap = min(h * w, max(16, 4 * (h + w)))
    starts = np.array([[0, 0], [0, 0], [5, 0], [39, 32], [0, 0]], dtype=np.int32)
    goals = np.array([[w - 1, h - 1], [3, 0], [5, 0], [0, 32], [0, 1]], dtype=np.int32)  # last goal is a wall
    paths, lengths = batch_astar(starts, goals, grid)
    assert lengths[0] > cap, "the snake must be long enough to overflow the first-pass buffer"
    assert paths.shape == (5, int(lengths.max()), 2)
    for i in range(5):
        ref = legacy_path(grid, starts[i], goals[i])
        assert lengths[i] == len(ref)
        assert np.array_equal(paths[i, :lengths[i]], ref)
    assert lengths[2] == 1 and lengths[4] == 0


def test_batch_astar_input_contract():
    rng = np.random.default_rng(3)
    grid = random_grid(rng, 20, 30, 0.2)
    grid_before = grid.copy()
    pairs = random_pairs(rng, 20, 30, 12)
    starts64 = pairs[:, :2].astype(np.int64)
    goals_list = pairs[:, 2:].tolist()
    starts_before = starts64.copy()
    paths, lengths = batch_astar(starts64, goals_list, grid)
    assert paths.dtype == np.int32 and lengths.dtype == np.int32
    assert paths.flags["C_CONTIGUOUS"] and lengths.flags["C_CONTIGUOUS"]
    assert np.array_equal(grid, grid_before) and np.array_equal(starts64, starts_before)
    # non-contiguous inputs (strided views) give the same answer
    wide = np.zeros((12, 4), dtype=np.int32)
    wide[:, :2] = pairs[:, :2]
    wide[:, 2:] = pairs[:, 2:]
    p2, l2 = batch_astar(wide[:, :2], wide[:, 2:], np.asfortranarray(grid))
    assert np.array_equal(p2, paths) and np.array_equal(l2, lengths)
    # rows are trimmed to Lmax and the padding is -1
    assert paths.shape == (12, int(lengths.max()), 2)
    for i in range(12):
        assert np.all(paths[i, lengths[i]:] == -1)
        assert np.all(paths[i, :lengths[i]] >= 0)
    # nothing found: zero-length second axis, still int32 / contiguous
    p3, l3 = batch_astar([[0, 0]], [[1, 1]], np.full((4, 4), OCC, dtype=np.int8))
    assert p3.shape == (1, 0, 2) and l3.tolist() == [0] and p3.dtype == np.int32 and p3.flags["C_CONTIGUOUS"]
    # empty batch
    p4, l4 = batch_astar(np.zeros((0, 2)), np.zeros((0, 2)), grid)
    assert p4.shape == (0, 0, 2) and l4.shape == (0,) and l4.dtype == np.int32
    with pytest.raises(ValueError):
        batch_astar([[0, 0, 1]], [[1, 1]], grid)
    with pytest.raises(ValueError):
        batch_astar([[0, 0], [1, 1]], [[1, 1]], grid)
    with pytest.raises(ValueError):
        batch_astar([[0, 0]], [[1, 1]], np.zeros(5, dtype=np.int8))


# ---------------------------------------------------------------------------------------------------------------------
# BFS fields
# ---------------------------------------------------------------------------------------------------------------------

def test_bfs_field_matches_brute_force():
    rng = np.random.default_rng(21)
    for h, w, density, unknown in RANDOM_GRID_SPECS + [(1, 9, 0.2, 0.0), (7, 1, 0.2, 0.0)]:
        grid = random_grid(rng, h, w, density, unknown)
        for k in (1, 1, 3, 6):
            src = rng.integers(-2, [w + 2, h + 2], size=(k, 2)).astype(np.int32)  # includes blocked / off-map sources
            src = np.concatenate([src, src[:1]])                                     # and a duplicate
            got = bfs_distance_field(grid, src)
            ref = brute_dist(grid, [tuple(s) for s in src])
            assert got.dtype == np.float32 and got.shape == (h, w) and got.flags["C_CONTIGUOUS"]
            assert np.array_equal(got, ref.astype(np.float32))
            assert np.all(np.isinf(got[grid != FREE]))
    grid = random_grid(rng, 12, 12, 0.2)
    assert np.all(np.isinf(bfs_distance_field(grid, np.zeros((0, 2), dtype=np.int32))))
    assert np.all(np.isinf(bfs_distance_field(grid, [[-1, -1], [50, 50]])))


def test_goal_distance_field_is_single_source_bfs():
    rng = np.random.default_rng(22)
    grid = random_grid(rng, 30, 40, 0.25)
    free = np.argwhere(grid == FREE)[:, ::-1]
    for gx, gy in free[rng.integers(0, len(free), 5)]:
        f = goal_distance_field(grid, (int(gx), int(gy)))
        assert f[gy, gx] == 0.0
        assert np.array_equal(f, brute_dist(grid, [(gx, gy)]).astype(np.float32))
        assert np.array_equal(f, goal_distance_field(grid, np.array([gx, gy])))
    blocked = np.argwhere(grid == OCC)[0][::-1]
    assert np.all(np.isinf(goal_distance_field(grid, tuple(blocked))))
    assert np.all(np.isinf(goal_distance_field(grid, (-1, 3))))
    with pytest.raises(ValueError):
        goal_distance_field(grid, (1, 2, 3))


def test_bfs_field_agrees_with_legacy_reachability():
    rng = np.random.default_rng(23)
    grid = random_grid(rng, 30, 50, 0.3, 0.02)
    free = np.argwhere(grid == FREE)[:, ::-1]
    for sx, sy in free[rng.integers(0, len(free), 6)]:
        reach, dist = reachable_free_from_numba(int(sx), int(sy), grid, 50, 30)
        assert np.array_equal(goal_distance_field(grid, (int(sx), int(sy))), dist)


# ---------------------------------------------------------------------------------------------------------------------
# FieldCache
# ---------------------------------------------------------------------------------------------------------------------

def test_field_cache_hit_miss_and_shared_object():
    rng = np.random.default_rng(31)
    grid = random_grid(rng, 20, 30, 0.2)
    cache = FieldCache()
    assert cache.capacity == 256
    assert cache.stats()["hits"] == cache.stats()["misses"] == cache.stats()["evictions"] == 0
    goal = tuple(np.argwhere(grid == FREE)[3][::-1])
    f1 = cache.get_or_compute(goal, grid, 0, 0)
    assert cache.stats()["misses"] == 1 and cache.stats()["hits"] == 0
    f2 = cache.get_or_compute(goal, grid, 0, 0)
    assert f2 is f1 and cache.stats()["hits"] == 1
    assert np.array_equal(f1, goal_distance_field(grid, goal))
    assert f1.dtype == np.float32 and not f1.flags.writeable            # shared read-only view
    other = tuple(np.argwhere(grid == FREE)[9][::-1])
    assert cache.get_or_compute(other, grid, 0, 0) is not f1
    st = cache.stats()
    assert (st["hits"], st["misses"], st["evictions"], st["size"]) == (1, 2, 0, 2)
    assert (goal[0], goal[1], 0, 0) in cache and (goal[0], goal[1], 1, 0) not in cache and len(cache) == 2
    # a cached (read-only) field feeds the descent directly
    path = descend_field(f1, other[0], other[1], -1)
    assert len(path) == (f1[other[1], other[0]] + 1 if np.isfinite(f1[other[1], other[0]]) else 0)


def test_field_cache_lru_eviction_order():
    grid = np.full((8, 8), FREE, dtype=np.int8)
    cache = FieldCache(capacity=2)
    a, b, c = (1, 1), (2, 2), (3, 3)
    fa = cache.get_or_compute(a, grid, 0, 0)
    cache.get_or_compute(b, grid, 0, 0)
    assert cache.get_or_compute(a, grid, 0, 0) is fa          # touching a makes b the least recently used
    cache.get_or_compute(c, grid, 0, 0)                       # evicts b
    st = cache.stats()
    assert (st["hits"], st["misses"], st["evictions"], st["size"]) == (1, 3, 1, 2)
    assert (2, 2, 0, 0) not in cache and (1, 1, 0, 0) in cache and (3, 3, 0, 0) in cache
    assert cache.get_or_compute(a, grid, 0, 0) is fa          # a survived
    cache.get_or_compute(b, grid, 0, 0)                       # b was evicted -> miss, evicts c
    st = cache.stats()
    assert (st["hits"], st["misses"], st["evictions"]) == (2, 4, 2)
    assert (3, 3, 0, 0) not in cache
    with pytest.raises(ValueError):
        FieldCache(capacity=0)


def test_field_cache_clear():
    grid = np.full((6, 6), FREE, dtype=np.int8)
    cache = FieldCache(capacity=1)
    cache.get_or_compute((1, 1), grid, 0, 0)
    cache.get_or_compute((2, 2), grid, 0, 0)
    cache.get_or_compute((2, 2), grid, 0, 0)
    assert cache.stats()["evictions"] == 1
    cache.clear(reset_stats=False)
    assert len(cache) == 0 and cache.stats()["hits"] == 1 and cache.stats()["evictions"] == 1
    cache.get_or_compute((2, 2), grid, 0, 0)
    assert cache.stats()["misses"] == 3
    cache.clear()
    st = cache.stats()
    assert len(cache) == 0 and (st["hits"], st["misses"], st["evictions"], st["size"]) == (0, 0, 0, 0)
    cache.get_or_compute((2, 2), grid, 0, 0)
    assert cache.stats()["misses"] == 1


def test_field_cache_versions_never_return_a_stale_field():
    grid = np.full((7, 9), FREE, dtype=np.int8)
    grid[:, 4] = OCC
    grid[3, 4] = FREE                                          # a single door
    cache = FieldCache()
    goal = (7, 3)
    before = cache.get_or_compute(goal, grid, 5, 0)
    assert before[3, 1] == 6.0
    grid[3, 4] = OCC                                           # close the door: the map changed
    still = cache.get_or_compute(goal, grid, 5, 0)             # same versions = the caller promised nothing changed
    assert still is before
    fresh = cache.get_or_compute(goal, grid, 6, 0)             # bumped grid_version
    assert fresh is not before and np.isinf(fresh[3, 1]) and cache.stats()["misses"] == 2
    overlay = grid.copy()
    overlay[3, 6] = OCC                                        # dynamic overlay blocks a cell next to the goal
    dyn = cache.get_or_compute(goal, overlay, 6, 1)            # bumped dyn_version only
    assert dyn is not fresh and cache.stats()["misses"] == 3
    assert np.array_equal(dyn, goal_distance_field(overlay, goal))
    assert cache.get_or_compute(goal, grid, 6, 0) is fresh     # the old (grid_version, dyn_version) pair is still exact
    # a differently shaped grid under the same key must not return the old shape
    small = np.full((3, 3), FREE, dtype=np.int8)
    assert cache.get_or_compute(goal, small, 6, 0).shape == (3, 3)


def test_field_cache_random_mutation_sequence_is_always_fresh():
    rng = np.random.default_rng(41)
    grid = random_grid(rng, 16, 20, 0.15)
    overlay = np.zeros(grid.shape, dtype=bool)
    cache = FieldCache(capacity=8)
    grid_v = dyn_v = 0
    goals = [(int(x), int(y)) for x, y in np.argwhere(grid == FREE)[rng.integers(0, 100, 6)][:, ::-1]]
    for step in range(120):
        r = rng.random()
        if r < 0.15:
            y, x = rng.integers(0, 16), rng.integers(0, 20)
            grid[y, x] = OCC if grid[y, x] == FREE else FREE
            grid_v += 1
        elif r < 0.30:
            overlay[rng.integers(0, 16), rng.integers(0, 20)] ^= True
            dyn_v += 1
        planning = np.where(overlay, OCC, grid).astype(np.int8)
        goal = goals[rng.integers(0, len(goals))]
        got = cache.get_or_compute(goal, planning, grid_v, dyn_v)
        assert np.array_equal(got, goal_distance_field(planning, goal)), step
    st = cache.stats()
    assert st["hits"] > 0 and st["evictions"] >= 0 and st["hits"] + st["misses"] == 120


def test_field_cache_hit_rate_when_agents_share_goals():
    grid = tiled_map(5, 5, doors=True)
    rng = np.random.default_rng(5)
    free = np.argwhere(grid == FREE)[:, ::-1]
    goals = free[rng.integers(0, len(free), 8)]
    cache = FieldCache()
    for agent in range(128):
        cache.get_or_compute(tuple(goals[agent % 8]), grid, 0, 0)
    st = cache.stats()
    assert (st["misses"], st["hits"]) == (8, 120)
    assert st["hit_rate"] == pytest.approx(120 / 128)


# ---------------------------------------------------------------------------------------------------------------------
# descend_field
# ---------------------------------------------------------------------------------------------------------------------

def test_descend_field_length_and_validity_on_random_grids():
    rng = np.random.default_rng(51)
    checked = 0
    for h, w, density, unknown in RANDOM_GRID_SPECS:
        grid = random_grid(rng, h, w, density, unknown)
        free = np.argwhere(grid == FREE)[:, ::-1]
        for gx, gy in free[rng.integers(0, len(free), 4)]:
            field = goal_distance_field(grid, (int(gx), int(gy)))
            for sx, sy in free[rng.integers(0, len(free), 25)]:
                path = descend_field(field, int(sx), int(sy), -1)
                assert path.dtype == np.int32 and path.ndim == 2 and path.shape[1] == 2
                if not np.isfinite(field[sy, sx]):
                    assert path.shape == (0, 2)
                    continue
                assert len(path) == int(field[sy, sx]) + 1
                assert tuple(path[0]) == (sx, sy) and tuple(path[-1]) == (gx, gy)
                assert np.all(grid[path[:, 1], path[:, 0]] == FREE)
                assert np.all(np.abs(np.diff(path, axis=0)).sum(axis=1) == 1)
                assert np.all(np.diff(field[path[:, 1], path[:, 0]]) == -1.0)
                assert len(np.unique(path, axis=0)) == len(path)
                checked += 1
    assert checked >= 200


def test_descend_field_tie_break_order_and_limits():
    grid = np.full((10, 10), FREE, dtype=np.int8)
    down_right = descend_field(goal_distance_field(grid, (5, 5)), 2, 2, -1)
    # both "down" and "right" improve at every step from (2, 2): down (listed first) wins until it stops improving
    assert down_right.tolist() == [[2, 2], [2, 3], [2, 4], [2, 5], [3, 5], [4, 5], [5, 5]]
    up_left = descend_field(goal_distance_field(grid, (2, 2)), 5, 5, -1)
    assert up_left.tolist() == [[5, 5], [5, 4], [5, 3], [5, 2], [4, 2], [3, 2], [2, 2]]
    right_up = descend_field(goal_distance_field(grid, (8, 1)), 4, 4, -1)  # up beats right, both improve
    assert right_up.tolist() == [[4, 4], [4, 3], [4, 2], [4, 1], [5, 1], [6, 1], [7, 1], [8, 1]]
    left_down = descend_field(goal_distance_field(grid, (1, 8)), 4, 4, -1)  # down beats left
    assert left_down.tolist() == [[4, 4], [4, 5], [4, 6], [4, 7], [4, 8], [3, 8], [2, 8], [1, 8]]
    # equidistant sources on both sides: up beats down, left beats right
    vertical = bfs_distance_field(grid, np.array([[4, 0], [4, 8]], dtype=np.int32))
    assert descend_field(vertical, 4, 4, -1).tolist() == [[4, 4], [4, 3], [4, 2], [4, 1], [4, 0]]
    horizontal = bfs_distance_field(grid, np.array([[0, 4], [8, 4]], dtype=np.int32))
    assert descend_field(horizontal, 4, 4, -1).tolist() == [[4, 4], [3, 4], [2, 4], [1, 4], [0, 4]]
    assert descend_field(vertical, 4, 5, -1).tolist() == [[4, 5], [4, 6], [4, 7], [4, 8]]   # nearer to the lower source
    field = goal_distance_field(grid, (5, 5))
    assert descend_field(field, 2, 2, 3).tolist() == [[2, 2], [2, 3], [2, 4]]
    assert descend_field(field, 2, 2, 1).tolist() == [[2, 2]]
    assert descend_field(field, 2, 2, 0).shape == (0, 2)
    assert descend_field(field, 2, 2).shape == (7, 2)                    # max_len defaults to no cap
    assert descend_field(field, 2, 2, 100).shape == (7, 2)
    assert descend_field(field, 5, 5, -1).tolist() == [[5, 5]]           # already at the zero
    assert descend_field(field, -1, 3, -1).shape == (0, 2)              # start outside the map
    assert descend_field(field, 3, 10, -1).shape == (0, 2)
    # a multi-source field ends at the nearest zero
    two = bfs_distance_field(grid, np.array([[0, 0], [9, 9]], dtype=np.int32))
    assert tuple(descend_field(two, 8, 7, -1)[-1]) == (9, 9)
    assert tuple(descend_field(two, 1, 2, -1)[-1]) == (0, 0)


def test_descend_field_stops_when_nothing_improves_and_on_unreachable_start():
    grid = np.full((5, 5), FREE, dtype=np.int8)
    grid[:, 2] = OCC
    field = goal_distance_field(grid, (4, 2))
    assert np.isinf(field[2, 0])
    assert descend_field(field, 0, 2, -1).shape == (0, 2)                # unreachable start: no path
    assert descend_field(field, 2, 2, -1).shape == (0, 2)                # wall cell (inf)
    # a field with a spurious local minimum: descent ends there instead of looping
    bump = np.array([[3, 2, 1, 5, 0]], dtype=np.float32)
    assert descend_field(bump, 0, 0, -1).tolist() == [[0, 0], [1, 0], [2, 0]]


# ---------------------------------------------------------------------------------------------------------------------
# frontier flow field and hints
# ---------------------------------------------------------------------------------------------------------------------

def test_frontier_flow_field_matches_brute_force():
    rng = np.random.default_rng(61)
    for h, w, density, unknown in RANDOM_GRID_SPECS:
        grid = random_grid(rng, h, w, density, unknown)
        mask = rng.random((h, w)) < 0.02                       # includes frontier cells on non-free cells
        field = frontier_flow_field(grid, mask)
        ref = brute_dist(grid, [(int(x), int(y)) for y, x in np.argwhere(mask)])
        assert field.dtype == np.float32 and field.shape == (h, w) and field.flags["C_CONTIGUOUS"]
        assert np.array_equal(field, ref.astype(np.float32))
        assert np.all(field[mask & (grid == FREE)] == 0.0)
        assert np.all(np.isinf(field[grid != FREE]))
        # the field is the pointwise minimum of single-goal fields
        singles = [goal_distance_field(grid, (int(x), int(y))) for y, x in np.argwhere(mask & (grid == FREE))]
        if singles:
            assert np.array_equal(field, np.min(singles, axis=0))
    grid = random_grid(rng, 10, 10, 0.1)
    assert np.all(np.isinf(frontier_flow_field(grid, np.zeros((10, 10), dtype=bool))))
    assert np.array_equal(frontier_flow_field(grid, np.ones((10, 10), dtype=np.uint8)),
                          np.where(grid == FREE, 0.0, np.inf).astype(np.float32))
    with pytest.raises(ValueError):
        frontier_flow_field(grid, np.zeros((9, 10), dtype=bool))


def test_nearest_frontier_hint_directions_and_distances():
    rng = np.random.default_rng(62)
    grid = random_grid(rng, 24, 32, 0.25)
    free = np.argwhere(grid == FREE)
    mask = np.zeros(grid.shape, dtype=bool)
    fy, fx = free[rng.integers(0, len(free), 3)].T
    mask[fy, fx] = True
    field = frontier_flow_field(grid, mask)
    pos = free[rng.integers(0, len(free), 60)][:, ::-1].astype(np.int32)
    pos = np.concatenate([pos, np.array([[fx[0], fy[0]], [-1, 5], [40, 2], [0, 0]], dtype=np.int32)])  # frontier, off-map, wall
    direction, d = nearest_frontier_hint(field, pos)
    assert direction.dtype == np.float32 and d.dtype == np.float32
    assert direction.shape == (len(pos), 2) and d.shape == (len(pos),)
    for i, (x, y) in enumerate(pos):
        inside = 0 <= x < 32 and 0 <= y < 24
        if not inside:
            assert d[i] == np.inf and np.all(direction[i] == 0)
            continue
        assert d[i] == field[y, x]
        if d[i] == 0 or np.isinf(d[i]):
            assert np.all(direction[i] == 0)
            continue
        step = tuple(int(v) for v in direction[i])
        assert step in STEPS and np.linalg.norm(direction[i]) == 1.0
        assert field[y + step[1], x + step[0]] == d[i] - 1
        # first improving neighbour in the order up, down, left, right
        expect = next(s for s in STEPS if 0 <= x + s[0] < 32 and 0 <= y + s[1] < 24 and field[y + s[1], x + s[0]] < d[i])
        assert step == expect
        # following the hints reaches a frontier in exactly d steps
        cx, cy = int(x), int(y)
        for _ in range(int(d[i])):
            dr, _d = nearest_frontier_hint(field, np.array([[cx, cy]], dtype=np.int32))
            cx, cy = cx + int(dr[0, 0]), cy + int(dr[0, 1])
        assert mask[cy, cx]
    # empty input
    dr, dd = nearest_frontier_hint(field, np.zeros((0, 2), dtype=np.int32))
    assert dr.shape == (0, 2) and dd.shape == (0,)


def test_frontier_hint_on_open_map_uses_tie_break_order():
    grid = np.full((9, 9), FREE, dtype=np.int8)
    mask = np.zeros((9, 9), dtype=bool)
    mask[0, 0] = True
    field = frontier_flow_field(grid, mask)
    direction, d = nearest_frontier_hint(field, np.array([[4, 4], [0, 4], [4, 0], [0, 0]], dtype=np.int32))
    assert d.tolist() == [8.0, 4.0, 4.0, 0.0]
    assert direction.tolist() == [[0.0, -1.0], [0.0, -1.0], [-1.0, 0.0], [0.0, 0.0]]   # up before left on the diagonal
    both = np.zeros((9, 9), dtype=bool)
    both[4, 0] = both[4, 8] = True                                                        # equidistant left / right
    dr, dd = nearest_frontier_hint(frontier_flow_field(grid, both), np.array([[4, 4]], dtype=np.int32))
    assert dd.tolist() == [4.0] and dr.tolist() == [[-1.0, 0.0]]
    both = np.zeros((9, 9), dtype=bool)
    both[0, 4] = both[8, 4] = True                                                        # equidistant up / down
    dr, dd = nearest_frontier_hint(frontier_flow_field(grid, both), np.array([[4, 4]], dtype=np.int32))
    assert dd.tolist() == [4.0] and dr.tolist() == [[0.0, -1.0]]


# ---------------------------------------------------------------------------------------------------------------------
# windowed BFS
# ---------------------------------------------------------------------------------------------------------------------

def window_reference(grid, sx, sy, radius):
    """Windowed BFS reference: crop the window (outside the map = blocked) and run the brute-force relaxation."""
    h, w = grid.shape
    ww = 2 * radius + 1
    win = np.full((ww, ww), OCC, dtype=np.int8)
    for wy in range(ww):
        for wx in range(ww):
            mx, my = sx - radius + wx, sy - radius + wy
            if 0 <= mx < w and 0 <= my < h:
                win[wy, wx] = grid[my, mx]
    return brute_dist(win, [(radius, radius)])


def test_local_bfs_matches_windowed_brute_force():
    rng = np.random.default_rng(71)
    for h, w, density, unknown in RANDOM_GRID_SPECS:
        grid = random_grid(rng, h, w, density, unknown)
        for _ in range(12):
            sx, sy = int(rng.integers(-1, w + 1)), int(rng.integers(-1, h + 1))   # includes off-map starts
            radius = int(rng.integers(0, 10))
            reach, dist = local_bfs(grid, sx, sy, radius)
            ww = 2 * radius + 1
            assert reach.shape == dist.shape == (ww, ww)
            assert reach.dtype == np.bool_ and dist.dtype == np.float32
            usable = 0 <= sx < w and 0 <= sy < h and grid[sy, sx] == FREE
            ref = window_reference(grid, sx, sy, radius) if usable else np.full((ww, ww), np.inf)
            assert np.array_equal(dist, ref.astype(np.float32))
            assert np.array_equal(reach, np.isfinite(ref))


def test_local_bfs_agrees_with_legacy_where_the_window_covers_the_component():
    rng = np.random.default_rng(72)
    # (a) a window larger than the whole map: identical to the legacy full-map BFS
    grid = random_grid(rng, 15, 21, 0.25, 0.02)
    free = np.argwhere(grid == FREE)[:, ::-1]
    radius = 25
    for sx, sy in free[rng.integers(0, len(free), 5)]:
        reach, dist = local_bfs(grid, int(sx), int(sy), radius)
        ref_reach, ref_dist = reachable_free_from_numba(int(sx), int(sy), grid, 21, 15)
        ys, xs = np.mgrid[0:15, 0:21]
        assert np.array_equal(dist[ys - sy + radius, xs - sx + radius], ref_dist)
        assert np.array_equal(reach[ys - sy + radius, xs - sx + radius], ref_reach)
        assert reach.sum() == ref_reach.sum()                       # nothing outside the map is reachable
    # (b) a closed room inside a large map: the component fits the window, so the distances equal the legacy ones
    big = random_grid(rng, 40, 60, 0.2)
    big[10:19, 20:31] = OCC
    big[11:18, 21:30] = FREE                                          # a 7x9 room walled all around
    room = big[11:18, 21:30]
    room[rng.random(room.shape) < 0.2] = OCC
    big[14, 25] = FREE
    reach, dist = local_bfs(big, 25, 14, 6)
    ref_reach, ref_dist = reachable_free_from_numba(25, 14, big, 60, 40)
    assert ref_reach.sum() <= 63 and ref_reach[11:18, 21:30].sum() == ref_reach.sum()
    win_dist = np.full((13, 13), np.inf, dtype=np.float32)
    win_reach = np.zeros((13, 13), dtype=bool)
    for wy in range(13):
        for wx in range(13):
            mx, my = 25 - 6 + wx, 14 - 6 + wy
            if 0 <= mx < 60 and 0 <= my < 40:
                win_dist[wy, wx] = ref_dist[my, mx]
                win_reach[wy, wx] = ref_reach[my, mx]
    assert np.array_equal(dist, win_dist) and np.array_equal(reach, win_reach)
    # (c) in general a window can only lengthen distances and lose cells
    grid = random_grid(rng, 30, 40, 0.3)
    free = np.argwhere(grid == FREE)[:, ::-1]
    for sx, sy in free[rng.integers(0, len(free), 8)]:
        r = int(rng.integers(2, 9))
        reach, dist = local_bfs(grid, int(sx), int(sy), r)
        ref_reach, ref_dist = reachable_free_from_numba(int(sx), int(sy), grid, 40, 30)
        for wy in range(2 * r + 1):
            for wx in range(2 * r + 1):
                mx, my = sx - r + wx, sy - r + wy
                if reach[wy, wx]:
                    assert ref_reach[my, mx] and dist[wy, wx] >= ref_dist[my, mx]


def test_batch_local_bfs_matches_single_calls():
    rng = np.random.default_rng(73)
    grid = tiled_map(2, 2, doors=True)
    free = np.argwhere(grid == FREE)[:, ::-1].astype(np.int32)
    starts = np.concatenate([free[rng.integers(0, len(free), 30)], np.array([[0, 0], [-4, 7]], dtype=np.int32)])
    for radius in (0, 3, 16):
        reach, dist = batch_local_bfs(grid, starts, radius)
        w = 2 * radius + 1
        assert reach.shape == dist.shape == (len(starts), w, w)
        assert reach.dtype == np.bool_ and dist.dtype == np.float32
        assert reach.flags["C_CONTIGUOUS"] and dist.flags["C_CONTIGUOUS"]
        for i, (sx, sy) in enumerate(starts):
            r1, d1 = local_bfs(grid, int(sx), int(sy), radius)
            assert np.array_equal(reach[i], r1) and np.array_equal(dist[i], d1)
        assert not reach[-1].any() and np.all(np.isinf(dist[-1]))    # off-map start
    r0, d0 = batch_local_bfs(grid, np.zeros((0, 2), dtype=np.int32), 4)
    assert r0.shape == d0.shape == (0, 9, 9)
    with pytest.raises(ValueError):
        batch_local_bfs(grid, starts, -1)
    with pytest.raises(ValueError):
        local_bfs(grid, 3, 3, -2)


# ---------------------------------------------------------------------------------------------------------------------
# determinism across numba thread counts
# ---------------------------------------------------------------------------------------------------------------------

def test_results_do_not_depend_on_the_number_of_numba_threads():
    rng = np.random.default_rng(81)
    grid = tiled_map(5, 5, doors=True)
    free = np.argwhere(grid == FREE)[:, ::-1].astype(np.int32)
    starts = free[rng.integers(0, len(free), 96)]
    goals = free[rng.integers(0, len(free), 96)]
    original = numba.get_num_threads()
    many = min(4, numba.config.NUMBA_NUM_THREADS)
    runs = {}
    try:
        for n_threads in (1, many, 1):
            numba.set_num_threads(n_threads)
            assert numba.get_num_threads() == n_threads
            runs.setdefault(n_threads, []).append((batch_astar(starts, goals, grid), batch_local_bfs(grid, starts, 16)))
    finally:
        numba.set_num_threads(original)
    (p1, l1), (r1, d1) = runs[1][0]
    for (p2, l2), (r2, d2) in runs[many] + runs[1][1:]:
        assert np.array_equal(p1, p2) and np.array_equal(l1, l2)
        assert np.array_equal(r1, r2) and np.array_equal(d1, d2)
    assert l1.max() > 30                                              # the batch was not trivial
