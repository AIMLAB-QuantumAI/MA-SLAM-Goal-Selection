"""Comparison report: socket-measured quantities beside the simulator's own, on one fixed trace.

The report exists to answer one question honestly: for the same trace and the same profile, do the
numbers ``sim2d.comm.CommTransport`` computes in memory match what a real socket path produces?

Rules the report enforces rather than assumes
---------------------------------------------
* **One byte layer on both sides.** Both columns count the application envelope (``COM1`` header +
  JSON payload) plus the ``FRG1`` fragment header when a message is fragmented. Neither counts TCP or
  IP headers; the emulator's own length prefix and routing header are reported separately as
  ``wire_bytes_sent`` and never mixed into the compared totals. The layer string is printed in the
  report so a reader cannot be mistaken about it.
* **One horizon rule on both sides.** A message whose last fragment is reassembled after the horizon
  is not a delivery for either engine. ``CommTransport.advance(now)`` already works that way; the
  socket run applies ``horizon_s`` to its own wall-clock completion times and reports late completions
  separately.
* **No cross-engine latency identity claim.** Simulated latency is an exact arithmetic consequence of
  the configured rate and delay; measured latency additionally contains thread wakeups, the GIL and
  the loopback stack. The report prints the measured floor and marks a latency row as comparable only
  when the simulated value is larger than that floor. Differences below the floor are labelled
  ``below_measurement_floor`` instead of being interpreted.
* **No claim that loss outcomes coincide.** The two engines draw loss from different sources (a
  sequential RNG stream versus a keyed per-frame digest), so at the same loss probability they drop
  different frames by design. Byte and delivery totals under loss are therefore compared as "same
  qualitative regime", and the report says so in ``comparability`` rather than reporting a delta as if
  it were an error.
"""
from __future__ import annotations

import json
import platform
import socket as _socket
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .profile import NetworkProfile
from .socket_relay import COUNTED_BYTE_LAYER, SocketRunResult, _summary
from .trace import PayloadTrace, SimulationRun, simulate_trace

#: Byte totals must agree exactly when nothing is impaired; these are the rows that claim equality.
EXACT_BYTE_ROWS = ("bytes_generated", "bytes_attempted", "bytes_received", "bytes_delivered_unique")


@dataclass
class ComparisonReport:
    """Socket-measured and simulated quantities for one trace, plus the caveats that bound them."""

    profile: NetworkProfile
    trace: PayloadTrace
    socket_run: SocketRunResult
    sim_run: SimulationRun
    label: str = ""
    created_unix_s: float = field(default_factory=time.time)

    # -- derived views ---------------------------------------------------------------------

    @property
    def impaired(self) -> bool:
        """True when any link shapes bandwidth-beyond-instant, delays, or loses."""
        return any(link.loss_probability > 0.0 or link.propagation_delay_s > 0.0 for link in self.profile.topology.links)

    @property
    def lossy(self) -> bool:
        return any(link.loss_probability > 0.0 for link in self.profile.topology.links)

    def byte_rows(self) -> List[Dict[str, Any]]:
        sim = self.sim_run.metrics
        sock = self.socket_run.metrics()
        rows = []
        for name in EXACT_BYTE_ROWS:
            socket_value, sim_value = int(sock[name]), int(sim[name])
            rows.append({"quantity": name, "socket": socket_value, "sim": sim_value,
                         "delta": socket_value - sim_value,
                         "comparability": "exact match expected" if not self.lossy else
                         "same regime only: the two engines draw loss from different sources"})
        return rows

    def delivery_rows(self) -> List[Dict[str, Any]]:
        socket_ids = sorted(tuple(d.identity) for d in self.socket_run.delivered_in_horizon)
        sim_ids = sorted(tuple(i) for i in self.sim_run.delivered_identities)
        return [
            {"quantity": "delivered_in_horizon", "socket": len(socket_ids), "sim": len(sim_ids),
             "delta": len(socket_ids) - len(sim_ids), "comparability": "exact match expected"
             if not self.lossy else "same regime only"},
            {"quantity": "delivered_after_horizon", "socket": len(self.socket_run.delivered_after_horizon),
             "sim": None, "delta": None,
             "comparability": "socket only: CommTransport.advance(now) never materialises a late arrival"},
            {"quantity": "delivered_identity_set_equal", "socket": socket_ids == sim_ids, "sim": None,
             "delta": None, "comparability": "the two engines delivered the same message identities"},
            {"quantity": "delivered_payload_digest_equal",
             "socket": self.socket_run.delivered_digest == self.sim_run.delivered_digest, "sim": None,
             "delta": None,
             "comparability": "byte-for-byte equality of the reassembled envelopes both engines handed up"
             if not self.lossy else
             "expected to differ under loss: the engines lose different messages, so they hand up "
             "different subsets"},
            {"quantity": "delivered_payload_matches_trace", "socket": self._matches_trace(
                self.socket_run.delivered_envelopes), "sim": self._matches_trace(
                self.sim_run.delivered_envelopes), "delta": None,
             "comparability": "every envelope that *was* delivered is byte-identical to the trace's; this must "
                              "hold under loss too, because loss costs messages and never corrupts them"},
        ]

    def _matches_trace(self, delivered: Dict[Tuple[int, ...], bytes]) -> bool:
        """True when every delivered envelope is byte-identical to the trace record of that identity."""
        from ..comm import encode_message
        expected = {r.identity: encode_message(r.to_message()) for r in self.trace.records}
        return all(identity in expected and expected[identity] == payload
                   for identity, payload in delivered.items())

    def latency_rows(self) -> List[Dict[str, Any]]:
        """Latency distribution on both sides. Socket values are seconds of wall clock; simulated values
        are ticks read as seconds (``tick_seconds == 1.0``), i.e. arithmetic, not measurement."""
        sock = _summary(self.socket_run.latencies_in_horizon_s)
        sim = _summary(self.sim_run.metrics.get("end_to_end_latency_ticks", []))
        floor = self.socket_run.loopback_floor_s
        rows = []
        for stat in ("count", "min", "mean", "median", "p95", "max"):
            socket_value, sim_value = sock[stat], sim[stat]
            if stat == "count":
                note = "exact match expected" if not self.lossy else "same regime only"
            elif floor is None or sim_value is None:
                note = "no measurement floor available"
            elif sim_value > floor:
                note = f"comparable: simulated value exceeds the {floor * 1e3:.3f} ms measurement floor"
            else:
                note = f"below_measurement_floor: simulated {sim_value * 1e3:.3f} ms <= floor {floor * 1e3:.3f} ms"
            rows.append({"quantity": f"latency_{stat}", "socket": socket_value, "sim": sim_value,
                         "delta": None if (socket_value is None or sim_value is None or stat == "count")
                         else socket_value - sim_value, "comparability": note})
        return rows

    def drop_rows(self) -> List[Dict[str, Any]]:
        sock = self.socket_run.drop_reasons
        sim = self.sim_run.metrics.get("drop_reasons", {})
        rows = []
        for reason in sorted(set(sock) | set(sim)):
            note = "exact match expected" if not self.lossy else "same regime only"
            if reason == "link_error":
                note = "socket only: a real socket write failed (no analogue in the sim)"
            rows.append({"quantity": f"drop:{reason}", "socket": int(sock.get(reason, 0)),
                         "sim": int(sim.get(reason, 0)),
                         "delta": int(sock.get(reason, 0)) - int(sim.get(reason, 0)), "comparability": note})
        return rows

    def backlog_rows(self) -> List[Dict[str, Any]]:
        sim = self.sim_run.metrics
        sock = self.socket_run.metrics()
        rows = []
        for name in ("retry_count", "undelivered_backlog", "unacknowledged_backlog", "queued_bytes"):
            rows.append({"quantity": name, "socket": int(sock[name]), "sim": int(sim[name]),
                         "delta": int(sock[name]) - int(sim[name]),
                         "comparability": "exact match expected" if not self.lossy else "same regime only"})
        rows.append({"quantity": "radio_active", "socket": self.socket_run.radio_active_s,
                     "sim": sim["radio_active_ticks"],
                     "delta": self.socket_run.radio_active_s - float(sim["radio_active_ticks"]),
                     "comparability": "socket value is slept airtime, so it carries the sleep resolution error"})
        queue_sock = _summary(self.socket_run.queue_wait_s)
        queue_sim = _summary(sim.get("queue_wait_ticks", []))
        for stat in ("count", "mean", "max"):
            rows.append({"quantity": f"queue_wait_{stat}", "socket": queue_sock[stat], "sim": queue_sim[stat],
                         "delta": None, "comparability": "socket queue waits include thread scheduling latency"})
        return rows

    def socket_only_rows(self) -> List[Dict[str, Any]]:
        """Quantities only a real socket path can report; they have no simulated counterpart at all."""
        s = self.socket_run
        return [
            {"quantity": "wire_bytes_sent", "value": s.wire_bytes_sent,
             "note": "envelope + 4-byte length prefix + NET1 routing header, summed over every sendall()"},
            {"quantity": "socket_bytes_read", "value": s.socket_bytes_read,
             "note": "bytes pulled off receiving sockets with recv(), including frames later discarded"},
            {"quantity": "out_of_band_bytes", "value": s.out_of_band_bytes,
             "note": "REFUSE notices; emulator instrumentation, excluded from every compared total"},
            {"quantity": "tcp_connections", "value": s.tcp_connections, "note": "connect() calls, including reconnects"},
            {"quantity": "peer_resets_observed", "value": s.peer_resets_observed,
             "note": "times a sender found its stream reset by the peer"},
            {"quantity": "refuse_notices", "value": s.refuse_notices, "note": "transit refusals signalled back"},
            {"quantity": "transit_resets", "value": s.transit_resets,
             "note": "inbound connections aborted with SO_LINGER 0 at a non-forwarding relay"},
            {"quantity": "loopback_floor_s", "value": s.loopback_floor_s,
             "note": "one-way delivery time of an unimpaired probe; the resolution limit of every time above"},
            {"quantity": "max_injection_skew_s", "value": s.max_injection_skew_s,
             "note": "worst gap between a record's scheduled and actual injection time"},
            {"quantity": "wall_duration_s", "value": s.wall_duration_s, "note": "run length on the OS clock"},
        ]

    # -- output ----------------------------------------------------------------------------

    def environment(self) -> Dict[str, Any]:
        return {"python": sys.version.split()[0], "platform": platform.platform(),
                "machine": platform.machine(), "hostname": _socket.gethostname(),
                "note": "one machine, loopback sockets; no second host and no physical radio is involved"}

    def validity_limits(self) -> List[str]:
        return list(VALIDITY_LIMITS)

    def to_json(self, *, include_events: bool = False) -> Dict[str, Any]:
        return {
            "report_version": "network-emulation-comparison/1",
            "label": self.label or f"{self.profile.profile_id}__{self.trace.trace_id}",
            "created_unix_s": self.created_unix_s,
            "counted_byte_layer": COUNTED_BYTE_LAYER,
            "horizon_rule": ("a message whose last fragment is reassembled after horizon_s is not an in-horizon "
                             "delivery on either side; CommTransport.advance(now) enforces it by construction"),
            "one_way_latency_rule": ("latency is completion minus scheduled injection, both from "
                                     "time.perf_counter() in one process; no round-trip time is halved and no "
                                     "external ping tool is used"),
            "environment": self.environment(),
            "profile": self.profile.to_json(),
            "trace": {"trace_id": self.trace.trace_id, "description": self.trace.description,
                      "record_count": len(self.trace), "total_envelope_bytes": self.trace.total_envelope_bytes,
                      "payload_digest": self.trace.payload_digest()},
            "socket_run": self.socket_run.to_json(include_events=include_events),
            "sim_run": self.sim_run.to_json(),
            "rows": {"bytes": self.byte_rows(), "delivery": self.delivery_rows(),
                     "latency": self.latency_rows(), "drops": self.drop_rows(),
                     "backlog": self.backlog_rows(), "socket_only": self.socket_only_rows()},
            "validity_limits": self.validity_limits(),
        }

    def to_markdown(self) -> str:
        link = self.profile.topology.links[0] if self.profile.topology.links else None
        lines: List[str] = []
        lines.append(f"# Socket emulation vs. CommTransport: {self.label or self.profile.profile_id}")
        lines.append("")
        lines.append(f"- profile: `{self.profile.profile_id}` (seed {self.profile.seed}, "
                     f"horizon {self.profile.horizon_s} s, {self.profile.topology.node_count} nodes, "
                     f"{len(self.profile.topology.links)} links)")
        if link is not None:
            lines.append(f"- link (uniform={self.profile.uniform_links()}): "
                         f"{link.bandwidth_bps:g} bit/s, delay {link.propagation_delay_s:g} s, "
                         f"loss {link.loss_probability:g}, queue {link.queue_capacity_bytes} B")
        lines.append(f"- forwarding enabled per node: {list(self.profile.topology.forward_enabled)}")
        lines.append(f"- trace: `{self.trace.trace_id}`, {len(self.trace)} message(s), "
                     f"{self.trace.total_envelope_bytes} envelope bytes")
        lines.append(f"- counted byte layer: {COUNTED_BYTE_LAYER}")
        lines.append(f"- provenance: {self.profile.provenance.kind}, measured={self.profile.provenance.measured}, "
                     f"claim label `{self.profile.provenance.claim_label}`")
        lines.append("")
        for title, rows in (("Bytes", self.byte_rows()), ("Delivery", self.delivery_rows()),
                            ("Latency", self.latency_rows()), ("Drops", self.drop_rows()),
                            ("Backlog, retries, airtime", self.backlog_rows())):
            lines.append(f"## {title}")
            lines.append("")
            lines.append("| quantity | socket emulator | CommTransport (sim) | delta | comparability |")
            lines.append("|---|---|---|---|---|")
            if not rows:
                lines.append("| (none) | 0 | 0 | 0 | neither engine recorded any |")
            for row in rows:
                lines.append(f"| {row['quantity']} | {_fmt(row['socket'])} | {_fmt(row['sim'])} | "
                             f"{_fmt(row['delta'])} | {row['comparability']} |")
            lines.append("")
        lines.append("## Socket-only quantities (no simulated counterpart)")
        lines.append("")
        lines.append("| quantity | value | note |")
        lines.append("|---|---|---|")
        for row in self.socket_only_rows():
            lines.append(f"| {row['quantity']} | {_fmt(row['value'])} | {row['note']} |")
        lines.append("")
        lines.append("## Validity limits")
        lines.append("")
        for item in self.validity_limits():
            lines.append(f"- {item}")
        lines.append("")
        env = self.environment()
        lines.append(f"Measured on Python {env['python']}, {env['platform']}. {env['note']}")
        lines.append("")
        return "\n".join(lines)

    def write(self, directory: Path | str, *, include_events: bool = True) -> Dict[str, Path]:
        """Write ``report.json``, ``report.md``, ``profile.json``, ``trace.json`` and ``socket_events.jsonl``."""
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        paths = {
            "report_json": directory / "report.json",
            "report_md": directory / "report.md",
            "profile": directory / "profile.json",
            "trace": directory / "trace.json",
        }
        paths["report_json"].write_text(json.dumps(self.to_json(), indent=2, default=_default) + "\n",
                                        encoding="utf-8")
        paths["report_md"].write_text(self.to_markdown(), encoding="utf-8")
        self.profile.write(paths["profile"])
        self.trace.write(paths["trace"])
        if include_events:
            events = directory / "socket_events.jsonl"
            with events.open("w", encoding="utf-8") as handle:
                for event in self.socket_run.events:
                    handle.write(json.dumps(event, default=_default) + "\n")
            paths["events"] = events
        return paths


def _fmt(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "yes" if value else "**no**"
    if isinstance(value, float):
        return f"{value:.6g}"
    return str(value)


def _default(value: Any) -> Any:
    if isinstance(value, tuple):
        return list(value)
    return str(value)


VALIDITY_LIMITS: Tuple[str, ...] = (
    "This is a socket-level emulation running on one machine over loopback (127.0.0.1) sockets. It is "
    "not a measured physical radio channel.",
    "No Wi-Fi, no antenna, no RSSI, no path loss, no wall attenuation, no interference, no MAC "
    "contention or backoff, and no routing-protocol convergence is modelled or measured. The numbers "
    "here say nothing about what a LoCoBot's radio would do.",
    "No battery, power draw or thermal behaviour is involved at any point.",
    "All nodes are threads inside one OS process sharing one GIL. They bind real sockets and the bytes "
    "traverse the OS loopback stack, but they are not separate machines and not separate processes.",
    "Bandwidth and propagation delay are applied by sleeping in user space (coarse sleep plus a spin "
    "tail). No kernel traffic shaper is configured: no tc/netem qdisc (Linux), no Windows QoS policy, "
    "no dummynet/pf (BSD/macOS). Nothing here supports a kernel-level shaping claim.",
    "Timing fidelity is bounded by the measured loopback floor reported in this document. A configured "
    "delay or a latency difference at or below that floor is not resolvable and must not be "
    "interpreted.",
    "Loss is an independent per-frame, per-hop Bernoulli draw keyed on the seed. It has no burst "
    "structure, no distance or wall dependence, and its individual outcomes are not expected to "
    "coincide with CommTransport's RNG stream even at the same loss probability.",
    "Profiles of schema version network-profile/1 are synthetic by construction "
    "(provenance.kind == 'synthetic_emulation', provenance.measured == false). No value in them was "
    "measured from hardware; docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md section 5 records "
    "that the link measurement tool has never been run on the robots.",
    "Claims built on this evidence must say \"socket-level network emulation\". They may not say "
    "\"real Wi-Fi\", \"field measurement\", \"measured link\" or \"hardware validation\".",
    "Upgrading to real LoCoBot hardware, to a multi-machine testbed, or to kernel-level shaping is "
    "separate work with its own schema version, its own measurement protocol and its own validity "
    "statement. None of it is claimed here.",
)


def build_report(trace: PayloadTrace, profile: NetworkProfile, socket_run: SocketRunResult, *,
                 sim_run: Optional[SimulationRun] = None, label: str = "") -> ComparisonReport:
    """Pair a socket run with the simulator's own numbers for the same trace and profile."""
    return ComparisonReport(profile=profile, trace=trace, socket_run=socket_run,
                            sim_run=sim_run if sim_run is not None else simulate_trace(trace, profile),
                            label=label)
