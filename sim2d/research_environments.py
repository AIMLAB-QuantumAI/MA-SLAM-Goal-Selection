"""Explicit scope and unit contracts for literature-grounded environment variants."""
from __future__ import annotations

import json
import math
from dataclasses import replace

ENV_VARIANTS = ('shared', 'component', 'task_assignment')


def task_settings(cfg):
    from sim2d.tasks import TaskSyncConfig
    values = json.loads(cfg.task_json) if cfg.task_json else {}
    if not isinstance(values, dict): raise ValueError('task_json must be an object')
    return TaskSyncConfig(**values)


def validate_environment_options(cfg):
    if not isinstance(cfg.allow_oracle_baseline, bool) or not isinstance(cfg.allow_inferred_map_resolution, bool):
        raise ValueError('oracle and inferred-resolution switches must be bool')
    if cfg.env_variant not in ENV_VARIANTS:
        raise ValueError(f'env_variant must be one of {ENV_VARIANTS}')
    if cfg.comm_range_m is not None and (not math.isfinite(cfg.comm_range_m) or cfg.comm_range_m <= 0):
        raise ValueError('comm_range_m must be finite and positive')
    for field in ('sensor_range_m','travel_distance_m'):
        value=getattr(cfg,field)
        if value is not None and (not math.isfinite(value) or value<=0):
            raise ValueError(f'{field} must be finite and positive')
    if cfg.env_variant != 'shared':
        if cfg.obs_mode != 'local' or cfg.neighbor_obs != 'knn' or cfg.execution_mode != 'grid' or cfg.relay_policy != 'none':
            raise ValueError('component/task environments require local obs, KNN, grid, and relay_policy=none')
    if cfg.task_json and cfg.env_variant != 'task_assignment':
        raise ValueError('task_json requires env_variant=task_assignment')
    if cfg.env_variant == 'task_assignment':
        task = task_settings(cfg)
        if (task.sync_period > 0 or task.sync_split) and not cfg.allow_oracle_baseline:
            raise ValueError('oracle synchronization requires explicit allow_oracle_baseline=True')


def validate_training_contract(cfg):
    validate_environment_options(cfg)
    if cfg.env_variant == 'task_assignment':
        raise ValueError('task_assignment is evaluation-only: rule assignment overrides the PPO action; use a frozen policy baseline')
    if cfg.env_variant == 'component':
        from train import _env_configs
        reward, _, _ = _env_configs(cfg, warn=False)
        if reward.frontier_utility_coef != 0:
            raise ValueError('component training requires explicit frontier_utility_coef=0: the legacy term reads global-union gain')
    if any(v is not None for v in (cfg.comm_range_m,cfg.sensor_range_m,cfg.travel_distance_m)) and cfg.map_manifest is None:
        raise ValueError('meter ranges need an external map manifest with resolution metadata')


def map_environment_kwargs(kwargs, metadata, comm_range_m=None, *, allow_inferred=False,
                           sensor_range_m=None,travel_distance_m=None):
    result = dict(kwargs)
    if all(v is None for v in (comm_range_m,sensor_range_m,travel_distance_m)): return result
    resolution = metadata.get('resolution_m_per_cell')
    status = str(metadata.get('resolution_status', '')).lower()
    if resolution is None or not math.isfinite(float(resolution)) or float(resolution) <= 0:
        raise ValueError('meter communication range requires positive verified map resolution')
    if ('inferred' in status or 'estimated' in status or 'unverified' in status) and not allow_inferred:
        raise ValueError('inferred map resolution needs allow_inferred_map_resolution=True or cell units')
    if comm_range_m is not None:
        if not math.isfinite(float(comm_range_m)) or float(comm_range_m) <= 0:
            raise ValueError('comm_range_m must be finite and positive')
        if result.get('comm_config') is None: raise ValueError('meter communication range requires an explicit comm_config')
        result['comm_config'] = replace(result['comm_config'], comm_range=float(comm_range_m) / float(resolution))
    for value,key,rounder in [(sensor_range_m,'lidar_radius',lambda x:math.ceil(x-1e-9)),
                              (travel_distance_m,'max_travel_per_decision',lambda x:math.floor(x+1e-9))]:
        if value is not None:
            if not math.isfinite(value) or value<=0: raise ValueError('meter sensor/travel ranges must be positive')
            cells=rounder(value/float(resolution))
            if cells<1: raise ValueError('travel distance is smaller than one map cell')
            result[key]=cells
    return result


def make_variant_env(variant, kwargs, task=None):
    if variant == 'shared':
        from env import MultiAgentExplorationEnv
        return MultiAgentExplorationEnv(**kwargs)
    if variant == 'component':
        from sim2d.component_maps import ComponentMapEnv
        return ComponentMapEnv(**kwargs)
    if variant == 'task_assignment':
        from sim2d.coordination import CoordinationConfig
        from sim2d.tasks import TaskSyncEnv
        # Isolate the task-allocation factor from rule A/B goal overrides and motion changes.
        return TaskSyncEnv(coordination=CoordinationConfig(goal_yield=False, passage_priority=False, legacy_motion=True),
                           task_sync=task, **kwargs)
    raise ValueError(f'unknown env_variant: {variant}')
