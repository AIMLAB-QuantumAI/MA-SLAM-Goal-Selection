"""The reworked env, built with default arguments and the legacy move resolver (``strict_moves=False``), must reproduce the
recording of the legacy env (docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 0). Since 2026-10-08 the default resolver
never lets two robots share a cell; the recording contains one step in which the legacy one did, so it is replayed with
the legacy resolver.

``tests/data/legacy_env_golden.npz`` holds, for 6 configurations x 3 seeds, the scripted trajectory of the original
``env.py``: observation and mask digests of every step, positions, rewards, coverage, counters and done flags. The
scripted policy is the one of ``tests/tools/make_legacy_golden.py`` (its helpers are imported, its ``main`` is not run).
"""
import importlib.util
from pathlib import Path

import numpy as np
import pytest

from env import MultiAgentExplorationEnv, RewardConfig

ROOT = Path(__file__).resolve().parents[1]
GOLDEN_PATH = ROOT / "tests" / "data" / "legacy_env_golden.npz"


def _load_generator():
    spec = importlib.util.spec_from_file_location("make_legacy_golden", ROOT / "tests" / "tools" / "make_legacy_golden.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


GEN = _load_generator()
CASES = [(tag, kwargs, seed) for tag, kwargs in GEN.CONFIGS for seed in GEN.SEEDS]


@pytest.fixture(scope="module")
def golden():
    with np.load(GOLDEN_PATH) as data:
        return {k: data[k] for k in data.files}


def replay(kwargs, seed, **extra):
    extra.setdefault("strict_moves", False)               # the resolver the recording was made with
    env = MultiAgentExplorationEnv(**kwargs, **extra)
    obs, info = env.reset(seed=seed)
    rng = np.random.default_rng(1000 + seed)
    rec = {k: [] for k in ("rewards", "positions", "coverage", "counters", "terminated", "truncated")}
    obs_digests, mask_digests = [GEN.digest(obs)], [GEN.digest(info["action_mask"])]
    positions0 = env.agent_positions.copy()
    for _ in range(GEN.STEPS):
        actions = GEN.scripted_actions(info["action_mask"], rng, env.map_width)
        obs, rewards, terminated, truncated, info = env.step(actions)
        rec["rewards"].append(rewards)
        rec["positions"].append(env.agent_positions.copy())
        rec["coverage"].append(info["coverage"])
        rec["counters"].append([info["invalid_goals"], info["collisions"], info["new_free"], info["new_obstacles"],
                                info["explored_free"]])
        rec["terminated"].append(terminated)
        rec["truncated"].append(truncated)
        obs_digests.append(GEN.digest(obs))
        mask_digests.append(GEN.digest(info["action_mask"]))
        if terminated or truncated:
            break
    return positions0, rec, obs_digests, mask_digests


def check_against_golden(golden, tag, seed, result):
    key = f"{tag}_s{seed}"
    positions0, rec, obs_digests, mask_digests = result
    np.testing.assert_array_equal(positions0, golden[f"{key}/positions0"], err_msg="spawn positions")
    assert len(rec["rewards"]) == golden[f"{key}/rewards"].shape[0], "episode length differs"
    # the mask and observation digests are byte-for-byte hashes, so any difference in any step shows up here
    assert obs_digests == golden[f"{key}/obs_digest"].tolist()
    assert mask_digests == golden[f"{key}/mask_digest"].tolist()
    np.testing.assert_array_equal(np.asarray(rec["positions"], dtype=np.int32), golden[f"{key}/positions"])
    np.testing.assert_allclose(np.asarray(rec["rewards"], dtype=np.float32), golden[f"{key}/rewards"], rtol=0, atol=1e-5)
    np.testing.assert_array_equal(np.asarray(rec["coverage"], dtype=np.float64), golden[f"{key}/coverage"])
    np.testing.assert_array_equal(np.asarray(rec["counters"], dtype=np.int64), golden[f"{key}/counters"])
    done = np.asarray([rec["terminated"], rec["truncated"]], dtype=bool)
    np.testing.assert_array_equal(done, golden[f"{key}/done"])


@pytest.mark.parametrize("tag,kwargs,seed", CASES, ids=[f"{t}_s{s}" for t, _, s in CASES])
def test_default_env_replays_the_legacy_recording(golden, tag, kwargs, seed):
    check_against_golden(golden, tag, seed, replay(kwargs, seed))


@pytest.mark.parametrize("tag,kwargs,seed", [CASES[0], CASES[10], CASES[16]], ids=["n1_s0", "n4_clustered_s1", "n16_clustered_s1"])
def test_explicit_legacy_arguments_change_nothing(golden, tag, kwargs, seed):
    """train.py passes the map size explicitly and a reward config: spelling out the defaults must not matter."""
    extra = dict(map_width=50, map_height=30, map_tiles=(1, 1), reward_config=RewardConfig.legacy(), obs_mode="map",
                 neighbor_obs="all", fault_config=None, comm_config=None, execution_mode="grid")
    check_against_golden(golden, tag, seed, replay(kwargs, seed, **extra))


def test_golden_file_matches_the_generator_configuration(golden):
    for tag, _ in GEN.CONFIGS:
        for seed in GEN.SEEDS:
            assert f"{tag}_s{seed}/obs_digest" in golden
    assert len(golden) == len(GEN.CONFIGS) * len(GEN.SEEDS) * 8


def test_default_env_public_api_and_new_info_fields():
    env = MultiAgentExplorationEnv(num_agents=4)
    assert (env.map_width, env.map_height, env.action_width) == (50, 30, 50)
    assert env.agent_ids == ["agent_001", "agent_002", "agent_003", "agent_004"]
    obs, info = env.reset(seed=0)
    assert obs.shape == (4, 5, 30, 50) and obs.dtype == np.float32
    assert info["action_mask"].shape == (4, 1500) and info["action_mask"].dtype == bool
    assert info["agent_ids"] == env.agent_ids
    assert info["agent_status"].dtype == np.int8 and not info["agent_status"].any()
    assert info["agent_active"].all() and info["agent_active"].dtype == bool
    assert info["fault_events"] == [] and info["fleet_lost"] is False
    assert "comm" not in info and "knn" not in info and "aux" not in info
    assert env.get_action_masks().tolist() == info["action_mask"].tolist()
    env.step([(int(i % 50), 15) for i in range(4)])  # any action, even an invalid one, must be accepted
    with pytest.raises(ValueError):
        env.step([(1, 1)] * 3)
