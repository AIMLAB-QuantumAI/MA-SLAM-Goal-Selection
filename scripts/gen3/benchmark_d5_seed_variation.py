"""D5 분석: 같은 설정(b0_nominal, 학습 20,096결정)의 학습 시드별 평가 결과 비교(읽기 전용, 탐색적).

입력(``outputs/gen3`` 아래): 시드 13, 29의 평가 폴더 ``diag_d5_eval_s13_20261124``, ``diag_d5_eval_s29_20261124``와 파일럿 시드 7의
``real_scale_20261119/benchmark_pilot_b0``(이름 변경 이전 코드로 학습·평가, 참고). 각 폴더의 규칙 기준선 R1, R1+AB 행과 학습 모델 두 체크포인트
(선택 체크포인트 ``best``, 마지막 ``last``)의 행을 읽는다. 분석 지도는 선택에 쓴 3장(b210000~b210002)을 뺀 27장이다.

출력: 시드 x 체크포인트별 D95 평균과 R1, R1+AB 대비 비(가족 층화 부트스트랩 95% 구간), 시드 사이 변동(비의 로그 표준편차).
사용: python scripts/gen3/benchmark_d5_seed_variation.py
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUTR = ROOT / "outputs" / "gen3"
SOURCES = (("s7(파일럿, 이름 변경 이전 코드)", OUTR / "real_scale_20261119" / "benchmark_pilot_b0"),
           ("s13", OUTR / "diag_d5_eval_s13_20261124"), ("s29", OUTR / "diag_d5_eval_s29_20261124"))
EXCLUDE = ("b210000", "b210001", "b210002")
N_BOOT, SEED = 5000, 20261124


def load(folder: Path):
    rows = defaultdict(dict)                                  # model label -> map_id -> row
    for f in sorted((folder / "results" / "units").glob("*.jsonl")):
        meta = json.loads(f.with_suffix(".meta.json").read_text(encoding="utf-8"))
        if meta["unit"].get("condition") != "nominal":
            continue
        model = meta["unit"]["model"]
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            if not any(r["map_id"].endswith(x) for x in EXCLUDE):
                rows[model][r["map_id"]] = (r["map_family"], float(r["d95"]), bool(r["censored"]))
    return rows


def ratio_ci(num, den, rng):
    maps = sorted(set(num) & set(den))
    fam = defaultdict(list)
    for m in maps:
        fam[num[m][0]].append(m)
    a = {m: num[m][1] for m in maps}
    b = {m: den[m][1] for m in maps}
    point = np.mean(list(a.values())) / np.mean(list(b.values()))
    boots = []
    for _ in range(N_BOOT):
        pick = [m for lst in fam.values() for m in rng.choice(lst, size=len(lst), replace=True)]
        boots.append(np.mean([a[m] for m in pick]) / np.mean([b[m] for m in pick]))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return len(maps), float(point), float(lo), float(hi)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    rng = np.random.default_rng(SEED)
    lines = ["# D5 학습 시드 변동 (탐색적, nominal, 지도 27장, 평가 시드 1, 분석 지도는 선택 지도 3장 제외)", "",
             "| 시드 | 체크포인트 | n | D95 평균 | 검열 | R1 대비 비 [95% 구간] | R1+AB 대비 비 [95% 구간] |", "|---|---|---|---|---|---|---|"]
    logs = defaultdict(list)
    out = []
    for name, folder in SOURCES:
        if not (folder / "results" / "units").is_dir():
            lines.append(f"| {name} | (평가 결과 없음) | | | | | |")
            continue
        rows = load(folder)
        base = {k: rows[k] for k in ("R1", "R1+AB") if k in rows}
        trained = {k: v for k, v in rows.items() if k not in ("R1", "R1+AB", "R0", "R0b", "R0b-norm", "R2", "R3")}
        for model, d in sorted(trained.items()):
            kind = "last" if model.endswith(":last") else "best(선택)"
            cells = []
            for ref in ("R1", "R1+AB"):
                if ref in base:
                    n, p, lo, hi = ratio_ci(d, base[ref], rng)
                    cells.append(f"{p:.3f} [{lo:.3f}, {hi:.3f}]")
                    logs[(kind, ref)].append(np.log(p))
                    out.append(dict(seed=name, checkpoint=kind, ref=ref, n=n, ratio=p, lo=lo, hi=hi))
                else:
                    cells.append("-")
            mean = np.mean([v[1] for v in d.values()])
            lines.append(f"| {name} | {kind} | {len(d)} | {mean:.1f} | {sum(v[2] for v in d.values())} | {cells[0]} | {cells[1]} |")
        for ref, d in sorted(base.items()):
            lines.append(f"| {name} | {ref}(기준선) | {len(d)} | {np.mean([v[1] for v in d.values()]):.1f} | {sum(v[2] for v in d.values())} | - | - |")
    lines += ["", "## 시드 사이 변동 (비의 로그 표준편차, 시드가 2개 이상일 때)", "", "| 체크포인트 | 기준 | 시드 수 | 비(시드별) | 로그 비 표준편차 |", "|---|---|---|---|---|"]
    for (kind, ref), v in sorted(logs.items()):
        if len(v) >= 2:
            lines.append(f"| {kind} | {ref} | {len(v)} | {', '.join(f'{np.exp(x):.3f}' for x in v)} | {np.std(v, ddof=1):.3f} |")
    lines += ["", "참고: 감사 X4b의 합성 추정은 학습 시드 5개, 지도 100개에서 시드효과 표준편차가 0.05면 10% 개선을 약 98%, 0.15면 약 44% 구별한다고 했다(정책을 실행하지 않은 계산, 실제 보장이 아님)."]
    md = "\n".join(lines) + "\n"
    dest = OUTR / "diagnostics_20261124"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "d5_seed_variation.md").write_text(md, encoding="utf-8")
    (dest / "d5_seed_variation.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
