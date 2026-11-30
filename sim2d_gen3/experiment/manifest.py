"""실행 정체성 manifest(X4a-04 수정, 2026-11-19).

spec 해시(``spec_sha256``)는 설정만 담는다. 같은 해시라도 (1) 환경변수나 ``course.suite_dir``가 가리키는 지도 스위트 내용,
(2) 실행 중 ``levels.register_condition(..., replace=True)`` 같은 전역 변경으로 해석된 링크 조건, (3) 링크·전송·환경·학습기
소스가 다르면 다른 실험이다. ``run_manifest(spec)``는 이 세 가지를 **내용 해시**로 묶는다.

구성(``hashed``에 들어간 것만 ``manifest_sha256``에 들어간다)
------------------------------------------------------------
* ``suite``: ``catalog.json``, ``catalog_external.json``, ``bundle_manifest.json``의 내용 SHA-256(없으면 "MISSING")과, 사용 집합별
  (지도 id, ``prepared_sha256``) 목록의 해시. 지도 NPZ 파일 자체는 다시 읽지 않는다: ``bundle_manifest.json``이 모든 NPZ의
  SHA-256을 담고 ``map_suite.load_map``이 지도를 열 때마다 ``prepared_sha256``과 대조하므로, 이 해시가 같으면 학습·평가가 연
  지도 내용이 같다. 보류 집합(``test_*``)의 id 목록은 ``include_held_out=True``(동결 기록으로 연 평가)일 때만 넣는다(목록만
  읽고 지도 픽셀은 열지 않는다).
* ``link``: 평가 조건 이름 -> (프로필, 규약, 인코딩, 정보 구조, 프로필 파라미터 해시, 규약 덮어쓰기)와 학습 프로필 파라미터 해시.
  ``levels.LEVELS``의 전역 변경은 이 해석 결과로 드러난다. 쓰지 않는 조건의 등록·변경은 manifest를 바꾸지 않는다(기록용
  ``levels_table_sha256``에만 반영).
* ``source``: ``SOURCE_FILES``(아래 명시 목록)의 내용 해시 목록의 해시.

``record``(해시 밖, 기록용): 해석된 스위트 절대 경로와 출처(``course.suite_dir`` 또는 환경변수 이름), 관련 환경변수 값, 파일별
해시. 절대 경로는 해시에 넣지 않는다(같은 내용을 다른 위치에 두어도 같은 manifest).

평가 조건 전용 해시(F4, 2026-11-19)
-----------------------------------
``run_manifest``는 학습 정체성(학습 링크 분포 포함)이라 같은 평가 조건에서도 학습 정책 행과 기준선 행의 값이 다르다.
:func:`eval_condition_sha256`은 평가 조건만 담는다(지도 집합, 해석된 평가 링크 조건, 평가에 영향을 주는 환경 설정, 환경·링크·
전송·지표 소스). 학습 링크 분포, 학습 시드, 모델 구조, 방법 모듈 옵션, 학습기·모듈 소스는 넣지 않는다. 결과 행 키는
``eval_condition_sha256``이며 ``eval_suite.eval_condition_of``와 ``learn.evaluate.evaluate_policy``가 이 함수로 채운다.

F5 수정(감사 X5, 2026-11-19)
----------------------------
* X5-01: 저장된 manifest가 없거나(None), 빈 사전이거나, 필수 구획(``format``, ``suite``의 카탈로그 해시와 집합,
  ``link``의 조건과 학습 분포, ``source``의 파일 해시)이 빠진 부분 manifest는 **기본 거부**한다
  (:func:`check_manifest`의 ``missing``/``partial``). 명시적 호환 옵션(``allow_mismatch=True``, CLI
  ``--allow-manifest-mismatch``, 평가 하네스 환경변수 ``MA_SLAM_GEN3_ALLOW_MANIFEST_MISMATCH=1``)일 때만 통과하고, 호출자는
  결과 행에 :data:`MANIFEST_STATUS_KEY`(``ok``/``missing``/``partial``/``mismatch_allowed``)를 남긴다. 옵션 하나가 부재, 부분
  누락, 불일치를 모두 허용하며 무엇을 허용했는지는 상태 값이 구별한다.
* X5-02: 소스 해시를 줄바꿈 정규화(CRLF를 LF로 바꾼 뒤 SHA-256, :func:`source_identity_normalized`)로 계산한다.
  ``hashed.source``에 ``source_hash_scheme``(:data:`SOURCE_HASH_SCHEME`)을 넣고 원시 바이트 해시는 ``record.source_files_raw``에
  보관만 한다. 방식 필드가 없는 옛 manifest(원시 바이트 해시)는 파일별로 지금 파일의 원시, LF, CRLF 판 해시 중 하나와 같으면
  같은 텍스트로 본다(:func:`changed_source_files`). 평가 조건 해시도 정규화 해시를 쓰며 결과 행에 ``eval_condition_scheme``
  (:data:`EVAL_CONDITION_SCHEME`)을 남긴다. 이 필드가 없는 행은 옛 방식이다(benchmark는 방식이 다른 행을 섞으면 차단한다).

numpy·torch를 임포트하지 않는다(링크 프로필 파라미터를 읽을 때 ``sim2d_gen3.link_profiles``만 불러온다).
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_FORMAT = "gen2_run_manifest_v1"
SUITE_ENV_VARS = ("MA_SLAM_GEN3_SUITE_DIR", "MA_SLAM_SUITE_V2_ROOT", "MA_SLAM_LARGE_MAP_ROOT")
RECORD_ENV_VARS = SUITE_ENV_VARS + ("MA_SLAM_GEN3_OUT_ROOT",)
CATALOG_FILES = ("catalog.json", "catalog_external.json", "bundle_manifest.json")
#: [F5] Arena 산업 OOD 카탈로그. 파일이 있을 때만 해시와 기록에 들어간다(다른 스위트 위치에서도 같은 코드가 동작).
OPTIONAL_CATALOG_FILES = ("catalog_arena.json",)
V1_SPLIT = {"train_v2": "train", "val_v2": "validation", "test_id": "test_id", "test_family": "test_family",
            "test_arena": "test_industrial_sim"}
HELD_OUT_PREFIX = "test_"

#: 소스 버전 해시에 넣는 파일(프로젝트 루트 기준). 링크·전송·환경·기준선·평가 하네스·학습기 핵심과 그것이 부르는 봉인 소스.
SOURCE_FILES: Tuple[str, ...] = (
    # 봉인 소스(B0 래퍼와 정책 입력 크기, 원본 환경)
    "env.py", "train.py", "model.py", "episode_runtime.py",
    "sim2d/comm.py", "sim2d/coordination.py", "sim2d/faults.py", "sim2d/presets.py", "sim2d/external_maps.py",
    "sim2d/component_maps.py", "sim2d/research_environments.py",
    "scripts/posttraining_frontier.py",              # R1 교사
    # gen3 링크·전송·환경·지도·기준선·지표
    "sim2d_gen3/env.py", "sim2d_gen3/share.py", "sim2d_gen3/link_model.py", "sim2d_gen3/link_profiles.py", "sim2d_gen3/transport.py",
    "sim2d_gen3/map_suite.py", "sim2d_gen3/baselines.py", "sim2d_gen3/metrics.py",
    "scripts/gen3/eval_suite.py",
    # 설정층에서 실행 동작에 들어가는 것
    "sim2d_gen3/experiment/levels.py", "sim2d_gen3/experiment/budget.py", "sim2d_gen3/experiment/registry.py",
    # 학습기
    "sim2d_gen3/learn/assembly.py", "sim2d_gen3/learn/buffer.py", "sim2d_gen3/learn/capacity.py",
    "sim2d_gen3/learn/env_factory.py", "sim2d_gen3/learn/evaluate.py", "sim2d_gen3/learn/policies.py",
    "sim2d_gen3/learn/ppo.py", "sim2d_gen3/learn/protocols.py", "sim2d_gen3/learn/rollout.py",
    "sim2d_gen3/learn/spec_adapter.py", "sim2d_gen3/learn/state_io.py", "sim2d_gen3/learn/trainer.py",
    "sim2d_gen3/learn/run.py",
    "sim2d_gen3/learn/modules/b0.py", "sim2d_gen3/learn/modules/bc_runner.py", "sim2d_gen3/learn/modules/m1_nodes.py",
    "sim2d_gen3/learn/modules/m2_guidance.py", "sim2d_gen3/learn/modules/m3_privileged.py",
    "sim2d_gen3/learn/modules/m5_partition_mask.py", "sim2d_gen3/learn/modules/m7_degradation.py",
    "sim2d_gen3/learn/modules/r1_teacher.py",
)

_FILE_CACHE: Dict[Tuple[str, int, int], str] = {}
_VARIANT_CACHE: Dict[Tuple[str, int, int], Tuple[str, str, str]] = {}

#: [F5 X5-02] 소스 비교 해시 방식: 텍스트 소스의 CRLF를 LF로 바꾼 뒤 SHA-256.
SOURCE_HASH_SCHEME = "lf-normalized-v1"
#: 방식 필드가 없는 옛 manifest·결과 행의 표지(원시 바이트 소스 해시).
LEGACY_SOURCE_SCHEME = "legacy-raw"
#: [F5 X5-01] 결과 행의 manifest 검증 상태 키와 값. 비학습 기준선과 메모리 안 정책(학습 중 선택 평가)은 ``not_applicable``.
MANIFEST_STATUS_KEY = "manifest_status"
MANIFEST_STATUSES = ("ok", "missing", "partial", "mismatch_allowed", "not_applicable")
#: 검증 불가로 표시하는 상태(benchmark 무결성 표의 "검증 불가", 목표 판정 불가).
UNVERIFIED_MANIFEST_STATUSES = ("missing", "partial", "mismatch_allowed")


class ManifestMismatchError(RuntimeError):
    """저장된 manifest와 지금 계산한 manifest가 다를 때, 또는 저장된 manifest가 없거나 필수 구획이 빠졌을 때(F5)."""


def _sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha_json(obj: Any) -> str:
    return _sha_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str).encode())


def file_sha256(path: Path) -> str:
    """파일 내용 SHA-256(경로·크기·수정 시각으로 캐시). 없으면 ``"MISSING"``."""
    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        return "MISSING"
    key = (str(path.resolve()), int(st.st_size), int(st.st_mtime_ns))
    if key not in _FILE_CACHE:
        _FILE_CACHE[key] = _sha_bytes(path.read_bytes())
    return _FILE_CACHE[key]


def normalize_newlines(data: bytes) -> bytes:
    """[F5 X5-02] 텍스트 소스 비교용 정규화: CRLF를 LF로 바꾼다(다른 바이트는 그대로)."""
    return bytes(data).replace(b"\r\n", b"\n")


def file_hash_variants(path: Path) -> Tuple[str, str, str]:
    """(원시 바이트, LF 정규화, CRLF 판) SHA-256. 없으면 세 값 모두 ``"MISSING"``. CRLF 판은 LF 정규화 내용의 LF를 모두 CRLF로
    바꾼 것이다(옛 manifest가 CRLF로 체크아웃된 컴퓨터에서 기록된 경우와 비교)."""
    path = Path(path)
    try:
        st = path.stat()
    except OSError:
        return ("MISSING", "MISSING", "MISSING")
    key = (str(path.resolve()), int(st.st_size), int(st.st_mtime_ns))
    if key not in _VARIANT_CACHE:
        raw = path.read_bytes()
        lf = normalize_newlines(raw)
        _VARIANT_CACHE[key] = (_sha_bytes(raw), _sha_bytes(lf), _sha_bytes(lf.replace(b"\n", b"\r\n")))
    return _VARIANT_CACHE[key]


def file_sha256_normalized(path: Path) -> str:
    """[F5 X5-02] 줄바꿈 정규화(CRLF -> LF) 뒤 SHA-256. 없으면 ``"MISSING"``."""
    return file_hash_variants(path)[1]


# ---------------------------------------------------------------------------------------------------- 입력 정리
def _sections(spec: Any) -> Dict[str, Any]:
    if hasattr(spec, "budget_inputs") and hasattr(spec, "course"):          # LearnConfig
        return {"team": spec.team, "course": spec.course, "link": spec.link, "suite_dir": spec.suite_dir,
                "suite_dir_source": spec.suite_dir_source}
    if hasattr(spec, "to_dict") and not isinstance(spec, Mapping):           # ExperimentSpec
        from .spec import resolve_suite_dir
        path, source = resolve_suite_dir(spec)
        d = spec.to_dict()
        return {"team": d["team"], "course": d["course"], "link": d["link"], "suite_dir": path, "suite_dir_source": source}
    if isinstance(spec, Mapping):
        from .spec import resolve_suite_dir
        course = dict(spec.get("course") or {})
        from types import SimpleNamespace
        path, source = resolve_suite_dir(SimpleNamespace(
            suite_dir=course.get("suite_dir"), suite_name=course.get("suite_name", "scale_suite_v2_20261118")))
        return {"team": dict(spec.get("team") or {}), "course": course, "link": dict(spec.get("link") or {}),
                "suite_dir": path, "suite_dir_source": source}
    raise TypeError(f"spec must be ExperimentSpec, LearnConfig or a mapping, got {type(spec).__name__}")


# ---------------------------------------------------------------------------------------------------- 지도 스위트
def _catalog_records(root: Path) -> List[Mapping[str, Any]]:
    out: List[Mapping[str, Any]] = []
    for name in ("catalog.json", "catalog_external.json") + OPTIONAL_CATALOG_FILES:
        p = root / name
        if p.is_file():
            out += list(json.loads(p.read_text(encoding="utf-8")).get("records") or [])
    return out


def _set_of(record: Mapping[str, Any]) -> Optional[str]:
    if record.get("suite_set"):
        return str(record["suite_set"])
    inv = {v: k for k, v in V1_SPLIT.items()}
    return inv.get(str(record.get("split")))


def suite_identity(root: Path, sets: Iterable[str], *, team_profile: Optional[int] = None,
                   families: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """지도 스위트 내용 정체성. 집합별로 ``agents_profile``(None 또는 ``team_profile``)과 ``families`` 거름 뒤의
    (id, prepared_sha256) 정렬 목록 해시."""
    root = Path(root)
    files = {name: file_sha256(root / name) for name in CATALOG_FILES}
    for name in OPTIONAL_CATALOG_FILES:                 # [F5] 있을 때만
        if (root / name).is_file():
            files[name] = file_sha256(root / name)
    records = _catalog_records(root)
    out_sets: Dict[str, Dict[str, Any]] = {}
    fam = set(families) if families else None
    for s in sorted(set(sets)):
        pairs = sorted((str(r["id"]), str(r.get("prepared_sha256") or r.get("sha256") or ""))
                       for r in records if _set_of(r) == s
                       and (team_profile is None or r.get("agents_profile") in (None, team_profile))
                       and (fam is None or r.get("family") in fam))
        out_sets[s] = {"n_maps": len(pairs), "ids_sha256": _sha_json(pairs)}
    return {"catalog_files_sha256": files, "sets": out_sets}


# ---------------------------------------------------------------------------------------------------- 링크 조건
def profile_sha256(name: str) -> str:
    """링크 프로필의 파라미터 해시(``link_profiles.get_profile``이 만드는 값)."""
    from sim2d_gen3 import link_profiles as lp
    try:
        prof = lp.get_profile(name)
    except KeyError:
        return "UNKNOWN_PROFILE"
    data = dataclasses.asdict(prof) if dataclasses.is_dataclass(prof) else dict(vars(prof))
    return _sha_json(data)


def link_identity(link: Mapping[str, Any], conditions: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """평가 조건(이름 -> 해석 결과)과 학습 프로필 파라미터. ``conditions``를 주지 않으면 ``link.eval_conditions``."""
    from . import levels
    names = list(conditions if conditions is not None else (link.get("eval_conditions") or []))
    custom = link.get("custom_conditions") or None
    conds: Dict[str, Any] = {}
    for name in sorted(set(names)):
        try:
            c = levels.get_condition(str(name), custom)
        except (KeyError, ValueError) as exc:
            conds[str(name)] = {"error": str(exc)}
            continue
        conds[str(name)] = {"profile": c.profile, "protocol": c.protocol, "encoding": c.encoding,
                            "info_structure": c.info_structure, "profile_sha256": profile_sha256(c.profile),
                            "protocol_overrides": levels.protocol_overrides(c)}
    train = {"profiles": {p: profile_sha256(p) for p in sorted(link.get("train_profiles") or [])},
             "protocols": sorted(link.get("train_protocols") or []), "encoding": link.get("train_encoding"),
             "protocol_overrides": {p: levels.protocol_overrides(p) for p in sorted(link.get("train_profiles") or [])}}
    return {"conditions": conds, "train": train}


def levels_table_sha256() -> str:
    from . import levels
    return _sha_json({k: v.as_dict() for k, v in sorted(levels.LEVELS.items())})


# ---------------------------------------------------------------------------------------------------- 소스
def source_identity(files: Sequence[str] = SOURCE_FILES) -> Tuple[str, Dict[str, str]]:
    """원시 바이트 해시(옛 방식, F5 뒤에는 기록용). 줄바꿈만 다른 같은 텍스트도 다른 값이 된다."""
    per = {f: file_sha256(PROJECT_ROOT / f) for f in files}
    return _sha_json(sorted(per.items())), per


def source_identity_normalized(files: Sequence[str] = SOURCE_FILES) -> Tuple[str, Dict[str, str]]:
    """[F5 X5-02] 줄바꿈 정규화 해시(:data:`SOURCE_HASH_SCHEME`). 재개·평가의 기본 비교와 평가 조건 해시가 쓴다. 같은 텍스트를
    LF와 CRLF로 저장한 사본은 같은 값, 한 글자라도 바꾸면 다른 값이다."""
    per = {f: file_sha256_normalized(PROJECT_ROOT / f) for f in files}
    return _sha_json(sorted(per.items())), per


# ---------------------------------------------------------------------------------------------------- manifest
def run_manifest(spec: Any, *, purpose: str = "train", sets: Optional[Sequence[str]] = None,
                 conditions: Optional[Sequence[str]] = None, include_held_out: bool = False,
                 include_source: bool = True) -> Dict[str, Any]:
    """실행 정체성 manifest. ``purpose``: ``train``(학습 집합·선택 집합), ``eval``(``sets``로 준 평가 집합).

    ``sets``를 주지 않으면 학습은 ``course.train_set``과 ``course.select_set``, 평가는 ``course.eval_sets``. 보류 집합은
    ``include_held_out=True``일 때만 id 목록을 넣는다."""
    sec = _sections(spec)
    course, link, team = sec["course"], sec["link"], sec["team"]
    if sets is None:
        sets = ([course.get("train_set"), course.get("select_set")] if purpose == "train"
                else list(course.get("eval_sets") or []))
    sets = [s for s in sets if s]
    skipped = [s for s in sets if str(s).startswith(HELD_OUT_PREFIX) and not include_held_out]
    sets = [s for s in sets if s not in skipped]
    root = Path(sec["suite_dir"])
    profile = team.get("suite_team_profile")
    hashed: Dict[str, Any] = {
        "format": MANIFEST_FORMAT,
        "suite": suite_identity(root, sets, team_profile=None if profile is None else int(profile),
                                families=course.get("families")),
        "link": link_identity(link, conditions),
    }
    record: Dict[str, Any] = {"suite_dir": str(root), "suite_dir_source": sec["suite_dir_source"],
                              "env": {v: os.environ.get(v) for v in RECORD_ENV_VARS if os.environ.get(v)},
                              "held_out_sets_not_listed": skipped, "levels_table_sha256": levels_table_sha256(),
                              "purpose": purpose}
    if include_source:
        src, per = source_identity_normalized()                       # [F5 X5-02]
        hashed["source"] = {"files_sha256": src, "n_files": len(per), "source_hash_scheme": SOURCE_HASH_SCHEME}
        record["source_files"] = per                                   # 정규화 해시(비교용)
        record["source_files_raw"] = source_identity()[1]              # 원시 바이트 해시(보관만)
    return {"manifest_sha256": _sha_json(hashed), "hashed": hashed, "record": record}


# ---------------------------------------------------------------------------------------------------- 평가 조건 전용 해시(F4)
#: 평가 조건 해시 형식. 행 키 이름은 :data:`EVAL_CONDITION_KEY`.
EVAL_CONDITION_FORMAT = "gen2_eval_condition_v1"
EVAL_CONDITION_KEY = "eval_condition_sha256"
#: [F5 X5-02] 평가 조건 해시 방식의 행 키와 값. 키가 없는 행은 옛 방식(원시 바이트 소스 해시, :data:`LEGACY_SOURCE_SCHEME`).
EVAL_CONDITION_SCHEME_KEY = "eval_condition_scheme"
EVAL_CONDITION_SCHEME = SOURCE_HASH_SCHEME
#: 평가 조건 해시에 넣는 소스(환경·링크·전송·지도·지표·평가 하네스·조건 해석). **학습기(``sim2d_gen3/learn/``)·방법 모듈·
#: 기준선 정책·봉인 학습기(``train.py``, ``model.py``)는 넣지 않는다**: 모델 구조나 학습기가 달라도 평가 조건은 같아야 한다.
EVAL_CONDITION_SOURCE_FILES: Tuple[str, ...] = (
    "env.py", "sim2d/comm.py", "sim2d/coordination.py", "sim2d/faults.py", "sim2d/presets.py", "sim2d/external_maps.py",
    "sim2d/component_maps.py", "sim2d/research_environments.py",
    "sim2d_gen3/env.py", "sim2d_gen3/share.py", "sim2d_gen3/link_model.py", "sim2d_gen3/link_profiles.py", "sim2d_gen3/transport.py",
    "sim2d_gen3/map_suite.py", "sim2d_gen3/metrics.py", "sim2d_gen3/experiment/levels.py",
    "scripts/gen3/eval_suite.py",
)
#: 에피소드 실현 조건(``eval_suite.episode_conditions``)에서 평가 조건 해시에 넣는 키. 지도별 값(``map_sha256``,
#: ``map_content_sha256``: 지도 집합 해시가 대신함), 에피소드별 링크 실현값(``link_profile_hash``: 이름으로 해석한 프로필
#: 파라미터 해시가 대신함), 정책 입력 형식(``obs_mode``, ``neighbor_obs``, ``knn_k``, ``knn_radius``, ``aux_obs``: 모델 구조)은
#: 넣지 않는다.
EVAL_EPISODE_KEYS: Tuple[str, ...] = (
    "local_window", "lidar_radius_cells", "lidar_rays", "max_travel_per_decision", "micro_step_s", "horizon",
    "target_coverage", "num_agents", "spawn_mode", "reward_config_sha256", "rules_config", "protocol_config_sha256",
    "information_structure", "fault_config_sha256",
)


def _norm(v: Any) -> Any:
    """해시용 정규화: 실수는 9자리 반올림(NaN·무한은 문자열), 사전·목록은 재귀."""
    if isinstance(v, bool) or v is None or isinstance(v, (int, str)):
        return v
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")):
            return repr(v)
        return round(v, 9)
    if isinstance(v, Mapping):
        return {str(k): _norm(x) for k, x in sorted(v.items(), key=lambda kv: str(kv[0]))}
    if isinstance(v, (list, tuple)):
        return [_norm(x) for x in v]
    try:                                          # numpy 스칼라(임포트하지 않고 처리)
        return _norm(v.item())
    except Exception:  # noqa: BLE001
        return str(v)


def eval_condition_identity(*, split: str, maps: Mapping[str, Mapping[str, Any]], profile: str, protocol: str,
                            encoding: Optional[str], info_structure: Optional[str],
                            conditions: Mapping[str, Any], include_source: bool = True) -> Dict[str, Any]:
    """평가 조건 정체성(해시에 들어가는 내용). :func:`eval_condition_sha256`이 이것을 해시한다.

    * ``maps``: 이 평가에 **실제로 쓴** 지도 id -> 카탈로그 기록(``prepared_sha256`` 또는 ``sha256``). (id, 파일 해시) 정렬
      목록의 해시와 집합 이름이 들어간다. ``map_suite.load_map``이 열 때마다 파일 해시를 대조하므로 이 해시가 같으면 지도
      내용이 같다.
    * 링크 조건: 이름으로 해석한 프로필 파라미터 해시(:func:`profile_sha256`), 규약, 인코딩, 정보 구조.
    * ``conditions``: 결과 행의 실현 조건(``eval_suite.episode_conditions``)에서 :data:`EVAL_EPISODE_KEYS`만(지평, 목표 탐색률,
      규칙 A·B 설정, 팀 크기, 배치, 창, 센서 반경·광선 수, 이동량, 마이크로스텝, 보상 설정 해시, 실현 규약 설정 해시, 고장
      설정 해시).
    * ``source``: :data:`EVAL_CONDITION_SOURCE_FILES`의 내용 해시(학습기·모듈·기준선 정책 소스 제외).

    넣지 않는 것: 학습 링크 분포, 학습 시드, 모델 구조, 방법 모듈 옵션, 디코더(행의 ``decoder`` 열이 따로 있다)."""
    pairs = sorted((str(i), str((r or {}).get("prepared_sha256") or (r or {}).get("sha256") or ""))
                   for i, r in maps.items())
    ident: Dict[str, Any] = {
        "format": EVAL_CONDITION_FORMAT,
        "maps": {"split": str(split), "n_maps": len(pairs), "ids_sha256": _sha_json(pairs)},
        "link": {"profile_sha256": profile_sha256(str(profile)), "protocol": str(protocol),
                 "encoding": None if encoding is None else str(encoding),
                 "info_structure": None if info_structure is None else str(info_structure)},
        "episode": {k: _norm(conditions.get(k)) for k in EVAL_EPISODE_KEYS},
    }
    if include_source:
        ident["source"] = source_identity_normalized(EVAL_CONDITION_SOURCE_FILES)[0]     # [F5 X5-02] 줄바꿈 정규화
        ident["source_hash_scheme"] = SOURCE_HASH_SCHEME
    return ident


def eval_condition_sha256(*, split: str, maps: Mapping[str, Mapping[str, Any]], profile: str, protocol: str,
                          encoding: Optional[str], info_structure: Optional[str],
                          conditions: Optional[Mapping[str, Any]], include_source: bool = True) -> Optional[str]:
    """[F4] 평가 조건 전용 해시. 같은 평가 조건이면 학습된 정책 행(``learn.evaluate``)과 비학습 기준선 행(``eval_suite``)이
    같은 값이다(두 경로가 이 함수를 부른다). 학습 정체성은 ``run_manifest_sha256``이 따로 담는다. 실현 조건(``conditions``)이
    없으면 None."""
    if not conditions:
        return None
    return _sha_json(eval_condition_identity(split=split, maps=maps, profile=profile, protocol=protocol,
                                             encoding=encoding, info_structure=info_structure, conditions=conditions,
                                             include_source=include_source))


def diff_manifests(saved: Mapping[str, Any], current: Mapping[str, Any], *,
                   parts: Sequence[str] = ("suite", "link", "source")) -> List[str]:
    """다른 부분 이름 목록(예: ``suite.catalog_files_sha256``, ``link.conditions.nominal``, ``source``). 같으면 빈 목록.
    ``suite.sets``는 두 쪽에 모두 있는 집합만 비교한다(평가가 다른 집합을 더 써도 학습 집합 동일성은 비교된다)."""
    a, b = saved.get("hashed") or {}, current.get("hashed") or {}
    out: List[str] = []
    if "suite" in parts:
        sa, sb = a.get("suite") or {}, b.get("suite") or {}
        if sa.get("catalog_files_sha256") != sb.get("catalog_files_sha256"):
            out.append("suite.catalog_files_sha256")
        for s in sorted(set(sa.get("sets") or {}) & set(sb.get("sets") or {})):
            if sa["sets"][s] != sb["sets"][s]:
                out.append(f"suite.sets.{s}")
    if "link" in parts:
        la, lb = a.get("link") or {}, b.get("link") or {}
        if la.get("train") != lb.get("train"):
            out.append("link.train")
        ca, cb = la.get("conditions") or {}, lb.get("conditions") or {}
        for n in sorted(set(ca) & set(cb)):
            if ca[n] != cb[n]:
                out.append(f"link.conditions.{n}")
    if "source" in parts and a.get("source") is not None and b.get("source") is not None:
        if source_scheme(saved) == source_scheme(current):
            if (a.get("source") or {}).get("files_sha256") != (b.get("source") or {}).get("files_sha256"):
                out.append("source")
        elif changed_source_files(saved, current):      # [F5 X5-02] 방식이 다르면 파일별로 줄바꿈을 무시하고 비교
            out.append("source")
    return out


def source_scheme(manifest: Mapping[str, Any]) -> str:
    """[F5 X5-02] manifest의 소스 해시 방식. 필드가 없으면 옛 방식(:data:`LEGACY_SOURCE_SCHEME`)."""
    src = ((manifest or {}).get("hashed") or {}).get("source") or {}
    return str(src.get("source_hash_scheme") or LEGACY_SOURCE_SCHEME)


def _file_matches(saved_hash: Optional[str], rel: str, scheme: str) -> bool:
    """저장된 파일 해시가 지금 파일과 같은 텍스트인가. 새 방식은 정규화 해시끼리, 옛 방식은 지금 파일의 원시·LF·CRLF 판 중
    하나와 같으면 같다(같은 텍스트를 다른 줄바꿈으로 기록한 경우를 구별하지 않는다)."""
    raw, lf, crlf = file_hash_variants(PROJECT_ROOT / rel)
    if scheme == SOURCE_HASH_SCHEME:
        return saved_hash == lf
    return saved_hash in (raw, lf, crlf)


def changed_source_files(saved: Mapping[str, Any], current: Mapping[str, Any]) -> List[str]:
    """바뀐 소스 파일(줄바꿈 차이는 무시). 저장 쪽 방식(새 방식이면 정규화 해시, 옛 방식이면 원시 해시)에 맞춰 비교한다.
    ``current``는 지금 프로젝트 소스로 계산한 manifest여야 한다(옛 방식 비교는 지금 파일을 다시 읽는다)."""
    pa = (saved.get("record") or {}).get("source_files") or {}
    pb = (current.get("record") or {}).get("source_files") or {}
    scheme = source_scheme(saved)
    if scheme == source_scheme(current):
        return sorted(f for f in set(pa) | set(pb) if pa.get(f) != pb.get(f))
    out = [f for f in set(pa) | set(pb) if f not in pa or f not in pb]
    out += [f for f in set(pa) & set(pb) if not _file_matches(pa.get(f), f, scheme)]
    return sorted(set(out))


def manifest_problems(saved: Any, *, parts: Sequence[str] = ("suite", "link", "source")) -> Tuple[str, List[str]]:
    """[F5 X5-01] 저장된 manifest의 구조 점검. (상태, 빠진 항목). 상태는 ``present``(필수 구획 모두 있음), ``missing``(None,
    빈 사전, 사전이 아님, ``hashed`` 없음), ``partial``(형식이 다르거나 ``parts``의 필수 항목이 빠짐)."""
    if not isinstance(saved, Mapping) or not saved:
        return "missing", ["run_manifest"]
    hashed = saved.get("hashed")
    if not isinstance(hashed, Mapping) or not hashed:
        return "missing", ["hashed"]
    gaps: List[str] = []
    if hashed.get("format") != MANIFEST_FORMAT:
        gaps.append(f"hashed.format(={hashed.get('format')!r})")
    if "suite" in parts:
        suite = hashed.get("suite")
        if not isinstance(suite, Mapping):
            gaps.append("hashed.suite")
        else:
            if not isinstance(suite.get("catalog_files_sha256"), Mapping) or not suite.get("catalog_files_sha256"):
                gaps.append("hashed.suite.catalog_files_sha256")
            if not isinstance(suite.get("sets"), Mapping):
                gaps.append("hashed.suite.sets")
    if "link" in parts:
        link = hashed.get("link")
        if not isinstance(link, Mapping):
            gaps.append("hashed.link")
        else:
            for k in ("conditions", "train"):
                if not isinstance(link.get(k), Mapping):
                    gaps.append(f"hashed.link.{k}")
    if "source" in parts:
        src = hashed.get("source")
        if not isinstance(src, Mapping) or not isinstance(src.get("files_sha256"), str) or not src.get("files_sha256"):
            gaps.append("hashed.source.files_sha256")
        elif source_scheme(saved) != SOURCE_HASH_SCHEME:
            per = (saved.get("record") or {}).get("source_files")
            if not isinstance(per, Mapping) or not per:      # 옛 방식은 파일별 해시가 있어야 줄바꿈을 무시하고 비교할 수 있다
                gaps.append("record.source_files(옛 방식 비교에 필요)")
    return ("partial" if gaps else "present"), gaps


def check_manifest(saved: Any, current: Mapping[str, Any], *,
                   parts: Sequence[str] = ("suite", "link", "source")) -> Dict[str, Any]:
    """[F5] 저장된 manifest 검사 결과(오류를 내지 않는다). ``status``: ``ok``, ``missing``, ``partial``, ``mismatch``.
    ``diff``: 다른 부분, ``missing``: 빠진 항목, ``source_scheme``: 저장 쪽 소스 해시 방식, ``changed_files``: 바뀐 소스."""
    state, gaps = manifest_problems(saved, parts=parts)
    if state != "present":
        return {"status": state, "diff": [], "missing": gaps, "source_scheme": None, "changed_files": []}
    diff = diff_manifests(saved, current, parts=parts)
    files = changed_source_files(saved, current) if "source" in diff else []
    return {"status": "mismatch" if diff else "ok", "diff": diff, "missing": [], "source_scheme": source_scheme(saved),
            "changed_files": files}


def verify_manifest_status(saved: Any, current: Mapping[str, Any], *, allow_mismatch: bool = False,
                           what: str = "run", parts: Sequence[str] = ("suite", "link", "source")) -> Dict[str, Any]:
    """[F5 X5-01] :func:`check_manifest`에 거부 정책을 적용한다. 부재(``missing``), 부분 누락(``partial``), 불일치는 기본
    ``ManifestMismatchError``이고, ``allow_mismatch=True``(명시적 호환 옵션)일 때만 통과한다. 돌려주는 사전의
    ``manifest_status``는 결과 행에 남길 값(``ok``, ``missing``, ``partial``, ``mismatch_allowed``)이다."""
    chk = check_manifest(saved, current, parts=parts)
    st = chk["status"]
    if st == "ok":
        return dict(chk, manifest_status="ok")
    if not allow_mismatch:
        if st == "missing":
            text = (f"{what}: 저장된 실행 manifest가 없다({', '.join(chk['missing'])}). 지도 내용·링크 조건·소스가 학습 때와 같은지 "
                    "확인할 수 없어 기본으로 거부한다")
        elif st == "partial":
            text = (f"{what}: 저장된 실행 manifest의 필수 항목이 빠졌다({', '.join(chk['missing'])}). 빠진 구획은 비교할 수 없어 "
                    "기본으로 거부한다")
        else:
            files = chk["changed_files"]
            text = (f"{what}: 저장된 실행 manifest와 지금 해석한 지도 내용·링크 조건·소스가 다르다({', '.join(chk['diff'])}"
                    + (f"; 바뀐 소스 파일 {files}" if files else "") + "). 같은 실험으로 이어 쓸 수 없다")
        raise ManifestMismatchError(
            text + ". 바뀐 내용이 의도라면 새 이름으로 학습하거나, 검증 불가를 알고 진행할 때만 --allow-manifest-mismatch(평가 "
            "하네스는 환경변수 MA_SLAM_GEN3_ALLOW_MANIFEST_MISMATCH=1)를 준다. 그 결과 행은 manifest_status가 "
            f"'{'mismatch_allowed' if st == 'mismatch' else st}'로 남고 노트북 13 무결성 표에서 검증 불가로 표시된다.")
    return dict(chk, manifest_status="mismatch_allowed" if st == "mismatch" else st)


def verify_manifest(saved: Optional[Mapping[str, Any]], current: Mapping[str, Any], *, allow_mismatch: bool = False,
                    what: str = "run", parts: Sequence[str] = ("suite", "link", "source")) -> List[str]:
    """저장된 manifest와 비교한다(:func:`verify_manifest_status`의 차이 목록판). 다르거나, 없거나(F5), 필수 항목이 빠지면(F5)
    ``ManifestMismatchError``. ``allow_mismatch=True``면 통과하고 차이 목록을 돌려준다: 없으면 ``["no_saved_manifest"]``, 부분
    누락이면 ``["partial_manifest:<항목>", ...]``, 같으면 빈 목록."""
    out = verify_manifest_status(saved, current, allow_mismatch=allow_mismatch, what=what, parts=parts)
    if out["status"] == "missing":
        return ["no_saved_manifest"]
    if out["status"] == "partial":
        return [f"partial_manifest:{m}" for m in out["missing"]]
    return list(out["diff"])


__all__ = ["run_manifest", "diff_manifests", "verify_manifest", "verify_manifest_status", "check_manifest",
           "manifest_problems", "changed_source_files", "source_scheme", "suite_identity", "link_identity",
           "source_identity", "source_identity_normalized", "normalize_newlines", "file_hash_variants",
           "profile_sha256", "file_sha256", "file_sha256_normalized", "ManifestMismatchError", "SOURCE_FILES",
           "MANIFEST_FORMAT", "SOURCE_HASH_SCHEME", "LEGACY_SOURCE_SCHEME", "MANIFEST_STATUS_KEY", "MANIFEST_STATUSES",
           "UNVERIFIED_MANIFEST_STATUSES", "eval_condition_sha256", "eval_condition_identity", "EVAL_CONDITION_KEY",
           "EVAL_CONDITION_FORMAT", "EVAL_CONDITION_SCHEME_KEY", "EVAL_CONDITION_SCHEME", "EVAL_CONDITION_SOURCE_FILES",
           "EVAL_EPISODE_KEYS", "OPTIONAL_CATALOG_FILES"]
