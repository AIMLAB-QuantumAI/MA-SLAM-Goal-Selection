"""조립과 spec 어댑터: 이름 해석, 충돌·요구 검사, 빈 조립 = B0, 정보 등급 수집, 오류 메시지, 보류 집합 거부, P 연동."""
import numpy as np
import pytest
import torch

from sim2d_gen2.learn import AssemblyError, assemble, batch_layout, build_policy
from sim2d_gen2.learn.policies import B0Policy, SpatialPolicyV2
from sim2d_gen2.learn.protocols import CriticModule, LossModule, combine_info_classes
from sim2d_gen2.learn.spec_adapter import DEFAULTS, PPO_DEFAULTS, SpecAdapterError, adapt
from sim2d_gen2.learn.testing import (FakeEntry, FakeRegistry, NoOpObservation, ShrinkMask, assert_info_class_honest,
                                      assert_policy_matches_b0, assert_state_roundtrip, small_spec)

torch.set_num_threads(2)


class _Guidance(NoOpObservation):
    pass


class _Critic(CriticModule):
    name, info_class, critic_extra_channels = "priv_critic", "train_privileged", 2

    def build(self, ctx):
        n, _c, h, w = ctx.obs.shape
        return {"priv_critic.critic_channels": np.ones((n, 2, h, w), np.float32)}


class _Loss(LossModule):
    name, info_class = "zero_loss", "heuristic_guided"

    def __call__(self, model, batch, step):
        return batch["logits"].sum() * 0.0, {"value": 0.0}


def _registry():
    return FakeRegistry([
        FakeEntry("noop_obs", "observation", lambda: NoOpObservation("noop_obs")),
        FakeEntry("wide_obs", "observation", lambda: NoOpObservation("wide_obs", extra_channels=2, extra_aux_dim=3)),
        FakeEntry("guide", "observation", lambda: _Guidance("guide", 1, info_class="heuristic_guided"),
                  info_class="heuristic_guided", requires=("teacher",)),
        FakeEntry("liar", "observation", lambda: NoOpObservation("liar", info_class="self"), info_class="heuristic_guided"),
        FakeEntry("priv_critic", "critic", _Critic, info_class="train_privileged"),
        FakeEntry("zero_loss", "losses", _Loss, info_class="heuristic_guided", requires=("module:guide",)),
        FakeEntry("shrink", "mask_modifiers", lambda: ShrinkMask("shrink"), conflicts=("other_mask",)),
        FakeEntry("other_mask", "mask_modifiers", lambda: ShrinkMask("other_mask")),
        FakeEntry("assign", "coordination", None),
    ])


def test_empty_assembly_is_b0():
    b = assemble({}, _registry())
    assert b.is_b0 and b.info_class == "self" and b.policy_name == "b0_masked_cnn" and b.critic is None
    assert b.names["decoder"] == "cell_codec"
    assert type(build_policy(b, map_width=15, map_height=15, hidden_dim=16, env_aux_dim=2)) is B0Policy
    assert assemble(None, _registry()).is_b0


def test_unknown_name_and_slot_errors():
    with pytest.raises(AssemblyError, match="noop_ob.*가까운 후보: noop_obs"):
        assemble({"observation": ["noop_ob"]}, _registry())
    with pytest.raises(AssemblyError, match="observation 슬롯 모듈인데 losses"):
        assemble({"losses": ["noop_obs"]}, _registry())
    with pytest.raises(AssemblyError, match="중복"):
        assemble({"observation": ["noop_obs", "noop_obs"]}, _registry())


def test_conflicts_and_requirements():
    with pytest.raises(AssemblyError, match="함께 쓸 수 없다"):
        assemble({"mask_modifiers": ["shrink", "other_mask"]}, _registry())
    with pytest.raises(AssemblyError, match="teacher"):
        assemble({"observation": ["guide"]}, _registry())
    with pytest.raises(AssemblyError, match="module:guide"):
        assemble({"losses": ["zero_loss"], "teacher": "r1_local_window"}, _registry())
    with pytest.raises(AssemblyError, match="비학습 정책"):
        assemble({"teacher": "noop_obs"}, _registry())
    with pytest.raises(AssemblyError, match="비학습 계획기"):
        assemble({"policy": "r1_local_window"}, _registry())
    with pytest.raises(NotImplementedError, match="3물결"):
        assemble({"coordination": "assign"}, _registry())


def test_info_class_collection_and_marker_check():
    b = assemble({"observation": ["guide"], "losses": ["zero_loss"], "teacher": "r1_local_window"}, _registry())
    assert b.info_class == "heuristic_guided" and b.info_classes["guide"] == "heuristic_guided"
    b = assemble({"critic": "priv_critic"}, _registry())
    assert b.info_class == "train_privileged" and b.critic.name == "priv_critic"
    b = assemble({"critic": "priv_critic", "observation": ["guide"], "teacher": "r1_local_window"}, _registry())
    assert b.info_class == "heuristic_guided+train_privileged"
    assert combine_info_classes([]) == "self"
    with pytest.raises(AssemblyError, match="표지 불일치"):
        assemble({"observation": ["liar"]}, _registry())


def test_extension_widens_b0_and_routes_arrays():
    b = assemble({"observation": ["wide_obs", "noop_obs"], "critic": "priv_critic",
                  "mask_modifiers": ["shrink"]}, _registry())
    assert (b.extra_channels, b.extra_aux_dim, b.critic_extra_channels) == (2, 3, 2)
    torch.manual_seed(8)
    pol = build_policy(b, map_width=15, map_height=15, hidden_dim=16, env_aux_dim=4)
    # I1: 환경 aux(4)는 aux_embed, 모듈 aux(3)는 0 초기화한 extra_aux_embed로 나눠 받는다
    assert isinstance(pol, SpatialPolicyV2) and pol.aux_dim == 4 and pol.extra_aux_dim == 3
    assert pol.critic_encoder is not None
    layout = batch_layout(b)
    assert layout.concat_keys == ["wide_obs.channels"] and layout.aux_keys == ["wide_obs.aux"]
    assert layout.critic_channel_keys == ["priv_critic.critic_channels"]
    n, h = 2, 15
    arrays = {"obs": np.zeros((n, 5, h, h), np.float32), "mask": np.ones((n, h * h), bool),
              "aux": np.zeros((n, 4), np.float32), "wide_obs.channels": np.zeros((n, 2, h, h), np.float32),
              "wide_obs.aux": np.zeros((n, 3), np.float32), "wide_obs.note": np.zeros((n, 1), np.float32),
              "priv_critic.critic_channels": np.ones((n, 2, h, h), np.float32)}
    full = layout.step_batch(arrays, "cpu", model=pol, include_critic=True)
    assert full["obs"].shape == (n, 7, h, h) and full["aux"].shape == (n, 7)
    assert set(full["extras"]) == {"wide_obs.note"} and full["critic_obs"].shape == (n, 2, h, h)
    acting = layout.step_batch(arrays, "cpu", model=pol, include_critic=False)
    assert "critic_obs" not in acting
    assert_info_class_honest(b, arrays)
    logits, value = pol(full)
    assert logits.shape == (n, h * h) and value.shape == (n,)
    # widening keeps the shared trunk at the B0 initialisation of the same seed
    assert_policy_matches_b0(pol, seed=8, extra_channels=2)


def test_module_state_roundtrip_and_bundle_states():
    b = assemble({"observation": ["noop_obs"]}, _registry())
    b.observation[0].calls = 5
    assert_state_roundtrip(b.observation[0])
    states = b.module_states()
    b.observation[0].calls = 0
    b.load_module_states(states)
    assert b.observation[0].calls == 5
    with pytest.raises(ValueError, match="do not match"):
        b.load_module_states({})


# ------------------------------------------------------------------------------------------------ spec adapter
def test_spec_adapter_defaults_budget_and_errors():
    cfg = adapt({"train": {"total_decisions": 1000, "ppo": {"rollout_steps": 128}}}, device_probe=False)
    assert cfg.total_updates() == 8 and cfg.budget()["env_decisions_used"] == 1024
    robots = adapt({"train": {"total_decisions": 4096}, "learn": {"budget_unit": "robot_decisions"}},
                   device_probe=False)
    assert robots.total_updates() == 2                        # 4096 / (128 x 16)
    assert cfg.max_episode_steps == 1200 and cfg.n_robots == 16 and cfg.ppo == PPO_DEFAULTS
    with pytest.raises(SpecAdapterError, match="total_decisions"):
        adapt({}, device_probe=False).total_updates()
    for bad in ({"course": {"train_set": "test_id"}}, {"course": {"select_set": "test_family"}},
                {"train": {"selection_split": "test_external"}, "course": {"select_set": "val_v2"}}):
        with pytest.raises(SpecAdapterError, match="F10"):
            adapt(bad, device_probe=False)
    with pytest.raises(SpecAdapterError, match="F11"):
        adapt({"train": {"selection_split": "train_v2"}}, device_probe=False)
    with pytest.raises(SpecAdapterError, match="learn.typo"):
        adapt({"learn": {"typo": 1}}, device_probe=False)
    with pytest.raises(NotImplementedError, match="I0"):
        adapt({"link": {"info_structure": "I2"}}, device_probe=False)
    with pytest.raises(NotImplementedError, match="bc_pretrain"):
        adapt({"train": {"stages": ["bc_pretrain", "ppo"]}}, device_probe=False)
    warn = adapt({"team": {"n_robot": 3}}, device_probe=False)
    assert any("team.n_robot" in w for w in warn.warnings)
    assert adapt(small_spec(), device_probe=False).device == "cpu"


def test_spec_adapter_accepts_p_experiment_spec():
    exp = pytest.importorskip("sim2d_gen2.experiment")
    spec = exp.ExperimentSpec()
    data = spec.to_dict()
    cfg = adapt(data, device_probe=False)
    assert cfg.p_spec_sha256() == spec.spec_sha256()
    consumed = {"team": ("n_robots", "spawn_mode", "suite_team_profile"),
                "course": ("suite_name", "train_set", "select_set", "families", "train_max_maps", "map_seed_policy",
                           "map_seed", "map_shape_wh"),
                "link": ("train_profiles", "train_protocols", "train_encoding", "train_randomize_spread",
                         "train_map_drop_prob", "info_structure"),
                "method": ("observation", "policy", "critic", "losses", "mask_modifiers", "training_distribution",
                           "coordination", "comms", "decoder", "teacher"),
                "train": ("total_decisions", "seeds", "ppo", "eval_interval", "selection_rule", "selection_split",
                          "stages", "device"),
                "eval": ("horizon", "coverage_target", "seeds_per_map", "eval_seed_base", "decoder", "temperature")}
    for section, keys in consumed.items():                    # the adapter's defaults track P's defaults
        for key in keys:
            assert DEFAULTS[section][key] == data[section][key], f"default drift at {section}.{key}"
    assert adapt(spec, device_probe=False).method["policy"] == "b0_masked_cnn"   # object with to_dict()
    try:
        smoke = exp.ExperimentSpec.preset("smoke")
    except Exception as exc:  # noqa: BLE001 - P's presets may still change
        pytest.skip(f"P preset 'smoke' unavailable: {exc}")
    cfg = adapt(smoke.to_dict(), device_probe=False)
    assert cfg.n_robots == smoke.team.n_robots
    bundle = assemble(cfg.method)
    assert bundle.is_b0
