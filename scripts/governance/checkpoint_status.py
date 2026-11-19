"""미커밋 변경 점검(읽기 전용). 오래되었거나(기본 4시간) 많으면(기본 30개 파일) 경고한다.

기준 시각: 바뀐 파일(미추적 포함)의 가장 오래된 수정 시각과 마지막 커밋 시각 중 늦은 쪽부터 지금까지.
`--strict`면 경고가 있을 때 종료 코드 1(그 밖에는 항상 0). 소유자별 분포도 보인다.

사용: python scripts/governance/checkpoint_status.py [--hours 4] [--files 30] [--strict] [--json]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_governance as lg  # noqa: E402


def status(root: Path, hours: float, files: int, now: float = None) -> dict:
    now = time.time() if now is None else now
    changes = lg.changed_files(root, staged=False)
    try:
        last_commit = float(lg.git(root, "log", "-1", "--format=%ct").decode().strip() or 0)
    except lg.GovernanceError:
        last_commit = 0.0
    mtimes = []
    for c in changes:
        fp = root / c.path
        if fp.is_file():
            mtimes.append(fp.stat().st_mtime)
    oldest = min(mtimes) if mtimes else None
    since = max(oldest, last_commit) if oldest is not None else None
    age_h = (now - since) / 3600.0 if since is not None else 0.0
    try:
        reg = lg.Registry.load(root)
        owners = Counter(reg.owner_of(c.path) or ("unowned" if reg.in_scope(c.path) else "out_of_scope")
                         for c in changes)
    except lg.GovernanceError:
        owners = Counter()
    warnings = []
    if changes and age_h > hours:
        warnings.append(f"미커밋 변경이 {age_h:.1f}시간 묵었다(기준 {hours}시간).")
    if len(changes) > files:
        warnings.append(f"미커밋 파일이 {len(changes)}개다(기준 {files}개).")
    if len([k for k in owners if k not in ("shared_docs", "assembly", "unowned", "out_of_scope")]) > 1:
        warnings.append("미커밋 변경이 여러 소유 묶음에 걸친다. 세대별로 나누어 커밋한다(COMMIT_POLICY.md 3절).")
    return {"changed_files": len(changes), "age_hours": round(age_h, 2), "thresholds": {"hours": hours, "files": files},
            "owners": dict(sorted(owners.items())), "warnings": warnings}


def main(argv=None) -> int:
    lg.configure_stdout()
    ap = argparse.ArgumentParser(description="미커밋 변경 점검(읽기 전용)")
    ap.add_argument("--root", default=None)
    ap.add_argument("--hours", type=float, default=4.0)
    ap.add_argument("--files", type=int, default=30)
    ap.add_argument("--strict", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    rep = status(lg.find_root(args.root), args.hours, args.files)
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"미커밋 파일 {rep['changed_files']}개, 경과 {rep['age_hours']}시간, 소유 분포 {rep['owners']}")
        for w in rep["warnings"]:
            print("  경고: " + w)
        if not rep["warnings"]:
            print("  경고 없음")
    return 1 if (args.strict and rep["warnings"]) else 0


if __name__ == "__main__":
    sys.exit(main())
