"""M3 특권 critic(``privileged_critic``) 시험: 좌표계, actor 불변, 평가 경로 차단, 롤아웃·PPO·bootstrap 일관성, 끄면 B0."""
from types import SimpleNamespace

import numpy as np
import pytest
import torch

from sim2d_gen2.learn.assembly import assemble
from sim2d_gen2.learn.evaluate import PolicyActor
from sim2d_gen2.learn.modules.m3_privileged import CHANNEL_NAMES, PrivilegedMapCritic, crop_windows
from sim2d_gen2.learn.protocols import StepContext
from sim2d_gen2.learn.testing import (FakeEntry, FakeRegistry, assert_buffer_roundtrip, assert_deterministic,
                                      assert_info_class_honest, assert_off_equals_b0, assert_policy_matches_b0,
                                      assert_state_roundtrip, make_collector)

torch.set_num_threads(2)
METHOD = {"critic": "privileged_critic"}


def _reg(**kwargs):
    return FakeRegistry([FakeEntry("privileged_critic", "critic", PrivilegedMapCritic, info_class="train_privileged",
                                   factory_kwargs=kwargs)])


@pytest.fixture(scope="module")
def collected():
    col, policy, bundle, layout, cfg, factory = make_collector(registry=_reg(), method=METHOD)
    buf, last_values, active, roll = col.collect()
    yield SimpleNamespace(col=col, policy=policy, bundle=bundle, layout=layout, cfg=cfg, factory=factory, buf=buf,
                          last_values=last_values)
    factory.close()


def test_off_equals_b0():
    # 기본 critic(shared_value_head)과 0채널 특권 critic 모두 B0와 같은 파라미터·출력
    assert_off_equals_b0({}, registry=_reg())
    assert_off_equals_b0(METHOD, registry=_reg(channels=()))


def test_channel_validation():
    with pytest.raises(ValueError):
        PrivilegedMapCritic(channels=("gt_free", "nope"))
    with pytest.raises(ValueError):
        PrivilegedMapCritic(channels=("gt_free", "gt_free"))
    assert PrivilegedMapCritic().critic_extra_channels == len(CHANNEL_NAMES)


def test_crop_matches_policy_observation_coordinates(collected):
    """정답 채널의 좌표계 = 정책 관측의 로컬 창(봉인 build_local_obs 규칙). 믿음 지도를 같은 함수로 잘라 관측 채널 0·1과 비교."""
    env = collected.col.env
    obs = collected.col.obs
    window = env.local_window
    pos = np.asarray(env.agent_positions)
    beliefs = np.asarray(env.beliefs)
    assert not np.asarray(env.dyn_occupied).any(), "this check assumes no failed-robot overlay"
    for i in range(obs.shape[0]):
        occ = crop_windows(beliefs[i] == -1, pos[i:i + 1], window, outside=True)[0]
        free = crop_windows(beliefs[i] == 1, pos[i:i + 1], window, outside=False)[0]
        np.testing.assert_array_equal(occ, obs[i, 0] > 0)
        np.testing.assert_array_equal(free, obs[i, 1] > 0)


def test_channels_follow_ground_truth(collected):
    col = collected.col
    env = col.env
    critic = collected.bundle.critic
    ctx = col._ctx()
    real = critic.build(ctx)["privileged_critic.critic_channels"]
    assert real.shape == (env.num_agents, 4, env.local_window, env.local_window)
    k_free, k_obs, k_unk, k_frac = (CHANNEL_NAMES.index(c) for c in CHANNEL_NAMES)
    np.testing.assert_array_equal(real[:, k_free] + real[:, k_obs], 1.0)
    assert ((real[:, k_unk] <= real[:, k_free])).all()
    assert (real[:, k_frac] >= 0).all() and (real[:, k_frac] <= 1).all()
    # 정답 지도를 바꾸면(벽을 모두 자유로) 채널이 바뀐다: 시험이 공허하지 않음
    fake_env = SimpleNamespace(gt_map=np.zeros_like(env.gt_map), agent_positions=env.agent_positions,
                               local_window=env.local_window, beliefs=env.beliefs)
    ctx2 = StepContext(env=fake_env, obs=ctx.obs, mask=ctx.mask, aux=ctx.aux, info=ctx.info, rng=ctx.rng)
    other = critic.build(ctx2)["privileged_critic.critic_channels"]
    assert not np.array_equal(real, other)


def test_actor_ignores_privileged_input(collected):
    """(a) critic 입력(정답 채널)을 바꿔도 actor 로짓은 그대로, 가치는 바뀐다."""
    policy, layout = collected.policy, collected.layout
    batch = layout.step_batch(collected.col.pending, "cpu", model=policy, include_critic=True)
    assert "critic_obs" in batch
    g = torch.Generator().manual_seed(3)
    swapped = dict(batch, critic_obs=torch.rand(batch["critic_obs"].shape, generator=g))
    with torch.no_grad():
        l1, v1 = policy(batch)
        l2, v2 = policy(swapped)
        a1 = policy.actor_logits(batch)
        acting = layout.step_batch(collected.col.pending, "cpu", model=policy, include_critic=False)
        a3 = policy.actor_logits(acting)
    assert torch.equal(l1, l2) and torch.equal(a1, l1) and torch.equal(a3, l1)
    assert not torch.equal(v1, v2)
    # 로짓은 critic 입력에 대한 기울기 경로가 없다(구조적 분리), 가치는 있다
    critic_obs = batch["critic_obs"].clone().requires_grad_(True)
    out_logits, out_values = policy(dict(batch, critic_obs=critic_obs))
    g_logit = torch.autograd.grad(out_logits[out_logits > -1e30].sum(), critic_obs, allow_unused=True)[0]
    g_value = torch.autograd.grad(out_values.sum(), critic_obs, allow_unused=True)[0]
    assert g_logit is None or float(g_logit.abs().sum()) == 0.0
    assert g_value is not None and float(g_value.abs().sum()) > 0.0


def test_shared_parameters_match_b0(collected):
    assert_policy_matches_b0(collected.policy, seed=7)       # make_collector는 seed 7로 정책을 만든다


def test_evaluation_path_never_builds_privileged_input(collected):
    """(b) 평가 행동기는 critic build를 부르지 않고, 학습 밖 문맥의 build는 오류다."""
    bundle, policy, factory = collected.bundle, collected.policy, collected.factory
    critic = bundle.critic
    before = critic.builds
    env = factory.env(factory.ids[0])
    obs, info = env.reset(seed=11)
    actor = PolicyActor(policy, bundle, decoder="argmax")
    for _ in range(2):
        cells = actor(env, obs, info)
        w = env.action_width
        obs, _r, term, trunc, info = env.step([(int(c) % w, int(c) // w) for c in cells])
        if term or trunc:
            break
    assert critic.builds == before
    ctx = StepContext(env=env, obs=obs, mask=np.asarray(info["action_mask"]), aux=info.get("aux"), info=info,
                      rng=np.random.default_rng(0), training=False)
    with pytest.raises(RuntimeError):
        critic.build(ctx)


def test_rollout_ppo_bootstrap_consistent(collected):
    """(c) 수집 때 가치 = PPO 재계산 가치(버퍼 왕복), bootstrap 가치 = 대기 배열(정답 채널 포함)로 다시 계산한 값."""
    buf = collected.buf
    assert "privileged_critic.critic_channels" in buf.keys()
    assert_buffer_roundtrip(collected.policy, collected.layout, buf)
    pending = collected.col.pending
    assert "privileged_critic.critic_channels" in pending
    batch = collected.layout.step_batch(pending, "cpu", model=collected.policy, include_critic=True)
    with torch.no_grad():
        _, v = collected.policy(batch)
    np.testing.assert_allclose(v.numpy(), collected.last_values, atol=1e-6, rtol=0)
    flat = collected.layout.flatten(buf, "cpu", model=collected.policy)
    assert flat["critic_obs"].shape[1] == len(CHANNEL_NAMES)


def test_info_class_declared(collected):
    bundle = collected.bundle
    assert bundle.info_class == "train_privileged"
    assert bundle.critic.info_class == "train_privileged"
    assert_info_class_honest(bundle, collected.col.pending)
    # 레지스트리 표지와 객체 표지가 다르면 조립 오류
    bad = FakeRegistry([FakeEntry("privileged_critic", "critic", PrivilegedMapCritic, info_class="self")])
    with pytest.raises(ValueError):
        assemble(METHOD, bad)


def test_real_registry_entry():
    from sim2d_gen2.experiment import registry
    e = registry.get_module("privileged_critic")
    assert e.info_class == "train_privileged" and e.status == "implemented"
    assert registry.resolve("privileged_critic") is PrivilegedMapCritic
    bundle = assemble(METHOD)
    assert isinstance(bundle.critic, PrivilegedMapCritic) and bundle.info_class == "train_privileged"


def test_state_roundtrip_and_determinism():
    assert_state_roundtrip(PrivilegedMapCritic())

    def run():
        col, policy, bundle, layout, cfg, factory = make_collector(registry=_reg(), method=METHOD, rollout_steps=3)
        try:
            buf, last, _a, _r = col.collect()
            return {"critic": buf.stack("privileged_critic.critic_channels"), "values": buf.stack("values"),
                    "actions": buf.stack("actions"), "last": last}
        finally:
            factory.close()
    assert_deterministic(run)
