"""M2a·M2b·M2c: 비학습 계획기 R1의 출력을 쓰는 휴리스틱 안내 모듈(계획서 3절, 정보 등급 ``heuristic_guided``).

* ``HeuristicGuidanceChannels``(M2a, 관측 슬롯, 레지스트리 ``heuristic_guidance_channels``): R1이 고른 목표 칸 원핫과
  그 경로 위 칸을 **이진 채널 2개**로 정책 입력에 붙인다(HEADER의 전역 기준 경로 특징을 칸 격자로 옮긴 것). 보상은
  바꾸지 않는다. 코어가 ``SpatialPolicyV2(extra_channels=2)``를 만들고 추가 채널 줄기는 0 초기화라 시작 시점의 정책
  함수가 같은 시드의 B0와 같다.
* ``ResidualLogitPolicy``(M2b, 정책 슬롯, 레지스트리 ``residual_logits``): 로짓 = ``prior_scale`` x (R1 선택 칸 원핫)
  + 학습 잔차. 잔차는 B0와 같은 CNN의 actor 출력이고 마지막 층을 0으로 초기화한다(Silver 2018의 0 초기화. 원문은
  연속 행동이며 이산 변형은 원문에 없다). 사전은 정책이 배치의 ``obs[:, :5]``와 ``mask``에서 R1을 직접 계산한다(R1은
  관측과 마스크만 쓰므로 롤아웃·PPO 재계산·평가에서 같은 값이 나온다). 관측 모듈이 필요 없다(프리셋에 관측 모듈이
  없으므로). ``prior_key``를 주면 대신 ``batch["extras"][prior_key]``를 쓴다.
* ``BCAuxLoss``(M2c, 손실 슬롯, 레지스트리 ``bc_aux``): R1 행동에 대한 마스크 위 교차 엔트로피를 감쇠 가중치로 PPO에
  더한다(Rajeswaran 2018 DAPG의 감쇠 보조 항을 이산 교차 엔트로피로 바꾼 것). 롤아웃마다 ``on_rollout``이 정책이 방문한
  상태에 교사 라벨을 붙인다(Ross 2011 DAgger의 라벨링 원리). 복제 전용 단계(E1)와 DAgger 누적은 ``bc_runner``가 한다.
* ``DAggerDataset``, ``DAggerCollector``, ``behavior_cloning_epoch``, ``beta_schedule``: ``bc_runner``가 쓰는 부품.

생성자 인자와 spec: 모든 임계값·크기·일정은 생성자 인자(기본값 있음)다. 관측·손실 모듈은 팩토리 ``context``의
``method.module_args.<등록 이름>`` 사전으로도 받는다(예: ``{"bc_aux": {"weight0": 0.2}}``). 정책 슬롯은 코어
``build_policy``가 ``context``를 넘기지 않아 spec에서 바꿀 수 없다(레지스트리 ``factory_kwargs``만, 확장 지점 요청).

평가 시점 교사 의존(``needs_teacher_at_inference``): M2a, M2b는 실행 때도 R1 출력을 입력으로 받으므로 참, M2c는 학습 때만
교사를 쓰므로 거짓. ``teacher_requirements(bundle, policy)``가 결과표용 요약을 만든다.
"""
from __future__ import annotations

import math
import time
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from ..policies import SpatialPolicyV2, _check_aux, _encode, _masked
from ..protocols import LossModule, ObservationModule, StepContext
from .r1_teacher import DEFAULT_DISTANCE_WEIGHT, REASON_EMPTY, TEACHER_NAME, R1Teacher

INFO_CLASS = "heuristic_guided"

#: 기본값과 근거 구분("card:<카드>"는 카드에서 온 값, "arbitrary"는 임의 선택·민감도 대상, "source"는 원본 R1 값).
DEFAULTS: Dict[str, Dict[str, Tuple[Any, str]]] = {
    "heuristic_guidance_channels": {
        "distance_weight": (DEFAULT_DISTANCE_WEIGHT, "source: scripts/posttraining_frontier.py 기본값(조정하지 않은 대리값)"),
        "path_include_start": (True, "arbitrary"),
    },
    "residual_logits": {
        "prior_scale": (8.0, "arbitrary"),
        "zero_init_residual": (True, "card:Silver 2018(마지막 층 0 초기화)"),
        "distance_weight": (DEFAULT_DISTANCE_WEIGHT, "source: scripts/posttraining_frontier.py 기본값"),
    },
    "bc_aux": {
        "weight0": (0.5, "arbitrary"),
        "decay": ("linear", "arbitrary(감쇠 자체는 card:Rajeswaran 2018)"),
        "decay_fraction": (0.5, "arbitrary"),
        "distance_weight": (DEFAULT_DISTANCE_WEIGHT, "source: scripts/posttraining_frontier.py 기본값"),
    },
}
DECAY_KINDS = ("linear", "exponential", "constant")
EXP_FLOOR = 0.01     # exponential: decay_fraction 지점의 가중치 비율(그 뒤 0). 임의 선택


# ---------------------------------------------------------------------------------------------------- helpers
def module_args(context: Optional[Mapping[str, Any]], name: str) -> Dict[str, Any]:
    """``context["method"]["module_options"][name]``(정식 이름, I1) 위에 옛 이름 ``module_args``를 깐 사전(없으면 빈 사전).
    두 이름에 같은 키가 있으면 ``module_options`` 값을 쓴다(학습기 ``spec_adapter``가 이미 합쳐서 넘긴다)."""
    if not context:
        return {}
    method = context.get("method") or {}
    out: Dict[str, Any] = {}
    for key in ("module_args", "module_options"):
        args = (method.get(key) or {}).get(name) or {}
        if not isinstance(args, Mapping):
            raise ValueError(f"method.{key}.{name} must be a dict, got {type(args).__name__}")
        out.update(args)
    return out


def resolve_args(table: str, explicit: Mapping[str, Any], spec_args: Mapping[str, Any]) -> Dict[str, Any]:
    """기본값 <- spec(``module_args``) <- 생성자 인자(None이 아닌 것). spec과 생성자 인자가 서로 다르면 오류."""
    defaults = {k: v for k, (v, _why) in DEFAULTS[table].items()}
    unknown = sorted(set(spec_args) - set(defaults))
    if unknown:
        raise ValueError(f"method.module_args.{table} has unknown keys {unknown}; allowed {sorted(defaults)}")
    out = dict(defaults)
    out.update(spec_args)
    for key, value in explicit.items():
        if value is None:
            continue
        if key in spec_args and spec_args[key] != value:
            raise ValueError(f"{table}.{key}: constructor {value!r} and method.module_args {spec_args[key]!r} differ")
        out[key] = value
    return out


def teacher_onehot(goals: np.ndarray, n_actions: int, scale: float = 1.0) -> np.ndarray:
    """float32 [N, n_actions]: 목표 칸에 ``scale``(목표 -1 행은 0)."""
    out = np.zeros((goals.shape[0], n_actions), np.float32)
    rows = np.flatnonzero(goals >= 0)
    out[rows, goals[rows]] = scale
    return out


def teacher_requirements(bundle, policy=None) -> Dict[str, Any]:
    """결과표 병기용: 정보 등급, 실행 시점 교사 필요 여부, 그 원인 모듈."""
    needing: List[str] = []
    objs: List[Any] = [m for _slot, m in bundle.all_modules()]
    if policy is not None:
        objs.append(policy)
    for obj in objs:
        if getattr(obj, "needs_teacher_at_inference", False):
            needing.append(getattr(obj, "name", type(obj).__name__))
    return {"info_class": bundle.info_class, "teacher": bundle.teacher, "needs_teacher_at_inference": bool(needing),
            "teacher_at_inference_modules": needing}


# ---------------------------------------------------------------------------------------------------- M2a
class HeuristicGuidanceChannels(ObservationModule):
    """M2a: R1 목표 원핫(채널 0)과 경로 위 칸(채널 1)을 관측과 같은 좌표계(행 ``y``, 열 ``x``, 칸 ``y*W+x``)로 붙인다.

    배열: ``<name>.channels`` float [A, 2, H, W], ``<name>.goal`` int64 [A](환경 칸, 없음 -1), ``<name>.reason`` int8 [A]
    (``r1_teacher.REASON_*``), ``<name>.goal_in_window`` bool [A]. R1의 행동 칸은 정책 창과 같은 격자라서 목표가 창 밖일
    수 없다. 유효 칸이 없는 행만 목표 채널이 0이고 표지가 거짓이다.
    """

    info_class = INFO_CLASS
    extra_channels = 2
    extra_aux_dim = 0
    channel_mode = "concat"
    needs_teacher_at_inference = True
    teacher_name = TEACHER_NAME

    def __init__(self, name: str = "heuristic_guidance_channels", distance_weight: Optional[float] = None,
                 path_include_start: Optional[bool] = None, context: Optional[Mapping[str, Any]] = None) -> None:
        self.name = name
        args = resolve_args("heuristic_guidance_channels",
                            {"distance_weight": distance_weight, "path_include_start": path_include_start},
                            module_args(context, name))
        self.distance_weight = float(args["distance_weight"])
        self.path_include_start = bool(args["path_include_start"])
        self.teacher = R1Teacher(self.distance_weight)

    def build(self, ctx: StepContext) -> Dict[str, np.ndarray]:
        out = self.teacher.from_context(ctx, meter_name=f"{TEACHER_NAME}@{self.name}")
        n, _c, h, w = ctx.obs.shape
        if (h, w) != (out.width, out.width):
            raise ValueError(f"R1 grid {out.width} does not match the observation window {(h, w)}")
        channels = np.stack([out.goal_map(), out.path_map(self.path_include_start)], axis=1).astype(np.float32)
        return {f"{self.name}.channels": channels, f"{self.name}.goal": out.goals.copy(),
                f"{self.name}.reason": out.reasons.copy(), f"{self.name}.goal_in_window": out.goals >= 0}

    def state_dict(self) -> Dict[str, Any]:
        return {"teacher": self.teacher.state_dict()}

    def load_state_dict(self, state: Mapping[str, Any]) -> None:
        self.teacher.load_state_dict(dict(state.get("teacher", {})))


# ---------------------------------------------------------------------------------------------------- M2b
class ResidualLogitPolicy(SpatialPolicyV2):
    """M2b: ``logits = prior_scale * onehot(R1) + residual``, 그 뒤 마스크(``policies._masked``와 같은 규칙).

    * 잔차: B0와 같은 인코더·actor 머리. ``zero_init_residual``이면 actor 머리 마지막 합성곱(가중치·편향)을 0으로 두어
      학습 시작 시 잔차가 모든 칸에서 0이다. 다른 파라미터는 같은 시드의 B0와 같은 값이다(부모 생성 뒤 0 대입만 하므로
      난수 흐름이 같다).
    * 사전: 배치의 ``obs[:, :5]``와 ``mask``에 R1을 적용(``R1Teacher``). R1의 원래 입력은 환경 마스크인데 여기서는 정책
      공간 마스크를 쓴다. ``cell_codec``이고 마스크 수정기가 없으면 둘은 같다(레지스트리가 ``cell_codec``을 요구).
    * 끈 설정(``prior_scale=0``, ``zero_init_residual=False``)은 B0와 같은 계산 경로(``is_plain``)를 지난다.
    * 범주형 표집은 R1의 결정적 argmax와 같지 않다. 시작 시점 argmax는 ``prior_scale > 0``이면 R1 선택과 같고(잔차 0),
      표집 확률은 ``e^s / (e^s + 유효 칸 수 - 1)``이다(``s = prior_scale``). 평가 디코더는 spec ``eval.decoder``로 사전 지정.
    """

    policy_kind = "residual_logits"
    name = "residual_logits"
    info_class = INFO_CLASS
    needs_teacher_at_inference = True
    teacher_name = TEACHER_NAME

    def __init__(self, map_width: int = 33, map_height: int = 33, hidden_dim: int = 96, aux_dim: int = 0,
                 extra_channels: int = 0, critic_extra_channels: int = 0, prior_scale: Optional[float] = None,
                 zero_init_residual: Optional[bool] = None, distance_weight: Optional[float] = None,
                 prior_key: Optional[str] = None, extra_aux_dim: int = 0):
        super().__init__(map_width=map_width, map_height=map_height, hidden_dim=hidden_dim, aux_dim=aux_dim,
                         extra_channels=extra_channels, critic_extra_channels=critic_extra_channels,
                         logit_prior_key=None, extra_aux_dim=extra_aux_dim)
        args = resolve_args("residual_logits", {"prior_scale": prior_scale, "zero_init_residual": zero_init_residual,
                                                "distance_weight": distance_weight}, {})
        scale = float(args["prior_scale"])
        if not math.isfinite(scale) or scale < 0:
            raise ValueError("prior_scale must be finite and nonnegative")
        self.prior_scale = scale
        self.zero_init_residual = bool(args["zero_init_residual"])
        self.distance_weight = float(args["distance_weight"])
        self.prior_key = prior_key
        self.teacher = R1Teacher(self.distance_weight)
        self.meter = None            # 선택: CapacityMeter. 코어는 정책에 meter를 넘기지 않는다(확장 지점 요청)
        if self.zero_init_residual:
            last = self.actor_head[-1]
            nn.init.zeros_(last.weight)
            if last.bias is not None:
                nn.init.zeros_(last.bias)

    @property
    def is_plain(self) -> bool:
        return SpatialPolicyV2.is_plain.fget(self) and self.prior_scale == 0.0 and self.prior_key is None

    def config(self) -> dict:
        cfg = super().config()
        cfg.update(prior_scale=self.prior_scale, zero_init_residual=self.zero_init_residual,
                   distance_weight=self.distance_weight, prior_key=self.prior_key)
        return cfg

    def prior(self, batch: Mapping[str, Any], like: torch.Tensor) -> torch.Tensor:
        """float [B, n_actions] 사전 로짓(마스크 전)."""
        if self.prior_key is not None:
            extras = batch.get("extras") or {}
            if self.prior_key not in extras:
                raise KeyError(f"prior_key '{self.prior_key}' is missing from batch['extras']")
            prior = torch.as_tensor(extras[self.prior_key], dtype=like.dtype, device=like.device)
            if prior.shape != like.shape:
                raise ValueError(f"prior must have shape {tuple(like.shape)}, got {tuple(prior.shape)}")
            return prior
        if self.prior_scale == 0.0:
            return torch.zeros_like(like)
        mask = batch.get("mask")
        if mask is None:
            raise ValueError("ResidualLogitPolicy needs batch['mask'] to compute the R1 prior")
        out = self.teacher(batch["obs"][:, :5], mask)
        if self.meter is not None:
            self.meter.planner(f"{TEACHER_NAME}@{self.name}", out.seconds)
        prior = torch.zeros_like(like)
        rows = np.flatnonzero(out.goals >= 0)
        if rows.size:
            r = torch.as_tensor(rows, device=like.device)
            g = torch.as_tensor(out.goals[rows], device=like.device)
            prior[r, g] = self.prior_scale
        return prior

    def _actor(self, batch: Mapping[str, Any]):
        obs = batch["obs"]
        obs5, extra = self._split_obs(obs)
        aux = self._aux_parts(batch, obs)
        features = self._add_aux(_encode(self.encoder, obs5, self.extra_stem, extra), *aux)
        residual = self.actor_head(features).squeeze(1).reshape(obs.shape[0], -1)
        logits = residual + self.prior(batch, residual)
        return features, _masked(logits, batch.get("mask")), obs5, extra, aux

    def residual_logits(self, batch: Mapping[str, Any]) -> torch.Tensor:
        """진단용: 마스크 전 잔차만."""
        obs5, extra = self._split_obs(batch["obs"])
        aux = self._aux_parts(batch, batch["obs"])
        features = self._add_aux(_encode(self.encoder, obs5, self.extra_stem, extra), *aux)
        return self.actor_head(features).squeeze(1).reshape(batch["obs"].shape[0], -1)


# ---------------------------------------------------------------------------------------------------- M2c
def total_updates_from_context(context: Optional[Mapping[str, Any]]) -> Optional[int]:
    """``LearnConfig.total_updates()``와 같은 값(F2, X4a-02: 같은 함수 ``experiment.budget.effective_decisions``를 쓴다.
    팩토리는 설정 객체가 아닌 사전 ``context``만 받는다). 앞 단계 BC 결정 수(``learn.prior_stage_decisions``)를 뺀 PPO 몫."""
    if not context:
        return None
    learn = context.get("learn") or {}
    if learn.get("total_updates") is not None:
        return int(learn["total_updates"])
    train = context.get("train") or {}
    if train.get("total_decisions") is None:
        return None
    from sim2d_gen3.experiment.budget import effective_decisions
    plan = effective_decisions({"team": context.get("team") or {}, "train": train, "learn": learn,
                                "method": context.get("method") or {}}, stages=["ppo"])
    return plan["ppo_updates"]


class BCAuxLoss(LossModule):
    """M2c: ``w(update) * CE(교사 행동 | 마스크 로짓)``. 교사 = R1(``obs[:, :5]``, 정책 마스크).

    가중치 일정(진행률 ``p = (update - 1) / total_updates``, ``f = decay_fraction``):
    ``linear``: ``weight0 * max(0, 1 - p / f)``; ``exponential``: ``p < f``이면 ``weight0 * EXP_FLOOR ** (p / f)``, 아니면 0;
    ``constant``: ``weight0``. 가중치가 0인 업데이트에서는 교사를 부르지 않고 0을 더한다(PPO와 비트 단위로 같음).

    ``on_rollout(buffer, update)``: 롤아웃 상태 전체에 교사 라벨을 한 번 붙이고(정책이 방문한 상태, DAgger의 라벨링),
    미니배치는 ``batch["index"]``로 꺼낸다. ``cell_codec``(행동 = 환경 칸)만 지원한다. 정책 행동 공간이 창 칸 수와 다르면
    ``NotImplementedError``(노드 코덱과 결합하려면 상태별 ``codec.encode`` 배열을 관측 모듈이 버퍼에 남겨야 한다).
    """

    info_class = INFO_CLASS
    needs_teacher_at_inference = False
    teacher_name = TEACHER_NAME
    runner = "sim2d_gen3.learn.modules.bc_runner"

    def __init__(self, name: str = "bc_aux", weight0: Optional[float] = None, decay: Optional[str] = None,
                 decay_fraction: Optional[float] = None, total_updates: Optional[int] = None,
                 distance_weight: Optional[float] = None, context: Optional[Mapping[str, Any]] = None) -> None:
        self.name = name
        args = resolve_args("bc_aux", {"weight0": weight0, "decay": decay, "decay_fraction": decay_fraction,
                                       "distance_weight": distance_weight}, module_args(context, name))
        self.weight0 = float(args["weight0"])
        self.decay = str(args["decay"])
        self.decay_fraction = float(args["decay_fraction"])
        if self.decay not in DECAY_KINDS:
            raise ValueError(f"decay must be one of {DECAY_KINDS}")
        if not math.isfinite(self.weight0) or self.weight0 < 0:
            raise ValueError("weight0 must be finite and nonnegative")
        if not (self.decay_fraction > 0):
            raise ValueError("decay_fraction must be positive")
        self.distance_weight = float(args["distance_weight"])
        self.total_updates = int(total_updates) if total_updates is not None else total_updates_from_context(context)
        self.teacher = R1Teacher(self.distance_weight)
        self._labels: Optional[np.ndarray] = None
        self._valid: Optional[np.ndarray] = None
        self._labels_update: Optional[int] = None
        self.rollout_stats: Dict[str, float] = {}
        self._clear_window()

    def _clear_window(self) -> None:
        self._win: Dict[str, float] = {"calls": 0.0, "ce_sum": 0.0, "agree_sum": 0.0, "weighted": 0.0}
        self._win_rollout: Dict[str, float] = {}

    def stats(self) -> Dict[str, float]:
        """창 규약(I1): 마지막 읽기 뒤 미니배치들의 ``bc_loss``(교차 엔트로피 평균, 가중치를 곱하기 전),
        ``teacher_agree``(현재 정책 argmax와 교사 일치율), ``weight``(마지막 가중치), 롤아웃 라벨링의 ``rollout_agree``,
        ``teacher_seconds``. 가중치가 0이라 교사를 부르지 않은 업데이트는 ``minibatches=0``이다."""
        w = self._win
        n = max(1.0, w["weighted"])
        out = {"minibatches": w["weighted"], "bc_loss": w["ce_sum"] / n, "teacher_agree": w["agree_sum"] / n,
               "weight": float(w.get("last_weight", 0.0))}
        out.update({k: float(v) for k, v in self._win_rollout.items()})
        self._clear_window()
        return out

    # ---------------------------------------------------------------- schedule
    def weight(self, step: int) -> float:
        if self.decay == "constant":
            return self.weight0
        if self.total_updates is None:
            raise ValueError("BCAuxLoss needs total_updates (constructor, learn.total_updates or train.total_decisions)")
        p = (float(step) - 1.0) / max(1.0, float(self.total_updates))
        f = self.decay_fraction
        if self.decay == "linear":
            return self.weight0 * max(0.0, 1.0 - p / f)
        return self.weight0 * (EXP_FLOOR ** (p / f)) if p < f else 0.0

    # ---------------------------------------------------------------- labels
    def label(self, obs, mask) -> Tuple[np.ndarray, np.ndarray, float]:
        """(라벨 int64 [B], 유효 bool [B], 초). 유효 = 교사 목표가 있고 정책 마스크 안."""
        m = mask.detach().cpu().numpy() if hasattr(mask, "detach") else np.asarray(mask)
        o = obs[:, :5]
        w = int(o.shape[-1])
        if m.shape[1] != w * w:
            raise NotImplementedError(f"bc_aux supports cell actions only (n_actions == W*W = {w * w}), got {m.shape[1]}")
        out = self.teacher(o, m)
        goals = out.goals
        valid = goals >= 0
        rows = np.flatnonzero(valid)
        valid[rows] = m[rows, goals[rows]]
        return goals.astype(np.int64), valid, out.seconds

    def on_rollout(self, buffer, update: int) -> None:
        self._labels = self._valid = self._labels_update = None
        self.rollout_stats = {}
        if self.weight(update) == 0.0:
            return
        obs = buffer.stack("obs")
        mask = buffer.stack("mask")
        T, N = obs.shape[:2]
        goals, valid, seconds = self.label(obs.reshape(T * N, *obs.shape[2:]), mask.reshape(T * N, -1))
        self._labels, self._valid, self._labels_update = goals, valid, int(update)
        actions = buffer.stack("actions").reshape(-1)
        active = buffer.active_array().reshape(-1)
        sel = valid & active
        self.rollout_stats = {"teacher_seconds": float(seconds), "teacher_rows": float(T * N),
                              "rollout_agree": float((actions[sel] == goals[sel]).mean()) if sel.any() else 0.0,
                              "rollout_valid_frac": float(valid.mean()) if valid.size else 0.0}
        self._win_rollout = dict(self.rollout_stats)

    # ---------------------------------------------------------------- loss
    def __call__(self, model, batch: Dict[str, Any], step: int):
        logits = batch["logits"]
        w = self.weight(step)
        if w == 0.0:
            return logits.new_zeros(()), {"weight": 0.0}
        index = batch.get("index")
        if self._labels is not None and self._labels_update == int(step) and index is not None:
            idx = index.detach().cpu().numpy()
            goals, valid = self._labels[idx], self._valid[idx]
        else:
            goals, valid, _s = self.label(batch["obs"], batch["mask"])
        stats = {"weight": float(w), "valid_frac": float(valid.mean()) if valid.size else 0.0}
        stats.update(self.rollout_stats)
        if not valid.any():
            return logits.new_zeros(()), stats
        rows = torch.as_tensor(np.flatnonzero(valid), device=logits.device)
        labels = torch.as_tensor(goals[valid], device=logits.device)
        logp = torch.log_softmax(logits[rows], dim=-1)
        ce = -logp.gather(1, labels[:, None]).squeeze(1).mean()
        with torch.no_grad():
            stats["ce"] = float(ce.item())
            stats["agree"] = float((logits[rows].argmax(dim=-1) == labels).float().mean().item())
        self._win["weighted"] += 1.0
        self._win["ce_sum"] += stats["ce"]
        self._win["agree_sum"] += stats["agree"]
        self._win["last_weight"] = float(w)
        return w * ce, stats

    def state_dict(self) -> Dict[str, Any]:
        return {"teacher": self.teacher.state_dict(), "total_updates": self.total_updates}

    def load_state_dict(self, state: Mapping[str, Any]) -> None:
        self.teacher.load_state_dict(dict(state.get("teacher", {})))
        if state.get("total_updates") is not None:
            self.total_updates = int(state["total_updates"])


# ---------------------------------------------------------------------------------------------------- DAgger
def beta_schedule(kind: str, iteration: int, decay: float = 0.5) -> float:
    """DAgger 혼합 비율 β_i(i는 0부터). ``indicator``: β_0 = 1, 그 뒤 0(card:Ross 2011의 단순형 β_i = I(i=1)).
    ``exponential``: ``decay ** i``(card:Ross 2011의 β_i = 0.5^(i-1) 형태, decay 기본 0.5). ``constant``: 항상 ``decay``."""
    if kind == "indicator":
        return 1.0 if iteration == 0 else 0.0
    if kind == "exponential":
        return float(decay) ** int(iteration)
    if kind == "constant":
        return float(decay)
    raise ValueError("beta schedule must be indicator, exponential or constant")


class DAggerDataset:
    """교사 라벨이 붙은 정책 입력 행(로봇 단위)의 누적 데이터. 용량을 넘으면 오래된 행부터 버린다(FIFO).

    ``obs``는 float16으로 저장한다(관측 값 0, 0.5, 1은 float16에서 정확하다). 정확하지 않은 값(4대 팀의 1/3, 2/3 등)이
    있는 묶음은 float32로 둔다(I1 수정, 값 보존).
    """

    def __init__(self, capacity: int) -> None:
        if int(capacity) < 1:
            raise ValueError("capacity must be >= 1")
        self.capacity = int(capacity)
        self.chunks: List[Dict[str, np.ndarray]] = []
        self.labels: List[np.ndarray] = []
        self.keys: Optional[Tuple[str, ...]] = None
        self.added = 0
        self.dropped = 0

    def __len__(self) -> int:
        return int(sum(len(l) for l in self.labels))

    def add(self, arrays: Mapping[str, np.ndarray], labels: np.ndarray) -> None:
        labels = np.asarray(labels, dtype=np.int64)
        if labels.size == 0:
            return
        keys = tuple(sorted(arrays))
        if self.keys is None:
            self.keys = keys
        elif keys != self.keys:
            raise ValueError(f"dataset rows must carry the same arrays: had {self.keys}, got {keys}")
        chunk: Dict[str, np.ndarray] = {}
        for k, v in arrays.items():
            v = np.asarray(v)
            if v.shape[0] != labels.shape[0]:
                raise ValueError(f"array {k} has {v.shape[0]} rows, labels {labels.shape[0]}")
            if k == "obs":
                half = v.astype(np.float16)
                # (I1 수정) 4대 팀에서 관측 채널 4가 1/3, 2/3을 담아 float16에서 정확하지 않았다(예전에는 오류로 멈춤).
                # 정확하면 float16, 아니면 이 묶음만 float32로 둔다(값은 바뀌지 않는다, materialize가 float32로 합친다).
                v = half if np.array_equal(half.astype(v.dtype), v) else v.astype(np.float32)
            chunk[k] = np.ascontiguousarray(v).copy()
        self.chunks.append(chunk)
        self.labels.append(labels.copy())
        self.added += int(labels.size)
        while len(self) > self.capacity:
            extra = len(self) - self.capacity
            first = self.labels[0]
            if extra >= len(first):
                self.chunks.pop(0)
                self.labels.pop(0)
                self.dropped += len(first)
            else:
                self.chunks[0] = {k: v[extra:] for k, v in self.chunks[0].items()}
                self.labels[0] = first[extra:]
                self.dropped += extra

    def materialize(self) -> Tuple[Dict[str, np.ndarray], np.ndarray]:
        if not self.chunks:
            raise ValueError("empty dataset")
        arrays = {k: np.concatenate([c[k] for c in self.chunks]) for k in self.keys}
        return arrays, np.concatenate(self.labels)


def behavior_cloning_epoch(policy, layout, arrays: Mapping[str, np.ndarray], labels: np.ndarray, optimizer, *,
                           minibatch: int, generator: torch.Generator, device="cpu",
                           max_grad_norm: Optional[float] = 0.5) -> Dict[str, float]:
    """누적 데이터 한 바퀴의 교사 행동 교차 엔트로피(마스크 로짓, ``actor_logits``로 critic을 부르지 않음)."""
    n = int(labels.shape[0])
    perm = torch.randperm(n, generator=generator).numpy()
    losses, agrees, weights = [], [], []
    policy.train()
    for start in range(0, n, int(minibatch)):
        idx = perm[start:start + int(minibatch)]
        rows = {k: v[idx] for k, v in arrays.items()}
        batch = layout.step_batch(rows, device, model=policy, include_critic=False)
        target = torch.as_tensor(labels[idx], dtype=torch.long, device=device)
        logits = policy.actor_logits(batch)
        loss = F.cross_entropy(logits, target)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        if max_grad_norm:
            torch.nn.utils.clip_grad_norm_(policy.parameters(), float(max_grad_norm))
        optimizer.step()
        with torch.no_grad():
            losses.append(float(loss.item()))
            agrees.append(float((logits.argmax(dim=-1) == target).float().mean().item()))
            weights.append(len(idx))
    wsum = float(sum(weights)) or 1.0
    return {"bc_loss": float(np.dot(losses, weights) / wsum), "bc_agree": float(np.dot(agrees, weights) / wsum),
            "bc_minibatches": len(losses), "bc_rows": n}


class DAggerCollector:
    """정책이 (β 비율로 교사와 섞어) 행동하고 교사가 방문 상태에 라벨을 붙여 ``DAggerDataset``에 누적한다(card:Ross 2011
    알고리즘 3.1의 π_i = β_i π* + (1 - β_i) π̂_i, 혼합은 로봇·결정마다 독립 동전).

    에피소드 조건·시드는 학습기 ``Collector``와 같은 방식(``SeedSequence``)이되 소금을 달리해 PPO 단계 에피소드와 섞이지
    않는다. 활성 로봇의 행만 저장한다. 교사 라벨은 환경 칸이며 ``codec.encode``로 정책 행동 번호로 옮기고 정책 마스크
    밖이면 버린다. 환경을 바꾸는 호출은 ``env.reset``/``env.step``뿐이고 관측·info는 step 결과를 그대로 쓴다(E17).
    """

    SALT_ENV, SALT_COND, SALT_MODULE, SALT_MIX, SALT_POLICY = 611, 622, 633, 644, 655

    def __init__(self, *, bundle, policy, layout, factory, base_distribution, seed: int, device="cpu",
                 teacher: Optional[R1Teacher] = None, policy_decoder: str = "argmax", meter=None) -> None:
        if policy_decoder not in ("argmax", "sample"):
            raise ValueError("policy_decoder must be argmax or sample")
        from ..rollout import derived_seed, torch_generator
        self._derived_seed = derived_seed
        self.bundle, self.policy, self.layout, self.factory = bundle, policy, layout, factory
        self.base_distribution, self.seed, self.device = base_distribution, int(seed), device
        self.teacher = teacher or R1Teacher()
        self.policy_decoder, self.meter = policy_decoder, meter
        self.mix_rng = np.random.default_rng(np.random.SeedSequence([self.seed, self.SALT_MIX]))
        self.generator = torch_generator(self.seed, self.SALT_POLICY, device=torch.device(device).type)
        self.episode_index = -1
        self.episodes_done = 0
        self.decisions = 0
        self.stats: Dict[str, float] = {}
        self._started = False

    def _sample_conditions(self, index: int):
        from ..rollout import condition_rngs
        rng, subs = condition_rngs(self.seed, self.SALT_COND, index, [m.name for m in self.bundle.training_distribution])
        cond = self.base_distribution.sample(rng, index, None)
        for module in self.bundle.training_distribution:
            cond = module.sample(subs[module.name], index, base=cond)   # 모듈마다 독립 하위 스트림(감사 A9)
        if cond.map_id not in self.factory.ids:
            raise ValueError(f"episode map {cond.map_id!r} is not a training map")
        return cond

    def _ctx(self) -> StepContext:
        return StepContext(env=self.env, obs=self.obs, mask=np.asarray(self.info["action_mask"], dtype=bool),
                           aux=self.info.get("aux"), info=self.info, rng=self.module_rng, agent_active=self.active,
                           step=self.step_in_episode, episode_index=self.episode_index, conditions=self.conditions,
                           training=True, meter=self.meter)

    def _start_episode(self) -> None:
        self.episode_index += 1
        i = self.episode_index
        self.conditions = self._sample_conditions(i)
        self.env = self.factory.env(self.conditions.map_id)
        self.env.reselect_fn = None
        self.obs, self.info = self.env.reset(seed=self._derived_seed(self.seed, self.SALT_ENV, i),
                                             options=self.conditions.env_options())
        self.active = np.asarray(self.info["agent_active"], dtype=bool)
        self.step_in_episode = 0
        self.module_rng = np.random.default_rng(np.random.SeedSequence([self.seed, self.SALT_MODULE, i]))
        ctx = self._ctx()
        for _slot, module in self.bundle.all_modules():
            reset = getattr(module, "reset", None)
            if callable(reset):
                reset(ctx)
        self._started = True

    def collect(self, n_decisions: int, beta: float, dataset: DAggerDataset) -> Dict[str, float]:
        from ..rollout import prepare_step
        if not self._started:
            self._start_episode()
        agree_hits = agree_rows = teacher_exec = robot_steps = stored = 0
        teacher_s = 0.0
        self.policy.eval()
        for _ in range(int(n_decisions)):
            ctx = self._ctx()
            arrays = prepare_step(self.bundle, ctx, include_critic=False, stats=self.stats, meter=self.meter)
            out = self.teacher(self.obs, self.info["action_mask"])
            teacher_s += out.seconds
            if self.meter is not None:
                self.meter.planner(f"{TEACHER_NAME}@dagger", out.seconds)
            pmask = arrays["mask"]
            n = pmask.shape[0]
            has_goal = out.goals >= 0
            labels = np.full(n, -1, np.int64)
            if has_goal.any():
                enc = np.asarray(self.bundle.codec.encode(np.where(has_goal, out.goals, 0), ctx), dtype=np.int64)
                labels = np.where(has_goal, enc, -1)
            valid = has_goal & (labels >= 0) & (labels < pmask.shape[1])
            rows = np.flatnonzero(valid)
            valid[rows] = pmask[rows, labels[rows]]
            valid &= self.active
            batch = self.layout.step_batch(arrays, self.device, model=self.policy, include_critic=False)
            with torch.no_grad():
                logits = self.policy.actor_logits(batch)
                if self.policy_decoder == "argmax":
                    actions_t = torch.argmax(logits, dim=-1)
                else:
                    probs = torch.softmax(logits, dim=-1)
                    actions_t = torch.multinomial(probs, 1, True, generator=self.generator).squeeze(-1)
            actions = actions_t.cpu().numpy().astype(np.int64)
            policy_cells = np.asarray(self.bundle.codec.decode(actions, ctx), dtype=np.int64)
            use_teacher = (self.mix_rng.random(n) < float(beta)) & has_goal
            cells = np.where(use_teacher, out.goals, policy_cells)
            agree_hits += int((actions[valid] == labels[valid]).sum())
            agree_rows += int(valid.sum())
            teacher_exec += int(use_teacher[self.active].sum())
            robot_steps += int(self.active.sum())
            if valid.any():
                dataset.add({k: np.asarray(v)[valid] for k, v in arrays.items()}, labels[valid])
                stored += int(valid.sum())
            width = self.env.action_width
            next_obs, _r, terminated, truncated, next_info = self.env.step(
                [(int(c) % width, int(c) // width) for c in cells])
            self.decisions += 1
            if self.meter is not None:
                self.meter.decision(n)
            if terminated or truncated:
                self.episodes_done += 1
                self._start_episode()
            else:
                self.obs, self.info = next_obs, next_info
                self.active = np.asarray(next_info["agent_active"], dtype=bool)
                self.step_in_episode += 1
        return {"beta": float(beta), "decisions": int(n_decisions), "rows_stored": stored,
                "onpolicy_agree": agree_hits / agree_rows if agree_rows else 0.0,
                "teacher_exec_frac": teacher_exec / robot_steps if robot_steps else 0.0,
                "teacher_seconds": teacher_s, "episodes_done": self.episodes_done, "dataset_rows": len(dataset)}


__all__ = ["HeuristicGuidanceChannels", "ResidualLogitPolicy", "BCAuxLoss", "DAggerDataset", "DAggerCollector",
           "behavior_cloning_epoch", "beta_schedule", "teacher_onehot", "teacher_requirements", "module_args",
           "resolve_args", "total_updates_from_context", "DEFAULTS", "DECAY_KINDS", "INFO_CLASS"]
