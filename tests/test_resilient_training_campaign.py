from pathlib import Path
import json
from types import SimpleNamespace
import pytest
from scripts import resilient_training_campaign as c

def test_winerror5_is_retried(tmp_path):
    seen=[]
    def replace(src,dst):
        seen.append(1)
        if len(seen)<3:
            exc=PermissionError('busy'); exc.winerror=5; raise exc
        Path(src).replace(dst)
    c.write_state(tmp_path/'state.json',{'state':'RUNNING'},replace=replace,sleep=lambda n:None)
    assert len(seen)==3 and json.loads((tmp_path/'state.json').read_text())['state']=='RUNNING'

def test_disabled_never_accesses_paths():
    assert c.create_campaign(None,enabled=False) is None
    assert c.launch_campaign(None,enabled=False) is None

def test_heartbeat_cache_failure_does_not_lose_wait_result(tmp_path,monkeypatch):
    cfg=SimpleNamespace(seed=13,cuda=True)
    (tmp_path/'training_config.json').write_text('{}')
    monkeypatch.setattr(c.g,'verify_training',lambda p:cfg)
    monkeypatch.setattr(c,'_publish',lambda *args:False)
    monkeypatch.setattr(c.old,'_process_identity',lambda pid:1.)
    class Child:
        pid=2
        def wait(self,timeout): return 0
    monkeypatch.setattr(c.subprocess,'Popen',lambda *a,**kw:Child())
    assert c.supervise(tmp_path)==0
    receipt=json.loads((tmp_path/'trainer_exit.json').read_text())
    assert receipt['exit_code']==0 and receipt['seed']==13
    with pytest.raises((ValueError,FileExistsError)): c.supervise(tmp_path)

def test_queue_waits_for_owned_process_and_stops_failure(tmp_path,monkeypatch):
    (tmp_path/'campaign.json').write_text('{}')
    manifest={'runs':[{'seed':13,'run':'first'},{'seed':29,'run':'second'}]}
    monkeypatch.setattr(c,'validate_campaign',lambda p:manifest)
    calls=[]
    class Child:
        pid=3
        def wait(self,timeout): return 7
    monkeypatch.setattr(c.subprocess,'Popen',lambda cmd,**kw:calls.append(cmd) or Child())
    monkeypatch.setattr(c.old,'_process_identity',lambda pid:1.)
    assert c.worker(tmp_path)==7 and len(calls)==1
    assert json.loads((tmp_path/'campaign_exit.json').read_text())['exit_code']==7

def test_successful_owned_waits_advance_both_seeds(tmp_path,monkeypatch):
    runs=[]
    for seed in (13,29):
        p=tmp_path/str(seed); p.mkdir(); (p/'trainer_exit.json').write_text('{"exit_code":0}')
        runs.append({'seed':seed,'run':str(p)})
    monkeypatch.setattr(c,'validate_campaign',lambda p:{'runs':runs})
    calls=[]
    class Child:
        pid=4
        def wait(self,timeout): return 0
    monkeypatch.setattr(c.subprocess,'Popen',lambda cmd,**kw:calls.append(cmd) or Child())
    monkeypatch.setattr(c.old,'_process_identity',lambda pid:1.)
    assert c.worker(tmp_path)==0
    assert [Path(cmd[-1]).name for cmd in calls]==['13','29']
    assert json.loads((tmp_path/'campaign_exit.json').read_text())['completed_seeds']==[13,29]
