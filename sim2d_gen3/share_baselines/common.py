"""[Gen.3.7] 기준선 공유 정책의 공통 기반(명세 5절 C1~C11, 20절 스키마).

``BaselinePolicy`` 계약
----------------------
* C1 호출 순서: 정책은 에피소드마다 새로 만들어진다. 환경은 t = 0에 ``enqueue``를 한 번 부르고, 매 마이크로스텝 끝에 전송 진행 →
  도착 반영(수신 능력 → ``accept_map`` → 믿음 병합 → ``on_delivered``, 또는 ``on_other``) → 링크·능력 갱신 → ``enqueue`` 순서로
  부른다. **콜백은 메시지를 보내지 않는다.** 세 콜백(``accept_map``, ``on_delivered``, ``on_other``) 동안 환경이 전송 제출
  (``transport.enqueue``, 내부 송신과 ACK 생성)을 부작용 전에 막고 ``ShareContractError``(``RuntimeError`` 하위)를 낸다. 공통
  발행 도우미도 콜백 단계면 시퀀스 번호를 올리기 전에 같은 오류를 낸다. 응답, 확인, 요청은 의도만 기록하고 같은 마이크로스텝의
  ``enqueue``가 새 링크 상태로 보낸다. 생성 시각은 ``enqueue``의 ``t_s``. 정책은 ``MessageKind.ACK``(전송 ACK)를 만들 수 없다
  (``enqueue`` 단계에서도 거부).
* C3 병합 전 수용: ``accept_map(env, message)``가 False면 환경이 믿음에 넣지 않고 수용 장부에 거부로 센다.
* C4 능력과 경로: 지도 제공은 공급자(송신자)의 끝점 + 내보내기와 수신자의 끝점, 제어는 양 끝점 능력. 환경이 발행(``enqueue``
  동안의 모든 전송 제출)과 수신(도착 반영)에서 집행하고, 공통 도우미 ``_send_map``·``_send_control``도 부작용 전에 검사해 어기면
  ``ShareContractError``를 낸다. 정책은 보내기 전에 ``can_send_map``·``can_send_control``(또는 ``endpoint_export``)로 확인한다.
  능력 표는 닫기마다 한 번 읽은 같은 표다(``Gen3Env._gen3_apply_delivered`` 설명). 수신에서 막힌 지도는 수용 장부의
  ``cap_blocked``, 제어는 ``control_cap_blocked``에 남는다. 1홉 의미의 메시지는 ``direct=True``.
* C5 메타데이터: 업무 식별자는 ``pack_meta``로 만든 바이트를 ``_send_map(..., meta=...)``에 넘겨 ``COM3`` 꼬리로 싣고, 받는 쪽은
  ``env.transport.delivered_meta(key)``(이번 도착 반영 동안만 유효)를 ``unpack_meta``로 푼다. 다른 로봇의 정책 내부 사전을
  읽어 식별자를 얻으면 안 된다(자기 송신 장부는 읽어도 된다).
* C6 장부: 지도 메시지는 ``stats.sent``, 제어 메시지는 ``_send_control``이 ``pair_bytes``와 ``control_*``에 센다.
* 난수: ``robot_rng(env, const, i)``(로봇별, 전송 난수와 분리).
* C9 팔 선언: ``arm_traits(options)``가 유효 옵션에서 팔 식별자의 ``representation``(``COM3`` 표현 태그)과 ``direct``(정책의
  direct 사용 여부)를 돌려준다. 기본은 옵션 ``representation``(없으면 'compact')의 표현 태그와 클래스 속성 ``USES_DIRECT``다.
  지도를 보내지 않는 정책은 ``SENDS_MAPS = False``(표현 'none'). 선언과 다른 방식으로 보내는 정책은 이 메서드를 덮어쓴다.
  평가 하니스는 에피소드 뒤 direct 사용을 선언과 대조한다(``arm.check_arm_runtime``).
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

from ..share import CALLBACK_PHASES, SharePolicy, ShareContractError

#: 메타 태그(명세 20.1절). 형식 문자열은 태그 뒤 필드(큰 엔디언).
META_TAGS: Dict[str, Tuple[int, str]] = {
    "marble_diff": (1, "!BH"),          # 원출처 u8, 원순번 u16
    "mocha_payload": (2, "!HBBHH"),      # 거래 u16, RID u8, TID u8, 초 u16, 밀리초 u16
    "dcrdt_delta": (3, "!I"),            # n u32
    "dcrdt_full": (4, "!I"),             # n u32
    "shi_package": (5, "!BH"),           # 출처 u8, 번호 u16
    "shi_snapshot": (6, None),           # 가변: 출처 수 u8, 출처마다 [출처 u8, n u8, n x (시작 u16, 끝 u16)]
    "origin_runs": (7, None),            # [Gen.3.10] 가변: 구간 수 u8, 구간마다 (출처 u8, 칸 수 u16). transport.pack_origin_runs
}
_TAG_NAMES = {tag: name for name, (tag, _fmt) in META_TAGS.items()}


def pack_meta(kind: str, *values: int) -> bytes:
    tag, fmt = META_TAGS[kind]
    if fmt is None:
        raise ValueError(f"meta {kind!r} has a variable layout; build it with its own packer")
    return bytes([tag]) + struct.pack(fmt, *values)


def unpack_meta(meta: Optional[bytes]):
    """(이름, 값 튜플). 형식 오류나 모르는 태그면 (None, ())."""
    if not meta:
        return None, ()
    name = _TAG_NAMES.get(meta[0])
    if name is None:
        return None, ()
    fmt = META_TAGS[name][1]
    if fmt is None:
        return name, (bytes(meta[1:]),)
    try:
        return name, struct.unpack(fmt, bytes(meta[1:]))
    except struct.error:
        return None, ()


@dataclass(frozen=True)
class OptionSpec:
    """옵션 하나의 형과 범위(명세 C2). ``kind``: 'int', 'float', 'str', 'bool'."""
    kind: str
    default: Any
    choices: Optional[Tuple[Any, ...]] = None
    lo: Optional[float] = None
    hi: Optional[float] = None
    lo_open: bool = False

    def convert(self, policy: str, key: str, value: Any) -> Any:
        try:
            if self.kind == "bool":
                if isinstance(value, str):
                    if value.lower() not in ("true", "false", "1", "0"):
                        raise ValueError
                    out: Any = value.lower() in ("true", "1")
                elif isinstance(value, (bool, np.bool_)):
                    out = bool(value)
                else:
                    raise ValueError
            elif self.kind == "int":
                if isinstance(value, bool) or not float(value).is_integer():
                    raise ValueError
                out = int(float(value))
            elif self.kind == "float":
                if isinstance(value, bool):
                    raise ValueError
                out = float(value)
                if not np.isfinite(out):
                    raise ValueError
            elif self.kind == "str":
                if not isinstance(value, str):
                    raise ValueError
                out = value
            else:
                raise ValueError
        except (TypeError, ValueError):
            raise ValueError(f"option {key!r} of {policy!r} must be {self.kind}, got {value!r}") from None
        if self.choices is not None and out not in self.choices:
            raise ValueError(f"option {key!r} of {policy!r} must be one of {self.choices}, got {out!r}")
        if self.lo is not None and (out < self.lo or (self.lo_open and out == self.lo)):
            raise ValueError(f"option {key!r} of {policy!r} is below its range: {out!r}")
        if self.hi is not None and out > self.hi:
            raise ValueError(f"option {key!r} of {policy!r} is above its range: {out!r}")
        return out


def normalize_option_values(policy: str, schema: Dict[str, OptionSpec], options: Dict[str, Any]) -> Dict[str, Any]:
    """주어진 옵션만 형을 바꾸고 검사해 키 정렬 사전으로 돌려준다. 모르는 키는 ``ValueError``."""
    unknown = sorted(set(options) - set(schema))
    if unknown:
        raise ValueError(f"policy {policy!r} does not take options {unknown}; known: {sorted(schema)}")
    return {k: schema[k].convert(policy, k, options[k]) for k in sorted(options)}


def components_of(adjacency: np.ndarray) -> np.ndarray:
    """인접 행렬의 연결 성분 번호(이웃이 없는 노드도 자기 성분)."""
    n = len(adjacency)
    comp = np.full(n, -1, dtype=np.int64)
    label = 0
    for s in range(n):
        if comp[s] >= 0:
            continue
        comp[s] = label
        stack = [s]
        while stack:
            u = stack.pop()
            for v in np.flatnonzero(adjacency[u]):
                if comp[v] < 0:
                    comp[v] = label
                    stack.append(int(v))
        label += 1
    return comp


def robot_rng(env: Any, const: int, i: int) -> np.random.Generator:
    """로봇별 독립 생성기(에피소드 전송 시드에서 파생, 전송 난수와 분리)."""
    return np.random.default_rng([int(getattr(env, "_gen3_transport_seed", 0)), int(const), int(i)])


def canonical_cells(cells: Iterable[Sequence[int]]) -> List[List[int]]:
    """같은 (x, y)는 첫 항목만 남기고 (y, x) 오름차순으로 정렬한다(명세 4.2절)."""
    seen = {}
    for x, y, v in cells:
        key = (int(y), int(x))
        if key not in seen:
            seen[key] = int(v)
    return [[x, y, seen[(y, x)]] for (y, x) in sorted(seen)]


def canonical_cells_array(cells: np.ndarray) -> np.ndarray:
    """[Gen.3.8 v1.2] ``canonical_cells``의 정수 배열판. int64 (k, 3) 배열을 돌려주며 ``tolist()``가 ``canonical_cells``의
    결과와 같다(같은 (x, y)는 먼저 나온 값, (y, x) 오름차순). ``np.lexsort``는 안정 정렬이다."""
    a = np.asarray(cells)
    if a.size == 0:
        return np.zeros((0, 3), dtype=np.int64)
    if not np.issubdtype(a.dtype, np.integer):
        raise ValueError("canonical_cells_array needs integer cells")
    a = a.reshape(-1, 3).astype(np.int64, copy=False)
    s = a[np.lexsort((a[:, 0], a[:, 1]))]
    keep = np.ones(len(s), dtype=bool)
    keep[1:] = (s[1:, 0] != s[:-1, 0]) | (s[1:, 1] != s[:-1, 1])
    return s[keep]


class BaselinePolicy(SharePolicy):
    """기준선 정책의 공통 부모. 계약은 모듈 설명을 본다."""

    strict_callbacks = True
    report_accept = True
    enforce_capabilities = True
    IMPLEMENTED = True
    #: 옵션 스키마(이름 -> OptionSpec). 하위 클래스가 덮어쓴다.
    OPTION_SCHEMA: Dict[str, OptionSpec] = {}
    #: 제어 메시지 JSON의 방법 태그("b" 필드, 명세 20.2절).
    METHOD_TAG = ""
    #: 로봇별 난수 파생 상수.
    RNG_CONST = 0
    #: [Gen.3.7] 팔 선언(명세 C9): 1홉 의미의 메시지에 direct를 쓰는가, 지도 메시지를 보내는가.
    USES_DIRECT = True
    SENDS_MAPS = True
    #: 옵션 ``representation``의 이름 -> ``COM3`` 표현 태그(``transport.COM3_REPR_*``).
    REPRESENTATION_TAGS: Dict[str, int] = {"compact": 0, "shi_r": 1, "raster_zlib": 2}

    def __init__(self, num_agents: int, **options: Any) -> None:
        super().__init__(num_agents)
        given = normalize_option_values(type(self).__name__, self.OPTION_SCHEMA, options)
        self.options = dict(given)                           # 기록에는 바꾼 옵션만(기본값은 넣지 않는다)
        self.opt = {k: spec.default for k, spec in self.OPTION_SCHEMA.items()}
        self.opt.update(given)
        self.control_messages = 0
        self.control_bytes = 0

    @classmethod
    def requires_raw_obs(cls, options: Dict[str, Any]) -> bool:
        """[Gen.3.7] 유효 옵션이 지역 자료원으로 원시 관측 기록(``env.raw_log``, 명세 4.2절 S-OBS)을 고르는가. 기본 규칙: 옵션
        ``source``의 값이 'raw'로 시작(MARBLE형·MOCHA형 'raw', Shi형 'raw_log'). ``Gen3Env``는 이 경우 ``raw_obs=True``를
        요구하고 평가 하니스는 원시 관측 기록을 켠다. 다른 규칙의 정책은 덮어쓴다."""
        opt = {k: spec.default for k, spec in cls.OPTION_SCHEMA.items()}
        opt.update(options or {})
        return str(opt.get("source", "")).startswith("raw")

    @classmethod
    def arm_traits(cls, options: Dict[str, Any]) -> Dict[str, Any]:
        """[Gen.3.7] 유효 옵션(정규화, 준 옵션만)에서 팔 식별자의 ``representation``과 ``direct``(모듈 설명 C9)."""
        if not cls.SENDS_MAPS:
            return {"representation": "none", "direct": bool(cls.USES_DIRECT)}
        opt = {k: spec.default for k, spec in cls.OPTION_SCHEMA.items()}
        opt.update(options or {})
        name = str(opt.get("representation", "compact"))
        if name not in cls.REPRESENTATION_TAGS:
            raise ValueError(f"unknown COM3 representation {name!r} of {cls.__name__}; known {sorted(cls.REPRESENTATION_TAGS)}")
        tag = int(cls.REPRESENTATION_TAGS[name])
        return {"representation": "compact" if tag == 0 else f"com3:{tag}", "direct": bool(cls.USES_DIRECT)}

    # ------------------------------------------------------------------ 환경 접근
    @staticmethod
    def capabilities(env: Any) -> np.ndarray:
        """``bool[N, 5]`` 능력 표. 환경의 정책 단계 안이면 그 단계가 읽어 둔 표(능력 시점 고정), 밖이면 지금 표."""
        caps = getattr(env, "__dict__", {}).get("_gen3_share_caps")
        return env._capability_table() if caps is None else caps

    @classmethod
    def endpoint_export(cls, env: Any) -> Tuple[np.ndarray, np.ndarray]:
        from sim2d.component_maps import _CAP_ENDPOINT, _CAP_EXPORT
        caps = cls.capabilities(env)
        return caps[:, _CAP_ENDPOINT], caps[:, _CAP_EXPORT]

    @classmethod
    def can_send_map(cls, env: Any, i: int, j: int) -> bool:
        """C4: 공급자 i의 끝점과 내보내기, 수신자 j의 끝점."""
        endpoint, export = cls.endpoint_export(env)
        return bool(endpoint[int(i)] and export[int(i)] and endpoint[int(j)])

    @classmethod
    def can_send_control(cls, env: Any, i: int, j: int) -> bool:
        """C4: 제어 메시지의 양 끝점."""
        endpoint, _export = cls.endpoint_export(env)
        return bool(endpoint[int(i)] and endpoint[int(j)])

    def _check_send(self, env: Any, what: str, allowed: bool, i: int, j: int) -> None:
        """공통 발행 도우미의 사전 검사(부작용 전): 콜백 단계 금지(C1), 능력(C4)."""
        phase = getattr(env, "__dict__", {}).get("_gen3_share_phase")
        if phase in CALLBACK_PHASES:
            raise ShareContractError(f"share policy {self.name!r} sent a message from {phase} (contract C1): "
                                     "callbacks only record intents, enqueue sends them")
        if not allowed:
            raise ShareContractError(f"share policy {self.name!r} sent a {what} message {int(i)}->{int(j)} without the "
                                     "capabilities (contract C4); check can_send_map/can_send_control first")

    @staticmethod
    def neighbors(env: Any, i: int, endpoint: np.ndarray) -> np.ndarray:
        nb = np.flatnonzero(np.asarray(env.wire_state.adjacency[i], dtype=bool) & endpoint)
        return nb[nb != i]

    @staticmethod
    def require_compact(env: Any) -> None:
        if env.protocol.encoding != "compact":
            raise ValueError("baseline share policies need the compact encoding (COM3 map metadata, spec 5 C5)")

    # ------------------------------------------------------------------발행
    def _send_map(self, env: Any, i: int, j: int, cells: Iterable[Sequence[int]], t_s: float,
                  meta: Optional[bytes], direct: bool = True):
        """지도 메시지(칸은 중복 제거 후 (y, x) 정렬). 전송 키를 돌려준다. 콜백 단계이거나 C4 능력(공급자 i의 끝점과
        내보내기, 수신자 j의 끝점)이 없으면 아무것도 바꾸기 전에 ``ShareContractError``.
        [Gen.3.8 v1.2] ``cells``가 정수 배열이면 같은 칸 목록을 배열로 정리해 전송 계층의 배열 부호화 경로로 보낸다(바이트는
        목록 경로와 같다). ``dds_reliable_like``는 이력 재생에서 칸 목록을 읽으므로 목록으로 바꿔 넘긴다."""
        from sim2d import comm as _comm
        self._check_send(env, "map", self.can_send_map(env, i, j), i, j)
        transport = env._ensure_transport()
        if isinstance(cells, np.ndarray):
            payload = canonical_cells_array(cells)
            if getattr(transport, "_dds", False):
                payload = payload.tolist()
        else:
            payload = canonical_cells(cells)
        env._msg_seq += 1
        message = _comm.Message(_comm.MessageKind.MAP_DELTA, int(i), int(i), int(j), env._msg_seq, float(t_s), payload)
        transport.enqueue(message, direct=direct, meta=meta, release_payload=True)   # 전송 계층 사본의 칸 목록은 비운다(메모리)
        self.stats.sent(transport, message, len(payload))
        return transport._key(message)

    def _send_control(self, env: Any, i: int, j: int, payload: Dict[str, Any], t_s: float, direct: bool = True):
        """정책 제어 메시지(``PLAN`` 종류, JSON). 전송 키를 돌려준다. 콜백 단계이거나 C4 능력(양 끝점)이 없으면 아무것도
        바꾸기 전에 ``ShareContractError``."""
        from sim2d import comm as _comm
        self._check_send(env, "control", self.can_send_control(env, i, j), i, j)
        transport = env._ensure_transport()
        env._msg_seq += 1
        message = _comm.Message(_comm.MessageKind.PLAN, int(i), int(i), int(j), env._msg_seq, float(t_s), payload)
        transport.enqueue(message, direct=direct)
        key = transport._key(message)
        size = int(transport._sizes.get(key, 0))
        self.control_messages += 1
        self.control_bytes += size
        self.stats.pair_bytes[(int(i), int(j))] = self.stats.pair_bytes.get((int(i), int(j)), 0) + size
        return key

    # ------------------------------------------------------------------ 기록
    def method_summary(self) -> Dict[str, Any]:
        """하위 클래스의 고유 기록."""
        return {}

    def extra_summary(self) -> Dict[str, Any]:
        out = {"control_messages": int(self.control_messages), "control_bytes": int(self.control_bytes)}
        out.update(self.method_summary())
        return out
