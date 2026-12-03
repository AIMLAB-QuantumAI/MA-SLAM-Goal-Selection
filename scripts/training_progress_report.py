"""Read-only live progress snapshot for one prepared IoTJ exploratory training run.

Standard-library only. Never imports a simulator, reads checkpoint contents, or treats a
RUNNING state as proof of a live process. Process inspection is injectable for tests.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import os
from pathlib import Path
import subprocess

RUN_REL = Path('runs/active_exploration/iotj_training/20261104_003150_e6ab2b82d7e2')


def _read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _number(value):
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def read_metric_rows(path):
    """Return complete rows with finite update/coverage/reward; ignore a torn last row."""
    rows = []
    with Path(path).open(encoding='utf-8', newline='') as stream:
        for raw in csv.DictReader(stream):
            # DictReader uses None for a missing trailing field in a torn row.
            if None in raw or any(value is None for value in raw.values()):
                continue
            update = _number(raw.get('update'))
            coverage = _number(raw.get('coverage'))
            reward = _number(raw.get('reward'))
            if raw.get('mode') not in ('train', 'eval') or update is None or coverage is None or reward is None:
                continue
            row = dict(raw)
            row.update(update=int(update) if update.is_integer() else update,
                       coverage=coverage, reward=reward)
            rows.append(row)
    return rows


def _best_eval_row(eval_rows):
    """Mirror the trainer's coverage-first, reward-tiebreak selection rule."""
    best = None
    for row in sorted(eval_rows, key=lambda item: item['update']):
        if best is None or row['coverage'] > best['coverage'] or (
                abs(row['coverage'] - best['coverage']) <= 1e-8 + 1e-5 * abs(best['coverage'])
                and row['reward'] > best['reward']):
            best = row
    return best


def _process_probe(pid):
    """Query a Windows process by PID; return its actual creation time and command line."""
    if os.name != 'nt':
        return None
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return None
    script = ("$p=Get-CimInstance Win32_Process -Filter 'ProcessId = %d'; "
              "if($p){[pscustomobject]@{pid=[int]$p.ProcessId; "
              "creation_time=$p.CreationDate.ToUniversalTime().ToString('o'); "
              "command_line=$p.CommandLine}|ConvertTo-Json -Compress}") % int(pid)
    try:
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                                check=True, capture_output=True, text=True, timeout=8,
                                stdin=subprocess.DEVNULL,
                                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return json.loads(result.stdout) if result.stdout.strip() else None
    except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError):
        return None


def _identity(expected_pid, expected_created, probe, *, run_text, required_token):
    if isinstance(expected_pid, bool) or not isinstance(expected_pid, int) or expected_pid <= 0 or not expected_created or not probe:
        return {'pid': expected_pid, 'live_identity_match': False, 'reason': 'process unavailable'}
    try:
        expected_epoch = float(expected_created)
        actual = dt.datetime.fromisoformat(probe['creation_time'].replace('Z', '+00:00')).timestamp()
        # CIM creation timestamps are available with substantially finer than
        # second precision; keep this tolerance below PID-reuse ambiguity.
        time_matches = abs(actual - expected_epoch) <= 0.02
    except (KeyError, TypeError, ValueError, OverflowError):
        time_matches = False
    command = str(probe.get('command_line') or '')
    matches = (probe.get('pid') == expected_pid and time_matches and
               run_text.casefold() in command.casefold() and required_token.casefold() in command.casefold())
    return {'pid': expected_pid, 'live_identity_match': bool(matches),
            'process_name': Path(str(probe.get('name') or 'python.exe')).name,
            'command_line': command if matches else None}


def collect(root, *, producer_run=None, process_probe=None, now=None):
    """Collect read-only run, process identity, metric history and checkpoint presence."""
    root = Path(root).resolve()
    run = Path(producer_run).resolve() if producer_run is not None else (root / RUN_REL).resolve()
    parent = (root / 'runs' / 'active_exploration' / 'iotj_training').resolve()
    if run.parent != parent:
        raise ValueError('producer must be a direct child of the iotj_training run root')
    state = _read_json(run / 'job_state.json')
    try:
        handle = _read_json(run / 'training_handle.json')
    except (FileNotFoundError, json.JSONDecodeError):
        handle = {}
    probe = _process_probe if process_probe is None else process_probe
    wrapper_pid = handle.get('pid')
    wrapper_probe = probe(wrapper_pid) if isinstance(wrapper_pid, int) and not isinstance(wrapper_pid, bool) and wrapper_pid > 0 else None
    wrapper = _identity(wrapper_pid, handle.get('process_create_time'), wrapper_probe,
                        run_text=str(run), required_token='--worker')
    trainer_record = state.get('trainer') or {}
    trainer_pid = trainer_record.get('pid')
    trainer_probe = probe(trainer_pid) if isinstance(trainer_pid, int) and not isinstance(trainer_pid, bool) and trainer_pid > 0 else None
    trainer = _identity(trainer_record.get('pid'), trainer_record.get('process_create_time'),
                        trainer_probe, run_text=str(run),
                        required_token='train_external_maps.py')
    state_name = state.get('state')
    live = wrapper['live_identity_match'] and trainer['live_identity_match']
    if state_name == 'RUNNING':
        effective = 'RUNNING_VERIFIED' if live else 'RUNNING_UNVERIFIED'
    elif state_name == 'PREPARED' and not wrapper_pid:
        effective = 'PREPARED_UNLAUNCHED'
    else:
        effective = state_name or 'UNKNOWN'

    metric_files = sorted((run / 'runs').glob('*/metrics.csv'))
    if len(metric_files) > 1:
        raise ValueError('expected one producer metrics.csv, found %d' % len(metric_files))
    metric_path = metric_files[0] if metric_files else None
    rows = read_metric_rows(metric_path) if metric_path else []
    train_rows = [row for row in rows if row['mode'] == 'train']
    eval_rows = [row for row in rows if row['mode'] == 'eval']
    key = lambda row: (row['update'],)
    latest_train = max(train_rows, key=key) if train_rows else None
    latest_eval = max(eval_rows, key=key) if eval_rows else None
    best_eval = _best_eval_row(eval_rows)

    checkpoints = {}
    for kind in ('best', 'last'):
        path = run / 'checkpoints' / (kind + '_masked_ippo_frontier.pth')
        # Presence/metadata only. No checkpoint content or weights are read.
        checkpoints[kind] = ({'present': True, 'size_bytes': path.stat().st_size,
                              'modified_at': dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).isoformat()}
                             if path.is_file() else {'present': False, 'size_bytes': None, 'modified_at': None})

    observed = now or dt.datetime.now(dt.timezone.utc)
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=dt.timezone.utc)
    freshness = {'observed_at': observed.isoformat(),
                 'job_state_modified_at': dt.datetime.fromtimestamp((run / 'job_state.json').stat().st_mtime,
                                                                   dt.timezone.utc).isoformat(),
                 'metrics_modified_at': (dt.datetime.fromtimestamp(metric_path.stat().st_mtime, dt.timezone.utc).isoformat()
                                         if metric_path else None)}
    decline_pp = ((best_eval['coverage'] - latest_eval['coverage']) * 100.0
                  if best_eval and latest_eval else None)
    return {'run': str(run), 'state': state_name, 'effective_state': effective,
            'progress': state.get('progress'), 'processes': {'wrapper': wrapper, 'trainer': trainer},
            'freshness': freshness, 'metric_path': str(metric_path) if metric_path else None,
            'latest_train': latest_train, 'latest_eval': latest_eval, 'best_eval': best_eval,
            'eval_history': [{'update': row['update'], 'coverage': row['coverage'], 'reward': row['reward']}
                             for row in sorted(eval_rows, key=key)],
            'best_to_latest_eval_decline_percentage_points': decline_pp,
            'checkpoints': checkpoints,
            'interpretation': ('Training coverage/reward summarize up to the 10 most recent completed training episodes, '
                               'not the current map state; validation uses separate held-out episodes and a distinct '
                               'reward window. Compare them as separate signals and do not infer convergence from this '
                               'short single-run history.')}


def to_markdown(report):
    train, current, best = report['latest_train'], report['latest_eval'], report['best_eval']
    fmt = lambda x, digits=4: 'n/a' if x is None else ('%.*f' % (digits, x))
    completed = _number(train.get('episode_count')) if train else None
    train_window = ('up to the 10 most recent completed training episodes'
                    + (' (%d completed episodes by this update)' % completed if completed is not None else '')
                    if train else 'no completed training metric row')
    eval_gap = ''
    if (report['effective_state'] == 'RUNNING_VERIFIED' and train and current
            and train['update'] > current['update']):
        eval_gap = ('- No validation row at train update {u} is present yet; both producer processes were identity-verified '
                    'at observation time. This gap alone does not establish a hang.\n'.format(u=train['update']))
    lines = [
        '| Observed UTC | State | Latest train | Latest validation | Best validation | Decline from best | Checkpoints |',
        '|---|---|---:|---:|---:|---:|---|',
        '| {at} | {state} | {tr} | {ev} | {be} | {decline} pp | best {best_ckpt}, last {last_ckpt} |'.format(
            at=report['freshness']['observed_at'], state=report['effective_state'],
            tr=('upd {u}: {c:.2%}, reward {r:.2f}'.format(u=train['update'], c=train['coverage'], r=train['reward']) if train else 'n/a'),
            ev=('upd {u}: {c:.2%}, reward {r:.2f}'.format(u=current['update'], c=current['coverage'], r=current['reward']) if current else 'n/a'),
            be=('upd {u}: {c:.2%}, reward {r:.2f}'.format(u=best['update'], c=best['coverage'], r=best['reward']) if best else 'n/a'),
            decline=fmt(report['best_to_latest_eval_decline_percentage_points'], 2),
            best_ckpt='present' if report['checkpoints']['best']['present'] else 'absent',
            last_ckpt='present' if report['checkpoints']['last']['present'] else 'absent'),
        '',
        '- Process identity: wrapper PID {w} {ws}; trainer PID {t} {ts}.'.format(
            w=report['processes']['wrapper']['pid'], ws='verified' if report['processes']['wrapper']['live_identity_match'] else 'unverified',
            t=report['processes']['trainer']['pid'], ts='verified' if report['processes']['trainer']['live_identity_match'] else 'unverified'),
        eval_gap.rstrip(),
        '- Train coverage/reward summarize {window}; they are not the current map state. Validation uses separate held-out episodes. Latest validation coverage is {d} percentage points below its recorded best. This short single-run history does not establish convergence.'.format(window=train_window, d=fmt(report['best_to_latest_eval_decline_percentage_points'], 2)),
        '- Checkpoint metadata only: presence and file size were inspected. No weights were read, and no evaluation or playback was run.',
        '', '| Validation history | Coverage | Reward |', '|---:|---:|---:|']
    lines.extend('| {update} | {coverage:.2%} | {reward:.2f} |'.format(**row) for row in report['eval_history'])
    return '\n'.join(lines)
