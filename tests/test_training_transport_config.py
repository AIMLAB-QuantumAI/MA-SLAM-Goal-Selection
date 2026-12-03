import json
from dataclasses import replace, asdict
import pytest
from train import PPOConfig, make_env, parse_args, validate_config


def component(**kw):
    return PPOConfig(env_variant='component', obs_mode='local', neighbor_obs='knn',
                     comm_json='{"enabled": true}', **kw)


def test_cli_transport_roundtrip():
    cfg = parse_args(['--env-variant', 'component', '--obs-mode', 'local', '--neighbor-obs', 'knn',
                      '--comm-json', '{"enabled":true}', '--delivery-mode', 'transport',
                      '--transport-json', '{"mtu":200}'])
    assert cfg.delivery_mode == 'transport' and json.loads(cfg.transport_json)['mtu'] == 200
    validate_config(cfg)


def test_real_component_constructor():
    cfg = component(delivery_mode='transport', transport_json='{"mtu":200,"seed":4}')
    env = make_env(cfg)
    assert env.delivery_mode == 'transport' and env._transport_config.mtu == 200
    assert env._transport_config.seed == 4


@pytest.mark.parametrize('value', ['[]', '{', '{"unknown":1}', '{"mtu":true}', '{"seed":-1}',
                                   '{"rate_bps": NaN}', '{"loss_probability": Infinity}',
                                   '{"max_retries":1.5}', '{"ack_timeout":"2"}'])
def test_invalid_transport_precedes_construction(value, monkeypatch):
    import sim2d.research_environments as re
    monkeypatch.setattr(re, 'make_variant_env', lambda *a, **k: pytest.fail('constructor invoked'))
    cfg = component(delivery_mode='transport', transport_json=value)
    for fn in (validate_config, make_env):
        with pytest.raises(ValueError): fn(cfg)


def test_incompatible_options():
    for cfg in (PPOConfig(transport_json='{}'), PPOConfig(delivery_mode='transport'),
                component(delivery_mode='instant', transport_json='{}'),
                replace(component(delivery_mode='transport'), comm_json=None)):
        for fn in (validate_config, make_env):
            with pytest.raises(ValueError): fn(cfg)


def test_external_factory_receives_transport(monkeypatch):
    import sim2d.external_maps as ext
    import train
    monkeypatch.setattr(train, 'resolved_map_size', lambda cfg: (50, 30))
    seen = {}
    def spy(manifest, split, kwargs, **extra):
        seen.update(kwargs)
        return object()
    monkeypatch.setattr(ext, 'EpisodeMapEnv', spy)
    make_env(component(map_manifest='unused', delivery_mode='transport', transport_json='{"mtu":200}'))
    assert seen['delivery_mode'] == 'transport' and seen['transport_config'].mtu == 200


def test_shared_factory_kwargs_unchanged(monkeypatch):
    import train
    seen = {}
    monkeypatch.setattr(train, 'MultiAgentExplorationEnv', lambda **kw: seen.update(kw))
    make_env(PPOConfig())
    assert 'delivery_mode' not in seen and 'transport_config' not in seen


@pytest.mark.parametrize('mode', ['instant', 'transport'])
def test_prepared_identity_matches_effective_settings(monkeypatch, tmp_path, mode):
    import sim2d.external_training as ext
    from train import resolve_transport_config
    cfg = component(delivery_mode=mode, transport_json='{"mtu":200}' if mode == 'transport' else None)
    monkeypatch.setattr(ext, 'preflight', lambda *args: (cfg, {'train': [], 'validation': []}, {}))
    monkeypatch.setattr(ext, '_collect_source_paths', lambda root: [])
    monkeypatch.setattr(ext, 'version', lambda package: 'fixture')
    run = ext.prepare_run({}, {}, output_root=tmp_path)
    identity = json.loads((run / 'external_run.json').read_text(encoding='utf-8'))
    assert identity['delivery_mode'] == mode
    if mode == 'transport':
        assert identity['transport_config'] == asdict(resolve_transport_config(cfg))
        assert 'finite simulated' in identity['communication_model']
        assert 'bits per tick' in identity['transport_units']
    else:
        assert identity['transport_config'] is None and 'instant' in identity['communication_model']


def test_cli_bad_values_rejected_before_constructor(monkeypatch):
    import sim2d.research_environments as re
    monkeypatch.setattr(re, 'make_variant_env', lambda *a, **k: pytest.fail('constructor invoked'))
    cfg = parse_args(['--env-variant', 'component', '--obs-mode', 'local', '--neighbor-obs', 'knn',
                      '--comm-json', '{"enabled":true}', '--delivery-mode', 'transport',
                      '--transport-json', '{"seed":-1}'])
    with pytest.raises(ValueError): make_env(cfg)
    with pytest.raises(SystemExit): parse_args(['--transport-json', '{'])


def test_invalid_preparation_creates_no_output(monkeypatch, tmp_path):
    import sim2d.external_training as ext
    monkeypatch.setattr(ext, 'build_map_plan', lambda **kw: pytest.fail('map plan created'))
    out = tmp_path / 'never-created'
    with pytest.raises(ValueError, match='seed'):
        ext.prepare_run(dict(env_variant='component', obs_mode='local', neighbor_obs='knn',
                             comm_json='{"enabled":true}', delivery_mode='transport',
                             transport_json='{"seed":-1}'), {}, output_root=out)
    assert not out.exists()


def test_config_json_roundtrip_preserves_effective_values():
    from train import resolve_transport_config
    cfg = component(delivery_mode='transport', transport_json='{"mtu":200,"seed":42}')
    restored = PPOConfig(**json.loads(json.dumps(asdict(cfg))))
    assert asdict(resolve_transport_config(restored)) == asdict(resolve_transport_config(cfg))

def test_transport_requires_boolean_enabled():
    cfg = replace(component(delivery_mode='transport'), comm_json='{"enabled":"false"}')
    with pytest.raises(ValueError, match='comm.enabled'): make_env(cfg)
