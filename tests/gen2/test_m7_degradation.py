"""M7a(``link_randomizer``, ``message_dropout``)·M7b(``link_state_features``) 시험."""
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from sim2d_gen2.experiment import levels
from sim2d_gen2.experiment.presets import get_preset
from sim2d_gen2.learn.assembly import assemble
from sim2d_gen2.learn.modules.m7_degradation import (E2E_ACK_PROTOCOLS, EVAL_ONLY_PROFILES, EVAL_ONLY_PROTOCOLS,
                                                     FEATURES, LinkRandomizer, LinkStateFeatures, MessageDropout)
from sim2d_gen2.learn.protocols import EpisodeConditions, StepContext
from sim2d_gen2.learn.rollout import conditions_to_state
from sim2d_gen2.learn.testing import (FakeEntry, FakeRegistry, assert_buffer_roundtrip, assert_deterministic,
                                      assert_info_class_honest, assert_off_equals_b0, assert_state_roundtrip,
                                      make_collector, small_spec)
from sim2d_gen2.link_profiles import get_profile

torch.set_num_threads(2)


def _link_ctx(spec):
    lk = spec.link
    return {"link": {"train_profiles": list(lk.train_profiles), "train_protocols": list(lk.train_protocols),
                     "train_encoding": lk.train_encoding, "train_randomize_spread": lk.train_randomize_spread,
                     "train_map_drop_prob": lk.train_map_drop_prob}}


def _reg(rand_kwargs=None, drop_kwargs=None, feat_kwargs=None):
    return FakeRegistry([
        FakeEntry("link_randomizer", "training_distribution", LinkRandomizer, factory_kwargs=rand_kwargs or {}),
        FakeEntry("message_dropout", "training_distribution", MessageDropout, factory_kwargs=drop_kwargs or {}),
        FakeEntry("link_state_features", "observation", LinkStateFeatures, factory_kwargs=feat_kwargs or {})])


BASE = EpisodeConditions(map_id="m0")


# ---------------------------------------------------------------------------------------------------- M7a randomizer
def test_training_distribution_matches_classify_condition():
    """describe_training_distribution()의 본 조건 집합 = levels.classify_condition의 근거(spec.link.train_*)."""
    spec = get_preset("m7a_degradation_training")
    rand = LinkRandomizer(context=_link_ctx(spec))
    desc = rand.describe_training_distribution()
    for name in sorted(levels.LEVELS):
        cond = levels.get_condition(name)
        p_seen = cond.profile in desc["profiles"]
        q_seen = cond.protocol in desc["protocols"]
        mine = (levels.SEEN_SEEN if p_seen and q_seen else levels.SEEN_UNSEEN_PROTOCOL if p_seen
                else levels.UNSEEN_PROFILE_SEEN_PROTOCOL if q_seen else levels.UNSEEN_BOTH)
        assert mine == levels.classify_condition(spec.link, cond), name
    # 계획서 5.3절 평가 전용 칸은 미본으로 분류된다
    assert levels.classify_condition(spec.link, "cluttered_hop_arq_only") == levels.UNSEEN_BOTH
    assert levels.classify_condition(spec.link, "subghz_unreliable") == levels.UNSEEN_BOTH


def test_eval_only_profiles_never_sampled():
    rand = LinkRandomizer(context=_link_ctx(get_preset("m7a_degradation_training")))
    profiles, protocols = set(), set()
    for i in range(400):
        rng = np.random.default_rng(np.random.SeedSequence([7, 202, i]))
        cond = rand.sample(rng, i, BASE)
        profiles.add(cond.describe()["link_profile"])
        protocols.add(cond.describe()["protocol"])
    assert profiles == set(rand.profiles) and protocols == set(rand.protocols)
    assert not profiles & set(EVAL_ONLY_PROFILES) and not protocols & set(EVAL_ONLY_PROTOCOLS)
    # 평가 전용 이름을 학습 목록에 넣으면 생성 단계에서 거부
    with pytest.raises(ValueError):
        LinkRandomizer(profiles=["wifi5_office", "cluttered_degraded"])
    with pytest.raises(ValueError):
        LinkRandomizer(protocols=["e2e_message_arq", "unreliable"])
    # 배정을 명시적으로 바꾸면 허용(노트북에서 2x2 배정을 바꾸는 경우)
    LinkRandomizer(profiles=["cluttered_degraded"], eval_only_profiles=())


def test_randomize_bounds_and_seed_sequence():
    rand = LinkRandomizer(spread=0.2)
    seq_a = [rand.sample(np.random.default_rng([7, i]), i, BASE) for i in range(30)]
    seq_b = [rand.sample(np.random.default_rng([7, i]), i, BASE) for i in range(30)]
    seq_c = [rand.sample(np.random.default_rng([8, i]), i, BASE) for i in range(30)]
    assert [conditions_to_state(c) for c in seq_a] == [conditions_to_state(c) for c in seq_b]
    assert [conditions_to_state(c) for c in seq_a] != [conditions_to_state(c) for c in seq_c]
    for c in seq_a:
        base = get_profile(c.link_profile.name)
        for field in ("exponent", "wall_loss_db", "shadow_sigma_db"):
            b, v = getattr(base, field), getattr(c.link_profile, field)
            assert 0.8 * b - 1e-12 <= v <= 1.2 * b + 1e-12
        assert c.link_profile.cell_size_m == base.cell_size_m and c.link_profile.micro_step_s == base.micro_step_s
        assert c.extra["link_randomizer"]["spread"] == 0.2
    flat = LinkRandomizer(spread=0.0).sample(np.random.default_rng(0), 0, BASE)
    assert flat.link_profile == get_profile(flat.link_profile.name)
    with pytest.raises(ValueError):
        LinkRandomizer(spread=1.0)


def test_spread_comes_from_spec():
    assert LinkRandomizer(context=_link_ctx(get_preset("m7a_degradation_training"))).spread == 0.2
    assert LinkRandomizer(context=_link_ctx(get_preset("b0_degradation_matched"))).spread == 0.2


def test_matched_baseline_sees_same_link_conditions():
    """F8: M7a(무작위화 + 드롭)와 열화 일치 기준선(무작위화만)은 같은 학습 시드에서 같은 링크 조건 열을 받는다."""
    spec = small_spec(**{"link.train_randomize_spread": 0.2, "link.train_map_drop_prob": 0.2})
    reg = _reg()
    col_a, *_rest_a, fac_a = make_collector(spec, registry=reg,
                                            method={"training_distribution": ["link_randomizer", "message_dropout"]})
    col_b, *_rest_b, fac_b = make_collector(spec, registry=reg, method={"training_distribution": ["link_randomizer"]})
    try:
        for i in range(12):
            a, b = conditions_to_state(col_a.sample_conditions(i)), conditions_to_state(col_b.sample_conditions(i))
            assert a["map_id"] == b["map_id"]
            assert a["link_profile"] == b["link_profile"] and a["protocol"] == b["protocol"]
            assert a["map_drop_prob"] == pytest.approx(0.2) and b["map_drop_prob"] == 0.0
    finally:
        fac_a.close()
        fac_b.close()


# ---------------------------------------------------------------------------------------------------- M7a dropout
def test_message_dropout_distribution():
    fixed = MessageDropout(context={"link": {"train_map_drop_prob": 0.2}})
    assert fixed.sample(np.random.default_rng(0), 0, BASE).map_drop_prob == 0.2
    uni = MessageDropout(prob=0.3, distribution="uniform", low=0.1, high=0.4)
    ps = [uni.sample(np.random.default_rng(i), i, BASE).map_drop_prob for i in range(50)]
    assert min(ps) >= 0.1 and max(ps) <= 0.4 and len(set(ps)) > 10
    for bad in (dict(prob=1.0), dict(prob=-0.1), dict(prob=0.2, distribution="beta"),
                dict(prob=0.2, distribution="uniform", low=0.3, high=0.1)):
        with pytest.raises(ValueError):
            MessageDropout(**bad)


def test_message_dropout_reaches_environment():
    """드롭 확률이 환경 옵션으로 가서 지도 메시지가 실제로 버려지고 info["gen2"]에 기록된다. 끄면 0."""
    spec = small_spec(**{"link.train_map_drop_prob": 0.9})
    reg = _reg(drop_kwargs={"prob": 0.9})
    col, *_r, fac = make_collector(spec, registry=reg, rollout_steps=5,
                                   method={"training_distribution": ["link_randomizer", "message_dropout"]})
    off, *_r2, fac2 = make_collector(spec, registry=reg, rollout_steps=5,
                                     method={"training_distribution": ["link_randomizer"]})
    try:
        col.collect()
        off.collect()
        assert col.info["gen2"]["map_drop_prob"] == pytest.approx(0.9) and col.env._gen2_drop_rng is not None
        assert off.info["gen2"]["map_drop_prob"] == 0.0 and off.env._gen2_drop_rng is None
        assert off.info["gen2"]["map_drops"] == 0
        # 수집기 에피소드에서는 로봇이 서로 닿지 않을 수 있어(전달 0건) 연결이 있는 리셋 시드로 같은 조건을 직접 돌린다
        cond = col.sample_conditions(0)
        env = fac.env(fac.ids[0])
        counts = {}
        for label, options in (("on", cond.env_options()), ("off", cond.with_(map_drop_prob=0.0).env_options())):
            obs, info = env.reset(seed=3, options=options)
            for _ in range(4):
                rows = [np.flatnonzero(r) for r in info["action_mask"]]
                w = env.action_width
                obs, _r, term, trunc, info = env.step([(int(r[len(r) // 2]) % w, int(r[len(r) // 2]) // w) for r in rows])
            counts[label] = (info["gen2"]["map_drops"], env._transport.metrics()["app_bytes_delivered"])
        assert counts["on"][1] > 0 and counts["on"][0] > 0      # 전송은 정상 전달했고 그 뒤 믿음 반영 직전에 버려짐
        assert counts["off"][0] == 0
    finally:
        fac.close()
        fac2.close()


# ---------------------------------------------------------------------------------------------------- M7b features
def test_link_state_off_equals_b0():
    assert_off_equals_b0({}, registry=_reg())
    assert_off_equals_b0({"observation": ["link_state_features"]}, registry=_reg(feat_kwargs={"features": ()}))
    with pytest.raises(ValueError):
        LinkStateFeatures(features=("neighbors", "global_queue"))


@pytest.fixture(scope="module")
def m7b_run():
    spec = small_spec(**{"link.train_randomize_spread": 0.2})
    method = {"observation": ["link_state_features"], "training_distribution": ["link_randomizer"]}
    col, policy, bundle, layout, cfg, factory = make_collector(spec, registry=_reg(), method=method, rollout_steps=5)
    buf, last, _a, _r = col.collect()
    yield SimpleNamespace(col=col, policy=policy, bundle=bundle, layout=layout, factory=factory, buf=buf, spec=spec,
                          method=method)
    factory.close()


def test_features_local_and_bounded(m7b_run):
    col, bundle = m7b_run.col, m7b_run.bundle
    aux = m7b_run.buf.stack("link_state_features.aux")
    assert aux.shape[-1] == len(FEATURES) and (aux >= 0).all() and (aux <= 1).all()
    assert_buffer_roundtrip(m7b_run.policy, m7b_run.layout, m7b_run.buf)
    assert_info_class_honest(bundle, col.pending)
    # 현재 상태의 특징을 자기 무선 링크 표와 자기 큐로 다시 계산해 대조
    env = col.env
    row = col.pending["link_state_features.aux"]
    n = env.num_agents
    rate = np.asarray(env._gen2_wire_state.rate_bps)
    np.testing.assert_allclose(row[:, FEATURES.index("neighbors")], (rate > 0).sum(axis=1) / (n - 1), atol=1e-6)
    qb = np.asarray(env._transport._queued_bytes[:n], dtype=float)
    np.testing.assert_allclose(row[:, FEATURES.index("queue")], np.log1p(qb) / np.log1p(1e6), atol=1e-6)
    e2e = env.protocol.name in E2E_ACK_PROTOCOLS
    assert (row[:, FEATURES.index("ack_available")] == (1.0 if e2e else 0.0)).all()


def _fake_env(n=3, h=6, w=6, protocol="e2e_message_arq"):
    transport = SimpleNamespace(_sizes={}, _pending={}, _unack_exhausted=set(), _queued_bytes=[0] * n)
    return SimpleNamespace(beliefs=np.zeros((n, h, w), np.int8), _own_log=[[] for _ in range(n)],
                           transport_clock_s=0.0, _transport=transport, protocol=SimpleNamespace(name=protocol),
                           _gen2_wire_state=SimpleNamespace(rate_bps=np.zeros((n, n))))


def _ctx(env, n=3):
    return StepContext(env=env, obs=np.zeros((n, 5, 3, 3), np.float32), mask=np.ones((n, 9), bool), aux=None,
                       info={}, rng=np.random.default_rng(0), agent_active=np.ones(n, bool))


def test_info_age_and_ack_rate_logic():
    env = _fake_env()
    m = LinkStateFeatures(age_cap_s=10.0, ack_ema=0.5, ack_init=1.0)
    m.reset(_ctx(env))
    k_age, k_ack = FEATURES.index("info_age"), FEATURES.index("ack_rate")
    # 로봇 0이 메시지 두 개를 보냄(대기 중)
    env._transport._sizes = {(0, 1, 1, 1, 0): 10, (0, 2, 1, 2, 0): 10}
    env._transport._pending = {(0, 1, 1, 1, 0): None, (0, 2, 1, 2, 0): None}
    env.beliefs[0, 0, :2] = 1
    env._own_log[0] = [(0, 0, 1), (1, 0, 1)]          # 로봇 0이 스스로 본 칸 두 개: 받은 칸 아님
    env.transport_clock_s = 4.0
    out = m.build(_ctx(env))["link_state_features.aux"]
    assert out[0, k_age] == pytest.approx(0.4) and out[1, k_age] == pytest.approx(0.4)
    assert out[0, k_ack] == 1.0
    # 첫 메시지는 ACK, 둘째는 재전송 소진. 로봇 1이 다른 로봇의 칸 하나를 받음
    env._transport._pending = {}
    env._transport._unack_exhausted = {(0, 2, 1, 2, 0)}
    env.beliefs[1, 3, 3] = 1
    env.transport_clock_s = 6.0
    out = m.build(_ctx(env))["link_state_features.aux"]
    assert out[0, k_ack] == pytest.approx(0.5)          # 1 -> 1 (성공) -> 0.5 (실패), EMA 0.5
    assert out[1, k_age] == 0.0 and out[0, k_age] == pytest.approx(0.6)
    assert_state_roundtrip(m)
    # ACK가 없는 규약: ack_rate 0, ack_available 0
    env2 = _fake_env(protocol="unreliable")
    m2 = LinkStateFeatures()
    m2.reset(_ctx(env2))
    out2 = m2.build(_ctx(env2))["link_state_features.aux"]
    assert (out2[:, k_ack] == 0).all() and (out2[:, FEATURES.index("ack_available")] == 0).all()
    # 비활성 로봇은 0
    ctx = _ctx(env)
    ctx.agent_active = np.array([True, False, True])
    assert (m.build(ctx)["link_state_features.aux"][1] == 0).all()


def test_m7b_resume_matches_uninterrupted(m7b_run):
    """수집기 상태 저장 -> 새 수집기로 복원 -> 계속 수집한 특징이 중단 없는 수집과 같다(모듈 상태 왕복 포함)."""
    spec, method, reg = m7b_run.spec, m7b_run.method, _reg()
    a, *_ra, fa = make_collector(spec, registry=reg, method=method, rollout_steps=3)
    b, *_rb, fb = make_collector(spec, registry=reg, method=method, rollout_steps=3)
    c, *_rc, fc = make_collector(spec, registry=reg, method=method, rollout_steps=3)
    try:
        a.collect()
        ref, *_ = a.collect()
        b.collect()
        c.load_state_dict(b.state_dict())
        got, *_ = c.collect()
        np.testing.assert_array_equal(ref.stack("link_state_features.aux"), got.stack("link_state_features.aux"))
        np.testing.assert_array_equal(ref.stack("actions"), got.stack("actions"))
    finally:
        fa.close(), fb.close(), fc.close()


def test_determinism_and_registry():
    spec = small_spec(**{"link.train_randomize_spread": 0.2, "link.train_map_drop_prob": 0.2})
    method = {"observation": ["link_state_features"], "training_distribution": ["link_randomizer", "message_dropout"]}

    def run():
        col, *_r, fac = make_collector(spec, registry=_reg(), method=method, rollout_steps=3)
        try:
            buf, last, _a, _ro = col.collect()
            return {"aux": buf.stack("link_state_features.aux"), "actions": buf.stack("actions"), "last": last}
        finally:
            fac.close()
    assert_deterministic(run)
    for m in (LinkRandomizer(), MessageDropout(prob=0.2)):
        assert_state_roundtrip(m)
    from sim2d_gen2.experiment import registry
    for name, cls in (("link_randomizer", LinkRandomizer), ("message_dropout", MessageDropout),
                      ("link_state_features", LinkStateFeatures)):
        e = registry.get_module(name)
        assert e.status == "implemented" and e.info_class == "self" and registry.resolve(name) is cls
    bundle = assemble(method)
    assert bundle.info_class == "self" and bundle.extra_aux_dim == len(FEATURES)
