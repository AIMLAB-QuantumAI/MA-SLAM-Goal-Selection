"""롤아웃: 3대 Gen3Env에서 수 결정 수집, 버퍼 shape, 코덱 왕복, 마스크 수정기 안전장치, 에피소드 조건 적용(프로필·규약
덮어쓰기가 실제 반영), 특권 입력이 평가 경로에 없음, 버퍼 왕복, 결정성. CPU, 실제 지도 스위트(val/train 소수)."""
import numpy as np
import pytest
import torch

from sim2d_gen3.env import Gen3Env
from sim2d_gen3.learn.evaluate import evaluate_policy
from sim2d_gen3.learn.modules.b0 import CellCodec
from sim2d_gen3.learn.protocols import CriticModule, EpisodeConditions, StepContext, TrainingDistribution
from sim2d_gen3.learn.rollout import prepare_step
from sim2d_gen3.learn.testing import (FakeEntry, FakeRegistry, NoOpObservation, ShrinkMask, assert_buffer_roundtrip,
                                      assert_deterministic, assert_info_class_honest, assert_mask_valid, make_collector,
                                      small_spec)

torch.set_num_threads(2)
SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)


class GroundTruthCritic(CriticModule):
    """M3 같은 특권 critic의 더미: 정답 지도를 critic 채널로. 평가 문맥(training=False)에서 불리면 실패한다."""

    name, info_class, critic_extra_channels = "gt_critic", "train_privileged", 1

    def __init__(self):
        self.calls = 0

    def build(self, ctx):
        assert ctx.training, "privileged critic input built outside training"
        self.calls += 1
        n, _c, h, w = ctx.obs.shape
        return {"gt_critic.critic_channels": np.full((n, 1, h, w), float(ctx.env.gt_map.mean()), np.float32)}


class FixedConditions(TrainingDistribution):
    name, info_class = "fixed_conditions", "self"

    def sample(self, rng, episode_index, base=None):
        return base.with_(link_profile="sub_ghz_lowrate", protocol="unreliable")


def _registry():
    return FakeRegistry([
        FakeEntry("noop_obs", "observation", lambda: NoOpObservation("noop_obs", extra_channels=1, extra_aux_dim=2)),
        FakeEntry("shrink_half", "mask_modifiers", lambda: ShrinkMask("shrink_half", keep=0.5)),
        FakeEntry("shrink_all", "mask_modifiers", lambda: ShrinkMask("shrink_all", keep=0.0)),
        FakeEntry("gt_critic", "critic", GroundTruthCritic, info_class="train_privileged"),
        FakeEntry("fixed_conditions", "training_distribution", FixedConditions),
    ])


def test_collect_buffer_shapes_and_codec():
    col, policy, bundle, layout, cfg, factory = make_collector(registry=_registry(), rollout_steps=4)
    buf, last_values, last_active, roll = col.collect()
    n, w = cfg.n_robots, col.env.local_window
    assert len(buf) == 4 and buf.stack("obs").shape == (4, n, 5, w, w)
    assert buf.stack("mask").shape == (4, n, w * w) and buf.stack("actions").shape == (4, n)
    assert buf.stack("aux").shape[:2] == (4, n) and last_values.shape == (n,) and last_active.shape == (n,)
    assert np.take_along_axis(buf.stack("mask"), buf.stack("actions")[..., None], axis=2).all()
    assert len(col.history) == 4 and np.array_equal(np.stack(col.history), buf.stack("actions"))   # CellCodec: same
    codec = CellCodec()
    ctx = col._ctx()
    ctx.env_mask = np.asarray(col.info["action_mask"], bool)
    cells = np.array([0, 5, w * w - 1])
    assert np.array_equal(codec.decode(codec.encode(cells, ctx), ctx), cells)
    assert codec.n_actions(ctx) == w * w and np.array_equal(codec.mask(ctx), ctx.env_mask)
    diff = assert_buffer_roundtrip(policy, layout, buf)
    print("buffer roundtrip max diff", diff)
    factory.close()


def test_noop_observation_module_reaches_buffer_and_policy():
    spec = small_spec()
    col, policy, bundle, layout, cfg, factory = make_collector(spec, registry=_registry(),
                                                               method={"observation": ["noop_obs"]})
    buf, *_ = col.collect()
    assert "noop_obs.channels" in buf.keys() and "noop_obs.aux" in buf.keys()
    assert bundle.observation[0].calls == 5                  # 4 decisions + the bootstrap state: one build per state
    assert layout.concat_keys == ["noop_obs.channels"] and policy.extra_channels == 1
    assert_buffer_roundtrip(policy, layout, buf)
    factory.close()


def test_mask_modifier_and_safety_net():
    col, policy, bundle, layout, cfg, factory = make_collector(registry=_registry(),
                                                               method={"mask_modifiers": ["shrink_half"]})
    buf, *_ = col.collect()
    env_mask_counts = buf.stack("mask").sum(axis=2)
    assert (env_mask_counts >= 1).all() and col.stats.get("mask_reverts", 0) == 0
    ctx = col._ctx()
    out = assert_mask_valid(bundle.mask_modifiers[0], ctx, np.asarray(col.info["action_mask"], bool))
    assert out.sum() < np.asarray(col.info["action_mask"]).sum()
    factory.close()
    col, policy, bundle, layout, cfg, factory = make_collector(registry=_registry(),
                                                               method={"mask_modifiers": ["shrink_all"]})
    buf, *_ = col.collect()
    assert col.stats["mask_reverts"] > 0 and col.stats["mask_reverts.shrink_all"] == col.stats["mask_reverts"]
    assert (buf.stack("mask").sum(axis=2) >= 1).all()        # reverted rows keep the codec mask

    class Adder:
        name, info_class = "adder", "self"

        def __call__(self, mask, ctx):
            return np.ones_like(mask)
    bundle.mask_modifiers = [Adder()]
    with pytest.raises(ValueError, match="added actions"):
        prepare_step(bundle, col._ctx(), include_critic=True)
    factory.close()


def test_episode_conditions_override_is_applied_and_reverts():
    env = Gen3Env(num_agents=3, link_profile="wifi24_office", **SMALL)
    obs0, info0 = env.reset(seed=4)
    assert info0["gen2"]["link_profile"] == "wifi24_office" and info0["gen2"]["protocol"] == "e2e_message_arq"
    cond = EpisodeConditions(map_id="x", link_profile="sub_ghz_lowrate", protocol="unreliable", map_drop_prob=0.5)
    _, info1 = env.reset(seed=4, options=cond.env_options())
    assert info1["gen2"]["link_profile"] == "sub_ghz_lowrate" and info1["gen2"]["protocol"] == "unreliable"
    assert info1["gen2"]["map_drop_prob"] == 0.5 and env.link_profile.name == "sub_ghz_lowrate"
    obs2, info2 = env.reset(seed=4)                           # no override: back to the constructor values
    assert info2["gen2"]["link_profile"] == "wifi24_office" and info2["gen2"]["map_drop_prob"] == 0.0
    assert np.array_equal(obs0, obs2) and info2["gen2"]["link_seed"] == info0["gen2"]["link_seed"]
    with pytest.raises(ValueError, match="unknown gen3 episode override"):
        env.reset(seed=1, options={"gen2": {"profile": "x"}})
    with pytest.raises(ValueError, match="map_drop_prob"):
        env.reset(seed=1, options={"gen2": {"map_drop_prob": 1.0}})


def test_map_drop_drops_delivered_map_messages():
    def run(p):
        env = Gen3Env(num_agents=3, link_profile="wifi5_office", **SMALL)
        env.reset(seed=2, options={"gen2": {"map_drop_prob": p}})
        h = env.local_window // 2
        for _ in range(3):
            env.step([(h + 2, h)] * 3)
        return env.gen3_summary()["map_drops"], env._transport.metrics()["app_bytes_delivered"]
    drops0, delivered0 = run(0.0)
    drops9, _ = run(0.95)
    assert drops0 == 0 and delivered0 > 0
    assert drops9 > 0


def test_collector_applies_sampled_conditions():
    col, policy, bundle, layout, cfg, factory = make_collector(registry=_registry(),
                                                               method={"training_distribution": ["fixed_conditions"]})
    col.collect()
    assert col.env.link_profile.name == "sub_ghz_lowrate" and col.env.protocol.name == "unreliable"
    assert col.info["gen2"]["protocol"] == "unreliable"
    assert set(col.condition_counts) == {"sub_ghz_lowrate|unreliable"}
    factory.close()
    col, *_rest, factory = make_collector(registry=_registry())
    seen = {col.sample_conditions(i).describe()["link_profile"] for i in range(12)}
    assert seen == {"wifi5_office", "wifi24_office"}         # core default samples link.train_profiles
    assert all(col.sample_conditions(i).map_id in factory.ids for i in range(12))
    factory.close()


def test_privileged_critic_is_training_only():
    spec = small_spec(**{"eval.horizon": 3})
    col, policy, bundle, layout, cfg, factory = make_collector(spec, registry=_registry(),
                                                               method={"critic": "gt_critic"})
    buf, last_values, *_ = col.collect()
    assert "gt_critic.critic_channels" in buf.keys() and policy.critic_encoder is not None
    flat = layout.flatten(buf, "cpu", model=policy)
    assert flat["critic_obs"].shape[1] == 1 and "gt_critic.critic_channels" not in flat["extras"]
    assert_info_class_honest(bundle, col.pending)
    assert_buffer_roundtrip(policy, layout, buf)
    calls = bundle.critic.calls
    rows = evaluate_policy(policy, bundle, cfg=cfg, seeds=[0], max_maps=1, horizon=2)
    assert len(rows) == 1 and bundle.critic.calls == calls   # evaluation never builds critic inputs
    assert rows[0]["policy_meta"]["info_class"] == "train_privileged"
    factory.close()


def test_rollout_is_deterministic_for_a_seed():
    def run():
        col, policy, bundle, layout, cfg, factory = make_collector(registry=_registry(), seed=13,
                                                                   method={"mask_modifiers": ["shrink_half"]})
        buf, last_values, *_ = col.collect()
        out = {k: buf.stack(k) for k in buf.keys()}
        out["rewards"] = np.stack(buf.rewards)
        out["last_values"] = last_values
        factory.close()
        return out
    assert_deterministic(run)
