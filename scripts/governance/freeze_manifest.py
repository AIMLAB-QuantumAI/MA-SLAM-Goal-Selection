"""동결 세대·봉인 공유 라이브러리의 소유 파일 해시 목록(frozen manifest)을 계산한다.

기본은 미리보기(아무것도 쓰지 않음). `--write`를 주면 `generations/registry.json`의 해당 소유자
`frozen_manifest`만 바꿔 쓴다. 해시는 커밋(`--source HEAD` 기본)의 blob 내용으로 계산하므로 작업 트리의 미커밋 변경이
동결 기준에 섞이지 않는다. 해시 방식은 `lf-normalized-v1`(텍스트는 CRLF를 LF로 바꾼 뒤 SHA-256).

사용 예:
    python scripts/governance/freeze_manifest.py --owner gen1 --owner gen2 --owner shared_sealed
    python scripts/governance/freeze_manifest.py --owner gen1 --write
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_governance as lg  # noqa: E402


def compute(root: Path, reg: lg.Registry, oid: str, source: str) -> dict:
    files = lg.tree_files(root, source) if source not in ("worktree", "index") else lg.tracked_files(root)
    owned = [p for p in files if reg.owner_of(p) == oid]
    contents = lg.read_contents(root, owned, source)
    hashes = {p: lg.normalized_sha256(contents[p]) for p in sorted(owned) if contents[p] is not None}
    commit = lg.rev_parse(root, source) if source not in ("worktree", "index") else source
    return {"source": source, "source_commit": commit, "created": lg.today_iso(), "scheme": lg.HASH_SCHEME,
            "file_count": len(hashes), "files": hashes}


def main(argv=None) -> int:
    lg.configure_stdout()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=None)
    ap.add_argument("--owner", action="append", required=True, help="gen1, gen2, shared_sealed 등(여러 번)")
    ap.add_argument("--source", default="HEAD", help="커밋 이름(기본 HEAD)")
    ap.add_argument("--write", action="store_true", help="레지스트리에 기록(없으면 미리보기)")
    args = ap.parse_args(argv)
    root = lg.find_root(args.root)
    reg = lg.Registry.load(root)
    fp = root / lg.REGISTRY_REL
    data = json.loads(fp.read_text(encoding="utf-8"))
    for oid in args.owner:
        if oid not in reg.owners:
            print(f"알 수 없는 소유자: {oid}")
            return 2
        o = reg.owners[oid]
        if not o.frozen:
            print(f"{oid}는 동결·보호 소유자가 아니다(status={o.status}). 해시 목록을 만들지 않는다.")
            return 2
        man = compute(root, reg, oid, args.source)
        print(f"{oid}: {man['file_count']}개 파일, 기준 {man['source_commit'][:12]}")
        data["owners"][oid]["frozen_manifest"] = man
    if args.write:
        fp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        print(f"기록함: {fp}")
    else:
        print("미리보기만 했다(--write 없음).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
