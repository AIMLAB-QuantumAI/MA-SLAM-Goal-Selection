"""sim2d_gen2.env.Gen2Env and scripts/gen2/eval_suite.py: clock decoupling, link components, travel, determinism,
legacy-equivalent smoke, baselines, harness dry-run / held-out lock / row keys. CPU only, small maps."""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d.coordination import CoordinatedEnv, CoordinationConfig
from sim2d_gen2.baselines import KINDS, FrontierBaseline
from sim2d_gen2.env import Gen2Env, components_from_adjacency
from sim2d_gen2.link_profiles import get_profile, randomize

ROOT = Path(__file__).resolve().parents[2]
SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)
RULES_OFF = CoordinationConfig(goal_yield=False, passage_priority=False)
RULES_AB = CoordinationConfig(goal_yield=True, passage_priority=True, yield_radius=5.0)


def to_xy(env, flat):
    w = env.action_width
    return [(int(v) % w, int(v) // w) for v in flat]


def stay(env):
    h = env.local_window // 2
    return [(h, h)] * env.num_agents


def legacy_with_range(range_m):
    # [F1, X3b-04] the range is the hard_range_m field; provenance only mirrors it
    p = get_profile("legacy_equivalent")
    return replace(p, hard_range_m=float(range_m), provenance={**p.provenance, "legacy_range_m": float(range_m)})


# ------------------------------------------------------------------------------------------------ clock (E1, U1)
def test_clock_is_decoupled_from_share_calls():
    """Rules on call _share once more per micro-step (_groups_now). Gen2Env: more _share calls, the same clock.

    In the original ComponentMapEnv transport mode every _share advanced the transport clock by one tick
    (component_maps.py:265), so the same decision gave the rules-on environment more link time (audit E1). The second
    half of this test shows that on the unchanged original classes: same seed, same actions, both on the pointer loop,
    and the original clock after one decision differs between rules on and off.
    """
    n, seed = 3, 5
    ref = Gen2Env(num_agents=n, link_profile="wifi24_office", coordination=RULES_OFF, **SMALL)
    ref.reset(seed=seed)
    actions = to_xy(ref, FrontierBaseline("r0_nearest").act(ref))
    records, clocks = {}, {}
    for name, coord in (("off", RULES_OFF), ("ab", RULES_AB)):
        env = Gen2Env(num_agents=n, link_profile="wifi24_office", coordination=coord, **SMALL)
        env.reset(seed=seed)
        _, _, _, _, info = env.step(actions)
        records[name] = info["gen2"]
        clocks[name] = env.transport_clock_s
    assert records["ab"]["share_calls"] > records["off"]["share_calls"]
    m = ref.max_travel_per_decision
    for name in records:
        assert records[name]["micro_steps"] == m
        assert records[name]["clock_s"] == pytest.approx(m * ref.micro_step_s)
    assert clocks["off"] == clocks["ab"]
    print("gen2 share calls off/ab:", records["off"]["share_calls"], records["ab"]["share_calls"], "clock", clocks)

    original = {}
    for name, coord in (("off", RULES_OFF), ("ab", RULES_AB)):
        env = CoordinatedEnv(num_agents=n, delivery_mode="transport", coordination=coord,
                             comm_config=_comm.CommConfig(enabled=True, comm_range=50.0), **SMALL)
        env.reset(seed=seed)
        env.step(actions)
        original[name] = env._transport_clock
    print("original transport clock off/ab:", original)
    assert original["off"] != original["ab"]


def test_share_is_idempotent_at_one_time():
    env = Gen2Env(num_agents=3, link_profile="cluttered_degraded", **SMALL)
    env.reset(seed=11)
    env.step(to_xy(env, FrontierBaseline("r0_nearest").act(env)))
    pos, status = env.agent_positions.copy(), np.asarray(env._status_array())
    beliefs = env.beliefs.copy()
    shadow = env._gen2_link._shadow.copy()
    rng_state = env._gen2_link._rng.bit_generator.state
    metrics = json.dumps(env._transport.metrics(), sort_keys=True, default=float)
    a, live_a = env._share(pos, status)
    b, live_b = env._share(pos, status)
    assert np.array_equal(a.component_id, b.component_id) and np.array_equal(a.adjacency, b.adjacency)
    assert [g.tolist() for g in live_a] == [g.tolist() for g in live_b]
    assert np.array_equal(env.beliefs, beliefs)
    assert np.array_equal(env._gen2_link._shadow, shadow)
    assert env._gen2_link._rng.bit_generator.state == rng_state
    assert json.dumps(env._transport.metrics(), sort_keys=True, default=float) == metrics
    env._derived = None
    env._ensure_derived()              # a getter-triggered recompute does not move the clock either
    assert env.transport_clock_s == pytest.approx(env.max_travel_per_decision * env.micro_step_s)


# ------------------------------------------------------------------------------------------------ link components
@pytest.mark.parametrize("range_m,connected", [(0.2, False), (100.0, True)])
def test_link_components_and_map_delivery(range_m, connected):
    """Two robots spawned next to each other. A 0.2 m link range (< one 0.4 m cell) cuts them, 100 m joins them."""
    env = Gen2Env(num_agents=2, spawn_mode="clustered", link_profile=legacy_with_range(range_m), **SMALL)
    env.reset(seed=0)
    assert len(env._comm_members) == (1 if connected else 2)
    comp = components_from_adjacency(env._gen2_wire_state.adjacency, np.ones(2, bool), np.zeros(2, np.int8))
    assert (comp.component_id[0] == comp.component_id[1]) == connected
    own0 = {(x, y) for x, y, _ in env._own_log[0]}
    own1 = {(x, y) for x, y, _ in env._own_log[1]}
    only0 = sorted(own0 - own1)
    assert only0, "robot 0 must have sensed cells robot 1 did not"
    env.step(stay(env))
    vals = np.array([env.beliefs[1, y, x] for x, y in only0])
    if connected:
        assert np.all(vals != env.UNKNOWN)
        assert env.gen2_summary()["transport"]["app_bytes_delivered"] > 0
    else:
        assert np.all(vals == env.UNKNOWN)
        assert env.gen2_summary()["transport"].get("app_bytes_generated", 0) == 0


# ------------------------------------------------------------------------------------------------ travel, determinism
def _run(seed, decisions=5, profile="cluttered_degraded", coord=RULES_OFF):
    env = Gen2Env(num_agents=3, link_profile=profile, coordination=coord, **SMALL)
    env.reset(seed=seed)
    pol = FrontierBaseline("r2_distance_advantage")
    out = []
    prev = env.agent_positions.copy()
    for _ in range(decisions):
        _, _, te, tr, info = env.step(to_xy(env, pol.act(env)))
        g = info["gen2"]
        moved = np.abs(env.agent_positions - prev).sum(axis=1)
        prev = env.agent_positions.copy()
        assert g["micro_steps"] == env.max_travel_per_decision
        assert g["travel"]["distance_cells_total"] == pytest.approx(sum(g["travel"]["distance_cells"]))
        # 4-connected unit moves: the displacement sum per decision is at least the net Manhattan displacement
        assert np.all(np.array(g["travel"]["distance_cells"]) >= moved - 1e-9)
        assert np.all(np.array(g["travel"]["moves"]) <= env.max_travel_per_decision)
        out.append((round(info["coverage"], 9), g["clock_s"], g["link"], g["travel"], env.agent_positions.tolist()))
        if te or tr:
            break
    s = env.gen2_summary()
    out.append((s["transport"], s["travel"], s["overlap_ratio"]))
    return out


def test_travel_record_and_determinism():
    a = json.dumps(_run(3), sort_keys=True, default=float)
    b = json.dumps(_run(3), sort_keys=True, default=float)
    assert a == b
    c = json.dumps(_run(4), sort_keys=True, default=float)
    assert a != c
    first = _run(3)
    assert first[-1][1]["distance_cells_total"] > 0
    assert first[-1][1]["moves_total"] > 0


def test_profile_sampler_is_seeded_from_reset():
    sampler = lambda rng: randomize(get_profile("wifi24_office"), rng, 0.2)
    env = Gen2Env(num_agents=2, link_profile=sampler, **SMALL)
    env.reset(seed=7)
    p1 = env.link_profile
    env.reset(seed=7)
    assert env.link_profile == p1
    env.reset(seed=8)
    assert env.link_profile != p1


# ------------------------------------------------------------------------------------------------ legacy smoke
def test_legacy_equivalent_is_close_to_original_component_env():
    """Not an identity test. Original: CoordinatedEnv rules off with the unchanged base loop (legacy_motion=True),
    transport delivery, 50-cell disc, TransportConfig(rate 1e6 per tick). Gen2: legacy_equivalent (20 m = 50 cells,
    1e6 bit/s, no loss), pointer loop, 1 s per micro-step. Known differences: motion model (E2), clock (E1),
    ACK timeout 2 s vs 10 ticks, ETX routing. Coverage after the same number of decisions should be close."""
    seed, decisions, n = 9, 12, 4
    orig = CoordinatedEnv(num_agents=n, delivery_mode="transport",
                          coordination=CoordinationConfig(goal_yield=False, passage_priority=False, legacy_motion=True),
                          comm_config=_comm.CommConfig(enabled=True, comm_range=50.0),
                          transport_config=_comm.TransportConfig(rate_bps=1e6), **SMALL)
    gen2 = Gen2Env(num_agents=n, link_profile="legacy_equivalent", **SMALL)
    cov = {}
    for name, env in (("original", orig), ("gen2", gen2)):
        env.reset(seed=seed)
        pol = FrontierBaseline("r0_nearest")
        trace = []
        for _ in range(decisions):
            _, _, te, tr, info = env.step(to_xy(env, pol.act(env)))
            trace.append(info["coverage"])
            if te or tr:
                break
        cov[name] = trace
    print("coverage original:", [round(c, 3) for c in cov["original"]])
    print("coverage gen2    :", [round(c, 3) for c in cov["gen2"]])
    assert abs(cov["original"][-1] - cov["gen2"][-1]) < 0.15
    assert gen2._comm_members and len(gen2._comm_members) == len(orig._comm_members)


@pytest.mark.parametrize("kind", KINDS)
def test_baselines_run_in_gen2(kind):
    env = Gen2Env(num_agents=3, link_profile="wifi5_office", coordination=RULES_AB, **SMALL)
    _, info = env.reset(seed=2)
    pol = FrontierBaseline(kind)
    for _ in range(3):
        flat = pol.act(env)
        mask = np.asarray(info["action_mask"], bool)
        assert np.all(mask[np.arange(3), flat][mask.any(axis=1)])
        _, _, te, tr, info = env.step(to_xy(env, flat))
        assert info["gen2"]["information_structure"] == "I0"
        if te or tr:
            break


def test_constructor_contract():
    with pytest.raises(ValueError):
        Gen2Env(num_agents=2, coordination=CoordinationConfig(goal_yield=False, passage_priority=False,
                                                              legacy_motion=True), **SMALL)
    with pytest.raises(ValueError):
        Gen2Env(num_agents=2, transport_config=_comm.TransportConfig(), **SMALL)
    with pytest.raises(NotImplementedError):
        Gen2Env(num_agents=2, information_structure="I2", **SMALL)
    with pytest.raises(ValueError):
        Gen2Env(num_agents=2, comm_config=_comm.CommConfig(enabled=False), **SMALL)
    env = Gen2Env(num_agents=2, link_profile="sub_ghz_lowrate", protocol="unreliable", micro_step_s=0.5, **SMALL)
    _, info = env.reset(seed=1)
    assert info["gen2"]["protocol"] == "unreliable" and info["gen2"]["micro_step_s"] == 0.5
    assert env.observation_space.shape == (2, 5, 15, 15)


# ------------------------------------------------------------------------------------------------ harness
def _harness():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gen2_eval_suite", ROOT / "scripts" / "gen2" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_harness_dry_run(capsys):
    h = _harness()
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r0_nearest,r3_voronoi", "--rules", "off,ab",
                                       "--link-profile", "wifi24_office,legacy_equivalent", "--seeds", "20000-20002",
                                       "--max-maps", "2", "--dry-run"])
    assert h.run(args) == []
    plan = json.loads(capsys.readouterr().out)
    assert plan["num_conditions"] == 8 and plan["episodes"] == 8 * 2 * 3
    assert plan["unlock"] is None and plan["maps"]["count"] == 2


def test_harness_heldout_lock(tmp_path):
    h = _harness()
    base = ["--policy", "r0_nearest", "--seeds", "1", "--max-maps", "1", "--dry-run"]
    for split in ("test_id", "test_family", "test_external"):
        with pytest.raises(RuntimeError, match="BLOCKED"):
            h.run(h.make_parser().parse_args(["--split", split] + base))
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"status": "DRAFT", "protocol_sha256": "0" * 64}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="FROZEN"):
        h.run(h.make_parser().parse_args(["--split", "test_id", "--unlock-record", str(bad)] + base))
    proto = tmp_path / "protocol.json"
    proto.write_text("{}", encoding="utf-8")
    wrong = tmp_path / "wrong.json"
    wrong.write_text(json.dumps({"status": "FROZEN", "protocol_sha256": "1" * 64, "protocol_path": "protocol.json"}),
                     encoding="utf-8")
    with pytest.raises(RuntimeError, match="protocol_path"):
        h.run(h.make_parser().parse_args(["--split", "test_id", "--unlock-record", str(wrong)] + base))
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"status": "FROZEN", "protocol_sha256": h.sha256_file(proto),
                                "protocol_path": "protocol.json", "allowed_splits": ["test_id"]}), encoding="utf-8")
    assert h.run(h.make_parser().parse_args(["--split", "test_id", "--unlock-record", str(good)] + base)) == []
    with pytest.raises(RuntimeError, match="does not allow"):
        h.run(h.make_parser().parse_args(["--split", "test_family", "--unlock-record", str(good)] + base))


def test_harness_row_keys(tmp_path):
    h = _harness()
    out = tmp_path / "rows.jsonl"
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--rules", "ab",
                                       "--link-profile", "wifi24_office", "--seeds", "20000", "--max-maps", "1",
                                       "--agents", "4", "--horizon", "3", "--out", str(out)])
    rows = h.run(args)
    lines = out.read_text(encoding="utf-8").splitlines()
    assert len(rows) == len(lines) == 1
    row = json.loads(lines[0])
    assert set(h.ROW_KEYS) <= set(row)
    assert row["steps"] == 3 and row["censored"] is True and row["d95"] == 3
    assert row["role"]["split"] == "val_v2" and row["information_structure"] == "I0"
    g = row["gen2"]
    for key in ("clock_s", "share_calls_total", "travel", "transport", "link_profile", "protocol", "overlap_ratio"):
        assert key in g
    assert g["clock_s"] == pytest.approx(3 * row["env"]["max_travel_per_decision"] * g["micro_step_s"])
    with pytest.raises(FileExistsError):
        h.run(args)
