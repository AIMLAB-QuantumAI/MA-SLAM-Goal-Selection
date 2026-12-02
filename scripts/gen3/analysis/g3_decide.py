"""S3 사전등록 v2의 관문 G3 판정기(`docs/research/proposal/20261202_s3_prereg.md` 7절, 10절). 결과 행을 읽기만 한다.

순서
1. 동결 대조(FAIL-FREEZE): 사양 JSON의 ``phase``가 2이고 ``phase2_freeze``에 null이 없음, 경로와 행에 봉인 분할 이름이 없음,
   조각의 계획 ID와 계획 내용 해시, 단위 메타의 하네스 해시와 지도 목록, 행의 실효 설정(``s3_expect``), 소스 묶음 해시,
   팔 식별(두 경로: ``all_pairs`` 팔은 행에 팔 키가 없음을 확인한 뒤 규약 설정·프로필·정보 구조·동결 팔 소스 해시로 재계산,
   그 밖의 팔은 ``arm_id == arm_id_of_identity(arm_identity)``), 사전 지정 ρ 재계산.
2. 조정 결과(FAIL-INFEAS): ``phase2_freeze.selected.status``가 ``SELECTED``가 아니면.
3. 입력 완전성(우선순위 1만): 계획 밖이나 중복 키 FAIL-KEYS, 빠진 키 FAIL-DATA, 값 규칙 위반 FAIL-VALUE. 우선순위 2, 3 팔은
   있을 때만 같은 규칙으로 검사하고 어기면 그 보조 표를 생략하고 오류 목록에 적는다(G3 상태는 바꾸지 않는다).
4. 통계(위 코드가 없을 때만): 지도 30장 ``map_id`` 오름차순, 계열 층화, B = 10,000, ``PCG64(20261201)``의 색인 행렬을 한 번
   만들어 모든 칸에 쓴다(``g2_decide.bootstrap_indices``). (a) 우위 12칸, (b) 무악화 126칸(``g2_decide.no_worse_cell``),
   검열 보호 84칸, 비교 상대 검열 과다 42칸(FAIL-BCENS), (c) 바이트 14칸. 보고 항목(분위수, 6단계 표시, 정책별 칸, 검열 민감도,
   25결정 최저 지식 비, 설계 A 제거 비교, 모드 고정 팔, 조건부 팔)은 판정과 별개로 함께 낸다.

사용:
    python scripts/gen3/analysis/g3_decide.py judge [--out-root <평가 출력>] [--prereg <사양>] [--out <보고 JSON>]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

B_DEFAULT = 10_000
SEED = 20261201
ALPHA = 0.025
NI_MARGIN = 1.05
KNOW_MARGIN = 0.95
BYTES_LIMIT = 1.20
BCENS_LIMIT = 0.25
CENS_SLACK, CENS_CAP = 0.02, 0.05
SENS_MIN_MAPS = 24
HORIZON = 1200
CHECKPOINT = 25
FAMILIES = ("factory", "logistics", "office")
POLICIES = ("R1", "R1+AB")
P1_ARMS = ("H", "HB", "CUR", "TCP", "DDS", "E2E", "RP", "RS")
P2_ARMS = ("TCP_P1", "DDS_P1")
P3_ARMS = ("HR", "HD")
FAIL_ORDER = ("FAIL-FREEZE", "FAIL-INFEAS", "FAIL-KEYS", "FAIL-DATA", "FAIL-VALUE", "FAIL-BCENS", "FAIL-SUP", "FAIL-NEG",
              "FAIL-CENS", "FAIL-BYTES")
PRE_CODES = ("FAIL-FREEZE", "FAIL-INFEAS", "FAIL-KEYS", "FAIL-DATA", "FAIL-VALUE")
TEST_PATH = re.compile(r"test_(id|family|external|arena)")
TABLE_KEYS = ("arm", "cond", "policy", "map_id", "family", "seed", "d95", "censored", "k25", "bapp", "bapp25", "batt")

_MODS: Dict[str, Any] = {}


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"g3_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def g2():
    return _module("g2_decide", "scripts/gen3/analysis/g2_decide.py")


def s1judge():
    return _module("s1_judge", "scripts/gen3/benchmark_s1_judge.py")


def s3tune():
    return _module("s3_tune", "scripts/gen3/benchmark_s3_tune.py")


def tune_select():
    return s3tune().tune_select()


def is_int(v: Any) -> bool:
    return isinstance(v, (int, np.integer)) and not isinstance(v, (bool, np.bool_))


def is_number(v: Any) -> bool:
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_)) \
        and math.isfinite(float(v))


def dig(row: Any, *path: str) -> Any:
    return s3tune().dig(row, *path)


# ------------------------------------------------------------------------------------------------ 값 규칙(7.6절 FAIL-VALUE)
def flatten_row(row: Mapping[str, Any], arm: str, cond: str, policy: str, family: str
                ) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """검증한 원 행 하나 -> 판정 행. 값 규칙(7.6절)을 어기면 (None, 사유). D95와 검열은 ``tune_select.check_d95_censor``
    (지평 1200, 조기 중단된 짧은 궤적의 검열 거부 포함)."""
    bad = tune_select().check_d95_censor(dict(row), HORIZON)
    if bad:
        return None, bad
    cp = dig(row, "gen2", "checkpoints", str(CHECKPOINT))
    if not isinstance(cp, dict) or not is_int(cp.get("decision")) or int(cp["decision"]) != CHECKPOINT \
            or not isinstance(cp.get("carried"), (bool, np.bool_)):
        return None, "checkpoint 25 missing, decision != 25 or carried is not a bool"
    app25, ctrl25 = cp.get("app_bytes_generated"), cp.get("control_app_bytes")
    app = dig(row, "gen2", "transport", "app_bytes_generated")
    if not (is_int(app25) and is_int(ctrl25) and is_int(app)) or not 0 <= int(ctrl25) <= int(app25) <= int(app):
        return None, "bytes are not integers with 0 <= control_app_bytes <= app_bytes_generated(25) <= episode bytes"
    k25, kend = cp.get("min_robot_knowledge"), dig(row, "gen2", "share", "min_robot_knowledge")
    for v in (k25, kend):
        if not is_number(v) or not 0.0 <= float(v) <= 1.0:
            return None, "min_robot_knowledge (checkpoint or episode) is not a finite number in [0, 1]"
    att = dig(row, "gen2", "transport", "bytes_attempted")
    if not is_number(att) or float(att) < 0:
        return None, "bytes_attempted is not a finite non-negative number"
    return {"arm": arm, "cond": cond, "policy": policy, "map_id": str(row["map_id"]), "family": family,
            "seed": int(row["seed"]), "d95": int(row["d95"]), "censored": bool(row["censored"]), "k25": float(k25),
            "bapp": int(app), "bapp25": int(app25), "batt": float(att)}, None


# ------------------------------------------------------------------------------------------------ 동결 대조(10절)
def phase2_problems(prereg: Mapping[str, Any]) -> List[str]:
    """FAIL-FREEZE (1): ``phase``가 2, ``phase2_freeze``의 필수 필드 6개가 모두 있고 그 안 어디에도 null이 없음(조건에 없는
    공유 옵션·규약 매개변수처럼 null이 뜻을 갖는 필드는 ``benchmark_s3_tune.NULLABLE_KEYS``, 감사 A-I3 MINOR-4)."""
    T = s3tune()
    out = []
    if prereg.get("phase") != 2:
        out.append(f"prereg phase is {prereg.get('phase')!r}, not 2")
    p2 = prereg.get("phase2_freeze")
    if not isinstance(p2, Mapping):
        return out + ["phase2_freeze is missing or not an object"]
    for k in T.PHASE2_FIELDS:
        if k not in p2:
            out.append(f"phase2_freeze.{k} is missing")
    out += [f"phase2_freeze.{path} is null" for path in T.null_paths(dict(p2))]
    return out


def designation_problems(prereg: Mapping[str, Any]) -> List[str]:
    """사전 지정 ρ(7.2절)를 S1 판정기 ``load_ratio``로 다시 계산해 동결 값과 대조한다."""
    out = []
    for cond, want in prereg["designation"].items():
        got = s1judge().load_ratio(prereg["conditions"][cond]["profile"])
        for k in ("rho_lo", "rho_hi"):
            if not math.isclose(float(got[k]), float(want[k]), rel_tol=1e-12, abs_tol=0.0):
                out.append(f"designation {cond}.{k} recomputed {got[k]!r} != frozen {want[k]!r}")
        if bool(got["designated"]) != bool(want["capacity_limited"]):
            out.append(f"designation {cond} capacity_limited differs")
    return out


def identity_problem(row: Mapping[str, Any], expect_cond: Mapping[str, Any], source: str) -> Optional[str]:
    """팔 식별(10절 3의 두 경로): ``all_pairs`` 팔은 팔 키 없음 + 재계산, 그 밖은 행의 ``arm_id`` 재해시. 그 값이 동결
    기대값(``expect_cond["arm_id"]``)과 같아야 한다."""
    aid, bad = s3tune().row_arm_id(row, source)
    if bad:
        return bad
    if aid != expect_cond.get("arm_id"):
        return f"arm_id {aid} differs from the frozen {expect_cond.get('arm_id')}"
    params = row.get("protocol_params") or {}
    if s3tune().params_key(params) != s3tune().params_key(expect_cond.get("protocol_params")):
        return "protocol_params differ from the frozen arm"
    return None


def expected_unit(expect: Mapping[str, Any], cond_name: str, model: str) -> Dict[str, Any]:
    """동결 기대값의 조건 x 정책 실효 설정(조정 도구 ``benchmark_s3_tune.expected_unit``과 같은 함수)."""
    return s3tune().expected_unit(expect, cond_name, model)


def settings_problem(row: Mapping[str, Any], unit: Mapping[str, Any], expect: Mapping[str, Any],
                     prereg: Mapping[str, Any]) -> Optional[str]:
    """실효 설정(분할, 지도와 해시, 시드, 정책과 규칙, 조건, 실행 기록, 규약 설정 전체, 지평, 팀)이 동결 기대값과 같은지."""
    ev = prereg["evaluation"]
    want = expected_unit(expect, unit["condition"], unit["model"])
    bc = expect["by_condition"][unit["condition"]]
    if row.get("split") != ev["split"]:
        return f"split {row.get('split')!r}"
    if row.get("map_id") not in ev["maps"]["sha256"] or row.get("map_sha256") != ev["maps"]["sha256"][row["map_id"]]:
        return "map outside the plan or map hash differs"
    if row.get("seed") != unit["seed"]:
        return f"seed {row.get('seed')!r} differs from the unit"
    if row.get("policy") != want["policy"] or row.get("rules") != want["rules"]:
        return "policy or rules differ from the frozen model"
    if row.get("link_profile") != bc["profile"] or row.get("protocol") != bc["protocol"]:
        return "link profile or protocol differs from the frozen condition"
    cond = {k: v for k, v in (row.get("conditions") or {}).items() if k not in ("map_sha256", "map_content_sha256")}
    if cond != want["conditions"]:
        diff = sorted(k for k in set(cond) | set(want["conditions"]) if cond.get(k) != want["conditions"].get(k))
        return f"effective conditions differ from s3_expect: {diff[:6]}"
    if row.get("env") != want["env"]:
        return "run record (env) differs from s3_expect"
    if dig(row, "gen2", "protocol_config") != want["protocol_config"]:
        return "protocol config differs from s3_expect"
    if row.get("horizon") != HORIZON or row.get("num_agents") != prereg["common"]["n_robots"]:
        return "horizon or team size"
    return None


# ------------------------------------------------------------------------------------------------ 통계 판정(7.1~7.5절)
def _label_gain(lo: float, hi: float) -> str:
    return s1judge().label_gain({"ci_lo": lo, "ci_hi": hi})


def superiority_cell(pooled_draws: np.ndarray, per_policy_points: Mapping[str, float]) -> Tuple[bool, float]:
    """7.3절 칸 통과: 정책 풀링 p_sup = (1 + #{R* ≥ 1.00}) / (B + 1) ≤ 0.025, 그리고 정책별 점추정 R ≤ 1.00. (통과, p_sup)."""
    p_sup = g2().p_at_least(pooled_draws, 1.0)
    return bool(p_sup <= ALPHA and all(float(v) <= 1.0 for v in per_policy_points.values())), p_sup


def no_harm_cell(p_ni: float, p_worse: float, point: float) -> bool:
    """7.4절 칸 통과: ``g2_decide.no_worse_cell``(p_ni(1.05) ≤ 0.025, p_worse > 0.025, 점추정 ≤ 1.00)을 그대로 부른다."""
    return bool(g2().no_worse_cell(p_ni, p_worse, point))


def decide_table(table: Sequence[Mapping[str, Any]], maps: Sequence[Tuple[str, str]], prereg: Mapping[str, Any], *,
                 b: int = B_DEFAULT, pre_codes: Iterable[str] = (), errors: Optional[List[str]] = None,
                 aux_errors: Optional[Mapping[str, str]] = None, present_keys: Iterable[tuple] = ()) -> Dict[str, Any]:
    """판정 행(:data:`TABLE_KEYS`)의 G3 판정. 우선순위 1 키(8팔 x 7조건 x 정책 2 x 지도 30 x 시드 5)의 완전성과 유일성을
    먼저 보고, 코드가 없을 때만 통계를 계산한다. ``aux_errors``(팔 -> 사유)의 보조 팔은 표에서 빼고 오류에 적는다.
    ``present_keys``는 행은 있었으나 동결·값 규칙으로 걸러진 키다(이미 FAIL-FREEZE나 FAIL-VALUE로 세었으므로 결측으로 다시
    세지 않는다)."""
    errors = list(errors or [])
    codes: List[str] = list(dict.fromkeys(pre_codes))
    g = prereg["g3"]
    conds = list(prereg["evaluation"]["conditions"])
    seeds = [int(s) for s in prereg["evaluation"]["seeds"]]
    maps = sorted((str(m), str(f)) for m, f in maps)
    map_ids = [m for m, _ in maps]
    fams = [f for _, f in maps]
    family_of = dict(maps)
    expected = {(a, c, p, m, s) for a in P1_ARMS for c in conds for p in POLICIES for m in map_ids for s in seeds}
    seen: Dict[tuple, Mapping[str, Any]] = {}
    aux: Dict[str, Dict[tuple, Mapping[str, Any]]] = {}
    aux_bad: Dict[str, str] = dict(aux_errors or {})
    for k, r in enumerate(table):
        if not isinstance(r, Mapping) or set(r) != set(TABLE_KEYS):
            errors.append(f"table row {k}: keys")
            codes.append("FAIL-KEYS")
            continue
        key = (r["arm"], r["cond"], r["policy"], r["map_id"], int(r["seed"]))
        if r["arm"] in P2_ARMS + P3_ARMS:
            got = aux.setdefault(r["arm"], {})
            if key in got:
                aux_bad.setdefault(r["arm"], f"duplicate key {key}")
            elif (r["cond"] not in conds or r["policy"] not in POLICIES or int(r["seed"]) not in seeds
                  or r["family"] != family_of.get(r["map_id"])):
                aux_bad.setdefault(r["arm"], f"key {key} or family outside the plan")
            else:
                got[key] = r
            continue
        if key in seen or key not in expected or r["family"] != family_of.get(r["map_id"]):
            errors.append(f"table row {k}: key {key} duplicate or outside the plan")
            codes.append("FAIL-KEYS")
            continue
        seen[key] = r
    missing = expected - set(seen) - set(present_keys)
    if missing:
        errors.append(f"missing {len(missing)} priority-1 keys, first {sorted(missing)[:3]}")
        codes.append("FAIL-DATA")
    codes = [c for c in FAIL_ORDER if c in codes]
    if codes:
        return _result(codes, {}, None, errors, {})
    for arm, why in aux_bad.items():
        aux.pop(arm, None)
        errors.append(f"auxiliary arm {arm} omitted: {why}")
    G = g2()
    idx = G.bootstrap_indices(fams, b=b, seed=SEED)
    resample_sha = hashlib.sha256(idx.tobytes()).hexdigest()
    data = dict(seen)
    for arm, rows in aux.items():
        data.update(rows)

    def values(arm, cond, pols, field, use_seeds=None, use_maps=None):
        ss = seeds if use_seeds is None else use_seeds
        ms = map_ids if use_maps is None else use_maps
        out = np.zeros(len(ms))
        for mi, m in enumerate(ms):
            v = [float(min(data[(arm, cond, p, m, s)]["d95"], HORIZON)) if field == "d95"
                 else float(data[(arm, cond, p, m, s)][field]) for p in pols for s in ss]
            out[mi] = float(np.mean(v))
        return out

    def ratio(arm_a, arm_b, cond, pols, field="d95", use_seeds=None):
        return G.ratio_draws(values(arm_a, cond, pols, field, use_seeds), values(arm_b, cond, pols, field, use_seeds), idx)

    def ci(draws):
        return [G.quantile_with_inf(draws, 0.025), G.quantile_with_inf(draws, 0.975)]

    def censor_rate(arm, cond, policy, use_seeds=None):
        ss = seeds if use_seeds is None else use_seeds
        n = len(map_ids) * len(ss)
        return sum(bool(data[(arm, cond, policy, m, s)]["censored"]) for m in map_ids for s in ss) / n

    sub_cache: Dict[Tuple[str, ...], np.ndarray] = {}

    def sensitivity(arm_a, arm_b, cond, pols):
        bad = {m for m in map_ids for p in pols for s in seeds for a in (arm_a, arm_b)
               if data[(a, cond, p, m, s)]["censored"]}
        keep = [m for m in map_ids if m not in bad]
        if len(keep) < SENS_MIN_MAPS:
            return "계산 불가(남은 지도 부족)"
        if len(keep) == len(map_ids):
            sub_idx = idx
        else:
            if tuple(keep) not in sub_cache:
                sub_cache[tuple(keep)] = G.bootstrap_indices([family_of[m] for m in keep], b=b, seed=SEED)
            sub_idx = sub_cache[tuple(keep)]
        pt, dr = G.ratio_draws(values(arm_a, cond, pols, "d95", use_maps=keep),
                               values(arm_b, cond, pols, "d95", use_maps=keep), sub_idx)
        lo, hi = ci(dr)
        return {"maps": len(keep), "point": pt, "ci": [lo, hi], "label": _label_gain(lo, hi)}

    def censor_dependent(main_label: str, sens: Any) -> Optional[bool]:
        """7.7절: 검열 지도를 뺀 비의 표시가 주 분석과 다르면 "검열 의존"(계산 불가면 None)."""
        return (sens["label"] != main_label) if isinstance(sens, dict) else None

    cells: Dict[str, Any] = {"superiority": {}, "no_harm": {}, "censoring": {}, "comparator_censoring": {},
                             "bytes": {}, "ablation": {}, "mode_lock": {}, "auxiliary": {}}
    # (a) 우위 12칸(풀링 p_sup ≤ 0.025, 정책별 점추정 ≤ 1.00)
    sup_fail = False
    for cond in g["superiority"]["conditions"]:
        for comp in g["superiority"]["comparators"]:
            point, draws = ratio("H", comp, cond, POLICIES)
            lo, hi = ci(draws)
            per = {}
            for p in POLICIES:
                pp, pd = ratio("H", comp, cond, (p,))
                plo, phi = ci(pd)
                per[p] = {"point": pp, "p_sup": G.p_at_least(pd, 1.0), "ci": [plo, phi], "label": _label_gain(plo, phi)}
            ok, p_sup = superiority_cell(draws, {p: per[p]["point"] for p in POLICIES})
            main_label, sens = _label_gain(lo, hi), sensitivity("H", comp, cond, POLICIES)
            dep = censor_dependent(main_label, sens)
            cells["superiority"][f"{cond}|{comp}"] = {"point": point, "ci": [lo, hi], "q975": hi, "p_sup": p_sup,
                                                      "label": main_label, "per_policy": per, "pass": ok,
                                                      "excl_censored": sens, "censor_dependent": dep,
                                                      "remark": "검열 의존" if dep else None}
            sup_fail |= not ok
    # (b) 무악화 126칸
    neg_fail = False
    for cond in conds:
        for comp in g["no_harm"]["comparators"]:
            for label, pols in (("R1", ("R1",)), ("R1+AB", ("R1+AB",)), ("pooled", POLICIES)):
                point, draws = ratio("H", comp, cond, pols)
                p_ni, p_worse = G.p_at_least(draws, NI_MARGIN), G.p_at_most(draws, 1.0)
                ok = no_harm_cell(p_ni, p_worse, point)
                kp, kd = ratio("H", comp, cond, pols, "k25")
                lo, hi = ci(draws)
                main_label, sens = _label_gain(lo, hi), sensitivity("H", comp, cond, pols)
                dep = censor_dependent(main_label, sens)
                cells["no_harm"][f"{cond}|{comp}|{label}"] = {
                    "point": point, "ci": [lo, hi], "p_ni": p_ni, "p_worse": p_worse, "pass": ok,
                    "label": main_label, "k25_point": kp, "p_kni": G.p_at_most(kd, KNOW_MARGIN),
                    "excl_censored": sens, "censor_dependent": dep, "remark": "검열 의존" if dep else None,
                    "followup": None if ok else ("반드시 해결(열세)" if lo > 1.0 else "다시 확인")}
                neg_fail |= not ok
    # 검열 보호 84칸, 비교 상대 검열 과다 42칸
    cens_fail = bcens_fail = False
    for cond in conds:
        for comp in g["censoring"]["comparators"]:
            for p in POLICIES:
                ch, cb = censor_rate("H", cond, p), censor_rate(comp, cond, p)
                ok = ch <= min(cb + CENS_SLACK, CENS_CAP) + 1e-12
                cells["censoring"][f"{cond}|{comp}|{p}"] = {"c_H": ch, "c_B": cb, "pass": ok}
                cens_fail |= not ok
        for comp in g["comparator_censoring"]["comparators"]:
            for p in POLICIES:
                cb = censor_rate(comp, cond, p)
                cells["comparator_censoring"][f"{cond}|{comp}|{p}"] = {"c_B": cb, "pass": cb <= BCENS_LIMIT}
                bcens_fail |= cb > BCENS_LIMIT
    # (c) 바이트 14칸(정책 풀링, 상대 CUR, 점추정 ≤ 1.20)
    bytes_fail = False
    for cond in conds:
        row: Dict[str, Any] = {}
        for field in ("bapp", "bapp25"):
            pt, dr = ratio("H", "CUR", cond, POLICIES, field)
            row[field] = {"point": pt, "ci": ci(dr), "pass": pt <= BYTES_LIMIT}
            bytes_fail |= pt > BYTES_LIMIT
        row["per_policy"] = {p: {f: ratio("H", "CUR", cond, (p,), f)[0] for f in ("bapp", "bapp25")} for p in POLICIES}
        row["attempted"] = ratio("H", "CUR", cond, POLICIES, "batt")[0]
        cells["bytes"][cond] = row
    # 보고(판정과 별개): 설계 A 제거 비교, 모드 고정 팔, 조건부 팔
    for cond in conds:
        pt, dr = ratio("H", "HB", cond, POLICIES)
        lo, hi = ci(dr)
        cells["ablation"][cond] = {"point": pt, "ci": [lo, hi],
                                   "label": "A helps" if hi < 1.0 else ("A hurts" if lo > 1.0 else "unresolved")}
    full = {(c, p, m, s) for c in conds for p in POLICIES for m in map_ids for s in seeds}
    for arm in P3_ARMS:
        if arm in aux and {k[1:] for k in aux[arm]} >= {(c, p, m, 0) for c in conds for p in POLICIES for m in map_ids}:
            for cond in conds:
                pt, dr = ratio(arm, "H", cond, POLICIES, use_seeds=[0])
                cells["mode_lock"][f"{arm}|{cond}"] = {"point": pt, "ci": ci(dr)}
        elif arm in aux:
            errors.append(f"auxiliary arm {arm} omitted: seed-0 keys incomplete")
    for arm in P2_ARMS:
        if arm in aux and {k[1:] for k in aux[arm]} >= full:
            for cond in conds:
                pt, dr = ratio("H", arm, cond, POLICIES)
                cells["auxiliary"][f"{cond}|{arm}"] = {"point": pt, "ci": ci(dr)}
        elif arm in aux:
            errors.append(f"auxiliary arm {arm} omitted: keys incomplete")
    for flag, code in ((bcens_fail, "FAIL-BCENS"), (sup_fail, "FAIL-SUP"), (neg_fail, "FAIL-NEG"),
                       (cens_fail, "FAIL-CENS"), (bytes_fail, "FAIL-BYTES")):
        if flag:
            codes.append(code)
    return _result([c for c in FAIL_ORDER if c in codes], cells, resample_sha, errors, {"b": b})


def _result(codes: List[str], cells: Mapping[str, Any], resample_sha: Optional[str], errors: List[str],
            extra: Mapping[str, Any]) -> Dict[str, Any]:
    state = "PASS" if not codes else "FAIL"
    return {"state": state, "codes": list(codes), "first_line": f"G3: {state} ({', '.join(codes)})",
            "cells": dict(cells), "resample_sha256": resample_sha, "errors": list(errors), **dict(extra),
            "statement_scope": "개발 세트(val_v2) 비교"}


# ------------------------------------------------------------------------------------------------ 입력 적재와 판정
def judge_records(records: Sequence[Mapping[str, Any]], prereg: Mapping[str, Any], *, out_root: str = "",
                  source_problems: Sequence[str] = (), load_problems: Sequence[Mapping[str, Any]] = (),
                  b: int = B_DEFAULT) -> Dict[str, Any]:
    """``records``: 단위마다 ``{"shard", "unit_id", "unit": {condition, model, seed}, "meta", "rows", "plan_ok"}``.
    동결 대조, 조정 결과, 값 규칙을 적용해 판정 행을 만든 뒤 :func:`decide_table`. 보조 팔의 문제는 그 팔만 뺀다.
    ``load_problems``는 :func:`read_records`의 읽기 문제(``{"arm", "priority", "code", "msg"}``)다. 우선순위 1(또는 팔을
    모르는 계획 밖 조각)은 ``code``가 있으면 그 코드로, 없으면 오류 목록에만 적고(빠진 키는 FAIL-DATA로 잡힌다), 우선순위
    2·3은 그 보조 표만 생략한다(사전등록 7.6절, 감사 A-I3 MAJOR 1)."""
    errors: List[str] = []
    pre: List[str] = []
    aux_bad: Dict[str, str] = {}
    freeze = phase2_problems(prereg)
    if TEST_PATH.search(str(out_root).replace("\\", "/")):
        freeze.append(f"sealed split name in the output path {out_root}")
    freeze += list(source_problems) + designation_problems(prereg)
    p2 = prereg.get("phase2_freeze") or {}
    expect = (p2.get("s3_expect") or {}).get("eval") or {}
    plans = (p2.get("plans") or {}).get("eval") or {}
    arm_of = plans.get("condition_arm") or {}
    source = p2.get("arm_source_sha256")
    maps = [(m, f) for m, f in sorted((plans.get("map_families") or {}).items())]
    selected = p2.get("selected") or {}
    if selected and selected.get("status") != "SELECTED":
        pre.append("FAIL-INFEAS")
        errors.append(f"tuning status {selected.get('status')!r}: {selected.get('reason', '')}")
    table: List[Dict[str, Any]] = []
    present: set = set()
    for lp in load_problems:
        if lp.get("arm") is not None and int(lp.get("priority", 1)) >= 2:
            aux_bad.setdefault(str(lp["arm"]), str(lp["msg"]))
            continue
        if lp.get("code"):
            pre.append(str(lp["code"]))
        errors.append(str(lp["msg"]))

    def problem(arm: str, code: str, msg: str, keys: Iterable[tuple] = ()) -> None:
        if arm in P1_ARMS:
            pre.append(code)
            errors.append(msg)
            present.update(keys)
        else:
            aux_bad.setdefault(arm, msg)

    def row_keys(rows: Iterable[Any], arm: str, cond: str, model: str) -> List[Optional[tuple]]:
        """행마다 하나(객체가 아닌 행은 None)라 ``zip(rows, keys)``가 어긋나지 않는다(감사 A-I3 MINOR-4)."""
        return [(arm, cond, model, str(r.get("map_id")), r.get("seed")) if isinstance(r, Mapping) else None
                for r in rows]
    for rec in records:
        unit, shard = rec["unit"], rec["shard"]
        cname = unit["condition"]
        arm, cond = (arm_of.get(cname) or [None, None])
        if arm is None:
            pre.append("FAIL-KEYS")
            errors.append(f"{shard}/{rec['unit_id']}: condition {cname!r} is not in the frozen plan")
            continue
        all_keys = [k for k in row_keys(rec["rows"], arm, cond, unit["model"]) if k is not None]
        if TEST_PATH.search(shard) or not rec.get("plan_ok", True):
            problem(arm, "FAIL-FREEZE", f"{shard}: plan file or shard name differs from the freeze", all_keys)
            continue
        meta = rec.get("meta") or {}
        if (meta.get("plan_id") != rec.get("plan_id") or meta.get("harness_sha256") != expect.get("harness_sha256")
                or list(meta.get("maps") or []) != [m for m, _ in maps]):
            problem(arm, "FAIL-FREEZE", f"{shard}/{rec['unit_id']}: meta plan id, harness hash or maps differ", all_keys)
            continue
        fam = dict(maps)
        for row, key in zip(rec["rows"], row_keys(rec["rows"], arm, cond, unit["model"])):
            if key is None:
                problem(arm, "FAIL-VALUE", f"{shard}/{rec['unit_id']}: a row is not a JSON object")
                continue
            where = f"{shard}/{rec['unit_id']} {row.get('map_id')}"
            if any(TEST_PATH.search(str(row.get(k, ""))) for k in ("split", "role")):
                problem(arm, "FAIL-FREEZE", f"{where}: sealed split in the row", [key])
                continue
            bad = settings_problem(row, unit, expect, prereg)
            if bad:
                problem(arm, "FAIL-FREEZE", f"{where}: {bad}", [key])
                continue
            bad = identity_problem(row, expect["by_condition"][cname], source)
            if bad:
                problem(arm, "FAIL-FREEZE", f"{where}: {bad}", [key])
                continue
            flat, bad = flatten_row(row, arm, cond, unit["model"], fam.get(row["map_id"], ""))
            if bad:
                problem(arm, "FAIL-VALUE", f"{where}: {bad}", [key])
                continue
            table.append(flat)
    if freeze:
        pre.append("FAIL-FREEZE")
        errors = freeze + errors
    res = decide_table(table, maps, prereg, b=b, pre_codes=pre, errors=errors, aux_errors=aux_bad,
                       present_keys=present)
    tcp = (selected.get("TCP") or {}) if isinstance(selected, Mapping) else {}
    flag = s3tune().tcp_advisory_flag(tcp.get("protocol_params"))
    if flag["rfc6298_outside_advisory"]:                   # 사전등록 5.3절(감사 A-I3 MINOR-3)
        res["notes"] = [f"TCP {tcp.get('candidate')}: {flag['note']}"]
    return res


def read_records(out_root: Path, prereg: Mapping[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """평가 출력 폴더의 단위 기록과 읽기 문제. 문제는 ``{"arm", "priority", "code", "msg"}``이며 우선순위를 여기서 나눈다
    (사전등록 7.6절, 감사 A-I3 MAJOR 1): 계획 밖 조각 폴더(팔을 모름)와 우선순위 1 조각의 계획 밖 단위는 FAIL-KEYS,
    우선순위 1 단위의 읽기 오류는 코드 없이 적고(그 키는 결측이 되어 FAIL-DATA), 우선순위 2·3 조각의 계획 밖 단위와 읽기
    오류는 그 팔의 보조 표만 생략한다. 미완료·실패 기록은 읽지 않는다(결측)."""
    q = s3queue()
    plans = ((prereg.get("phase2_freeze") or {}).get("plans") or {}).get("eval") or {}
    frozen = {s["shard"]: s for s in plans.get("shards", [])}
    arm_of = plans.get("condition_arm") or {}
    out: List[Dict[str, Any]] = []
    problems: List[Dict[str, Any]] = []
    out_root = Path(out_root)
    for d in sorted(p for p in out_root.iterdir() if p.is_dir()) if out_root.is_dir() else []:
        if not (d / "results" / "units").is_dir():
            continue
        if d.name not in frozen:
            problems.append({"arm": None, "priority": 1, "code": "FAIL-KEYS", "msg": f"unplanned shard folder {d.name}"})
            continue
        s = frozen[d.name]
        arm = s.get("arm") or (arm_of.get(s["conditions"][0]) or [None])[0]
        prio = int(s.get("priority", 1))
        plan_ok = not q.plan_file_problems(s, d / "plans" / f"{s['plan_id']}.json")
        for f in sorted((d / "results" / "units").glob("*.jsonl")):
            uid = f.name[:-len(".jsonl")]
            if uid not in s["units"]:
                problems.append({"arm": arm, "priority": prio, "code": "FAIL-KEYS" if prio == 1 else None,
                                 "msg": f"unplanned unit {d.name}/{uid}"})
                continue
            try:
                meta = json.loads((f.parent / f"{uid}.meta.json").read_text(encoding="utf-8"))
                rows = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
            except (OSError, ValueError) as exc:
                problems.append({"arm": arm, "priority": prio, "code": None, "msg": f"{d.name}/{uid}: unreadable ({exc})"})
                continue
            out.append({"shard": d.name, "unit_id": uid, "unit": dict(s["units"][uid], unit_id=uid), "meta": meta,
                        "rows": rows, "plan_id": s["plan_id"], "plan_ok": plan_ok})
    return out, problems


def s3queue():
    return _module("s3_queue", "scripts/gen3/benchmark_s3_queue.py")


def judge(out_root: Path, prereg_path: Optional[Path] = None, b: int = B_DEFAULT) -> Dict[str, Any]:
    prereg = s3tune().load_prereg(prereg_path)
    state_path = Path(out_root) / "queue_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    if not (state.get("ended") and state.get("required_complete") is not None):
        raise RuntimeError("the evaluation queue has not ended; G3 is computed only after the queue end record")
    records, problems = read_records(Path(out_root), prereg)
    src = s3queue().source_problems(prereg)
    return judge_records(records, prereg, out_root=str(out_root), source_problems=src, load_problems=problems, b=b)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S3 G3 judge (prereg sections 7 and 10)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("judge")
    p.add_argument("--out-root", default=None, help="evaluation queue output (default MA_SLAM_GEN3_OUT)")
    p.add_argument("--prereg", default=None)
    p.add_argument("--out", default=None, help="report JSON (default <out-root>/analysis/g3_report.json)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    out_root = Path(a.out_root or os.environ.get("MA_SLAM_GEN3_OUT", "")).expanduser()
    if not str(a.out_root or os.environ.get("MA_SLAM_GEN3_OUT", "")):
        print("refused: give --out-root or MA_SLAM_GEN3_OUT", file=sys.stderr)
        return 3
    try:
        res = judge(out_root, a.prereg)
    except RuntimeError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3
    out = Path(a.out) if a.out else out_root / "analysis" / "g3_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(res["first_line"])
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
