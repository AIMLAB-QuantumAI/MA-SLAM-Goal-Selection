"""측정으로 보정되지 않은 표준 모형 기반 실제형 합성 전송 계층.

F2를 링크 도착 재검사로 고친다. F3은 비교 규약에 보존하고 선택 반복을 추가한다.
F5의 속도, 손실, 경합 및 F9의 초 단위와 부호화를 개선한다. 방송은 없다.
F6은 ACK 실패와 미전달을 구분한다. F7은 홉 지수 후퇴만 개선하며 종단 고정
시간 초과와 혼잡 제어 부재는 보존한다. F12는 고유 응용 봉투 바이트 장부로
보완한다. F17의 단절과 부분 손실을 시험하며 재동기화는 구현하지 않는다.
F1, F4, F8, F10, F11, F13, F14, F15, F16은 환경, 실험, 문서 영역으로 미해결이다.

원본의 _start, advance, _send, enqueue, _complete를 대체한다. 시간은 초다.
경합은 송신 시작 시 감지 범위 내 busy 또는 큐가 있는 다른 송신자 수 k로
공기시간을 (1+k)배 한다. 진행 중 송신 시간을 소급 변경하지 않는 근사다.
routing='etx' 옵션(이름은 하위 호환으로 유지)은 ETX(기대 전송 횟수)가 아니라 **기대 공기시간(ETT 근사)**,
비트당 1/(rate*efficiency*(1-PER_ref)) 초의 합을 최소화한다. 기준 프레임은 ``per_ref_bytes``이고, 프레임 길이 보정
PER, 링크 재시도 상한, 경합은 경로 비용에 넣지 않는다(F1, X307). ``ROUTING_METRICS`` 참고.
큐 용량은 원본처럼 송신 중 프레임을 제외한 노드별 대기 바이트다.

프레임 손실(F1, X302): 프로필 ``fixed_frame_loss``가 있으면 프레임 크기와 무관하게 그 확률(원본 ``loss_probability``
규칙), 없으면 ``1-(1-PER_ref)**(크기/per_ref_bytes)``다. ``frame_loss_probability`` 참고.

홉 재전송 재대기(F1, X3b-03): 링크 손실 뒤 후퇴가 끝난 프레임은 원래 큐 자리(큐 앞)로 돌아가며, 대기 시간 기록과
큐 용량 재검사를 다시 하지 않는다. 같은 홉의 재시도는 한 번 받아들인 프레임의 연속 처리이기 때문이다.

지원하지 않는 원본 기능(F1, X3b-05): ``TransportConfig.propagation_delay``(전파 지연)는 구현하지 않는다(항상 0). 현재
연구 설정(``sim2d/iotj_training.py``)은 0이므로 대조에는 차이가 없다. ``UNSUPPORTED_ORIGINAL_FEATURES`` 참고.

산업 스택 동작 모사 기준선(Gen.3.6): ``tcp_like``와 ``dds_reliable_like``. 실제 TCP나 DDS 구현이 아니라 응답 대기 시간,
혼잡 창, 하트비트와 선택 재전송의 동작만 메시지 단위로 모사한다. 새 이름에서만 작동하며 기존 네 규약의 경로는 바꾸지 않는다.
각 값의 근거는 ``ProtocolConfig`` 필드 주석에 규격 값과 임의 선택으로 구분해 적는다.

``encode_compact``(F1, X306·X3b-06): 좌표 차분은 부호 있는 64비트 범위 ``[-2**63, 2**63-1]``만 허용하고 밖이면
인코더가 ``ValueError``를 낸다. 셀 값은 파이썬 정수와 넘파이 정수를 모두 받는다. 페이로드가 셀 목록이 아니면(예: None)
``ValueError``다.
"""
from collections import Counter, deque
from dataclasses import asdict, dataclass, fields, replace
from functools import lru_cache
import heapq
from typing import Optional, Sequence, Tuple
import math
import struct
import numpy as np
from sim2d.comm import (CommTransport, TransportConfig, Message, MessageKind,
                        encode_message, decode_message, _MESSAGE_HEADER, _FRAGMENT_HEADER)
from .link_profiles import LinkProfile
from .link_model import LinkState


def _varint(n):
    out = bytearray()
    while n >= 128:
        out.append((n & 127) | 128)
        n >>= 7
    out.append(n)
    return out


#: [F1, X306] compact 좌표 차분의 허용 범위(부호 있는 64비트). 밖이면 encode_compact가 ValueError를 낸다.
COMPACT_DELTA_MIN, COMPACT_DELTA_MAX = -(2**63), 2**63-1

#: [F1, X307] routing 이름과 실제 경로 비용. 'etx'라는 이름은 하위 호환으로 남기며 의미는 ETT 근사다.
ROUTING_METRICS = {
    'etx': 'expected airtime per bit, sum of 1/(rate*mac_efficiency*(1-PER_ref)) seconds (ETT approximation, '
           'not the ETX transmission count); reference frame per_ref_bytes; frame-length PER, link retry cap and '
           'contention are not in the cost',
    'hops': 'hop count (BFS-equivalent shortest path)',
}

#: [F1, X3b-05] 원본 sim2d.comm.TransportConfig 기능 중 지원하지 않는 것.
UNSUPPORTED_ORIGINAL_FEATURES = {
    'propagation_delay': 'not modelled (always 0 s); the research configuration sim2d/iotj_training.py uses 0',
}


#: [Gen.3.8 v1.2] 배열 경로가 int64 차분으로 바로 처리하는 좌표 절댓값 상한. 넘으면 목록 경로로 넘긴다(파이썬 정수 의미 보존).
_ARRAY_COORD_LIMIT = 2**60


def _encode_compact_array(message: Message, cells: np.ndarray) -> bytes:
    """[Gen.3.8 v1.2] 정수 배열 (k, 3) 칸의 ``COM2`` 부호화. 같은 칸을 ``[x, y, v]`` 목록으로 준 목록 경로와 바이트가 같다
    (시험 ``tests/gen3/test_compact_array_path.py``). 정수 자료형이 아니거나 모양이 (k, 3)이 아니면 목록 경로와 같은
    ``ValueError``, 값이 {-1, 0, 1, 2} 밖이면 ``'compact cell value'``. 좌표 절댓값이 ``_ARRAY_COORD_LIMIT``를 넘으면 목록으로
    바꿔 목록 경로로 부호화한다. 목록 경로의 JSON 원본 부호화는 머리(길이 필드 제외)만 쓰므로 빈 칸 목록으로 머리를 만든다."""
    if cells.ndim != 2 or cells.shape[1] != 3 or not np.issubdtype(cells.dtype, np.integer):
        raise ValueError('compact cells must be integer triples')
    if np.issubdtype(cells.dtype, np.unsignedinteger) and cells.size and int(cells.max()) > _ARRAY_COORD_LIMIT:
        return encode_compact(replace(message, payload=cells.tolist()))
    a = cells.astype(np.int64, copy=False)
    xy = a[:, :2]
    if xy.size and (int(xy.max()) > _ARRAY_COORD_LIMIT or int(xy.min()) < -_ARRAY_COORD_LIMIT):
        return encode_compact(replace(message, payload=a.tolist()))
    n = a.shape[0]
    v = a[:, 2]
    if n and not np.isin(v, (-1, 0, 1, 2)).all():
        raise ValueError('compact cell value')
    head = encode_message(replace(message, payload=[]))[:_MESSAGE_HEADER.size]
    if n:
        d = np.diff(xy, axis=0, prepend=np.zeros((1, 2), dtype=np.int64)).reshape(-1)     # (dx0, dy0, dx1, dy1, ...)
        z = np.where(d >= 0, 2 * d, -2 * d - 1).astype(np.uint64)                         # 지그재그
        nb = np.ones(z.size, dtype=np.int64)
        t = z >> np.uint64(7)
        while t.any():
            nb += (t > 0)
            t >>= np.uint64(7)
        k = np.arange(int(nb.max()))
        groups = (z[:, None] >> (np.uint64(7) * k.astype(np.uint64))[None, :]) & np.uint64(127)
        cont = (k[None, :] < (nb[:, None] - 1)).astype(np.uint64) << np.uint64(7)
        coords = (groups | cont).astype(np.uint8)[k[None, :] < nb[:, None]].tobytes()
        codes = (v + 1).astype(np.uint8)
        pad = (-n) % 4
        if pad:
            codes = np.concatenate([codes, np.zeros(pad, dtype=np.uint8)])
        q = codes.reshape(-1, 4)
        values = (q[:, 0] | (q[:, 1] << 2) | (q[:, 2] << 4) | (q[:, 3] << 6)).astype(np.uint8).tobytes()
    else:
        coords = values = b''
    body = struct.pack('!I', n) + coords + values
    header = list(_MESSAGE_HEADER.unpack(head))
    header[0], header[-1] = b'COM2', len(body)
    return _MESSAGE_HEADER.pack(*header) + body


def encode_compact(message: Message) -> bytes:
    """MAP_DELTA: signed delta zigzag varints, packed 2-bit {-1,0,1,2} values.

    COM2 retains every original envelope field and replaces only magic/payload.
    Other message kinds retain their original canonical COM1 encoding.
    [Gen.3.8 v1.2] 칸이 정수 배열 (k, 3)이면 같은 바이트를 내는 배열 경로(``_encode_compact_array``)로 부호화한다.
    목록과 튜플은 원래 경로 그대로다.
    """
    if message.kind != MessageKind.MAP_DELTA:
        return encode_message(message)
    payload = message.payload
    if isinstance(payload, np.ndarray):
        return _encode_compact_array(message, payload)
    # [F1, X3b-06] 셀 목록을 먼저 검사하고 파이썬 정수로 바꾼 뒤 헤더를 만든다(넘파이 정수도 받는다).
    if not isinstance(payload, (list, tuple)):
        raise ValueError('compact MAP_DELTA payload must be a list of [x, y, value] cells')
    rows = []
    for row in payload:
        if (not isinstance(row, (list, tuple, np.ndarray)) or len(row) != 3
                or any(isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) for v in row)):
            raise ValueError('compact cells must be integer triples')
        rows.append([int(v) for v in row])
    original = encode_message(replace(message, payload=rows))
    coords, values = bytearray(), bytearray((len(rows)+3)//4)
    x0 = y0 = 0
    for i, (x, y, v) in enumerate(rows):
        if v not in (-1, 0, 1, 2):
            raise ValueError('compact cell value')
        for delta in (x-x0, y-y0):
            # [F1, X306] 디코더(최대 10바이트 varint)가 받는 범위로 인코더에서 명시적으로 제한한다.
            if not COMPACT_DELTA_MIN <= delta <= COMPACT_DELTA_MAX:
                raise ValueError('compact coordinate delta outside signed 64-bit range')
            coords.extend(_varint(2*delta if delta >= 0 else -2*delta-1))
        values[i//4] |= (v+1) << (2*(i % 4))
        x0, y0 = x, y
    body = struct.pack('!I', len(rows)) + coords + values
    header = list(_MESSAGE_HEADER.unpack(original[:_MESSAGE_HEADER.size]))
    header[0], header[-1] = b'COM2', len(body)
    return _MESSAGE_HEADER.pack(*header) + body


def decode_compact(data: bytes) -> Message:
    if data[:4] == b'COM1':
        return decode_message(data)
    h = _MESSAGE_HEADER.unpack(data[:_MESSAGE_HEADER.size])
    body = data[_MESSAGE_HEADER.size:]
    if h[0] != b'COM2' or h[1] != MessageKind.MAP_DELTA or len(body) != h[-1] or len(body) < 4:
        raise ValueError('invalid compact envelope')
    count = struct.unpack('!I', body[:4])[0]
    offset, x, y, rows = 4, 0, 0, []
    if count > len(body)//2:
        raise ValueError('invalid compact count')
    for _ in range(count):
        ds = []
        for _ in range(2):
            value = shift = 0
            while True:
                if offset >= len(body) or shift > 63:
                    raise ValueError('invalid varint')
                b = body[offset]
                offset += 1
                value |= (b & 127) << shift
                if b < 128:
                    break
                shift += 7
            ds.append(value//2 if value % 2 == 0 else -(value//2)-1)
        x, y = x+ds[0], y+ds[1]
        rows.append([x, y, 0])
    if len(body)-offset != (count+3)//4:
        raise ValueError('invalid packed values')
    for i, row in enumerate(rows):
        row[2] = ((body[offset+i//4] >> (2*(i % 4))) & 3)-1
    return Message(MessageKind(h[1]), *h[2:7], rows, *h[7:11])


#: [Gen.3.7] 노드 큐 규칙(명세 C7).
QUEUE_DISCIPLINES = ('fifo', 'strict_priority')

#: [Gen.3.7] 메타데이터 봉투(명세 20.1절). 표현 태그(본문 첫 바이트):
#:
#: * 0 = compact 칸 구역(기존 ``COM2`` 본문과 같음). 주 비교의 모든 팔.
#: * 1 = Shi-R(명세 9.4절): 칸 구역 = [x0 u16, y0 u16, x1 u16, y1 u16] [압축 길이 u32] [zlib 수준 6 바이트]. 상자는 칸 목록의
#:   AABB, 상자를 덮는 2의 거듭제곱 정사각형 위 Hilbert 순서로 **상자 안 칸만** 훑은 2비트 부호(자유 00, 점유 01, 미지 10,
#:   변화 없음 11)를 바이트마다 4개씩 앞(상위 비트)부터 묶는다. 목록에 없는 상자 안 칸은 변화 없음(11)이고, Shi 스냅샷
#:   메타(태그 6)를 단 메시지만 변화 없음 부호를 쓰지 않고 미지(10)로 채운다(3부호 스냅샷).
#: * 2 = 조밀 래스터 + zlib(민감도 S-REP-MO, 명세 13.1절): 칸 구역 배치는 1과 같고, 상자(칸 목록의 AABB, 한 타일의 칸이면 그
#:   타일 안) 안 칸을 행 우선(y 바깥, x 안쪽)으로 훑은 3부호(자유 00, 점유 01, 미지 10, 목록에 없는 칸은 미지), zlib 수준 1.
#:
#: 해독(1, 2): 자유와 점유 부호의 칸만 (y, x) 오름차순 칸 목록 ``[[x, y, v], ...]``로 돌려준다(자유 = 1, 점유 = -1). 미지와 변화
#: 없음은 병합에서 뺀다. 1, 2는 칸 값 {1, -1, 0}(0은 미지 부호)과 좌표 0~65535만 받는다. 정책은 ``RealisticTransport.enqueue``의
#: 키워드 전용 인자 ``representation``으로 고른다(메타가 있을 때만, 기본 0은 기존 바이트와 같다).
COM3_MAGIC = b'COM3'
COM3_REPR_COMPACT = 0
COM3_REPR_SHI_R = 1
COM3_REPR_RASTER_ZLIB = 2
COM3_REPRESENTATIONS = (COM3_REPR_COMPACT, COM3_REPR_SHI_R, COM3_REPR_RASTER_ZLIB)
COM3_META_MAX = 65535
#: 표현 1, 2 상자의 한 변 상한(칸). 넘으면 부호기는 ``ValueError``, 해독기는 ``Com3DecodeError``.
COM3_BOX_SIDE_MAX = 4096
_BOX_AREA = struct.Struct('!HHHHI')
_ZLIB_LEVEL = {COM3_REPR_SHI_R: 6, COM3_REPR_RASTER_ZLIB: 1}
_CODE_FREE, _CODE_OCC, _CODE_UNKNOWN, _CODE_UNCHANGED = 0, 1, 2, 3
_VALUE_CODE = {1: _CODE_FREE, -1: _CODE_OCC, 0: _CODE_UNKNOWN}
#: [Gen.3.7] 메타 태그별 배치(명세 20.1절 표, 감사 A-I1 B1). 값은 태그 바이트 뒤의 고정 길이이고, None은 태그 6(Shi 스냅샷)의
#: 가변 배치 [출처 수 u8, 출처마다 (출처 u8, 구간 수 u8(≤ 8), 구간마다 (시작 u16, 끝 u16))]다. 등록되지 않은 태그와 길이가
#: 맞지 않는 메타는 해독 오류다. ``sim2d_gen3.share_baselines.common.META_TAGS``와 같은 표다(시험이 대조한다).
#: [Gen.3.10] 태그 7(출처 구간, S6 설계 초안 2.4절)도 가변 배치 [구간 수 u8(≥ 1), 구간마다 (출처 u8, 칸 수 u16)]이다. 구간 칸 수의
#: 합은 본문 칸 수와 같아야 하고(``decode_com3``), 출처는 그래프 노드 수 미만이어야 한다(전송 계층의 재조립 직후 검사).
COM3_META_LAYOUT = {1: 3, 2: 8, 3: 4, 4: 4, 5: 3, 6: None, 7: None}
COM3_SNAPSHOT_TAG = 6
COM3_SNAPSHOT_MAX_RANGES = 8
COM3_ORIGIN_TAG = 7
_ORIGIN_RUN = struct.Struct('!BH')


class Com3DecodeError(ValueError):
    """``COM3`` 봉투의 형식 오류(표식, 표현, 메타 태그, 길이). 전송 계층은 재조립 직후 메시지를 폐기하고 ``decode_error``로
    센다(유일 전달 장부와 메타 장부에 올리지 않는다)."""


def check_com3_meta(meta: bytes) -> None:
    """메타 바이트의 태그와 태그별 길이를 검사한다(명세 20.1절). 틀리면 ``Com3DecodeError``."""
    if not meta:
        raise Com3DecodeError('COM3 metadata is empty')
    tag = meta[0]
    if tag not in COM3_META_LAYOUT:
        raise Com3DecodeError(f'COM3 metadata tag {tag} is not registered')
    size = COM3_META_LAYOUT[tag]
    if size is not None:
        if len(meta) != 1 + size:
            raise Com3DecodeError(f'COM3 metadata tag {tag} needs {size} bytes after the tag')
        return
    if tag == COM3_ORIGIN_TAG:                       # [Gen.3.10]
        origin_runs(meta)
        return
    if len(meta) < 2:
        raise Com3DecodeError('COM3 snapshot metadata without a source count')
    count, offset = meta[1], 2
    for _ in range(count):
        if offset + 2 > len(meta):
            raise Com3DecodeError('COM3 snapshot metadata truncated in a source entry')
        ranges = meta[offset + 1]
        if ranges > COM3_SNAPSHOT_MAX_RANGES:
            raise Com3DecodeError('COM3 snapshot metadata has more than 8 ranges for a source')
        offset += 2 + 4 * ranges
        if offset > len(meta):
            raise Com3DecodeError('COM3 snapshot metadata truncated in a range list')
    if offset != len(meta):
        raise Com3DecodeError('COM3 snapshot metadata length')


def origin_runs(meta: bytes, cells: Optional[int] = None, nodes: Optional[int] = None):
    """[Gen.3.10] 태그 7 메타를 [(출처, 칸 수), ...]로 푼다. 구간 수 0, 길이 불일치, 칸 수 0인 구간, ``cells``와 다른 칸 수
    합, ``nodes`` 이상인 출처는 ``Com3DecodeError``."""
    if len(meta) < 2 or meta[0] != COM3_ORIGIN_TAG:
        raise Com3DecodeError('COM3 origin metadata without a run count')
    count = meta[1]
    if count < 1 or len(meta) != 2 + _ORIGIN_RUN.size * count:
        raise Com3DecodeError('COM3 origin metadata length')
    runs = [_ORIGIN_RUN.unpack_from(meta, 2 + _ORIGIN_RUN.size * k) for k in range(count)]
    if any(n < 1 for _o, n in runs):
        raise Com3DecodeError('COM3 origin metadata has an empty run')
    if cells is not None and sum(n for _o, n in runs) != cells:
        raise Com3DecodeError('COM3 origin metadata cell count')
    if nodes is not None and any(o >= nodes for o, _n in runs):
        raise Com3DecodeError('COM3 origin metadata names a node outside the graph')
    return runs


def pack_origin_runs(runs: Sequence[Tuple[int, int]]) -> bytes:
    """[Gen.3.10] [(출처, 칸 수), ...]를 태그 7 메타 바이트로 싣는다(``origin_runs``의 역)."""
    runs = [(int(o), int(n)) for o, n in runs]
    if not 1 <= len(runs) <= 255 or any(not (0 <= o <= 255 and 1 <= n <= 65535) for o, n in runs):
        raise ValueError('origin runs need 1..255 runs of origin u8 and count 1..65535')
    return bytes([COM3_ORIGIN_TAG, len(runs)]) + b''.join(_ORIGIN_RUN.pack(o, n) for o, n in runs)


@lru_cache(maxsize=16)
def _hilbert_square(side: int):
    """한 변 ``side``(2의 거듭제곱) 정사각형의 Hilbert 순서 (x, y) 배열(표준 d2xy)."""
    d = np.arange(side * side, dtype=np.int64)
    x, y, t, s = np.zeros_like(d), np.zeros_like(d), d.copy(), 1
    while s < side:
        rx = 1 & (t // 2)
        ry = 1 & (t ^ rx)
        flip = (ry == 0) & (rx == 1)
        x = np.where(flip, s - 1 - x, x)
        y = np.where(flip, s - 1 - y, y)
        swap = ry == 0
        x, y = np.where(swap, y, x), np.where(swap, x, y)
        x, y, t, s = x + s * rx, y + s * ry, t // 4, s * 2
    x.setflags(write=False)
    y.setflags(write=False)
    return x, y


@lru_cache(maxsize=256)
def _box_order(width: int, height: int, representation: int):
    """상자 안 칸을 훑는 순서 (상자 기준 x, y). 표현 1은 Hilbert, 2는 행 우선."""
    if representation == COM3_REPR_SHI_R:
        side = 1 << max(0, (max(width, height) - 1).bit_length())
        hx, hy = _hilbert_square(side)
        keep = (hx < width) & (hy < height)
        ox, oy = hx[keep], hy[keep]
    else:
        oy, ox = np.divmod(np.arange(width * height, dtype=np.int64), width)
    ox.setflags(write=False)
    oy.setflags(write=False)
    return ox, oy


def _encode_box_area(payload, representation: int, meta: bytes) -> bytes:
    """표현 1, 2의 칸 구역(``COM3_REPR_*`` 설명의 배치)."""
    import zlib
    if not isinstance(payload, (list, tuple)):
        raise ValueError('COM3 box payload must be a list of [x, y, value] cells')
    rows = []
    for row in payload:
        if (not isinstance(row, (list, tuple, np.ndarray)) or len(row) != 3
                or any(isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) for v in row)):
            raise ValueError('COM3 box cells must be integer triples')
        x, y, v = (int(c) for c in row)
        if not (0 <= x <= 0xFFFF and 0 <= y <= 0xFFFF) or v not in _VALUE_CODE:
            raise ValueError('COM3 box cell outside u16 coordinates or values {1, -1, 0}')
        rows.append((x, y, _VALUE_CODE[v]))
    if rows:
        arr = np.asarray(rows, dtype=np.int64)
        x0, y0 = int(arr[:, 0].min()), int(arr[:, 1].min())
        x1, y1 = int(arr[:, 0].max()), int(arr[:, 1].max())
    else:
        arr = np.zeros((0, 3), dtype=np.int64)
        x0 = y0 = x1 = y1 = 0
    width, height = x1 - x0 + 1, y1 - y0 + 1
    if max(width, height) > COM3_BOX_SIDE_MAX:
        raise ValueError('COM3 box side above COM3_BOX_SIDE_MAX')
    flat = (arr[:, 1] - y0) * width + (arr[:, 0] - x0)
    if np.unique(flat).size != flat.size:
        raise ValueError('COM3 box cells repeat a coordinate')
    fill = _CODE_UNCHANGED
    if representation == COM3_REPR_RASTER_ZLIB or meta[:1] == bytes([COM3_SNAPSHOT_TAG]):
        fill = _CODE_UNKNOWN
    grid = np.full(width * height, fill, dtype=np.uint8)
    grid[flat] = arr[:, 2].astype(np.uint8)
    ox, oy = _box_order(width, height, representation)
    codes = grid[oy * width + ox]
    pad = (-codes.size) % 4
    if pad:
        codes = np.concatenate([codes, np.zeros(pad, dtype=np.uint8)])
    quads = codes.reshape(-1, 4)
    packed = (quads[:, 0] << 6) | (quads[:, 1] << 4) | (quads[:, 2] << 2) | quads[:, 3]
    z = zlib.compress(packed.astype(np.uint8).tobytes(), _ZLIB_LEVEL[representation])
    return _BOX_AREA.pack(x0, y0, x1, y1, len(z)) + z


def _decode_box_area(body: bytes, representation: int):
    """표현 1, 2의 칸 구역을 (칸 목록, 칸 구역 끝 위치)로 푼다. ``body``는 표현 바이트를 뺀 본문."""
    import zlib
    if len(body) < _BOX_AREA.size + 2:
        raise Com3DecodeError('COM3 box area too short')
    x0, y0, x1, y1, zlen = _BOX_AREA.unpack(body[:_BOX_AREA.size])
    if x1 < x0 or y1 < y0 or max(x1 - x0, y1 - y0) + 1 > COM3_BOX_SIDE_MAX:
        raise Com3DecodeError('COM3 box bounds')
    end = _BOX_AREA.size + zlen
    if end + 2 > len(body):
        raise Com3DecodeError('COM3 box compressed length')
    width, height = x1 - x0 + 1, y1 - y0 + 1
    expected = (width * height + 3) // 4
    try:
        inflater = zlib.decompressobj()
        packed = inflater.decompress(bytes(body[_BOX_AREA.size:end]), expected + 1)
        complete = inflater.eof and not inflater.unconsumed_tail and not inflater.unused_data
    except zlib.error:
        raise Com3DecodeError('COM3 box zlib') from None
    if not complete or len(packed) != expected:
        raise Com3DecodeError('COM3 box code count')
    raw = np.frombuffer(packed, dtype=np.uint8)
    codes = np.stack([(raw >> 6) & 3, (raw >> 4) & 3, (raw >> 2) & 3, raw & 3], axis=1).reshape(-1)[:width * height]
    if representation == COM3_REPR_RASTER_ZLIB and np.any(codes == _CODE_UNCHANGED):
        raise Com3DecodeError('COM3 raster uses the unchanged code')
    ox, oy = _box_order(width, height, representation)
    keep = codes <= _CODE_OCC
    xs, ys = ox[keep] + x0, oy[keep] + y0
    vs = np.where(codes[keep] == _CODE_FREE, 1, -1)
    order = np.lexsort((xs, ys))
    rows = [[int(x), int(y), int(v)] for x, y, v in zip(xs[order], ys[order], vs[order])]
    return rows, end


def encode_com3(message: Message, meta: bytes, representation: int = COM3_REPR_COMPACT) -> bytes:
    """``COM2``(compact) 봉투의 본문 앞에 표현 태그 1 B, 뒤에 메타 길이 u16과 메타 바이트를 붙인 ``COM3`` 봉투.

    머리 45 B는 ``COM2``와 같고 표식만 ``COM3``, 마지막 길이 필드는 새 본문 길이다. 모든 정수는 큰 엔디언. 표현 1, 2의 칸
    구역은 모듈의 ``COM3_REPR_*`` 설명을 따른다(모르는 표현은 ``ValueError``)."""
    if message.kind != MessageKind.MAP_DELTA:
        raise ValueError('COM3 carries map messages only')
    if representation not in COM3_REPRESENTATIONS or isinstance(representation, bool):
        raise ValueError(f'unknown COM3 representation {representation!r}')
    meta = bytes(meta)
    if not 1 <= len(meta) <= COM3_META_MAX:
        raise ValueError('COM3 metadata must be 1..65535 bytes')
    if meta[0] == COM3_ORIGIN_TAG and representation != COM3_REPR_COMPACT:     # [Gen.3.10] 칸 순서가 구간과 맞아야 한다
        raise ValueError('COM3 origin metadata (tag 7) needs the compact representation')
    if representation == COM3_REPR_COMPACT:
        com2 = encode_compact(message)
        body2 = com2[_MESSAGE_HEADER.size:]
        head = com2[:_MESSAGE_HEADER.size]
    else:
        body2 = _encode_box_area(message.payload, int(representation), meta)
        head = encode_message(replace(message, payload=[]))[:_MESSAGE_HEADER.size]
    body = bytes([representation]) + body2 + struct.pack('!H', len(meta)) + meta
    header = list(_MESSAGE_HEADER.unpack(head))
    header[0], header[-1] = COM3_MAGIC, len(body)
    return _MESSAGE_HEADER.pack(*header) + body


def decode_com3(data: bytes):
    """``COM3`` 봉투를 (메시지, 메타 바이트)로 푼다. 표식, 표현, 칸 구역, 메타 길이, 메타 태그와 태그별 길이(``check_com3_meta``)
    중 하나라도 틀리면 ``Com3DecodeError``."""
    if data[:4] != COM3_MAGIC or len(data) < _MESSAGE_HEADER.size + 1:
        raise Com3DecodeError('not a COM3 envelope')
    h = _MESSAGE_HEADER.unpack(data[:_MESSAGE_HEADER.size])
    body = data[_MESSAGE_HEADER.size:]
    if h[1] != MessageKind.MAP_DELTA or len(body) != h[-1]:
        raise Com3DecodeError('COM3 kind or length mismatch')
    if body[0] in (COM3_REPR_SHI_R, COM3_REPR_RASTER_ZLIB):
        rows, offset = _decode_box_area(body[1:], body[0])
        offset += 1
        mlen = struct.unpack('!H', body[offset:offset+2])[0]
        offset += 2
        if mlen < 1 or offset + mlen != len(body):
            raise Com3DecodeError('COM3 metadata length')
        meta = bytes(body[offset:offset+mlen])
        check_com3_meta(meta)
        if meta[0] == COM3_ORIGIN_TAG:               # [Gen.3.10] 상자 표현은 칸 순서를 바꾸므로 태그 7과 함께 쓰지 않는다
            raise Com3DecodeError('COM3 origin metadata on a box representation')
        return Message(MessageKind(h[1]), *h[2:7], rows, *h[7:11]), meta
    if body[0] != COM3_REPR_COMPACT:
        raise Com3DecodeError(f'COM3 representation {body[0]} is not supported')
    if len(body) < 1 + 4 + 2:
        raise Com3DecodeError('COM3 body too short')
    count = struct.unpack('!I', body[1:5])[0]
    offset, x, y, rows = 5, 0, 0, []
    if count > len(body):
        raise Com3DecodeError('COM3 cell count')
    for _ in range(count):
        ds = []
        for _ in range(2):
            value = shift = 0
            while True:
                if offset >= len(body) or shift > 63:
                    raise Com3DecodeError('COM3 varint')
                b = body[offset]
                offset += 1
                value |= (b & 127) << shift
                if b < 128:
                    break
                shift += 7
            ds.append(value//2 if value % 2 == 0 else -(value//2)-1)
        x, y = x+ds[0], y+ds[1]
        rows.append([x, y, 0])
    nvals = (count+3)//4
    if offset + nvals + 2 > len(body):
        raise Com3DecodeError('COM3 values')
    for i, row in enumerate(rows):
        row[2] = ((body[offset+i//4] >> (2*(i % 4))) & 3)-1
    offset += nvals
    mlen = struct.unpack('!H', body[offset:offset+2])[0]
    offset += 2
    if mlen < 1 or offset + mlen != len(body):
        raise Com3DecodeError('COM3 metadata length')
    meta = bytes(body[offset:offset+mlen])
    check_com3_meta(meta)
    if meta[0] == COM3_ORIGIN_TAG:                   # [Gen.3.10] 구간 칸 수의 합 = 본문 칸 수
        origin_runs(meta, cells=len(rows))
    return Message(MessageKind(h[1]), *h[2:7], rows, *h[7:11]), meta


CLASSIC_PROTOCOLS = ('e2e_message_arq', 'fragment_selective_repeat', 'hop_arq_only', 'unreliable')
LIKE_PROTOCOLS = ('tcp_like', 'dds_reliable_like')
PROTOCOL_NAMES = CLASSIC_PROTOCOLS + LIKE_PROTOCOLS
#: 종단 확인 응답(ACK)과 재전송 장부 ``_pending``를 쓰는 규약.
_ACK_PROTOCOLS = ('e2e_message_arq', 'fragment_selective_repeat', 'tcp_like')

#: 새 기준선 전용 필드. 기존 규약의 기록(해시, 사본)에서는 빼서 이전 기록과 같게 한다.
LIKE_FIELDS = ('tcp_initial_rto_s', 'tcp_min_rto_s', 'tcp_max_rto_s', 'tcp_clock_granularity_s', 'tcp_mss_bytes',
               'tcp_initial_cwnd_mss', 'tcp_give_up_s', 'durability', 'heartbeat_s', 'nack_response_delay_s', 'history_depth', 'lifespan_s',
               'replay_depth')


@dataclass(frozen=True)
class ProtocolConfig:
    """통신 규약 설정.

    ``tcp_like``는 TCP와 TCP 위의 MQTT QoS 1, 2의 동작을, ``dds_reliable_like``는 DDS/RTPS 신뢰 모드(ROS 2 ``reliable``
    QoS)의 동작을 모사한 기준선이다. 실제 구현이 아니다. 아래 값의 근거 표기: [규격]은 규격 문서의 값이나 규칙, [구현]은
    구현체 기본값과 같음, [임의]는 이 연구가 정한 값이며 규격 기본값도 구현체 기본값도 아니다. 대조 결과(RFC 6298, 5681,
    9293, OMG DDSI-RTPS v2.5, OMG DDS v1.4, ROS 2 rmw, Fast DDS, Cyclone DDS)는
    ``.tmp-overnight/handoff/lit/protocol_constants.md``에 있다.

    tcp_like에서 모사하지 않는 것: 빠른 재전송과 빠른 회복(중복 ACK는 메시지 단위 모사에 없다), SACK, 지연 ACK, 수신 창,
    MQTT 브로커 홉과 QoS 2의 4단계 핸드셰이크. dds_reliable_like에서 모사하지 않는 것: 조각(DATA_FRAG) 복구, 디스커버리
    트래픽, 하트비트 응답 지연(500 ms 규격 기본값, 모사에서는 즉시 응답).
    """
    name: str
    mtu: int = 1500
    ack_timeout_s: float = 2.0
    max_retries: int = 3
    queue_capacity_bytes: int = 1_000_000
    routing: str = 'etx'
    encoding: str = 'json'
    # ---- tcp_like (그 밖의 규약에서는 무시한다)
    tcp_initial_rto_s: float = 1.0          # [규격] RFC 6298 2.1: 초기 RTO 1초. 설정 가능
    tcp_min_rto_s: float = 1.0              # [규격] RFC 6298 2.4: 최소 1초(Linux 구현은 200 ms라 구현체와는 다름)
    tcp_max_rto_s: float = 60.0             # [규격] RFC 6298 2.5: 상한을 둘 경우 60초 이상
    tcp_clock_granularity_s: float = 0.1    # [임의] RFC 6298의 G. 규격이 값을 정하지 않음
    tcp_mss_bytes: int = 1460               # [임의] 이더넷 MTU 1500에서 IPv4와 TCP 헤더 40바이트를 뺀 관례값
    tcp_initial_cwnd_mss: int = 10          # [구현] RFC 6928의 10 MSS(미열람). RFC 5681 3.1의 규격값은 2~4 MSS
    # 포기 기준: 첫 전송 뒤 이 시간이 지나 시간 초과가 나면 메시지를 포기한다. [규격] RFC 9293 3.8.3의 R2(100초 이상).
    # None이면 시간 기준 대신 ``max_retries``(기존 규약과 같은 횟수 기준)를 쓴다.
    tcp_give_up_s: Optional[float] = 100.0
    # ---- dds_reliable_like (그 밖의 규약에서는 무시한다)
    heartbeat_s: float = 1.0                # [임의] 규격은 값을 정하지 않음, Fast DDS 3 s, Cyclone DDS 100 ms~8 s. 둘 사이의 값
    nack_response_delay_s: float = 0.2      # [규격] OMG DDSI-RTPS v2.5 8.4.7.1의 200 ms(구현체는 5~10 ms)
    history_depth: int = 32                 # [임의] 규격 기본 1, ROS 2 기본 10. 지도 메시지를 이력에 오래 두려고 크게 잡음
    lifespan_s: float = 60.0                # [임의] 규격과 ROS 2 기본은 무한. 유한 값은 최대 RTO(60초)와 같게 맞춘 선택
    replay_depth: int = 4                   # [임의] transient_local 모사: 합류나 회복 때 다시 보내는 최근 메시지 수
    # [임의] 'transient_local': 합류와 회복 때 이력을 다시 보낸다(지도 공유 설정). 'volatile': 다시 보내지 않는다
    # (ROS 2 기본 durability가 volatile이므로 기본 설정 변형은 'volatile'로 평가한다).
    durability: str = 'transient_local'
    # ---- [Gen.3.7] 노드 큐 규칙(명세 C7). 'fifo'(기본, 기존 동작) 또는 'strict_priority'(전송 ACK > 정책 제어 > 지도, 등급 안 FIFO,
    # 비선점, 입장은 용량 검사 먼저, 같은 홉 재시도 프레임은 등급과 무관하게 큐 맨 앞). 기본값은 기록과 해시에서 뺀다.
    queue_discipline: str = 'fifo'

    def __post_init__(self):
        if self.name not in PROTOCOL_NAMES:
            raise ValueError('protocol name')
        if self.routing not in ('etx', 'hops') or self.encoding not in ('json', 'compact'):
            raise ValueError('routing or encoding')
        TransportConfig(mtu=self.mtu, ack_timeout=self.ack_timeout_s,
                        max_retries=self.max_retries, queue_capacity_bytes=self.queue_capacity_bytes)
        for f in ('tcp_initial_rto_s', 'tcp_min_rto_s', 'tcp_max_rto_s', 'tcp_clock_granularity_s',
                  'heartbeat_s', 'nack_response_delay_s', 'lifespan_s'):
            v = getattr(self, f)
            if not math.isfinite(v) or v <= 0:
                raise ValueError(f'{f} must be finite and positive')
        for f in ('tcp_mss_bytes', 'tcp_initial_cwnd_mss', 'history_depth', 'replay_depth'):
            v = getattr(self, f)
            if not isinstance(v, int) or v < 1:
                raise ValueError(f'{f} must be a positive integer')
        if self.tcp_give_up_s is not None and (not math.isfinite(self.tcp_give_up_s) or self.tcp_give_up_s <= 0):
            raise ValueError('tcp_give_up_s must be None or finite and positive')
        if self.durability not in ('transient_local', 'volatile'):
            raise ValueError('durability')
        if self.tcp_min_rto_s > self.tcp_max_rto_s:
            raise ValueError('tcp_min_rto_s exceeds tcp_max_rto_s')
        if self.queue_discipline not in QUEUE_DISCIPLINES:
            raise ValueError(f'queue_discipline must be one of {QUEUE_DISCIPLINES}')


def protocol_record(protocol: ProtocolConfig) -> dict:
    """설정 기록(해시, 사본)용 사전. 기존 네 규약에서는 새 기준선 전용 필드를 뺀다(이전 기록과 같다)."""
    data = {f.name: getattr(protocol, f.name) for f in fields(protocol)}
    if protocol.name in CLASSIC_PROTOCOLS:
        for k in LIKE_FIELDS:
            data.pop(k, None)
    if data.get('queue_discipline') == 'fifo':        # [Gen.3.7] 기본 큐 규칙은 기록하지 않는다(기존 해시 보존)
        data.pop('queue_discipline')
    return data


def protocol_asdict(protocol: ProtocolConfig) -> dict:
    """[Gen.3.7] 에피소드 요약용 ``asdict``. 기본 큐 규칙('fifo')은 빼서 기존 요약과 같게 둔다."""
    data = asdict(protocol)
    if data.get('queue_discipline') == 'fifo':
        data.pop('queue_discipline')
    return data


class TcpConnection:
    """TCP 연결 하나(출발지, 목적지 쌍)의 RTO(RFC 6298)와 혼잡 창(RFC 5681)의 순수 상태 기계. 전송 계층과 독립이다."""

    ALPHA, BETA = 1/8, 1/4          # RFC 6298의 평활 계수(규격값, 미확인)

    def __init__(self, cfg: ProtocolConfig):
        self.mss = cfg.tcp_mss_bytes
        self.min_rto, self.max_rto = cfg.tcp_min_rto_s, cfg.tcp_max_rto_s
        self.granularity = cfg.tcp_clock_granularity_s
        self.srtt = self.rttvar = None
        self.rto = min(max(cfg.tcp_initial_rto_s, self.min_rto), self.max_rto)
        self.cwnd = float(cfg.tcp_initial_cwnd_mss * self.mss)
        self.ssthresh = math.inf
        self.outstanding = 0
        self.waiting = deque()
        self.inflight = set()
        self.last_loss_t = -math.inf
        self.timeouts = self.samples = 0

    def rtt_sample(self, r: float) -> None:
        """새 왕복 시간 표본 ``r``(초)로 SRTT, RTTVAR, RTO를 갱신한다. 시간 초과로 키운 RTO는 여기서 풀린다."""
        if self.srtt is None:
            self.srtt, self.rttvar = r, r/2
        else:
            self.rttvar = (1-self.BETA)*self.rttvar + self.BETA*abs(self.srtt-r)
            self.srtt = (1-self.ALPHA)*self.srtt + self.ALPHA*r
        self.rto = min(max(self.srtt + max(self.granularity, 4*self.rttvar), self.min_rto), self.max_rto)
        self.samples += 1

    def on_timeout(self, now: float, timer_start: float) -> bool:
        """시간 초과. 이미 반영한 손실 창(이번 손실 이전에 시작한 타이머)이면 무시하고 False를 돌려준다."""
        if timer_start < self.last_loss_t:
            return False
        self.ssthresh = max(self.outstanding/2, 2*self.mss)      # FlightSize/2, 하한 2 MSS
        self.cwnd = float(self.mss)                               # 손실 창 1 MSS
        self.rto = min(self.rto*2, self.max_rto)
        self.last_loss_t = now
        self.timeouts += 1
        return True

    def on_acked(self, nbytes: int) -> None:
        """응용 메시지 ``nbytes``가 확인됨. 메시지를 MSS 조각 수만큼의 확인으로 센다(슬로 스타트 +1 MSS, 혼잡 회피 +MSS^2/cwnd)."""
        for _ in range(max(1, math.ceil(nbytes/self.mss))):
            self.cwnd += self.mss if self.cwnd < self.ssthresh else self.mss*self.mss/self.cwnd

    def admits(self, size: int) -> bool:
        return self.outstanding == 0 or self.outstanding + size <= self.cwnd


class _DdsRecord:
    __slots__ = ('sn', 'key', 'message', 'encoded', 'created', 'count')

    def __init__(self, sn, key, message, encoded):
        self.sn, self.key, self.message, self.encoded = sn, key, message, encoded
        self.created, self.count = float(message.created_tick), 0


class RealisticTransport(CommTransport):
    def __init__(self, num_nodes: int, protocol: ProtocolConfig, profile: LinkProfile, seed: int = 0):
        if not isinstance(num_nodes, int) or num_nodes < 1:
            raise ValueError('num_nodes')
        super().__init__(np.zeros((num_nodes, num_nodes), bool),
                         TransportConfig(mtu=protocol.mtu, ack_timeout=protocol.ack_timeout_s,
                                         max_retries=protocol.max_retries,
                                         queue_capacity_bytes=protocol.queue_capacity_bytes, seed=seed))
        self.protocol, self.profile = protocol, profile
        self._state = None
        self._sizes, self._live, self._source_left, self._acked = {}, {}, {}, {}
        self._link_retries = 0
        self._ack_seq = 0
        self._unack_exhausted = set()
        self._contention = 0.
        self._loss_trials = self._loss_failures = 0
        self._tcp = protocol.name == 'tcp_like'
        self._dds = protocol.name == 'dds_reliable_like'
        self._tcp_conns, self._tcp_start, self._tcp_first, self._tcp_held = {}, {}, {}, 0
        self._tcp_rto_floors = {}
        self._dds_hist, self._dds_next, self._dds_acked, self._dds_got, self._dds_sn_of = {}, {}, {}, {}, {}
        self._dds_hb_on, self._dds_resend_set = set(), set()
        self._dds_comp = self._dds_ever = None
        self._dds_stats = Counter()
        # [Gen.3.7] 공통 기반(명세 5절 C4, C5, C7). 기본 설정에서는 모두 비어 있거나 꺼져 기존 경로와 같다.
        self._direct = set()                     # 직접 1홉 경로로 고정한 메시지 키(재전송과 ACK 포함)
        self._meta_in = {}                       # 이번 도착 반영 동안 유효한 수신 메타데이터(키 -> 바이트)
        self._strict = protocol.queue_discipline == 'strict_priority'

    def set_link_state(self, state: LinkState) -> None:
        n = len(self.adjacency)
        arrays = (state.dist_m, state.n_walls, state.snr_db, state.rate_bps, state.per_ref, state.adjacency)
        if any(a.shape != (n,n) for a in arrays):
            raise ValueError('link shape')
        if (not np.all(np.isfinite(state.rate_bps)) or np.any(state.rate_bps < 0)
                or not np.all(np.isfinite(state.per_ref)) or np.any((state.per_ref < 0) | (state.per_ref > 1))
                or not np.array_equal(state.adjacency, state.rate_bps > 0)
                or np.any(np.diag(state.adjacency))
                or not np.array_equal(state.rate_bps, state.rate_bps.T)
                or not np.array_equal(state.per_ref, state.per_ref.T)):
            raise ValueError('invalid symmetric link state')
        self._state = LinkState(state.t_s, *(a.copy() for a in arrays))
        self.adjacency = state.adjacency.copy()
        if self._dds and self.protocol.durability == 'transient_local':
            self._dds_on_link()

    def _direct_route(self, source, target):
        """[Gen.3.7] 직접 간선이 있고 속도가 0보다 크면 (출발, 도착), 아니면 빈 경로."""
        if self.adjacency[source, target] and self._state is not None and self._state.rate_bps[source, target] > 0:
            return (source, target)
        return ()

    def _route(self, source, target):
        heap, best = [(0., (source,))], {source: 0.}
        while heap:
            cost, path = heapq.heappop(heap)
            u = path[-1]
            if u == target:
                return path
            if cost > best[u] or (u != source and not self.forwarding_enabled[u]):
                continue
            for v in np.flatnonzero(self.adjacency[u]):
                v = int(v)
                rate = self._state.rate_bps[u,v] if self._state else 0
                if rate <= 0:
                    continue
                weight = 1. if self.protocol.routing == 'hops' else self.expected_airtime_cost(u, v)
                new = cost+weight
                if new < best.get(v, math.inf):
                    best[v] = new
                    heapq.heappush(heap, (new, path+(v,)))
        return ()

    def expected_airtime_cost(self, u: int, v: int) -> float:
        """routing='etx'의 링크 비용: 비트당 기대 공기시간(초/비트, ETT 근사). ETX(기대 전송 횟수)가 아니다."""
        rate = self._state.rate_bps[u, v] if self._state else 0
        if rate <= 0:
            return math.inf
        success = 1-self._state.per_ref[u, v]
        return 1/(rate*self.profile.mac_efficiency*max(success, 1e-12))

    #: 하위 호환 별칭(이름이 ETX로 불리던 비용). 값은 ``expected_airtime_cost``와 같다.
    etx_cost = expected_airtime_cost

    # ------------------------------------------------------------------ [I1] 읽기 전용 공개 접근자(상태를 바꾸지 않는다)
    def queued_bytes(self, node: int) -> int:
        """노드 ``node``의 송신 큐에 대기 중인 바이트(송신 중 프레임 제외). M7b ``queue`` 특징의 출처."""
        return int(self._queued_bytes[int(node)])

    def message_count(self) -> int:
        """지금까지 제출된(ACK가 아닌) 메시지 수. 제출 순서 장부의 길이."""
        return len(self._sizes)

    def message_keys(self, start: int = 0) -> list:
        """제출 순서 장부에서 ``start``번째부터의 메시지 키(``(origin, receiver, kind, seq, version)``) 목록.
        뒤에서부터 읽으므로 비용은 새 키 수에 비례한다."""
        total = len(self._sizes)
        new = total - int(start)
        if new <= 0:
            return []
        from itertools import islice
        return list(islice(reversed(self._sizes), new))[::-1]

    def message_state(self, key) -> str:
        """``"pending"``(종단 ACK 대기), ``"exhausted"``(재전송 소진, ACK 없음), ``"done"``(그 밖: ACK 받음 또는 ACK 없는 규약)."""
        key = tuple(key)
        if key in self._pending:
            return "pending"
        if key in self._unack_exhausted:
            return "exhausted"
        return "done"

    def message_outcomes(self, origin: int) -> tuple:
        """원점 ``origin``이 보낸 메시지의 (ACK 받음, 재전송 소진, 대기) 수. 종단 ACK가 있는 규약
        (``e2e_message_arq``, ``fragment_selective_repeat``)에서만 뜻이 있다(그 밖의 규약은 모두 "ACK 받음"으로 센다)."""
        acked = exhausted = pending = 0
        for key in self._sizes:
            if int(key[0]) != int(origin):
                continue
            state = self.message_state(key)
            if state == "pending":
                pending += 1
            elif state == "exhausted":
                exhausted += 1
            else:
                acked += 1
        return acked, exhausted, pending

    def frame_loss_probability(self, u: int, v: int, size_bytes: int) -> float:
        """한 프레임의 손실 확률. ``profile.fixed_frame_loss``가 있으면 크기 무관 고정값(원본 규칙),
        없으면 ``1-(1-PER_ref)**(size/per_ref_bytes)``."""
        if self.profile.fixed_frame_loss is not None:
            return float(self.profile.fixed_frame_loss)
        return 1-(1-self._state.per_ref[u, v])**(size_bytes/self.profile.per_ref_bytes)

    def _encode(self, message):
        return encode_compact(message) if self.protocol.encoding == 'compact' else encode_message(message)

    # ------------------------------------------------------------------ [Gen.3.7] 메타데이터 접근자(명세 C5)
    def delivered_meta(self, key):
        """이번 도착 반영에서 받은 ``COM3`` 지도 메시지의 메타 바이트(없으면 None). 받은 바이트에서 해독한 값이다."""
        return self._meta_in.get(tuple(key))

    def clear_delivered_meta(self) -> None:
        """환경이 한 마이크로스텝의 도착 반영을 끝내면 부른다(메타의 유효 수명 끝)."""
        if self._meta_in:
            self._meta_in.clear()

    def is_direct(self, key) -> bool:
        return tuple(key) in self._direct

    def enqueue(self, message: Message, direct: bool = False, meta: Optional[bytes] = None, *,
                representation: int = COM3_REPR_COMPACT, tcp_rto_floor_s: Optional[float] = None,
                release_payload: bool = False) -> bool:
        """메시지를 제출한다. [Gen.3.7] ``direct=True``면 경로를 직접 간선 (송신자, 수신자)로 고정하고(재전송, TCP 대기창,
        전송 ACK 포함, 간선이 없으면 ``no_route``) ``meta``가 있으면 지도 메시지를 ``COM3`` 봉투(compact 인코딩 전용)로 싣는다.
        키워드 전용 ``representation``은 ``COM3`` 칸 구역의 표현 태그(0 compact, 1 Shi-R, 2 조밀 래스터 + zlib, 모듈의
        ``COM3_REPR_*`` 설명)이며 메타가 있을 때만 0이 아닐 수 있다. ``tcp_rto_floor_s``는 송신자가 요청한
        메시지별 재전송 대기 하한이며 TCP 최대 RTO로 자른다. ``release_payload=True``면 지도 메시지를 바이트로 부호화한 뒤
        전송 계층이 붙잡는 사본(미결 장부, 큐, 송신 이벤트)에서 칸 목록을 비운다. 재전송과 큐는 ``encoded``만 읽으므로 동작은
        같고, 칸당 약 100 B인 파이썬 목록 대신 부호화 길이(칸당 약 2 B)만 남는다. ``dds_reliable_like``는 이력 재생에서
        ``message.payload``를 읽으므로 이 옵션을 무시한다. 호출자가 가진 원래 메시지 객체는 바뀌지 않는다."""
        if tcp_rto_floor_s is not None and (
                isinstance(tcp_rto_floor_s, bool) or not self._tcp or message.kind == MessageKind.ACK
                or not math.isfinite(tcp_rto_floor_s) or tcp_rto_floor_s <= 0):
            raise ValueError('tcp_rto_floor_s requires a positive finite value and a TCP data or control message')
        if representation not in COM3_REPRESENTATIONS or isinstance(representation, bool):
            raise ValueError(f'unknown COM3 representation {representation!r}')
        if representation != COM3_REPR_COMPACT and meta is None:
            raise ValueError('COM3 representations 1 and 2 need map metadata')
        if meta is not None:
            if self.protocol.encoding != 'compact':
                raise ValueError('map metadata (COM3) requires the compact encoding')
            encoded = encode_com3(message, meta, representation)
        else:
            encoded = self._encode(message)
        if release_payload and message.kind == MessageKind.MAP_DELTA and not self._dds:
            message = replace(message, payload=())
        if direct:
            self._direct.add(self._key(message))
        if message.fragment_index != 0 or message.fragment_count != 1:
            raise ValueError('enqueue requires complete message')
        if message.created_tick > self.now or message.sender == message.receiver:
            raise ValueError('future creation or same endpoint')
        if not all(0 <= n < len(self.adjacency) for n in (message.origin, message.sender, message.receiver)):
            raise ValueError('node outside graph')
        key = self._key(message)
        if message.kind != MessageKind.ACK:
            if key in self._submitted:
                raise ValueError('message identity already submitted')
            self._submitted.add(key)
            self._sizes[key] = len(encoded)
            if self.protocol.name in _ACK_PROTOCOLS:
                self._pending[key] = [message, encoded, 0]
                self._acked[key] = set()
            if self._tcp:
                if tcp_rto_floor_s is not None:
                    self._tcp_rto_floors[key] = min(tcp_rto_floor_s, self.protocol.tcp_max_rto_s)
                return self._tcp_submit(key, message, encoded)
            if self._dds:
                return self._dds_publish(key, message, encoded)
        return self._send(message, encoded, 0, True)

    def _frames(self, encoded):
        if len(encoded) <= self.protocol.mtu:
            return [encoded]
        limit = self.protocol.mtu-12
        chunks = [encoded[i:i+limit] for i in range(0, len(encoded), limit)]
        return [_FRAGMENT_HEADER.pack(b'FRG1', i, len(chunks))+c for i,c in enumerate(chunks)]

    def _send(self, message, encoded, attempt, generated=False):
        key, frames = self._key(message), self._frames(encoded)
        if generated:
            self._generated += sum(map(len, frames))
        indices = [i for i in range(len(frames)) if not (
            self.protocol.name == 'fragment_selective_repeat' and i in self._acked.get(key, set()))]
        if self._direct and key in self._direct:             # [Gen.3.7] 직접 간선만(우회 금지)
            route = self._direct_route(message.sender, message.receiver)
        else:
            route = self._route(message.sender, message.receiver)
        if not route or len(route)-1 > message.ttl:
            self._drops['no_route' if not route else 'ttl'] += 1
            self._schedule_timeout(message, attempt)
            return False
        if message.kind != MessageKind.ACK:
            self._source_left[(key, attempt)] = len(indices)
        accepted = True
        for i in indices:
            packet = (message, frames[i], route, 0, attempt, i, len(frames), 0)
            self._live[key] = self._live.get(key, 0)+1
            if not self._queue(packet):
                accepted = False
        return accepted

    def _schedule_timeout(self, message, attempt):
        key = self._key(message)
        if key in self._pending:
            wait = self._tcp_timer(key) if self._tcp else self.protocol.ack_timeout_s
            self._event(self.now+wait, 'timeout', (key, attempt))

    def _source_done(self, p):
        if p[3] != 0 or p[0].kind == MessageKind.ACK:
            return
        key = (self._key(p[0]), p[4])
        self._source_left[key] -= 1
        if self._source_left[key] == 0:
            del self._source_left[key]
            self._schedule_timeout(p[0], p[4])

    def _end_packet(self, p):
        key = self._key(p[0])
        self._live[key] -= 1

    def _queue(self, p):
        node, size = p[2][p[3]], len(p[1])
        if self._queued_bytes[node]+size > self.protocol.queue_capacity_bytes:
            self._drops['overflow'] += 1
            self._source_done(p)
            self._end_packet(p)
            return False
        if self._strict:                                     # [Gen.3.7] 엄격 우선: 같은 등급 이하 항목 뒤, 더 낮은 등급 앞
            queue, cls = self._queues[node], self._queue_class(p[0])
            pos = len(queue)
            while pos > 0 and queue[pos-1][0] is not None and self._queue_class(queue[pos-1][1][0]) > cls:
                pos -= 1
            queue.insert(pos, (self.now, p))
        else:
            self._queues[node].append((self.now, p))
        self._queued_bytes[node] += size
        self._start(node)
        return True

    def _start(self, node):
        while not self._busy[node] and self._queues[node]:
            queued, p = self._queues[node].popleft()
            size, nxt = len(p[1]), p[2][p[3]+1]
            self._queued_bytes[node] -= size
            if queued is not None:                # None: same-hop retry after backoff, wait already recorded
                self._waits.append(self.now-queued)
            if not self.adjacency[node,nxt] or self._state.rate_bps[node,nxt] <= 0:
                self._drops['link_down'] += 1
                self._source_done(p)
                self._end_packet(p)
                continue
            self._busy[node] = True
            k = sum(j != node and (self._busy[j] or bool(self._queues[j])) and
                    self._state.dist_m[node,j] <= self.profile.cs_range_m
                    for j in range(len(self.adjacency))) if self.profile.cs_range_m > 0 else 0
            base = 8*size/(self._state.rate_bps[node,nxt]*self.profile.mac_efficiency)
            self._contention += base*k
            finish = self.now+base*(1+k)
            per = self.frame_loss_probability(node, nxt, size)
            self._attempted += size
            self._radio.append((self.now, finish))
            self._event(finish, 'finish', (p, per))

    def advance(self, now_s: float) -> None:
        if not math.isfinite(now_s) or now_s < self.now:
            raise ValueError('clock must be finite and monotonic')
        while self._events and self._events[0][0] <= now_s:
            self.now, _, kind, value = heapq.heappop(self._events)
            if kind == 'timeout':
                key, attempt = value
                pending = self._pending.get(key)
                if pending is not None and pending[2] == attempt:
                    if self._tcp:
                        self._tcp_on_timeout(key)
                    if self._tcp and self.protocol.tcp_give_up_s is not None:
                        retry = self.now-self._tcp_first.get(key, self.now) < self.protocol.tcp_give_up_s
                    else:
                        retry = attempt < self.protocol.max_retries
                    if retry:
                        pending[2] += 1
                        self._retries += 1
                        self._send(*pending)
                    else:
                        self._drops['retry_exhausted'] += 1
                        self._unack_exhausted.add(key)
                        del self._pending[key]
                        if self._tcp:
                            self._tcp_leave(key)
                continue
            if kind == 'dds_hb':
                self._dds_heartbeat(value)
                continue
            if kind == 'dds_resend':
                self._dds_resend(value)
                continue
            if kind == 'backoff':
                # [F1, X3b-03] 같은 홉 재시도는 큐 앞으로 돌아간다(순서 보존). 대기 시간 재기록과 용량 재검사는 없다.
                p = value
                node = p[2][p[3]]
                self._busy[node] = False
                self._queues[node].appendleft((None, p))
                self._queued_bytes[node] += len(p[1])
                self._start(node)
                continue
            p, per = value
            message, frame, route, hop, attempt, index, count, retry = p
            node, nxt = route[hop:hop+2]
            self._busy[node] = False
            down = not self.adjacency[node,nxt]
            self._loss_trials += 1
            lost = not down and self._rng.random() < per
            if down:
                self._drops['link_down'] += 1
            elif lost:
                self._drops['loss'] += 1
                self._loss_failures += 1
                if self.protocol.name != 'unreliable' and retry < self.profile.max_link_retries:
                    self._link_retries += 1
                    delay = self.profile.backoff_slot_s * int(self._rng.integers(1, 2**(retry+1)+1))
                    self._busy[node] = True
                    self._event(self.now+delay, 'backoff', p[:-1]+(retry+1,))
                    continue
            self._source_done(p)
            if down or lost:
                self._end_packet(p)
            else:
                self._received += len(frame)
                if hop+1 < len(route)-1:
                    if self.forwarding_enabled[nxt]:
                        self._queue((message, frame, route, hop+1, attempt, index, count, 0))
                    else:
                        self._drops['forwarding_disabled'] += 1
                        self._end_packet(p)
                else:
                    self._arrive(p)
                    self._end_packet(p)
            self._start(node)
        self.now = float(now_s)

    @staticmethod
    def _queue_class(message) -> int:
        """[Gen.3.7] 엄격 우선 큐 등급: 0 전송 ACK, 1 정책 제어(지도 아닌 종류), 2 지도."""
        if message.kind == MessageKind.ACK:
            return 0
        return 2 if message.kind == MessageKind.MAP_DELTA else 1

    def _ack(self, message, payload):
        # Fragment ACKs must never share reassembly identities across indices.
        self._ack_seq += 1
        ack = Message(MessageKind.ACK, message.receiver, message.receiver, message.sender,
                      self._ack_seq, self.now, payload, message.payload_version, message.ttl)
        if self._direct and self._key(message) in self._direct:   # [Gen.3.7] direct 메시지의 ACK도 역방향 직접 간선
            self._direct.add(self._key(ack))
        self._send(ack, encode_message(ack), 0, True)

    def _arrive(self, p):
        message, frame, route, hop, attempt, index, count, retry = p
        key = self._key(message)
        selective = self.protocol.name == 'fragment_selective_repeat' and message.kind != MessageKind.ACK
        if selective:
            self._ack(message, {'key': list(key), 'index': index, 'count': count})
        partkey = (key, 0 if selective else attempt)
        parts = self._parts.setdefault(partkey, {})
        parts[index] = frame if count == 1 else frame[12:]
        if len(parts) != count:
            return
        encoded = b''.join(parts[i] for i in range(count))
        del self._parts[partkey]
        meta = None
        # [Gen.3.7] 공통 디코더(감사 A-I1 B1): 재조립 직후 표식, 표현, 메타 태그와 길이를 확인하고, 틀린 메시지는 유일 전달
        # 장부(_seen, _delivered)와 메타 장부에 올리기 전에 폐기해 decode_error로 센다. 정상 봉투의 경로와 바이트는 그대로다.
        try:
            if encoded[:4] == COM3_MAGIC:                    # 메타데이터 봉투(명세 20.1절)
                decoded, meta = decode_com3(encoded)
                if meta[0] == COM3_ORIGIN_TAG:               # [Gen.3.10] 출처는 그래프 노드여야 한다
                    origin_runs(meta, nodes=len(self.adjacency))
            else:
                decoded = decode_compact(encoded)
        except (ValueError, struct.error):
            self._drops['decode_error'] += 1
            return
        if decoded.kind == MessageKind.ACK:
            payload = decoded.payload
            if isinstance(payload, dict) and 'dds' in payload:
                self._dds_control_rx(decoded)
            elif isinstance(payload, dict):
                target = tuple(payload['key'])
                if target in self._pending or target in self._unack_exhausted:
                    self._acked[target].add(payload['index'])
                    if len(self._acked[target]) == payload['count']:
                        self._pending.pop(target, None)
                        self._unack_exhausted.discard(target)
            else:
                if self._tcp:
                    self._tcp_on_ack(tuple(payload))
                self._pending.pop(tuple(payload), None)
                self._unack_exhausted.discard(tuple(payload))
            return
        if self._dds:
            sn = self._dds_sn_of.get(key)
            if sn is not None:
                self._dds_got.setdefault((message.origin, message.receiver), set()).add(sn)
        if key not in self._seen:
            self._seen.add(key)
            self._goodput += len(encoded)
            self._latencies.append(self.now-decoded.created_tick)
            self._delivered.append(decoded)
            if meta is not None:
                self._meta_in[key] = meta
        if self.protocol.name in ('e2e_message_arq', 'tcp_like'):
            self._ack(message, list(key))

    # ------------------------------------------------------------------ tcp_like (RFC 6298 RTO, RFC 5681 혼잡 제어 모사)
    def _tcp_conn(self, key) -> TcpConnection:
        pair = (key[0], key[1])
        conn = self._tcp_conns.get(pair)
        if conn is None:
            conn = self._tcp_conns[pair] = TcpConnection(self.protocol)
        return conn

    def tcp_connection(self, origin: int, receiver: int):
        """읽기 전용: 연결 (``origin``, ``receiver``)의 상태 기계. 없으면 None."""
        return self._tcp_conns.get((int(origin), int(receiver)))

    # ------------------------------------------------------------------ [Gen.3.7] S3 하이브리드 접근자(명세 10.2, 10.3절)
    def rtt_estimate(self, origin: int, receiver: int):
        """읽기 전용: 연결 (``origin``, ``receiver``)의 RFC 6298 표본 추정 ``(SRTT, RTTVAR)``(초). 연결이 없거나 왕복 표본이
        아직 없으면 None. 재전송하지 않은 메시지의 왕복만 표본이므로(Karn) 시간 초과의 지수 후퇴로 키운 RTO가 들어가지 않는다.
        ``tcp_like``가 아닌 규약은 연결이 없어 항상 None이다. 상태를 바꾸지 않는다."""
        conn = self._tcp_conns.get((int(origin), int(receiver)))
        if conn is None or conn.srtt is None:
            return None
        return float(conn.srtt), float(conn.rttvar)

    def abandon(self, key, *, wait_for_source: bool = False, tcp_stall_s: Optional[float] = None) -> bool:
        """출발지가 자기 미결 메시지 하나를 포기한다(명세 10.2절). 종단 확인을 기다리는(``pending``) 키에만 동작한다:
        ``_pending``에서 빼고 ``_unack_exhausted``에 넣고 폐기 사유 ``abandoned``를 1 올린다(상태는 ``exhausted``). ``tcp_like``이면
        연결 송신 대기열(``conn.waiting``)에 있던 메시지는 대기열에서 지워 처음 송신이 일어나지 않게 하고, 송신 중
        (``conn.inflight``)이면 미결 바이트를 풀고(``_tcp_leave``와 같은 처리) 대기열을 방출한다. 이미 큐에 들어간 프레임은
        기본적으로 그대로 진행한다. ``wait_for_source=True``면 현재 시도의 출발지 프레임이 큐, 송신 또는 링크 재시도 대기에
        남은 동안 False를 반환하고 창을 유지한다. ``tcp_stall_s``를 주면 첫 TCP 재전송까지 기다린 뒤, 현재 시도의
        출발지 처리 완료부터 정책 정지 문턱과 메시지별 RTO 하한 중 긴 시간만큼 기다린다.
        늦은 확인은 상태를 ``done``으로 바꾸고 TCP 표본에는 반영하지 않는다.
        ``pending``이 아닌 키(모르는 키,
        확인된 키, 소진된 키, 종단 확인이 없는 규약의 키)는 False를 돌려주고 아무것도 바꾸지 않는다. 부르지 않으면 기존 경로와
        같고 ``drop_reasons``에 ``abandoned`` 키가 생기지 않는다."""
        if tcp_stall_s is not None and (
                isinstance(tcp_stall_s, bool) or not math.isfinite(tcp_stall_s) or tcp_stall_s < 0):
            raise ValueError('tcp_stall_s must be a non-negative finite number')
        key = tuple(key)
        pending = self._pending.get(key)
        if pending is None or ((wait_for_source or tcp_stall_s is not None) and (key, pending[2]) in self._source_left):
            return False
        if tcp_stall_s is not None:
            started = self._tcp_start.get(key)
            retry_grace_s = max(tcp_stall_s, self._tcp_rto_floors.get(key, 0.0))
            if pending[2] == 0 or started is None or self.now - started < retry_grace_s:
                return False
        del self._pending[key]
        self._unack_exhausted.add(key)
        self._drops['abandoned'] += 1
        if self._tcp:
            conn = self._tcp_conns.get((key[0], key[1]))
            if conn is not None:
                if key in conn.inflight:
                    self._tcp_leave(key)
                else:
                    for pos, item in enumerate(conn.waiting):
                        if item[0] == key:
                            del conn.waiting[pos]
                            break
                    self._tcp_start.pop(key, None)
                    self._tcp_first.pop(key, None)
                    self._tcp_rto_floors.pop(key, None)
                    self._tcp_pump(conn)
        return True

    def _tcp_submit(self, key, message, encoded) -> bool:
        conn = self._tcp_conn(key)
        conn.waiting.append((key, message, encoded))
        accepted = self._tcp_pump(conn)
        if key not in accepted:
            self._tcp_held += 1
        return accepted.get(key, True)

    def _tcp_pump(self, conn: TcpConnection) -> dict:
        """연결별 송신 대기열에서 ``미결 바이트 + 메시지 크기 <= cwnd``(미결 0이면 항상)인 메시지를 순서대로 내보낸다."""
        accepted = {}
        while conn.waiting and conn.admits(len(conn.waiting[0][2])):
            key, message, encoded = conn.waiting.popleft()
            conn.outstanding += len(encoded)
            conn.inflight.add(key)
            accepted[key] = self._send(message, encoded, 0, True)
        return accepted

    def _tcp_timer(self, key) -> float:
        """응답 대기 타이머를 시작한다(마지막 조각을 보낸 시각). 반환값은 연결의 현재 RTO."""
        self._tcp_start[key] = self.now
        self._tcp_first.setdefault(key, self.now)
        return max(self._tcp_conn(key).rto, self._tcp_rto_floors.get(key, 0.0))

    def _tcp_on_timeout(self, key) -> None:
        self._tcp_conn(key).on_timeout(self.now, self._tcp_start.get(key, self.now))

    def _tcp_on_ack(self, key) -> None:
        pending = self._pending.get(key)
        if pending is None:
            return
        conn = self._tcp_conn(key)
        if pending[2] == 0 and key in self._tcp_start:          # Karn: 재전송한 메시지의 왕복 시간은 표본이 아니다
            conn.rtt_sample(self.now-self._tcp_start[key])
        conn.on_acked(len(pending[1]))
        del self._pending[key]
        self._tcp_leave(key)

    def _tcp_leave(self, key) -> None:
        conn = self._tcp_conn(key)
        self._tcp_start.pop(key, None)
        self._tcp_first.pop(key, None)
        self._tcp_rto_floors.pop(key, None)
        if key in conn.inflight:
            conn.inflight.discard(key)
            conn.outstanding -= self._sizes[key]
        self._tcp_pump(conn)

    # ------------------------------------------------------------------ dds_reliable_like (RTPS 신뢰 모드 모사, 메시지 단위)
    def _dds_publish(self, key, message, encoded) -> bool:
        """처음 전송은 best-effort로 즉시 보내고, 이력(keep-last)에 넣고, 하트비트 타이머를 켠다."""
        pair = (message.origin, message.receiver)
        self._dds_purge(pair)
        sn = self._dds_next.get(pair, 0)+1
        self._dds_next[pair] = sn
        hist = self._dds_hist.setdefault(pair, deque(maxlen=self.protocol.history_depth))
        if len(hist) == hist.maxlen:
            self._dds_stats['evicted'] += 1
        hist.append(_DdsRecord(sn, key, message, encoded))
        self._dds_sn_of[key] = sn
        self._dds_arm(pair)
        return self._send(message, encoded, 0, True)

    def _dds_arm(self, pair) -> None:
        if pair not in self._dds_hb_on:
            self._dds_hb_on.add(pair)
            self._event(self.now+self.protocol.heartbeat_s, 'dds_hb', pair)

    def _dds_purge(self, pair) -> None:
        """수명(lifespan)이 지난 메시지를 이력에서 뺀다. 빠진 메시지는 다시 보내지 않는다."""
        hist = self._dds_hist.get(pair)
        if not hist:
            return
        life = self.protocol.lifespan_s
        keep = [r for r in hist if self.now-r.created <= life]
        if len(keep) != len(hist):
            self._dds_stats['expired'] += len(hist)-len(keep)
            hist.clear()
            hist.extend(keep)

    def _dds_control(self, sender, receiver, payload, ttl) -> None:
        self._ack_seq += 1
        m = Message(MessageKind.ACK, sender, sender, receiver, self._ack_seq, self.now, payload, 1, ttl)
        self._send(m, encode_message(m), 0, True)

    def _dds_heartbeat(self, pair) -> None:
        self._dds_hb_on.discard(pair)
        self._dds_purge(pair)
        hist = self._dds_hist.get(pair)
        if not hist or self._dds_acked.get(pair, 0) >= hist[-1].sn:
            return
        self._dds_control(pair[0], pair[1], {'dds': 'hb', 'first': hist[0].sn, 'last': hist[-1].sn}, hist[-1].message.ttl)
        self._dds_stats['heartbeats'] += 1
        self._dds_arm(pair)

    def _dds_control_rx(self, decoded) -> None:
        payload = decoded.payload
        if payload['dds'] == 'hb':                                   # 수신자: 빠진 번호를 찾아 ACKNACK
            pair = (decoded.origin, decoded.receiver)
            got = self._dds_got.get(pair, ())
            first, last = int(payload['first']), int(payload['last'])
            missing = [sn for sn in range(first, last+1) if sn not in got]
            base = missing[0] if missing else last+1
            self._dds_control(decoded.receiver, decoded.origin, {'dds': 'an', 'base': base, 'missing': missing}, decoded.ttl)
            self._dds_stats['acknacks'] += 1
        elif payload['dds'] == 'an':                                 # 송신자: 요청받은 번호만 지연 뒤 재전송
            pair = (decoded.receiver, decoded.origin)
            self._dds_acked[pair] = max(self._dds_acked.get(pair, 0), int(payload['base'])-1)
            hist = self._dds_hist.get(pair)
            for sn in payload['missing']:
                tag = (pair, int(sn))
                if tag not in self._dds_resend_set and hist and any(r.sn == sn for r in hist):
                    self._dds_resend_set.add(tag)
                    self._event(self.now+self.protocol.nack_response_delay_s, 'dds_resend', tag)
            if hist and self._dds_acked[pair] < hist[-1].sn:
                self._dds_arm(pair)

    def _dds_retransmit(self, rec) -> None:
        rec.count += 1
        self._retries += 1
        self._dds_stats['resends'] += 1
        self._send(rec.message, rec.encoded, rec.count)

    def _dds_resend(self, tag) -> None:
        self._dds_resend_set.discard(tag)
        pair, sn = tag
        self._dds_purge(pair)                                        # 수명이 지난 메시지는 요청이 와도 보내지 않는다
        for rec in self._dds_hist.get(pair, ()):
            if rec.sn == sn:
                self._dds_retransmit(rec)
                break

    def _dds_on_link(self) -> None:
        """링크 상태가 바뀔 때 연결 성분을 비교한다. 같은 성분이 새로 된 (송신자, 수신자) 쌍에는 이력의 최근 분을 다시
        보낸다(transient_local 모사). 첫 호출은 기준선이라 다시 보내지 않는다."""
        n = len(self.adjacency)
        comp = np.full(n, -1)
        label = 0
        for s in range(n):
            if comp[s] >= 0:
                continue
            comp[s] = label
            stack = [s]
            while stack:
                u = stack.pop()
                for v in np.flatnonzero(self.adjacency[u]):
                    if comp[v] < 0:
                        comp[v] = label
                        stack.append(int(v))
            label += 1
        conn = comp[:, None] == comp[None, :]
        if self._dds_comp is None:
            self._dds_comp, self._dds_ever = comp, conn.copy()
            return
        joined = conn & ~(self._dds_comp[:, None] == self._dds_comp[None, :])
        np.fill_diagonal(joined, False)
        ever = self._dds_ever
        for w in sorted({p[0] for p, h in self._dds_hist.items() if h}):
            for r in np.flatnonzero(joined[w]):
                self._dds_replay(w, int(r), first_meeting=not bool(ever[w, r]))
        self._dds_ever = ever | conn
        self._dds_comp = comp

    def _dds_replay(self, w: int, r: int, first_meeting: bool) -> None:
        pair, depth = (w, r), self.protocol.replay_depth
        self._dds_purge(pair)
        hist = self._dds_hist.get(pair)
        if hist:                                                     # 연결 회복: 아직 확인되지 않은 최근 메시지를 다시 보낸다
            acked = self._dds_acked.get(pair, 0)
            for rec in [x for x in hist if x.sn > acked][-depth:]:
                self._dds_retransmit(rec)
                self._dds_stats['replays'] += 1
            self._dds_arm(pair)
        elif first_meeting:                                          # 새 이웃: 송신자가 다른 수신자에게 보낸 최근 메시지를 사본으로 보낸다
            cands = {}
            for (pw, pr) in sorted(self._dds_hist):
                if pw != w or pr == r:
                    continue
                self._dds_purge((pw, pr))
                for rec in self._dds_hist[(pw, pr)]:
                    cands.setdefault((int(rec.message.kind), rec.message.payload_version, rec.created,
                                      repr(rec.message.payload)), rec)
            for rec in sorted(cands.values(), key=lambda x: (x.created, x.sn))[-depth:]:
                m = replace(rec.message, receiver=r)
                key = self._key(m)
                if key in self._submitted:
                    continue
                encoded = self._encode(m)
                self._submitted.add(key)
                self._sizes[key] = len(encoded)
                self._dds_publish(key, m, encoded)
                self._dds_stats['replays'] += 1

    def metrics(self) -> dict:
        """응용 봉투 장부: 생성 = 고유 전달 + 최종 폐기 + 미결, ACK/재전송 제외.

        미결은 큐, 송신, 재조립, 종단 재시도 대기를 포함한다. 최종 폐기는
        미전달이고 살아 있는 데이터 사본과 종단 재시도가 모두 없는 경우다.
        원본 wire 지표와 이 장부를 혼합하지 않는다. *_ticks 호환 키도 초다.
        """
        result = super().metrics()
        result['unacknowledged_backlog'] += len(self._unack_exhausted)
        alive = {r.key for h in self._dds_hist.values() for r in h} if self._dds else ()
        dropped = sum(size for key,size in self._sizes.items()
                      if key not in self._seen and not self._live.get(key, 0) and key not in self._pending
                      and key not in alive)
        generated = sum(self._sizes.values())
        rates = self._state.rate_bps[self.adjacency] if self._state else np.array([])
        pers = self._state.per_ref[self.adjacency] if self._state else np.array([])
        result.update(encoding=self.protocol.encoding, time_unit='seconds',
                      link_rate_bps=sorted(rates.tolist()), mean_per_ref=float(pers.mean()) if len(pers) else 0.,
                      contention_extra_s=self._contention, link_down_drops=self._drops['link_down'],
                      link_retry_count=self._link_retries, loss_trials=self._loss_trials,
                      loss_failures=self._loss_failures, queue_wait_s=list(self._waits),
                      end_to_end_latency_s=list(self._latencies),
                      latency_mean_s=float(np.mean(self._latencies)) if self._latencies else 0.,
                      latency_max_s=max(self._latencies, default=0.),
                      app_bytes_generated=generated, app_bytes_delivered=self._goodput,
                      app_bytes_dropped=dropped, app_bytes_in_flight=generated-self._goodput-dropped,
                      undelivered_bytes=generated-self._goodput)
        if self._tcp:
            result.update(tcp_timeouts=sum(c.timeouts for c in self._tcp_conns.values()),
                          tcp_rtt_samples=sum(c.samples for c in self._tcp_conns.values()),
                          tcp_held_messages=self._tcp_held, tcp_connections=len(self._tcp_conns))
        if self._dds:
            result.update({f'dds_{k}': int(self._dds_stats[k]) for k in
                           ('heartbeats', 'acknacks', 'resends', 'replays', 'expired', 'evicted')})
        return result




