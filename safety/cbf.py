"""Control barrier function (CBF) safety filter: a velocity-level QP between the local planner and the controller.

Model and constraints
- Each robot is a single integrator ``p_dot = v``. For every sensed neighbour ``j`` (centre distance ``<= sense_dist``)
  the barrier is ``h_ij = |p_i - p_j|^2 - (r_i + r_j + margin)^2`` with ``r_i = limits.radius`` and ``r_j`` taken from
  ``Obstacles.agents[:, 4]``. Static points use the footprint radius ``static_radius`` (0.5 cell) instead of ``r_j``.
- With ``d = p_i - p_j`` and the unit normal ``n = d / |d|`` the condition ``h_dot >= -gamma h`` becomes the half-plane
  ``n . v_i >= share * (n . v_j - gamma * h / (2 |d|))``. Static points and robots flagged ``is_static`` never yield:
  ``share = 1`` and ``v_j = 0``. For a moving neighbour ``share = 0.5`` (reciprocity): the bound is scaled by the share
  and the neighbour's own velocity enters through ``n . v_j`` (the ``2 d . v_j`` term of ``h_dot``). If both robots
  of a pair apply velocities that satisfy their own constraint (each evaluated with the other's applied velocity),
  adding the two constraints gives ``h_dot >= -(2 share / (1 + share)) gamma h``, tighter than ``-gamma h`` for
  ``h >= 0``. With ``share = 1`` that sum no longer holds when both decide at once from stale velocities, which is
  why 0.5 is the default for fleets that all run this filter.
- ``|v| <= v_max`` is added as a disc constraint. Only the linear velocity is filtered; ``omega`` is clipped to
  ``w_max`` and passed through.

QP and solver
- ``min |v - v_cmd|^2`` subject to the half-planes and the disc, solved exactly in 2-D without scipy by the incremental
  (Seidel-type) projection method: start from the disc-clamped command; whenever a half-plane is violated by the
  current optimum, the new optimum lies on that constraint's line and is found as a clamped 1-D projection onto the
  interval cut out by the disc and all previously processed half-planes. An empty interval means the constraint set is
  infeasible. The result is verified against every constraint (tolerance ``1e-7``); a failed verification counts as
  infeasible.
- Infeasible set (e.g. the robot is boxed in by static obstacles inside the margin): the filter brakes and reports
  ``feasible=False``. It returns ``v = 0`` if 0 satisfies the constraints, otherwise the minimum-violation velocity
  (smallest achievable maximum constraint violation, ties broken towards the smallest speed, found by bisection on a
  uniform relaxation of the bounds). It never returns the raw command in that case.

Invalid data
- Non-finite or negative own pose/radius, a sensed neighbour whose radius is non-finite or negative, and a neighbour at
  exactly the robot's own position (this includes the robot listed among its own neighbours) leave no barrier to
  evaluate. Such a fault is handled like an infeasible set: the filter brakes on the constraints that are known and
  reports ``feasible=False``; it never passes the command through. Rows with a non-finite ``x``/``y`` are padding.
  A sensed moving neighbour without a finite velocity is assumed stationary and a NaN ``is_static`` flag counts as
  static. A non-finite command becomes a stop. Invalid configuration (NaN, non-positive ``v_max``/``gamma``, ...) raises.

Guarantee scope: single-integrator model, discretisation error absorbed by margin, feasible QP only. This is not an
unconditional zero-collision guarantee. The conditions under which the barrier argument holds:
- Time step. A step of length ``dt`` changes the barrier by ``h_next = h + dt * grad_h . v + dt^2 |v|^2``. For a static
  obstacle (full responsibility) the constraint gives ``h_next >= (1 - gamma dt) h + dt^2 |v|^2 >= 0`` for ``h >= 0``
  iff ``gamma * dt <= 1``. Above that the discrete step can jump over the barrier; the margin absorbs part of it
  (one robot charging one static point at ``v_max``: clearance 0.134 at ``gamma * dt = 1.5``, -0.32 at 2.0). The
  closed-loop tests cover ``gamma * dt`` in ``[0.1, 0.5]``.
- Sensing. An obstacle must be sensed before one step can take the robot through its barrier:
  ``sense_dist > r_i + r_j + margin + (|v_i| + |v_j|) * dt``. With a shorter range the constraint appears too late.
- Moving pairs. The reciprocity argument assumes both robots apply what they decided; neighbour velocities enter as
  reported (stale by one step when all robots decide at once) and a neighbour that changes its velocity within the
  step is not anticipated. Only the margin absorbs this, so pair safety is validated empirically, not proven.
- Static footprint. A static point is modelled as a disc of radius ``static_radius``, not the unit cell square, whose
  corners lie at ``sqrt(2)/2`` from the centre. A robot approaching a blocked cell diagonally can therefore overlap the
  cell corner by up to ``sqrt(2)/2 - static_radius - margin`` cells (0.057 with the defaults, independent of the robot
  radius). ``static_radius >= sqrt(2)/2 - margin`` removes the overlap but makes a one-cell-wide corridor infeasible
  (it needs ``r + static_radius + margin <= 1`` on each side), which is why the default is 0.5.
- Robots outside ``sense_dist`` are ignored, the start state must itself be feasible (``h >= 0``), and a plant with
  acceleration limits (the controller layer) tracks the filtered velocity with a lag that the filter does not model.

Batch
- ``filter_batch`` packs the per-robot ``Obstacles`` into padded arrays and calls a Numba ``prange`` kernel over the
  robots (:func:`filter_arrays`). Every robot writes only its own row, so the result does not depend on the thread
  count and equals looping :meth:`CBFSafetyFilter.filter`.
"""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np
from numba import njit, prange

from planners.types import Obstacles, RobotLimits

from .base import BaseSafetyFilter

_TOL_PASS = 1e-9      # slack below which a constraint counts as violated by the raw command
_TOL_VERIFY = 1e-7    # tolerance of the final feasibility verification and of the ``active`` test
_TOL_PAR = 1e-9       # |n_j . t| below which two constraint lines are treated as parallel
_BRAKE_ITERS = 60     # bisection steps of the minimum-violation fallback


def _check_params(v_max, gamma, margin, sense_dist, static_radius, share) -> None:
    """Reject NaN/inf and out-of-range parameters (plain ``<=`` tests let NaN through). ``sense_dist`` may be ``inf``."""
    if not (math.isfinite(v_max) and v_max > 0 and math.isfinite(gamma) and gamma > 0 and math.isfinite(margin)
            and margin >= 0 and sense_dist > 0 and math.isfinite(static_radius) and static_radius >= 0
            and 0.0 < share <= 1.0):
        raise ValueError("need finite v_max > 0, gamma > 0, margin >= 0, static_radius >= 0 and 0 < share <= 1 and "
                         f"sense_dist > 0; got v_max={v_max}, gamma={gamma}, margin={margin}, sense_dist={sense_dist}, "
                         f"static_radius={static_radius}, share={share}")


@njit(cache=True)
def _build(px, py, radius, neigh, pts, vmax, gamma, margin, sense, static_r, share, nbuf, bbuf):
    """Fill ``nbuf``/``bbuf`` with the constraints ``n . v >= b`` that can bind; return (count, sensed, min_h, fault).

    Constraints whose bound is below ``-v_max`` hold for every admissible velocity and are only counted, not stored.
    ``fault`` is set when a sensed obstacle has no usable barrier (invalid radius, or centre at the robot's own
    position); it is counted as sensed but contributes no constraint. The own state must be finite (checked by the caller).
    """
    cnt = 0
    sensed = 0
    min_h = np.inf
    fault = False
    sense2 = sense * sense
    for k in range(neigh.shape[0] + pts.shape[0]):
        is_agent = k < neigh.shape[0]
        if is_agent:
            ox = neigh[k, 0]
            oy = neigh[k, 1]
        else:
            ox = pts[k - neigh.shape[0], 0]
            oy = pts[k - neigh.shape[0], 1]
        if not (np.isfinite(ox) and np.isfinite(oy)):   # NaN rows are padding
            continue
        dx = px - ox
        dy = py - oy
        d2 = dx * dx + dy * dy
        if d2 > sense2:
            continue
        vjx = 0.0
        vjy = 0.0
        s = 1.0
        if is_agent:
            if not (np.isfinite(neigh[k, 4]) and neigh[k, 4] >= 0.0):
                fault = True
                sensed += 1
                continue
            rr = radius + neigh[k, 4] + margin
            if neigh[k, 5] <= 0.5:      # a NaN flag is not <= 0.5: unknown status counts as static (never yields)
                s = share
                if np.isfinite(neigh[k, 2]) and np.isfinite(neigh[k, 3]):
                    vjx = neigh[k, 2]
                    vjy = neigh[k, 3]
        else:
            rr = radius + static_r + margin
        h = d2 - rr * rr
        sensed += 1
        if h < min_h:
            min_h = h
        dist = math.sqrt(d2)
        if dist < 1e-9:      # coincident centres have no escape direction (typically the robot listed as its own neighbour)
            fault = True
            continue
        nx = dx / dist
        ny = dy / dist
        b = s * (nx * vjx + ny * vjy - gamma * h / (2.0 * dist))
        if b < -vmax - 1e-12:
            continue
        nbuf[cnt, 0] = nx
        nbuf[cnt, 1] = ny
        bbuf[cnt] = b
        cnt += 1
    return cnt, sensed, min_h, fault


@njit(cache=True)
def _solve(tx, ty, nbuf, bbuf, cnt, vmax, relax):
    """Closest point to ``(tx, ty)`` in ``{|v| <= vmax, n_k . v >= b_k - relax}``; last value False if empty."""
    vx = tx
    vy = ty
    big = max(abs(vx), abs(vy))
    if big > vmax:      # rescale by the larger component first: squaring a ~1e200 command would overflow the norm
        vx *= vmax / big
        vy *= vmax / big
    nrm = math.sqrt(vx * vx + vy * vy)
    if nrm > vmax:
        vx *= vmax / nrm
        vy *= vmax / nrm
    for k in range(cnt):
        nx = nbuf[k, 0]
        ny = nbuf[k, 1]
        bk = bbuf[k] - relax
        if nx * vx + ny * vy >= bk - 1e-12:
            continue
        # The optimum of constraints 0..k lies on line k: v = q + tau * t.
        qx = bk * nx
        qy = bk * ny
        ux = -ny
        uy = nx
        r2 = vmax * vmax - bk * bk
        if r2 < 0.0:
            if abs(bk) > vmax + 1e-9:
                return vx, vy, False
            r2 = 0.0
        hi = math.sqrt(r2)
        lo = -hi
        for j in range(k):
            mx = nbuf[j, 0]
            my = nbuf[j, 1]
            c = mx * ux + my * uy
            e = (bbuf[j] - relax) - (mx * qx + my * qy)     # need c * tau >= e
            if abs(c) < _TOL_PAR:
                if e > 1e-8:
                    return vx, vy, False
                continue
            if c > 0.0:
                if e / c > lo:
                    lo = e / c
            else:
                if e / c < hi:
                    hi = e / c
        if lo > hi:
            if lo - hi > 1e-9:
                return vx, vy, False
            tau = 0.5 * (lo + hi)
        else:
            tau = (tx - qx) * ux + (ty - qy) * uy
            if tau < lo:
                tau = lo
            elif tau > hi:
                tau = hi
        vx = qx + tau * ux
        vy = qy + tau * uy
    return vx, vy, True


@njit(cache=True)
def _violation(vx, vy, nbuf, bbuf, cnt, vmax):
    """Largest violation of the speed bound and of the stored half-planes at ``v`` (<= 0 means satisfied)."""
    worst = math.sqrt(vx * vx + vy * vy) - vmax
    for k in range(cnt):
        s = bbuf[k] - (nbuf[k, 0] * vx + nbuf[k, 1] * vy)
        if s > worst:
            worst = s
    return worst


@njit(cache=True)
def _brake(nbuf, bbuf, cnt, vmax):
    """Braking fallback for an infeasible set: 0 if it satisfies everything, else the minimum-violation velocity."""
    bmax = -np.inf
    for k in range(cnt):
        if bbuf[k] > bmax:
            bmax = bbuf[k]
    if bmax <= _TOL_PASS:
        return 0.0, 0.0, True
    lo = 0.0
    hi = bmax        # v = 0 violates every bound by at most bmax, so relax = bmax is feasible
    bx = 0.0
    by = 0.0
    for _ in range(_BRAKE_ITERS):
        mid = 0.5 * (lo + hi)
        vx, vy, ok = _solve(0.0, 0.0, nbuf, bbuf, cnt, vmax, mid)
        if ok:
            hi = mid
            bx = vx
            by = vy
        else:
            lo = mid
    if hi > bmax - 1e-8:     # moving cannot reduce the worst violation: brake exactly
        return 0.0, 0.0, False
    return bx, by, False


@njit(cache=True)
def _filter_one(px, py, cx, cy, radius, neigh, pts, vmax, gamma, margin, sense, static_r, share, nbuf, bbuf):
    if np.isfinite(px) and np.isfinite(py) and np.isfinite(radius) and radius >= 0.0:
        cnt, sensed, min_h, fault = _build(px, py, radius, neigh, pts, vmax, gamma, margin, sense, static_r, share,
                                           nbuf, bbuf)
    else:       # no usable own state: nothing can be evaluated
        cnt = 0
        sensed = 0
        min_h = np.inf
        fault = True
    cmd_ok = bool(np.isfinite(cx) and np.isfinite(cy))
    ox0 = cx
    oy0 = cy
    if not cmd_ok:
        ox0 = 0.0
        oy0 = 0.0
    viol = _violation(ox0, oy0, nbuf, bbuf, cnt, vmax)
    feasible = True
    if fault:       # fail closed: never pass the command through when a constraint cannot be built
        ox, oy, _ = _brake(nbuf, bbuf, cnt, vmax)
        feasible = False
    elif viol <= _TOL_PASS:
        ox = ox0
        oy = oy0
    else:
        ox, oy, ok = _solve(ox0, oy0, nbuf, bbuf, cnt, vmax, 0.0)
        if ok and _violation(ox, oy, nbuf, bbuf, cnt, vmax) > _TOL_VERIFY:
            ok = False
        if not ok:
            ox, oy, feasible = _brake(nbuf, bbuf, cnt, vmax)
    modified = (ox != cx) or (oy != cy) or (not cmd_ok)
    active = 0
    if modified:
        for k in range(cnt):
            if nbuf[k, 0] * ox + nbuf[k, 1] * oy - bbuf[k] <= _TOL_VERIFY:
                active += 1
        if math.sqrt(ox * ox + oy * oy) >= vmax - _TOL_VERIFY:
            active += 1
    return ox, oy, active, feasible, modified, min_h, sensed


@njit(cache=True, parallel=True)
def _kernel(pos, cmd, neigh, pts, radius, vmax, gamma, margin, sense, static_r, share, nbuf, bbuf,
            out, active, feasible, modified, min_h, sensed):
    for i in prange(pos.shape[0]):
        ox, oy, a, f, m, mh, sn = _filter_one(pos[i, 0], pos[i, 1], cmd[i, 0], cmd[i, 1], radius[i], neigh[i], pts[i],
                                              vmax, gamma, margin, sense, static_r, share, nbuf[i], bbuf[i])
        out[i, 0] = ox
        out[i, 1] = oy
        active[i] = a
        feasible[i] = f
        modified[i] = m
        min_h[i] = mh
        sensed[i] = sn


def filter_arrays(pos, v_cmd, neigh, static_pts, radius, v_max: float, gamma: float = 2.0, margin: float = 0.15,
                  sense_dist: float = 6.0, static_radius: float = 0.5, share: float = 0.5) -> tuple[np.ndarray, dict]:
    """Filter the linear velocity of ``B`` robots given as arrays (the entry point of the kinematic backend).

    Layout (all ``float64``, batch dimension first; the same neighbour set may be broadcast by the caller):
    - ``pos[B, 2]``: robot centres ``(x, y)``; ``v_cmd[B, 2]``: commanded linear velocity ``(vx, vy)``.
    - ``neigh[B, K, 6]``: per robot ``K`` other robots as ``(x, y, vx, vy, radius, is_static)``, the row layout of
      ``Obstacles.agents``. Rows with a NaN ``x`` or ``y`` are padding and ignored; the robot itself must not be listed.
    - ``static_pts[B, M, 2]``: per robot ``M`` static obstacle points (cell centres); NaN rows are padding.
    - ``radius``: body radius of the robot, a scalar or ``[B]``. ``None`` arrays mean "no neighbours / no points".

    Returns ``(v_safe[B, 2], info)`` with ``info`` arrays of length ``B``: ``active`` (int, binding constraints incl. the
    speed bound, 0 for an unmodified command), ``feasible`` (bool), ``modified`` (bool, output differs from the
    command), ``min_h`` (smallest barrier value among sensed obstacles, ``inf`` if none) and ``n_constraints`` (int,
    obstacles within ``sense_dist``). Rows are independent; the result does not depend on the thread count. A row with
    invalid data (non-finite own pose/radius, unusable neighbour radius, coincident centre; see the module docstring)
    brakes and reports ``feasible=False`` without affecting the other rows. Invalid parameters raise ``ValueError``.
    """
    pos = np.ascontiguousarray(pos, dtype=np.float64)
    cmd = np.ascontiguousarray(v_cmd, dtype=np.float64)
    if pos.ndim != 2 or pos.shape[1] != 2 or cmd.shape != pos.shape:
        raise ValueError(f"pos and v_cmd must both be [B, 2]; got {pos.shape} and {cmd.shape}")
    b = pos.shape[0]
    neigh = np.full((b, 0, 6), np.nan) if neigh is None else np.ascontiguousarray(neigh, dtype=np.float64)
    pts = np.full((b, 0, 2), np.nan) if static_pts is None else np.ascontiguousarray(static_pts, dtype=np.float64)
    if neigh.ndim != 3 or neigh.shape[0] != b or neigh.shape[2] != 6:
        raise ValueError(f"neigh must be [B, K, 6], got {neigh.shape}")
    if pts.ndim != 3 or pts.shape[0] != b or pts.shape[2] != 2:
        raise ValueError(f"static_pts must be [B, M, 2], got {pts.shape}")
    rad = np.ascontiguousarray(np.broadcast_to(np.asarray(radius, dtype=np.float64), (b,)))
    _check_params(v_max, gamma, margin, sense_dist, static_radius, share)
    nbuf = np.empty((b, neigh.shape[1] + pts.shape[1], 2))
    bbuf = np.empty((b, neigh.shape[1] + pts.shape[1]))
    out = np.zeros((b, 2))
    active = np.zeros(b, dtype=np.int64)
    feasible = np.ones(b, dtype=np.bool_)
    modified = np.zeros(b, dtype=np.bool_)
    min_h = np.full(b, np.inf)
    sensed = np.zeros(b, dtype=np.int64)
    if b:
        _kernel(pos, cmd, neigh, pts, rad, float(v_max), float(gamma), float(margin), float(sense_dist),
                float(static_radius), float(share), nbuf, bbuf, out, active, feasible, modified, min_h, sensed)
    return out, {"active": active, "feasible": feasible, "modified": modified, "min_h": min_h, "n_constraints": sensed}


def pack_obstacles(obstacles: Sequence[Obstacles]) -> tuple[np.ndarray, np.ndarray]:
    """Pad per-robot :class:`Obstacles` into ``neigh[B, K, 6]`` and ``static_pts[B, M, 2]`` (NaN padding)."""
    b = len(obstacles)
    k = max((o.agents.shape[0] for o in obstacles), default=0)
    m = max((o.points.shape[0] for o in obstacles), default=0)
    neigh = np.full((b, k, 6), np.nan)
    pts = np.full((b, m, 2), np.nan)
    for i, o in enumerate(obstacles):
        neigh[i, :o.agents.shape[0]] = o.agents
        pts[i, :o.points.shape[0]] = o.points
    return neigh, pts


class CBFSafetyFilter(BaseSafetyFilter):
    """CBF-QP velocity filter (see the module docstring for the model, the solver and the scope of the guarantee).

    ``gamma`` is the barrier decay rate [1/s], ``margin`` the extra clearance added to every barrier radius [cells],
    ``sense_dist`` the sensing range for neighbours and static points [cells], ``static_radius`` the footprint radius
    of a static point (half a cell) and ``share`` the responsibility share for moving neighbours (0.5 = reciprocal).
    """

    name = "cbf"

    def __init__(self, limits: RobotLimits | None = None, gamma: float = 2.0, margin: float = 0.15,
                 sense_dist: float = 6.0, static_radius: float = 0.5, share: float = 0.5, **_: object) -> None:
        super().__init__(limits)
        _check_params(self.limits.v_max, gamma, margin, sense_dist, static_radius, share)
        if not (math.isfinite(self.limits.w_max) and self.limits.w_max >= 0 and math.isfinite(self.limits.radius)
                and self.limits.radius >= 0):
            raise ValueError(f"need finite limits.w_max >= 0 and limits.radius >= 0; got {self.limits}")
        self.gamma = float(gamma)
        self.margin = float(margin)
        self.sense_dist = float(sense_dist)
        self.static_radius = float(static_radius)
        self.share = float(share)

    def _params(self) -> tuple:
        return (float(self.limits.v_max), self.gamma, self.margin, self.sense_dist, self.static_radius, self.share)

    def _omega(self, w) -> np.ndarray:
        w = np.asarray(w, dtype=np.float64)
        return np.clip(np.where(np.isfinite(w), w, 0.0), -self.limits.w_max, self.limits.w_max)

    def filter(self, pose, twist_cmd, obstacles: Obstacles) -> tuple[np.ndarray, dict]:
        pose_in = np.asarray(pose, dtype=np.float64)
        cmd_in = np.asarray(twist_cmd, dtype=np.float64)
        pose, cmd = pose_in.reshape(-1), cmd_in.reshape(-1)
        if pose.size not in (2, 3) or cmd.size != 3:
            raise ValueError(f"pose must be (x, y[, theta]) and twist_cmd (vx, vy, omega); got {pose_in.shape}, {cmd_in.shape}")
        agents = np.ascontiguousarray(obstacles.agents)
        points = np.ascontiguousarray(obstacles.points)
        n = agents.shape[0] + points.shape[0]
        vx, vy, active, feasible, modified, min_h, sensed = _filter_one(
            pose[0], pose[1], cmd[0], cmd[1], float(self.limits.radius), agents, points, *self._params(),
            np.empty((n, 2)), np.empty(n))
        omega = float(self._omega(cmd[2]))
        safe = np.array([vx, vy, omega])
        modified = bool(modified or safe[2] != cmd[2])     # a plain bool: numpy bools break json.dumps
        info = {"active": int(active), "feasible": bool(feasible), "modified": modified, "min_h": float(min_h),
                "n_constraints": int(sensed)}
        return safe, info

    def filter_arrays(self, pos, v_cmd, neigh, static_pts, radius=None) -> tuple[np.ndarray, dict]:
        """:func:`filter_arrays` with this filter's parameters; ``radius`` defaults to ``limits.radius``."""
        radius = self.limits.radius if radius is None else radius
        v_max, gamma, margin, sense, static_r, share = self._params()
        return filter_arrays(pos, v_cmd, neigh, static_pts, radius, v_max, gamma, margin, sense, static_r, share)

    def filter_batch(self, poses: np.ndarray, twist_cmds: np.ndarray, obstacles: Sequence[Obstacles]) -> tuple[np.ndarray, dict]:
        poses = np.asarray(poses, dtype=np.float64)
        cmds = np.asarray(twist_cmds, dtype=np.float64)
        if poses.ndim != 2 or poses.shape[1] < 2 or cmds.shape != (poses.shape[0], 3) or len(obstacles) != poses.shape[0]:
            raise ValueError("poses [B, 3], twist_cmds [B, 3] and obstacles (length B) must agree")
        neigh, pts = pack_obstacles(obstacles)
        lin, info = self.filter_arrays(poses[:, :2], cmds[:, :2], neigh, pts)
        out = np.empty((poses.shape[0], 3))
        out[:, :2] = lin
        out[:, 2] = self._omega(cmds[:, 2])
        info["modified"] = info["modified"] | (out[:, 2] != cmds[:, 2])
        return out, info
