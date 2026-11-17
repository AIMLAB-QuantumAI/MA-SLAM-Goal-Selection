"""TASK-174: post-hoc coordination-rule overlay on the 2026-11-09 exploration-mechanism checkpoints.

Diagnosis only. Nothing here changes the training path: ``train.py``,
``sim2d/training_exploration.py`` and ``sim2d.research_environments.make_variant_env``
are imported read-only, and the checkpoints are the frozen producer files the official
benchmark (``scripts/task154_posttraining.execute``) already used.

What it does
------------
Runs the same frozen ``best`` checkpoint, the same validation maps and the same
actor-only greedy (argmax) inference as the official benchmark, but inside
``sim2d.coordination.CoordinatedEnv`` instead of ``ComponentMapEnv``, so that rule A
(goal yielding) and rule B (passage priority) can be switched on after training.

How the official configuration is kept (the TASK-163 trap)
----------------------------------------------------------
``notebooks/08_simul_mockup.ipynb`` section 4.3 builds ``CoordinatedEnv`` by hand and
drops ``delivery_mode``/``transport_config``, so communication silently falls back to
``instant`` (docs/research/log/TASK-163_network-profile-tick-audit..., section 8); it also
overrides ``comm_range`` to 20 cells on purpose. Neither is acceptable here, because the
numbers have to stay comparable with the official transport benchmark.

Instead of rebuilding the keyword arguments by hand, this script asks ``train.make_env``
for the official ``EpisodeMapEnv`` and reuses *its own* stored ``_kwargs`` (which already
carry ``delivery_mode='transport'`` and the resolved ``TransportConfig``), its manifest,
its split and its meter fields. ``OverlayEpisodeMapEnv`` then subclasses
``EpisodeMapEnv`` and overrides a single line of ``_construct``: ``make_variant_env`` is
replaced by ``CoordinatedEnv(...)``. Everything else -- the per-seed map selection, the
spawn seed stream, and the metre->cell conversion through
``sim2d.research_environments.map_environment_kwargs`` (comm 20 m -> 50 cells,
sensor 6 m -> 15 cells, travel 2 m -> 5 cells) -- is the inherited code, unchanged.

Rule A re-selection
-------------------
When rule A makes a robot give up its goal, ``CoordinatedEnv`` needs a new goal. Left
unset, it falls back to a hand-written information-gain heuristic, which is close to the
``local_frontier`` baseline and would confound "the rules help" with "the fallback
heuristic helps". ``reselect_fn`` is therefore wired to the same trained policy
(greedy argmax over the restricted mask), so every goal in every condition comes from
the checkpoint and the only variable is the coordination rule.

Conditions
----------
``off_legacy``   rules off, ``legacy_motion=True``  -- reproduces ``ComponentMapEnv``; the
                 check that the overlay harness reproduces the official benchmark.
``off``          rules off, coordinated motion loop -- the control that isolates the rule
                 effect from the one-cell-at-a-time motion loop the rules need.
``rule_a``       goal yielding only.
``rule_b``       passage priority only.
``rule_ab``      both, ``yield_radius=5.0``.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CONDITIONS = {
    'off_legacy': dict(goal_yield=False, passage_priority=False, legacy_motion=True),
    'off': dict(goal_yield=False, passage_priority=False),
    'rule_a': dict(goal_yield=True, passage_priority=False, yield_radius=5.0),
    'rule_b': dict(goal_yield=False, passage_priority=True),
    'rule_ab': dict(goal_yield=True, passage_priority=True, yield_radius=5.0),
}


def _overlay_env_class():
    from sim2d.coordination import CoordinatedEnv
    from sim2d.external_maps import EpisodeMapEnv, load_external_map

    class OverlayEpisodeMapEnv(EpisodeMapEnv):
        """``EpisodeMapEnv`` whose inner environment is ``CoordinatedEnv``.

        Only the environment class changes. Map selection, the spawn-seed stream, the
        metre->cell conversion and ``map_report`` stay exactly as inherited, so the
        transport delivery mode and the realized sensor/travel/comm cell ranges of the
        producer configuration are preserved.
        """

        def __init__(self, *args, coordination=None, **kwargs):
            self._coordination = coordination
            self._reselect_fn = None
            super().__init__(*args, **kwargs)

        def _construct(self, record):
            from sim2d.research_environments import map_environment_kwargs
            loaded = load_external_map(record['path'], expected_sha256=record['sha256'], metadata=record,
                                       spawn_clearance_cells=self._plan['spawn_clearance_cells'])
            kwargs = map_environment_kwargs(self._kwargs, loaded.metadata, self._comm_range_m,
                                            allow_inferred=self._allow_inferred, sensor_range_m=self._sensor_range_m,
                                            travel_distance_m=self._travel_distance_m)
            result = CoordinatedEnv(map_source=loaded, coordination=self._coordination, **kwargs)
            result.reselect_fn = self._reselect_fn
            result.map_report.update(env_variant=self._variant, comm_range_m=self._comm_range_m,
                                     sensor_range_m=self._sensor_range_m, travel_distance_m=self._travel_distance_m,
                                     realized_sensor_cells=result.lidar_radius,
                                     realized_travel_cells=result.max_travel_per_decision,
                                     comm_range_cells=kwargs['comm_config'].comm_range if kwargs.get('comm_config') else None,
                                     communication=('finite simulated map transport; binary range and optional LOS; '
                                                    'failure knowledge shared instantly'
                                                    if self._kwargs.get('delivery_mode') == 'transport' else
                                                    'instant lossless component union; no packet/latency model'))
            return result

        def set_reselect_fn(self, fn):
            self._reselect_fn = fn
            self._inner.reselect_fn = fn

    return OverlayEpisodeMapEnv


def _compact(value):
    """Keep the reported information fields readable: a long per-packet list becomes count/mean/max."""
    if isinstance(value, dict):
        return {k: _compact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        numbers = [float(v) for v in value if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(numbers) != len(value):
            return value
        return {'count': len(numbers), 'mean': (sum(numbers) / len(numbers)) if numbers else 0.0,
                'max': max(numbers) if numbers else 0.0}
    return value


def _producer_setup(producer_run):
    """Verified producer config plus the frozen checkpoint bundle, exactly as the official harness reads them."""
    import torch
    from scripts import task154_posttraining as post
    run = Path(producer_run).resolve(strict=True)
    producer_root = (ROOT / 'runs' / 'active_exploration' / 'iotj_training').resolve()
    if run.parent != producer_root:
        raise ValueError('producer must be a direct child of the iotj_training run root')
    state = json.loads((run / 'job_state.json').read_text(encoding='utf-8'))
    if state.get('state') != 'COMPLETE' or state.get('exit_code') != 0:
        raise RuntimeError('completed producer required')
    cfg = post.RuntimeBackend().verify(run)
    if cfg.env_variant != 'component' or cfg.delivery_mode != 'transport':
        raise ValueError('component and transport configuration required')
    checkpoint = run / 'checkpoints' / 'best_masked_ippo_frontier.pth'
    blob = post._stable_bytes(checkpoint)
    bundle = torch.load(io.BytesIO(blob), map_location='cpu', weights_only=True)
    if not isinstance(bundle, dict) or bundle.get('config') != asdict(cfg) or 'model_state_dict' not in bundle:
        raise ValueError('checkpoint config or model state does not match producer')
    return run, cfg, bundle, hashlib.sha256(blob).hexdigest(), str(checkpoint)


def run_condition(out_dir, producer_run, condition, seeds, max_steps=None, label=None):
    import torch
    from scripts import task154_posttraining as post
    import episode_runtime as er
    import train
    from sim2d.coordination import CoordinationConfig

    device = torch.device('cpu')
    run, cfg, bundle, ckpt_sha, ckpt_path = _producer_setup(producer_run)
    limit = cfg.max_episode_steps if max_steps is None else int(max_steps)
    if not 0 < limit <= cfg.max_episode_steps:
        raise ValueError('max_steps must be positive and at most the producer limit')

    # The official environment, only to borrow the exact keyword arguments train.make_env builds
    # (delivery_mode='transport', the resolved TransportConfig, reward/fault/comm configs, KNN/aux, ...).
    official = train.make_env(cfg, evaluation=True)
    borrowed = dict(official._kwargs)
    manifest, split, variant = cfg.map_manifest, official._split, official._variant
    meters = dict(comm_range_m=official._comm_range_m, allow_inferred=official._allow_inferred,
                  sensor_range_m=official._sensor_range_m, travel_distance_m=official._travel_distance_m)
    official_probe = {'delivery_mode': official._inner.delivery_mode, 'lidar_radius': int(official.lidar_radius),
                      'max_travel_per_decision': int(official.max_travel_per_decision),
                      'comm_range_cells': float(official.comm_config.comm_range),
                      'env_class': type(official._inner).__name__}
    official.close()

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=False)
    coord = CoordinationConfig(**CONDITIONS[condition])
    overlay_cls = _overlay_env_class()
    env = overlay_cls(manifest, split, borrowed, variant=variant, task=None,
                      episode_log=out_dir / 'map_episodes.jsonl', coordination=coord, **meters)
    model = er.build_trained_model(env._inner, cfg, bundle, device)

    def reselect_fn(obs, mask, aux):
        return er.trained_actions(model, np.asarray(obs), np.asarray(mask, dtype=bool), device, stochastic=False,
                                  aux=np.asarray(aux) if (aux is not None and getattr(model, 'aux_dim', 0)) else None)

    env.set_reselect_fn(reselect_fn)

    ident = {'status': 'RUNNING', 'task': 'TASK-174', 'condition': condition, 'coordination': asdict(coord),
             'label': label, 'producer': str(run), 'checkpoint_kind': 'best', 'checkpoint_source': ckpt_path,
             'checkpoint_sha256': ckpt_sha, 'producer_config_sha256': post.sha256(run / 'training_config.json'),
             'manifest_sha256': post.sha256(run / 'map_manifest.json'),
             'driver_sha256': post.sha256(Path(__file__)), 'helper_sha256': post.sha256(Path(post.__file__)),
             'evaluation_config': asdict(cfg), 'split': split, 'seeds': list(seeds), 'max_steps': limit,
             'mode': 'benchmark', 'policy': 'trained_greedy',
             'overlay': 'sim2d.coordination.CoordinatedEnv on the producer kwargs borrowed from train.make_env',
             'reselect_policy': 'trained_greedy over the rule-A restricted mask',
             'official_env_probe': official_probe}
    target = out_dir / 'identity.json'

    def save():
        target.write_text(json.dumps(ident, ensure_ascii=False, indent=2), encoding='utf-8')

    save()
    rows = []
    try:
        for seed in seeds:
            t_start = time.time()
            obs, info = env.reset(seed=seed)
            ident.setdefault('runtime_probe', {})[str(seed)] = {
                'delivery_mode': env._inner.delivery_mode, 'env_class': type(env._inner).__name__,
                'lidar_radius': int(env.lidar_radius), 'max_travel_per_decision': int(env.max_travel_per_decision),
                'comm_range_cells': float(env.comm_config.comm_range),
                'map_id': info['source_map']['id'], 'transport_active': bool(info.get('transport')),
            }
            rewards = np.zeros(env.num_agents, dtype=float)
            invalid = collisions = 0
            terminated = truncated = False
            coverage = float(info['coverage'])
            for step in range(limit):
                mask = np.asarray(info['action_mask'], dtype=bool)
                aux = info.get('aux') if getattr(model, 'aux_dim', 0) else None
                flat = np.asarray(er.trained_actions(model, obs, mask, device, stochastic=False, aux=aux),
                                  dtype=np.int64)
                if flat.shape != (env.num_agents,):
                    raise ValueError('invalid action shape')
                if np.any(flat < 0) or np.any(flat >= mask.shape[1]) or not np.all(mask[np.arange(env.num_agents), flat]):
                    raise ValueError('policy selected an invalid action')
                xy = [(int(v) % env.action_width, int(v) // env.action_width) for v in flat]
                obs, reward, terminated, truncated, info = env.step(xy)
                rewards += np.asarray(reward, dtype=float)
                coverage = float(info['coverage'])
                invalid += int(info.get('invalid_goals', 0))
                collisions += int(info.get('collisions', 0))
                if terminated or truncated:
                    break
            if not terminated and not truncated:
                truncated = True
            steps = step + 1
            row = {'condition': condition, 'label': label, 'seed': seed, 'map_id': info['source_map']['id'],
                   'map_family': info['source_map'].get('family'), 'map_sha256': info['source_map']['sha256'],
                   'steps': steps, 'coverage': coverage, 'reward': float(rewards.mean()),
                   'agent_rewards': rewards.tolist(), 'invalid_goals': invalid, 'collisions': collisions,
                   'collisions_per_decision': collisions / steps,
                   'terminated': bool(terminated), 'truncated': bool(truncated),
                   'coord_stats': dict(info.get('coord_stats', {})),
                   'information': {k: _compact(info[k]) for k in ('coverage_largest', 'coverage_best',
                                                                  'num_components', 'delivery_mode', 'transport',
                                                                  'map_sharing') if k in info},
                   'wall_seconds': time.time() - t_start}
            rows.append(row)
            with (out_dir / 'results.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
            print(f'[{label or ""}:{condition}] seed {seed} map {row["map_id"]} steps {steps} '
                  f'coverage {coverage:.4f} collisions {collisions} per-decision {row["collisions_per_decision"]:.3f} '
                  f'({row["wall_seconds"]:.0f}s)', flush=True)
        ident['statistics'] = {k: float(np.mean([r[k] for r in rows]))
                               for k in ('coverage', 'reward', 'steps', 'invalid_goals', 'collisions',
                                         'collisions_per_decision')}
        ident['statistics']['collisions_per_decision_pooled'] = (float(sum(r['collisions'] for r in rows))
                                                                 / float(sum(r['steps'] for r in rows)))
        ident['coord_stats_total'] = {k: float(sum(r['coord_stats'].get(k, 0.0) for r in rows))
                                      for k in sorted({k for r in rows for k in r['coord_stats']})}
        ident['status'] = 'COMPLETE'
    except BaseException as exc:
        ident.update(status='FAILED', error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        try:
            env.close()
        finally:
            save()
    return out_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description='TASK-174 post-hoc coordination-rule overlay')
    parser.add_argument('--producer', required=True)
    parser.add_argument('--condition', required=True, choices=sorted(CONDITIONS))
    parser.add_argument('--label', required=True, help='exploration mechanism name, for the report tables')
    parser.add_argument('--out', required=True, help='new output directory under results/active_exploration/posttraining')
    parser.add_argument('--seeds', default='20000,20001,20002')
    parser.add_argument('--max-steps', type=int, default=None)
    args = parser.parse_args(argv)
    out = Path(args.out).resolve()
    allowed = (ROOT / 'results' / 'active_exploration' / 'posttraining').resolve()
    if not out.is_relative_to(allowed):
        raise ValueError(f'output must live under {allowed}')
    seeds = [int(s) for s in args.seeds.split(',') if s.strip()]
    run_condition(out, args.producer, args.condition, seeds, max_steps=args.max_steps, label=args.label)
    print('done:', out)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
