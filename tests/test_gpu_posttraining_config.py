"""A startup-only device fallback must not weaken checkpoint config validation."""
from dataclasses import dataclass, replace
import json
import pytest
from scripts.task154_posttraining import RuntimeBackend
from scripts import gpu_first_training as gpu
from sim2d import iotj_training, external_training

@dataclass
class Config:
    cuda: bool = True
    seed: int = 7

def setup(monkeypatch, tmp_path, cuda=False):
    cfg = Config()
    monkeypatch.setattr(iotj_training, 'verify_training', lambda run: cfg)
    monkeypatch.setattr(external_training, 'validate_prepared_run', lambda run: cfg)
    (tmp_path/'device_policy.json').write_text('{}')
    (tmp_path/'device_selection.json').write_text(json.dumps({'effective_config': {'cuda': cuda}}))
    return cfg

def test_effective_config_requires_journal_validation(monkeypatch, tmp_path):
    cfg=setup(monkeypatch,tmp_path)
    seen=[]
    monkeypatch.setattr(gpu,'validate_effective_config',lambda run,effective: seen.append(effective))
    assert RuntimeBackend().verify(tmp_path)==replace(cfg,cuda=False)
    assert seen==[replace(cfg,cuda=False)]

def test_invalid_device_journal_blocks_posttraining(monkeypatch,tmp_path):
    setup(monkeypatch,tmp_path,cuda='False')
    with pytest.raises(ValueError,match='missing effective'):
        RuntimeBackend().verify(tmp_path)

def test_journal_verifier_failure_is_not_ignored(monkeypatch,tmp_path):
    setup(monkeypatch,tmp_path)
    def reject(*args): raise ValueError('seal invalid')
    monkeypatch.setattr(gpu,'validate_effective_config',reject)
    with pytest.raises(ValueError,match='seal invalid'):
        RuntimeBackend().verify(tmp_path)

def test_legacy_producer_keeps_original_config(monkeypatch,tmp_path):
    cfg=setup(monkeypatch,tmp_path)
    (tmp_path/'device_policy.json').unlink()
    assert RuntimeBackend().verify(tmp_path)==cfg

def test_device_prefix_survives_original_logging_setup(monkeypatch,tmp_path):
    import logging
    import train
    monkeypatch.chdir(tmp_path)
    cfg=train.PPOConfig(run_name='device_log_fixture')
    journal={'selected_device':'CPU','device_name':None,'fallback_reason':'CUDA unavailable',
             'requested_cuda':True,'observed_original_device':None}
    logger=logging.getLogger(train._RUN_LOGGER_PREFIX+cfg.run_name)
    filt=gpu._DeviceFilter(tmp_path,journal)
    logger.addFilter(filt)
    try:
        configured, directory=train.setup_logging(cfg.run_name,cfg)
        configured.info('device=%s','cpu')
        configured.info('Train | Upd %d/100',1)
        train.close_logger(configured)
        text=(tmp_path/directory/'train.log').read_text()
        assert text.count('[device=CPU')==2
        assert 'CUDA unavailable' in text and 'Train | Upd 1/100' in text
        assert journal['observed_original_device']=='cpu'
    finally:
        train.close_logger(logger)
        logger.removeFilter(filt)
