"""Dynamic Window Approach (DWA) local planner, plus the path-following helpers shared by TEB and APF.

DWA (Fox, Burgard, Thrun 1997) picks, every control step, the best velocity inside the *dynamic window* of velocities
reachable within one step (``|v - v_cur| <= a_max * dt``, ``|w - w_cur| <= alpha_max * dt``). Every candidate is rolled out
for a horizon ``T`` and scored on goal progress, obstacle clearance and speed; candidates whose rollout touches an obstacle
are rejected outright.

Differences from the textbook algorithm (the robot is holonomic in the world frame, see ``planners/types.py``):
- candidates are linear velocity *vectors* (grid over speed x heading, plus a fan around the goal direction and samples on
  the window boundary), not ``(v, w)`` arcs of a unicycle;
- the body is a disc, so collisions do not depend on ``omega``; ``omega`` only enters through a heading-alignment term
  that turns the robot towards its direction of travel;
- the "speed" term rewards tracking a desired speed that tapers to zero near the end of the path instead of raw speed,
  which is what makes the robot stop at the goal instead of overshooting it;
- goal progress is measured against what the horizon allows (a rollout that reaches the goal scores 1 however close the goal
  already is) and a rollout is scored where the robot would stop, i.e. not beyond the end of the path. Otherwise the
  clearance term wins near the goal and a goal that stands next to an obstacle is never reached. For the same reason the
  constant-velocity rollout is cut at the end of the path beyond the first control step: an obstacle behind the goal must not
  veto every approach at speed (what the robot needs to stop is checked by the braking stretch below);
- admissibility: a candidate is also checked along the stopping trajectory (one control step at the candidate, then the
  largest deceleration), which is sampled in full and not cut at the goal. With ``v_max <= 2 a_max (T - dt)`` (the default
  limits) the constant-velocity rollout is longer and contains it away from the goal; with weaker brakes it reaches beyond the
  horizon, so the robot never picks a velocity it could not stop from in front of an obstacle.
"""
from __future__ import annotations

import math
from typing import NamedTuple

import numpy as np

from ..types import Obstacles, Path, RobotLimits
from .base import BaseLocalPlanner

STATIC_POINT_RADIUS = 0.5   # footprint radius of the blocked cell a static obstacle point stands for


# ---------------------------------------------------------------------------------------------------------------------
# helpers shared by the three planners of this module family (TEB and APF import them from here)
# ---------------------------------------------------------------------------------------------------------------------
def wrap_angle(a):
    """Wrap an angle (scalar or array) to ``(-pi, pi]``."""
    return a - 2.0 * np.pi * np.ceil((a - np.pi) / (2.0 * np.pi))


def as_state(current_pose, current_vel, path: Path, obstacles: Obstacles | None):
    """Validated ``(pose[3], vel[3], pts[N, 2], obstacles)`` or ``None`` when the command has to be "hold position": no
    usable path, or non-finite numbers anywhere (a garbled obstacle reading must not pass for free space; comparisons with
    NaN are false, so such a row would simply vanish). ``obstacles=None`` means nothing in sight. A pose or twist with fewer
    than three components is a caller error and raises ``ValueError``."""
    if path is None or not getattr(path, "success", False) or len(path) == 0:
        return None
    pose = np.asarray(current_pose, dtype=np.float64).reshape(-1)
    vel = np.asarray(current_vel, dtype=np.float64).reshape(-1)
    if pose.size < 3 or vel.size < 3:
        raise ValueError(f"pose and velocity need 3 components (x, y, theta / vx, vy, omega), got {pose.size} and {vel.size}")
    pose, vel = pose[:3], vel[:3]
    pts = np.asarray(path.points, dtype=np.float64)
    obs = Obstacles() if obstacles is None else obstacles
    if not all(np.all(np.isfinite(a)) for a in (pose, vel, pts, obs.points, obs.agents)):
        return None
    return pose, vel, pts, obs


def check_setup(limits: RobotLimits, dt: float) -> None:
    """Reject settings the planners divide by (or that make time run backwards)."""
    if not dt > 0.0:
        raise ValueError(f"dt must be positive, got {dt!r}")
    if not (limits.v_max > 0.0 and limits.a_max > 0.0 and limits.w_max >= 0.0 and limits.alpha_max >= 0.0):
        raise ValueError(f"limits need v_max > 0 and a_max > 0, got {limits!r}")


def _norm_within(vx: float, vy: float, bound: float) -> bool:
    """True when ``|(vx, vy)| <= bound`` under every usual way of computing the norm (they differ by an ulp)."""
    return (math.hypot(vx, vy) <= bound and math.sqrt(vx * vx + vy * vy) <= bound
            and float(np.hypot(vx, vy)) <= bound and float(np.linalg.norm((vx, vy))) <= bound)


def limit_twist(vx: float, vy: float, omega: float, limits: RobotLimits) -> tuple[float, float, float]:
    """Clamp a twist to ``|v| <= v_max`` and ``|omega| <= w_max`` (plain floats out). The norm never exceeds ``v_max``, not
    even by a rounding error (rescaling by ``v_max / n`` alone can leave it an ulp above)."""
    n = math.hypot(vx, vy)
    if n > limits.v_max or not _norm_within(vx, vy, limits.v_max):
        k = limits.v_max / n * (1.0 - 1e-15)               # a few ulps of room for whichever norm the caller uses
        ox, oy = vx, vy
        vx, vy = ox * k, oy * k
        for _ in range(64):
            if _norm_within(vx, vy, limits.v_max):
                break
            k = math.nextafter(k, 0.0)
            vx, vy = ox * k, oy * k
    return float(vx), float(vy), float(min(max(omega, -limits.w_max), limits.w_max))


class PathRef(NamedTuple):
    target: np.ndarray      # look-ahead point on the path
    tangent: np.ndarray     # unit direction of the path at the look-ahead point
    remaining: float        # distance still to travel: along the path from the projection + offset to the path
    lateral: float          # distance from the pose to its projection on the polyline
    goal: np.ndarray        # last point of the path


def project_on_polyline(xy: np.ndarray, pts: np.ndarray):
    """Project ``xy`` on the polyline. Returns ``(s, lateral, cum, seglen)``: arc length of the projection, distance to it,
    cumulative arc length at each vertex and segment lengths. A single-point path projects to that point (``s = 0``)."""
    if len(pts) == 1:
        return 0.0, float(np.linalg.norm(xy - pts[0])), np.zeros(1), np.zeros(0)
    seg = np.diff(pts, axis=0)
    seglen = np.linalg.norm(seg, axis=1)
    denom = np.maximum(seglen * seglen, 1e-18)
    t = np.clip(np.einsum("ij,ij->i", xy - pts[:-1], seg) / denom, 0.0, 1.0)
    proj = pts[:-1] + t[:, None] * seg
    d = np.linalg.norm(xy - proj, axis=1)
    i = int(np.argmin(d))                       # first minimum: deterministic tie-break
    cum = np.concatenate(([0.0], np.cumsum(seglen)))
    return float(cum[i] + t[i] * seglen[i]), float(d[i]), cum, seglen


def point_at(pts: np.ndarray, cum: np.ndarray, seglen: np.ndarray, s: float):
    """Point and unit tangent at arc length ``s`` (clamped to the polyline). Degenerate paths give a zero tangent."""
    if len(pts) == 1 or cum[-1] <= 1e-12:
        return pts[-1].copy(), np.zeros(2)
    s = min(max(s, 0.0), float(cum[-1]))
    j = int(np.clip(np.searchsorted(cum, s, side="right") - 1, 0, len(seglen) - 1))
    while seglen[j] <= 1e-12 and j < len(seglen) - 1:       # skip duplicate vertices
        j += 1
    ln = max(float(seglen[j]), 1e-12)
    f = min(max((s - cum[j]) / ln, 0.0), 1.0)
    d = pts[j + 1] - pts[j]
    return pts[j] + f * d, d / ln


def path_reference(xy: np.ndarray, pts: np.ndarray, lookahead: float) -> PathRef:
    """Project the pose on the polyline and pick the look-ahead point ``lookahead`` cells further along it."""
    s, lateral, cum, seglen = project_on_polyline(xy, pts)
    total = float(cum[-1])
    target, tangent = point_at(pts, cum, seglen, min(s + lookahead, total))
    if len(pts) == 1:
        d = pts[0] - xy
        n = float(np.linalg.norm(d))
        tangent = d / n if n > 1e-12 else np.zeros(2)
    return PathRef(target, tangent, max(total - s, 0.0) + lateral, lateral, pts[-1].copy())


def remaining_after(P: np.ndarray, pts: np.ndarray, s: float, reach: float, lateral_weight: float = 1.0) -> np.ndarray:
    """Path distance still to travel for each point of ``P [C, 2]``: arc length from its projection on the polyline to the
    path end plus ``lateral_weight`` times its offset from the polyline. Only the stretch ``[s - 1, s + reach]`` of the
    polyline is searched, so this stays cheap on long paths; points beyond the end of the path are charged their distance
    to it (overshoot penalty)."""
    if len(pts) == 1:
        return np.linalg.norm(P - pts[0], axis=1)
    seg = np.diff(pts, axis=0)
    seglen = np.linalg.norm(seg, axis=1)
    cum = np.concatenate(([0.0], np.cumsum(seglen)))
    j0 = max(int(np.searchsorted(cum, s - 1.0, side="right")) - 1, 0)
    j1 = max(min(int(np.searchsorted(cum, s + reach, side="left")), len(seglen)), j0 + 1)
    a, sg, ln = pts[j0:j1], seg[j0:j1], seglen[j0:j1]
    rel = P[:, None, :] - a[None, :, :]
    t = np.clip(np.einsum("csk,sk->cs", rel, sg) / np.maximum(ln * ln, 1e-18)[None, :], 0.0, 1.0)
    off = rel - t[:, :, None] * sg[None, :, :]
    d = np.sqrt(np.einsum("csk,csk->cs", off, off))
    j = np.argmin(d, axis=1)
    rows = np.arange(len(P))
    return (cum[-1] - (cum[j0 + j] + t[rows, j] * ln[j])) + lateral_weight * d[rows, j]


def speed_profile(remaining: float, v_max: float, a_dec: float, dt: float) -> float:
    """Desired speed ``remaining`` cells before the end of the path: cruise, then a constant-deceleration ramp
    (``sqrt(2 a r)``), never more than what would overshoot the goal within one step (``r / dt``)."""
    return float(min(v_max, math.sqrt(2.0 * a_dec * max(remaining, 0.0)), max(remaining, 0.0) / dt))


def heading_rate(theta: float, direction_xy: np.ndarray, gain: float, w_max: float) -> float:
    """Yaw rate that turns ``theta`` towards the heading of ``direction_xy`` (zero when there is no direction)."""
    if float(np.hypot(direction_xy[0], direction_xy[1])) < 1e-9:
        return 0.0
    err = float(wrap_angle(math.atan2(direction_xy[1], direction_xy[0]) - theta))
    return float(min(max(gain * err, -w_max), w_max))


# ---------------------------------------------------------------------------------------------------------------------
class DWAPlanner(BaseLocalPlanner):
    """Dynamic Window Approach for a holonomic disc robot.

    Parameters (all keyword, defaults in brackets)
    - ``horizon`` [1.0 s]: rollout length ``T``; rollouts use a step of ``dt / 2`` so that a point obstacle cannot be jumped
      over between two samples at ``v_max``.
    - ``lookahead`` [2.0 cells]: distance of the goal point ahead of the pose's projection on the path.
    - ``n_speed`` [6], ``n_heading`` [24]: speed x heading grid of the linear velocity candidates; ``n_omega`` [7]: yaw-rate
      samples in the yaw window (an analytically best value per candidate is added).
    - ``w_goal`` [1.0], ``w_clear`` [0.4], ``w_speed`` [0.3], ``w_heading`` [0.15]: score weights (each term in ``[-1, 1]``).
    - ``w_keep_right`` [0.03]: deterministic tie-break that prefers passing on the right of the direction to the goal. Without
      it two identical robots meeting head-on on the same line pick the same world-frame side (both dodge to +y) and stay
      abreast of each other; with it they leave the line on opposite sides.
    - ``lateral_weight`` [0.5]: goal progress is the decrease of (path distance to the end + ``lateral_weight`` x offset from
      the path); below 1 a sideways step to make room costs less than it gains in clearance.
    - ``safety_margin`` [0.03 cells]: a rollout is rejected when the body gets closer than ``radius + obstacle radius +
      safety_margin`` to an obstacle (predicted with constant velocity for agents). A rollout that starts already inside the
      margin is kept only if it never gets closer than it is now. The margin is a hard limit and kept small on purpose: a
      one-cell corridor of a grid path leaves 0.15 cells to each wall, and the clearance term already prefers more room.
    - ``agent_margin`` [0.4 cells]: the same margin for moving agents, whose constant-velocity prediction is less reliable
      (static agents and points use ``safety_margin``).
    - ``clear_range`` [1.5 cells]: clearance beyond which the clearance term saturates.
    - ``stop_decel`` [``a_max / 2``]: deceleration of the end-of-path speed ramp; ``stop_tol`` [0.05 cells]: stop distance.
    - ``seed``: kept for interface symmetry; DWA has no random component.
    """

    name = "dwa"

    def __init__(self, limits: RobotLimits | None = None, dt: float = 0.25, seed: int = 0, horizon: float = 1.0,
                 lookahead: float = 2.0, n_speed: int = 6, n_heading: int = 24, n_omega: int = 7,
                 w_goal: float = 1.0, w_clear: float = 0.4, w_speed: float = 0.3, w_heading: float = 0.15,
                 w_keep_right: float = 0.03, lateral_weight: float = 0.5, safety_margin: float = 0.03,
                 agent_margin: float = 0.4, clear_range: float = 1.5, stop_decel: float | None = None, stop_tol: float = 0.05,
                 **_: object) -> None:
        super().__init__(limits=limits, dt=dt)
        check_setup(self.limits, self.dt)
        self.seed = int(seed)
        self.horizon = float(horizon)
        self.lookahead = float(lookahead)
        self.w_goal, self.w_clear, self.w_speed, self.w_heading = float(w_goal), float(w_clear), float(w_speed), float(w_heading)
        self.w_keep_right = float(w_keep_right)
        self.lateral_weight = float(lateral_weight)
        self.safety_margin = float(safety_margin)
        self.agent_margin = float(agent_margin)
        self.clear_range = float(clear_range)
        self.stop_decel = float(stop_decel) if stop_decel is not None else 0.5 * self.limits.a_max
        self.stop_tol = float(stop_tol)
        self.n_omega = int(n_omega)
        self.rollout_dt = 0.5 * self.dt
        self.n_steps = max(1, int(round(self.horizon / self.rollout_dt)))
        self._times = self.rollout_dt * np.arange(1, self.n_steps + 1)
        # Admissibility: the robot has to be able to stop for what a candidate leads it towards, so the stopping trajectory
        # (one control step at the candidate, then the largest deceleration, ``v dt + v^2 / (2 a_max)`` long) is sampled
        # as well. With ``v_max <= 2 a_max (T - dt)`` (the default limits) the constant-velocity rollout is longer and
        # contains it, except that the rollout stops at the end of the path while the braking stretch does not.
        stop_len = self.limits.v_max * self.dt + self.limits.v_max ** 2 / (2.0 * self.limits.a_max)
        self._reach_len = max(self.limits.v_max * self.horizon, stop_len)
        n_tail = int(min(24, max(4, math.ceil(self.limits.v_max / (self.limits.a_max * self.dt)))))
        self._tail = np.arange(1, n_tail + 1) / n_tail
        speeds = np.linspace(0.0, self.limits.v_max, int(n_speed))
        heads = np.linspace(-np.pi, np.pi, int(n_heading), endpoint=False)
        self._grid = np.array([(s * math.cos(h), s * math.sin(h)) for s in speeds for h in heads])
        ang = np.linspace(-np.pi, np.pi, 16, endpoint=False)
        self._ring = np.concatenate([f * np.stack([np.cos(ang), np.sin(ang)], axis=1) for f in (0.5, 1.0)])
        self._fan = np.deg2rad(np.array([-60.0, -40.0, -25.0, -12.0, -6.0, 0.0, 6.0, 12.0, 25.0, 40.0, 60.0]))
        self.last_info: dict = {}

    # -- candidate generation ---------------------------------------------------------------------------------------
    def _candidates(self, v_cur: np.ndarray, v_dir: np.ndarray, v_des: float) -> np.ndarray:
        lim = self.limits
        win = lim.a_max * self.dt
        cur_speed = float(np.linalg.norm(v_cur))
        # velocity reachable by decelerating towards zero
        brake = v_cur * max(0.0, 1.0 - win / cur_speed) if cur_speed > 1e-12 else np.zeros(2)
        blocks = [self._grid, v_cur + win * self._ring, v_cur[None, :], brake[None, :]]
        if float(np.linalg.norm(v_dir)) > 1e-9:
            base = math.atan2(v_dir[1], v_dir[0])
            a = base + self._fan
            fan = np.stack([np.cos(a), np.sin(a)], axis=1)
            aim = np.concatenate([v_des * fan, 0.5 * v_des * fan])
            step = aim - v_cur
            # what the window cannot reach in one step is approached as far as it goes (matters for a small ``a_max * dt``
            # and for a start from rest); dropping those candidates leaves the goal direction to the coarse boundary ring
            blocks.append(v_cur + step * np.minimum(1.0, win / np.maximum(np.linalg.norm(step, axis=1), 1e-12))[:, None])
        cand = np.concatenate(blocks, axis=0)
        n = np.linalg.norm(cand, axis=1)
        cand = cand * np.minimum(1.0, lim.v_max / np.maximum(n, 1e-12))[:, None]     # clip into the speed disc
        d = cand - v_cur
        dn = np.linalg.norm(d, axis=1)
        # candidates outside the acceleration disc are dropped; the boundary ring and the braking point stay inside
        keep = dn <= win + 1e-9
        return np.unique(np.round(cand[keep], 12), axis=0) if keep.any() else brake[None, :]

    # -- collision geometry -----------------------------------------------------------------------------------------
    def _rollouts(self, xy: np.ndarray, cand: np.ndarray, max_len: float):
        """Sample points ``[C, K, 2]`` of every candidate's trajectory and the times ``[C, K]`` at which they are reached: the
        constant-velocity rollout over the horizon, then the braking stretch that starts after one control step. The rollout
        is cut at ``max_len`` from ``xy`` beyond the first control step: the robot stops at the end of the path, so what lies
        beyond it is not visited by coasting (a candidate that overshoots the goal within the step it is executed for is
        still checked in full, and so is the braking stretch: the robot needs that room to stop)."""
        C = len(cand)
        spd = np.linalg.norm(cand, axis=1)[:, None]
        cap = np.maximum(max_len / np.maximum(spd, 1e-9), self.dt)                         # largest multiplier of ``cand``
        m = np.minimum(self._times[None, :], cap)
        tm = np.broadcast_to(self._times[None, :], (C, len(self._times)))
        P = xy[None, None, :] + cand[:, None, :] * m[:, :, None]
        f = self._tail[None, :]
        tail_t = self.dt + spd / self.limits.a_max * f                                     # time of each braking sample
        tail_m = self.dt + spd / self.limits.a_max * (f - 0.5 * f * f)
        P = np.concatenate([P, xy[None, None, :] + cand[:, None, :] * tail_m[:, :, None]], axis=1)
        return P, np.concatenate([tm, tail_t], axis=1)

    def _clearance(self, xy: np.ndarray, cand: np.ndarray, obstacles: Obstacles, max_len: float = np.inf):
        """Return ``(clr [C], clr0)``: the smallest margin (distance minus the touching distance) of every rollout over
        all obstacles and steps, and the current margin. ``+inf`` when there is nothing to hit."""
        lim = self.limits
        reach = self._reach_len + lim.radius + STATIC_POINT_RADIUS + self.clear_range + self.safety_margin
        C = len(cand)
        clr = np.full(C, np.inf)
        clr0 = np.inf
        P, tm = self._rollouts(xy, cand, max_len)                                        # [C, K, 2], [C, K]
        pts = obstacles.points
        if len(pts):
            near = pts[np.einsum("ij,ij->i", pts - xy, pts - xy) <= reach * reach]
            if len(near):
                d = np.linalg.norm(P[:, :, None, :] - near[None, None, :, :], axis=3)   # [C, K, M]
                touch = lim.radius + STATIC_POINT_RADIUS
                clr = np.minimum(clr, d.min(axis=(1, 2)) - touch)
                clr0 = min(clr0, float(np.linalg.norm(near - xy, axis=1).min()) - touch)
        ag = obstacles.agents
        if len(ag):
            av = ag[:, 2:4] * (1.0 - ag[:, 5:6])                                         # static agents never move
            rel0 = np.linalg.norm(ag[:, :2] - xy, axis=1)
            near_a = rel0 <= reach + np.linalg.norm(av, axis=1) * float(tm.max())
            if near_a.any():
                ap, avn, ar = ag[near_a, :2], av[near_a], ag[near_a, 4]
                apos = ap[None, None, :, :] + avn[None, None, :, :] * tm[:, :, None, None]   # [C, K, A, 2]
                d = np.linalg.norm(P[:, :, None, :] - apos, axis=3)                       # [C, K, A]
                moving = np.einsum("ij,ij->i", avn, avn) > 1e-9
                # a moving agent may change course, so it gets a wider margin than a static obstacle
                touch = lim.radius + ar + np.where(moving, self.agent_margin - self.safety_margin, 0.0)
                clr = np.minimum(clr, (d - touch[None, None, :]).min(axis=(1, 2)))
                clr0 = min(clr0, float((np.linalg.norm(ap - xy, axis=1) - touch).min()))
        return clr, clr0

    # -- main entry -------------------------------------------------------------------------------------------------
    def compute_velocity(self, current_pose, current_vel, path: Path, obstacles: Obstacles) -> tuple[float, float, float]:
        state = as_state(current_pose, current_vel, path, obstacles)
        self.last_info = {"candidates": 0, "feasible": 0, "braking": False}
        if state is None:
            return 0.0, 0.0, 0.0
        pose, vel, pts, obstacles = state
        lim = self.limits
        xy, theta = pose[:2], float(pose[2])
        ref = path_reference(xy, pts, self.lookahead)
        if ref.remaining < self.stop_tol:
            return 0.0, 0.0, 0.0
        to_target = ref.target - xy
        d0 = float(np.linalg.norm(to_target))
        v_dir = to_target / d0 if d0 > 1e-9 else ref.tangent
        v_des = speed_profile(ref.remaining, lim.v_max, self.stop_decel, self.dt)

        v_cur = vel[:2]
        cand = self._candidates(v_cur, v_dir, v_des)
        clr, clr0 = self._clearance(xy, cand, obstacles, float(np.linalg.norm(pts[-1] - xy)))
        thr = min(self.safety_margin, clr0) - 1e-9          # already-too-close starts may only keep their distance
        feasible = clr >= thr
        self.last_info.update(candidates=int(len(cand)), feasible=int(feasible.sum()))

        w_win = lim.alpha_max * self.dt
        if not feasible.any():
            # every rollout collides: brake towards zero inside the window (zero when the window reaches it)
            self.last_info["braking"] = True
            sp = float(np.linalg.norm(v_cur))
            vb = v_cur * max(0.0, 1.0 - lim.a_max * self.dt / sp) if sp > 1e-12 else np.zeros(2)
            wb = float(vel[2]) - math.copysign(min(abs(float(vel[2])), w_win), float(vel[2]))
            return limit_twist(vb[0], vb[1], wb, lim)

        cand, clr = cand[feasible], clr[feasible]
        spd = np.linalg.norm(cand, axis=1)
        # the robot stops at the end of the path, so a rollout is scored where it would stop instead of where it would
        # coast to: overshooting the goal within the horizon is not charged (the speed term handles the final step)
        to_goal = float(np.linalg.norm(pts[-1] - xy))
        end = xy[None, :] + cand * np.minimum(self.horizon, to_goal / np.maximum(spd, 1e-9))[:, None]
        s_now = project_on_polyline(xy, pts)[0]
        reach = lim.v_max * self.horizon + self.lookahead + 1.0
        rem_now = remaining_after(xy[None, :], pts, s_now, reach, self.lateral_weight)[0]
        rem_end = remaining_after(end, pts, s_now, reach, self.lateral_weight)
        # progress relative to what the horizon allows: reaching the goal scores 1 however close it already is, so the
        # clearance term cannot make the robot stop short of a goal that stands next to an obstacle
        goal_s = np.clip((rem_now - rem_end) / max(min(lim.v_max * self.horizon, rem_now), 1e-9), -1.0, 1.0)
        speed_s = 1.0 - np.abs(spd - v_des) / lim.v_max
        clear_s = np.clip(clr / self.clear_range, 0.0, 1.0)             # +inf (nothing near) saturates at 1
        base = self.w_goal * goal_s + self.w_clear * clear_s + self.w_speed * speed_s
        if self.w_keep_right > 0.0 and d0 > 1e-9:
            cross = (v_dir[0] * cand[:, 1] - v_dir[1] * cand[:, 0]) / lim.v_max    # < 0: turns right of the goal
            base = base - self.w_keep_right * cross

        # heading: direction of travel (or of the goal when nearly at rest) versus the yaw reached at the horizon
        moving = spd > 1e-6
        phi = np.where(moving, np.arctan2(cand[:, 1], cand[:, 0]), math.atan2(v_dir[1], v_dir[0]) if d0 > 1e-9 else theta)
        w0 = min(max(float(vel[2]), -lim.w_max), lim.w_max)
        w_lo, w_hi = max(-lim.w_max, w0 - w_win), min(lim.w_max, w0 + w_win)
        w_samples = np.linspace(w_lo, w_hi, self.n_omega)
        w_best = np.clip(wrap_angle(phi - theta) / self.horizon, w_lo, w_hi)
        omegas = np.concatenate([np.broadcast_to(w_samples, (len(cand), self.n_omega)), w_best[:, None]], axis=1)
        head_s = np.cos(wrap_angle(phi[:, None] - (theta + omegas * self.horizon)))
        total = base[:, None] + self.w_heading * head_s
        ci, wi = np.unravel_index(int(np.argmax(total)), total.shape)
        v = cand[ci]
        return limit_twist(v[0], v[1], omegas[ci, wi], lim)
