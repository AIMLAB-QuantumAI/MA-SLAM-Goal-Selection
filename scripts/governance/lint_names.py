"""이름 규칙 린터(읽기 전용). 종료 코드 0 = 통과(경고만), 1 = 위반, 2 = 설정 오류.

경로 규칙(새 파일과 이름이 바뀐 파일에만, 문서: docs/governance/NAMING.md 3~4절)
  P1 scripts/gen<N>/ 파일 이름은 <역할>_<주제>.py, cells_<역할>.py, build_<역할>.py, lib_<주제>.py
  P2 scripts/ 바로 아래에 새 .py 금지(세대 디렉터리 scripts/gen<N>/에 둔다)
  P3 새 노트북 이름은 NN_<역할>.ipynb(00 setup ... 05 mockup, 번호와 역할 일치)
  P4 scripts/ 아래 세대·거버넌스·조립이 아닌 새 디렉터리(경고)
  P5 소문자 스네이크, 파일 이름 끝에 세대·버전 숫자 금지(_v2, _gen3, _3)
  P6 tests/gen<N>/ 파일은 test_*.py, conftest.py, __init__.py
문장 규칙(바뀐 .md와 .ipynb 마크다운 셀, 문서: NAMING.md 2절)
  T1 g1/g2/g3 금지
  T2 구세대/신세대 금지(레지스트리 별칭표와 거버넌스 문서만 예외)
  T3 모호한 gen2 단독 표기(경고, '코드명 gen2(= Generation 3)'로 쓴다)
  T4 개정 표기 형식: Gen.N.R만 허용(Gen.3처럼 R이 빠지면 오류), GenN 붙여쓰기(경고, Gen2Env 제외)
  예외: 셀 메타데이터 태그 legacy_original_text와 legacy_sha:<해시>가 모두 달렸고 해시가 현재 셀 소스(sha256 앞 16자리)와 같은 노트북 마크다운 셀
        (동결 원본에서 옮긴 원문 보존 셀)은 문장 규칙(T1~T4)에서 뺀다. 손으로 고친 셀과 태그만 붙인 셀은 제외되지 않는다.
        역할 노트북의 나머지 마크다운(우리가 쓴 안내 문구)은 규칙을 그대로 받는다. 설정 text_rule_exempt는 옛 원본 노트북 9개의 정확한 파일 이름만 면제한다.

사용: python scripts/governance/lint_names.py [--staged] [--paths a b ...] [--all] [--json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_governance as lg  # noqa: E402

T_RULES = [
    ("T1", "error", re.compile(r"(?<![\w./-])g[123](?![\w/.-])"), "g1/g2/g3 대신 Generation N(공식) 또는 Gen N(구어)."),
    ("T2", "error", re.compile(r"구세대|신세대"), "구세대/신세대 대신 Generation 1·2·3. 역사적 별칭은 레지스트리 aliases에만."),
]
# gen2: is the policy prefix that is stored in result rows (a recorded format name), not a name of a generation.
GEN2_BARE = re.compile(r"(?<![\w./`-])gen2(?![\w/.:-])")
LEGACY_TEXT_TAG = "legacy_original_text"          # 원문 보존 마크다운 셀의 셀 메타데이터 태그(scripts/governance/lib_legacy_cells.py가 단다)
LEGACY_SHA_TAG = "legacy_sha:"                    # ``legacy_sha:<셀 소스 sha256의 앞 16자리>``(lib_legacy_cells.TAG_SHA, source_digest와 같은 식)


def preserved_original_text(cell: dict, source: str) -> bool:
    """원문 보존 마크다운 셀인가: 태그 ``legacy_original_text``와 ``legacy_sha:<해시>``가 모두 있고 해시가 **현재** 셀 소스의 sha256 앞 16자리와 같을 때만 참.
    손으로 고친 셀(해시가 어긋남)과 태그만 붙인 셀(해시 태그 없음)은 문장 규칙에서 제외되지 않는다(X10-04)."""
    tags = [t for t in ((cell.get("metadata") or {}).get("tags") or []) if isinstance(t, str)]
    if LEGACY_TEXT_TAG not in tags:
        return False
    shas = [t[len(LEGACY_SHA_TAG):] for t in tags if t.startswith(LEGACY_SHA_TAG)]
    return len(shas) == 1 and shas[0] == hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]


GEN_DOT = re.compile(r"\bGen\.[0-9][0-9.]*")
GEN_GLUED = re.compile(r"\bGen([0-9]+)(?![0-9A-Za-z_.])")
REV_OK = re.compile(r"^Gen\.[1-9][0-9]*\.(?:0|[1-9][0-9]*)$")


@dataclass
class Finding:
    rule: str
    severity: str
    file: str
    line: int
    message: str


class NameLinter:
    def __init__(self, root: Path):
        self.root = root
        fp = root / lg.NAMING_REL
        self.cfg = json.loads(fp.read_text(encoding="utf-8"))
        self.script_rx = re.compile(self.cfg["script_file_regex"])
        self.suffix_rx = re.compile(self.cfg["forbidden_stem_suffix_regex"])
        self.nb_rx = re.compile(self.cfg["notebook_file_regex"])
        self.gen_dir_rx = re.compile(self.cfg["generation_dir_regex"])
        self.findings: List[Finding] = []
        self._head: Optional[set] = None

    def head_files(self) -> set:
        if self._head is None:
            try:
                self._head = set(lg.tree_files(self.root, "HEAD"))
            except lg.GovernanceError:
                self._head = set()
        return self._head

    def add(self, rule, sev, file, line, msg):
        self.findings.append(Finding(rule, sev, file, line, msg))

    def transition_exempt(self, path: str) -> Optional[str]:
        for t in self.cfg.get("transition_exceptions", []):
            if lg.any_match(path, t["paths"]):
                if t.get("existing_only") and path not in self.head_files():
                    continue
                return t["reason"]
        return None

    # -------------------------------------------------------------------------------------------- 경로
    def check_path(self, path: str) -> None:
        path = lg.norm_path(path)
        if self.transition_exempt(path):
            return
        parts = path.split("/")
        name = parts[-1]
        stem = name.rsplit(".", 1)[0]
        if parts[0] == "scripts" and name.endswith(".py"):
            if len(parts) == 2:
                self.add("P2", "error", path, 0, "scripts/ 바로 아래에 새 스크립트를 두지 않는다. scripts/gen<N>/<역할>_<주제>.py로.")
                return
            top = parts[1]
            if top in ("governance", "assembly"):
                if not re.match(r"^[a-z][a-z0-9_]*\.py$", name):
                    self.add("P5", "error", path, 0, "소문자 스네이크 이름을 쓴다.")
                return
            if not self.gen_dir_rx.match(top):
                self.add("P4", "warning", path, 0, f"scripts/{top}/는 세대 디렉터리(gen<N>)가 아니다.")
                return
            if not self.script_rx.match(name):
                self.add("P1", "error", path, 0, "이름은 <역할>_<주제>.py(역할 setup/train/visualize/aux/benchmark/mockup), "
                                                 "cells_<역할>.py, build_<역할>.py, lib_<주제>.py 중 하나.")
            if stem not in ("__init__",) and self.suffix_rx.search(stem):
                self.add("P5", "error", path, 0, "파일 이름 끝에 세대·버전 숫자를 붙이지 않는다(세대는 디렉터리가 나타낸다).")
        elif parts[0] == "tests" and len(parts) >= 3 and self.gen_dir_rx.match(parts[1]) and name.endswith(".py"):
            if not (name.startswith("test_") or name in ("conftest.py", "__init__.py")):
                self.add("P6", "error", path, 0, "tests/gen<N>/의 파이썬 파일은 test_*.py, conftest.py, __init__.py.")
            elif self.suffix_rx.search(stem) and stem.startswith("test_"):
                self.add("P5", "error", path, 0, "시험 파일 이름 끝에 세대·버전 숫자를 붙이지 않는다.")
        elif parts[0] == "notebooks" and len(parts) == 2 and name.endswith(".ipynb"):
            m = self.nb_rx.match(name)
            if not m:
                self.add("P3", "error", path, 0, "노트북 이름은 NN_<역할>.ipynb(00_setup, 01_train, 02_visualize, 03_aux, "
                                                 "04_benchmark, 05_mockup).")
            elif self.cfg["roles"].get(m.group(1)) != m.group(2):
                self.add("P3", "error", path, 0, f"번호 {m.group(1)}의 역할은 {self.cfg['roles'].get(m.group(1))}이다.")
        if name.endswith((".py", ".ipynb")) and re.search(r"[A-Z]", name) and parts[0] in ("scripts", "tests"):
            self.add("P5", "error", path, 0, "파일 이름에 대문자를 쓰지 않는다.")

    # -------------------------------------------------------------------------------------------- 문장
    def text_exempt(self, path: str) -> bool:
        return lg.any_match(path, self.cfg.get("text_rule_exempt", []))

    def text_units(self, path: str, data: bytes) -> List[tuple]:
        text = data.decode("utf-8-sig", "replace")
        if path.endswith(".ipynb"):
            try:
                d = json.loads(text)
            except ValueError:
                return []
            out = []
            for i, c in enumerate(d.get("cells", [])):
                if c.get("cell_type") == "markdown":
                    src = c.get("source", "")
                    src = "".join(src) if isinstance(src, list) else src
                    if preserved_original_text(c, src):
                        continue     # 동결 원본에서 옮긴 원문 보존 셀: 옛 세대 별칭이 많고 원문을 바꾸지 않으므로 문장 규칙에서 뺀다(Gen.2.1, 해시 확인 Gen.1.2)
                    out.append((f"셀 {i} ", src))
            return out
        return [("", text)]

    def check_text(self, path: str, data: bytes) -> None:
        marker = self.cfg.get("allow_line_marker", "lint-names: allow")
        for where, text in self.text_units(path, data):
            for ln, line in enumerate(text.splitlines(), 1):
                if marker in line:
                    continue
                for rule, sev, rx, msg in T_RULES:
                    if rx.search(line):
                        self.add(rule, sev, path, ln, f"{where}{msg}")
                for m in GEN2_BARE.finditer(line):
                    before = line[max(0, m.start() - 6):m.start()]
                    if "코드명" not in before:
                        self.add("T3", "warning", path, ln, f"{where}'gen2' 단독 표기. 공식 번호는 'Generation 2', 옛 코드명 gen2(= Generation 3)는 이제 gen3로 쓴다.")
                        break
                for m in GEN_DOT.finditer(line):
                    tok = m.group(0).rstrip(".")
                    if not REV_OK.match(tok):
                        self.add("T4", "error", path, ln, f"{where}개정 표기 {tok!r}는 Gen.N.R 형식이 아니다.")
                for m in GEN_GLUED.finditer(line):
                    self.add("T4", "warning", path, ln, f"{where}{m.group(0)!r}는 'Gen {m.group(1)}'로 띄어 쓴다.")

    def run(self, paths: Sequence[str], text: bool = True, source: str = "worktree") -> None:
        for p in paths:
            self.check_path(p)
        if not text:
            return
        tfiles = [p for p in paths if lg.any_match(p, self.cfg.get("text_rule_files", []))
                  and not self.text_exempt(p)]
        contents = lg.read_contents(self.root, tfiles, source)
        for p in tfiles:
            if contents.get(p) is not None:
                self.check_text(p, contents[p])


def target_paths(root: Path, staged: bool) -> List[str]:
    """새 파일·이름이 바뀐 파일(경로 규칙)과 바뀐 파일(문장 규칙) 모두를 돌려준다(삭제 제외)."""
    return sorted({c.path for c in lg.changed_files(root, staged) if c.status != "D"})


def main(argv=None) -> int:
    lg.configure_stdout()
    ap = argparse.ArgumentParser(description="이름 규칙 린터")
    ap.add_argument("--root", default=None)
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--paths", nargs="*", default=None)
    ap.add_argument("--all", action="store_true", help="추적·미추적 전체를 훑는 보고(전환 예외 제외)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args(argv)
    root = lg.find_root(args.root)
    try:
        lin = NameLinter(root)
    except (OSError, ValueError, KeyError) as e:
        print(f"설정 오류: {e}")
        return 2
    if args.paths is not None:
        paths = [lg.norm_path(p) for p in args.paths]
    elif args.all:
        paths = sorted(set(lg.tracked_files(root) + lg.untracked_files(root)))
    else:
        paths = target_paths(root, args.staged)
    lin.run(paths, source="index" if args.staged else "worktree")
    errors = [f for f in lin.findings if f.severity == "error"]
    rep = {"ok": not errors, "checked_paths": len(paths), "errors": len(errors),
           "warnings": len(lin.findings) - len(errors), "by_rule": dict(Counter(f.rule for f in lin.findings)),
           "findings": [asdict(f) for f in lin.findings]}
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"이름 린터: 판정={'통과' if rep['ok'] else '위반'} 경로 {len(paths)}개, 오류 {rep['errors']}, 경고 {rep['warnings']}"
              f", 규칙별 {rep['by_rule']}")
        shown = Counter()
        for f in lin.findings:
            shown[f.rule] += 1
            if shown[f.rule] <= args.limit:
                print(f"  [{f.rule}] {f.severity} {f.file}{':' + str(f.line) if f.line else ''} {f.message}")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
