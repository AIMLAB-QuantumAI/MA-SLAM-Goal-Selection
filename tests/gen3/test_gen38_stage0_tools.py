"""[Gen.3.8] 0단계 도구(`scripts/gen3/regress_gen38.py`, `gen38_pilot.py`)의 합성 입력 시험. 시뮬레이션은 돌리지 않는다."""
import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


P = _load("t_gen38_pilot", "scripts/gen3/gen38_pilot.py")
R = _load("t_regress_gen38", "scripts/gen3/regress_gen38.py")
SPEC = P.load_spec()
PHI = [0.15, 0.25]
KAPPA = [1.0, 0.75]


# ------------------------------------------------------------------------------------------------ 분위수와 해제 확인
def test_quantile_right_edge_and_undefined():
    h = [0.0] * 100
    assert P.quantile(h, 0.5) is None
    h[0], h[9], h[99] = 25.0, 70.0, 5.0
    assert P.quantile(h, 0.25) == 0.01                  # 누적 비율이 정확히 q면 그 칸
    assert P.quantile(h, 0.26) == 0.10
    assert P.quantile(h, 0.95) == 0.10
    assert P.quantile(h, 0.96) == 1.0
    rho = [0.0] * 501
    rho[500] = 1.0
    assert P.quantile(rho, 0.5) == float("inf")


def test_unlatch_check_strict_inequalities():
    assert P.unlatch_check(0.11, 0.09)
    assert not P.unlatch_check(0.10, 0.09)
    assert not P.unlatch_check(0.11, 0.10)
    assert not P.unlatch_check(None, 0.09)
    assert not P.unlatch_check(0.11, None)


# ------------------------------------------------------------------------------------------------ 교체 규칙
def test_both_pass_unchanged_even_without_interval():
    out = P.replace_axis(PHI, [0.15, 0.25, 0.3], 0.5, 0.1, descending=False)
    assert out["axis"] == PHI and not out["replacements"] and not out["separation_failure"]
    assert out["interval_note"]


def test_one_fails_replaced_by_nearest_midpoint_and_resorted():
    out = P.replace_axis(PHI, [0.25, 0.1, 0.35], 0.05, 0.2, descending=False)      # 중점 0.125
    assert out["axis"] == [0.1, 0.25]
    assert out["replacements"] == [{"from": 0.15, "to": 0.1, "target": 0.125}]
    g = P.replace_axis(KAPPA, [0.75, 0.8, 0.9], 0.7, 0.9, descending=True)         # 1.0 탈락, 중점 0.8
    assert g["axis"] == [0.8, 0.75]


def test_one_fails_tie_picks_stricter():
    out = P.replace_axis(PHI, [0.25, 0.1, 0.2], 0.1, 0.2, descending=False)        # 중점 0.15, 0.1과 0.2가 동률
    assert out["axis"] == [0.2, 0.25]


def test_both_fail_third_points():
    out = P.replace_axis(PHI, [0.1, 0.2, 0.3, 0.4], 0.1, 0.4, descending=False)    # 0.2, 0.3
    assert out["axis"] == [0.2, 0.3]
    g = P.replace_axis(KAPPA, [0.5, 0.55, 0.9, 0.95], 0.5, 0.95, descending=True)  # 0.65 -> 0.55, 0.80 -> 0.9
    assert g["axis"] == [0.9, 0.55]
    assert [r["to"] for r in g["replacements"]] == [0.55, 0.9]


def test_single_passing_value_reduces_axis():
    one = P.replace_axis(PHI, [0.25], 0.1, 0.3, descending=False)
    assert one["axis"] == [0.25] and not one["separation_failure"]
    both = P.replace_axis(PHI, [0.3], 0.1, 0.3, descending=False)
    assert both["axis"] == [0.3] and not both["separation_failure"]


@pytest.mark.parametrize("passing,a,b", [([], 0.1, 0.3), ([0.25], 0.3, 0.3), ([0.25], 0.4, 0.3),
                                         ([0.25], None, 0.3), ([0.25], 0.1, None)])
def test_separation_failure(passing, a, b):
    out = P.replace_axis(PHI, passing, a, b, descending=False)
    assert out["separation_failure"] and out["axis"] is None


def test_passing_values_limits_are_inclusive():
    firing = {"t": {"0.150": 0.5, "0.250": 0.49}, "f": {"0.150": 0.05, "0.250": 0.0}}
    assert P.passing_values([0.15, 0.25], firing, target="t", target_min=0.5, ceilings={"f": 0.05},
                            key=".3f") == [0.15]
    firing["f"]["0.150"] = None
    assert P.passing_values([0.15], firing, target="t", target_min=0.5, ceilings={"f": 0.05}, key=".3f") == []


# ------------------------------------------------------------------------------------------------ 보고 전체
def _modules(cond, *, l_fires=True, g_fires=True):
    """``l_fires``/``g_fires``가 거짓이면 그 모듈의 목표 조건 발동이 0이라 통과 값이 없고 분리 실패가 된다."""
    sweep = SPEC["stage0"]["pilot"]["shadow_records"]
    phi, kappa = sweep["L_virtual_latches"]["phi"], sweep["G_virtual"]["kappa_min"]

    def hist(k):
        h = [0.0] * 100
        h[k] = 10.0
        return h

    fire_l = {f"{v:.3f}": 80.0 if l_fires and cond == "loss30" and v <= 0.2 else 0.0 for v in phi}
    fire_g = {f"{v:.2f}": 90.0 if g_fires and cond == "sub_ghz_lowrate" else 0.0 for v in kappa}
    rho = [0.0] * 501
    rho[1] = 1.0
    cls = {k: {"n": 1, "bytes": 10} for k in P.B_CLASSES}
    return {"states": {"L": "shadow", "G": "shadow", "B": "shadow"}, "robot_s_total": 100.0, "rho_hist": rho,
            "L": {"hist_fD": hist(23 if cond == "loss30" else 3), "hist_q1": hist(30 if cond == "loss30" else 2),
                  "virtual": {"unlatch": fire_l, "nounlatch": dict(fire_l)}},
            "G": {"hist_kappa": hist(99 if cond == "sub_ghz_lowrate" else 40), "virtual": fire_g},
            "B": {"sum_S": 300.0, "sum_A": 250.0, "virtual": {"1.15": cls, "1.05": cls}}}


def test_analyze_synthetic_report_and_markdown():
    data = {c: [_modules(c), _modules(c)] for c in SPEC["tuning"]["conditions"]}
    rep = P.analyze(data, SPEC)
    assert rep["unlatch"]["loss_unlatch"] is True
    assert rep["L"]["passing_values"] == [0.05, 0.075, 0.1, 0.125, 0.15, 0.175, 0.2]
    assert (rep["L"]["a"], rep["L"]["b"]) == (0.04, 0.24)
    assert rep["L"]["axis"] == [0.125, 0.15]            # 0.25 탈락, 중점 0.14 -> 남은 0.15를 뺀 가장 가까운 0.125
    assert rep["G"]["axis"] == KAPPA                    # 시운전 기록은 G도 그대로 남긴다
    assert len(rep["H38_candidates"]) == 4              # v1.1: L 축 2값 x B 축 2값, G 축 없음
    assert rep["H38_candidates"] == [{"loss_phi_hi": phi, "budget_beta": beta}
                                     for phi in (0.125, 0.15) for beta in (1.15, 1.05)]
    assert all("reach_kappa_min" not in c for c in rep["H38_candidates"])
    assert rep["tuning_blocked"] is False and rep["separation_failure"] == []
    b = rep["B"]["loss30"]["beta"]["1.15"]
    assert b["would_defer_bytes"] == 60.0 and b["would_defer_fraction_of_sum_S"] == 0.1
    assert "최종 H38 후보" in P.markdown(rep)


def test_pilot_replacements_record_g_as_excluded_and_keep_l_and_b_axes():
    """v1.1: ``pilot_replacements``는 G를 "excluded (v1.1)"로 적고 L 축은 시운전 결과, B 축은 격자 그대로 둔다."""
    data = {c: [_modules(c), _modules(c)] for c in SPEC["tuning"]["conditions"]}
    rep = P.analyze(data, SPEC)
    pr = rep["pilot_replacements"]
    assert P.EXCLUDED_MODULES == {"G": "excluded (v1.1)"}
    assert pr["axes"] == {"loss_phi_hi": [0.125, 0.15], "reach_kappa_min": "excluded (v1.1)", "budget_beta": [1.15, 1.05]}
    assert pr["excluded_modules"] == {"G": "excluded (v1.1)"} == rep["excluded_modules"]
    assert pr["loss_unlatch"] is True and pr["blocking_failure"] == [] and pr["separation_failure"] == []
    assert pr["final_H38_candidates"] == rep["H38_candidates"] and len(pr["final_H38_candidates"]) == 4
    assert pr["replacements"] == {"L": rep["L"]["replacements"]}            # G 교체는 적지 않는다


def test_g_separation_failure_is_recorded_but_does_not_block_tuning():
    """G는 평가 설계에서 빠졌으므로 G의 분리 실패는 기록만 하고 조정을 막지 않는다. 후보는 G 축 없이 네 개다."""
    data = {c: [_modules(c, g_fires=False), _modules(c, g_fires=False)] for c in SPEC["tuning"]["conditions"]}
    rep = P.analyze(data, SPEC)
    assert rep["G"]["separation_failure"] and rep["G"]["axis"] is None
    assert rep["separation_failure"] == ["G"] and rep["tuning_blocked"] is False
    assert len(rep["H38_candidates"]) == 4
    pr = rep["pilot_replacements"]
    assert pr["separation_failure"] == ["G"] and pr["blocking_failure"] == []
    assert pr["axes"]["reach_kappa_min"] == "excluded (v1.1)" and len(pr["final_H38_candidates"]) == 4
    assert "평가 설계에서 뺀 모듈이라 조정을 막지 않음" in P.markdown(rep)


def test_l_separation_failure_still_blocks_tuning():
    """L의 분리 실패는 그대로 조정을 막는다(후보 없음, 동결 값은 null 대신 undefined)."""
    data = {c: [_modules(c, l_fires=False), _modules(c, l_fires=False)] for c in SPEC["tuning"]["conditions"]}
    rep = P.analyze(data, SPEC)
    assert rep["L"]["separation_failure"] and rep["tuning_blocked"] is True
    assert rep["H38_candidates"] is None and "L" in rep["separation_failure"]
    pr = rep["pilot_replacements"]
    assert pr["blocking_failure"] == ["L"] and pr["final_H38_candidates"] == "undefined"
    assert "null" not in json.dumps(pr)
    assert "연구 책임자 결정 전 조정 시작 금지" in P.markdown(rep)


def test_pilot_replacements_hold_no_null():
    """도구 감사 MINOR-3: 정의되지 않은 분위수와 구간 끝은 동결 값에 null 대신 "undefined"로 쓴다."""
    data = {c: [_modules(c), _modules(c)] for c in SPEC["tuning"]["conditions"]}
    for m in data["rate1e4"]:
        m["G"]["hist_kappa"] = [0.0] * 100                 # 가중치 0: κ 분위수와 G 구간 끝이 정의되지 않는다
    rep = P.analyze(data, SPEC)
    flat = json.dumps(rep["pilot_replacements"])
    assert "null" not in flat and "undefined" in flat
    assert P._undefined({"a": None, "b": [1, None], "c": False}) == {"a": "undefined", "b": [1, "undefined"], "c": False}


def test_analyze_rejects_non_shadow_state():
    data = {c: [_modules(c)] for c in SPEC["tuning"]["conditions"]}
    data["loss30"][0]["states"]["B"] = "on"
    with pytest.raises(P.PilotError):
        P.analyze(data, SPEC)


def test_pilot_sample_and_options():
    assert P.shadow_options(SPEC) == {"stall_floor_s": 10.0, "stall_kappa": 2.0, "window": 3, "mod_loss": "shadow",
                                      "mod_reach": "shadow", "mod_budget": "shadow"}
    assert len(SPEC["tuning"]["conditions"]) * P.N_MAPS == SPEC["stage0"]["pilot"]["episodes"] == 14
    got = [c for i in range(7) for c in P.shard_conditions(SPEC["tuning"]["conditions"], f"{i}/7")]
    assert got == SPEC["tuning"]["conditions"]


# ------------------------------------------------------------------------------------------------ 회귀 표본과 비교기
def test_regression_counts():
    s4, s3 = R.load_specs()
    R.check_counts(s4, s3)
    base, new = R.cases("base", s4, s3), R.cases("new", s4, s3)
    assert (len(base), len(new), len(base) + len(new)) == (222, 264, 486)
    maps = {"val_v2": ["a", "b", "c"], "train_v2": ["d", "e", "f"]}
    bk = [R.case_key(c, maps) for c in base]
    nk = [R.case_key(c, maps) for c in new]
    assert len(set(bk)) == 222 and len(set(nk)) == 264
    assert {R.reference_key(k) for k in nk} == set(bk)


def _episode(shadow=False):
    options = {"window": 3}
    keys = ["gate_deferrals", "relay_robot_s"]
    if shadow:
        options.update({k: "shadow" for k in R.MODULE_KEYS})
        keys = keys + ["modules"]
    return {"fingerprint": {"condition": {"options": options}, "d95": 10, "env_rng": {"s": 1}},
            "records": {"extra_summary_keys": sorted(keys),
                        "gate_deferral_keys": ["connection", "queue", "summary"], "extra_values": {}}}


def _record(side, episodes, expected, commit):
    return {"format": R.FORMAT, "episodes": episodes,
            "meta": {"side": side, "commit": commit, "dirty": None, "expected_keys": expected,
                     "selected_keys": list(episodes), "horizon": 1200, "python": "3.11", "numpy": "2",
                     "platform": "linux", "suite_dir": "s", "sources": {"sim2d_gen3/share.py": side}}}


def _compare(new_off, new_shadow, **kw):
    off, shadow = "H37_off|H37@loss30|off|m|seed0", "H37_shadow|H37@loss30|off|m|seed0"
    base = _record("base", {off: _episode()}, [off], "d9c37f2aaaa")
    new = _record("new", {off: new_off, shadow: new_shadow}, [off, shadow], "bbbb")
    return R.compare_records([base], [new], ref_commit="d9c37f2", **kw)


def test_compare_pass():
    out = _compare(_episode(), _episode(shadow=True))
    assert out["state"] == "PASS", out["problems"] + out["incomplete"]
    assert out["bundles"]["H37_shadow"]["compared"] == 1


@pytest.mark.parametrize("mutate", [
    lambda off, sh: off["fingerprint"].update(d95=11),
    lambda off, sh: sh["fingerprint"].update(env_rng={"s": 2}),
    lambda off, sh: off["records"]["extra_summary_keys"].append("modules"),
    lambda off, sh: sh["records"]["extra_summary_keys"].remove("modules"),
    lambda off, sh: sh["records"]["extra_summary_keys"].append("other"),
    lambda off, sh: sh["records"]["gate_deferral_keys"].append("budget"),
    lambda off, sh: off["records"].update(gate_deferral_keys=["connection"]),
    lambda off, sh: sh["fingerprint"]["condition"]["options"].update(mod_loss="on"),
    lambda off, sh: off["fingerprint"]["condition"]["options"].update(mod_loss="shadow"),
])
def test_compare_detects_mismatch(mutate):
    off, shadow = _episode(), _episode(shadow=True)
    mutate(off, shadow)
    out = _compare(off, shadow)
    assert out["state"] == "FAIL-REGRESS" and out["mismatches"]


def test_compare_missing_and_wrong_reference():
    off = "H37_off|H37@loss30|off|m|seed0"
    other = "H37_off|H37@loss30|ab|m|seed0"
    base = _record("base", {off: _episode()}, [off, other], "d9c37f2aaaa")
    new = _record("new", {off: _episode()}, [off, other], "bbbb")
    assert R.compare_records([base], [new], ref_commit="d9c37f2")["state"] == "FAIL-REGRESS"
    assert R.compare_records([base], [new], ref_commit="d9c37f2", allow_partial=True)["state"] == "PARTIAL"
    wrong = copy.deepcopy(base)
    wrong["meta"]["commit"] = "cccc"
    assert R.compare_records([wrong], [new], ref_commit="d9c37f2", allow_partial=True)["state"] == "FAIL-REGRESS"
    assert R.compare_records([], [new], ref_commit="d9c37f2", allow_partial=True)["state"] == "FAIL-REGRESS"
