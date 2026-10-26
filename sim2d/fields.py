"""Path service of the large-scale env: batch A*, goal-keyed cost fields with an LRU cache, flow fields, windowed BFS.

Grid convention (same as ``env.py``): ``int8[H, W]`` indexed ``grid[y, x]``, ``1`` = FREE (the only traversable value),
``-1`` = OCCUPIED, ``0`` = UNKNOWN, 4-connected moves. Cells are addressed ``(x, y)``; neighbour order is always
up ``(0, -1)``, down ``(0, 1)``, left ``(-1, 0)``, right ``(1, 0)``.

Cost fields are ``float32[H, W]`` unit-step BFS distances; ``inf`` marks unreachable and non-free cells. All kernels are
deterministic and independent of the number of Numba threads (parallel loops write only per-task slices).
"""
from __future__ import annotations

from collections import OrderedDict

import numpy as np
from numba import get_num_threads, njit, prange

__all__ = [
    "astar_path",
    "batch_astar",
    "bfs_distance_field",
    "goal_distance_field",
    "FieldCache",
    "descend_field",
    "frontier_flow_field",
    "nearest_frontier_hint",
    "local_bfs",
    "batch_local_bfs",
]

# up, down, left, right - the tie-break order shared by A*, descent and hints (identical to the legacy env)
_DX = (0, 0, -1, 1)
_DY = (-1, 1, 0, 0)


# ---------------------------------------------------------------------------------------------------------------------
# A*
# ---------------------------------------------------------------------------------------------------------------------

@njit(cache=True)
def _heap_push(heap, n, key):
    """Push ``key`` on the int64 min-heap ``heap[:n]``, doubling the buffer when it is full. Returns ``(heap, n + 1)``."""
    if n == heap.shape[0]:
        bigger = np.empty(2 * n, dtype=np.int64)
        bigger[:n] = heap[:n]
        heap = bigger
    i = n
    while i > 0:
        p = (i - 1) >> 1
        if heap[p] <= key:
            break
        heap[i] = heap[p]
        i = p
    heap[i] = key
    return heap, n + 1


@njit(cache=True)
def _heap_pop(heap, n):
    """Pop the smallest key of ``heap[:n]``. Returns ``(key, n - 1)``."""
    top = heap[0]
    n -= 1
    last = heap[n]
    if n > 0:
        i = 0
        while True:
            c = 2 * i + 1
            if c >= n:
                break
            if c + 1 < n and heap[c + 1] < heap[c]:
                c += 1
            if heap[c] >= last:
                break
            heap[i] = heap[c]
            i = c
        heap[i] = last
    return top, n


@njit(cache=True)
def _search_core(sx, sy, gx, gy, grid, gs, parent, heap, touched):
    """A* from a free start to a free goal (both in bounds, distinct) on caller-provided scratch. Returns ``(found, heap)``.

    ``parent[y * W + x]`` is the flat index of the predecessor, -1 at the start; it is only meaningful for cells that were
    reached (the array is not cleared, the goal chain never leaves reached cells).

    The legacy heap orders tuples ``(f, x, y)`` with lazy deletion. Packing them into one int64 key
    ``(f * W + x) * H + y`` gives the same strict total order (a cell is only re-pushed with a strictly smaller g, so two
    live entries never share ``(f, x, y)``), which makes the pop sequence, and hence the path, identical.

    ``gs`` packs g-score and closed flag to keep the per-search set-up small: 0 = not reached, ``g + 1`` = open,
    ``-(g + 1)`` = closed. It must be all zero on entry and is all zero again on return: the cells that were reached are
    listed in ``touched`` (capacity ``H * W``) and cleared at the end, so a caller that runs many searches allocates once.
    ``heap`` is the int64 buffer of the open list; it may be replaced by a larger one, which is why it is returned.
    """
    H, W = grid.shape
    n = 0
    nt = 0
    parent[sy * W + sx] = -1
    gs[sy * W + sx] = 1
    touched[nt] = sy * W + sx
    nt += 1
    heap, n = _heap_push(heap, n, np.int64(sx) * H + sy)  # f = 0 for the start entry, as in the legacy code
    found = False
    while n > 0:
        key, n = _heap_pop(heap, n)
        cy = key % H
        cx = (key // H) % W
        if cx == gx and cy == gy:
            found = True
            break
        c = cy * W + cx
        if gs[c] < 0:
            continue
        g_next = gs[c]  # packed g + 1 = tentative g of every neighbour of c
        gs[c] = -g_next
        for i in range(4):
            nx = cx + _DX[i]
            ny = cy + _DY[i]
            if 0 <= nx < W and 0 <= ny < H:
                nc = ny * W + nx
                if grid[ny, nx] == 1:
                    v = gs[nc]
                    if v >= 0 and (v == 0 or g_next + 1 < v):
                        if v == 0:
                            touched[nt] = nc
                            nt += 1
                        parent[nc] = c
                        gs[nc] = g_next + 1
                        f = np.int64(g_next) + abs(nx - gx) + abs(ny - gy)
                        heap, n = _heap_push(heap, n, (f * W + nx) * H + ny)
    for k in range(nt):
        gs[touched[k]] = 0
    return found, heap


@njit(cache=True)
def _search(sx, sy, gx, gy, grid):
    """:func:`_search_core` on fresh scratch. Returns ``(found, parent)``."""
    H, W = grid.shape
    n_cells = H * W
    parent = np.empty(n_cells, dtype=np.int32)
    gs = np.zeros(n_cells, dtype=np.int32)
    touched = np.empty(n_cells, dtype=np.int32)
    heap = np.empty(max(16, min(4 * n_cells + 1, 1024)), dtype=np.int64)
    found, heap = _search_core(sx, sy, gx, gy, grid, gs, parent, heap, touched)
    return found, parent


@njit(cache=True)
def _chain_length(parent, gx, gy, W):
    length = 0
    c = gy * W + gx
    while c != -1:
        length += 1
        c = parent[c]
    return length


@njit(cache=True)
def _fill_path(parent, gx, gy, W, length, out):
    c = gy * W + gx
    for i in range(length - 1, -1, -1):
        cy = c // W
        out[i, 0] = c - cy * W
        out[i, 1] = cy
        c = parent[c]


@njit(cache=True)
def astar_path(sx, sy, gx, gy, grid):
    """Shortest 4-connected path ``int32[L, 2]`` (start ... goal, both included), cell for cell equal to the legacy A*.

    ``start == goal`` returns that single cell (checked first, as in the legacy code, whatever the grid says); a start or
    goal that is not FREE, is out of the map, or is unreachable returns an empty ``[0, 2]`` array.
    """
    H, W = grid.shape
    if sx == gx and sy == gy:
        res = np.zeros((1, 2), dtype=np.int32)
        res[0, 0] = sx
        res[0, 1] = sy
        return res
    if not (0 <= sx < W and 0 <= sy < H and 0 <= gx < W and 0 <= gy < H):
        return np.zeros((0, 2), dtype=np.int32)
    if grid[sy, sx] != 1 or grid[gy, gx] != 1:
        return np.zeros((0, 2), dtype=np.int32)
    found, parent = _search(sx, sy, gx, gy, grid)
    if not found:
        return np.zeros((0, 2), dtype=np.int32)
    length = _chain_length(parent, gx, gy, W)
    path = np.empty((length, 2), dtype=np.int32)
    _fill_path(parent, gx, gy, W, length, path)
    return path


@njit(cache=True)
def _astar_into(sx, sy, gx, gy, grid, out, gs, parent, heap, touched):
    """Same as :func:`astar_path` but writes into ``out[:L]`` when ``L <= out.shape[0]``, on the scratch of
    :func:`_search_core`. Returns ``(L, heap)``; ``L`` is 0 for no path."""
    H, W = grid.shape
    if sx == gx and sy == gy:
        if out.shape[0] >= 1:
            out[0, 0] = sx
            out[0, 1] = sy
        return 1, heap
    if not (0 <= sx < W and 0 <= sy < H and 0 <= gx < W and 0 <= gy < H):
        return 0, heap
    if grid[sy, sx] != 1 or grid[gy, gx] != 1:
        return 0, heap
    found, heap = _search_core(sx, sy, gx, gy, grid, gs, parent, heap, touched)
    if not found:
        return 0, heap
    length = _chain_length(parent, gx, gy, W)
    if length <= out.shape[0]:
        _fill_path(parent, gx, gy, W, length, out)
    return length, heap


@njit(parallel=True, cache=True)
def _batch_astar_kernel(starts, goals, grid, buf, lengths, n_chunks):
    H, W = grid.shape
    n = starts.shape[0]
    # Every chunk owns its search scratch and its (strided) share of the agents, and each agent writes only its own slice of
    # buf / lengths, so the result cannot depend on scheduling or on the chunk count. Allocating the scratch once per
    # chunk instead of once per search removes most of the set-up cost of the short searches of a decision.
    for chunk in prange(n_chunks):
        gs = np.zeros(H * W, dtype=np.int32)
        parent = np.empty(H * W, dtype=np.int32)
        touched = np.empty(H * W, dtype=np.int32)
        heap = np.empty(1024, dtype=np.int64)
        for i in range(np.int64(chunk), n, n_chunks):  # the prange index is unsigned; keep the arithmetic signed
            lengths[i], heap = _astar_into(
                starts[i, 0], starts[i, 1], goals[i, 0], goals[i, 1], grid, buf[i], gs, parent, heap, touched
            )


def _chunks(n: int) -> int:
    """Number of scratch sets for ``n`` searches: a few per Numba thread so that uneven searches still balance."""
    return max(1, min(n, 2 * get_num_threads()))


def _as_points(a, name: str) -> np.ndarray:
    arr = np.asarray(a)
    if arr.size == 0:
        arr = arr.reshape(0, 2)
    if arr.ndim != 2 or arr.shape[1] != 2:
        raise ValueError(f"{name} must have shape [N, 2], got {arr.shape}")
    return np.ascontiguousarray(arr, dtype=np.int32)


def _as_grid(grid) -> np.ndarray:
    arr = np.ascontiguousarray(grid)
    if arr.ndim != 2:
        raise ValueError(f"grid must be 2-D [H, W], got shape {arr.shape}")
    return arr


def batch_astar(starts, goals, grid) -> tuple[np.ndarray, np.ndarray]:
    """Independent A* searches for ``N`` (start, goal) pairs on one grid, parallel over agents.

    Returns ``(paths int32[N, Lmax, 2], lengths int32[N])`` with ``Lmax = lengths.max()`` (0 when nothing was found).
    ``paths[i, :lengths[i]]`` equals the legacy ``a_star_numba`` output; the remaining cells of a row are padded with
    ``-1``. ``lengths[i] == 0`` marks a blocked, out-of-map or unreachable pair (``start == goal`` gives length 1).
    """
    starts = _as_points(starts, "starts")
    goals = _as_points(goals, "goals")
    if starts.shape != goals.shape:
        raise ValueError(f"starts and goals differ in shape: {starts.shape} != {goals.shape}")
    grid = _as_grid(grid)
    n = starts.shape[0]
    lengths = np.zeros(n, dtype=np.int32)
    if n == 0:
        return np.zeros((0, 0, 2), dtype=np.int32), lengths
    h, w = grid.shape
    # First pass with a modest per-agent buffer; the rare longer paths are recomputed into an exactly sized one.
    cap = int(min(h * w, max(16, 4 * (h + w))))
    buf = np.full((n, cap, 2), -1, dtype=np.int32)
    _batch_astar_kernel(starts, goals, grid, buf, lengths, _chunks(n))
    lmax = int(lengths.max())
    if lmax <= cap:
        return np.ascontiguousarray(buf[:, :lmax]), lengths
    redo = np.flatnonzero(lengths > cap)
    buf2 = np.full((redo.size, lmax, 2), -1, dtype=np.int32)
    lengths2 = np.zeros(redo.size, dtype=np.int32)
    _batch_astar_kernel(
        np.ascontiguousarray(starts[redo]), np.ascontiguousarray(goals[redo]), grid, buf2, lengths2, _chunks(redo.size)
    )
    out = np.full((n, lmax, 2), -1, dtype=np.int32)
    out[:, :cap] = buf
    out[redo] = buf2
    return out, lengths


# ---------------------------------------------------------------------------------------------------------------------
# BFS distance fields
# ---------------------------------------------------------------------------------------------------------------------

@njit(cache=True)
def _bfs_fill(grid, dist, queue, tail):
    """Breadth-first sweep from the ``queue[:tail]`` cells (flat indices, already at their start distance in ``dist``)."""
    H, W = grid.shape
    head = 0
    while head < tail:
        c = queue[head]
        head += 1
        cy = c // W
        cx = c - cy * W
        nd = dist[cy, cx] + np.float32(1.0)
        for i in range(4):
            nx = cx + _DX[i]
            ny = cy + _DY[i]
            if 0 <= nx < W and 0 <= ny < H:
                if grid[ny, nx] == 1 and nd < dist[ny, nx]:
                    dist[ny, nx] = nd
                    queue[tail] = ny * W + nx
                    tail += 1


@njit(cache=True)
def _bfs_from_points(grid, sources):
    H, W = grid.shape
    dist = np.full((H, W), np.inf, dtype=np.float32)
    queue = np.empty(H * W, dtype=np.int32)
    tail = 0
    for k in range(sources.shape[0]):
        x = sources[k, 0]
        y = sources[k, 1]
        if 0 <= x < W and 0 <= y < H and grid[y, x] == 1 and dist[y, x] != 0.0:
            dist[y, x] = 0.0
            queue[tail] = y * W + x
            tail += 1
    _bfs_fill(grid, dist, queue, tail)
    return dist


def bfs_distance_field(grid, sources) -> np.ndarray:
    """Multi-source BFS distance ``float32[H, W]`` (steps to the nearest source).

    ``sources`` is ``int32[K, 2]`` of ``(x, y)``. Sources that are out of the map or not FREE are ignored; cells that are
    not FREE or cannot be reached (and everything, when no source is usable) are ``inf``.
    """
    return _bfs_from_points(_as_grid(grid), _as_points(sources, "sources"))


def goal_distance_field(grid, goal) -> np.ndarray:
    """Distance-to-goal field ``float32[H, W]`` of one goal ``(x, y)``: :func:`bfs_distance_field` with one source."""
    g = np.asarray(goal).reshape(-1)
    if g.size != 2:
        raise ValueError(f"goal must be (x, y), got {goal!r}")
    return _bfs_from_points(_as_grid(grid), np.array([[g[0], g[1]]], dtype=np.int32))


class FieldCache:
    """LRU cache of goal distance fields keyed ``(goal_x, goal_y, grid_version, dyn_version)``.

    Agents that pick the same goal share one field. The caller must bump ``grid_version`` whenever the traversable cells of
    ``grid`` change and ``dyn_version`` whenever the planning overlay changes; a different version is a different key, so
    an older field is never returned for a newer map. Cached fields are read-only views shared between callers (copy
    before modifying). Not thread-safe.
    """

    def __init__(self, capacity: int = 256) -> None:
        if int(capacity) < 1:
            raise ValueError(f"capacity must be >= 1, got {capacity}")
        self.capacity = int(capacity)
        self._entries: "OrderedDict[tuple[int, int, int, int], np.ndarray]" = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def get_or_compute(self, goal, grid, grid_version, dyn_version) -> np.ndarray:
        g = np.asarray(goal).reshape(-1)
        if g.size != 2:
            raise ValueError(f"goal must be (x, y), got {goal!r}")
        key = (int(g[0]), int(g[1]), int(grid_version), int(dyn_version))
        field = self._entries.get(key)
        if field is not None and field.shape == np.shape(grid):
            self._entries.move_to_end(key)
            self._hits += 1
            return field
        self._misses += 1
        field = goal_distance_field(grid, (key[0], key[1]))
        field.flags.writeable = False
        self._entries[key] = field
        self._entries.move_to_end(key)
        while len(self._entries) > self.capacity:
            self._entries.popitem(last=False)
            self._evictions += 1
        return field

    def stats(self) -> dict:
        """``hits``, ``misses``, ``evictions`` (cumulative) plus ``size``, ``capacity`` and ``hit_rate``."""
        total = self._hits + self._misses
        return {
            "hits": self._hits,
            "misses": self._misses,
            "evictions": self._evictions,
            "size": len(self._entries),
            "capacity": self.capacity,
            "hit_rate": (self._hits / total) if total else 0.0,
        }

    def clear(self, reset_stats: bool = True) -> None:
        """Drop every cached field; also zero the counters unless ``reset_stats`` is false."""
        self._entries.clear()
        if reset_stats:
            self._hits = self._misses = self._evictions = 0

    def __len__(self) -> int:
        return len(self._entries)

    def __contains__(self, key) -> bool:
        return tuple(int(k) for k in key) in self._entries


# ---------------------------------------------------------------------------------------------------------------------
# Steepest descent, frontier flow field
# ---------------------------------------------------------------------------------------------------------------------

@njit(cache=True)
def _best_step(field, x, y):
    """Neighbour with the strictly smallest value below ``field[y, x]`` (ties: up, down, left, right); ``(-1, -1)`` if none."""
    H, W = field.shape
    best = field[y, x]
    bx = -1
    by = -1
    for i in range(4):
        nx = x + _DX[i]
        ny = y + _DY[i]
        if 0 <= nx < W and 0 <= ny < H:
            v = field[ny, nx]
            if v < best:
                best = v
                bx = nx
                by = ny
    return bx, by


@njit(cache=True)
def descend_field(field, sx, sy, max_len=-1):
    """Steepest-descent path ``int32[L, 2]`` over a cost field, from ``(sx, sy)`` to a zero of the field.

    Each step goes to the neighbour with the smallest value that is strictly below the current one (ties: up, down, left,
    right). The walk ends where ``field == 0`` or nothing improves; for a start reachable in a BFS field ``L`` is
    ``field[start] + 1``. ``max_len`` caps the number of cells (start included; negative = no cap). A start outside the map
    or with a non-finite value gives an empty ``[0, 2]`` array.
    """
    H, W = field.shape
    if not (0 <= sx < W and 0 <= sy < H) or not np.isfinite(field[sy, sx]) or max_len == 0:
        return np.zeros((0, 2), dtype=np.int32)
    limit = max_len if max_len > 0 else H * W
    n = 1
    x = sx
    y = sy
    while n < limit and field[y, x] != 0:
        bx, by = _best_step(field, x, y)
        if bx < 0:
            break
        x = bx
        y = by
        n += 1
    path = np.empty((n, 2), dtype=np.int32)
    x = sx
    y = sy
    path[0, 0] = x
    path[0, 1] = y
    for i in range(1, n):
        x, y = _best_step(field, x, y)
        path[i, 0] = x
        path[i, 1] = y
    return path


@njit(cache=True)
def _frontier_bfs(grid, mask):
    H, W = grid.shape
    dist = np.full((H, W), np.inf, dtype=np.float32)
    queue = np.empty(H * W, dtype=np.int32)
    tail = 0
    for y in range(H):
        for x in range(W):
            if mask[y, x] and grid[y, x] == 1:
                dist[y, x] = 0.0
                queue[tail] = y * W + x
                tail += 1
    _bfs_fill(grid, dist, queue, tail)
    return dist


def frontier_flow_field(grid, frontier_mask) -> np.ndarray:
    """Distance to the nearest frontier cell, ``float32[H, W]``, from one multi-source BFS shared by all agents.

    ``frontier_mask`` is ``bool[H, W]``. Frontier cells that are not FREE are ignored (they cannot be traversed); cells
    from which no frontier can be reached are ``inf``.
    """
    grid = _as_grid(grid)
    mask = np.ascontiguousarray(frontier_mask, dtype=np.bool_)
    if mask.shape != grid.shape:
        raise ValueError(f"frontier_mask shape {mask.shape} != grid shape {grid.shape}")
    return _frontier_bfs(grid, mask)


@njit(cache=True)
def _frontier_hint(dist, positions):
    n = positions.shape[0]
    H, W = dist.shape
    direction = np.zeros((n, 2), dtype=np.float32)
    d = np.full(n, np.inf, dtype=np.float32)
    for i in range(n):
        x = positions[i, 0]
        y = positions[i, 1]
        if not (0 <= x < W and 0 <= y < H):
            continue
        v = dist[y, x]
        d[i] = v
        if v > 0.0 and v < np.inf:
            bx, by = _best_step(dist, x, y)
            if bx >= 0:
                direction[i, 0] = bx - x
                direction[i, 1] = by - y
    return direction, d


def nearest_frontier_hint(dist, positions) -> tuple[np.ndarray, np.ndarray]:
    """Per-agent frontier hint from a :func:`frontier_flow_field`: ``(dir float32[N, 2], d float32[N])``.

    ``d`` is the field value at the agent (0 on a frontier, ``inf`` if unreachable or outside the map). ``dir`` is the unit
    vector ``(dx, dy)`` of the steepest-descent step (ties: up, down, left, right), or ``(0, 0)`` on a frontier, when
    unreachable, or outside the map.
    """
    dist = np.ascontiguousarray(dist, dtype=np.float32)
    if dist.ndim != 2:
        raise ValueError(f"dist must be 2-D [H, W], got shape {dist.shape}")
    return _frontier_hint(dist, _as_points(positions, "positions"))


# ---------------------------------------------------------------------------------------------------------------------
# Windowed BFS (local observation modes)
# ---------------------------------------------------------------------------------------------------------------------

@njit(cache=True)
def _local_bfs_into(grid, sx, sy, radius, reach, dist, queue):
    """BFS inside the ``(2 * radius + 1)``-wide window centred on the start; ``reach`` / ``dist`` arrive cleared / at inf."""
    H, W = grid.shape
    w = 2 * radius + 1
    if not (0 <= sx < W and 0 <= sy < H) or grid[sy, sx] != 1:
        return
    ox = sx - radius
    oy = sy - radius
    reach[radius, radius] = True
    dist[radius, radius] = 0.0
    queue[0] = radius * w + radius
    head = 0
    tail = 1
    while head < tail:
        c = queue[head]
        head += 1
        cy = c // w
        cx = c - cy * w
        nd = dist[cy, cx] + np.float32(1.0)
        for i in range(4):
            nx = cx + _DX[i]
            ny = cy + _DY[i]
            if 0 <= nx < w and 0 <= ny < w and not reach[ny, nx]:
                mx = ox + nx
                my = oy + ny
                if 0 <= mx < W and 0 <= my < H and grid[my, mx] == 1:
                    reach[ny, nx] = True
                    dist[ny, nx] = nd
                    queue[tail] = ny * w + nx
                    tail += 1


@njit(cache=True)
def local_bfs(grid, sx, sy, radius):
    """BFS restricted to the ``w x w`` window (``w = 2 * radius + 1``) centred on ``(sx, sy)``.

    Returns ``(reach bool[w, w], dist float32[w, w])`` in window coordinates: window cell ``(wx, wy)`` is map cell
    ``(sx - radius + wx, sy - radius + wy)``. Only cells inside both the window and the map are traversable, so a path
    may not leave the window. An unusable start (outside the map or not FREE) gives all-False / all-inf.
    """
    if radius < 0:
        raise ValueError("radius must be >= 0")
    w = 2 * radius + 1
    reach = np.zeros((w, w), dtype=np.bool_)
    dist = np.full((w, w), np.inf, dtype=np.float32)
    queue = np.empty(w * w, dtype=np.int32)
    _local_bfs_into(grid, sx, sy, radius, reach, dist, queue)
    return reach, dist


@njit(parallel=True, cache=True)
def _batch_local_bfs_kernel(grid, starts, radius, reach, dist):
    w = 2 * radius + 1
    for i in prange(starts.shape[0]):
        queue = np.empty(w * w, dtype=np.int32)
        _local_bfs_into(grid, starts[i, 0], starts[i, 1], radius, reach[i], dist[i], queue)


def batch_local_bfs(grid, starts, radius: int) -> tuple[np.ndarray, np.ndarray]:
    """:func:`local_bfs` for ``N`` starts in parallel: ``(reach bool[N, w, w], dist float32[N, w, w])``."""
    radius = int(radius)
    if radius < 0:
        raise ValueError(f"radius must be >= 0, got {radius}")
    grid = _as_grid(grid)
    starts = _as_points(starts, "starts")
    w = 2 * radius + 1
    n = starts.shape[0]
    reach = np.zeros((n, w, w), dtype=np.bool_)
    dist = np.full((n, w, w), np.inf, dtype=np.float32)
    if n:
        _batch_local_bfs_kernel(grid, starts, radius, reach, dist)
    return reach, dist
