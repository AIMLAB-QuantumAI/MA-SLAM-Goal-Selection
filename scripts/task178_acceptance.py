"""TASK-178 acceptance tests for the held-out evaluator (preregistration section 8.2).

Runs the five tests gate 2 requires and writes one evidence folder. Scope limits of this run,
on purpose: tests 1, 3, 4 and 5 use validation maps only, and test 2 selects held-out records
but runs no episode on them, so the sealed split is not opened (gates 1 and 3 are not finished
and the preregistration opens the held-out split once, after all three gates).

    1 official reproduction  B0 and A1 on validation seeds 20000-20002 must reproduce the
                             2026-11-09 benchmark decisions, coverage, reward and rejected moves
                             to the last decimal.
    2 split-leakage refusal  a held-out record on a train/validation side is refused, a record
                             whose own split differs from the declared role is refused, the
                             sealed roles stay locked without the frozen protocol, and the
                             held-out selection shares no map id or SHA-256 with validation.
    3 pair identity          one selection seed gives the same map id, map SHA-256 and spawn
                             seed in every condition and for every producer.
    4 transport active       the borrowed kwargs keep delivery_mode='transport' and the resolved
                             TransportConfig, and the end-of-episode transport metrics are
                             non-empty.
    5 unit conversion        on a 0.4 m/cell map the realized values are lidar_radius=15,
                             max_travel_per_decision=5, comm_range=50.0 cells, equal to the
                             official ComponentMapEnv probe.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import numpy as np

from scripts import task178_heldout_eval as ev

PRODUCERS = {
    'none': ROOT / 'runs/active_exploration/iotj_training/20261109_141441_c9541bd60806',
    'ensemble_ucb': ROOT / 'runs/active_exploration/iotj_training/20261109_174744_ca8dc52badef',
}
# 2026-11-09 official benchmark folders named by the preregistration section 1.1 and 8.2.
OFFICIAL = {
    'B0': ROOT / 'results/active_exploration/posttraining/20261109T132946_841fbeabcd9548e2bbc84d1a0d375b5a',
    'A1': ROOT / 'results/active_exploration/posttraining/20261109T134827_2427ac0184a54cb9b6d34e5a34db979d',
}
OFFICIAL_MECHANISM = {'B0': 'none', 'A1': 'ensemble_ucb'}
VALIDATION_SEEDS = (20000, 20001, 20002)


def read_rows(folder):
    return [json.loads(line) for line in (Path(folder) / 'results.jsonl').read_text(encoding='utf-8').splitlines()]


def test_1_official_reproduction(out, seeds=VALIDATION_SEEDS):
    """B0 and A1 on validation, compared field by field with the official results."""
    detail = {}
    for condition in ('B0', 'A1'):
        folder = out / f'test1_{condition}'
        ev.run_condition(folder, PRODUCERS[OFFICIAL_MECHANISM[condition]], condition, 'validation', list(seeds),
                         label=f'test1_{condition}', max_steps=None)
        got = {r['seed']: r for r in read_rows(folder)}
        want = {r['seed']: r for r in read_rows(OFFICIAL[condition])}
        per_seed, ok = [], True
        for seed in seeds:
            g, w = got[seed], want[seed]
            entry = {'seed': seed, 'official_map': w['source_map']['id'], 'replay_map': g['map_id'],
                     'map_match': w['source_map']['id'] == g['map_id'],
                     'map_sha256_match': w['source_map']['sha256'] == g['map_sha256']}
            for key in ('steps', 'coverage', 'reward', 'collisions', 'invalid_goals'):
                entry[key] = {'official': repr(w[key]), 'replay': repr(g[key]), 'equal': w[key] == g[key]}
            ok = ok and all(entry[k]['equal'] for k in ('steps', 'coverage', 'reward', 'collisions', 'invalid_goals'))
            ok = ok and entry['map_match'] and entry['map_sha256_match']
            per_seed.append(entry)
        official_stats = json.loads((OFFICIAL[condition] / 'identity.json').read_text(encoding='utf-8'))['statistics']
        replay_stats = json.loads((folder / 'identity.json').read_text(encoding='utf-8'))['statistics']
        means = {key: {'official': repr(official_stats[key]), 'replay': repr(replay_stats[key]),
                       'equal': official_stats[key] == replay_stats[key]}
                 for key in ('steps', 'coverage', 'reward', 'collisions', 'invalid_goals')}
        ok = ok and all(v['equal'] for v in means.values())
        detail[condition] = {'folder': str(folder), 'official': str(OFFICIAL[condition]),
                             'per_seed': per_seed, 'three_seed_means': means, 'verdict': 'PASS' if ok else 'FAIL'}
    verdict = 'PASS' if all(v['verdict'] == 'PASS' for v in detail.values()) else 'FAIL'
    return {'name': 'official reproduction', 'verdict': verdict, 'detail': detail}


def test_2_split_leakage(out):
    """Four refusals plus the id/SHA-256 disjointness of the held-out selection."""
    from sim2d.external_maps import build_map_plan
    from sim2d.scale_suite import heldout_records

    checks = []

    def record(name, expectation, fn):
        try:
            fn()
            checks.append({'check': name, 'expected': expectation, 'raised': None, 'verdict': 'FAIL'})
        except BaseException as exc:
            text = f'{type(exc).__name__}: {exc}'
            hit = expectation.lower() in text.lower()
            checks.append({'check': name, 'expected': expectation, 'raised': text,
                           'verdict': 'PASS' if hit else 'FAIL'})

    plan = json.loads((PRODUCERS['none'] / 'map_manifest.json').read_text(encoding='utf-8'))
    root = Path(plan['map_root'])
    heldout = heldout_records(root, 16, 'density_matched', 'test_id')
    validation_ids = [r['id'] for r in plan['validation']]

    # (a) the frozen manifest builder must refuse a held-out map on a manifest side.
    record('build_map_plan puts a test_id map on the validation side', 'split leakage',
           lambda: build_map_plan(map_root=root, catalog_path=root / 'catalog.json',
                                  train_ids=[r['id'] for r in plan['train']],
                                  validation_paths=[heldout[0]['path']],
                                  spawn_clearance_cells=plan['spawn_clearance_cells'], num_agents=16))
    # (b) the same on the train side.
    record('build_map_plan puts a test_id map on the train side', 'split leakage',
           lambda: build_map_plan(map_root=root, catalog_path=root / 'catalog.json',
                                  train_paths=[heldout[0]['path']], validation_ids=validation_ids,
                                  spawn_clearance_cells=plan['spawn_clearance_cells'], num_agents=16))
    # (c) a record whose own split differs from the declared role is refused before any map is read.
    record('HeldoutEpisodeMapEnv declares test_id but is given validation records',
           "declares split 'validation', not the requested role 'test_id'",
           lambda: ev._heldout_env_class()(PRODUCERS['none'] / 'map_manifest.json', 'test_id',
                                           [dict(r) for r in plan['validation']], {}))
    # (d) the declared role of the resolved records is cross-checked against the producer sides.
    tampered = dict(plan, validation=list(plan['validation']) + [dict(heldout[0], split='validation')])
    record('resolve_records sees a test_id map injected into the producer validation side', 'split leakage',
           lambda: ev.resolve_records('test_id', tampered, agents=16, track='density_matched'))
    # (e) the sealed roles stay locked without the frozen protocol.json, and with one that is not clean.
    record('test_id without --protocol', 'BLOCKED',
           lambda: ev.require_heldout_unlock('test_id', None))
    stale = out / 'test2_unclean_protocol.json'
    stale.write_text(json.dumps({'preregistration_sha256': ev.sha256_file(ev.PREREGISTRATION),
                                 'gates': {'gate_1_training': 'PASS', 'gate_2_evaluator': 'PASS',
                                           'gate_3_precalibration': 'NOT_RUN'},
                                 'heldout_unlocked': True}, indent=2), encoding='utf-8')
    record('test_id with gate 3 not passed', 'BLOCKED',
           lambda: ev.require_heldout_unlock('test_id', stale))
    wrong = out / 'test2_wrong_preregistration.json'
    wrong.write_text(json.dumps({'preregistration_sha256': '0' * 64,
                                 'gates': {k: 'PASS' for k in ev.GATE_KEYS},
                                 'heldout_unlocked': True}, indent=2), encoding='utf-8')
    record('test_id with a protocol that freezes another document', 'BLOCKED',
           lambda: ev.require_heldout_unlock('test_id', wrong))

    # Selection without execution: the held-out records are resolved and checked, no episode is run.
    selections = {}
    for role, agents in (('test_id', 16), ('test_family', 16), ('test_industrial_sim', 16)):
        folder = out / f'test2_select_{role}'
        ev.run_condition(folder, PRODUCERS['ensemble_ucb'], 'P', role, [30000], agents=agents,
                         select_only=True, label=f'select_{role}')
        ident = json.loads((folder / 'identity.json').read_text(encoding='utf-8'))
        selections[role] = {'folder': str(folder), 'status': ident['status'],
                            'ids': ident['record_selection']['ids'],
                            'sha256': ident['record_selection']['sha256'],
                            'episodes_run': (folder / 'results.jsonl').exists(),
                            'preflight': ident['record_preflight']}

    validation_sha = {r['sha256'] for r in plan['validation']}
    train_sha = {r['sha256'] for r in plan['train']}
    purity = []
    for role, data in selections.items():
        shared_id = sorted(set(data['ids']) & set(validation_ids))
        shared_sha = sorted(set(data['sha256']) & (validation_sha | train_sha))
        purity.append({'role': role, 'ids': data['ids'],
                       'shared_ids_with_validation': shared_id, 'shared_sha256_with_producer': shared_sha,
                       'episode_results_written': data['episodes_run'],
                       'verdict': 'PASS' if not shared_id and not shared_sha and not data['episodes_run'] else 'FAIL'})

    verdict = 'PASS' if all(c['verdict'] == 'PASS' for c in checks) and all(p['verdict'] == 'PASS' for p in purity) \
        else 'FAIL'
    return {'name': 'split-leakage refusal', 'verdict': verdict,
            'detail': {'refusals': checks, 'selection_without_execution': selections, 'map_purity': purity,
                       'producer_validation_ids': validation_ids}}


def test_3_pair_identity(out, seeds=VALIDATION_SEEDS):
    """Every condition and every available producer must realize the same pair per selection seed."""
    probes = []
    for condition, spec in ev.CONDITIONS.items():
        producers = [PRODUCERS[spec.mechanism]] if spec.mechanism else sorted(PRODUCERS.values())
        for producer in producers:
            probes.extend(ev.selection_probe(producer, condition, 'validation', list(seeds)))
    grouped = {}
    for probe in probes:
        grouped.setdefault(probe['selection_seed'], []).append(probe)
    rows, ok = [], True
    for seed, group in sorted(grouped.items()):
        keys = {(g['map_id'], g['map_sha256'], g['spawn_seed']) for g in group}
        rows.append({'selection_seed': seed, 'observations': len(group),
                     'distinct_map_id_sha256_spawn': sorted(keys),
                     'conditions': sorted({g['condition'] for g in group}),
                     'producers': sorted({g['producer'] for g in group}),
                     'verdict': 'PASS' if len(keys) == 1 else 'FAIL'})
        ok = ok and len(keys) == 1
    # Supplementary, arithmetic only: the section 4.3 convention applied to the sealed roles.
    # No map is loaded, no environment is built and no episode is run here.
    from sim2d.scale_suite import heldout_records
    plan = json.loads((PRODUCERS['none'] / 'map_manifest.json').read_text(encoding='utf-8'))
    predicted = {}
    for role, selection_seeds in (('test_id', range(30000, 30030)), ('test_family', range(31000, 31010)),
                                  ('test_industrial_sim', range(32001, 32010))):
        records = heldout_records(Path(plan['map_root']), 16, 'density_matched', role)
        predicted[role] = [{'selection_seed': s, 'map_index': s % len(records),
                            'map_id': records[s % len(records)]['id'],
                            'spawn_seed': int(np.random.default_rng(s).integers(0, 2 ** 31 - 1))}
                           for s in selection_seeds]
    return {'name': 'pair identity', 'verdict': 'PASS' if ok else 'FAIL',
            'detail': {'validation_observations': rows, 'probes': probes,
                       'predicted_heldout_pairs_no_episode': predicted}}


def test_4_transport_active(out, test1):
    """The borrowed kwargs and the end-of-episode transport counters."""
    rows = []
    for condition, data in test1['detail'].items():
        ident = json.loads((Path(data['folder']) / 'identity.json').read_text(encoding='utf-8'))
        probe = ident['official_env_probe']
        for row in read_rows(data['folder']):
            transport = row['information'].get('transport') or {}
            entry = {'condition': condition, 'seed': row['seed'],
                     'config_delivery_mode': ident['evaluation_config']['delivery_mode'],
                     'borrowed_transport_config_present': probe['transport_config'] is not None,
                     'runtime_delivery_mode': ident['runtime_probe'][str(row['seed'])]['delivery_mode'],
                     'episode_delivery_mode': row['information'].get('delivery_mode'),
                     'transport_metrics_present': bool(transport),
                     'bytes_generated': transport.get('bytes_generated'),
                     'bytes_delivered_unique': transport.get('bytes_delivered_unique'),
                     'radio_active_ticks': transport.get('radio_active_ticks'),
                     'retry_count': transport.get('retry_count')}
            entry['verdict'] = 'PASS' if (entry['config_delivery_mode'] == 'transport'
                                          and entry['borrowed_transport_config_present']
                                          and entry['runtime_delivery_mode'] == 'transport'
                                          and entry['episode_delivery_mode'] == 'transport'
                                          and entry['transport_metrics_present']
                                          and (entry['bytes_generated'] or 0) > 0) else 'FAIL'
            rows.append(entry)
    verdict = 'PASS' if rows and all(r['verdict'] == 'PASS' for r in rows) else 'FAIL'
    return {'name': 'transport active', 'verdict': verdict, 'detail': {'episodes': rows}}


def test_5_unit_conversion(out, test1):
    """Realized cell ranges against the official ComponentMapEnv probe on a 0.4 m/cell map."""
    expected = {'lidar_radius': 15, 'max_travel_per_decision': 5, 'comm_range_cells': 50.0}
    rows = []
    for condition, data in test1['detail'].items():
        ident = json.loads((Path(data['folder']) / 'identity.json').read_text(encoding='utf-8'))
        official = ident['official_env_probe']
        for seed, probe in ident['runtime_probe'].items():
            entry = {'condition': condition, 'seed': int(seed), 'map_id': probe['map_id'],
                     'resolution_m_per_cell': probe['resolution_m_per_cell'],
                     'realized': {k: probe[k] for k in expected},
                     'official_component_map_env': {k: official[k] for k in expected},
                     'expected': expected,
                     'overlay_env_class': probe['env_class'], 'official_env_class': official['env_class']}
            entry['verdict'] = 'PASS' if (entry['realized'] == expected
                                          and entry['official_component_map_env'] == expected
                                          and probe['resolution_m_per_cell'] == 0.4) else 'FAIL'
            rows.append(entry)
    verdict = 'PASS' if rows and all(r['verdict'] == 'PASS' for r in rows) else 'FAIL'
    return {'name': 'unit conversion', 'verdict': verdict,
            'detail': {'episodes': rows,
                       'conversion': 'sensor 6.0 m / 0.4 = 15 cells (ceil), travel 2.0 m / 0.4 = 5 cells '
                                     '(floor), comm 20.0 m / 0.4 = 50.0 cells '
                                     '(sim2d/research_environments.map_environment_kwargs)'}}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    out = Path(argv[0]).resolve() if argv else (ROOT / 'results/active_exploration/posttraining'
                                                / ('TASK178_acceptance_' + datetime.now(timezone.utc)
                                                   .strftime('%Y%m%dT%H%M%S')))
    allowed = (ROOT / 'results' / 'active_exploration' / 'posttraining').resolve()
    if not out.is_relative_to(allowed):
        raise ValueError(f'output must live under {allowed}')
    out.mkdir(parents=True, exist_ok=True)
    summary = {'task': 'TASK-178', 'started': datetime.now(timezone.utc).isoformat(),
               'preregistration': str(ev.PREREGISTRATION),
               'preregistration_sha256': ev.sha256_file(ev.PREREGISTRATION),
               'evaluator': str(ROOT / 'scripts/task178_heldout_eval.py'),
               'evaluator_sha256': ev.sha256_file(ROOT / 'scripts/task178_heldout_eval.py'),
               'driver_sha256': ev.sha256_file(Path(__file__)),
               'scope': 'tests 1, 3, 4, 5 on validation maps only; test 2 selects held-out records '
                        'without running any episode; the held-out split is not opened',
               'producers': {k: str(v) for k, v in PRODUCERS.items()},
               'tests': {}}

    def store(key, result):
        summary['tests'][key] = result
        (out / 'acceptance.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str),
                                             encoding='utf-8')
        print(f'[{key}] {result["name"]}: {result["verdict"]}', flush=True)

    store('test_2_split_leakage', test_2_split_leakage(out))
    store('test_3_pair_identity', test_3_pair_identity(out))
    test1 = test_1_official_reproduction(out)
    store('test_1_official_reproduction', test1)
    store('test_4_transport_active', test_4_transport_active(out, test1))
    store('test_5_unit_conversion', test_5_unit_conversion(out, test1))
    summary['finished'] = datetime.now(timezone.utc).isoformat()
    summary['gate_2'] = 'PASS' if all(t['verdict'] == 'PASS' for t in summary['tests'].values()) else 'FAIL'
    (out / 'acceptance.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str),
                                         encoding='utf-8')
    print('gate 2:', summary['gate_2'], '->', out, flush=True)
    return 0 if summary['gate_2'] == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
