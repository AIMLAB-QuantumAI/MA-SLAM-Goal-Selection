"""역할 노트북 00~05를 결정적으로 조립한다(각 세대의 ``scripts/gen<N>/cells_<역할>.py``를 합친다).

    python scripts/assembly/build_role_notebooks.py                       # 세대 절이 있는 역할 노트북을 모두 (다시) 쓴다
    python scripts/assembly/build_role_notebooks.py --role setup          # 한 역할만(setup, train, visualize, aux, benchmark, mockup, all)
    python scripts/assembly/build_role_notebooks.py --check               # 쓰지 않고 현재 파일이 조립 결과와 같은지만 확인
    python scripts/assembly/build_role_notebooks.py --out-dir <폴더>      # 다른 폴더에 쓴다(시험용, 기본은 <루트>/notebooks)
    python scripts/assembly/build_role_notebooks.py --root <폴더>         # 다른 프로젝트 루트에서 절 모듈과 레지스트리를 읽는다(시험용)

세대 절이 하나도 없는 역할은 건너뛰고 알린다(``--check``에서는 그 역할의 파일이 남아 있으면 다른 것으로 본다). 쓰는 파일은 항상 LF이고,
``--check``는 CRLF 사본(Windows ``core.autocrlf=true`` 체크아웃)도 LF로 바꿔 비교한다.
종료 코드: 0 = 정상(``--check``에서는 모두 같음), 1 = ``--check``에서 다른 파일이 있음, 2 = 사용·형식 오류.
규칙 문서: docs/governance/NOTEBOOK_STANDARD.md. 노트북은 실행하지 않으며 출력은 항상 비어 있다.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import lib_assembly as la  # noqa: E402  (같은 폴더의 조립 라이브러리)
from roles import ROLES, slugs  # noqa: E402

DEFAULT_ROOT = HERE.parents[1]


def select_roles(choice: str):
    if choice == "all":
        return list(ROLES)
    if choice not in slugs():
        raise la.AssemblyError(f"알 수 없는 역할 {choice!r}. {', '.join(slugs())}, all 중 하나를 쓴다.")
    return [r for r in ROLES if r.slug == choice]


def run(root: Path, out_dir: Path, role_choice: str, check: bool) -> int:
    registry = la.load_registry(root)
    differs = 0
    built = 0
    for role in select_roles(role_choice):
        target = out_dir / role.filename
        sections = la.discover_sections(root, role, registry)
        if not sections:
            if check and target.exists():
                print(f"DIFFERS: {target}는 있는데 {role.slug} 역할의 세대 절이 하나도 없다(오래된 파일)")
                differs += 1
            else:
                print(f"건너뜀: {role.filename}(세대 절 모듈 scripts/gen<N>/cells_{role.slug}.py가 하나도 없다)")
            continue
        text = la.render(role, sections)
        n_cells = len(la.assemble_cells(role, sections))
        gens = ", ".join(s.title_line for s in sections)
        if check:
            current = la.read_text_normalized(target)
            if current != text:
                why = "파일이 없다" if current is None else "조립 결과와 다르다"
                print(f"DIFFERS: {target}: {why}(다시 조립하려면 --check 없이 실행)")
                differs += 1
            else:
                print(f"OK: {target} 일치({n_cells}셀, {gens})")
        else:
            la.write_text(target, text)
            built += 1
            print(f"wrote {target} ({n_cells} cells, {gens})")
    if check:
        return 1 if differs else 0
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="역할 노트북 00~05 조립기")
    ap.add_argument("--role", default="all", help="setup|train|visualize|aux|benchmark|mockup|all (기본 all)")
    ap.add_argument("--check", action="store_true", help="쓰지 않고 현재 파일이 조립 결과와 같은지만 확인(다르면 종료 코드 1)")
    ap.add_argument("--out-dir", default=None, help="쓸 폴더(기본 <루트>/notebooks)")
    ap.add_argument("--root", default=None, help="프로젝트 루트(기본 이 파일 기준)")
    args = ap.parse_args(argv)
    root = Path(args.root).resolve() if args.root else DEFAULT_ROOT
    out_dir = Path(args.out_dir).resolve() if args.out_dir else root / "notebooks"
    try:
        return run(root, out_dir, args.role, args.check)
    except la.AssemblyError as e:
        print(f"조립 오류: {e}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
