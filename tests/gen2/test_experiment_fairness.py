"""sim2d_gen2.experiment.fairness: F1~F12 통과 예와 위반 예."""
import json

import pytest

from sim2d_gen2.experiment import ExperimentSpec, build_matrix, check_capacity, get_preset, stage1_matrix, validate
from sim2d_gen2.experiment.fairness import CHECKS


def B0():
    return get_preset("b0_nominal")


def errors(obj, cid, **kw):
    return [f for f in validate(obj, **kw).errors if f.check_id == cid]


def warnings(obj, cid, **kw):
    return [f for f in validate(obj, **kw).warnings if f.check_id == cid]


def arms(*pairs):
    return list(pairs)


def test_all_twelve_checks_defined_with_korean_text_and_fix():
    assert sorted(CHECKS, key=lambda c: int(c[1:])) == [f"F{i}" for i in range(1, 13)]
    for c in CHECKS.values():
        assert c.title and c.fix and c.fields
    f = errors(arms(("a", B0()), ("b", B0().with_(**{"train.seeds": [1, 2, 3, 4, 5]}))), "F1")[0]
    assert f.fields and f.fix and f.arms == ("b",) and "train.seeds" in f.message


def test_report_ok_flag_follows_errors():
    rep = validate(B0())
    assert rep.ok and not rep.errors
    bad = validate(B0().with_(**{"course.eval_sets": ["test_id"]}))
    assert not bad.ok
    assert "F10" in bad.ids("error")
    assert "공정성 점검" in bad.to_markdown()


# ---------------------------------------------------------------------------------------------- F1
def test_f1_same_training_maps_and_seeds():
    assert not errors(arms(("a", B0()), ("b", get_preset("m3_privileged_critic"))), "F1")
    assert errors(arms(("a", B0()), ("b", B0().with_(**{"train.seeds": [1, 2, 3, 4, 5]}))), "F1")
    assert errors(arms(("a", B0()), ("b", B0().with_(**{"course.map_seed": 9}))), "F1")
    assert errors(arms(("a", B0()), ("b", B0().with_(**{"course.train_max_maps": 100}))), "F1")
    tagged = B0().with_(**{"course.train_max_maps": 100, "course.train_maps_factor_tag": "S1-8_maps100"})
    assert not errors(arms(("a", B0()), ("b", tagged)), "F1")
    # 단일: 학습 집합이 보류 집합이면 오류
    assert errors(B0().with_(**{"course.train_set": "test_id"}), "F1")
    # 비학습 기준선은 학습 시드가 달라도 F1과 무관
    assert not errors(arms(("a", B0()), ("r", get_preset("r1_local_window").with_(**{"train.seeds": [1]}))), "F1")


# ---------------------------------------------------------------------------------------------- F2
def test_f2_same_budget_in_decisions():
    a = B0().with_(**{"train.total_decisions": 1_000_000})
    assert not errors(arms(("a", a), ("b", get_preset("m3_privileged_critic").with_(**{"train.total_decisions": 1_000_000}))), "F2")
    assert errors(arms(("a", a), ("b", a.with_(**{"train.total_decisions": 2_000_000, "method.name": "x"}))), "F2")
    x5 = get_preset("b0_budget_x5").with_(**{"train.total_decisions": 1_000_000})
    assert not errors(arms(("a", a), ("x5", x5)), "F2")                          # 의도적 예외(표시됨)
    assert any(f.check_id == "F2" and "의도적 예외" in f.message for f in validate(arms(("a", a), ("x5", x5))).info)
    assert errors(a.with_(**{"train.budget_factor": 5.0}), "F2")                  # 표시 없는 배수
    assert errors(arms(("a", a), ("x5", x5.with_(**{"train.total_decisions": 7}))), "F2")   # 기본 예산이 다름


# ---------------------------------------------------------------------------------------------- F3
def test_f3_same_evaluation_conditions():
    assert not errors(arms(("a", B0()), ("b", get_preset("m2a_guidance_channels"))), "F3")
    assert errors(arms(("a", B0()), ("b", B0().with_(**{"eval.horizon": 900, "method.name": "x"}))), "F3")
    assert errors(arms(("a", B0()), ("b", B0().with_(**{"link.eval_conditions": ["nominal"]}))), "F3")
    assert errors(arms(("a", B0()), ("b", B0().with_(**{"eval.seeds_per_map": 3}))), "F3")
    # 같은 이름이 다른 조건으로 풀리면 오류
    c1 = B0().with_(**{"link.custom_conditions": {"x": {"profile": "wifi5_office", "protocol": "unreliable"}},
                       "link.eval_conditions": ["nominal", "x"]})
    c2 = c1.with_(**{"link.custom_conditions.x": {"profile": "wifi24_office", "protocol": "unreliable"}})
    assert errors(arms(("a", c1), ("b", c2)), "F3")


# ---------------------------------------------------------------------------------------------- F4
def test_f4_decoder_mix_is_warning():
    s = B0().with_(**{"eval.decoder": "sample", "eval.temperature": 1.0})
    assert warnings(arms(("a", B0()), ("b", s)), "F4")
    assert not warnings(arms(("a", B0()), ("b", get_preset("m3_privileged_critic"))), "F4")
    # 등급 올리기는 허용
    up = arms(("a", B0().with_(**{"fairness.severity_overrides": {"F4": "error"}})),
              ("b", s.with_(**{"fairness.severity_overrides": {"F4": "error"}})))
    assert errors(up, "F4")


# ---------------------------------------------------------------------------------------------- F5
def test_f5_info_class_must_match_registry():
    assert not errors(get_preset("m2a_guidance_channels"), "F5")
    assert errors(get_preset("m2a_guidance_channels").with_(**{"method.info_class": "self"}), "F5")
    assert errors(B0().with_(**{"method.info_class": None}), "F5")
    assert errors(get_preset("m3_privileged_critic").with_(**{"method.info_class": "self"}), "F5")
    mixed = validate(arms(("a", B0()), ("b", get_preset("m2a_guidance_channels"))))
    assert any(f.check_id == "F5" and "등급별" in f.message for f in mixed.info)


# ---------------------------------------------------------------------------------------------- F6
def test_f6_capacity_record():
    m = arms(("B0", B0()), ("M1", get_preset("m1_nodes")))
    ok = {"B0": {"trainable_params": 1_000_000, "infer_ms_per_decision": 1.0},
          "M1": {"trainable_params": 1_500_000, "infer_ms_per_decision": 2.0}}
    assert not [f for f in check_capacity(ok, m) if f.severity == "warning"]
    bad = dict(ok, M1={"trainable_params": 3_000_000, "infer_ms_per_decision": 2.0})
    found = check_capacity(bad, m)
    assert any("2배" in f.message for f in found)
    assert any(f.check_id == "F6" for f in validate(m, capacity_record=bad).warnings)
    assert any("기록이 없다" in f.message for f in check_capacity({"B0": ok["B0"]}, m))
    assert any(f.check_id == "F6" for f in validate(m).info)    # 학습 전에는 참고


# ---------------------------------------------------------------------------------------------- F7
def test_f7_same_tuning_effort():
    assert not warnings(arms(("a", B0()), ("b", get_preset("m3_privileged_critic"))), "F7")
    assert warnings(arms(("a", B0()), ("b", get_preset("m3_privileged_critic").with_(**{"train.ppo.lr": 1e-4}))), "F7")


# ---------------------------------------------------------------------------------------------- F8
def test_f8_degradation_training_needs_matched_baseline():
    m7a, m7b, matched = (get_preset("m7a_degradation_training"), get_preset("m7b_link_state_obs"),
                         get_preset("b0_degradation_matched"))
    assert errors(arms(("B0", B0()), ("M7a", m7a)), "F8")
    assert errors(arms(("M7a", m7a),), "F8")
    assert errors(arms(("B0", B0()), ("M7b", m7b)), "F8")
    assert not errors(arms(("B0", B0()), ("M7a", m7a), ("B0deg", matched)), "F8")
    assert not errors(arms(("B0", B0()), ("M7a", m7a), ("M7b", m7b), ("B0deg", matched)), "F8")
    # 열화 폭이 다르면 일치 기준선이 아니다
    off = matched.with_(**{"link.train_randomize_spread": 0.1})
    assert errors(arms(("M7a", m7a), ("B0deg", off)), "F8")
    # 표시가 없으면 일치 기준선이 아니다
    unflagged = matched.with_(**{"link.degradation_matched_training": False})
    assert errors(arms(("M7a", m7a), ("B0deg", unflagged)), "F8")
    # 단일 일관성: 모듈 없이 spread만 있으면 오류, 일치 기준선에 다른 모듈이 섞이면 오류
    assert errors(B0().with_(**{"link.train_randomize_spread": 0.2}), "F8")
    assert errors(B0().with_(**{"link.train_map_drop_prob": 0.2}), "F8")
    assert errors(matched.with_(**{"method.critic": "privileged_critic", "method.info_class": "train_privileged"}), "F8")


# ---------------------------------------------------------------------------------------------- F9
def test_f9_baselines_same_harness():
    r1 = get_preset("r1_local_window")
    assert not errors(arms(("B0", B0()), ("R1", r1)), "F9")
    assert errors(arms(("B0", B0()), ("R1", r1.with_(**{"eval.horizon": 600}))), "F9")
    assert errors(arms(("B0", B0()), ("R1", r1.with_(**{"eval.harness": "legacy_notebook"}))), "F9")
    assert errors(arms(("B0", B0()), ("R1", r1.with_(**{"link.eval_conditions": ["nominal"]}))), "F9")


# ---------------------------------------------------------------------------------------------- F10
def test_f10_held_out_sets_need_frozen_record(tmp_path):
    held = B0().with_(**{"course.eval_sets": ["val_v2", "test_id"]})
    assert errors(held, "F10")
    assert not errors(held.with_(**{"course.unlock_record": {"status": "FROZEN", "doc": "prereg_v1.md"}}), "F10")
    assert errors(held.with_(**{"course.unlock_record": {"status": "DRAFT"}}), "F10")
    rec = tmp_path / "unlock.json"
    rec.write_text(json.dumps({"status": "FROZEN"}), encoding="utf-8")
    by_path = held.with_(**{"course.unlock_record": str(rec)})
    assert errors(by_path, "F10")                                    # 파일을 읽지 않으면 확인 불가
    assert not errors(by_path, "F10", check_files=True)
    rec.write_text(json.dumps({"status": "DRAFT"}), encoding="utf-8")
    assert errors(by_path, "F10", check_files=True)
    assert errors(held.with_(**{"course.unlock_record": str(tmp_path / "missing.json")}), "F10", check_files=True)
    assert not errors(B0(), "F10")


# ---------------------------------------------------------------------------------------------- F11
def test_f11_selection_rule_only_on_validation():
    assert not errors(B0(), "F11")
    assert errors(B0().with_(**{"train.selection_split": "test_id"}), "F11")
    assert errors(B0().with_(**{"train.selection_rule": "best_test_d95"}), "F11")
    assert errors(B0().with_(**{"train.early_stopping": "test_family"}), "F11")
    assert errors(arms(("a", B0()), ("b", B0().with_(**{"train.selection_rule": "final_checkpoint"}))), "F11")


# ---------------------------------------------------------------------------------------------- F12
def test_f12_statistics_reporting():
    assert not warnings(B0(), "F12")
    assert warnings(B0().with_(**{"eval.report": ["rmst"]}), "F12")
    assert warnings(B0().with_(**{"eval.bootstrap": {"n_resamples": 1000, "seed": 0, "strata": ["map"]}}), "F12")
    assert warnings(B0().with_(**{"train.seeds": [7]}), "F12")


# ---------------------------------------------------------------------------------------------- 계약 조정
def test_disabled_error_check_is_announced():
    s = B0().with_(**{"fairness.enabled": [f"F{i}" for i in range(1, 13) if i != 10],
                      "course.eval_sets": ["test_id"]})
    rep = validate(s)
    assert "F10" not in rep.ids("error")
    assert any(f.check_id == "FX" and "F10" in f.message for f in rep.warnings)


def test_matrix_level_meta_checks():
    rep = validate(arms(("a", B0()), ("b", B0().with_(**{"fairness.capacity_ratio_warn": 3.0}))))
    assert "M0" in rep.ids("error")
    rep = validate(arms(("a", B0()), ("b", B0().with_(**{"method.name": "copy"}))))
    assert "M1" in rep.ids("error")                                   # 내용이 같은 arm


def test_stage1_default_matrix_is_fair():
    m = stage1_matrix()
    rep = m.validate()
    assert rep.ok, str(rep)
    assert len(m) == 17
