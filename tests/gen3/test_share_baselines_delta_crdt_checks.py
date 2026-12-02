"""[Gen.3.7] δ-CRDT형 확인 검증과 계측(감사 A-I1 M4, A-I2 M5, 명세 8.2절 DD7·DD9, 8.4절).

* 응용 확인은 ``PLAN`` 종류의 u32 정수 ``n``만 읽는다.
* 교환 완료율의 분자는 실제 발행과 짝이 맞는 확인만 센다(분자 <= 분모).
* ``reissues``는 확인 전 구간을 다시 싣는 발행 수다.
* S-DCDONE(``ack='transport'``)은 ``map_drop_prob = 0``에서만 쓴다.
"""
import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d_gen3.baselines import FrontierBaseline
from sim2d_gen3.env import Gen3Env
from sim2d_gen3.transport import ProtocolConfig

from .baseline_fake import BaselineFake

A = [(1, 1), (2, 1), (3, 1)]
B = [(5, 5), (6, 5)]
SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)


def _ack(i_to, j_from, n, kind=_comm.MessageKind.PLAN):
    return _comm.Message(kind, j_from, j_from, i_to, 999, 0.0, {"b": "dc", "t": "ack", "n": n})


def _completion(policy):
    return policy.method_summary()["exchange_completion"]


@pytest.mark.parametrize("bad", [2.0, True, -1, "3", 2 ** 32, None, [1]])
def test_dcrdt_ack_number_strict(bad):
    f = BaselineFake(2)
    p = f.policy
    p.sent_max[0] = {1: 5}
    p.on_other(f, _ack(0, 1, bad))
    assert p.counts["invalid_acks"] == 1 and p.A[0] == {} and p.counts["app_acks_received"] == 0
    p.on_other(f, _ack(0, 1, np.int64(3)))                          # numpy 정수는 정수다
    assert p.A[0] == {1: 3} and p.counts["invalid_acks"] == 1


def test_dcrdt_ack_must_be_plan_kind():
    f = BaselineFake(2)
    p = f.policy
    p.sent_max[0] = {1: 5}
    for kind in (_comm.MessageKind.POSITION, _comm.MessageKind.FAULT, _comm.MessageKind.DELEGATION):
        p.on_other(f, _ack(0, 1, 3, kind))
    assert p.counts["invalid_acks"] == 3 and p.A[0] == {}


def test_dcrdt_completion_pairs_acks_with_sends():
    """감사 A-I1 M4의 반례(무효 수 넷)와 중복 확인이 분자를 부풀리지 않는다."""
    f = BaselineFake(2, period_s=1.0)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()                                    # 0 -> 1, n = 1
    f.tick()                                    # 1이 병합하고 확인 n = 1을 보냄(0도 같은 n으로 다시 발행)
    f.tick()                                    # 확인 도착
    p = f.policy
    assert p.A[0] == {1: 1} and p.counts["acked_sends"] == 1
    for bad in (1.0, True, -1, "1"):
        p.on_other(f, _ack(0, 1, bad))
    for _ in range(3):
        p.on_other(f, _ack(0, 1, 1))            # 같은 n의 확인: 남은 짝은 재발행 하나뿐
    num, den = _completion(p)
    assert p.counts["invalid_acks"] == 4 and num <= den
    assert num == p.counts["acked_sends"] == 2 and p.counts["unpaired_acks"] == 2
    open_sends = sum(sum(per_n.values()) for robot in p.issued for per_n in robot.values())
    assert num + open_sends == den                                   # 짝 장부의 보존(모든 로봇)


def test_dcrdt_reissues_counted():
    f = BaselineFake(2, period_s=1.0)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()                                    # 날아가는 중
    f.links([])                                 # 도착 전 링크가 끊김
    f.tick()
    f.links([(0, 1)])
    f.tick()                                    # A(1) = 0 < sent_max = 1: 같은 구간을 다시 실음
    assert f.policy.counts["reissues"] == 1 and f.policy.method_summary()["reissues"] == 1
    g = BaselineFake(2, period_s=1.0)
    g.links([(0, 1)])
    g.sense(0, A)
    g.open()
    g.tick()
    g.tick()
    before = dict(g.policy.counts)
    g.sense(0, B)
    g.tick()                                    # 확인 뒤 새 구간 [1, 2)만: 재발행 아님
    q = g.policy.counts
    assert g.policy.A[0] == {1: 1} and q["delta_sends"] == before["delta_sends"] + 1
    assert q["reissues"] == before["reissues"]


def test_dcrdt_done_needs_no_map_drop():
    f = BaselineFake(2, ack="transport")
    f.links([(0, 1)])
    f.sense(0, A)
    f._gen3_map_drop_prob = 0.25
    with pytest.raises(ValueError, match="map_drop_prob"):
        f.open()
    g = BaselineFake(2, ack="transport")
    g.links([(0, 1)])
    g.sense(0, A)
    g.open()
    g.tick()
    g.tick()
    assert g.policy.counts["acked_sends"] >= 1 and g.policy.counts["unpaired_acks"] == 0
    env = Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy="delta_crdt", share_options={"ack": "transport"},
                  protocol=ProtocolConfig("e2e_message_arq", encoding="compact"), **SMALL)
    with pytest.raises(ValueError, match="map_drop_prob"):
        env.reset(seed=1, options={"gen2": {"map_drop_prob": 0.2}})
    env.reset(seed=1)
    w = env.action_width
    env.step([(int(v) % w, int(v) // w) for v in FrontierBaseline("r0_nearest").act(env)])
    num, den = _completion(env._gen3_share)
    assert 0 <= num <= den
