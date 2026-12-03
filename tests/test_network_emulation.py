"""Socket-level network emulator: schema, real-socket relay blocking, conditions, horizon, determinism.

These tests drive real loopback sockets, so they take wall-clock time on purpose: a shaped delay is a
real sleep. Tolerances are written against the emulator's measured floor (about 1-2 ms here) rather
than against exact arithmetic, because the quantities under test are measurements.
"""
import json
import socket

import pytest

from sim2d.comm import Message, MessageKind, encode_message
from sim2d.network_emulation import (NetworkProfile, PayloadTrace, ProfileError, SocketNetwork,
                                     TraceRecord, build_report, json_schema, replay_trace, simulate_trace)
from sim2d.network_emulation.comm_formats import FrameFormatDrift, assert_frame_format_matches_comm
from sim2d.network_emulation.profile import (EmulatorSettings, LinkProfile, ProvenanceBlock,
                                             TopologyProfile, iter_profile_fields)
from sim2d.network_emulation.replay import measure_loopback_floor
from sim2d.network_emulation.trace import map_delta_trace

# A->C needs a 3-node chain; the relay is node 1 and only node 1's forwarding is ever varied.
BLOCKED = [True, False, True]


def chain(**kwargs):
    kwargs.setdefault("bandwidth_bps", 4.0e6)
    kwargs.setdefault("ack_timeout_s", 0.3)
    kwargs.setdefault("max_retries", 0)
    kwargs.setdefault("horizon_s", 5.0)
    return NetworkProfile.chain(3, **kwargs)


def three_way_trace():
    """A->C (needs the relay), A->B and B->C (direct, must be unaffected by the relay's gate)."""
    return PayloadTrace(records=[
        TraceRecord("MAP_DELTA", 0, 0, 2, 0, 0.0, [[1, 2, -1]]),
        TraceRecord("MAP_DELTA", 0, 0, 1, 1, 0.0, [[3, 4, 1]]),
        TraceRecord("MAP_DELTA", 1, 1, 2, 2, 0.0, [[5, 6, 1]]),
    ], trace_id="three_way")


def identities(result):
    return sorted(tuple(d.identity) for d in result.delivered_in_horizon)


# ---------------------------------------------------------------------------------------------
# schema
# ---------------------------------------------------------------------------------------------

def test_schema_file_is_valid_and_accepts_a_round_tripped_profile():
    jsonschema = pytest.importorskip("jsonschema")
    schema = json_schema()
    jsonschema.Draft202012Validator.check_schema(schema)
    profile = chain(profile_id="round_trip", propagation_delay_s=0.01, loss_probability=0.1, seed=3)
    payload = profile.to_json()
    jsonschema.Draft202012Validator(schema).validate(payload)
    assert NetworkProfile.from_json(payload).to_json() == payload


def test_schema_documents_every_field_the_dataclasses_emit():
    documented = {name for name, _ in iter_profile_fields()}
    payload = chain(profile_id="fields").to_json()

    def walk(node, prefix=""):
        if isinstance(node, dict):
            for key, value in node.items():
                yield from walk(value, f"{prefix}{key}.")
                if not isinstance(value, (dict, list)):
                    yield f"{prefix}{key}"
        elif isinstance(node, list) and node and isinstance(node[0], dict):
            for key in node[0]:
                yield f"{prefix[:-1]}[].{key}"

    emitted = set(walk(payload))
    emitted.discard("topology.links[].a")   # documented jointly as ".a / .b"
    emitted.discard("topology.links[].b")
    missing = {f for f in emitted if f not in documented and not f.endswith((".notes",))}
    assert missing <= {"topology.node_ids", "topology.relay_nodes", "topology.forward_enabled",
                       "topology.radio_endpoint_enabled"}, missing


def test_provenance_guard_rejects_a_measured_label_in_version_1():
    with pytest.raises(ProfileError, match="reserved for a future schema version"):
        ProvenanceBlock(kind="derived_from_measurement").validate()
    with pytest.raises(ProfileError, match="measured must be false"):
        ProvenanceBlock(measured=True).validate()
    with pytest.raises(ProfileError, match="claim_label is fixed"):
        ProvenanceBlock(claim_label="real Wi-Fi").validate()


def test_emulator_settings_refuse_a_kernel_shaping_or_non_loopback_claim():
    with pytest.raises(ProfileError, match="kernel_traffic_shaping must be false"):
        EmulatorSettings(kernel_traffic_shaping=True).validate()
    with pytest.raises(ProfileError, match="loopback address"):
        EmulatorSettings(bind_host="10.0.0.2").validate()


def test_topology_rejects_a_relay_that_cannot_carry_transit():
    bad = TopologyProfile(node_count=3, links=(LinkProfile(0, 1),), relay_nodes=(2,))
    with pytest.raises(ProfileError, match="declared a relay"):
        bad.validate()


def test_transport_config_refuses_a_non_uniform_profile_instead_of_averaging():
    profile = chain(profile_id="mixed")
    links = (profile.topology.links[0],
             LinkProfile(1, 2, bandwidth_bps=1e3, propagation_delay_s=0.5))
    from dataclasses import replace
    mixed = replace(profile, topology=replace(profile.topology, links=links))
    assert not mixed.uniform_links()
    with pytest.raises(ProfileError, match="refuses a non-uniform profile"):
        mixed.to_transport_config()


def test_node_queue_capacity_is_the_minimum_over_a_nodes_links():
    profile = chain(profile_id="caps")
    from dataclasses import replace
    links = (replace(profile.topology.links[0], queue_capacity_bytes=500),
             replace(profile.topology.links[1], queue_capacity_bytes=4000))
    tight = replace(profile, topology=replace(profile.topology, links=links))
    assert tight.node_queue_capacity(1) == 500     # the relay feeds both links from one transmitter
    assert tight.node_queue_capacity(2) == 4000


def test_byte_format_parity_with_comm_is_checked_not_assumed(monkeypatch):
    import struct
    from sim2d import comm
    assert_frame_format_matches_comm()
    monkeypatch.setattr(comm, "_FRAGMENT_HEADER", struct.Struct("!4sHH"), raising=True)
    with pytest.raises(FrameFormatDrift, match="count different byte layers"):
        assert_frame_format_matches_comm()


# ---------------------------------------------------------------------------------------------
# the sockets are real
# ---------------------------------------------------------------------------------------------

def test_every_node_binds_a_real_loopback_socket_that_is_connectable():
    with SocketNetwork(chain(profile_id="ports")) as net:
        ports = net.ports()
        assert len(ports) == 3 and all(p > 0 for p in ports) and len(set(ports)) == 3
        for port in ports:
            probe = socket.create_connection(("127.0.0.1", port), timeout=2.0)
            probe.close()


def test_delivery_consumes_bytes_that_were_actually_read_off_sockets():
    trace = map_delta_trace(cells_per_message=6, count=2, origin=0, receiver=2)
    result = replay_trace(trace, chain(profile_id="real_bytes"), measure_floor=False)
    assert len(result.delivered_in_horizon) == 2
    # Every compared byte crossed a socket, and the wire carried strictly more (framing + routing header).
    assert result.socket_bytes_read == result.wire_bytes_sent > result.bytes_received > 0
    assert result.tcp_connections == 4          # one per directed edge of the 3-node chain
    assert result.delivered_digest == trace.payload_digest()


# ---------------------------------------------------------------------------------------------
# (a) the 3-node chain's forwarding gate
# ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("action", ["drop", "reset"])
def test_blocked_relay_stops_a_to_c_at_bs_socket_and_leaves_direct_links_alone(action):
    profile = chain(profile_id=f"blocked_{action}", forward_enabled=BLOCKED,
                    blocked_transit_action=action)
    trace = three_way_trace()
    result = replay_trace(trace, profile, measure_floor=False)

    a_to_c, a_to_b, b_to_c = (r.identity for r in trace.records)
    assert a_to_c not in identities(result), "A->C must not reach C while B refuses transit"
    assert a_to_b in identities(result), "A->B is a direct link and must be unaffected"
    assert b_to_c in identities(result), "B->C is a direct link and must be unaffected"

    # The block happened at B, on the wire: B read the frame off its socket before discarding it.
    assert result.drop_reasons["forwarding_disabled"] == 1
    drops = [e for e in result.events_of("drop") if e.get("reason") == "forwarding_disabled"]
    assert len(drops) == 1 and drops[0]["node"] == 1 and drops[0]["envelope_bytes"] > 0
    assert result.socket_bytes_read >= drops[0]["envelope_bytes"]

    if action == "drop":
        assert result.refuse_notices == 1
        assert [e["node"] for e in result.events_of("refuse_sent")] == [1]
        assert [e["node"] for e in result.events_of("refuse_received")] == [0]
    else:
        assert result.transit_resets == 1
        assert [e["node"] for e in result.events_of("transit_reset")] == [1]
        # The previous hop observed the reset on a real socket and re-established the stream.
        assert result.peer_resets_observed >= 1
        assert result.tcp_connections > 4


def test_forwarding_gate_matches_the_simulator_message_for_message():
    profile = chain(profile_id="gate_vs_sim", forward_enabled=BLOCKED)
    trace = three_way_trace()
    socket_run = replay_trace(trace, profile, measure_floor=False)
    sim_run = simulate_trace(trace, profile)
    assert identities(socket_run) == sorted(tuple(i) for i in sim_run.delivered_identities)
    assert socket_run.drop_reasons["forwarding_disabled"] == sim_run.metrics["drop_reasons"]["forwarding_disabled"]
    assert socket_run.delivered_digest == sim_run.delivered_digest


def test_enabling_forwarding_is_the_only_difference_that_lets_a_to_c_through():
    trace = three_way_trace()
    base = chain(profile_id="gate")
    off = replay_trace(trace, base.with_forwarding(1, False), measure_floor=False)
    on = replay_trace(trace, base.with_forwarding(1, True), measure_floor=False)
    a_to_c = trace.records[0].identity
    assert a_to_c not in identities(off)
    assert a_to_c in identities(on)
    assert len(identities(on)) == 3


# ---------------------------------------------------------------------------------------------
# (b) conditions produce the expected qualitative difference
# ---------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def conditions():
    """One replay per condition on the same trace, plus the simulator's numbers for each."""
    trace = map_delta_trace(cells_per_message=8, count=3, origin=0, receiver=2, trace_id="conditions")
    specs = {
        "no_impairment": dict(bandwidth_bps=4.0e6),
        "bandwidth_limited": dict(bandwidth_bps=2.0e4),
        "delayed": dict(bandwidth_bps=4.0e6, propagation_delay_s=0.05),
        # Loss and the retry budget are chosen so that this seed delivers *some* but not all messages:
        # a run with zero deliveries would make the payload-integrity check vacuous. The draws are
        # seeded, so this is a fixed outcome, not a probabilistic hope.
        "lossy": dict(bandwidth_bps=4.0e6, loss_probability=0.4, max_retries=2),
    }
    out = {}
    for name, spec in specs.items():
        profile = chain(profile_id=name, ack_timeout_s=0.3, horizon_s=8.0, **spec)
        run = replay_trace(trace, profile, measure_floor=True)
        out[name] = (profile, build_report(trace, profile, run, label=name))
    return trace, out


def test_no_impairment_reproduces_the_simulators_byte_and_delivery_accounting(conditions):
    trace, runs = conditions
    _profile, report = runs["no_impairment"]
    for row in report.byte_rows():
        assert row["delta"] == 0, f"{row['quantity']} differs: {row}"
    assert report.socket_run.drop_reasons == {} == report.sim_run.metrics["drop_reasons"]
    assert len(report.socket_run.delivered_in_horizon) == report.sim_run.delivered_in_horizon == len(trace)
    assert report.socket_run.delivered_digest == report.sim_run.delivered_digest == trace.payload_digest()


def test_bandwidth_limit_raises_latency_and_airtime_in_both_engines(conditions):
    _trace, runs = conditions
    free = runs["no_impairment"][1]
    slow = runs["bandwidth_limited"][1]
    assert slow.socket_run.latency_summary()["mean"] > 20 * free.socket_run.latency_summary()["mean"]
    assert slow.socket_run.radio_active_s > 50 * free.socket_run.radio_active_s
    # The two engines agree on the shaped airtime, which is the quantity the bandwidth limit sets.
    assert slow.socket_run.radio_active_s == pytest.approx(
        slow.sim_run.metrics["radio_active_ticks"], rel=0.05)
    sim_latencies = slow.sim_run.metrics["end_to_end_latency_ticks"]
    assert slow.socket_run.latency_summary()["mean"] == pytest.approx(
        sum(sim_latencies) / len(sim_latencies), rel=0.1)


def test_propagation_delay_adds_one_delay_per_hop_above_the_measurement_floor(conditions):
    _trace, runs = conditions
    free = runs["no_impairment"][1]
    delayed = runs["delayed"][1]
    floor = delayed.socket_run.loopback_floor_s
    assert floor is not None and floor < 0.02, f"measurement floor {floor} is too coarse for a 50 ms delay"
    added = delayed.socket_run.latency_summary()["min"] - free.socket_run.latency_summary()["min"]
    assert added == pytest.approx(0.100, abs=0.015), "two hops of 50 ms should appear once each"
    # The report must call this row comparable, because the simulated value clears the floor.
    row = next(r for r in delayed.latency_rows() if r["quantity"] == "latency_min")
    assert row["comparability"].startswith("comparable")


def test_loss_drops_frames_and_costs_deliveries_in_both_engines(conditions):
    _trace, runs = conditions
    lossy = runs["lossy"][1]
    assert lossy.socket_run.drop_reasons.get("loss", 0) > 0
    assert lossy.sim_run.metrics["drop_reasons"].get("loss", 0) > 0
    assert len(lossy.socket_run.delivered_in_horizon) < 3
    assert lossy.socket_run.undelivered_backlog > 0
    # Whatever did arrive arrived intact: loss costs messages, it never corrupts them.
    integrity = next(r for r in lossy.delivery_rows() if r["quantity"] == "delivered_payload_matches_trace")
    assert integrity["socket"] is True and integrity["sim"] is True
    assert 0 < len(lossy.socket_run.delivered_envelopes) < 3
    # The report must not present the loss delta as an error, because the draws come from two sources.
    row = next(r for r in lossy.byte_rows() if r["quantity"] == "bytes_attempted")
    assert "different sources" in row["comparability"]


def test_the_four_conditions_are_mutually_distinguishable(conditions):
    _trace, runs = conditions
    latency = {name: report.socket_run.latency_summary()["mean"] for name, (_profile, report) in runs.items()}
    assert latency["no_impairment"] < latency["delayed"]
    assert latency["no_impairment"] < latency["bandwidth_limited"]
    assert runs["lossy"][1].socket_run.drop_reasons.get("loss", 0) > 0
    for name in ("no_impairment", "bandwidth_limited", "delayed"):
        assert runs[name][1].socket_run.drop_reasons == {}, name


def test_report_states_one_byte_layer_and_the_horizon_rule(conditions):
    _trace, runs = conditions
    payload = runs["no_impairment"][1].to_json()
    assert "application envelope" in payload["counted_byte_layer"]
    assert "TCP/IP headers are excluded" in payload["counted_byte_layer"]
    assert "not an in-horizon delivery" in payload["horizon_rule"]
    assert "no round-trip time is halved" in payload["one_way_latency_rule"]
    markdown = runs["no_impairment"][1].to_markdown()
    assert "Validity limits" in markdown and "socket-level emulation" in markdown
    assert json.loads(json.dumps(payload))   # the report is serializable as written


# ---------------------------------------------------------------------------------------------
# (c) horizon boundary
# ---------------------------------------------------------------------------------------------

def test_a_message_completing_after_the_deadline_is_not_an_in_horizon_delivery():
    """One message on a link so slow it cannot finish inside the horizon.

    The emulator keeps running past the horizon so the late completion is *observed* and reported
    separately, rather than being invisible. ``CommTransport.advance(horizon)`` must agree that nothing
    was delivered, because it only processes events at or before the clock.
    """
    message_bytes = len(encode_message(Message(MessageKind.MAP_DELTA, 0, 0, 2, 0, 0.0, [[1, 2, -1]])))
    rate = 2_000.0                                   # bits per second
    per_hop = 8 * message_bytes / rate
    horizon = per_hop * 1.2                          # past one hop, nowhere near two
    profile = chain(profile_id="horizon_edge", bandwidth_bps=rate, horizon_s=horizon,
                    ack_timeout_s=30.0, max_retries=0)
    trace = PayloadTrace(records=[TraceRecord("MAP_DELTA", 0, 0, 2, 0, 0.0, [[1, 2, -1]])],
                         trace_id="horizon_edge")

    result = replay_trace(trace, profile, post_horizon_s=3 * per_hop, measure_floor=False)
    assert result.delivered_in_horizon == [], "a completion after horizon_s is not an in-horizon delivery"
    assert len(result.delivered_after_horizon) == 1, "the late completion must still be observed"
    late = result.delivered_after_horizon[0]
    assert late.completed_mono_s > horizon
    assert late.latency_s == pytest.approx(2 * per_hop, abs=0.05)
    assert result.latencies_in_horizon_s == []

    sim_run = simulate_trace(trace, profile)
    assert sim_run.delivered_in_horizon == 0, "the simulator applies the same boundary rule"

    report = build_report(trace, profile, result, sim_run=sim_run, label="horizon_edge")
    row = next(r for r in report.delivery_rows() if r["quantity"] == "delivered_in_horizon")
    assert row["socket"] == row["sim"] == 0
    late_row = next(r for r in report.delivery_rows() if r["quantity"] == "delivered_after_horizon")
    assert late_row["socket"] == 1 and late_row["sim"] is None


def test_a_message_completing_just_inside_the_deadline_does_count():
    message_bytes = len(encode_message(Message(MessageKind.MAP_DELTA, 0, 0, 2, 0, 0.0, [[1, 2, -1]])))
    rate = 2_000.0
    per_hop = 8 * message_bytes / rate
    profile = chain(profile_id="horizon_inside", bandwidth_bps=rate, horizon_s=4 * per_hop,
                    ack_timeout_s=30.0, max_retries=0)
    trace = PayloadTrace(records=[TraceRecord("MAP_DELTA", 0, 0, 2, 0, 0.0, [[1, 2, -1]])],
                         trace_id="horizon_inside")
    result = replay_trace(trace, profile, measure_floor=False)
    assert len(result.delivered_in_horizon) == 1
    assert result.delivered_after_horizon == []
    assert simulate_trace(trace, profile).delivered_in_horizon == 1


# ---------------------------------------------------------------------------------------------
# (d) determinism
# ---------------------------------------------------------------------------------------------

def test_replaying_the_same_trace_twice_with_the_same_seed_is_deterministic():
    """Decisions repeat; wall-clock times do not, and the digest deliberately excludes them."""
    trace = map_delta_trace(cells_per_message=8, count=4, origin=0, receiver=2, trace_id="determinism")
    profile = chain(profile_id="determinism", loss_probability=0.5, seed=12345,
                    ack_timeout_s=0.25, max_retries=2, horizon_s=8.0)
    first = replay_trace(trace, profile, measure_floor=False)
    second = replay_trace(trace, profile, measure_floor=False)

    assert first.deterministic_digest() == second.deterministic_digest()
    assert sorted(first.link_decisions) == sorted(second.link_decisions)
    assert identities(first) == identities(second)
    assert first.delivered_digest == second.delivered_digest
    assert first.drop_reasons == second.drop_reasons
    assert first.retry_count == second.retry_count
    assert first.bytes_attempted == second.bytes_attempted
    assert first.drop_reasons.get("loss", 0) > 0, "the seed must actually be exercising the loss path"
    # Timings are measurements, so they are expected to differ and are not part of the digest.
    assert first.wall_duration_s != second.wall_duration_s


def test_a_different_seed_changes_the_drop_set():
    trace = map_delta_trace(cells_per_message=8, count=4, origin=0, receiver=2, trace_id="seeds")
    digests = set()
    for seed in (1, 2, 3):
        profile = chain(profile_id=f"seed{seed}", loss_probability=0.5, seed=seed,
                        ack_timeout_s=0.25, max_retries=1, horizon_s=8.0)
        digests.add(replay_trace(trace, profile, measure_floor=False).deterministic_digest())
    assert len(digests) > 1, "the seed must change which frames are dropped"


def test_the_trace_round_trips_through_a_file_without_changing_a_byte(tmp_path):
    trace = map_delta_trace(cells_per_message=5, count=3, origin=0, receiver=2, trace_id="round_trip")
    path = trace.write(tmp_path / "trace.json")
    reread = PayloadTrace.read(path)
    assert reread.payload_digest() == trace.payload_digest()
    assert [r.envelope_bytes for r in reread] == [r.envelope_bytes for r in trace]
    assert reread.identities() == trace.identities()


def test_report_write_produces_the_full_artifact_set(tmp_path):
    trace = map_delta_trace(cells_per_message=6, count=2, origin=0, receiver=2, trace_id="artifacts")
    profile = chain(profile_id="artifacts")
    report = build_report(trace, profile, replay_trace(trace, profile, measure_floor=False))
    paths = report.write(tmp_path / "run")
    for key in ("report_json", "report_md", "profile", "trace", "events"):
        assert paths[key].exists() and paths[key].stat().st_size > 0, key
    payload = json.loads(paths["report_json"].read_text(encoding="utf-8"))
    assert payload["profile"]["provenance"]["measured"] is False
    assert any("not a measured physical radio channel" in limit for limit in payload["validity_limits"])
    assert NetworkProfile.read(paths["profile"]).to_json() == profile.to_json()
    events = [json.loads(line) for line in paths["events"].read_text(encoding="utf-8").splitlines()]
    assert {"send", "arrival", "deliver"} <= {e["event"] for e in events}
    assert all(e["t_unix_ns"] > 0 for e in events), "every event carries an OS wall-clock timestamp"


def test_loopback_floor_is_measured_not_assumed():
    floor = measure_loopback_floor(samples=5)
    assert 0.0 < floor < 0.05, f"implausible loopback floor {floor} s"
