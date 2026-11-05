"""Capability masks (sim2d.faults) and message-delivered belief sharing (ComponentMapEnv delivery_mode="transport").

Three things are checked here:

  - the capability layer is a *refinement* of the status ladder, not a change to it: with no override set every mask
    equals the expression it replaced, and an override moves one ability of one robot without moving its AgentStatus;
  - the motion and sensing loops of ``env._execute_grid`` and ``sim2d.coordination._execute_grid`` read those masks,
    the micro-step-0 sweep of an immobile robot included;
  - ``delivery_mode="transport"`` routes the belief updates through ``sim2d.comm.CommTransport``, so a robot that is a
    radio endpoint but not a relay (``forward_enabled=False``) keeps talking to its direct neighbours while an
    end-to-end path through it is blocked. ``delivery_mode="instant"`` (the default) stays what it was.
"""
import importlib.util
import os
from pathlib import Path

import numpy as np
import pytest

from env import MultiAgentExplorationEnv
from sim2d.comm import (CommConfig, CommTransport, Message, MessageKind, TransportConfig, can_forward, capability_of,
                        comm_graph, endpoint_mask, forward_mask)
from sim2d.component_maps import ComponentMapEnv
from sim2d.coordination import CoordinatedEnv, CoordinationConfig
from sim2d.faults import CAPABILITIES_BY_STATUS, AgentStatus, FaultCapabilities, FaultConfig, FaultInjector
from sim2d.presets import reward_preset

FREE, OCC, UNKNOWN = 1, -1, 0
KW = dict(obs_mode="local", local_window=33, neighbor_obs="knn", knn_k=8, aux_obs=True)
CHAIN = np.array([[False, True, False], [True, False, True], [False, True, False]])


def injector(n=4, **kw):
    return FaultInjector(FaultConfig(enabled=False), n, np.random.default_rng(0), **kw)


# ------------------------------------------------------------------------------------------- capabilities: defaults
def test_default_capabilities_are_exactly_the_status_masks():
    """No override: every mask is the legacy expression, for every status, bit for bit."""
    f = injector(6)
    f.inject(1, "actuator")
    f.inject(2, "shutdown")
    status = np.asarray(f.statuses)
    np.testing.assert_array_equal(f.can_move(), status == AgentStatus.ACTIVE)
    for mask in (f.can_sense(), f.can_communicate(), f.can_forward(), f.can_export_storage()):
        np.testing.assert_array_equal(mask, status != AgentStatus.SHUTDOWN)
    table = f.capability_table()
    for i, s in enumerate(status):
        base = CAPABILITIES_BY_STATUS[AgentStatus(int(s))]
        assert f.capabilities(i) == base
        np.testing.assert_array_equal(table[i], [getattr(base, k) for k in FaultCapabilities.FIELDS])
    assert f.capability_overrides == {}


def test_an_override_moves_one_ability_of_one_robot_and_leaves_agent_status_alone():
    f = injector(4)
    before = np.array(f.statuses, copy=True)
    caps = f.set_capability_override(2, can_move=False, forward_enabled=False)
    np.testing.assert_array_equal(f.statuses, before)                      # the ladder is untouched
    assert caps == FaultCapabilities(can_move=False, forward_enabled=False)
    np.testing.assert_array_equal(f.can_move(), [True, True, False, True])
    np.testing.assert_array_equal(f.can_forward(), [True, True, False, True])
    np.testing.assert_array_equal(f.can_communicate(), [True] * 4)         # still an endpoint, just not a relay
    np.testing.assert_array_equal(f.can_sense(), [True] * 4)
    assert f.capability_overrides == {2: {"can_move": False, "forward_enabled": False}}

    f.set_capability_override("agent_003", can_move=True)                  # ids work (1-based), and fields merge
    assert f.capabilities(2) == FaultCapabilities(forward_enabled=False)
    f.reset()                                                              # an episode boundary keeps the instrument
    assert f.capabilities(2) == FaultCapabilities(forward_enabled=False)
    f.clear_capability_overrides(2)
    assert f.capabilities(2) == FaultCapabilities() and f.capability_overrides == {}


def test_an_override_can_keep_a_shutdown_robots_radio_without_reviving_it():
    """The point of the decoupling: SHUTDOWN normally means all five off, an override lifts exactly one."""
    f = injector(3, capability_overrides={0: {"radio_endpoint_enabled": True}})
    f.inject(0, "shutdown")
    assert int(f.statuses[0]) == int(AgentStatus.SHUTDOWN)
    assert f.capabilities(0) == FaultCapabilities(False, False, False, True, False)
    np.testing.assert_array_equal(f.can_communicate(), [True, True, True])
    np.testing.assert_array_equal(f.can_move(), [False, True, True])


def test_capability_fields_are_validated():
    f = injector(2)
    with pytest.raises(ValueError, match="unknown capability field"):
        f.set_capability_override(0, can_fly=True)
    with pytest.raises(ValueError, match="must be a bool"):
        f.set_capability_override(0, can_move=1)
    with pytest.raises(ValueError, match="out of range"):
        f.set_capability_override(5, can_move=False)


# ----------------------------------------------------------------------------------- capability gating in the loops
def grid_env(cls=MultiAgentExplorationEnv, **kw):
    env = cls(num_agents=3, reward_config=reward_preset("v2"), target_coverage=2.0, max_episode_steps=20, **KW, **kw)
    env.reset(seed=5)
    return env


def stay_actions(env):
    centre = env.local_window // 2
    return [(centre, centre)] * env.num_agents


def goal_actions(env, info, rng):
    out = []
    for row in info["action_mask"]:
        k = int(rng.choice(np.flatnonzero(row)))
        out.append((k % env.action_width, k // env.action_width))
    return out


@pytest.mark.parametrize("cls,extra", [(MultiAgentExplorationEnv, {}),
                                       (ComponentMapEnv, {}),
                                       (CoordinatedEnv, {"coordination": CoordinationConfig(legacy_motion=False)})])
def test_can_move_false_freezes_a_robot_but_it_keeps_sensing(cls, extra):
    """An ACTIVE robot pinned to can_move=False must stay put and still run its once-per-decision sweep."""
    env = grid_env(cls, **extra)
    rng = np.random.default_rng(1)
    env.set_capability_override(0, can_move=False)
    known_before = int(np.count_nonzero(env.global_map != UNKNOWN))
    start = env.agent_positions.copy()
    for _ in range(4):
        obs, _, term, trunc, info = env.step(goal_actions(env, env._build_info(
            invalid_goals=0, collisions=0, new_free=0, new_obstacles=0), rng))
        if term or trunc:
            break
    np.testing.assert_array_equal(env.agent_positions[0], start[0])        # frozen ...
    assert int(env.agent_status[0]) == int(AgentStatus.ACTIVE)             # ... without a fault state
    assert (env.agent_positions[1:] != start[1:]).any()                    # the others did move
    assert int(np.count_nonzero(env.global_map != UNKNOWN)) > known_before  # and sensing went on


@pytest.mark.parametrize("cls,extra", [(MultiAgentExplorationEnv, {}),
                                       (ComponentMapEnv, {}),
                                       (CoordinatedEnv, {"coordination": CoordinationConfig(legacy_motion=False)})])
def test_can_sense_false_stops_new_observations_even_when_the_status_allows_them(cls, extra):
    """The micro-step-0 sweep of an immobile robot is still a sweep: can_sense=False has to stop it too.

    Both arms are an ACTUATOR_FAILED robot teleported to a patch it has never seen, so the only thing that can reveal
    cells is that once-per-decision sweep. ``can_sense=False`` has to make it reveal nothing.
    """
    def freshly_placed():
        env = cls(num_agents=1, reward_config=reward_preset("v2"), target_coverage=2.0, max_episode_steps=20,
                  **KW, **extra)
        env.reset(seed=5)
        env.inject_fault(0, "actuator")                   # immobile, sensing, the legacy "relay" state
        assert int(env.agent_status[0]) == int(AgentStatus.ACTUATOR_FAILED)
        far = np.array([[env.map_width - 6, env.map_height - 6]], dtype=np.int32)
        while env.gt_map[far[0, 1], far[0, 0]] == OCC:
            far[0] -= 1
        env.agent_positions[:] = far
        env._sync_overlay()
        env._derived = None
        return env, int(np.count_nonzero(env.global_map != UNKNOWN))

    blind, before = freshly_placed()
    blind.set_capability_override(0, can_sense=False)
    for _ in range(3):
        _, _, term, trunc, _ = blind.step(stay_actions(blind))
        if term or trunc:
            break
    assert int(np.count_nonzero(blind.global_map != UNKNOWN)) == before, "a robot that cannot sense revealed cells"

    seeing, before = freshly_placed()                     # the same robot with sensing left alone does reveal cells
    seeing.step(stay_actions(seeing))
    assert int(np.count_nonzero(seeing.global_map != UNKNOWN)) > before


# --------------------------------------------------------------------------------------- comm_graph / can_forward
def test_comm_graph_without_an_active_mask_is_unchanged():
    pos = np.array([[0.0, 0.0], [5.0, 0.0], [40.0, 0.0]])
    status = np.array([0, 1, 0], dtype=np.int8)
    cfg = CommConfig(enabled=True, comm_range=10.0)
    base = comm_graph(pos, status, cfg)
    explicit = comm_graph(pos, status, cfg, active_mask=status != AgentStatus.SHUTDOWN)
    np.testing.assert_array_equal(base.adjacency, explicit.adjacency)
    np.testing.assert_array_equal(base.component_id, explicit.component_id)
    assert (base.num_components, base.largest_fraction) == (explicit.num_components, explicit.largest_fraction)


def test_comm_graph_active_mask_drops_an_endpoint_without_touching_its_status():
    pos = np.array([[0.0, 0.0], [5.0, 0.0], [10.0, 0.0]])
    status = np.zeros(3, dtype=np.int8)
    cfg = CommConfig(enabled=True, comm_range=6.0)
    assert comm_graph(pos, status, cfg).num_components == 1          # 0-1-2 chain
    gated = comm_graph(pos, status, cfg, active_mask=np.array([True, False, True]))
    assert gated.num_components == 2 and gated.component_id[1] == -1
    np.testing.assert_array_equal(gated.relay_ids, [])               # relay_ids still names the fault state
    with pytest.raises(ValueError, match="active_mask must have shape"):
        comm_graph(pos, status, cfg, active_mask=np.array([True, False]))


def test_can_forward_separates_relaying_from_being_an_endpoint():
    endpoint_only = FaultCapabilities(radio_endpoint_enabled=True, forward_enabled=False)
    assert can_forward(0, FaultCapabilities()) is True
    assert can_forward(0, endpoint_only) is False                     # may still send/receive its own messages
    assert endpoint_only.radio_endpoint_enabled is True
    assert can_forward(0, FaultCapabilities(radio_endpoint_enabled=False)) is False   # no radio, no relaying
    assert can_forward(1, {1: endpoint_only}) is False and can_forward(0, {1: endpoint_only}) is True
    status = np.array([AgentStatus.ACTIVE, AgentStatus.ACTUATOR_FAILED, AgentStatus.SHUTDOWN], dtype=np.int8)
    assert [can_forward(i, status) for i in range(3)] == [True, True, False]
    table = np.array([[True] * 5, [True, True, True, True, False]])
    assert [can_forward(i, table) for i in range(2)] == [True, False]
    assert capability_of(table, 1) == FaultCapabilities(forward_enabled=False)
    np.testing.assert_array_equal(endpoint_mask(table, 2), [True, True])
    np.testing.assert_array_equal(forward_mask(table, 2), [True, False])


def test_transport_middle_node_forward_gate_blocks_transit_only():
    """The chain fixture of tests/test_comm_transport.py, driven through can_forward instead of a literal flag."""
    config = TransportConfig(rate_bps=800, ack_timeout=100)
    caps = {1: FaultCapabilities(forward_enabled=False)}
    transport = CommTransport(CHAIN, config)
    transport.forwarding_enabled = forward_mask(caps, 3)
    transport.enqueue(Message(MessageKind.MAP_DELTA, 0, 0, 2, 0, 0.0, [[1, 2, -1]]))   # end to end, needs node 1
    transport.enqueue(Message(MessageKind.MAP_DELTA, 0, 0, 1, 1, 0.0, [[3, 4, 1]]))    # node 1 is the destination
    transport.enqueue(Message(MessageKind.MAP_DELTA, 1, 1, 2, 2, 0.0, [[5, 6, 1]]))    # node 1 sends its own
    transport.advance(40)
    delivered = transport.apply_delivered()
    assert sorted((m.origin, m.receiver) for m in delivered) == [(0, 1), (1, 2)]
    assert transport.metrics()["drop_reasons"]["forwarding_disabled"] == 1
    assert transport.metrics()["undelivered_backlog"] == 1


# ------------------------------------------------------------------------------------- ComponentMapEnv delivery mode
def scene(positions, comm_range, **kw):
    """ComponentMapEnv after reset with the robots moved to ``positions`` and their beliefs rebuilt from there."""
    env = ComponentMapEnv(num_agents=len(positions), reward_config=reward_preset("v2"), target_coverage=2.0,
                          comm_config=CommConfig(enabled=True, comm_range=comm_range), **KW, **kw)
    env.reset(seed=0)
    env.agent_positions[:] = np.asarray(positions, dtype=np.int32)
    env.global_map.fill(UNKNOWN)
    env._belief_ready = False
    env._derived = None
    return env


def settle(env, rounds=4):
    """Let the exchange run a few micro-steps' worth of rounds and return the last info."""
    info = None
    for _ in range(rounds):
        env._derived = None
        info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    return info


def test_delivery_mode_is_validated_and_instant_is_the_default():
    env = ComponentMapEnv(num_agents=2, reward_config=reward_preset("v2"), **KW)
    assert env.delivery_mode == "instant" and env.transport_metrics() == {}
    with pytest.raises(ValueError, match="delivery_mode must be one of"):
        ComponentMapEnv(num_agents=2, reward_config=reward_preset("v2"), delivery_mode="flood", **KW)
    with pytest.raises(ValueError, match="transport_config needs"):
        ComponentMapEnv(num_agents=2, reward_config=reward_preset("v2"), transport_config=TransportConfig(), **KW)


def test_explicit_instant_mode_is_step_for_step_the_default():
    """The opt-in parameter must not change anything when it names the behaviour that was already there."""
    args = dict(num_agents=6, reward_config=reward_preset("v2"), map_tiles=(2, 2), max_episode_steps=15,
                comm_config=CommConfig(enabled=True, comm_range=8.0), **KW)
    default = ComponentMapEnv(**args)
    explicit = ComponentMapEnv(delivery_mode="instant", **args)
    od, idd = default.reset(seed=4)
    oe, ie = explicit.reset(seed=4)
    np.testing.assert_array_equal(od, oe)
    rng = np.random.default_rng(9)
    for _ in range(12):
        acts = goal_actions(default, idd, rng)
        od, rd, td, ud, idd = default.step(acts)
        oe, re, te, ue, ie = explicit.step(acts)
        np.testing.assert_array_equal(od, oe)
        np.testing.assert_array_equal(default.beliefs, explicit.beliefs)
        np.testing.assert_allclose(rd, re, atol=0)
        assert (td, ud) == (te, ue)
        assert idd["coverage"] == ie["coverage"] and idd["num_components"] == ie["num_components"]
        assert idd["coverage_largest"] == ie["coverage_largest"] and "delivery_mode" not in idd
        if td or ud:
            break


def test_transport_mode_delivers_through_a_relay_and_the_forward_gate_stops_it():
    """0 -- 1 -- 2 with 0 and 2 out of range of each other: robot 1 is the only path between them.

    Both arms are the same episode in every other respect -- same map, same spawn, same positions, same statuses --
    so the difference in what robot 2 ends up holding is attributable to ``forward_enabled`` and nothing else.
    """
    positions = [(3, 3), (8, 3), (13, 3)]
    results = {}
    for forwarding in (True, False):
        env = scene(positions, comm_range=6.0, delivery_mode="transport")
        env.set_capability_override(1, forward_enabled=forwarding)
        info = settle(env)
        assert info["num_components"] == 1                     # ground-truth connectivity is the same in both arms
        assert info["delivery_mode"] == "transport"
        own0 = {(x, y) for x, y, _ in env._own_log[0]}
        own2 = {(x, y) for x, y, _ in env._own_log[2]}
        results[forwarding] = {
            "at_1": sum(1 for x, y in own0 if env.beliefs[1][y, x] != UNKNOWN),
            "at_2": sum(1 for x, y in own0 - own2 if env.beliefs[2][y, x] != UNKNOWN),
            "drops": info["transport"]["drop_reasons"].get("forwarding_disabled", 0),
            "delivered": info["transport"]["bytes_delivered_unique"],
        }
    assert results[True]["at_2"] > results[False]["at_2"]       # the relay is what carried robot 0's cells to robot 2
    assert results[False]["drops"] > 0 and results[True]["drops"] == 0
    assert results[False]["at_1"] == results[True]["at_1"] > 0  # the direct neighbour is unaffected either way
    assert results[True]["delivered"] > results[False]["delivered"]


def test_transport_mode_does_not_merge_what_was_never_sent():
    """Out of range, nothing travels: the two beliefs stay apart although the instant mode would also keep them apart,
    and in range the transport closes the gap the instant merge closes in one go."""
    apart = scene([(3, 3), (40, 20)], comm_range=6.0, delivery_mode="transport")
    info = settle(apart)
    assert info["num_components"] == 2
    assert apart.beliefs[0][20, 40] == UNKNOWN and apart.beliefs[1][3, 3] == UNKNOWN
    together = scene([(3, 3), (6, 3)], comm_range=6.0, delivery_mode="transport")
    settle(together)
    np.testing.assert_array_equal(together.beliefs[0] != UNKNOWN, together.beliefs[1] != UNKNOWN)


def test_transport_mode_runs_a_whole_episode_and_reports_its_metrics():
    env = ComponentMapEnv(num_agents=4, reward_config=reward_preset("v2"), map_tiles=(2, 2), max_episode_steps=8,
                          comm_config=CommConfig(enabled=True, comm_range=10.0), delivery_mode="transport", **KW)
    obs, info = env.reset(seed=2)
    rng = np.random.default_rng(0)
    for _ in range(8):
        obs, rewards, term, trunc, info = env.step(goal_actions(env, info, rng))
        assert np.isfinite(rewards).all()
        if term or trunc:
            break
    assert info["transport"]["bytes_delivered_unique"] > 0
    assert info["coverage"] >= info["coverage_largest"] > 0      # the union holds at least what a component holds


def test_can_export_storage_false_stops_handing_over_but_not_receiving():
    """The storage capability is one-directional: a robot that may not export still takes what it is given."""
    held = {}
    for exporting in (True, False):
        env = scene([(3, 3), (6, 3)], comm_range=6.0, delivery_mode="transport")
        env.set_capability_override(0, can_export_storage=exporting)
        settle(env)
        own0 = {(x, y) for x, y, _ in env._own_log[0]}
        own1 = {(x, y) for x, y, _ in env._own_log[1]}
        held[exporting] = {
            "zero_cells_at_one": sum(1 for x, y in own0 - own1 if env.beliefs[1][y, x] != UNKNOWN),
            "one_cells_at_zero": sum(1 for x, y in own1 - own0 if env.beliefs[0][y, x] != UNKNOWN),
        }
    assert held[True]["zero_cells_at_one"] > 0
    assert held[False]["zero_cells_at_one"] == 0, "a robot that may not export handed its cells over anyway"
    assert held[False]["one_cells_at_zero"] == held[True]["one_cells_at_zero"] > 0   # receiving is untouched


def test_transport_config_reaches_the_transport():
    """``transport_config`` is not decoration: a total-loss link must deliver nothing and say why."""
    env = scene([(3, 3), (6, 3)], comm_range=6.0, delivery_mode="transport",
                transport_config=TransportConfig(loss_probability=1.0, ack_timeout=0.25, max_retries=1))
    info = settle(env, rounds=3)
    assert info["transport"]["bytes_delivered_unique"] == 0
    assert info["transport"]["drop_reasons"].get("loss", 0) > 0
    own0 = {(x, y) for x, y, _ in env._own_log[0]}
    own1 = {(x, y) for x, y, _ in env._own_log[1]}
    assert all(env.beliefs[1][y, x] == UNKNOWN for x, y in own0 - own1), "cells arrived over a link that loses all"


# --------------------------------------------------------------------------------------- the paired-contrast harness
def test_radio_relay_contrast_varies_only_the_radio():
    """scripts/radio_relay_contrast.py: one snapshot, two arms, a measurable difference from forwarding alone."""
    spec = importlib.util.spec_from_file_location(
        "radio_relay_contrast", Path(__file__).resolve().parents[1] / "scripts" / "radio_relay_contrast.py")
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)

    snapshot = harness.take_snapshot(harness.DEFAULT_LINE, 6.0, 0, harness.DEFAULT_TARGET, 0)
    result = harness.contrast(snapshot, rounds=3, export_storage=True)
    on, off, delta = result["forwarding_on"], result["forwarding_off"], result["delta"]

    assert result["own_cells_identical"], "the two arms did not start from the same stored payload"
    assert on["can_export_storage"] == off["can_export_storage"]
    target = harness.DEFAULT_TARGET
    # everything but the radio is held: the target itself receives the same either way (it is still an endpoint)
    assert (on["final"]["received_cells_per_robot"][target]
            == off["final"]["received_cells_per_robot"][target] > 0)
    # and the robots on the far side of it do not, because nothing is carried through
    assert delta["received_cells"] > 0 and delta["bytes_delivered_unique"] > 0
    assert off["final"]["drops_forwarding_disabled"] > 0 and on["final"]["drops_forwarding_disabled"] == 0
    assert delta["t_union95_on"] is not None and delta["t_union95_off"] is None


# ------------------------------------------------------------------------------------------ W2 trained-policy guard
CKPT_DIR = Path(__file__).resolve().parents[1] / "model/20261001_173347_246x146_64agents_large64_meshlos_seed7_2000upd"
W2_SEED = 20000
W2_INITIAL_COVERAGE = 0.12954983922829583
W2_FINAL_COVERAGE = {"best": 0.559935691318328, "last": 0.544887459807074}
W2_DECISIONS = 6                       # x max_travel_per_decision == 5 -> the 30 micro-steps of the hand-over


@pytest.mark.skipif(not (CKPT_DIR / "best_masked_ippo_frontier.pth").exists(),
                    reason="the 64-robot mesh/LOS30 checkpoint is not in this tree")
@pytest.mark.skipif(os.environ.get("MASLAM_SKIP_SLOW") == "1", reason="MASLAM_SKIP_SLOW=1")
@pytest.mark.parametrize("kind", ["best", "last"])
def test_trained_checkpoint_still_runs_unchanged_in_the_default_delivery_mode(kind):
    """The checkpoint, trained before any of this code existed, must keep running unchanged in ``ComponentMapEnv``.

    These are the hand-over's own W2 figures, reproduced exactly: seed 20000 under the checkpoint's own mesh/LOS30
    preset, 64 robots, 6 decisions (30 micro-steps), coverage 0.12954983922829583 -> 0.559935691318328 (best) /
    0.544887459807074 (last), every robot selecting a real goal cell at every decision. They are a golden value whose job is
    to fail the moment the default path (``delivery_mode="instant"``, no capability override) stops being what it was.
    """
    torch = pytest.importorskip("torch")
    from episode_runtime import build_trained_model, load_checkpoint, make_env_from_cfg, select_actions
    from train import PPOConfig

    device = torch.device("cpu")
    raw, _, base_cfg = load_checkpoint(CKPT_DIR / f"{kind}_masked_ippo_frontier.pth", device)
    cfg = PPOConfig(**{**vars(base_cfg), "env_variant": "component", "seed": W2_SEED})
    env = make_env_from_cfg(cfg)
    assert isinstance(env, ComponentMapEnv) and env.delivery_mode == "instant"
    assert env.num_agents == 64 and env.comm_config.enabled and env.comm_config.require_los
    model = build_trained_model(env, cfg, raw, device)

    obs, info = env.reset(seed=W2_SEED)
    assert float(info["coverage"]) == W2_INITIAL_COVERAGE
    rng = np.random.default_rng(W2_SEED)
    idle = (env.local_window // 2) * env.local_window + env.local_window // 2
    series = [float(info["coverage"])]
    for _ in range(W2_DECISIONS):
        actions = np.asarray(select_actions("trained", env, obs, info, rng, model, device, stochastic=False)).reshape(-1)
        assert int(np.count_nonzero(actions == idle)) == 0, "a robot degenerated to IDLE"
        obs, _, term, trunc, info = env.step(actions)
        series.append(float(info["coverage"]))
        assert not (term or trunc)
    assert all(b > a for a, b in zip(series, series[1:])), f"coverage did not rise monotonically: {series}"
    assert series[-1] == W2_FINAL_COVERAGE[kind]
