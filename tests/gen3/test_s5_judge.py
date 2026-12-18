"""S5 판정기(``scripts/gen3/analysis/g5_decide.py``, 명세 6.4절 시험 목록). 합성 판정 행과 합성 조정 에피소드만 쓴다(평가와 조정 결과 행,
봉인 지도를 열지 않는다)."""
import copy
import importlib.util
import json
import re
import subprocess
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "scripts" / "gen3" / "analysis" / "g5_decide.py"
PREREG_RELPATH = "docs/research/proposal/20261215_s5_prereg.json"
#: 조정 동결 직전 커밋. 이 시험들은 이 커밋의 사양 JSON(위상 0, F1 동결 칸이 안내 문구)을 출발점으로 쓴다.
PRE_TUNE_FREEZE_COMMIT = "39f93a380b999fd00dc171983cc8e89f03efcb66"

MAPS = [("factory_01", "factory"), ("factory_02", "factory"), ("logistics_01", "logistics"), ("logistics_02", "logistics"),
        ("office_01", "office"), ("office_02", "office")]
SEEDS = (10, 11, 12, 13, 14)
POLS = ("R1", "R1+AB")
S5 = ["MB", "MO", "KF", "KT", "IK"]
FACTOR = {"P5": 0.80, "H37": 0.90, "CUR": 1.00, "IK-B": 0.85}            # 그 밖의 팔은 1.05
BYTES = {"P5": 800, "H37": 900, "IK-B": 850}                              # 그 밖의 팔은 1000
EXCHANGE = ("MB", "MO", "DC", "SH")
ORDINAL = {(m, s): i * 5 + (s - 10) for i, (m, _f) in enumerate(MAPS) for s in SEEDS}   # 지도 x 시드의 0~29 번호
B = 1000                                                                 # p 하한 1/1001, Holm 가족 14칸(0.025/14)까지 기각 가능


@pytest.fixture(scope="module")
def g5():
    spec = importlib.util.spec_from_file_location("g5_decide_under_test", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def prereg():
    """조정 동결 전 사양 JSON(:data:`PRE_TUNE_FREEZE_COMMIT`, ``git show``로 읽기만 한다). 작업 사본은 2026-12-18 조정 동결로 위상 1이
    되고 F1 일정표가 채워져, 위상 0과 빈 일정표를 가정한 시험 두 개가 깨졌다. 그 커밋을 못 읽으면 건너뛴다."""
    try:
        res = subprocess.run(["git", "show", f"{PRE_TUNE_FREEZE_COMMIT}:{PREREG_RELPATH}"], cwd=str(ROOT),
                             capture_output=True, check=True)
    except (subprocess.CalledProcessError, OSError) as exc:
        pytest.skip(f"the commit {PRE_TUNE_FREEZE_COMMIT[:7]} is not readable here ({exc})")
    return json.loads(res.stdout.decode("utf-8"))


def schedule_of(map_id, seed, s_f=4, n=16):
    """사전등록 ``f1.schedule_rule``의 일정(시험 안에서 따로 구현): 판정기는 동결 일정표를 이 규칙과 대조한다."""
    import hashlib
    digest = hashlib.sha256(f"s5-f1|v1|{map_id}|{seed}|{n}".encode("utf-8")).digest()
    r = np.random.default_rng(int.from_bytes(digest[:8], "big")).choice(n, size=3, replace=False)
    return ((s_f, int(r[0]), "actuator_failed"), (s_f, int(r[1]), "actuator_failed"), (s_f, int(r[2]), "shutdown"))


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
                                 "kf10": 0.7 if f1 else None, "schedule": schedule_of(m, s) if f1 else None, "events_ok": True,
                                 "carried": False if f1 else None}
                            if edit is not None:
                                r = edit(r) or r
                            rows.append(r)
    return rows


def arms_of(S):
    return ["P5", "H37", "CUR"] + list(S)


def s4_record_for(S):
    """S4 조정 기록의 합성 사본: MB와 MO는 항상 선택, DC와 SH는 ``S``에 있을 때만 ``SELECTED``. 평가 지도는 시험용 6장."""
    lit = {a: {"status": "SELECTED" if (a in ("MB", "MO") or a in S) else "FAIL-INFEAS"} for a in ("MB", "MO", "DC", "SH")}
    return {"phase2_freeze": {"selected": {"literature": lit}},
            "evaluation": {"maps": {"ids": [m for m, _f in MAPS], "sha256": {m: f"{i:064x}" for i, (m, _f) in enumerate(MAPS)}}}}


def resolved(prereg, S):
    """``arms.DC.include``와 ``arms.SH.include``를 ``S``에 맞게 채운 사전등록 사본(동결 전 사양은 안내 문구다)."""
    p = copy.deepcopy(prereg)
    for arm in ("DC", "SH"):
        p["arms"][arm]["include"] = arm in S
    return p


def dec(g5, prereg, table, S, **kw):
    """비교 집합 ``S``와 맞는 사전등록 사본과 S4 기록으로 :func:`decide`를 부른다(``S``와 ``excluded``는 도출값과 같게 넘긴다)."""
    kw.setdefault("s4_record", s4_record_for(S))
    return g5.decide(table, MAPS, resolved(prereg, S), S=list(S), **kw)


def run(g5, prereg, S=tuple(S5), edit=None, b=B, policies=POLS, post=None, **kw):
    table = make_table(g5, prereg, arms_of(S), policies=policies, edit=edit)
    if post is not None:
        post(table)
    return dec(g5, prereg, table, S, policies=policies, b=b, **kw)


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


def frozen_f1(prereg, *, s_f=3, per=None, entries=None, n_robots=None):
    """동결된 F1 값(단일 ``s_f`` 또는 조건별 표, 채웠을 때만 일정 표 ``entries``, 로봇 수)을 채운 사전등록 사본."""
    p = copy.deepcopy(prereg)
    p["f1"]["s_f_rule"]["s_f"] = s_f
    p["f1"]["s_f_rule"]["s_f_per_condition"] = per
    if entries is not None:
        p["f1"]["schedule_table"]["entries"] = entries
    if n_robots is not None:
        p["common"]["n_robots"] = n_robots
    return p


def flat_f1(g5, row, prereg_, cond="rate1e4+f1"):
    return g5.flatten_row(row, "P5", cond, "R1", "factory", f1=True, prereg=prereg_)


def test_g5_f1_row_matches_frozen_s_f_and_schedule(g5, prereg):
    """F1 행은 동결된 ``s_f``(단일 값 또는 조건별 표), 동결 일정 표, 로봇 번호 범위와 대조된다. 이월 표지는 판정 행에 남고 F0 행은 None이다.
    사전등록을 주지 않으면 이 대조는 하지 않는다."""
    # 단일 s_f: 같으면 통과하고 다르면 거부한다
    p = frozen_f1(prereg, s_f=3)
    flat, bad = flat_f1(g5, raw_row(f1=True, s_f=3), p)
    assert bad is None and flat["kf10"] == 0.42 and flat["carried"] is False and flat["schedule"][0][0] == 3
    flat, bad = flat_f1(g5, raw_row(f1=True, s_f=3, carried=True), p)
    assert bad is None and flat["carried"] is True
    assert flat_f1(g5, raw_row(f1=True, s_f=3), frozen_f1(prereg, s_f=4))[1] == "fault_spec.s_f 3 differs from the frozen s_f 4"
    assert "differs from the frozen s_f 3" in flat_f1(g5, raw_row(f1=True, s_f=7), p)[1]
    assert g5.flatten_row(raw_row(f1=False), "P5", "rate1e4", "R1", "factory", prereg=p)[0]["carried"] is None      # F0 행
    # 동결 전 사양(채워지지 않은 s_f)이나 정수가 아닌 값은 거부한다
    for rule in ("fill_before_freeze: pooled", None, 3.5, -1, True):
        assert "holds no frozen s_f" in flat_f1(g5, raw_row(f1=True), frozen_f1(prereg, s_f=rule))[1], rule
    # 사전등록을 주지 않으면 s_f는 행 안의 값만 본다(예전 동작)
    assert g5.flatten_row(raw_row(f1=True, s_f=9), "P5", "rate1e4+f1", "R1", "factory", f1=True)[1] is None
    # 조건별 s_f 표: 그 조건의 값과 같아야 하고, 행의 s_f_table은 동결 표와 같아야 한다
    table = {"rate1e4": 3, "sub_ghz_lowrate": 5, "loss30": 7}
    pc = frozen_f1(prereg, s_f=None, per=table)

    def with_table(row, tab):
        row["fault_spec"]["s_f_table"] = tab
        return row

    assert flat_f1(g5, with_table(raw_row(f1=True, s_f=3), table), pc)[1] is None
    assert flat_f1(g5, with_table(raw_row(f1=True, s_f=7), table), pc, cond="loss30+f1")[1] is None
    assert "differs from the frozen s_f 7" in flat_f1(g5, with_table(raw_row(f1=True, s_f=3), table), pc, cond="loss30+f1")[1]
    assert "s_f_table differs" in flat_f1(g5, raw_row(f1=True, s_f=3), pc)[1]                              # 표 없음
    assert "s_f_table differs" in flat_f1(g5, with_table(raw_row(f1=True, s_f=3), dict(table, loss30=8)), pc)[1]
    assert "has no s_f for 'loss30'" in flat_f1(g5, raw_row(f1=True, s_f=7), frozen_f1(
        prereg, s_f=None, per={"rate1e4": 3, "sub_ghz_lowrate": 5}), cond="loss30+f1")[1]
    assert "not a non-negative integer" in flat_f1(g5, raw_row(f1=True), frozen_f1(prereg, s_f=None, per=dict(table, loss30="7")))[1]
    assert "single value" in flat_f1(g5, with_table(raw_row(f1=True, s_f=3), table), p)[1]               # 단일 값인데 행에 표가 있다
    # 동결 일정 표(entries): (로봇, 종류) 열이 그 지도와 시드의 항목과 같아야 한다
    sched = [[3, 2, "actuator_failed"], [3, 5, "actuator_failed"], [3, 9, "shutdown"]]
    pe = frozen_f1(prereg, s_f=3, entries={"factory_01|10": sched})
    assert flat_f1(g5, raw_row(f1=True, s_f=3), pe)[1] is None
    other = [[3, 2, "actuator_failed"], [3, 6, "actuator_failed"], [3, 9, "shutdown"]]
    assert "differ from f1.schedule_table.entries" in flat_f1(g5, raw_row(f1=True, s_f=3), frozen_f1(
        prereg, s_f=3, entries={"factory_01|10": other}))[1]
    swapped = [[3, 2, "actuator_failed"], [3, 5, "shutdown"], [3, 9, "actuator_failed"]]
    assert "differ from f1.schedule_table.entries" in flat_f1(g5, raw_row(f1=True, s_f=3), frozen_f1(
        prereg, s_f=3, entries={"factory_01|10": swapped}))[1]
    assert "no frozen fault schedule for factory_01|10" in flat_f1(g5, raw_row(f1=True, s_f=3), frozen_f1(
        prereg, s_f=3, entries={"factory_01|11": sched}))[1]
    assert "no frozen fault schedule" in flat_f1(g5, raw_row(f1=True, s_f=3), frozen_f1(prereg, s_f=3, entries={"factory_01|10": [[3, 2]]}))[1]
    assert flat_f1(g5, raw_row(f1=True, s_f=3), frozen_f1(prereg, s_f=3))[1] is None       # 표가 채워지지 않았으면(안내 문구) 대조하지 않는다
    # 로봇 번호는 0 이상 N 미만(N은 common.n_robots, 기본 16): 범위를 벗어나거나 서로 같으면 거부한다
    def robots(row, *ids):
        row["fault_schedule"] = [[row["fault_schedule"][i][0], a, row["fault_schedule"][i][2]] for i, a in enumerate(ids)]
        return row

    assert "0 <= index < 16" in flat_f1(g5, robots(raw_row(f1=True), 2, 5, 16), p)[1]
    assert "0 <= index < 16" in flat_f1(g5, robots(raw_row(f1=True), -1, 5, 9), p)[1]
    assert "distinct robots" in flat_f1(g5, robots(raw_row(f1=True), 2, 2, 9), p)[1]
    assert flat_f1(g5, robots(raw_row(f1=True), 2, 5, 15), p)[1] is None
    assert flat_f1(g5, robots(raw_row(f1=True), 2, 5, 16), frozen_f1(prereg, s_f=3, n_robots=24))[1] is None     # N이 24이면 16도 유효
    assert "0 <= index < 16" in g5.flatten_row(robots(raw_row(f1=True), 2, 5, 16), "P5", "rate1e4+f1", "R1", "factory", f1=True)[1]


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
    assert g["first_line"] == "G5: FAIL (비교 집합 MB MO KF KT IK, DC SH 제외: 조정 실행 불가; FAIL-REG) [개발 세트(val_v2) 새 시드 비교]"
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
    # 모두 들어오면 제외 문구가 없고 일반 문장이 허용된다(통과일 때). DC와 SH가 빠진 기본 사례는 PASS여도 일반 문장이 허용되지 않는다
    full = run(g5, prereg, S=("MB", "MO", "DC", "SH", "KF", "KT", "IK"))
    assert full["gates"]["G5"]["first_line"] == "G5: PASS (비교 집합 MB MO DC SH KF KT IK) [개발 세트(val_v2) 새 시드 비교]"
    assert full["gates"]["G5"]["general_statement_allowed"] is True and full["excluded"] == []
    bg = base_case["gates"]["G5"]
    assert bg["state"] == "PASS" and bg["excluded"] == ["DC", "SH"] and bg["general_statement_allowed"] is False
    assert bg["first_line"] == ex[0] and base_case["gates"]["G5F"]["general_statement_allowed"] is False
    assert base_case["statement_scope"].endswith("비교 집합 MB MO KF KT IK")
    # S는 표준 순서로 적고(입력 순서와 무관), 제외 사유 문구는 바꿀 수 있다. SH만 들어오면 DC만 제외다
    shuffled_s = ["IK", "SH", "MB", "KF", "MO", "KT"]
    shuffled = dec(g5, prereg, make_table(g5, prereg, arms_of(shuffled_s)), shuffled_s, b=200, excluded=("DC",),
                   exclusion_reason="다른 사유")
    assert shuffled["gates"]["G5"]["first_line"] == "G5: PASS (비교 집합 MB MO SH KF KT IK, DC 제외: 다른 사유) [개발 세트(val_v2) 새 시드 비교]"
    assert shuffled["gates"]["G5"]["general_statement_allowed"] is False
    # 필수 팔이 비교 집합에 없으면 동결 불일치다(호출자가 준 S가 도출값과 다르다)
    missing = dec(g5, prereg, make_table(g5, prereg, arms_of(["MB", "MO", "KF", "KT"])), ["MB", "MO", "KF", "KT"], b=200)
    assert "FAIL-FREEZE" in missing["gates"]["G5"]["codes"] and missing["gates"]["G5"]["cells"] == {}
    # 실패 코드가 있으면 코드를 세미콜론 뒤에 표시 순서로 적는다
    bad = run(g5, prereg, edit=lambda r: r.update(censored=True, d95=1200) if (r["arm"] == "KF" and r["map_id"] != "office_02") else None)
    line = bad["gates"]["G5"]["first_line"]
    assert re.fullmatch(r"G5: FAIL \(비교 집합 MB MO KF KT IK, DC SH 제외: 조정 실행 불가; (FAIL-[A-Z]+ ?)+\) \[개발 세트\(val_v2\) 새 시드 비교\]",
                        line), line
    codes = line.split("; ")[1].split(")")[0].split()
    assert codes == sorted(codes, key=g5.FAIL_ORDER.index) and "FAIL-BCENS" in codes


def test_g5_comparison_set_from_prereg_and_s4_record(g5, prereg):
    """S는 사전등록 ``arms.DC.include``, ``arms.SH.include``에서 도출하고 S4 조정 기록(``SELECTED``가 포함)과 대조한다. 어긋나거나
    채워지지 않았으면 FAIL-FREEZE이고, 호출자가 준 S와 제외 팔이 도출값과 다르면 거부한다."""
    full = ["MB", "MO", "DC", "SH", "KF", "KT", "IK"]
    # 동결 전 사양의 include는 안내 문구라 채워지지 않은 것이다(DC와 SH는 S에 넣지 않고 문제로 알린다)
    cs = g5.comparison_set(prereg, s4_record_for(full))
    assert cs["S"] == S5 and cs["excluded"] == ["DC", "SH"] and len(cs["problems"]) == 2 and "not filled" in cs["problems"][0]
    assert all(g5.include_flag(v) is None for v in ("fill_before_freeze: x", None, 3, "", "maybe"))
    assert [g5.include_flag(v) for v in (True, False, "included", "Excluded", "TRUE", "no")] == [True, False, True, False, True, False]
    # 일치하는 조합: 둘 다 포함, 둘 다 제외, 한쪽만 포함
    for dc, sh in ((True, True), (False, False), (True, False), (False, True)):
        s = S5 + [a for a, f in (("DC", dc), ("SH", sh)) if f]
        got = g5.comparison_set(resolved(prereg, s), s4_record_for(s))
        want = [a for a in g5.S_ORDER if a in s]
        assert got["problems"] == [] and got["S"] == want and got["excluded"] == [a for a, f in (("DC", dc), ("SH", sh)) if not f]
    # 사전등록의 include와 S4 조정 기록이 어긋나면 문제다(양쪽 방향)
    for include, tuned, text in (({"DC", "SH"}, S5, "arms.DC.include is True but the S4 tuning record says not SELECTED"),
                                 (set(), S5 + ["DC", "SH"], "arms.DC.include is False but the S4 tuning record says SELECTED")):
        p = copy.deepcopy(prereg)
        for a in ("DC", "SH"):
            p["arms"][a]["include"] = a in include
        got = g5.comparison_set(p, s4_record_for(tuned))
        assert any(text in m for m in got["problems"]) and len(got["problems"]) == 2
    p = resolved(prereg, S5)
    p["arms"]["DC"]["include"] = "included"                                 # 문자열 표기도 읽는다
    p["arms"]["SH"]["include"] = "excluded"
    got = g5.comparison_set(p, s4_record_for(S5 + ["DC"]))
    assert got["S"] == ["MB", "MO", "DC", "KF", "KT", "IK"] and got["problems"] == [] and got["excluded"] == ["SH"]
    no_lit = {"phase2_freeze": {"selected": {}}}
    assert any("has no phase2_freeze.selected.literature.DC" in m for m in g5.comparison_set(resolved(prereg, S5), no_lit)["problems"])
    # 실제 S4 조정 기록(파일): DC와 SH가 SELECTED이므로 둘 다 포함으로 채운 사양과 일치한다
    real = g5.comparison_set(resolved(prereg, full))
    assert real["problems"] == [] and real["S"] == full and real["s4_included"] == {"DC": True, "SH": True}
    # 판정: 어긋나면 두 관문 모두 FAIL-FREEZE이고 칸이 없다
    table = make_table(g5, prereg, arms_of(S5))
    bad = g5.decide(table, MAPS, resolved(prereg, S5), b=200, s4_record=s4_record_for(full))
    for g in ("G5", "G5F"):
        assert "FAIL-FREEZE" in bad["gates"][g]["codes"] and bad["gates"][g]["cells"] == {} and bad["gates"][g]["state"] == "FAIL"
    assert any("arms.DC.include is False but the S4 tuning record says SELECTED" in e for e in bad["errors"])
    unfilled = g5.decide(table, MAPS, prereg, b=200, s4_record=s4_record_for(S5))             # 동결 전 사양
    assert "FAIL-FREEZE" in unfilled["gates"]["G5"]["codes"] and any("not filled" in e for e in unfilled["errors"])
    # 호출자가 준 S나 제외 팔이 도출값과 다르면 값을 고치지 않고 거부한다(예전에는 제외 팔이 없는 것으로 통과했다)
    res = dec(g5, prereg, table, S5, b=200, excluded=())
    assert "FAIL-FREEZE" in res["gates"]["G5"]["codes"] and res["gates"]["G5"]["cells"] == {}
    assert any("supplied excluded arms" in e and "['DC', 'SH']" in e for e in res["errors"])
    res = g5.decide(table, MAPS, resolved(prereg, S5), S=["MB", "MO", "DC", "KF", "KT", "IK"], b=200, s4_record=s4_record_for(S5))
    assert "FAIL-FREEZE" in res["gates"]["G5F"]["codes"] and any("supplied comparison set" in e for e in res["errors"])
    # 인자를 주지 않으면 도출값을 쓴다: 첫 줄에 제외가 적히고 일반 문장은 허용되지 않는다
    res = g5.decide(table, MAPS, resolved(prereg, S5), b=200, s4_record=s4_record_for(S5))
    g = res["gates"]["G5"]
    assert g["state"] == "PASS" and g["excluded"] == ["DC", "SH"] and g["general_statement_allowed"] is False
    assert g["first_line"] == prereg["g5"]["first_line_examples"][0] and res["excluded"] == ["DC", "SH"]


def test_g5_c3_statements_follow_qualification_and_g5f_pass(g5, prereg, base_case):
    """C3 문장 목록(``c3_statements``)은 개별 문장(``statements``)과 따로 나온다. 기준선의 F1 검열이 두 목표 F1 조건 모두에서 정책별
    0.25 이하이고 G5F가 PASS일 때만 그 기준선이 들어간다."""
    f1 = base_case["gates"]["G5F"]
    assert f1["state"] == "PASS" and f1["statements"] == S5 and f1["c3_statements"] == S5
    assert f1["c3_statements_by_policy"] == {"R1": S5, "R1+AB": S5}
    assert "c3_statements" not in base_case["gates"]["G5"]                      # G5에는 C3 문장이 없다

    def censor_ik(policy=None):
        def edit(r):
            if (r["arm"] == "IK" and r["cond"] == "sub_ghz_lowrate+f1" and (policy is None or r["policy"] == policy)
                    and ORDINAL[(r["map_id"], r["seed"])] < 9):          # 9/30 = 0.30 > 0.25 (한 조건만으로 자격을 잃는다)
                r["censored"], r["d95"] = True, 1200
        return edit

    one = run(g5, prereg, edit=censor_ik())
    g = one["gates"]["G5F"]
    assert g["state"] == "PASS" and "IK" in g["statements"] and g["c3_statements"] == ["MB", "MO", "KF", "KT"]
    assert g["c3_statements_by_policy"] == {"R1": ["MB", "MO", "KF", "KT"], "R1+AB": ["MB", "MO", "KF", "KT"]}
    # 한 정책에서만 검열이 높으면 그 정책의 목록에서만 빠지고, 전체 목록(모든 정책 조건)에서는 빠진다
    pol = run(g5, prereg, edit=censor_ik("R1"))["gates"]["G5F"]
    assert pol["c3_statements_by_policy"] == {"R1": ["MB", "MO", "KF", "KT"], "R1+AB": S5} and pol["c3_statements"] == ["MB", "MO", "KF", "KT"]
    # G5F가 FAIL이면 C3 문장은 하나도 없다(개별 문장 목록은 그대로 남는다)
    fail = run(g5, prereg, edit=lambda r: r.update(kf10=0.5) if (r["arm"] == "P5" and r["kf10"] is not None) else None)
    g = fail["gates"]["G5F"]
    assert g["state"] == "FAIL" and g["statements"] == S5 and g["c3_statements"] == [] and g["c3_statements_by_policy"] == {"R1": [], "R1+AB": []}
    # 입력이 모자라 판정하지 못하는 관문도 빈 목록을 낸다(키가 있다)
    table = make_table(g5, prereg, arms_of(S5))
    short = dec(g5, prereg, [r for r in table if not (r["arm"] == "KT" and r["cond"] == "loss30+f1" and r["seed"] == 14)], S5, b=200)
    assert short["gates"]["G5F"]["state"] == "FAIL" and short["gates"]["G5F"]["c3_statements"] == []


def test_g5_blocked_gate_and_policy_set_inputs(g5, prereg):
    """막힌 관문은 코드 없이 PASS가 되지 않고, ``pre_codes``가 빠져도 마찬가지다. 정책 집합은 (R1, R1+AB) 또는 R1+AB 하나만 받는다."""
    table = make_table(g5, prereg, arms_of(S5))
    dropped = [r for r in table if not (r["arm"] == "KF" and r["cond"] == "rate1e4" and r["seed"] == 10)]
    keys = lambda rows: {(r["arm"], r["cond"], r["policy"], r["map_id"], r["seed"]) for r in rows}
    gone = keys(table) - keys(dropped)
    assert len(gone) == 12
    res = dec(g5, prereg, dropped, S5, b=200, present_keys=gone)                   # 행은 다른 곳에서 문제로 처리됐다고 알렸지만 코드는 없다
    g = res["gates"]["G5"]
    assert g["state"] == "FAIL" and g["codes"] == ["FAIL-DATA"] and g["cells"] == {} and g["cell_counts"]["total"] == 0
    assert any("no failure code was passed in" in e for e in res["errors"])
    assert res["gates"]["G5F"]["state"] == "PASS"                                   # 다른 관문은 따로 판정한다
    # 코드가 이미 있으면 FAIL-DATA를 덧붙이지 않는다
    withcode = dec(g5, prereg, dropped, S5, b=200, present_keys=gone, pre_codes={"G5": ["FAIL-KEYS"]})
    assert withcode["gates"]["G5"]["codes"] == ["FAIL-KEYS"]
    # 빠진 행을 present_keys로도 알리지 않으면 이전처럼 FAIL-DATA다
    assert dec(g5, prereg, dropped, S5, b=200)["gates"]["G5"]["codes"] == ["FAIL-DATA"]
    # 정책 집합
    pair = run(g5, prereg, policies=("R1+AB", "R1"))                               # 순서와 무관하게 받아 표준 순서로 쓴다
    assert pair["policies"] == ["R1", "R1+AB"] and pair["gates"]["G5"]["state"] == "PASS"
    only = run(g5, prereg, policies=("R1+AB",))
    assert only["policies"] == ["R1+AB"] and only["gates"]["G5"]["state"] == "PASS"
    for bad in (("R1",), ("R1", "R1", "R1+AB"), ("R1", "R1+AB", "R2"), ("R2",), ()):
        rows = make_table(g5, prereg, arms_of(S5), policies=tuple(p for p in dict.fromkeys(bad) if p in POLS) or ("R1+AB",))
        res = dec(g5, prereg, rows, S5, b=200, policies=bad)
        for gname in ("G5", "G5F"):
            assert "FAIL-FREEZE" in res["gates"][gname]["codes"] and res["gates"][gname]["cells"] == {}, bad
        assert any("policies" in e for e in res["errors"]), bad
    assert g5.policy_problem(("R1", "R1+AB")) is None and g5.policy_problem(("R1+AB",)) is None
    assert g5.policy_problem(("R1",)) is not None and g5.policy_problem(()) is not None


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


CONDS7 = ["rate1e4", "rate1e5", "loss30", "sub_ghz_lowrate", "cluttered_degraded", "wifi24_office", "wifi5_office"]


def tuning_set(by_map):
    """조건 일곱 x 지도 여섯 x 시드 둘의 조정 에피소드. ``by_map[m]``은 지도 m의 D95(두 시드와 모든 조건에서 같다)."""
    return {(c, f"m{m}", s): {"d95": int(by_map[m])} for c in CONDS7 for m in range(6) for s in (0, 1)}


def test_g5_futility_condition_mean_normalisation(g5):
    """z는 min(D95, 1200)을 그 조건의 CUR 조정 에피소드 12개의 min(D95, 1200) 평균으로 나눈 값이다(같은 에피소드의 CUR D95가 아니다).
    CUR가 지도마다 크게 달라도(40~400) 두 규칙의 값은 조건 평균 기준이고, 두 규칙 모두 1200 상한을 분자와 기준 평균에 건다."""
    cur_by_map = [40, 60, 80, 100, 200, 400]
    cur = tuning_set(cur_by_map)
    p5 = tuning_set([round(0.9 * v) for v in cur_by_map])                    # P5 = 0.9 x CUR(정수: 36, 54, 72, 90, 180, 360)
    x = tuning_set([v - 13 for v in cur_by_map])                             # X = CUR - 13
    ybar = sum(cur_by_map) / 6                                                # 146.67: 조건 평균
    want = sum((0.9 * v - (v - 13)) / ybar for v in cur_by_map) / 6          # 조건 평균 정규화의 Delta = -0.01136
    same_episode = sum((0.9 * v - (v - 13)) / v for v in cur_by_map) / 6     # 같은 에피소드 CUR로 나누면 +0.0553
    assert want == pytest.approx(-0.011363636) and same_episode == pytest.approx(0.0553, abs=1e-4) and same_episode >= 0.05
    r2 = g5.futility_ii(p5, {"X": x}, cur)
    assert r2["deltas"]["X|rate1e4"] == pytest.approx(want) and r2["deltas"]["X|sub_ghz_lowrate"] == pytest.approx(want)
    assert r2["futile"] is False and r2["futile_cells"] == []                  # 같은 에피소드 기준이면 +0.0553 >= 0.05로 걸린다
    r1 = g5.futility_i(p5, x, cur)                                            # 규칙 (i): d_m = (0.9 CUR - (CUR - 13)) / 146.67
    assert r1["mean"] == pytest.approx(want) and r1["futile"] is False        # 같은 에피소드 기준이면 평균 +0.0553 >= 0으로 걸린다
    assert r1["map_diffs"]["m0"] == pytest.approx((36 - 27) / ybar) and r1["map_diffs"]["m5"] == pytest.approx((360 - 387) / ybar)
    full = g5.futility_check({"P5": p5, "H37": x, "KF": x, "MB": x}, cur, cur, ["KF", "MB"])
    assert full["status"] == "PASS" and full["futility_deltas"]["MB|rate1e4"] == pytest.approx(want)
    # 정규화 기준은 CUR 행의 조건 평균뿐이다: CUR만 바꾸면 z가 바뀌고, 에피소드별 CUR D95의 순서는 영향이 없다
    shuffled = tuning_set(cur_by_map[::-1])
    assert g5.futility_ii(p5, {"X": x}, shuffled)["deltas"] == r2["deltas"]
    # 지평 1200 상한: CUR D95 1500, 1800은 1200으로 세고(기준 평균 866.67), P5와 X의 D95도 1200으로 센다
    cur_l, p5_l, x_l = [400, 600, 800, 1000, 1500, 1800], [300, 500, 700, 900, 1400, 2000], [350, 550, 750, 950, 1300, 1500]
    cur_c, p5_c, x_c = tuning_set(cur_l), tuning_set(p5_l), tuning_set(x_l)
    ybar_c = (400 + 600 + 800 + 1000 + 1200 + 1200) / 6
    want_c = (-50 * 4 + 0 + 0) / 6 / ybar_c                                   # = -0.03846
    uncapped = (sum(p - q for p, q in zip(p5_l, x_l)) / 6) / (sum(cur_l) / 6)   # 상한 없이 세면 +0.082
    assert uncapped >= 0.05 and want_c < 0                                     # 상한 없이 세면 두 규칙 모두 걸리는 입력이다
    cap2 = g5.futility_ii(p5_c, {"X": x_c}, cur_c)
    assert cap2["deltas"]["X|rate1e4"] == pytest.approx(want_c) and cap2["futile"] is False
    cap1 = g5.futility_i(p5_c, x_c, cur_c)
    assert cap1["mean"] == pytest.approx(want_c) and cap1["futile"] is False
    assert g5.HORIZON == 1200 == g5.s4tune().s3().HORIZON


def test_g5_futility_input_completeness(g5):
    """무익 검사 입력이 84개 키와 포함된 기준선을 다 갖추지 않으면 KeyError가 아니라 FAIL-DATA다. 규칙 (i)와 (ii)는 계산하지 않는다."""
    cur = tuning_set([100, 110, 120, 130, 140, 150])
    eps = {"P5": tuning_set([90, 100, 110, 120, 130, 140]), "H37": tuning_set([95, 105, 115, 125, 135, 145]),
           "KF": tuning_set([92, 102, 112, 122, 132, 142]), "MB": tuning_set([91, 101, 111, 121, 131, 141])}
    assert g5.futility_check(eps, cur, cur, ["KF", "MB"], expected_included=["MB", "KF"])["status"] == "PASS"

    def check(mutate, included=("KF", "MB"), expect=None):
        e = copy.deepcopy(eps)
        mutate(e)
        return g5.futility_check(e, cur, cur, list(included), expected_included=expect)

    cases = {
        "P5 lacks a key": lambda e: e["P5"].pop(("sub_ghz_lowrate", "m3", 1)),
        "H37 lacks a condition": lambda e: [e["H37"].pop(k) for k in [k for k in e["H37"] if k[0] == "loss30"]],
        "KF has an extra key": lambda e: e["KF"].__setitem__(("rate1e4", "m9", 0), {"d95": 5}),
        "MB is absent": lambda e: e.pop("MB"),
        "P5 is absent": lambda e: e.pop("P5"),
        "d95 is not an integer": lambda e: e["KF"].__setitem__(("rate1e4", "m0", 0), {"d95": 99.5}),
        "d95 is missing": lambda e: e["KF"].__setitem__(("rate1e4", "m0", 1), {"censored": True}),
        "d95 is below one": lambda e: e["MB"].__setitem__(("rate1e4", "m0", 1), {"d95": 0}),
        "a bool d95": lambda e: e["KF"].__setitem__(("rate1e4", "m0", 1), {"d95": True}),
    }
    for label, mutate in cases.items():
        res = check(mutate)
        assert res["status"] == "FAIL-DATA" and res["rule_i"] is None and res["rule_ii"] is None, label
        assert res["futility_deltas"] is None and res["problems"], label
    # 포함된 기준선 목록 점검: 비교 집합과 다른 목록, 모르는 팔, 중복
    assert check(lambda e: None, included=("KF",), expect=["KF", "MB"])["status"] == "FAIL-DATA"
    assert check(lambda e: e.__setitem__("ZZ", dict(e["KF"])), included=("KF", "ZZ"))["status"] == "FAIL-DATA"
    assert check(lambda e: None, included=("KF", "KF"))["status"] == "FAIL-DATA"
    # 84개가 아닌 CUR(조건 하나 빠짐)이나 조건당 12개가 아닌 CUR도 FAIL-DATA
    short = {k: v for k, v in cur.items() if k[0] != "wifi5_office"}
    res = g5.futility_check({a: {k: v for k, v in d.items() if k[0] != "wifi5_office"} for a, d in eps.items()}, short, short, ["KF", "MB"])
    assert res["status"] == "FAIL-DATA" and any("84" in p for p in res["problems"])
    # 기준(references)에 키가 모자라면 FAIL-DATA(KeyError가 아니다)
    refs = {"MB": {k: v for k, v in cur.items() if k != ("rate1e4", "m0", 0)}}
    assert g5.futility_check(eps, cur, cur, ["KF", "MB"], references=refs)["status"] == "FAIL-DATA"
    # CUR 행에 D95가 없으면 동일성 검사가 FAIL-DATA로 알린다
    bad_cur = dict(cur)
    bad_cur[("rate1e4", "m0", 0)] = {"censored": False}
    assert g5.futility_check(eps, bad_cur, cur, ["KF", "MB"])["status"] == "FAIL-DATA"
    assert "no integer d95" in " ".join(g5.cur_identity(cur, bad_cur)["problems"])


def test_g5_boundary_tolerance_convention(g5, prereg, monkeypatch):
    """한계와 맞닿는 비교는 모두 1e-12 하나로 같은 쪽에 넣는다: 무익 검사 (i) mean >= 0과 (ii) Delta >= 0.05, 검열 상한."""
    assert g5.TOL == 1e-12
    assert g5.at_most(0.1 + 0.02, 0.12) and g5.at_most(0.12 + 5e-13, 0.12) and not g5.at_most(0.12 + 1e-10, 0.12)
    assert g5.at_least(0.35 - 0.30, 0.05) and g5.at_least(0.05 - 5e-13, 0.05) and not g5.at_least(0.05 - 1e-10, 0.05)
    assert (0.35 - 0.30) < 0.05 and 0.12 < 0.1 + 0.02                           # 부동소수 때문에 같은 값이 한쪽으로 넘어가는 입력이다
    # 규칙 (i): z를 직접 주는 시험용 z로 경계를 시험한다. 평균 d_m이 부호 없는 0(-5.5e-17)이어도 걸린다
    monkeypatch.setattr(g5, "_z", lambda eps, ref: dict(eps))
    keys = [(c, f"m{m}", s) for c in ("sub_ghz_lowrate",) for m in range(6) for s in (0, 1)]
    ref = {k: {"d95": 1} for k in keys}
    z = lambda v: {k: v for k in keys}
    assert g5.futility_i(z(0.3), z(0.1 + 0.2), ref)["futile"] is True           # -5.5e-17: 수학적으로 0
    assert (0.3 - (0.1 + 0.2)) < 0 and g5.futility_i(z(0.3), z(0.3), ref)["futile"] is True
    assert g5.futility_i(z(0.3), z(0.3 + 1e-9), ref)["futile"] is False         # -1e-9는 0이 아니다
    # 규칙 (ii): 0.35 - 0.30 = 0.04999999999999999가 +0.05로 걸린다. 0.0499는 걸리지 않는다
    keys2 = [(c, f"m{m}", s) for c in ("rate1e4", "sub_ghz_lowrate") for m in range(6) for s in (0, 1)]
    ref2 = {k: {"d95": 1} for k in keys2}
    zz = lambda v: {k: v for k in keys2}
    at = g5.futility_ii(zz(0.35), {"X": zz(0.30)}, ref2)
    assert at["futile"] is True and at["futile_cells"] == ["X|rate1e4", "X|sub_ghz_lowrate"]
    assert abs(at["deltas"]["X|rate1e4"] - 0.05) < 1e-12 and (0.35 - 0.30) < 0.05
    assert g5.futility_ii(zz(0.35), {"X": zz(0.3001)}, ref2)["futile"] is False
    monkeypatch.undo()
    # 검열 칸: 한계 cb + 0.02(F1은 상대)가 부동소수로 1 ulp 모자라도 같은 값은 통과한다. 슬랙을 바꿔 그 입력을 만든다
    ordinal = {(m, s): i * 5 + (s - 10) for i, (m, _f) in enumerate(MAPS) for s in SEEDS}
    ch, cb = 4 / 30, 3 / 30
    slack = ch - cb
    while cb + slack >= ch:
        slack = float(np.nextafter(slack, 0.0))
    assert cb + slack < ch and ch - (cb + slack) < 1e-12
    monkeypatch.setattr(g5, "CENS_SLACK", slack)

    def censor(r):
        j = ordinal[(r["map_id"], r["seed"])]
        if r["cond"] == "rate1e4+f1" and r["policy"] == "R1" and ((r["arm"] == "P5" and j < 4) or (r["arm"] == "MB" and j < 3)):
            r["censored"], r["d95"] = True, 1200
        return r

    res = run(g5, prereg, edit=censor)
    cell = res["gates"]["G5F"]["cells"]["censoring"]["rate1e4+f1|MB|R1"]
    assert cell["c_P5"] == pytest.approx(4 / 30) and cell["c_B"] == pytest.approx(3 / 30) and cell["pass"] is True
    assert cell["c_P5"] > cell["c_B"] + g5.CENS_SLACK                           # 부동소수 그대로 비교하면 걸리는 입력
    over = run(g5, prereg, edit=lambda r: censor(r) if not (r["arm"] == "P5" and r["map_id"] == "office_02" and r["seed"] == 14
                                                           and r["cond"] == "rate1e4+f1" and r["policy"] == "R1")
               else r.update(censored=True, d95=1200))
    assert over["gates"]["G5F"]["cells"]["censoring"]["rate1e4+f1|MB|R1"]["pass"] is False      # 5/30은 한계를 1/30 넘는다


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
    short = dec(g5, prereg, [r for r in table if not (r["arm"] == "KT" and r["cond"] == "sub_ghz_lowrate+f1" and r["seed"] == 14)],
                S5, b=200)
    assert short["gates"]["G5F"]["codes"] == ["FAIL-DATA"] and short["gates"]["G5"]["state"] == "PASS"
    dup = dec(g5, prereg, table + [dict(table[0])], S5, b=200)
    assert "FAIL-KEYS" in dup["gates"]["G5"]["codes"] and dup["gates"]["G5F"]["state"] == "PASS"
    unknown = dec(g5, prereg, table + [dict(table[0], arm="DC")], S5, b=200)
    assert "FAIL-KEYS" in unknown["gates"]["G5"]["codes"]
    # 이월 표지(carried)는 F1 행에는 불리언이어야 하고 F0 행에는 없어야 한다(8.9절 보고용으로 판정 행에 남긴다)
    assert all(isinstance(r["carried"], bool) for r in table if r["kf10"] is not None) and all(
        r["carried"] is None for r in table if r["kf10"] is None) and "carried" in g5.table_keys()
    no_carried = run(g5, prereg, edit=lambda r: r.update(carried=None) if (r["arm"] == "KF" and r["cond"] == "loss30+f1" and r["seed"] == 11) else None)
    assert "FAIL-DATA" in no_carried["gates"]["G5F"]["codes"] and any("carried missing" in e for e in no_carried["errors"])
    f0_carried = run(g5, prereg, edit=lambda r: r.update(carried=True) if (r["arm"] == "MB" and r["cond"] == "loss30") else None)
    assert "FAIL-VALUE" in f0_carried["gates"]["G5"]["codes"] and f0_carried["gates"]["G5F"]["state"] == "PASS"
    # 기술 표에 F1 칸의 이월 비율(arms.G5F.<팔>.<칸>.<집합>.carried)이 팔과 칸별로 들어간다
    carried_half = run(g5, prereg, edit=lambda r: r.update(carried=(r["seed"] % 2 == 0)) if (r["arm"] == "IK" and r["carried"] is not None) else None)
    cell = carried_half["arms"]["G5F"]["IK"]["rate1e4+f1"]["pooled"]
    assert cell["carried"] == pytest.approx(3 / 5) and carried_half["arms"]["G5F"]["P5"]["rate1e4+f1"]["pooled"]["carried"] == 0.0


# ------------------------------------------------------------------------------------------------ 14. 규칙 커밋 가린 해시
def test_g5_rules_commit_masked_hash(g5, prereg):
    """평가 동결 때 사양 JSON의 가린 해시를 규칙 커밋의 사양 JSON과 대조한다. 채우는 칸, phase, 개정 이력, phase2_freeze만 바뀌면
    통과하고 판정 문턱, 규칙 문장, freeze_mask 자체가 바뀌면 FAIL-FREEZE."""
    reference = copy.deepcopy(prereg)
    ok = g5.freeze_check(prereg, reference, allow_injected=True)
    assert ok["ok"] and ok["code"] is None and ok["hash"] == ok["reference_hash"] and ok["unresolved"] == []
    assert re.fullmatch(r"[0-9a-f]{64}", ok["hash"]) and ok["commit"] == prereg["phase2_freeze"]["rules_commit"]["commit"]
    assert ok["commit"] == g5.RULES_COMMIT == "dc7559a75dcef7e2e8c8439be66ac5f0262f7835" and ok["reference_source"] == "injected"
    paths = reference["freeze_mask"]["masked_paths"]
    assert "phase2_freeze" in paths and "freeze_mask" not in paths and len(paths) == 23
    # 이미 읽은 사양의 주입은 시험용이다: 허용하지 않으면 거부하고 규칙 커밋의 사양을 읽어 대조한다(반환 값은 읽어 온 사양의 것)
    asked = []
    refused = g5.freeze_check(prereg, reference, loader=lambda c: asked.append(c) or copy.deepcopy(reference))
    assert refused["ok"] is False and refused["code"] == "FAIL-FREEZE" and asked == [g5.RULES_COMMIT]
    assert any("injected reference" in p for p in refused["problems"]) and refused["reference_source"] == "git"
    via_git = g5.freeze_check(prereg, loader=lambda c: asked.append(c) or copy.deepcopy(reference))
    assert via_git["ok"] and via_git["reference_source"] == "git" and asked == [g5.RULES_COMMIT] * 2
    # phase2_freeze.rules_commit.commit은 가려진 칸이지만 상수와 달라도, 없어도 FAIL-FREEZE다(읽는 커밋은 항상 상수)
    for bad_commit in ("0" * 40, "dc7559a", None):
        cur = copy.deepcopy(prereg)
        cur["phase2_freeze"]["rules_commit"]["commit"] = bad_commit
        asked.clear()
        res = g5.freeze_check(cur, loader=lambda c: asked.append(c) or copy.deepcopy(reference))
        assert not res["ok"] and res["code"] == "FAIL-FREEZE" and asked == [g5.RULES_COMMIT], bad_commit
        assert any("differs from the rules commit" in p for p in res["problems"])
    # 규칙 커밋을 읽지 못해도 FAIL-FREEZE다(예외로 끝나지 않는다)
    def unreadable(commit):
        raise ValueError("no such commit")
    broken = g5.freeze_check(prereg, loader=unreadable)
    assert not broken["ok"] and broken["code"] == "FAIL-FREEZE" and broken["hash"] is None
    # CLI는 대조 파일 옵션이 없다
    assert "--reference-file" not in TOOL.read_text(encoding="utf-8")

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
        cur["phase2_freeze"] = {**prereg["phase2_freeze"], "status": "frozen", "selected": {"status": "SELECTED"}}   # rules_commit는 남는다
        for item in cur["decisions"]["items"]:
            if item["item"] == "sealed test set confirmation evaluation":
                item.update(status="decided", decided_value="none", decided_date="2026-12-16")
        return cur

    def fc(cur):
        """규칙 커밋의 사양을 읽는 함수만 바꾼다(운영 경로와 같은 호출)."""
        return g5.freeze_check(cur, loader=lambda c: copy.deepcopy(reference))

    res = fc(filled())
    assert res["ok"] and res["hash"] == ok["hash"] and res["unresolved"] == []
    # 규칙 필드가 바뀌면 FAIL-FREEZE
    def changed(mutate):
        cur = copy.deepcopy(prereg)
        mutate(cur)
        return fc(cur)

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
    assert not fc(cur)["ok"]
    # 규칙 커밋 JSON에 가릴 칸 목록이 없으면 대조할 수 없다
    nomask = copy.deepcopy(reference)
    nomask.pop("freeze_mask")
    assert not g5.freeze_check(prereg, loader=lambda c: nomask)["ok"]
    # 해석: 점 문법과 [item=이름] 선택자, 없는 부모는 건너뛴다, 없는 마지막 키는 만든다
    doc = {"a": {"b": 1}, "items": [{"item": "x y", "status": "s", "z": 1}, {"item": "other", "status": "t"}]}
    masked, unresolved = g5.mask_paths(doc, ["a.b", "a.c", "items[item=x y].status", "items[item=missing].status", "nope.deeper"])
    assert masked == {"a": {"b": None, "c": None}, "items": [{"item": "x y", "status": None, "z": 1}, {"item": "other", "status": "t"}]}
    assert unresolved == ["items[item=missing].status", "nope.deeper"]
    assert doc["a"] == {"b": 1}                                              # 원본은 바뀌지 않는다
    h1, _ = g5.masked_hash({"b": 1, "a": 2}, [])
    h2, _ = g5.masked_hash({"a": 2, "b": 1}, [])
    assert h1 == h2                                                          # 키 순서와 무관
    # 규칙 커밋은 상수 RULES_COMMIT에서 읽는다. 사양 안의 rules_commit 항목이 없으면 FAIL-FREEZE
    called = []
    res = g5.freeze_check(prereg, None, loader=lambda c: called.append(c) or copy.deepcopy(prereg))
    assert called == [g5.RULES_COMMIT] and res["ok"]
    cur = copy.deepcopy(prereg)
    cur["phase2_freeze"].pop("rules_commit")
    missing = fc(cur)
    assert not missing["ok"] and missing["code"] == "FAIL-FREEZE"
    # 실제 사양 파일의 해시는 규칙 커밋의 같은 파일과 같다는 점은 이 시험이 아니라 CLI(freeze-check)가 git show로 확인한다


# ------------------------------------------------------------------------------------------------ 15. 운영 판정 경로(합성 원 행)
HARNESS = "h" * 64


def raw_from_flat(r, s_f=4):
    """합성 판정 행 ``r``(:func:`make_table`)을 읽으면 같은 판정 행이 나오는 원 행."""
    d95 = r["d95"]
    row = {"map_id": r["map_id"], "seed": r["seed"], "d95": d95, "censored": r["censored"],
           "coverage_trace": [0.5] * (d95 - 1) + [0.96], "steps": 60,
           "gen2": {"checkpoints": {"25": {"decision": 25, "carried": False, "app_bytes_generated": r["bapp25"], "control_app_bytes": 0,
                                           "min_robot_knowledge": r["k25"]}},
                    "transport": {"app_bytes_generated": r["bapp"], "bytes_attempted": r["batt"]},
                    "share": {"min_robot_knowledge": 0.9}}}
    if r["exchange"] is not None:
        row["gen2"]["share"]["exchange_completion"] = list(r["exchange"])
    if r["kf10"] is not None:
        sched = [list(e) for e in r["schedule"]]
        row.update(faults="f1", fault_spec={"s_f": s_f}, fault_spec_sha256="0" * 64, fault_schedule=sched,
                   fault_events=[{"step": s_f, "agent_index": a, "agent_id": f"a{a}", "kind": k.upper(), "cause": "scheduled"}
                                 for _s, a, k in sched])
        row["gen2"]["checkpoints"][str(s_f + 10)] = {"decision": s_f + 10, "carried": r["carried"], "app_bytes_generated": r["bapp25"],
                                                      "control_app_bytes": 0, "min_robot_knowledge": r["kf10"]}
    return row


def build_judge(g5, prereg, S=tuple(S5), *, policies=POLS, s_f=4, entries=True):
    """합성 판정 행에서 만든 원 행 단위 기록(``read_records``의 모양)과, 동결을 채운 사전등록 사본(``phase`` 2, 단일 ``s_f``, 일정 표,
    ``phase2_freeze.plans.eval``과 ``expect.eval``)과 S4 기록."""
    table = make_table(g5, prereg, arms_of(S), policies=policies)
    p = resolved(prereg, S)
    p["phase"] = 2
    p["f1"]["s_f_rule"].update(s_f=s_f, s_f_per_condition=None)
    if entries:
        p["f1"]["schedule_table"]["entries"] = {f"{m}|{s}": [list(e) for e in schedule_of(m, s, s_f)] for m, _f in MAPS for s in SEEDS}
    s4 = s4_record_for(S)
    ids = [m for m, _f in MAPS]
    cond_arm, groups = {}, {}
    for r in table:
        cname = f"{r['arm']}@{r['cond']}"
        cond_arm[cname] = [r["arm"], r["cond"]]
        groups.setdefault((cname, r["policy"], r["seed"]), []).append(r)
    records, shards = [], {}
    for (cname, pol, seed), rows in sorted(groups.items()):
        arm = cond_arm[cname][0]
        uid = f"{cname}|{pol}|{seed}"
        unit = {"condition": cname, "model": pol, "seed": seed}
        shards.setdefault(arm, {"shard": f"shard_{arm}", "plan_id": "plan0", "plan_sha256": "d" * 64, "units": {}})["units"][uid] = unit
        records.append({"shard": f"shard_{arm}", "unit_id": uid, "unit": dict(unit, unit_id=uid), "plan_id": "plan0", "plan_ok": True,
                        "meta": {"plan_id": "plan0", "harness_sha256": HARNESS, "maps": ids}, "rows": [raw_from_flat(r, s_f) for r in rows]})
    frozen_eval = {"maps": ids, "map_families": dict(MAPS), "map_sha256": dict(s4["evaluation"]["maps"]["sha256"]),
                   "condition_arm": cond_arm, "shards": list(shards.values())}
    eval_run = {"fault_s_f": str(s_f), "arms": arms_of(S), "policies": list(policies), "ik_s": None}      # ik_s는 null일 수 있다
    p["phase2_freeze"] = {
        **prereg["phase2_freeze"], "status": "frozen", "selected": {"status": "SELECTED"},
        "evaluation_plan_sha256": g5.evaluation_plan_hash(frozen_eval, eval_run),
        "tuning_plan_sha256": "b" * 64, "source_hashes": {"harness_sha256": HARNESS, "source_sha256": "c" * 64, "arm_source_sha256": {}},
        "futility_deltas": {}, "s4_results_first_opened": "2026-12-16", "sealed_decision_recorded": "none",
        "s4_queue_end_time": "2026-12-16", "pilot_reports": ["r"], "eval_run": eval_run,
        "plans": {"eval": frozen_eval},
        "expect": {"eval": {"harness_sha256": HARNESS, "by_condition": {}, "by_model": {}}}}
    return records, p, s4


def tuned(prereg, p, **p2):
    """``p``(평가 동결을 마친 사본)에서 평가 동결 칸을 걷어 조정 동결 직후(위상 1)의 모양으로 만들고 ``phase2_freeze``에 ``p2``를 더한다.
    ``arms.DC.include``와 ``arms.SH.include``는 평가 동결 때 채우므로 안내 문구로 되돌린다."""
    q = copy.deepcopy(p)
    q["phase"] = 1
    for a in ("DC", "SH"):
        q["arms"][a]["include"] = prereg["arms"][a]["include"]
    f = q["phase2_freeze"]
    f.update(status="tuning frozen", evaluation_plan_sha256=None, futility_deltas=None, plans={"tune": {"shards": []}},
             expect={"tune": {"harness_sha256": HARNESS, "by_condition": {}, "by_model": {}}})
    f.pop("eval_run", None)
    f.update(p2)
    return q


def go(g5, prereg, records, p, s4, *, row_check=lambda *a: None, loader=None, **kw):
    """:func:`judge_records`를 규칙 커밋 사양(=원래 사전등록)과 행 대조 없이(``row_check``) 부른다. 합성 값이라 ``b``는 작게 한다."""
    kw.setdefault("b", 200)
    return g5.judge_records(records, p, out_root="out", s4_record=s4, row_check=row_check,
                            freeze_loader=loader or (lambda c: copy.deepcopy(prereg)), **kw)


@pytest.fixture(scope="module")
def judged(g5, prereg):
    records, p, s4 = build_judge(g5, prereg)
    return records, p, s4, go(g5, prereg, records, p, s4)


@pytest.fixture(scope="module")
def judged1(g5, prereg):
    """정책 하나(R1+AB)만 평가한 계획: 변형 시험을 가볍게 한다."""
    records, p, s4 = build_judge(g5, prereg, policies=("R1+AB",))
    return records, p, s4, go(g5, prereg, records, p, s4)


def tweak(records, fn, *, cond=None, model=None, seed=None, map_id=None):
    """깊은 복사한 기록에서 조건과 정책과 시드와 지도가 맞는 원 행에 ``fn(row)``를 적용해 돌려준다."""
    recs = copy.deepcopy(records)
    for rec in recs:
        u = rec["unit"]
        if (cond is None or u["condition"] == cond) and (model is None or u["model"] == model) and (seed is None or u["seed"] == seed):
            for row in rec["rows"]:
                if map_id is None or row["map_id"] == map_id:
                    fn(row)
    return recs


def test_g5_judge_records_equals_decide_on_synthetic_rows(g5, prereg, judged):
    """원 행에서 읽은 판정이 같은 값의 판정 행으로 ``decide``를 부른 결과와 같다. 정책 집합은 동결 계획의 모델에서 오고, 정책 하나만
    평가하면 풀링 없이 축소된다."""
    records, p, s4, res = judged
    ref = run(g5, prereg, b=200)
    assert res["errors"] == [] and res["gates"]["G5"]["state"] == res["gates"]["G5F"]["state"] == "PASS"
    assert json.dumps(res["gates"], sort_keys=True, default=str) == json.dumps(ref["gates"], sort_keys=True, default=str)
    assert res["comparison_set"] == S5 and res["excluded"] == ["DC", "SH"] and res["policies"] == list(POLS)
    assert res["rules_commit_check"]["ok"] and res["rules_commit_check"]["rules_commit"] == g5.RULES_COMMIT
    assert res["arms"]["G5F"]["P5"]["rate1e4+f1"]["pooled"]["carried"] == 0.0           # 8.9절 이월 비율 보고용 값이 남는다
    assert set(res["arms"]["G5"]) == set(arms_of(S5)) and set(res["arms"]["G5F"]) == set(arms_of(S5))
    # 정책 하나(R1+AB)만 평가한 계획: 풀링 집합이 없고 칸 수가 줄며 같은 입력의 decide와 같다
    r1, p1, s41 = build_judge(g5, prereg, policies=("R1+AB",))
    one = go(g5, prereg, r1, p1, s41)
    ref1 = run(g5, prereg, policies=("R1+AB",), b=200)
    assert one["policies"] == ["R1+AB"] and one["gates"]["G5"]["state"] == "PASS"
    assert json.dumps(one["gates"], sort_keys=True, default=str) == json.dumps(ref1["gates"], sort_keys=True, default=str)
    # DC와 SH를 포함한 사양(S4 기록과 같은 선택)도 같은 경로로 판정된다
    full = ("MB", "MO", "DC", "SH", "KF", "KT", "IK")
    rf, pf, s4f = build_judge(g5, prereg, S=full, policies=("R1+AB",))
    big = go(g5, prereg, rf, pf, s4f)
    assert big["excluded"] == [] and big["gates"]["G5"]["general_statement_allowed"] is True and big["gates"]["G5"]["state"] == "PASS"
    assert big["gates"]["G5"]["first_line"].startswith("G5: PASS (비교 집합 MB MO DC SH KF KT IK)")


def codes_of(res):
    return {g: res["gates"][g]["codes"] for g in ("G5", "G5F")}


def test_g5_judge_records_freeze_mismatches(g5, prereg, judged1):
    """동결과 어긋나는 입력은 두 관문 모두 FAIL-FREEZE다: phase, ``phase2_freeze`` 필드와 null, 규칙 커밋, 평가 지도(S4), 평가 계획의
    팔과 칸, 소스 해시, 봉인 분할, 메타, 계획 파일, 동결 기대값이 없는 행 대조."""
    records, p, s4, _ = judged1

    def both_freeze(res, text):
        assert all("FAIL-FREEZE" in c for c in codes_of(res).values()), codes_of(res)
        assert all(res["gates"][g]["cells"] == {} for g in ("G5", "G5F"))
        assert any(text in e for e in res["errors"]), (text, res["errors"][:3])

    # phase 0이나 동결 필드가 비었거나 null이면 거부한다
    q = copy.deepcopy(p)
    q["phase"] = 0
    both_freeze(go(g5, prereg, records, q, s4), "not 2")
    q = copy.deepcopy(p)
    del q["phase2_freeze"]["expect"]
    both_freeze(go(g5, prereg, records, q, s4), "phase2_freeze.expect is missing")
    q = copy.deepcopy(p)
    q["phase2_freeze"]["tuning_plan_sha256"] = None
    both_freeze(go(g5, prereg, records, q, s4), "tuning_plan_sha256 is null")
    # null 검사는 판정이 읽는 필수 필드에만: 파일럿 보고 안의 null(단일 s_f일 때 조건별 표)은 동결 문제가 아니다
    q = copy.deepcopy(p)
    q["phase2_freeze"]["pilot_reports"] = {"c": {"rule": "single", "s_f": 4, "s_f_per_condition": None}}
    assert codes_of(go(g5, prereg, records, q, s4)) == {"G5": [], "G5F": []}
    # 동결 일정표: 없거나, 평가 지도 x 시드를 다 덮지 않거나, 규칙으로 다시 만든 값과 다르면 거부한다
    q = copy.deepcopy(p)
    q["f1"]["schedule_table"]["entries"] = "fill_before_freeze"
    both_freeze(go(g5, prereg, records, q, s4), "f1.schedule_table.entries is not a frozen table")
    q = copy.deepcopy(p)
    del q["f1"]["schedule_table"]["entries"]["office_02|14"]
    both_freeze(go(g5, prereg, records, q, s4), "keys differ from the evaluation maps x seeds")
    q = copy.deepcopy(p)
    e = q["f1"]["schedule_table"]["entries"]["factory_01|10"]
    e[0][1], e[1][1] = e[1][1], e[0][1]
    both_freeze(go(g5, prereg, records, q, s4), "differ from the rule for 1 entries")
    q = copy.deepcopy(p)
    q["f1"]["schedule_table"]["entries"]["factory_01|10"][2][0] = 5
    both_freeze(go(g5, prereg, records, q, s4), "differ from the rule for 1 entries")
    # 규칙 커밋: 상수와 다른 커밋, 규칙 커밋의 사양과 다른 가린 해시, 읽을 수 없는 규칙 커밋
    q = copy.deepcopy(p)
    q["phase2_freeze"]["rules_commit"]["commit"] = "0" * 40
    res = go(g5, prereg, records, q, s4)
    both_freeze(res, "differs from the rules commit")
    assert res["rules_commit_check"]["ok"] is False
    other = copy.deepcopy(prereg)
    other["statistics"]["alpha"] = 0.05
    both_freeze(go(g5, prereg, records, p, s4, loader=lambda c: other), "masked hash")

    def unreadable(commit):
        raise ValueError("no such commit")
    both_freeze(go(g5, prereg, records, p, s4, loader=unreadable), "cannot be read")
    # 평가 지도: S4 기록의 지도 목록이나 해시와 다르면 거부한다
    short = copy.deepcopy(s4)
    short["evaluation"]["maps"]["ids"] = short["evaluation"]["maps"]["ids"][:-1]
    both_freeze(go(g5, prereg, records, p, short), "maps differ from the S4 evaluation maps (ids)")
    rehash = copy.deepcopy(s4)
    rehash["evaluation"]["maps"]["sha256"]["office_02"] = "f" * 64
    both_freeze(go(g5, prereg, records, p, rehash), "map hashes differ")
    # S4 조정 기록과 어긋난 비교 집합(동결 계획과는 맞는다)
    both_freeze(go(g5, prereg, records, p, s4_record_for(S5 + ["DC"])), "arms.DC.include is False but the S4 tuning record says SELECTED")
    # 평가 계획: 팔이 모자라거나 7개 F0 칸과 3개 F1 칸 밖의 칸이 있거나 필수 (팔, 칸) 쌍이 없으면 거부한다
    q = copy.deepcopy(p)
    q["phase2_freeze"]["plans"]["eval"]["condition_arm"]["P5@wifi5_office+f1"] = ["P5", "wifi5_office+f1"]
    both_freeze(go(g5, prereg, records, q, s4), "are not among the 7 F0 and 3 F1 cells")
    q = copy.deepcopy(p)
    del q["phase2_freeze"]["plans"]["eval"]["condition_arm"]["KF@loss30+f1"]
    kept = [r for r in records if r["unit"]["condition"] != "KF@loss30+f1"]
    res = go(g5, prereg, kept, q, s4)
    both_freeze(res, "lacks 1 (arm, cell) pairs")
    q = copy.deepcopy(p)
    q["phase2_freeze"]["plans"]["eval"]["condition_arm"]["X@rate1e4"] = ["ZZ", "rate1e4"]
    both_freeze(go(g5, prereg, records, q, s4), "plan arms")
    # 소스 해시 문제는 호출 쪽(source_check)이 넘기고 판정기는 FAIL-FREEZE로 올린다
    both_freeze(go(g5, prereg, records, p, s4, source_problems=["arm_source_sha256 now 123 differs from the frozen 456"]), "arm_source_sha256")
    # 봉인 분할: 출력 경로, 행의 split 표지, 조각 이름
    both_freeze(g5.judge_records([], p, out_root="D:/results/test_external/eval", s4_record=s4, b=200, row_check=lambda *a: None,
                                 freeze_loader=lambda c: copy.deepcopy(prereg)), "sealed split name in the output path")
    both_freeze(go(g5, prereg, tweak(records, lambda r: r.update(split="test_arena"), cond="MB@loss30", model="R1+AB", seed=10,
                                     map_id="factory_01"), p, s4), "sealed split in the row")
    sealed_shard = copy.deepcopy(records)
    sealed_shard[0]["shard"] = "shard_test_family_0"
    both_freeze(go(g5, prereg, sealed_shard, p, s4), "plan file or shard name differs")
    # 메타(계획 번호, 하네스 해시, 지도 목록)와 계획 파일이 동결과 다르면 거부한다
    for edit, text in ((lambda r: r["meta"].update(harness_sha256="x"), "meta plan id, harness hash or maps differ"),
                       (lambda r: r["meta"].update(plan_id="other"), "meta plan id, harness hash or maps differ"),
                       (lambda r: r["meta"].update(maps=["office_02"]), "meta plan id, harness hash or maps differ"),
                       (lambda r: r.update(plan_ok=False), "plan file or shard name differs")):
        recs = copy.deepcopy(records)
        edit(recs[0])
        both_freeze(go(g5, prereg, recs, p, s4), text)
    # 기본 행 대조(동결 기대값 필요): 동결 기대값이 없으면 예외 없이 FAIL-FREEZE다
    res = g5.judge_records(records[:40], p, out_root="out", s4_record=s4, b=200, freeze_loader=lambda c: copy.deepcopy(prereg))
    assert "FAIL-FREEZE" in res["gates"]["G5"]["codes"] and len(res["errors"]) >= 40
    # 평가 계획 해시(재감사 N4): 판정기가 plans.eval과 eval_run에서 다시 계산한다. 값이 다르거나 eval_run이 없으면 FAIL-FREEZE
    q = copy.deepcopy(p)
    q["phase2_freeze"]["evaluation_plan_sha256"] = "a" * 64
    both_freeze(go(g5, prereg, records, q, s4), "differs from the value recomputed from plans.eval and eval_run")
    q = copy.deepcopy(p)
    q["phase2_freeze"]["plans"]["eval"]["shards"][0]["plan_sha256"] = "e" * 64                  # plans.eval만 바꾸면 해시가 어긋난다
    both_freeze(go(g5, prereg, records, q, s4), "differs from the value recomputed")
    q = copy.deepcopy(p)
    q["phase2_freeze"]["eval_run"]["arms"] = q["phase2_freeze"]["eval_run"]["arms"][:-1]
    both_freeze(go(g5, prereg, records, q, s4), "differs from the value recomputed")
    q = copy.deepcopy(p)
    del q["phase2_freeze"]["eval_run"]
    both_freeze(go(g5, prereg, records, q, s4), "eval_run is missing, so evaluation_plan_sha256 cannot be recomputed")
    q = copy.deepcopy(p)
    del q["phase2_freeze"]["eval_run"]["policies"]
    both_freeze(go(g5, prereg, records, q, s4), "cannot be recomputed from plans.eval and eval_run")
    q = copy.deepcopy(p)                                                                          # ik_s가 null이어도 문제가 아니다
    q["phase2_freeze"]["eval_run"]["ik_s"] = None
    assert codes_of(go(g5, prereg, records, q, s4)) == {"G5": [], "G5F": []}


def test_g5_judge_records_data_and_value_problems(g5, prereg, judged1):
    """키와 값 문제는 그 행의 관문에만 걸린다: 빠진 단위는 FAIL-DATA, 계획에 없는 조건은 FAIL-KEYS, F1 행의 ``s_f``, 일정, 체크포인트,
    로봇 번호는 FAIL-VALUE(G5F만). IK-B(판정하지 않는 절제 팔)의 읽기 문제는 기술 표만 생략한다."""
    records, p, s4, _ = judged1
    # F0 칸의 단위 하나가 없으면 G5만 FAIL-DATA
    miss = [r for r in records if not (r["unit"]["condition"] == "P5@loss30" and r["unit"]["model"] == "R1+AB" and r["unit"]["seed"] == 12)]
    res = go(g5, prereg, miss, p, s4)
    assert codes_of(res) == {"G5": ["FAIL-DATA"], "G5F": []} and res["gates"]["G5F"]["state"] == "PASS"
    # F1 칸의 단위 하나가 없으면 G5F만
    miss = [r for r in records if not (r["unit"]["condition"] == "KT@sub_ghz_lowrate+f1" and r["unit"]["seed"] == 14)]
    assert codes_of(go(g5, prereg, miss, p, s4)) == {"G5": [], "G5F": ["FAIL-DATA"]}
    # 계획에 없는 조건 이름의 단위
    recs = copy.deepcopy(records)
    recs[0]["unit"]["condition"] = "ghost@rate1e4"
    assert "FAIL-KEYS" in codes_of(go(g5, prereg, recs, p, s4))["G5"]
    # 읽기 문제: 코드가 있으면 두 관문, 없으면 그 키가 결측이다. IK-B는 기술 표만 생략한다
    res = go(g5, prereg, records, p, s4, load_problems=[{"arm": None, "priority": 1, "code": "FAIL-KEYS", "msg": "unplanned shard folder x"}])
    assert all("FAIL-KEYS" in c for c in codes_of(res).values())
    res = go(g5, prereg, records, p, s4, load_problems=[{"arm": "IK-B", "priority": 2, "code": None, "msg": "IK-B/u: unreadable"}])
    assert codes_of(res) == {"G5": [], "G5F": []} and any("IK-B omitted from the descriptive table" in e for e in res["errors"])
    # F1 행의 값: 동결 s_f와 다른 행, 로봇 번호가 N 이상인 행, 체크포인트가 없는 행은 G5F만 FAIL-VALUE
    q = copy.deepcopy(p)
    q["f1"]["s_f_rule"]["s_f"] = 5
    for entry in q["f1"]["schedule_table"]["entries"].values():   # 동결 일정표의 단계 열은 동결 s_f를 따른다
        for e in entry:
            e[0] = 5
    res = go(g5, prereg, records, q, s4)
    assert codes_of(res) == {"G5": [], "G5F": ["FAIL-VALUE"]} and any("differs from the frozen s_f 5" in e for e in res["errors"])
    bad_robot = tweak(records, lambda r: r["fault_schedule"][2].__setitem__(1, 16), cond="IK@rate1e4+f1", model="R1+AB", seed=12, map_id="office_01")
    res = go(g5, prereg, bad_robot, p, s4)
    assert codes_of(res) == {"G5": [], "G5F": ["FAIL-VALUE"]} and any("0 <= index < 16" in e for e in res["errors"])
    no_cp = tweak(records, lambda r: r["gen2"]["checkpoints"].pop("14"), cond="KF@loss30+f1", model="R1+AB", seed=11, map_id="logistics_02")
    res = go(g5, prereg, no_cp, p, s4)
    assert codes_of(res) == {"G5": [], "G5F": ["FAIL-VALUE"]} and any("checkpoint 14 missing" in e for e in res["errors"])
    # 동결 일정 표와 다른 행(재감사 R-m3, 사전등록 4절): 행의 두 구동부 고장 로봇 순서를 바꾸면(여전히 서로 다른 세 로봇) 그 행이
    # G5F만 FAIL-DATA다(FAIL-VALUE가 아니다). 같은 (조건, 지도, 시드)에서 팔 사이 일정이 다른 경우도 FAIL-DATA다.
    def swap(r):
        s = r["fault_schedule"]
        s[0][1], s[1][1] = s[1][1], s[0][1]
    swapped = tweak(records, swap, cond="KT@rate1e4+f1", model="R1+AB", seed=10, map_id="factory_01")
    res = go(g5, prereg, swapped, p, s4)
    assert codes_of(res) == {"G5": [], "G5F": ["FAIL-DATA"]} and any("differ from f1.schedule_table.entries" in e for e in res["errors"])
    assert res["gates"]["G5F"]["first_line"] == "G5F: FAIL (비교 집합 MB MO KF KT IK, DC SH 제외: 조정 실행 불가; FAIL-DATA) [개발 세트(val_v2) 새 시드 비교]"
    row = next(r for rec in swapped if rec["unit"]["condition"] == "KT@rate1e4+f1" and rec["unit"]["seed"] == 10 and rec["unit"]["model"] == "R1+AB"
               for r in rec["rows"] if r["map_id"] == "factory_01")
    flat, bad = g5.flatten_row(row, "KT", "rate1e4+f1", "R1+AB", "factory", f1=True, prereg=p)
    assert flat is None and isinstance(bad, g5.DataProblem) and issubclass(g5.DataProblem, str)          # 문자열이라 호출자는 그대로 쓴다
    both = tweak(swapped, swap, cond="IK@rate1e4+f1", model="R1+AB", seed=10, map_id="factory_01")       # 다른 팔의 같은 행도 표와 다르면 FAIL-DATA
    assert codes_of(go(g5, prereg, both, p, s4)) == {"G5": [], "G5F": ["FAIL-DATA"]}
    # 표와는 같지만 팔 사이 일정이 다른 경우는 FAIL-DATA다(표가 비어 있는 단계에서도 같은 코드): 동결 일정표를 비우고 한 팔만 바꾼다
    no_table = copy.deepcopy(p)
    no_table["f1"]["schedule_table"]["entries"] = None
    res = go(g5, prereg, swapped, no_table, s4)
    assert "FAIL-DATA" in codes_of(res)["G5F"] and any("fault schedules differ across arms" in e for e in res["errors"])
    # F0 행이 F1 키를 가지면 G5만 FAIL-VALUE
    f0_fault = tweak(records, lambda r: r.update(faults="f1"), cond="MO@rate1e4", model="R1+AB", seed=13, map_id="office_02")
    assert codes_of(go(g5, prereg, f0_fault, p, s4)) == {"G5": ["FAIL-VALUE"], "G5F": []}
    # 합성 입력이 판정에 영향을 주면 코드가 갈린다: 지식이 낮은 P5 행은 판정까지 가서 FAIL-KNOW
    low = tweak(records, lambda r: r["gen2"]["checkpoints"]["25"].update(min_robot_knowledge=0.4), cond="P5@loss30")
    assert codes_of(go(g5, prereg, low, p, s4)) == {"G5": ["FAIL-KNOW"], "G5F": []}


def test_g5_judge_operational_path(g5, prereg, tmp_path, monkeypatch):
    """운영 경로(``judge``): 대기열 종료 기록 전에는 행을 읽지 않고 거부하며, 봉인 분할 경로와 조정 중단 상태는 행을 읽지 않고
    판정한다. 종료 기록이 있으면 S3 ``read_records``로 읽는다(여기서는 합성 파일 없이 빈 폴더와 읽기 함수 바꿔치기만 쓴다)."""
    records, p, s4 = build_judge(g5, prereg, policies=("R1+AB",))
    p_file, s4_file = tmp_path / "prereg.json", tmp_path / "s4.json"
    p_file.write_text(json.dumps(p), encoding="utf-8")
    s4_file.write_text(json.dumps(s4), encoding="utf-8")
    G3 = g5.g3()
    reads = []

    def fake_read(out_root, prereg_):
        reads.append(str(out_root))
        return records, []

    monkeypatch.setattr(G3, "read_records", fake_read)
    kw = dict(prereg_path=p_file, s4_path=s4_file, b=200, freeze_loader=lambda c: copy.deepcopy(prereg), source_check=lambda pr: [])
    out = tmp_path / "eval_out"
    out.mkdir()
    # 종료 기록이 없거나 ended가 참이 아니면 행을 읽지 않고 거부한다
    for state in (None, {}, {"ended": False}, {"ended": "yes"}, {"ended": 1}):
        if state is not None:
            (out / "queue_state.json").write_text(json.dumps(state), encoding="utf-8")
        with pytest.raises(RuntimeError, match="has not ended"):
            g5.judge(out, **kw)
    assert reads == []
    # 종료 기록이 있으면 읽고 판정한다(행 대조는 동결 기대값이 필요하므로 읽은 기록은 default_row_check에서 걸린다)
    (out / "queue_state.json").write_text(json.dumps({"ended": True}), encoding="utf-8")
    res = g5.judge(out, **kw)
    assert reads == [str(out)] and "FAIL-FREEZE" in res["gates"]["G5"]["codes"] and len(res["errors"]) > 40
    # 종료 기록이 있고 읽을 기록이 없으면 모든 키가 결측이라 FAIL-DATA다(PASS가 아니다)
    monkeypatch.setattr(G3, "read_records", lambda o, pr: ([], []))
    res = g5.judge(out, **kw)
    assert all("FAIL-DATA" in c for c in codes_of(res).values()) and all(res["gates"][g]["state"] == "FAIL" for g in ("G5", "G5F"))
    # 봉인 분할 이름이 든 경로: 종료 기록과 읽기 없이 FAIL-FREEZE
    monkeypatch.setattr(G3, "read_records", lambda o, pr: pytest.fail("rows must not be read"))
    sealed = g5.judge(tmp_path / "test_family_probe", **kw)
    assert all("FAIL-FREEZE" in c for c in codes_of(sealed).values()) and any("sealed split name" in e for e in sealed["errors"])
    # 조정에서 중단된 사양: 평가 대기열 없이(출력 폴더가 없어도) 그 코드만 낸다. 조정 동결 직후 모양의 사양이다
    stop = tuned(prereg, p, selected={"status": "FAIL-INFEAS", "arm_source_sha256": "a" * 64, "reason": "no feasible P5 setting"})
    stop_file = tmp_path / "stop.json"
    stop_file.write_text(json.dumps(stop), encoding="utf-8")
    res = g5.judge(tmp_path / "never_run", **dict(kw, prereg_path=stop_file))
    assert codes_of(res) == {"G5": ["FAIL-INFEAS"], "G5F": ["FAIL-INFEAS"]} and res["gates"]["G5"]["first_line"] == (
        "G5: FAIL (비교 집합 MB MO KF KT IK, DC SH 제외: 조정 실행 불가; FAIL-INFEAS) [개발 세트(val_v2) 새 시드 비교]")
    # 무익 검사 FAIL-FUTILE은 선택 기록이 SELECTED인 채로 futility_status에만 있다
    fut = tuned(prereg, p, futility_status="FAIL-FUTILE", futility_deltas={"MB|rate1e4": 0.01})
    stop_file.write_text(json.dumps(fut), encoding="utf-8")
    assert codes_of(g5.judge(tmp_path / "never_run", **dict(kw, prereg_path=stop_file))) == {"G5": ["FAIL-FUTILE"], "G5F": ["FAIL-FUTILE"]}
    assert g5.stop_codes(fut) == ["FAIL-FUTILE"] and g5.stop_codes(p) == []
    # 출력 폴더 없이 CLI도 중단 판정을 낸다(평가 출력이 없는 상태)
    monkeypatch.delenv("MA_SLAM_GEN3_OUT", raising=False)
    assert g5.main(["judge", "--prereg", str(stop_file), "--s4-prereg", str(s4_file)]) == 0
    assert g5.main(["judge", "--prereg", str(p_file), "--s4-prereg", str(s4_file)]) == 3        # 중단 상태가 아니면 --out-root가 필요하다


FULL = ("MB", "MO", "DC", "SH", "KF", "KT", "IK")
REF = "9367e9dd6b4f4837cde2b293ead8f086d6ae0a30"
REGRESS_FAIL = {"state": "FAIL-REGRESS", "ref_commit": REF, "new_commit": "b" * 40, "shadow_base": True,
                "episodes": {"base": 300, "new": 300}, "compare_sha256": "e" * 64, "source_sha256": {"base": "f" * 64, "new": "0" * 64},
                "problems": ["env: x"]}


def first_lines(res):
    return {g: res["gates"][g]["first_line"] for g in ("G5", "G5F")}


def test_g5_judge_stop_verdicts_read_only_what_exists_at_the_stop(g5, prereg, judged1):
    """재감사 R-M1: 튜닝 중단 판정은 중단 시점에 있는 기록만 본다. 평가 동결 칸(phase 2, 평가 계획 해시, include 칸)이 비어 있어도
    FAIL-FREEZE가 붙지 않고, DC와 SH는 S4 조정 선택 상태로만 포함하거나 뺀다(사전등록 8.7절)."""
    _records, p, _s4, _ = judged1
    s4_full = s4_record_for(FULL)                                                  # S4가 DC와 SH를 모두 SELECTED
    infeas = {"status": "FAIL-INFEAS", "arm_source_sha256": "a" * 64, "reason": "P5 has no feasible setting"}
    # FAIL-INFEAS: 위상 1, include 칸은 안내 문구, 평가 계획 해시와 futility_deltas는 null. 첫 줄은 사전등록 8.7절의 모양이다
    base = tuned(prereg, p, selected=infeas)
    assert base["phase"] == 1 and "fill_before_freeze" in str(base["arms"]["DC"]["include"])
    res = go(g5, prereg, [], base, s4_full)
    assert first_lines(res) == {
        "G5": "G5: FAIL (비교 집합 MB MO DC SH KF KT IK; FAIL-INFEAS) [개발 세트(val_v2) 새 시드 비교]",
        "G5F": "G5F: FAIL (비교 집합 MB MO DC SH KF KT IK; FAIL-INFEAS) [개발 세트(val_v2) 새 시드 비교]"}
    assert codes_of(res) == {"G5": ["FAIL-INFEAS"], "G5F": ["FAIL-INFEAS"]} and res["comparison_set"] == list(FULL)
    assert res["excluded"] == [] and res["arms"] == {} and res["rules_commit_check"]["ok"] and res["stop_codes"] == ["FAIL-INFEAS"]
    assert not any("FAIL-FREEZE" in e or "is null" in e or "not 2" in e for e in res["errors"]), res["errors"]
    # DC가 S4 조정에서 SELECTED가 아니면 제외: 사유가 첫 줄에 붙고 S는 MB MO SH KF KT IK
    s4_no_dc = s4_record_for(tuple(a for a in FULL if a != "DC"))
    res = go(g5, prereg, [], base, s4_no_dc)
    assert first_lines(res)["G5"] == "G5: FAIL (비교 집합 MB MO SH KF KT IK, DC 제외: 조정 실행 불가; FAIL-INFEAS) [개발 세트(val_v2) 새 시드 비교]"
    # include 칸이 이미 채워져 있으면 S4 기록과 대조한다: 같으면 문제없고 다르면 FAIL-FREEZE가 먼저 붙는다
    filled = copy.deepcopy(base)
    filled["arms"]["DC"]["include"], filled["arms"]["SH"]["include"] = True, True
    assert codes_of(go(g5, prereg, [], filled, s4_full)) == {"G5": ["FAIL-INFEAS"], "G5F": ["FAIL-INFEAS"]}
    res = go(g5, prereg, [], filled, s4_no_dc)
    assert codes_of(res)["G5"] == ["FAIL-FREEZE", "FAIL-INFEAS"] and any("arms.DC.include is True but" in e for e in res["errors"])
    assert res["excluded"] == ["DC"]                                                # S는 여전히 S4 기록에서 읽는다
    # S4 기록에 DC나 SH 항목이 없으면 비교 집합을 만들 수 없다
    broken = copy.deepcopy(s4_full)
    del broken["phase2_freeze"]["selected"]["literature"]["SH"]
    res = go(g5, prereg, [], base, broken)
    assert codes_of(res)["G5"] == ["FAIL-FREEZE", "FAIL-INFEAS"] and any("literature.SH" in e for e in res["errors"])
    # 위상: 조정 동결 뒤여야 한다(0은 FAIL-REGRESS만 허용). 위상 2도 받는다
    zero = copy.deepcopy(base)
    zero["phase"] = 0
    res = go(g5, prereg, [], zero, s4_full)
    assert codes_of(res)["G5"] == ["FAIL-FREEZE", "FAIL-INFEAS"] and any("not 1 or 2" in e for e in res["errors"])
    two = copy.deepcopy(base)
    two["phase"] = 2
    assert codes_of(go(g5, prereg, [], two, s4_full))["G5"] == ["FAIL-INFEAS"]
    # 조정 동결이 쓴 필드가 없거나 null이면 FAIL-FREEZE(평가 동결 칸은 요구하지 않는다)
    for name, edit, text in (("tuning_plan_sha256", lambda f: f.pop("tuning_plan_sha256"), "phase2_freeze.tuning_plan_sha256 is missing"),
                             ("source_hashes", lambda f: f.update(source_hashes=None), "source_hashes is null"),
                             ("status", lambda f: f.update(status=None), "status is null"),
                             ("rules_commit", lambda f: f.pop("rules_commit"), "rules_commit is missing"),
                             ("plans", lambda f: f.update(plans={}), "plans.tune is missing"),
                             ("expect", lambda f: f.pop("expect"), "phase2_freeze.expect is missing"),
                             ("plans.tune null", lambda f: f["plans"].update(tune={"shards": [{"transport": None}]}), "plans.tune.shards[0].transport is null")):
        bad = copy.deepcopy(base)
        edit(bad["phase2_freeze"])
        res = go(g5, prereg, [], bad, s4_full)
        assert codes_of(res)["G5"] == ["FAIL-FREEZE", "FAIL-INFEAS"] and any(text in e for e in res["errors"]), (name, res["errors"])
    # 선택 기록의 reason은 null이어도 된다(허용 키). 규칙 커밋 가린 해시는 중단 상태에서도 대조한다
    nullable = tuned(prereg, p, selected=dict(infeas, reason=None))
    assert codes_of(go(g5, prereg, [], nullable, s4_full))["G5"] == ["FAIL-INFEAS"]
    other = copy.deepcopy(prereg)
    other["statistics"]["alpha"] = 0.05
    res = go(g5, prereg, [], base, s4_full, loader=lambda c: other)
    assert codes_of(res)["G5"] == ["FAIL-FREEZE", "FAIL-INFEAS"] and res["rules_commit_check"]["ok"] is False
    wrong = copy.deepcopy(base)
    wrong["phase2_freeze"]["rules_commit"]["commit"] = "0" * 40
    assert codes_of(go(g5, prereg, [], wrong, s4_full))["G5"] == ["FAIL-FREEZE", "FAIL-INFEAS"]
    sealed = g5.judge_records([], base, out_root="D:/results/test_external/x", s4_record=s4_full, b=200, freeze_loader=lambda c: copy.deepcopy(prereg))
    assert codes_of(sealed)["G5"] == ["FAIL-FREEZE", "FAIL-INFEAS"] and any("sealed split name" in e for e in sealed["errors"])


def test_g5_judge_stop_verdicts_for_futility_and_regress(g5, prereg, judged1):
    """무익 검사의 FAIL-FUTILE과 FAIL-DATA는 ``futility_status``에서, FAIL-REGRESS는 ``regress.state``에서 읽는다. FAIL-REGRESS는 위상 0이어도
    회귀 기록만 있으면 된다. 선택 기록이 SELECTED인 채로 무익 중단이 나오고, 코드가 둘 이상이면 FAIL_ORDER 순서로 적는다."""
    _records, p, _s4, _ = judged1
    s4_full = s4_record_for(FULL)
    line = lambda codes: f"G5: FAIL (비교 집합 MB MO DC SH KF KT IK; {codes}) [개발 세트(val_v2) 새 시드 비교]"   # noqa: E731
    sel = {"status": "SELECTED", "arm_source_sha256": "a" * 64}
    deltas = {"MB|rate1e4": 0.02, "KF|sub_ghz_lowrate": 0.03}
    # FAIL-FUTILE: futility_deltas가 같이 쓰인다. 없거나 null이 있으면 FAIL-FREEZE
    fut = tuned(prereg, p, selected=sel, futility_status="FAIL-FUTILE", futility_deltas=deltas)
    res = go(g5, prereg, [], fut, s4_full)
    assert first_lines(res)["G5"] == line("FAIL-FUTILE") and codes_of(res) == {"G5": ["FAIL-FUTILE"], "G5F": ["FAIL-FUTILE"]}
    assert not any("FAIL-FREEZE" in e or "is null" in e for e in res["errors"])
    for bad, text in ((None, "futility_deltas is not a non-empty table"), ({}, "futility_deltas is not a non-empty table"),
                      ({"MB|rate1e4": None}, "futility_deltas.MB|rate1e4 is null")):
        res = go(g5, prereg, [], tuned(prereg, p, selected=sel, futility_status="FAIL-FUTILE", futility_deltas=bad), s4_full)
        assert codes_of(res)["G5"] == ["FAIL-FREEZE", "FAIL-FUTILE"] and any(text in e for e in res["errors"])
    # futility FAIL-DATA(CUR 식별 불일치 등): futility_deltas가 null이어도 되고 문제 목록이 오류 칸에 남는다
    dat = tuned(prereg, p, selected=sel, futility_status="FAIL-DATA", futility_problems=["CUR identity differs"])
    res = go(g5, prereg, [], dat, s4_full)
    assert first_lines(res)["G5"] == line("FAIL-DATA") and codes_of(res)["G5F"] == ["FAIL-DATA"]
    assert dat["phase2_freeze"]["futility_deltas"] is None and any("CUR identity differs" in e for e in res["errors"])
    assert "FAIL-FREEZE" not in codes_of(res)["G5"]
    # 정상(PASS)이면 중단이 아니다: 중단 코드가 없고 평가 동결 칸이 없으므로 일반 경로가 FAIL-FREEZE를 낸다
    assert g5.stop_codes(tuned(prereg, p, selected=sel, futility_status="PASS", futility_deltas=deltas)) == []
    # 코드가 둘 이상이면 FAIL_ORDER 순서(INFEAS가 FUTILE보다 앞)
    both = tuned(prereg, p, selected={"status": "FAIL-INFEAS", "reason": "r", "arm_source_sha256": "a" * 64},
                 futility_status="FAIL-FUTILE", futility_deltas=deltas)
    assert g5.stop_codes(both) == ["FAIL-INFEAS", "FAIL-FUTILE"] and first_lines(go(g5, prereg, [], both, s4_full))["G5"] == line("FAIL-INFEAS FAIL-FUTILE")
    # FAIL-REGRESS: 위상 0, 조정 동결 필드 없음(회귀는 조정 동결 앞이다)
    zero = copy.deepcopy(prereg)
    for a in ("DC", "SH"):
        zero["arms"][a]["include"] = prereg["arms"][a]["include"]
    zero["phase2_freeze"]["regress"] = copy.deepcopy(REGRESS_FAIL)
    assert zero["phase"] == 0 and zero["phase2_freeze"]["selected"] is None and g5.stop_codes(zero) == ["FAIL-REGRESS"]
    res = go(g5, prereg, [], zero, s4_full)
    assert first_lines(res)["G5"] == line("FAIL-REGRESS") and codes_of(res) == {"G5": ["FAIL-REGRESS"], "G5F": ["FAIL-REGRESS"]}
    assert res["rules_commit_check"]["ok"] and not any("FAIL-FREEZE" in e or "not 1 or 2" in e for e in res["errors"]), res["errors"]
    # 회귀 기록이 없거나 null이 있으면 FAIL-FREEZE(``selected.status``만 FAIL-REGRESS인 손 편집도 같다)
    hand = copy.deepcopy(zero)
    hand["phase2_freeze"]["regress"] = None
    hand["phase2_freeze"]["selected"] = {"status": "FAIL-REGRESS", "reason": "r"}
    res = go(g5, prereg, [], hand, s4_full)
    assert codes_of(res)["G5"] == ["FAIL-FREEZE", "FAIL-REGRESS"] and any("regress is missing" in e for e in res["errors"])
    nulled = copy.deepcopy(zero)
    nulled["phase2_freeze"]["regress"]["new_commit"] = None
    res = go(g5, prereg, [], nulled, s4_full)
    assert codes_of(res)["G5"] == ["FAIL-FREEZE", "FAIL-REGRESS"] and any("regress.new_commit is null" in e for e in res["errors"])
    # PASS 기록은 중단이 아니다. 모양이 틀린 사양은 중단이 아니다(일반 경로가 FAIL-FREEZE를 낸다)
    assert g5.stop_codes(dict(zero, phase2_freeze=dict(zero["phase2_freeze"], regress=dict(REGRESS_FAIL, state="PASS")))) == []
    assert g5.stop_codes({"phase2_freeze": None}) == [] and g5.stop_codes({}) == []
