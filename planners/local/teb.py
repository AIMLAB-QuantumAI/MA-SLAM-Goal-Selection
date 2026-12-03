"""Timed Elastic Band (TEB) local planner, numpy implementation of a reduced TEB.

Every call takes the next stretch of the global path (``n_poses`` poses, default 10), builds a *timed elastic band* -- a
sequence of poses ``x_0 .. x_{n-1}`` joined by time intervals ``dT_0 .. dT_{n-2}`` -- and minimises

    E = w_path * sum |x_i - ref_i|^2                                    path following (via points)
      + w_obs  * sum max(0, d_min - |x_i - o_j(t_i)|)^2                 obstacle repulsion (hinge on the clearance)
      + w_vel  * sum max(0, |D_i| / dT_i - v_lim_i)^2                   velocity limit
      + w_acc  * sum max(0, |a_i| - a_max)^2                            acceleration limit (incl. the current velocity)
      + w_time * sum dT_i                                               time optimality

with a fixed number of L-BFGS iterations (Armijo backtracking, so the recorded cost trace never increases). The command is
the velocity of the first band segment, ``(x_1 - x_0) / dT_0``.

Simplifications versus the original TEB (Roesmann et al.):
- The robot is holonomic in the world frame, so there is no non-holonomic kinematics constraint and no turning-rate or
  backward-motion terms; ``omega`` is a proportional heading controller towards the direction of travel.
- Path following uses fixed via points ``ref_i`` sampled on the global path (the lateral offset of the pose decays
  linearly over the band) instead of the graph-based path-following of the original.
- Obstacles are discs (static points of radius 0.5, agents with their radius) with a hinge on the centre distance; agents
  are predicted with constant velocity at the current band times, and the gradient does not flow through those times.
- Instead of exploring homotopy classes in parallel, a few deterministic lateral "bulge" seeds (nominal, +-0.6, +-1.2 cells)
  are costed and the cheapest is optimised; ties go to the left (+90 deg from the path direction).
- The speed limit per segment follows a fixed end-of-path ramp (constant deceleration), which replaces the terminal-velocity
  constraint of TEB and makes the robot stop at the goal; the last pose is pinned to the goal when the band reaches it. It
  is also capped where the band turns (``v^2 <= 0.45 a_max L / sin(phi / 2)`` for a turn ``phi`` between segments of length
  ``L``): the corners of a grid path taken at full speed put the acceleration terms so far out of range that the band folds
  through the walls of a one-cell corridor.
- The time intervals are seeded by a forward pass that starts from the current velocity and never accelerates faster than
  ``0.9 a_max`` (a jump to full speed makes the acceleration terms dominate and, for ``v_max / a_max`` of a couple of
  seconds, leaves the band standing still or running backwards).
- Nothing is carried over between calls (no warm start, no band resizing): the planner is stateless and deterministic.
- Time intervals are optimised in log space (positivity). The obstacle term is soft, so a band can be pushed through a
  fully blocked passage. Three additions, none of them part of TEB, deal with that: (1) when a band segment within
  ``hold_range`` of the robot still passes through the footprint of a static obstacle the way is closed and the robot holds
  position (a first step of such a band is noise: without this the robot chatters in front of a door); (2) a governor limits
  the closing speed towards every obstacle to what the robot can stop from (``sqrt(2 a_brake gap)``) and removes only the
  inward part of the velocity, so the robot slows down early and slides along what it has come close to instead of freezing;
  (3) a final guard shortens the command until the next control step keeps the body out of the touching distance of every
  static obstacle (and of the predicted agent positions).
"""
from __future__ import annotations

import math

import numpy as np

from ..types import Obstacles, Path, RobotLimits
from .base import BaseLocalPlanner
from .dwa import (STATIC_POINT_RADIUS, as_state, check_setup, heading_rate, limit_twist, path_reference, point_at,
                  project_on_polyline, speed_profile)


class _Band:
    """Problem data of one optimisation (everything the cost needs besides the decision variables)."""

    __slots__ = ("n", "ref", "vlim", "pin_end", "pts", "pt_dmin", "ag_pos", "ag_vel", "ag_dmin", "v_cur")


class TEBPlanner(BaseLocalPlanner):
    """Reduced Timed Elastic Band planner (see the module docstring for what is simplified).

    Parameters (keyword, defaults in brackets)
    - ``n_poses`` [10] (8..12 recommended), ``spacing`` [0.6 cells]: band size and pose spacing along the path (the band is
      compressed when the path ends sooner). The band span, ``spacing * (n_poses - 1)`` = 5.4 cells, is the look-ahead.
    - ``iterations`` [20]: L-BFGS iterations (upper bound; stops earlier at a vanishing gradient).
    - ``inflation`` [0.25 cells]: clearance kept beyond touching distance (``d_min = radius + r_obstacle + inflation``).
    - ``w_path`` [1.0], ``w_obs`` [30.0], ``w_vel`` [50.0], ``w_acc`` [2.0], ``w_time`` [1.0]: term weights.
    - ``stop_decel`` [``a_max / 2``], ``stop_tol`` [0.05 cells]: end-of-path speed ramp and stop distance.
    - ``heading_gain`` [3.0 1/s]: proportional gain of the yaw-rate command.
    - ``guard_margin`` [0.1 cells], ``a_brake`` [``a_max / 2``]: surface gap and deceleration of the closing-speed governor;
      ``hold_range`` [2.0 cells]: how far ahead a band passing through a static obstacle makes the robot hold position.
    - ``rel_tol`` [2e-4]: stop iterating once an iteration lowers the cost by less than this fraction (min. 1 absolute).
    - ``seed``: kept for interface symmetry; the planner has no random component.

    ``last_info`` after each optimised call: ``cost_trace`` (cost after every accepted iteration, first entry = seeded band),
    ``cost_initial``, ``cost_final``, ``iterations``, ``seed_offset`` (lateral bulge of the chosen seed), ``band`` ``[n, 2]``,
    ``times`` ``[n-1]`` and ``blocked`` (the band runs through an obstacle, so the robot holds position).
    """

    name = "teb"

    def __init__(self, limits: RobotLimits | None = None, dt: float = 0.25, seed: int = 0, n_poses: int = 10,
                 spacing: float = 0.6, iterations: int = 20, inflation: float = 0.25,
                 w_path: float = 1.0, w_obs: float = 30.0, w_vel: float = 50.0, w_acc: float = 2.0, w_time: float = 1.0,
                 stop_decel: float | None = None, stop_tol: float = 0.05, heading_gain: float = 3.0, rel_tol: float = 2e-4,
                 guard_margin: float = 0.1, a_brake: float | None = None, hold_range: float = 2.0, **_: object) -> None:
        super().__init__(limits=limits, dt=dt)
        check_setup(self.limits, self.dt)
        if int(n_poses) < 3:
            raise ValueError("n_poses must be at least 3")
        self.seed = int(seed)
        self.n_poses = int(n_poses)
        self.spacing = float(spacing)
        self.iterations = int(iterations)
        self.inflation = float(inflation)
        self.w_path, self.w_obs, self.w_vel, self.w_acc, self.w_time = (
            float(w_path), float(w_obs), float(w_vel), float(w_acc), float(w_time))
        self.stop_decel = float(stop_decel) if stop_decel is not None else 0.5 * self.limits.a_max
        self.guard_margin = float(guard_margin)
        self.hold_range = float(hold_range)
        self.a_brake = float(a_brake) if a_brake is not None else 0.5 * self.limits.a_max
        self.stop_tol = float(stop_tol)
        self.heading_gain = float(heading_gain)
        self.rel_tol = float(rel_tol)
        self._tau_lo, self._tau_hi = math.log(5e-3), math.log(5.0)
        self.last_info: dict = {}

    # -- cost and gradient ------------------------------------------------------------------------------------------
    def _cost_grad(self, z: np.ndarray, b: _Band) -> tuple[float, np.ndarray]:
        n = b.n
        X = z[:2 * n].reshape(n, 2)
        tau = z[2 * n:]
        T = np.exp(np.clip(tau, self._tau_lo, self._tau_hi))
        live = (tau >= self._tau_lo) & (tau <= self._tau_hi)
        gX = np.zeros((n, 2))
        gT = np.zeros(n - 1)
        cost = 0.0

        diff = X[1:] - b.ref[1:]
        cost += self.w_path * float(np.sum(diff * diff))
        gX[1:] += 2.0 * self.w_path * diff

        if len(b.pts):
            dv = X[1:, None, :] - b.pts[None, :, :]
            d = np.maximum(np.sqrt(np.einsum("ijk,ijk->ij", dv, dv)), 1e-9)
            pen = np.maximum(b.pt_dmin - d, 0.0)
            cost += self.w_obs * float(np.sum(pen * pen))
            gX[1:] -= 2.0 * self.w_obs * np.sum((pen / d)[:, :, None] * dv, axis=1)
        if len(b.ag_pos):
            tt = np.cumsum(T)                                        # pose i is reached after dT_0 .. dT_{i-1}
            apos = b.ag_pos[None, :, :] + b.ag_vel[None, :, :] * tt[:, None, None]
            dv = X[1:, None, :] - apos
            d = np.maximum(np.sqrt(np.einsum("ijk,ijk->ij", dv, dv)), 1e-9)
            pen = np.maximum(b.ag_dmin[None, :] - d, 0.0)
            cost += self.w_obs * float(np.sum(pen * pen))
            gX[1:] -= 2.0 * self.w_obs * np.sum((pen / d)[:, :, None] * dv, axis=1)

        D = X[1:] - X[:-1]
        Ln = np.maximum(np.linalg.norm(D, axis=1), 1e-9)
        h = np.maximum(Ln / T - b.vlim, 0.0)
        cost += self.w_vel * float(np.sum(h * h))
        gD = (2.0 * self.w_vel * h / T)[:, None] * (D / Ln[:, None])
        gT += 2.0 * self.w_vel * h * (-Ln / (T * T))

        V = D / T[:, None]
        gV = np.zeros_like(V)
        a_max = self.limits.a_max
        dV = V[1:] - V[:-1]
        Ta = 0.5 * (T[1:] + T[:-1])
        a = dV / Ta[:, None]
        an = np.maximum(np.linalg.norm(a, axis=1), 1e-9)
        ha = np.maximum(an - a_max, 0.0)
        cost += self.w_acc * float(np.sum(ha * ha))
        ga = (2.0 * self.w_acc * ha / an)[:, None] * a
        gV[1:] += ga / Ta[:, None]
        gV[:-1] -= ga / Ta[:, None]
        dTa = -np.sum(ga * a, axis=1) / Ta
        gT[1:] += 0.5 * dTa
        gT[:-1] += 0.5 * dTa
        a0 = (V[0] - b.v_cur) / self.dt                              # acceleration needed to reach the first segment speed
        a0n = max(float(np.linalg.norm(a0)), 1e-9)
        h0 = max(a0n - a_max, 0.0)
        cost += self.w_acc * h0 * h0
        gV[0] += (2.0 * self.w_acc * h0 / a0n / self.dt) * a0

        gD += gV / T[:, None]
        gT += -np.sum(gV * V, axis=1) / T
        cost += self.w_time * float(np.sum(T))
        gT += self.w_time

        gX[1:] += gD
        gX[:-1] -= gD
        gX[0] = 0.0
        if b.pin_end:
            gX[-1] = 0.0
        grad = np.concatenate([gX.ravel(), gT * T * live])
        return cost, grad

    # -- optimiser --------------------------------------------------------------------------------------------------
    def _lbfgs(self, z: np.ndarray, b: _Band, m: int = 6):
        f, g = self._cost_grad(z, b)
        trace = [f]
        S: list[np.ndarray] = []
        Y: list[np.ndarray] = []
        it = 0
        for it in range(1, self.iterations + 1):
            gn = float(np.linalg.norm(g))
            if gn < 1e-7:
                break
            q = g.copy()
            hist = []
            for s, y in zip(reversed(S), reversed(Y)):
                rho = 1.0 / float(y @ s)
                al = rho * float(s @ q)
                q -= al * y
                hist.append((rho, al, s, y))
            gamma = float(S[-1] @ Y[-1]) / float(Y[-1] @ Y[-1]) if S else min(1.0, 1.0 / gn)
            r = gamma * q
            for rho, al, s, y in reversed(hist):
                r += s * (al - rho * float(y @ r))
            d = -r
            gd = float(g @ d)
            if gd >= 0.0:
                d, gd = -g, -float(g @ g)
            t = 1.0
            accepted = False
            for _ in range(14):
                zn = z + t * d
                fn, gnew = self._cost_grad(zn, b)
                if fn <= f + 1e-4 * t * gd:
                    accepted = True
                    break
                t *= 0.5
            if not accepted:
                break
            s_k, y_k = zn - z, gnew - g
            if float(s_k @ y_k) > 1e-12:
                S.append(s_k)
                Y.append(y_k)
                if len(S) > m:
                    S.pop(0)
                    Y.pop(0)
            done = (f - fn) <= self.rel_tol * max(1.0, abs(f))
            z, f, g = zn, fn, gnew
            trace.append(f)
            if done:
                break
        return z, trace, it

    # -- band construction ------------------------------------------------------------------------------------------
    def _initial_times(self, X: np.ndarray, vlim: np.ndarray, v_cur: np.ndarray) -> np.ndarray:
        """Time intervals of a band that already respects the acceleration limit: a forward pass starting from the current
        velocity along the first segment, each segment ramping up by at most ``0.9 a_max`` (implicit in its own duration)
        and never faster than ``vlim``. Seeding from ``L / vlim`` instead (a jump to full speed) starts the acceleration
        terms so far out of range that the optimiser can end in a band that stands still or runs backwards when
        ``v_max / a_max`` is large."""
        D = np.diff(X, axis=0)
        Ln = np.linalg.norm(D, axis=1)
        a = 0.45 * self.limits.a_max                               # 0.9 a_max, halved for the mean interval Ta = (T + T') / 2
        t0 = D[0] / max(float(Ln[0]), 1e-12)
        v_prev = float(np.clip(v_cur @ t0 + 0.9 * self.limits.a_max * self.dt, 0.0, vlim[0]))
        T = np.empty(len(Ln))
        t_prev = self.dt
        for i, L in enumerate(Ln):
            L = max(float(L), 1e-6)
            if i == 0:
                v = max(v_prev, 1e-3)
            else:
                b = v_prev + a * t_prev
                v = min(0.5 * (b + math.sqrt(b * b + 4.0 * a * L)), float(vlim[i]))
                v = max(v, 1e-3)
            T[i] = L / v
            v_prev, t_prev = v, T[i]
        return np.clip(T, math.exp(self._tau_lo), math.exp(self._tau_hi))

    def _build(self, pose: np.ndarray, vel: np.ndarray, pts: np.ndarray, obstacles: Obstacles):
        lim = self.limits
        xy = pose[:2]
        if len(pts) == 1:                                            # a bare goal point: straight line from the pose
            pts = np.vstack([xy, pts[0]])
        s, lateral, cum, seglen = project_on_polyline(xy, pts)
        total = float(cum[-1])
        n = self.n_poses
        along = max(total - s, 0.0)
        span = min(self.spacing * (n - 1), along)
        pin_end = along <= self.spacing * (n - 1) + 1e-9
        proj, _ = point_at(pts, cum, seglen, s)
        offset = xy - proj
        fr = np.arange(n) / (n - 1.0)
        ref = np.zeros((n, 2))
        tang = np.zeros((n, 2))
        for i in range(n):
            p, tg = point_at(pts, cum, seglen, s + fr[i] * span)
            ref[i] = p + (1.0 - fr[i]) * offset                      # the lateral offset decays along the band
            tang[i] = tg
        ref[0] = xy
        remaining = along + lateral
        r_i = np.maximum(remaining - fr[:-1] * span, 0.0)
        r_i[0] = remaining
        vlim = np.array([speed_profile(r, lim.v_max, self.stop_decel, self.dt) for r in r_i])
        # turning cap: changing direction by phi at speed v within one segment (time L / v) takes an acceleration
        # 2 v sin(phi / 2) / (L / v); staying below 0.9 a_max needs v^2 <= 0.45 a_max L / sin(phi / 2). Without it the
        # corners of a grid path start the acceleration terms so far out of range that the band folds through the walls
        seg = np.diff(ref, axis=0)
        seg_len = np.maximum(np.linalg.norm(seg, axis=1), 1e-9)
        cosang = np.clip(np.einsum("ik,ik->i", seg[:-1], seg[1:]) / (seg_len[:-1] * seg_len[1:]), -1.0, 1.0)
        turn = np.sqrt(0.45 * lim.a_max * 0.5 * (seg_len[:-1] + seg_len[1:]) / np.maximum(np.sin(0.5 * np.arccos(cosang)), 1e-3))
        vlim[:-1] = np.minimum(vlim[:-1], turn)
        vlim[1:] = np.minimum(vlim[1:], turn)
        vlim = np.maximum(vlim, 0.05)                                # a strictly positive limit keeps dT finite

        b = _Band()
        b.n, b.pin_end, b.vlim, b.v_cur = n, pin_end, vlim, vel[:2].copy()
        reach = span + lim.v_max * 1.5 + 2.5
        pp = obstacles.points
        if len(pp):
            dd = pp - xy
            pp = pp[np.einsum("ij,ij->i", dd, dd) <= reach * reach]
        b.pts, b.pt_dmin = pp, lim.radius + STATIC_POINT_RADIUS + self.inflation
        ag = obstacles.agents
        if len(ag):
            dd = ag[:, :2] - xy
            ag = ag[np.einsum("ij,ij->i", dd, dd) <= (reach + 4.0) ** 2]
        b.ag_pos = ag[:, :2].copy() if len(ag) else np.zeros((0, 2))
        b.ag_vel = ag[:, 2:4] * (1.0 - ag[:, 5:6]) if len(ag) else np.zeros((0, 2))
        b.ag_dmin = lim.radius + ag[:, 4] + self.inflation if len(ag) else np.zeros(0)

        normal = np.stack([-tang[:, 1], tang[:, 0]], axis=1)         # +90 deg from the direction of travel = left
        bulge = np.sin(np.pi * fr)[:, None] * normal
        b.ref = ref
        best = None
        for off in (0.0, 0.6, -0.6, 1.2, -1.2):                      # ties keep the earlier (nominal, then left) seed
            X = ref + off * bulge
            X[0] = xy
            if pin_end:
                X[-1] = ref[-1]
            zz = np.concatenate([X.ravel(), np.log(self._initial_times(X, vlim, b.v_cur))])
            c, _ = self._cost_grad(zz, b)
            if best is None or c < best[0] - 1e-12:
                best = (c, off, zz)
        return b, best[2], best[1]

    def _band_blocked(self, X: np.ndarray, xy: np.ndarray, obstacles: Obstacles) -> bool:
        """True when the optimised band still runs *through* a static obstacle, i.e. a band segment passes inside the
        obstacle's own footprint (not merely closer than the body would like). The soft hinge cannot keep the band out when
        the way is closed, e.g. by a door: the far poses tunnel through it and what is left is a band whose first step is
        noise, so the robot holds position instead. Only the stretch within ``hold_range`` of the robot counts (farther out
        the band may still find a way round)."""
        pos = obstacles.points
        foot = np.full(len(pos), STATIC_POINT_RADIUS)
        ag = obstacles.agents
        if len(ag):
            fixed = ag[:, 5] > 0.5                                     # a robot that cannot move never yields
            pos = np.concatenate([pos, ag[fixed, :2]])
            foot = np.concatenate([foot, ag[fixed, 4]])
        if len(pos) == 0:
            return False
        near = np.einsum("ij,ij->i", pos - xy, pos - xy) <= (self.hold_range + 1.0) ** 2
        pos, foot = pos[near], foot[near]
        if len(pos) == 0:
            return False
        A, D = X[:-1], X[1:] - X[:-1]                                   # segments A + t D
        rel = pos[None, :, :] - A[:, None, :]                           # [S, M, 2]
        t = np.clip(np.einsum("smk,sk->sm", rel, D) / np.maximum(np.einsum("sk,sk->s", D, D), 1e-12)[:, None], 0.0, 1.0)
        q = A[:, None, :] + t[:, :, None] * D[:, None, :]               # closest point of each segment to each obstacle
        d = np.linalg.norm(q - pos[None, :, :], axis=2)
        reach = np.linalg.norm(q - xy, axis=2)
        inside = d < np.minimum(foot, np.linalg.norm(pos - xy, axis=1))[None, :] - 0.02
        return bool(np.any(inside & (reach <= self.hold_range)))

    # -- last-step guard --------------------------------------------------------------------------------------------
    def _govern(self, xy: np.ndarray, v: np.ndarray, obstacles: Obstacles) -> np.ndarray:
        """Limit the closing speed towards each obstacle to the speed from which the robot can still stop ``guard_margin``
        before it (``sqrt(2 a_brake gap)``, never more than closes the gap within one step). Only the inward part of the
        velocity is removed, so a robot that has come close slides along the obstacle instead of freezing, and it starts to
        slow down early enough for its acceleration limit. Closest obstacle first, two sweeps."""
        lim = self.limits
        pts, ag = obstacles.points, obstacles.agents
        pos = np.concatenate([pts, ag[:, :2]]) if len(ag) else pts
        if len(pos) == 0:
            return v
        vel = np.zeros_like(pos)
        touch = np.full(len(pos), lim.radius + STATIC_POINT_RADIUS)
        if len(ag):
            vel[len(pts):] = ag[:, 2:4] * (1.0 - ag[:, 5:6])
            touch[len(pts):] = lim.radius + ag[:, 4]
        rp = xy - pos
        d = np.linalg.norm(rp, axis=1)
        gap = d - touch - self.guard_margin
        near = gap <= lim.v_max ** 2 / (2.0 * self.a_brake) + lim.v_max * self.dt
        if not near.any():
            return v
        idx = np.flatnonzero(near)
        idx = idx[np.argsort(gap[idx], kind="stable")][:16]
        n = rp[idx] / np.maximum(d[idx], 1e-12)[:, None]
        gaps, ov = gap[idx].tolist(), vel[idx].tolist()
        vx, vy = float(v[0]), float(v[1])
        for _ in range(2):
            for g, nn, o in zip(gaps, n.tolist(), ov):
                vs = min(math.sqrt(2.0 * self.a_brake * g), g / self.dt) if g > 0.0 else 0.0
                c = -((vx - o[0]) * nn[0] + (vy - o[1]) * nn[1])                # closing speed
                if c > vs:
                    vx += (c - vs) * nn[0]
                    vy += (c - vs) * nn[1]
        return np.array([vx, vy])

    def _guard_step(self, xy: np.ndarray, v: np.ndarray, obstacles: Obstacles) -> np.ndarray:
        """Governor, then scale ``v`` down (1, 3/4, 1/2, 1/4, 0) until the body stays clear of every obstacle over the next
        control step. An obstacle the body already overlaps only has to not get closer."""
        lim = self.limits
        v = self._govern(xy, v, obstacles)
        if float(np.hypot(v[0], v[1])) < 1e-9:
            return v
        scales = np.array([1.0, 0.75, 0.5, 0.25, 0.0])
        fr = np.array([0.25, 0.5, 0.75, 1.0])
        P = xy[None, None, :] + v[None, None, :] * (self.dt * scales[:, None, None] * fr[None, :, None])   # [S, F, 2]
        ok = np.ones(len(scales), dtype=bool)
        pts = obstacles.points
        if len(pts):
            dd = pts - xy
            pts = pts[np.einsum("ij,ij->i", dd, dd) <= (float(np.hypot(v[0], v[1])) * self.dt + 2.0) ** 2]
        if len(pts):
            touch = lim.radius + STATIC_POINT_RADIUS
            d0 = np.linalg.norm(pts - xy, axis=1)
            d = np.linalg.norm(P[:, :, None, :] - pts[None, None, :, :], axis=3)
            ok &= np.all(d >= np.minimum(touch, d0)[None, None, :] - 1e-9, axis=(1, 2))
        ag = obstacles.agents
        if len(ag):
            av = ag[:, 2:4] * (1.0 - ag[:, 5:6])
            apos = ag[None, :, :2] + av[None, :, :] * (self.dt * fr)[:, None, None]                      # [F, A, 2]
            touch = lim.radius + ag[:, 4]
            d0 = np.linalg.norm(ag[:, :2] - xy, axis=1)
            d = np.linalg.norm(P[:, :, None, :] - apos[None, :, :, :], axis=3)
            ok &= np.all(d >= np.minimum(touch, d0)[None, None, :] - 1e-9, axis=(1, 2))
        k = int(np.argmax(ok)) if ok.any() else len(scales) - 1
        return v * scales[k]

    # -- main entry -------------------------------------------------------------------------------------------------
    def compute_velocity(self, current_pose, current_vel, path: Path, obstacles: Obstacles) -> tuple[float, float, float]:
        state = as_state(current_pose, current_vel, path, obstacles)
        self.last_info = {}
        if state is None:
            return 0.0, 0.0, 0.0
        pose, vel, pts, obstacles = state
        lim = self.limits
        ref = path_reference(pose[:2], pts, self.spacing)
        if ref.remaining < self.stop_tol:
            return 0.0, 0.0, 0.0
        b, z0, off = self._build(pose, vel, pts, obstacles)
        z, trace, iters = self._lbfgs(z0, b)
        n = b.n
        X = z[:2 * n].reshape(n, 2)
        T = np.exp(np.clip(z[2 * n:], self._tau_lo, self._tau_hi))
        self.last_info = {"cost_trace": trace, "cost_initial": trace[0], "cost_final": trace[-1], "iterations": iters,
                          "seed_offset": off, "band": X.copy(), "times": T.copy()}
        v = (X[1] - X[0]) / T[0]
        blocked = self._band_blocked(X, pose[:2], obstacles)
        self.last_info["blocked"] = blocked
        if blocked:
            return 0.0, 0.0, 0.0
        v = self._guard_step(pose[:2], v * min(1.0, lim.v_max / max(float(np.hypot(v[0], v[1])), 1e-12)), obstacles)
        omega = heading_rate(float(pose[2]), v, self.heading_gain, lim.w_max)        # of what is actually commanded
        return limit_twist(v[0], v[1], omega, lim)
