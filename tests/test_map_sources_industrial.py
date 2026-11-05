"""Contracts of the industrial map source (sim2d/map_sources_industrial.py) against the real prepared bundle.

Bounded CPU only: a handful of decisions on the smaller synthetic industrial train maps, no optimizer and no
training loop. The whole module is skipped when the prepared bundle is not present (the map data is not part of the
git tree). The last section re-checks that the two paths this module must not disturb -- the built-in tile default
and the HouseExpo catalogue of ``sim2d.map_sources`` -- still behave exactly as before.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from env import MultiAgentExplorationEnv
from sim2d.external_maps import load_external_map
from sim2d.industrial_maps import TEAM_SIZES
from sim2d.map_sources_industrial import (BUNDLE_MANIFEST_FILENAME, CATALOG_FILENAME, DEFAULT_TRACK,
                                          FIXED_WORLD_PROFILE, HELD_OUT_SPLITS, TRACKS, TRAIN_SPLIT,
                                          TRAINING_DATASET, UNIT_CONTRACT, append_provenance_record,
                                          default_large_map_root, heldout_map_ids, load_catalog, load_map_by_id,
                                          load_random_train_map, map_provenance, profile_for_track,
                                          sample_train_map_id, train_map_ids, train_split_plan)

_ROOT = default_large_map_root()
pytestmark = pytest.mark.skipif(
    not (_ROOT / CATALOG_FILENAME).is_file() or not (_ROOT / BUNDLE_MANIFEST_FILENAME).is_file(),
    reason=f'prepared industrial map bundle not available under {_ROOT}')

# The three smallest profiles: different team size *and* different H x W, cheap enough for a CPU test.
SMALL_TEAM_SIZES = (4, 8, 16)


@pytest.fixture(scope='module')
def catalog():
    return load_catalog()


def _rollout(env, steps=3, seed=5, action_seed=1):
    """Reset and take ``steps`` decisions with valid random goals; returns the last info."""
    obs, info = env.reset(seed=seed)
    assert obs.shape == env.observation_space.shape
    rng = np.random.default_rng(action_seed)
    for _ in range(steps):
        mask = np.asarray(info['action_mask'])
        actions = np.array([int(np.flatnonzero(mask[i])[rng.integers(int(mask[i].sum()))])
                            for i in range(env.num_agents)], dtype=np.int64)
        obs, _reward, terminated, truncated, info = env.step(actions)
        assert obs.shape == env.observation_space.shape
        if terminated or truncated:
            break
    return info


# ---------------------------------------------------------------- catalogue, cross-checks and refusals
def test_catalog_cross_checks_every_source_the_bundle_provides(catalog):
    assert len(catalog.records) == 99 == sum(len(v) for v in catalog.splits.values())
    assert {s: len(ids) for s, ids in catalog.splits.items()} == {
        'train': 54, 'validation': 18, 'test_id': 18, 'test_family': 6, 'test_industrial_sim': 3}
    for split, ids in catalog.splits.items():
        for map_id in ids:
            assert catalog.split_of(map_id) == split
            assert catalog.prepared_path(map_id).is_file()
    # the bundle ships no split manifest: the second and third sources are the file ledger and the group rule
    assert catalog.splits_path is None and catalog.splits_sha256 is None
    assert catalog.bundle_manifest_path.name == BUNDLE_MANIFEST_FILENAME
    assert 'bundle_manifest.json file hashes' in catalog.split_source
    assert 'building-group split uniqueness' in catalog.split_source
    assert catalog.team_sizes == TEAM_SIZES
    assert {catalog.records[i]['dataset'] for i in catalog.splits[TRAIN_SPLIT]} == {TRAINING_DATASET}
    assert {catalog.records[i]['dataset'] for i in catalog.splits['test_industrial_sim']} == {'arena_rosnav_coarse4'}


def test_every_record_declares_the_bundle_resolution(catalog):
    """0.4 m/cell is metadata only -- see ``test_physical_constants_stay_in_cells`` for what the runtime uses."""
    assert {float(r['resolution_m_per_cell']) for r in catalog.records.values()} == {0.4}


def _mini_bundle(tmp_path, catalog, map_ids, *, splits=None, manifest_files=None):
    """A two-record stand-in bundle, so a disagreement can be injected without touching the real library."""
    records, files = [], {}
    for map_id in map_ids:
        record = dict(catalog.records[map_id])
        source = catalog.prepared_path(map_id)
        (tmp_path / 'prepared').mkdir(exist_ok=True)
        (tmp_path / 'prepared' / source.name).write_bytes(source.read_bytes())
        record['prepared_file'] = f'prepared/{source.name}'
        records.append(record)
        files[record['prepared_file']] = record['prepared_sha256']
    payload = {'records': records, 'bundle': 'mini', 'team_sizes': list(TEAM_SIZES)}
    catalog_file = tmp_path / CATALOG_FILENAME
    catalog_file.write_text(json.dumps(payload), encoding='utf-8')
    import hashlib
    files[CATALOG_FILENAME] = hashlib.sha256(catalog_file.read_bytes()).hexdigest()
    if manifest_files is not None:
        files.update(manifest_files)
    (tmp_path / BUNDLE_MANIFEST_FILENAME).write_text(json.dumps({'schema_version': 1, 'files': files}),
                                                     encoding='utf-8')
    if splits is not None:
        (tmp_path / 'splits.json').write_text(json.dumps(splits), encoding='utf-8')
    return tmp_path


def test_catalog_refuses_a_split_manifest_that_disagrees(tmp_path, catalog):
    train_id = train_map_ids(catalog, team_size=4)[0]
    validation_id = catalog.ids('validation', agents_profile=4)[0]
    root = _mini_bundle(tmp_path, catalog, (train_id, validation_id),
                        splits={TRAIN_SPLIT: [train_id, validation_id]})
    with pytest.raises(ValueError, match='split disagreement'):
        load_catalog(map_root=root, splits_path='splits.json', use_cache=False)
    # the agreeing manifest is accepted and becomes a recorded source
    (root / 'splits.json').write_text(json.dumps({TRAIN_SPLIT: [train_id], 'validation': [validation_id]}),
                                      encoding='utf-8')
    index = load_catalog(map_root=root, splits_path='splits.json', use_cache=False)
    assert index.splits[TRAIN_SPLIT] == (train_id,) and 'splits.json manifest' in index.split_source
    assert index.splits_sha256 is not None


def test_catalog_refuses_a_file_ledger_that_disagrees_with_the_catalogue(tmp_path, catalog):
    train_id = train_map_ids(catalog, team_size=4)[0]
    validation_id = catalog.ids('validation', agents_profile=4)[0]
    record = catalog.records[train_id]
    relative = f'prepared/{catalog.prepared_path(train_id).name}'
    root = _mini_bundle(tmp_path, catalog, (train_id, validation_id), manifest_files={relative: '0' * 64})
    with pytest.raises(ValueError, match='bundle manifest disagreement'):
        load_catalog(map_root=root, use_cache=False)
    assert record['prepared_sha256'] != '0' * 64
    # ... and a ledger that has no entry for a catalogued map at all
    (root / BUNDLE_MANIFEST_FILENAME).write_text(json.dumps({'files': {CATALOG_FILENAME: 'x'}}), encoding='utf-8')
    with pytest.raises(ValueError, match='bundle manifest disagreement|no entry for'):
        load_catalog(map_root=root, use_cache=False)


def test_catalog_refuses_a_building_group_that_spans_two_splits(tmp_path, catalog):
    import hashlib
    train_id = train_map_ids(catalog, team_size=4)[0]
    validation_id = catalog.ids('validation', agents_profile=4)[0]
    root = _mini_bundle(tmp_path, catalog, (train_id, validation_id))
    payload = json.loads((root / CATALOG_FILENAME).read_text(encoding='utf-8'))
    payload['records'][1]['group'] = payload['records'][0]['group']      # one building on both sides
    (root / CATALOG_FILENAME).write_text(json.dumps(payload), encoding='utf-8')
    manifest = json.loads((root / BUNDLE_MANIFEST_FILENAME).read_text(encoding='utf-8'))
    manifest['files'][CATALOG_FILENAME] = hashlib.sha256((root / CATALOG_FILENAME).read_bytes()).hexdigest()
    (root / BUNDLE_MANIFEST_FILENAME).write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError, match='spans several splits'):
        load_catalog(map_root=root, use_cache=False)


def test_catalog_detects_a_changed_prepared_file(tmp_path, catalog):
    train_id = train_map_ids(catalog, team_size=4)[0]
    validation_id = catalog.ids('validation', agents_profile=4)[0]
    root = _mini_bundle(tmp_path, catalog, (train_id, validation_id))
    index = load_catalog(map_root=root, use_cache=False)
    assert load_map_by_id(train_id, catalog=index).gt_map.shape == tuple(index.record(train_id)['shape_hw'])
    copy = index.prepared_path(train_id)
    with np.load(copy, allow_pickle=False) as data:
        gt = np.array(data['gt_map'])
    gt[gt == 0] = -1
    gt[0, 0] = 0
    np.savez_compressed(copy, gt_map=np.ascontiguousarray(gt, dtype=np.int8),
                        unknown_mask=np.zeros(gt.shape, bool), evaluation_mask=gt == 0)
    with pytest.raises(ValueError, match='SHA-256'):
        load_map_by_id(train_id, catalog=index)


# ---------------------------------------------------------------- (a) three train maps of different size/shape
@pytest.mark.parametrize('team_size', SMALL_TEAM_SIZES)
def test_train_maps_of_each_team_size_reset_and_step(catalog, team_size):
    map_id = train_map_ids(catalog, team_size=team_size)[0]
    loaded = load_map_by_id(map_id, catalog=catalog, spawn_clearance_cells=1, team_size=team_size,
                            track='density_matched')
    height, width = loaded.gt_map.shape
    env = MultiAgentExplorationEnv(num_agents=3, obs_mode='local', local_window=9, neighbor_obs='knn',
                                   aux_obs=True, map_source=loaded, max_episode_steps=30)
    assert (env.map_height, env.map_width) == (height, width)
    for buffer in (env.gt_map, env.global_map, env.evaluation_mask, env.dyn_occupied, env._discovery_scratch):
        assert buffer.shape == (height, width)
    assert env.visit_counts.shape == (3, height, width)
    assert env.observation_space.shape == (3, 5, 9, 9)        # local window: independent of the map size
    assert np.array_equal(env.gt_map, loaded.gt_map)          # the raster is loaded verbatim
    info = _rollout(env)
    assert 0.0 <= info['coverage'] <= 1.0
    assert info['free_space_total'] == int(loaded.evaluation_mask.sum())
    assert info['source_map']['id'] == map_id
    env.close()


def test_the_three_profiles_really_have_three_different_rasters(catalog):
    shapes = {}
    for team_size in SMALL_TEAM_SIZES:
        map_id = train_map_ids(catalog, team_size=team_size)[0]
        record = catalog.record(map_id)
        shapes[team_size] = tuple(int(v) for v in record['shape_hw'])
        assert f'n{team_size:03d}' in map_id
    assert len(set(shapes.values())) == 3
    assert shapes == {4: (100, 120), 8: (120, 160), 16: (160, 240)}
    assert all(shape != (30, 50) for shape in shapes.values())   # a shape the tile system cannot produce


@pytest.mark.parametrize('team_size', [n for n in TEAM_SIZES if n not in SMALL_TEAM_SIZES])
def test_every_remaining_profile_loads_at_its_catalogued_shape(catalog, team_size):
    """Shape contract for 32/64/128 without building an environment on the largest rasters."""
    map_id = train_map_ids(catalog, team_size=team_size)[0]
    loaded = load_map_by_id(map_id, catalog=catalog, team_size=team_size, track='density_matched')
    assert loaded.gt_map.shape == tuple(int(v) for v in catalog.record(map_id)['shape_hw'])
    assert loaded.unknown_mask.shape == loaded.evaluation_mask.shape == loaded.gt_map.shape
    assert loaded.evaluation_mask.any() and not np.any(loaded.evaluation_mask & (loaded.gt_map != 0))


# ---------------------------------------------------------------- (b) held-out families stay out of training
def test_random_train_sampling_never_returns_a_held_out_map(catalog):
    for track in TRACKS:
        train = set(train_map_ids(catalog, team_size=16, track=track))
        held_out = {i for split in HELD_OUT_SPLITS for i in catalog.ids(split)}
        assert len(train) == 9 and held_out and not (train & held_out)
        drawn = {sample_train_map_id(team_size=16, track=track, seed=s, catalog=catalog) for s in range(200)}
        assert drawn <= train and not (drawn & held_out)
        assert len(drawn) > 1                                   # the stream really varies the map
    assert (sample_train_map_id(team_size=16, seed=17, catalog=catalog)
            == sample_train_map_id(team_size=16, seed=17, catalog=catalog))
    rng = np.random.default_rng(3)
    drawn = {sample_train_map_id(team_size=8, rng=rng, catalog=catalog) for _ in range(40)}
    assert drawn <= set(train_map_ids(catalog, team_size=8))
    with pytest.raises(ValueError, match='either seed or rng'):
        sample_train_map_id(team_size=8, seed=1, rng=np.random.default_rng(1), catalog=catalog)


def test_the_family_holdout_is_the_campus_generator_and_is_never_sampled(catalog):
    family_holdout = catalog.ids('test_family')
    assert len(family_holdout) == 6
    assert {catalog.records[i]['family'] for i in family_holdout} == {'campus'}
    sampled = {sample_train_map_id(team_size=n, track=track, seed=s, catalog=catalog)
               for n in TEAM_SIZES for track in TRACKS for s in range(12)}
    assert sampled and not (sampled & set(family_holdout))
    assert {catalog.records[i]['family'] for i in sampled} <= {'office', 'factory', 'logistics'}


@pytest.mark.parametrize('split', HELD_OUT_SPLITS)
def test_load_map_by_id_refuses_other_splits_by_default(catalog, split):
    map_id = catalog.ids(split)[0]
    with pytest.raises(ValueError, match=f'split {split!r}'):
        load_map_by_id(map_id, catalog=catalog)
    with pytest.raises(ValueError, match='at least one split'):
        load_map_by_id(map_id, catalog=catalog, allowed_splits=())
    # it takes naming the role to reach it, which is what a frozen evaluation does
    assert load_map_by_id(map_id, catalog=catalog, allowed_splits=(split,)).metadata['split'] == split


def test_heldout_roles_must_be_named_and_keep_their_source_role(catalog):
    assert heldout_map_ids('test_family', team_size=32)[0] == 'synthetic_campus__n032_b41000'
    assert len(heldout_map_ids('test_id', team_size=32)) == 3
    assert len(heldout_map_ids('test_industrial_sim', team_size=32)) == 3      # no profile: Arena buildings
    for role in HELD_OUT_SPLITS:
        for map_id in heldout_map_ids(role, team_size=32):
            assert catalog.split_of(map_id) == role
    with pytest.raises(ValueError, match='held-out role must be'):
        heldout_map_ids(TRAIN_SPLIT, team_size=32)


def test_train_split_plan_rejects_ids_from_another_split_or_another_profile(catalog):
    validation_id = catalog.ids('validation', agents_profile=4)[0]
    with pytest.raises(ValueError, match="not 'train'"):
        train_split_plan(team_size=4, catalog=catalog, train_ids=[validation_id], validation_ids=[validation_id])
    train_ids = list(train_map_ids(catalog, team_size=4)[:2])
    with pytest.raises(ValueError, match='reads profile 128'):
        train_split_plan(team_size=4, track='fixed_world', catalog=catalog, train_ids=train_ids,
                         validation_ids=[validation_id])
    plan = train_split_plan(team_size=4, catalog=catalog, train_ids=train_ids, validation_ids=[validation_id],
                            spawn_clearance_cells=1)
    assert [r['split'] for r in plan['train']] == [TRAIN_SPLIT] * 2
    assert plan['validation'][0]['split'] == 'validation'
    assert plan['coverage_scope'] == 'source_evaluation_mask'
    assert plan['scale_track'] == DEFAULT_TRACK and plan['team_size'] == 4 and plan['agents_profile'] == 4
    assert plan['unit_contract'] == UNIT_CONTRACT and plan['bundle'] == catalog.bundle


# ---------------------------------------------------------------- the two scale tracks stay distinguishable
@pytest.mark.parametrize('team_size', TEAM_SIZES)
def test_the_two_tracks_select_different_worlds_and_say_which(catalog, team_size):
    assert profile_for_track(team_size, 'density_matched') == team_size
    assert profile_for_track(team_size, 'fixed_world') == FIXED_WORLD_PROFILE
    density = train_map_ids(catalog, team_size=team_size, track='density_matched')
    fixed = train_map_ids(catalog, team_size=team_size, track='fixed_world')
    assert len(density) == len(fixed) == 9
    assert all(f'n{team_size:03d}' in map_id for map_id in density)
    assert all(f'n{FIXED_WORLD_PROFILE:03d}' in map_id for map_id in fixed)
    if team_size != FIXED_WORLD_PROFILE:
        assert not set(density) & set(fixed)
    # the same big world for every team size: that is what fixed_world means
    assert set(fixed) == set(train_map_ids(catalog, team_size=FIXED_WORLD_PROFILE, track='density_matched'))


@pytest.mark.parametrize('team_size', TEAM_SIZES)
def test_this_selector_agrees_with_the_planning_selector_the_notebooks_use(catalog, team_size):
    """``sim2d.scale_suite.select_map_options`` (notebooks 06/07, whole-campaign planning) and this module
    (per-episode loading) must never disagree about which maps a team size and track may train on."""
    from sim2d.scale_suite import select_map_options

    for track in TRACKS:
        planned = select_map_options(catalog.root, team_size, track)
        profile = profile_for_track(team_size, track)
        assert list(train_map_ids(catalog, team_size=team_size, track=track)) == list(planned['train_ids'])
        assert list(catalog.ids('validation', TRAINING_DATASET, agents_profile=profile)) \
            == list(planned['validation_ids'])


def test_a_track_is_never_implied_and_never_contradicts_the_map(catalog):
    map_id = train_map_ids(catalog, team_size=4)[0]
    for kwargs in (dict(team_size=4), dict(track='fixed_world')):
        with pytest.raises(ValueError, match='declared together'):
            load_map_by_id(map_id, catalog=catalog, **kwargs)
    with pytest.raises(ValueError, match='reads profile 128'):
        load_map_by_id(map_id, catalog=catalog, team_size=4, track='fixed_world')
    with pytest.raises(ValueError, match='track must be one of'):
        profile_for_track(4, 'fixed-world')
    with pytest.raises(ValueError, match='team_size must be one of'):
        profile_for_track(5, DEFAULT_TRACK)
    arena = catalog.ids('test_industrial_sim')[0]
    with pytest.raises(ValueError, match='no agents_profile'):
        load_map_by_id(arena, catalog=catalog, allowed_splits=('test_industrial_sim',), team_size=4,
                       track=DEFAULT_TRACK)
    # loading without a declared track is allowed and simply records no track
    assert 'scale_track' not in load_map_by_id(map_id, catalog=catalog).metadata


# ---------------------------------------------------------------- units: cells, not metres
def test_physical_constants_stay_in_cells(catalog):
    team_size = 4
    loaded = load_map_by_id(train_map_ids(catalog, team_size=team_size)[0], catalog=catalog,
                            team_size=team_size, track=DEFAULT_TRACK)
    assert loaded.metadata['resolution_m_per_cell'] == 0.4      # metadata only: no metric rescaling here
    default = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9)
    external = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=loaded)
    for field in ('lidar_radius', 'lidar_rays', 'max_travel_per_decision', 'knn_radius'):
        assert getattr(external, field) == getattr(default, field)
    assert map_provenance(external)['unit_contract'] == UNIT_CONTRACT
    default.close()
    external.close()


# ---------------------------------------------------------------- provenance, in the HouseExpo record shape
def test_provenance_is_recorded_per_episode(tmp_path, catalog):
    team_size, track = 8, 'density_matched'
    map_id = sample_train_map_id(team_size=team_size, track=track, seed=2, catalog=catalog)
    loaded = load_map_by_id(map_id, catalog=catalog, team_size=team_size, track=track)
    env = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=loaded,
                                   max_episode_steps=30)
    info = _rollout(env, steps=2)
    from_env, from_map = map_provenance(env), map_provenance(loaded)
    assert from_env == from_map
    assert from_env['map_id'] == map_id == info['source_map']['id']
    assert from_env['prepared_sha256'] == info['source_map']['sha256']
    assert from_env['split'] == TRAIN_SPLIT and from_env['dataset'] == TRAINING_DATASET
    assert from_env['scale_track'] == track and from_env['team_size'] == team_size
    assert from_env['agents_profile'] == profile_for_track(team_size, track)
    assert from_env['shape_hw'] == list(loaded.gt_map.shape)
    assert from_env['evaluation_target_cells'] == int(loaded.evaluation_mask.sum())
    assert from_env['bundle'] == catalog.bundle
    log = append_provenance_record(tmp_path / 'episodes.jsonl',
                                   dict(from_env, episode=0, seed=5, coverage=float(info['coverage'])))
    record = json.loads(log.read_text(encoding='utf-8').splitlines()[0])
    assert record['map_id'] == map_id and record['episode'] == 0 and record['scale_track'] == track
    env.close()
    with pytest.raises(ValueError, match='outside the map library'):
        append_provenance_record(default_large_map_root() / 'episodes.jsonl', from_env)


def test_provenance_uses_the_same_record_shape_as_the_houseexpo_family(catalog):
    """One analysis reads both families: every base field the HouseExpo writer emits is emitted here too."""
    from sim2d import map_sources as houseexpo

    loaded = load_random_train_map(team_size=4, track=DEFAULT_TRACK, seed=1, catalog=catalog)
    record = map_provenance(loaded)
    base = houseexpo.map_provenance(loaded)
    assert set(base) <= set(record)
    assert all(record[key] == base[key] for key in base)
    assert list(record)[:2] == ['map_id', 'prepared_sha256']
    assert json.loads(json.dumps(record)) == record              # one JSONL line, no numpy scalars
    assert record['unit_contract'] == houseexpo.UNIT_CONTRACT


def test_provenance_refuses_a_track_that_contradicts_the_map(catalog):
    loaded = load_random_train_map(team_size=4, track=DEFAULT_TRACK, seed=1, catalog=catalog)
    assert map_provenance(loaded, track=DEFAULT_TRACK, team_size=4)['scale_track'] == DEFAULT_TRACK
    with pytest.raises(ValueError, match='contradicts the loaded map'):
        map_provenance(loaded, track='fixed_world', team_size=4)
    undeclared = load_map_by_id(train_map_ids(catalog, team_size=4)[0], catalog=catalog)
    assert map_provenance(undeclared, track=DEFAULT_TRACK, team_size=4)['team_size'] == 4
    with pytest.raises(ValueError, match='does not belong to team size'):
        map_provenance(undeclared, track='fixed_world', team_size=4)


# ---------------------------------------------------------------- (c) the paths this module must not disturb
def test_tile_default_path_is_untouched():
    env = MultiAgentExplorationEnv(num_agents=2)
    assert env.external_map is None and env._source_map_info is None
    assert env.gt_map.shape == (30, 50)
    assert env._free_space_total == int(np.count_nonzero(env.gt_map != env.OCCUPIED))
    assert env.map_report == {'tiles': (1, 1), 'shape': (30, 50), 'base': True}
    info = _rollout(env, steps=2)
    assert 'source_map' not in info
    assert info['free_space_total'] == env._free_space_total
    env.close()


def test_houseexpo_path_still_returns_its_own_train_maps():
    """The other family is reached through its own module, with its own catalogue, splits and resolution."""
    from sim2d import map_sources as houseexpo
    from sim2d.external_maps import default_map_root

    root = default_map_root()
    if not (root / houseexpo.CATALOG_FILENAME).is_file() or not (root / houseexpo.SPLITS_FILENAME).is_file():
        pytest.skip(f'HouseExpo library not available under {root}')
    index = houseexpo.load_catalog()
    loaded = houseexpo.load_random_train_map(seed=11, catalog=index)
    record = houseexpo.map_provenance(loaded)
    assert record['dataset'] == 'houseexpo' and record['split'] == 'train'
    assert record['map_id'] in set(houseexpo.train_map_ids(index))
    assert loaded.metadata['resolution_m_per_cell'] == 0.05      # the other family's raster, unchanged
    assert 'scale_track' not in loaded.metadata
    env = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=loaded,
                                   max_episode_steps=30)
    info = _rollout(env, steps=2)
    assert info['source_map']['id'] == record['map_id']
    env.close()


def test_the_two_families_never_share_a_catalogue_or_a_map_id(catalog):
    from sim2d import map_sources as houseexpo
    from sim2d.external_maps import default_map_root

    root = default_map_root()
    if not (root / houseexpo.CATALOG_FILENAME).is_file() or not (root / houseexpo.SPLITS_FILENAME).is_file():
        pytest.skip(f'HouseExpo library not available under {root}')
    index = houseexpo.load_catalog()
    assert index.catalog_path != catalog.catalog_path
    assert not set(index.records) & set(catalog.records)
    assert houseexpo.TRAINING_DATASET != TRAINING_DATASET
    # an industrial ID is not reachable through the HouseExpo module and the other way round
    with pytest.raises(KeyError, match='unknown map id'):
        houseexpo.load_map_by_id(next(iter(catalog.records)), catalog=index)
    with pytest.raises(KeyError, match='unknown map id'):
        load_map_by_id(next(iter(index.records)), catalog=catalog)


# ---------------------------------------------------------------- env.py plumbing is the existing one
def test_the_loaded_map_goes_through_the_existing_map_source_parameter(catalog):
    """``MultiAgentExplorationEnv(map_source=...)`` accepts this family exactly as it accepts the other one."""
    from sim2d.component_maps import ComponentMapEnv

    loaded = load_random_train_map(team_size=4, track=DEFAULT_TRACK, seed=7, catalog=catalog,
                                   spawn_clearance_cells=1)
    height, width = loaded.gt_map.shape
    for factory in (MultiAgentExplorationEnv, ComponentMapEnv):
        env = factory(num_agents=4, obs_mode='local', local_window=9, neighbor_obs='knn', map_source=loaded,
                      max_episode_steps=20)
        assert env.external_map is loaded                        # handed over, never re-read or re-derived
        assert env.map_report['id'] == loaded.metadata['id']
        env.reset(seed=3)
        assert env.global_map.shape == (height, width)
        for x, y in env.agent_positions:
            assert loaded.spawn_mask[y, x] and env.gt_map[y, x] == 0
        env.close()
    # the same parameter also still takes a bare path, which is how a standalone NPZ reaches it
    direct = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9,
                                      map_source=catalog.prepared_path(loaded.metadata['id']))
    assert direct.gt_map.shape == (height, width) and direct.external_map is not None
    direct.close()


def test_map_source_still_refuses_tile_transforms(catalog):
    loaded = load_map_by_id(train_map_ids(catalog, team_size=4)[0], catalog=catalog)
    with pytest.raises(ValueError, match='cannot be combined with tile transforms'):
        MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=loaded,
                                 map_tiles=(2, 2))
