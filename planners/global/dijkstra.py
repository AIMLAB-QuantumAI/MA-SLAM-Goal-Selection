"""Dijkstra planner and the goal-rooted cost-to-go kernel that the flow field reuses.

``plan`` is the same forward search as A* with the heuristic switched off, so both return the same optimal cost.
``cost_to_go`` runs the search backwards from the goal: with the entering-cost model, the price of leaving cell ``u`` for
its neighbour ``v`` is ``step * cost[v]``, hence a popped cell ``v`` relaxes each open neighbour ``u`` with
``d[v] + step * cost[v]``. ``d[u]`` is then exactly what ``plan(u, goal).cost`` would return.
"""
from __future__ import annotations

from typing import ClassVar, Optional

import numpy as np
from numba import njit

from ..types import Costmap
from .astar import SQRT2, _DX, _DY, _GridSearchPlanner, _traversable, cost_view, is_traversable, snap_endpoint


@njit(cache=True)
def field_core(cost, W, H, sources, ndir, d):
    """Multi-source cost-to-go on a flat ``cost[H*W]``; writes the flat float64 field into ``d``.

    ``sources`` are flat cell indices (blocked ones are ignored). Sources have value 0; cells that cannot reach one keep
    ``inf``. Nothing but ``d`` is written, so calls on separate ``d`` rows can run in parallel.

    The queue is an indexed 4-ary heap with decrease-key holding ``(key, cell)`` pairs. Only ``d`` is observable and
    equals the minimum over paths whatever the tie order, so no secondary key is needed here.
    """
    n = W * H
    for i in range(n):
        d[i] = np.inf
    pos = np.full(n, -1, dtype=np.int32)
    hk = np.empty(n)
    hc = np.empty(n, dtype=np.int32)
    hn = 0
    for j in range(sources.shape[0]):
        s = sources[j]
        if s >= 0 and s < n and _traversable(cost[s]) and d[s] != 0.0:
            d[s] = 0.0
            hk[hn] = 0.0
            hc[hn] = s
            pos[s] = hn
            hn += 1
    while hn > 0:
        dv = hk[0]
        v = hc[0]
        pos[v] = -1
        hn -= 1
        if hn > 0:
            lk = hk[hn]
            lc = hc[hn]
            i = 0
            while True:
                c = 4 * i + 1
                if c >= hn:
                    break
                b = c
                bk = hk[c]
                e = min(c + 4, hn)
                for j in range(c + 1, e):
                    if hk[j] < bk:
                        bk = hk[j]
                        b = j
                if bk < lk:
                    hk[i] = bk
                    bc = hc[b]
                    hc[i] = bc
                    pos[bc] = i
                    i = b
                else:
                    break
            hk[i] = lk
            hc[i] = lc
            pos[lc] = i
        x = v % W
        y = v // W
        cv = np.float64(cost[v])
        for k in range(ndir):
            nx = x + _DX[k]
            ny = y + _DY[k]
            if nx < 0 or nx >= W or ny < 0 or ny >= H:
                continue
            u = ny * W + nx
            if not _traversable(cost[u]):
                continue
            if k >= 4:
                if not (_traversable(cost[y * W + nx]) and _traversable(cost[ny * W + x])):
                    continue
                cand = dv + SQRT2 * cv
            else:
                cand = dv + cv
            if cand < d[u]:
                d[u] = cand
                i = pos[u]
                if i < 0:
                    i = hn
                    hn += 1
                while i > 0:
                    p = (i - 1) >> 2
                    if cand < hk[p]:
                        hk[i] = hk[p]
                        pc = hc[p]
                        hc[i] = pc
                        pos[pc] = i
                        i = p
                    else:
                        break
                hk[i] = cand
                hc[i] = u
                pos[u] = i


def compute_field(sources: np.ndarray, costmap: Costmap, connectivity: int) -> np.ndarray:
    """Float64 ``[H, W]`` cost-to-go from flat source indices."""
    H, W = costmap.height, costmap.width
    d = np.empty(H * W, dtype=np.float64)
    field_core(cost_view(costmap), W, H, np.ascontiguousarray(sources, dtype=np.int64), connectivity, d)
    return d.reshape(H, W)


class DijkstraPlanner(_GridSearchPlanner):
    """Uniform-cost search; same interface, options and optimal cost as :class:`AStarPlanner`, plus ``cost_to_go``.

    ``heuristic`` is accepted only so that one kwargs dict can configure every grid planner through the registry; the
    search has no heuristic, so the value is ignored.
    """

    name: ClassVar[str] = "dijkstra"
    _hmode = 0

    def __init__(self, connectivity: int = 4, heuristic: Optional[str] = None) -> None:
        super().__init__(connectivity)

    def cost_to_go(self, goal, costmap: Costmap) -> np.ndarray:
        """``float32[H, W]``: cheapest cost to enter the goal from every cell (the start cell is not charged).

        Blocked cells and cells that cannot reach the goal are ``inf``; an out-of-bounds or blocked goal gives an all-``inf``
        field. On an unweighted 4-connected map this is the BFS distance.
        """
        g = snap_endpoint(goal)
        if g is None or not is_traversable(costmap, *g):
            return np.full((costmap.height, costmap.width), np.inf, dtype=np.float32)
        src = np.array([g[1] * costmap.width + g[0]], dtype=np.int64)
        return compute_field(src, costmap, self.connectivity).astype(np.float32)
