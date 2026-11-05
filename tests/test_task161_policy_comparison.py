import json
import unittest
from unittest.mock import patch

import test_task158_posttraining as fixtures
import task154_posttraining as post


class PolicyComparisonTests(unittest.TestCase):
    setUp = fixtures.AdapterTests.setUp
    tearDown = fixtures.AdapterTests.tearDown

    def test_local_baseline_uses_same_episode_contract_without_neural_inference(self):
        class B(fixtures.Backend):
            def model(self, *args):
                raise AssertionError('baseline must not build a neural model')

            def actions(self, *args):
                raise AssertionError('baseline must not invoke neural inference')

        backend = B(self.cfg)
        with patch.object(post, 'frontier_actions', return_value=[0, 3]) as choose:
            out = post.execute(self.root, enabled=True, policy='local_frontier',
                               seeds=[20000, 20001], backend=backend)
        identity = json.loads((out/'identity.json').read_text())
        self.assertEqual(backend.seen, [20000, 20001])
        self.assertEqual(identity['policy'], 'local_frontier')
        self.assertEqual(identity['evaluation_config']['transport_json'], self.cfg.transport_json)
        self.assertEqual(choose.call_count, 4)
        self.assertEqual(len(choose.call_args.args), 2)
        self.assertIn('action_mask', choose.call_args.args[1])
        self.assertIn('baseline_source_sha256', identity)

    def test_unknown_policy_fails_before_outputs(self):
        with self.assertRaises(ValueError):
            post.execute(self.root, enabled=True, policy='oracle', backend=self.backend)
        self.assertFalse((self.root/'results').exists())

    def test_playback_records_proposed_goals_and_raw_belief_for_scene_diagnostics(self):
        import numpy as np
        out = post.execute(self.root, enabled=True, mode='playback', backend=self.backend)
        data = json.loads((out/'playback.json').read_text())
        self.assertEqual(len(data['goals_xy']), len(data['positions_xy'])-1)
        self.assertEqual(data['goals_xy'][0], [[0, 0], [1, 1]])
        self.assertEqual(len(data['step_collisions']), 2)
        self.assertEqual(len(data['step_invalid_goals']), 2)
        initial = np.load(out/'initial_occupancy.npy', allow_pickle=False)
        final = np.load(out/'final_occupancy.npy', allow_pickle=False)
        self.assertEqual(initial[1, 1], 0)
        self.assertEqual(final[1, 1], 1)

    def test_saved_trace_from_adapter_can_render_scene_cards(self):
        from posttraining_scenes import render_scene_cards
        out = post.execute(self.root, enabled=True, mode='playback', backend=self.backend)
        scenes = render_scene_cards(out, result_root=self.root/'results/active_exploration/posttraining')
        summary = json.loads((scenes/'summary.json').read_text(encoding='utf-8'))
        self.assertEqual(summary['diagnostics']['closest_approach']['status'], 'available')
        self.assertTrue((scenes/'closest_approach.png').is_file())
        self.assertEqual(summary['identity']['checkpoint_sha256'],
                         json.loads((out/'identity.json').read_text())['checkpoint_sha256'])

    def test_best_report_matches_trainers_additive_numpy_close_tolerance(self):
        import training_progress_report as progress
        rows = [dict(update=10, coverage=.9, reward=1.),
                dict(update=20, coverage=.899990995, reward=2.)]
        # train.py uses np.isclose(a,b): atol + rtol*abs(b), not math.isclose's max.
        self.assertEqual(progress._best_eval_row(rows)['update'], 20)
