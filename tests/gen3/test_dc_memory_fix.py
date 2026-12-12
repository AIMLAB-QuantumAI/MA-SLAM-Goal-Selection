"""[Gen.3.8] DC 메모리 수정의 동작 불변 시험(사전등록 v1.1 12절 10항).

수정은 세 곳이다. (1) ``RealisticTransport.enqueue(release_payload=True)``는 부호화한 뒤 전송 계층이 붙잡는 사본에서 칸
목록을 비운다(기존 방법의 ``_send_map``만 넘긴다). (2) δ-CRDT 장부 항목을 int32 배열로 보관한다. (3) 확인 전 구간의 칸을
``_interval_cells``로 합친다. 셋 다 보내는 바이트, 전달되는 메시지, 장부 값과 순서를 바꾸지 않아야 한다.
"""
import numpy as np
import pytest

from sim2d.comm import Message, MessageKind
from sim2d_gen3.link_model import LinkModel
from sim2d_gen3.link_profiles import get_profile
from sim2d_gen3.share_baselines.common import canonical_cells, pack_meta
from sim2d_gen3.share_baselines.delta_crdt import _interval_cells, _pack
from sim2d_gen3.transport import ProtocolConfig, RealisticTransport

CHAIN = np.array([[0, 0], [40, 0], [80, 0]])        # 0-1과 1-2는 50칸 안, 0-2는 밖
GRID = np.zeros((2, 100), int)


def _cells(k, rng):
    return [[int(x), int(y), int(v)] for x, y, v in
            zip(rng.integers(0, 60, 40 * k), rng.integers(0, 60, 40 * k), rng.integers(0, 3, 40 * k))]


def _transport_copies(tr):
    """전송 계층이 붙잡고 있는 메시지 사본(확인 대기와 큐의 패킷)."""
    copies = [rec[0] for rec in tr._pending.values()]
    copies += [pkt[0] for q in tr._queues for _t, pkt in q]
    return [m for m in copies if m.kind == MessageKind.MAP_DELTA]


def _scenario(protocol, release, profile="loss30", seed=3):
    p = get_profile(profile)
    tr = RealisticTransport(3, protocol, p, seed)
    tr.set_link_state(LinkModel(p, 3).update(CHAIN, GRID, 0.0))
    rng = np.random.default_rng(0)
    held, seen_copies = [], []
    for k in range(1, 6):
        multi = Message(MessageKind.MAP_DELTA, 0, 0, 2, 10 + k, float(tr.now), canonical_cells(_cells(k, rng)))
        direct = Message(MessageKind.MAP_DELTA, 0, 0, 1, 20 + k, float(tr.now), canonical_cells(_cells(k, rng)))
        tr.enqueue(multi, release_payload=release)
        held.append(multi)
        if protocol.encoding == "compact":                       # COM3 메타 봉투는 compact 부호화에서만 쓴다
            tr.enqueue(direct, direct=True, meta=pack_meta("dcrdt_delta", k), release_payload=release)
            held.append(direct)
        seen_copies += _transport_copies(tr)                     # 보낸 직후 전송 계층이 붙잡은 사본
        tr.advance(tr.now + 1.0)
    for _ in range(90):
        tr.advance(tr.now + 1.0)
    delivered = [(m.kind, m.origin, m.sender, m.receiver, m.seq, m.payload) for m in tr._delivered]
    return tr, delivered, held, seen_copies


@pytest.mark.parametrize("encoding", ["compact", "json"])
@pytest.mark.parametrize("name", ["e2e_message_arq", "tcp_like", "hop_arq_only"])
def test_release_payload_keeps_bytes_deliveries_and_metrics(name, encoding):
    a, da, held_a, copies_a = _scenario(ProtocolConfig(name, encoding=encoding), False)
    b, db, held_b, copies_b = _scenario(ProtocolConfig(name, encoding=encoding), True)
    # 비교가 의미 있으려면 해제가 실제로 일어나야 한다: 해제한 쪽의 사본은 모두 비었고, 해제하지 않은 쪽은 칸을 갖는다
    assert copies_b and all(m.payload == () for m in copies_b)
    assert copies_a and all(len(m.payload) > 0 for m in copies_a)
    assert da == db and len(da) > 0
    assert a.metrics() == b.metrics()
    assert a._sizes == b._sizes
    assert [m.payload for m in held_a] == [m.payload for m in held_b]          # 호출자의 원래 메시지는 그대로다
    assert all(len(m.payload) > 0 for m in held_b)


def test_release_payload_empties_transport_copies_of_map_messages():
    tr = RealisticTransport(3, ProtocolConfig("e2e_message_arq"), get_profile("loss30"), 0)
    tr.set_link_state(LinkModel(get_profile("loss30"), 3).update(CHAIN, GRID, 0.0))
    m = Message(MessageKind.MAP_DELTA, 0, 0, 2, 1, 0.0, [[1, 2, 1], [3, 2, 1]])
    tr.enqueue(m, release_payload=True)
    held = [rec[0] for rec in tr._pending.values()]
    assert held and all(x.payload == () for x in held)
    assert m.payload == [[1, 2, 1], [3, 2, 1]]
    plain = RealisticTransport(3, ProtocolConfig("e2e_message_arq"), get_profile("loss30"), 0)
    plain.set_link_state(LinkModel(get_profile("loss30"), 3).update(CHAIN, GRID, 0.0))
    plain.enqueue(m)
    assert all(rec[0].payload == m.payload for rec in plain._pending.values())


def test_release_payload_is_ignored_by_dds_history_replay():
    tr = RealisticTransport(3, ProtocolConfig("dds_reliable_like"), get_profile("loss30"), 0)
    tr.set_link_state(LinkModel(get_profile("loss30"), 3).update(CHAIN, GRID, 0.0))
    m = Message(MessageKind.MAP_DELTA, 0, 0, 1, 1, 0.0, [[1, 2, 1]])
    tr.enqueue(m, release_payload=True)
    recs = [r for h in tr._dds_hist.values() for r in h]
    assert recs and all(r.message.payload == m.payload for r in recs)


def test_interval_cells_equals_canonical_concatenation():
    rng = np.random.default_rng(7)
    for _ in range(200):
        parts = [_pack(_cells(int(rng.integers(0, 3)), rng)) for _ in range(int(rng.integers(0, 6)))]
        old = canonical_cells([cell for part in parts for cell in part.tolist()])
        new = _interval_cells(parts)                          # [Gen.3.8 v1.2] 배열로 돌려준다
        assert isinstance(new, np.ndarray) and new.shape[1:] == (3,)
        assert new.tolist() == old
        assert canonical_cells(new.tolist()) == new.tolist()  # _send_map의 정규화가 다시 바꾸지 않는다


def test_pack_keeps_row_count_and_values():
    cells = [[5, 1, 2], [0, 0, 1], [5, 1, 0]]
    arr = _pack(cells)
    assert arr.dtype == np.int32 and arr.shape == (3, 3) and len(arr) == len(cells)
    assert arr.tolist() == cells
    assert _pack([]).shape == (0, 3)
