"""Bounded disposable industrial transport smoke workflow; no simulation on import."""
from __future__ import annotations
import json
import sys
import uuid
from pathlib import Path

from sim2d.external_maps import sha256
from sim2d.external_training import validate_prepared_run, _collect_source_paths
from sim2d.map_sources_industrial import load_catalog, profile_for_track, train_split_plan
from sim2d.scale_suite import training_options, select_map_options, preflight_scale, prepare_scale_run
from scripts.nb_utils import start_detached

ROOT = Path(__file__).resolve().parents[1]
SIDECAR = 'industrial_selection.json'


def smoke_options(team_size=16):
    if team_size not in (4, 16): raise ValueError('only 4 or 16 are available')
    o = training_options(team_size, 'component_range', seed=7, agent_budget=4096)
    o.update(total_updates=2, rollout_steps=16, ppo_epochs=1, minibatch_size=256,
             max_episode_steps=32, eval_interval=25, num_eval_episodes=1, cuda=False,
             relay_policy='none', comm_json=json.dumps({'enabled': True, 'require_los': False}),
             delivery_mode='transport', transport_json=json.dumps(dict(rate_bps=1000000.0,
                propagation_delay=0.0, loss_probability=0.0, queue_capacity_bytes=1000000,
                mtu=1500, ack_timeout=10.0, max_retries=3, seed=7)))
    return o


def validate_smoke(options):
    if options != smoke_options(options.get('num_agents')):
        raise ValueError('Only the exact disposable CPU two-update smoke configuration is available')


def signature(plan):
    result = {}
    for side in ('train', 'validation'):
        records = plan[side]
        if not records or any(r.get('split') != side for r in records):
            raise ValueError('empty split or protected split leakage')
        result[side] = sorted((json.dumps(r, sort_keys=True, ensure_ascii=False) for r in records))
    return result


def make_plan(map_options, selection):
    team = selection['team_size']; track = selection['track']
    profile = profile_for_track(team, track)
    if team not in (4, 16, 64) or track != 'density_matched' or profile != selection['profile']:
        raise ValueError('selected team/track/profile mismatch')
    if set(map_options) != {'map_root','catalog_path','train_ids','validation_ids','spawn_clearance_cells'}:
        raise ValueError('only explicit catalog IDs are accepted')
    idx = load_catalog(map_root=map_options['map_root'], catalog_path=map_options['catalog_path'], use_cache=False)
    p = train_split_plan(team_size=team, track=track, catalog=idx,
                         train_ids=map_options['train_ids'], validation_ids=map_options['validation_ids'],
                         spawn_clearance_cells=map_options['spawn_clearance_cells'], num_agents=team)
    return dict(signature=signature(p), team_size=team, track=track, profile=profile,
                train_ids=list(map_options['train_ids']), validation_ids=list(map_options['validation_ids']),
                map_root=str(idx.root), catalog_path=str(idx.catalog_path), catalog_sha256=idx.catalog_sha256,
                bundle=idx.bundle, bundle_manifest_path=str(idx.bundle_manifest_path),
                bundle_manifest_sha256=idx.bundle_manifest_sha256, splits_path=str(idx.splits_path) if idx.splits_path else None,
                splits_sha256=idx.splits_sha256, split_source=idx.split_source,
                helper_sha256=sha256(Path(__file__)), notebook_utils_sha256=sha256(ROOT/'scripts/nb_utils.py'))


def selected_options(root, team_size=16):
    if team_size not in (4, 16, 64): raise ValueError('only 4, 16 or 64 are available')
    return select_map_options(root,team_size,'density_matched')


def preflight(options, map_options, selection):
    validate_smoke(options)
    provenance = make_plan(map_options, selection)
    if options['num_agents'] != selection['team_size']: raise ValueError('config and selection team mismatch')
    cfg, actual, rollout, memory = preflight_scale(options, map_options)
    if signature(actual) != provenance['signature']:
        raise ValueError('industrial plan differs from preflight plan')
    return provenance, cfg, rollout, memory


def prepare(options, map_options, output_root, selection, *, enabled=False):
    if enabled is not True:
        return None
    provenance, _, _, _ = preflight(options,map_options,selection)
    run = prepare_scale_run(options,map_options,output_root,track=selection['track'])
    actual = json.loads((run/'map_manifest.json').read_text(encoding='utf-8'))
    if signature(actual) != provenance['signature']:
        raise ValueError('prepared map manifest differs; run is unusable')
    provenance.update(options=options, map_options=map_options, selection=selection)
    sidecar = run/SIDECAR
    sidecar.write_text(json.dumps(provenance,indent=2,ensure_ascii=False),encoding='utf-8')
    identity_path=run/'external_run.json'
    identity=json.loads(identity_path.read_text(encoding='utf-8'))
    identity['industrial_selection_sha256']=sha256(sidecar)
    identity_path.write_text(json.dumps(identity,indent=2,ensure_ascii=False),encoding='utf-8')
    verify(run)
    return run


def verify(run):
    run=Path(run).resolve(strict=True)
    identity=json.loads((run/'external_run.json').read_text(encoding='utf-8'))
    sidecar=run/SIDECAR
    if identity.get('industrial_selection_sha256') != sha256(sidecar):
        raise ValueError('industrial selection sidecar changed')
    saved=json.loads(sidecar.read_text(encoding='utf-8'))
    if saved['helper_sha256'] != sha256(Path(__file__)):
        raise ValueError('workflow helper changed')
    if set(identity['sources']) != set(_collect_source_paths(ROOT)):
        raise ValueError('project source file set changed')
    cfg=validate_prepared_run(run)
    if any(getattr(cfg, key) != value for key, value in saved['options'].items()):
        raise ValueError('prepared config differs from selected options')
    current, _, _, _ = preflight(saved['options'],saved['map_options'],saved['selection'])
    for key,value in current.items():
        if saved.get(key) != value: raise ValueError(f'industrial source changed: {key}')
    if signature(json.loads((run/'map_manifest.json').read_text(encoding='utf-8'))) != current['signature']:
        raise ValueError('prepared manifest selection changed')
    return cfg


def command(run, interpreter=sys.executable, *, train=False):
    cmd=[str(interpreter),'-B',str(ROOT/'scripts/train_external_maps.py'),'--run-dir',str(Path(run).resolve())]
    return cmd + (['--train'] if train else [])


def launch(run, *, enabled=False, interpreter=sys.executable, purpose=''):
    if enabled is not True: return None
    if purpose != 'disposable_cpu_smoke': raise ValueError('explicit disposable_cpu_smoke purpose required')
    run=Path(run).resolve(strict=True)
    cfg=verify(run)
    if cfg.num_agents != 4: raise ValueError('launch requires 4-agent disposable smoke')
    if any((run/name).exists() for name in ('TRAINING_STARTED.lock','checkpoints','runs','logs')):
        raise ValueError('run already started or contains outputs')
    return start_detached(command(run,interpreter,train=True),name='iotj_smoke_'+uuid.uuid4().hex,
                          cwd=ROOT,env={'CUDA_VISIBLE_DEVICES':'','NUMBA_NUM_THREADS':'2','OMP_NUM_THREADS':'2'})
