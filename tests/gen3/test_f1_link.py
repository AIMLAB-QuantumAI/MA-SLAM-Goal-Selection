"""F1 수정 시험(링크): 벽 수의 끝점 교환 불변·대각 누락 제거(X301, X3b-01), legacy 명시 필드(X302, X3b-04),
물리 스칼라 유한성(X303), 이동 거리 기준 그늘(X304), 프로필 해시(X309)."""
from dataclasses import fields, replace
import math

import numpy as np
import pytest

from sim2d_gen3.link_model import LinkModel, count_walls
from sim2d_gen3.link_profiles import LADDER_PROFILES, PROFILES, LinkProfile, get_profile, profile_hash, randomize


# ------------------------------------------------------------------------------------------- independent reference
def _closed_cells_hit(a, b, shape):
    """Cells whose closed unit square the centre-to-centre segment a-b touches (exact integer geometry, scaled by 2).

    Independent of the traversal under test: separating-axis test of the segment against every cell box in the
    bounding box (the four box corners strictly on one side of the line = no contact)."""
    (xa, ya), (xb, yb) = a, b
    p0 = (2*xa+1, 2*ya+1)
    p1 = (2*xb+1, 2*yb+1)
    dx, dy = p1[0]-p0[0], p1[1]-p0[1]
    out = []
    for cy in range(min(ya, yb), max(ya, yb)+1):
        for cx in range(min(xa, xb), max(xa, xb)+1):
            sides = set()
            for qx, qy in ((2*cx, 2*cy), (2*cx+2, 2*cy), (2*cx, 2*cy+2), (2*cx+2, 2*cy+2)):
                c = dx*(qy-p0[1]) - dy*(qx-p0[0])
                sides.add((c > 0) - (c < 0))
            if not (sides == {1} or sides == {-1}):
                out.append((cx, cy))
    return out


def _random_grid(rng, h, w, frac=0.3):
    g = np.where(rng.random((h, w)) < frac, -1, 0)
    # add diagonal staircases, the pattern Bresenham leaked through
    for _ in range(4):
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        for k in range(min(h, w)):
            if 0 <= x+k < w and 0 <= y-k < h:
                g[y-k, x+k] = -1
    return g


# ------------------------------------------------------------------------------------------- walls (X301, X3b-01)
def test_minimal_reproduction_is_order_independent():
    g = np.zeros((3, 4), int)
    g[0, 1] = -1
    assert count_walls(g, (0, 0), (2, 1)) == count_walls(g, (2, 1), (0, 0)) == 1
    m = LinkModel(replace(get_profile('wifi5_office'), shadow_sigma_db=0.), 2)
    a = m.update(np.array([[0, 0], [2, 1]]), g, 0)
    b = m.update(np.array([[2, 1], [0, 0]]), g, 0)
    assert a.n_walls[0, 1] == b.n_walls[0, 1] == 1
    assert a.snr_db[0, 1] == b.snr_db[0, 1]


def _old_bresenham(g, a, b):
    """The pre-F1 count (plain Bresenham from a to b, endpoints included), re-implemented in Python."""
    (x, y), (x1, y1) = a, b
    dx, dy = abs(x1-x), abs(y1-y)
    sx, sy = (1 if x < x1 else -1), (1 if y < y1 else -1)
    err, count, inside = dx-dy, 0, False
    while True:
        hit = g[y, x] == -1
        count += hit and not inside
        inside = hit
        if (x, y) == (x1, y1):
            return count
        e = 2*err
        if e > -dy:
            err -= dy
            x += sx
        if e < dx:
            err += dx
            y += sy


def _separated(g, a, b):
    """True when the walls the segment touches cut a from b: no 4-connected path of free cells inside the set of cells
    whose closed square the segment touches (independent integer geometry, no traversal under test)."""
    cells = set(_closed_cells_hit(a, b, g.shape))
    free = {c for c in cells if g[c[1], c[0]] != -1}
    if a not in free or b not in free:
        return True
    seen, stack = {a}, [a]
    while stack:
        x, y = stack.pop()
        for n in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
            if n in free and n not in seen:
                seen.add(n)
                stack.append(n)
    return b not in seen


def test_random_pairs_swap_invariance_and_no_diagonal_leak():
    """Thousands of random pairs on random grids with diagonal staircases:
    * walls(a, b) == walls(b, a);
    * the count is positive exactly when a cell whose closed square the segment touches is a wall (independent integer
      geometry), hence also whenever those walls separate the endpoints (no diagonal leak);
    * the count is never below the old Bresenham count taken in the canonical direction (the old count from the other
      end could differ, which was the X301 defect)."""
    rng = np.random.default_rng(20261118)
    checked = separated = leaks_before = 0
    for _ in range(6):
        g = _random_grid(rng, 24, 30)
        for _ in range(600):
            a = (int(rng.integers(0, 30)), int(rng.integers(0, 24)))
            b = (int(rng.integers(0, 30)), int(rng.integers(0, 24)))
            w_ab, w_ba = count_walls(g, a, b), count_walls(g, b, a)
            assert w_ab == w_ba, (a, b)
            first, second = (a, b) if a <= b else (b, a)        # the canonical (x, y) order of the new traversal
            assert w_ab >= _old_bresenham(g, first, second), (a, b)
            touched_wall = any(g[y, x] == -1 for x, y in _closed_cells_hit(a, b, g.shape))
            assert (w_ab > 0) == touched_wall, (a, b)
            if _separated(g, a, b):
                separated += 1
                assert w_ab > 0, (a, b)
                leaks_before += min(_old_bresenham(g, a, b), _old_bresenham(g, b, a)) == 0
            checked += 1
    assert checked == 3600 and separated > 1000
    assert leaks_before > 0            # the old count did leak in this sample, so the check has teeth


def test_diagonal_contact_cases():
    g = np.zeros((4, 4), int)
    g[0, 1] = g[1, 0] = -1                            # two walls touching only at a corner
    assert count_walls(g, (0, 0), (1, 1)) == count_walls(g, (1, 1), (0, 0)) == 1
    g = np.zeros((6, 6), int)
    for x in range(6):
        g[5-x, x] = -1                                # anti-diagonal wall
    assert count_walls(g, (0, 0), (5, 5)) == count_walls(g, (5, 5), (0, 0)) == 1
    for wall in ((0, 1), (1, 0)):                     # only one corner neighbour is a wall (either side): still blocked
        g = np.zeros((4, 4), int)
        g[wall] = -1
        assert count_walls(g, (0, 0), (1, 1)) == count_walls(g, (1, 1), (0, 0)) == 1
        assert count_walls(g, (wall[1], wall[0]), (2, 2)) == 1                   # starts on the wall cell (x, y)


def test_horizontal_and_vertical_segments_unchanged():
    """Axis-aligned segments visit exactly the cells between the endpoints: the count equals the number of wall runs
    of that row or column slice (the previous Bresenham result)."""
    rng = np.random.default_rng(5)
    for _ in range(200):
        g = np.where(rng.random((9, 40)) < .35, -1, 0)
        y, x0, x1 = int(rng.integers(0, 9)), int(rng.integers(0, 40)), int(rng.integers(0, 40))
        row = g[y, min(x0, x1):max(x0, x1)+1] == -1
        runs = int(row[0]) + int(np.sum(row[1:] & ~row[:-1]))
        assert count_walls(g, (x0, y), (x1, y)) == runs
        gt = g.T.copy()
        assert count_walls(gt, (y, x0), (y, x1)) == runs
    grid = np.zeros((20, 240), int)
    grid[:, 30:34] = -1
    grid[:, 60:65] = -1
    assert count_walls(grid, (1, 5), (200, 5)) == 2


def test_link_matrix_is_permutation_covariant():
    p = replace(get_profile('wifi5_office'), shadow_sigma_db=0.)
    rng = np.random.default_rng(11)
    g = _random_grid(rng, 40, 60, .15)
    for _ in range(20):
        pos = np.stack([rng.integers(0, 60, 9), rng.integers(0, 40, 9)], axis=1)
        perm = rng.permutation(9)
        a = LinkModel(p, 9).update(pos, g, 0)
        b = LinkModel(p, 9).update(pos[perm], g, 0)
        ix = np.ix_(perm, perm)
        for name in ('dist_m', 'n_walls', 'snr_db', 'rate_bps', 'per_ref', 'adjacency'):
            assert np.array_equal(getattr(a, name)[ix], getattr(b, name)), name


# ------------------------------------------------------------------------------------------- legacy fields (X302, X3b-04)
def test_legacy_behaviour_comes_from_fields_not_names():
    base = get_profile('legacy_equivalent')
    assert base.hard_range_m == 20. and base.fixed_frame_loss == 0.
    grid = np.zeros((2, 200), int)
    renamed = replace(base, name='legacy_copy')
    randomized = randomize(base, np.random.default_rng(1))
    for p in (base, renamed, randomized):
        for cells, linked in ((50, True), (51, False), (99, False)):
            s = LinkModel(p, 2).update(np.array([[0, 0], [cells, 0]]), grid, 0)
            assert s.adjacency[0, 1] == linked, (p.name, cells)
            assert s.per_ref[0, 1] == (0. if linked else 1.)
    for name, rate, loss in (('rate1e4', 1e4, 0.), ('rate1e5', 1e5, 0.), ('loss30', 1e6, .3)):
        p = get_profile(name)
        assert p.name == name and p.fixed_frame_loss == loss and p.hard_range_m == 20.
        s = LinkModel(p, 2).update(np.array([[0, 0], [10, 0]]), grid, 0)
        assert s.rate_bps[0, 1] == rate and s.per_ref[0, 1] == loss
    # a radio profile with the fields keeps its RF rate but is cut beyond the range
    rf = replace(get_profile('wifi5_office'), shadow_sigma_db=0., hard_range_m=2.)
    assert not LinkModel(rf, 2).update(np.array([[0, 0], [6, 0]]), grid, 0).adjacency[0, 1]
    assert LinkModel(rf, 2).update(np.array([[0, 0], [5, 0]]), grid, 0).adjacency[0, 1]


def test_provenance_mirror_must_match_fields():
    p = get_profile('legacy_equivalent')
    with pytest.raises(ValueError):
        replace(p, provenance={**p.provenance, 'legacy_range_m': 40.})      # old way to change the range: refused
    q = replace(p, hard_range_m=40., provenance={**p.provenance, 'legacy_range_m': 40.})
    assert q.hard_range_m == 40.
    with pytest.raises(ValueError):
        replace(p, fixed_frame_loss=1.5, provenance={**p.provenance, 'legacy_per_ref': 1.5})
    assert set(LADDER_PROFILES) == {'rate1e4', 'rate1e5', 'loss30'}


def test_profile_hash_ignores_name_and_provenance_only():
    p = get_profile('wifi5_office')
    assert profile_hash(p) == profile_hash(replace(p, name='other', provenance={'x': 1}))
    assert profile_hash(p) != profile_hash(replace(p, wall_loss_db=13.))
    assert profile_hash(get_profile('rate1e4')) != profile_hash(get_profile('loss30'))
    assert len({profile_hash(get_profile(n)) for n in PROFILES}) == len(PROFILES)


# ------------------------------------------------------------------------------------------- finiteness (X303)
SCALARS = [f.name for f in fields(LinkProfile)
           if f.name not in ('name', 'provenance', 'rate_table', 'max_link_retries', 'per_ref_bytes',
                             'hard_range_m', 'fixed_frame_loss')]


@pytest.mark.parametrize('key', SCALARS)
@pytest.mark.parametrize('bad', [math.nan, math.inf, -math.inf])
def test_every_physical_scalar_rejects_nonfinite(key, bad):
    with pytest.raises(ValueError):
        replace(get_profile('wifi5_office'), **{key: bad})


@pytest.mark.parametrize('key', ['hard_range_m', 'fixed_frame_loss'])
@pytest.mark.parametrize('bad', [math.nan, math.inf, -1.])
def test_optional_legacy_fields_reject_invalid(key, bad):
    with pytest.raises(ValueError):
        replace(get_profile('wifi5_office'), **{key: bad})


# ------------------------------------------------------------------------------------------- shadowing (X304)
FLAT = replace(get_profile('wifi5_office'), exponent=0., wall_loss_db=0.)   # SNR = constant - shadow


def _pair_samples(moves, seeds=3000):
    """Robot 0 moves along x by ``moves`` (cells per update after t = 0), robot 1 stays. Returns snr[0,1] per update."""
    grid = np.zeros((3, 64), int)
    out = np.empty((seeds, len(moves)+1))
    for s in range(seeds):
        m = LinkModel(FLAT, 2, s)
        x = 0
        out[s, 0] = m.update(np.array([[x, 1], [63, 1]]), grid, 0.).snr_db[0, 1]
        for k, d in enumerate(moves):
            x += d
            out[s, k+1] = m.update(np.array([[x, 1], [63, 1]]), grid, float(k+1)).snr_db[0, 1]
    return out


def test_stationary_robots_keep_their_shadowing_and_consume_the_same_draws():
    grid = np.zeros((5, 5), int)
    pos = np.array([[0, 0], [4, 4], [2, 3]])
    still, moving = LinkModel(FLAT, 3, 9), LinkModel(FLAT, 3, 9)
    first = still.update(pos, grid, 0.).snr_db.copy()
    moving.update(pos, grid, 0.)
    for t in range(1, 40):
        assert np.array_equal(still.update(pos, grid, float(t)).snr_db, first)
        moving.update(np.array([[t % 2, 0], [4, 4], [2, 3]]), grid, float(t))
        # paired random streams: movement does not change how many draws are used
        assert still._rng.bit_generator.state == moving._rng.bit_generator.state


def test_stationary_variance_and_correlation_decays_with_distance():
    """Absolute variance: 3000 independent seeds, the stationary variance sigma**2 = 144 dB**2 has a standard error of
    about 144*sqrt(2/3000) = 3.7, so the tolerance is 15 (about 4 SE). Correlation after a move of d cells (sum over
    both endpoints) is rho**d; tolerance 0.05 (the standard error of a correlation of 3000 pairs is below 0.02)."""
    z = _pair_samples([1, 3, 8])
    sigma2 = FLAT.shadow_sigma_db**2
    for k in range(4):
        assert abs(z[:, k].var(ddof=1) - sigma2) < 15, k
    rho = FLAT.shadow_rho
    corr = [np.corrcoef(z[:, 0], z[:, k])[0, 1] for k in (1, 2, 3)]
    cum = [1, 4, 12]
    for c, d in zip(corr, cum):
        assert abs(c - rho**d) < .05, (c, d)
    assert corr[0] > corr[1] > corr[2]


def test_split_moves_have_the_same_distribution_as_one_move():
    one = _pair_samples([6])
    split = _pair_samples([2, 2, 2])
    target = FLAT.shadow_rho**6
    c_one = np.corrcoef(one[:, 0], one[:, -1])[0, 1]
    c_split = np.corrcoef(split[:, 0], split[:, -1])[0, 1]
    assert abs(c_one - target) < .05 and abs(c_split - target) < .05 and abs(c_one - c_split) < .06
    assert abs(one[:, -1].var(ddof=1) - split[:, -1].var(ddof=1)) < 20


def test_same_time_calls_are_idempotent_and_seed_paths_replay():
    grid = np.zeros((10, 10), int)
    a = LinkModel(FLAT, 3, 4)
    path = [np.array([[k % 7, 1], [9, 9], [2, k % 5]]) for k in range(15)]
    seq = []
    for t, pos in enumerate(path):
        s = a.update(pos, grid, float(t)).snr_db.copy()
        state = a._rng.bit_generator.state
        again = a.update(pos, grid, float(t)).snr_db
        other = a.update(np.array([[0, 0], [1, 1], [2, 2]]), grid, float(t))      # same time, other positions
        assert np.array_equal(s, again) and a._rng.bit_generator.state == state
        assert np.array_equal(a._shadow, a._shadow.T)
        del other
        seq.append(s)
    b = LinkModel(FLAT, 3, 4)
    for t, pos in enumerate(path):
        assert np.array_equal(b.update(pos, grid, float(t)).snr_db, seq[t])
