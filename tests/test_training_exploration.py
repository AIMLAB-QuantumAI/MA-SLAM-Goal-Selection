"""CPU synthetic fixtures only: no environment constructor, step, rollout or GPU."""
import copy
import hashlib
import importlib.util
from pathlib import Path
import random
import sys
from types import SimpleNamespace

import numpy as np
import pytest
import torch

import train
from sim2d.training_exploration import (EnsembleUCB, LocalActionQ, categorical_kl,
                                      estimate_ensemble_cost, ucb_bias, validate_exploration)


@pytest.fixture(scope="module", autouse=True)
def cpu_threads():
    previous = torch.get_num_threads()
    torch.set_num_threads(1)
    yield
    torch.set_num_threads(previous)


@pytest.fixture(scope="module")
def legacy():
    path = Path(__file__).resolve().parents[1] / "docs/research/logs/raw/TASK-169_training-ensemble-ucb_20261108/train.before.py"
    spec = importlib.util.spec_from_file_location("task169_legacy_train", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def config(**kwargs):
    values = dict(exploration_mechanism="ensemble_ucb", obs_mode="local", env_variant="component", neighbor_obs="knn",
                  comm_preset="mesh", hidden_dim=8, ensemble_size=3, total_updates=3, ppo_epochs=2, minibatch_size=16)
    values.update(kwargs)
    return train.PPOConfig(**values)


def fixture(aux_dim=0):
    generator = np.random.default_rng(90)
    obs = generator.normal(size=(16, 5, 5, 5)).astype(np.float32)
    mask = generator.random((16, 25)) > 0.3
    mask[0] = False  # Actor action-0 fallback.
    mask[1] = False
    mask[1, 7] = True  # Forced singleton.
    aux = generator.normal(size=(16, aux_dim)).astype(np.float32) if aux_dim else None
    return obs, mask, aux


def make_model(module, aux_dim):
    env = SimpleNamespace(obs_mode="local", local_window=5, aux_dim=aux_dim)
    return module.build_model(env, config())


def parameter_bytes(model):
    return {key: value.detach().cpu().numpy().tobytes() for key, value in model.state_dict().items()}


def assert_tree_equal(left, right):
    if isinstance(left, torch.Tensor):
        assert left.dtype == right.dtype and left.shape == right.shape
        assert left.numpy().tobytes() == right.numpy().tobytes()
    elif isinstance(left, dict):
        assert left.keys() == right.keys()
        for key in left:
            assert_tree_equal(left[key], right[key])
    elif isinstance(left, (list, tuple)):
        assert len(left) == len(right)
        for a, b in zip(left, right):
            assert_tree_equal(a, b)
    else:
        assert left == right


@pytest.mark.parametrize("aux_dim", [0, 3])
@pytest.mark.parametrize("seed", [7, 29])
def test_none_exact_legacy_parameter_action_gae_update_rng_bytes(legacy, aux_dim, seed):
    def run(module):
        module.set_seed(seed)
        model = make_model(module, aux_dim)
        initial = parameter_bytes(model)
        obs, mask, aux = fixture(aux_dim)
        buffer = module.RolloutBuffer()
        selected = []
        for time in range(3):
            actions, logp, values = module.select_actions(model, obs, mask, torch.device("cpu"), aux)
            selected.extend(x.tobytes() for x in (actions, logp, values))
            buffer.append(obs, mask, actions, logp, values, np.linspace(-1, 1, 16), time == 2,
                          aux=aux, active=np.arange(16) != 3)
        cfg = config(exploration_mechanism="none")
        adv, returns = module.compute_gae(buffer, np.zeros(16, dtype=np.float32), cfg, torch.device("cpu"))
        optimizer = torch.optim.Adam(model.parameters(), lr=cfg.lr, eps=1e-5)
        stats = module.ppo_update(model, optimizer, buffer, adv, returns, cfg, torch.device("cpu"), 1)
        return (initial, selected, adv, returns, stats, parameter_bytes(model), optimizer.state_dict(),
                torch.get_rng_state(), np.random.get_state()[1].tobytes(), random.getstate())
    assert_tree_equal(run(legacy), run(train))


def test_snapshot_hash_matches_pre_edit_evidence():
    import json
    root = Path(__file__).resolve().parents[1] / "docs/research/logs/raw/TASK-169_training-ensemble-ucb_20261108"
    expected = json.loads((root / "before-hashes.json").read_text(encoding="utf-8-sig"))[0]["Hash"]
    assert hashlib.sha256((root / "train.before.py").read_bytes()).hexdigest().upper() == expected


def test_ucb_mean_variance_mask_singleton_fallback_and_bound():
    q = torch.tensor([[[0.5, -0.5, 999.], [2., 5., 1.], [4., 5., 6.]],
                      [[0.5, 1.5, 999.], [3., 9., 2.], [9., 1., 3.]]])
    mask = torch.tensor([[True, True, False], [False, True, False], [False, False, False]])
    bias = ucb_bias(q, mask, beta=1., strength=1.)
    assert bias[0, 1] > bias[0, 0]
    assert bias[0, 2] == 0
    assert torch.equal(bias[1:], torch.zeros_like(bias[1:]))
    assert bias.abs().max() <= 2
    assert torch.equal(ucb_bias(torch.ones_like(q), mask, 1., 1.), torch.zeros_like(bias))
    mean_only = ucb_bias(q, mask, 0., 1.)
    assert bias[0, 1] > mean_only[0, 1]


@pytest.mark.parametrize("aux_dim", [0, 3])
def test_behavior_logprob_replay_ppo_freeze_and_q_fit(aux_dim):
    torch.manual_seed(10)
    cfg = config(lr=0.0, ensemble_bootstrap_prob=1.0)
    model = make_model(train, aux_dim)
    explorer = EnsembleUCB(cfg, aux_dim, torch.device("cpu"))
    obs, mask, aux = fixture(aux_dim)
    q_before = parameter_bytes(explorer.q)
    actions, logp, values = train.select_actions(model, obs, mask, torch.device("cpu"), aux, explorer)
    assert actions[0] == 0 and actions[1] == 7
    assert mask[np.arange(2, 16), actions[2:]].all()
    obs_t, mask_t = torch.tensor(obs), torch.tensor(mask)
    aux_t = None if aux is None else torch.tensor(aux)
    logits, _ = model(obs_t, mask_t, aux_t) if aux is not None else model(obs_t, mask_t)
    bias = explorer.bias(obs_t, mask_t, aux_t)
    replay = torch.distributions.Categorical(logits=logits + bias).log_prob(torch.tensor(actions))
    torch.testing.assert_close(replay, torch.tensor(logp), atol=0, rtol=0)
    assert not bias.requires_grad
    assert bias[2:].abs().max() > 0
    buffer = train.RolloutBuffer()
    buffer.append(obs, mask, actions, logp, values, np.linspace(-1, 1, 16), True, aux=aux,
                  active=np.arange(16) != 3)
    rewards_before = np.stack(buffer.rewards).tobytes()
    adv, returns = train.compute_gae(buffer, np.zeros(16, np.float32), cfg, torch.device("cpu"))
    optimizer = torch.optim.Adam(model.parameters(), lr=0.0)
    stats = train.ppo_update(model, optimizer, buffer, adv, returns, cfg, torch.device("cpu"), 1, explorer)
    assert abs(stats["approx_kl"]) < 1e-7
    assert parameter_bytes(explorer.q) == q_before
    assert all(p.grad is None for p in explorer.q.parameters())
    actor_before_fit = parameter_bytes(model)
    result = explorer.fit(buffer, returns)
    assert result["q_samples"] == 15 and np.isfinite(result["q_loss"])
    assert parameter_bytes(explorer.q) != q_before
    assert parameter_bytes(model) == actor_before_fit
    assert np.stack(buffer.rewards).tobytes() == rewards_before
    restored = EnsembleUCB(cfg, aux_dim, torch.device("cpu"))
    restored.load_state_dict(explorer.state_dict())
    assert parameter_bytes(restored.q) == parameter_bytes(explorer.q)
    assert_tree_equal(restored.optimizer.state_dict(), explorer.optimizer.state_dict())


def test_q_fit_excludes_inactive_rows():
    torch.manual_seed(44)
    cfg = config(ensemble_bootstrap_prob=1.)
    one = EnsembleUCB(cfg, 0, torch.device("cpu"))
    two = copy.deepcopy(one)
    obs, mask, _ = fixture()
    buf = train.RolloutBuffer()
    buf.append(obs, mask, np.zeros(16), np.zeros(16), np.zeros(16), np.ones(16), True,
               active=np.arange(16) != 3)
    altered = copy.deepcopy(buf)
    altered.obs[0][3] = 1e6
    targets = torch.ones(1, 16)
    alternate_targets = targets.clone()
    alternate_targets[0, 3] = 1e9
    torch.manual_seed(55)
    one.fit(buf, targets)
    torch.manual_seed(55)
    two.fit(altered, alternate_targets)
    assert parameter_bytes(one.q) == parameter_bytes(two.q)
    buf.active[0][:] = False
    before = parameter_bytes(one.q)
    assert one.fit(buf, targets) == {"q_loss": 0., "q_samples": 0}
    assert parameter_bytes(one.q) == before


def test_local_row_independence_and_schedule():
    cfg = config()
    explorer = EnsembleUCB(cfg, 0, torch.device("cpu"))
    obs, mask, _ = fixture()
    original = explorer.bias(torch.tensor(obs), torch.tensor(mask))
    changed = obs.copy()
    changed[:2] = 1000
    changed[3:] = 1000
    altered = explorer.bias(torch.tensor(changed), torch.tensor(mask))
    assert original[2].abs().max() > 0  # Compare a multi-candidate row, not the action-0 fallback.
    torch.testing.assert_close(original[2], altered[2], atol=0, rtol=0)
    explorer.set_update(cfg.total_updates)
    assert explorer.strength == 0
    assert torch.equal(explorer.bias(torch.tensor(obs), torch.tensor(mask)), torch.zeros_like(original))


def test_zero_strength_matches_base_sampling():
    model = make_model(train, 0)
    explorer = EnsembleUCB(config(), 0, torch.device("cpu"))
    explorer.strength = 0
    obs, mask, aux = fixture()
    torch.manual_seed(11)
    before = train.select_actions(model, obs, mask, torch.device("cpu"), aux)
    rng_before = torch.get_rng_state()
    torch.manual_seed(11)
    after = train.select_actions(model, obs, mask, torch.device("cpu"), aux, explorer)
    assert all(a.tobytes() == b.tobytes() for a, b in zip(before, after))
    assert torch.equal(rng_before, torch.get_rng_state())


@pytest.mark.parametrize("overrides", [{"exploration_mechanism": "potential_novelty"}, {"obs_mode": "map"},
    {"env_variant": "shared"}, {"ensemble_size": True}, {"ensemble_size": 1}, {"ensemble_beta": float("nan")},
    {"ensemble_beta": -1}, {"ensemble_lr": 0}, {"ensemble_bootstrap_prob": 0},
    {"ensemble_bootstrap_prob": 1.1}, {"exploration_strength_end": 2.}, {"comm_preset": "ideal"},
    {"comm_json": '{"enabled":"false"}'}])
def test_invalid_optin_config_rejected(overrides):
    with pytest.raises(ValueError):
        train.validate_config(config(**overrides))


def test_default_and_cli_and_preallocation_validation():
    assert train.PPOConfig().exploration_mechanism == "none"
    assert train.parse_args([]).exploration_mechanism == "none"
    cfg = train.parse_args(["--exploration-mechanism", "ensemble_ucb", "--obs-mode", "local",
                            "--env-variant", "component", "--neighbor-obs", "knn", "--num-agents", "16",
                            "--ensemble-size", "3", "--comm-preset", "mesh",
                            "--reward-json", '{"frontier_utility_coef":0}'])
    validate_exploration(cfg)
    train.validate_config(cfg)
    from sim2d.research_environments import validate_training_contract
    validate_training_contract(cfg)
    assert cfg.num_agents == 16 and cfg.ensemble_size == 3
    # Default-off accepts existing map/shared configurations and ignores dormant knobs without any RNG change.
    state = torch.get_rng_state()
    validate_exploration(config(exploration_mechanism="none", obs_mode="map", env_variant="shared", ensemble_size=-1))
    assert torch.equal(state, torch.get_rng_state())


def test_nonzero_optin_ppo_updates_actor_but_not_q():
    torch.manual_seed(92)
    cfg = config(ppo_epochs=1)
    model = make_model(train, 0)
    explorer = EnsembleUCB(cfg, 0, torch.device("cpu"))
    obs, mask, _ = fixture()
    actions, logp, values = train.select_actions(model, obs, mask, torch.device("cpu"), exploration=explorer)
    buffer = train.RolloutBuffer()
    buffer.append(obs, mask, actions, logp, values, np.linspace(-1, 1, 16), True)
    adv, returns = train.compute_gae(buffer, np.zeros(16, np.float32), cfg, torch.device("cpu"))
    actor_before, q_before = parameter_bytes(model), parameter_bytes(explorer.q)
    stats = train.ppo_update(model, torch.optim.Adam(model.parameters(), lr=cfg.lr), buffer, adv, returns,
                             cfg, torch.device("cpu"), 1, explorer)
    assert all(np.isfinite(value) for value in stats.values())
    assert parameter_bytes(model) != actor_before and parameter_bytes(explorer.q) == q_before


def test_toy_covariance_is_conditional_not_guaranteed():
    logits = torch.zeros(2, requires_grad=True)
    tilted = torch.softmax(logits + torch.tensor([0., 1.]), dim=0)
    returns = torch.tensor([0., 1.])
    advantages = returns - (tilted.detach() * returns).sum()
    x, y = tilted.log(), tilted * advantages
    covariance = (tilted * (x - (tilted * x).sum()) * (y - (tilted * y).sum())).sum()
    assert covariance > 0
    gradient = torch.autograd.grad((tilted * returns).sum(), logits)[0]
    assert gradient.abs().max() > 0
    # Flat real returns produce neither advantage nor covariance despite unequal UCB scores.
    flat_adv = torch.ones(2) - tilted.detach().sum()
    torch.testing.assert_close(flat_adv, torch.zeros(2))


class ReferenceActor(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.logits = torch.nn.Parameter(torch.zeros(9))
        self.calls = []

    def forward(self, obs, mask, aux=None):
        self.calls.append((obs.clone(), mask.clone(), None if aux is None else aux.clone()))
        valid = mask.clone()
        valid[~valid.any(-1), 0] = True
        return self.logits.expand(len(obs), -1).masked_fill(~valid, -1e9), torch.zeros(len(obs), 1)


class ReferenceQ(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.values = torch.nn.Parameter(torch.tensor([-1., 1., 0., 0., 0., 0., 0., 0., 0.]))

    def forward(self, obs, aux=None):
        return obs[:, 0, 0, 0, None] * self.values


def boundary_fixture(**overrides):
    cfg = config(local_window=3, ensemble_batch_size=64, exploration_reference_size=64, **overrides)
    explorer = EnsembleUCB(cfg, 3, torch.device("cpu"))
    explorer.q = torch.nn.ModuleList([ReferenceQ() for _ in range(cfg.ensemble_size)])
    explorer.optimizer = torch.optim.Adam(explorer.q.parameters(), lr=3., eps=1e-5)
    # Seed nonempty Adam state, with zero moments and unchanged Q predictions.
    for parameter in explorer.q.parameters():
        parameter.grad = torch.zeros_like(parameter)
    explorer.optimizer.step()
    explorer.optimizer.zero_grad(set_to_none=True)
    obs = np.zeros((64, 5, 3, 3), dtype=np.float32)
    obs[0, 0, 0, 0] = 1.
    mask = np.zeros((64, 9), dtype=bool)
    mask[:, :2] = True
    aux = np.arange(64 * 3, dtype=np.float32).reshape(64, 3)
    buffer = train.RolloutBuffer()
    buffer.append(obs, mask, np.zeros(64), np.zeros(64), np.zeros(64), np.zeros(64), True, aux=aux)
    return explorer, ReferenceActor(), buffer


def test_exact_categorical_boundary_kl_ignores_invalid_and_has_fallback():
    before = torch.tensor([[-1., 1., 900.], [-1., 1., 900.], [-1., 1., 900.]])
    after = torch.tensor([[1., -1., -900.], [1., -1., -900.], [1., -1., -900.]])
    mask = torch.tensor([[True, True, False], [False, True, False], [False, False, False]])
    kl = categorical_kl(before, after, mask)
    assert kl.dtype == torch.float64
    assert kl[0].item() == pytest.approx(2 * np.tanh(1), abs=1e-12)
    assert torch.equal(kl[1:], torch.zeros(2, dtype=torch.float64))


def test_boundary_guard_real_q_fit_rank_reversal_restores_q_and_adam(monkeypatch):
    explorer, actor, buffer = boundary_fixture(ensemble_bootstrap_prob=1.)
    original_q = parameter_bytes(explorer.q)
    original_optimizer = copy.deepcopy(explorer.optimizer.state_dict())
    original_actor = parameter_bytes(actor)
    original_inputs = copy.deepcopy((buffer.obs, buffer.masks, buffer.aux, buffer.rewards))
    fit = explorer.fit
    proposed = []

    def record_real_fit(*args):
        stats = fit(*args)
        proposed.append(explorer.q[0].values.detach().clone())
        return stats

    monkeypatch.setattr(explorer, "fit", record_real_fit)
    # One changing row among 64: a mean-only KL gate would miss this boundary.
    stats = explorer.fit_guarded(actor, buffer, torch.full((1, 64), 10.), next_update=1)
    boundary = stats["boundary"]
    assert proposed[0][0] > proposed[0][1]  # Actual Adam regression reverses the Q order.
    assert boundary["q_fit_proposed"]["max"] > 0.035
    assert boundary["q_fit_proposed"]["mean"] < 0.035
    assert boundary["q_rejected"] is True
    assert boundary["q_fit_applied"]["max"] == boundary["combined_applied"]["max"] == 0.
    assert parameter_bytes(explorer.q) == original_q
    assert_tree_equal(original_optimizer, explorer.optimizer.state_dict())
    assert parameter_bytes(actor) == original_actor
    assert len(actor.calls) == 1  # Actor is fixed across all comparisons/backtracks.
    for actual, expected in zip(actor.calls[0], (buffer.obs[0], buffer.masks[0], buffer.aux[0])):
        assert actual.numpy().tobytes() == expected.tobytes()
    for actual_group, expected_group in zip((buffer.obs, buffer.masks, buffer.aux, buffer.rewards), original_inputs):
        assert all(a.tobytes() == b.tobytes() for a, b in zip(actual_group, expected_group))


def test_boundary_guard_full_audit_reversal_counterexample(monkeypatch):
    explorer, actor, buffer = boundary_fixture()

    def reverse_q(*args):
        with torch.no_grad():
            for head in explorer.q:
                head.values.mul_(-1)
        return {"q_loss": 0., "q_samples": 64}

    monkeypatch.setattr(explorer, "fit", reverse_q)
    boundary = explorer.fit_guarded(actor, buffer, torch.zeros(1, 64), 1)["boundary"]
    assert boundary["q_fit_proposed"]["max"] == pytest.approx(1.5231882334, abs=1e-6)
    assert boundary["q_rejected"] is True
    assert boundary["combined_applied"]["max"] <= 0.035


def test_boundary_guard_two_update_one_to_zero_backtracks(monkeypatch):
    explorer, actor, buffer = boundary_fixture(total_updates=2)
    monkeypatch.setattr(explorer, "fit", lambda *args: {"q_loss": 0., "q_samples": 0})
    before = parameter_bytes(explorer.q)
    boundary = explorer.fit_guarded(actor, buffer, torch.zeros(1, 64), next_update=2)["boundary"]
    assert boundary["strength_before"] == 1 and boundary["strength_requested"] == 0
    assert boundary["strength_proposed"]["max"] > 0.035
    assert boundary["backtracks"] > 0 and 0 < explorer.strength < 1
    assert boundary["combined_applied"]["max"] <= 0.035
    assert boundary["strength_applied_kl"]["max"] <= 0.035
    assert boundary["actor_gap_before"]["max"] > boundary["actor_gap_after"]["max"] > 0
    assert boundary["tilted_to_actor_after"]["max"] > 0
    assert parameter_bytes(explorer.q) == before
    obs, mask, aux = actor.calls[0]
    logits = actor.logits.detach().expand(64, -1)
    unit = explorer._unit_bias(obs, mask, aux)
    observed = categorical_kl(logits.double() + unit.double(),
                              logits.double() + explorer.strength * unit.double(), mask)
    assert observed.max().item() == pytest.approx(boundary["combined_applied"]["max"], abs=1e-12)


def test_boundary_metrics_use_collection_dtype_before_float64_kl(monkeypatch):
    explorer, actor, buffer = boundary_fixture(total_updates=2)
    with torch.no_grad():
        actor.logits[:2] = torch.tensor([12345.1, 12345.2])
    monkeypatch.setattr(explorer, "fit", lambda *args: {"q_loss": 0., "q_samples": 0})
    boundary = explorer.fit_guarded(actor, buffer, torch.zeros(1, 64), 2)["boundary"]
    obs, mask, aux = actor.calls[0]
    logits, _ = actor(obs, mask, aux)
    unit = explorer._unit_bias(obs, mask, aux)
    # Native float32 addition rounds at a large common offset. Casting before
    # addition would measure a slightly different policy than actual collection.
    actual_old = (logits + unit).detach()
    actual_final = (logits + explorer.bias(obs, mask, aux)).detach()
    exact = categorical_kl(actual_old, actual_final, mask).max().item()
    assert boundary["combined_applied"]["max"] == exact
    assert exact <= explorer.cfg.exploration_boundary_kl


def test_boundary_guard_combines_small_q_step_and_strength_step(monkeypatch):
    explorer, actor, buffer = boundary_fixture(total_updates=2)

    def small_q_change(*args):
        with torch.no_grad():
            for head in explorer.q:
                head.values.mul_(0.8)
        return {"q_loss": 0., "q_samples": 64}

    monkeypatch.setattr(explorer, "fit", small_q_change)
    boundary = explorer.fit_guarded(actor, buffer, torch.zeros(1, 64), 2)["boundary"]
    assert boundary["q_rejected"] is False
    assert 0 < boundary["q_fit_proposed"]["max"] < 0.035
    assert boundary["combined_proposed"]["max"] > 0.035
    assert boundary["combined_applied"]["max"] <= 0.035
    assert boundary["strength_applied_kl"]["max"] <= 0.035
    assert explorer.q[0].values[1].item() == pytest.approx(0.8)


def test_boundary_reference_is_bounded_active_and_singleton_safe(monkeypatch):
    explorer, actor, buffer = boundary_fixture(total_updates=2)
    buffer.active[0][:32] = False
    buffer.masks[0][32:] = False
    buffer.masks[0][33, 1] = True
    monkeypatch.setattr(explorer, "fit", lambda *args: {"q_loss": 0., "q_samples": 0})
    boundary = explorer.fit_guarded(actor, buffer, torch.zeros(1, 64), 2)["boundary"]
    assert boundary["reference_rows"] == 32
    assert torch.equal(actor.calls[0][2], torch.tensor(buffer.aux[0][32:]))
    assert boundary["combined_applied"]["max"] == 0
    assert explorer.strength == 0


def test_ensemble_cost_parameter_count_full_membership_and_audit_floor():
    cfg = config(num_agents=16, local_window=33, ensemble_size=5, ppo_epochs=4,
                 minibatch_size=512, ensemble_batch_size=128, aux_obs=True)
    estimate = estimate_ensemble_cost(cfg, 46)
    assert estimate["parameters"] == sum(p.numel() for p in LocalActionQ(46).parameters()) * 5 == 64325
    assert estimate["state_bytes"] == 1029200
    assert estimate["full_membership"] is True
    # Pure arithmetic may reproduce the old unsafe batch even though validation rejects it.
    old = estimate_ensemble_cost(config(num_agents=16, local_window=33, ensemble_size=5,
                                       ensemble_batch_size=512, ppo_epochs=4), 46)
    assert old["saved_feature_concat_bytes"] == 1070530560
    assert old["activation_bytes"] > old["saved_feature_concat_bytes"]
    assert old["macs_per_update"] > 629828812800  # Now includes full fit/backward/reference work.
    train.validate_config(cfg)
    lower_membership = estimate_ensemble_cost(config(ensemble_bootstrap_prob=0.01), 0)
    full_membership = estimate_ensemble_cost(config(ensemble_bootstrap_prob=1.), 0)
    assert lower_membership == full_membership


@pytest.mark.parametrize("overrides,match", [
    ({"ensemble_size": 9}, "ensemble_size"),
    ({"ensemble_batch_size": 257}, "ensemble_batch_size"),
    ({"ensemble_batch_size": True}, "ensemble_batch_size"),
    ({"ensemble_batch_size": 0}, "ensemble_batch_size"),
    ({"exploration_reference_size": 257}, "exploration_reference_size"),
    ({"exploration_boundary_kl": 0.}, "exploration_boundary_kl"),
    ({"exploration_boundary_kl": float("nan")}, "exploration_boundary_kl"),
    ({"ensemble_memory_budget_gib": float("inf")}, "ensemble_memory_budget_gib"),
    ({"ensemble_memory_budget_gib": -1.}, "ensemble_memory_budget_gib"),
    ({"ensemble_macs_budget": True}, "ensemble_macs_budget"),
    ({"ensemble_memory_budget_gib": 1e-9}, "Q memory budget"),
    ({"ensemble_macs_budget": 1.}, "Q MAC budget"),
])
def test_q_preflight_rejects_before_train_logging_or_model_allocations(monkeypatch, overrides, match):
    def forbidden(*args, **kwargs):
        raise AssertionError("preflight must reject before side effects or Q/model allocation")
    monkeypatch.setattr(train, "setup_logging", forbidden)
    monkeypatch.setattr(train, "make_env", forbidden)
    monkeypatch.setattr(train, "build_model", forbidden)
    monkeypatch.setattr(LocalActionQ, "__init__", forbidden)
    cfg = config(**overrides)
    assert train.estimate_rollout_memory(cfg)["total_gib"] < train.ROLLOUT_LIMIT_GIB
    with pytest.raises(ValueError, match=match):
        train.train(cfg)


def test_new_cost_guard_knobs_cli_and_none_dormancy():
    cfg = train.parse_args(["--exploration-boundary-kl", "0.02", "--exploration-reference-size", "32",
                            "--ensemble-batch-size", "64", "--ensemble-memory-budget-gib", "1.5",
                            "--ensemble-macs-budget", "1e12"])
    assert cfg.exploration_boundary_kl == .02 and cfg.exploration_reference_size == 32
    assert cfg.ensemble_batch_size == 64 and cfg.ensemble_memory_budget_gib == 1.5
    assert cfg.ensemble_macs_budget == 1e12
    dormant = config(exploration_mechanism="none", ensemble_size=999, ensemble_batch_size=-1,
                     exploration_boundary_kl=float("nan"), ensemble_memory_budget_gib=-1., ensemble_macs_budget=0.)
    before = torch.get_rng_state()
    assert train.validate_config(dormant) == train.estimate_rollout_memory(dormant)
    assert torch.equal(before, torch.get_rng_state())


def test_q_forward_and_fit_batches_are_capped_independently_of_ppo(monkeypatch):
    cfg = config(local_window=5, ensemble_batch_size=3, minibatch_size=512, ensemble_bootstrap_prob=1.)
    explorer = EnsembleUCB(cfg, 0, torch.device("cpu"))
    batches = []
    for head in explorer.q:
        forward = head.forward

        def record(obs, aux=None, original=forward):
            batches.append(len(obs))
            return original(obs, aux)

        monkeypatch.setattr(head, "forward", record)
    obs, mask, _ = fixture()
    explorer.bias(torch.tensor(obs), torch.tensor(mask))
    assert max(batches) == 3
    batches.clear()
    buffer = train.RolloutBuffer()
    buffer.append(obs, mask, np.zeros(16), np.zeros(16), np.zeros(16), np.ones(16), True)
    explorer.fit(buffer, torch.ones(1, 16))
    assert max(batches) == 3


# TASK-171B additions: keep all TASK-169/171A fixtures above intact.
@pytest.mark.parametrize("tail,first_zero", [(0, 6), (1, 6), (3, 4)])
def test_requested_actor_only_tail_schedule(tail, first_zero):
    explorer = EnsembleUCB(config(total_updates=6, exploration_actor_only_tail_updates=tail), 0, torch.device("cpu"))
    strengths = [explorer.scheduled_strength(update) for update in range(1, 7)]
    assert strengths[0] == 1
    assert all(value > 0 for value in strengths[:first_zero - 1])
    assert strengths[first_zero - 1:] == [0.] * (7 - first_zero)


@pytest.mark.parametrize("overrides", [
    {"exploration_actor_only_tail_updates": -1},
    {"exploration_actor_only_tail_updates": True},
    {"exploration_actor_only_tail_updates": 1.5},
    {"exploration_actor_only_tail_updates": 4},
    {"exploration_actor_only_tail_updates": 3},
    {"exploration_actor_only_tail_updates": 1, "exploration_strength_end": .1},
])
def test_actor_only_tail_invalid_configs(overrides):
    with pytest.raises(ValueError, match="tail"):
        train.validate_config(config(**overrides))


def test_smoke_warning_and_completed_tail_counts_use_collection_strength(caplog):
    import logging
    logger = logging.getLogger("task171b")
    explorer = EnsembleUCB(config(total_updates=1, exploration_actor_only_tail_updates=1), 0, torch.device("cpu"))
    explorer.log_schedule(logger)
    assert explorer.strength == 1 and explorer.scheduled_strength(1) == 1
    explorer.record_completed_update(1, logger)
    assert "incomplete annealing (smoke)" in caplog.text
    assert "actor-only tail incomplete" in caplog.text
    assert explorer.actor_only_tail_completed == explorer.actor_only_updates == 0
    # A zero applied only after PPO is not a completed actor-only update.
    explorer.strength = 0
    assert explorer.actor_only_tail_completed == 0
    explorer.record_completed_update(1, logger)
    assert explorer.actor_only_tail_completed == explorer.actor_only_updates == 1


def test_tail_guard_deferral_is_logged_without_overriding_task171a(monkeypatch, caplog):
    import logging
    explorer, actor, buffer = boundary_fixture(total_updates=4, exploration_actor_only_tail_updates=2)
    monkeypatch.setattr(explorer, "fit", lambda *args: {"q_loss": 0., "q_samples": 0})
    boundary = explorer.fit_guarded(actor, buffer, torch.zeros(1, 64), 3)["boundary"]
    assert boundary["strength_requested"] == 0 and explorer.strength > 0
    assert boundary["combined_applied"]["max"] <= .035
    explorer.record_completed_update(4, logging.getLogger("task171b"))
    assert explorer.actor_only_tail_completed == 0
    assert "actor-only tail incomplete" in caplog.text


def test_shared_adam_mean_head_loss_and_single_joint_clip(monkeypatch):
    explorer = EnsembleUCB(config(local_window=3, ensemble_size=5, ensemble_bootstrap_prob=1.), 0, torch.device("cpu"))
    explorer.q = torch.nn.ModuleList([ReferenceQ() for _ in range(5)])
    explorer.optimizer = torch.optim.Adam(explorer.q.parameters(), lr=.001)
    assert len(explorer.optimizer.param_groups) == 1
    assert {id(p) for p in explorer.optimizer.param_groups[0]["params"]} == {id(p) for p in explorer.q.parameters()}
    obs = np.ones((1, 5, 3, 3), dtype=np.float32)
    buffer = train.RolloutBuffer()
    buffer.append(obs, np.ones((1, 9), dtype=bool), np.zeros(1), np.zeros(1), np.zeros(1), np.ones(1), True)
    calls = []

    def clip(parameters, maximum):
        parameters = list(parameters)
        calls.append((len(parameters), maximum, [p.grad.clone() for p in parameters]))
        return torch.tensor(0.)

    monkeypatch.setattr(torch.nn.utils, "clip_grad_norm_", clip)
    stats = explorer.fit(buffer, torch.ones(1, 1))
    assert stats["q_loss"] == 4.
    assert len(calls) == 1 and calls[0][:2] == (5, explorer.cfg.max_grad_norm)
    for gradient in calls[0][2]:
        torch.testing.assert_close(gradient[0], torch.tensor(-4 / 5))
        assert torch.equal(gradient[1:], torch.zeros(8))


def test_mean_only_removes_disagreement_keeps_same_q_capacity_and_fit():
    from sim2d.training_exploration import build_exploration
    torch.manual_seed(61)
    ucb = build_exploration(config(local_window=3), 0, torch.device("cpu"))
    torch.manual_seed(61)
    mean = build_exploration(config(local_window=3, exploration_mechanism="mean_only", ensemble_beta=100.), 0,
                             torch.device("cpu"))
    assert parameter_bytes(ucb.q) == parameter_bytes(mean.q)
    assert estimate_ensemble_cost(ucb.cfg, 0) == estimate_ensemble_cost(mean.cfg, 0)
    for explorer in (ucb, mean):
        explorer.q = torch.nn.ModuleList([ReferenceQ(), ReferenceQ()])
        with torch.no_grad():
            explorer.q[0].values[:2] = torch.tensor([.5, -.5])
            explorer.q[1].values[:2] = torch.tensor([.5, 1.5])
    obs, mask = torch.ones(1, 5, 3, 3), torch.ones(1, 9, dtype=torch.bool)
    predictions = torch.stack([head(obs) for head in mean.q])
    torch.testing.assert_close(mean.bias(obs, mask), ucb_bias(predictions, mask, 0., 1.), atol=0, rtol=0)
    assert not torch.equal(ucb.bias(obs, mask), mean.bias(obs, mask))


def test_random_tilt_has_no_q_optimizer_allocation_or_global_rng_draws(monkeypatch):
    from sim2d.training_exploration import RandomTilt, build_exploration, validate_ensemble_cost

    def forbidden(*args, **kwargs):
        raise AssertionError("random tilt must not construct a Q head or Adam")

    monkeypatch.setattr(LocalActionQ, "__init__", forbidden)
    monkeypatch.setattr(torch.optim, "Adam", forbidden)
    cfg = config(exploration_mechanism="random_tilt", ensemble_memory_budget_gib=1e-12, ensemble_macs_budget=1.)
    torch_before, numpy_before, python_before = torch.get_rng_state(), np.random.get_state(), random.getstate()
    train.validate_config(cfg)
    explorer = build_exploration(cfg, 0, torch.device("cpu"))
    obs, mask, _ = fixture()
    bias = explorer.bias(torch.tensor(obs), torch.tensor(mask))
    assert isinstance(explorer, RandomTilt) and len(list(explorer.q.parameters())) == 0
    assert explorer.optimizer is None and explorer.fit(None, None) == {"q_loss": 0., "q_samples": 0}
    assert validate_ensemble_cost(cfg, 0)["parameters"] == 0
    assert torch.equal(torch_before, torch.get_rng_state())
    numpy_after = np.random.get_state()
    assert numpy_before[0] == numpy_after[0] and numpy_before[2:] == numpy_after[2:]
    assert numpy_before[1].tobytes() == numpy_after[1].tobytes()
    assert python_before == random.getstate()
    assert torch.equal(bias[:2], torch.zeros_like(bias[:2]))
    assert torch.equal(bias.masked_select(~torch.tensor(mask)), torch.zeros_like(bias.masked_select(~torch.tensor(mask))))
    assert 0 < bias.abs().max() <= 2 * explorer.strength


def test_random_tilt_replay_permutation_chunking_aux_and_checkpoint():
    from sim2d.training_exploration import build_exploration
    cfg = config(exploration_mechanism="random_tilt")
    explorer = build_exploration(cfg, 3, torch.device("cpu"))
    obs, mask, aux = [torch.tensor(x) for x in fixture(3)]
    bias = explorer.bias(obs, mask, aux)
    order = torch.arange(15, -1, -1)
    torch.testing.assert_close(explorer.bias(obs[order], mask[order], aux[order]), bias[order], atol=0, rtol=0)
    torch.testing.assert_close(torch.cat([explorer.bias(obs[:5], mask[:5], aux[:5]),
                                        explorer.bias(obs[5:], mask[5:], aux[5:])]), bias, atol=0, rtol=0)
    assert not torch.equal(explorer.bias(obs, mask, aux + 1), bias)
    restored = build_exploration(config(exploration_mechanism="random_tilt", seed=999), 3, torch.device("cpu"))
    restored.load_state_dict(explorer.state_dict())
    torch.testing.assert_close(restored.bias(obs, mask, aux), bias, atol=0, rtol=0)
    assert "q" not in explorer.state_dict() and "optimizer" not in explorer.state_dict()
    with pytest.raises(ValueError, match="mechanism"):
        restored.load_state_dict({"mechanism": "ensemble_ucb"})


@pytest.mark.parametrize("mechanism", ["mean_only", "random_tilt"])
def test_control_collect_ppo_replay_fit_and_boundary_cpu(mechanism):
    from sim2d.training_exploration import build_exploration
    torch.manual_seed(144)
    cfg = config(exploration_mechanism=mechanism, lr=0., ensemble_bootstrap_prob=1.)
    model = make_model(train, 3)
    explorer = build_exploration(cfg, 3, torch.device("cpu"))
    obs, mask, aux = fixture(3)
    actions, logp, values = train.select_actions(model, obs, mask, torch.device("cpu"), aux, explorer)
    logits, _ = model(torch.tensor(obs), torch.tensor(mask), torch.tensor(aux))
    bias = explorer.bias(torch.tensor(obs), torch.tensor(mask), torch.tensor(aux))
    replay = torch.distributions.Categorical(logits=logits + bias).log_prob(torch.tensor(actions))
    torch.testing.assert_close(replay, torch.tensor(logp), atol=0, rtol=0)
    buffer = train.RolloutBuffer()
    buffer.append(obs, mask, actions, logp, values, np.linspace(-1, 1, 16), True, aux=aux)
    adv, returns = train.compute_gae(buffer, np.zeros(16), cfg, torch.device("cpu"))
    q_before = parameter_bytes(explorer.q)
    stats = train.ppo_update(model, torch.optim.Adam(model.parameters(), lr=0.), buffer, adv, returns,
                             cfg, torch.device("cpu"), 1, explorer)
    assert abs(stats["approx_kl"]) < 1e-7 and parameter_bytes(explorer.q) == q_before
    q_stats = explorer.fit_guarded(model, buffer, returns, 2)
    assert q_stats["boundary"]["combined_applied"]["max"] <= cfg.exploration_boundary_kl
    if mechanism == "mean_only":
        assert q_stats["q_samples"] == 16 and parameter_bytes(explorer.q) != q_before
    else:
        assert q_stats["q_samples"] == 0 and parameter_bytes(explorer.q) == {}


@pytest.mark.parametrize("mechanism", ["none", "ensemble_ucb", "mean_only", "random_tilt"])
@pytest.mark.parametrize("aux_dim", [0, 3])
def test_evaluate_is_actor_only_with_all_config_modes(monkeypatch, mechanism, aux_dim):
    import sim2d.training_exploration as exploration_module

    def forbidden(*args, **kwargs):
        raise AssertionError("evaluate must never construct or call exploration")

    monkeypatch.setattr(exploration_module, "build_exploration", forbidden)
    monkeypatch.setattr(EnsembleUCB, "bias", forbidden)
    monkeypatch.setattr(train, "select_actions", forbidden)
    actor = ReferenceActor()
    actor.aux_dim = aux_dim
    with torch.no_grad():
        actor.logits[4] = 10.
    actor.exploration_state_dict = {"q": "poisoned unused checkpoint state"}
    obs = np.zeros((2, 5, 3, 3), dtype=np.float32)
    info = dict(action_mask=np.ones((2, 9), dtype=bool), coverage=.4, invalid_goals=0, collisions=0,
                aux=np.ones((2, aux_dim), dtype=np.float32))
    actions_seen, seeds_seen = [], []

    def reset(seed):
        seeds_seen.append(seed)
        return obs, info

    def step(actions):
        actions_seen.append(actions)
        return obs, np.ones(2), True, False, info

    fake_env = SimpleNamespace(action_width=3, num_agents=2, reset=reset, step=step)
    cfg = config(exploration_mechanism=mechanism, num_eval_episodes=2)
    result = train.evaluate(fake_env, actor, cfg, torch.device("cpu"), extra={})
    assert result == dict(reward=1., coverage=.4, steps=1., invalid_goals=0., collisions=0.)
    assert seeds_seen == [cfg.seed + 10000, cfg.seed + 10001]
    assert all(np.array_equal(action, np.ones((2, 2), dtype=np.int64)) for action in actions_seen)
    assert all((call[2] is not None) == bool(aux_dim) for call in actor.calls)


def test_control_cli_new_config_serialization_and_none_dormancy():
    from dataclasses import asdict
    from sim2d.training_exploration import build_exploration
    for mechanism in ("mean_only", "random_tilt"):
        cfg = train.parse_args(["--exploration-mechanism", mechanism, "--total-updates", "10",
                                "--exploration-actor-only-tail-updates", "3"])
        assert asdict(cfg)["exploration_mechanism"] == mechanism
        assert asdict(cfg)["exploration_actor_only_tail_updates"] == 3
    dormant = config(exploration_mechanism="none", exploration_actor_only_tail_updates=-100)
    state = torch.get_rng_state()
    assert build_exploration(dormant, 0, torch.device("cpu")) is None
    assert train.PPOConfig().exploration_mechanism == train.parse_args([]).exploration_mechanism == "none"
    assert torch.equal(state, torch.get_rng_state())


@pytest.mark.parametrize("mechanism", ["ensemble_ucb", "mean_only", "random_tilt"])
def test_new_prepared_run_preflight_selects_mode_without_writes(monkeypatch, mechanism):
    from dataclasses import asdict
    import sim2d.external_training as external
    plan = object()
    validated = []
    monkeypatch.setattr(external, "build_map_plan", lambda **kwargs: plan)
    monkeypatch.setattr(external, "_validate_map_environment", lambda cfg, actual: validated.append(actual))
    cfg, actual, memory = external.preflight(asdict(config(exploration_mechanism=mechanism,
                                                          exploration_actor_only_tail_updates=1)), {})
    assert cfg.exploration_mechanism == mechanism and cfg.exploration_actor_only_tail_updates == 1
    assert actual is plan and validated == [plan] and memory["total_gib"] > 0


def test_lambda_return_target_uses_existing_terminal_and_rollout_cut_convention():
    cfg = config(gamma=.9, gae_lambda=.5)
    obs, mask, _ = fixture()
    buffer = train.RolloutBuffer()
    buffer.append(obs, mask, np.zeros(16), np.zeros(16), np.full(16, 2.), np.ones(16), False)
    # A non-terminal rollout cut bootstraps from old V for next-active agents.
    _, returns = train.compute_gae(buffer, np.full(16, 3.), cfg, torch.device("cpu"))
    torch.testing.assert_close(returns, torch.full((1, 16), 3.7))
    # Trainer maps BOTH terminated and truncated to done=True; neither bootstraps.
    buffer.dones[0] = 1.
    _, terminal_returns = train.compute_gae(buffer, np.full(16, 999.), cfg, torch.device("cpu"))
    torch.testing.assert_close(terminal_returns, torch.ones(1, 16))


def diagnostic_buffer(codes, *, active=None):
    """Distinct scalar-coded synthetic observations; no environment involved."""
    obs = np.zeros((len(codes), 5, 3, 3), dtype=np.float32)
    obs[:, 0, 0, 0] = codes
    mask = np.zeros((len(codes), 9), dtype=bool)
    mask[:, :2] = True
    buffer = train.RolloutBuffer()
    buffer.append(obs, mask, np.zeros(len(codes)), np.zeros(len(codes)), np.zeros(len(codes)),
                  np.zeros(len(codes)), False, aux=np.zeros((len(codes), 3), dtype=np.float32), active=active)
    return buffer


def test_diagnostic_distribution_and_constant_missing_values_are_json_safe():
    import json
    from sim2d.training_exploration import diagnostic_distribution
    result = diagnostic_distribution([0, 2, 4, np.nan])
    assert result["mean"] == 2 and result["variance"] == pytest.approx(8 / 3)
    assert result["nonfinite_count"] == 1
    assert result["p05"] < result["p50"] < result["p95"]
    assert diagnostic_distribution([])["mean"] is None
    assert diagnostic_distribution([1, 1])["variance"] == 0
    json.dumps(result, allow_nan=False)


def test_all_five_heads_pairwise_reference_correlation_and_disagreement():
    from sim2d.training_exploration import prediction_diagnostics
    base = torch.tensor([[0., 2., 999.], [1., 3., -999.]])
    predictions = torch.stack([base, base * 2, -base, torch.zeros_like(base), base + 1])
    mask = torch.tensor([[True, True, False], [True, True, False]])
    result = prediction_diagnostics(predictions, mask)
    assert len(result["pairs"]) == 10
    pairs = {(p["head_i"], p["head_j"]): p for p in result["pairs"]}
    assert pairs[0, 1]["correlation"] == pytest.approx(1)
    assert pairs[0, 2]["correlation"] == pytest.approx(-1)
    assert pairs[0, 2]["argmax_disagreement"] == 1
    assert pairs[0, 3]["correlation"] is None
    assert result["head_std"]["mean"] > 0
    identical = prediction_diagnostics(torch.stack([base] * 5), mask)
    assert identical["head_std"]["mean"] == 0
    assert identical["mean_pairwise_mse"] == 0


def test_diagnostic_head_membership_counts_and_sample_weighted_loss(monkeypatch):
    from sim2d.training_exploration import ExplorationDiagnostics
    explorer, _, buffer = boundary_fixture()
    recorder = ExplorationDiagnostics()
    membership = torch.ones(3, 64)  # rand < .8 is false unless explicitly included.
    membership[0, 0] = membership[1, 0] = membership[1, 1] = 0
    monkeypatch.setattr(torch, "rand", lambda *args, **kwargs: membership)
    monkeypatch.setattr(explorer.optimizer, "step", lambda: None)
    result = explorer.fit(buffer, torch.zeros(1, 64), diagnostics=recorder)
    heads = result["diagnostics"]["heads"]
    assert [head["included_samples"] for head in heads] == [1, 2, 0]
    assert [head["mse"] for head in heads] == [1., .5, None]
    assert result["q_samples"] == 64 and result["q_loss"] == .75


def test_head_loss_weights_unequal_minibatches_by_samples(monkeypatch):
    from sim2d.training_exploration import ExplorationDiagnostics
    explorer, _, _ = boundary_fixture(ensemble_bootstrap_prob=1.)
    explorer.cfg.ensemble_batch_size = 2
    monkeypatch.setattr(explorer.optimizer, "step", lambda: None)
    result = explorer.fit(diagnostic_buffer([1, 2, 3]), torch.zeros(1, 3), diagnostics=ExplorationDiagnostics())
    assert all(head["included_samples"] == 3 and head["mse"] == pytest.approx(14 / 3)
               for head in result["diagnostics"]["heads"])
    assert result["q_loss"] == 5.75  # Legacy aggregate remains its original mean-of-batches.


def test_empty_active_fit_reports_zero_membership_without_rng_draw():
    from sim2d.training_exploration import ExplorationDiagnostics
    explorer, _, _ = boundary_fixture()
    buffer = diagnostic_buffer([1, 2], active=np.zeros(2, dtype=bool))
    state = torch.get_rng_state()
    result = explorer.fit(buffer, torch.zeros(1, 2), diagnostics=ExplorationDiagnostics())
    assert result["q_samples"] == 0
    assert all(head["included_samples"] == 0 and head["mse"] is None for head in result["diagnostics"]["heads"])
    assert torch.equal(state, torch.get_rng_state())


def test_fixed_reference_is_cloned_and_overlap_is_reported_without_excluding_fit(monkeypatch):
    from sim2d.training_exploration import ExplorationDiagnostics
    explorer, _, _ = boundary_fixture(ensemble_bootstrap_prob=1.)
    recorder = ExplorationDiagnostics(2)
    reference = diagnostic_buffer([77, 78])
    recorder.set_reference(reference.obs[0], reference.masks[0], reference.aux[0], provenance="synthetic never-fit pool")
    reference.obs[0].fill(0)
    assert recorder.reference["obs"][0, 0, 0, 0] == 77
    monkeypatch.setattr(explorer.optimizer, "step", lambda: None)
    first = explorer.fit(diagnostic_buffer([1, 2]), torch.zeros(1, 2), diagnostics=recorder)["diagnostics"]
    assert first["reference"]["available"]
    assert first["reference"]["rows"] == 2
    second = explorer.fit(diagnostic_buffer([77]), torch.zeros(1, 1), diagnostics=recorder)
    assert second["q_samples"] == 1  # Diagnostic contamination never changes training membership.
    assert second["diagnostics"]["reference"]["reason"] == "overlaps Q fit inputs"
    third = explorer.fit(diagnostic_buffer([3]), torch.zeros(1, 1), diagnostics=recorder)
    assert not third["diagnostics"]["reference"]["available"]  # Contamination persists.
    with pytest.raises(ValueError, match="before Q fitting"):
        recorder.set_reference(reference.obs[0], reference.masks[0], reference.aux[0], provenance="replacement")


def test_bias_magnitudes_argmax_changes_and_local_visit_distribution():
    from sim2d.training_exploration import ExplorationDiagnostics
    recorder = ExplorationDiagnostics()
    logits = torch.tensor([[1., 0., 100.], [0., 2., 100.], [1., 0., 100.]])
    bias = torch.tensor([[-2., 2., 900.], [0., 0., 900.], [-2., 2., 900.]])
    mask = torch.tensor([[True, True, False]] * 3)
    recorder.record_actions(logits, bias, torch.tensor([1, 1, 1]), mask, active=[True, True, False],
                            bonus=torch.tensor([[0., 4., 100.]] * 3))
    result = recorder.collection_summary()
    assert result["action_rows"] == 2 and result["argmax_changed_fraction"] == .5
    assert result["bias"]["mean"] == 0 and result["bias"]["variance"] == 2
    assert result["bias"]["p05"] < 0 < result["bias"]["p95"]
    assert result["uncertainty_bonus"]["mean"] == 2
    assert result["argmax_count_delta"] == [-1, 1, 0]
    assert result["selected_local_slot_counts"] == [0, 2, 0]


def test_map_identity_and_active_decision_end_visit_distribution():
    from sim2d.training_exploration import ExplorationDiagnostics
    recorder = ExplorationDiagnostics()
    grid = np.array([[0, 0], [0, -1]], dtype=np.int8)
    env = SimpleNamespace(gt_map=grid)
    identity = recorder.map_identity(env)
    assert identity == recorder.map_identity(SimpleNamespace(gt_map=grid.copy()))
    different = grid.copy()
    different[0, 0] = -1
    assert identity != recorder.map_identity(SimpleNamespace(gt_map=different))
    recorder.record_position_visits(identity, [[0, 0], [1, 0]], [True, False])
    recorder.record_position_visits(identity, [[0, 0], [1, 0]], [True, True])
    visits = recorder.collection_summary()["decision_end_cell_visits"]
    assert [row["count"] for row in visits] == [2, 1]
    assert np.array_equal(env.gt_map, grid)


def test_reference_masks_exclude_invalid_cells_and_all_invalid_fallback_is_finite():
    from sim2d.training_exploration import prediction_diagnostics
    q = torch.tensor([[[3., 999.], [4., 500.]], [[3., -999.], [4., -500.]]])
    result = prediction_diagnostics(q, torch.tensor([[True, False], [False, False]]))
    assert result["valid_predictions"] == 2 and result["head_std"]["mean"] == 0
    assert result["pairs"][0]["argmax_disagreement"] == 0


def test_raw_advantages_and_completed_episode_rates_do_not_mutate_inputs():
    from sim2d.training_exploration import ExplorationDiagnostics
    recorder = ExplorationDiagnostics()
    raw = torch.tensor([[0., 2., 1000.]])
    before = raw.clone()
    recorder.record_advantages(raw, [[True, True, False]])
    recorder.record_episode(success=True, timeout=False, original_return=10)
    recorder.record_episode(success=False, timeout=True, original_return=-1)
    recorder.record_episode(success=False, timeout=False, original_return=-2)  # fleet lost
    result = recorder.collection_summary()
    assert result["raw_advantages"]["variance"] == 1
    assert result["success_fraction"] == result["timeout_fraction"] == result["other_fraction"] == pytest.approx(1 / 3)
    torch.testing.assert_close(raw, before, rtol=0, atol=0)
    recorder.begin_update(2)  # A rollout cut is not an episode timeout.
    assert recorder.collection_summary()["timeout_fraction"] is None


def test_previous_update_validation_before_after_with_episode_and_map_disjoint_slices(monkeypatch):
    from sim2d.training_exploration import ExplorationDiagnostics
    explorer, _, _ = boundary_fixture(ensemble_bootstrap_prob=1.)
    recorder = ExplorationDiagnostics()
    monkeypatch.setattr(explorer.optimizer, "step", lambda: None)
    recorder.begin_update(1)
    recorder.record_transition(1, "episode-1", "map-A")
    recorder.record_transition(1, "episode-2", "map-B")
    first_buffer = diagnostic_buffer([1, 2])
    first = explorer.fit(first_buffer, torch.zeros(1, 2), diagnostics=recorder)
    assert not first["diagnostics"]["validation"]["before"]["available"]
    first_buffer.obs[0].fill(999)  # Stored validation must be independent of reused buffers.
    recorder.begin_update(2)
    recorder.record_transition(2, "episode-2", "map-B")
    def zero_first_action():
        with torch.no_grad():
            for head in explorer.q:
                head.values[0] = 0
    monkeypatch.setattr(explorer.optimizer, "step", zero_first_action)
    result = explorer.fit(diagnostic_buffer([3, 4]), torch.zeros(1, 2), diagnostics=recorder)["diagnostics"]
    before, after = result["validation"]["before"], result["validation"]["after"]
    assert before["previous_update"] == 1 and before["mse"] == 2.5
    assert before["time_disjoint"] is True
    assert before["episode_disjoint"] == dict(rows=1, mse=1.)
    assert before["map_disjoint"] == dict(rows=1, mse=1.)
    assert after["mse"] == 0 and after["map_disjoint"]["mse"] == 0


def test_unknown_or_shared_episode_map_is_not_claimed_disjoint(monkeypatch):
    from sim2d.training_exploration import ExplorationDiagnostics
    explorer, _, _ = boundary_fixture(ensemble_bootstrap_prob=1.)
    recorder = ExplorationDiagnostics()
    monkeypatch.setattr(explorer.optimizer, "step", lambda: None)
    explorer.fit(diagnostic_buffer([1]), torch.zeros(1, 1), diagnostics=recorder)
    result = explorer.fit(diagnostic_buffer([2]), torch.zeros(1, 1), diagnostics=recorder)["diagnostics"]
    assert result["validation"]["after"]["episode_disjoint"] == dict(rows=0, mse=None)
    assert result["validation"]["after"]["map_disjoint"] == dict(rows=0, mse=None)


def test_guard_diagnostics_measure_applied_q_after_rollback():
    from sim2d.training_exploration import ExplorationDiagnostics
    explorer, actor, buffer = boundary_fixture(ensemble_bootstrap_prob=1.)
    recorder = ExplorationDiagnostics()
    reference = diagnostic_buffer([77])
    recorder.set_reference(reference.obs[0], reference.masks[0], reference.aux[0], provenance="synthetic reference")
    result = explorer.fit_guarded(actor, buffer, torch.full((1, 64), 10.), 1, diagnostics=recorder)
    diag = result["diagnostics"]
    assert result["boundary"]["q_rejected"] and diag["q_fit_rejected"]
    assert diag["q_state"] == "applied_after_guard"
    assert diag["reference"]["head_std"]["mean"] == 0
    assert diag["reference"]["pairs"][0]["mse"] == 0


@pytest.mark.parametrize("mechanism", ["ensemble_ucb", "mean_only", "random_tilt"])
def test_diagnostics_on_off_preserves_actions_fit_guard_parameters_adam_and_rng(mechanism):
    from sim2d.training_exploration import build_exploration
    torch.manual_seed(173)
    cfg = config(exploration_mechanism=mechanism, local_window=5)
    off = build_exploration(cfg, 0, torch.device("cpu"))
    torch.manual_seed(173)
    on = build_exploration(config(exploration_mechanism=mechanism, local_window=5, exploration_diagnostics=True),
                           0, torch.device("cpu"))
    actor = make_model(train, 0)
    obs, mask, _ = fixture()
    buffer = train.RolloutBuffer()
    outputs = []
    for explorer in (off, on):
        torch.manual_seed(174)
        outputs.append(explorer.select_actions(actor, obs, mask, torch.device("cpu")))
        if explorer is off:
            state_off = torch.get_rng_state().clone()
        else:
            assert torch.equal(state_off, torch.get_rng_state())
    for a, b in zip(outputs[0], outputs[1]):
        assert a.tobytes() == b.tobytes()
    actions, log_probs, values = outputs[0]
    buffer.append(obs, mask, actions, log_probs, values, np.zeros(16), False)
    stats = []
    for explorer in (off, on):
        torch.manual_seed(175)
        stats.append(explorer.fit_guarded(actor, buffer, torch.ones(1, 16), 2))
        if explorer is off:
            state_off = torch.get_rng_state().clone()
        else:
            assert torch.equal(state_off, torch.get_rng_state())
    assert "diagnostics" not in stats[0] and "diagnostics" in stats[1]
    assert {k: v for k, v in stats[1].items() if k != "diagnostics"} == stats[0]
    assert_tree_equal(off.state_dict(), on.state_dict())


@pytest.mark.parametrize("mechanism", ["ensemble_ucb", "mean_only", "random_tilt"])
def test_optin_diagnostics_matches_before_snapshot_over_two_guarded_fits(mechanism):
    """Compare actual pre-edit code, not two copies of the new implementation."""
    from sim2d.training_exploration import build_exploration
    path = Path(__file__).resolve().parents[1] / "docs/research/logs/raw/TASK-173_exploration-diagnostics_20261109-135500+0900/training_exploration.before.py"
    spec = importlib.util.spec_from_file_location("task173_before_exploration", path)
    original = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(original)
    torch.manual_seed(177)
    before = original.build_exploration(config(exploration_mechanism=mechanism, local_window=5), 0, torch.device("cpu"))
    torch.manual_seed(177)
    after = build_exploration(config(exploration_mechanism=mechanism, local_window=5, exploration_diagnostics=True),
                              0, torch.device("cpu"))
    reference_obs, reference_mask, _ = fixture()
    after.diagnostics.set_reference(reference_obs + 77, reference_mask, provenance="synthetic never-fit validation")
    actor = make_model(train, 0)
    for update in (1, 2):
        after.diagnostics.begin_update(update)
        outputs = []
        obs = reference_obs + update
        for explorer in (before, after):
            torch.manual_seed(178 + update)
            selected = explorer.select_actions(actor, obs, reference_mask, torch.device("cpu"))
            buffer = train.RolloutBuffer()
            buffer.append(obs, reference_mask, *selected, np.zeros(16), False)
            result = explorer.fit_guarded(actor, buffer, torch.full((1, 16), 2.), update + 1)
            result.pop("diagnostics", None)
            outputs.append((tuple(value.tobytes() for value in selected), result, explorer.state_dict(), torch.get_rng_state(),
                            np.random.get_state()[1].tobytes(), random.getstate()))
        assert_tree_equal(outputs[0], outputs[1])
    if mechanism != "random_tilt":
        assert after.diagnostics.validation_before["available"]


def test_diagnostic_cli_npz_reference_and_none_dormancy(tmp_path):
    from sim2d.training_exploration import build_exploration
    buffer = diagnostic_buffer([77, 78])
    path = tmp_path / "validation_reference.npz"
    np.savez(path, obs=buffer.obs[0], mask=buffer.masks[0], aux=buffer.aux[0])
    cfg = train.parse_args(["--exploration-mechanism", "ensemble_ucb", "--obs-mode", "local",
                            "--env-variant", "component", "--comm-preset", "mesh", "--local-window", "3",
                            "--exploration-diagnostics", "--exploration-diagnostics-reference", str(path)])
    explorer = build_exploration(cfg, 3, torch.device("cpu"))
    assert len(explorer.diagnostics.reference["obs"]) == 2
    assert train.PPOConfig().exploration_diagnostics is False
    # Even an absent reference path remains completely dormant on none.
    cfg.exploration_mechanism = "none"
    cfg.exploration_diagnostics_reference = str(tmp_path / "missing.npz")
    state = torch.get_rng_state()
    assert build_exploration(cfg, 3, torch.device("cpu")) is None
    assert torch.equal(state, torch.get_rng_state())


def test_usefulness_summary_associates_only_preceding_diagnostics_and_actor_only_changes():
    from sim2d.training_exploration import summarize_exploration_usefulness
    rows = []
    for start, disagreement, change in ((0, 1., 0.), (4, 2., 1.), (8, 3., 2.)):
        rows.extend([dict(update=start + 1, disagreement=disagreement, original_return=10.),
                     dict(update=start + 2, disagreement=disagreement, original_return=10. + change)])
    rows.append(dict(update=4, disagreement=999., original_return=-999.))  # Simultaneous, not prior.
    evals = [dict(update=0, reward=0.), dict(update=4, reward=0.),
             dict(update=8, reward=1.), dict(update=12, reward=3.)]
    result = summarize_exploration_usefulness(rows, evals)
    assert result["actor_only_change"] == dict(intervals=3, correlation=pytest.approx(1))
    assert result["original_return_change"] == dict(intervals=3, correlation=pytest.approx(1))
    assert result["intervals"][0]["diagnostic_updates"] == [1, 2]
    assert "verdict" not in result and "rejection" in result["interpretation"]


def test_usefulness_summary_missing_constant_or_insufficient_evidence_has_no_correlation():
    from sim2d.training_exploration import summarize_exploration_usefulness
    result = summarize_exploration_usefulness([], [])
    assert result["actor_only_change"] == dict(intervals=0, correlation=None)
    rows = [dict(update=1, disagreement=1., original_return=None), dict(update=3, disagreement=1., original_return=None)]
    evaluations = [dict(update=0, reward=1.), dict(update=2, reward=0.), dict(update=4, reward=-1.)]
    result = summarize_exploration_usefulness(rows, evaluations)
    assert result["actor_only_change"] == dict(intervals=2, correlation=None)
