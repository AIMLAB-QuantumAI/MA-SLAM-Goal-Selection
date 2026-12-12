"""[Gen.3.8 v1.2] 지도 메시지 배열 부호화 경로의 결과 불변 시험(사전등록 12절 11항).

배열 경로는 세 곳이다. (1) ``transport.encode_compact``는 칸이 정수 배열 (k, 3)이면 numpy로 부호화한다. (2)
``common.canonical_cells_array``와 ``BaselinePolicy._send_map``의 배열 분기. (3) δ-CRDT의 ``_interval_cells``와
``_full_state``가 배열을 돌려준다. 보장 범위는 정수 (k, 3) 배열과 유효한 머리이며, 이 범위에서 같은 칸을 목록으로 준 원래
경로와 바이트, 오류, 전달, 지표가 모두 같아야 한다. 범위 밖 배열은 다른 바이트를 내지 않고 예외를 낸다(감사 v1.2 MINOR-1~3).
"""
from dataclasses import replace

import numpy as np
import pytest

from sim2d.comm import Message, MessageKind
from sim2d_gen3 import transport as T
from sim2d_gen3.share_baselines import common as C
from sim2d_gen3.share_baselines import delta_crdt as dc
from sim2d_gen3.share_baselines.common import canonical_cells, canonical_cells_array, pack_meta
from sim2d_gen3.transport import (COM3_REPR_COMPACT, decode_compact, decode_com3, encode_com3, encode_compact)

from .baseline_fake import BaselineFake


def _msg(payload, seq=7, tick=3.5):
    return Message(MessageKind.MAP_DELTA, 2, 2, 5, seq, tick, payload)


def _random_cells(rng, n, lo, hi, dtype):
    xy = rng.integers(lo, hi, size=(n, 2), dtype=np.int64)
    v = rng.integers(-1, 3, size=(n, 1), dtype=np.int64)
    return np.concatenate([xy, v], axis=1).astype(dtype)


RANGES = [(0, 60), (0, 70_000), (-500, 500), (-(2**40), 2**40), (-(2**60), 2**60)]


@pytest.mark.parametrize("lo,hi", RANGES)
def test_array_encoding_matches_list_encoding_bytes(lo, hi):
    rng = np.random.default_rng(abs(lo) % 97 + 11)
    for n in [0, 1, 2, 3, 4, 5, 7, 64, 333, 5000]:
        for dtype in (np.int64, np.int32):
            if dtype is np.int32 and (lo < -(2**31) or hi > 2**31):
                continue
            arr = _random_cells(rng, n, lo, hi, dtype)
            a = encode_compact(_msg(arr))
            b = encode_compact(_msg(arr.tolist()))
            assert a == b
            assert decode_compact(a).payload == arr.astype(np.int64).tolist()
            meta = pack_meta("dcrdt_delta", n + 1)
            assert encode_com3(_msg(arr), meta, COM3_REPR_COMPACT) == encode_com3(_msg(arr.tolist()), meta, COM3_REPR_COMPACT)
            back, got = decode_com3(encode_com3(_msg(arr), meta, COM3_REPR_COMPACT))
            assert back.payload == arr.astype(np.int64).tolist() and got == meta


def test_array_encoding_other_integer_dtypes_and_fallback():
    rng = np.random.default_rng(3)
    small = _random_cells(rng, 50, 0, 200, np.int64)
    for dtype in (np.int8, np.int16, np.uint8, np.uint16, np.uint32, np.uint64):
        arr = small.copy()
        if np.issubdtype(dtype, np.unsignedinteger):           # 부호 없는 자료형: 값은 {0, 1, 2}만
            arr[:, 2] = np.clip(arr[:, 2], 0, 2)
        arr = arr.astype(dtype)                                # int8은 좌표가 감겨도 두 경로가 같은 값을 받는다
        assert encode_compact(_msg(arr)) == encode_compact(_msg(arr.tolist()))
    big = np.array([[2**61, 3, 1], [-(2**62), 5, 0], [7, 2**62, -1]], dtype=np.int64)   # 상한 밖: 목록 경로로 넘긴다
    assert encode_compact(_msg(big)) == encode_compact(_msg(big.tolist()))
    ubig = np.array([[2**62 + 5, 1, 1], [4, 2, 0]], dtype=np.uint64)
    assert encode_compact(_msg(ubig)) == encode_compact(_msg(ubig.tolist()))
    over = np.array([[2**63 + 5, 1, 1], [4, 2, 0]], dtype=np.uint64)  # 차분이 부호 있는 64비트 밖: 두 경로가 같은 오류
    assert _err(over) == _err(over.tolist()) == "compact coordinate delta outside signed 64-bit range"


def _err(payload):
    with pytest.raises(ValueError) as e:
        encode_compact(_msg(payload))
    return str(e.value)


def test_array_encoding_errors_match_list_errors():
    bad_value = np.array([[1, 2, 1], [3, 4, 5]], dtype=np.int64)
    assert _err(bad_value) == _err(bad_value.tolist()) == "compact cell value"
    floats = np.array([[1.0, 2.0, 1.0]])
    assert _err(floats) == _err(floats.tolist()) == "compact cells must be integer triples"
    bools = np.array([[True, False, True]])
    assert _err(bools) == _err(bools.tolist()) == "compact cells must be integer triples"
    pairs = np.array([[1, 2], [3, 4]], dtype=np.int64)
    assert _err(pairs) == _err(pairs.tolist()) == "compact cells must be integer triples"
    with pytest.raises(ValueError):                           # 머리 검사(created_tick)는 배열 경로에서도 한다
        encode_compact(Message(MessageKind.MAP_DELTA, 0, 0, 1, 1, float("nan"), np.zeros((0, 3), np.int64)))


def test_canonical_cells_array_matches_canonical_cells():
    rng = np.random.default_rng(5)
    for _ in range(300):
        n = int(rng.integers(0, 400))
        arr = _random_cells(rng, n, 0, int(rng.integers(1, 40)), np.int32)     # 좁은 범위라 같은 칸이 자주 겹친다
        got = canonical_cells_array(arr)
        assert got.dtype == np.int64 and got.shape[1:] == (3,)
        assert got.tolist() == canonical_cells(arr.tolist())
        assert canonical_cells_array(got).tolist() == got.tolist()
    assert canonical_cells_array(np.zeros((0, 3), np.int32)).shape == (0, 3)
    with pytest.raises(ValueError):
        canonical_cells_array(np.array([[1.5, 2.0, 1.0]]))


def _msg_err(message):
    with pytest.raises(ValueError) as e:
        encode_compact(message)
    return str(e.value)


def test_array_errors_match_list_errors_for_header_faults_with_valid_cells():
    """보장 범위(정수 (k, 3) 배열)에서는 머리 오류도 같은 문구다. 머리 오류와 값 오류가 함께 있으면 두 경로의 검사 순서가 달라
    문구가 다를 수 있으나 DC는 유효한 머리만 만든다(사전등록 12절 11항, 감사 v1.2 MINOR-1)."""
    cells = np.array([[1, 2, 1], [3, 4, -1]], dtype=np.int64)
    for bad, text in ((dict(created_tick=float("nan")), "created_tick must be finite and nonnegative"),
                      (dict(created_tick=-1.0), "created_tick must be finite and nonnegative"),
                      (dict(fragment_index=3), "invalid fragment information")):
        assert _msg_err(replace(_msg(cells), **bad)) == _msg_err(replace(_msg(cells.tolist()), **bad)) == text


def test_array_path_outside_scope_raises_instead_of_encoding_differently():
    """보장 범위 밖 배열(빈 비정형, 빈 실수, 객체, 0차원)에서 배열 경로는 목록 경로와 다른 바이트를 내지 않고 ValueError를 낸다
    (감사 v1.2 MINOR-1의 (나), (다)). DC는 이런 배열을 넘기지 않는다(아래 시나리오의 범위 검사)."""
    for arr in (np.zeros((0, 4), np.int64), np.zeros((0, 2), np.int64), np.zeros((0,), np.int64),
                np.zeros((0, 3), np.float64), np.array([[1, 2, 1]], dtype=object), np.array(5, dtype=np.int64)):
        with pytest.raises(ValueError):
            encode_compact(_msg(arr))


def _full_state_ref(self, env, i):
    """ae7e043(v1.2 이전)의 ``_full_state`` 목록 내포를 그대로 옮긴 독립 기준(감사 v1.2 MINOR-3)."""
    belief = np.asarray(env.beliefs[i])
    ys, xs = np.nonzero(belief != env.UNKNOWN)
    return [[int(x), int(y), int(belief[y, x])] for y, x in zip(ys, xs)]


def _interval_cells_ref(parts):
    """정렬 경로와 독립인 기준: 항목을 순서대로 이어 ``canonical_cells``로 정리한다(``test_dc_memory_fix``와 같은 기준)."""
    return canonical_cells([cell for part in parts for cell in dc._pack(part).tolist()])


def _scenario(monkeypatch, protocol, force_list, seed):
    """δ-CRDT 4대, 링크와 관측을 무작위로 바꾸며 40초. ``force_list``면 v1.2 이전처럼 칸을 목록으로 넘기고, 그 목록은 원래 코드(위 두
    기준)로 만든다. 전송 계층이 부호화한 바이트를 모두 모으고, 배열 경로에 들어온 칸의 자료형과 모양도 모은다."""
    if force_list:
        monkeypatch.setattr(dc, "_interval_cells", _interval_cells_ref)
        monkeypatch.setattr(dc.DeltaCrdtPolicy, "_full_state", _full_state_ref)
    wire, encoded_arrays, canon_inputs = [], [], []
    enc_compact, enc_com3, canon = T.encode_compact, T.encode_com3, C.canonical_cells_array

    def rec_compact(message):
        if isinstance(message.payload, np.ndarray):
            encoded_arrays.append(message.payload)
        out = enc_compact(message)
        wire.append(out)
        return out

    def rec_com3(message, meta, representation=COM3_REPR_COMPACT):
        out = enc_com3(message, meta, representation)
        wire.append(out)
        return out

    def rec_canon(cells):
        canon_inputs.append((np.asarray(cells).dtype, np.asarray(cells).shape))
        return canon(cells)

    monkeypatch.setattr(T, "encode_compact", rec_compact)
    monkeypatch.setattr(T, "encode_com3", rec_com3)
    monkeypatch.setattr(C, "canonical_cells_array", rec_canon)
    rng = np.random.default_rng(seed)
    f = BaselineFake(4, protocol=protocol, rate=2e4, period_s=1.0)
    pairs_all = [(0, 1), (1, 2), (2, 3), (0, 2), (1, 3)]
    f.links(pairs_all[:3])
    for i in range(4):
        f.sense(i, [(int(x), int(y)) for x, y in rng.integers(0, 64, size=(30, 2))])
    f.open()
    for t in range(40):
        if t % 5 == 0:
            k = int(rng.integers(1, len(pairs_all) + 1))
            f.links([pairs_all[j] for j in sorted(rng.choice(len(pairs_all), size=k, replace=False))])
        i = int(rng.integers(0, 4))
        f.sense(i, [(int(x), int(y)) for x, y in rng.integers(0, 64, size=(int(rng.integers(0, 60)), 2))],
                value=int(rng.choice([1, -1])))
        f.tick()
    sent = [(m.kind, m.sender, m.receiver, m.seq,
             np.asarray(m.payload).tolist() if isinstance(m.payload, np.ndarray) else m.payload,
             kw.get("meta")) for m, kw in f.sent]
    tr = f.transport
    out = dict(sent=sent, sizes=dict(tr._sizes), metrics=tr.metrics(), counts=dict(f.policy.counts),
               beliefs=f.beliefs.copy(), peak=f.policy.peak_store_cells, wire=wire)
    monkeypatch.undo()
    array_maps = sum(isinstance(m.payload, np.ndarray) for m, _ in f.maps_sent())
    return out, array_maps, encoded_arrays, canon_inputs


@pytest.mark.parametrize("protocol", ["e2e_message_arq", "tcp_like", "hop_arq_only", "dds_reliable_like"])
@pytest.mark.parametrize("seed", [0, 1])
def test_dcrdt_array_path_keeps_messages_bytes_and_metrics(monkeypatch, protocol, seed):
    new, new_arrays, new_encoded, new_canon = _scenario(monkeypatch, protocol, False, seed)
    old, old_arrays, old_encoded, old_canon = _scenario(monkeypatch, protocol, True, seed)
    assert old_arrays == 0 and not old_encoded and not old_canon      # 원래 경로: 목록만
    if protocol == "dds_reliable_like":
        assert new_arrays == 0 and not new_encoded            # DDS 이력 재생은 목록으로 받는다
    else:
        assert new_arrays > 0 and new_encoded                 # 비교가 의미 있으려면 배열 경로가 실제로 쓰여야 한다
    assert new_canon                                          # DDS에서도 칸 정리는 배열 경로를 지난다
    # 보장 범위: DC가 넘기는 칸은 정수 (k, 3) 배열이고(정리 전 int32 또는 int64, 정리 뒤 int64) 좌표는 0 이상 2^60 이하다
    assert all(dt in (np.dtype(np.int32), np.dtype(np.int64)) and len(sh) == 2 and sh[1] == 3 for dt, sh in new_canon)
    for a in new_encoded:
        assert a.dtype == np.int64 and a.ndim == 2 and a.shape[1] == 3
        assert a.size == 0 or (int(a[:, :2].min()) >= 0 and int(a[:, :2].max()) <= 2**60
                               and bool(np.isin(a[:, 2], (-1, 0, 1, 2)).all()))
    assert new["counts"]["full_state_sends"] > 0 and new["counts"]["delta_sends"] > 0
    assert new["wire"]                                        # 부호화 바이트를 실제로 모았다
    for key in ("sent", "sizes", "metrics", "counts", "peak", "wire"):
        assert new[key] == old[key], key
    assert np.array_equal(new["beliefs"], old["beliefs"])
