"""실험 설정층의 불변 설정 객체 ``ExperimentSpec``.

계약 문서: ``docs/research/stage1_experiment_framework_plan_20261118.md`` 1~2절.

- 모든 구획은 ``frozen`` dataclass다. 값을 바꿀 때는 ``spec.with_(**{"team.n_robots": 32})``처럼 점 표기로
  **새 객체**를 만든다. 원본은 바뀌지 않는다.
- 사전(dict) 값은 읽기 전용 ``MappingProxyType``으로, 목록은 튜플로 고정한다.
- ``to_dict``/``to_json``/``from_dict``/``from_json``은 왕복 동일하다.
- ``spec_sha256()``은 정렬된 정규 JSON의 해시다. 해시에서 빼는 필드는 ``HASH_EXCLUDED_PATHS``에 있다
  (생성 시각, 지도 위치, 이름표). 위치와 이름표는 실험 내용이 아니기 때문이다.
- ``run_name()``은 프로젝트 루트의 ``run_naming.py``의 ``run_name_for``로만 만든다.

이 파일은 ``torch``, ``sim2d_gen2.env``, ``sim2d_gen2.learn``을 임포트하지 않는다.
"""
from __future__ import annotations

import collections.abc as _abc
import dataclasses
import datetime as _dt
import difflib
import hashlib
import importlib
import importlib.util
import json
import os
import re
import typing
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Tuple

SCHEMA_VERSION = 1

#: 프로젝트 루트(``sim2d_gen2/experiment/spec.py`` 기준 두 단계 위).
PROJECT_ROOT = Path(__file__).resolve().parents[2]

#: 지도 스위트 v2의 집합 이름. ``sim2d_gen2.map_suite.ALL_SETS``와 같아야 한다(시험이 대조한다).
#: 여기서 ``map_suite``를 임포트하지 않는 이유: 그 모듈은 ``sim2d.external_maps``를 거쳐 무거운 모듈을 불러온다.
#: [F5] ``test_arena``: Arena 산업 OOD 보조 집합(``catalog_arena.json``). ``test_`` 접두사라 F10 잠금(동결 기록 필요)을 받는다.
KNOWN_SUITE_SETS = ("train_v2", "val_v2", "test_id", "test_family", "test_external", "test_arena")
HELD_OUT_PREFIX = "test_"
DEFAULT_SUITE_NAME = "scale_suite_v2_20261118"
SUITE_ENV_VARS = ("MA_SLAM_GEN2_SUITE_DIR", "MA_SLAM_SUITE_V2_ROOT", "MA_SLAM_LARGE_MAP_ROOT")

SPAWN_MODES = ("random", "clustered")
INFO_CLASSES = ("self", "heuristic_guided", "train_privileged")
METHOD_KINDS = ("learned", "heuristic")
EVAL_DECODERS = ("argmax", "sample")
SELECTION_RULES = ("best_val_d95_rmst", "best_val_mean_d95", "final_checkpoint")
TRAIN_STAGES = ("bc_pretrain", "ppo")
MAP_SEED_POLICIES = ("catalog_order", "seeded_shuffle")
HYPERPARAM_POLICIES = ("fixed_defaults", "shared_small_grid")
REQUIRED_REPORT_STATS = ("paired_ratio", "stratified_bootstrap", "censor_rate", "rmst", "prob_improvement")

#: ``train.PPOConfig``(봉인 소스)의 기본값을 그대로 옮긴 것. 새 값을 만들지 않았다.
PPO_DEFAULTS: Mapping[str, Any] = {
    "rollout_steps": 128,
    "ppo_epochs": 4,
    "minibatch_size": 512,
    "gamma": 0.99,
    "gae_lambda": 0.95,
    "clip_coef": 0.20,
    "value_clip_coef": 0.20,
    "value_loss_coef": 0.50,
    "entropy_coef_start": 0.030,
    "entropy_coef_end": 0.006,
    "lr": 3e-4,
    "max_grad_norm": 0.50,
    "target_kl": 0.035,
    "hidden_dim": 96,
}

#: 해시에서 제외하는 경로. 위치(``course.suite_dir``), 시각, 이름표는 실험 내용이 아니다.
HASH_EXCLUDED_PATHS = (
    "provenance.created_at",
    "course.suite_dir",
    "preset_name",
    "description",
    "method.name",
    "method.plan_id",
)

#: 2026-11-18 통합 작업(I1)에서 더한 필드. **기본값(빈 값)이면 해시에서 뺀다**: 이 필드들이 생기기 전에 만든 spec과
#: 프리셋의 ``spec_sha256``이 바뀌지 않게 하기 위함이다. 값을 넣으면 해시에 들어간다(실험 내용이므로).
HASH_DROP_IF_DEFAULT: Mapping[str, Any] = {
    "method.module_options": {},
    "train.init_checkpoint": None,
    "link.eval_only_profiles": [],
    "link.eval_only_protocols": [],
    # F2(2026-11-19, X4a-01): BC 비용 계산 방식. 기본값이면 해시에서 빠진다(기존 프리셋 해시 불변).
    "train.budget_accounting": "total_including_bc",
}

#: ``method.module_options``의 키 중 레지스트리 모듈 이름이 아닌데 허용하는 실행기 손잡이(키 -> 함께 있어야 하는 모듈).
#: ``bc_runner``는 M2c의 복제 단계(E1) 실행기 ``sim2d_gen2.learn.modules.bc_runner``의 인자다.
RUNNER_OPTION_KEYS: Mapping[str, str] = {"bc_runner": "bc_aux"}

#: 점 표기 ``with_``가 없는 하위 키를 새로 만들 수 있는 사전 필드.
OPEN_DICT_FIELDS = ("custom_conditions", "module_options")


def merge_module_options(options: Any, legacy: Any) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """``module_options``(정식)와 ``module_args``(읽기용 별칭, L2 모듈이 먼저 쓰던 이름)를 합친다.

    둘 다 있으면 ``module_options``가 우선한다. 같은 (모듈, 키)에 다른 값이 있으면 그 목록을 돌려준다(호출자가 경고).
    """
    out: Dict[str, Dict[str, Any]] = {}
    conflicts: List[str] = []
    for src in (legacy, options):
        if src is None:
            continue
        if not isinstance(src, Mapping):
            raise SpecTypeError(f"method.module_options는 사전이어야 한다: 받은 값 {type(src).__name__}.")
        for mod, kw in src.items():
            if kw is None:
                continue
            if not isinstance(kw, Mapping):
                raise SpecTypeError(f"method.module_options.{mod}는 사전(생성자 인자)이어야 한다: 받은 값 {kw!r}.")
            slot = out.setdefault(str(mod), {})
            for k, v in kw.items():
                if src is options and k in slot and slot[k] != v:
                    conflicts.append(f"{mod}.{k}: module_args={slot[k]!r}, module_options={v!r}(module_options 사용)")
                slot[str(k)] = _thaw(v)
    return out, conflicts


# ---------------------------------------------------------------------------------------------------- 보고 객체
@dataclass(frozen=True)
class Finding:
    """점검 하나의 결과. ``severity``는 ``error``/``warning``/``info``."""

    check_id: str
    severity: str
    message: str
    fields: Tuple[str, ...] = ()
    fix: str = ""
    arms: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return {"check_id": self.check_id, "severity": self.severity, "message": self.message,
                "fields": list(self.fields), "fix": self.fix, "arms": list(self.arms)}


@dataclass
class ValidationReport:
    errors: List[Finding] = field(default_factory=list)
    warnings: List[Finding] = field(default_factory=list)
    info: List[Finding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def add(self, finding: Finding) -> None:
        {"error": self.errors, "warning": self.warnings, "info": self.info}[finding.severity].append(finding)

    def extend(self, findings) -> None:
        for f in findings:
            self.add(f)

    def all(self) -> List[Finding]:
        return [*self.errors, *self.warnings, *self.info]

    def ids(self, severity: Optional[str] = None) -> List[str]:
        return [f.check_id for f in self.all() if severity is None or f.severity == severity]

    def to_dict(self) -> Dict[str, Any]:
        return {"ok": self.ok, "errors": [f.to_dict() for f in self.errors],
                "warnings": [f.to_dict() for f in self.warnings], "info": [f.to_dict() for f in self.info]}

    def to_markdown(self, include_info: bool = True) -> str:
        rows = ["| 등급 | 점검 | 내용 | 근거 필드 | 고치는 방법 | arm |", "|---|---|---|---|---|---|"]
        label = {"error": "오류", "warning": "경고", "info": "참고"}
        for f in self.all():
            if f.severity == "info" and not include_info:
                continue
            rows.append("| {} | {} | {} | {} | {} | {} |".format(
                label[f.severity], f.check_id, f.message.replace("|", "/"), ", ".join(f.fields),
                f.fix.replace("|", "/"), ", ".join(f.arms)))
        head = f"공정성 점검: {'통과' if self.ok else '실패'} (오류 {len(self.errors)}, 경고 {len(self.warnings)}, 참고 {len(self.info)})"
        return head + "\n\n" + "\n".join(rows)

    def __str__(self) -> str:
        lines = [f"ok={self.ok} errors={len(self.errors)} warnings={len(self.warnings)} info={len(self.info)}"]
        for f in self.all():
            arms = f" [{', '.join(f.arms)}]" if f.arms else ""
            lines.append(f"  {f.severity:7s} {f.check_id}{arms}: {f.message}")
        return "\n".join(lines)


class SpecError(ValueError):
    """설정 값이나 경로가 잘못되었을 때."""


class SpecTypeError(SpecError, TypeError):
    """설정 값의 타입이 잘못되었을 때."""


# ---------------------------------------------------------------------------------------------------- 고정·변환 도우미
def _freeze(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(k): _freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(v) for v in value)
    return value


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, tuple):
        return [_thaw(v) for v in value]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return value.to_dict()
    return value


def _type_name(hint: Any) -> str:
    return getattr(hint, "__name__", None) or str(hint).replace("typing.", "")


def _coerce(value: Any, hint: Any, path: str) -> Any:
    """``hint``에 맞는지 검사하고 목록은 튜플, 사전은 읽기 전용으로 바꾼다."""
    origin = typing.get_origin(hint)
    args = typing.get_args(hint)
    if hint is Any:
        return _freeze(value)
    if origin is typing.Union:
        if value is None:
            if type(None) in args:
                return None
            raise SpecTypeError(f"필드 '{path}'에 None을 넣을 수 없다({_type_name(hint)}).")
        errors = []
        for arg in args:
            if arg is type(None):
                continue
            try:
                return _coerce(value, arg, path)
            except SpecTypeError as exc:
                errors.append(str(exc))
        raise SpecTypeError(errors[0] if len(errors) == 1 else f"필드 '{path}'의 값 {value!r}이 {_type_name(hint)}에 맞지 않는다.")
    if origin in (tuple, Tuple):
        if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)):
            raise SpecTypeError(
                f"필드 '{path}'는 목록이어야 한다: 받은 값 {value!r}({type(value).__name__}). 한 개라도 [\"{value}\"]처럼 목록으로 쓴다.")
        if len(args) == 2 and args[1] is Ellipsis:
            return tuple(_coerce(v, args[0], f"{path}[{i}]") for i, v in enumerate(value))
        if args and len(args) != len(value):
            raise SpecTypeError(f"필드 '{path}'는 길이 {len(args)}인 목록이어야 한다: 받은 값 {value!r}.")
        return tuple(_coerce(v, a, f"{path}[{i}]") for i, (v, a) in enumerate(zip(value, args))) if args else tuple(value)
    if origin in (dict, _abc.Mapping) or hint in (dict, Mapping, _abc.Mapping):
        if not isinstance(value, Mapping):
            raise SpecTypeError(f"필드 '{path}'는 사전이어야 한다: 받은 값 {value!r}({type(value).__name__}).")
        return _freeze(value)
    if hint is bool:
        if not isinstance(value, bool):
            raise SpecTypeError(f"필드 '{path}'는 참거짓(bool)이어야 한다: 받은 값 {value!r}({type(value).__name__}).")
        return value
    if hint is int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise SpecTypeError(f"필드 '{path}'는 정수(int)여야 한다: 받은 값 {value!r}({type(value).__name__}).")
        return int(value)
    if hint is float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SpecTypeError(f"필드 '{path}'는 실수(float)여야 한다: 받은 값 {value!r}({type(value).__name__}).")
        return float(value)
    if hint is str:
        if not isinstance(value, str):
            raise SpecTypeError(f"필드 '{path}'는 문자열(str)이어야 한다: 받은 값 {value!r}({type(value).__name__}).")
        return value
    if isinstance(hint, type) and dataclasses.is_dataclass(hint):
        if isinstance(value, hint):
            return value
        if isinstance(value, Mapping):
            return hint.from_dict(value, _path=path)
        raise SpecTypeError(f"필드 '{path}'는 {hint.__name__} 또는 사전이어야 한다: 받은 값 {type(value).__name__}.")
    raise SpecTypeError(f"필드 '{path}'의 타입 {_type_name(hint)}을 처리할 수 없다(설정층 버그).")


def _close(word: str, choices) -> str:
    near = difflib.get_close_matches(word, list(choices), n=3, cutoff=0.5)
    return f" 가까운 후보: {', '.join(near)}." if near else f" 가능한 값: {', '.join(sorted(choices))}."


def _need(cond: bool, path: str, message: str) -> None:
    if not cond:
        raise SpecError(f"필드 '{path}': {message}")


class _SpecBase:
    """구획 공통 기능: 타입 검사, 사전 변환, 경로 목록."""

    _PATH = ""

    def __post_init__(self) -> None:
        hints = typing.get_type_hints(type(self))
        for f in dataclasses.fields(self):
            path = f"{self._PATH}.{f.name}" if self._PATH else f.name
            object.__setattr__(self, f.name, _coerce(getattr(self, f.name), hints[f.name], path))
        self._check()

    def _check(self) -> None:  # 구획별 값 범위 검사
        pass

    def to_dict(self) -> Dict[str, Any]:
        return {f.name: _thaw(getattr(self, f.name)) for f in dataclasses.fields(self)}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], _path: Optional[str] = None):
        path = cls._PATH if _path is None else _path
        if not isinstance(data, Mapping):
            raise SpecTypeError(f"'{path or '최상위'}'는 사전이어야 한다: 받은 값 {type(data).__name__}.")
        names = {f.name for f in dataclasses.fields(cls)}
        unknown = [k for k in data if k not in names]
        if unknown:
            k = unknown[0]
            full = f"{path}.{k}" if path else k
            raise SpecError(f"알 수 없는 필드 '{full}'.{_close(k, names)}")
        return cls(**dict(data))


# ---------------------------------------------------------------------------------------------------- 구획
@dataclass(frozen=True)
class TeamSpec(_SpecBase):
    """로봇 수와 배치. 환경 쪽 로봇 변수."""

    _PATH = "team"
    n_robots: int = 16
    spawn_mode: str = "random"
    lidar_radius_cells: int = 5          # env.py 기본값 lidar_radius=5
    lidar_rays: int = 48                 # env.py 기본값
    max_travel_per_decision: int = 5     # env.py 기본값
    comm_range_cells: Optional[int] = None  # None: 링크 모형(link_model)이 연결을 정한다
    suite_team_profile: int = 16         # 지도 스위트가 만들어진 팀 크기 프로필(catalog team_sizes)

    def _check(self) -> None:
        _need(self.n_robots >= 1, "team.n_robots", "1 이상이어야 한다.")
        _need(self.spawn_mode in SPAWN_MODES, "team.spawn_mode", f"{self.spawn_mode!r}은 없다.{_close(self.spawn_mode, SPAWN_MODES)}")
        _need(self.lidar_radius_cells >= 1 and self.lidar_rays >= 1, "team.lidar_*", "1 이상이어야 한다.")
        _need(self.max_travel_per_decision >= 1, "team.max_travel_per_decision", "1 이상이어야 한다.")
        _need(self.comm_range_cells is None or self.comm_range_cells >= 0, "team.comm_range_cells", "0 이상 또는 None.")


@dataclass(frozen=True)
class CourseSpec(_SpecBase):
    """시험 코스. 보류 집합(``test_*``)은 동결 기록(``unlock_record``) 없이 평가 목록에 넣을 수 없다(F10)."""

    _PATH = "course"
    suite_name: str = DEFAULT_SUITE_NAME
    suite_dir: Optional[str] = None      # None이면 resolve_suite_dir()가 환경변수 -> 프로젝트 기본 위치 순으로 찾는다
    train_set: str = "train_v2"
    select_set: str = "val_v2"
    eval_sets: Tuple[str, ...] = ("val_v2",)
    families: Optional[Tuple[str, ...]] = None   # None: 모든 계열
    max_maps: Optional[int] = None               # 평가 집합별 최대 지도 수(None: 전부)
    train_max_maps: Optional[int] = None         # 학습 지도 수(None: 전부). S1-8 요인
    train_maps_factor_tag: Optional[str] = None  # 학습 지도 수 요인 arm 표시(F1 의도적 예외)
    map_seed_policy: str = "catalog_order"
    map_seed: int = 0
    map_shape_wh: Tuple[int, int] = (240, 160)   # 스위트 catalog shape_hw=[160, 240]을 (W, H)로. run_name에 쓴다
    unlock_record: Optional[Any] = None          # None, 상대 경로 문자열, 또는 {"status": "FROZEN", ...}

    def _check(self) -> None:
        for path, name in (("course.train_set", self.train_set), ("course.select_set", self.select_set)):
            _need(name in KNOWN_SUITE_SETS, path, f"{name!r}은 없는 집합이다.{_close(name, KNOWN_SUITE_SETS)}")
        _need(len(self.eval_sets) >= 1, "course.eval_sets", "평가 집합이 하나 이상 있어야 한다.")
        for name in self.eval_sets:
            _need(name in KNOWN_SUITE_SETS, "course.eval_sets", f"{name!r}은 없는 집합이다.{_close(name, KNOWN_SUITE_SETS)}")
        _need(len(set(self.eval_sets)) == len(self.eval_sets), "course.eval_sets", "중복이 있다.")
        _need(self.max_maps is None or self.max_maps >= 1, "course.max_maps", "1 이상 또는 None.")
        _need(self.train_max_maps is None or self.train_max_maps >= 1, "course.train_max_maps", "1 이상 또는 None.")
        _need(self.map_seed_policy in MAP_SEED_POLICIES, "course.map_seed_policy",
              f"{self.map_seed_policy!r}은 없다.{_close(self.map_seed_policy, MAP_SEED_POLICIES)}")
        _need(all(v >= 1 for v in self.map_shape_wh), "course.map_shape_wh", "양수여야 한다.")
        _need(self.unlock_record is None or isinstance(self.unlock_record, (str, Mapping)), "course.unlock_record",
              "None, 경로 문자열, 또는 사전이어야 한다.")


@dataclass(frozen=True)
class LinkSpec(_SpecBase):
    """통신 설계와 제약. 평가 조건 이름은 ``levels.py``의 사다리(또는 ``custom_conditions``)에서 찾는다."""

    _PATH = "link"
    train_profiles: Tuple[str, ...] = ("wifi5_office", "wifi24_office")
    train_protocols: Tuple[str, ...] = ("e2e_message_arq", "fragment_selective_repeat")
    train_encoding: str = "json"
    train_randomize_spread: float = 0.0   # >0이면 link_randomizer 모듈이 필요(M7a). 0.2는 link_profiles.randomize 기본값
    train_map_drop_prob: float = 0.0      # >0이면 message_dropout 모듈이 필요(M7a, Kim 2019)
    eval_conditions: Tuple[str, ...] = (
        "nominal", "legacy_rate100", "legacy_loss30", "office24", "cluttered", "subghz",
        "proto_fragment_selective_repeat", "proto_hop_arq_only", "proto_unreliable",
        "cluttered_hop_arq_only", "subghz_unreliable",
    )
    info_structure: str = "I0"
    degradation_matched_training: bool = False  # 이 arm이 F8의 "열화 일치 기준선"이면 True
    custom_conditions: Mapping[str, Any] = field(default_factory=dict)  # 이름 -> {profile, protocol, encoding, info_structure, notes}
    # 평가에서만 쓰는(학습 분포에 넣으면 안 되는) 프로필·규약. 비어 있으면 "선언하지 않음": M7a는 계획서 5.3절 기본 배정을
    # 쓰고 공정성 L6 점검은 하지 않는다. 선언하면 M7a·공정성(L6)이 같은 목록을 쓴다. 비어 있으면 해시에서 빠진다.
    eval_only_profiles: Tuple[str, ...] = ()
    eval_only_protocols: Tuple[str, ...] = ()

    def _check(self) -> None:
        _need(len(self.train_profiles) >= 1, "link.train_profiles", "학습 프로필이 하나 이상 있어야 한다.")
        _need(len(self.train_protocols) >= 1, "link.train_protocols", "학습 규약이 하나 이상 있어야 한다.")
        _need(self.train_encoding in ("json", "compact"), "link.train_encoding", "json 또는 compact.")
        _need(0.0 <= self.train_randomize_spread < 1.0, "link.train_randomize_spread", "[0, 1) 범위여야 한다(link_profiles.randomize 계약).")
        _need(0.0 <= self.train_map_drop_prob < 1.0, "link.train_map_drop_prob", "[0, 1) 범위여야 한다.")
        _need(len(self.eval_conditions) >= 1, "link.eval_conditions", "평가 조건이 하나 이상 있어야 한다.")
        _need(len(set(self.eval_conditions)) == len(self.eval_conditions), "link.eval_conditions", "중복이 있다.")
        _need(self.info_structure in ("I0", "I2"), "link.info_structure", "I0 또는 I2.")


@dataclass(frozen=True)
class MethodSpec(_SpecBase):
    """방법 모듈 조립(계약 3절). 모듈 이름은 ``registry.py``에 등록된 이름이다."""

    _PATH = "method"
    name: str = "B0"
    plan_id: Optional[str] = "S1-0"
    kind: str = "learned"                         # learned | heuristic
    observation: Tuple[str, ...] = ()             # 추가 관측 모듈(B0의 원시 칸 관측은 기본)
    policy: str = "b0_masked_cnn"
    critic: Optional[str] = "shared_value_head"
    losses: Tuple[str, ...] = ()
    mask_modifiers: Tuple[str, ...] = ()
    training_distribution: Tuple[str, ...] = ()
    coordination: Optional[str] = None            # None: 추가 조율 없음
    comms: Tuple[str, ...] = ()
    decoder: str = "cell_codec"                   # 정책 행동 번호 <-> 환경 목표 칸 코덱
    teacher: Optional[str] = None                 # 안내·감독에 쓰는 비학습 계획기(예: r1_local_window)
    info_class: Optional[str] = "self"            # 선언한 정보 등급. validate()가 레지스트리에서 도출한 값과 대조(F5)
    # 모듈 이름 -> 생성자 인자(예: {"frontier_nodes": {"max_nodes": 16}}). 학습기가 그 모듈 팩토리(정책 포함)에 키워드로
    # 넘긴다(레지스트리 factory_kwargs보다 우선). 점 표기로 새 키도 만들 수 있다: "method.module_options.<모듈>.<키>".
    # 옛 이름 "module_args"는 읽을 때 이 필드로 합친다(이 필드 우선). 비어 있으면 해시에서 빠진다.
    module_options: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], _path: Optional[str] = None):
        if isinstance(data, Mapping) and "module_args" in data:
            import warnings
            data = dict(data)
            merged, conflicts = merge_module_options(data.get("module_options"), data.pop("module_args"))
            for c in conflicts:
                warnings.warn(f"method.module_args와 method.module_options의 값이 다르다: {c}", stacklevel=3)
            data["module_options"] = merged
        return super(MethodSpec, cls).from_dict(data, _path)

    def _check(self) -> None:
        _need(self.kind in METHOD_KINDS, "method.kind", f"{self.kind!r}은 없다.{_close(self.kind, METHOD_KINDS)}")
        _need(self.info_class is None or self.info_class in INFO_CLASSES + ("heuristic_guided+train_privileged",),
              "method.info_class", f"{self.info_class!r}은 없다.{_close(str(self.info_class), INFO_CLASSES)}")
        for mod, kw in self.module_options.items():
            _need(isinstance(kw, Mapping), f"method.module_options.{mod}",
                  f"모듈 이름 아래에는 생성자 인자 사전이 와야 한다: 받은 값 {kw!r}.")

    def options_for(self, name: str) -> Dict[str, Any]:
        """``module_options[name]``(없으면 빈 사전)."""
        return _thaw(self.module_options.get(name) or {})

    def module_names(self) -> List[Tuple[str, str]]:
        """(슬롯, 이름) 목록. 교사는 ``teacher`` 슬롯으로 표시한다."""
        out: List[Tuple[str, str]] = []
        for slot in ("observation", "losses", "mask_modifiers", "training_distribution", "comms"):
            out += [(slot, n) for n in getattr(self, slot)]
        for slot in ("policy", "critic", "coordination", "decoder"):
            if getattr(self, slot) is not None:
                out.append((slot, getattr(self, slot)))
        return out


@dataclass(frozen=True)
class FairnessSpec(_SpecBase):
    """공정 비교 계약(4절). 꺼진 오류급 항목은 validate()가 경고로 알린다. 등급은 올리기만 할 수 있다."""

    _PATH = "fairness"
    enabled: Tuple[str, ...] = tuple(f"F{i}" for i in range(1, 13))
    severity_overrides: Mapping[str, str] = field(default_factory=dict)   # 예: {"F6": "error"}
    capacity_ratio_warn: float = 2.0      # F6: 파라미터 수가 B0와 이 배수 넘게 다르면 경고(계약 4절 값)
    budget_rel_tol: float = 0.0           # F2: 결정 수 상대 허용 오차

    def _check(self) -> None:
        known = {f"F{i}" for i in range(1, 13)}
        for cid in self.enabled:
            _need(cid in known, "fairness.enabled", f"{cid!r}은 없는 항목이다.{_close(cid, known)}")
        for cid, sev in self.severity_overrides.items():
            _need(cid in known, "fairness.severity_overrides", f"{cid!r}은 없는 항목이다.")
            _need(sev in ("error", "warning"), "fairness.severity_overrides", "error 또는 warning.")
        _need(self.capacity_ratio_warn > 1.0, "fairness.capacity_ratio_warn", "1보다 커야 한다.")
        _need(self.budget_rel_tol >= 0.0, "fairness.budget_rel_tol", "0 이상.")


@dataclass(frozen=True)
class TrainSpec(_SpecBase):
    """학습. 예산은 환경 결정 수(``total_decisions``)로 정의한다(F2)."""

    _PATH = "train"
    total_decisions: Optional[int] = None   # None: 처리량 측정 뒤 기록(임의 값을 만들지 않는다)
    budget_note: str = "처리량 측정 뒤 기록"
    budget_factor: float = 1.0              # S1-7 학습량 요인(예: 5.0). 1이 아니면 budget_factor_tag 필수
    budget_factor_tag: Optional[str] = None
    # F2(X4a-01): "total_including_bc"(기본, BC 단계 결정 수를 총 예산에 포함) | "ppo_only"(BC 비용을 따로 세지 않음,
    # F2 경고). 실제 사용 예산은 experiment.budget.effective_decisions가 계산한다(학습기와 F2 공유).
    budget_accounting: str = "total_including_bc"
    seeds: Tuple[int, ...] = (7, 13, 29, 41, 53)
    ppo: Mapping[str, Any] = field(default_factory=lambda: dict(PPO_DEFAULTS))
    hyperparam_policy: str = "fixed_defaults"
    stages: Tuple[str, ...] = ("ppo",)
    eval_interval: int = 25                 # 업데이트 단위(train.PPOConfig.eval_interval 기본값)
    selection_rule: str = "best_val_d95_rmst"
    selection_split: str = "val_v2"         # 체크포인트 선택·조기 종료에 쓰는 집합. course.select_set과 같아야 한다(F11)
    early_stopping: Optional[str] = None
    device: str = "auto"
    # 정책 state_dict를 불러 시작할 gen2 체크포인트(예: M2c E1의 e1_bc_last.pt). 학습기·재개·잠금·선택 규칙은 그대로.
    # run.py가 train.stages=["bc_pretrain", "ppo"]를 받으면 E1을 만든 뒤 이 값을 채운 파생 spec으로 E2를 돌린다.
    init_checkpoint: Optional[str] = None

    def _check(self) -> None:
        _need(self.total_decisions is None or self.total_decisions >= 1, "train.total_decisions", "1 이상 또는 None.")
        _need(self.budget_factor > 0, "train.budget_factor", "양수여야 한다.")
        _need(self.budget_accounting in ("total_including_bc", "ppo_only"), "train.budget_accounting",
              "total_including_bc 또는 ppo_only.")
        _need(len(self.seeds) >= 1, "train.seeds", "시드가 하나 이상 있어야 한다.")
        _need(len(set(self.seeds)) == len(self.seeds), "train.seeds", "중복 시드가 있다.")
        _need(self.hyperparam_policy in HYPERPARAM_POLICIES, "train.hyperparam_policy",
              f"{self.hyperparam_policy!r}은 없다.{_close(self.hyperparam_policy, HYPERPARAM_POLICIES)}")
        _need(len(self.stages) >= 1 and all(s in TRAIN_STAGES for s in self.stages), "train.stages",
              f"{TRAIN_STAGES} 중에서 고른다.")
        _need(self.eval_interval >= 1, "train.eval_interval", "1 이상.")
        _need(self.device in ("auto", "cpu", "cuda"), "train.device", "auto, cpu, cuda 중 하나.")
        _need(self.init_checkpoint is None or bool(self.init_checkpoint.strip()), "train.init_checkpoint",
              "None 또는 비어 있지 않은 경로.")


@dataclass(frozen=True)
class EvalSpec(_SpecBase):
    """평가. 같은 (지도, 배치, 링크) 시드를 짝으로 쓴다(F3)."""

    _PATH = "eval"
    horizon: int = 1200
    coverage_target: float = 0.95
    seeds_per_map: int = 1                # 권장안 미지정. 변경 가능
    eval_seed_base: int = 0
    pairing: str = "map_spawn_link_seed"
    harness: str = "gen2_eval_suite"      # scripts/gen2/eval_suite.py와 같은 결과 행 형식(F9)
    decoder: str = "argmax"
    temperature: Optional[float] = None   # decoder="sample"일 때만
    metrics: Tuple[str, ...] = ("d95", "rmst", "success_rate", "t90", "t99", "overlap", "travel", "comm_bytes")
    report: Tuple[str, ...] = REQUIRED_REPORT_STATS
    bootstrap: Mapping[str, Any] = field(default_factory=lambda: {
        "n_resamples": 10000, "seed": 0, "strata": ["train_seed", "map"]})

    def _check(self) -> None:
        _need(self.horizon >= 1, "eval.horizon", "1 이상.")
        _need(0.0 < self.coverage_target <= 1.0, "eval.coverage_target", "(0, 1] 범위.")
        _need(self.seeds_per_map >= 1, "eval.seeds_per_map", "1 이상.")
        _need(self.decoder in EVAL_DECODERS, "eval.decoder", f"{self.decoder!r}은 없다.{_close(self.decoder, EVAL_DECODERS)}")
        if self.decoder == "sample":
            _need(self.temperature is not None and self.temperature > 0, "eval.temperature", "표집 디코더는 양의 온도가 필요하다.")
        else:
            _need(self.temperature is None, "eval.temperature", "argmax 디코더에서는 None이어야 한다.")


@dataclass(frozen=True)
class TargetsSpec(_SpecBase):
    """성능 목표(문제 정의 6절 제안값). 기록용이며 동결 전에는 판정에 쓰지 않는다."""

    _PATH = "targets"
    p_min_rel_reduction: float = 0.10
    p_robust_rel_reduction: float = 0.15
    decision_rule: str = "paired_stratified_bootstrap_ci_excludes_zero"
    status: str = "proposed_not_frozen"   # proposed_not_frozen | frozen
    note: str = "R0/R2 재측정 뒤 동결. 동결 전 사용 금지"

    def _check(self) -> None:
        _need(self.status in ("proposed_not_frozen", "frozen"), "targets.status", "proposed_not_frozen 또는 frozen.")


@dataclass(frozen=True)
class ProvenanceSpec(_SpecBase):
    """재현성 기록. ``created_at``만 해시에서 뺀다."""

    _PATH = "provenance"
    created_at: Optional[str] = None
    project_commit: Optional[str] = None
    env_version: Optional[str] = None
    suite_sha256: Optional[str] = None
    link_profiles_sha256: Optional[str] = None
    notes: str = ""


_SECTIONS = {
    "team": TeamSpec, "course": CourseSpec, "link": LinkSpec, "method": MethodSpec, "fairness": FairnessSpec,
    "train": TrainSpec, "eval": EvalSpec, "targets": TargetsSpec, "provenance": ProvenanceSpec,
}


# ---------------------------------------------------------------------------------------------------- 최상위
@dataclass(frozen=True)
class ExperimentSpec(_SpecBase):
    """실험 한 arm의 전체 설정."""

    _PATH = ""
    team: TeamSpec = field(default_factory=TeamSpec)
    course: CourseSpec = field(default_factory=CourseSpec)
    link: LinkSpec = field(default_factory=LinkSpec)
    method: MethodSpec = field(default_factory=MethodSpec)
    fairness: FairnessSpec = field(default_factory=FairnessSpec)
    train: TrainSpec = field(default_factory=TrainSpec)
    eval: EvalSpec = field(default_factory=EvalSpec)
    targets: TargetsSpec = field(default_factory=TargetsSpec)
    provenance: ProvenanceSpec = field(default_factory=ProvenanceSpec)
    preset_name: Optional[str] = None
    description: str = ""
    schema_version: int = SCHEMA_VERSION

    def _check(self) -> None:
        _need(self.schema_version == SCHEMA_VERSION, "schema_version",
              f"지원하는 판은 {SCHEMA_VERSION}이다: 받은 값 {self.schema_version}.")

    # ---------------------------------------------------------------- 직렬화
    @classmethod
    def from_dict(cls, data: Mapping[str, Any], _path: Optional[str] = None) -> "ExperimentSpec":
        if not isinstance(data, Mapping):
            raise SpecTypeError(f"최상위는 사전이어야 한다: 받은 값 {type(data).__name__}.")
        names = {f.name for f in dataclasses.fields(cls)}
        unknown = [k for k in data if k not in names]
        if unknown:
            raise SpecError(f"알 수 없는 필드 '{unknown[0]}'.{_close(unknown[0], names)}")
        kwargs = dict(data)
        for name, sub in _SECTIONS.items():
            if name in kwargs and not isinstance(kwargs[name], sub):
                kwargs[name] = sub.from_dict(kwargs[name], _path=name)
        return cls(**kwargs)

    def to_json(self, indent: Optional[int] = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True, ensure_ascii=False)

    @classmethod
    def from_json(cls, text: str) -> "ExperimentSpec":
        return cls.from_dict(json.loads(text))

    def save(self, path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json() + "\n", encoding="utf-8")
        return path

    @classmethod
    def load(cls, path) -> "ExperimentSpec":
        return cls.from_json(Path(path).read_text(encoding="utf-8"))

    # ---------------------------------------------------------------- 해시
    def hash_payload(self) -> Dict[str, Any]:
        """해시에 들어가는 사전(``HASH_EXCLUDED_PATHS`` 제외)."""
        data = self.to_dict()
        for path in HASH_EXCLUDED_PATHS:
            node = data
            parts = path.split(".")
            for p in parts[:-1]:
                node = node[p]
            node.pop(parts[-1], None)
        for path, default in HASH_DROP_IF_DEFAULT.items():
            head, key = path.split(".")
            if key in data.get(head, {}) and data[head][key] == default:
                data[head].pop(key)
        return data

    def spec_sha256(self) -> str:
        canonical = json.dumps(self.hash_payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    # ---------------------------------------------------------------- 점 표기 변경
    @classmethod
    def dotted_paths(cls) -> List[str]:
        """바꿀 수 있는 점 표기 경로 전체(사전 필드의 하위 키는 제외)."""
        out = []
        for f in dataclasses.fields(cls):
            sub = _SECTIONS.get(f.name)
            if sub is None:
                out.append(f.name)
            else:
                out += [f"{f.name}.{g.name}" for g in dataclasses.fields(sub)]
        return out

    def with_(self, mapping: Optional[Mapping[str, Any]] = None, **dotted: Any) -> "ExperimentSpec":
        """점 표기로 여러 값을 바꾼 새 객체. 예: ``spec.with_(**{"team.n_robots": 32, "train.ppo.lr": 1e-4})``."""
        changes = dict(mapping or {})
        changes.update(dotted)
        data = self.to_dict()
        valid = self.dotted_paths()
        for path, value in changes.items():
            parts = path.split(".")
            if len(parts) == 1 or parts[0] not in _SECTIONS:
                if path not in valid:
                    raise SpecError(f"알 수 없는 경로 '{path}'.{_close(path, valid)}")
                data[path] = _thaw(value)
                continue
            head = ".".join(parts[:2])
            if head not in valid:
                raise SpecError(f"알 수 없는 경로 '{path}'.{_close(head, valid)}")
            node = data[parts[0]]
            if len(parts) == 2:
                node[parts[1]] = _thaw(value)
                continue
            # 사전 필드의 하위 키(예: train.ppo.lr): 이미 있는 키만 바꿀 수 있다. 예외: link.custom_conditions(새 조건),
            # method.module_options(새 모듈·새 생성자 인자. 모듈 이름과 인자 이름은 validate()와 조립이 점검한다)
            target = node[parts[1]]
            for i, key in enumerate(parts[2:], start=2):
                if not isinstance(target, dict):
                    raise SpecError(f"경로 '{path}': '{'.'.join(parts[:i])}'는 사전이 아니다.")
                if key not in target and parts[1] not in OPEN_DICT_FIELDS:
                    raise SpecError(f"알 수 없는 경로 '{path}'.{_close(key, target.keys())}")
                if i == len(parts) - 1:
                    target[key] = _thaw(value)
                else:
                    target = target.setdefault(key, {})
        return ExperimentSpec.from_dict(data)

    # ---------------------------------------------------------------- 편의
    @staticmethod
    def preset(name: str, **overrides: Any) -> "ExperimentSpec":
        from .presets import get_preset
        spec = get_preset(name)
        return spec.with_(overrides) if overrides else spec

    def validate(self, *, check_files: bool = False, capacity_record: Optional[Mapping[str, Any]] = None) -> ValidationReport:
        from .fairness import validate
        return validate(self, check_files=check_files, capacity_record=capacity_record)

    def matrix(self, factors: Mapping[str, Any], mode: str = "one_at_a_time"):
        from .matrix import build_matrix
        return build_matrix(self, factors, mode=mode)

    def describe(self, markdown: bool = False) -> str:
        from .describe import describe
        return describe(self, markdown=markdown)

    def stamp(self, *, project_commit: Optional[str] = None, env_version: Optional[str] = None,
              created_at: Optional[str] = None, read_files: bool = True) -> "ExperimentSpec":
        """재현성 기록을 채운 새 객체. git은 실행하지 않는다(커밋 값은 인자로 받는다)."""
        changes: Dict[str, Any] = {
            "provenance.created_at": created_at or _dt.datetime.now().isoformat(timespec="seconds"),
        }
        if project_commit is not None:
            changes["provenance.project_commit"] = project_commit
        if env_version is not None:
            changes["provenance.env_version"] = env_version
        if read_files:
            changes["provenance.link_profiles_sha256"] = link_profiles_sha256()
            suite = resolve_suite_dir(self)[0]
            catalog = suite / "catalog.json"
            if catalog.is_file():
                changes["provenance.suite_sha256"] = hashlib.sha256(catalog.read_bytes()).hexdigest()
        return self.with_(changes)

    def label(self) -> str:
        return self.preset_name or self.method.name

    def run_name(self, timestamp: Optional[str] = None) -> str:
        """``run_naming.run_name_for``로만 만든 이름 ``<YYYYMMDD>_<HHMMSS>_<W>x<H>_<N>agents_<run>``."""
        rn = load_run_naming()
        ts = timestamp or _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        width, height = self.course.map_shape_wh
        slug = re.sub(r"[^A-Za-z0-9_-]+", "-", f"gen2_{self.label()}").strip("-")
        cfg = {"map_width": int(width), "map_height": int(height), "num_agents": int(self.team.n_robots),
               "run_name": f"{slug}_{self.spec_sha256()[:8]}"}
        return rn.run_name_for(ts, cfg)


# ---------------------------------------------------------------------------------------------------- 외부 자원
def load_run_naming():
    """루트 ``run_naming.py``를 불러온다. 없으면 오류(이름을 직접 조립하지 않는다)."""
    try:
        module = importlib.import_module("run_naming")
        if hasattr(module, "run_name_for"):
            return module
    except ImportError:
        pass
    path = PROJECT_ROOT / "run_naming.py"
    if not path.is_file():
        raise RuntimeError(f"run_naming.py를 찾지 못했다({path}). run_name()은 이 모듈로만 이름을 만든다.")
    spec = importlib.util.spec_from_file_location("run_naming", path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as exc:  # pragma: no cover - 환경 문제
        raise RuntimeError(f"run_naming.py를 임포트하지 못했다: {exc}") from exc
    if not hasattr(module, "run_name_for"):
        raise RuntimeError("run_naming.py에 run_name_for가 없다.")
    return module


def resolve_suite_dir(spec_or_course: Any = None) -> Tuple[Path, str]:
    """지도 스위트 위치와 출처. 순서: ``course.suite_dir`` -> ``MA_SLAM_GEN2_SUITE_DIR`` ->
    ``MA_SLAM_SUITE_V2_ROOT``(``map_suite.py``와 같은 변수) -> ``MA_SLAM_LARGE_MAP_ROOT`` ->
    프로젝트의 ``assets/map/<suite_name>``(``__file__`` 기준 상대 경로)."""
    course = getattr(spec_or_course, "course", spec_or_course)
    suite_name = getattr(course, "suite_name", DEFAULT_SUITE_NAME)
    explicit = getattr(course, "suite_dir", None)
    if explicit:
        p = Path(explicit).expanduser()
        return (p if p.is_absolute() else PROJECT_ROOT / p).resolve(), "course.suite_dir"
    for var in SUITE_ENV_VARS:
        value = os.environ.get(var)
        if value:
            return Path(value).expanduser().resolve(), var
    return (PROJECT_ROOT / "assets" / "map" / suite_name).resolve(), "project_default"


def link_profiles_sha256() -> str:
    """``sim2d_gen2.link_profiles.PROFILES``의 값 해시(numpy만 불러온다)."""
    from sim2d_gen2 import link_profiles as lp
    payload = {name: dataclasses.asdict(p) for name, p in sorted(lp.PROFILES.items())}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def is_held_out(set_name: str) -> bool:
    return set_name.startswith(HELD_OUT_PREFIX)
