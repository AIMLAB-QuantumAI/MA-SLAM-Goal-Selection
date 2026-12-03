"""Contracts of the catalogue-backed map source (sim2d/map_sources.py) against the real prepared library.

Bounded CPU only: a handful of decisions on the smallest HouseExpo train maps, no optimizer and no training loop.
The whole module is skipped when ``assets/map`` is not present (the data library is not part of the git tree).
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from env import MultiAgentExplorationEnv
from sim2d.comm import CommConfig
from sim2d.external_maps import default_map_root, load_external_map
from sim2d.map_sources import (CATALOG_FILENAME, SPLITS_FILENAME, TRAIN_SPLIT, UNIT_CONTRACT,
                               append_provenance_record, load_catalog, load_map_by_id, load_random_train_map,
                               map_provenance, sample_train_map_id, train_map_ids, train_split_plan)
from sim2d.tasks import TaskSyncConfig, TaskSyncEnv

_ROOT = default_map_root()
pytestmark = pytest.mark.skipif(
    not (_ROOT / CATALOG_FILENAME).is_file() or not (_ROOT / SPLITS_FILENAME).is_file(),
    reason=f'prepared map library not available under {_ROOT}')

HELD_OUT_SPLITS = ('validation', 'test_id', 'test_ood_real', 'test_ood_floorplan', 'test_industrial_sim',
                   'stress_mapf_only', 'diagnostic_only')


@pytest.fixture(scope='module')
def catalog():
    return load_catalog()


@pytest.fixture(scope='module')
def small_train_ids(catalog):
    """The three smallest HouseExpo train maps with pairwise different ``H x W``."""
    ranked = sorted(train_map_ids(catalog), key=lambda i: tuple(catalog.records[i]['shape_hw'])[0]
                    * tuple(catalog.records[i]['shape_hw'])[1])
    chosen, shapes = [], set()
    for map_id in ranked:
        shape = tuple(catalog.records[map_id]['shape_hw'])
        if shape in shapes:
            continue
        shapes.add(shape)
        chosen.append(map_id)
        if len(chosen) == 3:
            break
    assert len(chosen) == 3 and len(shapes) == 3
    return tuple(chosen)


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


def _write_npz(path, gt, unknown, evaluation):
    np.savez_compressed(path, gt_map=np.ascontiguousarray(gt, dtype=np.int8),
                        unknown_mask=np.ascontiguousarray(unknown, dtype=bool),
                        evaluation_mask=np.ascontiguousarray(evaluation, dtype=bool))
    return path


# ---------------------------------------------------------------- catalogue and split manifest
def test_catalog_and_split_manifest_agree(catalog):
    assert len(catalog.records) == sum(len(v) for v in catalog.splits.values())
    for split, ids in catalog.splits.items():
        for map_id in ids:
            assert catalog.split_of(map_id) == split
            assert catalog.prepared_path(map_id).is_file()
    assert len(train_map_ids(catalog)) == len(catalog.ids(TRAIN_SPLIT)) == 180
    assert len(catalog.ids('validation')) == 39 and len(catalog.ids('test_id')) == 37
    # the families the adoption plan keeps for a later out-of-distribution evaluation
    assert len(catalog.ids('test_ood_real')) == 14 and len(catalog.ids('test_ood_floorplan')) == 49
    assert len(catalog.ids('test_industrial_sim')) == 10
    assert {catalog.records[i]['dataset'] for i in train_map_ids(catalog)} == {'houseexpo'}


def test_catalog_refuses_a_split_manifest_that_disagrees(tmp_path, catalog):
    records = [dict(catalog.records[i]) for i in list(train_map_ids(catalog))[:2]]
    (tmp_path / 'catalog.json').write_text(json.dumps({'records': records}), encoding='utf-8')
    swapped = {TRAIN_SPLIT: [records[0]['id']], 'test_id': [records[1]['id']]}
    (tmp_path / 'splits.json').write_text(json.dumps(swapped), encoding='utf-8')
    with pytest.raises(ValueError, match='split disagreement'):
        load_catalog(map_root=tmp_path, catalog_path='catalog.json', splits_path='splits.json', use_cache=False)


# ---------------------------------------------------------------- (a) three real maps of different H x W
def test_three_train_maps_of_different_shapes_reset_and_step(catalog, small_train_ids):
    seen = []
    for map_id in small_train_ids:
        loaded = load_map_by_id(map_id, catalog=catalog, spawn_clearance_cells=1)
        height, width = loaded.gt_map.shape
        env = MultiAgentExplorationEnv(num_agents=3, obs_mode='local', local_window=9, neighbor_obs='knn',
                                       aux_obs=True, map_source=loaded, max_episode_steps=30)
        assert (env.map_height, env.map_width) == (height, width)
        for buffer in (env.gt_map, env.global_map, env.evaluation_mask, env.dyn_occupied, env._discovery_scratch):
            assert buffer.shape == (height, width)
        assert env.visit_counts.shape == (3, height, width)
        assert env.observation_space.shape == (3, 5, 9, 9)       # local window: independent of the map size
        assert env.action_space.nvec.tolist() == [[9, 9]] * 3
        info = _rollout(env)
        assert 0.0 <= info['coverage'] <= 1.0
        assert info['free_space_total'] == int(loaded.evaluation_mask.sum())
        assert info['source_map']['id'] == map_id
        seen.append((height, width))
        env.close()
    assert len(set(seen)) == 3


def test_a_large_train_map_builds_matching_buffers(catalog):
    map_id = max(train_map_ids(catalog), key=lambda i: tuple(catalog.records[i]['shape_hw']))
    loaded = load_map_by_id(map_id, catalog=catalog)
    height, width = loaded.gt_map.shape
    env = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=loaded)
    assert (height, width) != (30, 50) and env.global_map.shape == (height, width)
    assert env.visit_counts.shape == (2, height, width)
    env.close()


@pytest.mark.parametrize('variant', ['shared', 'component'])
def test_no_buffer_keeps_the_built_in_tile_shape(catalog, small_train_ids, variant):
    """Every map-sized array follows the loaded raster; nothing is truncated, padded or left at 30x50."""
    loaded = load_map_by_id(small_train_ids[2], catalog=catalog)
    height, width = loaded.gt_map.shape
    assert (height, width) != (30, 50) and height != width      # a shape the tile system cannot produce
    kwargs = dict(num_agents=3, obs_mode='local', local_window=9, neighbor_obs='knn', aux_obs=True,
                  map_source=loaded)
    if variant == 'shared':
        env = MultiAgentExplorationEnv(**kwargs)
    else:
        from sim2d.component_maps import ComponentMapEnv
        env = ComponentMapEnv(**kwargs)
    env.reset(seed=2)
    expected = {'gt_map': (height, width), 'global_map': (height, width), 'evaluation_mask': (height, width),
                'dyn_occupied': (height, width), '_discovery_scratch': (height, width), '_ig_src': (height, width),
                'visit_counts': (3, height, width)}
    if variant == 'component':
        expected.update(beliefs=(3, height, width))
    for name, shape in expected.items():
        assert getattr(env, name).shape == shape, name
    assert np.array_equal(env.gt_map, loaded.gt_map)             # the raster is loaded verbatim
    assert np.array_equal(env.evaluation_mask, loaded.evaluation_mask)

    derived = env._ensure_derived()
    for name in ('global_map', 'planning', 'overlay', 'ig'):
        assert getattr(derived, name).shape == (height, width), name
    assert derived.masks.shape == (3, 81)                        # local window: fixed policy input
    if derived.flow is not None:                                 # the component env keeps per-component fields
        assert derived.flow.shape[-2:] == (height, width)
    arrays = [(f'env.{k}', v) for k, v in vars(env).items() if isinstance(v, np.ndarray)]
    arrays += [(f'derived.{s}', getattr(derived, s)) for s in derived.__slots__
               if isinstance(getattr(derived, s, None), np.ndarray)]
    for name, array in arrays:
        if array.ndim >= 2:
            assert array.shape[-2:] != (30, 50), name            # nothing fell back to the tile raster
    env.close()


# ---------------------------------------------------------------- (b) evaluation_mask is the denominator
def test_evaluation_mask_is_the_coverage_denominator(tmp_path, catalog, small_train_ids):
    loaded = load_map_by_id(small_train_ids[0], catalog=catalog)
    free_cells = int(np.count_nonzero(loaded.gt_map == 0))
    # HouseExpo rasterises every free cell as an evaluation target, so here the two counts coincide by construction
    assert int(loaded.evaluation_mask.sum()) == free_cells
    env = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=loaded)
    assert env._free_space_total == free_cells
    env.close()

    # same ground truth, scoring restricted to part of it: the denominator must follow the mask, not the free count
    trimmed = loaded.evaluation_mask.copy()
    trimmed[:, trimmed.shape[1] // 2:] = False
    assert trimmed.any() and int(trimmed.sum()) < free_cells
    path = _write_npz(tmp_path / 'trimmed.npz', loaded.gt_map, loaded.unknown_mask, trimmed)
    partial = load_external_map(path)
    env = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=partial)
    assert env._free_space_total == int(trimmed.sum()) != free_cells
    env.global_map[:] = env.FREE                                  # a belief that claims the whole raster is free
    assert np.count_nonzero(env.global_map == env.FREE) == env.gt_map.size > free_cells
    assert env._count_evaluation_free() == int(trimmed.sum())      # scoring still counts the mask only
    env.reset(seed=4)
    info = _rollout(env, steps=2)
    assert info['free_space_total'] == int(trimmed.sum())
    assert info['explored_free'] <= int(trimmed.sum())
    env.close()


def test_component_coverage_also_scores_against_the_evaluation_mask(tmp_path, catalog, small_train_ids):
    from sim2d.component_maps import ComponentMapEnv

    loaded = load_map_by_id(small_train_ids[1], catalog=catalog)
    trimmed = loaded.evaluation_mask.copy()
    trimmed[trimmed.shape[0] // 2:, :] = False
    partial = load_external_map(_write_npz(tmp_path / 'half_scored.npz', loaded.gt_map, loaded.unknown_mask, trimmed))
    env = ComponentMapEnv(num_agents=3, obs_mode='local', local_window=9, neighbor_obs='knn', map_source=partial,
                          max_episode_steps=30, comm_config=CommConfig(enabled=True, comm_range=8.0))
    info = _rollout(env, steps=3)
    assert env._free_space_total == int(trimmed.sum())
    assert info['free_space_total'] == int(trimmed.sum())
    for key in ('coverage', 'coverage_largest', 'coverage_best'):
        assert 0.0 <= info[key] <= 1.0
    env.beliefs[:] = env.FREE                                     # every robot claims the whole raster is free
    assert env._coverage_of(env.beliefs[0]) == pytest.approx(1.0)  # scoring is still capped by the mask
    env.close()


# ---------------------------------------------------------------- (c) unknown source cells stay unknown
def test_unknown_cells_are_never_counted_as_known_free(tmp_path, catalog, small_train_ids):
    loaded = load_map_by_id(small_train_ids[1], catalog=catalog)
    assert not loaded.unknown_mask.any()                          # HouseExpo has no unobserved source cells
    gt = np.array(loaded.gt_map, copy=True)
    unknown = np.zeros_like(loaded.unknown_mask)
    ys, xs = np.nonzero(gt == 0)
    y0, x0 = int(ys[len(ys) // 2]), int(xs[len(xs) // 2])          # a small patch of free space becomes unobserved
    block = (slice(y0, y0 + 4), slice(x0, x0 + 4))
    unknown[block] = True
    gt[block] = -1
    evaluation = (gt == 0) & ~unknown
    partial = load_external_map(_write_npz(tmp_path / 'unknown.npz', gt, unknown, evaluation))

    assert not (partial.unknown_mask & partial.evaluation_mask).any()
    assert np.all(partial.gt_map[partial.unknown_mask] == -1)      # never traversable, never a sensed free cell
    assert not (partial.unknown_mask & partial.spawn_mask).any()

    env = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=partial,
                                   max_episode_steps=30)
    assert env._free_space_total == int(evaluation.sum()) == int(partial.evaluation_mask.sum())
    env.global_map[:] = env.FREE                                  # even a belief that claims they are free
    assert env._count_evaluation_free() == int(evaluation.sum())   # cannot turn them into covered area
    info = _rollout(env, steps=4)
    assert not np.any(env.global_map[partial.unknown_mask] == env.FREE)
    assert np.isin(env.global_map[partial.unknown_mask], (env.UNKNOWN, env.OCCUPIED)).all()
    assert info['explored_free'] <= int(evaluation.sum())
    for x, y in env.agent_positions:
        assert not partial.unknown_mask[y, x]
    env.close()


def test_loader_refuses_unknown_cells_that_are_marked_free(tmp_path, catalog, small_train_ids):
    loaded = load_map_by_id(small_train_ids[1], catalog=catalog)
    unknown = np.zeros_like(loaded.unknown_mask)
    ys, xs = np.nonzero(loaded.gt_map == 0)
    unknown[int(ys[0]), int(xs[0])] = True                        # free in the ground truth, flagged unobserved
    path = _write_npz(tmp_path / 'bad.npz', loaded.gt_map, unknown, loaded.evaluation_mask)
    with pytest.raises(ValueError, match='unknown must be blocked'):
        load_external_map(path)


# ---------------------------------------------------------------- (d) the random train path cannot leak
def test_random_train_sampling_never_returns_a_held_out_map(catalog):
    train = set(train_map_ids(catalog))
    held_out = {i for split in HELD_OUT_SPLITS for i in catalog.ids(split)}
    assert train and held_out and not (train & held_out)
    drawn = {sample_train_map_id(seed=s, catalog=catalog) for s in range(400)}
    assert drawn <= train and not (drawn & held_out)
    assert len(drawn) > 1                                          # the stream really varies the map
    assert sample_train_map_id(seed=17, catalog=catalog) == sample_train_map_id(seed=17, catalog=catalog)
    rng = np.random.default_rng(3)
    assert {sample_train_map_id(rng=rng, catalog=catalog) for _ in range(50)} <= train
    with pytest.raises(ValueError, match='either seed or rng'):
        sample_train_map_id(seed=1, rng=np.random.default_rng(1), catalog=catalog)


@pytest.mark.parametrize('split', HELD_OUT_SPLITS)
def test_load_map_by_id_refuses_other_splits_by_default(catalog, split):
    map_id = catalog.ids(split)[0]
    with pytest.raises(ValueError, match=f'split {split!r}'):
        load_map_by_id(map_id, catalog=catalog)
    with pytest.raises(ValueError, match='at least one split'):
        load_map_by_id(map_id, catalog=catalog, allowed_splits=())


def test_random_train_map_carries_train_identity(catalog):
    loaded = load_random_train_map(seed=11, catalog=catalog)
    provenance = map_provenance(loaded)
    assert provenance['split'] == TRAIN_SPLIT and provenance['dataset'] == 'houseexpo'
    assert provenance['map_id'] in set(train_map_ids(catalog))
    assert len(provenance['prepared_sha256']) == 64
    assert provenance['unit_contract'] == UNIT_CONTRACT


def test_train_split_plan_rejects_ids_from_another_split(catalog, small_train_ids):
    validation_id = catalog.ids('validation')[0]
    with pytest.raises(ValueError, match="not 'train'"):
        train_split_plan(catalog=catalog, train_ids=[validation_id], validation_ids=[validation_id])
    plan = train_split_plan(catalog=catalog, train_ids=list(small_train_ids[:2]), validation_ids=[validation_id],
                            num_agents=2)
    assert [r['split'] for r in plan['train']] == [TRAIN_SPLIT] * 2
    assert plan['validation'][0]['split'] == 'validation'
    assert plan['coverage_scope'] == 'source_evaluation_mask'
    assert plan['splits_sha256'] == catalog.splits_sha256


@pytest.mark.parametrize('obs_mode', ['local', 'map'])
def test_observation_is_a_function_of_the_belief_only(tmp_path, catalog, small_train_ids, obs_mode):
    """A completely different ground truth behind the same belief must produce the same observation and mask."""
    loaded = load_map_by_id(small_train_ids[2], catalog=catalog)
    height, width = loaded.gt_map.shape
    assert np.any(loaded.gt_map[1:-1, 1:-1] == -1)                        # the real map has interior walls
    other_gt = np.full((height, width), -1, dtype=np.int8)                # a walled hall of pillars: no rooms at all
    other_gt[1:-1, 1:-1] = 0
    other_gt[2:-2:2, 2:-2:2] = -1
    blank = load_external_map(_write_npz(tmp_path / 'pillars.npz', other_gt, np.zeros(other_gt.shape, bool),
                                         other_gt == 0))
    assert not np.array_equal(blank.gt_map, loaded.gt_map)

    kwargs = dict(num_agents=3, obs_mode=obs_mode, neighbor_obs='all', aux_obs=False)
    if obs_mode == 'local':
        kwargs['local_window'] = 9
    real = MultiAgentExplorationEnv(map_source=loaded, **kwargs)
    _rollout(real, steps=2)                                               # a belief with real sensing in it
    twin = MultiAgentExplorationEnv(map_source=blank, **kwargs)
    twin.reset(seed=5)
    twin.agent_positions[:] = real.agent_positions                        # same robots, same belief, other truth
    np.copyto(twin.global_map, real.global_map)
    twin.dyn_occupied[:] = real.dyn_occupied
    twin._derived = twin._ig_map = None
    assert np.array_equal(twin._get_obs(), real._get_obs())
    assert np.array_equal(twin._ensure_derived().masks, real._ensure_derived().masks)
    assert np.count_nonzero(real.global_map == real.UNKNOWN) > 0           # the truth really was still hidden
    real.close()
    twin.close()


# ---------------------------------------------------------------- the tile default path stays as it was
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


# ---------------------------------------------------------------- ground truth stays out of the observation
def test_ground_truth_and_evaluation_mask_stay_out_of_the_observation(tmp_path, catalog, small_train_ids):
    loaded = load_map_by_id(small_train_ids[0], catalog=catalog)
    trimmed = loaded.evaluation_mask.copy()
    trimmed[:, trimmed.shape[1] // 2:] = False
    other = load_external_map(_write_npz(tmp_path / 'scored_half.npz', loaded.gt_map, loaded.unknown_mask, trimmed))
    envs = [MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, neighbor_obs='knn',
                                     aux_obs=True, map_source=source) for source in (loaded, other)]
    for env in envs:
        env.reset(seed=8)
    assert np.array_equal(envs[0].agent_positions, envs[1].agent_positions)
    # identical belief and positions, different scoring mask: observation, action mask and aux must not notice
    assert np.array_equal(envs[0]._get_obs(), envs[1]._get_obs())
    derived = [env._ensure_derived() for env in envs]
    assert np.array_equal(derived[0].masks, derived[1].masks)
    assert np.array_equal(derived[0].aux, derived[1].aux)
    # and the belief itself never claims an unsensed ground-truth cell
    env = envs[0]
    hidden = env.global_map == env.UNKNOWN
    assert hidden.any() and np.all(env.global_map[hidden] == env.UNKNOWN)
    assert np.count_nonzero(env.global_map != env.UNKNOWN) < env.gt_map.size
    for env in envs:
        env.close()


# ---------------------------------------------------------------- spawning and task placement on the loaded map
def test_spawn_cells_are_reachable_free_cells_of_the_loaded_map(catalog, small_train_ids):
    loaded = load_map_by_id(small_train_ids[2], catalog=catalog, spawn_clearance_cells=2)
    assert np.all(loaded.gt_map[loaded.spawn_mask] == 0)
    env = MultiAgentExplorationEnv(num_agents=4, obs_mode='local', local_window=9, map_source=loaded)
    env.reset(seed=6)
    for x, y in env.agent_positions:
        assert loaded.spawn_mask[y, x] and env.gt_map[y, x] == 0
        window = env.gt_map[max(0, y - 2):y + 3, max(0, x - 2):x + 3]
        assert np.count_nonzero(window == env.OCCUPIED) == 0      # clearance: footprint-expanded obstacles avoided
    assert len({tuple(p) for p in env.agent_positions}) == 4
    env.close()


def test_more_agents_than_spawn_cells_is_an_error(tmp_path):
    gt = np.full((5, 9), -1, dtype=np.int8)
    gt[2, 3:6] = 0                                                # three reachable free cells
    tiny = load_external_map(_write_npz(tmp_path / 'tiny.npz', gt, np.zeros(gt.shape, bool), gt == 0))
    assert int(tiny.spawn_mask.sum()) == 3
    with pytest.raises(ValueError, match='feasible spawn cells'):
        MultiAgentExplorationEnv(num_agents=4, obs_mode='local', local_window=9, map_source=tiny).reset(seed=1)


def test_task_placement_uses_the_loaded_map_with_an_independent_task_seed(catalog, small_train_ids):
    loaded = load_map_by_id(small_train_ids[0], catalog=catalog)
    component = loaded.metadata['spawn_component']

    def layout(task_seed, episode_seed=9):
        env = TaskSyncEnv(num_agents=2, obs_mode='local', local_window=9, neighbor_obs='knn', map_source=loaded,
                          task_sync=TaskSyncConfig(total_tasks=12, task_seed=task_seed))
        env.reset(seed=episode_seed)
        cells = np.array(env.task_xy, copy=True)
        starts = {tuple(p) for p in env.agent_positions}
        env.close()
        return cells, starts

    from sim2d.maps import connected_components
    labels, _ = connected_components(loaded.gt_map)
    cells, starts = layout(0)
    assert cells.shape == (12, 2) and len({tuple(c) for c in cells}) == 12
    for x, y in cells:
        assert loaded.evaluation_mask[y, x] and labels[y, x] == component
        assert tuple((x, y)) not in starts
    assert np.array_equal(layout(0)[0], cells)                     # same episode and task seed: same layout
    assert not np.array_equal(layout(7)[0], cells)                 # task seed alone moves the tasks
    assert np.array_equal(layout(0, episode_seed=10)[0], layout(0, episode_seed=10)[0])

    with pytest.raises(ValueError, match='total_tasks instead of tasks_per_tile'):
        TaskSyncEnv(num_agents=2, obs_mode='local', local_window=9, neighbor_obs='knn', map_source=loaded,
                    task_sync=TaskSyncConfig(tasks_per_tile=1))      # tile placement cannot apply to a loaded map


# ---------------------------------------------------------------- units and provenance bookkeeping
def test_physical_constants_stay_in_cells(catalog, small_train_ids):
    loaded = load_map_by_id(small_train_ids[0], catalog=catalog)
    assert loaded.metadata['resolution_m_per_cell'] == 0.05        # metadata only: no metric rescaling here
    default = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9)
    external = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=loaded)
    for field in ('lidar_radius', 'lidar_rays', 'max_travel_per_decision', 'knn_radius'):
        assert getattr(external, field) == getattr(default, field)
    assert map_provenance(external)['unit_contract'] == UNIT_CONTRACT
    default.close()
    external.close()


def test_provenance_is_recorded_per_episode(tmp_path, catalog, small_train_ids):
    loaded = load_map_by_id(small_train_ids[1], catalog=catalog)
    env = MultiAgentExplorationEnv(num_agents=2, obs_mode='local', local_window=9, map_source=loaded,
                                   max_episode_steps=30)
    info = _rollout(env, steps=2)
    from_env, from_map = map_provenance(env), map_provenance(loaded)
    assert from_env == from_map
    assert from_env['map_id'] == small_train_ids[1] == info['source_map']['id']
    assert from_env['prepared_sha256'] == info['source_map']['sha256']
    assert from_env['shape_hw'] == list(loaded.gt_map.shape)
    assert from_env['evaluation_target_cells'] == int(loaded.evaluation_mask.sum())
    log = append_provenance_record(tmp_path / 'episodes.jsonl',
                                  dict(from_env, episode=0, seed=5, coverage=float(info['coverage'])))
    record = json.loads(log.read_text(encoding='utf-8').splitlines()[0])
    assert record['map_id'] == small_train_ids[1] and record['episode'] == 0
    env.close()
    with pytest.raises(ValueError, match='outside the map library'):
        append_provenance_record(default_map_root() / 'episodes.jsonl', from_env)


def test_catalog_detects_a_changed_prepared_file(tmp_path, catalog, small_train_ids):
    map_id = small_train_ids[0]
    record = dict(catalog.records[map_id])
    source = catalog.prepared_path(map_id)
    (tmp_path / 'prepared').mkdir()
    copy = tmp_path / 'prepared' / source.name
    copy.write_bytes(source.read_bytes())
    record['prepared_file'] = f'prepared/{source.name}'
    (tmp_path / 'catalog.json').write_text(json.dumps({'records': [record]}), encoding='utf-8')
    (tmp_path / 'splits.json').write_text(json.dumps({TRAIN_SPLIT: [map_id]}), encoding='utf-8')
    index = load_catalog(map_root=tmp_path, catalog_path='catalog.json', splits_path='splits.json', use_cache=False)
    assert load_map_by_id(map_id, catalog=index).gt_map.shape == tuple(record['shape_hw'])
    with np.load(source, allow_pickle=False) as data:
        gt = np.array(data['gt_map'])
    gt[gt == 0] = -1
    gt[0, 0] = 0
    _write_npz(copy, gt, np.zeros(gt.shape, bool), gt == 0)
    with pytest.raises(ValueError, match='SHA-256'):
        load_map_by_id(map_id, catalog=index)
