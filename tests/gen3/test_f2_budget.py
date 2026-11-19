"""F2(2026-11-19) X4a-01·02 회귀 시험: BC 예산 포함과 롤아웃 올림 뒤 실제 예산 비교.

감사 재현(``.tmp/x4_audit/x4a_probe.py``의 ``budget``, ``x4a_extra.py``의 ``bc_budget``)을 고정한다. 학습은 하지 않는다.
"""
from __future__ import annotations

import pytest

from sim2d_gen3.experiment import get_preset, validate
from sim2d_gen3.experiment.budget import BudgetError, bc_env_decisions, effective_decisions, suggest_total
from sim2d_gen3.learn.spec_adapter import SpecAdapterError, adapt


def _f2(report, severity=None):
    return [f for f in report.all() if f.check_id == "F2" and (severity is None or f.severity == severity)]


def test_audit_repro_rollout_rounding_is_an_f2_error():
    """X4a-02: 요청 1000, 롤아웃 128(1024 사용) 대 513(1026 사용). 수정 전에는 F2 오류가 없었다."""
    b = get_preset("b0_nominal").with_(**{"train.total_decisions": 1000})
    c = b.with_(**{"train.ppo.rollout_steps": 513})
    errors = _f2(validate([("a", b), ("c", c)]), "error")
    assert errors, "rounded budgets that differ must be an F2 error"
    msg = " ".join(f.message for f in errors)
    assert "1024" in msg and "1026" in msg and "롤아웃" in msg
    assert "65664" in msg            # 두 롤아웃 길이의 최소공배수: 올림 없이 같은 결정 수가 되는 총 예산 제안
    assert effective_decisions(b)["total_env_decisions"] == 1024
    assert effective_decisions(c)["total_env_decisions"] == 1026


def test_same_rollout_has_no_f2_error():
    b = get_preset("b0_nominal").with_(**{"train.total_decisions": 1000})
    assert not _f2(validate([("a", b), ("b", get_preset("m2a_guidance_channels").with_(
        **{"train.total_decisions": 1000}))]), "error")


def test_suggest_total_aligns_rollouts():
    a = effective_decisions(get_preset("b0_nominal").with_(**{"train.total_decisions": 1000}))
    c = effective_decisions(get_preset("b0_nominal").with_(**{"train.total_decisions": 1000,
                                                               "train.ppo.rollout_steps": 513}))
    r = suggest_total([a, c])
    assert r == 65664 and r % 128 == 0 and r % 513 == 0


def test_audit_repro_bc_cost_counted_in_total_budget():
    """X4a-01: E2(BC + PPO)는 BC 결정 수를 총 예산에서 뺀 PPO 몫을 쓰고, 총 결정 수가 B0와 같다."""
    b0 = get_preset("b0_nominal").with_(**{"train.total_decisions": 100000})
    e2 = get_preset("m2c_bc_warmstart").with_(**{"train.total_decisions": 100000})
    pb, pe = effective_decisions(b0), effective_decisions(e2)
    assert pe["bc_env_decisions"] == 4 * 2048 == bc_env_decisions(e2.to_dict()["method"])
    assert pb["ppo_updates"] == 782 and pe["ppo_updates"] == 718
    assert pb["total_env_decisions"] == pe["total_env_decisions"] == 100096
    assert pe["budget_kind"] == "bc_plus_ppo" and pe["bc_counted_in_budget"]
    assert not _f2(validate([("b0", b0), ("e2", e2)]), "error")


def test_bc_decisions_match_runner_args():
    from sim2d_gen3.learn.modules.bc_runner import RUNNER_DEFAULTS, runner_args
    e1 = get_preset("m2c_bc_only").with_(**{"method.module_options.bc_runner": {"dagger_iterations": 3,
                                                                              "decisions_per_iteration": 100}})
    args = runner_args(e1.to_dict()["method"])
    assert bc_env_decisions(e1.to_dict()["method"]) == args["dagger_iterations"] * args["decisions_per_iteration"] == 300
    assert bc_env_decisions({}) == RUNNER_DEFAULTS["dagger_iterations"] * RUNNER_DEFAULTS["decisions_per_iteration"]


def test_audit_repro_e1_is_a_separate_budget_kind():
    """X4a-01(d): E1(복제만)은 bc_only 예산 종류로 F2 동일 예산 비교에서 빠지고 정보로 보고된다."""
    b0 = get_preset("b0_nominal").with_(**{"train.total_decisions": 100000})
    e1 = get_preset("m2c_bc_only").with_(**{"train.total_decisions": 100000})
    p = effective_decisions(e1)
    assert p["budget_kind"] == "bc_only" and p["total_env_decisions"] == 8192 and p["ppo_updates"] == 0
    rep = validate([("b0", b0), ("e1", e1)])
    assert not _f2(rep, "error")
    info = [f.message for f in _f2(rep, "info")]
    assert any("bc_only" in m and "8192" in m and "100096" in m for m in info), info


def test_bc_that_eats_the_budget_is_an_error():
    e2 = get_preset("m2c_bc_warmstart").with_(**{"train.total_decisions": 5000})
    with pytest.raises(BudgetError, match="PPO 몫"):
        effective_decisions(e2)
    assert _f2(validate(e2), "error")


def test_ppo_only_accounting_warns_and_compares_ppo_decisions():
    b0 = get_preset("b0_nominal").with_(**{"train.total_decisions": 100000})
    e2 = get_preset("m2c_bc_warmstart").with_(**{"train.total_decisions": 100000,
                                                 "train.budget_accounting": "ppo_only"})
    p = effective_decisions(e2)
    assert p["ppo_updates"] == 782 and p["counted_in_unit"] == 100096 and p["total_env_decisions"] == 108288
    rep = validate([("b0", b0), ("e2", e2)])
    assert not _f2(rep, "error")
    assert any("ppo_only" in f.message for f in _f2(rep, "warning"))


def test_mixed_accounting_between_bc_arms_is_an_error():
    e2 = get_preset("m2c_bc_warmstart").with_(**{"train.total_decisions": 100000})
    e2p = e2.with_(**{"train.budget_accounting": "ppo_only", "method.name": "M2c-p"})
    assert any("예산 방식" in f.message for f in _f2(validate([("a", e2), ("b", e2p)]), "error"))


def test_budget_accounting_default_does_not_change_hashes():
    b = get_preset("b0_nominal")
    assert "budget_accounting" not in b.hash_payload()["train"]
    assert b.with_(**{"train.budget_accounting": "ppo_only"}).spec_sha256() != b.spec_sha256()
    cfg = adapt(b, device_probe=False)
    assert cfg.spec_sha256() == adapt(b.to_dict(), device_probe=False).spec_sha256()


def test_learner_uses_the_shared_budget_function():
    """X4a-02: 학습기(LearnConfig)와 F2가 같은 함수를 쓴다. E2 파생 spec(learn.prior_stage_decisions)의 PPO 업데이트 수는
    원래 arm 계획의 PPO 몫과 같고, M2c 보조 손실의 가중치 일정도 같은 값을 쓴다."""
    from sim2d_gen3.learn.evaluate import context_of
    from sim2d_gen3.learn.modules.m2_guidance import total_updates_from_context
    e2 = get_preset("m2c_bc_warmstart").with_(**{"train.total_decisions": 100000})
    arm = effective_decisions(e2)
    derived = e2.to_dict()
    derived["train"]["stages"] = ["ppo"]
    derived["learn"] = {"prior_stage_decisions": arm["bc_env_decisions"]}
    cfg = adapt(derived, device_probe=False)
    assert cfg.total_updates() == arm["ppo_updates"] == 718
    assert total_updates_from_context(context_of(cfg)) == 718
    assert cfg.budget()["total_env_decisions"] == arm["total_env_decisions"]
    b0 = adapt(get_preset("b0_nominal").with_(**{"train.total_decisions": 100000}), device_probe=False)
    assert b0.total_updates() == effective_decisions(get_preset("b0_nominal").with_(
        **{"train.total_decisions": 100000}))["ppo_updates"] == 782


def test_overrides_and_units():
    d = get_preset("b0_nominal").with_(**{"train.total_decisions": 1000}).to_dict()
    d["learn"] = {"total_updates": 3}
    p = effective_decisions(d)
    assert p["ppo_updates"] == 3 and p["total_updates_overridden"]
    d["learn"] = {"budget_unit": "robot_decisions"}
    p = effective_decisions(d)
    assert p["decisions_per_update"] == 128 * 16 and p["ppo_updates"] == 1
    with pytest.raises(SpecAdapterError):
        adapt(get_preset("b0_nominal").with_(**{"train.total_decisions": 10}).to_dict() | {"learn": {
            "prior_stage_decisions": 100}}, device_probe=False)


def test_learner_dicts_with_learn_overrides_are_checked():
    """X4a-02: ``learn.total_updates``·``budget_unit`` 덮어쓰기도 같은 함수로 비교한다(``validate()``는 learn 구획을 모름)."""
    from sim2d_gen3.experiment.fairness import check_learner_budgets
    a = get_preset("b0_nominal").with_(**{"train.total_decisions": 1024}).to_dict()
    b = get_preset("m2a_guidance_channels").with_(**{"train.total_decisions": 1024}).to_dict()
    assert not [f for f in check_learner_budgets([("a", a), ("b", b)]) if f.severity == "error"]
    b["learn"] = {"total_updates": 9}
    errs = [f for f in check_learner_budgets([("a", a), ("b", b)]) if f.severity == "error"]
    assert errs and "1152" in errs[0].message


def test_run_stages_checks_budget_before_e1(tmp_path):
    """BC가 총 예산을 다 쓰는 spec은 E1을 시작하기 전에 거부된다(학습 없음)."""
    from sim2d_gen3.learn.run import run_stages
    spec = get_preset("m2c_bc_warmstart").with_(**{"train.total_decisions": 5000}).to_dict()
    with pytest.raises(BudgetError):
        run_stages(spec, out_root=str(tmp_path), console=False)
    assert not (tmp_path / "logs").exists()
