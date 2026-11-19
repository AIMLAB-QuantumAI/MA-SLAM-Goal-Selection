"""gen3 학습기 모듈 프로토콜(계약: ``docs/research/stage1_experiment_framework_plan_20261118.md`` 6.1절).

모듈 작성자 안내서는 ``docs/research/proposal/20261118_learn_module_contract.md``다. 이 파일의 이름과 서명은 작업 T가
소유하며 L1~L3 작업자는 이 이름에 맞춘다.

계획서 6.1절 서명에서 바꾸거나 더한 것(이유는 계약서 2절):

* ``StepContext``에 ``agent_active``, ``step``, ``episode_index``, ``conditions``, ``training``, ``env_mask``, ``meter`` 추가.
* ``ObservationModule.channel_mode``("concat" | "extras")와 배열 키 규약(``<이름>.channels``, ``<이름>.aux``),
  ``reset``/``state_dict``/``load_state_dict`` 선택 훅 추가.
* ``PolicyModule.actor_logits(batch)`` 추가: 평가 경로는 critic을 부르지 않는다(특권 입력이 없어도 돈다).
* ``CriticModule``(critic 슬롯) 추가: critic 전용 입력(예: M3의 정답 지도)을 만든다.
* ``ActionCodec.encode`` 선택 메서드 추가(교사 행동을 정책 행동 공간으로 옮길 때, M2c).
* ``TrainingDistribution.sample``에 ``base`` 인자 추가: 여러 분포 모듈을 사슬로 잇는다(앞 모듈의 결과를 받는다).
* ``LossModule``에 ``name``, ``info_class``, 선택 훅 ``on_rollout(buffer, update)`` 추가.
* (I1) ``StepContext.action_cells``와 ``ActionCodec.action_cells(ctx)``: 정책 행동 번호 -> 창 칸 사상(노드 코덱 + 마스크
  수정기 결합용). 모든 모듈의 선택 메서드 ``stats() -> dict[str, float]``(학습기가 업데이트마다 읽어 ``metrics.jsonl``에
  ``module.<이름>.<키>``로 남긴다)와 선택 훅 ``on_episode_end(info, conditions)``(에피소드가 끝난 상태의 ``info``).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

INFO_CLASSES = ("self", "heuristic_guided", "train_privileged")
CHANNEL_MODES = ("concat", "extras")


def combine_info_classes(classes: Sequence[str]) -> str:
    """모듈 정보 등급들을 합친다(``experiment.registry.derive_info_class``와 같은 규칙)."""
    for c in classes:
        if c not in INFO_CLASSES:
            raise ValueError(f"unknown info_class {c!r}; allowed {INFO_CLASSES}")
    hg, tp = "heuristic_guided" in classes, "train_privileged" in classes
    if hg and tp:
        return "heuristic_guided+train_privileged"
    if hg:
        return "heuristic_guided"
    if tp:
        return "train_privileged"
    return "self"


# ---------------------------------------------------------------------------------------------------- episode
@dataclass(frozen=True)
class EpisodeConditions:
    """에피소드 하나의 조건. 학습기는 ``Gen3Env.reset(seed, options={"gen2": ...})``로 적용한다.

    ``link_profile``: 이름, ``LinkProfile``, 또는 ``f(rng) -> LinkProfile``. ``protocol``: 이름 또는 ``ProtocolConfig``.
    ``map_drop_prob``: 수신 측 지도 메시지 드롭 확률(기본 0). ``extra``: 모듈끼리 주고받는 자유 기록(로그에 남는다).
    """

    map_id: str
    link_profile: Any = "wifi5_office"
    protocol: Any = "e2e_message_arq"
    map_drop_prob: float = 0.0
    extra: Mapping[str, Any] = field(default_factory=dict)

    def with_(self, **changes: Any) -> "EpisodeConditions":
        return replace(self, **changes)

    def env_options(self) -> Dict[str, Any]:
        return {"gen2": {"link_profile": self.link_profile, "protocol": self.protocol,
                         "map_drop_prob": float(self.map_drop_prob)}}

    def describe(self) -> Dict[str, Any]:
        prof = self.link_profile
        prof_name = prof if isinstance(prof, str) else getattr(prof, "name", type(prof).__name__)
        proto = self.protocol if isinstance(self.protocol, str) else getattr(self.protocol, "name", str(self.protocol))
        return {"map_id": self.map_id, "link_profile": prof_name, "protocol": proto,
                "map_drop_prob": float(self.map_drop_prob), "extra": dict(self.extra)}


@dataclass
class StepContext:
    """매 결정 시점에 학습기가 만든 것. 모듈은 이것만 읽는다(환경 내부를 바꾸지 않는다).

    ``env_mask``는 환경이 준 칸 마스크(bool [A, H*W]), ``mask``는 코덱 마스크에 앞선 수정기들을 적용한 현재 마스크다
    (수정기 안에서는 수정 전 값). ``rng``는 모듈 전용 난수(정책·환경·링크 난수와 분리)다.
    """

    env: Any
    obs: np.ndarray
    mask: np.ndarray
    aux: Optional[np.ndarray]
    info: Dict[str, Any]
    rng: np.random.Generator
    agent_active: Optional[np.ndarray] = None
    step: int = 0
    episode_index: int = 0
    conditions: Optional[EpisodeConditions] = None
    training: bool = True
    env_mask: Optional[np.ndarray] = None
    meter: Any = None          # capacity.CapacityMeter 또는 None: 비학습 계획기 비용 기록(F6)
    # (I1) int64 [A, n_actions]: 정책 행동 k가 가리키는 로컬 창 평면 칸(y * action_width + x), 없는 행동은 -1.
    # 코어(rollout.prepare_step)가 코덱 마스크 직후 ``codec.action_cells(ctx)``로 채운다. 코덱이 사상을 모르면 None.
    action_cells: Optional[np.ndarray] = None


# ---------------------------------------------------------------------------------------------------- module bases
class _ModuleBase:
    """모든 모듈의 선택 훅(기본 동작은 아무것도 하지 않음).

    * ``stats() -> dict[str, float]``(선택, 기본 없음): 학습기가 **업데이트마다 한 번**(PPO 갱신 뒤) 읽어 ``metrics.jsonl``
      행에 ``module.<이름>.<키>``로 남긴다. 코어는 값을 지우지 않는다. 읽은 뒤 계수기를 0으로 되돌릴지(창 규약) 누적할지는
      모듈이 정하고 모듈 설명에 적는다. 창 규약 모듈은 체크포인트 직전에 이미 읽혀 0이므로 계수기를 상태에 넣지 않아도 된다.
    * ``on_episode_end(info, conditions)``(선택): 학습 롤아웃에서 에피소드가 끝난 직후, 끝난 상태의 ``info``와 그 에피소드
      조건으로 한 번 불린다(예: M7a가 ``info["gen2"]["map_drops"]``를 센다). 환경을 바꾸지 않는다.
    """

    name: str = "unnamed"
    info_class: str = "self"

    def reset(self, ctx: StepContext) -> None:
        """에피소드 시작(첫 결정 직전)에 한 번. 기본은 아무것도 하지 않는다."""

    def state_dict(self) -> Dict[str, Any]:
        """체크포인트·재개에 저장할 상태(학습 가능한 텐서가 아닌 것). 기본은 빈 사전."""
        return {}

    def load_state_dict(self, state: Mapping[str, Any]) -> None:
        if state:
            raise ValueError(f"{type(self).__name__} has no state to load but got keys {sorted(state)}")


class ObservationModule(_ModuleBase):
    """입력 확장. ``build(ctx)``는 결정마다 **한 번** 불린다(같은 상태에서 다시 부르지 않는다, 계약서 6절 E17).

    반환 사전의 키는 ``<name>.``으로 시작한다. 예약 키:

    * ``<name>.channels``: float [A, extra_channels, H, W]. ``channel_mode="concat"``이면 정책 입력 ``obs``에 이어 붙는다.
    * ``<name>.aux``: float [A, extra_aux_dim]. 환경 ``aux`` 뒤에 이어 붙는다.

    그 밖의 키와 ``channel_mode="extras"``의 채널은 ``batch["extras"][키]``로 정책에 간다.
    """

    extra_channels: int = 0
    extra_aux_dim: int = 0
    channel_mode: str = "concat"

    def build(self, ctx: StepContext) -> Dict[str, np.ndarray]:  # pragma: no cover - interface
        raise NotImplementedError


class CriticModule(_ModuleBase):
    """critic 전용 입력(예: M3 정답 지도). ``build``의 배열은 롤아웃·PPO 재계산·bootstrap의 critic에만 간다.

    ``<name>.critic_channels``: float [A, critic_extra_channels, H, W]. 평가(``evaluate``)에서는 부르지 않는다.
    ``info_class``가 ``train_privileged``이면 코어가 ``training=False`` 문맥에서 이 모듈을 부르지 않는다.
    """

    critic_extra_channels: int = 0

    def build(self, ctx: StepContext) -> Dict[str, np.ndarray]:  # pragma: no cover - interface
        raise NotImplementedError


class ActionCodec(_ModuleBase):
    """정책 행동 번호 <-> 환경 목표 칸(평면 칸 번호, ``y * action_width + x``)."""

    def n_actions(self, ctx: StepContext) -> int:  # pragma: no cover - interface
        raise NotImplementedError

    def mask(self, ctx: StepContext) -> np.ndarray:  # pragma: no cover - interface
        """bool [A, n_actions]. 정책이 고를 수 있는 행동."""
        raise NotImplementedError

    def decode(self, actions: np.ndarray, ctx: StepContext) -> np.ndarray:  # pragma: no cover - interface
        """int64 [A] 정책 행동 -> int64 [A] 환경 평면 칸 번호."""
        raise NotImplementedError

    def encode(self, cells: np.ndarray, ctx: StepContext) -> np.ndarray:
        """선택: 환경 칸 -> 정책 행동(교사 행동 복제용). 코덱이 지원하지 않으면 NotImplementedError."""
        raise NotImplementedError(f"{type(self).__name__} does not encode environment cells")

    def action_cells(self, ctx: StepContext) -> Optional[np.ndarray]:
        """선택(I1): int64 [A, n_actions], 정책 행동 k가 가리키는 창 평면 칸(없는 행동 -1). 기본은 None(사상 모름).
        마스크 수정기는 ``ctx.action_cells``로 정책 행동을 칸으로 옮겨 판정한다(예: M1 노드 + M5m 분할)."""
        return None


class LossModule(_ModuleBase):
    """PPO 손실에 더해지는 보조 손실. 일정(감쇠 등)은 모듈이 ``step``(업데이트 번호)으로 갖는다."""

    def __call__(self, model, batch: Dict[str, Any], step: int):  # pragma: no cover - interface
        """-> (loss: Tensor 스칼라, stats: dict[str, float])"""
        raise NotImplementedError

    def on_rollout(self, buffer, update: int) -> None:
        """선택: 롤아웃이 끝나고 PPO 전에 한 번(예: DAgger식 데이터 누적)."""


class MaskModifier(_ModuleBase):
    """행동 마스크 수정. 코어가 로봇별로 최소 한 칸 유효한지 검사하고 위반 로봇은 원래 마스크로 되돌린다."""

    def __call__(self, mask: np.ndarray, ctx: StepContext) -> np.ndarray:  # pragma: no cover - interface
        raise NotImplementedError


class TrainingDistribution(_ModuleBase):
    """에피소드 조건 표본기. ``base``는 사슬의 앞 단계 결과(맨 앞은 코어의 기본 표본기)다."""

    def sample(self, rng: np.random.Generator, episode_index: int,
               base: Optional[EpisodeConditions] = None) -> EpisodeConditions:  # pragma: no cover - interface
        raise NotImplementedError


# ---------------------------------------------------------------------------------------------------- bundle
@dataclass
class MethodBundle:
    """조립된 방법. ``assembly.assemble``이 만든다."""

    method: Dict[str, Any]
    policy_name: str
    policy_factory: Any                      # callable(**kwargs) -> PolicyModule
    policy_kwargs: Dict[str, Any] = field(default_factory=dict)
    observation: List[ObservationModule] = field(default_factory=list)
    critic: Optional[CriticModule] = None
    codec: Optional[ActionCodec] = None
    losses: List[LossModule] = field(default_factory=list)
    mask_modifiers: List[MaskModifier] = field(default_factory=list)
    training_distribution: List[TrainingDistribution] = field(default_factory=list)
    info_classes: Dict[str, str] = field(default_factory=dict)   # 모듈 이름 -> 등급
    teacher: Optional[str] = None
    names: Dict[str, Any] = field(default_factory=dict)          # 슬롯 -> 이름(들)

    @property
    def info_class(self) -> str:
        classes = list(self.info_classes.values())
        if self.teacher is not None:
            classes.append("heuristic_guided")
        return combine_info_classes(classes)

    @property
    def extra_channels(self) -> int:
        return sum(int(m.extra_channels) for m in self.observation if m.channel_mode == "concat")

    @property
    def extra_aux_dim(self) -> int:
        return sum(int(m.extra_aux_dim) for m in self.observation)

    @property
    def critic_extra_channels(self) -> int:
        return int(self.critic.critic_extra_channels) if self.critic is not None else 0

    @property
    def is_b0(self) -> bool:
        """아무 모듈도 켜지 않은 조립(B0)."""
        return (not self.observation and self.critic is None and not self.losses and not self.mask_modifiers
                and not self.training_distribution and self.teacher is None and self.policy_name == "b0_masked_cnn"
                and type(self.codec).__name__ == "CellCodec")

    def all_modules(self) -> List[Tuple[str, Any]]:
        out: List[Tuple[str, Any]] = [("observation", m) for m in self.observation]
        if self.critic is not None:
            out.append(("critic", self.critic))
        if self.codec is not None:
            out.append(("decoder", self.codec))
        out += [("losses", m) for m in self.losses]
        out += [("mask_modifiers", m) for m in self.mask_modifiers]
        out += [("training_distribution", m) for m in self.training_distribution]
        return out

    def module_states(self) -> Dict[str, Any]:
        return {f"{slot}:{m.name}": m.state_dict() for slot, m in self.all_modules()}

    def load_module_states(self, states: Mapping[str, Any]) -> None:
        own = {f"{slot}:{m.name}": m for slot, m in self.all_modules()}
        missing = sorted(set(own) - set(states))
        extra = sorted(set(states) - set(own))
        if missing or extra:
            raise ValueError(f"module states do not match the bundle: missing {missing}, unexpected {extra}")
        for key, m in own.items():
            m.load_state_dict(states[key])

    def summary(self) -> Dict[str, Any]:
        return {"policy": self.policy_name, "names": dict(self.names), "info_class": self.info_class,
                "info_classes": dict(self.info_classes), "teacher": self.teacher,
                "extra_channels": self.extra_channels, "extra_aux_dim": self.extra_aux_dim,
                "critic_extra_channels": self.critic_extra_channels, "is_b0": self.is_b0}


__all__ = ["INFO_CLASSES", "CHANNEL_MODES", "combine_info_classes", "EpisodeConditions", "StepContext",
           "ObservationModule", "CriticModule", "ActionCodec", "LossModule", "MaskModifier", "TrainingDistribution",
           "MethodBundle"]
