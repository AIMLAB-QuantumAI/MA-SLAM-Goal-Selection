"""sim2d.rendezvous.RendezvousEnv: division of labour at encounters and pair rendezvous.

Scenes are carved as in tests/test_tasks.py. ``decide`` runs one decision in which the policy gives nobody a goal, so
only robots sent to a task or to a meeting cell move.
"""
import numpy as np
import pytest

from sim2d.comm import CommConfig
from sim2d.coordination import CoordinationConfig
from sim2d.presets import apply_overrides, fault_preset, reward_preset
from sim2d.rendezvous import RendezvousConfig, RendezvousEnv, closest_cell, pair_by_distance
from sim2d.tasks import TaskSyncConfig, TaskSyncEnv

FREE, OCC, UNKNOWN = 1, -1, 0
KW = dict(obs_mode="local", local_window=33, neighbor_obs="knn", knn_k=8, aux_obs=True)
NO_RULES = CoordinationConfig(goal_yield=False, passage_priority=False)
SPLIT = RendezvousConfig(encounter_split=True)


def carve_room(gt):
    gt[8:20, 10:49] = FREE                             # x 10..48, y 8..19 (the default map is 50 x 30)


def scene(positions, comm_range, tasks, rendezvous=SPLIT, carve=carve_room, known=None, coordination=NO_RULES):
    env = RendezvousEnv(num_agents=len(positions), reward_config=reward_preset("v2"), target_coverage=2.0,
                        comm_config=CommConfig(enabled=True, comm_range=comm_range), coordination=coordination,
                        rendezvous=rendezvous, **KW)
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
    m, n = len(tasks), len(positions)
    env.task_xy = np.asarray(tasks, dtype=np.int64).reshape(m, 2)
    env.task_done = np.zeros(m, dtype=bool)
    env.task_done_step = np.full(m, -1, dtype=np.int64)
    env.done_known = np.zeros((n, m), dtype=bool)
    env.owner_known = np.full((n, m), -1, dtype=np.int64)
    env.owner_time = np.full((n, m), -1, dtype=np.int64)
    env.known_at_meet = np.zeros((n, m), dtype=bool)
    if rendezvous.pair_period > 0:                     # pair again on the carved cells
        env.pairs = pair_by_distance(env.agent_positions)
        env.partner[:] = -1
        for p, (i, j) in enumerate(env.pairs):
            env.partner[i], env.partner[j] = j, i
        k = len(env.pairs)
        env.last_met = np.zeros(k, dtype=np.int64)
        env.due = np.full(k, rendezvous.pair_period, dtype=np.int64)
        env.set_off = np.full(k, -1, dtype=np.int64)
        env.pair_alive = np.ones(k, dtype=bool)
        env.together = np.zeros(k, dtype=bool)
        env.open_attempt = np.full(k, -1, dtype=np.int64)
    env._prev_comp = None
    env._derived = None
    env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)
    return env


def decide(env):
    n = env.num_agents
    env.step_count += 1                                # as in env.step: the decision number first, then the derived state
    d = env._ensure_derived()
    paths, lens = env._plan_decision(np.zeros(n, dtype=bool), env.agent_positions.astype(np.int64), d)
    env._execute_grid(paths, lens, np.zeros(n, dtype=np.float32))
    return env.task_of.copy()


def share(env):
    return env._share(env.agent_positions.copy(), np.array(env._status_array(), copy=True))


def random_actions(info, env, rng):
    acts = []
    for row in info["action_mask"]:
        k = int(rng.choice(np.flatnonzero(row)))
        acts.append((k % env.action_width, k // env.action_width))
    return acts


# ---------------------------------------------------------------- options off
@pytest.mark.parametrize("task_sync", [TaskSyncConfig(tasks_per_tile=6), TaskSyncConfig(tasks_per_tile=6, sync_period=3, sync_split=True),
                                       TaskSyncConfig()])
@pytest.mark.parametrize("faults", [None, {"shutdown_rate": 0.02, "actuator_rate": 0.02, "max_failed_fraction": 0.5}])
def test_with_both_options_off_it_is_the_task_env(task_sync, faults):
    cfg = None if faults is None else apply_overrides(fault_preset("shutdown_light"), faults)
    args = dict(num_agents=8, reward_config=reward_preset("v2"), comm_config=CommConfig(enabled=True, comm_range=12.0),
                coordination=CoordinationConfig(), task_sync=task_sync, fault_config=cfg, **KW)
    a, b = TaskSyncEnv(**args), RendezvousEnv(**args)
    oa, ia = a.reset(seed=4)
    ob, ib = b.reset(seed=4)
    rng = np.random.default_rng(2)
    for _ in range(40):
        acts = random_actions(ia, a, rng)
        oa, ra, ta, ua, ia = a.step(acts)
        ob, rb, tb, ub, ib = b.step(acts)
        np.testing.assert_array_equal(a.agent_positions, b.agent_positions)
        np.testing.assert_array_equal(oa, ob)
        np.testing.assert_array_equal(ra, rb)
        np.testing.assert_array_equal(a.beliefs, b.beliefs)
        np.testing.assert_array_equal(a.owner_known, b.owner_known)
        assert a.task_stats == b.task_stats and a.coord_stats == b.coord_stats and (ta, ua) == (tb, ub)
        if ta or ua:
            break
    assert not any(b.rdv_stats.values())


def test_rejects_inconsistent_settings():
    with pytest.raises(ValueError):
        RendezvousConfig(pair_period=10)                                   # pairs need the division of labour
    with pytest.raises(ValueError):
        RendezvousConfig(encounter_split=True, pair_period=1, pair_wait=0)
    with pytest.raises(ValueError):
        RendezvousEnv(num_agents=2, reward_config=reward_preset("v2"), comm_config=CommConfig(enabled=True, comm_range=5.0),
                      task_sync=TaskSyncConfig(tasks_per_tile=1, sync_period=5), rendezvous=SPLIT, **KW)


# ---------------------------------------------------------------- helpers
def test_pairs_are_formed_closest_first():
    cells = np.array([[0, 0], [10, 0], [1, 0], [30, 0], [12, 0]])
    assert pair_by_distance(cells) == [(0, 2), (1, 4)]                     # 3 is left alone
    assert pair_by_distance(np.array([[0, 0], [2, 0], [4, 0]])) == [(0, 1)]   # a tie goes to the lower indices


def test_the_closest_cell_breaks_ties_by_y_then_x():
    mask = np.zeros((10, 10), dtype=bool)
    mask[2, 5] = mask[4, 5] = mask[3, 4] = mask[3, 6] = True               # all 1 away from (5, 3)
    assert closest_cell(mask, (5, 3)) == (5, 2)
    assert closest_cell(np.zeros((3, 3), dtype=bool), (1, 1)) is None


# ---------------------------------------------------------------- division of labour at an encounter
def test_an_encounter_settles_the_owner_of_every_open_task_by_path_length():
    env = scene([(12, 10), (40, 10)], comm_range=5.0, tasks=[(20, 10), (46, 10), (35, 18)])
    share(env)                                                             # first exchange: nothing to compare with
    assert (env.owner_known == -1).all()
    env.agent_positions[1] = (16, 10)                                      # robot 1 walks up to robot 0
    share(env)
    assert env.rdv_stats["encounters"] == 1 and env.rdv_stats["settled"] == 3
    assert env.owner_known.tolist() == [[1, 1, 1], [1, 1, 1]]              # 1 is closer to all three (4 / 30 / 27 vs 8 / 34 / 31)
    assert env._assign(np.asarray(env._status_array())).tolist() == [-1, 0]   # robot 0 keeps off robot 1's tasks


def test_the_owner_is_the_member_with_the_shortest_path_not_the_closest_one():
    def carve(gt):
        carve_room(gt)
        gt[8:19, 16] = OCC                                                 # a wall at x = 16, open only at y = 19
    env = scene([(18, 12), (12, 16)], comm_range=7.0, tasks=[(14, 10)], carve=carve)
    share(env)
    assert env.rdv_stats["encounters"] == 0                                # 7.2 cells apart
    env.agent_positions[1] = (12, 15)                                      # 6.7 cells: together
    share(env)
    assert env.rdv_stats["encounters"] == 1
    assert env.owner_known[0][0] == 1                                      # path 7 beats path ~20, though robot 0 is nearer


def test_on_a_tie_the_lower_index_owns():
    env = scene([(30, 10), (20, 10), (40, 18)], comm_range=6.0, tasks=[(25, 10)])
    env.agent_positions[2] = (47, 18)
    share(env)
    env.agent_positions[0], env.agent_positions[1] = (30, 10), (20, 10)    # 10 apart: two components
    env.agent_positions[1] = (24, 12)
    env.agent_positions[0] = (26, 12)                                      # now together, both 3 cells of path from the task
    share(env)
    assert env.owner_known[0][0] == 0


def test_the_first_exchange_after_reset_is_not_an_encounter():
    env = scene([(12, 10), (14, 10)], comm_range=5.0, tasks=[(20, 10)])
    share(env)
    assert env.rdv_stats["encounters"] == 0 and (env.owner_known == -1).all()


def test_staying_together_is_not_a_new_encounter():
    env = scene([(12, 10), (14, 10)], comm_range=5.0, tasks=[(20, 10)])
    for _ in range(4):
        share(env)
    assert env.rdv_stats["encounters"] == 0 and (env.owner_known == -1).all()


def test_tasks_owned_by_a_robot_elsewhere_are_left_alone():
    env = scene([(12, 10), (40, 10), (47, 18)], comm_range=5.0, tasks=[(20, 10), (46, 10)])
    share(env)
    env.agent_positions[2] = (44, 10)                                      # robots 1 and 2 meet: they settle both tasks
    share(env)
    assert env.owner_known[1].tolist() == [1, 2] and env.owner_known[0].tolist() == [-1, -1]
    first = env.owner_time[1].copy()
    env.agent_positions[2] = (47, 18)                                      # they part; robot 1 meets robot 0
    share(env)
    env.agent_positions[1] = (16, 10)
    share(env)
    # task 1 is owned by robot 2, who is elsewhere: untouched. Task 0 was owned by robot 1, a member: settled again
    assert env.owner_known[0].tolist() == [1, 2] and env.owner_known[1].tolist() == [1, 2]
    assert env.owner_time[0, 0] > first[0] and env.owner_time[0, 1] == first[1]


def test_inside_a_component_the_latest_settlement_wins():
    env = scene([(12, 10), (40, 10)], comm_range=5.0, tasks=[(20, 10), (30, 18)])
    share(env)
    env.owner_known[0], env.owner_time[0] = [5, 5], [7, 2]                 # robot 0 heard of owner 5 for both tasks ...
    env.owner_known[1], env.owner_time[1] = [6, 6], [3, 4]                 # ... robot 1 of owner 6, at other times
    env.agent_positions[1] = (16, 10)
    share(env)                                                             # owners 5 and 6 are elsewhere: no new settlement
    assert env.owner_known.tolist() == [[5, 6], [5, 6]] and env.owner_time.tolist() == [[7, 4], [7, 4]]


# ---------------------------------------------------------------- pair rendezvous
PAIR = RendezvousConfig(encounter_split=True, pair_period=3, pair_wait=4)


def test_reset_pairs_the_robots_and_sets_the_first_appointment_halfway():
    env = RendezvousEnv(num_agents=4, reward_config=reward_preset("v2"), target_coverage=2.0,
                        comm_config=CommConfig(enabled=True, comm_range=20.0), coordination=CoordinationConfig(),
                        rendezvous=RendezvousConfig(encounter_split=True, pair_period=40), **KW)
    env.reset(seed=3)
    assert env.pairs == pair_by_distance(env.agent_positions) and len(env.pairs) == 2
    for p, (i, j) in enumerate(env.pairs):
        a, b = env.agent_positions[i], env.agent_positions[j]
        assert env.meet_cell[p] == tuple(int(np.floor(x)) for x in ((a + b) / 2.0 + 0.5))
        assert env.due[p] == 40 and env.set_off[p] == -1 and env.pair_alive[p]


def test_exchanges_while_together_are_one_meeting():
    env = scene([(12, 10), (40, 10)], comm_range=5.0, tasks=[], rendezvous=PAIR)
    share(env)
    env.agent_positions[1] = (15, 10)
    for _ in range(3):
        share(env)
    assert env.rdv_stats["met_by_chance"] == 1


def test_a_robot_on_its_way_to_a_meeting_is_not_made_an_owner():
    env = scene([(12, 10), (47, 10), (12, 19)], comm_range=8.0, tasks=[(14, 12)],
                rendezvous=RendezvousConfig(encounter_split=True, pair_period=3, pair_wait=4))
    assert env.pairs == [(0, 2)]
    share(env)
    env.set_off[0] = 0                                                     # the pair (0, 2) is apart and going
    env.agent_positions[1] = (20, 10)                                      # robot 1 comes within range of robot 0
    share(env)
    assert env.rdv_stats["encounters"] == 1 and env._going().tolist() == [True, False, True]
    assert env.owner_known[1][0] == 1                                      # robot 0 is nearer but on its way
    assert env._assign(np.asarray(env._status_array())).tolist() == [-1, 0, -1]


def test_a_pair_together_at_the_first_exchange_has_not_met():
    env = scene([(12, 10), (14, 10)], comm_range=5.0, tasks=[], rendezvous=PAIR)
    share(env)
    assert env.rdv_stats["met_by_chance"] == 0 and env.together[0]


def test_robots_that_set_off_give_up_their_tasks_and_their_component_is_told():
    # pairs (0, 1) and (2, 3); robot 2 is with robot 0, robots 1 and 3 elsewhere. Robot 0 owns task 0
    env = scene([(12, 10), (46, 18), (14, 10), (30, 18)], comm_range=4.0, tasks=[(20, 10)], rendezvous=PAIR)
    env.pairs = [(0, 1), (2, 3)]
    env.due[:] = [3, 1000]
    env.owner_known[:, 0], env.owner_time[:, 0] = 0, 0
    share(env)
    assert env._assign(np.asarray(env._status_array())).tolist() == [0, -1, -1, -1]     # robot 2 keeps off robot 0's task
    env.step_count = 3
    env._schedule(np.asarray(env._status_array()))                         # pair (0, 1) is due: it sets off
    assert env.set_off.tolist() == [3, -1] and env.rdv_stats["released"] == 1
    assert env.owner_known[:, 0].tolist() == [-1, 0, -1, 0]                # robot 2, with robot 0, was told; 1 and 3 were not
    assert env.owner_time[0, 0] > env.owner_time[3, 0]                     # a newer record: it wins when they meet
    assert env._assign(np.asarray(env._status_array())).tolist() == [-1, -1, 0, -1]     # robot 2 takes the task


def test_both_robots_of_a_pair_give_up_their_tasks():
    env = scene([(12, 10), (46, 18), (14, 10), (44, 18)], comm_range=4.0, tasks=[(20, 10), (40, 18)], rendezvous=PAIR)
    env.pairs = [(0, 1), (2, 3)]
    env.due[:] = [3, 1000]
    env.owner_known[:] = [0, 1]                                            # robot 0 owns task 0, robot 1 owns task 1
    env.owner_time[:] = 0
    share(env)
    env.step_count = 3
    env._schedule(np.asarray(env._status_array()))
    assert env.rdv_stats["released"] == 2
    assert env.owner_known.tolist() == [[-1, 1], [0, -1], [-1, 1], [0, -1]]     # each told its own component only
    assert env._assign(np.asarray(env._status_array())).tolist() == [-1, -1, 0, 1]


def test_an_old_owner_does_not_come_back_when_components_merge():
    env = scene([(12, 10), (46, 18), (14, 10), (30, 10)], comm_range=4.0, tasks=[(20, 10)], rendezvous=PAIR)
    env.pairs = [(0, 1), (2, 3)]
    env.due[:] = [3, 1000]
    env.owner_known[:, 0], env.owner_time[:, 0] = 0, 0
    share(env)
    env.step_count = 3
    env._schedule(np.asarray(env._status_array()))                         # robot 0 gives task 0 up; robot 3 does not know
    assert env.owner_known[:, 0].tolist() == [-1, 0, -1, 0]
    env._count_stale(np.asarray(env._status_array()))
    assert env.rdv_stats["stale_blocked"] == 2                             # robots 1 and 3, each alone: blocked by a stale owner
    env.agent_positions[3] = (17, 10)                                      # robot 3 meets robot 2, who holds the newer record
    share(env)
    assert env.owner_known[3, 0] in (-1, 2, 3) and env.owner_known[3, 0] == env.owner_known[2, 0]
    assert env.owner_known[3, 0] != 0                                      # the old owner is gone


def test_a_released_record_wins_over_an_older_one_whatever_the_indices():
    # robot 1 holds the old record (owner 0) and has a lower index than robot 2, who holds the release: without a newer
    # clock value the old owner would come back when they merge
    env = scene([(12, 10), (30, 18), (14, 10), (46, 18)], comm_range=4.0, tasks=[(20, 10)], rendezvous=PAIR)
    env.pairs = [(0, 3), (1, 2)]
    env.due[:] = [3, 1000]
    env.owner_known[:, 0], env.owner_time[:, 0] = 0, 0
    share(env)
    env.step_count = 3
    env._schedule(np.asarray(env._status_array()))                         # robot 0 gives task 0 up; robot 2 is told
    assert env.owner_known[:, 0].tolist() == [-1, 0, -1, 0]
    env.agent_positions[0] = (46, 10)                                      # robot 0 leaves robot 2
    env.agent_positions[1] = (16, 12)                                      # robot 1, with the old record, joins robot 2
    share(env)
    assert env.owner_known[1, 0] != 0 and env.owner_known[1, 0] == env.owner_known[2, 0]


def test_an_outside_owner_that_still_claims_a_task_does_not_count_as_stale():
    env = scene([(12, 10), (46, 18), (14, 10), (30, 10)], comm_range=4.0, tasks=[(20, 10)], rendezvous=PAIR)
    env.pairs = [(0, 1), (2, 3)]
    env.owner_known[:, 0], env.owner_time[:, 0] = 0, 0                     # everyone, robot 0 too, says robot 0 owns it
    share(env)
    env._count_stale(np.asarray(env._status_array()))
    assert env.rdv_stats["stale_blocked"] == 0                             # blocked for robots 1 and 3, but not stale


def test_stale_owners_are_counted_after_the_release_of_the_same_decision():
    env = scene([(12, 10), (46, 18), (14, 10), (30, 10)], comm_range=4.0, tasks=[(20, 10)], rendezvous=PAIR)
    env.pairs = [(0, 1), (2, 3)]
    env.due[:] = [3, 1000]
    env.owner_known[:, 0], env.owner_time[:, 0] = 0, 0
    share(env)
    env.step_count = 3
    d = env._ensure_derived()
    env._plan_decision(np.zeros(env.num_agents, dtype=bool), env.agent_positions.astype(np.int64), d)
    assert env.set_off[0] == 3
    assert env.rdv_stats["stale_blocked"] == 2                             # robots 1 and 3, each alone, still think robot 0 owns it


def test_a_pair_is_dissolved_when_one_of_its_robots_stops():
    env = scene([(12, 10), (40, 10)], comm_range=5.0, tasks=[], rendezvous=PAIR)
    env.meet_cell[0] = (26, 10)
    decide(env)
    env.inject_fault(1, "actuator")
    env._derived = None
    for _ in range(4):
        decide(env)
    assert not env.pair_alive[0] and env.rdv_stats["pairs_dissolved"] == 1 and env.rdv_stats["attempts"] == 0
    assert tuple(env.agent_positions[0]) == (12, 10)


def test_the_appointment_is_between_the_tasks_each_one_owns():
    env = scene([(12, 10), (16, 10)], comm_range=5.0, tasks=[(20, 18), (44, 18), (30, 8)], rendezvous=PAIR)
    env.owner_known[:] = [[0, 1, -1], [0, 1, -1]]                          # task 2 has no owner: it does not count
    env.owner_time[:] = 1
    share(env)
    assert env.meet_cell[0] == (32, 18)                                    # midpoint of (20, 18) and (44, 18)


def test_a_pair_sets_off_when_due_meets_and_goes_back_to_work():
    env = scene([(12, 10), (40, 10)], comm_range=5.0, tasks=[], rendezvous=PAIR)
    env.meet_cell[0] = (26, 10)
    for _ in range(2):
        decide(env)
    assert tuple(env.agent_positions[0]) == (12, 10) and env.rdv_stats["attempts"] == 0
    decide(env)                                                            # decision 3: due, both go
    assert env.rdv_stats["attempts"] == 1 and env.agent_positions[0, 0] > 12 and env.agent_positions[1, 0] < 40
    for _ in range(4):
        decide(env)
        if env.rdv_stats["met_going"]:
            break
    assert env.rdv_stats["met_going"] == 1 and env.set_off[0] == -1
    assert env.rdv_log[0]["met_after"] >= 1 and env.rdv_log[0]["pair"] == 0
    assert env.rdv_stats["going_decisions"] >= 2


def test_a_pair_that_cannot_meet_gives_up_and_tries_again_later():
    def carve(gt):
        carve_room(gt)
        gt[8:20, 30] = OCC                                                 # a wall nobody can pass
    slow = RendezvousConfig(encounter_split=True, pair_period=6, pair_wait=4)
    env = scene([(12, 10), (47, 10)], comm_range=1.5, tasks=[], rendezvous=slow, carve=carve)     # radio does not need a line of sight
    env.meet_cell[0] = (30, 10)
    for _ in range(6 + 4):                                                 # sets off at 6, gives up at 10
        decide(env)
    assert env.rdv_stats["attempts"] == 1 and env.rdv_stats["gave_up"] == 1 and env.rdv_log[0]["gave_up"]
    assert env.due[0] == 6 + 6 and env.set_off[0] == -1 and env.rdv_stats["met_going"] == 0
    assert tuple(env.agent_positions[0]) == (29, 10) and tuple(env.agent_positions[1]) == (31, 10)   # as close as they could
    decide(env)
    assert tuple(env.agent_positions[0]) == (29, 10)                       # back at work: nothing to do, it stays


def test_a_going_robot_is_not_sent_to_a_task():
    env = scene([(12, 10), (40, 10)], comm_range=5.0, tasks=[(14, 18)], rendezvous=PAIR)
    env.meet_cell[0] = (26, 10)
    for _ in range(2):
        decide(env)
    env.owner_known[:] = -1
    decide(env)
    assert env.task_of.tolist() == [-1, -1] and env.rdv_stats["attempts"] == 1


def test_meeting_by_chance_restarts_the_clock_and_updates_the_appointment():
    env = scene([(12, 10), (40, 10)], comm_range=5.0, tasks=[], rendezvous=PAIR)
    env.meet_cell[0] = (26, 10)
    decide(env)
    env.agent_positions[1] = (15, 10)                                      # robot 1 turns up next to robot 0
    decide(env)
    assert env.rdv_stats["met_by_chance"] == 1 and env.rdv_stats["attempts"] == 0 and env.due[0] == 2 + 3
    assert env.meet_cell[0] in {(13, 10), (14, 10)}                        # agreed again while together: their midpoint
    decide(env)
    assert env.rdv_stats["met_by_chance"] == 1                             # still together: not a new meeting


def test_with_rendezvous_on_everything_still_runs_and_counts_add_up():
    args = dict(num_agents=8, reward_config=reward_preset("v2"), comm_config=CommConfig(enabled=True, comm_range=8.0),
                coordination=CoordinationConfig(), task_sync=TaskSyncConfig(tasks_per_tile=6),
                rendezvous=RendezvousConfig(encounter_split=True, pair_period=6), **KW)
    env = RendezvousEnv(**args)
    obs, info = env.reset(seed=4)
    rng = np.random.default_rng(2)
    for _ in range(60):
        obs, r, te, tr, info = env.step(random_actions(info, env, rng))
        sent = np.flatnonzero(env.task_of >= 0)
        assert not env._going()[sent].any()
        if te or tr:
            break
    s = env.rdv_stats
    assert len(env.pairs) == 4 and s["attempts"] > 0
    assert s["attempts"] >= s["met_going"] + s["gave_up"] >= s["attempts"] - len(env.pairs)
    assert len(env.rdv_log) == s["attempts"]
