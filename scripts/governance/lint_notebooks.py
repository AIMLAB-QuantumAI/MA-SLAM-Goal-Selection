"""노트북 표준 린터(읽기 전용, 수정하지 않음). 종료 코드 0 = 통과(경고만), 1 = 위반, 2 = 설정 오류.

규칙(문서: docs/governance/NOTEBOOK_STANDARD.md)
  N1 파일 이름 NN_<역할>.ipynb(전환 예외인 기존 노트북은 경고)
  N2 헤더 셀(첫 마크다운): 제목(# ), 필드 '역할 슬롯', '포함 세대', '입력', '출력', '선행 노트북', '소요 시간'
  N3 절 제목 번호: '## <번호>. <제목>' 또는 '## Generation N (Gen.N.R): <제목>'(세대 절)
  N4 코드 셀 머리 주석 3줄: '# 이 셀이 하는 일:', '# 바꿔도 되는 값:', '# 실행 시간 대략:'
  N5 절 끝 결과 안내(코드 셀이 있는 절마다): '결과 해석', '결과 확인'(설정·환경 셀) 또는 옛 표기 '결과를 읽는 법'
  N6 스위치(RUN_/START_/WATCH_/SAVE_ 접두사에 참·거짓 값)의 기본값은 False. 접두사를 참·거짓이 아닌 변수에 쓰면 경고
  N7 동결 세대 절의 실행 셀은 LEGACY_LOCK = True와 require_legacy_unlock(...) 호출을 가진다.
     require_legacy_gate(를 부르는 셀(조립 노트북의 원본 코드 셀)은 정확한 표지 줄 '# ----- 원본 코드 시작: Generation N -----'과
     그 세대의 스위치(RUN_GEN<N>_SECTION, GEN<N>_UNLOCKED)를 가진다(표지 줄이 어긋나면 실행 게이트가 원본 코드를 막지 못한다)
  N8 커널 이름 env_2dsimul
  N9 출력 비움(outputs 빈 목록, execution_count None)
  N10 '저장된 결과 보기' 셀(세대 절이 있으면 절마다, 없으면 노트북에 하나 이상)

사용: python scripts/governance/lint_notebooks.py [노트북 ...] [--staged --fast] [--json]
  인자가 없으면 notebooks/*.ipynb 전체를 본다. --staged --fast는 스테이징된 노트북만 N6, N7, N9를 본다(훅용).
  naming.json의 sealed_original_notebooks(동결 세대 원본)는 N0을 뺀 오류를 경고로 낮춰 보고만 한다.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_governance as lg  # noqa: E402

KERNEL = "env_2dsimul"
HEADER_FIELDS = ("역할 슬롯", "포함 세대", "입력", "출력", "선행 노트북", "소요 시간")
HEAD_COMMENTS = ("# 이 셀이 하는 일:", "# 바꿔도 되는 값:", "# 실행 시간 대략:")
SWITCH_RX = re.compile(r"^((?:RUN|START|WATCH|SAVE)_[A-Z0-9_]+)\s*=\s*(.+?)\s*(?:#.*)?$", re.M)
SECTION_RX = re.compile(r"^##\s+(.*)$", re.M)
NUM_SECTION_RX = re.compile(r"^[0-9]+(?:\.[0-9]+)*\.\s+\S")
GEN_SECTION_RX = re.compile(r"^Generation ([1-9][0-9]*) \((Gen\.([1-9][0-9]*)\.(?:0|[1-9][0-9]*))\): \S")
MARKER_RX = re.compile(r"^# ----- 원본 코드 시작: Generation ([1-9][0-9]*) -----$", re.M)    # lib_notebook_guard.legacy_marker와 같은 형식(뒤 공백 없음)
FAST_RULES = {"N6", "N7", "N9"}


@dataclass
class Finding:
    rule: str
    severity: str
    notebook: str
    cell: int
    message: str


def _src(c) -> str:
    s = c.get("source", "")
    return "".join(s) if isinstance(s, list) else s


#: N5 결과 안내 표기. '결과 해석'(결과 셀), '결과 확인'(설정·환경 셀)이 표준이고 '결과를 읽는 법'은 이미 있는 셀의 옛 표기다.
RESULT_GUIDE_LABELS = ("결과 해석", "결과 확인", "결과를 읽는 법")


class NotebookLinter:
    def __init__(self, root: Path, frozen_gens: Optional[set] = None, legacy_names_exempt: bool = True):
        self.root = root
        self.findings: List[Finding] = []
        if frozen_gens is None:
            try:
                reg = lg.Registry.load(root)
                frozen_gens = {int(o.oid[3:]) for o in reg.generations() if o.status == "frozen"}
            except lg.GovernanceError:
                frozen_gens = {1, 2}
        self.frozen_gens = frozen_gens
        try:
            cfg = json.loads((root / lg.NAMING_REL).read_text(encoding="utf-8"))
            self.nb_rx = re.compile(cfg["notebook_file_regex"])
            self.roles = cfg["roles"]
            self.transitions = cfg.get("transition_exceptions", [])
            self.sealed = cfg.get("sealed_original_notebooks", [])
        except (OSError, ValueError, KeyError):
            self.nb_rx = re.compile(r"^(0[0-5])_(setup|train|visualize|aux|benchmark|mockup)\.ipynb$")
            self.roles = {"00": "setup", "01": "train", "02": "visualize", "03": "aux", "04": "benchmark", "05": "mockup"}
            self.transitions = []
            self.sealed = []
        self._sealed_now = False

    def add(self, rule, sev, nb, cell, msg, only=None):
        if only is not None and rule not in only:
            return
        if self._sealed_now and sev == "error" and rule != "N0":
            # 동결 세대의 원본 노트북은 역할 노트북으로 조립할 때 표준 형태로 다시 쓴다. 그 전에는 보고만 하고 막지 않는다.
            sev, msg = "warning", msg + " (동결 원본: 역할 노트북 조립 때 다시 쓴다)"
        self.findings.append(Finding(rule, sev, nb, cell, msg))

    def lint(self, name: str, text: str, only: Optional[set] = None) -> None:
        try:
            d = json.loads(text)
        except ValueError as e:
            self.add("N0", "error", name, -1, f"JSON 오류: {e}")
            return
        cells = d.get("cells", [])
        base = Path(name).name
        self._sealed_now = lg.any_match(name, self.sealed)
        # N1
        m = self.nb_rx.match(base)
        transitional = any(lg.any_match(name, t["paths"]) for t in self.transitions)
        if not m:
            self.add("N1", "warning" if transitional else "error", name, -1,
                     "파일 이름이 NN_<역할>.ipynb가 아니다" + (" (전환 예외: 역할 노트북 조립 전 원본)" if transitional else "."), only)
        elif self.roles.get(m.group(1)) != m.group(2):
            self.add("N1", "error", name, -1, f"번호 {m.group(1)}의 역할은 {self.roles.get(m.group(1))}이다.", only)
        # N8
        ks = d.get("metadata", {}).get("kernelspec", {}) or {}
        if ks.get("name") != KERNEL:
            self.add("N8", "error", name, -1, f"커널 이름이 {ks.get('name')!r}이다({KERNEL!r}이어야 한다).", only)
        # N2
        first_md = next((i for i, c in enumerate(cells) if c.get("cell_type") == "markdown"), None)
        if first_md is None:
            self.add("N2", "error", name, -1, "헤더 마크다운 셀이 없다.", only)
        else:
            h = _src(cells[first_md])
            if not h.lstrip().startswith("# "):
                self.add("N2", "error", name, first_md, "헤더 셀이 '# 제목'으로 시작하지 않는다.", only)
            missing = [f for f in HEADER_FIELDS if f not in h]
            if missing:
                self.add("N2", "error", name, first_md, "헤더 필드 없음: " + ", ".join(missing), only)
        # 절 나누기
        sections = []   # (제목, 셀 번호, 세대 번호 또는 None)
        cur = ("(머리)", 0, None)
        cur_level = 0   # 1이면 '# Generation N ...' 세대 절(내부 '##'는 소절), 2이면 '## Generation N ...'
        sec_cells: Dict[int, List[int]] = {0: []}
        sec_list = [cur]
        fence_rx = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
        for i, c in enumerate(cells):
            if c.get("cell_type") == "markdown":
                in_fence = False
                for raw_line in _src(c).splitlines():
                    if fence_rx.match(raw_line):
                        in_fence = not in_fence
                        continue
                    if in_fence:
                        continue
                    h1m = re.match(r"^#\s+(Generation\s+.*)$", raw_line)
                    if h1m:
                        t = h1m.group(1).strip()
                        gm = GEN_SECTION_RX.match(t)
                        if gm and int(gm.group(1)) != int(gm.group(3)):
                            self.add("N3", "error", name, i, f"세대 절 제목의 세대 번호와 개정 번호가 다르다: {t}", only)
                        if not gm:
                            self.add("N3", "error", name, i, f"절 제목 번호 형식이 아니다: '# {t[:40]}'", only)
                        cur = (t, i, int(gm.group(1)) if gm else None)
                        cur_level = 1 if gm else 0
                        sec_list.append(cur)
                        sec_cells[len(sec_list) - 1] = []
                        continue
                    h2m = re.match(r"^##\s+(.*)$", raw_line)
                    if h2m and cur_level != 1:
                        t = h2m.group(1).strip()
                        gm = GEN_SECTION_RX.match(t)
                        if gm and int(gm.group(1)) != int(gm.group(3)):
                            self.add("N3", "error", name, i, f"세대 절 제목의 세대 번호와 개정 번호가 다르다: {t}", only)
                        if not (NUM_SECTION_RX.match(t) or gm):
                            self.add("N3", "error", name, i, f"절 제목 번호 형식이 아니다: '## {t[:40]}'", only)
                        # 세대 절('## Generation N ...')은 그 세대, 번호 절('## 3. ...')은 공통(None). 세대 절 안의 소절은 '###'.
                        cur = (t, i, int(gm.group(1)) if gm else None)
                        cur_level = 2 if gm else 0
                        sec_list.append(cur)
                        sec_cells[len(sec_list) - 1] = []
            sec_cells[len(sec_list) - 1].append(i)
        has_gen_sections = any(s[2] is not None for s in sec_list)
        # 셀 단위 규칙
        saved_view_by_sec = Counter()
        for si, idxs in sec_cells.items():
            title, start, gen = sec_list[si]
            code_idx = [i for i in idxs if cells[i].get("cell_type") == "code"]
            for i in idxs:
                if "저장된 결과 보기" in _src(cells[i]):
                    saved_view_by_sec[si] += 1
            if code_idx and si > 0:
                tail_md = "".join(_src(cells[i]) for i in idxs if cells[i].get("cell_type") == "markdown"
                                  and i > code_idx[0])
                if not any(label in tail_md for label in RESULT_GUIDE_LABELS):
                    self.add("N5", "error", name, start, f"절 '{title[:30]}'에 결과 안내('결과 해석', '결과 확인' 또는 '결과를 읽는 법')가 없다.", only)
            for i in code_idx:
                c = cells[i]
                src = _src(c)
                lines = [x for x in src.splitlines() if x.strip()]
                head = lines[:3]
                if len(head) < 3 or any(not head[k].startswith(HEAD_COMMENTS[k]) for k in range(3)):
                    self.add("N4", "error", name, i, "코드 셀 머리 주석 3줄(이 셀이 하는 일, 바꿔도 되는 값, 실행 시간 대략)이 없다.", only)
                switches = []
                for sm in SWITCH_RX.finditer(src):
                    var, val = sm.group(1), sm.group(2).strip()
                    if val in ("True", "False"):
                        switches.append(var)
                        if val != "False":
                            self.add("N6", "error", name, i, f"스위치 {var}의 기본값이 {val}이다(False여야 한다).", only)
                    else:
                        self.add("N6", "warning", name, i, f"{var}는 스위치 접두사를 쓰지만 참·거짓 값이 아니다({val[:30]}).", only)
                if "require_legacy_gate(" in src:
                    # 실행 게이트(입력 변환기)는 정확한 표지 줄이 있어야 원본 코드를 막는다. 어긋난 표지 줄은 원본 코드가 잠금 없이 실행되는 열린 쪽 실패다(X10-01)
                    mk = MARKER_RX.search(src)
                    if not mk:
                        self.add("N7", "error", name, i, "`require_legacy_gate(`가 있는 셀에 정확한 표지 줄('# ----- 원본 코드 시작: Generation N -----')이 없다.", only)
                    else:
                        g = mk.group(1)
                        if f"RUN_GEN{g}_SECTION" not in src or f"GEN{g}_UNLOCKED" not in src:
                            self.add("N7", "error", name, i, f"표지 줄의 세대 {g}와 이 셀의 스위치(RUN_GEN{g}_SECTION, GEN{g}_UNLOCKED)가 맞지 않는다.", only)
                if gen is not None and gen in self.frozen_gens and (switches or "RUN_" in src or "START_" in src):
                    if not re.search(r"^LEGACY_LOCK\s*=\s*True\b", src, re.M) or "require_legacy_unlock(" not in src:
                        self.add("N7", "error", name, i, f"동결 세대 Generation {gen} 절의 실행 셀에 LEGACY_LOCK = True와 "
                                                         "require_legacy_unlock(...)이 없다.", only)
                    if re.search(r"^LEGACY_LOCK\s*=\s*False\b", src, re.M):
                        self.add("N7", "error", name, i, "LEGACY_LOCK의 기본값이 False다(True여야 한다).", only)
                if c.get("outputs"):
                    self.add("N9", "error", name, i, f"출력이 저장되어 있다({len(c['outputs'])}개).", only)
                if c.get("execution_count") is not None:
                    self.add("N9", "error", name, i, "execution_count가 비어 있지 않다.", only)
        # N10
        if has_gen_sections:
            for si, (title, start, gen) in enumerate(sec_list):
                if gen is not None and not saved_view_by_sec[si]:
                    self.add("N10", "error", name, start, f"세대 절 '{title[:40]}'에 '저장된 결과 보기' 셀이 없다.", only)
        elif not any(saved_view_by_sec.values()):
            self.add("N10", "error", name, -1, "'저장된 결과 보기' 셀이 없다.", only)


def main(argv=None) -> int:
    lg.configure_stdout()
    ap = argparse.ArgumentParser(description="노트북 표준 린터(보고만)")
    ap.add_argument("notebooks", nargs="*")
    ap.add_argument("--root", default=None)
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--fast", action="store_true", help="N6, N7, N9만(훅의 빠른 경로)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--limit", type=int, default=8)
    args = ap.parse_args(argv)
    root = lg.find_root(args.root)
    lin = NotebookLinter(root)
    only = FAST_RULES if args.fast else None
    if args.staged:
        names = [c.path for c in lg.changed_files(root, True) if c.status != "D" and c.path.endswith(".ipynb")]
        contents = lg.read_contents(root, names, "index")
    else:
        names = [lg.norm_path(n) for n in args.notebooks] or sorted(
            p.relative_to(root).as_posix() for p in (root / "notebooks").glob("*.ipynb"))
        contents = lg.read_contents(root, names, "worktree")
    for n in names:
        if contents.get(n) is not None:
            lin.lint(n, contents[n].decode("utf-8-sig", "replace"), only)
    errors = [f for f in lin.findings if f.severity == "error"]
    per_nb: Dict[str, Counter] = {}
    for f in lin.findings:
        per_nb.setdefault(f.notebook, Counter())[f.rule] += 1
    rep = {"ok": not errors, "notebooks": len(names), "errors": len(errors), "warnings": len(lin.findings) - len(errors),
           "by_notebook": {k: dict(sorted(v.items())) for k, v in sorted(per_nb.items())},
           "findings": [asdict(f) for f in lin.findings]}
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(f"노트북 린터: 판정={'통과' if rep['ok'] else '위반'} 노트북 {len(names)}개, 오류 {rep['errors']}, 경고 {rep['warnings']}")
        for nb, cnt in rep["by_notebook"].items():
            print(f"  {nb}: " + ", ".join(f"{k} {v}" for k, v in cnt.items()))
        if args.limit:
            shown = Counter()
            for f in lin.findings:
                shown[(f.notebook, f.rule)] += 1
                if shown[(f.notebook, f.rule)] <= 1 and f.severity == "error":
                    print(f"    [{f.rule}] {f.notebook} 셀 {f.cell}: {f.message}")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
