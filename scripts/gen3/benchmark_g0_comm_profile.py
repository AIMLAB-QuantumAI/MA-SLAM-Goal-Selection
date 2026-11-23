"""G0 예비 평가 행의 통신 프로필 집계(읽기 전용).

저장된 G0 결과 행(``outputs/gen3/real_scale_20261119/benchmark_g0/results/units/*.jsonl``)을 읽어, 조건과 기준선마다
D95, 응용 바이트(생성, 전달, 폐기, 비행 중), 겹침 비율, 성분 수, 충돌을 평균으로 보여 준다. 프로젝트 파일은 쓰지 않는다.
모든 값은 지도 10장, 시드 1개의 탐색적 예비 결과이며 확증이 아니다.

사용: python scripts/gen3/benchmark_g0_comm_profile.py [units 폴더]
기본 폴더는 이 파일 위치 기준 ``outputs/gen3/real_scale_20261119/benchmark_g0/results/units``다.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_UNITS = ROOT / "outputs" / "gen3" / "real_scale_20261119" / "benchmark_g0" / "results" / "units"
CONDITIONS = ("nominal", "cluttered", "legacy_rate100")
MODELS = ("R1", "R1+AB", "R0", "R0b", "R0b-norm", "R2", "R3")


def load(units: Path):
    rows = defaultdict(list)
    for f in sorted(units.glob("*.jsonl")):
        meta = json.loads(f.with_suffix(".meta.json").read_text(encoding="utf-8"))
        cond, model = meta["unit"]["condition"], meta["unit"]["model"]
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            t = r["gen2"]["transport"]
            rows[(cond, model)].append(dict(
                map_id=r["map_id"], d95=r["d95"], t50=r["t50"], t90=r["t90"],
                gen=t.get("app_bytes_generated", np.nan), dlv=t.get("app_bytes_delivered", np.nan),
                drp=t.get("app_bytes_dropped", np.nan), inf=t.get("app_bytes_in_flight", np.nan),
                overlap=r["gen2"].get("overlap_ratio", np.nan), ncomp=r["gen2"].get("mean_components", np.nan),
                coll=r["collisions_per_decision"]))
    return rows


def main(argv) -> int:
    units = Path(argv[1]) if len(argv) > 1 else DEFAULT_UNITS
    rows = load(units)
    if not rows:
        print(f"no rows under {units}")
        return 1
    print(f"{'condition':15s} {'model':9s} {'n':>2s} {'D95':>6s} {'t50':>5s} {'t90':>6s} {'gen MB':>7s} {'dlv %':>6s} "
          f"{'drp %':>6s} {'inf %':>6s} {'ncomp':>5s} {'ovl':>5s} {'coll/d':>6s}")
    for cond in CONDITIONS:
        for model in MODELS:
            L = rows.get((cond, model))
            if not L:
                continue
            m = lambda k: float(np.nanmean([x[k] for x in L]))
            gen = m("gen")
            print(f"{cond:15s} {model:9s} {len(L):2d} {m('d95'):6.1f} {m('t50'):5.1f} {m('t90'):6.1f} {gen / 1e6:7.2f} "
                  f"{100 * m('dlv') / gen:6.1f} {100 * m('drp') / gen:6.1f} {100 * m('inf') / gen:6.1f} "
                  f"{m('ncomp'):5.2f} {m('overlap'):5.2f} {m('coll'):6.2f}")
        print()
    print("D95 ratio (condition / nominal), per model:")
    for model in MODELS:
        nom = np.mean([x["d95"] for x in rows[("nominal", model)]])
        out = [f"{c}={np.mean([x['d95'] for x in rows[(c, model)]]) / nom:.2f}" for c in CONDITIONS[1:]]
        print(f"  {model:9s} " + "  ".join(out))
    print("\nR1 per map D95, nominal -> legacy_rate100 (ratio):")
    nom = {x["map_id"]: x["d95"] for x in rows[("nominal", "R1")]}
    rat = {x["map_id"]: x["d95"] for x in rows[("legacy_rate100", "R1")]}
    print("  " + ", ".join(f"{nom[k]}->{rat[k]} ({rat[k] / nom[k]:.2f})" for k in sorted(nom)))
    x = [r["dlv"] / r["gen"] for k, L in rows.items() if k[0] == "legacy_rate100" for r in L]
    y = [r["d95"] for k, L in rows.items() if k[0] == "legacy_rate100" for r in L]
    print(f"\nlegacy_rate100: delivered fraction vs D95, n={len(x)}, pooled Pearson r = {np.corrcoef(x, y)[0, 1]:.2f} (descriptive)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
