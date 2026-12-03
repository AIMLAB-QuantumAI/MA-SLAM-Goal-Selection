"""Communication graph and relay metrics (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 7).

Nodes are the agents that are not SHUTDOWN. An edge joins two nodes at distance ``<= comm_range`` and, with
``require_los``, only if a Bresenham line over the ground-truth map crosses no OCCUPIED cell. ACTUATOR_FAILED agents stay
nodes, so they can keep two otherwise separated groups connected (relays). With ``enabled=False`` the graph is complete
among the non-SHUTDOWN agents.

``comm_graph`` accepts an optional ``active_mask`` that says who is a node instead of deriving it from the statuses, and
:func:`can_forward` separates "may use the radio for itself" (``radio_endpoint_enabled``) from "may carry somebody
else's message" (``forward_enabled``). Those two are what make a radio-only contrast possible: freeze a robot's
position, sensing and stored cells, and vary only whether it relays. ``CommTransport.forwarding_enabled`` is the gate
that enforces it on the wire.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections import Counter, deque
from enum import IntEnum
import heapq
import json
import math
import struct
from typing import Mapping, Optional, Sequence, Union

import numpy as np
from numba import njit

from .faults import CAPABILITIES_BY_STATUS, AgentStatus, FaultCapabilities

OCCUPIED = -1  # gt_map value of a wall cell (env convention)


@dataclass
class CommConfig:
    enabled: bool = False
    comm_range: float = 30.0      # cells
    require_los: bool = False

    def __post_init__(self) -> None:
        if not float(self.comm_range) > 0.0:  # also rejects NaN
            raise ValueError(f"comm_range must be positive, got {self.comm_range!r}")


@dataclass
class CommState:
    """Result of :func:`comm_graph`. ``isolated_ids`` and ``relay_ids`` hold 0-based agent indices (``int32``);
    :func:`metrics` turns them into agent id strings.

    ``component_id`` numbers components by their smallest member index (0, 1, ...) and is -1 for SHUTDOWN agents.
    ``largest_fraction`` is the size of the largest component over the number of nodes (non-SHUTDOWN agents), 0.0 when
    there are none. Isolated agents are nodes whose component has size 1; relays are the ACTUATOR_FAILED agents.
    """

    adjacency: np.ndarray        # bool[N, N], symmetric, False diagonal, False for SHUTDOWN rows/columns
    component_id: np.ndarray     # int32[N]
    num_components: int
    sizes: np.ndarray            # int32[num_components]
    largest_fraction: float
    isolated_ids: np.ndarray     # int32[M]
    relay_ids: np.ndarray        # int32[R]

    @property
    def num_nodes(self) -> int:
        return int(self.sizes.sum())


@njit(cache=True)
def _line_of_sight(gt_map, x0, y0, x1, y1):
    """True if the Bresenham line from ``(x0, y0)`` to ``(x1, y1)`` has no OCCUPIED or out-of-map cell strictly between
    its endpoints. Endpoints are agent cells; they are not tested, only required to lie inside the map."""
    h, w = gt_map.shape
    if x0 < 0 or x0 >= w or y0 < 0 or y0 >= h or x1 < 0 or x1 >= w or y1 < 0 or y1 >= h:
        return False
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    x = x0
    y = y0
    while True:
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy
        if x == x1 and y == y1:
            return True
        if gt_map[y, x] == -1:
            return False


@njit(cache=True)
def _graph_kernel(pos, alive, range2, use_los, gt_map):
    """Adjacency and connected components. Pair ``(i, j)`` with ``i < j`` is tested once, so the line of sight is
    symmetric by construction; components are numbered by smallest member index."""
    n = pos.shape[0]
    adj = np.zeros((n, n), dtype=np.bool_)
    for i in range(n):
        if not alive[i]:
            continue
        for j in range(i + 1, n):
            if not alive[j]:
                continue
            dx = pos[j, 0] - pos[i, 0]
            dy = pos[j, 1] - pos[i, 1]
            if not (dx * dx + dy * dy <= range2):
                continue
            if use_los:
                if not _line_of_sight(
                    gt_map,
                    int(np.floor(pos[i, 0] + 0.5)), int(np.floor(pos[i, 1] + 0.5)),
                    int(np.floor(pos[j, 0] + 0.5)), int(np.floor(pos[j, 1] + 0.5)),
                ):
                    continue
            adj[i, j] = True
            adj[j, i] = True

    comp = np.full(n, -1, dtype=np.int32)
    queue = np.empty(n, dtype=np.int32)
    count = 0
    for s in range(n):
        if not alive[s] or comp[s] >= 0:
            continue
        head = 0
        tail = 1
        queue[0] = s
        comp[s] = count
        while head < tail:
            u = queue[head]
            head += 1
            for v in range(n):
                if adj[u, v] and comp[v] < 0:
                    comp[v] = count
                    queue[tail] = v
                    tail += 1
        count += 1
    return adj, comp, count


def _writable(a: np.ndarray, dtype) -> np.ndarray:
    """C-contiguous, writable array of ``dtype`` (avoids a second Numba specialisation for read-only views)."""
    return np.require(a, dtype=dtype, requirements=["C", "W"])


def comm_graph(
    positions: np.ndarray,
    statuses: np.ndarray,
    config: CommConfig,
    gt_map: Optional[np.ndarray] = None,
    active_mask: Optional[np.ndarray] = None,
) -> CommState:
    """Build the communication graph. ``positions`` is ``[N, 2]`` ``(x, y)`` in cells (cells are ``round``-ed for the
    line of sight), ``statuses`` the ``int8[N]`` of :class:`AgentStatus`, ``gt_map`` the ``[H, W]`` ground truth
    (``OCCUPIED == -1``), required only when ``config.enabled`` and ``config.require_los``.

    ``active_mask`` is the optional ``bool[N]`` of which agents are radio endpoints, i.e. nodes of the graph. Omit it
    (the default) and that is derived from the statuses exactly as before (``!= SHUTDOWN``); pass it to decouple
    "is a node" from ``AgentStatus`` -- for instance to switch off one robot's radio while it keeps its status, see
    :func:`can_forward` and ``FaultCapabilities.radio_endpoint_enabled``. ``relay_ids`` keeps reporting the
    ACTUATOR_FAILED agents either way: it names the fault state, not the radio.
    """
    pos = _writable(np.asarray(positions), np.float64)
    if pos.ndim != 2 or pos.shape[1] != 2:
        raise ValueError(f"positions must have shape [N, 2], got {pos.shape}")
    n = pos.shape[0]
    status = np.asarray(statuses)
    if status.shape != (n,):
        raise ValueError(f"statuses must have shape [{n}], got {status.shape}")
    if active_mask is None:
        alive = status != AgentStatus.SHUTDOWN
    else:
        alive = np.asarray(active_mask, dtype=np.bool_)
        if alive.shape != (n,):
            raise ValueError(f"active_mask must have shape [{n}], got {alive.shape}")
        alive = np.array(alive, copy=True)

    if not config.enabled:
        adj = alive[:, None] & alive[None, :]
        np.fill_diagonal(adj, False)
        comp = np.where(alive, 0, -1).astype(np.int32)
        count = 1 if alive.any() else 0
    else:
        use_los = bool(config.require_los)
        if use_los:
            if gt_map is None:
                raise ValueError("require_los needs the ground-truth map (gt_map)")
            gt = np.asarray(gt_map)
            if gt.ndim != 2:
                raise ValueError(f"gt_map must be 2-D [H, W], got shape {gt.shape}")
            gt = _writable(gt, np.int8)
        else:
            gt = np.zeros((1, 1), dtype=np.int8)
        adj, comp, count = _graph_kernel(pos, _writable(alive, np.bool_), float(config.comm_range) ** 2, use_los, gt)

    sizes = np.bincount(comp[comp >= 0], minlength=count).astype(np.int32)
    node_size = np.where(alive, sizes[np.maximum(comp, 0)] if count else 0, 0)
    num_nodes = int(alive.sum())
    return CommState(
        adjacency=adj,
        component_id=comp,
        num_components=int(count),
        sizes=sizes,
        largest_fraction=float(sizes.max()) / num_nodes if num_nodes else 0.0,
        isolated_ids=np.flatnonzero(alive & (node_size == 1)).astype(np.int32),
        relay_ids=np.flatnonzero(status == AgentStatus.ACTUATOR_FAILED).astype(np.int32),
    )


Capabilities = Union[FaultCapabilities, Mapping, Sequence, np.ndarray]


def capability_of(capabilities: Capabilities, node_id: int) -> FaultCapabilities:
    """The :class:`~sim2d.faults.FaultCapabilities` of one node out of whatever the caller holds.

    Accepted: a single ``FaultCapabilities`` (the same for every node), a mapping ``{node: FaultCapabilities}`` (a node
    the mapping does not name is fully capable), a sequence of ``FaultCapabilities`` indexed by node, an ``int8[N]``
    status vector (then the capabilities are the status ones, as in ``CAPABILITIES_BY_STATUS``) or the ``bool[N, 5]``
    table of ``FaultInjector.capability_table``.
    """
    node = int(node_id)
    if node < 0:
        raise ValueError(f"node_id must be non-negative, got {node_id!r}")
    if isinstance(capabilities, FaultCapabilities):
        return capabilities
    if isinstance(capabilities, Mapping):
        found = capabilities.get(node)
        if found is None:
            return FaultCapabilities()
        if not isinstance(found, FaultCapabilities):
            raise TypeError(f"capabilities[{node}] must be FaultCapabilities, got {type(found).__name__}")
        return found
    array = np.asarray(capabilities)
    if array.dtype == object or (array.ndim == 1 and array.size and isinstance(array.flat[0], FaultCapabilities)):
        return array[node]
    if array.ndim == 2:
        if array.shape[1] != len(FaultCapabilities.FIELDS):
            raise ValueError(f"capability table must have {len(FaultCapabilities.FIELDS)} columns, got {array.shape[1]}")
        return FaultCapabilities(*[bool(v) for v in array[node]])
    if array.ndim == 1:
        return CAPABILITIES_BY_STATUS[AgentStatus(int(array[node]))]
    raise TypeError(f"cannot read capabilities of node {node} out of {type(capabilities).__name__}")


def can_forward(node_id: int, capabilities: Capabilities) -> bool:
    """True if ``node_id`` may relay a *third party's* message, i.e. act as a path-through hop.

    This is deliberately narrower than being a radio endpoint. A node with ``radio_endpoint_enabled=True`` and
    ``forward_enabled=False`` still originates and receives messages of its own -- that is what
    ``CommTransport.forwarding_enabled`` gates, transit traffic only -- but it must not carry a message whose origin
    and destination are both other nodes. A node whose radio is off entirely cannot forward either.
    """
    cap = capability_of(capabilities, node_id)
    return bool(cap.radio_endpoint_enabled and cap.forward_enabled)


def endpoint_mask(capabilities: Capabilities, num_nodes: int) -> np.ndarray:
    """``bool[num_nodes]`` of ``radio_endpoint_enabled``: who is a node of the graph at all."""
    return np.array([capability_of(capabilities, i).radio_endpoint_enabled for i in range(int(num_nodes))],
                    dtype=np.bool_)


def forward_mask(capabilities: Capabilities, num_nodes: int) -> np.ndarray:
    """``bool[num_nodes]`` of :func:`can_forward`: who may carry transit traffic."""
    return np.array([can_forward(i, capabilities) for i in range(int(num_nodes))], dtype=np.bool_)


def metrics(state: CommState, agent_ids: Sequence[str], transport: Optional[CommTransport] = None) -> dict:
    """``info["comm"]``: ``num_components``, ``largest_fraction``, ``isolated_ids``, ``relay_ids`` (id strings)."""
    result = {
        "num_components": int(state.num_components),
        "largest_fraction": float(state.largest_fraction),
        "isolated_ids": [agent_ids[i] for i in state.isolated_ids],
        "relay_ids": [agent_ids[i] for i in state.relay_ids],
    }
    if transport is not None:
        result["transport"] = transport.metrics()
    return result


class MessageKind(IntEnum):
    MAP_DELTA = 1
    POSITION = 2
    PLAN = 3
    FAULT = 4
    ACK = 5
    DELEGATION = 6
    ASSIGNMENT = 7


@dataclass(frozen=True)
class TransportConfig:
    """Time is in ticks; ``rate_bps`` is bits per tick (seconds when ticks are seconds)."""

    rate_bps: float = 1_000_000.0
    propagation_delay: float = 0.0
    loss_probability: float = 0.0
    queue_capacity_bytes: int = 1_000_000
    mtu: int = 1500
    ack_timeout: float = 10.0
    max_retries: int = 3
    seed: int = 0

    def __post_init__(self) -> None:
        for name in ("rate_bps", "ack_timeout"):
            if not math.isfinite(getattr(self, name)) or getattr(self, name) <= 0:
                raise ValueError(f"{name} must be finite and positive")
        if not math.isfinite(self.propagation_delay) or self.propagation_delay < 0:
            raise ValueError("propagation_delay must be finite and nonnegative")
        if not 0 <= self.loss_probability <= 1:
            raise ValueError("loss_probability must be in [0, 1]")
        for name, minimum in (("queue_capacity_bytes", 0), ("mtu", 13), ("max_retries", 0)):
            value = getattr(self, name)
            if not isinstance(value, int) or value < minimum:
                raise ValueError(f"{name} must be an integer >= {minimum}")


@dataclass(frozen=True)
class Message:
    """Versioned JSON payload in a fixed binary envelope; ids are nonnegative integers.

    Map cells use ``[[x, y, value], ...]``; other kinds accept JSON objects/lists.
    ``ttl`` is a hop budget. Fragment fields describe application messages; transport
    fragmentation is internal and never exposes partial payloads to the caller.
    """

    kind: MessageKind
    origin: int
    sender: int
    receiver: int
    seq: int
    created_tick: float
    payload: object = None
    payload_version: int = 1
    ttl: int = 64
    fragment_index: int = 0
    fragment_count: int = 1


_MESSAGE_HEADER = struct.Struct("!4sBIIIQdHHHHI")
_FRAGMENT_HEADER = struct.Struct("!4sII")


def encode_message(message: Message) -> bytes:
    """Canonical UTF-8 JSON with sorted keys and a network-byte-order binary header."""
    kind = MessageKind(message.kind)
    if not math.isfinite(message.created_tick) or message.created_tick < 0:
        raise ValueError("created_tick must be finite and nonnegative")
    if not 0 <= message.fragment_index < message.fragment_count:
        raise ValueError("invalid fragment information")
    payload = json.dumps(message.payload, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=False, allow_nan=False).encode("utf-8")
    return _MESSAGE_HEADER.pack(b"COM1", kind, message.origin, message.sender, message.receiver,
                                message.seq, message.created_tick, message.payload_version,
                                message.ttl, message.fragment_index, message.fragment_count,
                                len(payload)) + payload


def decode_message(data: bytes) -> Message:
    """Decode one complete message, rejecting incomplete envelopes."""
    magic, kind, origin, sender, receiver, seq, created, version, ttl, index, count, size = (
        _MESSAGE_HEADER.unpack(data[:_MESSAGE_HEADER.size]))
    if magic != b"COM1" or len(data) != _MESSAGE_HEADER.size + size:
        raise ValueError("invalid message envelope")
    return Message(MessageKind(kind), origin, sender, receiver, seq, created,
                   json.loads(data[_MESSAGE_HEADER.size:].decode("utf-8")), version, ttl, index, count)


class CommTransport:
    """Deterministic store-and-forward FIFO transport with end-to-end ACKs.

    The graph is a fixed boolean adjacency matrix. Each node has one independent
    transmitter; no interference or shared-channel contention is modeled. ACKs use
    the same queues, rate and loss as data. Timeouts start after the last source
    fragment finishes sending; callers should allow for the complete route RTT.
    Capacity counts waiting bytes, excluding the packet currently on the radio.
    ``forwarding_enabled[node] = False`` blocks transit traffic only.
    """

    def __init__(self, adjacency: np.ndarray, config: Optional[TransportConfig] = None,
                 forwarding_enabled: bool = True) -> None:
        self.config = config or TransportConfig()
        self.adjacency = np.array(adjacency, dtype=bool, copy=True)
        if self.adjacency.ndim != 2 or self.adjacency.shape[0] != self.adjacency.shape[1]:
            raise ValueError("adjacency must be square")
        n = len(self.adjacency)
        self.forwarding_enabled = np.full(n, forwarding_enabled, dtype=bool)
        self.now = 0.0
        self._rng = np.random.default_rng(self.config.seed)
        self._queues = [deque() for _ in range(n)]
        self._queued_bytes = [0] * n
        self._busy = [False] * n
        self._events = []
        self._serial = 0
        self._pending = {}
        self._submitted = set()
        self._seen = set()
        self._parts = {}
        self._delivered = []
        self._radio = []
        self._waits = []
        self._latencies = []
        self._drops = Counter()
        self._generated = self._attempted = self._received = self._goodput = self._retries = 0

    @staticmethod
    def _key(message: Message) -> tuple:
        return (message.origin, message.receiver, int(message.kind), message.seq, message.payload_version)

    def _route(self, source: int, target: int) -> tuple:
        queue = deque([(source,)])
        seen = {source}
        while queue:
            path = queue.popleft()
            if path[-1] == target:
                return path
            for node in np.flatnonzero(self.adjacency[path[-1]]):
                node = int(node)
                if node not in seen:
                    seen.add(node)
                    queue.append(path + (node,))
        return ()

    def _event(self, tick: float, kind: str, value: object) -> None:
        self._serial += 1
        heapq.heappush(self._events, (tick, self._serial, kind, value))

    def enqueue(self, message: Message) -> bool:
        """Serialize and queue at the current clock; false means a recorded admission drop.

        Sequence numbers must identify immutable content per origin/kind/receiver/version.
        Caller-supplied partial application messages are rejected; fragmentation is automatic.
        """
        encoded = encode_message(message)
        if message.fragment_index != 0 or message.fragment_count != 1:
            raise ValueError("enqueue requires a complete application message")
        if message.created_tick > self.now:
            raise ValueError("message cannot be created in the future")
        if not all(0 <= node < len(self.adjacency) for node in (message.origin, message.sender, message.receiver)):
            raise ValueError("message node outside graph")
        if message.sender == message.receiver:
            raise ValueError("transport requires distinct sender and receiver")
        key = self._key(message)
        if message.kind != MessageKind.ACK:
            self._submitted.add(key)
            if key in self._pending:
                raise ValueError("message identity already pending")
            self._pending[key] = [message, encoded, 0]
        return self._send(message, encoded, 0, generated=True)

    def _send(self, message: Message, encoded: bytes, attempt: int, generated: bool = False) -> bool:
        route = self._route(message.sender, message.receiver)
        limit = self.config.mtu - _FRAGMENT_HEADER.size
        chunks = [encoded] if len(encoded) <= self.config.mtu else [
            encoded[i:i + limit] for i in range(0, len(encoded), limit)]
        frames = chunks if len(chunks) == 1 else [
            _FRAGMENT_HEADER.pack(b"FRG1", i, len(chunks)) + chunk for i, chunk in enumerate(chunks)]
        if generated:
            self._generated += sum(map(len, frames))
        if not route:
            self._drops["no_route"] += 1
            self._schedule_timeout(message, attempt)
            return False
        if len(route) - 1 > message.ttl:
            self._drops["ttl"] += 1
            self._schedule_timeout(message, attempt)
            return False
        accepted = True
        for i, frame in enumerate(frames):
            packet = (message, frame, route, 0, attempt, i, len(frames))
            if not self._queue(packet):
                accepted = False
                if i == len(frames) - 1:
                    self._schedule_timeout(message, attempt)
        return accepted

    def _schedule_timeout(self, message: Message, attempt: int) -> None:
        if message.kind != MessageKind.ACK:
            self._event(self.now + self.config.ack_timeout, "timeout", (self._key(message), attempt))

    def _queue(self, packet: tuple) -> bool:
        node = packet[2][packet[3]]
        size = len(packet[1])
        if self._queued_bytes[node] + size > self.config.queue_capacity_bytes:
            self._drops["overflow"] += 1
            return False
        self._queues[node].append((self.now, packet))
        self._queued_bytes[node] += size
        self._start(node)
        return True

    def _start(self, node: int) -> None:
        if self._busy[node] or not self._queues[node]:
            return
        queued, packet = self._queues[node].popleft()
        size = len(packet[1])
        self._queued_bytes[node] -= size
        self._busy[node] = True
        self._waits.append(self.now - queued)
        self._attempted += size
        finish = self.now + 8 * size / self.config.rate_bps
        self._radio.append((self.now, finish))
        self._event(finish, "finish", packet)

    def advance(self, now: float) -> None:
        """Process only events at or before ``now``; future arrivals are not deliveries."""
        if not math.isfinite(now) or now < self.now:
            raise ValueError("clock must be finite and monotonic")
        while self._events and self._events[0][0] <= now:
            self.now, _, kind, value = heapq.heappop(self._events)
            if kind == "timeout":
                key, attempt = value
                pending = self._pending.get(key)
                if pending is not None and pending[2] == attempt:
                    if attempt < self.config.max_retries:
                        pending[2] += 1
                        self._retries += 1
                        self._send(pending[0], pending[1], pending[2])
                    else:
                        self._drops["retry_exhausted"] += 1
                continue
            message, frame, route, hop, attempt, index, count = value
            if kind == "finish":
                self._busy[route[hop]] = False
                if hop == 0 and index == count - 1:
                    self._schedule_timeout(message, attempt)
                if self._rng.random() < self.config.loss_probability:
                    self._drops["loss"] += 1
                else:
                    self._event(self.now + self.config.propagation_delay, "arrival", value)
                self._start(route[hop])
            else:
                self._received += len(frame)
                if hop + 1 < len(route) - 1:
                    if self.forwarding_enabled[route[hop + 1]]:
                        self._queue((message, frame, route, hop + 1, attempt, index, count))
                    else:
                        self._drops["forwarding_disabled"] += 1
                else:
                    key = self._key(message)
                    parts = self._parts.setdefault((key, attempt), {})
                    parts[index] = frame if count == 1 else frame[_FRAGMENT_HEADER.size:]
                    if len(parts) == count:
                        encoded = b"".join(parts[i] for i in range(count))
                        del self._parts[(key, attempt)]
                        self._complete(decode_message(encoded), encoded)
        self.now = float(now)

    def _complete(self, message: Message, encoded: bytes) -> None:
        key = self._key(message)
        if message.kind == MessageKind.ACK:
            self._pending.pop(tuple(message.payload), None)
            return
        if key not in self._seen:
            self._seen.add(key)
            self._goodput += len(encoded)
            self._latencies.append(self.now - message.created_tick)
            self._delivered.append(message)
        ack = Message(MessageKind.ACK, message.receiver, message.receiver, message.sender,
                      message.seq, self.now, list(key), message.payload_version, message.ttl)
        self._send(ack, encode_message(ack), 0, generated=True)

    def apply_delivered(self) -> list[Message]:
        """Drain unique complete data/control messages; this is the state integration point."""
        delivered, self._delivered = self._delivered, []
        return delivered

    def metrics(self) -> dict:
        """Cumulative wire costs and unique application-envelope goodput through the clock."""
        return {
            "bytes_generated": self._generated,
            "bytes_attempted": self._attempted,
            "bytes_received": self._received,
            "bytes_delivered_unique": self._goodput,
            "queue_wait_ticks": list(self._waits),
            "end_to_end_latency_ticks": list(self._latencies),
            "drop_reasons": dict(self._drops),
            "retry_count": self._retries,
            "undelivered_backlog": len(self._submitted - self._seen),
            "unacknowledged_backlog": len(self._pending),
            "queued_bytes": sum(self._queued_bytes),
            "radio_active_ticks": sum(max(0.0, min(self.now, end) - start) for start, end in self._radio),
        }
