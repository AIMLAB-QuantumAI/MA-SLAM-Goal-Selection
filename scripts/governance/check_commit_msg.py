"""커밋 메시지 검사(commit-msg 훅에서 부른다). 종료 코드 0 = 통과, 1 = 위반.

  M1 제목은 Conventional Commits: <type>(<범위>)?: <대문자로 시작하는 요약>, 72자 이하
     type ∈ feat, fix, docs, chore, refactor, test, perf, build, ci, style, revert
  M2 금지 표현: AI·에이전트·도구 표기(Co-Authored-By 등)와 '사용자 요청', '이 세션', '킥오프' 같은 작업 경위 표현
  M3 트레일러 형식: 'Gen: N', 'Revision: Gen.N.R'(둘 다 있거나 둘 다 없음, 번호 일치)
  M4 개정 커밋(스테이징에 동결 세대 파일 또는 generations/revisions/Gen.N.R.md가 있음)은 트레일러가 필수이고 선언과 일치

사용: python scripts/governance/check_commit_msg.py <메시지 파일> [--root R] [--no-staged]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_governance as lg  # noqa: E402

SUBJECT_RX = re.compile(r"^(feat|fix|docs|chore|refactor|test|perf|build|ci|style|revert)(\([a-z0-9][a-z0-9_.,/-]*\))?!?: [A-Z0-9가-힣]")
FORBIDDEN = [
    re.compile(r"co-authored-by", re.I),
    re.compile(r"generated with", re.I),
    re.compile(r"\b(claude|anthropic|chatgpt|openai|codex|gemini|copilot)\b", re.I),
    re.compile(r"\bAI\b"),
    re.compile(r"\bLLM\b"),
    re.compile(r"\bagent(s|ic)?\b", re.I),
    re.compile(r"에이전트|사용자\s?(요청|결정|지시)|이 세션|세션에서|킥오프|하위 작업자"),
]
GEN_TRAILER = re.compile(r"^Gen:\s*(.*)$", re.M)
REV_TRAILER = re.compile(r"^Revision:\s*(.*)$", re.M)


def check_message(msg: str, staged_revisions: Optional[Sequence[str]] = None,
                  frozen_touched: Optional[Sequence[str]] = None) -> List[str]:
    lines = [ln for ln in msg.replace("\r\n", "\n").split("\n") if not ln.startswith("#")]
    text = "\n".join(lines).strip()
    probs: List[str] = []
    if not text:
        return ["M1 메시지가 비어 있다"]
    subject = text.split("\n", 1)[0]
    if not SUBJECT_RX.match(subject):
        probs.append("M1 제목이 '<type>(<범위>): <대문자로 시작하는 요약>' 형식이 아니다")
    if len(subject) > 72:
        probs.append(f"M1 제목이 {len(subject)}자다(72자 이하)")
    for rx in FORBIDDEN:
        m = rx.search(text)
        if m:
            probs.append(f"M2 금지 표현 {m.group(0)!r}")
    g = GEN_TRAILER.findall(text)
    r = REV_TRAILER.findall(text)
    if bool(g) != bool(r):
        probs.append("M3 Gen: 과 Revision: 트레일러는 함께 쓴다")
    if g and r:
        gm = re.fullmatch(r"[1-9][0-9]*", g[-1].strip())
        rm = lg.REVISION_RE.match(r[-1].strip())
        if not gm or not rm:
            probs.append("M3 트레일러 형식은 'Gen: N', 'Revision: Gen.N.R'")
        elif gm.group(0) != rm.group(1):
            probs.append("M3 Gen 번호와 Revision의 세대 번호가 다르다")
    need = list(staged_revisions or [])
    if (need or frozen_touched) and not (g and r):
        probs.append("M4 개정 커밋에는 Gen:, Revision: 트레일러가 필요하다"
                     + (f"(선언 {', '.join(need)})" if need else f"(동결 파일 {len(frozen_touched or [])}개)"))
    elif need and r and r[-1].strip() not in need:
        probs.append(f"M4 Revision 트레일러({r[-1].strip()})가 스테이징된 개정 선언({', '.join(need)})과 다르다")
    return probs


def staged_context(root: Path):
    reg = lg.Registry.load(root)
    revs, frozen = [], []
    for c in lg.changed_files(root, staged=True):
        if c.path.startswith(lg.REVISIONS_DIR_REL + "/") and lg.REVISION_RE.match(Path(c.path).stem):
            revs.append(Path(c.path).stem)
        ow = reg.owner_of(c.path)
        if ow and reg.owners[ow].frozen:
            frozen.append(c.path)
    return revs, frozen


def main(argv=None) -> int:
    lg.configure_stdout()
    ap = argparse.ArgumentParser(description="커밋 메시지 검사")
    ap.add_argument("msgfile")
    ap.add_argument("--root", default=None)
    ap.add_argument("--no-staged", action="store_true", help="스테이징 상태를 보지 않는다(시험용)")
    args = ap.parse_args(argv)
    msg = Path(args.msgfile).read_text(encoding="utf-8-sig", errors="replace")
    revs, frozen = ([], []) if args.no_staged else staged_context(lg.find_root(args.root))
    probs = check_message(msg, revs, frozen)
    for p in probs:
        print("커밋 메시지 위반: " + p)
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main())
