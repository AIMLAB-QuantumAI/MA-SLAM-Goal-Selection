"""gen3 노트북 공용 도우미: 루트 탐색, 환경 점검, 표, 캐시 우선 읽기, 스위치 규약, 출력 폴더, 한글 글꼴.

규약
----
* **경로를 하드코딩하지 않는다.** 프로젝트 루트는 ``MA_SLAM_GEN3_PROJECT_ROOT`` 환경변수 또는 현재 폴더에서 위로
  올라가며 찾는다. 출력 폴더는 ``MA_SLAM_GEN3_OUT`` 환경변수, 없으면 프로젝트 안 ``outputs/gen3/``다.
* **실행 스위치**는 대문자 이름 ``RUN_*``, ``SAVE_*``, ``START_*``, ``WATCH_*``, ``SHOW_HELDOUT_*``, ``RERUN_*``이며
  기본값은 ``False``다. ``switch_report``가 현재 값을, ``assert_switches_off``가 켜진 스위치를 오류로 알려 준다
  (노트북 셀 점검 도구가 쓴다).
* **캐시 우선**: ``read_cached``는 저장된 결과가 있으면 그것을 읽고, 없을 때만 만든다.
* 파일은 호출자가 경로를 넘길 때만 쓴다. 출력 경로는 ``safe_join``으로 출력 폴더 밖을 가리키지 못하게 한다.
"""
from __future__ import annotations

import importlib
import importlib.metadata
import importlib.util
import json
import os
import platform
import re
import sys
import warnings
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence

PROJECT_ROOT_ENV = "MA_SLAM_GEN3_PROJECT_ROOT"
OUTPUT_ENV = "MA_SLAM_GEN3_OUT"
PROJECT_DIRNAME = "MA-SLAM-Goal-Selection"
SWITCH_PATTERN = re.compile(r"^(RUN|SAVE|START|WATCH|RERUN|SHOW_HELDOUT)_[A-Z0-9_]+$")
DEFAULT_PACKAGES = ("numpy", "matplotlib", "numba", "gymnasium", "torch", "IPython", "nbformat")
EXPECTED_ENV_NAME = "env_2dsimul"
KOREAN_FONTS = ("Malgun Gothic", "NanumGothic", "NanumBarunGothic", "AppleGothic", "Noto Sans CJK KR",
                "Noto Sans KR", "UnDotum")


class NotebookToolError(RuntimeError):
    """노트북 도구의 사용 오류. 메시지는 원인과 고치는 방법을 한국어로 담는다."""


# ---------------------------------------------------------------------------------------------------- 루트 탐색
def is_project_root(path: Path) -> bool:
    """``sim2d_gen3/__init__.py``가 있고 ``CLAUDE.md`` 또는 ``pyproject.toml``이 있는 폴더."""
    p = Path(path)
    return (p / "sim2d_gen3" / "__init__.py").is_file() and ((p / "CLAUDE.md").is_file()
                                                             or (p / "pyproject.toml").is_file())


def find_project_root(start: Optional[Path] = None) -> Path:
    """프로젝트 루트를 찾는다. 순서: ``MA_SLAM_GEN3_PROJECT_ROOT`` -> ``start``(기본 현재 폴더)와 그 위 폴더들
    (각 폴더의 ``projects/MA-SLAM-Goal-Selection``도 본다)."""
    override = os.environ.get(PROJECT_ROOT_ENV)
    if override:
        p = Path(override).expanduser().resolve()
        if not is_project_root(p):
            raise NotebookToolError(
                f"{PROJECT_ROOT_ENV}={override}는 프로젝트 루트가 아니다(sim2d_gen3/__init__.py와 CLAUDE.md가 필요). "
                f"환경변수를 지우거나 올바른 폴더로 바꾼다.")
        return p
    base = Path(start) if start is not None else Path.cwd()
    base = base.expanduser().resolve()
    for p in (base, *base.parents):
        for cand in (p, p / "projects" / PROJECT_DIRNAME):
            if is_project_root(cand):
                return cand.resolve()
    raise NotebookToolError(
        f"{base}와 그 위 폴더에서 프로젝트 루트를 찾지 못했다. 노트북을 프로젝트의 notebooks/ 폴더에서 열거나 "
        f"{PROJECT_ROOT_ENV} 환경변수에 프로젝트 루트를 지정한다.")


def setup_paths(root: Path) -> List[str]:
    """``root``를 ``sys.path`` 맨 앞에, ``root/scripts``를 맨 뒤에 넣는다(R1의 ``posttraining_frontier``용, 루트를
    가리지 않게 뒤에 붙인다). 실제로 추가한 경로 목록을 돌려준다."""
    added = []
    r = str(Path(root).resolve())
    if r not in sys.path:
        sys.path.insert(0, r)
        added.append(r)
    s = str(Path(root).resolve() / "scripts")
    if s not in sys.path:
        sys.path.append(s)
        added.append(s)
    return added


# ---------------------------------------------------------------------------------------------------- 환경 점검
def package_versions(packages: Sequence[str] = DEFAULT_PACKAGES) -> List[Dict[str, Any]]:
    """패키지별 설치 여부와 버전(임포트하지 않고 메타데이터만 읽는다)."""
    rows = []
    for name in packages:
        dist = {"IPython": "ipython"}.get(name, name)
        try:
            ver = importlib.metadata.version(dist)
            ok = True
        except importlib.metadata.PackageNotFoundError:
            ver, ok = "-", importlib.util.find_spec(name) is not None
        rows.append({"패키지": name, "설치": "예" if ok else "아니오", "버전": ver})
    return rows


def environment_report(root: Optional[Path] = None, packages: Sequence[str] = DEFAULT_PACKAGES) -> Dict[str, Any]:
    """커널·파이썬·패키지·스레드 설정 요약. ``ok``가 False면 ``problems``에 원인과 고치는 방법이 있다."""
    pkgs = package_versions(packages)
    exe = sys.executable
    problems = []
    if EXPECTED_ENV_NAME not in exe.replace("\\", "/"):
        problems.append(f"파이썬 실행 파일이 {EXPECTED_ENV_NAME} 환경이 아니다({exe}). 커널을 "
                        f"'MA-SLAM 2D ({EXPECTED_ENV_NAME})'로 바꾼다.")
    missing = [r["패키지"] for r in pkgs if r["설치"] != "예" and r["패키지"] in ("numpy", "matplotlib", "numba")]
    if missing:
        problems.append(f"필수 패키지 {missing}가 없다. {EXPECTED_ENV_NAME} 환경 커널을 쓰는지 확인한다.")
    threads = {k: os.environ.get(k, "(미설정)") for k in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS")}
    return {"ok": not problems, "problems": problems, "python": sys.version.split()[0], "executable": exe,
            "platform": platform.platform(), "project_root": str(root) if root is not None else None,
            "threads": threads, "packages": pkgs}


def environment_rows(report: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows = [{"항목": "파이썬", "값": report["python"]}, {"항목": "실행 파일", "값": report["executable"]},
            {"항목": "플랫폼", "값": report["platform"]}, {"항목": "프로젝트 루트", "값": report["project_root"]}]
    rows += [{"항목": k, "값": v} for k, v in report["threads"].items()]
    rows.append({"항목": "판정", "값": "정상" if report["ok"] else "확인 필요: " + " / ".join(report["problems"])})
    return rows


# ---------------------------------------------------------------------------------------------------- 표
def _cell(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, float):
        if v != v:
            return "-"
        return f"{v:.4g}"
    if isinstance(v, (list, tuple)):
        return ", ".join(_cell(x) for x in v) if v else "-"
    return str(v).replace("|", "/").replace("\n", " ")


def _nowrap(text: str) -> str:
    if "white-space:" in text:
        return text
    return f'<span style="white-space: nowrap;">{text}</span>'


def table(rows: Iterable[Mapping[str, Any]], columns: Optional[Sequence[str]] = None,
          max_rows: Optional[int] = None, *, nowrap_first: bool = False) -> str:
    """사전 목록을 마크다운 표 문자열로 만든다. 열 순서는 ``columns`` 또는 첫 등장 순서.
    ``nowrap_first=True``면 첫 번째 열의 헤더와 셀을 ``white-space: nowrap``으로 감싸 줄바꿈을 막는다."""
    rows = list(rows)
    if not rows:
        return "(표에 넣을 행이 없다)"
    if columns is None:
        columns = []
        for r in rows:
            for k in r:
                if k not in columns:
                    columns.append(k)
    shown = rows if max_rows is None else rows[:max_rows]
    head_cells = [_nowrap(_cell(c)) if (nowrap_first and i == 0) else _cell(c) for i, c in enumerate(columns)]
    lines = ["| " + " | ".join(head_cells) + " |", "|" + "---|" * len(columns)]
    for r in shown:
        row_cells = [_nowrap(_cell(r.get(c))) if (nowrap_first and i == 0) else _cell(r.get(c))
                     for i, c in enumerate(columns)]
        lines.append("| " + " | ".join(row_cells) + " |")
    if max_rows is not None and len(rows) > max_rows:
        lines.append(f"\n({len(rows) - max_rows}행 생략, 전체 {len(rows)}행)")
    return "\n".join(lines)


def show_markdown(text: str) -> None:
    """IPython이 있으면 마크다운으로, 없으면 그대로 출력한다."""
    try:
        from IPython.display import Markdown, display
        display(Markdown(text))
    except Exception:  # pragma: no cover - IPython 없는 환경
        print(text)


def show_html(html: str, fallback: str = "") -> None:
    try:
        from IPython.display import HTML, display
        display(HTML(html))
    except Exception:  # pragma: no cover
        print(fallback or html)


# ---------------------------------------------------------------------------------------------------- 캐시
def _load(path: Path) -> Any:
    if path.suffix == ".json":
        return json.loads(path.read_text(encoding="utf-8"))
    return path.read_text(encoding="utf-8")


def _dump(path: Path, value: Any) -> None:
    tmp = path.with_name(path.name + ".tmp")
    if path.suffix == ".json":
        tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    else:
        if not isinstance(value, str):
            raise NotebookToolError(f"{path.name}: .json이 아닌 캐시에는 문자열만 쓸 수 있다. 확장자를 .json으로 바꾼다.")
        tmp.write_text(value, encoding="utf-8")
    os.replace(tmp, path)


def read_cached(path, builder: Optional[Callable[[], Any]] = None, rerun: bool = False, build: bool = True) -> Any:
    """저장된 결과가 있으면 읽고(``rerun=False``), 없거나 ``rerun=True``면 ``builder()``로 만들어 저장한 뒤 돌려준다.

    ``build=False``면 만들지 않고 저장본이 없을 때 ``None``을 돌려준다(실행 스위치가 꺼진 노트북 셀용).
    ``.json``은 JSON으로, 그 밖의 확장자는 문자열로 읽고 쓴다.
    """
    p = Path(path)
    if p.is_file() and not rerun:
        return _load(p)
    if not build:
        return None
    if builder is None:
        raise NotebookToolError(f"{p}가 없고 builder가 없다. builder 함수를 넘기거나 build=False로 부른다.")
    value = builder()
    p.parent.mkdir(parents=True, exist_ok=True)
    _dump(p, value)
    return value


# ---------------------------------------------------------------------------------------------------- 스위치
def switch_names(namespace: Mapping[str, Any]) -> List[str]:
    return sorted(k for k in namespace if SWITCH_PATTERN.match(k))


def switch_report(namespace: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """스위치 이름, 값, 규약 적합 여부(참거짓 타입인지)."""
    rows = []
    for k in switch_names(namespace):
        v = namespace[k]
        rows.append({"스위치": k, "값": v, "규약": "적합" if isinstance(v, bool) else "부적합(True/False만 허용)"})
    return rows


def assert_switches_off(namespace: Mapping[str, Any], allow: Sequence[str] = ()) -> List[str]:
    """켜진 스위치(값이 ``False``가 아닌 것)가 있으면 오류. 꺼진 스위치 이름 목록을 돌려준다."""
    on = [k for k in switch_names(namespace) if k not in allow and namespace[k] is not False]
    if on:
        raise NotebookToolError(
            f"실행 스위치 {on}가 켜져 있다(값이 False가 아님). 점검 모드에서는 모든 스위치가 False여야 한다. "
            f"노트북 2절의 해당 값을 False로 되돌린다.")
    return switch_names(namespace)


# ---------------------------------------------------------------------------------------------------- 학습 분포
def training_distribution(spec_or_link: Any) -> Dict[str, Any]:
    """[F3, F2 연계] 2x2 분류와 표에 쓰는 실제 학습 링크 분포 ``{"profiles", "protocols", "source"}``.

    spec 전체(``method``와 ``link``가 있는 ``ExperimentSpec``, 사전, ``LearnConfig``)면 F2의
    ``experiment.levels.training_distribution_of``(학습 분포 모듈 ``link_randomizer``의 모듈 옵션 반영)를 그대로 부른다.
    링크 구획만 받으면 예전처럼 ``train_profiles``·``train_protocols``이며 출처에 모듈 옵션이 반영되지 않았다고 적는다.
    노트북 쪽에서 분포를 따로 계산하지 않는다."""
    def get(o: Any, k: str) -> Any:
        return o.get(k) if isinstance(o, Mapping) else getattr(o, k, None)
    if get(spec_or_link, "method") is not None and get(spec_or_link, "link") is not None:
        from sim2d_gen3.experiment.levels import training_distribution_of
        d = training_distribution_of(spec_or_link)
        return {"profiles": list(d.get("profiles") or ()), "protocols": list(d.get("protocols") or ()),
                "source": str(d.get("source"))}
    return {"profiles": list(get(spec_or_link, "train_profiles") or ()),
            "protocols": list(get(spec_or_link, "train_protocols") or ()),
            "source": "link.train_*(링크 구획만 받음: 모듈 옵션 미반영)"}


# ---------------------------------------------------------------------------------------------------- 출력 폴더
#: [F3 10번] 출력 폴더 환경변수가 가리키면 안 되는 봉인 폴더(프로젝트 루트 기준)와 루트의 봉인 소스 파일.
SEALED_DIRS = ("sim2d", "controllers", "planners", "safety")
SEALED_ROOT_FILES = ("env.py", "train.py", "model.py", "episode_runtime.py")


def check_output_location(path, root: Optional[Path] = None, *, env_name: str = OUTPUT_ENV) -> Path:
    """[F3 10번] 출력 위치가 봉인 폴더(``SEALED_DIRS``)나 그 안, 또는 루트의 봉인 소스 파일 경로(``SEALED_ROOT_FILES``)를
    가리키면 ``NotebookToolError``. 프로젝트 루트를 찾지 못하면 확인하지 못한 채 경로를 그대로 돌려준다(루트 탐색 규칙과 같음).
    프로젝트 루트 자체(학습기 기본 출력 뿌리)와 그 밖의 폴더는 허용한다.

    [F6 X6-06] 환경변수 값은 **절대 경로**여야 한다. 드라이브 상대 경로(``C:AIMLAB/foo``: 드라이브 문자 뒤 구분자 누락)와
    상대 경로(``outputs/x``)는 현재 작업 폴더에 따라 위치가 조용히 바뀌므로 거부한다."""
    raw = str(path).strip()
    q = Path(raw).expanduser()
    drive_relative = bool(re.match(r"^[A-Za-z]:(?![\\/])", raw))
    if drive_relative or not q.is_absolute():
        kind = "드라이브 상대 경로(드라이브 문자 뒤에 \\ 또는 /가 없다)" if drive_relative else "상대 경로"
        example = (raw[:2] + "\\" + raw[2:]) if drive_relative else r"C:\AIMLAB\projects\MA-SLAM-Goal-Selection\outputs\gen3"
        raise NotebookToolError(f"{env_name}={raw!r}는 {kind}다. 현재 작업 폴더에 따라 출력 위치가 조용히 바뀌므로 거부한다. "
                                f"절대 경로로 고친다(예: {example}). 쓰지 않으려면 환경변수를 지운다.")
    p = q.resolve()
    if root is None:
        try:
            root = find_project_root()
        except Exception:  # noqa: BLE001
            return p
    r = Path(root).resolve()
    for d in SEALED_DIRS:
        sd = (r / d).resolve()
        if p == sd or sd in p.parents:
            raise NotebookToolError(f"{env_name}={path}는 봉인 폴더 {sd} 안이다. 봉인 소스(sim2d, controllers, planners, "
                                    f"safety)에는 출력을 쓰지 않는다. 환경변수를 지우거나 다른 폴더로 바꾼다.")
    for f in SEALED_ROOT_FILES:
        sf = (r / f).resolve()
        if p == sf or sf in p.parents:
            raise NotebookToolError(f"{env_name}={path}는 봉인 소스 파일 {sf}의 위치다. 다른 폴더로 바꾼다.")
    return p


def output_root(root: Optional[Path] = None) -> Path:
    """``MA_SLAM_GEN3_OUT`` 또는 ``<프로젝트>/outputs/gen3``. 폴더를 만들지 않는다.
    [F3] 환경변수가 봉인 폴더를 가리키면 오류다(:func:`check_output_location`)."""
    env = os.environ.get(OUTPUT_ENV)
    if env:
        return check_output_location(env, root, env_name=OUTPUT_ENV)
    base = Path(root) if root is not None else find_project_root()
    return (base / "outputs" / "gen3").resolve()


def safe_join(base, *parts: str) -> Path:
    """``base`` 아래의 경로만 만든다. 절대 경로, ``..``, 드라이브 문자가 섞인 조각은 거부한다."""
    b = Path(base).resolve()
    for part in parts:
        s = str(part)
        if not s or Path(s).is_absolute() or Path(s).drive or ".." in Path(s).parts:
            raise NotebookToolError(
                f"출력 경로 조각 {s!r}은 허용되지 않는다(빈 값, 절대 경로, '..' 금지). 출력 폴더 아래의 상대 이름을 쓴다.")
    p = b.joinpath(*map(str, parts)).resolve()
    if b != p and b not in p.parents:
        raise NotebookToolError(f"{p}는 출력 폴더 {b} 밖이다. 상대 이름만 쓴다.")
    return p


def output_dir(*parts: str, root: Optional[Path] = None, create: bool = False) -> Path:
    """출력 폴더 아래 하위 폴더 경로. ``create=True``일 때만 만든다."""
    p = safe_join(output_root(root), *parts) if parts else output_root(root)
    if create:
        p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------------------------------------------- 글꼴
def setup_korean_font(size: float = 10.0) -> Optional[str]:
    """한글 글꼴을 찾아 matplotlib 기본값으로 둔다. 없으면 경고하고 ``None``(라벨 일부가 네모로 보일 수 있다)."""
    import matplotlib
    from matplotlib import font_manager
    available = {f.name for f in font_manager.fontManager.ttflist}
    chosen = next((f for f in KOREAN_FONTS if f in available), None)
    matplotlib.rcParams.update({"font.size": size, "axes.titlesize": size + 1, "axes.labelsize": size,
                                "legend.fontsize": size - 1, "xtick.labelsize": size - 1, "ytick.labelsize": size - 1,
                                "axes.unicode_minus": False})
    if chosen is None:
        warnings.warn("한글 글꼴(Malgun Gothic, NanumGothic 등)을 찾지 못했다. 그림의 한글 라벨이 네모로 보일 수 "
                      "있다. 글꼴을 설치하거나 영문 라벨로 읽는다.", stacklevel=2)
        return None
    matplotlib.rcParams["font.family"] = chosen
    return chosen
