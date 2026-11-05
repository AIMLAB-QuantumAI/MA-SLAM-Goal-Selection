"""Experimental, evaluation-only task layer and synchronisation oracle on top of ``CoordinatedEnv``.

Tasks (``TaskSyncConfig.tasks_per_tile`` > 0). The robots are not there to explore but to do things at places they do
not know in advance:

  - placement: ``tasks_per_tile`` task cells in every tile of the map, drawn from the free cells of the tile with a
    generator seeded by the episode seed (cells a robot starts on are left out);
    external maps instead require ``total_tasks`` sampled from reachable evaluation cells with an independent
    ``task_seed`` stream; no resizing or tile placement is performed;
  - discovery: a robot knows of a task once the task cell is in its belief. Beliefs are merged inside a communication
    component (``ComponentMapEnv``), so the members of a component know the same tasks;
  - assignment, every decision and inside each component: the open tasks the component knows and its ACTIVE robots are
    paired greedily by Euclidean distance, closest pair first (ties: lower robot index, then lower task index), one
    task per robot. A robot with a task goes to the task cell (A* on the planning map of its component) instead of the
    goal the policy chose. A pair without a path on that map is struck out and the pairing is done again within the
    same decision, so a task goes to the closest robot that can get there; a robot left without a task explores as
    before. Rules A and B treat a robot on its way to a task like any other;
  - completion: an ACTIVE robot standing on an open task cell when a decision ends completes the task;
  - what is known of a completion (``done_known``, per robot): the robot that completed it knows, and the knowledge is
    merged inside a component whenever beliefs are (``_share``). A robot of another component learns it only on site:
    when a decision ends, a robot that still senses and has the task cell within lidar radius with no OCCUPIED cell of
    the ground truth in between knows the task is done. Until then its component may send a robot there for nothing
    (``wasted_*`` in ``task_stats``).

Synchronisation oracle (``sync_period`` = P > 0; a reference condition, not something robots could do). When decision
number P, 2P, ... ends, every robot that is not SHUTDOWN gets the union of their beliefs, of ``known_failed`` and of
``done_known``, as if the whole team were one component for that instant; nobody moves for it. The next decision is
chosen on the merged knowledge. At all other times knowledge travels inside components only, and the rules never see
beyond a component.

Division of labour at a synchronisation (``sync_split``). Merging knowledge alone makes every component send a robot to
every task they now all know of. With ``sync_split`` the team also settles who does what, as robots that meet would:
every open task the team knows gets an owner, the ACTIVE robot with the shortest path to it on the merged map (ties:
lower index; no owner if nobody has a path), and every robot is told (``owner_known``). Until the next
synchronisation, where the owners are settled anew, a robot is only paired with tasks it owns and with tasks it knows
no owner of (those found since).

With both options off the class behaves exactly as ``CoordinatedEnv`` (tests/test_tasks.py). Like its base classes this
is for evaluating existing policies, not for training: the rewards are those of the goal the policy chose, whatever
the robot was sent to do.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from env import DecisionOutcome, _Derived
from sim2d import comm as _comm
from sim2d import fields as _fields
from sim2d.component_maps import segment_clear
from sim2d.coordination import CoordinatedEnv
from sim2d.faults import AgentStatus
from sim2d.maps import BASE_HEIGHT, BASE_WIDTH

_ACTIVE = int(AgentStatus.ACTIVE)
_SHUTDOWN = int(AgentStatus.SHUTDOWN)
_TASK_STREAM = 0x7A5C
_STAT_KEYS = ("assignments", "assignment_decisions", "no_path", "completed", "seen_done", "wasted_assignments",
              "wasted_decisions", "cross_component_same_task", "syncs", "owned", "unowned", "repair_exhausted")
_MAX_REPAIRS = 400               # pairings of one decision; every repeat strikes out at least one pair


@dataclass
class TaskSyncConfig:
    tasks_per_tile: int = 0      # 0: no task layer
    sync_period: int = 0         # 0: no synchronisation oracle
    sync_split: bool = False     # at a synchronisation the team also settles which robot does which task
    total_tasks: Optional[int] = None  # opt-in mask placement; required for external-map tasks
    task_seed: int = 0             # a separate placement stream; combined with the episode seed
    assignment_enabled: bool = True  # False: same tasks/monitoring, unchanged policy goals (paired control)
    termination_objective: str = 'coverage'  # opt-in evaluation version; legacy default unchanged
    task_completion_target: float = .95

    def __post_init__(self) -> None:
        if not isinstance(self.sync_split, bool): raise ValueError('sync_split must be bool')
        if not isinstance(self.assignment_enabled, bool): raise ValueError('assignment_enabled must be bool')
        if self.termination_objective not in ('coverage','tasks'): raise ValueError('invalid termination_objective')
        if not math.isfinite(self.task_completion_target) or not 0<self.task_completion_target<=1:
            raise ValueError('task_completion_target must be in (0,1]')
        for name in ('tasks_per_tile', 'sync_period', 'task_seed', 'total_tasks'):
            value = getattr(self, name)
            if value is None and name == 'total_tasks': continue
            if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 0:
                raise ValueError(f'{name} must be a non-negative integer')
        if self.total_tasks is not None and self.tasks_per_tile:
            raise ValueError('choose total_tasks or tasks_per_tile')
        if self.tasks_per_tile < 0 or self.sync_period < 0:
            raise ValueError("tasks_per_tile and sync_period must be non-negative")
        if self.sync_split and self.sync_period <= 0:
            raise ValueError("sync_split settles the owners at a synchronisation: it needs sync_period > 0")


def place_tasks_in_mask(mask: np.ndarray, count: int, seed: int, excluded=(), *, task_seed=0) -> np.ndarray:
    """Sample distinct accessible target cells without tile-size assumptions."""
    if mask.ndim != 2 or mask.dtype != bool:
        raise ValueError('task placement requires a bool HxW mask')
    for value in (count, seed, task_seed):
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 0:
            raise ValueError('task count and seeds must be non-negative integers')
    allowed = mask.copy()
    for x, y in excluded:
        if 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1]: allowed[y, x] = False
    ys, xs = np.nonzero(allowed)
    if len(xs) < count: raise ValueError(f'{len(xs)} reachable targets are insufficient for {count} tasks')
    rng = np.random.default_rng([int(seed), int(task_seed), _TASK_STREAM])
    chosen = rng.choice(len(xs), size=count, replace=False)
    return np.column_stack((xs[chosen], ys[chosen])).astype(np.int64)


def place_tasks(gt_map: np.ndarray, tiles: Tuple[int, int], per_tile: int, seed: int, occupied: int,
                excluded: Sequence[Tuple[int, int]] = ()) -> np.ndarray:
    """``int64[tiles_x * tiles_y * per_tile, 2]`` task cells ``(x, y)``: ``per_tile`` distinct free cells inside every
    tile, tiles in row-major order. The border lines of a tile (walls, and the doors in them) and the ``excluded`` cells
    are not used."""
    rng = np.random.default_rng([int(seed), _TASK_STREAM])
    taken = {(int(x), int(y)) for x, y in excluded}
    out: List[Tuple[int, int]] = []
    for ty in range(tiles[1]):
        for tx in range(tiles[0]):
            x0, y0 = tx * (BASE_WIDTH - 1), ty * (BASE_HEIGHT - 1)
            ys, xs = np.nonzero(gt_map[y0 + 1:y0 + BASE_HEIGHT - 1, x0 + 1:x0 + BASE_WIDTH - 1] != occupied)
            cells = [(int(x) + x0 + 1, int(y) + y0 + 1) for x, y in zip(xs, ys)]
            cells = [c for c in cells if c not in taken]
            if len(cells) < per_tile:
                raise ValueError(f"tile ({tx}, {ty}) has {len(cells)} free cells for {per_tile} tasks")
            out += [cells[int(k)] for k in rng.choice(len(cells), size=per_tile, replace=False)]
    return np.array(out, dtype=np.int64).reshape(-1, 2)


class TaskSyncEnv(CoordinatedEnv):
    """See the module docstring."""

    def __init__(self, *args: Any, task_sync: Optional[TaskSyncConfig] = None, **kwargs: Any) -> None:
        self._tasks_ready = False
        super().__init__(*args, **kwargs)
        self.task_sync = task_sync if task_sync is not None else TaskSyncConfig()
        if self.external_map is not None and self.task_sync.tasks_per_tile:
            raise ValueError('external maps require total_tasks instead of tasks_per_tile')
        n = self.num_agents
        self.task_xy = np.zeros((0, 2), dtype=np.int64)
        self.task_done = np.zeros(0, dtype=np.bool_)                # the truth
        self.task_done_step = np.zeros(0, dtype=np.int64)           # decision at which it was completed, -1: open
        self.done_known = np.zeros((n, 0), dtype=np.bool_)          # per robot: tasks it knows to be done
        self.task_of = np.full(n, -1, dtype=np.int64)               # task each robot was sent to in this decision
        self.owner_known = np.full((n, 0), -1, dtype=np.int64)      # per robot: the owner it knows of each task, -1: none
        self.task_stats: Dict[str, float] = {k: 0.0 for k in _STAT_KEYS}
        self._tasks_ready = False

    # ------------------------------------------------------------------ episode bookkeeping
    def reset(self, seed: Optional[int] = None, options: Optional[dict] = None):
        self._tasks_ready = False
        out = super().reset(seed=seed, options=options)
        self.task_stats = {k: 0.0 for k in _STAT_KEYS}
        self.task_of = np.full(self.num_agents, -1, dtype=np.int64)
        if self.task_sync.total_tasks is not None:
            mask = self.evaluation_mask.copy()
            if self.external_map is not None:
                from sim2d.maps import connected_components
                labels, _ = connected_components(self.gt_map)
                mask &= labels == self.external_map.metadata['spawn_component']
            self.task_xy = place_tasks_in_mask(mask, self.task_sync.total_tasks, 0 if seed is None else seed,
                                               [tuple(p) for p in self.agent_positions], task_seed=self.task_sync.task_seed)
        elif self.task_sync.tasks_per_tile > 0:
            self.task_xy = place_tasks(self.gt_map, self.map_tiles, self.task_sync.tasks_per_tile, 0 if seed is None else seed,
                                       self.OCCUPIED, [tuple(p) for p in self.agent_positions])
        else:
            self.task_xy = np.zeros((0, 2), dtype=np.int64)
        m = len(self.task_xy)
        self.task_done = np.zeros(m, dtype=np.bool_)
        self.task_done_step = np.full(m, -1, dtype=np.int64)
        self.done_known = np.zeros((self.num_agents, m), dtype=np.bool_)
        self.owner_known = np.full((self.num_agents, m), -1, dtype=np.int64)
        self._tasks_ready = True
        out[1].update(self._task_info())
        return out

    def _task_info(self):
        return dict(tasks_total=len(self.task_xy), tasks_done=int(self.task_done.sum()),
                    task_completion_fraction=float(self.task_done.mean()) if len(self.task_done) else 0.0,
                    all_tasks_done=bool(len(self.task_done) and self.task_done.all()),
                    assignment_host_ids=([self.agent_ids[int(g[0])] for g in self._groups[:self._num_components]]
                                         if self.task_sync.assignment_enabled else []),
                    task_assignment_enabled=self.task_sync.assignment_enabled,
                    task_assignment=('component-local greedy distance, path-repair; evaluation-only'
                                     if self.task_sync.assignment_enabled else 'monitoring only; policy goals unchanged'),
                    task_required_count=math.ceil(self.task_sync.task_completion_target*len(self.task_xy)),
                    task_completion_target=self.task_sync.task_completion_target,
                    primary_objective=self.task_sync.termination_objective)

    def step(self, actions: Sequence[Any]):
        obs, rewards, terminated, truncated, info = super().step(actions)
        info["task_stats"] = dict(self.task_stats)
        info["tasks_done"] = int(self.task_done.sum())
        info["tasks_known"] = int(self.tasks_known().sum())
        info.update(self._task_info())
        if self.task_sync.termination_objective=='tasks':
            terminated=bool(len(self.task_xy) and self.task_done.sum()>=info['task_required_count'])
            if not len(self.task_xy): raise ValueError('task endpoint requires nonempty task placement')
        return obs, rewards, terminated, truncated, info

    def tasks_known(self) -> np.ndarray:
        """``bool[M]``: the task cell is in the belief of at least one robot that is not SHUTDOWN."""
        if not len(self.task_xy):
            return np.zeros(0, dtype=np.bool_)
        alive = np.asarray(self._status_array()) != _SHUTDOWN
        return (self.beliefs[alive][:, self.task_xy[:, 1], self.task_xy[:, 0]] != self.UNKNOWN).any(axis=0)

    # ------------------------------------------------------------------ what travels inside a component
    def _share(self, positions: np.ndarray, status: np.ndarray):
        comm_state, live = super()._share(positions, status)
        if self._tasks_ready and self.done_known.shape[1]:
            for g in live:
                if g.size > 1:
                    self.done_known[g] = self.done_known[g].any(axis=0)
        return comm_state, live

    # ------------------------------------------------------------------ assignment
    def _honours_owners(self) -> bool:
        """Whether the pairing leaves out tasks another robot is known to own (subclasses settle owners differently)."""
        return self.task_sync.sync_split

    def _takes_tasks(self, status: np.ndarray) -> np.ndarray:
        """``bool[N]``: the robots the pairing may send to a task (subclasses keep some for other duties)."""
        return status == _ACTIVE

    def _assign(self, status: np.ndarray, struck: Optional[np.ndarray] = None) -> np.ndarray:
        """Task of every robot for this decision (-1: none), decided inside each communication component. Pairs in
        ``struck`` (``bool[N, M]``: no path) and, with ``sync_split``, tasks another robot is known to own are left out."""
        n = self.num_agents
        task_of = np.full(n, -1, dtype=np.int64)
        if not self.task_sync.assignment_enabled:
            return task_of
        cfg = self.comm_config if self.comm_config is not None else _comm.CommConfig(enabled=False)
        comp = _comm.comm_graph(self.agent_positions, status, cfg, self.gt_map).component_id
        tx, ty = self.task_xy[:, 0], self.task_xy[:, 1]
        takes = self._takes_tasks(status)
        for c in np.unique(comp[comp >= 0]):
            g = np.flatnonzero(comp == c)
            robots = g[takes[g]]
            if robots.size == 0:
                continue
            head = int(g[0])                                   # the members hold one belief and one done_known
            open_known = np.flatnonzero((self.beliefs[head, ty, tx] != self.UNKNOWN) & ~self.done_known[g].any(axis=0))
            if open_known.size == 0:
                continue
            dx = self.agent_positions[robots, 0][:, None].astype(np.float64) - tx[open_known][None, :]
            dy = self.agent_positions[robots, 1][:, None].astype(np.float64) - ty[open_known][None, :]
            dist = np.hypot(dx, dy)
            allowed = np.ones(dist.shape, dtype=bool)
            if struck is not None:
                allowed &= ~struck[np.ix_(robots, open_known)]
            if self._honours_owners():
                owner = self.owner_known[np.ix_(robots, open_known)]
                allowed &= (owner < 0) | (owner == robots[:, None])
            ri, ki = np.divmod(np.arange(dist.size), open_known.size)
            free_robot = np.ones(robots.size, dtype=bool)
            free_task = np.ones(open_known.size, dtype=bool)
            for p in np.lexsort((open_known[ki], robots[ri], dist.ravel())):     # distance, then robot, then task
                r, k = int(ri[p]), int(ki[p])
                if allowed[r, k] and free_robot[r] and free_task[k]:
                    task_of[robots[r]] = open_known[k]
                    free_robot[r] = free_task[k] = False
        return task_of

    def _plan_decision(self, valid: np.ndarray, goal_xy: np.ndarray, d: _Derived) -> Tuple[Any, np.ndarray]:
        if not len(self.task_xy):
            return super()._plan_decision(valid, goal_xy, d)
        status = np.array(self._status_array(), copy=True)
        n = self.num_agents
        struck = np.zeros((n, len(self.task_xy)), dtype=bool)
        for _ in range(_MAX_REPAIRS):
            task_of = self._assign(status, struck)
            sent = np.flatnonzero(task_of >= 0)
            if sent.size == 0:
                break
            only = np.zeros(n, dtype=bool)
            only[sent] = True
            g = np.array(goal_xy, copy=True)
            g[sent] = self.task_xy[task_of[sent]]
            _, path_len = super()._plan_decision(only, g, d)
            lost = sent[path_len[sent] <= 1]                   # no path on what the component knows
            if lost.size == 0:
                break
            struck[lost, task_of[lost]] = True
            self.task_stats["no_path"] += float(lost.size)
        else:
            task_of = np.full(n, -1, dtype=np.int64)
            self.task_stats["repair_exhausted"] += 1
        sent = np.flatnonzero(task_of >= 0)
        self._account(task_of, status)
        if sent.size == 0:
            return super()._plan_decision(valid, goal_xy, d)
        v, g = valid.copy(), np.array(goal_xy, copy=True)
        v[sent] = True
        g[sent] = self.task_xy[task_of[sent]]
        return super()._plan_decision(v, g, d)

    def _account(self, task_of: np.ndarray, status: np.ndarray) -> None:
        s = self.task_stats
        sent = np.flatnonzero(task_of >= 0)
        new = sent[task_of[sent] != self.task_of[sent]]
        s["assignments"] += float(new.size)
        s["assignment_decisions"] += float(sent.size)
        wasted = sent[self.task_done[task_of[sent]]]           # done already; the robot's component has not learnt it
        s["wasted_decisions"] += float(wasted.size)
        s["wasted_assignments"] += float(np.intersect1d(wasted, new).size)
        if sent.size:
            counts = np.bincount(task_of[sent], minlength=len(self.task_xy))
            s["cross_component_same_task"] += float((counts[counts > 1] - 1).sum())   # one task per component at most
        self.task_of = task_of

    # ------------------------------------------------------------------ the end of a decision
    def _execute_grid(self, paths: np.ndarray, path_len: np.ndarray, rewards: np.ndarray) -> DecisionOutcome:
        out = super()._execute_grid(paths, path_len, rewards)
        status = np.asarray(self._status_array())
        if len(self.task_xy):
            self._close_tasks(status)
        p = self.task_sync.sync_period
        if p > 0 and self.step_count % p == 0:
            self._synchronise(status)
        return out

    def _close_tasks(self, status: np.ndarray) -> None:
        pos = self.agent_positions
        for i in np.flatnonzero(status == _ACTIVE):
            here = np.flatnonzero((self.task_xy[:, 0] == pos[i, 0]) & (self.task_xy[:, 1] == pos[i, 1]) & ~self.task_done)
            for k in here:
                self.task_done[k] = True
                self.task_done_step[k] = self.step_count
                self.done_known[i, k] = True
                self.task_stats["completed"] += 1
        r2 = float(self.lidar_radius) ** 2
        done = np.flatnonzero(self.task_done)
        for i in np.flatnonzero(status != _SHUTDOWN):
            x0, y0 = int(pos[i, 0]), int(pos[i, 1])
            for k in done[~self.done_known[i, done]]:
                x1, y1 = int(self.task_xy[k, 0]), int(self.task_xy[k, 1])
                if (x1 - x0) ** 2 + (y1 - y0) ** 2 <= r2 and segment_clear(self.gt_map, x0, y0, x1, y1):
                    self.done_known[i, k] = True
                    self.task_stats["seen_done"] += 1

    def _synchronise(self, status: np.ndarray) -> None:
        alive = np.flatnonzero(status != _SHUTDOWN)
        if alive.size < 2:
            return
        union = self.beliefs[alive[0]].copy()
        for i in alive[1:]:
            np.copyto(union, self.beliefs[i], where=union == self.UNKNOWN)
        self.beliefs[alive] = union
        self.known_failed[alive] = self.known_failed[alive].any(axis=0)
        if self.done_known.shape[1]:
            self.done_known[alive] = self.done_known[alive].any(axis=0)
        self._belief_dirty = True
        self.task_stats["syncs"] += 1
        if self.task_sync.sync_split and self.done_known.shape[1]:
            self._settle_owners(status, alive)

    def _settle_owners(self, status: np.ndarray, alive: np.ndarray) -> None:
        """Owner of every open task the team knows: the ACTIVE robot with the shortest path on the merged map."""
        head = int(alive[0])
        tx, ty = self.task_xy[:, 0], self.task_xy[:, 1]
        open_known = np.flatnonzero((self.beliefs[head, ty, tx] != self.UNKNOWN) & ~self.done_known[head])
        robots = np.flatnonzero(status == _ACTIVE)
        owner = np.full(len(self.task_xy), -1, dtype=np.int64)
        if robots.size and open_known.size:
            planning = self._planning_of(head)
            start = np.ascontiguousarray(self.agent_positions[robots])
            for k in open_known:
                goals = np.repeat(self.task_xy[k:k + 1], robots.size, axis=0).astype(np.int32)
                _, lengths = _fields.batch_astar(start, goals, planning)
                reach = np.flatnonzero(lengths > 1)
                if reach.size:
                    owner[k] = robots[reach[np.argmin(lengths[reach])]]          # argmin: the lowest index on a tie
        self.owner_known[alive] = owner
        self.task_stats["owned"] += float((owner >= 0).sum())
        self.task_stats["unowned"] += float(open_known.size - (owner >= 0).sum())
