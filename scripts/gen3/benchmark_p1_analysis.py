"""P1 분석: 저장된 평가 행에서 팔(arm)별 D95, 전달, 지식 지표와 기준 팔 대비 D95 비(가족 층화 부트스트랩)를 만들고, 논문 결과 장부용
``results_summary.json``과 마크다운 표를 쓴다(읽기 전용: 결과 행은 고치지 않는다).

사용: python scripts/gen3/benchmark_p1_analysis.py --spec <분석설정.json>

분석 설정 JSON:
  dirs          단위 폴더 목록(``<out>/results/units``의 ``<out>``들. 같은 단위가 여럿이면 앞의 것이 이긴다)
  models        {정책 키: 모델 이름}, 예 {"r1": "R1", "r1ab": "R1+AB"}
  ref_arm       기준 팔 이름(비의 분모), 예 "bcompact"
  main          {팔 이름: 조건 이름}  (주 조건 rate1e4)
  aux           {프로필 이름: {팔 이름: 조건 이름}}  (보조 프로필)
  out           출력 폴더(``results_summary.json``, ``results_tables.md``)
  seeds         선택: 이 에피소드 시드의 행만 쓴다(없으면 전부)
  n_boot, seed  선택(기본 5000, 20261201)

규칙: 지도마다 시드 평균을 먼저 내고, D95는 행의 ``d95``를 그대로 평균한다(검열은 지평으로 계산되어 있다). 비는 모델별로 따로, ``pooled``는
두 모델의 지도별 평균으로 만든다. 구간은 같은 가족 안에서 지도를 복원 추출한다(두 팔이 같은 지도를 쓴다). 탐색적 분석이며 확증이 아니다.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import numpy as np


def load_units(dirs: List[Path], seeds=None) -> Dict[tuple, Dict[str, List[dict]]]:
    """(조건, 모델) -> 지도 -> 행 목록(시드별)."""
    data: Dict[tuple, Dict[str, List[dict]]] = {}
    seen = set()
    for d in dirs:
        units = Path(d) / "results" / "units"
        for f in sorted(units.glob("*.jsonl")):
            meta_path = f.with_suffix(".meta.json")
            if not meta_path.is_file():
                continue
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            key = (meta["unit"]["condition"], meta["unit"]["model"])
            if f.stem in seen:
                continue
            seen.add(f.stem)
            maps = data.setdefault(key, {})
            for line in f.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                if seeds is not None and int(r.get("seed", 0)) not in seeds:
                    continue
                g = r.get("gen2", {})
                t = g.get("transport", {}) or {}
                sh = g.get("share", {}) or {}
                maps.setdefault(r["map_id"], []).append(dict(
                    family=r["map_family"], d95=float(r["d95"]), censored=bool(r["censored"]),
                    gen=t.get("app_bytes_generated"), dlv=t.get("app_bytes_delivered"), drp=t.get("app_bytes_dropped"),
                    lat=t.get("latency_mean_s"), retry=t.get("retry_count"), reasons=dict(t.get("drop_reasons") or {}),
                    dup=sh.get("duplicate_fraction"), kmin=sh.get("min_robot_knowledge"), kmean=sh.get("mean_robot_knowledge"),
                    pairmax=sh.get("max_pair_bytes_sent"), rewinds=sh.get("rewinds"), msgs=sh.get("messages"),
                    overlap=g.get("overlap_ratio"), ncomp=g.get("mean_components")))
    return data


def per_map(rows_by_map: Dict[str, List[dict]], key: str) -> Dict[str, float]:
    out = {}
    for m, rows in rows_by_map.items():
        vals = [r[key] for r in rows if r.get(key) is not None]
        if vals:
            out[m] = float(np.mean(vals))
    return out


def ratio_ci(num: Dict[str, float], den: Dict[str, float], fam: Dict[str, str], rng, n_boot: int, horizon: float = 1200.0,
             cens_maps=frozenset()):
    maps = sorted(set(num) & set(den))
    by_fam = defaultdict(list)
    for m in maps:
        by_fam[fam[m]].append(m)
    point = float(np.mean([num[m] for m in maps]) / np.mean([den[m] for m in maps]))
    boots = []
    for _ in range(n_boot):
        pick = [m for lst in by_fam.values() for m in rng.choice(lst, size=len(lst), replace=True)]
        boots.append(np.mean([num[m] for m in pick]) / np.mean([den[m] for m in pick]))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    diffs = [num[m] - den[m] for m in maps]
    per_map_ratio = [num[m] / den[m] for m in maps if den[m] > 0]
    # [감사 A2 E] 검열 한 건이 평균 비를 크게 흔들 수 있으므로 지도별 비의 중앙값과 검열 제외 감도(분자나 분모가 지평인 지도 제외)를 함께 쓴다.
    keep = [m for m in maps if num[m] < horizon and den[m] < horizon and m not in cens_maps]
    sens = float(np.mean([num[m] for m in keep]) / np.mean([den[m] for m in keep])) if keep else None
    return dict(n_maps=len(maps), ratio=point, ci_lo=float(lo), ci_hi=float(hi),
                median_map_ratio=float(np.median(per_map_ratio)) if per_map_ratio else None,
                ratio_excl_censored=sens, n_excl_censored=len(maps) - len(keep),
                faster=int(sum(d < 0 for d in diffs)), slower=int(sum(d > 0 for d in diffs)), tied=int(sum(d == 0 for d in diffs)))


def arm_stats(data, cond: str, models: List[str]) -> Dict[str, Any] | None:
    """모델 목록(풀링이면 둘 이상)의 팔 요약. 없는 단위가 있으면 None."""
    if any((cond, m) not in data for m in models):
        return None
    rows = [r for m in models for rs in data[(cond, m)].values() for r in rs]

    def mean(k):
        v = [r[k] for r in rows if r.get(k) is not None]
        return float(np.mean(v)) if v else None

    gen, dlv, drp = mean("gen"), mean("dlv"), mean("drp")
    # [감사 A1 E] D95 평균은 비의 분자와 같은 가중치(지도별 시드 평균, 풀링이면 모델 평균)로 만든다. 지도 수를 함께 기록한다.
    pm = [per_map(data[(cond, n)], "d95") for n in models]
    common = sorted(set.intersection(*[set(d) for d in pm])) if pm else []
    d95_w = float(np.mean([np.mean([d[m] for d in pm]) for m in common])) if common else None
    out = dict(n=len(rows), n_maps=len(common), d95_mean=d95_w, d95_row_mean=mean("d95"),
               censored=int(sum(r["censored"] for r in rows)),
               deliv=(100.0 * dlv / gen) if gen and dlv is not None else None,
               dropped=(100.0 * drp / gen) if gen and drp is not None else None,
               mb=(gen / 1e6) if gen is not None else None, delay_s=mean("lat"), retx=mean("retry"),
               dup_frac=mean("dup"), min_know=mean("kmin"), mean_know=mean("kmean"), pair_max_bytes=mean("pairmax"),
               rewinds=mean("rewinds"), messages=mean("msgs"), overlap=mean("overlap"), ncomp=mean("ncomp"))
    kinds = sorted({k for r in rows for k in r["reasons"]})
    # [감사 A1 E] 사유 키가 없는 행은 0건으로 센다(에피소드당 평균).
    out["drop_reasons_mean"] = {k: float(np.mean([r["reasons"].get(k, 0) for r in rows])) for k in kinds}
    return out


def section(data, arms: Dict[str, str], models: Dict[str, str], ref_arm: str, rng, n_boot: int) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    fam: Dict[str, str] = {}
    for (c, m), maps in data.items():
        for mp, rows in maps.items():
            fam.setdefault(mp, rows[0]["family"])
    policies = dict(models)
    for arm, cond in arms.items():
        out[arm] = {}
        for pk, mname in list(policies.items()) + [("pooled", None)]:
            names = [mname] if mname else list(policies.values())
            st = arm_stats(data, cond, names)
            if st is None:
                continue
            ref_cond = arms.get(ref_arm)
            if ref_cond and all((ref_cond, n) in data for n in names):
                num = {}
                den = {}
                cens = set()
                for n in names:
                    for mp, v in per_map(data[(cond, n)], "d95").items():
                        num.setdefault(mp, []).append(v)
                        if v >= 1200:
                            cens.add(mp)
                    for mp, v in per_map(data[(ref_cond, n)], "d95").items():
                        den.setdefault(mp, []).append(v)
                        if v >= 1200:
                            cens.add(mp)
                num = {k: float(np.mean(v)) for k, v in num.items() if len(v) == len(names)}
                den = {k: float(np.mean(v)) for k, v in den.items() if len(v) == len(names)}
                if set(num) & set(den) and all(den[m] > 0 for m in set(num) & set(den)):
                    st.update(ratio_ci(num, den, fam, rng, n_boot, cens_maps=cens))
                    if set(num) != set(den):
                        st["pair_note"] = f"지도 집합이 다르다(분자 {len(num)}, 분모 {len(den)}); 공통 {st['n_maps']}만 쓴다"
                else:
                    st["pair_note"] = "공통 지도가 없어 비를 계산하지 않았다"
            out[arm][pk] = st
    return out


def md_table(title: str, sec: Dict[str, Any], policies: List[str]) -> List[str]:
    lines = [f"### {title}", "",
             "| 팔 | 정책 | 행 수 | 지도 수 | D95 평균 | 비(기준 대비) | 95% 구간 | 더 빠름/느림 | 검열 | 전달 % | MB | 지연 s | 재전송 | 중복 | 가장 모르는 지식 | 쌍 최대 B | 되감기 |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]

    def f(v, nd=2):
        return "-" if v is None else f"{v:.{nd}f}"
    for arm, per in sec.items():
        for pk in policies + ["pooled"]:
            s = per.get(pk)
            if not s:
                continue
            ci = f"[{s['ci_lo']:.3f}, {s['ci_hi']:.3f}]" if "ci_lo" in s else "-"
            wl = f"{s['faster']}/{s['slower']}" if "faster" in s else "-"
            lines.append(f"| {arm} | {pk} | {s['n']} | {s['n_maps']} | {f(s['d95_mean'], 1)} | {f(s.get('ratio'), 3)} | {ci} | {wl} | {s['censored']} | "
                         f"{f(s['deliv'], 1)} | {f(s['mb'], 2)} | {f(s['delay_s'], 1)} | {f(s['retx'], 0)} | {f(s['dup_frac'])} | "
                         f"{f(s['min_know'], 3)} | {f(s['pair_max_bytes'], 0)} | {f(s['rewinds'], 0)} |")
    lines.append("")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    a = ap.parse_args(argv)
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    data = load_units([Path(d) for d in spec["dirs"]], spec.get("seeds"))
    rng = np.random.default_rng(int(spec.get("seed", 20261201)))
    n_boot = int(spec.get("n_boot", 5000))
    models = spec["models"]
    ref = spec.get("ref_arm", "bcompact")
    summary: Dict[str, Any] = {"main": section(data, spec["main"], models, ref, rng, n_boot), "aux": {},
                               "meta": {"n_boot": n_boot, "seed": int(spec.get("seed", 20261201)), "models": models,
                                        "ref_arm": ref, "main_conditions": spec["main"], "aux_conditions": spec.get("aux", {})}}
    for prof, arms in (spec.get("aux") or {}).items():
        summary["aux"][prof] = section(data, arms, models, ref if ref in arms else next(iter(arms)), rng, n_boot)
    out = Path(spec["out"])
    out.mkdir(parents=True, exist_ok=True)
    (out / "results_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    pols = list(models)
    lines = ["# P1 평가 결과 표 (탐색적, 개발 세트 val_v2, 시드 평가 단위 기록)", ""]
    lines += md_table("주 조건", summary["main"], pols)
    for prof, sec in summary["aux"].items():
        lines += md_table(f"보조 프로필 {prof}", sec, pols)
    (out / "results_tables.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
