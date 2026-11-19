"""M2a·M2b·M2c 휴리스틱 안내 모듈과 R1 교사 시험(CPU, 시험당 60초 이내).

계약 점검(``sim2d_gen3.learn.testing``): 끄면 B0와 같음, 결정성, 정보 등급 표지, 상태·버퍼 왕복. 모듈 고유 점검: R1 동일성
(원본 ``scripts/posttraining_frontier.select_actions``와 같은 목표), 경로 유효성, 채널 정렬, 0 초기화 잔차에서 argmax가
R1과 같음, 잔차가 사전을 이길 수 있음, BC 가중치 감쇠 일정, 가중치 0이면 PPO와 비트 단위로 같음, DAgger 누적,
``bc_runner`` 수십 결정 스모크(E1과 E2 체크포인트가 다른 이름으로 남고 평가기가 읽음).
"""
from __future__ import annotations

import copy
import json

import numpy as np
import pytest
import torch

from sim2d_gen3.learn.capacity import CapacityMeter
from sim2d_gen3.learn.modules.m2_guidance import (DEFAULTS, BCAuxLoss, DAggerCollector, DAggerDataset,
                                                  HeuristicGuidanceChannels, ResidualLogitPolicy,
                                                  behavior_cloning_epoch, beta_schedule, teacher_requirements,
                                                  total_updates_from_context)
from sim2d_gen3.learn.modules.r1_teacher import (REASON_EMPTY, REASON_OK, REASON_SINGLE, REASON_UNREACHABLE,
                                                 R1Teacher, reference_select)
from sim2d_gen3.learn.protocols import StepContext
from sim2d_gen3.learn.testing import (FakeEntry, FakeRegistry, assert_buffer_roundtrip, assert_deterministic,
                                      assert_info_class_honest, assert_off_equals_b0, assert_policy_matches_b0,
                                      assert_state_roundtrip, make_collector, small_spec)

TEACHER = "r1_local_window"
HG = "heuristic_guided"
torch.set_num_threads(1)


def registry(**policy_kwargs) -> FakeRegistry:
    return FakeRegistry([
        FakeEntry("heuristic_guidance_channels", "observation", HeuristicGuidanceChannels, info_class=HG,
                  requires=("teacher",)),
        FakeEntry("residual_logits", "policy", ResidualLogitPolicy, info_class=HG,
                  requires=("teacher", "slot:decoder=cell_codec"), factory_kwargs=dict(policy_kwargs)),
        FakeEntry("bc_aux", "losses", BCAuxLoss, info_class=HG, requires=("teacher",)),
    ])


M2A = {"observation": ["heuristic_guidance_channels"], "teacher": TEACHER}
M2B = {"policy": "residual_logits", "teacher": TEACHER}
M2C = {"losses": ["bc_aux"], "teacher": TEACHER}


class _NoEnv:
    """환경 접근을 막는 표지: 교사·모듈이 ctx.env를 건드리면 실패한다(E17)."""

    def __getattr__(self, item):
        raise AssertionError(f"module touched env.{item}")


def _ctx(obs, mask, meter=None, info=None):
    info = info if info is not None else {"action_mask": mask}
    return StepContext(env=_NoEnv(), obs=obs, mask=mask, aux=None, info=info, rng=np.random.default_rng(0),
                       env_mask=mask, meter=meter)


def _env_states(steps: int = 6):
    """B0 수집기로 실제 Gen3Env 상태(obs, 환경 마스크)를 모은다."""
    col, policy, bundle, layout, cfg, factory = make_collector(spec=small_spec(**{"train.ppo.rollout_steps": steps}),
                                                               rollout_steps=steps)
    buf, *_ = col.collect()
    obs, mask = buf.stack("obs"), buf.stack("mask")
    factory.close()
    return obs.reshape(-1, *obs.shape[2:]), mask.reshape(-1, mask.shape[-1])


@pytest.fixture(scope="module")
def env_states():
    return _env_states()


# ---------------------------------------------------------------------------------------------------- R1 teacher
def test_r1_identity_random_and_paths():
    rng = np.random.default_rng(1)
    teacher = R1Teacher()
    for trial in range(80):
        w, n = int(rng.choice([5, 7, 9, 33])), 4
        occ = (rng.random((n, w, w)) < 0.2).astype(np.float32)
        free = ((rng.random((n, w, w)) < 0.6) & (occ == 0)).astype(np.float32)
        if trial % 2 == 0:
            free[:, w // 2, w // 2], occ[:, w // 2, w // 2] = 1, 0
        obs = np.zeros((n, 5, w, w), np.float32)
        obs[:, 0], obs[:, 1] = occ, free
        mask = rng.random((n, w * w)) < rng.choice([0.02, 0.3, 0.9])
        mask[:, 0] |= ~mask.any(1)
        out = teacher(obs, mask)
        np.testing.assert_array_equal(out.goals, reference_select(obs, mask))
        for i in range(n):
            path = out.path(i)
            if not path:
                assert out.reasons[i] in (REASON_UNREACHABLE, REASON_SINGLE)
                continue
            assert path[0] == (w // 2) * w + w // 2 and path[-1] == out.goals[i]
            for a, b in zip(path, path[1:]):
                assert abs(a // w - b // w) + abs(a % w - b % w) == 1
                assert free.reshape(n, -1)[i, b] == 1
            assert len(path) - 1 == len(set(path)) - 1          # 최단 경로: 같은 칸을 두 번 지나지 않음


def test_r1_identity_on_env_states(env_states):
    obs, mask = env_states
    out = R1Teacher()(obs, mask)
    np.testing.assert_array_equal(out.goals, reference_select(obs, mask))
    assert (out.reasons == REASON_OK).any()


def test_r1_reason_codes_and_no_env_access():
    w = 5
    obs = np.zeros((3, 5, w, w), np.float32)
    obs[:, 1, 2, 2] = 1                                  # 중심만 빈 칸: 다른 칸은 도달 불가
    mask = np.zeros((3, w * w), bool)
    mask[0, [3, 7]] = True                               # 도달 불가 둘 -> 가장 낮은 번호
    mask[1, 9] = True                                    # 하나 -> 그 칸
    out = R1Teacher()(obs, mask)                         # 2번 행: 빈 마스크
    assert out.goals.tolist() == [3, 9, -1]
    assert out.reasons.tolist() == [REASON_UNREACHABLE, REASON_SINGLE, REASON_EMPTY]
    assert out.path(0) == [] and out.path(2) == []
    meter = CapacityMeter()
    t = R1Teacher()
    t.from_context(_ctx(obs[:2], mask[:2], meter=meter), meter_name="r1_test")
    assert meter.planner_calls["r1_test"] == 1 and meter.planner_seconds["r1_test"] >= 0
    assert t.calls == 1 and t.rows == 2


# ---------------------------------------------------------------------------------------------------- M2a
def test_m2a_channel_alignment(env_states):
    obs, mask = env_states
    module = HeuristicGuidanceChannels()
    out = module.build(_ctx(obs, mask))
    ch = out["heuristic_guidance_channels.channels"]
    n, _, w, _ = obs.shape
    assert ch.shape == (n, 2, w, w) and ch.dtype == np.float32
    teacher = R1Teacher()(obs, mask)
    for i in range(n):
        g = int(out["heuristic_guidance_channels.goal"][i])
        assert g == teacher.goals[i] and out["heuristic_guidance_channels.goal_in_window"][i]
        gy, gx = divmod(g, w)
        assert ch[i, 0].sum() == 1 and ch[i, 0, gy, gx] == 1          # 같은 (y, x) 좌표계
        assert mask[i, g]
        path = teacher.path(i)
        assert ch[i, 1].sum() == len(path)
        for cell in path:
            y, x = divmod(cell, w)
            assert ch[i, 1, y, x] == 1 and obs[i, 1, y, x] == 1         # 경로 칸은 관측의 빈 칸
        if path:
            assert ch[i, 1, w // 2, w // 2] == 1                       # 시작 = 로봇이 있는 창 중심
    assert np.isin(ch, (0.0, 1.0)).all()
    no_start = HeuristicGuidanceChannels(path_include_start=False).build(_ctx(obs, mask))
    assert (no_start["heuristic_guidance_channels.channels"][:, 1].sum(axis=(1, 2))
            == np.maximum(ch[:, 1].sum(axis=(1, 2)) - 1, 0)).all()


def test_m2a_contract_in_collector():
    reg = registry()
    assert_off_equals_b0({}, registry=reg)                              # 끈 상태(모듈 없음) = B0
    col, policy, bundle, layout, cfg, factory = make_collector(registry=reg, method=M2A)
    buf, *_ = col.collect()
    assert bundle.info_class == HG and bundle.extra_channels == 2
    assert "heuristic_guidance_channels.channels" in buf.keys()
    assert buf.stack("heuristic_guidance_channels.channels").shape[2] == 2
    assert_policy_matches_b0(policy, seed=7, extra_channels=2)          # 0 초기화 추가 줄기: 시작 시 B0와 같은 함수
    assert_info_class_honest(bundle, col.pending)
    assert_buffer_roundtrip(policy, layout, buf)
    assert col.meter.planner_calls[f"{TEACHER}@heuristic_guidance_channels"] >= 4
    module = bundle.observation[0]
    assert_state_roundtrip(module)
    req = teacher_requirements(bundle, policy)
    assert req["needs_teacher_at_inference"] and req["teacher_at_inference_modules"] == ["heuristic_guidance_channels"]
    factory.close()


def test_m2a_deterministic():
    reg = registry()

    def run():
        col, _p, _b, _l, _c, factory = make_collector(registry=reg, method=M2A)
        buf, last, _a, _r = col.collect()
        factory.close()
        return {**{k: buf.stack(k) for k in buf.keys()}, "last": last}

    assert_deterministic(run)


def test_m2a_spec_module_args():
    ctx = {"method": {"module_args": {"heuristic_guidance_channels": {"path_include_start": False}}}}
    assert HeuristicGuidanceChannels(context=ctx).path_include_start is False
    with pytest.raises(ValueError):
        HeuristicGuidanceChannels(context={"method": {"module_args": {"heuristic_guidance_channels": {"typo": 1}}}})


# ---------------------------------------------------------------------------------------------------- M2b
def test_m2b_off_equals_b0():
    reg = registry(prior_scale=0.0, zero_init_residual=False)
    assert_off_equals_b0({"policy": "residual_logits", "teacher": TEACHER}, registry=reg)


def test_m2b_zero_init_argmax_matches_r1(env_states):
    obs, mask = env_states
    w = obs.shape[-1]
    ref = reference_select(obs, mask)
    batch = {"obs": torch.as_tensor(obs), "mask": torch.as_tensor(mask), "extras": {}}
    for scale in (0.5, 2.0, DEFAULTS["residual_logits"]["prior_scale"][0]):
        torch.manual_seed(3)
        pol = ResidualLogitPolicy(map_width=w, map_height=w, hidden_dim=16, prior_scale=scale)
        with torch.no_grad():
            assert float(pol.residual_logits(batch).abs().max()) == 0.0   # 잔차 0에서 시작
            logits = pol.actor_logits(batch)
            np.testing.assert_array_equal(logits.argmax(-1).numpy(), ref)
            probs = torch.softmax(logits, -1)
        n_valid = mask.sum(1)
        expect = np.exp(scale) / (np.exp(scale) + n_valid - 1)          # 범주형 표집 확률(argmax와 다름)
        np.testing.assert_allclose(probs[np.arange(len(ref)), ref].numpy(), expect, rtol=1e-4)
    torch.manual_seed(3)
    from sim2d_gen3.learn.policies import B0Policy
    b0 = B0Policy(map_width=w, map_height=w, hidden_dim=16)
    torch.manual_seed(3)
    pol = ResidualLogitPolicy(map_width=w, map_height=w, hidden_dim=16)
    own = pol.state_dict()
    for k, v in b0.state_dict().items():                               # 마지막 actor 층만 다르다(0)
        if k.startswith("actor_head.2"):
            assert float(own[k].abs().max()) == 0.0
        else:
            assert torch.equal(own[k], v), k


def test_m2b_residual_can_overcome_prior(env_states):
    obs, mask = env_states
    w = obs.shape[-1]
    i = 0
    ref = int(reference_select(obs[i:i + 1], mask[i:i + 1])[0])
    target = int(next(a for a in np.flatnonzero(mask[i]) if a != ref))
    torch.manual_seed(0)
    pol = ResidualLogitPolicy(map_width=w, map_height=w, hidden_dim=16)
    batch = {"obs": torch.as_tensor(obs[i:i + 1]), "mask": torch.as_tensor(mask[i:i + 1]), "extras": {}}
    opt = torch.optim.Adam(pol.parameters(), lr=0.05)
    for _ in range(300):                                                # 합성 보상: target 행동에 이득 +1
        logp = torch.log_softmax(pol.actor_logits(batch), -1)[0, target]
        opt.zero_grad()
        (-logp).backward()
        opt.step()
        with torch.no_grad():
            if int(pol.actor_logits(batch).argmax(-1)) == target:
                break
    with torch.no_grad():
        assert int(pol.actor_logits(batch).argmax(-1)) == target         # 잔차가 사전(8)을 넘었다


def test_m2b_contract_in_collector():
    from sim2d_gen3.learn.ppo import PPOHyper, compute_gae_buffer, ppo_update
    reg = registry()
    col, policy, bundle, layout, cfg, factory = make_collector(registry=reg, method=M2B)
    assert isinstance(policy, ResidualLogitPolicy) and bundle.info_class == HG
    buf, last, last_active, _r = col.collect()
    assert_buffer_roundtrip(policy, layout, buf)
    assert_info_class_honest(bundle, col.pending)
    # 시작 시점: 버퍼 행동의 대부분이 R1 선택(표집이라 전부는 아님), argmax는 전부 R1
    obs, mask = buf.stack("obs"), buf.stack("mask")
    flat = layout.flatten(buf, "cpu", model=policy)
    with torch.no_grad():
        np.testing.assert_array_equal(policy.actor_logits(flat).argmax(-1).numpy(),
                                      reference_select(obs.reshape(-1, *obs.shape[2:]), mask.reshape(-1, mask.shape[-1])))
    hp = PPOHyper(ppo_epochs=1, minibatch_size=8, total_updates=2)
    adv, ret = compute_gae_buffer(buf, last, hp, "cpu", last_active=last_active)
    stats = ppo_update(policy, torch.optim.Adam(policy.parameters(), lr=1e-3), buf, adv, ret, hp, "cpu", 1,
                       layout=layout)
    assert np.isfinite(stats["policy_loss"])
    assert policy.teacher.calls > 0
    req = teacher_requirements(bundle, policy)
    assert req["needs_teacher_at_inference"] and req["teacher_at_inference_modules"] == ["residual_logits"]
    factory.close()

    def run():
        c, *_rest, f = make_collector(registry=reg, method=M2B)
        b, lv, _a, _r = c.collect()
        f.close()
        return {**{k: b.stack(k) for k in b.keys()}, "last": lv}

    assert_deterministic(run)


# ---------------------------------------------------------------------------------------------------- M2c
def test_bcaux_schedule_and_context_total():
    lin = BCAuxLoss(weight0=1.0, decay="linear", decay_fraction=0.5, total_updates=10)
    assert [round(lin.weight(s), 6) for s in (1, 2, 3, 6, 7, 10)] == [1.0, 0.8, 0.6, 0.0, 0.0, 0.0]
    exp = BCAuxLoss(weight0=2.0, decay="exponential", decay_fraction=0.5, total_updates=10)
    w = [exp.weight(s) for s in range(1, 11)]
    assert w[0] == 2.0 and all(a >= b for a, b in zip(w, w[1:])) and w[5] == 0.0
    assert abs(exp.weight(3) - 2.0 * 0.01 ** (0.2 / 0.5)) < 1e-12
    assert BCAuxLoss(weight0=0.3, decay="constant").weight(99) == 0.3
    with pytest.raises(ValueError):
        BCAuxLoss(decay="cosine")
    from sim2d_gen3.learn.evaluate import context_of
    from sim2d_gen3.learn.spec_adapter import adapt
    for over in ({}, {"learn.budget_unit": "robot_decisions", "train.total_decisions": 100},
                 {"learn.total_updates": 3}):
        cfg = adapt(small_spec(**over), device_probe=False)
        assert total_updates_from_context(context_of(cfg)) == cfg.total_updates()
    ctx = {"method": {"module_args": {"bc_aux": {"weight0": 0.2, "decay": "exponential"}}}, "learn": {"total_updates": 4}}
    m = BCAuxLoss(context=ctx)
    assert (m.weight0, m.decay, m.total_updates) == (0.2, "exponential", 4)


def test_bcaux_zero_weight_equals_ppo_and_loss_learns():
    from sim2d_gen3.learn.ppo import PPOHyper, compute_gae_buffer, ppo_update
    col, policy, bundle, layout, cfg, factory = make_collector()
    buf, last, last_active, _r = col.collect()
    factory.close()
    hp = PPOHyper(ppo_epochs=2, minibatch_size=4, total_updates=2)
    adv, ret = compute_gae_buffer(buf, last, hp, "cpu", last_active=last_active)
    states = []
    for losses in ([], [BCAuxLoss(weight0=0.0, total_updates=2)]):
        p = copy.deepcopy(policy)
        opt = torch.optim.Adam(p.parameters(), lr=3e-4, eps=1e-5)
        loss_list = list(losses)
        for m in loss_list:
            m.on_rollout(buf, 1)
        ppo_update(p, opt, buf, adv, ret, hp, "cpu", 1, layout=layout, losses=loss_list,
                   generator=torch.Generator().manual_seed(5))
        states.append(p.state_dict())
    for k in states[0]:
        assert torch.equal(states[0][k], states[1][k]), k                # 가중치 0이면 PPO와 비트 단위로 같다
    # 켠 상태: on_rollout 라벨(색인 경로)과 직접 계산이 같은 손실, BC 단계로 교차 엔트로피가 줄어든다
    bc = BCAuxLoss(weight0=1.0, decay="constant", total_updates=2)
    bc.on_rollout(buf, 1)
    assert 0.0 <= bc.rollout_stats["rollout_agree"] <= 1.0
    flat = layout.flatten(buf, "cpu", model=policy)
    p = copy.deepcopy(policy)
    opt = torch.optim.Adam(p.parameters(), lr=1e-3)
    idx = torch.arange(flat["obs"].shape[0])
    first = None
    for _ in range(12):
        logits, _v = p(flat)
        loss_a, st = bc(p, dict(flat, logits=logits, index=idx), 1)
        if first is None:
            loss_b, _st = bc(p, dict(flat, logits=logits), 2)            # 색인 없음 -> 직접 계산 경로
            assert abs(loss_a.item() - loss_b.item()) < 1e-6
            first = st["ce"]
        opt.zero_grad()
        loss_a.backward()
        opt.step()
    assert st["ce"] < first and st["agree"] >= 0.0


def test_bcaux_contract_in_collector():
    from sim2d_gen3.learn.ppo import PPOHyper, compute_gae_buffer, ppo_update
    reg = registry()
    assert_off_equals_b0({}, registry=reg)
    col, policy, bundle, layout, cfg, factory = make_collector(registry=reg, method=M2C)
    assert bundle.info_class == HG and len(bundle.losses) == 1
    loss = bundle.losses[0]
    assert loss.total_updates == cfg.total_updates() and not loss.needs_teacher_at_inference
    buf, last, last_active, _r = col.collect()
    assert_buffer_roundtrip(policy, layout, buf)
    loss.on_rollout(buf, 1)
    hp = PPOHyper(ppo_epochs=1, minibatch_size=8, total_updates=cfg.total_updates())
    adv, ret = compute_gae_buffer(buf, last, hp, "cpu", last_active=last_active)
    stats = ppo_update(policy, torch.optim.Adam(policy.parameters(), lr=3e-4), buf, adv, ret, hp, "cpu", 1,
                       layout=layout, losses=bundle.losses)
    assert stats["loss.bc_aux.weight"] > 0 and "loss.bc_aux.ce" in stats
    assert_info_class_honest(bundle, col.pending)
    assert_state_roundtrip(loss)
    assert not teacher_requirements(bundle, policy)["needs_teacher_at_inference"]
    factory.close()


def test_dagger_dataset_and_beta():
    ds = DAggerDataset(capacity=5)
    ds.add({"obs": np.full((3, 5, 3, 3), 0.5, np.float32), "mask": np.ones((3, 9), bool)}, np.array([0, 1, 2]))
    ds.add({"obs": np.ones((4, 5, 3, 3), np.float32), "mask": np.ones((4, 9), bool)}, np.array([3, 4, 5, 6]))
    arrays, labels = ds.materialize()
    assert len(ds) == 5 and ds.dropped == 2 and labels.tolist() == [2, 3, 4, 5, 6]
    assert arrays["obs"].dtype == np.float16 and float(arrays["obs"][0, 0, 0, 0]) == 0.5
    # I1: float16에서 정확하지 않은 관측(4대 팀의 1/3, 2/3 등)은 오류 대신 그 묶음만 float32로 보존한다
    ds.add({"obs": np.full((1, 5, 3, 3), 0.1234567, np.float32), "mask": np.ones((1, 9), bool)}, np.array([7]))
    arrays, labels = ds.materialize()
    assert arrays["obs"].dtype == np.float32 and float(arrays["obs"][-1, 0, 0, 0]) == np.float32(0.1234567)
    assert float(arrays["obs"][0, 0, 0, 0]) == 1.0 and labels.tolist() == [3, 4, 5, 6, 7]
    with pytest.raises(ValueError):
        ds.add({"obs": np.ones((1, 5, 3, 3), np.float32)}, np.array([0]))
    assert [beta_schedule("indicator", i) for i in range(3)] == [1.0, 0.0, 0.0]
    assert [beta_schedule("exponential", i) for i in range(3)] == [1.0, 0.5, 0.25]


def _dagger_parts(seed=7):
    from sim2d_gen3.learn.rollout import DefaultTrainingDistribution
    col, policy, bundle, layout, cfg, factory = make_collector(registry=registry(), method=M2C, seed=seed)
    base = DefaultTrainingDistribution(factory.ids, cfg.link["train_profiles"], cfg.link["train_protocols"],
                                       cfg.link["train_encoding"])
    meter = CapacityMeter()
    dagger = DAggerCollector(bundle=bundle, policy=policy, layout=layout, factory=factory, base_distribution=base,
                             seed=seed, meter=meter)
    return dagger, policy, layout, factory, meter


def test_dagger_collector_accumulates_and_bc_fits():
    dagger, policy, layout, factory, meter = _dagger_parts()
    ds = DAggerDataset(capacity=10_000)
    s1 = dagger.collect(4, 1.0, ds)
    n1 = len(ds)
    assert n1 > 0 and s1["teacher_exec_frac"] == 1.0
    s2 = dagger.collect(4, 0.0, ds)
    assert len(ds) > n1 and s2["teacher_exec_frac"] == 0.0                # 누적(이전 데이터 유지)
    arrays, labels = ds.materialize()
    np.testing.assert_array_equal(labels, reference_select(arrays["obs"].astype(np.float32), arrays["mask"]))
    assert arrays["mask"][np.arange(len(labels)), labels].all()
    assert meter.planner_calls[f"{TEACHER}@dagger"] == 8
    opt = torch.optim.Adam(policy.parameters(), lr=3e-3)
    gen = torch.Generator().manual_seed(0)
    fits = [behavior_cloning_epoch(policy, layout, arrays, labels, opt, minibatch=16, generator=gen) for _ in range(6)]
    assert fits[-1]["bc_loss"] < fits[0]["bc_loss"]
    factory.close()

    def run():
        d, _p, _l, f, _m = _dagger_parts()
        data = DAggerDataset(capacity=10_000)
        d.collect(3, 0.5, data)
        f.close()
        a, lab = data.materialize()
        return {"labels": lab, "obs": a["obs"].astype(np.float32)}

    assert_deterministic(run)


def test_bc_runner_smoke(tmp_path):
    from sim2d_gen3.learn.evaluate import load_policy_checkpoint
    from sim2d_gen3.learn.modules.bc_runner import run_bc
    reg = registry()
    spec = small_spec(**{"method.losses": ["bc_aux"], "method.teacher": TEACHER, "method.name": "M2c",
                         "train.stages": ["bc_pretrain", "ppo"], "learn.total_updates": 2,
                         "method.module_args": {"bc_runner": {"dagger_iterations": 2, "decisions_per_iteration": 4,
                                                              "bc_epochs": 1, "bc_minibatch": 16}}})
    out = run_bc(spec, out_root=str(tmp_path), registry=reg, console=False)
    st = out["status"]
    assert st["state"] == "COMPLETED"
    e1, e2 = st["e1_checkpoint"], st["e2_checkpoint"]
    assert e1 != e2 and e1.endswith("e1_bc_last.pt") and e2.endswith("e2_ppo_last.pt")
    rows = [json.loads(l) for l in (out["logs_dir"] / "bc_metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    bc_rows = [r for r in rows if r["mode"] == "bc"]
    assert len(bc_rows) == 2 and bc_rows[0]["beta"] == 1.0 and bc_rows[1]["beta"] == 0.0
    assert all(np.isfinite(r["bc_loss"]) and 0 <= r["onpolicy_agree"] <= 1 for r in bc_rows)
    assert [r["stage"] for r in rows if r["mode"] == "eval"][0] == "E1"
    assert [r["update"] for r in rows if r["mode"] == "train"] == [1, 2]
    for path, stage in ((e1, "E1"), (e2, "E2")):
        policy, bundle, cfg, payload = load_policy_checkpoint(path, registry=reg)
        assert payload["m2c"]["stage"] == stage and bundle.info_class == HG
        assert cfg.train["stages"] == ["ppo"] and payload["m2c"]["stages_requested"] == ["bc_pretrain", "ppo"]
    cap = json.loads((out["logs_dir"] / "capacity.json").read_text(encoding="utf-8"))
    assert cap["env_decisions_bc"] == 8 and cap["env_decisions_ppo"] == 8
    assert cap["planner_calls_per_decision"].get(f"{TEACHER}@dagger", 0) > 0
    spec_only = dict(spec, train=dict(spec["train"], stages=["bc_pretrain"]))
    out2 = run_bc(spec_only, out_root=str(tmp_path), run_name="e1_only", registry=reg, console=False)
    assert "e2_checkpoint" not in out2["status"] and out2["status"]["selected_checkpoint"].endswith("e1_bc_last.pt")


def test_registry_entries_point_here():
    from sim2d_gen3.experiment import registry as real
    for name, cls in (("heuristic_guidance_channels", HeuristicGuidanceChannels), ("residual_logits", ResidualLogitPolicy),
                      ("bc_aux", BCAuxLoss)):
        e = real.get_module(name)
        assert e.status == "implemented" and e.info_class == HG and real.resolve(name) is cls
        assert cls.info_class == HG
    assert BCAuxLoss.runner == "sim2d_gen3.learn.modules.bc_runner"
