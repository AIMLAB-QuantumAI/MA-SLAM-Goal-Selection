import numpy as np
import pytest

from sim2d.coverage_metrics import SpatialUnion95
from sim2d.faults import AgentStatus


def test_spatial_union_ignores_replication_obstacles_and_shutdown():
    gt = np.array([[0, 0, 0, -1]])
    beliefs = np.array([[[1, 0, 0, -1]], [[1, 1, 0, -1]], [[0, 0, 1, -1]]])
    metric = SpatialUnion95(gt, horizon=1)
    row = metric.record(0, beliefs, [AgentStatus.ACTIVE, AgentStatus.ACTUATOR_FAILED, AgentStatus.SHUTDOWN])
    assert row['known_free_count'] == 2
    assert row['free_count'] == 3
    assert row['coverage'] == pytest.approx(2 / 3)
    beliefs[0, 0, 1] = 1  # redistribution of already held payload
    assert metric.record(1, beliefs, [0, 1, 2])['coverage'] == row['coverage']
    result = metric.finish()
    assert result['t_union95'] == 1 and not result['reached']


def test_exact_crossing_and_horizon_reached_are_distinct_from_censoring():
    gt = np.zeros((1, 20), dtype=int)
    beliefs = np.zeros((1, 1, 20), dtype=int)
    m = SpatialUnion95(gt, horizon=3)
    m.record(0, beliefs, [0])
    beliefs[0, 0, :18] = 1
    m.record(1, beliefs, [0])
    beliefs[0, 0, 18] = 1
    m.record(2, beliefs, [0])
    beliefs[0, 0, 18] = 0  # coverage may drop; first crossing persists
    m.record(3, beliefs, [0])
    assert m.finish() == {'t_union95': 2, 'reached': True, 'first_crossing': 2, 'final_coverage': 0.9}
    h = SpatialUnion95(gt, horizon=1)
    h.record(0, np.zeros_like(beliefs), [0])
    beliefs[0, 0, 18] = 1
    h.record(1, beliefs, [0])
    assert h.finish()['first_crossing'] == 1 and h.finish()['reached']


def test_reset_crossing_and_arm_independent_masked_denominator():
    gt = np.array([[0, 0, 0, -1]])
    mask = np.array([[True, True, False, True]])
    on = SpatialUnion95(gt, 1, evaluation_mask=mask)
    off = SpatialUnion95(gt, 1, evaluation_mask=mask)
    assert on.record(0, np.array([[[1, 1, 0, -1]]]), [0])['free_count'] == 2
    assert off.record(0, np.array([[[1, 0, 1, -1]]]), [0])['free_count'] == 2
    on.record(1, np.array([[[1, 1, 0, -1]]]), [0])
    assert on.finish()['first_crossing'] == 0


def test_frozen_payload_on_off_redistribution_keeps_spatial_union():
    gt = np.zeros((1, 4), dtype=int)
    initial = np.array([[[1, 0, 0, 0]], [[0, 1, 0, 0]]])
    on_payload = np.array([[[1, 1, 0, 0]], [[1, 1, 0, 0]]])
    on, off = SpatialUnion95(gt, 1), SpatialUnion95(gt, 1)
    assert on.record(0, initial, [0, 1]) == off.record(0, initial, [0, 1])
    assert on.record(1, on_payload, [0, 1]) == off.record(1, initial, [0, 1])
    assert on.rows[1]['known_free_count'] == 2  # replicated entry sum is four


def test_matches_actual_component_union_on_handbuilt_consistent_state():
    from sim2d.component_maps import ComponentMapEnv
    env = ComponentMapEnv.__new__(ComponentMapEnv)
    env.global_map = np.zeros((2, 3), dtype=np.int8)
    env.beliefs = np.array([[[1, 0, -1], [0, 1, 0]], [[0, 1, -1], [0, 1, 0]], [[0, 0, -1], [1, 0, 1]]], dtype=np.int8)
    env.map_version = 0
    env.external_map = None
    env._free_space_total = 5
    status = np.array([0, 1, 2])
    env._rebuild_alive_union(status)
    row = SpatialUnion95(np.array([[0, 0, -1], [0, 0, 0]]), 1).record(0, env.beliefs, status)
    assert row['coverage'] == env._coverage_of(env.global_map) == 3 / 5


@pytest.mark.parametrize('gt,horizon,mask', [
    (np.array([[0, 2]]), 1, None), (np.array([[0, -1]]), 0, None),
    (np.array([[-1]]), 1, None), (np.array([[0]]), 1, np.array([[1]])),
    (np.array([[0]]), 1, np.array([[False]])), (np.array([[np.nan]]), 1, None),
])
def test_rejects_invalid_constructor_inputs(gt, horizon, mask):
    with pytest.raises(ValueError):
        SpatialUnion95(gt, horizon, evaluation_mask=mask)


@pytest.mark.parametrize('beliefs,status,decision', [
    (np.array([[1, 0]]), [0], 0), (np.array([[[1, 0]]]), [3], 0),
    (np.array([[[1, 0]]]), [0, 1], 0), (np.array([[[1, np.nan]]]), [0], 0),
    (np.array([[[1, 2]]]), [0], 0), (np.array([[[1, 1]]]), [0], 0),
    (np.array([[[1, -1]]]), [0], 1),
])
def test_rejects_invalid_snapshot_inputs(beliefs, status, decision):
    metric = SpatialUnion95(np.array([[0, -1]]), 1)
    with pytest.raises(ValueError):
        metric.record(decision, beliefs, status)


def test_rejects_incomplete_or_duplicate_sequence():
    m = SpatialUnion95(np.array([[0]]), 1)
    m.record(0, np.array([[[0]]]), [0])
    with pytest.raises(ValueError):
        m.record(0, np.array([[[0]]]), [0])
    with pytest.raises(ValueError):
        m.finish()
