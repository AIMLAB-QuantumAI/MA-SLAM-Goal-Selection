"""전 프리셋 결합 스모크 표(I1, 문서 기록용): 학습 arm마다 CPU 작은 규모로 학습(``run.run_stages``) -> 평가
(``eval_suite --policy gen2:``)를 돌리고 (완주, 파라미터 수, 결정당 시간, 무효 목표 수, 모듈 통계 키, 평가 여부)를 표로 낸다.

결과 해석 금지(학습 성능이 아니라 끝까지 도는지를 본다). 노트북에서는 지시가 없으면 돌리지 않는다.

    python scripts/gen2/smoke_all_presets.py --out-root <폴더> [--robots 3] [--updates 2] [--only a,b] [--markdown 표.md]

출력은 ``--out-root`` 아래(``logs/``, ``model/``, ``eval/``, ``smoke_table.json``)에만 쓴다. 기본값은 프로젝트의
``.tmp/gen2_smoke_<시각>``(스크래치, 언제든 지워질 수 있음).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def to_markdown(rows: List[Dict[str, Any]]) -> str:
    head = ("| 프리셋 | 로봇 | 완주 | 평가(5결정) | 파라미터 수 | 결정당 시간(ms) | 무효 목표(학습) | 무효 목표(평가) | "
            "모듈 통계 키 | 걸린 시간(s) | 비고 |")
    lines = [head, "|" + "---|" * 11]
    for r in rows:
        keys = ", ".join(k.replace("module.", "") for k in r.get("module_stat_keys") or []) or "-"
        note = r.get("error") or (f"E1 {r['e1_run_name']}" if r.get("e1_run_name") else "")
        lines.append("| {} | {} | {} | {} | {} | {} | {} | {} | {} | {} | {} |".format(
            r["preset"], r.get("n_robots"), "예" if r.get("completed") else "아니오",
            "예" if r.get("evaluated") else "아니오", r.get("params", "-"), r.get("ms_per_decision", "-"),
            r.get("invalid_goals", "-"), r.get("eval_invalid_goals", "-"), keys, r.get("wall_seconds"),
            str(note).replace("|", "/")[:160]))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="I1 smoke over every learned preset (CPU, small)")
    ap.add_argument("--out-root", default=None, help="output folder (default: <project>/.tmp/gen2_smoke_<ts>)")
    ap.add_argument("--robots", type=int, default=3)
    ap.add_argument("--updates", type=int, default=2)
    ap.add_argument("--only", default=None, help="comma list of presets")
    ap.add_argument("--markdown", default=None, help="write the table to this markdown file")
    args = ap.parse_args(argv)
    from sim2d_gen2.learn.smoke import learned_presets, run_smoke
    out_root = Path(args.out_root) if args.out_root else ROOT / ".tmp" / f"gen2_smoke_{datetime.now():%Y%m%d_%H%M%S}"
    out_root.mkdir(parents=True, exist_ok=True)
    names = [n.strip() for n in args.only.split(",")] if args.only else learned_presets()
    rows = []
    for name in names:
        row = run_smoke(name, out_root, n_robots=args.robots, updates=args.updates)
        rows.append(row)
        print(f"[smoke] {name}: completed={row['completed']} evaluated={row['evaluated']} "
              f"{row['wall_seconds']}s {('ERROR ' + row['error'][:120]) if row['error'] else ''}", flush=True)
    (out_root / "smoke_table.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False, default=str),
                                               encoding="utf-8")
    table = to_markdown(rows)
    if args.markdown:
        Path(args.markdown).write_text(table + "\n", encoding="utf-8")
    print(f"[smoke] table: {out_root / 'smoke_table.json'}")
    return 0 if all(r["completed"] and r["evaluated"] for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
