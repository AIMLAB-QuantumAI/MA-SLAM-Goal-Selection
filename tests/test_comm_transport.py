"""Serialized transport fixtures; no map/task integration or training."""
import numpy as np
import pytest

from sim2d.comm import (CommConfig, CommTransport, Message, MessageKind, TransportConfig,
                       comm_graph, decode_message, encode_message, metrics)


LINK = np.array([[False, True], [True, False]])
CHAIN = np.array([[False, True, False], [True, False, True], [False, True, False]])


def message(receiver=1, seq=0, payload=None):
    return Message(MessageKind.MAP_DELTA, 0, 0, receiver, seq, 0.0,
                   [[1, 2, -1]] if payload is None else payload)


def test_single_link_serialized_bytes_and_exact_latency():
    msg = message()
    size = len(encode_message(msg))
    transport = CommTransport(LINK, TransportConfig(rate_bps=800, propagation_delay=2))
    assert transport.enqueue(msg)
    arrival = 8 * size / 800 + 2
    transport.advance(arrival - 1e-8)
    assert transport.apply_delivered() == []
    transport.advance(arrival)
    received = transport.apply_delivered()
    assert [encode_message(m) for m in received] == [encode_message(msg)]
    stats = transport.metrics()
    assert stats["bytes_received"] == size
    assert stats["bytes_delivered_unique"] == size
    assert stats["end_to_end_latency_ticks"] == pytest.approx([arrival])
    assert stats["radio_active_ticks"] == pytest.approx(8 * size / 800)
    transport.advance(20)
    assert transport.metrics()["unacknowledged_backlog"] == 0


def test_capacity_limited_fifo_wait_and_overflow():
    size = len(encode_message(message()))
    transport = CommTransport(LINK, TransportConfig(rate_bps=8, queue_capacity_bytes=size,
                                                    ack_timeout=1000, max_retries=0))
    assert transport.enqueue(message(seq=0))
    assert transport.enqueue(message(seq=1))
    assert not transport.enqueue(message(seq=2))
    assert transport.metrics()["drop_reasons"]["overflow"] == 1
    transport.advance(size * 2)
    assert transport.metrics()["drop_reasons"]["overflow"] >= 1  # ACKs also use the bounded queue
    assert max(transport.metrics()["queue_wait_ticks"]) == pytest.approx(size)
    assert [m.seq for m in transport.apply_delivered()] == [0, 1]


def test_total_loss_no_state_change_retry_and_backlog():
    msg = message()
    size = len(encode_message(msg))
    transport = CommTransport(LINK, TransportConfig(rate_bps=800, loss_probability=1,
                                                    ack_timeout=2, max_retries=2))
    belief = {}
    transport.enqueue(msg)
    transport.advance(100)
    for delivered in transport.apply_delivered():
        belief[delivered.seq] = delivered.payload
    assert belief == {}
    stats = transport.metrics()
    assert stats["bytes_attempted"] == 3 * size
    assert stats["bytes_delivered_unique"] == 0
    assert stats["retry_count"] == 2
    assert stats["undelivered_backlog"] == stats["unacknowledged_backlog"] == 1
    assert stats["drop_reasons"] == {"loss": 3, "retry_exhausted": 1}


def test_three_node_chain_hop_cost_and_forwarding_gate():
    config = TransportConfig(rate_bps=800, propagation_delay=1, ack_timeout=100)
    msg = message(receiver=2)
    size = len(encode_message(msg))
    arrival = 2 * (8 * size / config.rate_bps + config.propagation_delay)
    transport = CommTransport(CHAIN, config)
    transport.enqueue(msg)
    transport.advance(arrival)
    assert transport.apply_delivered() == [msg]
    stats = transport.metrics()
    assert stats["bytes_received"] == 2 * size
    ack = Message(MessageKind.ACK, 2, 2, 0, 0, arrival, [0, 2, 1, 0, 1])
    assert stats["bytes_attempted"] == 2 * size + len(encode_message(ack))
    assert stats["end_to_end_latency_ticks"] == pytest.approx([arrival])
    blocked = CommTransport(CHAIN, config)
    blocked.forwarding_enabled[1] = False
    blocked.enqueue(msg)
    blocked.enqueue(message(receiver=1, seq=1))
    blocked.advance(20)
    assert [m.receiver for m in blocked.apply_delivered()] == [1]
    assert blocked.metrics()["drop_reasons"]["forwarding_disabled"] == 1
    assert blocked.metrics()["undelivered_backlog"] == 1


def test_lost_ack_retransmits_bytes_but_delivers_information_once():
    class LossSequence:
        def __init__(self):
            self.values = iter([1.0, 0.0, 1.0, 1.0])

        def random(self):
            return next(self.values)

    transport = CommTransport(LINK, TransportConfig(rate_bps=800, loss_probability=0.5,
                                                    ack_timeout=5, max_retries=1))
    transport._rng = LossSequence()  # data, lost ACK, duplicate data, delivered ACK
    msg = message()
    size = len(encode_message(msg))
    transport.enqueue(msg)
    transport.advance(20)
    assert transport.apply_delivered() == [msg]
    assert transport.apply_delivered() == []
    stats = transport.metrics()
    assert stats["bytes_delivered_unique"] == size
    assert stats["bytes_attempted"] > 2 * size
    assert stats["retry_count"] == 1
    assert stats["unacknowledged_backlog"] == stats["undelivered_backlog"] == 0


def test_horizon_boundary_requires_complete_reassembly():
    msg = message(payload=[[i, i, -1] for i in range(30)])
    encoded = encode_message(msg)
    mtu = 80
    payload_per_fragment = mtu - 12
    fragments = (len(encoded) + payload_per_fragment - 1) // payload_per_fragment
    wire_size = len(encoded) + 12 * fragments
    transport = CommTransport(LINK, TransportConfig(rate_bps=800, mtu=mtu, ack_timeout=100))
    transport.enqueue(msg)
    finish = 8 * wire_size / 800
    transport.advance(finish - 1e-8)
    snapshot = transport.metrics()
    assert transport.apply_delivered() == []
    assert snapshot["bytes_delivered_unique"] == 0
    assert snapshot["undelivered_backlog"] == 1
    transport.advance(finish + 1e-8)
    assert [encode_message(m) for m in transport.apply_delivered()] == [encoded]
    assert transport.metrics()["bytes_received"] == wire_size
    assert snapshot["bytes_delivered_unique"] == 0


@pytest.mark.parametrize("kind", list(MessageKind))
def test_codec_distinct_kinds_and_canonical_payload(kind):
    first = Message(kind, 0, 0, 1, 3, 0.0, {"b": [1, 2], "a": "cell"})
    second = Message(kind, 0, 0, 1, 3, 0.0, {"a": "cell", "b": [1, 2]})
    assert encode_message(first) == encode_message(second)
    assert decode_message(encode_message(first)) == first
    assert encode_message(first)[4] == int(kind)


def test_seed_reproducibility_and_legacy_metrics():
    config = TransportConfig(loss_probability=0.4, seed=42)
    transports = [CommTransport(LINK, config) for _ in range(2)]
    for transport in transports:
        transport.enqueue(message())
        transport.advance(100)
    assert transports[0].metrics() == transports[1].metrics()
    state = comm_graph(np.array([[0, 0], [100, 100]]), np.zeros(2), CommConfig())
    old = metrics(state, ["a", "b"])
    assert set(old) == {"num_components", "largest_fraction", "isolated_ids", "relay_ids"}
    extended = metrics(state, ["a", "b"], transports[0])
    assert {k: extended[k] for k in old} == old
