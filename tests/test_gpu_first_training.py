from types import SimpleNamespace
import pytest
from scripts import gpu_first_training as g

@pytest.mark.parametrize('available,init_error,expected', [(True,None,True),(False,None,False),(True,RuntimeError('init'),False)])
def test_device_selection(available, init_error, expected):
    def init():
        if init_error: raise init_error
    cuda=SimpleNamespace(is_available=lambda: available, init=init, get_device_name=lambda: 'Mock GPU')
    selected, name, reason=g._resolve_device(True, SimpleNamespace(cuda=cuda))
    assert selected is expected
    assert bool(reason) is (not expected)

def test_explicit_cpu_and_disabled():
    assert g._resolve_device(False, None)[0] is False
    assert g.prepare_training(None,None,None,None,enabled=False) is None
    assert g.launch_training(None,enabled=False) is None

def test_availability_exception_and_default():
    def broken(): raise RuntimeError('probe failed')
    gpu, name, reason=g._resolve_device(True,SimpleNamespace(cuda=SimpleNamespace(is_available=broken)))
    assert not gpu and 'availability' in reason and 'probe failed' in reason
    assert g.research_training_options()['cuda'] is True


def test_filter_records_observed_device(tmp_path):
    import logging, json
    j={'selected_device':'CPU','device_name':None,'fallback_reason':'CUDA unavailable','requested_cuda':True,'observed_original_device':None}
    f=g._DeviceFilter(tmp_path,j)
    r=logging.LogRecord('test',20,'test',1,'device=%s',('cpu',),None)
    assert f.filter(r)
    assert '[device=CPU' in r.getMessage() and 'CUDA unavailable' in r.getMessage()
    assert json.loads((tmp_path/g.JOURNAL).read_text())['observed_original_device']=='cpu'
    r=logging.LogRecord('test',20,'test',1,'device=%s',('cuda',),None)
    with pytest.raises(RuntimeError): f.filter(r)


def test_seal_and_journal_drift(tmp_path, monkeypatch):
    import json
    from dataclasses import dataclass, asdict, replace
    @dataclass
    class Config:
        cuda: bool=True
        run_name: str='fixture'
    cfg=Config()
    (tmp_path/'training_config.json').write_text('{}')
    (tmp_path/'external_run.json').write_text('{}')
    monkeypatch.setattr(g.old,'prepare_training',lambda *a,**kw: tmp_path)
    monkeypatch.setattr(g.old,'verify_training',lambda run: cfg)
    run=g.prepare_training({'cuda':True},None,None,None,enabled=True)
    assert g.verify_training(run)==cfg
    effective=replace(cfg,cuda=False)
    j={'version':1,'device_name':None,'fallback_reason':'CUDA unavailable','requested_cuda':True,'prepared_config_sha256':g.sha256(run/'training_config.json'),
       'effective_config':asdict(effective),'effective_config_sha256':g._hash_object(asdict(effective)),
       'script_sha256':g.sha256(g.SCRIPT),'selected_device':'CPU','observed_original_device':'cpu'}
    g.old._write_json(run/g.JOURNAL,j)
    assert g.validate_effective_config(run,cfg)==effective
    j['effective_config']['run_name']='changed'
    g.old._write_json(run/g.JOURNAL,j)
    with pytest.raises(ValueError): g.validate_effective_config(run,cfg)
    (run/g.POLICY).write_text('{}')
    with pytest.raises(ValueError): g.verify_training(run)


def test_launch_claim_and_no_unsafe_fallback(tmp_path,monkeypatch):
    monkeypatch.setattr(g,'verify_training',lambda run: object())
    calls=[]
    def fail(*args,**kwargs):
        calls.append((args,kwargs)); raise OSError('breakaway denied')
    monkeypatch.setattr(g.subprocess,'Popen',fail)
    with pytest.raises(OSError): g.launch_training(tmp_path,enabled=True)
    assert len(calls)==1 and (tmp_path/'TRAINING_LAUNCH.lock').exists()
    assert 'FAILED' in (tmp_path/'job_state.json').read_text()
    with pytest.raises(FileExistsError): g.launch_training(tmp_path,enabled=True)
    assert len(calls)==1


def test_trainer_filter_cleanup_on_error(tmp_path,monkeypatch):
    import logging, sys
    from dataclasses import dataclass
    @dataclass
    class Config:
        cuda: bool=True
        run_name: str='mock_filter_cleanup'
    cfg=Config()
    (tmp_path/'training_config.json').write_text('{}')
    monkeypatch.setattr(g,'verify_training',lambda run: cfg)
    monkeypatch.setattr(g,'_resolve_device',lambda requested:(False,None,'mock unavailable'))
    import train
    import sim2d.research_environments as re
    monkeypatch.setattr(re,'validate_training_contract',lambda cfg: None)
    def training(effective):
        assert effective.cuda is False
        logging.getLogger(train._RUN_LOGGER_PREFIX+cfg.run_name).info('device=%s','cpu')
        raise RuntimeError('training failed')
    monkeypatch.setattr(train,'train',training)
    logger=logging.getLogger(train._RUN_LOGGER_PREFIX+cfg.run_name)
    before=list(logger.filters)
    level=logger.level
    logger.setLevel(logging.INFO)
    try:
        with pytest.raises(RuntimeError,match='training failed'): g._trainer(tmp_path)
    finally:
        logger.setLevel(level)
    import json
    journal=json.loads((tmp_path/g.JOURNAL).read_text())
    assert journal['requested_cuda'] is True and journal['effective_config']['cuda'] is False
    assert journal['fallback_reason']=='mock unavailable' and journal['observed_original_device']=='cpu'
    assert logger.filters==before
    assert (tmp_path/'TRAINING_STARTED.lock').exists()


def test_worker_forwards_exit_and_uses_new_trainer(tmp_path,monkeypatch):
    import json
    monkeypatch.setattr(g,'verify_training',lambda run: None)
    calls=[]
    class Child:
        pid=1234
        def wait(self,timeout): return 7
    monkeypatch.setattr(g.subprocess,'Popen',lambda command,**kw: calls.append((command,kw)) or Child())
    monkeypatch.setattr(g.old,'_process_identity',lambda pid: 1.0)
    assert g._worker(tmp_path)==7
    state=json.loads((tmp_path/'job_state.json').read_text())
    assert state['state']=='FAILED' and state['exit_code']==7 and state['exit_code_hex']=='0x00000007'
    assert '--trainer' in calls[0][0] and str(g.SCRIPT) in calls[0][0]
    assert state['trainer']['pid']==1234


def test_journal_status_reports_observed_only(tmp_path,monkeypatch):
    monkeypatch.setattr(g.old,'read_training_status',lambda run: {'trainer_log_tail':'','log_tail':''})
    g.old._write_json(tmp_path/g.JOURNAL,{'requested_cuda':True,'selected_device':'GPU','observed_original_device':None})
    assert g.read_training_status(tmp_path)['device']['observed'] is None
    g.old._write_json(tmp_path/g.JOURNAL,{'requested_cuda':True,'selected_device':'GPU','observed_original_device':'cuda'})
    assert g.read_training_status(tmp_path)['device']['observed']=='cuda'


def test_legacy_status_reads_startup_not_just_tail(tmp_path,monkeypatch):
    log=tmp_path/'train.log'
    log.write_text('settings\n'*100+'INFO device=cpu\n'+'update\n'*50)
    monkeypatch.setattr(g.old,'read_training_status',lambda run: {'trainer_log_path':str(log),'trainer_log_tail':'update','log_tail':''})
    assert g.read_training_status(tmp_path)['device']['observed']=='cpu'
