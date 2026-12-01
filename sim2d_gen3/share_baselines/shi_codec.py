"""[Gen.3.7] Shi형 기준선의 바이트 배치와 번호 구간 계산(명세 9.2절 SQ2~SQ5, 20.1절 태그 6, 20.2절 Shi 요청).

* ``Runs``: 한 출처의 번호 집합을 오름차순 최대 연속 구간으로 보관한다(보유, 또는 보유 ∪ 덮임).
* 요청 항목(SQ2, 출처마다, 큰 엔디언): [출처 u8, 창 시작 u16, 창 끝 u16, 마지막 u8, 구간 수 u8(≤ 8), 구간마다 (시작 u16,
  끝 u16)]. 빈 기록은 (1, 0, 1, 0). ``request_window``가 창 순환 규칙을 계산한다.
* 누락(SQ3): 창 안 번호 중 구간에 없는 것 ∪ (마지막 표시가 1이면 창 끝보다 큰 번호). ``missing_runs``는 응답자의 보유 구간과의
  교집합(SQ4의 후퇴 누락 수도 이 교집합에서 센다)을 구간으로 돌려준다.
* 스냅샷 메타(태그 6): [6, 출처 수 u8, 출처마다 (출처 u8, 구간 수 u8(≤ 8), 구간마다 (시작 u16, 끝 u16))]. 덮개는 출처마다
  응답자의 (보유 ∪ 덮임)에 완전히 포함되는 최대 연속 구간 중 긴 것부터 8개(같으면 시작이 작은 것), 바이트에는 시작 순으로 쓴다.
* ``compact_com3_size``: 표현 0 ``COM3`` 지도 메시지의 바이트 수를 부호화 없이 계산한다(속도 제어의 토큰 비교용).
"""
from __future__ import annotations

import struct
from bisect import bisect_left, bisect_right
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np

MAX_RANGES = 8
SEQ_MAX = 0xFFFF
SNAPSHOT_TAG = 6
_ENTRY = struct.Struct("!BHHBB")
_RANGE = struct.Struct("!HH")
_SRC = struct.Struct("!BB")

Range = Tuple[int, int]
Window = Tuple[int, int, int, List[Range]]          # (창 시작, 창 끝, 마지막 표시, 구간 목록)


class Runs:
    """정수 집합을 오름차순 최대 연속 구간 [시작, 끝]으로 보관한다."""

    __slots__ = ("starts", "ends", "size")

    def __init__(self) -> None:
        self.starts: List[int] = []
        self.ends: List[int] = []
        self.size = 0

    def __contains__(self, p: int) -> bool:
        k = bisect_right(self.starts, p) - 1
        return k >= 0 and self.ends[k] >= p

    def __len__(self) -> int:
        return self.size

    def __bool__(self) -> bool:
        return self.size > 0

    def add(self, p: int) -> bool:
        """``p``를 넣는다. 새로 들어갔으면 True."""
        p = int(p)
        k = bisect_right(self.starts, p) - 1
        if k >= 0 and self.ends[k] >= p:
            return False
        left = k >= 0 and self.ends[k] == p - 1
        right = k + 1 < len(self.starts) and self.starts[k + 1] == p + 1
        if left and right:
            self.ends[k] = self.ends[k + 1]
            del self.starts[k + 1], self.ends[k + 1]
        elif left:
            self.ends[k] = p
        elif right:
            self.starts[k + 1] = p
        else:
            self.starts.insert(k + 1, p)
            self.ends.insert(k + 1, p)
        self.size += 1
        return True

    def max(self) -> int:
        return self.ends[-1] if self.ends else 0

    def runs(self) -> List[Range]:
        return list(zip(self.starts, self.ends))

    def runs_from(self, lo: int, limit: Optional[int] = None) -> List[Range]:
        """``lo`` 이상 부분의 구간(앞 구간은 ``lo``에서 자름), 최대 ``limit``개."""
        k = bisect_left(self.ends, lo)
        stop = len(self.starts) if limit is None else min(len(self.starts), k + limit)
        return [(max(self.starts[m], lo), self.ends[m]) for m in range(k, stop)]

    def numbers(self) -> List[int]:
        return [p for a, b in zip(self.starts, self.ends) for p in range(a, b + 1)]


# ------------------------------------------------------------------------------------------------ 요청 창(SQ2)
def request_window(known: Runs, start: int) -> Tuple[Window, int]:
    """(창, 다음 창 시작). ``known`` = 요청자의 그 출처 (보유 ∪ 덮임) 번호. 빈 기록은 (1, 0, 1, [])."""
    if not known:
        return (1, 0, 1, []), 1
    top = known.max()
    w0 = int(start) if 1 <= int(start) <= top else 1
    runs = known.runs_from(w0, MAX_RANGES + 1)
    if len(runs) > MAX_RANGES:
        w1 = runs[MAX_RANGES][0] - 1                # 9번째 구간 앞에서 창을 닫는다(사이 빈 번호는 이 창의 누락)
        return (w0, w1, 0, runs[:MAX_RANGES]), w1 + 1
    return (w0, top, 1, runs), 1


def pack_request(entries: Sequence[Tuple[int, int, int, int, Sequence[Range]]]) -> bytes:
    """``entries`` = [(출처, 창 시작, 창 끝, 마지막, 구간 목록), ...]."""
    out = bytearray()
    for src, w0, w1, last, ranges in entries:
        if len(ranges) > MAX_RANGES:
            raise ValueError("a Shi request window carries at most 8 ranges")
        out += _ENTRY.pack(int(src), int(w0), int(w1), int(last), len(ranges))
        for a, b in ranges:
            out += _RANGE.pack(int(a), int(b))
    return bytes(out)


def unpack_request(data: bytes, num_agents: int) -> Dict[int, Window]:
    """요청 바이트를 {출처: 창}으로 푼다. 형식이 틀리면 ``ValueError``."""
    out: Dict[int, Window] = {}
    off = 0
    while off < len(data):
        if off + _ENTRY.size > len(data):
            raise ValueError("truncated Shi request entry")
        src, w0, w1, last, n = _ENTRY.unpack_from(data, off)
        off += _ENTRY.size
        if src >= num_agents or src in out or last not in (0, 1) or n > MAX_RANGES:
            raise ValueError("invalid Shi request entry")
        if off + n * _RANGE.size > len(data):
            raise ValueError("truncated Shi request ranges")
        ranges = [_RANGE.unpack_from(data, off + k * _RANGE.size) for k in range(n)]
        off += n * _RANGE.size
        if (w0, w1) == (1, 0):
            if n or not last:
                raise ValueError("invalid empty Shi record")
        elif not 1 <= w0 <= w1:
            raise ValueError("invalid Shi window")
        prev = w0 - 1
        for a, b in ranges:
            if not (prev < a <= b <= w1):
                raise ValueError("Shi request ranges out of order or outside the window")
            prev = b
        out[int(src)] = (int(w0), int(w1), int(last), [(int(a), int(b)) for a, b in ranges])
    return out


# ------------------------------------------------------------------------------------------------ 누락(SQ3, SQ4)
def window_gaps(window: Window) -> List[Range]:
    """요청 창에서 누락으로 보는 번호 구간(창 안 빈 곳, 마지막 표시면 창 끝 뒤 전부)."""
    w0, w1, last, ranges = window
    gaps: List[Range] = []
    cur = w0
    for a, b in ranges:
        if a > cur:
            gaps.append((cur, a - 1))
        cur = b + 1
    if cur <= w1:
        gaps.append((cur, w1))
    if last:
        gaps.append((max(w1, 0) + 1, SEQ_MAX))
    return gaps


def intersect(left: Sequence[Range], right: Sequence[Range]) -> List[Range]:
    """두 오름차순 구간 목록의 교집합."""
    out: List[Range] = []
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = max(left[i][0], right[j][0]), min(left[i][1], right[j][1])
        if a <= b:
            out.append((a, b))
        if left[i][1] < right[j][1]:
            i += 1
        else:
            j += 1
    return out


def missing_runs(held: Runs, window: Window) -> List[Range]:
    """응답자가 보유한 번호와 누락식의 교집합(SQ3, SQ4)."""
    return intersect(held.runs(), window_gaps(window))


def count_runs(runs: Iterable[Range]) -> int:
    return sum(b - a + 1 for a, b in runs)


# ------------------------------------------------------------------------------------------------ 스냅샷 덮개(SQ5)
def cover_ranges(known: Runs) -> List[Range]:
    """(보유 ∪ 덮임)의 최대 연속 구간 중 긴 것부터 8개(같으면 시작이 작은 것), 시작 순."""
    chosen = sorted(known.runs(), key=lambda r: (-(r[1] - r[0] + 1), r[0]))[:MAX_RANGES]
    return sorted(chosen)


def pack_snapshot_meta(cover: Dict[int, Sequence[Range]]) -> bytes:
    srcs = sorted(s for s, rs in cover.items() if rs)
    if len(srcs) > 255:
        raise ValueError("too many snapshot cover sources")
    out = bytearray([SNAPSHOT_TAG, len(srcs)])
    for s in srcs:
        rs = list(cover[s])
        if len(rs) > MAX_RANGES:
            raise ValueError("a snapshot cover carries at most 8 ranges per source")
        out += _SRC.pack(int(s), len(rs))
        for a, b in rs:
            if not 1 <= a <= b <= SEQ_MAX:
                raise ValueError("snapshot cover range")
            out += _RANGE.pack(int(a), int(b))
    return bytes(out)


def unpack_snapshot_meta(raw: bytes, num_agents: int) -> Dict[int, List[Range]]:
    """태그 뒤 바이트(``common.unpack_meta``가 돌려주는 원바이트)를 {출처: 구간 목록}으로. 틀리면 ``ValueError``."""
    if len(raw) < 1:
        raise ValueError("empty snapshot meta")
    count, off, out = raw[0], 1, {}
    for _ in range(count):
        if off + _SRC.size > len(raw):
            raise ValueError("truncated snapshot cover")
        src, n = _SRC.unpack_from(raw, off)
        off += _SRC.size
        if src >= num_agents or src in out or n > MAX_RANGES or off + n * _RANGE.size > len(raw):
            raise ValueError("invalid snapshot cover source")
        rs = [_RANGE.unpack_from(raw, off + k * _RANGE.size) for k in range(n)]
        off += n * _RANGE.size
        if any(not 1 <= a <= b for a, b in rs):
            raise ValueError("invalid snapshot cover range")
        out[int(src)] = [(int(a), int(b)) for a, b in rs]
    if off != len(raw):
        raise ValueError("snapshot meta length")
    return out


# ------------------------------------------------------------------------------------------------ 크기
_HEADER_BYTES = 45                                   # sim2d.comm._MESSAGE_HEADER.size (``!4sBIIIQdHHHHI``)


def compact_com3_size(cells: np.ndarray, meta_len: int) -> int:
    """표현 0 ``COM3`` 봉투 길이: 머리 45 + 표현 1 + 칸 수 4 + 좌표 varint + 값 묶음 + 메타 길이 2 + 메타."""
    arr = np.asarray(cells, dtype=np.int64).reshape(-1, 3)
    k = len(arr)
    coords = 0
    if k:
        d = np.concatenate([np.diff(arr[:, 0], prepend=0), np.diff(arr[:, 1], prepend=0)])
        z = np.where(d >= 0, 2 * d, -2 * d - 1)
        nbytes = np.ones_like(z)
        for m in range(1, 10):
            nbytes += z >= (1 << (7 * m))
        coords = int(nbytes.sum())
    return _HEADER_BYTES + 1 + 4 + coords + (k + 3) // 4 + 2 + int(meta_len)
