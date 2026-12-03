"""Conflict-Based Search (Sharon et al. 2015) for optimal multi-agent path finding on a grid.

Problem model of ``plan_multi``
- 4-connected grid, unit cost per move; ``costmap.cost`` is only a free/blocked mask (finite = free). Time is discrete.
  Every step an agent moves to a 4-neighbour or waits, and waiting costs as much as moving.
- Conflicts are vertex conflicts (two agents in the same cell at the same time) and edge conflicts (two agents swap cells
  in one step). An agent that reached its goal stays there for good, and that occupation is a conflict source like any
  other: other agents may neither pass through the goal cell later nor wait on it.
- The objective is the optimal sum of costs. The cost of an agent is the time step from which it stays on its goal for
  good; an agent that touches its goal, leaves it and comes back pays for the whole trip.
- Endpoints are snapped to cells. Blocked or out-of-bounds endpoints and duplicate starts or duplicate goals raise
  ``ValueError`` (a start may coincide with another agent's goal). An agent that cannot reach its goal at all makes the
  instance unsolvable: ``None`` with ``last_info["reason"] == "unreachable"``.

Path convention
- Every agent gets its own ``Path`` with one row per time step from ``t = 0`` to its arrival ``T``: ``points[t]`` is the
  centre of the cell occupied at step ``t``, so consecutive rows are equal when the agent waits, ``points[0]`` is the
  start and ``points[-1]`` the goal. The paths are NOT padded to a common length; after row ``T`` the agent is understood
  to stay on ``points[-1]``. ``Path.cost`` is ``T`` (so the sum of ``cost`` is the sum of costs), ``Path.info`` carries
  ``agent``, ``arrival`` and ``moves`` (non-wait steps). A start equal to the goal gives one row and cost 0.

Algorithm
- Standard (disjunctive) splitting: a vertex conflict ``(a, b, cell, t)`` yields the children "a avoids ``cell`` at ``t``"
  and "b avoids ``cell`` at ``t``"; an edge conflict yields "a does not take ``u -> v`` at ``t``" and the mirrored child
  for b. The high level is best-first on ``(sum of costs, number of conflicts)``.
- Conflict choice: the earliest conflict of each of up to 8 conflicting agent pairs is looked ahead (both children are
  planned). A cardinal conflict (both children cost more) is split first, otherwise the one with the most cost increases.
  A child that keeps the cost and has fewer conflicts replaces the node's paths in place (bypass) and the node is examined
  again without branching. Both keep the search optimal and complete.
- The low level is a space-time A* in Numba with the exact BFS distance to the goal as heuristic. Among equal ``f`` it
  prefers paths with fewer conflicts against the other agents' current paths (a conflict-avoidance tie-break that keeps
  the search optimal). The goal test requires no vertex constraint on the goal cell at or after the arrival time. The time
  horizon is ``latest constraint + own shortest distance + min(free cells, 4 (H + W) + 16)``, which is complete for maps
  up to that many free cells; states beyond it are treated as unreachable.
- CBS does not scale to dozens of agents and, on an unsolvable instance (two agents that must swap in a corridor without
  a side pocket, say), keeps splitting until a limit is hit. ``max_expansions`` (default 20000) and ``max_time`` seconds
  (default 10) end the search; ``plan_multi`` then returns ``None`` and ``last_info["reason"]`` is ``"max_expansions"`` or
  ``"max_time"``.

``plan`` is a single-agent A* on the costmap (4-connected, ``cost`` is the price of entering a cell, so weights are honoured
there, unlike in ``plan_multi``). Its ``Path.cost`` is the sum of entering costs.
"""
from __future__ import annotations

import heapq
import time
from typing import ClassVar, Optional, Sequence

import numpy as np
from numba import njit, types
from numba.typed import Dict

from ..types import Costmap, Path, as_point, snap_to_cell
from .base import BaseGlobalPlanner

_INF = 1 << 28
_DX = np.array([1, -1, 0, 0], dtype=np.int64)
_DY = np.array([0, 0, 1, -1], dtype=np.int64)
_TBITS = 21                       # time / f / conflict fields of the packed low-level priority
_TMASK = (1 << _TBITS) - 1


# --------------------------------------------------------------------------------------------------------------------
# Weighted single-agent A* (used by ``plan``)
# --------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _less3(f1, h1, i1, f2, h2, i2):
    if f1 != f2:
        return f1 < f2
    if h1 != h2:
        return h1 < h2
    return i1 < i2


@njit(cache=True)
def _push3(hf, hh, hi, size, f, h, i):
    k = size
    while k > 0:
        p = (k - 1) >> 1
        if _less3(f, h, i, hf[p], hh[p], hi[p]):
            hf[k] = hf[p]
            hh[k] = hh[p]
            hi[k] = hi[p]
            k = p
        else:
            break
    hf[k] = f
    hh[k] = h
    hi[k] = i
    return size + 1


@njit(cache=True)
def _pop3(hf, hh, hi, size):
    f0 = hf[0]
    h0 = hh[0]
    i0 = hi[0]
    size -= 1
    f = hf[size]
    h = hh[size]
    i = hi[size]
    k = 0
    while True:
        c = 2 * k + 1
        if c >= size:
            break
        if c + 1 < size and _less3(hf[c + 1], hh[c + 1], hi[c + 1], hf[c], hh[c], hi[c]):
            c += 1
        if _less3(hf[c], hh[c], hi[c], f, h, i):
            hf[k] = hf[c]
            hh[k] = hh[c]
            hi[k] = hi[c]
            k = c
        else:
            break
    if size > 0:
        hf[k] = f
        hh[k] = h
        hi[k] = i
    return f0, h0, i0, size


@njit(cache=True)
def _astar_weighted(cost, sx, sy, gx, gy, hscale):
    """Lazy-deletion A* on the entering-cost grid; returns the cell indices of the path (empty if unreachable)."""
    h_, w_ = cost.shape
    n = h_ * w_
    g = np.full(n, np.inf)
    par = np.full(n, -1, np.int64)
    done = np.zeros(n, np.bool_)
    cap = 4 * n + 4
    hf = np.empty(cap)
    hh = np.empty(cap)
    hi = np.empty(cap, np.int64)
    s = sy * w_ + sx
    t = gy * w_ + gx
    g[s] = 0.0
    h0 = hscale * (abs(sx - gx) + abs(sy - gy))
    size = _push3(hf, hh, hi, 0, h0, h0, s)
    found = False
    while size > 0:
        _f, _h, u, size = _pop3(hf, hh, hi, size)
        if done[u]:
            continue
        done[u] = True
        if u == t:
            found = True
            break
        ux = u % w_
        uy = u // w_
        for d in range(4):
            vx = ux + _DX[d]
            vy = uy + _DY[d]
            if vx < 0 or vx >= w_ or vy < 0 or vy >= h_:
                continue
            c = cost[vy, vx]
            if not np.isfinite(c):
                continue
            v = vy * w_ + vx
            if done[v]:
                continue
            ng = g[u] + c
            if ng < g[v]:
                g[v] = ng
                par[v] = u
                hv = hscale * (abs(vx - gx) + abs(vy - gy))
                size = _push3(hf, hh, hi, size, ng + hv, hv, v)
    if not found:
        return np.empty(0, np.int64)
    length = 1
    u = t
    while u != s:
        u = par[u]
        length += 1
    out = np.empty(length, np.int64)
    u = t
    for k in range(length - 1, -1, -1):
        out[k] = u
        u = par[u]
    return out


# --------------------------------------------------------------------------------------------------------------------
# CBS low level
# --------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _bfs_dist(free, w, h, goal):
    """Unit-cost distance from every cell to ``goal`` on the 4-connected free grid (``_INF`` if unreachable)."""
    n = w * h
    dist = np.full(n, _INF, np.int32)
    queue = np.empty(n, np.int64)
    head = 0
    tail = 0
    dist[goal] = 0
    queue[tail] = goal
    tail += 1
    while head < tail:
        u = queue[head]
        head += 1
        ux = u % w
        uy = u // w
        for d in range(4):
            vx = ux + _DX[d]
            vy = uy + _DY[d]
            if vx < 0 or vx >= w or vy < 0 or vy >= h:
                continue
            v = vy * w + vx
            if free[v] and dist[v] == _INF:
                dist[v] = dist[u] + 1
                queue[tail] = v
                tail += 1
    return dist


@njit(cache=True)
def _grow_i64(a):
    b = np.empty(2 * a.shape[0], np.int64)
    b[:a.shape[0]] = a
    return b


@njit(cache=True)
def _has_key(ckeys, key):
    i = np.searchsorted(ckeys, key)
    return i < ckeys.shape[0] and ckeys[i] == key


@njit(cache=True)
def _low_level(free, w, h, start, goal, hgoal, ckeys, goal_block, pos, agent, horizon):
    """Space-time A* for one agent.

    ``ckeys`` (sorted int64) encodes the agent's constraints: vertex ``((t * N + cell) << 3)``, edge ``((t * N + cell) << 3)
    | (1 + direction)`` for the move that leaves ``cell`` at time ``t``. ``pos[b, t]`` are the other agents' padded paths
    (``-1`` rows are ignored) and only feed the tie-break. Returns ``(cells per time step, expanded states)``; the array
    is empty when no path exists within ``horizon``.
    """
    n_cells = w * h
    n_ag = pos.shape[0]
    last = pos.shape[1] - 1
    cap = 256
    ncell = np.empty(cap, np.int64)
    nt = np.empty(cap, np.int64)
    npar = np.empty(cap, np.int64)
    nconf = np.empty(cap, np.int64)
    hk = np.empty(cap, np.int64)
    hid = np.empty(cap, np.int64)
    closed = Dict.empty(key_type=types.int64, value_type=types.int8)

    ncount = 1
    ncell[0] = start
    nt[0] = 0
    npar[0] = -1
    nconf[0] = 0
    hs = np.int64(hgoal[start])
    hk[0] = (hs << (2 * _TBITS)) | _TMASK
    hid[0] = 0
    hsize = 1
    expanded = 0
    while hsize > 0:
        # pop the smallest (key, id)
        u = hid[0]
        hsize -= 1
        k_last = hk[hsize]
        i_last = hid[hsize]
        k = 0
        while True:
            c = 2 * k + 1
            if c >= hsize:
                break
            if c + 1 < hsize and (hk[c + 1] < hk[c] or (hk[c + 1] == hk[c] and hid[c + 1] < hid[c])):
                c += 1
            if hk[c] < k_last or (hk[c] == k_last and hid[c] < i_last):
                hk[k] = hk[c]
                hid[k] = hid[c]
                k = c
            else:
                break
        if hsize > 0:
            hk[k] = k_last
            hid[k] = i_last

        cell = ncell[u]
        t = nt[u]
        skey = t * n_cells + cell
        if skey in closed:
            continue
        closed[skey] = np.int8(1)
        expanded += 1
        if cell == goal and t > goal_block:
            out = np.empty(t + 1, np.int64)
            v = u
            for j in range(t, -1, -1):
                out[j] = ncell[v]
                v = npar[v]
            return out, expanded
        t2 = t + 1
        if t2 > horizon:
            continue
        cx = cell % w
        cy = cell // w
        for m in range(5):
            if m == 0:
                c2 = cell
            else:
                nx = cx + _DX[m - 1]
                ny = cy + _DY[m - 1]
                if nx < 0 or nx >= w or ny < 0 or ny >= h:
                    continue
                c2 = ny * w + nx
                if not free[c2]:
                    continue
            if t2 + hgoal[c2] > horizon:
                continue
            if _has_key(ckeys, (t2 * n_cells + c2) << 3):
                continue
            if m > 0 and _has_key(ckeys, ((t * n_cells + cell) << 3) | m):
                continue
            conf = nconf[u]
            for b in range(n_ag):
                if b == agent:
                    continue
                p2 = pos[b, min(t2, last)]
                if p2 == c2:
                    conf += 1
                elif m > 0 and p2 == cell and pos[b, min(t, last)] == c2:
                    conf += 1
            if ncount == cap:
                ncell = _grow_i64(ncell)
                nt = _grow_i64(nt)
                npar = _grow_i64(npar)
                nconf = _grow_i64(nconf)
                hk = _grow_i64(hk)
                hid = _grow_i64(hid)
                cap *= 2
            j = ncount
            ncount += 1
            ncell[j] = c2
            nt[j] = t2
            npar[j] = u
            nconf[j] = conf
            key = ((t2 + hgoal[c2]) << (2 * _TBITS)) | (min(conf, _TMASK) << _TBITS) | (_TMASK - t2)
            # push
            k = hsize
            hsize += 1
            while k > 0:
                p = (k - 1) >> 1
                if key < hk[p] or (key == hk[p] and j < hid[p]):
                    hk[k] = hk[p]
                    hid[k] = hid[p]
                    k = p
                else:
                    break
            hk[k] = key
            hid[k] = j
    return np.empty(0, np.int64), expanded


@njit(cache=True)
def _conflicts(pos):
    """Number of conflicts of the padded joint plan and, per agent pair ``a < b``, its earliest one.

    ``first[a, b] = (kind, t, c1, c2)``: ``kind`` 0 is a vertex conflict at cell ``c1`` (``c2 == c1``), ``kind`` 1 an edge
    conflict where ``a`` moves ``c1 -> c2`` during ``t -> t + 1`` and ``b`` moves ``c2 -> c1``; ``kind`` is -1 for a pair
    without conflict.
    """
    n, length = pos.shape
    first = np.full((n, n, 4), -1, np.int64)
    count = 0
    for t in range(length):
        for a in range(n):
            for b in range(a + 1, n):
                if pos[a, t] == pos[b, t]:
                    if first[a, b, 0] < 0:
                        first[a, b, 0] = 0
                        first[a, b, 1] = t
                        first[a, b, 2] = pos[a, t]
                        first[a, b, 3] = pos[a, t]
                    count += 1
                elif t + 1 < length and pos[a, t] == pos[b, t + 1] and pos[a, t + 1] == pos[b, t]:
                    if first[a, b, 0] < 0:
                        first[a, b, 0] = 1
                        first[a, b, 1] = t
                        first[a, b, 2] = pos[a, t]
                        first[a, b, 3] = pos[a, t + 1]
                    count += 1
    return count, first


# --------------------------------------------------------------------------------------------------------------------
# Planner
# --------------------------------------------------------------------------------------------------------------------
class _Node:
    __slots__ = ("cost", "count", "first", "pos", "lens", "keys", "gblock", "tmax")

    def __init__(self, cost, conflicts, pos, lens, keys, gblock, tmax):
        self.cost = cost          # sum of costs
        self.count, self.first = conflicts   # ``_conflicts`` of the joint plan
        self.pos = pos            # int32 [n, L], each row padded with the agent's final cell
        self.lens = lens          # path length in rows (arrival time + 1)
        self.keys = keys          # per agent: tuple of constraint keys
        self.gblock = gblock      # per agent: last time the goal cell is forbidden (-1: never)
        self.tmax = tmax          # per agent: latest constraint time


class CBSPlanner(BaseGlobalPlanner):
    """Optimal multi-agent path finding by Conflict-Based Search; see the module docstring for the exact model.

    ``plan(start, goal, costmap)`` is a single-agent A*; ``plan_multi(starts, goals, costmap, max_expansions=None,
    max_time=None)`` returns one ``Path`` per agent (own length, see the module docstring) or ``None`` when the instance is
    unsolvable or a limit is hit. ``last_info`` describes the latest ``plan_multi`` call.
    """

    name: ClassVar[str] = "cbs"

    def __init__(self, max_expansions: int = 20000, max_time: float = 10.0) -> None:
        if int(max_expansions) < 0:
            raise ValueError(f"max_expansions must be >= 0, got {max_expansions}")
        if not max_time > 0.0:
            raise ValueError(f"max_time must be positive, got {max_time}")
        self.max_expansions = int(max_expansions)
        self.max_time = float(max_time)
        self.last_info: dict = {}

    def reset(self) -> None:
        self.last_info = {}

    # -- single agent -----------------------------------------------------------------------------------------------
    def plan(self, start, goal, costmap: Costmap) -> Path:
        s = as_point(start)
        g = as_point(goal)
        if not (np.all(np.isfinite(s)) and np.all(np.isfinite(g))):
            return Path.failure(start=None, reason="invalid_endpoint", planner=self.name)
        sc = snap_to_cell(s)
        gc = snap_to_cell(g)
        start_pt = (float(sc[0]), float(sc[1]))
        for label, cell in (("start", sc), ("goal", gc)):
            if not costmap.in_bounds(*cell):
                return Path.failure(start=start_pt, reason=f"{label}_out_of_bounds", planner=self.name)
            if not costmap.is_free(*cell):
                return Path.failure(start=start_pt, reason=f"{label}_blocked", planner=self.name)
        cost = np.ascontiguousarray(costmap.cost, dtype=np.float32)
        finite = cost[np.isfinite(cost)]
        hscale = min(1.0, float(finite.min())) if finite.size else 1.0
        cells = _astar_weighted(cost, sc[0], sc[1], gc[0], gc[1], hscale)
        if cells.size == 0:
            return Path.failure(start=start_pt, reason="no_path", planner=self.name)
        w = cost.shape[1]
        pts = np.column_stack([cells % w, cells // w]).astype(np.float64)
        total = float(cost[cells[1:] // w, cells[1:] % w].astype(np.float64).sum())
        return Path(points=pts, success=True, cost=total, info={"planner": self.name})

    # -- multi agent -------------------------------------------------------------------------------------------------
    def plan_multi(self, starts: Sequence, goals: Sequence, costmap: Costmap, max_expansions: Optional[int] = None,
                   max_time: Optional[float] = None) -> Optional[list[Path]]:
        t_begin = time.perf_counter()
        max_exp = self.max_expansions if max_expansions is None else int(max_expansions)
        max_sec = self.max_time if max_time is None else float(max_time)
        if len(starts) != len(goals):
            raise ValueError(f"starts and goals differ in length: {len(starts)} != {len(goals)}")
        n = len(starts)
        h, w = costmap.height, costmap.width
        n_cells = h * w
        free2d = np.isfinite(costmap.cost)
        free = np.ascontiguousarray(free2d.reshape(-1))
        s_cells = self._endpoint_cells(starts, "start", costmap)
        g_cells = self._endpoint_cells(goals, "goal", costmap)
        for label, cells in (("start", s_cells), ("goal", g_cells)):
            seen: dict[int, int] = {}
            for a, c in enumerate(cells):
                if c in seen:
                    raise ValueError(f"agents {seen[c]} and {a} share the same {label} cell ({c % w}, {c // w})")
                seen[c] = a

        stats = {"num_agents": n, "expansions": 0, "generated": 0, "bypasses": 0, "low_level_calls": 0,
                 "low_level_states": 0}

        def finish(paths, reason):
            stats["elapsed_s"] = time.perf_counter() - t_begin
            stats["reason"] = reason
            stats["solved"] = paths is not None
            self.last_info = stats
            return paths

        if n == 0:
            stats.update(sum_of_costs=0, makespan=0)
            return finish([], None)

        hgoal = [_bfs_dist(free, w, h, g) for g in g_cells]
        for a in range(n):
            if hgoal[a][s_cells[a]] >= _INF:
                stats["unreachable_agent"] = a
                return finish(None, "unreachable")
        slack = min(int(free.sum()), 4 * (h + w) + 16)

        def low_level(a, keys, gblock, tmax, pos):
            horizon = min(tmax + int(hgoal[a][s_cells[a]]) + slack, _TMASK - 1)
            ckeys = np.sort(np.fromiter(keys, dtype=np.int64, count=len(keys)))
            stats["low_level_calls"] += 1
            path, expanded = _low_level(free, w, h, s_cells[a], g_cells[a], hgoal[a], ckeys, gblock, pos, a, horizon)
            stats["low_level_states"] += int(expanded)
            return path if path.size else None

        def pad(paths):
            length = max(len(p) for p in paths)
            pos = np.empty((n, length), np.int32)
            for a, p in enumerate(paths):
                pos[a, :len(p)] = p
                pos[a, len(p):] = p[-1]
            return pos

        no_others = np.full((n, 1), -1, np.int32)
        root_paths = []
        for a in range(n):
            p = low_level(a, (), -1, -1, no_others)
            if p is None:
                stats["unreachable_agent"] = a
                return finish(None, "unreachable")
            root_paths.append(p)
        pos = pad(root_paths)
        lens = np.array([len(p) for p in root_paths], np.int64)
        root = _Node(int(lens.sum()) - n, _conflicts(pos), pos, lens, [()] * n, [-1] * n, [-1] * n)

        def make_child(node, agent, key, vertex_cell, ct):
            """Child of ``node`` with one more constraint on ``agent``; None if the agent then has no path."""
            keys = node.keys[agent] + (key,)
            gblock = node.gblock[agent]
            if vertex_cell == g_cells[agent]:
                gblock = max(gblock, ct)
            tmax = max(node.tmax[agent], ct)
            path = low_level(agent, keys, gblock, tmax, node.pos)
            if path is None:
                return None
            paths = [node.pos[i, :node.lens[i]] for i in range(n)]
            paths[agent] = path
            new_pos = pad(paths)
            lens = node.lens.copy()
            lens[agent] = len(path)
            child_keys = list(node.keys)
            child_keys[agent] = keys
            child_gb = list(node.gblock)
            child_gb[agent] = gblock
            child_tm = list(node.tmax)
            child_tm[agent] = tmax
            return _Node(int(lens.sum()) - n, _conflicts(new_pos), new_pos, lens, child_keys, child_gb, child_tm)

        def solved(node):
            stats["sum_of_costs"] = int(node.cost)
            stats["makespan"] = int(node.lens.max()) - 1
            return finish(self._to_paths(node, w), None)

        tie = 0
        heap = [(root.cost, root.count, tie, root)]
        stats["generated"] = 1
        while heap:
            _, _, _, node = heapq.heappop(heap)
            if node.count == 0:
                return solved(node)
            if stats["expansions"] >= max_exp:
                return finish(None, "max_expansions")
            if time.perf_counter() - t_begin > max_sec:
                return finish(None, "max_time")
            stats["expansions"] += 1
            while True:
                # Look ahead over the earliest conflict of each conflicting agent pair: a cardinal conflict (both
                # children cost more) is split first, and a child that keeps the cost and has fewer conflicts is
                # adopted in place (bypass) instead of branching.
                chosen = None
                bypass = None
                for kind, t, a, b, c1, c2 in self._candidates(node.first):
                    if kind == 0:
                        targets = ((a, (t * n_cells + c1) << 3, c1, t), (b, (t * n_cells + c1) << 3, c1, t))
                    else:
                        targets = ((a, ((t * n_cells + c1) << 3) | (1 + self._direction(c1, c2, w)), None, t),
                                   (b, ((t * n_cells + c2) << 3) | (1 + self._direction(c2, c1, w)), None, t))
                    kids = [make_child(node, *tg) for tg in targets]
                    same = [k for k in kids if k is not None and k.cost == node.cost and k.count < node.count]
                    if same:
                        bypass = min(same, key=lambda k: k.count)
                        break
                    rise = sum(k is None or k.cost > node.cost for k in kids)
                    if chosen is None or rise > chosen[0]:
                        chosen = (rise, kids)
                    if rise == 2:
                        break
                if bypass is not None:
                    node.pos, node.lens, node.count, node.first = bypass.pos, bypass.lens, bypass.count, bypass.first
                    stats["bypasses"] += 1
                    if node.count == 0:
                        return solved(node)
                    continue
                for kid in chosen[1]:
                    if kid is not None:
                        tie += 1
                        stats["generated"] += 1
                        heapq.heappush(heap, (kid.cost, kid.count, tie, kid))
                break
        # the open list ran dry: every branch was pruned by the horizon
        return finish(None, "no_solution")

    # -- helpers -----------------------------------------------------------------------------------------------------
    @staticmethod
    def _candidates(first: np.ndarray, limit: int = 8) -> list[tuple[int, int, int, int, int, int]]:
        """Earliest conflict of each conflicting pair as ``(kind, t, a, b, c1, c2)``, earliest first, at most ``limit``."""
        pairs = np.argwhere(first[:, :, 0] >= 0)
        items = sorted((int(first[a, b, 1]), int(a), int(b), int(first[a, b, 0]), int(first[a, b, 2]),
                        int(first[a, b, 3])) for a, b in pairs)
        return [(kind, t, a, b, c1, c2) for t, a, b, kind, c1, c2 in items[:limit]]

    @staticmethod
    def _direction(u: int, v: int, w: int) -> int:
        dx = v % w - u % w
        dy = v // w - u // w
        return {(1, 0): 0, (-1, 0): 1, (0, 1): 2, (0, -1): 3}[(dx, dy)]

    @staticmethod
    def _endpoint_cells(points: Sequence, label: str, costmap: Costmap) -> list[int]:
        cells = []
        for a, p in enumerate(points):
            arr = as_point(p)
            if not np.all(np.isfinite(arr)):
                raise ValueError(f"agent {a}: non-finite {label} {p!r}")
            cx, cy = snap_to_cell(arr)
            if not costmap.in_bounds(cx, cy):
                raise ValueError(f"agent {a}: {label} cell ({cx}, {cy}) is outside the map")
            if not costmap.is_free(cx, cy):
                raise ValueError(f"agent {a}: {label} cell ({cx}, {cy}) is blocked")
            cells.append(cy * costmap.width + cx)
        return cells

    @staticmethod
    def _to_paths(node: _Node, w: int) -> list[Path]:
        paths = []
        for a in range(node.pos.shape[0]):
            cells = node.pos[a, :node.lens[a]].astype(np.int64)
            pts = np.column_stack([cells % w, cells // w]).astype(np.float64)
            moves = int(np.count_nonzero(np.diff(cells))) if len(cells) > 1 else 0
            arrival = int(node.lens[a]) - 1
            paths.append(Path(points=pts, success=True, cost=float(arrival),
                              info={"planner": "cbs", "agent": a, "arrival": arrival, "moves": moves}))
        return paths
