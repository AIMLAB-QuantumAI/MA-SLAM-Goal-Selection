"""Regression tests for visualize_episode.py's large-scale/local/aux support.

Before this fix, ``make_env_from_cfg`` silently rebuilt every checkpoint on the legacy 1x1-tile map-mode env, so a
checkpoint trained with ``map_tiles > 1x1``, ``obs_mode="local"`` or ``aux_obs=True`` crashed (or, worse, ran with
mis-decoded goal cells) when played back here. These tests pin that scenario down directly instead of only via a
manual CLI smoke test.
"""
import dataclasses

import numpy as np
import pytest
import torch

from train import PPOConfig, build_model, make_env

import visualize_episode as viz


def _local_cfg(**overrides) -> PPOConfig:
    base = dict(num_agents=3, map_tiles_x=2, map_tiles_y=2, obs_mode="local", local_window=15,
                neighbor_obs="knn", knn_k=4, aux_obs=True, max_episode_steps=5, seed=3)
    base.update(overrides)
    return PPOConfig(**base)


def test_make_env_from_cfg_matches_train_make_env_for_a_tiled_local_aux_config():
    cfg = _local_cfg()
    a = viz.make_env_from_cfg(cfg)
    b = make_env(cfg)
    assert (a.map_width, a.map_height, a.map_tiles, a.obs_mode, a.local_window, a.aux_dim) == \
           (b.map_width, b.map_height, b.map_tiles, b.obs_mode, b.local_window, b.aux_dim)


def test_build_trained_model_matches_train_build_model_shape_and_loads_weights():
    cfg = _local_cfg()
    env = make_env(cfg)
    trained = build_model(env, cfg)
    checkpoint = {"model_state_dict": trained.state_dict(), "config": dataclasses.asdict(cfg)}
    loaded = viz.build_trained_model(env, cfg, checkpoint, torch.device("cpu"))
    assert loaded.aux_dim == trained.aux_dim == env.aux_dim > 0
    assert (loaded.map_width, loaded.map_height) == (env.local_window, env.local_window)
    for (n1, p1), (n2, p2) in zip(trained.state_dict().items(), loaded.state_dict().items()):
        assert n1 == n2 and torch.equal(p1, p2)


def test_load_checkpoint_reads_back_the_config_it_was_saved_with(tmp_path):
    cfg = _local_cfg(seed=9)
    env = make_env(cfg)
    model = build_model(env, cfg)
    path = tmp_path / "ckpt.pth"
    torch.save({"model_state_dict": model.state_dict(), "config": dataclasses.asdict(cfg)}, path)

    raw, meta, cfg2 = viz.load_checkpoint(path, torch.device("cpu"))
    assert (cfg2.obs_mode, cfg2.map_tiles_x, cfg2.aux_obs, cfg2.seed) == ("local", 2, True, 9)
    assert meta["config"] == dataclasses.asdict(cfg)
    assert "model_state_dict" in raw


def test_load_checkpoint_defaults_the_config_for_a_bare_state_dict(tmp_path):
    """A bare ``model.state_dict()`` is itself an ``OrderedDict`` (a ``dict``), so it has no "config" key to read and
    ``cfg`` falls back to defaults -- it is not mistaken for an empty/missing checkpoint."""
    cfg = PPOConfig(num_agents=2, seed=1)
    env = make_env(cfg)
    model = build_model(env, cfg)
    path = tmp_path / "bare.pth"
    torch.save(model.state_dict(), path)  # no wrapping dict at all -- the other checkpoint format load_model supports

    raw, meta, cfg2 = viz.load_checkpoint(path, torch.device("cpu"))
    assert "config" not in meta and cfg2 == PPOConfig()
    assert set(raw.keys()) == set(model.state_dict().keys())


def test_decode_goal_xy_matches_envs_own_decode_in_local_mode():
    cfg = _local_cfg()
    env = make_env(cfg)
    obs, info = env.reset(seed=5)
    mask = np.asarray(info["action_mask"], dtype=bool)
    rng = np.random.default_rng(0)
    action_flat = np.array([int(rng.choice(np.flatnonzero(row))) for row in mask], dtype=np.int64)

    goals = viz.decode_goal_xy(env, action_flat)
    goal_xy, _mask_flat, decoded = env._decode_actions(action_flat)
    assert decoded.all()
    assert goals == [(int(x), int(y)) for x, y in goal_xy]

    for agent_id, flat in enumerate(action_flat):
        assert viz.flat_to_goal_xy(env, agent_id, int(flat)) == goals[agent_id]


def test_decode_goal_xy_is_the_plain_map_decode_outside_local_mode():
    cfg = PPOConfig(num_agents=3, seed=1)
    env = make_env(cfg)
    env.reset(seed=1)
    action_flat = np.array([5, 100, 42], dtype=np.int64)
    assert viz.decode_goal_xy(env, action_flat) == [
        (5 % env.map_width, 5 // env.map_width),
        (100 % env.map_width, 100 // env.map_width),
        (42 % env.map_width, 42 // env.map_width),
    ]


def test_trained_actions_requires_aux_when_the_model_was_built_with_aux_dim():
    cfg = _local_cfg()
    env = make_env(cfg)
    model = build_model(env, cfg)
    obs, info = env.reset(seed=2)
    mask = np.asarray(info["action_mask"], dtype=bool)
    with pytest.raises(ValueError):
        viz.trained_actions(model, obs, mask, torch.device("cpu"), stochastic=False)  # no aux -> must fail loudly
    actions = viz.trained_actions(model, obs, mask, torch.device("cpu"), stochastic=False, aux=info["aux"])
    assert actions.shape == (cfg.num_agents,)


@pytest.mark.parametrize("overrides", [{}, {"num_agents": 8, "map_tiles_x": 1, "map_tiles_y": 1, "obs_mode": "map",
                                          "neighbor_obs": "all", "aux_obs": False}])
def test_decision_probe_shares_add_up_to_the_cells_the_env_revealed(overrides):
    """The per-agent discovery shares visualize_episode.py records come from env.py internals; they must sum to the
    step's new_free + new_obstacles, or the per-agent exploration curves would silently stop meaning anything."""
    cfg = _local_cfg(max_episode_steps=12, **overrides)
    env = viz.make_env_from_cfg(cfg)
    probe = viz.DecisionProbe(env)
    assert probe.available
    obs, info = env.reset(seed=cfg.seed)
    rng = np.random.default_rng(0)
    seen_moves = 0
    for _ in range(cfg.max_episode_steps):
        mask = np.asarray(info["action_mask"], dtype=bool)
        action_flat = np.array([int(rng.choice(np.flatnonzero(row))) for row in mask], dtype=np.int64)
        probe.clear()
        obs, rewards, terminated, truncated, info = env.step(action_flat)
        assert probe.discovered.shape == (cfg.num_agents,) and (probe.discovered >= 0).all()
        assert probe.discovered.sum() == pytest.approx(info["new_free"] + info["new_obstacles"], abs=1e-3)
        seen_moves += int(probe.moved.sum())
        if terminated or truncated:
            break
    assert seen_moves > 0


def test_draw_frame_accepts_a_custom_title_and_no_goals(tmp_path):
    cfg = _local_cfg()
    env = viz.make_env_from_cfg(cfg)
    _, info = env.reset(seed=cfg.seed)
    out = tmp_path / "initial_map.png"
    viz.draw_frame(env, info, [], [[tuple(map(int, p))] for p in env.agent_positions], out, 0, 0.0,
                   show_coverage_badge=True, title="initial state")
    assert out.stat().st_size > 0


def test_a_full_episode_runs_end_to_end_on_a_tiled_local_aux_env():
    """The scenario the audit flagged as crashing: map_tiles > 1x1, obs_mode="local", aux_obs=True, trained policy."""
    cfg = _local_cfg(max_episode_steps=3)
    env = viz.make_env_from_cfg(cfg)
    model = build_model(env, cfg)
    obs, info = env.reset(seed=cfg.seed)
    for _ in range(cfg.max_episode_steps):
        action_flat = viz.trained_actions(model, obs, np.asarray(info["action_mask"], dtype=bool),
                                           torch.device("cpu"), stochastic=False, aux=info["aux"])
        goals_xy = viz.decode_goal_xy(env, action_flat)
        assert len(goals_xy) == cfg.num_agents
        obs, rewards, terminated, truncated, info = env.step(action_flat)
        if terminated or truncated:
            break
