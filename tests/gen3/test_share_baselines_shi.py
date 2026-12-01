"""[Gen.3.7] Shi형 기준선 계약 시험(명세 9.4절, 9.5절 16개, 이름 그대로)과 ``COM3`` 표현 1, 2(20.1절, 13.1절 S-REP-MO) 시험.

작은 대역 환경(``BaselineFake``)과 실제 전송 계층으로 결정적으로 돈다. 대역 환경의 프로필은 rate1e4라 노드 토큰은 625 B/s다.
"""
import math
import struct

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d.coordination import CoordinationConfig
from sim2d_gen3.baselines import FrontierBaseline
from sim2d_gen3.env import Gen3Env
from sim2d_gen3.link_profiles import get_profile
from sim2d_gen3.share_baselines import policy_class
from sim2d_gen3.share_baselines.common import normalize_option_values, pack_meta, unpack_meta
from sim2d_gen3.share_baselines.shi import NodePacer, ShiPolicy, r_floor_of
from sim2d_gen3.share_baselines.shi_codec import (compact_com3_size, pack_request, pack_snapshot_meta,
                                                  request_window, unpack_request, unpack_snapshot_meta, Runs)
from sim2d_gen3.transport import (COM3_MAGIC, COM3_REPR_COMPACT, COM3_REPR_RASTER_ZLIB, COM3_REPR_SHI_R,
                                  Com3DecodeError, ProtocolConfig, RealisticTransport, decode_com3, encode_com3,
                                  encode_compact)
from sim2d_gen3.link_model import LinkState
from sim2d.comm import _MESSAGE_HEADER

from .baseline_fake import FREE, OCC, UNKNOWN, BaselineFake

SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)
RULES_OFF = CoordinationConfig(goal_yield=False, passage_priority=False)


# ------------------------------------------------------------------------------------------------ 도우미
def _fake(n, **opts):
    return BaselineFake(n, policy="shi_ogm_sync", **opts)


def _pkg_cells(src, seq, k=2, value=FREE):
    """(출처, 번호)마다 서로 다른 칸 k개(int16 배열, (y, x) 정렬)."""
    out = []
    for c in range(k):
        flat = seq * k + c
        out.append([flat % 64, 2 + 4 * src + flat // 64, value])
    out.sort(key=lambda r: (r[1], r[0]))
    return np.asarray(out, dtype=np.int16)


def _give(f, i, src, seqs, k=2):
    """로봇 i가 출처 src의 꾸러미 ``seqs``를 보유하게 한다(믿음에도 칸을 넣는다)."""
    p = f.policy
    for seq in seqs:
        cells = _pkg_cells(src, seq, k)
        p._hold(i, src, int(seq), cells)
        for x, y, v in cells.tolist():
            if f.beliefs[i, y, x] == UNKNOWN:
                f.beliefs[i, y, x] = v
        if src == i:
            p.own_seq[i] = max(p.own_seq[i], int(seq))


def _sent_maps(f, sender=None, receiver=None):
    out = []
    for m, kw in f.maps_sent():
        if (sender is None or m.sender == sender) and (receiver is None or m.receiver == receiver):
            out.append((m, kw, unpack_meta(kw.get("meta"))))
    return out


def _pkgs(f, sender, receiver):
    return [tuple(v) for _m, _kw, (kind, v) in _sent_maps(f, sender, receiver) if kind == "shi_package"]


def _snaps(f, sender, receiver):
    return [(m, kw) for m, kw, (kind, _v) in _sent_maps(f, sender, receiver) if kind == "shi_snapshot"]


def _requests(f, sender, receiver):
    import base64
    out = []
    for m, _kw in f.controls_sent():
        if m.sender == sender and m.receiver == receiver and m.payload.get("t") == "req":
            out.append(unpack_request(base64.b64decode(m.payload["z"]), f.num_agents))
    return out


def _reject_maps_at(f, robot):
    """robot이 모든 지도 메시지를 거부하게 한다(보유가 늘지 않아 같은 누락이 반복된다)."""
    raw = f.policy.accept_map
    f.policy.accept_map = lambda env, m: False if int(m.receiver) == robot else raw(env, m)


def _spy_rounds(f, responder, requester):
    """응답자의 회차마다 (보낸 것, 보류한 것)을 기록한다."""
    rounds = []
    raw = f.policy._respond

    def spy(env, i, r, windows, req_id, t_s, can_serve):
        out = raw(env, i, r, windows, req_id, t_s, can_serve)
        if (i, r) == (responder, requester):
            rounds.append((set(f.policy.sent_last[i].get(r, set())), set(f.policy.withheld_last[i].get(r, set()))))
        return out
    f.policy._respond = spy
    return rounds


# ------------------------------------------------------------------------------------------------ 9.5절
def test_shi_package_triggers():
    f = _fake(2, package_s=5.0)
    p = f.policy
    f.sense(0, [(1, 1), (2, 1), (3, 1)])
    f.open()                                        # t = 0: first package at once (no previous package)
    assert p.counts["packages_created"] == 1 and p.own_seq[0] == 1
    assert {(x, y) for x, y, _ in p.cells[0][(0, 1)].tolist()} == {(1, 1), (2, 1), (3, 1)}
    f.sense(0, [(4, 1)])
    for _ in range(4):                              # t = 1..4: fewer than 600 new cells and t_l not elapsed
        f.tick()
    assert p.counts["packages_created"] == 1
    f.tick()                                        # t = 5: t_l elapsed
    assert p.counts["packages_created"] == 2 and p.cells[0][(0, 2)].tolist() == [[4, 1, FREE]]
    f.sense(0, [(x, y) for y in range(10, 20) for x in range(60)])   # 600 cells at t = 6
    f.tick()
    assert p.counts["packages_created"] == 3 and len(p.cells[0][(0, 3)]) == 600
    for _ in range(12):                             # no new cells: no package however long
        f.tick()
    assert p.counts["packages_created"] == 3 and p.counts["packages_created"] == p.own_seq[0]
    assert p.counts["packages_created"] == 3 and p.held[1][1].size == 0


def test_shi_request_windows_no_false_missing():
    R, B, A = 0, 1, 2
    f = _fake(3, theta_fb="inf", request_s=1.0)
    held_r = list(range(1, 40, 2))                  # 20 held runs: 1, 3, ..., 39
    _give(f, R, A, held_r)
    _give(f, B, A, range(1, 46))
    _reject_maps_at(f, R)                           # R's holdings stay fixed across the requests
    rounds = _spy_rounds(f, B, R)
    f.links([(R, B)])
    f.open()
    for _ in range(math.ceil(20 / 8) + 1):
        f.tick()
    assert len(rounds) == math.ceil(20 / 8) + 1
    missing = [{q for s, q in sent | held} for sent, held in rounds]
    gaps = set(range(2, 39, 2)) | set(range(40, 46))
    assert set().union(*missing) == gaps            # every gap counted within ceil(20 / 8) + 1 requests
    assert all(not (m & set(held_r)) for m in missing)
    assert not (set(q for s, q in _pkgs(f, B, R)) & set(held_r))      # never sent what the requester holds
    windows = [r[A] for r in _requests(f, R, B)[:4]]
    assert [w[:3] for w in windows] == [(1, 16, 0), (17, 32, 0), (33, 39, 1), (1, 16, 0)]
    assert all(len(w[3]) <= 8 for w in windows)


def test_shi_cover_only_proven_ranges():
    A, B, R = 0, 1, 2
    f = _fake(3, theta_fb="8", request_s=5.0)
    _give(f, B, A, [1, 3])
    _give(f, B, B, range(1, 10))
    f.links([(B, R)])
    f.open()                                        # R's empty records: 11 held numbers missing > 8 -> snapshot
    f.tick()
    f.tick()
    (m, _kw), = _snaps(f, B, R)
    cover = unpack_snapshot_meta(unpack_meta(_kw["meta"])[1][0], 3)
    assert cover == {A: [(1, 1), (3, 3)], B: [(1, 9)]}
    p = f.policy
    assert 1 in p.known[R][A] and 3 in p.known[R][A] and 2 not in p.known[R][A]
    assert p.held[R][A].size == 0 and p.counts["covered_marks"] == 11
    for _ in range(4):                              # next periodic request (t = 5)
        f.tick()
    w0, w1, last, ranges = _requests(f, R, B)[-1][A]
    assert ranges == [(1, 1), (3, 3)] and w0 <= 2 <= w1   # 2 stays missing in the request


def test_shi_multiple_responders_and_late_snapshot():
    A, B, C, R = 0, 1, 2, 3
    f = _fake(4, theta_fb="inf", request_s=50.0)
    _give(f, B, A, [1, 2])
    _give(f, C, A, [1, 2])
    f.links([(B, R), (C, R)])
    f.open()
    f.tick()
    f.tick()
    p = f.policy
    assert sorted(_pkgs(f, B, R)) == sorted(_pkgs(f, C, R)) == [(A, 1), (A, 2)]
    assert p.counts["duplicate_responses"] == 2 and p.held[R][A].numbers() == [1, 2]
    f._msg_seq += 1                                 # a late snapshot covering A 1..3 arrives at R
    late = _comm.Message(_comm.MessageKind.MAP_DELTA, B, B, R, f._msg_seq, f.now, [[63, 63, FREE]])
    f.transport.enqueue(late, direct=True, meta=pack_snapshot_meta({A: [(1, 3)]}))
    f.tick()
    assert p.counts["snapshots_received"] == 1 and p.counts["covered_marks"] == 1
    assert p.held[R][A].numbers() == [1, 2]         # held stays held
    assert p.known[R][A].numbers() == [1, 2, 3] and 3 not in p.held[R][A]


def test_shi_covered_not_relayed():
    A, B, R = 0, 1, 2
    f = _fake(3, theta_fb="inf", request_s=50.0)
    _give(f, B, A, [1])
    f.policy.known[B][A].add(2)                     # 2 covered at B (cells merged by a snapshot, no bytes)
    f.links([(B, R)])
    f.open()
    f.tick()
    f.tick()
    assert _pkgs(f, B, R) == [(A, 1)]
    assert f.policy.held[R][A].numbers() == [1] and 2 not in f.policy.known[R][A]


def test_shi_delay_vs_loss_list_compare():
    A, B, R = 0, 1, 2
    f = _fake(3, theta_fb="inf", request_s=1.0)
    _give(f, B, A, [1])
    _reject_maps_at(f, R)                           # the response never lands, so (A, 1) stays missing
    rounds = _spy_rounds(f, B, R)
    f.links([(B, R)])
    f.open()
    for _ in range(3):
        f.tick()
    assert rounds[0] == ({(A, 1)}, set())           # round k: sent
    assert rounds[1] == (set(), {(A, 1)})           # round k + 1: still missing -> withheld
    assert rounds[2] == ({(A, 1)}, set())           # round k + 2: still missing -> sent
    assert _pkgs(f, B, R) == [(A, 1), (A, 1)] and f.policy.counts["suppressed_resends"] == 1


def test_shi_pacing_bits_and_tokens():
    rate = 0.5 * r_floor_of(get_profile("rate1e4")) / 8.0
    assert rate == 625.0
    f = _fake(2)
    f.open()
    assert all(pc.rate == 625.0 for pc in f.policy.pacers)
    head = 86_608
    pacer = NodePacer(rate)
    pacer.accrue(0.0)
    pacer.push({"key": ("snap", 1), "r": 1, "size": head})
    issued = []
    for t in range(1, 241):
        pacer.accrue(float(t))
        pacer.push({"key": ("pkg", 2, t), "r": 2, "size": 625})     # another neighbour's copy every second
        for e in pacer.pop_ready():
            issued.append((t, e["key"], e["size"]))
    assert issued[0][1] == ("snap", 1) and issued[0][0] <= 139       # head first, within ceil(86,608 / 625) s
    assert all(t >= issued[0][0] for t, _k, _s in issued)            # nothing overtook the head
    for start in range(0, 241 - 60):
        window = sum(s for t, _k, s in issued if start < t <= start + 60)
        assert window <= 625 * 60 + head
    empty = NodePacer(rate)
    empty.accrue(0.0)
    empty.accrue(100.0)
    assert empty.tokens == 625.0                    # an empty queue keeps at most one second of tokens


def test_shi_fallback_threshold():
    B, R = 1, 0
    for count, theta, snapshot in ((8, "8", False), (9, "8", True), (9, "32", False), (40, "inf", False)):
        f = _fake(2, theta_fb=theta, request_s=50.0)
        _give(f, B, B, range(1, count + 1))
        f.links([(B, R)])
        f.open()
        for _ in range(4):
            f.tick()
        assert bool(_snaps(f, B, R)) is snapshot
        assert (f.policy.counts["fallbacks"] == 1) is snapshot
        assert len(_pkgs(f, B, R)) == (0 if snapshot else count)


def test_shi_index_ranges_and_response():
    A, B, R = 0, 1, 2
    f = _fake(3, theta_fb="inf", request_s=50.0)
    _give(f, R, A, [1, 2, 4])
    _give(f, B, A, [1, 2, 3, 5, 6])
    f.links([(B, R)])
    f.open()
    assert _requests(f, R, B)[0][A] == (1, 4, 1, [(1, 2), (4, 4)])
    f.tick()
    f.tick()
    assert sorted(_pkgs(f, B, R)) == [(A, 3), (A, 5), (A, 6)]       # 4 is missing but B does not hold it
    assert f.policy.held[R][A].numbers() == [1, 2, 3, 4, 5, 6]


def test_shi_meta_from_bytes():
    B, R = 1, 0
    f = _fake(2, theta_fb="inf", request_s=50.0)
    f.sense(B, [(5, 5), (6, 5)])
    f.links([(B, R)])
    f.open()
    f.tick()                                        # B issues package (B, 1) to R
    p = f.policy
    assert _pkgs(f, B, R) == [(B, 1)]
    p.own_seq[B] = 77                               # sender state changes before the arrival
    p.cells[B][(B, 1)] = np.zeros((0, 3), dtype=np.int16)
    f.tick()
    assert p.held[R][B].numbers() == [1] and {(x, y) for x, y, _ in p.cells[R][(B, 1)].tolist()} == {(5, 5), (6, 5)}
    for meta in (None, pack_meta("marble_diff", 1, 1), bytes([6, 1, 9, 0])):   # no meta, wrong tag, bad cover
        f._msg_seq += 1
        m = _comm.Message(_comm.MessageKind.MAP_DELTA, B, B, R, f._msg_seq, f.now, [[40, 40, FREE]])
        f.transport.enqueue(m, meta=meta) if meta is not None else f.transport.enqueue(m)
    f.tick()
    assert p.counts["rejected_meta"] == 3 and f._gen3_accept["rejected"] == 3
    assert f.beliefs[R, 40, 40] == UNKNOWN


def test_shi_repr_roundtrip():
    pkg = _pkg_cells(3, 7, k=9).tolist()
    pkg[2][2] = OCC
    snap = [[x, y, FREE if (x + y) % 3 else OCC] for y in range(4, 30) for x in range(2, 50) if (x * y) % 7]
    for cells, meta in ((pkg, pack_meta("shi_package", 3, 7)), (snap, pack_snapshot_meta({3: [(1, 7)]}))):
        m = _comm.Message(_comm.MessageKind.MAP_DELTA, 3, 3, 4, 11, 2.0, cells)
        back, got = decode_com3(encode_com3(m, meta, COM3_REPR_SHI_R))
        assert back.payload == cells and got == meta            # same cells, same values, Shi-C order
        assert back.payload == decode_com3(encode_com3(m, meta, COM3_REPR_COMPACT))[0].payload
    outcome = {}
    for rep in ("compact", "shi_r"):                            # the same exchange through the policy
        for theta, count in (("inf", 3), ("8", 9)):
            f = _fake(2, theta_fb=theta, request_s=50.0, representation=rep)
            _give(f, 1, 1, range(1, count + 1), k=5)
            f.beliefs[1, 60, 60] = OCC
            f.links([(0, 1)])
            f.open()
            for _ in range(4):
                f.tick()
            reps = {kw.get("representation", 0) for _m, kw, _v in _sent_maps(f, 1, 0)}
            assert reps == ({1} if rep == "shi_r" else {0})
            outcome[(rep, theta)] = (f.beliefs[0].tobytes(), f.policy.held[0][1].numbers(),
                                     f.policy.known[0][1].numbers())
    assert outcome[("compact", "inf")] == outcome[("shi_r", "inf")]
    assert outcome[("compact", "8")] == outcome[("shi_r", "8")]


def test_shi_repr_unknown_excluded():
    cells = [[1, 1, FREE], [2, 1, UNKNOWN], [3, 1, OCC], [1, 2, UNKNOWN]]
    for meta in (pack_meta("shi_package", 0, 1), pack_snapshot_meta({0: [(1, 1)]})):
        m = _comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 1, 0.0, cells)
        back, _ = decode_com3(encode_com3(m, meta, COM3_REPR_SHI_R))
        assert back.payload == [[1, 1, FREE], [3, 1, OCC]]      # unknown codes never become cells
    f = _fake(2, representation="shi_r")
    seen = []
    raw = f.policy.on_delivered
    f.policy.on_delivered = lambda env, msg, added: (seen.append((msg.payload, added)), raw(env, msg, added))
    f.links([(0, 1)])
    f._msg_seq += 1
    m = _comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, f._msg_seq, 0.0, cells)
    f.transport.enqueue(m, direct=True, meta=pack_meta("shi_package", 0, 1), representation=COM3_REPR_SHI_R)
    f.tick()
    assert seen == [([[1, 1, FREE], [3, 1, OCC]], [(1, 1, FREE), (3, 1, OCC)])]
    assert f.known(1) == {(1, 1), (3, 1)}


def test_shi_queue_dropped_on_edge_loss():
    B, R = 1, 0
    f = _fake(2, theta_fb="inf", request_s=50.0)
    f.sense(B, [(x, y) for y in range(20) for x in range(50)])        # one 1,000-cell package (> 625 B)
    f.links([(B, R)])
    f.open()
    f.tick()                                        # B queues the package for R; one second of tokens is not enough
    assert len(f.policy.pacers[B].queue) == 1 and _pkgs(f, B, R) == []
    f.links([])                                     # R's direct edge disappears
    f.tick()
    assert f.policy.counts["dropped_queued_responses"] == 1 and not f.policy.pacers[B].queue
    assert _pkgs(f, B, R) == []


def test_shi_empty_receiver_first_recovery():
    A, B, R = 0, 1, 2
    for own, theta, snapshot in ((3, "8", False), (9, "8", True)):
        f = _fake(3, theta_fb=theta, request_s=50.0)
        _give(f, B, A, [1, 2])
        _give(f, B, B, range(1, own + 1))
        f.links([(B, R)])
        f.open()
        first = _requests(f, R, B)[0]
        assert first == {A: (1, 0, 1, []), B: (1, 0, 1, [])}       # empty records for every other source
        assert pack_request([(A, 1, 0, 1, [])]) == struct.pack("!BHHBB", A, 1, 0, 1, 0)
        f.tick()
        f.tick()
        if snapshot:
            assert len(_snaps(f, B, R)) == 1 and _pkgs(f, B, R) == []
            assert f.policy.known[R][B].numbers() == list(range(1, own + 1))
        else:
            assert sorted(_pkgs(f, B, R)) == [(A, 1), (A, 2)] + [(B, s) for s in range(1, own + 1)]


def test_shi_two_neighbors_copy_contention():
    B, R1, R2 = 0, 1, 2
    f = _fake(3, theta_fb="inf", request_s=1.0)
    f.sense(B, [(x, y) for y in range(20) for x in range(50)])        # package (B, 1) of 1,000 cells
    f.links([(B, R1)])
    f.open()
    keys = []
    f.tick()                                        # t = 1: R1's copy queued, not affordable yet
    f.links([(B, R1), (B, R2)])
    for _ in range(14):
        f.tick()
        q = [e["key"] for e in f.policy.pacers[B].queue]
        keys.append(q)
        assert len(q) == len(set(q))                # one copy per requester and package
    assert ("p" in keys[1][0]) and keys[1][0][0] == R1           # R1's copy heads the queue
    issued = [(m.receiver, v) for m, _kw, (kind, v) in _sent_maps(f, B) if kind == "shi_package"]
    assert issued[:2] == [(R1, (B, 1)), (R2, (B, 1))]            # first in, first out; no overtaking
    assert f.policy.counts["queued_duplicates"] >= 1             # R1 asked again while its copy waited
    size = f.policy.pacers[B].rate
    assert size == 625.0


def test_shi_fallback_count_uses_held_intersection():
    A, B, C, R = 0, 1, 2, 3
    f = _fake(4, theta_fb="8", request_s=50.0)
    _give(f, R, A, [1, 10])                         # window for A: gaps 2..9 and > 10
    _give(f, B, A, [2, 11])                         # B holds only two of the missing numbers
    f.links([(B, R)])
    f.open()
    assert _requests(f, R, B)[0][A] == (1, 10, 1, [(1, 1), (10, 10)])
    f.tick()
    f.tick()
    assert _snaps(f, B, R) == [] and f.policy.counts["fallback_decisions"] == 0
    assert sorted(_pkgs(f, B, R)) == [(A, 2), (A, 11)]


# ------------------------------------------------------------------------------------------------ 표현과 전송 인자
def _com3_v0_reference(message, meta):
    """Gen.3.7 1단계의 표현 0 부호기(바이트 불변 대조용 사본)."""
    com2 = encode_compact(message)
    body = bytes([0]) + com2[_MESSAGE_HEADER.size:] + struct.pack("!H", len(meta)) + bytes(meta)
    header = list(_MESSAGE_HEADER.unpack(com2[:_MESSAGE_HEADER.size]))
    header[0], header[-1] = COM3_MAGIC, len(body)
    return _MESSAGE_HEADER.pack(*header) + body


def test_com3_representation0_bytes_unchanged():
    rng = np.random.default_rng(5)
    for k in (0, 1, 7, 300):
        cells = [[int(rng.integers(-5, 300)), int(rng.integers(-5, 300)), int(rng.choice([-1, 0, 1, 2]))]
                 for _ in range(k)]
        m = _comm.Message(_comm.MessageKind.MAP_DELTA, 2, 2, 5, 1234, 7.5, cells)
        for meta in (pack_meta("dcrdt_delta", 9), pack_meta("shi_package", 3, 513), pack_snapshot_meta({1: [(1, 4)]})):
            ref = _com3_v0_reference(m, meta)
            assert encode_com3(m, meta) == ref == encode_com3(m, meta, COM3_REPR_COMPACT)
            assert encode_com3(m, meta, representation=0) == ref
            arr = np.asarray(cells, dtype=np.int64).reshape(-1, 3)
            assert compact_com3_size(arr, len(meta)) == len(ref)


def _tr(edges=((0, 1),)):
    tr = RealisticTransport(3, ProtocolConfig("e2e_message_arq", ack_timeout_s=2.0, max_retries=3, encoding="compact"),
                            get_profile("rate1e4"), seed=3)
    tr.forwarding_enabled = np.ones(3, dtype=bool)
    rate = np.zeros((3, 3))
    for a, b in edges:
        rate[a, b] = rate[b, a] = 1e5
    z = np.zeros((3, 3))
    tr.set_link_state(LinkState(0.0, z + 5.0, z.astype(int), z + 30.0, rate, z, rate > 0))
    return tr


def test_enqueue_representation_keyword():
    cells = [[1, 1, FREE], [2, 1, OCC], [9, 4, FREE]]
    meta = pack_meta("shi_package", 0, 1)
    sizes, frames = [], []
    for kwargs in ({}, {"representation": 0}):                  # default and explicit 0 are the same bytes
        tr = _tr()
        raw = tr._queue
        tr._queue = lambda p, raw=raw: (frames.append(p[1]), raw(p))[1]
        tr.enqueue(_comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 1, 0.0, cells), True, meta, **kwargs)
        sizes.append(dict(tr._sizes))
    assert sizes[0] == sizes[1] and frames[0] == frames[1]
    tr = _tr()
    m = _comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 2, 0.0, cells)
    with pytest.raises(ValueError):
        tr.enqueue(m, representation=COM3_REPR_SHI_R)           # 1 and 2 need metadata
    for bad in (5, -1, True, "shi_r"):
        with pytest.raises(ValueError):
            tr.enqueue(m, meta=meta, representation=bad)
    with pytest.raises(TypeError):
        tr.enqueue(m, False, meta, 1)                           # keyword only
    assert tr.message_count() == 0
    for rep in (COM3_REPR_SHI_R, COM3_REPR_RASTER_ZLIB):
        tr = _tr()
        tr.enqueue(_comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 3, 0.0, cells), direct=True, meta=meta,
                   representation=rep)
        tr.advance(1.0)
        (got,) = tr.apply_delivered()
        assert got.payload == sorted(cells, key=lambda c: (c[1], c[0]))
        assert tr.delivered_meta(tr._key(got)) == meta


def test_s_rep_mo_raster_roundtrip():
    cells = [[x, y, FREE if (x + 2 * y) % 5 else OCC] for y in range(32, 48) for x in range(16, 32) if (x * y) % 4]
    meta = pack_meta("mocha_payload", 7, 3, 12, 40, 500)
    m = _comm.Message(_comm.MessageKind.MAP_DELTA, 3, 3, 4, 9, 1.0, cells)
    data = encode_com3(m, meta, COM3_REPR_RASTER_ZLIB)
    back, got = decode_com3(data)
    assert back.payload == cells and got == meta and back.seq == 9 and back.created_tick == 1.0
    body = data[_MESSAGE_HEADER.size:]
    assert body[0] == COM3_REPR_RASTER_ZLIB
    x0, y0, x1, y1, zlen = struct.unpack("!HHHHI", body[1:13])
    xs, ys = [c[0] for c in cells], [c[1] for c in cells]
    assert (x0, y0, x1, y1) == (min(xs), min(ys), max(xs), max(ys)) == (17, 33, 31, 47)   # AABB inside the tile
    assert 16 <= x0 <= x1 <= 31 and 32 <= y0 <= y1 <= 47
    import zlib
    width, height = x1 - x0 + 1, y1 - y0 + 1
    raw = np.frombuffer(zlib.decompress(body[13:13 + zlen]), dtype=np.uint8)
    codes = np.stack([(raw >> 6) & 3, (raw >> 4) & 3, (raw >> 2) & 3, raw & 3], axis=1).reshape(-1)[:width * height]
    grid = codes.reshape(height, width)                         # row-major: y outer, x inner
    for x, y, v in cells:
        assert grid[y - y0, x - x0] == (0 if v == FREE else 1)
    assert int((codes == 2).sum()) == width * height - len(cells)   # cells not in the list are unknown
    assert set(codes.tolist()) <= {0, 1, 2}                     # three codes, missing cells are unknown
    assert body[13:13 + zlen] == zlib.compress(raw.tobytes(), 1)  # zlib level 1
    with_unknown = cells + [[40, 40, UNKNOWN]]
    m2 = _comm.Message(_comm.MessageKind.MAP_DELTA, 3, 3, 4, 10, 1.0, sorted(with_unknown, key=lambda c: (c[1], c[0])))
    assert decode_com3(encode_com3(m2, meta, COM3_REPR_RASTER_ZLIB))[0].payload == cells


def test_com3_box_decode_errors():
    import zlib
    meta = pack_meta("shi_package", 0, 1)
    m = _comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 1, 0.0, [[1, 1, FREE], [4, 6, OCC]])
    good = encode_com3(m, meta, COM3_REPR_SHI_R)
    head, body = good[:_MESSAGE_HEADER.size], good[_MESSAGE_HEADER.size:]

    def rebuild(new_body):
        h = list(_MESSAGE_HEADER.unpack(head))
        h[-1] = len(new_body)
        return _MESSAGE_HEADER.pack(*h) + new_body
    x0, y0, x1, y1, zlen = struct.unpack("!HHHHI", body[1:13])
    z, tail = body[13:13 + zlen], body[13 + zlen:]
    bad = [
        rebuild(body[:1] + struct.pack("!HHHHI", x1 + 1, y0, x1, y1, zlen) + z + tail),     # x1 < x0
        rebuild(body[:1] + struct.pack("!HHHHI", x0, y0, x1, y1, zlen + 5) + z + tail),     # length past the end
        rebuild(body[:1] + struct.pack("!HHHHI", x0, y0, x1, y1, zlen) + b"\x00" * zlen + tail),   # not zlib
        rebuild(body[:1] + struct.pack("!HHHHI", x0, y0, x1 + 1, y1, zlen) + z + tail),     # code count mismatch
        rebuild(body[:1] + struct.pack("!HHHHI", 0, 0, 5000, 0, zlen) + z + tail),          # box side too large
        good[:-1],
    ]
    unchanged = zlib.compress(bytes([0xFF]), 1)                  # raster with the unchanged code 11
    bad.append(rebuild(bytes([COM3_REPR_RASTER_ZLIB]) + struct.pack("!HHHHI", 0, 0, 0, 0, len(unchanged))
                       + unchanged + tail))
    for data in bad:
        with pytest.raises(Com3DecodeError):
            decode_com3(data)
    for cells in ([[1, 1, 2]], [[-1, 1, FREE]], [[1, 1, FREE], [1, 1, OCC]], [[0, 0, FREE], [5000, 0, FREE]]):
        with pytest.raises(ValueError):
            encode_com3(_comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 1, 0.0, cells), meta, COM3_REPR_SHI_R)
    with pytest.raises(ValueError):
        encode_com3(m, meta, 3)
    empty = _comm.Message(_comm.MessageKind.MAP_DELTA, 0, 0, 1, 1, 0.0, [])
    assert decode_com3(encode_com3(empty, meta, COM3_REPR_SHI_R))[0].payload == []


# ------------------------------------------------------------------------------------------------ 정책 부속
def test_shi_sizes_match_transport():
    for rep in ("compact", "shi_r"):
        f = _fake(2, theta_fb="8", request_s=50.0, representation=rep)
        _give(f, 1, 1, range(1, 10), k=7)
        sizes = {}
        raw = f.policy._issue
        f.policy._issue = lambda env, i, e, t, raw=raw: (sizes.setdefault(i, []).append(e["size"]), raw(env, i, e, t))
        f.links([(0, 1)])
        f.open()
        for _ in range(5):
            f.tick()
        sent = [f.transport._sizes[f.transport._key(m)] for m, _kw, _v in _sent_maps(f, 1, 0)]
        assert sent and sent == sizes[1]


def test_shi_options_and_registry():
    from scripts.gen3 import tune_select as ts      # noqa: E402  (package import of the tuning grid)
    cls = policy_class("shi_ogm_sync")
    assert cls is ShiPolicy and cls.IMPLEMENTED
    grid = ts.candidate_grid("shi_ogm_sync")
    assert len(grid) == 18
    for o in grid:
        assert set(o) == set(ts.GRID_KEYS["shi_ogm_sync"])
        normalize_option_values("shi_ogm_sync", ShiPolicy.OPTION_SCHEMA, o)
    for bad in ({"theta_fb": "16"}, {"representation": "lz4"}, {"source": "know"}, {"request_s": 0}):
        with pytest.raises(ValueError):
            ShiPolicy(2, **bad)
    p = ShiPolicy(2, theta_fb="inf", representation="shi_r")
    assert p.theta == math.inf and p.repr_tag == 1 and p.options == {"representation": "shi_r", "theta_fb": "inf"}
    known = Runs()
    for q in (1, 2, 3, 7, 9):
        known.add(q)
    assert request_window(known, 1) == ((1, 9, 1, [(1, 3), (7, 7), (9, 9)]), 1)


def test_shi_byte_layouts():
    """20.1절 태그 5, 6과 20.2절 Shi 요청의 고정 바이트열, 그리고 최대 요청 904 B(실제 요청 생성 경로)."""
    import base64
    from scripts.gen3 import tune_select as ts      # noqa: E402
    from sim2d_gen3.transport import check_com3_meta
    assert pack_meta("shi_package", 3, 513) == bytes.fromhex("05030201")
    snap = pack_snapshot_meta({2: [(7, 9)], 0: [(1, 3), (5, 5)]})
    assert snap == bytes.fromhex("06" "02" "0002" "00010003" "00050005" "0201" "00070009")
    check_com3_meta(snap)
    assert unpack_snapshot_meta(unpack_meta(snap)[1][0], 3) == {0: [(1, 3), (5, 5)], 2: [(7, 9)]}
    assert len(pack_snapshot_meta({s: [(2 * k + 1, 2 * k + 1) for k in range(8)] for s in range(16)})) == 546
    req = pack_request([(1, 1, 16, 0, [(1, 1), (3, 3)]), (2, 1, 0, 1, [])])
    assert req == bytes.fromhex("01" "0001" "0010" "00" "02" "00010001" "00030003" "02" "0001" "0000" "01" "00")
    assert unpack_request(req, 3) == {1: (1, 16, 0, [(1, 1), (3, 3)]), 2: (1, 0, 1, [])}
    n = ts.N_SOURCES + 1                            # 16 sources besides the requester, 8 ranges each
    p = ShiPolicy(n)
    for s in range(1, n):
        for q in range(1, 40000, 2):
            p.known[0][s].add(q)
    payload = p._request_payload(0, 1)
    assert len(base64.b64decode(payload["z"])) == ts.N_SOURCES * (7 + 8 * 4)
    assert ts._plan_bytes(payload) == ts.max_control_sizes()["shi_request"] == 904


def test_shi_env_smoke_ledgers():
    for opts in ({"theta_fb": "8"}, {"theta_fb": "inf", "representation": "shi_r"}):
        env = Gen3Env(num_agents=3, link_profile="rate1e4",
                      protocol=ProtocolConfig("e2e_message_arq", ack_timeout_s=10.0, max_retries=3, encoding="compact"),
                      share_policy="shi_ogm_sync", share_options=opts, coordination=RULES_OFF, **SMALL)
        env.reset(seed=2)
        pol = FrontierBaseline("r0_nearest")
        w = env.action_width
        for _ in range(12):
            _, _, te, tr, _info = env.step([(int(v) % w, int(v) // w) for v in pol.act(env)])
            if te or tr:
                break
        s = env._gen3_share.extra_summary()
        assert s["packages_created"] > 0 and s["requests"] > 0 and s["responses"] > 0
        assert s["rejected_meta"] == 0 and s["missing_meta"] == 0
        done, total = s["exchange_completion"]
        assert 0 < done <= total == s["requests"]
        m = env._transport.metrics()
        assert m["app_bytes_generated"] == m["app_bytes_delivered"] + m["app_bytes_dropped"] + m["app_bytes_in_flight"]
        assert env._gen3_accept["merged"] > 0 and env._gen3_accept["rejected"] == 0
