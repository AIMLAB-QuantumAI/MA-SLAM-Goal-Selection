"""Bounded mockup wiring checks; no simulator or CUDA execution."""
import json
from types import SimpleNamespace
import pytest
from scripts import mockup_playback as m

def test_disabled_does_not_read_or_initialize():
    assert m.execute_mockup(None,producer_run=None,enabled=False) is None

@pytest.mark.parametrize('family,expected',[('logistics',10007),('office',10008),('factory',10009)])
def test_validation_map_selection_matches_original_order(family,expected):
    records=[{'family':'office'},{'family':'factory'},{'family':'logistics'}]
    assert m.seed_for_family(records,family,10007)==expected
    assert records[expected%3]['family']==family

def test_seed_rejects_ambiguous_family():
    with pytest.raises(ValueError): m.seed_for_family([{'family':'office'}]*2,'office',10007)
    with pytest.raises(ValueError): m.seed_for_family([{'family':'office'}],'unknown',10007)

def test_model_allocation_failure_falls_back_before_actions(monkeypatch):
    events=[]
    class Model:
        def to(self,device):
            events.append(str(device))
            if str(device)=='cuda': raise RuntimeError('out of memory')
            return self
        def load_state_dict(self,state,strict): pass
        def eval(self): return self
    fake_torch=SimpleNamespace(device=lambda name:name)
    monkeypatch.setitem(__import__('sys').modules,'torch',fake_torch)
    monkeypatch.setitem(__import__('sys').modules,'train',SimpleNamespace(build_model=lambda *args:Model()))
    monkeypatch.setattr(m,'_resolve_device',lambda requested:(True,'Mock GPU',None))
    backend=m.GPUFirstBackend()
    backend.model(object(),object(),{'model_state_dict':{}})
    assert events==['cuda','cpu']
    assert backend.device_info['selected_device']=='CPU'
    assert 'out of memory' in backend.device_info['fallback_reason']

def test_mockup_passes_exact_selected_checkpoint_and_preserves_seed(tmp_path,monkeypatch):
    run=tmp_path/'producer'; run.mkdir()
    (run/'map_manifest.json').write_text(json.dumps({'validation':[{'family':'office'}]}))
    out=tmp_path/'result'; out.mkdir()
    seen=[]
    def execute(root,**kwargs):
        seen.append(kwargs)
        kwargs['backend'].device_info={'selected_device':'CPU','fallback_reason':'fixture'}
        return out
    monkeypatch.setattr(m.post,'execute',execute)
    assert m.execute_mockup(tmp_path,producer_run=run,enabled=True,kind='last',family='office',seed_base=10008,max_steps=12)==out
    assert seen[0]['kind']=='last' and seen[0]['seeds']==[10008] and seen[0]['max_steps']==12
    assert seen[0]['mode']=='playback' and seen[0]['policy']=='trained'
    assert json.loads((out/'runtime_device.json').read_text())['selected_device']=='CPU'
