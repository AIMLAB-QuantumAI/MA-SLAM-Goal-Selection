"""Payload traces: the shared input that lets the simulator and the socket emulator be compared.

A trace is an ordered list of application messages with their *identity* (origin, receiver, kind,
sequence, payload version), their *content* (the JSON payload itself, so ``encode_message`` produces
byte-identical envelopes) and their *injection tick*. Nothing in a trace is engine specific: the same
file drives ``sim2d.comm.CommTransport`` through :func:`simulate_trace` and the real sockets through
:func:`sim2d.network_emulation.replay.replay_trace`.

Keeping the payload rather than only its length matters. ``CommTransport`` fragments at the MTU and
counts ``len(frame)`` per hop, so an approximated payload of the same length but different JSON would
still produce the same byte totals, but the delivered-content comparison ("did the receiver get the
same bytes back?") would be vacuous. Storing the payload makes the envelope bytes reproducible and the
delivered-payload digest meaningful.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from ..comm import CommTransport, Message, MessageKind, TransportConfig, encode_message
from .profile import NetworkProfile

TRACE_SCHEMA_VERSION = "payload-trace/1"


@dataclass(frozen=True)
class TraceRecord:
    """One application message to inject. ``created_tick`` is the simulator tick it was produced at."""

    kind: str
    origin: int
    sender: int
    receiver: int
    seq: int
    created_tick: float
    payload: Any
    payload_version: int = 1
    ttl: int = 64

    def to_message(self) -> Message:
        return Message(MessageKind[self.kind], self.origin, self.sender, self.receiver, self.seq,
                       float(self.created_tick), self.payload, self.payload_version, self.ttl)

    @property
    def identity(self) -> Tuple[int, int, int, int, int]:
        """``CommTransport._key`` order: (origin, receiver, kind, seq, payload_version)."""
        return (self.origin, self.receiver, int(MessageKind[self.kind]), self.seq, self.payload_version)

    @property
    def envelope_bytes(self) -> int:
        return len(encode_message(self.to_message()))

    def to_json(self) -> Dict[str, Any]:
        return {"kind": self.kind, "origin": self.origin, "sender": self.sender, "receiver": self.receiver,
                "seq": self.seq, "created_tick": self.created_tick, "payload": self.payload,
                "payload_version": self.payload_version, "ttl": self.ttl,
                "envelope_bytes": self.envelope_bytes}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "TraceRecord":
        record = cls(kind=str(data["kind"]), origin=int(data["origin"]), sender=int(data["sender"]),
                     receiver=int(data["receiver"]), seq=int(data["seq"]),
                     created_tick=float(data["created_tick"]), payload=data.get("payload"),
                     payload_version=int(data.get("payload_version", 1)), ttl=int(data.get("ttl", 64)))
        recorded = data.get("envelope_bytes")
        if recorded is not None and int(recorded) != record.envelope_bytes:
            raise ValueError(f"trace record {record.identity} re-encodes to {record.envelope_bytes} bytes but the "
                             f"file recorded {int(recorded)}: the payload or the envelope format changed")
        return record

    @classmethod
    def from_message(cls, message: Message) -> "TraceRecord":
        if message.fragment_index != 0 or message.fragment_count != 1:
            raise ValueError("a trace holds complete application messages; fragmentation is a transport concern")
        return cls(kind=MessageKind(message.kind).name, origin=message.origin, sender=message.sender,
                   receiver=message.receiver, seq=message.seq, created_tick=float(message.created_tick),
                   payload=message.payload, payload_version=message.payload_version, ttl=message.ttl)


@dataclass
class PayloadTrace:
    """An ordered trace plus the label it is reported under."""

    records: List[TraceRecord] = field(default_factory=list)
    trace_id: str = "trace"
    description: str = ""
    schema_version: str = TRACE_SCHEMA_VERSION

    def __len__(self) -> int:
        return len(self.records)

    def __iter__(self):
        return iter(self.records)

    @classmethod
    def from_messages(cls, messages: Iterable[Message], *, trace_id: str = "trace",
                      description: str = "") -> "PayloadTrace":
        records = sorted((TraceRecord.from_message(m) for m in messages),
                         key=lambda r: (r.created_tick, r.origin, r.receiver, r.seq))
        return cls(records=records, trace_id=trace_id, description=description)

    @property
    def total_envelope_bytes(self) -> int:
        """Application-envelope bytes of the trace itself, before fragmentation, retries or ACKs."""
        return sum(r.envelope_bytes for r in self.records)

    def identities(self) -> List[Tuple[int, int, int, int, int]]:
        return [r.identity for r in self.records]

    def payload_digest(self) -> str:
        """Digest over the delivered-content ground truth: identity plus exact envelope bytes, sorted."""
        return digest_envelopes({r.identity: encode_message(r.to_message()) for r in self.records})

    def horizon_ticks(self, profile: NetworkProfile) -> float:
        return float(profile.horizon_s) / float(profile.tick_seconds)

    def to_json(self) -> Dict[str, Any]:
        return {"schema_version": self.schema_version, "trace_id": self.trace_id,
                "description": self.description, "record_count": len(self.records),
                "total_envelope_bytes": self.total_envelope_bytes,
                "payload_digest": self.payload_digest(),
                "records": [r.to_json() for r in self.records]}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "PayloadTrace":
        version = str(data.get("schema_version", ""))
        if version != TRACE_SCHEMA_VERSION:
            raise ValueError(f"trace schema_version must be {TRACE_SCHEMA_VERSION!r}, got {version!r}")
        trace = cls(records=[TraceRecord.from_json(r) for r in data.get("records", ())],
                    trace_id=str(data.get("trace_id", "trace")), description=str(data.get("description", "")))
        recorded = data.get("payload_digest")
        if recorded and recorded != trace.payload_digest():
            raise ValueError("trace payload_digest does not match the records it was read from")
        return trace

    def write(self, path: Path | str) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json(), indent=2) + "\n", encoding="utf-8")
        return path

    @classmethod
    def read(cls, path: Path | str) -> "PayloadTrace":
        return cls.from_json(json.loads(Path(path).read_text(encoding="utf-8")))


def digest_envelopes(by_identity: Mapping[Tuple[int, int, int, int, int], bytes]) -> str:
    """Order-independent digest of ``{identity: envelope bytes}``; the content check both engines share."""
    h = hashlib.blake2b(digest_size=16)
    for identity in sorted(by_identity):
        h.update(repr(identity).encode("utf-8"))
        h.update(b"\x00")
        h.update(hashlib.blake2b(by_identity[identity], digest_size=16).digest())
        h.update(b"\x01")
    return h.hexdigest()


@dataclass
class SimulationRun:
    """What ``CommTransport`` reports for a trace: its own metrics, plus what it handed back.

    ``delivered_identities`` and ``delivered_digest`` come from ``apply_delivered()``, so they are the
    messages the simulator says the application layer received, not merely what it counted.
    """

    metrics: Dict[str, Any]
    delivered_identities: List[Tuple[int, int, int, int, int]]
    delivered_digest: str
    admission_rejected: List[Tuple[int, int, int, int, int]]
    horizon_ticks: float
    transport_config: Dict[str, Any]
    #: ``{identity: envelope bytes}`` the simulator handed up, for the same subset check.
    delivered_envelopes: Dict[Tuple[int, int, int, int, int], bytes] = field(default_factory=dict)

    @property
    def delivered_in_horizon(self) -> int:
        return len(self.delivered_identities)

    def to_json(self) -> Dict[str, Any]:
        return {"engine": "sim2d.comm.CommTransport", "horizon_ticks": self.horizon_ticks,
                "transport_config": self.transport_config, "metrics": self.metrics,
                "delivered_in_horizon": self.delivered_in_horizon,
                "delivered_identities": [list(i) for i in self.delivered_identities],
                "delivered_digest": self.delivered_digest,
                "admission_rejected": [list(i) for i in self.admission_rejected]}


def simulate_trace(trace: PayloadTrace, profile: NetworkProfile, *,
                   adjacency: Optional[Sequence[Sequence[bool]]] = None) -> SimulationRun:
    """Run the unmodified ``CommTransport`` over ``trace`` under ``profile``.

    The transport is driven the way the environment drives it: advance the clock to a record's
    ``created_tick``, enqueue, repeat, then advance to the horizon. ``advance`` only processes events at
    or before the clock, so a message that would complete after the horizon is not a delivery -- the
    same boundary rule the socket run applies with ``horizon_s``.
    """
    import numpy as np

    adj = np.array(adjacency if adjacency is not None else profile.topology.adjacency(), dtype=bool)
    config: TransportConfig = profile.to_transport_config()
    transport = CommTransport(adj, config, forwarding_enabled=True)
    transport.forwarding_enabled[:] = np.array(profile.topology.forward_enabled, dtype=bool)

    delivered: Dict[Tuple[int, int, int, int, int], bytes] = {}
    order: List[Tuple[int, int, int, int, int]] = []
    rejected: List[Tuple[int, int, int, int, int]] = []

    def drain() -> None:
        for message in transport.apply_delivered():
            key = CommTransport._key(message)
            if key not in delivered:
                delivered[key] = encode_message(message)
                order.append(key)

    for record in trace.records:
        tick = float(record.created_tick) / float(profile.tick_seconds)
        if tick > transport.now:
            transport.advance(tick)
            drain()
        if not transport.enqueue(record.to_message()):
            rejected.append(record.identity)
    horizon = trace.horizon_ticks(profile)
    if horizon > transport.now:
        transport.advance(horizon)
    drain()

    return SimulationRun(metrics=transport.metrics(), delivered_identities=order,
                         delivered_digest=digest_envelopes(delivered), delivered_envelopes=dict(delivered),
                         admission_rejected=rejected,
                         horizon_ticks=horizon,
                         transport_config={"rate_bps": config.rate_bps,
                                           "propagation_delay": config.propagation_delay,
                                           "loss_probability": config.loss_probability,
                                           "queue_capacity_bytes": config.queue_capacity_bytes,
                                           "mtu": config.mtu, "ack_timeout": config.ack_timeout,
                                           "max_retries": config.max_retries, "seed": config.seed})


def map_delta_trace(cells_per_message: int = 8, *, count: int = 1, origin: int = 0, receiver: int = 2,
                    first_tick: float = 0.0, tick_step: float = 0.0, trace_id: str = "map_delta",
                    seq_start: int = 0) -> PayloadTrace:
    """A small MAP_DELTA trace in the env's ``[[x, y, value], ...]`` cell format.

    Deterministic by construction (no RNG) so the same call always yields byte-identical envelopes.
    """
    records: List[TraceRecord] = []
    for i in range(count):
        cells = [[(i * cells_per_message + j) % 97, (i * 7 + j * 3) % 89, -1 if (i + j) % 3 == 0 else 1]
                 for j in range(cells_per_message)]
        records.append(TraceRecord(kind="MAP_DELTA", origin=origin, sender=origin, receiver=receiver,
                                   seq=seq_start + i, created_tick=first_tick + i * tick_step, payload=cells))
    return PayloadTrace(records=records, trace_id=trace_id,
                        description=f"{count} MAP_DELTA message(s) of {cells_per_message} cells, {origin}->{receiver}")
