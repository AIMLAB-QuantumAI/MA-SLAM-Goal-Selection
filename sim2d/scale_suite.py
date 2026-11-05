"""Explicit scaling plans and resource estimates; all execution is separately gated."""
from __future__ import annotations

import json
import math
from pathlib import Path
import numpy as np

from sim2d.industrial_maps import TEAM_SIZES, PROFILES

CASES={
    'shared_ideal':dict(env_variant='shared',comm_preset='ideal',comm_range_m=None),
    'component_ideal':dict(env_variant='component',comm_preset='ideal',comm_range_m=None),
    'component_range':dict(env_variant='component',comm_preset='mesh',comm_range_m=20.),
    'component_los':dict(env_variant='component',comm_preset='mesh',comm_range_m=20.),
    'task_unassigned':dict(env_variant='task_assignment',comm_preset='mesh',comm_range_m=20.),
    'task_assignment':dict(env_variant='task_assignment',comm_preset='mesh',comm_range_m=20.),
}


def training_options(agents,case='shared_ideal',*,seed=7,agent_budget=2097152):
    if agents not in TEAM_SIZES or case not in CASES or agent_budget<1: raise ValueError('invalid scale plan')
    rollout=min(256,max(16,2048//agents))
    cfg=dict(run_name=f'scale_{agents}_{case}_s{seed}',num_agents=agents,seed=seed,cuda=False,
             obs_mode='local',local_window=33,neighbor_obs='knn',knn_k=8,aux_obs=True,
             execution_mode='grid',reward_preset='legacy',reward_json=json.dumps({'frontier_utility_coef':0}),
             fault_preset='none',comm_json=json.dumps({'require_los':case=='component_los'}),
             target_coverage=.95,max_episode_steps=1200,total_updates=math.ceil(agent_budget/(rollout*agents)),
             rollout_steps=rollout,ppo_epochs=4,minibatch_size=512,eval_interval=25,num_eval_episodes=3,
             sensor_range_m=6.,travel_distance_m=2.,allow_inferred_map_resolution=False,allow_oracle_baseline=False,
             **CASES[case])
    if cfg['env_variant']=='task_assignment':
        cfg['task_json']=json.dumps(dict(total_tasks=4*agents,task_seed=23,assignment_enabled=case=='task_assignment',
                                        sync_period=0,sync_split=False,termination_objective='tasks',task_completion_target=.95))
    return cfg


def select_map_options(root,agents,track='density_matched',families=None):
    root=Path(root).expanduser().resolve()
    if agents not in TEAM_SIZES or track not in ('density_matched','fixed_world'): raise ValueError('invalid scale track')
    catalog=json.loads((root/'catalog.json').read_text(encoding='utf-8'))
    size=agents if track=='density_matched' else 128
    def ids(role):
        return [r['id'] for r in catalog['records'] if r.get('agents_profile')==size and r['split']==role
                and (families is None or r.get('family') in families)]
    return dict(map_root=str(root),catalog_path=str(root/'catalog.json'),train_ids=ids('train'),
                validation_ids=ids('validation'),spawn_clearance_cells=1)


def heldout_records(root,agents,track,role):
    """Select test data for explicit frozen evaluation only, retaining source roles."""
    if role not in ('test_id','test_family','test_industrial_sim'):
        raise ValueError('held-out role must be test_id, test_family or test_industrial_sim')
    if agents not in TEAM_SIZES or track not in ('density_matched','fixed_world'):
        raise ValueError('invalid scale track/team')
    root=Path(root).expanduser().resolve()
    records=json.loads((root/'catalog.json').read_text(encoding='utf-8'))['records']
    size=agents if track=='density_matched' else 128
    result=[dict(r,path=str(root/r['prepared_file']),sha256=r['prepared_sha256']) for r in records
            if r['split']==role and (role=='test_industrial_sim' or r.get('agents_profile')==size)]
    if not result: raise ValueError('no held-out maps selected')
    return result


def estimate_working_set(shape,agents,variant,rollout,window=33,limit_gib=4.,threads=2):
    cells=int(shape[0])*int(shape[1])
    # Conservative structural estimate, not a measured peak or a throughput guarantee.
    per_env=cells*(64+(16 if variant!='shared' else 4)*agents)
    observation=rollout*agents*5*window*window*4
    masks=rollout*agents*window*window
    planner=cells*12*max(1,2*threads)
    peak=2*per_env+2*(observation+masks)+planner+512*1024**2
    return dict(estimated_peak_gib=peak/1024**3,environment_pair_gib=2*per_env/1024**3,
                rollout_peak_gib=2*(observation+masks)/1024**3,planning_scratch_gib=planner/1024**3,
                assumed_numba_threads=threads,limit_gib=limit_gib,within_limit=peak/1024**3<=limit_gib,
                status='static estimate; actual peak/FPS not measured')


def build_campaign(*,cases=('shared_ideal',),seeds=(7,13,29),tracks=('density_matched','fixed_world')):
    return [dict(agents=n,case=case,training_seed=seed,track=track,
                 state='PLANNED_NOT_RUN',learning_supported=CASES[case]['env_variant']!='task_assignment',
                 agent_budget=2097152,task_count=4*n)
            for track in tracks for n in TEAM_SIZES for case in cases for seed in seeds]


def preflight_scale(ppo_options,map_options,*,limit_gib=4.,threads=2):
    from sim2d.external_training import preflight
    cfg,plan,rollout=preflight(ppo_options,map_options)
    estimates=[estimate_working_set(r['shape_hw'],cfg.num_agents,cfg.env_variant,cfg.rollout_steps,
                                    cfg.local_window,limit_gib,threads)
               for side in ('train','validation') for r in plan[side]]
    worst=max(estimates,key=lambda r:r['estimated_peak_gib'])
    if not worst['within_limit']:
        raise ValueError(f"static working-set estimate {worst['estimated_peak_gib']:.2f} GiB exceeds {limit_gib:g} GiB")
    return cfg,plan,rollout,worst


def prepare_scale_run(ppo_options,map_options,output_root,*,track,limit_gib=4.,threads=2):
    from sim2d.external_training import prepare_run
    cfg,plan,_,memory=preflight_scale(ppo_options,map_options,limit_gib=limit_gib,threads=threads)
    run=prepare_run(ppo_options,map_options,output_root)
    task=json.loads(cfg.task_json or '{}')
    endpoint=(f"completed tasks >= {task.get('task_completion_target',.95):g} of placed tasks"
              if task.get('termination_objective')=='tasks' else
              f'source evaluation-mask union coverage {cfg.target_coverage:g}')
    protocol=dict(track=track,agent_decisions=cfg.total_updates*cfg.rollout_steps*cfg.num_agents,
                  team_decisions=cfg.total_updates*cfg.rollout_steps,resource_estimate=memory,
                  primary_endpoint=endpoint,status='PREPARED_NOT_STARTED')
    (run/'scale_protocol.json').write_text(json.dumps(protocol,indent=2),encoding='utf-8')
    return run


def sample_static_positions(loaded,agents,seed=20000,spawn_mode='random'):
    ys,xs=np.nonzero(loaded.spawn_mask)
    free=np.column_stack((xs,ys))
    if len(free)<agents: raise ValueError('not enough safe start cells')
    if spawn_mode=='clustered':
        center=np.array([loaded.gt_map.shape[1]//2,loaded.gt_map.shape[0]//2])
        return free[np.argsort(((free-center)**2).sum(axis=1))[:agents]].astype(np.int32)
    if spawn_mode!='random': raise ValueError('spawn_mode must be random or clustered')
    return free[np.random.default_rng(seed).choice(len(free),agents,replace=False)].astype(np.int32)


def read_metrics(path):
    import csv
    if path is None or not Path(path).is_file(): return []
    with Path(path).open(encoding='utf-8',newline='') as handle:
        return list(csv.DictReader(handle))
