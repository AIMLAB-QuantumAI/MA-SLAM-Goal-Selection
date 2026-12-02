"""세대 격리 검사기(읽기 전용). 종료 코드 0 = 통과(경고만 있음), 1 = 위반, 2 = 설정·형식 오류.

규칙(문서: docs/governance/GENERATIONS.md, COMMIT_POLICY.md):
  A 소유 완전성   A1 미소유 파일, A2 소유자 모호
  B 동결 무결성   B1 해시 불일치, B2 동결 파일 없음, B3 동결 소유자에 해시 목록 밖의 새 파일, B0 해시 목록 미작성(경고)
  C 임포트 격리   C1 다른 세대 소유 모듈 임포트, C2 거버넌스·조립 모듈 임포트(경고), C3 동적 임포트(경고),
                  C4 구문 오류로 검사 불가(경고)
  D 교차 세대 변경 D1 변경 파일의 소유 묶음이 둘 이상, D2 예외 선언 형식 오류(경고)
  E 동결 세대 수정 E1 동결 세대 파일 변경, E2 개정 선언 형식 오류
  F 봉인 공유 수정 F1 봉인 공유 라이브러리 파일 변경

모드:
  기본       작업 트리(추적 + 미추적 비무시 파일)를 본다.
  --staged   인덱스(스테이징된 내용)를 본다. pre-commit 훅이 쓰는 모드.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lib_governance as lg  # noqa: E402

RULE_FIX = {
    "A1": "레지스트리(generations/registry.json)의 알맞은 소유자 include에 경로를 넣거나, 새 코드는 scripts/gen<N>/·tests/gen<N>/에 둔다.",
    "A2": "두 소유자의 glob이 겹친다. 한쪽 exclude에 경로를 넣어 소유자를 하나로 만든다.",
    "B0": "freeze_manifest.py --owner <id> --write로 해시 목록을 만든다(의장 승인 뒤).",
    "B1": "변경을 되돌리거나(git checkout -- <파일>은 의장 확인 뒤), 승인된 개정 선언 generations/revisions/Gen.N.R.md의 files에 넣는다.",
    "B2": "삭제를 되돌리거나 승인된 개정 선언의 files에 넣는다.",
    "B3": "동결 세대에는 새 파일을 둘 수 없다. 활성 세대(scripts/gen3/ 등)로 옮기거나 개정 선언에 넣는다.",
    "C1": "자기 세대 또는 봉인 공유 라이브러리만 임포트한다. 필요한 기능은 자기 세대에 다시 만들거나 공유 라이브러리 승격을 개정으로 제안한다.",
    "C2": "세대 코드는 registry의 importable_by_generations 모듈만 임포트한다.",
    "C3": "동적 임포트는 정적 검사를 피한다. 정적 import로 바꾸거나 대상이 자기 세대임을 주석으로 밝힌다.",
    "C4": "구문 오류를 고친다(노트북이면 매직 줄 외의 문법 확인).",
    "D1": "한 커밋에는 한 세대(또는 공유·거버넌스 하나)만 담는다. 커밋을 나누거나 generations/cross_gen_exceptions.json에 사유와 승인을 적는다.",
    "D2": "예외 선언의 reason, approved_by, approved_on(YYYY-MM-DD), paths를 채운다.",
    "E1": "동결 세대 파일은 승인된 개정 선언(generations/revisions/Gen.N.R.md, status: approved, reason, approved_by, approved_on, files)이 있어야 바꿀 수 있다.",
    "E2": "개정 선언 머리말 형식을 _TEMPLATE.md에 맞춘다.",
    "F1": "봉인 공유 라이브러리는 승인된 개정 선언의 files에 들어 있어야 바꿀 수 있다.",
}
SEVERITY = {"C2": "warning", "C3": "warning", "C4": "warning", "B0": "warning", "D2": "warning"}


@dataclass
class Violation:
    rule: str
    severity: str
    file: str
    message: str
    fix: str


_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")


def section_owners(text, known=None):
    """조립 노트북의 코드 셀 번호 -> 그 셀이 속한 세대 소유자('# Generation N' 또는 '## Generation N' 절). 공통 절의 셀은 넣지 않는다.

    돌려주는 값은 (셀 번호 -> 세대 소유자, 레지스트리에 없는 세대 제목 [(셀 번호, 제목)]). 코드 울타리(``` 또는 ~~~) 안의 줄은
    제목으로 보지 않는다(조립기와 같은 규칙, 울타리 상태는 셀마다 처음부터). `known`이 주어지면 그 안에 없는 세대 제목은
    세대 절로 치지 않고(그 아래 셀은 공통 절 취급으로 더 엄격하게 검사) 목록에 담는다."""
    d = json.loads(text)
    cur, cur_level, out, unknown = None, 0, {}, []
    for i, c in enumerate(d.get("cells", [])):
        s = c.get("source", "")
        s = "".join(s) if isinstance(s, list) else s
        if c.get("cell_type") == "markdown":
            in_fence = False
            for line in s.splitlines():
                if _FENCE.match(line):
                    in_fence = not in_fence
                    continue
                if in_fence:
                    continue
                m = re.match(r"^(#{1,2}) Generation ([1-9][0-9]*) \(Gen\.", line)
                if m:
                    gen = f"gen{m.group(2)}"
                    if known is not None and gen not in known:
                        unknown.append((i, line.strip()))
                        cur, cur_level = None, 0
                    else:
                        cur, cur_level = gen, len(m.group(1))
                elif cur_level == 1 and re.match(r"^#\s", line):
                    cur, cur_level = None, 0
                elif cur_level != 1 and re.match(r"^##\s", line):
                    cur, cur_level = None, 0
        elif cur is not None:
            out[i] = cur
    return out, unknown


class Checker:
    def __init__(self, root: Path, staged: bool = False, rules: str = "ABCDEF", today: Optional[str] = None):
        self.root = root
        self.staged = staged
        self.rules = set(rules.upper())
        self.reg = lg.Registry.load(root)
        self.today = today or lg.today_iso()
        self.violations: List[Violation] = []
        self.source = "index" if staged else "worktree"
        self.info: Dict[str, object] = {}

    def add(self, rule: str, file: str, message: str) -> None:
        self.violations.append(Violation(rule, SEVERITY.get(rule, "error"), file, message, RULE_FIX.get(rule, "")))

    # ------------------------------------------------------------------------------------------------ 파일 목록
    def file_list(self) -> List[str]:
        files = lg.tracked_files(self.root)
        if not self.staged:
            files = files + lg.untracked_files(self.root)
            files = [p for p in files if (self.root / p).exists()]
        return sorted(set(files))

    # ------------------------------------------------------------------------------------------------ 개정 선언
    def revisions(self) -> List[lg.Revision]:
        revs = lg.load_revisions(self.root, self.source)
        for r in revs:
            if r.problems and "E" in self.rules:
                self.add("E2", r.path, "개정 선언 형식 문제: " + "; ".join(r.problems))
        return revs

    def declared(self, revs: Sequence[lg.Revision], path: str, owner: str) -> Optional[str]:
        """경로를 덮는 승인된 개정 선언 이름. 동결 세대 파일은 같은 세대의 선언이어야 한다."""
        o = self.reg.owners.get(owner)
        for r in revs:
            if not r.approved or not lg.any_match(path, r.files):
                continue
            if o is not None and o.kind == "generation" and r.generation != owner:
                continue
            return r.revision
        return None

    # ------------------------------------------------------------------------------------------------ 규칙
    def run(self) -> Dict[str, object]:
        files = self.file_list()
        owned, unowned, ambiguous = self.reg.classify(files)
        self.owned = owned
        counts = Counter(owned.values())
        self.info["ownership_counts"] = dict(sorted(counts.items()))
        self.info["unowned"] = unowned
        self.info["ambiguous"] = ambiguous
        self.info["files_in_view"] = len(files)
        if "A" in self.rules:
            for p in unowned:
                self.add("A1", p, "어느 소유자에도 속하지 않는다.")
            for p, cands in ambiguous.items():
                self.add("A2", p, f"소유자 후보가 여럿이다: {', '.join(cands)}")
        revs = self.revisions()
        if "B" in self.rules:
            self.rule_b(files, owned, revs)
        if "C" in self.rules:
            self.rule_c(files, owned)
        changes = lg.changed_files(self.root, self.staged)
        self.info["changed_files"] = len(changes)
        if "D" in self.rules:
            self.rule_d(changes)
        if "E" in self.rules or "F" in self.rules:
            self.rule_ef(changes, revs)
        errors = [v for v in self.violations if v.severity == "error"]
        return {
            "ok": not errors,
            "mode": "staged" if self.staged else "worktree",
            "root": str(self.root),
            "rules": "".join(sorted(self.rules)),
            "summary": {"errors": len(errors), "warnings": len(self.violations) - len(errors),
                        "by_rule": dict(sorted(Counter(v.rule for v in self.violations).items()))},
            "info": self.info,
            "violations": [asdict(v) for v in self.violations],
        }

    def rule_b(self, files: List[str], owned: Dict[str, str], revs) -> None:
        present = set(files)
        for oid, o in self.reg.owners.items():
            if not o.frozen:
                continue
            man = self.reg.frozen_manifest(oid)
            if not man:
                self.add("B0", oid, f"{oid}는 동결·보호 소유자인데 해시 목록이 비어 있다.")
                continue
            paths = sorted(man)
            contents = lg.read_contents(self.root, paths, self.source)
            for p in paths:
                if self.declared(revs, p, oid):
                    continue
                data = contents.get(p)
                if data is None:
                    self.add("B2", p, f"{oid} 동결 파일이 없다(삭제 또는 이동).")
                elif lg.normalized_sha256(data) != man[p]:
                    self.add("B1", p, f"{oid} 동결 해시와 다르다.")
            for p, ow in owned.items():
                if ow == oid and p not in man and p in present and not self.declared(revs, p, oid):
                    self.add("B3", p, f"{oid}(동결)에 해시 목록에 없는 파일이 있다.")

    def rule_c(self, files: List[str], owned: Dict[str, str]) -> None:
        idx = lg.module_index(files)
        gov_ok = set(self.reg.importable_governance_modules())
        targets = [p for p, ow in owned.items()
                   if self.reg.owners[ow].kind in ("generation", "assembly") and p.endswith((".py", ".ipynb"))]
        contents = lg.read_contents(self.root, targets, self.source)
        checked = 0
        dyn_ok = 0
        for p in sorted(targets):
            data = contents.get(p)
            if data is None:
                continue
            importer = owned[p]
            text = data.decode("utf-8-sig", "replace")
            units = []
            cell_owner = {}
            if p.endswith(".ipynb"):
                try:
                    units = [(f"셀 {i}", src) for i, src in lg.notebook_code(text)]
                    if self.reg.owners[importer].kind == "assembly":
                        cell_owner, unknown = section_owners(text, set(self.reg.owners))
                        for ci, title in unknown:
                            self.add("C4", p, f"셀 {ci} 레지스트리에 없는 세대 제목 '{title[:60]}'. 그 아래 셀은 공통 절로 검사한다.")
                except ValueError as e:
                    self.add("C4", p, f"노트북 JSON을 읽지 못함: {e}")
                    continue
            else:
                units = [("", text)]
            checked += 1
            for where, src in units:
                importer = cell_owner.get(int(where.split()[1]), owned[p]) if where.startswith("셀 ") else owned[p]
                try:
                    refs = lg.parse_imports(src, p)
                except SyntaxError as e:
                    self.add("C4", p, f"{where} 구문 오류로 임포트 검사를 못함: {e.msg} (줄 {e.lineno})".strip())
                    continue
                for ref in refs:
                    loc = f"{where} 줄 {ref.line}".strip()
                    if ref.kind == "dynamic":
                        hits = lg.resolve_module(ref.module, idx) if ref.module else []
                        if not hits and ref.module:
                            hits = lg.resolve_path_string(ref.module, files)
                        owners = sorted({owned.get(h, "?") for h in hits})
                        ok_owners = {importer, "shared_sealed"}
                        if ref.module and not hits:
                            dyn_ok += 1          # 문자열 인자가 프로젝트 모듈이 아니면(표준 라이브러리 등) 경고하지 않는다
                            continue
                        if owners and set(owners) <= ok_owners:
                            dyn_ok += 1          # 문자열 인자가 자기 세대·봉인 공유로 풀리면 경고하지 않는다
                            continue
                        if any(self.reg.owners.get(o) is not None and self.reg.owners[o].kind == "generation"
                               and o != importer for o in owners):
                            self.add("C1", p, f"{loc} 동적 임포트 {ref.detail}()가 다른 세대 모듈 {ref.module}({', '.join(owners)})을 가리킨다.")
                            continue
                        tgt = f" 대상 추정 {ref.module} -> {', '.join(owners) or '해석 불가'}" if ref.module else " 인자가 문자열 상수가 아님"
                        self.add("C3", p, f"{loc} 동적 임포트 {ref.detail}().{tgt}")
                        continue
                    hits = lg.resolve_module(ref.module, idx)
                    if not hits and ref.kind == "from" and ref.detail:
                        hits = lg.resolve_module(ref.detail, idx)
                    self._judge_import(p, importer, loc, ref.module, hits, owned, gov_ok, notebook=p.endswith(".ipynb"))
        self.info["import_files_checked"] = checked
        self.info["dynamic_imports_resolved_ok"] = dyn_ok

    def _judge_import(self, p, importer, loc, module, hits, owned, gov_ok, notebook=False) -> None:
        if not hits:
            return
        imp_owner = self.reg.owners[importer]
        same = [h for h in hits if owned.get(h) == importer]
        if same:
            return
        for h in hits:
            tgt = owned.get(h)
            if tgt is None:
                continue
            to = self.reg.owners[tgt]
            if imp_owner.kind == "assembly":
                # 조립기(.py)는 세대의 cells_*.py만 임포트할 수 있다. 조립 노트북의 공통 절 셀은 cells_*도 임포트하지 못한다.
                if to.kind == "generation" and (notebook or not Path(h).name.startswith("cells_")):
                    what = "세대 모듈" if notebook else "cells_*가 아닌 세대 모듈"
                    who = "조립 노트북의 공통 절 셀이" if notebook else "조립 모듈이"
                    self.add("C1", p, f"{loc} {who} {what} {module}({h}, {tgt})을 임포트한다.")
                continue
            if to.kind == "generation" and tgt != importer:
                self.add("C1", p, f"{loc} {importer} 소유 파일이 {tgt} 소유 모듈 {module}({h})을 임포트한다.")
            elif to.kind in ("governance", "assembly") and h not in gov_ok:
                self.add("C2", p, f"{loc} {importer} 소유 파일이 {to.kind} 모듈 {module}({h})을 임포트한다.")
            return

    def rule_d(self, changes: List[lg.Change]) -> None:
        excs = lg.load_cross_gen_exceptions(self.root, self.today)
        for e in excs:
            if not e.valid:
                self.add("D2", lg.EXCEPTIONS_REL, f"예외 {e.eid}: " + "; ".join(e.problems))
        valid = [e for e in excs if e.valid]
        buckets: Dict[str, List[str]] = defaultdict(list)
        for ch in changes:
            for path in [ch.path] + ([ch.orig] if ch.orig else []):
                ow = self.reg.owner_of(path)
                if ow is None:
                    continue
                o = self.reg.owners[ow]
                if not o.counts_as_bucket:
                    continue
                if any(e.covers(path) for e in valid):
                    continue
                buckets[ow].append(path)
        self.info["change_buckets"] = {k: len(v) for k, v in sorted(buckets.items())}
        if len(buckets) > 1:
            names = ", ".join(f"{k}({len(v)})" for k, v in sorted(buckets.items()))
            for k, v in sorted(buckets.items()):
                for path in v:
                    self.add("D1", path, f"변경이 여러 소유 묶음에 걸친다: {names}. 이 파일은 {k}.")

    def rule_ef(self, changes: List[lg.Change], revs) -> None:
        for ch in changes:
            for path in [ch.path] + ([ch.orig] if ch.orig else []):
                ow = self.reg.owner_of(path)
                if ow is None:
                    continue
                o = self.reg.owners[ow]
                if not o.frozen:
                    continue
                if self.declared(revs, path, ow):
                    continue
                rule = "F" if o.kind == "shared" else "E"
                if rule not in self.rules:
                    continue
                kind = {"A": "추가", "M": "수정", "D": "삭제", "R": "이동", "?": "미추적 새 파일"}.get(ch.status, ch.status)
                self.add(rule + "1", path, f"{ow}({o.data.get('revision', '보호')}) 파일 {kind}. 승인된 개정 선언이 없다.")


def format_text(rep: Dict[str, object], limit: int) -> str:
    out = []
    s = rep["summary"]
    out.append(f"세대 검사기: 모드={rep['mode']} 규칙={rep['rules']} 판정={'통과' if rep['ok'] else '위반'} "
               f"(오류 {s['errors']}, 경고 {s['warnings']})")
    info = rep["info"]
    out.append(f"  보는 파일 {info.get('files_in_view')}개, 변경 파일 {info.get('changed_files')}개")
    out.append("  소유 분포: " + ", ".join(f"{k} {v}" for k, v in info.get("ownership_counts", {}).items()))
    if info.get("change_buckets"):
        out.append("  변경 묶음: " + ", ".join(f"{k} {v}" for k, v in info["change_buckets"].items()))
    by_rule = defaultdict(list)
    for v in rep["violations"]:
        by_rule[v["rule"]].append(v)
    for rule in sorted(by_rule):
        vs = by_rule[rule]
        out.append(f"[{rule}] {vs[0]['severity']} {len(vs)}건. 고치는 법: {vs[0]['fix']}")
        for v in vs[:limit]:
            out.append(f"    {v['file']}: {v['message']}")
        if len(vs) > limit:
            out.append(f"    ... {len(vs) - limit}건 더(--limit 또는 --json)")
    return "\n".join(out)


def main(argv=None) -> int:
    lg.configure_stdout()
    ap = argparse.ArgumentParser(description="세대 격리 검사기(읽기 전용)")
    ap.add_argument("--root", default=None, help="저장소 루트(기본: 이 파일 기준)")
    ap.add_argument("--staged", action="store_true", help="인덱스(스테이징) 기준으로 검사")
    ap.add_argument("--json", action="store_true", help="JSON으로 보고")
    ap.add_argument("--rules", default="ABCDEF", help="검사할 규칙 글자(기본 ABCDEF)")
    ap.add_argument("--limit", type=int, default=20, help="규칙별로 보일 위반 수(텍스트)")
    ap.add_argument("--today", default=None, help="예외 만료 판정 날짜(시험용)")
    args = ap.parse_args(argv)
    try:
        rep = Checker(lg.find_root(args.root), args.staged, args.rules, args.today).run()
    except (lg.GovernanceError, json.JSONDecodeError) as e:
        print(f"설정 오류: {e}")
        return 2
    if args.json:
        print(json.dumps(rep, ensure_ascii=False, indent=2))
    else:
        print(format_text(rep, args.limit))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
