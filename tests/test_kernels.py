"""sim2d.kernels against the frozen legacy env (tests/legacy_env_reference.py) and against slow Python references.

The legacy functions are the oracles wherever they exist (information gain, lidar, move resolution, observation channel
3); the parts that are new (immobile agents, dynamic cells, local crops, penalty parameters) are checked against short
Python re-implementations written from the spec, plus hand-built scenarios.
"""
import time

import numba
import numpy as np
import pytest

from sim2d import kernels as K
from tests.legacy_env_reference import (
    MultiAgentExplorationEnv,
    estimate_ig_map_numba,
    lidar_visible_new_cells_numba,
    ray_endpoints_numba,
)

UNKNOWN, FREE, OCC = 0, 1, -1


# ---------------------------------------------------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def legacy_env():
    return MultiAgentExplorationEnv(num_agents=1)


def random_gt(rng, h, w, wall_p):
    return np.where(rng.random((h, w)) < wall_p, OCC, 0).astype(np.int8)


def known_map(rng, gt, unknown_frac=0.5, blobs=False):
    """Map as the env builds it: known cells carry the ground truth, the rest is UNKNOWN."""
    h, w = gt.shape
    if blobs:  # contiguous known regions leave fully explored interiors
        known = np.zeros((h, w), dtype=bool)
        yy, xx = np.mgrid[:h, :w]
        for _ in range(int(rng.integers(1, 6))):
            cy, cx = int(rng.integers(0, h)), int(rng.integers(0, w))
            rad = rng.uniform(2.0, max(3.0, min(h, w) / 1.5))
            known |= (yy - cy) ** 2 + (xx - cx) ** 2 <= rad**2
    else:
        known = rng.random((h, w)) >= unknown_frac
    return np.where(known, np.where(gt == OCC, OCC, FREE), UNKNOWN).astype(np.int8)


def arbitrary_map(rng, h, w):
    """Independent random values: not consistent with any ground truth, which the kernels must not care about."""
    p = rng.dirichlet(np.ones(3))
    return rng.choice(np.array([OCC, UNKNOWN, FREE], dtype=np.int8), size=(h, w), p=p).astype(np.int8)


def legacy_layout(tiles=(1, 1)):
    env = MultiAgentExplorationEnv(num_agents=1)
    return np.tile(env.gt_map.copy(), (tiles[1], tiles[0]))


# ---------------------------------------------------------------------------------------------------------------------
# 1) information gain
# ---------------------------------------------------------------------------------------------------------------------
def test_endpoint_table_matches_legacy_ray_endpoints():
    # includes radii and ray counts whose cos/sin land exactly on .5 (ties round to even, so the offset depends on x)
    for radius, rays in [(5, 24), (5, 48), (5, 12), (3, 16), (7, 30), (2, 8), (10, 64), (1, 4), (0, 8)]:
        dcos, dsin = K._ray_deltas(radius, rays)
        tab_x = K._endpoint_table(60, dcos)
        tab_y = K._endpoint_table(45, dsin)
        for x in range(60):
            for y in (0, 1, 2, 17, 44):
                ends = ray_endpoints_numba(x, y, radius, rays)
                assert np.array_equal(tab_x[x], ends[:, 0]), (radius, rays, x)
                assert np.array_equal(tab_y[y], ends[:, 1]), (radius, rays, y)


@pytest.mark.parametrize("seed", range(60))
def test_ig_map_fast_equals_legacy_on_random_maps(seed):
    rng = np.random.default_rng(seed)
    h, w = int(rng.integers(5, 36)), int(rng.integers(5, 56))
    radius = int(rng.integers(0, 9))
    rays = int(rng.choice([1, 4, 8, 12, 16, 24, 30, 48]))
    kind = seed % 3
    if kind == 0:
        gm = arbitrary_map(rng, h, w)
    else:
        gt = random_gt(rng, h, w, rng.choice([0.0, 0.1, 0.25]))
        gm = known_map(rng, gt, unknown_frac=float(rng.uniform(0.0, 0.95)), blobs=(kind == 2))
    got = K.ig_map_fast(gm, radius, rays)
    want = estimate_ig_map_numba(gm, w, h, radius, rays)
    assert got.dtype == np.int16 and got.shape == (h, w)
    assert np.array_equal(got, want), f"h={h} w={w} radius={radius} rays={rays}"


def test_ig_map_fast_edge_maps():
    h, w = 12, 17
    assert not K.ig_map_fast(np.ones((h, w), dtype=np.int8), 5, 24).any()  # nothing left to discover
    assert not K.ig_map_fast(np.zeros((h, w), dtype=np.int8), 5, 24).any()  # no FREE cell to stand on
    one = np.zeros((h, w), dtype=np.int8)
    one[6, 8] = FREE
    assert np.array_equal(K.ig_map_fast(one, 5, 24), estimate_ig_map_numba(one, w, h, 5, 24))
    assert K.ig_map_fast(one, 5, 24)[6, 8] > 0


def test_ig_map_fast_on_the_tiled_legacy_layout_with_partial_exploration():
    gt = legacy_layout(tiles=(3, 2))  # 60 x 150, the layout the 5x5 map repeats
    h, w = gt.shape
    rng = np.random.default_rng(7)
    gm = np.zeros((h, w), dtype=np.int8)
    ys, xs = np.mgrid[:h, :w]
    for _ in range(25):  # rough imitation of lidar coverage around random agent positions
        cy, cx = int(rng.integers(0, h)), int(rng.integers(0, w))
        disc = (ys - cy) ** 2 + (xs - cx) ** 2 <= int(rng.integers(3, 12)) ** 2
        gm[disc] = np.where(gt[disc] == OCC, OCC, FREE)
    got = K.ig_map_fast(gm, 5, 24)  # the env passes max(16, lidar_rays // 2) rays
    assert np.array_equal(got, estimate_ig_map_numba(gm, w, h, 5, 24))
    assert got.max() > 0


@pytest.mark.parametrize("seed", range(40))
def test_ig_map_incremental_equals_full_recomputation(seed):
    rng = np.random.default_rng(1000 + seed)
    h, w = int(rng.integers(6, 40)), int(rng.integers(6, 50))
    radius = int(rng.integers(1, 8))
    rays = int(rng.choice([8, 16, 24, 48]))
    gt = random_gt(rng, h, w, 0.15)
    gm = known_map(rng, gt, unknown_frac=float(rng.uniform(0.2, 0.95)), blobs=(seed % 2 == 0))
    ig = K.ig_map_fast(gm, radius, rays)
    for _ in range(4):  # chained updates must not drift
        new = gm.copy()
        if rng.random() < 0.5:  # reveal a few cells (what a lidar sweep does)
            unknown = np.argwhere(gm == UNKNOWN)
            if len(unknown):
                pick = unknown[rng.choice(len(unknown), size=min(len(unknown), int(rng.integers(1, 30))), replace=False)]
                new[pick[:, 0], pick[:, 1]] = np.where(gt[pick[:, 0], pick[:, 1]] == OCC, OCC, FREE)
        else:  # arbitrary changes, including cells that become UNKNOWN again
            k = int(rng.integers(1, 12))
            ys, xs = rng.integers(0, h, k), rng.integers(0, w, k)
            new[ys, xs] = rng.choice(np.array([OCC, UNKNOWN, FREE], dtype=np.int8), size=k)
        changed = new != gm
        before = ig.copy()
        inc = K.ig_map_incremental(new, ig, changed, radius, rays)
        assert np.array_equal(before, ig), "prev_ig must not be modified"
        assert inc.dtype == np.int16
        assert np.array_equal(inc, K.ig_map_fast(new, radius, rays))
        assert np.array_equal(inc, estimate_ig_map_numba(new, w, h, radius, rays))
        gm, ig = new, inc


def test_ig_map_incremental_without_changes_returns_a_copy_of_prev():
    rng = np.random.default_rng(3)
    gm = arbitrary_map(rng, 20, 25)
    ig = K.ig_map_fast(gm, 5, 24)
    out = K.ig_map_incremental(gm, ig, np.zeros(gm.shape, dtype=bool), 5, 24)
    assert np.array_equal(out, ig) and out is not ig


def test_ig_only_recomputes_cells_near_a_change():
    # poison prev_ig away from the change: the poison must survive, the neighbourhood must be repaired
    rng = np.random.default_rng(4)
    h, w, radius = 30, 40, 4
    gm = known_map(rng, random_gt(rng, h, w, 0.1), 0.6)
    truth = K.ig_map_fast(gm, radius, 24)
    poisoned = np.full((h, w), 77, dtype=np.int16)
    changed = np.zeros((h, w), dtype=bool)
    changed[15, 20] = True
    out = K.ig_map_incremental(gm, poisoned, changed, radius, 24)
    near = np.zeros((h, w), dtype=bool)
    near[15 - radius:15 + radius + 1, 20 - radius:20 + radius + 1] = True
    assert np.array_equal(out[near], truth[near])
    assert (out[~near] == 77).all()


def test_ig_argument_validation():
    gm = np.ones((5, 5), dtype=np.int8)
    with pytest.raises(ValueError):
        K.ig_map_fast(gm, -1, 8)
    with pytest.raises(ValueError):
        K.ig_map_fast(gm, 3, 0)
    with pytest.raises(ValueError):
        K.ig_map_incremental(gm, np.zeros((5, 5), dtype=np.int16), np.zeros((5, 5), dtype=bool), 3, 0)


# ---------------------------------------------------------------------------------------------------------------------
# 2) move resolution
# ---------------------------------------------------------------------------------------------------------------------
def legacy_resolve(env, cur, prop, gt):
    env.gt_map = gt
    env.map_height, env.map_width = gt.shape
    env.num_agents = len(cur)
    return np.array(env._resolve_moves([tuple(map(int, c)) for c in cur], [tuple(map(int, p)) for p in prop]), dtype=bool)


def make_move_case(rng, n, wall_standing=False, dyn=False, immobile_p=0.0, dup_cur=False):
    """Crowded random scenario: stays, steps, jumps, out-of-bounds proposals, swaps, chains and shared targets."""
    area = int(n * rng.uniform(1.4, 5.0)) + 4
    h = int(rng.integers(3, 25))
    w = max(3, -(-area // h))
    gt = random_gt(rng, h, w, float(rng.choice([0.0, 0.05, 0.15, 0.3])))
    if (gt == 0).sum() < n:
        gt[:] = 0
    cells = np.flatnonzero(np.ones(h * w, dtype=bool) if wall_standing else (gt.reshape(-1) == 0))
    if dup_cur:
        pick = rng.choice(cells, size=n, replace=True)
    else:
        pick = rng.choice(cells, size=n, replace=False)
    cur = np.stack([pick % w, pick // w], axis=1).astype(np.int32)
    prop = cur.copy()
    for i in range(n):
        r = rng.random()
        if r < 0.30:
            continue
        if r < 0.75:
            dx, dy = [(1, 0), (-1, 0), (0, 1), (0, -1)][int(rng.integers(0, 4))]
            prop[i] = (cur[i, 0] + dx, cur[i, 1] + dy)
        elif r < 0.85:
            prop[i] = cur[int(rng.integers(0, n))]  # into another agent's cell
        elif r < 0.93:
            prop[i] = (int(rng.integers(0, w)), int(rng.integers(0, h)))
        else:
            prop[i] = (int(rng.integers(-1, w + 1)), int(rng.integers(-1, h + 1)))
    if n >= 2:
        for _ in range(int(rng.integers(0, n // 4 + 2))):  # swaps of arbitrary pairs
            i, j = rng.choice(n, size=2, replace=False)
            prop[i], prop[j] = cur[j], cur[i]
        for _ in range(int(rng.integers(0, n // 4 + 2))):  # several agents onto one target
            k = int(rng.integers(2, 4))
            members = rng.choice(n, size=min(k, n), replace=False)
            target = (int(rng.integers(0, w)), int(rng.integers(0, h)))
            prop[members] = target
    if n >= 3:
        for _ in range(int(rng.integers(0, n // 6 + 2))):  # chains a -> b -> c -> free step
            a, b, c = rng.choice(n, size=3, replace=False)
            prop[a], prop[b] = cur[b], cur[c]
            prop[c] = (cur[c, 0] + 1, cur[c, 1])
    immobile = rng.random(n) < immobile_p
    overlay = np.zeros((h, w), dtype=bool)
    if dyn:
        overlay = rng.random((h, w)) < float(rng.choice([0.0, 0.05, 0.15]))
        for i in range(n):  # make sure some proposals land on a dynamic cell
            if rng.random() < 0.1 and 0 <= prop[i, 0] < w and 0 <= prop[i, 1] < h:
                overlay[prop[i, 1], prop[i, 0]] = True
    return cur, prop, gt, immobile, overlay


def ref_resolve(cur, prop, gt, immobile, dyn, cascade=False):
    """Plain O(N^2) re-implementation of the extended rules; also derives reason and partner.

    ``cascade`` repeats the blocking pass until no further mover turns into a stayer (a plain fixed point)."""
    n = len(cur)
    h, w = gt.shape
    cur = [tuple(int(v) for v in c) for c in cur]
    eff = [cur[i] if immobile[i] else tuple(int(v) for v in prop[i]) for i in range(n)]
    moving = [eff[i] != cur[i] for i in range(n)]

    def inside(p):
        return 0 <= p[0] < w and 0 <= p[1] < h

    wall = [False] * n
    dynamic = [False] * n
    for i in range(n):
        if immobile[i]:
            continue
        if not inside(eff[i]) or gt[eff[i][1], eff[i][0]] == OCC:
            wall[i] = True
        elif moving[i] and dyn[eff[i][1], eff[i][0]]:
            dynamic[i] = True
    contested = [None] * n
    swapped = [None] * n
    for i in range(n):
        if moving[i]:
            others = [j for j in range(n) if j != i and eff[j] == eff[i]]
            if others:
                contested[i] = min(others)
        partners = [j for j in range(n) if j != i and eff[i] == cur[j] and eff[j] == cur[i] and (moving[i] or moving[j])]
        if partners:
            swapped[i] = min(partners)
    stays = [(not moving[i]) or wall[i] or dynamic[i] or contested[i] is not None or swapped[i] is not None
             for i in range(n)]
    def blockers(stayers):
        found = [None] * n
        for i in range(n):
            if not moving[i]:
                continue
            holders = [j for j in range(n) if cur[j] == eff[i] and stayers[j]]
            if holders:
                found[i] = min(holders)
        return found

    blocked = blockers(stays)
    while cascade:
        grown = [stays[i] or blocked[i] is not None for i in range(n)]
        if grown == stays:
            break
        stays = grown
        blocked = blockers(stays)
    accepted = np.ones(n, dtype=bool)
    reason = np.zeros(n, dtype=np.int8)
    partner = np.full(n, -1, dtype=np.int32)
    for i in range(n):
        if wall[i]:
            code, other = K.REASON_WALL, -1
        elif dynamic[i]:
            code, other = K.REASON_DYNAMIC, -1
        elif swapped[i] is not None:
            code, other = K.REASON_SWAP, swapped[i]
        elif blocked[i] is not None:
            code, other = K.REASON_BLOCKED, blocked[i]
        elif contested[i] is not None:
            code, other = K.REASON_CONTESTED, contested[i]
        else:
            continue
        accepted[i], reason[i], partner[i] = False, code, other
    return accepted, reason, partner


def run_resolve(cur, prop, gt, immobile=None, dyn=None, cascade=False):
    n = len(cur)
    immobile = np.zeros(n, dtype=bool) if immobile is None else immobile
    dyn = np.zeros(gt.shape, dtype=bool) if dyn is None else dyn
    return K.resolve_moves(cur.astype(np.int32), prop.astype(np.int32), gt, immobile, dyn, cascade)


CASES_PER_N = {1: 400, 2: 400, 4: 400, 16: 400, 64: 300, 128: 200}  # 2100 legacy comparisons in total


@pytest.mark.parametrize("n", sorted(CASES_PER_N))
def test_resolve_moves_equals_legacy_exactly(legacy_env, n):
    rng = np.random.default_rng(5000 + n)
    for case in range(CASES_PER_N[n]):
        cur, prop, gt, _, _ = make_move_case(rng, n, wall_standing=(case % 5 == 0))
        want = legacy_resolve(legacy_env, cur, prop, gt)
        accepted, reason, partner = run_resolve(cur, prop, gt)
        assert np.array_equal(accepted, want), f"n={n} case={case}"
        assert accepted.dtype == np.bool_ and reason.dtype == np.int8 and partner.dtype == np.int32


def test_resolve_moves_equals_legacy_with_shared_current_cells(legacy_env):
    rng = np.random.default_rng(77)
    for case in range(400):
        n = int(rng.integers(2, 9))
        cur, prop, gt, _, _ = make_move_case(rng, n, dup_cur=True)
        assert np.array_equal(run_resolve(cur, prop, gt)[0], legacy_resolve(legacy_env, cur, prop, gt)), case


@pytest.mark.parametrize("n", [1, 2, 4, 16, 64, 128])
def test_resolve_moves_with_immobile_and_dynamic_cells_reduces_to_legacy(legacy_env, n):
    """No stayer on a wall or dynamic cell: an immobile agent is a stayer and a dynamic cell a wall for movers only."""
    rng = np.random.default_rng(9000 + n)
    checked = 0
    for case in range(max(40, 400 // max(1, n // 8))):
        cur, prop, gt, immobile, overlay = make_move_case(rng, n, dyn=True, immobile_p=0.2)
        overlay = overlay.copy()
        overlay[cur[:, 1], cur[:, 0]] = False  # dynamic cells never sit under an agent in this variant
        eff = np.where(immobile[:, None], cur, prop)
        gt_eff = gt.copy()
        gt_eff[overlay] = OCC
        stays = (eff == cur).all(axis=1)
        if np.any(stays & (gt_eff[cur[:, 1], cur[:, 0]] == OCC)):
            continue  # legacy would reject a stayer standing on a wall; that is a quirk, not the extension
        want = legacy_resolve(legacy_env, cur, eff, gt_eff)
        accepted, _, _ = run_resolve(cur, prop, gt, immobile, overlay)
        assert np.array_equal(accepted, want), f"n={n} case={case}"
        checked += 1
    assert checked >= 20


@pytest.mark.parametrize("n", [1, 2, 4, 16, 64, 128])
def test_resolve_moves_extended_matches_reference_and_reason_invariants(n):
    rng = np.random.default_rng(12000 + n)
    cases = {1: 150, 2: 200, 4: 250, 16: 250, 64: 100, 128: 60}[n]
    for case in range(cases):
        cur, prop, gt, immobile, overlay = make_move_case(rng, n, wall_standing=(case % 4 == 0), dyn=True,
                                                          immobile_p=0.15)
        accepted, reason, partner = run_resolve(cur, prop, gt, immobile, overlay)
        r_acc, r_reason, r_partner = ref_resolve(cur, prop, gt, immobile, overlay)
        assert np.array_equal(accepted, r_acc), f"n={n} case={case}"
        assert np.array_equal(reason, r_reason), f"n={n} case={case}"
        assert np.array_equal(partner, r_partner), f"n={n} case={case}"

        # invariants that must hold whatever the reference says
        assert np.array_equal(accepted, reason == 0)
        assert (accepted[immobile]).all() and (reason[immobile] == 0).all()
        assert np.all((partner == -1) | ((partner >= 0) & (partner < n)))
        assert np.all(partner != np.arange(n))
        has_partner = np.isin(reason, (K.REASON_CONTESTED, K.REASON_SWAP, K.REASON_BLOCKED))
        assert np.array_equal(has_partner, partner >= 0)
        for i in np.flatnonzero(reason == K.REASON_CONTESTED):
            assert (prop[partner[i]] == prop[i]).all() and not immobile[partner[i]]
        for i in np.flatnonzero(reason == K.REASON_SWAP):
            j = partner[i]
            assert (prop[i] == cur[j]).all() and (prop[j] == cur[i]).all() and not immobile[i] and not immobile[j]
        for i in np.flatnonzero(reason == K.REASON_BLOCKED):
            j = partner[i]
            assert (cur[j] == prop[i]).all()
            assert immobile[j] or (prop[j] == cur[j]).all() or not accepted[j]
        for i in np.flatnonzero(reason == K.REASON_DYNAMIC):
            assert overlay[prop[i, 1], prop[i, 0]] and (prop[i] != cur[i]).any()
        # accepted movers end on distinct cells that are neither walls nor dynamic cells
        movers = accepted & ~immobile & (prop != cur).any(axis=1)
        for i in np.flatnonzero(movers):
            assert gt[prop[i, 1], prop[i, 0]] != OCC and not overlay[prop[i, 1], prop[i, 0]]
        # immobile agents never lose their cell to somebody accepted (legacy quirk aside, see the cascade test)
        landing = {tuple(prop[i]) for i in np.flatnonzero(movers)}
        for i in np.flatnonzero(immobile):
            assert tuple(cur[i]) not in landing


def test_resolve_moves_handmade_scenarios(legacy_env):
    gt = np.zeros((5, 8), dtype=np.int8)
    gt[2, 6] = OCC
    dyn = np.zeros((5, 8), dtype=bool)
    dyn[4, 4] = True

    def run(cur, prop, immobile=None, dynamic=None):
        acc, reason, partner = run_resolve(np.array(cur), np.array(prop), gt, immobile, dyn if dynamic is None else dynamic)
        return acc.tolist(), reason.tolist(), partner.tolist()

    # swap: both sides rejected, each names the other
    assert run([[1, 1], [2, 1]], [[2, 1], [1, 1]]) == ([False, False], [3, 3], [1, 0])
    # chain: the follower may enter the cell the leader leaves
    assert run([[1, 1], [2, 1]], [[2, 1], [3, 1]]) == ([True, True], [0, 0], [-1, -1])
    # two movers onto one free cell
    assert run([[1, 1], [3, 1]], [[2, 1], [2, 1]]) == ([False, False], [2, 2], [1, 0])
    # a mover into a staying agent
    assert run([[1, 1], [2, 1]], [[2, 1], [2, 1]]) == ([False, True], [4, 0], [1, -1])
    # a leader stopped by a wall blocks the follower behind it
    assert run([[4, 2], [5, 2]], [[5, 2], [6, 2]]) == ([False, False], [4, 1], [1, -1])
    # the immobile agent ignores a proposal onto a wall and blocks its cell for others
    assert run([[5, 2], [4, 2]], [[6, 2], [5, 2]], immobile=np.array([True, False])) == ([True, False], [0, 4], [-1, 0])
    # dynamic cell
    assert run([[3, 4]], [[4, 4]]) == ([False], [5], [-1])
    assert run([[4, 4]], [[4, 4]]) == ([True], [0], [-1])  # standing on a dynamic cell is not a move
    # an agent that stays but is asked for a wall cell is rejected too (legacy quirk); reason 1 without a partner
    assert run([[6, 2]], [[6, 2]]) == ([False], [1], [-1])
    # out of bounds
    assert run([[0, 0]], [[-1, 0]]) == ([False], [1], [-1])
    assert run([[7, 4]], [[7, 5]]) == ([False], [1], [-1])
    # no agents at all
    acc, reason, partner = run_resolve(np.zeros((0, 2), dtype=np.int32), np.zeros((0, 2), dtype=np.int32), gt)
    assert acc.shape == reason.shape == partner.shape == (0,)


def test_resolve_moves_shared_current_cells_match_the_reference_including_partners():
    """Shared start cells are outside the contract but the legacy oracle accepts them, so reason/partner are pinned too."""
    rng = np.random.default_rng(31)
    for case in range(300):
        n = int(rng.integers(2, 9))
        cur, prop, gt, immobile, overlay = make_move_case(rng, n, dyn=True, immobile_p=0.15, dup_cur=True)
        for cascade in (False, True):
            got = run_resolve(cur, prop, gt, immobile, overlay, cascade)
            want = ref_resolve(cur, prop, gt, immobile, overlay, cascade)
            for g, r, name in zip(got, want, ("accepted", "reason", "partner")):
                assert np.array_equal(g, r), f"case={case} cascade={cascade} {name}"


def test_resolve_moves_swap_partner_is_the_lowest_index_agent_on_a_shared_cell(legacy_env):
    gt = np.zeros((4, 4), dtype=np.int8)
    a, b = (1, 1), (2, 1)
    # (cur, prop, expected partner): the agent(s) on the shared cell propose the other cell, and vice versa
    cases = [
        ([a, b, b], [b, a, a], [1, 0, 0]),  # agent 0 pairs with the lower of the two agents on b
        ([b, a, b], [a, b, a], [1, 0, 1]),  # agent 1 pairs with 0, not with the later agent 2
        ([b, b, a], [a, a, b], [2, 2, 0]),  # agent 2 pairs with 0; a later swap must not overwrite it
    ]
    for cur, prop, partners in cases:
        cur, prop = np.array(cur), np.array(prop)
        accepted, reason, partner = run_resolve(cur, prop, gt)
        assert not accepted.any() and (reason == K.REASON_SWAP).all(), (cur.tolist(), reason.tolist())
        assert partner.tolist() == partners, (cur.tolist(), partner.tolist())
        assert np.array_equal(accepted, legacy_resolve(legacy_env, cur, prop, gt))


def test_resolve_moves_default_mode_overlaps_behind_a_stayer_and_cascade_mode_does_not():
    """The legacy pass does not cascade: A -> B -> C(immobile) leaves A and B on one cell. ``cascade=True`` fixes that."""
    gt = np.zeros((5, 10), dtype=np.int8)
    cur = np.array([[1, 2], [2, 2], [3, 2], [4, 2]])
    prop = np.array([[2, 2], [3, 2], [4, 2], [4, 2]])
    immobile = np.array([False, False, False, True])
    acc, reason, partner = run_resolve(cur, prop, gt, immobile)
    assert acc.tolist() == [True, False, False, True] and reason.tolist() == [0, 4, 4, 0]
    assert partner.tolist() == [-1, 2, 3, -1]
    final = np.where(acc[:, None], prop, cur)
    assert (final[0] == final[1]).all()  # the documented legacy overlap
    acc, reason, partner = run_resolve(cur, prop, gt, immobile, cascade=True)
    assert acc.tolist() == [False, False, False, True] and reason.tolist() == [4, 4, 4, 0]
    assert partner.tolist() == [1, 2, 3, -1]
    # the same with a dynamic obstacle stopping the head of the queue
    dyn = np.zeros((5, 10), dtype=bool)
    dyn[2, 4] = True
    acc, reason, partner = run_resolve(cur[:3], prop[:3], gt, dyn=dyn)
    assert acc.tolist() == [True, False, False] and reason.tolist() == [0, 4, 5]
    acc, reason, partner = run_resolve(cur[:3], prop[:3], gt, dyn=dyn, cascade=True)
    assert acc.tolist() == [False, False, False] and reason.tolist() == [4, 4, 5] and partner.tolist() == [1, 2, -1]
    # a queue that is not stopped moves as a whole, with or without cascade; a rotation has nobody to stop it either
    free = np.zeros(4, dtype=bool)
    assert run_resolve(cur, np.array([[2, 2], [3, 2], [4, 2], [5, 2]]), gt, free, cascade=True)[0].all()
    ring = np.array([[1, 1], [2, 1], [2, 2], [1, 2]])
    assert run_resolve(ring, np.roll(ring, -1, axis=0), gt, cascade=True)[0].all()
    # a contested mover whose target cell is held by a follower that only pass 4 stops is reported as blocked (4 > 2)
    gt2 = gt.copy()
    gt2[2, 6] = OCC
    cur2 = np.array([[3, 2], [4, 1], [4, 2], [5, 2]])
    prop2 = np.array([[4, 2], [4, 2], [5, 2], [6, 2]])  # 0 and 1 both want the cell of 2; 2 runs into 3, which hits a wall
    assert run_resolve(cur2, prop2, gt2)[1].tolist() == [2, 2, 4, 1]
    acc, reason, partner = run_resolve(cur2, prop2, gt2, cascade=True)
    assert not acc.any() and reason.tolist() == [4, 4, 4, 1] and partner.tolist() == [2, 2, 3, -1]


@pytest.mark.parametrize("n", [1, 2, 4, 16, 64, 128])
def test_resolve_moves_cascade_matches_reference_and_keeps_positions_distinct(n):
    rng = np.random.default_rng(15000 + n)
    cases = {1: 100, 2: 200, 4: 250, 16: 250, 64: 100, 128: 60}[n]
    grew = 0
    for case in range(cases):
        cur, prop, gt, immobile, overlay = make_move_case(rng, n, wall_standing=(case % 4 == 0), dyn=True,
                                                          immobile_p=0.2)
        base = run_resolve(cur, prop, gt, immobile, overlay)
        accepted, reason, partner = run_resolve(cur, prop, gt, immobile, overlay, cascade=True)
        r_acc, r_reason, r_partner = ref_resolve(cur, prop, gt, immobile, overlay, cascade=True)
        assert np.array_equal(accepted, r_acc), f"n={n} case={case}"
        assert np.array_equal(reason, r_reason), f"n={n} case={case}"
        assert np.array_equal(partner, r_partner), f"n={n} case={case}"
        # cascading only rejects more; it can only turn 0 -> 4 or 2 -> 4, other reasons keep their code and partner
        assert not np.any(accepted & ~base[0])
        changed = reason != base[1]
        assert np.all(reason[changed] == K.REASON_BLOCKED) and np.all(np.isin(base[1][changed], (0, K.REASON_CONTESTED)))
        assert np.array_equal(accepted, reason == 0) and (accepted[immobile]).all()
        grew += int(changed.any())
        # the point of the mode: nobody, accepted or not, ends on a cell somebody else ends on
        final = np.where((accepted & ~immobile)[:, None], prop, cur)  # an immobile agent ignores its proposal
        assert len({tuple(c) for c in final}) == n, f"n={n} case={case}: overlapping agents"
    if n >= 16:
        assert grew > 0  # the scenarios do contain queues behind stayers, so the mode is exercised


def _queue_case(rows, length, w=250, h=150):
    """``rows`` independent queues of ``length`` agents that all step +x; the head of each queue is immobile."""
    gt = np.zeros((h, w), dtype=np.int8)
    ys, xs = np.divmod(np.arange(rows * length), length)
    cur = np.stack([xs + 1, ys + 1], axis=1).astype(np.int32)
    prop = cur + np.array([1, 0], dtype=np.int32)
    immobile = np.zeros(rows * length, dtype=bool)
    immobile[length - 1::length] = True
    return cur, prop, gt, immobile, np.zeros((h, w), dtype=bool)


def test_resolve_moves_cascade_walks_a_long_queue_in_one_call():
    cur, prop, gt, immobile, dyn = _queue_case(rows=6, length=100)
    n = len(cur)
    accepted, reason, partner = K.resolve_moves(cur, prop, gt, immobile, dyn, True)
    assert np.array_equal(accepted, immobile)  # every follower of an immobile head is stopped, however long the queue
    assert (reason[~immobile] == K.REASON_BLOCKED).all()
    assert np.array_equal(partner[~immobile], np.arange(n)[~immobile] + 1)
    plain = K.resolve_moves(cur, prop, gt, immobile, dyn)[0]
    assert plain.sum() == n - 12  # without the cascade only the two agents right in front of each head are rejected


def best_time(fn, repeats):
    best = float("inf")
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        best = min(best, time.perf_counter() - t0)
    return best


@pytest.mark.parametrize("cascade", [False, True])
def test_resolve_moves_time_grows_linearly_with_the_number_of_agents(cascade):
    """Guards the O(N) claim: 32x more agents may cost about 32x more, an O(N^2) kernel would cost ~1000x.

    Two queue layouts (100 agents per row) on a fixed 250x150 map; the fastest of many runs is compared so that load
    from other jobs does not decide the outcome. The allowed ratio is 4x the size ratio.
    """
    small = _queue_case(rows=4, length=100)  # N = 400
    large = _queue_case(rows=128, length=100)  # N = 12800
    for case in (small, large):
        K.resolve_moves(*case, cascade)  # compile / load
    t_small = best_time(lambda: K.resolve_moves(*small, cascade), 40)
    t_large = best_time(lambda: K.resolve_moves(*large, cascade), 20)
    size_ratio = len(large[0]) / len(small[0])
    assert t_large / t_small < 4 * size_ratio, f"{t_small * 1e6:.0f} us -> {t_large * 1e6:.0f} us (x{t_large / t_small:.0f})"


def test_resolve_moves_keeps_the_legacy_non_cascading_quirk(legacy_env):
    """C is stopped by a wall, B follows into C's cell and is rejected, yet A still enters B's cell (as in legacy)."""
    gt = np.zeros((5, 10), dtype=np.int8)
    gt[2, 8] = OCC
    cur = np.array([[1, 2], [2, 2], [3, 2]])
    prop = np.array([[2, 2], [3, 2], [3, 2]])
    prop[2] = (4, 2)
    gt[2, 4] = OCC  # C's target is a wall
    accepted = run_resolve(cur, prop, gt)[0]
    assert accepted.tolist() == [True, False, False]
    assert np.array_equal(accepted, legacy_resolve(legacy_env, cur, prop, gt))


def test_resolve_moves_is_fast_at_the_full_scale():
    """Absolute sanity bound only; the frozen legacy loop is far below it at N=128, so scaling is checked separately."""
    rng = np.random.default_rng(1)
    h, w, n = 150, 250, 128
    gt = np.zeros((h, w), dtype=np.int8)
    gt[0, :] = gt[-1, :] = gt[:, 0] = gt[:, -1] = OCC
    cells = rng.choice(np.flatnonzero(gt.reshape(-1) == 0), size=n, replace=False)
    cur = np.stack([cells % w, cells // w], axis=1).astype(np.int32)
    prop = cur + rng.integers(-1, 2, size=cur.shape).astype(np.int32)
    imm = np.zeros(n, dtype=bool)
    dyn = np.zeros((h, w), dtype=bool)
    K.resolve_moves(cur, prop, gt, imm, dyn)
    times = []
    for _ in range(30):
        t0 = time.perf_counter()
        K.resolve_moves(cur, prop, gt, imm, dyn)
        times.append(time.perf_counter() - t0)
    assert np.median(times) < 5e-3  # tens of microseconds in practice


# ---------------------------------------------------------------------------------------------------------------------
# 3) batch lidar
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("seed", range(40))
def test_batch_lidar_equals_legacy_per_agent(seed):
    rng = np.random.default_rng(20000 + seed)
    h, w = int(rng.integers(5, 40)), int(rng.integers(5, 50))
    radius = int(rng.integers(0, 9))
    rays = int(rng.choice([1, 8, 16, 24, 32, 48, 64]))
    gt = random_gt(rng, h, w, float(rng.choice([0.0, 0.1, 0.3])))
    gm = known_map(rng, gt, unknown_frac=float(rng.uniform(0.0, 0.9)), blobs=(seed % 2 == 0)) if seed % 3 else \
        arbitrary_map(rng, h, w)
    m = int(rng.integers(1, 20))
    pos = np.stack([rng.integers(0, w, m), rng.integers(0, h, m)], axis=1).astype(np.int32)
    if seed % 5 == 0:  # positions outside the map reveal nothing in the legacy routine
        pos[0] = (-3, 2)
        pos[-1] = (w + 1, h - 1)
    offsets, cells = K.batch_lidar_new_cells(pos, gm, gt, radius, rays)
    assert offsets.dtype == np.int32 and cells.dtype == np.int32
    assert offsets.shape == (m + 1,) and offsets[0] == 0 and cells.shape == (offsets[-1], 2)
    assert np.all(np.diff(offsets) >= 0)
    for a in range(m):
        want = lidar_visible_new_cells_numba(int(pos[a, 0]), int(pos[a, 1]), gm, gt, w, h, radius, rays)
        got = cells[offsets[a]:offsets[a + 1]]
        assert np.array_equal(got, want), f"agent {a} at {pos[a]}"


def test_batch_lidar_shapes_and_edge_cases():
    gt = np.zeros((10, 12), dtype=np.int8)
    gm = np.zeros((10, 12), dtype=np.int8)
    offsets, cells = K.batch_lidar_new_cells(np.zeros((0, 2), dtype=np.int32), gm, gt, 5, 48)
    assert offsets.tolist() == [0] and cells.shape == (0, 2)
    fully_known = np.ones((10, 12), dtype=np.int8)
    offsets, cells = K.batch_lidar_new_cells(np.array([[3, 3], [9, 9]], dtype=np.int32), fully_known, gt, 5, 48)
    assert offsets.tolist() == [0, 0, 0] and cells.shape == (0, 2)
    # the sweep does not modify the maps and identical agents get identical answers
    gm_copy = gm.copy()
    offsets, cells = K.batch_lidar_new_cells(np.array([[5, 5], [5, 5]], dtype=np.int32), gm, gt, 4, 32)
    assert np.array_equal(gm, gm_copy)
    n0 = offsets[1] - offsets[0]
    assert n0 == offsets[2] - offsets[1] > 0
    assert np.array_equal(cells[:n0], cells[n0:])
    with pytest.raises(ValueError):
        K.batch_lidar_new_cells(np.array([[1, 1]], dtype=np.int32), gm, gt, 4, 0)


def test_batch_lidar_on_a_scale_scenario_matches_legacy():
    gt = legacy_layout(tiles=(3, 2))
    h, w = gt.shape
    rng = np.random.default_rng(11)
    gm = known_map(rng, gt, unknown_frac=0.4, blobs=True)
    free = np.argwhere(gt == 0)
    pick = free[rng.choice(len(free), size=64, replace=False)]
    pos = np.stack([pick[:, 1], pick[:, 0]], axis=1).astype(np.int32)
    offsets, cells = K.batch_lidar_new_cells(pos, gm, gt, 5, 48)
    for a in range(len(pos)):
        want = lidar_visible_new_cells_numba(int(pos[a, 0]), int(pos[a, 1]), gm, gt, w, h, 5, 48)
        assert np.array_equal(cells[offsets[a]:offsets[a + 1]], want)


# ---------------------------------------------------------------------------------------------------------------------
# 4) proximity penalty and social margin bonus
# ---------------------------------------------------------------------------------------------------------------------
def ref_proximity(pos, active, close_dist, near_dist, close_pen, near_pen):
    """The legacy double loop (np.linalg.norm on int positions), float32 accumulation, inactive agents excluded."""
    n = len(pos)
    pen = np.zeros(n, dtype=np.float32)
    for i in range(n):
        for j in range(i + 1, n):
            if not (active[i] and active[j]):
                continue
            dist = float(np.linalg.norm(pos[i] - pos[j]))
            if dist < close_dist:
                add = np.float32(close_pen)
            elif dist < near_dist:
                add = np.float32(near_pen)
            else:
                continue
            pen[i] = np.float32(pen[i] + add)
            pen[j] = np.float32(pen[j] + add)
    return pen


def ref_social(pos, active, sense, margin, bonus):
    n = len(pos)
    out = np.zeros(n, dtype=np.float32)
    for i in range(n):
        if not active[i]:
            continue
        dists = [float(np.linalg.norm(pos[i] - pos[j])) for j in range(n) if j != i and active[j]]
        sensed = [d for d in dists if d <= sense]
        if sensed and all(d >= margin for d in sensed):
            out[i] = np.float32(bonus)
    return out


def random_positions(rng, n):
    span = int(rng.choice([4, 8, 20, 60, 250]))  # tight clusters give many close pairs
    return rng.integers(0, span, size=(n, 2)).astype(np.int32)


@pytest.mark.parametrize("n", [1, 2, 3, 4, 8, 16, 64, 128])
def test_pairwise_proximity_penalty_equals_the_legacy_double_loop(n):
    rng = np.random.default_rng(300 + n)
    for case in range(40 if n >= 64 else 120):
        pos = random_positions(rng, n)
        active = rng.random(n) < (1.0 if case % 3 == 0 else 0.7)
        if case % 2:
            args = (2.0, 4.0, -0.35, -0.12)  # the legacy constants
        else:
            close = float(rng.uniform(0.5, 4.0))
            args = (close, close + float(rng.uniform(0.0, 4.0)), float(rng.uniform(-1, 0)), float(rng.uniform(-1, 0)))
        got = K.pairwise_proximity_penalty(pos, active, *args)
        want = ref_proximity(pos, active, *args)
        assert got.dtype == np.float32 and got.shape == (n,)
        assert np.array_equal(got, want), f"n={n} case={case}"
        assert (got[~active] == 0).all()


def test_pairwise_proximity_penalty_handmade():
    pos = np.array([[0, 0], [1, 0], [3, 0], [3, 3], [30, 30]], dtype=np.int32)
    active = np.ones(5, dtype=bool)
    pen = K.pairwise_proximity_penalty(pos, active, 2.0, 4.0, -0.35, -0.12)
    # (0,1) dist 1 close; (0,2) 3 near; (1,2) 2 near (not < 2); (2,3) 3 near; (0,3) 4.24 none; (1,3) 3.6 near
    assert pen.tolist() == pytest.approx([-0.35 - 0.12, -0.35 - 0.12 - 0.12, -0.12 * 3, -0.12 * 2, 0.0], abs=1e-6)
    active[1] = False
    pen = K.pairwise_proximity_penalty(pos, active, 2.0, 4.0, -0.35, -0.12)
    assert pen[1] == 0 and pen[0] == pytest.approx(-0.12) and pen[2] == pytest.approx(-0.12 * 2)


@pytest.mark.parametrize("n", [1, 2, 5, 16, 64, 128])
def test_social_margin_bonus_matches_reference(n):
    rng = np.random.default_rng(400 + n)
    for case in range(25 if n >= 64 else 80):
        pos = random_positions(rng, n)
        active = rng.random(n) < 0.8
        sense = float(rng.choice([6.0, 6.0, 5.0, 3.5, 10.0]))
        margin = float(rng.choice([3.0, 3.0, 2.0, 4.5, 6.0]))
        got = K.social_margin_bonus(pos, active, sense, margin, 0.02)
        assert got.dtype == np.float32
        assert np.array_equal(got, ref_social(pos, active, sense, margin, 0.02)), f"n={n} case={case}"


def test_social_margin_bonus_handmade():
    def bonus(others, active_flags=None, focus_active=True):
        pos = np.array([[0, 0]] + others, dtype=np.int32)
        active = np.ones(len(pos), dtype=bool)
        if active_flags is not None:
            active[1:] = active_flags
        active[0] = focus_active
        return float(K.social_margin_bonus(pos, active, 6.0, 3.0, 0.02)[0])

    assert bonus([]) == 0.0  # alone
    assert bonus([[2, 0]]) == 0.0  # too close
    assert bonus([[4, 0]]) == pytest.approx(0.02)  # sensed and comfortable
    assert bonus([[3, 0]]) == pytest.approx(0.02)  # exactly the margin is enough
    assert bonus([[6, 0]]) == pytest.approx(0.02)  # exactly the sensing range counts as sensed
    assert bonus([[7, 0]]) == 0.0  # nobody sensed
    assert bonus([[4, 0], [2, 0]]) == 0.0  # one crowding neighbour spoils it
    assert bonus([[4, 0], [20, 0]]) == pytest.approx(0.02)  # the far one is not sensed
    assert bonus([[2, 0], [4, 0]], active_flags=[False, True]) == pytest.approx(0.02)  # inactive agents do not count
    assert bonus([[4, 0]], active_flags=[False]) == 0.0
    assert bonus([[4, 0]], focus_active=False) == 0.0  # inactive agents receive nothing


# ---------------------------------------------------------------------------------------------------------------------
# 5) neighbour channel
# ---------------------------------------------------------------------------------------------------------------------
def legacy_obs(env, positions, global_map):
    env.num_agents = len(positions)
    env.map_height, env.map_width = global_map.shape
    env.agent_positions = positions.astype(np.int32)
    env.global_map = global_map
    return env._get_obs()


@pytest.mark.parametrize("n,h,w", [(1, 6, 7), (2, 8, 9), (4, 10, 12), (16, 20, 30), (64, 30, 45), (128, 40, 60)])
def test_all_neighbors_channel_equals_legacy_channel_3(legacy_env, n, h, w):
    rng = np.random.default_rng(600 + n)
    for case in range(4):
        pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)  # may share cells
        if case == 0 and n <= h * w:
            cells = rng.choice(h * w, size=n, replace=False)
            pos = np.stack([cells % w, cells // w], axis=1).astype(np.int32)
        gm = arbitrary_map(rng, h, w)
        want = legacy_obs(legacy_env, pos, gm)[:, 3]
        got = K.all_neighbors_channel(pos, n, h, w)
        assert got.dtype == np.float32 and got.shape == (n, h, w)
        assert np.array_equal(got, want), f"n={n} case={case}"


@pytest.mark.parametrize("n", [1, 2, 4, 16, 64])
def test_fill_neighbor_channel_marks_the_listed_neighbours(n):
    rng = np.random.default_rng(700 + n)
    h, w = 24, 31
    for case in range(20):
        pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)
        k = int(rng.integers(1, 9))
        idx = rng.integers(-1, n, size=(n, k)).astype(np.int32)  # -1 padding, duplicates and self entries included
        want = np.zeros((n, h, w), dtype=np.float32)
        for i in range(n):
            for j in idx[i]:
                if j >= 0 and j != i:
                    want[i, pos[j, 1], pos[j, 0]] = 1.0
        ch = np.zeros((n, h, w), dtype=np.float32)
        assert K.fill_neighbor_channel(ch, pos, idx) is None
        assert np.array_equal(ch, want), f"n={n} case={case}"


def test_all_neighbors_channel_can_fill_an_observation_plane_in_place():
    rng = np.random.default_rng(6)
    n, h, w = 9, 11, 13
    pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)
    obs = np.zeros((n, 5, h, w), dtype=np.float32)
    out = K.all_neighbors_channel(pos, n, h, w, out=obs[:, 3])
    assert np.array_equal(obs[:, 3], K.all_neighbors_channel(pos, n, h, w))
    assert not obs[:, [0, 1, 2, 4]].any() and out.shape == (n, h, w)
    with pytest.raises(ValueError):
        K.all_neighbors_channel(pos, n, h, w, out=np.zeros((n, h, w), dtype=np.float64))


def test_fill_neighbor_channel_ignores_entries_beyond_the_agent_count():
    n, h, w = 3, 8, 9
    pos = np.array([[1, 1], [3, 3], [5, 5], [2, 6], [7, 2]], dtype=np.int32)  # rows 3 and 4 are not agents
    idx = np.array([[1, 3, 4, -1], [4, 0, 3, 1], [3, 2, 4, -1]], dtype=np.int32)
    ch = np.zeros((n, h, w), dtype=np.float32)
    K.fill_neighbor_channel(ch, pos, idx)
    want = np.zeros((n, h, w), dtype=np.float32)
    want[0, 3, 3] = 1.0  # only agent 1 counts for agent 0
    want[1, 1, 1] = 1.0  # agent 0 (entries 3 and 4 and the agent itself are ignored)
    assert np.array_equal(ch, want)


def test_kernel_entry_points_reject_mismatched_shapes_instead_of_reading_out_of_bounds():
    gm = np.zeros((10, 12), dtype=np.int8)
    ok_mask = np.zeros((10, 12), dtype=bool)
    ok_ig = np.zeros((10, 12), dtype=np.int16)
    pos = np.array([[3, 3], [4, 4]], dtype=np.int32)
    gt = np.zeros((10, 12), dtype=np.int8)
    ones = np.ones(2, dtype=bool)
    with pytest.raises(ValueError):  # smaller prev_ig used to write out of bounds (segfault)
        K.ig_map_incremental(gm, np.zeros((3, 3), dtype=np.int16), ok_mask, 4, 16)
    with pytest.raises(ValueError):
        K.ig_map_incremental(gm, ok_ig, np.ones((3, 3), dtype=bool), 4, 16)
    with pytest.raises(ValueError):
        K.ig_map_incremental(gm, np.zeros((10, 13), dtype=np.int16), ok_mask, 4, 16)
    assert K.ig_map_incremental(gm, ok_ig, ok_mask, 4, 16).shape == (10, 12)

    args = (pos, pos, gt, np.zeros(2, dtype=bool), ok_mask)
    for bad in (
        (pos, pos, gt, np.zeros(1, dtype=bool), ok_mask),  # immobile too short
        (pos, pos[:1], gt, np.zeros(2, dtype=bool), ok_mask),  # prop too short
        (pos, np.zeros((2, 3), dtype=np.int32), gt, np.zeros(2, dtype=bool), ok_mask),
        (np.zeros((2, 3), dtype=np.int32), pos, gt, np.zeros(2, dtype=bool), ok_mask),
        (pos, pos, gt, np.zeros(2, dtype=bool), np.zeros((9, 12), dtype=bool)),  # overlay smaller than the map
        (pos, pos, gt, np.zeros(2, dtype=bool), np.zeros((10, 13), dtype=bool)),
    ):
        with pytest.raises(ValueError):
            K.resolve_moves(*bad)
        with pytest.raises(ValueError):
            K.resolve_moves(*bad, True)
    assert K.resolve_moves(*args)[0].all()

    with pytest.raises(ValueError):  # gt_map smaller than the map the rays run over
        K.batch_lidar_new_cells(pos, gm, np.zeros((5, 5), dtype=np.int8), 4, 8)
    with pytest.raises(ValueError):
        K.batch_lidar_new_cells(np.zeros((2, 3), dtype=np.int32), gm, gt, 4, 8)

    for kernel, extra in ((K.pairwise_proximity_penalty, (2.0, 4.0, -0.35, -0.12)), (K.social_margin_bonus, (6.0, 3.0, 0.02))):
        with pytest.raises(ValueError):
            kernel(pos, np.ones(1, dtype=bool), *extra)
        with pytest.raises(ValueError):
            kernel(np.zeros((2, 3), dtype=np.int32), ones, *extra)
        assert kernel(pos, ones, *extra).shape == (2,)

    ch = np.zeros((2, 10, 12), dtype=np.float32)
    idx = np.array([[1], [0]], dtype=np.int32)
    with pytest.raises(ValueError):
        K.fill_neighbor_channel(ch, pos[:1], idx)
    with pytest.raises(ValueError):
        K.fill_neighbor_channel(ch, pos, idx[:1])
    with pytest.raises(ValueError):
        K.fill_neighbor_channel(ch, np.zeros((2, 3), dtype=np.int32), idx)
    with pytest.raises(ValueError):
        K.all_neighbors_channel(pos, 3, 10, 12)  # more agents than positions
    with pytest.raises(ValueError):
        K.all_neighbors_channel(np.zeros((2, 3), dtype=np.int32), 2, 10, 12)
    assert K.all_neighbors_channel(pos, 2, 10, 12).shape == (2, 10, 12)
    with pytest.raises(ValueError):
        K.build_local_obs(gm, ok_mask, np.zeros((2, 3), dtype=np.int32), 3, idx, np.zeros(2, dtype=np.float32))


def test_fill_neighbor_channel_with_every_other_agent_is_channel_3():
    rng = np.random.default_rng(5)
    n, h, w = 12, 15, 20
    pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)
    idx = np.array([[j for j in range(n) if j != i] for i in range(n)], dtype=np.int32)
    ch = np.zeros((n, h, w), dtype=np.float32)
    K.fill_neighbor_channel(ch, pos, idx)
    assert np.array_equal(ch, K.all_neighbors_channel(pos, n, h, w))
    empty = np.zeros((n, h, w), dtype=np.float32)
    K.fill_neighbor_channel(empty, pos, np.full((n, 3), -1, dtype=np.int32))
    assert not empty.any()


# ---------------------------------------------------------------------------------------------------------------------
# 6) local observation and crop coordinates
# ---------------------------------------------------------------------------------------------------------------------
def ref_local_obs(gm, overlay, pos, window, nbr, norm):
    n = len(pos)
    h, w = gm.shape
    half = window // 2
    out = np.zeros((n, 5, window, window), dtype=np.float32)
    for i in range(n):
        px, py = int(pos[i, 0]), int(pos[i, 1])
        for cy in range(window):
            for cx in range(window):
                gx, gy = px + cx - half, py + cy - half
                if not (0 <= gx < w and 0 <= gy < h):
                    out[i, 0, cy, cx] = 1.0
                    continue
                if overlay[gy, gx] or gm[gy, gx] == OCC:
                    out[i, 0, cy, cx] = 1.0
                if gm[gy, gx] == FREE and not overlay[gy, gx]:
                    out[i, 1, cy, cx] = 1.0
        out[i, 2, half, half] = 1.0
        for j in nbr[i]:
            if j < 0 or j == i:
                continue
            dx, dy = int(pos[j, 0]) - px, int(pos[j, 1]) - py
            if abs(dx) <= half and abs(dy) <= half:
                out[i, 3, half + dy, half + dx] = 1.0
        out[i, 4] = norm[i]
    return out


@pytest.mark.parametrize("seed", range(30))
def test_build_local_obs_equals_slow_reference(seed):
    rng = np.random.default_rng(800 + seed)
    h, w = int(rng.integers(4, 30)), int(rng.integers(4, 40))
    n = int(rng.choice([1, 2, 5, 12]))
    window = int(rng.choice([1, 3, 5, 9, 15, 33]))
    gm = arbitrary_map(rng, h, w)
    overlay = rng.random((h, w)) < float(rng.choice([0.0, 0.1, 0.4]))
    pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)
    for i in range(min(n, 4)):  # border and corner agents
        pos[i] = [(0, 0), (w - 1, h - 1), (0, h - 1), (w - 1, 0)][i]
    k = int(rng.integers(0, 6))
    nbr = rng.integers(-1, n, size=(n, k)).astype(np.int32)
    if seed % 2:  # neighbours close to the agent so that they fall inside small windows
        for i in range(n):
            for c in range(k):
                if nbr[i, c] >= 0 and rng.random() < 0.6:
                    j = nbr[i, c]
                    pos[j] = np.clip(pos[i] + rng.integers(-4, 5, 2), 0, [w - 1, h - 1])
    norm = (np.arange(n) / max(1, n - 1)).astype(np.float32)
    got = K.build_local_obs(gm, overlay, pos, window, nbr, norm)
    assert got.dtype == np.float32 and got.shape == (n, 5, window, window)
    assert np.array_equal(got, ref_local_obs(gm, overlay, pos, window, nbr, norm))


def test_build_local_obs_channels_by_hand():
    gm = np.zeros((6, 6), dtype=np.int8)
    gm[1:4, 1:4] = FREE
    gm[2, 2] = OCC
    overlay = np.zeros((6, 6), dtype=bool)
    overlay[3, 3] = True  # known free but a fault overlay
    overlay[0, 5] = True  # unknown and overlay
    pos = np.array([[1, 1], [3, 3]], dtype=np.int32)
    nbr = np.array([[1], [-1]], dtype=np.int32)
    obs = K.build_local_obs(gm, overlay, pos, 3, nbr, np.array([0.0, 1.0], dtype=np.float32))
    a = obs[0]  # window covers x 0..2, y 0..2
    assert a[0].tolist() == [[0, 0, 0], [0, 0, 0], [0, 0, 1]] and a[1].tolist() == [[0, 0, 0], [0, 1, 1], [0, 1, 0]]
    assert a[2].tolist() == [[0, 0, 0], [0, 1, 0], [0, 0, 0]]
    assert a[3].sum() == 0  # the neighbour at (3, 3) is outside the 3x3 window
    assert (a[4] == 0).all()
    b = obs[1]  # centred on the overlay cell (3, 3): x 2..4, y 2..4
    assert b[0].tolist() == [[1, 0, 0], [0, 1, 0], [0, 0, 0]]  # (2,2) wall, (3,3) overlay
    assert b[1].tolist() == [[0, 1, 0], [1, 0, 0], [0, 0, 0]]  # (3,2) and (2,3) are known free, (3,3) is overlay
    assert (b[4] == 1).all()
    # outside the map is an obstacle: an agent in the corner sees two rows and columns of walls
    corner = K.build_local_obs(gm, overlay, np.array([[0, 0]], dtype=np.int32), 5, np.zeros((1, 0), dtype=np.int32),
                               np.zeros(1, dtype=np.float32))[0]
    assert (corner[0][:2, :] == 1).all() and (corner[0][:, :2] == 1).all()
    # neighbour marker agrees with the crop index helpers
    big = K.build_local_obs(gm, overlay, pos, 5, np.array([[1], [0]], dtype=np.int32), np.zeros(2, dtype=np.float32))
    flat = K.global_to_crop(pos[0], pos[1], 5)
    assert big[0, 3].reshape(-1)[flat] == 1.0 and big[0, 3].sum() == 1.0


def test_build_local_obs_agrees_with_the_legacy_full_map_observation(legacy_env):
    """Away from the map edge and without overlay, the crop is a window of the legacy channels."""
    rng = np.random.default_rng(21)
    h, w, n, window = 30, 40, 6, 9
    half = window // 2
    gt = random_gt(rng, h, w, 0.15)
    gm = known_map(rng, gt, 0.4)
    pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)
    legacy = legacy_obs(legacy_env, pos, gm)
    idx = np.array([[j for j in range(n) if j != i] for i in range(n)], dtype=np.int32)
    norm = (np.arange(n) / max(1, n - 1)).astype(np.float32)
    got = K.build_local_obs(gm, np.zeros((h, w), dtype=bool), pos, window, idx, norm)
    for i in range(n):
        for cy in range(window):
            for cx in range(window):
                gx, gy = pos[i, 0] + cx - half, pos[i, 1] + cy - half
                if 0 <= gx < w and 0 <= gy < h:
                    assert np.array_equal(got[i, :, cy, cx], legacy[i, :, gy, gx]), (i, cx, cy)
                else:
                    assert got[i, 0, cy, cx] == 1.0 and got[i, 1:4, cy, cx].sum() == 0.0
                    assert got[i, 4, cy, cx] == legacy[i, 4, 0, 0]


def test_build_local_obs_ignores_neighbour_entries_beyond_the_agent_count():
    gm = np.ones((9, 9), dtype=np.int8)
    ov = np.zeros((9, 9), dtype=bool)
    base = np.array([[4, 4], [5, 4], [4, 5], [3, 4], [4, 3]], dtype=np.int32)
    pos = base[:2]  # a view: the three rows that follow it in memory are next to agent 0 but are not agents
    nbr = np.array([[1, 2, 3, 4], [0, 2, 3, 4]], dtype=np.int32)
    obs = K.build_local_obs(gm, ov, pos, 3, nbr, np.zeros(2, dtype=np.float32))
    assert obs[0, 3].sum() == 1.0 and obs[0, 3, 1, 2] == 1.0  # agent 1 is at dx = +1
    assert obs[1, 3].sum() == 1.0 and obs[1, 3, 1, 0] == 1.0  # agent 0 is at dx = -1


def test_build_local_obs_validation():
    gm = np.zeros((6, 6), dtype=np.int8)
    ov = np.zeros((6, 6), dtype=bool)
    pos = np.array([[1, 1]], dtype=np.int32)
    nbr = np.zeros((1, 0), dtype=np.int32)
    norm = np.zeros(1, dtype=np.float32)
    for bad in (0, 4, -3):
        with pytest.raises(ValueError):
            K.build_local_obs(gm, ov, pos, bad, nbr, norm)
    with pytest.raises(ValueError):
        K.build_local_obs(gm, np.zeros((5, 6), dtype=bool), pos, 3, nbr, norm)
    with pytest.raises(ValueError):
        K.build_local_obs(gm, ov, pos, 3, nbr, np.zeros(2, dtype=np.float32))
    with pytest.raises(ValueError):
        K.build_local_obs(gm, ov, pos, 3, np.zeros((2, 1), dtype=np.int32), norm)
    with pytest.raises(ValueError):
        K.build_local_obs(gm, ov, np.zeros((1, 3), dtype=np.int32), 3, nbr, norm)


@pytest.mark.parametrize("window", [1, 3, 5, 17, 33])
def test_crop_and_global_round_trip(window):
    rng = np.random.default_rng(window)
    half = window // 2
    for _ in range(6):
        pos = (int(rng.integers(-5, 300)), int(rng.integers(-5, 200)))
        for a in range(window * window):
            x, y = K.crop_to_global(pos, a, window)
            assert (x, y) == (pos[0] + a % window - half, pos[1] + a // window - half)
            assert K.global_to_crop(pos, (x, y), window) == a
    # array forms agree with the scalar forms
    n = 50
    pos = np.stack([rng.integers(0, 250, n), rng.integers(0, 150, n)], axis=1)
    acts = rng.integers(0, window * window, n)
    xs, ys = K.crop_to_global(pos, acts, window)
    flat = K.global_to_crop(pos, np.stack([xs, ys], axis=1), window)
    assert np.array_equal(flat, acts)
    for i in range(n):
        assert (int(xs[i]), int(ys[i])) == K.crop_to_global(pos[i], int(acts[i]), window)
    # cells outside the window map to -1, the centre and the window edge do not
    assert K.global_to_crop((10, 10), (10 + half + 1, 10), window) == -1
    assert K.global_to_crop((10, 10), (10, 10 - half - 1), window) == -1
    assert K.global_to_crop((10, 10), (10, 10), window) == half * window + half
    assert K.global_to_crop((10, 10), (10 + half, 10 + half), window) == window * window - 1
    assert (K.global_to_crop(pos, pos + window, window) == -1).all()


def test_crop_to_global_spec_example_and_validation():
    assert K.crop_to_global((20, 10), 0, 5) == (18, 8)
    assert K.crop_to_global((20, 10), 12, 5) == (20, 10)
    assert K.crop_to_global((20, 10), 24, 5) == (22, 12)
    assert K.crop_to_global((20, 10), 7, 5) == (20, 9)  # flat 7 = crop (2, 1)
    for bad in (-1, 25):
        with pytest.raises(ValueError):
            K.crop_to_global((20, 10), bad, 5)
    for bad in (0, 2, 4, -3):  # an even window has no centre cell; build_local_obs rejects it as well
        with pytest.raises(ValueError):
            K.crop_to_global((20, 10), 1, bad)
        with pytest.raises(ValueError):
            K.global_to_crop((20, 10), (21, 10), bad)
    assert isinstance(K.crop_to_global((20, 10), 3, 5)[0], int)
    assert isinstance(K.global_to_crop((20, 10), (21, 10), 5), int)


# ---------------------------------------------------------------------------------------------------------------------
# determinism
# ---------------------------------------------------------------------------------------------------------------------
def test_results_do_not_depend_on_the_numba_thread_count():
    rng = np.random.default_rng(99)
    h, w = 45, 70
    gt = random_gt(rng, h, w, 0.12)
    gm = known_map(rng, gt, 0.5, blobs=True)
    new = gm.copy()
    new[gm == UNKNOWN] = np.where(rng.random(int((gm == UNKNOWN).sum())) < 0.1, FREE, UNKNOWN)
    changed = new != gm
    n = 40
    pos = np.stack([rng.integers(0, w, n), rng.integers(0, h, n)], axis=1).astype(np.int32)
    nbr = rng.integers(-1, n, size=(n, 5)).astype(np.int32)
    norm = np.linspace(0, 1, n).astype(np.float32)
    overlay = rng.random((h, w)) < 0.05
    ig_prev = K.ig_map_fast(gm, 5, 24)

    def run_all():
        offsets, cells = K.batch_lidar_new_cells(pos, gm, gt, 5, 48)
        return (K.ig_map_fast(new, 5, 24), K.ig_map_incremental(new, ig_prev, changed, 5, 24), offsets, cells,
                K.build_local_obs(gm, overlay, pos, 17, nbr, norm))

    available = numba.config.NUMBA_NUM_THREADS
    counts = sorted({1, min(2, available), min(3, available), available})
    original = numba.get_num_threads()
    try:
        numba.set_num_threads(1)
        reference = run_all()
        for count in counts:
            numba.set_num_threads(count)
            for a, b in zip(run_all(), reference):
                assert np.array_equal(a, b), f"threads={count}"
    finally:
        numba.set_num_threads(original)
