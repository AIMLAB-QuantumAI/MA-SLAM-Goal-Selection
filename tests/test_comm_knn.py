"""Communication graph (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 7) and KNN encoding (section 4): hand-built layouts, brute-force references on
random inputs, shapes, padding, thread independence and timing."""
import json
import time

import numba
import numpy as np
import pytest

from sim2d.comm import OCCUPIED, CommConfig, CommState, comm_graph, metrics
from sim2d.faults import AgentStatus, FaultConfig, FaultInjector
from sim2d.ids import agent_ids
from sim2d.knn import KNN_FEATURES, aux_dim, build_aux, encode_knn, knn_neighbors
from tests.legacy_env_reference import bresenham_line_numba

ACTIVE, ACT, DOWN = int(AgentStatus.ACTIVE), int(AgentStatus.ACTUATOR_FAILED), int(AgentStatus.SHUTDOWN)


def status(*values):
    return np.array(values, dtype=np.int8)


def cfg(range_=30.0, los=False, enabled=True):
    return CommConfig(enabled=enabled, comm_range=range_, require_los=los)


def open_map(h=11, w=11):
    gt = np.zeros((h, w), dtype=np.int8)
    gt[0, :] = gt[-1, :] = gt[:, 0] = gt[:, -1] = OCCUPIED
    return gt


# ================================================================ communication graph: hand-built layouts
def test_defaults_and_config_validation():
    c = CommConfig()
    assert (c.enabled, c.comm_range, c.require_los) == (False, 30.0, False)
    for bad in (0.0, -1.0, float("nan")):
        with pytest.raises(ValueError):
            CommConfig(comm_range=bad)


def test_chain_through_a_relay_is_one_component_and_losing_the_relay_splits_it():
    pos = np.array([[0, 5], [25, 5], [50, 5]], dtype=np.int32)      # 25 apart, ends 50 apart, range 30
    for middle in (ACTIVE, ACT):
        st = comm_graph(pos, status(ACTIVE, middle, ACTIVE), cfg())
        assert st.adjacency.tolist() == [[False, True, False], [True, False, True], [False, True, False]]
        assert st.num_components == 1 and st.component_id.tolist() == [0, 0, 0]
        assert st.sizes.tolist() == [3] and st.largest_fraction == 1.0 and st.isolated_ids.tolist() == []
    relay = comm_graph(pos, status(ACTIVE, ACT, ACTIVE), cfg())
    assert relay.relay_ids.tolist() == [1]
    assert comm_graph(pos, status(ACTIVE, ACTIVE, ACTIVE), cfg()).relay_ids.tolist() == []
    dead = comm_graph(pos, status(ACTIVE, DOWN, ACTIVE), cfg())
    assert dead.num_components == 2 and dead.component_id.tolist() == [0, -1, 1]
    assert dead.sizes.tolist() == [1, 1] and dead.largest_fraction == 0.5 and dead.isolated_ids.tolist() == [0, 2]
    assert not dead.adjacency[1].any() and not dead.adjacency[:, 1].any()


def test_an_agent_out_of_range_is_isolated():
    pos = np.array([[0, 0], [3, 0], [0, 4], [100, 100]], dtype=np.float64)
    st = comm_graph(pos, np.zeros(4, np.int8), cfg(10.0))
    assert st.num_components == 2 and st.component_id.tolist() == [0, 0, 0, 1] and st.sizes.tolist() == [3, 1]
    assert st.isolated_ids.tolist() == [3] and st.largest_fraction == 0.75


def test_range_is_inclusive_and_symmetric():
    pos = np.array([[0, 0], [3, 4]], dtype=np.int32)
    assert comm_graph(pos, status(0, 0), cfg(5.0)).adjacency[0, 1]
    assert not comm_graph(pos, status(0, 0), cfg(4.999)).adjacency[0, 1]
    st = comm_graph(pos, status(0, 0), cfg(5.0))
    assert (st.adjacency == st.adjacency.T).all() and not st.adjacency.diagonal().any()


def test_line_of_sight_blocks_edges_across_walls():
    gt = open_map()
    gt[:, 5] = OCCUPIED
    pos = np.array([[2, 5], [8, 5], [3, 2]], dtype=np.int32)
    no_los = comm_graph(pos, status(0, 0, 0), cfg(30.0, los=False), gt)
    assert no_los.adjacency[0, 1] and no_los.num_components == 1        # a wall does not matter without require_los
    los = comm_graph(pos, status(0, 0, 0), cfg(30.0, los=True), gt)
    assert not los.adjacency[0, 1] and not los.adjacency[1, 2]          # the wall separates agent 1 from the others
    assert los.adjacency[0, 2] and los.component_id.tolist() == [0, 1, 0] and los.isolated_ids.tolist() == [1]
    gt[5, 5] = 0                                                        # open a door on the line between agents 0 and 1
    assert comm_graph(pos, status(0, 0, 0), cfg(30.0, los=True), gt).adjacency[0, 1]


def test_line_of_sight_ignores_the_endpoint_cells_and_needs_endpoints_inside_the_map():
    gt = open_map()
    pos = np.array([[1, 1], [2, 1]], dtype=np.int32)                    # neighbouring cells: nothing in between
    assert comm_graph(pos, status(0, 0), cfg(30.0, los=True), gt).adjacency[0, 1]
    gt[1, 2] = OCCUPIED                                                 # an agent standing on a wall cell keeps its links
    assert comm_graph(pos, status(0, 0), cfg(30.0, los=True), gt).adjacency[0, 1]
    outside = np.array([[1, 1], [-1, 1]], dtype=np.int32)
    assert not comm_graph(outside, status(0, 0), cfg(30.0, los=True), gt).adjacency[0, 1]


def test_line_of_sight_uses_the_same_bresenham_cells_as_the_environment_lidar():
    gt = open_map(15, 15)
    gt[7, 8] = OCCUPIED
    src, dst = (2, 5), (12, 9)
    cells = bresenham_line_numba(src[0], src[1], dst[0], dst[1])
    assert any(tuple(c) == (8, 7) for c in cells[1:-1])                 # the single wall cell is on the legacy line
    pos = np.array([src, dst], dtype=np.int32)
    assert not comm_graph(pos, status(0, 0), cfg(50.0, los=True), gt).adjacency[0, 1]
    gt[7, 8] = 0
    gt[6, 8] = gt[8, 8] = OCCUPIED                                      # the cells above and below the line are not on it
    assert not any(gt[c[1], c[0]] == OCCUPIED for c in cells[1:-1])
    assert comm_graph(pos, status(0, 0), cfg(50.0, los=True), gt).adjacency[0, 1]


def test_disabled_comm_is_a_complete_graph_among_live_agents_regardless_of_range_and_walls():
    gt = open_map()
    gt[:, 5] = OCCUPIED
    pos = np.array([[2, 5], [8, 5], [1000, 1000], [3, 3]], dtype=np.float64)
    st = comm_graph(pos, status(ACTIVE, ACT, ACTIVE, DOWN), cfg(1.0, los=True, enabled=False), gt)
    want = np.ones((4, 4), bool)
    want[3, :] = want[:, 3] = False
    np.fill_diagonal(want, False)
    assert (st.adjacency == want).all()
    assert st.component_id.tolist() == [0, 0, 0, -1] and st.num_components == 1 and st.sizes.tolist() == [3]
    assert st.largest_fraction == 1.0 and st.isolated_ids.tolist() == [] and st.relay_ids.tolist() == [1]
    comm_graph(pos, status(0, 0, 0, 0), cfg(1.0, los=True, enabled=False))     # no gt_map needed when disabled


def test_shutdown_agents_are_excluded_and_all_shutdown_gives_an_empty_graph():
    pos = np.array([[0, 0], [1, 0], [2, 0]], dtype=np.float64)
    st = comm_graph(pos, status(DOWN, ACT, DOWN), cfg())
    assert st.component_id.tolist() == [-1, 0, -1] and st.isolated_ids.tolist() == [1] and st.num_nodes == 1
    for enabled in (True, False):
        empty = comm_graph(pos, status(DOWN, DOWN, DOWN), cfg(enabled=enabled))
        assert empty.num_components == 0 and empty.sizes.shape == (0,) and empty.largest_fraction == 0.0
        assert (empty.component_id == -1).all() and not empty.adjacency.any()
        assert empty.isolated_ids.size == 0 and empty.relay_ids.size == 0


def test_single_agent_and_lone_survivor():
    st = comm_graph(np.zeros((1, 2)), status(ACTIVE), cfg())
    assert isinstance(st, CommState)
    assert st.num_components == 1 and st.isolated_ids.tolist() == [0] and st.largest_fraction == 1.0
    assert comm_graph(np.zeros((0, 2)), np.zeros(0, np.int8), cfg()).num_components == 0


def test_metrics_has_the_documented_keys_and_uses_agent_ids():
    pos = np.array([[0, 0], [1, 0], [90, 90], [91, 90], [50, 50]], dtype=np.float64)
    ids = agent_ids(5)
    m = metrics(comm_graph(pos, status(ACTIVE, ACT, ACTIVE, ACTIVE, ACT), cfg(10.0)), ids)
    assert set(m) == {"num_components", "largest_fraction", "isolated_ids", "relay_ids"}
    assert m == {"num_components": 3, "largest_fraction": 0.4, "isolated_ids": ["agent_005"],
                 "relay_ids": ["agent_002", "agent_005"]}
    assert json.loads(json.dumps(m)) == m                                # plain Python types only


def test_comm_graph_input_validation_and_input_flavours():
    pos = np.array([[0, 0], [1, 0]], dtype=np.int32)
    with pytest.raises(ValueError, match="gt_map"):
        comm_graph(pos, status(0, 0), cfg(los=True))
    for bad_pos in (np.zeros(4), np.zeros((2, 3))):
        with pytest.raises(ValueError):
            comm_graph(bad_pos, status(0, 0), cfg())
    with pytest.raises(ValueError):
        comm_graph(pos, status(0, 0, 0), cfg())
    with pytest.raises(ValueError):
        comm_graph(pos, status(0, 0), cfg(los=True), np.zeros(4, np.int8))
    ro = pos.astype(np.float64)
    ro.flags.writeable = False                                           # read-only inputs (e.g. FaultInjector.statuses)
    inj = FaultInjector(FaultConfig(enabled=True), 2, np.random.default_rng(0))
    a = comm_graph(ro, inj.statuses, cfg(), np.zeros((3, 3), np.int8))
    b = comm_graph(pos, np.zeros(2, np.int8), cfg())
    assert (a.adjacency == b.adjacency).all() and (a.component_id == b.component_id).all()
    assert comm_graph(pos, status(0, 0), cfg(los=True), np.zeros((3, 3), np.int64)).adjacency[0, 1]   # any gt_map dtype


# ================================================================ communication graph: brute-force reference
def ref_comm(pos, st, conf, gt):
    n = len(pos)
    alive = st != DOWN
    adj = np.zeros((n, n), bool)
    for i in range(n):
        for j in range(i + 1, n):
            if not (alive[i] and alive[j]):
                continue
            if conf.enabled:
                dx, dy = pos[j][0] - pos[i][0], pos[j][1] - pos[i][1]
                if not dx * dx + dy * dy <= conf.comm_range ** 2:
                    continue
                if conf.require_los:
                    (x0, y0), (x1, y1) = (int(np.floor(v + 0.5)) for v in pos[i]), (int(np.floor(v + 0.5)) for v in pos[j])
                    h, w = gt.shape
                    if not (0 <= x0 < w and 0 <= x1 < w and 0 <= y0 < h and 0 <= y1 < h):
                        continue
                    line = bresenham_line_numba(x0, y0, x1, y1)[1:-1]
                    if any(gt[c[1], c[0]] == OCCUPIED for c in line):
                        continue
            adj[i, j] = adj[j, i] = True
    comp = np.full(n, -1)
    k = 0
    for s in range(n):
        if not alive[s] or comp[s] >= 0:
            continue
        stack, comp[s] = [s], k
        while stack:
            u = stack.pop()
            for v in np.flatnonzero(adj[u]):
                if comp[v] < 0:
                    comp[v] = k
                    stack.append(v)
        k += 1
    return adj, comp, k


@pytest.mark.parametrize("n", [1, 2, 8, 32, 128])
def test_comm_graph_matches_a_brute_force_reference_on_random_layouts(n):
    rng = np.random.default_rng(n)
    for case in range(12):
        h, w = 30, 50
        gt = np.where(rng.random((h, w)) < 0.2, OCCUPIED, 0).astype(np.int8)
        if case % 2:
            pos = rng.integers(-2, 52, size=(n, 2)).astype(np.float64) if case % 4 == 1 else rng.uniform(-2, 52, size=(n, 2))
        else:
            pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)
        st = rng.choice([ACTIVE, ACT, DOWN], size=n, p=[0.6, 0.2, 0.2]).astype(np.int8)
        conf = CommConfig(enabled=bool(case % 5), comm_range=float(rng.choice([3.0, 8.0, 15.0, 60.0])),
                          require_los=bool(case % 3))
        got = comm_graph(pos, st, conf, gt)
        adj, comp, k = ref_comm(pos, st, conf, gt)
        assert (got.adjacency == adj).all(), (n, case)
        assert (got.adjacency == got.adjacency.T).all() and not got.adjacency.diagonal().any()
        assert got.component_id.dtype == np.int32 and got.component_id.tolist() == comp.tolist()
        assert got.num_components == k
        sizes = np.bincount(comp[comp >= 0], minlength=k)
        assert got.sizes.tolist() == sizes.tolist()
        nodes = int((st != DOWN).sum())
        assert got.largest_fraction == (sizes.max() / nodes if nodes else 0.0)
        assert got.isolated_ids.tolist() == [i for i in range(n) if st[i] != DOWN and sizes[comp[i]] == 1]
        assert got.relay_ids.tolist() == [i for i in range(n) if st[i] == ACT]
        assert got.isolated_ids.dtype == np.int32 and got.relay_ids.dtype == np.int32


def test_a_relay_can_be_the_only_link_between_two_groups():
    left = np.array([[2, 3], [3, 5]], dtype=np.float64)
    right = np.array([[38, 3], [39, 5]], dtype=np.float64)
    bridge = np.array([[20, 4]], dtype=np.float64)                       # 18 from each side, sides 36 apart, range 20
    pos = np.vstack([left, bridge, right])
    up = comm_graph(pos, status(0, 0, ACT, 0, 0), cfg(20.0))
    assert up.num_components == 1 and up.relay_ids.tolist() == [2]
    down = comm_graph(pos, status(0, 0, DOWN, 0, 0), cfg(20.0))
    assert down.num_components == 2 and down.sizes.tolist() == [2, 2] and down.largest_fraction == 0.5


# ================================================================ timing and threads
def best_of(fn, repeats=30):
    fn()
    times = []
    for _ in range(repeats):
        t = time.perf_counter()
        fn()
        times.append(time.perf_counter() - t)
    return min(times)


def random_fleet(n, seed=0, w=250, h=150):
    rng = np.random.default_rng(seed)
    pos = np.stack([rng.integers(1, w - 1, n), rng.integers(1, h - 1, n)], axis=1).astype(np.int32)
    gt = np.zeros((h, w), dtype=np.int8)
    gt[0, :] = gt[-1, :] = gt[:, 0] = gt[:, -1] = OCCUPIED
    gt[rng.random((h, w)) < 0.15] = OCCUPIED
    return pos, rng.choice([ACTIVE, ACT, DOWN], size=n, p=[0.8, 0.1, 0.1]).astype(np.int8), gt


def test_comm_graph_with_128_agents_takes_under_3_ms_after_warm_up():
    pos, st, gt = random_fleet(128)
    for conf in (cfg(30.0, los=True), cfg(30.0, los=False), cfg(enabled=False)):
        assert best_of(lambda: comm_graph(pos, st, conf, gt)) < 3e-3, conf
    worst = cfg(1e9, los=True)                                            # every pair inside the range: all lines are walked
    assert best_of(lambda: comm_graph(pos, st, worst, gt)) < 3e-3


def test_comm_graph_is_independent_of_the_number_of_threads():
    pos, st, gt = random_fleet(128, seed=3)
    conf = cfg(40.0, los=True)
    base = comm_graph(pos, st, conf, gt)
    prev = numba.get_num_threads()
    try:
        numba.set_num_threads(1)
        one = comm_graph(pos, st, conf, gt)
    finally:
        numba.set_num_threads(prev)
    assert (base.adjacency == one.adjacency).all() and (base.component_id == one.component_id).all()


# ================================================================ KNN
def ref_knn(pos, can, comp, k, radius):
    n = len(pos)
    idx = np.full((n, k), -1, np.int32)
    rel = np.zeros((n, k, 2), np.float32)
    dist = np.zeros((n, k), np.float32)
    for i in range(n):
        if not can[i]:
            continue
        cands = []
        for j in range(n):
            if j == i or not can[j] or comp[j] != comp[i]:
                continue
            dx, dy = pos[j][0] - pos[i][0], pos[j][1] - pos[i][1]
            d2 = dx * dx + dy * dy
            if d2 <= radius * radius:
                cands.append((d2, j))
        cands.sort()                                                       # distance, then index
        for s, (d2, j) in enumerate(cands[:k]):
            idx[i, s] = j
            rel[i, s] = (pos[j][0] - pos[i][0], pos[j][1] - pos[i][1])
            dist[i, s] = np.sqrt(np.float64(d2))
    return idx, rel, dist


def random_knn_inputs(rng, n, integer):
    if integer:
        pos = rng.integers(0, 9, size=(n, 2)).astype(np.float64 if rng.integers(2) else np.int32)   # dense: many ties, duplicates
    else:
        pos = rng.uniform(0, 60, size=(n, 2))
    can = rng.random(n) < 0.8
    comp = rng.integers(0, 3, size=n).astype(np.int32)
    return pos, can, comp


@pytest.mark.parametrize("n", [1, 2, 8, 128])
@pytest.mark.parametrize("k", [0, 1, 8])
def test_knn_matches_brute_force_on_random_inputs(n, k):
    rng = np.random.default_rng(1000 * n + k)
    for case in range(10):
        pos, can, comp = random_knn_inputs(rng, n, integer=bool(case % 2))
        if case in (4, 5):
            comp[:] = 0                                                    # one component
        radius = float(rng.choice([2.0, 5.0, 12.5, 200.0]))
        got = knn_neighbors(pos, can, comp, k, radius)
        want = ref_knn(pos, can, comp, k, radius)
        for g, w, name in zip(got, want, ("idx", "rel", "dist")):
            assert g.shape == w.shape and g.dtype == w.dtype, (n, k, case, name)
            assert np.array_equal(g, w), (n, k, case, name)


@pytest.mark.parametrize("n", [1, 2, 8, 128])
@pytest.mark.parametrize("k", [0, 1, 8])
def test_knn_structural_properties(n, k):
    rng = np.random.default_rng(7 * n + k)
    pos, can, comp = random_knn_inputs(rng, n, integer=True)
    radius = 4.0
    idx, rel, dist = knn_neighbors(pos, can, comp, k, radius)
    assert idx.shape == (n, k) and rel.shape == (n, k, 2) and dist.shape == (n, k)
    assert idx.dtype == np.int32 and rel.dtype == np.float32 and dist.dtype == np.float32
    p = np.asarray(pos, dtype=np.float64)
    for i in range(n):
        row = idx[i]
        valid = row >= 0
        assert valid.tolist() == sorted(valid.tolist(), reverse=True)      # valid entries first, padding after
        assert (rel[i][~valid] == 0).all() and (dist[i][~valid] == 0).all()
        if not can[i]:
            assert not valid.any()                                          # silent agents get no neighbours
        for s in np.flatnonzero(valid):
            j = row[s]
            assert j != i and can[j] and comp[j] == comp[i]                 # other, communicating, same component
            assert dist[i, s] <= radius
            assert np.allclose(rel[i, s], p[j] - p[i]) and np.isclose(dist[i, s], np.linalg.norm(p[j] - p[i]), atol=1e-6)
        d = dist[i][valid]
        assert (np.diff(d) >= 0).all()
        same = np.diff(d) == 0
        assert (np.diff(row[valid])[same] > 0).all()                        # ties by index
        if valid.sum() < k:                                                 # padding means the candidates ran out
            all_c = [j for j in range(n) if j != i and can[i] and can[j] and comp[j] == comp[i]
                     and np.sum((p[j] - p[i]) ** 2) <= radius ** 2]
            assert len(all_c) == valid.sum()


def test_knn_hand_built_line_with_ties_padding_and_radius():
    pos = np.array([[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1], [10, 0]], dtype=np.int32)
    comp = np.zeros(6, np.int32)
    can = np.ones(6, bool)
    idx, rel, dist = knn_neighbors(pos, can, comp, 6, 5.0)
    assert idx[0].tolist() == [1, 2, 3, 4, -1, -1]                          # four at distance 1: ties resolved by index
    assert dist[0].tolist() == [1.0, 1.0, 1.0, 1.0, 0.0, 0.0]
    assert rel[0][:4].tolist() == [[1, 0], [-1, 0], [0, 1], [0, -1]] and (rel[0][4:] == 0).all()
    assert idx[5].tolist() == [-1] * 6                                      # too far from everybody
    assert idx[1].tolist() == [0, 3, 4, 2, -1, -1]                          # 0 at 1; 3 and 4 at sqrt2; 2 at 2
    assert idx[1][:1].tolist() == [0] and dist[1, 3] == 2.0
    idx, _, _ = knn_neighbors(pos, can, comp, 2, 5.0)
    assert idx[0].tolist() == [1, 2]                                        # k truncates after the tie-broken sort
    inclusive = knn_neighbors(np.array([[0, 0], [3, 4]], dtype=np.int32), np.ones(2, bool), np.zeros(2, np.int32), 1, 5.0)
    assert inclusive[0].tolist() == [[1], [0]] and inclusive[2].tolist() == [[5.0], [5.0]]
    exclusive = knn_neighbors(np.array([[0, 0], [3, 4]], dtype=np.int32), np.ones(2, bool), np.zeros(2, np.int32), 1, 4.99)
    assert exclusive[0].tolist() == [[-1], [-1]]


def test_knn_only_pairs_agents_of_the_same_component_that_can_communicate():
    pos = np.array([[0, 0], [1, 0], [2, 0], [3, 0]], dtype=np.int32)
    comp = np.array([0, 1, 0, 1], dtype=np.int32)
    idx, _, _ = knn_neighbors(pos, np.ones(4, bool), comp, 3, 10.0)
    assert idx.tolist() == [[2, -1, -1], [3, -1, -1], [0, -1, -1], [1, -1, -1]]
    idx, _, _ = knn_neighbors(pos, np.array([True, True, True, False]), np.zeros(4, np.int32), 3, 10.0)
    assert idx.tolist() == [[1, 2, -1], [0, 2, -1], [1, 0, -1], [-1, -1, -1]]     # agent 3 is silent and nobody's neighbour


def test_knn_zero_k_and_single_agent_return_empty_or_padded_arrays():
    pos = np.array([[0, 0], [1, 1]], dtype=np.float64)
    idx, rel, dist = knn_neighbors(pos, np.ones(2, bool), np.zeros(2, np.int32), 0, 5.0)
    assert idx.shape == (2, 0) and rel.shape == (2, 0, 2) and dist.shape == (2, 0)
    assert idx.dtype == np.int32 and rel.dtype == np.float32 and dist.dtype == np.float32
    idx, rel, dist = knn_neighbors(pos[:1], np.ones(1, bool), np.zeros(1, np.int32), 8, 5.0)
    assert (idx == -1).all() and (rel == 0).all() and (dist == 0).all() and idx.shape == (1, 8)
    idx, _, _ = knn_neighbors(pos[:0], np.zeros(0, bool), np.zeros(0, np.int32), 4, 5.0)
    assert idx.shape == (0, 4)


def test_knn_input_validation_and_flavours():
    pos = np.array([[0, 0], [1, 1]], dtype=np.float64)
    can, comp = np.ones(2, bool), np.zeros(2, np.int32)
    for bad_k in (-1, 1.5, True, "3", None):
        with pytest.raises(ValueError):
            knn_neighbors(pos, can, comp, bad_k, 5.0)
    for bad_r in (0.0, -1.0, float("nan")):
        with pytest.raises(ValueError):
            knn_neighbors(pos, can, comp, 2, bad_r)
    with pytest.raises(ValueError):
        knn_neighbors(pos[:, :1], can, comp, 2, 5.0)
    with pytest.raises(ValueError):
        knn_neighbors(pos, can[:1], comp, 2, 5.0)
    ro = pos.copy()
    ro.flags.writeable = False
    ro_can = can.copy()
    ro_can.flags.writeable = False
    a = knn_neighbors(ro, ro_can, comp.astype(np.int64), np.int64(2), np.float32(5.0))
    b = knn_neighbors(pos, can, comp, 2, 5.0)
    assert all(np.array_equal(x, y) for x, y in zip(a, b))
    inf = knn_neighbors(pos, can, comp, 1, float("inf"))
    assert inf[0].tolist() == [[1], [0]]


def test_knn_is_deterministic_and_independent_of_the_number_of_threads():
    rng = np.random.default_rng(42)
    pos, can, comp = random_knn_inputs(rng, 128, integer=True)
    base = knn_neighbors(pos, can, comp, 8, 5.0)
    again = knn_neighbors(pos, can, comp, 8, 5.0)
    prev = numba.get_num_threads()
    try:
        numba.set_num_threads(1)
        one = knn_neighbors(pos, can, comp, 8, 5.0)
        numba.set_num_threads(min(3, prev))
        few = knn_neighbors(pos, can, comp, 8, 5.0)
    finally:
        numba.set_num_threads(prev)
    for other in (again, one, few):
        assert all(np.array_equal(x, y) for x, y in zip(base, other))


def test_knn_with_128_agents_is_fast():
    rng = np.random.default_rng(0)
    pos = rng.uniform(0, 250, size=(128, 2))
    can, comp = np.ones(128, bool), np.zeros(128, np.int32)
    assert best_of(lambda: knn_neighbors(pos, can, comp, 8, 60.0)) < 3e-3


# ---------------------------------------------------------------- encoding
def test_encode_knn_features_padding_and_relay_flag():
    pos = np.array([[0, 0], [3, 4], [-6, 8], [1, 0]], dtype=np.float64)
    can, comp = np.ones(4, bool), np.zeros(4, np.int32)
    idx, rel, dist = knn_neighbors(pos, can, comp, 3, 10.0)
    relay = np.array([False, True, False, True])
    R = 10.0
    enc = encode_knn(idx, rel, dist, relay, R)
    assert enc.shape == (4, 3, KNN_FEATURES) and enc.dtype == np.float32
    assert idx[0].tolist() == [3, 1, 2]                                    # distances 1, 5, 10
    np.testing.assert_allclose(enc[0, 0], [0.1, 0.0, 0.1, 1.0, 1.0], rtol=1e-6)      # agent 3 is a relay
    np.testing.assert_allclose(enc[0, 1], [0.3, 0.4, 0.5, 1.0, 1.0], rtol=1e-6)      # agent 1 is a relay
    np.testing.assert_allclose(enc[0, 2], [-0.6, 0.8, 1.0, 0.0, 1.0], rtol=1e-6)     # agent 2 is not
    assert (enc[..., 4] == (idx >= 0)).all() and (np.abs(enc[..., :3]) <= 1.0).all()
    # padded slots are all zero even when the last agent (wrap-around index -1) is a relay
    idx2, rel2, dist2 = knn_neighbors(pos, can, comp, 6, 6.0)
    enc2 = encode_knn(idx2, rel2, dist2, np.array([False, False, False, True]), 6.0)
    pad = idx2 < 0
    assert pad.any() and (enc2[pad] == 0).all()


def test_encode_knn_edge_cases_and_validation():
    idx, rel, dist = knn_neighbors(np.zeros((3, 2)), np.ones(3, bool), np.zeros(3, np.int32), 0, 5.0)
    assert encode_knn(idx, rel, dist, np.zeros(3, bool), 5.0).shape == (3, 0, KNN_FEATURES)
    idx = np.array([[1, -1], [0, -1]], dtype=np.int32)
    rel = np.zeros((2, 2, 2), np.float32)
    dist = np.zeros((2, 2), np.float32)
    for bad_r in (0.0, -1.0, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            encode_knn(idx, rel, dist, np.zeros(2, bool), bad_r)
    with pytest.raises(ValueError):
        encode_knn(idx, rel[:, :1], dist, np.zeros(2, bool), 5.0)
    with pytest.raises(ValueError):
        encode_knn(idx, rel, dist, np.zeros(3, bool), 5.0)


def test_build_aux_layout_and_values():
    n, k = 3, 2
    knn = np.arange(n * k * KNN_FEATURES, dtype=np.float32).reshape(n, k, KNN_FEATURES)
    st = np.array([ACTIVE, ACT, DOWN], dtype=np.int8)
    hint = np.array([[1, 0, 0.5], [0, -1, 0.25], [0.6, 0.8, 0.0]], dtype=np.float32)
    aux = build_aux(knn, st, hint)
    assert aux.shape == (n, k * KNN_FEATURES + 6) == (n, aux_dim(k)) and aux.dtype == np.float32
    assert np.array_equal(aux[:, :10], knn.reshape(n, 10))                   # neighbour-major, feature-minor
    assert aux[:, 10:13].tolist() == [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
    assert np.array_equal(aux[:, 13:], hint)
    assert aux_dim(0) == 6 and aux_dim(8) == 46


def test_build_aux_edge_cases_and_validation():
    aux = build_aux(np.zeros((2, 0, KNN_FEATURES), np.float32), np.array([0, 2], np.int8), np.ones((2, 3), np.float32))
    assert aux.tolist() == [[1, 0, 0, 1, 1, 1], [0, 0, 1, 1, 1, 1]]
    knn = np.zeros((2, 1, KNN_FEATURES), np.float32)
    hint = np.zeros((2, 3), np.float32)
    for bad in (np.array([0, 3]), np.array([-1, 0])):
        with pytest.raises(ValueError):
            build_aux(knn, bad, hint)
    with pytest.raises(ValueError):
        build_aux(knn, np.zeros(3, np.int8), hint)
    with pytest.raises(ValueError):
        build_aux(knn, np.zeros(2, np.int8), np.zeros((2, 2), np.float32))
    with pytest.raises(ValueError):
        build_aux(np.zeros((2, 1, 4), np.float32), np.zeros(2, np.int8), hint)
    assert build_aux(np.zeros((0, 3, KNN_FEATURES), np.float32), np.zeros(0, np.int8), np.zeros((0, 3), np.float32)).shape == (0, 21)


def test_full_pipeline_from_faults_through_comm_to_aux():
    n, k, radius = 128, 8, 25.0
    pos, _, gt = random_fleet(n, seed=9)
    inj = FaultInjector(FaultConfig(enabled=True, schedule=[(0, i, "shutdown" if i % 5 == 0 else "actuator")
                                                          for i in range(0, n, 3)]), n, np.random.default_rng(0))
    inj.scheduled(0)
    state = comm_graph(pos, inj.statuses, cfg(30.0, los=True), gt)
    idx, rel, dist = knn_neighbors(pos, inj.can_communicate(), state.component_id, k, radius)
    assert (idx[inj.statuses == DOWN] == -1).all() and not np.isin(idx, np.flatnonzero(inj.statuses == DOWN)).any()
    for i in range(n):
        for j in idx[i][idx[i] >= 0]:
            assert state.component_id[j] == state.component_id[i]
    hint = np.zeros((n, 3), np.float32)
    aux = build_aux(encode_knn(idx, rel, dist, inj.is_relay(), radius), inj.statuses, hint)
    assert aux.shape == (n, aux_dim(k)) and np.isfinite(aux).all()
    one_hot = aux[:, k * KNN_FEATURES: k * KNN_FEATURES + 3]
    assert (one_hot.argmax(axis=1) == inj.statuses).all() and (one_hot.sum(axis=1) == 1).all()
