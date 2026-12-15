"""S5 판정기(``scripts/gen3/analysis/g5_decide.py``, 명세 6.4절 시험 목록). 합성 판정 행과 합성 조정 에피소드만 쓴다(평가와 조정 결과 행,
봉인 지도를 열지 않는다)."""
import copy
import importlib.util
import json
import re
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "scripts" / "gen3" / "analysis" / "g5_decide.py"
PREREG = ROOT / "docs" / "research" / "proposal" / "20261215_s5_prereg.json"

MAPS = [("factory_01", "factory"), ("factory_02", "factory"), ("logistics_01", "logistics"), ("logistics_02", "logistics"),
        ("office_01", "office"), ("office_02", "office")]
SEEDS = (10, 11, 12, 13, 14)
POLS = ("R1", "R1+AB")
S5 = ["MB", "MO", "KF", "KT", "IK"]
FACTOR = {"P5": 0.80, "H37": 0.90, "CUR": 1.00, "IK-B": 0.85}            # 그 밖의 팔은 1.05
BYTES = {"P5": 800, "H37": 900, "IK-B": 850}                              # 그 밖의 팔은 1000
EXCHANGE = ("MB", "MO", "DC", "SH")
B = 1000                                                                  # p 하한 1/1001, Holm 가족 14칸(0.025/14)까지 기각 가능


@pytest.fixture(scope="module")
def g5():
    spec = importlib.util.spec_from_file_location("g5_decide_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def prereg():
    return json.loads(PREREG.read_text(encoding="utf-8"))


def schedule_of(map_id, seed, s_f=4):
    a = (sum(map_id.encode()) + seed) % 16
    return ((s_f, a, "actuator_failed"), (s_f, (a + 5) % 16, "actuator_failed"), (s_f, (a + 9) % 16, "shutdown"))


def make_table(g5, prereg, arms, *, policies=POLS, edit=None, strata=("G5", "G5F")):
    """합성 판정 행(:func:`g5.table_keys`). ``edit(row)``가 행을 바꾼다(제자리 수정 가능)."""
    st = g5.strata(prereg)
    rows = []
    for arm in arms:
        for g in strata:
            f1 = g == "G5F"
            for ci, cond in enumerate(st[g]["conds"]):
                for p in policies:
                    for mi, (m, fam) in enumerate(MAPS):
                        for s in SEEDS:
                            base = 300 + 20 * mi + 7 * (s - 10) + 11 * ci + (3 if p == "R1+AB" else 0)
                            by = int(BYTES.get(arm, 1000) * (1 + mi / 10))
                            r = {"arm": arm, "cond": cond, "policy": p, "map_id": m, "family": fam, "seed": s,
                                 "d95": int(round(FACTOR.get(arm, 1.05) * base)), "censored": False, "k25": 0.8, "bapp": by,
                                 "bapp25": by // 4, "batt": float(by) * 1.5,
                                 "exchange": [9, 10] if arm in EXCHANGE and cond == "rate1e4" else None,
                                 "kf10": 0.7 if f1 else None, "schedule": schedule_of(m, s) if f1 else None, "events_ok": True}
                            if edit is not None:
                                r = edit(r) or r
                            rows.append(r)
    return rows


def arms_of(S):
    return ["P5", "H37", "CUR"] + list(S)


def run(g5, prereg, S=tuple(S5), edit=None, b=B, policies=POLS, post=None, **kw):
    table = make_table(g5, prereg, arms_of(S), policies=policies, edit=edit)
    if post is not None:
        post(table)
    return g5.decide(table, MAPS, prereg, S=list(S), policies=policies, b=b, **kw)


def copy_arm_values(table, src, dst, field="d95"):
    """``dst`` 팔의 ``field``를 같은 키의 ``src`` 팔 값으로 바꾼다."""
    by = {(r["cond"], r["policy"], r["map_id"], r["seed"]): r[field] for r in table if r["arm"] == src}
    for r in table:
        if r["arm"] == dst:
            r[field] = by[(r["cond"], r["policy"], r["map_id"], r["seed"])]


@pytest.fixture(scope="module")
def base_case(g5, prereg):
    return run(g5, prereg)


# ------------------------------------------------------------------------------------------------ 1. g4 gate_g2r와 같은 값
def test_g5_matches_gate_g2r_on_shared_cells(g5, prereg):
    """같은 입력에서 공유하는 칸(교환 완료율, 우월, 무악화, 지식, 검열, 기준선 검열)이 ``g4_decide.gate_g2r(..., proposed='H37')``와 같다."""
    G4 = g5.g4()
    conds = list(prereg["evaluation"]["conditions"])

    def edit(r):
        if r["arm"] == "MB" and r["cond"] in ("loss30", "rate1e5") and r["map_id"] == "office_02":
            r["d95"] = int(r["d95"] * 0.7)                      # MB가 일부 칸에서 H37보다 빠르다: 무악화와 우월 칸이 갈린다
        if r["arm"] == "MO" and r["cond"] == "wifi5_office":
            r["k25"] = 1.0                                       # P5(H37) 지식 / MO 지식 = 0.8: 비열등 칸이 걸린다
        if r["arm"] == "MO" and r["cond"] == "rate1e4":
            r["exchange"] = [4, 10]                              # 교환 완료율 0.4
        if r["arm"] == "H37" and r["cond"] == "sub_ghz_lowrate" and r["seed"] == 10:
            r["censored"], r["d95"] = True, 1200
        return r

    table = make_table(g5, prereg, ["H37", "CUR", "MB", "MO"], edit=edit, strata=("G5",))
    seen = {(r["arm"], r["cond"], r["policy"], r["map_id"], r["seed"]): r for r in table}
    idx = g5.g2().bootstrap_indices([f for _m, f in MAPS], b=B, seed=g5.SEED)
    data = G4.Data(seen, MAPS, list(SEEDS), idx, B)
    spec = {"g2r": {"superiority": {"condition": "rate1e4"}, "exchange": {"condition": "rate1e4"},
                    "secondary": {"conditions": ["rate1e4"]}}}
    codes_ref, ref, _statements, _sec = G4.gate_g2r(data, spec, conds, ["MB", "MO"], proposed="H37")
    codes, cells, extra = g5.gate(data, prereg, "G5", ["MB", "MO"], ["MB", "MO", "CUR"], POLS, proposed="H37", h37="CUR")
    for base in ("MB", "MO"):
        assert cells["exchange"][base] == ref["exchange"][base]
        a, c = cells["superiority"][f"rate1e4|{base}"], ref["superiority"][base]
        for k in ("point", "ci", "p_sup", "p_ni", "p_worse", "label", "pass", "excl_censored", "censor_dependent"):
            assert a[k] == c[k], (base, k)
        for cond in conds:
            for label in ("R1", "R1+AB", "pooled"):
                key = f"{cond}|{base}|{label}"
                for part in ("no_harm", "knowledge"):
                    assert cells[part][key] == ref[part][key] or all(
                        cells[part][key][k] == ref[part][key][k] for k in ref[part][key]), (part, key)
            for p in POLS:
                key = f"{cond}|{base}|{p}"
                assert cells["censoring"][key]["pass"] == ref["censoring"][key]["pass"]
                assert cells["censoring"][key]["c_B"] == ref["censoring"][key]["c_B"]
                assert cells["censoring"][key]["c_H37"] == ref["censoring"][key]["c_H37"]
                assert cells["baseline_censoring"][key] == ref["baseline_censoring"][key]
    # 입력이 칸을 실제로 가른다: 통과와 불통과가 모두 있다
    for part in ("exchange", "no_harm", "knowledge", "censoring"):
        flags = {v["pass"] for v in ref[part].values()}
        assert flags == {True, False} or part == "censoring", (part, flags)
    assert "FAIL-XCHG" in codes and "FAIL-XCHG" in codes_ref and set(codes_ref) <= set(codes)
    # g4가 갖지 않는 칸은 따로 있다
    assert cells["regression"] and "c2" in extra and "c4" in extra


# ------------------------------------------------------------------------------------------------ 2. 비교 집합 인자
def test_g5_comparison_sets_parametrized(g5, prereg, base_case):
    """S와 N을 바꾸면 칸 수와 Holm 가족 크기가 그에 맞게 바뀐다. 기준선은 고정 상수가 아니라 인자에서 온다."""
    g = base_case["gates"]
    c5, c5f = g["G5"]["cell_counts"], g["G5F"]["cell_counts"]
    # 기본 사례(|S| = 5, |N| = 6): G5 10, 105, 21, 84, 126, 70 / G5F 10, 45, 9, 36, 54, 30
    assert (c5["superiority"], c5["no_harm"], c5["regression"], c5["censoring"], c5["knowledge"], c5["baseline_censoring"]) == (
        10, 105, 21, 84, 126, 70)
    assert (c5f["superiority"], c5f["no_harm"], c5f["regression"], c5f["censoring"], c5f["knowledge"],
            c5f["baseline_censoring"]) == (10, 45, 9, 36, 54, 30)
    assert g["G5"]["holm_family_size"] == g["G5F"]["holm_family_size"] == 10
    assert c5["exchange"] == 2 and c5f["exchange"] == 0
    assert set(g["G5"]["cells"]["exchange"]) == {"MB", "MO"}
    assert base_case["comparison_set"] == S5 and g["G5"]["state"] == "PASS" and g["G5F"]["state"] == "PASS", g["G5"]["codes"]
    # DC와 SH를 더하면(|S| = 7, |N| = 8)
    big = run(g5, prereg, S=("MB", "MO", "DC", "SH", "KF", "KT", "IK"))
    c = big["gates"]["G5"]["cell_counts"]
    assert (c["superiority"], c["no_harm"], c["regression"], c["censoring"], c["knowledge"], c["baseline_censoring"]) == (
        14, 147, 21, 112, 168, 98)
    assert big["gates"]["G5"]["holm_family_size"] == 14 and set(big["gates"]["G5"]["cells"]["exchange"]) == {"MB", "MO", "DC", "SH"}
    assert big["comparison_set"] == ["MB", "MO", "DC", "SH", "KF", "KT", "IK"]
    # 고정 상수(LITERATURE)에 기대지 않는다: 새 기준선 하나만으로도 판정된다
    table = make_table(g5, prereg, arms_of(["KF"]))                    # gate를 S = [KF] 하나로 직접 부른다
    seen = {(r["arm"], r["cond"], r["policy"], r["map_id"], r["seed"]): r for r in table}
    idx = g5.g2().bootstrap_indices([f for _m, f in MAPS], b=B, seed=g5.SEED)
    d = g5.g4().Data(seen, MAPS, list(SEEDS), idx, B)
    codes, cells, extra = g5.gate(d, prereg, "G5", ["KF"], ["KF", "H37"], POLS)
    assert codes == [] and len(cells["superiority"]) == 2 and len(cells["no_harm"]) == 21 and len(cells["knowledge"]) == 42
    assert len(cells["censoring"]) == 28 and cells["exchange"] == {} and extra["holm_family_size"] == 2
    assert "LITERATURE" not in TOOL.read_text(encoding="utf-8").split("def gate(", 1)[1].split("def count_cells", 1)[0]
    # 정책 하나만 평가하면(축소) 풀링 집합이 없고 칸 수가 줄어든다
    red = run(g5, prereg, policies=("R1+AB",))
    cr = red["gates"]["G5"]["cell_counts"]
    assert (cr["no_harm"], cr["regression"], cr["censoring"], cr["knowledge"], cr["superiority"]) == (35, 7, 42, 42, 10)
    assert all(k.endswith("|R1+AB") for k in red["gates"]["G5"]["cells"]["no_harm"])
    assert red["policies"] == ["R1+AB"] and red["gates"]["G5"]["state"] == "PASS"


# ------------------------------------------------------------------------------------------------ 3. F1 라벨과 K_f10
def raw_row(*, f1=False, s_f=3, kf10=0.42, carried=False, steps=60, d95=40, events="auto", extra_cp=True):
    trace = [0.5] * (d95 - 1) + [0.96]
    row = {"map_id": "factory_01", "seed": 10, "d95": d95, "censored": False, "coverage_trace": trace, "steps": steps,
           "gen2": {"checkpoints": {"25": {"decision": 25, "carried": False, "app_bytes_generated": 500,
                                           "control_app_bytes": 50, "min_robot_knowledge": 0.8}},
                    "transport": {"app_bytes_generated": 900, "bytes_attempted": 1200.0},
                    "share": {"min_robot_knowledge": 0.9}}}
    if f1:
        sched = [[s_f, 2, "actuator_failed"], [s_f, 5, "actuator_failed"], [s_f, 9, "shutdown"]]
        if events == "auto":
            events = [{"step": s_f, "agent_index": a, "agent_id": f"a{a}", "kind": k.upper(), "cause": "scheduled"}
                      for _s, a, k in sched] if steps > s_f else []
        row.update(faults="f1", fault_spec={"s_f": s_f}, fault_spec_sha256="0" * 64, fault_schedule=sched, fault_events=events)
        if extra_cp:
            row["gen2"]["checkpoints"][str(s_f + 10)] = {"decision": s_f + 10, "carried": carried, "app_bytes_generated": 700,
                                                         "control_app_bytes": 70, "min_robot_knowledge": kf10}
    return row


def test_g5_f1_labels_and_kf10_checkpoint(g5, prereg):
    """F1 칸 라벨은 ``<조건>+f1``이고 지식 칸은 ``s_f + 10`` 시점 값을 읽는다. 일찍 끝난 에피소드의 이월 값(``carried``)도 같은 방식으로 읽는다."""
    st = g5.strata(prereg)
    assert st["G5F"]["conds"] == ["rate1e4+f1", "sub_ghz_lowrate+f1", "loss30+f1"] and st["G5F"]["kfield"] == "kf10"
    assert st["G5"]["conds"] == prereg["evaluation"]["conditions"] and st["G5"]["kfield"] == "k25"
    assert st["G5F"]["sup"] == ["rate1e4+f1", "sub_ghz_lowrate+f1"] and g5.f1_label("loss30") == "loss30+f1"
    # 원 행: 시점 s_f + 10 = 13의 최소 로봇 지식이 kf10이다(25의 값 0.8이 아니다)
    flat, bad = g5.flatten_row(raw_row(f1=True, s_f=3, kf10=0.42), "P5", "rate1e4+f1", "R1", "factory", f1=True)
    assert bad is None and flat["cond"] == "rate1e4+f1" and flat["kf10"] == 0.42 and flat["k25"] == 0.8
    assert flat["schedule"] == ((3, 2, "actuator_failed"), (3, 5, "actuator_failed"), (3, 9, "shutdown")) and flat["events_ok"] is True
    assert set(flat) == set(g5.table_keys())
    # 조건별 s_f 표: 같은 규칙으로 그 행의 s_f에서 읽는다
    flat, bad = g5.flatten_row(raw_row(f1=True, s_f=7, kf10=0.31), "P5", "loss30+f1", "R1", "factory", f1=True)
    assert bad is None and flat["kf10"] == 0.31
    # 이월: 결정 s_f에서 끝난 에피소드(결정 0~2만 실행, s_f = 3 미실행)도 값을 읽고 사건은 없어야 한다
    flat, bad = g5.flatten_row(raw_row(f1=True, s_f=3, kf10=0.2, carried=True, steps=3, d95=3), "P5", "rate1e4+f1", "R1", "factory", f1=True)
    assert bad is None and flat["kf10"] == 0.2 and flat["events_ok"] is True
    # 규칙을 어기면 거부한다
    assert "checkpoint 13 missing" in g5.flatten_row(raw_row(f1=True, extra_cp=False), "P5", "rate1e4+f1", "R1", "factory", f1=True)[1]
    cp_bad = raw_row(f1=True)
    cp_bad["gen2"]["checkpoints"]["13"]["decision"] = 25
    assert "checkpoint 13" in g5.flatten_row(cp_bad, "P5", "rate1e4+f1", "R1", "factory", f1=True)[1]
    cp_bad = raw_row(f1=True)
    cp_bad["gen2"]["checkpoints"]["13"]["carried"] = "no"
    assert g5.flatten_row(cp_bad, "P5", "rate1e4+f1", "R1", "factory", f1=True)[0] is None
    cp_bad = raw_row(f1=True, kf10=1.5)
    assert "not a finite number" in g5.flatten_row(cp_bad, "P5", "rate1e4+f1", "R1", "factory", f1=True)[1]
    assert g5.flatten_row(raw_row(f1=False), "P5", "rate1e4", "R1", "factory")[1] is None
    assert "fault keys" in g5.flatten_row(raw_row(f1=True), "P5", "rate1e4", "R1", "factory", f1=False)[1]
    assert g5.flatten_row(raw_row(f1=False), "P5", "rate1e4+f1", "R1", "factory", f1=True)[0] is None     # F1 키가 없다
    # 사건과 일정: 결정 s_f가 실행되었으면 같은 (로봇, 종류) 셋이 s_f에 있어야 한다
    for events in ([], [{"step": 3, "agent_index": 2, "agent_id": "a2", "kind": "ACTUATOR_FAILED", "cause": "scheduled"}]):
        flat, bad = g5.flatten_row(raw_row(f1=True, events=events), "P5", "rate1e4+f1", "R1", "factory", f1=True)
        assert bad is None and flat["events_ok"] is False
    ev = [{"step": 4, "agent_index": a, "agent_id": f"a{a}", "kind": k, "cause": "scheduled"}
          for a, k in ((2, "ACTUATOR_FAILED"), (5, "ACTUATOR_FAILED"), (9, "SHUTDOWN"))]
    assert g5.flatten_row(raw_row(f1=True, events=ev), "P5", "rate1e4+f1", "R1", "factory", f1=True)[0]["events_ok"] is False
    # 판정: 두 관문이 서로 다른 필드를 읽는다. P5의 kf10만 낮으면 G5F만 FAIL-KNOW, k25만 낮으면 G5만 FAIL-KNOW
    low_kf = run(g5, prereg, edit=lambda r: r.update(kf10=0.5) if (r["arm"] == "P5" and r["kf10"] is not None) else None)
    assert low_kf["gates"]["G5F"]["codes"] == ["FAIL-KNOW"] and low_kf["gates"]["G5"]["state"] == "PASS"
    keys = list(low_kf["gates"]["G5F"]["cells"]["knowledge"])
    assert all(k.split("|")[0] in st["G5F"]["conds"] for k in keys) and len(keys) == 54
    assert not any(v["pass"] for v in low_kf["gates"]["G5F"]["cells"]["knowledge"].values())
    low_25 = run(g5, prereg, edit=lambda r: r.update(k25=0.5) if (r["arm"] == "P5" and r["kf10"] is None) else None)
    assert low_25["gates"]["G5"]["codes"] == ["FAIL-KNOW"] and low_25["gates"]["G5F"]["state"] == "PASS"
    assert {k.split("|")[0] for k in low_25["gates"]["G5"]["cells"]["knowledge"]} == set(prereg["evaluation"]["conditions"])
    # 이월된 행(carried)도 같은 필드로 읽으므로 값이 낮으면 마찬가지로 지식 칸이 걸린다
    assert not any(k.endswith("+f1") for k in low_25["gates"]["G5"]["cells"]["no_harm"])


# ------------------------------------------------------------------------------------------------ 4. C2
def holm_by_hand(p, order, alpha=0.025):
    ranked = sorted(p, key=lambda k: (p[k], order.index(k)))
    m, rejected = len(ranked), []
    for j, k in enumerate(ranked, 1):
        if p[k] <= alpha / (m - j + 1):
            rejected.append(k)
        else:
            break
    return rejected


def test_g5_c2_p_and_holm(g5, prereg):
    """C2: p_c2 = (1 + #{R*_bytes >= 1.00}) / (B + 1)이 0.025 이하이면 지지, 개별 문장은 (S의 팔 수) x 2 칸의 Holm 가족(0.025)."""
    def edit(r):
        if r["arm"] == "MB":
            r["bapp"] = int(r["bapp"] * 0.5)                      # MB는 P5보다 적게 생성: 두 칸 모두 R >= 1 (p = 1)
        if r["arm"] == "KT" and r["cond"] == "sub_ghz_lowrate":
            r["bapp"] = int(r["bapp"] * 0.5)                      # KT는 한 칸에서만 P5보다 적게
        return r

    res = run(g5, prereg, edit=edit)
    g = res["gates"]["G5"]
    c2 = g["c2"]
    assert g["holm_family_size"] == 10 and len(c2["cells"]) == 10 and c2["gating"] is False
    table = make_table(g5, prereg, arms_of(S5), edit=edit, strata=("G5",))
    seen = {(r["arm"], r["cond"], r["policy"], r["map_id"], r["seed"]): r for r in table}
    idx = g5.g2().bootstrap_indices([f for _m, f in MAPS], b=B, seed=g5.SEED)
    data = g5.g4().Data(seen, MAPS, list(SEEDS), idx, B)
    p_by_key = {}
    for key, cell in c2["cells"].items():
        cond, base = key.split("|")
        point, draws = data.ratio(["P5"], [base], cond, POLS, "bapp")          # 에피소드 생성 바이트의 합의 비
        want = (1 + int(np.count_nonzero(draws >= 1.0))) / (B + 1)
        assert cell["p_c2"] == want and cell["point"] == point
        assert cell["supported"] == (want <= 0.025)
        p_by_key[key] = want
    assert c2["cells"]["rate1e4|MB"]["p_c2"] == 1.0 and not c2["cells"]["rate1e4|MB"]["supported"]
    assert c2["cells"]["rate1e4|MO"]["p_c2"] == pytest.approx(1 / (B + 1)) and c2["cells"]["rate1e4|MO"]["supported"]
    order = [f"{c}|{b}" for b in S5 for c in ("rate1e4", "sub_ghz_lowrate")]
    rejected = holm_by_hand(p_by_key, order)
    assert c2["holm_rejected"] == rejected and len(rejected) == 7        # p = 1 인 세 칸(MB 둘, KT sub_ghz)을 뺀 나머지
    # 개별 문장은 기준선의 두 칸이 모두 기각될 때만이다(KT는 한 칸만 기각, MB는 없음)
    assert c2["statements"] == ["MO", "KF", "IK"] and "KT" not in c2["statements"] and "MB" not in c2["statements"]
    assert c2["cells"]["sub_ghz_lowrate|KT"]["p_c2"] == 1.0 and c2["cells"]["rate1e4|KT"]["supported"]
    # 가족 크기는 S의 팔 수에 따른다: |S| = 7이면 14칸, Holm 문턱 0.025/14
    big = run(g5, prereg, S=("MB", "MO", "DC", "SH", "KF", "KT", "IK"), edit=edit)
    assert len(big["gates"]["G5"]["c2"]["cells"]) == 14
    # 판정 코드에는 영향이 없다(보조): 지지되지 않는 칸이 있어도 G5는 PASS
    assert g["state"] == "PASS" and "FAIL-BYTES" not in g["codes"]
    # F1에는 C2가 없다(기술 보고만)
    assert "c2" not in res["gates"]["G5F"] and "c3" in res["gates"]["G5F"]


# ------------------------------------------------------------------------------------------------ 5. C4
def test_g5_c4_two_cell_holm(g5, prereg, base_case):
    """C4(P5 대 H37)는 rate1e4와 sub_ghz_lowrate 두 칸만의 Holm 가족(0.025)으로 정하고 판정에는 영향이 없다."""
    c4 = base_case["gates"]["G5"]["c4"]
    assert list(c4["cells"]) == ["rate1e4", "sub_ghz_lowrate"] and c4["gating"] is False
    assert c4["holm_rejected"] == ["rate1e4", "sub_ghz_lowrate"] and c4["reduced_d95"] == {"rate1e4": True, "sub_ghz_lowrate": True}
    assert all(v["p_sup"] == pytest.approx(1 / (B + 1)) for v in c4["cells"].values())

    def equal_at_sub_ghz(r):                                       # sub_ghz_lowrate에서 P5 = H37(비 정확히 1.0)
        if r["arm"] == "P5" and r["cond"] == "sub_ghz_lowrate":
            h = int(round(0.90 * (300 + 20 * [m for m, _ in MAPS].index(r["map_id"]) + 7 * (r["seed"] - 10) + 11 * 3
                                  + (3 if r["policy"] == "R1+AB" else 0))))
            r["d95"] = h
        return r

    res = run(g5, prereg, edit=equal_at_sub_ghz)
    c4b = res["gates"]["G5"]["c4"]
    assert c4b["cells"]["sub_ghz_lowrate"]["point"] == 1.0 and c4b["cells"]["sub_ghz_lowrate"]["p_sup"] == 1.0
    assert c4b["holm_rejected"] == ["rate1e4"] and c4b["reduced_d95"] == {"rate1e4": True, "sub_ghz_lowrate": False}
    # 가족은 이 두 칸뿐이다: 두 p값에 직접 Holm을 적용한 결과와 같고 S 칸의 p값에 영향받지 않는다
    p = {k: v["p_sup"] for k, v in c4b["cells"].items()}
    assert c4b["holm_rejected"] == holm_by_hand(p, list(p)) == g5.g2().holm(p, list(p), 0.025)
    assert len(res["gates"]["G5"]["cells"]["superiority"]) == 10 and len(c4b["cells"]) == 2
    # P5가 H37과 같으면 무회귀는 통과하고(비 1.0은 악화가 아니다) G5는 PASS: C4는 판정이 아니다
    assert res["gates"]["G5"]["state"] == "PASS" and "FAIL-REG" not in res["gates"]["G5"]["codes"]
    # 두 칸 가족의 Holm: 한 p가 0.0125와 0.025 사이이면 다른 p가 0.0125 이하일 때만 기각된다(0.025 / 2, 0.025 / 1)
    assert g5.g2().holm({"a": 0.02, "b": 0.001}, ["a", "b"], 0.025) == ["b", "a"]
    assert g5.g2().holm({"a": 0.02, "b": 0.02}, ["a", "b"], 0.025) == []
    # F1의 P5 대 H37 비는 기술 값뿐이다
    assert set(res["gates"]["G5F"]["c3"]["descriptive_p5_over_h37"]) == {"rate1e4+f1", "sub_ghz_lowrate+f1"}


# ------------------------------------------------------------------------------------------------ 6. FAIL-REG
def test_g5_fail_reg_h37(g5, prereg, base_case):
    """H37 대비 무회귀 칸(21칸)이 FAIL-REG로 표시되고 H37에 대한 우월은 요구하지 않는다."""
    reg = base_case["gates"]["G5"]["cells"]["regression"]
    assert len(reg) == 21 and all(k.split("|")[1] == "H37" for k in reg)
    assert {k.rsplit("|", 1)[1] for k in reg} == {"R1", "R1+AB", "pooled"}
    # P5가 H37과 정확히 같으면(우월 아님) 통과한다
    same = run(g5, prereg, post=lambda t: copy_arm_values(t, "H37", "P5"))
    ratio = [v["point"] for v in same["gates"]["G5"]["cells"]["regression"].values()]
    assert ratio == [1.0] * 21 and same["gates"]["G5"]["state"] == "PASS" and same["gates"]["G5F"]["state"] == "PASS"
    assert same["gates"]["G5"]["codes"] == []                                   # 우월을 요구하지 않는다
    assert same["gates"]["G5"]["c4"]["reduced_d95"] == {"rate1e4": False, "sub_ghz_lowrate": False}   # C4는 지지되지 않을 뿐이다

    def slower_than_h37_at_loss30(r):                 # P5가 loss30의 R1에서 H37보다 11% 느리지만 기준선(1.05)보다는 빠르다
        if r["arm"] == "P5" and r["cond"] == "loss30" and r["policy"] == "R1":
            r["d95"] = int(round(r["d95"] / 0.80))
        return r

    bad = run(g5, prereg, edit=slower_than_h37_at_loss30)
    g = bad["gates"]["G5"]
    assert g["codes"] == ["FAIL-REG"] and g["state"] == "FAIL"
    failed = sorted(k for k, v in g["cells"]["regression"].items() if not v["pass"])
    assert "loss30|H37|R1" in failed and all(k.startswith("loss30|") for k in failed), failed
    assert g["first_line"] == "G5: FAIL (비교 집합 MB MO KF KT IK; FAIL-REG) [개발 세트(val_v2) 새 시드 비교]"
    assert bad["gates"]["G5F"]["state"] == "PASS"                      # F1 칸은 따로 판정한다
    # 코드는 사전등록 표시 순서로 나온다(FAIL-REG가 FAIL-KNOW보다 앞)
    mixed = run(g5, prereg, edit=lambda r: slower_than_h37_at_loss30(r) if not (r["arm"] == "P5" and r["kf10"] is None and r["cond"] != "loss30")
                else r.update(k25=0.5))
    codes = mixed["gates"]["G5"]["codes"]
    assert codes == ["FAIL-REG", "FAIL-KNOW"] == sorted(codes, key=g5.FAIL_ORDER.index)


# ------------------------------------------------------------------------------------------------ 7. 교환 완료율
def test_g5_exchange_skipped_for_new_baselines(g5, prereg, base_case):
    """교환 완료율은 MB, MO, DC, SH에만 적용되고 KF, KT, IK, H37은 건너뛰어 통과로 둔다."""
    g = base_case["gates"]["G5"]
    assert set(g["cells"]["exchange"]) == {"MB", "MO"} and "FAIL-XCHG" not in g["codes"]
    assert set(g["exchange_skipped"]) >= {"KF", "KT", "IK", "H37"} and not set(g["exchange_skipped"]) & {"MB", "MO"}
    table = make_table(g5, prereg, arms_of(S5))
    assert all(r["exchange"] is None for r in table if r["arm"] in ("KF", "KT", "IK", "H37", "P5", "CUR"))
    assert g["cells"]["exchange"]["MB"] == {"num": 9 * 60, "den": 10 * 60, "rate": 0.9, "pass": True,
                                            "per_policy": {"R1": {"num": 270, "den": 300}, "R1+AB": {"num": 270, "den": 300}}}
    # 분모 0 또는 0.50 미만이면 FAIL-XCHG, 그 기준선에는 개별 문장이 없다
    for value in ([0, 0], [4, 10], [0, 10]):
        res = run(g5, prereg, edit=lambda r, v=value: r.update(exchange=list(v)) if (r["arm"] == "MB" and r["cond"] == "rate1e4") else None)
        gg = res["gates"]["G5"]
        assert "FAIL-XCHG" in gg["codes"] and not gg["cells"]["exchange"]["MB"]["pass"] and "MB" not in gg["statements"]
        assert "MO" in gg["statements"]
    ok_half = run(g5, prereg, edit=lambda r: r.update(exchange=[5, 10]) if (r["arm"] == "MB" and r["cond"] == "rate1e4") else None)
    assert "FAIL-XCHG" not in ok_half["gates"]["G5"]["codes"]                # 정확히 0.50은 통과
    # 새 기준선의 교환 값은 읽지 않는다(없어도, 이상한 값이어도 판정에 영향이 없다)
    weird = run(g5, prereg, edit=lambda r: r.update(exchange=[99, 1]) if r["arm"] in ("KF", "KT", "IK") else None)
    assert "FAIL-XCHG" not in weird["gates"]["G5"]["codes"] and weird["gates"]["G5"]["state"] == "PASS"
    # 교환 완료율 형식이 틀리면 값 오류다(MB, MO, DC, SH의 rate1e4 행)
    bad = run(g5, prereg, edit=lambda r: r.update(exchange=[5, 3]) if (r["arm"] == "MO" and r["cond"] == "rate1e4") else None)
    assert "FAIL-VALUE" in bad["gates"]["G5"]["codes"] and bad["gates"]["G5"]["cells"] == {}
    # F1에서는 교환 완료율을 평가하지 않는다
    f1 = run(g5, prereg, edit=lambda r: r.update(exchange=[0, 10]) if (r["arm"] == "MB" and r["kf10"] is not None) else None)
    assert f1["gates"]["G5F"]["state"] == "PASS" and f1["gates"]["G5F"]["cells"]["exchange"] == {}


# ------------------------------------------------------------------------------------------------ 8. 첫 줄
def test_g5_first_line_lists_comparison_set(g5, prereg, base_case):
    """첫 줄이 비교 집합, 제외된 팔과 제외 사유, 실패 코드를 사전등록 형식으로 적는다."""
    ex = prereg["g5"]["first_line_examples"]
    assert g5.first_line("G5", "PASS", ["MB", "MO", "KF", "KT", "IK"], ["DC", "SH"]) == ex[0]
    assert g5.first_line("G5", "FAIL", ["MB", "MO", "DC", "SH", "KF", "KT", "IK"], (), ["FAIL-PERF", "FAIL-CENS"]) == ex[1]
    assert g5.first_line("G5F", "FAIL", ["MB", "KF"], ["SH"], ["FAIL-NEG"]) == (
        "G5F: FAIL (비교 집합 MB KF, SH 제외: 조정 실행 불가; FAIL-NEG) [개발 세트(val_v2) 새 시드 비교]")
    # 판정 결과의 첫 줄: DC와 SH가 빠진 비교 집합
    res = run(g5, prereg, excluded=("DC", "SH"))
    assert res["gates"]["G5"]["first_line"] == ex[0]
    assert res["gates"]["G5F"]["first_line"] == ex[0].replace("G5:", "G5F:", 1)
    assert res["gates"]["G5"]["excluded"] == ["DC", "SH"] and res["gates"]["G5"]["general_statement_allowed"] is False
    # 모두 들어오면 제외 문구가 없고 일반 문장이 허용된다(통과일 때)
    full = run(g5, prereg, S=("MB", "MO", "DC", "SH", "KF", "KT", "IK"))
    assert full["gates"]["G5"]["first_line"] == "G5: PASS (비교 집합 MB MO DC SH KF KT IK) [개발 세트(val_v2) 새 시드 비교]"
    assert full["gates"]["G5"]["general_statement_allowed"] is True and base_case["gates"]["G5"]["general_statement_allowed"] is True
    # S는 표준 순서로 적고(입력 순서와 무관), 제외 사유 문구는 바꿀 수 있다
    shuffled = g5.decide(make_table(g5, prereg, arms_of(["IK", "MB", "KF", "MO", "KT"])), MAPS, prereg, S=["IK", "MB", "KF", "MO", "KT"],
                         b=200, excluded=("DC",), exclusion_reason="다른 사유")
    assert shuffled["gates"]["G5"]["first_line"] == "G5: PASS (비교 집합 MB MO KF KT IK, DC 제외: 다른 사유) [개발 세트(val_v2) 새 시드 비교]"
    # 필수 팔이 비교 집합에 없으면 동결 불일치다
    missing = g5.decide(make_table(g5, prereg, arms_of(["MB", "MO", "KF", "KT"])), MAPS, prereg, S=["MB", "MO", "KF", "KT"], b=200)
    assert "FAIL-FREEZE" in missing["gates"]["G5"]["codes"] and missing["gates"]["G5"]["cells"] == {}
    # 실패 코드가 있으면 코드를 세미콜론 뒤에 표시 순서로 적는다
    bad = run(g5, prereg, edit=lambda r: r.update(censored=True, d95=1200) if (r["arm"] == "KF" and r["map_id"] != "office_02") else None)
    line = bad["gates"]["G5"]["first_line"]
    assert re.fullmatch(r"G5: FAIL \(비교 집합 MB MO KF KT IK; (FAIL-[A-Z]+ ?)+\) \[개발 세트\(val_v2\) 새 시드 비교\]", line), line
    codes = line.split("; ")[1].split(")")[0].split()
    assert codes == sorted(codes, key=g5.FAIL_ORDER.index) and "FAIL-BCENS" in codes


# ------------------------------------------------------------------------------------------------ 10. 무익 검사
def episodes(cur, factor, maps=6, conds=None):
    conds = conds or ["rate1e4", "rate1e5", "loss30", "sub_ghz_lowrate", "cluttered_degraded", "wifi24_office", "wifi5_office"]
    return {(c, f"m{m}", s): {"d95": int(round(factor(c, m, s) * cur(c, m, s)))} for c in conds for m in range(maps) for s in (0, 1)}


def test_g5_futility_rules(g5):
    """(i) sub_ghz_lowrate의 d_m 평균(z(P5) - z(H37))이 0 이상이거나 (ii) 포함된 기준선별 두 목표 조건의 Delta가 +0.05 이상이면 FAIL-FUTILE."""
    cur = lambda c, m, s: 1000                                      # CUR D95는 어디서나 1000이라 z = D95 / 1000(정수 값이 정확하다)
    ref = episodes(cur, lambda c, m, s: 1.0)
    p5 = episodes(cur, lambda c, m, s: 0.90)                        # z(P5) = 0.90
    h37 = episodes(cur, lambda c, m, s: 0.95)                       # z(H37) = 0.95
    kf = episodes(cur, lambda c, m, s: 0.92)
    mb = episodes(cur, lambda c, m, s: 0.88)                        # P5가 MB보다 0.02 느리다(Delta = +0.02)
    base = {"P5": p5, "H37": h37, "KF": kf, "MB": mb}
    ok = g5.futility_check(base, ref, ref, ["KF", "MB"])
    assert ok["status"] == "PASS" and not ok["rule_i"]["futile"] and ok["rule_i"]["mean"] == pytest.approx(-0.05)
    assert ok["rule_i"]["condition"] == "sub_ghz_lowrate" and len(ok["rule_i"]["map_diffs"]) == 6
    assert set(ok["futility_deltas"]) == {f"{b}|{c}" for b in ("KF", "MB") for c in ("rate1e4", "sub_ghz_lowrate")}
    assert ok["futility_deltas"]["KF|rate1e4"] == pytest.approx(-0.02) and ok["futility_deltas"]["MB|sub_ghz_lowrate"] == pytest.approx(0.02)
    # (i): P5가 H37과 같거나 느리면(평균 d_m >= 0) FAIL-FUTILE. 같은 값도 걸린다
    for z_p5, futile in ((0.95, True), (0.96, True), (0.949, False)):
        res = g5.futility_check(dict(base, P5=episodes(cur, lambda c, m, s, f=z_p5: f)), ref, ref, ["KF"])
        assert res["rule_i"]["futile"] is futile and not res["rule_ii"]["futile"], z_p5
        assert res["status"] == ("FAIL-FUTILE" if futile else "PASS")
    # (i)는 sub_ghz_lowrate만 본다: 다른 조건에서 P5가 H37보다 느려도 걸리지 않는다
    other = dict(base, P5=episodes(cur, lambda c, m, s: 0.99 if c != "sub_ghz_lowrate" else 0.90))
    assert g5.futility_check(other, ref, ref, ["KF"])["rule_i"]["futile"] is False
    # (i)는 지도별 평균의 평균: 한 지도만 크게 느려도 평균이 0 미만이면 통과(지도 6장 평균 -0.05 + 0.30 / 6 = 0)가 아닌 경우
    mixed = dict(base, P5=episodes(cur, lambda c, m, s: 1.10 if (m == 0 and c == "sub_ghz_lowrate") else 0.90))
    r = g5.futility_check(mixed, ref, ref, ["KF"])["rule_i"]
    assert r["mean"] == pytest.approx((0.15 - 5 * 0.05) / 6) and r["futile"] is False
    # (ii): Delta = z(P5) - z(X)의 지도 평균이 +0.05 이상이면 FAIL-FUTILE
    edge = g5.futility_check(dict(base, KF=episodes(cur, lambda c, m, s: 0.84)), ref, ref, ["KF"])
    assert edge["status"] == "FAIL-FUTILE" and edge["rule_ii"]["futile_cells"] == ["KF|rate1e4", "KF|sub_ghz_lowrate"]
    assert edge["rule_ii"]["deltas"]["KF|rate1e4"] == pytest.approx(0.06) and edge["rule_i"]["futile"] is False
    near = g5.futility_check(dict(base, KF=episodes(cur, lambda c, m, s: 0.855)), ref, ref, ["KF"])
    assert near["status"] == "PASS" and near["rule_ii"]["deltas"]["KF|rate1e4"] == pytest.approx(0.045)
    # 경계: +0.05는 걸린다(>=). 부동소수 오차가 없는 값(2의 거듭제곱 분모)으로 확인한다
    ref2 = episodes(lambda c, m, s: 1024, lambda c, m, s: 1.0)
    p5b = {k: {"d95": 960} for k in ref2}                              # z = 0.9375
    x_at = {k: {"d95": 896} for k in ref2}                              # z = 0.875, Delta = 0.0625
    x_below = {k: {"d95": 897} for k in ref2}
    assert g5.futility_ii(p5b, {"X": x_at}, ref2, limit=0.0625)["futile"] is True
    assert g5.futility_ii(p5b, {"X": x_below}, ref2, limit=0.0625)["futile"] is False
    # 포함되지 않은 기준선(DC, SH가 제외됨)은 검사에 들지 않는다. 한 조건만 걸려도 걸린다
    one_cond = episodes(cur, lambda c, m, s: 0.80 if c == "sub_ghz_lowrate" else 0.95)
    res = g5.futility_check(dict(base, SH=one_cond), ref, ref, ["KF", "MB"])
    assert res["status"] == "PASS" and "SH|rate1e4" not in res["futility_deltas"]
    res = g5.futility_check(dict(base, SH=one_cond), ref, ref, ["KF", "MB", "SH"])
    assert res["status"] == "FAIL-FUTILE" and res["rule_ii"]["futile_cells"] == ["SH|sub_ghz_lowrate"]
    assert res["futility_deltas"]["SH|rate1e4"] == pytest.approx(-0.05) and res["futility_deltas"]["SH|sub_ghz_lowrate"] == pytest.approx(0.10)
    # 검열 값은 1200으로 센다: D95 1500은 1200으로 세어 z = 1.2
    cens = dict(base, P5=episodes(cur, lambda c, m, s: 1.5))
    assert g5.futility_check(cens, ref, ref, ["KF"])["rule_i"]["mean"] == pytest.approx(1.2 - 0.95)
    assert g5.DELTA_LIMIT == 0.05 and ok["rule_ii"]["limit"] == 0.05


def test_g5_futility_cur_rows_match_s4(g5):
    """무익 검사 (ii)가 S4와 S5의 CUR 조정 행 D95를 (지도, 시드, 조건) 키별로 대조하고 하나라도 다르면 FAIL-DATA로 멈춘다."""
    conds = ["rate1e4", "rate1e5", "loss30", "sub_ghz_lowrate", "cluttered_degraded", "wifi24_office", "wifi5_office"]
    keys = [(c, f"m{m}", s) for c in conds for m in range(6) for s in (0, 1)]
    assert len(keys) == 84 == g5.TUNING_EPISODES
    s4 = {k: {"d95": 100 + 3 * i, "censored": False, "extra": object()} for i, k in enumerate(keys)}
    s5 = {k: {"d95": 100 + 3 * i, "censored": True} for i, k in enumerate(keys)}      # D95만 대조한다(다른 필드는 읽지 않는다)
    res = g5.cur_identity(s4, s5)
    assert res["ok"] and res["code"] is None and res["n_s4"] == res["n_s5"] == 84 and res["problems"] == []
    # 한 키의 D95가 다르면 FAIL-DATA
    s5b = copy.deepcopy({k: {"d95": v["d95"]} for k, v in s5.items()})
    s5b[keys[17]]["d95"] += 1
    bad = g5.cur_identity(s4, s5b)
    assert not bad["ok"] and bad["code"] == "FAIL-DATA" and "1 CUR D95 values differ" in bad["problems"][0]
    # 키 집합이 다르면(같은 개수) FAIL-DATA
    s5c = {k: dict(v) for k, v in s5.items()}
    s5c[("rate1e4", "m99", 0)] = s5c.pop(keys[0])
    bad = g5.cur_identity(s4, s5c)
    assert not bad["ok"] and any("key sets differ" in p for p in bad["problems"])
    # 두 쪽이 같아도 84개가 아니면 FAIL-DATA
    small4, small5 = dict(list(s4.items())[:83]), dict(list(s5.items())[:83])
    bad = g5.cur_identity(small4, small5)
    assert not bad["ok"] and bad["problems"] == ["CUR tuning episodes are 83 (S4) and 83 (S5), not 84"]
    extra5 = dict(s5)
    extra5[("rate1e4", "m7", 0)] = {"d95": 5}
    assert not g5.cur_identity(s4, extra5)["ok"]
    # 무익 검사는 동일성 검사에서 멈춘다: FAIL-DATA, 규칙 (i)와 (ii)를 계산하지 않고 Delta 기록도 없다
    cur = lambda c, m, s: 200
    ref = episodes(cur, lambda c, m, s: 1.0)
    eps = {"P5": episodes(cur, lambda c, m, s: 0.9), "H37": episodes(cur, lambda c, m, s: 0.95), "KF": episodes(cur, lambda c, m, s: 0.9)}
    ref_diff = dict(ref)
    ref_diff[("rate1e4", "m0", 0)] = {"d95": 201}
    stopped = g5.futility_check(eps, ref, ref_diff, ["KF"])
    assert stopped["status"] == "FAIL-DATA" and stopped["rule_i"] is None and stopped["rule_ii"] is None
    assert stopped["futility_deltas"] is None and not stopped["identity"]["ok"]
    assert g5.futility_check(eps, ref, ref, ["KF"])["status"] == "PASS"


# ------------------------------------------------------------------------------------------------ 11. G5F 상대 검열
def test_g5f_relative_censoring_and_nongating_bcens(g5, prereg):
    """G5F의 검열 칸은 c_P5 <= c_비교 + 0.02만 쓰고 절대 상한 0.05를 쓰지 않는다. F1 기준선 검열은 FAIL-BCENS를 내지 않고 결과를 바꾸지
    않으며, 같은 입력에서 기준선별 C3 문장 자격만 갈린다."""
    ordinal = {(m, s): i * 5 + (s - 10) for i, (m, _f) in enumerate(MAPS) for s in SEEDS}

    def censor(r, kf_rate=0.5):
        j = ordinal[(r["map_id"], r["seed"])]
        rate_arm = kf_rate if r["arm"] == "KF" else 0.1               # KF 50%(15/30), 그 밖의 팔은 10%(3/30)
        hit = (j % 2 == 0) if rate_arm == 0.5 else (j < 3)
        if hit:
            r["censored"], r["d95"] = True, 1200
        return r

    res = run(g5, prereg, edit=censor)
    g5g, g5f = res["gates"]["G5"], res["gates"]["G5F"]
    # F0: 절대 상한 min(c + 0.02, 0.05) = 0.05라 c_P5 = 0.1이면 걸리고 KF의 기준선 검열 0.5는 FAIL-BCENS
    assert {"FAIL-CENS", "FAIL-BCENS"} <= set(g5g["codes"]) and not g5g["cells"]["censoring"]["rate1e4|MB|R1"]["pass"]
    assert g5g["cells"]["censoring"]["rate1e4|MB|R1"]["c_P5"] == pytest.approx(0.1)
    # F1: 같은 비율이 c_P5 <= c_비교 + 0.02(0.1 <= 0.12)로 통과하고 FAIL-BCENS와 FAIL-CENS가 모두 없다
    cens = g5f["cells"]["censoring"]
    assert len(cens) == 36 and all(v["pass"] for v in cens.values()), [k for k, v in cens.items() if not v["pass"]]
    assert cens["rate1e4+f1|MB|R1"]["c_B"] == pytest.approx(0.1) and cens["rate1e4+f1|KF|R1"]["c_B"] == pytest.approx(0.5)
    assert "FAIL-BCENS" not in g5f["codes"] and "FAIL-CENS" not in g5f["codes"]
    bc = g5f["cells"]["baseline_censoring"]
    assert len(bc) == 30 and not bc["rate1e4+f1|KF|R1"]["pass"] and bc["rate1e4+f1|MB|R1"]["pass"]       # 기록은 하되 판정 코드가 아니다
    # 기준선 검열이 높은 입력에서도 G5F의 결과는 낮은 입력의 결과와 같다(기준선 검열 칸은 판정에 쓰이지 않는다)
    low = run(g5, prereg, edit=lambda r: censor(r, kf_rate=0.1))
    assert low["gates"]["G5F"]["state"] == g5f["state"] == "PASS" and low["gates"]["G5F"]["codes"] == g5f["codes"] == []
    assert "FAIL-BCENS" not in low["gates"]["G5"]["codes"]
    # C3 문장 자격: 두 목표 F1 조건 모두 정책별 c_B <= 0.25
    c3 = g5f["c3"]["bases"]
    assert c3["KF"]["eligible"] is False and c3["MB"]["eligible"] is True and c3["IK"]["eligible"] is True
    assert c3["KF"]["per_policy"] == {"R1": False, "R1+AB": False} and c3["MB"]["per_policy"] == {"R1": True, "R1+AB": True}
    assert set(c3["KF"]["c_B"]) == {f"{c}|{p}" for c in ("rate1e4+f1", "sub_ghz_lowrate+f1") for p in POLS}
    assert g5f["c3"]["reference_rates"]["rate1e4+f1|R1"]["CUR"] == pytest.approx(0.1)     # P5와 CUR의 F1 검열률도 적는다
    assert g5f["c3"]["reference_rates"]["rate1e4+f1|R1"]["P5"] == pytest.approx(0.1) and g5f["c3"]["gating"] is False
    # 한 조건(sub_ghz_lowrate+f1)에서만 높아도 자격이 없다
    one = run(g5, prereg, edit=lambda r: (r.update(censored=True, d95=1200) if (r["arm"] == "IK" and r["cond"] == "sub_ghz_lowrate+f1"
                                                                         and ordinal[(r["map_id"], r["seed"])] < 9) else None))
    assert one["gates"]["G5F"]["c3"]["bases"]["IK"]["eligible"] is False and one["gates"]["G5F"]["c3"]["bases"]["KT"]["eligible"] is True
    assert "FAIL-BCENS" not in one["gates"]["G5F"]["codes"]
    # 코드 표에서 G5F에는 FAIL-BCENS와 FAIL-XCHG가 없다
    assert not set(g5f["codes"]) & set(g5.NOT_AT_F1)


# ------------------------------------------------------------------------------------------------ 12. F1 일정의 팔 사이 동일성
def test_g5_check_same_schedule_across_arms(g5, prereg, base_case):
    """같은 (조건, 지도, 시드)의 ``fault_schedule``이 모든 팔과 정책에서 같아야 한다. 다르면 FAIL-DATA, 사건이 일정과 맞지 않아도 FAIL-DATA."""
    assert base_case["gates"]["G5F"]["state"] == "PASS" and not base_case["errors"]

    def other_schedule(r):
        if r["arm"] == "KF" and r["cond"] == "loss30+f1" and r["map_id"] == "office_01" and r["seed"] == 12 and r["policy"] == "R1":
            r["schedule"] = ((4, 0, "actuator_failed"), (4, 1, "actuator_failed"), (4, 2, "shutdown"))
        return r

    res = run(g5, prereg, edit=other_schedule)
    assert "FAIL-DATA" in res["gates"]["G5F"]["codes"] and res["gates"]["G5F"]["cells"] == {}
    assert any("fault schedules differ across arms" in e and "loss30+f1" in e and "office_01" in e and "12" in e for e in res["errors"])
    assert res["gates"]["G5"]["state"] == "PASS"                      # F0 칸은 따로 판정한다
    # 정책 사이에서 다른 경우도 같다(일정은 지도, 시드, 팀 크기로만 정해진다)
    pol = run(g5, prereg, edit=lambda r: r.update(schedule=((4, 3, "actuator_failed"), (4, 4, "actuator_failed"), (4, 5, "shutdown")))
              if (r["cond"] == "rate1e4+f1" and r["policy"] == "R1+AB" and r["map_id"] == "factory_01" and r["seed"] == 10) else None)
    assert "FAIL-DATA" in pol["gates"]["G5F"]["codes"]
    # 일정이 모든 팔에서 바뀌어도(같은 값) 일치성은 유지된다: 사건이 일정과 같다면 통과
    shifted = run(g5, prereg, edit=lambda r: r.update(schedule=((9, 1, "actuator_failed"), (9, 2, "actuator_failed"), (9, 3, "shutdown")))
                  if r["schedule"] is not None else None)
    assert shifted["gates"]["G5F"]["state"] == "PASS"
    # 사건이 일정과 다르면(events_ok 거짓) FAIL-DATA
    ev = run(g5, prereg, edit=lambda r: r.update(events_ok=False) if (r["arm"] == "IK" and r["cond"] == "rate1e4+f1" and r["seed"] == 11) else None)
    assert "FAIL-DATA" in ev["gates"]["G5F"]["codes"] and any("fault_events do not match" in e for e in ev["errors"])
    # F0 행이 F1 필드를 가지면 값 오류
    f0 = run(g5, prereg, edit=lambda r: r.update(kf10=0.5) if (r["arm"] == "MB" and r["cond"] == "loss30") else None)
    assert "FAIL-VALUE" in f0["gates"]["G5"]["codes"] and f0["gates"]["G5F"]["state"] == "PASS"
    # F1 행에 일정이 없으면 FAIL-DATA
    miss = run(g5, prereg, edit=lambda r: r.update(schedule=None) if (r["arm"] == "P5" and r["cond"] == "loss30+f1" and r["seed"] == 13) else None)
    assert "FAIL-DATA" in miss["gates"]["G5F"]["codes"]
    # 행 하나가 없으면 해당 관문만 FAIL-DATA, 키가 겹치면 FAIL-KEYS
    table = make_table(g5, prereg, arms_of(S5))
    short = g5.decide([r for r in table if not (r["arm"] == "KT" and r["cond"] == "sub_ghz_lowrate+f1" and r["seed"] == 14)], MAPS, prereg,
                      S=S5, b=200)
    assert short["gates"]["G5F"]["codes"] == ["FAIL-DATA"] and short["gates"]["G5"]["state"] == "PASS"
    dup = g5.decide(table + [dict(table[0])], MAPS, prereg, S=S5, b=200)
    assert "FAIL-KEYS" in dup["gates"]["G5"]["codes"] and dup["gates"]["G5F"]["state"] == "PASS"
    unknown = g5.decide(table + [dict(table[0], arm="DC")], MAPS, prereg, S=S5, b=200)
    assert "FAIL-KEYS" in unknown["gates"]["G5"]["codes"]


# ------------------------------------------------------------------------------------------------ 14. 규칙 커밋 가린 해시
def test_g5_rules_commit_masked_hash(g5, prereg):
    """평가 동결 때 사양 JSON의 가린 해시를 규칙 커밋의 사양 JSON과 대조한다. 채우는 칸, phase, 개정 이력, phase2_freeze만 바뀌면
    통과하고 판정 문턱, 규칙 문장, freeze_mask 자체가 바뀌면 FAIL-FREEZE."""
    reference = copy.deepcopy(prereg)
    ok = g5.freeze_check(prereg, reference)
    assert ok["ok"] and ok["code"] is None and ok["hash"] == ok["reference_hash"] and ok["unresolved"] == []
    assert re.fullmatch(r"[0-9a-f]{64}", ok["hash"]) and ok["commit"] == prereg["phase2_freeze"]["rules_commit"]["commit"]
    paths = reference["freeze_mask"]["masked_paths"]
    assert "phase2_freeze" in paths and "freeze_mask" not in paths and len(paths) == 23

    def filled():
        cur = copy.deepcopy(prereg)
        cur["phase"] = 2
        cur["status"] = "frozen"
        cur["version"] = "v0.2.2"
        cur["arms"]["DC"]["include"] = True
        cur["arms"]["DC"]["setting"] = {"x": 1}
        cur["arms"]["SH"]["include"] = False
        cur["arms"]["MB"]["setting"] = {"y": 2}
        cur["f1"]["s_f_rule"]["s_f"] = 18
        cur["f1"]["s_f_rule"]["s_f_per_condition"] = {"loss30": 12}
        cur["f1"]["schedule_table"]["numpy_version"] = "2.4.6"
        cur["f1"]["schedule_table"]["entries"] = {"m|10": [[18, 1, "actuator_failed"]]}
        cur["downscale"]["result"] = {"policies": ["R1+AB"], "ik_b_included": True}
        cur["change_log"].append({"version": "v0.2.2", "date": "2026-12-16", "change": "filled"})
        cur["unverified"] = ["changed"]
        cur["phase2_freeze"] = {"status": "frozen", "selected": {"status": "SELECTED"}}
        for item in cur["decisions"]["items"]:
            if item["item"] == "sealed test set confirmation evaluation":
                item.update(status="decided", decided_value="none", decided_date="2026-12-16")
        return cur

    res = g5.freeze_check(filled(), reference)
    assert res["ok"] and res["hash"] == ok["hash"] and res["unresolved"] == []
    # 규칙 필드가 바뀌면 FAIL-FREEZE
    def changed(mutate):
        cur = copy.deepcopy(prereg)
        mutate(cur)
        return g5.freeze_check(cur, reference)

    for mutate in (lambda c: c["statistics"].update(alpha=0.05),
                   lambda c: c["g5"]["no_harm_vs_S"].update(rule="p_ni(1.10) <= 0.025"),
                   lambda c: c["g5"]["superiority"].update(conditions=["rate1e4"]),
                   lambda c: c["evaluation"].update(seeds=[10, 11, 12, 13, 15]),
                   lambda c: c["futility"]["rule_ii_baseline_gap"].update(threshold=0.10),
                   lambda c: c["downscale"].update(rule_1="never reduce"),
                   lambda c: c["g5f"]["censoring"].update(rule="c_P5 <= 0.05"),
                   lambda c: c["freeze_mask"]["masked_paths"].append("g5.superiority.rule"),
                   lambda c: c["freeze_mask"]["masked_paths"].remove("downscale.result"),
                   lambda c: c["freeze_mask"].update(when="anytime"),
                   lambda c: c.pop("freeze_mask"),
                   lambda c: c["arms"]["P5"].update(role="changed"),
                   lambda c: c["decisions"]["items"][0].update(decision="P5 is something else")):
        r = changed(mutate)
        assert not r["ok"] and r["code"] == "FAIL-FREEZE" and r["hash"] != r["reference_hash"], mutate
    # 가린 목록은 규칙 커밋의 것을 두 쪽에 쓴다: 현재 쪽 목록을 바꿔도 가려지는 칸이 늘지 않는다
    cur = copy.deepcopy(prereg)
    cur["freeze_mask"]["masked_paths"] = list(paths) + ["g5.superiority.rule"]
    cur["g5"]["superiority"]["rule"] = "weaker"
    assert not g5.freeze_check(cur, reference)["ok"]
    # 규칙 커밋 JSON에 가릴 칸 목록이 없으면 대조할 수 없다
    nomask = copy.deepcopy(reference)
    nomask.pop("freeze_mask")
    assert not g5.freeze_check(prereg, nomask)["ok"]
    # 해석: 점 문법과 [item=이름] 선택자, 없는 부모는 건너뛴다, 없는 마지막 키는 만든다
    doc = {"a": {"b": 1}, "items": [{"item": "x y", "status": "s", "z": 1}, {"item": "other", "status": "t"}]}
    masked, unresolved = g5.mask_paths(doc, ["a.b", "a.c", "items[item=x y].status", "items[item=missing].status", "nope.deeper"])
    assert masked == {"a": {"b": None, "c": None}, "items": [{"item": "x y", "status": None, "z": 1}, {"item": "other", "status": "t"}]}
    assert unresolved == ["items[item=missing].status", "nope.deeper"]
    assert doc["a"] == {"b": 1}                                              # 원본은 바뀌지 않는다
    h1, _ = g5.masked_hash({"b": 1, "a": 2}, [])
    h2, _ = g5.masked_hash({"a": 2, "b": 1}, [])
    assert h1 == h2                                                          # 키 순서와 무관
    # 규칙 커밋은 phase2_freeze.rules_commit.commit에서 읽는다(대조 파일이 없으면 읽는 함수를 부른다)
    called = []
    res = g5.freeze_check(prereg, None, loader=lambda c: called.append(c) or copy.deepcopy(prereg))
    assert called == [prereg["phase2_freeze"]["rules_commit"]["commit"]] and res["ok"]
    cur = copy.deepcopy(prereg)
    cur["phase2_freeze"].pop("rules_commit")
    missing = g5.freeze_check(cur, None, loader=lambda c: reference)
    assert not missing["ok"] and missing["code"] == "FAIL-FREEZE"
