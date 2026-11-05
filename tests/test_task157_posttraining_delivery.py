"""Integration regressions found while reviewing the new notebook adapter."""
import json
import unittest

import test_task158_posttraining as fixtures
import task154_posttraining as post

Backend, Env = fixtures.Backend, fixtures.Env


class DeliveryTests(unittest.TestCase):
    setUp = fixtures.AdapterTests.setUp
    tearDown = fixtures.AdapterTests.tearDown

    def test_close_failure_is_persisted_as_failed(self):
        class BrokenClose(Env):
            def close(self):
                raise RuntimeError('close failed')

        class B(Backend):
            def make_env(self, cfg, episode_log):
                return BrokenClose(self.seen)

        with self.assertRaisesRegex(RuntimeError, 'close failed'):
            post.execute(self.root, enabled=True, backend=B(self.cfg))
        identities = list((self.root/'results/active_exploration/posttraining').glob('*/identity.json'))
        self.assertEqual(len(identities), 1)
        identity = json.loads(identities[0].read_text())
        self.assertEqual(identity['status'], 'FAILED')
        self.assertIn('close failed', identity['close_error'])

    def test_available_information_and_transport_are_retained(self):
        class InformationEnv(Env):
            def step(self, actions):
                obs, rewards, terminated, truncated, info = super().step(actions)
                info.update(coverage_largest=.25, coverage_best=.3, num_components=2,
                            delivery_mode='transport', transport={'delivered_bytes':32})
                return obs, rewards, terminated, truncated, info

        class B(Backend):
            def make_env(self, cfg, episode_log):
                return InformationEnv(self.seen)

        out = post.execute(self.root, enabled=True, backend=B(self.cfg), mode='playback')
        result = json.loads((out/'results.jsonl').read_text())
        self.assertEqual(result['information']['coverage_largest'], .25)
        self.assertEqual(result['information']['transport']['delivered_bytes'], 32)
        playback = json.loads((out/'playback.json').read_text())
        self.assertEqual(len(playback['information']), result['steps']+1)

    def test_movie_cannot_write_into_another_training_run(self):
        target = self.run.parent/'other_producer'/'movie'
        with self.assertRaises(ValueError):
            post.execute(self.root, enabled=True, mode='playback', movie_root=target,
                         backend=self.backend)
        self.assertFalse(target.exists())

    def test_playback_does_not_replace_notebook_plot_backend(self):
        import matplotlib
        original = matplotlib.get_backend()
        try:
            matplotlib.use('svg')
            post.execute(self.root, enabled=True, mode='playback', backend=self.backend)
            self.assertEqual(matplotlib.get_backend(), 'svg')
        finally:
            matplotlib.use(original)
