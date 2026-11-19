"""거버넌스 git 훅 설치·해제(`core.hooksPath`를 scripts/governance/hooks로). 실행은 의장이 한다.

  python scripts/governance/install_hooks.py --dry-run     할 일만 보인다(아무것도 바꾸지 않음)
  python scripts/governance/install_hooks.py               core.hooksPath 설정(이전 값은 출력으로 남긴다)
  python scripts/governance/install_hooks.py --uninstall   core.hooksPath 해제(이전 값이 있었다면 --restore <값>)

훅은 `MA_SLAM_PYTHON` 환경변수의 파이썬(없으면 python, python3 순)으로 검사기를 부른다. 검사기는 표준 라이브러리만 쓴다.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_governance as lg  # noqa: E402

HOOKS_REL = "scripts/governance/hooks"
HOOKS = ("pre-commit", "commit-msg")


def current(root: Path) -> str:
    out = subprocess.run(["git", "config", "--local", "--get", "core.hooksPath"], cwd=str(root),
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return out.stdout.decode().strip()


def main(argv=None) -> int:
    lg.configure_stdout()
    ap = argparse.ArgumentParser(description="거버넌스 훅 설치·해제")
    ap.add_argument("--root", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--uninstall", action="store_true")
    ap.add_argument("--restore", default=None, help="해제할 때 되돌릴 이전 core.hooksPath 값")
    args = ap.parse_args(argv)
    root = lg.find_root(args.root)
    prev = current(root)
    missing = [h for h in HOOKS if not (root / HOOKS_REL / h).is_file()]
    if missing and not args.uninstall:
        print(f"훅 파일이 없다: {', '.join(missing)}")
        return 2
    if args.uninstall:
        cmd = (["git", "config", "--local", "core.hooksPath", args.restore] if args.restore
               else ["git", "config", "--local", "--unset", "core.hooksPath"])
        what = f"core.hooksPath 해제(현재 {prev or '없음'}" + (f", {args.restore}로 되돌림)" if args.restore else ")")
    else:
        cmd = ["git", "config", "--local", "core.hooksPath", HOOKS_REL]
        what = f"core.hooksPath = {HOOKS_REL} (이전 값: {prev or '없음'})"
    print(("[미리보기] " if args.dry_run else "") + what)
    print("명령: " + " ".join(cmd))
    if args.dry_run:
        return 0
    if args.uninstall and not prev and not args.restore:
        print("설정된 값이 없어 할 일이 없다.")
        return 0
    rc = subprocess.run(cmd, cwd=str(root)).returncode
    print("완료" if rc == 0 else f"실패(종료 코드 {rc})")
    return rc


if __name__ == "__main__":
    sys.exit(main())
