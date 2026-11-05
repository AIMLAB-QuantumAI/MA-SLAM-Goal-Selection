import csv
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import training_progress_report as report


class TrainingProgressReportTests(unittest.TestCase):
    def test_torn_and_nonfinite_rows_are_ignored_and_best_eval_uses_trainer_tiebreak(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'metrics.csv'
            path.write_text(
                'mode,update,coverage,reward,extra\n'
                'eval,10,0.900001,3,complete\n'
                'eval,20,0.9,4,complete\n'
                'eval,30,NaN,5,complete\n'
                'eval,35,0.7,6\n'  # torn after required fields, before trailing column
                'train,40,0.9,7,\n', encoding='utf-8')
            rows = report.read_metric_rows(path)
        self.assertEqual([row['update'] for row in rows], [10, 20, 40])
        self.assertEqual(report._best_eval_row([row for row in rows if row['mode'] == 'eval'])['update'], 20)

    def test_running_state_with_stale_process_identity_is_not_verified_live(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / report.RUN_REL
            (run / 'runs' / 'seed').mkdir(parents=True)
            (run / 'checkpoints').mkdir()
            (run / 'job_state.json').write_text(json.dumps({
                'state': 'RUNNING', 'pid': 12,
                'trainer': {'pid': 13, 'process_create_time': 1000},
                'progress': {'train': None, 'eval': None}}), encoding='utf-8')
            (run / 'training_handle.json').write_text(json.dumps({
                'pid': 12, 'process_create_time': 1000}), encoding='utf-8')
            (run / 'runs' / 'seed' / 'metrics.csv').write_text(
                'mode,update,coverage,reward\n', encoding='utf-8')
            probes = {12: {'pid': 12, 'creation_time': '2001-01-01T00:00:00+00:00',
                           'command_line': 'python --worker ' + str(run)},
                      13: {'pid': 13, 'creation_time': '2001-01-01T00:00:00+00:00',
                           'command_line': 'python train_external_maps.py ' + str(run)}}
            state = report.collect(root, producer_run=run, process_probe=lambda pid: probes.get(pid),
                                   now=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc))
        self.assertEqual(state['effective_state'], 'RUNNING_UNVERIFIED')
        self.assertFalse(state['processes']['wrapper']['live_identity_match'])
        self.assertFalse(state['processes']['trainer']['live_identity_match'])

    def test_prepared_run_without_handle_does_not_probe_invalid_pid(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            run = root / report.RUN_REL
            (run / 'runs' / 'seed').mkdir(parents=True)
            (run / 'checkpoints').mkdir()
            (run / 'job_state.json').write_text(json.dumps({'state': 'PREPARED'}), encoding='utf-8')
            (run / 'runs' / 'seed' / 'metrics.csv').write_text(
                'mode,update,coverage,reward\n', encoding='utf-8')
            def unexpected_probe(pid):
                raise AssertionError('invalid or missing PID must not be probed')
            state = report.collect(root, producer_run=run, process_probe=unexpected_probe)
        self.assertEqual(state['effective_state'], 'PREPARED_UNLAUNCHED')
        self.assertFalse(state['processes']['wrapper']['live_identity_match'])

    @unittest.skipUnless(os.name == 'nt', 'PowerShell process probe is Windows-specific')
    def test_process_probe_hides_console_and_redirects_stdin(self):
        completed = mock.Mock(stdout='{"pid":7}', returncode=0)
        with mock.patch.object(report.subprocess, 'run', return_value=completed) as run:
            self.assertEqual(report._process_probe(7), {'pid': 7})
        kwargs = run.call_args.kwargs
        self.assertEqual(kwargs['stdin'], report.subprocess.DEVNULL)
        self.assertEqual(kwargs['creationflags'], getattr(report.subprocess, 'CREATE_NO_WINDOW', 0))


if __name__ == '__main__':
    unittest.main()
