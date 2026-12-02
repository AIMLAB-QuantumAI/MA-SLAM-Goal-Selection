"""역할 노트북 조립 라이브러리: 세대별 절 모듈 읽기, 헤더와 공통 절 만들기, 절 합치기, 결정적 ``nbformat`` 쓰기.

규칙 문서: docs/governance/NOTEBOOK_STANDARD.md(헤더 N2, 절 N3, 머리 주석 N4, 결과를 읽는 법 N5, 스위치 N6, 커널 N8, 출력 비움 N9,
저장된 결과 보기 N10), docs/governance/NAMING.md, generations/registry.json의 ``assembly`` 항목.

**조립기는 각 세대의 ``scripts/gen<N>/cells_<역할>.py``만 읽는다**(``import_policy=cells_only``). 세대의 그 밖의 모듈은 임포트하지 않는다.
절 모듈은 ``importlib``로 경로를 주어 불러온다(``load_section_module``, 세대 격리 검사기의 C3 경고 한 건이 이 호출에서 나온다).

절 모듈 인터페이스::

    SECTION = {"generation": 3, "title": "...", "inputs": [...], "outputs": [...], "prerequisites": [...], "duration": "...",
               "origin": {"number": 10, "file": "10_gen2_experiment_design.ipynb"}}    # origin은 선택
    def cells() -> list:    # [{"cell_type": "markdown"|"code", "id": "<id>", "source": "<문자열>", "tags": [...]}, ...]

세대 개정 번호(``Gen.3.3`` 등)는 모듈에 적지 않고 ``generations/registry.json``의 ``owners.gen<N>.revision``에서 읽는다.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:                                     # 스크립트로 실행할 때(같은 폴더)와 모듈로 불러올 때 모두 동작한다
    from roles import ROLES, Role        # type: ignore
except ImportError:                      # pragma: no cover
    from .roles import ROLES, Role       # type: ignore

REGISTRY_REL = "generations/registry.json"
REVISION_RE = re.compile(r"^Gen\.([1-9][0-9]*)\.(0|[1-9][0-9]*)$")
ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
HEADING_RE = re.compile(r"^#{1,2}\s")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
KERNELSPEC = {"display_name": "MA-SLAM 2D (env_2dsimul)", "language": "python", "name": "env_2dsimul"}
LANGUAGE_INFO = {"codemirror_mode": {"name": "ipython", "version": 3}, "file_extension": ".py",
                 "mimetype": "text/x-python", "name": "python", "nbconvert_exporter": "python",
                 "pygments_lexer": "ipython3", "version": "3.11.16"}
LIGHT = "nbcheck:light"
STATUS_KO = {"active": "활성", "frozen": "동결"}
SECTION_KEYS = ("generation", "title", "inputs", "outputs", "prerequisites", "duration")
GENERATOR = "scripts/assembly/build_role_notebooks.py"
H1_GENERATION_ROLES = frozenset({"benchmark", "mockup", "setup"})
PROMOTE_HEADING_RE = re.compile(r"^(#{3,6})([ \t]+.*)$")

# 모든 세대 절이 함께 쓰는 ROOT 찾기. 앞 줄들(``import os`` ~ ``sys.path.insert``)은 노트북 10~13의 실행 환경 셀과 글자까지 같다.
COMMON_ENV_CODE = r'''# 이 셀이 하는 일: 프로젝트 루트(ROOT)를 찾아 sys.path에 넣고, 스레드 설정을 정하고, 커널이 env_2dsimul인지 확인한다.
# 바꿔도 되는 값: 없음(루트를 못 찾으면 MA_SLAM_GEN3_PROJECT_ROOT 환경변수로 지정한다).
# 실행 시간 대략: 1초 미만.
import os
import sys
from pathlib import Path

os.environ.setdefault("NUMBA_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
_override = os.environ.get("MA_SLAM_GEN3_PROJECT_ROOT") or os.environ.get("MA_SLAM_GEN2_PROJECT_ROOT")
_here = Path.cwd().resolve()
_candidates = [Path(_override)] if _override else [q for p in (_here, *_here.parents)
                                                   for q in (p, p / "projects" / "MA-SLAM-Goal-Selection")]
ROOT = next((q.resolve() for q in _candidates if (q / "sim2d_gen3" / "nbtools" / "common.py").is_file()), None)
if ROOT is None:
    raise RuntimeError("프로젝트 루트를 찾지 못했다. 노트북을 프로젝트의 notebooks/ 폴더에서 열거나 "
                       "MA_SLAM_GEN3_PROJECT_ROOT 환경변수에 프로젝트 폴더를 지정한다.")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

KERNEL_OK = "env_2dsimul" in sys.executable.replace("\\", "/")
print("프로젝트 루트:", ROOT.name, "| 커널:", "env_2dsimul(정상)" if KERNEL_OK else "env_2dsimul이 아님. 커널을 MA-SLAM 2D (env_2dsimul)로 바꾼다")'''


class AssemblyError(RuntimeError):
    """조립을 계속할 수 없는 오류(절 모듈 형식 위반, 레지스트리 오류 등). 메시지는 고치는 방법을 담는다."""


# ================================================================================================ 데이터
@dataclass
class Section:
    """한 세대의 절: 레지스트리 정보와 절 모듈이 낸 정보."""

    generation: int
    revision: str
    status: str
    official: str
    module_path: str                      # 프로젝트 루트 기준 posix 상대 경로
    meta: Dict[str, Any]
    cells: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def token(self) -> str:
        return f"gen{self.generation}"

    @property
    def title_line(self) -> str:
        return f"{self.official} ({self.revision})"


# ================================================================================================ 레지스트리와 절 모듈
def load_registry(root: Path) -> Dict[str, Any]:
    fp = Path(root) / REGISTRY_REL
    try:
        return json.loads(fp.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise AssemblyError(f"{REGISTRY_REL}를 읽지 못했다: {e}") from e


def generation_owners(registry: Dict[str, Any]) -> List[Dict[str, Any]]:
    """세대 소유자 목록을 세대 번호가 큰 것부터(활성 세대가 위) 돌려준다. 각 항목은 번호, 개정, 상태, 공식 이름."""
    out = []
    for oid, o in registry.get("owners", {}).items():
        if o.get("kind") != "generation":
            continue
        m = re.fullmatch(r"gen([1-9][0-9]*)", oid)
        if not m:
            raise AssemblyError(f"레지스트리 세대 소유자 이름이 gen<N> 형식이 아니다: {oid}")
        rev = str(o.get("revision", ""))
        rm = REVISION_RE.match(rev)
        if not rm or int(rm.group(1)) != int(m.group(1)):
            raise AssemblyError(f"{oid}의 revision {rev!r}이 Gen.{m.group(1)}.R 형식이 아니다.")
        out.append({"generation": int(m.group(1)), "revision": rev, "status": str(o.get("status", "")),
                    "official": str(o.get("official") or f"Generation {m.group(1)}")})
    return sorted(out, key=lambda d: -d["generation"])


def load_section_module(path: Path, name: str, root: Optional[Path] = None):
    """절 모듈 ``cells_<역할>.py``를 경로로 불러온다(바이트코드를 쓰지 않고 sys.modules에도 넣지 않는다).

    ``root``(프로젝트 루트)를 주면 모듈을 불러오는 동안만 ``sys.path`` 맨 앞에 둔다. Generation 2 절 모듈은 거버넌스 도우미
    ``scripts.governance.lib_legacy_cells``를 임포트하는데, 그 임포트가 조립 대상 루트(``--root``로 바꾼 루트 포함)에서 풀리게 한다."""
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise AssemblyError(f"절 모듈을 불러오지 못했다: {path}")
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    added = root is not None and str(root) not in sys.path
    if added:
        sys.path.insert(0, str(root))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
        if added:
            try:
                sys.path.remove(str(root))
            except ValueError:               # pragma: no cover
                pass
    return module


def _cell_problems(role: Role, sec: Section) -> List[str]:
    problems: List[str] = []
    meta = sec.meta
    for k in SECTION_KEYS:
        if k not in meta:
            problems.append(f"SECTION에 {k!r}가 없다")
    if problems:
        return problems
    if meta["generation"] != sec.generation:
        problems.append(f"SECTION['generation']={meta['generation']!r}이 폴더의 세대 {sec.generation}과 다르다")
    if not isinstance(meta["title"], str) or not meta["title"].strip():
        problems.append("SECTION['title']이 비어 있다")
    for k in ("inputs", "outputs", "prerequisites"):
        if not isinstance(meta[k], list) or not all(isinstance(x, str) and x.strip() for x in meta[k]):
            problems.append(f"SECTION[{k!r}]는 비지 않은 문자열의 목록이어야 한다")
    if not isinstance(meta["duration"], str):
        problems.append("SECTION['duration']은 문자열이어야 한다")
    seen = set()
    for i, c in enumerate(sec.cells):
        where = f"셀 {i}"
        if not isinstance(c, dict) or c.get("cell_type") not in ("markdown", "code"):
            problems.append(f"{where}: cell_type은 markdown 또는 code")
            continue
        cid = c.get("id")
        if not isinstance(cid, str) or not ID_RE.match(cid):
            problems.append(f"{where}: id가 형식(영문, 숫자, -, _)에 맞지 않는다: {cid!r}")
            continue
        where = f"셀 {cid}"
        if cid in seen:
            problems.append(f"{where}: id가 절 안에서 겹친다")
        seen.add(cid)
        if len(role_cell_id(role, sec.generation, cid)) > 64:
            problems.append(f"{where}: 합친 id가 64자를 넘는다")
        if not isinstance(c.get("source"), str):
            problems.append(f"{where}: source는 문자열")
        if not isinstance(c.get("tags", []), list):
            problems.append(f"{where}: tags는 목록")
        if c["cell_type"] == "markdown":
            fenced = False
            for ln, line in enumerate(c["source"].splitlines(), 1):
                if FENCE_RE.match(line):
                    fenced = not fenced
                elif not fenced and HEADING_RE.match(line):
                    problems.append(f"{where}: {ln}째 줄이 '#' 또는 '##' 제목이다. 세대 절 안의 제목은 '###' 이하여야 한다(절 제목은 조립기가 만든다)")
                    break
    return problems


def discover_sections(root: Path, role: Role, registry: Optional[Dict[str, Any]] = None) -> List[Section]:
    """``scripts/gen<N>/cells_<역할>.py``가 있는 세대의 절을 세대 번호가 큰 순서로 돌려준다(없는 세대는 건너뛴다)."""
    root = Path(root)
    registry = registry if registry is not None else load_registry(root)
    sections: List[Section] = []
    for g in generation_owners(registry):
        rel = f"scripts/gen{g['generation']}/cells_{role.slug}.py"
        path = root / rel
        if not path.is_file():
            continue
        module = load_section_module(path, f"cells_{role.slug}_gen{g['generation']}", root)
        if not hasattr(module, "SECTION") or not callable(getattr(module, "cells", None)):
            raise AssemblyError(f"{rel}에 SECTION 또는 cells()가 없다.")
        sec = Section(generation=g["generation"], revision=g["revision"], status=g["status"], official=g["official"],
                      module_path=rel, meta=dict(module.SECTION), cells=list(module.cells()))
        problems = _cell_problems(role, sec)
        if problems:
            raise AssemblyError(f"{rel}: " + "; ".join(problems))
        sections.append(sec)
    return sections


# ================================================================================================ 셀 만들기
def role_cell_id(role: Role, generation: int, cell_id: str) -> str:
    return f"{role.slug}-gen{generation}-{cell_id}"


def _md(cell_id: str, source: str) -> Dict[str, Any]:
    return {"cell_type": "markdown", "id": cell_id, "source": source.strip("\n"), "tags": []}


def _code(cell_id: str, source: str) -> Dict[str, Any]:
    return {"cell_type": "code", "id": cell_id, "source": source.strip("\n"), "tags": [LIGHT]}


def _nowrap(text: str) -> str:
    return f'<span style="white-space: nowrap;">{text}</span>'


def _field(sections: Sequence[Section], key: str, default: Sequence[str]) -> str:
    """헤더 필드 값: 세대별로 줄을 나누고 항목을 불릿 목록으로 정리한다(모든 절이 비어 있으면 역할 기본값)."""
    parts = []
    for s in sections:
        v = s.meta.get(key)
        if isinstance(v, list):
            items = [str(x).strip() for x in v if str(x).strip()]
        else:
            t = str(v or "").strip()
            items = [t] if t else []
        if not items:
            continue
        if len(items) == 1:
            parts.append(f"{s.official}: {items[0]}")
        else:
            bullets = "<br>".join(f"- {it}" for it in items)
            parts.append(f"{s.official}:<br>{bullets}")
    if not parts:
        value = "; ".join(default) if not isinstance(default, str) else default
    else:
        value = "<br><br>".join(parts)
    return value.replace("|", "/").replace("\n", " ")


def header_cell(role: Role, sections: Sequence[Section]) -> Dict[str, Any]:
    """N2 헤더: ``# NN. 제목``과 필드 표(역할 슬롯, 포함 세대, 입력, 출력, 선행 노트북, 소요 시간)."""
    gens = "<br>".join(f"- {s.title_line}" for s in sections)
    rows = [("역할 슬롯", f"`{role.slot}`"), ("포함 세대", gens),
            ("입력", _field(sections, "inputs", role.inputs)), ("출력", _field(sections, "outputs", role.outputs)),
            ("선행 노트북", _field(sections, "prerequisites", role.prerequisites)),
            ("소요 시간", _field(sections, "duration", (role.duration,)))]
    table = "\n".join(["| 필드 | 값 |", "| :--- | :--- |"] + [f"| {_nowrap(k)} | {v} |" for k, v in rows])
    return _md(f"{role.slug}-common-header", f"# {role.heading}\n\n{table}\n\n{role.summary}")


def overview_cells(role: Role, sections: Sequence[Section]) -> List[Dict[str, Any]]:
    """공통 0절을 개요, 노트북 구성, 실행 규칙 세 셀로 나눈다."""
    mod_lines = "\n".join(f"    - `scripts/gen{s.generation}/cells_{role.slug}.py`" for s in sections)
    intro_text = f"""\
## 0. 개요와 실행 안내

세대별 절은 각 세대의 절 모듈이 내는 셀을 조립기가 합친 것이다.
- 각 세대별 모듈
{mod_lines}
- 조립기 : `{GENERATOR}`

이 파일은 조립 산출물이라 손으로 고치지 않는다. 절 모듈을 고친 뒤 다시 조립한다.
> `python {GENERATOR} --role {role.slug}`
"""
    rows = []
    for s in sections:
        raw = s.meta.get("origin") or {}
        origins = raw if isinstance(raw, list) else [raw]          # 한 절이 원본 노트북 둘 이상에서 오면 목록(Generation 2의 03_aux, 04_benchmark)
        found = [f"{o['number']} (`{o['file']}`)" for o in origins if o.get("number") and o.get("file")]
        origin = ",<br>".join(found) if found else "-"
        rows.append(f"| {_nowrap(s.official)} | {s.meta['title']} | {_nowrap(s.revision)} | "
                    f"{_nowrap(STATUS_KO.get(s.status, s.status))} | `{s.module_path}` | {origin} |")
    layout_table = "\n".join(["| 절 | 내용 | 개정 | 상태 | 절 모듈 | 옛 노트북 |", "| :--- | :--- | :--- | :--- | :--- | :--- |"] + rows)
    sub_heading = "## N." if role.slug in H1_GENERATION_ROLES else "### N."
    layout_text = f"""\
### 0.1 노트북 구성

{layout_table}

- 절은 활성 세대가 위에 오도록 세대 번호가 큰 순서(Generation 3, 2, 1)로 놓는다.
- 각 세대 절 안의 `{sub_heading}` 소절 번호는 같은 세대 절 안의 소절을 가리킨다.
"""
    rules_text = f"""\
### 0.2 실행 규칙

| 규칙 | 내용 |
| :--- | :--- |
| {_nowrap("커널")} | `MA-SLAM 2D (env_2dsimul)`을 고른다. |
| {_nowrap("실행 스위치")} | `RUN_`, `START_`, `WATCH_`, `SAVE_`로 시작하는 변수는 모두 기본값이 `False`다.<br>켜기 전에는 새 계산이나 학습·평가를 시작하지 않는다.<br>다만 결과가 이미 있으면 분석 표와 그림의 캐시(결과 폴더 안의 `cache/`, 04 벤치마크의 짝 비교, 열화 사다리, 목표 판정)는 스위치 없이 저장될 수 있다. |
| {_nowrap("결과 접근")} | 결과는 세대별 폴더(`outputs/gen<N>/`)에 두고 프로젝트 루트 기준 상대 경로로 접근한다.<br>이미 있으면 읽고, 없으면 해당 스위치를 켰을 때만 생성, 저장한 뒤 저장된 파일에서 읽는다.<br>스위치가 꺼져 있으면 안내만 한다. |
| {_nowrap("동결 세대")} | Generation 1, 2 절의 실행 셀은 스위치 외에 `LEGACY_LOCK`과 확인 문구가 있어야 실행된다.<br>절 제어 셀의 스위치가 꺼져 있는 동안 원본 코드는 실행되지 않으며, 원본 코드 안의 변수 값(예: 원본이 켜 둔 `RUN_LEGACY_MOCKUPS = True`)은 원본 그대로여서 잠금을 풀어 실행할 때만 효력이 있다. |
| {_nowrap("세대 절")} | 세대 절은 한 커널의 이름 공간을 공유한다.<br>한 번에 한 세대의 절만 실행하고 다른 세대의 절을 실행하려면 커널을 다시 시작한다(두 세대의 셀을 섞어 실행하면 같은 이름의 변수가 조용히 바뀐다).<br>동결 세대 절의 원본 코드는 기본 상태(스위치 꺼짐)에서 실행되지 않으므로 이름을 만들거나 바꾸지 않는다. |
| {_nowrap("출력")} | 저장된 노트북에는 셀 출력을 넣지 않는다. 고정 시점의 화면은 `reports/<세대>/`의 HTML 스냅샷으로 남긴다. |
| {_nowrap("셀 순서")} | 위에서 아래로 차례로 실행한다. 모든 세대 절은 다음 `## 1. 실행 환경` 셀이 정한 `ROOT`를 쓴다. |
"""
    return [
        _md(f"{role.slug}-common-sec0", intro_text),
        _md(f"{role.slug}-common-sec0-layout", layout_text),
        _md(f"{role.slug}-common-sec0-rules", rules_text),
    ]


def overview_cell(role: Role, sections: Sequence[Section]) -> Dict[str, Any]:
    """하위 호환용: 공통 0절 세 셀의 본문을 하나로 합친 셀을 돌려준다."""
    parts = overview_cells(role, sections)
    return _md(parts[0]["id"], "\n\n".join(c["source"] for c in parts))


def environment_cells(role: Role) -> List[Dict[str, Any]]:
    intro = """\
## 1. 실행 환경

**사용 커널** : `MA-SLAM 2D (env_2dsimul)`
- 프로젝트 루트(`ROOT`)를 자동으로 찾아 `sys.path`에 넣고(경로를 코드에 적지 않는다), 스레드 환경변수를 정하고, 커널을 확인한다.
- 모든 세대 절이 이 `ROOT`를 함께 쓴다.
- 루트를 찾지 못하면 환경변수 `MA_SLAM_GEN3_PROJECT_ROOT`(옛 이름 `MA_SLAM_GEN2_PROJECT_ROOT`)에 프로젝트 폴더를 지정한다.
- 결과 폴더를 다른 곳으로 돌리는 환경변수는 각 세대 절이 안내한다.
"""
    read = """\
**결과를 읽는 법.**
1. '커널'이 `env_2dsimul(정상)`이면 다음 절로 간다.
2. `env_2dsimul이 아님`이 보이면 오른쪽 위 커널을 `MA-SLAM 2D (env_2dsimul)`로 바꾸고 다시 실행한다.
3. 프로젝트 루트를 찾지 못하면 오류가 나며 메시지의 환경변수에 프로젝트 폴더를 지정한다. 이 셀은 파일을 쓰지 않는다.
"""
    return [_md(f"{role.slug}-common-sec1", intro), _code(f"{role.slug}-common-env", COMMON_ENV_CODE),
            _md(f"{role.slug}-common-env-read", read)]


def _promote_markdown_headings(source: str, tags: List[str]) -> Tuple[str, List[str]]:
    """코드 울타리 밖의 ``###``~``######`` 제목에서 ``#``을 하나씩 줄이고, ``legacy_sha:`` 태그가 있으면 새 해시로 맞춘다."""
    fenced = False
    out_lines = []
    for line in source.split("\n"):
        if FENCE_RE.match(line):
            fenced = not fenced
            out_lines.append(line)
            continue
        if not fenced:
            m = PROMOTE_HEADING_RE.match(line)
            if m:
                line = m.group(1)[1:] + m.group(2)
        out_lines.append(line)
    promoted = "\n".join(out_lines)
    if any(t.startswith("legacy_sha:") for t in tags):
        new_sha = hashlib.sha256(promoted.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:16]
        tags = [f"legacy_sha:{new_sha}" if t.startswith("legacy_sha:") else t for t in tags]
    return promoted, tags


def section_heading(role: Role, sec: Section) -> Dict[str, Any]:
    prefix = "#" if role.slug in H1_GENERATION_ROLES else "##"
    return _md(f"{role.slug}-gen{sec.generation}-heading", f"{prefix} {sec.official} ({sec.revision}): {sec.meta['title']}")


def assemble_cells(role: Role, sections: Sequence[Section]) -> List[Dict[str, Any]]:
    """역할 노트북의 셀 목록(헤더, 공통 절, 세대 절). 셀 id는 ``<역할>-gen<N>-<절 모듈 id>``(공통 셀은 ``<역할>-common-...``)."""
    if not sections:
        raise AssemblyError(f"{role.filename}: 세대 절이 하나도 없다.")
    promote = role.slug in H1_GENERATION_ROLES
    cells = [header_cell(role, sections), *overview_cells(role, sections), *environment_cells(role)]
    for sec in sections:
        cells.append(section_heading(role, sec))
        for c in sec.cells:
            tags = list(c.get("tags") or [])
            src_text = c["source"]
            if promote and c["cell_type"] == "markdown":
                src_text, tags = _promote_markdown_headings(src_text, tags)
            cells.append({"cell_type": c["cell_type"], "id": role_cell_id(role, sec.generation, c["id"]), "source": src_text,
                          "tags": tags})
    ids = [c["id"] for c in cells]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        raise AssemblyError(f"{role.filename}: 셀 id가 겹친다: {dup}")
    return cells


# ================================================================================================ 쓰기
def build_notebook(role: Role, sections: Sequence[Section]):
    import nbformat
    from nbformat.v4 import new_code_cell, new_markdown_cell, new_notebook
    nb_cells = []
    for c in assemble_cells(role, sections):
        if c["cell_type"] == "markdown":
            cell = new_markdown_cell(c["source"])
            if c["tags"]:                        # 원문 보존 셀(legacy_original_text)처럼 태그가 있는 마크다운만 메타데이터에 남긴다
                cell.metadata["tags"] = list(c["tags"])
        else:
            cell = new_code_cell(c["source"])
            cell.metadata["tags"] = list(c["tags"])
        cell["id"] = c["id"]
        nb_cells.append(cell)
    nb = new_notebook(cells=nb_cells)
    nb.metadata = {"kernelspec": dict(KERNELSPEC), "language_info": dict(LANGUAGE_INFO),
                   "ma_slam_role_notebook": {"role": role.slug, "number": role.number, "generator": GENERATOR,
                                             "executed_by_agent": False,
                                             "sections": [{"generation": f"gen{s.generation}", "revision": s.revision,
                                                           "module": s.module_path} for s in sections]}}
    nb.nbformat, nb.nbformat_minor = 4, 5
    nbformat.validate(nb)
    return nb


def render(role: Role, sections: Sequence[Section]) -> str:
    """결정적 직렬화(``nbformat.writes`` + 끝 줄바꿈 하나). 같은 입력이면 바이트까지 같다. 줄바꿈은 LF로 쓴다."""
    import nbformat
    return nbformat.writes(build_notebook(role, sections)) + "\n"


def write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def read_text_normalized(path: Path) -> Optional[str]:
    """``--check``용 읽기: CRLF를 LF로 바꿔 읽는다(Windows에서 ``core.autocrlf=true``로 체크아웃한 사본도 같은 내용이면 같다고 본다. 옛
    노트북 생성기 ``build_notebook_1x.py --check``의 ``read_text``와 같은 규칙). 없으면 None."""
    path = Path(path)
    if not path.is_file():
        return None
    return path.read_text(encoding="utf-8")


def role_by_slug(slug: str) -> Role:
    for r in ROLES:
        if r.slug == slug:
            return r
    raise AssemblyError(f"알 수 없는 역할: {slug!r}")
