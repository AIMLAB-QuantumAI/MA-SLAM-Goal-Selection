"""sim2d.tasks.TaskSyncEnv: the task layer (placement, discovery, assignment inside a component, completion, what is
known of a completion) and the synchronisation oracle.

Scenes are carved into the ground truth after reset, as in tests/test_coordination.py; tasks are then put on chosen
cells. ``decide`` runs one decision through ``_plan_decision`` and ``_execute_grid`` with no goal from a policy, so only
robots that were given a task move.
"""
import numpy as np
import pytest

from sim2d.comm import CommConfig
from sim2d.coordination import CoordinatedEnv, CoordinationConfig
from sim2d.maps import BASE_HEIGHT, BASE_WIDTH, build_map
from sim2d.presets import apply_overrides, fault_preset, reward_preset
from sim2d.tasks import TaskSyncConfig, TaskSyncEnv, place_tasks

FREE, OCC, UNKNOWN = 1, -1, 0
KW = dict(obs_mode="local", local_window=33, neighbor_obs="knn", knn_k=8, aux_obs=True)
NO_RULES = CoordinationConfig(goal_yield=False, passage_priority=False)


def carve_room(gt):
    gt[8:20, 10:40] = FREE                             # x 10..39, y 8..19


def carve_two_rooms(gt):
    gt[8:20, 10:22] = FREE                             # west room x 10..21
    gt[8:20, 23:40] = FREE                             # east room x 23..39, a wall at x = 22 ...
    gt[19, 22] = FREE                                  # ... with one door at the bottom


def scene(positions, comm_range, tasks, carve=carve_room, known=None, coordination=NO_RULES, sync_period=0, sync_split=False):
    """TaskSyncEnv after reset with the ground truth carved, the robots at ``positions`` and tasks on ``tasks``.
    ``known(x, y) -> bool`` gives the cells every robot knows (default: the whole map)."""
    comm = CommConfig(enabled=False) if comm_range is None else CommConfig(enabled=True, comm_range=comm_range)
    env = TaskSyncEnv(num_agents=len(positions), reward_config=reward_preset("v2"), target_coverage=2.0, comm_config=comm,
                      coordination=coordination, task_sync=TaskSyncConfig(sync_period=sync_period, sync_split=sync_split), **KW)
    env.reset(seed=0)
    env.gt_map[:] = OCC
    carve(env.gt_map)
    env.agent_positions[:] = np.asarray(positions, dtype=np.int32)
    env._belief_ready = False
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    truth = np.where(env.gt_map == OCC, OCC, FREE).astype(np.int8)
    if known is None:
        env.beliefs[:] = truth
    else:
        ys, xs = np.mgrid[0:truth.shape[0], 0:truth.shape[1]]
        sel = np.vectorize(known)(xs, ys)
        env.beliefs[:, sel] = truth[sel]
    env._rebuild_alive_union(env._status_array())
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    m = len(tasks)
    env.task_xy = np.asarray(tasks, dtype=np.int64).reshape(m, 2)
    env.task_done = np.zeros(m, dtype=bool)
    env.task_done_step = np.full(m, -1, dtype=np.int64)
    env.done_known = np.zeros((env.num_agents, m), dtype=bool)
    env.owner_known = np.full((env.num_agents, m), -1, dtype=np.int64)
    return env


def decide(env):
    """One decision in which the policy gives nobody a goal."""
    n = env.num_agents
    d = env._ensure_derived()
    env.step_count += 1
    paths, lens = env._plan_decision(np.zeros(n, dtype=bool), env.agent_positions.astype(np.int64), d)
    env._execute_grid(paths, lens, np.zeros(n, dtype=np.float32))
    return env.task_of.copy()


def random_actions(info, env, rng):
    acts = []
    for row in info["action_mask"]:
        k = int(rng.choice(np.flatnonzero(row)))
        acts.append((k % env.action_width, k // env.action_width))
    return acts


# ---------------------------------------------------------------- both options off
@pytest.mark.parametrize("faults", [None, {"shutdown_rate": 0.02, "actuator_rate": 0.02, "max_failed_fraction": 0.5}])
def test_with_tasks_and_synchronisation_off_it_is_the_coordinated_env(faults):
    cfg = None if faults is None else apply_overrides(fault_preset("shutdown_light"), faults)
    args = dict(num_agents=8, reward_config=reward_preset("v2"), comm_config=CommConfig(enabled=True, comm_range=12.0),
                fault_config=cfg, **KW)
    a = CoordinatedEnv(coordination=CoordinationConfig(), **args)
    b = TaskSyncEnv(coordination=CoordinationConfig(), **args)
    oa, ia = a.reset(seed=4)
    ob, ib = b.reset(seed=4)
    rng = np.random.default_rng(2)
    for _ in range(40):
        np.testing.assert_array_equal(ia["action_mask"], ib["action_mask"])
        acts = random_actions(ia, a, rng)
        oa, ra, ta, ua, ia = a.step(acts)
        ob, rb, tb, ub, ib = b.step(acts)
        np.testing.assert_array_equal(a.agent_positions, b.agent_positions)
        np.testing.assert_array_equal(oa, ob)
        np.testing.assert_array_equal(ra, rb)
        np.testing.assert_array_equal(a.beliefs, b.beliefs)
        assert a.coord_stats == b.coord_stats and a.event_log == b.event_log and (ta, ua) == (tb, ub)
        if ta or ua:
            break
    assert ib["tasks_done"] == 0 and b.task_stats["assignment_decisions"] == 0


# ---------------------------------------------------------------- placement
def test_tasks_are_placed_on_free_cells_of_every_tile_and_depend_only_on_the_seed():
    gt = build_map(tiles=(3, 2), seed=0).gt_map
    start = [(5, 5), (60, 40)]
    a = place_tasks(gt, (3, 2), 2, seed=11, occupied=OCC, excluded=start)
    assert a.shape == (12, 2) and len({tuple(c) for c in a}) == 12
    assert (gt[a[:, 1], a[:, 0]] != OCC).all() and not {tuple(c) for c in a} & set(start)
    tile = (a[:, 0] - 1) // (BASE_WIDTH - 1) + 3 * ((a[:, 1] - 1) // (BASE_HEIGHT - 1))
    assert tile.tolist() == [0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5]
    np.testing.assert_array_equal(a, place_tasks(gt, (3, 2), 2, seed=11, occupied=OCC, excluded=start))
    assert (a != place_tasks(gt, (3, 2), 2, seed=12, occupied=OCC, excluded=start)).any()


def test_tasks_keep_off_the_border_lines_of_a_tile_and_off_the_excluded_cells():
    gt = np.zeros((2 * (BASE_HEIGHT - 1) + 1, 3 * (BASE_WIDTH - 1) + 1), dtype=np.int8)      # all free, border lines too
    for seed in range(30):
        a = place_tasks(gt, (3, 2), 4, seed=seed, occupied=OCC)
        assert (a[:, 0] % (BASE_WIDTH - 1) != 0).all() and (a[:, 1] % (BASE_HEIGHT - 1) != 0).all()
    # leave exactly two cells of every tile: they are the ones that must come out
    keep = [(tx * (BASE_WIDTH - 1) + 3 + j, ty * (BASE_HEIGHT - 1) + 5) for ty in range(2) for tx in range(3) for j in range(2)]
    ys, xs = np.nonzero(np.ones_like(gt))
    excluded = [(int(x), int(y)) for x, y in zip(xs, ys) if (int(x), int(y)) not in set(keep)]
    assert sorted(map(tuple, place_tasks(gt, (3, 2), 2, seed=1, occupied=OCC, excluded=excluded).tolist())) == sorted(keep)


def test_reset_places_the_tasks_of_the_episode_seed():
    env = TaskSyncEnv(num_agents=4, reward_config=reward_preset("v2"), comm_config=CommConfig(enabled=True, comm_range=12.0),
                      task_sync=TaskSyncConfig(tasks_per_tile=3), **KW)
    env.reset(seed=5)
    first = env.task_xy.copy()
    assert first.shape == (3, 2) and env.done_known.shape == (4, 3) and not env.task_done.any()
    env.reset(seed=6)
    assert (env.task_xy != first).any()
    env.reset(seed=5)
    np.testing.assert_array_equal(env.task_xy, first)


# ---------------------------------------------------------------- discovery and assignment
def test_the_closest_pairs_are_matched_first_and_ties_go_to_the_lower_index():
    env = scene([(12, 10), (20, 10), (30, 10)], comm_range=50.0, tasks=[(22, 10), (16, 10), (38, 18)])
    # robot 1 is 2 from task 0; robots 0 and 1 are both 4 from task 1: robot 1 is taken, so robot 0 gets it
    assert env._assign(np.asarray(env._status_array())).tolist() == [1, 0, 2]
    env = scene([(12, 10), (20, 10)], comm_range=50.0, tasks=[(16, 10)])
    assert env._assign(np.asarray(env._status_array())).tolist() == [0, -1]           # 4 and 4: the lower index


def test_a_robot_that_is_not_active_gets_no_task():
    env = scene([(12, 10), (20, 10)], comm_range=50.0, tasks=[(13, 10)])
    env.inject_fault(0, "actuator")
    env._derived = None
    assert env._assign(np.asarray(env._status_array())).tolist() == [-1, 0]


def test_a_task_in_cells_the_component_has_not_seen_is_not_assigned():
    env = scene([(12, 10), (14, 10)], comm_range=50.0, tasks=[(16, 10), (35, 10)], known=lambda x, y: x <= 26)
    assert sorted(env._assign(np.asarray(env._status_array())).tolist()) == [-1, 0]


def test_a_robot_goes_to_its_task_and_completes_it_on_arrival():
    env = scene([(12, 10), (30, 18)], comm_range=50.0, tasks=[(20, 10)])
    for k in range(4):
        task_of = decide(env)
        if env.task_done[0]:
            break
        assert task_of.tolist() == [0, -1]
    assert env.task_done[0] and env.task_done_step[0] == 2 and tuple(env.agent_positions[0]) == (20, 10)
    assert env.done_known[0, 0] and env.task_stats["completed"] == 1
    assert decide(env).tolist() == [-1, -1] and tuple(env.agent_positions[1]) == (30, 18)
    assert env.done_known.all()                               # one component: the other robot was told


def test_an_unreachable_task_leaves_the_robot_to_the_policy():
    def carve(gt):
        carve_room(gt)
        gt[8:20, 25] = OCC                                    # a wall with no door: the east part cannot be reached
    env = scene([(12, 10)], comm_range=50.0, tasks=[(30, 10)], carve=carve)
    assert decide(env).tolist() == [-1] and env.task_stats["no_path"] == 1 and tuple(env.agent_positions[0]) == (12, 10)


def test_a_task_goes_to_the_closest_robot_that_has_a_path():
    # robot 0 is 3 cells from the task but behind the wall, 30 cells of path away through unknown ground: the door is
    # not in what the component knows. Robot 1, farther in a straight line, is in the task's room
    env = scene([(20, 10), (38, 10)], comm_range=50.0, tasks=[(24, 10)], carve=carve_two_rooms, known=lambda x, y: y < 19)
    assert env._assign(np.asarray(env._status_array())).tolist() == [0, -1]           # by distance alone
    assert decide(env).tolist() == [-1, 0] and env.task_stats["no_path"] == 1
    assert tuple(env.agent_positions[0]) == (20, 10) and env.agent_positions[1, 0] < 38


# ---------------------------------------------------------------- what is known of a completion
def test_another_component_learns_of_a_completion_only_on_site():
    # robot 0 completes task 0 next to it and leaves for task 1; robot 1 comes from the other room, out of range all
    # the way (range 1), for task 0, which it knows of but not that it is done
    env = scene([(12, 18), (38, 18)], comm_range=1.0, tasks=[(14, 18), (11, 9)], carve=carve_two_rooms)
    assert decide(env).tolist() == [0, 0]                     # each component sends its robot: two for one task
    assert env.task_stats["cross_component_same_task"] == 1 and env.task_done[0]
    assert env.done_known[:, 0].tolist() == [True, False]
    wasted = 0
    for _ in range(12):
        task_of = decide(env)
        wasted += int(task_of[1] == 0)
        if env.done_known[1, 0]:
            break
    assert env.done_known[1, 0] and wasted >= 2               # it walked on for a task that was done
    assert env.task_stats["seen_done"] == 1                   # and learnt it by seeing the site, not by being told:
    x, y = env.agent_positions[1]
    assert (x - 14) ** 2 + (y - 18) ** 2 <= env.lidar_radius ** 2
    assert np.abs(env.agent_positions[0] - env.agent_positions[1]).sum() > 5
    assert decide(env)[1] != 0                                # it is not sent to task 0 again


def test_a_wall_hides_a_completion_from_a_robot_right_behind_it():
    # robot 1 stands 3 cells from the done task, on the other side of the wall between the rooms: it does not see it
    env = scene([(20, 10), (23, 10)], comm_range=1.0, tasks=[(20, 10), (39, 19)], carve=carve_two_rooms)
    env._close_tasks(np.asarray(env._status_array()))
    assert env.task_done.tolist() == [True, False] and env.done_known[:, 0].tolist() == [True, False]
    assert env.task_stats["seen_done"] == 0
    env.gt_map[10, 22] = FREE                                 # a hole in the wall between them: now it does
    env._close_tasks(np.asarray(env._status_array()))
    assert env.done_known[1, 0] and env.task_stats["seen_done"] == 1


def test_a_component_that_finds_a_done_task_later_wastes_a_new_trip():
    # robot 0 completes the task; robot 1 only learns of the task cell afterwards and is sent there for nothing
    env = scene([(13, 18), (38, 18)], comm_range=4.0, tasks=[(14, 18)], carve=carve_two_rooms, known=lambda x, y: True)
    env.beliefs[1, 18, 14] = UNKNOWN
    env._derived = None
    assert decide(env).tolist() == [0, -1] and env.task_done[0]
    env.beliefs[1, 18, 14] = FREE
    env._belief_dirty = True
    assert decide(env).tolist() == [-1, 0]
    assert env.task_stats["wasted_assignments"] == 1 and env.task_stats["wasted_decisions"] == 1


def test_members_of_a_component_are_told_of_a_completion():
    env = scene([(13, 18), (16, 18), (38, 18)], comm_range=4.0, tasks=[(14, 18)], carve=carve_two_rooms)
    decide(env)
    decide(env)
    assert env.done_known[:, 0].tolist() == [True, True, False]


# ---------------------------------------------------------------- synchronisation oracle
def run_pair(sync_period, comm, steps, seed=4):
    args = dict(num_agents=8, reward_config=reward_preset("v2"), comm_config=comm, coordination=CoordinationConfig(), **KW)
    a = TaskSyncEnv(task_sync=TaskSyncConfig(tasks_per_tile=6), **args)
    b = TaskSyncEnv(task_sync=TaskSyncConfig(tasks_per_tile=6, sync_period=sync_period), **args)
    oa, ia = a.reset(seed=seed)
    ob, ib = b.reset(seed=seed)
    rng = np.random.default_rng(2)
    frames = []
    for t in range(1, steps + 1):
        acts = random_actions(ib, b, rng)
        same = bool((a.agent_positions == b.agent_positions).all() and (a.beliefs == b.beliefs).all()
                    and (a.done_known == b.done_known).all() and (ia["action_mask"] == ib["action_mask"]).all())
        if same:
            oa, ra, ta, ua, ia = a.step(acts)
        ob, rb, tb, ub, ib = b.step(acts)
        frames.append({"t": t, "same_before": same, "one_belief": bool((b.beliefs == b.beliefs[0]).all()),
                       "one_done": bool((b.done_known == b.done_known[0]).all()),
                       "a_one_belief": bool((a.beliefs == a.beliefs[0]).all()) if same else None})
    return a, b, frames


def test_the_synchronisation_oracle_merges_everything_at_its_period_and_nothing_before():
    a, b, frames = run_pair(3, CommConfig(enabled=True, comm_range=5.0), 6)
    assert [f["same_before"] for f in frames[:3]] == [True, True, True]     # until decision 3 ends nothing differs
    assert [f["one_belief"] for f in frames[:2]] == [False, False]
    assert frames[2]["one_belief"] and frames[2]["one_done"] and frames[2]["a_one_belief"] is False
    assert frames[5]["one_belief"] and frames[5]["one_done"] and b.task_stats["syncs"] == 2
    assert not frames[3]["one_belief"] or not frames[4]["one_belief"]       # between two merges they drift apart again
    np.testing.assert_array_equal(b.beliefs[0] != UNKNOWN, b.global_map != UNKNOWN)


def test_the_synchronisation_oracle_changes_nothing_when_the_team_is_one_component():
    a, b, frames = run_pair(2, CommConfig(enabled=False), 12)
    assert all(f["same_before"] for f in frames) and b.task_stats["syncs"] == 6
    np.testing.assert_array_equal(a.agent_positions, b.agent_positions)
    np.testing.assert_array_equal(a.task_done, b.task_done)
    assert {k: v for k, v in b.task_stats.items() if k != "syncs"} == {k: v for k, v in a.task_stats.items() if k != "syncs"}


def test_a_task_completed_in_the_decision_of_a_synchronisation_is_known_to_all_after_it():
    env = scene([(12, 10), (38, 18)], comm_range=1.0, tasks=[(14, 10)], sync_period=1)
    decide(env)
    assert env.task_done[0] and env.done_known[:, 0].tolist() == [True, True]


def test_a_synchronisation_in_a_decision_without_a_move_still_renews_masks_and_observations():
    env = scene([(12, 10), (38, 18)], comm_range=1.0, tasks=[], sync_period=1, known=lambda x, y: False)
    env.beliefs[0, 8:20, 10:26] = FREE                        # robot 0 knows the west half, robot 1 the east half
    env.beliefs[1, 8:20, 26:40] = FREE
    env._rebuild_alive_union(env._status_array())
    env._derived = None
    before_obs, before_masks = env._get_obs().copy(), env._ensure_derived().masks.copy()
    n = env.num_agents
    env.step_count += 1
    env._execute_grid(np.full((n, 1, 2), -1, dtype=np.int32), np.zeros(n, dtype=np.int32), np.zeros(n, dtype=np.float32))
    assert (env.beliefs[0] == env.beliefs[1]).all() and env.task_stats["syncs"] == 1
    fresh = TaskSyncEnv.__mro__[1]._compute_derived                       # what a recomputation gives, cache aside
    np.testing.assert_array_equal(env._ensure_derived().masks, fresh(env, env._status_array()).masks)
    assert (env._get_obs() != before_obs).any() or (env._ensure_derived().masks != before_masks).any()


# ---------------------------------------------------------------- division of labour at a synchronisation
def test_without_a_division_of_labour_two_components_send_a_robot_to_the_same_task():
    env = scene([(12, 10), (30, 10)], comm_range=1.0, tasks=[(20, 10), (14, 18)], sync_period=5)
    env._synchronise(np.asarray(env._status_array()))
    assert env._assign(np.asarray(env._status_array())).tolist() == [0, 0]
    assert (env.owner_known == -1).all()


def test_the_division_of_labour_gives_every_task_one_owner_and_the_others_keep_off():
    env = scene([(12, 10), (30, 10)], comm_range=1.0, tasks=[(20, 10), (14, 18), (36, 18)], sync_period=5, sync_split=True)
    env._synchronise(np.asarray(env._status_array()))
    assert env.owner_known.tolist() == [[0, 0, 1], [0, 0, 1]]             # path lengths 8/10, 10/24, 32/14
    assert env.task_stats["owned"] == 3 and env.task_stats["unowned"] == 0
    assert env._assign(np.asarray(env._status_array())).tolist() == [0, 2]          # robot 1 keeps off task 0
    env.owner_known[:, 0] = -1                                            # a task nobody is known to own: free again
    assert env._assign(np.asarray(env._status_array())).tolist() == [0, 0]


def test_an_owner_has_a_path_and_a_task_nobody_can_reach_is_left_free():
    def carve(gt):
        carve_two_rooms(gt)
        gt[19, 22] = OCC                                      # no door: robot 0 (west) cannot reach the east room
        gt[2:5, 2:5] = FREE                                   # a sealed pocket nobody can reach
    env = scene([(20, 10), (38, 10)], comm_range=1.0, tasks=[(24, 10), (3, 3)], carve=carve, sync_period=5, sync_split=True)
    env._synchronise(np.asarray(env._status_array()))
    assert env.owner_known[0].tolist() == [1, -1] and env.task_stats["unowned"] == 1     # robot 0 is closer, robot 1 can go


def test_the_owner_is_the_robot_with_the_shortest_path_not_the_closest_one():
    # both robots can reach the task; robot 0 is 4 cells away through the wall but has to go round by the door
    env = scene([(20, 10), (38, 10)], comm_range=1.0, tasks=[(24, 10)], carve=carve_two_rooms, sync_period=5, sync_split=True)
    env._synchronise(np.asarray(env._status_array()))
    assert env.owner_known[:, 0].tolist() == [1, 1]


def test_two_robots_with_equally_long_paths_the_lower_index_owns_the_task():
    env = scene([(30, 10), (20, 10), (10, 18)], comm_range=1.0, tasks=[(25, 10)], sync_period=5, sync_split=True)
    env._synchronise(np.asarray(env._status_array()))
    assert env.owner_known[:, 0].tolist() == [0, 0, 0]


def test_the_division_of_labour_is_settled_anew_at_every_synchronisation():
    args = dict(num_agents=8, reward_config=reward_preset("v2"), comm_config=CommConfig(enabled=True, comm_range=5.0),
                coordination=CoordinationConfig(), **KW)
    env = TaskSyncEnv(task_sync=TaskSyncConfig(tasks_per_tile=6, sync_period=3, sync_split=True), **args)
    obs, info = env.reset(seed=4)
    rng = np.random.default_rng(2)
    owners = []
    for t in range(1, 10):
        obs, r, term, trunc, info = env.step(random_actions(info, env, rng))
        assert (env.owner_known == env.owner_known[0]).all()              # everybody was told the same
        owners.append(env.owner_known[0].copy())
        sent = np.flatnonzero(env.task_of >= 0)
        own = env.owner_known[sent, env.task_of[sent]]
        assert ((own == -1) | (own == sent)).all()                        # nobody is on a task another robot owns
    assert (owners[0] == -1).all() and (owners[1] == -1).all() and (owners[2] >= 0).any()
    assert (owners[3] == owners[2]).all() and (owners[4] == owners[2]).all()
    assert env.task_stats["syncs"] == 3 and env.task_stats["owned"] > 0


def test_rejects_negative_settings():
    with pytest.raises(ValueError):
        TaskSyncConfig(sync_period=-1)
    with pytest.raises(ValueError):
        TaskSyncConfig(tasks_per_tile=2, sync_split=True)
