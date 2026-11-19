"""F2(2026-11-19) 회귀 시험: X4a-05(M7 일반화 분류), X4a-06(M1+M2c 미지원 선언), X4a-07(용량 표기), 감사 A9(조건 난수
하위 스트림). 학습은 하지 않는다.
"""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
import torch

from sim2d_gen2.experiment import get_preset, validate
from sim2d_gen2.experiment import levels
from sim2d_gen2.learn.assembly import AssemblyError, assemble, build_policy
from sim2d_gen2.learn.evaluate import context_of, row_metadata
from sim2d_gen2.learn.spec_adapter import adapt

torch.set_num_threads(1)


def _bundle(spec):
    cfg = adapt(spec, device_probe=False)
    return cfg, assemble(cfg.method, context=context_of(cfg))


# ---------------------------------------------------------------------------------------------------- X4a-05
def _narrowed():
    return get_preset("b0_nominal").with_(**{"method.training_distribution": ["link_randomizer"],
                                             "method.module_options.link_randomizer.profiles": ["wifi24_office"]})


def test_audit_repro_module_options_narrow_the_seen_profiles():
    s = _narrowed()
    _cfg, bundle = _bundle(s)
    assert bundle.training_distribution[0].profiles == ("wifi24_office",)
    # 링크 구획만 주는 기존 호출은 그대로(모듈 옵션을 모른다)
    assert levels.classify_condition(s.link, "nominal") == levels.SEEN_SEEN
    # spec 전체, 실제 모듈, 조립 결과로 분류하면 wifi5(nominal)는 미본 프로필
    unseen = levels.UNSEEN_PROFILE_SEEN_PROTOCOL
    assert levels.classify_condition(s, "nominal") == unseen
    assert levels.classify_condition(s.link, "nominal", distribution=bundle.training_distribution[0]) == unseen
    assert levels.classify_condition(s.link, "nominal", distribution=bundle) == unseen
    assert levels.classify_condition(s.link, "nominal", distribution=levels.training_distribution_of(s)) == unseen
    assert levels.classify_condition(s, "office24") == levels.SEEN_SEEN


def test_training_distribution_matches_built_module():
    for spec in (_narrowed(), get_preset("m7a_degradation_training"), get_preset("m7b_link_state_obs")):
        _cfg, bundle = _bundle(spec)
        built = bundle.training_distribution[0].describe_training_distribution()
        mine = levels.training_distribution_of(spec)
        assert sorted(mine["profiles"]) == built["profiles"] and sorted(mine["protocols"]) == built["protocols"]
    b0 = levels.training_distribution_of(get_preset("b0_nominal"))
    assert b0["source"] == "link.train_*" and "wifi5_office" in b0["profiles"]


def test_fairness_grid_uses_the_actual_distribution():
    rep = validate(_narrowed())
    grid = next(f.message for f in rep.info if f.check_id == "L4" and "배정" in f.message)
    assert "unseen_profile_seen_protocol=['nominal'" in grid and "seen_seen=['office24']" in grid


# ---------------------------------------------------------------------------------------------------- X4a-06
def _m1_m2c():
    return get_preset("m1_nodes").with_(**{"method.losses": ["bc_aux"], "method.teacher": "r1_local_window",
                                           "method.info_class": "heuristic_guided"})


def test_audit_repro_m1_with_bc_aux_is_rejected_before_training():
    s = _m1_m2c()
    errs = [f for f in validate(s).errors if f.check_id in ("R3", "R4")]
    assert errs and all("후속 과제" in f.message for f in errs), [f.message for f in errs]
    cfg = adapt(s, device_probe=False)
    with pytest.raises(AssemblyError, match="M1") as info:
        assemble(cfg.method, context=context_of(cfg))
    assert not isinstance(info.value, NotImplementedError)


@pytest.mark.parametrize("preset", ["m1_m2a_nodes_guided", "combo_m1_m2a_m3", "m2c_bc_warmstart", "m2c_bc_only"])
def test_supported_presets_still_validate_and_assemble(preset):
    s = get_preset(preset)
    assert not [f for f in validate(s).errors if f.check_id in ("R3", "R4")]
    d = s.to_dict()
    d["train"]["stages"] = ["ppo"]
    cfg = adapt(d, device_probe=False)
    assemble(cfg.method, context=context_of(cfg))


# ---------------------------------------------------------------------------------------------------- X4a-07
def _policy(preset):
    cfg, bundle = _bundle(get_preset(preset))
    return cfg, bundle, build_policy(bundle, map_width=15, map_height=15, hidden_dim=16, env_aux_dim=0)


def test_capacity_scopes_and_row_keys():
    from sim2d_gen2.learn.capacity import param_scopes, parameter_record
    cfg0, b0, p0 = _policy("b0_nominal")
    cfg3, b3, p3 = _policy("m3_privileged_critic")
    s0, s3 = param_scopes(p0), param_scopes(p3)
    assert s0["trainable_params"] == 21586 and s3["trainable_params"] == 42034     # 감사 재현 값
    assert s3["actor_params"] == s0["actor_params"]                                 # 실행 정책 용량은 B0와 같다
    assert s3["params_scope"] == s0["params_scope"] == "actor_plus_train_critic"
    rec = parameter_record(p3, map_width=15, map_height=15, hidden_dim=16, env_aux_dim=0)
    assert rec["actor_params"] == rec["b0_actor_params"] and rec["actor_ratio_vs_b0"] == 1.0
    m0, m3 = row_metadata(p0, b0, cfg0), row_metadata(p3, b3, cfg3)
    assert set(m0) == set(m3)
    for m, s in ((m0, s0), (m3, s3)):
        assert m["params"] == m["trainable_params"] == s["trainable_params"]
        assert m["actor_params"] == s["actor_params"] and m["params_scope"] == "actor_plus_train_critic"


def test_actor_params_are_exactly_those_reached_by_actor_logits():
    """이름 접두사로 정한 critic 전용 파라미터가 실제로 행동 경로에서 기울기를 받지 않는지(B0, M3, M1)."""
    from sim2d_gen2.learn.capacity import CRITIC_ONLY_PREFIXES
    from sim2d_gen2.learn.testing import random_batch
    for preset in ("b0_nominal", "m3_privileged_critic"):
        _cfg, _b, p = _policy(preset)
        batch = random_batch(p, batch=2, seed=0)
        p.zero_grad()
        p.actor_logits(batch).sum().backward()
        for name, prm in p.named_parameters():
            critic_only = name.split(".")[0] in CRITIC_ONLY_PREFIXES
            touched = prm.grad is not None and bool(prm.grad.abs().sum() > 0)
            if critic_only:
                assert not touched, (preset, name)


# ---------------------------------------------------------------------------------------------------- A9
def _sample(mods, n=12, seed=7):
    from sim2d_gen2.learn.protocols import EpisodeConditions
    from sim2d_gen2.learn.rollout import Collector

    class Base:
        def sample(self, rng, index, base=None):
            return EpisodeConditions(map_id=["m0", "m1", "m2"][int(rng.integers(3))])

    ns = SimpleNamespace(seed=seed, base_distribution=Base(), bundle=SimpleNamespace(training_distribution=mods),
                         factory=SimpleNamespace(ids=["m0", "m1", "m2"], split="train_v2"))
    return [Collector.sample_conditions(ns, i) for i in range(n)]


def test_distribution_modules_use_independent_substreams():
    from sim2d_gen2.learn.modules.m7_degradation import LinkRandomizer, MessageDropout
    ctx = {"link": {"train_profiles": ["wifi5_office", "wifi24_office"],
                    "train_protocols": ["e2e_message_arq", "fragment_selective_repeat"], "train_randomize_spread": 0.2}}
    alone = _sample([LinkRandomizer(context=ctx)])
    before_u = _sample([MessageDropout(distribution="uniform", prob=0.1, high=0.4), LinkRandomizer(context=ctx)])
    before_f = _sample([MessageDropout(prob=0.2), LinkRandomizer(context=ctx)])
    after = _sample([LinkRandomizer(context=ctx), MessageDropout(distribution="uniform", prob=0.1, high=0.4)])
    for runs in (before_u, before_f, after):
        assert [c.extra["link_randomizer"] for c in runs] == [c.extra["link_randomizer"] for c in alone]
        assert [c.map_id for c in runs] == [c.map_id for c in alone]
    # 드롭 확률 열도 모듈 순서와 무관
    assert [c.map_drop_prob for c in before_u] == [c.map_drop_prob for c in after]
    assert len({round(c.map_drop_prob, 6) for c in after}) > 1
    # 학습 시드가 다르면 표본이 다르다
    assert [c.extra["link_randomizer"] for c in _sample([LinkRandomizer(context=ctx)], seed=13)] != \
        [c.extra["link_randomizer"] for c in alone]


def test_name_key_is_stable():
    from sim2d_gen2.learn.rollout import name_key
    assert name_key("link_randomizer") == name_key("link_randomizer") != name_key("message_dropout")
    assert 0 <= name_key("x") < 2 ** 63
    assert isinstance(np.random.SeedSequence([1, 2, 3, name_key("x")]).generate_state(1)[0], np.uint32)
