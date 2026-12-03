"""External-map component/task configuration contracts. No optimizer or episode rollout."""
import json
from dataclasses import replace

import numpy as np
import pytest

from sim2d.comm import CommConfig
from sim2d.component_maps import ComponentMapEnv
from sim2d.external_maps import load_external_map
from sim2d.tasks import TaskSyncConfig, TaskSyncEnv, place_tasks_in_mask
from sim2d.research_environments import validate_training_contract, map_environment_kwargs
from train import PPOConfig, make_env, validate_config
from sim2d.faults import AgentStatus


def source(tmp_path, partial=False):
    gt = np.full((21, 31), -1, np.int8)
    gt[1:-1, 1:-1] = 0
    mask = gt == 0
    if partial: mask[:, :15] = False
    path = tmp_path / 'map.npz'
    np.savez(path, gt_map=gt, evaluation_mask=mask, unknown_mask=np.zeros_like(mask))
    return load_external_map(path)


def test_external_component_coverage_uses_same_target_mask(tmp_path):
    loaded = source(tmp_path, partial=True)
    env = ComponentMapEnv(num_agents=2, map_source=loaded, obs_mode='local', neighbor_obs='knn')
    belief = np.ones_like(env.gt_map)
    assert env._coverage_of(belief) == 1.0
    belief[:, 15:] = 0
    assert env._coverage_of(belief) == 0.0


def test_arbitrary_map_task_placement_and_independent_seed(tmp_path):
    loaded = source(tmp_path, partial=True)
    a = place_tasks_in_mask(loaded.evaluation_mask, 9, 7, excluded=[(17, 2)], task_seed=12)
    assert a.shape == (9, 2)
    assert len(set(map(tuple, a))) == 9
    assert (17, 2) not in set(map(tuple, a))
    assert all(loaded.evaluation_mask[y, x] for x, y in a)
    assert np.array_equal(a, place_tasks_in_mask(loaded.evaluation_mask, 9, 7, [(17, 2)], task_seed=12))
    assert not np.array_equal(a, place_tasks_in_mask(loaded.evaluation_mask, 9, 7, task_seed=13))
    with pytest.raises(ValueError): place_tasks_in_mask(loaded.evaluation_mask, 10000, 7)


def test_factory_and_training_contract_are_explicit():
    cfg = PPOConfig(env_variant='component', obs_mode='local', neighbor_obs='knn',
                    comm_preset='mesh', reward_json='{"frontier_utility_coef": 0}')
    assert isinstance(make_env(cfg), ComponentMapEnv)
    validate_training_contract(cfg)
    tasks = replace(cfg, env_variant='task_assignment', task_json='{"total_tasks": 8, "task_seed": 11}')
    assert isinstance(make_env(tasks), TaskSyncEnv)
    with pytest.raises(ValueError, match='evaluation-only'): validate_training_contract(tasks)
    with pytest.raises(ValueError, match='frontier_utility_coef'):
        validate_training_contract(replace(cfg, reward_json=None))


def test_meter_range_requires_trustworthy_resolution():
    base = dict(comm_config=CommConfig(enabled=True, comm_range=30))
    out = map_environment_kwargs(base, dict(resolution_m_per_cell=0.05, resolution_status='chosen rasterization'), 2.0)
    assert out['comm_config'].comm_range == 40
    assert base['comm_config'].comm_range == 30
    for meta in [dict(resolution_m_per_cell=None), dict(resolution_m_per_cell=0.05, resolution_status='inferred')]:
        with pytest.raises(ValueError, match='resolution'): map_environment_kwargs(base, meta, 2.0)
    assert map_environment_kwargs(base, dict(resolution_m_per_cell=0.05, resolution_status='inferred'), 2.0,
                                  allow_inferred=True)['comm_config'].comm_range == 40


def test_oracle_and_invalid_component_configs_rejected():
    cfg = PPOConfig(env_variant='component', obs_mode='local', neighbor_obs='knn')
    for changed in [dict(neighbor_obs='all'), dict(execution_mode='kinematic'), dict(relay_policy='greedy_cds')]:
        with pytest.raises(ValueError): validate_config(replace(cfg, **changed))
    with pytest.raises(ValueError, match='oracle'):
        validate_config(replace(cfg, env_variant='task_assignment', task_json='{"sync_period": 5}'))


def test_hidden_components_cannot_share_task_completion(tmp_path):
    loaded = source(tmp_path)
    env = TaskSyncEnv(num_agents=2, map_source=loaded, obs_mode='local', neighbor_obs='knn',
                      comm_config=CommConfig(enabled=True, comm_range=2),
                      task_sync=TaskSyncConfig(total_tasks=3, task_seed=12))
    env.agent_positions[:] = [[3, 4], [25, 4]]
    env._prev_status[:] = 0
    env._tasks_ready = True
    env.done_known = np.array([[True, False, False], [False, False, False]])
    env.beliefs[0, 3, 3] = 1
    env.beliefs[1, 3, 25] = 1
    _, groups = env._share(env.agent_positions, np.zeros(2, np.int8))
    assert len(groups) == 2
    assert not env.done_known[1, 0]
    assert env.beliefs[1, 3, 3] == 0
    env.agent_positions[:] = [[3, 4], [4, 4]]
    _, groups = env._share(env.agent_positions, np.zeros(2, np.int8))
    assert len(groups) == 1
    assert env.done_known[1, 0]
    assert env.beliefs[1, 3, 3] == 1


def test_task_exclusivity_is_local_and_unknown_completion_is_not_oracle(tmp_path):
    env = TaskSyncEnv(num_agents=2, map_source=source(tmp_path), obs_mode='local', neighbor_obs='knn',
                      comm_config=CommConfig(enabled=True, comm_range=2), task_sync=TaskSyncConfig(total_tasks=1))
    env.task_xy = np.array([[12, 4]], np.int64)
    env.task_done = np.array([True])
    env.done_known = np.array([[True], [False]])
    env.owner_known = np.full((2, 1), -1)
    env.beliefs[:, 4, 12] = 1
    env.agent_positions[:] = [[3, 4], [25, 4]]
    assert env._assign(np.zeros(2, np.int8)).tolist() == [-1, 0]
    env.done_known[:] = False
    assert env._assign(np.zeros(2, np.int8)).tolist() == [0, 0]
    env.agent_positions[:] = [[3, 4], [4, 4]]
    assert np.count_nonzero(env._assign(np.zeros(2, np.int8)) >= 0) == 1


def test_shutdown_loses_unshared_coverage_but_actuator_failure_retains_it(tmp_path):
    env = ComponentMapEnv(num_agents=2, map_source=source(tmp_path), obs_mode='local', neighbor_obs='knn')
    env.beliefs[0, 3, 3] = 1
    env.beliefs[1, 3, 25] = 1
    status = np.array([AgentStatus.ACTIVE, AgentStatus.ACTUATOR_FAILED], np.int8)
    env._rebuild_alive_union(status)
    assert env._count_evaluation_free() == 2
    status[1] = AgentStatus.SHUTDOWN
    env._rebuild_alive_union(status)
    assert env._count_evaluation_free() == 1


def test_external_task_reset_uses_reachable_mask_without_sensor_rollout(tmp_path, monkeypatch):
    from sim2d.coordination import CoordinatedEnv
    loaded = source(tmp_path, partial=True)
    env = TaskSyncEnv(num_agents=2, map_source=loaded, obs_mode='local', neighbor_obs='knn',
                      task_sync=TaskSyncConfig(total_tasks=8, task_seed=31))
    env.agent_positions[:] = [[17, 3], [18, 3]]
    monkeypatch.setattr(CoordinatedEnv, 'reset', lambda self, seed=None, options=None: (None, {}))
    _, info = env.reset(seed=7)
    assert info['tasks_total'] == 8 and info['primary_objective'] == 'coverage'
    assert all(loaded.evaluation_mask[y, x] for x, y in env.task_xy)
    assert not set(map(tuple, env.task_xy)) & set(map(tuple, env.agent_positions))


def test_assignment_off_control_retains_tasks_and_policy_goals(tmp_path):
    env = TaskSyncEnv(num_agents=2, map_source=source(tmp_path), obs_mode='local', neighbor_obs='knn',
                      task_sync=TaskSyncConfig(total_tasks=3, assignment_enabled=False))
    assert env._assign(np.zeros(2, np.int8)).tolist() == [-1, -1]
    assert env.task_sync.total_tasks == 3
    assert not env._task_info()['task_assignment_enabled']


def test_prepared_task_variant_rejected_before_lock_or_optimizer(tmp_path, monkeypatch):
    from sim2d.external_training import prepare_run, launch_prepared_run
    import train
    loaded = source(tmp_path)
    other = tmp_path / 'val.npz'
    gt = np.full((25, 35), -1, np.int8)
    gt[1:-1, 1:-1] = 0
    np.savez(other, gt_map=gt, unknown_mask=np.zeros_like(gt, bool), evaluation_mask=gt == 0)
    opts = dict(env_variant='task_assignment', obs_mode='local', neighbor_obs='knn', cuda=False,
                task_json='{"total_tasks": 3}', reward_json='{"frontier_utility_coef":0}')
    run = prepare_run(opts, dict(train_paths=[loaded.metadata['path']], validation_paths=[str(other)]),
                      output_root=tmp_path / 'outputs')
    monkeypatch.setattr(train.optim, 'Adam', lambda *a, **k: pytest.fail('optimizer invoked'))
    with pytest.raises(ValueError, match='evaluation-only'): launch_prepared_run(run)
    assert not (run / 'TRAINING_STARTED.lock').exists()
    assert not (run / 'checkpoints').exists()
