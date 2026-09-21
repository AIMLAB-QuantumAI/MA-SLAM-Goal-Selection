"""Layer 2 local planner: ORCA (Optimal Reciprocal Collision Avoidance) with a Numba batch kernel.

Method: ORCA by van den Berg, Guy, Lin and Manocha (ISRR 2009; citation details not checked against archive/papers, the
original is not archived). The half-plane construction and the incremental 2-D linear programs follow the public RVO2
formulation (same equations, re-derived here in float64), with these choices for the stack:

* Every neighbour contributes one half-plane in velocity space, built from the truncated velocity obstacle with horizon
  ``tau`` (``tau_obstacle`` for immovable neighbours). A moving neighbour takes half of the required velocity change
  (reciprocity 0.5); a neighbour with ``is_static=1`` and every static obstacle point never yields (responsibility 1.0
  for this robot). Static points are static disc agents of radius ``point_radius`` (0.5 cell, i.e. the blocked cell).
* Pairs that already overlap use the one-step (``dt``) obstacle, which pushes them apart in a single micro-step.
* ``max_neighbors`` bounds the nearest robots that are considered, ``max_static`` the nearest static points. They are
  separate budgets so that a wall cannot crowd a shut-down robot out of the constraint set. Anything farther than
  ``neighbor_dist`` (centre to centre) is ignored.
* The velocity is the point of the feasible polygon (intersection of the half-planes and the disc ``|v| <= v_max``)
  closest to the preferred velocity. If the intersection is empty, the RVO2 fallback (LP3) minimises the largest
  constraint violation ("minimum penetration"), so an infeasible crowd still produces the least-bad velocity.
* Preferred velocity: towards a look-ahead point on the path, speed ``min(v_max, goal_gain * remaining_length)`` so that
  the robot decelerates and stops at the goal. Empty or failed paths mean "hold": the zero twist, no avoidance.
* ``omega`` turns the heading towards the direction of the chosen velocity, ``clip(heading_gain * error, +-w_max)``. In the
  non-holonomic variant a chosen velocity below ``_HEADING_MIN_SPEED`` is replaced by the preferred velocity as the turn
  target (see below); non-finite headings give ``omega = 0``.
* ``pref_bias`` turns every preferred velocity clockwise by a small fixed angle (0.02 rad). Without it a perfectly
  symmetric crowd (all robots converging on one point) has no tie-break beyond the head-on rule and jams or overlaps; with
  it all robots deviate to the same side, which is the deterministic stand-in for the random perturbation of RVO2's demos.
* A robot whose position, velocity (or heading, in the non-holonomic variant) is not finite gets the zero velocity and
  status -2 instead of a NaN result; a non-finite preferred velocity counts as zero (the robot still yields); neighbour
  rows with a non-finite entry are ignored.

Known limits (measured with tests/test_local_orca.py and throw-away sweeps; "overlap" = centre distance < 2r = 0.70 on
the continuous trajectory between the micro-steps). ORCA only guarantees collision-free motion while the LP is feasible,
and a dense simultaneous crowd makes it infeasible for many robots at the same time:

* 32 robots swapping antipodally on a 12-cell circle (v_max 4). Exactly symmetric start, default ``tau = 3``: overlap
  (closest 0.04, 17 steps with up to 31 % of the robots in the LP3 fallback). ``tau = 1, margin = 0.1``: no overlap (closest
  0.79, 220 steps, LP3 in 6 steps for at most 2 robots), but this is knife-edge, the run sits on the boundary of the
  constraints: a Gaussian jitter of 0.02 cell on the start positions overlaps in every run tried (closest 0.00-0.02, up to
  75 % of the robots in LP3 in the same step), and so do the defaults with jitter. 40 robots on the same circle overlap as
  well (0.56 at the micro-steps, 0.26 continuous), and 32 robots on an 8- or 6-cell circle do not finish within 600
  steps.
* What stayed collision-free under jitter (sigma 0.02 to 0.3 cell, 24 runs, closest 0.95) is a long horizon, a large
  clearance and every other robot in the neighbour budget: ``tau = 8, margin = 0.5, max_neighbors = 31``. That setting does
  not keep the LP feasible (up to 75 % of the robots use LP3); the 0.5 clearance absorbs the penetration of the
  minimum-penetration fallback. It takes 150-300 steps, and with the default 8-neighbour budget it overlaps (closest
  0.02-0.32).
* Antipodal swaps of 3 to 6 robots on a 10-cell circle with jittered starts (sigma 0.02 and 0.3, 20 runs each) are
  collision-free with the defaults (closest 0.717); 8 robots overlap in 8 of 20 runs at sigma 0.02. ``tau = 1, margin = 0.1``
  is worse than the defaults here: 6 of 20 four-robot runs and 16 of 20 five-robot runs overlap at sigma 0.3.
* Random starts and goals at least 1.5 cells apart, 6 runs each: the defaults overlap in 3 runs with 32 robots on 25x25 cells
  (closest 0.56) and in 5 runs with 64 robots on 40x40 (closest 0.25). No variant tried (tau 0.5 to 2, margin 0.1,
  max_neighbors 8 or 12) was free of overlap at both sizes. An ORCA-only stack is therefore not collision-free in a crowd,
  and the CBF filter behind it is what provides a hard guarantee.

Non-holonomic variant (``nh_tau``, default ``None`` = holonomic). In the spirit of NH-ORCA (Alonso-Mora et al., 2010; not
in archive/papers, unchecked) the holonomic velocity set is cut down to what a differential-drive robot can realise
within ``nh_tau`` seconds: it can rotate its heading by at most ``phi = w_max * nh_tau``, so the commanded velocity
direction must stay within ``phi`` of the current heading. This adds two hard half-planes through the origin (a wedge
with half-angle ``min(phi, pi/2)``; the wedge is the convex inner approximation for ``phi > pi/2`` and is dropped for
``phi >= pi``), i.e. the lateral component is bounded by ``|v_lat| <= tan(phi) * v_fwd``. The hard lines keep priority in
the LP3 fallback. Differences from the original: no virtual centre ahead of the axle and no tracking-error inflation of
the radii; the reachable set is the wedge only. A goal behind the robot (more than ``phi + pi/2`` off the heading) leaves
only the apex of the wedge, i.e. ``v = 0``; the robot then rotates in place towards the preferred velocity, which a
differential-drive robot can do, instead of waiting for a velocity that never comes.

Array API (for the kinematic backend, no Python objects): see :meth:`ORCAPlanner.compute_velocity_arrays`.
"""
from __future__ import annotations

import math
from typing import Optional, Sequence

import numpy as np
from numba import njit, prange

from ..types import Obstacles, Path, RobotLimits
from .base import BaseLocalPlanner

_EPS = 1e-9  # parallel-line threshold for unit direction vectors (RVO2 uses 1e-5 in float32)
_HEADING_MIN_SPEED = 0.05  # [cells/s] below this the direction of motion is noise, so omega stays 0

# layout of the float parameter vector ``prm`` and the integer vector ``iprm`` handed to the kernels
_V_MAX, _TAU, _TAU_OBST, _DT, _NEIGH_DIST, _RADIUS, _MARGIN, _POINT_R, _NH_PHI, _BIAS = range(10)
_MAX_NEIGH, _MAX_STATIC, _NH_ON = range(3)


def _as_rows(name: str, a, cols: int, b: Optional[int] = None) -> np.ndarray:
    """``a`` as a C-contiguous float64 ``[B, cols]`` array (a single ``(cols,)`` row is accepted); ValueError otherwise."""
    arr = np.ascontiguousarray(a, dtype=np.float64)
    if arr.ndim == 1 and arr.shape[0] == cols:
        arr = arr.reshape(1, cols)
    if arr.ndim != 2 or arr.shape[1] != cols or (b is not None and arr.shape[0] != b):
        raise ValueError(f"{name} must have shape [{'B' if b is None else b}, {cols}], got {np.shape(a)}")
    return arr


@njit(cache=True)
def _lp1(lines, line_no, radius, ox, oy, direction_opt, res):
    """1-D LP on the boundary of ``lines[line_no]`` subject to the lines before it and ``|v| <= radius``."""
    px, py = lines[line_no, 0], lines[line_no, 1]
    dx, dy = lines[line_no, 2], lines[line_no, 3]
    dot = px * dx + py * dy
    disc = dot * dot + radius * radius - (px * px + py * py)
    if disc < 0.0:
        return False  # the speed disc lies entirely on the wrong side of this line
    sq = math.sqrt(disc)
    t_left = -dot - sq
    t_right = -dot + sq
    for i in range(line_no):
        ix, iy = lines[i, 2], lines[i, 3]
        den = dx * iy - dy * ix
        num = ix * (py - lines[i, 1]) - iy * (px - lines[i, 0])
        if abs(den) <= _EPS:
            if num < 0.0:
                return False
            continue
        t = num / den
        if den >= 0.0:
            if t < t_right:
                t_right = t
        else:
            if t > t_left:
                t_left = t
        if t_left > t_right:
            return False
    if direction_opt:
        t = t_right if (ox * dx + oy * dy) > 0.0 else t_left
    else:
        t = dx * (ox - px) + dy * (oy - py)
        if t < t_left:
            t = t_left
        elif t > t_right:
            t = t_right
    res[0] = px + t * dx
    res[1] = py + t * dy
    return True


@njit(cache=True)
def _lp2(lines, n, radius, ox, oy, direction_opt, res):
    """Incremental 2-D LP. Returns ``n`` when feasible, otherwise the index of the first line that cannot be met."""
    if direction_opt:
        res[0] = ox * radius
        res[1] = oy * radius
    else:
        d2 = ox * ox + oy * oy
        if d2 > radius * radius:
            s = radius / math.sqrt(d2)
            res[0] = ox * s
            res[1] = oy * s
        else:
            res[0] = ox
            res[1] = oy
    for i in range(n):
        if lines[i, 2] * (lines[i, 1] - res[1]) - lines[i, 3] * (lines[i, 0] - res[0]) > 0.0:
            tx, ty = res[0], res[1]
            if not _lp1(lines, i, radius, ox, oy, direction_opt, res):
                res[0] = tx
                res[1] = ty
                return i
    return n


@njit(cache=True)
def _lp3(lines, n, n_hard, begin, radius, res, proj):
    """Minimum-penetration fallback: minimise the largest violation of ``lines[begin:]``; ``lines[:n_hard]`` stay hard."""
    dist = 0.0
    for i in range(max(begin, n_hard), n):
        dxi, dyi = lines[i, 2], lines[i, 3]
        if dxi * (lines[i, 1] - res[1]) - dyi * (lines[i, 0] - res[0]) > dist:
            m = 0
            for j in range(n_hard):
                for c in range(4):
                    proj[m, c] = lines[j, c]
                m += 1
            for j in range(n_hard, i):
                dxj, dyj = lines[j, 2], lines[j, 3]
                den = dxi * dyj - dyi * dxj
                if abs(den) <= _EPS:
                    if dxi * dxj + dyi * dyj > 0.0:
                        continue
                    ppx = 0.5 * (lines[i, 0] + lines[j, 0])
                    ppy = 0.5 * (lines[i, 1] + lines[j, 1])
                else:
                    s = (dxj * (lines[i, 1] - lines[j, 1]) - dyj * (lines[i, 0] - lines[j, 0])) / den
                    ppx = lines[i, 0] + s * dxi
                    ppy = lines[i, 1] + s * dyi
                ex, ey = dxj - dxi, dyj - dyi
                el = math.sqrt(ex * ex + ey * ey)
                proj[m, 0] = ppx
                proj[m, 1] = ppy
                proj[m, 2] = ex / el
                proj[m, 3] = ey / el
                m += 1
            tx, ty = res[0], res[1]
            if _lp2(proj, m, radius, -dyi, dxi, True, res) < m:
                # only reachable through rounding: the previous result already lies in this LP's feasible set
                res[0] = tx
                res[1] = ty
            dist = dxi * (lines[i, 1] - res[1]) - dyi * (lines[i, 0] - res[0])


@njit(cache=True)
def _orca_line(px, py, vrx, vry, vix, viy, rad, tau, dt, resp):
    """Half-plane ``det(d, v - point) >= 0`` for one neighbour; returns ``(point_x, point_y, dir_x, dir_y)``.

    ``(px, py)`` is the neighbour position relative to us, ``(vrx, vry)`` the relative velocity ``v_i - v_j``, ``rad`` the
    combined radius. The line passes through ``v_i + resp * u`` where ``u`` is the smallest change of the relative
    velocity that reaches the boundary of the truncated velocity obstacle.
    """
    dist2 = px * px + py * py
    rad2 = rad * rad
    if dist2 > rad2:
        inv = 1.0 / tau
        wx = vrx - px * inv
        wy = vry - py * inv
        w2 = wx * wx + wy * wy
        dot1 = wx * px + wy * py
        if dot1 < 0.0 and dot1 * dot1 > rad2 * w2:
            # closest boundary point lies on the cut-off circle
            wl = math.sqrt(w2)
            ux = wx / wl
            uy = wy / wl
            dirx = uy
            diry = -ux
            s = rad * inv - wl
            ux *= s
            uy *= s
        else:
            leg = math.sqrt(dist2 - rad2)
            if px * wy - py * wx > 0.0:  # left leg
                dirx = (px * leg - py * rad) / dist2
                diry = (px * rad + py * leg) / dist2
            else:  # right leg
                dirx = -(px * leg + py * rad) / dist2
                diry = -(-px * rad + py * leg) / dist2
            dot2 = vrx * dirx + vry * diry
            ux = dot2 * dirx - vrx
            uy = dot2 * diry - vry
    else:
        # already overlapping: separate within one time step
        inv = 1.0 / dt
        wx = vrx - px * inv
        wy = vry - py * inv
        wl = math.sqrt(wx * wx + wy * wy)
        if wl > 1e-12:
            ex = wx / wl
            ey = wy / wl
        else:
            dd = math.sqrt(dist2)
            if dd > 1e-12:
                ex = -px / dd
                ey = -py / dd
            else:
                ex = 1.0
                ey = 0.0
        dirx = ey
        diry = -ex
        s = rad * inv - wl
        ux = s * ex
        uy = s * ey
    return vix + resp * ux, viy + resp * uy, dirx, diry


@njit(cache=True)
def _insert_nearest(sel_i, sel_d, count, cap, d2, idx):
    """Keep the ``cap`` smallest ``d2`` sorted ascending (ties keep the earlier index); returns the new count."""
    if count < cap:
        j = count
        count += 1
    elif d2 < sel_d[cap - 1]:
        j = cap - 1
    else:
        return count
    while j > 0 and sel_d[j - 1] > d2:
        sel_d[j] = sel_d[j - 1]
        sel_i[j] = sel_i[j - 1]
        j -= 1
    sel_d[j] = d2
    sel_i[j] = idx
    return count


@njit(cache=True)
def _neighbour_line(k, src, rows, pts, prm, xi, yi, vix, viy):
    """ORCA line of the ``k``-th selected neighbour (``src`` holds a row index, or ``-1 - point_index`` for a point)."""
    r = src[k]
    if r >= 0:
        static = rows[r, 5] >= 0.5
        nx, ny = rows[r, 0], rows[r, 1]
        vjx, vjy = rows[r, 2], rows[r, 3]
        rad = prm[_RADIUS] + rows[r, 4] + prm[_MARGIN]
    else:
        static = True
        nx, ny = pts[-1 - r, 0], pts[-1 - r, 1]
        vjx = 0.0
        vjy = 0.0
        rad = prm[_RADIUS] + prm[_POINT_R] + prm[_MARGIN]
    return _orca_line(nx - xi, ny - yi, vix - vjx, viy - vjy, vix, viy, rad, prm[_TAU_OBST] if static else prm[_TAU],
                      prm[_DT], 1.0 if static else 0.5)


@njit(cache=True)
def _solve_one(i, pos, vel, pref, theta, rows, r_start, r_count, pts, p_start, p_count, prm, iprm):
    """Velocity for robot ``i``; returns ``(vx, vy, status)``: 0 when all half-planes have a common point, -1 when the
    minimum-penetration fallback produced the result, -2 for unusable input (zero velocity)."""
    v_max = prm[_V_MAX]
    nd2 = prm[_NEIGH_DIST] * prm[_NEIGH_DIST]
    kd = iprm[_MAX_NEIGH]
    ks = iprm[_MAX_STATIC]
    xi, yi = pos[i, 0], pos[i, 1]
    vix, viy = vel[i, 0], vel[i, 1]
    # NaN / inf would slip through every comparison below and come out as a NaN velocity: hold instead
    if not (math.isfinite(xi) and math.isfinite(yi) and math.isfinite(vix) and math.isfinite(viy)):
        return 0.0, 0.0, -2
    if iprm[_NH_ON] == 1 and not math.isfinite(theta[i]):
        return 0.0, 0.0, -2
    pref_x, pref_y = pref[i, 0], pref[i, 1]
    if not (math.isfinite(pref_x) and math.isfinite(pref_y)):
        pref_x = 0.0  # unknown intent: stay put, but still yield
        pref_y = 0.0

    # k nearest robots (any is_static flag) and k nearest static points, each sorted by distance
    a_idx = np.empty(max(kd, 1), np.int64)
    a_d = np.empty(max(kd, 1), np.float64)
    na = 0
    if kd > 0:
        for r in range(r_start[i], r_start[i] + r_count[i]):
            x, y = rows[r, 0], rows[r, 1]
            if not (rows[r, 4] > 0.0):  # padding rows carry radius <= 0 (NaN fails the test as well)
                continue
            if not (math.isfinite(rows[r, 2]) and math.isfinite(rows[r, 3])):
                continue  # a neighbour without a usable velocity gives no usable constraint
            d2 = (x - xi) * (x - xi) + (y - yi) * (y - yi)
            if d2 < nd2:  # false for NaN coordinates too
                na = _insert_nearest(a_idx, a_d, na, kd, d2, r)
    s_idx = np.empty(max(ks, 1), np.int64)
    s_d = np.empty(max(ks, 1), np.float64)
    ns = 0
    if ks > 0:
        for r in range(p_start[i], p_start[i] + p_count[i]):
            x, y = pts[r, 0], pts[r, 1]
            d2 = (x - xi) * (x - xi) + (y - yi) * (y - yi)
            if d2 < nd2:
                ns = _insert_nearest(s_idx, s_d, ns, ks, d2, r)

    # merge the two sorted lists by distance (robots first on ties): near constraints first keeps the LP fast and gives
    # them priority in the LP3 fallback. ``src[m]`` is a row index (>= 0) or ``-1 - point_index``.
    nh = iprm[_NH_ON]
    n_hard = 2 if nh == 1 else 0
    n_nb = na + ns
    src = np.empty(max(n_nb, 1), np.int64)
    ia = 0
    isx = 0
    for m in range(n_nb):
        if isx >= ns or (ia < na and a_d[ia] <= s_d[isx]):
            src[m] = a_idx[ia]
            ia += 1
        else:
            src[m] = -1 - s_idx[isx]
            isx += 1

    n_lines = n_hard + n_nb
    lines = np.empty((n_lines, 4))
    if nh == 1:
        phi = prm[_NH_PHI]
        hx = math.cos(theta[i])
        hy = math.sin(theta[i])
        c = math.cos(phi)
        s = math.sin(phi)
        lines[0, 0] = 0.0
        lines[0, 1] = 0.0
        lines[0, 2] = hx * c + hy * s          # heading rotated by -phi, feasible side is its left
        lines[0, 3] = -hx * s + hy * c
        lines[1, 0] = 0.0
        lines[1, 1] = 0.0
        lines[1, 2] = -(hx * c - hy * s)       # heading rotated by +phi, reversed so that the wedge is on its left
        lines[1, 3] = -(hx * s + hy * c)
    for k in range(n_nb):
        lpx, lpy, ldx, ldy = _neighbour_line(k, src, rows, pts, prm, xi, yi, vix, viy)
        lines[n_hard + k, 0] = lpx
        lines[n_hard + k, 1] = lpy
        lines[n_hard + k, 2] = ldx
        lines[n_hard + k, 3] = ldy

    # symmetry breaker: the preferred velocity is turned clockwise by a small angle (see ORCAPlanner ``pref_bias``)
    bs = prm[_BIAS]
    px_pref = pref_x * math.cos(bs) + pref_y * math.sin(bs)
    py_pref = -pref_x * math.sin(bs) + pref_y * math.cos(bs)

    res = np.empty(2)
    status = 0
    fail = _lp2(lines, n_lines, v_max, px_pref, py_pref, False, res)
    if fail < n_lines:
        status = -1
        proj = np.empty((n_lines, 4))
        _lp3(lines, n_lines, n_hard, fail, v_max, res, proj)
    vx, vy = res[0], res[1]
    n = math.sqrt(vx * vx + vy * vy)
    if n > v_max:  # the LP puts the result on the speed circle up to rounding; keep the contract |v| <= v_max exact
        s = v_max / n * (1.0 - 4e-16)
        vx *= s
        vy *= s
    return vx, vy, status


@njit(parallel=True, cache=True)
def _orca_kernel(pos, vel, pref, theta, rows, r_start, r_count, pts, p_start, p_count, prm, iprm, out, status):
    # robots are independent, so the result does not depend on how prange splits them over threads
    for i in prange(pos.shape[0]):
        vx, vy, st = _solve_one(i, pos, vel, pref, theta, rows, r_start, r_count, pts, p_start, p_count, prm, iprm)
        out[i, 0] = vx
        out[i, 1] = vy
        status[i] = st


@njit(parallel=True, cache=True)
def _pref_kernel(pos, pp, p_start, p_count, look, tol, v_max, gain, out):
    """Preferred velocity of each robot towards a look-ahead point on its polyline; zero for an empty path."""
    for b in prange(pos.shape[0]):
        n = p_count[b]
        s = p_start[b]
        px, py = pos[b, 0], pos[b, 1]
        if n == 0:
            out[b, 0] = 0.0
            out[b, 1] = 0.0
        else:
            seg = -1
            qx, qy = pp[s, 0], pp[s, 1]
            if n > 1:
                dmin = np.inf
                for k in range(n - 1):
                    ax, ay = pp[s + k, 0], pp[s + k, 1]
                    ex, ey = pp[s + k + 1, 0] - ax, pp[s + k + 1, 1] - ay
                    l2 = ex * ex + ey * ey
                    t = 0.0
                    if l2 > 1e-18:
                        t = min(1.0, max(0.0, ((px - ax) * ex + (py - ay) * ey) / l2))
                    d = math.hypot(px - ax - t * ex, py - ay - t * ey)
                    if d < dmin:
                        dmin = d
                # first segment that is (almost) as close as the closest one: keeps progress monotone on paths that
                # come back close to themselves
                for k in range(n - 1):
                    ax, ay = pp[s + k, 0], pp[s + k, 1]
                    ex, ey = pp[s + k + 1, 0] - ax, pp[s + k + 1, 1] - ay
                    l2 = ex * ex + ey * ey
                    t = 0.0
                    if l2 > 1e-18:
                        t = min(1.0, max(0.0, ((px - ax) * ex + (py - ay) * ey) / l2))
                    d = math.hypot(px - ax - t * ex, py - ay - t * ey)
                    if d <= dmin + tol:
                        seg = k
                        qx, qy = ax + t * ex, ay + t * ey
                        break
            # remaining length after the projection point and the look-ahead point
            rem = 0.0
            tx, ty = qx, qy
            left = look
            found = False
            if seg >= 0:
                cx, cy = qx, qy
                for k in range(seg, n - 1):
                    bx, by = pp[s + k + 1, 0], pp[s + k + 1, 1]
                    dseg = math.hypot(bx - cx, by - cy)
                    if (not found) and left <= dseg:
                        f = 0.0 if dseg < 1e-18 else left / dseg
                        tx, ty = cx + f * (bx - cx), cy + f * (by - cy)
                        found = True
                    elif not found:
                        left -= dseg
                    rem += dseg
                    cx, cy = bx, by
                if not found:
                    tx, ty = pp[s + n - 1, 0], pp[s + n - 1, 1]
            else:
                tx, ty = qx, qy
            total = rem + math.hypot(px - qx, py - qy)
            vx, vy = tx - px, ty - py
            d = math.hypot(vx, vy)
            speed = min(v_max, gain * total)
            if d < 1e-9 or speed <= 0.0:
                out[b, 0] = 0.0
                out[b, 1] = 0.0
            else:
                out[b, 0] = vx / d * speed
                out[b, 1] = vy / d * speed


@njit(cache=True)
def _heading_rate(theta, v, pref, valid, to_pref, w_max, gain, min_speed, out):
    """Fill ``out[:, 0:2]`` with ``v`` and ``out[:, 2]`` with the yaw rate that turns towards ``v`` (0 when not moving).

    With ``to_pref`` (non-holonomic variant) a ``v`` slower than ``min_speed`` is replaced by ``pref`` as the turn target:
    the heading wedge can leave nothing but ``v = 0`` for a goal behind the robot, and the robot has to rotate in place
    then. A non-finite heading gives 0.
    """
    for i in range(theta.shape[0]):
        if valid[i]:
            out[i, 0] = v[i, 0]
            out[i, 1] = v[i, 1]
            tx, ty = v[i, 0], v[i, 1]
            if to_pref and math.hypot(tx, ty) <= min_speed:
                tx, ty = pref[i, 0], pref[i, 1]
            w = 0.0
            if math.hypot(tx, ty) > min_speed and math.isfinite(theta[i]):
                err = math.atan2(ty, tx) - theta[i]
                err = err - 2.0 * math.pi * math.floor((err + math.pi) / (2.0 * math.pi))  # wrap to [-pi, pi)
                w = gain * err
                if w > w_max:
                    w = w_max
                elif w < -w_max:
                    w = -w_max
            out[i, 2] = w
        else:
            out[i, 0] = 0.0
            out[i, 1] = 0.0
            out[i, 2] = 0.0


class ORCAPlanner(BaseLocalPlanner):
    """ORCA local planner; see the module docstring for the algorithm and the deviations from the reference.

    Parameters (beyond the base class): ``tau`` horizon for moving neighbours [s], ``tau_obstacle`` horizon for static
    points and shut-down robots [s], ``neighbor_dist`` sensing radius [cells] (default ``2 * v_max * tau + 2 * radius``:
    nothing that could still reach us within ``tau`` is dropped), ``max_neighbors`` / ``max_static`` neighbour budgets,
    ``margin`` extra clearance added to every combined radius [cells], ``point_radius`` radius of a static point (half a
    cell), ``lookahead`` distance ahead on the path [cells], ``goal_gain`` [1/s] speed = ``goal_gain`` x remaining path
    length near the end, ``path_tol`` tie tolerance when picking the path segment [cells], ``heading_gain`` [1/s],
    ``pref_bias`` [rad] and ``nh_tau`` (see the module docstring; ``None`` = holonomic).
    """

    name = "orca"

    def __init__(self, limits: RobotLimits | None = None, dt: float = 0.25, tau: float = 3.0, tau_obstacle: float = 1.0,
                 neighbor_dist: Optional[float] = None, max_neighbors: int = 8, max_static: int = 12, margin: float = 0.02,
                 point_radius: float = 0.5, lookahead: float = 2.0, goal_gain: float = 3.0, path_tol: float = 0.25,
                 heading_gain: float = 4.0, pref_bias: float = 0.02,
                 nh_tau: Optional[float] = None, **_: object) -> None:
        super().__init__(limits=limits, dt=dt)
        # written as "not (finite and > 0)" so that NaN is rejected as well
        if not all(math.isfinite(x) and x > 0 for x in (tau, tau_obstacle, self.dt)):
            raise ValueError("tau, tau_obstacle and dt must be positive and finite")
        if neighbor_dist is not None and not neighbor_dist > 0:  # +inf (no distance cut-off) is allowed
            raise ValueError("neighbor_dist must be positive or None")
        if max_neighbors < 0 or max_static < 0:
            raise ValueError("neighbour budgets must be non-negative")
        if nh_tau is not None and not (math.isfinite(nh_tau) and nh_tau > 0):
            raise ValueError("nh_tau must be positive and finite, or None")
        if not all(math.isfinite(x) for x in (margin, point_radius, lookahead, goal_gain, path_tol, heading_gain,
                                              pref_bias)):
            raise ValueError("margin, point_radius, lookahead, goal_gain, path_tol, heading_gain and pref_bias must be "
                             "finite")
        if point_radius < 0:
            raise ValueError("point_radius must be non-negative")
        self.tau = float(tau)
        self.tau_obstacle = float(tau_obstacle)
        # default: farther than any neighbour can be and still reach us within ``tau`` at the largest closing speed
        self.neighbor_dist = float(2.0 * self.limits.v_max * self.tau + 2.0 * self.limits.radius
                                   if neighbor_dist is None else neighbor_dist)
        self.max_neighbors = int(max_neighbors)
        self.max_static = int(max_static)
        self.margin = float(margin)
        self.point_radius = float(point_radius)
        self.lookahead = float(lookahead)
        self.goal_gain = float(goal_gain)
        self.path_tol = float(path_tol)
        self.heading_gain = float(heading_gain)
        self.pref_bias = float(pref_bias)
        self.nh_tau = None if nh_tau is None else float(nh_tau)
        phi = 0.0
        nh_on = 0
        if self.nh_tau is not None:
            phi = self.limits.w_max * self.nh_tau
            if phi < math.pi:
                nh_on = 1
                phi = min(phi, 0.5 * math.pi)
        lim = self.limits
        self._prm = np.array([lim.v_max, self.tau, self.tau_obstacle, self.dt, self.neighbor_dist, lim.radius,
                              self.margin, self.point_radius, phi, self.pref_bias], dtype=np.float64)
        self._iprm = np.array([self.max_neighbors, self.max_static, nh_on], dtype=np.int64)

    # ------------------------------------------------------------------ array API
    def compute_velocity_arrays(self, pos, vel, pref, neigh=None, points=None, heading=None, *,
                                return_status: bool = False):
        """Collision-avoiding velocities from arrays only (no Python objects), for ``B`` robots.

        Layout (float64, world frame, cells / seconds):

        * ``pos[B, 2]`` positions ``(x, y)``; ``vel[B, 2]`` current velocities ``(vx, vy)`` (the ORCA base velocity);
          ``pref[B, 2]`` preferred velocities (any norm, it is projected into the ``v_max`` disc; pass zeros for a robot
          that should stay put but still yield).
        * ``neigh[B, K, 6]`` neighbour robots of robot ``b`` as ``(x, y, vx, vy, radius, is_static)`` with absolute
          positions. Rows with ``radius <= 0`` or any non-finite entry are padding and ignored. ``is_static >= 0.5``
          marks a robot that never yields (responsibility 1.0, horizon ``tau_obstacle``; its velocity columns are used as
          given, normally 0). The kernel drops rows beyond ``neighbor_dist`` and keeps the ``max_neighbors`` nearest, so a
          superset may be passed. The robot's own row must be absent.
        * ``points[B, M, 2]`` static obstacle points (absolute ``(x, y)``, NaN rows are padding), radius
          ``point_radius``; the ``max_static`` nearest within ``neighbor_dist`` are used. Optional.
        * ``heading[B]`` body heading ``theta``; only read when ``nh_tau`` is set.

        ``pref`` is rotated by ``pref_bias`` inside the kernel. Returns ``vel_new[B, 2]`` with ``|v| <= v_max``; with
        ``return_status=True`` also ``int64[B]`` that is 0 where the half-planes had a common point, -1 where none did
        and the minimum-penetration fallback (LP3) produced the velocity, and -2 where ``pos`` / ``vel`` (or ``heading``
        with ``nh_tau``) was not finite and the zero velocity was returned. Inputs of the wrong shape raise ValueError.
        """
        pos = _as_rows("pos", pos, 2)
        b = pos.shape[0]
        vel = _as_rows("vel", vel, 2, b)
        pref = _as_rows("pref", pref, 2, b)
        if neigh is None:
            neigh = np.zeros((b, 0, 6))
        neigh = np.ascontiguousarray(neigh, dtype=np.float64)
        if neigh.ndim != 3 or neigh.shape[0] != b or neigh.shape[2] != 6:
            raise ValueError(f"neigh must have shape [B, K, 6], got {neigh.shape}")
        k = neigh.shape[1]
        rows = neigh.reshape(b * k, 6)
        r_start = np.arange(b, dtype=np.int64) * k
        r_count = np.full(b, k, dtype=np.int64)
        if points is None:
            points = np.zeros((b, 0, 2))
        points = np.ascontiguousarray(points, dtype=np.float64)
        if points.ndim != 3 or points.shape[0] != b or points.shape[2] != 2:
            raise ValueError(f"points must have shape [B, M, 2], got {points.shape}")
        m = points.shape[1]
        pts = points.reshape(b * m, 2)
        p_start = np.arange(b, dtype=np.int64) * m
        p_count = np.full(b, m, dtype=np.int64)
        if heading is None:
            if self._iprm[2] == 1:
                raise ValueError("heading is required when nh_tau is set")
            theta = np.zeros(b)
        else:
            theta = np.ascontiguousarray(heading, dtype=np.float64).reshape(-1)
            if theta.shape[0] != b:
                raise ValueError(f"heading must have shape [B], got {np.shape(heading)} for B={b}")
        out = np.empty((b, 2))
        status = np.empty(b, dtype=np.int64)
        _orca_kernel(pos, vel, pref, theta, rows, r_start, r_count, pts, p_start, p_count, self._prm, self._iprm, out,
                     status)
        return (out, status) if return_status else out

    # ------------------------------------------------------------------ object API
    def compute_velocity(self, current_pose, current_vel, path: Path, obstacles: Obstacles) -> tuple[float, float, float]:
        pose = np.asarray(current_pose, dtype=np.float64).reshape(1, -1)[:, :3]
        vel = np.asarray(current_vel, dtype=np.float64).reshape(1, -1)[:, :3]
        out = self.compute_velocity_batch(pose, vel, [path], [obstacles])
        return float(out[0, 0]), float(out[0, 1]), float(out[0, 2])

    def compute_velocity_batch(self, poses: np.ndarray, vels: np.ndarray, paths: Sequence[Path],
                               obstacles: Sequence[Obstacles], *, return_status: bool = False):
        """``[B, 3]`` world-frame twists; equal to looping :meth:`compute_velocity` (same kernel, robots independent).

        A robot with a non-finite pose or velocity gets the zero twist (never NaN). With ``return_status=True`` the result
        is ``(twists, status)`` where ``status[B]`` is 0 (half-planes feasible), -1 (minimum-penetration fallback), -2
        (unusable input) or 0 for an empty / failed path (no avoidance was run).
        """
        if not (len(poses) == len(vels) == len(paths) == len(obstacles)):
            raise ValueError("poses, vels, paths and obstacles must have the same length")
        poses = _as_rows("poses", poses, 3)
        b = poses.shape[0]
        vels = _as_rows("vels", vels, 3, b)
        out = np.zeros((b, 3))
        if b == 0:
            return (out, np.zeros(0, dtype=np.int64)) if return_status else out

        # pack the Python objects into flat arrays with per-robot offsets
        p_len = np.zeros(b, dtype=np.int64)
        a_len = np.zeros(b, dtype=np.int64)
        s_len = np.zeros(b, dtype=np.int64)
        p_parts, a_parts, s_parts = [], [], []
        for i in range(b):
            path = paths[i]
            if path.success and path.points.shape[0] > 0:
                p_parts.append(path.points)
                p_len[i] = path.points.shape[0]
            ob = obstacles[i]
            n_a = ob.agents.shape[0]
            if n_a:
                a_parts.append(ob.agents)
                a_len[i] = n_a
            n_s = ob.points.shape[0]
            if n_s:
                s_parts.append(ob.points)
                s_len[i] = n_s
        path_pts = np.concatenate(p_parts) if p_parts else np.zeros((0, 2))
        rows = np.concatenate(a_parts) if a_parts else np.zeros((0, 6))
        pts = np.concatenate(s_parts) if s_parts else np.zeros((0, 2))
        p_start = np.cumsum(p_len) - p_len
        a_start = np.cumsum(a_len) - a_len
        s_start = np.cumsum(s_len) - s_len

        pos = np.ascontiguousarray(poses[:, :2])
        vel = np.ascontiguousarray(vels[:, :2])
        pref = np.empty((b, 2))
        _pref_kernel(pos, path_pts, p_start, p_len, self.lookahead, self.path_tol, float(self.limits.v_max),
                     self.goal_gain, pref)
        theta = np.ascontiguousarray(poses[:, 2])
        v_new = np.empty((b, 2))
        status = np.empty(b, dtype=np.int64)
        _orca_kernel(pos, vel, pref, theta, rows, a_start, a_len, pts, s_start, s_len, self._prm, self._iprm, v_new,
                     status)
        # a robot without a path, or with unusable input, holds: zero twist, no turning either
        valid = (p_len > 0) & (status != -2)
        _heading_rate(theta, v_new, pref, valid, bool(self._iprm[_NH_ON] == 1), float(self.limits.w_max),
                      self.heading_gain, _HEADING_MIN_SPEED, out)
        if return_status:
            status[(p_len == 0) & (status != -2)] = 0  # the avoidance result of a robot without a path is not used
            return out, status
        return out
