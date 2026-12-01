"""[Gen.3.7] G2 사전 판정(개발 비교) 도구. 명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` 12절(v3.1).

입력은 결과 행(사전)의 목록과 판정 설정이다. 행 하나가 에피소드 하나이며 필요한 키는 ``arm``, ``profile``, ``policy``
(R1 또는 R1+AB), ``map_id``, ``family``, ``seed``, ``d95``(1~1200 정수, 미도달은 1200), ``censored``(불), ``k25``(25결정
최저 로봇 지식, 0~1), 기준선 행은 선택적으로 ``exchange``([분자, 분모], 교환 완료율). 최종 상태는 PASS 또는 FAIL이며
FAIL 사유 코드(12.3절)를 함께 돌려준다. 보류 상태는 없다.

통계(12.5절): 지도 ``map_id`` 오름차순, 계열 factory·logistics·office 순 층화, 계열 안 복원 추출, B = 10,000,
``Generator(PCG64(20261201))``, 색인 행렬은 한 평가에서 한 번 만들고 모든 비교에 재사용. 구간은 선형 보간 분위수이며
양의 가중치가 붙은 +∞ 끝점이 있으면 +∞. 단측 p값은 동률을 귀무 쪽으로 센다.

사용: python scripts/gen3/analysis/g2_decide.py ROWS.jsonl SPEC.json
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

B_DEFAULT = 10_000
SEED = 20261201
FAMILIES = ("factory", "logistics", "office")
POLICIES = ("R1", "R1+AB")
#: 우위 비교 기준선 4개(12.2절). 순서는 Holm 동률 순서(12.5절 7). 3개만으로는 판정하지 않는다(12.3절).
BASELINES = ("marble_diff", "mocha_pull", "delta_crdt", "shi_ogm_sync")
NI_MARGIN = 1.05
KNOW_MARGIN = 0.95
ALPHA = 0.025
BCENS_LIMIT = 0.25
XCHG_LIMIT = 0.50
FAIL_ORDER = ("FAIL-PSEL", "FAIL-INFEAS", "FAIL-KEYS", "FAIL-DATA", "FAIL-VALUE", "FAIL-BCENS", "FAIL-XCHG",
              "FAIL-PERF", "FAIL-NEG", "FAIL-CENS", "FAIL-KNOW")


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


# ------------------------------------------------------------------------------------------------ 판정
def _key(r: Dict[str, Any]) -> tuple:
    return (r["arm"], r["profile"], r["policy"], r["map_id"], int(r["seed"]))


def decide(rows: Sequence[Dict[str, Any]], spec: Dict[str, Any], b: int = B_DEFAULT) -> Dict[str, Any]:
    """G2 최종 상태. ``spec``: ``P``(주 제안 팔), ``baselines``(4개), ``current``(현행 팔), ``profiles``, ``main_profile``,
    ``maps``, ``families``({map_id: 계열}), ``seeds``, 선택 ``infeasible``(실행 불가 기준선 목록), ``p_infeasible``(불)."""
    if sorted(spec["baselines"]) != sorted(BASELINES):
        raise ValueError(f"G2 compares against all four baselines {BASELINES}, got {spec['baselines']}")
    codes: List[str] = []
    if spec.get("p_infeasible"):
        codes.append("FAIL-PSEL")
    if set(spec.get("infeasible", ())) & set(BASELINES):
        codes.append("FAIL-INFEAS")
    comparators = list(BASELINES) + [spec["current"]]
    arms = [spec["P"]] + comparators
    expected = {(a, f, p, m, int(s)) for a in arms for f in spec["profiles"] for p in POLICIES
                for m in spec["maps"] for s in spec["seeds"]}
    seen: Dict[tuple, Dict[str, Any]] = {}
    dup = unexpected = False
    for r in rows:
        k = _key(r)
        if k in seen:
            dup = True
        if k not in expected:
            unexpected = True
        seen[k] = r
    if dup or unexpected:
        codes.append("FAIL-KEYS")
    if expected - set(seen):
        codes.append("FAIL-DATA")
    bad_value = False
    for k in expected & set(seen):
        r = seen[k]
        d, kn = r.get("d95"), r.get("k25")
        if (not isinstance(d, (int, np.integer)) or isinstance(d, bool) or not 1 <= int(d) <= 1200
                or not isinstance(kn, (int, float, np.floating)) or not math.isfinite(float(kn))
                or not 0.0 <= float(kn) <= 1.0):
            bad_value = True
    if bad_value:
        codes.append("FAIL-VALUE")
    if codes:
        return _result(codes, {}, None, [])

    maps = sorted(spec["maps"])
    idx = bootstrap_indices([spec["families"][m] for m in maps], b=b)
    resample_sha = hashlib.sha256(idx.tobytes()).hexdigest()[:16]

    def values(arm, profile, policies, field):
        y = np.zeros(len(maps))
        for mi, m in enumerate(maps):
            vals = [float(min(seen[(arm, profile, p, m, int(s))][field], 1200)) if field == "d95"
                    else float(seen[(arm, profile, p, m, int(s))][field]) for p in policies for s in spec["seeds"]]
            y[mi] = float(np.mean(vals))
        return y

    def censor_rate(arm, profile, policy):
        flags = [bool(seen[(arm, profile, policy, m, int(s))]["censored"]) for m in maps for s in spec["seeds"]]
        return float(np.mean(flags))

    cells: Dict[str, Dict[str, Any]] = {}
    # BCENS
    for f in spec["profiles"]:
        for base in BASELINES:
            for p in POLICIES:
                if censor_rate(base, f, p) > BCENS_LIMIT:
                    codes.append("FAIL-BCENS")
                    break
            else:
                continue
            break
        if "FAIL-BCENS" in codes:
            break
    # XCHG(주 조건)
    xchg_bad = []
    for base in BASELINES:
        num = den = 0.0
        for p in POLICIES:
            for m in maps:
                for s in spec["seeds"]:
                    ex = seen[(base, spec["main_profile"], p, m, int(s))].get("exchange")
                    if ex is not None:
                        num += float(ex[0])
                        den += float(ex[1])
        if den == 0 or num / den < XCHG_LIMIT:
            xchg_bad.append(base)
    if xchg_bad:
        codes.append("FAIL-XCHG")
    # 조건 1: 주 조건 우위
    p_sup = {}
    for base in BASELINES:
        yp = values(spec["P"], spec["main_profile"], POLICIES, "d95")
        yb = values(base, spec["main_profile"], POLICIES, "d95")
        point, draws = ratio_draws(yp, yb, idx)
        p_sup[base] = p_at_least(draws, 1.0)
        cells[f"perf|{base}"] = {"point": point, "ci": [quantile_with_inf(draws, 0.025), quantile_with_inf(draws, 0.975)],
                                 "p_sup": p_sup[base]}
    if any(v > ALPHA for v in p_sup.values()):
        codes.append("FAIL-PERF")
    # 조건 2, 4: 모든 칸
    neg = know = False
    for f in spec["profiles"]:
        for comp in comparators:
            for label, pols in (("R1", ("R1",)), ("R1+AB", ("R1+AB",)), ("pooled", POLICIES)):
                point, draws = ratio_draws(values(spec["P"], f, pols, "d95"), values(comp, f, pols, "d95"), idx)
                p_ni = p_at_least(draws, NI_MARGIN)
                kp, kd = ratio_draws(values(spec["P"], f, pols, "k25"), values(comp, f, pols, "k25"), idx)
                p_kni = p_at_most(kd, KNOW_MARGIN)
                cells[f"{f}|{comp}|{label}"] = {"d95_point": point, "p_ni": p_ni, "k25_point": kp, "p_kni": p_kni,
                                                "d95_ci": [quantile_with_inf(draws, 0.025), quantile_with_inf(draws, 0.975)]}
                if not (p_ni <= ALPHA and point <= 1.0):
                    neg = True
                if p_kni > ALPHA:
                    know = True
    if neg:
        codes.append("FAIL-NEG")
    # 조건 3: 검열(정책별 점추정)
    cens = False
    for f in spec["profiles"]:
        for comp in comparators:
            for p in POLICIES:
                cp, cc = censor_rate(spec["P"], f, p), censor_rate(comp, f, p)
                if cp > min(cc + 0.02, 0.05) + 1e-12:
                    cens = True
    if cens:
        codes.append("FAIL-CENS")
    if know:
        codes.append("FAIL-KNOW")
    statements = [b_ for b_ in holm(p_sup, BASELINES) if b_ not in xchg_bad]
    return _result(codes, cells, resample_sha, statements)


def _result(codes: List[str], cells: Dict[str, Any], resample_sha: Optional[str], statements: List[str]):
    codes = [c for c in FAIL_ORDER if c in set(codes)]
    return {"state": "PASS" if not codes else "FAIL", "codes": codes, "cells": cells,
            "resample_sha256": resample_sha, "individual_statements": statements,
            "label": "development set (val_v2) comparison"}


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    rows = [json.loads(l) for l in Path(args[0]).read_text(encoding="utf-8").splitlines() if l.strip()]
    spec = json.loads(Path(args[1]).read_text(encoding="utf-8"))
    out = decide(rows, spec)
    print(json.dumps({k: v for k, v in out.items() if k != "cells"}, ensure_ascii=False, indent=1))
    return 0 if out["state"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
