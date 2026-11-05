"""Detached sequential GPU-first research campaign and read-only notebook monitor."""
from pathlib import Path
import json,os,subprocess,sys,time,traceback,uuid
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path: sys.path.insert(0,str(ROOT))
from scripts import gpu_first_training as g
from sim2d import iotj_training as old
from sim2d.external_maps import sha256
SCRIPT=Path(__file__).resolve()

def create_campaign(runs,*,enabled=False):
    if enabled is not True: return None
    records=[]
    for run in runs:
        run=Path(run).resolve(strict=True)
        if run.parent!=(ROOT/'runs/active_exploration/iotj_training').resolve():
            raise ValueError('producer outside campaign training root')
        cfg=g.verify_training(run)
        if cfg.cuda is not True: raise ValueError('GPU-first prepared run required')
        if (run/'TRAINING_LAUNCH.lock').exists(): raise ValueError('already launched producer')
        records.append({'seed':cfg.seed,'run':str(run),'config_sha256':sha256(run/'training_config.json')})
    if not records or len({r['seed'] for r in records})!=len(records):
        raise ValueError('unique training seeds required')
    path=ROOT/'runs/active_exploration/iotj_campaigns'/(datetime.now().strftime('%Y%m%d_%H%M%S_')+uuid.uuid4().hex[:12])
    path.mkdir(parents=True,exist_ok=False)
    old._write_json(path/'campaign.json',{'version':1,'script_sha256':sha256(SCRIPT),'runs':records})
    old._write_json(path/'campaign_state.json',{'state':'PREPARED','current_index':0,'completed_seeds':[]})
    return path

def validate_campaign(path):
    path=Path(path).resolve(strict=True)
    if path.parent!=(ROOT/'runs/active_exploration/iotj_campaigns').resolve():
        raise ValueError('campaign outside approved root')
    manifest=json.loads((path/'campaign.json').read_text(encoding='utf-8'))
    if manifest.get('version')!=1 or manifest.get('script_sha256')!=sha256(SCRIPT):
        raise ValueError('campaign source or version changed')
    if not manifest.get('runs') or len({r['seed'] for r in manifest['runs']})!=len(manifest['runs']):
        raise ValueError('invalid campaign seeds')
    for r in manifest['runs']:
        run=Path(r['run']).resolve(strict=True)
        if run.parent!=(ROOT/'runs/active_exploration/iotj_training').resolve():
            raise ValueError('producer outside approved root')
        cfg=g.verify_training(run)
        if cfg.seed!=r['seed'] or not cfg.cuda or sha256(run/'training_config.json')!=r['config_sha256']:
            raise ValueError('campaign producer configuration drift')
    return manifest

def launch_campaign(path,*,enabled=False,interpreter=sys.executable):
    if enabled is not True: return None
    path=Path(path).resolve(strict=True); validate_campaign(path)
    with (path/'CAMPAIGN_LAUNCH.lock').open('x',encoding='utf-8') as f: f.write(old._now())
    cmd=[str(interpreter),'-B','-u',str(SCRIPT),'--worker',str(path)]
    try:
        with (path/'campaign.log').open('ab',buffering=0) as log:
            child=subprocess.Popen(cmd,cwd=str(ROOT),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                creationflags=old._hidden_flags(child=False),start_new_session=os.name!='nt',env=old._worker_env())
    except Exception as exc:
        old._write_json(path/'campaign_state.json',{'state':'FAILED','error':repr(exc),'finished_at':old._now()})
        raise
    handle={'pid':child.pid,'process_create_time':old._process_identity(child.pid),'command':cmd}
    old._write_json(path/'campaign_handle.json',handle)
    return handle

def _worker(path):
    path=Path(path).resolve(strict=True)
    with (path/'CAMPAIGN_WORKER.lock').open('x',encoding='utf-8') as f: f.write(old._now())
    state={'state':'RUNNING','pid':os.getpid(),'process_create_time':old._process_identity(os.getpid()),
           'started_at':old._now(),'heartbeat_at':old._now(),'current_index':0,'completed_seeds':[]}
    old._write_json(path/'campaign_state.json',state)
    try:
        manifest=validate_campaign(path)
        for index,record in enumerate(manifest['runs']):
            validate_campaign(path)
            state.update(current_index=index,heartbeat_at=old._now())
            old._write_json(path/'campaign_state.json',state)
            print(f"[campaign] starting {index+1}/{len(manifest['runs'])} seed={record['seed']} run={record['run']}",flush=True)
            handle=g.launch_training(record['run'],enabled=True,interpreter=sys.executable)
            state['current_handle']=handle
            started=time.monotonic()
            while True:
                child=g.read_training_status(record['run'])
                phase=child.get('state')
                state.update(heartbeat_at=old._now(),child_state=phase,progress=child.get('latest'),device=child.get('device'))
                old._write_json(path/'campaign_state.json',state)
                if phase=='COMPLETE' and child.get('exit_code')==0:
                    state['completed_seeds'].append(record['seed'])
                    break
                if phase in ('FAILED','UNKNOWN','LOST') or (phase=='COMPLETE' and child.get('exit_code')!=0):
                    state.update(state='FAILED' if phase=='FAILED' else 'UNKNOWN',finished_at=old._now(),
                        error=f'seed {record["seed"]}: {phase}; inspect producer, no automatic retry or next launch')
                    old._write_json(path/'campaign_state.json',state)
                    return 1
                if phase=='PREPARED' and time.monotonic()-started>120:
                    raise RuntimeError('trainer startup not observed; outcome unknown')
                time.sleep(10)
        state.update(state='COMPLETE',finished_at=old._now(),heartbeat_at=old._now())
        old._write_json(path/'campaign_state.json',state)
        return 0
    except BaseException as exc:
        traceback.print_exc()
        state.update(state='UNKNOWN',error=repr(exc),finished_at=old._now())
        old._write_json(path/'campaign_state.json',state)
        return 1

def read_campaign(path):
    path=Path(path).resolve(strict=True)
    manifest=json.loads((path/'campaign.json').read_text(encoding='utf-8'))
    state=json.loads((path/'campaign_state.json').read_text(encoding='utf-8'))
    if state.get('state')=='RUNNING':
        actual=old._process_identity(state.get('pid'))
        if actual=='missing' or (actual is not None and actual!=state.get('process_create_time')):
            state['state']='UNKNOWN'; state['observation']='Campaign worker is no longer live; child outcome must be inspected.'
        elif actual is None:
            state['state']='UNKNOWN'; state['observation']='Campaign worker liveness unavailable.'
    rows=[]
    for record in manifest['runs']:
        child=g.read_training_status(record['run'])
        rows.append({'seed':record['seed'],'run':record['run'],'state':child.get('state'),
            'update':child.get('latest',{}).get('train',{}).get('update'),
            'eval_coverage':child.get('latest',{}).get('eval',{}).get('coverage'),
            'device':child.get('device',{}).get('observed'),
            'trainer_liveness':child.get('trainer_liveness')})
    return {'path':str(path),'state':state,'runs':rows}

def monitor_status(path):
    report=read_campaign(path)
    index=min(int(report['state'].get('current_index',0)),len(report['runs'])-1)
    row=report['runs'][index]
    status=g.read_training_status(row['run'])
    banner=f"[campaign {report['state']['state']}] {index+1}/{len(report['runs'])} seed={row['seed']} | "+' | '.join(f"s{x['seed']}:{x['state']} upd={x['update']} device={x['device']}" for x in report['runs'])
    status['log_tail']=banner+'\n'+status.get('log_tail','')
    status['state']=report['state']['state']
    return status

def watch_campaign(path,poll_seconds=5,max_polls=None):
    from sim2d.training_monitor import watch_training
    return watch_training(path,poll_seconds=poll_seconds,max_polls=max_polls,read_status=monitor_status)

if __name__=='__main__':
    if len(sys.argv)!=3 or sys.argv[1]!='--worker': raise SystemExit('worker invocation required')
    raise SystemExit(_worker(sys.argv[2]))
