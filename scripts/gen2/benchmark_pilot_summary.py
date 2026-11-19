"""파일럿 평가 결과 요약(탐색용, 확증 아님).

노트북 13의 평가 결과 폴더(results/units/*.jsonl)를 읽어 방법별 D95 평균·중앙값·미완료 수와
기준 방법 대비 비율(지도 단위 짝 층화 부트스트랩 95% 구간)을 낸다. 학습에 쓴 선택 지도는
지도 번호로 미리 선언해 제외한다(선택 편향 방지). 아무것도 고르지 않고 모든 방법을 같은 표에 낸다.

사용:
  python scripts/gen2/benchmark_pilot_summary.py <평가 결과 폴더> [--baseline R1]
      [--exclude-map ID ...] [--out 요약.json] [--boot 5000] [--seed 20261119]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys

import numpy as np

DEFAULT_EXCLUDE = (
    "synthetic_factory__n016_b210000",
    "synthetic_factory__n016_b210001",
    "synthetic_factory__n016_b210002",
)


def load_units(root: str) -> dict:
    """방법 이름 -> {지도 번호 -> 결과 행}. 이름이 숫자로 시작하는 체크포인트 실행은 B0_best로 묶는다."""
    rows: dict = {}
    pattern = os.path.join(root, "results", "units", "*.jsonl")
    for path in sorted(glob.glob(pattern)):
        name = os.path.basename(path).split("__")[0]
        if name[:1].isdigit():
            name = "B0_best"
        per_map = {}
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                row = json.loads(line)
                per_map[row["map_id"]] = row
        rows[name] = per_map
    return rows


def summarize(rows: dict, baseline: str, exclude: set, n_boot: int, seed: int) -> dict:
    if baseline not in rows:
        raise SystemExit(f"기준 방법 {baseline}이(가) 결과에 없다: {sorted(rows)}")
    maps = sorted(set.intersection(*[set(d) for d in rows.values()]) - exclude)
    if not maps:
        raise SystemExit("제외 뒤 남은 공통 지도가 없다")
    horizon = int(next(iter(rows[baseline].values()))["horizon"])
    family = {m: rows[baseline][m]["map_family"] for m in maps}
    fams = sorted(set(family.values()))
    index = {k: np.array([i for i, m in enumerate(maps) if family[m] == k]) for k in fams}

    def d95(name: str) -> np.ndarray:
        return np.array([horizon if rows[name][m]["censored"] else rows[name][m]["d95"] for m in maps], float)

    rng = np.random.default_rng(seed)
    base = d95(baseline)
    out = {"baseline": baseline, "n_maps": len(maps), "horizon": horizon,
           "families": {k: int(len(v)) for k, v in index.items()},
           "excluded_maps": sorted(exclude), "bootstrap": {"n": n_boot, "seed": seed, "stratified_by": "map_family"},
           "methods": {}}
    for name in rows:
        x = d95(name)
        ratios = []
        for _ in range(n_boot):
            pick = np.concatenate([rng.choice(index[k], len(index[k])) for k in fams])
            ratios.append(x[pick].mean() / base[pick].mean())
        lo, hi = np.percentile(ratios, [2.5, 97.5])
        out["methods"][name] = {
            "d95_mean": float(x.mean()), "d95_median": float(np.median(x)),
            "censored": int(sum(bool(rows[name][m]["censored"]) for m in maps)),
            "ratio_vs_baseline": float(x.mean() / base.mean()), "ratio_ci95": [float(lo), float(hi)],
            "by_family_mean": {k: float(x[index[k]].mean()) for k in fams},
        }
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", help="노트북 13 평가 결과 폴더(results/units를 가진 곳)")
    ap.add_argument("--baseline", default="R1")
    ap.add_argument("--exclude-map", action="append", default=None, help="제외할 지도 번호(여러 번). 기본: 선택에 쓴 3장")
    ap.add_argument("--out", default=None)
    ap.add_argument("--boot", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=20261119)
    args = ap.parse_args(argv)
    exclude = set(args.exclude_map) if args.exclude_map is not None else set(DEFAULT_EXCLUDE)
    summary = summarize(load_units(args.root), args.baseline, exclude, args.boot, args.seed)
    print(f"기준 {summary['baseline']}, 지도 {summary['n_maps']}장 {summary['families']}, 제외 {len(summary['excluded_maps'])}장")
    print(f"{'방법':10s} {'평균':>7s} {'중앙값':>7s} {'미완료':>5s}  기준 대비 비율 [95% 구간]")
    for name, m in summary["methods"].items():
        lo, hi = m["ratio_ci95"]
        print(f"{name:10s} {m['d95_mean']:7.1f} {m['d95_median']:7.1f} {m['censored']:5d}  "
              f"{m['ratio_vs_baseline']:.3f} [{lo:.3f}, {hi:.3f}]")
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2)
        print("저장:", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
