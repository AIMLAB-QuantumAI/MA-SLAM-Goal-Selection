"""Agent ids and fault injection (docs/large_scale/SPEC_LARGE_SCALE_ENV.md sections 2 and 6): id round trips, validation, the status semantics table,
caps, breakdown modes, suppression accounting and determinism."""
import numpy as np
import pytest

from sim2d.faults import AgentStatus, FaultConfig, FaultEvent, FaultInjector
from sim2d.ids import MAX_AGENTS, agent_ids, format_agent_id, parse_agent_id, validate_num_agents

ACTIVE, ACT, DOWN = AgentStatus.ACTIVE, AgentStatus.ACTUATOR_FAILED, AgentStatus.SHUTDOWN


def make(n=8, seed=0, **kw):
    kw.setdefault("enabled", True)
    return FaultInjector(FaultConfig(**kw), n, np.random.default_rng(seed))


def set_status(inj, statuses):
    for i, s in enumerate(statuses):
        if s != ACTIVE:
            inj.inject(i, s, step=0, cause="setup")


# ---------------------------------------------------------------- ids
def test_format_and_parse_round_trip_for_every_index():
    assert format_agent_id(0) == "agent_001"
    assert format_agent_id(9) == "agent_010"
    assert format_agent_id(127) == "agent_128"
    for i in range(MAX_AGENTS):
        assert parse_agent_id(format_agent_id(i)) == i
    assert format_agent_id(np.int64(5)) == "agent_006"
    assert parse_agent_id("agent_001") == 0 and parse_agent_id("agent_128") == 127


@pytest.mark.parametrize("bad", [-1, 128, 1000, True, 1.0, "3", None, np.float64(2.0)])
def test_format_agent_id_rejects_bad_indices(bad):
    with pytest.raises(ValueError):
        format_agent_id(bad)


@pytest.mark.parametrize(
    "bad",
    ["", "agent_000", "agent_129", "agent_1", "agent_0001", "Agent_001", "agent-001", " agent_001", "agent_001 ",
     "agent_00a", "agent_\u0660\u0660\u0661", None, 1, b"agent_001"],
)
def test_parse_agent_id_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        parse_agent_id(bad)


def test_agent_ids_lists_sorted_unique_ids():
    ids = agent_ids(128)
    assert ids[0] == "agent_001" and ids[-1] == "agent_128" and len(set(ids)) == 128 and ids == sorted(ids)
    assert agent_ids(3) == ["agent_001", "agent_002", "agent_003"]
    with pytest.raises(ValueError):
        agent_ids(0)


@pytest.mark.parametrize("ok", [1, 4, 64, 128, np.int64(7), np.int32(128), np.uint8(9), np.float64(4.0), np.float32(16.0)])
def test_validate_num_agents_accepts_integral_values_and_returns_int(ok):
    out = validate_num_agents(ok)
    assert type(out) is int and out == int(ok)


@pytest.mark.parametrize(
    "bad", [0, -3, 129, 10**6, True, False, np.bool_(True), 4.0, 4.5, np.float64(4.5), np.float32(2.5), np.float64("nan"),
            np.float64("inf"), "4", None, [4], (4,)],
)
def test_validate_num_agents_rejects_everything_else_with_a_clear_message(bad):
    with pytest.raises(ValueError, match="num_agents.*128"):
        validate_num_agents(bad)


# ---------------------------------------------------------------- state and masks
def test_fresh_injector_state():
    inj = make(5)
    assert inj.statuses.dtype == np.int8 and inj.statuses.tolist() == [0] * 5
    assert inj.can_move().all() and inj.can_sense().all() and inj.can_communicate().all() and not inj.is_relay().any()
    assert inj.counts() == {"ACTIVE": 5, "ACTUATOR_FAILED": 0, "SHUTDOWN": 0}
    assert not inj.fleet_lost and inj.events_suppressed == 0 and inj.history == []
    with pytest.raises(ValueError):
        inj.statuses[0] = 2            # read-only view: transitions only go through inject()


def test_masks_follow_the_status_table():
    inj = make(3)
    inj.inject(1, ACT, 1)
    inj.inject(2, DOWN, 1)
    assert inj.statuses.tolist() == [0, 1, 2]
    assert inj.can_move().tolist() == [True, False, False]
    assert inj.can_sense().tolist() == [True, True, False]
    assert inj.can_communicate().tolist() == [True, True, False]
    assert inj.is_relay().tolist() == [False, True, False]
    assert inj.counts() == {"ACTIVE": 1, "ACTUATOR_FAILED": 1, "SHUTDOWN": 1}
    m = inj.can_move()
    m[:] = True                        # masks are copies
    assert inj.can_move().tolist() == [True, False, False]


def test_fleet_lost_means_no_active_agent_left():
    inj = make(3)
    inj.inject(0, DOWN)
    inj.inject(1, ACT)
    assert not inj.fleet_lost
    inj.inject(2, ACT)
    assert inj.fleet_lost              # actuator-failed agents cannot move, so the fleet is lost
    assert make(1).fleet_lost is False


# ---------------------------------------------------------------- inject semantics
@pytest.mark.parametrize(
    "start,kind,expect_status,expect_event",
    [
        (ACTIVE, ACT, ACT, True),
        (ACTIVE, DOWN, DOWN, True),
        (ACT, DOWN, DOWN, True),       # escalation
        (ACT, ACT, ACT, False),
        (DOWN, ACT, DOWN, False),      # never revert
        (DOWN, DOWN, DOWN, False),     # absorbing
    ],
)
def test_inject_transition_table(start, kind, expect_status, expect_event):
    inj = make(3)
    if start != ACTIVE:
        inj.inject(1, start)
    n_before = len(inj.history)
    event = inj.inject(1, kind, step=7, cause="unit")
    assert inj.statuses[1] == expect_status
    assert (event is not None) == expect_event
    assert len(inj.history) == n_before + int(expect_event)
    assert inj.statuses[0] == ACTIVE and inj.statuses[2] == ACTIVE
    if event is not None:
        assert isinstance(event, FaultEvent)
        assert (event.step, event.agent_index, event.agent_id, event.kind, event.cause) == (7, 1, "agent_002", kind, "unit")
        assert event.as_dict() == {"step": 7, "agent_index": 1, "agent_id": "agent_002", "kind": kind.name, "cause": "unit"}


def test_inject_accepts_ids_names_and_ints_and_rejects_nonsense():
    inj = make(4)
    assert inj.inject("agent_003", "shutdown", 2).agent_index == 2
    assert inj.inject(np.int64(0), 1, 2).kind == ACT
    assert inj.inject(1, "actuator_failed", 2).kind == ACT
    for bad_kind in (ACTIVE, 0, 3, "explode", None, 1.5, True):
        with pytest.raises(ValueError):
            inj.inject(3, bad_kind)
    for bad_agent in (-1, 4, "agent_005", "bogus", 1.0, None):
        with pytest.raises(ValueError):
            inj.inject(bad_agent, DOWN)
    assert inj.statuses.tolist() == [1, 1, 2, 0]


def test_inject_works_even_when_disabled_and_ignores_caps():
    inj = make(2, enabled=False)
    assert inj.inject(0, DOWN) is not None and inj.inject(1, DOWN) is not None
    assert inj.fleet_lost and inj.events_suppressed == 0


def test_statuses_are_monotone_under_any_mix_of_operations():
    rng = np.random.default_rng(1)
    n = 12
    inj = make(n, seed=2, shutdown_rate=0.03, actuator_rate=0.05, collision_breakdown=True, max_failed_fraction=0.7,
               protect_last_active=False, schedule=[(3, 4, "actuator"), (9, 4, "shutdown"), (5, 6, "shutdown")])
    prev = inj.statuses.copy()
    for step in range(60):
        inj.scheduled(step)
        inj.step_random(step)
        p = rng.integers(0, n, size=(3, 2))
        p[:, 1] = (p[:, 0] + 1 + rng.integers(0, n - 1, size=3)) % n
        inj.on_collisions(step, p.astype(np.int32), rng.uniform(0, 3, 3).astype(np.float32), rng.uniform(0, 2, n))
        if step % 7 == 0:
            inj.inject(int(rng.integers(n)), ACT if step % 2 else DOWN, step)
        assert (inj.statuses >= prev).all()
        prev = inj.statuses.copy()
    assert prev.max() == DOWN and len({e.agent_index for e in inj.history if e.kind == DOWN}) == int((prev == DOWN).sum())
    # each agent has at most one transition per rung of the ladder
    assert all(sum(e.agent_index == i for e in inj.history) <= 2 for i in range(n))


def test_reset_restores_a_healthy_fleet():
    inj = make(4, shutdown_rate=1.0, max_failed_fraction=0.5)
    inj.step_random(0)
    assert inj.num_failed == 2 and inj.events_suppressed == 2 and inj.history
    inj.reset()
    assert inj.statuses.tolist() == [0] * 4 and inj.events_suppressed == 0 and inj.history == [] and not inj.fleet_lost


# ---------------------------------------------------------------- disabled config
def test_disabled_config_does_nothing_automatically():
    inj = make(6, enabled=False, shutdown_rate=1.0, actuator_rate=1.0, collision_breakdown=True,
               schedule=[(0, 0, "shutdown")], max_failed_fraction=1.0, protect_last_active=False)
    state = inj.rng.bit_generator.state
    assert inj.scheduled(0) == []
    assert inj.step_random(0) == []
    pairs = np.array([[0, 1], [2, 3]], dtype=np.int32)
    assert inj.on_collisions(0, pairs, np.array([9.0, 9.0], np.float32), np.ones(6, np.float32)) == []
    assert inj.statuses.tolist() == [0] * 6 and inj.history == [] and inj.events_suppressed == 0
    assert inj.rng.bit_generator.state == state           # not even a random draw


def test_enabled_but_all_sources_off_does_nothing():
    inj = make(6)                                          # rates 0, no schedule, no collision breakdown
    state = inj.rng.bit_generator.state
    assert inj.step_random(0) == [] and inj.scheduled(0) == []
    pairs = np.array([[0, 1]], dtype=np.int32)
    assert inj.on_collisions(0, pairs, np.array([9.0], np.float32), np.ones(6, np.float32)) == []
    assert inj.statuses.tolist() == [0] * 6 and inj.rng.bit_generator.state == state


# ---------------------------------------------------------------- scheduled faults
def test_scheduled_events_fire_on_their_step_only_and_once():
    inj = make(4, schedule=[(3, 0, "shutdown"), (3, 1, ACT), (5, 1, 2), (3, 0, ACT)])
    assert inj.scheduled(2) == []
    ev = inj.scheduled(3)
    assert [(e.agent_index, e.kind, e.cause, e.step) for e in ev] == [(0, DOWN, "scheduled", 3), (1, ACT, "scheduled", 3)]
    assert inj.statuses.tolist() == [2, 1, 0, 0]           # the later "actuator" entry for agent 0 could not revert it
    assert inj.scheduled(3) == []                          # idempotent
    ev = inj.scheduled(5)
    assert [(e.agent_index, e.kind) for e in ev] == [(1, DOWN)]
    assert inj.scheduled(6) == [] and inj.statuses.tolist() == [2, 2, 0, 0]


def test_scheduled_events_bypass_the_caps():
    inj = make(4, max_failed_fraction=0.25, protect_last_active=True, schedule=[(0, i, "shutdown") for i in range(4)])
    assert len(inj.scheduled(0)) == 4
    assert inj.fleet_lost and inj.num_failed == 4 and inj.events_suppressed == 0


def test_scheduled_faults_count_towards_the_cap_of_random_faults():
    inj = make(4, shutdown_rate=1.0, max_failed_fraction=0.5, schedule=[(0, 3, "shutdown")])
    inj.scheduled(0)
    ev = inj.step_random(1)
    assert len(ev) == 1 and inj.num_failed == 2 and inj.events_suppressed == 2


def test_schedule_validation():
    with pytest.raises(ValueError):
        make(4, schedule=[(0, 4, "shutdown")])              # agent out of range
    for bad in ([(0, 0, ACTIVE)], [(-1, 0, "shutdown")], [(0, 0)], [(0, 0, "nope")], [(0.5, 0, 1)], [(0, -1, 1)]):
        with pytest.raises(ValueError):
            FaultConfig(enabled=True, schedule=bad)
    cfg = FaultConfig(schedule=[(np.int64(2), "agent_002", "SHUTDOWN"), (1, 0, 1)])
    assert cfg.schedule == [(2, 1, DOWN), (1, 0, ACT)]


# ---------------------------------------------------------------- random faults
def test_random_faults_follow_the_bernoulli_rate():
    rate, hits = 0.05, 0
    for seed in range(100):                                 # 100 independent fleets of 128: 12800 trials
        inj = make(128, seed=seed, shutdown_rate=rate, max_failed_fraction=1.0, protect_last_active=False)
        events = inj.step_random(0)
        assert len(events) == int((inj.statuses == DOWN).sum())
        assert all(e.cause == "random" and e.kind == DOWN and e.step == 0 for e in events)
        hits += len(events)
        again = inj.step_random(1)                          # only agents that are still alive can be hit again
        assert not ({e.agent_index for e in again} & {e.agent_index for e in events})
    assert 0.85 * 12800 * rate <= hits <= 1.15 * 12800 * rate      # 640 expected, sd ~ 25


def test_random_hits_use_the_documented_draws_and_pick_the_smallest_draw_first_under_a_cap():
    n = 10
    inj = make(n, seed=11, shutdown_rate=1.0, max_failed_fraction=0.1, protect_last_active=False)
    draws = np.random.default_rng(11).random((2, n))
    events = inj.step_random(0)
    assert [e.agent_index for e in events] == [int(np.argmin(draws[0]))]
    assert inj.events_suppressed == n - 1


def test_cap_victims_are_not_biased_towards_low_indices():
    victims = set()
    for seed in range(30):
        inj = make(10, seed=seed, shutdown_rate=1.0, max_failed_fraction=0.1, protect_last_active=False)
        victims.add(inj.step_random(0)[0].agent_index)
    assert len(victims) >= 6


def test_max_failed_fraction_limits_random_faults_and_counts_suppressed_attempts():
    inj = make(10, shutdown_rate=1.0, max_failed_fraction=0.5)
    events = inj.step_random(0)
    assert len(events) == 5 and inj.num_failed == 5 and inj.num_active == 5 and inj.events_suppressed == 5
    assert inj.step_random(1) == []                         # every remaining agent is tried and blocked again
    assert inj.events_suppressed == 10
    assert inj.num_failed == inj.max_failed == 5


def test_hazard_growth_scales_the_rate_linearly_over_the_episode_and_defaults_to_flat():
    n, base = 100, 0.1
    draws = np.random.default_rng(3).random((2, n))
    flat = make(n, seed=3, shutdown_rate=base, max_failed_fraction=1.0, protect_last_active=False)
    assert len(flat.step_random(0, max_steps=100)) == int((draws[0] < base).sum())        # default hazard_growth=0.0
    at_start = make(n, seed=3, shutdown_rate=base, hazard_growth=1.0, max_failed_fraction=1.0, protect_last_active=False)
    assert len(at_start.step_random(0, max_steps=100)) == int((draws[0] < base).sum())    # step=0 -> growth factor 1.0
    at_end = make(n, seed=3, shutdown_rate=base, hazard_growth=1.0, max_failed_fraction=1.0, protect_last_active=False)
    assert len(at_end.step_random(100, max_steps=100)) == int((draws[0] < 2 * base).sum())  # step==max_steps -> rate doubled
    no_horizon = make(n, seed=3, shutdown_rate=base, hazard_growth=5.0, max_failed_fraction=1.0, protect_last_active=False)
    assert len(no_horizon.step_random(50)) == int((draws[0] < base).sum())                # max_steps omitted -> flat rate


def test_hazard_growth_rate_is_capped_at_one():
    inj = make(30, seed=1, shutdown_rate=0.9, hazard_growth=5.0, max_failed_fraction=1.0, protect_last_active=False)
    events = inj.step_random(100, max_steps=100)                                  # growth=6 -> 0.9*6=5.4, capped to 1.0
    assert len(events) == 30 and inj.fleet_lost


def test_cap_floors_and_a_single_agent_fleet_never_fails_randomly():
    assert make(7, max_failed_fraction=0.5).max_failed == 3
    assert make(4, max_failed_fraction=0.3).max_failed == 1
    assert make(100, max_failed_fraction=0.29).max_failed == 29         # 0.29 * 100 == 28.999999999999996 in floats
    inj = make(1, shutdown_rate=1.0)
    assert inj.step_random(0) == [] and inj.events_suppressed == 1 and inj.statuses.tolist() == [0]


def test_protect_last_active_keeps_one_agent_alive_unless_switched_off():
    inj = make(6, shutdown_rate=1.0, max_failed_fraction=1.0, protect_last_active=True)
    assert len(inj.step_random(0)) == 5
    assert inj.num_active == 1 and inj.events_suppressed == 1 and not inj.fleet_lost
    inj = make(6, shutdown_rate=1.0, max_failed_fraction=1.0, protect_last_active=False)
    assert len(inj.step_random(0)) == 6 and inj.fleet_lost and inj.events_suppressed == 0


def test_escalation_of_a_relay_is_not_blocked_by_the_caps():
    inj = make(4, shutdown_rate=1.0, max_failed_fraction=0.5, protect_last_active=True)
    inj.inject(0, ACT)
    inj.inject(1, ACT)                                      # failed count is at the cap
    events = inj.step_random(0)
    assert sorted((e.agent_index, e.kind) for e in events) == [(0, DOWN), (1, DOWN)]
    assert inj.statuses.tolist() == [2, 2, 0, 0] and inj.events_suppressed == 2


def test_shutdown_wins_over_actuator_failure_when_both_fire_and_actuator_only_hits_active_agents():
    inj = make(5, shutdown_rate=1.0, actuator_rate=1.0, max_failed_fraction=1.0, protect_last_active=False)
    assert {e.kind for e in inj.step_random(0)} == {DOWN}
    inj = make(5, actuator_rate=1.0, max_failed_fraction=1.0, protect_last_active=False)
    inj.inject(0, DOWN)
    inj.inject(1, ACT)
    events = inj.step_random(0)
    assert sorted(e.agent_index for e in events) == [2, 3, 4] and {e.kind for e in events} == {ACT}
    assert inj.statuses.tolist() == [2, 1, 1, 1, 1]         # actuator faults never touch failed agents


def test_random_draw_count_does_not_depend_on_the_statuses():
    a, b = make(6, seed=5, shutdown_rate=0.3), make(6, seed=5, shutdown_rate=0.3)
    for i in range(6):
        b.inject(i, DOWN)
    a.step_random(0)
    b.step_random(0)
    assert a.rng.random() == b.rng.random()


# ---------------------------------------------------------------- wear (cumulative damage)
def test_wear_accumulates_silently_until_a_threshold_is_crossed():
    inj = make(3, wear_enabled=True, wear_actuator_threshold=1.0, wear_shutdown_threshold=2.0,
               max_failed_fraction=1.0, protect_last_active=False)
    assert inj.accumulate_wear(0, [0.4, 0.0, 0.0], "wall") == []
    assert inj.wear.tolist() == pytest.approx([0.4, 0.0, 0.0])
    assert inj.statuses.tolist() == [0, 0, 0]                                  # below threshold: no visible effect
    assert inj.accumulate_wear(1, [0.4, 0.0, 0.0], "wall") == []               # 0.8 total, still below 1.0
    events = inj.accumulate_wear(2, [0.3, 0.0, 0.0], "wall")                   # 1.1 total -> crosses 1.0
    assert [(e.agent_index, e.kind, e.cause, e.step) for e in events] == [(0, ACT, "wall", 2)]
    assert inj.statuses.tolist() == [1, 0, 0]


def test_wear_crossing_the_shutdown_threshold_in_one_call_skips_actuator_failed():
    inj = make(2, wear_enabled=True, wear_actuator_threshold=0.5, wear_shutdown_threshold=1.0,
               max_failed_fraction=1.0, protect_last_active=False)
    events = inj.accumulate_wear(0, [1.5, 0.0], "agent")                       # one big hit clears both thresholds at once
    assert [(e.agent_index, e.kind) for e in events] == [(0, DOWN)]
    assert inj.statuses.tolist() == [2, 0]


def test_wear_is_gated_by_both_enabled_and_wear_enabled():
    disabled_fleet = FaultInjector(
        FaultConfig(enabled=False, wear_enabled=True, wear_actuator_threshold=0.1), 2, np.random.default_rng(0))
    assert disabled_fleet.accumulate_wear(0, [10.0, 10.0], "wall") == [] and disabled_fleet.wear.tolist() == [0.0, 0.0]
    wear_off = make(2, wear_enabled=False, wear_actuator_threshold=0.1)
    assert wear_off.accumulate_wear(0, [10.0, 10.0], "wall") == [] and wear_off.wear.tolist() == [0.0, 0.0]


def test_wear_escalation_respects_the_usual_caps():
    inj = make(4, wear_enabled=True, wear_actuator_threshold=0.5, max_failed_fraction=0.5, protect_last_active=False)
    events = inj.accumulate_wear(0, [1.0, 1.0, 1.0, 1.0], "wall")
    assert len(events) == 2 and inj.num_failed == 2 and inj.events_suppressed == 2


def test_wear_property_is_an_isolated_copy_and_reset_clears_it():
    inj = make(2, wear_enabled=True)
    inj.accumulate_wear(0, [0.3, 0.1], "wall")
    snapshot = inj.wear
    snapshot[0] = 5.0                       # mutating the returned array must not reach back into the injector
    assert inj.wear == pytest.approx([0.3, 0.1])
    inj.reset()
    assert inj.wear.tolist() == [0.0, 0.0]


def test_accumulate_wear_validates_amounts():
    inj = make(3, wear_enabled=True)
    with pytest.raises(ValueError):
        inj.accumulate_wear(0, [0.1, 0.1], "wall")                             # wrong length
    with pytest.raises(ValueError):
        inj.accumulate_wear(0, [-0.1, 0.0, 0.0], "wall")                       # negative
    with pytest.raises(ValueError):
        inj.accumulate_wear(0, [float("nan"), 0.0, 0.0], "wall")               # NaN would silently poison the tally
    with pytest.raises(ValueError):
        inj.accumulate_wear(0, [float("inf"), 0.0, 0.0], "wall")               # inf is not a valid hit increment


# ---------------------------------------------------------------- determinism
def run_episode(seed, steps=40, n=20):
    inj = FaultInjector(
        FaultConfig(enabled=True, shutdown_rate=0.02, actuator_rate=0.03, collision_breakdown=True,
                    breakdown_mode="random_one", max_failed_fraction=0.6, schedule=[(10, 0, "shutdown")]),
        n, np.random.default_rng(seed))
    drive = np.random.default_rng(1234)                    # identical collisions for every run
    log = []
    for step in range(steps):
        pairs = drive.integers(0, n, size=(4, 2))
        pairs[:, 1] = (pairs[:, 0] + 1 + drive.integers(0, n - 1, size=4)) % n
        events = inj.scheduled(step) + inj.step_random(step) + inj.on_collisions(
            step, pairs.astype(np.int32), drive.uniform(0, 3, 4).astype(np.float32), drive.uniform(0, 2, n).astype(np.float32))
        log.append([e.as_dict() for e in events])
    return log, inj.statuses.tolist(), inj.events_suppressed


def test_equal_seeds_give_identical_episodes_and_different_seeds_differ():
    assert run_episode(7) == run_episode(7)
    assert run_episode(7) != run_episode(8)
    assert len({tuple(run_episode(s)[1]) for s in range(6)}) > 1


# ---------------------------------------------------------------- collision breakdown
def cfg_kw(**kw):
    kw.setdefault("collision_breakdown", True)
    kw.setdefault("max_failed_fraction", 1.0)
    kw.setdefault("protect_last_active", False)
    return kw


def collide(inj, pairs, impacts, speeds, step=4):
    return inj.on_collisions(step, np.asarray(pairs, dtype=np.int32).reshape(-1, 2), np.asarray(impacts, dtype=np.float32),
                             np.asarray(speeds, dtype=np.float32))


def test_faster_mode_shuts_down_only_the_faster_robot_and_a_tie_takes_both():
    inj = make(4, **cfg_kw())
    ev = collide(inj, [[0, 1]], [2.0], [1.0, 2.0, 0.0, 0.0])
    assert [(e.agent_index, e.kind, e.cause, e.step) for e in ev] == [(1, DOWN, "collision", 4)]
    assert inj.statuses.tolist() == [0, 2, 0, 0]
    ev = collide(inj, [[3, 2]], [2.0], [0.0, 0.0, 1.0, 1.0])
    assert sorted(e.agent_index for e in ev) == [2, 3] and inj.statuses.tolist() == [0, 2, 2, 2]


def test_faster_mode_is_independent_of_the_pair_orientation():
    for pair in ([0, 1], [1, 0]):
        inj = make(2, **cfg_kw())
        collide(inj, [pair], [2.0], [3.0, 1.0])
        assert inj.statuses.tolist() == [2, 0]


def test_both_mode_takes_both_members():
    inj = make(4, **cfg_kw(breakdown_mode="both"))
    ev = collide(inj, [[0, 1]], [2.0], [1.0, 2.0, 0.0, 0.0])
    assert [e.agent_index for e in ev] == [1, 0]           # faster first
    assert inj.statuses.tolist() == [2, 2, 0, 0]


def test_random_one_mode_takes_exactly_one_member_and_both_members_occur():
    hits = []
    for seed in range(40):
        inj = make(2, seed=seed, **cfg_kw(breakdown_mode="random_one"))
        ev = collide(inj, [[0, 1]], [2.0], [1.0, 1.0])
        assert len(ev) == 1 and inj.num_failed == 1
        hits.append(ev[0].agent_index)
    assert set(hits) == {0, 1} and 10 <= hits.count(0) <= 30
    a, b = (make(2, seed=9, **cfg_kw(breakdown_mode="random_one")) for _ in range(2))
    assert collide(a, [[0, 1]], [2.0], [0, 0]) == collide(b, [[0, 1]], [2.0], [0, 0])


def test_only_collisions_at_or_above_the_impact_threshold_break_robots():
    inj = make(4, **cfg_kw(impact_threshold=1.5))
    assert collide(inj, [[0, 1], [2, 3]], [1.49, 1.0], [1, 2, 1, 2]) == []
    assert len(collide(inj, [[0, 1]], [1.5], [1, 2, 0, 0])) == 1               # inclusive
    inj = make(2, **cfg_kw(impact_threshold=1.3))
    assert len(collide(inj, [[0, 1]], [np.float32(1.3)], [1, 2])) == 1         # float32 impacts vs a double threshold
    inj = make(2, **cfg_kw(impact_threshold=0.0))
    assert len(collide(inj, [[0, 1]], [0.0], [1, 2])) == 1


def test_collision_breakdown_flag_gates_collision_faults():
    inj = make(2, collision_breakdown=False, max_failed_fraction=1.0, protect_last_active=False)
    assert collide(inj, [[0, 1]], [9.0], [1, 2]) == [] and inj.statuses.tolist() == [0, 0]


def test_most_violent_collisions_are_handled_first_when_a_cap_binds_and_suppression_is_counted():
    inj = make(4, **cfg_kw(max_failed_fraction=0.5))
    ev = collide(inj, [[0, 1], [2, 3]], [2.0, 3.0], [1, 1, 1, 1])                # ties: 4 victims, room for 2
    assert sorted(e.agent_index for e in ev) == [2, 3]
    assert inj.statuses.tolist() == [0, 0, 2, 2] and inj.events_suppressed == 2


def test_protect_last_active_applies_to_collisions():
    inj = make(2, **cfg_kw(protect_last_active=True))
    ev = collide(inj, [[0, 1]], [2.0], [1, 1])
    assert [e.agent_index for e in ev] == [0] and inj.statuses.tolist() == [2, 0]
    assert inj.events_suppressed == 1 and not inj.fleet_lost


def test_already_failed_members_and_relay_escalation():
    inj = make(3, **cfg_kw(max_failed_fraction=0.34))                            # cap: 1 failed agent
    inj.inject(1, DOWN)
    assert collide(inj, [[0, 1]], [2.0], [1.0, 2.0, 0.0]) == []                  # victim already down: no-op, no suppression
    assert inj.events_suppressed == 0 and inj.statuses.tolist() == [0, 2, 0]
    inj = make(3, **cfg_kw(max_failed_fraction=0.34))
    inj.inject(1, ACT)
    ev = collide(inj, [[0, 1]], [2.0], [1.0, 2.0, 0.0])                          # relay escalates although the cap is reached
    assert [(e.agent_index, e.kind) for e in ev] == [(1, DOWN)] and inj.events_suppressed == 0


def test_a_collision_with_nothing_over_threshold_or_no_pairs_is_a_no_op():
    inj = make(3, **cfg_kw())
    state = inj.rng.bit_generator.state
    assert inj.on_collisions(0, np.zeros((0, 2), np.int32), np.zeros(0, np.float32), np.zeros(3, np.float32)) == []
    assert inj.rng.bit_generator.state == state


def test_on_collisions_validates_its_inputs():
    inj = make(3, **cfg_kw())
    speeds = np.zeros(3, np.float32)
    with pytest.raises(ValueError):
        inj.on_collisions(0, np.array([[0, 1]], np.int32), np.array([1.0, 2.0], np.float32), speeds)
    with pytest.raises(ValueError):
        inj.on_collisions(0, np.array([[0, 1]], np.int32), np.array([2.0], np.float32), np.zeros(2, np.float32))
    for pairs in ([[0, 0]], [[0, 3]], [[-1, 1]]):
        with pytest.raises(ValueError):
            inj.on_collisions(0, np.array(pairs, np.int32), np.array([2.0], np.float32), speeds)


def ref_collisions(status, pairs, impacts, speeds, cfg):
    """Straight-line model of the rules in docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 6 used as an oracle."""
    status = list(status)
    n, suppressed = len(status), 0
    cap = int(np.floor(cfg.max_failed_fraction * n + 1e-9))
    thr = np.float32(cfg.impact_threshold)
    order = sorted((p for p in range(len(pairs)) if np.float32(impacts[p]) >= thr), key=lambda p: (-float(impacts[p]), p))
    for p in order:
        a, b = sorted(int(v) for v in pairs[p])
        if abs(float(speeds[a]) - float(speeds[b])) <= 1e-6:
            victims = [a, b]
        else:
            fast, slow = (a, b) if speeds[a] > speeds[b] else (b, a)
            victims = [fast, slow] if cfg.breakdown_mode == "both" else [fast]
        for v in victims:
            if status[v] == 2:
                continue
            if status[v] == 0:
                failed = sum(s != 0 for s in status)
                if failed + 1 > cap or (cfg.protect_last_active and n - failed <= 1):
                    suppressed += 1
                    continue
            status[v] = 2
    return status, suppressed


@pytest.mark.parametrize("mode", ["faster", "both"])
def test_collision_rules_match_the_reference_model_on_random_cases(mode):
    rng = np.random.default_rng(100 + len(mode))
    for case in range(250):
        n = int(rng.integers(2, 11))
        cfg = FaultConfig(enabled=True, collision_breakdown=True, breakdown_mode=mode, impact_threshold=1.5,
                          max_failed_fraction=float(rng.choice([0.0, 0.25, 0.5, 0.75, 1.0])),
                          protect_last_active=bool(rng.integers(2)))
        inj = FaultInjector(cfg, n, np.random.default_rng(case))
        start = rng.choice([0, 1, 2], size=n, p=[0.6, 0.25, 0.15])
        set_status(inj, [AgentStatus(int(s)) for s in start])
        n_pairs = int(rng.integers(0, 7))
        pairs = np.array([rng.choice(n, size=2, replace=False) for _ in range(n_pairs)], dtype=np.int32).reshape(-1, 2)
        impacts = rng.choice([0.5, 1.0, 1.5, 2.0, 2.5, 3.0], size=n_pairs).astype(np.float32)
        speeds = rng.choice([0.0, 0.5, 1.0, 2.0], size=n).astype(np.float32)
        want_status, want_suppressed = ref_collisions(start, pairs, impacts, speeds, cfg)
        inj.on_collisions(case, pairs, impacts, speeds)
        assert inj.statuses.tolist() == want_status, (case, mode)
        assert inj.events_suppressed == want_suppressed, (case, mode)


@pytest.mark.parametrize("mode", ["faster", "both", "random_one"])
def test_every_over_threshold_collision_leaves_at_least_one_failed_member_when_uncapped(mode):
    rng = np.random.default_rng(7)
    for case in range(120):
        n = int(rng.integers(2, 12))
        inj = FaultInjector(FaultConfig(enabled=True, collision_breakdown=True, breakdown_mode=mode,
                                        max_failed_fraction=1.0, protect_last_active=False),
                            n, np.random.default_rng(case))
        pairs = np.array([rng.choice(n, size=2, replace=False) for _ in range(6)], dtype=np.int32)
        impacts = rng.uniform(0.0, 3.0, 6).astype(np.float32)
        speeds = rng.uniform(0.0, 2.0, n).astype(np.float32)
        events = inj.on_collisions(case, pairs, impacts, speeds)
        over = impacts >= 1.5
        assert all(inj.statuses[a] == DOWN or inj.statuses[b] == DOWN for (a, b), o in zip(pairs, over) if o)
        assert inj.events_suppressed == 0
        assert len(events) <= (2 if mode == "both" else 1) * int(over.sum())        # a speed tie (both) never occurs here


def test_capped_runs_never_exceed_the_limits_for_random_and_collision_faults():
    rng = np.random.default_rng(5)
    for case in range(60):
        n = int(rng.integers(2, 17))
        frac = float(rng.choice([0.25, 0.5, 0.8]))
        inj = FaultInjector(FaultConfig(enabled=True, shutdown_rate=0.15, actuator_rate=0.15, collision_breakdown=True,
                                        breakdown_mode=str(rng.choice(["faster", "both", "random_one"])),
                                        max_failed_fraction=frac, protect_last_active=True),
                            n, np.random.default_rng(case))
        for step in range(15):
            pairs = np.array([rng.choice(n, size=2, replace=False) for _ in range(3)], dtype=np.int32)
            inj.step_random(step)
            inj.on_collisions(step, pairs, rng.uniform(1.5, 3, 3).astype(np.float32), rng.uniform(0, 2, n))
            assert inj.num_failed <= inj.max_failed
            assert inj.num_active >= 1
        assert not inj.fleet_lost


def test_config_validation():
    for kw in (dict(breakdown_mode="both_or_none"), dict(shutdown_rate=-0.1), dict(actuator_rate=1.5),
               dict(max_failed_fraction=1.1), dict(impact_threshold=-1.0), dict(shutdown_rate=float("nan")),
               dict(hazard_growth=-0.1), dict(wear_per_wall_hit=-0.1), dict(wear_per_agent_hit=-0.1),
               dict(wear_actuator_threshold=0.0), dict(wear_shutdown_threshold=0.0),
               dict(wear_actuator_threshold=1.0, wear_shutdown_threshold=0.5)):
        with pytest.raises(ValueError):
            FaultConfig(**kw)
    cfg = FaultConfig()
    assert (cfg.enabled, cfg.schedule, cfg.shutdown_rate, cfg.actuator_rate, cfg.hazard_growth, cfg.collision_breakdown,
            cfg.impact_threshold, cfg.breakdown_mode, cfg.wear_enabled, cfg.wear_per_wall_hit, cfg.wear_per_agent_hit,
            cfg.wear_actuator_threshold, cfg.wear_shutdown_threshold, cfg.max_failed_fraction, cfg.protect_last_active) == (
        False, [], 0.0, 0.0, 0.0, False, 1.5, "faster", False, 0.1, 0.1, 0.5, 1.0, 0.5, True)
    assert FaultConfig().schedule is not FaultConfig().schedule
    with pytest.raises(ValueError):
        FaultInjector(cfg, 0, np.random.default_rng(0))
    with pytest.raises(ValueError):
        FaultInjector(cfg, 129, np.random.default_rng(0))
    with pytest.raises(TypeError):
        FaultInjector(cfg, 4, 0)
