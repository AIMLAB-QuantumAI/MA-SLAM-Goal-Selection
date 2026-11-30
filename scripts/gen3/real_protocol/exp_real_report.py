"""결과 JSON들을 모아 조건별 비교표(마크다운)와 요약 JSON을 만든다.

입력: ``--results-dir``의 ``sim_*.json``(시뮬레이터 규약), ``quic_*.json``, ``tcp_*.json``, ``mqtt*_*.json``, ``dds_*.json``.
표의 각 칸은 (지도 x 시드) 실행 전체의 평균 +- 표준편차다(지도 사이 차이가 섞여 있다). 지도별 평균은 요약 JSON에 있다.
지연은 전달된 메시지만의 값이고(생존 편향), 전달 비율과 함께 읽는다. 처리량은 관찰 구간(T_obs) 전체로 나눈 응용 바이트율이다.
"""
from __future__ import annotations

import argparse
import glob
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

COLUMNS = (("delivery_ratio", "delivery", "{:.3f}"), ("latency_mean_s", "lat mean [s]", "{:.2f}"),
           ("latency_p95_s", "lat p95 [s]", "{:.2f}"), ("throughput_bps", "thr [bit/s]", "{:.0f}"),
           ("wire_to_app_ratio", "wire/app", "{:.2f}"))
ORDER = ("sim:", "quic", "tcp", "mqtt", "dds")


def load(results_dir, pattern_prefixes=("sim_", "quic_", "tcp_", "mqtt", "dds_")):
    rows = []
    for prefix in pattern_prefixes:
        for path in sorted(glob.glob(str(Path(results_dir) / f"{prefix}*.json"))):
            if "smoke" in path:
                continue
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            for r in data:
                r["_file"] = Path(path).name
            rows += data
    return rows


def stack_key(r):
    s = r["stack"]
    return s


def sort_key(stack):
    for i, p in enumerate(ORDER):
        if stack.startswith(p):
            return (i, stack)
    return (len(ORDER), stack)


def aggregate(rows, variant):
    groups = defaultdict(list)
    for r in rows:
        if r.get("src_filter") != variant:
            continue
        groups[(r["condition"], stack_key(r))].append(r)
    out = {}
    for key, rs in groups.items():
        entry = {"n_runs": len(rs), "maps": sorted({r["map_id"] for r in rs}), "seeds": sorted({r["seed"] for r in rs})}
        for col, _, _ in COLUMNS:
            vals = [r[col] for r in rs if r.get(col) is not None]
            entry[col] = {"mean": float(np.mean(vals)), "sd": float(np.std(vals)), "n": len(vals)} if vals else None
        by_map = defaultdict(list)
        for r in rs:
            by_map[r["map_id"]].append(r)
        entry["per_map"] = {m: {col: float(np.mean([x[col] for x in v if x.get(col) is not None] or [np.nan]))
                                for col, _, _ in COLUMNS} for m, v in by_map.items()}
        out[key] = entry
    return out


def markdown(agg, title):
    lines = [f"### {title}", ""]
    for cond in ("nominal", "rate1e4", "loss30"):
        keys = sorted([k for k in agg if k[0] == cond], key=lambda k: sort_key(k[1]))
        if not keys:
            continue
        lines += [f"**{cond}**", "", "| stack | runs | " + " | ".join(c[1] for c in COLUMNS) + " |",
                  "|---|---|" + "---|" * len(COLUMNS)]
        for k in keys:
            e = agg[k]
            cells = []
            for col, _, fmt in COLUMNS:
                v = e[col]
                cells.append("-" if v is None else f"{fmt.format(v['mean'])} +- {fmt.format(v['sd'])}")
            lines.append(f"| {k[1]} | {e['n_runs']} | " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results-dir", required=True)
    ap.add_argument("--out-md", required=True)
    ap.add_argument("--out-json", required=True)
    a = ap.parse_args(argv)
    rows = load(a.results_dir)
    md, summary = [], {}
    for variant, title in ((None, "All messages of the episode (load share 1)"),
                           (-1, "Busiest sender only (about 1/16 of the load)")):
        agg = aggregate(rows, variant)
        if agg:
            md.append(markdown(agg, title))
            summary["all" if variant is None else "busiest_sender"] = {f"{k[0]}|{k[1]}": v for k, v in agg.items()}
    Path(a.out_md).write_text("\n".join(md), encoding="utf-8")
    Path(a.out_json).write_text(json.dumps(summary, indent=1), encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
