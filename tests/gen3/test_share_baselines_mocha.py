"""[Gen.3.7] MOCHA형 기준선 계약 시험(명세 7.6절 19개, 7.2절 MP1~MP14, 7.4절 상태표). 작은 대역 환경과 실제 전송 계층으로
결정적으로 돈다. 대역 환경의 ``tick``은 1초 전진 → 전송 진행 → 도착 반영 → ``enqueue`` 순서다."""
import base64
import math

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d_gen3.share_baselines import mocha as mo
from sim2d_gen3.share_baselines.common import unpack_meta

from .baseline_fake import BaselineFake

A = [(1, 1), (2, 1), (3, 1)]
B = [(5, 5), (6, 5)]


def _fake(n, **kw):
    kw.setdefault("policy", "mocha_pull")
    return BaselineFake(n, **kw)


def _ticks(f, k):
    for _ in range(k):
        f.tick()


def _ctl(f, kind=None, sender=None, receiver=None):
    return [m for m, _ in f.controls_sent() if m.payload.get("b") == "mo"
            and (kind is None or m.payload["t"] == kind) and (sender is None or m.sender == sender)
            and (receiver is None or m.receiver == receiver)]


def _maps(f, sender=None, receiver=None):
    return [(m, kw) for m, kw in f.maps_sent() if (sender is None or m.sender == sender)
            and (receiver is None or m.receiver == receiver)]


def _rq_header(m):
    return mo.HEADER.unpack(base64.b64decode(m.payload["z"]))


def _list_headers(m):
    return mo.unpack_headers(base64.b64decode(m.payload["z"]))


def _meta_header(kw):
    kind, vals = unpack_meta(kw["meta"])
    assert kind == "mocha_payload"
    return tuple(vals)                                   # (거래, RID, TID, 초, 밀리초)


def _cells(m):
    return {(x, y) for x, y, _ in m.payload}


def _plan(sender, receiver, payload, seq=9000):
    return _comm.Message(_comm.MessageKind.PLAN, sender, sender, receiver, seq, 0.0, payload)


def _record_routes(f):
    tr = f.transport
    tr.routes = []
    raw = tr._queue

    def record(p):
        tr.routes.append((tr._key(p[0]), int(p[0].kind), tuple(int(v) for v in p[2])))
        return raw(p)
    tr._queue = record
    return tr


# ------------------------------------------------------------------------------------------------ MP1
def test_mocha_tile_count_and_tid_bound():
    assert mo.tile_count(None) == 1
    assert mo.tile_count(32) == 5 * 8 == 40
    assert mo.tile_count(16) == 10 * 15 == 150
    assert mo.tile_count(13) == 13 * 19 == 247                    # 8-bit TID lower bound on 160 x 240
    with pytest.raises(ValueError):
        mo.tile_count(12)                                         # 14 x 20 = 280 > 256
    assert mo.tile_count(30, 64, 64) == 9
    f = _fake(2, topic="tile16")
    f.open()
    p = f.policy
    assert p.n_topics() == 16 and p.topic_of(17, 33) == 2 * 4 + 1
    assert sum(p.topic_cells(t) for t in range(p.n_topics())) == 64 * 64
    with pytest.raises(ValueError):
        _fake(2, topic="tile12")                                  # not a schema choice


# ------------------------------------------------------------------------------------------------ MP6, MO8, MO12
def test_mocha_requests_only_newer_same_rid():
    f = _fake(4, topic="tile32", sync_s=100.0)
    p = f.policy
    f.links([(0, 1)])
    f.sense(1, [(40, 1), (1, 40)])                                # server 1 own topics: TID 1 and TID 2
    for hdr, cell in (((2, 0, 5, 0), (2, 2)), ((2, 3, 5, 0), (40, 40)), ((3, 0, 5, 0), (3, 3)), ((0, 0, 9, 0), (4, 4))):
        p.store_version(1, hdr, [[cell[0], cell[1], 1]])
    p.store_version(0, (2, 0, 7, 0), [[2, 2, 1]])                 # client already newer: not requested
    p.store_version(0, (2, 3, 4, 0), [[40, 40, 1]])               # client older: requested
    p.store_version(0, (3, 0, 5, 0), [[3, 3, 1]])                 # same version: not requested
    p.store_version(0, (3, 1, 100, 0), [[33, 3, 1]])              # newer time on another RID does not matter
    p.rid_start[0] = 2                                            # this session starts its RID round at RID 2
    f.open()
    _ticks(f, 12)
    asked = [_rq_header(m)[:2] for m in _ctl(f, "rq", 0, 1)]
    assert asked == [(2, 3), (1, 1), (1, 2)]                      # RID 2, then 3, 0, 1 round; TID ascending
    assert all(rid != 0 for rid, _ in asked)                      # never its own RID
    listed = _list_headers(_ctl(f, "hl", 1, 0)[0])
    assert len(asked) <= len(listed) - sum(1 for h in listed if h[0] == 0)    # MO8 bound
    assert p.db[0][(2, 0)][0] == (2, 0, 7, 0) and p.db[0][(2, 3)][0] == (2, 3, 5, 0)


# ------------------------------------------------------------------------------------------------ MP13 고정판
def test_mocha_pinned_version_served():
    f = _fake(2, sync_s=10.0, insert_s=1.0)
    p = f.policy
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()                                                      # t=0: version (1,0,0,0) = A; sessions start
    f.tick()                                                      # t=1: server 1 pins and lists (1,0,0,0)
    f.sense(1, B)
    f.tick()                                                      # t=2: new version (1,0,2,0); client asks for (1,0,0,0)
    assert p.db[1][(1, 0)][0] == (1, 0, 2, 0)
    assert p.pins[(0, 1, 1)]["v"][(1, 0)][0] == (1, 0, 0, 0)
    _ticks(f, 2)
    first_m, first_kw = _maps(f, 1, 0)[0]
    assert _meta_header(first_kw) == (1, 1, 0, 0, 0) and _cells(first_m) == set(A)
    _ticks(f, 10)                                                 # next session at t = 10
    lists = _ctl(f, "hl", 1, 0)
    assert _list_headers(lists[1]) == [(1, 0, 2, 0)]
    second_m, second_kw = _maps(f, 1, 0)[1]
    assert _meta_header(second_kw)[1:] == (1, 0, 2, 0) and _cells(second_m) == set(A) | set(B)
    assert f.known(0) >= set(A) | set(B)


def test_mocha_pin_key_collision():
    f = _fake(3, sync_s=50.0, insert_s=1.0)
    p = f.policy
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()                                                      # client 0 -> server 1, transaction 1
    f.tick()                                                      # t=1: pin (0, 1, 1) = (1,0,0,0)
    f.sense(1, B)
    f.links([(0, 1), (1, 2)])
    f.tick()                                                      # t=2: version (1,0,2,0); client 2 -> server 1, transaction 1
    f.tick()                                                      # t=3: pin (2, 1, 1) = (1,0,2,0) while (0, 1, 1) is live
    assert (0, 1, 1) in p.pins and (2, 1, 1) in p.pins
    assert p.pins[(0, 1, 1)]["v"][(1, 0)][0] == (1, 0, 0, 0)
    assert p.pins[(2, 1, 1)]["v"][(1, 0)][0] == (1, 0, 2, 0)
    _ticks(f, 6)
    (m0, kw0), = _maps(f, 1, 0)
    (m2, kw2), = _maps(f, 1, 2)
    assert _meta_header(kw0) == (1, 1, 0, 0, 0) and _cells(m0) == set(A)
    assert _meta_header(kw2) == (1, 1, 0, 2, 0) and _cells(m2) == set(A) | set(B)
    assert f.known(2) >= set(A) | set(B) and p.counts["sessions_completed"] >= 3


def test_mocha_pin_release_rules():
    f = _fake(2)
    p = f.policy
    f.links([])                                                   # no edge: no client sessions, server driven by hand
    f.sense(1, A)
    f.open()

    def to_server(kind, x):
        p.on_other(f, _plan(0, 1, {"b": "mo", "t": kind, "x": x}))

    to_server("hl?", 1)
    f.tick()
    assert set(p.pins) == {(0, 1, 1)}
    to_server("hl?", 2)                                           # (b) new transaction of the same pair
    f.tick()
    assert set(p.pins) == {(0, 1, 2)} and p.counts["pins_released_new_tx"] == 1
    to_server("end", 2)                                           # (a) end -> endack, release
    f.tick()
    assert p.pins == {} and p.counts["pins_released_end"] == 1
    assert [m.payload["x"] for m in _ctl(f, "endack", 1, 0)] == [2]
    to_server("hl?", 3)                                           # (c) inactivity for T_pin
    f.tick()
    t0, limit = f.now, p.t_pin()
    assert limit == pytest.approx(p.t_wait(p.s_list()) + p.t_wait(61 + 2.5 * 64 * 64))
    while True:
        f.tick()
        if f.now - t0 > limit:
            break
        assert (0, 1, 3) in p.pins
    assert (0, 1, 3) not in p.pins and p.counts["pins_expired"] == 1


def test_mocha_late_request_gets_abort():
    f = _fake(2, sync_s=50.0)
    p = f.policy
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()
    _ticks(f, 2)                                                  # t=2: client 0 asked for (1,0,0,0)
    assert p.active[0].state == mo.WAIT_PAYLOAD
    assert p.release_pins(0, 1) == 1                              # the server has already let the transaction go
    _ticks(f, 2)
    aborts = _ctl(f, "abort", 1, 0)
    assert [m.payload["x"] for m in aborts] == [1]
    assert p.aborts["server_abort"] == 1 and p.active[0] is None and _maps(f, 1, 0) == []
    p.on_other(f, _plan(0, 1, {"b": "mo", "t": "rq", "x": 77, "z": base64.b64encode(bytes(6)).decode()}))
    f.tick()                                                      # unknown transaction -> abort 77
    assert [m.payload["x"] for m in _ctl(f, "abort", 1, 0)] == [1, 77]


# ------------------------------------------------------------------------------------------------ MP14 수용
def _late_case(late, other_header):
    f = _fake(2, sync_s=50.0, max_retries=6, late=late)
    p = f.policy
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()
    _ticks(f, 2)                                                  # client 0 waits for (1,0,0,0) of transaction 1
    if other_header:                                              # same transaction, a header it is not waiting for
        p._send_map(f, 1, 0, [[20, 20, 1]], f.now, mo.pack_meta("mocha_payload", 1, 1, 0, 9, 0))
    plain = _comm.Message(_comm.MessageKind.MAP_DELTA, 1, 1, 0, 8000, f.now, [[30, 30, 1]])
    f.transport.enqueue(plain, direct=True)                       # no metadata
    f.tick()                                                      # t=3: refused; the server sends the real payload
    assert p.counts["rejected_other_header"] == int(other_header) and p.counts["rejected_no_meta"] == 1
    assert f._gen3_accept["rejected"] == 1 + int(other_header) and not f.known(0) & {(20, 20), (30, 30)}
    assert p.active[0].state == mo.WAIT_PAYLOAD
    f.links([])                                                   # the payload's first copy is lost
    _ticks(f, 7)                                                  # t=10: outage 4..10 -> long_outage
    assert p.aborts["long_outage"] >= 1 and p.active[0] is None
    f.links([(0, 1)])
    _ticks(f, 3)                                                  # the server's retry lands after the abort
    return f, p


def test_mocha_accept_rejects_stale_and_unknown():
    f, p = _late_case(late=False, other_header=True)
    assert p.counts["rejected_stale_tx"] == 1 and f._gen3_accept["rejected"] == 3
    assert not f.known(0) & set(A) and (1, 0) not in p.db[0]
    g, q = _late_case(late=True, other_header=False)              # S-LATE keeps the newer late version
    assert q.counts["late_payloads_accepted"] == 1 and q.counts["rejected_stale_tx"] == 0
    assert g.known(0) >= set(A) and q.db[0][(1, 0)][0] == (1, 0, 0, 0)


# ------------------------------------------------------------------------------------------------ 7.4 상태표
def test_mocha_short_outage_resumes():
    f = _fake(2, sync_s=50.0)
    p = f.policy
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()
    _ticks(f, 2)                                                  # t=2: request sent
    sess = p.active[0]
    rq, = _ctl(f, "rq", 0, 1)
    before = sess.deadline
    tr = _record_routes(f)
    f.links([])                                                   # the request is lost in flight
    _ticks(f, 3)                                                  # outage observed at t = 3, 4, 5
    assert sess.outage_start == 3.0
    f.links([(0, 1)])
    f.tick()                                                      # t=6: back after o = 3
    assert sess.deadline == pytest.approx(before + 3.0) and p.active[0] is sess
    _ticks(f, 6)
    assert any(k == tr._key(rq) for k, _, _ in tr.routes)         # the transport retry carried the request
    assert p.counts["sessions_completed"] == 2 and sum(p.aborts.values()) == 0
    assert f.known(0) >= set(A)


def test_mocha_long_outage_aborts():
    f = _fake(2, sync_s=10.0)
    p = f.policy
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()
    _ticks(f, 2)
    f.links([])
    _ticks(f, 6)                                                  # observed absent at t = 3..8
    assert p.aborts["long_outage"] == 0
    f.links([(0, 1)])
    f.tick()                                                      # t=9: o = 6 > 5
    assert p.aborts["long_outage"] == 2 and p.active[0] is None
    f.tick()                                                      # t=10: next trigger restarts from the list
    hl = [m for m in _ctl(f, None, 0, 1) if m.payload["x"] == 2]
    assert hl and hl[0].payload["t"] == "hl?" and hl[0].created_tick == 10.0
    _ticks(f, 6)
    assert f.known(0) >= set(A)


def test_mocha_deadline_and_exhausted():
    f = _fake(2, protocol="unreliable", max_retries=0, sync_s=50.0)
    p = f.policy
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()
    f.tick()                                                      # t=1: lists sent
    f.links([])                                                   # lists lost, no retransmission
    f.tick()                                                      # t=2: outage starts
    f.links([(0, 1)])
    f.tick()                                                      # t=3: back after o = 1, deadline + 1
    assert p.active[0].deadline == pytest.approx(p.t_wait(p.s_list()) + 1.0)
    _ticks(f, 4)                                                  # t=7: 7 < 0 + T_wait(list) + 1
    assert p.aborts["deadline"] == 0
    f.tick()                                                      # t=8
    assert p.aborts["deadline"] == 2 and p.active[0] is None

    g = _fake(2, max_retries=1, sync_s=50.0)
    q = g.policy
    g.links([(0, 1)])
    g.open()
    g.links([])                                                   # first copies lost; retry at ~2 s has no route
    _ticks(g, 4)
    assert q.aborts["exhausted"] == 0
    g.tick()                                                      # t=5: retries exhausted (o = 4 <= 5)
    assert q.aborts["exhausted"] == 2 and q.aborts["long_outage"] == 0 and q.aborts["deadline"] == 0


def _endack_case(cut_after, restore_after, **kw):
    """Both stores empty: the clients send ``end`` at t = 2 and wait in WAIT_ENDACK."""
    f = _fake(2, sync_s=50.0, **kw)
    p = f.policy
    f.links([(0, 1)])
    f.open()
    _ticks(f, 2)
    assert p.active[0].state == mo.WAIT_ENDACK
    d0 = p.active[0].deadline
    for t in range(3, 20):
        if t - 1 == cut_after:
            f.links([])
        if t - 1 == restore_after:
            f.links([(0, 1)])
        f.tick()
    return f, p, d0


def test_mocha_endack_rules():
    f = _fake(2, sync_s=50.0)                                     # abort while waiting for endack
    p = f.policy
    f.links([(0, 1)])
    f.open()
    _ticks(f, 2)
    assert p.active[0].state == mo.WAIT_ENDACK
    p.release_pins(0, 1)
    _ticks(f, 2)
    assert p.aborts["server_abort"] == 1 and p.active[0] is None

    f, p, _ = _endack_case(cut_after=2, restore_after=5)          # short outage: end retried, completes
    assert p.counts["sessions_completed"] == 2 and sum(p.aborts.values()) == 0
    f, p, _ = _endack_case(cut_after=2, restore_after=8)          # long outage
    assert p.aborts["long_outage"] == 2
    f, p, d0 = _endack_case(cut_after=2, restore_after=3, protocol="unreliable", max_retries=0)
    assert p.aborts["deadline"] == 2                              # end lost, no retry -> deadline (extended by 1)
    assert d0 == pytest.approx(2.0 + p.t_wait(89))
    f, p, _ = _endack_case(cut_after=2, restore_after=30, max_retries=1)
    assert p.aborts["exhausted"] == 2 and p.aborts["long_outage"] == 0


def test_mocha_large_legal_payload_completes():
    f = _fake(2, rate=1e4, ack_timeout_s=10.0, sync_s=500.0)
    p = f.policy
    f.links([(0, 1)])
    block = [(x, y) for y in range(50) for x in range(60)]       # 3,000 cells in one full-map version
    f.sense(1, block)
    f.open()
    for _ in range(40):
        f.tick()
        if p.counts["sessions_completed"] == 2:
            break
    (m, kw), = _maps(f, 1, 0)
    assert len(m.payload) == 3000 and f.transport._sizes[f.transport._key(m)] > 1500
    rq, = _ctl(f, "rq", 0, 1)
    end, = _ctl(f, "end", 0, 1)
    assert end.created_tick - rq.created_tick <= p.t_wait(p.s_payload(0))
    assert sum(p.aborts.values()) == 0 and f.known(0) >= set(block)


def test_mocha_direct_one_hop():
    f = _fake(3, sync_s=8.0)
    p = f.policy
    tr = _record_routes(f)
    fast = [(0, 1), (0, 2), (2, 1)]
    f.links(fast, rates=[1e3, 1e6, 1e6])                          # ETT prefers 0-2-1 over the slow direct edge
    assert tr._route(0, 1) == (0, 2, 1)
    f.sense(1, A)
    f.open()
    _ticks(f, 2)
    f.links([(0, 2), (2, 1)], rates=[1e6, 1e6])                   # direct edge gone, two-hop path open
    _ticks(f, 2)
    f.links(fast, rates=[1e3, 1e6, 1e6])
    _ticks(f, 20)
    assert tr.routes and all(len(r) == 2 for _, _, r in tr.routes)
    assert all(kw.get("direct") is True for _, kw in f.sent)
    assert any(kind == int(_comm.MessageKind.ACK) for _, kind, _ in tr.routes)
    keys = [k for k, kind, _ in tr.routes if kind != int(_comm.MessageKind.ACK)]
    assert len(keys) > len(set(keys))                             # at least one retransmission, still one hop
    assert f.known(0) >= set(A) and f.known(2) >= set(A)


# ------------------------------------------------------------------------------------------------ MP4, MP5
def test_mocha_phase_rounding_fifo():
    us = {mo.phase_fraction(c, s) for c in range(16) for s in range(16) if c != s}
    assert len(us) == 240
    for c, s in ((0, 1), (3, 7), (15, 14)):
        u = math.modf((16 * c + s) * 0.6180339887498949)[0]
        for t_sync in (10.0, 20.0, 40.0, 120.0):
            off = mo.first_repeat_offset(c, s, t_sync)
            assert off == math.ceil(t_sync * u) and 1 <= off <= t_sync
    f = _fake(5, sync_s=20.0)
    p = f.policy
    f.links([(0, 4), (0, 2), (0, 3)])
    f.open()                                                      # same second: lower server number first
    f.links([(0, 4), (0, 2), (0, 3), (0, 1)])
    f.tick()                                                      # robot 1 enters one second later
    assert p.first_repeat_due[(0, 4)] == mo.first_repeat_offset(0, 4, 20.0)
    assert p.first_repeat_due[(0, 1)] == 1.0 + mo.first_repeat_offset(0, 1, 20.0)
    _ticks(f, 15)
    order = [s for _t, c, s, _x in p.session_log if c == 0]
    assert order[:4] == [2, 3, 4, 1]


def test_mocha_first_trigger_merge():
    f = _fake(2, sync_s=10.0)
    p = f.policy
    f.links([(0, 1)])
    f.open()
    assert p.active[0] is not None and p.active[0].server == 1 and not p.queue[0]
    assert p.first_repeat_due[(0, 1)] == 7.0                      # ceil(10 x 0.618) = 7, merged into the t = 0 trigger
    _ticks(f, 14)                                                 # the t = 10 session ends at t = 13
    f.links([])                                                   # the edge flaps: absent at t = 15, new again at 16
    f.tick()
    f.links([(0, 1)])
    _ticks(f, 16)                                                 # up to t = 31
    starts = [m.created_tick for m in _ctl(f, "hl?", 0, 1)]
    assert starts == [0.0, 10.0, 20.0, 30.0]
    assert p.counts["contact_deferred"] >= 1 and p.counts["contact_triggers"] == 2


def test_mocha_client_queue_fifo_fair():
    f = _fake(6, sync_s=10.0)
    p = f.policy
    f.links([(0, k) for k in range(1, 6)])
    f.open()
    _ticks(f, 60)
    order = [s for _t, c, s, _x in p.session_log if c == 0]
    assert order[:5] == [1, 2, 3, 4, 5]
    first = {s: order.index(s) for s in range(1, 6)}
    for k, s in enumerate(order):                                 # nobody gets a second session before all got one
        if k != first[s]:
            assert k > max(first.values())
    assert len(order) >= 10 and sorted(order[:10]) == sorted(list(range(1, 6)) * 2)


def test_mocha_store_and_forward_chain():
    f = _fake(3, sync_s=10.0)
    p = f.policy
    f.links([(0, 1), (1, 2)])
    f.sense(0, A)
    f.open()
    _ticks(f, 30)
    assert f.known(2) >= set(A) and p.db[2][(0, 0)][0][0] == 0
    assert all(m.sender == 1 for m, _ in _maps(f, None, 2))
    assert not [m for m, _ in f.sent if {m.sender, m.receiver} == {0, 2}]


@pytest.mark.parametrize("kind", ["hl", "payload", "endack"])
def test_mocha_outage_loses_each_response_kind(kind):
    f = _fake(2, sync_s=100.0)
    p = f.policy
    tr = _record_routes(f)
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()
    target = None
    for _ in range(10):
        before = len(f.sent)
        f.tick()
        for m, _kw in f.sent[before:]:
            if m.sender == 1 and m.receiver == 0 and (
                    (kind == "payload" and m.kind == _comm.MessageKind.MAP_DELTA)
                    or (m.kind == _comm.MessageKind.PLAN and m.payload.get("t") == kind)):
                target = m
        if target is not None:
            break
    assert target is not None
    f.links([])                                                   # the first copy is lost
    _ticks(f, 2)
    f.links([(0, 1)])
    _ticks(f, 10)
    queued = [k for k, _, _ in tr.routes if k == tr._key(target)]
    assert len(queued) >= 2                                       # the server's transport retry carried it
    assert p.counts["sessions_completed"] == 2 and sum(p.aborts.values()) == 0
    assert f.known(0) >= set(A)


def test_mocha_max_list_and_full_map_complete():
    f = _fake(16, rate=1e4, ack_timeout_s=10.0, topic="tile16", sync_s=500.0)
    f.beliefs = np.zeros((16, 160, 240), dtype=np.int8)
    p = f.policy
    origins = [((tid % 15) * 16, (tid // 15) * 16) for tid in range(150)]
    f.sense(1, origins)                                           # server 1 owns one cell in each of its 150 topics
    for rid in [0] + list(range(2, 16)):
        for tid, (x, y) in enumerate(origins):
            p.store_version(1, (rid, tid, 0, 0), [[x, y, 1]])
            if not (rid == 2 and tid < 3):
                p.store_version(0, (rid, tid, 0, 0), [[x, y, 1]])
    for tid, (x, y) in enumerate(origins):
        p.store_version(0, (1, tid, 0, 0), [[x, y, 1]])
    f.links([(0, 1)])
    f.open()
    for _ in range(80):
        f.tick()
        if p.active[0] is None and p.counts["sessions_completed"] >= 1 and _ctl(f, "endack", 1, 0):
            break
    hl, = _ctl(f, "hl", 1, 0)
    assert len(_list_headers(hl)) == 2400 and f.transport._sizes[f.transport._key(hl)] >= 19_200
    first_rq = _ctl(f, "rq", 0, 1)[0]
    assert first_rq.created_tick - 0.0 <= p.t_wait(p.s_list())   # the 2,400-header list arrived within T_wait(list)
    assert [_rq_header(m)[:2] for m in _ctl(f, "rq", 0, 1)] == [(2, 0), (2, 1), (2, 2)]
    assert _ctl(f, "endack", 1, 0) and sum(p.aborts.values()) == 0

    g = _fake(2, rate=1e4, ack_timeout_s=10.0, topic="full", sync_s=500.0)
    g.beliefs = np.zeros((2, 160, 240), dtype=np.int8)
    q = g.policy
    full = [(x, y) for y in range(160) for x in range(240)]
    g.sense(1, full)
    g.links([(0, 1)])
    g.open()
    for _ in range(120):
        g.tick()
        if _ctl(g, "endack", 1, 0):
            break
    (m, _kw), = _maps(g, 1, 0)
    assert len(m.payload) == 38_400
    rq, = _ctl(g, "rq", 0, 1)
    end, = _ctl(g, "end", 0, 1)
    assert end.created_tick - rq.created_tick <= q.t_wait(q.s_payload(0))
    assert _ctl(g, "endack", 1, 0) and sum(q.aborts.values()) == 0 and len(g.known(0)) == 38_400


# ------------------------------------------------------------------------------------------------ 13.1 S-REP-MO(민감도 팔)
def _rep_run(rep, cells, occ):
    f = _fake(2, topic="tile32", sync_s=100.0, representation=rep)
    f.links([(0, 1)])
    f.sense(1, [c for c in cells if c not in occ])
    f.sense(1, sorted(occ), value=-1)
    f.open()
    _ticks(f, 8)
    return f


def test_mocha_rep_mo_raster_roundtrip():
    import struct
    import zlib

    from sim2d_gen3.transport import COM3_REPR_RASTER_ZLIB, decode_com3, encode_com3
    cells = [(x, y) for y in range(33, 45) for x in range(34, 50)] + [(60, 40)]   # one tile32 topic (x, y in 32..63)
    occ = {(40, 40), (41, 40)}
    g, c = _rep_run("raster_zlib", cells, occ), _rep_run("compact", cells, occ)
    (mg, kwg), = _maps(g, 1, 0)
    (mc, kwc), = _maps(c, 1, 0)
    assert kwg["representation"] == COM3_REPR_RASTER_ZLIB and "representation" not in kwc
    assert mg.payload == mc.payload and _meta_header(kwg) == _meta_header(kwc)
    enc = encode_com3(mg, kwg["meta"], COM3_REPR_RASTER_ZLIB)
    assert g.transport._sizes[g.transport._key(mg)] == len(enc) < c.transport._sizes[c.transport._key(mc)]
    body = enc[45:]
    assert body[0] == 2
    x0, y0, x1, y1, zlen = struct.unpack("!HHHHI", body[1:13])
    assert (x0, y0, x1, y1) == (34, 33, 60, 44)                   # AABB of the version's cells, inside its tile
    codes = np.frombuffer(zlib.decompress(body[13:13 + zlen]), dtype=np.uint8)
    unpacked = np.stack([(codes >> 6) & 3, (codes >> 4) & 3, (codes >> 2) & 3, codes & 3], axis=1).reshape(-1)
    grid = unpacked[:(x1 - x0 + 1) * (y1 - y0 + 1)].reshape(y1 - y0 + 1, x1 - x0 + 1)   # row-major: y outer, x inner
    assert grid[40 - y0, 40 - x0] == 1 and grid[33 - y0, 34 - x0] == 0 and grid[40 - y0, 55 - x0] == 2
    assert not np.any(grid == 3)
    decoded, meta = decode_com3(enc)
    assert decoded.payload == mg.payload and meta == kwg["meta"]
    assert g.known(0) == c.known(0) == set(cells)                 # unknown filler cells never reach the belief
    for f in (g, c):
        assert f.policy.counts["sessions_completed"] == 2 and sum(f.policy.aborts.values()) == 0


def test_mocha_rep_mo_default_compact_and_not_tuned():
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("tune_select_mocha", root / "scripts" / "gen3" / "tune_select.py")
    ts = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ts)
    assert "representation" not in ts.GRID_KEYS["mocha_pull"]
    assert mo.MochaPolicy.OPTION_SCHEMA["representation"].default == "compact"
    with pytest.raises(ValueError):
        _fake(2, representation="shi_r")
    f = _fake(2, sync_s=100.0)
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()
    _ticks(f, 6)
    (m, kw), = _maps(f, 1, 0)
    assert "representation" not in kw and f.policy.options == {"sync_s": 100.0}


def test_mocha_client_send_needs_both_endpoints():
    from sim2d.component_maps import _CAP_ENDPOINT
    f = _fake(2, sync_s=100.0)
    p = f.policy
    f.links([(0, 1)])
    f.sense(1, A)
    f.open()
    _ticks(f, 2)                                                  # client 0 sent its request
    f.cap_override = {1: {_CAP_ENDPOINT: False}}                  # the server loses its radio endpoint
    p.cli_events.append((0, 1, "payload", 1, p.active[0].want))   # next step would send end to that server
    f.tick()
    assert p.counts["sends_blocked"] == 1 and _ctl(f, "end", 0, 1) == []
    _ticks(f, 7)
    assert p.aborts["long_outage"] >= 1 and p.active[0] is None
