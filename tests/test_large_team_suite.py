"""Data and planning contracts, without training or environment trajectories."""
import numpy as np
import pytest

from sim2d.industrial_maps import generate_industrial_map, conservative_coarsen, TEAM_SIZES, PROFILES
from sim2d.scale_suite import training_options, select_map_options, estimate_working_set, build_campaign
from sim2d.maps import connected_components


def test_large_nonrepeating_layouts_and_explicit_geometry():
    a = generate_industrial_map('office', 4, 11000)
    b = generate_industrial_map('office', 4, 11001)
    assert a['gt_map'].shape == (100, 120)
    assert np.array_equal(a['gt_map'], generate_industrial_map('office', 4, 11000)['gt_map'])
    assert not np.array_equal(a['gt_map'], b['gt_map'])
    assert a['metadata']['rooms'] >= 4 and a['metadata']['doors'] >= 4
    assert connected_components(a['gt_map'])[1] == 1
    assert a['metadata']['free_area_m2'] / 4 >= 200
    assert set(TEAM_SIZES) == {4, 8, 16, 32, 64, 128}
    assert PROFILES[128]['width_m'] == 256


def test_all_layout_families_are_connected_and_differ():
    maps = [generate_industrial_map(family, 4, 11000) for family in ('office','factory','logistics','campus')]
    assert all(connected_components(m['gt_map'])[1] == 1 for m in maps)
    assert len({m['gt_map'].tobytes() for m in maps}) == 4


def test_coarsening_blocks_any_occupied_or_unknown_source_and_preserves_targets():
    gt = np.zeros((7, 8), np.int8)
    unknown = np.zeros_like(gt, bool)
    gt[1, 1] = -1
    unknown[1, 1] = True
    out = conservative_coarsen(gt, unknown, gt == 0, 2)
    assert out['gt_map'].shape == (4, 4)
    assert out['gt_map'][0, 0] == -1 and out['unknown_mask'][0, 0]
    assert np.all(out['gt_map'][-1] == -1)  # padding never becomes traversable
    assert not np.any(out['evaluation_mask'] & (out['gt_map'] != 0))


@pytest.mark.parametrize('agents', TEAM_SIZES)
def test_budget_and_task_scaling_are_explicit(agents):
    cfg = training_options(agents, 'component_range', agent_budget=2097152)
    assert cfg['num_agents'] == agents and cfg['local_window'] == 33
    assert cfg['sensor_range_m'] == 6 and cfg['travel_distance_m'] == 2
    samples = cfg['total_updates'] * cfg['rollout_steps'] * agents
    assert 2097152 <= samples < 2097152 + cfg['rollout_steps'] * agents
    assert cfg['cuda'] is False
    assert training_options(agents, 'task_assignment')['task_json']


def test_memory_estimate_detects_native_large_map_cost():
    small = estimate_working_set((480, 640), 128, 'component', 16)
    native = estimate_working_set((2500, 2500), 128, 'component', 16)
    assert native['estimated_peak_gib'] > small['estimated_peak_gib'] * 5
    assert not native['within_limit']


def test_campaign_includes_all_team_sizes_seeds_and_tracks_without_launch():
    rows = build_campaign(cases=['shared_ideal'], seeds=[7,13,29], tracks=['density_matched','fixed_world'])
    assert len(rows) == 36
    assert {r['agents'] for r in rows} == set(TEAM_SIZES)
    assert all(r['state'] == 'PLANNED_NOT_RUN' for r in rows)


def test_profiles_bind_to_ppo_and_meter_sensor_motion_contract():
    from train import PPOConfig
    from sim2d.comm import CommConfig
    from sim2d.research_environments import map_environment_kwargs
    cfg=PPOConfig(**training_options(128))
    converted=map_environment_kwargs(dict(comm_config=CommConfig(enabled=True)),
                                     dict(resolution_m_per_cell=.4,resolution_status='declared procedural'),20.,
                                     sensor_range_m=cfg.sensor_range_m,travel_distance_m=cfg.travel_distance_m)
    assert converted['lidar_radius']==15
    assert converted['max_travel_per_decision']==5
    with pytest.raises(ValueError):
        map_environment_kwargs(dict(comm_config=CommConfig()),dict(resolution_m_per_cell=4.),None,
                               travel_distance_m=1.)


def test_task_track_uses_task_endpoint_without_learning_or_motion(monkeypatch):
    from sim2d.tasks import TaskSyncConfig,TaskSyncEnv
    from sim2d.coordination import CoordinatedEnv
    cfg=TaskSyncConfig(total_tasks=8,termination_objective='tasks',task_completion_target=.75)
    env=TaskSyncEnv(num_agents=2,obs_mode='local',neighbor_obs='knn',task_sync=cfg)
    env.task_xy=np.zeros((8,2),np.int64)
    env.task_done=np.array([True]*5+[False]*3)
    env.done_known=np.zeros((2,8),bool)
    monkeypatch.setattr(CoordinatedEnv,'step',lambda self,actions:
                        (None,np.zeros(2),True,False,{'fleet_lost':False}))
    _,_,done,_,info=env.step([0,0])
    assert not done and info['primary_objective']=='tasks'
    assert info['task_required_count']==6
    env.task_done[5]=True
    assert env.step([0,0])[2]


@pytest.mark.parametrize('repeats', [0, -1, True, 1.5])
def test_frozen_evaluator_rejects_bad_repeats_before_outputs(tmp_path, repeats):
    from sim2d.external_training import evaluate_prepared_run
    with pytest.raises(ValueError, match='positive repeats'):
        evaluate_prepared_run(tmp_path, tmp_path/'absent.pth', repeats=repeats)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('mismatch,fail,heldout', [(True,False,False),(False,False,False),(False,True,False),(False,False,True)])
def test_frozen_evaluation_contract_and_isolated_output_without_trajectories(tmp_path,monkeypatch,mismatch,fail,heldout):
    import json
    import torch
    import train
    import sim2d.external_training as runtime
    cfg=train.PPOConfig(**training_options(4))
    manifest=tmp_path/'map_manifest.json'
    manifest.write_text('{}')
    cfg.map_manifest=str(manifest)
    producer={key:getattr(cfg,key) for key in ('obs_mode','local_window','neighbor_obs','knn_k','aux_obs','hidden_dim','execution_mode')}
    if mismatch: producer['local_window']=17
    checkpoint=tmp_path/'source.pth'
    torch.save(dict(config=producer,model_state_dict={}),checkpoint)
    original=checkpoint.read_bytes()
    monkeypatch.setattr(runtime,'validate_prepared_run',lambda path:cfg)
    previous=dict(shape_hw=(100,120),sha256='previous',geometry_hash='previous',dataset='test',group='previous',
                  resolution_m_per_cell=.4,resolution_status='declared')
    monkeypatch.setattr(runtime,'read_map_plan',lambda path:dict(train=[previous],validation=[previous]*3,spawn_clearance_cells=1))
    evaluation_maps=None
    if heldout:
        data=tmp_path/'heldout.npz'
        gt=np.zeros((20,24),np.int8)
        np.savez_compressed(data,gt_map=gt,unknown_mask=np.zeros_like(gt,bool),evaluation_mask=gt==0)
        evaluation_maps=[dict(path=str(data),sha256=runtime.sha256(data),split='test_family',group='unseen',
                              dataset='test',resolution_m_per_cell=.4,resolution_status='declared')]
    def run():return runtime.evaluate_prepared_run(tmp_path,checkpoint,repeats=2,evaluation_maps=evaluation_maps)
    def forbidden(*args,**kwargs): raise AssertionError('training/optimizer must not run')
    monkeypatch.setattr(train,'train',forbidden)
    monkeypatch.setattr(torch.optim,'Adam',forbidden)
    seen={}
    class Env:
        def close(self): seen['closed']=True
    class Model:
        def to(self,device):
            assert str(device)=='cpu'
            return self
        def load_state_dict(self,state,strict): assert state=={} and strict
    def make_env(options,**kwargs):
        seen.update(seed=options.seed,episodes=options.num_eval_episodes,options=kwargs)
        return Env()
    def evaluate(*args):
        if fail: raise RuntimeError('mock evaluation failure')
        return dict(mock_only=True)
    monkeypatch.setattr(train,'make_env',make_env)
    monkeypatch.setattr(train,'build_model',lambda *args:Model())
    monkeypatch.setattr(train,'evaluate',evaluate)
    if mismatch:
        with pytest.raises(ValueError,match='input contract differs'):
            run()
        assert not seen and not list(tmp_path.glob('evaluation_*'))
    else:
        if fail:
            with pytest.raises(RuntimeError,match='mock evaluation failure'):
                run()
            out=next(tmp_path.glob('evaluation_*'))
        else: out=run()
        record=json.loads((out/'summary.json').read_text())
        assert record['status']==('FAILED' if fail else 'COMPLETE')
        expected_episodes=2 if heldout else 6
        assert seen['seed']==10000 and seen['episodes']==expected_episodes and seen['closed']
        assert seen['options']['evaluation'] is True
        assert seen['options']['episode_log'].parent==out
        assert record['training_executed'] is False
        assert record['evaluation_config']['seed']==10000
        assert record['evaluation_config']['num_eval_episodes']==expected_episodes
        assert record['evaluation_role']==('test_family' if heldout else 'validation')
        if heldout:
            derived=json.loads((out/'evaluation_map_manifest.json').read_text())
            assert derived['validation'][0]['split']=='test_family'
            assert record['evaluation_config']['map_manifest']==str(out/'evaluation_map_manifest.json')
        assert not (out/'summary.partial.json').exists()
    assert checkpoint.read_bytes()==original
    assert manifest.read_text()=='{}'


@pytest.mark.parametrize('agents',TEAM_SIZES)
def test_real_bundle_split_and_fixed_world_selection_are_consistent(agents):
    from pathlib import Path
    from sim2d.scale_suite import heldout_records
    root=Path(__file__).resolve().parents[1]/'assets/map/scale_suite_v1_20261023'
    density=select_map_options(root,agents,'density_matched')
    fixed=select_map_options(root,agents,'fixed_world')
    assert len(density['train_ids'])==9 and len(density['validation_ids'])==3
    assert all(f'n{agents:03d}' in name for name in density['train_ids'])
    assert all('n128' in name for name in fixed['train_ids'])
    assert not set(density['train_ids']) & set(density['validation_ids'])
    for role,count in [('test_id',3),('test_family',1),('test_industrial_sim',3)]:
        rows=heldout_records(root,agents,'density_matched',role)
        assert len(rows)==count and all(r['split']==role for r in rows)
