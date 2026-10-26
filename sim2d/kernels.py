"""Numba kernels of the large-scale exploration env: information gain, move resolution, batch lidar, penalties, the
observations (full map and local crop) and the local-mode action masks.

They replace the per-agent Python loops of the legacy ``env.py`` (docs/large_scale/SPEC_LARGE_SCALE_ENV.md sections 4, 5, 6 and 8) and reproduce them
exactly where a legacy oracle exists. Conventions follow ``env.py``: int8 maps indexed ``[y, x]``, ``UNKNOWN = 0``,
``FREE = 1``, ``OCCUPIED = -1``; the ground truth map holds ``OCCUPIED`` (-1) and 0 elsewhere; positions are ``(x, y)``.

Every kernel is deterministic and independent of the Numba thread count: parallel loops give each task its own scratch
arrays and its own output slice, and nothing is reduced across tasks.
"""
from __future__ import annotations

from typing import Tuple

import numpy as np
from numba import njit, prange

UNKNOWN = 0
FREE = 1
OCCUPIED = -1

# resolve_moves reason codes
REASON_NONE = 0  # accepted, or not a move
REASON_WALL = 1  # proposal outside the map or on an OCCUPIED ground-truth cell
REASON_CONTESTED = 2  # another agent proposes the same target cell
REASON_SWAP = 3  # head-on swap with another agent
REASON_BLOCKED = 4  # target cell holds an agent that stays (or is immobile)
REASON_DYNAMIC = 5  # target cell is a dynamic obstacle (planning overlay)

# bit flags used inside resolve_moves before the reason is picked by priority
_F_WALL = 1
_F_CONTESTED = 2
_F_SWAP = 4
_F_BLOCKED = 8
_F_DYNAMIC = 16


# ---------------------------------------------------------------------------------------------------------------------
# shared helpers
# ---------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _ray_deltas(radius: int, num_rays: int) -> Tuple[np.ndarray, np.ndarray]:
    """``radius * cos`` / ``radius * sin`` of every ray angle, with the exact expression of the legacy endpoints."""
    dcos = np.empty(num_rays, dtype=np.float64)
    dsin = np.empty(num_rays, dtype=np.float64)
    for ray in range(num_rays):
        angle = (2.0 * np.pi * ray) / num_rays
        dcos[ray] = radius * np.cos(angle)
        dsin[ray] = radius * np.sin(angle)
    return dcos, dsin


@njit(cache=True)
def _endpoint_table(size: int, delta: np.ndarray) -> np.ndarray:
    """``tab[c, ray] = round(c + delta[ray])``: ray end coordinate for every start coordinate ``c`` along one axis.

    The rounding depends on ``c`` (a .5 tie rounds to even), so the table is filled with the legacy expression instead of
    being derived from a single ``round(delta)`` offset.
    """
    num_rays = delta.shape[0]
    tab = np.empty((size, num_rays), dtype=np.int32)
    for c in range(size):
        for ray in range(num_rays):
            tab[c, ray] = int(round(c + delta[ray]))
    return tab


@njit(cache=True)
def _unknown_integral(global_map: np.ndarray) -> np.ndarray:
    """Summed-area table ``[H+1, W+1]`` of the UNKNOWN cells."""
    h, w = global_map.shape
    ii = np.zeros((h + 1, w + 1), dtype=np.int32)
    for y in range(h):
        run = 0
        for x in range(w):
            if global_map[y, x] == 0:
                run += 1
            ii[y + 1, x + 1] = ii[y, x + 1] + run
    return ii


@njit(cache=True)
def _mask_integral(mask: np.ndarray) -> np.ndarray:
    """Summed-area table ``[H+1, W+1]`` of a boolean mask."""
    h, w = mask.shape
    ii = np.zeros((h + 1, w + 1), dtype=np.int32)
    for y in range(h):
        run = 0
        for x in range(w):
            if mask[y, x]:
                run += 1
            ii[y + 1, x + 1] = ii[y, x + 1] + run
    return ii


@njit(cache=True)
def _box_count(ii: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> int:
    """Sum over the half-open box ``[y0, y1) x [x0, x1)`` of a summed-area table."""
    return ii[y1, x1] - ii[y0, x1] - ii[y1, x0] + ii[y0, x0]


# ---------------------------------------------------------------------------------------------------------------------
# 1) information gain
# ---------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _cell_gain(x: int, y: int, global_map: np.ndarray, ex_tab: np.ndarray, ey_tab: np.ndarray, stamp: np.ndarray,
               token: int, radius: int) -> int:
    """UNKNOWN cells a lidar sweep from the FREE cell ``(x, y)`` would reach; identical to the legacy per-cell routine.

    ``stamp`` is a ``(2*radius+1)^2`` window around the cell used to count each UNKNOWN cell once (a fresh ``token`` per
    cell avoids clearing it); every ray stays inside that window because its end point is within ``radius`` of the cell.
    """
    h, w = global_map.shape
    side = 2 * radius + 1
    gain = 0
    for ray in range(ex_tab.shape[1]):
        x0 = x
        y0 = y
        x1 = ex_tab[x, ray]
        y1 = ey_tab[y, ray]
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            if x0 < 0 or x0 >= w or y0 < 0 or y0 >= h:
                break
            v = global_map[y0, x0]
            if v == -1:  # OCCUPIED stops the ray before the cell is counted
                break
            if v == 0:  # UNKNOWN does not stop it
                k = (y0 - y + radius) * side + (x0 - x + radius)
                if stamp[k] != token:
                    stamp[k] = token
                    gain += 1
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy
    return gain


@njit(cache=True, parallel=True)
def _ig_core(global_map: np.ndarray, out: np.ndarray, dirty_ii: np.ndarray, use_dirty: bool, radius: int,
             num_rays: int) -> None:
    """Fill ``out`` with the information gain of every cell (or only the dirty ones when ``use_dirty``)."""
    h, w = global_map.shape
    dcos, dsin = _ray_deltas(radius, num_rays)
    ex_tab = _endpoint_table(w, dcos)
    ey_tab = _endpoint_table(h, dsin)
    unknown = _unknown_integral(global_map)
    side = 2 * radius + 1
    for row in prange(h):
        y = np.int64(row)  # the prange index is unsigned; keep the arithmetic signed
        stamp = np.zeros(side * side, dtype=np.int32)  # per-task scratch
        token = 0
        ylo = max(0, y - radius)
        yhi = min(h, y + radius + 1)
        for x in range(w):
            xlo = max(0, x - radius)
            xhi = min(w, x + radius + 1)
            if use_dirty and _box_count(dirty_ii, xlo, ylo, xhi, yhi) == 0:
                continue
            gain = 0
            # a FREE cell with no UNKNOWN cell in its box can gain nothing
            if global_map[y, x] == 1 and _box_count(unknown, xlo, ylo, xhi, yhi) > 0:
                token += 1
                gain = _cell_gain(x, y, global_map, ex_tab, ey_tab, stamp, token, radius)
            out[y, x] = gain


@njit(cache=True)
def ig_map_fast(global_map: np.ndarray, radius: int, num_rays: int) -> np.ndarray:
    """Information gain map ``int16[H, W]``; equal to the legacy ``estimate_ig_map_numba``.

    A cell that is not FREE, or has no UNKNOWN cell in its ``(2*radius+1)`` box, is 0 without casting a ray. The rest is
    computed in parallel over rows.
    """
    if radius < 0 or num_rays < 1:
        raise ValueError("radius must be >= 0 and num_rays >= 1")
    h, w = global_map.shape
    out = np.zeros((h, w), dtype=np.int16)
    _ig_core(global_map, out, np.zeros((1, 1), dtype=np.int32), False, radius, num_rays)
    return out


@njit(cache=True)
def ig_map_incremental(global_map: np.ndarray, prev_ig: np.ndarray, changed_mask: np.ndarray, radius: int,
                       num_rays: int) -> np.ndarray:
    """Update ``prev_ig`` after the cells in ``changed_mask`` changed value; equal to ``ig_map_fast(global_map, ...)``.

    A cell's gain only reads the map inside its box, so exactly the cells within Chebyshev distance ``radius`` of a
    changed cell are recomputed; every other cell keeps its ``prev_ig`` value. ``prev_ig`` is not modified.
    """
    if radius < 0 or num_rays < 1:
        raise ValueError("radius must be >= 0 and num_rays >= 1")
    h, w = global_map.shape
    # the shapes are checked because the core writes through indices derived from global_map into both arrays
    if prev_ig.shape[0] != h or prev_ig.shape[1] != w:
        raise ValueError("prev_ig must have the shape of global_map")
    if changed_mask.shape[0] != h or changed_mask.shape[1] != w:
        raise ValueError("changed_mask must have the shape of global_map")
    out = prev_ig.astype(np.int16)  # copy
    dirty_ii = _mask_integral(changed_mask)
    _ig_core(global_map, out, dirty_ii, True, radius, num_rays)
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 2) move resolution
# ---------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def resolve_moves(cur: np.ndarray, prop: np.ndarray, gt_map: np.ndarray, immobile: np.ndarray,
                  dyn_occupied: np.ndarray, cascade: bool = False) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Resolve one micro-step of simultaneous grid moves in linear time -> ``(accepted, reason, partner)``.

    With ``immobile`` and ``dyn_occupied`` all False and ``cascade`` False this is exactly the legacy
    ``_resolve_moves``, quirks included: a proposal outside the map or on an OCCUPIED ground-truth cell is rejected even
    when the agent stays, a mover whose target is proposed by anyone else is rejected, both sides of a swap are
    rejected, and a mover into a cell of an agent that stays or was rejected in those earlier passes is rejected. That
    last pass reads the state left by the earlier ones only, so a rejection it causes does not cascade to a follower:
    in a chain ``A -> B -> C`` where ``C`` stays, ``B`` is rejected but ``A`` still enters ``B``'s cell and the two
    overlap.

    Extension: an immobile agent ignores its proposal, always stays (``accepted`` True, reason 0) and blocks its cell;
    a mover into a ``dyn_occupied`` cell is rejected. Current positions are expected inside the map and distinct.

    ``cascade=True`` closes the legacy gap: a mover rejected because its target holds a stayer becomes a stayer itself,
    so the agents queued behind it are rejected in turn (a work list, still linear). Then accepted movers never land on
    the cell of a stayer or of each other, i.e. distinct current positions stay distinct. Use it wherever immobile
    agents or dynamic cells exist. It only ever rejects more than the default: an agent accepted by default may become
    reason 4, a contested one (reason 2) is reported as 4 once its target is held by a stayer, nothing else changes.

    ``reason`` (int8): 0 accepted or not a move, 1 wall / out of bounds, 2 contested target, 3 swap, 4 blocked by a
    staying / immobile / rejected agent, 5 dynamic obstacle cell. When several apply the priority is 1, 5, 3, 4, 2.
    ``partner`` (int32) is the other agent involved (lowest index), -1 for reasons 0, 1 and 5.
    """
    n = cur.shape[0]
    h, w = gt_map.shape
    # shapes are checked because every array below is indexed with the values of another one
    if cur.shape[1] != 2 or prop.shape[0] != n or prop.shape[1] != 2:
        raise ValueError("cur and prop must both be [N, 2]")
    if immobile.shape[0] != n:
        raise ValueError("immobile must have one entry per agent")
    if dyn_occupied.shape[0] != h or dyn_occupied.shape[1] != w:
        raise ValueError("dyn_occupied must have the shape of gt_map")
    accepted = np.ones(n, dtype=np.bool_)
    reason = np.zeros(n, dtype=np.int8)
    partner = np.full(n, -1, dtype=np.int32)

    flags = np.zeros(n, dtype=np.int8)
    swap_with = np.full(n, -1, dtype=np.int32)
    contest_with = np.full(n, -1, dtype=np.int32)
    block_by = np.full(n, -1, dtype=np.int32)

    # effective proposals (an immobile agent stays)
    px = np.empty(n, dtype=np.int64)
    py = np.empty(n, dtype=np.int64)
    moving = np.zeros(n, dtype=np.bool_)
    for i in range(n):
        if immobile[i]:
            px[i] = cur[i, 0]
            py[i] = cur[i, 1]
        else:
            px[i] = prop[i, 0]
            py[i] = prop[i, 1]
        moving[i] = px[i] != cur[i, 0] or py[i] != cur[i, 1]

    # agents listed per current cell and per proposed cell, in ascending index order
    cur_head = np.full(h * w, -1, dtype=np.int32)
    cur_next = np.full(n, -1, dtype=np.int32)
    prop_head = np.full(h * w, -1, dtype=np.int32)
    prop_next = np.full(n, -1, dtype=np.int32)
    for i in range(n - 1, -1, -1):
        cx = cur[i, 0]
        cy = cur[i, 1]
        if 0 <= cx < w and 0 <= cy < h:
            c = cy * w + cx
            cur_next[i] = cur_head[c]
            cur_head[c] = i
        if 0 <= px[i] < w and 0 <= py[i] < h:
            c = py[i] * w + px[i]
            prop_next[i] = prop_head[c]
            prop_head[c] = i

    # 1) walls, out of bounds and dynamic obstacles
    for i in range(n):
        if immobile[i]:
            continue
        if not (0 <= px[i] < w and 0 <= py[i] < h) or gt_map[py[i], px[i]] == -1:
            flags[i] |= _F_WALL
        elif moving[i] and dyn_occupied[py[i], px[i]]:
            flags[i] |= _F_DYNAMIC

    # 2) a mover whose target is proposed by anybody else; 3) head-on swaps
    for i in range(n):
        if not moving[i] or not (0 <= px[i] < w and 0 <= py[i] < h):
            continue
        c = py[i] * w + px[i]
        j = prop_head[c]
        while j != -1:
            if j != i:
                flags[i] |= _F_CONTESTED
                contest_with[i] = j
                break
            j = prop_next[j]
        j = cur_head[c]
        while j != -1:
            if px[j] == cur[i, 0] and py[j] == cur[i, 1]:
                flags[i] |= _F_SWAP
                flags[j] |= _F_SWAP
                if swap_with[i] == -1:
                    swap_with[i] = j
                if swap_with[j] == -1:
                    swap_with[j] = i
            j = cur_next[j]

    # 4) a mover into a cell of an agent that stays; "stays" is read after passes 1 to 3 and not updated by this one
    stays = np.zeros(n, dtype=np.bool_)
    for i in range(n):
        stays[i] = (not moving[i]) or flags[i] != 0
    for i in range(n):
        if not moving[i] or not (0 <= px[i] < w and 0 <= py[i] < h):
            continue
        j = cur_head[py[i] * w + px[i]]
        while j != -1:
            if stays[j]:
                flags[i] |= _F_BLOCKED
                block_by[i] = j
                break
            j = cur_next[j]

    if cascade:
        # a mover that pass 4 just rejected now stays where it is, so everybody proposing its cell is blocked as well;
        # each agent turns into a stayer at most once, hence the stack never holds more than n entries
        stack = np.empty(n, dtype=np.int32)
        top = 0
        for i in range(n):
            if (flags[i] & _F_BLOCKED) != 0 and not stays[i]:
                stays[i] = True
                stack[top] = i
                top += 1
        while top > 0:
            top -= 1
            j = stack[top]
            if not (0 <= cur[j, 0] < w and 0 <= cur[j, 1] < h):
                continue
            k = prop_head[cur[j, 1] * w + cur[j, 0]]
            while k != -1:
                if moving[k]:
                    flags[k] |= _F_BLOCKED
                    if not stays[k]:
                        stays[k] = True
                        stack[top] = k
                        top += 1
                k = prop_next[k]
        # report the lowest-index stayer of the target cell in the final state, whatever order the work list ran in
        for i in range(n):
            if (flags[i] & _F_BLOCKED) != 0:
                j = cur_head[py[i] * w + px[i]]
                while j != -1:
                    if stays[j]:
                        block_by[i] = j
                        break
                    j = cur_next[j]

    for i in range(n):
        f = flags[i]
        if f == 0:
            continue
        accepted[i] = False
        if f & _F_WALL:
            reason[i] = REASON_WALL
        elif f & _F_DYNAMIC:
            reason[i] = REASON_DYNAMIC
        elif f & _F_SWAP:
            reason[i] = REASON_SWAP
            partner[i] = swap_with[i]
        elif f & _F_BLOCKED:
            reason[i] = REASON_BLOCKED
            partner[i] = block_by[i]
        else:
            reason[i] = REASON_CONTESTED
            partner[i] = contest_with[i]
    return accepted, reason, partner


# ---------------------------------------------------------------------------------------------------------------------
# 3) batch lidar
# ---------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _lidar_mark(x: int, y: int, global_map: np.ndarray, gt_map: np.ndarray, dcos: np.ndarray, dsin: np.ndarray,
                radius: int, mark: np.ndarray) -> int:
    """Mark in ``mark`` (uint8, ``(2*radius+1)^2`` window around ``(x, y)``, zeroed by the caller) the UNKNOWN cells one
    lidar sweep reveals, as the legacy ``lidar_visible_new_cells_numba`` does; returns how many."""
    h, w = global_map.shape
    side = 2 * radius + 1
    count = 0
    for ray in range(dcos.shape[0]):
        x0 = x
        y0 = y
        x1 = int(round(x + dcos[ray]))
        y1 = int(round(y + dsin[ray]))
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            if x0 < 0 or x0 >= w or y0 < 0 or y0 >= h:
                break
            if global_map[y0, x0] == 0:
                k = (y0 - y + radius) * side + (x0 - x + radius)
                if mark[k] == 0:
                    mark[k] = 1
                    count += 1
            if gt_map[y0, x0] == -1:  # a wall is revealed but stops the ray
                break
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy
    return count


@njit(cache=True, parallel=True)
def batch_lidar_new_cells(positions: np.ndarray, global_map: np.ndarray, gt_map: np.ndarray, radius: int,
                          rays: int) -> Tuple[np.ndarray, np.ndarray]:
    """Cells each of ``M`` lidar sweeps reveals, in CSR form ``(offsets int32[M+1], cells int32[K, 2])``.

    ``cells[offsets[m]:offsets[m + 1]]`` are ``(x, y)`` rows equal to the legacy ``lidar_visible_new_cells_numba`` for
    agent ``m`` (same set, sorted by ``(y, x)``). All sweeps read the same ``global_map``; nothing is written to it.
    Two passes (count, then fill) keep the result independent of the scheduling.
    """
    if radius < 0 or rays < 1:
        raise ValueError("radius must be >= 0 and rays >= 1")
    m = positions.shape[0]
    h, w = global_map.shape
    if positions.shape[1] != 2:
        raise ValueError("positions must be [M, 2]")
    if gt_map.shape[0] != h or gt_map.shape[1] != w:  # the sweep reads gt_map at the coordinates it visits in global_map
        raise ValueError("gt_map must have the shape of global_map")
    side = 2 * radius + 1
    dcos, dsin = _ray_deltas(radius, rays)

    counts = np.zeros(m, dtype=np.int32)
    for agent in prange(m):
        a = np.int64(agent)
        mark = np.zeros(side * side, dtype=np.uint8)  # per-task scratch
        counts[a] = _lidar_mark(positions[a, 0], positions[a, 1], global_map, gt_map, dcos, dsin, radius, mark)

    offsets = np.zeros(m + 1, dtype=np.int32)
    for a in range(m):
        offsets[a + 1] = offsets[a] + counts[a]
    cells = np.empty((offsets[m], 2), dtype=np.int32)

    for agent in prange(m):
        a = np.int64(agent)
        if counts[a] == 0:
            continue
        x = positions[a, 0]
        y = positions[a, 1]
        mark = np.zeros(side * side, dtype=np.uint8)
        _lidar_mark(x, y, global_map, gt_map, dcos, dsin, radius, mark)
        t = offsets[a]
        # scanning the window row by row yields the cells in (y, x) order
        for wy in range(side):
            gy = y - radius + wy
            if gy < 0 or gy >= h:
                continue
            for wx in range(side):
                if mark[wy * side + wx] != 0:
                    cells[t, 0] = x - radius + wx
                    cells[t, 1] = gy
                    t += 1
    return offsets, cells


# ---------------------------------------------------------------------------------------------------------------------
# 4) penalties and bonuses between agents
# ---------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def pairwise_proximity_penalty(positions: np.ndarray, active: np.ndarray, close_dist: float, near_dist: float,
                               close_pen: float, near_pen: float) -> np.ndarray:
    """Per-agent proximity penalty ``float32[N]``, equal to the legacy double loop over pairs ``i < j``.

    Every pair of active agents at Euclidean distance ``< close_dist`` adds ``close_pen`` to both, else ``< near_dist``
    adds ``near_pen`` to both. Inactive agents neither give nor receive. Contributions are summed in float32 in
    ascending order of the partner index, the order in which the legacy loop adds them.
    """
    n = positions.shape[0]
    if positions.shape[1] != 2 or active.shape[0] != n:
        raise ValueError("positions must be [N, 2] and active [N]")
    out = np.zeros(n, dtype=np.float32)
    close_v = np.float32(close_pen)
    near_v = np.float32(near_pen)
    for i in range(n):
        if not active[i]:
            continue
        acc = np.float32(0.0)
        for j in range(n):
            if j == i or not active[j]:
                continue
            dx = np.int64(positions[i, 0]) - np.int64(positions[j, 0])
            dy = np.int64(positions[i, 1]) - np.int64(positions[j, 1])
            dist = np.sqrt(np.float64(dx * dx + dy * dy))
            if dist < close_dist:
                acc += close_v
            elif dist < near_dist:
                acc += near_v
        out[i] = acc
    return out


@njit(cache=True)
def social_margin_bonus(positions: np.ndarray, active: np.ndarray, sense_dist: float, margin_dist: float,
                        bonus: float) -> np.ndarray:
    """``float32[N]``: ``bonus`` for an active agent with at least one other active agent within ``sense_dist``
    (distance ``<= sense_dist``) when every such agent is at least ``margin_dist`` away (distance ``>= margin_dist``)."""
    n = positions.shape[0]
    if positions.shape[1] != 2 or active.shape[0] != n:
        raise ValueError("positions must be [N, 2] and active [N]")
    out = np.zeros(n, dtype=np.float32)
    value = np.float32(bonus)
    for i in range(n):
        if not active[i]:
            continue
        sensed = False
        crowded = False
        for j in range(n):
            if j == i or not active[j]:
                continue
            dx = np.int64(positions[i, 0]) - np.int64(positions[j, 0])
            dy = np.int64(positions[i, 1]) - np.int64(positions[j, 1])
            dist = np.sqrt(np.float64(dx * dx + dy * dy))
            if dist <= sense_dist:
                sensed = True
                if dist < margin_dist:
                    crowded = True
                    break
        if sensed and not crowded:
            out[i] = value
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 5) neighbour channel of the full-map observation
# ---------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def fill_neighbor_channel(ch: np.ndarray, positions: np.ndarray, neighbor_idx: np.ndarray) -> None:
    """Set ``ch[i, y_j, x_j] = 1.0`` for every neighbour ``j`` listed in ``neighbor_idx[i]`` (in place).

    ``ch`` is ``float32[N, H, W]`` (zeros), ``neighbor_idx`` is ``int32[N, K]`` padded with -1 and ``positions`` has at
    least ``N`` rows. Entries that are negative, ``>= N`` or the agent itself are ignored.
    """
    n, h, w = ch.shape
    k = neighbor_idx.shape[1]
    if positions.shape[0] < n or positions.shape[1] != 2:
        raise ValueError("positions must be [>= N, 2]")
    if neighbor_idx.shape[0] != n:
        raise ValueError("neighbor_idx must have one row per agent")
    for i in range(n):
        for c in range(k):
            j = neighbor_idx[i, c]
            if j < 0 or j >= n or j == i:
                continue
            x = positions[j, 0]
            y = positions[j, 1]
            if 0 <= x < w and 0 <= y < h:
                ch[i, y, x] = 1.0


@njit(cache=True)
def _mark_all_neighbors(ch: np.ndarray, positions: np.ndarray) -> None:
    n, h, w = ch.shape
    for i in range(n):
        for j in range(n):
            if j == i:
                continue
            x = positions[j, 0]
            y = positions[j, 1]
            if 0 <= x < w and 0 <= y < h:
                ch[i, y, x] = 1.0


def all_neighbors_channel(positions: np.ndarray, N: int, H: int, W: int, out: np.ndarray = None) -> np.ndarray:
    """``float32[N, H, W]`` with, for agent ``i``, 1.0 at the cell of every other agent: the legacy observation channel 3.

    (If two agents share a cell, that cell is 1.0 in the plane of each of them, as in the legacy loop.) ``out``, if given,
    must be a zeroed ``float32[N, H, W]`` array, e.g. the view ``obs[:, 3]`` of the observation being built; it is filled
    in place and returned.
    """
    if positions.ndim != 2 or positions.shape[1] != 2 or positions.shape[0] < N:
        raise ValueError(f"positions must be [>= N={N}, 2], got {positions.shape}")
    if out is None:
        out = np.zeros((N, H, W), dtype=np.float32)
    elif out.shape != (N, H, W) or out.dtype != np.float32:
        raise ValueError(f"out must be float32 {(N, H, W)}, got {out.dtype} {out.shape}")
    _mark_all_neighbors(out, positions[:N])
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 6) local observation
# ---------------------------------------------------------------------------------------------------------------------
@njit(cache=True, parallel=True)
def _build_local_obs(global_map: np.ndarray, overlay: np.ndarray, positions: np.ndarray, window: int,
                     neighbor_idx: np.ndarray, agent_norm: np.ndarray, out: np.ndarray) -> None:
    # every element of ``out`` is written (channels 2 and 3 as zeros first), so ``out`` may arrive uninitialised
    n = positions.shape[0]
    h, w = global_map.shape
    half = window // 2
    k = neighbor_idx.shape[1]
    for agent in prange(n):
        i = np.int64(agent)
        px = positions[i, 0]
        py = positions[i, 1]
        norm = agent_norm[i]
        for cy in range(window):
            gy = py + cy - half
            for cx in range(window):
                gx = px + cx - half
                obstacle = 0.0
                free = 0.0
                if gy < 0 or gy >= h or gx < 0 or gx >= w:
                    obstacle = 1.0  # outside the map counts as an obstacle
                elif overlay[gy, gx] or global_map[gy, gx] == -1:
                    obstacle = 1.0
                elif global_map[gy, gx] == 1:
                    free = 1.0
                out[i, 0, cy, cx] = obstacle
                out[i, 1, cy, cx] = free
                out[i, 2, cy, cx] = 0.0
                out[i, 3, cy, cx] = 0.0
                out[i, 4, cy, cx] = norm
        out[i, 2, half, half] = 1.0
        for c in range(k):
            j = neighbor_idx[i, c]
            if j < 0 or j >= n or j == i:
                continue
            dx = positions[j, 0] - px
            dy = positions[j, 1] - py
            if -half <= dx <= half and -half <= dy <= half:
                out[i, 3, half + dy, half + dx] = 1.0


def build_local_obs(global_map: np.ndarray, overlay: np.ndarray, positions: np.ndarray, window: int,
                    neighbor_idx: np.ndarray, agent_norm: np.ndarray, out: np.ndarray = None) -> np.ndarray:
    """Agent-centred crops ``float32[N, 5, w, w]`` (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 4), ``w = window`` odd.

    Channels: 0 known obstacles, overlay cells and everything outside the map; 1 known free cells that are not overlay;
    2 the agent itself at the centre; 3 the neighbours listed in ``neighbor_idx`` (``int32[N, K]``, -1 padded) that lie
    inside the window; 4 the constant ``agent_norm[i]``. Parallel over agents. ``out``, if given, is a C-contiguous
    ``float32[N, 5, w, w]`` array that is overwritten completely (it needs no clearing) and returned.
    """
    window = _check_window(window)
    if overlay.shape != global_map.shape:
        raise ValueError(f"overlay shape {overlay.shape} != map shape {global_map.shape}")
    if positions.ndim != 2 or positions.shape[1] != 2:
        raise ValueError(f"positions must be [N, 2], got {positions.shape}")
    n = positions.shape[0]
    if neighbor_idx.ndim != 2 or neighbor_idx.shape[0] != n:
        raise ValueError(f"neighbor_idx must be [N={n}, K], got {neighbor_idx.shape}")
    agent_norm = np.asarray(agent_norm, dtype=np.float32)
    if agent_norm.shape != (n,):
        raise ValueError(f"agent_norm must be [N={n}], got {agent_norm.shape}")
    if out is None:
        out = np.empty((n, 5, window, window), dtype=np.float32)
    else:
        _check_out(out, (n, 5, window, window))
    _build_local_obs(global_map, overlay, positions, window, neighbor_idx, agent_norm, out)
    return out


def _check_window(window: int) -> int:
    window = int(window)
    if window < 1 or window % 2 == 0:
        raise ValueError(f"window must be a positive odd integer, got {window}")
    return window


def _check_out(out: np.ndarray, shape: Tuple[int, ...]) -> None:
    if out.shape != shape or out.dtype != np.float32 or not out.flags.c_contiguous:
        raise ValueError(f"out must be a C-contiguous float32 array of shape {shape}, got {out.dtype} {out.shape}")


# ---------------------------------------------------------------------------------------------------------------------
# 7) full-map observation
# ---------------------------------------------------------------------------------------------------------------------
@njit(cache=True, parallel=True)
def _build_map_obs(planning: np.ndarray, positions: np.ndarray, neighbor_idx: np.ndarray, agent_norm: np.ndarray,
                   out: np.ndarray) -> None:
    n, _, h, w = out.shape
    k = neighbor_idx.shape[1]
    # one task per (agent, row) so that a small fleet still keeps every thread busy; each element is written exactly once
    for t in prange(n * h):
        i = np.int64(t) // h
        y = np.int64(t) - i * h
        norm = agent_norm[i]
        for x in range(w):
            v = planning[y, x]
            out[i, 0, y, x] = 1.0 if v == -1 else 0.0
            out[i, 1, y, x] = 1.0 if v == 1 else 0.0
            out[i, 2, y, x] = 0.0
            out[i, 3, y, x] = 0.0
            out[i, 4, y, x] = norm
    for agent in prange(n):
        i = np.int64(agent)
        px = positions[i, 0]
        py = positions[i, 1]
        if 0 <= px < w and 0 <= py < h:
            out[i, 2, py, px] = 1.0
        for c in range(k):
            j = neighbor_idx[i, c]
            if j < 0 or j >= n or j == i:
                continue
            x = positions[j, 0]
            y = positions[j, 1]
            if 0 <= x < w and 0 <= y < h:
                out[i, 3, y, x] = 1.0


def build_map_obs(planning: np.ndarray, positions: np.ndarray, neighbor_idx: np.ndarray, agent_norm: np.ndarray,
                  out: np.ndarray = None) -> np.ndarray:
    """Full-map observation ``float32[N, 5, H, W]`` of docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 4, in one parallel pass.

    Channels: 0 cells of ``planning`` that are OCCUPIED (-1), 1 cells that are FREE (1), 2 the agent's own cell, 3 the
    cells of the neighbours listed in ``neighbor_idx`` (``int32[N, K]``, -1 padded; entries that are negative, ``>= N`` or
    the agent itself are ignored, like in :func:`fill_neighbor_channel`), 4 the constant ``agent_norm[i]``. ``out``, if
    given, is a C-contiguous ``float32[N, 5, H, W]`` array that is overwritten completely (it needs no clearing) and
    returned. Compared with ``np.zeros`` plus one broadcast assignment per channel this touches every page once.
    """
    if planning.ndim != 2:
        raise ValueError(f"planning must be 2-D [H, W], got shape {planning.shape}")
    if positions.ndim != 2 or positions.shape[1] != 2:
        raise ValueError(f"positions must be [N, 2], got {positions.shape}")
    n = positions.shape[0]
    if neighbor_idx.ndim != 2 or neighbor_idx.shape[0] != n:
        raise ValueError(f"neighbor_idx must be [N={n}, K], got {neighbor_idx.shape}")
    agent_norm = np.asarray(agent_norm, dtype=np.float32)
    if agent_norm.shape != (n,):
        raise ValueError(f"agent_norm must be [N={n}], got {agent_norm.shape}")
    shape = (n, 5, planning.shape[0], planning.shape[1])
    if out is None:
        out = np.empty(shape, dtype=np.float32)
    else:
        _check_out(out, shape)
    if n:
        _build_map_obs(planning, positions, neighbor_idx, agent_norm, out)
    return out


# ---------------------------------------------------------------------------------------------------------------------
# 8) action masks of the local observation mode
# ---------------------------------------------------------------------------------------------------------------------
@njit(cache=True, parallel=True)
def _local_action_masks(planning: np.ndarray, ig: np.ndarray, flow: np.ndarray, positions: np.ndarray, window: int,
                        min_gain: int, out: np.ndarray) -> None:
    n = positions.shape[0]
    h, w = planning.shape
    half = window // 2
    cells = window * window
    for agent in prange(n):
        i = np.int64(agent)
        sx = np.int64(positions[i, 0])
        sy = np.int64(positions[i, 1])
        reach = np.zeros(cells, dtype=np.bool_)  # per-task scratch
        queue = np.empty(cells, dtype=np.int32)
        head = 0
        tail = 0
        centre = half * window + half
        if 0 <= sx < w and 0 <= sy < h and planning[sy, sx] == 1:
            reach[centre] = True
            queue[0] = centre
            tail = 1
        ox = sx - half
        oy = sy - half
        # 4-connected flood fill over FREE planning cells inside the window and the map
        while head < tail:
            c = np.int64(queue[head])
            head += 1
            cy = c // window
            cx = c - cy * window
            for d in range(4):
                nx = cx
                ny = cy
                if d == 0:
                    ny = cy - 1
                elif d == 1:
                    ny = cy + 1
                elif d == 2:
                    nx = cx - 1
                else:
                    nx = cx + 1
                if 0 <= nx < window and 0 <= ny < window:
                    nc = ny * window + nx
                    if not reach[nc]:
                        mx = ox + nx
                        my = oy + ny
                        if 0 <= mx < w and 0 <= my < h and planning[my, mx] == 1:
                            reach[nc] = True
                            queue[tail] = nc
                            tail += 1
        # cells held by another agent are not offered (agents that share the agent's own cell hold nothing)
        for j in range(n):
            if j == i:
                continue
            dx = np.int64(positions[j, 0]) - sx
            dy = np.int64(positions[j, 1]) - sy
            if -half <= dx <= half and -half <= dy <= half and (dx != 0 or dy != 0):
                reach[(dy + half) * window + dx + half] = False
        any_primary = False
        for c in range(cells):
            if reach[c]:
                cy = c // window
                cx = c - cy * window
                if ig[oy + cy, ox + cx] >= min_gain:
                    out[i, c] = True
                    any_primary = True
        if any_primary:
            continue
        # no cell with gain: the reachable cell nearest to a frontier, if it beats the agent's own cell (first minimum in
        # row-major order on ties); else stay
        best = -1
        best_val = np.float32(np.inf)
        for c in range(cells):
            if reach[c]:
                cy = c // window
                cx = c - cy * window
                v = flow[oy + cy, ox + cx]
                if v < best_val:
                    best_val = v
                    best = c
        if best >= 0 and best_val < flow[sy, sx]:
            out[i, best] = True
        else:
            out[i, centre] = True


def local_action_masks(planning: np.ndarray, ig: np.ndarray, flow: np.ndarray, positions: np.ndarray, window: int,
                       min_gain: int) -> np.ndarray:
    """Crop action masks ``bool[N, w * w]`` of the local observation mode (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 4), parallel over agents.

    For agent ``i`` at ``positions[i]`` the crop is the ``w x w`` window centred on it (``w = window`` odd), flattened
    row-major. A crop cell is *offered* when it is reachable from the agent over FREE cells of ``planning`` without
    leaving the window (:func:`sim2d.fields.local_bfs`) and holds no other agent (an agent on the agent's own cell does
    not count). Then
      1) every offered cell with ``ig >= min_gain`` is set;
      2) without one, the single offered cell with the smallest ``flow`` value (first in row-major order on ties) if that
         is strictly below ``flow`` at the agent's own cell (``inf < inf`` is false, so an unreachable frontier never wins);
      3) otherwise the agent's own (centre) cell.
    ``ig`` is the ``[H, W]`` information gain map and ``flow`` the ``float32[H, W]`` frontier distance field
    (:func:`sim2d.fields.frontier_flow_field`). An agent outside the map, or standing on a cell that is not FREE in
    ``planning``, reaches nothing and gets its own crop centre.
    """
    window = _check_window(window)
    if ig.shape != planning.shape or flow.shape != planning.shape:
        raise ValueError(f"ig {ig.shape} and flow {flow.shape} must have the shape of planning {planning.shape}")
    if positions.ndim != 2 or positions.shape[1] != 2:
        raise ValueError(f"positions must be [N, 2], got {positions.shape}")
    n = positions.shape[0]
    if flow.dtype != np.float32:
        flow = flow.astype(np.float32)
    out = np.zeros((n, window * window), dtype=np.bool_)
    if n:
        _local_action_masks(planning, ig, flow, positions, window, int(min_gain), out)
    return out


def crop_to_global(pos, flat_action, window: int):
    """Flat crop action -> global goal cell ``(x, y)``: crop cell ``(a % w, a // w)`` is ``pos + (cx - w//2, cy - w//2)``.

    ``pos`` is ``(x, y)`` or ``[..., 2]`` and ``flat_action`` a scalar or an array that broadcasts against it; scalar
    inputs give a pair of ints, arrays a pair of arrays. An action outside ``[0, w*w)`` raises ``ValueError``.
    """
    window = _check_window(window)
    half = window // 2
    a = np.asarray(flat_action, dtype=np.int64)
    if a.size and (a.min() < 0 or a.max() >= window * window):
        raise ValueError(f"flat action outside [0, {window * window})")
    p = np.asarray(pos, dtype=np.int64)
    x = p[..., 0] + a % window - half
    y = p[..., 1] + a // window - half
    if x.ndim == 0:
        return int(x), int(y)
    return x, y


def global_to_crop(pos, cell, window: int):
    """Global cell ``(x, y)`` -> flat index in the crop centred on ``pos``, or -1 when the cell is outside the window.

    Inverse of :func:`crop_to_global`. Accepts ``(x, y)`` or ``[..., 2]`` arrays for both arguments; scalars give an int.
    """
    window = _check_window(window)
    half = window // 2
    p = np.asarray(pos, dtype=np.int64)
    c = np.asarray(cell, dtype=np.int64)
    dx = c[..., 0] - p[..., 0]
    dy = c[..., 1] - p[..., 1]
    inside = (np.abs(dx) <= half) & (np.abs(dy) <= half)
    flat = np.where(inside, (dy + half) * window + (dx + half), -1)
    if flat.ndim == 0:
        return int(flat)
    return flat


def warmup() -> None:
    """Compile (or load from the cache) every kernel on tiny inputs so that later timings exclude compilation."""
    gm = np.zeros((8, 8), dtype=np.int8)
    gm[3, 3] = 1
    gt = np.zeros((8, 8), dtype=np.int8)
    pos = np.array([[3, 3], [4, 3]], dtype=np.int32)
    idx = np.array([[1], [0]], dtype=np.int32)
    ov = np.zeros((8, 8), dtype=np.bool_)
    ig = ig_map_fast(gm, 2, 8)
    ig_map_incremental(gm, ig, ov, 2, 8)
    resolve_moves(pos, pos, gt, np.zeros(2, dtype=np.bool_), ov)
    resolve_moves(pos, pos, gt, np.zeros(2, dtype=np.bool_), ov, True)
    batch_lidar_new_cells(pos, gm, gt, 2, 8)
    active = np.ones(2, dtype=np.bool_)
    pairwise_proximity_penalty(pos, active, 2.0, 4.0, -0.35, -0.12)
    social_margin_bonus(pos, active, 6.0, 3.0, 0.02)
    ch = np.zeros((2, 8, 8), dtype=np.float32)
    fill_neighbor_channel(ch, pos, idx)
    all_neighbors_channel(pos, 2, 8, 8)
    build_local_obs(gm, ov, pos, 3, idx, np.zeros(2, dtype=np.float32))
    build_map_obs(gm, pos, idx, np.zeros(2, dtype=np.float32))
    local_action_masks(gm, ig, np.zeros((8, 8), dtype=np.float32), pos, 3, 1)
