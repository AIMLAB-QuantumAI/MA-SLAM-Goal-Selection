import numpy as np
import pytest

from scripts.spatial_endpoint_diagnostic import run_episode, assert_matched


class FakeEnv:
    def __init__(self, stop_at=None):
        self.gt_map = np.zeros((1, 4), dtype=np.int8)
        self.evaluation_mask = np.ones((1, 4), dtype=bool)
        self.beliefs = np.array([[[1, 0, 0, 0]]], dtype=np.int8)
        self.agent_positions = np.array([[0, 0]])
        self._own_log = [[(0, 0, 1)]]
        self._transport_clock = 17.0
        self.calls = 0
        self.stop_at = stop_at

    def _status_array(self):
        return np.array([0])

    def step(self, actions):
        self.calls += 1
        self._transport_clock += 7
        self.agent_positions[0, 0] = self.calls
        self.beliefs[0, 0, self.calls] = 1
        self._own_log[0].append((self.calls, 0, 1))
        return None, None, self.calls == self.stop_at, False, {}


def test_rows_follow_step_calls_not_transport_clock():
    env = FakeEnv()
    result = run_episode(env, {}, 2, lambda env, info: [(0, 0)])
    assert env.calls == result['action_count'] == 2
    assert [r['decision'] for r in result['rows']] == [0, 1, 2]
    assert [r['transport_clock'] for r in result['rows']] == [17, 24, 31]
    assert [r['known_free_count'] for r in result['rows']] == [1, 2, 3]
    assert all(r['free_count'] == 4 for r in result['rows'])
    assert result['endpoint']['t_union95'] == 2 and not result['endpoint']['reached']


def test_early_termination_is_incomplete_and_does_not_fabricate_horizon():
    env = FakeEnv(stop_at=1)
    result = run_episode(env, {}, 2, lambda env, info: [(0, 0)])
    assert result['status'] == 'early_terminated'
    assert result['endpoint'] is None
    assert len(result['rows']) == 2 and env.calls == 1


def test_matching_prestate_rejects_map_or_capability_difference():
    a = {'map_hash': 'same', 'belief_hash': 'same', 'capabilities': [[True, False]], 'statuses': [1]}
    assert_matched(a, dict(a))
    with pytest.raises(ValueError):
        assert_matched(a, {**a, 'map_hash': 'different'})
    with pytest.raises(ValueError):
        assert_matched(a, {**a, 'capabilities': [[False, False]]})


@pytest.mark.parametrize('horizon', [0, 9, True, 1.5])
def test_rejects_out_of_bound_horizon(horizon):
    with pytest.raises(ValueError):
        run_episode(FakeEnv(), {}, horizon, lambda env, info: [(0, 0)])
