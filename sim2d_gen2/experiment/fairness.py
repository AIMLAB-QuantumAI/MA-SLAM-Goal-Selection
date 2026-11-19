"""공정 비교 계약 F1~F12(계약 4절) 점검기.

``validate(spec_or_matrix)``는 ``ValidationReport(errors, warnings, info)``를 돌려준다. 오류가 있으면 ``ok == False``.

- 단일 spec 점검: F2(표시 규칙), F5, F10, F11, F12, 그리고 설정 일관성(레지스트리 R*, 링크 L*, 코스 C*, 경로 P*).
- arm 행렬 점검: F1, F2, F3, F4, F5(혼합 표시), F7, F8, F9, F11(규칙 동일).
- F6(용량)은 학습 전에 알 수 없으므로 ``check_capacity(capacity_record, ...)``로 외부 기록을 받아 점검한다.

각 점검 결과(``Finding``)는 한국어 메시지, 근거 필드 이름, 고치는 방법을 담는다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from . import budget as _budget
from . import levels as _levels
from . import registry as _registry
from .spec import (HELD_OUT_PREFIX, PROJECT_ROOT, REQUIRED_REPORT_STATS, SELECTION_RULES, ExperimentSpec, Finding,
                   ValidationReport, is_held_out, resolve_suite_dir)


@dataclass(frozen=True)
class FairnessCheck:
    id: str
    title: str
    scope: str                 # spec | matrix | both | external
    default_severity: str      # error | warning
    fields: Tuple[str, ...]
    fix: str


CHECKS: Dict[str, FairnessCheck] = {c.id: c for c in (
    FairnessCheck("F1", "같은 학습 지도 집합·학습 시드", "both", "error",
                  ("course.train_set", "course.families", "course.train_max_maps", "course.map_seed_policy",
                   "course.map_seed", "train.seeds"),
                  "모든 학습 arm의 학습 지도 설정과 train.seeds를 같게 한다. 학습 지도 수 요인 arm은 course.train_maps_factor_tag로 표시한다."),
    FairnessCheck("F2", "같은 학습 예산(환경 결정 수)", "both", "error",
                  ("train.total_decisions", "train.budget_factor", "train.budget_factor_tag"),
                  "train.total_decisions를 같게 한다. 학습량 요인 arm(S1-7)만 budget_factor와 budget_factor_tag를 함께 둔다."),
    FairnessCheck("F3", "같은 평가 지도·시드·지평·링크 조건·규약, 같은 짝", "matrix", "error",
                  ("course.eval_sets", "course.max_maps", "course.families", "eval.*", "link.eval_conditions",
                   "link.custom_conditions", "link.info_structure"),
                  "평가 관련 필드를 기준 spec에서 그대로 물려받게 한다(행렬 요인에 넣지 않는다)."),
    FairnessCheck("F4", "평가 디코더 사전 지정, 같은 종류끼리 비교", "matrix", "warning",
                  ("eval.decoder", "eval.temperature"), "모든 학습 arm의 eval.decoder를 같게 하거나 표에 표시한다."),
    FairnessCheck("F5", "정보 등급 병기", "both", "error", ("method.info_class",),
                  "method.info_class를 레지스트리에서 도출한 값과 같게 적는다(registry.derive_info_class)."),
    FairnessCheck("F6", "용량 기록(파라미터 수, 결정당 추론 시간, 계획기 비용)", "external", "warning",
                  ("capacity_record", "fairness.capacity_ratio_warn"),
                  "학습 뒤 capacity_record를 채워 check_capacity로 점검한다. 2배 넘게 차이 나면 용량을 맞춘 arm을 추가한다."),
    FairnessCheck("F7", "같은 하이퍼파라미터 조정 노력", "matrix", "warning",
                  ("train.ppo", "train.hyperparam_policy"), "모든 학습 arm이 같은 train.ppo와 hyperparam_policy를 쓴다."),
    FairnessCheck("F8", "열화 강건 학습 arm에는 열화 일치 기준선", "matrix", "error",
                  ("method.training_distribution", "link.degradation_matched_training", "link.train_randomize_spread"),
                  "행렬에 b0_degradation_matched 프리셋(같은 열화 노출, link.degradation_matched_training=True)을 추가한다."),
    FairnessCheck("F9", "비학습 기준선도 같은 하네스·링크·규약·지평", "matrix", "error",
                  ("eval.harness", "eval.horizon", "link.eval_conditions"),
                  "비학습 기준선 arm을 같은 기준 spec에서 만든다(method.preset 요인)."),
    FairnessCheck("F10", "보류 집합은 동결 기록 없이 평가하지 않음", "spec", "error",
                  ("course.eval_sets", "course.unlock_record"),
                  "평가 목록에서 test_*를 빼거나, 사전등록 동결 기록({\"status\": \"FROZEN\"})을 course.unlock_record에 둔다."),
    FairnessCheck("F11", "모델 선택 규칙은 학습 전에 정하고 검증 집합 한 곳에서만", "both", "error",
                  ("train.selection_rule", "train.selection_split", "train.early_stopping", "course.select_set"),
                  "train.selection_split을 course.select_set(검증 집합)과 같게 하고 사전 정의된 규칙을 쓴다."),
    FairnessCheck("F12", "통계 보고(짝 비, 층화 부트스트랩, 검열, RMST, 개선 확률)", "spec", "warning",
                  ("eval.report", "eval.bootstrap"), "eval.report에 필수 통계를 모두 넣고 bootstrap.strata에 train_seed와 map을 둔다."),
)}


# ---------------------------------------------------------------------------------------------------- 도우미
def _sev(spec: ExperimentSpec, cid: str) -> str:
    base = CHECKS[cid].default_severity
    override = spec.fairness.severity_overrides.get(cid)
    if override == "error":
        return "error"
    return base   # 등급 내리기는 허용하지 않는다(계약 위반을 숨기지 않기 위해)


def _f(spec: ExperimentSpec, cid: str, message: str, arms: Sequence[str] = (), fields: Optional[Sequence[str]] = None,
       severity: Optional[str] = None) -> Finding:
    c = CHECKS[cid]
    return Finding(cid, severity or _sev(spec, cid), message, tuple(fields or c.fields), c.fix, tuple(arms))


def _enabled(spec: ExperimentSpec, cid: str) -> bool:
    return cid in spec.fairness.enabled


def _get(d: Mapping[str, Any], path: str) -> Any:
    node: Any = d
    for p in path.split("."):
        node = node[p]
    return node


def _section(spec: ExperimentSpec, paths: Iterable[str]) -> Dict[str, Any]:
    d = spec.to_dict()
    return {p: _get(d, p) for p in paths}


def _differ(arms: Sequence[Tuple[str, ExperimentSpec]], paths: Iterable[str]) -> Dict[str, List[str]]:
    """경로별로 값이 기준(첫 arm)과 다른 arm 이름."""
    paths = list(paths)
    if not arms:
        return {}
    ref = _section(arms[0][1], paths)
    out: Dict[str, List[str]] = {}
    for label, spec in arms[1:]:
        cur = _section(spec, paths)
        for p in paths:
            if json.dumps(cur[p], sort_keys=True) != json.dumps(ref[p], sort_keys=True):
                out.setdefault(p, []).append(label)
    return out


def _learned(arms):
    return [(l, s) for l, s in arms if s.method.kind == "learned"]


def _heuristic(arms):
    return [(l, s) for l, s in arms if s.method.kind == "heuristic"]


EVAL_PATHS = ("course.suite_name", "course.eval_sets", "course.max_maps", "course.families", "eval.horizon",
              "eval.coverage_target", "eval.seeds_per_map", "eval.eval_seed_base", "eval.pairing", "eval.harness",
              "eval.metrics", "eval.report", "eval.bootstrap", "link.eval_conditions", "link.info_structure")


# ---------------------------------------------------------------------------------------------------- 단일 spec 점검
def check_spec(spec: ExperimentSpec, *, check_files: bool = False, arm: Optional[str] = None) -> List[Finding]:
    arms = (arm,) if arm else ()
    out: List[Finding] = []

    def add(cid, msg, fields=None, severity=None):
        if cid.startswith("F") and not _enabled(spec, cid):
            return
        out.append(_f(spec, cid, msg, arms, fields, severity))

    # 꺼진 오류급 항목 알림
    for cid, c in CHECKS.items():
        if cid not in spec.fairness.enabled and c.default_severity == "error":
            out.append(Finding("FX", "warning", f"{cid}({c.title})가 꺼져 있다. 계약 위반이 보고되지 않는다.",
                               ("fairness.enabled",), "특별한 이유가 없으면 켠다.", arms))

    # 레지스트리 계약
    for finding in _registry.check_method(spec):
        out.append(Finding(finding.check_id, finding.severity, finding.message, finding.fields, finding.fix, arms))

    # F1 (단일): 학습 집합이 보류·검증과 겹치지 않음
    if spec.method.kind == "learned":
        if is_held_out(spec.course.train_set):
            add("F1", f"학습 집합 {spec.course.train_set}이 보류 집합이다.", ("course.train_set",))
        if spec.course.train_set == spec.course.select_set:
            add("F1", "학습 집합과 선택 집합이 같다.", ("course.train_set", "course.select_set"))
        if spec.course.train_maps_factor_tag and spec.course.train_max_maps is None:
            add("F1", "train_maps_factor_tag가 있는데 train_max_maps가 None이다.", ("course.train_maps_factor_tag",))

    # F2 (단일): 학습량 요인 표시 규칙
    if spec.method.kind == "learned":
        bf, tag = spec.train.budget_factor, spec.train.budget_factor_tag
        if bf != 1.0 and not tag:
            add("F2", f"budget_factor={bf}인데 budget_factor_tag가 없다(의도적 예외 표시 필요).",
                ("train.budget_factor", "train.budget_factor_tag"))
        if tag and bf == 1.0:
            add("F2", "budget_factor_tag가 있는데 budget_factor가 1이다.", ("train.budget_factor_tag",))
        if spec.train.total_decisions is None and "ppo" in spec.train.stages:
            out.append(Finding("F2", "info", f"학습 예산이 아직 없다({spec.train.budget_note}). 학습 전에 기록한다.",
                               ("train.total_decisions",), CHECKS["F2"].fix, arms))
        # (F2 수정, X4a-01·02) 실제 예산 계획: BC 단계 비용, 예산 방식, 실행 가능 여부
        try:
            plan = _budget.effective_decisions(spec)
        except _budget.BudgetError as exc:
            add("F2", str(exc), ("train.total_decisions", "train.budget_accounting", "method.module_options"))
        else:
            if plan["budget_accounting"] == "ppo_only":
                if plan["bc_env_decisions"] > 0:
                    add("F2", plan["warnings"][0], ("train.budget_accounting",), severity="warning")
                else:
                    out.append(Finding("F2", "info", "train.budget_accounting=ppo_only지만 BC 단계가 없어 차이가 없다.",
                                       ("train.budget_accounting",), "", arms))
            if plan["budget_kind"] == "bc_only":
                out.append(Finding("F2", "info", f"복제만 하는 arm(예산 종류 bc_only, PPO 없음): 환경 결정 "
                                   f"{plan['bc_env_decisions']}개. 다른 종류의 예산이라 F2 동일 예산 비교에서 빠진다.",
                                   ("train.stages", "method.module_options"), "", arms))

    # F5 (단일): 정보 등급 선언과 도출 일치
    derived = _registry.derive_info_class(spec.method)
    if spec.method.info_class is None:
        add("F5", f"정보 등급이 비어 있다(도출 값 {derived}).", ("method.info_class",))
    elif spec.method.info_class != derived:
        add("F5", f"정보 등급 선언 {spec.method.info_class}이 모듈에서 도출한 {derived}와 다르다.", ("method.info_class",))

    # F10
    held = [s for s in spec.course.eval_sets if is_held_out(s)]
    if held:
        rec = spec.course.unlock_record
        if rec is None:
            add("F10", f"보류 집합 {held}을 평가 목록에 넣었는데 동결 기록(course.unlock_record)이 없다.")
        elif isinstance(rec, Mapping):
            if rec.get("status") != "FROZEN":
                add("F10", f"동결 기록의 status가 FROZEN이 아니다({rec.get('status')!r}).")
        else:
            if not check_files:
                add("F10", f"동결 기록이 파일 경로({rec})라서 확인하지 않았다. validate(..., check_files=True)로 다시 점검한다.")
            else:
                p = Path(rec)
                p = p if p.is_absolute() else PROJECT_ROOT / p
                try:
                    status = json.loads(p.read_text(encoding="utf-8")).get("status")
                except (OSError, ValueError) as exc:
                    add("F10", f"동결 기록 파일을 읽지 못했다({rec}: {type(exc).__name__}).")
                else:
                    if status != "FROZEN":
                        add("F10", f"동결 기록 파일의 status가 FROZEN이 아니다({status!r}).")

    # F11 (단일)
    if spec.method.kind == "learned":
        tr = spec.train
        if tr.selection_rule not in SELECTION_RULES:
            add("F11", f"선택 규칙 {tr.selection_rule!r}은 사전 정의된 규칙이 아니다({', '.join(SELECTION_RULES)}).",
                ("train.selection_rule",))
        if tr.selection_split != spec.course.select_set:
            add("F11", f"선택 집합 train.selection_split={tr.selection_split}이 course.select_set={spec.course.select_set}과 다르다.",
                ("train.selection_split", "course.select_set"))
        if is_held_out(tr.selection_split) or is_held_out(spec.course.select_set):
            add("F11", "모델 선택에 보류 집합을 쓴다.", ("train.selection_split", "course.select_set"))
        if tr.early_stopping and tr.early_stopping != spec.course.select_set:
            add("F11", f"조기 종료 집합 {tr.early_stopping}이 검증 집합이 아니다.", ("train.early_stopping",))

    # F12
    missing = [s for s in REQUIRED_REPORT_STATS if s not in spec.eval.report]
    if missing:
        add("F12", f"보고 통계가 빠졌다: {', '.join(missing)}. 점추정만 보고하지 않는다.", ("eval.report",))
    strata = list(spec.eval.bootstrap.get("strata", ()))
    if not {"train_seed", "map"} <= set(strata):
        add("F12", f"부트스트랩 층에 train_seed와 map이 모두 있어야 한다(현재 {strata}).", ("eval.bootstrap",))
    if len(spec.train.seeds) < 5 and spec.method.kind == "learned":
        add("F12", f"학습 시드가 {len(spec.train.seeds)}개다(계약 권장 5개 이상).", ("train.seeds",), severity="warning")

    # 링크(L): 조건 존재, 학습 프로필·규약 존재, 2x2
    lk = spec.link
    for name in lk.train_profiles:
        try:
            _levels.check_profile(name)
        except ValueError as exc:
            out.append(Finding("L1", "error", str(exc), ("link.train_profiles",), "link_profiles의 이름을 쓴다.", arms))
    for name in lk.train_protocols:
        try:
            _levels.check_protocol(name, lk.train_encoding)
        except ValueError as exc:
            out.append(Finding("L1", "error", str(exc), ("link.train_protocols",), "transport 규약 이름을 쓴다.", arms))
    conds = []
    for name in lk.eval_conditions:
        try:
            conds.append(_levels.get_condition(name, lk.custom_conditions))
        except (KeyError, ValueError) as exc:
            out.append(Finding("L2", "error", str(exc).strip('"'), ("link.eval_conditions",),
                               "levels.LEVELS의 이름을 쓰거나 link.custom_conditions에 정의한다.", arms))
    for c in conds:
        if c.info_structure != lk.info_structure:
            out.append(Finding("L3", "warning", f"조건 {c.name}의 정보 구조 {c.info_structure}가 link.info_structure={lk.info_structure}와 다르다.",
                               ("link.eval_conditions", "link.info_structure"), "같은 정보 구조 조건만 쓴다.", arms))
    if conds:
        grid = _levels.generalization_grid(spec, conds)      # X4a-05: 모듈 옵션까지 반영한 실제 학습 분포로 분류
        empty = [k for k, v in grid.items() if not v]
        out.append(Finding("L4", "info", "일반화 2x2 배정: " + "; ".join(f"{k}={v}" for k, v in grid.items()),
                           ("link.train_profiles", "link.train_protocols", "link.eval_conditions"), "", arms))
        if empty and len(conds) > 1:
            out.append(Finding("L4", "warning", f"2x2 칸 중 평가 조건이 없는 칸: {', '.join(empty)}.",
                               ("link.eval_conditions",), "규약 일반화를 보이려면 네 칸을 모두 채운다.", arms))
    out.append(Finding("L5", "info", "링크는 표준 모형 기반 합성이며 측정으로 보정되지 않았다(실측 일반화 주장 금지).",
                       ("link",), "", arms))
    out += _check_eval_only(lk, conds, arms)

    # 열화 학습 설정 일관성(F8 단일 부분)
    exposure, robust = _registry.degradation_modules(spec.method)
    if lk.train_randomize_spread > 0 and not exposure:
        add("F8", "link.train_randomize_spread>0인데 link_randomizer 모듈이 없다.", ("link.train_randomize_spread",))
    if exposure and lk.train_randomize_spread == 0:
        out.append(Finding("F8", "warning", "link_randomizer가 있는데 spread가 0이다(프로필 표본만 바뀐다).",
                           ("link.train_randomize_spread",), "의도라면 그대로 둔다.", arms))
    if lk.train_map_drop_prob > 0 and "message_dropout" not in spec.method.training_distribution:
        add("F8", "link.train_map_drop_prob>0인데 message_dropout 모듈이 없다.", ("link.train_map_drop_prob",))
    if lk.degradation_matched_training and not _is_pure_matched_baseline(spec):
        add("F8", "degradation_matched_training=True인 arm은 B0 조립에 열화 노출 모듈만 더한 것이어야 한다.",
            ("link.degradation_matched_training", "method"))

    # 코스(C)·팀(T)·경로(P)·목표
    if spec.team.n_robots != spec.team.suite_team_profile:
        out.append(Finding("T1", "info", f"팀 {spec.team.n_robots}대가 지도 스위트 프로필({spec.team.suite_team_profile}대)과 다르다."
                           " 같은 지도를 다른 팀 크기로 쓴다.", ("team.n_robots",), "", arms))
    if spec.course.suite_dir and Path(spec.course.suite_dir).is_absolute():
        out.append(Finding("P1", "warning", "course.suite_dir가 절대 경로다. JSON에 그대로 남는다(해시에는 들어가지 않는다).",
                           ("course.suite_dir",), "환경변수 MA_SLAM_GEN2_SUITE_DIR로 지정한다.", arms))
    if check_files:
        suite, source = resolve_suite_dir(spec)
        if not (suite / "catalog.json").is_file():
            out.append(Finding("C1", "error", f"지도 스위트 catalog.json이 없다({source}).", ("course.suite_dir",),
                               "MA_SLAM_GEN2_SUITE_DIR 또는 course.suite_dir를 고친다.", arms))
        else:
            cat = json.loads((suite / "catalog.json").read_text(encoding="utf-8"))
            sizes = cat.get("team_sizes")
            if sizes and spec.team.suite_team_profile not in sizes:
                out.append(Finding("C1", "warning", f"catalog team_sizes={sizes}에 프로필 {spec.team.suite_team_profile}이 없다.",
                                   ("team.suite_team_profile",), "", arms))
    if spec.targets.status != "frozen":
        out.append(Finding("TG", "info", "성능 목표는 제안값(미동결)이며 판정에 쓰지 않는다.", ("targets.status",), "", arms))
    return out


def _check_eval_only(lk, conds, arms) -> List[Finding]:
    """L6: 선언된 평가 전용 목록(``link.eval_only_profiles``, ``eval_only_protocols``)과 학습 목록·평가 조건의 일관성.

    목록이 비어 있으면 "선언하지 않음"이며 점검하지 않는다(M7a는 계획서 5.3절 기본 배정을 쓴다). 2x2 칸 분류
    (``levels.classify_condition``)는 학습 목록에서만 도출하므로 이 목록이 칸을 바꾸지 않는다. 이 점검은 (1) 평가 전용으로
    선언한 것이 학습 분포에 들어가지 않았는지(오류), (2) "미본" 칸 조건이 선언된 평가 전용 목록에서 왔는지(경고)를 본다.
    """
    out: List[Finding] = []
    if not (lk.eval_only_profiles or lk.eval_only_protocols):
        return out
    for name in lk.eval_only_profiles:
        try:
            _levels.check_profile(name)
        except ValueError as exc:
            out.append(Finding("L1", "error", str(exc), ("link.eval_only_profiles",), "link_profiles의 이름을 쓴다.", arms))
    for name in lk.eval_only_protocols:
        try:
            _levels.check_protocol(name, lk.train_encoding)
        except ValueError as exc:
            out.append(Finding("L1", "error", str(exc), ("link.eval_only_protocols",), "transport 규약 이름을 쓴다.", arms))
    leak_p = sorted(set(lk.train_profiles) & set(lk.eval_only_profiles))
    leak_q = sorted(set(lk.train_protocols) & set(lk.eval_only_protocols))
    if leak_p or leak_q:
        out.append(Finding("L6", "error", f"평가 전용으로 선언한 프로필 {leak_p}·규약 {leak_q}이 학습 목록에 있다.",
                           ("link.train_profiles", "link.train_protocols", "link.eval_only_profiles",
                            "link.eval_only_protocols"), "학습 목록이나 평가 전용 목록에서 뺀다(계획서 5.3절 배정).", arms))
    for c in conds:
        stray = []
        if lk.eval_only_profiles and c.profile not in lk.train_profiles and c.profile not in lk.eval_only_profiles:
            stray.append(f"프로필 {c.profile}")
        if lk.eval_only_protocols and c.protocol not in lk.train_protocols and c.protocol not in lk.eval_only_protocols:
            stray.append(f"규약 {c.protocol}")
        if stray:
            out.append(Finding("L6", "warning", f"평가 조건 {c.name}의 {', '.join(stray)}이 학습 목록에도 평가 전용 목록에도 없다.",
                               ("link.eval_conditions", "link.eval_only_profiles", "link.eval_only_protocols"),
                               "평가 전용 목록에 넣거나 의도(예: legacy 사다리)를 기록한다.", arms))
    return out


def _b0_method_defaults() -> Dict[str, Any]:
    from .spec import MethodSpec
    d = MethodSpec().to_dict()
    for k in ("name", "plan_id", "info_class", "training_distribution", "module_options"):
        d.pop(k)
    return d


def _is_pure_matched_baseline(spec: ExperimentSpec) -> bool:
    d = spec.method.to_dict()
    for k in ("name", "plan_id", "info_class"):
        d.pop(k)
    td = d.pop("training_distribution")
    options = d.pop("module_options")          # 열화 노출 모듈의 옵션만 허용한다(그 밖의 모듈은 B0 조립에 없다)
    exposure, robust = _registry.degradation_modules(spec.method)
    return (d == _b0_method_defaults() and not robust and len(exposure) == len(td) and len(td) > 0
            and set(options) <= set(td))


def budget_plans(arms) -> Dict[str, Dict[str, Any]]:
    """arm 이름 -> ``budget.effective_decisions`` 계획. 계산할 수 없는 arm은 ``{"error": 메시지}``.
    ``arms``는 (이름, ExperimentSpec 또는 학습기 사전(``learn`` 구획 포함 가능)) 목록이다."""
    out: Dict[str, Dict[str, Any]] = {}
    for label, spec in arms:
        try:
            out[label] = _budget.effective_decisions(spec)
        except (_budget.BudgetError, TypeError) as exc:
            out[label] = {"error": str(exc)}
    return out


def _tag_of(spec) -> Optional[str]:
    if isinstance(spec, Mapping):
        return (spec.get("train") or {}).get("budget_factor_tag")
    return spec.train.budget_factor_tag


def check_learner_budgets(arms, *, rel_tol: float = 0.0) -> List[Finding]:
    """학습기 사전 spec(``learn`` 구획의 ``total_updates``·``budget_unit``·``prior_stage_decisions`` 포함 가능) 목록의 F2 점검.
    ``validate()``는 설정층 ``ExperimentSpec``만 받아 ``learn`` 덮어쓰기를 모르므로, 노트북이 실제로 넘길 사전을 이 함수로
    점검한다(X4a-02). 계산은 ``validate()``와 같은 ``budget.effective_decisions``다."""
    out: List[Finding] = []

    def add(cid, msg, arm_labels=(), fields=None, severity=None):
        c = CHECKS[cid]
        out.append(Finding(cid, severity or c.default_severity, msg, tuple(fields or c.fields), c.fix, tuple(arm_labels)))

    arms = list(arms)
    for label, plan in budget_plans(arms).items():
        if "error" in plan:
            add("F2", f"{label}: {plan['error']}", [label])
    out += _check_effective_budgets(arms, rel_tol, add)
    return out


def _check_effective_budgets(learned, tol: float, add) -> List[Finding]:
    """F2(X4a-01·02): 올림 뒤 **실제** 사용 결정 수(BC 포함 총합 또는 ppo_only의 PPO 몫)가 arm 사이 같아야 한다.

    비교 대상: 예산이 정해졌고(``defined``), 학습량 요인 표시(``budget_factor_tag``)가 없고, 예산 종류가 ``bc_only``가 아닌 arm.
    ``bc_only``(M2c E1) arm은 다른 종류의 예산이므로 정보로만 보고한다. 예산 방식이 섞이면 오류."""
    out: List[Finding] = []
    plans = budget_plans(learned)
    comparable = {l: p for l, p in plans.items() if "error" not in p and p["defined"]
                  and p["budget_kind"] != "bc_only" and not _tag_of(dict(learned)[l])}
    # BC가 없는 arm은 두 방식에서 값이 같으므로, 방식 혼합은 BC가 있는 arm끼리만 오류로 본다.
    with_bc = {l: p["budget_accounting"] for l, p in comparable.items() if p["bc_env_decisions"] > 0}
    if len(set(with_bc.values())) > 1:
        add("F2", f"BC 단계가 있는 arm마다 예산 방식(train.budget_accounting)이 다르다: {with_bc}.", list(with_bc),
            ("train.budget_accounting",))
    used = {l: p["counted_in_unit"] for l, p in comparable.items()}
    if used:
        hi, lo = max(used.values()), min(used.values())
        if (hi - lo) > tol * hi:
            target = _budget.suggest_total(list(comparable.values()))
            hint = (f" train.total_decisions를 {target}로 조정하면 모든 arm이 올림 없이 같은 결정 수를 쓴다."
                    if target is not None else "")
            detail = {l: {"requested": p["requested_in_unit"], "used": p["counted_in_unit"],
                          "rollout": p["rollout_steps"], "bc": p["bc_env_decisions"]} for l, p in comparable.items()}
            add("F2", f"올림 뒤 실제 학습 결정 수가 arm마다 다르다(요청 값이 같아도): {detail}. 롤아웃 길이"
                      f"(train.ppo.rollout_steps)와 BC 반복당 결정 수를 맞추거나 총 결정 수를 조정하세요.{hint}",
                [l for l, v in used.items() if v != max(set(used.values()), key=list(used.values()).count)],
                ("train.total_decisions", "train.ppo", "method.module_options"))
    for l, p in plans.items():
        if "error" in p:
            continue
        if p["budget_kind"] == "bc_only":
            ref_used = next(iter(comparable.values()))["total_env_decisions"] if comparable else None
            add("F2", f"bc_only arm(의도적 예외, 다른 종류의 예산): {l}의 총 환경 결정 수 {p['bc_env_decisions']}"
                      + (f", 비교 arm은 {ref_used}" if ref_used is not None else "") + ". 결과표에서 따로 표시한다.",
                [l], ("train.stages",), severity="info")
        elif p["bc_env_decisions"] > 0 and p["defined"]:
            add("F2", f"{l}: BC {p['bc_env_decisions']} + PPO {p['ppo_env_decisions']} = 총 {p['total_env_decisions']} "
                      f"환경 결정(예산 방식 {p['budget_accounting']}).", [l], ("train.budget_accounting",), severity="info")
    return out


def _check_suite_identity(arms, learned, add) -> List[Finding]:
    """F1(학습 집합)·F3(평가 집합)의 내용 비교. 경로나 환경변수가 달라도 내용이 같으면 통과, 경로가 같아도 내용 확인이
    안 되면 정보로 남긴다. 보류 집합의 id 목록은 읽지 않는다(``manifest.suite_identity``는 카탈로그 기록만 읽는다)."""
    from .manifest import suite_identity
    out: List[Finding] = []
    ident: Dict[str, Tuple[str, Dict[str, Any]]] = {}
    learned_labels = {l for l, _s in learned}
    for label, spec in arms:
        path, _source = resolve_suite_dir(spec)
        sets = [s for s in spec.course.eval_sets if not is_held_out(s)]
        if label in learned_labels:
            sets += [spec.course.train_set, spec.course.select_set]
        ident[label] = (str(path), suite_identity(path, sets, team_profile=spec.team.suite_team_profile,
                                                  families=spec.course.families))
    files = {l: json.dumps(v[1]["catalog_files_sha256"], sort_keys=True) for l, v in ident.items()}
    missing = [l for l, v in ident.items() if "MISSING" in v[1]["catalog_files_sha256"].values()]
    paths = {v[0] for v in ident.values()}
    first = next(iter(files))
    differ = [l for l, f in files.items() if f != files[first]]
    if differ:
        add("F3", f"arm 사이 지도 스위트 내용(카탈로그·번들 해시)이 다르다: 기준 {first}({ident[first][0]}), 다른 arm "
                  f"{ {l: ident[l][0] for l in differ} }. 환경변수(MA_SLAM_GEN2_SUITE_DIR 등)나 course.suite_dir를 확인한다.",
            differ, ("course.suite_dir", "course.suite_name"))
        if set(differ) & learned_labels:
            add("F1", "학습 arm 사이 지도 스위트 내용이 다르다(학습 지도 동일성 위반).", sorted(set(differ) & learned_labels),
                ("course.suite_dir", "course.suite_name"))
    elif missing and len(paths) > 1:
        add("F3", f"지도 스위트 카탈로그를 찾지 못했고 arm마다 위치가 다르다({sorted(paths)}). 내용 동일성을 확인할 수 없다.",
            missing, ("course.suite_dir",))
    elif missing:
        out.append(Finding("F3", "info", f"지도 스위트 카탈로그를 찾지 못해 내용 동일성을 확인하지 못했다({sorted(paths)}).",
                           ("course.suite_dir",), "", tuple(missing)))
    profile_of = {l: s.team.suite_team_profile for l, s in arms}
    groups: Dict[Any, List[str]] = {}
    for l in ident:                       # 팀 프로필이 다른 arm(규모 요인)은 지도 집합이 원래 다르다: 같은 프로필끼리 비교
        groups.setdefault(profile_of[l], []).append(l)
    for group in (groups.values() if not differ else ()):
        for kind, labels in (("F1", [l for l in group if l in learned_labels]), ("F3", list(group))):
            if len(labels) < 2:
                continue
            common = None
            for l in labels:
                sets = ident[l][1]["sets"]
                common = set(sets) if common is None else common & set(sets)
            for s in sorted(common or ()):
                vals = {l: ident[l][1]["sets"][s]["ids_sha256"] for l in labels}
                ref_v = next(iter(vals.values()))
                bad = [l for l, v in vals.items() if v != ref_v]
                if bad:
                    add(kind, f"집합 {s}의 지도 id·파일 해시 목록이 arm마다 다르다(팀 프로필·families 거름 포함).", bad,
                        ("team.suite_team_profile", "course.families"))
    return out


# ---------------------------------------------------------------------------------------------------- 행렬 점검
def check_matrix(arms: Sequence[Tuple[str, ExperimentSpec]]) -> List[Finding]:
    out: List[Finding] = []
    if not arms:
        return [Finding("M0", "error", "arm이 없다.", (), "행렬을 다시 만든다.")]
    ref = arms[0][1]

    def add(cid, msg, arm_labels=(), fields=None, severity=None):
        if cid.startswith("F") and not _enabled(ref, cid):
            return
        out.append(_f(ref, cid, msg, arm_labels, fields, severity))

    # M0: 공정성 계약 자체가 같아야 한다
    diff = _differ(arms, ["fairness"])
    if diff:
        out.append(Finding("M0", "error", "arm마다 공정성 계약(fairness)이 다르다.", ("fairness",),
                           "공정성 계약은 기준 spec에서만 바꾼다.", tuple(diff["fairness"])))
    shas: Dict[str, str] = {}
    for label, spec in arms:
        h = spec.spec_sha256()
        if h in shas:
            out.append(Finding("M1", "error", f"arm {label}와 {shas[h]}의 내용이 같다(해시 {h[:12]}).", (),
                               "중복 arm을 뺀다.", (label, shas[h])))
        shas.setdefault(h, label)

    learned = _learned(arms)
    heur = _heuristic(arms)
    # 팀 크기 묶음 안내
    teams = sorted({s.team.n_robots for _l, s in arms})
    if len(teams) > 1:
        out.append(Finding("M2", "info", f"팀 크기 {teams}가 섞여 있다. 짝 비교는 같은 팀 크기 안에서만 한다.",
                           ("team.n_robots",), "", ()))

    # F1
    f1_paths = ["course.suite_name", "course.train_set", "course.families", "course.map_seed_policy", "course.map_seed",
                "train.seeds"]
    for p, bad in _differ(learned, f1_paths).items():
        add("F1", f"학습 arm 사이에 {p}가 다르다.", bad, (p,))
    untagged = [(l, s) for l, s in learned if not s.course.train_maps_factor_tag]
    for p, bad in _differ(untagged, ["course.train_max_maps"]).items():
        add("F1", "표시 없는 학습 arm 사이에 학습 지도 수가 다르다.", bad, (p,))
    tagged = [l for l, s in learned if s.course.train_maps_factor_tag]
    if tagged:
        add("F1", f"학습 지도 수 요인 arm(의도적 예외): {', '.join(tagged)}.", tagged,
            ("course.train_maps_factor_tag",), severity="info")

    # F2
    out += _check_effective_budgets(learned, ref.fairness.budget_rel_tol, add)
    ppo_arms = [(l, s) for l, s in learned if "ppo" in s.train.stages]    # bc_only arm은 다른 종류의 예산(위에서 보고)
    budgets = {l: s.train.total_decisions for l, s in ppo_arms if not s.train.budget_factor_tag}
    tol = ref.fairness.budget_rel_tol
    vals = [v for v in budgets.values() if v is not None]
    if len(set(v is None for v in budgets.values())) > 1:
        add("F2", "일부 학습 arm만 예산이 정해져 있다.", [l for l, v in budgets.items() if v is None],
            ("train.total_decisions",))
    if vals and (max(vals) - min(vals)) > tol * max(vals):
        add("F2", f"학습 예산(결정 수)이 arm마다 다르다: {budgets}.",
            [l for l, v in budgets.items() if v != vals[0]], ("train.total_decisions",))
    for l, s in ppo_arms:
        if s.train.budget_factor_tag:
            base_vals = set(vals) or {None}
            if s.train.total_decisions not in base_vals:
                add("F2", "학습량 요인 arm의 기본 예산이 다른 arm과 다르다(배수만 달라야 한다).", [l],
                    ("train.total_decisions",))
            add("F2", f"학습량 요인 arm(의도적 예외): {l} x{s.train.budget_factor:g} [{s.train.budget_factor_tag}].",
                [l], ("train.budget_factor_tag",), severity="info")

    # F3: 평가 조건 동일 + 조건 정의 동일
    for p, bad in _differ(arms, EVAL_PATHS).items():
        add("F3", f"arm 사이에 평가 설정 {p}가 다르다.", bad, (p,))
    defs = []
    for label, spec in arms:
        try:
            defs.append((label, [c.as_dict() for c in _levels.resolve_conditions(spec.link)]))
        except (KeyError, ValueError):
            pass   # 단일 spec 점검(L2)이 보고
    if defs:
        ref_defs = json.dumps(defs[0][1], sort_keys=True)
        bad = [l for l, d in defs[1:] if json.dumps(d, sort_keys=True) != ref_defs]
        if bad:
            add("F3", "같은 조건 이름이 arm마다 다른 (프로필, 규약)으로 풀린다.", bad, ("link.custom_conditions",))

    # F1·F3 (X4a-04): 해석된 지도 스위트의 **내용**(카탈로그·번들 해시, 집합별 지도 id와 파일 해시)이 같아야 한다
    out += _check_suite_identity(arms, learned, add)

    # F4
    dec = {(s.eval.decoder, s.eval.temperature) for _l, s in learned}
    if len(dec) > 1:
        add("F4", f"평가 디코더가 섞여 있다: {sorted(map(str, dec))}. 같은 종류끼리만 비교하고 표에 표시한다.",
            [l for l, _s in learned])

    # F5: 혼합 표시
    classes = {}
    for l, s in arms:
        classes.setdefault(s.method.info_class or "미기재", []).append(l)
    if len(classes) > 1:
        out.append(Finding("F5", "info", "정보 등급이 섞여 있다. 결과표를 등급별로 나눠 보고한다: " +
                           "; ".join(f"{k}={v}" for k, v in classes.items()), ("method.info_class",), "", ()))

    # F7
    for p, bad in _differ(learned, ["train.ppo", "train.hyperparam_policy", "train.eval_interval"]).items():
        add("F7", f"학습 arm 사이에 {p}가 다르다(조정 노력이 같아야 한다).", bad, (p,))

    # F8
    for label, spec in learned:
        exposure, robust = _registry.degradation_modules(spec.method)
        if not (exposure or robust) or spec.link.degradation_matched_training:
            continue
        found = [l for l, s in learned if l != label and _matches_degradation_baseline(spec, s)]
        if not found:
            add("F8", f"{label}는 열화 강건 학습({', '.join(exposure + robust)})을 쓰는데 같은 열화 노출을 받은 "
                      "열화 일치 기준선 arm이 행렬에 없다.", [label])

    # F9
    if learned and not heur:
        out.append(Finding("F9", "info", "행렬에 비학습 기준선 arm이 없다. 기준선을 따로 평가했다면 같은 기준 spec에서 만들었는지 확인한다.",
                           ("method.kind",), CHECKS["F9"].fix, ()))
    if learned and heur:
        for p, bad in _differ([learned[0]] + heur, ("eval.harness", "eval.horizon", "eval.pairing",
                                                     "link.eval_conditions", "link.info_structure",
                                                     "course.eval_sets")).items():
            add("F9", f"비학습 기준선의 {p}가 학습 arm과 다르다.", bad, (p,))

    # F11 (행렬): 선택 규칙 같음
    for p, bad in _differ(learned, ["train.selection_rule", "train.selection_split"]).items():
        add("F11", f"학습 arm 사이에 {p}가 다르다.", bad, (p,))
    return out


_DEG_IGNORED = ("method", "provenance", "preset_name", "description")


def _matches_degradation_baseline(arm: ExperimentSpec, cand: ExperimentSpec) -> bool:
    """``cand``가 ``arm``의 열화 일치 기준선인가: 표시가 있고, B0 조립 + 같은 열화 노출 모듈, 나머지 설정이 같다."""
    if not cand.link.degradation_matched_training or not _is_pure_matched_baseline(cand):
        return False
    a_exp, _ = _registry.degradation_modules(arm.method)
    c_exp, _ = _registry.degradation_modules(cand.method)
    if set(a_exp) != set(c_exp):
        return False
    if any(arm.method.options_for(n) != cand.method.options_for(n) for n in a_exp):
        return False                              # 같은 열화 노출이어야 한다(모듈 옵션 포함)
    a, c = arm.to_dict(), cand.to_dict()
    for d in (a, c):
        for k in _DEG_IGNORED:
            d.pop(k, None)
        d["link"].pop("degradation_matched_training")
        d["link"].pop("train_map_drop_prob")   # 드롭은 M7a 고유 요소
        d["train"].pop("stages")
    return json.dumps(a, sort_keys=True) == json.dumps(c, sort_keys=True)


# ---------------------------------------------------------------------------------------------------- F6
def check_capacity(capacity_record: Mapping[str, Mapping[str, Any]], arms, *, reference: Optional[str] = None,
                   ratio: Optional[float] = None) -> List[Finding]:
    """``capacity_record``: arm 이름 또는 spec 해시 -> {"trainable_params": int, "infer_ms_per_decision": float,
    "planner_cost_per_decision": float}. 기준 arm(기본: 이름이 B0로 시작하는 첫 학습 arm)과 파라미터 수가
    ``ratio``배(기본 fairness.capacity_ratio_warn) 넘게 다르면 경고."""
    arms = _as_arms(arms)
    learned = _learned(arms)
    out: List[Finding] = []
    if not learned:
        return out
    ratio = ratio or learned[0][1].fairness.capacity_ratio_warn

    def rec(label, spec):
        return capacity_record.get(label) or capacity_record.get(spec.spec_sha256())

    if reference is None:
        reference = next((l for l, s in learned if s.method.name.startswith("B0")), learned[0][0])
    ref_spec = dict(learned)[reference] if reference in dict(learned) else learned[0][1]
    ref_rec = rec(reference, ref_spec)
    for label, spec in learned:
        r = rec(label, spec)
        if r is None:
            out.append(Finding("F6", "warning", f"{label}의 용량 기록이 없다.", ("capacity_record",), CHECKS["F6"].fix, (label,)))
            continue
        missing = [k for k in ("trainable_params", "infer_ms_per_decision") if k not in r]
        if missing:
            out.append(Finding("F6", "warning", f"{label}의 용량 기록에 {missing}이 없다.", ("capacity_record",),
                               CHECKS["F6"].fix, (label,)))
        if ref_rec and "trainable_params" in r and "trainable_params" in ref_rec and label != reference:
            a, b = float(r["trainable_params"]), float(ref_rec["trainable_params"])
            if min(a, b) <= 0 or max(a, b) / min(a, b) > ratio:
                out.append(Finding("F6", "warning", f"{label}의 학습 파라미터 수({int(a)})가 기준 {reference}({int(b)})와 "
                                   f"{ratio:g}배 넘게 다르다.", ("capacity_record",), CHECKS["F6"].fix, (label,)))
    return out


# ---------------------------------------------------------------------------------------------------- 진입점
def _as_arms(obj) -> List[Tuple[str, ExperimentSpec]]:
    if isinstance(obj, ExperimentSpec):
        return [(obj.label(), obj)]
    if hasattr(obj, "arms"):
        return list(obj.arms)
    items = list(obj)
    out = []
    for i, it in enumerate(items):
        if isinstance(it, ExperimentSpec):
            out.append((it.label() if it.label() not in [l for l, _ in out] else f"{it.label()}#{i}", it))
        else:
            out.append((str(it[0]), it[1]))
    return out


def validate(spec_or_matrix, *, check_files: bool = False,
             capacity_record: Optional[Mapping[str, Mapping[str, Any]]] = None) -> ValidationReport:
    """단일 spec, ``ArmMatrix``, 또는 spec 목록·(이름, spec) 목록을 점검한다."""
    report = ValidationReport()
    single = isinstance(spec_or_matrix, ExperimentSpec)
    arms = _as_arms(spec_or_matrix)
    for label, spec in arms:
        report.extend(check_spec(spec, check_files=check_files, arm=None if single else label))
    if not single:
        report.extend(check_matrix(arms))
    if capacity_record is not None:
        report.extend(check_capacity(capacity_record, arms))
    elif any(s.method.kind == "learned" for _l, s in arms):
        report.add(Finding("F6", "info", "용량(파라미터 수, 추론 시간)은 학습 전에는 알 수 없다. 학습 뒤 capacity_record로 점검한다.",
                           ("capacity_record",), CHECKS["F6"].fix))
    if not single:
        # 같은 info 항목이 arm마다 반복되지 않게 줄인다
        seen = set()
        uniq = []
        for f in report.info:
            key = (f.check_id, f.message)
            if key in seen:
                continue
            seen.add(key)
            uniq.append(f)
        report.info = uniq
    return report


def checks_table() -> List[Dict[str, str]]:
    return [{"id": c.id, "title": c.title, "scope": c.scope, "severity": c.default_severity,
             "fields": ", ".join(c.fields), "fix": c.fix} for c in CHECKS.values()]
