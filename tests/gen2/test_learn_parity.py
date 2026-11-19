"""gen2 학습기 동치 시험: B0 래퍼 대 봉인 모델, SpatialPolicyV2 기본값 대 B0, gen2 GAE·PPO 대 봉인 함수.

허용 오차: 같은 연산 순서를 쓰므로 CPU에서 **비트 단위 같음**(최대 차이 0)을 요구한다. 출력 비교의 일반 허용 오차는
``testing.OUTPUT_ATOL = 1e-6``(모듈 작성자용 점검). 각 시험은 최대 차이를 출력한다(``-s``로 볼 수 있다).
"""
import numpy as np
import pytest
import torch

import train
from model import MARLActorCriticMasked
from sim2d import knn as _knn
from sim2d_gen2.learn import assemble, batch_layout, build_policy
from sim2d_gen2.learn.buffer import DictRolloutBuffer
from sim2d_gen2.learn.policies import B0Policy, SpatialPolicyV2
from sim2d_gen2.learn.ppo import PPOHyper, compute_gae_buffer, ppo_update
from sim2d_gen2.learn.testing import (FakeEntry, FakeRegistry, NoOpObservation, assert_off_equals_b0,
                                      assert_policy_matches_b0, random_batch)

torch.set_num_threads(2)
REAL_AUX = _knn.aux_dim(8)   # eval_suite / learner environment: knn_k=8, aux_obs=True


def _max_param_diff(a, b) -> float:
    sa, sb = a.state_dict(), b.state_dict()
    assert list(sa) == list(sb)
    return max(float((sa[k].float() - sb[k].float()).abs().max()) for k in sa)


@pytest.mark.parametrize("size,hidden,aux", [(15, 16, 0), (15, 16, 6), (33, 96, REAL_AUX)])
def test_b0_wrapper_equals_sealed_model(size, hidden, aux):
    torch.manual_seed(11)
    sealed = MARLActorCriticMasked(size, size, hidden, aux_dim=aux)
    torch.manual_seed(11)
    b0 = B0Policy(size, size, hidden, aux_dim=aux)
    s1, s2 = sealed.state_dict(), b0.state_dict()
    assert list(s1) == list(s2), "parameter names/order differ"
    for k in s1:
        assert s1[k].shape == s2[k].shape and torch.equal(s1[k], s2[k]), k
    batch = random_batch(b0, batch=3, seed=5)
    with torch.no_grad():
        l1, v1 = sealed(batch["obs"], batch["mask"], batch.get("aux"))
        l2, v2 = b0(batch)                                   # dict path used by the learner
        l3, v3 = b0(batch["obs"], batch["mask"], batch.get("aux"))   # sealed call signature still works
    assert torch.equal(l1, l2) and torch.equal(v1.squeeze(-1), v2)
    assert torch.equal(l1, l3) and torch.equal(v1, v3)
    # a sealed checkpoint loads into the wrapper and back
    b0.load_state_dict(sealed.state_dict())
    sealed.load_state_dict(b0.state_dict())


def test_spatial_v2_defaults_equal_b0():
    torch.manual_seed(3)
    b0 = B0Policy(33, 33, 96, aux_dim=REAL_AUX)
    torch.manual_seed(3)
    v2 = SpatialPolicyV2(33, 33, 96, aux_dim=REAL_AUX)
    assert _max_param_diff(b0, v2) == 0.0
    batch = random_batch(b0, batch=4, seed=9)
    with torch.no_grad():
        lb, vb = b0(batch)
        lv, vv = v2(batch)
        la = v2.actor_logits(batch)
    diff = max(float((lb - lv).abs().max()), float((vb - vv).abs().max()), float((lb - la).abs().max()))
    print("spatial_v2 default vs B0 max diff", diff)
    assert diff == 0.0


def test_spatial_v2_extra_channels_start_as_b0_and_learn():
    torch.manual_seed(4)
    v2 = SpatialPolicyV2(15, 15, 16, aux_dim=6, extra_channels=2)
    diff = assert_policy_matches_b0(v2, seed=4, extra_channels=2)
    print("extra channels (zero init, random extra input) vs B0 max diff", diff)
    assert diff == 0.0
    batch = random_batch(v2, batch=3, seed=1, extra_channels=2)
    logits, value = v2(batch)
    (logits[batch["mask"]].sum() + value.sum()).backward()
    assert v2.extra_stem.weight.grad is not None and v2.extra_stem.weight.grad.abs().sum() > 0
    with torch.no_grad():
        v2.extra_stem.weight.add_(0.1)
        changed = v2.actor_logits(batch)
    assert not torch.equal(changed, logits.detach()), "the extra-channel path must reach the logits"


def test_critic_only_path_never_reaches_the_actor():
    torch.manual_seed(5)
    pol = SpatialPolicyV2(15, 15, 16, aux_dim=0, extra_channels=1, critic_extra_channels=3)
    batch = random_batch(pol, batch=2, seed=2, extra_channels=1)
    with pytest.raises(ValueError, match="critic_obs"):
        pol(batch)                                           # values need the critic input
    logits_no_critic = pol.actor_logits(batch)                # acting needs no critic input
    c1 = dict(batch, critic_obs=torch.rand(2, 3, 15, 15))
    c2 = dict(batch, critic_obs=torch.rand(2, 3, 15, 15) * 5)
    l1, v1 = pol(c1)
    l2, v2 = pol(c2)
    assert torch.equal(l1, l2) and torch.equal(l1, logits_no_critic)
    assert not torch.equal(v1, v2)
    critic_obs = torch.rand(2, 3, 15, 15, requires_grad=True)
    logits, _ = pol(dict(batch, critic_obs=critic_obs))
    grads = torch.autograd.grad(logits[batch["mask"]].sum(), critic_obs, allow_unused=True)[0]
    assert grads is None or float(grads.abs().max()) == 0.0
    # with critic_extra_channels > 0 the shared trunk still starts as B0
    assert_policy_matches_b0(pol, seed=5, extra_channels=1)


def test_logit_prior_hook():
    torch.manual_seed(6)
    plain = SpatialPolicyV2(15, 15, 16)
    torch.manual_seed(6)
    hooked = SpatialPolicyV2(15, 15, 16, logit_prior_key="prior")
    batch = random_batch(plain, batch=2, seed=3)
    prior = torch.zeros(2, 225)
    prior[:, 7] = 4.0
    with torch.no_grad():
        base, _ = plain(batch)
        with_zero, _ = hooked(dict(batch, extras={"prior": torch.zeros(2, 225)}))
        with_prior, _ = hooked(dict(batch, extras={"prior": prior}))
    assert torch.equal(base, with_zero)
    valid = batch["mask"]
    assert torch.allclose(with_prior[valid], (base + prior)[valid])
    with pytest.raises(KeyError):
        hooked(batch)


def _random_rollout(T=6, N=3, size=11, aux=4, seed=0, model=None):
    rng = np.random.default_rng(seed)
    rb = train.RolloutBuffer()
    for t in range(T):
        obs = rng.random((N, 5, size, size), dtype=np.float32)
        mask = rng.random((N, size * size)) > 0.4
        mask[:, 0] = True
        if t == 2:
            mask[1] = False                                  # a robot with no valid cell (the model opens cell 0)
        a = np.array([rng.choice(np.flatnonzero(m)) if m.any() else 0 for m in mask], dtype=np.int64)
        aux_v = rng.random((N, aux), dtype=np.float32) if aux else None
        with torch.no_grad():
            logits, values = model(torch.as_tensor(obs), torch.as_tensor(mask),
                                   None if aux_v is None else torch.as_tensor(aux_v))
            lp = torch.distributions.Categorical(logits=logits).log_prob(torch.as_tensor(a)).numpy()
        rewards = rng.normal(size=N).astype(np.float32)
        done = t == 3
        active = np.ones(N, dtype=bool)
        if t >= 4:
            active[2] = False                                # a failed robot drops out of the learning signal
        rb.append(obs, mask, a, lp, values.squeeze(-1).numpy(), rewards, done, aux=aux_v, active=active)
    return rb


def test_gae_equals_sealed():
    torch.manual_seed(0)
    model = MARLActorCriticMasked(11, 11, 16, aux_dim=4)
    rb = _random_rollout(model=model)
    cfg = train.PPOConfig(gamma=0.97, gae_lambda=0.9)
    hp = PPOHyper.from_ppo_config(cfg)
    last = np.array([0.5, -1.0, 2.0], dtype=np.float32)
    last_active = np.array([True, True, False])
    a1, r1 = train.compute_gae(rb, last, cfg, torch.device("cpu"), last_active=last_active)
    a2, r2 = compute_gae_buffer(DictRolloutBuffer.from_sealed(rb), last, hp, torch.device("cpu"), last_active=last_active)
    print("GAE max diff", float((a1 - a2).abs().max()), float((r1 - r2).abs().max()))
    assert torch.equal(a1, a2) and torch.equal(r1, r2)


@pytest.mark.parametrize("use_generator", [False, True])
def test_ppo_update_equals_sealed(use_generator):
    cfg = train.PPOConfig(ppo_epochs=3, minibatch_size=5, total_updates=10, target_kl=10.0, hidden_dim=16)
    hp = PPOHyper.from_ppo_config(cfg)
    torch.manual_seed(1)
    sealed = MARLActorCriticMasked(11, 11, 16, aux_dim=4)
    torch.manual_seed(1)
    ours = B0Policy(11, 11, 16, aux_dim=4)
    rb = _random_rollout(model=sealed, seed=3)
    buf = DictRolloutBuffer.from_sealed(rb)
    last = np.zeros(3, dtype=np.float32)
    adv1, ret1 = train.compute_gae(rb, last, cfg, torch.device("cpu"))
    adv2, ret2 = compute_gae_buffer(buf, last, hp, torch.device("cpu"))
    opt1 = torch.optim.Adam(sealed.parameters(), lr=cfg.lr, eps=1e-5)
    opt2 = torch.optim.Adam(ours.parameters(), lr=cfg.lr, eps=1e-5)
    torch.manual_seed(99)
    s1 = train.ppo_update(sealed, opt1, rb, adv1, ret1, cfg, torch.device("cpu"), 3)
    gen = None
    if use_generator:
        gen = torch.Generator().manual_seed(99)              # a dedicated generator draws the same permutations
    else:
        torch.manual_seed(99)
    bundle = assemble({}, FakeRegistry())
    s2 = ppo_update(ours, opt2, buf, adv2, ret2, hp, torch.device("cpu"), 3, layout=batch_layout(bundle),
                    generator=gen)
    diff = _max_param_diff(sealed, ours)
    print("PPO parameter max diff", diff, "stats", {k: (s1[k], s2[k]) for k in s1})
    assert diff == 0.0
    for k in s1:
        assert s1[k] == s2[k], k
    # a second update keeps them together (optimizer state included)
    torch.manual_seed(7)
    train.ppo_update(sealed, opt1, rb, adv1, ret1, cfg, torch.device("cpu"), 4)
    torch.manual_seed(7)
    ppo_update(ours, opt2, buf, adv2, ret2, hp, torch.device("cpu"), 4, layout=batch_layout(bundle))
    assert _max_param_diff(sealed, ours) == 0.0


def test_all_failed_rows_match_sealed_early_return():
    cfg = train.PPOConfig(hidden_dim=16)
    hp = PPOHyper.from_ppo_config(cfg)
    torch.manual_seed(2)
    model = MARLActorCriticMasked(11, 11, 16, aux_dim=4)
    rb = _random_rollout(model=model, seed=4)
    rb.active = [np.zeros(3, dtype=bool) for _ in rb.active]
    adv, ret = train.compute_gae(rb, np.zeros(3, np.float32), cfg, torch.device("cpu"))
    opt = torch.optim.Adam(model.parameters(), lr=cfg.lr, eps=1e-5)
    s1 = train.ppo_update(model, opt, rb, adv, ret, cfg, torch.device("cpu"), 1)
    s2 = ppo_update(model, opt, DictRolloutBuffer.from_sealed(rb), adv, ret, hp, torch.device("cpu"), 1)
    assert {k: s2[k] for k in s1} == s1


def test_assembled_off_modules_equal_b0():
    reg = FakeRegistry([FakeEntry("noop_obs", "observation", lambda: NoOpObservation("noop_obs"))])
    diff = assert_off_equals_b0({}, registry=reg)
    diff2 = assert_off_equals_b0({"observation": ["noop_obs"]}, registry=reg)
    print("off assemblies vs B0 max diff", diff, diff2)
    assert diff == 0.0 and diff2 == 0.0
    torch.manual_seed(0)
    pol = build_policy(assemble({}, reg), map_width=15, map_height=15, hidden_dim=16, env_aux_dim=4)
    assert type(pol) is B0Policy


def test_real_registry_b0_entries_resolve_to_the_learner():
    pytest.importorskip("sim2d_gen2.experiment.registry")
    bundle = assemble({})                                    # lazy import of sim2d_gen2.experiment.registry
    assert bundle.is_b0 and bundle.info_class == "self"
    torch.manual_seed(0)
    assert type(build_policy(bundle, map_width=15, map_height=15, hidden_dim=16, env_aux_dim=0)) is B0Policy
