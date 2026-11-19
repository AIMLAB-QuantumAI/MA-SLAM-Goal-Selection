"""F1 수정 시험(전송): 원본 CommTransport 회귀(X302), 고정 프레임 손실(X302), 홉 재전송 순서(X3b-03),
compact 범위·오류 종류(X306, X3b-06), 독립 장부 값(X313), 명칭 별칭(X307), 미지원 기능 표기(X3b-05)."""
from dataclasses import replace

import numpy as np
import pytest

from sim2d.comm import CommTransport, Message, MessageKind, TransportConfig, encode_message
from sim2d_gen2.experiment.levels import (LEGACY_PROFILES, LEVELS, legacy_protocol_config, protocol_config,
                                          protocol_overrides)
from sim2d_gen2.link_model import LinkModel, LinkState
from sim2d_gen2.link_profiles import get_profile
from sim2d_gen2.transport import (COMPACT_DELTA_MAX, COMPACT_DELTA_MIN, ROUTING_METRICS,
                                  UNSUPPORTED_ORIGINAL_FEATURES, ProtocolConfig, RealisticTransport,
                                  decode_compact, encode_compact)

CHAIN = np.array([[0, 0], [40, 0], [80, 0]])        # X3b: 0-1 and 1-2 within 50 cells, 0-2 not
GRID = np.zeros((2, 100), int)


def _chain_scenario(tr):
    for k in range(5):
        tr.enqueue(Message(MessageKind.MAP_DELTA, 0, 0, 2, 10+k, float(tr.now), [[i, i, 1] for i in range(40*(k+1))]))
        tr.advance(tr.now+1.0)
    for _ in range(60):
        tr.advance(tr.now+1.0)
    return tr.metrics()


def _pair(name, seed):
    p = get_profile(name)
    st = LinkModel(p, 3).update(CHAIN, GRID, 0.0)
    orig = _chain_scenario(CommTransport(st.adjacency, TransportConfig(loss_probability=p.fixed_frame_loss, seed=seed)))
    new_t = RealisticTransport(3, legacy_protocol_config(), p, seed)
    new_t.set_link_state(st)
    return orig, _chain_scenario(new_t)


# ------------------------------------------------------------------------------------------- X302 regression
def test_legacy_protocol_is_ack_10_seconds():
    assert legacy_protocol_config().ack_timeout_s == 10.0 == TransportConfig().ack_timeout
    for name in ("legacy_rate100", "legacy_loss30"):
        cond = LEVELS[name]
        assert cond.profile in LEGACY_PROFILES and protocol_config(cond).ack_timeout_s == 10.0
    assert protocol_config(LEVELS["nominal"]).ack_timeout_s == ProtocolConfig("e2e_message_arq").ack_timeout_s
    assert protocol_overrides("wifi5_office") == {} and protocol_overrides("loss30") == {"ack_timeout_s": 10.0}


def test_lossless_legacy_matches_original_bytes_and_latency_exactly():
    orig, new = _pair("legacy_equivalent", 0)
    for key in ("bytes_generated", "bytes_attempted", "bytes_received", "bytes_delivered_unique", "retry_count"):
        assert orig[key] == new[key], key
    assert orig["bytes_delivered_unique"] == 6490 and orig["bytes_attempted"] == 13646
    assert np.allclose(orig["end_to_end_latency_ticks"], new["end_to_end_latency_s"], rtol=0, atol=1e-12)


def test_loss30_chain_has_the_original_distribution():
    """60 seeds each. Retries and delivered bytes: means within 4 standard errors of the difference. Exact random
    agreement is not required (the draw order may differ); it was observed in the F1 notes run."""
    o_r, n_r, o_d, n_d = [], [], [], []
    for seed in range(60):
        orig, new = _pair("loss30", seed)
        o_r.append(orig["retry_count"])
        n_r.append(new["retry_count"])
        o_d.append(orig["bytes_delivered_unique"])
        n_d.append(new["bytes_delivered_unique"])
    for a, b in ((o_r, n_r), (o_d, n_d)):
        a, b = np.asarray(a, float), np.asarray(b, float)
        se = np.sqrt(a.var(ddof=1)/len(a) + b.var(ddof=1)/len(b)) + 1e-9
        assert abs(a.mean()-b.mean()) <= 4*se
    assert np.mean(n_r) > 5          # the old length-scaled loss gave far fewer retries (X3b: 2, 0, 6 for seeds 1-3)


@pytest.mark.parametrize("cells", [1, 100])
def test_loss30_frame_loss_is_independent_of_frame_size(cells):
    """2000 frames on one link, protocol 'unreliable' (no ACK, no link retry). Expected loss 0.3 for every frame size;
    tolerance 0.035 (about 3.4 standard errors of sqrt(0.21/2000) = 0.010). The previous length-scaled rule gave
    about 0.02 for the 1-cell message and 0.3 only at 1500 bytes."""
    p = get_profile("loss30")
    st = LinkModel(p, 2).update(np.array([[0, 0], [10, 0]]), GRID, 0.0)
    t = RealisticTransport(2, ProtocolConfig("unreliable", queue_capacity_bytes=10**8), p, 3)
    t.set_link_state(st)
    for i in range(2000):
        t.enqueue(Message(MessageKind.MAP_DELTA, 0, 0, 1, i, 0.0, [[j, j, 1] for j in range(cells)]))
    t.advance(1e4)
    m = t.metrics()
    assert m["loss_trials"] == 2000
    assert abs(m["loss_failures"]/2000 - 0.3) < 0.035
    assert t.frame_loss_probability(0, 1, 10) == t.frame_loss_probability(0, 1, 1400) == 0.3


def test_renamed_legacy_copy_behaves_the_same_on_the_wire():
    base = get_profile("loss30")
    copy = replace(base, name="loss30_copy")
    out = []
    for p in (base, copy):
        st = LinkModel(p, 3).update(CHAIN, GRID, 0.0)
        t = RealisticTransport(3, legacy_protocol_config(), p, 7)
        t.set_link_state(st)
        out.append(_chain_scenario(t))
    for key in ("bytes_attempted", "bytes_delivered_unique", "retry_count", "end_to_end_latency_s"):
        assert out[0][key] == out[1][key]


# ------------------------------------------------------------------------------------------- X3b-03 ordering
def test_hop_retry_keeps_queue_order_and_records_one_wait_per_frame():
    gp = get_profile("wifi5_office")
    pr = replace(gp, max_link_retries=5, cs_range_m=0., mac_efficiency=1., per_ref_bytes=60)
    r = np.array([[0, 1e5], [1e5, 0.]])
    s = LinkState(0, np.ones((2, 2)), np.zeros((2, 2)), np.zeros((2, 2)), r, np.full((2, 2), .4), r > 0)
    retried = 0
    for seed in range(4):
        tr = RealisticTransport(2, ProtocolConfig("hop_arq_only"), pr, seed)
        tr.set_link_state(s)
        for k in range(8):
            tr.enqueue(Message(MessageKind.MAP_DELTA, 0, 0, 1, k, 0.0, [[k, k, 1]]))
        tr.advance(5.0)
        m = tr.metrics()
        assert [x.seq for x in tr.apply_delivered()] == list(range(8))
        assert len(m["queue_wait_s"]) == 8
        assert m["drop_reasons"].get("overflow", 0) == 0
        retried += m["link_retry_count"]
    assert retried > 0                 # the scenario does exercise the retry path


def test_hop_retry_is_not_dropped_by_a_full_queue():
    """A retried frame was already accepted: it must not be re-checked against the queue capacity."""
    gp = get_profile("wifi5_office")
    pr = replace(gp, max_link_retries=3, cs_range_m=0., mac_efficiency=1.)
    m0 = Message(MessageKind.MAP_DELTA, 0, 0, 1, 0, 0.0, [[0, 0, 1]])
    length = len(encode_message(m0))
    r = np.array([[0, 1e5], [1e5, 0.]])
    s = LinkState(0, np.ones((2, 2)), np.zeros((2, 2)), np.zeros((2, 2)), r, np.full((2, 2), .5), r > 0)
    tr = RealisticTransport(2, ProtocolConfig("hop_arq_only", queue_capacity_bytes=length), pr, 0)
    tr.set_link_state(s)

    class FirstLost:
        def __init__(self):
            self.i = 0

        def random(self):
            self.i += 1
            return 0.0 if self.i == 1 else 1.0

        def integers(self, a, b):
            return a

    tr._rng = FirstLost()
    assert tr.enqueue(m0)                                    # transmitting
    assert tr.enqueue(replace(m0, seq=1))                    # waiting: the queue is now full
    tr.advance(5.0)
    assert [x.seq for x in tr.apply_delivered()] == [0, 1]
    assert tr.metrics()["drop_reasons"].get("overflow", 0) == 0 and tr.metrics()["link_retry_count"] == 1


# ------------------------------------------------------------------------------------------- X306, X3b-06
def _m(payload, seq=0):
    return Message(MessageKind.MAP_DELTA, 0, 0, 1, seq, 0.0, payload)


@pytest.mark.parametrize("x", [COMPACT_DELTA_MAX, COMPACT_DELTA_MIN, 2**62, -(2**62), 0, 1, -1])
def test_compact_roundtrip_at_the_delta_bounds(x):
    m = _m([[x, 0, 1], [x, 5, 2]])
    assert decode_compact(encode_compact(m)) == m


@pytest.mark.parametrize("x", [COMPACT_DELTA_MAX+1, COMPACT_DELTA_MIN-1, 2**64, 2**70, -(2**100)])
def test_compact_encoder_rejects_deltas_the_decoder_cannot_read(x):
    with pytest.raises(ValueError):
        encode_compact(_m([[x, 0, 1]]))
    with pytest.raises(ValueError):           # a second cell whose delta from the first is out of range
        encode_compact(_m([[COMPACT_DELTA_MIN, 0, 1], [COMPACT_DELTA_MAX, 0, 1]]))


def test_compact_fuzz_with_boundaries():
    rng = np.random.default_rng(118)
    for i in range(400):
        n = int(rng.integers(0, 60))
        lim = 2**61 if i % 2 else 300
        xs = [int(v) for v in rng.integers(-lim, lim, n)]
        if n and i % 7 == 0:
            xs[0] = 2**62 - 1
        payload = [[x, int(rng.integers(-5, 300)), int(rng.choice([-1, 0, 1, 2]))] for x in xs]
        m = Message(MessageKind.MAP_DELTA, int(rng.integers(0, 2**32)), 0, 1, int(rng.integers(0, 2**62)),
                    float(rng.random()*1e6), payload, int(rng.integers(0, 65536)), int(rng.integers(0, 65536)))
        assert decode_compact(encode_compact(m)) == m


def test_compact_error_kinds_are_documented_value_errors():
    m = _m([[np.int64(5), np.int32(2), np.int8(1)]])
    out = decode_compact(encode_compact(m))
    assert out.payload == [[5, 2, 1]] and all(type(v) is int for v in out.payload[0])
    for bad in (None, 5, "cells", [[1, 2]], [[1.5, 2, 1]], [[1, 2, 3]], [[True, 2, 1]], [[np.bool_(True), 2, 1]], [7]):
        with pytest.raises(ValueError):
            encode_compact(_m(bad))
    other = Message(MessageKind.ACK, 0, 0, 1, 0, 0.0, None)    # non-MAP_DELTA kinds keep the COM1 rules
    assert decode_compact(encode_compact(other)) == other


# ------------------------------------------------------------------------------------------- X313 independent ledger
def test_independent_hand_computed_chain_bytes_and_latency():
    """Two hops 0-1 (800 bit/s) and 1-2 (1600 bit/s), efficiency 1, no loss, no contention, 'unreliable'.
    Hand ledger: wire bytes attempted = 2L, received = 2L, latency = 8L/800 + 8L/1600 seconds."""
    p = replace(get_profile("wifi5_office"), mac_efficiency=1., cs_range_m=0., max_link_retries=0)
    rates = np.zeros((3, 3))
    rates[0, 1] = rates[1, 0] = 800.
    rates[1, 2] = rates[2, 1] = 1600.
    st = LinkState(0., np.ones((3, 3)), np.zeros((3, 3), int), np.zeros((3, 3)), rates, np.zeros((3, 3)), rates > 0)
    t = RealisticTransport(3, ProtocolConfig("unreliable"), p, 0)
    t.set_link_state(st)
    m = Message(MessageKind.MAP_DELTA, 0, 0, 2, 0, 0.0, [[i, i, 1] for i in range(10)])
    L = len(encode_message(m))
    t.enqueue(m)
    t.advance(100.)
    got = t.metrics()
    assert (got["bytes_attempted"], got["bytes_received"], got["app_bytes_generated"], got["app_bytes_delivered"]) == \
        (2*L, 2*L, L, L)
    assert got["end_to_end_latency_s"] == [pytest.approx(8*L/800 + 8*L/1600, abs=1e-12)]
    assert got["app_bytes_dropped"] == 0 and got["app_bytes_in_flight"] == 0


# ------------------------------------------------------------------------------------------- X307, X3b-05 labels
def test_routing_cost_is_named_expected_airtime_with_a_compatible_alias():
    assert "ETT" in ROUTING_METRICS["etx"] and "not the ETX" in ROUTING_METRICS["etx"]
    p = replace(get_profile("wifi5_office"), mac_efficiency=.5)
    rates = np.array([[0, 1e6], [1e6, 0.]])
    st = LinkState(0., np.ones((2, 2)), np.zeros((2, 2), int), np.zeros((2, 2)), rates, np.full((2, 2), .2), rates > 0)
    t = RealisticTransport(2, ProtocolConfig("unreliable"), p, 0)
    t.set_link_state(st)
    assert t.expected_airtime_cost(0, 1) == pytest.approx(1/(1e6*.5*.8))
    assert t.etx_cost(0, 1) == t.expected_airtime_cost(0, 1)
    assert "propagation_delay" in UNSUPPORTED_ORIGINAL_FEATURES
    assert "propagation_delay" in get_profile("wifi5_office").provenance["model_limits"][-1]
