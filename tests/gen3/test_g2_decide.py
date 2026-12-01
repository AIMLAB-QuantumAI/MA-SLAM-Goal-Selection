"""[Gen.3.7] G2 사전 판정 도구 재현 시험(명세 12.9절). 합성 값 배열만 쓰며 실제 평가 결과를 읽지 않는다."""
import copy
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("g2_decide", ROOT / "scripts" / "gen3" / "analysis" / "g2_decide.py")
g2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g2)

EXPECTED = Path(__file__).resolve().parent / "fixtures" / "g2_synthetic_expected.json"
PROFILES = ("rate1e4", "rate1e5", "wifi5_office", "loss30")
BASELINES = ("marble_diff", "mocha_pull", "delta_crdt", "shi_ogm_sync")
CURRENT = "all_pairs"
ARMS = ("P",) + BASELINES + (CURRENT,)
FAMILIES = ("factory", "logistics", "office")
MAPS = tuple(f"{fam}_{k:02d}" for fam in FAMILIES for k in range(10))
SEEDS = (0, 1, 2, 3, 4)


def _spec_dict(**kw):
    s = {"P": "P", "baselines": list(BASELINES), "current": CURRENT, "profiles": list(PROFILES),
         "main_profile": "rate1e4", "maps": list(MAPS), "families": {m: m.split("_")[0] for m in MAPS},
         "seeds": list(SEEDS), "infeasible": [], "p_infeasible": False}
    s.update(kw)
    return s


def _rows():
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
                        r = {"arm": arm, "profile": prof, "policy": pol, "map_id": m,
                             "family": m.split("_")[0], "seed": s, "d95": d95, "censored": False, "k25": k25}
                        if arm in BASELINES:
                            r["exchange"] = [7, 10]
                        rows.append(r)
    return rows


ROWS = _rows()


def _where(rows, **kw):
    return [r for r in rows if all(r[k] == v for k, v in kw.items())]


def _decide(rows=None, **spec_kw):
    return g2.decide(ROWS if rows is None else rows, _spec_dict(**spec_kw))


@pytest.fixture(scope="module")
def full():
    return _decide()


def _frozen_view(out):
    keep = [f"perf|{b}" for b in BASELINES] + ["rate1e4|all_pairs|pooled", "loss30|shi_ogm_sync|R1",
                                                "wifi5_office|mocha_pull|R1+AB"]
    return {"resample_sha256": out["resample_sha256"], "cells": {k: out["cells"][k] for k in keep}}


def test_g2_full_matrix_pass(full):
    assert full["state"] == "PASS" and full["codes"] == []
    assert full["individual_statements"] == ["marble_diff", "mocha_pull", "delta_crdt", "shi_ogm_sync"]
    assert len([k for k in full["cells"] if not k.startswith("perf|")]) == 60
    want = json.loads(EXPECTED.read_text(encoding="utf-8"))
    got = _frozen_view(full)
    assert got["resample_sha256"] == want["resample_sha256"]
    for k, cell in want["cells"].items():
        for f, v in cell.items():
            assert got["cells"][k][f] == pytest.approx(v, rel=1e-12, abs=1e-15), (k, f)


def _inject(code):
    rows = copy.deepcopy(ROWS)
    spec_kw = {}
    if code == "FAIL-DATA":
        rows.pop(1234)
    elif code == "FAIL-KEYS":
        rows.append(dict(rows[17]))
    elif code == "FAIL-VALUE":
        rows[42]["d95"] = float("nan")
    elif code == "FAIL-PSEL":
        spec_kw["p_infeasible"] = True
    elif code == "FAIL-INFEAS":
        spec_kw["infeasible"] = ["mocha_pull"]
    elif code == "FAIL-BCENS":                       # 39 / 150 = 0.26
        for r in _where(rows, arm="marble_diff", profile="rate1e5", policy="R1+AB")[:39]:
            r["censored"] = True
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
    elif code == "FAIL-CENS":                        # 4 / 150 = 0.027 > min(0 + 0.02, 0.05)
        for r in _where(rows, arm="P", profile="wifi5_office", policy="R1")[:4]:
            r["censored"] = True
    elif code == "FAIL-KNOW":
        for r in _where(rows, arm="P", profile="loss30", policy="R1"):
            r["k25"] = 0.45
    else:
        raise KeyError(code)
    return rows, spec_kw


@pytest.mark.parametrize("code", ["FAIL-DATA", "FAIL-KEYS", "FAIL-VALUE", "FAIL-PSEL", "FAIL-INFEAS", "FAIL-BCENS",
                                  "FAIL-XCHG-049", "FAIL-XCHG-0", "FAIL-PERF", "FAIL-NEG", "FAIL-CENS", "FAIL-KNOW"])
def test_g2_fail_injection(code):
    rows, spec_kw = _inject(code)
    out = _decide(rows, **spec_kw)
    want = "FAIL-XCHG" if code.startswith("FAIL-XCHG") else code
    assert out["state"] == "FAIL" and out["codes"] == [want]
    if want == "FAIL-XCHG":
        assert "delta_crdt" not in out["individual_statements"]
    if want == "FAIL-NEG":
        cell = out["cells"]["rate1e5|all_pairs|R1"]
        assert cell["d95_point"] == pytest.approx(1.004, abs=5e-4) and cell["p_ni"] <= g2.ALPHA
    if want == "FAIL-PERF":
        assert out["cells"]["perf|marble_diff"]["point"] == 1.0
        assert "marble_diff" not in out["individual_statements"]


def test_g2_bcens_boundary_passes():
    rows = copy.deepcopy(ROWS)
    for r in _where(rows, arm="marble_diff", profile="rate1e5", policy="R1+AB")[:37]:     # 0.247
        r["censored"] = True
    assert _decide(rows)["state"] == "PASS"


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
        calls.append(1)
        return real_boot(*a, **k)

    def ratio(yp, yb, idx):
        ids.add(id(idx))
        return real_ratio(yp, yb, idx)
    monkeypatch.setattr(g2, "bootstrap_indices", boot)
    monkeypatch.setattr(g2, "ratio_draws", ratio)
    out = _decide()
    assert out["state"] == "PASS" and len(calls) == 1 and len(ids) == 1
    idx = real_boot([m.split("_")[0] for m in sorted(MAPS)], b=200)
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
    rows = [r for r in ROWS if not (r["arm"] == "shi_ogm_sync" and r["profile"] == "loss30"
                                    and r["map_id"] == "office_03" and r["seed"] == 2 and r["policy"] == "R1")]
    assert len(rows) == len(ROWS) - 1
    out = _decide(rows)
    assert out["state"] == "FAIL" and out["codes"] == ["FAIL-DATA"]


def test_g2_infeasible_baseline_fail():
    rows = [r for r in ROWS if r["arm"] != "shi_ogm_sync"]
    out = _decide(rows, infeasible=["shi_ogm_sync"])
    assert out["state"] == "FAIL" and "FAIL-INFEAS" in out["codes"]
    with pytest.raises(ValueError, match="all four baselines"):          # three baselines are never judged
        _decide(rows, baselines=list(BASELINES[:3]))


def test_g2_zero_denominator():
    idx = np.array([[0, 1, 0], [2, 2, 2], [0, 0, 2]])
    point, draws = g2.ratio_draws(np.zeros(3), np.zeros(3), idx)
    assert point == 1.0 and draws.tolist() == [1.0, 1.0, 1.0]
    point, draws = g2.ratio_draws(np.array([1.0, 1.0, 1.0]), np.array([0.0, 0.0, 5.0]), idx)
    assert point == pytest.approx(0.6) and draws[0] == math.inf and draws[1:].tolist() == pytest.approx([0.2, 0.6])
    point, draws = g2.ratio_draws(np.array([0.0, 0.0, 1.0]), np.array([0.0, 0.0, 0.0]), idx)
    assert point == math.inf and draws.tolist() == [1.0, math.inf, math.inf]
