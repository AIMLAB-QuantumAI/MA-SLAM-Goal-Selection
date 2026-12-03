"""Features of the reworked env (docs/large_scale/SPEC_LARGE_SCALE_ENV.md): map tiling, ids, local observations and masks, KNN / aux / comm, the fault
semantics of section 6 and the reward terms of section 8, each isolated in a small hand-built scene.

Scenes start from ``reset`` and then place agents and edit the known map directly; every derived quantity (masks,
planning map, KNN) follows the edits because the env validates its cache against the state on each use.
"""
import copy
import math
from collections import deque

import numpy as np
import pytest

from env import TEAM_SCALING_ELIGIBLE_TERMS, DecisionOutcome, MultiAgentExplorationEnv, RewardConfig
from sim2d.comm import CommConfig
from sim2d.faults import FaultConfig
from sim2d.relay_policy import AgentRole, GreedyCDSPolicy, NoOpRelayPolicy
from sim2d.kernels import crop_to_global, global_to_crop, ig_map_fast
from sim2d.maps import MapConfig, build_base_tile, build_map
from tests.legacy_env_reference import estimate_ig_map_numba

UNKNOWN, FREE, OCC = 0, 1, -1
W = 50


def flat(x, y, width=W):
    return y * width + x


def make_scene(positions, known=True, seed=0, **kw):
    """Env after reset with the agents moved to ``positions`` and, by default, the whole map known.

    With a fully known map the information gain is zero everywhere, so a mask is every reachable cell that holds no other
    agent; no cell is left to discover and the team term of the reward stays quiet.
    """
    positions = np.asarray(positions, dtype=np.int32).reshape(-1, 2)
    kw.setdefault("target_coverage", 2.0)
    env = MultiAgentExplorationEnv(num_agents=len(positions), **kw)
    env.reset(seed=seed)
    env.agent_positions[:] = positions
    if known:
        env.global_map[:] = np.where(env.gt_map == OCC, OCC, FREE)
    env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
    env.visit_counts.fill(0)
    return env


def blind_beyond(env, radius=5):
    """Forget everything farther than ``radius`` cells (Chebyshev) from every agent, so that frontier cells surround them
    and a local mask has several cells (with a fully known map a local mask is only the fallback cell)."""
    near = np.zeros(env.gt_map.shape, dtype=bool)
    for x, y in env.agent_positions:
        near[max(0, y - radius):y + radius + 1, max(0, x - radius):x + radius + 1] = True
    env.global_map[~near] = UNKNOWN
    env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
    return env


def stay(env):
    return [(int(x), int(y)) for x, y in env.agent_positions]


def state_info(env):
    return env._build_info(invalid_goals=0, collisions=0, new_free=0, new_obstacles=0)


def bfs(free, sources):
    """Distance from the nearest source over the boolean grid ``free`` (4-connected), ``inf`` where unreachable."""
    h, w = free.shape
    dist = np.full((h, w), np.inf)
    queue = deque()
    for x, y in sources:
        if free[y, x] and dist[y, x] == np.inf:
            dist[y, x] = 0.0
            queue.append((x, y))
    while queue:
        x, y = queue.popleft()
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < w and 0 <= ny < h and free[ny, nx] and dist[ny, nx] == np.inf:
                dist[ny, nx] = dist[y, x] + 1
                queue.append((nx, ny))
    return dist


# ---------------------------------------------------------------------------------------------------------------------
# construction: map, ids, validation, spawn
# ---------------------------------------------------------------------------------------------------------------------
def test_single_tile_is_the_legacy_map():
    env = MultiAgentExplorationEnv(num_agents=2)
    assert np.array_equal(env.gt_map, build_base_tile())
    assert env.gt_map.dtype == np.int8 and env.gt_map.shape == (30, 50)
    assert env._free_space_total == int(np.sum(env.gt_map != OCC))
    assert env.map_tiles == (1, 1)


def test_tiled_map_size_matches_build_map_and_is_fixed_across_resets():
    env = MultiAgentExplorationEnv(num_agents=4, map_tiles=(5, 5), obs_mode="local")
    assert (env.map_width, env.map_height) == (246, 146)   # neighbouring tiles share one border wall
    expected = build_map(tiles=(5, 5), config=MapConfig(), seed=0)
    assert np.array_equal(env.gt_map, expected.gt_map)
    assert env.map_report["shape"] == (146, 246) and env.map_report["components_after_repair"] == 1
    assert env._free_space_total == int(np.sum(expected.gt_map != OCC))
    before = env.gt_map.copy()
    env.reset(seed=1)
    env.reset(seed=2)
    assert np.array_equal(env.gt_map, before)  # the map does not depend on the episode seed


def test_map_config_seed_pins_the_map():
    cfg = MapConfig(tile_transform="flip", seed=3)
    a = MultiAgentExplorationEnv(num_agents=2, map_tiles=(2, 2), map_config=cfg, obs_mode="local")
    b = MultiAgentExplorationEnv(num_agents=2, map_tiles=(2, 2), map_config=MapConfig(tile_transform="flip", seed=3),
                                 obs_mode="local")
    c = MultiAgentExplorationEnv(num_agents=2, map_tiles=(2, 2), map_config=MapConfig(tile_transform="flip", seed=4),
                                 obs_mode="local")
    assert np.array_equal(a.gt_map, b.gt_map)
    assert not np.array_equal(a.gt_map, c.gt_map)


def test_explicit_map_size_must_match_the_tiles():
    assert MultiAgentExplorationEnv(num_agents=1, map_width=99, map_height=30, map_tiles=(2, 1)).map_width == 99
    for kwargs in (dict(map_width=51), dict(map_height=29), dict(map_width=50, map_tiles=(2, 1)),
                   dict(map_height=60, map_tiles=(1, 1))):
        with pytest.raises(ValueError):
            MultiAgentExplorationEnv(num_agents=1, **kwargs)


def test_map_build_errors_propagate():
    with pytest.raises(ValueError, match="cannot host"):
        MultiAgentExplorationEnv(num_agents=1, map_tiles=(2, 1), map_config=MapConfig(door_width=40))


@pytest.mark.parametrize("n", [0, -1, 129, 4.0, True, "4", None])
def test_bad_agent_counts_raise(n):
    with pytest.raises(ValueError):
        MultiAgentExplorationEnv(num_agents=n)


@pytest.mark.parametrize(
    "kwargs",
    [dict(obs_mode="global"), dict(neighbor_obs="near"), dict(execution_mode="hybrid"), dict(local_window=8),
     dict(local_window=0), dict(knn_k=0), dict(knn_radius=0.0), dict(map_tiles=(0, 1)), dict(map_tiles=(1,)),
     dict(map_tiles=(1.5, 1))],
)
def test_bad_options_raise(kwargs):
    with pytest.raises(ValueError):
        MultiAgentExplorationEnv(num_agents=2, **kwargs)


def test_execution_mode_selects_the_backend():
    """The kinematic backend is wired (tests/test_env_kinematic.py covers its behaviour); here only the selection."""
    env = MultiAgentExplorationEnv(num_agents=2, execution_mode="kinematic")
    assert env.execution_mode == "kinematic"
    env.reset(seed=0)
    env = MultiAgentExplorationEnv(num_agents=2, execution_mode="grid", execution_config={"x": 1})
    assert env.execution_mode == "grid" and env.execution_config == {"x": 1}
    with pytest.raises(ValueError):
        MultiAgentExplorationEnv(num_agents=2, execution_mode="dynamic")


def test_agent_ids_and_bounds():
    env = MultiAgentExplorationEnv(num_agents=128, map_tiles=(5, 5), obs_mode="local")
    assert env.agent_ids[0] == "agent_001" and env.agent_ids[-1] == "agent_128" and len(set(env.agent_ids)) == 128
    obs, info = env.reset(seed=0)
    assert info["agent_ids"] == env.agent_ids
    pos = env.agent_positions
    assert len({tuple(p) for p in pos}) == 128
    assert (pos[:, 0] >= 0).all() and (pos[:, 0] < 246).all() and (pos[:, 1] >= 0).all() and (pos[:, 1] < 146).all()
    assert (env.gt_map[pos[:, 1], pos[:, 0]] != OCC).all()
    assert obs.min() >= 0.0 and obs.max() <= 1.0
    assert env.observation_space.shape == (128, 5, 33, 33)
    assert env.action_space.nvec.shape == (128, 2) and (env.action_space.nvec == 33).all()


@pytest.mark.parametrize("spawn", ["random", "clustered"])
def test_spawn_does_not_depend_on_optional_features(spawn):
    """Spawn positions are drawn exactly as before, whatever else is switched on (own generators for the features)."""
    plain = MultiAgentExplorationEnv(num_agents=8, spawn_mode=spawn)
    rich = MultiAgentExplorationEnv(
        num_agents=8, spawn_mode=spawn, obs_mode="local", aux_obs=True, comm_config=CommConfig(enabled=True),
        fault_config=FaultConfig(enabled=True, shutdown_rate=0.01, actuator_rate=0.01),
    )
    plain.reset(seed=5)
    rich.reset(seed=5)
    assert np.array_equal(plain.agent_positions, rich.agent_positions)
    first = plain.agent_positions.copy()
    plain.reset(seed=6)
    if spawn == "random":
        assert not np.array_equal(first, plain.agent_positions)


@pytest.mark.parametrize("spawn", ["random", "clustered"])
def test_fault_generator_never_advances_the_spawn_stream(spawn):
    """The legacy stream of ``np_random`` (spawn draws) is untouched by an enabled fault config, so unseeded resets after
    the first one spawn exactly like a plain env, while the episodes' random faults still differ from each other."""
    faults = FaultConfig(enabled=True, shutdown_rate=0.05, actuator_rate=0.05, max_failed_fraction=1.0)
    plain = MultiAgentExplorationEnv(num_agents=8, spawn_mode=spawn, target_coverage=2.0)
    rich = MultiAgentExplorationEnv(num_agents=8, spawn_mode=spawn, fault_config=faults, target_coverage=2.0)
    plain.reset(seed=5)
    rich.reset(seed=5)
    episode_faults = []
    for _ in range(4):  # unseeded resets
        plain.reset()
        rich.reset()
        assert np.array_equal(plain.agent_positions, rich.agent_positions)
        assert plain.np_random.bit_generator.state == rich.np_random.bit_generator.state
        events = []
        for _ in range(6):
            _, _, _, _, info = rich.step(stay(rich))
            events.append([(e["agent_id"], e["kind"]) for e in info["fault_events"]])
        episode_faults.append(events)
    assert sum(len(step) for step in episode_faults[0]) > 0
    assert any(episode_faults[0] != later for later in episode_faults[1:])  # a fresh draw per episode, also for "clustered"

    # a seeded reset makes the whole episode, faults included, a function of the seed
    def episode(env, seed):
        env.reset(seed=seed)
        return [[(e["agent_id"], e["kind"]) for e in env.step(stay(env))[4]["fault_events"]] for _ in range(6)]

    assert episode(rich, 9) == episode(rich, 9)
    assert episode(rich, 9) != episode(rich, 10)


# ---------------------------------------------------------------------------------------------------------------------
# masks are computed once per state
# ---------------------------------------------------------------------------------------------------------------------
def test_masks_are_computed_once_per_step_and_shared_with_info():
    env = MultiAgentExplorationEnv(num_agents=4)
    calls = []
    original = env._compute_derived
    env._compute_derived = lambda status: (calls.append(1), original(status))[1]
    obs, info = env.reset(seed=0)
    assert len(calls) == 1
    rng = np.random.default_rng(0)
    for _ in range(3):
        acts = [(int(f) % W, int(f) // W) for f in (rng.choice(np.flatnonzero(m)) for m in info["action_mask"])]
        obs, r, te, tr, info = env.step(acts)
    assert len(calls) == 4  # reset + 3 steps, not twice per step as in the legacy env
    assert np.array_equal(env.get_action_masks(), info["action_mask"]) and len(calls) == 4
    info["action_mask"][:] = False  # a caller may scribble on what it got
    assert env.get_action_masks().any(axis=1).all()


def test_external_state_edits_are_seen():
    env = make_scene([(3, 3), (30, 20)])
    assert env.get_action_masks()[0].sum() > 100
    env.global_map[env.gt_map != OCC] = UNKNOWN
    env.global_map[3, 3] = FREE
    masks = env.get_action_masks()
    assert masks[0].sum() == 1 and masks[0, flat(3, 3)]  # the agent only knows its own cell now


def test_information_gain_is_exact_across_steps_resets_and_external_edits():
    """The env keeps the previous gain map and refreshes only the cells near changed ones; it must equal a full
    recomputation (and the legacy function on the base map) at every point, including after a reset and a manual edit."""
    env = MultiAgentExplorationEnv(num_agents=6, map_tiles=(2, 2), obs_mode="local", target_coverage=2.0)
    rng = np.random.default_rng(1)
    rays = max(16, env.lidar_rays // 2)
    for episode in range(2):
        obs, info = env.reset(seed=episode)
        for t in range(6):
            assert np.array_equal(env._estimate_ig_map(), ig_map_fast(env.global_map, env.lidar_radius, rays))
            scores = rng.random(info["action_mask"].shape)
            scores[~info["action_mask"]] = -1.0
            obs, r, te, tr, info = env.step(scores.argmax(axis=1))
            if t == 3:  # forget one block and invent another
                env.global_map[20:60, 30:90] = UNKNOWN
                env.global_map[100:110, 100:140] = FREE
    base = make_scene([(3, 3), (30, 20)])
    base.global_map[:, 25:] = UNKNOWN
    legacy = estimate_ig_map_numba(base.global_map, 50, 30, base.lidar_radius, max(16, base.lidar_rays // 2))
    assert np.array_equal(base._estimate_ig_map(), legacy)


def test_strict_moves_default_and_the_legacy_overlap():
    assert MultiAgentExplorationEnv(num_agents=2).strict_moves is True   # robots never share a cell, whatever the map
    assert MultiAgentExplorationEnv(num_agents=2, obs_mode="local").strict_moves is True
    assert MultiAgentExplorationEnv(num_agents=2, map_tiles=(2, 1)).strict_moves is True
    assert MultiAgentExplorationEnv(num_agents=2, strict_moves=False).strict_moves is False   # only to replay the recording
    assert MultiAgentExplorationEnv(num_agents=2, obs_mode="local", strict_moves=False).strict_moves is False
    with pytest.raises(ValueError):
        MultiAgentExplorationEnv(num_agents=2, strict_moves="yes")

    def overlap_steps(strict):
        env = MultiAgentExplorationEnv(num_agents=16, spawn_mode="clustered", strict_moves=strict)
        obs, info = env.reset(seed=1)
        rng = np.random.default_rng(1001)  # the scripted policy of the recording (n16_clustered, seed 1)
        steps = []
        for t in range(40):
            acts = [(int(f) % W, int(f) // W) for f in (rng.choice(np.flatnonzero(m)) for m in info["action_mask"])]
            obs, r, term, trunc, info = env.step(acts)
            if len({tuple(p) for p in env.agent_positions}) != 16:
                steps.append(t)
            if term or trunc:
                break
        return steps

    assert overlap_steps(False) == [2]  # the legacy resolver stacks two agents in the third step of the recorded run
    assert overlap_steps(None) == []    # the default (cascade) never does
    assert overlap_steps(True) == []


def test_failed_agent_switches_the_move_resolver_to_the_cascade():
    """A -> B -> C -> D with D staying: C is refused in the first passes, B is refused for it, and the legacy resolver still
    lets A into B's cell; the cascade refuses the whole queue. With the legacy resolver chosen explicitly, a failed
    agent anywhere still turns the cascade on; the default never uses the legacy resolver."""
    def chain(with_failed_agent, strict=False):
        env = make_scene([(3, 3), (4, 3), (5, 3), (6, 3), (30, 20)], strict_moves=strict)
        if with_failed_agent:
            env.inject_fault(4, "shutdown")
        paths = np.full((5, 2, 2), -1, dtype=np.int32)
        for i in range(3):
            paths[i] = [(3 + i, 3), (4 + i, 3)]
        path_len = np.array([2, 2, 2, 0, 0], dtype=np.int32)
        env._execute_decision(paths, path_len, np.zeros(5, dtype=np.float32))
        return env.agent_positions.copy()

    legacy = chain(False)
    assert legacy[0].tolist() == legacy[1].tolist() == [4, 3]  # two agents on one cell: the legacy quirk
    strict = chain(True)
    assert strict[:4].tolist() == [[3, 3], [4, 3], [5, 3], [6, 3]]  # the whole queue is refused, nobody moves
    default = chain(False, strict=None)
    assert default[:4].tolist() == [[3, 3], [4, 3], [5, 3], [6, 3]]  # the default refuses it without any failed agent


def test_execute_decision_is_the_single_backend_hook():
    """A replacement backend gets the planned paths and reports its outcome; everything around it stays in ``step``."""
    seen = {}

    class Frozen(MultiAgentExplorationEnv):
        def _execute_decision(self, paths, path_len, rewards):
            seen.update(paths=paths.copy(), path_len=path_len.copy(), rewards=rewards.copy(), dtype=rewards.dtype)
            n = self.num_agents
            return DecisionOutcome(np.zeros(n, np.int32), np.zeros(n, np.int32), np.zeros(n, np.float32))

    env = make_scene([(3, 3), (30, 3), (30, 20), (40, 10)])
    env.__class__ = Frozen  # the scene helper builds the base class; the hook is looked up on the instance's class
    env.inject_fault(3, "shutdown")
    start = env.agent_positions.copy()
    cfg = env.reward_config
    obs, r, term, trunc, info = env.step([(8, 3), (0, 0), (30, 20), (44, 10)])  # valid, invalid, stay, ignored (failed)
    assert seen["paths"].dtype == np.int32 and seen["paths"].ndim == 3 and seen["paths"].shape[::2] == (4, 2)
    assert seen["path_len"].dtype == np.int32 and seen["dtype"] == np.float32
    # 0 for an invalid goal or a failed agent, 1 (the start cell only) for a valid goal on the agent's own cell
    assert seen["path_len"][0] == 6 and seen["path_len"].tolist()[1:] == [0, 1, 0]
    assert seen["paths"][0, :6].tolist() == [[x, 3] for x in range(3, 9)]  # start first, (x, y) cells
    # the hook saw the decision-level terms only: step penalty, invalid goal, path length, frontier utility
    assert seen["rewards"][1] == pytest.approx(cfg.step_penalty + cfg.invalid_goal_penalty)
    assert np.array_equal(env.agent_positions, start)  # this backend moved nobody
    assert info["collisions"] == 0 and info["invalid_goals"] == 1 and r[3] == 0.0
    assert r[0] < 0.0 and r[1] < r[0]  # nobody moved: the no-progress penalty lands on everybody


# ---------------------------------------------------------------------------------------------------------------------
# local observation, masks and action decoding
# ---------------------------------------------------------------------------------------------------------------------
def test_local_obs_is_the_crop_of_the_map_obs():
    em = MultiAgentExplorationEnv(num_agents=6, spawn_mode="clustered", obs_mode="map")
    el = MultiAgentExplorationEnv(num_agents=6, spawn_mode="clustered", obs_mode="local", local_window=9)
    for seed in (1, 2):
        om, _ = em.reset(seed=seed)
        ol, il = el.reset(seed=seed)
        assert ol.shape == (6, 5, 9, 9) and il["action_mask"].shape == (6, 81)
        half = 4
        for i in range(6):
            x, y = em.agent_positions[i]
            padded = np.zeros((5, 30 + 2 * half, 50 + 2 * half), dtype=np.float32)
            padded[0] = 1.0  # outside the map counts as an obstacle
            padded[:, half:half + 30, half:half + 50] = om[i]
            assert np.array_equal(padded[:, y:y + 9, x:x + 9], ol[i])
        assert ol[:, 2, 4, 4].min() == 1.0 and ol[:, 2].sum() == 6  # the agent sits at the centre
        assert np.array_equal(ol[:, 4, 0, 0], em.reset(seed=seed)[0][:, 4, 0, 0])


def test_local_action_decode_round_trip_including_border_agents():
    corners = [(1, 1), (48, 1), (1, 28), (48, 28), (25, 15)]
    env = blind_beyond(make_scene(corners, obs_mode="local", local_window=9))
    w, half = 9, 4
    masks = env.get_action_masks()
    assert masks.shape == (5, 81)
    for i, pos in enumerate(corners):
        cells = np.flatnonzero(masks[i])
        assert cells.size > 1
        gx, gy = crop_to_global(pos, cells, w)
        assert (gx >= 0).all() and (gx < 50).all() and (gy >= 0).all() and (gy < 30).all()  # never off the map
        assert (env.gt_map[gy, gx] != OCC).all()
        back = global_to_crop(pos, np.stack([gx, gy], axis=1), w)
        assert np.array_equal(back, cells)  # the decode is inverted by global_to_crop
    # the env decodes flat indices and (cx, cy) pairs to the same global goal
    acts_flat = np.array([int(np.flatnonzero(m)[0]) for m in masks])
    goals_flat, mask_idx, ok = env._decode_actions(acts_flat)
    goals_pair, mask_idx2, ok2 = env._decode_actions([(a % w, a // w) for a in acts_flat])
    assert ok.all() and ok2.all() and np.array_equal(mask_idx, acts_flat) and np.array_equal(mask_idx2, acts_flat)
    for i, pos in enumerate(corners):
        assert tuple(goals_flat[i]) == crop_to_global(pos, int(acts_flat[i]), w) == tuple(goals_pair[i])
    _, _, ok3 = env._decode_actions([81, -1, (9, 0), (0, 9), (4, 4)])
    assert ok3.tolist() == [False, False, False, False, True]


def test_local_step_moves_agents_to_the_decoded_goal():
    env = blind_beyond(make_scene([(10, 3), (30, 3)], obs_mode="local", local_window=9, max_travel_per_decision=8))
    # crop cell (cx, cy) = (6, 4): 2 cells to the right of the agent, same row
    obs, r, term, trunc, info = env.step([4 * 9 + 6, 4 * 9 + 6])
    assert info["invalid_goals"] == 0 and info["collisions"] == 0
    assert env.agent_positions.tolist() == [[12, 3], [32, 3]]
    # indices outside the crop are invalid goals: the agents stay
    obs, r, term, trunc, info = env.step([81, -1])
    assert info["invalid_goals"] == 2 and env.agent_positions.tolist() == [[12, 3], [32, 3]]


def _ref_local_masks(env):
    """Masks of docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 4 written out with plain Python loops."""
    w, half = env.local_window, env.local_window // 2
    h_map, w_map = env.map_height, env.map_width
    planning = env.global_map.copy()
    planning[env.dyn_occupied] = OCC
    ig = estimate_ig_map_numba(env.global_map, w_map, h_map, env.lidar_radius, max(16, env.lidar_rays // 2))
    free = planning == FREE
    frontier = free & (ig >= env.frontier_min_gain)
    flow = bfs(free, [(x, y) for y, x in zip(*np.nonzero(frontier))])
    pos = [tuple(int(v) for v in p) for p in env.agent_positions]
    out = np.zeros((env.num_agents, w * w), dtype=bool)
    for i, (px, py) in enumerate(pos):
        window_free = np.zeros_like(free)
        window_free[max(0, py - half):py + half + 1, max(0, px - half):px + half + 1] = True
        reach = bfs(free & window_free, [(px, py)]) < np.inf
        others = {p for j, p in enumerate(pos) if j != i and p != (px, py)}
        primary, best, best_val = [], None, np.inf
        for cy in range(w):
            for cx in range(w):
                gx, gy = px + cx - half, py + cy - half
                if not (0 <= gx < w_map and 0 <= gy < h_map) or not reach[gy, gx] or (gx, gy) in others:
                    continue
                if ig[gy, gx] >= env.frontier_min_gain:
                    primary.append(cy * w + cx)
                if flow[gy, gx] < best_val:
                    best, best_val = cy * w + cx, flow[gy, gx]
        if primary:
            out[i, primary] = True
        elif best is not None and best_val < flow[py, px]:
            out[i, best] = True
        else:
            out[i, half * w + half] = True
    return out


@pytest.mark.parametrize("n,spawn,window", [(1, "random", 9), (4, "random", 9), (12, "clustered", 15)])
def test_local_masks_match_a_plain_python_reference(n, spawn, window):
    env = MultiAgentExplorationEnv(num_agents=n, obs_mode="local", local_window=window, spawn_mode=spawn,
                                   target_coverage=2.0)
    obs, info = env.reset(seed=3)
    rng = np.random.default_rng(3)
    for _ in range(8):
        assert np.array_equal(info["action_mask"], _ref_local_masks(env))
        acts = [int(rng.choice(np.flatnonzero(m))) for m in info["action_mask"]]
        obs, r, te, tr, info = env.step(acts)
        assert info["invalid_goals"] == 0  # every mask cell is a legal goal


def test_local_mask_fallback_walks_toward_the_far_frontier_and_ends_on_the_own_cell():
    # only the far east of the map is unexplored; the agent sits in the west, window 9: no gain inside the crop
    env = make_scene([(5, 3)], obs_mode="local", local_window=9)
    env.global_map[:, 30:] = UNKNOWN
    mask = env.get_action_masks()[0]
    assert np.array_equal(env.get_action_masks(), _ref_local_masks(env))
    assert mask.sum() == 1  # a single cell of the crop
    cx, cy = int(np.flatnonzero(mask)[0]) % 9, int(np.flatnonzero(mask)[0]) // 9
    target = (5 + cx - 4, 3 + cy - 4)
    planning = env.global_map.copy()
    frontier = (env._estimate_ig_map() >= 1) & (planning == FREE)
    flow = bfs(planning == FREE, [(x, y) for y, x in zip(*np.nonzero(frontier))])
    assert flow[target[1], target[0]] < flow[3, 5]  # strictly closer to a frontier than the agent is
    # fully explored: nothing to go to, the mask is the own cell
    full = make_scene([(5, 3)], obs_mode="local", local_window=9)
    m = full.get_action_masks()[0]
    assert m.sum() == 1 and m[4 * 9 + 4]


def test_local_masks_exclude_other_agents_cells():
    # radius 2: the unknown region starts right behind the agents, so the neighbours' own cells have gain > 0
    env = blind_beyond(make_scene([(10, 3), (11, 3), (10, 4)], obs_mode="local", local_window=9), radius=2)
    ig = env._estimate_ig_map()
    masks = env.get_action_masks()
    for i, pos in enumerate(env.agent_positions):
        assert masks[i].sum() > 5
        for j, other in enumerate(env.agent_positions):
            if i != j:
                assert ig[other[1], other[0]] >= 1  # it would be a candidate if agents were not excluded
                assert not masks[i, global_to_crop(pos, other, 9)]


def test_local_window_larger_than_the_map_and_border_handling():
    env = MultiAgentExplorationEnv(num_agents=4, obs_mode="local", local_window=41, spawn_mode="clustered",
                                   target_coverage=2.0)  # 41 > 30 rows
    obs, info = env.reset(seed=2)
    rng = np.random.default_rng(2)
    for _ in range(5):
        assert obs.shape == (4, 5, 41, 41)
        assert np.array_equal(info["action_mask"], _ref_local_masks(env))
        obs, r, te, tr, info = env.step([int(rng.choice(np.flatnonzero(m))) for m in info["action_mask"]])
        assert info["invalid_goals"] == 0


# ---------------------------------------------------------------------------------------------------------------------
# KNN, aux vector, neighbour channel, comm
# ---------------------------------------------------------------------------------------------------------------------
KNN_SCENE = [(42, 10), (44, 10), (42, 14), (47, 10), (2, 25)]


def test_neighbor_channel_all_vs_knn_in_map_mode():
    env_all = make_scene(KNN_SCENE, neighbor_obs="all")
    env_knn = make_scene(KNN_SCENE, neighbor_obs="knn", knn_k=2, knn_radius=6.0)
    ch_all = env_all._get_obs()[:, 3]
    ch_knn = env_knn._get_obs()[:, 3]
    a_cells = {(x, y) for y, x in zip(*np.nonzero(ch_all[0]))}
    assert a_cells == {(44, 10), (42, 14), (47, 10), (2, 25)}
    k_cells = {(x, y) for y, x in zip(*np.nonzero(ch_knn[0]))}
    assert k_cells == {(44, 10), (42, 14)}  # the two nearest inside radius 6; (47, 10) is the third, (2, 25) too far
    assert ch_knn[4].sum() == 0  # the far agent has no neighbour
    assert ch_all[0, 10, 42] == 0 and ch_all[:, 10, 44].sum() == 4  # never itself, everybody else sees it


def test_neighbor_channel_knn_in_local_mode_and_window_limit():
    env = make_scene(KNN_SCENE, obs_mode="local", local_window=13, neighbor_obs="knn", knn_k=2, knn_radius=6.0)
    ch = env._get_obs()[:, 3]
    assert {(cx - 6 + 42, cy - 6 + 10) for cy, cx in zip(*np.nonzero(ch[0]))} == {(44, 10), (42, 14)}
    env_all = make_scene(KNN_SCENE, obs_mode="local", local_window=13, neighbor_obs="all")
    ch_all = env_all._get_obs()[:, 3]
    assert {(cx - 6 + 42, cy - 6 + 10) for cy, cx in zip(*np.nonzero(ch_all[0]))} == {(44, 10), (42, 14), (47, 10)}


def test_knn_features_and_aux_layout():
    env = make_scene(KNN_SCENE, aux_obs=True, knn_k=3, knn_radius=10.0)
    assert env.knn_k == 3 and env.knn_radius == 10.0 and env.aux_dim == 3 * 5 + 6
    info = state_info(env)
    knn, aux = info["knn"], info["aux"]
    assert knn.shape == (5, 3, 5) and knn.dtype == np.float32 and aux.shape == (5, 21) and aux.dtype == np.float32
    # agent 0 at (42, 10): neighbours by distance are (44, 10) d=2, (42, 14) d=4, (47, 10) d=5
    np.testing.assert_allclose(knn[0, 0], [0.2, 0.0, 0.2, 0.0, 1.0], atol=1e-6)
    np.testing.assert_allclose(knn[0, 1], [0.0, 0.4, 0.4, 0.0, 1.0], atol=1e-6)
    np.testing.assert_allclose(knn[0, 2], [0.5, 0.0, 0.5, 0.0, 1.0], atol=1e-6)
    assert not knn[4].any()  # nobody within 10 cells of (2, 25): padded with zeros, valid = 0
    assert np.array_equal(aux[:, :15], knn.reshape(5, 15))
    assert np.array_equal(aux[:, 15:18], np.tile([1.0, 0.0, 0.0], (5, 1)))  # all ACTIVE
    # default: no aux without the flag
    plain = make_scene(KNN_SCENE)
    assert "aux" not in state_info(plain) and plain.aux_dim == 0


def test_aux_frontier_hint_points_along_the_shortest_route():
    env = make_scene([(5, 3), (12, 20)], aux_obs=True, knn_k=2)
    env.global_map[:, 30:] = UNKNOWN
    info = state_info(env)
    planning = env.global_map.copy()
    frontier = (env._estimate_ig_map() >= env.frontier_min_gain) & (planning == FREE)
    flow = bfs(planning == FREE, [(x, y) for y, x in zip(*np.nonzero(frontier))])
    diag = float(np.hypot(50, 30))
    for i, (x, y) in enumerate(env.agent_positions):
        hint = info["aux"][i, -3:]
        assert np.isclose(hint[2], min(flow[y, x] / diag, 1.0), atol=1e-6)
        dx, dy = hint[0], hint[1]
        assert abs(dx) + abs(dy) == 1.0  # a unit step along one axis
        assert flow[int(y + dy), int(x + dx)] == flow[y, x] - 1  # and it descends the flow field
    # fully explored map: no frontier, zero direction and the largest distance value
    done = make_scene([(5, 3), (12, 20)], aux_obs=True, knn_k=2)
    hint = state_info(done)["aux"][:, -3:]
    assert np.array_equal(hint, np.tile([0.0, 0.0, 1.0], (2, 1)))


def test_frontier_flow_field_does_not_lead_through_a_wreck():
    env = make_scene([(3, 3), (10, 3)], aux_obs=True, knn_k=2, obs_mode="local", local_window=9)
    for y in (2, 4):  # a one-cell-wide corridor along row 3
        env.gt_map[y, 2:49] = OCC
        env.global_map[y, 2:49] = OCC
    env.global_map[3, 30:] = UNKNOWN  # the only frontier is at the far end of the corridor
    before = state_info(env)["aux"][0, -3:]
    assert before[0] == 1.0 and before[1] == 0.0 and 0.0 < before[2] < 1.0  # walk east, frontier ~ 25 cells away
    assert env.get_action_masks()[0].sum() == 1 and env.get_action_masks()[0, 4 * 9 + 8]  # the crop cell farthest east
    env.inject_fault(1, "shutdown")  # the wreck plugs the corridor: no frontier can be reached any more
    after = state_info(env)["aux"][0, -3:]
    assert after.tolist() == [0.0, 0.0, 1.0]
    assert env.get_action_masks()[0].sum() == 1 and env.get_action_masks()[0, 4 * 9 + 4]  # stay put


def test_comm_metrics_and_knn_respect_components():
    pos = [(10, 3), (20, 3), (30, 3), (12, 20)]
    env = make_scene(pos, comm_config=CommConfig(enabled=True, comm_range=12.0), aux_obs=True, knn_k=3, knn_radius=25.0)
    comm = state_info(env)["comm"]
    assert set(comm) == {"num_components", "largest_fraction", "isolated_ids", "relay_ids"}
    assert comm["num_components"] == 2 and comm["isolated_ids"] == ["agent_004"] and comm["relay_ids"] == []
    assert comm["largest_fraction"] == pytest.approx(0.75)
    knn = state_info(env)["knn"]
    # agent 0 has (12, 20) at distance 17 < 25 but in another component: it must not be a neighbour
    assert knn[0, :, 4].tolist() == [1.0, 1.0, 0.0]
    assert knn[3].sum() == 0
    # the middle agent loses its actuators: still a node, so it relays the two ends (already connected here);
    # switching it off cuts the chain
    assert env.inject_fault(1, "actuator")["kind"] == "ACTUATOR_FAILED"
    info = state_info(env)
    assert info["comm"]["relay_ids"] == ["agent_002"] and info["comm"]["num_components"] == 2
    assert info["knn"][0, 0, 3] == 1.0  # the failed neighbour is flagged as a relay
    env.inject_fault(1, "shutdown")
    info = state_info(env)
    assert info["comm"]["num_components"] == 3 and info["comm"]["isolated_ids"] == ["agent_001", "agent_003", "agent_004"]


def test_comm_disabled_means_a_complete_graph_and_no_metrics():
    env = make_scene([(10, 3), (20, 3), (12, 20)], aux_obs=True, knn_k=2, knn_radius=25.0)
    info = state_info(env)
    assert "comm" not in info
    assert info["knn"][0, :, 4].tolist() == [1.0, 1.0]  # (20, 3) at 10 and (12, 20) at 17, both inside radius 25


# ---------------------------------------------------------------------------------------------------------------------
# relay policy (docs/large_scale/SPEC_QUANTUM_MESH_INTEGRATION.md stage 1: observation only)
# ---------------------------------------------------------------------------------------------------------------------
def test_relay_policy_none_by_default_means_no_agent_role_key():
    env = make_scene([(10, 3), (20, 3), (12, 20)])
    assert "agent_role" not in state_info(env)


def test_no_op_relay_policy_reports_only_the_hardware_relay():
    env = make_scene([(10, 3), (20, 3), (12, 20)], comm_config=CommConfig(enabled=True, comm_range=12.0),
                      relay_policy=NoOpRelayPolicy())
    env.inject_fault(1, "actuator")
    info = state_info(env)
    assert info["agent_role"].dtype == np.int8
    assert info["agent_role"].tolist() == [AgentRole.NORMAL, AgentRole.RELAY, AgentRole.NORMAL]


def test_greedy_cds_relay_policy_adds_active_relays_without_touching_masks():
    pos = [(10, 3), (20, 3), (30, 3), (12, 20)]  # agent_004 is its own isolated component (see comm test above)
    comm_config = CommConfig(enabled=True, comm_range=12.0)
    baseline = state_info(make_scene(pos, comm_config=comm_config))
    env = make_scene(pos, comm_config=comm_config, relay_policy=GreedyCDSPolicy())
    info = state_info(env)
    # stage 1 is observation-only: masks (and therefore what the agent can do) are untouched by the policy
    assert np.array_equal(info["action_mask"], baseline["action_mask"])
    assert info["agent_role"].tolist() == [AgentRole.NORMAL, AgentRole.RELAY, AgentRole.NORMAL, AgentRole.NORMAL]


# ---------------------------------------------------------------------------------------------------------------------
# RELAY role cost/bonus (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md section 3, P0-P2)
# ---------------------------------------------------------------------------------------------------------------------
def test_relay_bonus_and_exploration_scale_default_to_a_no_op():
    pos = [(10, 3), (20, 3), (12, 20)]
    comm_config = CommConfig(enabled=True, comm_range=12.0)
    plain = make_scene(pos, reward_config=RewardConfig())
    relay_aware = make_scene(pos, comm_config=comm_config, relay_policy=NoOpRelayPolicy(), reward_config=RewardConfig())
    goals = [(x, y) for x, y in pos]
    _, r0, *_ = plain.step(goals)
    _, r1, *_ = relay_aware.step(goals)
    assert np.array_equal(r0, r1)  # default coef/scale never even look at agent_role


def test_relay_bonus_coef_pays_only_relay_role_agents():
    # a policy-assigned ACTIVE relay, not a forced ACTUATOR_FAILED one: an agent that was already down for the whole
    # decision has its entire reward zeroed by the failed_at_start rule below, relay_bonus_coef included, so it can't
    # show this term in isolation.
    pos = [(10, 3), (20, 3), (12, 20)]
    comm_config = CommConfig(enabled=True, comm_range=12.0)

    def run(coef):
        env = make_scene(pos, comm_config=comm_config, relay_policy=GreedyCDSPolicy(),
                          reward_config=RewardConfig(relay_bonus_coef=coef))
        return env.step(pos)  # every agent just stays put

    _, r0, *_ = run(0.0)
    _, r1, _, _, info = run(2.0)

    relay = int(np.flatnonzero(info["agent_role"] == AgentRole.RELAY)[0])
    others = [i for i in range(len(pos)) if i != relay]
    assert r1[relay] - r0[relay] == pytest.approx(2.0, abs=1e-6)  # only the relay-role agent gets the bonus
    for i in others:
        assert r1[i] == pytest.approx(r0[i], abs=1e-6)


def test_relay_exploration_scale_shrinks_frontier_reward_for_the_relay_role_agent_only():
    pos = [(20, 3), (24, 3)]
    comm_config = CommConfig(enabled=True, comm_range=12.0)

    def run(scale):
        env = make_scene(pos, comm_config=comm_config, relay_policy=GreedyCDSPolicy(),
                          reward_config=RewardConfig(frontier_utility_coef=0.1, relay_exploration_scale=scale))
        env.global_map[:] = UNKNOWN
        env.global_map[3, 18:31] = FREE  # a known corridor to walk on, everything around it unknown (nonzero ig)
        env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
        return env.step([(22, 3), (26, 3)])

    _, r_full, _, _, info = run(1.0)
    _, r_zero, *_ = run(0.0)
    relay = int(np.flatnonzero(info["agent_role"] == AgentRole.RELAY)[0])
    other = 1 - relay
    assert r_zero[relay] < r_full[relay]  # the relay-role agent lost its frontier reward
    assert r_zero[other] == pytest.approx(r_full[other], abs=1e-6)  # the other agent is untouched


def test_relay_exploration_scale_is_validated():
    with pytest.raises(ValueError):
        RewardConfig(relay_exploration_scale=1.5)
    with pytest.raises(ValueError):
        RewardConfig(relay_exploration_scale=-0.1)


# ---------------------------------------------------------------------------------------------------------------------
# faults
# ---------------------------------------------------------------------------------------------------------------------
def test_inject_fault_by_index_and_by_id_and_without_config():
    a = make_scene([(3, 3), (6, 3), (30, 20)])
    b = make_scene([(3, 3), (6, 3), (30, 20)], fault_config=FaultConfig(enabled=False))
    ev_a = a.inject_fault(1, "shutdown")
    ev_b = b.inject_fault("agent_002", "shutdown")
    assert ev_a["agent_id"] == ev_b["agent_id"] == "agent_002" and ev_a["kind"] == "SHUTDOWN" and ev_a["cause"] == "manual"
    assert a.agent_status.tolist() == b.agent_status.tolist() == [0, 2, 0]
    assert np.array_equal(a.dyn_occupied, b.dyn_occupied) and a.dyn_occupied[3, 6] and a.dyn_occupied.sum() == 1
    assert a.inject_fault(1, "shutdown") is None  # nothing changed
    assert a.inject_fault(1, "actuator") is None  # never reverts
    c = make_scene([(3, 3), (6, 3)])
    assert c.inject_fault(0, "actuator") is not None
    assert c.inject_fault(0, "shutdown")["kind"] == "SHUTDOWN"  # escalation is allowed
    for bad in ("agent_009", "agent_000", 5, -1, "nope"):
        with pytest.raises(ValueError):
            c.inject_fault(bad, "shutdown")
    with pytest.raises(ValueError):
        c.inject_fault(1, "melt")
    # a scheduled fault of a config that is not enabled never fires
    d = make_scene([(3, 3), (6, 3)], fault_config=FaultConfig(enabled=False, schedule=[(0, 0, "shutdown")]))
    d.step(stay(d))
    assert d.agent_status.tolist() == [0, 0]


def test_injected_faults_are_reported_in_the_next_step_and_reset_clears_them():
    env = make_scene([(3, 3), (6, 3), (30, 20)])
    version = env.dyn_version
    env.inject_fault(2, "actuator")
    assert env.dyn_version == version + 1
    obs, r, term, trunc, info = env.step(stay(env))
    assert [e["agent_id"] for e in info["fault_events"]] == ["agent_003"]
    assert set(info["fault_events"][0]) >= {"step", "agent_id", "kind", "cause"}
    assert info["fault_counts"] == {"ACTIVE": 2, "ACTUATOR_FAILED": 1, "SHUTDOWN": 0}
    assert info["agent_status"].tolist() == [0, 0, 1] and info["agent_active"].tolist() == [True, True, False]
    obs, r, term, trunc, info = env.step(stay(env))
    assert info["fault_events"] == []
    version = env.dyn_version
    env.reset(seed=0)
    assert env.agent_status.tolist() == [0, 0, 0] and not env.dyn_occupied.any() and env.dyn_version == version + 1


def test_shutdown_agent_is_an_obstacle_for_the_others_but_not_for_coverage():
    env = make_scene([(3, 3), (6, 3), (30, 20)])
    before = state_info(env)
    env.inject_fault("agent_002", "shutdown")
    obs = env._get_obs()
    info = state_info(env)
    assert obs[0, 0, 3, 6] == 1.0 and obs[0, 1, 3, 6] == 0.0  # obstacle, not free space, in the other agents' view
    assert obs[2, 0, 3, 6] == 1.0
    assert obs[0, 3, 3, 6] == 0.0 and obs[0, 3, 20, 30] == 1.0  # a wreck is not a neighbour, the live agent is
    assert env.global_map[3, 6] == FREE  # the known map, and hence coverage, is untouched
    assert info["coverage"] == before["coverage"] and info["explored_free"] == before["explored_free"]
    masks = info["action_mask"]
    assert not masks[0, flat(6, 3)] and not masks[2, flat(6, 3)]
    assert masks[1].tolist() == [i == flat(6, 3) for i in range(1500)]  # the failed agent: own cell only
    # the local crop shows the same picture
    loc = make_scene([(3, 3), (6, 3), (30, 20)], obs_mode="local", local_window=9)
    loc.inject_fault(1, "shutdown")
    lo = loc._get_obs()
    assert lo[0, 0, 4, 4 + 3] == 1.0 and lo[0, 1, 4, 4 + 3] == 0.0 and lo[0, 3].sum() == 0.0


def test_paths_and_masks_route_around_a_shutdown_agent():
    env = make_scene([(3, 3), (6, 3), (30, 20)], max_travel_per_decision=12)
    assert len(env._a_star((3, 3), (9, 3))) == 7  # straight through (6, 3)
    env.inject_fault(1, "shutdown")
    path = env._a_star((3, 3), (9, 3))
    assert (6, 3) not in path and len(path) == 9 and path[0] == (3, 3) and path[-1] == (9, 3)
    obs, r, term, trunc, info = env.step([(9, 3), (6, 3), (30, 20)])
    assert env.agent_positions[0].tolist() == [9, 3] and info["collisions"] == 0 and info["invalid_goals"] == 0
    assert env.agent_positions[1].tolist() == [6, 3]

    # in a one-cell-wide corridor the wreck cuts off everything behind it
    corridor = make_scene([(3, 3), (10, 3), (30, 20)])
    for y in (2, 4):
        corridor.gt_map[y, 2:49] = OCC
        corridor.global_map[y, 2:49] = OCC
    assert corridor.get_action_masks()[0, flat(15, 3)]
    corridor.inject_fault(1, "shutdown")
    behind = corridor.get_action_masks()[0]
    assert behind[flat(9, 3)] and not behind[flat(11, 3)] and not behind[flat(15, 3)]


def test_actuator_failed_agent_keeps_sensing_but_never_moves():
    env = make_scene([(20, 3), (35, 3), (5, 20)], aux_obs=True, knn_k=3, knn_radius=25.0, neighbor_obs="knn")
    for cell in ((22, 3), (23, 3), (21, 4)):
        env.global_map[cell[1], cell[0]] = UNKNOWN  # something for the lidar of agent 0 to find
    env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
    env.inject_fault(0, "actuator")
    masks = env.get_action_masks()  # the hole is a frontier: the healthy agents may only pick cells around it
    goals = [(int(np.flatnonzero(masks[i])[0]) % W, int(np.flatnonzero(masks[i])[0]) // W) for i in (1, 2)]
    obs, r, term, trunc, info = env.step([(30, 3), goals[0], goals[1]])  # (30, 3) is not in the failed agent's mask
    assert env.agent_positions[0].tolist() == [20, 3]  # the goal was ignored
    assert env.global_map[3, 22] == FREE and env.global_map[3, 23] == FREE and env.global_map[4, 21] == FREE
    assert info["new_free"] == 3 and r[0] == 0.0 and info["invalid_goals"] == 0
    # others see it as a relay neighbour and as an occupied cell
    knn = info["knn"]
    assert knn[1, 0, 3] == 1.0 and knn[1, 0, 4] == 1.0  # nearest neighbour of agent 1 is the failed agent 0
    assert obs[1, 0, 3, 20] == 1.0 and obs[1, 3, 3, 20] == 1.0
    assert info["aux"][0, 3 * 5 + 1] == 1.0  # its own status one-hot says ACTUATOR_FAILED
    assert info["action_mask"][0].sum() == 1 and info["action_mask"][0, flat(20, 3)]


def test_shutdown_agent_does_not_sense_or_communicate():
    env = make_scene([(20, 3), (35, 3), (26, 3)], aux_obs=True, knn_k=3, knn_radius=25.0,
                     comm_config=CommConfig(enabled=True, comm_range=30.0))
    for cell in ((22, 3), (23, 3)):
        env.global_map[cell[1], cell[0]] = UNKNOWN
    env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
    env.inject_fault(0, "shutdown")
    obs, r, term, trunc, info = env.step([(20, 3), (35, 3), (26, 3)])
    assert env.global_map[3, 22] == UNKNOWN and env.global_map[3, 23] == UNKNOWN and info["new_free"] == 0
    assert not info["knn"][0].any()  # it hears nobody ...
    assert 0.0 in info["knn"][2, :, 4] and info["knn"][2, 0, 3] == 0.0  # ... nobody hears it: agent 2 sees only agent 1
    assert (info["knn"][2, :, 4] == 1.0).sum() == 1
    assert info["comm"]["num_components"] == 1 and "agent_001" not in info["comm"]["isolated_ids"]
    assert info["aux"][0, 3 * 5 + 2] == 1.0  # SHUTDOWN one-hot


def test_failed_agents_ignore_actions_earn_nothing_and_are_not_counted_invalid():
    env = make_scene([(3, 3), (6, 3), (30, 20), (40, 10)])
    env.inject_fault(0, "actuator")
    env.inject_fault(1, "shutdown")
    # agents 0 and 1 get nonsense; agent 2 a valid goal, agent 3 an invalid one
    obs, r, term, trunc, info = env.step([(999, 999), (-5, 3), (33, 20), (0, 0)])
    assert r[0] == 0.0 and r[1] == 0.0
    assert info["invalid_goals"] == 1  # only agent 3
    assert env.agent_positions[:2].tolist() == [[3, 3], [6, 3]]
    assert env.agent_positions[2].tolist() == [33, 20]
    assert r[2] != 0.0 and r[3] < r[2]


def test_shutdown_penalty_is_paid_by_the_agent_that_goes_down():
    cfg = RewardConfig(shutdown_penalty=-2.0)
    env = make_scene([(3, 3), (30, 20), (40, 10)], reward_config=cfg,
                     fault_config=FaultConfig(enabled=True, schedule=[(0, 1, "shutdown")]))
    obs, r, term, trunc, info = env.step(stay(env))
    assert r[1] == pytest.approx(-2.0)  # nothing else: a failed agent earns 0
    base = make_scene([(3, 3), (30, 20), (40, 10)], fault_config=FaultConfig(enabled=True, schedule=[(0, 1, "shutdown")]))
    _, r0, *_ = base.step(stay(base))
    np.testing.assert_allclose(r[[0, 2]], r0[[0, 2]], atol=1e-6)
    _, r1, *_ = env.step(stay(env))
    assert r1[1] == 0.0  # only once


def test_scheduled_faults_fire_at_the_start_of_the_named_step():
    cfg = FaultConfig(enabled=True, schedule=[(0, 1, "shutdown"), (2, 0, "actuator")])
    env = make_scene([(3, 3), (6, 3), (30, 20)], fault_config=cfg)
    seen = []
    for _ in range(4):
        obs, r, term, trunc, info = env.step([(int(x), int(y)) for x, y in env.agent_positions])
        seen.append(([e["agent_id"] for e in info["fault_events"]], info["agent_status"].tolist(), info["step_count"]))
    assert seen[0] == (["agent_002"], [0, 2, 0], 1)  # entry 0 hits the first step
    assert seen[1][0] == [] and seen[1][1] == [0, 2, 0]
    assert seen[2] == (["agent_001"], [1, 2, 0], 3)
    assert seen[3][0] == [] and seen[3][1] == [1, 2, 0]
    assert env.dyn_occupied.sum() == 2


def test_random_faults_are_deterministic_per_seed_and_capped():
    cfg = FaultConfig(enabled=True, shutdown_rate=0.04, actuator_rate=0.04, max_failed_fraction=0.25)

    def run(seed, steps=25):
        env = MultiAgentExplorationEnv(num_agents=16, fault_config=cfg, target_coverage=2.0)
        obs, info = env.reset(seed=seed)
        rng = np.random.default_rng(seed)
        events, failed, rewards = [], [], []
        for _ in range(steps):
            acts = [(int(f) % W, int(f) // W) for f in (rng.choice(np.flatnonzero(m)) for m in info["action_mask"])]
            obs, r, te, tr, info = env.step(acts)
            events.append([(e["agent_id"], e["kind"], e["cause"]) for e in info["fault_events"]])
            failed.append(int((~info["agent_active"]).sum()))
            rewards.append(r.copy())
        return events, failed, np.asarray(rewards), env.agent_positions.copy()

    e1, f1, r1, p1 = run(0)
    e2, f2, r2, p2 = run(0)
    assert e1 == e2 and f1 == f2 and np.array_equal(r1, r2) and np.array_equal(p1, p2)
    e3, f3, _, _ = run(1)
    assert e1 != e3
    assert max(f1) <= 4 and max(f3) <= 4  # floor(0.25 * 16)
    assert sum(len(e) for e in e1) >= 1 and all(c == "random" for es in e1 for _, _, c in es)


def test_hazard_growth_reaches_step_random_via_max_episode_steps():
    n = 20
    flat_cfg = FaultConfig(enabled=True, shutdown_rate=0.1, max_failed_fraction=1.0, protect_last_active=False)
    grown_cfg = FaultConfig(enabled=True, shutdown_rate=0.1, hazard_growth=1.0, max_failed_fraction=1.0,
                             protect_last_active=False)
    env_flat = MultiAgentExplorationEnv(num_agents=n, fault_config=flat_cfg, max_episode_steps=50, target_coverage=2.0)
    env_flat.reset(seed=0)
    env_grown = MultiAgentExplorationEnv(num_agents=n, fault_config=grown_cfg, max_episode_steps=50, target_coverage=2.0)
    env_grown.reset(seed=0)
    # snapshot each injector's actual post-reset rng stream (fault_config differs, so `_fork_fault_rng`'s derivation
    # -- forked from np_random, not literally seeded 0 -- lands each env on its own stream; a fresh independent
    # default_rng(0) would not reproduce it) before consuming it, so the copy sees the same draws step_random will
    flat_draws = copy.deepcopy(env_flat._faults.rng).random((2, n))
    grown_draws = copy.deepcopy(env_grown._faults.rng).random((2, n))
    ev_flat = env_flat._start_of_step_faults(49)                          # last decision of a 50-step episode
    ev_grown = env_grown._start_of_step_faults(49)
    assert len(ev_flat) == int((flat_draws[0] < 0.1).sum())
    assert len(ev_grown) == int((grown_draws[0] < 0.1 * (1.0 + 1.0 * 49 / 50)).sum())
    assert len(ev_grown) >= len(ev_flat)


def test_wall_collision_adds_wear_and_can_escalate_the_agent():
    escalates = FaultConfig(enabled=True, wear_enabled=True, wear_per_wall_hit=0.5, wear_actuator_threshold=0.5,
                             max_failed_fraction=1.0, protect_last_active=False)
    env = make_scene([(3, 3), (30, 20)], fault_config=escalates)
    env.gt_map[3, 6] = OCC  # the known map says free, the ground truth says wall: the path meets it at micro-step 2
    _, _, _, _, info = env.step([(9, 3), (30, 20)])
    assert [e["cause"] for e in info["fault_events"]] == ["wall"]
    assert info["agent_status"][0] == 1  # ACTUATOR_FAILED
    assert "wear" not in info  # the tally is internal bookkeeping, never part of the observation/info contract

    below_threshold = FaultConfig(enabled=True, wear_enabled=True, wear_per_wall_hit=0.5, wear_actuator_threshold=5.0,
                                   wear_shutdown_threshold=10.0, max_failed_fraction=1.0, protect_last_active=False)
    env2 = make_scene([(3, 3), (30, 20)], fault_config=below_threshold)
    env2.gt_map[3, 6] = OCC
    _, _, _, _, info2 = env2.step([(9, 3), (30, 20)])
    assert info2["fault_events"] == [] and info2["agent_status"][0] == 0
    assert env2._faults.wear[0] == pytest.approx(0.5)  # accumulated silently

    off = make_scene([(3, 3), (30, 20)], fault_config=FaultConfig(enabled=True, wear_enabled=False))
    off.gt_map[3, 6] = OCC
    _, _, _, _, info3 = off.step([(9, 3), (30, 20)])
    assert info3["fault_events"] == [] and off._faults.wear[0] == 0.0


def test_agent_collision_adds_wear_to_both_parties():
    cfg = FaultConfig(enabled=True, wear_enabled=True, wear_per_agent_hit=0.6, wear_actuator_threshold=0.5,
                       max_failed_fraction=1.0, protect_last_active=False)
    env = make_scene(HEAD_ON, fault_config=cfg)
    _, _, _, _, info = env.step([(8, 3), (1, 3), (30, 20), (40, 10)])
    escalated = {int(e["agent_id"][-3:]) - 1 for e in info["fault_events"] if e["cause"] == "agent"}
    assert escalated == {0, 1}  # both colliding parties accumulate wear and cross the threshold together


def test_protect_last_active_keeps_one_agent_alive():
    cfg = FaultConfig(enabled=True, shutdown_rate=1.0, max_failed_fraction=1.0)
    env = MultiAgentExplorationEnv(num_agents=2, fault_config=cfg)
    env.reset(seed=0)
    obs, r, term, trunc, info = env.step([(int(x), int(y)) for x, y in env.agent_positions])
    assert sorted(info["agent_status"].tolist()) == [0, 2] and info["fleet_lost"] is False and not trunc


def test_fleet_lost_truncates_the_episode():
    env = make_scene([(3, 3), (30, 20)], fault_config=FaultConfig(enabled=True, schedule=[(0, 0, "shutdown"), (0, 1, "shutdown")]))
    obs, r, term, trunc, info = env.step(stay(env))
    assert trunc and not term and info["fleet_lost"] is True and not info["agent_active"].any()
    assert r.tolist() == [0.0, 0.0]
    manual = make_scene([(3, 3), (30, 20)])
    manual.inject_fault(0, "shutdown")
    manual.inject_fault(1, "shutdown")
    obs, r, term, trunc, info = manual.step(stay(manual))
    assert trunc and info["fleet_lost"] is True
    alive = make_scene([(3, 3), (30, 20)])
    alive.inject_fault(0, "actuator")  # a relay is not active: only ACTIVE agents keep the fleet alive
    alive.inject_fault(1, "shutdown")
    obs, r, term, trunc, info = alive.step(stay(alive))
    assert info["fleet_lost"] is True and trunc


HEAD_ON = [(3, 3), (5, 3), (30, 20), (40, 10)]


def test_collision_breakdown_shuts_down_at_least_one_agent():
    cfg = FaultConfig(enabled=True, collision_breakdown=True, max_failed_fraction=0.25)
    env = make_scene(HEAD_ON, fault_config=cfg)
    # both walk to the cell between them: contested target, relative speed 2.0 >= 1.5
    obs, r, term, trunc, info = env.step([(8, 3), (1, 3), (30, 20), (40, 10)])
    events = info["fault_events"]
    assert len(events) == 1 and events[0]["kind"] == "SHUTDOWN" and events[0]["cause"] == "collision"
    victim = int(events[0]["agent_id"][-3:]) - 1
    assert victim in (0, 1) and info["agent_status"][victim] == 2 and info["fault_counts"]["SHUTDOWN"] == 1
    assert env.dyn_occupied[env.agent_positions[victim, 1], env.agent_positions[victim, 0]]
    assert env.agent_positions[victim].tolist() == list(HEAD_ON[victim])  # it stopped where it was hit
    assert info["collision_counts"]["agent"] >= 1

    # nothing happens without the flag, or below the threshold (the catch-up jumps after a refusal reach 4 cells per micro-step)
    for other in (FaultConfig(enabled=True, collision_breakdown=False), FaultConfig(enabled=True, collision_breakdown=True,
                                                                                    impact_threshold=10.0)):
        e2 = make_scene(HEAD_ON, fault_config=other)
        _, _, _, _, i2 = e2.step([(8, 3), (1, 3), (30, 20), (40, 10)])
        assert i2["fault_events"] == [] and i2["collisions"] >= 2


def test_collision_breakdown_takes_the_faster_agent():
    # agent 0 runs into agent 1, who stays: relative speed 1.0, threshold lowered to 1.0, the mover is the faster one
    cfg = FaultConfig(enabled=True, collision_breakdown=True, impact_threshold=1.0)
    env = make_scene([(3, 3), (4, 3), (30, 20), (40, 10)], fault_config=cfg)
    obs, r, term, trunc, info = env.step([(8, 3), (4, 3), (30, 20), (40, 10)])
    assert info["agent_status"].tolist() == [2, 0, 0, 0]
    assert env.agent_positions[0].tolist() == [3, 3]  # frozen for the remaining micro-steps
    default = make_scene([(3, 3), (4, 3), (30, 20), (40, 10)],
                         fault_config=FaultConfig(enabled=True, collision_breakdown=True))
    _, _, _, _, i2 = default.step([(8, 3), (4, 3), (30, 20), (40, 10)])
    assert i2["fault_events"] == []  # 1.0 < the default threshold of 1.5
    both = make_scene([(3, 3), (5, 3), (30, 20), (40, 10)],
                      fault_config=FaultConfig(enabled=True, collision_breakdown=True, breakdown_mode="both"))
    _, _, _, _, i3 = both.step([(8, 3), (1, 3), (30, 20), (40, 10)])
    assert i3["agent_status"].tolist()[:2] == [2, 2]


def assert_no_live_agent_on_a_wreck(env):
    """Positions are distinct, so no ACTIVE agent shares a cell with a failed one, and the overlay (which every live agent
    plans on) never marks the cell a live agent stands on."""
    pos = env.agent_positions
    assert len({tuple(p) for p in pos}) == env.num_agents
    active = env.agent_status == 0
    assert not env.dyn_occupied[pos[active, 1], pos[active, 0]].any()
    assert env.dyn_occupied.sum() == (~active).sum()


def test_collision_breakdown_in_the_default_map_mode_never_puts_a_live_agent_on_a_wreck():
    """Legacy chain quirk: with A -> B -> C -> D and D standing still, the legacy resolver lets A into B's cell although B
    was refused. When the collision breakdown then shuts B down, A would be standing on a wreck for the rest of the episode
    (its own planning cell occupied, its mask a single cell). Any enabled fault configuration selects the cascade."""
    cfg = FaultConfig(enabled=True, collision_breakdown=True, impact_threshold=1.0, max_failed_fraction=0.5)
    row = [(3, 3), (4, 3), (5, 3), (6, 3), (30, 20)]
    goals = [(8, 3), (9, 3), (10, 3), (6, 3), (30, 20)]

    legacy = make_scene(row, fault_config=cfg, strict_moves=False)  # premise: the quirk does put A on the wreck B
    _, _, _, _, info = legacy.step(goals)
    assert info["agent_status"][:2].tolist() == [0, 2] and legacy.agent_positions[0].tolist() == legacy.agent_positions[1].tolist()

    env = make_scene(row, fault_config=cfg)
    assert env.strict_moves is True and MultiAgentExplorationEnv(num_agents=2, strict_moves=False).strict_moves is False
    _, _, _, _, info = env.step(goals)
    assert (info["agent_status"] == 2).sum() >= 1 and info["collision_counts"]["agent"] >= 1
    assert env.agent_positions[:4].tolist() == [list(p) for p in row[:4]]  # the cascade refused the whole queue
    assert_no_live_agent_on_a_wreck(env)
    victim = int(np.flatnonzero(info["agent_status"] == 2)[0])
    for live in np.flatnonzero(info["agent_status"] == 0):
        assert info["action_mask"][live].sum() > 1  # nobody is left planning from a blocked cell
    assert info["action_mask"][victim].sum() == 1


@pytest.mark.parametrize("threshold", [1.0, 1.5])
def test_collision_breakdown_rollouts_keep_live_agents_off_the_wrecks(threshold):
    """Random masked play of 16 clustered agents on the 50x30 map (the seeds include ones that stacked a live agent on a
    wreck before the fix): every step, whoever is still active stands alone on its cell and plans from a free one."""
    shutdowns = 0
    for seed in (37, 3, 11, 20):
        cfg = FaultConfig(enabled=True, collision_breakdown=True, impact_threshold=threshold, max_failed_fraction=0.5)
        env = MultiAgentExplorationEnv(num_agents=16, spawn_mode="clustered", fault_config=cfg, target_coverage=2.0)
        obs, info = env.reset(seed=seed)
        rng = np.random.default_rng(seed)
        for _ in range(8):
            obs, r, term, trunc, info = env.step([int(rng.choice(np.flatnonzero(m))) for m in info["action_mask"]])
            assert_no_live_agent_on_a_wreck(env)
            shutdowns += sum(e["cause"] == "collision" for e in info["fault_events"])
            if term or trunc:
                break
    assert shutdowns >= 3  # the breakdown really fired, the property is not vacuous


def test_injected_wrecks_are_avoided_in_the_default_map_mode():
    """``inject_fault`` on an env with the legacy resolver and no fault config: the cascade is on from the first
    micro-step after the injection."""
    env = MultiAgentExplorationEnv(num_agents=16, spawn_mode="clustered", target_coverage=2.0, strict_moves=False)
    assert env.strict_moves is False
    obs, info = env.reset(seed=4)
    env.inject_fault(5, "shutdown")
    env.inject_fault(9, "actuator")
    rng = np.random.default_rng(4)
    for _ in range(8):
        mask = info["action_mask"]
        scores = rng.random(mask.shape)
        scores[~mask] = -1.0
        obs, r, term, trunc, info = env.step(scores.argmax(axis=1))
        assert_no_live_agent_on_a_wreck(env)
        assert info["invalid_goals"] == 0


# ---------------------------------------------------------------------------------------------------------------------
# reward terms
# ---------------------------------------------------------------------------------------------------------------------
def test_reward_presets_and_defaults():
    legacy, v2 = RewardConfig.legacy(), RewardConfig.v2()
    assert legacy == RewardConfig()
    for name in ("collision_wall_penalty", "collision_agent_penalty", "social_margin_bonus", "progress_coef",
                 "individual_discovery_coef", "shutdown_penalty"):
        assert getattr(legacy, name) == 0.0
    assert legacy.wall_hit_abort is False and legacy.social_margin_dist == 3.0 and legacy.social_sense_dist == 6.0
    assert (v2.collision_wall_penalty, v2.collision_agent_penalty, v2.social_margin_bonus) == (-1.0, -0.35, 0.02)
    assert (v2.progress_coef, v2.individual_discovery_coef, v2.shutdown_penalty, v2.wall_hit_abort) == (0.02, 0.01, 0.0, True)
    assert v2.collision_penalty == legacy.collision_penalty and v2.success_bonus == legacy.success_bonus
    assert RewardConfig.v2(progress_coef=0.5).progress_coef == 0.5
    assert legacy.team_scaling_mode == v2.team_scaling_mode == "none"
    assert legacy.team_scaling_terms == v2.team_scaling_terms == ("success_bonus",)


def wall_scene(cfg):
    env = make_scene([(3, 3), (30, 20)], reward_config=cfg)
    env.gt_map[3, 6] = OCC  # the known map says free, the ground truth says wall: the path meets it at micro-step 2
    return env


def test_wall_penalty_replaces_collision_penalty_for_wall_hits_only():
    _, r_legacy, _, _, i_legacy = wall_scene(RewardConfig()).step([(9, 3), (30, 20)])
    _, r_wall, _, _, i_wall = wall_scene(RewardConfig(collision_wall_penalty=-1.0)).step([(9, 3), (30, 20)])
    assert i_legacy["collision_counts"] == {"wall": 1, "agent": 0, "dynamic": 0} == i_wall["collision_counts"]
    np.testing.assert_allclose(r_wall - r_legacy, [-1.0 - RewardConfig().collision_penalty, 0.0], atol=1e-6)
    # an agent-collision penalty must not leak into wall hits
    _, r_agent, *_ = wall_scene(RewardConfig(collision_agent_penalty=-5.0)).step([(9, 3), (30, 20)])
    np.testing.assert_allclose(r_agent, r_legacy, atol=1e-6)


def test_wall_hit_abort_cancels_the_rest_of_the_decision():
    free = wall_scene(RewardConfig())
    free.step([(9, 3), (30, 20)])
    # the legacy path follower catches up by jumping past the wall cell: micro-step 3 proposes path[4] = (7, 3)
    assert free.agent_positions[0].tolist() == [8, 3]
    abort = wall_scene(RewardConfig(wall_hit_abort=True))
    _, r_abort, _, _, info = abort.step([(9, 3), (30, 20)])
    assert abort.agent_positions[0].tolist() == [5, 3] and info["collisions"] == 1
    _, r_free, *_ = wall_scene(RewardConfig()).step([(9, 3), (30, 20)])
    # the aborted agent made 2 moves instead of 4: two travel costs fewer, everything else is equal
    assert r_abort[0] - r_free[0] == pytest.approx(-2 * RewardConfig().travel_cost, abs=1e-6)


def test_agent_collision_penalty_is_paid_by_both_parties():
    def blocked(cfg):
        env = make_scene([(3, 3), (4, 3), (30, 20)], reward_config=cfg)
        return env.step([(8, 3), (4, 3), (30, 20)])

    _, r0, _, _, i0 = blocked(RewardConfig())
    _, r1, _, _, i1 = blocked(RewardConfig(collision_agent_penalty=-0.5))
    assert i0["collisions"] == i1["collisions"] == 1 and i1["collision_counts"]["agent"] == 1
    # the mover pays -0.5 instead of -0.35, the agent it ran into pays -0.5 although it never moved
    np.testing.assert_allclose(r1 - r0, [-0.5 + 0.35, -0.5, 0.0], atol=1e-6)


def test_both_refused_agents_pay_once_per_colliding_pair():
    def head_on(cfg):
        env = make_scene([(3, 3), (5, 3), (30, 20)], reward_config=cfg)
        return env.step([(7, 3), (1, 3), (30, 20)])

    _, r0, _, _, i0 = head_on(RewardConfig())
    _, r1, _, _, i1 = head_on(RewardConfig(collision_agent_penalty=-0.5))
    # micro-step 0: contested cell, micro-step 1: swap; each agent is refused twice and is paired with the other twice
    assert i0["collisions"] == i1["collisions"] == 4
    np.testing.assert_allclose(r1 - r0, [2 * (-0.5 + 0.35)] * 2 + [0.0], atol=1e-6)


def test_social_margin_bonus_needs_a_neighbour_in_sense_range_none_too_close():
    pos = [(3, 3), (8, 3), (30, 20), (20, 3), (22, 3), (40, 10), (43, 10)]
    env = make_scene(pos)
    env_b = make_scene(pos, reward_config=RewardConfig(social_margin_bonus=0.02))
    _, r0, *_ = env.step(stay(env))
    _, r1, *_ = env_b.step(stay(env_b))
    # (3,3)-(8,3): 5 apart, inside 6, none under 3 -> bonus; (20,3)-(22,3): 2 apart -> none; (40,10)-(43,10): exactly 3
    np.testing.assert_allclose(r1 - r0, [0.02, 0.02, 0.0, 0.0, 0.0, 0.02, 0.02], atol=1e-6)
    # a wreck is not a neighbour: with the partner shut down the survivor loses the bonus
    env_c = make_scene(pos, reward_config=RewardConfig(social_margin_bonus=0.02))
    env_c.inject_fault(1, "shutdown")
    env_l = make_scene(pos)
    env_l.inject_fault(1, "shutdown")
    _, rc, *_ = env_c.step(stay(env_c))
    _, rl, *_ = env_l.step(stay(env_l))
    assert rc[0] - rl[0] == pytest.approx(0.0, abs=1e-6)


def test_v2_1_pays_the_margin_bonus_only_outside_the_near_penalty_band():
    """``step`` charges the near-proximity penalty below 4 cells and v2 pays the social-margin bonus from 3 cells, so a
    neighbour 3 cells away earned both. v2.1 starts the bonus at 4 cells: below 4 only the penalty, from exactly 4 only
    the bonus. Checked through ``step`` so that the distances it passes to the kernels are covered."""
    #        3 apart             exactly 4 apart       5 apart                alone
    pos = [(3, 3), (6, 3), (20, 3), (24, 3), (40, 10), (45, 10), (30, 20)]

    def rewards(cfg):
        env = make_scene(pos, reward_config=cfg)
        return env.step(stay(env))[1]

    no_bonus = rewards(RewardConfig.v2(social_margin_bonus=0.0))
    np.testing.assert_allclose(rewards(RewardConfig.v2()) - no_bonus, [0.02, 0.02, 0.02, 0.02, 0.02, 0.02, 0.0], atol=1e-6)
    np.testing.assert_allclose(rewards(RewardConfig.v2_1()) - no_bonus, [0.0, 0.0, 0.02, 0.02, 0.02, 0.02, 0.0], atol=1e-6)
    # the penalty band is the same in both presets: the pair 3 apart pays it, the pair exactly 4 apart does not
    near = RewardConfig().proximity_penalty_near
    for preset in (RewardConfig.v2, RewardConfig.v2_1):
        np.testing.assert_allclose(rewards(preset()) - rewards(preset(proximity_penalty_near=0.0)),
                                   [near, near, 0.0, 0.0, 0.0, 0.0, 0.0], atol=1e-6)


@pytest.mark.parametrize("kind", ["shutdown", "actuator"])
@pytest.mark.parametrize("gap,penalty", [(1, "proximity_penalty_close"), (3, "proximity_penalty_near")])
def test_proximity_penalty_is_only_between_active_agents(kind, gap, penalty):
    """A wreck or a relay next to a live agent neither penalises nor pays it (the penalty is for two agents that both
    steer); two live agents at the same distance both pay."""
    cfg = RewardConfig()
    rewards = {}
    for label, second in (("active", (10 + gap, 3)), ("failed", (10 + gap, 3)), ("far", (30, 20))):
        env = make_scene([(10, 3), second, (40, 10)])
        if label == "failed":
            env.inject_fault(1, kind)
        _, r, *_ = env.step(stay(env))
        rewards[label] = r
    pen = getattr(cfg, penalty)
    assert pen < 0.0
    np.testing.assert_allclose(rewards["active"][:2] - rewards["far"][:2], [pen, pen], atol=1e-6)
    assert rewards["failed"][0] == pytest.approx(rewards["far"][0], abs=1e-6)  # nothing from the failed neighbour
    assert rewards["failed"][1] == 0.0


def test_progress_reward_counts_cells_advanced_along_the_path():
    coef = 0.02
    goals = [(8, 3), (32, 3), (30, 20)]  # 5 cells (all micro-steps), 2 cells (goal reached), 0 (stays)
    pos = [(3, 3), (30, 3), (30, 20)]
    _, r0, *_ = make_scene(pos).step(goals)
    _, r1, *_ = make_scene(pos, reward_config=RewardConfig(progress_coef=coef)).step(goals)
    np.testing.assert_allclose(r1 - r0, [5 * coef, 2 * coef, 0.0], atol=1e-6)
    # a decision cut short by a wall gets credit only for the cells actually covered
    wall = wall_scene(RewardConfig(progress_coef=coef, wall_hit_abort=True))
    _, rw, *_ = wall.step([(9, 3), (30, 20)])
    ref = wall_scene(RewardConfig(wall_hit_abort=True))
    _, rr, *_ = ref.step([(9, 3), (30, 20)])
    assert rw[0] - rr[0] == pytest.approx(2 * coef, abs=1e-6)  # (4, 3) and (5, 3) were reached


def test_progress_reward_follows_the_path_index_not_the_number_of_moves():
    """A refused first step followed by the legacy catch-up jump: 4 accepted moves, but the agent is 5 cells along its path."""
    coef = 0.02
    row = [(3, 3), (4, 3), (30, 20)]  # agent 1 stands on the second cell of agent 0's path and never moves
    goals = [(8, 3), (4, 3), (30, 20)]

    probe = make_scene(row)
    paths = np.full((3, 6, 2), -1, dtype=np.int32)
    paths[0] = [(x, 3) for x in range(3, 9)]
    out = probe._execute_decision(paths, np.array([6, 0, 0], dtype=np.int32), np.zeros(3, dtype=np.float32))
    assert out.moved_counts.tolist() == [4, 0, 0] and out.path_progress.tolist() == [5, 0, 0]
    assert probe.agent_positions[0].tolist() == [8, 3]

    _, r0, _, _, i0 = make_scene(row).step(goals)
    _, r1, _, _, i1 = make_scene(row, reward_config=RewardConfig(progress_coef=coef)).step(goals)
    assert i0["collisions"] == i1["collisions"] == 1  # the first micro-step ran into agent 1
    np.testing.assert_allclose(r1 - r0, [5 * coef, 0.0, 0.0], atol=1e-6)  # 5 path cells, not 4 moves


def test_individual_discovery_credit_is_shared_between_simultaneous_discoverers():
    coef = 0.01

    def run(goals, reward_coef):
        env = make_scene([(20, 3), (24, 3)], reward_config=RewardConfig(individual_discovery_coef=reward_coef))
        env.global_map[:] = UNKNOWN
        env.global_map[3, 18:31] = FREE  # a known corridor to walk on, everything around it unknown
        env._prev_explored_free = int(np.count_nonzero(env.global_map == FREE))
        _, r, _, _, info = env.step(goals)
        return r, info

    both = [(22, 3), (26, 3)]
    r0, i0 = run(both, 0.0)
    r1, i1 = run(both, coef)
    share = (r1 - r0) / coef  # newly discovered cells, each credited 1 / len(contributors)
    discovered = i1["new_free"] + i1["new_obstacles"]
    assert discovered > 20 and discovered == i0["new_free"] + i0["new_obstacles"]
    assert share.sum() == pytest.approx(discovered, abs=1e-3)  # every cell is credited exactly once in total
    assert np.allclose(2 * share, np.round(2 * share), atol=1e-3)  # at most two agents see a cell in one micro-step
    # each agent alone would have been credited more: the cells the two see at the same time are split
    alone_a = (run([(22, 3), (24, 3)], coef)[0] - run([(22, 3), (24, 3)], 0.0)[0]) / coef
    alone_b = (run([(20, 3), (26, 3)], coef)[0] - run([(20, 3), (26, 3)], 0.0)[0]) / coef
    assert share[0] < alone_a[0] and share[1] < alone_b[1]
    # a single agent gets every cell in full
    solo = MultiAgentExplorationEnv(num_agents=1, reward_config=RewardConfig(individual_discovery_coef=coef))
    ref = MultiAgentExplorationEnv(num_agents=1)
    for e in (solo, ref):
        e.reset(seed=4)
    cell = int(np.flatnonzero(solo.get_action_masks()[0])[0])
    goal = (cell % W, cell // W)
    _, rs, _, _, isolo = solo.step([goal])
    _, rr, *_ = ref.step([goal])
    assert (rs - rr)[0] == pytest.approx(coef * (isolo["new_free"] + isolo["new_obstacles"]), abs=1e-5)


def test_team_scaling_mode_and_terms_are_validated():
    with pytest.raises(ValueError):
        RewardConfig(team_scaling_mode="bogus")
    with pytest.raises(ValueError):
        RewardConfig(team_scaling_terms=("not_a_term",))


def test_team_scaling_shrinks_the_opted_in_term_to_a_fixed_team_total():
    """docs/large_scale/SPEC_REWARD_AGENT_COUNT_SCALING.md: with team_scaling_mode="inv_n", the team-wide total paid out
    for a term in team_scaling_terms no longer grows with N (unlike the legacy, unscaled behaviour, where every one of
    the N agents earns the full coefficient)."""
    bonus = RewardConfig().success_bonus
    for n in (2, 6):
        pos = [(3 + 2 * i, 3) for i in range(n)]
        plain = make_scene(pos, target_coverage=1e-6, reward_config=RewardConfig())
        scaled = make_scene(
            pos, target_coverage=1e-6,
            reward_config=RewardConfig(team_scaling_mode="inv_n", team_scaling_terms=("success_bonus",)),
        )
        _, r0, terminated0, _, _ = plain.step(stay(plain))
        _, r1, terminated1, _, _ = scaled.step(stay(scaled))
        assert terminated0 and terminated1
        # only success_bonus differs between the two configs, so the team-wide diff isolates its contribution
        assert r0.sum() - r1.sum() == pytest.approx(bonus * (n - 1), abs=1e-3)


def test_team_scaling_inv_sqrt_n_divides_by_the_square_root_of_n():
    bonus = RewardConfig().success_bonus
    for n in (4, 9):  # perfect squares keep the expected value exact
        pos = [(3 + 2 * i, 3) for i in range(n)]
        plain = make_scene(pos, target_coverage=1e-6, reward_config=RewardConfig())
        scaled = make_scene(
            pos, target_coverage=1e-6,
            reward_config=RewardConfig(team_scaling_mode="inv_sqrt_n", team_scaling_terms=("success_bonus",)),
        )
        _, r0, terminated0, _, _ = plain.step(stay(plain))
        _, r1, terminated1, _, _ = scaled.step(stay(scaled))
        assert terminated0 and terminated1
        assert r0.sum() - r1.sum() == pytest.approx(bonus * (n - math.sqrt(n)), abs=1e-3)


def test_track_scaling_terms_defaults_off_and_omits_the_info_key():
    """docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md section 7: the diagnostic must not change the
    default path at all, so off (the default) omits the key entirely rather than reporting zeros."""
    env = make_scene([(3, 3), (5, 3)], target_coverage=1e-6, reward_config=RewardConfig())
    assert env.track_scaling_terms is False
    _, _, _, _, info = env.step(stay(env))
    assert "scaling_term_sums" not in info


def test_track_scaling_terms_reports_the_team_wide_success_bonus_regardless_of_n():
    """The team-wide success_bonus this step, already team-scaled -- summing every agent's post-scaling share should
    reproduce the invariance the scaling is meant to buy, independently of the arithmetic in _team_scaled itself."""
    for n in (2, 6):
        pos = [(3 + 2 * i, 3) for i in range(n)]
        env = make_scene(
            pos, target_coverage=1e-6, track_scaling_terms=True,
            reward_config=RewardConfig(team_scaling_mode="inv_n", team_scaling_terms=("success_bonus",)),
        )
        _, rewards, terminated, _, info = env.step(stay(env))
        assert terminated
        sums = info["scaling_term_sums"]
        assert set(sums) == TEAM_SCALING_ELIGIBLE_TERMS
        # the team-wide success_bonus is unaffected by N: inv_n's 1/N exactly cancels paying it to all N agents
        assert sums["success_bonus"] == pytest.approx(RewardConfig().success_bonus, abs=1e-3)


def test_track_scaling_terms_zeroes_a_failed_at_start_agent_like_its_reward():
    """An agent that was already down before this decision earns nothing (env.py's failed_at_start rule) -- the
    per-term team sums must reflect that exclusion the same way the total reward does, not just at the total level."""
    env = make_scene([(3, 3), (5, 3)], target_coverage=1e-6, track_scaling_terms=True, reward_config=RewardConfig())
    env.inject_fault(0, "actuator")  # queued now, applied as failed_at_start on the next step()
    _, rewards, terminated, _, info = env.step(stay(env))
    assert terminated
    assert rewards[0] == 0.0
    # only agent 1 is active-at-start, so the team sum should match the unscaled per-agent bonus exactly
    assert info["scaling_term_sums"]["success_bonus"] == pytest.approx(RewardConfig().success_bonus, abs=1e-3)


# ---------------------------------------------------------------------------------------------------------------------
# determinism
# ---------------------------------------------------------------------------------------------------------------------
def _trajectory(seed, steps=6):
    env = MultiAgentExplorationEnv(num_agents=6, map_tiles=(2, 1), obs_mode="local", local_window=15, aux_obs=True,
                                   knn_k=4, neighbor_obs="knn", comm_config=CommConfig(enabled=True, comm_range=20.0),
                                   fault_config=FaultConfig(enabled=True, shutdown_rate=0.02, actuator_rate=0.02),
                                   reward_config=RewardConfig.v2(), target_coverage=2.0)
    obs, info = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    out = [obs.copy(), info["aux"].copy()]
    for _ in range(steps):
        acts = [int(rng.choice(np.flatnonzero(m))) for m in info["action_mask"]]
        obs, r, te, tr, info = env.step(acts)
        out += [obs.copy(), r.copy(), info["aux"].copy(), info["action_mask"].copy()]
    return out


def test_same_seed_same_trajectory_different_seed_different_trajectory():
    a, b, c = _trajectory(11), _trajectory(11), _trajectory(12)
    assert all(np.array_equal(x, y) for x, y in zip(a, b))
    assert not all(np.array_equal(x, y) for x, y in zip(a, c))
