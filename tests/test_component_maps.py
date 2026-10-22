"""sim2d.component_maps.ComponentMapEnv: the known map shared inside a communication component only.

With communication off there is one component, and the env must then be the base env step for step (observations,
masks, auxiliary input, positions, rewards, coverage), with and without faults. With a limited range: robots out of range
keep separate beliefs, meeting merges them, an ACTUATOR_FAILED robot keeps relaying between two robots that cannot
reach each other, and a SHUTDOWN robot takes what it had not passed on with it.
"""
from fractions import Fraction

import numpy as np
import pytest

from env import MultiAgentExplorationEnv
from sim2d.comm import CommConfig
from sim2d.component_maps import ComponentMapEnv, segment_clear
from sim2d.faults import AgentStatus
from sim2d.presets import apply_overrides, fault_preset, reward_preset

FREE, OCC, UNKNOWN = 1, -1, 0
KW = dict(obs_mode="local", local_window=33, neighbor_obs="knn", knn_k=8, aux_obs=True)


def make_pair(n=8, comm=None, faults=None, **kw):
    args = dict(num_agents=n, reward_config=reward_preset("v2"), comm_config=comm, fault_config=faults, **KW, **kw)
    return MultiAgentExplorationEnv(**args), ComponentMapEnv(**args)


def random_valid_actions(env, info, rng):
    acts = []
    for row in info["action_mask"]:
        k = int(rng.choice(np.flatnonzero(row)))
        acts.append((k % env.action_width, k // env.action_width))
    return acts


@pytest.mark.parametrize("comm_off", [None, CommConfig(enabled=False)])     # no config, and the "ideal" preset
@pytest.mark.parametrize("faults", [None, {"shutdown_rate": 0.02, "actuator_rate": 0.02, "max_failed_fraction": 0.5}])
def test_one_component_is_the_base_env_step_for_step(faults, comm_off):
    cfg = None if faults is None else apply_overrides(fault_preset("shutdown_light"), faults)
    base, comp = make_pair(n=8, comm=comm_off, faults=cfg)
    ob, ib = base.reset(seed=11)
    oc, ic = comp.reset(seed=11)
    np.testing.assert_array_equal(ob, oc)
    rng = np.random.default_rng(3)
    failed = False
    for _ in range(40):
        np.testing.assert_array_equal(ib["action_mask"], ic["action_mask"])
        np.testing.assert_array_equal(ib["aux"], ic["aux"])
        acts = random_valid_actions(base, ib, rng)
        ob, rb, tb, ub, ib = base.step(acts)
        oc, rc, tc, uc, ic = comp.step(acts)
        np.testing.assert_array_equal(base.agent_positions, comp.agent_positions)
        np.testing.assert_array_equal(base.global_map, comp.global_map)
        np.testing.assert_array_equal(ob, oc)
        np.testing.assert_allclose(rb, rc, atol=1e-6)
        assert (tb, ub) == (tc, uc) and ib["coverage"] == ic["coverage"]
        np.testing.assert_array_equal(ib["agent_status"], ic["agent_status"])
        failed |= bool((np.asarray(ib["agent_status"]) != int(AgentStatus.ACTIVE)).any())
        assert ic["coverage_largest"] == pytest.approx(ic["coverage"]) or failed
        if tb or ub:
            break
    assert failed is (faults is not None)      # the fault case really exercised failed robots


def scene(positions, comm_range, carve=None, **kw):
    """ComponentMapEnv after reset with the robots moved to ``positions`` and their beliefs rebuilt from there.
    ``carve(env)``, if given, edits the ground truth first (walls and corridors of a hand-made geometry)."""
    env = ComponentMapEnv(num_agents=len(positions), reward_config=reward_preset("v2"), target_coverage=2.0,
                          comm_config=CommConfig(enabled=True, comm_range=comm_range), **KW, **kw)
    env.reset(seed=0)
    if carve is not None:
        carve(env)
    env.agent_positions[:] = np.asarray(positions, dtype=np.int32)
    env.global_map.fill(UNKNOWN)
    env._belief_ready = False
    env._derived = None
    info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)   # rebuilds the beliefs
    env._rebuild_alive_union(env._status_array())
    env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
    env._derived = None
    return env, env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)


def stay(env):
    return [(env.local_window // 2, env.local_window // 2)] * env.num_agents


def test_robots_out_of_range_keep_separate_beliefs_and_merge_when_they_meet():
    env, info = scene([(3, 3), (40, 20)], comm_range=6.0)
    assert info["num_components"] == 2
    a, b = env.beliefs[0], env.beliefs[1]
    assert a[3, 3] == FREE and b[20, 40] == FREE and a[20, 40] == UNKNOWN and b[3, 3] == UNKNOWN
    assert info["coverage"] > info["coverage_largest"] > 0          # the union holds more than either robot alone
    # each robot's observation shows its own surroundings only: channel 1 (known free) around the far robot is empty
    obs = env._get_obs()
    assert obs[0, 1].sum() > 0 and obs[1, 1].sum() > 0
    # bring them into range: one component, one belief
    env.agent_positions[1] = (6, 3)
    env._derived = None
    info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    assert info["num_components"] == 1
    np.testing.assert_array_equal(env.beliefs[0], env.beliefs[1])
    assert env.beliefs[0][20, 40] == FREE and info["coverage_largest"] == pytest.approx(info["coverage"])


def test_an_actuator_failed_robot_bridges_two_robots_and_a_shutdown_one_does_not():
    # 0 and 2 are 10 apart (out of range 6); 1 stands between them
    positions = [(3, 3), (8, 3), (13, 3)]
    env, info = scene(positions, comm_range=6.0)
    assert info["num_components"] == 1
    env.inject_fault(1, "actuator")
    env._derived = None
    info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    assert info["num_components"] == 1                              # it cannot move but it still relays
    np.testing.assert_array_equal(env.beliefs[0], env.beliefs[2])

    env, _ = scene(positions, comm_range=6.0)
    env.inject_fault(1, "shutdown")
    env._derived = None
    info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    assert info["num_components"] == 2                              # the bridge is gone


def test_a_shutdown_robot_takes_its_unshared_knowledge_with_it():
    env, info = scene([(3, 3), (40, 20)], comm_range=6.0)
    before = info["coverage"]
    only_far = (env.beliefs[1] == FREE) & (env.beliefs[0] == UNKNOWN)
    assert only_far.any()
    env.inject_fault(1, "shutdown")
    env._derived = None
    info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    assert info["coverage"] < before                               # the union of the surviving robots shrank
    assert (env.global_map[only_far] == UNKNOWN).all()
    # an actuator failure loses nothing: the robot still holds (and can later pass on) what it knows
    env, info = scene([(3, 3), (40, 20)], comm_range=6.0)
    before = info["coverage"]
    env.inject_fault(1, "actuator")
    env._derived = None
    info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    assert info["coverage"] == pytest.approx(before)


def test_stepping_with_separate_components_runs_and_reports_the_stats():
    env = ComponentMapEnv(num_agents=8, reward_config=reward_preset("v2"), map_tiles=(2, 2),
                          comm_config=CommConfig(enabled=True, comm_range=8.0), max_episode_steps=25, **KW)
    obs, info = env.reset(seed=5)
    rng = np.random.default_rng(1)
    seen_split = False
    for _ in range(25):
        seen_split |= info["num_components"] > 1
        assert info["coverage_largest"] <= info["coverage_best"] <= info["coverage"] + 1e-9
        obs, r, term, trunc, info = env.step(random_valid_actions(env, info, rng))
        assert np.isfinite(r).all() and obs.shape == (8, 5, 33, 33)
        if term or trunc:
            break
    assert seen_split and "component_stats" in info
    assert info["component_stats"]["steps"] == env.step_count == ComponentMapEnv.last_stats["steps"]


def free_run(env, length):
    """Leftmost cell ``(x, y)`` of a horizontal run of ``length`` free cells of the ground truth, away from the border."""
    gt = env.gt_map
    for y in range(6, gt.shape[0] - 6):
        run = 0
        for x in range(6, gt.shape[1] - 6):
            run = run + 1 if gt[y, x] != env.OCCUPIED else 0
            if run >= length:
                return x - length + 1, y
    raise AssertionError(f"no free run of {length} cells in the test map")


def goal(env, src, dst):
    """Action of a robot at ``src`` that selects the cell ``dst`` of its local window."""
    half = env.local_window // 2
    return (dst[0] - src[0] + half, dst[1] - src[1] + half)


def test_a_robot_that_leaves_range_during_a_decision_stops_sharing_what_it_finds():
    # 0 stays, 1 starts 2 cells away (in range 3) and walks 5 cells further: out of range from its second micro-step on
    probe = ComponentMapEnv(num_agents=2, reward_config=reward_preset("v2"), **KW)
    probe.reset(seed=0)
    x0, y = free_run(probe, 9)
    a, b = (x0, y), (x0 + 2, y)
    env, info = scene([a, b], comm_range=3.0)
    assert info["num_components"] == 1
    far = (x0 + 7, y)
    env.step([stay(env)[0], goal(env, b, far)])       # a masked goal would send it elsewhere: the next line catches that
    assert tuple(env.agent_positions[1]) == far, "the mover did not reach the far cell: the scenario is not set up"
    assert abs(env.agent_positions[1][0] - env.agent_positions[0][0]) > 3
    # cells the mover revealed only from beyond range (more than lidar_radius from every cell it occupied while in range)
    ys, xs = np.nonzero(env.beliefs[1] != UNKNOWN)
    in_range_cells = [(x0 + 2, y), (x0 + 3, y)]                      # its cells at distance <= 3 from robot 0
    beyond = np.array([min(np.hypot(x - cx, yy - cy) for cx, cy in in_range_cells) > env.lidar_radius + 1 for x, yy in zip(xs, ys)])
    assert beyond.any(), "nothing was revealed from beyond range: the scenario is not set up"
    leaked = env.beliefs[0][ys[beyond], xs[beyond]] != UNKNOWN
    own = np.array([np.hypot(x - a[0], yy - a[1]) <= env.lidar_radius + 1 for x, yy in zip(xs[beyond], ys[beyond])])
    assert not (leaked & ~own).any(), "robot 0 holds cells that robot 1 found after it had left communication range"


def test_a_failed_robot_nobody_in_the_component_has_seen_is_not_in_its_planning_map_or_observation():
    # 0 and 1 are far apart and out of range; 1 fails where 0 has never looked
    env, info = scene([(3, 3), (40, 20)], comm_range=6.0)
    assert info["num_components"] == 2
    env.inject_fault(1, "shutdown")
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    wx, wy = (int(v) for v in env.agent_positions[1])
    assert env.dyn_occupied[wy, wx]                                   # the wreck physically blocks its cell
    planning0 = env._group_planning[int(env._agent_group[0])]
    assert planning0[wy, wx] != OCC, "robot 0 plans around a wreck it has neither seen nor been told about"
    # an ACTUATOR_FAILED robot out of range and unseen is equally unknown to robot 0
    env, info = scene([(3, 3), (40, 20)], comm_range=6.0)
    env.inject_fault(1, "actuator")
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    planning0 = env._group_planning[int(env._agent_group[0])]
    assert planning0[wy, wx] != OCC
    # in range it is known (it reports itself), and the knowledge stays after the two part again
    env, info = scene([(36, 20), (40, 20)], comm_range=6.0)
    env.inject_fault(1, "actuator")
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    assert env._group_planning[int(env._agent_group[0])][20, 40] == OCC
    env.agent_positions[0] = (3, 3)
    env._derived = None
    info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    assert info["num_components"] == 2
    assert env._group_planning[int(env._agent_group[0])][20, 40] == OCC, "robot 0 forgot a failed robot it had been told about"


def test_the_observation_and_the_mask_show_only_what_the_component_knows_about_other_robots():
    half = KW["local_window"] // 2
    # 0 at (20, 15); 1 fails 8 cells to the right: inside the 33x33 window of 0, outside its lidar radius and its range
    env, info = scene([(20, 15), (28, 15)], comm_range=6.0)
    assert info["num_components"] == 2 and env.lidar_radius < 8
    env.inject_fault(1, "shutdown")
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    obs = env._get_obs()
    assert env.dyn_occupied[15, 28]
    # channel 0 = known obstacles and overlay cells: the unseen wreck must not be drawn for robot 0
    assert obs[0, 0, half, half + 8] == 0.0, "the observation of robot 0 shows a wreck it has neither seen nor been told about"
    # An ACTIVE robot of another component, out of sensing range, must not take a goal cell away from robot 0. The rule
    # can only bite on a cell robot 0 already knows, so robot 0 is given a strip to its right (as if it had explored it
    # and come back) and the other robot is put on one of robot 0's offered goal cells there.
    window, a = KW["local_window"], (20, 15)

    def with_strip(positions):
        e, _ = scene(positions, comm_range=6.0)
        ys, xs = np.mgrid[a[1] - 3:a[1] + 4, a[0]:a[0] + 13]
        e.beliefs[0, ys, xs] = np.where(e.gt_map[ys, xs] == e.OCCUPIED, OCC, FREE)
        e._derived = None
        return e, e._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)

    alone, _ = with_strip([a])
    m_one = alone._ensure_derived().masks[0]
    far = [(a[0] + c % window - half, a[1] + c // window - half, c) for c in np.flatnonzero(m_one)]
    far = [(x, y, c) for x, y, c in far if np.hypot(x - a[0], y - a[1]) > max(alone.lidar_radius, 6.0) + 1]
    assert far, "no offered goal cell beyond sensing and communication range: the scenario is not set up"
    x, y, cell = (int(v) for v in far[0])
    env, info = with_strip([a, (x, y)])
    assert info["num_components"] == 2 and m_one[cell]
    m_two = env._ensure_derived().masks[0]
    assert m_two[cell], "a robot of another component that nobody senses removed a goal cell"
    np.testing.assert_array_equal(m_two, m_one)


def test_the_robots_that_were_with_a_robot_when_it_shut_down_know_where_it_stopped():
    # 0, 1, 2 in one chain (range 6); 3 far away and alone. Robot 1 shuts down.
    env, info = scene([(10, 10), (14, 10), (18, 10), (40, 20)], comm_range=6.0)
    assert info["num_components"] == 2
    env.inject_fault(1, "shutdown")
    env._derived = None
    info = env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    assert info["num_components"] == 3                                 # the chain broke: 0 | 2 | 3
    assert env.known_failed[0, 10, 14] and env.known_failed[2, 10, 14]  # they were in contact when it stopped
    assert not env.known_failed[3, 10, 14]                             # nobody told robot 3 and it has not been there
    assert env._group_planning[int(env._agent_group[3])][10, 14] != OCC


def refresh(env):
    env._derived = None
    return env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)


def test_an_unseen_wreck_does_not_take_a_goal_cell_away_when_one_live_component_is_left():
    # as in the mask test above, but the far robot is SHUTDOWN: robot 0 is then the only live component
    window, half, a = KW["local_window"], KW["local_window"] // 2, (20, 15)

    def with_strip(positions):
        e, _ = scene(positions, comm_range=6.0)
        ys, xs = np.mgrid[a[1] - 3:a[1] + 4, a[0]:a[0] + 13]
        e.beliefs[0, ys, xs] = np.where(e.gt_map[ys, xs] == e.OCCUPIED, OCC, FREE)
        return e, refresh(e)

    alone, _ = with_strip([a])
    m_one = alone._ensure_derived().masks[0]
    far = [(a[0] + c % window - half, a[1] + c // window - half, c) for c in np.flatnonzero(m_one)]
    far = [(x, y, c) for x, y, c in far if np.hypot(x - a[0], y - a[1]) > max(alone.lidar_radius, 6.0) + 1]
    assert far, "no offered goal cell beyond sensing and communication range: the scenario is not set up"
    x, y, cell = (int(v) for v in far[0])
    env, info = with_strip([a, (x, y)])
    assert info["num_components"] == 2
    env.inject_fault(1, "shutdown")
    info = refresh(env)
    assert info["num_components"] == 1 and not env.known_failed[0, y, x]
    assert env._ensure_derived().masks[0][cell], "an unseen wreck removed a goal cell from the only live component"


def test_a_wall_hides_a_failed_robot_even_where_the_map_behind_it_is_known():
    probe = ComponentMapEnv(num_agents=2, reward_config=reward_preset("v2"), **KW)
    probe.reset(seed=0)
    gt = probe.gt_map
    pair = None
    for y in range(4, gt.shape[0] - 4):
        for x in range(4, gt.shape[1] - 8):
            for d in (2, 3, 4):
                between = gt[y, x + 1:x + d]
                if gt[y, x] != probe.OCCUPIED and gt[y, x + d] != probe.OCCUPIED and (between == probe.OCCUPIED).any():
                    pair = ((x, y), (x + d, y))
                    break
            if pair:
                break
        if pair:
            break
    assert pair, "no two free cells with a wall between them within lidar radius in the test map"
    c1, c2 = pair
    env, info = scene([c1, c2], comm_range=1.5)
    assert info["num_components"] == 2 and np.hypot(c2[0] - c1[0], c2[1] - c1[1]) <= env.lidar_radius
    env.beliefs[0, c2[1], c2[0]] = FREE                                # robot 0 mapped the far side earlier
    env.inject_fault(1, "shutdown")
    refresh(env)
    assert not env.known_failed[0, c2[1], c2[0]], "robot 0 detected a wreck through a wall"
    # without the wall the same distance is a detection: two cells of an open run
    x0, y0 = free_run(env, 4)
    env, info = scene([(x0, y0), (x0 + 3, y0)], comm_range=1.5)
    assert info["num_components"] == 2
    env.inject_fault(1, "shutdown")
    refresh(env)
    assert env.known_failed[0, y0, x0 + 3]


def test_a_wreck_seen_only_in_passing_is_remembered():
    # A walkway with one side corridor of depth lidar_radius; the wreck stands at its end. Walking past the opening,
    # robot 0 has the wreck in view from that single cell: before and after, the corridor walls hide it, and the next
    # cell is already farther than lidar_radius.
    x0, y0 = 20, 10

    def carve(e):
        r = int(e.lidar_radius)
        e.gt_map[y0 - 2:y0 + r + 3, x0 - 2:x0 + 9] = e.OCCUPIED
        e.gt_map[y0, x0:x0 + 6] = FREE                                 # the walkway
        e.gt_map[y0 + 1:y0 + r + 1, x0 + 2] = FREE                     # the side corridor

    probe = ComponentMapEnv(num_agents=2, reward_config=reward_preset("v2"), **KW)
    r = int(probe.lidar_radius)
    start, end, wreck = (x0, y0), (x0 + 5, y0), (x0 + 2, y0 + r)
    env, info = scene([start, wreck], comm_range=3.0, carve=carve)
    assert info["num_components"] == 2
    assert env.beliefs[0, wreck[1], wreck[0]] == UNKNOWN               # hidden by the corridor wall from the start cell
    env.inject_fault(1, "shutdown")
    refresh(env)
    assert not env.known_failed[0, wreck[1], wreck[0]]
    env.step([goal(env, start, end), stay(env)[1]])
    assert tuple(env.agent_positions[0]) == end, "robot 0 did not walk the walkway: the scenario is not set up"
    assert np.hypot(end[0] - wreck[0], end[1] - wreck[1]) > r
    assert env.beliefs[0, wreck[1], wreck[0]] == FREE, "the sweep at the opening did not reach the end of the corridor"
    assert env.known_failed[0, wreck[1], wreck[0]], "robot 0 had the wreck in view while passing and did not record it"


def _blocked_by_geometry(gt, x0, y0, x1, y1):
    """Independent check of segment_clear with exact fractions: the open segment between the two cell centres enters the
    interior of an OCCUPIED cell, or passes exactly through a lattice corner flanked by two OCCUPIED cells."""
    h, w = gt.shape
    dx, dy = x1 - x0, y1 - y0
    half = Fraction(1, 2)

    def span(p0, d, lo, hi):                       # t-interval in which p0 + t * d lies in [lo, hi]
        if d == 0:
            return (Fraction(0), Fraction(1)) if lo <= p0 <= hi else (Fraction(1), Fraction(0))
        a, b = Fraction(lo - p0) / d, Fraction(hi - p0) / d
        return (min(a, b), max(a, b))

    for cy in range(h):
        for cx in range(w):
            if gt[cy, cx] != OCC or (cx, cy) in ((x0, y0), (x1, y1)):
                continue
            ax, bx = span(Fraction(x0), dx, cx - half, cx + half)
            ay, by = span(Fraction(y0), dy, cy - half, cy + half)
            if max(ax, ay, Fraction(0)) < min(bx, by, Fraction(1)):
                return True
    if dx != 0 and dy != 0:                        # corners: both coordinates are half-integers at the same t
        sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
        for i in range(abs(dx)):
            t = (Fraction(2 * i + 1, 2)) / abs(dx)
            yy = Fraction(y0) + t * dy
            if (yy - half).denominator == 1:       # y is a half-integer too
                cx_before, cy_before = x0 + sx * i, int(yy - sy * half)
                flank_a, flank_b = (cx_before + sx, cy_before), (cx_before, cy_before + sy)
                occ = lambda c: not (0 <= c[0] < w and 0 <= c[1] < h) or gt[c[1], c[0]] == OCC
                if occ(flank_a) and occ(flank_b):
                    return True
    return False


def test_segment_clear_is_symmetric_and_sees_every_wall_the_segment_crosses():
    # the case a Bresenham line gets wrong in one direction: (0, 0) -> (2, 1) with a wall at (1, 1)
    gt = np.ones((3, 3), dtype=np.int8)
    gt[1, 1] = OCC
    assert not segment_clear(gt, 0, 0, 2, 1) and not segment_clear(gt, 2, 1, 0, 0)
    assert segment_clear(gt, 0, 0, 2, 0) and segment_clear(gt, 0, 0, 0, 2)
    # a diagonal between two wall corners is closed; with one of them open it is not
    gt = np.ones((2, 2), dtype=np.int8)
    gt[0, 1] = gt[1, 0] = OCC
    assert not segment_clear(gt, 0, 0, 1, 1)
    gt[0, 1] = FREE
    assert segment_clear(gt, 0, 0, 1, 1) and segment_clear(gt, 1, 1, 0, 0)
    # against exact geometry on random maps, every pair of free cells up to 6 apart, both directions
    rng = np.random.default_rng(0)
    checked = blocked = 0
    for _ in range(4):
        gt = np.where(rng.random((9, 9)) < 0.25, OCC, FREE).astype(np.int8)
        free = [(x, y) for y in range(9) for x in range(9) if gt[y, x] == FREE]
        for (x0, y0) in free:
            for (x1, y1) in free:
                if (x0, y0) == (x1, y1) or (x1 - x0) ** 2 + (y1 - y0) ** 2 > 36:
                    continue
                want = not _blocked_by_geometry(gt, x0, y0, x1, y1)
                assert segment_clear(gt, x0, y0, x1, y1) == want, (gt.tolist(), (x0, y0), (x1, y1), want)
                assert segment_clear(gt, x1, y1, x0, y0) == want
                checked += 1
                blocked += not want
    assert checked > 5000 and 0.2 < blocked / checked < 0.9      # the comparison really had both outcomes


def test_rejects_unsupported_configurations():
    with pytest.raises(ValueError):
        ComponentMapEnv(num_agents=4)                                # the default 'map' observation
