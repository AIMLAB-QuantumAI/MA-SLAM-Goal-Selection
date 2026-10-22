"""Experimental, evaluation-only division of labour at encounters and pair rendezvous on top of ``TaskSyncEnv``.

Division of labour at an encounter (``RendezvousConfig.encounter_split``). Whenever robots that were in different
communication components are found in one component (checked at every exchange, ``_share``, i.e. at every micro-step;
the first exchange after reset is not an encounter), the component settles owners: for every open task it knows whose
owner it does not know or whose known owner is one of its members, the owner becomes, among the members that may take
tasks (ACTIVE and not on their way to a meeting), the one with the shortest A* path on the component's planning map
(ties: lower index; no owner if nobody has a path; a robot standing on the task cell is not a candidate). Tasks a robot
outside the component is known to own are left alone: that robot believes it owns them, unless it has given them up
when it set off for a meeting (below), which the component learns only from a robot holding that newer record. Until
then such a task stays blocked for the component (counted in ``stale_blocked``, component x task x decision). Every robot keeps, per task,
the owner it knows and when that was settled; inside a component the latest settlement wins. A robot is paired
(``TaskSyncEnv._assign``) only with tasks it owns and tasks it knows no owner of.

Pair rendezvous (``pair_period`` = P > 0, on top of the division of labour). At reset the robots are paired greedily by
the distance between their start cells (closest pair first; ties: lower indices). A pair agrees where to meet:
  - before the mission, at the midpoint of the two start cells (rounded; the map is unknown, so it may be a wall);
  - while the two are in one component, again at every exchange: the cell both know to be free that is closest to the
    midpoint between the centroids of the open tasks each of them owns (its own cell when it owns none); ties: lower y,
    then lower x. What holds when they part is the appointment.
P decisions after the pair was last together, both robots stop what they do and go there: each goes to the cell it can
reach on its own planning map that is closest to the meeting cell (ties: lower y, then lower x), and waits there.
Going is a state of the pair: both robots go from the same decision, wherever the other one is. When they set off, each
gives up the open tasks it owns: it records "no owner" for them as a new settlement, and the robots in its component at
that moment are told at once; others learn it as any settlement, from a robot that holds the newer record. While going
a robot is neither paired with tasks nor made an owner; rules A and B apply as to anyone (rule A may give it the policy's goal for
the rest of a decision; the next decision sends it to the meeting cell again).
The pair meets when the two, apart until then, are found in one communication component (directly or through other
robots), whether they were going or came across each other by chance; while they stay together the clock keeps
starting again, and both go back to work. A pair that has not met W decisions after it set off gives up and tries
again P decisions after it set off, at the same cell; with W = P it sets off again at once, so a pair that cannot meet
stays away from work for good. A pair whose robot is no longer ACTIVE is dissolved.

``rdv_stats`` counts encounters, owner settlements (task x settlement), attempts, meetings, failures and robot-decisions
spent going; ``rdv_log`` records, for every attempt, what each robot of the pair knew when it set off (for the design of
later measurements; nothing reads it here).

With both options off the class behaves exactly as ``TaskSyncEnv`` (tests/test_rendezvous.py). Like its base classes it
is for evaluating existing policies, not for training.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from env import DecisionOutcome, _Derived
from sim2d import comm as _comm
from sim2d import fields as _fields
from sim2d.faults import AgentStatus
from sim2d.tasks import TaskSyncEnv

_ACTIVE = int(AgentStatus.ACTIVE)
_SHUTDOWN = int(AgentStatus.SHUTDOWN)
_STAT_KEYS = ("encounters", "settled", "left_unowned", "attempts", "met_going", "met_by_chance", "gave_up", "going_decisions",
              "pairs_dissolved", "released", "stale_blocked")


@dataclass
class RendezvousConfig:
    encounter_split: bool = False    # settle owners whenever robots from different components meet
    pair_period: int = 0             # P: decisions after a pair last met at which both go to their meeting cell; 0: none
    pair_wait: int = -1              # W: decisions a pair keeps going before it gives up; -1: P // 2

    def __post_init__(self) -> None:
        if self.pair_period < 0:
            raise ValueError("pair_period must be non-negative")
        if self.pair_period > 0 and not self.encounter_split:
            raise ValueError("pair rendezvous settles owners when the pair meets: it needs encounter_split")
        if self.pair_period > 0 and self.wait < 1:
            raise ValueError("pair_wait must be at least 1 decision")

    @property
    def wait(self) -> int:
        return self.pair_period // 2 if self.pair_wait < 0 else self.pair_wait


def pair_by_distance(cells: np.ndarray) -> List[Tuple[int, int]]:
    """Greedy pairing, closest pair first (ties: lower first index, then lower second index). With an odd count the
    last robot stays alone."""
    n = len(cells)
    d = np.hypot(*(cells[:, None, :].astype(np.float64) - cells[None, :, :]).transpose(2, 0, 1))
    iu = np.triu_indices(n, 1)
    order = np.lexsort((iu[1], iu[0], d[iu]))
    used = np.zeros(n, dtype=bool)
    pairs = []
    for k in order:
        i, j = int(iu[0][k]), int(iu[1][k])
        if not used[i] and not used[j]:
            pairs.append((i, j))
            used[i] = used[j] = True
    return pairs


def closest_cell(mask: np.ndarray, target: Tuple[float, float]) -> Optional[Tuple[int, int]]:
    """The cell of ``mask`` (``bool[H, W]``) closest to ``target`` ``(x, y)``; ties: lower y, then lower x."""
    ys, xs = np.nonzero(mask)
    if ys.size == 0:
        return None
    d = (xs - target[0]) ** 2 + (ys - target[1]) ** 2
    k = np.lexsort((xs, ys, d))[0]
    return int(xs[k]), int(ys[k])


class RendezvousEnv(TaskSyncEnv):
    """See the module docstring."""

    def __init__(self, *args: Any, rendezvous: Optional[RendezvousConfig] = None, **kwargs: Any) -> None:
        self._rdv_ready = False
        super().__init__(*args, **kwargs)
        self.rdv = rendezvous if rendezvous is not None else RendezvousConfig()
        if self.rdv.encounter_split and (self.task_sync.sync_period > 0 or self.task_sync.sync_split):
            raise ValueError("encounter_split and the synchronisation oracle are separate conditions")
        n = self.num_agents
        self.owner_time = np.full((n, 0), -1, dtype=np.int64)
        self.rdv_stats: Dict[str, float] = {k: 0.0 for k in _STAT_KEYS}
        self.rdv_log: List[Dict[str, Any]] = []
        self.pairs: List[Tuple[int, int]] = []
        self.partner = np.full(n, -1, dtype=np.int64)
        self.meet_cell: Dict[int, Tuple[int, int]] = {}       # pair index -> agreed cell
        self.last_met = np.zeros(0, dtype=np.int64)           # per pair: decision of the last meeting
        self.due = np.zeros(0, dtype=np.int64)                # per pair: decision at which it sets off
        self.set_off = np.full(0, -1, dtype=np.int64)         # per pair: decision it set off, -1: at work
        self.pair_alive = np.zeros(0, dtype=bool)             # per pair: both robots ACTIVE
        self.together = np.zeros(0, dtype=bool)               # per pair: in one component at the last exchange
        self.open_attempt = np.full(0, -1, dtype=np.int64)    # per pair: index in rdv_log of the attempt under way
        self.known_at_meet = np.zeros((n, 0), dtype=bool)     # per robot: tasks it knew of at its pair's last meeting
        self._prev_comp: Optional[np.ndarray] = None
        self._clock = 0

    # ------------------------------------------------------------------ episode bookkeeping
    def reset(self, seed: Optional[int] = None, options: Optional[dict] = None):
        self._rdv_ready = False
        out = super().reset(seed=seed, options=options)
        n, m = self.num_agents, len(self.task_xy)
        self.owner_time = np.full((n, m), -1, dtype=np.int64)
        self.rdv_stats = {k: 0.0 for k in _STAT_KEYS}
        self.rdv_log = []
        self._prev_comp = None
        self._clock = 0
        self.pairs, self.partner, self.meet_cell = [], np.full(n, -1, dtype=np.int64), {}
        self.known_at_meet = np.zeros((n, m), dtype=bool)
        if self.rdv.pair_period > 0:
            self.pairs = pair_by_distance(self.agent_positions)
            for p, (i, j) in enumerate(self.pairs):
                self.partner[i], self.partner[j] = j, i
                mid = (self.agent_positions[i].astype(np.float64) + self.agent_positions[j]) / 2.0
                self.meet_cell[p] = (int(np.floor(mid[0] + 0.5)), int(np.floor(mid[1] + 0.5)))
        k = len(self.pairs)
        self.last_met = np.zeros(k, dtype=np.int64)
        self.due = np.full(k, self.rdv.pair_period, dtype=np.int64)
        self.set_off = np.full(k, -1, dtype=np.int64)
        self.pair_alive = np.ones(k, dtype=bool)
        self.together = np.zeros(k, dtype=bool)
        self.open_attempt = np.full(k, -1, dtype=np.int64)
        self._rdv_ready = True
        return out

    def step(self, actions: Sequence[Any]):
        obs, rewards, terminated, truncated, info = super().step(actions)
        info["rdv_stats"] = dict(self.rdv_stats)
        return obs, rewards, terminated, truncated, info

    # ------------------------------------------------------------------ owners
    def _honours_owners(self) -> bool:
        return self.rdv.encounter_split or super()._honours_owners()

    def _share(self, positions: np.ndarray, status: np.ndarray):
        comm_state, live = super()._share(positions, status)
        if not (self._rdv_ready and self.rdv.encounter_split):
            return comm_state, live
        comp = comm_state.component_id
        m = len(self.task_xy)
        for g in live:
            if g.size > 1 and m:                               # the latest known settlement of every task wins
                best = np.argmax(self.owner_time[g], axis=0)
                self.owner_known[g] = self.owner_known[g[best], np.arange(m)]
                self.owner_time[g] = self.owner_time[g[best], np.arange(m)]
        prev = self._prev_comp
        first = prev is None
        if not first:
            for g in live:
                before = prev[g]
                if g.size > 1 and np.unique(before[before >= 0]).size > 1:
                    self.rdv_stats["encounters"] += 1
                    if m:
                        self._settle(g, status)
        self._prev_comp = np.array(comp, copy=True)
        if self.pairs:
            if first:                                          # together at the start is not a meeting
                for p, (i, j) in enumerate(self.pairs):
                    self.together[p] = bool(comp[i] >= 0 and comp[i] == comp[j])
            self._meetings(comp, status)
        return comm_state, live

    def _settle(self, g: np.ndarray, status: np.ndarray) -> None:
        head = int(g[0])
        tx, ty = self.task_xy[:, 0], self.task_xy[:, 1]
        owner = self.owner_known[head]
        inside = np.isin(owner, g)
        todo = np.flatnonzero((self.beliefs[head, ty, tx] != self.UNKNOWN) & ~self.done_known[head] & ((owner < 0) | inside))
        robots = g[self._takes_tasks(status)[g]]                # not a robot on its way to a meeting: it could not take it
        if todo.size == 0:
            return
        self._clock += 1
        new = np.full(todo.size, -1, dtype=np.int64)
        if robots.size:
            planning = self._planning_of(head)
            start = np.ascontiguousarray(self.agent_positions[robots])
            for r, k in enumerate(todo):
                goals = np.repeat(self.task_xy[k:k + 1], robots.size, axis=0).astype(np.int32)
                _, lengths = _fields.batch_astar(start, goals, planning)
                reach = np.flatnonzero(lengths > 1)
                if reach.size:
                    new[r] = robots[reach[np.argmin(lengths[reach])]]          # argmin: the lowest index on a tie
        self.owner_known[np.ix_(g, todo)] = new[None, :]
        self.owner_time[np.ix_(g, todo)] = self._clock
        self.rdv_stats["settled"] += float((new >= 0).sum())
        self.rdv_stats["left_unowned"] += float((new < 0).sum())

    # ------------------------------------------------------------------ pairs
    def _meetings(self, comp: np.ndarray, status: np.ndarray) -> None:
        t = int(self.step_count)
        for p, (i, j) in enumerate(self.pairs):
            if not self.pair_alive[p]:
                continue
            if status[i] != _ACTIVE or status[j] != _ACTIVE:
                self.pair_alive[p] = False
                self.set_off[p] = -1
                self.rdv_stats["pairs_dissolved"] += 1
                continue
            together = bool(comp[i] >= 0 and comp[i] == comp[j])
            if together and not self.together[p]:                  # a meeting
                if self.set_off[p] >= 0:
                    self.rdv_stats["met_going"] += 1
                    self.rdv_log[self.open_attempt[p]]["met_after"] = t - int(self.set_off[p])
                else:
                    self.rdv_stats["met_by_chance"] += 1
                self.open_attempt[p] = -1
            if together:
                self._agree(p)
                self.last_met[p], self.due[p], self.set_off[p] = t, t + self.rdv.pair_period, -1
            self.together[p] = together

    def _agree(self, p: int) -> None:
        i, j = self.pairs[p]
        tx, ty = self.task_xy[:, 0], self.task_xy[:, 1]
        centres = []
        for r in (i, j):
            mine = np.flatnonzero((self.owner_known[r] == r) & ~self.done_known[r]) if len(self.task_xy) else np.zeros(0, int)
            centres.append((tx[mine].mean(), ty[mine].mean()) if mine.size else (float(self.agent_positions[r, 0]),
                                                                                 float(self.agent_positions[r, 1])))
        mid = ((centres[0][0] + centres[1][0]) / 2.0, (centres[0][1] + centres[1][1]) / 2.0)
        cell = closest_cell(self.beliefs[i] == self.FREE, mid)
        if cell is not None:
            self.meet_cell[p] = cell
        if len(self.task_xy):
            for r in (i, j):
                self.known_at_meet[r] = self.beliefs[r, ty, tx] != self.UNKNOWN

    def _going(self) -> np.ndarray:
        going = np.zeros(self.num_agents, dtype=bool)
        for p, (i, j) in enumerate(self.pairs):
            if self.set_off[p] >= 0:
                going[i] = going[j] = True
        return going

    def _takes_tasks(self, status: np.ndarray) -> np.ndarray:
        return super()._takes_tasks(status) & ~self._going()

    def _schedule(self, status: np.ndarray) -> None:
        """Start of a decision: pairs that are due set off, pairs that waited too long give up."""
        t = int(self.step_count)
        for p, (i, j) in enumerate(self.pairs):
            if not self.pair_alive[p]:
                continue
            if self.set_off[p] >= 0 and t - self.set_off[p] >= self.rdv.wait:
                self.rdv_stats["gave_up"] += 1
                self.rdv_log[self.open_attempt[p]]["gave_up"] = True
                self.open_attempt[p] = -1
                self.due[p] = int(self.set_off[p]) + self.rdv.pair_period
                self.set_off[p] = -1
            if self.set_off[p] < 0 and t >= self.due[p]:
                self.set_off[p] = t
                self.rdv_stats["attempts"] += 1
                self.open_attempt[p] = len(self.rdv_log)
                self.rdv_log.append(self._log_attempt(p, t))
                self._release(p, status)

    def _release(self, p: int, status: np.ndarray) -> None:
        """The two robots of a pair that sets off give up the open tasks they own (a new settlement: no owner), and the
        members of their components at this moment learn it."""
        if not len(self.task_xy):
            return
        cfg = self.comm_config if self.comm_config is not None else _comm.CommConfig(enabled=False)
        comp = _comm.comm_graph(self.agent_positions, status, cfg, self.gt_map).component_id
        for r in self.pairs[p]:
            mine = np.flatnonzero((self.owner_known[r] == r) & ~self.done_known[r])
            if mine.size == 0:
                continue
            self._clock += 1
            told = np.flatnonzero(comp == comp[r]) if comp[r] >= 0 else np.array([r])
            self.owner_known[np.ix_(told, mine)] = -1
            self.owner_time[np.ix_(told, mine)] = self._clock
            self.rdv_stats["released"] += float(mine.size)

    def _log_attempt(self, p: int, t: int) -> Dict[str, Any]:
        i, j = self.pairs[p]
        entry: Dict[str, Any] = {"pair": p, "step": t, "since_met": t - int(self.last_met[p]), "cell": list(self.meet_cell[p])}
        if len(self.task_xy):
            tx, ty = self.task_xy[:, 0], self.task_xy[:, 1]
            for name, r in (("a", i), ("b", j)):
                known = self.beliefs[r, ty, tx] != self.UNKNOWN
                mine = (self.owner_known[r] == r) & ~self.done_known[r]
                entry[name] = {"robot": int(r), "new_known": int((known & ~self.known_at_meet[r]).sum()),
                               "new_open": int((known & ~self.known_at_meet[r] & ~self.done_known[r]).sum()),
                               "owned_open": int(mine.sum()),
                               "owned_done_elsewhere": int((mine & self.task_done).sum()),    # the truth: analysis only
                               "unowned_open": int((known & ~self.done_known[r] & (self.owner_known[r] < 0)).sum()),
                               "dist": float(np.hypot(*(self.agent_positions[r] - np.asarray(self.meet_cell[p]))))}
        return entry

    def _count_stale(self, status: np.ndarray) -> None:
        """Open tasks a component knows of whose known owner is a robot outside it that no longer claims them (it gave
        them up when it set off): blocked for the component until it learns of that. Statistics only."""
        if not len(self.task_xy):
            return
        cfg = self.comm_config if self.comm_config is not None else _comm.CommConfig(enabled=False)
        comp = _comm.comm_graph(self.agent_positions, status, cfg, self.gt_map).component_id
        tx, ty = self.task_xy[:, 0], self.task_xy[:, 1]
        claims = self.owner_known[np.arange(self.num_agents)[:, None], np.arange(len(self.task_xy))[None, :]]
        for c in np.unique(comp[comp >= 0]):
            g = np.flatnonzero(comp == c)
            head = int(g[0])
            owner = self.owner_known[head]
            open_known = (self.beliefs[head, ty, tx] != self.UNKNOWN) & ~self.done_known[head]
            outside = (owner >= 0) & ~np.isin(owner, g)
            stale = np.zeros(len(self.task_xy), dtype=bool)
            stale[outside] = claims[owner[outside], np.flatnonzero(outside)] != owner[outside]
            self.rdv_stats["stale_blocked"] += float((open_known & stale).sum())

    def _plan_decision(self, valid: np.ndarray, goal_xy: np.ndarray, d: _Derived) -> Tuple[Any, np.ndarray]:
        if not self.pairs:
            return super()._plan_decision(valid, goal_xy, d)
        status = np.array(self._status_array(), copy=True)
        self._schedule(status)
        self._count_stale(status)
        going = np.flatnonzero(self._going() & (status == _ACTIVE))
        if going.size == 0:
            return super()._plan_decision(valid, goal_xy, d)
        v, g = valid.copy(), np.array(goal_xy, copy=True)
        for r in going:
            p = next(k for k, pr in enumerate(self.pairs) if r in pr)
            planning = self._planning_of(int(r))
            reach = np.isfinite(_fields.bfs_distance_field(planning, self.agent_positions[r:r + 1].astype(np.int32)))
            cell = closest_cell(reach, self.meet_cell[p])
            v[r] = True
            g[r] = cell if cell is not None else self.agent_positions[r]
        self.rdv_stats["going_decisions"] += float(going.size)
        return super()._plan_decision(v, g, d)
