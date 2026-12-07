"""S3 평가 행의 생성 응용 바이트를 블록 요약 몫과 지도 몫으로 나눈다(기술 통계, G3 판정과 무관).

Gen.3.8 사전등록(`docs/research/proposal/20261207_gen38_prereg.md`) 표 1-2의 근거다. 이미 보고된 S3 결과 행만 읽고
새 실행은 하지 않는다.

    python scripts/gen3/analysis/s3_bytes_decomp.py --root outputs/gen3/s3_eval_20261204 \
        --arms H,HB,CUR,TCP,RS --conds w5,w24,cl,r5,l30,sg,r4

지도 몫 = ``gen2.transport.app_bytes_generated`` - ``gen2.share.sync_bytes``. 값은 팔과 조건마다 에피소드 평균이다.
"""
from __future__ import annotations

import argparse
import glob
import json
import os
from collections import defaultdict


def collect(root: str, arms, conds):
    acc = defaultdict(lambda: defaultdict(float))
    for arm in arms:
        for cond in conds:
            pattern = os.path.join(root, f"s3e_{arm}_{cond}_s*", "results", "units", "*.jsonl")
            for path in sorted(glob.glob(pattern)):
                with open(path, encoding="utf-8") as fh:
                    for line in fh:
                        row = json.loads(line)
                        gen2 = row["gen2"]
                        share, transport = gen2["share"], gen2["transport"]
                        a = acc[(arm, cond)]
                        a["n"] += 1
                        a["app"] += transport["app_bytes_generated"]
                        a["sync"] += share.get("sync_bytes", 0)
                        a["messages"] += share.get("messages", 0)
                        a["sync_messages"] += share.get("sync_messages", 0)
                        a["rewinds"] += share.get("rewinds", 0)
    return acc


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True)
    ap.add_argument("--arms", default="H,HB,CUR,TCP,RS")
    ap.add_argument("--conds", default="w5,w24,cl,r5,l30,sg,r4")
    args = ap.parse_args()
    arms, conds = args.arms.split(","), args.conds.split(",")
    acc = collect(args.root, arms, conds)
    print("arm cond n app_MB sync_MB map_MB messages sync_messages rewinds")
    for cond in conds:
        for arm in arms:
            a = acc[(arm, cond)]
            n = a["n"]
            if not n:
                continue
            print(f"{arm} {cond} {int(n)} {a['app'] / n / 1e6:.3f} {a['sync'] / n / 1e6:.3f} "
                  f"{(a['app'] - a['sync']) / n / 1e6:.3f} {a['messages'] / n:.0f} {a['sync_messages'] / n:.0f} "
                  f"{a['rewinds'] / n:.1f}")


if __name__ == "__main__":
    main()
