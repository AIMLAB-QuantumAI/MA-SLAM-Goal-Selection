"""RRT and RRT* on a grid costmap, sampling in continuous cell coordinates.

Model
- The search space is the costmap extent ``[-0.5, W-0.5) x [-0.5, H-0.5)``; cell ``(cx, cy)`` is the closed unit square
  centred on the point ``(cx, cy)``. Nodes are continuous points, the root is the centre of the snapped start cell.
- A straight segment is free iff every cell whose closed square it touches is finite. The test is a supercover: a segment
  through a cell corner (a diagonal step between two cell centres, say) also checks the two cells that share that corner,
  and a segment leaving the map counts as blocked. ``1e-9`` of slack makes near-corner touches conservative.
- ``costmap.cost`` is used as a free/blocked mask only (finite = free). Weights above 1 do not change these planners'
  choices, and ``Path.cost`` is the Euclidean polyline length in cells.
- The returned path ends exactly at the centre of the snapped goal cell. A tree node within ``goal_tolerance`` of the goal
  (default: ``step_size``) is connected to it by a free straight segment.

Determinism
- All random numbers of one ``plan`` call are drawn up front from a ``np.random.Generator`` seeded with
  ``(seed, start cell, goal cell)`` and handed to a single-threaded Numba kernel. Repeating a query gives the same path
  whatever was planned before it, and ``plan_batch`` does not depend on the order of the queries.

RRT* (Karaman and Frazzoli 2011) picks the cheapest collision-free parent among the nodes within
``r = min(gamma * sqrt(log n / n), step_size * radius_factor)`` (the steering parent is always a candidate) and rewires
neighbours through the new node when that is cheaper, updating the cost of whole subtrees. ``gamma`` defaults to the
asymptotic-optimality bound for a planar space with the map's free area. After the first solution the search keeps
improving it for ``refine_iters`` more iterations (``None`` = until ``max_iter``); ``info`` records the first solution's
cost next to the final one.

Cost of a call: nearest-neighbour and neighbourhood searches are linear scans, so a plan is O(max_iter^2) in the worst
case (roughly 10 ms for RRT* with 3000 iterations on a 246 x 146 map, over a minute for 200000).
"""
from __future__ import annotations

import math
from typing import ClassVar, Optional

import numpy as np
from numba import njit

from ..types import Costmap, Path, as_point, snap_to_cell
from .base import BaseGlobalPlanner

_EPS = 1e-9


# --------------------------------------------------------------------------------------------------------------------
# Segment collision test (supercover of the closed cell squares)
# --------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _seg_free(cost, x0, y0, x1, y1):
    h, w = cost.shape
    xlo = min(x0, x1)
    xhi = max(x0, x1)
    dx = x1 - x0
    dy = y1 - y0
    vertical = abs(dx) < 1e-12
    c_lo = int(math.ceil(xlo - 0.5 - _EPS))
    c_hi = int(math.floor(xhi + 0.5 + _EPS))
    for cx in range(c_lo, c_hi + 1):
        if cx < 0 or cx >= w:
            return False
        # y-extent of the part of the segment that lies in this column band
        if vertical:
            ya = y0
            yb = y1
        else:
            a = max(xlo, cx - 0.5 - _EPS)
            b = min(xhi, cx + 0.5 + _EPS)
            ya = y0 + (a - x0) * dy / dx
            yb = y0 + (b - x0) * dy / dx
        r_lo = int(math.ceil(min(ya, yb) - 0.5 - _EPS))
        r_hi = int(math.floor(max(ya, yb) + 0.5 + _EPS))
        for cy in range(r_lo, r_hi + 1):
            if cy < 0 or cy >= h:
                return False
            if not np.isfinite(cost[cy, cx]):
                return False
    return True


@njit(cache=True)
def _shortcut_indices(cost, pts):
    """Greedy visibility shortcut over the waypoints: from each kept point jump to the farthest visible one."""
    m = pts.shape[0]
    keep = np.empty(m, np.int64)
    k = 0
    keep[k] = 0
    k += 1
    i = 0
    while i < m - 1:
        j = m - 1
        while j > i + 1 and not _seg_free(cost, pts[i, 0], pts[i, 1], pts[j, 0], pts[j, 1]):
            j -= 1
        keep[k] = j
        k += 1
        i = j
    return keep[:k]


# --------------------------------------------------------------------------------------------------------------------
# Tree kernel
# --------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _scan_goal(cost, px, py, cst, dg, conn, goalreg, ng, gx, gy, best_cost, best_node):
    """Best (cost-to-come + straight link) among the nodes in the goal region whose link to the goal is free."""
    for k in range(ng):
        i = goalreg[k]
        c = cst[i] + dg[i]
        if c < best_cost - 1e-12:
            if conn[i] == 0:
                ok = dg[i] < _EPS or _seg_free(cost, px[i], py[i], gx, gy)
                conn[i] = 1 if ok else 2
            if conn[i] == 1:
                best_cost = c
                best_node = i
    return best_cost, best_node


@njit(cache=True)
def _shift_subtree(root, delta, fc, ns, cst, stack):
    sp = 0
    stack[sp] = root
    sp += 1
    while sp > 0:
        sp -= 1
        u = stack[sp]
        cst[u] += delta
        c = fc[u]
        while c != -1:
            stack[sp] = c
            sp += 1
            c = ns[c]


@njit(cache=True)
def _tree_search(cost, sx, sy, gx, gy, samples, step, goal_tol, star, gamma, r_cap, refine_iters):
    """Grow the tree with one pre-drawn sample per iteration. Returns the tree arrays and the search statistics."""
    maxn = samples.shape[0] + 1
    px = np.empty(maxn)
    py = np.empty(maxn)
    par = np.full(maxn, -1, np.int64)
    cst = np.zeros(maxn)
    fc = np.full(maxn, -1, np.int64)      # first child / next / previous sibling: O(1) re-parenting
    ns = np.full(maxn, -1, np.int64)
    ps = np.full(maxn, -1, np.int64)
    dg = np.empty(maxn)
    conn = np.zeros(maxn, np.int8)
    goalreg = np.empty(maxn, np.int64)
    near = np.empty(maxn, np.int64)
    ndist = np.empty(maxn)
    stack = np.empty(maxn, np.int64)

    n = 1
    px[0] = sx
    py[0] = sy
    dg[0] = math.hypot(sx - gx, sy - gy)
    ng = 0
    if dg[0] <= goal_tol:
        goalreg[ng] = 0
        ng += 1
    best_cost = np.inf
    best_node = -1
    first_it = -1
    first_cost = np.inf
    rewires = 0
    best_cost, best_node = _scan_goal(cost, px, py, cst, dg, conn, goalreg, ng, gx, gy, best_cost, best_node)
    if best_node != -1:
        first_it = 0
        first_cost = best_cost
    used = 0
    for it in range(samples.shape[0]):
        used = it + 1
        if best_node != -1 and (not star or (refine_iters >= 0 and it - first_it >= refine_iters)):
            used = it
            break
        qx = samples[it, 0]
        qy = samples[it, 1]
        nearest = 0
        best_d2 = np.inf
        for i in range(n):
            d2 = (px[i] - qx) ** 2 + (py[i] - qy) ** 2
            if d2 < best_d2:
                best_d2 = d2
                nearest = i
        d = math.sqrt(best_d2)
        if d < _EPS:
            continue
        if d <= step:
            nx = qx
            ny = qy
            dn = d
        else:
            nx = px[nearest] + (qx - px[nearest]) * step / d
            ny = py[nearest] + (qy - py[nearest]) * step / d
            dn = step
        if not _seg_free(cost, px[nearest], py[nearest], nx, ny):
            continue

        parent = nearest
        new_cost = cst[nearest] + dn
        m = 0
        if star:
            r = min(gamma * math.sqrt(math.log(n + 1.0) / (n + 1.0)), r_cap)
            r2 = r * r
            has_nearest = False
            for i in range(n):
                d2 = (px[i] - nx) ** 2 + (py[i] - ny) ** 2
                if d2 <= r2:
                    near[m] = i
                    ndist[m] = math.sqrt(d2)
                    m += 1
                    if i == nearest:
                        has_nearest = True
            if not has_nearest:
                near[m] = nearest
                ndist[m] = dn
                m += 1
            ccost = np.empty(m)
            for k in range(m):
                ccost[k] = cst[near[k]] + ndist[k]
            order = np.argsort(ccost)
            for j in range(m):
                k = order[j]
                i = near[k]
                # the steering parent's segment was already checked above
                if i == nearest or _seg_free(cost, px[i], py[i], nx, ny):
                    parent = i
                    new_cost = ccost[k]
                    break

        idx = n
        px[idx] = nx
        py[idx] = ny
        par[idx] = parent
        cst[idx] = new_cost
        dg[idx] = math.hypot(nx - gx, ny - gy)
        ns[idx] = fc[parent]
        if fc[parent] != -1:
            ps[fc[parent]] = idx
        fc[parent] = idx
        n += 1

        if star:
            for k in range(m):
                i = near[k]
                if i == parent:
                    continue
                c_new = new_cost + ndist[k]
                if c_new < cst[i] - 1e-9 and _seg_free(cost, nx, ny, px[i], py[i]):
                    old = par[i]
                    if ps[i] != -1:
                        ns[ps[i]] = ns[i]
                    else:
                        fc[old] = ns[i]
                    if ns[i] != -1:
                        ps[ns[i]] = ps[i]
                    par[i] = idx
                    ns[i] = fc[idx]
                    ps[i] = -1
                    if fc[idx] != -1:
                        ps[fc[idx]] = i
                    fc[idx] = i
                    _shift_subtree(i, c_new - cst[i], fc, ns, cst, stack)
                    rewires += 1

        if dg[idx] <= goal_tol:
            goalreg[ng] = idx
            ng += 1
        prev = best_node
        best_cost, best_node = _scan_goal(cost, px, py, cst, dg, conn, goalreg, ng, gx, gy, best_cost, best_node)
        if prev == -1 and best_node != -1:
            first_it = it
            first_cost = best_cost
    return n, px, py, par, best_node, best_cost, used, first_it, first_cost, rewires


# --------------------------------------------------------------------------------------------------------------------
# Planners
# --------------------------------------------------------------------------------------------------------------------
class RRTPlanner(BaseGlobalPlanner):
    """Rapidly-exploring random tree with goal bias; stops at the first connection to the goal.

    ``step_size`` is the steering distance in cells, ``goal_bias`` the probability that a sample is the goal itself,
    ``max_iter`` the iteration budget, ``goal_tolerance`` the radius (default ``step_size``) inside which a node is linked
    straight to the goal. ``shortcut`` post-processes the path with a greedy visibility shortcut over its waypoints.
    """

    name: ClassVar[str] = "rrt"
    _star: ClassVar[bool] = False

    def __init__(self, step_size: float = 3.0, goal_bias: float = 0.1, max_iter: int = 3000, seed: int = 0,
                 goal_tolerance: Optional[float] = None, shortcut: Optional[bool] = None) -> None:
        if not step_size > 0.0:
            raise ValueError(f"step_size must be positive, got {step_size}")
        if not 0.0 <= goal_bias <= 1.0:
            raise ValueError(f"goal_bias must be in [0, 1], got {goal_bias}")
        if int(max_iter) < 1:
            raise ValueError(f"max_iter must be >= 1, got {max_iter}")
        if goal_tolerance is not None and not goal_tolerance >= 0.0:
            raise ValueError(f"goal_tolerance must be non-negative, got {goal_tolerance}")
        self.step_size = float(step_size)
        self.goal_bias = float(goal_bias)
        self.max_iter = int(max_iter)
        self.seed = int(seed)
        self.goal_tolerance = self.step_size if goal_tolerance is None else float(goal_tolerance)
        self.shortcut = (not self._star) if shortcut is None else bool(shortcut)

    # -- hooks the RRT* subclass overrides ------------------------------------------------------------------------
    def _star_params(self, cost: np.ndarray) -> tuple[bool, float, float, int]:
        return False, 0.0, 0.0, -1

    # -------------------------------------------------------------------------------------------------------------
    def _rng(self, start_cell: tuple[int, int], goal_cell: tuple[int, int]) -> np.random.Generator:
        entropy = [self.seed & 0xFFFFFFFFFFFFFFFF] + [int(v) & 0xFFFFFFFF for v in (*start_cell, *goal_cell)]
        return np.random.default_rng(entropy)

    def plan(self, start, goal, costmap: Costmap) -> Path:
        s = as_point(start)
        g = as_point(goal)
        if not (np.all(np.isfinite(s)) and np.all(np.isfinite(g))):
            return Path.failure(start=None, reason="invalid_endpoint", planner=self.name)
        sc = snap_to_cell(s)
        gc = snap_to_cell(g)
        start_pt = (float(sc[0]), float(sc[1]))
        goal_pt = (float(gc[0]), float(gc[1]))
        for label, cell in (("start", sc), ("goal", gc)):
            if not costmap.in_bounds(*cell):
                return Path.failure(start=start_pt, reason=f"{label}_out_of_bounds", planner=self.name)
            if not costmap.is_free(*cell):
                return Path.failure(start=start_pt, reason=f"{label}_blocked", planner=self.name)
        if sc == gc:
            return Path(points=[start_pt], success=True, cost=0.0,
                        info={"planner": self.name, "iterations": 0, "nodes": 1})

        cost = np.ascontiguousarray(costmap.cost, dtype=np.float32)
        h, w = cost.shape
        rng = self._rng(sc, gc)
        u = rng.random((self.max_iter, 3))
        samples = np.empty((self.max_iter, 2))
        samples[:, 0] = -0.5 + u[:, 1] * w
        samples[:, 1] = -0.5 + u[:, 2] * h
        biased = u[:, 0] < self.goal_bias
        samples[biased] = goal_pt

        star, gamma, r_cap, refine = self._star_params(cost)
        n, px, py, par, best, best_cost, used, first_it, first_cost, rewires = _tree_search(
            cost, start_pt[0], start_pt[1], goal_pt[0], goal_pt[1], samples, self.step_size, self.goal_tolerance,
            star, gamma, r_cap, refine)
        info = {"planner": self.name, "seed": self.seed, "iterations": int(used), "nodes": int(n)}
        if best < 0:
            return Path.failure(start=start_pt, reason="max_iter_exhausted", **info)

        chain = []
        i = int(best)
        while i != -1:
            chain.append(i)
            i = int(par[i])
        chain.reverse()
        pts = np.column_stack([px[chain], py[chain]])
        if math.hypot(pts[-1, 0] - goal_pt[0], pts[-1, 1] - goal_pt[1]) > _EPS:
            pts = np.vstack([pts, goal_pt])
        info["tree_cost"] = float(best_cost)
        if star:
            info["first_solution_iter"] = int(first_it)
            info["first_solution_cost"] = float(first_cost)
            info["rewires"] = int(rewires)
        if self.shortcut and len(pts) > 2:
            pts = pts[_shortcut_indices(cost, pts)]
        length = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
        return Path(points=pts, success=True, cost=length, info=info)


class RRTStarPlanner(RRTPlanner):
    """RRT* with choose-parent and rewiring (see the module docstring).

    ``radius_factor`` caps the neighbourhood radius at ``step_size * radius_factor``; ``gamma`` overrides the default
    ``1.1 * 2 * sqrt(1.5) * sqrt(free_area / pi)``; ``refine_iters`` is the number of iterations spent improving the path
    after the first solution (``None``: use the whole ``max_iter`` budget).
    """

    name: ClassVar[str] = "rrt_star"
    _star: ClassVar[bool] = True

    def __init__(self, step_size: float = 3.0, goal_bias: float = 0.1, max_iter: int = 3000, seed: int = 0,
                 goal_tolerance: Optional[float] = None, shortcut: Optional[bool] = None,
                 radius_factor: float = 2.0, gamma: Optional[float] = None,
                 refine_iters: Optional[int] = 1000) -> None:
        super().__init__(step_size=step_size, goal_bias=goal_bias, max_iter=max_iter, seed=seed,
                         goal_tolerance=goal_tolerance, shortcut=shortcut)
        if not radius_factor > 0.0:
            raise ValueError(f"radius_factor must be positive, got {radius_factor}")
        if gamma is not None and not gamma > 0.0:
            raise ValueError(f"gamma must be positive, got {gamma}")
        if refine_iters is not None and int(refine_iters) < 0:
            raise ValueError(f"refine_iters must be >= 0 or None, got {refine_iters}")
        self.radius_factor = float(radius_factor)
        self.gamma = None if gamma is None else float(gamma)
        self.refine_iters = None if refine_iters is None else int(refine_iters)

    def _star_params(self, cost: np.ndarray) -> tuple[bool, float, float, int]:
        gamma = self.gamma
        if gamma is None:
            free_area = float(np.isfinite(cost).sum())
            gamma = 1.1 * 2.0 * math.sqrt(1.5) * math.sqrt(free_area / math.pi)
        refine = -1 if self.refine_iters is None else self.refine_iters
        return True, gamma, self.step_size * self.radius_factor, refine
