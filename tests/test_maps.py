"""Tests of sim2d.maps: base tile vs the legacy oracle, tiling, seam doors, outer wall, percolation and timing.

The checks below use their own small reference implementations (pure Python BFS, door scan) instead of the helpers of
the module under test wherever the property matters."""
import json
import time
from collections import deque

import numpy as np
import pytest

from sim2d.maps import (
    MapBuildResult,
    MapConfig,
    build_base_tile,
    build_map,
    connected_components,
    _even_starts,
    door_mask,
    ensure_single_component,
    tiled_shape,
    verify_map,
)
from tests.legacy_env_reference import MultiAgentExplorationEnv

OCC = -1
BH, BW = 30, 50
SH, SW = BH - 1, BW - 1   # tile origins are one cell closer than the tile size: neighbours share the border wall


# ----------------------------------------------------------------------------------------------------------------
# helpers (independent of the implementation)
# ----------------------------------------------------------------------------------------------------------------
def py_labels(grid):
    """Reference 4-connected labelling: (labels, n)."""
    h, w = grid.shape
    labels = np.zeros((h, w), dtype=np.int32)
    n = 0
    for y in range(h):
        for x in range(w):
            if grid[y, x] == OCC or labels[y, x]:
                continue
            n += 1
            labels[y, x] = n
            dq = deque([(y, x)])
            while dq:
                cy, cx = dq.popleft()
                for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                    if 0 <= ny < h and 0 <= nx < w and grid[ny, nx] != OCC and not labels[ny, nx]:
                        labels[ny, nx] = n
                        dq.append((ny, nx))
    return labels, n


def ring_ok(grid):
    return bool((grid[0, :] == OCC).all() and (grid[-1, :] == OCC).all()
                and (grid[:, 0] == OCC).all() and (grid[:, -1] == OCC).all())


def ref_min_wall_cells(grid, lab_a, lab_b, labels):
    """Fewest interior wall cells to carve to join components ``lab_a`` and ``lab_b`` (0-1 BFS, ring is off limits)."""
    h, w = grid.shape
    inf = 10 ** 9
    dist = np.full((h, w), inf, dtype=np.int64)
    dq = deque()
    for y, x in zip(*np.nonzero(labels == lab_a)):
        dist[y, x] = 0
        dq.append((y, x))
    while dq:
        cy, cx = dq.popleft()
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if not (0 <= ny < h and 0 <= nx < w):
                continue
            wall = grid[ny, nx] == OCC
            if wall and not (0 < ny < h - 1 and 0 < nx < w - 1):
                continue
            nd = dist[cy, cx] + (1 if wall else 0)
            if nd < dist[ny, nx]:
                dist[ny, nx] = nd
                (dq.appendleft if not wall else dq.append)((ny, nx))
    return int(dist[labels == lab_b].min())


def make_tile(h=30, w=50):
    tile = np.zeros((h, w), dtype=np.int8)
    tile[0, :] = tile[-1, :] = OCC
    tile[:, 0] = tile[:, -1] = OCC
    return tile


def tiled(tiles, base=(BH, BW)):
    """(height, width) of the map: neighbouring tiles share one border wall, so n tiles of b cells are n*(b-1)+1 long."""
    tx, ty = tiles
    return ty * (base[0] - 1) + 1, tx * (base[1] - 1) + 1


def replicate(tile, tiles):
    """Pure replication of ``tile`` with shared border walls (what ``build_map`` returns before doors are cut)."""
    tx, ty = tiles
    bh, bw = tile.shape
    out = np.full(tiled(tiles, (bh, bw)), OCC, dtype=np.int8)
    for j in range(ty):
        for i in range(tx):
            out[j * (bh - 1):j * (bh - 1) + bh, i * (bw - 1):i * (bw - 1) + bw] = tile
    return out


def seam_lines(tiles, base=(BH, BW)):
    """Expected (orientation, tile_a, tile_b, wall_line) of every interior seam, counted from the tile grid."""
    tx, ty = tiles
    bh, bw = base
    out = []
    for j in range(ty):
        for i in range(1, tx):
            out.append(("vertical", (i - 1, j), (i, j), i * (bw - 1)))
    for j in range(1, ty):
        for i in range(tx):
            out.append(("horizontal", (i, j - 1), (i, j), j * (bh - 1)))
    return out


def check_map(res, tiles, base=(BH, BW), min_doors=2):
    """Full structural check of a build result; returns nothing, raises AssertionError."""
    out, rep = res.gt_map, res.report
    tx, ty = tiles
    assert out.dtype == np.int8 and out.shape == tiled(tiles, base) == tiled_shape(tiles, base)
    assert set(np.unique(out).tolist()) <= {-1, 0}
    assert ring_ok(out)
    expected = seam_lines(tiles, base)
    assert len(rep["seams"]) == rep["seam_count"] == len(expected) == (tx - 1) * ty + (ty - 1) * tx
    for seam, (orient, ta, tb, line0) in zip(rep["seams"], expected):
        assert (seam["orientation"], seam["tiles"][0], seam["tiles"][1], seam["wall_line"]) == (orient, ta, tb, line0)
        assert len(seam["doors"]) == seam["n_doors"] >= min_doors
        w = seam["door_width"]
        for s in seam["doors"]:
            for k in range(w):
                if orient == "vertical":
                    lane = out[s + k, line0 - 1:line0 + 2]          # end, wall, end
                else:
                    lane = out[line0 - 1:line0 + 2, s + k]
                assert (seam["span"][0] <= s + k < seam["span"][1])
                assert (lane == 0).all(), (orient, line0, s, k, lane)
    labels, n = py_labels(out)
    assert n == 1
    assert rep["components_after_repair"] == 1


# ----------------------------------------------------------------------------------------------------------------
# base tile and identity
# ----------------------------------------------------------------------------------------------------------------
def test_base_tile_matches_legacy_oracle_exactly():
    legacy = MultiAgentExplorationEnv()
    tile = build_base_tile()
    assert tile.shape == legacy.gt_map.shape == (BH, BW)
    assert tile.dtype == np.int8 == legacy.gt_map.dtype
    assert np.array_equal(tile, legacy.gt_map)
    assert int((tile == OCC).sum()) == int((legacy.gt_map == OCC).sum())


def test_base_tile_is_a_fresh_array_each_call():
    a = build_base_tile()
    a[10, 10] = OCC
    a[1, 1] = OCC
    b = build_base_tile()
    assert b[1, 1] == 0
    assert np.array_equal(b, MultiAgentExplorationEnv().gt_map)


def test_single_tile_map_equals_base_tile():
    res = build_map(tiles=(1, 1))
    assert isinstance(res, MapBuildResult)
    assert np.array_equal(res.gt_map, build_base_tile())
    assert res.report["seam_count"] == 0 and res.report["carved_cells"] == 0
    assert res.report["components_before_repair"] == res.report["components_after_repair"] == 1
    for seed in (0, 1, 12345):
        assert np.array_equal(build_map((1, 1), seed=seed).gt_map, build_base_tile())


def test_build_map_result_is_independent_of_the_base_tile_and_earlier_calls():
    base = build_base_tile()
    snapshot = base.copy()
    res = build_map((2, 2), base_tile=base)
    res.gt_map[:] = 0
    assert np.array_equal(base, snapshot)
    again = build_map((2, 2), base_tile=base)
    assert ring_ok(again.gt_map)
    assert np.array_equal(again.gt_map, build_map((2, 2)).gt_map)


# ----------------------------------------------------------------------------------------------------------------
# 5x5 map
# ----------------------------------------------------------------------------------------------------------------
def test_5x5_shape_ring_and_seam_count():
    res = build_map((5, 5))
    assert res.gt_map.shape == (146, 246) == tiled_shape((5, 5)) == (5 * 29 + 1, 5 * 49 + 1)  # shared border walls
    assert res.gt_map.dtype == np.int8
    assert ring_ok(res.gt_map)
    assert res.report["seam_count"] == 40  # 4 vertical seams x 5 tile rows + 4 horizontal seams x 5 tile columns
    assert sum(s["orientation"] == "vertical" for s in res.report["seams"]) == 20
    assert sum(s["orientation"] == "horizontal" for s in res.report["seams"]) == 20


def test_5x5_vertical_walls_have_two_doors_and_horizontal_walls_three():
    for seed in range(8):
        res = build_map((5, 5), seed=seed)
        for seam in res.report["seams"]:
            assert seam["n_doors"] == (2 if seam["orientation"] == "vertical" else 3), (seed, seam)
        v = verify_map(res.gt_map, (5, 5))
        assert v["doors_vertical"] == [2] * 20 and v["doors_horizontal"] == [3] * 20


def wall_gaps(seam):
    """Lengths of the wall stretches along a seam: corner -> first door, between doors, last door -> corner."""
    w = seam["door_width"]
    offs = [d - seam["span"][0] for d in seam["doors"]]
    span = seam["span"][1] - seam["span"][0]
    return [offs[0] - 1] + [b - (a + w) for a, b in zip(offs, offs[1:])] + [span - 1 - (offs[-1] + w)]


def test_even_layout_places_identical_equally_spaced_doors_on_every_seam():
    """The doors of every vertical wall sit at the same offsets, those of every horizontal wall likewise, and the wall
    stretches between them are equal (up to the one cell that cannot be divided): nothing is random."""
    for seed in (0, 5):
        res = build_map((5, 5), seed=seed)
        for seam in res.report["seams"]:
            offsets = [d - seam["span"][0] for d in seam["doors"]]
            assert seam["layout"] == "even" and seam["relaxed"] is False
            assert offsets == ([9, 19] if seam["orientation"] == "vertical" else [11, 24, 37]), (seed, seam)
            gaps = wall_gaps(seam)
            assert max(gaps) - min(gaps) <= 1 and gaps == gaps[::-1], gaps        # equal and symmetric
        vertical = wall_gaps(next(x for x in res.report["seams"] if x["orientation"] == "vertical"))
        assert vertical == [8, 8, 8]                                                # 28 lanes - 2 doors x 2 = 24 = 3 x 8
    a, b = build_map((5, 5), seed=1), build_map((5, 5), seed=9)
    assert np.array_equal(a.gt_map, b.gt_map)                                       # the seed does not move the doors
    flipped = build_map((5, 5), MapConfig(tile_transform="flip"), seed=3)
    assert [x["doors"] for x in flipped.report["seams"]] == [x["doors"] for x in a.report["seams"]]


@pytest.mark.parametrize("span,n,width,expected", [
    (30, 2, 2, [9, 19]),                # 28 lanes: 3 stretches of 8
    (50, 3, 2, [11, 24, 37]),           # 48 lanes: stretches 10, 11, 11, 10 (extra cells go to the middle)
    (50, 1, 2, [24]),                   # a single door is centred: stretches 23 and 23
    (12, 2, 3, [2, 7]),                 # 10 lanes - 6 = 4 wall cells in 3 stretches: 1, 2, 1
    (8, 3, 2, None),                    # 6 lanes cannot hold 3 doors of width 2 with a wall cell between them
])
def test_even_starts_split_the_usable_lanes_into_equal_stretches(span, n, width, expected):
    got = _even_starts(span, n, width)
    assert got == expected
    if got is not None:
        gaps = [got[0] - 1] + [b - (a + width) for a, b in zip(got, got[1:])] + [span - 1 - (got[-1] + width)]
        assert max(gaps) - min(gaps) <= 1 and gaps == gaps[::-1] and min(gaps) >= 1


def test_even_layout_falls_back_to_the_random_picker_when_a_position_is_blocked():
    tile = tile_with_side_openings(range(3, 8))          # only rows 3..7 are open: the even offsets 9 and 19 are not doors
    seam = build_map((2, 1), base_tile=tile).report["seams"][0]
    assert seam["layout"] == "random" and seam["n_doors"] == 2
    assert build_map((2, 1)).report["seams"][0]["layout"] == "even"


def test_random_layout_is_still_available_and_reports_it():
    res = build_map((5, 5), MapConfig(door_layout="random"), seed=4)
    assert {x["layout"] for x in res.report["seams"]} == {"random"}
    check_map(res, (5, 5))
    offsets = {tuple(d - x["span"][0] for d in x["doors"]) for x in res.report["seams"] if x["orientation"] == "vertical"}
    assert len(offsets) > 1                                # not identical on every seam any more


def test_every_wall_is_one_cell_thick_and_no_wall_is_doubled():
    """Seam walls, the outer ring and the room walls of a tile all have the same thickness of one cell."""
    res = build_map((5, 5), seed=4)
    out = res.gt_map
    mask = door_mask(res.report)
    for orient, ta, tb, line0 in seam_lines((5, 5)):
        # the cells next to the seam wall are the tile's own free border lane, so the wall itself is a single line
        if orient == "vertical":
            j = ta[1]
            rows = slice(j * SH + 1, j * SH + BH - 1)
            assert (out[rows, line0 - 1] == 0).all() and (out[rows, line0 + 1] == 0).all()
            assert ((out[rows, line0] == OCC) | mask[rows, line0]).all()
        else:
            i = ta[0]
            cols = slice(i * SW + 1, i * SW + BW - 1)
            assert (out[line0 - 1, cols] == 0).all() and (out[line0 + 1, cols] == 0).all()
            assert ((out[line0, cols] == OCC) | mask[line0, cols]).all()
    # the outer ring is one cell as well: the lane just inside it is free except where a seam wall meets the ring
    across = np.ones(out.shape[1], dtype=bool)
    across[[i * SW for i in range(6)]] = False        # columns of the vertical seam walls (and the two ring columns)
    down = np.ones(out.shape[0], dtype=bool)
    down[[j * SH for j in range(6)]] = False          # rows of the horizontal seam walls (and the two ring rows)
    assert (out[1, across] == 0).all() and (out[-2, across] == 0).all()
    assert (out[down, 1] == 0).all() and (out[down, -2] == 0).all()
    # interior room walls of the tile have the legacy thickness (one cell), unchanged by the tiling
    assert np.array_equal(out[1:BH - 1, 1:BW - 1], build_base_tile()[1:-1, 1:-1])


def test_5x5_every_seam_has_doors_free_through_the_wall():
    res = build_map((5, 5), seed=3)
    check_map(res, (5, 5))
    # independent door count from the finished map, every seam separately
    out = res.gt_map
    total = 0
    for orient, ta, tb, line0 in seam_lines((5, 5)):
        if orient == "vertical":
            j = ta[1]
            passable = [(out[y, line0 - 1:line0 + 2] == 0).all() for y in range(j * SH, j * SH + BH)]
        else:
            i = ta[0]
            passable = [(out[line0 - 1:line0 + 2, x] == 0).all() for x in range(i * SW, i * SW + BW)]
        runs = sum(1 for k, p in enumerate(passable) if p and (k == 0 or not passable[k - 1]))
        assert runs == (2 if orient == "vertical" else 3), (orient, ta, tb)
        total += runs
    assert total == sum(res.report["doors_per_seam"]) == 20 * 2 + 20 * 3


def test_5x5_seam_walls_stay_walls_outside_doors():
    res = build_map((5, 5), seed=1)
    out = res.gt_map
    mask = door_mask(res.report)
    for orient, ta, tb, line0 in seam_lines((5, 5)):
        if orient == "vertical":
            j = ta[1]
            block = out[j * SH:j * SH + BH, line0]
            m = mask[j * SH:j * SH + BH, line0]
        else:
            i = ta[0]
            block = out[line0, i * SW:i * SW + BW]
            m = mask[line0, i * SW:i * SW + BW]
        assert (block[~m] == OCC).all()
        assert (block[m] == 0).all()


def test_5x5_single_connected_component():
    res = build_map((5, 5), seed=7)
    labels, n = py_labels(res.gt_map)
    assert n == 1
    assert connected_components(res.gt_map)[1] == 1
    assert res.report["components_before_repair"] == 1 and res.report["components_after_repair"] == 1
    assert res.report["repair_carved_cells"] == 0
    v = verify_map(res.gt_map, (5, 5))
    assert v["components"] == 1 and v["outer_wall_ok"] and v["seam_count"] == 40
    assert v["min_doors_per_seam"] == 2 and v["max_doors_per_seam"] == 3 and v["seams_ok"] and v["connected"]


def test_5x5_doors_respect_min_spacing_and_stay_off_tile_corners():
    for seed in range(12):
        res = build_map((5, 5), seed=seed)
        for seam in res.report["seams"]:
            starts = seam["doors"]
            assert all(b - a >= 8 for a, b in zip(starts, starts[1:])), (seed, seam)
            assert not seam["relaxed"] and seam["n_doors"] == (2 if seam["orientation"] == "vertical" else 3)
            lo, hi = seam["span"]
            assert all(lo + 1 <= s and s + seam["door_width"] <= hi - 1 for s in starts)


def test_carved_cell_accounting():
    res = build_map((5, 5), seed=2)
    mask = door_mask(res.report)
    assert res.report["door_carved_cells"] == int(mask.sum()) == (20 * 2 + 20 * 3) * 2   # doors x width, one wall cell deep
    assert res.report["carved_cells"] == res.report["door_carved_cells"] + res.report["repair_carved_cells"]
    expected = replicate(build_base_tile(), (5, 5))
    assert int((expected != res.gt_map).sum()) == res.report["carved_cells"]


# ----------------------------------------------------------------------------------------------------------------
# reproducibility and transforms
# ----------------------------------------------------------------------------------------------------------------
def test_seed_reproducibility_and_variation():
    a, b = build_map((5, 5), seed=11), build_map((5, 5), seed=11)
    assert np.array_equal(a.gt_map, b.gt_map)
    assert a.report == b.report
    rnd = MapConfig(door_layout="random")
    others = {build_map((5, 5), rnd, seed=s).gt_map.tobytes() for s in range(1, 6)}
    assert len(others) > 1  # in the random layout the doors move with the seed
    assert not np.array_equal(build_map((5, 5), rnd, seed=1).gt_map, build_map((5, 5), rnd, seed=2).gt_map)
    assert np.array_equal(build_map((5, 5), seed=1).gt_map, build_map((5, 5), seed=2).gt_map)  # the even layout does not


def test_config_seed_overrides_argument_seed():
    pinned = build_map((3, 3), MapConfig(seed=7), seed=99)
    assert np.array_equal(pinned.gt_map, build_map((3, 3), seed=7).gt_map)
    assert pinned.report["seed"] == 7


def test_build_does_not_touch_global_rng_state():
    np.random.seed(123)
    before = np.random.get_state()[1].copy()
    build_map((3, 3), MapConfig(tile_transform="flip"), seed=5)
    assert np.array_equal(np.random.get_state()[1], before)


def test_none_mode_is_pure_replication_outside_door_cells():
    for tiles in ((5, 5), (2, 3)):
        res = build_map(tiles, MapConfig(tile_transform="none"), seed=4)
        expected = replicate(build_base_tile(), tiles)
        mask = door_mask(res.report)
        assert mask.any()
        assert np.array_equal(res.gt_map[~mask], expected[~mask])
        assert (res.gt_map[mask] == 0).all()
        assert all(f == (False, False) for row in res.report["flips"] for f in row)


def test_flip_mode_differs_across_seeds_and_is_reproducible():
    cfg = MapConfig(tile_transform="flip")
    a1, a2 = build_map((5, 5), cfg, seed=1), build_map((5, 5), cfg, seed=1)
    b = build_map((5, 5), cfg, seed=2)
    assert np.array_equal(a1.gt_map, a2.gt_map) and a1.report == a2.report
    assert not np.array_equal(a1.gt_map, b.gt_map)
    assert a1.report["flips"] != b.report["flips"]
    assert not np.array_equal(a1.gt_map, build_map((5, 5), MapConfig(), seed=1).gt_map)
    assert any(f != (False, False) for row in a1.report["flips"] for f in row)


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_flip_mode_tiles_are_exact_flips_with_own_wall_and_keep_invariants(seed):
    res = build_map((4, 3), MapConfig(tile_transform="flip"), seed=seed)
    check_map(res, (4, 3))
    base = build_base_tile()
    mask = door_mask(res.report)
    for j, row in enumerate(res.report["flips"]):
        for i, (lr, ud) in enumerate(row):
            tile = base
            if lr:
                tile = tile[:, ::-1]
            if ud:
                tile = tile[::-1, :]
            sl = (slice(j * SH, j * SH + BH), slice(i * SW, i * SW + BW))
            block, m = res.gt_map[sl], mask[sl]
            assert np.array_equal(block[~m], tile[~m])
            # every tile keeps its own outer wall (doors only cut through it at seams)
            assert (block[0, :][~m[0, :]] == OCC).all() and (block[:, 0][~m[:, 0]] == OCC).all()


def flipped(tile, left_right, up_down):
    if left_right:
        tile = tile[:, ::-1]
    if up_down:
        tile = tile[::-1, :]
    return tile


def test_flip_mode_flips_vary_per_tile_and_use_both_axes():
    """Orientations are read back from the finished map (tile interiors, which doors never touch), not from the
    report, so a generator that reuses one flip pair, or never flips one axis, cannot stay self-consistent."""
    base = build_base_tile()
    variants = {(lr, ud): flipped(base, lr, ud)[1:-1, 1:-1] for lr in (False, True) for ud in (False, True)}
    assert len({v.tobytes() for v in variants.values()}) == 4   # the four orientations are distinguishable
    cfg = MapConfig(tile_transform="flip")
    seen = set()
    for seed in range(4):
        res = build_map((5, 5), cfg, seed=seed)
        assert res.report["repair_carved_cells"] == 0            # interiors are untouched
        read = []
        for j in range(5):
            row = []
            for i in range(5):
                interior = res.gt_map[j * SH + 1:j * SH + BH - 1, i * SW + 1:i * SW + BW - 1]
                match = [key for key, v in variants.items() if np.array_equal(interior, v)]
                assert len(match) == 1, (seed, i, j)
                row.append(match[0])
            read.append(row)
        assert read == res.report["flips"]
        flat = [f for row in read for f in row]
        lr, ud = sum(f[0] for f in flat), sum(f[1] for f in flat)
        assert 0 < lr < 25 and 0 < ud < 25, (seed, lr, ud)      # both axes are used and not every tile alike
        assert len(set(flat)) == 4, (seed, set(flat))            # left/right and up/down vary independently per tile
        seen.update(flat)
    assert len(seen) == 4


def test_flip_mode_one_by_one_is_the_base_tile_for_every_seed():
    """Spec rule 0: tiles=(1, 1) equals build_base_tile() whatever the config (a lone tile is never flipped)."""
    cfg = MapConfig(tile_transform="flip")
    base = build_base_tile()
    for seed in range(40):
        res = build_map((1, 1), cfg, seed=seed)
        assert np.array_equal(res.gt_map, base), seed
        assert res.report["flips"] == [[(False, False)]]
        assert ring_ok(res.gt_map) and res.report["components_after_repair"] == 1


# ----------------------------------------------------------------------------------------------------------------
# non-square grids and config variants
# ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("tiles,shape,seams", [((2, 3), (88, 99), 3 + 4), ((1, 5), (146, 50), 4), ((5, 1), (30, 246), 4),
                                               ((3, 2), (59, 148), 4 + 3), ((2, 2), (59, 99), 4)])
@pytest.mark.parametrize("mode", ["none", "flip"])
def test_non_square_tile_grids(tiles, shape, seams, mode):
    res = build_map(tiles, MapConfig(tile_transform=mode), seed=6)
    assert res.gt_map.shape == shape
    assert res.report["seam_count"] == seams
    assert res.report["tiles"] == tiles
    check_map(res, tiles)
    v = verify_map(res.gt_map, tiles)
    assert v["seam_count"] == seams and v["components"] == 1 and v["outer_wall_ok"]
    assert v["doors_per_seam"] == res.report["doors_per_seam"]


def test_wider_doors_and_more_doors_per_seam():
    res = build_map((3, 3), MapConfig(doors_vertical_seam=3, doors_horizontal_seam=3, door_width=3, min_door_spacing=8), seed=2)
    check_map(res, (3, 3), min_doors=3)
    assert res.report["min_doors_per_seam"] >= 3
    assert all(s["door_width"] == 3 for s in res.report["seams"])
    v = verify_map(res.gt_map, (3, 3))
    assert v["min_doors_per_seam"] >= 3


def test_config_validation():
    with pytest.raises(ValueError):
        MapConfig(doors_vertical_seam=1)
    with pytest.raises(ValueError):
        MapConfig(doors_horizontal_seam=1)
    with pytest.raises(ValueError):
        MapConfig(door_width=0)
    with pytest.raises(ValueError):
        MapConfig(door_layout="grid")
    with pytest.raises(ValueError):
        MapConfig(door_layout=None)
    with pytest.raises(ValueError):
        MapConfig(min_door_spacing=0)
    with pytest.raises(ValueError):
        MapConfig(tile_transform="rotate")
    with pytest.raises(ValueError):
        build_map((0, 5))
    with pytest.raises(ValueError):
        build_map((5,))
    cfg = MapConfig()
    assert (cfg.doors_vertical_seam, cfg.doors_horizontal_seam, cfg.door_width, cfg.min_door_spacing, cfg.tile_transform,
            cfg.ensure_single_component, cfg.door_layout) == (2, 3, 2, 8, "none", True, "even")


@pytest.mark.parametrize("bad", [(2.5, 2), (2.0, 2), "55", b"55", (True, 2), ("2", 2), (2, 2, 2), (2,), 5, None, (0, 2),
                                 (2, -1)])
def test_tiles_must_be_two_positive_integers(bad):
    with pytest.raises(ValueError):
        build_map(bad)
    with pytest.raises(ValueError):
        verify_map(np.zeros((60, 100), dtype=np.int8), bad)


@pytest.mark.parametrize("bad", [1.5, 1.0, "3", True, -1, None])
def test_seed_must_be_a_non_negative_integer(bad):
    with pytest.raises(ValueError):
        build_map((2, 2), seed=bad)
    if bad is not None:
        with pytest.raises(ValueError):
            MapConfig(seed=bad)


@pytest.mark.parametrize("field,bad", [("doors_vertical_seam", 2.5), ("doors_vertical_seam", "2"), ("doors_horizontal_seam", True),
                                       ("doors_horizontal_seam", 3.0), ("door_width", 2.5), ("door_width", "2"), ("min_door_spacing", 8.0),
                                       ("tile_transform", None), ("tile_transform", ["none"]),
                                       ("ensure_single_component", 1), ("ensure_single_component", "no")])
def test_config_fields_must_have_the_right_type(field, bad):
    with pytest.raises(ValueError):
        MapConfig(**{field: bad})


@pytest.mark.parametrize("field,bad", [("doors_vertical_seam", 1), ("doors_horizontal_seam", 1), ("doors_horizontal_seam", 2.5),
                                       ("door_width", 0),
                                       ("min_door_spacing", 0), ("tile_transform", "rotate"), ("seed", -3),
                                       ("ensure_single_component", "no")])
def test_config_assigned_after_construction_is_validated_by_build_map(field, bad):
    """The dataclass is mutable; build_map must not accept what the constructor would have rejected."""
    cfg = MapConfig()
    setattr(cfg, field, bad)
    with pytest.raises(ValueError):
        build_map((2, 2), cfg)
    cfg = MapConfig()
    cfg.doors_vertical_seam = cfg.doors_horizontal_seam = 3   # a valid assignment still works
    assert build_map((2, 2), cfg).report["min_doors_per_seam"] >= 3


def test_numpy_integers_are_valid_arguments():
    ref = build_map((2, 3), MapConfig(seed=5))
    got = build_map((np.int64(2), np.int32(3)), MapConfig(seed=np.int64(5), door_width=np.int64(2)), seed=np.int8(9))
    assert np.array_equal(ref.gt_map, got.gt_map) and got.report["tiles"] == (2, 3) and got.report["seed"] == 5
    assert isinstance(got.report["seed"], int) and all(isinstance(v, int) for v in got.report["tiles"])
    assert verify_map(got.gt_map, (np.int64(2), np.int64(3)), (np.int64(30), np.int64(50)))["connected"]


@pytest.mark.parametrize("bad", [(1, 1), (2, 50), (30, 2), (30,), (30, 50, 1), 30, None, (30.0, 50), "30", (0, 0)])
def test_verify_map_rejects_a_base_shape_below_three_by_three_or_malformed(bad):
    with pytest.raises(ValueError):
        verify_map(np.zeros((60, 100), dtype=np.int8), (2, 2), bad)


def test_verify_map_with_a_one_cell_base_shape_is_a_value_error_not_an_index_error():
    # 100x60 tiles of 1x1 cells fit the array shape exactly; the seam lookups used to run off the array
    with pytest.raises(ValueError, match="at least 3x3"):
        verify_map(np.zeros((60, 100), dtype=np.int8), (100, 60), (1, 1))


def test_report_and_verify_key_names_are_pinned():
    """Consumers index these names; the specs do not fix them, so the tests do."""
    res = build_map((2, 2))
    assert set(res.report) == {"tiles", "base_shape", "shape", "seed", "tile_transform", "flips", "seams", "seam_count",
                               "doors_per_seam", "min_doors_per_seam", "max_doors_per_seam",
                               "components_before_repair", "components_after_repair", "door_carved_cells",
                               "repair_carved_cells", "carved_cells"}
    assert set(res.report["seams"][0]) == {"orientation", "wall_line", "span", "doors", "door_width", "n_doors",
                                           "n_requested", "n_candidates", "carved_cells", "spacing_used", "relaxed",
                                           "layout", "tiles"}
    assert set(verify_map(res.gt_map, (2, 2))) == {"components", "outer_wall_ok", "seam_count", "doors_per_seam",
                                                   "doors_vertical", "doors_horizontal", "min_doors_per_seam",
                                                   "max_doors_per_seam", "seams_ok", "connected"}
    assert set(build_map((1, 1)).report) == set(res.report)
    json.dumps(res.report)                                    # plain Python types only


# ----------------------------------------------------------------------------------------------------------------
# seams that cannot host doors, spacing relaxation
# ----------------------------------------------------------------------------------------------------------------
def test_tile_that_cannot_host_doors_raises_value_error():
    tile = make_tile()
    tile[:, 1] = OCC   # west door ends all blocked
    tile[:, 48] = OCC  # east door ends all blocked
    with pytest.raises(ValueError, match="cannot host"):
        build_map((2, 1), base_tile=tile)
    with pytest.raises(ValueError, match="cannot host"):
        build_map((5, 5), base_tile=tile)
    # vertical seams need the side columns, horizontal ones the top/bottom rows: 1x2 still works, 1x1 has no seams
    check_map(build_map((1, 2), base_tile=tile), (1, 2), base=(30, 50))
    assert np.array_equal(build_map((1, 1), base_tile=tile).gt_map, tile)


@pytest.mark.parametrize("blocked_col", [1, 48])
def test_both_door_ends_must_be_free(blocked_col):
    tile = make_tile()
    tile[:, blocked_col] = OCC   # one side of every vertical door blocked: the other side being free is not enough
    with pytest.raises(ValueError, match="cannot host"):
        build_map((2, 1), base_tile=tile)


def test_seam_with_a_single_usable_position_raises_and_does_not_fall_back_to_one_door():
    tile = make_tile()
    tile[:, 1] = OCC
    tile[:, 48] = OCC
    tile[5:7, 1] = 0   # exactly one door position (rows 5 and 6) on each side
    tile[5:7, 48] = 0
    with pytest.raises(ValueError, match="cannot host 2 doors"):
        build_map((2, 1), base_tile=tile)
    with pytest.raises(ValueError):
        build_map((2, 1), MapConfig(door_width=31), base_tile=make_tile())  # door wider than the tile


def test_spacing_is_relaxed_progressively_but_never_below_two_doors():
    tile = make_tile()
    tile[:, 1] = OCC
    tile[:, 48] = OCC
    tile[3:10, 1] = 0
    tile[3:10, 48] = 0   # door starts 3..8 only: two doors fit at spacing 5, not at the requested 8
    res = build_map((2, 1), base_tile=tile)
    seam = res.report["seams"][0]
    assert seam["doors"] == [3, 8] and seam["n_doors"] == 2
    assert seam["relaxed"] is True and seam["spacing_used"] == 5 and seam["n_candidates"] == 6
    check_map(res, (2, 1))
    # asking for three doors cannot be honoured at any spacing: two are placed and the shortfall is reported
    res3 = build_map((2, 1), MapConfig(doors_vertical_seam=3), base_tile=tile)
    s3 = res3.report["seams"][0]
    assert s3["n_doors"] == 2 and s3["n_requested"] == 3 and s3["relaxed"] is True
    assert verify_map(res3.gt_map, (2, 1), base_shape=tile.shape)["min_doors_per_seam"] >= 2


def tile_with_side_openings(rows):
    """30x50 tile whose columns 1 and 48 (the vertical door ends) are wall except at ``rows``."""
    tile = make_tile()
    tile[:, 1] = OCC
    tile[:, 48] = OCC
    for r in rows:
        tile[r, 1] = 0
        tile[r, 48] = 0
    return tile


def test_door_spacing_is_honoured_for_three_doors_of_width_three():
    cfg = MapConfig(doors_vertical_seam=3, doors_horizontal_seam=3, door_width=3, min_door_spacing=8, door_layout="random")
    for seed in range(6):
        res = build_map((3, 3), cfg, seed=seed)
        check_map(res, (3, 3), min_doors=3)
        for seam in res.report["seams"]:
            starts = seam["doors"]
            assert seam["n_doors"] == 3 and seam["door_width"] == 3
            assert not seam["relaxed"] and seam["spacing_used"] == 8
            assert all(b - a >= 8 for a, b in zip(starts, starts[1:])), (seed, seam)
            assert starts == sorted(starts)


def test_relaxed_spacing_never_drops_below_one_wall_lane_between_doors():
    for width in (1, 2, 3):
        tile = tile_with_side_openings(range(3, 3 + 2 * width + 1))   # room for exactly two doors, spacing width + 1
        res = build_map((2, 1), MapConfig(door_width=width), base_tile=tile)
        seam = res.report["seams"][0]
        a, b = seam["doors"]
        assert b - a >= width + 1 and seam["relaxed"] and seam["spacing_used"] == b - a == width + 1, (width, seam)
        assert verify_map(res.gt_map, (2, 1), base_shape=tile.shape)["doors_per_seam"] == [2]  # still two doors


def test_door_spacing_boundary_is_inclusive():
    # two candidate door starts exactly min_door_spacing (8) apart must be accepted without relaxing the spacing
    tile = tile_with_side_openings([4, 5, 12, 13])
    seam = build_map((2, 1), base_tile=tile).report["seams"][0]
    assert seam["doors"] == [4, 12] and seam["n_candidates"] == 2
    assert seam["spacing_used"] == 8 and seam["relaxed"] is False
    # with three candidates the random pick must be able to choose a pair at distance exactly 8 as well
    tile = tile_with_side_openings([4, 5, 12, 13, 20, 21])
    distances = set()
    for seed in range(20):
        seam = build_map((2, 1), base_tile=tile, seed=seed).report["seams"][0]
        a, b = seam["doors"]
        assert b - a >= 8 and seam["spacing_used"] == 8 and not seam["relaxed"]
        distances.add(b - a)
    assert distances == {8, 16}
    # three doors 8 apart fit only as the tightest packing (3, 11, 19): random picks rarely find it, the deterministic
    # fallback must, and it must count a distance of exactly 8 as enough
    tile = tile_with_side_openings(range(3, 21))
    res = build_map((2, 1), MapConfig(doors_vertical_seam=3), base_tile=tile)
    seam = res.report["seams"][0]
    assert seam["doors"] == [3, 11, 19] and seam["spacing_used"] == 8 and seam["relaxed"] is False
    check_map(res, (2, 1), min_doors=3)


def test_report_min_and_max_doors_per_seam_on_uneven_seams():
    # vertical seams can only host two doors (rows 3..7 are the only open ones), horizontal seams host the requested three
    tile = tile_with_side_openings(range(3, 8))
    res = build_map((2, 2), MapConfig(doors_vertical_seam=3, doors_horizontal_seam=3), base_tile=tile)
    assert res.report["doors_per_seam"] == [2, 2, 3, 3]
    assert res.report["min_doors_per_seam"] == 2 and res.report["max_doors_per_seam"] == 3
    assert [s["relaxed"] for s in res.report["seams"]] == [True, True, False, False]
    v = verify_map(res.gt_map, (2, 2), base_shape=tile.shape)
    assert v["doors_per_seam"] == [2, 2, 3, 3] and v["min_doors_per_seam"] == 2 and v["max_doors_per_seam"] == 3
    check_map(res, (2, 2))


def test_invalid_base_tiles_are_rejected():
    tile = make_tile()
    tile[0, 5] = 0
    with pytest.raises(ValueError, match="outer wall"):
        build_map((2, 2), base_tile=tile)
    with pytest.raises(ValueError):
        build_map((2, 2), base_tile=np.full((30, 50), 3, dtype=np.int8))
    with pytest.raises(ValueError):
        build_map((2, 2), base_tile=np.zeros(10, dtype=np.int8))


# ----------------------------------------------------------------------------------------------------------------
# percolation / repair
# ----------------------------------------------------------------------------------------------------------------
def pocket_tile():
    tile = make_tile(20, 30)
    tile[5:10, 8:13] = OCC
    tile[6:9, 9:12] = 0      # a sealed 3x3 room in the middle of the tile
    return tile


def test_isolated_pocket_in_base_tile_gets_connected():
    tile = pocket_tile()
    assert py_labels(tile)[1] == 2
    res = build_map((1, 1), base_tile=tile)
    assert res.report["components_before_repair"] == 2 and res.report["components_after_repair"] == 1
    assert res.report["repair_carved_cells"] == 1 == int((tile != res.gt_map).sum())  # one wall cell suffices
    assert ring_ok(res.gt_map) and py_labels(res.gt_map)[1] == 1

    res = build_map((3, 2), base_tile=pocket_tile(), seed=3)
    assert res.report["components_before_repair"] == 7 and res.report["components_after_repair"] == 1
    assert res.report["repair_carved_cells"] == 6
    check_map(res, (3, 2), base=(20, 30))
    assert verify_map(res.gt_map, (3, 2), base_shape=(20, 30))["components"] == 1


def test_repair_can_be_switched_off_and_is_then_reported():
    res = build_map((3, 2), MapConfig(ensure_single_component=False), base_tile=pocket_tile())
    assert res.report["components_before_repair"] == res.report["components_after_repair"] == 7
    assert res.report["repair_carved_cells"] == 0
    assert verify_map(res.gt_map, (3, 2), base_shape=(20, 30))["components"] == 7
    assert not verify_map(res.gt_map, (3, 2), base_shape=(20, 30))["connected"]


def test_ensure_single_component_is_idempotent_on_a_connected_map():
    res = build_map((3, 3), seed=1)
    snapshot = res.gt_map.copy()
    stats = ensure_single_component(res.gt_map)
    assert stats == {"components_before": 1, "components_after": 1, "carved_cells": 0}
    assert np.array_equal(res.gt_map, snapshot)


def test_connected_components_labels():
    g = np.array([[-1, -1, -1, -1, -1, -1],
                  [-1, 0, 0, -1, 0, -1],
                  [-1, 0, -1, -1, 0, -1],
                  [-1, -1, -1, 0, 0, -1],
                  [-1, -1, -1, -1, -1, -1]], dtype=np.int8)
    labels, n = connected_components(g)
    assert n == 2 and labels.dtype == np.int32
    assert labels[1, 1] == labels[1, 2] == labels[2, 1] == 1
    assert labels[1, 4] == labels[2, 4] == labels[3, 4] == labels[3, 3] == 2
    assert (labels[g == OCC] == 0).all()
    assert connected_components(np.full((4, 4), -1, dtype=np.int8))[1] == 0
    assert connected_components(np.zeros((4, 5), dtype=np.int8))[1] == 1


def test_ensure_single_component_carves_the_shortest_wall_path():
    g = make_tile(9, 20)
    g[1:8, 6:9] = OCC          # three-thick wall splitting the room into left and right
    assert py_labels(g)[1] == 2
    stats = ensure_single_component(g)
    assert stats["carved_cells"] == 3 and stats["components_before"] == 2 and stats["components_after"] == 1
    assert py_labels(g)[1] == 1 and ring_ok(g)


def test_ensure_single_component_property_random_grids():
    rng = np.random.default_rng(2024)
    two_component_cases = 0
    for _ in range(400):
        h, w = int(rng.integers(6, 15)), int(rng.integers(6, 15))
        g = make_tile(h, w)
        g[1:-1, 1:-1][rng.random((h - 2, w - 2)) < rng.uniform(0.25, 0.6)] = OCC
        labels, n = py_labels(g)
        orig = g.copy()
        expected_min = None
        if n == 2:
            expected_min = ref_min_wall_cells(g, 1, 2, labels)
            two_component_cases += 1
        stats = ensure_single_component(g, protect_outer=True)
        assert stats["components_before"] == n and stats["components_after"] == (1 if n else 0)
        assert py_labels(g)[1] == (1 if n else 0)
        assert ring_ok(g)
        assert ((g != OCC) >= (orig != OCC)).all()               # only wall -> free
        assert stats["carved_cells"] == int(((g != OCC) & (orig == OCC)).sum())
        assert stats["carved_cells"] <= max(0, n - 1) * (h + w)
        if expected_min is not None:
            assert stats["carved_cells"] == expected_min          # shortest path for the two-component case
    assert two_component_cases >= 20


def test_ensure_single_component_protect_outer_flag_and_guards():
    g = np.zeros((2, 6), dtype=np.int8)
    g[:, 3] = OCC                       # every cell is on the outer ring: nothing may be carved
    with pytest.raises(ValueError, match="no carvable"):
        ensure_single_component(g.copy(), protect_outer=True)
    h = g.copy()
    stats = ensure_single_component(h, protect_outer=False)
    assert stats["carved_cells"] == 1 and py_labels(h)[1] == 1
    # a shortcut through the ring exists (1 cell) but is off limits by default (3 interior cells)
    r = np.full((5, 8), OCC, dtype=np.int8)
    r[0, 2] = 0
    r[0, 4] = 0
    protected, free_ring = r.copy(), r.copy()
    assert ensure_single_component(protected)["carved_cells"] == 3
    assert protected[0, 3] == OCC and (protected[0] == r[0]).all() and py_labels(protected)[1] == 1
    assert ensure_single_component(free_ring, protect_outer=False)["carved_cells"] == 1
    assert free_ring[0, 3] == 0
    with pytest.raises(TypeError):
        ensure_single_component(np.zeros((5, 5), dtype=np.int64))
    with pytest.raises(ValueError):
        ensure_single_component(np.zeros(5, dtype=np.int8))


def test_random_base_tiles_either_raise_cleanly_or_satisfy_every_invariant():
    rng = np.random.default_rng(99)
    built = raised = 0
    for k in range(60):
        h, w = 14, 20
        tile = make_tile(h, w)
        tile[1:-1, 1:-1][rng.random((h - 2, w - 2)) < 0.25] = OCC
        tiles = (3, 2)
        try:
            res = build_map(tiles, base_tile=tile, seed=k)
        except ValueError as exc:
            assert "cannot host" in str(exc)
            raised += 1
            continue
        built += 1
        check_map(res, tiles, base=(h, w))
        assert verify_map(res.gt_map, tiles, base_shape=(h, w))["connected"]
        assert res.report["components_after_repair"] == 1
    assert built >= 30, (built, raised)


# ----------------------------------------------------------------------------------------------------------------
# verify_map
# ----------------------------------------------------------------------------------------------------------------
def test_verify_map_detects_closed_doors_ring_holes_and_shape_mismatch():
    res = build_map((3, 2), seed=1)
    good = verify_map(res.gt_map, (3, 2))
    assert good["seam_count"] == 2 * 2 + 1 * 3 and good["seams_ok"] and good["outer_wall_ok"]
    assert good["doors_per_seam"] == res.report["doors_per_seam"]

    closed = res.gt_map.copy()
    seam = res.report["seams"][0]
    line0 = seam["wall_line"]
    closed[seam["doors"][0]:seam["doors"][0] + 2, line0] = OCC
    v = verify_map(closed, (3, 2))
    assert v["min_doors_per_seam"] == 1 and v["doors_per_seam"][0] == 1 and not v["seams_ok"]

    holed = res.gt_map.copy()
    holed[0, 7] = 0
    assert not verify_map(holed, (3, 2))["outer_wall_ok"]
    holed = res.gt_map.copy()
    holed[10, -1] = 0
    assert not verify_map(holed, (3, 2))["outer_wall_ok"]

    split = res.gt_map.copy()
    split[:, 49] = OCC   # whole first vertical seam wall closed: tiles 0 and 1 of both rows lose their link
    assert verify_map(split, (3, 2))["components"] == 2
    assert verify_map(split, (3, 2))["min_doors_per_seam"] == 0

    with pytest.raises(ValueError):
        verify_map(res.gt_map, (2, 2))
    with pytest.raises(ValueError):
        verify_map(res.gt_map[:, :-1], (3, 2))


def close_door(grid, seam, start):
    """Wall up one door of ``seam`` in place."""
    line0 = seam["wall_line"]
    w = seam["door_width"]
    if seam["orientation"] == "vertical":
        grid[start:start + w, line0] = OCC
    else:
        grid[line0, start:start + w] = OCC


@pytest.mark.parametrize("end", ["west", "east", "north", "south"])
def test_verify_map_counts_a_door_only_when_both_ends_are_free(end):
    tiles = (2, 2)
    res = build_map(tiles, seed=0)
    orientation = "vertical" if end in ("west", "east") else "horizontal"
    k = next(idx for idx, s in enumerate(res.report["seams"]) if s["orientation"] == orientation)
    seam = res.report["seams"][k]
    line0, door = seam["wall_line"], seam["doors"][0]
    expected = res.report["doors_per_seam"]
    assert verify_map(res.gt_map, tiles)["doors_per_seam"] == expected

    def end_cell(lane):
        return {"west": (door + lane, line0 - 1), "east": (door + lane, line0 + 1),
                "north": (line0 - 1, door + lane), "south": (line0 + 1, door + lane)}[end]

    one_lane = res.gt_map.copy()
    one_lane[end_cell(0)] = OCC     # a door of width 2 with one blocked end lane is still a door one lane wide
    assert verify_map(one_lane, tiles)["doors_per_seam"] == expected
    both_lanes = res.gt_map.copy()
    both_lanes[end_cell(0)] = both_lanes[end_cell(1)] = OCC      # nothing passes through the wall any more
    assert (both_lanes[end_cell(0)], both_lanes[end_cell(1)]) == (OCC, OCC)
    got = verify_map(both_lanes, tiles)["doors_per_seam"]
    assert got == [n - (1 if idx == k else 0) for idx, n in enumerate(expected)]


@pytest.mark.parametrize("tiles", [(2, 3), (3, 2), (3, 3)])
def test_verify_map_doors_per_seam_follows_the_build_order_on_uneven_seams(tiles):
    res = build_map(tiles, MapConfig(doors_vertical_seam=3, doors_horizontal_seam=3), seed=5)
    assert res.report["doors_per_seam"] == [3] * res.report["seam_count"]
    grid = res.gt_map.copy()
    expected = []
    for k, seam in enumerate(res.report["seams"]):
        for start in seam["doors"][:k % 3]:              # seam k loses k % 3 doors: 3, 2, 1, 3, 2, 1, ...
            close_door(grid, seam, start)
        expected.append(seam["n_doors"] - k % 3)
    v = verify_map(grid, tiles)
    assert v["doors_per_seam"] == expected and v["seam_count"] == len(expected)
    assert v["min_doors_per_seam"] == 1 and v["max_doors_per_seam"] == 3     # not swapped, not equal
    assert v["seams_ok"] is False


def test_verify_map_rejects_a_transposed_tile_layout_of_equal_size():
    res = build_map((3, 2), seed=1)                  # 59 x 148 cells
    assert res.gt_map.shape == (59, 148)
    assert verify_map(res.gt_map, (3, 2))["connected"]
    with pytest.raises(ValueError, match="does not match"):
        verify_map(res.gt_map, (2, 3))
    with pytest.raises(ValueError, match="does not match"):
        verify_map(res.gt_map.T, (3, 2))
    with pytest.raises(ValueError):
        verify_map(res.gt_map.reshape(148, 59), (3, 2))   # the same cell count in the transposed layout


def test_ensure_single_component_works_in_place_and_returns_statistics_only():
    g = pocket_tile()
    stats = ensure_single_component(g)
    assert isinstance(stats, dict) and stats is not g
    assert stats["carved_cells"] == 1 == int((g != pocket_tile()).sum())      # the argument itself was carved
    ro = pocket_tile()
    ro.setflags(write=False)
    with pytest.raises(ValueError, match="writeable"):
        ensure_single_component(ro)
    assert np.array_equal(ro, pocket_tile())


def test_verify_map_single_tile_has_no_seams():
    v = verify_map(build_base_tile(), (1, 1))
    assert v["seam_count"] == 0 and v["components"] == 1 and v["outer_wall_ok"]
    assert v["min_doors_per_seam"] is None and v["max_doors_per_seam"] is None and v["doors_per_seam"] == []
    assert verify_map(build_map((1, 1), base_tile=pocket_tile()).gt_map, (1, 1), base_shape=(20, 30))["components"] == 1


def test_verify_map_of_disconnected_full_tiling_reports_components():
    full = replicate(build_base_tile(), (2, 2))   # no doors: four separate rooms
    v = verify_map(full, (2, 2))
    assert v["components"] == 4 and v["seams_ok"] is False and v["min_doors_per_seam"] == 0


# ----------------------------------------------------------------------------------------------------------------
# performance
# ----------------------------------------------------------------------------------------------------------------
def test_timing_sanity_after_warmup():
    res = build_map((5, 5))                     # warm-up: loads / compiles the Numba kernels
    verify_map(res.gt_map, (5, 5))
    build_times, verify_times = [], []
    for s in range(15):
        t0 = time.perf_counter()
        res = build_map((5, 5), seed=s)
        build_times.append(time.perf_counter() - t0)
        t0 = time.perf_counter()
        verify_map(res.gt_map, (5, 5))
        verify_times.append(time.perf_counter() - t0)
    assert float(np.median(build_times)) < 0.1, build_times
    assert float(np.median(verify_times)) < 0.1, verify_times
    t0 = time.perf_counter()
    ensure_single_component(build_map((3, 3), MapConfig(ensure_single_component=False), base_tile=pocket_tile()).gt_map)
    assert time.perf_counter() - t0 < 0.5
