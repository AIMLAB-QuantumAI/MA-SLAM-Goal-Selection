"""M7a·M7b 열화 강건 학습 모듈(레지스트리 이름 ``link_randomizer``, ``message_dropout``, ``link_state_features``).

근거 카드: Kim 2019(``kim_2019_message_dropout.md``), Chen 2020(``chen_2020_delay_aware_marl.md``),
LAUREL(``hu_2022_laurel_practical_communication.md``). 카드에 없는 수치는 쓰지 않는다. 기본값의 근거 구분은
``docs/research/proposal/20261118_m3_m7_m5_notes.md``의 기본값표에 있다.

* ``LinkRandomizer``(M7a, ``training_distribution``): 에피소드마다 ``link.train_profiles``와 ``link.train_protocols``에서 하나씩
  균등하게 고르고 ``link_profiles.randomize(profile, rng, spread)``로 변형한다. 학습 **분포**만 바꾼다(관측·정책은 B0와 같다).
  F8의 열화 일치 기준선(``b0_degradation_matched``)도 이 모듈 하나로 조립된다. 같은 학습 시드면 M7a arm과 기준선 arm의
  에피소드 링크 조건 열이 같다. (2026-11-19 F2, 감사 A9) 학습 분포 모듈은 이름으로 파생한 **독립 하위 스트림**
  (``rollout.condition_rngs``: ``[학습 시드, 조건 소금, 에피소드 번호, 이름 키]``)을 쓰므로 모듈 순서나 다른 모듈의 옵션이
  바뀌어도 이 모듈의 표본 열은 바뀌지 않는다(그 전에는 하나의 조건 난수를 순차 소비했다).
* ``MessageDropout``(M7a, ``training_distribution``): 에피소드별 지도 메시지 드롭 확률을 정한다. 환경 ``Gen3Env``의
  ``map_drop_prob``(작업 T가 추가한 에피소드 옵션)가 **전송이 전달한 지도 변화분을 믿음에 반영하기 직전**에 확률 p로 폐기한다.
  전송 통계는 정상 기록되고 드롭 수는 ``info["gen2"]["map_drops"]``에 따로 남는다. 드롭 난수는 환경 리셋 시드의 네 번째
  자식 시드로, 정책·전송·그늘 난수와 분리되어 있다.
* ``LinkStateFeatures``(M7b, ``observation``): 로봇이 **로컬로 알 수 있는 값만** 보조 벡터로 붙인다(표는 notes 문서 3절).

Kim 2019와의 차이(notes 문서에도 적음): 원문은 다른 에이전트가 보낸 메시지 입력 블록을 확률 p로 0으로 바꾸고 실행 때 가중치에
(1-p)를 곱한다. 이 연구는 망 입력이 아니라 **환경이 전달한 지도 변화분 메시지**를 버린다(믿음 지도가 갱신되지 않는다). 실행 때
보정(1-p)은 없다. 이 연구의 메시지는 학습되는 통신이 아니라 지도 칸 묶음이다.
"""
from __future__ import annotations

import math
from itertools import islice
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from ..protocols import EpisodeConditions, ObservationModule, StepContext, TrainingDistribution

#: 계획서 5.3절 기본 배정에서 평가 전용(학습에 쓰지 않는) 프로필과 규약.
EVAL_ONLY_PROFILES = ("cluttered_degraded", "sub_ghz_lowrate")
EVAL_ONLY_PROTOCOLS = ("hop_arq_only", "unreliable")
#: 종단 ACK가 있는 규약(전송 계층 ``RealisticTransport.enqueue``에서 ``_pending``을 만드는 규약).
E2E_ACK_PROTOCOLS = ("e2e_message_arq", "fragment_selective_repeat", "tcp_like")
DEFAULT_SPREAD = 0.2      # sim2d_gen3.link_profiles.randomize의 기본값(프리셋 M7a도 0.2)


def _link(context: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    if not context:
        return {}
    return context.get("link") or {}


def _name(obj: Any) -> str:
    return obj if isinstance(obj, str) else str(getattr(obj, "name", obj))


# ---------------------------------------------------------------------------------------------------- M7a link randomizer
class LinkRandomizer(TrainingDistribution):
    """에피소드마다 학습 프로필·규약을 고르고 프로필을 무작위 변형한다(M7a 열화 노출)."""

    info_class = "self"

    def __init__(self, name: str = "link_randomizer", profiles: Optional[Sequence[str]] = None,
                 protocols: Optional[Sequence[str]] = None, encoding: Optional[str] = None,
                 spread: Optional[float] = None, eval_only_profiles: Optional[Sequence[str]] = None,
                 eval_only_protocols: Optional[Sequence[str]] = None,
                 context: Optional[Mapping[str, Any]] = None) -> None:
        from sim2d_gen3.link_profiles import get_profile
        link = _link(context)
        # 평가 전용 목록: 인자 > spec link 구획(있으면, 지금 spec에는 이 필드가 없다) > 계획서 5.3절 기본 배정
        # (I1) spec의 link.eval_only_*가 비어 있으면 "선언하지 않음"이므로 기본 배정을 쓴다(빈 목록으로 점검을 끄지 않는다).
        if eval_only_profiles is None:
            eval_only_profiles = link.get("eval_only_profiles") or EVAL_ONLY_PROFILES
        if eval_only_protocols is None:
            eval_only_protocols = link.get("eval_only_protocols") or EVAL_ONLY_PROTOCOLS
        self.name = name
        self.profiles: Tuple[str, ...] = tuple(profiles if profiles is not None
                                               else link.get("train_profiles", ("wifi5_office", "wifi24_office")))
        self.protocols: Tuple[str, ...] = tuple(protocols if protocols is not None
                                                else link.get("train_protocols", ("e2e_message_arq",
                                                                                  "fragment_selective_repeat")))
        self.encoding = str(encoding if encoding is not None else link.get("train_encoding", "json"))
        if spread is None:
            spread = link.get("train_randomize_spread")
            spread = DEFAULT_SPREAD if spread is None else spread
        self.spread = float(spread)
        if not (0.0 <= self.spread < 1.0):
            raise ValueError("spread must be in [0, 1) (link_profiles.randomize contract)")
        if not self.profiles or not self.protocols:
            raise ValueError("link_randomizer needs at least one training profile and one training protocol")
        leak_p = sorted(set(self.profiles) & set(eval_only_profiles))
        leak_q = sorted(set(self.protocols) & set(eval_only_protocols))
        if leak_p or leak_q:
            raise ValueError(f"evaluation-only profiles {leak_p} / protocols {leak_q} must not be in the training "
                             "distribution (plan 5.3 assignment); change eval_only_* explicitly if the assignment changes")
        self.eval_only_profiles = tuple(eval_only_profiles)
        self.eval_only_protocols = tuple(eval_only_protocols)
        self._counts: Dict[str, int] = {}
        for p in self.profiles:
            get_profile(p)                      # 알 수 없는 이름은 바로 실패
        from ..env_factory import protocol_config
        self._protocol_objs = [protocol_config(q, self.encoding) for q in self.protocols]
        # (I1) legacy 프로필이면 ACK 10초(F1 요청 1). 난수 소비 순서는 바뀌지 않는다.
        self._protocol_by_profile = {(p, i): protocol_config(q, self.encoding, profile=p)
                                     for p in self.profiles for i, q in enumerate(self.protocols)}

    def stats(self) -> Dict[str, float]:
        """창 규약(I1): 마지막 읽기 뒤 표본된 에피소드 수와 프로필·규약 이름 빈도(``profile.<이름>``, ``protocol.<이름>``)."""
        out = {k: float(v) for k, v in self._counts.items()}
        self._counts = {}
        return out

    def describe_training_distribution(self) -> Dict[str, Any]:
        """학습 분포에 들어 있는 프로필·규약 이름 집합(``experiment.levels.classify_condition``의 "본 조건" 근거와 같아야 함)."""
        return {"profiles": sorted(self.profiles), "protocols": sorted(self.protocols), "encoding": self.encoding,
                "spread": self.spread, "randomized_fields": ["exponent", "wall_loss_db", "shadow_sigma_db",
                                                             "rate_table (common factor)"],
                "eval_only_profiles": list(self.eval_only_profiles),
                "eval_only_protocols": list(self.eval_only_protocols)}

    def sample(self, rng: np.random.Generator, episode_index: int,
               base: Optional[EpisodeConditions] = None) -> EpisodeConditions:
        from sim2d_gen3.link_profiles import get_profile, randomize
        if base is None:
            raise ValueError("link_randomizer needs the core default sample as base (map choice)")
        p_name = self.profiles[int(rng.integers(len(self.profiles)))]
        q = int(rng.integers(len(self.protocols)))
        profile = get_profile(p_name)
        if self.spread > 0:
            profile = randomize(profile, rng, self.spread)
        if profile.name != p_name:               # randomize는 이름을 유지한다(조건 기록과 2x2 분류의 근거)
            raise RuntimeError("randomized profile changed its name")
        self._counts["episodes"] = self._counts.get("episodes", 0) + 1
        for key in (f"profile.{p_name}", f"protocol.{self.protocols[q]}"):
            self._counts[key] = self._counts.get(key, 0) + 1
        extra = dict(base.extra)
        extra[self.name] = {"profile": p_name, "protocol": self.protocols[q], "spread": self.spread,
                            "exponent": float(profile.exponent), "wall_loss_db": float(profile.wall_loss_db),
                            "shadow_sigma_db": float(profile.shadow_sigma_db),
                            "rate_top_bps": float(profile.rate_table[-1][1])}
        return base.with_(link_profile=profile, protocol=self._protocol_by_profile[(p_name, q)], extra=extra)


# ---------------------------------------------------------------------------------------------------- M7a message dropout
class MessageDropout(TrainingDistribution):
    """에피소드별 지도 메시지 드롭 확률(M7a). ``distribution``: ``fixed``(p 고정) 또는 ``uniform``(U[low, high])."""

    info_class = "self"

    def __init__(self, name: str = "message_dropout", prob: Optional[float] = None, distribution: str = "fixed",
                 low: float = 0.0, high: Optional[float] = None,
                 context: Optional[Mapping[str, Any]] = None) -> None:
        link = _link(context)
        self.name = name
        if prob is None:
            prob = link.get("train_map_drop_prob", 0.0)
        self.prob = float(prob)
        if distribution not in ("fixed", "uniform"):
            raise ValueError("distribution must be 'fixed' or 'uniform'")
        self.distribution = distribution
        self.low = float(low)
        self.high = float(self.prob if high is None else high)
        for label, v in (("prob", self.prob), ("low", self.low), ("high", self.high)):
            if not (math.isfinite(v) and 0.0 <= v < 1.0):
                raise ValueError(f"{label} must be in [0, 1) (Gen3Env map_drop_prob contract), got {v}")
        if self.distribution == "uniform" and self.low > self.high:
            raise ValueError("low must not exceed high")
        self._clear_stats()

    def _clear_stats(self) -> None:
        self._episodes = 0
        self._prob_sum = 0.0
        self._ended = 0
        self._drops = 0

    def on_episode_end(self, info: Mapping[str, Any], conditions=None) -> None:
        """I1: 끝난 에피소드의 실제 드롭 수(``info["gen2"]["map_drops"]``, 환경이 센 값)를 더한다."""
        self._ended += 1
        self._drops += int(((info or {}).get("gen2") or {}).get("map_drops", 0))

    def stats(self) -> Dict[str, float]:
        """창 규약(I1): ``episodes``(표본 수), ``mean_drop_prob``, ``episodes_ended``, ``map_drops``(끝난 에피소드들의
        실제 드롭 합). 진행 중인 에피소드의 드롭은 그 에피소드가 끝난 업데이트에 들어간다."""
        out = {"episodes": float(self._episodes),
               "mean_drop_prob": self._prob_sum / self._episodes if self._episodes else 0.0,
               "episodes_ended": float(self._ended), "map_drops": float(self._drops)}
        self._clear_stats()
        return out

    def describe_training_distribution(self) -> Dict[str, Any]:
        return {"map_drop": self.distribution, "prob": self.prob, "low": self.low, "high": self.high}

    def draw(self, rng: np.random.Generator) -> float:
        if self.distribution == "fixed":
            return self.prob
        return float(rng.uniform(self.low, self.high)) if self.high > self.low else self.low

    def sample(self, rng: np.random.Generator, episode_index: int,
               base: Optional[EpisodeConditions] = None) -> EpisodeConditions:
        if base is None:
            raise ValueError("message_dropout needs a base sample")
        p = self.draw(rng)
        self._episodes += 1
        self._prob_sum += p
        extra = dict(base.extra)
        extra[self.name] = {"map_drop_prob": p, "distribution": self.distribution}
        return base.with_(map_drop_prob=p, extra=extra)


# ---------------------------------------------------------------------------------------------------- M7b link-state features
FEATURES = ("neighbors", "rate", "queue", "ack_rate", "ack_available", "info_age")


class LinkStateFeatures(ObservationModule):
    """로봇이 로컬로 아는 링크 상태와 지도 정보 나이를 보조 벡터로 붙이는 관측 모듈(M7b).

    특징(``features`` 인자로 고른다, 순서 유지, 모두 [0, 1] 범위):

    * ``neighbors``: 자기 무선 링크가 살아 있는(속도 > 0) 이웃 수 / ``neighbor_norm``(기본 팀 크기 - 1).
    * ``rate``: 살아 있는 자기 링크 속도의 log10 평균 / log10(``rate_norm_bps``), 링크가 없으면 0.
    * ``queue``: 자기 송신 큐 대기 바이트(송신 중 프레임 제외) log1p / log1p(``queue_norm_bytes``).
    * ``ack_rate``: 자기가 보낸 지도 메시지의 종단 ACK 결과 지수 이동 평균(성공 1, 재전송 소진 0). 시작값 ``ack_init``.
    * ``ack_available``: 현재 규약이 종단 ACK를 주면 1(``e2e_message_arq``, ``fragment_selective_repeat``), 아니면 0.
      ACK가 없는 규약에서는 ``ack_rate``를 0으로 둔다.
    * ``info_age``: 마지막으로 다른 로봇이 보낸 **새** 지도 칸이 믿음에 들어온 뒤 경과한 전송 시계 초 / ``age_cap_s``(상한 1).

    로컬성: 모두 로봇 자신의 무선 링크 표, 자기 큐, 자기 메시지의 ACK, 자기 믿음 지도와 자기 발견 기록, 자기 시계에서 온다.
    전역 링크 상태(다른 쌍), 다른 로봇의 큐는 읽지 않는다. 읽는 비공개 속성은 notes 문서 3절 표에 있다.
    활성이 아닌 로봇(``agent_active`` 거짓)은 모든 특징이 0이다.
    """

    info_class = "self"
    channel_mode = "concat"
    extra_channels = 0

    def __init__(self, name: str = "link_state_features", features: Sequence[str] = FEATURES,
                 neighbor_norm: Optional[float] = None, rate_norm_bps: float = 65e6,
                 queue_norm_bytes: float = 1_000_000.0, ack_ema: float = 0.1, ack_init: float = 1.0,
                 age_cap_s: float = 60.0, context: Optional[Mapping[str, Any]] = None) -> None:
        self.name = name
        feats = tuple(features)
        unknown = sorted(set(feats) - set(FEATURES))
        if unknown or len(set(feats)) != len(feats):
            raise ValueError(f"features must be distinct names from {FEATURES}, got {feats}")
        self.features = feats
        self.extra_aux_dim = len(feats)
        self.neighbor_norm = None if neighbor_norm is None else float(neighbor_norm)
        self.rate_norm_bps = float(rate_norm_bps)
        self.queue_norm_bytes = float(queue_norm_bytes)
        self.ack_ema = float(ack_ema)
        self.ack_init = float(ack_init)
        self.age_cap_s = float(age_cap_s)
        if self.rate_norm_bps <= 1.0 or self.queue_norm_bytes <= 0 or self.age_cap_s <= 0:
            raise ValueError("normalisation constants must be positive (rate_norm_bps > 1)")
        if not (0.0 < self.ack_ema <= 1.0) or not (0.0 <= self.ack_init <= 1.0):
            raise ValueError("ack_ema must be in (0, 1] and ack_init in [0, 1]")
        self._clear(0)

    # ---------------------------------------------------------------- episode state
    def _clear(self, n: int) -> None:
        self._n = int(n)
        self._seen = 0                                   # 전송 계층 _sizes에서 이미 읽은 메시지 수
        self._outstanding: List[Tuple[int, ...]] = []    # 결과를 아직 모르는 자기 메시지 키(삽입 순서)
        self._ack = np.full(self._n, self.ack_init, dtype=np.float64)
        self._recv = np.zeros(self._n, dtype=np.int64)  # 받은 새 칸 누계(믿음 칸 수 - 자기 발견 칸 수)
        self._last_rx_s = np.zeros(self._n, dtype=np.float64)
        self._transport_id: Optional[int] = None

    def reset(self, ctx: StepContext) -> None:
        self._clear(int(np.asarray(ctx.obs).shape[0]))
        self._transport_id = None

    def state_dict(self) -> Dict[str, Any]:
        keys = np.asarray(self._outstanding, dtype=np.int64).reshape(-1, 5) if self._outstanding else \
            np.zeros((0, 5), dtype=np.int64)
        return {"n": self._n, "seen": self._seen, "outstanding": keys, "ack": self._ack.copy(),
                "recv": self._recv.copy(), "last_rx_s": self._last_rx_s.copy()}

    def load_state_dict(self, state: Mapping[str, Any]) -> None:
        if not state:
            return
        self._n = int(state["n"])
        self._seen = int(state["seen"])
        self._outstanding = [tuple(int(v) for v in row) for row in np.asarray(state["outstanding"]).reshape(-1, 5)]
        self._ack = np.asarray(state["ack"], dtype=np.float64).copy()
        self._recv = np.asarray(state["recv"], dtype=np.int64).copy()
        self._last_rx_s = np.asarray(state["last_rx_s"], dtype=np.float64).copy()
        self._transport_id = None          # 재개 뒤 첫 build에서 다시 붙는다(전송 객체는 재실행으로 새로 만들어짐)

    # ---------------------------------------------------------------- local reads
    @staticmethod
    def local_sources() -> List[Dict[str, str]]:
        """특징별 출처와 로컬성(문서 3절 표의 원본). I1부터 공개 읽기 접근자를 쓴다(괄호 안은 접근자가 없는 환경의 대체 경로)."""
        return [
            {"feature": "neighbors", "source": "env.wire_state.rate_bps[i, :] > 0 (env._gen3_wire_state)",
             "local": "자기 무선 링크 표(이웃 탐지)"},
            {"feature": "rate", "source": "env.wire_state.rate_bps[i, j], 살아 있는 j (env._gen3_wire_state)",
             "local": "자기 링크의 전송 속도(자기 MCS)"},
            {"feature": "queue", "source": "env.transport.queued_bytes(i) (env._transport._queued_bytes[i])",
             "local": "자기 송신 큐"},
            {"feature": "ack_rate", "source": "env.transport.message_count/message_keys/message_state "
                                              "(env._transport._sizes, _pending, _unack_exhausted)",
             "local": "자기가 보낸 메시지의 ACK 수신 또는 재전송 소진(송신 측이 아는 사건)"},
            {"feature": "ack_available", "source": "env.protocol.name", "local": "자기가 쓰는 규약"},
            {"feature": "info_age", "source": "env.last_map_rx_s[i], env.transport_clock_s "
                                              "(env.beliefs[i], env._own_log[i])",
             "local": "다른 로봇의 지도 변화분이 자기 믿음에 새 칸을 넣은 마지막 시각(자기 시계)"},
        ]

    def _update_ack(self, env, transport) -> None:
        if transport is None:
            return
        if id(transport) != self._transport_id:
            # 새 전송 객체(에피소드 시작, 재개 재실행). reset이 이미 상태를 비웠다. 재개면 seen과 outstanding이 보존된다.
            self._transport_id = id(transport)
        public = callable(getattr(transport, "message_keys", None))     # I1 공개 접근자(없으면 예전 비공개 경로)
        total = transport.message_count() if public else len(transport._sizes)
        new = total - self._seen
        if new < 0:
            raise RuntimeError("link_state_features: transport message ledger shrank (module state out of sync)")
        if new:
            fresh = (transport.message_keys(self._seen) if public
                     else list(islice(reversed(transport._sizes), new))[::-1])   # O(new): 최근 메시지만 읽는다
            self._outstanding.extend(tuple(int(v) for v in k) for k in fresh)
            self._seen = total
        if not self._outstanding:
            return
        if public:
            state_of = transport.message_state
        else:
            pending, exhausted = transport._pending, transport._unack_exhausted

            def state_of(key):
                return "pending" if key in pending else ("exhausted" if key in exhausted else "done")
        keep: List[Tuple[int, ...]] = []
        a = self.ack_ema
        for key in self._outstanding:
            state = state_of(key)
            if state == "pending":
                keep.append(key)
                continue
            origin = int(key[0])
            if 0 <= origin < self._n:
                outcome = 0.0 if state == "exhausted" else 1.0
                self._ack[origin] = (1.0 - a) * self._ack[origin] + a * outcome
        self._outstanding = keep

    def build(self, ctx: StepContext) -> Dict[str, np.ndarray]:
        env = ctx.env
        n = int(np.asarray(ctx.obs).shape[0])
        if n != self._n:
            self._clear(n)
        active = (np.ones(n, dtype=bool) if ctx.agent_active is None
                  else np.asarray(ctx.agent_active, dtype=bool))
        transport = env.transport if "transport" in dir(type(env)) else getattr(env, "_transport", None)
        e2e = _name(getattr(env, "protocol", "")) in E2E_ACK_PROTOCOLS
        if e2e:
            self._update_ack(env, transport)
        now = float(getattr(env, "transport_clock_s", 0.0))
        if hasattr(type(env), "last_map_rx_s"):
            # I1: 환경이 기록한 수신 시각(지도 변화분이 새 칸을 넣은 마이크로스텝의 시계)
            last_rx = np.asarray(env.last_map_rx_s, dtype=np.float64)[:n]
        else:
            # 공개 접근자가 없는 환경: 받은 새 칸 누계가 늘면 이 결정의 시각을 기록한다(예전 경로)
            beliefs = np.asarray(env.beliefs)
            known = (beliefs != _BELIEF_UNKNOWN).sum(axis=(1, 2)).astype(np.int64)
            own = np.array([len(log) for log in env._own_log], dtype=np.int64)
            recv = known - own
            grew = recv > self._recv
            self._last_rx_s[grew] = now
            self._recv = np.maximum(self._recv, recv)
            last_rx = self._last_rx_s

        wire = env.wire_state if hasattr(type(env), "wire_state") else getattr(env, "_gen3_wire_state", None)
        rate = np.zeros((n, n)) if wire is None else np.asarray(wire.rate_bps, dtype=np.float64)
        alive = rate > 0
        nn_norm = self.neighbor_norm if self.neighbor_norm is not None else float(max(1, n - 1))
        out = np.zeros((n, len(self.features)), dtype=np.float32)
        for k, f in enumerate(self.features):
            if f == "neighbors":
                v = alive.sum(axis=1) / nn_norm
            elif f == "rate":
                logs = np.where(alive, np.log10(np.maximum(rate, 1.0)), 0.0)
                cnt = alive.sum(axis=1)
                v = np.where(cnt > 0, logs.sum(axis=1) / np.maximum(cnt, 1), 0.0) / math.log10(self.rate_norm_bps)
            elif f == "queue":
                if transport is None:
                    qb = np.zeros(n)
                elif callable(getattr(transport, "queued_bytes", None)):
                    qb = np.array([transport.queued_bytes(i) for i in range(n)], dtype=np.float64)
                else:
                    qb = np.asarray(transport._queued_bytes[:n], dtype=np.float64)
                v = np.log1p(np.maximum(qb, 0.0)) / math.log1p(self.queue_norm_bytes)
            elif f == "ack_rate":
                v = self._ack if e2e else np.zeros(n)
            elif f == "ack_available":
                v = np.full(n, 1.0 if e2e else 0.0)
            else:   # info_age
                v = (now - last_rx) / self.age_cap_s
            out[:, k] = np.clip(np.asarray(v, dtype=np.float64), 0.0, 1.0)
        out[~active] = 0.0
        return {f"{self.name}.aux": out}


_BELIEF_UNKNOWN = 0        # env.py: UNKNOWN = 0


__all__ = ["LinkRandomizer", "MessageDropout", "LinkStateFeatures", "FEATURES", "EVAL_ONLY_PROFILES",
           "EVAL_ONLY_PROTOCOLS", "E2E_ACK_PROTOCOLS", "DEFAULT_SPREAD"]
