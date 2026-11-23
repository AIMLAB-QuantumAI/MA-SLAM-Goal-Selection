"""이름 변경 이전 G0 행과 현재 코드의 D1/D2 평가 행이 같은 (지도, 모델, 조건)에서 같은 D95를 내는지 대조한다(읽기 전용).

G0(``benchmark_g0``)는 Generation 3.1 이름 변경 이전 코드로, D1/D2(``diag_d1d2_20261124``)는 현재 코드로 만들었다. 겹치는 것은
R1, R1+AB, R2 x nominal, legacy_rate100 x 지도 10장(b210000~b210009)이다. 같은 값이면 이름 변경이 평가 결과를 바꾸지 않았다는 뜻이다.

사용: python scripts/gen3/benchmark_g0_replication_check.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
G0 = ROOT / "outputs" / "gen3" / "real_scale_20261119" / "benchmark_g0" / "results" / "units"
NEW = ROOT / "outputs" / "gen3" / "diag_d1d2_20261124" / "results" / "units"
MODELS, CONDS = ("R1", "R1+AB", "R2"), ("nominal", "legacy_rate100")


def rows(folder: Path):
    out = {}
    for f in sorted(folder.glob("*.jsonl")):
        meta = json.loads(f.with_suffix(".meta.json").read_text(encoding="utf-8"))
        cond, model = meta["unit"]["condition"], meta["unit"]["model"]
        if cond in CONDS and model in MODELS:
            for line in f.read_text(encoding="utf-8").splitlines():
                r = json.loads(line)
                t = r["gen2"]["transport"]
                out[(cond, model, r["map_id"])] = (r["d95"], t["app_bytes_generated"], t["app_bytes_delivered"], r["gen2"]["clock_s"])
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    a, b = rows(G0), rows(NEW)
    keys = sorted(set(a) & set(b))
    same_d95 = sum(a[k][0] == b[k][0] for k in keys)
    same_all = sum(a[k] == b[k] for k in keys)
    print(f"겹치는 (조건, 모델, 지도) {len(keys)}개: D95 같음 {same_d95}, D95와 바이트와 시계까지 모두 같음 {same_all}")
    for k in keys:
        if a[k] != b[k]:
            print("  다름", k, "G0", a[k], "현재", b[k])
    return 0


if __name__ == "__main__":
    sys.exit(main())
