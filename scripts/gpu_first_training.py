"""GPU-first isolated training wrapper; existing prepared sources remain untouched."""
from __future__ import annotations
import hashlib
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import traceback
from dataclasses import asdict, replace
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from sim2d import iotj_training as old
from sim2d.external_maps import sha256

POLICY = 'device_policy.json'
JOURNAL = 'device_selection.json'
SCRIPT = Path(__file__).resolve()
research_preflight = old.research_preflight

def research_training_options(team_size=16, seed=7, agent_budget=2097152, cuda=True):
    return old.research_training_options(team_size, seed, agent_budget, cuda)

def _hash_object(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')).hexdigest()

def prepare_training(options, map_options, output_root, selection, *, enabled=False):
    if enabled is not True: return None
    run = old.prepare_training(options, map_options, output_root, selection, enabled=True)
    policy = {'version': 1, 'script_sha256': sha256(SCRIPT), 'config_sha256': sha256(run/'training_config.json'),
              'requested_cuda': options['cuda'], 'fallback': 'startup_only'}
    old._write_json(run/POLICY, policy)
    p = run/'external_run.json'
    identity = json.loads(p.read_text(encoding='utf-8'))
    identity['device_policy_sha256'] = sha256(run/POLICY)
    old._write_json(p, identity)
    verify_training(run)
    return run

def verify_training(run):
    cfg = old.verify_training(run)
    run = Path(run)
    identity = json.loads((run/'external_run.json').read_text(encoding='utf-8'))
    if identity.get('device_policy_sha256') != sha256(run/POLICY): raise ValueError('device policy seal mismatch')
    policy = json.loads((run/POLICY).read_text(encoding='utf-8'))
    if policy != {'version': 1, 'script_sha256': sha256(SCRIPT), 'config_sha256': sha256(run/'training_config.json'),
                  'requested_cuda': cfg.cuda, 'fallback': 'startup_only'}:
        raise ValueError('device policy or producer changed')
    return cfg

def _resolve_device(requested, torch_module=None):
    if not requested: return False, None, 'explicit CPU requested'
    try:
        if torch_module is None:
            import torch as torch_module
        try:
            available = torch_module.cuda.is_available()
        except Exception as exc:
            return False, None, f'CUDA availability check failed: {type(exc).__name__}: {exc}'
        if not available: return False, None, 'CUDA unavailable'
        try:
            torch_module.cuda.init()
            name = torch_module.cuda.get_device_name()
        except Exception as exc:
            return False, None, f'CUDA initialization or device name failed: {type(exc).__name__}: {exc}'
        return True, name, None
    except Exception as exc:
        return False, None, f'CUDA import failed: {type(exc).__name__}: {exc}'

def validate_effective_config(run, cfg):
    prepared = verify_training(run)
    run = Path(run)
    j = json.loads((run/JOURNAL).read_text(encoding='utf-8'))
    effective = j.get('effective_config')
    if not isinstance(effective, dict) or type(effective.get('cuda')) is not bool: raise ValueError('invalid effective config')
    expected = asdict(replace(prepared, cuda=effective['cuda']))
    if (effective != expected or asdict(cfg) not in (asdict(prepared), expected) or j.get('effective_config_sha256') != _hash_object(expected)
        or j.get('script_sha256') != sha256(SCRIPT) or j.get('prepared_config_sha256') != sha256(run/'training_config.json')
        or j.get('requested_cuda') is not prepared.cuda or (effective['cuda'] and not prepared.cuda)
        or j.get('version') != 1
        or (effective['cuda'] and (not isinstance(j.get('device_name'), str) or not j['device_name'].strip()))
        or (not effective['cuda'] and (not isinstance(j.get('fallback_reason'), str) or not j['fallback_reason'].strip()))
        or j.get('selected_device') != ('GPU' if effective['cuda'] else 'CPU')
        or j.get('observed_original_device') != ('cuda' if effective['cuda'] else 'cpu')):
        raise ValueError('device selection journal mismatch or original device unconfirmed')
    return replace(prepared, cuda=effective['cuda'])

class _DeviceFilter(logging.Filter):
    def __init__(self, run, journal):
        super().__init__(); self.run=run; self.journal=journal; self.first=True
    def filter(self, record):
        msg = record.getMessage()
        if msg.startswith('device='):
            observed=msg.split('=',1)[1].strip()
            self.journal['observed_original_device']=observed
            old._write_json(self.run/JOURNAL, self.journal)
            if observed != ('cuda' if self.journal['selected_device']=='GPU' else 'cpu'):
                raise RuntimeError('original trainer device differs from selected device')
        detail = f"device={self.journal['selected_device']} name={self.journal['device_name'] or 'none'} reason={self.journal['fallback_reason'] or 'none'}"
        if self.first:
            detail += f" requested_cuda={self.journal['requested_cuda']}"
            self.first=False
        record.msg=f'[{detail}] {msg}'; record.args=()
        return True

def _trainer(run):
    import train
    from sim2d.research_environments import validate_training_contract
    run=Path(run).resolve(strict=True)
    cfg=verify_training(run)
    validate_training_contract(cfg)
    if any((run/p).exists() for p in ('checkpoints','runs','logs')): raise ValueError('run already has training outputs')
    with (run/'TRAINING_STARTED.lock').open('x',encoding='utf-8') as handle:
        handle.write(json.dumps({'pid':os.getpid(),'started_utc':datetime.now(timezone.utc).isoformat()}))
    gpu,name,reason=_resolve_device(cfg.cuda)
    effective=replace(cfg,cuda=gpu)
    j={'version':1,'requested_cuda':cfg.cuda,'prepared_config_sha256':sha256(run/'training_config.json'),
       'effective_config':asdict(effective),'effective_config_sha256':_hash_object(asdict(effective)),
       'script_sha256':sha256(SCRIPT),'selected_device':'GPU' if gpu else 'CPU','device_name':name,
       'fallback_reason':reason,'observed_original_device':None}
    old._write_json(run/JOURNAL,j)
    logger=logging.getLogger(train._RUN_LOGGER_PREFIX+cfg.run_name)
    filt=_DeviceFilter(run,j); logger.addFilter(filt)
    previous=Path.cwd()
    try:
        os.chdir(run)
        train.train(effective)
    finally:
        os.chdir(previous); logger.removeFilter(filt)

def launch_training(run, *, enabled=False, interpreter=sys.executable, purpose='exploratory_training'):
    if enabled is not True: return None
    if purpose != 'exploratory_training': raise ValueError('exploratory_training purpose required')
    run=Path(run).resolve(strict=True); verify_training(run)
    if any((run/n).exists() for n in ('TRAINING_STARTED.lock','checkpoints','runs','logs','training_handle.json')):
        raise ValueError('run already started or contains outputs')
    with (run/'TRAINING_LAUNCH.lock').open('x',encoding='utf-8') as claim: claim.write(old._now())
    cmd=[str(interpreter),'-B','-u',str(SCRIPT),'--worker',str(run)]
    try:
        with (run/'training.log').open('ab',buffering=0) as log:
            child=subprocess.Popen(cmd,cwd=str(ROOT),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                creationflags=old._hidden_flags(child=False),start_new_session=os.name!='nt',env=old._worker_env())
    except Exception as exc:
        old._write_json(run/'job_state.json',{'state':'FAILED','exit_code':None,'finished_at':old._now(),
            'error_type':type(exc).__name__,'error':str(exc),'traceback':traceback.format_exc(),
            'action':'Inspect OS error and Windows job breakaway; prepare a fresh run after resolving it.'})
        raise
    handle={'pid':child.pid,'process_create_time':old._process_identity(child.pid),'run':str(run),'command':cmd,'purpose':purpose}
    old._write_json(run/'training_handle.json',handle)
    return handle

def _worker(run):
    run=Path(run).resolve(strict=True); child=None
    state={'state':'RUNNING','pid':os.getpid(),'process_create_time':old._process_identity(os.getpid()),
           'started_at':old._now(),'heartbeat_at':old._now()}
    old._write_json(run/'job_state.json',state)
    try:
        verify_training(run)
        cmd=[sys.executable,'-B','-u',str(SCRIPT),'--trainer',str(run)]
        child=subprocess.Popen(cmd,cwd=str(ROOT),env=old._worker_env(),creationflags=old._hidden_flags(child=True))
        state['trainer']={'pid':child.pid,'process_create_time':old._process_identity(child.pid)}
        while True:
            state['heartbeat_at']=old._now()
            try: state['progress']=old._latest_metrics(old._read_metrics(run))
            except (OSError,ValueError): state['progress']=None
            old._write_json(run/'job_state.json',state)
            try: code=child.wait(timeout=5); break
            except subprocess.TimeoutExpired: continue
        unsigned=code & 0xffffffff
        state.update(state='COMPLETE' if code==0 else 'FAILED',exit_code=code,exit_code_hex=f'0x{unsigned:08X}',
                     exit_code_signed=unsigned if unsigned<0x80000000 else unsigned-0x100000000,
                     finished_at=old._now(),heartbeat_at=old._now())
        old._write_json(run/'job_state.json',state); return code
    except BaseException as exc:
        traceback.print_exc()
        state.update(state='UNKNOWN' if child is not None else 'FAILED',exit_code=None,finished_at=old._now(),
                     error_type=type(exc).__name__,error=f'{type(exc).__name__}: {exc}',traceback=traceback.format_exc())
        if child is not None: state['observation']='Wrapper failed after trainer spawn; trainer outcome is unknown and it may still be running.'
        old._write_json(run/'job_state.json',state); return 1

def read_training_status(run):
    state=old.read_training_status(run)
    journal=Path(run)/JOURNAL
    if journal.is_file():
        try:
            j=json.loads(journal.read_text(encoding='utf-8'))
            observed=j.get('observed_original_device')
            state['device']={'observed': observed if observed in ('cpu','cuda') else None,
                             'requested_cuda':j.get('requested_cuda'), 'selected':j.get('selected_device'),
                             'name':j.get('device_name'), 'reason':j.get('fallback_reason'),
                             'source':'device journal; unverified status display'}
        except (OSError,ValueError,TypeError):
            state['device']={'observed':None,'source':'unreadable device journal'}
    else:
        import re
        from itertools import islice
        startup=''
        log_path=state.get('trainer_log_path')
        if log_path:
            try:
                with Path(log_path).open(encoding='utf-8',errors='replace') as log:
                    startup=''.join(islice(log,512))
            except OSError:
                pass
        match=re.search(r'(?m)\bdevice=(cpu|cuda)(?::\d+)?\s*$', startup+'\n'+state.get('trainer_log_tail','')+'\n'+state.get('log_tail',''))
        state['device']={'observed':match.group(1) if match else None,'source':'legacy trainer startup or log tail'}
    return state

def watch_training(run, poll_seconds=2, max_polls=None):
    from sim2d.training_monitor import watch_training as persistent_watch
    return persistent_watch(run,poll_seconds=poll_seconds,max_polls=max_polls,read_status=read_training_status)

if __name__ == '__main__':
    if len(sys.argv)!=3 or sys.argv[1] not in ('--worker','--trainer'): raise SystemExit('worker or trainer invocation required')
    if sys.argv[1]=='--worker': raise SystemExit(_worker(sys.argv[2]))
    _trainer(sys.argv[2])
