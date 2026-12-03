"""train.py: command line, config -> env, startup validation, inactive agents in PPO, and tiny end-to-end runs.

Nothing here trains anything: the smoke runs do 2 updates on a rollout of a few steps, on the CPU, with the working
directory switched to a temporary directory (train.py writes runs/, logs/ and checkpoints/ relative to it).
"""
import csv
import inspect
import json
import math
import os
import subprocess
import sys
import uuid
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import torch

import train
from env import MultiAgentExplorationEnv
from model import MARLActorCriticMasked
from run_naming import run_name_for
from sim2d.faults import FaultConfig
from train import PPOConfig, RolloutBuffer

ROOT = Path(__file__).resolve().parents[1]
CPU = torch.device("cpu")
LEGACY_FIELDNAMES = [
    "mode", "update", "total_updates", "episode_count", "reward", "coverage", "steps",
    "new_free", "invalid_goals", "collisions", "policy_loss", "value_loss", "entropy",
    "approx_kl", "clip_frac", "entropy_coef", "lr", "best_eval_coverage", "best_eval_reward",
]

EXTENDED_ARGV = [
    "--num-agents", "16", "--map-tiles", "5x5", "--obs-mode", "local", "--local-window", "21",
    "--neighbor-obs", "knn", "--knn-k", "6", "--aux-obs", "--reward-preset", "v2", "--fault-preset", "mixed",
    "--comm-preset", "mesh", "--reward-json", '{"collision_wall_penalty": -1.5}',
    "--fault-json", '{"schedule": [[10, 3, "shutdown"]]}', "--comm-json", '{"comm_range": 20}',
    "--minibatch-size", "64", "--ppo-epochs", "2", "--hidden-dim", "32", "--max-episode-steps", "50",
    "--num-eval-episodes", "3", "--execution-mode", "kinematic", "--global-planner", "dijkstra",
    "--local-planner", "dwa", "--safety-filter", "none", "--controller", "lqr", "--total-updates", "3",
    "--rollout-steps", "5", "--eval-interval", "2", "--seed", "9", "--spawn-mode", "clustered", "--no-cuda",
    "--run-name", "abc",
]


def extended_config(**overrides) -> PPOConfig:
    values = dict(
        num_agents=16, map_width=246, map_height=146, map_tiles_x=5, map_tiles_y=5, obs_mode="local", local_window=21,
        neighbor_obs="knn", knn_k=6, aux_obs=True, reward_preset="v2", fault_preset="mixed", comm_preset="mesh",
        reward_json='{"collision_wall_penalty": -1.5}', fault_json='{"schedule": [[10, 3, "shutdown"]]}',
        comm_json='{"comm_range": 20}', minibatch_size=64, ppo_epochs=2, hidden_dim=32, max_episode_steps=50,
        num_eval_episodes=3, execution_mode="kinematic", global_planner="dijkstra", local_planner="dwa",
        safety_filter="none", controller="lqr", total_updates=3, rollout_steps=5, eval_interval=2, seed=9,
        spawn_mode="clustered", cuda=False, run_name="abc",
    )
    values.update(overrides)
    return PPOConfig(**values)


# ---------------------------------------------------------------------------------------------------------------------
# command line
# ---------------------------------------------------------------------------------------------------------------------
def test_parse_args_defaults_equal_the_ppo_config_defaults():
    assert train.parse_args([]) == PPOConfig()
    cfg = PPOConfig()
    assert (cfg.num_agents, cfg.map_width, cfg.map_height, cfg.map_tiles_x, cfg.map_tiles_y) == (4, 50, 30, 1, 1)
    assert (cfg.obs_mode, cfg.local_window, cfg.neighbor_obs, cfg.knn_k, cfg.aux_obs) == ("map", 33, "all", 8, False)
    assert (cfg.reward_preset, cfg.fault_preset, cfg.comm_preset) == ("legacy", "none", "ideal")
    assert (cfg.reward_json, cfg.fault_json, cfg.comm_json) == (None, None, None)
    assert (cfg.execution_mode, cfg.global_planner, cfg.local_planner, cfg.safety_filter, cfg.controller) == (
        "grid", "astar", "orca", "cbf", "pid")


def test_existing_options_keep_their_meaning():
    cfg = train.parse_args(["--total-updates", "3", "--rollout-steps", "5", "--eval-interval", "2", "--seed", "9",
                            "--spawn-mode", "clustered", "--no-cuda"])
    assert (cfg.total_updates, cfg.rollout_steps, cfg.eval_interval, cfg.seed, cfg.spawn_mode, cfg.cuda) == (
        3, 5, 2, 9, "clustered", False)
    assert cfg == PPOConfig(total_updates=3, rollout_steps=5, eval_interval=2, seed=9, spawn_mode="clustered", cuda=False)


def test_every_new_option_is_parsed():
    cfg = train.parse_args(EXTENDED_ARGV)
    assert cfg == extended_config()
    assert (cfg.map_tiles_x, cfg.map_tiles_y, cfg.map_width, cfg.map_height) == (5, 5, 246, 146)
    assert json.loads(cfg.reward_json) == {"collision_wall_penalty": -1.5}
    assert json.loads(cfg.fault_json) == {"schedule": [[10, 3, "shutdown"]]}
    assert json.loads(cfg.comm_json) == {"comm_range": 20}


@pytest.mark.parametrize("text,expected", [("5x5", (5, 5)), ("2x3", (2, 3)), ("1X1", (1, 1)), ("10x1", (10, 1))])
def test_map_tiles_parsing(text, expected):
    assert train.parse_map_tiles(text) == expected
    cfg = train.parse_args(["--map-tiles", text])
    assert (cfg.map_tiles_x, cfg.map_tiles_y) == expected
    assert (cfg.map_width, cfg.map_height) == (49 * expected[0] + 1, 29 * expected[1] + 1)   # neighbours share a wall


@pytest.mark.parametrize("bad", ["5", "5x", "x5", "0x5", "5x0", "axb", "5x5x5", "-1x2", "5.0x5", ""])
def test_map_tiles_errors(bad, capsys):
    with pytest.raises(ValueError, match="tiles"):
        train.parse_map_tiles(bad)
    with pytest.raises(SystemExit) as exit_info:
        train.parse_args(["--map-tiles", bad])
    assert exit_info.value.code == 2
    assert "--map-tiles" in capsys.readouterr().err


@pytest.mark.parametrize("argv,fragment", [
    (["--obs-mode", "global"], "--obs-mode"),
    (["--neighbor-obs", "some"], "--neighbor-obs"),
    (["--reward-preset", "v3"], "--reward-preset"),
    (["--fault-preset", "meltdown"], "--fault-preset"),
    (["--comm-preset", "lossy"], "--comm-preset"),
    (["--execution-mode", "dynamic"], "--execution-mode"),
    (["--spawn-mode", "grid"], "--spawn-mode"),
    (["--num-agents", "0"], "num_agents"),
    (["--num-agents", "129"], "num_agents"),
    (["--num-agents", "four"], "--num-agents"),
    (["--knn-k", "0"], "--knn-k"),
    (["--hidden-dim", "-8"], "--hidden-dim"),
    (["--minibatch-size", "0"], "--minibatch-size"),
    (["--reward-json", "not json"], "--reward-json"),
    (["--fault-json", "[1, 2]"], "--fault-json"),
    (["--comm-json", '"text"'], "--comm-json"),
    (["--run-name", "a/b"], "--run-name"),
    (["--run-name", "a\\b"], "--run-name"),
    (["--run-name", ""], "--run-name"),
    (["--aux-obs", "yes"], "unrecognized"),
    (["--bogus"], "unrecognized"),
])
def test_command_line_errors_exit_with_status_2_and_name_the_option(argv, fragment, capsys):
    with pytest.raises(SystemExit) as exit_info:
        train.parse_args(argv)
    assert exit_info.value.code == 2
    assert fragment in capsys.readouterr().err


def test_boundary_agent_counts_are_accepted():
    assert train.parse_args(["--num-agents", "1"]).num_agents == 1
    assert train.parse_args(["--num-agents", "128"]).num_agents == 128


def test_main_hands_the_parsed_config_to_train(monkeypatch):
    seen = []
    monkeypatch.setattr(train, "train", lambda cfg: seen.append(cfg))
    train.main(["--num-agents", "8", "--obs-mode", "local", "--aux-obs", "--no-cuda"])
    assert len(seen) == 1
    assert (seen[0].num_agents, seen[0].obs_mode, seen[0].aux_obs, seen[0].cuda) == (8, "local", True, False)
    train.main([])
    assert seen[1] == PPOConfig()


def _run_script(*args):
    env = dict(os.environ, NUMBA_NUM_THREADS="6", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, "-B", str(ROOT / "train.py"), *args], cwd=ROOT, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=150)


def test_train_py_still_runs_as_a_script():
    helped = _run_script("--help")
    assert helped.returncode == 0
    for flag in ("--num-agents", "--map-tiles", "--aux-obs", "--reward-json", "--execution-mode", "--total-updates"):
        assert flag in helped.stdout
    failed = _run_script("--map-tiles", "5")
    assert failed.returncode == 2 and "--map-tiles" in failed.stderr


# ---------------------------------------------------------------------------------------------------------------------
# config -> environment
# ---------------------------------------------------------------------------------------------------------------------
def _random_valid_actions(info, rng):
    mask = info["action_mask"]
    return np.array([rng.choice(np.flatnonzero(row)) for row in mask], dtype=np.int64)


def test_default_config_builds_the_legacy_environment():
    new = train.make_env(PPOConfig())
    old = MultiAgentExplorationEnv(num_agents=4, map_width=50, map_height=30, max_episode_steps=120, target_coverage=0.95,
                                   spawn_mode="random")
    obs_n, info_n = new.reset(seed=3)
    obs_o, info_o = old.reset(seed=3)
    assert obs_n.tobytes() == obs_o.tobytes() and np.array_equal(info_n["action_mask"], info_o["action_mask"])
    rng = np.random.default_rng(0)
    for _ in range(8):
        actions = train.flat_to_xy(_random_valid_actions(info_n, rng), new.action_width)
        obs_n, r_n, te_n, tr_n, info_n = new.step(actions)
        obs_o, r_o, te_o, tr_o, info_o = old.step(actions)
        assert obs_n.tobytes() == obs_o.tobytes()
        assert np.array_equal(info_n["action_mask"], info_o["action_mask"])
        assert np.allclose(r_n, r_o, atol=1e-5) and (te_n, tr_n) == (te_o, tr_o)
        assert info_n["coverage"] == info_o["coverage"]
    assert (new.map_width, new.map_height, new.action_width, new.aux_dim) == (50, 30, 50, 0)


def test_extended_config_reaches_the_environment():
    cfg = extended_config(execution_mode="grid")
    env = train.make_env(cfg)
    assert (env.map_width, env.map_height, env.map_tiles) == (246, 146, (5, 5))
    assert (env.obs_mode, env.local_window, env.action_width, env.neighbor_obs, env.knn_k) == ("local", 21, 21, "knn", 6)
    assert env.aux_obs and env.aux_dim == 6 * 5 + 6
    assert env.num_agents == 16 and env.agent_ids[0] == "agent_001" and env.agent_ids[-1] == "agent_016"
    # presets with the JSON laid on top
    reward = env.reward_config
    assert reward.collision_wall_penalty == -1.5 and reward.collision_agent_penalty == -0.35 and reward.progress_coef == 0.02
    fault = env.fault_config
    assert fault.enabled and fault.collision_breakdown and fault.max_failed_fraction == 0.25 and fault.shutdown_rate == 5e-4
    assert [tuple(e[:2]) for e in fault.schedule] == [(10, 3)]
    comm = env.comm_config
    assert comm.enabled and comm.comm_range == 20.0
    assert env.execution_mode == "grid"


def test_fault_json_on_top_of_the_none_preset_switches_those_faults_on():
    env = train.make_env(PPOConfig(fault_json='{"schedule": [[2, 1, "shutdown"]]}'))
    assert env.fault_config is not None and env.fault_config.enabled and len(env.fault_config.schedule) == 1
    assert train.make_env(PPOConfig()).fault_config is None
    off = train.make_env(PPOConfig(fault_json='{"enabled": false, "shutdown_rate": 0.1}'))
    assert off.fault_config is not None and not off.fault_config.enabled


def test_comm_json_on_the_ideal_preset_warns_that_it_stays_disabled(caplog):
    with caplog.at_level("WARNING", logger=train.__name__):
        env = train.make_env(PPOConfig(comm_json='{"comm_range": 20}'))
    assert not env.comm_config.enabled and env.comm_config.comm_range == 20.0
    assert any("disabled" in record.getMessage() for record in caplog.records)
    caplog.clear()
    with caplog.at_level("WARNING", logger=train.__name__):
        train.make_env(PPOConfig(comm_json='{"enabled": true, "comm_range": 20}'))
    assert not caplog.records


@pytest.mark.parametrize("field,value", [("reward_preset", "v3"), ("fault_preset", "meltdown"), ("comm_preset", "lossy")])
def test_unknown_preset_name_is_a_key_error_listing_the_available_names(field, value):
    with pytest.raises(KeyError) as err:
        train.make_env(PPOConfig(**{field: value}))
    assert value in str(err.value) and "available" in str(err.value)


@pytest.mark.parametrize("field,text,fragment", [
    ("reward_json", '{"collision_wall_penalty": -1, "no_such_field": 2}', "no_such_field"),
    ("fault_json", '{"shutdown_rate": 3.0}', "shutdown_rate"),
    ("comm_json", '{"comm_range": -5}', "comm_range"),
    ("reward_json", "{oops", "not valid JSON"),
    ("fault_json", "[[1, 2, 3]]", "JSON object"),
    ("comm_json", "12", "JSON object"),
])
def test_bad_json_options_raise_value_error_naming_the_option(field, text, fragment):
    with pytest.raises(ValueError) as err:
        train.make_env(PPOConfig(**{field: text}))
    assert fragment in str(err.value) and field in str(err.value)


def test_map_size_must_agree_with_the_tiles():
    assert train.resolved_map_size(PPOConfig()) == (50, 30)
    assert train.resolved_map_size(PPOConfig(map_tiles_x=5, map_tiles_y=5)) == (246, 146)         # left at the defaults
    assert train.resolved_map_size(PPOConfig(map_tiles_x=5, map_tiles_y=5, map_width=246, map_height=146)) == (246, 146)
    with pytest.raises(ValueError, match="map_tiles"):
        train.resolved_map_size(PPOConfig(map_width=60))
    with pytest.raises(ValueError, match="map_tiles"):
        train.resolved_map_size(PPOConfig(map_tiles_x=2, map_tiles_y=1, map_width=150))
    with pytest.raises(ValueError, match="map_tiles_x"):
        train.resolved_map_size(PPOConfig(map_tiles_x=0))
    # a config that only sets the tile counts builds the big map
    assert train.make_env(PPOConfig(map_tiles_x=2, map_tiles_y=1, obs_mode="local")).map_width == 99


def test_kinematic_settings_become_an_execution_config(monkeypatch):
    seen = {}
    monkeypatch.setattr(train, "MultiAgentExplorationEnv", lambda **kwargs: seen.update(kwargs) or "env")
    cfg = extended_config()
    assert train.make_env(cfg) == "env"
    assert seen["execution_mode"] == "kinematic"
    exe = seen["execution_config"]
    assert (exe.global_planner, exe.local_planner, exe.controller, exe.seed) == ("dijkstra", "dwa", "lqr", 9)
    assert exe.safety_filter is None                                # "none" switches the filter off
    assert (seen["num_agents"], seen["map_width"], seen["map_height"], seen["map_tiles"]) == (16, 246, 146, (5, 5))
    train.make_env(extended_config(safety_filter="cbf"))
    assert seen["execution_config"].safety_filter == "cbf"
    seen.clear()
    train.make_env(PPOConfig())
    assert seen["execution_mode"] == "grid" and seen["execution_config"] is None


def test_kinematic_mode_without_robot_limits_json_reproduces_the_generic_default():
    from planners.types import RobotLimits

    env = train.make_env(extended_config(robot_limits_json=None))
    assert env._executor.limits == RobotLimits()


def test_robot_limits_json_overrides_the_generic_default():
    env = train.make_env(extended_config(robot_limits_json='{"v_max": 0.46, "radius": 0.164}'))
    limits = env._executor.limits
    assert (limits.v_max, limits.radius) == (0.46, 0.164)
    assert (limits.w_max, limits.a_max, limits.alpha_max) == (3.0, 8.0, 12.0)  # untouched fields keep the default


def test_robot_limits_json_is_ignored_in_grid_mode():
    # grid mode never builds a kinematic executor at all, so a bad value here is simply inert -- unlike
    # fault/reward/comm_json, which apply regardless of execution_mode
    env = train.make_env(PPOConfig(execution_mode="grid", robot_limits_json='{"not_a_field": 1}'))
    assert env.execution_mode == "grid"


def test_bad_robot_limits_json_raises_value_error_naming_the_option():
    with pytest.raises(ValueError, match="robot_limits_json"):
        train.make_env(extended_config(robot_limits_json='{"not_a_field": 1}'))
    with pytest.raises(ValueError, match="robot_limits_json"):
        train.validate_config(extended_config(robot_limits_json="{oops"))


def test_unknown_stack_names_are_refused_for_kinematic_mode_only():
    for field in ("global_planner", "local_planner", "safety_filter", "controller"):
        with pytest.raises(ValueError, match="available"):
            train.validate_config(extended_config(**{field: "nope"}))
    train.validate_config(extended_config())                                    # the names of EXTENDED_ARGV exist
    train.validate_config(PPOConfig(global_planner="nope", controller="nope"))  # not looked at in grid mode


def test_relay_policy_defaults_to_none_and_maps_greedy_cds_by_name():
    from sim2d.relay_policy import GreedyCDSPolicy

    assert train.make_env(PPOConfig()).relay_policy is None
    env = train.make_env(PPOConfig(relay_policy="greedy_cds"))
    assert isinstance(env.relay_policy, GreedyCDSPolicy)


def test_unknown_relay_policy_name_is_a_value_error():
    with pytest.raises(ValueError, match="relay_policy"):
        train.validate_config(PPOConfig(relay_policy="bogus"))


def test_flat_indices_decode_with_the_action_width_of_the_environment():
    env = train.make_env(PPOConfig(num_agents=3, obs_mode="local", local_window=17))
    _, info = env.reset(seed=1)
    assert env.action_width == 17 and info["action_mask"].shape == (3, 17 * 17)
    assert train.flat_to_xy(np.array([0, 17 * 3 + 5, 17 * 17 - 1]), env.action_width) == [(0, 0), (5, 3), (16, 16)]
    rng = np.random.default_rng(2)
    actions = train.flat_to_xy(_random_valid_actions(info, rng), env.action_width)
    env.step(actions)                                                            # crop coordinates are accepted
    source = inspect.getsource(train.ppo_update) + inspect.getsource(train.train) + inspect.getsource(train.evaluate)
    assert "cfg.map_" not in inspect.getsource(train.ppo_update)
    assert "env.map_width)" not in source and "flat_to_xy(actions, env.action_width)" in source


def _spy_env_steps(monkeypatch):
    """Record ``(goals, invalid_goals)`` of every ``MultiAgentExplorationEnv.step`` call, whoever makes it."""
    calls = []
    real_step = MultiAgentExplorationEnv.step

    def step(self, goals):
        result = real_step(self, goals)
        calls.append(([tuple(goal) for goal in goals], int(result[4]["invalid_goals"])))
        return result

    monkeypatch.setattr(MultiAgentExplorationEnv, "step", step)
    return calls


def test_train_loop_sends_the_environment_goals_decoded_with_the_action_width(tmp_path, monkeypatch):
    """Local mode on a 100x30 map with a 17 window: the crop width (17) differs from cfg.map_width (50) and env.map_width (100)."""
    name = "pytest_width_" + uuid.uuid4().hex[:8]
    cfg = PPOConfig(num_agents=3, map_tiles_x=2, obs_mode="local", local_window=17, total_updates=2, rollout_steps=4,
                    minibatch_size=6, ppo_epochs=1, eval_interval=1, num_eval_episodes=0, max_episode_steps=50, hidden_dim=16,
                    cuda=False, run_name=name)
    calls = _spy_env_steps(monkeypatch)
    chosen = []
    real_select = train.select_actions

    def select(*args, **kwargs):
        result = real_select(*args, **kwargs)
        chosen.append(np.array(result[0], copy=True))
        return result

    monkeypatch.setattr(train, "select_actions", select)
    before = _repo_state((name,))
    monkeypatch.chdir(tmp_path)
    train.train(cfg)
    monkeypatch.undo()
    assert len(calls) == len(chosen) == cfg.total_updates * cfg.rollout_steps      # evaluate did not step (0 episodes)
    for (goals, invalid), actions in zip(calls, chosen):
        assert goals == [(int(a) % 17, int(a) // 17) for a in actions]
        assert invalid == 0                                                        # masked sampling only picks valid cells
    assert max(a for actions in chosen for a in actions) >= 17                    # rows other than the first were used
    assert _repo_state((name,)) == before and before[0] == []


def test_evaluate_sends_the_environment_goals_decoded_with_the_action_width(monkeypatch):
    cfg = PPOConfig(num_agents=3, map_tiles_x=2, obs_mode="local", local_window=17, hidden_dim=16, cuda=False,
                    max_episode_steps=6, num_eval_episodes=2)
    env = train.make_env(cfg)
    torch.manual_seed(0)
    model = train.build_model(env, cfg)
    logits_seen = []
    hook = model.register_forward_hook(lambda module, inputs, output: logits_seen.append(output[0].detach().clone()))
    calls = _spy_env_steps(monkeypatch)
    try:
        train.evaluate(env, model, cfg, CPU)
    finally:
        hook.remove()
    assert len(calls) == len(logits_seen) == 2 * 6
    for (goals, invalid), logits in zip(calls, logits_seen):
        assert goals == [(int(a) % 17, int(a) // 17) for a in logits.argmax(dim=-1)]
        assert invalid == 0
    assert any(y > 0 for goals, _ in calls for _, y in goals)                     # a wrong width would show on those rows


# ---------------------------------------------------------------------------------------------------------------------
# startup validation, memory guard, summary
# ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", [0, -1, 129, 1000, 4.0, True, "4", None])
def test_num_agents_outside_1_to_128_is_refused(bad):
    with pytest.raises(ValueError, match="num_agents"):
        train.validate_config(PPOConfig(num_agents=bad))


@pytest.mark.parametrize("n", [1, 2, 64, 128])
def test_valid_agent_counts_pass_validation(n):
    train.validate_config(PPOConfig(num_agents=n, obs_mode="local", rollout_steps=8))


@pytest.mark.parametrize("overrides,fragment", [
    (dict(rollout_steps=0), "rollout_steps"), (dict(minibatch_size=0), "minibatch_size"), (dict(ppo_epochs=0), "ppo_epochs"),
    (dict(total_updates=0), "total_updates"), (dict(eval_interval=0), "eval_interval"), (dict(hidden_dim=12), "hidden_dim"),
    (dict(local_window=32), "local_window"), (dict(obs_mode="global"), "obs_mode"), (dict(neighbor_obs="some"), "neighbor_obs"),
    (dict(execution_mode="dynamic"), "execution_mode"), (dict(knn_k=0), "knn_k"), (dict(map_tiles_x=0), "map_tiles_x"),
    (dict(num_eval_episodes=-1), "num_eval_episodes"), (dict(max_episode_steps=0), "max_episode_steps"),
])
def test_invalid_settings_raise_value_error_naming_the_option(overrides, fragment):
    with pytest.raises(ValueError, match=fragment):
        train.validate_config(PPOConfig(**overrides))


def test_memory_estimate_of_the_big_map_mode_rollout():
    cfg = PPOConfig(num_agents=128, map_tiles_x=5, map_tiles_y=5, rollout_steps=128)
    mem = train.estimate_rollout_memory(cfg)
    assert mem["cells_per_agent"] == 246 * 146
    assert mem["obs_bytes"] == 128 * 128 * 5 * 35916 * 4 and mem["obs_gib"] == pytest.approx(128 * 128 * 5 * 35916 * 4 / 1024 ** 3)
    assert mem["mask_bytes"] == 128 * 128 * 35916 and mem["aux_bytes"] == 0
    assert mem["total_bytes"] > mem["obs_bytes"] + mem["mask_bytes"]
    with_aux = train.estimate_rollout_memory(PPOConfig(num_agents=16, obs_mode="local", local_window=33, aux_obs=True,
                                                       knn_k=8, rollout_steps=10))
    assert with_aux["aux_bytes"] == 10 * 16 * (8 * 5 + 6) * 4 and with_aux["cells_per_agent"] == 33 * 33
    assert with_aux["obs_bytes"] == 10 * 16 * 5 * 33 * 33 * 4


def test_map_mode_estimate_above_8_gib_is_refused_with_a_clear_message():
    cfg = PPOConfig(num_agents=128, map_tiles_x=5, map_tiles_y=5, rollout_steps=128)
    with pytest.raises(ValueError) as err:
        train.validate_config(cfg)
    message = str(err.value)
    assert "11.5 GiB" in message and "limit 8 GiB" in message and "128 agents" in message and "246x146" in message
    assert "obs_mode='local'" in message


def test_memory_guard_boundary_sits_at_8_gib_of_the_whole_buffer():
    # bytes per rollout step: float32 observations, bool masks, int64 action + float32 log-prob/value/reward + bool flag
    per_step = 128 * (5 * 246 * 146 * 4 + 246 * 146 + 8 + 4 + 4 + 4 + 1)
    fits = 8 * 1024 ** 3 // per_step                                            # largest step count that still fits
    ok = PPOConfig(num_agents=128, map_tiles_x=5, map_tiles_y=5, rollout_steps=fits)
    over = PPOConfig(num_agents=128, map_tiles_x=5, map_tiles_y=5, rollout_steps=fits + 1)
    memory = train.validate_config(ok)
    assert memory["total_bytes"] == fits * per_step and memory["total_gib"] <= 8.0
    with pytest.raises(ValueError, match="GiB"):
        train.validate_config(over)
    # the same fleet in local mode is far below the limit
    local = PPOConfig(num_agents=128, map_tiles_x=5, map_tiles_y=5, rollout_steps=128, obs_mode="local")
    assert train.validate_config(local)["obs_gib"] < 0.5


def test_masks_and_scalars_count_towards_the_limit_not_only_the_observations():
    """91 steps of 128 agents on 246x146: 7.8 GiB of observations, 8.2 GiB with the masks, so it is refused."""
    cfg = PPOConfig(num_agents=128, map_tiles_x=5, map_tiles_y=5, rollout_steps=91)
    memory = train.estimate_rollout_memory(cfg)
    assert memory["obs_gib"] < 8.0 < memory["total_gib"]
    with pytest.raises(ValueError, match=r"8\.2 GiB") as err:
        train.validate_config(cfg)
    assert "observations 7.8 GiB" in str(err.value) and "limit 8 GiB" in str(err.value)
    per_step = 128 * (5 * 246 * 146 * 4 + 246 * 146 + 8 + 4 + 4 + 4 + 1)
    assert 8 * 1024 ** 3 // per_step == 88                                      # so 88 steps is the most that fits
    train.validate_config(PPOConfig(num_agents=128, map_tiles_x=5, map_tiles_y=5, rollout_steps=85))


def test_local_mode_rollout_above_the_limit_is_refused_too():
    cfg = PPOConfig(num_agents=128, obs_mode="local", local_window=301, rollout_steps=128)
    assert train.estimate_rollout_memory(cfg)["obs_gib"] == pytest.approx(27.6, abs=0.1)
    with pytest.raises(ValueError) as err:
        train.validate_config(cfg)
    message = str(err.value)
    assert "local-mode" in message and "301x301" in message and "128 agents" in message and "limit 8 GiB" in message
    assert "local_window" in message and "obs_mode='local'" not in message         # the hint fits the mode
    train.validate_config(PPOConfig(num_agents=128, obs_mode="local", local_window=301, rollout_steps=8))
    train.validate_config(PPOConfig(num_agents=128, obs_mode="local", local_window=33, rollout_steps=128, aux_obs=True))


def test_estimate_matches_a_real_buffer():
    cfg = PPOConfig(num_agents=3, obs_mode="local", local_window=17, aux_obs=True, knn_k=4, rollout_steps=3)
    env = train.make_env(cfg)
    obs, info = env.reset(seed=0)
    buffer, rng = RolloutBuffer(), np.random.default_rng(0)
    for _ in range(cfg.rollout_steps):
        actions = _random_valid_actions(info, rng)
        buffer.append(obs, info["action_mask"], actions, np.zeros(3), np.zeros(3), np.zeros(3), False, aux=info["aux"])
        obs, _, _, _, info = env.step(train.flat_to_xy(actions, env.action_width))
    mem = train.estimate_rollout_memory(cfg)
    assert obs.shape[1] == train._OBS_CHANNELS                                  # the constant the estimate multiplies with
    assert mem["obs_bytes"] == sum(o.nbytes for o in buffer.obs)
    assert mem["mask_bytes"] == sum(m.nbytes for m in buffer.masks)
    assert mem["aux_bytes"] == sum(a.nbytes for a in buffer.aux)
    scalars = sum(a.nbytes + lp.nbytes + v.nbytes + r.nbytes + f.nbytes for a, lp, v, r, f in
                  zip(buffer.actions, buffer.log_probs, buffer.values, buffer.rewards, buffer.active))
    assert mem["total_bytes"] == mem["obs_bytes"] + mem["mask_bytes"] + mem["aux_bytes"] + scalars


def test_refused_configuration_creates_no_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="GiB"):
        train.train(PPOConfig(num_agents=128, map_tiles_x=5, map_tiles_y=5, rollout_steps=128, cuda=False))
    with pytest.raises(ValueError, match="num_agents"):
        train.train(PPOConfig(num_agents=129, cuda=False))
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("bad", ["", "   ", "a/b", "a\\b", "runs/x", "x:y", 'q"q', "a*b", "a?b", "a|b", "a<b", "tab\there", None, 7])
def test_unusable_run_name_is_refused_before_anything_is_created(bad, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="run_name"):
        train.validate_config(PPOConfig(run_name=bad))
    with pytest.raises(ValueError, match="run_name"):
        train.train(PPOConfig(run_name=bad, total_updates=1, rollout_steps=2, hidden_dim=16, cuda=False))
    with pytest.raises(ValueError, match="run_name"):
        train.setup_logging(bad)
    assert list(tmp_path.iterdir()) == []                                       # no stray runs/ directory either


@pytest.mark.parametrize("good", ["masked_ippo_frontier", "abc", "run 1", "large-128.v2", "실험_01"])
def test_ordinary_run_names_are_accepted(good):
    assert train.check_run_name(good) == good
    train.validate_config(PPOConfig(run_name=good))
    assert train.parse_args(["--run-name", good]).run_name == good


def test_run_logger_never_is_the_root_logger(tmp_path, monkeypatch):
    """A run called "root" (or any name) gets its own logger, so closing it leaves the handlers of everybody else alone."""
    import logging

    sentinel = logging.NullHandler()
    logging.getLogger().addHandler(sentinel)
    try:
        monkeypatch.chdir(tmp_path)
        logger, run_dir = train.setup_logging("root")
        assert logger is not logging.getLogger() and logger.handlers and not logger.propagate
        train.close_logger(logger)
        assert sentinel in logging.getLogger().handlers
        assert not logger.handlers and Path(run_dir).is_dir()
    finally:
        logging.getLogger().removeHandler(sentinel)
        monkeypatch.undo()


@pytest.fixture(scope="module")
def big_env():
    cfg = extended_config(execution_mode="grid", num_agents=16)
    return cfg, train.make_env(cfg)


def test_config_summary_of_the_extended_setup(big_env):
    cfg, env = big_env
    text = train.format_config_summary(cfg, env, train.validate_config(cfg))
    assert "agent_001 .. agent_016" in text and "16" in text
    assert "246x146 cells, tiles 5x5" in text
    assert "local (window 21)" in text and "neighbours=knn" in text and "knn_k=6" in text and "aux_dim=36" in text
    assert "reward=v2, fault=mixed, comm=mesh" in text and "collision_wall_penalty" in text
    assert "execution     : grid" in text
    assert "policy input  : 21x21, action grid 21x21" in text
    assert "rollout memory" in text and ("MiB" in text or "KiB" in text)


def test_config_summary_describes_the_kinematic_stack():
    env = SimpleNamespace(num_agents=128, agent_ids=["agent_001", "agent_128"], map_width=246, map_height=146, map_tiles=(5, 5),
                          obs_mode="map", local_window=33, neighbor_obs="all", knn_k=8, aux_dim=0, action_width=246,
                          action_height=146, execution_mode="kinematic")
    cfg = extended_config(num_agents=128, obs_mode="map", rollout_steps=8)
    text = train.format_config_summary(cfg, env)
    assert "agent_001 .. agent_128" in text and "observation   : map" in text
    assert "kinematic (global=dijkstra, local=dwa, safety=none, controller=lqr)" in text
    assert "rollout memory: ~" in text and "MiB" in text                            # 8 steps of 128 map-mode agents


def test_config_summary_of_the_legacy_setup():
    cfg = PPOConfig()
    env = train.make_env(cfg)
    text = train.format_config_summary(cfg, env)
    assert "agents        : 4 (agent_001 .. agent_004)" in text and "50x30 cells, tiles 1x1" in text
    assert "reward=legacy, fault=none, comm=ideal" in text and "aux_dim=0" in text and "execution     : grid" in text


# ---------------------------------------------------------------------------------------------------------------------
# GAE and PPO with inactive agents
# ---------------------------------------------------------------------------------------------------------------------
def _legacy_compute_gae(buffer, last_values, cfg, device):
    rewards = torch.as_tensor(np.stack(buffer.rewards), dtype=torch.float32, device=device)
    values = torch.as_tensor(np.stack(buffer.values), dtype=torch.float32, device=device)
    dones = torch.as_tensor(np.asarray(buffer.dones), dtype=torch.float32, device=device)
    last_values_t = torch.as_tensor(last_values, dtype=torch.float32, device=device)
    T, N = rewards.shape
    advantages = torch.zeros((T, N), dtype=torch.float32, device=device)
    last_gae = torch.zeros(N, dtype=torch.float32, device=device)
    for t in reversed(range(T)):
        next_value = last_values_t if t == T - 1 else values[t + 1]
        nonterminal = 1.0 - dones[t]
        delta = rewards[t] + cfg.gamma * next_value * nonterminal - values[t]
        last_gae = delta + cfg.gamma * cfg.gae_lambda * nonterminal * last_gae
        advantages[t] = last_gae
    return advantages, advantages + values


def _legacy_ppo_update(model, optimizer, buffer, advantages, returns, cfg, device, update_idx):
    """The update as it was before inactive agents existed (5 channels and map size read from the config)."""
    T = len(buffer.rewards)
    batch_size = T * cfg.num_agents
    b_obs = torch.as_tensor(np.stack(buffer.obs), dtype=torch.float32, device=device).reshape(batch_size, 5, cfg.map_height, cfg.map_width)
    b_masks = torch.as_tensor(np.stack(buffer.masks), dtype=torch.bool, device=device).reshape(batch_size, cfg.map_height * cfg.map_width)
    b_actions = torch.as_tensor(np.stack(buffer.actions), dtype=torch.long, device=device).reshape(batch_size)
    b_old_log_probs = torch.as_tensor(np.stack(buffer.log_probs), dtype=torch.float32, device=device).reshape(batch_size)
    b_old_values = torch.as_tensor(np.stack(buffer.values), dtype=torch.float32, device=device).reshape(batch_size)
    b_adv = advantages.reshape(batch_size)
    b_returns = returns.reshape(batch_size)
    b_adv = (b_adv - b_adv.mean()) / (b_adv.std(unbiased=False) + 1e-8)
    frac = 1.0 - (update_idx - 1.0) / max(1.0, float(cfg.total_updates))
    entropy_coef = cfg.entropy_coef_end + (cfg.entropy_coef_start - cfg.entropy_coef_end) * frac
    lr_now = cfg.lr * max(0.10, frac)
    for group in optimizer.param_groups:
        group["lr"] = lr_now
    indices = torch.arange(batch_size, device=device)
    approx_kls, clip_fracs, pi_losses, vf_losses, entropies = [], [], [], [], []
    for _ in range(cfg.ppo_epochs):
        perm = indices[torch.randperm(batch_size, device=device)]
        early_stop = False
        for start in range(0, batch_size, cfg.minibatch_size):
            mb_idx = perm[start:start + cfg.minibatch_size]
            logits, new_values = model(b_obs[mb_idx], b_masks[mb_idx])
            new_values = new_values.squeeze(-1)
            dist = torch.distributions.Categorical(logits=logits)
            new_log_probs = dist.log_prob(b_actions[mb_idx])
            entropy = dist.entropy().mean()
            log_ratio = new_log_probs - b_old_log_probs[mb_idx]
            ratio = torch.exp(log_ratio)
            unclipped = -b_adv[mb_idx] * ratio
            clipped = -b_adv[mb_idx] * torch.clamp(ratio, 1.0 - cfg.clip_coef, 1.0 + cfg.clip_coef)
            policy_loss = torch.max(unclipped, clipped).mean()
            value_pred_clipped = b_old_values[mb_idx] + torch.clamp(new_values - b_old_values[mb_idx], -cfg.value_clip_coef, cfg.value_clip_coef)
            value_loss = 0.5 * torch.max((new_values - b_returns[mb_idx]).pow(2), (value_pred_clipped - b_returns[mb_idx]).pow(2)).mean()
            loss = policy_loss + cfg.value_loss_coef * value_loss - entropy_coef * entropy
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
            optimizer.step()
            with torch.no_grad():
                approx_kl = ((ratio - 1.0) - log_ratio).mean().item()
                clip_frac = ((ratio - 1.0).abs() > cfg.clip_coef).float().mean().item()
                approx_kls.append(approx_kl)
                clip_fracs.append(clip_frac)
                pi_losses.append(policy_loss.item())
                vf_losses.append(value_loss.item())
                entropies.append(entropy.item())
                if approx_kl > cfg.target_kl:
                    early_stop = True
        if early_stop:
            break
    return {
        "policy_loss": float(np.mean(pi_losses)), "value_loss": float(np.mean(vf_losses)), "entropy": float(np.mean(entropies)),
        "approx_kl": float(np.mean(approx_kls)), "clip_frac": float(np.mean(clip_fracs)),
        "entropy_coef": float(entropy_coef), "lr": float(lr_now),
    }


H, W = 6, 8   # observation size of the hand-built rollouts


def _make_model(aux_dim=0, seed=0):
    torch.manual_seed(seed)
    return MARLActorCriticMasked(W, H, 16, aux_dim=aux_dim)


def _make_rollout(model, T, N, active, aux_dim=0, seed=0):
    """Hand-built rollout: random observations and masks, actions and log-probs from the model itself."""
    rng = np.random.default_rng(seed)
    buf = RolloutBuffer()
    for t in range(T):
        obs = rng.random((N, 5, H, W)).astype(np.float32)
        mask = rng.random((N, H * W)) > 0.7
        mask[np.arange(N), rng.integers(0, H * W, N)] = True
        aux = rng.standard_normal((N, aux_dim)).astype(np.float32) if aux_dim else None
        torch.manual_seed(1000 * seed + t)
        actions, log_probs, values = train.select_actions(model, obs, mask, CPU, aux)
        rewards = rng.standard_normal(N).astype(np.float32)
        buf.append(obs, mask, actions, log_probs, values, rewards, False, aux=aux,
                   active=None if active is None else active[t])
    return buf


def _advantages(buf, N, cfg, seed=0):
    rng = np.random.default_rng(seed + 50)
    return train.compute_gae(buf, rng.standard_normal(N).astype(np.float32), cfg, CPU)


def _small_cfg(N, **overrides):
    values = dict(num_agents=N, map_width=W, map_height=H, minibatch_size=5, ppo_epochs=2, total_updates=10, target_kl=1e9,
                  hidden_dim=16, cuda=False)
    values.update(overrides)
    return PPOConfig(**values)


def _run_update(model, buf, adv, ret, cfg, update_idx=1, seed=11):
    optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr, eps=1e-5)
    torch.manual_seed(seed)
    stats = train.ppo_update(model, optimizer, buf, adv, ret, cfg, CPU, update_idx)
    return stats, optimizer


def _same_params(a, b, exact=True):
    for (name, p), q in zip(a.state_dict().items(), b.state_dict().values()):
        ok = torch.equal(p, q) if exact else torch.allclose(p, q, atol=1e-6, rtol=1e-5)
        if not ok:
            return False
    return True


def test_compute_gae_is_the_legacy_recursion_when_every_agent_is_active():
    T, N = 7, 5
    model = _make_model()
    buf = _make_rollout(model, T, N, active=None)
    buf.dones[3] = 1.0
    last = np.random.default_rng(1).standard_normal(N).astype(np.float32)
    cfg = _small_cfg(N)
    adv, ret = train.compute_gae(buf, last, cfg, CPU)
    ref_adv, ref_ret = _legacy_compute_gae(buf, last, cfg, CPU)
    assert torch.equal(adv, ref_adv) and torch.equal(ret, ref_ret)
    ones = np.ones((T, N), dtype=bool)
    buf_all = _make_rollout(model, T, N, active=ones)
    buf_all.dones[3] = 1.0
    a2, r2 = train.compute_gae(buf_all, last, cfg, CPU, last_active=np.ones(N, dtype=bool))
    ref2 = _legacy_compute_gae(buf_all, last, cfg, CPU)
    assert torch.equal(a2, ref2[0]) and torch.equal(r2, ref2[1])


def test_compute_gae_cuts_the_bootstrap_where_an_agent_becomes_inactive():
    T, N = 4, 2
    cfg = _small_cfg(N, gamma=0.9, gae_lambda=0.8)
    buf = RolloutBuffer()
    rewards = np.array([[1.0, 1.0], [2.0, 2.0], [3.0, 3.0], [4.0, 4.0]], dtype=np.float32)
    values = np.array([[0.5, 0.5], [1.0, 1.0], [1.5, 1.5], [2.0, 2.0]], dtype=np.float32)
    active = np.array([[1, 1], [1, 1], [1, 0], [1, 0]], dtype=bool)          # agent 1 is gone from step 2 on
    for t in range(T):
        buf.append(np.zeros((N, 5, 2, 2)), np.ones((N, 4), dtype=bool), np.zeros(N), np.zeros(N), values[t], rewards[t], False,
                   active=active[t])
    last_values = np.array([3.0, 3.0], dtype=np.float32)
    adv, _ = train.compute_gae(buf, last_values, cfg, CPU, last_active=np.array([True, False]))

    def reference(agent, nonterminal):
        out, gae = np.zeros(T), 0.0
        for t in reversed(range(T)):
            next_value = last_values[agent] if t == T - 1 else values[t + 1, agent]
            delta = rewards[t, agent] + cfg.gamma * next_value * nonterminal[t] - values[t, agent]
            gae = delta + cfg.gamma * cfg.gae_lambda * nonterminal[t] * gae
            out[t] = gae
        return out

    np.testing.assert_allclose(adv[:, 0].numpy(), reference(0, [1, 1, 1, 1]), rtol=1e-6)
    # agent 1: steps 1 to 3 all lead into an inactive state (steps 2 and 3, then the bootstrap state)
    np.testing.assert_allclose(adv[:, 1].numpy(), reference(1, [1, 0, 0, 0]), rtol=1e-6)
    assert adv[1, 1].item() == pytest.approx(rewards[1, 1] - values[1, 1])            # pure one-step TD error at the cut


def test_update_without_inactive_agents_is_the_legacy_update():
    T, N = 6, 4
    cfg = _small_cfg(N)
    model_a, model_b = _make_model(), _make_model()
    buf = _make_rollout(model_a, T, N, active=None)
    adv, ret = _advantages(buf, N, cfg)
    stats_new, _ = _run_update(model_a, buf, adv, ret, cfg)
    optimizer = torch.optim.Adam(model_b.parameters(), lr=cfg.lr, eps=1e-5)
    torch.manual_seed(11)
    stats_old = _legacy_ppo_update(model_b, optimizer, buf, adv, ret, cfg, CPU, 1)
    assert _same_params(model_a, model_b)
    for key, value in stats_old.items():
        assert stats_new[key] == value, key
    assert stats_new["active_frac"] == 1.0


def _random_activity(T, N, seed):
    rng = np.random.default_rng(seed)
    active = rng.random((T, N)) > 0.4
    active[0, :] = True
    active[:, 0] = True        # keep something to learn from
    return active


def _perturb_inactive_rows(buf, adv, ret, active, seed=99):
    """Overwrite every field of the inactive rows: actions, masks, observations, aux, old values, advantages, returns."""
    rng = np.random.default_rng(seed)
    adv, ret = adv.clone(), ret.clone()
    for t, a in zip(*np.nonzero(~active)):
        buf.obs[t][a] = rng.random(buf.obs[t][a].shape)
        buf.masks[t][a] = rng.random(buf.masks[t][a].shape) > 0.5
        buf.masks[t][a][0] = True
        buf.actions[t][a] = (buf.actions[t][a] + 1 + rng.integers(0, 5)) % (H * W)
        buf.log_probs[t][a] = -rng.random() * 9
        buf.values[t][a] = rng.standard_normal() * 50
        if buf.aux:
            buf.aux[t][a] = rng.standard_normal(buf.aux[t][a].shape)
        adv[t, a] = float(rng.standard_normal() * 1e6)
        ret[t, a] = float(rng.standard_normal() * 1e6)
    adv[~torch.as_tensor(active)] = torch.where(torch.rand(int((~active).sum())) > 0.5, torch.tensor(float("nan")), torch.tensor(1e9))
    return adv, ret


@pytest.mark.parametrize("aux_dim", [0, 5])
def test_changing_inactive_rows_changes_neither_loss_nor_gradients(aux_dim):
    T, N = 6, 5
    cfg = _small_cfg(N)
    active = _random_activity(T, N, seed=3)
    assert 0 < (~active).sum() < active.size
    base_model = _make_model(aux_dim)
    buf_a = _make_rollout(base_model, T, N, active, aux_dim=aux_dim, seed=4)
    buf_b = _make_rollout(base_model, T, N, active, aux_dim=aux_dim, seed=4)         # identical copy
    adv_a, ret_a = _advantages(buf_a, N, cfg)
    adv_b, ret_b = adv_a.clone(), ret_a.clone()
    adv_b, ret_b = _perturb_inactive_rows(buf_b, adv_b, ret_b, active)
    assert not all(np.array_equal(x, y) for x, y in zip(buf_a.actions, buf_b.actions))       # the copy really differs
    assert not all(np.array_equal(x, y) for x, y in zip(buf_a.obs, buf_b.obs))

    model_a, model_b = deepcopy(base_model), deepcopy(base_model)
    stats_a, opt_a = _run_update(model_a, buf_a, adv_a, ret_a, cfg)
    stats_b, opt_b = _run_update(model_b, buf_b, adv_b, ret_b, cfg)
    assert stats_a == stats_b                                                   # the reported losses are identical
    assert all(math.isfinite(v) for v in stats_a.values())
    assert _same_params(model_a, model_b)                                       # so are all updates (hence the gradients)
    for pa, pb in zip(model_a.parameters(), model_b.parameters()):
        sa, sb = opt_a.state[pa], opt_b.state[pb]
        assert torch.equal(sa["exp_avg"], sb["exp_avg"]) and torch.equal(sa["exp_avg_sq"], sb["exp_avg_sq"])
    assert stats_a["active_frac"] == pytest.approx(active.mean())


def test_changing_an_active_row_does_change_the_update():
    T, N = 6, 5
    cfg = _small_cfg(N)
    active = _random_activity(T, N, seed=3)
    base = _make_model()
    buf = _make_rollout(base, T, N, active, seed=4)
    adv, ret = _advantages(buf, N, cfg)
    model_a, model_b = deepcopy(base), deepcopy(base)
    _run_update(model_a, buf, adv, ret, cfg)
    adv2 = adv.clone()
    t, a = np.argwhere(active)[7]
    adv2[t, a] += 5.0
    _run_update(model_b, buf, adv2, ret, cfg)
    assert not _same_params(model_a, model_b)


def test_an_always_inactive_agent_is_the_same_as_leaving_it_out():
    T, N = 6, 3
    cfg3, cfg2 = _small_cfg(3), _small_cfg(2)
    active = np.ones((T, N), dtype=bool)
    active[:, 2] = False
    base = _make_model()
    buf3 = _make_rollout(base, T, N, active, seed=8)
    adv, ret = _advantages(buf3, N, cfg3)
    adv3 = adv.clone()
    adv3[:, 2] = 1e5                                                            # the inactive rows are far off on purpose
    buf2 = RolloutBuffer()
    for t in range(T):
        buf2.append(buf3.obs[t][:2], buf3.masks[t][:2], buf3.actions[t][:2], buf3.log_probs[t][:2], buf3.values[t][:2],
                    buf3.rewards[t][:2], False)
    model3, model2 = deepcopy(base), deepcopy(base)
    stats3, _ = _run_update(model3, buf3, adv3, ret, cfg3)
    stats2, _ = _run_update(model2, buf2, adv[:, :2], ret[:, :2], cfg2)
    # the mean and std of the advantages come from the active rows only, so both updates see the same numbers
    for key in ("policy_loss", "value_loss", "entropy", "approx_kl", "clip_frac", "entropy_coef", "lr"):
        assert stats3[key] == pytest.approx(stats2[key], abs=1e-6), key
    assert _same_params(model3, model2, exact=False)


def test_a_batch_without_any_active_row_skips_the_update():
    T, N = 4, 3
    cfg = _small_cfg(N)
    base = _make_model()
    buf = _make_rollout(base, T, N, np.zeros((T, N), dtype=bool), seed=2)
    adv, ret = _advantages(buf, N, cfg)
    model = deepcopy(base)
    stats, optimizer = _run_update(model, buf, adv, ret, cfg, update_idx=3)
    assert _same_params(model, base)                                            # untouched
    assert len(optimizer.state) == 0                                            # no optimiser step was taken
    for key in ("policy_loss", "value_loss", "entropy", "approx_kl", "clip_frac"):
        assert stats[key] == 0.0
    assert stats["active_frac"] == 0.0 and stats["lr"] > 0 and stats["entropy_coef"] > 0
    assert set(stats) >= {"policy_loss", "value_loss", "entropy", "approx_kl", "clip_frac", "entropy_coef", "lr"}
    # non-finite garbage in a fully inactive batch is not a problem either
    adv[:] = float("nan")
    _run_update(deepcopy(base), buf, adv, ret, cfg)


def test_a_single_active_row_still_trains():
    T, N = 3, 2
    cfg = _small_cfg(N, minibatch_size=4)
    active = np.zeros((T, N), dtype=bool)
    active[1, 1] = True
    base = _make_model()
    buf = _make_rollout(base, T, N, active, seed=1)
    adv, ret = _advantages(buf, N, cfg)
    model = deepcopy(base)
    stats, _ = _run_update(model, buf, adv, ret, cfg)
    assert stats["active_frac"] == pytest.approx(1 / 6) and all(math.isfinite(v) for v in stats.values())
    assert not _same_params(model, base)


def test_ppo_update_needs_aux_in_the_buffer_when_the_model_has_aux():
    base = _make_model(aux_dim=4)
    N = 2
    buf = _make_rollout(_make_model(), 3, N, None)                              # no aux stored
    adv, ret = _advantages(buf, N, _small_cfg(N))
    with pytest.raises(ValueError, match="aux"):
        _run_update(base, buf, adv, ret, _small_cfg(N))


def test_rollout_buffer_stores_aux_and_activity_consistently():
    buf = RolloutBuffer()
    buf.append(np.zeros((2, 5, 3, 3)), np.ones((2, 9)), [0, 1], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0], False)
    assert buf.aux == [] and buf.active_array().tolist() == [[True, True]]
    with pytest.raises(ValueError, match="aux"):
        buf.append(np.zeros((2, 5, 3, 3)), np.ones((2, 9)), [0, 1], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0], False, aux=np.zeros((2, 4)))
    withaux = RolloutBuffer()
    withaux.append(np.zeros((2, 5, 3, 3)), np.ones((2, 9)), [0, 1], [0.0] * 2, [0.0] * 2, [0.0] * 2, False, aux=np.ones((2, 4)),
                   active=[True, False])
    assert withaux.aux[0].dtype == np.float32 and withaux.active_array().tolist() == [[True, False]] and len(withaux) == 1
    with pytest.raises(ValueError, match="aux"):
        withaux.append(np.zeros((2, 5, 3, 3)), np.ones((2, 9)), [0, 1], [0.0] * 2, [0.0] * 2, [0.0] * 2, False)


def test_rollout_buffer_accepts_the_spec_name_agent_active():
    """docs/large_scale/SPEC_LARGE_SCALE_ENV.md section 9 calls the stored flags ``agent_active``; ``active`` is the same thing under its short name."""
    args = (np.zeros((2, 5, 3, 3)), np.ones((2, 9)), [0, 1], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0], False)
    buf = RolloutBuffer()
    buf.append(*args, agent_active=[True, False])
    buf.append(*args, active=[False, True])
    buf.append(*args, active=[True, False], agent_active=[True, False])           # both spellings, same value
    buf.append(*args)
    assert buf.active_array().tolist() == [[True, False], [False, True], [True, False], [True, True]]
    assert buf.agent_active is buf.active and len(buf.agent_active) == 4
    with pytest.raises(ValueError, match="agent_active"):
        buf.append(*args, active=[True, True], agent_active=[True, False])
    assert len(buf) == 4 and len(buf.active) == 4                                 # a refused append stores nothing
    # the alias reaches the update as well: the failed agent's row is left out
    model, cfg = _make_model(), _small_cfg(2)
    aliased = RolloutBuffer()
    plain = RolloutBuffer()
    rng = np.random.default_rng(5)
    for t in range(3):
        obs = rng.random((2, 5, H, W)).astype(np.float32)
        mask = np.ones((2, H * W), dtype=bool)
        actions, log_probs, values = train.select_actions(model, obs, mask, CPU)
        flags = [True, t == 0]
        aliased.append(obs, mask, actions, log_probs, values, np.ones(2), False, agent_active=flags)
        plain.append(obs, mask, actions, log_probs, values, np.ones(2), False, active=flags)
    adv, ret = train.compute_gae(aliased, np.zeros(2, dtype=np.float32), cfg, CPU)
    adv_p, ret_p = train.compute_gae(plain, np.zeros(2, dtype=np.float32), cfg, CPU)
    assert torch.equal(adv, adv_p) and torch.equal(ret, ret_p)
    stats, _ = _run_update(model, aliased, adv, ret, cfg)
    assert stats["active_frac"] == pytest.approx(4 / 6)


def test_train_keeps_the_activity_of_a_new_episode_and_bootstraps_with_the_final_activity(tmp_path, monkeypatch):
    """Agent 2 shuts down at step 1 of every episode. Episodes of 4 steps inside rollouts of 6 make two boundaries.

    Update 1 covers episode 1 (t0-t3) and the first two steps of episode 2 (t4, t5); update 2 the rest of episode 2 (t6,
    t7) and the first four steps of episode 3. The agent is active again in the first step after a reset and is down at
    the end of update 1 (a bootstrap value nobody trains), while update 2 ends right after a reset.
    """
    name = "pytest_boundary_" + uuid.uuid4().hex[:8]
    cfg = PPOConfig(num_agents=4, fault_json='{"schedule": [[1, 1, "shutdown"]]}', hidden_dim=16, minibatch_size=8, cuda=False,
                    max_episode_steps=4, rollout_steps=6, total_updates=2, ppo_epochs=1, eval_interval=1, num_eval_episodes=0,
                    run_name=name)
    gae_calls, real_gae, real_update = [], train.compute_gae, train.ppo_update

    def gae_spy(buffer, last_values, cfg_, device, last_active=None):
        advantages, returns = real_gae(buffer, last_values, cfg_, device, last_active=last_active)
        uncut, _ = real_gae(buffer, last_values, cfg_, device)                     # what it would be without the cut
        gae_calls.append(dict(
            active=buffer.active_array().copy(), dones=list(buffer.dones), last_active=None if last_active is None else
            np.array(last_active, dtype=bool), advantages=advantages.clone(), uncut=uncut, rewards=np.stack(buffer.rewards),
            values=np.stack(buffer.values)))
        return advantages, returns

    updates = []

    def update_spy(model, optimizer, buffer, advantages, returns, cfg_, device, update_idx):
        stats = real_update(model, optimizer, buffer, advantages, returns, cfg_, device, update_idx)
        updates.append((buffer.active_array().copy(), stats))
        return stats

    monkeypatch.setattr(train, "compute_gae", gae_spy)
    monkeypatch.setattr(train, "ppo_update", update_spy)
    before = _repo_state((name,))
    monkeypatch.chdir(tmp_path)
    train.train(cfg)
    monkeypatch.undo()
    assert len(gae_calls) == len(updates) == 2

    all_up, no_agent_2 = [True] * 4, [True, False, True, True]
    first, second = gae_calls
    assert first["dones"] == [0.0, 0.0, 0.0, 1.0, 0.0, 0.0] and second["dones"] == [0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
    assert first["active"].tolist() == [all_up, no_agent_2, no_agent_2, no_agent_2, all_up, no_agent_2]
    assert second["active"].tolist() == [no_agent_2, no_agent_2, all_up, no_agent_2, no_agent_2, no_agent_2]
    assert first["last_active"] is not None and second["last_active"] is not None, "train() must pass last_active to compute_gae"
    assert first["last_active"].tolist() == no_agent_2                            # env state at the end of update 1
    assert second["last_active"].tolist() == all_up                               # ... right after the reset that ended update 2
    assert [u[0].tolist() for u in updates] == [first["active"].tolist(), second["active"].tolist()]
    assert updates[0][1]["active_frac"] == pytest.approx(20 / 24) and updates[1][1]["active_frac"] == pytest.approx(19 / 24)

    # the bootstrap cut: agent 2's last row of update 1 is a pure one-step TD error, not a bootstrap from the final state
    adv, uncut = first["advantages"].numpy(), first["uncut"].numpy()
    assert not first["active"][5, 1] and not first["last_active"][1]
    assert first["rewards"][5, 1] == 0.0                                          # a failed agent earns nothing
    assert adv[5, 1] == pytest.approx(-first["values"][5, 1], abs=1e-6)
    assert abs(adv[5, 1] - uncut[5, 1]) > 1e-4                                    # the cut changed something
    others = [0, 2, 3]
    np.testing.assert_array_equal(adv[:, others], uncut[:, others])              # agents that stay active are unaffected
    assert _repo_state((name,)) == before and before[0] == []


def test_acting_mask_and_update_on_a_real_rollout_with_a_scheduled_shutdown():
    cfg = PPOConfig(num_agents=4, fault_json='{"schedule": [[1, 1, "shutdown"]]}', hidden_dim=16, minibatch_size=6, cuda=False,
                    max_episode_steps=50, rollout_steps=5, ppo_epochs=1)
    env = train.make_env(cfg)
    obs, info = env.reset(seed=1)
    active = np.asarray(info["agent_active"])
    model = train.build_model(env, cfg)
    buf, rewards_seen = RolloutBuffer(), []
    for _ in range(4):
        actions, log_probs, values = train.select_actions(model, obs, info["action_mask"], CPU)
        next_obs, rewards, terminated, truncated, next_info = env.step(train.flat_to_xy(actions, env.action_width))
        buf.append(obs, info["action_mask"], actions, log_probs, values, rewards, terminated or truncated,
                   active=train.acting_mask(active, next_info))
        rewards_seen.append(rewards)
        obs, info, active = next_obs, next_info, np.asarray(next_info["agent_active"])
    expected = np.array([[True, True, True, True], [True, False, True, True], [True, False, True, True], [True, False, True, True]])
    assert np.array_equal(buf.active_array(), expected)
    # the environment pays nothing to the failed agent, and the observation-time flag alone would have marked step 1 active
    assert all(r[1] == 0.0 for r in rewards_seen[1:])
    assert not info["agent_active"][1] and info["agent_active"][[0, 2, 3]].all()
    adv, ret = train.compute_gae(buf, np.zeros(4, dtype=np.float32), cfg, CPU, last_active=active)
    stats, _ = _run_update(model, buf, adv, ret, cfg)
    assert all(math.isfinite(v) for v in stats.values()) and stats["active_frac"] == pytest.approx(13 / 16)


def test_collision_breakdown_keeps_the_decision_that_was_executed():
    before = np.array([True, True, True])
    start_of_step = {"fault_events": [{"step": 0, "agent_index": 0, "agent_id": "agent_001", "kind": "SHUTDOWN", "cause": "scheduled"}]}
    mid_step = {"fault_events": [{"step": 0, "agent_index": 2, "agent_id": "agent_003", "kind": "SHUTDOWN", "cause": "collision"}]}
    assert train.acting_mask(before, start_of_step).tolist() == [False, True, True]
    assert train.acting_mask(before, mid_step).tolist() == [True, True, True]
    assert train.acting_mask(before, {}).tolist() == [True, True, True]
    only_id = {"fault_events": [{"agent_id": "agent_002", "cause": "random"}]}
    assert train.acting_mask(before, only_id).tolist() == [True, False, True]
    assert before.tolist() == [True, True, True]                                  # the input is not modified


def test_wear_escalation_keeps_the_decision_that_was_executed():
    """Wear escalates while or after the move (robot-robot contact "agent", wall contact "wall"): the decision was
    executed and rewarded, so the sample stays in, like a collision breakdown. Unknown causes stay conservative."""
    before = np.array([True, True, True, True])
    wear = {"fault_events": [{"agent_index": 0, "kind": "ACTUATOR_FAILED", "cause": "agent"},
                             {"agent_index": 1, "kind": "SHUTDOWN", "cause": "wall"}]}
    assert train.acting_mask(before, wear).tolist() == [True, True, True, True]
    manual = {"fault_events": [{"agent_index": 2, "kind": "SHUTDOWN", "cause": "manual"},
                               {"agent_index": 3, "kind": "SHUTDOWN", "cause": "something_new"}]}
    assert train.acting_mask(before, manual).tolist() == [True, True, False, False]
    assert train.POST_MOVE_FAULT_CAUSES == frozenset({"collision", "wall", "agent"})


def test_fault_event_counting_and_cap():
    counts = {}
    train.count_fault_events(counts, {"fault_events": [{"cause": "random", "kind": "SHUTDOWN"},
                                                       {"cause": "random", "kind": "SHUTDOWN"},
                                                       {"cause": "agent", "kind": "ACTUATOR_FAILED"}]})
    train.count_fault_events(counts, {})
    assert counts == {"random/SHUTDOWN": 2, "agent/ACTUATOR_FAILED": 1}
    assert train.format_fault_counts(counts) == "agent/ACTUATOR_FAILED 1, random/SHUTDOWN 2"
    assert train.format_fault_counts({}) == "none"
    assert train.fault_cap(None, 16) is None
    assert train.fault_cap(FaultConfig(enabled=True, max_failed_fraction=0.5), 16) == 8
    assert train.fault_cap(FaultConfig(enabled=True, max_failed_fraction=0.25), 16) == 4
    assert train.fault_cap(FaultConfig(enabled=False), 16) is None


def test_evaluate_uses_aux_and_the_action_width_of_the_environment():
    cfg = PPOConfig(num_agents=3, obs_mode="local", local_window=17, aux_obs=True, knn_k=4, hidden_dim=16, cuda=False,
                    max_episode_steps=5, num_eval_episodes=2, neighbor_obs="knn")
    env = train.make_env(cfg)
    model = train.build_model(env, cfg)
    assert model.aux_dim == env.aux_dim == 4 * 5 + 6 and (model.map_width, model.map_height) == (17, 17)
    stats = train.evaluate(env, model, cfg, CPU)
    assert set(stats) == {"reward", "coverage", "steps", "invalid_goals", "collisions"}
    assert all(math.isfinite(v) for v in stats.values()) and stats["steps"] == 5.0
    assert model.training                                                        # evaluate restores train mode
    extra = {}
    again = train.evaluate(env, model, cfg, CPU, extra=extra)
    assert again == stats                                                        # the extra view changes nothing
    assert extra["fault_events"] == {} and extra["non_active_end"] == [0, 0]
    assert sum(extra["outcomes"].values()) == 2 and "comm_components" not in extra


# ---------------------------------------------------------------------------------------------------------------------
# smoke runs (2 updates, tiny rollout, CPU, in a temporary working directory)
# ---------------------------------------------------------------------------------------------------------------------
def _repo_state(prefixes):
    """Names in the repository's run/log/checkpoint folders that belong to a smoke run, plus the owner's checkpoints."""
    leaked = []
    for folder in ("runs", "logs"):
        directory = ROOT / folder
        if directory.is_dir():
            # runs/ entries start with the run name; logs/ entries are <timestamp>_<map>_<N>agents_<run name>
            leaked += [str(p) for p in directory.iterdir()
                       if p.name.startswith(prefixes) or any(f"agents_{x}" in p.name for x in prefixes)]
    owner = {}
    for name in ("best_masked_ippo_frontier.pth", "last_masked_ippo_frontier.pth"):
        path = ROOT / "checkpoints" / name
        if path.exists():
            stat = path.stat()
            owner[name] = (stat.st_size, stat.st_mtime_ns)
    return leaked, owner


def _read_metrics(root: Path):
    runs = sorted((root / "runs").iterdir())
    assert len(runs) == 1, runs
    run = runs[0]
    with (run / "metrics.csv").open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        header, rows = reader.fieldnames, list(reader)
    jsonl = [json.loads(line) for line in (run / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    return run, header, rows, jsonl


def _check_run(root, cfg, updates=2):
    run, header, rows, jsonl = _read_metrics(root)
    assert header == LEGACY_FIELDNAMES                                          # metric columns are unchanged
    assert [r["mode"] for r in rows] == ["train", "eval"] * updates
    assert [int(r["update"]) for r in rows] == [u for u in range(1, updates + 1) for _ in (0, 1)]
    assert len(jsonl) == len(rows) and [j["mode"] for j in jsonl] == [r["mode"] for r in rows]
    for row in rows:
        for key in ("reward", "coverage"):
            assert math.isfinite(float(row[key])), (row["mode"], key)
        if row["mode"] == "train":
            for key in ("policy_loss", "value_loss", "entropy", "approx_kl", "clip_frac", "entropy_coef", "lr"):
                assert math.isfinite(float(row[key])), key
            assert float(row["entropy"]) > 0.0
        else:
            for key in ("steps", "invalid_goals", "collisions"):
                assert math.isfinite(float(row[key])), key
    saved = json.loads((run / "config.json").read_text(encoding="utf-8"))
    assert saved == json.loads(json.dumps(train.asdict(cfg)))
    log = (run / "train.log").read_text(encoding="utf-8")
    assert "configuration summary" in log and "rollout memory" in log and f"agent_001 .. agent_{cfg.num_agents:03d}" in log
    shared = next((root / "logs").glob("*/train.log")).parent.name       # logs/<run_naming name>/train.log
    assert shared == run_name_for(run.name.rsplit("_", 2)[1] + "_" + run.name.rsplit("_", 2)[2],
                                  saved, cfg.run_name)
    for name in ("best_masked_ippo_frontier.pth", "last_masked_ippo_frontier.pth"):
        assert (root / "checkpoints" / name).is_file(), name
    return run, rows, log


def _check_checkpoint(root, cfg, aux_dim, size):
    ckpt = torch.load(root / "checkpoints" / "last_masked_ippo_frontier.pth", map_location="cpu", weights_only=False)
    assert ckpt["config"] == train.asdict(cfg)                                  # new fields are part of the config dict
    assert set(ckpt) == {"model_state_dict", "config"}
    model = MARLActorCriticMasked(size[0], size[1], cfg.hidden_dim, aux_dim=aux_dim)
    model.load_state_dict(ckpt["model_state_dict"], strict=True)
    assert all(torch.isfinite(p).all() for p in model.parameters())
    best = torch.load(root / "checkpoints" / "best_masked_ippo_frontier.pth", map_location="cpu", weights_only=False)
    assert set(best) == {"model_state_dict", "config", "eval_stats"} and math.isfinite(best["eval_stats"]["reward"])
    return model


def test_smoke_default_legacy_configuration(tmp_path, monkeypatch):
    name = "pytest_legacy_" + uuid.uuid4().hex[:8]
    cfg = PPOConfig(total_updates=2, rollout_steps=4, minibatch_size=8, eval_interval=1, num_eval_episodes=1,
                    max_episode_steps=12, hidden_dim=16, cuda=False, run_name=name)
    assert cfg.num_agents == 4 and cfg.obs_mode == "map" and cfg.reward_preset == "legacy" and not cfg.aux_obs
    before = _repo_state((name,))
    monkeypatch.chdir(tmp_path)
    train.train(cfg)
    monkeypatch.undo()
    run, rows, log = _check_run(tmp_path, cfg)
    assert run.name.startswith(name + "_")
    assert "aux_dim=0" in log and "50x30 cells" in log and "execution     : grid" in log
    model = _check_checkpoint(tmp_path, cfg, aux_dim=0, size=(50, 30))
    assert model.aux_dim == 0
    assert not (run / "fault_metrics.jsonl").exists() and "Faults |" not in log and "EvalFaults" not in log
    assert _repo_state((name,)) == before and before[0] == []                   # nothing was written into the repository


def test_smoke_run_is_reproducible_for_a_fixed_seed(tmp_path, monkeypatch):
    name = "pytest_repro_" + uuid.uuid4().hex[:8]
    cfg = PPOConfig(total_updates=2, rollout_steps=4, minibatch_size=8, eval_interval=1, num_eval_episodes=1,
                    max_episode_steps=10, hidden_dim=16, cuda=False, run_name=name, seed=5)
    tables = []
    for label in ("first", "second"):
        work = tmp_path / label
        work.mkdir()
        monkeypatch.chdir(work)
        train.train(cfg)
        monkeypatch.undo()
        _, _, rows, _ = _read_metrics(work)
        tables.append(rows)
    assert tables[0] == tables[1] and len(tables[0]) == 4
    a = torch.load(tmp_path / "first" / "checkpoints" / "last_masked_ippo_frontier.pth", map_location="cpu", weights_only=False)
    b = torch.load(tmp_path / "second" / "checkpoints" / "last_masked_ippo_frontier.pth", map_location="cpu", weights_only=False)
    assert all(torch.equal(a["model_state_dict"][k], b["model_state_dict"][k]) for k in a["model_state_dict"])


def test_smoke_extended_configuration(tmp_path, monkeypatch):
    name = "pytest_ext_" + uuid.uuid4().hex[:8]
    cfg = PPOConfig(
        num_agents=16, map_width=246, map_height=146, map_tiles_x=5, map_tiles_y=5, obs_mode="local", neighbor_obs="knn",
        aux_obs=True, reward_preset="v2", fault_preset="mixed", comm_preset="mesh",
        fault_json='{"schedule": [[1, 2, "shutdown"], [2, 5, "actuator"]]}',
        total_updates=2, rollout_steps=4, minibatch_size=16, ppo_epochs=1, eval_interval=1, num_eval_episodes=1,
        max_episode_steps=8, hidden_dim=16, cuda=False, run_name=name)
    updates = []
    real_update = train.ppo_update

    def spy(model, optimizer, buffer, advantages, returns, cfg_, device, update_idx):
        stats = real_update(model, optimizer, buffer, advantages, returns, cfg_, device, update_idx)
        updates.append((buffer.active_array().copy(), len(buffer.aux), buffer.obs[0].shape, stats))
        return stats

    monkeypatch.setattr(train, "ppo_update", spy)
    before = _repo_state((name,))
    monkeypatch.chdir(tmp_path)
    train.train(cfg)
    monkeypatch.undo()
    run, rows, log = _check_run(tmp_path, cfg)
    assert "246x146 cells, tiles 5x5" in log and "local (window 33)" in log and "aux_dim=46" in log
    assert "reward=v2, fault=mixed, comm=mesh" in log and "agent_016" in log
    _check_checkpoint(tmp_path, cfg, aux_dim=46, size=(33, 33))
    # the update saw [N, 5, 33, 33] observations, aux vectors, and (from the second step of the first rollout on) failed agents
    assert len(updates) == 2
    active, n_aux, obs_shape, _ = updates[0]
    assert obs_shape == (16, 5, 33, 33) and n_aux == 4
    assert active.shape == (4, 16) and not active[1:, 2].any() and not active[2:, 5].any()   # the two scheduled faults
    assert 0.0 < updates[0][3]["active_frac"] < 1.0
    assert all(math.isfinite(v) for _, _, _, stats in updates for v in stats.values())
    # faults and communication are on, so fault_metrics.jsonl records every update and every evaluation
    fault_rows = [json.loads(line) for line in (run / "fault_metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [r["mode"] for r in fault_rows] == ["train", "eval", "train", "eval"]
    first = fault_rows[0]
    assert first["fault_events"].get("scheduled/SHUTDOWN") == 1 and first["fault_events"].get("scheduled/ACTUATOR_FAILED") == 1
    assert first["active_frac"] == updates[0][3]["active_frac"]
    assert first["comm_components"] >= 1.0 and 0.0 < first["comm_largest_fraction"] <= 1.0
    evals = [r for r in fault_rows if r["mode"] == "eval"]
    for row in evals:
        assert row["episodes"] == 1 and sum(row["outcomes"].values()) == 1 and len(row["non_active_end"]) == 1
        assert row["fault_cap"] == 4 and row["cap_reached_episodes"] in (0, 1)   # mixed: max_failed_fraction 0.25 of 16
        assert row["non_active_end"][0] >= 1                                     # the scheduled shutdown at step 1
    assert log.count("EvalFaults | Upd") == 2
    assert _repo_state((name,)) == before and before[0] == []


def test_smoke_extended_command_line_through_main(tmp_path, monkeypatch):
    name = "pytest_cli_" + uuid.uuid4().hex[:8]
    argv = [
        "--num-agents", "8", "--map-tiles", "2x2", "--obs-mode", "local", "--local-window", "17", "--neighbor-obs", "knn",
        "--knn-k", "4", "--aux-obs", "--reward-preset", "v2", "--fault-preset", "mixed", "--comm-preset", "mesh",
        "--reward-json", '{"collision_wall_penalty": -1.5}', "--fault-json", '{"schedule": [[1, 3, "shutdown"]]}',
        "--comm-json", '{"comm_range": 25}', "--total-updates", "2", "--rollout-steps", "4", "--minibatch-size", "8",
        "--ppo-epochs", "1", "--eval-interval", "1", "--num-eval-episodes", "1", "--max-episode-steps", "8",
        "--hidden-dim", "16", "--no-cuda", "--seed", "3", "--run-name", name,
    ]
    before = _repo_state((name,))
    monkeypatch.chdir(tmp_path)
    train.main(argv)
    monkeypatch.undo()
    cfg = train.parse_args(argv)
    run, rows, log = _check_run(tmp_path, cfg)
    assert "99x59 cells, tiles 2x2" in log and "local (window 17)" in log and "aux_dim=26" in log
    assert "collision_wall_penalty" in log and "comm_range" in log
    ckpt_model = _check_checkpoint(tmp_path, cfg, aux_dim=4 * 5 + 6, size=(17, 17))
    assert ckpt_model.aux_dim == 26
    saved = torch.load(tmp_path / "checkpoints" / "last_masked_ippo_frontier.pth", map_location="cpu", weights_only=False)["config"]
    assert saved["map_tiles_x"] == 2 and saved["obs_mode"] == "local" and saved["aux_obs"] is True and saved["seed"] == 3
    assert json.loads(saved["reward_json"]) == {"collision_wall_penalty": -1.5}
    assert _repo_state((name,)) == before and before[0] == []


def test_smoke_kinematic_execution_through_the_command_line(tmp_path, monkeypatch):
    """The kinematic backend behind --execution-mode (skipped while the environment does not provide it)."""
    name = "pytest_kin_" + uuid.uuid4().hex[:8]
    argv = [
        "--num-agents", "6", "--execution-mode", "kinematic", "--global-planner", "astar", "--local-planner", "orca",
        "--safety-filter", "cbf", "--controller", "pid", "--obs-mode", "local", "--local-window", "17",
        "--total-updates", "2", "--rollout-steps", "4", "--minibatch-size", "8", "--ppo-epochs", "1", "--eval-interval", "1",
        "--num-eval-episodes", "1", "--max-episode-steps", "6", "--hidden-dim", "16", "--no-cuda", "--run-name", name,
    ]
    try:
        train.make_env(train.parse_args(argv))
    except NotImplementedError as exc:
        pytest.skip(f"kinematic backend not available yet: {exc}")
    before = _repo_state((name,))
    monkeypatch.chdir(tmp_path)
    train.main(argv)
    monkeypatch.undo()
    cfg = train.parse_args(argv)
    _, _, log = _check_run(tmp_path, cfg)
    assert "kinematic (global=astar, local=orca, safety=cbf, controller=pid)" in log
    _check_checkpoint(tmp_path, cfg, aux_dim=0, size=(17, 17))
    assert _repo_state((name,)) == before and before[0] == []
