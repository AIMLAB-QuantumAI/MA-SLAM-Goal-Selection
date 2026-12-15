"""Gen3Env: 원본을 고치지 않고 ``CoordinatedEnv`` 위에 실제형 합성 링크와 전송 계층을 붙인 환경(계획 5절).

링크 모형(``sim2d_gen3.link_model``)과 전송 계층(``sim2d_gen3.transport``)은 측정으로 보정되지 않은 표준 모형 기반
실제형 합성 모형이다. 이 환경도 같은 한계를 그대로 가진다.

무엇이 원본과 다른가
--------------------
1. **링크에서 성분 도출.** 통신 성분과 연결 그래프는 원본의 거리 원판(``sim2d.comm.comm_graph``)이 아니라 현재
   ``LinkState.adjacency``(속도 > 0인 쌍)에서 만든다. 원본 ``_share`` 본문을 하위 클래스에서 다시 쓰고, 달라지는 곳은
   ``[gen3 변경]`` 주석으로 표시했다. 정보 구조는 I0 그대로다: 같은 성분 안에서는 이웃 위치(KNN), 규칙 A의 목표,
   규칙 B의 경로, 고장 로봇 위치(``known_failed``)가 즉시 공유되고, 지도 칸만 패킷으로 이동한다.
   ``info["gen2"]["information_structure"] == "I0"``. I2(위치·목표도 패킷)는 이 파일에서 구현하지 않았다.
2. **전송 시계 분리(환경 감사 E1, U1).** 원본은 ``_share``가 불릴 때마다 전송 시계를 1틱 진행시켰다. 그래서 규칙을
   켜면(``_groups_now``가 마이크로스텝마다 ``_share``를 더 부름) 결정당 시계가 더 흘렀고, 관측·info 조회도 시계를
   움직였다(E17). 여기서는 전송 시계를 **마이크로스텝 경계에서만** 정확히 ``micro_step_s``초씩 진행시킨다.
   ``_share``는 전송을 전혀 건드리지 않는다(같은 시각의 링크 위상만 계산하며 난수를 쓰지 않는다).
3. **이동 모형 통일(E2, U2).** 규칙 유무와 상관없이 포인터 루프(``legacy_motion=False``)만 허용한다. 규칙만 켜고
   끄는 대조(``coordination=CoordinationConfig(goal_yield=..., passage_priority=...)``)가 가능하다.
4. **기록(U1a, U4).** ``info["gen2"]``에 결정별 ``_share`` 호출 수, 파생 상태 재계산 수, 전송 시계(초), 링크 요약,
   로봇별 이동 거리(셀 단위 유클리드 변위 합)와 이동 횟수를 넣는다. 에피소드가 끝나면 ``info["gen2_episode"]``와
   ``env.gen3_episode_stats``에 요약을 넣는다.
5. **재현성.** 링크 그늘 난수와 전송 손실 난수의 시드는 ``reset(seed)``와 ``link_seed_salt``에서
   ``numpy.random.SeedSequence``로 파생한다(정책 난수, 스폰 난수와 분리). 같은 시드, 같은 행동 열이면 같은 결과다.

시계와 순서 규약(고정)
----------------------
``dt = micro_step_s``. 에피소드의 전역 마이크로스텝 번호 ``k = 1, 2, ...``의 구간은 ``((k-1) dt, k dt]``이다.

* reset(t = 0): 첫 ``_share``에서 "열기"를 한다. 링크 위상 계산(t = 0, 그늘 첫 표본) → 전송 링크 상태 설정 →
  같은 성분의 쌍에 초기 센싱 칸 enqueue(생성 시각 0).
* 마이크로스텝 ``k``가 끝날 때("닫기"): 시계 ``t = k dt`` → ``transport.advance(t)``(구간의 사건은 직전 닫기에서
  설정한 링크 상태로 처리) → 도착한 지도 변화분을 믿음에 반영 → 링크 위상 갱신(t에서 그늘 AR(1) 한 걸음, 위치는
  마이크로스텝 ``k``가 끝난 위치. [F1] 상관은 ``shadow_rho ** (직전 닫기 이후 두 끝점의 이동 칸 합)``이라 정지한 쌍은
  그늘이 변하지 않는다, ``link_model`` 모듈 설명) → 전송 링크 상태·중계 가능 설정 → 성분 안의 쌍에 아직 보내지 않은 자기 센싱 칸
  enqueue(생성 시각 t).
* 마이크로스텝 경계 검출: ``CoordinatedEnv._execute_grid``의 루프는 각 마이크로스텝 시작에서 ``self._micro = micro``를
  대입한다. 이 클래스는 ``_micro``를 데이터 디스크립터(property)로 가려서 대입을 가로챈다. ``micro > 0``의 대입은
  직전 마이크로스텝의 끝이므로 그때 닫는다. 결정의 마지막 마이크로스텝은 다음 대입이 없으므로 ``_execute_grid``를
  감싼 래퍼가 루프가 끝난 직후 닫는다. 래퍼는 한 결정에서 닫은 수가 ``max_travel_per_decision``과 같은지 검사해,
  원본 루프의 구조가 바뀌면 조용히 틀리지 않고 즉시 오류를 낸다. 근거: 원본 루프(``coordination.py`` 439~512행)는
  ``break`` 없이 ``range(max_travel_per_decision)``을 모두 돌고, ``_micro`` 대입은 그 루프 첫 줄 한 곳뿐이다.
* 결정 시작·끝의 파생 상태 재계산, 관측·info 조회, 규칙 A의 재선택은 ``_share``를 부를 수 있지만 시계·전송·그늘
  난수를 바꾸지 않는다. ``_share``는 같은 (위치, 상태, 시각)이면 같은 성분을 돌려준다(멱등).

한계(주석으로 남김)
-------------------
* 마이크로스텝 안에서 로봇이 움직여도 전송이 보는 링크 상태는 다음 닫기까지 바뀌지 않는다(구간 시작 위상 고정).
  성분(KNN, 규칙, 고장 지식)은 ``_share``가 호출된 순간의 위치로 계산한다(원본과 같은 즉시 공유 I0).
* 결정 사이(행동 선택)에는 시간이 흐르지 않는다. 결정 시작의 고장 사건으로 상태가 바뀌어도 그 결정 첫 마이크로스텝
  끝까지 전송 링크 상태는 직전 닫기의 것이다.
* 전송 손실 난수는 트래픽에 따라 소비 순서가 달라 정책 사이에서 같은 물리 사건으로 짝지어지지 않는다. 그늘 난수는
  닫기 횟수와 쌍 순서로만 소비되므로 같은 에피소드 시드면 정책과 무관하게 같은 난수 열을 쓴다. [F1] 다만 그늘 값은
  이동 거리에 따라 그 난수를 섞는 비율이 달라지므로, 정책마다 로봇 경로가 다르면 그늘 값도 다르다(같은 경로면 같다).

이 클래스가 기대는 비공개 속성(원본·앞 물결 모듈의 구현 세부, 원본이 바뀌면 다시 확인해야 함)
--------------------------------------------------------------------------------------------
* ``CoordinatedEnv``: ``_micro``(property로 가림), ``_execute_grid``(감쌈), ``_groups_now``(재정의), ``coord``.
* ``ComponentMapEnv``: ``_share``(재정의), ``_transport_share``(재정의해 호출 금지), ``_ensure_transport``(재정의),
  ``_compute_derived``(감싸서 횟수만 셈), ``_init_beliefs``가 ``_transport``와 ``_transport_clock``을 초기화한다는 점,
  ``_own_log``, ``_sent_upto``, ``_msg_seq``, ``_transport``, ``_transport_clock``, ``_capability_table``,
  ``_prev_live``, ``_prev_status``, ``known_failed``, ``beliefs``, ``_belief_dirty``, ``_detects``, ``_comm_enabled``,
  ``_derived``, 모듈 상수 ``_CAP_EXPORT``, ``_CAP_ENDPOINT``.
* ``MultiAgentExplorationEnv``: ``_status_array``, ``step_count``, ``agent_positions``, ``gt_map``.
* ``RealisticTransport``: ``_drops``(결정별 단절 폐기 수를 metrics() 복사 없이 읽음), ``now``.
* ``LinkModel``: 같은 시각의 ``update``가 난수를 쓰지 않는다는 계약(모듈 docstring).
"""
from __future__ import annotations

import math
from dataclasses import asdict, replace
from typing import Any, Callable, Dict, List, Optional, Sequence, Union

import numpy as np

from sim2d import comm as _comm
from sim2d.component_maps import _CAP_ENDPOINT, _CAP_EXPORT
from sim2d.coordination import CoordinatedEnv, CoordinationConfig
from sim2d.faults import AgentStatus, FaultConfig

from .link_model import LinkModel, LinkState
from .link_profiles import LinkProfile, get_profile
from .share import (CALLBACK_PHASES, DEFAULT_SHARE, ShareContractError, check_share, make_policy, requires_raw_obs,
                    validate_options)
from .transport import ProtocolConfig, RealisticTransport, protocol_asdict

_ACTIVE = int(AgentStatus.ACTIVE)
_ACTUATOR_FAILED = int(AgentStatus.ACTUATOR_FAILED)
_SHUTDOWN = int(AgentStatus.SHUTDOWN)

INFORMATION_STRUCTURES = ("I0",)
DEFAULT_PROTOCOL = "e2e_message_arq"
DISTANCE_UNIT = "cells (euclidean displacement between consecutive micro-step cells); metres = cells * cell_size_m"
CLOCK_RULE = ("transport clock advances exactly micro_step_s at every micro-step end; _share, derived-state "
              "recomputation and observation/info queries never advance it")

ProfileSpec = Union[str, LinkProfile, Callable[[np.random.Generator], LinkProfile]]


def resolve_protocol(protocol: Union[None, str, ProtocolConfig]) -> ProtocolConfig:
    if protocol is None:
        return ProtocolConfig(DEFAULT_PROTOCOL)
    if isinstance(protocol, str):
        return ProtocolConfig(protocol)
    if isinstance(protocol, ProtocolConfig):
        return protocol
    raise TypeError(f"protocol must be a name or ProtocolConfig, got {type(protocol).__name__}")


def components_from_adjacency(adjacency: np.ndarray, alive: np.ndarray, status: np.ndarray) -> _comm.CommState:
    """``CommState`` with the conventions of ``sim2d.comm.comm_graph`` (components numbered by smallest member,
    -1 for non-nodes) built from a given boolean adjacency instead of the distance disc."""
    n = len(alive)
    adj = np.asarray(adjacency, dtype=bool) & alive[:, None] & alive[None, :]
    np.fill_diagonal(adj, False)
    comp = np.full(n, -1, dtype=np.int32)
    count = 0
    for s in range(n):
        if not alive[s] or comp[s] >= 0:
            continue
        comp[s] = count
        queue = [s]
        while queue:
            u = queue.pop()
            for v in np.flatnonzero(adj[u]):
                if comp[v] < 0:
                    comp[v] = count
                    queue.append(int(v))
        count += 1
    sizes = np.bincount(comp[comp >= 0], minlength=count).astype(np.int32)
    num_nodes = int(alive.sum())
    node_size = np.where(alive, sizes[np.maximum(comp, 0)] if count else 0, 0)
    return _comm.CommState(
        adjacency=adj, component_id=comp, num_components=int(count), sizes=sizes,
        largest_fraction=float(sizes.max()) / num_nodes if num_nodes and count else 0.0,
        isolated_ids=np.flatnonzero(alive & (node_size == 1)).astype(np.int32),
        relay_ids=np.flatnonzero(np.asarray(status) == _ACTUATOR_FAILED).astype(np.int32),
    )


def _masked_state(state: LinkState, keep: np.ndarray) -> LinkState:
    """Link state with every pair outside ``keep`` (bool[N]) cut (rate 0); the PER matrix stays symmetric."""
    mask = keep[:, None] & keep[None, :]
    rate = np.where(mask, state.rate_bps, 0.0)
    return LinkState(state.t_s, state.dist_m, state.n_walls, state.snr_db, rate, state.per_ref, rate > 0)


# ---------------------------------------------------------------------------------------------- [Gen.3.7] 계약 C1, C4 집행
#: 콜백 동안 막는 전송 제출 경로(공개 ``enqueue``와 내부 송신·ACK 생성). 콜백 동안에는 어떤 전송 제출도 정당하지 않다.
#: [Gen.3.7] S3: 자기 메시지 포기(``abandon``, 명세 10.2절)도 콜백 동안에는 정당하지 않다.
_CALLBACK_BLOCKED = ("enqueue", "_send", "_ack", "abandon")
_MISSING = object()


def _guarded_policy(policy: Any) -> bool:
    return bool(getattr(policy, "strict_callbacks", False) or getattr(policy, "enforce_capabilities", False))


def _transport_mark(transport: Any) -> tuple:
    """콜백 전후 비교용 전송 상태 지문(제출 장부 길이, 전송 ACK 순번, 사건 일련번호, 생성 바이트, [Gen.3.7 S3] 종단 확인 대기
    장부 길이, 재전송 소진 장부 길이, 포기 수). 막는 경로를 우회한 제출과 포기의 사후 검출용이다(1차 차단은 ``_PolicyPhase``가
    부작용 전에 한다). 콜백 동안 전송은 바뀌지 않으므로 기존 정책의 비교 결과는 같다."""
    drops = getattr(transport, "_drops", None) or {}
    return (len(transport._sizes), int(transport._ack_seq), int(getattr(transport, "_serial", 0)),
            int(getattr(transport, "_generated", 0)), len(getattr(transport, "_pending", ())),
            len(getattr(transport, "_unack_exhausted", ())), int(drops.get("abandoned", 0)))


def submission_allowed(caps: np.ndarray, message: Any) -> bool:
    """계약 C4의 공통 능력 규칙. 지도(``MAP_DELTA``)는 공급자(송신자)의 끝점과 내보내기, 수신자의 끝점. 그 밖의 정책 메시지
    (제어)는 양 끝점. 발행과 수신이 같은 규칙을 쓴다."""
    s, r = int(message.sender), int(message.receiver)
    if message.kind == _comm.MessageKind.MAP_DELTA:
        return bool(caps[s, _CAP_ENDPOINT] and caps[s, _CAP_EXPORT] and caps[r, _CAP_ENDPOINT])
    return bool(caps[s, _CAP_ENDPOINT] and caps[r, _CAP_ENDPOINT])


def map_representation_label(meta: Any, representation: Any, encoding: str) -> str:
    """[Gen.3.7] 지도 메시지 하나의 표현 이름(팔 식별자의 ``representation``과 같은 규칙): 메타가 없으면 규약 인코딩
    ('compact' 또는 'json'), ``COM3``면 표현 태그 0은 'compact', 그 밖은 'com3:<태그>'."""
    if meta is None:
        return str(encoding)
    tag = int(representation or 0)
    return "compact" if tag == 0 else f"com3:{tag}"


def _record_map_representation(env: Any, args: tuple, kwargs: Dict[str, Any]) -> None:
    meta = kwargs.get("meta", args[1] if len(args) > 1 else None)
    label = map_representation_label(meta, kwargs.get("representation", 0), str(env.protocol.encoding))
    record = env.__dict__.setdefault("_gen3_map_reprs", {})
    record[label] = record.get(label, 0) + 1


class _PolicyPhase:
    """기준선 정책 호출 한 번의 집행 범위(계약 C1, C4). 들어갈 때 ``env``에 단계 이름과 능력 표를 적고 전송 인스턴스의 제출
    경로를 덮는다. 나갈 때 덮기 전 속성(인스턴스 속성이면 그 값, 아니면 없음)으로 되돌린다.

    * ``enqueue`` 단계: 공개 ``enqueue``와 내부 ``_send``는 전송 ACK 종류를 거부하고, ``enforce_capabilities``면 공개
      ``enqueue``가 능력 규칙(:func:`submission_allowed`)을 어긴 제출을 거부한다. 내부 ``_ack``는 막는다. 거부는 전송에 아무것도
      넣기 전에 한다. 나갈 때 전송 ACK 순번(``_ack_seq``)이 바뀌었으면(막은 경로를 우회한 ACK 생성) 오류를 낸다. 이 단계의
      전송 내부 경로는 ACK를 만들지 않는다(ACK는 도착 처리 ``advance``에서만 생긴다. 기준선은 ``dds_reliable_like``와 쓰지
      않는다, ``levels.check_share_protocol``).
    * 콜백 단계(``CALLBACK_PHASES``): ``strict_callbacks``면 ``enqueue``, ``_send``, ``_ack``를 모두 막고, 나갈 때 전송 지문이
      바뀌었으면(막은 경로를 우회한 제출) 오류를 낸다.
    """

    def __init__(self, env: Any, phase: str, caps: np.ndarray) -> None:
        self.env, self.phase, self.caps = env, phase, caps
        self.policy = env._gen3_share
        self.transport = env._ensure_transport()
        self.saved: Dict[str, Any] = {}
        self.mark: Optional[tuple] = None
        self.ack_mark: Optional[int] = None

    def _install(self, name: str, fn: Callable) -> None:
        self.saved[name] = self.transport.__dict__.get(name, _MISSING)
        self.transport.__dict__[name] = fn

    def _blocked(self, name: str) -> Callable:
        phase, policy = self.phase, self.policy

        def refuse(*_args: Any, **_kwargs: Any):
            if phase == "enqueue":
                raise ShareContractError(f"share policy {policy.name!r} must not create transport ACKs "
                                         f"(transport.{name}, spec 4.3 and contract C1)")
            raise ShareContractError(f"share policy {policy.name!r} sent a message from {phase} (contract C1): "
                                     f"callbacks only record intents, enqueue sends them")
        return refuse

    def __enter__(self) -> "_PolicyPhase":
        env, policy, transport = self.env, self.policy, self.transport
        if self.phase == "enqueue":
            inner = transport.enqueue
            caps, enforce = self.caps, bool(getattr(policy, "enforce_capabilities", False))

            def checked(message: Any, *args: Any, **kwargs: Any):
                if message.kind == _comm.MessageKind.ACK:
                    raise ShareContractError(f"share policy {policy.name!r} must not create transport ACKs "
                                             "(spec 4.3 and contract C1)")
                if enforce and not submission_allowed(caps, message):
                    raise ShareContractError(
                        f"share policy {policy.name!r} sent {message.kind.name} {int(message.sender)}->"
                        f"{int(message.receiver)} without the capabilities (contract C4: map supplier endpoint and "
                        "export, map receiver endpoint, control both endpoints)")
                out = inner(message, *args, **kwargs)
                if message.kind == _comm.MessageKind.MAP_DELTA:      # [Gen.3.7] 실은 지도 표현 기록(C9 팔 대조)
                    _record_map_representation(env, args, kwargs)
                return out
            inner_send = transport._send

            def send_checked(message: Any, *args: Any, **kwargs: Any):
                if message.kind == _comm.MessageKind.ACK:
                    raise ShareContractError(f"share policy {policy.name!r} must not create transport ACKs "
                                             "(transport._send, spec 4.3 and contract C1)")
                return inner_send(message, *args, **kwargs)
            self._install("enqueue", checked)
            self._install("_send", send_checked)
            self._install("_ack", self._blocked("_ack"))
            self.ack_mark = int(transport._ack_seq)
        elif getattr(policy, "strict_callbacks", False):
            self.mark = _transport_mark(transport)
            for name in _CALLBACK_BLOCKED:
                self._install(name, self._blocked(name))
        env.__dict__["_gen3_share_phase"] = self.phase
        env.__dict__["_gen3_share_caps"] = self.caps
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        for name, value in self.saved.items():
            if value is _MISSING:
                self.transport.__dict__.pop(name, None)
            else:
                self.transport.__dict__[name] = value
        self.env.__dict__["_gen3_share_phase"] = None
        self.env.__dict__["_gen3_share_caps"] = None
        if exc_type is None and self.mark is not None and _transport_mark(self.transport) != self.mark:
            raise ShareContractError(f"share policy {self.policy.name!r} changed the transport from {self.phase} "
                                     "(contract C1): callbacks only record intents, enqueue sends them")
        if exc_type is None and self.ack_mark is not None and int(self.transport._ack_seq) != self.ack_mark:
            raise ShareContractError(f"share policy {self.policy.name!r} created a transport ACK from enqueue "
                                     "(spec 4.3 and contract C1)")
        return False


class Gen3Env(CoordinatedEnv):
    """See the module docstring.

    ``link_profile``: profile name (``sim2d_gen3.link_profiles``), a ``LinkProfile``, or a sampler
    ``f(rng) -> LinkProfile`` called once per episode with a generator derived from the reset seed.
    ``protocol``: ``ProtocolConfig`` or protocol name (default ``e2e_message_arq``, the original's message ARQ).
    ``micro_step_s``: seconds per micro-step; ``None`` takes the profile's ``micro_step_s``.
    ``coordination``: default rules off with the pointer loop. ``legacy_motion=True`` is refused (U2).
    ``link_seed_salt``: an integer mixed into the derived seeds (the harness passes a stable hash of the map id).
    """

    def __init__(self, *args: Any, link_profile: ProfileSpec = "legacy_equivalent",
                 protocol: Union[None, str, ProtocolConfig] = None, micro_step_s: Optional[float] = None,
                 coordination: Optional[CoordinationConfig] = None, link_seed_salt: int = 0,
                 information_structure: str = "I0", share_policy: str = DEFAULT_SHARE,
                 share_options: Optional[Dict[str, Any]] = None,
                 checkpoint_decisions: Optional[Sequence[int]] = None, raw_obs: bool = False,
                 **kwargs: Any) -> None:
        self.share_policy = check_share(share_policy)        # [Gen.3.6] 지도 변화분 공유 정책(sim2d_gen3.share)
        # [Gen.3.6] 정책 매개변수(기본값이면 비어 있음). [Gen.3.7] 정책 옵션 스키마로 정규화한 실제 적용 설정(감사 A-I1 B3:
        # 하니스, 조건, 행과 같은 정규화 경로 ``share.validate_options``. 값이 같으면 정책 동작도 같다)
        self.share_options = validate_options(self.share_policy, dict(share_options or {}))
        # [Gen.3.7] 선택 기록(명세 C11, 4.2절). 둘 다 기본 꺼짐이며 꺼져 있으면 아무것도 계산하지 않는다.
        cps = sorted({int(d) for d in (checkpoint_decisions or ())})
        if any(d < 1 for d in cps):
            raise ValueError("checkpoint_decisions must be positive decision numbers")
        self._gen3_checkpoint_at = tuple(cps)
        self._gen3_raw_obs = bool(raw_obs)
        # [Gen.3.7] 원시 관측을 자료원으로 쓰는 공유 설정(S-OBS, source=raw 계열)은 원시 관측 기록이 켜진 환경에서만 만든다
        if requires_raw_obs(self.share_policy, self.share_options) and not self._gen3_raw_obs:
            raise ValueError(f"share policy {self.share_policy!r} with {self.share_options} reads the raw observation log; "
                             "build Gen3Env(raw_obs=True) (spec 4.2, S-OBS)")
        if information_structure not in INFORMATION_STRUCTURES:
            raise NotImplementedError(f"information_structure {information_structure!r} is not implemented; "
                                      f"supported: {INFORMATION_STRUCTURES}")
        if kwargs.get("delivery_mode", "transport") != "transport":
            raise ValueError("Gen3Env always uses delivery_mode='transport'")
        if kwargs.get("transport_config") is not None:
            raise ValueError("Gen3Env replaces the transport: pass protocol/link_profile, not transport_config")
        kwargs["delivery_mode"] = "transport"
        comm_cfg = kwargs.get("comm_config")
        if comm_cfg is None:
            # Connectivity comes from the link model. A comm_config is still needed because the inherited code reads
            # comm_config.enabled (known_failed rules, mask filtering, info["comm"]); comm_range is never used here.
            kwargs["comm_config"] = _comm.CommConfig(enabled=True, comm_range=50.0)
        elif not comm_cfg.enabled:
            raise ValueError("Gen3Env needs comm_config.enabled=True (the team-map condition has no link model)")
        coord = coordination if coordination is not None else CoordinationConfig(goal_yield=False, passage_priority=False)
        if coord.legacy_motion:
            raise ValueError("Gen3Env uses the pointer loop for every condition (U2): legacy_motion must be False")
        if coord.tiebreak_only:
            raise ValueError("tiebreak_only is not part of the gen3 contrast")
        if not callable(link_profile) and not isinstance(link_profile, (str, LinkProfile)):
            raise TypeError("link_profile must be a name, a LinkProfile or a sampler")
        if isinstance(link_profile, str):
            get_profile(link_profile)            # fail early on an unknown name
        self._gen3_profile_spec = link_profile
        self.protocol = resolve_protocol(protocol)
        if micro_step_s is not None and (not math.isfinite(float(micro_step_s)) or float(micro_step_s) <= 0):
            raise ValueError("micro_step_s must be finite and positive")
        self._gen3_micro_step_override = None if micro_step_s is None else float(micro_step_s)
        self.link_seed_salt = int(link_seed_salt)
        self.information_structure = information_structure
        # [gen3 추가, 학습기 T] 에피소드별 덮어쓰기(reset(options={"gen2": {...}})). 덮어쓰기가 없으면 아무것도 안 바뀐다.
        self._gen3_map_drop_prob = 0.0
        self._gen3_map_drops = 0
        self._gen3_drop_rng: Optional[np.random.Generator] = None
        self._gen3_override_saved: Optional[tuple] = None
        # [S5 F1] 고장 일정 덮어쓰기의 별도 저장 칸: 처음 덮을 때의 (fault_config, 주입기). 위 세 키의 저장 튜플과 섞지 않는다.
        self._gen3_fault_saved: Optional[tuple] = None
        self._gen3_unseeded = 0
        self._gen3_in_decision = False
        self._gen3_reset_state(np.random.SeedSequence([0, self.link_seed_salt]))
        super().__init__(*args, coordination=coord, **kwargs)
        self._gen3_reset_state(np.random.SeedSequence([0, self.link_seed_salt]))

    # ------------------------------------------------------------------ episode state
    def _gen3_reset_state(self, seq: np.random.SeedSequence) -> None:
        profile_seq, link_seq, transport_seq = seq.spawn(3)
        spec = self._gen3_profile_spec
        if isinstance(spec, str):
            profile = get_profile(spec)
        elif isinstance(spec, LinkProfile):
            profile = spec
        else:
            profile = spec(np.random.default_rng(profile_seq))
            if not isinstance(profile, LinkProfile):
                raise TypeError("link_profile sampler must return a LinkProfile")
        self.link_profile = profile
        self.micro_step_s = (self._gen3_micro_step_override if self._gen3_micro_step_override is not None
                             else float(profile.micro_step_s))
        n = int(getattr(self, "num_agents", 0) or 0)
        self._gen3_link_seed = int(link_seq.generate_state(1)[0])
        self._gen3_transport_seed = int(transport_seq.generate_state(1)[0])
        self._gen3_link: Optional[LinkModel] = LinkModel(profile, n, seed=self._gen3_link_seed) if n else None
        self._gen3_opened = False
        self._gen3_micro_total = 0
        self._gen3_cache_key = None
        self._gen3_cache_state: Optional[LinkState] = None
        self._gen3_wire_state: Optional[LinkState] = None    # what the transport currently uses
        self._gen3_counts = {"share": 0, "derived": 0}
        self._gen3_prev_pos = None
        self._gen3_distance = np.zeros(n, dtype=np.float64)
        self._gen3_moves = np.zeros(n, dtype=np.int64)
        self._gen3_decisions = 0
        self._gen3_sum = {"components": 0.0, "connected_pairs": 0.0}
        self._gen3_mark = self._gen3_snapshot()
        self.gen3_episode_stats: Dict[str, Any] = {}
        # [gen3 추가] 지도 메시지 드롭 난수: 확률이 0이면 만들지 않는다(4번째 자식 시드라 위 세 시드는 그대로다).
        self._gen3_map_drops = 0
        self._gen3_share = make_policy(self.share_policy, n, **self.share_options)     # [Gen.3.6] 공유 정책 상태(에피소드마다 새로)
        self._gen3_last_map_rx = np.zeros(n, dtype=np.float64)   # [I1] 수신 측 마지막 새 지도 칸 반영 시각(초)
        # [Gen.3.7] 수용 장부(명세 4.3절): 전달된 지도 = merged + rejected + cap_blocked + 환경 드롭. 능력으로 막은 제어는 따로.
        self._gen3_accept = {"merged": 0, "rejected": 0, "rejected_bytes": 0, "cap_blocked": 0, "cap_blocked_bytes": 0,
                             "control_cap_blocked": 0, "control_cap_blocked_bytes": 0}
        self._gen3_checkpoints: Dict[str, Dict[str, Any]] = {}                  # [Gen.3.7] 시점 기록(C11)
        self._gen3_raw_seen: Optional[np.ndarray] = None                         # [Gen.3.7] 원시 관측(4.2절)
        self.raw_log: List[List[tuple]] = [[] for _ in range(n)]
        self._gen3_raw_ms = 0.0                                                  # [Gen.3.7] 원시 관측 계산 시간(ms)
        self._gen3_map_reprs: Dict[str, int] = {}                                # [Gen.3.7] 기준선이 실은 지도 표현(C9)
        p = float(self.__dict__.get("_gen3_map_drop_prob", 0.0))
        self._gen3_drop_rng = np.random.default_rng(seq.spawn(1)[0]) if p > 0 else None

    # ------------------------------------------------------------------ [gen3 추가] episode overrides
    #: [S5 F1] ``fault_schedule``: ``[(step, agent_index, kind), ...]``, 이 에피소드만 ``FaultConfig(enabled=True, schedule=...)``로
    #: 켠다(나머지 필드는 기본값). 앞의 세 키와 처리 경로·저장 칸이 따로다(:meth:`_gen3_apply_episode_override`).
    EPISODE_OVERRIDE_KEYS = ("link_profile", "protocol", "map_drop_prob", "fault_schedule")

    def _gen3_apply_episode_override(self, override: Optional[Dict[str, Any]]) -> None:
        """``reset(options={"gen2": {"link_profile": ..., "protocol": ..., "map_drop_prob": p, "fault_schedule": [...]}})``:
        this episode only.

        Without an override nothing changes. After an overridden episode the next reset without an override restores
        the values the environment had before the first override (constructor values unless changed by hand).

        [S5 F1] ``fault_schedule`` is handled first and apart from the three legacy keys. The legacy path fills a missing
        ``map_drop_prob`` with 0.0, so a fault-only override must not run through it as an (empty) override dict: the
        remainder after taking ``fault_schedule`` out is handled as "no legacy override" (which also restores an earlier
        legacy override, exactly as any reset without one does). The fault configuration and injector live in their own
        saved slot (``_gen3_fault_saved``, saved at the first fault override) and are restored on **every** reset whose
        override has no ``fault_schedule`` (none at all, or only other keys)."""
        if isinstance(override, dict) and "fault_schedule" in override:
            rest = {k: v for k, v in override.items() if k != "fault_schedule"}
            cfg = self._gen3_build_fault_override(override["fault_schedule"])    # 검증만, 상태는 바꾸지 않는다
            self._gen3_apply_legacy_override(rest or None)
            if cfg is None:                                                      # fault_schedule=None: 고장 덮어쓰기 없음
                self._gen3_restore_fault_slot()
            else:
                if self._gen3_fault_saved is None:
                    self._gen3_fault_saved = (self.fault_config, self._faults)
                self.set_fault_config(cfg)
            return
        self._gen3_apply_legacy_override(override)
        self._gen3_restore_fault_slot()

    def _gen3_restore_fault_slot(self) -> None:
        """[S5 F1] 처음 덮을 때 저장한 고장 설정과 주입기를 되돌린다(저장한 것이 없으면 아무 일도 없다)."""
        if self._gen3_fault_saved is not None:
            self.fault_config, self._faults = self._gen3_fault_saved
            self._gen3_fault_saved = None

    def _gen3_build_fault_override(self, schedule: Any) -> Optional[FaultConfig]:
        """[S5 F1] ``fault_schedule`` 값을 ``FaultConfig(enabled=True, schedule=schedule)``로 만든다(``None``이면 ``None``).
        항목 형식과 종류는 ``FaultConfig``가, 로봇 번호 범위는 여기서 검사한다(주입기를 만들기 전에 실패하도록)."""
        if schedule is None:
            return None
        if not isinstance(schedule, (list, tuple)):
            raise TypeError("fault_schedule must be a list of (step, agent_index, kind)")
        cfg = FaultConfig(enabled=True, schedule=list(schedule))
        for step, agent, _ in cfg.schedule:
            if agent >= self.num_agents:
                raise ValueError(f"fault_schedule entry at step {step} names agent index {agent}, "
                                 f"fleet has {self.num_agents}")
        return cfg

    def _gen3_apply_legacy_override(self, override: Optional[Dict[str, Any]]) -> None:
        """The original three-key override (unchanged body): ``link_profile``, ``protocol``, ``map_drop_prob``."""
        if override is None:
            if self._gen3_override_saved is not None:
                self._gen3_profile_spec, self.protocol, self._gen3_map_drop_prob = self._gen3_override_saved
                self._gen3_override_saved = None
            return
        if not isinstance(override, dict):
            raise TypeError("options['gen2'] must be a dict")
        unknown = sorted(set(override) - set(self.EPISODE_OVERRIDE_KEYS))
        if unknown:
            raise ValueError(f"unknown gen3 episode override keys {unknown}; allowed {self.EPISODE_OVERRIDE_KEYS}")
        if self._gen3_override_saved is None:
            self._gen3_override_saved = (self._gen3_profile_spec, self.protocol, self._gen3_map_drop_prob)
        base_profile, base_protocol, _ = self._gen3_override_saved
        profile = override.get("link_profile", base_profile)
        if not callable(profile) and not isinstance(profile, (str, LinkProfile)):
            raise TypeError("link_profile must be a name, a LinkProfile or a sampler")
        if isinstance(profile, str):
            get_profile(profile)
        protocol = resolve_protocol(override.get("protocol", base_protocol))
        p = float(override.get("map_drop_prob", 0.0))
        if not (math.isfinite(p) and 0.0 <= p < 1.0):
            raise ValueError("map_drop_prob must be in [0, 1)")
        self._gen3_profile_spec, self.protocol, self._gen3_map_drop_prob = profile, protocol, p

    def _gen3_snapshot(self) -> Dict[str, Any]:
        return {"share": self._gen3_counts["share"], "derived": self._gen3_counts["derived"],
                "micro": self._gen3_micro_total, "distance": self._gen3_distance.copy(),
                "moves": self._gen3_moves.copy(), "link_down": self._gen3_link_down()}

    def _gen3_link_down(self) -> int:
        tr = self._transport if hasattr(self, "_transport") else None
        return int(tr._drops["link_down"]) if tr is not None else 0

    @property
    def transport_clock_s(self) -> float:
        return float(self._gen3_micro_total) * self.micro_step_s

    # ------------------------------------------------------------------ [I1] 읽기 전용 공개 접근자
    @property
    def last_map_rx_s(self) -> np.ndarray:
        """float [N]: 로봇마다 다른 로봇이 보낸 지도 변화분이 **새 칸**을 믿음에 처음 넣은 마지막 전송 시계 시각(초).
        에피소드 시작은 0. 드롭된 메시지와 이미 아는 칸만 담은 메시지는 갱신하지 않는다. 사본을 돌려준다(M7b ``info_age``)."""
        return np.array(self.__dict__.get("_gen3_last_map_rx", np.zeros(self.num_agents)), dtype=np.float64, copy=True)

    @property
    def wire_state(self):
        """전송 계층이 지금 쓰는 링크 상태(``LinkState``: ``rate_bps`` 등). 읽기 전용으로 쓴다(M7b ``neighbors``, ``rate``)."""
        return self._gen3_wire_state

    @property
    def transport(self):
        """현재 에피소드의 ``RealisticTransport``(없으면 None). 읽기 전용 접근자(``queued_bytes`` 등)만 쓴다."""
        return self.__dict__.get("_transport")

    # ------------------------------------------------------------------ micro-step boundary detection
    @property
    def _micro(self) -> int:
        return self.__dict__.get("_gen3_micro_value", -1)

    @_micro.setter
    def _micro(self, value: int) -> None:
        # CoordinatedEnv._execute_grid assigns self._micro = micro at the top of every micro-step (and __init__ sets
        # -1). micro > 0 means micro-step (micro - 1) has just ended: close it.
        self.__dict__["_gen3_micro_value"] = value
        if value > 0 and self.__dict__.get("_gen3_in_decision", False):
            self._gen3_close_micro()

    def _execute_grid(self, paths: np.ndarray, path_len: np.ndarray, rewards: np.ndarray):
        before = self._gen3_micro_total
        self._gen3_in_decision = True
        try:
            out = super()._execute_grid(paths, path_len, rewards)
        finally:
            self._gen3_in_decision = False
        self._gen3_close_micro()                     # the last micro-step of the decision has no following assignment
        closed = self._gen3_micro_total - before
        if closed != self.max_travel_per_decision:
            raise RuntimeError(f"gen3 clock: closed {closed} micro-steps in one decision, expected "
                               f"{self.max_travel_per_decision}; the CoordinatedEnv loop changed")
        return out

    # ------------------------------------------------------------------ link state
    def _gen3_link_state(self, positions: np.ndarray, t_s: float) -> LinkState:
        pos = np.ascontiguousarray(np.asarray(positions, dtype=np.int64))
        key = (pos.tobytes(), float(t_s))
        if self._gen3_cache_key == key and self._gen3_cache_state is not None:
            return self._gen3_cache_state
        state = self._gen3_link.update(pos, self.gt_map, float(t_s))   # same t: geometry only, no random draw
        self._gen3_cache_key, self._gen3_cache_state = key, state
        return state

    def _gen3_set_wire(self, state: LinkState, status: np.ndarray) -> None:
        caps = self._capability_table()
        keep = caps[:, _CAP_ENDPOINT] & (np.asarray(status) != _SHUTDOWN)
        wire = _masked_state(state, keep)
        transport = self._ensure_transport()
        transport.set_link_state(wire)
        transport.forwarding_enabled = _comm.forward_mask(caps, self.num_agents)
        self._gen3_wire_state = wire

    def _gen3_enqueue(self, comm_state: _comm.CommState, t_s: float) -> None:
        """Hand the new map cells to the transport. [Gen.3.6] the pairing rule lives in ``sim2d_gen3.share``;
        ``all_pairs`` (default) is the original rule: every in-component ordered pair of radio endpoints, own-sensed
        cells not yet handed over. [gen3 변경] components come from the link, creation time is seconds.

        [Gen.3.7] 기준선 정책(``strict_callbacks`` 또는 ``enforce_capabilities``)은 ``_PolicyPhase('enqueue')`` 안에서 부른다:
        전송 ACK 생성과 능력 밖 제출을 부작용 전에 거부한다(C1, C4). 능력 표는 이 호출의 시작에서 한 번 읽는다(아래
        ``_gen3_apply_delivered``의 능력 시점 설명). 기존 정책은 이전과 같은 직접 호출이다."""
        policy = self._gen3_share
        if not _guarded_policy(policy):
            policy.enqueue(self, comm_state, float(t_s))
            return
        with _PolicyPhase(self, "enqueue", self._capability_table()):
            policy.enqueue(self, comm_state, float(t_s))

    def _gen3_policy_callback(self, phase: str, caps: np.ndarray, fn: Callable, *args: Any) -> Any:
        """[Gen.3.7] 기준선 정책 콜백 한 번(계약 C1). 콜백 동안 전송 제출을 부작용 전에 막는다."""
        with _PolicyPhase(self, phase, caps):
            return fn(self, *args)

    def _gen3_apply_delivered(self) -> None:
        """도착 반영. [Gen.3.7] 기준선 정책의 순서와 집행(계약 C1, C3, C4, 명세 4.3절 수용 장부):

        * 지도: 환경 드롭(``map_drop_prob``, 기본 0) → **수신 능력**(공급자 = 송신자의 끝점과 내보내기, 수신자의 끝점. 어기면
          ``cap_blocked``와 바이트를 수용 장부에 적고 믿음·정책 모두 건드리지 않음) → ``accept_map``(False면 ``rejected``) →
          믿음 병합(``merged``) → ``on_delivered``.
        * 제어(지도 아닌 종류): 양 끝점 능력(어기면 ``control_cap_blocked``) → ``on_other``.
        * 세 콜백 동안 전송 제출은 부작용 전에 막힌다(``ShareContractError``).

        **능력 시점(고정).** 능력 표는 이 반영의 시작에서 한 번 읽는다. 닫기 시각 t의 상태(이번 마이크로스텝의 이동과 결정 시작의
        고장이 반영된 상태)이며, 같은 닫기 안에서 뒤따르는 링크 갱신(``_gen3_set_wire``)과 발행(``_gen3_enqueue``)이 쓰는 표와
        같다(닫기 안에서는 상태가 바뀌지 않는다). 전송 진행(``transport.advance``)은 직전 닫기의 표로 만든 링크 상태를 쓴다.
        그래서 직전 링크로 도착했지만 지금 능력이 닫힌 끝점의 메시지는 수신에서 막혀 수용 장부에 남는다. 기존 정책은 이 집행
        없이 이전과 같다."""
        transport = self._ensure_transport()
        policy = self._gen3_share
        strict = bool(getattr(policy, "strict_callbacks", False))
        enforce = bool(getattr(policy, "enforce_capabilities", False))
        caps = self._capability_table() if (strict or enforce) else None
        accept = self.__dict__.get("_gen3_accept")
        for message in transport.apply_delivered():
            if message.kind != _comm.MessageKind.MAP_DELTA:
                if enforce and not submission_allowed(caps, message):      # [Gen.3.7] C4 수신: 제어 양 끝점
                    if accept is not None:
                        accept["control_cap_blocked"] = accept.get("control_cap_blocked", 0) + 1
                        accept["control_cap_blocked_bytes"] = accept.get("control_cap_blocked_bytes", 0) + int(
                            transport._sizes.get(transport._key(message), 0))
                    continue
                if strict:
                    self._gen3_policy_callback("on_other", caps, policy.on_other, message)
                else:
                    policy.on_other(self, message)   # [Gen.3.6] 요약 교환 정책만 쓴다(그 밖의 정책은 무시)
                continue
            if self._gen3_drop_rng is not None and self._gen3_drop_rng.random() < self._gen3_map_drop_prob:
                self._gen3_map_drops += 1           # [gen3 추가] 수신 측 지도 메시지 드롭(학습 분포용, 기본 0)
                continue
            if enforce and not submission_allowed(caps, message):          # [Gen.3.7] C4 수신: 지도 능력
                if accept is not None:
                    accept["cap_blocked"] = accept.get("cap_blocked", 0) + 1
                    accept["cap_blocked_bytes"] = accept.get("cap_blocked_bytes", 0) + int(
                        transport._sizes.get(transport._key(message), 0))
                continue
            ok = (self._gen3_policy_callback("accept_map", caps, policy.accept_map, message) if strict
                  else policy.accept_map(self, message))     # [Gen.3.7] 병합 전 수용 단계(C3). 기본 True
            if not ok:
                if accept is not None:
                    accept["rejected"] += 1
                    accept["rejected_bytes"] += int(transport._sizes.get(transport._key(message), 0))
                continue
            belief = self.beliefs[int(message.receiver)]
            new_cells = []
            for x, y, value in message.payload:
                if belief[y, x] == self.UNKNOWN:
                    belief[y, x] = value
                    self._belief_dirty = True
                    new_cells.append((x, y, value))
            if accept is not None:
                accept["merged"] += 1
            if strict:
                self._gen3_policy_callback("on_delivered", caps, policy.on_delivered, message, new_cells)
            else:
                policy.on_delivered(self, message, new_cells)   # [Gen.3.6] 공유 정책 기록(믿음에는 영향 없음)
            if new_cells:                                   # [I1] 읽기 전용 접근자 last_map_rx_s의 기록(동작 불변)
                self._gen3_last_map_rx[int(message.receiver)] = self.transport_clock_s
        transport.clear_delivered_meta()                    # [Gen.3.7] 메타의 유효 수명은 이 반영까지(C5)

    def _gen3_open(self, status: np.ndarray) -> None:
        """t = 0 of the episode: first link phase, wire state and the initial sweeps on the wire."""
        state = self._gen3_link_state(self.agent_positions, 0.0)
        self._gen3_set_wire(state, status)
        alive = np.asarray(status) != _SHUTDOWN
        if self._gen3_raw_obs:                              # [Gen.3.7] 원시 관측 초기화(t = 0 초기 센싱). 발행이 읽도록 먼저
            self._gen3_raw_update()
        self._gen3_enqueue(components_from_adjacency(state.adjacency, alive, status), 0.0)
        self._gen3_prev_pos = self.agent_positions.copy()
        self._gen3_opened = True

    # ------------------------------------------------------------------ [Gen.3.7] 원시 관측(명세 4.2절, S-OBS 전용)
    def observe_footprint(self, i: int) -> np.ndarray:
        """로봇 ``i``의 현재 위치에서 보이는 칸 전체 ``int[k, 2]``(x, y). 기존 센서와 같은 커널을 **모든 칸이 미지인 빈 배열**에
        적용한다. 믿음, 난수, 전송을 바꾸지 않는 순수 함수다."""
        from sim2d import kernels as _kernels
        empty = np.zeros_like(self.gt_map)
        pos = np.ascontiguousarray(np.asarray(self.agent_positions)[int(i):int(i) + 1])
        _offsets, cells = _kernels.batch_lidar_new_cells(pos, empty, self.gt_map, self.lidar_radius, self.lidar_rays)
        return np.asarray(cells[:, :2], dtype=np.int64)

    def _gen3_raw_update(self) -> None:
        """원시 관측 기록 갱신(4.2절). 열기와 닫기에서 **발행(``_gen3_enqueue``) 전에** 부른다: S-OBS 정책이 같은 마이크로스텝(t = 0
        초기 센싱 포함)의 원시 관측을 발행에 쓸 수 있다. 계산 시간은 ``raw_obs_ms``로 누적한다."""
        from time import perf_counter
        start = perf_counter()
        try:
            self._gen3_raw_scan()
        finally:
            self._gen3_raw_ms += (perf_counter() - start) * 1000.0

    def _gen3_raw_scan(self) -> None:
        from sim2d.component_maps import _CAP_SENSE
        n = self.num_agents
        if self._gen3_raw_seen is None:
            self._gen3_raw_seen = np.zeros((n, self.map_height, self.map_width), dtype=bool)
            self.raw_log = [[] for _ in range(n)]
        status = np.asarray(self._status_array())
        can_sense = self._capability_table()[:, _CAP_SENSE]
        for i in range(n):
            if not can_sense[i] or status[i] == _SHUTDOWN:
                continue
            cells = self.observe_footprint(i)
            if cells.shape[0] == 0:
                continue
            seen = self._gen3_raw_seen[i]
            fresh = ~seen[cells[:, 1], cells[:, 0]]
            if not fresh.any():
                continue
            new = np.unique(cells[fresh], axis=0)
            seen[new[:, 1], new[:, 0]] = True
            values = np.where(self.gt_map[new[:, 1], new[:, 0]] != self.OCCUPIED, self.FREE, self.OCCUPIED)
            self.raw_log[i].extend((int(x), int(y), int(v)) for (x, y), v in zip(new, values))

    def _gen3_close_micro(self) -> None:
        """End of one micro-step: the fixed order of the module docstring."""
        if not self._gen3_opened:
            raise RuntimeError("gen3 clock: a micro-step closed before the episode was opened")
        self._gen3_micro_total += 1
        t = self.transport_clock_s
        self._transport_clock = t                        # keep the inherited attribute consistent for readers
        pos = self.agent_positions
        step = np.hypot(*(pos.astype(np.float64) - self._gen3_prev_pos).T)
        self._gen3_distance += step
        self._gen3_moves += step > 0
        self._gen3_prev_pos = pos.copy()
        transport = self._ensure_transport()
        transport.advance(t)
        self._gen3_apply_delivered()
        status = np.asarray(self._status_array())
        state = self._gen3_link_state(pos, t)            # t increased: one AR(1) step of the shadowing
        self._gen3_set_wire(state, status)
        alive = status != _SHUTDOWN
        if self._gen3_raw_obs:                              # [Gen.3.7] 이 마이크로스텝의 센싱 뒤 위치에서 원시 관측(발행 전)
            self._gen3_raw_update()
        self._gen3_enqueue(components_from_adjacency(state.adjacency, alive, status), t)

    # ------------------------------------------------------------------ [Gen.3.7] 시점 기록(명세 C11)
    def _gen3_checkpoint_values(self, decision: int, carried: bool) -> Dict[str, Any]:
        from .metrics import robot_knowledge
        alive = np.asarray(self._status_array()) != _SHUTDOWN
        know = robot_knowledge(self.beliefs, self.gt_map, alive, free=int(self.FREE), occupied=int(self.OCCUPIED))
        tr = self.__dict__.get("_transport")
        sizes = tr._sizes if tr is not None else {}
        map_kind = int(_comm.MessageKind.MAP_DELTA)
        return {"decision": int(decision), "carried": bool(carried),
                "min_robot_knowledge": float(know.min()) if know.size else 0.0,
                "robot_knowledge": [float(k) for k in know],
                "app_bytes_generated": int(sum(sizes.values())),
                "control_app_bytes": int(sum(v for k, v in sizes.items() if int(k[2]) != map_kind)),
                "bytes_attempted": int(tr._attempted) if tr is not None else 0}

    # ------------------------------------------------------------------ overrides of the original
    def _ensure_transport(self) -> RealisticTransport:
        if self._transport is None:
            self._transport = RealisticTransport(self.num_agents, self.protocol, self.link_profile,
                                                 seed=self._gen3_transport_seed)
        return self._transport

    def _transport_share(self, comm_state, status) -> None:
        raise RuntimeError("Gen3Env never runs the original per-_share transport round (E1)")

    def _compute_derived(self, status: np.ndarray):
        self._gen3_counts["derived"] += 1
        return super()._compute_derived(status)

    def _share(self, positions: np.ndarray, status: np.ndarray):
        """ComponentMapEnv._share with the components taken from the link (I0). Never touches the transport or the
        clock. Body follows the original; changes are marked [gen3 변경]."""
        self._gen3_counts["share"] += 1
        status = np.asarray(status)
        # [gen3 변경] link adjacency at the current clock instead of comm_graph's distance disc
        state = self._gen3_link_state(positions, self.transport_clock_s)
        comm_state = components_from_adjacency(state.adjacency, status != _SHUTDOWN, status)
        comp = comm_state.component_id
        live = [np.flatnonzero(comp == c) for c in range(comm_state.num_components)]
        failed = np.flatnonzero(status != _ACTIVE)
        if failed.size:
            # unchanged: the three ways a robot learns where a failed robot stands (comm is always enabled here)
            for f in failed[self._prev_status[failed] == _ACTIVE]:
                cx, cy = int(positions[f, 0]), int(positions[f, 1])
                self.known_failed[f, cy, cx] = True
                for g in self._prev_live:
                    if (g == f).any():
                        self.known_failed[g, cy, cx] = True
            for g in live:
                for f in g[status[g] == _ACTUATOR_FAILED]:
                    self.known_failed[g, int(positions[f, 1]), int(positions[f, 0])] = True
            for i in np.flatnonzero(status != _SHUTDOWN):
                for f in failed:
                    if i != f and self._detects(positions, int(i), int(f)):
                        self.known_failed[i, int(positions[f, 1]), int(positions[f, 0])] = True
        for g in live:
            if g.size > 1:
                self.known_failed[g] = self.known_failed[g].any(axis=0)
        # [gen3 변경] no per-call transport round; the episode's t = 0 opening happens on the first call only
        if not self._gen3_opened:
            self._gen3_open(status)
        self._prev_live = live
        self._prev_status = np.array(status, dtype=np.int8, copy=True)
        return comm_state, live

    def _groups_now(self, pos: np.ndarray, status: np.ndarray):
        """CoordinatedEnv._groups_now with ``comp_wo`` (components without the ACTUATOR_FAILED relays, used only for
        the relay statistics) taken from the link adjacency. [gen3 변경] the original calls comm_graph here."""
        comm_state, live = self._share(pos, status)
        comp = np.full(self.num_agents, -1, dtype=np.int64)
        for gi, g in enumerate(live):
            comp[g] = gi
        bodies: List[set] = []
        for g in live:
            seen = set()
            for j in np.flatnonzero(comp != comp[g[0]]):
                if any(self._detects(pos, int(m), int(j)) for m in g if status[m] != _SHUTDOWN):
                    seen.add((int(pos[j, 0]), int(pos[j, 1])))
            bodies.append(seen)
        no_relay = np.array(status, dtype=np.int8, copy=True)
        no_relay[no_relay == _ACTUATOR_FAILED] = _SHUTDOWN
        state = self._gen3_link_state(pos, self.transport_clock_s)
        comp_wo = components_from_adjacency(state.adjacency, no_relay != _SHUTDOWN, no_relay).component_id
        return live, comp, bodies, comp_wo

    # ------------------------------------------------------------------ gym API
    def reset(self, seed: Optional[int] = None, options: Optional[dict] = None):
        if seed is None:
            base, self._gen3_unseeded = [1, self._gen3_unseeded], self._gen3_unseeded + 1
        else:
            base = [0, int(seed)]
        override = None
        if options and "gen2" in options:              # [gen3 추가] 에피소드별 덮어쓰기는 원본 reset에 넘기지 않는다
            override = options["gen2"]
            options = {k: v for k, v in options.items() if k != "gen2"} or None
        self._gen3_apply_episode_override(override)    # [gen3 추가] override None이고 이전 덮어쓰기도 없으면 아무 일 없음
        self._gen3_reset_state(np.random.SeedSequence(base + [self.link_seed_salt]))
        obs, info = super().reset(seed=seed, options=options)
        self._gen3_mark = self._gen3_snapshot()
        info["gen2"] = self._gen3_header()
        return obs, info

    def _gen3_header(self) -> Dict[str, Any]:
        return {"information_structure": self.information_structure, "link_profile": self.link_profile.name,
                "protocol": self.protocol.name, "encoding": self.protocol.encoding, "routing": self.protocol.routing,
                "micro_step_s": self.micro_step_s, "clock_s": self.transport_clock_s, "clock_rule": CLOCK_RULE,
                "distance_unit": DISTANCE_UNIT, "cell_size_m": float(self.link_profile.cell_size_m),
                "link_seed": self._gen3_link_seed, "transport_seed": self._gen3_transport_seed,
                "motion": "pointer loop (legacy_motion=False)",
                "map_drop_prob": float(self._gen3_map_drop_prob), "map_drops": int(self._gen3_map_drops),
                "rules": {"goal_yield": bool(self.coord.goal_yield), "passage_priority": bool(self.coord.passage_priority)}}

    def _gen3_link_summary(self) -> Dict[str, Any]:
        wire = self._gen3_wire_state
        if wire is None:
            return {"connected_pairs": 0, "components": 0, "mean_rate_bps": 0.0}
        upper = np.triu(wire.adjacency, 1)
        status = np.asarray(self._status_array())
        comps = components_from_adjacency(wire.adjacency, status != _SHUTDOWN, status)
        rates = wire.rate_bps[upper]
        return {"connected_pairs": int(upper.sum()), "components": int(comps.num_components),
                "mean_rate_bps": float(rates.mean()) if rates.size else 0.0,
                "mean_per_ref": float(wire.per_ref[upper].mean()) if rates.size else 0.0}

    def step(self, actions: Sequence[Any]):
        start = self._gen3_snapshot()
        outside = {k: start[k] - self._gen3_mark[k] for k in ("share", "derived")}
        obs, rewards, terminated, truncated, info = super().step(actions)
        end = self._gen3_snapshot()
        self._gen3_mark = end
        link = self._gen3_link_summary()
        self._gen3_decisions += 1
        if self._gen3_decisions in self._gen3_checkpoint_at:     # [Gen.3.7] 그 결정의 마이크로스텝이 모두 닫힌 뒤
            self._gen3_checkpoints[str(self._gen3_decisions)] = self._gen3_checkpoint_values(self._gen3_decisions, False)
        self._gen3_sum["components"] += link["components"]
        self._gen3_sum["connected_pairs"] += link["connected_pairs"]
        distance = end["distance"] - start["distance"]
        record = self._gen3_header()
        record.update({
            "decision": int(self.step_count),
            "share_calls": int(end["share"] - start["share"]),
            "derived_recomputes": int(end["derived"] - start["derived"]),
            "share_calls_between_steps": int(outside["share"]),
            "derived_recomputes_between_steps": int(outside["derived"]),
            "micro_steps": int(end["micro"] - start["micro"]),
            "link": dict(link, link_down_drops=int(end["link_down"] - start["link_down"])),
            "travel": {"distance_cells": distance.tolist(), "distance_cells_total": float(distance.sum()),
                       "moves": (end["moves"] - start["moves"]).tolist()},
        })
        record["share"] = self._gen3_share.stats.brief(self.share_policy)
        info["gen2"] = record
        if terminated or truncated:
            summary = self.gen3_summary()
            info["gen2_episode"] = summary
            self.gen3_episode_stats = summary
        return obs, rewards, terminated, truncated, info

    # ------------------------------------------------------------------ episode summary
    def discovery_counts(self) -> np.ndarray:
        """``int[H, W]``: how many robots discovered each cell with their own lidar (own-discovery logs). A cell a
        robot first learned through a message is not counted for it. Base of ``metrics.overlap_ratio``."""
        counts = np.zeros((self.map_height, self.map_width), dtype=np.int32)
        for log in self._own_log:
            if log:
                cells = np.unique(np.array([(y, x) for x, y, _ in log], dtype=np.int64), axis=0)
                counts[cells[:, 0], cells[:, 1]] += 1
        return counts

    def _gen3_share_summary(self, robot_knowledge: Callable) -> Dict[str, Any]:
        """[Gen.3.6] ``gen2.share``: 공유 정책 기록과 에피소드 끝의 지식 분포(가장 모르는 로봇의 지식 비율 등)."""
        out = self._gen3_share.stats.summary(self.share_policy)
        if self._gen3_share.options:
            out["options"] = dict(self._gen3_share.options)
        out.update(self._gen3_share.extra_summary())
        alive = np.asarray(self._status_array()) != _SHUTDOWN
        know = robot_knowledge(self.beliefs, self.gt_map, alive, free=int(self.FREE), occupied=int(self.OCCUPIED))
        out["min_robot_knowledge"] = float(know.min()) if know.size else 0.0
        out["mean_robot_knowledge"] = float(know.mean()) if know.size else 0.0
        return out

    def gen3_summary(self) -> Dict[str, Any]:
        from .metrics import overlap_ratio, robot_knowledge
        decisions = max(1, self._gen3_decisions)
        transport = self._transport.metrics() if self._transport is not None else {}
        keep = ("app_bytes_generated", "app_bytes_delivered", "app_bytes_dropped", "app_bytes_in_flight",
                "undelivered_bytes", "bytes_generated", "bytes_attempted", "bytes_received", "drop_reasons",
                "retry_count", "link_retry_count", "latency_mean_s", "latency_max_s", "contention_extra_s",
                "loss_trials", "loss_failures", "undelivered_backlog", "unacknowledged_backlog", "queued_bytes",
                "radio_active_ticks", "encoding", "time_unit")
        out = self._gen3_header()
        out.update({
            "decisions": int(self._gen3_decisions), "micro_steps": int(self._gen3_micro_total),
            "share_calls_total": int(self._gen3_counts["share"]),
            "derived_recomputes_total": int(self._gen3_counts["derived"]),
            "mean_components": self._gen3_sum["components"] / decisions,
            "mean_connected_pairs": self._gen3_sum["connected_pairs"] / decisions,
            "travel": {"distance_cells": self._gen3_distance.tolist(),
                       "distance_cells_total": float(self._gen3_distance.sum()),
                       "distance_m_total": float(self._gen3_distance.sum()) * float(self.link_profile.cell_size_m),
                       "moves": self._gen3_moves.tolist(), "moves_total": int(self._gen3_moves.sum())},
            "overlap_ratio": overlap_ratio(self.discovery_counts()),
            "share": self._gen3_share_summary(robot_knowledge),
            "transport": {k: transport[k] for k in keep if k in transport},
            "profile_provenance": dict(self.link_profile.provenance),
            "protocol_config": protocol_asdict(self.protocol),
        })
        if self._gen3_checkpoint_at:                        # [Gen.3.7] 선택 기록이 켜졌을 때만 키를 넣는다
            cps = dict(self._gen3_checkpoints)
            for d in self._gen3_checkpoint_at:
                if str(d) not in cps:                       # 그 결정 전에 끝난 에피소드: 마지막 값 유지
                    cps[str(d)] = self._gen3_checkpoint_values(d, True)
            out["checkpoints"] = cps
        if getattr(self._gen3_share, "report_accept", False):    # [Gen.3.7] 기준선 정책만 수용 장부를 보고
            out["share"]["accept"] = dict(self._gen3_accept)
        if self._gen3_raw_obs:                              # [Gen.3.7] 원시 관측을 켰을 때만(4.2절 raw_obs_ms)
            out["raw_obs"] = {"raw_obs_ms": float(self._gen3_raw_ms),
                              "cells": [len(log) for log in self.raw_log]}
        return out


# Gen.3.1: the class was called Gen2Env before the rename. Kept as an alias for the compatibility package.
Gen2Env = Gen3Env
