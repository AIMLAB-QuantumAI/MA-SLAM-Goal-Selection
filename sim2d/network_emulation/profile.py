"""Versioned network-profile schema (``network-profile/1``) for the socket-level emulator.

A profile is the complete, reproducible description of one emulated network: the topology, which
nodes relay, every link's bandwidth / propagation delay / loss probability / queue capacity, the
transport parameters (MTU, ACK timeout, retry budget), the emulator's own settings and the random
seed. Two runs of the same profile and the same trace make the same delivery and drop decisions; see
:meth:`SocketRunResult.deterministic_digest`.

**Provenance is part of the schema, not a comment.** ``provenance.kind`` must be
``"synthetic_emulation"`` in version 1, because no measured link profile exists in this repository:
``docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md`` section 5 records that the measurement tool
has never been run on the robots. :meth:`NetworkProfile.validate` therefore *rejects*
``"derived_from_measurement"`` and tells the caller to add a schema version that carries the
measurement metadata (points, distances, walls, band, topology, raw CSV reference) instead of
relabelling a synthetic profile. ``provenance.claim_label`` is fixed to ``"emulation"`` and is the
only word any claim built on this profile may use: not "real Wi-Fi", not "field measurement", not
"measured link".

Units are SI: bits per second, seconds, bytes. ``comparison.tick_seconds`` is the one bridge to
``sim2d.comm.TransportConfig``, whose time unit is a tick and whose ``rate_bps`` is documented as
"bits per tick (seconds when ticks are seconds)". Only ``tick_seconds == 1.0`` lets the two engines
be compared without rescaling, and :meth:`NetworkProfile.to_transport_config` enforces that.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from ..comm import TransportConfig

SCHEMA_VERSION = "network-profile/1"

#: Provenance kinds the version-1 schema accepts. Only synthetic emulation is legal; see module docstring.
PROVENANCE_KINDS = ("synthetic_emulation",)
#: Provenance kinds that are reserved for a later schema version and rejected with an explanatory error.
RESERVED_PROVENANCE_KINDS = ("derived_from_measurement", "measured")
#: What a node does with transit traffic it is not allowed to forward.
BLOCKED_TRANSIT_ACTIONS = ("drop", "reset")
#: Only an in-process thread backend exists; see the emulator docstring for why and what it costs.
BACKENDS = ("thread",)


class ProfileError(ValueError):
    """A profile that the schema rejects. The message names the field and what version 1 allows."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ProfileError(message)


def _finite_positive(value: float, name: str) -> float:
    value = float(value)
    _require(value > 0.0 and value == value and value != float("inf"), f"{name} must be finite and positive, got {value!r}")
    return value


def _finite_nonnegative(value: float, name: str) -> float:
    value = float(value)
    _require(value >= 0.0 and value == value and value != float("inf"),
             f"{name} must be finite and nonnegative, got {value!r}")
    return value


@dataclass(frozen=True)
class ProvenanceBlock:
    """Where the numbers in this profile came from. ``measured`` is false by construction in version 1."""

    kind: str = "synthetic_emulation"
    measured: bool = False
    claim_label: str = "emulation"
    source: str = "hand-chosen values; no hardware measurement exists in this repository"
    notes: str = ""

    def validate(self) -> None:
        if self.kind in RESERVED_PROVENANCE_KINDS:
            raise ProfileError(
                f"provenance.kind={self.kind!r} is reserved for a future schema version. Version 1 cannot carry "
                "measurement metadata (point id, distance, wall count, band, link topology, raw CSV reference), so "
                "labelling a synthetic profile as measured would make the profile unverifiable. Keep "
                "'synthetic_emulation' until a measured-profile schema version exists.")
        _require(self.kind in PROVENANCE_KINDS,
                 f"provenance.kind must be one of {PROVENANCE_KINDS}, got {self.kind!r}")
        _require(self.measured is False, "provenance.measured must be false in network-profile/1")
        _require(self.claim_label == "emulation",
                 "provenance.claim_label is fixed to 'emulation': a claim built on this profile may not say "
                 "'real Wi-Fi', 'field measurement' or 'measured link'")

    def to_json(self) -> Dict[str, Any]:
        return {"kind": self.kind, "measured": self.measured, "claim_label": self.claim_label,
                "source": self.source, "notes": self.notes}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "ProvenanceBlock":
        return cls(kind=str(data.get("kind", "synthetic_emulation")),
                   measured=bool(data.get("measured", False)),
                   claim_label=str(data.get("claim_label", "emulation")),
                   source=str(data.get("source", "")),
                   notes=str(data.get("notes", "")))


@dataclass(frozen=True)
class LinkProfile:
    """One undirected link and its impairments.

    ``bandwidth_bps`` is the serialization rate the *sending* node applies to a frame on this link.
    ``propagation_delay_s`` is a one-way delay applied by the receiving node after the bytes have
    crossed the socket; it is never derived from a round-trip ping. ``loss_probability`` is an
    independent per-frame, per-hop Bernoulli draw. ``queue_capacity_bytes`` bounds the waiting bytes
    of the transmitter that feeds this link; because a node owns one transmitter (as in
    ``CommTransport``), a node's effective capacity is the minimum over its outgoing links and
    :meth:`NetworkProfile.to_transport_config` refuses a profile where they disagree.
    """

    a: int
    b: int
    bandwidth_bps: float = 1_000_000.0
    propagation_delay_s: float = 0.0
    loss_probability: float = 0.0
    queue_capacity_bytes: int = 1_000_000

    def validate(self, node_count: int) -> None:
        _require(isinstance(self.a, int) and isinstance(self.b, int), "link endpoints must be integers")
        _require(0 <= self.a < node_count and 0 <= self.b < node_count,
                 f"link ({self.a}, {self.b}) outside 0..{node_count - 1}")
        _require(self.a != self.b, f"link ({self.a}, {self.b}) is a self-loop")
        _finite_positive(self.bandwidth_bps, f"link ({self.a},{self.b}).bandwidth_bps")
        _finite_nonnegative(self.propagation_delay_s, f"link ({self.a},{self.b}).propagation_delay_s")
        _require(0.0 <= float(self.loss_probability) <= 1.0,
                 f"link ({self.a},{self.b}).loss_probability must be in [0, 1], got {self.loss_probability!r}")
        _require(isinstance(self.queue_capacity_bytes, int) and self.queue_capacity_bytes >= 0,
                 f"link ({self.a},{self.b}).queue_capacity_bytes must be a nonnegative integer")

    @property
    def key(self) -> Tuple[int, int]:
        return (min(self.a, self.b), max(self.a, self.b))

    def to_json(self) -> Dict[str, Any]:
        return {"a": self.a, "b": self.b, "bandwidth_bps": self.bandwidth_bps,
                "propagation_delay_s": self.propagation_delay_s, "loss_probability": self.loss_probability,
                "queue_capacity_bytes": self.queue_capacity_bytes}

    @classmethod
    def from_json(cls, data: Mapping[str, Any], defaults: Optional["LinkProfile"] = None) -> "LinkProfile":
        base = defaults or cls(a=0, b=1)
        return cls(a=int(data["a"]), b=int(data["b"]),
                   bandwidth_bps=float(data.get("bandwidth_bps", base.bandwidth_bps)),
                   propagation_delay_s=float(data.get("propagation_delay_s", base.propagation_delay_s)),
                   loss_probability=float(data.get("loss_probability", base.loss_probability)),
                   queue_capacity_bytes=int(data.get("queue_capacity_bytes", base.queue_capacity_bytes)))


@dataclass(frozen=True)
class TopologyProfile:
    """Who the nodes are, which pairs have a link, and which nodes may carry somebody else's traffic.

    ``forward_enabled`` and ``radio_endpoint_enabled`` use the vocabulary of
    ``sim2d.faults.FaultCapabilities``: a node with ``radio_endpoint_enabled=True`` and
    ``forward_enabled=False`` still sends and receives its own messages but must not relay transit
    traffic. ``relay_nodes`` is the declared role (which nodes the experiment *intends* as relays) and
    is checked against the topology: a declared relay must sit on at least one shortest path between
    two other nodes.
    """

    node_count: int
    links: Tuple[LinkProfile, ...] = ()
    node_ids: Tuple[str, ...] = ()
    relay_nodes: Tuple[int, ...] = ()
    forward_enabled: Tuple[bool, ...] = ()
    radio_endpoint_enabled: Tuple[bool, ...] = ()

    def __post_init__(self) -> None:
        if not self.node_ids:
            object.__setattr__(self, "node_ids", tuple(f"n{i}" for i in range(self.node_count)))
        if not self.forward_enabled:
            object.__setattr__(self, "forward_enabled", tuple([True] * self.node_count))
        if not self.radio_endpoint_enabled:
            object.__setattr__(self, "radio_endpoint_enabled", tuple([True] * self.node_count))

    def validate(self) -> None:
        _require(isinstance(self.node_count, int) and self.node_count >= 2,
                 f"topology.node_count must be an integer >= 2, got {self.node_count!r}")
        for name in ("node_ids", "forward_enabled", "radio_endpoint_enabled"):
            value = getattr(self, name)
            _require(len(value) == self.node_count,
                     f"topology.{name} must have {self.node_count} entries, got {len(value)}")
        _require(len(set(self.node_ids)) == self.node_count, "topology.node_ids must be unique")
        seen = set()
        for link in self.links:
            link.validate(self.node_count)
            _require(link.key not in seen, f"duplicate link {link.key}")
            seen.add(link.key)
        for node in self.relay_nodes:
            _require(0 <= int(node) < self.node_count, f"topology.relay_nodes contains {node!r}")
        adjacency = self.adjacency()
        for node in self.relay_nodes:
            _require(int(adjacency[int(node)].count(True)) >= 2,
                     f"node {node} is declared a relay but has fewer than two links, so it can never carry transit")

    def adjacency(self) -> List[List[bool]]:
        """Symmetric boolean adjacency, ``False`` on the diagonal, with non-endpoint nodes isolated.

        A node whose radio is off (``radio_endpoint_enabled=False``) loses every edge, exactly as
        ``sim2d.comm.comm_graph`` treats a node outside ``active_mask``.
        """
        adj = [[False] * self.node_count for _ in range(self.node_count)]
        for link in self.links:
            if self.radio_endpoint_enabled[link.a] and self.radio_endpoint_enabled[link.b]:
                adj[link.a][link.b] = True
                adj[link.b][link.a] = True
        return adj

    def link_map(self) -> Dict[Tuple[int, int], LinkProfile]:
        """``{(min, max): LinkProfile}`` for impairment lookup on either direction of a link."""
        return {link.key: link for link in self.links}

    def to_json(self) -> Dict[str, Any]:
        return {"node_count": self.node_count, "node_ids": list(self.node_ids),
                "relay_nodes": [int(n) for n in self.relay_nodes],
                "forward_enabled": [bool(v) for v in self.forward_enabled],
                "radio_endpoint_enabled": [bool(v) for v in self.radio_endpoint_enabled],
                "links": [link.to_json() for link in self.links]}

    @classmethod
    def from_json(cls, data: Mapping[str, Any], link_defaults: Optional[LinkProfile] = None) -> "TopologyProfile":
        count = int(data["node_count"])
        return cls(node_count=count,
                   links=tuple(LinkProfile.from_json(entry, link_defaults) for entry in data.get("links", ())),
                   node_ids=tuple(str(v) for v in data.get("node_ids", ())),
                   relay_nodes=tuple(int(v) for v in data.get("relay_nodes", ())),
                   forward_enabled=tuple(bool(v) for v in data.get("forward_enabled", ())),
                   radio_endpoint_enabled=tuple(bool(v) for v in data.get("radio_endpoint_enabled", ())))


@dataclass(frozen=True)
class TransportSettings:
    """End-to-end transport parameters; the names and meanings mirror ``sim2d.comm.TransportConfig``."""

    mtu_bytes: int = 1500
    ack_timeout_s: float = 10.0
    max_retries: int = 3

    def validate(self) -> None:
        _require(isinstance(self.mtu_bytes, int) and self.mtu_bytes >= 13,
                 f"transport.mtu_bytes must be an integer >= 13, got {self.mtu_bytes!r}")
        _finite_positive(self.ack_timeout_s, "transport.ack_timeout_s")
        _require(isinstance(self.max_retries, int) and self.max_retries >= 0,
                 f"transport.max_retries must be a nonnegative integer, got {self.max_retries!r}")

    def to_json(self) -> Dict[str, Any]:
        return {"mtu_bytes": self.mtu_bytes, "ack_timeout_s": self.ack_timeout_s, "max_retries": self.max_retries}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "TransportSettings":
        return cls(mtu_bytes=int(data.get("mtu_bytes", 1500)), ack_timeout_s=float(data.get("ack_timeout_s", 10.0)),
                   max_retries=int(data.get("max_retries", 3)))


@dataclass(frozen=True)
class EmulatorSettings:
    """How the emulator realises the profile. Every field here is a fidelity statement, not a knob.

    ``kernel_traffic_shaping`` is hard-wired to ``False``: shaping is sleep-based inside the Python
    process. No ``tc``/``netem`` qdisc, no Windows QoS policy, no ``dummynet`` is configured, so no
    claim about kernel-level shaping is available. ``backend`` is ``"thread"``: each node is a thread
    in one process that binds its own real socket, so the bytes traverse the OS loopback stack but the
    nodes share an address space and a GIL.
    """

    backend: str = "thread"
    bind_host: str = "127.0.0.1"
    blocked_transit_action: str = "drop"
    kernel_traffic_shaping: bool = False
    shaping_model: str = "sender sleeps 8*bytes/bandwidth_bps, receiver sleeps propagation_delay_s after recv"
    sleep_mode: str = "hybrid: time.sleep down to 1.5 ms, then perf_counter spin"
    loss_model: str = "independent per-frame, per-hop Bernoulli from blake2b(seed, link, message key, fragment, attempt)"

    def validate(self) -> None:
        _require(self.backend in BACKENDS, f"emulator.backend must be one of {BACKENDS}, got {self.backend!r}")
        _require(self.blocked_transit_action in BLOCKED_TRANSIT_ACTIONS,
                 f"emulator.blocked_transit_action must be one of {BLOCKED_TRANSIT_ACTIONS}, "
                 f"got {self.blocked_transit_action!r}")
        _require(self.kernel_traffic_shaping is False,
                 "emulator.kernel_traffic_shaping must be false: this emulator configures no tc/netem qdisc and no "
                 "Windows QoS policy, so it cannot support a kernel-shaping claim")
        _require(isinstance(self.bind_host, str) and self.bind_host != "",
                 "emulator.bind_host must be a non-empty string (loopback addresses only in this phase)")
        _require(self.bind_host.startswith("127.") or self.bind_host in ("localhost", "::1"),
                 f"emulator.bind_host must be a loopback address in this phase, got {self.bind_host!r}; a "
                 "multi-machine testbed is separate work and needs its own validity statement")

    def to_json(self) -> Dict[str, Any]:
        return {"backend": self.backend, "bind_host": self.bind_host,
                "blocked_transit_action": self.blocked_transit_action,
                "kernel_traffic_shaping": self.kernel_traffic_shaping, "shaping_model": self.shaping_model,
                "sleep_mode": self.sleep_mode, "loss_model": self.loss_model}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "EmulatorSettings":
        base = cls()
        return cls(backend=str(data.get("backend", base.backend)),
                   bind_host=str(data.get("bind_host", base.bind_host)),
                   blocked_transit_action=str(data.get("blocked_transit_action", base.blocked_transit_action)),
                   kernel_traffic_shaping=bool(data.get("kernel_traffic_shaping", False)),
                   shaping_model=str(data.get("shaping_model", base.shaping_model)),
                   sleep_mode=str(data.get("sleep_mode", base.sleep_mode)),
                   loss_model=str(data.get("loss_model", base.loss_model)))


@dataclass(frozen=True)
class NetworkProfile:
    """One complete, reproducible emulated network.

    ``horizon_s`` is the delivery deadline: a message whose last fragment is reassembled after
    ``horizon_s`` is recorded but is **not** an in-horizon delivery, matching
    ``CommTransport.advance(now)`` ("future arrivals are not deliveries"). ``tick_seconds`` is how
    many seconds one simulator tick represents; the comparison path requires ``1.0``.
    """

    profile_id: str
    description: str = ""
    seed: int = 0
    horizon_s: float = 10.0
    tick_seconds: float = 1.0
    topology: TopologyProfile = field(default_factory=lambda: TopologyProfile(node_count=2, links=(LinkProfile(0, 1),)))
    transport: TransportSettings = field(default_factory=TransportSettings)
    emulator: EmulatorSettings = field(default_factory=EmulatorSettings)
    provenance: ProvenanceBlock = field(default_factory=ProvenanceBlock)
    schema_version: str = SCHEMA_VERSION

    # -- construction ------------------------------------------------------------------------

    @classmethod
    def chain(cls, node_count: int = 3, *, profile_id: str = "chain", bandwidth_bps: float = 64_000.0,
              propagation_delay_s: float = 0.0, loss_probability: float = 0.0,
              queue_capacity_bytes: int = 1_000_000, seed: int = 0, horizon_s: float = 10.0,
              forward_enabled: Optional[Sequence[bool]] = None, mtu_bytes: int = 1500,
              ack_timeout_s: float = 10.0, max_retries: int = 3,
              blocked_transit_action: str = "drop", description: str = "") -> "NetworkProfile":
        """A line ``0-1-...-(n-1)``; every interior node is a declared relay. Used for the A-B-C case."""
        links = tuple(LinkProfile(i, i + 1, bandwidth_bps=bandwidth_bps, propagation_delay_s=propagation_delay_s,
                                  loss_probability=loss_probability, queue_capacity_bytes=queue_capacity_bytes)
                      for i in range(node_count - 1))
        topology = TopologyProfile(
            node_count=node_count, links=links, relay_nodes=tuple(range(1, node_count - 1)),
            forward_enabled=tuple(forward_enabled) if forward_enabled is not None else tuple([True] * node_count))
        profile = cls(profile_id=profile_id, description=description or f"{node_count}-node chain, loopback emulation",
                      seed=seed, horizon_s=horizon_s, topology=topology,
                      transport=TransportSettings(mtu_bytes=mtu_bytes, ack_timeout_s=ack_timeout_s,
                                                  max_retries=max_retries),
                      emulator=EmulatorSettings(blocked_transit_action=blocked_transit_action))
        profile.validate()
        return profile

    def with_forwarding(self, node: int, enabled: bool) -> "NetworkProfile":
        """The same profile with one node's transit permission flipped: the radio-only paired contrast."""
        flags = list(self.topology.forward_enabled)
        flags[int(node)] = bool(enabled)
        updated = replace(self, topology=replace(self.topology, forward_enabled=tuple(flags)))
        updated.validate()
        return updated

    def with_links(self, **overrides: Any) -> "NetworkProfile":
        """The same profile with every link's impairment fields overridden (bandwidth, delay, loss, capacity)."""
        links = tuple(replace(link, **overrides) for link in self.topology.links)
        updated = replace(self, topology=replace(self.topology, links=links))
        updated.validate()
        return updated

    # -- validation --------------------------------------------------------------------------

    def validate(self) -> None:
        _require(self.schema_version == SCHEMA_VERSION,
                 f"schema_version must be {SCHEMA_VERSION!r}, got {self.schema_version!r}; this reader does not "
                 "guess at other versions")
        _require(isinstance(self.profile_id, str) and self.profile_id != "", "profile_id must be a non-empty string")
        _require(isinstance(self.seed, int), f"seed must be an integer, got {self.seed!r}")
        _finite_positive(self.horizon_s, "horizon_s")
        _finite_positive(self.tick_seconds, "tick_seconds")
        self.provenance.validate()
        self.topology.validate()
        self.transport.validate()
        self.emulator.validate()
        for link in self.topology.links:
            frame = min(self.transport.mtu_bytes, 1 << 20)
            _require(link.queue_capacity_bytes == 0 or link.queue_capacity_bytes >= 1,
                     f"link {link.key} queue_capacity_bytes must allow at least one byte or be exactly 0")
            del frame

    # -- node / link queries -----------------------------------------------------------------

    def node_queue_capacity(self, node: int) -> int:
        """The transmitter's capacity at ``node``: the minimum over its outgoing links (one transmitter per node)."""
        caps = [link.queue_capacity_bytes for link in self.topology.links if node in (link.a, link.b)]
        return min(caps) if caps else 0

    def link_for(self, a: int, b: int) -> LinkProfile:
        link = self.topology.link_map().get((min(a, b), max(a, b)))
        if link is None:
            raise ProfileError(f"no link between {a} and {b} in profile {self.profile_id!r}")
        return link

    def uniform_links(self) -> bool:
        """True when every link shares bandwidth, delay, loss and capacity (the comparable-with-sim case)."""
        values = {(l.bandwidth_bps, l.propagation_delay_s, l.loss_probability, l.queue_capacity_bytes)
                  for l in self.topology.links}
        return len(values) <= 1

    def to_transport_config(self) -> TransportConfig:
        """The matching ``sim2d.comm.TransportConfig`` for the simulation side of the comparison.

        ``CommTransport`` holds one rate, one delay, one loss probability and one queue capacity for the
        whole graph, so a per-link profile has no faithful single-config image. Rather than silently
        averaging, this refuses a non-uniform profile: compare uniform profiles, or compare per-link
        socket numbers against nothing and say so.
        """
        _require(self.tick_seconds == 1.0,
                 f"to_transport_config needs tick_seconds == 1.0 (CommTransport counts ticks and documents "
                 f"rate_bps as bits per tick); profile has {self.tick_seconds!r}")
        _require(bool(self.topology.links), "to_transport_config needs at least one link")
        _require(self.uniform_links(),
                 "to_transport_config refuses a non-uniform profile: CommTransport has one rate, one propagation "
                 "delay, one loss probability and one queue capacity for the whole graph, and averaging per-link "
                 "values would invent a configuration neither engine ran")
        link = self.topology.links[0]
        return TransportConfig(rate_bps=link.bandwidth_bps, propagation_delay=link.propagation_delay_s,
                               loss_probability=link.loss_probability,
                               queue_capacity_bytes=link.queue_capacity_bytes, mtu=self.transport.mtu_bytes,
                               ack_timeout=self.transport.ack_timeout_s, max_retries=self.transport.max_retries,
                               seed=self.seed)

    # -- serialization -----------------------------------------------------------------------

    def to_json(self) -> Dict[str, Any]:
        return {"schema_version": self.schema_version, "profile_id": self.profile_id,
                "description": self.description, "seed": self.seed, "horizon_s": self.horizon_s,
                "comparison": {"tick_seconds": self.tick_seconds,
                               "sim_engine": "sim2d.comm.CommTransport",
                               "counted_byte_layer": "application envelope (COM1 header + JSON payload) plus the "
                                                     "FRG1 fragment header when a message is fragmented; link-layer "
                                                     "length prefix, TCP and IP headers are excluded"},
                "provenance": self.provenance.to_json(), "topology": self.topology.to_json(),
                "transport": self.transport.to_json(), "emulator": self.emulator.to_json()}

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> "NetworkProfile":
        version = str(data.get("schema_version", ""))
        _require(version == SCHEMA_VERSION,
                 f"schema_version must be {SCHEMA_VERSION!r}, got {version!r}")
        comparison = data.get("comparison", {}) or {}
        profile = cls(profile_id=str(data["profile_id"]), description=str(data.get("description", "")),
                      seed=int(data.get("seed", 0)), horizon_s=float(data.get("horizon_s", 10.0)),
                      tick_seconds=float(comparison.get("tick_seconds", 1.0)),
                      topology=TopologyProfile.from_json(data["topology"]),
                      transport=TransportSettings.from_json(data.get("transport", {})),
                      emulator=EmulatorSettings.from_json(data.get("emulator", {})),
                      provenance=ProvenanceBlock.from_json(data.get("provenance", {})))
        profile.validate()
        return profile

    def write(self, path: Path | str) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_json(), indent=2, sort_keys=False) + "\n", encoding="utf-8")
        return path

    @classmethod
    def read(cls, path: Path | str) -> "NetworkProfile":
        return cls.from_json(json.loads(Path(path).read_text(encoding="utf-8")))


_SCHEMA_PATH = Path(__file__).with_name("schema") / "network_profile.v1.schema.json"


def json_schema() -> Dict[str, Any]:
    """The JSON Schema (draft 2020-12) for ``network-profile/1``, as shipped next to this module."""
    return json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))


def iter_profile_fields() -> Iterable[Tuple[str, str]]:
    """``(dotted field, one-line meaning)`` for the documentation table; kept next to the schema on purpose."""
    return (
        ("schema_version", f"exactly {SCHEMA_VERSION!r}; a reader refuses any other version"),
        ("profile_id", "non-empty identifier used in report filenames"),
        ("description", "free text"),
        ("seed", "integer seed for every loss decision in the run"),
        ("horizon_s", "delivery deadline in seconds; a later completion is not an in-horizon delivery"),
        ("comparison.tick_seconds", "seconds per simulator tick; must be 1.0 to compare against CommTransport"),
        ("comparison.sim_engine", "which simulation engine the report compares against"),
        ("comparison.counted_byte_layer", "which byte layer both sides count"),
        ("provenance.kind", "'synthetic_emulation' only in version 1"),
        ("provenance.measured", "false by construction"),
        ("provenance.claim_label", "'emulation'; the only word a claim may use"),
        ("provenance.source", "where the numbers came from"),
        ("topology.node_count", "number of simulated nodes (>= 2)"),
        ("topology.node_ids", "per-node label, unique"),
        ("topology.links[].a / .b", "the two node indices of an undirected link"),
        ("topology.links[].bandwidth_bps", "serialization rate on that link, bits per second"),
        ("topology.links[].propagation_delay_s", "one-way delay, seconds; never a halved RTT"),
        ("topology.links[].loss_probability", "independent per-frame, per-hop drop probability"),
        ("topology.links[].queue_capacity_bytes", "waiting bytes allowed at the transmitter feeding this link"),
        ("topology.relay_nodes", "nodes the experiment declares as relays; each needs >= 2 links"),
        ("topology.forward_enabled", "per node: may carry a third party's message"),
        ("topology.radio_endpoint_enabled", "per node: has a radio at all; false removes every edge"),
        ("transport.mtu_bytes", "fragmentation threshold, same meaning as CommTransport.mtu"),
        ("transport.ack_timeout_s", "end-to-end ACK timeout, seconds"),
        ("transport.max_retries", "retransmission budget per message"),
        ("emulator.backend", "'thread': one thread per node, each with its own real socket"),
        ("emulator.bind_host", "loopback address the node listeners bind"),
        ("emulator.blocked_transit_action", "'drop' (discard + REFUSE notice) or 'reset' (TCP RST)"),
        ("emulator.kernel_traffic_shaping", "false; no tc/netem or QoS policy is configured"),
        ("emulator.shaping_model", "exactly how bandwidth and delay are applied"),
        ("emulator.sleep_mode", "how the sleeps are taken and their resolution"),
        ("emulator.loss_model", "how the drop decision is drawn"),
    )
