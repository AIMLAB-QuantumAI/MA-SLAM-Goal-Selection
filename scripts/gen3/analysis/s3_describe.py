"""S3 평가(val_v2)의 기술 통계(사전등록 8.3절, 판정과 별개).

G3 판정(``g3_decide.py judge``)이 끝난 뒤에만 실행한다. 대기열 종료 기록과 ``analysis/g3_report.json``이 없으면 거부한다
(사전등록 1절 4: 대기열이 끝나기 전에는 D95와 바이트를 보지 않는다). 보류 집합 ``test_*`` 경로도 거부한다.

팔과 조건의 대응은 판정기와 같다(동결 계획의 ``condition_arm``). 판정기의 동결·값 규칙은 다시 적용하지 않으며, 이 출력은
원고의 기술 표(평균 D95, 검열률, 바이트, 전달률, 지연, 재전송, 중복, 최저 지식, 모드 통계)에만 쓴다.

사용:
    python scripts/gen3/analysis/s3_describe.py --out-root <평가 출력 폴더>
산출: ``<out-root>/analysis/s3_describe.json``
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import g3_decide as G3  # noqa: E402

HYBRID_FIELDS = ("relay_fraction", "mode_switches", "stall_abandons", "relay_messages", "direct_messages",
                 "rho_hat_max")


def _num(v: Any) -> Optional[float]:
    return float(v) if G3.is_number(v) else None


def _row(row: Dict[str, Any]) -> Dict[str, Any]:
    g = row.get("gen2", {}) or {}
    t = g.get("transport", {}) or {}
    sh = g.get("share", {}) or {}
    cp = (g.get("checkpoints") or {}).get(str(G3.CHECKPOINT)) or {}
    out = dict(map_id=str(row["map_id"]), seed=int(row["seed"]), d95=min(float(row["d95"]), G3.HORIZON),
               censored=bool(row["censored"]), gen=_num(t.get("app_bytes_generated")),
               dlv=_num(t.get("app_bytes_delivered")), drp=_num(t.get("app_bytes_dropped")),
               att=_num(t.get("bytes_attempted")), lat=_num(t.get("latency_mean_s")), retry=_num(t.get("retry_count")),
               reasons={k: float(v) for k, v in (t.get("drop_reasons") or {}).items() if G3.is_number(v)},
               dup=_num(sh.get("duplicate_fraction")), kmin=_num(sh.get("min_robot_knowledge")),
               k25=_num(cp.get("min_robot_knowledge")), gen25=_num(cp.get("app_bytes_generated")),
               rewinds=_num(sh.get("rewinds")), ncomp=_num(g.get("mean_components")))
    for k in HYBRID_FIELDS:
        out[k] = _num(sh.get(k))
    gd = sh.get("gate_deferrals")
    if isinstance(gd, dict):
        out["gate_deferrals"] = float(sum(v for v in gd.values() if G3.is_number(v)))
    return out


def _mean(rows: List[Dict[str, Any]], key: str) -> Optional[float]:
    v = [r[key] for r in rows if r.get(key) is not None]
    return float(np.mean(v)) if v else None


def summarize(rows_by_policy: Dict[str, List[Dict[str, Any]]]) -> Dict[str, Any]:
    """정책별 행 목록 -> 풀링 요약. 평균 D95는 판정기의 비와 같은 가중치(지도별 정책·시드 평균의 지도 평균)다."""
    rows = [r for rs in rows_by_policy.values() for r in rs]
    by_map: Dict[str, List[float]] = defaultdict(list)
    for r in rows:
        by_map[r["map_id"]].append(r["d95"])
    gen, dlv, drp = _mean(rows, "gen"), _mean(rows, "dlv"), _mean(rows, "drp")
    out: Dict[str, Any] = {
        "episodes": len(rows), "maps": len(by_map),
        "d95_mean": float(np.mean([np.mean(v) for v in by_map.values()])) if by_map else None,
        "censored_rate": (sum(r["censored"] for r in rows) / len(rows)) if rows else None,
        "mb": gen / 1e6 if gen is not None else None,
        "mb25": (_mean(rows, "gen25") or 0.0) / 1e6 if _mean(rows, "gen25") is not None else None,
        "mb_attempted": (_mean(rows, "att") / 1e6) if _mean(rows, "att") is not None else None,
        "deliv_pct": 100.0 * dlv / gen if gen and dlv is not None else None,
        "dropped_pct": 100.0 * drp / gen if gen and drp is not None else None,
        "delay_s": _mean(rows, "lat"), "retx": _mean(rows, "retry"), "dup_frac": _mean(rows, "dup"),
        "min_know": _mean(rows, "kmin"), "min_know25": _mean(rows, "k25"), "rewinds": _mean(rows, "rewinds"),
        "ncomp": _mean(rows, "ncomp"),
        "d95_per_policy": {p: (float(np.mean([r["d95"] for r in rs])) if rs else None)
                           for p, rs in rows_by_policy.items()},
    }
    kinds = sorted({k for r in rows for k in r["reasons"]})
    out["drop_reasons_mean"] = {k: float(np.mean([r["reasons"].get(k, 0.0) for r in rows])) for k in kinds}
    for k in HYBRID_FIELDS + ("gate_deferrals",):
        v = _mean(rows, k)
        if v is not None:
            out[k] = v
    return out


BASELINES = ("CUR", "TCP", "DDS", "E2E", "RP", "RS")


def pairwise_ratios(d95: Mapping[tuple, float], map_families: Mapping[str, str], seeds: Sequence[int],
                    arms: Sequence[str], conds: Sequence[str], b: int = G3.B_DEFAULT) -> Dict[str, Any]:
    """기술 비교(판정과 별개): 조건마다 각 팔의 CUR 대비 비와 H 대비 비, 그리고 H 대 '그 조건에서 평균 D95가 가장 작은
    기준선'의 비. 집계와 재표집은 판정기와 같다(지도별 정책·시드 평균, 지도 합의 비, 계열 층화 B회, 같은 씨앗).
    ``d95``: (arm, cond, policy, map_id, seed) -> min(D95, 1200). 키가 하나라도 빠진 팔은 그 조건에서 건너뛴다.
    최선 기준선은 결과를 본 뒤 고르는 사후 선택이므로 그 구간은 기술용이다."""
    G = G3.g2()
    maps = sorted((str(m), str(f)) for m, f in map_families.items())
    map_ids = [m for m, _ in maps]
    idx = G.bootstrap_indices([f for _, f in maps], b=b, seed=G3.SEED)

    def complete(arm: str, cond: str, pols: Sequence[str]) -> bool:
        return all((arm, cond, p, m, int(s)) in d95 for p in pols for m in map_ids for s in seeds)

    def vals(arm: str, cond: str, pols: Sequence[str]) -> np.ndarray:
        return np.array([np.mean([d95[(arm, cond, p, m, int(s))] for p in pols for s in seeds]) for m in map_ids])

    def cmp(a: str, bb: str, cond: str, pols: Sequence[str]) -> Dict[str, Any]:
        pt, dr = G.ratio_draws(vals(a, cond, pols), vals(bb, cond, pols), idx)
        return {"point": float(pt), "ci": [float(G.quantile_with_inf(dr, 0.025)), float(G.quantile_with_inf(dr, 0.975))]}

    out: Dict[str, Any] = {}
    for cond in conds:
        row: Dict[str, Any] = {"vs_CUR": {}, "H_vs": {}, "per_policy_vs_CUR": {}}
        have = [a for a in arms if complete(a, cond, G3.POLICIES)]
        if "CUR" in have:
            for a in have:
                if a != "CUR":
                    row["vs_CUR"][a] = cmp(a, "CUR", cond, G3.POLICIES)
                    row["per_policy_vs_CUR"][a] = {p: cmp(a, "CUR", cond, (p,))["point"] for p in G3.POLICIES}
        if "H" in have:
            for a in have:
                if a != "H":
                    row["H_vs"][a] = cmp("H", a, cond, G3.POLICIES)
            base = [a for a in BASELINES if a in have]
            if base:
                best = min(base, key=lambda a: float(np.mean(vals(a, cond, G3.POLICIES))))
                row["best_baseline"] = {"arm": best, **cmp("H", best, cond, G3.POLICIES)}
        out[cond] = row
    return out


def describe(out_root: Path, prereg_path: Optional[Path] = None) -> Dict[str, Any]:
    if G3.TEST_PATH.search(str(out_root).replace("\\", "/")):
        raise RuntimeError("sealed split name in the output path")
    state_path = out_root / "queue_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    if not (state.get("ended") and state.get("required_complete") is not None):
        raise RuntimeError("the evaluation queue has not ended")
    if not (out_root / "analysis" / "g3_report.json").is_file():
        raise RuntimeError("run g3_decide.py judge first (analysis/g3_report.json is missing)")
    prereg = G3.s3tune().load_prereg(prereg_path)
    plans = ((prereg.get("phase2_freeze") or {}).get("plans") or {}).get("eval") or {}
    arm_of = plans.get("condition_arm") or {}
    records, problems = G3.read_records(out_root, prereg)
    data: Dict[str, Dict[str, Dict[str, List[Dict[str, Any]]]]] = defaultdict(lambda: defaultdict(dict))
    skipped: List[str] = [str(p.get("msg")) for p in problems]
    for rec in records:
        unit = rec["unit"]
        arm, cond = (arm_of.get(unit["condition"]) or [None, None])
        if arm is None:
            skipped.append(f"{rec['shard']}/{rec['unit_id']}: condition outside the plan")
            continue
        rows = [_row(r) for r in rec["rows"] if isinstance(r, dict) and not any(
            G3.TEST_PATH.search(str(r.get(k, ""))) for k in ("split", "role"))]
        data[arm][cond].setdefault(unit["model"], []).extend(rows)
    out: Dict[str, Any] = {"scope": "개발 세트(val_v2) 기술 통계, 판정과 별개", "arms": {}, "skipped": skipped}
    for arm in sorted(data):
        out["arms"][arm] = {cond: summarize(pols) for cond, pols in sorted(data[arm].items())}
    lookup: Dict[tuple, float] = {}
    for arm, by_cond in data.items():
        for cond, by_pol in by_cond.items():
            for pol, rows in by_pol.items():
                for r in rows:
                    lookup[(arm, cond, pol, r["map_id"], r["seed"])] = r["d95"]
    seeds = [int(s) for s in prereg["evaluation"]["seeds"]]
    conds = list(prereg["evaluation"]["conditions"])
    out["pairwise"] = pairwise_ratios(lookup, plans.get("map_families") or {}, seeds,
                                      G3.P1_ARMS + G3.P2_ARMS + G3.P3_ARMS, conds)
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S3 descriptive statistics (prereg section 8.3)")
    ap.add_argument("--out-root", default=None, help="evaluation queue output (default MA_SLAM_GEN3_OUT)")
    ap.add_argument("--prereg", default=None)
    ap.add_argument("--out", default=None, help="default <out-root>/analysis/s3_describe.json")
    a = ap.parse_args(argv)
    root = a.out_root or os.environ.get("MA_SLAM_GEN3_OUT", "")
    if not root:
        print("refused: give --out-root or MA_SLAM_GEN3_OUT", file=sys.stderr)
        return 3
    out_root = Path(root).expanduser()
    try:
        res = describe(out_root, Path(a.prereg) if a.prereg else None)
    except RuntimeError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3
    out = Path(a.out) if a.out else out_root / "analysis" / "s3_describe.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"arms {len(res['arms'])}, skipped {len(res['skipped'])}; report: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
