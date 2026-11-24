"""D5 보충: 학습 시드별 평가 결과를 지도 가족(factory, logistics, office)별로 나눠 본다(읽기 전용, 탐색적).

입력은 ``benchmark_d5_seed_variation.py``와 같은 평가 폴더(시드 13, 29, 파일럿 시드 7)다. 선택에 쓴 3장(b210000~b210002)은 뺀다.
출력: 시드 x 체크포인트 x 가족별 D95 평균, 검열 수, R1 대비 비. ``outputs/gen3/diagnostics_20261124/d5_by_family.md``.
사용: python scripts/gen3/benchmark_d5_by_family.py
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUTR = ROOT / "outputs" / "gen3"
SOURCES = (("s7(파일럿)", OUTR / "real_scale_20261119" / "benchmark_pilot_b0"), ("s13", OUTR / "diag_d5_eval_s13_20261124"),
           ("s29", OUTR / "diag_d5_eval_s29_20261124"))
EXCLUDE = ("b210000", "b210001", "b210002")
BASE = ("R0", "R0b", "R0b-norm", "R1", "R1+AB", "R2", "R3")


def load(folder: Path):
    rows = defaultdict(dict)
    for f in sorted((folder / "results" / "units").glob("*.jsonl")):
        meta = json.loads(f.with_suffix(".meta.json").read_text(encoding="utf-8"))
        if meta["unit"].get("condition") != "nominal":
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if not any(r["map_id"].endswith(x) for x in EXCLUDE):
                rows[meta["unit"]["model"]][r["map_id"]] = (r["map_family"], float(r["d95"]), bool(r["censored"]))
    return rows


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    lines = ["# D5 보충: 가족별 D95 (nominal, 지도 27장, 평가 시드 1, 탐색적)", "",
             "| 시드 | 모델 | 가족 | 지도 수 | D95 평균 | 검열 | R1 대비 비 |", "|---|---|---|---|---|---|---|"]
    for name, folder in SOURCES:
        rows = load(folder)
        if "R1" not in rows:
            continue
        r1 = rows["R1"]
        for model in sorted(rows, key=lambda m: (m not in BASE, m)):
            if model not in ("R1", "R1+AB") and model in BASE:
                continue
            kind = model if model in BASE else ("last" if model.endswith(":last") else "best(선택)")
            for fam in ("factory", "logistics", "office"):
                maps = [m for m, v in rows[model].items() if v[0] == fam]
                if not maps:
                    continue
                mean = np.mean([rows[model][m][1] for m in maps])
                ratio = mean / np.mean([r1[m][1] for m in maps])
                lines.append(f"| {name} | {kind} | {fam} | {len(maps)} | {mean:.1f} | {sum(rows[model][m][2] for m in maps)} | {ratio:.2f} |")
    md = "\n".join(lines) + "\n"
    dest = OUTR / "diagnostics_20261124"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "d5_by_family.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
