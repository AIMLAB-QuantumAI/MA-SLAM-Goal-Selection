"""TASK-174: aggregate the coordination-rule overlay runs into one summary table.

Reads every ``<label>__<condition>/results.jsonl`` under the campaign root, adds the
official 2026-11-09 benchmark rows and the local_frontier baseline for reference, and
writes ``summary.json`` plus a markdown table on stdout. Read-only over the existing
results; writes only inside the campaign root.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / 'results' / 'active_exploration' / 'posttraining'

REFERENCE = {
    'none': '20261109T132946_841fbeabcd9548e2bbc84d1a0d375b5a',
    'mean_only': '20261109T133412_90b1ce44382147eaa4d65f3d09c2ac7b',
    'random_tilt': '20261109T133611_0c81c120019d4e1eac5b7df277bf1fbd',
    'ensemble_ucb': '20261109T134827_2427ac0184a54cb9b6d34e5a34db979d',
    'local_frontier': '20261105T130651_7563d8f15a2b4dc5a9f59d215fc185bb',
}
ORDER = ['off_legacy', 'off', 'rule_a', 'rule_b', 'rule_ab']


def _rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def _agg(rows):
    n = len(rows)
    steps = sum(r['steps'] for r in rows)
    coll = sum(r['collisions'] for r in rows)
    return {'episodes': n,
            'coverage': sum(r['coverage'] for r in rows) / n,
            'steps': steps / n,
            'reward': sum(r['reward'] for r in rows) / n,
            'collisions': coll / n,
            'collisions_per_decision_pooled': coll / steps,
            'collisions_per_decision_mean': sum(r['collisions'] / r['steps'] for r in rows) / n,
            'terminated': sum(1 for r in rows if r['terminated']),
            'truncated': sum(1 for r in rows if r['truncated'])}


def main(argv=None):
    campaign = Path(argv[0]).resolve() if argv else None
    if campaign is None or not campaign.is_dir():
        raise SystemExit('usage: task174_summarize.py <campaign-root>')
    summary = {'campaign': str(campaign), 'reference': {}, 'overlay': {}, 'per_episode': {}}
    for label, folder in REFERENCE.items():
        rows = _rows(POST / folder / 'results.jsonl')
        summary['reference'][label] = _agg(rows) | {'result_id': folder}
        summary['per_episode'][f'reference:{label}'] = [
            {'seed': r['seed'], 'map_id': r['source_map']['id'], 'steps': r['steps'], 'coverage': r['coverage'],
             'reward': r['reward'], 'collisions': r['collisions'],
             'collisions_per_decision': r['collisions'] / r['steps'], 'terminated': r['terminated']}
            for r in rows]
    for folder in sorted(campaign.iterdir()):
        results = folder / 'results.jsonl'
        if not results.is_file():
            continue
        rows = _rows(results)
        ident = json.loads((folder / 'identity.json').read_text(encoding='utf-8'))
        key = folder.name
        summary['overlay'][key] = _agg(rows) | {'status': ident['status'], 'label': ident['label'],
                                                'condition': ident['condition'],
                                                'coordination': ident['coordination'],
                                                'coord_stats_total': ident.get('coord_stats_total', {})}
        summary['per_episode'][f'overlay:{key}'] = [
            {'seed': r['seed'], 'map_id': r['map_id'], 'steps': r['steps'], 'coverage': r['coverage'],
             'reward': r['reward'], 'collisions': r['collisions'],
             'collisions_per_decision': r['collisions_per_decision'], 'terminated': r['terminated'],
             'coord_stats': r['coord_stats'], 'wall_seconds': r['wall_seconds']}
            for r in rows]
    (campaign / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')

    def line(name, a):
        return (f"| {name} | {a['coverage']:.4f} | {a['steps']:.1f} | {a['reward']:.1f} | {a['collisions']:.1f} | "
                f"{a['collisions_per_decision_pooled']:.2f} | {a['collisions_per_decision_mean']:.2f} | "
                f"{a['terminated']}/{a['episodes']} |")

    print('| run | coverage | decisions | reward | collisions | coll/dec (pooled) | coll/dec (mean) | terminated |')
    print('| --- | --- | --- | --- | --- | --- | --- | --- |')
    for label in ('none', 'mean_only', 'ensemble_ucb', 'random_tilt', 'local_frontier'):
        print(line(f'official {label}', summary['reference'][label]))
    for key in sorted(summary['overlay'], key=lambda k: (k.split('__')[0], ORDER.index(k.split('__')[1]))):
        print(line('overlay ' + key.replace('__', ' / '), summary['overlay'][key]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
