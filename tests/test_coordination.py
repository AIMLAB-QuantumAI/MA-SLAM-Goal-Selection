"""sim2d.coordination.CoordinatedEnv: goal yielding (rule A) and passage priority (rule B), decided by the robots that
know each other, and the relay an ACTUATOR_FAILED robot gives to that knowledge.

Scenes are carved into the ground truth after reset (walls everywhere, then rooms and corridors), so the geometry is
exact. ``_execute_grid`` is called directly with A* paths to fixed goals: one call is one decision of up to five
micro-steps, as inside ``step``.
"""
import numpy as np
import pytest

from env import MultiAgentExplorationEnv
from sim2d import fields as _fields
from sim2d import kernels as _kernels
from sim2d.comm import CommConfig
from sim2d.component_maps import ComponentMapEnv
from sim2d.coordination import CoordinatedEnv, CoordinationConfig
from sim2d.presets import apply_overrides, fault_preset, reward_preset

FREE, OCC, UNKNOWN = 1, -1, 0
KW = dict(obs_mode="local", local_window=33, neighbor_obs="knn", knn_k=8, aux_obs=True)
OFF = CoordinationConfig(goal_yield=False, passage_priority=False)


def scene(positions, comm_range, carve, coordination, known="all"):
    """CoordinatedEnv after reset, with the ground truth carved by ``carve(gt)`` and the robots at ``positions``.
    ``known="all"`` gives every robot the whole map; a callable ``known(x, y) -> bool`` gives the cells it returns."""
    env = CoordinatedEnv(num_agents=len(positions), reward_config=reward_preset("v2"), target_coverage=2.0,
                         comm_config=CommConfig(enabled=True, comm_range=comm_range), coordination=coordination, **KW)
    env.reset(seed=0)
    env.gt_map[:] = OCC
    carve(env.gt_map)
    env.agent_positions[:] = np.asarray(positions, dtype=np.int32)
    env._belief_ready = False
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    truth = np.where(env.gt_map == OCC, OCC, FREE).astype(np.int8)
    if known == "all":
        env.beliefs[:] = truth
    else:
        ys, xs = np.mgrid[0:truth.shape[0], 0:truth.shape[1]]
        sel = np.vectorize(known)(xs, ys)
        env.beliefs[:, sel] = truth[sel]
    env._rebuild_alive_union(env._status_array())
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    return env


def decide(env, goals):
    """One decision with A* paths from the current cells to ``goals`` (None = no plan), as ``step`` would plan them."""
    n = env.num_agents
    paths, lens = [], np.zeros(n, dtype=np.int32)
    for i in range(n):
        if goals[i] is None or tuple(env.agent_positions[i]) == tuple(goals[i]):
            paths.append(np.zeros((0, 2), dtype=np.int32))
            continue
        found, length = _fields.batch_astar(env.agent_positions[i:i + 1], np.array([goals[i]], dtype=np.int32), env._planning_of(i))
        paths.append(found[0, :length[0]])
        lens[i] = length[0]
    arr = np.full((n, max(1, int(lens.max())), 2), -1, dtype=np.int32)
    for i, p in enumerate(paths):
        arr[i, :len(p)] = p
    rewards = np.zeros(n, dtype=np.float32)
    return env._execute_grid(arr, lens, rewards)


# ---------------------------------------------------------------- motion
@pytest.mark.parametrize("faults", [None, {"shutdown_rate": 0.02, "actuator_rate": 0.02, "max_failed_fraction": 0.5}])
def test_legacy_motion_with_the_rules_off_is_the_component_map_env(faults):
    cfg = None if faults is None else apply_overrides(fault_preset("shutdown_light"), faults)
    args = dict(num_agents=8, reward_config=reward_preset("v2"), comm_config=CommConfig(enabled=True, comm_range=12.0),
                fault_config=cfg, **KW)
    a = ComponentMapEnv(**args)
    b = CoordinatedEnv(coordination=CoordinationConfig(goal_yield=False, passage_priority=False, legacy_motion=True), **args)
    oa, ia = a.reset(seed=4)
    ob, ib = b.reset(seed=4)
    rng = np.random.default_rng(2)
    for _ in range(30):
        np.testing.assert_array_equal(ia["action_mask"], ib["action_mask"])
        acts = []
        for row in ia["action_mask"]:
            k = int(rng.choice(np.flatnonzero(row)))
            acts.append((k % a.action_width, k // a.action_width))
        oa, ra, ta, ua, ia = a.step(acts)
        ob, rb, tb, ub, ib = b.step(acts)
        np.testing.assert_array_equal(a.agent_positions, b.agent_positions)
        np.testing.assert_array_equal(oa, ob)
        if ta or ua:
            break


def test_a_blocked_robot_moves_on_one_cell_at_a_time(monkeypatch):
    """The base loop lets a robot that was blocked jump two cells along its path afterwards; this class does not."""
    jumps = []
    original = _kernels.resolve_moves

    def spy(cur, prop, *args, **kw):
        jumps.append(int(np.abs(prop - cur).sum(axis=1).max()))
        return original(cur, prop, *args, **kw)

    monkeypatch.setattr("sim2d.coordination._kernels.resolve_moves", spy)
    env = CoordinatedEnv(num_agents=8, reward_config=reward_preset("v2"), comm_config=CommConfig(enabled=True, comm_range=12.0),
                         coordination=OFF, **KW)
    obs, info = env.reset(seed=4)
    rng = np.random.default_rng(2)
    for _ in range(25):
        acts = []
        for row in info["action_mask"]:
            k = int(rng.choice(np.flatnonzero(row)))
            acts.append((k % env.action_width, k // env.action_width))
        obs, r, t, u, info = env.step(acts)
        if t or u:
            break
    assert jumps and max(jumps) <= 1


# ---------------------------------------------------------------- rule A
ROOM = dict(x0=10, x1=40, y0=8, y1=20)


def carve_room(gt):
    gt[ROOM["y0"]:ROOM["y1"], ROOM["x0"]:ROOM["x1"]] = FREE


def left_part(x, y):
    return x <= 26


def test_the_robot_farther_from_a_shared_goal_yields_and_picks_one_away_from_it():
    g = (26, 14)                                       # on the edge of the known part: a frontier
    env = scene([(12, 14), (22, 14)], comm_range=12.0, carve=carve_room, known=left_part,
                coordination=CoordinationConfig(passage_priority=False))
    decide(env, [g, g])
    s = env.coord_stats
    assert s["yields"] == 1 and s["reselects"] == 1 and s["relay_yields"] == 0
    assert env._plans[1] is None or env._goal(1) == g                  # 1 was closer: it kept the goal (maybe arrived)
    new = env._goal(0) if env._plans[0] is not None else tuple(env.agent_positions[0])
    assert np.hypot(new[0] - g[0], new[1] - g[1]) > env.coord.yield_radius


def test_robots_that_do_not_know_each_other_do_not_yield():
    g = (26, 14)
    env = scene([(12, 14), (22, 14)], comm_range=4.0, carve=carve_room, known=left_part,
                coordination=CoordinationConfig(passage_priority=False))
    decide(env, [g, g])
    assert env.coord_stats["yields"] == 0


@pytest.mark.parametrize("kind, yields", [("actuator", 1), ("shutdown", 0)])
def test_an_actuator_failed_robot_between_them_relays_the_goals(kind, yields):
    # 0 and 2 are 8 apart (range 5); the failed robot 1 stands between them, off their row
    g = (26, 14)
    env = scene([(15, 14), (19, 13), (23, 14)], comm_range=5.0, carve=carve_room, known=left_part,
                coordination=CoordinationConfig(passage_priority=False))
    env.inject_fault(1, kind)
    env._derived = None
    decide(env, [g, None, g])
    assert env.coord_stats["yields"] == yields
    assert env.coord_stats["relay_yields"] == yields                  # the yield needed the failed robot


# ---------------------------------------------------------------- rule B
Y = 14
WEST = (10, 13)          # room west: x 10..12, y 12..16
EAST = (28, 13)          # room east: x 28..30
NICHE = (20, Y - 1)      # one free cell above the corridor middle


def carve_corridor(gt):
    gt[12:17, 10:13] = FREE
    gt[12:17, 28:31] = FREE
    gt[Y, 13:28] = FREE                               # 1-wide corridor of 15 cells
    gt[NICHE[1], NICHE[0]] = FREE


def run_until(env, goals, decisions):
    """Decisions until every robot has reached its goal once. A robot that got there has no goal afterwards (the
    policy would choose a new one), so it no longer competes for its old goal cell."""
    goals = list(goals)
    reached = [g is None for g in goals]
    for k in range(decisions):
        decide(env, goals)
        for i, g in enumerate(goals):
            if g is not None and tuple(env.agent_positions[i]) == tuple(g):
                reached[i], goals[i] = True, None
        if all(reached):
            return k + 1
    return None


def test_head_on_in_a_corridor_the_lower_robot_gives_way_and_both_get_through():
    a_goal, b_goal = (11, 14), (29, 14)
    env = scene([(25, Y), (12, Y)], comm_range=50.0, carve=carve_corridor, coordination=CoordinationConfig(goal_yield=False))
    done = run_until(env, [a_goal, b_goal], 12)
    assert done is not None, f"stuck at {env.agent_positions.tolist()}, stats {env.coord_stats}"
    assert env.coord_stats["unknown_contacts"] == 0                   # no clash left to the physics
    assert env.coord_stats["waits"] + env.coord_stats["pushes"] > 0


def test_without_the_rules_the_same_head_on_ends_in_rejected_moves():
    a_goal, b_goal = (11, 14), (29, 14)
    env = scene([(25, Y), (12, Y)], comm_range=50.0, carve=carve_corridor, coordination=OFF)
    done = run_until(env, [a_goal, b_goal], 12)
    assert done is None and env.coord_stats["unknown_contacts"] > 0


def niche_run(kind):
    # range 5.5: robot 0 (east) and robot 2 (west room) are 12 apart; the failed robot 1 in a niche of the corridor is
    # within range of both before they are within range of each other (or within lidar radius 5)
    env = scene([(24, Y), (17, Y - 1), (12, Y)], comm_range=5.5, carve=carve_niche, coordination=CoordinationConfig(goal_yield=False))
    env.inject_fault(1, kind)
    env._derived = None
    done = run_until(env, [(11, Y), None, (29, Y)], 14)
    return done, env


def carve_niche(gt):
    carve_corridor(gt)
    gt[Y - 1, 17] = FREE


def test_a_failed_robot_in_the_niche_makes_the_lower_robot_give_way_earlier():
    done_r, relay = niche_run("actuator")
    done_s, alone = niche_run("shutdown")
    assert done_r is not None and done_s is not None
    r, a = relay.coord_stats, alone.coord_stats
    assert r["relay_waits"] + r["relay_retreats"] > 0                 # it gave way to a robot it knew only via the relay
    assert r["unknown_contacts"] == 0 and a["unknown_contacts"] == 0
    # it learnt of the other robot earlier, so it had gone less far into the corridor and had less to undo
    assert r["retreats"] + r["backoffs"] < a["retreats"] + a["backoffs"], (r, a)


def test_a_lower_robot_waits_outside_a_corridor_a_higher_one_is_coming_through():
    env = scene([(22, Y), (11, Y)], comm_range=50.0, carve=carve_corridor, coordination=CoordinationConfig(goal_yield=False))
    decide(env, [(11, 13), (29, Y)])                                  # 0 is nearer its goal: higher
    assert env.agent_positions[1][0] <= 12, "the lower robot entered the corridor"
    assert env.coord_stats["waits"] > 0 and env.coord_stats["backoffs"] == 0


def test_rejects_legacy_motion_with_a_rule_on():
    with pytest.raises(ValueError):
        CoordinationConfig(goal_yield=True, legacy_motion=True)


def test_a_ring_of_robots_each_wanting_the_next_cell_does_not_recurse_forever():
    # four robots on a 2x2 block, each wanting the cell of the next one clockwise (a push cycle)
    def block(gt):
        gt[8:14, 8:14] = FREE
    env = scene([(10, 10), (11, 10), (11, 11), (10, 11)], comm_range=50.0, carve=block, coordination=CoordinationConfig(goal_yield=False))
    decide(env, [(12, 10), (11, 12), (9, 11), (10, 9)])
    pos = [tuple(p) for p in env.agent_positions]
    assert len(set(pos)) == 4 and env.coord_stats["unknown_contacts"] == 0


def test_a_robot_following_another_down_a_corridor_is_not_counted_as_a_push():
    env = scene([(19, Y), (17, Y)], comm_range=50.0, carve=carve_corridor, coordination=CoordinationConfig(goal_yield=False))
    decide(env, [(27, Y), (26, Y)])
    assert env.coord_stats["pushes"] == 0 and env.coord_stats["backoffs"] == 0


# ---------------------------------------------------------------- threshold extensions and the tie-break control
def test_a_safety_distance_keeps_a_follower_from_closing_in():
    """Robot 0 (shorter path: higher) and robot 1 right behind it go east. With safety_distance=1 the follower never
    ends a micro-step next to the leader; with 0 it does."""
    def gaps(d):
        env = scene([(14, Y), (13, Y)], comm_range=50.0, carve=carve_corridor,
                    coordination=CoordinationConfig(goal_yield=False, safety_distance=d))
        seen = []
        env.frame_hook = lambda e, micro: seen.append(int(np.abs(e.agent_positions[0] - e.agent_positions[1]).max()))
        decide(env, [(24, Y), (27, Y)])
        return seen, env.coord_stats
    close, _ = gaps(0)
    spaced, stats = gaps(1)
    assert min(close) == 1
    assert min(spaced) >= 2 and stats["spacings"] > 0 and stats["unknown_contacts"] == 0


def test_the_tie_break_control_frees_a_diagonal_pair_but_not_a_head_on_swap():
    def room(gt):
        gt[8:14, 8:14] = FREE
    # diagonal neighbours both stepping into (11, 10): rules off -> both refused every micro-step; tie-break -> 0 goes
    for cfg, moved in ((OFF, False), (CoordinationConfig(goal_yield=False, passage_priority=False, tiebreak_only=True), True)):
        env = scene([(10, 10), (11, 11)], comm_range=50.0, carve=room, coordination=cfg)
        decide(env, [(12, 10), (11, 9)])
        assert (tuple(env.agent_positions[0]) != (10, 10)) is moved
    # head-on in a corridor: a swap has no contested cell, the tie-break cannot help
    env = scene([(20, Y), (21, Y)], comm_range=50.0, carve=carve_corridor,
                coordination=CoordinationConfig(goal_yield=False, passage_priority=False, tiebreak_only=True))
    decide(env, [(26, Y), (14, Y)])                                  # 0 goes east into 1, 1 goes west into 0
    assert [tuple(p) for p in env.agent_positions] == [(20, Y), (21, Y)]


@pytest.mark.parametrize("radius, yields", [(5.0, 0), (10.0, 1)])
def test_a_wider_yield_radius_separates_goals_that_are_merely_close(radius, yields):
    # goals 8 cells apart: their lidar footprints (radius 5) overlap, the default radius does not call it a conflict
    env = scene([(12, 14), (22, 14)], comm_range=12.0, carve=carve_room, known=left_part,
                coordination=CoordinationConfig(passage_priority=False, yield_radius=radius))
    decide(env, [(26, 10), (26, 18)])
    assert env.coord_stats["yields"] == yields


def test_rejects_a_tie_break_with_a_rule_on():
    with pytest.raises(ValueError):
        CoordinationConfig(goal_yield=False, passage_priority=True, tiebreak_only=True)


# ---------------------------------------------------------------- goal oracle (reference condition)
ORACLE = CoordinationConfig(passage_priority=False, goal_oracle=True)
G = (26, 14)             # on the edge of the known part: a frontier


def rule_a_stage(env, goals):
    """Plans to ``goals`` and one pass of rule A on the state as it is: nobody moves, nothing is sensed. Returns what
    ``reselect_fn`` was given: ``(obs, mask, aux)`` per call."""
    seen = []

    def spy(obs, mask, aux):
        seen.append((obs.copy(), mask.copy(), aux.copy()))
        return np.array([int(np.flatnonzero(row)[0]) for row in mask], dtype=np.int64)

    env.reselect_fn = spy
    for i, g in enumerate(goals):
        if g is not None:
            env._replan(i, g)
    status = np.array(env._status_array(), copy=True)
    live, comp, _, comp_wo = env._groups_now(env.agent_positions.copy(), status)
    env._goal_yield(live, comp, comp_wo, status, np.zeros(env.num_agents, dtype=np.int64))
    return seen


def held(env):
    """Everything a robot holds that the oracle must not touch."""
    d = env._ensure_derived()
    return {"beliefs": env.beliefs.copy(), "known_failed": env.known_failed.copy(), "ig": env._belief_ig.copy(),
            "planning": np.stack([env._planning_of(i) for i in range(env.num_agents)]), "obs": env._get_obs().copy(),
            "masks": d.masks.copy(), "aux": d.aux.copy(), "positions": env.agent_positions.copy()}


def test_the_goal_oracle_makes_robots_of_different_components_yield():
    env = scene([(12, 14), (22, 14)], comm_range=4.0, carve=carve_room, known=left_part, coordination=ORACLE)
    decide(env, [G, G])
    s = env.coord_stats
    assert s["yields"] == 1 and s["oracle_yields"] == 1 and s["relay_yields"] == 0
    assert [e["a"] for e in env.event_log if e.get("oracle")] == [0]          # 0 was farther: it gave the goal up


def test_the_goal_oracle_counts_nothing_extra_inside_a_component():
    env = scene([(12, 14), (22, 14)], comm_range=12.0, carve=carve_room, known=left_part, coordination=ORACLE)
    decide(env, [G, G])
    assert env.coord_stats["yields"] == 1 and env.coord_stats["oracle_yields"] == 0


def test_the_goal_oracle_passes_nothing_but_the_goal_conflict():
    """Same state, rule A once with the oracle off and once on: maps, failed-robot knowledge, gain maps, planning maps,
    observations and masks are the same; the yielding robot chooses from its own mask less the circle around the goal
    the other robot keeps."""
    off = scene([(12, 14), (22, 14)], comm_range=4.0, carve=carve_room, known=left_part,
                coordination=CoordinationConfig(passage_priority=False))
    on = scene([(12, 14), (22, 14)], comm_range=4.0, carve=carve_room, known=left_part, coordination=ORACLE)
    before = held(off)
    for key, value in held(on).items():
        np.testing.assert_array_equal(value, before[key], err_msg=key)
    assert rule_a_stage(off, [G, G]) == []                             # different components: no yield without the oracle
    seen = rule_a_stage(on, [G, G])
    assert on.coord_stats["oracle_yields"] == 1 and len(seen) == 1
    for env in (off, on):
        for key, value in held(env).items():
            np.testing.assert_array_equal(value, before[key], err_msg=key)
    obs, mask, aux = seen[0]
    np.testing.assert_array_equal(obs[0], before["obs"][0])            # the yielder decides on its own observation
    np.testing.assert_array_equal(aux[0], before["aux"][0])
    window, half = on.local_window, on.local_window // 2
    ys, xs = np.divmod(np.arange(window * window), window)
    gx, gy = xs + 12 - half, ys + 14 - half
    expected = before["masks"][0] & ((gx - G[0]) ** 2 + (gy - G[1]) ** 2 > on.coord.yield_radius ** 2)
    expected[half * window + half] = False
    np.testing.assert_array_equal(mask[0], expected)
    assert on._goal(1) == G and off._goal(0) == G and off._goal(1) == G


def test_the_goal_oracle_does_not_tell_where_a_failed_robot_of_another_component_stands():
    """As above with an ACTUATOR_FAILED robot next to robot 1: robot 1 knows its cell, robot 0 (another component) does
    not, before and after it yields to robot 1 through the oracle."""
    def build(coordination):
        env = scene([(12, 14), (22, 14), (24, 12)], comm_range=4.0, carve=carve_room, known=left_part, coordination=coordination)
        env.inject_fault(2, "actuator")
        env._share(env.agent_positions.copy(), np.array(env._status_array(), copy=True))
        env._derived = None
        return env

    off, on = build(CoordinationConfig(passage_priority=False)), build(ORACLE)
    before = held(off)
    assert before["known_failed"][1, 12, 24] and not before["known_failed"][0].any()
    for key, value in held(on).items():
        np.testing.assert_array_equal(value, before[key], err_msg=key)
    assert rule_a_stage(off, [G, G, None]) == []
    obs, mask, aux = rule_a_stage(on, [G, G, None])[0]
    assert on.coord_stats["oracle_yields"] == 1 and on.coord_stats["relay_yields"] == 0
    for env in (off, on):
        for key, value in held(env).items():
            np.testing.assert_array_equal(value, before[key], err_msg=key)
    np.testing.assert_array_equal(obs[0], before["obs"][0])
    np.testing.assert_array_equal(aux[0], before["aux"][0])


def test_the_goal_oracle_leaves_rule_b_to_the_components():
    """Two robots meet head-on in a corridor with goals far apart and a range so short that they learn of each other
    late: with the oracle every micro-step is the same as without it (it tells rule B nothing about the other robot)."""
    def run(oracle):
        env = scene([(25, Y), (12, Y)], comm_range=3.0, carve=carve_corridor, coordination=CoordinationConfig(goal_oracle=oracle))
        frames, apart = [], []

        def hook(e, micro):
            frames.append(e.agent_positions.copy())
            apart.append(len(e._prev_live) > 1)
        env.frame_hook = hook
        done = run_until(env, [(11, 14), (29, 14)], 12)
        stats = {k: v for k, v in env.coord_stats.items() if k != "oracle_yields"}
        return np.array(frames), apart, stats, done, env.coord_stats.get("oracle_yields", 0.0)

    f0, apart0, s0, done0, _ = run(False)
    f1, apart1, s1, done1, across = run(True)
    assert any(apart0) and not all(apart0)                             # they were out of range, then in range
    assert s0["waits"] + s0["pushes"] + s0["retreats"] > 0             # rule B had something to settle
    np.testing.assert_array_equal(f0, f1)
    assert (apart0, s0, done0) == (apart1, s1, done1) and across == 0


def test_a_tie_under_the_goal_oracle_goes_to_the_lower_index():
    def run():
        env = scene([(20, 14), (26, 8)], comm_range=4.0, carve=carve_room, known=left_part, coordination=ORACLE)
        for i in range(2):
            env._replan(i, G)
        assert env._remaining(0) == env._remaining(1) == 6
        rule_a_stage(env, [G, G])
        return [(e["a"], e["b"]) for e in env.event_log], env._goal(0)

    assert run() == run() == ([(1, 0)], G)


def test_the_goal_oracle_changes_nothing_when_the_team_is_one_component():
    args = dict(num_agents=8, reward_config=reward_preset("v2"), comm_config=CommConfig(enabled=False), **KW)
    a = CoordinatedEnv(coordination=CoordinationConfig(), **args)
    b = CoordinatedEnv(coordination=CoordinationConfig(goal_oracle=True), **args)
    oa, ia = a.reset(seed=4)
    ob, ib = b.reset(seed=4)
    rng = np.random.default_rng(2)
    for _ in range(30):
        acts = []
        for row in ia["action_mask"]:
            k = int(rng.choice(np.flatnonzero(row)))
            acts.append((k % a.action_width, k // a.action_width))
        oa, ra, ta, ua, ia = a.step(acts)
        ob, rb, tb, ub, ib = b.step(acts)
        np.testing.assert_array_equal(a.agent_positions, b.agent_positions)
        np.testing.assert_array_equal(oa, ob)
        np.testing.assert_array_equal(a.beliefs, b.beliefs)
        if ta or ua:
            break
    assert a.coord_stats["yields"] > 0 and b.coord_stats["oracle_yields"] == 0
    assert {k: v for k, v in b.coord_stats.items() if k != "oracle_yields"} == a.coord_stats


def test_rejects_the_goal_oracle_without_rule_a():
    with pytest.raises(ValueError):
        CoordinationConfig(goal_yield=False, goal_oracle=True)
