"""세대별 결과 인덱스 도구. 기본은 읽기 전용 미리보기이고 `--write`일 때만 `<results_root>/index.json`을 쓴다.

  validate <summary.json ...>      공통 요약 형식 점검
  build --gen gen3 [--write]       <results_root>/<역할>/<run>/summary.json을 모아 인덱스 생성
  show --gen gen3 [--role benchmark]  인덱스를 표로 보임(없으면 안내)

`results_root`는 레지스트리의 세대별 `results_root`(기본 outputs/<세대>)다. 전환기 보호: 다른 세대의 옛 결과 위치
(`results_legacy_locations`, 예: Generation 3의 outputs/gen2)와 같은 폴더에는 인덱스를 쓰지 않는다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_governance as lg  # noqa: E402
import lib_results as lr  # noqa: E402


def results_root_for(reg: lg.Registry, root: Path, gen: str, override: str = None) -> Path:
    if override:
        return Path(override)
    o = reg.owners.get(gen)
    if o is None or o.kind != "generation":
        raise lg.GovernanceError(f"세대가 아니다: {gen}")
    return root / o.data.get("results_root", f"outputs/{gen}")


def collision(reg: lg.Registry, root: Path, gen: str, target: Path) -> str:
    """다른 세대가 옛 결과 위치로 쓰는 폴더면 그 세대 id."""
    for o in reg.generations():
        if o.oid == gen:
            continue
        for loc in o.data.get("results_legacy_locations", []):
            if (root / loc).resolve() == target.resolve():
                return o.oid
    return ""


def main(argv=None) -> int:
    lg.configure_stdout()
    ap = argparse.ArgumentParser(description="세대별 결과 인덱스 도구")
    ap.add_argument("--root", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate")
    v.add_argument("files", nargs="+")
    b = sub.add_parser("build")
    b.add_argument("--gen", required=True)
    b.add_argument("--results-root", default=None)
    b.add_argument("--write", action="store_true")
    s = sub.add_parser("show")
    s.add_argument("--gen", required=True)
    s.add_argument("--results-root", default=None)
    s.add_argument("--role", default=None)
    args = ap.parse_args(argv)
    root = lg.find_root(args.root)

    if args.cmd == "validate":
        bad = 0
        for f in args.files:
            probs = lr.validate_summary(json.loads(Path(f).read_text(encoding="utf-8-sig")))
            print(f"{f}: {'유효' if not probs else '문제 ' + '; '.join(probs)}")
            bad += bool(probs)
        return 1 if bad else 0

    reg = lg.Registry.load(root)
    rroot = results_root_for(reg, root, args.gen, args.results_root)
    if args.cmd == "build":
        good, badl = lr.scan_runs(rroot)
        idx = lr.build_index(args.gen, good)
        print(f"{args.gen}: 결과 위치 {rroot}, 유효 요약 {len(good)}개, 문제 {len(badl)}개")
        for path, probs in badl:
            print(f"  문제 {path}: {'; '.join(probs)}")
        if args.write:
            other = collision(reg, root, args.gen, rroot)
            if other:
                print(f"쓰지 않음: {rroot}는 {other}의 옛 결과 위치(코드명 충돌)다. RESULTS_SCHEMA.md 5절을 본다.")
                return 1
            rroot.mkdir(parents=True, exist_ok=True)
            (rroot / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"기록함: {rroot / 'index.json'}")
        else:
            print("미리보기만 했다(--write 없음).")
        return 1 if badl else 0

    idx = lr.load_index(rroot / "index.json")
    if idx is None:
        print(f"저장된 결과가 없다: {rroot / 'index.json'}. 실행 뒤 results_index.py build --gen {args.gen} --write.")
        return 0
    rows = lr.index_rows(idx, args.role)
    if not rows:
        print("조건에 맞는 실행이 없다.")
        return 0
    cols = list(rows[0])
    print(" | ".join(cols))
    for r in rows:
        print(" | ".join("" if r[c] is None else str(r[c]) for c in cols))
    return 0


if __name__ == "__main__":
    sys.exit(main())
