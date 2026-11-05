import importlib
import numpy as np
import pytest


def choose(obs, mask, **extra):
    module = importlib.import_module('scripts.posttraining_frontier')
    return module.select_actions(obs, {'action_mask': mask, **extra})


def fixture(n=1, w=5):
    obs = np.zeros((n, 5, w, w), dtype=np.float32)
    obs[:, 0] = 1
    c = w // 2
    obs[:, 0, c, c] = 0
    obs[:, 1, c, c] = 1
    obs[:, 2, c, c] = 1
    mask = np.zeros((n, w * w), dtype=bool)
    return obs, mask


def test_selects_local_frontier_at_window_boundary():
    obs, mask = fixture()
    obs[0, 0, 2, 3:5] = 0
    obs[0, 1, 2, 3:5] = 1
    obs[0, 0, 1, 4] = 0  # unknown inside crop, not beyond boundary
    mask[0, [13, 14]] = True
    result = choose(obs, mask)
    assert result.dtype == np.int64
    assert result.tolist() == [14]
    assert mask[0, result[0]]


def test_ties_are_row_major_and_distance_follows_free_corridor():
    obs, mask = fixture()
    obs[0, 0, 1:4, 1:4] = 0
    obs[0, 1, 1:4, 1:4] = 1
    mask[0, [7, 11]] = True
    assert choose(obs, mask).tolist() == [7]
    assert choose(obs, mask).tolist() == [7]


def test_forced_center_is_respected_even_when_not_free():
    obs, mask = fixture(2)
    obs[1, 1, 2, 2] = 0
    obs[1, 0, 2, 2] = 1
    mask[:, 12] = True
    assert choose(obs, mask).tolist() == [12, 12]


def test_empty_masks_rejected_and_mask_not_mutated():
    obs, mask = fixture(2)
    mask[0, 12] = True
    before = mask.copy()
    with pytest.raises(ValueError, match='mask'):
        choose(obs, mask)
    np.testing.assert_array_equal(mask, before)


def test_irrelevant_info_cannot_be_read_and_other_rows_are_independent():
    class Forbidden:
        def __array__(self, *args, **kwargs):
            raise AssertionError('opaque data was accessed')
    obs, mask = fixture(2)
    mask[:, 12] = True
    first = choose(obs, mask, env=Forbidden(), global_map=Forbidden(), gt_map=Forbidden(), aux=Forbidden())
    obs[1, 0, :, :] = 0
    obs[1, 1, :, :] = 1
    second = choose(obs, mask, env=Forbidden(), global_map=Forbidden(), gt_map=Forbidden(), aux=Forbidden())
    assert first[0] == second[0] == 12


@pytest.mark.parametrize('kind', ['obs', 'mask', 'weight'])
def test_nonfinite_rejected(kind):
    obs, mask = fixture()
    mask[0, 12] = True
    if kind == 'obs':
        obs[0, 0, 0, 0] = np.nan
    elif kind == 'mask':
        mask = mask.astype(float)
        mask[0, 0] = np.inf
    module = importlib.import_module('scripts.posttraining_frontier')
    with pytest.raises(ValueError):
        module.select_actions(obs, {'action_mask': mask}, distance_weight=np.nan if kind == 'weight' else 0.1)


def test_even_window_and_invalid_mask_shape_rejected():
    module = importlib.import_module('scripts.posttraining_frontier')
    with pytest.raises(ValueError):
        module.select_actions(np.zeros((1, 5, 4, 4)), {'action_mask': np.ones((1, 16))})
    obs, _ = fixture()
    with pytest.raises(ValueError):
        module.select_actions(obs, {'action_mask': np.ones((1, 24))})


def test_detour_uses_bfs_not_euclidean_distance():
    obs, mask = fixture(w=7)
    # Upper candidate is near in Euclidean distance but requires a long detour.
    cells = [(3,3), (4,3), (5,3), (5,2), (5,1), (4,1), (3,1), (2,1), (2,2), (3,4)]
    for y, x in cells:
        obs[0, 0, y, x] = 0
        obs[0, 1, y, x] = 1
    mask[0, [2*7+2, 3*7+4]] = True
    assert choose(obs, mask).tolist() == [25]


def test_same_mask_object_and_only_mask_key_accessed():
    class MaskOnly(dict):
        def __getitem__(self, key):
            assert key == 'action_mask'
            return super().__getitem__(key)
    obs, mask = fixture()
    mask[0, [7, 12]] = True
    snapshot = mask.copy()
    info = MaskOnly(action_mask=mask)
    module = importlib.import_module('scripts.posttraining_frontier')
    chosen = module.select_actions(obs, info)
    assert mask[0, chosen[0]]
    np.testing.assert_array_equal(mask, snapshot)


def test_nonboolean_mask_and_unreachable_fallback():
    obs, mask = fixture()
    mask[0, [0, 24]] = True
    assert choose(obs, mask).tolist() == [0]
    malformed = mask.astype(float)
    malformed[0, 1] = .5
    with pytest.raises(ValueError, match='mask'):
        choose(obs, malformed)
