"""세대(Generation) 거버넌스 공용 라이브러리(표준 라이브러리만 사용, 읽기 전용).

레지스트리(`generations/registry.json`) 읽기, 경로 glob 판정, 소유자 분류, 줄바꿈 정규화 해시, git 읽기 명령,
파이썬 임포트 해석, 개정 선언(`generations/revisions/Gen.N.R.md`)과 교차 세대 예외 선언 읽기를 모은다.
이 모듈은 저장소에 아무것도 쓰지 않는다(쓰기는 `freeze_manifest.py --write`만 하고, 그것도 레지스트리 파일 하나다).
"""
from __future__ import annotations

import ast
import datetime as _dt
import hashlib
import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

REGISTRY_REL = "generations/registry.json"
EXCEPTIONS_REL = "generations/cross_gen_exceptions.json"
REVISIONS_DIR_REL = "generations/revisions"
NAMING_REL = "generations/naming.json"
HASH_SCHEME = "lf-normalized-v1"
REVISION_RE = re.compile(r"^Gen\.([1-9][0-9]*)\.(0|[1-9][0-9]*)$")
GEN_ID_RE = re.compile(r"^gen([1-9][0-9]*)$")


class GovernanceError(RuntimeError):
    """레지스트리·선언 형식 오류(종료 코드 2)."""


# ---------------------------------------------------------------------------------------------------- 경로와 glob
def norm_path(p: str) -> str:
    """저장소 상대 POSIX 경로로 정규화."""
    p = p.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


_GLOB_CACHE: Dict[str, "re.Pattern[str]"] = {}


def glob_to_regex(pattern: str) -> "re.Pattern[str]":
    """`**`(0개 이상 디렉터리), `*`(슬래시 제외), `?`, `[...]`, `{a,b}`를 지원하는 glob을 정규식으로."""
    if pattern in _GLOB_CACHE:
        return _GLOB_CACHE[pattern]
    i, out, n = 0, [], len(pattern)
    while i < n:
        c = pattern[i]
        if c == "*":
            if pattern[i:i + 3] == "**/":
                out.append("(?:.*/)?")
                i += 3
                continue
            if pattern[i:i + 2] == "**":
                out.append(".*")
                i += 2
                continue
            out.append("[^/]*")
        elif c == "?":
            out.append("[^/]")
        elif c == "[":
            j = pattern.find("]", i + 1)
            if j < 0:
                out.append(re.escape(c))
            else:
                body = pattern[i + 1:j]
                if body.startswith("!"):
                    body = "^" + body[1:]
                out.append("[" + body.replace("\\", "\\\\") + "]")
                i = j + 1
                continue
        elif c == "{":
            j = pattern.find("}", i + 1)
            if j < 0:
                out.append(re.escape(c))
            else:
                alts = pattern[i + 1:j].split(",")
                out.append("(?:" + "|".join(re.escape(a) for a in alts) + ")")
                i = j + 1
                continue
        else:
            out.append(re.escape(c))
        i += 1
    rx = re.compile("^" + "".join(out) + "$")
    _GLOB_CACHE[pattern] = rx
    return rx


def glob_match(path: str, pattern: str) -> bool:
    return bool(glob_to_regex(pattern).match(norm_path(path)))


def any_match(path: str, patterns: Iterable[str]) -> bool:
    return any(glob_match(path, p) for p in patterns)


# ---------------------------------------------------------------------------------------------------- 해시
def is_binary(data: bytes) -> bool:
    return b"\0" in data[:8192]


def normalized_sha256(data: bytes) -> str:
    """텍스트는 CRLF를 LF로 바꾼 뒤, 이진 파일은 그대로 SHA-256(`lf-normalized-v1`, autocrlf 전력 대비)."""
    if not is_binary(data):
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------------------------------- git(읽기 전용)
def git(root: Path, *args: str, check: bool = True, input_bytes: Optional[bytes] = None) -> bytes:
    """읽기 전용 git 명령만 부른다(호출하는 쪽이 책임진다). 경로 인용을 끄고 바이트를 돌려준다."""
    cmd = ["git", "-c", "core.quotepath=false", *args]
    proc = subprocess.run(cmd, cwd=str(root), input=input_bytes, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if check and proc.returncode != 0:
        raise GovernanceError(f"git {' '.join(args)} 실패: {proc.stderr.decode('utf-8', 'replace').strip()}")
    return proc.stdout


def _split_z(data: bytes) -> List[str]:
    return [x.decode("utf-8", "surrogateescape") for x in data.split(b"\0") if x]


def tracked_files(root: Path) -> List[str]:
    return [norm_path(p) for p in _split_z(git(root, "ls-files", "-z"))]


def untracked_files(root: Path) -> List[str]:
    return [norm_path(p) for p in _split_z(git(root, "ls-files", "-z", "--others", "--exclude-standard"))]


def tree_files(root: Path, rev: str = "HEAD") -> List[str]:
    return [norm_path(p) for p in _split_z(git(root, "ls-tree", "-r", "--name-only", "-z", rev))]


def rev_parse(root: Path, rev: str = "HEAD") -> str:
    return git(root, "rev-parse", rev).decode().strip()


@dataclass
class Change:
    status: str          # A, M, D, R, C, T, U, ?(미추적)
    path: str
    orig: Optional[str] = None


def changed_files(root: Path, staged: bool) -> List[Change]:
    """`--staged`면 인덱스와 HEAD의 차이, 아니면 작업 트리 전체(스테이징 여부 무관, 미추적 포함)."""
    out: List[Change] = []
    if staged:
        parts = _split_z(git(root, "diff", "--cached", "--name-status", "-z", "-M"))
        i = 0
        while i < len(parts):
            st = parts[i]
            code = st[0]
            if code in "RC":
                out.append(Change(code, norm_path(parts[i + 2]), norm_path(parts[i + 1])))
                i += 3
            else:
                out.append(Change(code, norm_path(parts[i + 1])))
                i += 2
        return out
    raw = git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    parts = raw.split(b"\0")
    i = 0
    while i < len(parts):
        rec = parts[i]
        if not rec:
            i += 1
            continue
        xy, path = rec[:2].decode(), norm_path(rec[3:].decode("utf-8", "surrogateescape"))
        if "R" in xy or "C" in xy:
            orig = norm_path(parts[i + 1].decode("utf-8", "surrogateescape"))
            out.append(Change("R", path, orig))
            i += 2
            continue
        if xy == "??":
            code = "?"
        elif "D" in xy:
            code = "D"
        elif "A" in xy:
            code = "A"
        else:
            code = "M"
        out.append(Change(code, path))
        i += 1
    return out


def read_blobs(root: Path, specs: Sequence[str]) -> Dict[str, Optional[bytes]]:
    """`git cat-file --batch`로 여러 blob(`HEAD:path`, `:path`)을 한 번에 읽는다. 없으면 None."""
    result: Dict[str, Optional[bytes]] = {}
    if not specs:
        return result
    payload = ("\n".join(specs) + "\n").encode("utf-8")
    data = git(root, "cat-file", "--batch", input_bytes=payload)
    pos = 0
    for spec in specs:
        nl = data.index(b"\n", pos)
        header = data[pos:nl].decode("utf-8", "replace")
        pos = nl + 1
        if header.endswith(" missing") or header.endswith(" ambiguous"):
            result[spec] = None
            continue
        size = int(header.split()[-1])
        result[spec] = data[pos:pos + size]
        pos += size + 1
    return result


def read_contents(root: Path, paths: Sequence[str], source: str) -> Dict[str, Optional[bytes]]:
    """source: `worktree`(파일), `index`(스테이징), 또는 커밋 이름(`HEAD` 등)."""
    if source == "worktree":
        out: Dict[str, Optional[bytes]] = {}
        for p in paths:
            fp = root / p
            out[p] = fp.read_bytes() if fp.is_file() else None
        return out
    prefix = ":" if source == "index" else f"{source}:"
    blobs = read_blobs(root, [prefix + p for p in paths])
    return {p: blobs[prefix + p] for p in paths}


# ---------------------------------------------------------------------------------------------------- 레지스트리
@dataclass
class Owner:
    oid: str
    kind: str                          # generation | shared | governance | assembly
    data: dict
    include: List[str] = field(default_factory=list)
    exclude: List[str] = field(default_factory=list)
    fallback: bool = False

    @property
    def status(self) -> str:
        return self.data.get("status", "active")

    @property
    def frozen(self) -> bool:
        """동결 세대이거나 보호 공유 라이브러리면 참."""
        return self.status == "frozen" or bool(self.data.get("protected"))

    @property
    def counts_as_bucket(self) -> bool:
        """교차 세대 변경(규칙 D)에서 하나의 묶음으로 세는가."""
        return bool(self.data.get("counts_as_bucket", self.kind in ("generation", "governance", "shared")))


class Registry:
    def __init__(self, data: dict, root: Optional[Path] = None):
        self.data = data
        self.root = root
        if data.get("schema") != "ma_slam_generation_registry_v1":
            raise GovernanceError("레지스트리 schema가 ma_slam_generation_registry_v1이 아니다.")
        self.owners: Dict[str, Owner] = {}
        for oid, od in data["owners"].items():
            inc = list(od.get("include", []))
            for key in ("notebooks", "flat_scripts", "tests", "docs_sections", "code"):
                inc += list(od.get(key, []))
            self.owners[oid] = Owner(oid, od["kind"], od, inc, list(od.get("exclude", [])), bool(od.get("fallback")))
        self.scope = list(data.get("scope", []))
        self.out_of_scope = list(data.get("out_of_scope", []))
        for oid, o in self.owners.items():
            if o.kind == "generation":
                if not GEN_ID_RE.match(oid):
                    raise GovernanceError(f"세대 id '{oid}'가 gen<N> 형식이 아니다.")
                rev = o.data.get("revision", "")
                m = REVISION_RE.match(rev)
                if not m or f"gen{m.group(1)}" != oid:
                    raise GovernanceError(f"{oid}의 revision '{rev}'가 Gen.N.R 형식이 아니거나 세대 번호가 다르다.")

    @classmethod
    def load(cls, root: Path, rel: str = REGISTRY_REL) -> "Registry":
        fp = Path(root) / rel
        if not fp.is_file():
            raise GovernanceError(f"레지스트리 파일이 없다: {fp}")
        with open(fp, encoding="utf-8") as f:
            return cls(json.load(f), Path(root))

    def generations(self) -> List[Owner]:
        return [o for o in self.owners.values() if o.kind == "generation"]

    def in_scope(self, path: str) -> bool:
        path = norm_path(path)
        if any_match(path, self.out_of_scope):
            return False
        return any_match(path, self.scope)

    def candidates(self, path: str) -> Tuple[List[str], List[str]]:
        """(일반 소유자 후보, 대체 소유자 후보)."""
        path = norm_path(path)
        normal, fb = [], []
        for oid, o in self.owners.items():
            if any_match(path, o.include) and not any_match(path, o.exclude):
                (fb if o.fallback else normal).append(oid)
        return normal, fb

    def owner_of(self, path: str) -> Optional[str]:
        """소유자 하나. 일반 후보가 둘 이상이면 None(모호), 없으면 대체 후보 하나, 그것도 없으면 None."""
        normal, fb = self.candidates(path)
        if len(normal) == 1:
            return normal[0]
        if not normal and len(fb) == 1:
            return fb[0]
        return None

    def classify(self, paths: Iterable[str]) -> Tuple[Dict[str, str], List[str], Dict[str, List[str]]]:
        """(경로→소유자, 미소유 목록, 모호 경로→후보)."""
        owned: Dict[str, str] = {}
        unowned: List[str] = []
        ambiguous: Dict[str, List[str]] = {}
        for p in paths:
            p = norm_path(p)
            normal, fb = self.candidates(p)
            if len(normal) == 1:
                owned[p] = normal[0]
            elif len(normal) > 1:
                ambiguous[p] = normal
            elif len(fb) == 1:
                owned[p] = fb[0]
            elif len(fb) > 1:
                ambiguous[p] = fb
            elif self.in_scope(p):
                unowned.append(p)
        return owned, unowned, ambiguous

    def frozen_manifest(self, oid: str) -> Dict[str, str]:
        fm = self.owners[oid].data.get("frozen_manifest") or {}
        return dict(fm.get("files", {}))

    def importable_governance_modules(self) -> List[str]:
        gov = [o for o in self.owners.values() if o.kind == "governance"]
        out: List[str] = []
        for o in gov:
            out += list(o.data.get("importable_by_generations", []))
        return out


# ---------------------------------------------------------------------------------------------------- 개정 선언과 예외
def parse_front_matter(text: str) -> dict:
    """`---`로 둘러싼 머리말의 아주 작은 부분집합(`key: value`, `key:` 다음 `  - item` 목록)."""
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    data: dict = {}
    key = None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^\s*-\s+(.*)$", line)
        if m and key is not None:
            if not isinstance(data.get(key), list):
                data[key] = []
            data[key].append(_unquote(m.group(1).strip()))
            continue
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*)$", line)
        if m:
            key = m.group(1)
            val = m.group(2).strip()
            data[key] = _unquote(val) if val else []
    return data


def _unquote(v: str) -> str:
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        return v[1:-1]
    return v


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass
class Revision:
    path: str
    revision: str
    generation: str
    status: str
    reason: str
    approved_by: str
    approved_on: str
    files: List[str]
    problems: List[str]

    @property
    def approved(self) -> bool:
        return not self.problems


def load_revisions(root: Path, source: str = "worktree") -> List[Revision]:
    """`generations/revisions/Gen.N.R.md`(밑줄로 시작하는 템플릿 제외)를 읽어 형식을 점검한다."""
    revs: List[Revision] = []
    d = Path(root) / REVISIONS_DIR_REL
    names: List[str] = []
    if source == "worktree":
        if d.is_dir():
            names = sorted(p.name for p in d.iterdir() if p.is_file())
        texts = {n: (d / n).read_text(encoding="utf-8-sig", errors="replace") for n in names}
    else:
        files = [p for p in (tracked_files(root) if source == "index" else tree_files(root, source))
                 if p.startswith(REVISIONS_DIR_REL + "/")]
        names = sorted(p.rsplit("/", 1)[1] for p in files)
        blobs = read_contents(root, [REVISIONS_DIR_REL + "/" + n for n in names], source)
        texts = {n: (blobs[REVISIONS_DIR_REL + "/" + n] or b"").decode("utf-8-sig", "replace") for n in names}
    for name in names:
        if name.startswith("_") or not name.endswith(".md"):
            continue
        fm = parse_front_matter(texts[name])
        stem = name[:-3]
        problems = []
        rev = str(fm.get("revision", ""))
        m = REVISION_RE.match(rev)
        if not m:
            problems.append("revision이 Gen.N.R 형식이 아니다")
        if rev != stem:
            problems.append(f"파일 이름({stem})과 revision({rev})이 다르다")
        gen = str(fm.get("generation", ""))
        if m and gen != f"gen{m.group(1)}":
            problems.append(f"generation({gen})이 revision의 세대 번호와 다르다")
        status = str(fm.get("status", ""))
        if status != "approved":
            problems.append(f"status가 approved가 아니다({status or '비어 있음'})")
        for k in ("reason", "approved_by"):
            if not str(fm.get(k, "")).strip() or isinstance(fm.get(k), list):
                problems.append(f"{k} 필드가 비어 있다")
        if not DATE_RE.match(str(fm.get("approved_on", ""))):
            problems.append("approved_on이 YYYY-MM-DD가 아니다")
        files = fm.get("files") if isinstance(fm.get("files"), list) else []
        if not files:
            problems.append("files 목록이 비어 있다")
        revs.append(Revision(f"{REVISIONS_DIR_REL}/{name}", rev, gen, status, str(fm.get("reason", "")),
                             str(fm.get("approved_by", "")), str(fm.get("approved_on", "")),
                             [norm_path(x) for x in files], problems))
    return revs


@dataclass
class CrossGenException:
    eid: str
    paths: List[str]
    reason: str
    approved_by: str
    approved_on: str
    expires: str
    problems: List[str]

    @property
    def valid(self) -> bool:
        return not self.problems

    def covers(self, path: str) -> bool:
        return any_match(path, self.paths)


def load_cross_gen_exceptions(root: Path, today: Optional[str] = None) -> List[CrossGenException]:
    fp = Path(root) / EXCEPTIONS_REL
    if not fp.is_file():
        return []
    data = json.loads(fp.read_text(encoding="utf-8-sig"))
    today = today or _dt.date.today().isoformat()
    out = []
    for e in data.get("exceptions", []):
        problems = []
        if not e.get("reason", "").strip():
            problems.append("reason이 비어 있다")
        if not e.get("approved_by", "").strip():
            problems.append("approved_by가 비어 있다(승인 전)")
        if not DATE_RE.match(e.get("approved_on", "") or ""):
            problems.append("approved_on이 YYYY-MM-DD가 아니다")
        exp = e.get("expires", "") or ""
        if exp and (not DATE_RE.match(exp) or exp < today):
            problems.append(f"만료되었거나 날짜 형식이 틀리다({exp})")
        if not e.get("paths"):
            problems.append("paths가 비어 있다")
        out.append(CrossGenException(e.get("id", "?"), list(e.get("paths", [])), e.get("reason", ""),
                                     e.get("approved_by", ""), e.get("approved_on", ""), exp, problems))
    return out


# ---------------------------------------------------------------------------------------------------- 임포트 해석
DYNAMIC_CALLS = {"import_module", "__import__", "exec", "run_path", "run_module", "spec_from_file_location",
                 "SourceFileLoader", "load_source"}


@dataclass
class ImportRef:
    line: int
    module: str           # 점 표기 모듈 이름(동적이면 문자열 인자, 없으면 빈 문자열)
    kind: str             # import | from | dynamic
    detail: str = ""


def _package_of(path: str) -> List[str]:
    parts = norm_path(path).split("/")
    return parts[:-1]


def parse_imports(source: str, path: str = "") -> List[ImportRef]:
    """AST로 정적 임포트와 동적 임포트 호출을 뽑는다. 구문 오류면 SyntaxError를 그대로 올린다."""
    tree = ast.parse(source)
    refs: List[ImportRef] = []
    pkg = _package_of(path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                refs.append(ImportRef(node.lineno, a.name, "import"))
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                up = pkg[:len(pkg) - (node.level - 1)] if node.level > 1 else pkg
                base = ".".join([*up, base] if base else up)
            for a in node.names:
                refs.append(ImportRef(node.lineno, f"{base}.{a.name}" if base else a.name, "from", base))
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else (fn.id if isinstance(fn, ast.Name) else "")
            if name in DYNAMIC_CALLS:
                arg = ""
                pos = 1 if name in ("spec_from_file_location", "SourceFileLoader", "load_source") else 0
                if len(node.args) > pos and isinstance(node.args[pos], ast.Constant) and \
                        isinstance(node.args[pos].value, str):
                    arg = node.args[pos].value
                elif len(node.args) > pos:
                    # ROOT / "scripts" / "x.py" 같은 경로 식: 문자열 조각을 이어 붙여 대상 추정
                    pieces = [n.value for n in ast.walk(node.args[pos])
                              if isinstance(n, ast.Constant) and isinstance(n.value, str)]
                    if pieces and pieces[-1].endswith(".py"):
                        arg = "/".join(x.strip("/") for x in pieces)
                refs.append(ImportRef(node.lineno, arg, "dynamic", name))
    return refs


def notebook_code(text: str) -> List[Tuple[int, str]]:
    """노트북 코드 셀(번호, 소스). IPython 매직(`%`, `!`)으로 시작하는 줄은 주석으로 바꾼다."""
    d = json.loads(text)
    out = []
    for i, c in enumerate(d.get("cells", [])):
        if c.get("cell_type") != "code":
            continue
        src = c.get("source", "")
        src = "".join(src) if isinstance(src, list) else src
        lines = []
        for line in src.split("\n"):
            s = line.lstrip()
            lines.append(("# " + line) if s.startswith(("%", "!")) else line)
        out.append((i, "\n".join(lines)))
    return out


def module_index(paths: Iterable[str]) -> Dict[str, List[str]]:
    """모듈 이름 → 파일 경로 목록. 점 표기 전체 이름과, `scripts/` 바로 아래·`scripts/<세대>/` 아래·루트의 파일은
    `sys.path` 주입으로 부르는 맨 이름도 함께 등록한다."""
    idx: Dict[str, List[str]] = {}

    def add(name: str, p: str) -> None:
        idx.setdefault(name, [])
        if p not in idx[name]:
            idx[name].append(p)

    for p in paths:
        p = norm_path(p)
        if not p.endswith(".py"):
            continue
        parts = p[:-3].split("/")
        if parts[-1] == "__init__":
            parts = parts[:-1]
            if not parts:
                continue
        add(".".join(parts), p)
        if len(parts) == 1:
            continue
        if parts[0] == "scripts" and (len(parts) == 2 or (len(parts) == 3 and re.match(r"^gen\d+$", parts[1]))):
            add(parts[-1], p)
    return idx


def resolve_module(name: str, idx: Dict[str, List[str]]) -> List[str]:
    """가장 긴 접두사가 맞는 모듈의 파일 목록(없으면 빈 목록)."""
    parts = name.split(".")
    for k in range(len(parts), 0, -1):
        key = ".".join(parts[:k])
        if key in idx:
            return idx[key]
    return []


def resolve_path_string(s: str, all_paths: Iterable[str]) -> List[str]:
    """동적 임포트의 문자열 인자가 경로(`scripts/x.py`)거나 점 표기일 때 대상 파일 추정."""
    s = norm_path(s)
    ps = set(all_paths)
    if s in ps:
        return [s]
    hits = [p for p in ps if s and p.endswith("/" + s)]
    return hits


def today_iso() -> str:
    return _dt.date.today().isoformat()


def find_root(start: Optional[str] = None) -> Path:
    """`--root`가 없으면 이 파일 기준 두 단계 위(프로젝트 루트)."""
    if start:
        return Path(start).resolve()
    return Path(__file__).resolve().parents[2]


def dump_json(obj, fp=None) -> str:
    s = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False)
    if fp is not None:
        fp.write(s + "\n")
    return s


def configure_stdout() -> None:
    """cp949 콘솔에서도 한국어가 깨지지 않게 표준 출력을 UTF-8로."""
    import sys
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
