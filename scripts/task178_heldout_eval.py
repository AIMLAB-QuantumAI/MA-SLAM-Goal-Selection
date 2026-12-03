"""TASK-178: held-out split evaluator for the TMC confirmatory pass.

This is gate 2 of ``docs/research/proposal/20261110_tmc_confirmatory_preregistration.md``
(section 8.2). It implements the evaluator the preregistration identified as missing and
nothing else: it does not start the confirmatory pass, and the held-out roles stay locked
behind the frozen ``protocol.json`` of section 8.4 (``require_heldout_unlock``).

Why a new driver exists
-----------------------
``scripts/task154_posttraining.py`` refuses every split except ``validation``
(``require_supported`` and the argument check of ``execute``), and
``sim2d/external_maps.read_map_plan`` only builds a ``train``/``validation`` plan, rejecting
maps of any other split as split leakage. Both are audited frozen paths (TASK-162, TASK-169
to TASK-173), so neither is edited here. This driver imports them read-only, borrows the
official keyword arguments, and selects the held-out records with
``sim2d.scale_suite.heldout_records`` instead of a manifest side.

How the official configuration is preserved
-------------------------------------------
Exactly as TASK-174 section 2.1 and 2.2. ``train.make_env`` builds the official
``EpisodeMapEnv`` and this driver reuses *its own* stored ``_kwargs`` (which already carry
``delivery_mode='transport'`` and the resolved ``TransportConfig``) plus its metre fields;
no constructor argument is retyped by hand, so the ``instant`` fallback of TASK-163 section 8
cannot happen. ``HeldoutEpisodeMapEnv`` subclasses ``EpisodeMapEnv`` and changes two things
only: the inner environment is ``sim2d.coordination.CoordinatedEnv`` (so the evaluation-time
rules can be switched on), and the records come from the declared held-out role instead of a
manifest side. Map selection, the spawn-seed stream and the metre->cell conversion through
``sim2d.research_environments.map_environment_kwargs`` are the inherited code, unchanged.

The seven preregistered conditions (section 3)
----------------------------------------------
``B0``  ``none`` checkpoint,          greedy argmax,  rules off, ``legacy_motion=True``
``P``   ``ensemble_ucb`` checkpoint,   greedy argmax,  rules A and B
``A1``  ``ensemble_ucb`` checkpoint,   greedy argmax,  rules off, ``legacy_motion=True``
``A2``  ``none`` checkpoint,           greedy argmax,  rules A and B
``A3``  ``none`` checkpoint,           temperature-1 softmax sampling, rules A and B
``A4``  ``ensemble_ucb`` checkpoint,   temperature-1 softmax sampling, rules A and B
``R1``  no checkpoint: ``scripts/posttraining_frontier`` local-frontier heuristic, rules off

Each condition fixes (a) which producer's ``exploration_mechanism`` its checkpoint must come
from -- verified against the producer's own validated config, (b) how the action is read, and
(c) the coordination setting. Rule A's re-selection is the same trained policy's greedy argmax
over the restricted mask (TASK-174 section 2.3), never the information-gain heuristic.
``coordination_config`` rejects the combination the preregistration forbids (both rules off
with the coordinated motion loop, i.e. ``legacy_motion=False``). The sampling conditions seed
the read RNG with the episode's selection seed and draw once per pair.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import sys
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PREREGISTRATION = ROOT / 'docs' / 'research' / 'proposal' / '20261110_tmc_confirmatory_preregistration.md'
ROLES = ('validation', 'test_id', 'test_family', 'test_industrial_sim')
HELDOUT_ROLES = ('test_id', 'test_family', 'test_industrial_sim')
GATE_KEYS = ('gate_1_training', 'gate_2_evaluator', 'gate_3_precalibration')

# Section 3: CoordinationConfig(goal_yield=True, passage_priority=True, yield_radius=5.0) and
# the class defaults for everything else; rules off keeps the unchanged base motion loop.
RULES_AB = dict(goal_yield=True, passage_priority=True, yield_radius=5.0)
RULES_OFF = dict(goal_yield=False, passage_priority=False, legacy_motion=True)


@dataclass(frozen=True)
class Condition:
    mechanism: Optional[str]   # required producer exploration_mechanism; None = non-learned
    read: str                  # 'greedy' | 'sample' | 'local_frontier'
    rules: dict                # CoordinationConfig keyword arguments
    role: str                  # what the condition is for, per section 3


CONDITIONS = {
    'B0': Condition('none', 'greedy', RULES_OFF, 'primary comparison baseline'),
    'P': Condition('ensemble_ucb', 'greedy', RULES_AB, 'proposed configuration, primary'),
    'A1': Condition('ensemble_ucb', 'greedy', RULES_OFF, 'secondary: training-time mechanism alone'),
    'A2': Condition('none', 'greedy', RULES_AB, 'secondary: rules alone / strengthened baseline 1'),
    'A3': Condition('none', 'sample', RULES_AB, 'secondary: strengthened baseline 2'),
    'A4': Condition('ensemble_ucb', 'sample', RULES_AB, 'secondary: read-mode symmetry'),
    'R1': Condition(None, 'local_frontier', RULES_OFF, 'reference, not a hypothesis test'),
}


def sha256_file(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def coordination_config(spec: dict):
    """``CoordinationConfig`` for a condition, rejecting the setting section 3 forbids."""
    from sim2d.coordination import CoordinationConfig
    coord = CoordinationConfig(**spec)
    if not coord.goal_yield and not coord.passage_priority and not coord.legacy_motion:
        raise ValueError('preregistration section 3 forbids both rules off with the coordinated '
                         'motion loop (legacy_motion=False): TASK-174 section 4 measured three of '
                         'six episodes censored and three times the interference load')
    return coord


def _heldout_env_class():
    from sim2d.coordination import CoordinatedEnv
    from sim2d.external_maps import EpisodeMapEnv, load_external_map

    class HeldoutEpisodeMapEnv(EpisodeMapEnv):
        """``EpisodeMapEnv`` over an explicitly supplied role, with ``CoordinatedEnv`` inside.

        Two overrides only.

        ``_plan`` is a property, so the inherited ``self._records = self._plan[split]`` resolves
        the declared held-out role (``read_map_plan`` only knows ``train``/``validation``) without
        the manifest being rewritten and without a map of another split ever entering the plan.

        ``_construct`` builds ``CoordinatedEnv`` where the parent builds ``make_variant_env``.
        The ``map_environment_kwargs`` call before it, the per-seed map selection and the
        spawn-seed stream are inherited unchanged, so the realized sensor/travel/comm cell
        ranges and the transport delivery mode of the producer configuration are preserved.
        """

        def __init__(self, manifest, role, records, env_kwargs, *, coordination=None, **kwargs):
            if role not in ROLES:
                raise ValueError(f'role must be one of {ROLES}')
            if not records:
                raise ValueError('no records supplied for the declared role')
            for record in records:
                if record.get('split') != role:
                    raise ValueError(f'record {record.get("id")} declares split '
                                     f'{record.get("split")!r}, not the requested role {role!r}')
            self._role = role
            self._injected = [dict(r) for r in records]
            self._coordination = coordination
            self._reselect_fn = None
            self.last_reset = None
            super().__init__(manifest, role, env_kwargs, **kwargs)

        @property
        def _plan(self):
            return dict(self._plan_raw, **{self._role: self._injected})

        @_plan.setter
        def _plan(self, value):
            self._plan_raw = dict(value)

        def _construct(self, record):
            from sim2d.research_environments import map_environment_kwargs
            loaded = load_external_map(record['path'], expected_sha256=record['sha256'], metadata=record,
                                       spawn_clearance_cells=self._plan['spawn_clearance_cells'])
            kwargs = map_environment_kwargs(self._kwargs, loaded.metadata, self._comm_range_m,
                                            allow_inferred=self._allow_inferred,
                                            sensor_range_m=self._sensor_range_m,
                                            travel_distance_m=self._travel_distance_m)
            result = CoordinatedEnv(map_source=loaded, coordination=self._coordination, **kwargs)
            result.reselect_fn = self._reselect_fn
            result.map_report.update(
                env_variant=self._variant, comm_range_m=self._comm_range_m,
                sensor_range_m=self._sensor_range_m, travel_distance_m=self._travel_distance_m,
                realized_sensor_cells=result.lidar_radius,
                realized_travel_cells=result.max_travel_per_decision,
                comm_range_cells=kwargs['comm_config'].comm_range if kwargs.get('comm_config') else None,
                communication=('finite simulated map transport; binary range and optional LOS; '
                               'failure knowledge shared instantly'
                               if self._kwargs.get('delivery_mode') == 'transport' else
                               'instant lossless component union; no packet/latency model'))
            return result

        def reset(self, seed=None, options=None):
            """Section 4.3 selection: map index ``seed % len(records)``, spawn seed the first draw
            of ``default_rng(seed)``.

            That is literally the parent's deterministic branch, but the parent gates it on
            ``_split == 'validation'``; otherwise it would draw a random index and shift the spawn
            stream. The role is therefore swapped only across the ``super()`` call, so the
            selection arithmetic stays the inherited code, and ``_log`` restores the declared role.
            """
            role, self._split = self._split, 'validation'
            try:
                return super().reset(seed=seed, options=options)
            finally:
                self._split = role

        def _log(self, entry):
            if 'role' in entry:
                entry = dict(entry, role=self._role)
            if entry.get('event') == 'reset':
                self.last_reset = dict(entry)
            super()._log(entry)

        def set_reselect_fn(self, fn):
            self._reselect_fn = fn
            self._inner.reselect_fn = fn

    return HeldoutEpisodeMapEnv


def _compact(value):
    """Keep the reported information fields readable: a long per-packet list becomes count/mean/max."""
    if isinstance(value, dict):
        return {k: _compact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        numbers = [float(v) for v in value if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if len(numbers) != len(value):
            return value
        return {'count': len(numbers), 'mean': (sum(numbers) / len(numbers)) if numbers else 0.0,
                'max': max(numbers) if numbers else 0.0}
    return value


BEST_CHECKPOINT = 'best_masked_ippo_frontier.pth'
# Axis E (AUDIT-184, pre-registration Appendix C): scripts/axis_e_trainer.py wraps train.evaluate in the
# trainer process and writes eval_uNNNN_masked_ippo_frontier.pth at every evaluation; train.py itself is
# sealed and unchanged. Only these two shapes are accepted, so a caller cannot point the evaluator at an
# arbitrary file inside the producer's checkpoints directory.
_CHECKPOINT_NAME = re.compile(r'^(best|eval_u\d{4})_masked_ippo_frontier\.pth$')


def checkpoint_kind(checkpoint_name: str) -> str:
    """``'best'`` or ``'eval_uNNNN'`` -- the label recorded in identity.json."""
    match = _CHECKPOINT_NAME.match(checkpoint_name)
    if match is None:
        raise ValueError(f'unsupported checkpoint name {checkpoint_name!r}')
    return match.group(1)


def producer_setup(producer_run, expected_mechanism, *,
                   checkpoint_name: str = BEST_CHECKPOINT) -> Tuple[Path, object, Optional[dict], str, str]:
    """Validated producer config and the frozen ``best`` bundle, read exactly as the official harness.

    ``expected_mechanism`` is the condition's required ``exploration_mechanism``; ``None`` (the
    non-learned reference) still validates the producer but does not load the weights.
    ``checkpoint_name`` defaults to the ``best`` bundle; an ``eval_uNNNN`` bundle (axis E) passes
    through the same direct-file and embedded-config checks.
    """
    checkpoint_kind(checkpoint_name)  # rejects anything but best / eval_uNNNN before touching disk
    import torch
    from scripts import task154_posttraining as post
    run = Path(producer_run).resolve(strict=True)
    producer_root = (ROOT / 'runs' / 'active_exploration' / 'iotj_training').resolve()
    if run.parent != producer_root:
        raise ValueError('producer must be a direct child of the iotj_training run root')
    state = json.loads((run / 'job_state.json').read_text(encoding='utf-8'))
    if state.get('state') != 'COMPLETE' or state.get('exit_code') != 0:
        raise RuntimeError('completed producer required (job_state COMPLETE, exit_code 0)')
    cfg = post.RuntimeBackend().verify(run)
    if cfg.env_variant != 'component' or cfg.delivery_mode != 'transport':
        raise ValueError('component and transport configuration required')
    if Path(cfg.map_manifest).resolve() != (run / 'map_manifest.json').resolve():
        raise ValueError('manifest must belong to producer')
    mechanism = getattr(cfg, 'exploration_mechanism', None)
    if expected_mechanism is not None and mechanism != expected_mechanism:
        raise ValueError(f'condition requires an exploration_mechanism={expected_mechanism!r} '
                         f'producer; this one is {mechanism!r}')
    checkpoint = run / 'checkpoints' / checkpoint_name
    if checkpoint.is_symlink() or checkpoint.resolve().parent != (run / 'checkpoints').resolve():
        raise ValueError('checkpoint must be a direct producer-owned file')
    blob = post._stable_bytes(checkpoint)
    bundle = None
    if expected_mechanism is not None:
        bundle = torch.load(io.BytesIO(blob), map_location='cpu', weights_only=True)
        if not isinstance(bundle, dict) or bundle.get('config') != asdict(cfg) or 'model_state_dict' not in bundle:
            raise ValueError('checkpoint config or model state does not match producer')
    return run, cfg, bundle, hashlib.sha256(blob).hexdigest(), str(checkpoint)


def resolve_records(role, plan, *, agents, track):
    """Records for the declared role, with the split-leakage checks of acceptance test 2.

    ``validation`` reads the producer manifest side; the held-out roles come from
    ``sim2d.scale_suite.heldout_records`` over the catalogue the manifest was built from. A record
    whose own ``split`` differs from the declared role is rejected, and no held-out record may
    share an id, a prepared SHA-256, a file path, a D4 geometry hash or a building group with the
    producer's train or validation side.
    """
    if role == 'validation':
        records = [dict(r) for r in plan['validation']]
        return records, {'source': 'producer manifest validation side', 'count': len(records),
                         'ids': [r['id'] for r in records], 'sha256': [r['sha256'] for r in records]}
    from sim2d.scale_suite import heldout_records
    root = Path(plan['map_root'])
    records = heldout_records(root, agents, track, role)
    for record in records:
        if record.get('split') != role:
            raise ValueError(f'record {record.get("id")} declares split {record.get("split")!r}, '
                             f'not the requested role {role!r}')
    used = {key: {r.get(key) for side in ('train', 'validation') for r in plan[side]}
            for key in ('id', 'sha256', 'path', 'geometry_hash', 'group')}
    for record in records:
        for key, seen in used.items():
            value = record.get('sha256') if key == 'sha256' else record.get(key)
            if key == 'path':
                value = str(Path(value).resolve()) if value else value
                seen = {str(Path(v).resolve()) for v in seen if v}
            if value is not None and value in seen:
                raise ValueError(f'split leakage: held-out record {record["id"]} shares {key} with '
                                 f'the producer train/validation side')
    return records, {'source': f'sim2d.scale_suite.heldout_records({root}, {agents}, {track!r}, {role!r})',
                     'catalog': str(root / 'catalog.json'), 'catalog_sha256': sha256_file(root / 'catalog.json'),
                     'count': len(records), 'ids': [r['id'] for r in records],
                     'sha256': [r['sha256'] for r in records],
                     'producer_validation_ids': sorted(r['id'] for r in plan['validation']),
                     'producer_train_ids': sorted(r['id'] for r in plan['train']),
                     'disjoint_from_producer': ['id', 'sha256', 'path', 'geometry_hash', 'group']}


def preflight_records(records, plan, cfg):
    """Load each selected map once and check the conditions ``build_map_plan`` enforces.

    ``read_map_plan`` cannot carry a held-out side, so the equivalent per-record admissibility
    checks are made here instead of being silently skipped: the declared SHA-256 must match the
    file, the spawn component must hold at least ``num_agents`` cells with the manifest clearance,
    and the target coverage must be reachable inside that component.
    """
    from sim2d.external_maps import load_external_map
    report = []
    for record in records:
        loaded = load_external_map(record['path'], expected_sha256=record['sha256'], metadata=record,
                                   spawn_clearance_cells=plan['spawn_clearance_cells'])
        meta = loaded.metadata
        if meta['spawn_feasible_cells'] < cfg.num_agents:
            raise ValueError(f'{record["id"]}: too few spawn cells for {cfg.num_agents} agents')
        if meta['target_reachable_fraction'] < cfg.target_coverage:
            raise ValueError(f'{record["id"]}: target coverage {cfg.target_coverage} is unreachable '
                             'from the selected spawn component')
        report.append({'id': meta['id'], 'sha256': meta['sha256'], 'split': record.get('split'),
                       'family': record.get('family'), 'group': record.get('group'),
                       'shape_hw': meta['shape_hw'], 'resolution_m_per_cell': meta['resolution_m_per_cell'],
                       'resolution_status': meta['resolution_status'],
                       'evaluation_target_cells': meta['evaluation_target_cells'],
                       'reachable_target_cells': meta['reachable_target_cells'],
                       'target_reachable_fraction': meta['target_reachable_fraction'],
                       'spawn_clearance_cells': meta['spawn_clearance_cells'],
                       'spawn_feasible_cells': meta['spawn_feasible_cells'],
                       'geometry_hash': meta['geometry_hash']})
    return report


def require_heldout_unlock(role, protocol):
    """Section 8: the held-out split stays closed until the frozen record says gates 1-3 passed."""
    if role == 'validation':
        return None
    if protocol is None:
        raise RuntimeError('BLOCKED: a held-out role requires --protocol pointing at the frozen '
                           'protocol.json of preregistration section 8.4')
    data = json.loads(Path(protocol).resolve(strict=True).read_text(encoding='utf-8'))
    digest = sha256_file(PREREGISTRATION)
    if data.get('preregistration_sha256') != digest:
        raise RuntimeError('BLOCKED: protocol.json does not freeze this preregistration '
                           f'(expected sha256 {digest})')
    gates = data.get('gates') or {}
    missing = [key for key in GATE_KEYS if gates.get(key) != 'PASS']
    if missing:
        raise RuntimeError(f'BLOCKED: gates 1-3 must all record PASS; not satisfied: {missing}')
    if data.get('heldout_unlocked') is not True:
        raise RuntimeError('BLOCKED: protocol.json must set heldout_unlocked=true')
    return data


def run_condition(out_dir, producer_run, condition, role, seeds, *, agents=16, track='density_matched',
                  max_steps=None, protocol=None, select_only=False, label=None, training_seed=None,
                  checkpoint_name=BEST_CHECKPOINT):
    """One condition over one role. ``select_only`` resolves and checks records without episodes.

    ``checkpoint_name`` defaults to ``best``; axis E passes an ``eval_uNNNN`` bundle instead.
    """
    import torch
    from scripts import task154_posttraining as post
    import episode_runtime as er
    import train

    if condition not in CONDITIONS:
        raise ValueError(f'condition must be one of {sorted(CONDITIONS)}')
    if role not in ROLES:
        raise ValueError(f'role must be one of {ROLES}')
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError('seeds must be unique and nonempty')
    if any(isinstance(s, bool) or not isinstance(s, int) or s < 10000 for s in seeds):
        raise ValueError('selection seeds must be integers >= 10000')
    spec = CONDITIONS[condition]
    unlock = require_heldout_unlock(role, protocol) if not select_only else None
    coord = coordination_config(spec.rules)
    device = torch.device('cpu')
    run, cfg, bundle, ckpt_sha, ckpt_path = producer_setup(producer_run, spec.mechanism,
                                                           checkpoint_name=checkpoint_name)
    limit = cfg.max_episode_steps if max_steps is None else int(max_steps)
    if not 0 < limit <= cfg.max_episode_steps:
        raise ValueError('max_steps must be positive and at most the producer limit')

    # The official environment, only to borrow the exact keyword arguments train.make_env builds
    # (delivery_mode='transport', the resolved TransportConfig, reward/fault/comm configs, KNN/aux).
    official = train.make_env(cfg, evaluation=True)
    borrowed = dict(official._kwargs)
    manifest, variant = cfg.map_manifest, official._variant
    meters = dict(comm_range_m=official._comm_range_m, allow_inferred=official._allow_inferred,
                  sensor_range_m=official._sensor_range_m, travel_distance_m=official._travel_distance_m)
    official_probe = {'delivery_mode': official._inner.delivery_mode, 'lidar_radius': int(official.lidar_radius),
                      'max_travel_per_decision': int(official.max_travel_per_decision),
                      'comm_range_cells': float(official.comm_config.comm_range),
                      'env_class': type(official._inner).__name__,
                      'transport_config': asdict(borrowed['transport_config']) if borrowed.get('transport_config') else None}
    plan = dict(official._plan)
    official.close()
    if borrowed.get('delivery_mode') != 'transport' or borrowed.get('transport_config') is None:
        raise ValueError('borrowed kwargs lost the transport delivery mode (the TASK-163 section 8 trap)')

    records, selection = resolve_records(role, plan, agents=agents, track=track)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=False)
    ident = {'status': 'RUNNING', 'task': 'TASK-178', 'condition': condition, 'condition_role': spec.role,
             'read_mode': spec.read, 'required_mechanism': spec.mechanism,
             'producer_mechanism': getattr(cfg, 'exploration_mechanism', None),
             'coordination': asdict(coord), 'role': role, 'agents_profile': agents, 'track': track,
             'label': label, 'training_seed': training_seed if training_seed is not None else cfg.seed,
             'producer': str(run), 'checkpoint_kind': checkpoint_kind(checkpoint_name), 'checkpoint_source': ckpt_path,
             'checkpoint_sha256': ckpt_sha, 'producer_config_sha256': post.sha256(run / 'training_config.json'),
             'manifest_sha256': post.sha256(run / 'map_manifest.json'),
             'driver_sha256': post.sha256(Path(__file__)), 'helper_sha256': post.sha256(Path(post.__file__)),
             'preregistration_sha256': sha256_file(PREREGISTRATION),
             'evaluation_config': asdict(cfg), 'seeds': list(seeds), 'max_steps': limit,
             'mode': 'select_only' if select_only else 'benchmark',
             'policy': {'greedy': 'trained_greedy', 'sample': 'trained_softmax_temperature_1',
                        'local_frontier': 'local_frontier'}[spec.read],
             'overlay': 'sim2d.coordination.CoordinatedEnv on the producer kwargs borrowed from train.make_env',
             'reselect_policy': ('trained_greedy over the rule-A restricted mask' if spec.mechanism else
                                 'not applicable: rules off'),
             'selection_convention': 'map index = selection_seed % len(records); spawn seed = first draw '
                                     'of numpy.random.default_rng(selection_seed) (preregistration 4.3)',
             'record_selection': selection, 'official_env_probe': official_probe,
             'heldout_unlock': unlock}
    if spec.read == 'local_frontier':
        ident.update(baseline_source_sha256=post.sha256(Path(post.__file__).with_name('posttraining_frontier.py')),
                     baseline_distance_weight=0.1,
                     baseline='local-frontier heuristic on identical observation and mask; ignores aux/KNN; '
                              'not a faithful paper reproduction')
    target = out_dir / 'identity.json'

    def save():
        target.write_text(json.dumps(ident, ensure_ascii=False, indent=2, default=str), encoding='utf-8')

    save()
    env = None
    rows = []
    try:
        ident['record_preflight'] = preflight_records(records, plan, cfg)
        save()
        if select_only:
            ident['status'] = 'COMPLETE_SELECT_ONLY'
            ident['note'] = 'records resolved and checked; no episode was run and no map was opened for evaluation'
            return out_dir
        overlay_cls = _heldout_env_class()
        env = overlay_cls(manifest, role, records, borrowed, variant=variant,
                          episode_log=out_dir / 'map_episodes.jsonl', coordination=coord, **meters)
        model = er.build_trained_model(env._inner, cfg, bundle, device) if spec.mechanism else None

        def reselect_fn(obs, mask, aux):
            # Rule A re-selection: the same trained policy, greedy argmax over the restricted mask.
            return er.trained_actions(model, np.asarray(obs), np.asarray(mask, dtype=bool), device,
                                      stochastic=False,
                                      aux=np.asarray(aux) if (aux is not None and getattr(model, 'aux_dim', 0)) else None)

        if model is not None:
            env.set_reselect_fn(reselect_fn)

        for seed in seeds:
            t_start = time.time()
            if spec.read == 'sample':
                # Section 3: the sampling RNG seed is the episode's selection seed, drawn once per pair.
                torch.manual_seed(int(seed))
            obs, info = env.reset(seed=seed)
            reset_log = env.last_reset or {}
            probe = {'delivery_mode': env._inner.delivery_mode, 'env_class': type(env._inner).__name__,
                     'lidar_radius': int(env.lidar_radius),
                     'max_travel_per_decision': int(env.max_travel_per_decision),
                     'comm_range_cells': float(env.comm_config.comm_range),
                     'resolution_m_per_cell': info['source_map'].get('resolution_m_per_cell'),
                     'map_id': info['source_map']['id'], 'map_sha256': info['source_map']['sha256'],
                     'role': reset_log.get('role'), 'selection_seed': int(seed),
                     'spawn_seed': reset_log.get('spawn_seed'),
                     'sampling_seed': int(seed) if spec.read == 'sample' else None,
                     'transport_active': bool(info.get('transport')),
                     'num_agents': int(env.num_agents)}
            ident.setdefault('runtime_probe', {})[str(seed)] = probe
            rewards = np.zeros(env.num_agents, dtype=float)
            invalid = collisions = 0
            terminated = truncated = False
            coverage = float(info['coverage'])
            for step in range(limit):
                mask = np.asarray(info['action_mask'], dtype=bool)
                if spec.read == 'local_frontier':
                    flat = np.asarray(post.frontier_actions(obs, info), dtype=np.int64)
                else:
                    aux = info.get('aux') if getattr(model, 'aux_dim', 0) else None
                    flat = np.asarray(er.trained_actions(model, obs, mask, device,
                                                         stochastic=spec.read == 'sample', aux=aux),
                                      dtype=np.int64)
                if flat.shape != (env.num_agents,):
                    raise ValueError('invalid action shape')
                if np.any(flat < 0) or np.any(flat >= mask.shape[1]) or not np.all(mask[np.arange(env.num_agents), flat]):
                    raise ValueError('policy selected an invalid action')
                xy = [(int(v) % env.action_width, int(v) // env.action_width) for v in flat]
                obs, reward, terminated, truncated, info = env.step(xy)
                rewards += np.asarray(reward, dtype=float)
                coverage = float(info['coverage'])
                invalid += int(info.get('invalid_goals', 0))
                collisions += int(info.get('collisions', 0))
                if terminated or truncated:
                    break
            if not terminated and not truncated:
                truncated = True
            steps = step + 1
            row = {'condition': condition, 'label': label, 'role': role, 'seed': seed,
                   'training_seed': ident['training_seed'], 'map_id': info['source_map']['id'],
                   'map_family': info['source_map'].get('family'), 'map_sha256': info['source_map']['sha256'],
                   'spawn_seed': probe['spawn_seed'],
                   # D95 (preregistration 2.2): the decision at which coverage first reached 0.95.
                   # The environment terminates at that decision, so a successful episode's D95 is
                   # steps; a censored episode takes the horizon and is flagged.
                   'steps': steps, 'd95': steps if terminated else limit, 'censored': not terminated,
                   'coverage': coverage, 'reward': float(rewards.mean()), 'agent_rewards': rewards.tolist(),
                   'invalid_goals': invalid, 'collisions': collisions,
                   'collisions_per_decision': collisions / steps,
                   'terminated': bool(terminated), 'truncated': bool(truncated),
                   'coord_stats': dict(info.get('coord_stats', {})),
                   'information': {k: _compact(info[k]) for k in ('coverage_largest', 'coverage_best',
                                                                  'num_components', 'delivery_mode', 'transport',
                                                                  'map_sharing') if k in info},
                   'wall_seconds': time.time() - t_start}
            rows.append(row)
            with (out_dir / 'results.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(row, ensure_ascii=False) + '\n')
            print(f'[{label or ""}:{condition}:{role}] seed {seed} map {row["map_id"]} steps {steps} '
                  f'coverage {coverage:.4f} reward {row["reward"]:.3f} collisions {collisions} '
                  f'censored {row["censored"]} ({row["wall_seconds"]:.0f}s)', flush=True)
        ident['statistics'] = {k: float(np.mean([r[k] for r in rows]))
                               for k in ('coverage', 'reward', 'steps', 'd95', 'invalid_goals', 'collisions',
                                         'collisions_per_decision')}
        ident['statistics']['collisions_per_decision_pooled'] = (float(sum(r['collisions'] for r in rows))
                                                                 / float(sum(r['steps'] for r in rows)))
        ident['statistics']['success_rate'] = float(np.mean([0.0 if r['censored'] else 1.0 for r in rows]))
        ident['coord_stats_total'] = {k: float(sum(r['coord_stats'].get(k, 0.0) for r in rows))
                                      for k in sorted({k for r in rows for k in r['coord_stats']})}
        ident['status'] = 'COMPLETE'
    except BaseException as exc:
        ident.update(status='FAILED', error=f'{type(exc).__name__}: {exc}')
        raise
    finally:
        try:
            if env is not None:
                env.close()
        finally:
            save()
    return out_dir


def selection_probe(producer_run, condition, role, seeds, *, agents=16, track='density_matched',
                    confirm_heldout=False):
    """Map id, map SHA-256 and spawn seed per selection seed, with no decision taken.

    Acceptance test 3 (pair identity) needs the realized selection of every condition, not an
    episode. The environment is built and reset, nothing is stepped, and no episode log is
    written. Held-out roles are refused unless ``confirm_heldout`` is set, so a pair-identity
    check cannot open the sealed split by accident.
    """
    if role in HELDOUT_ROLES and not confirm_heldout:
        raise RuntimeError('BLOCKED: selection_probe refuses a held-out role without confirm_heldout')
    import train
    spec = CONDITIONS[condition]
    run, cfg, _, _, _ = producer_setup(producer_run, spec.mechanism)
    coord = coordination_config(spec.rules)
    official = train.make_env(cfg, evaluation=True)
    borrowed = dict(official._kwargs)
    manifest, variant = cfg.map_manifest, official._variant
    meters = dict(comm_range_m=official._comm_range_m, allow_inferred=official._allow_inferred,
                  sensor_range_m=official._sensor_range_m, travel_distance_m=official._travel_distance_m)
    plan = dict(official._plan)
    official.close()
    records, _ = resolve_records(role, plan, agents=agents, track=track)
    env = _heldout_env_class()(manifest, role, records, borrowed, variant=variant, episode_log=None,
                               coordination=coord, **meters)
    probes = []
    try:
        for seed in seeds:
            _, info = env.reset(seed=seed)
            reset_log = env.last_reset or {}
            probes.append({'condition': condition, 'producer': str(run), 'training_seed': cfg.seed,
                           'mechanism': getattr(cfg, 'exploration_mechanism', None), 'role': role,
                           'selection_seed': int(seed), 'map_id': info['source_map']['id'],
                           'map_sha256': info['source_map']['sha256'],
                           'spawn_seed': reset_log.get('spawn_seed'),
                           'lidar_radius': int(env.lidar_radius),
                           'max_travel_per_decision': int(env.max_travel_per_decision),
                           'comm_range_cells': float(env.comm_config.comm_range),
                           'delivery_mode': env._inner.delivery_mode})
    finally:
        env.close()
    return probes


def main(argv=None):
    parser = argparse.ArgumentParser(description='TASK-178 held-out split evaluator (preregistration gate 2)')
    parser.add_argument('--producer', required=True)
    parser.add_argument('--condition', required=True, choices=sorted(CONDITIONS))
    parser.add_argument('--role', default='validation', choices=list(ROLES))
    parser.add_argument('--out', required=True, help='new directory under results/active_exploration/posttraining')
    parser.add_argument('--seeds', required=True)
    parser.add_argument('--agents', type=int, default=16)
    parser.add_argument('--track', default='density_matched', choices=('density_matched', 'fixed_world'))
    parser.add_argument('--max-steps', type=int, default=None)
    parser.add_argument('--label', default=None)
    parser.add_argument('--training-seed', type=int, default=None)
    parser.add_argument('--protocol', default=None, help='frozen protocol.json; required for held-out roles')
    parser.add_argument('--select-only', action='store_true',
                        help='resolve and check the records without running any episode')
    args = parser.parse_args(argv)
    out = Path(args.out).resolve()
    allowed = (ROOT / 'results' / 'active_exploration' / 'posttraining').resolve()
    if not out.is_relative_to(allowed):
        raise ValueError(f'output must live under {allowed}')
    seeds = [int(s) for s in args.seeds.split(',') if s.strip()]
    run_condition(out, args.producer, args.condition, args.role, seeds, agents=args.agents, track=args.track,
                  max_steps=args.max_steps, protocol=args.protocol, select_only=args.select_only,
                  label=args.label, training_seed=args.training_seed)
    print('done:', out, datetime.now(timezone.utc).isoformat())
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
