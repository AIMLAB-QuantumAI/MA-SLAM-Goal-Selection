import hashlib
import importlib
import json
from pathlib import Path

import numpy as np
import pytest


def module():
    return importlib.import_module('scripts.posttraining_scenes')


def trace():
    return {'positions_xy': [[[1,1],[5,5]], [[2,2],[4,3]], [[3,2],[4,2]]],
            'goals_xy': [[[4,4],[4,4]], [[3,2],[5,2]]],
            'coverage': [0.1,0.2,0.3], 'information': [{},{},{}],
            'step_collisions': [0,1], 'step_invalid_goals': [0,0]}


def test_closest_and_shared_goal_are_decision_boundary_proposals():
    result = module().analyze_trace(trace())
    assert result['closest_approach'] == {'status':'available','decision':2,'pair':[0,1],'chebyshev_distance':1}
    assert result['shared_proposed_goals']['events'] == [{'decision':0,'goal_xy':[4,4],'pair':[0,1]}]
    assert result['relay_context']['status'] == 'not_applicable'
    assert result['step_collisions']['values'] == [0,1]


def test_missing_goals_and_single_agent_and_relay_none():
    result = module().analyze_trace({'positions_xy': [[[1,2]]]}, relay_policy='none')
    assert result['closest_approach']['status'] == 'no_event'
    assert result['shared_proposed_goals']['status'] == 'unavailable'
    assert result['step_collisions']['status'] == 'unavailable'
    assert result['relay_context']['status'] == 'not_applicable'


def test_ties_and_multiple_duplicate_pairs():
    d = {'positions_xy': [[[0,0],[0,1],[1,0]], [[0,0],[0,1],[1,0]]],
         'goals_xy': [[[3,4],[3,4],[3,4]]]}
    r = module().analyze_trace(d, relay_policy='relay')
    assert r['closest_approach']['decision'] == 0
    assert r['closest_approach']['pair'] == [0,1]
    assert [e['pair'] for e in r['shared_proposed_goals']['events']] == [[0,1],[0,2],[1,2]]
    assert r['relay_context']['status'] == 'context_only'


@pytest.mark.parametrize('field,value', [
    ('positions_xy', [[[0,float('nan')],[1,1]]]),
    ('goals_xy', [[[0,0],[float('inf'),0]], [[0,0],[1,1]]]),
    ('goals_xy', [[[0,0]]]), ('coverage',[0.,float('nan'),1.]),
    ('step_collisions',[0]), ('information',[{},{}]),
    ('step_invalid_goals',[0,float('inf')]),
])
def test_invalid_shape_or_nonfinite_rejected(field,value):
    d=trace(); d[field]=value
    with pytest.raises(ValueError): module().analyze_trace(d)


def test_empty_positions_are_graceful():
    assert module().analyze_trace({'positions_xy': []})['closest_approach']['status'] == 'no_event'


def setup_playback(tmp_path, d):
    root=tmp_path/'results'/'active_exploration'/'posttraining'; p=root/'test-id'; p.mkdir(parents=True)
    (p/'playback.json').write_text(json.dumps(d),encoding='utf-8')
    (p/'identity.json').write_text(json.dumps({'checkpoint_sha256':'abc','status':'COMPLETE'}),encoding='utf-8')
    np.save(p/'final_occupancy.npy', np.zeros((12,12),dtype=np.int8),allow_pickle=False)
    return root,p


def test_renders_unique_cards_and_records_hash(tmp_path):
    root,p=setup_playback(tmp_path,trace())
    old=(p/'playback.json').read_bytes()
    a=module().render_scene_cards(p,result_root=root)
    b=module().render_scene_cards(p,result_root=root)
    assert a != b and a.parent == b.parent == p
    doc=json.loads((a/'summary.json').read_text(encoding='utf-8'))
    assert doc['playback_sha256'] == hashlib.sha256(old).hexdigest()
    assert doc['identity']['checkpoint_sha256'] == 'abc'
    assert (a/'closest_approach.png').is_file() and (a/'shared_goal.png').is_file()
    assert (p/'playback.json').read_bytes() == old


def test_missing_old_fields_or_occupancy_do_not_fabricate_images(tmp_path):
    root,p=setup_playback(tmp_path,{'positions_xy': [[[0,0]]]})
    (p/'final_occupancy.npy').unlink()
    out=module().render_scene_cards(p,result_root=root)
    d=json.loads((out/'summary.json').read_text(encoding='utf-8'))
    assert d['map']['status']=='unavailable'
    assert d['diagnostics']['shared_proposed_goals']['status']=='unavailable'
    assert list(out.glob('*.png')) == []


def test_output_guard_rejects_outside_and_protected_paths(tmp_path):
    root,p=setup_playback(tmp_path,trace())
    with pytest.raises(ValueError): module().render_scene_cards(tmp_path,result_root=root)
    evil=tmp_path/'runs'/'results'/'active_exploration'/'posttraining'; child=evil/'x'; child.mkdir(parents=True)
    with pytest.raises(ValueError): module().render_scene_cards(child,result_root=evil)
    with pytest.raises(ValueError): module().render_scene_cards(p,result_root=tmp_path)



def test_numpy_trace_supported_and_no_input_mutation():
    d=trace()
    d['positions_xy']=np.array(d['positions_xy'])
    d['goals_xy']=np.array(d['goals_xy'])
    before=d['positions_xy'].copy()
    result=module().analyze_trace(d)
    assert result['closest_approach']['decision']==2
    np.testing.assert_array_equal(d['positions_xy'],before)


def test_rejects_result_inside_declared_map_input(tmp_path):
    root,p=setup_playback(tmp_path,trace())
    identity={'checkpoint_sha256':'abc','evaluation_config':{'map_root':str(tmp_path)}}
    (p/'identity.json').write_text(json.dumps(identity),encoding='utf-8')
    with pytest.raises(ValueError,match='map'):
        module().render_scene_cards(p,result_root=root)
    assert not list(p.glob('scenes_*'))


def test_guard_against_source_map_directory(tmp_path):
    root,p=setup_playback(tmp_path,trace())
    d=trace(); d['source_map']={'path':str(tmp_path/'mapfile.npy')}
    (p/'playback.json').write_text(json.dumps(d),encoding='utf-8')
    with pytest.raises(ValueError,match='map'):
        module().render_scene_cards(p,result_root=root)
    assert not list(p.glob('scenes_*'))


def test_relay_is_derived_from_identity_and_conflicts_fail(tmp_path):
    root,p=setup_playback(tmp_path,trace())
    identity={'evaluation_config':{'relay_policy':'greedy_cds'}}
    (p/'identity.json').write_text(json.dumps(identity),encoding='utf-8')
    out=module().render_scene_cards(p,result_root=root)
    summary=json.loads((out/'summary.json').read_text(encoding='utf-8'))
    assert summary['diagnostics']['relay_context'] == {'status':'context_only','relay_policy':'greedy_cds'}
    with pytest.raises(ValueError,match='relay'):
        module().render_scene_cards(p,result_root=root,relay_policy='none')


def test_missing_recorded_relay_is_unavailable(tmp_path):
    root,p=setup_playback(tmp_path,{'positions_xy': [[[0,0]]]})
    out=module().render_scene_cards(p,result_root=root)
    context=json.loads((out/'summary.json').read_text(encoding='utf-8'))['diagnostics']['relay_context']
    assert context['status']=='unavailable'
