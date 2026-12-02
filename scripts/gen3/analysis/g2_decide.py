"""[Gen.3.7] G2 사전 판정(개발 비교) 도구. 명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` 12절(v3.1),
감사 A-I1 B4·B5.

운영 판정은 입력 파일이 정한 축을 믿지 않는다(B4). 판정 축(프로필 4개, 주 조건 rate1e4, 시드 0~4, 정책 R1·R1+AB, 판정 팔
6개의 역할)은 이 모듈의 상수이고, val_v2 고유 지도 30장의 파일 해시·계열, 팔별 공유 설정과 프로필별 팔 식별자, 프로필별
규약 설정은 **고정 M 계획**(:func:`build_m_plan`이 지도 스위트, 조정 선택 기록, 공통 팔 모듈에서 만든 JSON)에서 읽는다.
:func:`judge`는 계획을 다시 계산해 대조하고, ``eval_suite``의 원 결과 행을 계획의 키에 대응시켜 완전성·유일성·형·범위를
검사한 뒤 고정 절차(:func:`flatten_row`)로 판정 행을 만들고 통계 판정(:func:`decide_table`)을 한다.

원 행에서 읽는 값: ``d95``(1~1200 정수), ``censored``(참거짓, ``coverage_trace``의 지평 1200 D95 계산과 일치),
K25 = ``gen2.checkpoints["25"]["min_robot_knowledge"]``(0~1, ``decision`` 25, ``carried`` 참거짓), 기준선의 교환 완료율
``gen2.share.exchange_completion`` = [분자, 분모](비음수 정수, 분자 ≤ 분모; 주 조건 행은 필수, 다른 프로필은 있으면 검사).
팔은 비기본 공유 정책이면 행의 ``arm_id``가 계획의 (역할, 프로필) 식별자와 같고 ``arm_identity``를 다시 해시하면 같은 값이며
그 ``source``가 계획의 동결 소스 해시이고, ``share_options``가 계획의 정규화 옵션, ``gen2.share.options``가 정책이 실제로 쓰는
유효 옵션(``tune_select.recorded_share_options``, 기존 Relay 계열은 기본값 포함)인 것으로(감사 A-I2 B-I2-1, N4), 기본 ``all_pairs``(C9에 따라 행에 팔 키가 없음)는 팔 키가 없고
``gen2.share.policy``가 ``all_pairs``인 것으로 정한다. 모든 행은 계획의 규약 설정(``gen2.protocol_config``)과 프로필 해시
(``link_record.profile_hash``), 인코딩 compact, 지평 1200, 16대, val_v2 분할을 가져야 한다.

탈락과 재실행은 실행 장부(``--ledger``, 항목: ``arm``, ``profile``, ``policy``, ``map_id``, ``seed``, ``attempts`` =
[failed, failed] 또는 [failed, ok])에서만 가져온다. 무효 입력은 예외 대신 12.3절 코드로 끝난다: 계획·장부·키의 문제는
FAIL-KEYS, 빠진 키는 FAIL-DATA, 값·형 문제는 FAIL-VALUE, 실행 불가 선택은 FAIL-INFEAS·FAIL-PSEL.

무악화(12.6절 조건 2, B5): D95의 모든 칸(4프로필 x 상대 5개 x {R1, R1+AB, 풀링})에서 비열등 p_ni(1.05) ≤ 0.025,
유의한 악화 미검출 p_worse > 0.025, 비의 점추정 ≤ 1.00을 모두 만족해야 한다. 칸마다 세 값을 저장한다.

통계(12.5절): 지도 ``map_id`` 오름차순, 계열 factory·logistics·office 순 층화, 계열 안 복원 추출, B = 10,000,
``Generator(PCG64(20261201))``, 색인 행렬은 한 평가에서 한 번 만들고 모든 비교에 재사용. 구간은 선형 보간 분위수이며
양의 가중치가 붙은 +∞ 끝점이 있으면 +∞. 단측 p값은 동률을 귀무 쪽으로 센다. 재표집 횟수는 운영 경로에서 바꿀 수 없다
(시험용 축소 인자는 내부 함수 :func:`_decide_core`에만 있다).

사용:
    python scripts/gen3/analysis/g2_decide.py write-plan --selections S1.json,...,S5.json [--out PLAN.json]
    python scripts/gen3/analysis/g2_decide.py judge --plan PLAN.json --rows A.jsonl[,B.jsonl] [--ledger L.json] [--out OUT.json]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

B_DEFAULT = 10_000
SEED = 20261201
FAMILIES = ("factory", "logistics", "office")
FAMILY_MAPS = 10                       # 계열마다 지도 10장(12.5절 1)
POLICIES = ("R1", "R1+AB")
#: 판정 정책 = (eval_suite ``policy``, ``rules``).
POLICY_RUNS = {"R1": ("r1_local_window", "off"), "R1+AB": ("r1_local_window", "ab")}
#: 우위 비교 기준선 4개(12.2절). 순서는 Holm 동률 순서(12.5절 7). 3개만으로는 판정하지 않는다(12.3절).
BASELINES = ("marble_diff", "mocha_pull", "delta_crdt", "shi_ogm_sync")
CURRENT = "all_pairs"
#: 판정 팔 6개의 역할 이름. P = 주 제안(Relay+syncb 재선택), 현행 = ``all_pairs`` compact.
ROLES = ("P",) + BASELINES + (CURRENT,)
ROLE_SHARE = {"P": "neighbor_relay_syncb", "marble_diff": "marble_diff", "mocha_pull": "mocha_pull",
              "delta_crdt": "delta_crdt", "shi_ogm_sync": "shi_ogm_sync", CURRENT: "all_pairs"}
#: 21절 M 행의 direct 규칙(기준선은 1홉 메시지만 direct를 쓰는 정책 규칙, 제안과 현행은 없음).
ROLE_DIRECT = {"P": False, "marble_diff": True, "mocha_pull": True, "delta_crdt": True, "shi_ogm_sync": True,
               CURRENT: False}
PROFILES = ("rate1e4", "rate1e5", "wifi5_office", "loss30")
MAIN_PROFILE = "rate1e4"
SEEDS = (0, 1, 2, 3, 4)
SPLIT = "val_v2"
PROTOCOL = "e2e_message_arq"
ENCODING = "compact"
HORIZON = 1200
AGENTS = 16
CHECKPOINT = 25
NI_MARGIN = 1.05
KNOW_MARGIN = 0.95
ALPHA = 0.025
BCENS_LIMIT = 0.25
XCHG_LIMIT = 0.50
FAIL_ORDER = ("FAIL-PSEL", "FAIL-INFEAS", "FAIL-KEYS", "FAIL-DATA", "FAIL-VALUE", "FAIL-BCENS", "FAIL-XCHG",
              "FAIL-PERF", "FAIL-NEG", "FAIL-CENS", "FAIL-KNOW")
M_PLAN_FORMAT = "s2_g2_plan_v1"
#: 운영 M 계획의 기본 위치(조정이 끝난 뒤 ``write-plan``으로 만들고 커밋해 동결한다).
M_PLAN_PATH = ROOT / "docs" / "research" / "proposal" / "20261201_s2_plan_g2.json"
SYNCB_METHOD = "neighbor_relay_syncb"
#: 기본 ``all_pairs`` 행의 ``gen2.share`` 키(``ShareStats.summary`` + 끝 지식). 다른 정책의 옵션·수용 장부·교환 기록이 있으면
#: 현행 행이 아니다(현행은 C9에 따라 팔 식별자가 행에 없으므로 이 요약과 규약 설정으로 정체를 확인한다).
ALL_PAIRS_SHARE_KEYS = frozenset({"policy", "messages", "rewinds", "cells_sent", "cells_received", "duplicate_cells",
                                  "duplicate_fraction", "max_pair_bytes_sent", "pair_bytes_total",
                                  "min_robot_knowledge", "mean_robot_knowledge"})

#: ``(setting, profile, source) -> arm_id``. 기본은 공통 팔 모듈(``share_baselines.arm.arm_identity_from_setting``).
ArmIdFn = Callable[[Dict[str, Any], str, str], str]


# ------------------------------------------------------------------------------------------------ 통계 부품
def bootstrap_indices(families: Sequence[str], b: int = B_DEFAULT, seed: int = SEED) -> np.ndarray:
    """지도 계열 층화 복원 추출 색인 ``int[b, n_maps]``. ``families``는 ``map_id`` 오름차순으로 정렬한 지도들의 계열."""
    rng = np.random.Generator(np.random.PCG64(seed))
    fam = np.asarray(families)
    groups = [np.flatnonzero(fam == f) for f in FAMILIES if np.any(fam == f)]
    others = sorted(set(fam.tolist()) - set(FAMILIES))
    groups += [np.flatnonzero(fam == f) for f in others]
    out = np.empty((b, len(fam)), dtype=np.int64)
    for k in range(b):
        parts = [g[rng.integers(0, len(g), size=len(g))] for g in groups]
        out[k] = np.concatenate(parts)
    return out


def quantile_with_inf(values: np.ndarray, q: float) -> float:
    """선형 보간 분위수(NumPy ``method="linear"``와 같은 위치). 보간 두 끝점 중 양의 가중치가 붙은 쪽이 +∞이면 +∞."""
    v = np.sort(np.asarray(values, dtype=np.float64))
    pos = q * (len(v) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(v) - 1)
    w = pos - lo
    a, c = v[lo], v[hi]
    if (np.isinf(a) and (1 - w) > 0) or (np.isinf(c) and w > 0):
        return math.inf
    if w == 0:                                   # 끝점 하나에만 가중치(위 칸이 +∞여도 0 x ∞를 만들지 않음)
        return float(a)
    return float(a + (c - a) * w)


def ratio_draws(yp: np.ndarray, yb: np.ndarray, idx: np.ndarray) -> Tuple[float, np.ndarray]:
    """비 R = Σ yp / Σ yb(지도 합의 비)와 재표집 분포. 분모 0이면 분자 0일 때 1, 아니면 +∞."""
    def ratio(num, den):
        num, den = np.asarray(num, dtype=np.float64), np.asarray(den, dtype=np.float64)
        out = np.divide(num, den, out=np.full(num.shape, np.inf), where=den != 0)
        return np.where((den == 0) & (num == 0), 1.0, out)
    point = float(ratio(np.array([yp.sum()]), np.array([yb.sum()]))[0])
    draws = ratio(yp[idx].sum(axis=1), yb[idx].sum(axis=1))
    return point, draws


def p_at_least(draws: np.ndarray, threshold: float) -> float:
    return (1 + int(np.count_nonzero(draws >= threshold))) / (len(draws) + 1)


def p_at_most(draws: np.ndarray, threshold: float) -> float:
    return (1 + int(np.count_nonzero(draws <= threshold))) / (len(draws) + 1)


def holm(pvalues: Dict[str, float], order: Sequence[str], alpha: float = ALPHA) -> List[str]:
    """Holm 단계 하강. 같은 p값은 ``order`` 순서. 기각된 이름 목록."""
    ranked = sorted(pvalues, key=lambda k: (pvalues[k], list(order).index(k)))
    m = len(ranked)
    rejected = []
    for j, name in enumerate(ranked, start=1):
        if pvalues[name] <= alpha / (m - j + 1):
            rejected.append(name)
        else:
            break
    return rejected


def no_worse_cell(p_ni: float, p_worse: float, point: float) -> bool:
    """12.6절 조건 2의 한 칸(B5): 비열등 p_ni(1.05) ≤ 0.025, 유의한 악화 미검출 p_worse > 0.025, 점추정 ≤ 1.00을 모두 만족."""
    return p_ni <= ALPHA and p_worse > ALPHA and point <= 1.0


# ------------------------------------------------------------------------------------------------ 형 검사
def is_int(v: Any) -> bool:
    return isinstance(v, (int, np.integer)) and not isinstance(v, (bool, np.bool_))


def is_number(v: Any) -> bool:
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_)) \
        and math.isfinite(float(v))


def is_bool(v: Any) -> bool:
    return isinstance(v, (bool, np.bool_))


def dig(row: Any, *path: str) -> Any:
    cur = row
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def exchange_ok(ex: Any) -> bool:
    """교환 완료율 기록 [분자, 분모]: 비음수 정수 두 개, 분자 ≤ 분모."""
    return (isinstance(ex, (list, tuple)) and len(ex) == 2 and all(is_int(v) for v in ex)
            and 0 <= int(ex[0]) <= int(ex[1]))


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)


# ------------------------------------------------------------------------------------------------ 판정 행과 통계 판정
TABLE_KEYS = ("arm", "profile", "policy", "map_id", "family", "seed", "d95", "censored", "k25", "exchange")


def _table_key(r: Dict[str, Any]) -> tuple:
    return (r["arm"], r["profile"], r["policy"], r["map_id"], int(r["seed"]))


def _table_value_ok(r: Dict[str, Any], main: bool) -> bool:
    d, kn, c = r.get("d95"), r.get("k25"), r.get("censored")
    if not is_int(d) or not 1 <= int(d) <= HORIZON or not is_bool(c) or (bool(c) and int(d) != HORIZON):
        return False
    if not is_number(kn) or not 0.0 <= float(kn) <= 1.0:
        return False
    ex = r.get("exchange")
    if r["arm"] in BASELINES and main:
        return exchange_ok(ex)
    return ex is None or exchange_ok(ex)


def decide_table(table: Sequence[Dict[str, Any]], maps: Sequence[Tuple[str, str]], *,
                 infeasible: Iterable[str] = (), p_infeasible: bool = False) -> Dict[str, Any]:
    """판정 행(:data:`TABLE_KEYS`)의 G2 판정. 축(역할 6개, 프로필 4개, 정책 2개, 시드 0~4)은 모듈 상수이며 지도는 검증된 M
    계획의 (지도, 계열) 30장이다. 재표집 횟수는 12.5절의 10,000으로 고정이다."""
    return _decide_core(table, maps, infeasible=infeasible, p_infeasible=p_infeasible, b=B_DEFAULT)


def _decide_core(table: Sequence[Dict[str, Any]], maps: Sequence[Tuple[str, str]], *, infeasible: Iterable[str] = (),
                 p_infeasible: bool = False, b: int = B_DEFAULT, pre_codes: Iterable[str] = (),
                 errors: Optional[List[str]] = None) -> Dict[str, Any]:
    errors = list(errors or [])
    codes: List[str] = list(pre_codes)
    if p_infeasible:
        codes.append("FAIL-PSEL")
    infeasible = set(infeasible)
    if infeasible - set(BASELINES):
        raise ValueError(f"infeasible names must be baselines {BASELINES}: {sorted(infeasible)}")
    if infeasible:
        codes.append("FAIL-INFEAS")
    maps = sorted((str(m), str(f)) for m, f in maps)
    fams = [f for _, f in maps]
    if (len({m for m, _ in maps}) != len(maps) or len(maps) != FAMILY_MAPS * len(FAMILIES)
            or any(fams.count(f) != FAMILY_MAPS for f in FAMILIES)):
        raise ValueError("G2 needs 30 distinct maps, 10 per family factory, logistics, office (spec 12.5)")
    family_of = dict(maps)
    expected = {(a, f, p, m, s) for a in ROLES for f in PROFILES for p in POLICIES for m, _ in maps for s in SEEDS}
    seen: Dict[tuple, Dict[str, Any]] = {}
    bad_keys = bad_value = False
    for k, r in enumerate(table):
        if (not isinstance(r, dict) or set(r) != set(TABLE_KEYS) or not is_int(r.get("seed"))
                or not all(isinstance(r.get(x), str) for x in ("arm", "profile", "policy", "map_id", "family"))):
            errors.append(f"table row {k}: keys {sorted(r) if isinstance(r, dict) else type(r).__name__} or key types")
            bad_keys = True
            continue
        key = _table_key(r)
        if key in seen:
            errors.append(f"table row {k}: duplicate key {key}")
            bad_keys = True
        if key not in expected or r["family"] != family_of.get(r["map_id"]):
            errors.append(f"table row {k}: key {key} or family {r['family']!r} is not in the plan")
            bad_keys = True
            continue
        seen[key] = r
        if not _table_value_ok(r, r["profile"] == MAIN_PROFILE):
            errors.append(f"table row {k}: value out of type or range {key}")
            bad_value = True
    if bad_keys:
        codes.append("FAIL-KEYS")
    if expected - set(seen):
        missing = sorted(expected - set(seen))
        errors.append(f"missing {len(missing)} keys, first {missing[:3]}")
        codes.append("FAIL-DATA")
    if bad_value:
        codes.append("FAIL-VALUE")
    if codes:
        return _result(codes, {}, None, [], errors)

    map_ids = [m for m, _ in maps]
    idx = bootstrap_indices(fams, b=b)
    resample_sha = hashlib.sha256(idx.tobytes()).hexdigest()

    def values(arm, profile, policies, field):
        y = np.zeros(len(map_ids))
        for mi, m in enumerate(map_ids):
            vals = [float(min(seen[(arm, profile, p, m, s)][field], HORIZON)) if field == "d95"
                    else float(seen[(arm, profile, p, m, s)][field]) for p in policies for s in SEEDS]
            y[mi] = float(np.mean(vals))
        return y

    def censor_count(arm, profile, policy):
        return int(sum(bool(seen[(arm, profile, policy, m, s)]["censored"]) for m in map_ids for s in SEEDS))

    n_pol = len(map_ids) * len(SEEDS)
    cells: Dict[str, Dict[str, Any]] = {}
    # BCENS
    for f in PROFILES:
        for base in BASELINES:
            for p in POLICIES:
                c = censor_count(base, f, p)
                cells[f"bcens|{f}|{base}|{p}"] = {"censored": c, "episodes": n_pol, "rate": c / n_pol}
                if c / n_pol > BCENS_LIMIT:
                    codes.append("FAIL-BCENS")
    # XCHG(주 조건, 정책별 분자·분모도 기록)
    xchg_bad = []
    for base in BASELINES:
        tot = [0, 0]
        for p in POLICIES:
            num = sum(int(seen[(base, MAIN_PROFILE, p, m, s)]["exchange"][0]) for m in map_ids for s in SEEDS)
            den = sum(int(seen[(base, MAIN_PROFILE, p, m, s)]["exchange"][1]) for m in map_ids for s in SEEDS)
            cells[f"xchg|{base}|{p}"] = {"num": num, "den": den}
            tot = [tot[0] + num, tot[1] + den]
        cells[f"xchg|{base}|pooled"] = {"num": tot[0], "den": tot[1], "rate": (tot[0] / tot[1]) if tot[1] else None}
        if tot[1] == 0 or tot[0] / tot[1] < XCHG_LIMIT:
            xchg_bad.append(base)
    if xchg_bad:
        codes.append("FAIL-XCHG")
    # 조건 1: 주 조건 우위
    p_sup = {}
    for base in BASELINES:
        yp = values("P", MAIN_PROFILE, POLICIES, "d95")
        yb = values(base, MAIN_PROFILE, POLICIES, "d95")
        point, draws = ratio_draws(yp, yb, idx)
        p_sup[base] = p_at_least(draws, 1.0)
        cells[f"perf|{base}"] = {"point": point, "ci": [quantile_with_inf(draws, 0.025), quantile_with_inf(draws, 0.975)],
                                 "p_sup": p_sup[base]}
    if any(v > ALPHA for v in p_sup.values()):
        codes.append("FAIL-PERF")
    # 조건 2(세 조건 결합, B5), 4: 모든 칸
    neg = know = False
    comparators = list(BASELINES) + [CURRENT]
    for f in PROFILES:
        for comp in comparators:
            for label, pols in (("R1", ("R1",)), ("R1+AB", ("R1+AB",)), ("pooled", POLICIES)):
                point, draws = ratio_draws(values("P", f, pols, "d95"), values(comp, f, pols, "d95"), idx)
                p_ni = p_at_least(draws, NI_MARGIN)
                p_worse = p_at_most(draws, 1.0)
                ok = no_worse_cell(p_ni, p_worse, point)
                kp, kd = ratio_draws(values("P", f, pols, "k25"), values(comp, f, pols, "k25"), idx)
                p_kni = p_at_most(kd, KNOW_MARGIN)
                cells[f"{f}|{comp}|{label}"] = {"d95_point": point, "p_ni": p_ni, "p_worse": p_worse, "no_worse": ok,
                                                "k25_point": kp, "p_kni": p_kni,
                                                "d95_ci": [quantile_with_inf(draws, 0.025), quantile_with_inf(draws, 0.975)]}
                if not ok:
                    neg = True
                if p_kni > ALPHA:
                    know = True
    if neg:
        codes.append("FAIL-NEG")
    # 조건 3: 검열(정책별 점추정)
    cens = False
    for f in PROFILES:
        for comp in comparators:
            for p in POLICIES:
                cp, cc = censor_count("P", f, p) / n_pol, censor_count(comp, f, p) / n_pol
                cells[f"cens|{f}|{comp}|{p}"] = {"c_P": cp, "c_comp": cc}
                if cp > min(cc + 0.02, 0.05) + 1e-12:
                    cens = True
    if cens:
        codes.append("FAIL-CENS")
    if know:
        codes.append("FAIL-KNOW")
    statements = [b_ for b_ in holm(p_sup, BASELINES) if b_ not in xchg_bad]
    return _result(codes, cells, resample_sha, statements, errors)


def _result(codes: List[str], cells: Dict[str, Any], resample_sha: Optional[str], statements: List[str],
            errors: Optional[List[str]] = None) -> Dict[str, Any]:
    codes = [c for c in FAIL_ORDER if c in set(codes)]
    return {"state": "PASS" if not codes else "FAIL", "codes": codes, "cells": cells,
            "resample_sha256": resample_sha, "individual_statements": statements, "errors": list(errors or []),
            "label": "development set (val_v2) comparison"}


# ------------------------------------------------------------------------------------------------ M 계획(B4)
def _default_arm_id(setting: Dict[str, Any], profile: str, source: str) -> str:
    from sim2d_gen3.share_baselines.arm import arm_identity_from_setting
    return str(arm_identity_from_setting(setting, profile, source=source)["arm_id"])


_TS = None


def _tune_select():
    global _TS
    if _TS is None:
        spec = importlib.util.spec_from_file_location("g2_tune_select", ROOT / "scripts" / "gen3" / "tune_select.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _TS = mod
    return _TS


def role_setting(role: str, options: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """21절 M 행의 팔 설정(팔 식별자 재계산의 입력)."""
    return {"share": ROLE_SHARE[role], "options": dict(sorted((options or {}).items())), "protocol": PROTOCOL,
            "encoding": ENCODING, "representation": ENCODING, "queue": "fifo", "direct": ROLE_DIRECT[role]}


def expected_conditions() -> Dict[str, Dict[str, Any]]:
    """프로필별 규약 설정(``gen2.protocol_config``와 같은 형)과 프로필 해시. 평가기와 같은 규칙(legacy 사다리 ACK 10초)."""
    from sim2d_gen3.link_profiles import get_profile, profile_hash
    from sim2d_gen3.share_baselines.arm import protocol_for
    from sim2d_gen3.transport import protocol_asdict
    return {p: {"protocol_config": json.loads(json.dumps(protocol_asdict(protocol_for(PROTOCOL, p, ENCODING)))),
                "profile_hash": str(profile_hash(get_profile(p)))} for p in PROFILES}


def val_maps() -> Tuple[List[Dict[str, Any]], str]:
    from sim2d_gen3.map_suite import load_suite_catalog
    cat = load_suite_catalog()
    ids = sorted(cat.ids(SPLIT))
    return ([{"map_id": m, "family": str(cat.records[m]["family"]), "prepared_sha256": str(cat.records[m]["prepared_sha256"])}
             for m in ids], str(cat.catalog_sha256["catalog.json"]))


def build_m_plan(selections: Mapping[str, Mapping[str, Any]], *, arm_id_fn: Optional[ArmIdFn] = None,
                 source: Optional[str] = None) -> Dict[str, Any]:
    """조정 선택 기록(``tune_select.select_method`` 출력, 방법 이름 -> 기록)에서 M 계획을 만든다. 방법 5개(기준선 4개와
    ``neighbor_relay_syncb``)가 모두 있어야 하고, 각 기록은 동결 조정 계획 해시와 같은 해시, ``SELECTED`` 또는
    ``INFEASIBLE`` 상태, 선택 후보의 동결 옵션을 가져야 한다. 실행 불가 방법은 옵션과 식별자가 ``None``이다."""
    ts = _tune_select()
    arm_id_fn = arm_id_fn or _default_arm_id
    if source is None:
        from sim2d_gen3.share_baselines.arm import arm_source_sha256
        source = arm_source_sha256()
    methods = list(BASELINES) + [SYNCB_METHOD]
    if sorted(selections) != sorted(methods):
        raise ValueError(f"selections must cover exactly {methods}: {sorted(selections)}")
    maps, cat_sha = val_maps()
    arms: Dict[str, Any] = {}
    for role in ROLES:
        if role == CURRENT:
            sel = {"status": "fixed", "chosen": None}
            options: Optional[Dict[str, Any]] = {}
        else:
            method = ROLE_SHARE[role]
            rec = selections[method]
            if rec.get("tuning_plan_sha256") != ts.TUNING_PLAN_SHA256 or rec.get("method") != method:
                raise ValueError(f"{method}: selection record is not from the frozen tuning plan")
            if rec.get("status") == "SELECTED":
                frozen = {c["name"]: c["options"] for c in ts.frozen_candidates(method)}
                if rec.get("chosen") not in frozen or dict(rec.get("options") or {}) != frozen[rec["chosen"]]:
                    raise ValueError(f"{method}: chosen candidate or options differ from the frozen plan")
                options = dict(frozen[rec["chosen"]])
            elif rec.get("status") == "INFEASIBLE":
                options = None
            else:
                raise ValueError(f"{method}: selection status {rec.get('status')!r} cannot enter the M plan")
            sel = {"status": rec["status"], "chosen": rec.get("chosen")}
        setting = role_setting(role, options)
        ids = {p: (arm_id_fn(setting, p, source) if options is not None else None) for p in PROFILES}
        arms[role] = {"share": ROLE_SHARE[role], "options": options, "selection": sel,
                      "setting": {k: v for k, v in setting.items() if k != "options"}, "arm_id": ids}
    return {"format": M_PLAN_FORMAT,
            "spec": "docs/research/proposal/20261201_s2_baseline_fidelity_spec.md v3.1 sections 12, 21 (M rows)",
            "split": SPLIT, "suite_catalog_sha256": cat_sha, "maps": maps, "seeds": list(SEEDS),
            "profiles": list(PROFILES), "main_profile": MAIN_PROFILE,
            "policies": {k: {"policy": v[0], "rules": v[1]} for k, v in POLICY_RUNS.items()},
            "horizon": HORIZON, "agents": AGENTS, "checkpoint_decision": CHECKPOINT, "protocol": PROTOCOL,
            "encoding": ENCODING, "conditions": expected_conditions(), "arm_source_sha256": source,
            "tuning_plan_sha256": ts.TUNING_PLAN_SHA256, "arms": arms}


def check_m_plan(plan: Any, *, arm_id_fn: Optional[ArmIdFn] = None, maps: Optional[List[Dict[str, Any]]] = None,
                 conditions: Optional[Dict[str, Any]] = None) -> List[str]:
    """M 계획 검증. 고정 축(프로필, 주 조건, 시드, 정책, 역할, 지평, 대수, 규약)은 모듈 상수와, 지도 30장은 지도 스위트의
    val_v2(파일 해시와 계열)와, 규약 설정은 :func:`expected_conditions`와, 팔 식별자는 설정에서 다시 계산한 값과 대조한다.
    빈 목록이면 통과."""
    errs: List[str] = []
    if not isinstance(plan, dict):
        return ["M plan is not an object"]
    fixed = {"format": M_PLAN_FORMAT, "split": SPLIT, "seeds": list(SEEDS), "profiles": list(PROFILES),
             "main_profile": MAIN_PROFILE, "horizon": HORIZON, "agents": AGENTS, "checkpoint_decision": CHECKPOINT,
             "protocol": PROTOCOL, "encoding": ENCODING,
             "policies": {k: {"policy": v[0], "rules": v[1]} for k, v in POLICY_RUNS.items()}}
    for k, v in fixed.items():
        if plan.get(k) != v:
            errs.append(f"plan {k} = {plan.get(k)!r} differs from the fixed {v!r}")
    if maps is None:
        maps, _ = val_maps()
    if plan.get("maps") != maps:
        errs.append("plan maps differ from the 30 val_v2 maps of the suite (id, family, file hash)")
    if conditions is None:
        conditions = expected_conditions()
    if plan.get("conditions") != conditions:
        errs.append("plan protocol configs or profile hashes differ from the evaluation rule")
    arms = plan.get("arms")
    if not isinstance(arms, dict) or sorted(arms) != sorted(ROLES):
        return errs + [f"plan arms must be exactly {ROLES}"]
    source = plan.get("arm_source_sha256")
    if not isinstance(source, str) or len(source) != 64:
        errs.append("plan arm_source_sha256 missing")
        return errs
    ts = _tune_select()                                     # 감사 A-I2 N4: 조정 계획 해시와 동결 격자 소속을 다시 대조
    if plan.get("tuning_plan_sha256") != ts.TUNING_PLAN_SHA256:
        errs.append(f"plan tuning_plan_sha256 differs from the frozen {ts.TUNING_PLAN_SHA256}")
    for role in ROLES:
        if role == CURRENT or not isinstance(arms.get(role), dict):
            continue
        entry = arms[role]
        sel = entry.get("selection") or {}
        if sel.get("status") == "SELECTED":
            frozen = {c["name"]: c["options"] for c in ts.frozen_candidates(ROLE_SHARE[role])}
            if sel.get("chosen") not in frozen or entry.get("options") != frozen[sel["chosen"]]:
                errs.append(f"plan arm {role}: chosen candidate or options are not a frozen tuning candidate")
        elif sel.get("status") == "INFEASIBLE" and sel.get("chosen") is not None:
            errs.append(f"plan arm {role}: an INFEASIBLE selection names a candidate")
    arm_id_fn = arm_id_fn or _default_arm_id
    for profile in PROFILES:
        ids = []
        for role in ROLES:
            entry = arms[role]
            if not isinstance(entry, dict) or entry.get("share") != ROLE_SHARE[role]:
                errs.append(f"plan arm {role}: share differs")
                continue
            if entry.get("setting") != {k: v for k, v in role_setting(role, {}).items() if k != "options"}:
                errs.append(f"plan arm {role}: setting differs from the M row rule")
            opts = entry.get("options")
            status = (entry.get("selection") or {}).get("status")
            if role == CURRENT and (opts != {} or status != "fixed"):
                errs.append("plan arm all_pairs must have no options and status fixed")
            if opts is None:
                if status != "INFEASIBLE" or dig(entry, "arm_id", profile) is not None:
                    errs.append(f"plan arm {role}: options missing without an INFEASIBLE selection")
                continue
            if status not in ("SELECTED", "fixed") or not isinstance(opts, dict):
                errs.append(f"plan arm {role}: selection status {status!r}")
                continue
            want = arm_id_fn(role_setting(role, opts), profile, source)
            if dig(entry, "arm_id", profile) != want:
                errs.append(f"plan arm {role} {profile}: arm_id differs from the recomputed {want}")
            ids.append(want)
        if len(set(ids)) != len(ids):
            errs.append(f"plan arms of {profile} do not have distinct arm identifiers")
    return errs


def plan_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# ------------------------------------------------------------------------------------------------ 원 행 -> 판정 행(B4)
def _check_d95_censor(row: Dict[str, Any]) -> Optional[str]:
    from sim2d_gen3.metrics import d95_with_censoring
    d95, cens, trace = row.get("d95"), row.get("censored"), row.get("coverage_trace")
    if not is_int(d95) or not 1 <= int(d95) <= HORIZON:
        return "d95 is not an integer in 1..1200"
    if not is_bool(cens):
        return "censored is not a bool"
    if not isinstance(trace, (list, tuple)) or not trace or not all(is_number(v) for v in trace):
        return "coverage_trace missing or not finite numbers"
    if (int(d95), bool(cens)) != tuple(d95_with_censoring(trace, HORIZON, threshold=0.95)):
        return "d95 and censored disagree with coverage_trace at the horizon 1200"
    if bool(cens) and len(trace) != HORIZON:                  # 감사 A-I2 M3: 조기 중단된 짧은 궤적의 검열 거부
        return "censored row whose coverage_trace is not 1200 decisions long"
    if not bool(cens) and len(trace) < int(d95):
        return "coverage_trace is shorter than d95"
    return None


def row_role(row: Dict[str, Any], plan: Dict[str, Any], profile: str) -> Tuple[Optional[str], Optional[str]]:
    """원 행의 판정 팔 역할(모듈 설명의 규칙) 또는 사유."""
    if not any(k in row for k in ("arm_id", "share_policy", "share_options", "arm_identity")):
        share = dig(row, "gen2", "share")
        if not isinstance(share, dict) or share.get("policy") != "all_pairs" or not set(share) <= ALL_PAIRS_SHARE_KEYS:
            return None, "row without arm keys is not an all_pairs row (policy or summary keys of another policy)"
        return CURRENT, None
    aid = row.get("arm_id")
    ident = row.get("arm_identity")
    try:
        from sim2d_gen3.share_baselines.arm import arm_id_of_identity
        if not isinstance(ident, dict) or arm_id_of_identity(ident) != aid:
            return None, "arm_identity does not hash to arm_id"
    except ValueError as exc:
        return None, f"arm_identity invalid: {exc}"
    if ident.get("source") != plan["arm_source_sha256"] or ident.get("profile") != profile:
        return None, "arm_identity source or profile differs from the plan"
    for role in ROLES:
        if role != CURRENT and dig(plan, "arms", role, "arm_id", profile) == aid:
            share = ROLE_SHARE[role]
            if row.get("share_policy") != share or ident.get("share") != share:
                return None, f"share policy of the row differs from arm {role}"
            ts = _tune_select()
            opts = plan["arms"][role]["options"]
            norm = ts.normalized_options(share, opts)
            if row.get("share_options") != norm or ident.get("share_options") != norm:
                return None, f"share_options of the row differ from the planned options of arm {role}"
            share_rec = dig(row, "gen2", "share")
            if not isinstance(share_rec, dict) or share_rec.get("policy") != share \
                    or share_rec.get("options") != ts.recorded_share_options(share, opts):
                return None, f"gen2.share policy or effective options differ from arm {role}"
            return role, None
    return None, f"arm_id {aid!r} is not a planned arm of {profile}"


def flatten_row(row: Dict[str, Any], role: str, policy: str, family: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """검증한 원 행 하나를 판정 행으로 옮기는 고정 절차. D95, 검열, K25, 교환 완료율의 형·범위·출처를 검사한다."""
    bad = _check_d95_censor(row)
    if bad:
        return None, bad
    cp = dig(row, "gen2", "checkpoints", str(CHECKPOINT))
    if not isinstance(cp, dict) or not is_int(cp.get("decision")) or int(cp["decision"]) != CHECKPOINT \
            or not is_bool(cp.get("carried")):
        return None, "checkpoint 25 record missing or with a wrong decision or carried flag"
    k25 = cp.get("min_robot_knowledge")
    if not is_number(k25) or not 0.0 <= float(k25) <= 1.0:
        return None, "checkpoint 25 min_robot_knowledge is not a number in 0..1"
    share = dig(row, "gen2", "share")
    has_ex = isinstance(share, dict) and "exchange_completion" in share
    ex = share.get("exchange_completion") if has_ex else None
    if role in BASELINES and row.get("link_profile") == MAIN_PROFILE and not has_ex:
        return None, "exchange_completion missing in a main-condition baseline row"
    if has_ex and not exchange_ok(ex):
        return None, "exchange_completion is not [numerator, denominator] non-negative integers with num <= den"
    return {"arm": role, "profile": str(row["link_profile"]), "policy": policy, "map_id": str(row["map_id"]),
            "family": family, "seed": int(row["seed"]), "d95": int(row["d95"]), "censored": bool(row["censored"]),
            "k25": float(k25), "exchange": [int(ex[0]), int(ex[1])] if has_ex and role in BASELINES else None}, None


def judge(rows: Sequence[Any], plan: Any, ledger: Optional[Sequence[Any]] = None, *,
          arm_id_fn: Optional[ArmIdFn] = None, plan_maps: Optional[List[Dict[str, Any]]] = None,
          plan_conditions: Optional[Dict[str, Any]] = None, _b: int = B_DEFAULT) -> Dict[str, Any]:
    """운영 G2 판정. 계획 검증 → 원 행 대응·검사 → 장부 대조 → 고정 절차의 판정 행 → :func:`decide_table`의 통계.
    ``arm_id_fn``, ``plan_maps``, ``plan_conditions``, ``_b``는 시험 주입용이며 CLI는 쓰지 않는다."""
    errors = check_m_plan(plan, arm_id_fn=arm_id_fn, maps=plan_maps, conditions=plan_conditions)
    if errors:
        return _result(["FAIL-KEYS"], {}, None, [], ["plan: " + e for e in errors])
    arms = plan["arms"]
    infeasible = [b_ for b_ in BASELINES if arms[b_]["options"] is None]
    p_infeasible = arms["P"]["options"] is None
    maps = {m["map_id"]: m for m in plan["maps"]}
    by_run = {v: k for k, v in POLICY_RUNS.items()}
    codes: List[str] = []
    table: Dict[tuple, Dict[str, Any]] = {}
    for k, r in enumerate(rows):
        where = f"row {k}"
        if not isinstance(r, dict):
            errors.append(f"{where}: not an object")
            codes.append("FAIL-KEYS")
            continue
        profile = r.get("link_profile")
        policy = by_run.get((r.get("policy"), r.get("rules")))
        m = maps.get(r.get("map_id"))
        if profile not in PROFILES or policy is None or m is None:
            errors.append(f"{where}: profile, policy or map is not in the plan")
            codes.append("FAIL-KEYS")
            continue
        if (r.get("split") != SPLIT or r.get("protocol") != PROTOCOL or r.get("horizon") != HORIZON
                or r.get("num_agents") != AGENTS or dig(r, "gen2", "transport", "encoding") != ENCODING
                or "protocol_params" in r or r.get("map_sha256") != m["prepared_sha256"]
                or r.get("map_family") != m["family"]
                or _canon(dig(r, "gen2", "protocol_config")) != _canon(plan["conditions"][profile]["protocol_config"])
                or dig(r, "link_record", "profile_hash") != plan["conditions"][profile]["profile_hash"]):
            errors.append(f"{where}: split, condition, protocol config or map hash and family differ from the plan")
            codes.append("FAIL-KEYS")
            continue
        if not is_int(r.get("seed")) or int(r["seed"]) not in SEEDS:
            errors.append(f"{where}: seed {r.get('seed')!r} is not an integer seed of the plan")
            codes.append("FAIL-VALUE" if r.get("seed") in SEEDS else "FAIL-KEYS")
            continue
        role, why = row_role(r, plan, profile)
        if role is None:
            errors.append(f"{where}: {why}")
            codes.append("FAIL-KEYS")
            continue
        if arms[role]["options"] is None:
            errors.append(f"{where}: row of the infeasible arm {role}")
            codes.append("FAIL-KEYS")
            continue
        key = (role, profile, policy, str(r["map_id"]), int(r["seed"]))
        if key in table:
            errors.append(f"{where}: duplicate key {key}")
            codes.append("FAIL-KEYS")
            continue
        flat, bad = flatten_row(r, role, policy, m["family"])
        if bad:
            errors.append(f"{where} {key}: {bad}")
            codes.append("FAIL-VALUE")
            table[key] = None             # 키는 있으나 값이 무효(결측으로 다시 세지 않는다)
            continue
        table[key] = flat
    # 실행 장부: 빠진 키는 같은 키로 한 번 다시 실행(12.3절)
    seen_ledger = set()
    for k, e in enumerate(ledger or ()):
        where = f"ledger {k}"
        if not isinstance(e, dict) or set(e) != {"arm", "profile", "policy", "map_id", "seed", "attempts"} \
                or not is_int(e.get("seed")):
            errors.append(f"{where}: malformed entry")
            codes.append("FAIL-KEYS")
            continue
        key = (e["arm"], e["profile"], e["policy"], e["map_id"], int(e["seed"]))
        if (e["arm"] not in ROLES or e["profile"] not in PROFILES or e["policy"] not in POLICIES
                or e["map_id"] not in maps or int(e["seed"]) not in SEEDS or key in seen_ledger):
            errors.append(f"{where}: key {key} is not a plan key or is repeated")
            codes.append("FAIL-KEYS")
            continue
        seen_ledger.add(key)
        att = e["attempts"]
        if att not in (["failed", "failed"], ["failed", "ok"]):
            errors.append(f"{where}: attempts must be [failed, failed] or [failed, ok]")
            codes.append("FAIL-KEYS")
        elif att[-1] == "ok" and key not in table:
            errors.append(f"{where}: rerun reported ok but the row is missing")
            codes.append("FAIL-KEYS")
        elif att[-1] == "failed" and key in table:
            errors.append(f"{where}: rerun reported failed but a row exists")
            codes.append("FAIL-KEYS")
    flat_rows = [v for v in table.values() if v is not None]     # 값이 무효인 키(None)는 FAIL-VALUE로 이미 끝났다
    expected ={(a, f, p, m_, s) for a in ROLES for f in PROFILES for p in POLICIES for m_ in maps for s in SEEDS
                if arms[a]["options"] is not None}
    missing = expected - set(table)
    if missing:
        errors.append(f"missing {len(missing)} keys after reruns, first {sorted(missing)[:3]}")
        codes.append("FAIL-DATA")
    pre = list(codes)
    if infeasible or p_infeasible or pre:
        if infeasible:
            pre.append("FAIL-INFEAS")
        if p_infeasible:
            pre.append("FAIL-PSEL")
        return _result(pre, {}, None, [], errors)
    out = _decide_core(flat_rows, [(m_["map_id"], m_["family"]) for m_ in plan["maps"]], b=_b, errors=errors)
    return out


# ------------------------------------------------------------------------------------------------ CLI
def _read_rows(paths: str) -> List[Any]:
    rows: List[Any] = []
    for p in str(paths).split(","):
        if p:
            rows += [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Gen.3.7 G2 development comparison (spec section 12)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    wp = sub.add_parser("write-plan", help="build the frozen M plan from the five tuning selection records")
    wp.add_argument("--selections", required=True, help="comma list of tune_select select --out JSON files")
    wp.add_argument("--out", default=str(M_PLAN_PATH))
    jp = sub.add_parser("judge", help="judge raw eval_suite rows against the frozen M plan")
    jp.add_argument("--plan", default=str(M_PLAN_PATH))
    jp.add_argument("--rows", required=True, help="comma list of eval_suite JSONL files")
    jp.add_argument("--ledger", default=None, help="JSON list of rerun records (optional)")
    jp.add_argument("--out", default=None, help="write the full result with every cell here")
    args = ap.parse_args(argv)
    if args.cmd == "write-plan":
        sel = {}
        for p in args.selections.split(","):
            rec = json.loads(Path(p).read_text(encoding="utf-8"))
            if rec.get("method") in sel:
                raise SystemExit(f"duplicate selection for {rec.get('method')}")
            sel[rec.get("method")] = rec
        text = json.dumps(build_m_plan(sel), ensure_ascii=True, indent=1, sort_keys=True) + "\n"
        Path(args.out).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {args.out} sha256 {hashlib.sha256(text.encode('utf-8')).hexdigest()}")
        return 0
    try:
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8"))
        psha = plan_sha256(Path(args.plan))
    except (OSError, ValueError) as exc:
        plan, psha = None, None
        print(f"plan not readable: {exc}", file=sys.stderr)
    ledger = json.loads(Path(args.ledger).read_text(encoding="utf-8")) if args.ledger else []
    out = judge(_read_rows(args.rows), plan, ledger)
    out["plan_sha256"] = psha
    text = json.dumps(out, ensure_ascii=True, indent=1, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in out.items() if k != "cells"}, ensure_ascii=True, indent=1, sort_keys=True))
    return 0 if out["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
