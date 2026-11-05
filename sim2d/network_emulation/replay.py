"""Replay a payload trace through the real socket emulator and collect independent logs.

The trace that comes out of the simulator records *what* was sent (identity, length, origin,
destination, metadata, injection tick). :func:`replay_trace` does not consult any simulator metric: it
starts the emulated network, pushes every record onto a real socket at its scheduled wall-clock time,
and lets the OS produce the send, receive and arrival timestamps. The resulting
:class:`~sim2d.network_emulation.socket_relay.SocketRunResult` is therefore a second, independent
measurement of the same trace, not a re-reading of the first one.

Two measurement hygiene steps are built in:

* **Loopback floor.** Before the trace, an unimpaired probe message is sent across one link and timed.
  That number (``loopback_floor_s``) is the resolution limit of everything else in the run: a
  propagation delay or a latency difference smaller than it is not a measurement, it is noise. The
  probe runs on its own network instance so it cannot contaminate the trace's counters.
* **One-way, same-clock latency.** Latency is ``completion - scheduled injection``, both from
  ``time.perf_counter()`` in one process. No round-trip time is halved anywhere, and no external ping
  tool is involved.
"""
from __future__ import annotations

import time
from dataclasses import replace
from typing import Optional

from ..comm import Message, MessageKind
from .profile import LinkProfile, NetworkProfile, TopologyProfile
from .socket_relay import SocketNetwork, SocketRunResult, precise_sleep
from .trace import PayloadTrace

#: Extra seconds to keep the network alive past the horizon so late completions can still be observed
#: (and reported as out-of-horizon) instead of being invisible.
DEFAULT_POST_HORIZON_S = 2.0
#: Worst-case wall time for one replay, so a stalled run fails instead of hanging a test suite.
DEFAULT_MAX_RUN_S = 120.0


def measure_loopback_floor(*, samples: int = 5, bind_host: str = "127.0.0.1") -> float:
    """One-way delivery time of a tiny message over an unimpaired 2-node loopback link, in seconds.

    This is the emulator's own overhead: thread wakeups, the GIL, ``sendall``/``recv``, the length
    prefix and the framing. Any shaped delay below it is unresolvable. The median of ``samples`` is
    returned because the first sample pays one-off costs (JIT-free Python still warms caches, and the
    first ``connect`` is slower than the rest).
    """
    profile = NetworkProfile(
        profile_id="loopback_floor", description="unimpaired 2-node probe; measures emulator overhead",
        seed=0, horizon_s=10.0,
        topology=TopologyProfile(node_count=2, links=(LinkProfile(0, 1, bandwidth_bps=1e12),)))
    profile = replace(profile, emulator=replace(profile.emulator, bind_host=bind_host))
    profile.validate()
    latencies = []
    with SocketNetwork(profile) as net:
        for i in range(max(1, samples)):
            message = Message(MessageKind.POSITION, 0, 0, 1, i, 0.0, [0, 0])
            net.inject(message, created_mono_s=net.now)
            deadline = time.perf_counter() + 5.0
            while len(net._deliveries) <= i and time.perf_counter() < deadline:
                time.sleep(0)   # yield, never spin: a GIL-holding spin here starves the node threads
            if len(net._deliveries) > i:
                latencies.append(net._deliveries[i].latency_s)
    if not latencies:
        raise RuntimeError("loopback floor probe delivered nothing; the emulator could not reach itself")
    latencies.sort()
    return latencies[len(latencies) // 2]


def replay_trace(trace: PayloadTrace, profile: NetworkProfile, *,
                 post_horizon_s: float = DEFAULT_POST_HORIZON_S,
                 max_run_s: float = DEFAULT_MAX_RUN_S,
                 measure_floor: bool = True,
                 network: Optional[SocketNetwork] = None) -> SocketRunResult:
    """Push ``trace`` through real sockets under ``profile`` and return what the OS reported.

    Injection is scheduled: record ``i`` goes out at ``created_tick * tick_seconds`` seconds after the
    network starts, so a trace with spaced ticks keeps its spacing. The run ends when the network is
    quiescent (nothing queued, nothing in flight, nothing waiting for an ACK) or when
    ``horizon_s + post_horizon_s`` elapses, whichever comes first; ``max_run_s`` is the hard stop that
    turns a stall into a finished run with a visible backlog rather than a hang.
    """
    profile.validate()
    floor = measure_loopback_floor(bind_host=profile.emulator.bind_host) if measure_floor else None

    owned = network is None
    net = network or SocketNetwork(profile)
    if owned:
        net.start()
    try:
        scale = float(profile.tick_seconds)
        for record in trace.records:
            scheduled = float(record.created_tick) * scale
            remaining = scheduled - net.now
            if remaining > 0:
                precise_sleep(remaining)
            net.inject(record.to_message(), created_mono_s=scheduled)
        limit = min(float(max_run_s), float(profile.horizon_s) + float(post_horizon_s))
        while net.now < limit and not net.quiescent():
            time.sleep(2e-4)   # a real sleep releases the GIL; a spin here would slow every node thread
    finally:
        if owned:
            net.stop()
    return net.result(loopback_floor_s=floor)
