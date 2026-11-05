"""DIAGNOSTIC only: at most one bounded pair of actual component-map episodes."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np
from sim2d.comm import CommConfig
from sim2d.component_maps import ComponentMapEnv
from sim2d.coverage_metrics import SpatialUnion95
from sim2d.presets import reward_preset


def digest(array):
    arr = np.ascontiguousarray(array)
    return hashlib.sha256(str((arr.shape, arr.dtype.str)).encode() + arr.tobytes()).hexdigest()


def assert_matched(first, second):
    if first != second:
        raise ValueError('pre-intervention snapshots differ')


def snapshot(env):
    """Capture non-mutating state evidence before or immediately after intervention."""
    return {'map_hash': digest(env.gt_map), 'mask_hash': digest(env.evaluation_mask),
            'belief_hash': digest(env.beliefs), 'global_map_hash': digest(env.global_map),
            'known_failed_hash': digest(env.known_failed), 'sent_upto_hash': digest(env._sent_upto),
            'positions': env.agent_positions.tolist(), 'statuses': env._status_array().tolist(),
            'capabilities': env._capability_table().tolist(), 'own_log': [[list(cell) for cell in log] for log in env._own_log],
            'transport_clock': float(env._transport_clock), 'transport': env.transport_metrics(),
            'step_count': int(env.step_count)}


def select_actions(env, info):
    """Deterministic farthest valid local goal; failed robots get an ignored center goal."""
    center = env.local_window // 2
    actions = []
    for mask in info['action_mask']:
        indices = np.flatnonzero(mask)
        if not len(indices):
            actions.append((center, center))
            continue
        x, y = indices % env.action_width, indices // env.action_width
        chosen = int(np.argmax((x - center) ** 2 + (y - center) ** 2))
        actions.append((int(x[chosen]), int(y[chosen])))
    return actions


def run_episode(env, info, horizon, action_selector):
    if isinstance(horizon, bool) or not isinstance(horizon, int) or not 1 <= horizon <= 8:
        raise ValueError('diagnostic horizon must be an integer in 1..8')
    metric = SpatialUnion95(env.gt_map.copy(), horizon, evaluation_mask=env.evaluation_mask.copy())
    rows = []
    initial_positions = env.agent_positions.copy()
    initial_discoveries = {(x, y) for log in env._own_log for x, y, value in log if value == 1}

    def record(index, actions=None):
        row = metric.record(index, env.beliefs.copy(), env._status_array().copy())
        discoveries = {(x, y) for log in env._own_log for x, y, value in log if value == 1}
        row.update({'transport_clock': float(env._transport_clock),
                    'positions': env.agent_positions.tolist(),
                    'unique_own_free_discoveries': len(discoveries),
                    'new_unique_own_free_since_reset': len(discoveries - initial_discoveries),
                    'actions': actions})
        rows.append(row)

    record(0)
    stopped = False
    for decision in range(1, horizon + 1):
        actions = action_selector(env, info)
        _, _, terminated, truncated, info = env.step(actions)
        record(decision, [list(a) for a in actions])
        if (terminated or truncated) and decision < horizon:
            stopped = True
            break
    return {'status': 'early_terminated' if stopped else 'complete', 'action_count': len(rows) - 1,
            'position_changed': any(row['positions'] != initial_positions.tolist() for row in rows[1:]),
            'endpoint': None if stopped else metric.finish(), 'rows': rows}


def make_env(seed, horizon):
    env = ComponentMapEnv(num_agents=3, obs_mode='local', local_window=33, neighbor_obs='knn', knn_k=8,
                          aux_obs=True, reward_config=reward_preset('v2'), target_coverage=2.0,
                          max_episode_steps=horizon + 1, lidar_radius=5, max_travel_per_decision=5,
                          comm_config=CommConfig(enabled=True, comm_range=6.0), delivery_mode='transport')
    _, info = env.reset(seed=seed)
    env.inject_fault(1, 'actuator')
    return env, info


def source_hashes():
    files = ['scripts/spatial_endpoint_diagnostic.py', 'sim2d/coverage_metrics.py', 'sim2d/component_maps.py',
             'sim2d/comm.py', 'sim2d/faults.py', 'sim2d/kernels.py', 'sim2d/fields.py', 'sim2d/presets.py', 'env.py']
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--horizon', type=int, required=True, choices=range(1, 9))
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    config = {'seed': args.seed, 'horizon': args.horizon, 'num_agents': 3, 'fault_target': 1,
              'fault': 'ACTUATOR_FAILED after native reset', 'comm_range': 6.0, 'delivery_mode': 'transport',
              'target_coverage': 2.0, 'max_episode_steps': args.horizon + 1, 'lidar_radius': 5,
              'max_travel_per_decision': 5, 'reward': 'v2', 'map': 'native synthetic default',
              'policy': 'deterministic farthest valid local goal', 'intervention': 'target forward_enabled only'}
    sources = source_hashes()
    env_on, info_on = make_env(args.seed, args.horizon)
    env_off, info_off = make_env(args.seed, args.horizon)
    before_on, before_off = snapshot(env_on), snapshot(env_off)
    assert_matched(before_on, before_off)
    env_on.set_capability_override(1, forward_enabled=True)
    env_off.set_capability_override(1, forward_enabled=False)
    after_on, after_off = snapshot(env_on), snapshot(env_off)
    assert_matched(before_on, after_on)
    norm_on = json.loads(json.dumps(after_on))
    norm_off = json.loads(json.dumps(after_off))
    # forward_enabled is the fifth capability; verify the only permitted difference.
    assert norm_on['capabilities'][1][4] is True and norm_off['capabilities'][1][4] is False
    norm_off['capabilities'][1][4] = True
    assert_matched(norm_on, norm_off)
    on = run_episode(env_on, info_on, args.horizon, select_actions)
    off = run_episode(env_off, info_off, args.horizon, select_actions)
    result = {'label': 'DIAGNOSTIC, not confirmatory', 'config': config, 'source_sha256': sources,
              'pre_intervention': before_on, 'post_intervention_on': after_on, 'post_intervention_off': after_off,
              'on': on, 'off': off}
    (args.output_dir / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps({'output': str(args.output_dir / 'result.json'), 'on': on['status'], 'off': off['status'],
                      'on_moved': on['position_changed'], 'off_moved': off['position_changed']}))


if __name__ == '__main__':
    main()
