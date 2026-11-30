"""궤적 파일 읽기(표준 라이브러리만 사용, 가상환경과 시뮬레이터 환경에서 모두 쓴다)."""
from __future__ import annotations

import json
from collections import Counter

AUTO_SOURCE = -1


def busiest_source(rows):
    """메시지를 가장 많이 보낸 출발지(동률이면 번호가 작은 쪽)."""
    counts = Counter(r["src"] for r in rows)
    top = max(counts.values())
    return min(s for s, c in counts.items() if c == top)


def load_trace(path, src=None):
    """(머리 사전, 행 목록). 행은 시각 순서다. ``src``를 주면 그 출발지의 행만 남긴다(-1: 가장 많이 보낸 출발지).
    남긴 행의 ``i``는 그대로 두고 목록 위치로 지표를 센다."""
    with open(path, encoding="utf-8") as f:
        header = json.loads(f.readline())["header"]
        rows = [json.loads(line) for line in f if line.strip()]
    rows.sort(key=lambda r: (r["t_s"], r["i"]))
    if src is not None:
        s = busiest_source(rows) if src == AUTO_SOURCE else int(src)
        rows = [r for r in rows if r["src"] == s]
        header = dict(header, src_filter=s, n_messages=len(rows))
    return header, rows
