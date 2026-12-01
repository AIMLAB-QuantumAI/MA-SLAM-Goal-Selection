"""[Gen.3.7] MARBLE형 기준선(Ohradzansky 외, Field Robotics 2 (2022) 1068-1104, arXiv:2110.04390v1, 명세 6절).

원문 대응(명세 6.1절 MR, 6.2절 MD)
------------------------------------
* diff(MR1, MR2, MD10): t = 0 첫 호출에서 초기 센싱(``_own_log``)을 diff 1로 만들고, 이후 T_d(``diff_s``)의 배수 시각마다 그
  사이 새 칸이 있을 때만 다음 순번 diff를 만든다. 자기 diff의 합집합 = 자기 지역 관측 기록.
* 저장(MR4, MD7, MD13): 받은 diff는 (원출처, 원순번)으로 통째로 저장하고, 원출처와 원순번은 ``COM3`` 메타 꼬리(태그 1)에서 읽는다.
  저장 한도는 없다.
* 광고(MR6, MR7, MD2, MD3, MD11): T_b(``advert_s``)의 배수 시각마다 범위 안 수신자 각각에게 ``PLAN`` 광고 하나. 출처마다
  보유 순번을 오름차순 불연속 구간으로 만들어 8구간씩 쪽으로 나누고, 같은 수신자에게 보내는 연속 광고에서 쪽을 돌린다(쪽 수가
  바뀌면 0쪽부터). 오도메트리, 목표, 유물 필드는 싣지 않는다. 새 1홉 간선이 생기면 그 이웃에게 즉시 광고 한 번.
* 요청(MR5, MR8, MD5, MD6): 만료되지 않은 광고 구간 안에서 갖지 않았고 미결이 아닌 순번만, 그 순번을 담은 가장 최근 광고의
  송신자(같으면 낮은 번호)에게 요청한다. 요청 한 개 = 출처당 8구간, 16출처 이하. 기한 T_wait = T_retx_total + H x 8 x B_req /
  r_floor + 1초. 재요청: 요청 메시지 소진(즉시), 기한 초과, 공급자 범위 이탈(즉시). 같은 공급자의 미결 순번을 새로 충족한
  응답만 남은 순번의 기한을 그 도착 시각부터 다시 계산한다.
* 응답(MD7): 요청받은 diff 하나 = ``MAP_DELTA`` 하나. 갖지 않은 순번은 무시하고 ``stale_requests``로 센다.
* 범위(MD4): ``hop1``은 현재 1홉 이웃에게 direct, ``component``는 같은 성분 전체에 ETT 경로(수신자마다 단일 사본).
* 호출 순서(명세 6.4절): 기한 정리 → diff 생성 → 광고 → 요청 → 응답. 콜백(광고·요청·diff 수신)은 기록만 한다(C1).

팔 선언(C9)
-----------
어느 송신이 direct인지는 ``DIRECT_KINDS``[범위] 한 표가 정하고, 송신 지점과 ``arm_traits``가 모두 이 표를 읽는다.
``hop1``은 주기 광고, 새 간선 광고, 요청, 응답, 밀기가 모두 direct다. ``component``는 새 1홉 간선 광고만 direct(1홉 의미의
메시지, C4)이고 주기 광고, 요청, 응답, 밀기는 성분 경로다. 공통 선언의 ``direct``는 "이 팔이 direct 메시지를 낸다(일부라도)"는
불 값이라(``arm.check_arm_runtime``은 False 선언 팔의 direct 송신을 오류로 본다) 두 범위 모두 True로 선언한다. 부분 사용의
범위는 팔 정체의 ``share_options``에 든 ``scope``로 정해지므로 같은 팔 식별자는 같은 direct 사용을 뜻한다. 실제 사용은
``sends``(종류마다 [경로, direct] 수)와 요약의 ``direct_sends``, ``routed_sends``에 남는다.

해석 선택(명세에 없는 세부)
---------------------------
* 공급자 후보는 지금 범위 안(1홉 또는 같은 성분)이고 끝점 + 내보내기 능력이 있는 광고 송신자로 한정한다(MD6 (c)의 범위 이탈 규칙과
  같은 기준). 범위 밖 공급자의 광고만 있는 순번은 범위 안 공급자가 생길 때까지 요청하지 않는다.
* 광고 기억은 (공급자, 출처, 구간)마다 받은 시각과 그 광고의 쪽 수를 두고, 만료 T_exp = (쪽 수 + 1) x T_b.
* 교환 완료율(명세 12.3절 FAIL-XCHG) = 요청한 순번을 에피소드 끝까지 모두 받은 요청 메시지 수 / 발행한 요청 메시지 수.

옵션(OPTION_SCHEMA): ``advert_s``(T_b), ``diff_s``(T_d), ``scope``('hop1' / 'component'), ``push``(S-PUSH 민감도, 기본 끔),
``source``('own' = ``_own_log``, 'raw' = 원시 관측 기록 ``env.raw_log``(S-OBS-M, ``Gen3Env(raw_obs=True)`` 필요)).
"""
from __future__ import annotations

import base64
import bisect
import math
import struct
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .common import BaselinePolicy, OptionSpec, canonical_cells, components_of, pack_meta, unpack_meta

_EPS = 1e-9
PAGE_RANGES = 8                     # 쪽당 구간 수(MD2)
REQ_RANGES = 8                      # 요청 한 개의 출처당 구간 수(MD6)
REQ_SOURCES = 16                    # 요청 한 개의 출처 수 상한(MD6)
LIDAR_SQUARE = 31 * 31              # 반올림한 라이다 끝점이 놓일 수 있는 정사각형 칸 수(MD6)
MAP_CELLS = 38_400                  # 표준 지도 160 x 240칸(명세 4.1절), N 상한(MD6)
H_COMPONENT = 15                    # 성분 범위의 H = 팀 최대 크기 16 - 1(MD6)
FRAME_BODY = 1488                   # MTU 1500 - 조각 머리 12 B
FRAME_HEAD = 12


# ---------------------------------------------------------------------------------------------- 구간 도구
def to_ranges(seqs) -> List[Tuple[int, int]]:
    """오름차순 순번 목록을 닫힌 구간 [(시작, 끝), ...]으로."""
    out: List[List[int]] = []
    for k in sorted(set(int(v) for v in seqs)):
        if out and k == out[-1][1] + 1:
            out[-1][1] = k
        else:
            out.append([k, k])
    return [(a, b) for a, b in out]


def _iv_add(ivs: List[List[int]], k: int) -> None:
    """정렬된 닫힌 구간 목록에 순번 하나를 넣는다(이웃 구간과 합친다)."""
    pos = bisect.bisect_right(ivs, [k, math.inf])
    if pos > 0 and ivs[pos - 1][0] <= k <= ivs[pos - 1][1]:
        return
    left = pos > 0 and ivs[pos - 1][1] == k - 1
    right = pos < len(ivs) and ivs[pos][0] == k + 1
    if left and right:
        ivs[pos - 1][1] = ivs[pos][1]
        del ivs[pos]
    elif left:
        ivs[pos - 1][1] = k
    elif right:
        ivs[pos][0] = k
    else:
        ivs.insert(pos, [k, k])


def _iv_subtract(a: int, b: int, ivs: List[List[int]]) -> List[Tuple[int, int]]:
    """[a, b]에서 정렬된 구간 목록을 뺀 나머지 구간."""
    out = []
    cur = a
    pos = max(0, bisect.bisect_right(ivs, [a, math.inf]) - 1)
    while pos < len(ivs) and cur <= b:
        lo, hi = ivs[pos]
        if hi < cur:
            pos += 1
            continue
        if lo > b:
            break
        if lo > cur:
            out.append((cur, lo - 1))
        cur = max(cur, hi + 1)
        pos += 1
    if cur <= b:
        out.append((cur, b))
    return out


# ---------------------------------------------------------------------------------------------- 바이트 배치(20.2절)
def encode_advert(entries: List[Tuple[int, int, int, List[Tuple[int, int]]]]) -> str:
    """광고 ``z``: 출처마다 [출처 u8, 쪽 u8, 쪽 수 u8, n u8, n x (시작 u16, 끝 u16)], n ≤ 8."""
    raw = b"".join(struct.pack("!BBBB", s, page, pages, len(rs)) + b"".join(struct.pack("!HH", a, b) for a, b in rs)
                   for s, page, pages, rs in entries)
    return base64.b64encode(raw).decode("ascii")


def decode_advert(z: str) -> List[Tuple[int, int, int, List[Tuple[int, int]]]]:
    raw = base64.b64decode(z, validate=True)
    out, pos = [], 0
    while pos < len(raw):
        s, page, pages, n = struct.unpack_from("!BBBB", raw, pos)
        pos += 4
        if n > PAGE_RANGES or pages < 1 or page >= pages:
            raise ValueError("advert entry out of range")
        rs = [struct.unpack_from("!HH", raw, pos + 4 * q) for q in range(n)]
        pos += 4 * n
        if any(a > b or a < 1 for a, b in rs):
            raise ValueError("advert range")
        out.append((s, page, pages, [(int(a), int(b)) for a, b in rs]))
    return out


def encode_request(entries: List[Tuple[int, List[Tuple[int, int]]]]) -> str:
    """요청 ``z``: 출처마다 [출처 u8, n u8, n x (시작 u16, 끝 u16)]."""
    raw = b"".join(struct.pack("!BB", s, len(rs)) + b"".join(struct.pack("!HH", a, b) for a, b in rs)
                   for s, rs in entries)
    return base64.b64encode(raw).decode("ascii")


def decode_request(z: str) -> List[Tuple[int, List[Tuple[int, int]]]]:
    raw = base64.b64decode(z, validate=True)
    out, pos = [], 0
    while pos < len(raw):
        s, n = struct.unpack_from("!BB", raw, pos)
        pos += 2
        rs = [struct.unpack_from("!HH", raw, pos + 4 * q) for q in range(n)]
        pos += 4 * n
        if any(a > b or a < 1 for a, b in rs):
            raise ValueError("request range")
        out.append((s, [(int(a), int(b)) for a, b in rs]))
    return out


# ---------------------------------------------------------------------------------------------- 기한(MD6)
def diff_bound_bytes(diff_s: float) -> int:
    """B_diff: N = min(38,400, 31 x 31 x T_d)칸 diff의 보수적 프레임 바이트(본문 + 조각 머리). 지도 크기와 무관한 정적 값
    (T_d = 5, 10, 20초에서 20,646, 41,235, 82,401 B)."""
    n = min(MAP_CELLS, int(LIDAR_SQUARE * float(diff_s)))
    body = 56 + 4 * n + -(-n // 4)
    return body + FRAME_HEAD * -(-body // FRAME_BODY)


def r_floor_of(profile: Any) -> float:
    """정적 하한 속도(명세 4.1절): 속도표의 0보다 큰 최솟값 x MAC 효율."""
    rates = [float(r) for _t, r in profile.rate_table if float(r) > 0]
    return min(rates) * float(profile.mac_efficiency)


def retx_total_s(protocol: Any) -> float:
    """요청 소진까지의 시간: e2e·fsr = ACK 시간 초과 x (재시도 + 1), ``tcp_like`` = ``tcp_give_up_s``."""
    if protocol.name == "tcp_like" and getattr(protocol, "tcp_give_up_s", None) is not None:
        return float(protocol.tcp_give_up_s)
    return float(protocol.ack_timeout_s) * (int(protocol.max_retries) + 1)


class MarblePolicy(BaselinePolicy):
    IMPLEMENTED = True
    METHOD_TAG = "mb"
    OPTION_SCHEMA = {
        "advert_s": OptionSpec("float", 10.0, lo=0.0, lo_open=True),
        "diff_s": OptionSpec("float", 10.0, lo=0.0, lo_open=True),
        "scope": OptionSpec("str", "component", choices=("hop1", "component")),
        "push": OptionSpec("bool", False),
        "source": OptionSpec("str", "own", choices=("own", "raw")),
    }
    #: 송신 종류(주기 광고, 새 1홉 간선 광고, 요청, 응답, S-PUSH 밀기).
    SEND_KINDS = ("advert", "advert_edge", "request", "response", "push")
    #: [Gen.3.7] 팔 선언(C9)의 근거: 범위마다 direct로 보내는 송신 종류(모듈 설명 "팔 선언"). 나머지는 성분 경로.
    DIRECT_KINDS = {"hop1": SEND_KINDS, "component": ("advert_edge",)}

    @classmethod
    def arm_traits(cls, options: Dict[str, Any]) -> Dict[str, Any]:
        """표현은 공통 규칙(compact), ``direct``는 그 범위의 ``DIRECT_KINDS``가 비어 있지 않은가(두 범위 모두 True)."""
        traits = dict(super().arm_traits(options))
        opt = {k: spec.default for k, spec in cls.OPTION_SCHEMA.items()}
        opt.update(options or {})
        traits["direct"] = bool(cls.DIRECT_KINDS[str(opt["scope"])])
        return traits

    def __init__(self, num_agents: int, **options: Any) -> None:
        super().__init__(num_agents, **options)
        n = self.n
        self._direct_kinds = frozenset(self.DIRECT_KINDS[str(self.opt["scope"])])
        self.sends: Dict[str, List[int]] = {k: [0, 0] for k in self.SEND_KINDS}            # 종류 -> [경로, direct]
        self.diffs: List[Dict[int, Dict[int, List[List[int]]]]] = [{} for _ in range(n)]   # [i][출처][순번] = 칸
        self.held: List[Dict[int, List[List[int]]]] = [{} for _ in range(n)]               # [i][출처] = 보유 구간
        self.own_seq = [0] * n
        self.own_ptr = [0] * n
        self.last_diff_slot = [-1] * n
        self.last_adv_slot = [-1] * n
        self.adv_page: List[Dict[Tuple[int, int], Tuple[int, int]]] = [{} for _ in range(n)]
        self.adverts: List[Dict[Tuple[int, int], Dict[Tuple[int, int], Tuple[float, int]]]] = [{} for _ in range(n)]
        self.req_out: List[Dict[Tuple[int, int], List[Any]]] = [{} for _ in range(n)]       # (출처, 순번) -> [공급자, 키, 기한]
        self.requested_once: List[set] = [set() for _ in range(n)]
        self.request_log: List[Tuple[int, Tuple[Tuple[int, int], ...]]] = []
        self.responses: Dict[Tuple[int, int, int, int], None] = {}                          # (공급자, 요청자, 출처, 순번)
        self.prev_nbrs: List[set] = [set() for _ in range(n)]
        self.dirty = [True] * n
        self.scope_sig: List[Optional[tuple]] = [None] * n
        self.store_diffs = 0
        self.store_cells = 0
        self.peak_store_diffs = 0
        self.peak_store_cells = 0
        self.counts = {"diffs_created": 0, "adverts": 0, "advert_edge": 0, "requests": 0, "requested_seqs": 0,
                       "rerequests": 0, "rerequest_exhausted": 0, "rerequest_deadline": 0, "rerequest_out_of_range": 0,
                       "stale_requests": 0, "diffs_served": 0, "responses_unreachable": 0, "diffs_received": 0,
                       "duplicate_diffs": 0, "push_sends": 0, "invalid_control": 0, "missing_meta": 0,
                       "deadline_progress": 0}
        self._bdiff: Optional[int] = None

    # ------------------------------------------------------------------ 보관
    def _store(self, i: int, s: int, k: int, cells: List[List[int]]) -> bool:
        src = self.diffs[i].setdefault(s, {})
        if k in src:
            return False
        src[k] = cells
        _iv_add(self.held[i].setdefault(s, []), k)
        self.store_diffs += 1
        self.store_cells += len(cells)
        self.peak_store_diffs = max(self.peak_store_diffs, self.store_diffs)
        self.peak_store_cells = max(self.peak_store_cells, self.store_cells)
        self.dirty[i] = True
        return True

    # ------------------------------------------------------------------ 기한
    def t_wait(self, env: Any, count: int) -> float:
        """MD6: T_retx_total + H x 8 x (count x B_diff) / r_floor + 1초(H = 1홉 1, 성분 15)."""
        if self._bdiff is None:
            self._bdiff = diff_bound_bytes(self.opt["diff_s"])
        hops = 1 if self.opt["scope"] == "hop1" else H_COMPONENT
        return (retx_total_s(env.protocol) + hops * 8.0 * count * self._bdiff / r_floor_of(env.link_profile) + 1.0)

    # ------------------------------------------------------------------ 범위
    def _scope_members(self, env: Any, comm_state: Any, endpoint: np.ndarray) -> List[np.ndarray]:
        """로봇마다 범위 안 끝점(자기 제외)."""
        if self.opt["scope"] == "hop1":
            return [self.neighbors(env, i, endpoint) for i in range(self.n)]
        comp = getattr(comm_state, "component_id", None) if comm_state is not None else None
        if comp is None:
            comp = components_of(np.asarray(env.wire_state.adjacency, dtype=bool))
        comp = np.asarray(comp)
        out = []
        for i in range(self.n):
            if comp[i] < 0:
                out.append(np.zeros(0, dtype=np.int64))
                continue
            m = np.flatnonzero((comp == comp[i]) & endpoint)
            out.append(m[m != i])
        return out

    # ------------------------------------------------------------------ 콜백(기록만, C1)
    def on_other(self, env: Any, message: Any) -> None:
        p = message.payload
        if not (isinstance(p, dict) and p.get("b") == self.METHOD_TAG):
            return
        r, j = int(message.receiver), int(message.origin)
        now = float(env._ensure_transport().now)
        try:
            if p.get("t") == "bc":
                for s, _page, pages, rs in decode_advert(p["z"]):
                    book = self.adverts[r].setdefault((j, int(s)), {})
                    for a, b in rs:
                        book[(a, b)] = (now, int(pages))
                self.dirty[r] = True
            elif p.get("t") == "rq":
                for s, rs in decode_request(p["z"]):
                    for a, b in rs:
                        for k in range(a, b + 1):
                            self.responses[(r, j, int(s), int(k))] = None
            else:
                self.counts["invalid_control"] += 1
        except (KeyError, TypeError, ValueError, struct.error):
            self.counts["invalid_control"] += 1

    def on_delivered(self, env: Any, message: Any, added: List[Tuple[int, int, int]]) -> None:
        super().on_delivered(env, message, added)
        transport = env._ensure_transport()
        kind, values = unpack_meta(transport.delivered_meta(transport._key(message)))
        if kind != "marble_diff":
            self.counts["missing_meta"] += 1
            return
        r, s, k = int(message.receiver), int(values[0]), int(values[1])
        supplier = int(message.origin)
        self.counts["diffs_received"] += 1
        if not self._store(r, s, k, [[int(x), int(y), int(v)] for x, y, v in message.payload]):
            self.counts["duplicate_diffs"] += 1
            return
        entry = self.req_out[r].pop((s, k), None)
        if entry is not None and int(entry[0]) == supplier:          # 진척: 같은 공급자의 미결을 새로 충족
            now = float(transport.now)
            rest = [key for key, e in self.req_out[r].items() if int(e[0]) == supplier]
            if rest:
                deadline = now + self.t_wait(env, len(rest))
                for key in rest:
                    self.req_out[r][key][2] = deadline
                self.counts["deadline_progress"] += 1

    # ------------------------------------------------------------------ 주기 동작
    def _local_log(self, env: Any, i: int):
        return env.raw_log[i] if self.opt["source"] == "raw" else env._own_log[i]

    def _make_diffs(self, env: Any, t_s: float) -> List[int]:
        slot = int(math.floor((t_s + _EPS) / float(self.opt["diff_s"])))
        made = []
        for i in range(self.n):
            if slot <= self.last_diff_slot[i]:
                continue
            self.last_diff_slot[i] = slot
            log = self._local_log(env, i)
            if len(log) <= self.own_ptr[i]:
                continue
            cells = canonical_cells(log[self.own_ptr[i]:])
            self.own_ptr[i] = len(log)
            self.own_seq[i] += 1
            self._store(i, i, self.own_seq[i], cells)
            self.counts["diffs_created"] += 1
            made.append(i)
        return made

    def _advert_payload(self, i: int, j: int) -> Optional[Dict[str, Any]]:
        entries = []
        for s in sorted(self.held[i]):
            rs = [tuple(v) for v in self.held[i][s]]
            if not rs:
                continue
            pages = -(-len(rs) // PAGE_RANGES)
            prev = self.adv_page[i].get((j, s))
            page = 0 if prev is None or prev[1] != pages else (prev[0] + 1) % pages
            self.adv_page[i][(j, s)] = (page, pages)
            entries.append((s, page, pages, rs[PAGE_RANGES * page:PAGE_RANGES * page + PAGE_RANGES]))
        if not entries:
            return None
        return {"b": self.METHOD_TAG, "t": "bc", "z": encode_advert(entries)}

    def _direct(self, kind: str) -> bool:
        """이 범위에서 ``kind`` 송신이 direct인가(``DIRECT_KINDS``)."""
        return kind in self._direct_kinds

    def _sent(self, kind: str, direct: bool) -> None:
        self.sends[kind][int(bool(direct))] += 1

    def _send_advert(self, env: Any, i: int, j: int, t_s: float, kind: str) -> bool:
        payload = self._advert_payload(i, j)
        if payload is None:
            return False
        direct = self._direct(kind)
        self._send_control(env, i, j, payload, t_s, direct=direct)
        self._sent(kind, direct)
        self.counts["adverts"] += 1
        return True

    def _valid_entries(self, i: int, now: float, suppliers: set) -> Dict[int, List[Tuple[int, int, float, int]]]:
        """출처마다 [(시작, 끝, 받은 시각, 공급자)]. 만료된 기억은 지운다."""
        tb = float(self.opt["advert_s"])
        out: Dict[int, List[Tuple[int, int, float, int]]] = {}
        for (j, s), book in list(self.adverts[i].items()):
            for rng, (t_rx, pages) in list(book.items()):
                if now - t_rx > (pages + 1) * tb + _EPS:
                    del book[rng]
            if not book:
                del self.adverts[i][(j, s)]
                continue
            if j in suppliers:
                out.setdefault(s, []).extend((a, b, t_rx, j) for (a, b), (t_rx, _p) in book.items())
        return out

    def _requests(self, env: Any, i: int, t_s: float, suppliers: set) -> None:
        direct = self._direct("request")
        best: Dict[Tuple[int, int], Tuple[float, int]] = {}
        for s, rows in self._valid_entries(i, t_s, suppliers).items():
            held = self.held[i].get(s, [])
            for a, b, t_rx, j in rows:
                for lo, hi in _iv_subtract(a, b, held):
                    for k in range(lo, hi + 1):
                        if (s, k) in self.req_out[i]:
                            continue
                        cur = best.get((s, k))
                        if cur is None or (t_rx, -j) > (cur[0], -cur[1]):
                            best[(s, k)] = (t_rx, j)
        self.dirty[i] = False
        by_supplier: Dict[int, Dict[int, List[int]]] = {}
        for (s, k), (_t, j) in best.items():
            by_supplier.setdefault(j, {}).setdefault(s, []).append(k)
        for j in sorted(by_supplier):
            entries, seqs = [], []
            for s in sorted(by_supplier[j])[:REQ_SOURCES]:
                rs = to_ranges(by_supplier[j][s])
                if len(rs) > REQ_RANGES:
                    self.dirty[i] = True                          # 남은 구간은 다음 호출에서
                rs = rs[:REQ_RANGES]
                entries.append((s, rs))
                seqs += [(s, k) for a, b in rs for k in range(a, b + 1)]
            if len(by_supplier[j]) > REQ_SOURCES:
                self.dirty[i] = True
            key = self._send_control(env, i, j, {"b": self.METHOD_TAG, "t": "rq", "z": encode_request(entries)}, t_s,
                                     direct=direct)
            self._sent("request", direct)
            deadline = t_s + self.t_wait(env, len(seqs))
            for sk in seqs:
                if sk in self.requested_once[i]:
                    self.counts["rerequests"] += 1
                self.requested_once[i].add(sk)
                self.req_out[i][sk] = [j, key, deadline]
            self.counts["requests"] += 1
            self.counts["requested_seqs"] += len(seqs)
            self.request_log.append((i, tuple(seqs)))

    def _cleanup(self, env: Any, t_s: float, members: List[set], ok_supplier: np.ndarray) -> None:
        transport = env._ensure_transport()
        for i in range(self.n):
            for sk, (j, key, deadline) in list(self.req_out[i].items()):
                if j not in members[i] or not ok_supplier[j]:
                    reason = "rerequest_out_of_range"
                elif transport.message_state(key) == "exhausted":
                    reason = "rerequest_exhausted"
                elif t_s + _EPS >= deadline:
                    reason = "rerequest_deadline"
                else:
                    continue
                del self.req_out[i][sk]
                self.counts[reason] += 1
                self.dirty[i] = True

    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        self.require_compact(env)
        endpoint, export = self.endpoint_export(env)
        endpoint = np.asarray(endpoint, dtype=bool)
        provider = endpoint & np.asarray(export, dtype=bool)
        members = [set(int(v) for v in m) for m in self._scope_members(env, comm_state, endpoint)]
        # 1. 기한 정리
        self._cleanup(env, t_s, members, provider)
        # 2. diff 생성(+ S-PUSH)
        made = self._make_diffs(env, t_s)
        if self.opt["push"]:
            for i in made:
                if not provider[i]:
                    continue
                k = self.own_seq[i]
                direct = self._direct("push")
                for j in sorted(members[i]):
                    self._send_map(env, i, j, self.diffs[i][i][k], t_s, pack_meta("marble_diff", i, k), direct=direct)
                    self._sent("push", direct)
                    self.counts["push_sends"] += 1
        # 3. 광고(주기 + 새 1홉 간선)
        slot = int(math.floor((t_s + _EPS) / float(self.opt["advert_s"])))
        for i in range(self.n):
            nbrs = set(int(v) for v in self.neighbors(env, i, endpoint)) if endpoint[i] else set()
            fresh = nbrs - self.prev_nbrs[i]
            self.prev_nbrs[i] = nbrs
            if not provider[i]:
                continue
            periodic = slot > self.last_adv_slot[i]
            if periodic:
                self.last_adv_slot[i] = slot
                targets = sorted(members[i])
            else:
                targets = sorted(fresh)
            kind = "advert" if periodic else "advert_edge"
            for j in targets:
                if self._send_advert(env, i, j, t_s, kind) and not periodic:
                    self.counts["advert_edge"] += 1
        # 4. 요청
        for i in range(self.n):
            if not endpoint[i]:
                continue
            suppliers = {j for j in members[i] if provider[j]}
            sig = tuple(sorted(suppliers))
            if sig != self.scope_sig[i]:
                self.scope_sig[i] = sig
                self.dirty[i] = True
            if self.dirty[i]:
                self._requests(env, i, t_s, suppliers)
        # 5. 응답
        pending, self.responses = self.responses, {}
        direct = self._direct("response")
        for (j, r, s, k) in pending:
            cells = self.diffs[j].get(s, {}).get(k)
            if cells is None:
                self.counts["stale_requests"] += 1
                continue
            if not provider[j] or r not in members[j]:
                self.counts["responses_unreachable"] += 1
                continue
            self._send_map(env, j, r, cells, t_s, pack_meta("marble_diff", s, k), direct=direct)
            self._sent("response", direct)
            self.counts["diffs_served"] += 1

    # ------------------------------------------------------------------ 기록
    def method_summary(self) -> Dict[str, Any]:
        out = {k: int(v) for k, v in self.counts.items()}
        out["peak_store_diffs"] = int(self.peak_store_diffs)
        out["peak_store_cells"] = int(self.peak_store_cells)
        out["direct_sends"] = int(sum(v[1] for v in self.sends.values()))
        out["routed_sends"] = int(sum(v[0] for v in self.sends.values()))
        done = sum(1 for i, seqs in self.request_log
                   if all(k in self.diffs[i].get(s, {}) for s, k in seqs))
        out["exchange_completion"] = (int(done), int(len(self.request_log)))
        return out
