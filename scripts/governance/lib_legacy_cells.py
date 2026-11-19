"""동결 세대 원본 노트북을 역할 노트북의 세대 절로 옮기는 공용 도우미(표준 라이브러리만, 개정 Gen.2.1).

세대 절 모듈 ``scripts/gen<N>/cells_<역할>.py``가 임포트한다(레지스트리 ``importable_by_generations`` 등록은 의장이 한다). 하는 일:

1. **원본 읽기와 해시 확인**: 원본 노트북은 조립 때 읽기만 하고(바이트 단위로 바꾸지 않는다) 해시(``lf-normalized-v1``)가 모듈이 고정한
   값과 같은지, 같은 값이 ``generations/registry.json``의 동결 해시 목록과도 같은지 확인한다. 다르면 조립을 멈춘다(``LegacyHashMismatch``).
2. **셀 변환**: 마크다운은 제목 수준만 한 단계 내리고(``# ``은 굵은 한 줄) 태그 ``legacy_original_text``를 단다. 코드 셀은 원본 코드를
   **한 글자도 바꾸지 않고** 앞에 머리 주석 3줄(N4)과 잠금 앞머리를 붙인다. 앞머리는 스위치가 꺼져 있으면 아무 일도 하지 않고(원본
   코드는 실행 게이트가 빈 줄로 바꾼다, ``lib_notebook_guard``), 켜졌어도 잠금과 확인 문구가 맞아야 원본 코드가 실행된다.
3. **전제 셀**: 한 원본을 여러 역할로 나눌 때 뒤 구간이 쓰는 이름을 앞쪽 셀이 정의하면 그 셀(설정, 환경, 임포트)을 구간 앞에
   같은 변환으로 넣는다(``ast`` 정적 분석, 최소 집합).
4. **저장된 출력 꺼내기와 보기**: 원본이 저장해 둔 출력(그림, 표, 글)을 ``outputs/gen<N>/<역할>/legacy_<이름>/``에 결정적으로 꺼내 보관하고
   (``extract_outputs``), 보기 셀이 ``lib_results.access_result``로 불러와 보인다(``show_stored_outputs``).

세대 번호와 개정은 매개변수다(Generation 1 절도 같은 도우미를 쓴다). 문서: docs/governance/NOTEBOOK_STANDARD.md 6, 8절,
RESULTS_SCHEMA.md 7절.
"""
from __future__ import annotations

import ast
import base64
import builtins
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Sequence, Tuple

try:                                              # 패키지(scripts.governance)로 불러올 때와 이름만으로 불러올 때(시험, 린터) 모두 동작한다
    from . import lib_notebook_guard as guard     # type: ignore
    from . import lib_results as results          # type: ignore
except ImportError:                               # pragma: no cover
    import lib_notebook_guard as guard            # type: ignore
    import lib_results as results                 # type: ignore

HASH_SCHEME = "lf-normalized-v1"
INDEX_SCHEMA = "ma_slam_legacy_outputs_v1"
REGISTRY_REL = "generations/registry.json"
TAG_TEXT = "legacy_original_text"                 # 원문 보존 마크다운 셀(이름 린터가 문장 규칙에서 제외한다)
TAG_CODE = "legacy_original_code"                 # 원본 코드를 담은 코드 셀
TAG_PREREQ = "legacy_prerequisite"                # 전제 셀(다른 구간에서 정의한 이름을 위해 앞에 옮긴 셀)
TAG_SRC = "legacy_src:"                           # ``legacy_src:<원본 번호>:<셀 번호>``: 역할 노트북 셀과 원본 셀의 대응
TAG_SHA = "legacy_sha:"                           # ``legacy_sha:<셀 소스 sha256의 앞 16자리>``: 이름 린터가 이 해시가 현재 셀 소스와 같을 때만 문장 규칙에서 제외한다(X10-04)
LIGHT = "nbcheck:light"
HEAD = ("# 이 셀이 하는 일: ", "# 바꿔도 되는 값: ", "# 실행 시간 대략: ")
# 결과 폴더 이름은 ``lib_results.role_dir_name`` 한 곳에서 정한다(``aux``는 Windows 예약 장치 이름이라 ``auxiliary``, X9-02. 두 곳에 따로 적으면 어긋난다, X10-12).
REVISION_RE = re.compile(r"^Gen\.([1-9][0-9]*)\.(0|[1-9][0-9]*)$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*?)[ \t]*$")
TITLE_NUMBER_RE = re.compile(r"^[0-9]+\.[ \t]+")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
EM_DASH_RE = re.compile(r"\s*" + chr(0x2014) + r"\s*")
IPY_NAMES = frozenset({"get_ipython", "display", "In", "Out", "_", "__", "___", "_i", "_ii", "_iii", "_ih", "_oh", "_dh", "exit", "quit",
                       "__file__", "__name__", "__doc__", "__builtins__"})
BUILTIN_NAMES = frozenset(dir(builtins)) | IPY_NAMES


class LegacyCellsError(RuntimeError):
    """원본 읽기, 셀 변환, 출력 보관에서 계속할 수 없는 오류(메시지에 고치는 방법)."""


class LegacyHashMismatch(LegacyCellsError):
    """원본 노트북의 해시가 모듈이 고정한 값 또는 레지스트리의 동결 해시와 다르다."""


# ================================================================================================ 해시와 원본 읽기
def normalized_sha256(data: bytes) -> str:
    """``lf-normalized-v1``: 텍스트는 CRLF를 LF로 바꾼 뒤, 이진 파일은 그대로 SHA-256(lib_governance와 같은 규칙)."""
    if b"\0" not in data[:8192]:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def cell_source(cell: Dict[str, Any]) -> str:
    s = cell.get("source", "")
    return "".join(s) if isinstance(s, list) else s


@dataclass(frozen=True)
class OriginalPin:
    """절 모듈이 고정하는 원본: 번호 키(``"06"``), 저장소 루트 기준 상대 경로, ``lf-normalized-v1`` SHA-256."""

    key: str
    rel: str
    sha256: str

    @property
    def stem(self) -> str:
        return Path(self.rel).stem


@dataclass
class Original:
    pin: OriginalPin
    sha256: str
    cells: List[Dict[str, Any]]            # {"index", "cell_type", "source", "outputs"}

    def code_indexes(self) -> List[int]:
        return [c["index"] for c in self.cells if c["cell_type"] == "code"]


def registry_pin(root: Path, owner: str, rel: str) -> Optional[str]:
    """레지스트리의 소유자 동결 해시 목록에서 ``rel``의 해시(없으면 None)."""
    try:
        reg = json.loads((Path(root) / REGISTRY_REL).read_text(encoding="utf-8"))
        return ((reg["owners"][owner].get("frozen_manifest") or {}).get("files") or {}).get(rel)
    except (OSError, ValueError, KeyError):
        return None


def registry_revision(root: Path, owner: str) -> str:
    """레지스트리의 세대 개정 표기(``Gen.2.1`` 등). 조립기와 같은 값을 읽는다."""
    try:
        rev = str(json.loads((Path(root) / REGISTRY_REL).read_text(encoding="utf-8"))["owners"][owner]["revision"])
    except (OSError, ValueError, KeyError) as e:
        raise LegacyCellsError(f"{REGISTRY_REL}에서 {owner}의 개정을 읽지 못했다: {e}") from e
    if not REVISION_RE.match(rev):
        raise LegacyCellsError(f"{owner}의 개정 {rev!r}이 Gen.N.R 형식이 아니다.")
    return rev


#: 읽기 캐시: (원본 절대 경로, 수정 시각 ns, 크기) -> (``lf-normalized-v1`` 해시, 셀 목록). 한 절 모듈이 아니라 역할마다 같은 원본(01은 23 MB)을
#: 여러 절 모듈이 읽으므로 한 프로세스 안에서는 한 번만 읽고 파싱한다. 해시 확인(고정 값과 레지스트리)은 캐시에서 꺼낼 때도 매번 한다.
_ORIGINAL_CACHE: Dict[Tuple[str, int, int], Tuple[str, List[Dict[str, Any]]]] = {}


def clear_original_cache() -> None:
    _ORIGINAL_CACHE.clear()


def _pin_mismatch(pin: OriginalPin, got: str) -> LegacyHashMismatch:
    return LegacyHashMismatch(f"{pin.rel}의 해시({HASH_SCHEME})가 모듈이 고정한 값과 다르다: 실제 {got}, 고정 {pin.sha256}. 동결 원본이 바뀌었다. "
                              "원본을 되돌리거나 승인된 개정에서 모듈의 해시를 갱신한다.")


def _read_original(path: Path, pin: OriginalPin) -> Tuple[str, List[Dict[str, Any]]]:
    """(해시, 셀 목록): 경로와 수정 시각과 크기가 같으면 캐시에서, 아니면 읽어서 해시를 계산하고(고정 값과 다르면 파싱하기 전에 멈춘다) 파싱한다."""
    try:
        st = path.stat()
        key = (str(path.resolve()), st.st_mtime_ns, st.st_size)
    except OSError as e:
        raise LegacyCellsError(f"원본 노트북을 읽지 못했다: {pin.rel}: {e}") from e
    hit = _ORIGINAL_CACHE.get(key)
    if hit is not None:
        return hit
    try:
        data = path.read_bytes()
    except OSError as e:
        raise LegacyCellsError(f"원본 노트북을 읽지 못했다: {pin.rel}: {e}") from e
    got = normalized_sha256(data)
    if got != pin.sha256:
        raise _pin_mismatch(pin, got)
    try:
        nb = json.loads(data.decode("utf-8-sig"))
    except ValueError as e:
        raise LegacyCellsError(f"{pin.rel}가 노트북 JSON이 아니다: {e}") from e
    cells = [{"index": i, "cell_type": c.get("cell_type", ""), "source": cell_source(c), "outputs": list(c.get("outputs") or [])}
             for i, c in enumerate(nb.get("cells", []))]
    _ORIGINAL_CACHE[key] = (got, cells)
    return got, cells


def load_original(root: Path, pin: OriginalPin, *, owner: Optional[str] = "gen2") -> Original:
    """원본 노트북을 읽는다(읽기만). 해시가 ``pin.sha256``과 다르면, 또는 ``owner``가 주어졌는데 레지스트리의 동결 해시와 다르면 LegacyHashMismatch.

    같은 파일(경로, 수정 시각, 크기)은 프로세스 안에서 한 번만 읽는다(``_ORIGINAL_CACHE``). 해시 확인은 캐시에서 꺼낼 때도 한다."""
    got, cells = _read_original(Path(root) / pin.rel, pin)
    if got != pin.sha256:
        raise _pin_mismatch(pin, got)
    if owner:
        frozen = registry_pin(root, owner, pin.rel)
        if frozen is None:
            raise LegacyHashMismatch(f"{REGISTRY_REL}의 {owner} 동결 해시 목록에 {pin.rel}이 없어 확인하지 못했다.")
        if frozen != pin.sha256:
            raise LegacyHashMismatch(f"{pin.rel}: 모듈이 고정한 해시 {pin.sha256}이 레지스트리 동결 해시 {frozen}과 다르다.")
    return Original(pin=pin, sha256=got, cells=[dict(c) for c in cells])


def normalize_ranges(ranges: Sequence[Sequence[int]], n_cells: int) -> List[Tuple[int, int]]:
    """구간 목록(``(처음, 끝)``, 끝 포함)을 검사한다: 정수, 범위 안, 오름차순, 겹치지 않음."""
    out: List[Tuple[int, int]] = []
    last = -1
    for r in ranges:
        if len(r) != 2 or not all(isinstance(x, int) and not isinstance(x, bool) for x in r):
            raise LegacyCellsError(f"구간은 (처음, 끝) 두 정수여야 한다: {r!r}")
        a, b = int(r[0]), int(r[1])
        if not (0 <= a <= b < n_cells):
            raise LegacyCellsError(f"구간 {a}~{b}이 원본 셀 범위 0~{n_cells - 1}을 벗어난다.")
        if a <= last:
            raise LegacyCellsError(f"구간이 겹치거나 오름차순이 아니다: {a}~{b}")
        out.append((a, b))
        last = b
    if not out:
        raise LegacyCellsError("구간이 비어 있다.")
    return out


def indexes_in(ranges: Sequence[Tuple[int, int]]) -> List[int]:
    return [i for a, b in ranges for i in range(a, b + 1)]


def in_ranges(index: int, ranges: Optional[Sequence[Sequence[int]]]) -> bool:
    return ranges is None or any(a <= index <= b for a, b in ranges)


# ================================================================================================ 마크다운 변환
def demote_markdown(source: str, nb_key: str) -> str:
    """제목 수준을 한 단계 내린다(코드 울타리 안의 줄은 그대로).

    ``# 제목``은 ``**원본 노트북 06: 제목**``(제목 앞의 ``06. `` 같은 번호는 뗀다. 원본 파일 번호는 앞에 이미 적혀 있다),
    ``## ``는 ``### ``, ``### ``는 ``#### ``, ``#### ``는 ``##### ``, ``##### ``와 ``###### ``는 ``######``. 제목이 아닌 줄은 한 글자도 바꾸지 않는다.
    """
    out: List[str] = []
    fenced = False
    for line in source.split("\n"):
        if FENCE_RE.match(line):
            fenced = not fenced
            out.append(line)
            continue
        m = None if fenced else HEADING_RE.match(line)
        if not m:
            out.append(line)
            continue
        level, title = len(m.group(1)), m.group(2)
        if level == 1:
            out.append(f"**원본 노트북 {nb_key}: {TITLE_NUMBER_RE.sub('', title, count=1)}**")
        else:
            out.append("#" * min(level + 1, 6) + " " + title)
    return "\n".join(out)


def legacy_tags(nb_key: str, index: int, *extra: str) -> List[str]:
    return [*extra, f"{TAG_SRC}{nb_key}:{index}"]


def source_digest(source: str) -> str:
    """셀 소스(UTF-8)의 sha256 앞 16자리. 원문 보존 마크다운 셀의 ``legacy_sha:<해시>`` 태그 값이고, 이름 린터가 같은 식으로 다시 계산해 본다."""
    return hashlib.sha256(source.encode("utf-8")).hexdigest()[:16]


def convert_markdown(cell: Dict[str, Any], nb_key: str) -> Dict[str, Any]:
    """원본 마크다운 셀을 제목 수준만 내려 옮긴다. 태그: 원문 보존(``legacy_original_text``), 변환된 소스의 해시(``legacy_sha:``), 대응(``legacy_src:``).
    이름 린터는 앞의 두 태그가 모두 있고 해시가 **현재** 셀 소스와 같을 때만 문장 규칙에서 제외한다(손으로 고친 셀과 태그만 붙인 셀은 제외되지 않는다)."""
    source = demote_markdown(cell["source"], nb_key)
    return {"cell_type": "markdown", "id": f"nb{nb_key}-c{cell['index']:03d}", "source": source,
            "tags": legacy_tags(nb_key, cell["index"], TAG_TEXT, f"{TAG_SHA}{source_digest(source)}")}


# ================================================================================================ 코드 변환
SWITCH_LINE_RE = re.compile(r"^((?:RUN|START|WATCH|SAVE)_[A-Z0-9_]+)\s*=\s*(.+?)\s*(?:#.*)?$", re.M)   # lint_notebooks N6과 같은 식


def needs_embedding(source: str) -> Optional[str]:
    """앞머리를 그대로 붙일 수 없는 원본 코드의 이유(없으면 None): 첫 줄이 ``%%``(셀 매직), ``from __future__``,
    줄 맨 앞에서 스위치 기본값을 참(또는 거짓이 아닌 불리언 리터럴)으로 둔 줄(노트북 표준 N6이 막는다)."""
    first = next((ln for ln in source.splitlines() if ln.strip()), "")
    if first.lstrip().startswith("%%"):
        return "셀 매직(%%)으로 시작한다"
    if re.search(r"^from\s+__future__\s+import\b", source, re.M):
        return "from __future__ 줄이 있어 앞에 다른 문장을 둘 수 없다"
    for m in SWITCH_LINE_RE.finditer(source):
        if m.group(2).strip() == "True":
            return f"스위치 {m.group(1)}의 기본값이 True라서 노트북 표준(N6)이 줄 맨 앞의 원본 줄을 허용하지 않는다"
    return None


def head_comments(what: str, change: str, duration: str) -> str:
    return f"{HEAD[0]}{what}\n{HEAD[1]}{change}\n{HEAD[2]}{duration}\n"


def lock_prologue(generation: int, revision: str) -> str:
    """셀 앞머리의 잠금 부분(머리 주석 뒤). 스위치가 꺼져 있으면 아무 일도 하지 않고, 켜졌으면 잠금과 확인 문구를 본다."""
    g = int(generation)
    return (
        "from scripts.governance.lib_notebook_guard import require_legacy_gate, require_legacy_unlock\n"
        "\n"
        f"LEGACY_LOCK = True                                                 # 동결 세대 잠금. 절 첫 셀의 GEN{g}_UNLOCKED로 푼다\n"
        f"LEGACY_LOCK = LEGACY_LOCK and not globals().get(\"GEN{g}_UNLOCKED\", False)\n"
        "require_legacy_gate()                                              # 절 첫 셀이 건 실행 게이트가 없으면 원본 코드보다 먼저 멈춘다\n"
        f"if globals().get(\"RUN_GEN{g}_SECTION\", False):\n"
        f"    require_legacy_unlock(\"{revision}\", LEGACY_LOCK, globals().get(\"GEN{g}_CONFIRM\", \"\"), \"GEN{g}_CONFIRM\")   # 잠금이 남았거나 문구가 틀리면 LegacyLocked\n"
    )


def _embedded_body(source: str) -> str:
    """원본 코드를 줄마다 문자열 리터럴로 싣고 ``run_cell``로 실행하는 본문(앞머리를 붙일 수 없는 셀 전용)."""
    lines = source.splitlines(keepends=True)
    if not lines:
        literal = "LEGACY_ORIGINAL_SOURCE = \"\"\n"
    else:
        literal = "LEGACY_ORIGINAL_SOURCE = (\n" + "".join(f"    {ln!r}\n" for ln in lines) + ")\n"
    return literal + "get_ipython().run_cell(LEGACY_ORIGINAL_SOURCE, store_history=False).raise_error()\n"


def convert_code(cell: Dict[str, Any], nb_key: str, generation: int, revision: str, *, prerequisite: bool = False) -> Dict[str, Any]:
    """원본 코드 셀을 역할 노트북 셀로 바꾼다. 원본 코드는 표지 줄 아래에 **그대로**(들여쓰기 없이) 놓는다.

    앞머리를 붙일 수 없는 셀(``needs_embedding``)만 원본 코드를 문자열 리터럴로 싣는다(몇 개인지 보고서가 센다)."""
    idx = cell["index"]
    src = cell["source"]
    official = f"Generation {generation}"
    role_note = ("전제 셀로서 이 절의 뒤쪽 원본 셀이 쓰는 이름을 정의한다" if prerequisite else "원본 코드")
    why = needs_embedding(src)
    what = (f"원본 노트북 {nb_key} 셀 {idx}의 코드(동결 세대 {official}, {role_note}). 절 첫 셀의 스위치가 꺼져 있으면 "
            "아래 원본 코드는 실행되지 않고 이 셀은 아무 일도 하지 않는다.")
    if why:
        what += f" 원본 코드를 줄마다 문자열로 싣고 실행한다(이유: {why})."
    head = head_comments(what, "없음(원본 코드의 설정 변수는 아래 원본 코드 안에 있다)", "스위치 꺼짐 0초, 켜면 원본과 같다")
    body = _embedded_body(src) if why else src
    full = head + lock_prologue(generation, revision) + guard.legacy_marker(generation) + "\n" + body
    extra = [LIGHT, TAG_CODE] + ([TAG_PREREQ] if prerequisite else [])
    cid = f"nb{nb_key}-c{idx:03d}" + ("-pre" if prerequisite else "")
    return {"cell_type": "code", "id": cid, "source": full, "tags": legacy_tags(nb_key, idx, *extra), "embedded": bool(why)}


def original_code_of(source: str, generation: int = 2) -> Optional[str]:
    """변환된 코드 셀에서 원본 코드를 되돌린다(충실도 검사용). 문자열로 실은 셀은 리터럴을 풀어 돌려준다. 표지가 없으면 None."""
    parts = guard.split_legacy_cell(source, generation)
    if parts is None:
        return None
    body = parts[1]
    if body.startswith("LEGACY_ORIGINAL_SOURCE = "):
        tree = ast.parse(body)
        for node in tree.body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "LEGACY_ORIGINAL_SOURCE" for t in node.targets):
                return ast.literal_eval(node.value)
        return None
    return body


# ================================================================================================ 전제 셀(정적 분석)
@dataclass
class CellNames:
    """한 코드 셀의 이름: 모듈 수준 정의(실행 순서 번호), 모듈 수준 흐름의 사용, 함수·람다 몸체의 자유 이름(늦은 바인딩)."""

    defs: Dict[str, int] = field(default_factory=dict)            # 이름 -> 처음 정의한 순서 번호
    all_defs: List[str] = field(default_factory=list)
    uses: List[Tuple[str, int]] = field(default_factory=list)     # (이름, 순서 번호)
    deferred: set = field(default_factory=set)
    star: bool = False


def _bound_in(nodes: Iterable[ast.AST], local: set) -> set:
    """식 목록 안에서 지역으로 묶이는 이름(매개변수, 대입, 임포트, 정의, 내포 변수)."""
    loc = set(local)
    for st in nodes:
        for n in ast.walk(st):
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                loc.add(n.id)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                loc.add(n.name)
            elif isinstance(n, ast.arg):
                loc.add(n.arg)
            elif isinstance(n, ast.Import):
                loc.update((a.asname or a.name.split(".")[0]) for a in n.names)
            elif isinstance(n, ast.ImportFrom):
                loc.update((a.asname or a.name) for a in n.names if a.name != "*")
            elif isinstance(n, ast.ExceptHandler) and n.name:
                loc.add(n.name)
            elif isinstance(n, (ast.MatchAs, ast.MatchStar)) and getattr(n, "name", None):
                loc.add(n.name)
    return loc


def _free_names(nodes: Sequence[ast.AST], local: set, declared_global: frozenset = frozenset()) -> set:
    """``nodes`` 안에서 사용하지만 지역에서 묶이지 않은 이름(중첩 함수와 내포 안의 사용 포함)."""
    loc = {n for n in _bound_in(nodes, local) if n not in declared_global}
    return {n.id for st in nodes for n in ast.walk(st) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in loc}


def _arg_names(a: ast.arguments) -> set:
    out = [*a.posonlyargs, *a.args, *a.kwonlyargs]
    if a.vararg:
        out.append(a.vararg)
    if a.kwarg:
        out.append(a.kwarg)
    return {x.arg for x in out}


class _Scan(ast.NodeVisitor):
    def __init__(self) -> None:
        self.names = CellNames()
        self.seq = 0

    def _tick(self) -> int:
        self.seq += 1
        return self.seq

    def _define(self, name: str) -> None:
        n = self._tick()
        self.names.defs.setdefault(name, n)
        self.names.all_defs.append(name)

    def _use(self, name: str) -> None:
        self.names.uses.append((name, self._tick()))

    # 이름
    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            self._use(node.id)
        elif isinstance(node.ctx, ast.Del):
            self._use(node.id)
        else:
            self._define(node.id)

    # 값을 먼저 평가하고 나서 대상을 묶는다
    def visit_Assign(self, node: ast.Assign) -> None:
        self.visit(node.value)
        for t in node.targets:
            self.visit(t)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self.visit(node.value)
            self.visit(node.target)
        elif not isinstance(node.target, ast.Name):
            self.visit(node.target)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self.visit(node.value)
        if isinstance(node.target, ast.Name):
            self._use(node.target.id)
            self._define(node.target.id)
        else:
            self.visit(node.target)

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self.visit(node.value)
        self.visit(node.target)

    def visit_For(self, node: ast.For) -> None:
        self.visit(node.iter)
        self.visit(node.target)
        for st in [*node.body, *node.orelse]:
            self.visit(st)

    visit_AsyncFor = visit_For

    def visit_Import(self, node: ast.Import) -> None:
        for a in node.names:
            self._define(a.asname or a.name.split(".")[0])

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for a in node.names:
            if a.name == "*":
                self.names.star = True
            else:
                self._define(a.asname or a.name)

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        if node.type is not None:
            self.visit(node.type)
        if node.name:
            self._define(node.name)
        for st in node.body:
            self.visit(st)

    def visit_MatchAs(self, node: ast.MatchAs) -> None:
        if node.pattern is not None:
            self.visit(node.pattern)
        if node.name:
            self._define(node.name)

    def visit_MatchStar(self, node: ast.MatchStar) -> None:
        if node.name:
            self._define(node.name)

    # 범위가 따로 있는 구문
    def _function(self, node) -> None:
        for d in node.decorator_list:
            self.visit(d)
        for dflt in [*node.args.defaults, *[d for d in node.args.kw_defaults if d is not None]]:
            self.visit(dflt)
        self._define(node.name)
        declared = frozenset(n for st in ast.walk(node) if isinstance(st, ast.Global) for n in st.names)
        self.names.deferred |= _free_names(node.body, _arg_names(node.args), declared)
        for st in ast.walk(node):                      # global 선언으로 모듈 수준에 묶는 이름은 정의로 본다
            if isinstance(st, ast.Name) and isinstance(st.ctx, ast.Store) and st.id in declared:
                self._define(st.id)

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function

    def visit_Lambda(self, node: ast.Lambda) -> None:
        for dflt in [*node.args.defaults, *[d for d in node.args.kw_defaults if d is not None]]:
            self.visit(dflt)
        self.names.deferred |= _free_names([ast.Expr(value=node.body)], _arg_names(node.args))

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for d in [*node.decorator_list, *node.bases, *[k.value for k in node.keywords]]:
            self.visit(d)
        self._define(node.name)
        for n in _free_names(node.body, set()):         # 클래스 몸체는 바로 실행된다
            self._use(n)

    def _comprehension(self, node, elts: Sequence[ast.AST]) -> None:
        local = set()
        for g in node.generators:
            local |= {n.id for n in ast.walk(g.target) if isinstance(n, ast.Name)}
        self.visit(node.generators[0].iter)             # 첫 반복 대상은 바깥 범위에서 평가한다
        rest = [g.iter for g in node.generators[1:]] + [c for g in node.generators for c in g.ifs] + list(elts)
        for n in _free_names([ast.Expr(value=e) for e in rest], local):
            self._use(n)

    def visit_ListComp(self, node) -> None:
        self._comprehension(node, [node.elt])

    visit_SetComp = visit_ListComp
    visit_GeneratorExp = visit_ListComp

    def visit_DictComp(self, node) -> None:
        self._comprehension(node, [node.key, node.value])


def scan_cell(source: str) -> CellNames:
    """코드 셀의 모듈 수준 이름 정보. IPython 매직 줄(``%``, ``!``)은 주석으로 보고 구문 오류는 SyntaxError를 그대로 올린다."""
    lines = [("# " + ln) if ln.lstrip().startswith(("%", "!")) else ln for ln in source.split("\n")]
    scan = _Scan()
    for st in ast.parse("\n".join(lines)).body:
        scan.visit(st)
    return scan.names


@dataclass
class PrereqReport:
    cells: List[int] = field(default_factory=list)                    # 전제 셀 번호(오름차순)
    reasons: Dict[int, List[str]] = field(default_factory=dict)       # 전제 셀 -> 그 셀이 정의해 쓰이는 이름
    unresolved: List[Tuple[str, int]] = field(default_factory=list)   # (이름, 처음 쓴 셀): 앞쪽 어디에서도 정의를 찾지 못함
    later_redefined: Dict[str, List[int]] = field(default_factory=dict)   # 이름 -> 고른 정의 뒤에 다시 정의한 셀(가져오지 않음)
    star_imports: List[int] = field(default_factory=list)
    syntax_errors: List[int] = field(default_factory=list)


def _external_needs(indexes: Sequence[int], names: Dict[int, CellNames]) -> Dict[str, int]:
    """``indexes``(실행 순서)가 밖에서 가져와야 하는 이름 -> 처음 쓴 셀. 내부에서 먼저 정의하면 필요 없고, 함수·람다 몸체의 사용은
    구간 안 어디에서든 정의되면 채워진다(늦은 바인딩)."""
    defined: set = set()
    everywhere = {n for i in indexes if i in names for n in names[i].all_defs}
    needs: Dict[str, int] = {}
    for i in indexes:
        cn = names.get(i)
        if cn is None:
            continue
        for name, seq in cn.uses:
            if name in BUILTIN_NAMES or name in defined:
                continue
            if name in cn.defs and cn.defs[name] < seq:
                continue
            needs.setdefault(name, i)
        for name in cn.deferred:
            if name in BUILTIN_NAMES or name in defined or name in everywhere:
                continue
            needs.setdefault(name, i)
        defined |= set(cn.all_defs)
    return needs


def analyze_prerequisites(cells: Sequence[Dict[str, Any]], targets: Sequence[int]) -> PrereqReport:
    """``targets``(원본 셀 번호)의 코드 셀이 구간 밖에서 가져와야 하는 이름을 앞쪽 셀에서 찾아 전제 셀의 최소 집합을 구한다.

    규칙: 이름마다 구간 앞의 **가장 이른 정의 셀**을 고르고(설정, 환경, 임포트 셀. 나중에 같은 이름을 다시 정의하는 셀은 그림을 그리는
    분석 셀인 경우가 많아 가져오지 않고 ``later_redefined``에 알린다), 그 셀이 다시 쓰는 이름도 그 셀 앞에서 같은 규칙으로 찾는다.
    정의만 정적으로 본다: 대입, 임포트, 함수·클래스 정의, ``for``·``with`` 대상, ``global`` 대입. ``x[k] = v``나 ``x.append(v)`` 같은
    내용 변경, ``globals()[...]``, ``exec``, 별표 임포트로 생기는 이름은 찾지 못한다(``unresolved``와 ``star_imports``로 알린다)."""
    rep = PrereqReport()
    names: Dict[int, CellNames] = {}
    for c in cells:
        if c["cell_type"] != "code":
            continue
        try:
            names[c["index"]] = scan_cell(c["source"])
        except SyntaxError:
            rep.syntax_errors.append(c["index"])
    first = min(targets)
    code_targets = sorted(i for i in targets if i in names)
    rep.star_imports = sorted(i for i, cn in names.items() if cn.star and i < first)
    definers: Dict[str, List[int]] = {}
    for i in sorted(names):
        for n in names[i].defs:
            definers.setdefault(n, []).append(i)
    chosen: Dict[int, set] = {}
    pending: List[Tuple[Sequence[int], int]] = [(code_targets, first)]
    seen_cells: set = set()
    while pending:
        group, limit = pending.pop()
        for name, user in sorted(_external_needs(group, names).items(), key=lambda kv: (kv[1], kv[0])):
            cands = [j for j in definers.get(name, []) if j < limit and j not in code_targets]
            if not cands:
                if (name, user) not in rep.unresolved:
                    rep.unresolved.append((name, user))
                continue
            pick = cands[0]
            chosen.setdefault(pick, set()).add(name)
            if len(cands) > 1:
                rep.later_redefined[name] = cands[1:]
            if pick not in seen_cells:
                seen_cells.add(pick)
                pending.append(([pick], pick))
    rep.cells = sorted(chosen)
    rep.reasons = {i: sorted(v) for i, v in sorted(chosen.items())}
    rep.unresolved.sort(key=lambda t: (t[1], t[0]))
    return rep


# ================================================================================================ 저장된 출력 꺼내기
DISPLAY_PRIORITY = ("image/png", "image/jpeg", "image/gif", "image/svg+xml", "text/html", "text/markdown", "text/latex", "application/json", "text/plain")
MIME_EXT = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/svg+xml": "svg", "text/html": "html", "text/markdown": "md",
            "text/latex": "tex", "application/json": "json", "text/plain": "txt"}
BINARY_MIMES = frozenset({"image/png", "image/jpeg", "image/gif"})


def _text_of(value: Any) -> str:
    return "".join(value) if isinstance(value, list) else str(value)


def _output_files(out: Dict[str, Any]) -> Tuple[bytes, str, Dict[str, Any]]:
    """출력 한 항목의 (파일 바이트, 확장자, 색인 메모). 대표 표시 형식 하나만 보관하고 나머지 표현의 이름은 ``also``에 적는다."""
    kind = out.get("output_type", "")
    if kind == "stream":
        return _text_of(out.get("text", "")).encode("utf-8"), "txt", {"kind": "stream", "name": out.get("name", "stdout"), "mime": "text/plain",
                                                                       "viewable": True}
    if kind == "error":
        blob = {"ename": out.get("ename", ""), "evalue": out.get("evalue", ""), "traceback": [str(t) for t in out.get("traceback", [])]}
        return (json.dumps(blob, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8"), "json", \
            {"kind": "error", "mime": "application/vnd.jupyter.error+json", "viewable": True}
    data = out.get("data") or {}
    # ``text/plain``은 어떤 풍부한 표현에나 딸린 자리 표시 글자(``<IPython.core.display.Image object>``, ``IntSlider(value=1)``)다. 처리할 수 있는 풍부한 표현이
    # 있으면 그것을 보관하고, 처리하지 못하는 표현(``application/vnd.*``, javascript 등)만 있는데 자리 표시 글자로 바꿔 보관하면 그림이나 위젯이 사라진 줄 모르게 된다
    # (X10-10). 그 경우는 원본 데이터를 그대로 json으로 보관하고 보기에서 파일 이름과 MIME 이름을 적은 "표시 형식 없음"으로 알린다.
    rich = [m for m in DISPLAY_PRIORITY if m != "text/plain" and m in data]
    unhandled = sorted(m for m in data if m not in DISPLAY_PRIORITY)
    pick = rich[0] if rich else ("text/plain" if "text/plain" in data and not unhandled else None)
    if pick is not None:
        value = data[pick]
        if pick in BINARY_MIMES:
            raw = base64.b64decode(_text_of(value))
        elif pick == "application/json":
            raw = (json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")
        else:
            raw = _text_of(value).encode("utf-8")
        return raw, MIME_EXT[pick], {"kind": kind, "mime": pick, "viewable": True, "also": sorted(m for m in data if m != pick)}
    raw = (json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")
    return raw, "json", {"kind": kind or "unknown", "mime": ",".join(sorted(data)) or "unknown", "viewable": False}


def extract_outputs(source_path: Any, dest_dir: Any, *, expected_sha256: Optional[str] = None,
                    cells: Optional[Sequence[Sequence[int]]] = None) -> Dict[str, Any]:
    """원본 노트북의 저장된 출력을 ``dest_dir``에 결정적으로(시각, 난수 없음) 쓰고 ``index.json``을 함께 쓴다.

    파일 이름 ``cell_<셀 번호 3자리>_<순번>.<확장자>``(``png``, ``html``, ``md``, ``txt``, ``json``). 같은 원본이면 몇 번을 꺼내도 파일 바이트까지 같다.
    ``cells``는 꺼낼 원본 셀 구간 목록(``(처음, 끝)``, 끝 포함, 없으면 전체), ``expected_sha256``을 주면 원본 해시를 확인한다.
    ``dest_dir``에 이미 파일이 있으면 덮어쓰지 않고 FileExistsError(없으면 만든다). 반환값은 쓴 색인(사전)이다."""
    src = Path(source_path)
    try:
        data = src.read_bytes()
    except OSError as e:
        raise LegacyCellsError(f"원본 노트북을 읽지 못했다: {src}: {e}") from e
    sha = normalized_sha256(data)
    if expected_sha256 is not None and sha != expected_sha256:
        raise LegacyHashMismatch(f"{src.name}의 해시({HASH_SCHEME})가 기대한 값과 다르다: 실제 {sha}, 기대 {expected_sha256}. 원본이 바뀌었으면 꺼내지 않는다.")
    nb = json.loads(data.decode("utf-8-sig"))
    ranges = normalize_ranges(cells, len(nb.get("cells", []))) if cells is not None else None
    dest = Path(dest_dir)
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(f"보관 폴더가 비어 있지 않다(덮어쓰지 않는다): {dest}")
    made_dirs: List[Path] = []                       # 이 호출이 새로 만든 폴더(위에서 아래로). 실패하면 이 호출이 만든 것만 지운다(X10-13)
    probe = dest
    while not probe.exists() and probe.parent != probe:
        made_dirs.insert(0, probe)
        probe = probe.parent
    written: List[Path] = []
    try:
        dest.mkdir(parents=True, exist_ok=True)
        index: Dict[str, Any] = {"schema": INDEX_SCHEMA, "source": src.name, "source_sha256": sha, "hash_scheme": HASH_SCHEME,
                                 "ranges": [list(r) for r in ranges] if ranges else None, "cells": {}, "cells_with_outputs": 0, "items": 0}
        for i, c in enumerate(nb.get("cells", [])):
            if c.get("cell_type") != "code" or not in_ranges(i, ranges):
                continue
            entries = []
            for seq, out in enumerate(c.get("outputs") or [], 1):
                try:
                    raw, ext, meta = _output_files(out)
                except Exception as e:
                    raise LegacyCellsError(f"{src.name}의 셀 {i} 출력 {seq}을 보관 형식으로 바꾸지 못했다: {type(e).__name__}: {e}") from e
                name = f"cell_{i:03d}_{seq}.{ext}"
                written.append(dest / name)
                (dest / name).write_bytes(raw)
                entries.append({"file": name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(), **meta})
            if entries:
                index["cells"][str(i)] = entries
                index["cells_with_outputs"] += 1
                index["items"] += len(entries)
        written.append(dest / "index.json")
        (dest / "index.json").write_bytes((json.dumps(index, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8"))
    except BaseException:
        for fp in written:
            try:
                fp.unlink()
            except OSError:
                pass
        for d in reversed(made_dirs):
            try:
                d.rmdir()
            except OSError:
                break
        raise
    return index


def read_stored_outputs(folder: Any) -> Dict[str, Any]:
    """``access_result``의 ``read``: 보관 폴더의 ``index.json``을 읽는다. 돌려주는 사전의 ``root``는 폴더 경로다."""
    root = Path(folder)
    fp = root / "index.json"
    try:
        index = json.loads(fp.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise LegacyCellsError(f"보관 폴더에 읽을 수 있는 index.json이 없다({root}): {e}. 폴더를 지우고 SAVE 스위치로 다시 꺼낸다.") from e
    if index.get("schema") != INDEX_SCHEMA:
        raise LegacyCellsError(f"{fp}의 형식({index.get('schema')!r})이 {INDEX_SCHEMA}가 아니다.")
    return {"root": root, "index": index}


def stored_file_path(root: Any, name: Any) -> Path:
    """색인 항목의 ``file``을 보관 폴더 안의 경로로 바꾼다. 구분자 없는 이름 하나여야 하고(절대 경로, ``..``, 하위 폴더 불가) ``resolve()``한 경로가
    보관 폴더 아래여야 한다(링크가 밖을 가리켜도 거부). 어긋나면 LegacyCellsError(변조한 색인이 폴더 밖 파일을 읽게 하지 않는다, X10-06)."""
    if not isinstance(name, str) or not name or name in (".", "..") or "\x00" in name or re.search(r"[\\/:]", name) or name != name.strip():
        raise LegacyCellsError(f"색인의 파일 이름 {name!r}이 구분자 없는 이름 하나가 아니다(보관 폴더 밖을 가리킬 수 있어 읽지 않는다).")
    if name != name.rstrip(" .") or name.split(".")[0].upper() in results._RESERVED_NAMES:
        # CON, NUL, LPT1 같은 Windows 장치 이름은 확장자가 붙어도 장치로 열려 읽기가 멈춘다(X11-03). lib_results.access_result와 같은 규칙
        raise LegacyCellsError(f"색인의 파일 이름 {name!r}이 Windows 예약 장치 이름이거나 끝에 공백이나 점이 있다. 읽지 않는다.")
    base = Path(root).resolve()
    target = (Path(root) / name).resolve()
    if target.parent != base:
        raise LegacyCellsError(f"색인의 파일 {name!r}이 보관 폴더 밖을 가리킨다(링크를 따라가면 {target}). 읽지 않는다.")
    return target


def verify_stored_outputs(folder: Any) -> List[str]:
    """색인에 적힌 파일 크기와 해시가 실제 파일과 같은지 확인한다(문제 목록, 비어 있으면 일치). 폴더 밖을 가리키는 파일 이름은 읽지 않고 문제로 적는다."""
    stored = read_stored_outputs(folder)
    problems: List[str] = []
    listed = {"index.json"}
    for cell, entries in stored["index"]["cells"].items():
        for e in entries:
            name = e.get("file") if isinstance(e, dict) else None
            try:
                fp = stored_file_path(stored["root"], name)
            except LegacyCellsError as err:
                problems.append(f"셀 {cell}: {err}")
                continue
            listed.add(name)
            if not fp.is_file():
                problems.append(f"셀 {cell}: {name}이 없다")
                continue
            raw = fp.read_bytes()
            if len(raw) != e.get("bytes") or hashlib.sha256(raw).hexdigest() != e.get("sha256"):
                problems.append(f"셀 {cell}: {name}의 크기나 해시가 색인과 다르다")
    extra = sorted(p.name for p in stored["root"].iterdir() if p.name not in listed)
    problems += [f"색인에 없는 파일: {n}" for n in extra]
    return problems


# ================================================================================================ 저장된 출력 보기
def render_item(root: Path, entry: Dict[str, Any]) -> Tuple[str, Any]:
    """보관된 출력 한 항목을 (표시 종류, 내용)으로: ``image``(png, jpeg, gif 파일 경로), ``svg``, ``markdown``, ``html``, ``text``.
    표시 형식이 없으면 보관 파일 이름과 MIME 이름을 적은 ``text`` 안내로 알린다(자리 표시 글자로 바꾸지 않는다). 색인의 파일 이름이 보관 폴더 밖을 가리키면
    LegacyCellsError(``stored_file_path``)."""
    fp = stored_file_path(root, entry.get("file"))
    mime = entry.get("mime", "")
    if not entry.get("viewable", True):
        return "text", f"[표시 형식 없음: {mime}] 원본 데이터는 {fp.name}에 있다."
    if mime in BINARY_MIMES:
        return "image", fp
    text = fp.read_text(encoding="utf-8")
    if entry.get("kind") == "error":
        blob = json.loads(text)
        tb = ANSI_RE.sub("", "\n".join(blob.get("traceback", [])))
        return "text", f"[저장된 오류 출력] {blob.get('ename', '')}: {blob.get('evalue', '')}\n{tb}".rstrip()
    if mime == "text/markdown":
        return "markdown", text
    if mime == "image/svg+xml":
        return "svg", text
    if mime == "text/html":
        return "html", text
    return "text", text


def _emit_default(kind: str, payload: Any) -> None:
    from IPython.display import HTML, SVG, Image, Markdown, display
    if kind == "image":
        display(Image(filename=str(payload)))               # png, jpeg, gif(움직이는 그림도 그대로 재생된다)
    elif kind == "svg":
        display(SVG(data=payload))
    elif kind == "markdown":
        display(Markdown(payload))
    elif kind == "html":
        display(HTML(payload))
    else:
        print(payload)


def part_items(index: Dict[str, Any], first: int, last: int) -> List[Tuple[int, int, Dict[str, Any]]]:
    """원본 셀 ``first~last``의 보관 출력 항목을 (셀 번호, 순번, 항목) 순서로."""
    rows = []
    for cell in sorted(int(k) for k in index.get("cells", {})):
        if first <= cell <= last:
            rows.extend((cell, n, e) for n, e in enumerate(index["cells"][str(cell)], 1))
    return rows


def show_stored_outputs(stored: Dict[str, Any], *, parts: Sequence[Tuple[str, int, int]], part: int = 1, max_items: int = 20,
                        emit: Optional[Callable[[str, Any], None]] = None, expected_sha256: Optional[str] = None) -> List[str]:
    """보관된 출력을 소절 단위로 보인다. ``parts``는 (소절 이름, 처음 셀, 끝 셀), ``part``는 1부터 센 소절 번호(0이면 목록만),
    ``max_items``는 한 번에 보일 출력 수 상한(1 이상. 더 작은 값은 1로 본다). 돌려주는 값은 보인 항목의 파일 이름 목록이다(시험용).

    ``expected_sha256``을 주면 색인의 ``source_sha256``(보관본을 꺼낸 원본의 해시)이 같을 때만 보인다. 다르면 안내만 하고 아무것도 보이지 않는다
    (다른 판의 원본에서 꺼낸 폴더를 이 절의 결과로 착각하지 않게 한다, X10-14)."""
    emit = emit or _emit_default
    index, root = stored["index"], stored["root"]
    if expected_sha256 is not None and index.get("source_sha256") != expected_sha256:
        emit("markdown", f"보관 폴더의 원본 해시({str(index.get('source_sha256'))[:16]}...)가 이 절이 고정한 원본의 해시({expected_sha256[:16]}...)와 달라 보이지 않는다. "
                         "보관 폴더를 지우고 SAVE 스위치로 이 절의 원본에서 다시 꺼낸다.")
        return []
    try:
        max_items = int(max_items)
    except (TypeError, ValueError):
        max_items = 20
    if max_items < 1:
        emit("markdown", f"VIEW_MAX_ITEMS는 1 이상이어야 해서 1로 본다(지금 {max_items}).")
        max_items = 1
    lines = ["| 번호 | 소절 | 원본 셀 | 보관된 출력 |", "| ---: | :--- | :--- | ---: |"]
    for n, (title, a, b) in enumerate(parts, 1):
        lines.append(f"| {n} | {title} | {a}~{b} | {len(part_items(index, a, b))} |")
    emit("markdown", "\n".join(lines))
    if part == 0:
        return []
    if not (1 <= part <= len(parts)):
        emit("markdown", f"VIEW_PART는 0부터 {len(parts)} 사이의 번호여야 한다(지금 {part}).")
        return []
    title, a, b = parts[part - 1]
    rows = part_items(index, a, b)
    if not rows:
        emit("markdown", f"**소절 {part}: {title}**(원본 셀 {a}~{b}): 이 구간에는 저장된 출력이 없다(원본 노트북이 이 구간을 실행한 기록이 없다).")
        return []
    emit("markdown", f"**소절 {part}: {title}**(원본 셀 {a}~{b}): 보관된 출력 {len(rows)}개")
    shown: List[str] = []
    for cell, n, entry in rows[:max_items]:
        emit("markdown", f"원본 셀 {cell}의 출력 {n}/{len(index['cells'][str(cell)])}")
        try:
            kind, payload = render_item(root, entry)
        except LegacyCellsError as err:                      # 변조된 색인 항목은 읽지 않고 알린다. 나머지 항목은 계속 보인다
            emit("text", f"[읽지 않음] {err}")
            continue
        emit(kind, payload)
        shown.append(entry["file"])
    if len(rows) > max_items:
        emit("markdown", f"나머지 {len(rows) - max_items}개는 VIEW_MAX_ITEMS를 늘려서 본다.")
    return shown


# ================================================================================================ 절 만들기
@dataclass
class PartSpec:
    """절의 한 부분: 원본 노트북 하나의 셀 구간(들)."""

    key: str                                   # 원본 번호 키(``"06"``)
    ranges: Sequence[Tuple[int, int]]          # 원본 셀 구간(끝 포함)
    title: str                                 # 소절 이름(우리가 쓴 한국어 한 줄)
    intro: str                                 # 소절 머리 설명(우리가 쓴 한국어 문단)


@dataclass
class SectionSpec:
    generation: int
    revision: str
    role: str                                  # setup, train, ...
    root: Path
    pins: Dict[str, OriginalPin]
    parts: List[PartSpec]
    intro: str                                 # 절 머리말에 더할 역할별 설명(우리가 쓴 한국어)
    owner: str = ""                            # 레지스트리 소유자 이름(기본 ``gen<N>``)


@dataclass
class Assembled:
    cells: List[Dict[str, Any]]
    report: Dict[str, Any]


def results_folder(role: str) -> str:
    """역할의 결과 폴더 이름(``outputs/gen<N>/<여기>/``). 대부분 역할 이름이고 ``aux``만 ``auxiliary``다(``lib_results.role_dir_name``과 같은 값)."""
    return results.role_dir_name(role)


def legacy_results_rel(generation: int, role: str, pin: OriginalPin) -> str:
    """보관 폴더의 프로젝트 루트 기준 상대 경로(끝에 ``/``): ``outputs/gen<N>/<역할 폴더>/legacy_<원본 이름>/``."""
    return f"outputs/gen{int(generation)}/{results_folder(role)}/legacy_{pin.stem}/"


def _fmt_ranges(ranges: Sequence[Tuple[int, int]]) -> str:
    return ", ".join(f"{a}" if a == b else f"{a}~{b}" for a, b in ranges)


def part_viewer_parts(original: Original, ranges: Sequence[Tuple[int, int]]) -> List[Tuple[str, int, int]]:
    """보기 셀의 소절 목록: 구간 안의 원본 ``## `` 제목(없으면 구간 전체)을 경계로 나눈다. (제목, 처음 셀, 끝 셀)."""
    heads: List[Tuple[int, str]] = []
    for a, b in ranges:
        for c in original.cells[a:b + 1]:
            if c["cell_type"] != "markdown":
                continue
            fenced = False
            for line in c["source"].split("\n"):
                if FENCE_RE.match(line):
                    fenced = not fenced
                elif not fenced:
                    m = re.match(r"^##[ \t]+(.*?)[ \t]*$", line)
                    if m:
                        # 소절 이름은 우리가 쓰는 글(보기 셀의 소절 표)이라 원문 제목의 줄표(U+2014)는 쌍점으로 바꾼다. 원문 마크다운 셀은 바꾸지 않는다.
                        heads.append((c["index"], EM_DASH_RE.sub(": ", m.group(1))))
                        break
    out: List[Tuple[str, int, int]] = []
    flat = indexes_in(ranges)
    first, last = flat[0], flat[-1]
    if not heads or heads[0][0] > first:
        heads.insert(0, (first, "절 앞부분"))
    for n, (start, title) in enumerate(heads):
        end = (heads[n + 1][0] - 1) if n + 1 < len(heads) else last
        out.append((title, start, end))
    return out


def control_cell_source(generation: int, revision: str) -> str:
    g = int(generation)
    phrase = guard.confirm_phrase(revision)
    return (
        head_comments(f"Generation {g} 절의 스위치와 잠금 변수를 정하고 원본 코드 셀의 실행 게이트를 건다(기본은 모두 꺼짐이라 아래 원본 셀은 아무 일도 하지 않는다).",
                      f"RUN_GEN{g}_SECTION, GEN{g}_UNLOCKED, GEN{g}_CONFIRM, SAVE_GEN{g}_OUTPUTS, GEN{g}_RESULTS_BASE", "1초 미만")
        + "from scripts.governance.lib_notebook_guard import install_legacy_gate, require_legacy_unlock\n"
        "\n"
        f"RUN_GEN{g}_SECTION = False          # True로 바꾸면 이 절의 원본 코드 셀이 실행된다(아래 잠금 해제와 확인 문구도 필요하다)\n"
        f"GEN{g}_UNLOCKED = False             # 동결 세대 잠금 해제. 실행하려면 True로 바꾼다\n"
        f"GEN{g}_CONFIRM = \"\"                 # 실행하려면 \"{phrase}\"을 그대로 적는다\n"
        f"SAVE_GEN{g}_OUTPUTS = False         # True로 바꾸면 보관된 출력이 없을 때만 원본 노트북에서 꺼내 outputs/gen{g}/에 저장한다\n"
        f"GEN{g}_RESULTS_BASE = None          # 보관 출력을 다른 폴더에서 찾으려면 폴더를 적는다(None이면 프로젝트 루트 기준 outputs/gen{g}/)\n"
        "\n"
        "LEGACY_LOCK = True                  # 동결 세대 잠금의 코드 기본값. 실제로는 아래에서 GEN" f"{g}_UNLOCKED가 푼다\n"
        "install_legacy_gate()               # 스위치가 꺼진 동안 원본 코드 셀의 원본 부분을 실행하지 않게 하는 실행 게이트\n"
        f"if RUN_GEN{g}_SECTION:\n"
        f"    require_legacy_unlock(\"{revision}\", LEGACY_LOCK and not GEN{g}_UNLOCKED, GEN{g}_CONFIRM, \"GEN{g}_CONFIRM\")   # 잠금이 남았거나 문구가 틀리면 LegacyLocked\n"
        "    print(\"켜짐: 이 절의 원본 코드 셀이 실행된다. 학습, 평가, 캠페인 셀은 원본 코드가 하던 일을 그대로 한다.\")\n"
        "else:\n"
        "    print(\"꺼짐: 이 절의 원본 코드 셀은 아무 일도 하지 않는다. 저장된 결과는 이 절 끝의 '저장된 결과 보기' 셀에서 본다.\")\n"
    )


def viewer_cell_source(spec: SectionSpec, pin: OriginalPin, ranges: Sequence[Tuple[int, int]], parts: Sequence[Tuple[str, int, int]]) -> str:
    g = spec.generation
    rel = legacy_results_rel(g, spec.role, pin)
    plist = "".join(f"    ({t!r}, {a}, {b}),\n" for t, a, b in parts)
    return (
        head_comments(f"저장된 결과 보기. {rel}에 보관된 원본 노트북 {pin.key}(셀 {_fmt_ranges(ranges)})의 저장된 출력(그림, 표, 글)을 소절별로 보인다(계산하지 않음).",
                      f"VIEW_PART(보일 소절 번호, 0이면 목록만), VIEW_MAX_ITEMS(한 번에 보일 출력 수). 보관된 출력이 없을 때 꺼내 저장하려면 절 첫 셀에서 SAVE_GEN{g}_OUTPUTS를 켠다",
                      "1~3초(파일 읽기만, 처음 꺼내 저장하면 수 초)")
        + "from pathlib import Path as _view_Path\n"
        "\n"
        "from IPython.display import Markdown as _view_Markdown, display as _view_display\n"
        "\n"
        "from scripts.governance import lib_legacy_cells as _view_llc\n"
        "from scripts.governance.lib_results import access_result as _view_access_result\n"
        "\n"
        "VIEW_PART = 1                     # 아래 소절 목록의 번호(0이면 목록만)\n"
        "VIEW_MAX_ITEMS = 20               # 한 번에 보일 출력 수 상한(1 이상)\n"
        f"VIEW_REL = \"{rel}\"\n"
        f"VIEW_SOURCE = \"{pin.rel}\"\n"
        f"VIEW_SOURCE_SHA256 = \"{pin.sha256}\"\n"
        f"VIEW_CELLS = {[tuple(r) for r in ranges]!r}\n"
        "VIEW_PARTS = [\n" + plist + "]\n"
        "\n"
        "# 세대 절은 한 커널의 이름 공간을 공유한다. 원본 코드가 쓸 만한 이름(state, stored, Path, display 등)을 덮어쓰지 않도록 임시 이름은 모두 _view_로 시작한다.\n"
        f"_view_base = _view_Path(globals().get(\"GEN{g}_RESULTS_BASE\") or ROOT)\n"
        "_view_stored, _view_state = _view_access_result(\n"
        f"    _view_base, VIEW_REL, run=bool(globals().get(\"SAVE_GEN{g}_OUTPUTS\", False)),\n"
        "    produce=lambda dest: _view_llc.extract_outputs(ROOT / VIEW_SOURCE, dest, expected_sha256=VIEW_SOURCE_SHA256, cells=VIEW_CELLS),\n"
        "    read=_view_llc.read_stored_outputs, label=\"보관된 원본 출력\")\n"
        "if _view_stored is None:\n"
        f"    _view_display(_view_Markdown(_view_state.message + \" 절 첫 셀에서 SAVE_GEN{g}_OUTPUTS = True로 바꾸고 이 셀을 다시 실행하면 원본 노트북(해시 확인 뒤)에서 꺼내 저장한다.\"))\n"
        "else:\n"
        "    _view_llc.show_stored_outputs(_view_stored, parts=VIEW_PARTS, part=VIEW_PART, max_items=VIEW_MAX_ITEMS, expected_sha256=VIEW_SOURCE_SHA256)\n"
    )


def josa_eun(number: int) -> str:
    """숫자 뒤의 주제 조사: 일, 삼, 육, 칠, 팔, 십(받침 있음)은 ``은``, 이, 사, 오, 구는 ``는``(숫자 읽는 소리의 끝 글자 기준, 끝자리 수만 본다)."""
    return "은" if int(number) % 10 in (0, 1, 3, 6, 7, 8) else "는"


def section_intro_text(spec: SectionSpec, originals: Dict[str, Original]) -> str:
    g = spec.generation
    rows = ["| 소절 | 원본 노트북 | 원본 셀 | 내용 |", "| :--- | :--- | :--- | :--- |"]
    for p in spec.parts:
        pin = spec.pins[p.key]
        rows.append(f"| {p.title} | `{pin.rel}` | {_fmt_ranges(p.ranges)} | {p.intro.splitlines()[0]} |")
    pins = "\n".join(f"- 원본 노트북 {pin.key}(`{pin.rel}`): `{HASH_SCHEME}` SHA-256 `{pin.sha256}`" for pin in spec.pins.values())
    phrase = guard.confirm_phrase(spec.revision)
    alias_note = (f" 역할 폴더 이름은 `{results_folder(spec.role)}`이다(`{spec.role}`는 Windows 예약 장치 이름이라 폴더로 만들 수 없다)."
                  if results_folder(spec.role) != spec.role else "")
    return f"""\
### 이 절의 구성과 실행 방법

{spec.intro}

{chr(10).join(rows)}

이 절의 셀은 조립 때 원본 노트북을 읽어 만든다(원본이 단일 출처이고 이 파일은 조립 산출물이다). 원본 노트북은 바꾸지 않으며 조립기는 아래 해시와
`generations/registry.json`의 동결 해시가 같은지 확인한 뒤에만 셀을 만든다. 원본 마크다운은 제목 수준만 한 단계 내렸고(원문 보존 셀 태그
`{TAG_TEXT}`), 원본 코드 셀은 글자 하나 바꾸지 않았다.

{pins}

### 동결 세대 잠금

Generation {g}{josa_eun(g)} 동결 세대다. 이 절의 원본 코드 셀은 **기본으로 아무 일도 하지 않는다**(오류도 아니다). 아래 절 제어 셀의 변수로 켠다.

| 변수 | 기본값 | 뜻 |
| :--- | :--- | :--- |
| `RUN_GEN{g}_SECTION` | `False` | 켜면 원본 코드 셀이 실행된다. 꺼져 있는 동안 원본 코드 부분은 실행 게이트가 실행하지 않는다 |
| `GEN{g}_UNLOCKED` | `False` | 동결 세대 잠금 해제 |
| `GEN{g}_CONFIRM` | `""` | 확인 문구. `"{phrase}"`을 그대로 적어야 한다 |
| `SAVE_GEN{g}_OUTPUTS` | `False` | 켜면 보관된 출력이 없을 때만 원본에서 꺼내 `outputs/gen{g}/`에 저장한다 |
| `GEN{g}_RESULTS_BASE` | `None` | 보관 출력을 찾는 폴더의 뿌리(기본은 프로젝트 루트) |

원본 코드를 실제로 다시 실행하려면 `RUN_GEN{g}_SECTION = True`, `GEN{g}_UNLOCKED = True`, `GEN{g}_CONFIRM = "{phrase}"`로 바꾸고 제어 셀을 실행한 뒤 원하는
셀만 실행한다. 잠금이 남았거나 문구가 틀리면 `LegacyLocked`로 멈춘다. 원본 코드 안의 변수 값은 원본 그대로이다. 원본이 꺼 둔 스위치는 꺼진 채, 켜 둔 값은 켜진 채로
실행되므로 학습, 평가, 캠페인을 시작하는 셀은 원본 코드의 자체 스위치를 확인한 뒤 실행한다(각 소절 설명에 알려진 예를 적었다).

### 원본 결과의 보관

원본 노트북이 실행하면서 저장해 둔 출력(그림, 표, 글)은 버리지 않고 `outputs/gen{g}/{results_folder(spec.role)}/legacy_<원본 이름>/`에 파일로 꺼내 둔다. 이 절 끝의
'저장된 결과 보기' 셀이 그 폴더를 프로젝트 루트 기준 상대 경로로 읽어 소절별로 보이며, 폴더가 없으면 안내만 한다.{alias_note}
"""


def later_redefined_note(prereq: "PrereqReport", nb_key: str) -> str:
    """전제 셀 분석이 가장 이른 정의를 골라 가져오지 않은 나중 재정의를 노트북 안에 알리는 문단(없으면 빈 글). 이름마다 가져온 셀과 다시 정의하는 원본 셀
    번호를 적는다. 가져온 값이 원본을 위에서 아래로 실행했을 때의 값과 다를 수 있다(X10-08)."""
    if not prereq.later_redefined:
        return ""
    picked = {n: i for i, names in prereq.reasons.items() for n in names}
    rows = []
    for name in sorted(prereq.later_redefined):
        later = ", ".join(str(c) for c in prereq.later_redefined[name])
        rows.append(f"`{name}`(셀 {picked.get(name, '?')}에서 가져옴, 원본 셀 {later}이 다시 정의한다)")
    return (f"**나중 재정의.** 원본 노트북 {nb_key}에서 아래 이름은 위 전제 셀 뒤에서 다시 정의된다. 이 조립은 가장 이른 정의 셀만 가져오므로 이 이름의 값이 "
            f"원본을 위에서 아래로 실행했을 때의 값과 다를 수 있다. 값이 중요한 실행 전에는 다시 정의하는 원본 셀의 값을 확인한다(그 셀은 다른 역할 노트북에 있을 수 있다): "
            f"{', '.join(rows)}.")


def assemble_section(spec: SectionSpec) -> Assembled:
    """절 하나의 셀 목록(조립기가 받는 ``cells()`` 형식)과 보고 자료(대응표, 전제 셀, 셀 수)."""
    if not spec.owner:
        spec.owner = f"gen{spec.generation}"
    originals = {key: load_original(spec.root, pin, owner=spec.owner) for key, pin in spec.pins.items()}
    cells: List[Dict[str, Any]] = [
        {"cell_type": "markdown", "id": "intro", "source": section_intro_text(spec, originals), "tags": []},
        {"cell_type": "markdown", "id": "control-md",
         "source": f"### 절 제어 셀\n\n아래 셀이 `RUN_GEN{spec.generation}_SECTION`, `GEN{spec.generation}_UNLOCKED`, `GEN{spec.generation}_CONFIRM`, `SAVE_GEN{spec.generation}_OUTPUTS`를 정하고 "
                   "원본 코드 셀의 실행 게이트를 건다. 이 절의 다른 코드 셀보다 먼저 실행한다(위에서 아래로 차례로 실행하면 된다).", "tags": []},
        {"cell_type": "code", "id": "control", "source": control_cell_source(spec.generation, spec.revision), "tags": [LIGHT]},
        {"cell_type": "markdown", "id": "control-read",
         "source": "**결과를 읽는 법.** '꺼짐'이 보이면 이 절의 원본 코드 셀은 실행되지 않는다(기본 상태). '켜짐'이 보이면 아래 원본 코드 셀이 원본과 같이 실행된다. "
                   "`LegacyLocked` 오류는 잠금이 남았거나 확인 문구가 틀렸다는 뜻이다. 이 셀은 파일을 쓰지 않는다.", "tags": []},
    ]
    report: Dict[str, Any] = {"role": spec.role, "generation": spec.generation, "revision": spec.revision, "parts": [],
                              "counts": {"markdown": 0, "code": 0, "embedded": 0, "prerequisite": 0}}
    viewers: List[Dict[str, Any]] = []
    for p in spec.parts:
        orig = originals[p.key]
        pin = orig.pin
        ranges = normalize_ranges(p.ranges, len(orig.cells))
        flat = indexes_in(ranges)
        prereq = analyze_prerequisites(orig.cells, flat)
        slug = f"{p.key}-{ranges[0][0]:03d}-{ranges[-1][1]:03d}"
        cells.append({"cell_type": "markdown", "id": f"part-{slug}",
                      "source": f"### 원본 노트북 {p.key}의 셀 {_fmt_ranges(ranges)}: {p.title}\n\n{p.intro}", "tags": []})
        if prereq.cells:
            listing = ", ".join(f"{i}(" + ", ".join(f"`{n}`" for n in prereq.reasons[i][:6]) + (" 등" if len(prereq.reasons[i]) > 6 else "") + ")" for i in prereq.cells)
            note = (f"**전제 셀.** 아래 코드 셀 {len(prereq.cells)}개는 원본 노트북 {p.key}의 앞쪽 셀을 그대로 옮긴 것이다. 이 소절의 원본 셀이 쓰는 이름을 정의하므로 "
                    f"먼저 실행해야 한다(원본 셀 번호와 정의하는 이름: {listing}).")
            late = later_redefined_note(prereq, p.key)
            if late:
                note += "\n\n" + late
            cells.append({"cell_type": "markdown", "id": f"pre-md-{slug}", "source": note, "tags": []})
            for i in prereq.cells:
                cc = convert_code(orig.cells[i], p.key, spec.generation, spec.revision, prerequisite=True)
                report["counts"]["prerequisite"] += 1
                report["counts"]["embedded"] += int(cc["embedded"])
                cells.append(cc)
        for i in flat:
            c = orig.cells[i]
            if c["cell_type"] == "markdown":
                cells.append(convert_markdown(c, p.key))
                report["counts"]["markdown"] += 1
            elif c["cell_type"] == "code":
                cc = convert_code(c, p.key, spec.generation, spec.revision)
                report["counts"]["code"] += 1
                report["counts"]["embedded"] += int(cc["embedded"])
                cells.append(cc)
            else:                                                       # 원본 노트북에는 없지만 raw 셀이 있으면 조립하지 않고 알린다
                raise LegacyCellsError(f"원본 노트북 {p.key} 셀 {i}의 종류 {c['cell_type']!r}를 변환할 수 없다.")
        vparts = part_viewer_parts(orig, ranges)
        viewers += [
            {"cell_type": "markdown", "id": f"view-md-{slug}",
             "source": f"### 저장된 결과 보기: 원본 노트북 {p.key}의 셀 {_fmt_ranges(ranges)}\n\n이 셀은 계산하지 않고 원본 노트북 {p.key}에 저장되어 있던 출력만 읽는다. 보관 폴더는 "
                       f"`{legacy_results_rel(spec.generation, spec.role, pin)}`이고, 없으면 안내만 한다. 소절은 `VIEW_PART`로 고른다.", "tags": []},
            {"cell_type": "code", "id": f"view-{slug}", "source": viewer_cell_source(spec, pin, ranges, vparts), "tags": [LIGHT]},
            {"cell_type": "markdown", "id": f"view-read-{slug}",
             "source": "**결과를 읽는 법.** 위 표는 소절 번호와 보관된 출력 수이고, 아래에 고른 소절의 출력이 원본 셀 순서로 나온다. '저장된 결과가 없다'가 보이면 절 첫 셀에서 "
                       f"`SAVE_GEN{spec.generation}_OUTPUTS = True`로 바꾸고 이 셀을 다시 실행한다(원본 해시를 확인한 뒤 꺼내 저장하며 이미 있는 폴더는 덮어쓰지 않는다). "
                       "원본이 그 구간을 실행하지 않았으면 '저장된 출력이 없다'고 알린다. 이 셀은 계산하지 않는다.", "tags": []},
        ]
        report["parts"].append({"key": p.key, "file": pin.rel, "sha256": pin.sha256, "ranges": [list(r) for r in ranges], "cells": flat,
                                "prerequisites": {"cells": prereq.cells, "reasons": prereq.reasons, "unresolved": [list(u) for u in prereq.unresolved],
                                                  "later_redefined": prereq.later_redefined, "star_imports": prereq.star_imports,
                                                  "syntax_errors": prereq.syntax_errors},
                                "view_parts": [list(v) for v in vparts], "view_rel": legacy_results_rel(spec.generation, spec.role, pin)})
    cells += viewers
    ids = [c["id"] for c in cells]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise LegacyCellsError(f"{spec.role}: 셀 id가 겹친다: {dup}")
    for c in cells:
        c.pop("embedded", None)
    return Assembled(cells=cells, report=report)
