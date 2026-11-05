"""Bounded CPU contracts only: no optimizer, train(), or episode trajectory."""
import json
from pathlib import Path

import numpy as np
import pytest

from env import MultiAgentExplorationEnv
from sim2d.external_maps import load_external_map, build_map_plan, EpisodeMapEnv
from sim2d.external_training import prepare_run, validate_prepared_run, launch_prepared_run


def make_npz(path, shape=(19, 23), partial=False):
    gt = np.full(shape, -1, dtype=np.int8)
    gt[1:-1, 1:-1] = 0
    target = gt == 0
    if partial:
        target[:, :shape[1] // 2] = False
    np.savez_compressed(path, gt_map=gt, evaluation_mask=target,
                        unknown_mask=np.zeros(shape, dtype=bool))
    return path


def test_loader_preserves_non_target_free_and_validates_hash(tmp_path):
    path = make_npz(tmp_path / 'a.npz', partial=True)
    loaded = load_external_map(path)
    assert loaded.gt_map[5, 3] == 0
    assert not loaded.evaluation_mask[5, 3]
    assert loaded.metadata['target_reachable_fraction'] == 1
    with pytest.raises(ValueError, match='SHA-256'):
        load_external_map(path, expected_sha256='0' * 64)


@pytest.mark.parametrize('bad', ['encoding', 'mask', 'unknown', 'empty'])
def test_reject_invalid_inputs(tmp_path, bad):
    gt = np.zeros((9, 11), np.int8)
    mask = np.ones_like(gt, bool)
    unknown = np.zeros_like(mask)
    if bad == 'encoding': gt[1, 1] = 1
    if bad == 'mask': mask = np.ones((3, 3), bool)
    if bad == 'unknown': unknown[1, 1] = True
    if bad == 'empty': mask[:] = False
    path = tmp_path / 'bad.npz'
    np.savez(path, gt_map=gt, evaluation_mask=mask, unknown_mask=unknown)
    with pytest.raises(ValueError): load_external_map(path)


def test_arbitrary_shape_buffers_spawn_and_target_count(tmp_path):
    loaded = load_external_map(make_npz(tmp_path / 'a.npz', partial=True), spawn_clearance_cells=1)
    env = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=loaded)
    assert env.gt_map.shape == env.global_map.shape == (19, 23)
    assert env.visit_counts.shape == (2, 19, 23)
    assert env.observation_space.shape == (2, 5, 9, 9)
    assert env._free_space_total == loaded.evaluation_mask.sum()
    env.global_map[:] = env.FREE
    assert env._count_evaluation_free() == env._free_space_total
    env.np_random = np.random.default_rng(3)
    env._spawn_agents()
    for x, y in env.agent_positions:
        assert loaded.spawn_mask[y, x]
    assert len(set(map(tuple, env.agent_positions))) == 2
    assert np.all(env.gt_map == loaded.gt_map)


def test_disconnected_target_is_not_silently_renormalized(tmp_path):
    gt = np.full((9, 15), -1, np.int8)
    gt[1:8, 1:7] = 0
    gt[1:8, 9:14] = 0
    path = tmp_path / 'islands.npz'
    np.savez(path, gt_map=gt, evaluation_mask=gt == 0, unknown_mask=np.zeros_like(gt, bool))
    loaded = load_external_map(path)
    assert loaded.evaluation_mask.sum() == 77
    assert loaded.metadata['target_reachable_fraction'] == pytest.approx(42 / 77)
    assert not loaded.spawn_mask[:, 9:].any()


def test_plan_rejects_train_validation_duplicates_and_test_leakage(tmp_path):
    a = make_npz(tmp_path / 'a.npz')
    b = make_npz(tmp_path / 'b.npz', shape=(21, 25))
    with pytest.raises(ValueError, match='overlap|duplicate'):
        build_map_plan(train_paths=[str(a)], validation_paths=[str(a)])
    catalog = tmp_path / 'catalog.json'
    catalog.write_text(json.dumps({'records': [dict(id='heldout', prepared_file='a.npz',
                      split='test_id', group='x', dataset='test', shape_hw=[19, 23])]}))
    with pytest.raises(ValueError, match='split'):
        build_map_plan(map_root=tmp_path, catalog_path=catalog, train_paths=[str(a)],
                       validation_paths=[str(b)])


def test_episode_map_switching_keeps_local_policy_shape(tmp_path, monkeypatch):
    a = make_npz(tmp_path / 'a.npz')
    b = make_npz(tmp_path / 'b.npz', shape=(21, 25))
    c = make_npz(tmp_path / 'c.npz', shape=(17, 21))
    plan = build_map_plan(train_paths=[str(a), str(b)], validation_paths=[str(c)])
    manifest = tmp_path / 'maps.json'
    manifest.write_text(json.dumps(plan))
    # Exercise map selection/reset wiring without sensing or movement.
    monkeypatch.setattr(MultiAgentExplorationEnv, 'reset', lambda self, seed=None, options=None:
                        (np.zeros(self.observation_space.shape), {'action_mask': np.ones((2, 81), bool)}))
    env = EpisodeMapEnv(manifest, 'train', dict(num_agents=2, obs_mode='local', local_window=9))
    sequence = []
    for seed in range(8):
        obs, info = env.reset(seed=seed)
        assert obs.shape == (2, 5, 9, 9)
        sequence.append(info['source_map']['id'])
        assert env.gt_map.shape in [(19, 23), (21, 25)]
    assert len(set(sequence)) == 2
    obs, info = env.reset(seed=0)
    assert info['source_map']['id'] == sequence[0]


def test_legacy_constructor_retains_tile_and_unknown_belief():
    env = MultiAgentExplorationEnv(num_agents=2)
    assert env.gt_map.shape == (30, 50)
    assert np.all(env.global_map == env.UNKNOWN)
    assert env._free_space_total == np.count_nonzero(env.gt_map == 0)


def test_preparation_and_launcher_isolate_all_writes_without_training(tmp_path, monkeypatch):
    import train
    a = make_npz(tmp_path / 'a.npz')
    b = make_npz(tmp_path / 'b.npz', shape=(21, 25))
    opts = dict(obs_mode='local', local_window=9, num_agents=2, cuda=False, num_eval_episodes=1)
    maps = dict(train_paths=[str(a)], validation_paths=[str(b)])
    run = prepare_run(opts, maps, output_root=tmp_path / 'output')
    assert not (run / 'checkpoints').exists()
    cfg = validate_prepared_run(run)
    assert train.resolved_map_size(cfg) == (25, 21)
    assert train.make_env(cfg).map_report['id'] == 'a'
    assert train.make_env(cfg, evaluation=True).map_report['id'] == 'b'
    # Direct entry point cannot write the project's shared checkpoints.
    with pytest.raises(ValueError, match='isolated cwd'): train.train(cfg)
    called = []
    def fake_train(config):
        called.append(Path.cwd())
        from sim2d.external_training import assert_isolated_training
        assert_isolated_training(config)
    monkeypatch.setattr(train, 'train', fake_train)
    previous = Path.cwd()
    launch_prepared_run(run)  # mocked: never enters training or an optimizer
    assert called == [run]
    assert Path.cwd() == previous
    with pytest.raises(FileExistsError): launch_prepared_run(run)


def test_prepared_identity_detects_changed_map(tmp_path):
    a = make_npz(tmp_path / 'a.npz')
    b = make_npz(tmp_path / 'b.npz', shape=(21, 25))
    run = prepare_run(dict(obs_mode='local', num_agents=2, cuda=False),
                      dict(train_paths=[str(a)], validation_paths=[str(b)]), output_root=tmp_path / 'out')
    make_npz(a, shape=(23, 27))
    with pytest.raises(ValueError, match='SHA-256'): validate_prepared_run(run)


def test_validation_cycle_uses_every_map_once(tmp_path, monkeypatch):
    a = make_npz(tmp_path / 'a.npz')
    b = make_npz(tmp_path / 'b.npz', shape=(21, 25))
    c = make_npz(tmp_path / 'c.npz', shape=(17, 21))
    plan = build_map_plan(train_paths=[str(a)], validation_paths=[str(b), str(c)])
    manifest = tmp_path / 'maps.json'
    manifest.write_text(json.dumps(plan))
    monkeypatch.setattr(MultiAgentExplorationEnv, 'reset', lambda self, seed=None, options=None: (None, {}))
    env = EpisodeMapEnv(manifest, 'validation', dict(num_agents=2, obs_mode='local', local_window=9))
    ids = [env.reset(seed=10000 + i)[1]['source_map']['id'] for i in range(2)]
    assert set(ids) == {'b', 'c'}


def test_local_model_consumes_two_native_shapes_without_optimizer(tmp_path):
    import torch
    from train import PPOConfig, build_model
    torch.set_num_threads(1)
    model = None
    for i, shape in enumerate([(19, 23), (27, 31)]):
        env = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9,
                                      map_source=make_npz(tmp_path / f'{i}.npz', shape=shape))
        if model is None: model = build_model(env, PPOConfig(hidden_dim=32))
        with torch.no_grad():
            logits, values = model(torch.zeros(env.observation_space.shape), torch.ones((2, 81), dtype=torch.bool))
        assert logits.shape == (2, 81)
        assert values.numel() == 2


def test_component_external_path_is_connected(tmp_path):
    from sim2d.component_maps import ComponentMapEnv
    env = ComponentMapEnv(map_source=make_npz(tmp_path / 'a.npz'), obs_mode='local', neighbor_obs='knn')
    assert env.beliefs.shape == (4, 19, 23)


def test_target_mask_does_not_change_policy_observation(tmp_path):
    a = make_npz(tmp_path / 'a.npz')
    b = make_npz(tmp_path / 'b.npz', partial=True)
    envs = [MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=p) for p in (a, b)]
    for env in envs:
        env.np_random = np.random.default_rng(9)
        env._spawn_agents()
    # No reset, sensing or motion: identical beliefs and positions with different scoring masks.
    assert np.array_equal(envs[0]._get_obs(), envs[1]._get_obs())
    assert np.array_equal(envs[0]._ensure_derived().masks, envs[1]._ensure_derived().masks)


def test_copied_heldout_file_cannot_bypass_catalogue_split(tmp_path):
    import shutil
    from sim2d.external_maps import sha256
    heldout = make_npz(tmp_path / 'heldout.npz')
    copied = tmp_path / 'copied.npz'
    shutil.copyfile(heldout, copied)
    validation = make_npz(tmp_path / 'val.npz', shape=(21, 25))
    catalog = tmp_path / 'catalog.json'
    catalog.write_text(json.dumps({'records': [dict(id='test', prepared_file='heldout.npz',
                       prepared_sha256=sha256(heldout), split='test_id')]}))
    with pytest.raises(ValueError, match='split'):
        build_map_plan(map_root=tmp_path, catalog_path=catalog,
                       train_paths=[str(copied)], validation_paths=[str(validation)])


def test_episode_identity_log_uses_selected_map_without_rollout(tmp_path, monkeypatch):
    a = make_npz(tmp_path / 'a.npz')
    b = make_npz(tmp_path / 'b.npz', shape=(21, 25))
    plan = build_map_plan(train_paths=[str(a)], validation_paths=[str(b)])
    manifest = tmp_path / 'map_manifest.json'
    manifest.write_text(json.dumps(plan))
    (tmp_path / 'TRAINING_STARTED.lock').touch()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(MultiAgentExplorationEnv, 'reset', lambda self, seed=None, options=None: (None, {}))
    monkeypatch.setattr(MultiAgentExplorationEnv, 'step', lambda self, actions:
                        (None, np.array([1., 3.]), True, False, dict(coverage=0.96, step_count=1)))
    env = EpisodeMapEnv(manifest, 'train', dict(num_agents=2, obs_mode='local', local_window=9))
    env.reset(seed=2)
    env.step([0, 0])  # mocked transition only; never calls movement/sensing kernels
    entries = [json.loads(line) for line in (tmp_path / 'map_episodes.jsonl').read_text().splitlines()]
    assert [r['event'] for r in entries] == ['reset', 'end']
    assert entries[0]['map']['id'] == entries[1]['map_id'] == 'a'
    assert entries[1]['reward'] == 2
