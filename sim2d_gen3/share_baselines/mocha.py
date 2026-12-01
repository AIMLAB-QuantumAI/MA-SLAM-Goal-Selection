"""[Gen.3.7] MOCHA형 기준선(Cladera 외, ICRA 2024, arXiv:2309.15975v1, 명세 7절 MP1~MP14, 7.4절 세션 상태표).

원문 대응(명세 7.1절 MO 항목)
---------------------------
* 저장소(MO2, MO4): 로봇마다 키-값 DB ``db[r][(RID, TID)] = (헤더, 칸 목록, 길이)``. 헤더는 RID u8, TID u8, 초 u16, 밀리초 u16
  = 6 B(MO1). 자기 주제의 판은 자기 직접 발견 기록(``_own_log``) 중 그 주제 칸 전부이며(MP2), 받은 판은 통째로 저장하고
  다시 내보낸다(저장 후 전달, MO2).
* 주제(MP1): ``topic`` = 'full'(지도 전체 1주제), 'tile32', 'tile16'. 타일 수 = ceil(H/B) x ceil(W/B)이고 8비트 TID라 256개를
  넘으면 거부한다(160 x 240에서 B 하한 13, ``tile_count``).
* 삽입(MP3): ``insert_s``(T_ins)마다(t = 0 포함) 바뀐 주제만 새 판을 만든다. 같은 내용과 빈 판은 만들지 않는다. 마지막 삽입 뒤에
  남은 자기 칸 수는 ``uninserted_own_cells``로 적는다.
* 동기 세션(MO5~MO7, MO15, 그림 4): 클라이언트가 ``hl?``(목록 요청) → 서버가 목록 ``hl``(헤더 6 B 묶음 base64, MP12) → 클라이언트가
  같은 (RID, TID) 안에서만 더 새 판을 골라(MO12, MP6) 하나씩 ``rq``(헤더 요청) → 서버가 지도 메시지(``MAP_DELTA``, 메타 꼬리 태그 2
  mocha_payload: 거래, RID, TID, 초, 밀리초) → 수용과 DB 커밋 → 다음 ``rq`` 또는 ``end`` → 서버 ``endack``. 제어 메시지는 ``PLAN``
  JSON ``{"b":"mo","t":...,"x":거래}``(20.2절). 요청 순서는 정적 주제 우선순위(지도 타일은 같음) → RID 공정 순회(클라이언트의
  세션마다 시작 RID를 하나씩 이동) → TID 오름차순. 자기 RID는 요청하지 않으므로 요청 수는 목록 헤더 수에서 자기 주제 수를 뺀 값
  이하다(MO8).
* 거래 번호(MP8): 쌍 (c, s)마다 1부터 세는 u16(65535 다음 1). 서버 고정판 키 = (c, s, 거래).
* 서버 고정판(MP13, MO9): 목록을 보낼 때 그 목록의 모든 판을 고정한다(자기 판은 덧붙이기만 하는 칸 목록의 길이로, 받은 판은 그
  목록 그대로 고정되므로 복사하지 않는다). 해제: (a) ``end``를 받아 ``endack``를 보낼 때, (b) 같은 (c, s)의 새 거래 ``hl?``,
  (c) 그 거래 메시지를 마지막으로 받은 뒤 T_pin = T_wait(목록) + T_wait(최대 페이로드) 동안 무활동. 해제된 거래나 모르는 거래의
  요청, 고정되지 않은 헤더 요청, 더 새 거래가 이미 온 쌍의 오래된 ``hl?``에는 ``abort``로 답한다. 내보내기 능력이 없는 서버는
  빈 목록을 보내고, 목록 뒤에 내보내기 능력을 잃으면 헤더 요청에 ``abort``로 답한다(C4).
* 수용(MP14, C3): ``accept_map``은 메타의 (클라이언트 = 수신자, 서버 = 송신자, 거래, 헤더)가 클라이언트의 활성 세션과 지금
  기다리는 헤더와 같을 때만 True다. 메타 없는 지도, 끝나거나 중단된 거래, 다른 헤더는 거부한다(수용 장부). 민감도 S-LATE
  (``late=True``)는 자기 RID가 아니고 DB보다 새 판인 늦은 페이로드도 받아 저장한다(진행 중 세션의 상태는 바꾸지 않는다).
* 범위(MP10): 1홉 이웃끼리만, 모든 세션 메시지는 ``direct=True``(재전송과 전송 ACK 포함, C4). 직접 간선 = 인접 행렬 x 두 끝점 능력.

트리거와 대기열(MP4, MP5)
------------------------
* 쌍 (c, s)의 첫 예정 반복 시각 = 직접 간선이 생긴 시각 + ceil(T_sync x u(c, s)), u = frac((16c + s) x 0.6180339887498949)
  (``first_repeat_offset``). **명세대로 이 첫 예정 반복과 즉시 접촉 트리거를 한 대기 항목으로 합친다**: 간선이 생기면 즉시 항목
  하나를 넣고 첫 예정 반복은 따로 넣지 않는다(시각은 ``first_repeat_due``에 기록만 한다).
* 한 쌍의 대기 항목은 대기열이나 활성 세션에 최대 하나다. 실제 시작 뒤에는 실제 시작 + T_sync 전에 그 쌍의 항목을 넣지 않는다.
  그래서 매 호출에서 직접 간선이 있고 그 쌍의 항목이 없으며 (시작한 적이 없거나 t ≥ 직전 실제 시작 + T_sync)이면 항목을 넣는다.
  새 간선이면 접촉 트리거, 아니면 반복으로 센다(간선이 T_sync 안에 다시 생기면 ``contact_deferred``로 세고 반복 시각에 넣는다).
* 대기열은 클라이언트마다 (들어온 시각, 서버 번호) 순 FIFO. 시작 전에 직접 간선이 사라진 항목은 버린다(``queued_sessions_dropped``).
  활성 클라이언트 세션은 로봇마다 하나, 서버 세션은 제한 없음.

클라이언트 세션 상태표(7.4절)
---------------------------
T_wait(x) = T_poll + T_retx + 8 x S_max(x) / r_floor + 1초. T_poll = 5초, T_retx = e2e·fsr ACK 시간 초과, ``tcp_like`` 초기 RTO
(전송 재시도 간격이 없는 ``unreliable``, ``hop_arq_only``는 0, 비교 행에 없는 ``dds_reliable_like``는 하트비트 주기로 둔 우리 선택),
S_max(목록) = 75 + 8 x 16 x (주제 수)(팀이 16대를 넘으면 그 수), S_max(페이로드) = 49 + 12 + 2.5 x (그 주제의 칸 수), S_max(제어) = 89.
r_floor = (프로필 속도표의 0보다 큰 최솟값) x ``mac_efficiency``(4.1절). 같은 마이크로스텝에서는 (1) 유효 응답 수용,
(2) 직접 간선 복귀와 단절 시계, (3) 소진과 기한 순서로 처리한다. 단절이 시작되면 기한 시계를 멈추고, 간선이 o ≤ T_poll 안에
돌아오면 기한을 단절 중 흐른 시간(기한을 정한 뒤의 몫)만큼 늘리며, o > T_poll이면 ``long_outage``로 중단한다. 유실된 요청과
응답은 각각 발행한 쪽 전송 계층의 재전송으로만 이어간다(서버는 응답을 다시 만들지 않는다). 중단 사유는 ``server_abort``,
``exhausted``(자기가 그 상태에서 보낸 메시지의 재전송 소진), ``long_outage``, ``deadline``. 중단된 세션은 다음 트리거에 목록부터
다시 시작한다.

enqueue 순서: (1) 삽입 → (2) 서버: 받은 요청을 도착 순으로 처리, 무활동 고정판 해제 → (3) 클라이언트: 응답 사건, 단절 시계,
소진·기한 → (4) 트리거, 사라진 간선의 대기 항목 제거, 대기열 머리 시작. 콜백은 사건만 기록한다(C1). 받은 판의 DB 커밋은
수용된 지도의 ``on_delivered``에서 한다(믿음 병합 직후, 원문 "성공 뒤 커밋").

옵션(OPTION_SCHEMA, 격자 키는 ``scripts/gen3/tune_select.py`` ``GRID_KEYS``): ``topic``, ``sync_s``(T_sync), ``insert_s``(T_ins).
민감도와 진단: ``late``(S-LATE, 7.2절 MP14), ``deadline``('spec' 7.4절 식 / 'fixed_poll' 11.6절 원문 시간값 진단: 모든 대기 기한과
T_poll을 5초 고정, 직렬화 항 없음), ``source``('own' 기본 / 'raw' 13.1절 S-OBS-O: 원시 관측 기록 ``env.raw_log``, 환경을
``raw_obs=True``로 만들어야 한다), ``representation``(아래 S-REP-MO). 민감도·진단 옵션은 조정 격자에 넣지 않는다(11.4절).

표현 민감도 S-REP-MO(13.1절, 7.2절 MP9, 9.6절 해석 3): ``representation='raster_zlib'``이면 서버의 페이로드 지도 메시지만 COM3
표현 태그 2(``transport`` ``COM3_REPR_RASTER_ZLIB``)로 싣는다. 칸 구역 = [x0 u16, y0 u16, x1 u16, y1 u16] [압축 길이 u32] [zlib 수준
1]이고, 상자는 판 칸 목록의 AABB(한 타일 판의 칸이라 타일 안, 지도 전체 주제면 지도 안)이며 상자 안 칸을 행 우선(y 바깥, x
안쪽)으로 훑은 3부호(자유 00, 점유 01, 미지 10, 목록에 없는 칸은 미지)다. 명세는 "타일 안 행 우선"과 부호, 압축 수준을 정하고
상자 범위를 타일 전체로 정하지 않으며, 20.1절 칸 구역이 상자 좌표를 싣는 배치라서 칸 목록의 AABB로 둔다(해독 칸 목록은 타일
전체 래스터와 같고 바이트만 같거나 작다). 해독은 자유와 점유 칸만 돌려주므로 미지 부호는 병합에 들어가지 않는다. 제어 메시지
(목록, 요청, 종료)는 그대로 JSON이다. 공통 ``_send_map``에 표현 인자가 없어 Shi형과 같이 ``transport.enqueue``를 직접 부른다.
기한의 S_max(페이로드)는 compact 기준 식을 그대로 쓴다(래스터는 칸당 2비트 이하라 보수적이다). 해석은 9.6절 3번대로 "조밀
래스터 + zlib의 MOCHA형"으로만 하고 LZ4 효과로 부르지 않는다.

재현하지 않는 것: LZ4(MO3)와 RSSI 문턱 트리거(MO13), 원문 시뮬레이션 링크(MO17)(7.5절).
"""
from __future__ import annotations

import base64
import binascii
import math
import struct
from collections import deque
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .common import BaselinePolicy, OptionSpec, canonical_cells, pack_meta, unpack_meta

_EPS = 1e-9
GOLDEN = 0.6180339887498949
T_POLL_S = 5.0
TID_LIMIT = 256                        # 8비트 TID(MO1)
N_SOURCES = 16                         # 팀 크기(S_max(목록)의 16)
LIST_FIXED_BYTES = 75
CONTROL_MAX_BYTES = 89
PAYLOAD_FIXED_BYTES = 49 + 12
TX_MAX = 65535
HEADER = struct.Struct("!BBHH")        # RID, TID, 초, 밀리초(MO1)
TOPIC_BLOCK = {"full": None, "tile32": 32, "tile16": 16}
#: 페이로드 지도 메시지의 COM3 표현 태그(20.1절): compact(주 비교) 또는 조밀 래스터 + zlib 수준 1(민감도 S-REP-MO).
REPRESENTATION_TAG = {"compact": 0, "raster_zlib": 2}
IDLE, WAIT_LIST, WAIT_PAYLOAD, WAIT_ENDACK = "IDLE", "WAIT_LIST", "WAIT_PAYLOAD", "WAIT_ENDACK"
ABORT_REASONS = ("server_abort", "exhausted", "long_outage", "deadline")
_CLIENT_KINDS = ("hl", "endack", "abort")
_SERVER_KINDS = ("hl?", "rq", "end")


def tile_grid(block: Optional[int], height: int, width: int) -> Tuple[int, int]:
    """(타일 행 수, 열 수). 지도 전체 주제는 (1, 1). 타일 수가 8비트 TID 한도(256)를 넘으면 ``ValueError``(MP1)."""
    if block is None:
        return 1, 1
    block = int(block)
    if block < 1:
        raise ValueError("tile size must be positive")
    rows, cols = -(-int(height) // block), -(-int(width) // block)
    if rows * cols > TID_LIMIT:
        raise ValueError(f"tile size {block} gives {rows * cols} topics on {height} x {width}; an 8-bit TID allows {TID_LIMIT}")
    return rows, cols


def tile_count(block: Optional[int], height: int = 160, width: int = 240) -> int:
    """주제 수 = ceil(H/B) x ceil(W/B)(두 축 올림의 곱)."""
    rows, cols = tile_grid(block, height, width)
    return rows * cols


def phase_fraction(c: int, s: int) -> float:
    """u(c, s) = frac((16c + s) x 0.6180339887498949)(MP4)."""
    return math.modf((16 * int(c) + int(s)) * GOLDEN)[0]


def first_repeat_offset(c: int, s: int, sync_s: float) -> int:
    """첫 예정 반복의 간선 생성 뒤 오프셋 ceil(T_sync x u)초(1초 호출로 올림)."""
    return int(math.ceil(float(sync_s) * phase_fraction(c, s)))


def tx_newer(x: int, last: int) -> bool:
    """u16 거래 번호(1..65535, 65535 다음 1)의 순환 비교: x가 last보다 나중이면 True."""
    d = (int(x) - int(last)) % TX_MAX
    return 1 <= d < TX_MAX // 2


def pack_headers(headers) -> bytes:
    return b"".join(HEADER.pack(*h) for h in headers)


def unpack_headers(blob: bytes) -> List[Tuple[int, int, int, int]]:
    if len(blob) % HEADER.size:
        raise ValueError("header list length is not a multiple of 6")
    return [HEADER.unpack_from(blob, k) for k in range(0, len(blob), HEADER.size)]


def _b64(blob: bytes) -> str:
    return base64.b64encode(blob).decode("ascii")


def _unb64(text: Any) -> bytes:
    if not isinstance(text, str):
        raise ValueError("missing z field")
    try:
        return base64.b64decode(text.encode("ascii"), validate=True)
    except (binascii.Error, UnicodeEncodeError):
        raise ValueError("bad base64") from None


class _Session:
    """클라이언트 세션 하나(7.4절)."""
    __slots__ = ("server", "tx", "state", "deadline", "d_set", "outage_start", "want", "todo", "last_key", "started",
                 "rid0")

    def __init__(self, server: int, tx: int, started: float, rid0: int = 0) -> None:
        self.server, self.tx, self.started, self.rid0 = int(server), int(tx), float(started), int(rid0)
        self.state = WAIT_LIST
        self.deadline = self.d_set = float(started)
        self.outage_start: Optional[float] = None
        self.want: Optional[Tuple[int, int, int, int]] = None
        self.todo: deque = deque()
        self.last_key = None


class MochaPolicy(BaselinePolicy):
    IMPLEMENTED = True
    METHOD_TAG = "mo"
    OPTION_SCHEMA = {
        "topic": OptionSpec("str", "full", choices=tuple(TOPIC_BLOCK)),
        "sync_s": OptionSpec("float", 20.0, lo=0.0, lo_open=True),
        "insert_s": OptionSpec("float", 1.0, lo=0.0, lo_open=True),
        "late": OptionSpec("bool", False),
        "deadline": OptionSpec("str", "spec", choices=("spec", "fixed_poll")),
        "source": OptionSpec("str", "own", choices=("own", "raw")),
        "representation": OptionSpec("str", "compact", choices=tuple(REPRESENTATION_TAG)),
    }

    def __init__(self, num_agents: int, **options: Any) -> None:
        super().__init__(num_agents, **options)
        n = self.n
        self.block = TOPIC_BLOCK[self.opt["topic"]]
        self.repr_tag = REPRESENTATION_TAG[self.opt["representation"]]
        tile_grid(self.block, 160, 240)                                  # 조정 지도 크기에서 TID 한도 검사(MP1)
        self.sync_s = float(self.opt["sync_s"])
        self.insert_s = float(self.opt["insert_s"])
        self.geom: Optional[Tuple[int, int, int, int]] = None           # (H, W, 행, 열)
        self.r_floor = self.t_retx = self._t_pin = None
        self.db: List[Dict[Tuple[int, int], tuple]] = [{} for _ in range(n)]
        self.own_cells: List[Dict[int, List[tuple]]] = [{} for _ in range(n)]
        self.own_ptr = [0] * n
        self.ins_slot = [-1] * n
        self._logs = None
        self.active: List[Optional[_Session]] = [None] * n
        self.queue: List[deque] = [deque() for _ in range(n)]
        self.queued_pairs = set()
        self.last_start: Dict[Tuple[int, int], float] = {}
        self.tx_last: Dict[Tuple[int, int], int] = {}
        self.rid_start = [0] * n
        self.prev_edge: Optional[np.ndarray] = None
        self.first_repeat_due: Dict[Tuple[int, int], float] = {}
        self.pins: Dict[Tuple[int, int, int], dict] = {}
        self.srv_last_tx: Dict[Tuple[int, int], int] = {}
        self.srv_events: List[tuple] = []
        self.cli_events: List[tuple] = []
        self.session_log: List[Tuple[float, int, int, int]] = []         # (시작 시각, 클라이언트, 서버, 거래)
        self.counts = {k: 0 for k in (
            "sessions_started", "sessions_completed", "contact_triggers", "repeat_triggers", "contact_deferred",
            "queued_sessions_dropped", "lists_received", "headers_listed", "headers_wanted", "header_requests",
            "payloads_accepted", "late_payloads_accepted", "rejected_no_meta", "rejected_stale_tx", "rejected_other_header",
            "stale_responses", "malformed", "outages", "outages_resumed", "sends_blocked", "versions_inserted",
            "lists_sent", "list_headers_sent", "list_b64_bytes", "list_binary_bytes", "payloads_served", "endacks_sent",
            "aborts_sent", "stale_list_requests", "bad_requests", "replies_dropped", "pins_created",
            "pins_released_end", "pins_released_new_tx", "pins_expired")}
        self.aborts = {r: 0 for r in ABORT_REASONS}
        self.store_cells = 0
        self.peak = {"pins": 0, "db_versions": 0, "store_cells": 0}

    # ------------------------------------------------------------------ 기하와 시간
    def _setup(self, env: Any) -> None:
        if self.geom is not None:
            return
        h, w = (int(v) for v in np.asarray(env.beliefs).shape[1:3])
        rows, cols = tile_grid(self.block, h, w)
        self.geom = (h, w, rows, cols)
        profile = getattr(env, "link_profile", None) or env.profile
        rates = [float(r) for _t, r in profile.rate_table if float(r) > 0]
        self.r_floor = min(rates) * float(profile.mac_efficiency)
        proto = env.protocol
        if proto.name in ("e2e_message_arq", "fragment_selective_repeat"):
            self.t_retx = float(proto.ack_timeout_s)
        elif proto.name == "tcp_like":
            self.t_retx = float(proto.tcp_initial_rto_s)
        elif proto.name == "dds_reliable_like":
            self.t_retx = float(proto.heartbeat_s)
        else:
            self.t_retx = 0.0
        if self.opt["source"] == "raw" and not getattr(env, "_gen3_raw_obs", False):
            raise ValueError("mocha_pull source='raw' (S-OBS-O) needs an environment built with raw_obs=True")

    def topic_of(self, x: int, y: int) -> int:
        if self.block is None:
            return 0
        return (int(y) // self.block) * self.geom[3] + int(x) // self.block

    def topic_cells(self, tid: int) -> int:
        h, w, _rows, cols = self.geom
        if self.block is None:
            return h * w
        r, c = divmod(int(tid), cols)
        return min(self.block, h - r * self.block) * min(self.block, w - c * self.block)

    def n_topics(self) -> int:
        return self.geom[2] * self.geom[3]

    def t_wait(self, nbytes: float) -> float:
        """7.4절 T_wait(x). ``deadline='fixed_poll'``(11.6절 진단)이면 T_poll 고정."""
        if self.opt["deadline"] == "fixed_poll":
            return T_POLL_S
        return T_POLL_S + self.t_retx + 8.0 * float(nbytes) / self.r_floor + 1.0

    def s_list(self) -> float:
        return LIST_FIXED_BYTES + 8 * max(N_SOURCES, self.n) * self.n_topics()

    def s_payload(self, tid: int) -> float:
        return PAYLOAD_FIXED_BYTES + 2.5 * self.topic_cells(tid)

    def t_pin(self) -> float:
        """T_pin = T_wait(목록) + T_wait(최대 페이로드)(MP13)."""
        biggest = max(self.topic_cells(tid) for tid in range(self.n_topics()))
        return self.t_wait(self.s_list()) + self.t_wait(PAYLOAD_FIXED_BYTES + 2.5 * biggest)

    # ------------------------------------------------------------------ DB
    def _newer(self, r: int, hdr: Tuple[int, int, int, int]) -> bool:
        mine = self.db[r].get((hdr[0], hdr[1]))
        return mine is None or (hdr[2], hdr[3]) > (mine[0][2], mine[0][3])

    def store_version(self, r: int, hdr: Tuple[int, int, int, int], cells: List[Any], length: Optional[int] = None) -> bool:
        """판 하나를 로봇 ``r``의 DB에 넣는다(같은 (RID, TID)의 더 새 판일 때만). 넣었으면 True."""
        hdr = tuple(int(v) for v in hdr)
        if not self._newer(r, hdr):
            return False
        old = self.db[r].get((hdr[0], hdr[1]))
        length = len(cells) if length is None else int(length)
        self.store_cells += length - (old[2] if old else 0)
        self.db[r][(hdr[0], hdr[1])] = (hdr, cells, length)
        return True

    def _insert(self, env: Any, t_s: float) -> None:
        """MP3: T_ins마다 바뀐 자기 주제만 새 판(내용이 같거나 빈 판은 만들지 않음)."""
        logs = env.raw_log if self.opt["source"] == "raw" else env._own_log
        self._logs = logs
        slot = int(math.floor((t_s + _EPS) / self.insert_s))
        sec = int(math.floor(t_s + _EPS))
        ms = int(round((t_s - sec) * 1000.0)) % 1000
        if sec > 0xFFFF:
            raise ValueError("MOCHA header seconds exceed 16 bits")
        for r in range(self.n):
            if slot <= self.ins_slot[r]:
                continue
            self.ins_slot[r] = slot
            log = logs[r]
            if len(log) <= self.own_ptr[r]:
                continue
            changed = set()
            own = self.own_cells[r]
            for x, y, v in log[self.own_ptr[r]:]:
                tid = self.topic_of(x, y)
                own.setdefault(tid, []).append((int(x), int(y), int(v)))
                changed.add(tid)
            self.own_ptr[r] = len(log)
            for tid in sorted(changed):
                if self.store_version(r, (r, tid, sec, ms), own[tid], len(own[tid])):
                    self.counts["versions_inserted"] += 1

    # ------------------------------------------------------------------ 콜백(사건만 기록, C1)
    def accept_map(self, env: Any, message: Any) -> bool:
        transport = env._ensure_transport()
        kind, vals = unpack_meta(transport.delivered_meta(transport._key(message)))
        if kind != "mocha_payload":
            self.counts["rejected_no_meta"] += 1
            return False
        c, s = int(message.receiver), int(message.sender)
        x, rid, tid, sec, ms = (int(v) for v in vals)
        hdr = (rid, tid, sec, ms)
        sess = self.active[c]
        if sess is not None and sess.server == s and sess.tx == x and sess.state == WAIT_PAYLOAD and sess.want == hdr:
            return True
        if self.opt["late"] and rid != c and self.geom is not None and 0 <= tid < self.n_topics() and self._newer(c, hdr):
            return True                                                  # S-LATE
        if sess is None or sess.server != s or sess.tx != x:
            self.counts["rejected_stale_tx"] += 1
        else:
            self.counts["rejected_other_header"] += 1
        return False

    def on_delivered(self, env: Any, message: Any, added: List[Tuple[int, int, int]]) -> None:
        super().on_delivered(env, message, added)
        transport = env._ensure_transport()
        kind, vals = unpack_meta(transport.delivered_meta(transport._key(message)))
        if kind != "mocha_payload":
            return
        c, s = int(message.receiver), int(message.sender)
        x, rid, tid, sec, ms = (int(v) for v in vals)
        hdr = (rid, tid, sec, ms)
        self.store_version(c, hdr, message.payload)                      # 성공 뒤 DB 커밋(MO7)
        sess = self.active[c]
        if sess is not None and sess.server == s and sess.tx == x and sess.state == WAIT_PAYLOAD and sess.want == hdr:
            self.counts["payloads_accepted"] += 1
            self.cli_events.append((c, s, "payload", x, hdr))
        else:
            self.counts["late_payloads_accepted"] += 1

    def on_other(self, env: Any, message: Any) -> None:
        p = message.payload
        if not (isinstance(p, dict) and p.get("b") == self.METHOD_TAG):
            return
        kind, x = p.get("t"), p.get("x")
        if not isinstance(x, int) or isinstance(x, bool) or not 1 <= x <= TX_MAX:
            self.counts["malformed"] += 1
            return
        r, o = int(message.receiver), int(message.sender)
        if kind in _SERVER_KINDS:
            self.srv_events.append((r, o, kind, x, p.get("z")))
        elif kind in _CLIENT_KINDS:
            self.cli_events.append((r, o, kind, x, p.get("z")))
        else:
            self.counts["malformed"] += 1

    # ------------------------------------------------------------------ 발행 도우미
    def _control(self, env: Any, i: int, j: int, kind: str, x: int, t_s: float, z: Optional[str] = None):
        payload: Dict[str, Any] = {"b": self.METHOD_TAG, "t": kind, "x": int(x)}
        if z is not None:
            payload["z"] = z
        return self._send_control(env, i, j, payload, t_s, direct=True)

    def release_pins(self, c: int, s: int, keep: Optional[int] = None, reason: str = "new_tx") -> int:
        """쌍 (c, s)의 고정판을 해제한다(``keep`` 거래는 남김). 해제 수를 돌려준다."""
        gone = [k for k in self.pins if k[0] == c and k[1] == s and k[2] != keep]
        for k in gone:
            del self.pins[k]
        self.counts[f"pins_released_{reason}"] += len(gone)
        return len(gone)

    # ------------------------------------------------------------------ (2) 서버
    def _serve(self, env: Any, t_s: float, endpoint: np.ndarray, export: np.ndarray) -> None:
        events, self.srv_events = self.srv_events, []
        for s, c, kind, x, z in events:
            if not (endpoint[s] and endpoint[c]):
                self.counts["replies_dropped"] += 1
                continue
            key = (c, s, x)
            if kind == "hl?":
                last = self.srv_last_tx.get((c, s))
                if last is not None and not tx_newer(x, last):
                    self.counts["stale_list_requests"] += 1
                    self._abort_reply(env, s, c, x, t_s)
                    continue
                self.release_pins(c, s, keep=None, reason="new_tx")
                self.srv_last_tx[(c, s)] = x
                versions = dict(self.db[s]) if export[s] else {}
                self.pins[key] = {"v": versions, "t": float(t_s)}
                self.counts["pins_created"] += 1
                blob = pack_headers(versions[k][0] for k in sorted(versions))
                text = _b64(blob)
                self._control(env, s, c, "hl", x, t_s, z=text)
                self.counts["lists_sent"] += 1
                self.counts["list_headers_sent"] += len(versions)
                self.counts["list_b64_bytes"] += len(text)
                self.counts["list_binary_bytes"] += len(blob)
            elif kind == "rq":
                pin = self.pins.get(key)
                if pin is None:
                    self._abort_reply(env, s, c, x, t_s)
                    continue
                pin["t"] = float(t_s)
                try:
                    blob = _unb64(z)
                    if len(blob) != HEADER.size:
                        raise ValueError("header request must carry one header")
                    hdr = HEADER.unpack(blob)
                except (ValueError, struct.error):
                    self.counts["malformed"] += 1
                    self._abort_reply(env, s, c, x, t_s)
                    continue
                entry = pin["v"].get((hdr[0], hdr[1]))
                if entry is None or entry[0] != hdr or not export[s]:
                    self.counts["bad_requests"] += 1
                    self._abort_reply(env, s, c, x, t_s)
                    continue
                self._send_payload(env, s, c, entry[1][:entry[2]], t_s, pack_meta("mocha_payload", x, *hdr))
                self.counts["payloads_served"] += 1
            else:                                                        # end
                if self.pins.pop(key, None) is None:
                    self._abort_reply(env, s, c, x, t_s)
                    continue
                self._control(env, s, c, "endack", x, t_s)
                self.counts["endacks_sent"] += 1
                self.counts["pins_released_end"] += 1
        if self.pins:                                                    # (c) 무활동 해제
            if self._t_pin is None:
                self._t_pin = self.t_pin()
            limit = self._t_pin
            for key in [k for k, pin in self.pins.items() if t_s - pin["t"] > limit + _EPS]:
                del self.pins[key]
                self.counts["pins_expired"] += 1

    def _send_payload(self, env: Any, s: int, c: int, cells: List[Any], t_s: float, meta: bytes) -> None:
        """판 하나를 지도 메시지로 보낸다(direct). compact는 공통 ``_send_map`` 그대로(기존 바이트). S-REP-MO는 공통 도우미에
        표현 인자가 없어 Shi형과 같이 ``transport.enqueue(..., representation=2)``를 직접 부른다. C4 능력(서버 끝점과 내보내기,
        클라이언트 끝점)은 호출 전에 ``_serve``가 같은 능력 표로 걸렀다."""
        if self.repr_tag == 0:
            self._send_map(env, s, c, cells, t_s, meta, direct=True)
            return
        from sim2d import comm as _comm
        transport = env._ensure_transport()
        payload = canonical_cells(cells)
        env._msg_seq += 1
        message = _comm.Message(_comm.MessageKind.MAP_DELTA, int(s), int(s), int(c), env._msg_seq, float(t_s), payload)
        transport.enqueue(message, direct=True, meta=meta, representation=self.repr_tag)
        self.stats.sent(transport, message, len(payload))

    def _abort_reply(self, env: Any, s: int, c: int, x: int, t_s: float) -> None:
        self._control(env, s, c, "abort", x, t_s)
        self.counts["aborts_sent"] += 1

    # ------------------------------------------------------------------ (3) 클라이언트
    def _abort(self, c: int, reason: str) -> None:
        self.active[c] = None
        self.aborts[reason] += 1

    def _set_deadline(self, sess: _Session, t_s: float, nbytes: float) -> None:
        sess.deadline = float(t_s) + self.t_wait(nbytes)
        sess.d_set = float(t_s)

    def _client_send(self, env: Any, c: int, sess: _Session, kind: str, t_s: float, endpoint: np.ndarray,
                     z: Optional[str] = None) -> None:
        if endpoint[c] and endpoint[sess.server]:                       # C4: 제어 메시지의 양 끝점
            sess.last_key = self._control(env, c, sess.server, kind, sess.tx, t_s, z=z)
        else:
            sess.last_key = None
            self.counts["sends_blocked"] += 1

    def _advance(self, env: Any, c: int, sess: _Session, t_s: float, endpoint: np.ndarray) -> None:
        """다음 헤더 요청(아직 DB보다 새 판만) 또는 종료."""
        while sess.todo and not self._newer(c, sess.todo[0]):
            sess.todo.popleft()
        if sess.todo:
            hdr = sess.todo.popleft()
            sess.state, sess.want = WAIT_PAYLOAD, hdr
            self._client_send(env, c, sess, "rq", t_s, endpoint, z=_b64(HEADER.pack(*hdr)))
            self.counts["header_requests"] += 1
            self._set_deadline(sess, t_s, self.s_payload(hdr[1]))
        else:
            sess.state, sess.want = WAIT_ENDACK, None
            self._client_send(env, c, sess, "end", t_s, endpoint)
            self._set_deadline(sess, t_s, CONTROL_MAX_BYTES)

    def _client_events(self, env: Any, t_s: float, endpoint: np.ndarray) -> None:
        events, self.cli_events = self.cli_events, []
        for c, s, kind, x, data in events:
            sess = self.active[c]
            if sess is None or sess.server != s or sess.tx != x:
                self.counts["stale_responses"] += 1
                continue
            if kind == "hl":
                if sess.state != WAIT_LIST:
                    self.counts["stale_responses"] += 1
                    continue
                try:
                    headers = unpack_headers(_unb64(data))
                except ValueError:
                    self.counts["malformed"] += 1
                    continue
                self.counts["lists_received"] += 1
                self.counts["headers_listed"] += len(headers)
                want = [h for h in headers if h[0] != c and self._newer(c, h)]
                want.sort(key=lambda h: ((h[0] - sess.rid0) % max(self.n, 1), h[1]))   # RID 공정 순회 → TID 오름차순
                sess.todo = deque(want)
                self.counts["headers_wanted"] += len(want)
                self._advance(env, c, sess, t_s, endpoint)
            elif kind == "payload":
                if sess.state != WAIT_PAYLOAD or sess.want != data:
                    self.counts["stale_responses"] += 1
                    continue
                self._advance(env, c, sess, t_s, endpoint)
            elif kind == "endack":
                if sess.state != WAIT_ENDACK:
                    self.counts["stale_responses"] += 1
                    continue
                self.active[c] = None
                self.counts["sessions_completed"] += 1
            else:                                                        # abort
                self._abort(c, "server_abort")

    def _client_clocks(self, env: Any, t_s: float, adj: np.ndarray) -> None:
        transport = env._ensure_transport()
        for c in range(self.n):
            sess = self.active[c]
            if sess is None:
                continue
            present = bool(adj[c, sess.server])
            if sess.outage_start is not None:                            # (2) 복귀와 단절 시계
                o = t_s - sess.outage_start
                if o > T_POLL_S + _EPS:
                    self._abort(c, "long_outage")
                    continue
                if present:
                    sess.deadline += t_s - max(sess.outage_start, sess.d_set)
                    sess.outage_start = None
                    self.counts["outages_resumed"] += 1
            elif not present:
                sess.outage_start = float(t_s)
                self.counts["outages"] += 1
            if sess.last_key is not None and transport.message_state(sess.last_key) == "exhausted":   # (3)
                self._abort(c, "exhausted")
                continue
            if sess.outage_start is None and t_s > sess.deadline + _EPS:
                self._abort(c, "deadline")

    # ------------------------------------------------------------------ (4) 트리거와 시작
    def _triggers(self, t_s: float, adj: np.ndarray) -> None:
        prev = self.prev_edge
        for c in range(self.n):
            busy = self.active[c].server if self.active[c] is not None else -1
            for s in np.flatnonzero(adj[c]):
                s = int(s)
                new_edge = prev is None or not prev[c, s]
                if new_edge:                                             # 첫 예정 반복은 즉시 트리거에 합침(기록만)
                    self.first_repeat_due[(c, s)] = float(t_s) + first_repeat_offset(c, s, self.sync_s)
                if (c, s) in self.queued_pairs or busy == s:
                    continue
                last = self.last_start.get((c, s))
                if last is not None and t_s + _EPS < last + self.sync_s:
                    if new_edge:
                        self.counts["contact_deferred"] += 1
                    continue
                self.queue[c].append((float(t_s), s))
                self.queued_pairs.add((c, s))
                self.counts["contact_triggers" if new_edge else "repeat_triggers"] += 1

    def _start_sessions(self, env: Any, t_s: float, adj: np.ndarray, endpoint: np.ndarray) -> None:
        for c in range(self.n):
            q = self.queue[c]
            if q and not all(adj[c, s] for _t, s in q):                  # 시작 전에 간선이 사라진 항목은 버림(MP5)
                keep = deque()
                for item in q:
                    if adj[c, item[1]]:
                        keep.append(item)
                    else:
                        self.queued_pairs.discard((c, item[1]))
                        self.counts["queued_sessions_dropped"] += 1
                self.queue[c] = q = keep
            if self.active[c] is not None or not q:
                continue
            _t, s = q.popleft()
            self.queued_pairs.discard((c, s))
            tx = self.tx_last.get((c, s), 0) % TX_MAX + 1
            self.tx_last[(c, s)] = tx
            sess = _Session(s, tx, t_s, rid0=self.rid_start[c])
            self.rid_start[c] = (self.rid_start[c] + 1) % max(self.n, 1)
            self.active[c] = sess
            self.last_start[(c, s)] = float(t_s)
            self.session_log.append((float(t_s), c, s, tx))
            self.counts["sessions_started"] += 1
            self._client_send(env, c, sess, "hl?", t_s, endpoint)
            self._set_deadline(sess, t_s, self.s_list())

    # ------------------------------------------------------------------ 진입점
    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        self.require_compact(env)
        self._setup(env)
        endpoint, export = self.endpoint_export(env)
        adj = np.asarray(env.wire_state.adjacency, dtype=bool) & endpoint[:, None] & endpoint[None, :]
        adj = adj.copy()
        np.fill_diagonal(adj, False)
        self._insert(env, t_s)                                           # (1)
        self._serve(env, t_s, endpoint, export)                          # (2)
        self._client_events(env, t_s, endpoint)                          # (3) 응답 수용
        self._client_clocks(env, t_s, adj)                               #     단절 시계, 소진과 기한
        self._triggers(t_s, adj)                                         # (4)
        self._start_sessions(env, t_s, adj, endpoint)
        self.prev_edge = adj
        self.peak["pins"] = max(self.peak["pins"], len(self.pins))
        self.peak["db_versions"] = max(self.peak["db_versions"], sum(len(d) for d in self.db))
        self.peak["store_cells"] = max(self.peak["store_cells"], self.store_cells)

    def method_summary(self) -> Dict[str, Any]:
        out = {k: int(v) for k, v in self.counts.items()}
        out.update({f"aborts_{k}": int(v) for k, v in self.aborts.items()})
        out["peak_pins"] = int(self.peak["pins"])
        out["peak_db_versions"] = int(self.peak["db_versions"])
        out["peak_store_cells"] = int(self.peak["store_cells"])
        logs = self._logs
        out["uninserted_own_cells"] = int(sum(len(logs[r]) - self.own_ptr[r] for r in range(self.n))) if logs else 0
        out["exchange_completion"] = (int(self.counts["sessions_completed"]), int(self.counts["sessions_started"]))
        return out
