"""Contracts of the gen2 test-map suite (assets/map/scale_suite_v2_20261118) and its generators.

Reads the committed bundle and, for determinism, rebuilds a tiny copy in a temp folder. No episode is run on any
held-out map; the environment smoke only resets one train and one validation map.
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim2d.external_maps import _geometry_hash, sha256  # noqa: E402
from sim2d.maps import connected_components  # noqa: E402
from sim2d_gen2 import map_families, map_suite  # noqa: E402

BUNDLE = ROOT / 'assets' / 'map' / 'scale_suite_v2_20261118'
V1 = ROOT / 'assets' / 'map' / 'scale_suite_v1_20261023'

_spec = importlib.util.spec_from_file_location('make_map_suite', ROOT / 'scripts' / 'gen2' / 'make_map_suite.py')
make_map_suite = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_map_suite)


@pytest.fixture(scope='module')
def suite():
    return map_suite.load_suite_catalog(BUNDLE)


@pytest.fixture(scope='module')
def stats():
    return json.loads((BUNDLE / 'suite_stats.json').read_text(encoding='utf-8'))


def _grid(suite, map_id):
    with np.load(suite.root / suite.records[map_id]['prepared_file'], allow_pickle=False) as z:
        return z['gt_map'].copy()


def _sample(ids, n=6):
    step = max(1, len(ids) // n)
    return list(ids[::step])[:n]


# ------------------------------------------------------------------------------------------ counts and ranges
def test_set_and_family_counts(suite):
    assert {k: len(v) for k, v in suite.sets.items()} == {
        'train_v2': 300, 'val_v2': 30, 'test_id': 100, 'test_family': 60, 'test_external': len(suite.sets['test_external'])}
    assert len(suite.sets['test_external']) >= 30
    for family in ('office', 'factory', 'logistics'):
        assert len(suite.ids('train_v2', family)) == 100
        assert len(suite.ids('val_v2', family)) == 10
    assert sorted(len(suite.ids('test_id', f)) for f in ('office', 'factory', 'logistics')) == [33, 33, 34]
    assert len(suite.ids('test_family', 'corridor_office')) == 30
    assert len(suite.ids('test_family', 'rack_warehouse')) == 30


def test_single_component_shape_and_free_ratio(suite):
    low, high = map_families.FREE_RATIO_RANGE
    for set_name in ('train_v2', 'val_v2', 'test_id', 'test_family'):
        for map_id in suite.sets[set_name]:
            gt = _grid(suite, map_id)
            assert gt.shape == (160, 240) and gt.dtype == np.int8 and set(np.unique(gt)) <= {-1, 0}
            assert (gt[0] == -1).all() and (gt[-1] == -1).all() and (gt[:, 0] == -1).all() and (gt[:, -1] == -1).all()
            _, count = connected_components(gt)
            assert count == 1, map_id
            ratio = (gt == 0).mean()
            assert low <= ratio <= high, (map_id, ratio)
            assert int((gt == 0).sum()) == suite.records[map_id]['free_cells']


def test_external_maps_are_single_component_and_fit_profile(suite):
    for map_id in suite.sets['test_external']:
        gt = _grid(suite, map_id)
        assert gt.shape == (160, 240)
        _, count = connected_components(gt)
        assert count == 1, map_id
        assert (gt == 0).sum() >= make_map_suite.MIN_EXTERNAL_FREE_CELLS


# ------------------------------------------------------------------------------------------ disjointness
def test_building_groups_and_seeds_are_disjoint(suite):
    owners = {}
    for r in suite.records.values():
        owners.setdefault((r['dataset'], r['group']), set()).add(r['suite_set'])
    assert all(len(v) == 1 for v in owners.values())
    synthetic = [r for r in suite.records.values() if r.get('generator_seed') is not None]
    keys = [(r['family'], r['generator_seed']) for r in synthetic]
    assert len(keys) == len(set(keys))
    v1 = json.loads((V1 / 'catalog.json').read_text(encoding='utf-8'))['records']
    v1_seeds = {int(r['generator_seed']) for r in v1 if r.get('generator_seed') is not None}
    assert v1_seeds, 'v1 catalogue should list generator seeds'
    assert not v1_seeds & {r['generator_seed'] for r in synthetic}
    # v1 group names look like office:building11000; no v2 group may equal one
    assert not {r['group'] for r in v1} & {r['group'] for r in suite.records.values()}


def test_hashes_are_unique_and_match_the_files(suite):
    for field in ('id', 'prepared_sha256', 'content_sha256', 'geometry_hash'):
        values = [r[field] for r in suite.records.values()]
        assert len(values) == len(set(values)), field
    v1 = json.loads((V1 / 'catalog.json').read_text(encoding='utf-8'))['records']
    assert not {r['geometry_hash'] for r in v1 if r.get('geometry_hash')} & {r['geometry_hash'] for r in suite.records.values()}
    for map_id in _sample(list(suite.records), 12):
        r = suite.records[map_id]
        assert sha256(suite.root / r['prepared_file']) == r['prepared_sha256']
        gt = _grid(suite, map_id)
        assert _geometry_hash(gt) == r['geometry_hash']


def test_no_near_duplicates_between_sets(suite, stats):
    """Recompute the wall-overlap of one sampled pair of sets and compare with the stored full-pairs result."""
    train = [_grid(suite, i) for i in _sample(suite.sets['train_v2'], 10)]
    test = [_grid(suite, i) for i in _sample(suite.sets['test_id'], 10)]
    high, _ = make_map_suite.wall_iou(train, test)
    assert high <= stats['wall_iou']['train_v2 vs test_id']['max_wall_iou'] + 1e-6
    for pair, value in stats['wall_iou'].items():
        assert value['max_wall_iou'] < 0.5, pair   # regression guard, not a pre-registered criterion


# ------------------------------------------------------------------------------------------ determinism
def test_same_seed_gives_the_same_map(suite):
    for family in ('office', 'factory', 'logistics', 'corridor_office', 'rack_warehouse'):
        ids = [i for i in suite.records if suite.records[i].get('family') == family]
        for map_id in ids[:2] + ids[-1:]:
            seed = suite.records[map_id]['generator_seed']
            if family in make_map_suite.BSP_FAMILIES:
                from sim2d.industrial_maps import generate_industrial_map
                data = generate_industrial_map(family, 16, seed)
            else:
                data = map_families.generate_family_map(family, seed)
            stored = _grid(suite, map_id)
            assert np.array_equal(stored, data['gt_map']), map_id
            assert np.array_equal(data['gt_map'], (generate := map_families.generate_family_map(family, seed))['gt_map']) \
                if family not in make_map_suite.BSP_FAMILIES else True
            assert not (stored != data['gt_map']).any()


def test_rebuilt_tiny_bundle_is_byte_identical_for_shared_ids(tmp_path):
    counts = {'train_v2': {'office': 1, 'factory': 1, 'logistics': 1}, 'val_v2': {'office': 1, 'factory': 1, 'logistics': 1},
              'test_id': {'office': 1, 'factory': 1, 'logistics': 1},
              'test_family': {'corridor_office': 1, 'rack_warehouse': 1}, 'test_external': 1}
    out = tmp_path / 'tiny'
    result = make_map_suite.build_suite(out, counts=counts)
    assert len(result['records']) == 11
    stored = {r['id']: r for r in json.loads((BUNDLE / 'catalog.json').read_text(encoding='utf-8'))['records']}
    shared = [r for r in result['records'] if r['id'] in stored]
    assert len(shared) == len(result['records'])  # first seed of each family/set is the same one
    for r in shared:
        assert r['prepared_sha256'] == stored[r['id']]['prepared_sha256']
        assert r['content_sha256'] == stored[r['id']]['content_sha256']
    with pytest.raises(FileExistsError):
        make_map_suite.build_suite(out, counts=counts)
    # the tiny bundle is a valid bundle for the thin loader as well
    tiny = map_suite.load_suite_catalog(out)
    assert {k: len(v) for k, v in tiny.sets.items() if k != 'test_external'} == {
        'train_v2': 3, 'val_v2': 3, 'test_id': 3, 'test_family': 2}


# ------------------------------------------------------------------------------------------ new families
def _runs(line):
    """Lengths of consecutive free runs in a 1-D array of -1/0."""
    runs, n = [], 0
    for v in line:
        if v == 0:
            n += 1
        elif n:
            runs.append(n)
            n = 0
    if n:
        runs.append(n)
    return runs


def test_corridor_office_structure(suite):
    for map_id in suite.ids('test_family', 'corridor_office'):
        r = suite.records[map_id]
        gt = _grid(suite, map_id)
        assert 2 <= r['central_corridor_width'] <= 3
        assert all(2 <= w <= 3 for w in r['secondary_corridor_widths'])
        assert 2 <= r['cross_corridor_width'] <= 3 and 1 <= len(r['cross_corridor_x']) <= 2
        y0, y1 = r['central_corridor_rows']
        assert y1 - y0 == r['central_corridor_width']
        # the central corridor spans the whole width, and column 2 (no door, no cross corridor there) is a clean cross-section
        assert (gt[y0:y1, 1:-1] == 0).all()
        column_runs = [n for n in _runs(gt[:, 2])]
        assert r['central_corridor_width'] in column_runs
        corridor_runs = [n for n in column_runs if n <= 3]       # the longer runs are the four room bands
        assert sorted(corridor_runs) == sorted([r['central_corridor_width']] + list(r['secondary_corridor_widths']))
        assert len(column_runs) == 7 and min(corridor_runs) >= 2
        # long: the corridor is at least as long as the map is wide minus the border
        assert (gt[y0, :] == 0).sum() >= 238
        # every wall row that carries doors has door runs of exactly door_width (cross corridor columns excluded)
        depth = r['band_depths']
        cw = r['secondary_corridor_widths']
        wall_rows = []
        y = 1 + depth[0]
        wall_rows.append(y)               # R0t | C1t
        y += 1 + cw[0]
        wall_rows.append(y)               # C1t | R1t
        y += 1 + depth[1]
        wall_rows.append(y)               # R1t | C0
        y += 1 + r['central_corridor_width']
        wall_rows.append(y)               # C0 | R1b
        y += 1 + depth[2]
        wall_rows.append(y)               # R1b | C1b
        y += 1 + cw[1]
        wall_rows.append(y)               # C1b | R0b
        door_cells = 0
        for row in wall_rows:
            line = gt[row].copy()
            for x in r['cross_corridor_x']:
                line[x:x + r['cross_corridor_width']] = -1   # ignore the cross corridors, they are not doors
            runs = _runs(line)
            assert all(n == r['door_width'] for n in runs), (map_id, row, runs)
            door_cells += len(runs)
        assert door_cells == r['doors']
        # every door opens on free cells on both sides (door connectivity)
        for row in wall_rows:
            for x in np.nonzero(gt[row, 1:-1] == 0)[0] + 1:
                assert gt[row - 1, x] == 0 and gt[row + 1, x] == 0


def test_rack_warehouse_structure(suite):
    for map_id in suite.ids('test_family', 'rack_warehouse'):
        r = suite.records[map_id]
        gt = _grid(suite, map_id)
        rd, aw, ca, seg = r['rack_depth'], r['aisle_width'], r['cross_aisle_width'], r['rack_bay_length']
        assert 2 <= aw <= 4 and 2 <= ca <= 4 and 2 <= rd <= 3
        fx0, fx1 = r['rack_field_x']
        rows = r['rack_row_y']
        assert len(rows) == r['rack_rows'] >= 1
        # parallel and aligned: constant pitch, identical blocked-column pattern in every rack row
        assert all(b - a == rd + aw for a, b in zip(rows, rows[1:]))
        pattern = gt[rows[0], fx0:fx1]
        for y in rows:
            assert (gt[y:y + rd, fx0:fx1] == pattern[None, :]).all()
            assert (gt[y:y + rd, fx0:fx1] != 0).any()
        # aisle widths: inside a rack bay (first column of the field) every free run between racks is exactly aw
        column = gt[:, fx0]
        runs = _runs(column[1:-1])
        assert runs[0] == aw                            # top aisle against the outer wall
        assert all(n == aw for n in runs[:len(rows)])
        # cross aisles: columns that are free through all rack rows form runs of exactly ca cells
        open_cols = np.all(gt[rows[0]:rows[-1] + rd, fx0:fx1] == 0, axis=0).astype(int)
        gap_runs = _runs(np.where(open_cols == 1, 0, -1))
        assert len(gap_runs) == r['cross_aisles'] and all(n == ca for n in gap_runs)
        # the open work zone is a wide connected free area
        assert (gt[1:-1, fx1:-1] == 0).mean() > 0.8


# ------------------------------------------------------------------------------------------ loaders and environment
def test_thin_loader_reads_sets_and_protects_heldout(suite):
    train_id = suite.sets['train_v2'][0]
    assert map_suite.load_map(train_id, catalog=suite).gt_map.shape == (160, 240)
    with pytest.raises(ValueError):
        map_suite.load_map(suite.sets['test_id'][0], catalog=suite)
    ext = map_suite.load_map(suite.sets['test_external'][0], catalog=suite, allowed_sets=('test_external',))
    assert ext.metadata['suite_set'] == 'test_external' and ext.metadata['license_status']
    fam = map_suite.load_map(suite.sets['test_family'][0], catalog=suite, allowed_sets=('test_family',))
    assert fam.spawn_mask.any()


def test_external_records_carry_source_license_and_conversion(suite):
    for map_id in suite.sets['test_external']:
        r = suite.records[map_id]
        assert r['dataset'] in ('houseexpo', 'kth_mapex', 'movingai', 'ipa_floorplans')
        assert 'arena' not in map_id and 'explore_bench' not in map_id
        for field in ('source_id', 'source_prepared_sha256', 'license_status', 'conversion', 'conversion_rule'):
            assert r.get(field), (map_id, field)
        conv = r['conversion']
        assert isinstance(conv['resolution_declaration_holds'], bool)
        if r['source_resolution_m_per_cell'] is None:
            assert conv['resolution_declaration_holds'] is False
        else:
            assert conv['resolution_declaration_holds'] is True
            assert abs(conv['pooling_factor'] * r['source_resolution_m_per_cell'] - 0.4) < 1e-9
        assert conv['free_cells_dropped_to_wall'] <= 0.05 * r['free_cells'] + 1


def test_old_loader_reads_train_and_validation_and_rejects_test_external(tmp_path):
    from sim2d import map_sources_industrial as old
    index = old.load_catalog(BUNDLE, use_cache=False)
    assert len(old.train_map_ids(index, team_size=16)) == 300
    assert len(index.ids('validation')) == 30
    assert len(old.heldout_map_ids('test_id', team_size=16, catalog=index)) == 100
    assert len(old.heldout_map_ids('test_family', team_size=16, catalog=index)) == 60
    # the reason catalog_external.json is a separate file: the old loader refuses the split name test_external
    record = json.loads((BUNDLE / 'catalog_external.json').read_text(encoding='utf-8'))['records'][0]
    bad = tmp_path / 'catalog.json'
    bad.write_text(json.dumps(dict(records=[record], team_sizes=[16])), encoding='utf-8')
    with pytest.raises(ValueError, match='unknown split'):
        old.load_catalog(tmp_path, require_bundle_manifest=False, use_cache=False)


def test_smoke_env_reset_on_train_and_validation_maps():
    os.environ.setdefault('NUMBA_NUM_THREADS', '2')
    from env import MultiAgentExplorationEnv
    from sim2d import map_sources_industrial as old
    index = old.load_catalog(BUNDLE, use_cache=False)
    train_id = old.train_map_ids(index, team_size=16)[0]
    train_map = old.load_map_by_id(train_id, catalog=index, team_size=16, track='density_matched')
    val_id = index.ids('validation')[0]
    val_map = old.load_map_by_id(val_id, catalog=index, allowed_splits=('validation',), team_size=16, track='density_matched')
    for loaded in (train_map, val_map):
        env = MultiAgentExplorationEnv(num_agents=4, obs_mode='local', local_window=9, neighbor_obs='knn', aux_obs=True,
                                       map_source=loaded, max_episode_steps=5)
        obs, info = env.reset(seed=1)
        assert env.gt_map.shape == (160, 240)
        env.close()
    # the thin loader gives the same arrays under the v2 set names
    suite = map_suite.load_suite_catalog(BUNDLE)
    assert np.array_equal(map_suite.load_map(train_id, catalog=suite).gt_map, train_map.gt_map)
    assert np.array_equal(map_suite.load_map(val_id, catalog=suite, allowed_sets=('val_v2',)).gt_map, val_map.gt_map)


# ------------------------------------------------------------------------------------------ statistics report
def test_stats_and_readme_are_consistent(suite, stats):
    assert set(stats['per_set']) == set(map_suite.SETS)
    readme = (BUNDLE / 'README.md').read_text(encoding='utf-8')
    for name in map_suite.SETS:
        assert f'| {name} |' in readme
    assert '—' not in readme
    for map_id in _sample([m['id'] for m in stats['per_map']], 8):
        rec = next(m for m in stats['per_map'] if m['id'] == map_id)
        gt = _grid(suite, map_id)
        assert rec['min_passage_width'] == make_map_suite.min_passage_width(gt)
        assert abs(rec['free_ratio'] - (gt == 0).mean()) < 1e-12
        mean_path, _ = make_map_suite.path_length_stats(gt, suite.records[map_id].get('generator_seed')
                                                        or int(__import__('hashlib').sha256(map_id.encode()).hexdigest()[:6], 16))
        assert abs(mean_path - rec['mean_path_cells']) < 1e-9
    manifest = json.loads((BUNDLE / 'bundle_manifest.json').read_text(encoding='utf-8'))['files']
    for name in ('README.md', 'catalog.json', 'catalog_external.json', 'suite_stats.json'):
        assert sha256(BUNDLE / name) == manifest[name]
