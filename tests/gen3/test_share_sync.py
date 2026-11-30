"""Gen.3.6 M3: ``neighbor_relay_sync`` (prio + summary exchange) on the stand-in environment of the M1 tests."""
import base64

import numpy as np

from sim2d import comm as _comm

from .test_share_neighbor_relay import Fake, H, W, _cells

X = [(x, 2) for x in range(1, 9)]
Y = [(x, 5) for x in range(1, 5)]


def _summary_of(cells, origin, receiver):
    bits = np.zeros((H, W), dtype=bool)
    for x, y in cells:
        bits[y, x] = True
    payload = {"h": H, "w": W, "s": base64.b64encode(np.packbits(bits.ravel()).tobytes()).decode("ascii")}
    return _comm.Message(_comm.MessageKind.PLAN, origin, origin, receiver, 900 + origin, 0.0, payload)


def _key(c):
    return (c[0] << 16) | c[1]


def test_summary_corrects_has_and_skips_cells():
    env = Fake(2, policy="neighbor_relay_sync", cap=50, sync_period=1e6)
    pol = env.policy
    env.sense(0, X + Y)
    env._gen3_share.on_other(env, _summary_of(X, 1, 0))             # B tells A it already has X
    assert {_key(c) for c in X} <= pol.has[(0, 1)]
    env.links([(0, 1)])
    env.tick(0.5)
    data = [m for m in env.sent if m.origin == 0 and m.kind == _comm.MessageKind.MAP_DELTA]
    assert len(data) == 1 and _cells(data[0]) == set(Y)               # only what B lacks
    assert pol.sync_corrections == len(X)


def test_stale_summary_only_adds():
    env = Fake(2, policy="neighbor_relay_sync", cap=50, sync_period=1e6)
    pol = env.policy
    pol.has[(0, 1)] = {_key((30, 30))}                               # earlier knowledge from an acknowledged message
    env._gen3_share.on_other(env, _summary_of(X, 1, 0))
    assert pol.has[(0, 1)] == {_key(c) for c in X} | {_key((30, 30))}  # union, nothing removed
    later = X + [(40, 40)]                                           # B learnt (40, 40) after sending: A cannot know
    assert _key((40, 40)) not in pol.has[(0, 1)] and len(later) == len(X) + 1
    older = _summary_of(X[:2], 1, 0)                                 # a delayed, smaller snapshot arrives afterwards
    env._gen3_share.on_other(env, older)
    assert {_key(c) for c in X} <= pol.has[(0, 1)]                    # still there


def test_exhausted_summary_is_not_rewound_and_retried_next_period():
    env = Fake(2, policy="neighbor_relay_sync", cap=50, sync_period=10)      # 10 decisions = 5 s here
    pol = env.policy
    env.links([(0, 1)])
    env.sense(0, X)
    env.tick(0.5)
    assert pol.sync_messages == 2 and (0, 1) in pol.sync_out          # A->B and B->A on the fresh link
    key = pol.sync_out[(0, 1)]
    env._transport._pending.pop(key, None)
    env._transport._unack_exhausted.add(key)                           # the summary ran out of retransmissions
    env.sense(0, Y)
    env.tick(0.5)
    assert (0, 1) not in pol.sync_out and pol.sync_messages == 2       # dropped, not resent at once
    env.tick(6.0)
    assert pol.sync_messages >= 3                                      # a fresh summary at the next period


def test_reconnect_exchanges_at_once():
    env = Fake(2, policy="neighbor_relay_sync", cap=50, sync_period=1e6)
    pol = env.policy
    env.links([(0, 1)])
    env.sense(0, X)
    env.tick(10.0)
    base = pol.sync_messages
    assert base == 2
    env.links([])
    env.sense(0, Y)
    env.tick(3.0)
    env.links([(0, 1)])
    env.tick(0.5)
    assert pol.sync_messages == base + 2                               # both directions, long before any period


def test_summary_bytes_are_on_the_wire_ledger():
    env = Fake(2, policy="neighbor_relay_sync", cap=50, sync_period=1e6)
    pol = env.policy
    env.links([(0, 1)])
    env.sense(0, X)
    env.tick(10.0)
    summaries = [m for m in env.sent if m.kind == _comm.MessageKind.PLAN]
    sizes = [env._transport._sizes[env._transport._key(m)] for m in summaries]
    assert len(summaries) == pol.sync_messages == 2 and sum(sizes) == pol.sync_bytes > 2 * (H * W // 8)
    assert env._transport.metrics()["app_bytes_generated"] >= pol.sync_bytes
    assert sum(pol.stats.pair_bytes.values()) >= pol.sync_bytes
    assert pol.extra_summary()["sync_bytes"] == pol.sync_bytes


def test_without_summaries_it_behaves_like_prio():
    def run(policy, **opts):
        env = Fake(3, policy=policy, cap=5, **opts)
        env.agent_positions = np.array([[0, 0], [6, 0], [12, 0]])
        env.links([(0, 1), (1, 2)])
        env.sense(0, X + Y)
        env.sense(2, [(20, 20)])
        env.tick(0.5)
        env.tick(40.0)
        return env
    a, b = run("neighbor_relay_prio"), run("neighbor_relay_sync", sync_period=0)
    assert [(m.origin, m.receiver, m.payload) for m in a.sent] == [(m.origin, m.receiver, m.payload) for m in b.sent]
    assert b.policy.sync_messages == 0 and a.known(2) == b.known(2)
    # summaries that never arrive (link cut right after sending) change nothing about correctness
    c = Fake(2, policy="neighbor_relay_sync", cap=50)
    c.links([(0, 1)])
    c.sense(0, X)
    c.tick(0.5)
    c.links([])
    c.tick(30.0)
    c.links([(0, 1)])
    c.tick(30.0)
    assert c.known(1) == set(X)
