import json,csv
from scripts import training_result_summary as r

def test_target_artifacts_are_not_normal_exit():
    assert r.evidence_status({'state':'UNKNOWN','exit_code':None},True)=='LOG_TARGET_REACHED_EXIT_UNVERIFIED'
    assert r.evidence_status({'state':'COMPLETE','exit_code':0},True)=='COMPLETE_CONFIRMED'
    assert r.evidence_status({'state':'PREPARED'},False)=='NOT_STARTED'

def test_map_means_and_missing_logs_are_distinct(tmp_path):
    run=tmp_path/'runs/active_exploration/iotj_training/fixture'; run.mkdir(parents=True)
    cfg={'seed':7,'cuda':True,'total_updates':10,'num_eval_episodes':3}
    (run/'training_config.json').write_text(json.dumps(cfg))
    (run/'external_run.json').write_text('{}')
    (run/'job_state.json').write_text('{"state":"UNKNOWN","exit_code":null}')
    (run/'map_manifest.json').write_text(json.dumps({'validation':[{'id':'a','family':'office'},{'id':'b','family':'factory'},{'id':'c','family':'logistics'}]}))
    d=run/'runs/trainer'; d.mkdir(parents=True)
    with (d/'metrics.csv').open('w',newline='') as f:
        w=csv.writer(f); w.writerow(['mode','update','coverage','reward','steps']); w.writerow(['train',10,.95,1,'']); w.writerow(['eval',10,.8,2,20])
    ends=[{'event':'end','role':'validation','map_id':name,'coverage':cov,'steps':20,'reward':2,'terminated':cov>=.95,'truncated':cov<.95} for name,cov in [('a',.6),('b',.85),('c',.95)]]
    (run/'map_episodes.jsonl').write_text('\n'.join(json.dumps(x) for x in ends))
    (run/'checkpoints').mkdir()
    for kind in ('best','last'): (run/'checkpoints'/f'{kind}_masked_ippo_frontier.pth').write_bytes(b'fixture')
    item=r.read_run(run)
    assert item['evidence_status']=='LOG_TARGET_REACHED_EXIT_UNVERIFIED'
    assert item['eval_rows'][0]['successes']==1 and item['map_means_verified']
    (run/'map_episodes.jsonl').write_text('')
    item=r.read_run(run)
    assert not item['map_means_verified'] and item['evidence_status']=='INCOMPLETE_OR_UNKNOWN'
