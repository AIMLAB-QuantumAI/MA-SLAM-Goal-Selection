"""Kinematic execution backend (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 7): one decision = ``n_micro_steps`` micro-steps of the full stack.

Pipeline of every micro-step, batched over the fleet (no per-agent Python loop; the only per-agent calls are the ones a
local planner without an array API needs)::

    path -> look-ahead point -> local planner -> safety filter -> controller -> PlanarBody (true plant) -> pose

Conventions: the unit is the grid cell, ``x`` = column and ``y`` = row, the centre of cell ``(cx, cy)`` is the point
``(cx, cy)`` and the cell of a continuous position is ``floor(x + 0.5)``. Velocities are world-frame twists.

What the module owns
- The continuous state (position, heading, twist) of every robot. Robots start at the centre of their cell with a zero
  twist and keep their continuous state across decisions; ``cell_positions`` is the rounded position.
- Sensing. A robot sees the blocked ground-truth cells (and everything outside the map) within ``sensing_radius`` as
  static points (nearest ``max_points``) and the other robots within ``sensing_radius`` (nearest ``max_neighbors``) as rows
  ``(x, y, vx, vy, r, is_static)``. The velocities are those of the previous applied step (the current twist), a robot never
  lists itself, and robots that cannot move (``SHUTDOWN``, ``ACTUATOR_FAILED``, or stopped after a wall hit for the rest of
  the decision) are listed with ``is_static = 1`` and a zero velocity.
- The look-ahead point. Each robot tracks its polyline with a monotone segment pointer (a full search on the first
  micro-step, then a window of ``tracking_window`` segments), takes the point ``lookahead`` cells further along the path
  and prefers the velocity towards it with speed ``min(v_max, goal_gain * remaining path length)``, so it stops at the end.
  Local planners with an array API (``compute_velocity_arrays``, i.e. ORCA) get that preferred velocity; the others get the
  remaining suffix of the path as a ``Path`` and use their own look-ahead, and their command is capped at the same arrival
  speed ``goal_gain`` x remaining length (steeper end-of-path profiles make the position loop around a PID velocity loop
  oscillate: DWA and APF with the library PID gains limit-cycled by 0.1 to 0.25 cells at the goal before the cap).
  ``goal_gain`` = 1.5 settles with every PID tried; 3 (ORCA's own default) limit-cycles by 0.24 (ORCA) to 0.31 (DWA, APF)
  cells with the library gains and settles (0.03 cells) with the executor's PID default.
- Events. Wall: the new position, or a point of the straight move sampled at most 0.5 cells apart (the midpoint at the
  default ``v_max * dt`` of one cell), lies in an occupied ground-truth cell or outside the map -> the position is reverted,
  the twist zeroed, ``wall_hit`` is set and the robot stays stopped (``aborted``) for the rest of the decision, listed as
  static for the others. The test is on the centre cell, not on the body disc: the disc can overlap a wall cell without an
  event (see "Safety evidence and limits"). Agent contact: the closest approach of two robots during a micro-step
  (straight-line interpolation of both moves, so a fast pair cannot tunnel through each other) is below ``2 * radius`` ->
  the pair is recorded once per decision with its largest impact (relative speed in cells per micro-step). There is no
  positional correction.

Implementation notes
- The kernels (neighbour search, static points, path tracking, contact search) are serial Numba loops: at N = 128 each
  costs tens of microseconds, less than waking a thread pool on a machine that is shared with other jobs (measured, the
  ``prange`` versions were slower and much noisier under load). The parallel work is in the planners and the filter (ORCA
  ``compute_velocity_arrays``, CBF ``filter_arrays``, A* ``plan_batch``), where every robot writes only its own rows, so
  the results do not depend on the thread count. The contact search is O(N^2), about 8000 pairs at N = 128.
- The controller is one batched instance, so it cannot skip rows. Frozen and stopped robots are fed a zero target and a
  zero measurement: error integrators stay where they were (a derivative filter decays to zero) and their ``u`` and
  twist are forced to zero afterwards. Status never goes back to ACTIVE, so a frozen robot's state does not matter again.
  Controllers that learn from consecutive calls (GP) are called every micro-step with the same batch and their returned
  ``u`` goes into the plant unchanged; a wall hit that zeroes the twist is a transition the plant model does not predict,
  and such a controller sees it as a residual.
- A stateful controller keeps its per-agent state across decisions (integrators are not cleared when a decision starts),
  ``reset`` clears everything.
- ``plan`` caches the costmap per ``(grid_version, overlay)`` so that caching planners (flow field) keep their fields; the
  start cell of every planned robot is made traversable, which costs a fresh costmap for that call.

Safety evidence and limits
docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 4 does not promise zero collisions and neither does this module. All numbers are measurements with the
helpers of tests/test_execution.py: 30 x 30 open arena, random starts >= 1.5 cells apart, random goals, straight two-point
paths, one micro-step per ``run`` call, 70 micro-steps; "closest" is the smallest swept centre distance of any pair (contact
0.70, CBF barrier 0.85).
- Default stack (ORCA tau 1.5, CBF share 0.5, PID kp 4 / ki 0), 8 / 16 / 24 / 32 robots x seeds 0..799 = 3200 scenarios: no
  overlap, no ``agent_hits``, no wall hit, no infeasible QP in any robot-step, closest 0.847.
- The PID default is part of that result. With the library gains (kp 5, ki 6) 21 of 1000 scenarios with 24 robots and 35 of
  1000 with 32 overlapped (closest 0.325) and the executor reported the same pair in several consecutive decisions; the
  first 16 seeds were clean, which is why an earlier version claimed zero. The QPs were not the cause (22 to 38 infeasible
  robot-steps in 1000 scenarios): a close pair enters a 2-step limit cycle, CBF-modified step then unmodified step, because
  the integrator keeps the sign of the previous, opposite error while the output is saturated, so the plant overshoots
  every command flip (0.7 cells/s of change gives 1.8) and the stale neighbour velocities the planner and the filter use
  describe a robot that is already doing something else. ``kp * dt = 1`` and ``ki = 0`` make the velocity loop dead-beat:
  the tracking error after a flip of 1.1 cells/s is 0.10 against 0.64. The same limit cycle made ORCA alone worse (6 of 16
  scenarios overlapped instead of 14 of 16) and 4-robot antipodal rings collide 100 to 240 times.
- Other controllers behind the CBF (24 robots x 80 seeds; MPC, GP, diffusion: 12 robots x 20 seeds): no overlap for pid,
  lqr, mrac, wbc, dob, drl, mpc, gp, diffusion (closest 0.85 to 0.97) and smc (0.84). Their gains are the library ones.
- Commands blind to the neighbours (ORCA without neighbour and point budgets) with the CBF as the only guard, 6 to 16 robots
  x 16 seeds: no overlap (closest 0.87 to 1.15) against 9 to 16 of 16 scenarios overlapping without it.
- ``share`` 1.0 in the CBF (every robot takes the whole avoidance) is worse for a fleet that all decides at once from stale
  velocities: 24 / 32 robots x 80 seeds overlap in 1 / 2 scenarios (closest 0.56) with 156 / 377 infeasible robot-steps, and
  the 32-robot ring collides 158 times. tau 2 and 3 instead of 1.5 give no ring contact either, and tau 3 no overlap in 20
  random crossings each with 16 and 32 robots.
- Antipodal ring exchange (docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 3, the canonical ORCA case): safe (no contact, closest = the barrier 0.85) for
  4 to 32 robots, but NOT live. It is an exactly symmetric standoff: all rings except the 4-robot ring of radius 6 stop at
  the barrier distance in the middle, 8.5 to 16.9 cells short of the goals (ORCA alone finishes all ten rings tried and
  touches in eight of them, closest down to 0.0; the library gains collided). ``local_planner_kwargs={"pref_bias": 0.2}``
  breaks the symmetry for 4 and 8
  robots (all arrive, closest 1.3 to 1.9); 16 and 32 robots still stand off for every bias tried (0.02 to 0.35).
- Standoffs also occur in random crowds: with 32 robots in the 30 x 30 arena 2 of 20 scenarios (seeds 3 and 17) end with
  groups of 3 and 6 robots stopped in mutual barrier contact and never arriving (400 micro-steps), on average 98.6 % of the
  robots arrive within 160 micro-steps (100 % with 16 robots). The environment re-plans every decision, but a jam is not
  resolved by the executor.
- Body against walls. ``wall_hit`` is a centre-cell event. The disc can overlap a wall cell by the CBF's documented corner
  effect (``sqrt(2)/2 - static_radius - margin`` = 0.057): 64 robots on the 100 x 60 map (19200 robot-steps) overlap a cell
  in 0.8 % of the robot-steps, worst 0.052; a lone robot keeps +0.15. Both without a ``wall_hit`` event.
- Assumptions. The CBF's discrete-time argument needs ``gamma * dt <= 1`` and a sensing range above ``2 * radius + margin +
  2 * v_max * dt``: the constructor warns (``RuntimeWarning``) when they do not hold (the default ``dt`` is 0.25). The wall
  test samples the move densely and works for any ``dt``. ``reset`` rejects starts with ``h < 0``, i.e. coincident robots.

Measured cost (128 robots, 5 micro-steps, 246 x 146 map from ``build_map(tiles=(5, 5))``, A* paths to goals 10-40 cells
away, 48 ``run`` calls after warm-up, machine shared with a GPU training queue). Default stack ORCA + CBF + PID: ``run``
mean 4.7 ms with 6 Numba threads (4.8 ms with 1). Per ``run`` call: neighbour and static-point search 0.8 ms, path
tracking 0.1, ORCA 0.7 (1.5 with one thread), CBF 0.3 (0.4), controller 1.4, integration and events 0.9; the rest (path
packing, result arrays) is about 0.5. ``plan`` (128 A* paths) takes 12 to 16 ms.

Other stacks are not this cheap, and the cost is in the component, not in this module's glue (the ``local`` stage is 99 %
of the ``run`` time for DWA, APF and TEB, the ``controller`` stage 71 to 93 % for WBC, GP, diffusion and MPC). Per ``run`` call at 128 robots and 5 micro-steps (3
calls each, 6 threads): local planner DWA 858 ms, APF 308 ms, TEB 3.7 s (they run the per-robot ``compute_velocity``
loop of ``BaseLocalPlanner.compute_velocity_batch``, 0.5 to 5.8 ms per robot and micro-step); controllers LQR 3.7 ms, WBC
13, GP 24, diffusion 25, MPC 57 ms. Only ORCA has an array API; DWA, APF and TEB are not usable for 128-robot training
without a batched implementation.
"""
from __future__ import annotations

import math
import time
import warnings
from dataclasses import dataclass, field
from typing import Optional, Sequence

import numpy as np
from numba import njit

from controllers import get_controller
from controllers.plant import NOMINAL_PLANT, PlanarBody, PlantParams
from planners import get_global_planner, get_local_planner
from planners.types import Costmap, Obstacles, Path, RobotLimits
from safety import get_safety_filter

from .faults import AgentStatus
from .maps import OCCUPIED

__all__ = ["AgentHits", "ExecutionConfig", "ExecutionResult", "KinematicExecutor"]

_HEADING_MIN_SPEED = 0.2    # [cells/s] below this the direction of motion is noise, so omega stays 0
_DEFAULT_LOCAL_KWARGS = {"orca": {"tau": 1.5}}
# PID at the micro-step: kp * dt = 1 makes the velocity loop (almost) dead-beat and ki = 0 removes the integrator memory.
# The library default (kp 5, ki 6) turns a command flip of 0.7 cells/s into an overshoot of 1.2 cells/s, because the
# integrator keeps the sign of the previous, opposite error while the output is saturated. With ORCA + CBF in front, the
# commands of a close pair do flip (CBF-modified step, unmodified step, ...), and the plant then follows the 2-step limit
# cycle instead of the command: 21 of 1000 random 24-robot crossings and 35 of 1000 with 32 robots ended in an overlap
# (closest 0.325 against a contact distance of 0.70). See the module docstring for the measured effect of this default.
_DEFAULT_CONTROLLER_KWARGS = {"pid": {"kp": 4.0, "ki": 0.0}}
_WALL_SAMPLE = 0.5          # [cells] the wall test samples every segment of a micro-step at least this densely
_STAGES = ("neighbours", "track", "local", "safety", "controller", "integrate")


# --------------------------------------------------------------------------------------------------------------------
# Numba kernels (serial; see the module docstring)
# --------------------------------------------------------------------------------------------------------------------
@njit(cache=True)
def _neighbors_kernel(pos, vel, is_static, radius, reach, out, dbuf):
    """Nearest robots within ``reach`` as rows ``(x, y, vx, vy, r, is_static)``, ascending by distance, NaN padded."""
    n = pos.shape[0]
    k = out.shape[1]
    r2 = reach * reach
    for i in range(n):
        for s in range(k):
            for c in range(6):
                out[i, s, c] = np.nan
            dbuf[i, s] = np.inf
        if k == 0:
            continue
        cnt = 0
        for j in range(n):
            if j == i:
                continue
            dx = pos[j, 0] - pos[i, 0]
            dy = pos[j, 1] - pos[i, 1]
            d2 = dx * dx + dy * dy
            if not (d2 <= r2):
                continue
            if cnt < k:
                slot = cnt
                cnt += 1
            elif d2 < dbuf[i, k - 1]:
                slot = k - 1
            else:
                continue
            while slot > 0 and dbuf[i, slot - 1] > d2:      # ties keep the scan (index) order
                dbuf[i, slot] = dbuf[i, slot - 1]
                for c in range(6):
                    out[i, slot, c] = out[i, slot - 1, c]
                slot -= 1
            dbuf[i, slot] = d2
            out[i, slot, 0] = pos[j, 0]
            out[i, slot, 1] = pos[j, 1]
            if is_static[j]:
                out[i, slot, 2] = 0.0
                out[i, slot, 3] = 0.0
                out[i, slot, 5] = 1.0
            else:
                out[i, slot, 2] = vel[j, 0]
                out[i, slot, 3] = vel[j, 1]
                out[i, slot, 5] = 0.0
            out[i, slot, 4] = radius


@njit(cache=True)
def _points_kernel(pos, blocked, reach, out, dbuf):
    """Nearest blocked cell centres within ``reach`` (cells outside the map count as blocked), NaN padded."""
    n = pos.shape[0]
    m = out.shape[1]
    h, w = blocked.shape
    half = int(math.ceil(reach)) + 1
    r2 = reach * reach
    for i in range(n):
        for s in range(m):
            out[i, s, 0] = np.nan
            out[i, s, 1] = np.nan
            dbuf[i, s] = np.inf
        if m == 0:
            continue
        px = pos[i, 0]
        py = pos[i, 1]
        cx = int(math.floor(px + 0.5))
        cy = int(math.floor(py + 0.5))
        cnt = 0
        for y in range(cy - half, cy + half + 1):
            for x in range(cx - half, cx + half + 1):
                if x >= 0 and x < w and y >= 0 and y < h:
                    if not blocked[y, x]:
                        continue
                dx = x - px
                dy = y - py
                d2 = dx * dx + dy * dy
                if not (d2 <= r2):
                    continue
                if cnt < m:
                    slot = cnt
                    cnt += 1
                elif d2 < dbuf[i, m - 1]:
                    slot = m - 1
                else:
                    continue
                while slot > 0 and dbuf[i, slot - 1] > d2:
                    dbuf[i, slot] = dbuf[i, slot - 1]
                    out[i, slot, 0] = out[i, slot - 1, 0]
                    out[i, slot, 1] = out[i, slot - 1, 1]
                    slot -= 1
                dbuf[i, slot] = d2
                out[i, slot, 0] = x
                out[i, slot, 1] = y


@njit(cache=True)
def _track_kernel(pos, pp, pcum, p_start, p_count, seg, look, tol, win, v_max, gain, pref, s_out, rem_out):
    """Project every robot on its polyline (monotone segment pointer ``seg``, -1 = full search) and return the preferred
    velocity towards the look-ahead point, the arc length ``s_out`` of the projection and the remaining path length
    ``rem_out`` (plus the offset from the path). Zero for an empty path."""
    for b in range(pos.shape[0]):
        n = p_count[b]
        if n == 0:
            pref[b, 0] = 0.0
            pref[b, 1] = 0.0
            s_out[b] = 0.0
            rem_out[b] = 0.0
            continue
        s0 = p_start[b]
        px = pos[b, 0]
        py = pos[b, 1]
        if n == 1:
            tx = pp[s0, 0]
            ty = pp[s0, 1]
            total = math.hypot(px - tx, py - ty)
            s_out[b] = 0.0
        else:
            k0 = seg[b]
            lo = 0
            hi = n - 2
            if k0 >= 0:
                lo = k0
                hi = min(k0 + win, n - 2)
            dmin = np.inf
            for k in range(lo, hi + 1):
                ax = pp[s0 + k, 0]
                ay = pp[s0 + k, 1]
                ex = pp[s0 + k + 1, 0] - ax
                ey = pp[s0 + k + 1, 1] - ay
                l2 = ex * ex + ey * ey
                t = 0.0
                if l2 > 1e-18:
                    t = min(1.0, max(0.0, ((px - ax) * ex + (py - ay) * ey) / l2))
                d = math.hypot(px - ax - t * ex, py - ay - t * ey)
                if d < dmin:
                    dmin = d
            kb = lo
            qx = pp[s0 + lo, 0]
            qy = pp[s0 + lo, 1]
            tb = 0.0
            # first segment that is (almost) as close as the closest one: progress stays monotone on paths that come
            # back close to themselves
            for k in range(lo, hi + 1):
                ax = pp[s0 + k, 0]
                ay = pp[s0 + k, 1]
                ex = pp[s0 + k + 1, 0] - ax
                ey = pp[s0 + k + 1, 1] - ay
                l2 = ex * ex + ey * ey
                t = 0.0
                if l2 > 1e-18:
                    t = min(1.0, max(0.0, ((px - ax) * ex + (py - ay) * ey) / l2))
                d = math.hypot(px - ax - t * ex, py - ay - t * ey)
                if d <= dmin + tol:
                    kb = k
                    tb = t
                    qx = ax + t * ex
                    qy = ay + t * ey
                    break
            seg[b] = kb
            s_proj = pcum[s0 + kb] + tb * (pcum[s0 + kb + 1] - pcum[s0 + kb])
            end_s = pcum[s0 + n - 1]
            st = min(s_proj + look, end_s)
            j = kb
            while j < n - 2 and pcum[s0 + j + 1] < st:
                j += 1
            ln = pcum[s0 + j + 1] - pcum[s0 + j]
            f = 0.0
            if ln > 1e-18:
                f = min(1.0, max(0.0, (st - pcum[s0 + j]) / ln))
            tx = pp[s0 + j, 0] + f * (pp[s0 + j + 1, 0] - pp[s0 + j, 0])
            ty = pp[s0 + j, 1] + f * (pp[s0 + j + 1, 1] - pp[s0 + j, 1])
            total = (end_s - s_proj) + math.hypot(px - qx, py - qy)
            s_out[b] = s_proj
        rem_out[b] = total
        vx = tx - px
        vy = ty - py
        d = math.hypot(vx, vy)
        speed = min(v_max, gain * total)
        if d < 1e-9 or speed <= 0.0:
            pref[b, 0] = 0.0
            pref[b, 1] = 0.0
        else:
            pref[b, 0] = vx / d * speed
            pref[b, 1] = vy / d * speed


@njit(cache=True)
def _contacts_kernel(p0, p1, dmax, out_i, out_j):
    """Pairs ``i < j`` whose closest approach during the micro-step (both robots move on straight lines from ``p0`` to
    ``p1``) is below ``dmax``. Returns the number of pairs written; the output arrays hold every possible pair."""
    n = p0.shape[0]
    cnt = 0
    for i in range(n - 1):
        for j in range(i + 1, n):
            rx0 = p0[i, 0] - p0[j, 0]
            ry0 = p0[i, 1] - p0[j, 1]
            dx = (p1[i, 0] - p1[j, 0]) - rx0
            dy = (p1[i, 1] - p1[j, 1]) - ry0
            dd = dx * dx + dy * dy
            t = 0.0
            if dd > 1e-18:
                t = min(1.0, max(0.0, -(rx0 * dx + ry0 * dy) / dd))
            cx = rx0 + t * dx
            cy = ry0 + t * dy
            if math.sqrt(cx * cx + cy * cy) < dmax:
                out_i[cnt] = i
                out_j[cnt] = j
                cnt += 1
    return cnt


# --------------------------------------------------------------------------------------------------------------------
# Public data types
# --------------------------------------------------------------------------------------------------------------------
@dataclass
class ExecutionConfig:
    """Settings of the kinematic backend.

    ``global_planner`` / ``local_planner`` / ``safety_filter`` / ``controller`` are registry names (``safety_filter=None``
    means no filter). ``plant`` is the TRUE plant the robots are integrated with (``None`` = nominal); the controllers get
    the nominal model. ``local_planner_kwargs=None`` selects the per-planner default (``{"tau": 1.5}`` for ORCA, whose
    library default of 3 s is long for ``v_max = 4``); an explicit dict is merged over that default. ``seed`` is passed to
    every component that takes one unless the kwargs already name a ``seed``. ``controller_kwargs`` is merged over the
    per-controller default too (``{"kp": 4.0, "ki": 0.0}`` for PID, see ``_DEFAULT_CONTROLLER_KWARGS``); pass
    ``{"kp": 5.0, "ki": 6.0}`` for the library gains.

    Assumptions of the CBF's discrete-time argument, which the constructor checks with a ``RuntimeWarning``:
    ``gamma * dt <= 1`` and a sensing range above ``2 * radius + margin + 2 * v_max * dt``. The wall test samples every
    micro-step at most 0.5 cells apart, so it holds for any ``dt``.

    Extra knobs: ``goal_gain`` [1/s] (preferred speed = ``goal_gain`` x remaining path length near the end, capped at
    ``v_max``), ``path_tol`` (segment tie tolerance [cells]), ``tracking_window`` (segments searched ahead of the pointer),
    ``max_neighbors`` / ``max_points`` (sensing budgets per robot).
    """

    global_planner: str = "astar"
    local_planner: str = "orca"
    safety_filter: Optional[str] = "cbf"
    controller: str = "pid"
    dt: float = 0.25
    limits: RobotLimits = field(default_factory=RobotLimits)
    plant: Optional[PlantParams] = None
    seed: int = 0
    lookahead: float = 1.5
    sensing_radius: float = 6.0
    local_planner_kwargs: Optional[dict] = None
    controller_kwargs: dict = field(default_factory=dict)
    safety_kwargs: dict = field(default_factory=dict)
    global_planner_kwargs: dict = field(default_factory=dict)
    goal_gain: float = 1.5
    path_tol: float = 0.25
    tracking_window: int = 64
    max_neighbors: int = 16
    max_points: int = 24

    def __post_init__(self) -> None:
        if not (math.isfinite(self.dt) and self.dt > 0):
            raise ValueError(f"dt must be positive and finite, got {self.dt!r}")
        for name in ("lookahead", "sensing_radius", "goal_gain"):
            v = getattr(self, name)
            if not (math.isfinite(v) and v > 0):
                raise ValueError(f"{name} must be positive and finite, got {v!r}")
        if not (math.isfinite(self.path_tol) and self.path_tol >= 0):
            raise ValueError(f"path_tol must be non-negative and finite, got {self.path_tol!r}")
        if int(self.tracking_window) < 1 or int(self.max_neighbors) < 0 or int(self.max_points) < 0:
            raise ValueError("tracking_window must be >= 1 and the sensing budgets must be >= 0")
        if self.plant is None:
            self.plant = NOMINAL_PLANT
        if self.safety_filter in ("none", "None", ""):
            self.safety_filter = None


@dataclass
class AgentHits:
    """Robot-robot contacts of one decision (one record per pair, the strongest contact).

    ``pairs[P, 2]`` (``i < j``, sorted), ``impact[P]`` relative speed at that contact in cells per micro-step,
    ``pair_speeds[P, 2]`` the two robots' own speeds there, ``pair_step[P]`` its micro-step, ``pair_new[P]`` False when the
    pair already overlapped at the start of the decision (a resting contact, not a new collision). ``speeds[N]`` is the own
    speed [cells per micro-step] at the robot's strongest contact, or the maximum over the decision for a robot without one.
    """

    pairs: np.ndarray
    impact: np.ndarray
    speeds: np.ndarray
    pair_speeds: np.ndarray
    pair_step: np.ndarray
    pair_new: np.ndarray


@dataclass
class ExecutionResult:
    """Outcome of :meth:`KinematicExecutor.run` (``N`` robots, ``T`` micro-steps)."""

    cell_trace: np.ndarray          # int32 [T, N, 2] cell after every micro-step
    cell_positions: np.ndarray      # int32 [N, 2] final cells
    positions: np.ndarray           # float64 [N, 2] final continuous positions
    headings: np.ndarray            # float64 [N]
    twists: np.ndarray              # float64 [N, 3]
    moved_cells: np.ndarray         # int32 [N] micro-steps that ended in a different cell than the one before
    path_progress: np.ndarray       # int32 [N] cells advanced along the planned path (arc length of the projection)
    wall_hit: np.ndarray            # bool [N]
    wall_hit_step: np.ndarray       # int32 [N] micro-step of the wall hit, -1 if none
    aborted: np.ndarray             # bool [N] stopped after a wall hit for the rest of the decision
    agent_hits: AgentHits
    safety_feasible_frac: np.ndarray   # float32 [N] share of the robot's micro-steps with a feasible filter QP (1 if unfiltered)
    safety_modified_frac: np.ndarray   # float32 [N] share of micro-steps in which the filter changed the command
    timings: dict = field(default_factory=dict)   # seconds per stage of this call


# --------------------------------------------------------------------------------------------------------------------
# Executor
# --------------------------------------------------------------------------------------------------------------------
def _make(factory, name: str, kwargs: dict, seed: int):
    """Registry construction that hands ``seed`` to components that accept one (a TypeError about ``seed`` retries)."""
    if "seed" not in kwargs:
        try:
            return factory(name, seed=seed, **kwargs)
        except TypeError as exc:
            if "seed" not in str(exc):
                raise
    return factory(name, **kwargs)


def _wrap_angle(a: np.ndarray) -> np.ndarray:
    return a - 2.0 * np.pi * np.floor((a + np.pi) / (2.0 * np.pi))


class KinematicExecutor:
    """Executes planned paths for a fleet with the local planner, safety filter, controller and plant of the config."""

    def __init__(self, config: Optional[ExecutionConfig], num_agents: int, gt_map: np.ndarray) -> None:
        self.config = config if config is not None else ExecutionConfig()
        cfg = self.config
        n = int(num_agents)
        if n < 1:
            raise ValueError(f"num_agents must be >= 1, got {num_agents!r}")
        gt = np.asarray(gt_map)
        if gt.ndim != 2:
            raise ValueError(f"gt_map must be 2-D [H, W], got shape {gt.shape}")
        self.num_agents = n
        self.height, self.width = int(gt.shape[0]), int(gt.shape[1])
        self._occ = np.ascontiguousarray(gt == OCCUPIED)
        self.limits = cfg.limits
        self.dt = float(cfg.dt)

        self.global_planner = _make(get_global_planner, cfg.global_planner, dict(cfg.global_planner_kwargs), cfg.seed)
        local_kwargs = {"limits": cfg.limits, "dt": cfg.dt, "lookahead": cfg.lookahead,
                        **_DEFAULT_LOCAL_KWARGS.get(cfg.local_planner, {}), **(cfg.local_planner_kwargs or {})}
        self.local_planner = _make(get_local_planner, cfg.local_planner, local_kwargs, cfg.seed)
        self.safety = None
        if cfg.safety_filter is not None:
            self.safety = get_safety_filter(cfg.safety_filter, **{"limits": cfg.limits, **cfg.safety_kwargs})
        ctrl_kwargs = {"limits": cfg.limits, "plant": NOMINAL_PLANT,
                       **_DEFAULT_CONTROLLER_KWARGS.get(cfg.controller, {}), **cfg.controller_kwargs}
        self.controller = _make(get_controller, cfg.controller, ctrl_kwargs, cfg.seed)
        self._array_planner = hasattr(self.local_planner, "compute_velocity_arrays")
        self._heading_gain = float(getattr(self.local_planner, "heading_gain", 4.0))
        # a plant step moves a robot by at most v_max * dt; the wall test needs a sample every _WALL_SAMPLE cells of that
        self._wall_samples = max(1, int(math.ceil(float(self.limits.v_max) * self.dt / _WALL_SAMPLE - 1e-9)))
        self._check_assumptions()

        self._plant = PlanarBody(batch=n, params=cfg.plant, limits=cfg.limits)
        self.pos = np.zeros((n, 2))
        self.theta = np.zeros(n)
        self.cell_positions = np.zeros((n, 2), dtype=np.int32)
        self.timings = {k: 0.0 for k in (*_STAGES, "plan")}
        self.steps = 0
        # costmap cache of plan()
        self._cm_key: Optional[tuple] = None
        self._cm_base: Optional[Costmap] = None
        self._cm_counter = 0
        self._started = False

    def _check_assumptions(self) -> None:
        """Warn when the configuration leaves the range where the CBF's discrete-time argument holds (its docstring)."""
        sf = self.safety
        if sf is None or not all(hasattr(sf, a) for a in ("gamma", "margin", "sense_dist", "static_radius")):
            return
        step = float(self.limits.v_max) * self.dt
        if sf.gamma * self.dt > 1.0:
            warnings.warn(f"safety filter: gamma * dt = {sf.gamma * self.dt:.2f} > 1, so one step can jump over the barrier "
                          "(the CBF's discrete-time argument needs gamma * dt <= 1)", RuntimeWarning, stacklevel=3)
        reach = min(float(self.config.sensing_radius), float(sf.sense_dist))
        radius = float(self.limits.radius)
        need = max(2.0 * radius + sf.margin + 2.0 * step, radius + sf.static_radius + sf.margin + step)
        if reach <= need:
            warnings.warn(f"safety filter: the sensing range {reach:.2f} is not above {need:.2f} = barrier radius + the "
                          "distance the robots can close in one micro-step, so a constraint can appear too late",
                          RuntimeWarning, stacklevel=3)

    # ------------------------------------------------------------------ state
    @property
    def positions(self) -> np.ndarray:
        return self.pos.copy()

    @property
    def twists(self) -> np.ndarray:
        return self._plant.twist.copy()

    @staticmethod
    def _cells(xy: np.ndarray) -> np.ndarray:
        return np.floor(xy + 0.5).astype(np.int32)

    def reset(self, cell_positions) -> None:
        """Start an episode: robots at their cell centres, zero twists, every layer reset.

        Every start cell must be free and inside the map, and no two robots may start closer than the barrier radius of the
        safety filter (``2 * radius + margin``; ``2 * radius`` without a filter), which is the ``h >= 0`` precondition of
        the CBF: coincident robots have no escape direction, the filter brakes forever and the pair overlaps in every
        decision. Distinct cells are at least one cell apart, so only duplicates (or a radius above 0.42) trip this.
        """
        cells = np.asarray(cell_positions)
        if cells.shape != (self.num_agents, 2):
            raise ValueError(f"cell_positions must have shape ({self.num_agents}, 2), got {cells.shape}")
        cells = cells.astype(np.int64)
        inb = (cells[:, 0] >= 0) & (cells[:, 0] < self.width) & (cells[:, 1] >= 0) & (cells[:, 1] < self.height)
        if not inb.all() or self._occ[cells[:, 1].clip(0, self.height - 1), cells[:, 0].clip(0, self.width - 1)].any():
            raise ValueError("every start cell must lie inside the map on a free cell")
        if self.num_agents > 1:
            margin = 0.0 if self.safety is None else float(getattr(self.safety, "margin", 0.0))
            need = 2.0 * float(self.limits.radius) + margin
            diff = cells[:, None, :] - cells[None, :, :]
            d2 = (diff * diff).sum(axis=2).astype(np.float64)
            np.fill_diagonal(d2, np.inf)
            i, j = np.unravel_index(int(np.argmin(d2)), d2.shape)
            if d2[i, j] < need * need:
                raise ValueError(f"start cells of robots {min(i, j)} and {max(i, j)} are {math.sqrt(d2[i, j]):.2f} cells "
                                 f"apart, below the barrier radius {need:.2f}")
        self.pos = cells.astype(np.float64)
        self.theta = np.zeros(self.num_agents)
        self.cell_positions = cells.astype(np.int32)
        self._plant = PlanarBody(batch=self.num_agents, params=self.config.plant, limits=self.limits)
        self.global_planner.reset()
        self.local_planner.reset()
        if self.safety is not None:
            self.safety.reset()
        self.controller.reset(batch_size=self.num_agents)
        self.timings = {k: 0.0 for k in (*_STAGES, "plan")}
        self.steps = 0
        self._cm_key = None
        self._cm_base = None
        self._started = True

    def _require_started(self) -> None:
        if not self._started:
            raise RuntimeError("call reset(cell_positions) before plan() / run()")

    # ------------------------------------------------------------------ Layer 1
    def plan(self, goals, planning_grid, grid_version: int, active_mask=None, blocked_extra=None) -> list[Path]:
        """Paths from every active robot's cell to its goal cell on the planning grid.

        ``planning_grid[H, W]`` marks traversable cells with 1 (everything else is blocked), ``blocked_extra[H, W]`` (bool)
        blocks more cells (the planning overlay). ``grid_version`` must change whenever the grid or the overlay changes;
        the costmap (and with it a planner's caches) is reused while it stays the same. The start cell of every planned
        robot is treated as traversable even when the grid or the overlay marks it. Robots outside ``active_mask`` get a
        failed path (``info["reason"] == "inactive"``); an unreachable goal gives the planner's failed path.
        """
        self._require_started()
        t0 = time.perf_counter()
        n = self.num_agents
        goals = np.asarray(goals)
        if goals.shape != (n, 2):
            raise ValueError(f"goals must have shape ({n}, 2), got {goals.shape}")
        active = np.ones(n, dtype=bool) if active_mask is None else np.asarray(active_mask, dtype=bool)
        if active.shape != (n,):
            raise ValueError(f"active_mask must have shape ({n},), got {active.shape}")
        grid = np.asarray(planning_grid)
        if grid.shape != (self.height, self.width):
            raise ValueError(f"planning_grid must have shape ({self.height}, {self.width}), got {grid.shape}")
        extra = None if blocked_extra is None else np.asarray(blocked_extra, dtype=bool)
        if extra is not None and extra.shape != grid.shape:
            raise ValueError(f"blocked_extra must have shape {grid.shape}, got {extra.shape}")

        key = (int(grid_version), None if extra is None else hash(extra.tobytes()), grid.shape)
        if key != self._cm_key or self._cm_base is None:
            cost = np.where(grid == 1, 1.0, np.inf).astype(np.float32)
            if extra is not None:
                cost[extra] = np.inf
            self._cm_counter += 1
            self._cm_base = Costmap(cost=cost, version=self._cm_counter)
            self._cm_key = key
        cm = self._cm_base
        idx = np.flatnonzero(active)
        starts = self.cell_positions[idx].astype(np.int64)
        blocked_start = ~np.isfinite(cm.cost[starts[:, 1], starts[:, 0]]) if len(idx) else np.zeros(0, dtype=bool)
        if blocked_start.any():
            cost = cm.cost.copy()
            cost[starts[blocked_start, 1], starts[blocked_start, 0]] = 1.0
            self._cm_counter += 1
            cm = Costmap(cost=cost, version=self._cm_counter)

        paths: list[Path] = [Path.failure(start=tuple(int(v) for v in self.cell_positions[i]), reason="inactive")
                             for i in range(n)]
        if len(idx):
            planned = self.global_planner.plan_batch(starts, goals[idx].astype(np.int64), cm)
            for i, p in zip(idx, planned):
                paths[int(i)] = p
        self.timings["plan"] += time.perf_counter() - t0
        return paths

    # ------------------------------------------------------------------ sensing
    def sense(self, status=None, stopped=None) -> tuple[np.ndarray, np.ndarray]:
        """What every robot sees now: ``neigh[N, K, 6]`` (NaN padded rows ``(x, y, vx, vy, r, is_static)``) and
        ``points[N, M, 2]`` (NaN padded blocked-cell centres). ``status`` (int8 ``[N]``) marks SHUTDOWN and
        ACTUATOR_FAILED robots static; ``stopped`` (bool ``[N]``) marks robots that stand still for other reasons."""
        self._require_started()
        n = self.num_agents
        static = np.zeros(n, dtype=bool)
        if status is not None:
            st = np.asarray(status)
            static |= (st == AgentStatus.SHUTDOWN) | (st == AgentStatus.ACTUATOR_FAILED)
        if stopped is not None:
            static |= np.asarray(stopped, dtype=bool)
        return self._sense(static)

    def _sense(self, static: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        cfg = self.config
        n = self.num_agents
        k = int(min(cfg.max_neighbors, n - 1))
        m = int(cfg.max_points)
        neigh = np.empty((n, k, 6))
        pts = np.empty((n, m, 2))
        _neighbors_kernel(self.pos, self._plant.twist, static, float(self.limits.radius), float(cfg.sensing_radius),
                          neigh, np.empty((n, k)))
        _points_kernel(self.pos, self._occ, float(cfg.sensing_radius), pts, np.empty((n, m)))
        return neigh, pts

    # ------------------------------------------------------------------ helpers of the micro-step
    def _pack(self, paths: Sequence[Path]):
        n = self.num_agents
        p_count = np.zeros(n, dtype=np.int64)
        parts = []
        for i, p in enumerate(paths):
            if p is not None and p.success and p.points.shape[0] > 0:
                p_count[i] = p.points.shape[0]
                parts.append(p.points)
        pp = np.ascontiguousarray(np.concatenate(parts), dtype=np.float64) if parts else np.zeros((0, 2))
        p_start = np.cumsum(p_count) - p_count
        pcum = np.zeros(pp.shape[0])
        if pp.shape[0] > 1:
            d = np.zeros(pp.shape[0])
            d[1:] = np.hypot(np.diff(pp[:, 0]), np.diff(pp[:, 1]))
            has = p_count > 0
            d[p_start[has]] = 0.0
            c = np.cumsum(d)
            pcum = c - np.repeat(c[p_start[has]], p_count[has])
        return pp, pcum, p_start, p_count

    def _track(self, packed, seg, pref, s_arr, rem) -> None:
        """Advance the segment pointers and refresh ``pref`` (preferred velocity), ``s_arr`` and ``rem`` in place."""
        pp, pcum, p_start, p_count = packed
        cfg = self.config
        _track_kernel(self.pos, pp, pcum, p_start, p_count, seg, cfg.lookahead, cfg.path_tol, int(cfg.tracking_window),
                      float(self.limits.v_max), cfg.goal_gain, pref, s_arr, rem)

    def _blocked_at(self, xy: np.ndarray) -> np.ndarray:
        cx = np.floor(xy[:, 0] + 0.5).astype(np.int64)
        cy = np.floor(xy[:, 1] + 0.5).astype(np.int64)
        inside = (cx >= 0) & (cx < self.width) & (cy >= 0) & (cy < self.height)
        return ~inside | self._occ[cy.clip(0, self.height - 1), cx.clip(0, self.width - 1)]

    def _wall_hit(self, p0: np.ndarray, p1: np.ndarray) -> np.ndarray:
        """Robots whose straight move ``p0 -> p1`` ends in, or passes through, a blocked cell or the outside of the map.
        The move is sampled every ``_WALL_SAMPLE`` cells (end point and mid point at the default ``v_max * dt`` of 1 cell), so
        a one-cell wall cannot be jumped over for any ``dt``. Only the centre is tested, not the body disc."""
        m = self._wall_samples
        hit = self._blocked_at(p1)
        d = p1 - p0
        for k in range(1, m):
            hit |= self._blocked_at(p0 + (k / m) * d)
        return hit

    def _local_command(self, pref, rem, neigh, pts, pp, p_start, p_count, seg, movable) -> np.ndarray:
        """``[N, 3]`` twist command of the local planner (zeros for robots that hold)."""
        n = self.num_agents
        lp = self.local_planner
        cmd = np.zeros((n, 3))
        vel = self._plant.twist
        if self._array_planner:
            v = lp.compute_velocity_arrays(self.pos, vel[:, :2], pref, neigh, pts, heading=self.theta)
            cmd[:, :2] = v
            speed = np.hypot(v[:, 0], v[:, 1])
            err = _wrap_angle(np.arctan2(v[:, 1], v[:, 0]) - self.theta)
            w = np.clip(self._heading_gain * err, -self.limits.w_max, self.limits.w_max)
            cmd[:, 2] = np.where(speed > _HEADING_MIN_SPEED, w, 0.0)
            return cmd
        idx = np.flatnonzero(movable & (p_count > 0))
        if len(idx) == 0:
            return cmd
        paths, obstacles = [], []
        for i in idx:
            s0 = int(p_start[i])
            first = max(int(seg[i]), 0)
            paths.append(Path(points=pp[s0 + first:s0 + int(p_count[i])]))
            row = neigh[i]
            pt = pts[i]
            obstacles.append(Obstacles(points=pt[np.isfinite(pt[:, 0])], agents=row[np.isfinite(row[:, 0])]))
        poses = np.column_stack([self.pos[idx], self.theta[idx]])
        cmd[idx] = lp.compute_velocity_batch(poses, vel[idx], paths, obstacles)
        # arrival limit: the speed profiles at the end of the path differ between planners, and the steeper ones
        # (e.g. distance / dt) make the position loop around a lagging velocity loop (PID) oscillate. Capping the speed at
        # ``goal_gain`` x remaining length is the profile the preferred velocity of the array planners uses.
        speed = np.hypot(cmd[idx, 0], cmd[idx, 1])
        cap = self.config.goal_gain * rem[idx]
        cmd[idx, :2] *= np.minimum(1.0, cap / np.maximum(speed, 1e-12))[:, None]
        return cmd

    def _filter(self, cmd, neigh, pts) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Safety filter on the linear part; returns ``(command, feasible[N], modified[N])``."""
        n = self.num_agents
        if self.safety is None:
            return cmd, np.ones(n, dtype=bool), np.zeros(n, dtype=bool)
        sf = self.safety
        if hasattr(sf, "filter_arrays"):
            v, info = sf.filter_arrays(self.pos, cmd[:, :2], neigh, pts)
            out = cmd.copy()
            out[:, :2] = v
            return out, np.asarray(info["feasible"], dtype=bool), np.asarray(info["modified"], dtype=bool)
        obstacles = [Obstacles(points=pts[i][np.isfinite(pts[i][:, 0])], agents=neigh[i][np.isfinite(neigh[i][:, 0])])
                     for i in range(n)]
        out, info = sf.filter_batch(np.column_stack([self.pos, self.theta]), cmd, obstacles)
        return out, np.asarray(info["feasible"], dtype=bool), np.asarray(info["modified"], dtype=bool)

    # ------------------------------------------------------------------ Layers 2 and 3
    def run(self, paths: Sequence[Path], n_micro_steps: int, status=None) -> ExecutionResult:
        """Execute ``n_micro_steps`` micro-steps along ``paths`` (one per robot; failed or empty paths mean "hold").

        ``status`` (int8 ``[N]``, default all ACTIVE): SHUTDOWN and ACTUATOR_FAILED robots are frozen (zero twist, listed
        as static for the others). See the module docstring for the events.
        """
        self._require_started()
        n = self.num_agents
        steps = int(n_micro_steps)
        if steps < 0:
            raise ValueError(f"n_micro_steps must be >= 0, got {n_micro_steps!r}")
        if len(paths) != n:
            raise ValueError(f"need one path per robot ({n}), got {len(paths)}")
        st = np.zeros(n, dtype=np.int8) if status is None else np.asarray(status, dtype=np.int8)
        if st.shape != (n,):
            raise ValueError(f"status must have shape ({n},), got {st.shape}")
        dt = self.dt
        radius = float(self.limits.radius)
        frozen = (st == AgentStatus.SHUTDOWN) | (st == AgentStatus.ACTUATOR_FAILED)
        stopped = frozen.copy()                      # frozen plus robots that hit a wall during this decision
        aborted = np.zeros(n, dtype=bool)
        plant = self._plant
        plant.twist[frozen] = 0.0

        packed = self._pack(paths)
        pp, pcum, p_start, p_count = packed
        seg = np.full(n, -1, dtype=np.int64)
        pref = np.zeros((n, 2))
        s_arr = np.zeros(n)
        rem = np.zeros(n)
        self._track(packed, seg, pref, s_arr, rem)
        s_start = s_arr.copy()

        cap = n * (n - 1) // 2
        ci, cj = np.empty(max(cap, 1), dtype=np.int64), np.empty(max(cap, 1), dtype=np.int64)
        overlap0 = set()
        if n > 1:
            c0 = _contacts_kernel(self.pos, self.pos, 2.0 * radius, ci, cj)
            overlap0 = {(int(ci[c]), int(cj[c])) for c in range(c0)}

        cell_trace = np.zeros((steps, n, 2), dtype=np.int32)
        wall_hit = np.zeros(n, dtype=bool)
        wall_step = np.full(n, -1, dtype=np.int32)
        moved = np.zeros(n, dtype=np.int32)
        spd_max = np.zeros(n)
        feas_cnt = np.zeros(n)
        mod_cnt = np.zeros(n)
        filt_cnt = np.zeros(n)
        hits: dict = {}
        prev_cells = self.cell_positions.copy()
        stage = {k: 0.0 for k in _STAGES}
        clock = time.perf_counter

        for t in range(steps):
            t0 = clock()
            neigh, pts = self._sense(stopped)
            t1 = clock()
            if t > 0:
                self._track(packed, seg, pref, s_arr, rem)
            pref[stopped] = 0.0
            t2 = clock()
            cmd = self._local_command(pref, rem, neigh, pts, pp, p_start, p_count, seg, ~stopped)
            t3 = clock()
            cmd, feasible, modified = self._filter(cmd, neigh, pts)
            t4 = clock()
            move = ~stopped
            filt_cnt[move] += 1.0
            feas_cnt[move] += feasible[move]
            mod_cnt[move] += modified[move]
            cmd[stopped] = 0.0
            current = plant.twist.copy()
            current[stopped] = 0.0
            u = self.controller.step(cmd, current, dt)
            u[stopped] = 0.0
            plant.step(u, dt)
            bad = ~np.isfinite(plant.twist).all(axis=1)      # a misbehaving controller must not poison the state
            plant.twist[bad | stopped] = 0.0
            twist = plant.twist
            t5 = clock()

            p0 = self.pos
            p1 = p0 + twist[:, :2] * dt
            hit = ~stopped & self._wall_hit(p0, p1)
            if hit.any():
                p1 = np.where(hit[:, None], p0, p1)
                twist[hit] = 0.0
                new = hit & ~wall_hit
                wall_step[new] = t
                wall_hit |= hit
                aborted |= hit
                stopped = stopped | hit
            self.pos = p1
            self.theta = _wrap_angle(self.theta + twist[:, 2] * dt)
            cells = self._cells(p1)
            cell_trace[t] = cells
            moved += (cells != prev_cells).any(axis=1)
            prev_cells = cells
            spd = np.hypot(twist[:, 0], twist[:, 1]) * dt
            np.maximum(spd_max, spd, out=spd_max)
            if n > 1:
                cnt = _contacts_kernel(p0, p1, 2.0 * radius, ci, cj)
                for c in range(cnt):
                    i, j = int(ci[c]), int(cj[c])
                    impact = math.hypot(twist[i, 0] - twist[j, 0], twist[i, 1] - twist[j, 1]) * dt
                    rec = hits.get((i, j))
                    if rec is None or impact > rec[0]:
                        hits[(i, j)] = (impact, spd[i], spd[j], t)
            t6 = clock()
            stage["neighbours"] += t1 - t0
            stage["track"] += t2 - t1
            stage["local"] += t3 - t2
            stage["safety"] += t4 - t3
            stage["controller"] += t5 - t4
            stage["integrate"] += t6 - t5

        self.cell_positions = self._cells(self.pos)
        self.steps += steps
        # arc length of the final projection (the pointer keeps its monotone state)
        self._track(packed, seg, pref, s_arr, rem)
        progress = np.rint(np.maximum(s_arr - s_start, 0.0)).astype(np.int32)

        keys = sorted(hits)
        pairs = np.array(keys, dtype=np.int32).reshape(-1, 2)
        impact = np.array([hits[k][0] for k in keys], dtype=np.float32)
        pair_speeds = np.array([[hits[k][1], hits[k][2]] for k in keys], dtype=np.float32).reshape(-1, 2)
        pair_step = np.array([hits[k][3] for k in keys], dtype=np.int32)
        pair_new = np.array([k not in overlap0 for k in keys], dtype=bool)
        speeds = spd_max.astype(np.float32)
        best = np.full(n, -1.0)
        for p, (i, j) in enumerate(keys):
            for a, sp in ((i, pair_speeds[p, 0]), (j, pair_speeds[p, 1])):
                if impact[p] > best[a]:
                    best[a] = impact[p]
                    speeds[a] = sp
        with np.errstate(invalid="ignore", divide="ignore"):
            feas = np.where(filt_cnt > 0, feas_cnt / np.maximum(filt_cnt, 1.0), 1.0).astype(np.float32)
            modf = np.where(filt_cnt > 0, mod_cnt / np.maximum(filt_cnt, 1.0), 0.0).astype(np.float32)
        for k, v in stage.items():
            self.timings[k] += v
        return ExecutionResult(
            cell_trace=cell_trace, cell_positions=self.cell_positions.copy(), positions=self.pos.copy(),
            headings=self.theta.copy(), twists=plant.twist.copy(), moved_cells=moved, path_progress=progress,
            wall_hit=wall_hit, wall_hit_step=wall_step, aborted=aborted,
            agent_hits=AgentHits(pairs=pairs, impact=impact, speeds=speeds, pair_speeds=pair_speeds,
                                 pair_step=pair_step, pair_new=pair_new),
            safety_feasible_frac=feas, safety_modified_frac=modf, timings=dict(stage))
