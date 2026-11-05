"""Experimental, evaluation-only decentralised coordination on top of ``ComponentMapEnv``.

Two rules let the robots settle conflicts themselves while they move, instead of a central arbiter that sees every
next move and rejects both sides of a clash:

  rule A, goal yielding: two robots whose goals lie within ``yield_radius`` cells of each other and that know each
    other keep only one goal. The robot with the shorter remaining path keeps it (ties: lower index); the other ends
    its current plan at once and chooses a new goal (the policy, through ``reselect_fn``) with every cell within
    ``yield_radius`` of the kept goals it knows taken out of its action mask.
  rule B, passage priority: before every micro-step the robots that know each other order themselves by remaining
    path length (shorter first, ties by index) and claim their next cells in that order. A lower robot does not step
    into a cell a higher robot will hold after this micro-step, nor into one of the next ``lookahead`` cells of a
    higher robot's path (it waits outside instead of entering the passage). When a higher robot needs the cell a lower
    robot stands on, the lower robot moves on along its own path if it can, otherwise it backs off to a free
    neighbouring cell (priority inheritance, recursively); if it cannot, the higher robot waits. Passages: when the
    next ``corridor_horizon`` cells of two paths share cells that the two robots would cross in opposite directions
    (head-on, e.g. a corridor), the lower robot does not step onto the shared stretch and waits outside it; if it is
    already on the stretch when it learns of the higher robot, it retreats at once instead of waiting to be pushed. A
    robot that gives way (pushed or retreating) steps first to a free cell off the other robot's coming path, else
    away from it. The earlier a robot learns of the other one (a relay), the earlier it waits or retreats.

What a robot knows. Goals and paths travel only by communication: a robot knows the plan of every robot in its
communication component (``sim2d.comm.comm_graph``, multi-hop through every robot that still communicates, an
ACTUATOR_FAILED one included). Body detection (``ComponentMapEnv._detects``: lidar radius, unobstructed line) reveals
only where another robot stands; such a robot's cell is treated as occupied, nothing more. Robots that neither
communicate nor see each other ignore each other, and the move resolver of the base class (unchanged) is then the
physics that stops them. Both rules are symmetric functions of what the members of a component share, so every member
reaches the same result; the code computes each component on its own, from its members' data only. With communication
disabled the whole team is one component (the ideal-communication condition of the team-map experiments).

Motion. The base grid loop proposes ``path[micro + 1]`` whatever happened before, so a robot that was blocked jumps
ahead along its path afterwards. Waiting is meaningless with that, so this class keeps a pointer on each path and moves
one cell at a time; a robot that left its path (backing off) replans to its goal. ``CoordinationConfig.legacy_motion``
with both rules off keeps the base loop unchanged (for checking against ``ComponentMapEnv``).

Statistics of the rules (yields, re-selections, waits, back-offs, how many of those relied on an ACTUATOR_FAILED robot
being in the communication graph) are reported in ``info["coord_stats"]`` at the end of an episode. For inspection,
``event_log`` lists every rule event (who gave way to whom, at which step and micro-step, whether a relay was needed)
and ``frame_hook(env, micro)``, if set, is called after every micro-step (mock-ups, notebooks/05_simul_mockup.ipynb).
Neither changes what the robots do.

Goal oracle (``CoordinationConfig.goal_oracle``, off by default; a reference condition for measurements, not something
robots could do). Rule A is then decided over the whole team instead of inside each communication component: every
robot that follows a path is taken to know the goal cell, the remaining path length and the index of every other such
robot, in range or not. Nothing else crosses a component: beliefs, ``known_failed``, positions, paths, observations,
masks and rule B stay as they are, and a robot that yields chooses its new goal from the mask and the observation of
its own component, less the cells around the goals the team keeps. Yields between robots of different components are
counted in ``coord_stats["oracle_yields"]`` (and not as relay yields).

Scope: like ``ComponentMapEnv`` (local observation, grid backend, KNN neighbours, no relay policy). Rewards of the
decision are computed before the rules act (a re-selected goal does not change them): this class is for evaluating
existing policies, not for training.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from env import DecisionOutcome
from sim2d import comm as _comm
from sim2d import fields as _fields
from sim2d import kernels as _kernels
from sim2d.component_maps import ComponentMapEnv
from sim2d.faults import AgentStatus

_ACTIVE = int(AgentStatus.ACTIVE)
_ACTUATOR_FAILED = int(AgentStatus.ACTUATOR_FAILED)
_SHUTDOWN = int(AgentStatus.SHUTDOWN)
_STEPS4 = ((1, 0), (-1, 0), (0, 1), (0, -1))

ReselectFn = Callable[[np.ndarray, np.ndarray, Optional[np.ndarray]], np.ndarray]


@dataclass
class CoordinationConfig:
    goal_yield: bool = True          # rule A
    passage_priority: bool = True    # rule B
    yield_radius: float = 5.0        # cells; two goals this close conflict (rule A)
    lookahead: int = 3               # cells of a higher robot's path a lower robot will not enter (rule B)
    corridor_horizon: int = 15       # cells of two paths compared for a head-on stretch (rule B)
    max_reselect: int = 2            # new goals a robot may take within one decision before it just stays
    safety_distance: int = 0         # cells (Chebyshev); a lower robot does not close in on a higher one within it (rule B)
    legacy_motion: bool = False      # with both rules off: the base grid loop, unchanged
    tiebreak_only: bool = False      # control, rules off: of the robots proposing one cell only the lowest index goes on.
                                     # It reads every robot's proposal (a central tie-break, not a decentralised rule)
    goal_oracle: bool = False        # reference: rule A sees the goals of the whole team, not only of the component

    def __post_init__(self) -> None:
        if min(self.yield_radius, self.lookahead, self.max_reselect, self.corridor_horizon, self.safety_distance) < 0:
            raise ValueError("yield_radius, lookahead, max_reselect, corridor_horizon and safety_distance must be non-negative")
        if self.legacy_motion and (self.goal_yield or self.passage_priority or self.tiebreak_only):
            raise ValueError("legacy_motion only applies with both rules off and no tie-break")
        if self.tiebreak_only and (self.goal_yield or self.passage_priority):
            raise ValueError("tiebreak_only is a control for the rules-off condition")
        if self.goal_oracle and not self.goal_yield:
            raise ValueError("goal_oracle extends rule A: it needs goal_yield")


_STAT_KEYS = ("yields", "yield_exhausted", "reselects", "reselect_none", "yield_dist_sum", "waits", "pushes", "backoffs", "retreats",
              "spacings", "relay_spacings", "tiebreaks",
              "relay_yields", "relay_waits", "relay_pushes", "relay_retreats", "unknown_contacts")


class CoordinatedEnv(ComponentMapEnv):
    """See the module docstring. ``reselect_fn(obs, mask, aux) -> flat actions`` chooses the new goals of rule A; without
    it a robot takes the masked cell of highest information gain (nearest first on ties)."""

    last_coord_stats: Dict[str, float] = {}

    def __init__(self, *args: Any, coordination: Optional[CoordinationConfig] = None, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.coord = coordination if coordination is not None else CoordinationConfig()
        self.reselect_fn: Optional[ReselectFn] = None
        self.frame_hook: Optional[Callable[["CoordinatedEnv", int], None]] = None
        self.event_log: List[Dict[str, Any]] = []
        self._micro = -1
        self.coord_stats: Dict[str, float] = self._zero_stats()
        self._plans: List[Optional[np.ndarray]] = [None] * self.num_agents
        self._ptr = np.zeros(self.num_agents, dtype=np.int64)

    # ------------------------------------------------------------------ episode bookkeeping
    def _zero_stats(self) -> Dict[str, float]:
        keys = _STAT_KEYS + ("oracle_yields",) if self.coord.goal_oracle else _STAT_KEYS
        return {k: 0.0 for k in keys}

    def reset(self, seed: Optional[int] = None, options: Optional[dict] = None):
        self.coord_stats = self._zero_stats()
        self.event_log = []
        return super().reset(seed=seed, options=options)

    def _log(self, kind: str, a: int, b: int, relay: bool, **extra: Any) -> None:
        self.event_log.append({"step": int(self.step_count), "micro": int(self._micro), "kind": kind, "a": int(a), "b": int(b),
                               "relay": bool(relay), **extra})

    def step(self, actions: Sequence[Any]):
        obs, rewards, terminated, truncated, info = super().step(actions)
        info["coord_stats"] = dict(self.coord_stats)
        if terminated or truncated:
            type(self).last_coord_stats = dict(self.coord_stats)
        return obs, rewards, terminated, truncated, info

    # ------------------------------------------------------------------ what each robot knows
    def _groups_now(self, pos: np.ndarray, status: np.ndarray):
        """Communication components of this instant (they exchange maps and plans first) and, per component, the
        cells of robots outside it that a member detects. Also the components the graph would have without the
        ACTUATOR_FAILED robots, to tell which coordination needed one of them as a relay."""
        _, live = self._share(pos, status)
        comp = np.full(self.num_agents, -1, dtype=np.int64)
        for gi, g in enumerate(live):
            comp[g] = gi
        bodies: List[set] = []
        for g in live:
            seen = set()
            for j in np.flatnonzero(comp != comp[g[0]]):
                if any(self._detects(pos, int(m), int(j)) for m in g if status[m] != _SHUTDOWN):
                    seen.add((int(pos[j, 0]), int(pos[j, 1])))
            bodies.append(seen)
        no_relay = np.array(status, dtype=np.int8, copy=True)
        no_relay[no_relay == _ACTUATOR_FAILED] = _SHUTDOWN
        cfg = self.comm_config if self.comm_config is not None else _comm.CommConfig(enabled=False)
        comp_wo = _comm.comm_graph(pos, no_relay, cfg, self.gt_map).component_id
        return live, comp, bodies, comp_wo

    def _relay_needed(self, comp_wo: np.ndarray, i: int, j: int) -> bool:
        return comp_wo[i] < 0 or comp_wo[i] != comp_wo[j]

    def _planning_of(self, i: int) -> np.ndarray:
        planning = self.beliefs[i].copy()
        planning[self.known_failed[i]] = self.OCCUPIED
        return planning

    # ------------------------------------------------------------------ plans
    def _remaining(self, i: int) -> int:
        p = self._plans[i]
        return 0 if p is None else int(len(p) - 1 - self._ptr[i])

    def _following(self, i: int, status: np.ndarray) -> bool:
        return status[i] == _ACTIVE and self._plans[i] is not None and self._remaining(i) > 0

    def _goal(self, i: int) -> Tuple[int, int]:
        p = self._plans[i]
        return int(p[-1, 0]), int(p[-1, 1])

    def _replan(self, i: int, goal: Tuple[int, int]) -> None:
        found, lengths = _fields.batch_astar(self.agent_positions[i:i + 1], np.array([goal], dtype=np.int32),
                                             self._planning_of(i))
        self._plans[i] = found[0, :lengths[0]].copy() if lengths[0] > 1 else None
        self._ptr[i] = 0

    # ------------------------------------------------------------------ rule A
    def _reselect(self, ids: List[int], exclusions: Dict[int, List[Tuple[int, int]]]) -> None:
        d = self._ensure_derived()
        window, half = self.local_window, self.local_window // 2
        ys, xs = np.divmod(np.arange(window * window), window)
        masks = d.masks[ids].copy()
        for r, i in enumerate(ids):
            gx, gy = xs + int(self.agent_positions[i, 0]) - half, ys + int(self.agent_positions[i, 1]) - half
            for (cx, cy) in exclusions[i]:
                masks[r] &= (gx - cx) ** 2 + (gy - cy) ** 2 > self.coord.yield_radius ** 2
            masks[r, half * window + half] = False          # staying is not a new goal
        has = masks.any(axis=1)
        chosen = np.full(len(ids), -1, dtype=np.int64)
        if has.any():
            rows = np.flatnonzero(has)
            if self.reselect_fn is not None:
                obs = self._get_obs()
                aux = d.aux[[ids[r] for r in rows]] if d.aux is not None else None
                chosen[rows] = np.asarray(self.reselect_fn(obs[[ids[r] for r in rows]], masks[rows], aux), dtype=np.int64)
            else:
                for r in rows:
                    i = ids[r]
                    gi = int(self._agent_group[i])
                    ig = self._belief_ig[self._groups[gi][0]] if gi >= 0 else self._ig_map
                    cand = np.flatnonzero(masks[r])
                    gx, gy = xs[cand] + int(self.agent_positions[i, 0]) - half, ys[cand] + int(self.agent_positions[i, 1]) - half
                    gain = ig[gy, gx].astype(np.float64)
                    dist = np.hypot(xs[cand] - half, ys[cand] - half)
                    chosen[r] = int(cand[np.lexsort((dist, -gain))[0]])
        for r, i in enumerate(ids):
            if chosen[r] < 0 or not masks[r, chosen[r]]:
                self._plans[i] = None                                    # nothing allowed left: stays this decision
                self.coord_stats["reselect_none"] += 1
                continue
            gx, gy = _kernels.crop_to_global(self.agent_positions[i], int(chosen[r]), window)
            self._replan(i, (int(gx), int(gy)))
            self.coord_stats["reselects"] += 1

    def _goal_yield(self, live, comp, comp_wo, status, reselected: np.ndarray) -> None:
        r2 = self.coord.yield_radius ** 2
        if self.coord.goal_oracle and len(live) > 1:
            live = [np.concatenate(live)]                    # the oracle: one group for this rule, whatever the graph says
        for g in live:
            claimants = [int(i) for i in g if self._following(int(i), status)]
            if len(claimants) < 2:
                continue
            kept: List[int] = []
            yielders: List[int] = []
            exclusions: Dict[int, List[Tuple[int, int]]] = {}
            for i in sorted(claimants, key=lambda a: (self._remaining(a), a)):
                gi = self._goal(i)
                rivals = [j for j in kept if (self._goal(j)[0] - gi[0]) ** 2 + (self._goal(j)[1] - gi[1]) ** 2 <= r2]
                if not rivals:
                    kept.append(i)
                    continue
                j = rivals[0]
                if reselected[i] >= self.coord.max_reselect:
                    self._plans[i] = None                    # out of re-selections this decision: it stays
                    self.coord_stats["yield_exhausted"] += 1
                    continue
                across = bool(comp[i] != comp[j])            # only with the oracle: the two are not in one component
                relay = not across and self._relay_needed(comp_wo, i, j)
                if across:
                    self._log("yield", i, j, relay, goal=list(gi), oracle=True)
                    self.coord_stats["oracle_yields"] += 1
                else:
                    self._log("yield", i, j, relay, goal=list(gi))
                self.coord_stats["yields"] += 1
                # a statistic only: with the oracle it reads the cell of a robot the yielding one does not know of
                self.coord_stats["yield_dist_sum"] += float(np.hypot(*(self.agent_positions[i] - self.agent_positions[j])))
                self.coord_stats["relay_yields"] += float(relay)
                reselected[i] += 1
                yielders.append(i)
            for i in yielders:                               # every goal the component keeps, not only the ones ranked before i
                exclusions[i] = [self._goal(k) for k in kept]
            if yielders:
                self._reselect(yielders, exclusions)

    # ------------------------------------------------------------------ rule B
    def _passage(self, g: np.ndarray, bodies: set, comp_wo, status) -> Dict[int, Tuple[int, int]]:
        """Targets of this micro-step for the ACTIVE members of one component (priority inheritance)."""
        pos = self.agent_positions
        members = [int(i) for i in g if status[i] == _ACTIVE]
        rank = {i: r for r, i in enumerate(sorted(members, key=lambda a: (0 if self._following(a, status) else 1,
                                                                          self._remaining(a), a)))}
        cur = {i: (int(pos[i, 0]), int(pos[i, 1])) for i in g}
        occupant = {c: i for i, c in cur.items()}
        want = {}
        for i in members:
            if self._following(i, status):
                nxt = self._plans[i][self._ptr[i] + 1]
                want[i] = (int(nxt[0]), int(nxt[1]))
        future: Dict[Tuple[int, int], int] = {}          # cell -> best rank of a robot that will pass it soon
        for i in members:
            if i in want:
                p, k = self._plans[i], int(self._ptr[i])
                for c in p[k + 1:k + 1 + self.coord.lookahead]:
                    c = (int(c[0]), int(c[1]))
                    future[c] = min(future.get(c, 1 << 30), rank[i])
        by_rank = {r: i for i, r in rank.items()}
        # head-on stretches: a lower robot whose next cell lies on a stretch it shares with a higher robot's coming path
        # in the opposite direction waits outside the stretch
        upcoming = {}
        for i in want:
            p, k = self._plans[i], int(self._ptr[i])
            upcoming[i] = [(int(c[0]), int(c[1])) for c in p[k + 1:k + 1 + self.coord.corridor_horizon]]
        head_on: Dict[int, int] = {}
        inside: Dict[int, bool] = {}
        for i in want:
            for j in sorted(want, key=lambda m: rank[m]):
                if rank[j] >= rank[i]:
                    break
                where = {c: t for t, c in enumerate(upcoming[j])}
                where.setdefault(cur[j], -1)
                shared = [where[c] for c in [cur[i]] + upcoming[i] if c in where]
                if len(shared) >= 2 and shared[0] > shared[-1] and want[i] in where:
                    head_on[i] = j
                    inside[i] = cur[i] in where
                    break
        coming = {j: set(upcoming.get(j, [])) for j in members}
        target: Dict[int, Tuple[int, int]] = {}
        on_stack: set = set()                            # robots whose cell is being negotiated (a push cycle stops here)
        reserved: Dict[Tuple[int, int], int] = {}
        planning_cache: Dict[int, np.ndarray] = {}

        def free_cell(a: int, c: Tuple[int, int]) -> bool:
            if a not in planning_cache:
                planning_cache[a] = self._planning_of(a)
            h, w = planning_cache[a].shape
            return 0 <= c[0] < w and 0 <= c[1] < h and planning_cache[a][c[1], c[0]] == self.FREE and c not in bodies

        def blame(a: int, b: int, key: str) -> None:
            relay = self._relay_needed(comp_wo, a, b)
            self.coord_stats[key] += 1
            self.coord_stats["relay_" + key] += float(relay)
            self._log(key[:-1] if key.endswith("s") else key, a, b, relay)

        def spacing(p: Tuple[int, int], q: Tuple[int, int]) -> int:
            return max(abs(p[0] - q[0]), abs(p[1] - q[1]))

        def aside(a: int, threat: int) -> List[Tuple[int, int]]:
            """Free neighbouring cells of ``a``: off the threat's coming path first, then farther from it."""
            tx, ty = cur[threat]
            cells = [(cur[a][0] + dx, cur[a][1] + dy) for dx, dy in _STEPS4]
            cells = [c for c in cells if c != cur[threat] and free_cell(a, c)]
            cells.sort(key=lambda c: (c in coming.get(threat, ()), -((c[0] - tx) ** 2 + (c[1] - ty) ** 2)))
            return cells

        def settle(a: int, parent: Optional[int], retreat_from: Optional[int] = None) -> bool:
            on_stack.add(a)
            try:
                return _settle(a, parent, retreat_from)
            finally:
                on_stack.discard(a)

        def _settle(a: int, parent: Optional[int], retreat_from: Optional[int] = None) -> bool:
            cands: List[Tuple[int, int]] = []
            if retreat_from is not None:                 # on a head-on stretch: get out of the higher robot's way now
                cands = aside(a, retreat_from)
            else:
                if a in want:
                    cands.append(want[a])
                if parent is not None:                   # pushed: move along, else step aside
                    cands += [c for c in aside(a, parent) if c not in cands]
            for c in cands:
                own = c == want.get(a)                  # the next cell of its own path (a refusal there is a wait)
                if parent is not None and c == cur[parent]:
                    continue
                if c in bodies or not free_cell(a, c):
                    continue                             # a detected outsider, a known failed robot or a wall
                if c in reserved and reserved[c] != a:
                    if own:
                        blame(a, reserved[c], "waits")
                    continue
                if parent is None and own and a in head_on:
                    blame(a, head_on[a], "waits")
                    continue                             # a higher robot comes the other way through this stretch
                if parent is None and own and self.coord.safety_distance > 0:
                    near = [j for j in target if rank[j] < rank[a] and spacing(c, target[j]) <= self.coord.safety_distance
                            and spacing(c, target[j]) < spacing(cur[a], target[j])]
                    if near:
                        blame(a, near[0], "spacings")
                        continue                         # it would close in on a higher robot within the safety distance
                if parent is None and own and c in future and future[c] < rank[a]:
                    blame(a, by_rank[future[c]], "waits")
                    continue                             # a higher robot will pass here soon: wait outside
                k = occupant.get(c)
                if k is not None and k != a:
                    if status[k] != _ACTIVE:
                        continue
                    if k in on_stack:
                        if own:
                            blame(a, k, "waits")
                        continue                         # a cycle of pushes: the cell stays taken
                    if k in target:
                        if target[k] == c or target[k] == cur[a]:
                            if own:
                                blame(a, k, "waits")
                            continue                     # it stays there, or we would swap
                    else:
                        reserved[c] = a
                        if not settle(k, a):
                            del reserved[c]
                            if own:
                                blame(a, k, "waits")
                            continue
                        if target[k] != want.get(k):         # it was moved off its own plan (or had none)
                            blame(a, k, "pushes")
                            if k in want:
                                self.coord_stats["backoffs"] += 1
                                self._log("backoff", k, a, self._relay_needed(comp_wo, k, a))
                reserved[c] = a
                target[a] = c
                return True
            target[a] = cur[a]
            reserved[cur[a]] = a
            return parent is None

        for a in sorted(members, key=lambda m: rank[m]):
            if a in target:
                continue
            if inside.get(a):
                settle(a, None, retreat_from=head_on[a])
                if target[a] != cur[a]:
                    blame(a, head_on[a], "retreats")
                continue
            settle(a, None)
        return target

    # ------------------------------------------------------------------ the micro-step loop
    def _execute_grid(self, paths: np.ndarray, path_len: np.ndarray, rewards: np.ndarray) -> DecisionOutcome:
        c = self.coord
        if c.legacy_motion:
            return super()._execute_grid(paths, path_len, rewards)
        n = self.num_agents
        cfg = self.reward_config
        moved_counts = np.zeros(n, dtype=np.int32)
        aborted = np.zeros(n, dtype=bool)
        discovery_share = np.zeros(n, dtype=np.float32)
        path_idx = np.zeros(n, dtype=np.int32)
        outcome = DecisionOutcome(moved_counts, path_idx, discovery_share)
        for i in range(n):
            self._plans[i] = paths[i, :path_len[i]].copy() if path_len[i] > 1 else None
        self._ptr[:] = 0
        reselected = np.zeros(n, dtype=np.int64)
        offpath = np.zeros(n, dtype=bool)

        for micro in range(self.max_travel_per_decision):
            self._micro = micro
            t0 = self._t0()
            status = np.array(self._status_array(), copy=True)
            immobile = ~self._capability_mask("can_move", status == _ACTIVE)
            for i in np.flatnonzero(aborted | immobile):
                self._plans[i] = None
            for i in np.flatnonzero(offpath & ~immobile):
                if self._plans[i] is not None:
                    self._replan(int(i), self._goal(int(i)))
            offpath[:] = False

            cur = self.agent_positions.copy()
            prop = cur.copy()
            if c.goal_yield or c.passage_priority:
                live, comp, bodies, comp_wo = self._groups_now(cur, status)
            if c.goal_yield:
                self._goal_yield(live, comp, comp_wo, status, reselected)
            if c.passage_priority:
                for gi, g in enumerate(live):
                    for a, t in self._passage(g, bodies[gi], comp_wo, status).items():
                        prop[a] = t
            else:
                for a in range(n):
                    if self._following(a, status):
                        prop[a] = self._plans[a][self._ptr[a] + 1]
                if c.tiebreak_only:                      # control: one winner per proposed cell, the lowest index
                    taken = set()
                    for a in range(n):
                        if (prop[a] != cur[a]).any():
                            cell = (int(prop[a, 0]), int(prop[a, 1]))
                            if cell in taken:
                                prop[a] = cur[a]
                                self.coord_stats["tiebreaks"] += 1
                                continue
                            taken.add(cell)

            accepted, reason, partner = _kernels.resolve_moves(
                cur, prop, self.gt_map, immobile, self.dyn_occupied, bool(self.strict_moves or immobile.any())
            )
            moving = (prop != cur).any(axis=1)
            rejected = moving & ~accepted
            moved = moving & accepted
            outcome.collisions += int(rejected.sum())
            agent_hits = rejected & (reason >= 2) & (reason <= 4)
            self.coord_stats["unknown_contacts"] += float(agent_hits.sum())
            self._account_collisions(cur, prop, rejected, reason, partner, rewards, aborted, outcome)
            self.agent_positions[moved] = prop[moved]
            rewards[moved] += cfg.travel_cost
            moved_counts[moved] += 1
            for a in np.flatnonzero(moved):
                p = self._plans[a]
                if p is not None and self._ptr[a] + 1 < len(p) and (p[self._ptr[a] + 1] == prop[a]).all():
                    self._ptr[a] += 1
                else:
                    offpath[a] = True
                path_idx[a] = self._ptr[a]
            t0 = self._tick("moves", t0)

            status = self._status_array()
            senses = self._capability_mask("can_sense", status != _SHUTDOWN)
            sensing = moved & senses
            if micro == 0:
                # same rule as env._execute_grid: a robot that cannot move sweeps once, and only if it can sense
                sensing |= ~self._capability_mask("can_move", status == _ACTIVE) & senses
            sweepers = np.flatnonzero(sensing)
            if sweepers.size:
                new_free, new_obs = self._sense(sweepers, rewards, discovery_share)
                outcome.new_free += new_free
                outcome.new_obstacles += new_obs
            t0 = self._tick("lidar", t0)
            if self.frame_hook is not None:
                self.frame_hook(self, micro)
        return outcome
