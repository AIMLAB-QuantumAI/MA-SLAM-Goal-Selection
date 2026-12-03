"""Owned process waits and durable exit receipts; status-cache failures are nonfatal."""
from pathlib import Path
import json,os,sys,time,uuid,subprocess,traceback
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from scripts import gpu_first_training as g,training_campaign as legacy
from sim2d import iotj_training as old
from sim2d.external_maps import sha256
SCRIPT=Path(__file__).resolve()

def write_state(path,value,*,replace=None,sleep=time.sleep,attempts=9):
    path=Path(path); temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    temp.write_text(json.dumps(value,indent=2),encoding='utf-8')
    try:
        for i in range(attempts):
            try:
                (os.replace if replace is None else replace)(temp,path)
                return
            except OSError as exc:
                if getattr(exc,'winerror',None) not in (5,32,33) or i==attempts-1: raise
                sleep(min(.05*2**i,1.))
    finally: temp.unlink(missing_ok=True)

def _publish(path,state):
    try: write_state(path,state); return True
    except OSError as exc:
        entry={'at':old._now(),'path':str(path),'error':repr(exc),'action':'retain child ownership; continue waiting'}
        try:
            with (Path(path).parent/'state_write_errors.jsonl').open('a',encoding='utf-8') as f:
                f.write(json.dumps(entry)+'\n')
        except OSError: print(json.dumps(entry),file=sys.stderr,flush=True)
        return False

def _receipt(path,value):
    # An immutable new file avoids replace conflicts on the frequently read cache.
    path=Path(path)
    if path.exists(): raise FileExistsError(path)
    temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temp.open('x',encoding='utf-8') as f:
            json.dump(value,f,indent=2); f.flush(); os.fsync(f.fileno())
        for i in range(9):
            try: temp.rename(path); return
            except OSError as exc:
                if getattr(exc,'winerror',None) not in (5,32,33) or i==8: raise
                time.sleep(min(.05*2**i,1.))
    finally: temp.unlink(missing_ok=True)

def create_campaign(runs,*,enabled=False):
    if enabled is not True: return None
    records=[]
    for run in runs:
        run=Path(run).resolve(strict=True); cfg=g.verify_training(run)
        if run.parent!=(ROOT/'runs/active_exploration/iotj_training').resolve() or cfg.cuda is not True:
            raise ValueError('isolated GPU-first run required')
        if any((run/n).exists() for n in ('TRAINING_LAUNCH.lock','TRAINING_STARTED.lock','runs','logs','checkpoints','trainer_exit.json')):
            raise ValueError('producer already started; no automatic retry')
        records.append({'seed':cfg.seed,'run':str(run),'config_sha256':sha256(run/'training_config.json')})
    if not records or len({r['seed'] for r in records})!=len(records): raise ValueError('unique seeds required')
    path=ROOT/'runs/active_exploration/iotj_campaigns'/(datetime.now().strftime('%Y%m%d_%H%M%S_')+uuid.uuid4().hex[:12])
    path.mkdir(parents=True,exist_ok=False)
    write_state(path/'campaign.json',{'version':2,'script_sha256':sha256(SCRIPT),'runs':records,
        'completion_basis':'owned supervisor/trainer wait results; immutable exit receipts'})
    write_state(path/'campaign_state.json',{'state':'PREPARED','current_index':0,'completed_seeds':[]})
    return path

def validate_campaign(path):
    path=Path(path).resolve(strict=True)
    if path.parent!=(ROOT/'runs/active_exploration/iotj_campaigns').resolve(): raise ValueError('invalid campaign root')
    m=json.loads((path/'campaign.json').read_text(encoding='utf-8'))
    if m.get('version')!=2 or m.get('script_sha256')!=sha256(SCRIPT): raise ValueError('campaign source changed')
    for r in m['runs']:
        cfg=g.verify_training(r['run'])
        if cfg.seed!=r['seed'] or not cfg.cuda or sha256(Path(r['run'])/'training_config.json')!=r['config_sha256']:
            raise ValueError('producer identity changed')
    return m

def launch_campaign(path,*,enabled=False,interpreter=sys.executable):
    if enabled is not True: return None
    path=Path(path).resolve(strict=True); validate_campaign(path)
    with (path/'CAMPAIGN_LAUNCH.lock').open('x',encoding='utf-8') as f: f.write(old._now())
    cmd=[str(interpreter),'-B','-u',str(SCRIPT),'--worker',str(path)]
    try:
        with (path/'campaign.log').open('ab',buffering=0) as log:
            child=subprocess.Popen(cmd,cwd=str(ROOT),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                creationflags=old._hidden_flags(child=False),start_new_session=os.name!='nt',env=old._worker_env())
    except BaseException as exc:
        _publish(path/'campaign_state.json',{'state':'FAILED','error':repr(exc),'finished_at':old._now()}); raise
    handle={'pid':child.pid,'process_create_time':old._process_identity(child.pid),'command':cmd}
    _publish(path/'campaign_handle.json',handle)
    return handle

def supervise(run):
    run=Path(run).resolve(strict=True); cfg=g.verify_training(run)
    if any((run/n).exists() for n in ('TRAINING_STARTED.lock','runs','logs','checkpoints','trainer_exit.json')):
        raise ValueError('producer already has training outputs')
    with (run/'TRAINING_LAUNCH.lock').open('x',encoding='utf-8') as f: f.write(old._now())
    state={'state':'RUNNING','pid':os.getpid(),'process_create_time':old._process_identity(os.getpid()),
           'started_at':old._now(),'heartbeat_at':old._now(),'supervisor_version':2}
    _publish(run/'training_handle.json',{'pid':state['pid'],'process_create_time':state['process_create_time'],
        'run':str(run),'command':[str(SCRIPT),'--supervise',str(run)],'purpose':'exploratory_training'})
    _publish(run/'job_state.json',state)
    child=None
    try:
        cmd=[sys.executable,'-B','-u',str(g.SCRIPT),'--trainer',str(run)]
        with (run/'training.log').open('ab',buffering=0) as log:
            child=subprocess.Popen(cmd,cwd=str(ROOT),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                creationflags=old._hidden_flags(child=True),env=old._worker_env())
        state['trainer']={'pid':child.pid,'process_create_time':old._process_identity(child.pid)}
        while True:
            state['heartbeat_at']=old._now()
            try: state['progress']=old._latest_metrics(old._read_metrics(run))
            except (OSError,ValueError): pass
            _publish(run/'job_state.json',state)
            try: code=child.wait(timeout=5); break
            except subprocess.TimeoutExpired: continue
        result={'run':str(run),'seed':cfg.seed,'exit_code':code,'finished_at':old._now(),
                'trainer':state['trainer'],'supervisor_pid':state['pid'],
                'config_sha256':sha256(run/'training_config.json'),'supervisor_sha256':sha256(SCRIPT),
                'basis':'direct Popen.wait return value'}
        _receipt(run/'trainer_exit.json',result)
        state.update(state='COMPLETE' if code==0 else 'FAILED',exit_code=code,finished_at=result['finished_at'],
                     exit_code_hex=f'0x{code&0xffffffff:08X}')
        _publish(run/'job_state.json',state)
        return code
    except BaseException as exc:
        traceback.print_exc()
        _publish(run/'job_state.json',dict(state,state='UNKNOWN' if child else 'FAILED',error=repr(exc),finished_at=old._now()))
        return 1

def worker(path):
    path=Path(path).resolve(strict=True)
    with (path/'CAMPAIGN_WORKER.lock').open('x',encoding='utf-8') as f: f.write(old._now())
    state={'state':'RUNNING','pid':os.getpid(),'process_create_time':old._process_identity(os.getpid()),
           'started_at':old._now(),'heartbeat_at':old._now(),'current_index':0,'completed_seeds':[]}
    _publish(path/'campaign_state.json',state)
    child=None
    try:
        m=validate_campaign(path)
        code=0
        for i,record in enumerate(m['runs']):
            validate_campaign(path)
            state.update(current_index=i,heartbeat_at=old._now())
            _publish(path/'campaign_state.json',state)
            print(f"Starting seed {record['seed']} ({i+1}/{len(m['runs'])})",flush=True)
            child=subprocess.Popen([sys.executable,'-B','-u',str(SCRIPT),'--supervise',record['run']],
                cwd=str(ROOT),stdin=subprocess.DEVNULL,creationflags=old._hidden_flags(child=True),env=old._worker_env())
            state['current_handle']={'pid':child.pid,'process_create_time':old._process_identity(child.pid)}
            while True:
                state['heartbeat_at']=old._now(); _publish(path/'campaign_state.json',state)
                try: code=child.wait(timeout=10); break
                except subprocess.TimeoutExpired: continue
            if code!=0: break
            exit_record=json.loads((Path(record['run'])/'trainer_exit.json').read_text(encoding='utf-8'))
            if exit_record.get('exit_code')!=0: raise ValueError('supervisor/trainer exit disagreement')
            state['completed_seeds'].append(record['seed'])
        result={'exit_code':code,'completed_seeds':state['completed_seeds'],'finished_at':old._now(),'script_sha256':sha256(SCRIPT)}
        _receipt(path/'campaign_exit.json',result)
        state.update(state='COMPLETE' if code==0 else 'FAILED',exit_code=code,finished_at=result['finished_at'])
        _publish(path/'campaign_state.json',state)
        return code
    except BaseException as exc:
        traceback.print_exc(); _publish(path/'campaign_state.json',dict(state,state='UNKNOWN',error=repr(exc),finished_at=old._now()))
        return 1

def read_campaign(path):
    path=Path(path).resolve(strict=True)
    report=legacy.read_campaign(path)
    for row in report['runs']:
        run=Path(row['run']); receipt=run/'trainer_exit.json'
        if receipt.exists():
            data=json.loads(receipt.read_text(encoding='utf-8'))
            if (data.get('run')!=str(run.resolve()) or data.get('config_sha256')!=sha256(run/'training_config.json') or
                data.get('supervisor_sha256')!=sha256(SCRIPT)):
                raise ValueError('exit receipt identity mismatch')
            row['state']='COMPLETE' if data['exit_code']==0 else 'FAILED'
            row['exit_code']=data['exit_code']; row['completion_basis']='trainer_exit.json / actual process wait'
    final=path/'campaign_exit.json'
    if final.exists():
        data=json.loads(final.read_text(encoding='utf-8'))
        if data.get('script_sha256')!=sha256(SCRIPT): raise ValueError('campaign receipt source mismatch')
        report['state'].update(state='COMPLETE' if data['exit_code']==0 else 'FAILED',**data)
    return report

if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1] not in ('--worker','--supervise'): raise SystemExit('worker or supervise invocation required')
    raise SystemExit(worker(sys.argv[2]) if sys.argv[1]=='--worker' else supervise(sys.argv[2]))
