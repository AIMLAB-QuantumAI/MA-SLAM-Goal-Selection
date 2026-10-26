"""Integrity of the large-scale env on the 246x146 map (docs/large_scale/SPEC_LARGE_SCALE_ENV.md sections 2 and 10): 1 to 128 agents, both observation
modes, tens of steps with random valid actions. Checked every step: no NaN, positions inside the map on free cells,
distinct positions, non-empty masks, non-decreasing coverage, shapes. The large-scale configurations use the cascading
move resolver (``strict_moves``), which keeps distinct positions distinct; a failed agent turns it on in any case."""
import numpy as np
import pytest

from env import MultiAgentExplorationEnv, RewardConfig
from sim2d.comm import CommConfig
from sim2d.faults import FaultConfig

H, W = 146, 246
STEPS = 40
MAP_STEPS = 30
LOCAL_WINDOW = 33


def valid_actions(mask, rng):
    """One uniformly random valid flat action per agent."""
    scores = rng.random(mask.shape)
    scores[~mask] = -1.0
    return scores.argmax(axis=1)


def make_env(n, mode, **kw):
    kw.setdefault("target_coverage", 2.0)  # never terminate
    kw.setdefault("max_episode_steps", 10_000)
    return MultiAgentExplorationEnv(num_agents=n, map_tiles=(5, 5), obs_mode=mode, local_window=LOCAL_WINDOW, **kw)


def check_state(env, obs, rewards, info):
    n = env.num_agents
    side = (H, W) if env.obs_mode == "map" else (LOCAL_WINDOW, LOCAL_WINDOW)
    assert obs.shape == (n, 5) + side and obs.dtype == np.float32
    assert np.isfinite(obs).all() and obs.min() >= 0.0 and obs.max() <= 1.0
    assert np.isfinite(rewards).all() and rewards.shape == (n,)
    mask = info["action_mask"]
    assert mask.shape == (n, env.action_width * env.action_height) and mask.dtype == bool
    assert mask.any(axis=1).all()  # every agent always has something to choose
    pos = env.agent_positions
    assert pos.shape == (n, 2) and pos.dtype == np.int32
    assert (pos[:, 0] >= 0).all() and (pos[:, 0] < W).all() and (pos[:, 1] >= 0).all() and (pos[:, 1] < H).all()
    assert (env.gt_map[pos[:, 1], pos[:, 0]] != -1).all()  # nobody inside a wall
    assert len({tuple(p) for p in pos}) == n  # in particular among the active agents
    live = info["agent_active"]
    assert not env.dyn_occupied[pos[live, 1], pos[live, 0]].any()  # nobody alive stands on a wreck
    assert info["agent_status"].shape == (n,) and info["agent_active"].shape == (n,)
    assert 0.0 <= info["coverage"] <= 1.0
    assert env.global_map.min() >= -1 and env.global_map.max() <= 1


def run(env, steps=STEPS, seed=0, all_valid=True):
    obs, info = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    check_state(env, obs, np.zeros(env.num_agents, dtype=np.float32), info)
    coverage = [info["coverage"]]
    for _ in range(steps):
        obs, rewards, terminated, truncated, info = env.step(valid_actions(info["action_mask"], rng))
        check_state(env, obs, rewards, info)
        if all_valid:
            assert info["invalid_goals"] == 0  # actions came from the mask
        coverage.append(info["coverage"])
        assert not terminated
    assert all(b >= a for a, b in zip(coverage, coverage[1:]))
    assert coverage[-1] > coverage[0]
    return env, info


@pytest.mark.parametrize("n", [1, 4, 16, 64, 128])
def test_local_mode_scales_to_128_agents(n):
    env, info = run(make_env(n, "local"))
    assert env.action_width == LOCAL_WINDOW and info["action_mask"].shape == (n, LOCAL_WINDOW * LOCAL_WINDOW)


@pytest.mark.parametrize("n", [1, 4, 16])
def test_map_mode_on_the_large_map(n):
    env, info = run(make_env(n, "map"), steps=MAP_STEPS)
    assert env.action_width == W and info["action_mask"].shape == (n, H * W)


@pytest.mark.parametrize("mode,n", [("local", 4), ("local", 16), ("local", 128), ("map", 16)])
def test_positions_stay_distinct_with_a_failed_agent(mode, n):
    """Failed agents are immobile obstacles: nobody may land on them or on each other, crowded starts included."""
    faults = FaultConfig(enabled=True, schedule=[(0, 0, "shutdown"), (3, 1, "actuator")], actuator_rate=0.002)
    env = make_env(n, mode, fault_config=faults, reward_config=RewardConfig.v2(),
                   spawn_mode="clustered" if n >= 16 else "random")
    env, info = run(env, all_valid=False, steps=STEPS if mode == "local" else MAP_STEPS)
    assert info["agent_status"][0] == 2 and info["agent_status"][1] >= 1
    assert env.dyn_occupied.sum() >= 2


def test_local_128_agents_with_every_option_on():
    faults = FaultConfig(enabled=True, shutdown_rate=1e-3, actuator_rate=1e-3, collision_breakdown=True,
                         max_failed_fraction=0.25)
    env = make_env(128, "local", neighbor_obs="knn", knn_k=8, aux_obs=True, comm_config=CommConfig(enabled=True),
                   fault_config=faults, reward_config=RewardConfig.v2(), spawn_mode="clustered")
    env, info = run(env, all_valid=False, steps=30)
    assert env.aux_dim == 8 * 5 + 6
    assert info["knn"].shape == (128, 8, 5) and info["aux"].shape == (128, 46)
    assert np.isfinite(info["aux"]).all() and np.isfinite(info["knn"]).all()
    assert set(info["comm"]) == {"num_components", "largest_fraction", "isolated_ids", "relay_ids"}
    assert info["fault_counts"]["ACTIVE"] + info["fault_counts"]["ACTUATOR_FAILED"] + info["fault_counts"]["SHUTDOWN"] == 128
    assert (~info["agent_active"]).sum() <= 32  # floor(0.25 * 128), scheduled faults excepted (there are none)
    # a failed agent's row is its own cell in the crop
    for i in np.flatnonzero(~info["agent_active"]):
        assert info["action_mask"][i].sum() == 1 and info["action_mask"][i, (LOCAL_WINDOW // 2) * LOCAL_WINDOW + LOCAL_WINDOW // 2]


def test_map_mode_with_aux_and_knn_neighbours():
    env = make_env(16, "map", neighbor_obs="knn", knn_k=4, aux_obs=True, spawn_mode="clustered")
    env, info = run(env, steps=MAP_STEPS)
    assert info["aux"].shape == (16, 4 * 5 + 6) and info["knn"].shape == (16, 4, 5)
    obs = env._get_obs()
    # channel 3 shows at most k neighbours per agent
    assert (obs[:, 3].reshape(16, -1).sum(axis=1) <= 4).all()


def test_episode_seed_controls_spawn_but_not_the_map():
    a, b = make_env(8, "local"), make_env(8, "local")
    a.reset(seed=1)
    b.reset(seed=2)
    assert np.array_equal(a.gt_map, b.gt_map) and not np.array_equal(a.agent_positions, b.agent_positions)
    p = a.agent_positions.copy()
    a.reset(seed=1)
    assert np.array_equal(a.agent_positions, p)
