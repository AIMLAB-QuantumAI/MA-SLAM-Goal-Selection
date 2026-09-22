"""Relay role assignment, decoupled from hardware fault status (docs/large_scale/SPEC_QUANTUM_MESH_INTEGRATION.md).

``sim2d.faults.AgentStatus`` is a hardware fact: an ``ACTUATOR_FAILED`` robot relays because it cannot move any more,
not because anyone decided it should. ``RelayAssignmentPolicy`` is the decision layer above it: which additional
``ACTIVE`` robots take on the relay role for this decision step. A policy never overrides the hardware fact -- an
``ACTUATOR_FAILED`` robot is always a relay, whatever the policy returns for it (see :func:`resolve_agent_roles`).

``NoOpRelayPolicy`` is the default (nobody additionally assigned, today's behaviour). ``GreedyCDSPolicy`` is a
classical baseline that extends the forced backbone into a connected dominating set. ``QuantumRelayPolicy`` is not
implemented here yet -- its QUBO encoding must first be confirmed against the lab's ICOIN 2021 paper and Lucas 2014
(arXiv:1302.5843), not written from memory (see the spec's "인코딩 확정 절차").
"""
from __future__ import annotations

from collections import deque
from enum import IntEnum
from typing import Protocol, Sequence, runtime_checkable

import numpy as np

from .comm import CommState
from .faults import AgentStatus


class AgentRole(IntEnum):
    """A robot's role this decision step, independent of :class:`sim2d.faults.AgentStatus`."""

    NORMAL = 0
    RELAY = 1


@runtime_checkable
class RelayAssignmentPolicy(Protocol):
    """Decides which ``ACTIVE`` robots additionally take on the relay role."""

    def assign(
        self,
        comm_state: CommState,
        positions: np.ndarray,
        statuses: np.ndarray,
        agent_ids: Sequence[str],
    ) -> np.ndarray:
        """``bool[N]``: the robots that take on the relay role this decision step.

        Only entries at ``ACTIVE`` indices are meaningful. ``ACTUATOR_FAILED`` robots are relays regardless of what
        this array says for them (the caller ORs it with ``statuses == AgentStatus.ACTUATOR_FAILED``), and
        ``SHUTDOWN`` robots cannot relay; implementations should leave both at ``False`` for clarity, and the
        entries the caller substitutes are ignored either way.
        """
        ...


class NoOpRelayPolicy:
    """Assigns nobody. ``MultiAgentExplorationEnv`` falls back to this when ``relay_policy`` is ``None``, so the
    default path keeps today's behaviour exactly (only hardware-failed robots relay)."""

    def assign(
        self,
        comm_state: CommState,
        positions: np.ndarray,
        statuses: np.ndarray,
        agent_ids: Sequence[str],
    ) -> np.ndarray:
        return np.zeros(np.asarray(statuses).shape[0], dtype=np.bool_)


class GreedyCDSPolicy:
    """Classical baseline: greedily extends the forced backbone (``ACTUATOR_FAILED`` robots) with ``ACTIVE`` robots
    until the relay set is a connected dominating set (CDS) of every communication component -- every alive robot is
    either a relay or adjacent to one, and the relays of one component are mutually reachable through relays without
    leaving the relay set.

    Processed independently per component of ``comm_state`` (relays cannot bridge components that are not
    communicating at all); a singleton component is skipped, there being nothing to relay for. Within a component of
    two or more alive robots:

    1. **Domination.** Start from the forced backbone (``ACTUATOR_FAILED`` robots), or, if there is none yet, from
       the single highest-degree robot. Repeatedly add the frontier robot (adjacent to the current relay set) that
       newly covers the most still-uncovered robots, until every robot is covered. Ties break on the smallest agent
       index, so the result is deterministic for a given ``comm_state``.
    2. **Connection.** The forced backbone can itself start out as several disconnected robots (two
       ``ACTUATOR_FAILED`` robots on opposite sides of a room, say); domination alone does not join them. While the
       relay set induces more than one connected cluster, add the shortest path between the two nearest clusters and
       repeat.

    Deterministic and RNG-free: it reads only ``comm_state``/``statuses`` and never draws from the environment's
    generator, so calling it every decision step does not disturb episode reproducibility.
    """

    def assign(
        self,
        comm_state: CommState,
        positions: np.ndarray,
        statuses: np.ndarray,
        agent_ids: Sequence[str],
    ) -> np.ndarray:
        statuses = np.asarray(statuses)
        n = statuses.shape[0]
        forced = statuses == AgentStatus.ACTUATOR_FAILED
        active = statuses == AgentStatus.ACTIVE
        assigned = np.zeros(n, dtype=np.bool_)
        comp = comm_state.component_id
        for c in range(comm_state.num_components):
            members = np.flatnonzero(comp == c)
            if members.size < 2:
                continue
            sub_adj = comm_state.adjacency[np.ix_(members, members)]
            chosen = _greedy_cds(sub_adj, forced[members], active[members])
            assigned[members[chosen]] = True
        return assigned


def resolve_agent_roles(statuses: np.ndarray, assigned: np.ndarray) -> np.ndarray:
    """``int8[N]`` of :class:`AgentRole`: ``RELAY`` where the robot is ``ACTUATOR_FAILED`` (forced, regardless of
    ``assigned``) or ``assigned`` marks it, ``NORMAL`` otherwise. ``assigned`` is the ``bool[N]`` a policy's
    :meth:`RelayAssignmentPolicy.assign` returned."""
    statuses = np.asarray(statuses)
    assigned = np.asarray(assigned, dtype=np.bool_)
    is_relay = (statuses == AgentStatus.ACTUATOR_FAILED) | assigned
    return np.where(is_relay, AgentRole.RELAY, AgentRole.NORMAL).astype(np.int8)


# ---------------------------------------------------------------------------------------------------------------------
# GreedyCDSPolicy internals (component-local indices throughout: 0 .. members.size - 1)
# ---------------------------------------------------------------------------------------------------------------------
def _greedy_cds(adjacency: np.ndarray, forced: np.ndarray, active: np.ndarray) -> np.ndarray:
    """``bool`` mask (component-local) of ``ACTIVE`` nodes newly chosen so that ``forced | chosen`` is a connected
    dominating set of ``adjacency``. ``forced`` and ``active`` partition every node (this is one component of alive
    robots, and every alive robot is either ``ACTIVE`` or ``ACTUATOR_FAILED``)."""
    black = forced.copy()
    if not black.any():
        degree = adjacency.sum(axis=1)
        black[int(np.argmax(degree))] = True  # argmax ties break on the smallest index
    black = _grow_dominating_set(adjacency, black)
    black = _connect_clusters(adjacency, black)
    return black & ~forced & active


def _grow_dominating_set(adjacency: np.ndarray, black: np.ndarray) -> np.ndarray:
    """Extend ``black`` until its closed neighbourhood covers every node."""
    black = black.copy()
    covered = black | adjacency[black].any(axis=0)
    while not covered.all():
        gray = np.flatnonzero(covered & ~black)
        gains = [int(np.count_nonzero(~covered[adjacency[u]])) for u in gray]
        best = int(gray[int(np.argmax(gains))])
        black[best] = True
        covered = covered | adjacency[best]
        covered[best] = True
    return black


def _connect_clusters(adjacency: np.ndarray, black: np.ndarray) -> np.ndarray:
    """If ``black`` induces more than one connected cluster, repeatedly add the shortest path between the two
    nearest clusters until it induces a single one."""
    black = black.copy()
    while True:
        clusters = _clusters_of(adjacency, black)
        if len(clusters) <= 1:
            return black
        others: set = set().union(*clusters[1:])
        for node in _shortest_path_between(adjacency, clusters[0], others):
            black[node] = True


def _clusters_of(adjacency: np.ndarray, black: np.ndarray) -> list:
    """Connected components of the subgraph induced by ``black``, each a ``set`` of node indices."""
    seen: set = set()
    clusters = []
    for start in np.flatnonzero(black):
        start = int(start)
        if start in seen:
            continue
        cluster = {start}
        stack = [start]
        while stack:
            u = stack.pop()
            for v in np.flatnonzero(adjacency[u] & black):
                v = int(v)
                if v not in cluster:
                    cluster.add(v)
                    stack.append(v)
        seen |= cluster
        clusters.append(cluster)
    return clusters


def _shortest_path_between(adjacency: np.ndarray, source: set, targets: set) -> list:
    """BFS shortest path (node list, both endpoints included) from any node of ``source`` to the nearest node of
    ``targets``. Always succeeds when called on one connected comm component (guaranteed by the caller)."""
    parent = {u: -1 for u in source}
    queue = deque(source)
    while queue:
        u = queue.popleft()
        if u in targets:
            path = [u]
            while parent[path[-1]] != -1:
                path.append(parent[path[-1]])
            return path
        for v in np.flatnonzero(adjacency[u]):
            v = int(v)
            if v not in parent:
                parent[v] = u
                queue.append(v)
    raise AssertionError("targets unreachable from source inside one comm component")
