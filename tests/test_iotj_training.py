import json
import pytest
from sim2d import iotj_training as t


def _capture_notebook_display(monkeypatch):
    """Observe persistent HTML output rather than the removed stdout redraw."""
    import IPython.display
    rendered=[]
    def record(value,*args,**kwargs):
        if hasattr(value,'data'): rendered.append(value.data)
    monkeypatch.setattr(IPython.display,'display',record)
    monkeypatch.setattr(IPython.display,'update_display',record)
    monkeypatch.setattr(IPython.display,'clear_output',lambda **k:pytest.fail('monitor must not clear output'))
    return rendered

def test_options_and_disabled(tmp_path):
    for team in (4,16,64):
        o=t.research_training_options(team)
        assert o['num_agents']==team and o['env_variant']=='component'
        assert o['delivery_mode']=='transport' and o['relay_policy']=='none'
    assert t.prepare_training({}, {}, tmp_path, {}, enabled=False) is None
    assert t.launch_training(tmp_path, enabled=False) is None
    assert not list(tmp_path.iterdir())

def test_metrics_partial_and_run_scope(tmp_path):
    run=tmp_path/'run'; p=run/'runs'/'abc'; p.mkdir(parents=True)
    (p/'metrics.jsonl').write_text('{"mode":"train","update":1,"coverage":0.2}\n{"mode":')
    (tmp_path/'metrics.jsonl').write_text('{"coverage":99}\n')
    rows=t._read_metrics(run)
    assert len(rows)==1 and rows[0]['coverage']==0.2

def test_launch_gate_and_duplicate(tmp_path, monkeypatch):
    monkeypatch.setattr(t,'_verify',lambda p: None)
    calls=[]
    monkeypatch.setattr(t.subprocess,'Popen',lambda *a,**kw: calls.append(1) or type('P',(),{'pid':12})())
    h=t.launch_training(tmp_path,enabled=True)
    assert h['pid']==12 and calls==[1]
    with pytest.raises((FileExistsError,ValueError)):
        t.launch_training(tmp_path,enabled=True)
    assert calls==[1]

from test_iotj_workflow import bundle
from sim2d import iotj_workflow as w

def test_fixture_prepare_provenance_and_drift(bundle,tmp_path,monkeypatch):
    o=t.research_training_options(16,agent_budget=4096)
    maps=w.selected_options(bundle,16)
    selection=dict(team_size=16,track='density_matched',profile=16)
    run=t.prepare_training(o,maps,tmp_path,selection,enabled=True)
    assert run.parent == tmp_path
    assert t.verify_training(run).num_agents==16
    saved=(run/t.SIDECAR).read_text(encoding='utf-8')
    (run/t.SIDECAR).write_text(saved+' ',encoding='utf-8')
    with pytest.raises(ValueError,match='sidecar'): t.launch_training(run,enabled=True)
    assert not (run/'TRAINING_LAUNCH.lock').exists()
    (run/t.SIDECAR).write_text(saved,encoding='utf-8')
    monkeypatch.setattr(t,'_collect_source_paths',lambda root: [])
    with pytest.raises(ValueError,match='source file set'): t._verify(run)
    (run/'training.log').write_text('still available',encoding='utf-8')
    assert t.read_training_status(run)['log_tail']=='still available'

def test_worker_failure_records_exit_and_reconnect(tmp_path,monkeypatch):
    monkeypatch.setattr(t,'_verify',lambda p:None)
    monkeypatch.setattr(t.subprocess,'Popen',lambda *a,**kw:type('P',(),{'pid':42,'wait':lambda self,timeout:9})())
    assert t._worker(tmp_path)==9
    (tmp_path/'training.log').write_text('final failure line',encoding='utf-8')
    s=t.read_training_status(tmp_path)
    assert s['state']=='FAILED' and s['exit_code']==9 and 'final failure line' in s['log_tail']
    assert t.read_training_status(tmp_path)==s

def test_spawn_failure_is_durable_and_claimed(tmp_path,monkeypatch):
    monkeypatch.setattr(t,'_verify',lambda p:None)
    def fail(*a,**k): raise OSError('spawn failed')
    monkeypatch.setattr(t.subprocess,'Popen',fail)
    with pytest.raises(OSError): t.launch_training(tmp_path,enabled=True)
    assert t.read_training_status(tmp_path)['state']=='FAILED'
    with pytest.raises(FileExistsError): t.launch_training(tmp_path,enabled=True)

def test_multiple_nested_metric_dirs_rejected(tmp_path):
    (tmp_path/'runs'/'one').mkdir(parents=True)
    (tmp_path/'runs'/'two').mkdir()
    with pytest.raises(ValueError,match='multiple'): t._read_metrics(tmp_path)

def test_all_fixture_teams_and_config_contract(bundle,tmp_path):
    import numpy as np
    catalog_path=bundle/'catalog.json'; catalog=json.loads(catalog_path.read_text())
    for i,side in enumerate(('train','validation')):
        a=np.zeros((35+i,40+i),dtype=np.int8); a[[0,-1],:]=-1; a[:,[0,-1]]=-1
        file=bundle/f'64_{i}.npz'
        np.savez_compressed(file,gt_map=a,unknown_mask=np.zeros(a.shape,dtype=bool),evaluation_mask=a==0)
        catalog['records'].append(dict(id=f'64_{i}',prepared_file=file.name,prepared_sha256=w.sha256(file),split=side,dataset='synthetic_industrial',group=f'64_{i}',agents_profile=64,resolution_m_per_cell=.4,resolution_status='declared'))
    catalog['team_sizes'].append(64)
    catalog_path.write_text(json.dumps(catalog))
    manifest=bundle/'bundle_manifest.json'
    files=json.loads(manifest.read_text())['files']
    files['catalog.json']=w.sha256(catalog_path)
    for i in range(2): files[f'64_{i}.npz']=w.sha256(bundle/f'64_{i}.npz')
    manifest.write_text(json.dumps({'files':files}))
    for team in (4,16,64):
        opts=t.research_training_options(team,agent_budget=4096)
        maps=w.selected_options(bundle,team); sel=dict(team_size=team,track='density_matched',profile=team)
        assert t.research_preflight(opts,maps,sel)[1].num_agents==team
        with pytest.raises(ValueError): t.research_preflight(dict(opts,relay_policy='always'),maps,sel)

def test_watch_interrupt_does_not_spawn(tmp_path,monkeypatch):
    import IPython.display
    import matplotlib.pyplot as plt
    (tmp_path/'training.log').write_text('live')
    t._write_json(tmp_path/'job_state.json',{'state':'RUNNING','pid':123,'process_create_time':5.0})
    monkeypatch.setattr(t,'_process_identity',lambda pid:5.0)
    _capture_notebook_display(monkeypatch)
    monkeypatch.setattr(t.time,'sleep',lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    monkeypatch.setattr(t.subprocess,'Popen',lambda *a,**k:pytest.fail('watch must not launch'))
    monkeypatch.setattr(t.os,'kill',lambda *a,**k:pytest.fail('watch must not kill'))
    assert t.watch_training(tmp_path,poll_seconds=.1)['state']=='RUNNING'
    assert t.read_training_status(tmp_path)['state']=='RUNNING'
    assert not plt.get_fignums()

def test_worker_unbuffered_hidden_child_and_thread_environment(tmp_path,monkeypatch):
    monkeypatch.setattr(t,'_verify',lambda p:None)
    called=[]
    monkeypatch.setattr(t.subprocess,'Popen',lambda *a,**kw:called.append((a,kw)) or type('P',(),{'pid':42,'wait':lambda self,timeout:0})())
    assert t._worker(tmp_path)==0
    args,kw=called[0]
    assert '-u' in args[0] and args[0].index('-u') < args[0].index(str(w.ROOT/'scripts/train_external_maps.py'))
    assert kw['env']['PYTHONUNBUFFERED']=='1' and kw['env']['NUMBA_NUM_THREADS']=='2' and kw['env']['OMP_NUM_THREADS']=='2'
    assert kw['creationflags']==t._hidden_flags(child=True)
    assert kw['env'].get('CUDA_VISIBLE_DEVICES')!='-1'

def test_launch_env_and_identity(tmp_path,monkeypatch):
    monkeypatch.setattr(t,'_verify',lambda p:None)
    monkeypatch.setattr(t,'_process_identity',lambda pid: 111.5)
    calls=[]
    monkeypatch.setattr(t.subprocess,'Popen',lambda *a,**k:calls.append((a,k)) or type('P',(),{'pid':123})())
    handle=t.launch_training(tmp_path,enabled=True)
    assert handle['process_create_time']==111.5
    assert calls[0][1]['env']['NUMBA_NUM_THREADS']=='2'
    assert calls[0][1]['creationflags']==t._hidden_flags(child=False)

def test_worker_liveness_is_conservative(tmp_path,monkeypatch):
    t._write_json(tmp_path/'job_state.json',{'state':'RUNNING','pid':123,'process_create_time':5.0})
    monkeypatch.setattr(t,'_process_identity',lambda pid: 5.0)
    assert t.read_training_status(tmp_path)['state']=='RUNNING'
    monkeypatch.setattr(t,'_process_identity',lambda pid: 6.0)
    assert t.read_training_status(tmp_path)['state']=='LOST'
    monkeypatch.setattr(t,'_process_identity',lambda pid: None)
    assert t.read_training_status(tmp_path)['state']=='UNKNOWN'
    assert t.read_training_status(tmp_path)['run']==str(tmp_path.resolve())

def test_scalar_snapshot_and_partial_rows(tmp_path):
    p=tmp_path/'runs'/'only'; p.mkdir(parents=True)
    (p/'metrics.jsonl').write_text('{"mode":"train","update":1,"coverage":0.2,"reward":4}\n{"mode":"eval","update":2,"coverage":0.4,"entropy":"NaN"}\n{"mode":"train","update":3,"reward":"Infinity"}\n{"mode":',encoding='utf-8')
    s=t.read_training_status(tmp_path)
    assert s['latest']['train']=={'update':3.0}
    assert s['latest']['eval']=={'update':2.0,'coverage':0.4}
    assert 'entropy' not in s['latest']['eval']

def test_watch_stops_in_prepared_lost_unknown(tmp_path,monkeypatch,capsys):
    import IPython.display
    rendered=_capture_notebook_display(monkeypatch)
    monkeypatch.setattr(t.time,'sleep',lambda *a:pytest.fail('must not wait'))
    assert t.watch_training(tmp_path)['state']=='PREPARED'
    assert str(tmp_path.resolve()) in ''.join(rendered)
    t._write_json(tmp_path/'job_state.json',{'state':'RUNNING','pid':123,'process_create_time':5})
    monkeypatch.setattr(t,'_process_identity',lambda pid:6)
    assert t.watch_training(tmp_path)['state']=='LOST'
    monkeypatch.setattr(t,'_process_identity',lambda pid:None)
    assert t.watch_training(tmp_path)['state']=='UNKNOWN'

def test_protected_output_path_resolved_before_preflight(tmp_path,monkeypatch):
    root=tmp_path/'project'; protected=root/'environment'; protected.mkdir(parents=True)
    monkeypatch.setattr(t,'ROOT',root)
    monkeypatch.setattr(t,'research_preflight',lambda *a:pytest.fail('protected path must fail first'))
    with pytest.raises(ValueError,match='environment'):
        t.prepare_training({}, {}, protected/'future'/'nested',{},enabled=True)
    link=tmp_path/'linked'
    try: link.symlink_to(protected,target_is_directory=True)
    except OSError:
        import os, subprocess
        if os.name != 'nt': raise
        result=subprocess.run(['cmd','/c','mklink','/J',str(link),str(protected)],capture_output=True)
        if result.returncode: pytest.skip('symlink and junction creation unavailable')
    with pytest.raises(ValueError,match='environment'):
        t.prepare_training({}, {}, link/'nested',{},enabled=True)


def test_missing_worker_and_final_watch_output(tmp_path,monkeypatch,capsys):
    import IPython.display
    rendered=_capture_notebook_display(monkeypatch)
    monkeypatch.setattr(t.time,'sleep',lambda *a:pytest.fail('must stop'))
    t._write_json(tmp_path/'job_state.json',{'state':'RUNNING','pid':123,'process_create_time':3.0})
    monkeypatch.setattr(t,'_process_identity',lambda pid:'missing')
    status=t.watch_training(tmp_path)
    assert status['state']=='LOST' and 'child status is unknown' in status['observation']
    (tmp_path/'training.log').write_text('last flushed log line',encoding='utf-8')
    p=tmp_path/'runs'/'only'; p.mkdir(parents=True)
    (p/'metrics.jsonl').write_text('{"mode":"train","update":1,"coverage":0.2}\n',encoding='utf-8')
    t._write_json(tmp_path/'job_state.json',{'state':'FAILED','exit_code':7})
    assert t.watch_training(tmp_path)['exit_code']==7
    out=''.join(rendered)
    assert str(tmp_path.resolve()) in out and 'last flushed log line' in out and 'exit_code: 7' in out
    assert 'latest train:' in out and 'coverage' in out and 'latest eval: no data' in out


@pytest.mark.parametrize('value',[float('nan'),float('inf'),True,0,-1])
def test_poll_interval_must_be_positive_finite_number(tmp_path,value):
    with pytest.raises(ValueError): t.watch_training(tmp_path,poll_seconds=value)


def test_worker_records_child_heartbeat_and_native_exit(tmp_path, monkeypatch):
    monkeypatch.setattr(t, '_verify', lambda p: None)
    monkeypatch.setattr(t, '_process_identity', lambda pid: float(pid))
    snapshots = []
    class Child:
        pid = 4321
        def wait(self, timeout=None):
            snapshots.append(json.loads((tmp_path/'job_state.json').read_text()))
            if len(snapshots) == 1:
                raise t.subprocess.TimeoutExpired('trainer', timeout)
            return 0xC0000005
    monkeypatch.setattr(t.subprocess, 'Popen', lambda *a, **kw: Child())
    assert t._worker(tmp_path) == 0xC0000005
    assert all(s['trainer']['pid'] == 4321 and s['heartbeat_at'] for s in snapshots)
    result = json.loads((tmp_path/'job_state.json').read_text())
    assert result['exit_code_hex'] == '0xC0000005'
    assert result['exit_code_signed'] == -1073741819 and result['finished_at']


def test_nested_training_log_is_visible(tmp_path):
    nested = tmp_path/'logs'/'session'; nested.mkdir(parents=True)
    (tmp_path/'training.log').write_text('', encoding='utf-8')
    (nested/'train.log').write_text('actual trainer output', encoding='utf-8')
    s = t.read_training_status(tmp_path)
    assert 'actual trainer output' in s['trainer_log_tail']
    assert s['log_tail'] == 'actual trainer output'
    assert s['trainer_log_path'] == str(nested/'train.log')


def test_spawn_failure_has_timestamp_and_exception_type(tmp_path, monkeypatch):
    monkeypatch.setattr(t, '_verify', lambda p: None)
    def fail(*args, **kwargs): raise OSError('refused')
    monkeypatch.setattr(t.subprocess, 'Popen', fail)
    with pytest.raises(OSError): t.launch_training(tmp_path, enabled=True)
    state = json.loads((tmp_path/'job_state.json').read_text())
    assert state['finished_at'] and state['error_type'] == 'OSError'
    assert 'breakaway' in state['action'].lower()


def test_detached_benign_process_survives_launcher_exit(tmp_path):
    import subprocess, sys, time
    marker = tmp_path/'finished.txt'
    child_code = "import pathlib,sys,time; time.sleep(1); pathlib.Path(sys.argv[1]).write_text('finished')"
    parent_code = ("import subprocess,sys; from sim2d.iotj_training import _hidden_flags; "
                   "subprocess.Popen([sys.executable,'-B','-c',sys.argv[1],sys.argv[2]], "
                   "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL, "
                   "creationflags=_hidden_flags(child=False),start_new_session=sys.platform!='win32')")
    parent = subprocess.run([sys.executable, '-B', '-c', parent_code, child_code, str(marker)],
                            cwd=str(t.ROOT), capture_output=True, text=True, timeout=15)
    assert parent.returncode == 0, parent.stderr
    deadline = time.monotonic()+10
    while not marker.exists() and time.monotonic() < deadline: time.sleep(.1)
    assert marker.read_text() == 'finished'


def test_handle_write_failure_does_not_mark_live_worker_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(t, '_verify', lambda p: None)
    monkeypatch.setattr(t.subprocess, 'Popen', lambda *a, **k: type('P', (), {'pid': 42})())
    actual_write = t._write_json
    def fail_handle(path, value):
        if path.name == 'training_handle.json': raise OSError('disk failure')
        actual_write(path, value)
    monkeypatch.setattr(t, '_write_json', fail_handle)
    with pytest.raises(OSError): t.launch_training(tmp_path, enabled=True)
    assert not (tmp_path/'job_state.json').exists()


def test_worker_postspawn_error_does_not_claim_trainer_failed(tmp_path, monkeypatch):
    monkeypatch.setattr(t, '_verify', lambda p: None)
    monkeypatch.setattr(t, '_process_identity', lambda pid: float(pid))
    monkeypatch.setattr(t.subprocess, 'Popen', lambda *a, **k: type('P', (), {'pid': 42})())
    write = t._write_json
    calls = []
    def flaky(path, value):
        calls.append(1)
        if len(calls) == 2: raise OSError('heartbeat write failed')
        write(path, value)
    monkeypatch.setattr(t, '_write_json', flaky)
    assert t._worker(tmp_path) == 1
    state = t.read_training_status(tmp_path)
    assert state['state'] == 'UNKNOWN' and state['trainer_liveness'] == 'LIVE'
    assert state['trainer']['pid'] == 42 and 'heartbeat write failed' in state['error']


def test_dead_wrapper_with_live_trainer_reports_both(tmp_path, monkeypatch):
    t._write_json(tmp_path/'job_state.json', {'state':'RUNNING', 'pid':1, 'process_create_time':1.,
                                            'trainer':{'pid':2, 'process_create_time':2.}})
    monkeypatch.setattr(t, '_process_identity', lambda pid: 'missing' if pid == 1 else 2.)
    state = t.read_training_status(tmp_path)
    assert state['state'] == 'LOST' and state['trainer_liveness'] == 'LIVE'
    assert 'trainer' in state['observation'].lower()
