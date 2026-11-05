"""Read-only occupancy inputs and episode sampling for the historical root 2D IPPO.

All coordinates remain raster (x, y); no resizing, wall repair, or metric inference.
Ground truth and evaluation labels are never added to the policy observation.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from sim2d.maps import connected_components

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def default_map_root() -> Path:
    return Path(os.environ.get('MA_SLAM_MAP_ROOT', PROJECT_ROOT / 'assets' / 'map')).expanduser().resolve()


@dataclass
class ExternalMap:
    gt_map: np.ndarray
    unknown_mask: np.ndarray
    evaluation_mask: np.ndarray
    spawn_mask: np.ndarray
    metadata: dict


def _geometry_hash(gt: np.ndarray) -> str:
    """Same exact D4 geometry cannot occur on both sides of the split."""
    hashes = []
    for reflected in (gt, np.fliplr(gt)):
        for k in range(4):
            arr = np.ascontiguousarray(np.rot90(reflected, k), dtype=np.int8)
            hashes.append(hashlib.sha256(str(arr.shape).encode() + arr.tobytes()).hexdigest())
    return min(hashes)


def load_external_map(path, *, expected_sha256=None, metadata=None, spawn_clearance_cells=0) -> ExternalMap:
    path = Path(path).expanduser().resolve(strict=True)
    digest = sha256(path)
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError(f'SHA-256 mismatch: {path}')
    if isinstance(spawn_clearance_cells, bool) or int(spawn_clearance_cells) != spawn_clearance_cells or spawn_clearance_cells < 0:
        raise ValueError('spawn_clearance_cells must be a non-negative integer')
    with np.load(path, allow_pickle=False) as data:
        for key in ('gt_map', 'unknown_mask', 'evaluation_mask'):
            if key not in data: raise ValueError(f'{path}: missing {key}')
        gt = np.array(data['gt_map'], copy=True)
        unknown = np.array(data['unknown_mask'], copy=True)
        target = np.array(data['evaluation_mask'], copy=True)
    if gt.ndim != 2 or min(gt.shape) < 3 or gt.dtype.kind not in 'iu' or not np.isin(gt, [-1, 0]).all():
        raise ValueError(f'{path}: gt_map must be integer HxW with only -1/0')
    if unknown.shape != gt.shape or target.shape != gt.shape or unknown.dtype != bool or target.dtype != bool:
        raise ValueError(f'{path}: masks must be bool HxW matching gt_map')
    if np.any(unknown & (gt != -1)) or np.any(target & ((gt != 0) | unknown)) or not target.any():
        raise ValueError(f'{path}: unknown must be blocked; evaluation_mask must be nonempty known free space')
    gt = np.ascontiguousarray(gt, dtype=np.int8)
    labels, _ = connected_components(gt)
    scores = np.bincount(labels[target])
    best = int(np.argmax(scores[1:]) + 1)
    spawn = labels == best
    # Spawn clearance only. Grid path execution still represents point robots.
    radius = int(spawn_clearance_cells)
    if radius:
        if radius >= max(gt.shape): raise ValueError(f'{path}: spawn clearance exceeds map extent')
        free = gt == 0
        padded = np.pad(free, radius, constant_values=False)
        safe = free.copy()
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                if dx * dx + dy * dy <= radius * radius:
                    safe &= padded[radius + dy:radius + dy + gt.shape[0], radius + dx:radius + dx + gt.shape[1]]
        spawn &= safe
    if not spawn.any(): raise ValueError(f'{path}: no feasible spawn cells with this clearance')
    meta = dict(metadata or {})
    meta.update(path=str(path), sha256=digest, shape_hw=list(gt.shape),
                id=meta.get('id', path.stem), resolution_m_per_cell=meta.get('resolution_m_per_cell'),
                resolution_status=meta.get('resolution_status', 'not supplied; cell units only'),
                coordinate_frame=meta.get('coordinate_frame', 'raster x right, y down'),
                evaluation_target_cells=int(target.sum()),
                reachable_target_cells=int(scores[best]),
                target_reachable_fraction=float(scores[best] / target.sum()),
                spawn_component=best, spawn_clearance_cells=radius,
                spawn_feasible_cells=int(spawn.sum()), coverage_scope='source_evaluation_mask',
                geometry_hash=_geometry_hash(gt))
    for arr in (gt, unknown, target, spawn): arr.flags.writeable = False
    return ExternalMap(gt, unknown, target, spawn, meta)


def read_map_plan(path) -> dict:
    plan = json.loads(Path(path).read_text(encoding='utf-8'))
    if plan.get('schema_version') != 1 or not plan.get('train') or not plan.get('validation'):
        raise ValueError('map manifest requires schema_version=1 and nonempty train/validation')
    return plan


def build_map_plan(*, map_root=None, catalog_path=None, train_ids=None, validation_ids=None,
                   train_paths=None, validation_paths=None, spawn_clearance_cells=0,
                   num_agents=4, target_coverage=0.95) -> dict:
    """Validate sources before creating any outputs. Explicit paths replace IDs per split.

    Standalone maps are allowed; known catalogue paths retain their original split.
    Unsupported raw PNG/PGM/YAML inputs must first be converted to the NPZ contract.
    """
    root = Path(map_root).expanduser().resolve() if map_root else default_map_root()
    catalog = Path(catalog_path).expanduser() if catalog_path else root / 'catalog_20261022.json'
    catalog = (root / catalog).resolve() if not catalog.is_absolute() else catalog.resolve()
    records = json.loads(catalog.read_text(encoding='utf-8'))['records'] if catalog.exists() else []
    by_id = {r['id']: r for r in records}
    by_path = {(root / r['prepared_file']).resolve(): r for r in records}
    by_sha = {}
    for record in records:
        if record.get('prepared_sha256'):
            by_sha.setdefault(record['prepared_sha256'], []).append(record)
    sides = {}
    for side, ids, paths in (('train', train_ids, train_paths), ('validation', validation_ids, validation_paths)):
        if ids is not None and paths is not None:
            raise ValueError(f'{side}: choose IDs or paths, not both')
        if paths is None:
            if not records: raise ValueError('catalog missing: provide standalone train_paths and validation_paths')
            ids = [r['id'] for r in records if r['split'] == side] if ids is None else ids
            selected = [by_id[key] for key in ids]
            paths = [str(root / r['prepared_file']) for r in selected]
        selected = []
        for item in paths:
            # A dict permits an explicit building group for a standalone source.
            supplied = dict(item) if isinstance(item, Mapping) else {'path': str(item)}
            path = Path(supplied['path']).expanduser()
            path = (root / path).resolve() if not path.is_absolute() else path.resolve()
            record = by_path.get(path)
            if record is not None and record['split'] != side:
                raise ValueError(f'split leakage: {record["id"]} belongs to {record["split"]}, not {side}')
            meta = dict(record or {})
            if record is None: meta.update({k: v for k, v in supplied.items() if k != 'path'})
            loaded = load_external_map(path, expected_sha256=meta.get('prepared_sha256'), metadata=meta,
                                       spawn_clearance_cells=spawn_clearance_cells)
            meta = loaded.metadata
            if any(r['split'] != side for r in by_sha.get(meta['sha256'], [])):
                raise ValueError(f'split leakage: {path} matches a catalogue map from another split')
            if meta['spawn_feasible_cells'] < num_agents:
                raise ValueError(f'{path}: too few spawn cells for {num_agents} agents')
            if meta['target_reachable_fraction'] < target_coverage:
                raise ValueError(f'{path}: target coverage {target_coverage} is unreachable from the selected component')
            meta['split'] = side
            selected.append(meta)
        if not selected: raise ValueError(f'{side} split must not be empty')
        sides[side] = selected
    for key in ('path', 'sha256', 'geometry_hash'):
        train_keys = {r[key] for r in sides['train']}
        if train_keys & {r[key] for r in sides['validation']}:
            raise ValueError(f'train/validation overlap or duplicate: {key}')
    groups = [{(r.get('dataset', 'standalone'), str(r['group'])) for r in sides[side] if r.get('group') is not None}
              for side in ('train', 'validation')]
    if groups[0] & groups[1]: raise ValueError('train/validation group overlap')
    return dict(schema_version=1, map_root=str(root), catalog_path=str(catalog) if catalog.exists() else None,
                catalog_sha256=sha256(catalog) if catalog.exists() else None,
                spawn_clearance_cells=spawn_clearance_cells,
                coverage_scope='source_evaluation_mask', coordinate_units='cells; no automatic metric scaling',
                **sides)


class EpisodeMapEnv:
    """Rebuild all map-sized buffers at reset; local observation/action sizes stay fixed.

    Map selection owns an RNG separate from the environment's spawn/fault streams.
    Seeded validation resets select the same map and spawn on every evaluation.
    """
    def __init__(self, manifest, split, env_kwargs, *, variant='shared', task=None, comm_range_m=None, allow_inferred=False,
                 sensor_range_m=None,travel_distance_m=None,episode_log=None):
        from env import MultiAgentExplorationEnv
        if env_kwargs.get('obs_mode') != 'local': raise ValueError('external map sampling requires local observations')
        if env_kwargs.get('execution_mode', 'grid') != 'grid':
            raise ValueError('external map training currently supports the 2D grid backend only')
        self._plan = read_map_plan(manifest)
        self._split = split
        self._manifest_dir = Path(manifest).resolve().parent
        self._episode_log=Path(episode_log).resolve() if episode_log is not None else None
        if self._episode_log is not None:
            protected=[Path(self._plan['map_root']).resolve(),PROJECT_ROOT/'environment']
            if any(p==self._episode_log or p in self._episode_log.parents for p in protected):
                raise ValueError('episode log must be outside map data and vendor inputs')
            if self._episode_log.exists(): raise ValueError('episode log must be a new output')
        self._records = self._plan[split]
        self._kwargs = dict(env_kwargs)
        self._variant, self._task = variant, task
        self._comm_range_m, self._allow_inferred = comm_range_m, allow_inferred
        self._sensor_range_m,self._travel_distance_m=sensor_range_m,travel_distance_m
        self._rng = np.random.default_rng(0)
        self._env_type = MultiAgentExplorationEnv
        self._inner = self._construct(self._records[0])

    def _construct(self, record):
        from sim2d.research_environments import map_environment_kwargs, make_variant_env
        loaded = load_external_map(record['path'], expected_sha256=record['sha256'], metadata=record,
                                   spawn_clearance_cells=self._plan['spawn_clearance_cells'])
        kwargs = map_environment_kwargs(self._kwargs, loaded.metadata, self._comm_range_m,
                                        allow_inferred=self._allow_inferred,sensor_range_m=self._sensor_range_m,
                                        travel_distance_m=self._travel_distance_m)
        result = make_variant_env(self._variant, dict(map_source=loaded, **kwargs), self._task)
        result.map_report.update(env_variant=self._variant, comm_range_m=self._comm_range_m,
                                 sensor_range_m=self._sensor_range_m,travel_distance_m=self._travel_distance_m,
                                 realized_sensor_cells=result.lidar_radius,
                                 realized_travel_cells=result.max_travel_per_decision,
                                 comm_range_cells=kwargs['comm_config'].comm_range if kwargs.get('comm_config') else None,
                                 communication=('finite simulated map transport; binary range and optional LOS; failure knowledge shared instantly'
                                                if self._kwargs.get('delivery_mode') == 'transport' else
                                                'instant lossless component union; no packet/latency model'))
        if self._task is not None:
            result.map_report.update(task_total=self._task.total_tasks, task_seed=self._task.task_seed,
                                     task_placement='reachable source evaluation cells, excluding starts')
        return result

    def __getattr__(self, name):
        return getattr(self._inner, name)

    def reset(self, seed=None, options=None):
        if seed is not None: self._rng = np.random.default_rng(seed)
        index = (int(seed) % len(self._records) if self._split == 'validation' and seed is not None
                 else int(self._rng.integers(len(self._records))))
        record = self._records[index]
        self._inner.close()
        self._inner = self._construct(record)
        spawn_seed = int(self._rng.integers(0, 2**31 - 1))
        obs, info = self._inner.reset(seed=spawn_seed, options=options)
        self._episode_reward = 0.0
        info['source_map'] = dict(self._inner.map_report)
        self._log(dict(event='reset', role=self._split, selection_seed=seed, spawn_seed=spawn_seed,
                       map=info['source_map']))
        return obs, info

    def _log(self, entry):
        if self._episode_log is not None:
            with self._episode_log.open('a',encoding='utf-8') as handle:
                handle.write(json.dumps(entry,ensure_ascii=False)+'\n')
            return
        if Path.cwd().resolve() == self._manifest_dir and (self._manifest_dir / 'TRAINING_STARTED.lock').exists():
            with (self._manifest_dir / 'map_episodes.jsonl').open('a', encoding='utf-8') as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + '\n')

    def step(self, actions):
        obs, reward, terminated, truncated, info = self._inner.step(actions)
        info['source_map'] = dict(self._inner.map_report)
        self._episode_reward += float(np.mean(reward))
        if terminated or truncated:
            summary = dict(event='end', role=self._split, map_id=self._inner.map_report['id'],
                           map_sha256=self._inner.map_report['sha256'], coverage=float(info['coverage']),
                           steps=int(info['step_count']), reward=self._episode_reward,
                           terminated=bool(terminated), truncated=bool(truncated))
            for key in ('coverage_largest', 'coverage_best', 'num_components', 'tasks_total', 'tasks_done',
                        'task_completion_fraction', 'all_tasks_done', 'task_stats', 'assignment_host_ids',
                        'task_assignment_enabled', 'primary_objective','task_required_count','task_completion_target'):
                if key in info: summary[key] = info[key]
            self._log(summary)
        return obs, reward, terminated, truncated, info

    def close(self):
        self._inner.close()
