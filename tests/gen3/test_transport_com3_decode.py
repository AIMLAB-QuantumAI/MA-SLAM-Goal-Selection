"""[Gen.3.7] 공통 전송 수신부의 ``COM3`` 해독 검사(감사 A-I1 B1, 명세 5절 C5와 20.1절).

재조립 직후 공통 디코더가 표식, 표현, 메타 태그, 태그별 고정 길이, 태그 6(Shi 스냅샷)의 출처·구간 배열 길이를 확인하고, 틀린
메시지를 유일 전달 장부와 메타 장부에 올리기 전에 폐기해 ``decode_error``로 세는지 실제 수신 경로(``RealisticTransport``와
``Gen3Env._gen3_apply_delivered``)에서 확인한다.
"""
import struct

import pytest

from sim2d import comm as _comm
from sim2d_gen3.share_baselines.common import META_TAGS, pack_meta
from sim2d_gen3.transport import (COM3_META_LAYOUT, Com3DecodeError, check_com3_meta, decode_com3, encode_com3,
                                  encode_compact)

from .baseline_fake import FREE, BaselineFake

CELLS = [[3, 4, FREE], [5, 4, FREE]]
BAD_META = {
    "unregistered tag ff": b"\xff\x01",
    "unregistered tag 0": b"\x00\x01\x02",
    "tag 5 short": b"\x05\x01",
    "tag 1 long": pack_meta("marble_diff", 1, 2) + b"\x00",
    "tag 2 short": pack_meta("mocha_payload", 1, 2, 3, 4, 5)[:-1],
    "tag 3 long": pack_meta("dcrdt_delta", 7) + b"\x00",
    "tag 6 without count": b"\x06",
    "tag 6 truncated range": bytes([6, 1, 3, 2]) + struct.pack("!HH", 1, 1) + b"\x00\x02",
    "tag 6 truncated entry": bytes([6, 2, 3, 1]) + struct.pack("!HH", 1, 1) + b"\x04",
    "tag 6 nine ranges": bytes([6, 1, 3, 9]) + struct.pack("!HH", 1, 1) * 9,
    "tag 6 trailing byte": bytes([6, 1, 3, 1]) + struct.pack("!HH", 1, 1) + b"\x00",
}
GOOD_META = [pack_meta("marble_diff", 3, 513), pack_meta("mocha_payload", 9, 1, 2, 300, 999), pack_meta("dcrdt_delta", 5),
             pack_meta("dcrdt_full", 6), pack_meta("shi_package", 2, 40), bytes([6, 0]),
             bytes([6, 2, 0, 1]) + struct.pack("!HH", 1, 4) + bytes([3, 8]) + struct.pack("!HH", 1, 1) * 8]


def _map(sender, receiver, seq, cells=CELLS):
    return _comm.Message(_comm.MessageKind.MAP_DELTA, sender, sender, receiver, seq, 0.0, [list(c) for c in cells])


def test_com3_meta_layout_matches_common_tags():
    for name, (tag, fmt) in META_TAGS.items():
        assert tag in COM3_META_LAYOUT
        assert COM3_META_LAYOUT[tag] == (None if fmt is None else struct.calcsize(fmt))
    assert set(COM3_META_LAYOUT) == {tag for tag, _fmt in META_TAGS.values()}


@pytest.mark.parametrize("label", sorted(BAD_META))
def test_com3_decoder_rejects_bad_meta(label):
    meta = BAD_META[label]
    with pytest.raises(Com3DecodeError):
        check_com3_meta(meta)
    data = encode_com3(_map(0, 1, 1), meta)          # the encoder only bounds the length, the decoder checks the tag
    with pytest.raises(Com3DecodeError):
        decode_com3(data)


def test_com3_decoder_accepts_registered_meta():
    for meta in GOOD_META:
        check_com3_meta(meta)
        back, got = decode_com3(encode_com3(_map(0, 1, 1), meta))
        assert back.payload == CELLS and got == meta


@pytest.mark.parametrize("label", ["unregistered tag ff", "tag 6 truncated range", "tag 6 nine ranges", "tag 5 short"])
def test_bad_meta_never_reaches_belief_or_delivery(label):
    f = BaselineFake(2)
    f.links([(0, 1)])
    tr = f.transport
    f._msg_seq += 1
    m = _map(0, 1, f._msg_seq)
    tr.enqueue(m, direct=True, meta=BAD_META[label])
    key = tr._key(m)
    f.tick()
    assert tr._drops["decode_error"] == 1
    assert key not in tr._seen and tr.delivered_meta(key) is None
    assert f.known(1) == set() and f._gen3_accept == {"merged": 0, "rejected": 0, "rejected_bytes": 0}
    assert tr.metrics()["app_bytes_delivered"] == 0
    for _ in range(12):                              # every end-to-end retry is dropped the same way
        f.tick()
    assert f.known(1) == set() and tr._drops["decode_error"] >= 2 and tr.metrics()["app_bytes_delivered"] == 0


def test_good_meta_still_delivered_on_the_same_path():
    f = BaselineFake(2)
    f.links([(0, 1)])
    f._msg_seq += 1
    m = _map(0, 1, f._msg_seq)
    f.transport.enqueue(m, direct=True, meta=GOOD_META[-1])
    f.tick()
    assert f.transport._drops["decode_error"] == 0
    assert f.known(1) == {(3, 4), (5, 4)} and f._gen3_accept["merged"] == 1


def test_broken_magic_counts_as_decode_error():
    f = BaselineFake(2, protocol="unreliable")
    f.links([(0, 1)])
    tr = f.transport
    for seq, magic in ((1, b"COMX"), (2, b"COM2")):
        good = encode_com3(_map(0, 1, seq), pack_meta("dcrdt_delta", 1))
        broken = magic + good[4:]                    # COMX: unknown envelope; COM2: COM3 body read as compact
        tr._send(_map(0, 1, seq), broken, 0, True)
    f.tick()
    assert tr._drops["decode_error"] == 2 and f.known(1) == set()
    assert tr.metrics()["app_bytes_delivered"] == 0


def test_default_envelopes_unchanged():
    m = _map(0, 1, 7)
    f = BaselineFake(2, protocol="unreliable")
    f.links([(0, 1)])
    f.transport.enqueue(m)                           # no metadata: plain COM2, decoded as before
    assert f.transport._sizes[f.transport._key(m)] == len(encode_compact(m))
    f.tick()
    assert f.transport._drops["decode_error"] == 0 and f.known(1) == {(3, 4), (5, 4)}
