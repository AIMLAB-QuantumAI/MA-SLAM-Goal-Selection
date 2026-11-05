"""Component-local exploration; opt-in training contract is enforced by train.py.

``MultiAgentExplorationEnv`` keeps one ``global_map`` for the whole team whatever the communication graph says
(docs/research/report/008 section 2.1). ``ComponentMapEnv`` gives every robot its own belief map instead:

  - a lidar sweep reveals cells that are unknown in the *robot's own* belief and writes them there;
  - the robots of one communication component (``sim2d.comm.comm_graph``: range, optional line of sight) merge their
    beliefs; robots of different components do not exchange anything. Components are recomputed from the current
    cells and statuses at every micro-step of a decision, so a robot that walks out of range stops sharing at that
    micro-step and two robots that come into range merge then;
  - masks, information gain, the frontier hint, A* paths and the local observation of a robot are computed from the
    belief of its component;
  - where failed robots stand is knowledge too (``known_failed``, per robot, merged like the map). A robot knows the
    cell of a failed robot when the two were in one component at the moment it failed, when an ACTUATOR_FAILED robot
    is in its component (it reports itself), or when it detects the body: the failed robot stands within lidar radius
    of a cell the robot occupies, with an unobstructed line between the two cells on the ground truth. Detection is
    evaluated at every micro-step position. Planning maps, observations and masks use this knowledge; a robot can
    therefore plan through a wreck it has not learned about, and the move resolver, which keeps the physical truth
    (``dyn_occupied``), stops it there. A robot of another component takes a goal cell out of a mask only when a
    member detects it in the same way. With communication off all of this is global, as in the base class;
  - an ACTUATOR_FAILED robot stays a node of the graph (it cannot move but still senses and relays), so it keeps its
    belief merged with whoever is in range and can bridge two groups; a SHUTDOWN robot leaves the graph and its belief
    is frozen: whatever it had not passed on is lost.

``global_map`` is the union of the beliefs of the robots that are not SHUTDOWN ("what the surviving robots hold
between them"); coverage, the team reward term and termination are computed from it as in the base class, so coverage
can drop when a robot that held unshared cells shuts down. ``info`` additionally reports ``coverage_largest`` (the
belief of the largest component) and ``coverage_best``.

Scope: local observation mode, grid backend, no relay policy. With communication off (one component) every observation,
mask, path and reward equals the base class (tests/test_component_maps.py). The frontier-utility reward term reads the
gain map of ``global_map`` (not of the component). The opt-in train.py component variant requires that coefficient
to be explicitly zero. Shared team reward/coverage remain training/observer quantities, not policy observations.
External-map scoring uses the source evaluation_mask for union, largest and best component coverage.

``delivery_mode`` (default ``"instant"``, everything above)
-----------------------------------------------------------
Everything above describes ``delivery_mode="instant"``: being in one component *is* holding one map, merged in full at
every micro-step. ``delivery_mode="transport"`` keeps the connectivity model (``comm_graph``) and the failed-robot
knowledge (``known_failed``) exactly as they are and changes only *what gets merged when*:

  - a lidar sweep writes into the sweeping robot's **own** belief only, and the cells it reveals are appended to that
    robot's own-discovery log. Discovery credit is per robot, since nothing is shared in the same breath any more;
  - the log is what travels. For every ordered pair of robots in one component, the entries of the sender's log that
    have not gone to that receiver yet are enqueued as a ``MAP_DELTA`` on a :class:`sim2d.comm.CommTransport` whose
    adjacency is the component graph restricted to radio endpoints and whose ``forwarding_enabled`` is
    :func:`sim2d.comm.can_forward`. A receiver's belief takes a cell only once ``apply_delivered()`` hands the
    message over -- a route that needs a hop through a robot with ``forward_enabled=False`` never arrives;
  - only own-sensed cells enter a robot's log. A receiver never re-announces what it was told, so a third party's
    cells reach it through the transport's relay path and nowhere else -- which is what makes ``forward_enabled`` the
    single thing that differs between the two arms of a radio-only contrast;
  - per-robot beliefs mean every non-SHUTDOWN robot is its own belief group: masks, gain, A* path and observation come
    from its own belief. ``info["num_components"]`` keeps reporting the communication components, and
    ``coverage_largest`` / ``coverage_best`` keep their meaning of "what that component holds between them" by taking
    the union of the member beliefs (in ``"instant"`` mode the members share one belief, so the union is that belief
    and the figure is unchanged).

Transport mode is an instrument for small, focused causal contrasts, not a training setting: it sweeps and builds
observations per robot and enqueues one message per ordered in-component pair, so its cost grows with the square of
the fleet.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from env import MultiAgentExplorationEnv, _Derived, _apply_discovery
from sim2d import comm as _comm
from sim2d import fields as _fields
from sim2d import kernels as _kernels
from sim2d import knn as _knn
from sim2d.faults import AgentStatus, FaultCapabilities

_ACTIVE = int(AgentStatus.ACTIVE)
_ACTUATOR_FAILED = int(AgentStatus.ACTUATOR_FAILED)
_SHUTDOWN = int(AgentStatus.SHUTDOWN)

DELIVERY_MODES = ("instant", "transport")

_CAP_SENSE = FaultCapabilities.FIELDS.index("can_sense")
_CAP_EXPORT = FaultCapabilities.FIELDS.index("can_export_storage")
_CAP_ENDPOINT = FaultCapabilities.FIELDS.index("radio_endpoint_enabled")


def segment_clear(gt_map: np.ndarray, x0: int, y0: int, x1: int, y1: int) -> bool:
    """True if the straight segment between the centres of cells ``(x0, y0)`` and ``(x1, y1)`` crosses no OCCUPIED cell
    of ``gt_map``. Every cell whose interior the segment passes through is tested (the two end cells are not); where the
    segment runs exactly through a lattice corner it is blocked only if both cells flanking that corner are OCCUPIED.
    The result does not depend on the direction (integer arithmetic, the same cells either way)."""
    h, w = gt_map.shape
    nx, ny = abs(x1 - x0), abs(y1 - y0)
    sx = 1 if x1 > x0 else -1
    sy = 1 if y1 > y0 else -1
    x, y, ix, iy = x0, y0, 0, 0

    def occupied(cx: int, cy: int) -> bool:
        return not (0 <= cx < w and 0 <= cy < h) or gt_map[cy, cx] == -1

    while ix < nx or iy < ny:
        a, b = (1 + 2 * ix) * ny, (1 + 2 * iy) * nx      # which cell border the segment reaches first
        if a == b:                                        # exactly through a corner
            if occupied(x + sx, y) and occupied(x, y + sy):
                return False
            x, y, ix, iy = x + sx, y + sy, ix + 1, iy + 1
        elif a < b:
            x, ix = x + sx, ix + 1
        else:
            y, iy = y + sy, iy + 1
        if (x != x1 or y != y1) and occupied(x, y):
            return False
    return True


class ComponentMapEnv(MultiAgentExplorationEnv):
    """See the module docstring. ``last_stats`` holds the summary of the most recently finished episode."""

    last_stats: Dict[str, Any] = {}

    def __init__(self, *args: Any, delivery_mode: str = "instant",
                 transport_config: Optional[_comm.TransportConfig] = None, **kwargs: Any) -> None:
        if delivery_mode not in DELIVERY_MODES:
            raise ValueError(f"delivery_mode must be one of {DELIVERY_MODES}, got {delivery_mode!r}")
        if transport_config is not None and delivery_mode != "transport":
            raise ValueError("transport_config needs delivery_mode='transport'")
        self.delivery_mode = delivery_mode
        self._transport_config = transport_config or _comm.TransportConfig()
        super().__init__(*args, **kwargs)
        if self.obs_mode != "local":
            raise ValueError("ComponentMapEnv needs obs_mode='local'")
        if self._executor is not None:
            raise ValueError("ComponentMapEnv supports the grid backend only")
        if self.relay_policy is not None:
            raise ValueError("ComponentMapEnv does not support a relay policy yet")
        if self.neighbor_obs == "all":
            # the 'all' neighbour channel lists every robot whatever its component: it would show robots a component
            # cannot know about. Only the KNN channel, which is filtered by component, is supported.
            raise ValueError("ComponentMapEnv supports neighbor_obs='knn' only")
        shape = (self.num_agents, self.map_height, self.map_width)
        self.beliefs = np.zeros(shape, dtype=np.int8)          # per robot: UNKNOWN / FREE / OCCUPIED
        self._belief_ig = np.zeros(shape, dtype=np.int16)      # gain map of each belief ...
        self._belief_ig_src = np.zeros(shape, dtype=np.int8)   # ... and the belief it was computed for
        self.known_failed = np.zeros(shape, dtype=np.bool_)   # per robot: cells it knows a failed robot stands on
        self._prev_live: List[np.ndarray] = []                 # components of the previous share (who was with whom)
        self._prev_status = np.zeros(self.num_agents, dtype=np.int8)
        self._group_overlay: List[np.ndarray] = []
        self._belief_ready = False
        self._belief_dirty = False
        self._groups: List[np.ndarray] = []                    # members of every group of the current derived state
        self._group_planning: List[np.ndarray] = []
        self._agent_group = np.full(self.num_agents, -1, dtype=np.int64)
        self._num_components = 0                               # groups[:_num_components] are the belief groups
        self._comm_members: List[np.ndarray] = []              # members of every communication component
        self._comm_components = 0                              # len(_comm_members); what info["num_components"] shows
        self._shutdown_key: Tuple[int, ...] = ()
        self.episode_stats: Dict[str, Any] = {}
        # transport mode only (see the module docstring); untouched and unused while delivery_mode == "instant"
        self._transport: Optional[_comm.CommTransport] = None
        self._own_log: List[List[Tuple[int, int, int]]] = [[] for _ in range(self.num_agents)]
        self._sent_upto = np.zeros((self.num_agents, self.num_agents), dtype=np.int64)
        self._transport_clock = 0.0
        self._msg_seq = 0

    # ------------------------------------------------------------------ beliefs
    def _init_beliefs(self) -> None:
        """Every robot starts with what its own first sweep reveals (the base ``reset`` already put their union into
        ``global_map``)."""
        self.beliefs.fill(self.UNKNOWN)
        self._belief_ig.fill(0)              # the gain map of an all-unknown belief is 0 everywhere
        self._belief_ig_src.fill(self.UNKNOWN)
        empty = np.zeros_like(self.global_map)
        offsets, cells = _kernels.batch_lidar_new_cells(
            np.ascontiguousarray(self.agent_positions), empty, self.gt_map, self.lidar_radius, self.lidar_rays
        )
        for i in range(self.num_agents):
            c = cells[offsets[i]:offsets[i + 1]]
            if c.shape[0]:
                free = self.gt_map[c[:, 1], c[:, 0]] != self.OCCUPIED
                self.beliefs[i, c[:, 1], c[:, 0]] = np.where(free, self.FREE, self.OCCUPIED)
        self.known_failed.fill(False)
        self._prev_live = []
        self._prev_status = np.zeros(self.num_agents, dtype=np.int8)
        self._groups, self._group_planning, self._group_overlay = [], [], []
        self._comm_members, self._comm_components = [], 0
        self._agent_group.fill(-1)
        self._shutdown_key = ()
        self._transport = None
        self._own_log = [[] for _ in range(self.num_agents)]
        self._sent_upto[:] = 0
        self._transport_clock = 0.0
        self._msg_seq = 0
        if self.delivery_mode == "transport":
            # the first sweep is own sensing like any other: it is what each robot has to announce
            for i in range(self.num_agents):
                c = cells[offsets[i]:offsets[i + 1]]
                if c.shape[0]:
                    self._log_cells(i, c[:, 1].astype(np.int64), c[:, 0].astype(np.int64))

    def _comm_enabled(self) -> bool:
        return self.comm_config is not None and bool(self.comm_config.enabled)

    # -------------------------------------------------------------- transport delivery (delivery_mode="transport")
    def _capability_table(self) -> np.ndarray:
        """``bool[N, 5]`` of :attr:`FaultCapabilities.FIELDS`. Without a fault injector every robot is ACTIVE, hence
        fully capable; with one it is the injector's table, which equals the status table until an override is set."""
        faults = self._faults
        if faults is not None:
            return faults.capability_table()
        return np.ones((self.num_agents, len(FaultCapabilities.FIELDS)), dtype=np.bool_)

    def _log_cells(self, robot: int, ys: np.ndarray, xs: np.ndarray) -> None:
        """Append the cells a robot has just sensed itself to its own-discovery log (the payload that travels)."""
        belief = self.beliefs[robot]
        log = self._own_log[robot]
        for y, x in zip(ys.tolist(), xs.tolist()):
            log.append((int(x), int(y), int(belief[y, x])))

    def _ensure_transport(self) -> "_comm.CommTransport":
        if self._transport is None:
            n = self.num_agents
            self._transport = _comm.CommTransport(np.zeros((n, n), dtype=np.bool_), self._transport_config)
        return self._transport

    def _transport_share(self, comm_state, status: np.ndarray) -> None:
        """One store-and-forward exchange round: re-point the transport at the current graph, enqueue what every robot
        still owes the other members of its component, let the clock run one tick and merge whatever arrived.

        The adjacency is the component graph restricted to radio endpoints and ``forwarding_enabled`` is
        :func:`sim2d.comm.can_forward`, so a robot that is an endpoint but not a relay keeps talking for itself while
        transit traffic through it is dropped. Only own-sensed cells are ever enqueued (a receiver does not
        re-announce), which is what leaves relaying entirely to the transport.

        ``_sent_upto[i, j]`` moves on as soon as a batch is handed to the transport, so reliability is the transport's
        ACK/retry loop and nothing else: a batch the transport finally gives up on (``retry_exhausted``) is not
        re-announced here, and a receiver that is unreachable when the batch goes out does not get a second chance at
        it. That is the point in the forwarding-off arm -- the knowledge is meant not to arrive -- but it also means a
        lossy or capacity-starved ``TransportConfig`` loses cells permanently; ``metrics()["drop_reasons"]`` is where
        that shows up.
        """
        caps = self._capability_table()
        transport = self._ensure_transport()
        endpoint = caps[:, _CAP_ENDPOINT]
        transport.adjacency = np.ascontiguousarray(
            np.asarray(comm_state.adjacency, dtype=np.bool_) & endpoint[:, None] & endpoint[None, :])
        transport.forwarding_enabled = _comm.forward_mask(caps, self.num_agents)
        comp = comm_state.component_id
        senders = np.flatnonzero(endpoint & caps[:, _CAP_EXPORT] & (comp >= 0))
        for i in senders:
            i = int(i)
            log = self._own_log[i]
            if not log:
                continue
            for j in np.flatnonzero((comp == comp[i]) & endpoint):
                j = int(j)
                if j == i:
                    continue
                start = int(self._sent_upto[i, j])
                if start >= len(log):
                    continue
                payload = [list(entry) for entry in log[start:]]
                self._msg_seq += 1
                self._sent_upto[i, j] = len(log)
                transport.enqueue(_comm.Message(_comm.MessageKind.MAP_DELTA, i, i, j, self._msg_seq,
                                                self._transport_clock, payload))
        self._transport_clock += 1.0
        transport.advance(self._transport_clock)
        for message in transport.apply_delivered():
            if message.kind != _comm.MessageKind.MAP_DELTA:
                continue
            belief = self.beliefs[int(message.receiver)]
            for x, y, value in message.payload:
                if belief[y, x] == self.UNKNOWN:
                    belief[y, x] = value
                    self._belief_dirty = True

    def transport_metrics(self) -> Dict[str, Any]:
        """``CommTransport.metrics()`` of this episode, or ``{}`` outside transport mode / before the first round."""
        return self._transport.metrics() if self._transport is not None else {}

    def _members_belief(self, members: np.ndarray) -> np.ndarray:
        """The belief of a communication component: its shared map in ``"instant"`` mode (the members hold the same
        one), the union of the member beliefs in ``"transport"`` mode."""
        if self.delivery_mode == "instant" or members.size == 1:
            return self.beliefs[members[0]]
        union = np.zeros_like(self.global_map)
        for i in members:
            np.copyto(union, self.beliefs[i], where=union == self.UNKNOWN)
        return union

    def _detects(self, positions: np.ndarray, i: int, j: int) -> bool:
        """Robot ``i`` senses the body of robot ``j``: within lidar radius and no OCCUPIED cell of the ground truth on
        the segment between their cells (:func:`segment_clear`). An idealised body sensor, the same in both directions;
        it is not the 48-ray lidar that reveals the map."""
        x0, y0, x1, y1 = int(positions[i, 0]), int(positions[i, 1]), int(positions[j, 0]), int(positions[j, 1])
        if (x1 - x0) ** 2 + (y1 - y0) ** 2 > float(self.lidar_radius) ** 2:
            return False
        return segment_clear(self.gt_map, x0, y0, x1, y1)

    def _share(self, positions: np.ndarray, status: np.ndarray):
        """Exchange inside the communication components of ``positions`` / ``status`` (the state of this very
        micro-step): afterwards the members of a component hold the same belief and the same ``known_failed``.
        Returns ``(comm_state, live)``, ``live`` being the member arrays of the components."""
        cfg = self.comm_config if self.comm_config is not None else _comm.CommConfig(enabled=False)
        comm_state = _comm.comm_graph(positions, status, cfg, self.gt_map)
        comp = comm_state.component_id
        live = [np.flatnonzero(comp == c) for c in range(comm_state.num_components)]
        failed = np.flatnonzero(status != _ACTIVE)
        if failed.size:
            fx, fy = positions[failed, 0].astype(np.int64), positions[failed, 1].astype(np.int64)
            if not self._comm_enabled():
                # the team-map condition of the base class: everybody knows every failed robot
                self.known_failed[:] = False
                self.known_failed[:, fy, fx] = True
            else:
                # 1) whoever was in its component when it failed knows where it stopped
                for f in failed[self._prev_status[failed] == _ACTIVE]:
                    cx, cy = int(positions[f, 0]), int(positions[f, 1])
                    self.known_failed[f, cy, cx] = True
                    for g in self._prev_live:
                        if (g == f).any():
                            self.known_failed[g, cy, cx] = True
                # 2) an ACTUATOR_FAILED robot in a component reports itself
                for g in live:
                    for f in g[status[g] == _ACTUATOR_FAILED]:
                        self.known_failed[g, int(positions[f, 1]), int(positions[f, 0])] = True
                # 3) a robot that still senses detects the body from the cell it stands on
                for i in np.flatnonzero(status != _SHUTDOWN):
                    for f in failed:
                        if i != f and self._detects(positions, int(i), int(f)):
                            self.known_failed[i, int(positions[f, 1]), int(positions[f, 0])] = True
        instant = self.delivery_mode == "instant"
        for g in live:
            if g.size > 1:
                if instant:
                    known = self.beliefs[g[0]]
                    for j in g[1:]:
                        np.copyto(known, self.beliefs[j], where=known == self.UNKNOWN)
                    self.beliefs[g[1:]] = known
                self.known_failed[g] = self.known_failed[g].any(axis=0)
        if not instant:      # the maps travel as messages instead; known_failed above stays the ground-truth signal
            self._transport_share(comm_state, status)
        self._prev_live = live
        self._prev_status = np.array(status, dtype=np.int8, copy=True)
        return comm_state, live

    def _rebuild_alive_union(self, status: np.ndarray) -> None:
        union = np.zeros_like(self.global_map)
        for i in np.flatnonzero(status != _SHUTDOWN):
            np.copyto(union, self.beliefs[i], where=union == self.UNKNOWN)
        np.copyto(self.global_map, union)
        self.map_version += 1

    def _coverage_of(self, belief: np.ndarray) -> float:
        known = belief == self.FREE
        if self.external_map is not None:
            known = known & self.evaluation_mask
        return float(np.count_nonzero(known)) / float(self._free_space_total)

    # ------------------------------------------------------------------ gym API
    def reset(self, seed: Optional[int] = None, options: Optional[dict] = None):
        self._belief_ready = False
        self._belief_dirty = False
        self.episode_stats = {"steps": 0, "first_step_largest_at_target": None, "coverage_largest_max": 0.0,
                              "coverage_alive_max": 0.0, "components_sum": 0.0}
        return super().reset(seed=seed, options=options)

    def step(self, actions: Sequence[Any]):
        obs, rewards, terminated, truncated, info = super().step(actions)
        s = self.episode_stats
        s["steps"] += 1
        s["components_sum"] += float(info["num_components"])
        s["coverage_largest_max"] = max(s["coverage_largest_max"], float(info["coverage_largest"]))
        s["coverage_alive_max"] = max(s["coverage_alive_max"], float(info["coverage"]))
        if s["first_step_largest_at_target"] is None and info["coverage_largest"] >= self.target_coverage:
            s["first_step_largest_at_target"] = s["steps"]
        if terminated or truncated:
            summary = {
                "steps": s["steps"], "coverage_alive_final": float(info["coverage"]),
                "coverage_largest_final": float(info["coverage_largest"]), "coverage_best_final": float(info["coverage_best"]),
                "coverage_largest_max": s["coverage_largest_max"], "coverage_alive_max": s["coverage_alive_max"],
                "first_step_largest_at_target": s["first_step_largest_at_target"],
                "components_mean": s["components_sum"] / max(1, s["steps"]),
            }
            info["component_stats"] = summary
            type(self).last_stats = summary
        return obs, rewards, terminated, truncated, info

    # ------------------------------------------------------------------ sensing
    def _sense(
        self,
        agents: np.ndarray,
        rewards: np.ndarray,
        discovery_share: np.ndarray,
        positions: Optional[np.ndarray] = None,
    ) -> Tuple[int, int]:
        """Sweep from every robot in ``agents``; a cell is new when the robot's own component did not know it. The
        credit rule is the base one, applied inside each component. Returns the cells that are new to ``global_map``."""
        if self.delivery_mode == "transport":
            return self._sense_transport(agents, rewards, discovery_share, positions)
        src = self.agent_positions if positions is None else positions
        cfg = self.reward_config
        new_free = new_obs = 0
        status = np.asarray(self._status_array())
        _, live = self._share(src, status)      # who is with whom right now; they first exchange what they hold
        group_of = np.full(self.num_agents, -1, dtype=np.int64)
        for gi, g in enumerate(live):
            group_of[g] = gi
        sweeping = agents[group_of[agents] >= 0]
        for gi in np.unique(group_of[sweeping]):
            members = sweeping[group_of[sweeping] == gi]
            group = live[int(gi)]
            known = self.beliefs[group[0]]
            pos = np.ascontiguousarray(src[members])
            offsets, cells = _kernels.batch_lidar_new_cells(pos, known, self.gt_map, self.lidar_radius, self.lidar_rays)
            if cells.shape[0] == 0:
                continue
            _apply_discovery(
                offsets, cells, members.astype(np.int32), self.gt_map, known, self._discovery_scratch,
                cfg.free_cell_reward, cfg.obstacle_cell_reward, rewards, discovery_share,
            )
            if group.size > 1:
                self.beliefs[group[1:]] = known      # the members of the component end the micro-step with one map
            self._belief_dirty = True
            flat = np.unique(cells[:, 1].astype(np.int64) * self.map_width + cells[:, 0])
            ys, xs = flat // self.map_width, flat % self.map_width
            fresh = self.global_map[ys, xs] == self.UNKNOWN
            if fresh.any():
                ys, xs = ys[fresh], xs[fresh]
                values = known[ys, xs]
                self.global_map[ys, xs] = values
                new_free += int(np.count_nonzero(values == self.FREE))
                new_obs += int(np.count_nonzero(values == self.OCCUPIED))
        self.map_version += 1
        return new_free, new_obs

    def _sense_transport(
        self,
        agents: np.ndarray,
        rewards: np.ndarray,
        discovery_share: np.ndarray,
        positions: Optional[np.ndarray] = None,
    ) -> Tuple[int, int]:
        """``_sense`` under ``delivery_mode="transport"``: every robot sweeps against its **own** belief and writes
        only there, so discovery credit is per robot. The revealed cells go into the robot's own-discovery log, which
        is what :meth:`_transport_share` then puts on the wire. The ``global_map`` union and the returned counts keep
        their base-class meaning."""
        src = self.agent_positions if positions is None else positions
        cfg = self.reward_config
        new_free = new_obs = 0
        status = np.asarray(self._status_array())
        self._share(src, status)      # one exchange round first, exactly where the instant path merges
        can_sense = self._capability_table()[:, _CAP_SENSE]
        for i in agents[can_sense[agents] & (status[agents] != _SHUTDOWN)]:
            i = int(i)
            known = self.beliefs[i]
            offsets, cells = _kernels.batch_lidar_new_cells(
                np.ascontiguousarray(src[i:i + 1]), known, self.gt_map, self.lidar_radius, self.lidar_rays
            )
            if cells.shape[0] == 0:
                continue
            _apply_discovery(
                offsets, cells, np.array([i], dtype=np.int32), self.gt_map, known, self._discovery_scratch,
                cfg.free_cell_reward, cfg.obstacle_cell_reward, rewards, discovery_share,
            )
            self._belief_dirty = True
            flat = np.unique(cells[:, 1].astype(np.int64) * self.map_width + cells[:, 0])
            ys, xs = flat // self.map_width, flat % self.map_width
            self._log_cells(i, ys, xs)
            fresh = self.global_map[ys, xs] == self.UNKNOWN
            if fresh.any():
                ys, xs = ys[fresh], xs[fresh]
                values = known[ys, xs]
                self.global_map[ys, xs] = values
                new_free += int(np.count_nonzero(values == self.FREE))
                new_obs += int(np.count_nonzero(values == self.OCCUPIED))
        self.map_version += 1
        return new_free, new_obs

    # ------------------------------------------------------------------ derived state
    def _ensure_derived(self) -> _Derived:
        if self._belief_dirty:       # a sweep changed a belief: positions and global_map alone would not show it
            self._derived = None
            self._belief_dirty = False
        return super()._ensure_derived()

    def _compute_derived(self, status: np.ndarray) -> _Derived:
        n = self.num_agents
        pos = self.agent_positions
        status = np.array(status, copy=True)
        if not self._belief_ready:
            self._init_beliefs()
            self._belief_ready = True

        comm_state, live = self._share(pos, status)      # the components of the cells the robots stand on now
        comp = comm_state.component_id
        self._comm_members, self._comm_components = live, len(live)
        # a belief group is a set of robots that hold the same map: a whole component when it is merged instantly,
        # a single robot when the maps have to travel as messages
        groups = ([np.array([int(i)], dtype=np.int64) for i in np.flatnonzero(comp >= 0)]
                  if self.delivery_mode == "transport" else list(live))
        num_components = len(groups)
        groups += [np.array([i], dtype=np.int64) for i in np.flatnonzero(comp < 0)]   # SHUTDOWN: frozen, alone

        shutdown_key = tuple(int(i) for i in np.flatnonzero(status == _SHUTDOWN))
        if shutdown_key != self._shutdown_key:      # a robot left: what only it knew is gone from the union
            self._rebuild_alive_union(status)
            self._shutdown_key = shutdown_key

        d = _Derived()
        d.positions = pos.copy()
        d.status = status
        d.global_map = self.global_map.copy()
        d.dyn_version = self.dyn_version
        overlay = self.dyn_occupied
        d.overlay = overlay
        if overlay.any():
            d.planning = d.global_map.copy()
            d.planning[overlay] = self.OCCUPIED
        else:
            d.planning = d.global_map
        d.ig = self._update_ig()      # gain map of the union: the frontier-utility reward term and generic helpers
        d.flow = None

        window = self.local_window
        masks = np.zeros((n, window * window), dtype=np.bool_)
        own = np.full(n, (window // 2) * window + window // 2, dtype=np.int64)
        direction = np.zeros((n, 2), dtype=np.float32)
        dist_to_frontier = np.full(n, np.inf, dtype=np.float32)
        plannings: List[np.ndarray] = []
        overlays: List[np.ndarray] = []
        hidden = np.array([-10_000, -10_000], dtype=pos.dtype)   # outside every window: the mask kernel ignores it
        filter_others = self._comm_enabled()
        self._agent_group.fill(-1)
        for gi, g in enumerate(groups):
            self._agent_group[g] = gi
            i0 = int(g[0])
            known = self.beliefs[i0]
            changed = known != self._belief_ig_src[i0]
            if changed.any():
                self._belief_ig[i0] = _kernels.ig_map_incremental(
                    known, self._belief_ig[i0], changed, self.lidar_radius, self._ig_rays
                )
                np.copyto(self._belief_ig_src[i0], known)
            if g.size > 1:      # every member keeps a cache that is valid for the merged belief, for when they part
                self._belief_ig[g[1:]] = self._belief_ig[i0]
                self._belief_ig_src[g[1:]] = known
            ig = self._belief_ig[i0]
            seen_failed = self.known_failed[i0]      # what this component knows about failed robots, not the truth
            if seen_failed.any():
                planning = known.copy()
                planning[seen_failed] = self.OCCUPIED
            else:
                planning = known
            plannings.append(planning)
            overlays.append(seen_failed)
            if gi >= num_components:
                continue      # SHUTDOWN: it can only stay; no mask or hint to compute
            flow = _fields.frontier_flow_field(planning, ig >= self.frontier_min_gain)
            # a robot that is not a member (another component, or SHUTDOWN) blocks a goal cell only when a member
            # detects its body
            if filter_others and g.size < n:
                visible = np.zeros(n, dtype=np.bool_)
                visible[g] = True
                for j in np.flatnonzero(~visible):
                    visible[j] = any(self._detects(pos, int(m), int(j)) for m in g)
                shown = np.ascontiguousarray(np.where(visible[:, None], pos, hidden))
            else:
                shown = pos
            masks[g] = _kernels.local_action_masks(planning, ig, flow, shown, window, self.frontier_min_gain)[g]
            dirs, dists = _fields.nearest_frontier_hint(flow, pos[g])
            direction[g] = dirs
            dist_to_frontier[g] = dists
        down = np.flatnonzero(status != _ACTIVE)
        if down.size:
            masks[down] = False
            masks[down, own[down]] = True
        d.masks = masks
        self._groups, self._group_planning, self._num_components = groups, plannings, num_components
        self._group_overlay = overlays

        d.comm_state = comm_state
        d.knn_idx = None
        d.knn = None
        d.aux = None
        d.assigned_relay = None
        if self.neighbor_obs == "knn" or self.aux_obs:
            can = status != _SHUTDOWN
            idx, rel, dist = _knn.knn_neighbors(pos, can, comp, self.knn_k, self.knn_radius)
            d.knn_idx = idx
            if self.aux_obs:
                d.knn = _knn.encode_knn(idx, rel, dist, status == _ACTUATOR_FAILED, self.knn_radius)
                diag = float(np.hypot(self.map_width, self.map_height))
                scaled = np.where(np.isfinite(dist_to_frontier), np.minimum(dist_to_frontier / diag, 1.0), 1.0)
                hint = np.concatenate([direction, scaled[:, None].astype(np.float32)], axis=1)
                d.aux = _knn.build_aux(d.knn, status, hint)
        return d

    # ------------------------------------------------------------------ planning, observation, info
    def _plan_decision(self, valid: np.ndarray, goal_xy: np.ndarray, d: _Derived) -> Tuple[Any, np.ndarray]:
        """A* for every valid robot on the planning map of its own component."""
        n = self.num_agents
        path_len = np.zeros(n, dtype=np.int32)
        found_by_group = []
        longest = 1
        for gi, g in enumerate(self._groups):
            v = g[valid[g]]
            if v.size == 0:
                continue
            found, lengths = _fields.batch_astar(self.agent_positions[v], goal_xy[v], self._group_planning[gi])
            found_by_group.append((v, found, lengths))
            longest = max(longest, found.shape[1])
        paths = np.full((n, longest, 2), -1, dtype=np.int32)
        for v, found, lengths in found_by_group:
            if found.shape[1] > 0:
                paths[v, :found.shape[1]] = found
            path_len[v] = lengths
        return paths, path_len

    def _get_obs(self) -> np.ndarray:
        d = self._ensure_derived()
        n = self.num_agents
        pos = self.agent_positions
        norm = (np.arange(n, dtype=np.float64) / max(1, n - 1)).astype(np.float32)
        idx = d.knn_idx if self.neighbor_obs == "knn" else self._all_neighbor_idx(d.status)
        out = self._new_obs((n, 5, self.local_window, self.local_window))
        if len(self._groups) == 1:
            return _kernels.build_local_obs(self.beliefs[self._groups[0][0]], self._group_overlay[0], pos, self.local_window, idx, norm, out=out)
        for gi, g in enumerate(self._groups):   # the kernel indexes neighbours by robot: it gets every position each time
            # a SHUTDOWN robot never acts; its row shows the union and the physical overlay, as in the base class
            alive = gi < self._num_components
            known = self.beliefs[g[0]] if alive else self.global_map
            crop = _kernels.build_local_obs(known, self._group_overlay[gi] if alive else d.overlay, pos, self.local_window, idx, norm)
            out[g] = crop[g]
        return out

    def _build_info(self, *args: Any, **kwargs: Any) -> Dict[str, object]:
        info = super()._build_info(*args, **kwargs)
        comps = self._comm_members
        if comps:
            sizes = np.array([g.size for g in comps])
            coverages = np.array([self._coverage_of(self._members_belief(g)) for g in comps])
            largest = np.flatnonzero(sizes == sizes.max())
            info["coverage_largest"] = float(coverages[largest].max())
            info["coverage_best"] = float(coverages.max())
        else:
            info["coverage_largest"] = info["coverage_best"] = 0.0
        info["num_components"] = int(self._comm_components)
        info["map_sharing"] = "component"
        if self.delivery_mode != "instant":
            info["delivery_mode"] = self.delivery_mode
            info["transport"] = self.transport_metrics()
        return info
