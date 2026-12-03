import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from scripts import training_campaign as c

def fixture(tmp_path,monkeypatch):
    monkeypatch.setattr(c,'ROOT',tmp_path)
    runs=[]
    for seed in (7,13,29):
        p=tmp_path/'runs/active_exploration/iotj_training'/str(seed); p.mkdir(parents=True)
        (p/'training_config.json').write_text(json.dumps({'seed':seed,'cuda':True}))
        runs.append(p)
    monkeypatch.setattr(c.g,'verify_training',lambda p:SimpleNamespace(seed=int(Path(p).name),cuda=True))
    return c.create_campaign(runs,enabled=True)

def test_disabled_no_access():
    assert c.create_campaign(None,enabled=False) is None
    assert c.launch_campaign(None,enabled=False) is None

def test_campaign_worker_runs_sequentially(tmp_path,monkeypatch):
    path=fixture(tmp_path,monkeypatch); launched=[]
    monkeypatch.setattr(c.g,'launch_training',lambda run,**kw:launched.append(str(run)) or {'pid':1})
    monkeypatch.setattr(c.g,'read_training_status',lambda run:{'state':'COMPLETE','exit_code':0})
    assert c._worker(path)==0
    assert [Path(p).name for p in launched]==['7','13','29']
    assert json.loads((path/'campaign_state.json').read_text())['state']=='COMPLETE'
    with pytest.raises(FileExistsError): c._worker(path)

def test_failure_stops_queue(tmp_path,monkeypatch):
    path=fixture(tmp_path,monkeypatch); launched=[]
    monkeypatch.setattr(c.g,'launch_training',lambda run,**kw:launched.append(run) or {})
    monkeypatch.setattr(c.g,'read_training_status',lambda run:{'state':'FAILED','exit_code':9})
    assert c._worker(path)==1 and len(launched)==1
    assert json.loads((path/'campaign_state.json').read_text())['state']=='FAILED'

def test_source_drift_blocks_launch(tmp_path,monkeypatch):
    path=fixture(tmp_path,monkeypatch)
    data=json.loads((path/'campaign.json').read_text()); data['script_sha256']='changed'
    (path/'campaign.json').write_text(json.dumps(data))
    with pytest.raises(ValueError): c.validate_campaign(path)

def test_monitor_does_not_finish_between_seeds(tmp_path,monkeypatch):
    path=fixture(tmp_path,monkeypatch)
    c.old._write_json(path/'campaign_state.json',{'state':'RUNNING','pid':1,'process_create_time':1,'current_index':0})
    monkeypatch.setattr(c.old,'_process_identity',lambda pid:1)
    monkeypatch.setattr(c.g,'read_training_status',lambda run:{'state':'COMPLETE','exit_code':0,'metrics':[]})
    assert c.monitor_status(path)['state']=='RUNNING'

def test_unknown_child_is_not_restarted_or_skipped(tmp_path,monkeypatch):
    path=fixture(tmp_path,monkeypatch); launched=[]
    monkeypatch.setattr(c.g,'launch_training',lambda run,**kw:launched.append(run) or {})
    monkeypatch.setattr(c.g,'read_training_status',lambda run:{'state':'UNKNOWN','trainer_liveness':'LIVE'})
    assert c._worker(path)==1 and len(launched)==1
    assert json.loads((path/'campaign_state.json').read_text())['state']=='UNKNOWN'

def test_launch_is_detached_and_duplicate_is_rejected(tmp_path,monkeypatch):
    path=fixture(tmp_path,monkeypatch); calls=[]
    def spawn(cmd,**kwargs):
        calls.append((cmd,kwargs)); return SimpleNamespace(pid=12345)
    monkeypatch.setattr(c.subprocess,'Popen',spawn)
    monkeypatch.setattr(c.old,'_process_identity',lambda pid:1.5)
    handle=c.launch_campaign(path,enabled=True)
    assert handle['pid']==12345 and '--worker' in calls[0][0]
    assert calls[0][1]['stdin']==c.subprocess.DEVNULL
    if c.os.name=='nt':
        assert calls[0][1]['creationflags'] & c.subprocess.CREATE_NO_WINDOW
        assert calls[0][1]['creationflags'] & 0x01000000
    with pytest.raises(FileExistsError): c.launch_campaign(path,enabled=True)
    assert len(calls)==1
