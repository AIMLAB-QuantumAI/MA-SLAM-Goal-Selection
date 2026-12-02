"""[Gen.3.7] G2 사전 판정 도구 재현 시험(명세 12.9절, 감사 A-I1 B4·B5). 합성 값과 합성 원 행만 쓰며 실제 평가 결과를 읽지
않는다. 지도는 지도 스위트의 실제 val_v2 30장(해시·계열), 팔 식별자는 공통 팔 모듈로 계산한다."""
import copy
import importlib.util
import inspect
import json
import math
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("g2_decide", ROOT / "scripts" / "gen3" / "analysis" / "g2_decide.py")
g2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g2)
_tspec = importlib.util.spec_from_file_location("tune_select_g2", ROOT / "scripts" / "gen3" / "tune_select.py")
ts = importlib.util.module_from_spec(_tspec)
_tspec.loader.exec_module(ts)

EXPECTED = Path(__file__).resolve().parent / "fixtures" / "g2_synthetic_expected.json"
PROFILES = g2.PROFILES
BASELINES = g2.BASELINES
CURRENT = g2.CURRENT
ARMS = g2.ROLES
FAMILIES = ("factory", "logistics", "office")
MAP_RECORDS, _CAT = g2.val_maps()
MAPS = tuple(m["map_id"] for m in MAP_RECORDS)
FAMILY_OF = {m["map_id"]: m["family"] for m in MAP_RECORDS}
MAP_PAIRS = [(m, FAMILY_OF[m]) for m in MAPS]
SEEDS = g2.SEEDS
SOURCE = "a" * 64                                        # 계획과 행에 같이 쓰는 합성 소스 해시


def _table():
    """P가 모든 상대보다 빠르고(D95 약 0.8배) 지식이 많은 완전 배열: 6팔 x 4프로필 x 2정책 x 30지도 x 5시드."""
    rows = []
    for ai, arm in enumerate(ARMS):
        for fi, prof in enumerate(PROFILES):
            for pol in g2.POLICIES:
                for mi, m in enumerate(MAPS):
                    for s in SEEDS:
                        if arm == "P":
                            d95 = 200 + (mi * 7 + s * 3 + fi) % 23
                            k25 = 0.60 + ((mi + s) % 5) * 0.01
                        else:
                            d95 = 250 + (mi * 5 + s * 11 + ai * 3 + fi) % 31
                            k25 = 0.50 + ((mi + s + ai) % 5) * 0.01
                        rows.append({"arm": arm, "profile": prof, "policy": pol, "map_id": m, "family": FAMILY_OF[m],
                                     "seed": s, "d95": d95, "censored": False, "k25": k25,
                                     "exchange": [7, 10] if arm in BASELINES else None})
    return rows


TABLE = _table()


def _where(rows, **kw):
    return [r for r in rows if all(r[k] == v for k, v in kw.items())]


def _decide(rows=None, **kw):
    return g2.decide_table(TABLE if rows is None else rows, MAP_PAIRS, **kw)


@pytest.fixture(scope="module")
def full():
    return _decide()


def _frozen_view(out):
    keep = [f"perf|{b}" for b in BASELINES] + ["rate1e4|all_pairs|pooled", "loss30|shi_ogm_sync|R1",
                                                "wifi5_office|mocha_pull|R1+AB"]
    return {"resample_sha256": out["resample_sha256"], "cells": {k: out["cells"][k] for k in keep}}


# ------------------------------------------------------------------------------------------------ 통계 판정(판정 행)
def test_g2_full_matrix_pass(full):
    assert full["state"] == "PASS" and full["codes"] == [] and full["errors"] == []
    assert full["individual_statements"] == ["marble_diff", "mocha_pull", "delta_crdt", "shi_ogm_sync"]
    assert len([k for k in full["cells"] if k.count("|") == 2 and not k.startswith(("perf|", "xchg|"))]) == 60
    want = json.loads(EXPECTED.read_text(encoding="utf-8"))
    got = _frozen_view(full)
    assert got["resample_sha256"] == want["resample_sha256"] and len(got["resample_sha256"]) == 64
    for k, cell in want["cells"].items():
        for f, v in cell.items():
            assert got["cells"][k][f] == pytest.approx(v, rel=1e-12, abs=1e-15), (k, f)
    for k in ("rate1e4|all_pairs|pooled", "loss30|delta_crdt|R1"):       # B5: three values per cell
        cell = full["cells"][k]
        assert {"p_ni", "p_worse", "d95_point", "no_worse"} <= set(cell) and cell["no_worse"] is True
    assert full["cells"]["xchg|marble_diff|R1"] == {"num": 1050, "den": 1500}     # M5: numerator and denominator kept
    assert full["cells"]["bcens|loss30|shi_ogm_sync|R1+AB"]["episodes"] == 150


def _inject(code):
    rows = copy.deepcopy(TABLE)
    kw = {}
    if code == "FAIL-DATA":
        rows.pop(1234)
    elif code == "FAIL-KEYS":
        rows.append(dict(rows[17]))
    elif code == "FAIL-VALUE":
        rows[42]["d95"] = float("nan")
    elif code == "FAIL-PSEL":
        kw["p_infeasible"] = True
    elif code == "FAIL-INFEAS":
        kw["infeasible"] = ["mocha_pull"]
    elif code == "FAIL-BCENS":                       # 39 / 150 = 0.26
        for r in _where(rows, arm="marble_diff", profile="rate1e5", policy="R1+AB")[:39]:
            r["censored"], r["d95"] = True, 1200
    elif code in ("FAIL-XCHG-049", "FAIL-XCHG-0"):
        for r in _where(rows, arm="delta_crdt", profile="rate1e4"):
            r["exchange"] = [49, 100] if code == "FAIL-XCHG-049" else [0, 0]
    elif code == "FAIL-PERF":                        # MARBLE형과 같은 값: 주 조건 비 1.00
        p = {(r["policy"], r["map_id"], r["seed"]): r["d95"] for r in _where(rows, arm="P", profile="rate1e4")}
        for r in _where(rows, arm="marble_diff", profile="rate1e4"):
            r["d95"] = p[(r["policy"], r["map_id"], r["seed"])]
    elif code == "FAIL-NEG":                         # 현행 상대 한 칸의 점추정 약 1.004
        p = {(r["map_id"], r["seed"]): r["d95"] for r in _where(rows, arm="P", profile="rate1e5", policy="R1")}
        cell = _where(rows, arm=CURRENT, profile="rate1e5", policy="R1")
        total = sum(p.values())
        cut = total - round(total / 1.004)
        for k, r in enumerate(cell):
            r["d95"] = p[(r["map_id"], r["seed"])] - (1 if k < cut else 0)
    elif code == "FAIL-KNOW":
        for r in _where(rows, arm="P", profile="loss30", policy="R1"):
            r["k25"] = 0.45
    else:
        raise KeyError(code)
    return rows, kw


@pytest.mark.parametrize("code", ["FAIL-DATA", "FAIL-KEYS", "FAIL-VALUE", "FAIL-PSEL", "FAIL-INFEAS", "FAIL-BCENS",
                                  "FAIL-XCHG-049", "FAIL-XCHG-0", "FAIL-PERF", "FAIL-NEG", "FAIL-KNOW"])
def test_g2_fail_injection(code):
    rows, kw = _inject(code)
    out = _decide(rows, **kw)
    want = "FAIL-XCHG" if code.startswith("FAIL-XCHG") else code
    assert out["state"] == "FAIL" and out["codes"] == [want]
    if want == "FAIL-XCHG":
        assert "delta_crdt" not in out["individual_statements"]
    if want == "FAIL-NEG":
        cell = out["cells"]["rate1e5|all_pairs|R1"]
        assert cell["d95_point"] == pytest.approx(1.004, abs=5e-4) and cell["p_ni"] <= g2.ALPHA
        assert cell["no_worse"] is False
    if want == "FAIL-PERF":
        assert out["cells"]["perf|marble_diff"]["point"] == 1.0
        assert "marble_diff" not in out["individual_statements"]


def test_g2_fail_cens():
    """검열 4 / 150 = 0.027 > min(0 + 0.02, 0.05). 검열 행은 D95 = 1200이므로 D95 칸도 함께 나빠질 수 있다(코드 포함 검사)."""
    rows, kw = copy.deepcopy(TABLE), {}
    for r in _where(rows, arm="P", profile="wifi5_office", policy="R1")[:4]:
        r["censored"], r["d95"] = True, 1200
    out = _decide(rows, **kw)
    assert out["state"] == "FAIL" and "FAIL-CENS" in out["codes"]
    assert out["cells"]["cens|wifi5_office|all_pairs|R1"]["c_P"] == pytest.approx(4 / 150)


def test_g2_bcens_boundary_passes():
    rows = copy.deepcopy(TABLE)
    for r in _where(rows, arm="marble_diff", profile="rate1e5", policy="R1+AB")[:37]:     # 0.247
        r["censored"], r["d95"] = True, 1200
    assert _decide(rows)["state"] == "PASS"


def test_g2_no_worse_requires_three_conditions():
    """B5: 칸마다 p_ni(1.05) ≤ 0.025, p_worse > 0.025, 점추정 ≤ 1.00을 모두 요구. 0.025 경계와 동률."""
    a = g2.ALPHA
    assert g2.no_worse_cell(a, 0.5, 1.0) is True                          # p_ni = 0.025 and point = 1.00 pass
    assert g2.no_worse_cell(0.0251, 0.5, 0.9) is False
    assert g2.no_worse_cell(0.001, a, 0.9) is False                       # p_worse = 0.025 is a detected worsening
    assert g2.no_worse_cell(0.001, 0.0251, 0.9) is True
    assert g2.no_worse_cell(0.001, 0.5, 1.0 + 1e-12) is False
    ties = np.ones(9999)                                                  # every draw ties at 1.00
    assert g2.p_at_most(ties, 1.0) == 1.0 and g2.p_at_least(ties, 1.05) == pytest.approx(1 / 10000)
    at_margin = np.full(9999, 1.05)                                       # ties at the margin count for the null
    assert g2.p_at_least(at_margin, 1.05) == 1.0
    # 249 of 9,999 draws at or below 1.00: p_worse = 250 / 10,000 = 0.025 -> not > 0.025 -> fails
    draws = np.concatenate([np.full(249, 0.99), np.full(9750, 1.02)])
    assert g2.p_at_most(draws, 1.0) == pytest.approx(0.025) and not g2.no_worse_cell(0.001, g2.p_at_most(draws, 1.0), 0.99)


def test_g2_p_worse_alone_fails_the_cell(monkeypatch):
    """p_ni와 점추정이 통과해도 p_worse ≤ 0.025이면 그 칸이 무악화 실패(FAIL-NEG)."""
    real = g2.p_at_most

    def fake(draws, threshold):
        return 0.02 if threshold == 1.0 else real(draws, threshold)
    monkeypatch.setattr(g2, "p_at_most", fake)
    out = _decide()
    assert out["codes"] == ["FAIL-NEG"]
    cell = out["cells"]["rate1e4|marble_diff|R1"]
    assert cell["p_worse"] == 0.02 and cell["p_ni"] <= g2.ALPHA and cell["d95_point"] <= 1.0 and not cell["no_worse"]


def test_g2_inf_quantile():
    v = np.array([1.0, 2.0, 3.0, 4.0, math.inf])
    assert g2.quantile_with_inf(v, 0.8) == math.inf          # pos 3.2: +∞ end has weight 0.2
    assert g2.quantile_with_inf(v, 0.75) == 4.0              # pos 3.0: +∞ end has weight 0
    assert g2.quantile_with_inf(v, 0.5) == 3.0
    assert g2.quantile_with_inf(np.array([1.0, math.inf, math.inf]), 0.25) == math.inf
    rng = np.random.default_rng(3)
    for _ in range(20):
        x = rng.random(rng.integers(2, 40))
        for q in (0.025, 0.5, 0.975):
            assert g2.quantile_with_inf(x, q) == pytest.approx(float(np.quantile(x, q, method="linear")), abs=1e-15)
    yp, yb = np.array([3.0, 3.0, 3.0]), np.array([0.0, 0.0, 6.0])
    idx = np.array([[0, 1, 0]] * 30 + [[2, 2, 2]] * 70)       # 30 % of draws have a zero denominator
    _, draws = g2.ratio_draws(yp, yb, idx)
    assert g2.quantile_with_inf(draws, 0.975) == math.inf and g2.quantile_with_inf(draws, 0.025) == 0.5


def test_g2_common_resampling(monkeypatch):
    calls, ids = [], set()
    real_boot, real_ratio = g2.bootstrap_indices, g2.ratio_draws

    def boot(*a, **k):
        calls.append(k.get("b"))
        return real_boot(*a, **k)

    def ratio(yp, yb, idx):
        ids.add(id(idx))
        return real_ratio(yp, yb, idx)
    monkeypatch.setattr(g2, "bootstrap_indices", boot)
    monkeypatch.setattr(g2, "ratio_draws", ratio)
    out = _decide()
    assert out["state"] == "PASS" and calls == [g2.B_DEFAULT] and len(ids) == 1
    idx = real_boot([FAMILY_OF[m] for m in sorted(MAPS)], b=200)
    for f, lo in zip(FAMILIES, (0, 10, 20)):                # stratified: draws stay inside their family
        block = idx[:, lo:lo + 10]
        assert block.min() >= lo and block.max() < lo + 10
    rng = np.random.Generator(np.random.PCG64(g2.SEED))     # the spec procedure, written out
    first = np.concatenate([off + rng.integers(0, 10, size=10) for off in (0, 10, 20)])
    assert np.array_equal(idx[0], first)


def test_g2_holm_order():
    order = list(BASELINES)
    p = {"shi_ogm_sync": 0.001, "marble_diff": 0.001, "mocha_pull": 0.03, "delta_crdt": 0.009}
    assert g2.holm(p, order) == ["marble_diff", "shi_ogm_sync", "delta_crdt"]       # tie -> MARBLE before Shi
    p = {"marble_diff": 0.007, "mocha_pull": 0.02, "delta_crdt": 0.024, "shi_ogm_sync": 0.024}
    assert g2.holm(p, order) == []                          # step-down stops at the first non-rejection
    p = {"marble_diff": 0.006, "mocha_pull": 0.008, "delta_crdt": 0.0125, "shi_ogm_sync": 0.025}
    assert g2.holm(p, order) == ["marble_diff", "mocha_pull", "delta_crdt", "shi_ogm_sync"]


def test_g2_missing_rows_fail():
    rows = [r for r in TABLE if not (r["arm"] == "shi_ogm_sync" and r["profile"] == "loss30"
                                     and r["map_id"] == MAPS[23] and r["seed"] == 2 and r["policy"] == "R1")]
    assert len(rows) == len(TABLE) - 1
    out = _decide(rows)
    assert out["state"] == "FAIL" and out["codes"] == ["FAIL-DATA"]


def test_g2_infeasible_baseline_fail():
    rows = [r for r in TABLE if r["arm"] != "shi_ogm_sync"]
    out = _decide(rows, infeasible=["shi_ogm_sync"])
    assert out["state"] == "FAIL" and "FAIL-INFEAS" in out["codes"]
    with pytest.raises(ValueError, match="baselines"):
        _decide(rows, infeasible=["not_a_baseline"])


def test_g2_zero_denominator():
    idx = np.array([[0, 1, 0], [2, 2, 2], [0, 0, 2]])
    point, draws = g2.ratio_draws(np.zeros(3), np.zeros(3), idx)
    assert point == 1.0 and draws.tolist() == [1.0, 1.0, 1.0]
    point, draws = g2.ratio_draws(np.array([1.0, 1.0, 1.0]), np.array([0.0, 0.0, 5.0]), idx)
    assert point == pytest.approx(0.6) and draws[0] == math.inf and draws[1:].tolist() == pytest.approx([0.2, 0.6])
    point, draws = g2.ratio_draws(np.array([0.0, 0.0, 1.0]), np.array([0.0, 0.0, 0.0]), idx)
    assert point == math.inf and draws.tolist() == [1.0, math.inf, math.inf]


def test_g2_table_counterexamples():
    """감사 반례의 판정 행 형태: 축소 12행, 현행을 MARBLE 이름으로 바꾼 10행, 실수 시드, 정수 아닌 검열, 음수·NaN 교환,
    일부 교환 필드 결측, 검열 필드 결측(예전 KeyError). 판정 축은 모듈 상수와 계획 지도이므로 모두 FAIL이다."""
    small = [dict(r, family="factory") for r in TABLE if r["profile"] == "rate1e4" and r["map_id"] == MAPS[25]
             and r["seed"] == 0]
    assert len(small) == 12
    out = _decide(small)
    assert out["state"] == "FAIL" and "FAIL-KEYS" in out["codes"] and "FAIL-DATA" in out["codes"]
    renamed = [dict(r, arm="marble_diff") if r["arm"] == CURRENT else r
               for r in TABLE if r["profile"] == "rate1e4" and r["map_id"] == MAPS[0] and r["seed"] == 0
               and r["arm"] in ("P", "marble_diff", "mocha_pull", "delta_crdt", CURRENT)]
    assert len(renamed) == 10
    out = _decide(renamed)
    assert out["state"] == "FAIL" and {"FAIL-KEYS", "FAIL-DATA"} <= set(out["codes"])
    for mutate, code in ((lambda r: r.update(seed=float(r["seed"])), "FAIL-KEYS"),
                         (lambda r: r.update(censored=0), "FAIL-VALUE"),
                         (lambda r: r.update(exchange=[-1, 10]), "FAIL-VALUE"),
                         (lambda r: r.update(exchange=[float("nan"), 10]), "FAIL-VALUE"),
                         (lambda r: r.update(exchange=[7]), "FAIL-VALUE"),
                         (lambda r: r.update(exchange=None), "FAIL-VALUE"),
                         (lambda r: r.update(exchange=[11, 10]), "FAIL-VALUE"),
                         (lambda r: r.pop("censored"), "FAIL-KEYS")):
        rows = copy.deepcopy(TABLE)
        target = _where(rows, arm="delta_crdt", profile="rate1e4", policy="R1")[3]
        mutate(target)
        out = _decide(rows)
        assert out["state"] == "FAIL" and code in out["codes"], (code, out["codes"])


def test_g2_operational_entry_has_no_size_argument():
    """시험용 재표집 수와 판정 축은 운영 경로(판정 함수, CLI) 밖에 있다."""
    assert "b" not in inspect.signature(g2.decide_table).parameters
    assert set(inspect.signature(g2.judge).parameters) == {"rows", "plan", "ledger", "arm_id_fn", "plan_maps",
                                                           "plan_conditions", "_b"}
    src = inspect.getsource(g2.main)
    assert "_b" not in src and "arm_id_fn" not in src and "--b" not in src


# ------------------------------------------------------------------------------------------------ 운영 경로(원 행, B4)
def _selections(infeasible=()):
    out = {}
    for method in list(BASELINES) + [g2.SYNCB_METHOD]:
        cand = ts.frozen_candidates(method)[-1 if method == g2.SYNCB_METHOD else 0]
        rec = {"method": method, "tuning_plan_sha256": ts.TUNING_PLAN_SHA256}
        if method in infeasible:
            rec.update(status="INFEASIBLE", chosen=None)
        else:
            rec.update(status="SELECTED", chosen=cand["name"], options=dict(cand["options"]))
        out[method] = rec
    return out


@pytest.fixture(scope="module")
def plan():
    return g2.build_m_plan(_selections(), source=SOURCE)


@pytest.fixture(scope="module")
def identities(plan):
    from sim2d_gen3.share_baselines.arm import arm_identity_from_setting
    out = {}
    for role in ARMS:
        if role == CURRENT:
            continue
        for prof in PROFILES:
            ident = arm_identity_from_setting(g2.role_setting(role, plan["arms"][role]["options"]), prof,
                                              source=SOURCE)
            assert ident["arm_id"] == plan["arms"][role]["arm_id"][prof]
            out[(role, prof)] = ident
    return out


_TRACES = {}


def _trace(d95, censored):
    key = (d95, censored)
    if key not in _TRACES:
        _TRACES[key] = [0.5] * g2.HORIZON if censored else [0.5] * (d95 - 1) + [0.96]
    return _TRACES[key]


_REC_OPTS = {}


def _raw(t, plan, identities):
    """판정 행 하나를 ``eval_suite`` 원 행 형태로 만든다(판정에 쓰는 키와 정체 확인 키만)."""
    m = {r["map_id"]: r for r in plan["maps"]}[t["map_id"]]
    pol, rules = g2.POLICY_RUNS[t["policy"]]
    share = {"policy": g2.ROLE_SHARE[t["arm"]], "messages": 3, "min_robot_knowledge": 0.9}
    if t["arm"] != CURRENT:                                # the effective options a real policy records (A-I2 B-I2-1)
        key = (t["arm"], json.dumps(plan["arms"][t["arm"]]["options"], sort_keys=True))
        if key not in _REC_OPTS:
            _REC_OPTS[key] = ts.recorded_share_options(g2.ROLE_SHARE[t["arm"]], plan["arms"][t["arm"]]["options"])
        if _REC_OPTS[key] is not None:
            share["options"] = dict(_REC_OPTS[key])
    if t["exchange"] is not None:
        share["exchange_completion"] = list(t["exchange"])
    cond = plan["conditions"][t["profile"]]
    row = {"split": "val_v2", "link_profile": t["profile"], "protocol": "e2e_message_arq", "policy": pol,
           "rules": rules, "map_id": t["map_id"], "map_family": m["family"], "map_sha256": m["prepared_sha256"],
           "seed": t["seed"], "horizon": 1200, "num_agents": 16, "d95": t["d95"], "censored": t["censored"],
           "coverage_trace": _trace(t["d95"], t["censored"]),
           "gen2": {"transport": {"encoding": "compact"}, "protocol_config": copy.deepcopy(cond["protocol_config"]),
                    "share": share, "checkpoints": {"25": {"decision": 25, "carried": False,
                                                           "min_robot_knowledge": t["k25"]}}},
           "link_record": {"profile_name": t["profile"], "profile_hash": cond["profile_hash"]}}
    if t["arm"] != CURRENT:
        ident = identities[(t["arm"], t["profile"])]
        row.update(share_policy=g2.ROLE_SHARE[t["arm"]], share_options=dict(plan["arms"][t["arm"]]["options"]),
                   arm_id=ident["arm_id"], arm_identity=copy.deepcopy(ident["identity"]))
    return row


@pytest.fixture(scope="module")
def raw(plan, identities):
    return [_raw(t, plan, identities) for t in TABLE]


def _judge(rows, plan, ledger=None):
    return g2.judge(rows, plan, ledger, plan_maps=MAP_RECORDS)


def test_g2_plan_frozen_axes(plan):
    assert g2.check_m_plan(plan, maps=MAP_RECORDS) == []
    assert [m["map_id"] for m in plan["maps"]] == sorted(MAPS) and len(plan["maps"]) == 30
    assert plan["profiles"] == list(PROFILES) and plan["seeds"] == [0, 1, 2, 3, 4]
    ids = [plan["arms"][r]["arm_id"]["rate1e4"] for r in ARMS]
    assert len(set(ids)) == 6
    assert plan["conditions"]["wifi5_office"]["protocol_config"]["ack_timeout_s"] == 2.0
    assert plan["conditions"]["loss30"]["protocol_config"]["ack_timeout_s"] == 10.0


def test_g2_operational_full_pass(plan, raw, full):
    out = _judge(raw, plan)
    assert out["state"] == "PASS" and out["errors"] == [], out["errors"][:5]
    assert out["resample_sha256"] == full["resample_sha256"]
    for k in ("perf|marble_diff", "rate1e4|all_pairs|pooled", "loss30|shi_ogm_sync|R1"):
        assert out["cells"][k] == full["cells"][k]


@pytest.mark.parametrize("case", ["one_profile", "one_map", "one_seed", "wrong_family", "renamed_role",
                                  "options_tampered", "arm_id_tampered", "wrong_ack_rule", "tuning_hash",
                                  "off_grid_consistent", "chosen_renamed"])
def test_g2_plan_tampering_fails(plan, raw, case):
    """감사 반례: 입력 계획이 표본을 줄이거나(1프로필·1지도·1시드) 계열을 바꾸거나 현행을 다른 이름으로 바꾸면 FAIL."""
    p = copy.deepcopy(plan)
    if case == "one_profile":
        p["profiles"] = ["rate1e4"]
    elif case == "one_map":
        p["maps"] = p["maps"][:1]
    elif case == "one_seed":
        p["seeds"] = [0]
    elif case == "wrong_family":
        p["maps"][25]["family"] = "factory"
    elif case == "renamed_role":
        p["arms"]["marble_diff"], p["arms"][CURRENT] = p["arms"][CURRENT], p["arms"]["marble_diff"]
    elif case == "options_tampered":
        p["arms"]["mocha_pull"]["options"]["sync_s"] = 999.0
    elif case == "arm_id_tampered":
        p["arms"]["P"]["arm_id"]["loss30"] = p["arms"]["delta_crdt"]["arm_id"]["loss30"]
    elif case == "wrong_ack_rule":
        p["conditions"]["wifi5_office"]["protocol_config"]["ack_timeout_s"] = 10.0
    elif case == "tuning_hash":                                # A-I2 N4
        p["tuning_plan_sha256"] = "0" * 64
    elif case == "off_grid_consistent":                        # off-grid options with self-consistent arm ids
        from sim2d_gen3.share_baselines.arm import arm_identity_from_setting
        p["arms"]["mocha_pull"]["options"] = {"insert_s": 1.0, "sync_s": 15.0, "topic": "full"}
        for prof in PROFILES:
            p["arms"]["mocha_pull"]["arm_id"][prof] = arm_identity_from_setting(
                g2.role_setting("mocha_pull", p["arms"]["mocha_pull"]["options"]), prof, source=SOURCE)["arm_id"]
    elif case == "chosen_renamed":
        p["arms"]["delta_crdt"]["selection"]["chosen"] = "delta_crdt/07"
    out = _judge(raw, p)
    assert out["state"] == "FAIL" and out["codes"] == ["FAIL-KEYS"] and out["errors"]


def test_g2_reduced_12_rows_fail(plan, raw):
    """감사 반례: 1프로필·1지도·1시드 12행(공장 지도를 사무실로 표시)은 PASS가 아니다."""
    rows = [copy.deepcopy(r) for r in raw if r["link_profile"] == "rate1e4" and r["map_id"] == MAPS[0]
            and r["seed"] == 0]
    assert len(rows) == 12
    out = _judge(rows, plan)
    assert out["state"] == "FAIL" and out["codes"] == ["FAIL-DATA"]
    for r in rows:
        r["map_family"] = "office"
    out = _judge(rows, plan)
    assert out["state"] == "FAIL" and "FAIL-KEYS" in out["codes"]


def test_g2_renamed_current_rows_fail(plan, raw):
    """감사 반례: 현행 팔 자리에 MARBLE형 행을 이름만 바꿔 넣은 10행과 전체 배열은 PASS가 아니다."""
    def relabel(r):
        r = copy.deepcopy(r)
        for k in ("share_policy", "share_options", "arm_id", "arm_identity"):
            r.pop(k)
        r["gen2"]["share"]["policy"] = "all_pairs"          # exchange_completion remains: not an all_pairs summary
        return r
    marble = [r for r in raw if r.get("share_policy") == "marble_diff"]
    rows = [r for r in raw if r.get("share_policy") is not None or "arm_id" in r] + [relabel(r) for r in marble]
    out = _judge(rows, plan)
    assert out["state"] == "FAIL" and "FAIL-KEYS" in out["codes"]
    ten = [r for r in raw if r["link_profile"] == "rate1e4" and r["map_id"] == MAPS[0] and r["seed"] == 0
           and r.get("share_policy") in ("neighbor_relay_syncb", "marble_diff", "mocha_pull", "delta_crdt")]
    ten = ten + [relabel(r) for r in ten if r.get("share_policy") == "marble_diff"]
    assert len(ten) == 10
    out = _judge(ten, plan)
    assert out["state"] == "FAIL" and "FAIL-KEYS" in out["codes"]
    forged = copy.deepcopy(raw)                             # a MARBLE row presented with another arm's identifier
    k = next(i for i, r in enumerate(forged) if r.get("share_policy") == "marble_diff")
    forged[k]["arm_id"] = plan["arms"]["delta_crdt"]["arm_id"][forged[k]["link_profile"]]
    assert "FAIL-KEYS" in _judge(forged, plan)["codes"]


def _mutated(raw, pick, mutate):
    rows = list(raw)
    k = next(i for i, r in enumerate(rows) if pick(r))
    rows[k] = copy.deepcopy(rows[k])
    mutate(rows[k])
    return rows


def _main_baseline(r):
    return r.get("share_policy") == "delta_crdt" and r["link_profile"] == "rate1e4" and r["seed"] == 3


@pytest.mark.parametrize("case,code", [
    ("float_seed", "FAIL-VALUE"), ("bool_seed", "FAIL-VALUE"), ("seed_out_of_plan", "FAIL-KEYS"),
    ("censored_int", "FAIL-VALUE"), ("censored_missing", "FAIL-VALUE"), ("censored_disagrees", "FAIL-VALUE"),
    ("exchange_negative", "FAIL-VALUE"), ("exchange_nan", "FAIL-VALUE"), ("exchange_float", "FAIL-VALUE"),
    ("exchange_above_den", "FAIL-VALUE"), ("exchange_partial", "FAIL-VALUE"), ("exchange_missing", "FAIL-VALUE"),
    ("k25_missing", "FAIL-VALUE"), ("k25_out_of_range", "FAIL-VALUE"), ("k25_wrong_decision", "FAIL-VALUE"),
    ("d95_minus_one", "FAIL-VALUE"), ("short_censored_trace", "FAIL-VALUE"), ("trace_shorter_than_d95", "FAIL-VALUE"),
    ("map_hash", "FAIL-KEYS"), ("split", "FAIL-KEYS"),
    ("identity_source", "FAIL-KEYS"), ("identity_hash", "FAIL-KEYS"), ("protocol_params", "FAIL-KEYS"),
    ("duplicate", "FAIL-KEYS")])
def test_g2_raw_row_counterexamples(plan, raw, case, code):
    """감사 반례(실수 시드, 정수 아닌 검열, 음수·NaN 교환 수, 일부 교환 필드 결측, 검열 필드 결측의 KeyError)와 출처 검사:
    예외 없이 정해진 FAIL 코드로 끝난다."""
    def m(r):
        ex = r["gen2"]["share"]
        cp = r["gen2"]["checkpoints"]["25"]
        if case == "float_seed":
            r["seed"] = float(r["seed"])
        elif case == "bool_seed":
            r["seed"] = True
        elif case == "seed_out_of_plan":
            r["seed"] = 90
        elif case == "censored_int":
            r["censored"] = 0
        elif case == "censored_missing":
            del r["censored"]
        elif case == "censored_disagrees":
            r["censored"], r["d95"] = True, 1200
        elif case == "exchange_negative":
            ex["exchange_completion"] = [-1, 10]
        elif case == "exchange_nan":
            ex["exchange_completion"] = [float("nan"), 10]
        elif case == "exchange_float":
            ex["exchange_completion"] = [7.0, 10]
        elif case == "exchange_above_den":
            ex["exchange_completion"] = [11, 10]
        elif case == "exchange_partial":
            ex["exchange_completion"] = [7]
        elif case == "exchange_missing":
            del ex["exchange_completion"]
        elif case == "k25_missing":
            del cp["min_robot_knowledge"]
        elif case == "k25_out_of_range":
            cp["min_robot_knowledge"] = 1.5
        elif case == "k25_wrong_decision":
            cp["decision"] = 24
        elif case == "d95_minus_one":
            r["d95"] = -1
        elif case == "short_censored_trace":                   # A-I2 M3: an early stop marked as censored
            r["censored"], r["d95"], r["coverage_trace"] = True, 1200, [0.5] * 10
        elif case == "trace_shorter_than_d95":
            r["coverage_trace"] = r["coverage_trace"][:5]
        elif case == "map_hash":
            r["map_sha256"] = "0" * 64
        elif case == "split":
            r["split"] = "train_v2"
        elif case == "identity_source":
            r["arm_identity"]["source"] = "b" * 64
        elif case == "identity_hash":
            r["arm_identity"]["share_options"] = {"period_s": 3.0}
        elif case == "protocol_params":
            r["protocol_params"] = {"ack_timeout_s": 10.0}
    if case == "duplicate":
        rows = list(raw) + [copy.deepcopy(next(r for r in raw if _main_baseline(r)))]
    else:
        rows = _mutated(raw, _main_baseline, m)
    out = _judge(rows, plan)
    assert out["state"] == "FAIL" and code in out["codes"], (case, out["codes"], out["errors"][:3])


def test_g2_ledger(plan, raw):
    """탈락과 재실행은 장부에서만: 재실행도 실패한 키는 FAIL-DATA, 장부 오류는 FAIL-KEYS, 재실행 성공 행은 그대로 쓴다."""
    gone = next(r for r in raw if _main_baseline(r))
    key = {"arm": "delta_crdt", "profile": "rate1e4", "policy": "R1", "map_id": gone["map_id"], "seed": 3}
    rows = [r for r in raw if r is not gone]
    out = _judge(rows, plan, [dict(key, attempts=["failed", "failed"])])
    assert out["codes"] == ["FAIL-DATA"]
    out = _judge(rows, plan, [dict(key, attempts=["failed", "ok"])])          # rerun ok but the row is missing
    assert out["codes"] == ["FAIL-KEYS", "FAIL-DATA"]
    assert _judge(raw, plan, [dict(key, attempts=["failed", "ok"])])["state"] == "PASS"
    assert _judge(raw, plan, [dict(key, attempts=["failed", "failed"])])["codes"] == ["FAIL-KEYS"]
    assert _judge(raw, plan, [dict(key, attempts=["failed"])])["codes"] == ["FAIL-KEYS"]
    assert _judge(raw, plan, [dict(key, arm="not_an_arm", attempts=["failed", "ok"])])["codes"] == ["FAIL-KEYS"]


def test_g2_infeasible_selection_codes(raw):
    p = g2.build_m_plan(_selections(infeasible=("shi_ogm_sync",)), source=SOURCE)
    assert p["arms"]["shi_ogm_sync"]["options"] is None and g2.check_m_plan(p, maps=MAP_RECORDS) == []
    rows = [r for r in raw if r.get("share_policy") != "shi_ogm_sync"]
    out = _judge(rows, p)
    assert out["state"] == "FAIL" and out["codes"] == ["FAIL-INFEAS"]
    p = g2.build_m_plan(_selections(infeasible=(g2.SYNCB_METHOD,)), source=SOURCE)
    out = _judge([r for r in raw if r.get("share_policy") != g2.SYNCB_METHOD], p)
    assert out["state"] == "FAIL" and out["codes"] == ["FAIL-PSEL"]
    with pytest.raises(ValueError, match="frozen"):
        bad = _selections()
        bad["marble_diff"]["options"] = {"advert_s": 2.0, "diff_s": 2.0, "scope": "hop1"}
        g2.build_m_plan(bad, source=SOURCE)
    with pytest.raises(ValueError, match="exactly"):
        g2.build_m_plan({k: v for k, v in _selections().items() if k != "delta_crdt"}, source=SOURCE)


# ------------------------------------------------------------------------------------------------ 실제 원 행(A-I2)
REAL = Path(__file__).resolve().parent / "fixtures" / "gen37_real_eval_rows.json"


def _real_plan(fixture):
    real = fixture["g2"]
    sel = {}
    for method in list(BASELINES) + [g2.SYNCB_METHOD]:
        cand = next(c for c in ts.frozen_candidates(method) if c["name"] == fixture["candidates"][method])
        sel[method] = {"method": method, "tuning_plan_sha256": ts.TUNING_PLAN_SHA256, "status": "SELECTED",
                       "chosen": cand["name"], "options": dict(cand["options"])}
    return g2.build_m_plan(sel, source=real["P"]["arm_identity"]["source"])


def test_g2_real_eval_rows():
    """감사 A-I2 B-I2-1, N4: 실제 ``eval_suite.py`` 원 행 6역할(val_v2 첫 지도, 시드 0, rate1e4, R1)이 역할 대응, 지정·유효
    옵션, 규약 설정, 프로필 해시, 값 검사를 모두 통과한다. 남는 코드는 실행하지 않은 키의 결측(FAIL-DATA)뿐이다."""
    fixture = json.loads(REAL.read_text(encoding="utf-8"))
    real = fixture["g2"]
    plan = _real_plan(fixture)
    for role, row in real.items():
        assert g2.row_role(row, plan, "rate1e4") == (role, None), role
        flat, bad = g2.flatten_row(row, role, "R1", FAMILY_OF[row["map_id"]])
        assert bad is None and flat["arm"] == role, (role, bad)
    out = _judge([real[r] for r in ARMS], plan)
    assert out["codes"] == ["FAIL-DATA"] and all(e.startswith("missing") for e in out["errors"]), out["errors"][:3]
    syncb = copy.deepcopy(real["P"])
    syncb["gen2"]["share"]["options"] = dict(syncb["share_options"])        # without the recorded defaults
    assert g2.row_role(syncb, plan, "rate1e4")[0] is None
    syncb = copy.deepcopy(real["P"])
    syncb["share_options"] = dict(syncb["gen2"]["share"]["options"])         # defaults put into the given options
    assert g2.row_role(syncb, plan, "rate1e4")[0] is None
