import copy
import json
from pathlib import Path
from types import SimpleNamespace
import pytest

import sim2d.iotj_workflow as w


def record(side, suffix):
    return dict(id=suffix, path=f'/maps/{suffix}', sha256=suffix, geometry_hash=suffix,
                dataset='synthetic_industrial', group=suffix, split=side, agents_profile=16)


def plan():
    return dict(train=[record('train','a')], validation=[record('validation','b')])


def test_signatures_compare_content_and_reject_heldout():
    a=plan(); b=copy.deepcopy(a)
    assert w.signature(a)==w.signature(b)
    b['train'][0]['geometry_hash']='other'
    assert w.signature(a)!=w.signature(b)
    b=copy.deepcopy(a); b['train'][0]['split']='test_family'
    with pytest.raises(ValueError): w.signature(b)


def test_smoke_is_cpu_transport_with_bounded_budget():
    options=w.smoke_options()
    assert options['num_agents']==16 and options['total_updates']==2 and options['cuda'] is False
    assert options['relay_policy']=='none' and json.loads(options['comm_json'])['enabled'] is True
    assert options['delivery_mode']=='transport' and json.loads(options['reward_json'])['frontier_utility_coef']==0
    w.validate_smoke(options)
    for key,value in [('total_updates',3),('cuda',True),('num_agents',64)]:
        changed=dict(options,**{key:value})
        with pytest.raises(ValueError): w.validate_smoke(changed)


def test_plan_mismatch_rejected_before_prepare(monkeypatch, tmp_path):
    monkeypatch.setattr(w,'make_plan',lambda *a,**k: {'signature':w.signature(plan())})
    changed=plan(); changed['train'][0]['sha256']='bad'
    monkeypatch.setattr(w,'preflight_scale',lambda *a,**k:(None,changed,None,None))
    monkeypatch.setattr(w,'prepare_scale_run',lambda *a,**k:pytest.fail('must not prepare'))
    with pytest.raises(ValueError): w.prepare(w.smoke_options(), {}, tmp_path, {'team_size':16}, enabled=True)
    assert not list(tmp_path.iterdir())


def test_disabled_gates_have_no_side_effects(monkeypatch, tmp_path):
    monkeypatch.setattr(w,'make_plan',lambda *a,**k:pytest.fail('read'))
    assert w.prepare({}, {}, tmp_path, {}, enabled=False) is None
    monkeypatch.setattr(w,'verify',lambda *a,**k:pytest.fail('verify'))
    monkeypatch.setattr(w,'start_detached',lambda *a,**k:pytest.fail('child'))
    assert w.launch(tmp_path, enabled=False) is None

@pytest.fixture
def bundle(tmp_path):
    import numpy as np
    root=tmp_path/'bundle'; root.mkdir()
    records=[]; files={}
    for i,(side,team) in enumerate([('train',16),('validation',16),('test_id',16),('train',4),('validation',4)]):
        shape=(24+i,30+i); gt=np.zeros(shape,dtype=np.int8); gt[[0,-1],:]=-1; gt[:,[0,-1]]=-1
        path=root/f'{i}.npz'
        np.savez_compressed(path,gt_map=gt,unknown_mask=np.zeros(shape,dtype=bool),evaluation_mask=gt==0)
        digest=w.sha256(path)
        records.append(dict(id=str(i),prepared_file=path.name,prepared_sha256=digest,split=side,
                            dataset='synthetic_industrial',group=f'g{i}',agents_profile=team,
                            resolution_m_per_cell=.4,resolution_status='declared'))
        files[path.name]=digest
    cat=root/'catalog.json'; cat.write_text(json.dumps(dict(records=records,bundle='fixture',team_sizes=[4,16])))
    files[cat.name]=w.sha256(cat)
    (root/'bundle_manifest.json').write_text(json.dumps(dict(files=files)))
    return root


def selected(bundle, team=16):
    return w.smoke_options(team), w.selected_options(bundle,team), dict(team_size=team,track='density_matched',profile=team)


def test_fixture_preflight_rejects_profile_track_and_heldout(bundle):
    options, maps, selection=selected(bundle)
    provenance, cfg, _, _=w.preflight(options,maps,selection)
    assert cfg.num_agents==16 and provenance['train_ids']==['0']
    for changed in (dict(selection,profile=4),dict(selection,track='fixed_world'),dict(selection,team_size=4)):
        with pytest.raises(ValueError): w.preflight(options,maps,changed)
    with pytest.raises(ValueError): w.preflight(options,dict(maps,train_ids=['2']),selection)
    with pytest.raises(ValueError): w.preflight(options,dict(maps,train_ids=['3']),selection)


def test_fixture_prepare_verify_tamper_and_launch_gate(bundle,tmp_path,monkeypatch):
    options,maps,selection=selected(bundle)
    run=w.prepare(options,maps,tmp_path/'runs',selection,enabled=True)
    assert w.verify(run).num_agents==16
    called=[]
    monkeypatch.setattr(w,'start_detached',lambda *a,**k:called.append(1))
    with pytest.raises(ValueError,match='4-agent'):
        w.launch(run,enabled=True,purpose='disposable_cpu_smoke')
    assert not called
    sidecar=run/w.SIDECAR; sidecar.write_text(sidecar.read_text(encoding='utf-8')+' ')
    with pytest.raises(ValueError,match='sidecar'): w.verify(run)
    with pytest.raises(ValueError,match='sidecar'): w.launch(run,enabled=True,purpose='disposable_cpu_smoke')
    assert not called


def test_fixture_source_and_bundle_drift(bundle,tmp_path,monkeypatch):
    options,maps,selection=selected(bundle)
    run=w.prepare(options,maps,tmp_path/'runs',selection,enabled=True)
    original=w.sha256
    monkeypatch.setattr(w,'sha256',lambda path: 'bad' if Path(path).resolve()==Path(w.__file__).resolve() else original(path))
    with pytest.raises(ValueError,match='helper'): w.verify(run)
    monkeypatch.setattr(w,'sha256',original)
    (bundle/'bundle_manifest.json').write_text('{}')
    with pytest.raises(ValueError): w.verify(run)


def test_launch_requires_purpose_before_any_access(monkeypatch,tmp_path):
    monkeypatch.setattr(w,'verify',lambda *a:pytest.fail('verify before purpose'))
    monkeypatch.setattr(w,'start_detached',lambda *a,**k:pytest.fail('child'))
    with pytest.raises(ValueError,match='purpose'): w.launch(tmp_path,enabled=True)


def test_launch_four_validates_before_child_and_collision(bundle,tmp_path,monkeypatch):
    options,maps,selection=selected(bundle,4)
    run=w.prepare(options,maps,tmp_path/'runs',selection,enabled=True)
    calls=[]
    monkeypatch.setattr(w,'start_detached',lambda cmd,**kw: calls.append((cmd,kw)) or {'pid':123})
    (run/'TRAINING_STARTED.lock').write_text('already')
    with pytest.raises(ValueError,match='already'): w.launch(run,enabled=True,purpose='disposable_cpu_smoke')
    assert not calls
    (run/'TRAINING_STARTED.lock').unlink()
    handle=w.launch(run,enabled=True,purpose='disposable_cpu_smoke')
    assert handle=={'pid':123} and len(calls)==1 and '--train' in calls[0][0]
    assert calls[0][1]['env']['CUDA_VISIBLE_DEVICES']==''
