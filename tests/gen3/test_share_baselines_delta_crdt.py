"""[Gen.3.7] δ-CRDT형 기준선 계약 시험(명세 8.6절, Algorithm 2). 작은 대역 환경과 실제 전송 계층으로 결정적으로 돈다."""
from sim2d import comm as _comm
from sim2d_gen3.share_baselines.common import pack_meta, robot_rng, unpack_meta

from .baseline_fake import BaselineFake

A = [(1, 1), (2, 1), (3, 1)]
B = [(5, 5), (6, 5)]
C = [(9, 9)]


def _cells(message):
    return {(x, y) for x, y, _ in message.payload}


def _maps_from(fake, sender, receiver=None):
    return [m for m, _ in fake.maps_sent() if m.sender == sender and (receiver is None or m.receiver == receiver)]


def _ack(i_to, j_from, n):
    """j_from이 i_to에게 보내는 응용 확인 PLAN 메시지."""
    return _comm.Message(_comm.MessageKind.PLAN, j_from, j_from, i_to, 999, 0.0, {"b": "dc", "t": "ack", "n": n})


def test_dcrdt_interval_after_ack():
    f = BaselineFake(2, period_s=1.0)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()                                    # t=0: 0 ships A to 1 (n=1)
    f.tick()                                    # delivered, 1 sends ack n=1
    f.tick()                                    # ack arrives at 0
    assert f.policy.A[0][1] == 1
    f.sense(0, B)
    f.tick()                                    # own delta index 1 (B), ship [1, 2)
    last = _maps_from(f, 0, 1)[-1]
    assert _cells(last) == set(B)


def test_dcrdt_gc_keeps_ledger_peers_full_state_for_others():
    f = BaselineFake(3, period_s=1.0)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()
    f.tick()
    f.tick()
    assert f.policy.A[0] == {1: 1}
    f.links([(0, 2)])                           # only robot 2 (never acked) is a neighbour now
    f.sense(0, B)
    f.tick()                                    # own delta B at index 1, gc removes index 0 (l = 1), ship to 2
    assert 0 not in f.policy.D[0] and 1 in f.policy.D[0]
    to2 = _maps_from(f, 0, 2)[-1]
    assert _cells(to2) == set(A) | set(B)       # full state: min dom D = 1 > A(2) = 0
    assert f.policy.counts["full_state_sends"] == 1
    f.links([(0, 1)])
    f.tick()                                    # ship to 1: A(1) = 1 = min dom D -> interval [1, 2) = B
    to1 = _maps_from(f, 0, 1)[-1]
    assert _cells(to1) == set(B)


def test_dcrdt_late_ack_from_unledgered_peer():
    f = BaselineFake(3)
    p = f.policy
    p.c[0] = 3
    p.D[0] = {1: [[5, 5, 1]], 2: [[6, 5, 1]]}
    p.A[0] = {1: 1}
    p.sent_max[0] = {1: 2, 2: 3}
    p.on_other(f, _ack(0, 2, 3))                # robot 2 enters the ledger late with n = 3
    assert p.A[0] == {1: 1, 2: 3}
    p._gc(0)
    assert sorted(p.D[0]) == [1, 2]             # l = min(1, 3) = 1
    p.on_other(f, _ack(0, 1, 2))
    p._gc(0)
    assert sorted(p.D[0]) == [2]                # l = min(2, 3) = 2


def test_dcrdt_no_send_when_up_to_date():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    p = f.policy
    p.D[0] = {0: [[x, y, 1] for x, y in A]}
    p.c[0] = 1
    p.own_ptr[0] = len(f._own_log[0])
    p.A[0] = {1: 1}
    p.sent_max[0] = {1: 1}
    f.open()
    assert _maps_from(f, 0) == []
    assert p.counts["ship_slots"] == 2 and p.counts["ship_eligible"] == 0     # a slot for each robot, none eligible


def test_dcrdt_ack_even_without_new_cells():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    for x, y in A:                              # robot 1 already knows A (not through its own log)
        f.beliefs[1, y, x] = 1
    f.open()
    f.tick()
    assert f.policy.c[1] == 0 and f.policy.D[1] == {}
    acks = [m for m, _ in f.controls_sent() if m.sender == 1 and m.receiver == 0]
    assert acks and acks[0].payload == {"b": "dc", "t": "ack", "n": 1}


def test_dcrdt_ack_duplicate_reorder_max():
    f = BaselineFake(2)
    p = f.policy
    p.sent_max[0] = {1: 5}
    for n, want in ((3, 3), (5, 5), (2, 5), (5, 5), (4, 5)):
        p.on_other(f, _ack(0, 1, n))
        assert p.A[0][1] == want
    assert p.counts["invalid_acks"] == 0


def test_dcrdt_invalid_ack_ignored():
    f = BaselineFake(3)
    p = f.policy
    p.sent_max[0] = {1: 4, 2: 4}
    p.on_other(f, _ack(0, 1, 9))                # beyond what was sent to 1
    assert 1 not in p.A[0] and p.counts["invalid_acks"] == 1
    f2 = BaselineFake(3)
    q = f2.policy
    q.sent_max[0] = {1: 4}
    q.on_other(f2, _ack(0, 2, 1))               # never sent anything to 2
    assert q.A[0] == {} and q.counts["invalid_acks"] == 1
    p.on_other(f, _ack(0, 1, 4))                # the same endpoint sent to two peers: both acks are valid
    p.on_other(f, _ack(0, 2, 4))
    assert p.A[0] == {1: 4, 2: 4} and p.counts["invalid_acks"] == 1


def test_dcrdt_full_state_causal_boundary():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    p = f.policy
    p.own_ptr[0] = len(f._own_log[0])           # A already folded into an earlier, collected delta
    p.c[0] = 5
    f.open()
    first = _maps_from(f, 0, 1)[0]
    assert _cells(first) == set(A)
    assert p.counts["full_state_sends"] == 1 and p.sent_max[0][1] == 5
    f.tick()
    f.tick()
    assert p.A[0][1] == 5
    f.sense(0, C)
    f.tick()                                    # own delta index 5 -> interval [5, 6)
    assert _cells(_maps_from(f, 0, 1)[-1]) == set(C)


def test_dcrdt_lost_message_reissued():
    f = BaselineFake(2, period_s=1.0)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()                                    # in flight to 1
    f.links([])                                 # the link drops before the frame lands
    f.tick()                                    # no neighbour: no ship
    assert f.policy.A[0] == {}
    f.links([(0, 1)])
    f.tick()                                    # A(1) still 0: the same interval again
    sends = _maps_from(f, 0, 1)
    assert len(sends) >= 2 and _cells(sends[0]) == _cells(sends[-1]) == set(A)


def test_dcrdt_event_order_and_seq():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()                                    # 1 ships A to 0 at t = 0; 0 has nothing yet
    f.sense(0, B)
    f.tick()                                    # arrival first (index 0 = A), then own delta (index 1 = B)
    d = f.policy.D[0]
    assert {(x, y) for x, y, _ in d[0]} == set(A)
    assert {(x, y) for x, y, _ in d[1]} == set(B)
    assert f.policy.c[0] == 2


def _choices(extra_neighbours_of_0):
    f = BaselineFake(6)
    pairs = [(1, 2), (1, 3)] + [(0, k) for k in extra_neighbours_of_0]
    f.links(pairs)
    picks = []
    for t in range(6):
        f.sense(1, [(20 + t, 20)])
        f.sense(0, [(30 + t, 30)])
        before = len(f.sent)
        if t == 0:
            f.open()
        else:
            f.tick()
        picks += [m.receiver for m, _ in f.sent[before:] if m.kind == _comm.MessageKind.MAP_DELTA and m.sender == 1]
    return picks, f


def test_dcrdt_independent_rng():
    a, fa = _choices([4])
    b, _fb = _choices([4, 5])
    assert a == b and len(a) == 6               # robot 1's picks do not depend on robot 0's neighbour count
    state = fa.transport._rng.bit_generator.state
    fa.policy.enqueue(fa, None, fa.now)
    assert fa.transport._rng.bit_generator.state == state
    g = robot_rng(fa, 0xDC, 1)
    assert g.integers(2) in (0, 1)


def test_dcrdt_app_ack_not_ack_kind():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()
    f.tick()
    kinds = {m.kind for m, _ in f.sent}
    assert _comm.MessageKind.ACK not in kinds
    acks = [(m, kw) for m, kw in f.controls_sent() if m.payload.get("t") == "ack"]
    assert acks and all(kw.get("direct") is True for _, kw in acks)
    assert all(kw.get("meta") is not None and unpack_meta(kw["meta"])[0] in ("dcrdt_delta", "dcrdt_full")
               for _, kw in f.maps_sent())
    assert unpack_meta(pack_meta("dcrdt_delta", 7)) == ("dcrdt_delta", (7,))
