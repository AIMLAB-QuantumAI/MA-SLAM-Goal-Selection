"""gen3 평가 지표(계획 5절, 문제 정의 v2 1.4절). 모든 함수는 순수 함수이고 난수는 ``seed``로 고정한다.

단위: D95와 시점 지표는 **결정 수**(1부터 센다). 한 결정은 ``max_travel_per_decision`` 마이크로스텝이고,
gen3 환경에서 한 마이크로스텝은 ``micro_step_s``초이므로 초로 바꾸려면 둘을 곱한다.

결과 행(dict)의 키는 ``scripts/gen3/eval_suite.py``가 쓰는 것과 같다: ``map_id``, ``seed``(스폰·에피소드 시드),
``training_seed``(학습 정책이면 학습 시드, 비학습 기준선이면 ``None``), ``d95``, ``censored``, ``coverage_trace``,
``gen2``(이동 거리·전송 요약).
"""
from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np


# ---------------------------------------------------------------------------------------------- per-episode metrics
def time_to_fraction(coverage_trace: Sequence[float], fraction: float) -> Optional[int]:
    """첫 번째로 탐색률이 ``fraction`` 이상이 된 결정 번호(1부터). 도달하지 못하면 ``None``(검열).

    ``coverage_trace[k]``는 결정 ``k+1``이 끝난 뒤의 팀 합집합 탐색률이다. Explore-Bench(2022)가 쓰는 90%·99% 시점
    지표의 결정 단위 판이다(Explore-Bench 원문은 로컬에 없어 정의 세부를 확인하지 못함). 환경은 목표 탐색률(기본 0.95)
    에서 에피소드를 끝내므로 99% 시점은 ``target_coverage``를 0.99 이상으로 둔 평가에서만 관측된다.
    """
    if not 0.0 < float(fraction) <= 1.0:
        raise ValueError("fraction must be in (0, 1]")
    for k, value in enumerate(coverage_trace):
        if float(value) >= float(fraction):
            return k + 1
    return None


def d95_with_censoring(coverage_trace: Sequence[float], horizon: int, threshold: float = 0.95) -> Tuple[int, bool]:
    """``(D95, censored)``. D95 = 탐색률이 처음 ``threshold`` 이상이 된 결정 번호. 지평 ``horizon`` 안에 도달하지
    못하면 ``(horizon, True)``(공통 지평의 행정 검열). 지평을 넘는 궤적은 지평에서 자른다."""
    horizon = int(horizon)
    if horizon < 1:
        raise ValueError("horizon must be >= 1")
    hit = time_to_fraction(list(coverage_trace)[:horizon], threshold)
    return (horizon, True) if hit is None else (hit, False)


def restricted_mean(values: Sequence[float], censored: Sequence[bool], horizon: float) -> float:
    """공통 지평 ``horizon``의 제한 평균 생존 시간(RMST)을 ``mean(min(T, horizon))``으로 구한다.

    모든 검열이 같은 지평의 **행정 검열**이면 Kaplan-Meier 곡선은 지평까지 경험적 생존 함수와 같고, 그 아래 면적
    (RMST)은 검열된 값에 상한 ``horizon``을 넣은 평균과 정확히 같다. 따라서 이 값은 새 정보를 주지 않으며(환경 감사
    U5), 검열 비율·성공률·지평 민감도와 함께 보고해야 한다. 지평보다 이른 시점의 검열(행정 검열이 아닌 경우)은 이
    등식이 성립하지 않으므로 오류로 거부한다.
    """
    v = np.asarray(values, dtype=np.float64)
    c = np.asarray(censored, dtype=bool)
    if v.shape != c.shape or v.size == 0:
        raise ValueError("values and censored must be nonempty and of the same length")
    if np.any(c & (v < horizon)):
        raise ValueError("restricted_mean assumes administrative censoring at the common horizon")
    return float(np.minimum(v, float(horizon)).mean())


def success_rate(censored: Sequence[bool]) -> float:
    """지평 안에 목표 탐색률에 도달한 에피소드의 비율(= 1 - 검열 비율)."""
    c = np.asarray(censored, dtype=bool)
    if c.size == 0:
        raise ValueError("empty input")
    return float(1.0 - c.mean())


def censoring_rate(censored: Sequence[bool]) -> float:
    c = np.asarray(censored, dtype=bool)
    if c.size == 0:
        raise ValueError("empty input")
    return float(c.mean())


def median_with_censoring(values: Sequence[float], censored: Sequence[bool], horizon: float) -> Optional[float]:
    """검열을 구별한 표본 중앙값(F3 수정 X4B-07).

    정의: 값을 지평 ``horizon``에서 자른 뒤 (값, 검열 여부) 순으로 정렬한다(같은 값이면 관측된 사건이 검열보다 앞).
    중앙 위치(홀수 개면 가운데 하나, 짝수 개면 가운데 둘, ``numpy.median``과 같은 위치)가 모두 **관측된 사건**이면
    그 값(짝수면 두 값의 평균)이 중앙값이다. 중앙 위치에 **검열된 관측**이 하나라도 있으면 그 값은 "지평까지 도달하지
    못함"이라 실제 값을 모르므로 ``None``(정의되지 않음)이다.

    * 지평에서 **성공한 관측**(D95 = 지평, 검열 아님)은 사건이다. 예: 값 [3, 3], 검열 [False, False], 지평 3 -> 3.
    * 지평에서 **검열된 관측**(D95 = 지평, 검열)은 사건이 아니다. 예: 값 [3, 3], 검열 [True, True] -> None.
    * 예전 구현은 검열 표시를 보지 않고 "중앙값이 지평 이상이면 None"으로 정해 지평 성공을 미정으로 잘못 표시했다.
    """
    v = np.minimum(np.asarray(values, dtype=np.float64), float(horizon))
    c = np.asarray(censored, dtype=bool)
    if v.size == 0 or v.shape != c.shape:
        raise ValueError("values and censored must be nonempty and of the same length")
    order = np.lexsort((c.astype(np.int8), v))          # 값 오름차순, 같은 값이면 사건(0)이 검열(1)보다 앞
    vs, cs = v[order], c[order]
    n = v.size
    mid = [n // 2] if n % 2 else [n // 2 - 1, n // 2]
    if any(cs[i] for i in mid):
        return None
    return float(np.mean([vs[i] for i in mid]))


def overlap_ratio(discovery_counts: np.ndarray) -> float:
    """겹침 비율 = (둘 이상의 로봇이 **각자 자기 라이다로 처음 알아낸** 칸 수) / (한 로봇이라도 자기 라이다로 알아낸 칸 수).

    ``discovery_counts[y, x]``는 그 칸을 자기 센싱으로 발견한 로봇 수다(``Gen3Env.discovery_counts``). 메시지로 먼저
    받은 칸은 그 로봇의 발견으로 세지 않으므로, 이 비율은 "통신이 막지 못한 중복 탐색"을 잰다. 정의 근거: 겹침 지표의
    목적은 중복 탐색의 정도이고, 지나간 칸이 아니라 센서로 드러낸 칸이 탐색 작업의 단위이기 때문이다. 0이면 중복이
    없고 1이면 발견한 모든 칸이 둘 이상에게서 나왔다. Explore-Bench(2022)의 겹침 지표 정의와 같은지는 원문이 로컬에
    없어 확인하지 못했다.
    """
    counts = np.asarray(discovery_counts)
    found = int(np.count_nonzero(counts >= 1))
    return float(np.count_nonzero(counts >= 2)) / found if found else 0.0


# ---------------------------------------------------------------------------------------------- condition record (F1, X309)
LINK_RECORD_SCHEMA = "gen2_link_record_v1"
#: 요약·비교 결과가 잃지 않아야 하는 조건 필드(``link_record``의 키).
LINK_RECORD_KEYS = ("profile_name", "profile_hash", "measured", "protocol", "encoding", "information_structure")


def robot_knowledge(beliefs: np.ndarray, gt_map: np.ndarray, alive: np.ndarray, *, free: int = 1,
                    occupied: int = -1) -> np.ndarray:
    """[Gen.3.6] 살아 있는 로봇마다 자기 믿음이 정답 지도의 자유 칸을 아는 비율(float [n_alive]). ``beliefs``는 ``[N, H, W]``,
    정답 지도는 벽이 ``occupied``, 나머지가 자유 칸이다. 자유 칸이 없으면 모두 1이다."""
    free_cells = np.asarray(gt_map) != occupied
    total = int(free_cells.sum())
    idx = np.flatnonzero(np.asarray(alive, dtype=bool))
    if total == 0:
        return np.ones(idx.size)
    return np.array([float(np.count_nonzero((beliefs[i] == free) & free_cells)) / total for i in idx])


def link_record(profile: Any, protocol: Any, information_structure: str) -> Dict[str, Any]:
    """결과 행에 넣을 링크 조건 기록. ``profile``은 ``LinkProfile``, ``protocol``은 ``ProtocolConfig``.

    프로필 이름, 파라미터 해시(``link_profiles.profile_hash``: 이름·provenance 제외), 파라미터 전체,
    ``provenance.measured``(측정 보정 여부, 기본 프로필은 모두 False), 사다리 이름, 규약 이름·인코딩·경로 비용·ACK
    시간 초과, 정보 구조를 담는다. JSON 직렬화 가능하다."""
    from .transport import protocol_record

    from .link_model import SHADOW_CORRELATION_BASIS, WALL_TRAVERSAL
    from .link_profiles import profile_hash, profile_params

    prov = dict(getattr(profile, "provenance", {}) or {})
    return {"schema": LINK_RECORD_SCHEMA, "profile_name": str(profile.name), "profile_hash": profile_hash(profile),
            "measured": prov.get("measured"), "value_basis": prov.get("value_basis"), "ladder": prov.get("ladder"),
            "randomization_spread": prov.get("randomization_spread"), "profile_params": profile_params(profile),
            "protocol": str(protocol.name), "encoding": str(protocol.encoding), "routing": str(protocol.routing),
            "protocol_config": protocol_record(protocol), "information_structure": str(information_structure),
            "shadow_correlation_basis": SHADOW_CORRELATION_BASIS, "wall_traversal": WALL_TRAVERSAL}


def row_link_record(row: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """행의 ``link_record``(없으면 None)."""
    rec = row.get("link_record")
    return dict(rec) if isinstance(rec, Mapping) else None


def link_conditions(rows: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    """행들의 조건 필드(``LINK_RECORD_KEYS``) 조합과 개수. 요약 함수가 이 정보를 잃지 않도록 함께 돌려준다.

    ``mixed``가 True면 서로 다른 조건(프로필 해시·규약·인코딩·정보 구조 등)이 한 요약에 섞였다는 뜻이다.
    ``missing``은 ``link_record``가 없는 행 수(그런 행은 조건을 확인할 수 없다)."""
    combos: Dict[Tuple[Any, ...], int] = {}
    missing = 0
    for r in rows:
        rec = row_link_record(r)
        if rec is None:
            missing += 1
            continue
        key = tuple(rec.get(k) for k in LINK_RECORD_KEYS)
        combos[key] = combos.get(key, 0) + 1
    listed = [dict(zip(LINK_RECORD_KEYS, k), rows=n) for k, n in sorted(combos.items(), key=lambda kv: repr(kv[0]))]
    return {"conditions": listed, "mixed": len(listed) > 1, "missing": missing,
            "any_measured": any(c["measured"] for c in listed)}


# ---------------------------------------------------------------------------------------------- summaries
def _stats(x: Sequence[float]) -> Dict[str, float]:
    a = np.asarray(x, dtype=np.float64)
    if a.size == 0:
        return {"n": 0, "mean": float("nan"), "std": float("nan"), "min": float("nan"), "max": float("nan")}
    return {"n": int(a.size), "mean": float(a.mean()), "std": float(a.std(ddof=1)) if a.size > 1 else 0.0,
            "min": float(a.min()), "max": float(a.max())}


def travel_summary(rows: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    """이동 거리 요약. 행마다 ``gen3.travel.distance_cells_total``(팀 합, 셀 단위 유클리드 변위 합),
    ``distance_m_total``, ``moves_total``(로봇이 칸을 바꾼 마이크로스텝 수의 팀 합)을 모은다."""
    rows = list(rows)
    t = [r["gen2"]["travel"] for r in rows]
    return {"distance_cells_total": _stats([x["distance_cells_total"] for x in t]),
            "distance_m_total": _stats([x["distance_m_total"] for x in t]),
            "moves_total": _stats([x["moves_total"] for x in t]),
            "unit": "cells (euclidean between consecutive micro-step cells); metres = cells * cell_size_m",
            "link_conditions": link_conditions(rows)}


def comm_summary(rows: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    """통신 요약: 응용 바이트 생성·전달·폐기, 전달률, 지연 평균, 링크 재전송, 단절 폐기, 평균 성분 수."""
    rows = list(rows)
    tr = [r["gen2"].get("transport", {}) for r in rows]
    gen = [x.get("app_bytes_generated", 0) for x in tr]
    dlv = [x.get("app_bytes_delivered", 0) for x in tr]
    return {"app_bytes_generated": _stats(gen), "app_bytes_delivered": _stats(dlv),
            "app_bytes_dropped": _stats([x.get("app_bytes_dropped", 0) for x in tr]),
            "delivery_fraction": float(sum(dlv)) / float(sum(gen)) if sum(gen) else float("nan"),
            "latency_mean_s": _stats([x.get("latency_mean_s", 0.0) for x in tr]),
            "link_retry_count": _stats([x.get("link_retry_count", 0) for x in tr]),
            "link_down_drops": _stats([x.get("drop_reasons", {}).get("link_down", 0) for x in tr]),
            "mean_components": _stats([r["gen2"].get("mean_components", float("nan")) for r in rows]),
            "link_conditions": link_conditions(rows)}


# ---------------------------------------------------------------------------------------------- paired bootstrap
def _pairs(target_rows, baseline_rows, key):
    """Pair rows by (map_id, seed). A baseline without training seeds (deterministic, non-learned) pairs with every
    training seed of the target on that (map, seed); otherwise the training seeds must match too."""
    base: Dict[Tuple[Any, Any, Any], float] = {}
    for r in baseline_rows:
        k = (r["map_id"], r["seed"], r.get("training_seed"))
        if k in base:
            raise ValueError(f"duplicate baseline row {k}")
        base[k] = float(r[key])
    out = []
    seen = set()
    for r in target_rows:
        ts = r.get("training_seed")
        k = (r["map_id"], r["seed"], ts)
        if k in seen:
            raise ValueError(f"duplicate target row {k}")
        seen.add(k)
        b = base.get(k, base.get((r["map_id"], r["seed"], None)))
        if b is None:
            raise ValueError(f"no baseline row for map {r['map_id']} seed {r['seed']} training seed {ts}")
        out.append((str(r["map_id"]), ts, r["seed"], float(r[key]), b))
    if not out:
        raise ValueError("no pairs")
    return out


def _ts_sort_key(v: Any) -> Tuple[bool, str]:
    return (v is None, repr(v))


def pairing_completeness(target_rows: Sequence[Mapping[str, Any]],
                         baseline_rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """짝 자료가 **완전 격자**인지 검사한다(F3 수정 X4B-02). 결과 ``{"complete", "reasons", ...}``.

    완전 격자의 조건:

    1. 대상 행의 (지도, 배치 시드, 학습 시드)에 중복이 없고, 기준 행도 같다.
    2. 대상의 지도 집합 M, 학습 시드 집합 S에 대해 지도 x 학습 시드의 모든 칸이 있고, 모든 칸의 배치 시드 집합이 같다
       (칸별 개수가 같다). 학습 시드가 없는(비학습) 대상이면 S = {None}.
    3. 기준이 비학습(학습 시드 None만)이면 기준의 (지도, 배치 시드) 집합이 대상의 (지도, 배치 시드) 집합과 **같다**(기준에만
       있는 행도 허용하지 않는다: 추가 기준 행을 조용히 버리면 지도 구성이 바뀐다). 기준이 학습 정책이면 기준의 (지도, 배치
       시드, 학습 시드) 집합이 대상과 같다. 학습 시드가 있는 행과 없는 행이 기준 안에 섞이면 불완전이다.

    불완전 자료를 그대로 재표집하면 빈 칸을 건너뛰어 반복마다 표본 구성이 달라지고, 실패한 지도가 빠진 부분 집합에서 유리한
    판정이 나올 수 있다(감사 X4B-02 재현)."""
    reasons: List[str] = []
    t_keys = [(str(r["map_id"]), r["seed"], r.get("training_seed")) for r in target_rows]
    b_keys = [(str(r["map_id"]), r["seed"], r.get("training_seed")) for r in baseline_rows]
    t_dup = len(t_keys) - len(set(t_keys))
    b_dup = len(b_keys) - len(set(b_keys))
    if t_dup:
        reasons.append(f"대상 행 중복 {t_dup}개")
    if b_dup:
        reasons.append(f"기준 행 중복 {b_dup}개")
    maps = sorted({k[0] for k in t_keys})
    tseeds = sorted({k[2] for k in t_keys}, key=_ts_sort_key)
    cells: Dict[Tuple[str, Any], set] = defaultdict(set)
    for m, s, ts in t_keys:
        cells[(m, ts)].add(s)
    spawn_sets = {frozenset(cells.get((m, ts), set())) for m in maps for ts in tseeds}
    missing_cells = [(m, ts) for m in maps for ts in tseeds if not cells.get((m, ts))]
    if missing_cells:
        reasons.append(f"지도 x 학습 시드 칸 {len(missing_cells)}개가 비었다(예: {missing_cells[0]})")
    if len(spawn_sets - {frozenset()}) > 1:
        reasons.append("칸마다 배치 시드 집합이 다르다(칸별 개수 또는 시드 불일치)")
    b_ts = {k[2] for k in b_keys}
    t_ms = {(k[0], k[1]) for k in t_keys}
    if not b_keys:
        reasons.append("기준 행이 없다")
    elif b_ts == {None}:
        b_ms = {(k[0], k[1]) for k in b_keys}
        extra, lack = b_ms - t_ms, t_ms - b_ms
        if extra:
            reasons.append(f"기준에만 있는 (지도, 배치 시드) {len(extra)}개(예: {sorted(extra, key=repr)[0]})")
        if lack:
            reasons.append(f"대상에만 있는 (지도, 배치 시드) {len(lack)}개(예: {sorted(lack, key=repr)[0]})")
    elif None in b_ts:
        reasons.append("기준 행에 학습 시드가 있는 행과 없는 행이 섞였다")
    else:
        extra, lack = set(b_keys) - set(t_keys), set(t_keys) - set(b_keys)
        if extra:
            reasons.append(f"기준에만 있는 (지도, 배치 시드, 학습 시드) {len(extra)}개(예: {sorted(extra, key=repr)[0]})")
        if lack:
            reasons.append(f"대상에만 있는 (지도, 배치 시드, 학습 시드) {len(lack)}개(예: {sorted(lack, key=repr)[0]})")
    counts = sorted({len(cells.get((m, ts), ())) for m in maps for ts in tseeds})
    return {"complete": not reasons, "reasons": reasons, "n_maps": len(maps), "n_training_seeds": len(tseeds),
            "cell_spawn_counts": counts, "n_target_rows": len(t_keys), "n_baseline_rows": len(b_keys)}


def bootstrap_indices(maps: Sequence[str], training_seeds: Sequence[Any], cells: Mapping[Tuple[str, Any], List[int]],
                      rng: np.random.Generator, resample_maps: bool = True,
                      resample_training_seeds: bool = True, resample_within: bool = True) -> np.ndarray:
    """One replicate of the crossed (map x training seed) stratified bootstrap -> indices into the pair list.

    Maps are drawn with replacement (uncertainty about new maps of the same generator). Training seeds are drawn with
    replacement **once per replicate and shared by every map** (one training seed is one trained policy used on all
    maps, so its effect is crossed with the map effect; drawing it per map would treat correlated pairs as
    independent). Inside each drawn (map, training seed) cell the spawn seeds are drawn with replacement (Agarwal 2021
    stratified bootstrap: resample runs inside each stratum). A level that is switched off keeps its units as they are.
    """
    m = list(maps)
    s = list(training_seeds)
    pick_m = [m[i] for i in rng.integers(0, len(m), len(m))] if resample_maps else m
    pick_s = [s[i] for i in rng.integers(0, len(s), len(s))] if resample_training_seeds else s
    idx: List[int] = []
    for mm in pick_m:
        for ss in pick_s:
            cell = cells.get((mm, ss))
            if not cell:
                continue
            if resample_within:
                idx.extend(cell[i] for i in rng.integers(0, len(cell), len(cell)))
            else:
                idx.extend(cell)
    return np.asarray(idx, dtype=np.int64)


def _improve_prob(t: np.ndarray, b: np.ndarray, lower_is_better: bool) -> float:
    better = (t < b) if lower_is_better else (t > b)
    return float(np.mean(better + 0.5 * (t == b)))


def paired_ratio_bootstrap(target_rows: Sequence[Mapping[str, Any]], baseline_rows: Sequence[Mapping[str, Any]], *,
                           key: str = "d95", n_boot: int = 2000, seed: int = 0, alpha: float = 0.05,
                           lower_is_better: bool = True, resample_maps: bool = True,
                           resample_training_seeds: bool = True, resample_within: bool = True,
                           allow_incomplete: bool = False) -> Dict[str, Any]:
    """지도별 짝 비교와 층화 부트스트랩 95% 구간(기본 ``alpha=0.05``).

    [F3, X4B-02] 자료는 :func:`pairing_completeness`의 **완전 격자**여야 한다. 아니면 ``ValueError``다(기준에만 있는 행,
    지도 x 학습 시드 칸 누락, 칸별 배치 시드 불일치). ``allow_incomplete=True``는 탐색 참고용 예외이며 결과의
    ``complete``가 False이고 ``incomplete_reasons``에 이유가 남는다(확증 판정에 쓰지 않는다).

    짝: 같은 ``map_id``와 ``seed``(같은 지도, 같은 스폰)의 대상 행과 기준선 행. 기준선에 ``training_seed``가 없으면
    (결정적 비학습 기준선) 대상의 모든 학습 시드와 같은 기준선 값을 짝으로 쓴다.

    통계량:
      * ``ratio``: 대상 평균 / 기준선 평균(짝 전체의 평균의 비). D95처럼 작을수록 좋은 지표면 1보다 작을 때 개선.
      * ``diff``: 대상 - 기준선의 짝 평균.
      * ``map_ratio_mean``: 지도별 평균의 비를 지도에 걸쳐 평균한 값(보조).
      * ``p_improve``: 짝에서 대상이 기준선보다 좋을 확률(동률은 0.5). Agarwal 2021의 개선 확률을 짝 단위로 쓴 것.
    재표집: :func:`bootstrap_indices`(지도와 학습 시드의 교차 계층, 그 안의 스폰 시드). 구간은 백분위 구간이다.
    같은 ``seed``면 같은 결과다.
    """
    pairs = _pairs(target_rows, baseline_rows, key)
    completeness = pairing_completeness(target_rows, baseline_rows)
    if not completeness["complete"] and not allow_incomplete:
        raise ValueError("incomplete paired grid (F3 X4B-02): " + "; ".join(completeness["reasons"]))
    t = np.array([p[3] for p in pairs])
    b = np.array([p[4] for p in pairs])
    maps = sorted({p[0] for p in pairs})
    tseeds = sorted({p[1] for p in pairs}, key=lambda v: (v is None, v))
    cells: Dict[Tuple[str, Any], List[int]] = defaultdict(list)
    for i, p in enumerate(pairs):
        cells[(p[0], p[1])].append(i)
    map_of = np.array([maps.index(p[0]) for p in pairs])

    def stats(idx: np.ndarray) -> Tuple[float, float, float, float]:
        tt, bb = t[idx], b[idx]
        ratio = float(tt.mean() / bb.mean()) if bb.mean() != 0 else float("nan")
        mr = []
        for mi in np.unique(map_of[idx]):
            sel = idx[map_of[idx] == mi]
            if b[sel].mean() != 0:
                mr.append(t[sel].mean() / b[sel].mean())
        return ratio, float((tt - bb).mean()), float(np.mean(mr)) if mr else float("nan"), _improve_prob(tt, bb, lower_is_better)

    full = np.arange(len(pairs))
    point = stats(full)
    rng = np.random.default_rng(seed)
    reps = []
    for _ in range(int(n_boot)):
        idx = bootstrap_indices(maps, tseeds, cells, rng, resample_maps, resample_training_seeds, resample_within)
        if idx.size:
            reps.append(stats(idx))
    reps_a = np.array(reps)
    lo, hi = 100 * alpha / 2, 100 * (1 - alpha / 2)
    names = ("ratio", "diff", "map_ratio_mean", "p_improve")
    out: Dict[str, Any] = {"n_pairs": len(pairs), "n_maps": len(maps), "n_training_seeds": len(tseeds),
                           "key": key, "lower_is_better": lower_is_better, "n_boot": int(n_boot), "seed": int(seed),
                           "resampling": {"maps": resample_maps, "training_seeds_crossed": resample_training_seeds,
                                          "spawn_seeds_within_cell": resample_within},
                           "target_mean": float(t.mean()), "baseline_mean": float(b.mean()),
                           "target_link_conditions": link_conditions(target_rows),
                           "baseline_link_conditions": link_conditions(baseline_rows)}
    for k, name in enumerate(names):
        col = reps_a[:, k] if reps_a.size else np.array([float("nan")])
        col = col[np.isfinite(col)]
        out[name] = {"point": point[k],
                     "ci": [float(np.percentile(col, lo)), float(np.percentile(col, hi))] if col.size else [math.nan, math.nan]}
    out["p_ratio_below_1"] = float(np.mean(reps_a[:, 0] < 1.0)) if reps_a.size else float("nan")
    out["complete"] = bool(completeness["complete"])
    out["incomplete_reasons"] = list(completeness["reasons"])
    out["cell_spawn_counts"] = completeness["cell_spawn_counts"]
    return out


# ---------------------------------------------------------------------------------------------- P-robust joint bootstrap
def _keyed(rows: Sequence[Mapping[str, Any]], what: str) -> Dict[Tuple[str, Any, Any], Mapping[str, Any]]:
    out: Dict[Tuple[str, Any, Any], Mapping[str, Any]] = {}
    for r in rows:
        k = (str(r["map_id"]), r["seed"], r.get("training_seed"))
        if k in out:
            raise ValueError(f"duplicate {what} row {k}")
        out[k] = r
    return out


def degradation_ratio_bootstrap(model_nominal: Sequence[Mapping[str, Any]], model_degraded: Sequence[Mapping[str, Any]],
                                base_nominal: Sequence[Mapping[str, Any]], base_degraded: Sequence[Mapping[str, Any]], *,
                                key: str = "d95", n_boot: int = 2000, seed: int = 0, alpha: float = 0.05,
                                resample_maps: bool = True, resample_training_seeds: bool = True,
                                resample_within: bool = True) -> Dict[str, Any]:
    """열화 비의 **공동 재표집**(F3 8번, P-robust).

    정의(작을수록 좋은 D95 기준):

    * 열화 비 ``deg = mean(D95(열화)) / mean(D95(명목)) - 1``(같은 짝 집합의 평균의 비).
    * 상대 감소 ``rel = (deg_기준 - deg_모델) / deg_기준``. 기준 열화 비가 0 이하이면 정의되지 않는다(``nan``).
    * 명목 비 ``mean(D95_모델(명목)) / mean(D95_기준(명목))``와 명목 성공률 차이 ``성공률_모델 - 성공률_기준``(검열 표시
      ``censored``가 있을 때)도 함께 낸다(P-robust의 명목 비열등 조건 판단용).

    짝: 모델의 (지도, 배치 시드, 학습 시드) 한 칸마다 모델 명목·모델 열화·기준 명목·기준 열화 네 값을 맞춘다. 기준이 비학습
    (학습 시드 None)이면 모델의 모든 학습 시드와 같은 기준 값이 짝이 된다. **한 번의 재표집 인덱스**(:func:`bootstrap_indices`,
    지도 x 학습 시드 교차, 칸 안 배치 시드)로 네 값을 함께 뽑아 모든 통계량을 같은 표본에서 잰다(두 열화 비를 따로
    재표집하면 공분산을 잃는다). 자료는 완전 격자여야 한다(:func:`pairing_completeness`, 아니면 ``ValueError``).
    같은 ``seed``면 같은 결과다."""
    mn, md = _keyed(model_nominal, "model nominal"), _keyed(model_degraded, "model degraded")
    bn, bd = _keyed(base_nominal, "baseline nominal"), _keyed(base_degraded, "baseline degraded")
    if set(mn) != set(md):
        raise ValueError("incomplete paired grid (F3): model nominal and degraded rows cover different "
                         f"(map, seed, training seed) keys ({len(set(mn) ^ set(md))} differ)")
    if set(bn) != set(bd):
        raise ValueError("incomplete paired grid (F3): baseline nominal and degraded rows cover different keys "
                         f"({len(set(bn) ^ set(bd))} differ)")
    comp = pairing_completeness(list(mn.values()), list(bn.values()))
    if not comp["complete"]:
        raise ValueError("incomplete paired grid (F3 X4B-02): " + "; ".join(comp["reasons"]))
    keys = sorted(mn, key=lambda k: (k[0], repr(k[1]), _ts_sort_key(k[2])))
    base_learned = any(k[2] is not None for k in bn)

    def bkey(k):
        return k if base_learned else (k[0], k[1], None)

    a_mn = np.array([float(mn[k][key]) for k in keys])
    a_md = np.array([float(md[k][key]) for k in keys])
    a_bn = np.array([float(bn[bkey(k)][key]) for k in keys])
    a_bd = np.array([float(bd[bkey(k)][key]) for k in keys])
    has_c = all("censored" in mn[k] and "censored" in bn[bkey(k)] for k in keys)
    s_m = np.array([0.0 if bool(mn[k]["censored"]) else 1.0 for k in keys]) if has_c else None
    s_b = np.array([0.0 if bool(bn[bkey(k)]["censored"]) else 1.0 for k in keys]) if has_c else None
    maps = sorted({k[0] for k in keys})
    tseeds = sorted({k[2] for k in keys}, key=_ts_sort_key)
    cells: Dict[Tuple[str, Any], List[int]] = defaultdict(list)
    for i, k in enumerate(keys):
        cells[(k[0], k[2])].append(i)

    def ratio(x, y):
        return float(x.mean() / y.mean()) if y.mean() != 0 else float("nan")

    def stats(idx: np.ndarray) -> Tuple[float, ...]:
        dm = ratio(a_md[idx], a_mn[idx]) - 1.0
        db = ratio(a_bd[idx], a_bn[idx]) - 1.0
        rel = (db - dm) / db if (math.isfinite(db) and db > 0) else float("nan")
        nom = ratio(a_mn[idx], a_bn[idx])
        sd = float(s_m[idx].mean() - s_b[idx].mean()) if has_c else float("nan")
        return dm, db, db - dm, rel, nom, sd

    names = ("model_degradation", "baseline_degradation", "degradation_diff", "rel_reduction", "nominal_ratio",
             "nominal_success_diff")
    point = stats(np.arange(len(keys)))
    rng = np.random.default_rng(seed)
    reps = []
    for _ in range(int(n_boot)):
        idx = bootstrap_indices(maps, tseeds, cells, rng, resample_maps, resample_training_seeds, resample_within)
        reps.append(stats(idx))
    reps_a = np.array(reps) if reps else np.zeros((0, len(names)))
    lo, hi = 100 * alpha / 2, 100 * (1 - alpha / 2)
    out: Dict[str, Any] = {"n_pairs": len(keys), "n_maps": len(maps), "n_training_seeds": len(tseeds), "key": key,
                           "n_boot": int(n_boot), "seed": int(seed), "alpha": float(alpha), "complete": True,
                           "baseline_learned": base_learned, "success_known": has_c,
                           "resampling": {"maps": resample_maps, "training_seeds_crossed": resample_training_seeds,
                                          "spawn_seeds_within_cell": resample_within, "joint": True}}
    for j, name in enumerate(names):
        col = reps_a[:, j] if reps_a.size else np.array([])
        fin = col[np.isfinite(col)]
        out[name] = {"point": point[j],
                     "ci": [float(np.percentile(fin, lo)), float(np.percentile(fin, hi))] if fin.size else [math.nan, math.nan],
                     "undefined_replicates": int(col.size - fin.size)}
    return out
