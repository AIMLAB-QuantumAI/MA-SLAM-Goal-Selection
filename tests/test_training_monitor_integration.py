"""Public notebook API must reach the persistent selected-run monitor."""
from sim2d import iotj_training, training_monitor


def test_public_watch_uses_live_status_reader_and_persistent_renderer(monkeypatch,tmp_path):
    calls=[]
    reader=lambda run:{'run':str(run),'state':'PREPARED'}
    monkeypatch.setattr(iotj_training,'read_training_status',reader)
    def renderer(run,poll_seconds,max_polls,*,read_status):
        calls.append((run,poll_seconds,max_polls,read_status))
        return read_status(run)
    monkeypatch.setattr(training_monitor,'watch_training',renderer)
    assert iotj_training.watch_training(tmp_path,poll_seconds=.2,max_polls=2)['state']=='PREPARED'
    assert calls==[(tmp_path,.2,2,reader)]


def test_wrapper_only_log_is_rendered_once():
    panel=training_monitor._status_text({'run':'fixture','state':'FAILED','log_tail':'unique wrapper error'})
    assert panel.count('unique wrapper error')==1
