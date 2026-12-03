"""Artificial Potential Field (APF) local planner with a deterministic local-minimum escape.

The command is a velocity (cells/s) assembled from force-like terms:

- attraction to the look-ahead point on the path, with the length following the end-of-path speed ramp (the robot stops at
  the goal instead of oscillating around it);
- repulsion from every static point and other agent, ``k_rep * (1/rho - 1/rho0_eff)`` for a surface gap ``rho`` below the
  effective range. The range grows with the closing speed (``rho0_eff = rho0 + v_close^2 / (2 a_brake)``) and the push points
  away from the predicted point of closest approach under constant velocities of both bodies (relative-velocity aware, in
  the spirit of the dynamic APF of Ge and Cui), so approaching robots are avoided sideways before contact (static
  obstacles are pushed along the current line of sight);
- a discrete-time stabiliser ("governor"): the inward part of the velocity towards an obstacle is limited to the speed from
  which the robot can still stop ``stop_gap`` before it. This is an addition to the textbook field: with forces used as
  velocities and ``v_max`` equal to one cell per step, a pure potential field bounces between the walls of a narrow corridor
  and even tunnels through them;
- the repulsion and the stopping gap of static obstacles fade out linearly over the last ``goal_fade`` cells before the end
  of the path (the goal-non-reachable-with-obstacles-nearby remedy of Ge and Cui): a goal cell beside a wall lies inside the
  influence range, and without the fade the repulsion balances the attraction short of it;
- an escape term against local minima. When attraction plus repulsion is much shorter than the attraction while the goal is
  still far (a head-on standoff), a tangential component perpendicular to the goal direction is blended in with weight
  ``clip(1 - |F| / (escape_ratio * |F_att|), 0, 1)``. The side depends on the pose only: the robot keeps to the side of the
  blocking obstacle it is already on (sign of the cross product of goal direction and offset) and takes the right-hand side
  of its direction of travel when it sits exactly on the line. Two robots meeting head-on therefore leave the line on
  opposite sides. Obstacles beyond the point the robot is heading for do not count as blocking, and neither do obstacles
  on both sides of the line with none on it (a one-cell door the line passes through: the push would only make the robot
  dither at its mouth). There is no random state anywhere.

APF is reactive and has no collision-freedom guarantee. ``omega`` is a proportional heading controller towards the
commanded direction.
"""
from __future__ import annotations

import math

import numpy as np

from ..types import Obstacles, Path, RobotLimits
from .base import BaseLocalPlanner
from .dwa import STATIC_POINT_RADIUS, as_state, check_setup, heading_rate, limit_twist, path_reference, speed_profile


class APFPlanner(BaseLocalPlanner):
    """Artificial potential field planner.

    Parameters (keyword, defaults in brackets)
    - ``lookahead`` [2.0 cells]: distance of the attracting point ahead of the pose's projection on the path.
    - ``k_rep`` [0.3 cells^2/s], ``influence`` [1.5 cells], ``rho_min`` [0.05 cells]: repulsion gain, static influence range
      and the smallest gap used in ``1/rho`` (keeps the force finite at contact).
    - ``a_brake`` [``a_max / 2``]: deceleration assumed when widening the influence range with the closing speed and in the
      governor; ``t_pred`` [1.5 s]: horizon of the closest-approach prediction; ``stop_gap`` [0.1 cells]: surface gap the
      governor lets the robot close to (below the 0.15 cells a one-cell corridor of a grid path leaves to each wall);
      ``goal_fade`` [1.5 cells]: distance to the end of the path over which the repulsion of static obstacles fades out.
    - ``escape_ratio`` [0.5], ``escape_gain`` [1.0], ``escape_min_goal`` [1.0 cells]: local-minimum escape (see the module
      docstring); it is off when the goal is closer than ``escape_min_goal``. ``escape_clear`` [0.5 cells], ``escape_range``
      [3.0 cells], ``escape_horizon`` [0.5 s]: an obstacle ahead blocks the way when it lies within ``escape_clear`` of the
      body's line to the goal; the tangential term is also blended in as the gap closes below
      ``escape_range + escape_horizon * closing_speed``; ``escape_cluster`` [1.5 cells]: blocking obstacles within this gap
      of the nearest one are treated as one obstacle when the side is chosen.
    - ``stop_decel`` [``a_max / 2``], ``stop_tol`` [0.05 cells], ``heading_gain`` [3.0 1/s]: end-of-path ramp, stop distance
      and yaw-rate gain.
    - ``seed``: kept for interface symmetry; the planner has no random component.

    ``last_info`` after each call: ``f_att``, ``f_rep``, ``f_tan`` (the three terms) and ``escape`` (blend weight in [0, 1]).
    """

    name = "apf"

    def __init__(self, limits: RobotLimits | None = None, dt: float = 0.25, seed: int = 0, lookahead: float = 2.0,
                 k_rep: float = 0.3, influence: float = 1.5, rho_min: float = 0.05, a_brake: float | None = None,
                 t_pred: float = 1.5, stop_gap: float = 0.1, escape_ratio: float = 0.5, escape_gain: float = 1.0,
                 escape_min_goal: float = 1.0, escape_clear: float = 0.5, escape_range: float = 3.0,
                 escape_horizon: float = 0.5, escape_cluster: float = 1.5, goal_fade: float = 1.5,
                 stop_decel: float | None = None, stop_tol: float = 0.05, heading_gain: float = 3.0,
                 **_: object) -> None:
        super().__init__(limits=limits, dt=dt)
        check_setup(self.limits, self.dt)
        self.seed = int(seed)
        self.lookahead = float(lookahead)
        self.k_rep, self.influence, self.rho_min = float(k_rep), float(influence), float(rho_min)
        self.a_brake = float(a_brake) if a_brake is not None else 0.5 * self.limits.a_max
        self.t_pred = float(t_pred)
        self.stop_gap = float(stop_gap)
        self._gov_range = (2.0 * self.limits.v_max) ** 2 / (2.0 * self.a_brake)   # beyond this gap no closing speed binds
        self.escape_ratio, self.escape_gain = float(escape_ratio), float(escape_gain)
        self.escape_min_goal = float(escape_min_goal)
        self.escape_clear, self.escape_range = float(escape_clear), float(escape_range)
        self.escape_horizon = float(escape_horizon)
        self.escape_cluster = float(escape_cluster)
        self.goal_fade = max(float(goal_fade), 1e-9)
        self.stop_decel = float(stop_decel) if stop_decel is not None else 0.5 * self.limits.a_max
        self.stop_tol = float(stop_tol)
        self.heading_gain = float(heading_gain)
        self.last_info: dict = {}

    def _geometry(self, xy: np.ndarray, v_cur: np.ndarray, obstacles: Obstacles):
        """Obstacles in range as a dict of arrays, or ``None``. ``n``/``rho`` are the current unit normal (obstacle -> robot)
        and surface gap; ``n_ca``/``rho_ca`` the same at the predicted closest approach (constant velocities)."""
        lim = self.limits
        pts, ag = obstacles.points, obstacles.agents
        pos = np.concatenate([pts, ag[:, :2]]) if len(ag) else pts
        if len(pos) == 0:
            return None
        vel = np.zeros_like(pos)
        touch = np.full(len(pos), lim.radius + STATIC_POINT_RADIUS)
        if len(ag):
            vel[len(pts):] = ag[:, 2:4] * (1.0 - ag[:, 5:6])          # static agents never move
            touch[len(pts):] = lim.radius + ag[:, 4]
        reach = self.influence + lim.v_max ** 2 / (2.0 * self.a_brake) + touch.max() + lim.v_max * self.t_pred
        rp = xy - pos
        d = np.linalg.norm(rp, axis=1)
        near = d <= reach + np.linalg.norm(vel, axis=1) * self.t_pred
        if not near.any():
            return None
        rp, vel, touch, d, pos = rp[near], vel[near], touch[near], d[near], pos[near]
        n = rp / np.maximum(d, 1e-12)[:, None]
        rv = v_cur[None, :] - vel                                       # robot velocity relative to the obstacle
        rv2 = np.einsum("ij,ij->i", rv, rv)
        t_raw = -np.einsum("ij,ij->i", rp, rv) / np.maximum(rv2, 1e-9)
        t_ca = np.where(rv2 > 1e-9, np.clip(t_raw, 0.0, self.t_pred), 0.0)
        p_ca = rp + rv * t_ca[:, None]
        d_ca = np.linalg.norm(p_ca, axis=1)
        # prediction only for moving obstacles: for static ones a velocity-dependent push direction turns into a
        # two-step limit cycle against a wall
        moving = np.einsum("ij,ij->i", vel, vel) > 1e-9
        ok = (d_ca > 1e-6) & moving
        n_ca = np.where(ok[:, None], p_ca / np.maximum(d_ca, 1e-12)[:, None], n)
        return {
            "pos": pos, "touch": touch, "vel": vel, "share": np.where(moving, 0.5, 1.0), "moving": moving, "n": n, "rho": d - touch,
            "n_ca": n_ca, "rho_ca": np.where(ok, np.minimum(d, d_ca), d) - touch,
            "v_close": np.maximum(-np.einsum("ij,ij->i", rp, rv) / np.maximum(d, 1e-12), 0.0),
        }

    def _push(self, G, fade: float = 1.0) -> tuple[np.ndarray, np.ndarray]:
        """Potential repulsion ``k_rep * (1/rho - 1/rho0_eff)`` along the closest-approach normals; also returns the
        per-obstacle magnitudes. Blocked cells are dense point rows, and summing every point of a wall would make the push
        grow with the wall length, so only the strongest obstacle of each 45-degree sector of directions is kept."""
        rho0 = self.influence + G["v_close"] ** 2 / (2.0 * self.a_brake)
        rho = G["rho_ca"]
        mag = np.where(rho < rho0, self.k_rep * (1.0 / np.maximum(rho, self.rho_min) - 1.0 / rho0), 0.0)
        mag = mag * np.where(G["moving"], 1.0, fade)              # static obstacles fade out towards the goal
        n_ca = G["n_ca"]
        sector = np.floor((np.arctan2(n_ca[:, 1], n_ca[:, 0]) + np.pi + np.pi / 8.0) / (np.pi / 4.0)).astype(int) % 8
        order = np.argsort(-mag, kind="stable")
        keep = order[np.unique(sector[order], return_index=True)[1]]
        return (mag[keep, None] * n_ca[keep]).sum(axis=0), mag

    def _govern(self, v: np.ndarray, G, fade: float = 1.0) -> np.ndarray:
        """Discrete-time stabiliser: remove the part of the closing speed towards an obstacle that exceeds the speed from
        which the robot can still stop ``stop_gap`` before it (never more than what closes the gap in one step). Without it a
        pure potential field bounces between walls at ``v_max = 1 cell / step``. Applied closest obstacle first, two sweeps.
        Moving agents are assumed to yield as well, so the robot takes half of the excess (like the 0.5 reciprocity of ORCA);
        static points and static robots never yield and get the full correction."""
        order = np.argsort(G["rho"])[:16]
        rho, n, vel, share = (G["rho"][order].tolist(), G["n"][order].tolist(), G["vel"][order].tolist(),
                              G["share"][order].tolist())
        gap0 = (self.stop_gap * np.where(G["moving"][order], 1.0, fade)).tolist()       # static: shrinks towards the goal
        vx, vy = float(v[0]), float(v[1])
        for _ in range(2):
            for r, nn, ov, sh, g0 in zip(rho, n, vel, share, gap0):
                gap = r - g0
                if gap > self._gov_range:
                    break
                vs = min(math.sqrt(2.0 * self.a_brake * gap), gap / self.dt) if gap > 0.0 else 0.0
                c = -((vx - ov[0]) * nn[0] + (vy - ov[1]) * nn[1])
                if c > vs:
                    vx += sh * (c - vs) * nn[0]
                    vy += sh * (c - vs) * nn[1]
        return np.array([vx, vy])

    def compute_velocity(self, current_pose, current_vel, path: Path, obstacles: Obstacles) -> tuple[float, float, float]:
        state = as_state(current_pose, current_vel, path, obstacles)
        self.last_info = {"f_att": np.zeros(2), "f_rep": np.zeros(2), "f_tan": np.zeros(2), "escape": 0.0}
        if state is None:
            return 0.0, 0.0, 0.0
        pose, vel, pts, obstacles = state
        lim = self.limits
        xy = pose[:2]
        ref = path_reference(xy, pts, self.lookahead)
        if ref.remaining < self.stop_tol:
            return 0.0, 0.0, 0.0
        to_target = ref.target - xy
        d0 = float(np.linalg.norm(to_target))
        direction = to_target / d0 if d0 > 1e-9 else ref.tangent
        v_des = speed_profile(ref.remaining, lim.v_max, self.stop_decel, self.dt)
        f_att = v_des * direction
        # a goal that stands next to an obstacle (a cell of a grid path beside a wall) sits inside the repulsion range, and
        # the repulsion would then balance the attraction short of it; both the push and the stopping gap of static obstacles
        # therefore fade out over the last ``goal_fade`` cells (goal-non-reachable-with-obstacles-nearby, Ge and Cui 2000)
        fade = min(1.0, ref.remaining / self.goal_fade)
        G = self._geometry(xy, vel[:2], obstacles)
        f_rep = np.zeros(2)
        f_tan = np.zeros(2)
        weight = 0.0
        f = f_att
        if G is not None:
            f_rep, _ = self._push(G, fade)
            f_sum = self._govern(f_att + f_rep, G, fade)
            att_n = float(np.linalg.norm(f_att))
            ahead = np.flatnonzero(G["n"] @ direction < -0.3)          # obstacles in the forward cone
            if len(ahead) and ref.remaining > self.escape_min_goal and att_n > 1e-9:
                # an obstacle blocks the way when it sits on the line to the goal (or is predicted to pass very close)
                rel_pos = G["pos"][ahead] - xy
                offset = direction[0] * rel_pos[:, 1] - direction[1] * rel_pos[:, 0]       # signed: > 0 is left of the line
                touch = G["touch"][ahead]
                is_blocking = (np.abs(offset) < touch + self.escape_clear) | (G["rho_ca"][ahead] < self.escape_clear)
                # what lies beyond the point the robot is heading for cannot block the way to it (the wall behind a goal
                # cell in a dead end); the look-ahead point moves on before the robot gets there
                is_blocking &= (rel_pos @ direction) <= d0 + 0.5
                blocking = ahead[is_blocking]
                if len(blocking):
                    off_b, touch_b = offset[is_blocking], touch[is_blocking]
                    # obstacles on both sides and none on the line itself: a gap the line passes through (a one-cell door of
                    # a grid path), not a blocker; the tangential push would only make the robot dither at its mouth
                    if (off_b > 0).any() and (off_b < 0).any() and not (np.abs(off_b) < touch_b).any()                             and not (G["rho_ca"][blocking] < 0.0).any():
                        blocking = blocking[:0]
                w_force = float(np.clip(1.0 - float(np.linalg.norm(f_sum)) / (self.escape_ratio * att_n), 0.0, 1.0))
                if len(blocking):
                    blk = int(blocking[np.argmin(G["rho"][blocking])])
                    reach = self.escape_range + self.escape_horizon * float(G["v_close"][blk])
                    w_near = float(np.clip(1.0 - G["rho"][blk] / reach, 0.0, 1.0))
                    weight = max(w_force, w_near)
                    # side from the centre of the blocking cluster (a door of several points), not from its nearest
                    # point, which changes as the robot slides along it and would make the side flip every step
                    cluster = blocking[G["rho"][blocking] <= G["rho"][blk] + self.escape_cluster]
                    off = xy - G["pos"][cluster].mean(axis=0)
                    cross = direction[0] * off[1] - direction[1] * off[0]
                    side = 1.0 if cross > 1e-3 else -1.0               # left of the goal direction, else right-hand rule
                    f_tan = weight * self.escape_gain * v_des * side * np.array([-direction[1], direction[0]])
            f = self._govern(f_att + f_rep + f_tan, G, fade)
        self.last_info = {"f_att": f_att, "f_rep": f_rep, "f_tan": f_tan, "escape": weight}
        omega = heading_rate(float(pose[2]), f, self.heading_gain, lim.w_max)
        return limit_twist(f[0], f[1], omega, lim)
