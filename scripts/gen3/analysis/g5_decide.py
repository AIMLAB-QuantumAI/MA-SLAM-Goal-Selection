"""S5 판정기: 관문 G5(F0 일곱 칸)와 G5F(F1 세 칸)(`docs/research/proposal/20261215_s5_prereg.json` ``g5``, ``g5f``, ``statistics``,
``futility``, ``freeze_mask``, 명세 6.4절 시험 목록). 결과 행을 읽기만 한다.

재사용(``g4_decide.py``, ``g2_decide.py``, ``g3_decide.py``는 고치지 않는다)
- ``g4_decide.Data``, ``cell``, ``effect``, ``flatten_row``: 색인 행렬 하나를 모든 칸에 쓰는 비와 재표집, 칸 값, 값 규칙.
- ``g2_decide``: +∞ 분위수, p값, Holm, 무악화 칸, 교환 완료율 형 검사.
확장: 비교 집합 S와 N을 인자로 받고(고정 상수 ``LITERATURE``에 기대지 않는다), 우월 칸이 두 목표 조건, H37 무회귀(FAIL-REG), K_f10 지식 칸,
F1 상대 검열 칸, 교환 완료율은 MB, MO, DC, SH에만, C2 바이트 칸과 C4 칸, 기준선별 C3 문장 자격, 첫 줄의 비교 집합과 제외 팔, F1 일정의
팔 사이 동일성(FAIL-DATA), 무익 검사 (i)(ii)와 CUR 동일성 검사, 규칙 커밋 가린 해시 대조(FAIL-FREEZE).

범위. 이 파일은 판정 행(:func:`table_keys`)에서 통계 판정을 한다. 결과 폴더의 원 행을 읽어 동결 계획과 맞추는 단계(g4의 ``judge_records``에 해당)는
S5 평가 계획의 동결 구조가 정해지면 붙인다(:func:`flatten_row`가 원 행 하나의 값 규칙을 이미 검사한다).

사용:
    python scripts/gen3/analysis/g5_decide.py freeze-check [--prereg <사양>] [--reference-file <규칙 커밋의 사양 JSON>]
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import re
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261215_s5_prereg.json"
PREREG_RELPATH = "docs/research/proposal/20261215_s5_prereg.json"
B_DEFAULT = 10_000
SEED = 20261201
ALPHA = 0.025
NI_MARGIN = 1.05
KNOW_MARGIN = 0.95
BCENS_LIMIT = 0.25
XCHG_LIMIT = 0.50
CENS_SLACK, CENS_CAP = 0.02, 0.05
XCHG_CONDITION = "rate1e4"
POLICIES = ("R1", "R1+AB")
GATES = ("G5", "G5F")
PROPOSED, H37, CUR = "P5", "H37", "CUR"
#: 비교 집합 S의 표준 순서(첫 줄과 표에 쓴다). DC와 SH는 S4 조정 상태에 따라 들어온다.
S_ORDER = ("MB", "MO", "DC", "SH", "KF", "KT", "IK")
S_REQUIRED = ("MB", "MO", "KF", "KT", "IK")
EXCHANGE_ARMS = ("MB", "MO", "DC", "SH")
OPTIONAL_ARM = "IK-B"
F1_KINDS = ("actuator_failed", "actuator_failed", "shutdown")
F1_POST_FAULT_GAP = 10
FAULT_ROW_KEYS = ("faults", "fault_spec", "fault_spec_sha256", "fault_schedule", "fault_events")
#: 실패 코드 표시 순서(사전등록 ``g5.fail_codes_display_order``). G5F는 FAIL-BCENS와 FAIL-XCHG를 판정하지 않는다.
FAIL_ORDER = ("FAIL-FREEZE", "FAIL-REGRESS", "FAIL-INFEAS", "FAIL-FUTILE", "FAIL-DATA", "FAIL-KEYS", "FAIL-VALUE",
              "FAIL-BCENS", "FAIL-XCHG", "FAIL-PERF", "FAIL-NEG", "FAIL-REG", "FAIL-CENS", "FAIL-KNOW")
NOT_AT_F1 = ("FAIL-BCENS", "FAIL-XCHG")
LABEL = "개발 세트(val_v2) 새 시드 비교"
EXCLUDE_REASON = "조정 실행 불가"
#: 무익 검사(사전등록 ``futility``)
FUTILITY_I_CONDITION = "sub_ghz_lowrate"
FUTILITY_II_CONDITIONS = ("rate1e4", "sub_ghz_lowrate")
DELTA_LIMIT = 0.05
TUNING_EPISODES = 84

_MODS: Dict[str, Any] = {}


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"g5_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def g4():
    return _module("g4_decide", "scripts/gen3/analysis/g4_decide.py")


def g3():
    return g4().g3()


def g2():
    return g4().g2()


def s4tune():
    return g4().s4tune()


def load_prereg(path: Optional[Path] = None) -> Dict[str, Any]:
    return json.loads(Path(path or PREREG_PATH).read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------------ 사양과 칸 정의
def f1_label(cond: str) -> str:
    """F1 칸 라벨(사전등록 ``fault_axis.cell_label_rule``): ``<조건>+f1``."""
    return f"{cond}+f1"


def strata(prereg: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """관문별 칸 정의. G5는 F0 일곱 조건, G5F는 F1 세 조건(라벨 ``<조건>+f1``)."""
    ev = prereg["evaluation"]
    f1 = [f1_label(c) for c in ev["faults"]["F1"]]
    return {"G5": {"conds": list(ev["conditions"]), "sup": list(prereg["g5"]["superiority"]["conditions"]), "kfield": "k25",
                   "cap": CENS_CAP, "f1": False},
            "G5F": {"conds": f1, "sup": list(prereg["g5f"]["superiority"]["conditions"]), "kfield": "kf10", "cap": None,
                    "f1": True}}


def spec_problems(prereg: Mapping[str, Any]) -> List[str]:
    """사양 JSON과 이 판정기 상수의 어긋남(FAIL-FREEZE). 키가 없어도 예외를 내지 않는다."""
    out: List[str] = []
    st = prereg.get("statistics") or {}
    for key, want in (("alpha", ALPHA), ("ni_margin", NI_MARGIN), ("know_margin", KNOW_MARGIN), ("B", B_DEFAULT),
                      ("baseline_censoring_limit", BCENS_LIMIT), ("exchange_limit", XCHG_LIMIT)):
        if st.get(key) != want:
            out.append(f"statistics.{key} {st.get(key)!r} differs from the judge's {want!r}")
    if str(SEED) not in str(st.get("rng", "")):
        out.append(f"statistics.rng does not name the seed {SEED}")
    g5 = prereg.get("g5") or {}
    if tuple(g5.get("fail_codes_display_order") or ()) != FAIL_ORDER:
        out.append("g5.fail_codes_display_order differs from the judge's code order")
    ev = prereg.get("evaluation") or {}
    if tuple(ev.get("seeds") or ()) != (10, 11, 12, 13, 14):
        out.append(f"evaluation.seeds {ev.get('seeds')!r} differ from 10-14")
    f1 = list((ev.get("faults") or {}).get("F1") or [])
    if not f1 or not set(f1) <= set(ev.get("conditions") or ()):
        out.append("evaluation.faults.F1 is not a subset of evaluation.conditions")
    sup0 = list(((g5.get("superiority") or {}).get("conditions")) or [])
    sup1 = list((((prereg.get("g5f") or {}).get("superiority")) or {}).get("conditions") or [])
    if sup0 != [XCHG_CONDITION, "sub_ghz_lowrate"]:
        out.append(f"g5.superiority.conditions {sup0!r} differ from the judge's")
    if sup1 != [f1_label(c) for c in sup0]:
        out.append(f"g5f.superiority.conditions {sup1!r} are not the F1 labels of the G5 target conditions")
    return out


def table_keys() -> Tuple[str, ...]:
    """판정 행의 키: g4 판정 행(S3 판정 행 + 교환 완료율) + K_f10, 고장 일정, 고장 사건 일치 표지(F0 행은 None, None, True)."""
    return tuple(g4().table_keys()) + ("kf10", "schedule", "events_ok")


def pol_sets(policies: Sequence[str]) -> Tuple[Tuple[str, Tuple[str, ...]], ...]:
    """정책 집합. 두 정책이면 R1, R1+AB, pooled. 정책 하나만 평가했으면 풀링 집합을 버리고 그 정책 하나(축소 규칙)."""
    pols = tuple(policies)
    if len(pols) == 1:
        return ((pols[0], pols),)
    return tuple((p, (p,)) for p in pols) + (("pooled", pols),)


# ------------------------------------------------------------------------------------------------ 원 행 -> 판정 행
def flatten_row(row: Mapping[str, Any], arm: str, cond: str, policy: str, family: str, *, f1: bool = False
                ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """원 행 하나의 값 규칙(g4 ``flatten_row`` + F1 규칙). ``cond``는 칸 라벨이다(F1이면 ``<조건>+f1``). F0 행에는 고장 키가 없어야
    하고, F1 행은 ``faults == 'f1'``, ``fault_spec.s_f``, 서로 다른 로봇 셋의 일정(구동부 고장 2 + 셧다운 1, 모두 ``s_f``), 사건 목록,
    ``steps``, 그리고 결정 ``s_f`` + 10의 시점 기록(``decision``, ``carried``, ``min_robot_knowledge``)을 가져야 한다.
    ``kf10``은 그 시점의 최소 로봇 지식이고 일찍 끝난 에피소드의 이월 값(``carried``)도 같은 방식으로 읽는다."""
    flat, bad = g4().flatten_row(row, arm, cond, policy, family)
    if bad:
        return None, bad
    out = dict(flat, kf10=None, schedule=None, events_ok=True)
    present = [k for k in FAULT_ROW_KEYS if k in row]
    if not f1:
        return (None, f"an F0 row carries fault keys {present}") if present else (out, None)
    G3 = g3()
    spec = row.get("fault_spec")
    if row.get("faults") != "f1" or not isinstance(spec, Mapping) or not G3.is_int(spec.get("s_f")) or int(spec["s_f"]) < 0:
        return None, "an F1 row needs faults == 'f1' and fault_spec.s_f (a non-negative integer)"
    s_f = int(spec["s_f"])
    sched, events, steps = row.get("fault_schedule"), row.get("fault_events"), row.get("steps")
    if not (isinstance(sched, (list, tuple)) and len(sched) == 3
            and all(isinstance(e, (list, tuple)) and len(e) == 3 and G3.is_int(e[0]) and G3.is_int(e[1])
                    and isinstance(e[2], str) for e in sched)):
        return None, "fault_schedule is not three (step, agent, kind) entries"
    if (tuple(e[2] for e in sched) != F1_KINDS or any(int(e[0]) != s_f for e in sched)
            or any(int(e[1]) < 0 for e in sched) or len({int(e[1]) for e in sched}) != 3):
        return None, "fault_schedule is not two actuator_failed and one shutdown of three distinct robots at s_f"
    if not isinstance(events, (list, tuple)) or not G3.is_int(steps) or int(steps) < 1:
        return None, "fault_events is not a list or steps is not a positive integer"
    cp = G3.dig(row, "gen2", "checkpoints", str(s_f + F1_POST_FAULT_GAP))
    if (not isinstance(cp, Mapping) or not G3.is_int(cp.get("decision")) or int(cp["decision"]) != s_f + F1_POST_FAULT_GAP
            or not isinstance(cp.get("carried"), (bool, np.bool_))):
        return None, f"checkpoint {s_f + F1_POST_FAULT_GAP} missing, decision differs or carried is not a bool"
    k = cp.get("min_robot_knowledge")
    if not G3.is_number(k) or not 0.0 <= float(k) <= 1.0:
        return None, f"min_robot_knowledge at checkpoint {s_f + F1_POST_FAULT_GAP} is not a finite number in [0, 1]"
    # 사건은 결정 s_f가 실행된 에피소드(steps > s_f)에만 있고, 그 에피소드에서는 일정과 같은 (로봇, 종류) 셋이 s_f에 나타난다.
    want = sorted((int(a), str(kd)) for _s, a, kd in sched) if int(steps) > s_f else []
    ok = (len(events) == len(want) and all(isinstance(e, Mapping) and e.get("step") == s_f for e in events)
          and sorted((e.get("agent_index"), str(e.get("kind")).lower()) for e in events if isinstance(e, Mapping)) == want)
    out.update(kf10=float(k), schedule=tuple((int(a), int(b), str(c)) for a, b, c in sched), events_ok=bool(ok))
    return out, None


# ------------------------------------------------------------------------------------------------ 칸
def _holm_family(p_by_key: Mapping[str, float], order: Sequence[str]) -> List[str]:
    return g2().holm(dict(p_by_key), list(order), ALPHA)


def gate(data, prereg: Mapping[str, Any], gname: str, S: Sequence[str], N: Sequence[str], policies: Sequence[str],
         proposed: str = PROPOSED, h37: str = H37) -> Tuple[List[str], Dict[str, Any], Dict[str, Any]]:
    """G5 또는 G5F의 칸. ``S``(우월과 무악화 대상)와 ``N``(검열과 지식 대상 = S + H37)은 인자다(고정 상수에 기대지 않는다).
    돌려주는 값은 (코드, 칸, 부가: 개별 문장, C2, C4, C3). 칸 키는 g4 ``gate_g2r``와 같다(``<조건>|<기준선>|<집합>``)."""
    G4, G = g4(), g2()
    st = strata(prereg)[gname]
    f1, conds, sup, kfield = st["f1"], st["conds"], st["sup"], st["kfield"]
    sets, pooled, P = pol_sets(policies), tuple(policies), proposed
    cells: Dict[str, Dict[str, Any]] = {k: {} for k in ("superiority", "no_harm", "regression", "censoring", "knowledge",
                                                        "baseline_censoring", "exchange")}
    xchg_bad: List[str] = []
    for base in S:                                                   # 교환 완료율은 MB, MO, DC, SH에만(F0)
        if f1 or base not in EXCHANGE_ARMS:
            continue
        per = {}
        for p in pooled:
            ex = [data.row(base, XCHG_CONDITION, p, m, s)["exchange"] for m in data.map_ids for s in data.seeds]
            per[p] = {"num": int(sum(v[0] for v in ex)), "den": int(sum(v[1] for v in ex))}
        num, den = sum(v["num"] for v in per.values()), sum(v["den"] for v in per.values())
        ok = den > 0 and num / den >= XCHG_LIMIT
        cells["exchange"][base] = {"num": num, "den": den, "rate": num / den if den else None, "per_policy": per, "pass": bool(ok)}
        if not ok:
            xchg_bad.append(base)
    for base in S:
        for cond in sup:                                             # 우월: 풀링, 모든 칸에서 p_sup ≤ 0.025(교집합-합집합)
            c = G4.cell(data, [P], [base], cond, pooled)
            cells["superiority"][f"{cond}|{base}"] = dict(c, **{"pass": bool(c["p_sup"] <= ALPHA)})
        for cond in conds:
            for label, pols in sets:                                 # 무악화(S), 무회귀(H37), 지식(N)
                c = G4.cell(data, [P], [base], cond, pols)
                cells["no_harm"][f"{cond}|{base}|{label}"] = dict(
                    c, **{"pass": bool(G.no_worse_cell(c["p_ni"], c["p_worse"], c["point"]))})
            for p in policies:
                cb = data.censor_rate(base, cond, p)
                cells["baseline_censoring"][f"{cond}|{base}|{p}"] = {"c_B": cb, "pass": bool(cb <= BCENS_LIMIT)}
    for cond in conds:
        for label, pols in sets:
            c = G4.cell(data, [P], [h37], cond, pols)
            cells["regression"][f"{cond}|{h37}|{label}"] = dict(c, **{"pass": bool(G.no_worse_cell(c["p_ni"], c["p_worse"], c["point"]))})
    for base in N:
        for cond in conds:
            for label, pols in sets:
                kp, kd = data.ratio([P], [base], cond, pols, kfield)
                p_kni = G.p_at_most(kd, KNOW_MARGIN)
                cells["knowledge"][f"{cond}|{base}|{label}"] = {"point": kp, "ci": G4.interval(kd), "p_kni": p_kni,
                                                                "pass": bool(p_kni <= ALPHA)}
            for p in policies:
                ch, cb = data.censor_rate(P, cond, p), data.censor_rate(base, cond, p)
                limit = cb + CENS_SLACK if st["cap"] is None else min(cb + CENS_SLACK, st["cap"])
                cells["censoring"][f"{cond}|{base}|{p}"] = {f"c_{P}": ch, "c_B": cb, "pass": bool(ch <= limit + 1e-12)}
    parts = [("baseline_censoring", "FAIL-BCENS"), ("exchange", "FAIL-XCHG"), ("superiority", "FAIL-PERF"),
             ("no_harm", "FAIL-NEG"), ("regression", "FAIL-REG"), ("censoring", "FAIL-CENS"), ("knowledge", "FAIL-KNOW")]
    codes = [code for part, code in parts if not (f1 and code in NOT_AT_F1) and not all(v["pass"] for v in cells[part].values())]
    # 개별 문장: 우월 칸 전체의 Holm 가족(|S| x 2 칸, 0.025). 개별 문장은 기준선의 두 칸이 모두 기각될 때만이다.
    order = [f"{cond}|{base}" for base in S for cond in sup]
    rejected = _holm_family({k: cells["superiority"][k]["p_sup"] for k in order}, order)
    statements = [b for b in S if all(f"{c}|{b}" in rejected for c in sup) and b not in xchg_bad]
    extra: Dict[str, Any] = {"statements": statements, "holm_family_size": len(order), "holm_rejected": rejected,
                             "exchange_skipped": [a for a in list(S) + [h37] if a not in EXCHANGE_ARMS or f1]}
    if not f1:
        c2, c4 = {}, {}
        for base in S:                                               # C2: 바이트 비의 p_c2 = (1 + #{R*_bytes ≥ 1.00}) / (B + 1)
            for cond in sup:
                pt, dr = data.ratio([P], [base], cond, pooled, "bapp")
                p_c2 = G.p_at_least(dr, 1.0)
                c2[f"{cond}|{base}"] = {"point": pt, "ci": G4.interval(dr), "p_c2": p_c2, "supported": bool(p_c2 <= ALPHA)}
        c2_rej = _holm_family({k: v["p_c2"] for k, v in c2.items()}, order)
        extra["c2"] = {"cells": c2, "holm_rejected": c2_rej, "gating": False,
                       "statements": [b for b in S if all(f"{c}|{b}" in c2_rej for c in sup)]}
        for cond in sup:                                             # C4: P5 대 H37, 두 칸만의 Holm 가족
            c = G4.cell(data, [P], [h37], cond, pooled)
            c4[cond] = dict(c, **{"p_sup": c["p_sup"]})
        c4_rej = _holm_family({k: v["p_sup"] for k, v in c4.items()}, list(sup))
        extra["c4"] = {"cells": c4, "holm_rejected": c4_rej, "gating": False,
                       "reduced_d95": {c: c in c4_rej for c in sup}}
    else:
        # C3 문장 자격: 기준선의 F1 검열이 두 목표 F1 조건 모두에서 정책별로 0.25 이하(판정 칸이 아니다)
        c3 = {}
        for base in S:
            rates = {f"{cond}|{p}": data.censor_rate(base, cond, p) for cond in sup for p in policies}
            c3[base] = {"c_B": rates, "eligible": bool(all(v <= BCENS_LIMIT for v in rates.values())),
                        "per_policy": {p: bool(all(rates[f"{cond}|{p}"] <= BCENS_LIMIT for cond in sup)) for p in policies}}
        ref = {f"{cond}|{p}": {"P5": data.censor_rate(P, cond, p),
                               "CUR": data.censor_rate(CUR, cond, p) if (CUR, cond, p, data.map_ids[0], data.seeds[0]) in data.rows else None}
               for cond in sup for p in policies}
        extra["c3"] = {"bases": c3, "reference_rates": ref, "gating": False,
                       "descriptive_p5_over_h37": {c: data.ratio([P], [h37], c, pooled)[0] for c in sup}}
    return codes, cells, extra


def count_cells(cells: Mapping[str, Mapping[str, Any]], f1: bool = False) -> Dict[str, int]:
    out = {k: len(v) for k, v in cells.items()}
    out["total"] = sum(out.values())
    return out


def first_line(gname: str, state: str, S: Sequence[str], excluded: Sequence[str] = (), codes: Sequence[str] = (),
               reason: str = EXCLUDE_REASON) -> str:
    """첫 줄(사전등록 ``g5.first_line_format``): ``G5: PASS (비교 집합 MB MO KF KT IK, DC SH 제외: 조정 실행 불가) [개발 세트(val_v2)
    새 시드 비교]``. 제외된 팔과 사유는 제외가 있을 때만, 실패 코드는 있을 때만 적는다."""
    inner = "비교 집합 " + " ".join(S)
    if excluded:
        inner += f", {' '.join(excluded)} 제외: {reason}"
    if codes:
        inner += f"; {' '.join(codes)}"
    return f"{gname}: {state} ({inner}) [{LABEL}]"


def _verdict(gname: str, codes: Iterable[str], cells: Mapping[str, Any], S: Sequence[str], excluded: Sequence[str],
             reason: str = EXCLUDE_REASON, **extra: Any) -> Dict[str, Any]:
    present = set(codes)
    ordered = [c for c in FAIL_ORDER if c in present and not (gname == "G5F" and c in NOT_AT_F1)]
    state = "PASS" if not ordered else "FAIL"
    general = (not excluded) and state == "PASS"
    return {"state": state, "codes": ordered, "first_line": first_line(gname, state, S, excluded, ordered, reason),
            "comparison_set": list(S), "excluded": list(excluded), "cells": dict(cells),
            "general_statement_allowed": bool(general), **extra}


def arm_table(data, arms: Sequence[str], conds: Sequence[str], policies: Sequence[str], fields: Sequence[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for arm in arms:
        out[arm] = {}
        for cond in conds:
            out[arm][cond] = {}
            for label, pols in pol_sets(policies):
                row = {f: float(np.mean(data.values(arm, cond, pols, f))) for f in fields}
                n = len(data.map_ids) * len(data.seeds) * len(pols)
                row["censored"] = sum(bool(data.row(arm, cond, p, m, s)["censored"]) for p in pols
                                      for m in data.map_ids for s in data.seeds) / n
                out[arm][cond][label] = row
    return out


# ------------------------------------------------------------------------------------------------ 판정
def decide(table: Sequence[Mapping[str, Any]], maps: Sequence[Tuple[str, str]], prereg: Mapping[str, Any], *,
           S: Optional[Sequence[str]] = None, policies: Sequence[str] = POLICIES, b: int = B_DEFAULT,
           excluded: Sequence[str] = (), ik_b: bool = False, pre_codes: Optional[Mapping[str, Sequence[str]]] = None,
           errors: Optional[List[str]] = None, present_keys: Iterable[tuple] = (),
           exclusion_reason: str = EXCLUDE_REASON) -> Dict[str, Any]:
    """판정 행(:func:`table_keys`)의 G5와 G5F. 필수 팔은 P5, H37, CUR와 ``S``다(``ik_b``이면 IK-B를 기술 표에만 더한다).
    ``S``의 기본은 필수 다섯(MB, MO, KF, KT, IK)이고 DC, SH는 S4 조정에서 선택될 때 넣는다. ``policies``는 평가한 정책(축소 규칙으로
    R1+AB 하나일 수 있다). 관문마다 입력 완전성(FAIL-KEYS, FAIL-DATA)과 F1 일정의 팔 사이 동일성(FAIL-DATA)을 먼저 보고, 그 관문에
    코드가 없을 때만 통계를 낸다. ``b``는 시험 전용이다."""
    errors = list(errors or [])
    S = [a for a in S_ORDER if a in set(S if S is not None else S_REQUIRED)]
    N = list(S) + [H37]
    codes = {g: list((pre_codes or {}).get(g, ())) for g in GATES}
    drift = spec_problems(prereg)
    if drift:
        errors += [f"prereg spec: {m}" for m in drift]
        for g in GATES:
            codes[g].append("FAIL-FREEZE")
    missing_s = sorted(set(S_REQUIRED) - set(S))
    if missing_s:
        errors.append(f"comparison set lacks the required arms {missing_s}")
        for g in GATES:
            codes[g].append("FAIL-FREEZE")
    policies = tuple(policies)
    st = strata(prereg)
    seeds = [int(s) for s in prereg["evaluation"]["seeds"]]
    maps = sorted((str(m), str(f)) for m, f in maps)
    family = dict(maps)
    required = [PROPOSED, H37, CUR] + list(S)
    allowed = set(required) | ({OPTIONAL_ARM} if ik_b else set())
    stratum_of = {c: g for g in GATES for c in st[g]["conds"]}
    keys_expected = set(table_keys())
    seen: Dict[tuple, Mapping[str, Any]] = {}
    bad_arms: set = set()

    def flag(cond: Optional[str], code: str, msg: str) -> None:
        errors.append(msg)
        for g in ([stratum_of[cond]] if cond in stratum_of else GATES):
            codes[g].append(code)

    for n, r in enumerate(table):
        if not isinstance(r, Mapping) or set(r) != keys_expected:
            flag(None, "FAIL-KEYS", f"table row {n}: keys")
            continue
        arm, cond = r["arm"], r["cond"]
        key = (arm, cond, r["policy"], r["map_id"], int(r["seed"]))
        if (arm not in allowed or cond not in stratum_of or r["policy"] not in policies or key[4] not in seeds
                or r["family"] != family.get(r["map_id"]) or key in seen):
            flag(cond, "FAIL-KEYS", f"table row {n}: key {key} duplicate or outside the plan")
            bad_arms.add(arm)
            continue
        if arm in S and arm in EXCHANGE_ARMS and cond == XCHG_CONDITION and not g2().exchange_ok(r["exchange"]):
            flag(cond, "FAIL-VALUE", f"table row {n}: exchange completion of {arm} at {cond} is not [numerator, denominator]")
            bad_arms.add(arm)
            continue
        seen[key] = r
    schedules: Dict[tuple, set] = {}
    for key, r in seen.items():
        if stratum_of[key[1]] == "G5F":
            if r["schedule"] is None or r["kf10"] is None:
                flag(key[1], "FAIL-DATA", f"F1 row {key}: schedule or kf10 missing")
                continue
            schedules.setdefault((key[1], key[3], key[4]), set()).add(tuple(r["schedule"]))
            if r["events_ok"] is not True:
                flag(key[1], "FAIL-DATA", f"F1 row {key}: fault_events do not match fault_schedule")
        elif r["schedule"] is not None or r["kf10"] is not None:
            flag(key[1], "FAIL-VALUE", f"F0 row {key}: carries F1 fields")
    for k, v in sorted(schedules.items()):
        if len(v) > 1:
            flag(k[0], "FAIL-DATA", f"fault schedules differ across arms for (condition, map, seed) {k}")

    def full(arm: str, g: str) -> set:
        return {(arm, c, p, m, s) for c in st[g]["conds"] for p in policies for m, _ in maps for s in seeds}

    for g in GATES:
        expected = set().union(*[full(a, g) for a in required])
        missing = expected - set(seen) - set(present_keys)
        if missing:
            errors.append(f"{g}: missing {len(missing)} keys, first {sorted(missing)[:3]}")
            codes[g].append("FAIL-DATA")
    idx = g2().bootstrap_indices([f for _m, f in maps], b=b, seed=SEED)
    resample_sha = hashlib.sha256(idx.tobytes()).hexdigest()
    data = g4().Data(seen, maps, seeds, idx, b)
    gates: Dict[str, Any] = {}
    extras: Dict[str, Any] = {}
    for g in GATES:
        cells: Dict[str, Any] = {}
        extra: Dict[str, Any] = {}
        blocked = bool(codes[g]) or not all(full(a, g) <= set(seen) for a in required)
        if not blocked:
            more, cells, extra = gate(data, prereg, g, S, N, policies)
            codes[g] += more
        gates[g] = _verdict(g, codes[g], cells, S, excluded, reason=exclusion_reason, cell_counts=count_cells(cells), **extra)
        extras[g] = extra
    arms: Dict[str, Any] = {}
    if not any("FAIL-FREEZE" in codes[g] for g in GATES):
        for g in GATES:
            names = [a for a in required + ([OPTIONAL_ARM] if ik_b else []) if a not in bad_arms and full(a, g) <= set(seen)]
            fields = ("d95", "bapp", "bapp25", "k25") + (("kf10",) if st[g]["f1"] else ())
            arms[g] = arm_table(data, names, st[g]["conds"], policies, fields)
        if ik_b and OPTIONAL_ARM not in arms.get("G5", {}):
            errors.append("IK-B omitted from the descriptive table: keys incomplete")
    return {"gates": gates, "arms": arms, "comparison_set": S, "excluded": list(excluded), "policies": list(policies),
            "resample_sha256": resample_sha, "errors": errors, "b": b,
            "statement_scope": LABEL if not excluded else f"{LABEL}; 비교 집합 {' '.join(S)}"}


# ------------------------------------------------------------------------------------------------ 무익 검사(조정 자료만)
def cur_identity(cur_s4: Mapping[Tuple[str, str, int], Mapping[str, Any]],
                 cur_s5: Mapping[Tuple[str, str, int], Mapping[str, Any]], expected: int = TUNING_EPISODES) -> Dict[str, Any]:
    """S4와 S5의 CUR 조정 행 D95를 (조건, 지도, 시드) 키별로 대조한다. 키 집합이 다르거나 84개가 아니거나 한 키라도 D95가 다르면
    FAIL-DATA(``ok`` 거짓)이고 평가를 시작하지 않는다. 읽는 것은 조정 행의 D95뿐이다."""
    problems: List[str] = []
    a, c = set(cur_s4), set(cur_s5)
    if a != c:
        problems.append(f"key sets differ: only S4 {sorted(a - c)[:3]}, only S5 {sorted(c - a)[:3]}")
    if len(a) != expected or len(c) != expected:
        problems.append(f"CUR tuning episodes are {len(a)} (S4) and {len(c)} (S5), not {expected}")
    diff = sorted(k for k in a & c if int(cur_s4[k]["d95"]) != int(cur_s5[k]["d95"]))
    if diff:
        problems.append(f"{len(diff)} CUR D95 values differ, first {diff[:3]}")
    return {"ok": not problems, "code": None if not problems else "FAIL-DATA", "n_s4": len(a), "n_s5": len(c),
            "problems": problems}


def _z(episodes, reference):
    return s4tune().z_values(episodes, reference)


def futility_i(p5, h37, reference, cond: str = FUTILITY_I_CONDITION) -> Dict[str, Any]:
    """(i) B의 전제: ``cond``(sub_ghz_lowrate)의 12 에피소드(지도 6장 x 시드 2, R1)에서 지도별 평균 d_m = 평균(z(P5) - z(H37)), 지도 평균이
    0 이상이면 FAIL-FUTILE. z는 CUR로 나눈 D95(S3 5.5절 점수, ``benchmark_s4_tune.z_values``)."""
    za, zb = _z(p5, reference), _z(h37, reference)
    keys = sorted(k for k in reference if k[0] == cond)
    d = {m: statistics.fmean(za[k] - zb[k] for k in keys if k[1] == m) for m in sorted({k[1] for k in keys})}
    mean = statistics.fmean(d.values())
    return {"condition": cond, "map_diffs": d, "mean": mean, "futile": bool(mean >= 0)}


def futility_ii(p5, baselines: Mapping[str, Mapping[Any, Any]], reference_s5, references: Optional[Mapping[str, Any]] = None,
                conds: Sequence[str] = FUTILITY_II_CONDITIONS, limit: float = DELTA_LIMIT) -> Dict[str, Any]:
    """(ii) 기준선 격차: 포함된 기준선 X와 목표 조건 c마다 Delta(X, c) = 지도 6장에 대한, 그 지도 c 에피소드의 평균(z(P5) - z(X))의 평균.
    Delta가 한 칸이라도 +0.05 이상이면 FAIL-FUTILE. P5, KF, KT, IK는 S5 조정 행과 S5 CUR, MB, MO, DC, SH는 S4 조정 행과 S4 CUR 기준
    (``references[X]``)이다. 모든 Delta는 동결 기록(``phase2_freeze.futility_deltas``)에 쓴다."""
    za = _z(p5, reference_s5)
    deltas: Dict[str, float] = {}
    for base, eps in baselines.items():
        ref = (references or {}).get(base, reference_s5)
        zx = _z(eps, ref)
        for c in conds:
            keys = sorted(k for k in za if k[0] == c)
            per_map = {m: statistics.fmean(za[k] - zx[k] for k in keys if k[1] == m) for m in sorted({k[1] for k in keys})}
            deltas[f"{base}|{c}"] = statistics.fmean(per_map.values())
    return {"deltas": deltas, "limit": limit, "futile": bool(any(v >= limit for v in deltas.values())),
            "futile_cells": sorted(k for k, v in deltas.items() if v >= limit)}


def futility_check(episodes: Mapping[str, Mapping[Any, Any]], cur_s5, cur_s4, included: Sequence[str], *,
                   references: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """무익 검사 전체: CUR 동일성(FAIL-DATA) -> (i) -> (ii). ``episodes[팔] = {(조건, 지도, 시드): {"d95": ...}}``(P5, H37, 포함된 기준선).
    기준선 기준은 ``references``에 없으면 MB, MO, DC, SH는 S4 CUR, 나머지는 S5 CUR을 쓴다."""
    ident = cur_identity(cur_s4, cur_s5)
    if not ident["ok"]:
        return {"status": "FAIL-DATA", "identity": ident, "rule_i": None, "rule_ii": None, "futility_deltas": None}
    refs = {a: (cur_s4 if a in EXCHANGE_ARMS else cur_s5) for a in included}
    refs.update(references or {})
    r1 = futility_i(episodes[PROPOSED], episodes[H37], cur_s5)
    r2 = futility_ii(episodes[PROPOSED], {a: episodes[a] for a in included}, cur_s5, refs)
    status = "FAIL-FUTILE" if (r1["futile"] or r2["futile"]) else "PASS"
    return {"status": status, "identity": ident, "rule_i": r1, "rule_ii": r2, "futility_deltas": r2["deltas"]}


# ------------------------------------------------------------------------------------------------ 규칙 커밋 가린 해시(freeze_mask)
def _tokens(path: str) -> List[str]:
    return re.findall(r"\[[^\]]*\]|[^.\[\]]+", path)


def _set_null(node: Any, tokens: Sequence[str]) -> bool:
    """``tokens``가 가리키는 칸을 null로 만든다. 마지막 키는 부모가 있으면 없어도 만든다(양쪽에 같은 모양을 남긴다). 부모가 없으면 건너뛴다."""
    head, rest = tokens[0], tokens[1:]
    if head.startswith("["):                                            # [item=<이름>]: 목록 안에서 그 필드가 같은 항목
        field, _, value = head[1:-1].partition("=")
        if not isinstance(node, list):
            return False
        hit = [e for e in node if isinstance(e, dict) and e.get(field) == value]
        if not hit:
            return False
        if not rest:                                                    # 항목 자체를 가린다
            for e in hit:
                node[node.index(e)] = None
            return True
        return any([_set_null(e, rest) for e in hit])
    if not isinstance(node, dict):
        return False
    if not rest:
        node[head] = None
        return True
    return _set_null(node[head], rest) if head in node else False


def mask_paths(obj: Mapping[str, Any], paths: Sequence[str]) -> Tuple[Dict[str, Any], List[str]]:
    """``paths``의 칸을 null로 가린 사본과 해석하지 못한 경로 목록. 경로 문법: 점으로 이은 키, ``[item=<이름>]``은 목록에서 ``item`` 필드가 같은 항목."""
    out = copy.deepcopy(dict(obj))
    unresolved = [p for p in paths if not _set_null(out, _tokens(p))]
    return out, unresolved


def masked_hash(obj: Mapping[str, Any], paths: Sequence[str]) -> Tuple[str, List[str]]:
    """가린 사양의 정규 직렬화(키 정렬, 구분자 ``,``와 ``:``, ``ensure_ascii`` 거짓, UTF-8)의 SHA-256."""
    masked, unresolved = mask_paths(obj, paths)
    text = json.dumps(masked, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest(), unresolved


def git_reference(commit: str, relpath: str = PREREG_RELPATH) -> Dict[str, Any]:
    """규칙 커밋에 저장된 사양 JSON(``git show <commit>:<경로>``, 읽기만 한다)."""
    res = subprocess.run(["git", "show", f"{commit}:{relpath}"], cwd=str(ROOT), capture_output=True, check=True)
    return json.loads(res.stdout.decode("utf-8"))


def freeze_check(prereg: Mapping[str, Any], reference: Optional[Mapping[str, Any]] = None, loader=git_reference) -> Dict[str, Any]:
    """평가 동결 때 사양 JSON의 가린 해시를 규칙 커밋의 같은 해시와 대조한다(FAIL-FREEZE). 가릴 칸 목록은 **규칙 커밋의**
    ``freeze_mask.masked_paths``를 두 쪽에 모두 쓴다. ``freeze_mask`` 자체는 가리지 않으므로 목록을 바꾸면 해시가 달라진다.
    ``reference``가 없으면 ``phase2_freeze.rules_commit.commit``의 사양을 ``loader``로 읽는다."""
    problems: List[str] = []
    commit = ((prereg.get("phase2_freeze") or {}).get("rules_commit") or {}).get("commit")
    if reference is None:
        if not commit:
            return {"ok": False, "code": "FAIL-FREEZE", "problems": ["phase2_freeze.rules_commit.commit is missing"],
                    "hash": None, "reference_hash": None, "commit": None, "unresolved": []}
        reference = loader(commit)
    paths = list((reference.get("freeze_mask") or {}).get("masked_paths") or [])
    if not paths:
        problems.append("the rules-commit JSON has no freeze_mask.masked_paths")
    h, bad_now = masked_hash(prereg, paths)
    r, bad_ref = masked_hash(reference, paths)
    if h != r:
        problems.append("masked hash of this JSON differs from the rules commit (a rule field changed after the rules commit)")
    return {"ok": not problems, "code": None if not problems else "FAIL-FREEZE", "problems": problems, "hash": h,
            "reference_hash": r, "commit": commit, "unresolved": sorted(set(bad_now) | set(bad_ref))}


# ------------------------------------------------------------------------------------------------ CLI
def cmd_freeze_check(a) -> int:
    prereg = load_prereg(a.prereg)
    reference = json.loads(Path(a.reference_file).read_text(encoding="utf-8")) if a.reference_file else None
    res = freeze_check(prereg, reference)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res["ok"] else 2


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S5 judge (G5, G5F) and freeze tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("freeze-check", help="compare the masked hash of the prereg JSON with the rules commit")
    p.add_argument("--prereg", default=None)
    p.add_argument("--reference-file", default=None, help="rules-commit JSON file (default: git show of phase2_freeze.rules_commit)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    return {"freeze-check": cmd_freeze_check}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
