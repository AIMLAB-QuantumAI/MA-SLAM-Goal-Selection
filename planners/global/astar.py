"""A* on a weighted grid costmap (4- or 8-connected), plus the search machinery shared by the other grid planners.

Cost model
- ``costmap.cost[y, x]`` is the price of *entering* that cell. A move onto a cell costs ``cost`` (orthogonal) or
  ``cost * sqrt(2)`` (diagonal); the start cell is never charged.
- A cell is traversable only if ``0 < cost < inf``. ``inf``, NaN, zero and negative values (all outside the documented
  ``cost >= 1`` domain) count as blocked in every planner, so a malformed map cannot make one planner loop or disagree
  with another (the flow-field descent needs strictly positive prices to make progress).
- 8-connectivity forbids corner cutting: a diagonal step needs both orthogonally adjacent cells to be traversable.

Implementation notes
- The open list is an indexed 4-ary heap with decrease-key that stores the sort keys next to the cell ids, so it never
  holds more than ``H * W`` entries. There is no closed set: a cell whose ``g`` improves is pushed again (or moved up), which
  stays correct even for a heuristic that is only admissible, not consistent.
- Heap order is the total order ``(f, h, cell index)``: ties on ``f`` go to the smaller heuristic (deeper node), then to the
  lower flat index. Neighbours are visited in a fixed order, so the result depends on the input only.
- Every search owns its scratch arrays, which is what lets ``plan_batch`` run searches under ``prange`` with results
  identical to sequential ``plan`` calls, whatever the thread count.
"""
from __future__ import annotations

import math
from typing import ClassVar, Optional, Sequence

import numpy as np
from numba import njit, prange

from ..types import Costmap, Path, as_point, snap_to_cell
from .base import BaseGlobalPlanner

SQRT2 = math.sqrt(2.0)

# Neighbour offsets: four orthogonal first, then the four diagonals (used only when connectivity == 8).
_DX = np.array([0, 1, 0, -1, 1, 1, -1, -1], dtype=np.int64)
_DY = np.array([-1, 0, 1, 0, -1, 1, 1, -1], dtype=np.int64)

HEURISTIC_CODES = {"none": 0, "manhattan": 1, "octile": 2, "euclid": 3}


@njit(cache=True)
def _heuristic(x, y, gx, gy, hmode, hscale):
    dx = abs(x - gx)
    dy = abs(y - gy)
    if hmode == 0:
        return 0.0
    if hmode == 1:
        return hscale * (dx + dy)
    if hmode == 2:
        lo = min(dx, dy)
        return hscale * ((dx + dy - 2 * lo) + SQRT2 * lo)
    return hscale * math.sqrt(float(dx * dx + dy * dy))


@njit(cache=True, inline="always")
def _traversable(c):
    """Kernel-side cell test: ``0 < c < inf`` (NaN, ``-inf``, zero and negative prices are blocked)."""
    return c > 0.0 and c < np.inf


@njit(cache=True)
def min_positive_cost_scale(cost):
    """``min(1, cheapest traversable cost)``: scales the heuristic so it stays admissible if a map has costs below 1."""
    lo = 1.0
    for i in range(cost.shape[0]):
        c = cost[i]
        if _traversable(c) and c < lo:
            lo = c
    return lo


@njit(cache=True, inline="always")
def _before(fa, ha, ca, fb, hb, cb):
    """Heap order ``(f, h, cell)``: does entry a precede entry b?"""
    if fa != fb:
        return fa < fb
    if ha != hb:
        return ha < hb
    return ca < cb


@njit(cache=True)
def _astar_core(cost, W, H, sx, sy, gx, gy, ndir, hmode, hscale, parent):
    """One search on a flat ``cost[H*W]``. Fills ``parent`` (predecessor flat index, -1 = none).

    Returns ``(found, expansions, cost of the path)``; ``expansions`` counts popped cells, the start and the goal included.
    ``hmode == 0`` is plain Dijkstra with an early exit.
    """
    n = W * H
    g = np.full(n, np.inf)
    pos = np.full(n, -1, dtype=np.int32)      # heap slot of a cell, -1 when it is not queued
    hf = np.empty(n)                          # heap slots: f, h, cell
    hh = np.empty(n)
    hc = np.empty(n, dtype=np.int32)
    for i in range(n):
        parent[i] = -1

    s = sy * W + sx
    t = gy * W + gx
    g[s] = 0.0
    h0 = _heuristic(sx, sy, gx, gy, hmode, hscale)
    hf[0] = h0
    hh[0] = h0
    hc[0] = s
    pos[s] = 0
    hn = 1

    expansions = 0
    found = False
    while hn > 0:
        v = hc[0]
        pos[v] = -1
        hn -= 1
        if hn > 0:                            # sift the last entry down from the root
            lf = hf[hn]
            lh = hh[hn]
            lc = hc[hn]
            i = 0
            while True:
                c = 4 * i + 1
                if c >= hn:
                    break
                b = c
                e = min(c + 4, hn)
                for j in range(c + 1, e):
                    if _before(hf[j], hh[j], hc[j], hf[b], hh[b], hc[b]):
                        b = j
                if _before(hf[b], hh[b], hc[b], lf, lh, lc):
                    hf[i] = hf[b]
                    hh[i] = hh[b]
                    bc = hc[b]
                    hc[i] = bc
                    pos[bc] = i
                    i = b
                else:
                    break
            hf[i] = lf
            hh[i] = lh
            hc[i] = lc
            pos[lc] = i
        expansions += 1
        if v == t:
            found = True
            break
        x = v % W
        y = v // W
        gv = g[v]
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
                # no corner cutting: both cells the diagonal squeezes between must be open
                if not (_traversable(cost[y * W + nx]) and _traversable(cost[ny * W + x])):
                    continue
                ng = gv + SQRT2 * np.float64(cu)
            else:
                ng = gv + np.float64(cu)
            if ng < g[u]:
                g[u] = ng
                parent[u] = v
                nh = _heuristic(nx, ny, gx, gy, hmode, hscale)
                nf = ng + nh
                i = pos[u]
                if i < 0:
                    i = hn
                    hn += 1
                while i > 0:                  # insert or decrease-key: sift up
                    p = (i - 1) >> 2
                    if _before(nf, nh, u, hf[p], hh[p], hc[p]):
                        hf[i] = hf[p]
                        hh[i] = hh[p]
                        pc = hc[p]
                        hc[i] = pc
                        pos[pc] = i
                        i = p
                    else:
                        break
                hf[i] = nf
                hh[i] = nh
                hc[i] = u
                pos[u] = i
    return found, expansions, g[t]


@njit(cache=True, parallel=True)
def _astar_batch(cost, W, H, sxs, sys_, gxs, gys, ndir, hmode, hscale, parent_buf, found, expansions, totals):
    """Independent searches, one per row; every row writes only to its own outputs."""
    for i in prange(sxs.shape[0]):
        f, e, c = _astar_core(cost, W, H, sxs[i], sys_[i], gxs[i], gys[i], ndir, hmode, hscale, parent_buf[i])
        found[i] = f
        expansions[i] = e
        totals[i] = c


@njit(cache=True)
def trace_path(parent, t, W):
    """Cells ``[(x, y), ...]`` from the root of the ``parent`` tree to flat cell ``t``."""
    n = 0
    c = t
    while c != -1:
        n += 1
        c = parent[c]
    out = np.empty((n, 2), dtype=np.int32)
    c = t
    for i in range(n - 1, -1, -1):
        out[i, 0] = c % W
        out[i, 1] = c // W
        c = parent[c]
    return out


# --------------------------------------------------------------------------------------------------------------------
# Endpoint handling shared by all grid planners
# --------------------------------------------------------------------------------------------------------------------
def snap_endpoint(p) -> Optional[tuple[int, int]]:
    """Nearest cell of a point/pose, or ``None`` for malformed or non-finite input."""
    try:
        a = as_point(p)
    except (TypeError, ValueError):
        return None
    if not np.all(np.isfinite(a)):
        return None
    return snap_to_cell(a)


def is_traversable(costmap: Costmap, x: int, y: int) -> bool:
    """Host-side twin of the kernel test: in bounds and ``0 < cost < inf`` (stricter than ``Costmap.is_free``)."""
    return costmap.in_bounds(x, y) and 0.0 < float(costmap.cost[y, x]) < math.inf


def cost_view(costmap: Costmap) -> np.ndarray:
    """Flat float32 view of the costmap (no copy for a well-formed map); the planners only read it."""
    return np.ascontiguousarray(costmap.cost, dtype=np.float32).reshape(-1)


def resolve_endpoints(start, goal, costmap: Costmap):
    """Snap and validate ``start``/``goal``. Returns ``(s, g, failure)``; ``failure`` is a ``Path`` or ``None``."""
    s = snap_endpoint(start)
    if s is None:
        return None, None, Path.failure(reason="invalid_start", expansions=0)
    g = snap_endpoint(goal)
    if not costmap.in_bounds(*s):
        return s, g, Path.failure(start=s, reason="start_out_of_bounds", expansions=0)
    if not is_traversable(costmap, *s):
        return s, g, Path.failure(start=s, reason="start_blocked", expansions=0)
    if g is None:
        return s, g, Path.failure(start=s, reason="invalid_goal", expansions=0)
    if not costmap.in_bounds(*g):
        return s, g, Path.failure(start=s, reason="goal_out_of_bounds", expansions=0)
    if not is_traversable(costmap, *g):
        return s, g, Path.failure(start=s, reason="goal_blocked", expansions=0)
    return s, g, None


def single_point_path(cell: tuple[int, int], **info) -> Path:
    return Path(points=[[cell[0], cell[1]]], success=True, cost=0.0, info=dict(info))


def check_connectivity(connectivity: int) -> int:
    if connectivity not in (4, 8):
        raise ValueError(f"connectivity must be 4 or 8, got {connectivity!r}")
    return int(connectivity)


# --------------------------------------------------------------------------------------------------------------------
# Planners
# --------------------------------------------------------------------------------------------------------------------
class _GridSearchPlanner(BaseGlobalPlanner):
    """Forward best-first search on the grid; subclasses choose the heuristic (``0`` = none, i.e. Dijkstra)."""

    _hmode: int = 0
    # Upper bound on the parent-array memory of one parallel chunk in ``plan_batch``.
    _BATCH_BYTES: ClassVar[int] = 32 << 20

    def __init__(self, connectivity: int = 4) -> None:
        self.connectivity = check_connectivity(connectivity)

    def _heuristic_scale(self, cost: np.ndarray) -> float:
        return float(min_positive_cost_scale(cost)) if self._hmode else 1.0

    def _finish(self, parent: np.ndarray, t: int, W: int, total: float, expansions: int) -> Path:
        pts = trace_path(parent, t, W).astype(np.float64)
        return Path(points=pts, success=True, cost=float(total), info={"expansions": int(expansions)})

    def plan(self, start, goal, costmap: Costmap) -> Path:
        s, g, fail = resolve_endpoints(start, goal, costmap)
        if fail is not None:
            return fail
        if s == g:
            return single_point_path(s, expansions=0)
        cost = cost_view(costmap)
        H, W = costmap.height, costmap.width
        parent = np.empty(W * H, dtype=np.int32)
        found, expansions, total = _astar_core(cost, W, H, s[0], s[1], g[0], g[1], self.connectivity,
                                               self._hmode, self._heuristic_scale(cost), parent)
        if not found:
            return Path.failure(start=s, reason="unreachable", expansions=int(expansions))
        return self._finish(parent, g[1] * W + g[0], W, total, expansions)

    def plan_batch(self, starts: Sequence, goals: Sequence, costmap: Costmap) -> list[Path]:
        """Independent searches run in parallel; every result equals the sequential ``plan`` result."""
        if len(starts) != len(goals):
            raise ValueError(f"starts and goals differ in length: {len(starts)} != {len(goals)}")
        B = len(starts)
        results: list[Optional[Path]] = [None] * B
        todo: list[int] = []
        cells: list[tuple] = []
        for i in range(B):
            s, g, fail = resolve_endpoints(starts[i], goals[i], costmap)
            if fail is not None:
                results[i] = fail
            elif s == g:
                results[i] = single_point_path(s, expansions=0)
            else:
                todo.append(i)
                cells.append((s[0], s[1], g[0], g[1]))
        if todo:
            self._search_many(todo, np.asarray(cells, dtype=np.int64).reshape(-1, 4), costmap, results)
        return results  # type: ignore[return-value]

    def _search_many(self, todo: list[int], cells: np.ndarray, costmap: Costmap, results: list) -> None:
        cost = cost_view(costmap)
        H, W = costmap.height, costmap.width
        hscale = self._heuristic_scale(cost)
        chunk = max(1, min(len(todo), self._BATCH_BYTES // (4 * W * H)))
        for a in range(0, len(todo), chunk):
            idx = todo[a:a + chunk]
            c = np.ascontiguousarray(cells[a:a + chunk])
            m = len(idx)
            parent_buf = np.empty((m, W * H), dtype=np.int32)
            found = np.zeros(m, dtype=np.bool_)
            expansions = np.zeros(m, dtype=np.int64)
            totals = np.zeros(m, dtype=np.float64)
            if m == 1:
                f, e, t = _astar_core(cost, W, H, c[0, 0], c[0, 1], c[0, 2], c[0, 3], self.connectivity,
                                      self._hmode, hscale, parent_buf[0])
                found[0], expansions[0], totals[0] = f, e, t
            else:
                _astar_batch(cost, W, H, np.ascontiguousarray(c[:, 0]), np.ascontiguousarray(c[:, 1]),
                             np.ascontiguousarray(c[:, 2]), np.ascontiguousarray(c[:, 3]), self.connectivity,
                             self._hmode, hscale, parent_buf, found, expansions, totals)
            for j, i in enumerate(idx):
                if found[j]:
                    results[i] = self._finish(parent_buf[j], int(c[j, 3]) * W + int(c[j, 2]), W, totals[j],
                                              expansions[j])
                else:
                    results[i] = Path.failure(start=(int(c[j, 0]), int(c[j, 1])), reason="unreachable",
                                              expansions=int(expansions[j]))


class AStarPlanner(_GridSearchPlanner):
    """A* with a Numba core.

    ``connectivity``: 4 (default) or 8 (diagonals cost ``sqrt(2) * cost``, no corner cutting).
    ``heuristic``: ``"manhattan"`` | ``"octile"`` | ``"euclid"``; default matches the connectivity (manhattan for 4,
    octile for 8). Manhattan is inadmissible with 8-connectivity and is rejected. All heuristics are scaled by
    ``min(1, cheapest traversable cost)``, so they stay admissible on the documented ``cost >= 1`` maps and beyond.
    """

    name: ClassVar[str] = "astar"

    def __init__(self, connectivity: int = 4, heuristic: Optional[str] = None) -> None:
        super().__init__(connectivity)
        if heuristic is None:
            heuristic = "manhattan" if self.connectivity == 4 else "octile"
        if heuristic not in ("manhattan", "octile", "euclid"):
            raise ValueError(f"heuristic must be 'manhattan', 'octile' or 'euclid', got {heuristic!r}")
        if heuristic == "manhattan" and self.connectivity == 8:
            raise ValueError("manhattan is not admissible with 8-connectivity; use 'octile' or 'euclid'")
        self.heuristic = heuristic
        self._hmode = HEURISTIC_CODES[heuristic]
