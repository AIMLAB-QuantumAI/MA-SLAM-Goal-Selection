"""Explicit, isolated exploratory industrial training and reconnectable monitor."""
from __future__ import annotations
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import uuid
from datetime import datetime, timezone

from sim2d import iotj_workflow as w
from sim2d.external_maps import sha256
from sim2d.external_training import _collect_source_paths, validate_prepared_run
from sim2d.scale_suite import training_options, preflight_scale, prepare_scale_run

ROOT = w.ROOT
SIDECAR = 'research_selection.json'

def research_training_options(team_size=16, seed=7, agent_budget=2097152, cuda=False):
    if team_size not in (4, 16, 64) or type(cuda) is not bool:
        raise ValueError('team must be 4, 16 or 64 and cuda must be bool')
    o = training_options(team_size, 'component_range', seed=seed, agent_budget=agent_budget)
    o.update(cuda=cuda, relay_policy='none', comm_json=json.dumps({'enabled': True, 'require_los': False}),
             delivery_mode='transport', transport_json=json.dumps(dict(rate_bps=1000000.0,
                propagation_delay=0.0, loss_probability=0.0, queue_capacity_bytes=1000000,
                mtu=1500, ack_timeout=10.0, max_retries=3, seed=seed)))
    return o

def research_preflight(options, map_options, selection):
    p = w.make_plan(map_options, selection)
    cfg, actual, rollout, memory = preflight_scale(options, map_options)
    if cfg.num_agents != selection['team_size']:
        raise ValueError('config and selection team mismatch')
    if (cfg.env_variant, cfg.obs_mode, cfg.neighbor_obs, cfg.execution_mode, cfg.delivery_mode, cfg.relay_policy) != ('component','local','knn','grid','transport','none'):
        raise ValueError('research component/local/knn/grid/transport/relay contract required')
    if json.loads(cfg.comm_json or '{}').get('enabled') is not True:
        raise ValueError('enabled communication required')
    if w.signature(actual) != p['signature']:
        raise ValueError('industrial plan differs from preflight plan')
    return p, cfg, rollout, memory

def _safe_output_root(path):
    root = Path(path).expanduser().resolve()
    protected = (ROOT/'environment').resolve()
    if root == protected or protected in root.parents:
        raise ValueError('output must not be inside environment')
    return root

def prepare_training(options, map_options, output_root, selection, *, enabled=False):
    if enabled is not True: return None
    root = _safe_output_root(output_root)
    p, _, _, _ = research_preflight(options, map_options, selection)
    run = prepare_scale_run(options, map_options, root, track=selection['track'])
    if w.signature(json.loads((run/'map_manifest.json').read_text(encoding='utf-8'))) != p['signature']:
        raise ValueError('prepared map manifest differs')
    p.update(options=options, map_options=map_options, selection=selection)
    sidecar = run/SIDECAR
    sidecar.write_text(json.dumps(p, indent=2, ensure_ascii=False), encoding='utf-8')
    identity_path=run/'external_run.json'
    identity=json.loads(identity_path.read_text(encoding='utf-8'))
    identity['research_selection_sha256']=sha256(sidecar)
    identity_path.write_text(json.dumps(identity,indent=2,ensure_ascii=False),encoding='utf-8')
    _verify(run)
    return run

def _verify(run):
    run=Path(run).resolve(strict=True)
    _safe_output_root(run)
    identity=json.loads((run/'external_run.json').read_text(encoding='utf-8'))
    sidecar=run/SIDECAR
    if identity.get('research_selection_sha256') != sha256(sidecar): raise ValueError('research sidecar changed')
    if set(identity['sources']) != set(_collect_source_paths(ROOT)): raise ValueError('project source file set changed')
    saved=json.loads(sidecar.read_text(encoding='utf-8'))
    cfg=validate_prepared_run(run)
    if any(getattr(cfg,k) != v for k,v in saved['options'].items()): raise ValueError('prepared config changed')
    current,_,_,_=research_preflight(saved['options'],saved['map_options'],saved['selection'])
    if any(saved.get(k)!=v for k,v in current.items()): raise ValueError('industrial source changed')
    if w.signature(json.loads((run/'map_manifest.json').read_text(encoding='utf-8'))) != current['signature']:
        raise ValueError('prepared manifest selection changed')
    return cfg

def verify_training(run):
    """Read-only validation of the complete prepared run and source set."""
    return _verify(run)

def _write_json(path, value):
    path=Path(path); temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        temp.write_text(json.dumps(value,indent=2),encoding='utf-8')
        for attempt in range(4):
            try:
                temp.replace(path)
                break
            except OSError as exc:
                if getattr(exc,'winerror',None) not in (32,33) or attempt == 3: raise
                time.sleep(.05 * (attempt+1))
    finally:
        temp.unlink(missing_ok=True)

def _now():
    return datetime.now(timezone.utc).isoformat()

def _process_identity(pid):
    # None means inaccessible/unverifiable; missing means this PID is gone.
    try:
        import psutil
        try:
            process = psutil.Process(pid)
            if process.status() == psutil.STATUS_ZOMBIE: return 'missing'
            return process.create_time()
        except psutil.NoSuchProcess:
            return 'missing'
        except (psutil.AccessDenied, psutil.Error, OSError, ValueError):
            return None
    except ImportError:
        return None

def _hidden_flags(*, child):
    if os.name != 'nt': return 0
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    return flags if child else flags | getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0) | getattr(subprocess, 'CREATE_BREAKAWAY_FROM_JOB', 0x01000000)

def _worker_env():
    env = os.environ.copy()
    env.update(PYTHONUNBUFFERED='1', PYTHONFAULTHANDLER='1', NUMBA_NUM_THREADS='2', OMP_NUM_THREADS='2',
               MKL_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2')
    return env

def launch_training(run, *, enabled=False, interpreter=sys.executable, purpose='exploratory_training'):
    if enabled is not True: return None
    if purpose != 'exploratory_training': raise ValueError('exploratory_training purpose required')
    run=Path(run).resolve(strict=True)
    _verify(run)
    if any((run/n).exists() for n in ('TRAINING_STARTED.lock','checkpoints','runs','logs','training_handle.json')):
        raise ValueError('run already started or contains outputs')
    # Parent claims launch exclusively; trainer separately claims TRAINING_STARTED.lock.
    with (run/'TRAINING_LAUNCH.lock').open('x',encoding='utf-8') as claim:
        claim.write(datetime.now(timezone.utc).isoformat())
    cmd=[str(interpreter),'-B','-u','-m','sim2d.iotj_training','--worker',str(run)]
    flags=_hidden_flags(child=False)
    try:
        with (run/'training.log').open('ab',buffering=0) as log:
            child=subprocess.Popen(cmd,cwd=str(ROOT),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                                   creationflags=flags,start_new_session=os.name!='nt',env=_worker_env())
    except Exception as exc:
        _write_json(run/'job_state.json',{'state':'FAILED','exit_code':None,'finished_at':_now(),
                    'error_type':type(exc).__name__,'error':str(exc),'traceback':traceback.format_exc(),
                    'action':'Inspect the OS error and, on Windows, whether the parent job permits breakaway; prepare a fresh run after resolving it.'})
        raise
    # The process exists now. A handle write failure must not overwrite its state
    # with FAILED: the independently running worker is the state authority.
    handle={'pid':child.pid,'process_create_time':_process_identity(child.pid),'run':str(run),'command':cmd,'purpose':purpose}
    _write_json(run/'training_handle.json',handle)
    return handle

def _worker(run):
    run=Path(run).resolve(strict=True)
    child=None
    state={'state':'RUNNING','pid':os.getpid(),'process_create_time':_process_identity(os.getpid()),
           'started_at':_now(),'heartbeat_at':_now()}
    _write_json(run/'job_state.json',state)
    try:
        _verify(run)
        cmd=w.command(run, sys.executable, train=True)
        cmd.insert(2, '-u')
        child=subprocess.Popen(cmd,cwd=str(ROOT),env=_worker_env(),creationflags=_hidden_flags(child=True))
        state['trainer']={'pid':child.pid,'process_create_time':_process_identity(child.pid)}
        while True:
            state['heartbeat_at']=_now()
            try: state['progress']=_latest_metrics(_read_metrics(run))
            except (OSError,ValueError): state['progress']=None
            _write_json(run/'job_state.json',state)
            try:
                code=child.wait(timeout=5)
                break
            except subprocess.TimeoutExpired:
                continue
        unsigned=code & 0xffffffff
        state.update(state='COMPLETE' if code==0 else 'FAILED',exit_code=code,
                     exit_code_hex=f'0x{unsigned:08X}',
                     exit_code_signed=unsigned if unsigned < 0x80000000 else unsigned-0x100000000,
                     finished_at=_now(),heartbeat_at=_now())
        _write_json(run/'job_state.json',state)
        return code
    except BaseException as exc:
        traceback.print_exc()
        state.update(state='UNKNOWN' if child is not None else 'FAILED',exit_code=None,finished_at=_now(),error_type=type(exc).__name__,
                     error=f'{type(exc).__name__}: {exc}',traceback=traceback.format_exc())
        if child is not None:
            state['observation']='Wrapper failed after trainer spawn; trainer outcome is unknown and it may still be running.'
        _write_json(run/'job_state.json',state)
        return 1

def _read_metrics(run):
    root=Path(run)/'runs'
    if not root.is_dir(): return []
    dirs=[p for p in root.iterdir() if p.is_dir()]
    if len(dirs)>1: raise ValueError('multiple trainer metric directories in isolated run')
    if not dirs: return []
    p=dirs[0]/'metrics.jsonl'; rows=[]
    if p.exists():
        for line in p.read_text(encoding='utf-8',errors='replace').splitlines():
            try: row=json.loads(line)
            except (ValueError,TypeError): continue
            if isinstance(row,dict): rows.append(row)
        return rows
    p=dirs[0]/'metrics.csv'
    if p.exists():
        with p.open(encoding='utf-8',newline='') as f: return list(csv.DictReader(f))
    return []

_METRIC_FIELDS = ('update','coverage','reward','policy_loss','value_loss','entropy','approx_kl')

def _latest_metrics(rows):
    result = {'train': {}, 'eval': {}}
    for row in rows:
        mode = row.get('mode')
        if mode not in result: continue
        values = {}
        for key in _METRIC_FIELDS:
            try: value = float(row[key])
            except (KeyError, TypeError, ValueError): continue
            if math.isfinite(value): values[key] = value
        if values: result[mode] = values
    return result

def read_training_status(run):
    run=Path(run).resolve(strict=True)
    def read(name, default):
        p=run/name
        return json.loads(p.read_text(encoding='utf-8')) if p.is_file() else default
    state=read('job_state.json',{'state':'STARTING' if (run/'TRAINING_LAUNCH.lock').exists() else 'PREPARED'})
    state['handle']=read('training_handle.json',None)
    state['run']=str(run)
    trainer=state.get('trainer') or {}
    trainer_pid=trainer.get('pid'); trainer_expected=trainer.get('process_create_time')
    state['trainer_liveness']='UNKNOWN'
    if isinstance(trainer_pid,int) and isinstance(trainer_expected,(int,float)):
        current_trainer=_process_identity(trainer_pid)
        if current_trainer == 'missing' or (current_trainer is not None and current_trainer != trainer_expected):
            state['trainer_liveness']='NOT_LIVE'
        elif current_trainer is not None:
            state['trainer_liveness']='LIVE'
    if state['state'] in ('RUNNING', 'STARTING'):
        identity=state if state['state']=='RUNNING' else (state['handle'] or {})
        pid=identity.get('pid'); expected=identity.get('process_create_time')
        if not isinstance(pid, int) or not isinstance(expected, (int,float)):
            state['state']='UNKNOWN'
        else:
            current=_process_identity(pid)
            if current is None: state['state']='UNKNOWN'
            elif current == 'missing' or current != expected: state['state']='LOST'
        if state['state'] in ('LOST','UNKNOWN'):
            state['observation']='Wrapper liveness unavailable or lost; training child status is unknown.'
            if state['trainer_liveness'] == 'LIVE': state['observation']+=' Recorded trainer is currently live.'
    log=run/'training.log'
    state['log_tail']='\n'.join(log.read_text(encoding='utf-8',errors='replace').splitlines()[-30:]) if log.exists() else ''
    trainer_logs=sorted((run/'logs').glob('*/train.log')) if (run/'logs').is_dir() else []
    state['trainer_log_path']=str(trainer_logs[0]) if len(trainer_logs)==1 else None
    state['trainer_log_tail']='\n'.join(trainer_logs[0].read_text(encoding='utf-8',errors='replace').splitlines()[-30:]) if len(trainer_logs)==1 else ''
    if not state['log_tail']: state['log_tail']=state['trainer_log_tail']
    state['metrics']=_read_metrics(run)
    state['latest']=_latest_metrics(state['metrics'])
    return state

def watch_training(run, poll_seconds=2, max_polls=None):
    """Read-only persistent monitor; no whole-output clearing or relaunch."""
    from sim2d.training_monitor import watch_training as persistent_watch
    return persistent_watch(run, poll_seconds=poll_seconds, max_polls=max_polls,
                            read_status=read_training_status)

if __name__ == '__main__':
    if len(sys.argv)!=3 or sys.argv[1]!='--worker': raise SystemExit('worker invocation required')
    raise SystemExit(_worker(sys.argv[2]))
