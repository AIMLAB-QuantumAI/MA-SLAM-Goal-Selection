"""Agent fault states and fault injection (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 6).

Status ladder, never reverted: ``ACTIVE(0) -> ACTUATOR_FAILED(1) -> SHUTDOWN(2)``. An ACTUATOR_FAILED agent keeps
sensing and communicating (it becomes a relay); a SHUTDOWN agent does nothing and is treated as a static obstacle by the
environment. The injector only owns the status vector and the bookkeeping; applying the consequences (overlay, masks,
rewards) is the environment's job.

Fault sources and the caps that apply to them
- explicit ``inject`` and the ``schedule`` bypass every cap;
- random faults (``step_random``), collision breakdown (``on_collisions``) and wear escalation (``accumulate_wear``)
  obey ``max_failed_fraction`` (at most ``floor(fraction * N)`` agents may be non-ACTIVE) and ``protect_last_active``
  (the last ACTIVE agent is never failed). A blocked ACTIVE -> failed transition increments ``events_suppressed``.
  Escalating an ACTUATOR_FAILED agent to SHUTDOWN changes neither the failed nor the active count, so it is never
  blocked.

Two opt-in mechanisms extend the legacy memoryless model (default off, byte-identical to before when off; design
rationale and hardware grounding in docs/large_scale/SPEC_AGENT_WEAR_AND_HAZARD_MODEL.md, citing the real LoCoBot
specs collected at docs/equipment/LoCoBot/ -- a finite, depleting battery motivates ``hazard_growth``, but no official
motor wear/degradation curve exists anywhere, so the wear magnitudes below are explicit modeling assumptions, not
spec-derived numbers):
- ``hazard_growth`` (``step_random``): the per-step random-fault rate grows linearly over the episode
  (``rate * (1 + hazard_growth * elapsed_fraction)``), modelling a robot that is more likely to fail the longer it has
  been running, on top of the flat baseline rate.
- ``wear_enabled`` (``accumulate_wear``): every wall or robot-robot collision (counted, not weighted by impact speed --
  a fixed increment per hit, deliberately conservative and identical for both execution backends, see env.py) adds to a
  hidden per-agent wear tally; crossing ``wear_actuator_threshold``/``wear_shutdown_threshold`` escalates the agent the
  same way a random or collision fault would. The tally is internal bookkeeping only -- it is never exposed to the
  policy (an agent cannot observe its own accumulated damage, matching how a real machine's internal wear is not
  self-evident without inspection).

Capabilities (``FaultCapabilities``, ``capability_table``, ``set_capability_override``)
--------------------------------------------------------------------------------------
The status ladder bundles five physically separate abilities into three states. ``FaultCapabilities`` names them
(``can_move``, ``can_sense``, ``can_export_storage``, ``radio_endpoint_enabled``, ``forward_enabled``) and
``CAPABILITIES_BY_STATUS`` derives them from ``AgentStatus`` exactly as the ``can_move``/``can_sense``/
``can_communicate`` masks above already imply: ACTIVE everything, ACTUATOR_FAILED everything but ``can_move``,
SHUTDOWN nothing. Without an override the capability masks are therefore the status masks, bit for bit.

``set_capability_override(robot_id, **kwargs)`` (or the ``capability_overrides`` constructor argument) pins individual
fields for individual robots *without touching AgentStatus*, which is what makes a radio-only causal contrast possible:
freeze a robot's location, sensing and stored data, then vary ``forward_enabled`` alone and nothing else about the
episode changes. An override is a research-harness instrument, not a fault source -- no automatic source ever writes
one, and the status ladder keeps its own semantics.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Optional, Sequence

import numpy as np

from .ids import format_agent_id, parse_agent_id, validate_num_agents


class AgentStatus(IntEnum):
    ACTIVE = 0
    ACTUATOR_FAILED = 1
    SHUTDOWN = 2


@dataclass(frozen=True)
class FaultCapabilities:
    """What a robot may physically still do, as five independent booleans.

    ``can_move``                move to another cell;
    ``can_sense``               run its lidar and write new cells into its own belief;
    ``can_export_storage``      hand the cells it already holds to somebody else;
    ``radio_endpoint_enabled``  originate and receive messages addressed to or from itself;
    ``forward_enabled``         relay a message whose origin and destination are both other robots.

    The last two are deliberately separate: a radio that still talks for its owner but refuses transit traffic is
    exactly the "no relay" arm of the radio-only contrast (see :func:`sim2d.comm.can_forward`).
    """

    can_move: bool = True
    can_sense: bool = True
    can_export_storage: bool = True
    radio_endpoint_enabled: bool = True
    forward_enabled: bool = True

    FIELDS = ("can_move", "can_sense", "can_export_storage", "radio_endpoint_enabled", "forward_enabled")

    def replace(self, **kwargs: object) -> "FaultCapabilities":
        """Copy with the named fields replaced; unknown names raise."""
        unknown = sorted(str(k) for k in kwargs if k not in FaultCapabilities.FIELDS)
        if unknown:
            raise ValueError(f"unknown capability field(s) {unknown}; valid fields: {list(FaultCapabilities.FIELDS)}")
        for key, value in kwargs.items():
            if not isinstance(value, (bool, np.bool_)):
                raise ValueError(f"capability {key} must be a bool, got {value!r}")
        return FaultCapabilities(**{**{f: getattr(self, f) for f in FaultCapabilities.FIELDS},
                                    **{k: bool(v) for k, v in kwargs.items()}})


# Exactly what the can_move / can_sense / can_communicate masks below already imply for each status, written out.
CAPABILITIES_BY_STATUS = {
    AgentStatus.ACTIVE: FaultCapabilities(True, True, True, True, True),
    AgentStatus.ACTUATOR_FAILED: FaultCapabilities(False, True, True, True, True),
    AgentStatus.SHUTDOWN: FaultCapabilities(False, False, False, False, False),
}


BREAKDOWN_MODES = ("faster", "both", "random_one")

# speeds are float32 quantities; treat differences below this as a tie in "faster" mode
_SPEED_TIE_TOL = 1e-6

_KIND_ALIASES = {
    "actuator": AgentStatus.ACTUATOR_FAILED,
    "actuator_failed": AgentStatus.ACTUATOR_FAILED,
    "shutdown": AgentStatus.SHUTDOWN,
}


def _coerce_kind(kind: object) -> AgentStatus:
    """A fault kind as ``AgentStatus``; accepts the enum, its integer value or a name such as ``"shutdown"``."""
    if isinstance(kind, str):
        try:
            return _KIND_ALIASES[kind.strip().lower()]
        except KeyError:
            raise ValueError(f"unknown fault kind {kind!r}; use one of {sorted(_KIND_ALIASES)}") from None
    try:
        if not isinstance(kind, (int, np.integer)) or isinstance(kind, (bool, np.bool_)):
            raise TypeError(kind)
        status = AgentStatus(int(kind))
    except (TypeError, ValueError):
        raise ValueError(f"unknown fault kind {kind!r}; use AgentStatus.ACTUATOR_FAILED or AgentStatus.SHUTDOWN") from None
    if status == AgentStatus.ACTIVE:
        raise ValueError("ACTIVE is not a fault kind; statuses are never reverted")
    return status


def _coerce_index(agent: object, num_agents: Optional[int]) -> int:
    """An agent as a 0-based index; accepts an integer or an ``"agent_007"`` id."""
    if isinstance(agent, str):
        idx = parse_agent_id(agent)
    elif isinstance(agent, (int, np.integer)) and not isinstance(agent, (bool, np.bool_)):
        idx = int(agent)
    else:
        raise ValueError(f"agent must be an index or an agent id, got {agent!r}")
    if idx < 0 or (num_agents is not None and idx >= num_agents):
        bound = "" if num_agents is None else f" for {num_agents} agents"
        raise ValueError(f"agent index {idx} out of range{bound}")
    return idx


@dataclass
class FaultConfig:
    """Fault settings. ``enabled=False`` turns every automatic source off (explicit ``inject`` still works)."""

    enabled: bool = False
    schedule: list = field(default_factory=list)      # [(step, agent_index, kind), ...]
    shutdown_rate: float = 0.0                        # per agent and step
    actuator_rate: float = 0.0                        # per agent and step
    hazard_growth: float = 0.0                        # step_random rate multiplier grows to (1+hazard_growth) by episode end
    collision_breakdown: bool = False
    impact_threshold: float = 1.5                     # relative speed [cells / micro-step]
    breakdown_mode: str = "faster"                    # "faster" | "both" | "random_one"
    wear_enabled: bool = False                        # accumulate a hidden per-hit damage tally (see module docstring)
    wear_per_wall_hit: float = 0.1                     # tally added for each wall/obstacle hit, either backend
    wear_per_agent_hit: float = 0.1                    # tally added for each robot-robot contact, either backend
    wear_actuator_threshold: float = 0.5              # tally at/above this escalates ACTIVE -> ACTUATOR_FAILED
    wear_shutdown_threshold: float = 1.0              # tally at/above this escalates straight to SHUTDOWN
    max_failed_fraction: float = 0.5
    protect_last_active: bool = True

    def __post_init__(self) -> None:
        for name in ("shutdown_rate", "actuator_rate", "max_failed_fraction"):
            value = float(getattr(self, name))
            if not 0.0 <= value <= 1.0:  # also rejects NaN
                raise ValueError(f"{name} must be in [0, 1], got {getattr(self, name)!r}")
        if not np.isfinite(float(self.hazard_growth)) or float(self.hazard_growth) < 0.0:
            raise ValueError(f"hazard_growth must be a finite value >= 0, got {self.hazard_growth!r}")
        if not float(self.impact_threshold) >= 0.0:
            raise ValueError(f"impact_threshold must be >= 0, got {self.impact_threshold!r}")
        if self.breakdown_mode not in BREAKDOWN_MODES:
            raise ValueError(f"breakdown_mode must be one of {BREAKDOWN_MODES}, got {self.breakdown_mode!r}")
        for name in ("wear_per_wall_hit", "wear_per_agent_hit"):
            if not float(getattr(self, name)) >= 0.0:
                raise ValueError(f"{name} must be >= 0, got {getattr(self, name)!r}")
        for name in ("wear_actuator_threshold", "wear_shutdown_threshold"):
            if not float(getattr(self, name)) > 0.0:
                raise ValueError(f"{name} must be > 0, got {getattr(self, name)!r}")
        if float(self.wear_shutdown_threshold) < float(self.wear_actuator_threshold):
            raise ValueError(
                f"wear_shutdown_threshold ({self.wear_shutdown_threshold!r}) must be >= "
                f"wear_actuator_threshold ({self.wear_actuator_threshold!r})"
            )
        normalised = []
        for entry in self.schedule:
            try:
                step, agent, kind = entry
            except (TypeError, ValueError):
                raise ValueError(f"schedule entries must be (step, agent_index, kind), got {entry!r}") from None
            if not isinstance(step, (int, np.integer)) or isinstance(step, (bool, np.bool_)) or int(step) < 0:
                raise ValueError(f"schedule step must be a non-negative integer, got {step!r}")
            normalised.append((int(step), _coerce_index(agent, None), _coerce_kind(kind)))
        self.schedule = normalised


@dataclass(frozen=True)
class FaultEvent:
    """One status transition. ``kind`` is the status the agent entered; ``cause`` says why."""

    step: int
    agent_index: int
    agent_id: str
    kind: AgentStatus
    cause: str

    def as_dict(self) -> dict:
        """JSON-friendly form for ``info["fault_events"]``."""
        return {
            "step": self.step,
            "agent_index": self.agent_index,
            "agent_id": self.agent_id,
            "kind": self.kind.name,
            "cause": self.cause,
        }


class FaultInjector:
    """Status vector plus the three fault sources. All randomness comes from the ``rng`` handed in.

    Draw counts depend only on the config and the call arguments, never on the current statuses, so two runs with equal
    seeds and inputs stay in lockstep.
    """

    def __init__(self, config: FaultConfig, num_agents: int, rng: np.random.Generator,
                 capability_overrides: Optional[dict] = None) -> None:
        if not isinstance(rng, np.random.Generator):
            raise TypeError(f"rng must be a numpy Generator, got {type(rng).__name__}")
        self.config = config
        self.num_agents = validate_num_agents(num_agents)
        self.rng = rng
        for step, agent, _ in config.schedule:
            if agent >= self.num_agents:
                raise ValueError(f"schedule entry at step {step} names agent index {agent}, fleet has {self.num_agents}")
        self._status = np.zeros(self.num_agents, dtype=np.int8)
        self._wear = np.zeros(self.num_agents, dtype=np.float32)
        self.history: list[FaultEvent] = []
        self.events_suppressed = 0
        # {robot index: {field: bool}}; empty means "capabilities are exactly the status masks" (the default)
        self._capability_overrides: dict = {}
        self.reset()
        for agent, fields in (capability_overrides or {}).items():
            self.set_capability_override(agent, **dict(fields))

    # ------------------------------------------------------------------ state
    def reset(self) -> None:
        """Back to an all-ACTIVE fleet with empty history and zero wear. The generator is left alone (the caller owns
        its seed), and so are the capability overrides: they describe the experiment, not the fleet's damage, so a
        harness sets them once and every episode keeps them (clear them with ``clear_capability_overrides``)."""
        self._status = np.zeros(self.num_agents, dtype=np.int8)
        self._wear = np.zeros(self.num_agents, dtype=np.float32)
        self.history = []
        self.events_suppressed = 0

    @property
    def statuses(self) -> np.ndarray:
        """``int8[N]`` of ``AgentStatus`` values, as a read-only view (mutate only through ``inject``)."""
        view = self._status.view()
        view.flags.writeable = False
        return view

    @property
    def max_failed(self) -> int:
        """Largest number of non-ACTIVE agents that random and collision faults may produce."""
        return int(np.floor(float(self.config.max_failed_fraction) * self.num_agents + 1e-9))

    @property
    def num_active(self) -> int:
        return int(np.count_nonzero(self._status == AgentStatus.ACTIVE))

    @property
    def num_failed(self) -> int:
        return self.num_agents - self.num_active

    @property
    def fleet_lost(self) -> bool:
        """True when no ACTIVE agent is left."""
        return self.num_active == 0

    def counts(self) -> dict:
        """Agents per status, keyed by ``AgentStatus`` name."""
        return {s.name: int(np.count_nonzero(self._status == s)) for s in AgentStatus}

    # ------------------------------------------------------------------ capabilities
    def set_capability_override(self, robot_id: object, **kwargs: object) -> FaultCapabilities:
        """Pin capability fields for one robot, leaving its ``AgentStatus`` alone. Returns its new capabilities.

        ``robot_id`` is an index or an ``"agent_007"`` id; every keyword must name a :class:`FaultCapabilities` field
        and take a bool. Fields not named keep following the status. This is the decoupling instrument of the
        radio-only contrast -- nothing in the fault model itself ever calls it.
        """
        idx = _coerce_index(robot_id, self.num_agents)
        if not kwargs:
            return self.capabilities(idx)
        probe = FaultCapabilities().replace(**kwargs)      # validates names and bool-ness before anything is stored
        pinned = dict(self._capability_overrides.get(idx, {}))
        pinned.update({key: bool(getattr(probe, key)) for key in kwargs})
        self._capability_overrides[idx] = pinned
        return self.capabilities(idx)

    def clear_capability_overrides(self, robot_id: object = None) -> None:
        """Drop the overrides of one robot, or of every robot when ``robot_id`` is ``None``."""
        if robot_id is None:
            self._capability_overrides.clear()
        else:
            self._capability_overrides.pop(_coerce_index(robot_id, self.num_agents), None)

    @property
    def capability_overrides(self) -> dict:
        """Copy of the override table, ``{robot index: {field: bool}}``."""
        return {idx: dict(fields) for idx, fields in self._capability_overrides.items()}

    def capabilities(self, robot_id: object) -> FaultCapabilities:
        """Capabilities of one robot: those of its status, with its overrides laid on top."""
        idx = _coerce_index(robot_id, self.num_agents)
        base = CAPABILITIES_BY_STATUS[AgentStatus(int(self._status[idx]))]
        pinned = self._capability_overrides.get(idx)
        return base.replace(**pinned) if pinned else base

    def capability_table(self) -> np.ndarray:
        """``bool[N, 5]`` of the :attr:`FaultCapabilities.FIELDS`, in that order, for the whole fleet.

        With no override set this is exactly the status table, so every mask below keeps its legacy value.
        """
        table = np.empty((self.num_agents, len(FaultCapabilities.FIELDS)), dtype=np.bool_)
        for status in AgentStatus:
            rows = self._status == status
            if rows.any():
                base = CAPABILITIES_BY_STATUS[status]
                table[rows] = [getattr(base, f) for f in FaultCapabilities.FIELDS]
        for idx, pinned in self._capability_overrides.items():
            for key, value in pinned.items():
                table[idx, FaultCapabilities.FIELDS.index(key)] = bool(value)
        return table

    def capability_mask(self, field: str) -> np.ndarray:
        """``bool[N]`` of one :class:`FaultCapabilities` field."""
        column = self.capability_table()[:, FaultCapabilities.FIELDS.index(field)]
        return np.ascontiguousarray(column)

    # ------------------------------------------------------------------ masks
    def can_move(self) -> np.ndarray:
        if self._capability_overrides:
            return self.capability_mask("can_move")
        return self._status == AgentStatus.ACTIVE

    def can_sense(self) -> np.ndarray:
        if self._capability_overrides:
            return self.capability_mask("can_sense")
        return self._status != AgentStatus.SHUTDOWN

    def can_communicate(self) -> np.ndarray:
        """Radio endpoint: may originate and receive its own messages (relaying is ``can_forward``)."""
        if self._capability_overrides:
            return self.capability_mask("radio_endpoint_enabled")
        return self._status != AgentStatus.SHUTDOWN

    def can_forward(self) -> np.ndarray:
        """May relay a third party's message. Follows ``can_communicate`` until an override separates them."""
        if self._capability_overrides:
            return self.capability_mask("forward_enabled")
        return self._status != AgentStatus.SHUTDOWN

    def can_export_storage(self) -> np.ndarray:
        """May hand the cells it already holds to somebody else."""
        if self._capability_overrides:
            return self.capability_mask("can_export_storage")
        return self._status != AgentStatus.SHUTDOWN

    def is_relay(self) -> np.ndarray:
        return self._status == AgentStatus.ACTUATOR_FAILED

    # ------------------------------------------------------------------ transitions
    def _apply(self, idx: int, kind: AgentStatus, step: int, cause: str) -> Optional[FaultEvent]:
        if self._status[idx] >= kind:  # same state or already worse: monotone, nothing to do
            return None
        self._status[idx] = kind
        event = FaultEvent(int(step), idx, format_agent_id(idx), AgentStatus(kind), cause)
        self.history.append(event)
        return event

    def _apply_capped(self, idx: int, kind: AgentStatus, step: int, cause: str) -> Optional[FaultEvent]:
        current = self._status[idx]
        if current >= kind:
            return None
        if current == AgentStatus.ACTIVE:
            if self.num_failed + 1 > self.max_failed or (self.config.protect_last_active and self.num_active <= 1):
                self.events_suppressed += 1
                return None
        return self._apply(idx, kind, step, cause)

    def inject(self, agent_index: object, kind: object, step: int = 0, cause: str = "manual") -> Optional[FaultEvent]:
        """Force a fault, bypassing the caps and ``config.enabled``. Returns ``None`` if nothing changed.

        SHUTDOWN is absorbing and ACTUATOR_FAILED may only escalate to SHUTDOWN.
        """
        idx = _coerce_index(agent_index, self.num_agents)
        return self._apply(idx, _coerce_kind(kind), step, cause)

    def scheduled(self, step: int) -> list[FaultEvent]:
        """Apply the schedule entries of ``step`` (in schedule order, caps bypassed). Empty when disabled."""
        if not self.config.enabled:
            return []
        events = []
        for s, agent, kind in self.config.schedule:
            if s == step:
                event = self._apply(agent, kind, step, "scheduled")
                if event is not None:
                    events.append(event)
        return events

    def step_random(self, step: int, max_steps: Optional[int] = None) -> list[FaultEvent]:
        """Independent per-agent, per-step Bernoulli faults; SHUTDOWN wins when both would fire.

        Hits are applied in ascending order of their uniform draw, so when a cap binds the survivors are a uniform
        random subset rather than the lowest indices. ``max_steps`` (the episode horizon) enables
        ``config.hazard_growth``: the effective rate is scaled by ``1 + hazard_growth * min(1, step / max_steps)``, so
        it grows linearly from the flat baseline at the first step to ``rate * (1 + hazard_growth)`` at the last one.
        Omitting ``max_steps`` (or ``hazard_growth == 0``) reproduces the flat legacy rate exactly.
        """
        cfg = self.config
        if not cfg.enabled or (cfg.shutdown_rate <= 0.0 and cfg.actuator_rate <= 0.0):
            return []
        if cfg.hazard_growth > 0.0 and max_steps:
            growth = 1.0 + cfg.hazard_growth * min(1.0, max(0.0, step / float(max_steps)))
        else:
            growth = 1.0
        shutdown_rate = min(1.0, cfg.shutdown_rate * growth)
        actuator_rate = min(1.0, cfg.actuator_rate * growth)
        draws = self.rng.random((2, self.num_agents))
        alive = self._status != AgentStatus.SHUTDOWN
        hit_shutdown = alive & (draws[0] < shutdown_rate)
        hit_actuator = (self._status == AgentStatus.ACTIVE) & ~hit_shutdown & (draws[1] < actuator_rate)
        candidates = np.flatnonzero(hit_shutdown | hit_actuator)
        keys = np.where(hit_shutdown, draws[0], draws[1])[candidates]
        events = []
        for idx in candidates[np.argsort(keys, kind="stable")]:
            kind = AgentStatus.SHUTDOWN if hit_shutdown[idx] else AgentStatus.ACTUATOR_FAILED
            event = self._apply_capped(int(idx), kind, step, "random")
            if event is not None:
                events.append(event)
        return events

    def on_collisions(
        self, step: int, pairs: np.ndarray, impacts: np.ndarray, speeds: np.ndarray
    ) -> list[FaultEvent]:
        """Collision breakdown: every pair with ``impact >= impact_threshold`` shuts down at least one member.

        ``pairs`` is ``int32[P, 2]``, ``impacts`` ``float32[P]`` (relative speed) and ``speeds`` ``float32[N]``.
        Pairs are handled most violent first (stable), each victim subject to the caps. ``breakdown_mode``:
        ``"faster"`` the member with the larger speed (a tie takes both), ``"both"``, ``"random_one"`` one member drawn
        from the generator (one draw per over-threshold pair, whatever the statuses). A victim that is already
        SHUTDOWN is a no-op, which still leaves the pair with a failed member.
        """
        cfg = self.config
        if not (cfg.enabled and cfg.collision_breakdown):
            return []
        pairs = np.asarray(pairs).reshape(-1, 2)
        impacts = np.asarray(impacts, dtype=np.float32).reshape(-1)
        speeds = np.asarray(speeds, dtype=np.float64).reshape(-1)
        if impacts.shape[0] != pairs.shape[0]:
            raise ValueError(f"pairs has {pairs.shape[0]} rows but impacts has {impacts.shape[0]} entries")
        if speeds.shape[0] != self.num_agents:
            raise ValueError(f"speeds must have one entry per agent ({self.num_agents}), got {speeds.shape[0]}")
        if pairs.size and (pairs.min() < 0 or pairs.max() >= self.num_agents or np.any(pairs[:, 0] == pairs[:, 1])):
            raise ValueError("pairs must name two distinct agents inside the fleet")
        hits = np.flatnonzero(impacts >= np.float32(cfg.impact_threshold))
        events = []
        for p in hits[np.argsort(-impacts[hits], kind="stable")]:
            lo, hi = sorted((int(pairs[p, 0]), int(pairs[p, 1])))
            if cfg.breakdown_mode == "random_one":
                victims = ((lo, hi)[int(self.rng.integers(2))],)
            else:
                victims = self._victims_by_speed(lo, hi, speeds, both=cfg.breakdown_mode == "both")
            for idx in victims:
                event = self._apply_capped(idx, AgentStatus.SHUTDOWN, step, "collision")
                if event is not None:
                    events.append(event)
        return events

    @staticmethod
    def _victims_by_speed(lo: int, hi: int, speeds: np.ndarray, both: bool) -> Sequence[int]:
        """Members of ``(lo, hi)`` to fail, faster first (ties by index) so a cap keeps the slower one."""
        if abs(speeds[lo] - speeds[hi]) <= _SPEED_TIE_TOL:
            return (lo, hi)
        faster, slower = (lo, hi) if speeds[lo] > speeds[hi] else (hi, lo)
        return (faster, slower) if both else (faster,)

    @property
    def wear(self) -> np.ndarray:
        """``float32[N]`` hidden per-agent damage tally, as an independent copy (mutating it cannot affect the
        injector's own state). Internal bookkeeping only -- this is deliberately never exposed through ``info`` (an
        agent cannot observe its own accumulated wear, see module docstring)."""
        return self._wear.copy()

    def accumulate_wear(self, step: int, amounts: np.ndarray, cause: str) -> list[FaultEvent]:
        """Add ``amounts`` (``float[N]``, one non-negative increment per agent) to the hidden wear tally and escalate
        any agent whose tally now reaches a threshold, subject to the usual caps.

        A no-op unless both ``config.enabled`` and ``config.wear_enabled`` are set. Already-SHUTDOWN agents keep
        accumulating (the tally is bookkeeping, not itself the visible status) but obviously cannot escalate further.
        An agent whose tally reaches ``wear_shutdown_threshold`` goes straight to SHUTDOWN even if it never spent a
        step at ACTUATOR_FAILED first (a bad-enough beating skips the intermediate state, like a single hard
        collision would).
        """
        cfg = self.config
        if not cfg.enabled or not cfg.wear_enabled:
            return []
        amounts = np.asarray(amounts, dtype=np.float32).reshape(-1)
        if amounts.shape[0] != self.num_agents:
            raise ValueError(f"amounts must have one entry per agent ({self.num_agents}), got {amounts.shape[0]}")
        if not np.all(np.isfinite(amounts)):
            raise ValueError("wear amounts must be finite")
        if np.any(amounts < 0.0):
            raise ValueError("wear amounts must be non-negative")
        self._wear += amounts
        events: list[FaultEvent] = []
        reaches_shutdown = self._wear >= cfg.wear_shutdown_threshold
        for idx in np.flatnonzero(reaches_shutdown):
            event = self._apply_capped(int(idx), AgentStatus.SHUTDOWN, step, cause)
            if event is not None:
                events.append(event)
        # excludes reaches_shutdown agents even if their SHUTDOWN attempt above was capped/suppressed: retrying the
        # same agent for the lesser status would double-count it in events_suppressed for what is really one blocked
        # escalation, not two
        for idx in np.flatnonzero(
            ~reaches_shutdown & (self._status == AgentStatus.ACTIVE) & (self._wear >= cfg.wear_actuator_threshold)
        ):
            event = self._apply_capped(int(idx), AgentStatus.ACTUATOR_FAILED, step, cause)
            if event is not None:
                events.append(event)
        return events
