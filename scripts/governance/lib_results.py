"""실행 결과 공통 요약(`summary.json`)과 세대별 결과 인덱스(`index.json`) 형식(표준 라이브러리만).

형식 문서: docs/governance/RESULTS_SCHEMA.md. 세대 코드가 임포트해도 되는 거버넌스 모듈이다
("저장된 결과 보기" 셀이 `load_index`, `index_rows`, `access_result`를 쓴다).
`access_result`는 결과 접근 규칙(RESULTS_SCHEMA.md 7절: 상대 경로로 접근, 있으면 읽고, 없으면 생성, 저장, 읽기)을
한 함수로 부른다.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

SUMMARY_SCHEMA = "ma_slam_run_summary_v1"
INDEX_SCHEMA = "ma_slam_results_index_v1"
ROLES = ("setup", "train", "visualize", "aux", "benchmark", "mockup")
#: 역할 이름과 결과 폴더 이름이 다른 것. Windows는 `aux`(CON, NUL 같은 장치 이름)라는 이름의 폴더를 만들 수 없다(Gen.2.1).
ROLE_DIR = {"aux": "auxiliary"}


def role_dir_name(role: str) -> str:
    """역할 이름 -> 결과 폴더 이름(`outputs/<세대>/<역할 폴더>/`)."""
    return ROLE_DIR.get(role, role)
GEN_TOKENS = ("gen1", "gen2", "gen3")
REVISION_RE = re.compile(r"^Gen\.([1-9][0-9]*)\.(0|[1-9][0-9]*)$")
RUN_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]*$")
#: 공통 지표 이름(값이 클수록 좋은지: +1 큼, -1 작음, 0 중립). 새 지표는 `x_` 접두사로 넣거나 이 표에 추가한다.
STANDARD_METRICS: Dict[str, Tuple[str, int, str]] = {
    "d95_mean": ("결정 수", -1, "팀이 자유 공간의 95 %를 아는 시점(D95)의 평균, 검열 에피소드는 지평 값"),
    "d95_rmst": ("결정 수", -1, "D95의 제한 평균 생존 시간(RMST, 지평까지)"),
    "d95_ratio_vs_ref": ("비", -1, "지도별 D95 비(대상/기준선)의 평균, 기준선 이름은 conditions.reference"),
    "success_rate": ("비율", 1, "지평 안에 목표 탐색률에 도달한 에피소드 비율"),
    "censor_rate": ("비율", -1, "지평까지 목표에 도달하지 못한(검열된) 에피소드 비율"),
    "coverage_final": ("비율", 1, "에피소드 끝의 팀 합집합 탐색률"),
    "coverage_at_horizon": ("비율", 1, "공통 지평 시점의 팀 합집합 탐색률"),
    "t_union": ("결정 수", -1, "팀 합집합 탐색률이 목표(기본 0.95)에 닿은 결정 수"),
    "steps_mean": ("결정 수", -1, "에피소드 길이 평균"),
    "horizon": ("결정 수", 0, "공통 지평(검열 기준)"),
    "collisions_mean": ("회", -1, "에피소드당 충돌 평균"),
    "invalid_goals_mean": ("회", -1, "에피소드당 무효 목표 평균"),
    "train_updates": ("회", 0, "PPO 갱신(update) 수"),
    "team_decisions": ("회", 0, "학습에 쓴 팀 결정 수"),
    "episodes": ("개", 0, "평가 에피소드 수"),
    "seeds": ("개", 0, "학습 시드 수"),
}
REQUIRED = ("schema", "generation", "revision", "role", "run_name", "created_at", "metrics", "conditions", "scale",
            "sources", "source_hash_scheme")
SCALE_KEYS = ("n_robots", "map_set", "n_maps", "n_seeds", "horizon")


def validate_summary(d: dict) -> List[str]:
    """문제 목록(빈 목록이면 유효)."""
    p: List[str] = []
    for k in REQUIRED:
        if k not in d:
            p.append(f"필수 필드 {k} 없음")
    if p:
        return p
    if d["schema"] != SUMMARY_SCHEMA:
        p.append(f"schema가 {SUMMARY_SCHEMA}가 아님")
    if d["generation"] not in GEN_TOKENS:
        p.append(f"generation은 {GEN_TOKENS} 중 하나")
    m = REVISION_RE.match(str(d["revision"]))
    if not m:
        p.append("revision이 Gen.N.R 형식이 아님")
    elif f"gen{m.group(1)}" != d["generation"]:
        p.append("revision의 세대 번호와 generation이 다름")
    if d["role"] not in ROLES:
        p.append(f"role은 {ROLES} 중 하나")
    if not RUN_NAME_RE.match(str(d["run_name"])):
        p.append("run_name에 허용하지 않는 문자")
    try:
        ts = _dt.datetime.fromisoformat(str(d["created_at"]))
        if ts.tzinfo is None:
            p.append("created_at에 시간대(+09:00 등)가 없음")
    except ValueError:
        p.append("created_at이 ISO 8601이 아님")
    if not isinstance(d["metrics"], dict):
        p.append("metrics는 사전")
    else:
        for k, v in d["metrics"].items():
            if k not in STANDARD_METRICS and not k.startswith("x_"):
                p.append(f"지표 {k}는 공통 이름이 아님(공통 이름을 쓰거나 x_ 접두사)")
            if v is not None and not isinstance(v, (int, float)):
                p.append(f"지표 {k} 값은 수 또는 null")
            if isinstance(v, bool):
                p.append(f"지표 {k} 값이 참·거짓")
    if not isinstance(d["conditions"], dict) or "names" not in d["conditions"]:
        p.append("conditions는 names 목록을 가진 사전")
    if not isinstance(d["scale"], dict) or any(k not in d["scale"] for k in SCALE_KEYS):
        p.append(f"scale에 {SCALE_KEYS} 필요(모르면 null)")
    if not isinstance(d["sources"], list) or not all(isinstance(s, dict) and "path" in s and "sha256" in s
                                                     for s in d["sources"]):
        p.append("sources는 {path, sha256} 목록")
    if d["source_hash_scheme"] != "lf-normalized-v1":
        p.append("source_hash_scheme은 lf-normalized-v1")
    return p


def scan_runs(results_root: Path) -> Tuple[List[dict], List[Tuple[str, List[str]]]]:
    """`<results_root>/<역할>/<run>/summary.json`을 모은다. (유효 요약, (경로, 문제) 목록)."""
    good: List[dict] = []
    bad: List[Tuple[str, List[str]]] = []
    root = Path(results_root)
    if not root.is_dir():
        return good, bad
    dir_to_role = {role_dir_name(r): r for r in ROLES}
    for role_dir in sorted(x for x in root.iterdir() if x.is_dir() and x.name in dir_to_role):
        for run_dir in sorted(x for x in role_dir.iterdir() if x.is_dir()):
            fp = run_dir / "summary.json"
            if not fp.is_file():
                continue
            try:
                d = json.loads(fp.read_text(encoding="utf-8-sig"))
            except json.JSONDecodeError as e:
                bad.append((str(fp), [f"JSON 오류 {e}"]))
                continue
            probs = validate_summary(d)
            if not probs and d["role"] != dir_to_role[role_dir.name]:
                probs.append(f"폴더 역할({role_dir.name})과 role({d['role']})이 다름")
            if not probs and d["run_name"] != run_dir.name:
                probs.append(f"폴더 이름({run_dir.name})과 run_name({d['run_name']})이 다름")
            if probs:
                bad.append((str(fp), probs))
            else:
                d = dict(d)
                d["_path"] = run_dir.relative_to(root).as_posix()
                good.append(d)
    return good, bad


def build_index(generation: str, summaries: List[dict]) -> dict:
    runs = []
    for d in sorted(summaries, key=lambda x: (x["created_at"], x["run_name"])):
        runs.append({"run_name": d["run_name"], "role": d["role"], "revision": d["revision"],
                     "created_at": d["created_at"], "path": d["_path"] + "/summary.json",
                     "conditions": d["conditions"].get("names", []), "metrics": d["metrics"],
                     "scale": d["scale"]})
    return {"schema": INDEX_SCHEMA, "generation": generation, "run_count": len(runs), "runs": runs}


def load_index(path: Path) -> Optional[dict]:
    """인덱스를 읽는다. 없거나 형식이 다르면 None("저장된 결과 보기" 셀은 None이면 안내문을 보인다)."""
    fp = Path(path)
    if not fp.is_file():
        return None
    try:
        d = json.loads(fp.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError:
        return None
    return d if d.get("schema") == INDEX_SCHEMA else None


def index_rows(index: dict, role: Optional[str] = None, metrics: Optional[List[str]] = None) -> List[dict]:
    """표로 보일 행(역할 필터, 보일 지표 선택)."""
    metrics = metrics or ["d95_mean", "success_rate", "censor_rate", "horizon"]
    rows = []
    for r in index.get("runs", []):
        if role and r["role"] != role:
            continue
        row = {"run": r["run_name"], "role": r["role"], "revision": r["revision"], "created": r["created_at"],
               "conditions": ", ".join(r.get("conditions", []))}
        for m in metrics:
            row[m] = r.get("metrics", {}).get(m)
        rows.append(row)
    return rows


# ------------------------------------------------------------------------------------------------ 결과 접근(7절)
ACCESS_READ, ACCESS_GENERATED, ACCESS_MISSING = "read", "generated", "missing"


class AccessStatus(str):
    """`access_result`가 돌려주는 상태. 값은 ``"read"``, ``"generated"``, ``"missing"`` 중 하나이고(문자열과 같다),
    ``missing``일 때 ``message``에 무엇을 켜면 되는지 안내문이 들어 있다(다른 상태에서는 빈 문자열)."""

    message: str = ""

    def __new__(cls, value: str, message: str = "") -> "AccessStatus":
        obj = super().__new__(cls, value)
        obj.message = message
        return obj


_RESERVED_NAMES = frozenset(["CON", "PRN", "AUX", "NUL"] + [f"COM{i}" for i in range(1, 10)] + [f"LPT{i}" for i in range(1, 10)])


def _checked_relative(rel: Any) -> Tuple[str, bool]:
    """상대 경로 검사. (``/``로 정규화한 경로, 끝이 구분자였는지)를 돌려주고, 위반이면 ValueError."""
    try:
        text = os.fspath(rel)
    except TypeError as e:
        raise ValueError(f"rel은 경로 문자열이어야 한다: {rel!r}") from e
    if not isinstance(text, str):
        raise ValueError(f"rel은 문자열 경로여야 한다(바이트 불가): {rel!r}")
    if not text.strip():
        raise ValueError("rel이 비어 있다. root 아래의 상대 경로를 준다.")
    if "\x00" in text:
        raise ValueError("rel에 널 문자가 있다.")
    if ":" in text:
        raise ValueError(f"rel에 드라이브 문자나 ':'가 있다({text!r}). root 아래의 상대 경로만 쓴다.")
    if text.startswith(("/", "\\")):
        raise ValueError(f"rel이 절대 경로다({text!r}). root 아래의 상대 경로만 쓴다.")
    parts = [p for p in re.split(r"[\\/]+", text) if p not in ("", ".")]
    if ".." in parts:
        raise ValueError(f"rel에 '..'가 있다({text!r}). root 밖으로 나가는 경로는 쓰지 않는다.")
    if not parts:
        raise ValueError(f"rel({text!r})이 root 자신을 가리킨다. root 아래의 이름을 준다.")
    for part in parts:
        if part != part.rstrip(" ."):
            # Windows는 조각 끝의 공백과 점을 떼어 버려 '...'나 'a.'가 다른 폴더로 풀리거나 PermissionError가 난다(X9-06)
            raise ValueError(f"rel의 조각 {part!r} 끝에 공백이나 점이 있다({text!r}). 이름을 바꾼다.")
        if part.split(".")[0].upper() in _RESERVED_NAMES:
            # CON, NUL, LPT1 같은 Windows 장치 이름은 확장자가 붙어도 장치로 열린다. 이식성을 위해 어디서나 거부한다(X9-02)
            raise ValueError(f"rel의 조각 {part!r}은 Windows 예약 장치 이름이다({text!r}). 이름을 바꾼다.")
    return "/".join(parts), text.endswith(("/", "\\"))


def _nonempty(path: Path) -> bool:
    """파일이면 크기가 0보다 크고, 폴더면 항목이 하나 이상 있다."""
    try:
        if path.is_dir():
            return next(path.iterdir(), None) is not None
        return path.is_file() and path.stat().st_size > 0
    except OSError:
        return False


def _remove_partial(target: Path, keep_dir: bool, made: List[Path], keep_file: bool = False) -> None:
    """생성 실패 뒤 정리. 이 호출이 만든 폴더는 통째로 지우고, 이미 있던 폴더와 파일은 지우지 않는다.

    호출 전에 이미 있던 0바이트 파일(`keep_file`)은 지우지 않고 빈 내용으로 되돌린다(X9-03)."""
    if made:
        shutil.rmtree(made[0], ignore_errors=True)       # made[0] 아래는 이 호출이 새로 만든 것뿐이다
        return
    try:
        if keep_file and target.is_file() and not target.is_symlink():
            target.write_bytes(b"")
            return
        if target.is_dir() and not target.is_symlink():
            if keep_dir:                                 # 이미 있던 빈 폴더: 폴더는 두고 안에 쓴 것만 지운다
                for child in list(target.iterdir()):
                    if child.is_dir() and not child.is_symlink():
                        shutil.rmtree(child, ignore_errors=True)
                    else:
                        child.unlink()
            else:
                shutil.rmtree(target, ignore_errors=True)
        elif target.exists() or target.is_symlink():
            target.unlink()
    except OSError:
        pass


def access_result(root: Any, rel: Any, *, produce: Optional[Callable[[Path], Any]] = None, run: bool = False,
                  read: Optional[Callable[[Path], Any]] = None, label: str = "") -> Tuple[Any, AccessStatus]:
    """root 아래 상대 경로 rel의 결과에 접근한다(있으면 읽고, 없으면 생성, 저장, 읽기).

    1. rel이 절대 경로이거나 ``..``를 포함하거나 드라이브 문자(``:``)가 있으면 ValueError(root 밖은 만지지 않는다).
    2. ``root/rel``이 이미 있고 비어 있지 않으면(파일은 0바이트가 아니고, 폴더는 항목이 있다) ``read(경로)``로 읽어 돌려준다
       (계산하지 않고 ``produce``도 부르지 않는다). ``read``가 없으면 경로(``Path``)를 그대로 돌려준다.
    3. 없거나 비어 있으면: ``run``이 참이고 ``produce``가 있으면 폴더를 만들고(``rel``이 ``/``로 끝나면 그 폴더 자체, 아니면
       부모 폴더) ``produce(root/rel)``로 만들어 저장하게 한 뒤 저장된 결과를 ``read(경로)``로 다시 읽어 돌려준다.
       ``produce``가 예외를 내거나 아무것도 만들지 않으면 이 호출이 만든 폴더와 파일을 지우고(이미 있던 폴더는 지우지
       않는다) 예외를 다시 던진다.
    4. 없고 ``run``이 거짓이면(또는 ``produce``가 없으면) 아무것도 만들지 않고 ``(None, "missing")``을 돌려준다.
       상태 객체의 ``message``에 무엇을 켜면 되는지 안내문이 들어 있다(예외 없음).

    정리의 범위: 실패하면 **대상**(이 호출이 만든 폴더와 파일)만 지운다. ``produce``가 대상 밖(같은 폴더의 형제 파일 등)에 쓴 것은 지우지 않는다.
    ``rel``의 각 조각은 끝에 공백이나 점이 없어야 하고 Windows 예약 장치 이름(CON, NUL, COM1, LPT1 등)이 아니어야 한다. 같은 ``rel``을 둘 이상의
    스레드나 프로세스가 동시에 부르는 경우는 보장하지 않는다(노트북 한 커널에서 차례로 부른다고 가정한다).

    돌려주는 값: ``(값 또는 None, 상태)``. 상태는 ``"read"``, ``"generated"``, ``"missing"``이다.
    ``label``은 안내문에 쓰는 사람이 읽는 이름이다(예: ``"설계 행렬(SAVE_MATRIX=True로 저장)"``).
    """
    norm, dir_hint = _checked_relative(rel)
    base = Path(root)
    target = base.joinpath(*norm.split("/"))
    base_r = base.resolve()
    target_r = target.resolve()
    if target_r != base_r and base_r not in target_r.parents:
        raise ValueError(f"rel({norm!r})이 root 밖을 가리킨다(링크를 따라가면 {target_r}). root 아래만 허용한다.")
    reader = read if read is not None else (lambda p: p)
    if _nonempty(target):
        return reader(target), AccessStatus(ACCESS_READ)
    name = f"{label} " if label else ""
    if not run or produce is None:
        why = ("실행 스위치(run)가 꺼져 있다. 켜면 만들어 저장한 뒤 저장된 파일에서 읽는다" if produce is not None
               else "이 접근은 읽기 전용이다(만드는 함수 produce가 없다). 만드는 셀의 실행 스위치를 켜서 먼저 만든다")
        msg = (f"{label}: " if label else "") + f"저장된 결과가 없다({norm}). {why}."
        return None, AccessStatus(ACCESS_MISSING, msg)
    keep_dir = target.is_dir()                           # 이미 있는 빈 폴더
    keep_file = target.is_file()                         # 이미 있는 0바이트 파일(비어 있어 '없음'으로 본 것)
    made: List[Path] = []
    chain: List[Path] = []
    d = target if dir_hint else target.parent
    while not d.exists():
        chain.append(d)
        if d.parent == d:                                # 없는 드라이브 문자 등: 올라갈 곳이 없다(X9-01)
            raise OSError(f"root({base})의 어떤 상위 폴더도 존재하지 않는다. 드라이브나 경로를 확인한다.")
        d = d.parent
    try:
        for d in reversed(chain):
            d.mkdir()
            made.append(d)
        produce(target)
        if not _nonempty(target):
            raise RuntimeError(f"{name}만드는 함수가 {norm}에 아무것도 저장하지 않았다.")
    except BaseException:
        _remove_partial(target, keep_dir, made, keep_file)
        raise
    return reader(target), AccessStatus(ACCESS_GENERATED)
