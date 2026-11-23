"""D4: G0 예비 행에서 지도별 열화 비와 지도 특성의 관계(읽기 전용, 결과는 outputs/gen3/diagnostics_20261124/에 쓴다).

입력: ``outputs/gen3/real_scale_20261119/benchmark_g0/results/units/*.jsonl``(기준선 7종 x 조건 3개 x 지도 10장 x 시드 1)과
지도 스위트 카탈로그(``assets/map/scale_suite_v2_20261118/catalog.json``의 자유 칸 수, 방, 문, 장애물).
출력: 지도별 표(열화 비, 평균 성분 수, 겹침, 전달 비율)와 지도 특성과의 스피어만 순위 상관(탐색적, n=10, 모두 factory 가족).

사용: python scripts/gen3/benchmark_g0_degradation_by_map.py
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
UNITS = ROOT / "outputs" / "gen3" / "real_scale_20261119" / "benchmark_g0" / "results" / "units"
CATALOG = ROOT / "assets" / "map" / "scale_suite_v2_20261118" / "catalog.json"
OUT = ROOT / "outputs" / "gen3" / "diagnostics_20261124"
MODELS = ("R1", "R1+AB", "R0", "R0b", "R0b-norm", "R2", "R3")


def spearman(a, b) -> float:
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    return float(np.corrcoef(ra, rb)[0, 1])


def main() -> int:
    cat = {r["id"]: r for r in json.loads(CATALOG.read_text(encoding="utf-8"))["records"]}
    rows = defaultdict(dict)                      # (cond, map) -> model -> row
    for f in sorted(UNITS.glob("*.jsonl")):
        meta = json.loads(f.with_suffix(".meta.json").read_text(encoding="utf-8"))
        cond, model = meta["unit"]["condition"], meta["unit"]["model"]
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            t = r["gen2"]["transport"]
            rows[(cond, r["map_id"])][model] = dict(
                d95=r["d95"], ncomp=r["gen2"]["mean_components"], overlap=r["gen2"]["overlap_ratio"],
                dlv=t["app_bytes_delivered"] / t["app_bytes_generated"])
    maps = sorted({m for (_, m) in rows})
    table = []
    for m in maps:
        nom, rat = rows[("nominal", m)], rows[("legacy_rate100", m)]
        ratios = [rat[k]["d95"] / nom[k]["d95"] for k in MODELS]
        c = cat[m]
        table.append(dict(
            map_id=m, family=c["family"], free_cells=c["free_cells"], rooms=c["rooms"], doors=c["doors"], obstacles=c["obstacles"],
            d95_nominal=float(np.mean([nom[k]["d95"] for k in MODELS])), d95_rate100=float(np.mean([rat[k]["d95"] for k in MODELS])),
            ratio_mean=float(np.mean(ratios)), ratio_min=float(np.min(ratios)), ratio_max=float(np.max(ratios)),
            ncomp_nominal=float(np.mean([nom[k]["ncomp"] for k in MODELS])), ncomp_rate100=float(np.mean([rat[k]["ncomp"] for k in MODELS])),
            overlap_rate100=float(np.mean([rat[k]["overlap"] for k in MODELS])), delivered_rate100=float(np.mean([rat[k]["dlv"] for k in MODELS]))))
    table.sort(key=lambda r: -r["ratio_mean"])
    ratio = [r["ratio_mean"] for r in table]
    corr = {k: spearman([r[k] for r in table], ratio) for k in
            ("free_cells", "rooms", "doors", "obstacles", "d95_nominal", "ncomp_nominal", "ncomp_rate100", "overlap_rate100", "delivered_rate100")}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "d4_degradation_by_map.json").write_text(json.dumps({"table": table, "spearman_vs_ratio_mean": corr, "n_maps": len(table),
        "note": "G0 exploratory rows, 10 factory maps, 1 seed, 7 rule baselines averaged per map; pre-rename code"}, ensure_ascii=False, indent=1), encoding="utf-8")
    head = ("| 지도 | 자유 칸 | 방 | 문 | 장애물 | D95 nominal | D95 rate100 | 열화 비(7종 평균, 최소~최대) | 성분 수 nominal→rate100 | 겹침 rate100 | 전달 rate100 |\n"
            "|---|---|---|---|---|---|---|---|---|---|---|\n")
    body = "".join(f"| {r['map_id'].split('__')[-1]} | {r['free_cells']} | {r['rooms']} | {r['doors']} | {r['obstacles']} | {r['d95_nominal']:.1f} | "
                   f"{r['d95_rate100']:.1f} | {r['ratio_mean']:.2f} ({r['ratio_min']:.2f}~{r['ratio_max']:.2f}) | {r['ncomp_nominal']:.2f}→{r['ncomp_rate100']:.2f} | "
                   f"{r['overlap_rate100']:.2f} | {100 * r['delivered_rate100']:.1f}% |\n" for r in table)
    cr = "\n".join(f"- {k}: {v:+.2f}" for k, v in corr.items())
    md = f"# D4 지도별 열화 (G0 예비, factory 10장, 시드 1, 기준선 7종 평균)\n\n{head}{body}\n스피어만 순위 상관(열화 비 평균과, n=10, 탐색적):\n{cr}\n"
    (OUT / "d4_degradation_by_map.md").write_text(md, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md)
    print("wrote", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
