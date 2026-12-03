"""Ground-truth maps: the legacy 50x30 base tile, tiling into large maps, seam doors and 4-connectivity repair.

Conventions (same as ``env.py``): ``gt_map[y, x]`` is ``int8`` with ``OCCUPIED = -1`` and free ``= 0``. Tile grids are
given as ``tiles = (tiles_x, tiles_y)``, so ``tiles=(5, 5)`` gives a ``(146, 246)`` array (see below).

Neighbouring tiles **share** their border wall: the one-cell outer wall of a tile is the seam wall to the next tile, so
every wall of the map (outer ring, seams and the room walls inside a tile) is exactly one cell thick and no wall is
doubled. Tile origins are ``bw - 1`` columns and ``bh - 1`` rows apart, so ``tiles=(tx, ty)`` gives a map of
``ty * (bh - 1) + 1`` rows and ``tx * (bw - 1) + 1`` columns (:func:`tiled_shape`; 5x5 tiles of 50x30 give 246x146).

A seam is one wall line: the column ``k * (bw - 1)`` between horizontally neighbouring tiles (a *vertical* wall) and the
row ``k * (bh - 1)`` between vertically neighbouring ones (a *horizontal* wall). A *door* is a ``door_width``-wide gap in
that single wall line; the cells on both sides of it (the door ends) are free. Every vertical wall gets
``doors_vertical_seam`` doors (default 2) and every horizontal wall ``doors_horizontal_seam`` doors (default 3). The
outermost ring of the whole map is never modified.

With ``door_layout="even"`` (the default) the doors of a seam split its usable length into equal wall stretches (the two
doors of a 28-cell vertical wall sit at offsets 9 and 19, the three doors of a 48-cell horizontal wall at 11, 24 and 37),
and every vertical wall, like every horizontal wall, has the same layout: nothing is drawn at random. ``"random"`` keeps
the seeded random placement with ``min_door_spacing``; it is also the fallback of ``"even"`` when a custom base tile
blocks one of the even positions.

Distances between doors are measured along the seam between door start offsets. The floor is ``door_width + 1`` so two
doors always stay separated by at least one wall lane and remain two doors when counted on the finished map.
"""
from __future__ import annotations

import operator
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from numba import njit

OCCUPIED = -1
FREE = 0
BASE_HEIGHT = 30
BASE_WIDTH = 50

_MIN_DOORS = 2
_RANDOM_ATTEMPTS = 24
_AXIS_CODE = {"vertical": 1, "horizontal": 2}
_FLIP_STREAM = 0xF11B


def _as_int(name: str, value: object) -> int:
    """Strict integer argument: ints and numpy integers pass; bools, floats (even 2.0) and strings are rejected instead
    of being silently truncated or parsed."""
    if isinstance(value, (bool, np.bool_)):
        raise ValueError(f"{name} must be an integer (got {value!r})")
    try:
        return operator.index(value)
    except TypeError:
        raise ValueError(f"{name} must be an integer (got {value!r})") from None


@dataclass
class MapConfig:
    """Tiling options. ``seed`` (optional) overrides the ``seed`` argument of :func:`build_map` so a map can be pinned
    independently of ``env.reset(seed=...)``.

    The fields stay assignable; :func:`build_map` calls :meth:`validate` again, so an invalid value set after
    construction is rejected there rather than silently breaking the at-least-two-doors-per-seam guarantee."""

    doors_vertical_seam: int = 2     # doors in every vertical wall (between left/right neighbours, 28 usable lanes)
    doors_horizontal_seam: int = 3   # doors in every horizontal wall (between upper/lower neighbours, 48 usable lanes)
    door_width: int = 2
    min_door_spacing: int = 8
    tile_transform: str = "none"
    ensure_single_component: bool = True
    seed: Optional[int] = None
    door_layout: str = "even"        # "even": equal spacing, same on every seam | "random": seeded random positions

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        """Raise ``ValueError`` unless every field is valid."""
        for name in ("doors_vertical_seam", "doors_horizontal_seam"):
            value = _as_int(name, getattr(self, name))
            if value < _MIN_DOORS:
                raise ValueError(f"{name} must be >= {_MIN_DOORS} (got {value})")
        if _as_int("door_width", self.door_width) < 1:
            raise ValueError(f"door_width must be >= 1 (got {self.door_width})")
        if _as_int("min_door_spacing", self.min_door_spacing) < 1:
            raise ValueError(f"min_door_spacing must be >= 1 (got {self.min_door_spacing})")
        if not isinstance(self.tile_transform, str) or self.tile_transform not in ("none", "flip"):
            raise ValueError(f"tile_transform must be 'none' or 'flip' (got {self.tile_transform!r})")
        if not isinstance(self.ensure_single_component, (bool, np.bool_)):
            raise ValueError(f"ensure_single_component must be a bool (got {self.ensure_single_component!r})")
        if self.seed is not None and _as_int("seed", self.seed) < 0:
            raise ValueError(f"seed must be >= 0 (got {self.seed})")
        if not isinstance(self.door_layout, str) or self.door_layout not in ("even", "random"):
            raise ValueError(f"door_layout must be 'even' or 'random' (got {self.door_layout!r})")


@dataclass
class MapBuildResult:
    """``gt_map`` is ``int8[H, W]``; ``report`` documents the build (seams, doors, components, carved cells)."""

    gt_map: np.ndarray
    report: dict = field(default_factory=dict)


# ----------------------------------------------------------------------------------------------------------------
# Base tile
# ----------------------------------------------------------------------------------------------------------------
def build_base_tile() -> np.ndarray:
    """The 30x50 obstacle layout of the legacy ``MultiAgentExplorationEnv._build_obstacles`` (a fresh array)."""
    g = np.zeros((BASE_HEIGHT, BASE_WIDTH), dtype=np.int8)
    g[0, :] = OCCUPIED
    g[-1, :] = OCCUPIED
    g[:, 0] = OCCUPIED
    g[:, -1] = OCCUPIED

    g[6, 10:16] = OCCUPIED
    g[6:10, 10] = OCCUPIED
    g[12:17, 10] = OCCUPIED
    g[14, 11:16] = OCCUPIED
    g[19:24, 10] = OCCUPIED
    g[23, 11:16] = OCCUPIED

    g[6, 18:31] = OCCUPIED
    g[6:10, 24] = OCCUPIED
    g[12:17, 24] = OCCUPIED
    g[14, 18:31] = OCCUPIED
    g[19:24, 24] = OCCUPIED
    g[23, 18:31] = OCCUPIED

    g[6, 33:39] = OCCUPIED
    g[6:10, 38] = OCCUPIED
    g[12:17, 38] = OCCUPIED
    g[14, 33:38] = OCCUPIED
    g[19:24, 38] = OCCUPIED
    g[23, 33:39] = OCCUPIED
    return g


# ----------------------------------------------------------------------------------------------------------------
# Connectivity kernels (single-threaded on purpose: results are identical for any thread count)
# ----------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _label_free(free, labels):
    """4-connected labelling of ``free[H, W]`` into ``labels`` (0 = blocked, 1..n in raster order of first cell)."""
    h, w = free.shape
    labels[:, :] = 0
    stack = np.empty(h * w, dtype=np.int32)
    n = 0
    for y0 in range(h):
        for x0 in range(w):
            if not free[y0, x0] or labels[y0, x0] != 0:
                continue
            n += 1
            labels[y0, x0] = n
            stack[0] = y0 * w + x0
            sp = 1
            while sp > 0:
                sp -= 1
                cur = stack[sp]
                cy = cur // w
                cx = cur - cy * w
                if cy > 0 and free[cy - 1, cx] and labels[cy - 1, cx] == 0:
                    labels[cy - 1, cx] = n
                    stack[sp] = (cy - 1) * w + cx
                    sp += 1
                if cy < h - 1 and free[cy + 1, cx] and labels[cy + 1, cx] == 0:
                    labels[cy + 1, cx] = n
                    stack[sp] = (cy + 1) * w + cx
                    sp += 1
                if cx > 0 and free[cy, cx - 1] and labels[cy, cx - 1] == 0:
                    labels[cy, cx - 1] = n
                    stack[sp] = cy * w + cx - 1
                    sp += 1
                if cx < w - 1 and free[cy, cx + 1] and labels[cy, cx + 1] == 0:
                    labels[cy, cx + 1] = n
                    stack[sp] = cy * w + cx + 1
                    sp += 1
    return n


@njit(cache=True)
def _carvable(y, x, h, w, protect_outer):
    if protect_outer:
        return y > 0 and y < h - 1 and x > 0 and x < w - 1
    return True


@njit(cache=True)
def _repair_grid(grid, protect_outer):
    """Join stray free components in place. Returns ``(components_before, components_after, carved, status)``.

    The smallest component is joined first, through the fewest wall cells that reach any other component (multi-source
    BFS over wall cells, ties broken by scan order). ``status`` is -1 when a component cannot be reached."""
    h, w = grid.shape
    free = np.empty((h, w), dtype=np.bool_)
    for y in range(h):
        for x in range(w):
            free[y, x] = grid[y, x] != -1
    labels = np.zeros((h, w), dtype=np.int32)
    n = _label_free(free, labels)
    n_before = n
    carved = 0
    queue = np.empty(h * w, dtype=np.int32)
    parent = np.empty(h * w, dtype=np.int32)
    seen = np.zeros(h * w, dtype=np.uint8)
    while n > 1:
        sizes = np.zeros(n + 1, dtype=np.int64)
        for y in range(h):
            for x in range(w):
                sizes[labels[y, x]] += 1
        src = 1
        for lab in range(2, n + 1):
            if sizes[lab] < sizes[src]:
                src = lab

        seen[:] = 0
        qh = 0
        qt = 0
        for y in range(h):
            for x in range(w):
                if labels[y, x] != src:
                    continue
                for k in range(4):
                    ny = y + (-1 if k == 0 else (1 if k == 1 else 0))
                    nx = x + (-1 if k == 2 else (1 if k == 3 else 0))
                    if ny < 0 or ny >= h or nx < 0 or nx >= w:
                        continue
                    idx = ny * w + nx
                    if grid[ny, nx] == -1 and seen[idx] == 0 and _carvable(ny, nx, h, w, protect_outer):
                        seen[idx] = 1
                        parent[idx] = -1
                        queue[qt] = idx
                        qt += 1

        found = -1
        while qh < qt and found < 0:
            cur = queue[qh]
            qh += 1
            cy = cur // w
            cx = cur - cy * w
            for k in range(4):
                ny = cy + (-1 if k == 0 else (1 if k == 1 else 0))
                nx = cx + (-1 if k == 2 else (1 if k == 3 else 0))
                if ny < 0 or ny >= h or nx < 0 or nx >= w:
                    continue
                if grid[ny, nx] != -1 and labels[ny, nx] != src:
                    found = cur
                    break
            if found >= 0:
                break
            for k in range(4):
                ny = cy + (-1 if k == 0 else (1 if k == 1 else 0))
                nx = cx + (-1 if k == 2 else (1 if k == 3 else 0))
                if ny < 0 or ny >= h or nx < 0 or nx >= w:
                    continue
                idx = ny * w + nx
                if grid[ny, nx] == -1 and seen[idx] == 0 and _carvable(ny, nx, h, w, protect_outer):
                    seen[idx] = 1
                    parent[idx] = cur
                    queue[qt] = idx
                    qt += 1
        if found < 0:
            return n_before, n, carved, -1

        cur = found
        while cur != -1:
            cy = cur // w
            cx = cur - cy * w
            grid[cy, cx] = 0
            free[cy, cx] = True
            carved += 1
            cur = parent[cur]
        n = _label_free(free, labels)
    return n_before, n, carved, 0


def connected_components(grid: np.ndarray) -> Tuple[np.ndarray, int]:
    """4-connected components of the free cells (every cell that is not ``OCCUPIED``).

    Returns ``(labels, n)``: ``labels`` is ``int32[H, W]`` with 0 on occupied cells and 1..n on free ones, numbered in
    raster order of each component's first cell."""
    arr = np.asarray(grid)
    if arr.ndim != 2:
        raise ValueError(f"grid must be 2-D [H, W], got shape {arr.shape}")
    free = np.ascontiguousarray(arr != OCCUPIED)
    labels = np.zeros(arr.shape, dtype=np.int32)
    n = int(_label_free(free, labels))
    return labels, n


def ensure_single_component(grid: np.ndarray, protect_outer: bool = True) -> Dict[str, int]:
    """Carve wall cells (in place) until all free cells form one 4-connected component.

    The smallest stray component is joined first, through the shortest wall path to any other component. With
    ``protect_outer`` the outermost ring of ``grid`` is never modified. ``grid`` must be a writeable ``int8`` array
    (``-1`` = occupied). The grid is modified in place and NOT returned: the result is the statistics dict
    ``{"components_before", "components_after", "carved_cells"}``. Raises ``ValueError`` when a component cannot be
    joined (only possible when there is no carvable interior, e.g. fewer than 3 rows or columns).

    Cost is O(components x H x W): every join re-labels the grid. That is negligible for the tiled maps (the default tile
    needs no repair at all) but a tile that shatters into hundreds of islands is slow (about 0.6 s for 1200 islands on a
    150x250 map). Joining smallest-first is a greedy heuristic: each single join is a shortest wall path, the total
    number of carved cells is not proven minimal."""
    if not isinstance(grid, np.ndarray) or grid.ndim != 2:
        raise ValueError("grid must be a 2-D numpy array [H, W]")
    if grid.dtype != np.int8:
        raise TypeError(f"grid must be int8 (got {grid.dtype}); the repair works in place")
    if not grid.flags.writeable:
        raise ValueError("grid must be writeable; the repair carves it in place")
    before, after, carved, status = _repair_grid(grid, bool(protect_outer))
    if status < 0:
        raise ValueError(
            f"cannot connect the {after} free components of the {grid.shape[0]}x{grid.shape[1]} grid "
            f"(protect_outer={bool(protect_outer)}): no carvable wall path"
        )
    return {"components_before": int(before), "components_after": int(after), "carved_cells": int(carved)}


# ----------------------------------------------------------------------------------------------------------------
# Tiling and stitching
# ----------------------------------------------------------------------------------------------------------------
def _check_tiles(tiles: Sequence[int]) -> Tuple[int, int]:
    try:
        pair = tuple(tiles)
    except TypeError:
        raise ValueError(f"tiles must be (tiles_x, tiles_y), got {tiles!r}") from None
    if len(pair) != 2 or isinstance(tiles, (str, bytes)):
        raise ValueError(f"tiles must be (tiles_x, tiles_y), got {tiles!r}")
    tx, ty = (_as_int("tiles", v) for v in pair)
    if tx < 1 or ty < 1:
        raise ValueError(f"tiles must both be >= 1, got {(tx, ty)}")
    return tx, ty


def tiled_shape(tiles: Sequence[int], base_shape: Tuple[int, int] = (BASE_HEIGHT, BASE_WIDTH)) -> Tuple[int, int]:
    """``(height, width)`` of the map ``build_map(tiles)`` returns: neighbouring tiles share one border wall, so an axis of
    ``n`` tiles of ``b`` cells is ``n * (b - 1) + 1`` cells long (``(1, 1)`` tiles: the base tile itself)."""
    tx, ty = _check_tiles(tiles)
    try:
        shape_pair = tuple(base_shape)
    except TypeError:
        raise ValueError(f"base_shape must be (h, w), got {base_shape!r}") from None
    if len(shape_pair) != 2:
        raise ValueError(f"base_shape must be (h, w), got {base_shape!r}")
    bh, bw = (_as_int("base_shape", v) for v in shape_pair)
    if bh < 3 or bw < 3:
        raise ValueError(f"base_shape must be at least 3x3 (as for build_map), got {(bh, bw)}")
    return ty * (bh - 1) + 1, tx * (bw - 1) + 1


def _check_base_tile(base_tile: np.ndarray) -> np.ndarray:
    arr = np.asarray(base_tile)
    if arr.ndim != 2:
        raise ValueError(f"base_tile must be 2-D [H, W], got shape {arr.shape}")
    if arr.shape[0] < 3 or arr.shape[1] < 3:
        raise ValueError(f"base_tile must be at least 3x3, got {arr.shape}")
    if not np.isin(arr, (OCCUPIED, FREE)).all():
        raise ValueError("base_tile may only contain -1 (occupied) and 0 (free)")
    tile = np.ascontiguousarray(arr, dtype=np.int8)
    ring = np.concatenate([tile[0, :], tile[-1, :], tile[:, 0], tile[:, -1]])
    if not (ring == OCCUPIED).all():
        raise ValueError("base_tile must have a fully occupied outer wall (neighbouring tiles share it as their seam wall)")
    return tile


def _entropy(seed: int, *stream: int) -> List[int]:
    return [int(seed) % (1 << 64)] + [int(s) for s in stream]


def _max_packing(cands: List[int], spacing: int) -> int:
    """Largest number of sorted candidates with pairwise distance >= spacing (left-to-right greedy is optimal)."""
    count = 0
    last = None
    for v in cands:
        if last is None or v - last >= spacing:
            count += 1
            last = v
    return count


def _pick_doors(cands: List[int], n: int, spacing: int, rng: np.random.Generator) -> List[int]:
    """``n`` candidates with pairwise distance >= spacing: seeded random greedy, deterministic fallback."""
    for _ in range(_RANDOM_ATTEMPTS):
        chosen: List[int] = []
        for k in rng.permutation(len(cands)).tolist():
            v = cands[k]
            if all(abs(v - u) >= spacing for u in chosen):
                chosen.append(v)
                if len(chosen) == n:
                    return sorted(chosen)
    chosen = []
    for v in cands:
        if not chosen or v - chosen[-1] >= spacing:
            chosen.append(v)
            if len(chosen) == n:
                break
    return chosen


def _even_starts(span: int, n: int, width: int) -> Optional[List[int]]:
    """Door start offsets (along-seam index; lane 0 and the last lane are the corners) that split the usable lanes
    ``1 .. span - 2`` into ``n + 1`` wall stretches of equal length. When the wall cells do not divide evenly the extra
    cells go to the middle stretches first, so the layout stays symmetric. ``None`` when a stretch would be empty."""
    usable = span - 2
    wall = usable - n * width
    if n < 1 or wall < n + 1:
        return None
    base, extra = divmod(wall, n + 1)
    gaps = [base] * (n + 1)
    for k in sorted(range(n + 1), key=lambda k: (abs(k - n / 2), k))[:extra]:
        gaps[k] += 1
    starts: List[int] = []
    pos = 1
    for k in range(n):
        pos += gaps[k]
        starts.append(pos)
        pos += width
    return starts


def _door_candidates(ends_free: np.ndarray, width: int) -> List[int]:
    """Start offsets of ``width`` consecutive free lanes; the first and last lane (tile outer wall) are excluded."""
    lane = ends_free.copy()
    lane[0] = False
    lane[-1] = False
    csum = np.concatenate(([0], np.cumsum(lane, dtype=np.int64)))
    return np.flatnonzero(csum[width:] - csum[:-width] == width).tolist()


def _stitch_seam(out: np.ndarray, free: np.ndarray, orientation: str, line0: int, lo: int, hi: int, cfg: MapConfig,
                 rng: np.random.Generator, label: str) -> dict:
    """Cut doors through the single wall line ``line0`` over the along-seam range ``[lo, hi)``.

    A vertical seam is the column ``line0`` (left/right neighbours) and gets ``cfg.doors_vertical_seam`` doors; a
    horizontal seam is the row ``line0`` (upper/lower neighbours) and gets ``cfg.doors_horizontal_seam`` doors."""
    width = int(cfg.door_width)
    if orientation == "vertical":
        ends = free[lo:hi, line0 - 1] & free[lo:hi, line0 + 1]
    else:
        ends = free[line0 - 1, lo:hi] & free[line0 + 1, lo:hi]
    cands = _door_candidates(ends, width)

    floor = width + 1
    n_floor = _max_packing(cands, floor)
    if n_floor < _MIN_DOORS:
        raise ValueError(
            f"seam {label} ({orientation}, wall line {line0}) cannot host {_MIN_DOORS} doors of width "
            f"{width}: {len(cands)} usable position(s), at most {n_floor} door(s) fit with spacing {floor}"
        )
    n_target = int(cfg.doors_vertical_seam if orientation == "vertical" else cfg.doors_horizontal_seam)
    picks: Optional[List[int]] = None
    layout_used = "random"
    spacing = floor
    if cfg.door_layout == "even" and n_target <= n_floor:
        starts = _even_starts(hi - lo, n_target, width)
        if starts is not None and set(starts).issubset(cands):     # every even position must be a valid door
            picks, layout_used = starts, "even"
            spacing = min(b - a for a, b in zip(starts, starts[1:])) if n_target > 1 else floor
    if picks is None:
        n_doors = min(n_target, n_floor)
        start_spacing = max(int(cfg.min_door_spacing), floor)
        spacing = start_spacing
        while spacing > floor and _max_packing(cands, spacing) < n_doors:
            spacing -= 1
        picks = _pick_doors(cands, n_doors, spacing, rng)

    carved = 0
    for s in picks:
        if orientation == "vertical":
            region = out[lo + s:lo + s + width, line0]
        else:
            region = out[line0, lo + s:lo + s + width]
        carved += int((region == OCCUPIED).sum())
        region[:] = FREE
    return {
        "orientation": orientation,
        "wall_line": line0,
        "span": (lo, hi),
        "doors": [lo + s for s in picks],
        "door_width": width,
        "n_doors": len(picks),
        "n_requested": n_target,
        "n_candidates": len(cands),
        "carved_cells": carved,
        "spacing_used": int(spacing) if len(picks) > 1 else None,
        "relaxed": bool(layout_used == "random" and (spacing < int(cfg.min_door_spacing) or len(picks) < n_target)),
        "layout": layout_used,
    }


def build_map(tiles: Sequence[int] = (5, 5), config: Optional[MapConfig] = None, seed: int = 0,
              base_tile: Optional[np.ndarray] = None) -> MapBuildResult:
    """Tile ``base_tile`` (default :func:`build_base_tile`) ``tiles_x`` x ``tiles_y`` times with **shared** border walls,
    cut doors through every interior seam wall and make all free cells one 4-connected component.

    The map has :func:`tiled_shape` cells; every wall is one cell thick. ``tiles=(1, 1)`` returns the base tile itself
    for every config (a lone tile is never flipped). The result depends only on the arguments (``config.seed``, when
    set, replaces ``seed``); no global RNG state is used. ``tiles`` and ``seed`` must be integers. Raises
    ``ValueError`` when a seam cannot host two doors or the arguments (or ``config``, which is re-validated here) are
    invalid; nothing fails silently.

    ``report`` keys (pinned by the tests): ``tiles``, ``base_shape``, ``shape``, ``seed``, ``tile_transform``,
    ``flips`` (per tile ``(left_right, up_down)``, rows top to bottom), ``seams`` (one dict each, vertical seams row by
    row and then horizontal seams row by row; each has ``orientation``, ``wall_line``, ``span``, ``doors`` (start
    offsets), ``door_width``, ``n_doors``, ``n_requested``, ``layout`` ("even"/"random"), ``tiles`` ...), ``seam_count``,
    ``doors_per_seam``,
    ``min_doors_per_seam``, ``max_doors_per_seam``, ``components_before_repair``, ``components_after_repair``,
    ``door_carved_cells``, ``repair_carved_cells``, ``carved_cells``."""
    cfg = config if config is not None else MapConfig()
    cfg.validate()  # the fields are assignable, so re-check what __post_init__ checked
    tx, ty = _check_tiles(tiles)
    base = _check_base_tile(build_base_tile() if base_tile is None else base_tile)
    seed_used = _as_int("seed", cfg.seed if cfg.seed is not None else seed)
    if seed_used < 0:
        raise ValueError(f"seed must be >= 0 (got {seed_used})")
    bh, bw = base.shape
    sh, sw = bh - 1, bw - 1  # tile origins are one cell closer than the tile size: the border wall is shared
    height, width = tiled_shape((tx, ty), (bh, bw))

    flips = np.zeros((ty, tx, 2), dtype=bool)
    if cfg.tile_transform == "flip":
        flips = np.random.default_rng(_entropy(seed_used, _FLIP_STREAM)).integers(0, 2, size=(ty, tx, 2)).astype(bool)
        if tx * ty == 1:
            flips[:] = False  # spec rule 0: a single tile is build_base_tile() itself
    out = np.empty((height, width), dtype=np.int8)
    for j in range(ty):
        for i in range(tx):
            tile = base
            if flips[j, i, 0]:
                tile = tile[:, ::-1]
            if flips[j, i, 1]:
                tile = tile[::-1, :]
            # neighbouring tiles overwrite the same border cells; both are OCCUPIED (checked in _check_base_tile)
            out[j * sh:j * sh + bh, i * sw:i * sw + bw] = tile

    free = out != OCCUPIED  # door ends are never touched by other doors, so this snapshot stays valid
    seams: List[dict] = []
    for j in range(ty):
        for i in range(1, tx):
            rng = np.random.default_rng(_entropy(seed_used, _AXIS_CODE["vertical"], i, j))
            seam = _stitch_seam(out, free, "vertical", i * sw, j * sh, j * sh + bh, cfg, rng,
                                f"tiles (x={i - 1},y={j}) | (x={i},y={j})")
            seam["tiles"] = ((i - 1, j), (i, j))
            seams.append(seam)
    for j in range(1, ty):
        for i in range(tx):
            rng = np.random.default_rng(_entropy(seed_used, _AXIS_CODE["horizontal"], i, j))
            seam = _stitch_seam(out, free, "horizontal", j * sh, i * sw, i * sw + bw, cfg, rng,
                                f"tiles (x={i},y={j - 1}) / (x={i},y={j})")
            seam["tiles"] = ((i, j - 1), (i, j))
            seams.append(seam)

    door_carved = sum(s["carved_cells"] for s in seams)
    if cfg.ensure_single_component:
        stats = ensure_single_component(out, protect_outer=True)
        comps_before, comps_after, repair_carved = (stats["components_before"], stats["components_after"],
                                                    stats["carved_cells"])
    else:
        comps_before = comps_after = connected_components(out)[1]
        repair_carved = 0

    counts = [s["n_doors"] for s in seams]
    report = {
        "tiles": (tx, ty),
        "base_shape": (bh, bw),
        "shape": (height, width),
        "seed": seed_used,
        "tile_transform": cfg.tile_transform,
        "flips": [[(bool(flips[j, i, 0]), bool(flips[j, i, 1])) for i in range(tx)] for j in range(ty)],
        "seams": seams,
        "seam_count": len(seams),
        "doors_per_seam": counts,
        "min_doors_per_seam": min(counts) if counts else None,
        "max_doors_per_seam": max(counts) if counts else None,
        "components_before_repair": int(comps_before),
        "components_after_repair": int(comps_after),
        "door_carved_cells": door_carved,
        "repair_carved_cells": int(repair_carved),
        "carved_cells": door_carved + int(repair_carved),
    }
    return MapBuildResult(gt_map=out, report=report)


def door_mask(report: dict) -> np.ndarray:
    """Boolean ``[H, W]`` mask of every wall cell a seam door was cut through, from a build report."""
    height, width = report["shape"]
    mask = np.zeros((height, width), dtype=bool)
    for seam in report["seams"]:
        line = seam["wall_line"]
        for start in seam["doors"]:
            if seam["orientation"] == "vertical":
                mask[start:start + seam["door_width"], line] = True
            else:
                mask[line, start:start + seam["door_width"]] = True
    return mask


def _count_runs(passable: np.ndarray) -> np.ndarray:
    """Number of maximal True runs in every row of ``passable[S, L]``."""
    return passable[:, 0].astype(np.int64) + (passable[:, 1:] & ~passable[:, :-1]).sum(axis=1)


def verify_map(gt_map: np.ndarray, tiles: Sequence[int], base_shape: Tuple[int, int] = (BASE_HEIGHT, BASE_WIDTH)) -> dict:
    """Check a tiled map (``tiles = (tiles_x, tiles_y)`` tiles of ``base_shape = (h, w)`` with shared border walls).

    A door is a maximal run of along-seam positions where the three cells across the seam (end, wall, end) are all
    free; the two corner lanes of a seam (where walls meet) are never doors. Returns ``components`` (4-connected free
    components), ``outer_wall_ok`` (outermost ring fully occupied), ``seam_count``, ``doors_per_seam`` (vertical seams
    first, row by row, then horizontal seams), ``doors_vertical`` / ``doors_horizontal`` (the same counts split by
    wall direction), ``min_doors_per_seam`` / ``max_doors_per_seam`` (``None`` when there is no seam), and the derived
    flags ``seams_ok`` (every seam has >= 2 doors) and ``connected`` (exactly one component). Raises ``ValueError``
    when the arguments are malformed, ``base_shape`` is below 3x3 or ``gt_map`` does not have exactly the shape given
    by :func:`tiled_shape` (a transposed layout of the same size is rejected too)."""
    tx, ty = _check_tiles(tiles)
    expected = tiled_shape((tx, ty), base_shape)
    bh, bw = (int(v) for v in base_shape)
    sh, sw = bh - 1, bw - 1
    grid = np.asarray(gt_map)
    if grid.shape != expected:
        raise ValueError(f"gt_map shape {grid.shape} does not match {tx}x{ty} tiles of {bh}x{bw} = {expected}")
    free = grid != OCCUPIED
    components = connected_components(grid)[1]
    outer_ok = bool(
        not free[0, :].any() and not free[-1, :].any() and not free[:, 0].any() and not free[:, -1].any()
    )

    vertical: List[int] = []
    for j in range(ty):  # build order: vertical seams row by row ...
        rows = slice(j * sh + 1, j * sh + bh - 1)  # without the two corner lanes
        for i in range(1, tx):
            c = i * sw
            passable = free[rows, c - 1] & free[rows, c] & free[rows, c + 1]
            vertical.append(int(_count_runs(passable[None, :])[0]))
    horizontal: List[int] = []
    for j in range(1, ty):  # ... then horizontal seams row by row
        r = j * sh
        for i in range(tx):
            cols = slice(i * sw + 1, i * sw + bw - 1)
            passable = free[r - 1, cols] & free[r, cols] & free[r + 1, cols]
            horizontal.append(int(_count_runs(passable[None, :])[0]))
    ordered = vertical + horizontal
    return {
        "components": int(components),
        "outer_wall_ok": outer_ok,
        "seam_count": len(ordered),
        "doors_per_seam": ordered,
        "doors_vertical": vertical,
        "doors_horizontal": horizontal,
        "min_doors_per_seam": min(ordered) if ordered else None,
        "max_doors_per_seam": max(ordered) if ordered else None,
        "seams_ok": bool(all(c >= _MIN_DOORS for c in ordered)),
        "connected": bool(components == 1),
    }
