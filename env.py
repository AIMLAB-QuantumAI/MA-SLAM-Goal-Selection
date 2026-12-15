"""Multi-agent frontier exploration environment (grid and kinematic execution backends).

``MultiAgentExplorationEnv`` runs 1 to 128 agents on the legacy 50x30 map or on a tiled map (docs/large_scale/SPEC_LARGE_SCALE_ENV.md). Every new feature
is opt-in: an environment built with default arguments reproduces the original ``env.py`` (observations and masks byte
for byte, rewards to float32 tolerance), which ``tests/test_env_legacy_equivalence.py`` checks against a recording.

Conventions: maps are ``int8[H, W]`` indexed ``[y, x]`` with ``UNKNOWN = 0``, ``FREE = 1``, ``OCCUPIED = -1`` (the ground
truth holds ``OCCUPIED`` and ``0``); positions and goals are ``(x, y)``.

Planning map: the shared known map with the cells of failed agents forced to ``OCCUPIED`` (``dyn_occupied`` overlay). It
feeds observation channels 0 and 1, the action masks and the path planner, and it is what makes the others walk around a
wreck. ``global_map`` itself, and therefore coverage, is never touched by the overlay.

Execution backends: a decision (a goal cell per agent) is planned by ``_plan_decision`` and turned into motion by
``_execute_decision``; ``step`` does everything else (decision-level rewards, proximity / social / revisit terms, team
coverage, termination, masks, observations, faults) for both backends. ``execution_mode="grid"`` moves agents cell by cell
along the A* path. ``execution_mode="kinematic"`` hands the goals to ``sim2d.execution.KinematicExecutor`` (global planner ->
local planner -> safety filter -> controller -> plant, docs/large_scale/SPEC_HIERARCHICAL_STACK.md section 7): the executor works on continuous positions, and
the env sees the rounded cell of every micro-step, the wall hits and the robot-robot contacts it reports.

Profiling: ``env.profile`` is ``None`` (off, no clock reads). Assign a dict to collect the seconds spent per stage of
``step`` (``faults``, ``masks``, ``paths``, ``moves``, ``lidar``, ``reward``, ``info``, ``obs``; ``masks/<part>`` are parts
of ``masks``) until ``clear_stage_times()``; ``scripts/bench_env_fps.py`` reports them.
"""
from __future__ import annotations

import copy
import dataclasses
import logging
import math
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

import gymnasium as gym
import numba as nb
import numpy as np
from gymnasium import spaces

from sim2d import comm as _comm
from sim2d import fields as _fields
from sim2d import kernels as _kernels
from sim2d import knn as _knn
from sim2d import relay_policy as _relay_policy
from sim2d.faults import (CAPABILITIES_BY_STATUS, AgentStatus, FaultCapabilities, FaultConfig, FaultEvent,
                          FaultInjector)
from sim2d.ids import agent_ids as _make_agent_ids
from sim2d.ids import validate_num_agents
from sim2d.maps import BASE_HEIGHT, BASE_WIDTH, MapConfig, build_base_tile, build_map, tiled_shape

logger = logging.getLogger(__name__)

GridPos = Tuple[int, int]
Action = Union[int, Sequence[int], np.ndarray]

_ACTIVE = int(AgentStatus.ACTIVE)
_ACTUATOR_FAILED = int(AgentStatus.ACTUATOR_FAILED)
_SHUTDOWN = int(AgentStatus.SHUTDOWN)

OBS_MODES = ("map", "local")
NEIGHBOR_OBS_MODES = ("all", "knn")
EXECUTION_MODES = ("grid", "kinematic")

# Observation buffers of at least this size are recycled (see ``MultiAgentExplorationEnv._new_obs``): a fresh array of that
# size costs a page fault per 4 KiB on first touch and a release when it is dropped, which is the largest cost of a step in
# map observation mode (docs/large_scale/REPORT_SCALE_BENCHMARK.md).
_OBS_POOL_MIN_BYTES = 4 << 20
_OBS_POOL_SIZE = 2


def _pool_refcounts(pool: List[np.ndarray]) -> List[int]:
    """Reference count of every array of ``pool``, taken the same way for the calibration below and for real use."""
    return [sys.getrefcount(buf) for buf in pool]


try:
    # what the count of an array is when nothing but the pool list holds it; None where references cannot be counted
    _POOLED_FREE_REFCOUNT: Optional[int] = _pool_refcounts([np.empty(1, dtype=np.float32)])[0]
except (AttributeError, TypeError):  # pragma: no cover - interpreters without sys.getrefcount
    _POOLED_FREE_REFCOUNT = None


TEAM_SCALING_ELIGIBLE_TERMS = frozenset(
    {"success_bonus", "frontier_utility_coef", "progress_coef", "social_margin_bonus"}
)  # reward terms with no built-in cross-agent split whose team-wide total scales ~linearly with agent count
   # (docs/large_scale/SPEC_REWARD_AGENT_COUNT_SCALING.md); eligible for RewardConfig.team_scaling_terms.


@dataclass
class RewardConfig:
    step_penalty: float = -0.03
    invalid_goal_penalty: float = -0.60
    no_progress_penalty: float = -0.25
    collision_penalty: float = -0.35
    proximity_penalty_near: float = -0.12
    proximity_penalty_close: float = -0.35
    revisit_penalty: float = -0.015
    travel_cost: float = -0.01
    free_cell_reward: float = 0.12
    obstacle_cell_reward: float = 0.03
    frontier_utility_coef: float = 0.004
    path_length_coef: float = -0.004
    team_delta_free_coef: float = 0.01
    success_bonus: float = 35.0
    # Terms added by docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 8. Zero (False) keeps the legacy behaviour.
    collision_wall_penalty: float = 0.0   # replaces collision_penalty for wall / obstacle hits when non-zero
    collision_agent_penalty: float = 0.0  # replaces it for agent-agent collisions and is paid by both parties
    social_margin_bonus: float = 0.0
    social_margin_dist: float = 3.0
    social_sense_dist: float = 6.0
    progress_coef: float = 0.0            # per cell advanced along the planned path
    individual_discovery_coef: float = 0.0  # per newly discovered cell, split evenly between simultaneous discoverers
    shutdown_penalty: float = 0.0         # paid by the agent that is shut down
    wall_hit_abort: bool = False          # a wall hit cancels the rest of that decision's path (grid backend only)
    # RELAY role cost/bonus (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md section 3, P0-P2). Both
    # default to a no-op: relay_bonus_coef=0.0 adds nothing, relay_exploration_scale=1.0 leaves frontier_utility_coef
    # and individual_discovery_coef untouched. A robot's RELAY-role status (env.py's relay_policy, or simply being
    # ACTUATOR_FAILED) carries no cost on its own -- P0 found that pairing a bonus with no cost would just reward an
    # empty label, not the "gave up exploration to relay" sacrifice cooperation-credit ablations are meant to study.
    # Added once per decision to each RELAY-role agent's reward -- in practice only a policy-assigned, still-ACTIVE
    # relay ever collects it: an agent that was ACTUATOR_FAILED (a forced relay) at the start of this decision is
    # `failed_at_start`, and its entire reward -- this bonus included -- is zeroed below, matching every other term.
    relay_bonus_coef: float = 0.0
    relay_exploration_scale: float = 1.0     # frontier_utility_coef/individual_discovery_coef x= this for RELAY-role agents
    # Terms added by docs/large_scale/SPEC_REWARD_AGENT_COUNT_SCALING.md. ``team_scaling_mode="none"`` (default) keeps the
    # legacy behaviour: every term below is added to ``rewards`` at its raw coefficient, exactly as before this option
    # existed. Set it to shrink the terms named in ``team_scaling_terms`` as the team grows, so that a milestone which
    # isn't N times harder to reach with N agents doesn't pay out N times as much team-wide.
    team_scaling_mode: str = "none"       # "none" | "inv_n" (divide by N) | "inv_sqrt_n" (divide by sqrt(N))
    team_scaling_terms: Tuple[str, ...] = ("success_bonus",)  # subset of TEAM_SCALING_ELIGIBLE_TERMS; ignored when mode="none"

    def __post_init__(self) -> None:
        self.team_scaling_terms = tuple(self.team_scaling_terms)  # e.g. a list from a JSON --reward-json override
        if self.team_scaling_mode not in ("none", "inv_n", "inv_sqrt_n"):
            raise ValueError(
                f"team_scaling_mode must be one of ('none', 'inv_n', 'inv_sqrt_n'), got {self.team_scaling_mode!r}"
            )
        unknown = set(self.team_scaling_terms) - TEAM_SCALING_ELIGIBLE_TERMS
        if unknown:
            raise ValueError(
                f"team_scaling_terms has unknown entries {sorted(unknown)}; eligible terms are "
                f"{sorted(TEAM_SCALING_ELIGIBLE_TERMS)}"
            )
        if not 0.0 <= float(self.relay_exploration_scale) <= 1.0:  # also rejects NaN
            raise ValueError(f"relay_exploration_scale must be in [0, 1], got {self.relay_exploration_scale!r}")

    @classmethod
    def legacy(cls) -> "RewardConfig":
        """The original reward (identical to ``RewardConfig()``)."""
        return cls()

    @classmethod
    def v2(cls, **overrides: Any) -> "RewardConfig":
        """The docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 8 preset: wall and agent collision terms, social margin, progress, discovery credit."""
        values: Dict[str, Any] = dict(
            collision_wall_penalty=-1.0,
            collision_agent_penalty=-0.35,
            social_margin_bonus=0.02,
            social_margin_dist=3.0,
            social_sense_dist=6.0,
            progress_coef=0.02,
            individual_discovery_coef=0.01,
            shutdown_penalty=0.0,
            wall_hit_abort=True,
        )
        values.update(overrides)
        return cls(**values)

    @classmethod
    def v2_1(cls, **overrides: Any) -> "RewardConfig":
        """``v2`` with the social-margin bonus starting where the near-proximity penalty ends (4 cells, not 3).

        ``step`` charges ``proximity_penalty_near`` for every active pair closer than 4 cells, and ``v2`` pays
        ``social_margin_bonus`` when every sensed neighbour is at least 3 cells away, so a neighbour 3 to 4 cells away
        earned the bonus and the penalty at once. Here the two bands no longer overlap: closer than 4 cells is penalised,
        4 to ``social_sense_dist`` cells earns the bonus. Everything else is ``v2``.
        """
        values: Dict[str, Any] = dict(social_margin_dist=4.0)
        values.update(overrides)
        return cls.v2(**values)


@dataclass
class DecisionOutcome:
    """What ``_execute_decision`` reports back to ``step`` (see its docstring for the full contract)."""

    moved_counts: np.ndarray                 # int32[N] micro-steps in which the agent changed cell
    path_progress: np.ndarray                # int32[N] cells advanced along the planned path
    discovery_share: np.ndarray              # float32[N] newly discovered cells, each counted 1 / len(contributors)
    collisions: int = 0                      # rejected proposals (the legacy counter)
    new_free: int = 0
    new_obstacles: int = 0
    collision_counts: Dict[str, int] = field(default_factory=lambda: {"wall": 0, "agent": 0, "dynamic": 0})
    execution: Optional[Dict[str, Any]] = None  # backend statistics for ``info["execution"]`` (kinematic backend only)


@dataclass
class _KinRun:
    """One decision of the kinematic executor, merged over its ``run`` calls (see ``_run_kinematic``)."""

    cell_trace: np.ndarray       # int32[T, N, 2] cell after every micro-step
    cell_positions: np.ndarray   # int32[N, 2] final cells
    positions: np.ndarray        # float64[N, 2] final continuous positions
    moved_cells: np.ndarray      # int32[N] micro-steps that ended in a different cell
    path_progress: np.ndarray    # int32[N] cells advanced along the path
    wall_hit: np.ndarray         # bool[N]
    pairs: np.ndarray            # int64[P, 2] new contact pairs of the decision, each once (low index first)
    feasible: np.ndarray         # float32[N] share of micro-steps with a feasible safety QP
    modified: np.ndarray         # float32[N] share of micro-steps in which the filter changed the command
    cutoff: np.ndarray           # int64[N] first micro-step from which a robot shut down by a contact no longer senses


def _as_execution_config(config: Any):
    """``ExecutionConfig`` from an ``ExecutionConfig``, a dict of its fields or ``None`` (defaults).

    The two nested dataclasses, ``limits`` (``RobotLimits``) and ``plant`` (``PlantParams``), may be given as dicts too, so
    that a JSON file can carry the whole configuration."""
    from controllers.plant import PlantParams
    from planners.types import RobotLimits
    from sim2d.execution import ExecutionConfig  # imported here: the grid backend never needs the planner/controller stack

    if config is None:
        return ExecutionConfig()
    if isinstance(config, ExecutionConfig):
        return config
    if isinstance(config, dict):
        known = {f.name for f in dataclasses.fields(ExecutionConfig)}
        unknown = sorted(set(config) - known)
        if unknown:
            raise ValueError(f"unknown execution_config keys {unknown}; valid keys: {sorted(known)}")
        values = dict(config)
        for key, cls in (("limits", RobotLimits), ("plant", PlantParams)):
            if isinstance(values.get(key), dict):
                fields = {f.name for f in dataclasses.fields(cls)}
                bad = sorted(set(values[key]) - fields)
                if bad:
                    raise ValueError(f"unknown execution_config[{key!r}] keys {bad}; valid keys: {sorted(fields)}")
                values[key] = cls(**values[key])
        return ExecutionConfig(**values)
    raise TypeError(f"execution_config must be an ExecutionConfig, a dict or None, got {type(config).__name__}")


# ==========================================
# Numba helpers
# ==========================================

@nb.njit(cache=True)
def reachable_free_from_numba(start_x, start_y, global_map, map_width, map_height):
    """4-connected BFS over FREE cells from a start cell -> ``(reachable bool[H, W], dist float32[H, W])`` (legacy helper)."""
    reachable = np.zeros((map_height, map_width), dtype=np.bool_)
    dist = np.full((map_height, map_width), np.inf, dtype=np.float32)

    if start_x < 0 or start_x >= map_width or start_y < 0 or start_y >= map_height:
        return reachable, dist
    if global_map[start_y, start_x] != 1:
        return reachable, dist

    reachable[start_y, start_x] = True
    dist[start_y, start_x] = 0.0

    max_q = map_width * map_height
    q_x, q_y = np.zeros(max_q, dtype=np.int32), np.zeros(max_q, dtype=np.int32)
    head, tail = 0, 0

    q_x[tail], q_y[tail] = start_x, start_y
    tail += 1

    dx = np.array([0, 0, -1, 1])
    dy = np.array([-1, 1, 0, 0])

    while head < tail:
        cx, cy = q_x[head], q_y[head]
        head += 1

        for i in range(4):
            nx, ny = cx + dx[i], cy + dy[i]
            if 0 <= nx < map_width and 0 <= ny < map_height:
                if not reachable[ny, nx] and global_map[ny, nx] == 1:
                    reachable[ny, nx] = True
                    dist[ny, nx] = dist[cy, cx] + 1.0
                    q_x[tail], q_y[tail] = nx, ny
                    tail += 1

    return reachable, dist


@nb.njit(cache=True, parallel=True)
def _map_masks_kernel(planning, ig, positions, min_gain, out):
    """Full-map action masks, one row per agent (legacy semantics of ``get_action_masks``), parallel over agents.

    Row ``i`` of ``out`` (``bool[N, H * W]``) marks the cells reachable from agent ``i`` over FREE cells of ``planning``
    whose information gain is at least ``min_gain``; without any such cell, every reachable cell. The cells of the other
    agents are removed and, if nothing is left, the agent's own cell is set. Every task owns its scratch arrays.
    """
    n = positions.shape[0]
    h, w = planning.shape
    total = h * w
    for a in nb.prange(n):
        i = np.int64(a)
        sx = np.int64(positions[i, 0])
        sy = np.int64(positions[i, 1])
        reach = np.zeros(total, dtype=np.bool_)
        queue = np.empty(total, dtype=np.int32)
        head = 0
        tail = 0
        if 0 <= sx < w and 0 <= sy < h and planning[sy, sx] == 1:
            reach[sy * w + sx] = True
            queue[0] = sy * w + sx
            tail = 1
        while head < tail:
            c = np.int64(queue[head])
            head += 1
            cy = c // w
            cx = c - cy * w
            if cy > 0 and not reach[c - w] and planning[cy - 1, cx] == 1:
                reach[c - w] = True
                queue[tail] = c - w
                tail += 1
            if cy < h - 1 and not reach[c + w] and planning[cy + 1, cx] == 1:
                reach[c + w] = True
                queue[tail] = c + w
                tail += 1
            if cx > 0 and not reach[c - 1] and planning[cy, cx - 1] == 1:
                reach[c - 1] = True
                queue[tail] = c - 1
                tail += 1
            if cx < w - 1 and not reach[c + 1] and planning[cy, cx + 1] == 1:
                reach[c + 1] = True
                queue[tail] = c + 1
                tail += 1

        any_gain = False
        for y in range(h):
            for x in range(w):
                if reach[y * w + x] and ig[y, x] >= min_gain:
                    any_gain = True
        any_left = False
        for y in range(h):
            for x in range(w):
                c = y * w + x
                keep = reach[c] and (ig[y, x] >= min_gain or not any_gain)
                out[i, c] = keep
        for j in range(n):
            if j == i:
                continue
            if positions[j, 0] == sx and positions[j, 1] == sy:
                continue
            if 0 <= positions[j, 0] < w and 0 <= positions[j, 1] < h:
                out[i, np.int64(positions[j, 1]) * w + positions[j, 0]] = False
        for c in range(total):
            if out[i, c]:
                any_left = True
                break
        if not any_left and 0 <= sx < w and 0 <= sy < h:
            out[i, sy * w + sx] = True


@nb.njit(cache=True)
def _arc_of_projection(points, starts, counts, xy, tol, out):
    """Arc length of the projection of ``xy[b]`` on polyline ``b`` (``points[starts[b]:starts[b] + counts[b]]``) into ``out``.

    Full search with the tie rule of the executor's path tracking (``sim2d.execution._track_kernel``): the first segment
    that is within ``tol`` of the closest one, so a path that comes back close to itself keeps its progress monotone."""
    for b in range(xy.shape[0]):
        out[b] = 0.0
        n = counts[b]
        if n < 2:
            continue
        s0 = starts[b]
        px = xy[b, 0]
        py = xy[b, 1]
        dmin = np.inf
        for k in range(n - 1):
            ax = points[s0 + k, 0]
            ay = points[s0 + k, 1]
            ex = points[s0 + k + 1, 0] - ax
            ey = points[s0 + k + 1, 1] - ay
            l2 = ex * ex + ey * ey
            t = 0.0
            if l2 > 1e-18:
                t = min(1.0, max(0.0, ((px - ax) * ex + (py - ay) * ey) / l2))
            d = math.hypot(px - ax - t * ex, py - ay - t * ey)
            if d < dmin:
                dmin = d
        cum = 0.0
        for k in range(n - 1):
            ax = points[s0 + k, 0]
            ay = points[s0 + k, 1]
            ex = points[s0 + k + 1, 0] - ax
            ey = points[s0 + k + 1, 1] - ay
            l2 = ex * ex + ey * ey
            t = 0.0
            if l2 > 1e-18:
                t = min(1.0, max(0.0, ((px - ax) * ex + (py - ay) * ey) / l2))
            d = math.hypot(px - ax - t * ex, py - ay - t * ey)
            length = math.sqrt(l2)
            if d <= dmin + tol:
                out[b] = cum + t * length
                break
            cum += length


@nb.njit(cache=True)
def _apply_discovery(offsets, cells, agents, gt_map, global_map, count, free_w, obs_w, rewards, indiv):
    """Credit and commit the cells revealed by ``M`` simultaneous lidar sweeps (CSR ``offsets`` / ``cells``).

    Sweep ``s`` belongs to agent ``agents[s]``. A cell seen by ``c`` sweeps pays ``weight / c`` to each of them (the legacy
    credit rule, ``weight`` = free or obstacle cell reward by ground truth) and is then written into ``global_map``. The
    same share ``1 / c`` is accumulated in ``indiv``. ``count`` is a zeroed int32 scratch grid that is left zeroed.
    Returns ``(new_free, new_obstacles)``.
    """
    m = offsets.shape[0] - 1
    for k in range(cells.shape[0]):
        count[cells[k, 1], cells[k, 0]] += 1
    for s in range(m):
        a = agents[s]
        for k in range(offsets[s], offsets[s + 1]):
            x = cells[k, 0]
            y = cells[k, 1]
            c = np.float64(count[y, x])
            weight = free_w if gt_map[y, x] != -1 else obs_w
            rewards[a] = rewards[a] + np.float32(weight / c)
            indiv[a] = indiv[a] + np.float32(1.0 / c)
    new_free = 0
    new_obstacles = 0
    for k in range(cells.shape[0]):
        x = cells[k, 0]
        y = cells[k, 1]
        if count[y, x] > 0:
            count[y, x] = 0
            if gt_map[y, x] != -1:
                global_map[y, x] = 1
                new_free += 1
            else:
                global_map[y, x] = -1
                new_obstacles += 1
    return new_free, new_obstacles


class _Derived:
    """Everything computed from ``(positions, statuses, overlay, known map)``; valid while those are unchanged."""

    __slots__ = (
        "positions", "status", "global_map", "dyn_version", "overlay", "planning", "ig", "flow", "masks", "comm_state",
        "knn_idx", "knn", "aux", "assigned_relay",
    )


# ==========================================
# Environment Class
# ==========================================

class MultiAgentExplorationEnv(gym.Env):
    metadata = {"render_modes": []}

    UNKNOWN = 0
    GT_FREE = 0
    FREE = 1
    OCCUPIED = -1

    def __init__(
        self,
        num_agents: int = 4,
        map_width: Optional[int] = None,
        map_height: Optional[int] = None,
        map_tiles: Tuple[int, int] = (1, 1),
        map_config: Optional[MapConfig] = None,
        lidar_radius: int = 5,
        lidar_rays: int = 48,
        max_travel_per_decision: int = 5,
        max_episode_steps: int = 120,
        target_coverage: float = 0.95,
        frontier_min_gain: int = 1,
        spawn_mode: str = "random",
        reward_config: Optional[RewardConfig] = None,
        obs_mode: str = "map",
        local_window: int = 33,
        neighbor_obs: str = "all",
        knn_k: int = 8,
        knn_radius: Optional[float] = None,
        aux_obs: bool = False,
        fault_config: Optional[FaultConfig] = None,
        comm_config: Optional[_comm.CommConfig] = None,
        relay_policy: Optional[_relay_policy.RelayAssignmentPolicy] = None,
        execution_mode: str = "grid",
        execution_config: Optional[Any] = None,
        strict_moves: Optional[bool] = None,
        track_scaling_terms: bool = False,
        map_source: Optional[Any] = None,
    ):
        """Arguments are described in docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 2. ``strict_moves`` is not part of that table:

        It selects the cascading move resolver (``resolve_moves(cascade=True)``) for every micro-step. The legacy
        resolver lets an agent enter the cell of a neighbour that was itself refused in the last pass, so two agents can
        end up on one cell (the recording of the legacy env contains one such step); the cascade rejects the whole queue
        instead. ``None`` (default) and ``True`` use the cascade everywhere: two robots can never share a cell, as in
        the physical world. ``False`` keeps the legacy resolver; it exists only to replay the recording of the legacy
        env (``tests/test_env_legacy_equivalence.py``) and results produced before the default changed (2026-10-08;
        until then the default was the legacy resolver on the 50x30 map with map observations and no faults). Even with
        ``False`` the cascade is used while an agent is failed (that also covers ``inject_fault``): a collision breakdown
        shuts an agent down in the middle of a decision, and with the legacy quirk a live agent could already stand on
        that cell and would then plan from an obstacle for the rest of the episode.

        ``execution_mode="kinematic"`` runs ``sim2d.execution.KinematicExecutor`` instead of the move resolver (so
        ``strict_moves`` has no effect there); ``execution_config`` is then an ``ExecutionConfig``, a dict of its fields
        (``limits`` and ``plant`` may be dicts too) or ``None`` for the defaults (A*, ORCA, CBF, PID). With the grid backend
        it is stored as given and not looked at. Two limits of the kinematic backend against the grid one: positions are
        rounded continuous ones, so two robots a barrier radius apart can share a cell (``shared_cells`` in
        ``info["execution"]`` counts them; the cascading move resolver of the grid backend has none), and
        ``RewardConfig.wall_hit_abort`` has no effect (the executor always stops a robot after a wall hit). With
        ``collision_breakdown`` a decision is executed in several calls so that a victim stops at its contact
        (``_run_kinematic``).

        ``track_scaling_terms`` (default ``False``, no effect on ``rewards``/observations either way) makes
        ``step()`` additionally report ``info["scaling_term_sums"]``: the team-wide sum (post team-scaling, after
        the ``failed_at_start`` zeroing) of each term in ``TEAM_SCALING_ELIGIBLE_TERMS`` this step. It exists for
        cross-N invariance checks (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md section 7) where
        ``mean(rewards)`` cannot tell a team total that stayed flat from one that scaled with N.
        """
        super().__init__()
        self.num_agents = validate_num_agents(num_agents)
        self.agent_ids: List[str] = _make_agent_ids(self.num_agents)

        tiles = _check_tiles(map_tiles)
        self.map_tiles = tiles
        self.external_map = None
        if map_source is not None:
            from sim2d.external_maps import ExternalMap, load_external_map

            if tiles != (1, 1) or map_config is not None:
                raise ValueError('map_source cannot be combined with tile transforms or map_config')
            self.external_map = map_source if isinstance(map_source, ExternalMap) else load_external_map(map_source)
            base_h, base_w = self.external_map.gt_map.shape
        else:
            base_h, base_w = tiled_shape(tiles)  # neighbouring tiles share one border wall (sim2d/maps.py)
        if map_width is not None and int(map_width) != base_w:
            raise ValueError(f"map_width={map_width} does not match map_tiles={tiles} (expected {base_w})")
        if map_height is not None and int(map_height) != base_h:
            raise ValueError(f"map_height={map_height} does not match map_tiles={tiles} (expected {base_h})")
        self.map_width = base_w
        self.map_height = base_h

        self.lidar_radius = int(lidar_radius)
        self.lidar_rays = int(lidar_rays)
        self.max_travel_per_decision = int(max_travel_per_decision)
        self.max_episode_steps = int(max_episode_steps)
        self.target_coverage = float(target_coverage)
        self.frontier_min_gain = int(frontier_min_gain)
        self.spawn_mode = spawn_mode
        self.reward_config = reward_config or RewardConfig()

        if obs_mode not in OBS_MODES:
            raise ValueError(f"obs_mode must be one of {OBS_MODES}, got {obs_mode!r}")
        if neighbor_obs not in NEIGHBOR_OBS_MODES:
            raise ValueError(f"neighbor_obs must be one of {NEIGHBOR_OBS_MODES}, got {neighbor_obs!r}")
        if execution_mode not in EXECUTION_MODES:
            raise ValueError(f"execution_mode must be one of {EXECUTION_MODES}, got {execution_mode!r}")
        window = int(local_window)
        if window < 1 or window % 2 == 0:
            raise ValueError(f"local_window must be a positive odd integer, got {local_window!r}")
        if int(knn_k) < 1:
            raise ValueError(f"knn_k must be >= 1, got {knn_k!r}")
        radius = 2.0 * self.lidar_radius if knn_radius is None else float(knn_radius)
        if not radius > 0.0:
            raise ValueError(f"knn_radius must be positive, got {knn_radius!r}")
        if fault_config is not None and not isinstance(fault_config, FaultConfig):
            raise TypeError(f"fault_config must be a FaultConfig or None, got {type(fault_config).__name__}")
        if comm_config is not None and not isinstance(comm_config, _comm.CommConfig):
            raise TypeError(f"comm_config must be a CommConfig or None, got {type(comm_config).__name__}")
        if relay_policy is not None and not isinstance(relay_policy, _relay_policy.RelayAssignmentPolicy):
            raise TypeError(
                f"relay_policy must be None or expose assign(comm_state, positions, statuses, agent_ids), "
                f"got {type(relay_policy).__name__}"
            )
        if strict_moves is not None and not isinstance(strict_moves, (bool, np.bool_)):
            raise ValueError(f"strict_moves must be True, False or None, got {strict_moves!r}")
        self.strict_moves = True if strict_moves is None else bool(strict_moves)    # robots never share a cell
        self.obs_mode = obs_mode
        self.local_window = window
        self.neighbor_obs = neighbor_obs
        self.knn_k = int(knn_k)
        self.knn_radius = radius
        self.aux_obs = bool(aux_obs)
        self.aux_dim = _knn.aux_dim(self.knn_k) if self.aux_obs else 0
        self.track_scaling_terms = bool(track_scaling_terms)
        self.fault_config = fault_config
        self.comm_config = comm_config
        self.relay_policy = relay_policy
        self.execution_mode = execution_mode
        self.execution_config = execution_config

        if obs_mode == "local":
            self.action_width = self.action_height = window
            obs_h = obs_w = window
        else:
            self.action_width, self.action_height = self.map_width, self.map_height
            obs_h, obs_w = self.map_height, self.map_width

        if self.external_map is None:
            self.gt_map = self._build_map(tiles, map_config)
            self._source_map_info: Optional[Dict[str, Any]] = None
        else:
            self.gt_map = self.external_map.gt_map.copy()
            self.map_report = dict(self.external_map.metadata)
            # Identity of the loaded map, attached to every info dict of the episode (``info["source_map"]``), so a
            # result can be traced back to its source building and content hash (sim2d/map_sources.py). The map of an
            # instance never changes, so this is built once; the tile path keeps it None and its info unchanged.
            self._source_map_info = dict(self.map_report)
        self.evaluation_mask = (self.gt_map != self.OCCUPIED if self.external_map is None
                                else self.external_map.evaluation_mask.copy())
        self.global_map = np.zeros((self.map_height, self.map_width), dtype=np.int8)
        self.agent_positions = np.zeros((self.num_agents, 2), dtype=np.int32)
        self.visit_counts = np.zeros((self.num_agents, self.map_height, self.map_width), dtype=np.int16)

        self.action_space = spaces.MultiDiscrete(
            np.tile(np.array([self.action_width, self.action_height], dtype=np.int64), (self.num_agents, 1))
        )
        self.observation_space = spaces.Box(
            low=0.0,
            high=1.0,
            shape=(self.num_agents, 5, obs_h, obs_w),
            dtype=np.float32,
        )

        self._free_space_total = max(1, int(self.evaluation_mask.sum()))
        self._prev_explored_free = 0
        self.step_count = 0
        self._last_info: Dict[str, object] = {}

        # planning overlay of failed agents; versions let a path cache notice a change
        self.dyn_occupied = np.zeros((self.map_height, self.map_width), dtype=np.bool_)
        self.dyn_version = 0
        self.map_version = 0

        self._faults: Optional[FaultInjector] = None
        self._feature_rng: Optional[np.random.Generator] = None  # source of the per-episode fault generators
        if fault_config is not None and fault_config.enabled:
            self._faults = FaultInjector(fault_config, self.num_agents, np.random.default_rng(0))
        self._zero_status = np.zeros(self.num_agents, dtype=np.int8)
        self._pending_events: List[FaultEvent] = []
        self._step_events: List[dict] = []
        self._shutdown_pen = np.zeros(self.num_agents, dtype=np.float32)

        # kinematic backend: the executor owns the continuous robot state; ``_plan_version`` is the ``grid_version`` handed to
        # its planner cache and moves whenever the known map or the overlay differs from the previous derived state
        self._executor = None
        self._plan_version = 0
        if execution_mode == "kinematic":
            from sim2d.execution import KinematicExecutor

            self.execution_config = _as_execution_config(execution_config)
            self._executor = KinematicExecutor(self.execution_config, self.num_agents, self.gt_map)

        self._derived: Optional[_Derived] = None
        self._ig_map: Optional[np.ndarray] = None
        self._ig_src = np.zeros_like(self.global_map)
        self._ig_rays = max(16, self.lidar_rays // 2)
        self._discovery_scratch = np.zeros((self.map_height, self.map_width), dtype=np.int32)
        self._obs_pool: List[np.ndarray] = []

        # Optional stage timer. ``None`` (default) costs one attribute test per hook; a dict accumulates the seconds spent in
        # each pipeline stage ("masks", "paths", ...; "a/b" is a part of "a") until ``clear_stage_times()``.
        self.profile: Optional[Dict[str, float]] = None

    # ------------------------------------------------------------------ construction helpers
    def _count_evaluation_free(self) -> int:
        if self.external_map is None:
            return int(np.count_nonzero(self.global_map == self.FREE))
        return int(np.count_nonzero((self.global_map == self.FREE) & self.evaluation_mask))

    def _build_map(self, tiles: Tuple[int, int], map_config: Optional[MapConfig]) -> np.ndarray:
        if tiles == (1, 1):
            self.map_report: Dict[str, Any] = {"tiles": (1, 1), "shape": (BASE_HEIGHT, BASE_WIDTH), "base": True}
            return build_base_tile()
        cfg = map_config if map_config is not None else MapConfig()
        result = build_map(tiles=tiles, config=cfg, seed=0)  # MapConfig.seed, when set, overrides the 0
        self.map_report = result.report
        rep = result.report
        logger.info(
            "map %dx%d tiles=%s seed=%s doors/seam min=%s max=%s components %s->%s carved cells=%s",
            rep["shape"][1], rep["shape"][0], rep["tiles"], rep["seed"], rep["min_doors_per_seam"],
            rep["max_doors_per_seam"], rep["components_before_repair"], rep["components_after_repair"],
            rep["carved_cells"],
        )
        return np.array(result.gt_map, dtype=np.int8)

    def _fork_fault_rng(self, reseed: bool) -> np.random.Generator:
        """Generator of one episode's random faults, derived without drawing from ``np_random``.

        A seeded reset starts a new feature stream from a copy of the freshly seeded ``np_random`` state, so an episode is
        a function of its seed. Unseeded resets go on with that stream (a spawn mode that draws nothing, like
        ``"clustered"``, must not replay the same faults every episode).
        """
        if reseed or self._feature_rng is None:
            probe = np.random.Generator(copy.deepcopy(self.np_random.bit_generator))
            self._feature_rng = np.random.default_rng(int(probe.integers(0, 2**63 - 1)))
        return np.random.default_rng(int(self._feature_rng.integers(0, 2**31 - 1)))

    @property
    def stage_times(self) -> Dict[str, float]:
        """Seconds per pipeline stage collected in ``profile`` (an empty dict while profiling is off)."""
        return self.profile if self.profile is not None else {}

    def clear_stage_times(self) -> None:
        if self.profile is not None:
            self.profile.clear()

    def _t0(self) -> float:
        """Start time of a stage; 0.0 without a clock read while profiling is off."""
        return time.perf_counter() if self.profile is not None else 0.0

    def _tick(self, name: str, t0: float) -> float:
        """Add the time since ``t0`` to stage ``name`` and return the new start time (a no-op while profiling is off)."""
        prof = self.profile
        if prof is None:
            return 0.0
        now = time.perf_counter()
        prof[name] = prof.get(name, 0.0) + (now - t0)
        return now

    # ------------------------------------------------------------------ gym API
    def reset(self, seed: Optional[int] = None, options: Optional[dict] = None):
        super().reset(seed=seed)
        self.global_map.fill(self.UNKNOWN)
        self.visit_counts.fill(0)
        self.step_count = 0
        # features that need randomness own a generator; it is forked from np_random without advancing it, so the spawn
        # stream (and with it every later unseeded reset) is the one of the legacy env whatever is switched on
        fault_rng = None
        if self._faults is not None and self._faults.config.enabled:
            fault_rng = self._fork_fault_rng(reseed=seed is not None)
        self._spawn_agents()

        if self._faults is not None:
            self._faults.reset()
            if fault_rng is not None:
                self._faults.rng = fault_rng
        self._pending_events = []
        self._step_events = []
        self._shutdown_pen = np.zeros(self.num_agents, dtype=np.float32)
        self._sync_overlay()
        if self._executor is not None:
            self._executor.reset(self.agent_positions)

        # the initial sweeps all read the same (empty) map, so their union does not depend on the order
        _, cells = _kernels.batch_lidar_new_cells(
            self.agent_positions, self.global_map, self.gt_map, self.lidar_radius, self.lidar_rays
        )
        if cells.shape[0]:
            free = self.gt_map[cells[:, 1], cells[:, 0]] != self.OCCUPIED
            self.global_map[cells[:, 1], cells[:, 0]] = np.where(free, self.FREE, self.OCCUPIED)
        self.map_version += 1
        rows = np.arange(self.num_agents)
        self.visit_counts[rows, self.agent_positions[:, 1], self.agent_positions[:, 0]] += 1

        self._prev_explored_free = int(np.count_nonzero(self.global_map == self.FREE))
        self._derived = None
        info = self._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
        self._last_info = info
        return self._get_obs(), info

    def step(self, actions: Sequence[Action]):
        n = self.num_agents
        if len(actions) != n:
            raise ValueError(f"Expected {n} actions, got {len(actions)}")

        cfg = self.reward_config
        if cfg.team_scaling_mode == "none":
            _team_scale = 1.0
        elif cfg.team_scaling_mode == "inv_n":
            _team_scale = 1.0 / n
        else:  # "inv_sqrt_n" (the only remaining option; RewardConfig.__post_init__ rejects anything else)
            _team_scale = 1.0 / math.sqrt(n)

        def _team_scaled(coef: float, term: str) -> float:
            """``coef``, shrunk by the team-scaling factor when ``term`` opted in (docs/large_scale/SPEC_REWARD_AGENT_COUNT_SCALING.md)."""
            return coef * _team_scale if term in cfg.team_scaling_terms else coef

        track_terms = self.track_scaling_terms
        term_deltas: Dict[str, np.ndarray] = (
            {term: np.zeros(n, dtype=np.float64) for term in TEAM_SCALING_ELIGIBLE_TERMS} if track_terms else {}
        )

        t0 = self._t0()
        step_index = self.step_count  # the fault schedule counts steps already taken, so entry 0 hits the first step
        self.step_count += 1
        self._step_events = []
        self._shutdown_pen = np.zeros(n, dtype=np.float32)
        pending, self._pending_events = self._pending_events, []
        self._register_events(pending)
        self._register_events(self._start_of_step_faults(step_index))
        active = self._status_array() == _ACTIVE
        failed_at_start = ~active
        t0 = self._tick("faults", t0)

        d = self._ensure_derived()
        masks = d.masks
        t0 = self._tick("masks", t0)

        relay_mask = None
        if cfg.relay_bonus_coef != 0.0 or cfg.relay_exploration_scale != 1.0:
            assigned = d.assigned_relay if d.assigned_relay is not None else np.zeros(n, dtype=np.bool_)
            relay_mask = _relay_policy.resolve_agent_roles(
                self._status_array(), assigned
            ) == _relay_policy.AgentRole.RELAY

        rewards = np.full(n, cfg.step_penalty, dtype=np.float32)
        goal_xy, mask_flat, decoded = self._decode_actions(actions)
        cand = np.flatnonzero(decoded & active)
        valid = np.zeros(n, dtype=bool)
        if cand.size:
            valid[cand[masks[cand, mask_flat[cand]]]] = True
        invalid = active & ~valid
        invalid_goals = int(invalid.sum())
        rewards[invalid] += cfg.invalid_goal_penalty

        paths, path_len = self._plan_decision(valid, goal_xy, d)
        moving_path = path_len > 1
        stuck = valid & ~moving_path
        rewards[stuck] += cfg.no_progress_penalty
        if moving_path.any():
            gain = d.ig[goal_xy[moving_path, 1], goal_xy[moving_path, 0]].astype(np.float64)
            frontier_coef = _team_scaled(cfg.frontier_utility_coef, "frontier_utility_coef")
            frontier_reward = (frontier_coef * np.minimum(gain, 40.0)).astype(np.float32)
            if relay_mask is not None and cfg.relay_exploration_scale != 1.0:
                frontier_reward[relay_mask[moving_path]] *= cfg.relay_exploration_scale
            rewards[moving_path] += frontier_reward
            if track_terms:
                term_deltas["frontier_utility_coef"][moving_path] += frontier_reward.astype(np.float64)
            rewards[moving_path] += (cfg.path_length_coef * (path_len[moving_path] - 1).astype(np.float64)).astype(
                np.float32
            )
        t0 = self._tick("paths", t0)

        out = self._execute_decision(paths, path_len, rewards)
        t0 = self._t0()

        status = self._status_array()
        active_end = status == _ACTIVE
        pos = self.agent_positions
        if cfg.progress_coef != 0.0:
            progress_coef = _team_scaled(cfg.progress_coef, "progress_coef")
            progress_reward = (progress_coef * out.path_progress.astype(np.float64)).astype(np.float32)
            rewards += progress_reward
            if track_terms:
                term_deltas["progress_coef"] += progress_reward.astype(np.float64)
        if cfg.individual_discovery_coef != 0.0:
            discovery_reward = (cfg.individual_discovery_coef * out.discovery_share.astype(np.float64)).astype(np.float32)
            if relay_mask is not None and cfg.relay_exploration_scale != 1.0:
                discovery_reward[relay_mask] *= cfg.relay_exploration_scale
            rewards += discovery_reward
        if cfg.relay_bonus_coef != 0.0 and relay_mask is not None:
            rewards[relay_mask] += cfg.relay_bonus_coef

        rewards += _kernels.pairwise_proximity_penalty(
            pos, active_end, 2.0, 4.0, cfg.proximity_penalty_close, cfg.proximity_penalty_near
        )
        if cfg.social_margin_bonus != 0.0:
            social_margin_bonus = _team_scaled(cfg.social_margin_bonus, "social_margin_bonus")
            margin_reward = _kernels.social_margin_bonus(
                pos, active_end, cfg.social_sense_dist, cfg.social_margin_dist, social_margin_bonus
            )
            rewards += margin_reward
            if track_terms:
                term_deltas["social_margin_bonus"] += margin_reward.astype(np.float64)

        rows = np.arange(n)
        revisit = self.visit_counts[rows, pos[:, 1], pos[:, 0]].astype(np.int64)
        seen = revisit > 0
        if seen.any():
            rewards[seen] += (cfg.revisit_penalty * np.minimum(revisit[seen], 6).astype(np.float64)).astype(np.float32)
        self.visit_counts[rows, pos[:, 1], pos[:, 0]] += 1
        rewards[out.moved_counts == 0] += cfg.no_progress_penalty

        explored_free = int(np.count_nonzero(self.global_map == self.FREE))
        delta_free = max(0, explored_free - self._prev_explored_free)
        if delta_free > 0:
            rewards += cfg.team_delta_free_coef * float(delta_free) / float(n)
        self._prev_explored_free = explored_free

        coverage = self._count_evaluation_free() / float(self._free_space_total)
        terminated = bool(coverage >= self.target_coverage)
        fleet_lost = not bool(active_end.any())
        truncated = bool(self.step_count >= self.max_episode_steps) or fleet_lost
        if terminated:
            success_bonus = _team_scaled(cfg.success_bonus, "success_bonus")
            rewards += success_bonus
            if track_terms:
                term_deltas["success_bonus"] += success_bonus

        rewards[failed_at_start] = 0.0  # an agent that was down for the whole decision earns nothing
        if track_terms:
            for arr in term_deltas.values():
                arr[failed_at_start] = 0.0  # matches the zeroing above -- a term an agent never actually collected
        rewards += self._shutdown_pen
        t0 = self._tick("reward", t0)

        info = self._build_info(
            invalid_goals=invalid_goals,
            collisions=out.collisions,
            new_free=out.new_free,
            new_obstacles=out.new_obstacles,
            collision_counts=out.collision_counts,
            execution=out.execution,
            scaling_term_sums=(
                {term: float(arr.sum()) for term, arr in term_deltas.items()} if track_terms else None
            ),
        )
        self._last_info = info
        obs = self._get_obs()
        return obs, rewards.astype(np.float32), terminated, truncated, info

    # ------------------------------------------------------------------ planning and execution backends
    def _plan_decision(self, valid: np.ndarray, goal_xy: np.ndarray, d: _Derived) -> Tuple[Any, np.ndarray]:
        """Paths of the agents in ``valid`` to their goals on the planning map -> ``(paths, path_len)``.

        ``paths`` is what ``_execute_decision`` of the same backend expects: ``int32[N, L, 2]`` cells for the grid backend
        (batch A*), a ``list`` of ``planners.types.Path`` for the kinematic one (its global planner). ``path_len`` is
        ``int32[N]``, the number of cells of the path including the start: 0 for an agent without a path (not in
        ``valid``, or its goal is unreachable), 1 when the goal is the agent's own cell.
        """
        n = self.num_agents
        path_len = np.zeros(n, dtype=np.int32)
        if self._executor is not None:
            self._sync_executor()
            # invalid agents get their own cell as a dummy goal; ``active_mask`` keeps them out of the planner
            goals = np.where(valid[:, None], goal_xy, self.agent_positions).astype(np.int64)
            paths = self._executor.plan(goals, d.planning, self._plan_version, active_mask=valid)
            v_idx = np.flatnonzero(valid)
            if v_idx.size:
                path_len[v_idx] = _path_cells_many([paths[i] for i in v_idx])
            return paths, path_len
        paths = np.full((n, 1, 2), -1, dtype=np.int32)
        v_idx = np.flatnonzero(valid)
        if v_idx.size:
            found, lengths = _fields.batch_astar(self.agent_positions[v_idx], goal_xy[v_idx], d.planning)
            if found.shape[1] > 0:
                paths = np.full((n, found.shape[1], 2), -1, dtype=np.int32)
                paths[v_idx] = found
            path_len[v_idx] = lengths
        return paths, path_len

    def _sync_executor(self) -> None:
        """Re-place the robots of the executor when ``agent_positions`` was edited from outside (scene set-up code).

        Inside an episode the two agree after every decision, so this is a comparison and nothing else."""
        ex = self._executor
        if ex is not None and not np.array_equal(ex.cell_positions, self.agent_positions):
            ex.reset(self.agent_positions)

    def _execute_decision(self, paths: Any, path_len: np.ndarray, rewards: np.ndarray) -> DecisionOutcome:
        """Turn the chosen paths into motion: the single backend hook of ``step`` (grid or kinematic, see below).

        Inputs
          ``paths``     grid backend: ``int32[N, L, 2]``, ``paths[i, :path_len[i]]`` is the planned path of agent ``i`` as
                        ``(x, y)`` cells (start first), padded with -1. Kinematic backend: a list of ``N``
                        ``planners.types.Path`` (failed or empty for agents without a path). Either way it was planned on
                        the planning map (overlay included).
          ``path_len``  ``int32[N]``; 0 or 1 means the agent has nothing to follow and stays where it is. Agents that
                        are not ACTIVE or whose goal was invalid also have 0.
          ``rewards``   ``float32[N]``, modified in place: ``travel_cost`` for every accepted move, the collision
                        penalties (``collision_wall_penalty`` for wall and dynamic-obstacle hits, ``collision_agent_penalty``
                        for agent-agent collisions, paid by both parties, each falling back to ``collision_penalty`` when
                        zero) and the lidar credits (``free_cell_reward`` / ``obstacle_cell_reward`` split evenly between
                        the agents that reveal a cell in the same micro-step).

        Returns a ``DecisionOutcome``: ``moved_counts`` (micro-steps in which the agent changed cell), ``path_progress``
        (cells advanced along its path, the base of ``progress_coef``), ``discovery_share`` (newly discovered cells, each
        counted ``1 / len(contributors)``, the base of ``individual_discovery_coef``), the legacy ``collisions`` counter
        (refused proposals), ``new_free`` / ``new_obstacles`` and ``collision_counts`` (``wall`` / ``agent`` /
        ``dynamic``).

        Duties of any backend
          - run ``max_travel_per_decision`` micro-steps and update ``self.agent_positions`` (int32 cells) and
            ``self.global_map`` (revealed cells become FREE / OCCUPIED, ``self.map_version`` increases);
          - failed agents (``self._status_array() != ACTIVE``) never move; SHUTDOWN agents sense nothing and
            ACTUATOR_FAILED agents run their lidar once per decision; otherwise only agents whose cell changed sweep
            (use ``_sense`` for the sweep, credit and map update);
          - report every refused move with its ``resolve_moves`` reason code (1 wall, 2 to 4 agent, 5 dynamic obstacle)
            and partner through ``_account_collisions``, so that the penalties, the path aborts and the collision
            breakdown (which shuts agents down through ``_register_events``) stay in one place. The move resolver must
            use the cascade while an agent is failed or ``self.strict_moves`` is set.
        A wall hit cancels that agent's remaining path when ``reward_config.wall_hit_abort`` is set, a dynamic obstacle
        hit always does (both are done by ``_account_collisions``). The decision-level rewards (invalid goal, path
        length, frontier utility) and everything after the motion (proximity, revisit, team, success) are added by
        ``step``; they are not the backend's business.

        The kinematic backend (``_execute_kinematic``) meets the same duties with its own event source: wall hits and robot
        contacts come from the executor instead of the move resolver (see there for how they map onto the penalties).
        """
        if self._executor is not None:
            return self._execute_kinematic(paths, path_len, rewards)
        return self._execute_grid(paths, path_len, rewards)

    def _execute_grid(self, paths: np.ndarray, path_len: np.ndarray, rewards: np.ndarray) -> DecisionOutcome:
        """Grid backend of ``_execute_decision``.

        Legacy quirk kept on purpose: micro-step ``m`` proposes ``path[min(m + 1, len - 1)]`` whatever happened before,
        so an agent that was blocked catches up by jumping ahead along its path.
        """
        n = self.num_agents
        cfg = self.reward_config
        rows = np.arange(n)
        moved_counts = np.zeros(n, dtype=np.int32)
        path_idx = np.zeros(n, dtype=np.int32)
        aborted = np.zeros(n, dtype=bool)
        discovery_share = np.zeros(n, dtype=np.float32)
        outcome = DecisionOutcome(moved_counts, path_idx, discovery_share)
        has_path = path_len > 1
        last = np.maximum(path_len - 1, 0)

        for micro in range(self.max_travel_per_decision):
            t0 = self._t0()
            cur = self.agent_positions.copy()
            idx = np.minimum(micro + 1, last)
            status = self._status_array()
            immobile = ~self._capability_mask("can_move", status == _ACTIVE)
            follow = has_path & ~aborted & ~immobile
            prop = cur.copy()
            if follow.any():
                prop[follow] = paths[rows[follow], idx[follow]]
            accepted, reason, partner = _kernels.resolve_moves(
                cur, prop, self.gt_map, immobile, self.dyn_occupied, bool(self.strict_moves or immobile.any())
            )
            moving = (prop != cur).any(axis=1)
            rejected = moving & ~accepted
            moved = moving & accepted

            outcome.collisions += int(rejected.sum())
            self._account_collisions(cur, prop, rejected, reason, partner, rewards, aborted, outcome)
            self.agent_positions[moved] = prop[moved]
            rewards[moved] += cfg.travel_cost
            moved_counts[moved] += 1
            path_idx[moved] = idx[moved]
            t0 = self._tick("moves", t0)

            status = self._status_array()  # collision breakdown may have shut agents down
            senses = self._capability_mask("can_sense", status != _SHUTDOWN)
            sensing = moved & senses
            if micro == 0:
                # a robot that cannot move sweeps once per decision from where it stands (by status: exactly the
                # ACTUATOR_FAILED ones, since ~(status == ACTIVE) & (status != SHUTDOWN) is that set). That is still a
                # sweep, so it needs can_sense as well, and an override that takes can_sense away stops it.
                sensing |= ~self._capability_mask("can_move", status == _ACTIVE) & senses
            sweepers = np.flatnonzero(sensing)
            if sweepers.size:
                new_free, new_obs = self._sense(sweepers, rewards, discovery_share)
                outcome.new_free += new_free
                outcome.new_obstacles += new_obs
            t0 = self._tick("lidar", t0)
        return outcome

    def _execute_kinematic(self, paths: Sequence[Any], path_len: np.ndarray, rewards: np.ndarray) -> DecisionOutcome:
        """Kinematic backend of ``_execute_decision``: ``max_travel_per_decision`` micro-steps of the ``KinematicExecutor``.

        The executor integrates on continuous positions, so its events are turned into the bookkeeping of the grid backend
        (``_run_kinematic`` runs the decision and applies the collision breakdown while it goes on):
          - positions: the rounded cells at the end (``cell_positions``); failed agents are frozen by the executor (it gets
            the status vector);
          - travel cost: ``travel_cost`` per micro-step in which an agent's cell changed (``moved_cells``);
          - wall hit: ``collision_wall_penalty`` (``collision_penalty`` when that is 0). The executor keeps a robot that hit
            a wall stopped for the rest of the decision whatever ``wall_hit_abort`` says (the grid backend without the
            flag lets it catch up along its path), so the flag changes nothing here;
          - robot contact: every *new* contact pair (a pair that already overlapped at the start is a resting contact and
            is not charged) costs both members ``collision_agent_penalty`` (``collision_penalty`` when that is 0), once per
            decision. Its strongest impact and the own speeds go to the collision breakdown
            (``FaultInjector.on_collisions``). A victim stops where the contact left it and stands as a wreck there for the
            rest of the decision, like in the grid backend: it drives through nobody, so it causes no further contacts, and
            it senses only before the micro-step of its contact;
          - lidar: the cell of every micro-step in ``cell_trace`` is swept by the agents that changed cell (none for
            SHUTDOWN); an ACTUATOR_FAILED agent sweeps once, at the first micro-step, from its fixed cell. The credit rule
            is the grid backend's (``_sense``);
          - progress: ``path_progress`` is the arc length the executor advanced along the path, in whole cells (for a
            decision split into several calls, ``_path_arc`` of the start and the end position).
        ``outcome.collisions`` is the number of wall hits plus new contact pairs, ``collision_counts["dynamic"]`` stays 0
        (a wreck is a robot with ``is_static`` for the executor, so hitting one is a contact).
        """
        n = self.num_agents
        cfg = self.reward_config
        ex = self._executor
        steps = self.max_travel_per_decision
        self._sync_executor()

        t0 = self._t0()
        status0 = np.array(self._status_array(), copy=True)
        start_cells = self.agent_positions.copy()
        start_xy = ex.positions
        kin = self._run_kinematic(paths)
        t0 = self._tick("moves", t0)

        discovery_share = np.zeros(n, dtype=np.float32)
        outcome = DecisionOutcome(kin.moved_cells, kin.path_progress, discovery_share)
        counts = outcome.collision_counts
        rewards += (cfg.travel_cost * outcome.moved_counts.astype(np.float64)).astype(np.float32)

        wall = kin.wall_hit
        if wall.any():
            rewards[wall] += cfg.collision_wall_penalty or cfg.collision_penalty
            counts["wall"] = int(wall.sum())
            if self._wear_enabled():
                self._accumulate_wear(np.flatnonzero(wall), self._faults.config.wear_per_wall_hit, "wall")
        pairs = kin.pairs
        if len(pairs):
            self._charge_pairs(pairs, cfg.collision_agent_penalty or cfg.collision_penalty, rewards)
            counts["agent"] = int(len(pairs))
            if self._wear_enabled():
                # np.unique so a robot in two pairs this decision (e.g. sandwiched between two others) is charged
                # once, matching the grid backend's union1d dedup below and the "one hit = one increment" contract
                self._accumulate_wear(np.unique(pairs.reshape(-1)), self._faults.config.wear_per_agent_hit, "agent")
        outcome.collisions = counts["wall"] + counts["agent"]

        prev = start_cells
        for t in range(steps):
            cells = kin.cell_trace[t]
            sensing = (cells != prev).any(axis=1) & (status0 != _SHUTDOWN)
            if t == 0:
                sensing |= status0 == _ACTUATOR_FAILED
            sensing &= t < kin.cutoff
            prev = cells
            sweepers = np.flatnonzero(sensing)
            if sweepers.size:
                new_free, new_obs = self._sense(sweepers, rewards, discovery_share, positions=cells)
                outcome.new_free += new_free
                outcome.new_obstacles += new_obs
        self._tick("lidar", t0)

        live = status0 == _ACTIVE
        cell_ids = self.agent_positions[:, 1].astype(np.int64) * self.map_width + self.agent_positions[:, 0]
        stats: Dict[str, Any] = {
            "backend": "kinematic",
            "wall_hits": int(wall.sum()),
            "agent_hits": int(len(pairs)),
            # agents whose rounded cell is also the cell of a lower-indexed one: two robots at least a barrier radius apart
            # can still round to the same cell (opposite corners of it), which the grid backend never has
            "shared_cells": int(n - np.unique(cell_ids).size),
            "safety_feasible_fraction": 1.0,
            "safety_modified_fraction": 0.0,
            "mean_speed": 0.0,  # cells per second, net displacement over the decision
        }
        if live.any():
            stats["safety_feasible_fraction"] = float(kin.feasible[live].mean())
            stats["safety_modified_fraction"] = float(kin.modified[live].mean())
            if steps > 0:
                moved_xy = np.linalg.norm(kin.positions[live] - start_xy[live], axis=1)
                stats["mean_speed"] = float(moved_xy.mean() / (steps * ex.dt))
        outcome.execution = stats
        return outcome

    def _run_kinematic(self, paths: Sequence[Any]) -> _KinRun:
        """Run one decision on the executor -> ``_KinRun``; sets ``agent_positions`` and applies the collision breakdown.

        Without collision breakdown the decision is a single ``run`` call. With it, a robot that a contact shuts down must
        stand still from that micro-step on (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 6), but the executor cannot stop a robot in the middle of a
        call, so the decision is cut into calls between which the status vector is refreshed. A call of ``L`` micro-steps
        is only made when no two robots can touch within them (``_contact_free_steps``), so a contact, and with it a
        breakdown, only ever ends a call of one micro-step: the victim is frozen from the next call on, exactly where the
        contact left it, and does not carry on through the robots it hit. Robots that hit a wall are frozen for the rest of
        the decision the same way the executor does it inside one call (they are passed as SHUTDOWN, which for the executor
        means zero twist and a static neighbour, nothing else).

        What a split call changes against a single one is small: the path tracking starts with a full search again, and
        ``path_progress`` comes from ``_path_arc`` instead of the executor (its per-call values are rounded to whole cells,
        and summing them loses the slow progress of a crowd: 33 % of the total in a measured 10-robot crowd). A pair is
        charged once per decision, when it first touches; its impact is the largest of the decision, and it goes to the
        breakdown as soon as that reaches the threshold, with the speeds of that call.
        """
        n = self.num_agents
        ex = self._executor
        start_xy = ex.positions
        steps = self.max_travel_per_decision
        breakdown = self._breakdown_enabled()
        threshold = np.float32(self._faults.config.impact_threshold) if breakdown else np.float32(np.inf)

        traces: List[np.ndarray] = []
        moved = np.zeros(n, dtype=np.int32)
        progress = np.zeros(n, dtype=np.int32)
        wall_hit = np.zeros(n, dtype=bool)
        feasible = np.zeros(n)
        modified = np.zeros(n)
        weight = np.zeros(n)                       # micro-steps in which an agent could move, the weight of the two above
        cutoff = np.full(n, steps, dtype=np.int64)
        resting: set = set()                       # pairs that already overlapped when the decision began
        strongest: Dict[Tuple[int, int], Tuple[np.float32, int]] = {}   # new pair -> (largest impact, micro-step of it)
        broken: set = set()                        # pairs already handed to the collision breakdown
        done = 0
        while True:
            run_status = np.where(wall_hit, _SHUTDOWN, self._status_array()).astype(np.int8)
            length = steps - done
            if breakdown and length > 1:
                length = self._contact_free_steps(run_status, length)
            res = ex.run(paths, length, run_status)
            self.agent_positions[:] = res.cell_positions   # before the fault events below: the overlay reads these cells
            traces.append(res.cell_trace)
            moved += res.moved_cells
            progress += res.path_progress
            wall_hit |= res.wall_hit
            can_move = (run_status != _SHUTDOWN) & (run_status != _ACTUATOR_FAILED)
            weight += length * can_move
            feasible += length * can_move * res.safety_feasible_frac
            modified += length * can_move * res.safety_modified_frac

            hits = res.agent_hits
            for p in range(len(hits.pairs)):
                key = (int(hits.pairs[p, 0]), int(hits.pairs[p, 1]))
                if key in resting:
                    continue
                if done == 0 and not hits.pair_new[p]:
                    resting.add(key)
                    continue
                old = strongest.get(key)
                if old is None or hits.impact[p] > old[0]:
                    strongest[key] = (hits.impact[p], done + int(hits.pair_step[p]))
            if breakdown:
                crossing = [k for k, (impact, _) in strongest.items() if impact >= threshold and k not in broken]
                if crossing:
                    broken.update(crossing)
                    was_down = self._status_array() == _SHUTDOWN
                    impacts = np.array([strongest[k][0] for k in crossing], dtype=np.float32)
                    self._collision_breakdown(np.array(crossing, dtype=np.int64), impacts, hits.speeds)
                    for i in np.flatnonzero((self._status_array() == _SHUTDOWN) & ~was_down):
                        cutoff[i] = min((strongest[k][1] for k in crossing if i in k), default=done)
            done += length
            if done >= steps:
                break

        if len(traces) > 1 and self.reward_config.progress_coef != 0.0:   # nothing else reads ``path_progress``
            tol = ex.config.path_tol
            arc = _path_arc(paths, res.positions, tol) - _path_arc(paths, start_xy, tol)
            progress = np.rint(np.maximum(arc, 0.0)).astype(np.int32)
        with np.errstate(invalid="ignore", divide="ignore"):
            feasible = np.where(weight > 0, feasible / np.maximum(weight, 1.0), 1.0).astype(np.float32)
            modified = np.where(weight > 0, modified / np.maximum(weight, 1.0), 0.0).astype(np.float32)
        return _KinRun(
            cell_trace=traces[0] if len(traces) == 1 else np.concatenate(traces), cell_positions=res.cell_positions,
            positions=res.positions, moved_cells=moved, path_progress=progress, wall_hit=wall_hit,
            pairs=np.array(sorted(strongest), dtype=np.int64).reshape(-1, 2), feasible=feasible, modified=modified,
            cutoff=cutoff,
        )

    def _contact_free_steps(self, run_status: np.ndarray, limit: int) -> int:
        """Largest number of micro-steps (at least 1, at most ``limit``) in which no two robots can touch.

        A robot moves at most ``v_max * dt`` per micro-step (the plant clips the twist), so a pair with at least one mover
        closes in by at most twice that, and two robots that are more than ``L`` such steps plus the contact distance
        ``2 * radius`` apart cannot touch in ``L`` micro-steps. 1 means "a contact is possible", the call is then run alone
        so that its consequences can be applied before the next micro-step."""
        movable = (run_status != _SHUTDOWN) & (run_status != _ACTUATOR_FAILED)
        if self.num_agents < 2 or not movable.any():
            return limit
        ex = self._executor
        xy = ex.positions
        d2 = np.square(xy[:, None, :] - xy[None, :, :]).sum(axis=2)
        d2[~(movable[:, None] | movable[None, :])] = np.inf
        np.fill_diagonal(d2, np.inf)
        gap = float(np.sqrt(d2.min())) - 2.0 * float(ex.limits.radius)
        closing = 2.0 * float(ex.limits.v_max) * ex.dt
        return int(min(limit, max(1.0, np.floor(gap / closing))))

    def _account_collisions(
        self,
        cur: np.ndarray,
        prop: np.ndarray,
        rejected: np.ndarray,
        reason: np.ndarray,
        partner: np.ndarray,
        rewards: np.ndarray,
        aborted: np.ndarray,
        outcome: DecisionOutcome,
    ) -> None:
        """Penalties, path aborts and collision breakdown of one micro-step of rejected moves.

        ``cur`` / ``prop`` are the cells before the micro-step and the attempted ones (``int[N, 2]``); ``rejected`` marks
        agents that tried to move and were refused; ``reason`` / ``partner`` are the ``resolve_moves`` codes (1 wall, 2
        contested, 3 swap, 4 blocked, 5 dynamic obstacle; partner -1 when there is none). The attempted displacement
        ``prop - cur`` is the impact velocity in cells per micro-step. The kinematic backend has contacts with their own
        impact speeds, so it feeds ``_charge_pairs`` and ``_collision_breakdown``, which this method shares.
        """
        if not rejected.any():
            return
        cfg = self.reward_config
        obstacle = rejected & ((reason == 1) | (reason == 5))
        agent = rejected & (reason >= 2) & (reason <= 4)
        outcome.collision_counts["wall"] += int((rejected & (reason == 1)).sum())
        outcome.collision_counts["dynamic"] += int((rejected & (reason == 5)).sum())
        outcome.collision_counts["agent"] += int(agent.sum())

        if obstacle.any():
            rewards[obstacle] += cfg.collision_wall_penalty or cfg.collision_penalty
            # a wreck (reason 5) never exists in the legacy configuration, so its path is always cancelled: catching up
            # by jumping past a dynamic obstacle would walk through it
            aborted |= rejected & (reason == 5)
            if cfg.wall_hit_abort:
                aborted |= rejected & (reason == 1)
            if self._wear_enabled():
                # true walls only (reason 1) count as wall wear; a wreck (reason 5, a dead robot standing as a static
                # obstacle) is not a wall, so its mover is wear-charged as an agent contact instead, just below --
                # matching the kinematic backend, where running into a frozen wreck is just another entry in `pairs`
                self._accumulate_wear(np.flatnonzero(rejected & (reason == 1)), self._faults.config.wear_per_wall_hit, "wall")
                wreck_movers = np.flatnonzero(rejected & (reason == 5))
                if wreck_movers.size:
                    self._accumulate_wear(wreck_movers, self._faults.config.wear_per_agent_hit, "agent")
        if not agent.any():
            return

        who = np.flatnonzero(agent)
        other = partner[who].astype(np.int64)
        known = other >= 0
        if cfg.collision_agent_penalty != 0.0:
            # both parties pay once per colliding pair, however many of them were refused
            self._charge_pairs(self._unique_pairs(who[known], other[known]), cfg.collision_agent_penalty, rewards)
            unpaired = who[~known]
            rewards[unpaired] += cfg.collision_agent_penalty
        else:
            rewards[who] += cfg.collision_penalty

        if self._wear_enabled():
            # every agent that was part of a rejected agent-agent move this micro-step, plus its known partner
            touched = who if not known.any() else np.union1d(who, other[known])
            self._accumulate_wear(touched, self._faults.config.wear_per_agent_hit, "agent")

        if self._breakdown_enabled() and known.any():
            pairs = self._unique_pairs(who[known], other[known])
            disp = (prop - cur).astype(np.float64)
            impacts = np.linalg.norm(disp[pairs[:, 0]] - disp[pairs[:, 1]], axis=1).astype(np.float32)
            speeds = np.linalg.norm(disp, axis=1).astype(np.float32)
            self._collision_breakdown(pairs, impacts, speeds)

    def _charge_pairs(self, pairs: np.ndarray, penalty: float, rewards: np.ndarray) -> None:
        """Both members of every pair in ``pairs`` (``int[P, 2]``, each pair once) pay ``penalty``."""
        if len(pairs):
            paid = np.bincount(np.asarray(pairs).reshape(-1), minlength=self.num_agents)
            rewards += (paid * penalty).astype(np.float32)

    def _breakdown_enabled(self) -> bool:
        faults = self._faults
        return faults is not None and faults.config.enabled and faults.config.collision_breakdown

    def _wear_enabled(self) -> bool:
        faults = self._faults
        return faults is not None and faults.config.enabled and faults.config.wear_enabled

    def _accumulate_wear(self, agent_indices: np.ndarray, per_hit: float, cause: str) -> None:
        """Credit ``per_hit`` to every agent in ``agent_indices`` (repeats counted once each) toward the hidden wear
        tally (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 6, ``sim2d.faults.FaultInjector.accumulate_wear``). A
        no-op unless wear is enabled; never touches ``rewards`` or ``info`` -- the tally itself is never observed by
        the policy, only its eventual status-escalation side effect is (through the usual overlay/relay channels)."""
        if per_hit == 0.0 or agent_indices.size == 0 or not self._wear_enabled():
            return
        amounts = np.zeros(self.num_agents, dtype=np.float32)
        np.add.at(amounts, agent_indices, np.float32(per_hit))
        events = self._faults.accumulate_wear(self.step_count - 1, amounts, cause)
        self._register_events(events)

    def _collision_breakdown(self, pairs: np.ndarray, impacts: np.ndarray, speeds: np.ndarray) -> None:
        """Collision cascade shutdown (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 6): hand the contacts of this decision to the fault injector.

        ``pairs`` ``int[P, 2]``, ``impacts`` ``float[P]`` (relative speed) and ``speeds`` ``float[N]`` (own speed of every
        agent), both in cells per micro-step. The overlay follows through ``_register_events``, so ``agent_positions`` must
        already hold the cells the victims stand on."""
        if len(pairs) and self._breakdown_enabled():
            events = self._faults.on_collisions(
                self.step_count - 1, np.asarray(pairs, dtype=np.int32), np.asarray(impacts, dtype=np.float32),
                np.asarray(speeds, dtype=np.float32),
            )
            self._register_events(events)

    @staticmethod
    def _unique_pairs(a: np.ndarray, b: np.ndarray) -> np.ndarray:
        """Distinct unordered pairs ``int64[P, 2]`` (low index first) from two index arrays of equal length."""
        if a.size == 0:
            return np.zeros((0, 2), dtype=np.int64)
        lo = np.minimum(a, b).astype(np.int64)
        hi = np.maximum(a, b).astype(np.int64)
        base = int(hi.max()) + 1
        keys = np.unique(lo * base + hi)
        return np.stack([keys // base, keys % base], axis=1)

    def _sense(
        self,
        agents: np.ndarray,
        rewards: np.ndarray,
        discovery_share: np.ndarray,
        positions: Optional[np.ndarray] = None,
    ) -> Tuple[int, int]:
        """Lidar sweep from the current cell of every agent in ``agents`` (all read the same map), credit the revealed
        cells to the agents and write them into ``global_map``. ``positions`` (``int[N, 2]``) replaces
        ``agent_positions`` as the cells to sweep from. Returns ``(new_free, new_obstacles)``."""
        pos = np.ascontiguousarray((self.agent_positions if positions is None else positions)[agents])
        offsets, cells = _kernels.batch_lidar_new_cells(
            pos, self.global_map, self.gt_map, self.lidar_radius, self.lidar_rays
        )
        if cells.shape[0] == 0:
            return 0, 0
        cfg = self.reward_config
        new_free, new_obs = _apply_discovery(
            offsets, cells, agents.astype(np.int32), self.gt_map, self.global_map, self._discovery_scratch,
            cfg.free_cell_reward, cfg.obstacle_cell_reward, rewards, discovery_share,
        )
        self.map_version += 1
        return int(new_free), int(new_obs)

    # ------------------------------------------------------------------ faults
    def _status_array(self) -> np.ndarray:
        """``int8[N]`` of ``AgentStatus`` values (read-only view)."""
        return self._faults.statuses if self._faults is not None else self._zero_status

    def _capability_mask(self, field: str, status_mask: np.ndarray) -> np.ndarray:
        """``bool[N]`` of one ``FaultCapabilities`` field, as the masks in the motion and sensing loops need it.

        ``status_mask`` is the legacy mask derived from ``AgentStatus`` alone and is handed straight back while no
        robot carries a capability override -- the default path is therefore the old expression, untouched. Once a
        harness overrides a field (``FaultInjector.set_capability_override``), that field decides instead of the
        status, which is how sensing, motion and the radio can be varied one at a time.
        """
        faults = self._faults
        if faults is None or not faults.capability_overrides:
            return status_mask
        return faults.capability_mask(field)

    @property
    def agent_status(self) -> np.ndarray:
        """Copy of the current ``int8[N]`` status vector."""
        return np.array(self._status_array(), copy=True)

    def set_fault_config(self, cfg: Optional[FaultConfig]) -> None:
        """Replace ``fault_config`` and the fault injector with the ones a constructor would build for ``cfg``.

        Same rules as ``__init__``: ``cfg`` must be a ``FaultConfig`` or ``None`` (``TypeError`` otherwise); a config that is
        not ``None`` and enabled gets a fresh ``FaultInjector`` (rng seed 0, all ACTIVE, empty history), anything else
        leaves ``_faults`` at ``None``. Takes effect at the next ``reset``, which resets the injector and gives an enabled one
        its per-episode generator (forked from ``np_random`` without advancing it). Pending events and the shutdown
        penalty belong to the running episode and are left alone; call this between episodes (``reset`` clears them)."""
        if cfg is not None and not isinstance(cfg, FaultConfig):
            raise TypeError(f"fault_config must be a FaultConfig or None, got {type(cfg).__name__}")
        self.fault_config = cfg
        self._faults = None
        if cfg is not None and cfg.enabled:
            self._faults = FaultInjector(cfg, self.num_agents, np.random.default_rng(0))

    def inject_fault(self, agent: Union[int, str], kind: Union[str, int, AgentStatus]) -> Optional[dict]:
        """Put an agent (0-based index or ``"agent_007"`` id) into ``kind`` (``"shutdown"``, ``"actuator"`` or an
        ``AgentStatus``) right now, whatever the fault configuration. Statuses never revert and only escalate
        (ACTUATOR_FAILED -> SHUTDOWN). Returns the event as a dict, or ``None`` when nothing changed. The event is also
        reported in ``info["fault_events"]`` of the next ``step``."""
        if self._faults is None:
            self._faults = FaultInjector(FaultConfig(enabled=False), self.num_agents, np.random.default_rng(0))
        event = self._faults.inject(agent, kind, step=self.step_count, cause="manual")
        if event is None:
            return None
        self._pending_events.append(event)
        self._sync_overlay()
        return event.as_dict()

    def set_capability_override(self, agent: Union[int, str], **kwargs: object):
        """Pin :class:`~sim2d.faults.FaultCapabilities` fields of one robot without touching its ``AgentStatus``.

        The research instrument behind a one-factor contrast: freeze a robot (``can_move=False``), keep or stop its
        sensing (``can_sense``) and its stored cells (``can_export_storage``), and vary its radio
        (``radio_endpoint_enabled`` / ``forward_enabled``) on its own. Returns the robot's resulting capabilities. A
        fault injector is created on demand, exactly as ``inject_fault`` does, so no fault configuration is needed.
        """
        if self._faults is None:
            self._faults = FaultInjector(FaultConfig(enabled=False), self.num_agents, np.random.default_rng(0))
        return self._faults.set_capability_override(agent, **kwargs)

    def capabilities(self, agent: Union[int, str]):
        """Current :class:`~sim2d.faults.FaultCapabilities` of one robot (its status ones unless overridden)."""
        if self._faults is None:
            return CAPABILITIES_BY_STATUS[AgentStatus.ACTIVE]
        return self._faults.capabilities(agent)

    def _start_of_step_faults(self, step_index: int) -> List[FaultEvent]:
        """Scheduled and random faults of the step about to run. ``step_index`` is 0 for the first ``step()`` after a
        reset, so a schedule entry ``(0, i, kind)`` hits that first step; every event carries the same 0-based index."""
        faults = self._faults
        if faults is None:
            return []
        events = faults.scheduled(step_index)
        events += faults.step_random(step_index, self.max_episode_steps)
        return events

    def _register_events(self, events: Sequence[FaultEvent]) -> None:
        """Record fault events for ``info``, charge ``shutdown_penalty`` and refresh the overlay."""
        if not len(events):
            return
        for ev in events:
            self._step_events.append(ev.as_dict())
            if ev.kind == AgentStatus.SHUTDOWN and self.reward_config.shutdown_penalty != 0.0:
                self._shutdown_pen[ev.agent_index] += np.float32(self.reward_config.shutdown_penalty)
        self._sync_overlay()

    def _sync_overlay(self) -> None:
        """Rebuild ``dyn_occupied`` from the statuses (the cells of non-ACTIVE agents) and bump ``dyn_version`` on change."""
        bad = np.flatnonzero(self._status_array() != _ACTIVE)
        new = np.zeros_like(self.dyn_occupied)
        if bad.size:
            new[self.agent_positions[bad, 1], self.agent_positions[bad, 0]] = True
        if not np.array_equal(new, self.dyn_occupied):
            self.dyn_occupied = new
            self.dyn_version += 1

    # ------------------------------------------------------------------ derived state: planning map, gain, masks, KNN
    def _ensure_derived(self) -> _Derived:
        d = self._derived
        status = self._status_array()
        planning_changed = True
        if d is not None:
            planning_changed = d.dyn_version != self.dyn_version or not np.array_equal(d.global_map, self.global_map)
            if (
                not planning_changed
                and np.array_equal(d.positions, self.agent_positions)
                and np.array_equal(d.status, status)
            ):
                return d
        prev = d
        self._derived = self._compute_derived(status)
        if self._executor is not None and prev is not None and not planning_changed:
            planning_changed = not np.array_equal(prev.overlay, self._derived.overlay)
        if planning_changed:
            self._plan_version += 1  # the planner cache of the kinematic backend keys on it
        return self._derived

    def _update_ig(self) -> np.ndarray:
        """Information gain map of the current known map; only cells near changed cells are recomputed."""
        if self._ig_map is None:
            self._ig_map = _kernels.ig_map_fast(self.global_map, self.lidar_radius, self._ig_rays)
        else:
            changed = self.global_map != self._ig_src
            if changed.any():
                self._ig_map = _kernels.ig_map_incremental(
                    self.global_map, self._ig_map, changed, self.lidar_radius, self._ig_rays
                )
        np.copyto(self._ig_src, self.global_map)
        return self._ig_map

    def _compute_derived(self, status: np.ndarray) -> _Derived:
        n = self.num_agents
        pos = self.agent_positions
        t0 = self._t0()
        d = _Derived()
        d.positions = pos.copy()
        d.status = np.array(status, copy=True)
        d.global_map = self.global_map.copy()
        d.dyn_version = self.dyn_version
        overlay = self.dyn_occupied
        if self._executor is not None and overlay.any():
            # Continuous positions round to cells, so a live robot can end a decision on the cell of a wreck (it stands at
            # least a barrier radius from it, off its centre). The overlay must not cover the cell a live agent stands
            # on: its own cell would be blocked for it and its mask would shrink to that cell for as long as it stays.
            # The grid backend never puts a live agent on the overlay, so this is a kinematic-only correction.
            live = np.flatnonzero(d.status == _ACTIVE)
            cover = overlay[pos[live, 1], pos[live, 0]]
            if cover.any():
                overlay = overlay.copy()
                overlay[pos[live[cover], 1], pos[live[cover], 0]] = False
        d.overlay = overlay
        if overlay.any():
            d.planning = d.global_map.copy()
            d.planning[overlay] = self.OCCUPIED
        else:
            d.planning = d.global_map
        t0 = self._tick("masks/planning", t0)
        d.ig = self._update_ig()
        t0 = self._tick("masks/ig", t0)

        local = self.obs_mode == "local"
        d.flow = None
        if local or self.aux_obs:
            d.flow = _fields.frontier_flow_field(d.planning, d.ig >= self.frontier_min_gain)
        t0 = self._tick("masks/flow", t0)

        if local:
            masks = self._local_masks(d)
            own = np.full(n, (self.local_window // 2) * self.local_window + self.local_window // 2, dtype=np.int64)
        else:
            masks = np.zeros((n, self.map_height * self.map_width), dtype=np.bool_)
            _map_masks_kernel(d.planning, d.ig, pos, self.frontier_min_gain, masks)
            own = pos[:, 1].astype(np.int64) * self.map_width + pos[:, 0]
        down = np.flatnonzero(d.status != _ACTIVE)
        if down.size:  # a failed agent can only stay where it is
            masks[down] = False
            masks[down, own[down]] = True
        d.masks = masks
        t0 = self._tick("masks/reach", t0)

        d.comm_state = None
        d.knn_idx = None
        d.knn = None
        d.aux = None
        d.assigned_relay = None
        comm_on = self.comm_config is not None and self.comm_config.enabled
        need_knn = self.neighbor_obs == "knn" or self.aux_obs
        relay_on = self.relay_policy is not None
        if comm_on or need_knn or relay_on:
            cfg = self.comm_config if self.comm_config is not None else _comm.CommConfig(enabled=False)
            d.comm_state = _comm.comm_graph(pos, d.status, cfg, self.gt_map)
        if relay_on:
            assigned = np.asarray(self.relay_policy.assign(d.comm_state, pos, d.status, self.agent_ids))
            if assigned.shape != (n,):
                raise ValueError(f"relay_policy.assign must return bool[{n}], got shape {assigned.shape}")
            d.assigned_relay = assigned.astype(np.bool_)
        if need_knn:
            can = d.status != _SHUTDOWN
            idx, rel, dist = _knn.knn_neighbors(pos, can, d.comm_state.component_id, self.knn_k, self.knn_radius)
            d.knn_idx = idx
            if self.aux_obs:
                d.knn = _knn.encode_knn(idx, rel, dist, d.status == _ACTUATOR_FAILED, self.knn_radius)
                direction, dist_to_frontier = _fields.nearest_frontier_hint(d.flow, pos)
                diag = float(np.hypot(self.map_width, self.map_height))
                # no reachable frontier reads as "as far as it gets" with a zero direction
                scaled = np.where(np.isfinite(dist_to_frontier), np.minimum(dist_to_frontier / diag, 1.0), 1.0)
                hint = np.concatenate([direction, scaled[:, None].astype(np.float32)], axis=1)
                d.aux = _knn.build_aux(d.knn, d.status, hint)
        self._tick("masks/knn_aux", t0)
        return d

    def _local_masks(self, d: _Derived) -> np.ndarray:
        """Crop masks ``bool[N, w * w]`` (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 4).

        1) cells of the crop that are reachable inside the crop, have gain >= ``frontier_min_gain`` and hold no other
        agent; 2) otherwise the one reachable cell with the smallest global frontier flow distance, if that beats the
        agent's own cell; 3) otherwise the agent's own cell. One parallel kernel (``kernels.local_action_masks``).
        """
        return _kernels.local_action_masks(
            d.planning, d.ig, d.flow, self.agent_positions, self.local_window, self.frontier_min_gain
        )

    def get_action_masks(self) -> np.ndarray:
        """``bool[N, action_width * action_height]`` masks of the current state (computed once per state)."""
        return self._ensure_derived().masks.copy()

    def _estimate_ig_map(self) -> np.ndarray:
        """Information gain of every cell of the current known map (``int16[H, W]``, shared: do not modify)."""
        return self._ensure_derived().ig

    def _estimate_information_gain(self, position: GridPos) -> int:
        x, y = int(position[0]), int(position[1])
        if not self._in_bounds((x, y)):
            return 0
        return int(self._estimate_ig_map()[y, x])

    def _a_star(self, start: GridPos, goal: GridPos) -> List[GridPos]:
        path_arr = _fields.astar_path(
            int(start[0]), int(start[1]), int(goal[0]), int(goal[1]), self._ensure_derived().planning
        )
        return [(int(p[0]), int(p[1])) for p in path_arr]

    def _reachable_free_from(self, start: GridPos) -> Tuple[np.ndarray, np.ndarray]:
        return reachable_free_from_numba(
            start[0], start[1], self._ensure_derived().planning, self.map_width, self.map_height
        )

    # ------------------------------------------------------------------ observations and info
    def _all_neighbor_idx(self, status: np.ndarray) -> np.ndarray:
        """``int32[N, N]``: for every agent the other agents that are not SHUTDOWN, -1 elsewhere."""
        n = self.num_agents
        idx = np.tile(np.arange(n, dtype=np.int32), (n, 1))
        idx[np.arange(n), np.arange(n)] = -1
        idx[:, status == _SHUTDOWN] = -1
        return idx

    def _new_obs(self, shape: Tuple[int, ...]) -> np.ndarray:
        """Uninitialised ``float32`` array for an observation; the caller writes every element.

        Large arrays come from a pool of two that the environment keeps: an array is handed out again only while no one
        but the pool holds a reference to it (``sys.getrefcount``, calibrated at import), so an observation the caller
        still has, in a rollout buffer, a tensor or a view, is never overwritten. A caller that drops each observation
        before the next ``step`` makes the two buffers alternate. Small arrays are simply allocated.
        """
        if _POOLED_FREE_REFCOUNT is None or 4 * math.prod(shape) < _OBS_POOL_MIN_BYTES:
            return np.empty(shape, dtype=np.float32)
        pool = self._obs_pool
        for buf, count in zip(pool, _pool_refcounts(pool)):
            if count == _POOLED_FREE_REFCOUNT and buf.shape == shape:
                return buf
        buf = np.empty(shape, dtype=np.float32)
        if len(pool) < _OBS_POOL_SIZE:
            pool.append(buf)
        return buf

    def _get_obs(self) -> np.ndarray:
        t0 = self._t0()
        d = self._ensure_derived()
        n = self.num_agents
        pos = self.agent_positions
        norm = (np.arange(n, dtype=np.float64) / max(1, n - 1)).astype(np.float32)
        idx = d.knn_idx if self.neighbor_obs == "knn" else self._all_neighbor_idx(d.status)
        if self.obs_mode == "local":
            out = self._new_obs((n, 5, self.local_window, self.local_window))
            obs = _kernels.build_local_obs(self.global_map, d.overlay, pos, self.local_window, idx, norm, out=out)
        else:
            out = self._new_obs((n, 5, self.map_height, self.map_width))
            obs = _kernels.build_map_obs(d.planning, pos, idx, norm, out=out)
        self._tick("obs", t0)
        return obs

    def _build_info(
        self,
        invalid_goals: int,
        collisions: int,
        new_free: int,
        new_obstacles: int,
        collision_counts: Optional[Dict[str, int]] = None,
        execution: Optional[Dict[str, Any]] = None,
        scaling_term_sums: Optional[Dict[str, float]] = None,
    ) -> Dict[str, object]:
        t0 = self._t0()
        d = self._ensure_derived()  # the masks are computed here once and reused by the next step
        t0 = self._tick("masks", t0)
        explored_free = self._count_evaluation_free()
        coverage = explored_free / float(self._free_space_total)
        status = np.array(d.status, dtype=np.int8, copy=True)
        counts = np.bincount(status, minlength=3)
        info: Dict[str, object] = {
            "action_mask": d.masks.copy(),
            "coverage": coverage,
            "explored_free": explored_free,
            "free_space_total": self._free_space_total,
            "invalid_goals": int(invalid_goals),
            "collisions": int(collisions),
            "new_free": int(new_free),
            "new_obstacles": int(new_obstacles),
            "step_count": int(self.step_count),
            "collision_counts": dict(collision_counts) if collision_counts else {"wall": 0, "agent": 0, "dynamic": 0},
            "agent_ids": list(self.agent_ids),
            "agent_status": status,
            "agent_active": status == _ACTIVE,
            "fault_events": list(self._step_events),
            "fault_counts": {s.name: int(counts[int(s)]) for s in AgentStatus},
            "fleet_lost": not bool((status == _ACTIVE).any()),
        }
        if self._source_map_info is not None:
            info["source_map"] = dict(self._source_map_info)
        if scaling_term_sums is not None:
            info["scaling_term_sums"] = scaling_term_sums
        if self.comm_config is not None and self.comm_config.enabled:
            info["comm"] = _comm.metrics(d.comm_state, self.agent_ids)
        if self.relay_policy is not None:
            info["agent_role"] = _relay_policy.resolve_agent_roles(status, d.assigned_relay)
        if self._executor is not None:
            info["execution"] = dict(execution) if execution else {
                "backend": "kinematic",
                "wall_hits": 0,
                "agent_hits": 0,
                "shared_cells": 0,
                "safety_feasible_fraction": 1.0,
                "safety_modified_fraction": 0.0,
                "mean_speed": 0.0,
            }
        if self.aux_obs:
            info["knn"] = d.knn.copy()
            info["aux"] = d.aux.copy()
        self._tick("info", t0)
        return info

    # ------------------------------------------------------------------ spawning and action decoding
    def _spawn_agents(self) -> None:
        spawn_mask = (self.gt_map != self.OCCUPIED if self.external_map is None else self.external_map.spawn_mask)
        free_y, free_x = np.where(spawn_mask)
        free = np.stack([free_x, free_y], axis=1)
        if len(free) < self.num_agents:
            raise ValueError('not enough feasible spawn cells for num_agents')
        if self.spawn_mode == "clustered":
            center = np.array([self.map_width // 2, self.map_height // 2], dtype=np.int32)
            order = np.argsort(np.sum((free - center) ** 2, axis=1))
            selected = free[order[: self.num_agents]]
        else:
            idx = self.np_random.choice(len(free), self.num_agents, replace=False)
            selected = free[idx]
        for i, (x, y) in enumerate(selected):
            self.agent_positions[i] = [int(x), int(y)]

    def _decode_action(self, action: Action) -> GridPos:
        arr = np.asarray(action).astype(np.int64).reshape(-1)
        if arr.size == 1:
            flat = int(arr[0])
            return flat % self.action_width, flat // self.action_width
        if arr.size >= 2:
            return int(arr[0]), int(arr[1])
        raise ValueError(f"Cannot decode empty action: {action}")

    def _flat_index(self, pos: GridPos) -> int:
        x, y = pos
        return int(y) * self.action_width + int(x)

    def _in_bounds(self, pos: GridPos) -> bool:
        x, y = pos
        return 0 <= int(x) < self.map_width and 0 <= int(y) < self.map_height

    def _decode_actions(self, actions: Sequence[Action]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        """Actions -> ``(goal_xy int64[N, 2], mask_flat int64[N], decoded bool[N])``.

        A scalar action is a flat index into the mask row, a pair is ``(x, y)`` in mask coordinates: map cells in map mode,
        crop cells in local mode. ``decoded`` is False when the action lies outside the mask grid; ``goal_xy`` is the
        global goal cell (for local mode the crop cell shifted by the agent position) and ``mask_flat`` the index into
        the agent's mask row. Both are meaningful only where ``decoded``.
        """
        n = self.num_agents
        aw, ah = self.action_width, self.action_height
        arr = None
        try:
            arr = np.asarray(actions)
        except ValueError:  # ragged mix of scalars and pairs
            arr = None
        if arr is not None and arr.dtype.kind in "biuf" and (arr.shape in ((n,), (n, 1), (n, 2))):
            a = arr.astype(np.int64)  # truncates floats, like the legacy decoder
            if a.ndim == 2 and a.shape[1] == 2:
                cx, cy = a[:, 0], a[:, 1]
            else:
                flat = a.reshape(n)
                cx, cy = flat % aw, flat // aw
        else:
            cx = np.zeros(n, dtype=np.int64)
            cy = np.zeros(n, dtype=np.int64)
            for i, raw in enumerate(actions):
                cx[i], cy[i] = self._decode_action(raw)
        decoded = (cx >= 0) & (cx < aw) & (cy >= 0) & (cy < ah)
        mask_flat = cy * aw + cx
        if self.obs_mode == "local":
            # crop_to_global raises on an index outside the crop, so only the decodable actions go through it
            goal = np.zeros((n, 2), dtype=np.int64)
            ok = np.flatnonzero(decoded)
            if ok.size:
                gx, gy = _kernels.crop_to_global(self.agent_positions[ok], mask_flat[ok], self.local_window)
                goal[ok, 0], goal[ok, 1] = gx, gy
        else:
            goal = np.stack([cx, cy], axis=1)
        return goal.astype(np.int64), mask_flat, decoded


def _path_cells(path: Any) -> int:
    """Length of a planned path in cells including the start, the unit of ``path_len``: 0 for a failed path, 1 when it
    stays on the start cell, else the Euclidean length rounded to whole cells plus one (a sparse RRT path counts the
    cells it covers, not its way points)."""
    if not path.success or len(path) == 0:
        return 0
    return 1 + int(round(path.length()))


@nb.njit(cache=True)
def _polyline_cells(points, starts, counts, out):
    """``out[b] = 1 + round(length of polyline b)`` (``points[starts[b]:starts[b] + counts[b]]``); 0 for an empty one."""
    for b in range(counts.shape[0]):
        n = counts[b]
        if n == 0:
            out[b] = 0
            continue
        s0 = starts[b]
        total = 0.0
        for k in range(n - 1):
            dx = points[s0 + k + 1, 0] - points[s0 + k, 0]
            dy = points[s0 + k + 1, 1] - points[s0 + k, 1]
            total += math.sqrt(dx * dx + dy * dy)
        out[b] = 1 + int(round(total))


def _path_cells_many(paths: Sequence[Any]) -> np.ndarray:
    """``int32[len(paths)]`` of :func:`_path_cells`, computed for all paths in one pass instead of one call per path."""
    counts = np.zeros(len(paths), dtype=np.int64)
    parts = []
    for i, path in enumerate(paths):
        if path.success and path.points.shape[0] > 0:
            counts[i] = path.points.shape[0]
            parts.append(path.points)
    out = np.zeros(len(paths), dtype=np.int32)
    if parts:
        _polyline_cells(np.ascontiguousarray(np.concatenate(parts), dtype=np.float64), np.cumsum(counts) - counts, counts, out)
    return out


def _path_arc(paths: Sequence[Any], xy: np.ndarray, tol: float) -> np.ndarray:
    """``float64[N]``: arc length along path ``i`` of the projection of ``xy[i]``; 0 for a failed or one-point path."""
    n = len(paths)
    counts = np.zeros(n, dtype=np.int64)
    parts = []
    for i, path in enumerate(paths):
        if path is not None and path.success and path.points.shape[0] > 0:
            counts[i] = path.points.shape[0]
            parts.append(path.points)
    arc = np.zeros(n)
    if parts:
        _arc_of_projection(np.ascontiguousarray(np.concatenate(parts), dtype=np.float64), np.cumsum(counts) - counts, counts,
                           np.ascontiguousarray(xy, dtype=np.float64), float(tol), arc)
    return arc


def _check_tiles(tiles: Sequence[int]) -> Tuple[int, int]:
    try:
        tx, ty = tiles
    except (TypeError, ValueError):
        raise ValueError(f"map_tiles must be (tiles_x, tiles_y), got {tiles!r}") from None
    for name, v in (("tiles_x", tx), ("tiles_y", ty)):
        if isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) or int(v) < 1:
            raise ValueError(f"map_tiles {name} must be a positive integer, got {v!r}")
    return int(tx), int(ty)
