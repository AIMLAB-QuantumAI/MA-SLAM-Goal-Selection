"""Gen.3.6 M5: neighbor_relay variants over ``tcp_like`` (acknowledged protocol; held messages count as pending)."""
import pytest

from sim2d_gen3.experiment import levels
from sim2d_gen3.share import ACKED_PROTOCOLS

from .test_share_neighbor_relay import Fake, _cells

CELLS = [(1, 1), (2, 1)]


def test_tcp_like_is_an_acknowledged_protocol():
    assert "tcp_like" in ACKED_PROTOCOLS and "dds_reliable_like" not in ACKED_PROTOCOLS


@pytest.mark.parametrize("policy,opts", [("neighbor_relay_prio", {"cap": 1}), ("neighbor_relay_cap", {"cap": 1})])
def test_acked_does_not_advance_before_the_acknowledgement(policy, opts):
    env = Fake(2, protocol="tcp_like", policy=policy, **opts)
    env.rate = 1e3                                           # slow: the acknowledgement cannot arrive within a tick
    env.links([(0, 1)])
    env.sense(0, CELLS)
    env.tick(0.5)
    env.tick(0.5)
    pol = env.policy
    sent = [m for m in env.sent if m.origin == 0]
    assert len(sent) == 1 and len(_cells(sent[0])) == 1      # window 1: the other cell waits for the ack
    assert (0, 1) in pol.outstanding and len(pol.pending[(0, 1)]) == 2
    env.tick(60.0)
    assert env.known(1) == set(CELLS) and len(pol.pending[(0, 1)]) == 0 and not pol.outstanding


def test_basic_neighbor_relay_does_not_advance_either():
    env = Fake(2, protocol="tcp_like", policy="neighbor_relay")
    env.rate = 1e3
    env.links([(0, 1)])
    env.sense(0, CELLS)
    env.tick(0.5)
    assert env.policy.acked[0, 1] == 0 and (0, 1) in env.policy.outstanding
    env.tick(60.0)
    assert env.policy.acked[0, 1] == len(CELLS) and env.known(1) == set(CELLS)


def test_held_message_is_pending_not_done():
    env = Fake(3, protocol="tcp_like", policy="neighbor_relay_cap", cap=1)
    env.rate = 1e3
    env.links([(0, 1), (0, 2)])
    env.sense(0, CELLS)
    env.tick(0.5)
    t = env._transport
    states = {t.message_state(t._key(m)) for m in env.sent}
    assert states == {"pending"}


def test_exhausted_tcp_message_is_rewound():
    env = Fake(2, protocol="tcp_like", policy="neighbor_relay_prio", cap=1)
    env.links([(0, 1)])
    env.sense(0, CELLS)
    env.tick(0.5)
    first = env.sent[0]
    env.links([])
    env.tick(600.0)
    assert env._transport.message_state(env._transport._key(first)) == "exhausted"
    assert env.policy.stats.rewinds == 1 and len(env.policy.pending[(0, 1)]) == 2 and not env.policy.outstanding
    env.links([(0, 1)])
    env.tick(60.0)
    assert env.known(1) == set(CELLS)


def test_guard_allows_tcp_like_and_refuses_dds():
    cond = levels.LinkCondition("x", "rate1e4", "tcp_like", "compact", share="neighbor_relay_prio")
    levels._validate(cond, deep=False)
    with pytest.raises(ValueError):
        levels._validate(levels.LinkCondition("y", "rate1e4", "dds_reliable_like", "compact", share="neighbor_relay_prio"), deep=False)
