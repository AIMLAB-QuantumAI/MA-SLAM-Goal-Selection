"""Unit tests for ``sim2d/relay_policy.py`` (docs/large_scale/SPEC_QUANTUM_MESH_INTEGRATION.md checklist 1).

Comm states come from the real ``sim2d.comm.comm_graph`` on small hand-placed scenes rather than hand-built
``CommState`` objects, so the adjacency/component structure a policy sees here is exactly what ``env.py`` would hand
it.
"""
import numpy as np
import pytest

from sim2d.comm import CommConfig, comm_graph
from sim2d.faults import AgentStatus
from sim2d.ids import agent_ids
from sim2d.relay_policy import (
    AgentRole,
    GreedyCDSPolicy,
    NoOpRelayPolicy,
    RelayAssignmentPolicy,
    resolve_agent_roles,
)

ACTIVE, ACTUATOR_FAILED, SHUTDOWN = AgentStatus.ACTIVE, AgentStatus.ACTUATOR_FAILED, AgentStatus.SHUTDOWN


def _comm_state(positions, statuses, comm_range=15.0, enabled=True):
    pos = np.asarray(positions, dtype=np.float64)
    status = np.asarray(statuses, dtype=np.int8)
    return comm_graph(pos, status, CommConfig(enabled=enabled, comm_range=comm_range))


def _line(n, spacing=10.0):
    """``n`` agents on a row, ``spacing`` cells apart."""
    return [(float(i * spacing), 0.0) for i in range(n)]


# ---------------------------------------------------------------------------------------------------------------------
# NoOpRelayPolicy / Protocol
# ---------------------------------------------------------------------------------------------------------------------
def test_no_op_policy_assigns_nobody():
    positions = _line(5)
    statuses = [ACTIVE, ACTIVE, ACTUATOR_FAILED, ACTIVE, SHUTDOWN]
    state = _comm_state(positions, statuses)
    assigned = NoOpRelayPolicy().assign(state, positions, statuses, agent_ids(5))
    assert assigned.shape == (5,) and assigned.dtype == np.bool_
    assert not assigned.any()


def test_policies_satisfy_the_runtime_checkable_protocol():
    assert isinstance(NoOpRelayPolicy(), RelayAssignmentPolicy)
    assert isinstance(GreedyCDSPolicy(), RelayAssignmentPolicy)
    assert not isinstance(object(), RelayAssignmentPolicy)


# ---------------------------------------------------------------------------------------------------------------------
# GreedyCDSPolicy
# ---------------------------------------------------------------------------------------------------------------------
def test_greedy_cds_dominates_a_line_with_no_forced_backbone():
    """5 agents in a row, comm range only reaches the immediate neighbour: a path graph 0-1-2-3-4. The minimum
    connected dominating set of a 5-node path is its middle three nodes."""
    positions = _line(5)
    statuses = [ACTIVE] * 5
    state = _comm_state(positions, statuses)
    assigned = GreedyCDSPolicy().assign(state, positions, statuses, agent_ids(5))
    assert assigned.tolist() == [False, True, True, True, False]


def test_greedy_cds_connects_a_forced_backbone_split_across_the_line():
    """Same path graph, but the two ends are hardware relays already (ACTUATOR_FAILED). Connecting them forces the
    whole path into the relay set; only the three ACTIVE middle robots count as newly ``assigned`` (the ends are
    already relays for another reason)."""
    positions = _line(5)
    statuses = [ACTUATOR_FAILED, ACTIVE, ACTIVE, ACTIVE, ACTUATOR_FAILED]
    state = _comm_state(positions, statuses)
    assigned = GreedyCDSPolicy().assign(state, positions, statuses, agent_ids(5))
    assert assigned.tolist() == [False, True, True, True, False]


def test_greedy_cds_skips_an_isolated_singleton_component():
    """A pair in range of each other plus a lone agent far away: the lone agent has nothing to relay for and must
    never be assigned, whatever its status."""
    positions = [(0.0, 0.0), (5.0, 0.0), (500.0, 500.0)]
    statuses = [ACTIVE, ACTIVE, ACTIVE]
    state = _comm_state(positions, statuses)
    assert state.num_components == 2
    assigned = GreedyCDSPolicy().assign(state, positions, statuses, agent_ids(3))
    assert not assigned[2]


def test_greedy_cds_needs_only_one_relay_in_a_complete_graph():
    """``comm_config`` disabled means a complete graph among the alive agents: a single relay already dominates
    everyone, so the greedy adds exactly one (the deterministic max-degree tie-break picks the lowest index)."""
    positions = _line(4, spacing=1.0)
    statuses = [ACTIVE] * 4
    state = _comm_state(positions, statuses, enabled=False)
    assigned = GreedyCDSPolicy().assign(state, positions, statuses, agent_ids(4))
    assert assigned.tolist() == [True, False, False, False]


def test_greedy_cds_never_assigns_shutdown_or_already_forced_agents():
    positions = _line(5)
    statuses = [ACTUATOR_FAILED, ACTIVE, SHUTDOWN, ACTIVE, ACTUATOR_FAILED]
    state = _comm_state(positions, statuses)
    assigned = GreedyCDSPolicy().assign(state, positions, statuses, agent_ids(5))
    forced_or_shutdown = np.array([s != ACTIVE for s in statuses])
    assert not assigned[forced_or_shutdown].any()


def test_greedy_cds_is_deterministic_across_repeated_calls():
    positions = _line(8)
    rng = np.random.default_rng(0)
    statuses = rng.choice([ACTIVE, ACTIVE, ACTIVE, ACTUATOR_FAILED], size=8)
    state = _comm_state(positions, statuses)
    policy = GreedyCDSPolicy()
    first = policy.assign(state, positions, statuses, agent_ids(8))
    for _ in range(5):
        again = policy.assign(state, positions, statuses, agent_ids(8))
        assert again.tolist() == first.tolist()


# ---------------------------------------------------------------------------------------------------------------------
# resolve_agent_roles
# ---------------------------------------------------------------------------------------------------------------------
def test_resolve_agent_roles_combines_forced_and_assigned():
    statuses = np.array([ACTIVE, ACTUATOR_FAILED, SHUTDOWN, ACTIVE], dtype=np.int8)
    assigned = np.array([True, False, False, False], dtype=np.bool_)
    roles = resolve_agent_roles(statuses, assigned)
    assert roles.dtype == np.int8
    assert roles.tolist() == [AgentRole.RELAY, AgentRole.RELAY, AgentRole.NORMAL, AgentRole.NORMAL]


def test_resolve_agent_roles_ignores_assigned_flags_on_non_active_entries():
    """The caller may leave ``assigned`` at any value for forced/shutdown agents (the Protocol docstring says
    implementations should use ``False``); either way ``ACTUATOR_FAILED`` always reads back as ``RELAY``."""
    statuses = np.array([ACTUATOR_FAILED, SHUTDOWN], dtype=np.int8)
    assert resolve_agent_roles(statuses, [True, True]).tolist() == [AgentRole.RELAY, AgentRole.RELAY]
    assert resolve_agent_roles(statuses, [False, False]).tolist() == [AgentRole.RELAY, AgentRole.NORMAL]
