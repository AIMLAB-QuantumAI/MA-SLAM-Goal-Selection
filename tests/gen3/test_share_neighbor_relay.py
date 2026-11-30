"""Gen.3.6 ``neighbor_relay``: hop-by-hop relay of map cells with acknowledgement tracking and rewinding.

The policy is driven through a small stand-in for ``Gen3Env`` (real ``RealisticTransport`` and ``NeighborRelayPolicy``,
hand-built link states, no map and no lidar), so every case is deterministic and runs in milliseconds.
"""
import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d.component_maps import _CAP_ENDPOINT, _CAP_EXPORT
from sim2d.faults import AgentStatus
from sim2d_gen3.env import Gen3Env
from sim2d_gen3.link_model import LinkState
from sim2d_gen3.link_profiles import get_profile
from sim2d_gen3.metrics import robot_knowledge
from sim2d_gen3.share import ACKED_PROTOCOLS, SHARE_POLICIES, check_share, make_policy
from sim2d_gen3.transport import ProtocolConfig, RealisticTransport

UNKNOWN, FREE = 0, 1
H = W = 64
DT = 0.5
ACTIVE, ACT_FAILED, SHUT = int(AgentStatus.ACTIVE), int(AgentStatus.ACTUATOR_FAILED), int(AgentStatus.SHUTDOWN)
CAPS = {ACTIVE: (True, True, True, True, True), ACT_FAILED: (False, True, True, True, True),
        SHUT: (False, False, False, False, False)}


class Fake:
    """Just the attributes ``NeighborRelayPolicy`` and ``Gen3Env._gen3_apply_delivered`` touch."""
    UNKNOWN, FREE, OCCUPIED = UNKNOWN, FREE, -1
    _gen3_apply_delivered = Gen3Env._gen3_apply_delivered

    def __init__(self, n, protocol="e2e_message_arq", policy="neighbor_relay", **opts):
        self.num_agents = n
        self.protocol = ProtocolConfig(protocol, ack_timeout_s=2.0, max_retries=3)
        self.profile = get_profile("rate1e4")
        self.beliefs = np.zeros((n, H, W), dtype=np.int8)
        self._own_log = [[] for _ in range(n)]
        self._msg_seq = 0
        self._belief_dirty = False
        self._gen3_drop_rng = None
        self._gen3_map_drop_prob = 0.0
        self._gen3_map_drops = 0
        self._gen3_last_map_rx = np.zeros(n)
        self._transport = RealisticTransport(n, self.protocol, self.profile, seed=1)
        self.status = np.full(n, ACTIVE)
        self.rate = 1e4
        self.now = 0.0
        self.wire_state = None
        self._gen3_share = make_policy(policy, n, **opts)
        self.agent_positions = np.array([[100 * k, 0] for k in range(n)])      # far apart unless a test moves them
        self.link_profile = self.profile
        self.micro_step_s = DT
        self.sent = []                                   # every message handed to the transport
        raw = self._transport.enqueue
        self._transport.enqueue = lambda m: (self.sent.append(m), raw(m))[1]
        self.links([])

    @property
    def transport_clock_s(self):
        return self.now

    def _ensure_transport(self):
        return self._transport

    def _capability_table(self):
        return np.array([CAPS[int(s)] for s in self.status], dtype=bool)

    def links(self, pairs):
        n = self.num_agents
        caps = self._capability_table()
        keep = caps[:, _CAP_ENDPOINT] & (self.status != SHUT)
        rate = np.zeros((n, n))
        for a, b in pairs:
            rate[a, b] = rate[b, a] = self.rate
        rate = np.where(keep[:, None] & keep[None, :], rate, 0.0)
        zeros = np.zeros((n, n))
        state = LinkState(self.now, zeros + 5.0, zeros.astype(int), zeros + 30.0, rate, zeros, rate > 0)
        self._transport.set_link_state(state)
        self._transport.forwarding_enabled = _comm.forward_mask(caps, n)
        self.wire_state = state

    def sense(self, i, cells):
        for x, y in cells:
            assert self.beliefs[i, y, x] == UNKNOWN
            self.beliefs[i, y, x] = FREE
            self._own_log[i].append((x, y, FREE))

    def tick(self, seconds=DT):
        for _ in range(int(round(seconds / DT))):
            self.now = round(self.now + DT, 6)
            self._transport.advance(self.now)
            self._gen3_apply_delivered()
            self._gen3_share.enqueue(self, None, self.now)

    @property
    def policy(self):
        return self._gen3_share

    def known(self, i):
        return {(int(x), int(y)) for y, x in zip(*np.nonzero(self.beliefs[i] == FREE))}


A_CELLS = [(1, 1), (2, 1), (3, 1)]


def _cells(message):
    return {(x, y) for x, y, _ in message.payload}


def test_policy_names_and_validation():
    assert SHARE_POLICIES[:2] == ("all_pairs", "neighbor_relay")
    assert check_share("neighbor_relay") == "neighbor_relay"
    with pytest.raises(ValueError):
        check_share("flood")
    with pytest.raises(ValueError):
        make_policy("flood", 3)


def test_chain_a_to_c_through_b_and_no_echo():
    env = Fake(3)
    env.links([(0, 1), (1, 2)])
    env.sense(0, A_CELLS)
    env.tick(0.5)
    assert [(m.origin, m.receiver) for m in env.sent] == [(0, 1)]       # A only talks to its neighbour B
    env.tick(30.0)
    assert env.known(1) == set(A_CELLS) == env.known(2)                  # B relayed A's cells to C
    pairs = [(m.origin, m.receiver) for m in env.sent]
    assert (0, 1) in pairs and (1, 2) in pairs
    assert (1, 0) not in pairs and (2, 1) not in pairs                   # nothing is returned to the sender (no echo)
    assert env.policy.stats.cells_duplicate == 0
    assert all(m.origin == m.sender for m in env.sent)                   # every message is one hop


def test_relay_aggregates_sources_in_one_message():
    env = Fake(3)
    env.links([(0, 1), (1, 2), (0, 2)])
    env.sense(0, [(1, 1)])
    env.sense(1, [(5, 5)])
    env.tick(0.5)
    env.tick(30.0)
    assert env.known(2) == {(1, 1), (5, 5)} == env.known(0) == env.known(1)


def test_resume_from_acked_after_reconnect():
    env = Fake(2)
    env.links([(0, 1)])
    env.sense(0, A_CELLS)
    env.tick(10.0)
    assert env.known(1) == set(A_CELLS) and env.policy.acked[0, 1] == len(A_CELLS)
    env.links([])                                                        # the link breaks
    batch2 = [(6, 6), (7, 6)]
    env.sense(0, batch2)
    env.tick(3.0)
    count = len(env.sent)
    env.links([(0, 1)])                                                  # and comes back
    env.tick(10.0)
    assert len(env.sent) == count + 1
    resumed = env.sent[-1]
    assert _cells(resumed) == set(batch2)                                # continues at the acknowledged point
    assert env.known(1) == set(A_CELLS) | set(batch2)
    assert env.policy.stats.cells_duplicate == 0 and env.policy.stats.rewinds == 0


def test_exhausted_message_is_rewound_and_sent_again():
    env = Fake(2)
    env.links([(0, 1)])
    env.sense(0, A_CELLS)
    env.tick(0.5)
    first = env.sent[0]
    env.links([])                                                        # cut before the message arrives
    env.tick(20.0)                                                       # all retries run out
    key = env._transport._key(first)
    assert env._transport.message_state(key) == "exhausted"
    assert env.known(1) == set()
    assert env.policy.stats.rewinds == 1 and env.policy.acked[0, 1] == 0
    env.links([(0, 1)])
    env.tick(10.0)
    assert env.known(1) == set(A_CELLS)                                  # the same cells went out again
    assert _cells(env.sent[-1]) == set(A_CELLS) and env.sent[-1].seq != first.seq
    assert env.policy.acked[0, 1] == len(A_CELLS)


def test_window_of_one_per_neighbour():
    env = Fake(2)
    env.rate = 1e3
    env.links([(0, 1)])
    big = [(x, y) for x in range(1, 11) for y in range(1, 7)]         # about 1 kB: still on the air after one tick
    env.sense(0, big)
    env.tick(0.5)
    env.sense(0, [(11, 11)])
    env.tick(0.5)
    assert len(env.sent) == 1 and (0, 1) in env.policy.outstanding      # the second batch waits for the first one
    env.tick(30.0)
    assert env.known(1) == set(big) | {(11, 11)} and len(env.sent) == 2
    assert _cells(env.sent[1]) == {(11, 11)}


def test_shutdown_robot_does_not_take_part_and_actuator_failed_relays():
    cut = Fake(3)
    cut.status[1] = SHUT
    cut.links([(0, 1), (1, 2)])
    cut.sense(0, A_CELLS)
    cut.tick(30.0)
    assert cut.sent == [] and cut.known(1) == set() == cut.known(2)
    relay = Fake(3)
    relay.status[1] = ACT_FAILED                                         # cannot move, radio and storage still work
    caps = relay._capability_table()
    assert caps[1, _CAP_ENDPOINT] and caps[1, _CAP_EXPORT]
    relay.links([(0, 1), (1, 2)])
    relay.sense(0, A_CELLS)
    relay.tick(30.0)
    assert relay.known(2) == set(A_CELLS)


@pytest.mark.parametrize("protocol", ["hop_arq_only", "unreliable"])
def test_optimistic_mode_without_end_to_end_acknowledgement(protocol):
    assert protocol not in ACKED_PROTOCOLS
    env = Fake(2, protocol)
    env.links([(0, 1)])
    env.sense(0, A_CELLS)
    env.tick(0.5)
    assert env.policy.outstanding == {} and env.policy.acked[0, 1] == len(A_CELLS)   # advanced when sent
    env.tick(10.0)
    assert env.known(1) == set(A_CELLS) and env.policy.stats.rewinds == 0


def test_duplicate_cells_are_counted():
    env = Fake(3)
    env.links([(0, 1), (1, 2), (0, 2)])
    env.sense(0, [(1, 1)])
    env.tick(30.0)
    # C hears the cell from A directly and again from B, which cannot know that C already has it
    assert env.known(2) == {(1, 1)}
    assert env.policy.stats.cells_duplicate >= 1
    summary = env.policy.stats.summary("neighbor_relay")
    assert 0 < summary["duplicate_fraction"] < 1 and summary["max_pair_bytes_sent"] > 0


def test_robot_knowledge_metric():
    gt = np.zeros((4, 4), dtype=np.int8)
    gt[0, :] = -1                                            # 12 free cells
    beliefs = np.zeros((3, 4, 4), dtype=np.int8)
    beliefs[0, 1:, :] = FREE                                 # knows all 12
    beliefs[1, 1, :] = FREE                                  # knows 4
    beliefs[2] = FREE                                        # dead robot
    know = robot_knowledge(beliefs, gt, np.array([True, True, False]))
    assert know.tolist() == [1.0, pytest.approx(4 / 12)]
