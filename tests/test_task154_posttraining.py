import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import task154_posttraining as target

class ReadinessTests(unittest.TestCase):
    def test_only_explicit_run_and_no_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); run = root / target.RUN_REL; run.mkdir(parents=True)
            config = b'{"num_agents": 16}'; manifest = b'{}'
            (run / 'training_config.json').write_bytes(config)
            (run / 'map_manifest.json').write_bytes(manifest)
            (run / 'external_run.json').write_text(json.dumps({'config_sha256': hashlib.sha256(config).hexdigest(), 'map_manifest_sha256': hashlib.sha256(manifest).hexdigest()}))
            (run / 'job_state.json').write_text('{"state":"RUNNING"}')
            historical = root / 'checkpoints'; historical.mkdir(); (historical / 'best_masked_ippo_frontier.pth').write_bytes(b'old')
            s = target.status(root)
            self.assertIsNone(s['checkpoints']['best'])
            self.assertTrue(all(x['matches_prepared'] for x in s['identity_hashes'].values()))
            (run / 'training_config.json').write_text('{}')
            self.assertFalse(target.status(root)['identity_hashes']['training_config.json']['matches_prepared'])
    def test_all_execution_is_fail_closed(self):
        for op in ('evaluation', 'playback'):
            for split in ('test_id', 'test_family'):
                with self.assertRaises(RuntimeError): target.require_supported(op, split)
            self.assertTrue(target.require_supported(op, 'validation'))

if __name__ == '__main__': unittest.main()
