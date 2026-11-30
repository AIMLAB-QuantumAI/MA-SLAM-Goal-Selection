"""D1, D2 분석: 저장된 평가 행에서 조건별 D95, 전달 비율, 지연과 조건 쌍 비교(지도 단위 층화 부트스트랩, 읽기 전용).

입력: ``outputs/gen3/diag_d1d2_20261124/results/units/*.jsonl``(R1, R1+AB, R2 x 조건 5개 x val_v2 30장 x 시드 1, 탐색적).
출력: 표준 출력과 ``outputs/gen3/diagnostics_20261124/d1d2_analysis.{json,md}``.

비교(분자 조건 / 분모 조건, D95 평균의 비): D1 속도 분리는 legacy_rate100 / legacy_ideal(같은 범위·손실·확인 응답 규칙, 속도만 다름),
legacy_ideal / nominal, legacy_rate100 / nominal. D2 인코딩은 nominal_compact / nominal, legacy_rate100_compact / legacy_rate100,
legacy_rate100_compact / legacy_ideal(compact 뒤에 남는 격차). 구간은 같은 가족 안에서 지도를 복원 추출하는 층화 부트스트랩
(모델 3종은 같은 지도에서 함께 뽑는다)이며 시드는 고정이다. 탐색적 분석이고 확증이 아니다.

사용: python scripts/gen3/benchmark_d1d2_analysis.py [결과 폴더 이름(outputs/gen3 아래), 기본 diag_d1d2_20261124]
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "gen3" / "diagnostics_20261124"
CONDS = ("nominal", "nominal_compact", "legacy_ideal", "legacy_rate100", "legacy_rate100_compact",
         "legacy_rate100_frag", "legacy_rate100_hop", "legacy_rate100_unrel",
         "legacy_rate100_frag_compact", "legacy_rate100_hop_compact", "legacy_rate100_unrel_compact")
MODELS = ("R1", "R1+AB", "R2")
PAIRS = (("legacy_rate100", "legacy_ideal", "D1 속도만(같은 범위, 손실, 확인 응답)"),
         ("legacy_ideal", "nominal", "D1 이상 링크 대 보통 Wi-Fi"),
         ("legacy_rate100", "nominal", "D1 열화 전체(속도 외 요인 포함)"),
         ("nominal_compact", "nominal", "D2 보통 조건에서 compact"),
         ("legacy_rate100_compact", "legacy_rate100", "D2 속도 1/100에서 compact"),
         ("legacy_rate100_compact", "legacy_ideal", "D2 compact 뒤에 남는 격차"),
         ("legacy_rate100_frag", "legacy_rate100", "D6 json: 조각 선택 재전송 대 종단 확인 응답"),
         ("legacy_rate100_hop", "legacy_rate100", "D6 json: 종단 확인 응답 없음(홉 재시도만) 대 종단 확인 응답"),
         ("legacy_rate100_unrel", "legacy_rate100", "D6 json: 재전송 없음 대 종단 확인 응답"),
         ("legacy_rate100_frag_compact", "legacy_rate100_compact", "D6 compact: 조각 선택 재전송 대 종단 확인 응답"),
         ("legacy_rate100_hop_compact", "legacy_rate100_compact", "D6 compact: 종단 확인 응답 없음 대 종단 확인 응답"),
         ("legacy_rate100_unrel_compact", "legacy_rate100_compact", "D6 compact: 재전송 없음 대 종단 확인 응답"),
         ("legacy_rate100_hop_compact", "legacy_ideal", "D6 compact, 종단 확인 응답 없음 뒤에 남는 격차"),
         ("legacy_rate100_unrel_compact", "legacy_ideal", "D6 compact, 재전송 없음 뒤에 남는 격차"))
N_BOOT, SEED = 5000, 20261124


def load(folder: Path):
    data = defaultdict(dict)                       # (cond, model) -> map_id -> row
    for f in sorted((folder / "results" / "units").glob("*.jsonl")):
        meta = json.loads(f.with_suffix(".meta.json").read_text(encoding="utf-8"))
        cond, model = meta["unit"]["condition"], meta["unit"]["model"]
        for line in f.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            t = r["gen2"]["transport"]
            data[(cond, model)][r["map_id"]] = dict(
                family=r["map_family"], d95=float(r["d95"]), censored=bool(r["censored"]), overlap=r["gen2"]["overlap_ratio"],
                gen=t["app_bytes_generated"], dlv=t["app_bytes_delivered"], drp=t["app_bytes_dropped"],
                lat=t.get("latency_mean_s"), ncomp=r["gen2"]["mean_components"], reasons=dict(t.get("drop_reasons") or {}),
                retry=t.get("retry_count") or 0)
    return data


def ratio_ci(data, num, den, models, rng):
    maps = sorted(set.intersection(*[set(data[(c, m)]) for c in (num, den) for m in models]))
    fam = {mp: data[(num, models[0])][mp]["family"] for mp in maps}
    by_fam = defaultdict(list)
    for mp in maps:
        by_fam[fam[mp]].append(mp)
    a = {mp: np.mean([data[(num, m)][mp]["d95"] for m in models]) for mp in maps}
    b = {mp: np.mean([data[(den, m)][mp]["d95"] for m in models]) for mp in maps}
    point = np.mean([a[m] for m in maps]) / np.mean([b[m] for m in maps])
    boots = []
    for _ in range(N_BOOT):
        pick = [mp for fm, lst in by_fam.items() for mp in rng.choice(lst, size=len(lst), replace=True)]
        boots.append(np.mean([a[m] for m in pick]) / np.mean([b[m] for m in pick]))
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return len(maps), float(point), float(lo), float(hi)


def main(argv) -> int:
    folder = ROOT / "outputs" / "gen3" / (argv[1] if len(argv) > 1 else "diag_d1d2_20261124")
    data = load(folder)
    missing = [(c, m) for c in CONDS for m in MODELS if (c, m) not in data]
    lines = [f"# D1, D2 분석 (탐색적, 시드 1, 지도 30장, 행 폴더 {folder.name})", ""]
    if missing:
        lines.append(f"주의: 아직 없는 단위 {missing}. 있는 단위만 보인다.\n")
    lines += ["## 조건별 요약 (모델 3종 평균)", "",
              "| 조건 | n | D95 평균 | 검열 | 전달 % | 폐기 % | 생성 MB | 평균 지연 s | 겹침 | 성분 수 | 종단 재전송(에피소드당) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    summary = {}
    for c in CONDS:
        rows = [r for m in MODELS for r in data.get((c, m), {}).values()]
        if not rows:
            continue
        g = lambda k: float(np.nanmean([r[k] for r in rows if r[k] is not None]))
        gen = g("gen")
        summary[c] = dict(n=len(rows), d95=g("d95"), censored=int(sum(r["censored"] for r in rows)), delivered=100 * g("dlv") / gen,
                          dropped=100 * g("drp") / gen, gen_mb=gen / 1e6, latency=g("lat"), overlap=g("overlap"), ncomp=g("ncomp"), retry=g("retry"))
        s = summary[c]
        lines.append(f"| {c} | {s['n']} | {s['d95']:.1f} | {s['censored']} | {s['delivered']:.1f} | {s['dropped']:.1f} | {s['gen_mb']:.2f} | "
                     f"{s['latency']:.2f} | {s['overlap']:.2f} | {s['ncomp']:.2f} | {s['retry']:.0f} |")
    kinds = ("link_down", "no_route", "retry_exhausted", "overflow", "loss")
    lines += ["", "## 폐기 사유 (에피소드 평균 건수, 모델 3종 평균)", "", "| 조건 | " + " | ".join(kinds) + " |", "|---|" + "---|" * len(kinds)]
    for c in CONDS:
        rows = [r for m in MODELS for r in data.get((c, m), {}).values()]
        if rows:
            lines.append(f"| {c} | " + " | ".join(f"{np.mean([r['reasons'].get(k, 0) for r in rows]):.0f}" for k in kinds) + " |")
            summary[c]["drop_reasons_mean"] = {k: float(np.mean([r["reasons"].get(k, 0) for r in rows])) for k in kinds}
    lines += ["", "## 조건 쌍 비교 (분자 / 분모, D95 평균의 비, 가족 층화 부트스트랩 95% 구간)", "",
              "| 비교 | 모델 | 지도 수 | 비 | 95% 구간 | 구간이 1 밖 |", "|---|---|---|---|---|---|"]
    out_pairs = []
    rng = np.random.default_rng(SEED)
    for num, den, label in PAIRS:
        for models in [list(MODELS)] + [[m] for m in MODELS]:
            if any((c, m) not in data for c in (num, den) for m in models):
                continue
            n, p, lo, hi = ratio_ci(data, num, den, models, rng)
            out_pairs.append(dict(label=label, num=num, den=den, models=models, n_maps=n, ratio=p, lo=lo, hi=hi))
            lines.append(f"| {label} ({num} / {den}) | {'+'.join(models)} | {n} | {p:.3f} | [{lo:.3f}, {hi:.3f}] | {'예' if lo > 1 or hi < 1 else '아니오'} |")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "d1d2_analysis.json").write_text(json.dumps({"summary": summary, "pairs": out_pairs, "n_boot": N_BOOT, "seed": SEED}, ensure_ascii=False, indent=1), encoding="utf-8")
    md = "\n".join(lines) + "\n"
    (OUT / "d1d2_analysis.md").write_text(md, encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
