"""이름 붙은 설정 프리셋(계약 1절 권장안, 3절 arm 행렬).

학습 예산(``train.total_decisions``)은 처리량을 재기 전에는 **None**이다(임의 값을 만들지 않는다).
``smoke``만 시험 전용 작은 값을 갖는다. ``pilot``, ``full``은 처리량 측정 뒤 이 파일에 기록한다.

값의 출처:
- ``link.train_randomize_spread=0.2``: ``sim2d_gen3.link_profiles.randomize``의 기본 ``spread``.
- ``link.train_map_drop_prob=0.2``: Kim 2019 카드의 "최적 드롭 확률 대체로 0.2~0.3"(원문 6쪽 서술, 다른 과제)의 하한.
  이 과제에 맞춘 값이 아니며 가설이다.
"""
from __future__ import annotations

from typing import Callable, Dict, List, Mapping, Tuple

from .spec import ExperimentSpec

_PRESETS: Dict[str, Tuple[str, Callable[[], ExperimentSpec]]] = {}


def register_preset(name: str, description: str, factory: Callable[[], ExperimentSpec], *, replace: bool = False) -> None:
    if name in _PRESETS and not replace:
        raise ValueError(f"프리셋 {name!r}은 이미 있다(replace=True로 덮어쓴다).")
    _PRESETS[name] = (description, factory)


def get_preset(name: str) -> ExperimentSpec:
    if name not in _PRESETS:
        import difflib
        near = difflib.get_close_matches(name, list(_PRESETS), n=3, cutoff=0.4)
        raise KeyError(f"프리셋 {name!r}이 없다." + (f" 가까운 후보: {', '.join(near)}." if near else ""))
    spec = _PRESETS[name][1]()
    return spec.with_(preset_name=name)


def list_presets() -> List[Dict[str, str]]:
    return [{"name": n, "description": d} for n, (d, _f) in _PRESETS.items()]


def preset_names() -> List[str]:
    return list(_PRESETS)


# ---------------------------------------------------------------------------------------------------- 조립 도우미
def _base() -> ExperimentSpec:
    return ExperimentSpec()


def _method(**fields) -> Mapping[str, object]:
    return {f"method.{k}": v for k, v in fields.items()}


def _learned(name: str, plan_id, info_class: str, **fields) -> ExperimentSpec:
    return _base().with_(_method(name=name, plan_id=plan_id, info_class=info_class, **fields))


def _heuristic(name: str, plan_id: str, policy: str, coordination=None) -> ExperimentSpec:
    return _base().with_(_method(name=name, plan_id=plan_id, kind="heuristic", policy=policy, critic=None,
                                 decoder="cell_codec", coordination=coordination, info_class="self"))


_M2_TEACHER = "r1_local_window"
_M7A_LINK = {"link.train_randomize_spread": 0.2, "link.train_map_drop_prob": 0.2}


def _m7a() -> ExperimentSpec:
    return _learned("M7a", "S1-9", "self", training_distribution=["link_randomizer", "message_dropout"]).with_(_M7A_LINK)


def _b0_degradation_matched() -> ExperimentSpec:
    # F8의 열화 일치 기준선: B0에 같은 열화 노출(link_randomizer, 같은 spread)을 준다. 드롭(M7a 고유 요소)은 주지 않는다.
    return _learned("B0-degmatched", "S1-11", "self", training_distribution=["link_randomizer"]).with_(**{
        "link.train_randomize_spread": 0.2, "link.degradation_matched_training": True})


def _m7b() -> ExperimentSpec:
    return _learned("M7b", "S1-10", "self", observation=["link_state_features"],
                    training_distribution=["link_randomizer"]).with_(**{"link.train_randomize_spread": 0.2})


def _smoke() -> ExperimentSpec:
    return _base().with_(**{
        "team.n_robots": 4, "course.max_maps": 2, "course.train_max_maps": 2, "train.total_decisions": 256,
        "train.budget_note": "시험 전용 작은 예산(스모크). 결과 해석 금지", "train.seeds": [7],
        "eval.horizon": 50, "link.eval_conditions": ["nominal"], "method.name": "B0-smoke", "method.plan_id": None,
        "description": "시험 전용: 작은 예산, 지도 2장, 팀 4대",
    })


def _scale(name: str, note: str) -> Callable[[], ExperimentSpec]:
    def f() -> ExperimentSpec:
        return _base().with_(**{"train.total_decisions": None, "train.budget_note": note,
                                "method.name": f"B0-{name}", "description": note})
    return f


register_preset("b0_nominal", "S1-0 B0: 현재 학습 정책(원시 칸, CNN, IPPO), 명목 링크 학습",
                lambda: _learned("B0", "S1-0", "self"))
register_preset("m1_nodes", "M1 단독(self 등급): frontier 노드 + 노드 어텐션 정책 + 노드 코덱",
                lambda: _learned("M1", None, "self", observation=["frontier_nodes"], policy="node_attention",
                                 decoder="node_codec"))
register_preset("m1_m2a_nodes_guided", "S1-5 M1(+M2a): 노드 정책에 휴리스틱 안내 채널 추가",
                lambda: _learned("M1+M2a", "S1-5", "heuristic_guided",
                                 observation=["frontier_nodes", "heuristic_guidance_channels"], policy="node_attention",
                                 decoder="node_codec", teacher=_M2_TEACHER))
register_preset("m2a_guidance_channels", "S1-2 M2a: R1이 고른 목표·경로를 이진 채널 2개로 입력",
                lambda: _learned("M2a", "S1-2", "heuristic_guided", observation=["heuristic_guidance_channels"],
                                 teacher=_M2_TEACHER))
register_preset("m2b_residual_logits", "S1-3 M2b: R1 원핫 사전 + 0 초기화 잔차 로짓",
                lambda: _learned("M2b", "S1-3", "heuristic_guided", policy="residual_logits", teacher=_M2_TEACHER))
register_preset("m2c_bc_warmstart", "M2c: R1 행동 복제 초기화 + 감쇠 보조 손실 + PPO 미세조정(E2)",
                lambda: _learned("M2c", None, "heuristic_guided", losses=["bc_aux"], teacher=_M2_TEACHER).with_(
                    **{"train.stages": ["bc_pretrain", "ppo"]}))
register_preset("m2c_bc_only", "S1-1 M2c의 E1: 행동 복제만(PPO 없음)",
                lambda: _learned("M2c-E1", "S1-1", "heuristic_guided", losses=["bc_aux"], teacher=_M2_TEACHER).with_(
                    **{"train.stages": ["bc_pretrain"]}))
register_preset("m3_privileged_critic", "S1-4 M3: 학습 때만 critic에 정답 지도(특권 critic)",
                lambda: _learned("M3", "S1-4", "train_privileged", critic="privileged_critic"))
register_preset("m7a_degradation_training", "S1-9 M7a: 열화 무작위 학습(링크 무작위화 + 지도 메시지 드롭)", _m7a)
register_preset("m7b_link_state_obs", "S1-10 M7b: 링크 상태·정보 나이 보조 관측(링크 무작위화와 함께)", _m7b)
register_preset("combo_m1_m2a_m3", "S1-6 결합: M1 + M2a + M3",
                lambda: _learned("M1+M2a+M3", "S1-6", "heuristic_guided+train_privileged",
                                 observation=["frontier_nodes", "heuristic_guidance_channels"], policy="node_attention",
                                 decoder="node_codec", critic="privileged_critic", teacher=_M2_TEACHER))
register_preset("b0_degradation_matched", "S1-11 열화 일치 기준선: B0에 M7a와 같은 링크 무작위화(F8)",
                _b0_degradation_matched)
register_preset("b0_budget_x5", "S1-7 학습량 5배(F2 의도적 예외, budget_factor_tag 표시)",
                lambda: _learned("B0-budget-x5", "S1-7", "self").with_(**{
                    "train.budget_factor": 5.0, "train.budget_factor_tag": "S1-7_budget_x5"}))
register_preset("m5m_voronoi_mask", "M5m: B0에 영역 분할 마스크",
                lambda: _learned("M5m", None, "self", mask_modifiers=["voronoi_mask"]))
# 비학습 기준선
register_preset("r0_nearest", "R0: 최근접 frontier(전체 믿음 지도)", lambda: _heuristic("R0", "R0", "r0_nearest"))
register_preset("r0b_cost_utility", "R0b: 비용-효용(원문 충실). 소규모 팀에서는 R0와 같은 목표를 내는 것이 원문 동작",
                lambda: _heuristic("R0b", "R0b", "r0b_cost_utility"))
register_preset("r0b_cost_utility_norm", "R0b_norm: 비용-효용 선언 변형(비용을 센서 범위 단위로 정규화, F1)",
                lambda: _heuristic("R0b-norm", "R0b_norm", "r0b_cost_utility_norm"))
register_preset("r1_local_window", "R1: 로컬 창 frontier 점수(현 비교 기준)",
                lambda: _heuristic("R1", "R1", "r1_local_window"))
register_preset("r2_distance_advantage", "R2: distance-advantage 점수",
                lambda: _heuristic("R2", "R2", "r2_distance_advantage"))
register_preset("r3_voronoi", "R3: 성분 안 분할 + 할당", lambda: _heuristic("R3", "R3", "r3_voronoi"))
register_preset("r1_rules_ab", "R1+AB: R1에 규칙 A·B", lambda: _heuristic("R1+AB", "R1+AB", "r1_local_window", "rules_ab"))
# 규모
register_preset("smoke", "시험 전용: 작은 예산(256 결정), 지도 2장, 팀 4대, 지평 50", _smoke)
register_preset("pilot", "파일럿 규모: 예산은 처리량 측정 뒤 기록(None)", _scale("pilot", "pilot: 처리량 측정 뒤 기록"))
register_preset("full", "본 규모: 예산은 처리량 측정 뒤 기록(None)", _scale("full", "full: 처리량 측정 뒤 기록"))

#: 계약 3절 1단계 기본 arm 행렬(S1-0~S1-11 중 프리셋으로 표현되는 것). S1-8(학습 지도 수)은 요인으로 만든다.
STAGE1_DEFAULT_ARMS = (
    "b0_nominal", "m2c_bc_only", "m2a_guidance_channels", "m2b_residual_logits", "m3_privileged_critic",
    "m1_m2a_nodes_guided", "combo_m1_m2a_m3", "b0_budget_x5", "m7a_degradation_training", "m7b_link_state_obs",
    "b0_degradation_matched",
)
STAGE1_BASELINES = ("r0_nearest", "r0b_cost_utility", "r1_local_window", "r2_distance_advantage", "r3_voronoi",
                    "r1_rules_ab")
