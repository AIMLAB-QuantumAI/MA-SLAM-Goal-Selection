"""[Gen.3.8 v1.2] 지도 메시지 배열 부호화 경로의 결과 불변 시험(사전등록 12절 11항).

배열 경로는 세 곳이다. (1) ``transport.encode_compact``는 칸이 정수 배열 (k, 3)이면 numpy로 부호화한다. (2)
``common.canonical_cells_array``와 ``BaselinePolicy._send_map``의 배열 분기. (3) δ-CRDT의 ``_interval_cells``와
``_full_state``가 배열을 돌려준다. 같은 칸을 목록으로 준 원래 경로와 바이트, 오류, 전달, 지표가 모두 같아야 한다.
"""
import numpy as np
import pytest

from sim2d.comm import Message, MessageKind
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


def _scenario(monkeypatch, protocol, force_list, seed):
    """δ-CRDT 4대, 링크와 관측을 무작위로 바꾸며 40초. ``force_list``면 v1.1 이전처럼 칸을 목록으로 넘긴다."""
    if force_list:
        arr_interval, arr_full = dc._interval_cells, dc.DeltaCrdtPolicy._full_state
        monkeypatch.setattr(dc, "_interval_cells", lambda parts: arr_interval(parts).tolist())
        monkeypatch.setattr(dc.DeltaCrdtPolicy, "_full_state", lambda self, env, i: arr_full(self, env, i).tolist())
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
               beliefs=f.beliefs.copy(), peak=f.policy.peak_store_cells)
    if force_list:
        monkeypatch.undo()
    array_maps = sum(isinstance(m.payload, np.ndarray) for m, _ in f.maps_sent())
    return out, array_maps


@pytest.mark.parametrize("protocol", ["e2e_message_arq", "tcp_like", "hop_arq_only", "dds_reliable_like"])
@pytest.mark.parametrize("seed", [0, 1])
def test_dcrdt_array_path_keeps_messages_bytes_and_metrics(monkeypatch, protocol, seed):
    new, new_arrays = _scenario(monkeypatch, protocol, False, seed)
    old, old_arrays = _scenario(monkeypatch, protocol, True, seed)
    assert old_arrays == 0                                    # 원래 경로: 목록만
    if protocol == "dds_reliable_like":
        assert new_arrays == 0                                # DDS 이력 재생은 목록으로 받는다
    else:
        assert new_arrays > 0                                 # 비교가 의미 있으려면 배열 경로가 실제로 쓰여야 한다
    assert new["counts"]["full_state_sends"] > 0 and new["counts"]["delta_sends"] > 0
    for key in ("sent", "sizes", "metrics", "counts", "peak"):
        assert new[key] == old[key], key
    assert np.array_equal(new["beliefs"], old["beliefs"])
