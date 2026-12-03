"""Socket-level relay emulator: every simulated node is a thread with its own real loopback socket.

How a message actually leaves one node and arrives at another
-------------------------------------------------------------
1. ``SocketNetwork.start()`` creates one :class:`_Node` per simulated node. Each node calls
   ``socket.socket(AF_INET, SOCK_STREAM)``, ``bind((bind_host, 0))`` -- port 0, so the OS assigns a
   free loopback port -- and ``listen()``. One accept thread runs per node.
2. Once every listener is up, each node opens one outbound TCP connection per neighbour
   (``connect()`` to that neighbour's assigned port, ``TCP_NODELAY`` set) and writes a 4-byte hello so
   the accepting side knows which peer the stream belongs to. The accepting side starts one reader
   thread per accepted connection. Links are therefore real, separate, per-direction TCP streams over
   the loopback interface, with OS-assigned ports.
3. ``inject()`` serializes the application message with the simulator's own
   ``sim2d.comm.encode_message``, fragments it at the profile MTU exactly as ``CommTransport`` does
   (``FRG1`` header, same struct -- see :mod:`sim2d.network_emulation.comm_formats`), source-routes it
   with the same BFS the simulator uses, and appends the fragments to the origin node's single
   transmit queue. Admission is refused when the waiting bytes would exceed the queue capacity: an
   ``overflow`` drop.
4. The origin's transmit thread pops a fragment, sleeps ``8 * bytes / bandwidth_bps`` (that link's
   serialization time), draws the loss decision, and on survival calls **``sendall()``** on that
   link's socket with ``uint32 length prefix || NET1 header || route ids || frame bytes``. Those are
   the only bytes that cross between nodes; there is no in-memory handoff path anywhere in this file.
5. The peer's reader thread **``recv()``**s the length prefix and then the exact frame, sleeps the
   link's ``propagation_delay_s``, and timestamps the arrival with ``time.perf_counter()`` and
   ``time.time_ns()`` -- OS clocks, not simulation ticks.
6. If the receiving node is an intermediate hop it checks ``forward_enabled``. Permitted: the fragment
   joins that node's own transmit queue and step 4 repeats on the next link. Refused: the node has
   already read the bytes off its socket, and now discards them, records a ``forwarding_disabled``
   drop, and either writes a ``REFUSE`` notice back to the previous hop
   (``blocked_transit_action="drop"``) or aborts the inbound connection with ``SO_LINGER 0`` so the
   previous hop observes a TCP reset (``"reset"``). A blocked A->C therefore dies at B's socket, while
   A->B and B->C are untouched.
7. At the destination the fragments are reassembled, ``decode_message`` parses them, and the node
   returns an end-to-end ACK through the same queues, shaping and loss. A timer thread at the origin
   retransmits on ACK timeout up to ``max_retries``, as ``CommTransport`` does.

What is faithful and what is not
--------------------------------
Faithful: the bytes, the framing, the fragmentation, the routes, the one-transmitter-per-node rule,
the FIFO queue with a byte capacity, the end-to-end ACK and retry rules, the forwarding gate, and the
fact that every delivery and every drop is the consequence of a real socket operation.

Not faithful: shaping is ``time.sleep``/spin inside Python, **not** a kernel qdisc. No ``tc``,
``netem``, Windows QoS policy or ``dummynet`` is configured, so nothing here supports a kernel-level
traffic-shaping claim. Nodes are threads in one process sharing a GIL, so sub-millisecond timing is
noisy and the measured ``loopback_floor_s`` is the honest resolution limit. Loss is an independent
per-frame, per-hop Bernoulli draw keyed on the seed, so it has no burst structure and its individual
outcomes need not coincide with ``CommTransport``'s RNG stream at the same loss probability. There is
no interference, contention, MAC backoff, routing-protocol convergence, mobility, battery or
physical-layer model of any kind, and no physical radio is involved at any point.
"""
from __future__ import annotations

import errno
import hashlib
import heapq
import json
import math
import select
import socket
import struct
import sys
import threading
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..comm import Message, MessageKind, decode_message, encode_message
from . import comm_formats as _formats
from .profile import LinkProfile, NetworkProfile

Identity = Tuple[int, int, int, int, int]

WIRE_MAGIC = b"NET1"
#: magic, control, hop, route_len, attempt, fragment_index, fragment_count,
#: identity(origin, receiver, kind, seq, payload_version), body_len.
#: The identity travels in the header so a relay never has to guess which message a non-first
#: fragment belongs to. This header is emulator metadata and is excluded from the compared byte layer.
_WIRE_HEADER = struct.Struct("!4sBBBHHHIIIIII")
CONTROL_DATA = 0
CONTROL_REFUSE = 1

_LENGTH_PREFIX = struct.Struct("!I")
#: Sleep this much with ``time.sleep``, then spin. ``time.sleep`` overshoots by about 1 ms here.
_SPIN_MARGIN_S = 1.5e-3
#: Socket and condition-variable poll period: how fast a thread notices ``stop()``.
_POLL_S = 0.05
_CONNECT_TIMEOUT_S = 5.0
#: GIL switch interval held during a run. The default 5 ms lets one thread keep the GIL long enough to
#: add milliseconds of jitter to every shaped sleep; 0.5 ms keeps the measured floor usable. Restored
#: by ``stop()``.
_RUN_SWITCH_INTERVAL_S = 5e-4


def precise_sleep(duration: float) -> None:
    """Sleep ``duration`` seconds: a coarse ``time.sleep`` first, then a yielding spin to the deadline.

    ``time.sleep`` overshoots by about a millisecond on this platform -- the same order as the
    serialization time of a small frame on a fast link -- so the last ``_SPIN_MARGIN_S`` is spent
    spinning on ``time.perf_counter()``. The spin calls ``time.sleep(0)`` each turn, which releases the
    GIL and yields the core. A bare ``pass`` spin would hold the GIL for up to a full switch interval
    and starve the reader and transmit threads, which is exactly the failure that made the first
    measured loopback floor two orders of magnitude too large.
    """
    if duration <= 0.0:
        return
    deadline = time.perf_counter() + duration
    coarse = duration - _SPIN_MARGIN_S
    if coarse > 0.0:
        time.sleep(coarse)
    while time.perf_counter() < deadline:
        time.sleep(0)


def _u01(seed: int, *parts: Any) -> float:
    """Deterministic, order-independent uniform draw in [0, 1) keyed on ``parts``.

    A shared sequential RNG would make every drop decision depend on thread interleaving, so two runs
    of the same profile could drop different frames. Keying the draw on (seed, link, message identity,
    fragment, attempt) makes the drop set reproducible whatever order the threads happen to run in --
    at the cost of giving up any temporal correlation between successive losses.
    """
    data = repr((int(seed),) + parts).encode("utf-8")
    return int.from_bytes(hashlib.blake2b(data, digest_size=8).digest(), "big") / 2.0 ** 64


def message_identity(message: Message) -> Identity:
    """``CommTransport._key`` order: (origin, receiver, kind, seq, payload_version)."""
    return (message.origin, message.receiver, int(message.kind), message.seq, message.payload_version)


@dataclass
class _Packet:
    """One fragment in flight, mirroring ``CommTransport``'s in-memory packet tuple.

    ``message`` is present on the originating node (which needs it for retransmission) and ``None`` on
    a relay, which only ever forwards opaque bytes plus the header's identity.
    """

    identity: Identity
    body: bytes
    route: Tuple[int, ...]
    hop: int
    attempt: int
    index: int
    count: int
    message: Optional[Message] = None


@dataclass
class _Event:
    t_mono_s: float
    t_unix_ns: int
    event: str
    node: int
    detail: Dict[str, Any]

    def to_json(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {"t_mono_s": round(self.t_mono_s, 9), "t_unix_ns": self.t_unix_ns,
                               "event": self.event, "node": self.node}
        out.update(self.detail)
        return out


@dataclass
class Delivery:
    """One reassembled message at its destination, timed by the OS clock."""

    identity: Identity
    envelope_bytes: int
    completed_mono_s: float
    created_mono_s: float
    duplicate: bool

    @property
    def latency_s(self) -> float:
        """One-way, end-to-end: completion minus the scheduled injection time, same machine, same clock.

        This is not half of a round-trip time. Both timestamps come from ``time.perf_counter()`` in
        one process, so the subtraction is exact up to the clock's resolution and needs no assumption
        about path symmetry.
        """
        return self.completed_mono_s - self.created_mono_s


class _LinkSender:
    """One outbound TCP connection to a neighbour, with its own write lock and lazy reconnect."""

    def __init__(self, owner: int, peer: int, address: Tuple[str, int], network: "SocketNetwork") -> None:
        self.owner = owner
        self.peer = peer
        self.address = address
        self._network = network
        self._lock = threading.Lock()
        self._sock: Optional[socket.socket] = None
        self.connects = 0
        self.resets_observed = 0
        self.wire_bytes = 0

    def connect(self) -> None:
        with self._lock:
            self._connect_locked()

    def _connect_locked(self) -> None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(_CONNECT_TIMEOUT_S)
        sock.connect(self.address)
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        sock.sendall(_LENGTH_PREFIX.pack(self.owner))   # hello: names the calling node
        sock.settimeout(None)
        self._sock = sock
        self.connects += 1

    def _peer_gone_locked(self) -> bool:
        """True when the peer closed or reset this stream. Nothing is ever sent back on it, so any
        readability or error condition means the connection is finished."""
        if self._sock is None:
            return True
        readable, _, exceptional = select.select([self._sock], [], [self._sock], 0)
        return bool(readable or exceptional)

    def send(self, payload: bytes) -> bool:
        """Write one framed frame. Reconnects if the peer reset the stream; false means a link error.

        A reset raised by ``blocked_transit_action="reset"`` must not take down the sender's own
        traffic to that neighbour, so a dead stream is replaced before the write rather than after it.
        """
        with self._lock:
            if self._peer_gone_locked():
                if self._sock is not None:
                    self.resets_observed += 1
                    self._network._record("peer_reset_observed", self.owner,
                                          {"peer": self.peer, "note": "stream was reset; reconnecting before send"})
                    self._close_locked()
                try:
                    self._connect_locked()
                except OSError:
                    return False
            assert self._sock is not None
            try:
                self._sock.sendall(payload)
            except OSError as exc:
                self.resets_observed += 1
                self._network._record("send_failed", self.owner,
                                      {"peer": self.peer, "errno": getattr(exc, "errno", None),
                                       "note": "reconnecting and retrying the write once"})
                self._close_locked()
                try:
                    self._connect_locked()
                    self._sock.sendall(payload)
                except OSError:
                    self._close_locked()
                    return False
            self.wire_bytes += len(payload)
            return True

    def _close_locked(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def close(self) -> None:
        with self._lock:
            self._close_locked()


class _Node:
    """One simulated node: a listener, an accept thread, a reader thread per inbound link, and one
    transmit thread -- the single radio of ``CommTransport``'s "one independent transmitter per node"."""

    def __init__(self, node_id: int, network: "SocketNetwork") -> None:
        self.id = node_id
        self.net = network
        self.queue: deque = deque()
        self.queued_bytes = 0
        self.senders: Dict[int, _LinkSender] = {}
        self.socket_bytes_read = 0
        self.inbound: List[socket.socket] = []
        self.listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.listener.bind((network.profile.emulator.bind_host, 0))
        self.listener.listen(max(8, network.profile.topology.node_count))
        self.listener.settimeout(_POLL_S)
        self.address: Tuple[str, int] = self.listener.getsockname()
        self._threads: List[threading.Thread] = []

    # -- lifecycle -------------------------------------------------------------------------

    def start_accepting(self) -> None:
        self._spawn(self._accept_loop, f"node{self.id}-accept")

    def start_transmitting(self) -> None:
        self._spawn(self._transmit_loop, f"node{self.id}-tx")

    def _spawn(self, target, name: str, *args: Any) -> None:
        thread = threading.Thread(target=target, args=args, name=name, daemon=True)
        self._threads.append(thread)
        thread.start()

    def join(self, timeout: float) -> None:
        for thread in list(self._threads):
            thread.join(timeout)

    def close(self) -> None:
        for sender in self.senders.values():
            sender.close()
        for sock in list(self.inbound):
            try:
                sock.close()
            except OSError:
                pass
        try:
            self.listener.close()
        except OSError:
            pass

    # -- inbound ---------------------------------------------------------------------------

    def _accept_loop(self) -> None:
        while not self.net._stopping:
            try:
                conn, _ = self.listener.accept()
            except (socket.timeout, TimeoutError):
                continue
            except OSError:
                return
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            conn.settimeout(_POLL_S)
            self.inbound.append(conn)
            self._spawn(self._reader_loop, f"node{self.id}-rx", conn)

    def _recv_exact(self, conn: socket.socket, size: int) -> Optional[bytes]:
        chunks: List[bytes] = []
        remaining = size
        while remaining > 0:
            if self.net._stopping:
                return None
            try:
                chunk = conn.recv(remaining)
            except (socket.timeout, TimeoutError):
                continue
            except OSError:
                return None
            if not chunk:
                return None
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _reader_loop(self, conn: socket.socket) -> None:
        hello = self._recv_exact(conn, _LENGTH_PREFIX.size)
        if hello is None:
            return
        peer = int(_LENGTH_PREFIX.unpack(hello)[0])
        while not self.net._stopping:
            prefix = self._recv_exact(conn, _LENGTH_PREFIX.size)
            if prefix is None:
                return
            length = int(_LENGTH_PREFIX.unpack(prefix)[0])
            wire = self._recv_exact(conn, length)
            if wire is None:
                return
            self.socket_bytes_read += _LENGTH_PREFIX.size + length
            try:
                self.net._accept_wire(self, peer, conn, wire)
            except OSError:
                return

    # -- outbound --------------------------------------------------------------------------

    def _transmit_loop(self) -> None:
        net = self.net
        while True:
            with net._lock:
                while not net._stopping and not self.queue:
                    net._tx_cond.wait(_POLL_S)
                if net._stopping:
                    return
                queued_at, packet = self.queue.popleft()
                size = len(packet.body)
                self.queued_bytes -= size
                start = time.perf_counter()
                net._queue_waits.append(start - queued_at)
                net._bytes_attempted += size
                src, dst = packet.route[packet.hop], packet.route[packet.hop + 1]
                link = net._links[(min(src, dst), max(src, dst))]
                serialization = 8.0 * size / link.bandwidth_bps

            precise_sleep(serialization)   # the link's airtime, taken outside the lock
            finish = time.perf_counter()

            with net._lock:
                net._radio_intervals.append((start - net._t0, finish - net._t0))
                if packet.hop == 0 and packet.index == packet.count - 1 and packet.message is not None:
                    net._schedule_timeout(packet.message, packet.attempt)
                lost = _u01(net.profile.seed, "loss", src, dst, packet.identity,
                            packet.index, packet.attempt) < link.loss_probability
                if lost:
                    net._drops["loss"] += 1
                    net._link_decisions.append((src, dst, packet.identity, packet.index, packet.attempt, "loss"))
                    net._record("drop", src, {"reason": "loss", "peer": dst, "route": list(packet.route),
                                              "hop": packet.hop, "attempt": packet.attempt,
                                              "frag": [packet.index, packet.count],
                                              "msg": list(packet.identity), "envelope_bytes": size})
                    net._release()
                    continue
                wire = net._pack(packet)

            ok = self.senders[dst].send(wire)   # the real socket write, outside the lock

            with net._lock:
                if not ok:
                    net._drops["link_error"] += 1
                    net._link_decisions.append(
                        (src, dst, packet.identity, packet.index, packet.attempt, "link_error"))
                    net._record("drop", src, {"reason": "link_error", "peer": dst,
                                              "msg": list(packet.identity), "envelope_bytes": size})
                    net._release()
                    continue
                net._link_decisions.append((src, dst, packet.identity, packet.index, packet.attempt, "sent"))
                net._record("send", src, {"peer": dst, "route": list(packet.route), "hop": packet.hop,
                                          "attempt": packet.attempt, "frag": [packet.index, packet.count],
                                          "msg": list(packet.identity), "envelope_bytes": size,
                                          "wire_bytes": len(wire), "serialization_s": round(serialization, 9)})


def _summary(values: Sequence[float]) -> Dict[str, Optional[float]]:
    """count / min / mean / median / p95 / max with linear interpolation; ``None`` on an empty sample."""
    data = sorted(float(v) for v in values)
    if not data:
        return {"count": 0, "min": None, "mean": None, "median": None, "p95": None, "max": None}

    def q(p: float) -> float:
        if len(data) == 1:
            return data[0]
        pos = p * (len(data) - 1)
        low = int(math.floor(pos))
        high = min(low + 1, len(data) - 1)
        return data[low] + (data[high] - data[low]) * (pos - low)

    return {"count": len(data), "min": data[0], "mean": sum(data) / len(data),
            "median": q(0.5), "p95": q(0.95), "max": data[-1]}


COUNTED_BYTE_LAYER = ("application envelope (COM1 header + JSON payload), plus the FRG1 fragment header when a "
                      "message is fragmented -- byte for byte what CommTransport counts. The uint32 length prefix, "
                      "the NET1 routing header, and all TCP/IP headers are excluded and reported separately as "
                      "wire_bytes_sent.")


@dataclass
class SocketRunResult:
    """Everything the socket run measured. Times are OS clocks; ``*_s`` are seconds, never ticks."""

    profile_id: str
    horizon_s: float
    started_unix_ns: int
    wall_duration_s: float
    bytes_generated: int
    bytes_attempted: int
    bytes_received: int
    bytes_delivered_unique: int
    wire_bytes_sent: int
    out_of_band_bytes: int
    socket_bytes_read: int
    tcp_connections: int
    peer_resets_observed: int
    deliveries: List[Delivery] = field(default_factory=list)
    queue_wait_s: List[float] = field(default_factory=list)
    radio_active_s: float = 0.0
    drop_reasons: Dict[str, int] = field(default_factory=dict)
    retry_count: int = 0
    undelivered_backlog: int = 0
    unacknowledged_backlog: int = 0
    queued_bytes: int = 0
    refuse_notices: int = 0
    transit_resets: int = 0
    admission_rejected: List[Identity] = field(default_factory=list)
    max_injection_skew_s: float = 0.0
    loopback_floor_s: Optional[float] = None
    link_decisions: List[Tuple[int, int, Identity, int, int, str]] = field(default_factory=list)
    delivered_digest: str = ""
    #: ``{identity: reassembled envelope bytes}`` for every unique delivery, so a reader can check the
    #: delivered *subset* against the trace instead of only comparing an aggregate digest.
    delivered_envelopes: Dict[Identity, bytes] = field(default_factory=dict)
    events: List[Dict[str, Any]] = field(default_factory=list)
    counted_byte_layer: str = COUNTED_BYTE_LAYER

    # -- horizon-aware views ---------------------------------------------------------------

    @property
    def delivered_in_horizon(self) -> List[Delivery]:
        """Unique deliveries whose last fragment was reassembled at or before ``horizon_s``."""
        return [d for d in self.deliveries if not d.duplicate and d.completed_mono_s <= self.horizon_s]

    @property
    def delivered_after_horizon(self) -> List[Delivery]:
        """Unique deliveries that completed too late to count. Reported, never folded into the totals."""
        return [d for d in self.deliveries if not d.duplicate and d.completed_mono_s > self.horizon_s]

    @property
    def latencies_in_horizon_s(self) -> List[float]:
        return [d.latency_s for d in self.delivered_in_horizon]

    def latency_summary(self) -> Dict[str, Optional[float]]:
        return _summary(self.latencies_in_horizon_s)

    def queue_wait_summary(self) -> Dict[str, Optional[float]]:
        return _summary(self.queue_wait_s)

    def events_of(self, *kinds: str) -> List[Dict[str, Any]]:
        return [e for e in self.events if e["event"] in kinds]

    def deterministic_digest(self) -> str:
        """Digest of everything that must repeat across runs of the same profile, trace and seed.

        Wall-clock timings are deliberately excluded: they are measurements, not decisions, and will
        differ between runs. What must not differ is the set of frames sent and dropped, the delivered
        message identities and bytes, the drop reasons, the retry count and the byte totals.
        """
        payload = {
            "link_decisions": sorted([src, dst, list(identity), index, attempt, outcome]
                                     for src, dst, identity, index, attempt, outcome in self.link_decisions),
            "delivered": sorted(list(d.identity) for d in self.deliveries if not d.duplicate),
            "delivered_digest": self.delivered_digest,
            "bytes": [self.bytes_generated, self.bytes_attempted, self.bytes_received,
                      self.bytes_delivered_unique],
            "drop_reasons": dict(sorted(self.drop_reasons.items())),
            "retry_count": self.retry_count,
            "undelivered_backlog": self.undelivered_backlog,
            "unacknowledged_backlog": self.unacknowledged_backlog,
            "admission_rejected": sorted(list(i) for i in self.admission_rejected),
            "refuse_notices": self.refuse_notices,
            "transit_resets": self.transit_resets,
        }
        return hashlib.blake2b(json.dumps(payload, sort_keys=True).encode("utf-8"), digest_size=16).hexdigest()

    def metrics(self) -> Dict[str, Any]:
        """Socket-measured counterpart of ``CommTransport.metrics()``; its ticks become seconds here."""
        return {
            "bytes_generated": self.bytes_generated,
            "bytes_attempted": self.bytes_attempted,
            "bytes_received": self.bytes_received,
            "bytes_delivered_unique": self.bytes_delivered_unique,
            "queue_wait_s": list(self.queue_wait_s),
            "end_to_end_latency_s": self.latencies_in_horizon_s,
            "drop_reasons": dict(self.drop_reasons),
            "retry_count": self.retry_count,
            "undelivered_backlog": self.undelivered_backlog,
            "unacknowledged_backlog": self.unacknowledged_backlog,
            "queued_bytes": self.queued_bytes,
            "radio_active_s": self.radio_active_s,
        }

    def to_json(self, *, include_events: bool = True) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "engine": "sim2d.network_emulation.socket_relay.SocketNetwork",
            "measurement": "real loopback sockets; timestamps from time.perf_counter() and time.time_ns()",
            "profile_id": self.profile_id, "horizon_s": self.horizon_s,
            "started_unix_ns": self.started_unix_ns, "wall_duration_s": self.wall_duration_s,
            "counted_byte_layer": self.counted_byte_layer,
            "metrics": self.metrics(),
            "delivered_in_horizon": len(self.delivered_in_horizon),
            "delivered_after_horizon": len(self.delivered_after_horizon),
            "delivered_identities": [list(d.identity) for d in self.delivered_in_horizon],
            "delivered_digest": self.delivered_digest,
            "latency_summary_s": self.latency_summary(),
            "queue_wait_summary_s": self.queue_wait_summary(),
            "socket_layer": {"wire_bytes_sent": self.wire_bytes_sent,
                             "socket_bytes_read": self.socket_bytes_read,
                             "out_of_band_bytes": self.out_of_band_bytes,
                             "tcp_connections": self.tcp_connections,
                             "peer_resets_observed": self.peer_resets_observed,
                             "refuse_notices": self.refuse_notices,
                             "transit_resets": self.transit_resets},
            "admission_rejected": [list(i) for i in self.admission_rejected],
            "max_injection_skew_s": self.max_injection_skew_s,
            "loopback_floor_s": self.loopback_floor_s,
            "deterministic_digest": self.deterministic_digest(),
        }
        if include_events:
            out["events"] = self.events
        return out


class SocketNetwork:
    """The emulated network. Use as a context manager; :meth:`result` is valid once ``stop()`` ran."""

    def __init__(self, profile: NetworkProfile) -> None:
        profile.validate()
        _formats.assert_frame_format_matches_comm()
        self.profile = profile
        self._lock = threading.RLock()
        self._tx_cond = threading.Condition(self._lock)
        self._timer_cond = threading.Condition(self._lock)
        self._stopping = False
        self._adjacency = profile.topology.adjacency()
        self._links: Dict[Tuple[int, int], LinkProfile] = profile.topology.link_map()
        self._nodes: List[_Node] = []
        self._timers: List[Tuple[float, int, str, Any]] = []
        self._timer_serial = 0
        self._pending_arrivals = 0
        self._timer_thread: Optional[threading.Thread] = None
        self._pending: Dict[Identity, List[Any]] = {}
        self._submitted: set = set()
        self._seen: set = set()
        self._parts: Dict[Tuple[Identity, int], Dict[int, bytes]] = {}
        self._created_mono: Dict[Identity, float] = {}
        self._deliveries: List[Delivery] = []
        self._delivered_bytes: Dict[Identity, bytes] = {}
        self._events: List[_Event] = []
        self._queue_waits: List[float] = []
        self._radio_intervals: List[Tuple[float, float]] = []
        self._drops: Counter = Counter()
        self._link_decisions: List[Tuple[int, int, Identity, int, int, str]] = []
        self._admission_rejected: List[Identity] = []
        self._bytes_generated = self._bytes_attempted = self._bytes_received = self._goodput = 0
        self._retries = 0
        self._inflight = 0
        self._refuse_notices = 0
        self._transit_resets = 0
        self._out_of_band_bytes = 0
        self._max_injection_skew = 0.0
        self._t0 = time.perf_counter()
        self._started_unix_ns = 0
        self._stopped_mono = 0.0
        self._prior_switch_interval = sys.getswitchinterval()

    # -- lifecycle -------------------------------------------------------------------------

    def __enter__(self) -> "SocketNetwork":
        self.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.stop()

    def start(self) -> None:
        """Bind every listener, wire every directed link, then start the transmit and timer threads."""
        self._prior_switch_interval = sys.getswitchinterval()
        sys.setswitchinterval(_RUN_SWITCH_INTERVAL_S)
        count = self.profile.topology.node_count
        self._nodes = [_Node(i, self) for i in range(count)]
        for node in self._nodes:
            node.start_accepting()
        for node in self._nodes:
            for peer in range(count):
                if self._adjacency[node.id][peer]:
                    sender = _LinkSender(node.id, peer, self._nodes[peer].address, self)
                    sender.connect()
                    node.senders[peer] = sender
        for node in self._nodes:
            node.start_transmitting()
        self._timer_thread = threading.Thread(target=self._timer_loop, name="net-timers", daemon=True)
        self._timer_thread.start()
        self._t0 = time.perf_counter()
        self._started_unix_ns = time.time_ns()
        self._record("network_started", -1, {"bind_host": self.profile.emulator.bind_host,
                                             "ports": [n.address[1] for n in self._nodes]})

    def stop(self) -> None:
        if self._stopping:
            return
        self._stopped_mono = self.now
        with self._lock:
            self._stopping = True
            self._tx_cond.notify_all()
            self._timer_cond.notify_all()
        for node in self._nodes:
            node.close()
        for node in self._nodes:
            node.join(1.0)
        if self._timer_thread is not None:
            self._timer_thread.join(1.0)
        sys.setswitchinterval(self._prior_switch_interval)

    @property
    def now(self) -> float:
        """Seconds since ``start()``, from the OS monotonic clock (``time.perf_counter``)."""
        return time.perf_counter() - self._t0

    def ports(self) -> List[int]:
        """The loopback ports the OS assigned to each node's listener. Evidence the sockets are real."""
        return [node.address[1] for node in self._nodes]

    # -- routing / framing -----------------------------------------------------------------

    def _route(self, source: int, target: int) -> Tuple[int, ...]:
        """The same BFS with the same neighbour order (ascending index) as ``CommTransport._route``."""
        queue = deque([(source,)])
        seen = {source}
        while queue:
            path = queue.popleft()
            if path[-1] == target:
                return path
            for node in range(self.profile.topology.node_count):
                if self._adjacency[path[-1]][node] and node not in seen:
                    seen.add(node)
                    queue.append(path + (node,))
        return ()

    def _pack(self, packet: _Packet, control: int = CONTROL_DATA) -> bytes:
        header = _WIRE_HEADER.pack(WIRE_MAGIC, control, packet.hop, len(packet.route), packet.attempt,
                                   packet.index, packet.count, *packet.identity, len(packet.body))
        frame = header + struct.pack(f"!{len(packet.route)}I", *packet.route) + packet.body
        return _LENGTH_PREFIX.pack(len(frame)) + frame

    @staticmethod
    def _unpack(wire: bytes) -> Tuple[int, int, Tuple[int, ...], int, int, int, Identity, bytes]:
        (magic, control, hop, route_len, attempt, index, count,
         origin, receiver, kind, seq, version, body_len) = _WIRE_HEADER.unpack(wire[:_WIRE_HEADER.size])
        if magic != WIRE_MAGIC:
            raise ValueError("invalid wire frame magic")
        offset = _WIRE_HEADER.size
        route = struct.unpack(f"!{route_len}I", wire[offset:offset + 4 * route_len])
        offset += 4 * route_len
        body = wire[offset:offset + body_len]
        if len(body) != body_len:
            raise ValueError("truncated wire frame")
        return control, hop, tuple(int(n) for n in route), attempt, index, count, \
            (origin, receiver, kind, seq, version), body

    # -- bookkeeping -----------------------------------------------------------------------

    def _record(self, event: str, node: int, detail: Dict[str, Any]) -> None:
        """Append one event. Deliberately lock-free: ``list.append`` is atomic under the GIL, and
        taking the network lock here would invert the lock order against ``_LinkSender.send``."""
        self._events.append(_Event(self.now, time.time_ns(), event, node, detail))

    def _release(self) -> None:
        """One fragment left the system (delivered, forwarded onward, or dropped)."""
        self._inflight = max(0, self._inflight - 1)
        self._tx_cond.notify_all()

    def quiescent(self) -> bool:
        """Nothing queued, in the air, waiting on a delay, or awaiting an ACK: nothing further can happen."""
        with self._lock:
            return self._inflight == 0 and self._pending_arrivals == 0 and not self._pending

    # -- send path -------------------------------------------------------------------------

    def inject(self, message: Message, created_mono_s: Optional[float] = None) -> bool:
        """Submit a complete application message. False means a recorded admission drop.

        ``created_mono_s`` is the scheduled injection time in seconds since ``start()``. Latency is
        measured against it so that it means exactly what ``CommTransport``'s ``now - created_tick``
        means; the gap between it and the actual call is reported as ``max_injection_skew_s``.
        """
        if message.fragment_index != 0 or message.fragment_count != 1:
            raise ValueError("inject requires a complete application message")
        encoded = encode_message(message)
        identity = message_identity(message)
        with self._lock:
            scheduled = self.now if created_mono_s is None else float(created_mono_s)
            self._max_injection_skew = max(self._max_injection_skew, abs(self.now - scheduled))
            if message.kind != MessageKind.ACK:
                self._submitted.add(identity)
                if identity in self._pending:
                    raise ValueError("message identity already pending")
                self._pending[identity] = [message, encoded, 0]
                self._created_mono.setdefault(identity, scheduled)
            self._record("inject", message.sender, {"msg": list(identity), "envelope_bytes": len(encoded),
                                                    "scheduled_mono_s": round(scheduled, 9)})
            return self._send(message, encoded, 0, generated=True)

    def _send(self, message: Message, encoded: bytes, attempt: int, generated: bool = False) -> bool:
        """Fragment, route and queue, with the drop taxonomy of ``CommTransport._send``."""
        route = self._route(message.sender, message.receiver)
        identity = message_identity(message)
        mtu = self.profile.transport.mtu_bytes
        limit = mtu - _formats.FRAGMENT_HEADER.size
        chunks = [encoded] if len(encoded) <= mtu else [encoded[i:i + limit] for i in range(0, len(encoded), limit)]
        bodies = chunks if len(chunks) == 1 else [
            _formats.FRAGMENT_HEADER.pack(_formats.FRAGMENT_MAGIC, i, len(chunks))
            + chunk for i, chunk in enumerate(chunks)]
        if generated:
            self._bytes_generated += sum(map(len, bodies))
        if not route:
            self._drops["no_route"] += 1
            self._record("drop", message.sender, {"reason": "no_route", "msg": list(identity)})
            self._schedule_timeout(message, attempt)
            return False
        if len(route) - 1 > message.ttl:
            self._drops["ttl"] += 1
            self._record("drop", message.sender, {"reason": "ttl", "msg": list(identity)})
            self._schedule_timeout(message, attempt)
            return False
        accepted = True
        for i, body in enumerate(bodies):
            packet = _Packet(identity, body, route, 0, attempt, i, len(bodies), message=message)
            if not self._queue(packet):
                accepted = False
                if i == len(bodies) - 1:
                    self._schedule_timeout(message, attempt)
        return accepted

    def _queue(self, packet: _Packet) -> bool:
        """Admit to the transmitting node's FIFO. Capacity counts waiting bytes only, as in the sim."""
        node = self._nodes[packet.route[packet.hop]]
        size = len(packet.body)
        capacity = self.profile.node_queue_capacity(node.id)
        if node.queued_bytes + size > capacity:
            self._drops["overflow"] += 1
            self._record("drop", node.id, {"reason": "overflow", "msg": list(packet.identity),
                                           "envelope_bytes": size, "queued_bytes": node.queued_bytes,
                                           "capacity_bytes": capacity})
            if packet.hop == 0 and packet.index == 0:
                self._admission_rejected.append(packet.identity)
            return False
        node.queue.append((time.perf_counter(), packet))
        node.queued_bytes += size
        self._inflight += 1
        self._tx_cond.notify_all()
        return True

    # -- receive path ----------------------------------------------------------------------

    def _accept_wire(self, node: _Node, peer: int, conn: socket.socket, wire: bytes) -> None:
        """A frame just came off a real socket. Apply the link's one-way propagation delay, then handle.

        With a nonzero delay the frame is handed to the shared event thread with a due time instead of
        being slept on here, because this reader thread serves one TCP stream: sleeping in it would
        hold every later frame on the same link behind the first one's delay, head-of-line blocking
        that ``CommTransport`` (a single event heap) does not have. With a zero delay the frame is
        handled inline, which keeps the unimpaired path -- and therefore the measured loopback floor --
        as fast as possible.
        """
        link = self._links[(min(peer, node.id), max(peer, node.id))]
        if link.propagation_delay_s > 0.0:
            with self._lock:
                self._schedule_arrival(link.propagation_delay_s, node, peer, conn, wire)
            return
        self._handle_arrival(node, peer, conn, wire, link)

    def _handle_arrival(self, node: _Node, peer: int, conn: socket.socket, wire: bytes,
                        link: LinkProfile) -> None:
        """Process one arrived frame. Exactly one ``_release`` per data frame, on every path."""
        control, hop, route, attempt, index, count, identity, body = self._unpack(wire)
        if control == CONTROL_REFUSE:
            notice = json.loads(body.decode("utf-8"))
            self._record("refuse_received", node.id,
                         {"peer": peer, "refused_by": notice.get("refused_by"), "msg": notice.get("msg"),
                          "reason": notice.get("reason")})
            return

        blocked = False
        with self._lock:
            try:
                self._bytes_received += len(body)
                self._record("arrival", node.id,
                             {"peer": peer, "route": list(route), "hop": hop, "attempt": attempt,
                              "frag": [index, count], "msg": list(identity), "envelope_bytes": len(body),
                              "propagation_delay_s": link.propagation_delay_s})
                if hop + 1 < len(route) - 1:          # this node is an intermediate hop
                    if self.profile.topology.forward_enabled[node.id]:
                        self._queue(_Packet(identity, body, route, hop + 1, attempt, index, count))
                    else:
                        blocked = True
                        self._drops["forwarding_disabled"] += 1
                        self._record("drop", node.id,
                                     {"reason": "forwarding_disabled", "peer": peer, "route": list(route),
                                      "hop": hop + 1, "msg": list(identity), "envelope_bytes": len(body),
                                      "action": self.profile.emulator.blocked_transit_action,
                                      "note": "bytes were read off this node's socket and discarded"})
                else:                                 # this node is the destination
                    bucket = self._parts.setdefault((identity, attempt), {})
                    bucket[index] = body if count == 1 else body[_formats.FRAGMENT_HEADER.size:]
                    if len(bucket) == count:
                        del self._parts[(identity, attempt)]
                        encoded = b"".join(bucket[i] for i in range(count))
                        self._complete(decode_message(encoded), encoded, attempt)
            finally:
                self._release()

        if blocked:   # outside the network lock: these take the link sender's lock
            if self.profile.emulator.blocked_transit_action == "drop":
                self._refuse(node, peer, list(identity))
            else:
                self._reset(node, peer, conn, list(identity))

    def _refuse(self, node: _Node, peer: int, identity: List[int]) -> None:
        """Write a REFUSE notice back to the previous hop over the real reverse socket.

        Out of band on purpose: it consumes no queue, no airtime, and is never lost, because
        ``CommTransport`` has no such notice and counting it as modelled traffic would corrupt the byte
        comparison. It is reported separately as ``out_of_band_bytes``.
        """
        sender = node.senders.get(peer)
        if sender is None:
            return
        body = json.dumps({"refused_by": node.id, "msg": identity, "reason": "forwarding_disabled"},
                          sort_keys=True).encode("utf-8")
        wire = self._pack(_Packet(tuple(identity), body, (node.id, peer), 0, 0, 0, 1),  # type: ignore[arg-type]
                          control=CONTROL_REFUSE)
        if sender.send(wire):
            with self._lock:
                self._refuse_notices += 1
                self._out_of_band_bytes += len(wire)
            self._record("refuse_sent", node.id, {"peer": peer, "msg": identity, "wire_bytes": len(wire)})

    def _reset(self, node: _Node, peer: int, conn: socket.socket, identity: List[int]) -> None:
        """Abort the inbound connection with ``SO_LINGER 0``, so the previous hop sees a TCP reset."""
        try:
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
            conn.close()
        except OSError as exc:
            if getattr(exc, "errno", None) not in (errno.ENOTCONN, errno.EBADF):
                raise
        with self._lock:
            self._transit_resets += 1
        self._record("transit_reset", node.id,
                     {"peer": peer, "msg": identity,
                      "note": "inbound connection aborted with SO_LINGER 0 (TCP RST to the previous hop)"})

    def _complete(self, message: Message, encoded: bytes, attempt: int) -> None:
        """Destination-side completion, mirroring ``CommTransport._complete`` including the ACK."""
        identity = message_identity(message)
        if message.kind == MessageKind.ACK:
            acked = tuple(message.payload)                     # type: ignore[arg-type]
            self._pending.pop(acked, None)                     # type: ignore[arg-type]
            self._record("ack_received", message.receiver, {"msg": list(acked)})
            return
        duplicate = identity in self._seen
        if not duplicate:
            self._seen.add(identity)
            self._goodput += len(encoded)
            self._delivered_bytes[identity] = encoded
        created = self._created_mono.get(identity, 0.0)
        completed = self.now
        self._deliveries.append(Delivery(identity, len(encoded), completed, created, duplicate))
        self._record("deliver", message.receiver,
                     {"msg": list(identity), "envelope_bytes": len(encoded), "duplicate": duplicate,
                      "latency_s": round(completed - created, 9),
                      "in_horizon": completed <= self.profile.horizon_s})
        ack = Message(MessageKind.ACK, message.receiver, message.receiver, message.sender, message.seq,
                      0.0, list(identity), message.payload_version, message.ttl)
        # The ACK carries the data attempt as its own attempt field so that a retransmission's ACK draws
        # a fresh loss decision instead of repeating the previous one forever.
        self._send(ack, encode_message(ack), attempt, generated=True)

    # -- timers ----------------------------------------------------------------------------

    def _schedule_timeout(self, message: Message, attempt: int) -> None:
        if message.kind == MessageKind.ACK:
            return
        self._push_event(self.profile.transport.ack_timeout_s, "timeout",
                         (message_identity(message), attempt))

    def _schedule_arrival(self, delay: float, node: _Node, peer: int, conn: socket.socket,
                          wire: bytes) -> None:
        self._pending_arrivals += 1
        self._push_event(delay, "arrival", (node, peer, conn, wire))

    def _push_event(self, delay: float, kind: str, payload: Any) -> None:
        self._timer_serial += 1
        heapq.heappush(self._timers, (self.now + float(delay), self._timer_serial, kind, payload))
        self._timer_cond.notify_all()

    def _timer_loop(self) -> None:
        """One event thread for both delayed arrivals and ACK timeouts, as ``CommTransport`` has one heap.

        Running arrivals here instead of in the per-stream reader threads is what lets several frames
        be in flight on one link at once: the thread only waits for the earliest due time.

        The waiting is deliberately *not* done with ``Condition.wait(timeout)``. A notified wait returns
        promptly, but a timed-out one goes through a lock acquire whose resolution on Windows is the
        system timer tick (~15 ms), which made every delayed arrival about 10 ms late. Instead this loop
        polls in short ``time.sleep`` slices -- recomputing the remaining time from the absolute due
        time each turn, so slice overshoot cannot accumulate -- and switches to :func:`precise_sleep`
        for the final approach. An empty heap still waits on the condition, where precision is moot.
        """
        slice_s = 1e-3
        while True:
            remaining: Optional[float] = None
            due_arrival: Optional[Tuple[Any, ...]] = None
            with self._lock:
                if self._stopping:
                    return
                if not self._timers:
                    self._timer_cond.wait(_POLL_S)
                    continue
                remaining = self._timers[0][0] - self.now
                if remaining <= 0.0:
                    _due, _serial, kind, payload = heapq.heappop(self._timers)
                    if kind == "arrival":
                        self._pending_arrivals -= 1
                        due_arrival = payload
                    else:
                        self._fire_timeout(*payload)
                        continue
            if due_arrival is not None:
                node, peer, conn, wire = due_arrival
                link = self._links[(min(peer, node.id), max(peer, node.id))]
                self._handle_arrival(node, peer, conn, wire, link)
            elif remaining is not None:
                if remaining > _SPIN_MARGIN_S + slice_s:
                    time.sleep(slice_s)                        # coarse poll slice; no precision needed
                else:
                    precise_sleep(remaining)                   # accurate final approach

    def _fire_timeout(self, identity: Identity, attempt: int) -> None:
        pending = self._pending.get(identity)
        if pending is None or pending[2] != attempt:
            return                                             # stale timer for a superseded attempt
        if attempt < self.profile.transport.max_retries:
            pending[2] += 1
            self._retries += 1
            self._record("retry", pending[0].sender, {"msg": list(identity), "attempt": pending[2]})
            self._send(pending[0], pending[1], pending[2])
        else:
            self._drops["retry_exhausted"] += 1
            self._record("drop", pending[0].sender, {"reason": "retry_exhausted", "msg": list(identity)})
            self._pending.pop(identity, None)
        self._tx_cond.notify_all()

    # -- result ----------------------------------------------------------------------------

    def result(self, *, loopback_floor_s: Optional[float] = None) -> SocketRunResult:
        from .trace import digest_envelopes

        with self._lock:
            clip = self._stopped_mono if self._stopped_mono else self.now
            senders = [s for node in self._nodes for s in node.senders.values()]
            return SocketRunResult(
                profile_id=self.profile.profile_id, horizon_s=self.profile.horizon_s,
                started_unix_ns=self._started_unix_ns, wall_duration_s=clip,
                bytes_generated=self._bytes_generated, bytes_attempted=self._bytes_attempted,
                bytes_received=self._bytes_received, bytes_delivered_unique=self._goodput,
                wire_bytes_sent=sum(s.wire_bytes for s in senders),
                out_of_band_bytes=self._out_of_band_bytes,
                socket_bytes_read=sum(node.socket_bytes_read for node in self._nodes),
                tcp_connections=sum(s.connects for s in senders),
                peer_resets_observed=sum(s.resets_observed for s in senders),
                deliveries=list(self._deliveries), queue_wait_s=list(self._queue_waits),
                radio_active_s=sum(max(0.0, min(clip, end) - start) for start, end in self._radio_intervals),
                drop_reasons=dict(self._drops), retry_count=self._retries,
                undelivered_backlog=len(self._submitted - self._seen),
                unacknowledged_backlog=len(self._pending),
                queued_bytes=sum(node.queued_bytes for node in self._nodes),
                refuse_notices=self._refuse_notices, transit_resets=self._transit_resets,
                admission_rejected=list(self._admission_rejected),
                max_injection_skew_s=self._max_injection_skew, loopback_floor_s=loopback_floor_s,
                link_decisions=list(self._link_decisions),
                delivered_digest=digest_envelopes(self._delivered_bytes),
                delivered_envelopes=dict(self._delivered_bytes),
                events=[e.to_json() for e in self._events])
