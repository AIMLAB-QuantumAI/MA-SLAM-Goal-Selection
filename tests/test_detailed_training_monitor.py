import datetime as dt
from scripts import detailed_training_monitor as m

def test_remaining_updates_and_phase():
    cfg={'total_updates':100,'eval_interval':10,'rollout_steps':128,'num_agents':16}
    status={'state':'RUNNING','metrics':[{'mode':'train','update':20,'coverage':.95,'reward':1},
        {'mode':'eval','update':10,'coverage':.8,'reward':2,'steps':1200}]}
    rows=[{'seed':13,'update':20,'total_updates':100,'state':'RUNNING'},
          {'seed':29,'update':None,'total_updates':100,'state':'PREPARED'}]
    p=m.summarize(status,cfg,rows)
    assert p['remaining_updates']==80 and p['campaign_remaining_updates']==180
    assert p['phase']=='검증 중' and p['next_validation']==20
    assert p['remaining_agent_decisions']==80*128*16

def test_training_phase_and_no_fabricated_eta():
    p=m.summarize({'state':'RUNNING','metrics':[{'mode':'train','update':3,'coverage':.2,'reward':1}]},
                  {'total_updates':100,'eval_interval':10},[])
    assert p['phase']=='학습 중' and p['eta_seconds'] is None

def test_eta_excludes_completed_validation_from_training_rate():
    text='\n'.join([
      '2026-11-04 10:00:00,000 [INFO] Train | Upd 5/100',
      '2026-11-04 10:05:00,000 [INFO] Train | Upd 10/100',
      '2026-11-04 10:07:00,000 [INFO] Eval | Upd 10',
      '2026-11-04 10:12:00,000 [INFO] Train | Upd 15/100'])
    timing=m.estimate_timing(text,100,15,10,10)
    assert timing['seconds_per_update']==60
    assert timing['eta_seconds']==85*60+9*120

def test_missing_metrics_are_not_reported_as_zero_success():
    p=m.summarize({'state':'RUNNING','metrics':[]},{'total_updates':100,'eval_interval':10},[])
    assert p['train']=={} and p['eval']=={} and p['successes'] is None

def test_transient_read_failure_does_not_end_observation(tmp_path,monkeypatch):
    (tmp_path/'campaign.json').write_text('{}')
    calls=[]
    expected={'status':{'metrics':[]},'seed':13,'log':'sample',
              'campaign':{'state':{'state':'RUNNING'}}}
    def read(path):
        calls.append(path)
        if len(calls)==1: raise PermissionError('temporary reader lock')
        return expected
    monkeypatch.setattr(m,'snapshot',read)
    monkeypatch.setattr(m,'render_summary',lambda s:'ready')
    import IPython.display as display
    monkeypatch.setattr(display,'display',lambda *a,**kw:None)
    monkeypatch.setattr(display,'update_display',lambda *a,**kw:None)
    assert m.watch_campaign(tmp_path,poll_seconds=.001,max_polls=2)==expected
    assert len(calls)==2
