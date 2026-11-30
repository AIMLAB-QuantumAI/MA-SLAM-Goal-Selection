"""D5 보충: 학습 정책의 느린 에피소드가 무엇이 다른지 저장 행에서 읽는다(읽기 전용, 탐색적).

입력: ``benchmark_d5_seed_variation.py``와 같은 평가 폴더(시드 13, 29 마지막 체크포인트, R1 기준선). 에피소드마다 D95, 결정당 충돌 수,
90% 이후 꼬리 길이(커버리지가 0.90을 넘은 뒤 D95까지 또는 지평까지 걸린 결정 수), 움직이지 않은 로봇 수(이동 횟수 0), 평균 성분 수를 모은다.
느린 에피소드(D95가 R1의 2배 초과 또는 검열)와 나머지를 견줘 어떤 특징이 다른지 본다. 선택에 쓴 지도 3장은 분석에서 뺀다.

출력: ``outputs/gen3/diagnostics_20261124/d5_failure_profile.md``. 사용: python scripts/gen3/benchmark_d5_failure_profile.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUTR = ROOT / "outputs" / "gen3"
FOLDERS = (("s13", OUTR / "diag_d5_eval_s13_20261124"), ("s29", OUTR / "diag_d5_eval_s29_20261124"))
EXCLUDE = ("b210000", "b210001", "b210002")


def tail_len(trace, d95):
    """커버리지가 0.90에 처음 닿은 결정 이후 D95(없으면 지평)까지 걸린 결정 수."""
    t90 = next((i for i, c in enumerate(trace) if c >= 0.90), None)
    return None if t90 is None else (d95 if d95 < len(trace) else len(trace)) - t90


def load(folder: Path):
    out = {}
    for f in sorted((folder / "results" / "units").glob("*.jsonl")):
        meta = json.loads(f.with_suffix(".meta.json").read_text(encoding="utf-8"))
        model = meta["unit"]["model"]
        kind = "R1" if model == "R1" else ("last" if model.endswith(":last") else None)
        if kind is None:
            continue
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if any(r["map_id"].endswith(x) for x in EXCLUDE):
                continue
            g = r["gen2"]
            moves = g["travel"]["moves"]
            out.setdefault(kind, {})[r["map_id"]] = dict(
                family=r["map_family"], d95=r["d95"], censored=r["censored"], cpd=r["collisions_per_decision"],
                tail=tail_len(r["coverage_trace"], r["d95"]), t50=r["t50"], idle=int(sum(1 for m in moves if m == 0)),
                low=int(sum(1 for m in moves if m < 0.25 * np.mean(moves))), ncomp=g["mean_components"],
                invalid=r["invalid_goals"], final=r["coverage"])
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    lines = ["# D5 보충: 느린 에피소드의 특징 (nominal, 지도 27장, 평가 시드 1, 탐색적)", "",
             "느린 에피소드 = D95가 같은 지도의 R1의 2배를 넘거나 검열된 에피소드.", "",
             "| 시드 | 구분 | 에피소드 수 | D95 평균 | 결정당 충돌 평균 | 90% 이후 꼬리(결정) | 거의 안 움직인 로봇 수 | 성분 수 | 지도 가족 |", "|---|---|---|---|---|---|---|---|---|"]
    detail = []
    for name, folder in FOLDERS:
        d = load(folder)
        if "R1" not in d or "last" not in d:
            continue
        slow = [m for m, v in d["last"].items() if v["censored"] or v["d95"] > 2 * d["R1"][m]["d95"]]
        rest = [m for m in d["last"] if m not in slow]
        for label, maps, src in (("R1(같은 지도)", slow, "R1"), (f"학습 정책 느린", slow, "last"), ("학습 정책 나머지", rest, "last"), ("R1(나머지 지도)", rest, "R1")):
            if not maps:
                continue
            v = [d[src][m] for m in maps]
            fam = {f: sum(x["family"] == f for x in v) for f in ("factory", "logistics", "office")}
            tails = [x["tail"] for x in v if x["tail"] is not None]
            lines.append(f"| {name} | {label} | {len(v)} | {np.mean([x['d95'] for x in v]):.1f} | {np.mean([x['cpd'] for x in v]):.2f} | "
                         f"{np.mean(tails) if tails else float('nan'):.1f} | {np.mean([x['low'] for x in v]):.2f} | {np.mean([x['ncomp'] for x in v]):.2f} | "
                         f"{fam['factory']}/{fam['logistics']}/{fam['office']} |")
        for m in sorted(slow):
            x = d["last"][m]
            detail.append(f"| {name} | {m.split('__')[-1]} | {x['family']} | {x['d95']}{'(검열)' if x['censored'] else ''} | {d['R1'][m]['d95']} | {x['cpd']:.1f} | {x['final']:.3f} | {x['tail']} | {x['low']} |")
    lines += ["", "## 느린 에피소드 목록", "", "| 시드 | 지도 | 가족 | D95 | R1의 D95 | 결정당 충돌 | 끝 커버리지 | 90% 이후 꼬리 | 거의 안 움직인 로봇 |", "|---|---|---|---|---|---|---|---|---|"] + detail
    md = "\n".join(lines) + "\n"
    dest = OUTR / "diagnostics_20261124"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "d5_failure_profile.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
