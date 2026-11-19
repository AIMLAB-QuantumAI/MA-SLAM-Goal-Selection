"""사전(dict) spec -> 학습기 입력 ``LearnConfig``. 학습기는 spec을 **이 파일로만** 읽는다.

입력은 계획서 2절의 키 구조(``team``, ``course``, ``link``, ``method``, ``train``, ``eval`` 등)를 가진 사전이다. 작업 P의
``ExperimentSpec``이면 ``spec.to_dict()``를 넣는다. 학습기 전용 손잡이는 선택 구획 ``learn``에 둔다(P의 ``ExperimentSpec``에는
없는 구획이므로, P 객체에서 온 사전에는 기본값이 쓰인다. 기본값은 ``LEARN_DEFAULTS``).

규칙
----
* 누락된 키는 ``DEFAULTS``(P의 2026-11-18 기본값을 옮긴 것, 시험이 P와 대조)로 채운다.
* 학습이 읽는 구획(team, course, link, method, train, eval)의 모르는 키는 경고 목록에 남기고, ``learn`` 구획의 모르는
  키는 오류다. 학습이 읽지 않는 구획(fairness, targets, provenance 등)은 그대로 기록만 한다.
* 보류 집합(``test_*``)이 ``course.train_set``, ``course.select_set``, ``train.selection_split``에 있으면 즉시 오류(F10).
* ``train.selection_split``은 ``course.select_set``과 같아야 한다(F11).
* 지원하지 않는 것(정보 구조 I2, 조율·통신 모듈)은 ``NotImplementedError``로 분명히 거부한다. ``bc_pretrain`` 단계가 있는 spec은
  실행기 ``run.run_stages``가 E1(bc_runner)과 E2(코어, ``train.init_checkpoint``)로 나눠 돌린다(I1).
* (I1) ``method.module_options``(별칭 ``module_args``를 합침), ``train.init_checkpoint``, ``link.eval_only_*``를 받는다. 빈 기본값은
  ``LearnConfig.spec_sha256``에서 빠진다(그 전 spec·체크포인트의 해시 불변).
"""
from __future__ import annotations

import copy
import difflib
import hashlib
import json
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[2]
HELD_OUT_PREFIX = "test_"
SUITE_ENV_VARS = ("MA_SLAM_GEN2_SUITE_DIR", "MA_SLAM_SUITE_V2_ROOT", "MA_SLAM_LARGE_MAP_ROOT")

#: ``train.PPOConfig``(봉인) 기본값. P의 ``spec.PPO_DEFAULTS``와 같다(시험 대조).
PPO_DEFAULTS: Dict[str, Any] = {
    "rollout_steps": 128, "ppo_epochs": 4, "minibatch_size": 512, "gamma": 0.99, "gae_lambda": 0.95,
    "clip_coef": 0.20, "value_clip_coef": 0.20, "value_loss_coef": 0.50, "entropy_coef_start": 0.030,
    "entropy_coef_end": 0.006, "lr": 3e-4, "max_grad_norm": 0.50, "target_kl": 0.035, "hidden_dim": 96,
}

#: P의 ``ExperimentSpec`` 기본값 중 학습기가 읽는 부분(2026-11-18).
DEFAULTS: Dict[str, Dict[str, Any]] = {
    "team": {"n_robots": 16, "spawn_mode": "random", "lidar_radius_cells": 5, "lidar_rays": 48,
             "max_travel_per_decision": 5, "comm_range_cells": None, "suite_team_profile": 16},
    "course": {"suite_name": "scale_suite_v2_20261118", "suite_dir": None, "train_set": "train_v2",
               "select_set": "val_v2", "eval_sets": ["val_v2"], "families": None, "max_maps": None,
               "train_max_maps": None, "train_maps_factor_tag": None, "map_seed_policy": "catalog_order",
               "map_seed": 0, "map_shape_wh": [240, 160], "unlock_record": None},
    "link": {"train_profiles": ["wifi5_office", "wifi24_office"],
             "train_protocols": ["e2e_message_arq", "fragment_selective_repeat"], "train_encoding": "json",
             "train_randomize_spread": 0.0, "train_map_drop_prob": 0.0, "eval_conditions": ["nominal"],
             "info_structure": "I0", "degradation_matched_training": False, "custom_conditions": {},
             "eval_only_profiles": [], "eval_only_protocols": []},
    "method": {"name": "B0", "plan_id": "S1-0", "kind": "learned", "observation": [], "policy": "b0_masked_cnn",
               "critic": "shared_value_head", "losses": [], "mask_modifiers": [], "training_distribution": [],
               "coordination": None, "comms": [], "decoder": "cell_codec", "teacher": None, "info_class": "self",
               "module_options": {}},
    "train": {"total_decisions": None, "budget_note": "", "budget_factor": 1.0, "budget_factor_tag": None,
              "budget_accounting": "total_including_bc", "seeds": [7, 13, 29, 41, 53], "ppo": dict(PPO_DEFAULTS), "hyperparam_policy": "fixed_defaults",
              "stages": ["ppo"], "eval_interval": 25, "selection_rule": "best_val_d95_rmst",
              "selection_split": "val_v2", "early_stopping": None, "device": "auto", "init_checkpoint": None},
    "eval": {"horizon": 1200, "coverage_target": 0.95, "seeds_per_map": 1, "eval_seed_base": 0,
             "pairing": "map_spawn_link_seed", "harness": "gen2_eval_suite", "decoder": "argmax",
             "temperature": None, "metrics": [], "report": [], "bootstrap": {}},
}

#: 학습기 전용 손잡이(선택 구획 ``learn``). 결과를 보기 전에 spec에 기록하고 바꾸면 새 spec이 된다.
LEARN_DEFAULTS: Dict[str, Any] = {
    "max_episode_steps": None,      # None: eval.horizon(학습 에피소드 상한)
    "budget_unit": "env_decisions",  # env_decisions(환경 step 수) | robot_decisions(step x 로봇 수)
    "total_updates": None,           # 직접 지정(시험·스모크 전용). 주면 total_decisions보다 우선하고 기록에 표시
    "select_max_maps": None,         # None: course.max_maps(없으면 select_set 전부)
    "select_seeds": None,            # None: eval.eval_seed_base부터 eval.seeds_per_map개
    "select_horizon": None,          # None: eval.horizon
    "checkpoint_every": 1,           # 업데이트 경계 재개 상태 저장 간격
    "log_every": 1,                  # Train 줄 간격(봉인 train.py는 5)
    "reward_preset": "legacy",       # sim2d.presets 이름(eval_suite 기본과 같다)
    "env_cache_size": 4,             # 지도별 Gen2Env 캐시 크기
    "comm_range_m": 20.0,            # eval_suite.DEFAULT_METRES와 같다(공식 생산 설정)
    "sensor_range_m": 6.0,
    "travel_distance_m": 2.0,
    "rules": "off",                  # eval_suite.RULES 이름. 학습 중 규칙 A·B는 3물결(지원 안 함)
    "torch_threads": None,           # None이면 건드리지 않는다
    # F2(X4a-01): 앞 단계(M2c E1)가 이미 쓴 환경 결정 수. run.run_stages가 E2 파생 spec에 채운다. 사람이 쓰지 않는다.
    "prior_stage_decisions": None,
}

#: I1(2026-11-18)에서 더한 키. 기본값(빈 값)이면 ``LearnConfig.spec_sha256``에서 뺀다(그 전에 만든 spec·체크포인트·재개
#: 상태의 해시가 바뀌지 않게). P의 ``spec.HASH_DROP_IF_DEFAULT``와 같은 목록이다(시험 대조).
HASH_DROP_IF_DEFAULT: Dict[str, Any] = {
    "method.module_options": {}, "train.init_checkpoint": None,
    "link.eval_only_profiles": [], "link.eval_only_protocols": [],
    "train.budget_accounting": "total_including_bc",
}

_CONSUMED = ("team", "course", "link", "method", "train", "eval")
_PASSTHROUGH = ("fairness", "targets", "provenance", "preset_name", "description", "schema_version", "learn")


class SpecAdapterError(ValueError):
    """spec 사전이 학습기 입력으로 쓸 수 없을 때."""


def _close(word: str, choices) -> str:
    near = difflib.get_close_matches(str(word), [str(c) for c in choices], n=3, cutoff=0.5)
    return f" 가까운 후보: {', '.join(near)}." if near else ""


def is_held_out(name: Optional[str]) -> bool:
    return bool(name) and str(name).startswith(HELD_OUT_PREFIX)


@dataclass
class LearnConfig:
    """학습기 입력. ``raw``는 받은 사전 원본(체크포인트 ``spec.json``에 그대로 저장)."""

    raw: Dict[str, Any]
    team: Dict[str, Any]
    course: Dict[str, Any]
    link: Dict[str, Any]
    method: Dict[str, Any]
    train: Dict[str, Any]
    eval: Dict[str, Any]
    learn: Dict[str, Any]
    ppo: Dict[str, Any]
    suite_dir: Path
    suite_dir_source: str
    device: str
    warnings: List[str] = field(default_factory=list)

    # -------------------------------------------------------------- 파생 값
    @property
    def n_robots(self) -> int:
        return int(self.team["n_robots"])

    @property
    def rollout_steps(self) -> int:
        return int(self.ppo["rollout_steps"])

    @property
    def max_episode_steps(self) -> int:
        value = self.learn["max_episode_steps"]
        return int(self.eval["horizon"] if value is None else value)

    def decisions_per_update(self) -> int:
        per = self.rollout_steps
        return per * self.n_robots if self.learn["budget_unit"] == "robot_decisions" else per

    def budget_inputs(self) -> Dict[str, Any]:
        """``experiment.budget.effective_decisions``가 읽는 병합 사전(기본값이 채워진 구획)."""
        return {"team": self.team, "train": dict(self.train, ppo=self.ppo), "learn": self.learn, "method": self.method}

    def budget_plan(self) -> Dict[str, Any]:
        """F2 검증기와 같은 함수(``experiment.budget.effective_decisions``)로 계산한 실제 예산 계획(X4a-02)."""
        from sim2d_gen2.experiment.budget import BudgetError, effective_decisions
        try:
            return effective_decisions(self)
        except BudgetError as exc:
            raise SpecAdapterError(str(exc)) from None

    def total_updates(self) -> int:
        """PPO 업데이트 수. ``experiment.budget.effective_decisions``(F2와 공유)의 ``ppo_updates``: 올림이며, 기본 예산 계산
        (``train.budget_accounting="total_including_bc"``)에서는 앞 단계 BC 결정 수(``learn.prior_stage_decisions``)를 뺀 몫이다."""
        plan = self.budget_plan()
        if plan["ppo_updates"] is None:
            raise SpecAdapterError("train.total_decisions가 비어 있다(처리량 측정 뒤 기록). 스모크라면 learn.total_updates를 준다.")
        return int(plan["ppo_updates"])

    def budget(self) -> Dict[str, Any]:
        updates = self.total_updates()
        plan = self.budget_plan()
        return {"total_decisions_requested": self.train["total_decisions"],
                "budget_factor": self.train.get("budget_factor", 1.0), "budget_unit": self.learn["budget_unit"],
                "rollout_steps": self.rollout_steps, "n_robots": self.n_robots, "total_updates": updates,
                "env_decisions_used": updates * self.rollout_steps,
                "robot_decisions_used": updates * self.rollout_steps * self.n_robots,
                "total_updates_overridden": self.learn["total_updates"] is not None,
                # F2(X4a-01·02): BC 포함 총 결정 수와 예산 방식
                "budget_kind": plan["budget_kind"], "budget_accounting": plan["budget_accounting"],
                "bc_env_decisions": plan["bc_env_decisions"], "total_env_decisions": plan["total_env_decisions"],
                "counted_in_unit": plan["counted_in_unit"], "budget_warnings": plan["warnings"]}

    def spec_sha256(self) -> str:
        """받은 사전의 정규 JSON 해시(``provenance.created_at``만 뺀다). P의 ``spec_sha256``과는 다른 값이다."""
        data = copy.deepcopy(self.raw)
        prov = data.get("provenance")
        if isinstance(prov, dict):
            prov.pop("created_at", None)
        for path, default in HASH_DROP_IF_DEFAULT.items():
            head, key = path.split(".")
            sec = data.get(head)
            if isinstance(sec, dict) and key in sec and sec[key] == default:
                sec.pop(key)
        text = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def p_spec_sha256(self) -> Optional[str]:
        """P의 ``ExperimentSpec``이 있고 이 사전을 받아들이면 그 해시, 아니면 None."""
        try:
            from sim2d_gen2.experiment import ExperimentSpec  # noqa: WPS433 - optional dependency
        except Exception:  # noqa: BLE001
            return None
        try:
            data = {k: v for k, v in self.raw.items() if k != "learn"}
            return ExperimentSpec.from_dict(data).spec_sha256()
        except Exception:  # noqa: BLE001
            return None

    def label(self) -> str:
        return str(self.raw.get("preset_name") or self.method.get("name") or "B0")

    def module_options(self, name: str) -> Dict[str, Any]:
        """``method.module_options[name]``(별칭 ``module_args``를 합친 뒤, 없으면 빈 사전)."""
        return dict((self.method.get("module_options") or {}).get(name) or {})

    def run_name(self, timestamp: str, seed: int) -> str:
        """``run_naming.run_name_for``로만 만든다: ``<ts>_<W>x<H>_<N>agents_gen2_<label>_<sha8>_s<seed>``."""
        import re

        from sim2d_gen2.learn.env_factory import load_run_naming
        width, height = (int(v) for v in self.course["map_shape_wh"])
        slug = re.sub(r"[^A-Za-z0-9_-]+", "-", f"gen2_{self.label()}").strip("-")
        cfg = {"map_width": width, "map_height": height, "num_agents": self.n_robots,
               "run_name": f"{slug}_{self.spec_sha256()[:8]}_s{int(seed)}"}
        return load_run_naming().run_name_for(timestamp, cfg)


def resolve_suite_dir(course: Mapping[str, Any]) -> Tuple[Path, str]:
    """P의 ``resolve_suite_dir``와 같은 순서: course.suite_dir -> 환경변수 -> 프로젝트 ``assets/map/<이름>``."""
    explicit = course.get("suite_dir")
    if explicit:
        p = Path(explicit).expanduser()
        return (p if p.is_absolute() else PROJECT_ROOT / p).resolve(), "course.suite_dir"
    for var in SUITE_ENV_VARS:
        value = os.environ.get(var)
        if value:
            return Path(value).expanduser().resolve(), var
    return (PROJECT_ROOT / "assets" / "map" / str(course["suite_name"])).resolve(), "project_default"


def merge_module_options(options: Any, legacy: Any) -> Tuple[Dict[str, Dict[str, Any]], List[str]]:
    """``module_options``(정식)와 ``module_args``(별칭)를 합친다. P의 ``spec.merge_module_options``와 같은 규칙."""
    out: Dict[str, Dict[str, Any]] = {}
    conflicts: List[str] = []
    for src in (legacy, options):
        if src is None:
            continue
        if not isinstance(src, Mapping):
            raise SpecAdapterError(f"method.module_options는 사전이어야 한다: 받은 값 {type(src).__name__}")
        for mod, kw in src.items():
            if kw is None:
                continue
            if not isinstance(kw, Mapping):
                raise SpecAdapterError(f"method.module_options.{mod}는 사전이어야 한다: 받은 값 {kw!r}")
            slot = out.setdefault(str(mod), {})
            for k, v in kw.items():
                if src is options and k in slot and slot[k] != v:
                    conflicts.append(f"{mod}.{k}: module_args={slot[k]!r}, module_options={v!r}(module_options 사용)")
                slot[str(k)] = _thaw(v)
    return out, conflicts


def _merge_section(name: str, given: Any, defaults: Mapping[str, Any], warnings: List[str], strict: bool) -> Dict[str, Any]:
    if given is None:
        given = {}
    if not isinstance(given, Mapping):
        raise SpecAdapterError(f"'{name}' 구획은 사전이어야 한다: 받은 값 {type(given).__name__}")
    out = copy.deepcopy(dict(defaults))
    for key, value in given.items():
        if key not in defaults:
            msg = f"'{name}.{key}'는 학습기가 모르는 키다.{_close(key, defaults)}"
            if strict:
                raise SpecAdapterError(msg)
            warnings.append(msg)
        out[key] = copy.deepcopy(value) if not isinstance(value, tuple) else list(value)
    return out


def _thaw(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _thaw(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw(v) for v in value]
    return value


def adapt(spec: Any, *, device_probe: bool = True) -> LearnConfig:
    """사전(또는 ``to_dict()``가 있는 객체) -> ``LearnConfig``. 문제는 ``SpecAdapterError``/``NotImplementedError``."""
    if hasattr(spec, "to_dict") and not isinstance(spec, Mapping):
        spec = spec.to_dict()
    if not isinstance(spec, Mapping):
        raise SpecAdapterError(f"spec은 사전이어야 한다: 받은 값 {type(spec).__name__}")
    raw = _thaw(spec)
    warnings: List[str] = []
    for key in raw:
        if key not in _CONSUMED and key not in _PASSTHROUGH:
            warnings.append(f"최상위 키 '{key}'는 학습기가 읽지 않는다.{_close(key, _CONSUMED + _PASSTHROUGH)}")
    method_raw = raw.get("method")
    if isinstance(method_raw, Mapping) and "module_args" in method_raw:
        # module_args는 module_options의 읽기용 별칭(L2가 먼저 쓴 이름). module_options 우선, 다른 값은 경고.
        method_raw = dict(method_raw)
        merged, conflicts = merge_module_options(method_raw.get("module_options"), method_raw.pop("module_args"))
        method_raw["module_options"] = merged
        warnings.extend(f"method.module_args와 module_options의 값이 다르다: {c}" for c in conflicts)
    sec = {name: _merge_section(name, method_raw if name == "method" else raw.get(name), DEFAULTS[name], warnings,
                                strict=False) for name in _CONSUMED}
    learn = _merge_section("learn", raw.get("learn"), LEARN_DEFAULTS, warnings, strict=True)
    ppo = _merge_section("train.ppo", sec["train"].get("ppo"), PPO_DEFAULTS, warnings, strict=False)
    course, train, link, method, ev = sec["course"], sec["train"], sec["link"], sec["method"], sec["eval"]

    # F10, F11: 보류 집합은 학습·선택 경로에 들어올 수 없다
    for path, value in (("course.train_set", course["train_set"]), ("course.select_set", course["select_set"]),
                        ("train.selection_split", train["selection_split"])):
        if is_held_out(value):
            raise SpecAdapterError(f"{path}={value!r}: 보류 집합(test_*)은 학습·선택에 쓸 수 없다(F10).")
    if train["selection_split"] != course["select_set"]:
        raise SpecAdapterError(f"train.selection_split({train['selection_split']!r})이 course.select_set"
                               f"({course['select_set']!r})과 다르다. 선택은 검증 집합 한 곳에서만 한다(F11).")
    if course["train_set"] == course["select_set"]:
        raise SpecAdapterError("course.train_set과 course.select_set이 같다. 선택은 학습 지도와 다른 집합에서 한다.")
    if train["selection_rule"] not in ("best_val_d95_rmst", "best_val_mean_d95", "final_checkpoint"):
        raise SpecAdapterError(f"train.selection_rule {train['selection_rule']!r}은 없다.")
    if learn["budget_unit"] not in ("env_decisions", "robot_decisions"):
        raise SpecAdapterError("learn.budget_unit은 env_decisions 또는 robot_decisions.")
    for key in ("checkpoint_every", "log_every", "env_cache_size"):
        if int(learn[key]) < 1:
            raise SpecAdapterError(f"learn.{key}는 1 이상이어야 한다.")
    if learn["rules"] != "off":
        raise NotImplementedError("학습 중 규칙 A·B(learn.rules)는 지원하지 않는다(3물결, 재개 재생이 정책에 의존하게 됨).")
    if link["info_structure"] != "I0":
        raise NotImplementedError("Gen2Env는 정보 구조 I0만 구현한다(I2는 3물결).")
    if method.get("coordination") is not None or method.get("comms"):
        raise NotImplementedError("조율(coordination)·통신(comms) 슬롯 모듈은 3물결이며 학습기 코어가 아직 연결하지 않는다.")
    if method.get("kind", "learned") != "learned":
        raise SpecAdapterError("method.kind가 heuristic인 비학습 기준선은 학습하지 않는다(eval_suite로 평가한다).")
    stages = list(train["stages"])
    if stages != ["ppo"]:
        raise NotImplementedError(f"train.stages={stages}: 코어 학습기(train_gen2)는 'ppo' 단계만 돈다. 복제 단계가 있는 "
                                  "spec은 실행기 `python -m sim2d_gen2.learn.run`(run_stages)으로 시작한다: bc_runner가 E1 "
                                  "체크포인트를 만들고, 'ppo'가 있으면 그 체크포인트를 train.init_checkpoint로 코어 PPO(E2)를 돈다.")
    if train.get("init_checkpoint") is not None and not str(train["init_checkpoint"]).strip():
        raise SpecAdapterError("train.init_checkpoint는 None 또는 비어 있지 않은 경로여야 한다.")
    options = method.get("module_options") or {}
    if not isinstance(options, Mapping) or any(not isinstance(v, Mapping) for v in options.values()):
        raise SpecAdapterError("method.module_options는 {모듈 이름: {생성자 인자: 값}} 사전이어야 한다.")
    if not train["seeds"]:
        raise SpecAdapterError("train.seeds가 비어 있다.")
    for key in ("rollout_steps", "ppo_epochs", "minibatch_size", "hidden_dim"):
        if int(ppo[key]) < 1:
            raise SpecAdapterError(f"train.ppo.{key}는 1 이상이어야 한다.")
    if int(ppo["hidden_dim"]) % 8:
        raise SpecAdapterError("train.ppo.hidden_dim은 8의 배수여야 한다(GroupNorm 8그룹).")
    if ev["decoder"] not in ("argmax", "sample"):
        raise SpecAdapterError("eval.decoder는 argmax 또는 sample.")
    if ev["decoder"] == "sample" and not (ev.get("temperature") and float(ev["temperature"]) > 0):
        raise SpecAdapterError("eval.decoder=sample이면 양의 eval.temperature가 필요하다.")

    suite_dir, source = resolve_suite_dir(course)
    device = str(train["device"])
    if device not in ("auto", "cpu", "cuda"):
        raise SpecAdapterError("train.device는 auto, cpu, cuda 중 하나.")
    if device == "auto":
        device = "cpu"
        if device_probe:
            try:
                import torch
                device = "cuda" if torch.cuda.is_available() else "cpu"
            except Exception:  # noqa: BLE001
                device = "cpu"
    cfg = LearnConfig(raw=raw, team=sec["team"], course=course, link=link, method=method, train=train, eval=ev,
                      learn=learn, ppo=ppo, suite_dir=suite_dir, suite_dir_source=source, device=device,
                      warnings=warnings)
    plan = cfg.budget_plan()             # F2(X4a-01·02): 실행 불가 예산(BC가 총 예산을 다 씀 등)은 학습 시작 전에 오류
    warnings.extend(plan["warnings"])
    return cfg


def ppo_hyper(cfg: LearnConfig, total_updates: Optional[int] = None):
    from .ppo import PPOHyper
    p = cfg.ppo
    return PPOHyper(gamma=float(p["gamma"]), gae_lambda=float(p["gae_lambda"]), clip_coef=float(p["clip_coef"]),
                    value_clip_coef=float(p["value_clip_coef"]), value_loss_coef=float(p["value_loss_coef"]),
                    entropy_coef_start=float(p["entropy_coef_start"]), entropy_coef_end=float(p["entropy_coef_end"]),
                    lr=float(p["lr"]), max_grad_norm=float(p["max_grad_norm"]), target_kl=float(p["target_kl"]),
                    ppo_epochs=int(p["ppo_epochs"]), minibatch_size=int(p["minibatch_size"]),
                    total_updates=int(total_updates if total_updates is not None else cfg.total_updates()))


__all__ = ["LearnConfig", "SpecAdapterError", "adapt", "ppo_hyper", "DEFAULTS", "LEARN_DEFAULTS", "PPO_DEFAULTS",
           "resolve_suite_dir", "is_held_out", "merge_module_options", "HASH_DROP_IF_DEFAULT"]
