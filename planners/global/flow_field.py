"""Flow-field planner: one goal-rooted cost-to-go field per goal, shared by every agent that heads there.

A field is a full Dijkstra sweep from the goal (``dijkstra.field_core``). ``plan`` then walks downhill from the start,
which costs a few neighbour reads per step, so many agents converging on a few goals pay for one sweep per goal instead of
one search per agent. Fields live in an LRU cache keyed on ``(goal cell, id(costmap), costmap.version)``.

Cache rules
- Bump ``costmap.version`` whenever ``costmap.cost`` changes; a new version never hits an old field.
- ``id()`` values can be reused once a costmap is garbage collected, so every entry also keeps a weak reference to the
  costmap it was computed for and only counts as a hit for that very object.
- ``plan_batch`` counts one lookup per *distinct goal* (not per agent).
- ``Path.info`` carries ``cache_hit`` and ``expansions`` (always 0: no per-agent search happens, only a descent).
"""
from __future__ import annotations

import weakref
from collections import OrderedDict
from typing import ClassVar, Optional, Sequence

import numpy as np
from numba import njit, prange

from ..types import Costmap, Path
from .astar import (SQRT2, _DX, _DY, _traversable, check_connectivity, cost_view, is_traversable, resolve_endpoints,
                    single_point_path, snap_endpoint)
from .base import BaseGlobalPlanner
from .dijkstra import compute_field, field_core


@njit(cache=True, parallel=True)
def _fields_batch(cost, W, H, goals, ndir, out):
    """One field per goal, each into its own row of ``out`` (``[G, H*W]``)."""
    for i in prange(goals.shape[0]):
        field_core(cost, W, H, goals[i:i + 1], ndir, out[i])


@njit(cache=True)
def _walk(field, cost, W, H, sx, sy, gx, gy, ndir, out, write):
    """Steepest descent of ``field`` from ``(sx, sy)`` to ``(gx, gy)``.

    Each step goes to the neighbour minimising ``field[v] + step * cost[v]`` (first one in the fixed neighbour order on
    ties), which is exactly the Bellman recurrence the field satisfies. Returns the number of steps, or -1 if the walk
    does not reach the goal (cannot happen on a field of the same costmap). Writes the cells into ``out`` if ``write``.
    """
    limit = W * H
    x = sx
    y = sy
    steps = 0
    if write:
        out[0, 0] = x
        out[0, 1] = y
    while x != gx or y != gy:
        if steps >= limit:
            return -1
        best = np.inf
        bx = -1
        by = -1
        for k in range(ndir):
            nx = x + _DX[k]
            ny = y + _DY[k]
            if nx < 0 or nx >= W or ny < 0 or ny >= H:
                continue
            u = ny * W + nx
            cu = cost[u]
            if not _traversable(cu):
                continue
            if k >= 4:
                if not (_traversable(cost[y * W + nx]) and _traversable(cost[ny * W + x])):
                    continue
                val = field[u] + SQRT2 * np.float64(cu)
            else:
                val = field[u] + np.float64(cu)
            if val < best:
                best = val
                bx = nx
                by = ny
        if bx < 0:
            return -1
        x = bx
        y = by
        steps += 1
        if write:
            out[steps, 0] = x
            out[steps, 1] = y
    return steps


@njit(cache=True)
def descend(field, cost, W, H, sx, sy, gx, gy, ndir):
    """Cells of the downhill walk as ``int32[n, 2]`` (empty on failure)."""
    dummy = np.empty((1, 2), dtype=np.int32)
    steps = _walk(field, cost, W, H, sx, sy, gx, gy, ndir, dummy, False)
    if steps < 0:
        return np.empty((0, 2), dtype=np.int32)
    out = np.empty((steps + 1, 2), dtype=np.int32)
    _walk(field, cost, W, H, sx, sy, gx, gy, ndir, out, True)
    return out


class _Entry:
    __slots__ = ("field", "owner", "shape")

    def __init__(self, field: np.ndarray, costmap: Costmap) -> None:
        self.field = field
        self.owner = weakref.ref(costmap)
        self.shape = field.shape


class FlowFieldPlanner(BaseGlobalPlanner):
    """Goal-keyed cost-to-go fields with an LRU cache.

    ``connectivity``: 4 or 8 (same cost model as :class:`AStarPlanner`). ``capacity``: maximum number of cached fields
    (one ``H * W`` float64 array each). ``heuristic`` is accepted and ignored, so one kwargs dict can configure every grid
    planner through the registry.
    """

    name: ClassVar[str] = "flow_field"
    # Distinct goals handled per parallel sweep; bounds the temporary ``[chunk, H*W]`` float64 block.
    _MAX_CHUNK: ClassVar[int] = 64

    def __init__(self, connectivity: int = 4, capacity: int = 256, heuristic: Optional[str] = None) -> None:
        self.connectivity = check_connectivity(connectivity)
        if int(capacity) < 1:
            raise ValueError(f"capacity must be >= 1, got {capacity!r}")
        self.capacity = int(capacity)
        self._cache: "OrderedDict[tuple, _Entry]" = OrderedDict()
        self._hits = 0
        self._misses = 0
        self._evictions = 0

    def __getstate__(self) -> dict:
        # Entries hold a weak reference to their costmap and are keyed on its id(), so they mean nothing in another
        # process (and weakrefs do not pickle); a copy starts with a cold cache and the same configuration and counters.
        state = self.__dict__.copy()
        state["_cache"] = OrderedDict()
        return state

    # ------------------------------------------------------------------ cache
    @staticmethod
    def _key(cell: tuple[int, int], costmap: Costmap) -> tuple:
        return (cell[0], cell[1], id(costmap), costmap.version)

    def _lookup(self, cell: tuple[int, int], costmap: Costmap) -> Optional[np.ndarray]:
        key = self._key(cell, costmap)
        entry = self._cache.get(key)
        if entry is not None:
            if entry.owner() is costmap and entry.shape == costmap.cost.shape:
                self._cache.move_to_end(key)
                self._hits += 1
                return entry.field
            del self._cache[key]  # id() reused by another costmap
        self._misses += 1
        return None

    def _store(self, cell: tuple[int, int], costmap: Costmap, field: np.ndarray) -> None:
        field.setflags(write=False)
        key = self._key(cell, costmap)
        self._cache[key] = _Entry(field, costmap)
        self._cache.move_to_end(key)
        while len(self._cache) > self.capacity:
            self._cache.popitem(last=False)
            self._evictions += 1

    def _field(self, cell: tuple[int, int], costmap: Costmap) -> tuple[np.ndarray, bool]:
        """Cached (or freshly computed) float64 field of a free goal cell, and whether it was a cache hit."""
        f = self._lookup(cell, costmap)
        if f is not None:
            return f, True
        src = np.array([cell[1] * costmap.width + cell[0]], dtype=np.int64)
        f = compute_field(src, costmap, self.connectivity)
        self._store(cell, costmap, f)
        return f, False

    def cache_stats(self) -> dict:
        """``hits``, ``misses``, ``evictions`` since construction or the last ``reset`` (plus ``size``/``capacity``)."""
        return {"hits": self._hits, "misses": self._misses, "evictions": self._evictions,
                "size": len(self._cache), "capacity": self.capacity}

    def reset(self) -> None:
        """Drop every cached field and zero the statistics."""
        self._cache.clear()
        self._hits = self._misses = self._evictions = 0

    # ------------------------------------------------------------------ fields
    def cost_to_go(self, goal, costmap: Costmap) -> np.ndarray:
        """``float32[H, W]`` field of ``goal`` (cached); equals ``DijkstraPlanner.cost_to_go``."""
        g = snap_endpoint(goal)
        if g is None or not is_traversable(costmap, *g):
            return np.full((costmap.height, costmap.width), np.inf, dtype=np.float32)
        return self._field(g, costmap)[0].astype(np.float32)

    def frontier_field(self, sources, costmap: Costmap) -> np.ndarray:
        """Multi-source ``float32[H, W]`` field: the cheapest cost to reach the nearest source.

        ``sources`` is either a boolean ``[H, W]`` mask (only the ``bool`` dtype and exactly that shape count as a mask) or
        points: a ``[K, 2]`` array of ``(x, y)`` or a ``[K, 3]`` array of poses (the heading is dropped), or a single point
        or pose of shape ``(2,)`` / ``(3,)``. Points are snapped to cells. Blocked, out-of-bounds and non-finite sources
        are ignored; with no usable source the field is all ``inf``. Not cached (source sets vary). Anything else raises
        ``ValueError`` instead of being reinterpreted.
        """
        H, W = costmap.height, costmap.width
        try:
            arr = np.asarray(sources)
            if arr.dtype != np.bool_:
                arr = arr.astype(np.float64)
        except (TypeError, ValueError):
            raise ValueError(f"sources must be a bool [H, W] mask or [K, 2|3] points, got {type(sources).__name__}") from None
        if arr.dtype == np.bool_:
            if arr.shape != (H, W):
                raise ValueError(f"a boolean mask must have shape {(H, W)}, got {arr.shape}")
            flat = np.flatnonzero(arr.reshape(-1)).astype(np.int64)
        else:
            if arr.ndim == 1 and arr.size in (2, 3):
                arr = arr.reshape(1, -1)
            elif arr.size == 0:
                arr = np.zeros((0, 2))
            if arr.ndim != 2 or arr.shape[1] not in (2, 3):
                raise ValueError(f"points must have shape [K, 2] or [K, 3], got {arr.shape}")
            pts = arr[:, :2]
            pts = pts[np.isfinite(pts).all(axis=1)]
            # clip first: it cannot move a point into the grid, and it keeps the integer cast below well defined
            cells = np.floor(np.clip(pts, -2.0, max(H, W) + 2.0) + 0.5).astype(np.int64)
            ok = (cells[:, 0] >= 0) & (cells[:, 0] < W) & (cells[:, 1] >= 0) & (cells[:, 1] < H)
            cells = cells[ok]
            flat = cells[:, 1] * W + cells[:, 0]
        return compute_field(flat, costmap, self.connectivity).astype(np.float32)

    # ------------------------------------------------------------------ planning
    def _path_from(self, field: np.ndarray, cost: np.ndarray, s: tuple, g: tuple, costmap: Costmap, hit: bool) -> Path:
        total = float(field[s[1], s[0]])
        if not np.isfinite(total):
            return Path.failure(start=s, reason="unreachable", expansions=0, cache_hit=hit)
        cells = descend(field.reshape(-1), cost, costmap.width, costmap.height, s[0], s[1], g[0], g[1], self.connectivity)
        if cells.shape[0] == 0:  # pragma: no cover - the field and the costmap disagree
            return Path.failure(start=s, reason="descent_failed", expansions=0, cache_hit=hit)
        return Path(points=cells.astype(np.float64), success=True, cost=total, info={"expansions": 0, "cache_hit": hit})

    def plan(self, start, goal, costmap: Costmap) -> Path:
        s, g, fail = resolve_endpoints(start, goal, costmap)
        if fail is not None:
            return fail
        if s == g:
            return single_point_path(s, expansions=0, cache_hit=False)
        field, hit = self._field(g, costmap)
        return self._path_from(field, cost_view(costmap), s, g, costmap, hit)

    def plan_batch(self, starts: Sequence, goals: Sequence, costmap: Costmap) -> list[Path]:
        """One field per distinct goal (computed in parallel, cached), shared by all agents heading there."""
        if len(starts) != len(goals):
            raise ValueError(f"starts and goals differ in length: {len(starts)} != {len(goals)}")
        B = len(starts)
        results: list[Optional[Path]] = [None] * B
        by_goal: "OrderedDict[tuple, list[tuple[int, tuple]]]" = OrderedDict()
        for i in range(B):
            s, g, fail = resolve_endpoints(starts[i], goals[i], costmap)
            if fail is not None:
                results[i] = fail
            elif s == g:
                results[i] = single_point_path(s, expansions=0, cache_hit=False)
            else:
                by_goal.setdefault(g, []).append((i, s))
        if by_goal:
            cost = cost_view(costmap)
            H, W = costmap.height, costmap.width
            distinct = list(by_goal)
            step = max(1, min(self.capacity, self._MAX_CHUNK))
            for a in range(0, len(distinct), step):
                chunk = distinct[a:a + step]
                fields: dict[tuple, np.ndarray] = {}
                hits: dict[tuple, bool] = {}
                missing: list[tuple] = []
                for g in chunk:
                    f = self._lookup(g, costmap)
                    hits[g] = f is not None
                    if f is None:
                        missing.append(g)
                    else:
                        fields[g] = f
                if missing:
                    self._compute_missing(missing, costmap, cost, fields)
                for g in chunk:
                    for i, s in by_goal[g]:
                        results[i] = self._path_from(fields[g], cost, s, g, costmap, hits[g])
        return results  # type: ignore[return-value]

    def _compute_missing(self, missing: list[tuple], costmap: Costmap, cost: np.ndarray, fields: dict) -> None:
        H, W = costmap.height, costmap.width
        if len(missing) == 1:
            g = missing[0]
            f = compute_field(np.array([g[1] * W + g[0]], dtype=np.int64), costmap, self.connectivity)
            fields[g] = f
        else:
            goals = np.array([g[1] * W + g[0] for g in missing], dtype=np.int64)
            block = np.empty((len(missing), H * W), dtype=np.float64)
            _fields_batch(cost, W, H, goals, self.connectivity, block)
            for j, g in enumerate(missing):
                fields[g] = block[j].reshape(H, W).copy()  # own memory: the cache must not pin the whole block
        for g in missing:
            self._store(g, costmap, fields[g])
