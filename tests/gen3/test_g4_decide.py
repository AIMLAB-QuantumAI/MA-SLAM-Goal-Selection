"""[Gen.3.8] S4 판정기 ``scripts/gen3/analysis/g4_decide.py``(사전등록 `docs/research/proposal/20261207_gen38_prereg.md` 9절).

실제 평가 결과 없이 합성 판정 행과 합성 원 행만 쓴다. B 축소 인자는 시험 전용이다(CLI에는 없다).
"""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


G4 = _load("t_g4_decide", "scripts/gen3/analysis/g4_decide.py")
G2 = _load("t_g4_g2", "scripts/gen3/analysis/g2_decide.py")
PRE = G4.load_prereg()
CONDS = list(PRE["evaluation"]["conditions"])
SEEDS = list(PRE["evaluation"]["seeds"])
POL = ("R1", "R1+AB")
FAC = ("H38", "H37", "H-L", "H-B")                  # v1.1: 2x2 요인 배치(G는 평가 설계에서 뺐다)
CMP = ("CUR", "TCP", "DDS", "E2E", "RP", "RS")
LIT = ("MB", "MO", "DC", "SH")
ALL = tuple(dict.fromkeys(FAC + CMP + LIT))
IDS = list(PRE["evaluation"]["maps"]["ids"])


def _fam(m):
    return m.split("__")[0].replace("synthetic_", "")


MAPS = sorted((m, _fam(m)) for m in IDS)
SMALL = [mf for f in ("factory", "logistics", "office") for mf in [x for x in MAPS if x[1] == f][:2]]
SRC = "a" * 64
HARNESS = "h" * 64


def _has(arm, mod):
    return PRE["arms"]["factorial"][arm][mod] == "on"


def _d95(a, c, p, mi, s):
    """모든 관문이 통과하는 합성 D95: 모듈마다 모든 조건에서 조금 빠르고, 비교 상대는 H38보다 느리다."""
    if a in FAC:
        v = 200.0
        for mod, gain in (("mod_loss", 10), ("mod_budget", 2)):
            v -= gain if _has(a, mod) else 0
        return int(v) + mi % 3
    return 260 + mi % 3


def _bapp(a, c, p, mi, s):
    return 900 if (a in FAC and _has(a, "mod_budget")) else 1000


def _table(d95=_d95, bapp=_bapp, cens=None, k25=None, exchange=None, arms=ALL, maps=SMALL):
    rows = []
    for a in arms:
        for c in CONDS:
            for p in POL:
                for mi, (m, f) in enumerate(maps):
                    for s in SEEDS:
                        ce = bool(cens(a, c, p, mi, s)) if cens else False
                        b = int(bapp(a, c, p, mi, s))
                        ex = None
                        if a in LIT:
                            ex = list(exchange(a, c, p, mi, s)) if exchange else [9, 10]
                        rows.append({"arm": a, "cond": c, "policy": p, "map_id": m, "family": f, "seed": s,
                                     "d95": 1200 if ce else int(d95(a, c, p, mi, s)), "censored": ce,
                                     "k25": float(k25(a, c, p, mi, s)) if k25 else 0.5, "bapp": b, "bapp25": b // 2,
                                     "batt": 2.0 * b, "exchange": ex})
    return rows


def _decide(table, maps=SMALL, b=300, **kw):
    return G4.decide(table, maps, PRE, b=b, **kw)


def _codes(res):
    return {g: res["gates"][g]["codes"] for g in ("G4", "G3r", "G2r")}


@pytest.fixture(scope="module")
def passing():
    return _decide(_table())


# ------------------------------------------------------------------------------------------------ 칸 수
def test_cell_counts_match_the_spec_json(passing):
    res = passing
    assert _codes(res) == {"G4": [], "G3r": [], "G2r": []}, res["errors"][:5]
    g4 = res["gates"]["G4"]["cells"]
    spec = PRE["g4"]
    want = {"a_gain": len(spec["a_gain"]["cells"]), "b_L": len(spec["b_L"]["cells"]),
            "b_B": len(spec["b_B"]["cells"]), "c_bytes": spec["c_bytes"]["cells"],
            "d_no_regression": spec["d_no_regression"]["cells"], "d_censoring": spec["d_censoring"]["cells"],
            "e_misfire": spec["e_misfire"]["count"]}
    assert {k: len(v) for k, v in g4.items()} == want and sum(want.values()) == spec["cell_count"]["total"] == 69
    assert want == {"a_gain": 1, "b_L": 4, "b_B": 2, "c_bytes": 14, "d_no_regression": 21, "d_censoring": 14,
                    "e_misfire": 13}
    g3 = res["gates"]["G3r"]["cells"]
    assert len(g3["superiority"]) == 12 and len(g3["no_harm"]) == 126 and len(g3["censoring"]) == 84
    assert len(g3["comparator_censoring"]) == 42 and 2 * len(g3["bytes"]) == 14
    assert "ablation" not in g3 and "mode_lock" not in g3
    g2 = res["gates"]["G2r"]["cells"]
    for k in ("superiority", "no_harm", "censoring", "knowledge", "baseline_censoring"):
        assert len(g2[k]) == PRE["g2r"][k]["cells"], k
    assert len(res["gates"]["G2r"]["secondary"]["cells"]) == PRE["g2r"]["secondary"]["cells"]
    assert res["cell_counts"] == {"G4": 69, "G3r": 278, "G2r": 284}


def test_one_index_matrix_for_all_gates(passing):
    idx = G2.bootstrap_indices([f for _m, f in SMALL], b=300, seed=20261201)
    assert passing["resample_sha256"] == hashlib.sha256(idx.tobytes()).hexdigest()


# ------------------------------------------------------------------------------------------------ 요인 효과 산술
def test_factorial_effects_by_hand():
    # 팔마다 상수 D95: 손 계산. L은 (H-L + H38) 대 (H37 + H-B), B는 (H-B + H38) 대 (H37 + H-L)
    v = {"H37": 400, "H-L": 200, "H-B": 500, "H38": 100}
    res = _decide(_table(d95=lambda a, c, p, mi, s: v.get(a, 700),
                         bapp=lambda a, c, p, mi, s: v.get(a, 700) * 10))
    for metric in ("d95r", "bytes"):
        fx = res["factorial"][metric]
        assert set(fx) == {"L", "B", "interaction"} and set(fx["interaction"]) == {"LB"}        # G 항목 없음
        cell = fx["L"]["loss30"]["pooled"]
        assert set(cell) == {"main_effect", "add_one", "leave_one_out"}                          # with_<모듈> 대비는 없다
        assert cell["main_effect"]["point"] == pytest.approx((200 + 100) / (400 + 500))
        assert cell["add_one"]["point"] == pytest.approx(200 / 400)              # H-L 대 H37
        assert cell["leave_one_out"]["point"] == pytest.approx(100 / 500)        # H38 대 H-B
        cell = fx["B"]["loss30"]["pooled"]
        assert cell["main_effect"]["point"] == pytest.approx((500 + 100) / (400 + 200))
        assert cell["add_one"]["point"] == pytest.approx(500 / 400)              # H-B 대 H37
        assert cell["leave_one_out"]["point"] == pytest.approx(100 / 200)        # H38 대 H-L
        assert fx["B"]["rate1e4"]["R1"]["leave_one_out"]["point"] == pytest.approx(100 / 200)
        assert fx["L"]["rate1e4"]["R1+AB"]["leave_one_out"]["point"] == pytest.approx(100 / 500)
        inter = fx["interaction"]["LB"]["loss30"]["pooled"]
        assert inter["point"] == pytest.approx((100 / 500) / (200 / 400))        # R(H38 : H-B) / R(H-L : H37)
        assert inter["ci"][0] == pytest.approx(inter["point"])


def test_main_effect_resums_each_resample():
    """분모 팔만 지도마다 다르면 비의 점추정은 지도 합의 비(비의 평균이 아님)이고 구간이 퍼진다."""
    def d95(a, c, p, mi, s):
        return (100 + 100 * mi) if (a in FAC and not _has(a, "mod_loss")) else 100
    cell = _decide(_table(d95=d95))["factorial"]["d95r"]["L"]["loss30"]["pooled"]["main_effect"]
    # L을 켠 두 팔은 지도마다 100, L을 끈 두 팔(H37, H-B)은 지도마다 100 + 100 mi: 분자 2 x 600, 분모 2 x 2100
    assert cell["point"] == pytest.approx(600 / sum(100 + 100 * mi for mi in range(6)))
    assert cell["ci"][0] < cell["ci"][1]


# ------------------------------------------------------------------------------------------------ G4 FAIL 코드
def _one_fac(**kw):
    return _codes(_decide(_table(**kw)))["G4"]


def test_g4_fail_codes():
    # (a) H38이 30% 손실에서 H37과 같으면 우위 실패(v1.1의 (a)는 이 한 칸뿐이다)
    flat = lambda a, c, p, mi, s: 200 if (c == "loss30" and a in ("H38", "H37")) else _d95(a, c, p, mi, s)
    assert "FAIL-GAIN" in _one_fac(d95=flat)
    # (b-L) 30% 손실에서 H38 안의 L을 끈 팔(H-B)이 더 빠름
    loo = lambda a, c, p, mi, s: 150 if (c == "loss30" and a == "H-B") else _d95(a, c, p, mi, s)
    assert _one_fac(d95=loo) == ["FAIL-MOD-L"]
    # (b-B) 97.5% 분위수 < 1.00: 하나 빼기 비 R(H38 : H-L)이 정확히 1.00이면 실패
    same = lambda a, c, p, mi, s: 900 if (c == "wifi5_office" and a in ("H38", "H-L")) else _bapp(a, c, p, mi, s)
    assert _one_fac(bapp=same) == ["FAIL-MOD-B"]
    # (c) 1.20 초과(1.20은 통과)
    big = lambda a, c, p, mi, s: (1201 if a == "H38" else 1300) if (c == "wifi24_office" and a in ("H38", "H-L")) \
        else _bapp(a, c, p, mi, s)
    assert _one_fac(bapp=big) == ["FAIL-BYTES"]
    edge = lambda a, c, p, mi, s: (1200 if a == "H38" else 1300) if (c == "wifi24_office" and a in ("H38", "H-L")) \
        else _bapp(a, c, p, mi, s)
    assert _one_fac(bapp=edge) == []
    # (d) H37이 rate1e5에서 H38보다 빠름
    reg = lambda a, c, p, mi, s: 170 if (c == "rate1e5" and a == "H37") else _d95(a, c, p, mi, s)
    # H37은 두 주효과의 분모에도 들어가므로 ME_L과 ME_B의 유의 악화(p_worse)가 함께 난다
    assert _one_fac(d95=reg) == ["FAIL-REG", "FAIL-MISFIRE"]
    # (d-cens) H38 검열 6지도 x 5시드 중 2개(0.067 > 0.05)
    cens = lambda a, c, p, mi, s: a == "H38" and c == "rate1e4" and p == "R1" and mi == 0 and s < 7
    assert "FAIL-CENS" in _one_fac(cens=cens)
    # (e) ME_B가 비목표 조건에서 5% 넘게 느림(H38 대 H37은 여전히 빠름)
    mis = lambda a, c, p, mi, s: (_d95(a, c, p, mi, s) + (25 if _has(a, "mod_budget") else 0)
                                  - (20 if a == "H38" else 0)) if (c == "cluttered_degraded" and a in FAC) \
        else _d95(a, c, p, mi, s)
    assert _one_fac(d95=mis) == ["FAIL-MISFIRE"]


def test_a_per_policy_point_rule_fails_alone_while_pooled_p_sup_passes():
    """(a)는 풀링 p_sup과 정책별 점추정이 모두 필요하다. R1+AB에서만 H38이 H37보다 근소하게 느리고 R1에서는 크게 빠르면
    풀링 p_sup은 문턱 안이지만 칸은 정책별 규칙 하나로 떨어진다(같은 칸이 (d)의 R1+AB 칸에서도 점추정 1.00 초과다)."""
    def d95(a, c, p, mi, s):
        if c == "loss30" and a == "H38":
            return 120 if p == "R1" else 204          # R1 0.60 쪽으로 크게, R1+AB 1.02 쪽으로 근소하게
        return _d95(a, c, p, mi, s)
    res = _decide(_table(d95=d95), b=1000)
    a = res["gates"]["G4"]["cells"]["a_gain"]["loss30"]
    assert a["p_sup"] <= G4.ALPHA                                           # 풀링 문턱은 통과
    assert a["per_policy"]["R1"]["point"] <= 1.0 < a["per_policy"]["R1+AB"]["point"]
    assert a["pass"] is False                                              # 정책별 점추정 규칙 하나로 칸이 떨어진다
    assert "FAIL-GAIN" in res["gates"]["G4"]["codes"]
    # 같은 R1+AB 비의 (d) 칸도 함께 떨어지고, R1 칸과 풀링 칸은 영향이 없다
    d = res["gates"]["G4"]["cells"]["d_no_regression"]
    assert d["loss30|R1+AB"]["pass"] is False and d["loss30|R1"]["pass"] is True and d["loss30|pooled"]["pass"] is True


def test_g4_judges_a_g_excluded_spec_without_b_g(passing):
    """v1.1의 G4는 (b-G)와 FAIL-MOD-G, ME_G 오작동 칸이 없다. 사양이 G를 되살리면 통계를 내지 않고 동결 불일치로 막는다."""
    assert G4.spec_problems(PRE) == []
    assert tuple(PRE["arms"]["factorial"]) == FAC and all(a["mod_reach"] == "off" for a in PRE["arms"]["factorial"].values())
    assert "b_G" not in PRE["g4"] and "FAIL-MOD-G" not in PRE["g4"]["fail_codes"] and "FAIL-MOD-G" not in G4.FAIL_ORDER["G4"]
    assert set(PRE["g4"]["e_misfire"]["cells"]) == {"ME_L", "ME_B"} and "G" not in G4.MODULES
    res = passing
    g4 = res["gates"]["G4"]
    assert g4["state"] == "PASS" and set(g4["cells"]) == {"a_gain", "b_L", "b_B", "c_bytes", "d_no_regression",
                                                          "d_censoring", "e_misfire"}
    assert not any("ME_G" in k or "H-G" in k or "H-LG" in k for part in g4["cells"].values() for k in part)
    assert set(res["factorial"]["d95r"]) == {"L", "B", "interaction"}
    # 관문별 필수 팔은 요인 네 팔과 CUR이다(G가 있던 여덟 팔이 아니다)
    assert G4.required_arms(None)["G4"] == FAC + ("CUR",)
    # 사양이 G를 되살리면 세 관문 모두 FAIL-FREEZE이고 통계(셀)를 내지 않는다
    def revive_b_g(p):
        p["g4"]["b_G"] = {"condition": "sub_ghz_lowrate", "cells": []}

    def switch_reach_on(p):
        p["arms"]["factorial"]["H38"]["mod_reach"] = "on"

    def pass_reach_option(p):
        p["arms"]["factorial"]["H-L"]["added_share_options"]["mod_reach"] = "on"

    def add_h_g_arm(p):
        p["arms"]["factorial"]["H-G"] = dict(p["arms"]["factorial"]["H-L"])

    def restore_me_g(p):
        p["g4"]["e_misfire"]["cells"]["ME_G"] = ["rate1e4"]

    def restore_fail_code(p):
        p["g4"]["fail_codes"] = list(p["g4"]["fail_codes"]) + ["FAIL-MOD-G"]
    rows = _table()
    for mutate in (revive_b_g, switch_reach_on, pass_reach_option, add_h_g_arm, restore_me_g, restore_fail_code):
        p = copy.deepcopy(PRE)
        mutate(p)
        assert G4.spec_problems(p), mutate.__name__
        res = G4.decide(rows, SMALL, p, b=100)
        assert _codes(res) == {g: ["FAIL-FREEZE"] for g in ("G4", "G3r", "G2r")}, mutate.__name__
        assert res["gates"]["G4"]["cells"] == {} and any(m.startswith("prereg spec:") for m in res["errors"])


def test_spec_drift_in_arm_modules_or_cell_counts_is_a_freeze_failure(passing):
    """팔별 모듈 집합이 뒤바뀌거나 빠지거나, G4 칸 수가 판정기와 다르면 예외 없이 FAIL-FREEZE다(재감사 MINOR-5)."""
    # 판정기가 실제로 만드는 칸 수 = 사양 구조에서 센 칸 수 = g4.cell_count = 판정기 상수
    made = {part: len(v) for part, v in passing["gates"]["G4"]["cells"].items()}
    names = {"a_gain": "a", "b_L": "b_L", "b_B": "b_B", "c_bytes": "c", "d_no_regression": "d",
             "d_censoring": "d_cens", "e_misfire": "e"}
    counted = G4.g4_cell_counts(PRE)
    assert {names[k]: n for k, n in made.items()} == {k: n for k, n in counted.items() if k != "total"}
    assert counted == G4.G4_CELL_COUNT == PRE["g4"]["cell_count"]
    assert {a: G4.factorial_arms(PRE)[s] for a, s in G4.FACTORIAL_MODULES.items()} == {a: a for a in FAC}

    def swap_l_and_b(p):
        f = p["arms"]["factorial"]
        f["H-L"]["mod_loss"], f["H-L"]["mod_budget"] = "off", "on"
        f["H-B"]["mod_loss"], f["H-B"]["mod_budget"] = "on", "off"

    def h37_with_loss(p):
        p["arms"]["factorial"]["H37"]["mod_loss"] = "on"

    def drop_budget_key(p):
        del p["arms"]["factorial"]["H38"]["mod_budget"]

    def shadow_state(p):
        p["arms"]["factorial"]["H-B"]["mod_budget"] = "shadow"

    def tamper_cell_count(p):
        p["g4"]["cell_count"]["e"] = 12

    def add_misfire_target(p):
        p["g4"]["e_misfire"]["cells"]["ME_L"] = list(p["g4"]["e_misfire"]["cells"]["ME_L"]) + ["loss30"]

    def drop_condition(p):
        p["evaluation"]["conditions"] = list(p["evaluation"]["conditions"])[:-1]
    rows = _table()
    for mutate in (swap_l_and_b, h37_with_loss, drop_budget_key, shadow_state, tamper_cell_count, add_misfire_target,
                   drop_condition):
        p = copy.deepcopy(PRE)
        mutate(p)
        assert G4.spec_problems(p), mutate.__name__
        if mutate is drop_condition:
            continue                                     # 조건이 빠지면 판정 행 대조가 따로 실패하므로 사양 대조만 본다
        res = G4.decide(rows, SMALL, p, b=100)
        assert _codes(res) == {g: ["FAIL-FREEZE"] for g in ("G4", "G3r", "G2r")}, mutate.__name__
        assert res["gates"]["G4"]["cells"] == {}, mutate.__name__


# ------------------------------------------------------------------------------------------------ G3r, G2r FAIL 코드
def test_g3r_uses_the_s3_rules_with_h38():
    slow = lambda a, c, p, mi, s: 150 if (c == "wifi5_office" and a == "RS") else _d95(a, c, p, mi, s)
    res = _decide(_table(d95=slow))
    assert _codes(res) == {"G4": [], "G3r": ["FAIL-NEG"], "G2r": []}
    assert res["gates"]["G3r"]["cells"]["no_harm"]["wifi5_office|RS|pooled"]["pass"] is False


def test_g2r_fail_codes():
    def only(**kw):
        res = _decide(_table(**kw), b=1000)      # Holm 8칸의 첫 문턱 0.025/8에 p 최솟값이 닿아야 한다
        assert res["gates"]["G4"]["codes"] == [] and res["gates"]["G3r"]["codes"] == []
        return res["gates"]["G2r"]
    tie = lambda a, c, p, mi, s: _d95("H38", c, p, mi, s) if (a == "MO" and c == "rate1e4") else _d95(a, c, p, mi, s)
    g = only(d95=tie)
    assert g["codes"] == ["FAIL-PERF"] and g["individual_statements"] == ["MB", "DC", "SH"]
    slow = lambda a, c, p, mi, s: 150 if (a == "SH" and c == "rate1e5") else _d95(a, c, p, mi, s)
    assert only(d95=slow)["codes"] == ["FAIL-NEG"]
    assert only(k25=lambda a, c, p, mi, s: 0.9 if (a == "DC" and c == "loss30") else 0.5)["codes"] == ["FAIL-KNOW"]
    g = only(exchange=lambda a, c, p, mi, s: (49, 100) if a == "MB" else (9, 10))
    assert g["codes"] == ["FAIL-XCHG"] and "MB" not in g["individual_statements"]
    assert not any(k.endswith("|MB") for k in g["secondary"]["rejected"]) and len(g["secondary"]["rejected"]) == 6
    assert only(exchange=lambda a, c, p, mi, s: (0, 0) if a == "SH" else (9, 10))["codes"] == ["FAIL-XCHG"]
    g = only(cens=lambda a, c, p, mi, s: a == "MB" and c == "rate1e5" and mi < 2)           # 10/30 > 0.25
    assert g["codes"] == ["FAIL-BCENS"]
    res = _decide(_table(cens=lambda a, c, p, mi, s: a == "H38" and c == "wifi24_office" and p == "R1" and s == 9))
    assert "FAIL-CENS" in res["gates"]["G2r"]["codes"]


def test_g2r_secondary_does_not_gate():
    slow = lambda a, c, p, mi, s: _d95("H38", c, p, mi, s) if (a == "MB" and c == "loss30") else _d95(a, c, p, mi, s)
    res = _decide(_table(d95=slow), b=1000)
    sec = res["gates"]["G2r"]["secondary"]
    assert len(sec["rejected"]) == 7 and "loss30|MB" not in sec["rejected"]
    assert "FAIL-PERF" not in res["gates"]["G2r"]["codes"]


# ------------------------------------------------------------------------------------------------ 입력 완전성의 관문별 분리
@pytest.mark.parametrize("arm,gates", [("H-L", {"G4"}), ("H-B", {"G4"}), ("H37", {"G4"}), ("CUR", {"G4", "G3r"}),
                                       ("TCP", {"G3r"}), ("MB", {"G2r"}),
                                       ("H38", {"G4", "G3r", "G2r"})])
def test_completeness_is_per_gate(arm, gates):
    table = _table()
    drop = next(k for k, r in enumerate(table) if r["arm"] == arm)
    res = _decide(table[:drop] + table[drop + 1:], b=100)
    assert {g for g, c in _codes(res).items() if c} == gates
    assert all(_codes(res)[g] == ["FAIL-DATA"] for g in gates)
    res = _decide(table + [dict(table[drop])], b=100)
    assert all(_codes(res)[g] == (["FAIL-KEYS"] if g in gates else []) for g in ("G4", "G3r", "G2r"))


def test_infeasible_literature_counts_only_in_g2r():
    sel = {"status": "SELECTED", "literature": {a: {"status": "SELECTED"} for a in LIT}}
    sel["literature"]["MO"] = {"status": "INFEASIBLE", "g2r": "FAIL-INFEAS"}
    res = _decide(_table(arms=[a for a in ALL if a != "MO"]), selected=sel)
    assert _codes(res) == {"G4": [], "G3r": [], "G2r": ["FAIL-INFEAS"]}
    assert len(res["gates"]["G2r"]["cells"]["no_harm"]) == 63          # 남은 기준선은 기술 값으로 보고


def test_infeasible_baseline_stays_in_the_secondary_holm_family_at_p_one(monkeypatch):
    """보조 가설의 Holm 가족은 항상 8칸이다. 조정에서 실행 불가가 된 기준선의 두 칸은 p = 1.0으로 가족에 남고 기각되지 않으며,
    그 칸이 가족 크기를 줄여 나머지 칸의 문턱(0.025 / 8)을 느슨하게 만들지 않는다."""
    calls = []
    real = G4.g2().holm

    def spy(p, order):
        calls.append((dict(p), list(order)))
        return real(p, order)
    monkeypatch.setattr(G4.g2(), "holm", spy)
    sel = {"status": "SELECTED", "literature": {a: {"status": "SELECTED"} for a in LIT}}
    sel["literature"]["MO"] = {"status": "INFEASIBLE", "g2r": "FAIL-INFEAS"}
    res = _decide(_table(arms=[a for a in ALL if a != "MO"]), selected=sel, b=1000)
    g2r = res["gates"]["G2r"]
    sec = g2r["secondary"]
    assert len(sec["cells"]) == PRE["g2r"]["secondary"]["cells"] == 8
    mo = {k: v for k, v in sec["cells"].items() if k.endswith("|MO")}
    assert len(mo) == 2 and all(v["p_sup"] == 1.0 and v["point"] is None for v in mo.values())
    assert not any(k.endswith("|MO") for k in sec["rejected"]) and len(sec["rejected"]) == 6
    family = [c for c in calls if len(c[1]) == 8]
    assert len(family) == 1 and family[0][0] == {k: v["p_sup"] for k, v in sec["cells"].items()}
    assert [c for c in calls if len(c[1]) == 4][0][0]["MO"] == 1.0          # 개별 문장 가족도 MO를 p = 1.0으로 둔다
    assert g2r["codes"] == ["FAIL-INFEAS"] and g2r["individual_statements"] == []


# ------------------------------------------------------------------------------------------------ 보고
def test_report_key_contract(passing, tmp_path):
    from sim2d_gen3.nbtools import studies
    rep = G4.build_report(passing)
    label = "개발 세트(val_v2) 새 시드 비교"
    assert [ln.split(":")[0] for ln in rep["first_lines"]] == ["G4", "G3r", "G2r"]
    assert rep["first_lines"][0].startswith("G4: PASS ()") and all(label in ln for ln in rep["first_lines"])
    assert set(rep["module_summary"]) == {"L", "B"}
    for m in rep["module_summary"].values():
        assert set(m) == {"d95r", "bytes", "misfire"} and all(isinstance(v, str) and label in v for v in m.values())
    assert [r["첫 줄"] for r in studies.s4_first_line_rows(rep)][0].startswith("`G4: PASS ()")
    rows = studies.s4_module_contribution_rows(studies.load_s4_prereg(ROOT), rep)
    assert all("보고에 없음" not in (r["D95r 기여"] + r["바이트 기여"] + r["오작동 검사"]) for r in rows)
    G4.write_report(rep, tmp_path / "analysis" / "g4_report.json")
    assert json.loads((tmp_path / "analysis" / "g4_report.json").read_text(encoding="utf-8"))["first_lines"]
    md = (tmp_path / "analysis" / "g4_report.md").read_text(encoding="utf-8")
    assert md.splitlines()[0].startswith("G4: ") and label in md and "ME_L" in md
    bad = G4.build_report(_decide(_table()[1:], b=100))
    assert bad["first_lines"][0].startswith("G4: FAIL (FAIL-DATA)") and set(bad["module_summary"]) == {"L", "B"}


def test_module_records_are_summed():
    mods = {"L": {"changed_p_robot_s": 1.5, "latch_count": 2, "hist_fD": [1.0, 0.0]},
            "G": {"hist_kappa": [0.0, 2.0]}, "B": {"deferred_map": 3, "trimmed_sends": 1},
            "reason_robot_s": {"loss": 4.0}}
    acc = {}
    G4.add_modules(acc, mods)
    G4.add_modules(acc, mods)
    assert acc["L"] == {"changed_p_robot_s": 3.0, "latch_count": 4, "hist_fD": [2.0, 0.0]}
    assert acc["B"]["trimmed_sends"] == 2 and acc["reason_robot_s"]["loss"] == 8.0 and acc["G"]["hist_kappa"] == [0.0, 4.0]


# ------------------------------------------------------------------------------------------------ 원 행 경로: 동결과 열람
H10 = dict(PRE["arms"]["proposal_common"]["share_options"])


def _custom():
    """팔 x 조건의 평가 조건(합성). 제안 계열의 모듈 옵션은 구현 중인 ``share.py``에 기대지 않도록 H10만 쓴다."""
    custom, condition_arm = {}, {}
    for arm in ALL:
        for c in CONDS:
            cd = {"profile": PRE["conditions"][c]["profile"], "protocol": "e2e_message_arq", "encoding": "compact"}
            if arm in FAC:
                cd.update(protocol="tcp_like", share="hybrid_rah", share_options=dict(H10),
                          protocol_params={"tcp_initial_rto_s": 1.0})
            elif arm in CMP:
                spec = PRE["arms"]["transport_comparators"][arm]
                cd["protocol"] = spec["protocol"]
                if spec["share"] != "all_pairs":
                    cd["share"] = spec["share"]
                if spec["protocol_params"]:
                    cd["protocol_params"] = dict(spec["protocol_params"])
            else:
                cd["share"] = PRE["arms"]["literature_baselines"][arm]["share"]
            name = f"s4e_{arm}_{PRE['condition_short'][c]}"
            custom[name], condition_arm[name] = cd, [arm, c]
    return custom, condition_arm


def _phase2():
    from sim2d_gen3.share_baselines.arm import protocol_for
    from sim2d_gen3.transport import protocol_asdict
    T = G4.s3tune()
    pre = copy.deepcopy(PRE)
    custom, condition_arm = _custom()
    shards, by_condition = [], {}
    for cname, cd in custom.items():
        arm = condition_arm[cname][0]
        units = {f"{m}__{cname}__s{s}": {"condition": cname, "model": m, "seed": s} for m in POL for s in SEEDS}
        shards.append({"shard": cname, "arm": arm, "priority": 1, "conditions": [cname], "plan_id": "p_" + cname,
                       "plan_sha256": "0" * 64, "units": units})
        pc = json.loads(json.dumps(protocol_asdict(protocol_for(cd["protocol"], cd["profile"], "compact", "etx",
                                                                cd.get("protocol_params")))))
        by_condition[cname] = {"profile": cd["profile"], "protocol": cd["protocol"], "share": cd.get("share", "all_pairs"),
                               "share_options": cd.get("share_options"), "protocol_params": cd.get("protocol_params"),
                               "protocol_config": pc, "arm_id": T.expected_arm_id(cd, SRC),
                               "conditions": {"protocol_config_sha256": "pc_" + cname}}
    expect = {"harness_sha256": HARNESS, "env": {"lidar_radius": 15},
              "conditions_common": {"schema": "gen2_conditions_v1"}, "by_condition": by_condition,
              "by_model": {"R1": {"policy": "r1_local_window", "rules": "off", "conditions": {"g": False}},
                           "R1+AB": {"policy": "r1_local_window", "rules": "ab", "conditions": {"g": True}}}}
    pre["phase2_freeze"] = {
        "pilot_replacements": {"loss_unlatch": True, "final_candidates": PRE["tuning"]["H38"]["candidates"]},
        "selected": {"status": "SELECTED", "literature": {a: {"status": "SELECTED"} for a in LIT}},
        "plans": {"eval": {"split": "val_v2", "maps": IDS, "map_families": dict(MAPS), "custom_conditions": custom,
                           "condition_arm": condition_arm, "shards": shards}},
        "expect": {"eval": expect}, "harness_sha256": HARNESS, "source_sha256": "s" * 64, "arm_source_sha256": SRC}
    pre["phase"] = 2
    return pre


def _row(pre, cname, model, map_id, seed, arm, d95, bapp):
    from sim2d_gen3.link_profiles import get_profile, profile_hash
    from sim2d_gen3.share_baselines.arm import arm_identity, protocol_record_of_config
    ex = pre["phase2_freeze"]["expect"]["eval"]
    bc = ex["by_condition"][cname]
    want = G4.g3().expected_unit(ex, cname, model)
    ph = profile_hash(get_profile(bc["profile"]))
    row = {"split": "val_v2", "role": {"split": "val_v2"}, "map_id": map_id,
           "map_sha256": PRE["evaluation"]["maps"]["sha256"][map_id], "seed": seed, "policy": want["policy"],
           "rules": want["rules"], "link_profile": bc["profile"], "protocol": bc["protocol"],
           "information_structure": "I0", "horizon": 1200, "num_agents": 16, "d95": d95, "censored": False,
           "coverage_trace": [0.5] * (d95 - 1) + [0.96], "conditions": dict(want["conditions"]), "env": dict(want["env"]),
           "link_record": {"profile_hash": ph},
           "gen2": {"protocol_config": bc["protocol_config"],
                    "transport": {"app_bytes_generated": bapp, "bytes_attempted": 2 * bapp},
                    "checkpoints": {"25": {"decision": 25, "carried": False, "min_robot_knowledge": 0.5,
                                           "app_bytes_generated": bapp // 2, "control_app_bytes": 0}}}}
    share = {"policy": bc["share"], "min_robot_knowledge": 0.6}
    if bc["share"] != "all_pairs":
        opts = dict(bc["share_options"] or {})
        ident = arm_identity(share=bc["share"], share_options=opts,
                             protocol_record=protocol_record_of_config(bc["protocol_config"]), profile=bc["profile"],
                             profile_hash=ph, info="I0", source=SRC)
        row.update(arm_id=ident["arm_id"], arm_identity=ident["identity"], share_policy=bc["share"], share_options=opts)
        rec = G4.s3tune().recorded_options(bc["share"], opts)
        if rec:
            share["options"] = rec
    if arm in LIT:
        share["exchange_completion"] = [9, 10]
    if arm == "H38":
        share["modules"] = {"B": {"deferred_map": 1}}
    row["gen2"]["share"] = share
    if bc["protocol_params"]:
        row["protocol_params"] = dict(bc["protocol_params"])
    return row


@pytest.fixture(scope="module")
def synth():
    pre = _phase2()
    plan = pre["phase2_freeze"]["plans"]["eval"]
    records = []
    for sh in plan["shards"]:
        for uid, u in sh["units"].items():
            arm, cond = plan["condition_arm"][u["condition"]]
            rows = [_row(pre, u["condition"], u["model"], m, u["seed"], arm,
                         _d95(arm, cond, u["model"], mi, u["seed"]), _bapp(arm, cond, u["model"], mi, u["seed"]))
                    for mi, (m, _f) in enumerate(MAPS)]
            records.append({"shard": sh["shard"], "unit_id": uid, "unit": dict(u, unit_id=uid), "rows": rows,
                            "plan_id": sh["plan_id"], "plan_ok": True,
                            "meta": {"plan_id": sh["plan_id"], "harness_sha256": HARNESS, "maps": IDS}})
    return pre, records


def _judge(pre, records, **kw):
    return G4.judge_records(records, pre, b=100, **kw)


def _swap(records, shard, mutate):
    """한 단위의 첫 행만 깊은 복사해 고친다."""
    k = next(i for i, r in enumerate(records) if r["shard"] == shard)
    rec = dict(records[k], rows=list(records[k]["rows"]), meta=dict(records[k]["meta"]))
    rec["rows"][0] = copy.deepcopy(rec["rows"][0])
    mutate(rec)
    return records[:k] + [rec] + records[k + 1:]


def test_raw_rows_pass_and_freeze(synth):
    pre, records = synth
    res = _judge(pre, records)
    assert _codes(res) == {"G4": [], "G3r": [], "G2r": []}, res["errors"][:5]
    assert res["modules"]["H38"]["loss30"]["episodes"] == 300 and res["modules"]["H38"]["loss30"]["B"]["deferred_map"] == 300
    all_freeze = {g: ["FAIL-FREEZE"] for g in ("G4", "G3r", "G2r")}
    assert _codes(_judge(pre, _swap(records, "s4e_MB_r4", lambda r: r["rows"][0].__setitem__("split", "test_id")))) \
        == all_freeze
    assert _codes(_judge(pre, _swap(records, "s4e_CUR_r4", lambda r: r["meta"].__setitem__("plan_id", "x")))) == all_freeze
    assert _codes(_judge(pre, _swap(records, "s4e_H38_r4", lambda r: r["rows"][0].__setitem__("arm_id", "x")))) \
        == all_freeze
    assert _codes(_judge(pre, records, source_problems=["source differs"])) == all_freeze
    assert _codes(_judge(pre, records, out_root="/x/s4_eval_test_family")) == all_freeze
    for mutate in (lambda p: p.__setitem__("phase", 1),
                   lambda p: p["phase2_freeze"].__setitem__("pilot_replacements", None),
                   lambda p: p["designation"]["rate1e4"].__setitem__("rho_lo", 2.0)):
        p = copy.deepcopy(pre)
        mutate(p)
        assert _codes(_judge(p, records)) == all_freeze


def test_raw_rows_value_and_keys_per_gate(synth):
    pre, records = synth
    bad = _swap(records, "s4e_MB_r4", lambda r: r["rows"][0]["gen2"]["share"].pop("exchange_completion"))
    assert _codes(_judge(pre, bad)) == {"G4": [], "G3r": [], "G2r": ["FAIL-VALUE"]}
    bad = _swap(records, "s4e_TCP_r5", lambda r: r["rows"][0].__setitem__("censored", "no"))
    assert _codes(_judge(pre, bad)) == {"G4": [], "G3r": ["FAIL-VALUE"], "G2r": []}
    bad = _swap(records, "s4e_H-L_r5", lambda r: r["rows"].append(r["rows"][0]))
    assert _codes(_judge(pre, bad)) == {"G4": ["FAIL-KEYS"], "G3r": [], "G2r": []}


@pytest.mark.parametrize("status", ["FAIL-INFEAS", "FAIL-FUTILE", "FAIL-REGRESS"])
def test_pre_evaluation_stop(synth, status):
    pre, _records = synth
    p = copy.deepcopy(pre)
    p["phase2_freeze"]["selected"]["status"] = status
    p["g2r"]["futile_route"]["enabled"] = False          # v1.3 경로를 끈 사양(경로가 켜진 FAIL-FUTILE은 아래 시험)
    frozen_plan = p["phase2_freeze"]["plans"].pop("eval")  # 중단 상태에서는 평가 계획을 동결하지 않는다
    res = _judge(p, [])
    assert res["gates"]["G4"]["codes"] == [status] and res["gates"]["G3r"]["state"] == "FAIL"
    assert all(res["gates"][g]["codes"] == [status] for g in ("G3r", "G2r")) and res["route"] is None
    p["phase2_freeze"]["plans"]["eval"] = frozen_plan      # 감사 v1.3 MINOR-1: 동결된 평가 계획이 있는데 경로가 없음
    res = _judge(p, [])
    assert all(res["gates"][g]["codes"] == ["FAIL-FREEZE", status] for g in ("G4", "G3r", "G2r"))
    assert any("gives no evaluation route" in e for e in res["errors"])


# ------------------------------------------------------------------------------------------------ v1.3: 9.7절 경로
ROUTE_ARMS = ("H37",) + LIT
FUTILE_SEL = {"status": "FAIL-FUTILE", "literature": {a: {"status": "SELECTED"} for a in LIT}}


def test_futile_route_judges_g2r_with_h37_only():
    res = _decide(_table(arms=ROUTE_ARMS), selected=FUTILE_SEL, route="g2r_h37", b=1000)
    assert _codes(res) == {"G4": ["FAIL-FUTILE"], "G3r": ["FAIL-FUTILE"], "G2r": []}, res["errors"][:5]
    g2r = res["gates"]["G2r"]
    assert g2r["proposed_arm"] == "H37" and res["route"] == "g2r_h37"
    assert res["cell_counts"] == {"G4": 0, "G3r": 0, "G2r": _decide(_table())["cell_counts"]["G2r"]}
    assert all("c_H37" in v and "c_H38" not in v for v in g2r["cells"]["censoring"].values())
    # 비는 H37 대 기준선(합성 D95: H37 200 + m%3, 기준선 260 + m%3, 지도 6장의 합의 비)
    assert g2r["cells"]["superiority"]["MB"]["point"] == pytest.approx(1206 / 1566)
    assert len(g2r["secondary"]["cells"]) == 8 and len(g2r["individual_statements"]) == 4
    lines = G4.build_report(res)["first_lines"]
    assert lines[0].startswith("G4: FAIL (FAIL-FUTILE) [평가 안 함, 9.7절;") and lines[1].startswith("G3r: FAIL (FAIL-FUTILE)")
    assert lines[2].startswith("G2r: PASS () [제안 팔 H37, 9.7절 경로(v1.3);") and all(G4.LABEL in ln for ln in lines)
    assert not res["factorial"] and set(res["arms"]) == set(ROUTE_ARMS)


def test_futile_route_completeness_and_infeasible_baselines():
    table = _table(arms=ROUTE_ARMS)
    drop = next(k for k, r in enumerate(table) if r["arm"] == "H37")
    res = _decide(table[:drop] + table[drop + 1:], selected=FUTILE_SEL, route="g2r_h37", b=100)
    assert _codes(res) == {"G4": ["FAIL-FUTILE"], "G3r": ["FAIL-FUTILE"], "G2r": ["FAIL-DATA"]}
    sel = copy.deepcopy(FUTILE_SEL)
    sel["literature"]["DC"] = {"status": "INFEASIBLE", "g2r": "FAIL-INFEAS"}
    res = _decide(_table(arms=("H37", "MB", "MO", "SH")), selected=sel, route="g2r_h37", b=100)
    assert _codes(res) == {"G4": ["FAIL-FUTILE"], "G3r": ["FAIL-FUTILE"], "G2r": ["FAIL-INFEAS"]}
    assert len(res["gates"]["G2r"]["cells"]["no_harm"]) == 63 and res["gates"]["G2r"]["individual_statements"] == []
    slow = lambda a, c, p, mi, s: 270 if (a == "H37" and c == "rate1e5") else _d95(a, c, p, mi, s)
    assert _codes(_decide(_table(d95=slow, arms=ROUTE_ARMS), selected=FUTILE_SEL, route="g2r_h37", b=100))["G2r"] \
        == ["FAIL-NEG"]


def _route_phase2(pre, arms=ROUTE_ARMS):
    """경로 평가 동결의 합성 사양: 상태 FAIL-FUTILE, 동결 계획은 경로 팔(H37과 실행 가능한 기존 방법)만."""
    p = copy.deepcopy(pre)
    p["phase2_freeze"]["selected"]["status"] = "FAIL-FUTILE"
    plan = p["phase2_freeze"]["plans"]["eval"]
    keep = {c for c, (a, _cond) in plan["condition_arm"].items() if a in arms}
    plan["condition_arm"] = {c: v for c, v in plan["condition_arm"].items() if c in keep}
    plan["custom_conditions"] = {c: v for c, v in plan["custom_conditions"].items() if c in keep}
    plan["shards"] = [sh for sh in plan["shards"] if sh["shard"] in keep]
    by = p["phase2_freeze"]["expect"]["eval"]["by_condition"]
    p["phase2_freeze"]["expect"]["eval"]["by_condition"] = {c: v for c, v in by.items() if c in keep}
    return p


def test_futile_route_from_raw_rows(synth, tmp_path, monkeypatch):
    pre, records = synth
    p = _route_phase2(pre)
    plan = p["phase2_freeze"]["plans"]["eval"]
    mine = [r for r in records if r["unit"]["condition"] in plan["condition_arm"]]
    res = _judge(p, mine)
    assert _codes(res) == {"G4": ["FAIL-FUTILE"], "G3r": ["FAIL-FUTILE"], "G2r": []}, res["errors"][:5]
    assert res["route"] == "g2r_h37" and res["gates"]["G2r"]["proposed_arm"] == "H37"
    both = {"G4": ["FAIL-FREEZE", "FAIL-FUTILE"], "G3r": ["FAIL-FREEZE", "FAIL-FUTILE"], "G2r": ["FAIL-FREEZE"]}
    assert _codes(_judge(p, mine, source_problems=["source differs"])) == both
    out = tmp_path / "s4_eval_route"
    out.mkdir()
    path = tmp_path / "prereg.json"
    path.write_text(json.dumps(p, ensure_ascii=False), encoding="utf-8")

    def forbidden(*_a, **_k):
        raise AssertionError("rows were read")
    monkeypatch.setattr(G4.g3(), "read_records", forbidden)        # 감사 v1.3 MINOR-5: 종료 전에는 읽기 함수를 부르지 않는다
    monkeypatch.setattr(G4.g3().s3queue(), "source_problems", lambda prereg: [])
    with pytest.raises(RuntimeError, match="has not ended"):
        G4.judge(out, path, b=100)
    sealed = tmp_path / "s4_eval_test_id"                           # 봉인 이름의 출력 경로: 행을 읽지 않고 FAIL-FREEZE
    sealed.mkdir()
    sealed_codes = _codes(G4.judge(sealed, path, b=100))               # 행이 없으므로 G2r에는 FAIL-DATA도 붙는다
    assert sealed_codes["G4"] == both["G4"] and sealed_codes["G2r"][0] == "FAIL-FREEZE"
    monkeypatch.setattr(G4.g3(), "read_records", lambda o, q: (mine, []))
    (out / "queue_state.json").write_text(json.dumps({"ended": True}), encoding="utf-8")
    assert _codes(G4.judge(out, path, b=100))["G2r"] == []


@pytest.mark.parametrize("field, value", [("proposed_arm", "H38"), ("when", "FAIL-INFEAS"), ("route", "full")])
def test_futile_route_spec_mismatch_after_freeze_is_a_freeze_failure(synth, field, value):
    """감사 v1.3 MINOR-1: 평가 동결 뒤 경로 사양이 도구 상수와 어긋나거나 경로가 꺼지면 FAIL-FREEZE를 더한다."""
    pre, records = synth
    p = _route_phase2(pre)
    mine = [r for r in records if r["unit"]["condition"] in p["phase2_freeze"]["plans"]["eval"]["condition_arm"]]
    p["g2r"]["futile_route"][field] = value
    res = _judge(p, mine)
    assert all(c == ["FAIL-FREEZE", "FAIL-FUTILE"] for c in _codes(res).values()) and res["route"] is None
    assert any(field in e for e in res["errors"])
    p["g2r"]["futile_route"][field] = pre["g2r"]["futile_route"][field]
    p["g2r"]["futile_route"]["enabled"] = False
    res = _judge(p, mine)
    assert all(c == ["FAIL-FREEZE", "FAIL-FUTILE"] for c in _codes(res).values())
    assert any("gives no evaluation route" in e for e in res["errors"])


def test_futile_route_plan_arms_must_match_the_route(synth):
    """감사 v1.3 MINOR-1: 전체 계획(14팔)이나 팔이 빠진 계획으로 경로를 판정하면 FAIL-FREEZE다."""
    pre, records = synth
    p = copy.deepcopy(pre)
    p["phase2_freeze"]["selected"]["status"] = "FAIL-FUTILE"           # 동결 계획은 전체 경로의 팔 그대로
    mine = [r for r in records if p["phase2_freeze"]["plans"]["eval"]["condition_arm"][r["unit"]["condition"]][0]
            in ROUTE_ARMS]
    res = _judge(p, mine)
    assert "FAIL-FREEZE" in res["gates"]["G2r"]["codes"] and any("route arms" in e for e in res["errors"])
    q = _route_phase2(pre, arms=("H37", "MB", "MO", "DC"))            # SH가 실행 가능인데 계획에 없음
    res = _judge(q, [r for r in mine if r["unit"]["condition"] in q["phase2_freeze"]["plans"]["eval"]["condition_arm"]])
    assert "FAIL-FREEZE" in res["gates"]["G2r"]["codes"]


@pytest.mark.parametrize("sel", [{}, {"status": "INVALID", "literature": {a: {"status": "SELECTED"} for a in LIT}}])
def test_status_without_an_evaluation_route_is_a_freeze_failure(synth, sel):
    """감사 v1.3 NOTE-2와 MINOR-5: 선택 상태가 없거나 INVALID면 평가 경로가 없어 세 관문 모두 FAIL-FREEZE다."""
    pre, records = synth
    p = copy.deepcopy(pre)
    p["phase2_freeze"]["selected"] = sel
    res = _judge(p, records)
    assert all(c == ["FAIL-FREEZE"] for c in _codes(res).values())
    assert any("has no evaluation route" in e for e in res["errors"])


def test_futile_route_report_names_the_proposed_arm_and_scope():
    """감사 v1.3 MINOR-3: 경로 보고는 첫 세 줄 다음에 범위 문장을 두고 G2r 절 제목에 H37을 적는다."""
    res = _decide(_table(arms=ROUTE_ARMS), selected=FUTILE_SEL, route="g2r_h37", b=100)
    rep = G4.build_report(res)
    assert rep["statement_scope"] == G4.ROUTE_SCOPE and "Gen.3.8 모듈에 대한 주장 없음" in rep["statement_scope"]
    md = G4.report_markdown(rep).splitlines()
    assert md[:3] == rep["first_lines"] and md[3] == G4.ROUTE_SCOPE
    heads = [ln for ln in md if ln.startswith("## G2r")]
    assert heads and all(ln.startswith("## G2r H37 대 기존 방법 ") for ln in heads if "칸 (" in ln and "Holm" not in ln
                         and "문장" not in ln)
    full = G4.build_report(_decide(_table(), b=100))
    assert full["statement_scope"] == G4.LABEL and G4.ROUTE_SCOPE not in G4.report_markdown(full)


def test_futile_route_g2r_cells_equal_the_h38_judgment_with_h37_in_its_place():
    """감사 v1.3 MINOR-5: 경로의 G2r 칸 전체가 같은 값을 H38 자리에 둔 전체 경로 G2r과 같다."""
    def swap(a, c, p, mi, s):                                       # 전체 경로에서 H38이 경로의 H37 값을 갖게 한다
        return _d95("H37" if a == "H38" else a, c, p, mi, s)

    def swap_b(a, c, p, mi, s):
        return _bapp("H37" if a == "H38" else a, c, p, mi, s)
    route = _decide(_table(arms=ROUTE_ARMS), selected=FUTILE_SEL, route="g2r_h37", b=200)["gates"]["G2r"]
    full = _decide(_table(d95=swap, bapp=swap_b), b=200)["gates"]["G2r"]
    rename = lambda cells: json.loads(json.dumps(cells).replace("c_H38", "c_H37"))
    assert rename(full["cells"]) == route["cells"]
    assert full["codes"] == route["codes"] and full["individual_statements"] == route["individual_statements"]
    assert full["secondary"] == route["secondary"]


def test_judge_refuses_until_the_queue_ended(synth, tmp_path, monkeypatch):
    pre, _records = synth
    out = tmp_path / "s4_eval_x"
    out.mkdir()
    path = tmp_path / "prereg.json"
    path.write_text(json.dumps(pre, ensure_ascii=False), encoding="utf-8")

    def forbidden(*_a, **_k):
        raise AssertionError("rows were read")
    monkeypatch.setattr(G4.g3(), "read_records", forbidden)
    with pytest.raises(RuntimeError, match="has not ended"):
        G4.judge(out, path)
    (out / "queue_state.json").write_text(json.dumps({"ended": False}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="has not ended"):
        G4.judge(out, path)
    assert G4.main(["judge", "--out-root", str(out), "--prereg", str(path)]) == 3
    assert not (out / "analysis").exists()


def test_judge_writes_report_from_disk(synth, tmp_path, monkeypatch):
    pre, records = synth
    out = tmp_path / "s4_eval_x"
    out.mkdir()
    (out / "queue_state.json").write_text(json.dumps({"ended": True}), encoding="utf-8")
    path = tmp_path / "prereg.json"
    path.write_text(json.dumps(pre, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setattr(G4.g3(), "read_records", lambda o, p: (records, []))
    monkeypatch.setattr(G4.g3().s3queue(), "source_problems", lambda prereg: [])
    res = G4.judge(out, path, b=100)
    assert res["gates"]["G4"]["state"] == "PASS"
    G4.write_report(G4.build_report(res), out / "analysis" / "g4_report.json")
    assert (out / "analysis" / "g4_report.md").is_file()
