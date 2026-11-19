"""실제 학습 예산 산출(F2, X4a-01·02 수정, 2026-11-19).

``effective_decisions(spec)``는 공정성 점검(``fairness`` F2)과 학습기(``learn.spec_adapter.LearnConfig``,
``learn.modules.bc_runner``, ``learn.run``, M2c ``BCAuxLoss``의 가중치 일정)가 **함께 쓰는 단 하나의 예산 계산**이다.
요청 값(``train.total_decisions``)이 아니라 올림 뒤 실제로 쓰는 환경 결정 수를 돌려준다.

규칙
----
* 예산 단위: ``learn.budget_unit``(``env_decisions``: 환경 step 수, ``robot_decisions``: step x 로봇 수). 설정층
  ``ExperimentSpec``에는 ``learn`` 구획이 없으므로 기본 ``env_decisions``.
* 요청 예산 = ``train.total_decisions x train.budget_factor``(단위는 위와 같다).
* BC 단계 비용(M2c E1: 교사 롤아웃과 DAgger 반복) = ``dagger_iterations x decisions_per_iteration`` 환경 결정
  (``method.module_options.bc_runner``, 없으면 ``bc_runner.RUNNER_DEFAULTS``와 같은 기본값). 코어 E2 실행처럼 BC가 이미 끝난
  파생 spec은 ``learn.prior_stage_decisions``(실제로 쓴 E1 결정 수)로 받는다.
* ``train.budget_accounting``:
    - ``total_including_bc``(기본, 보수적 공정성): BC 비용을 총 예산에 포함한다. PPO 몫 = 요청 - BC. PPO 몫이 0 이하면 오류.
      F2는 arm 사이 **총 결정 수(BC + PPO, 올림 뒤)**를 비교한다.
    - ``ppo_only``: BC 비용을 예산에서 빼지 않는다. F2는 PPO 결정 수만 비교하고 경고를 남긴다(결과표에 표시).
* PPO 업데이트 수 = ``ceil(PPO 몫 / 업데이트당 결정 수)``. ``learn.total_updates``를 주면 그 값(스모크 전용, 기록에 표시).
* 예산 종류(``budget_kind``): ``ppo``(PPO만), ``bc_plus_ppo``(M2c E2), ``bc_only``(M2c E1, PPO 없음). ``bc_only``는 다른 종류의
  예산이므로 F2 동일 예산 비교에서 빠지고(의도적 예외), 총 결정 수가 정보로 보고된다.

이 파일은 numpy·torch를 임포트하지 않는다(설정층에서 가볍게 부르기 위해).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence

BUDGET_ACCOUNTING = ("total_including_bc", "ppo_only")
DEFAULT_BUDGET_ACCOUNTING = "total_including_bc"
BUDGET_UNITS = ("env_decisions", "robot_decisions")
BUDGET_KINDS = ("ppo", "bc_plus_ppo", "bc_only")

#: ``bc_runner.RUNNER_DEFAULTS``의 예산 관련 두 값(정본은 여기, bc_runner가 이 값을 가져다 쓴다).
BC_BUDGET_DEFAULTS: Dict[str, int] = {"dagger_iterations": 4, "decisions_per_iteration": 2048}
_PPO_ROLLOUT_DEFAULT = 128      # train.PPOConfig.rollout_steps(봉인) 기본값
_N_ROBOTS_DEFAULT = 16


class BudgetError(ValueError):
    """예산을 실행할 수 없을 때(BC가 총 예산을 다 쓰는 경우 등)."""


def _as_dict(spec: Any) -> Mapping[str, Any]:
    if hasattr(spec, "budget_inputs") and callable(spec.budget_inputs):
        return spec.budget_inputs()
    if hasattr(spec, "to_dict") and not isinstance(spec, Mapping):
        return spec.to_dict()
    if not isinstance(spec, Mapping):
        raise TypeError(f"spec must be a mapping, ExperimentSpec or LearnConfig, got {type(spec).__name__}")
    return spec


def bc_stage_args(method: Optional[Mapping[str, Any]]) -> Dict[str, int]:
    """BC 단계의 반복 수와 반복당 결정 수(``module_args`` 위에 ``module_options``, 없으면 기본값)."""
    out = dict(BC_BUDGET_DEFAULTS)
    for key in ("module_args", "module_options"):
        given = (((method or {}).get(key) or {}).get("bc_runner") or {})
        for k in BC_BUDGET_DEFAULTS:
            if k in given:
                out[k] = int(given[k])
    for k, v in out.items():
        if v < 1:
            raise BudgetError(f"method.module_options.bc_runner.{k}는 1 이상이어야 한다(받은 값 {v}).")
    return out


def bc_env_decisions(method: Optional[Mapping[str, Any]]) -> int:
    """BC 단계(교사 롤아웃 + DAgger 반복)가 실제로 쓰는 환경 결정 수. ``DAggerCollector.collect``는 정확히
    ``decisions_per_iteration``번 환경 step을 한다."""
    a = bc_stage_args(method)
    return int(a["dagger_iterations"]) * int(a["decisions_per_iteration"])


def effective_decisions(spec: Any, *, stages: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """실제 예산 계획(위 모듈 설명의 규칙). ``stages``를 주면 spec의 ``train.stages`` 대신 쓴다.

    ``defined``가 거짓이면(``train.total_decisions``가 None이고 ``learn.total_updates``도 없음) PPO 업데이트 수와 총 결정
    수는 None이다(BC 단계만 있는 arm은 그래도 BC 결정 수가 정해진다)."""
    d = _as_dict(spec)
    team = d.get("team") or {}
    train = d.get("train") or {}
    learn = d.get("learn") or {}
    method = d.get("method") or {}
    ppo = train.get("ppo") or {}
    stages = list(stages if stages is not None else (train.get("stages") or ["ppo"]))
    accounting = train.get("budget_accounting") or DEFAULT_BUDGET_ACCOUNTING
    if accounting not in BUDGET_ACCOUNTING:
        raise BudgetError(f"train.budget_accounting {accounting!r}은 없다. 가능한 값: {', '.join(BUDGET_ACCOUNTING)}.")
    unit = learn.get("budget_unit") or "env_decisions"
    if unit not in BUDGET_UNITS:
        raise BudgetError(f"learn.budget_unit {unit!r}은 없다. 가능한 값: {', '.join(BUDGET_UNITS)}.")
    rollout = int(ppo.get("rollout_steps", _PPO_ROLLOUT_DEFAULT))
    n_robots = int(team.get("n_robots", _N_ROBOTS_DEFAULT))
    if rollout < 1 or n_robots < 1:
        raise BudgetError("train.ppo.rollout_steps와 team.n_robots는 1 이상이어야 한다.")
    scale = n_robots if unit == "robot_decisions" else 1
    per_update = rollout * scale
    has_ppo = "ppo" in stages
    prior = learn.get("prior_stage_decisions")
    if "bc_pretrain" in stages:
        bc_env, bc_source = bc_env_decisions(method), "runner_args"
    elif prior is not None:
        bc_env, bc_source = int(prior), "learn.prior_stage_decisions"
        if bc_env < 0:
            raise BudgetError("learn.prior_stage_decisions는 0 이상이어야 한다.")
    else:
        bc_env, bc_source = 0, None
    kind = ("bc_plus_ppo" if bc_env > 0 else "ppo") if has_ppo else "bc_only"
    if not has_ppo and "bc_pretrain" not in stages:
        raise BudgetError(f"train.stages={stages}: 'ppo' 또는 'bc_pretrain'이 있어야 한다.")
    total = train.get("total_decisions")
    factor = float(train.get("budget_factor", 1.0) or 1.0)
    override = learn.get("total_updates")
    requested = None if total is None else float(total) * factor
    bc_in_unit = bc_env * scale
    counts_bc = accounting == "total_including_bc"
    warnings: List[str] = []
    ppo_budget: Optional[float] = None
    updates: Optional[int]
    if not has_ppo:
        updates = 0
    elif override is not None:
        updates = int(override)
        if updates < 1:
            raise BudgetError("learn.total_updates는 1 이상이어야 한다.")
    elif requested is None:
        updates = None
    else:
        ppo_budget = requested - (bc_in_unit if counts_bc else 0)
        if ppo_budget <= 0:
            raise BudgetError(
                f"BC 단계가 {bc_env}개 환경 결정({unit} 기준 {bc_in_unit})을 써서 PPO 몫이 남지 않는다"
                f"(요청 총 예산 {requested:g}, budget_accounting={accounting}). train.total_decisions를 BC 비용보다 크게 하거나 "
                "method.module_options.bc_runner의 dagger_iterations·decisions_per_iteration을 줄인다.")
        updates = max(1, int(math.ceil(ppo_budget / per_update)))
    defined = updates is not None
    ppo_env = None if updates is None else updates * rollout
    total_env = None if ppo_env is None else bc_env + ppo_env
    total_unit = None if total_env is None else total_env * scale
    ppo_unit = None if ppo_env is None else ppo_env * scale
    counted = None
    if defined:
        counted = total_unit if counts_bc else ppo_unit
    if accounting == "ppo_only" and bc_env > 0:
        warnings.append(f"budget_accounting=ppo_only: BC 단계의 {bc_env}개 환경 결정이 예산에서 빠진다"
                        "(F2는 PPO 결정 수만 비교한다). 결과표에 표시한다.")
    excess = None
    if counted is not None and requested is not None and override is None and has_ppo:
        excess = counted - requested
    return {"defined": defined, "budget_kind": kind, "budget_accounting": accounting, "budget_unit": unit,
            "stages": stages, "total_decisions_requested": total, "budget_factor": factor,
            "requested_in_unit": requested, "rollout_steps": rollout, "n_robots": n_robots,
            "decisions_per_update": per_update, "bc_env_decisions": bc_env, "bc_source": bc_source,
            "bc_counted_in_budget": bool(counts_bc and bc_env > 0), "ppo_budget_in_unit": ppo_budget,
            "ppo_updates": updates, "ppo_env_decisions": ppo_env, "total_env_decisions": total_env,
            "total_robot_decisions": None if total_env is None else total_env * n_robots,
            "total_in_unit": total_unit, "counted_in_unit": counted, "rounding_excess_in_unit": excess,
            "total_updates_overridden": override is not None, "warnings": warnings}


def suggest_total(plans: Sequence[Mapping[str, Any]], *, max_steps: int = 2_000_000) -> Optional[int]:
    """모든 arm이 올림 없이 같은 총 결정 수를 쓰게 되는 가장 작은 ``train.total_decisions``(요청 최댓값 이상).

    조건: 각 arm에서 (요청 - BC 몫)이 업데이트당 결정 수의 배수. ``budget_factor``가 1인 arm만 다룬다. 찾지 못하면 None."""
    usable = [p for p in plans if p.get("requested_in_unit") is not None and float(p.get("budget_factor", 1.0)) == 1.0]
    if not usable:
        return None
    start = int(math.ceil(max(float(p["requested_in_unit"]) for p in usable)))
    mods = []
    for p in usable:
        bc = int(p["bc_env_decisions"]) * (int(p["n_robots"]) if p["budget_unit"] == "robot_decisions" else 1)
        bc = bc if p["budget_accounting"] == "total_including_bc" else 0
        mods.append((int(p["decisions_per_update"]), bc))
    step = 1
    for per, _bc in mods:
        step = step * per // math.gcd(step, per)
    for r in range(start, start + min(step, max_steps) + 1):
        if all((r - bc) > 0 and (r - bc) % per == 0 for per, bc in mods):
            return r
    return None


__all__ = ["effective_decisions", "bc_env_decisions", "bc_stage_args", "suggest_total", "BudgetError",
           "BUDGET_ACCOUNTING", "DEFAULT_BUDGET_ACCOUNTING", "BUDGET_KINDS", "BUDGET_UNITS", "BC_BUDGET_DEFAULTS"]
