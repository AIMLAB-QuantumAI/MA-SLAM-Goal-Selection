"""Socket-level network emulation for the 2D simulator's communication claims.

``sim2d.comm.CommTransport`` computes bytes, queue waits, latencies, drops and retries by advancing an
in-memory event heap: no byte ever leaves the process. This package is the independent second
measurement. It starts one thread per simulated node, each with its own listening socket on the
loopback interface, and moves the *same* serialized frames through real ``sendall``/``recv`` calls, so
the delivered payload, the drop set and the one-way latencies are produced by the operating system's
network stack rather than by the simulator's own bookkeeping.

This is an **emulation** on one machine. It is not a measured Wi-Fi link, not a radio channel, not a
multi-machine testbed and not hardware. See :mod:`sim2d.network_emulation.profile` for the schema's
provenance guard and ``docs/research/proposal/20261103_network_profile_schema.md`` section "검증 한계"
for the full validity limits. Nothing here licenses the words "real Wi-Fi", "field measurement" or
"measured link" in a paper.

Entry points::

    from sim2d.network_emulation import NetworkProfile, PayloadTrace, replay_trace, build_report

    profile = NetworkProfile.chain(node_count=3, bandwidth_bps=64_000)
    trace = PayloadTrace.from_messages([...])          # same identity/length as the sim's messages
    socket_run = replay_trace(trace, profile)          # real sockets, wall-clock timestamps
    report = build_report(trace, profile, socket_run)  # socket numbers beside CommTransport's

    python -m sim2d.network_emulation demo --out results/network_emulation
"""
from .profile import (
    SCHEMA_VERSION,
    EmulatorSettings,
    LinkProfile,
    NetworkProfile,
    ProfileError,
    ProvenanceBlock,
    TopologyProfile,
    TransportSettings,
    json_schema,
)
from .trace import PayloadTrace, TraceRecord, SimulationRun, simulate_trace
from .socket_relay import SocketNetwork, SocketRunResult
from .replay import replay_trace
from .compare import ComparisonReport, build_report

__all__ = [
    "SCHEMA_VERSION",
    "ComparisonReport",
    "EmulatorSettings",
    "LinkProfile",
    "NetworkProfile",
    "PayloadTrace",
    "ProfileError",
    "ProvenanceBlock",
    "SimulationRun",
    "SocketNetwork",
    "SocketRunResult",
    "TopologyProfile",
    "TraceRecord",
    "TransportSettings",
    "build_report",
    "json_schema",
    "replay_trace",
    "simulate_trace",
]
