"""[Gen.3.7] 기준선 공통 계약 C1·C4의 집행 시험(감사 A-I1의 B2, 명세 5절).

실제 통합 경로만 쓴다. 콜백 송신 차단과 전송 ACK 금지는 짧은 실제 ``Gen3Env`` 에피소드(지도와 라이다, 실제 닫기 순서)에서,
능력 전환과 수신 거부는 실제 ``Gen3Env``의 발행·도착 반영 메서드를 그대로 쓰는 ``BaselineFake``와 실제 에피소드 양쪽에서
확인한다. 거부는 전송, 시퀀스 번호, 사건 큐를 바꾸기 전에 일어나야 한다(부작용 전 차단).
"""
import numpy as np
import pytest

from sim2d import comm as _comm
from sim2d.component_maps import _CAP_ENDPOINT, _CAP_EXPORT
from sim2d_gen3.baselines import FrontierBaseline
from sim2d_gen3.env import Gen3Env, _guarded_policy, _transport_mark, submission_allowed
from sim2d_gen3.share import CALLBACK_PHASES, SHARE_POLICIES, BASELINE_SHARE_POLICIES, ShareContractError, make_policy
from sim2d_gen3.share_baselines.common import BaselinePolicy, pack_meta
from sim2d_gen3.share_baselines.delta_crdt import DeltaCrdtPolicy
from sim2d_gen3.transport import ProtocolConfig, encode_message

from .baseline_fake import BaselineFake

SMALL = dict(obs_mode="local", local_window=15, neighbor_obs="knn", knn_k=2, aux_obs=True)
A = [(1, 1), (2, 1), (3, 1)]
MAP, PLAN, ACK = _comm.MessageKind.MAP_DELTA, _comm.MessageKind.PLAN, _comm.MessageKind.ACK
PATCHED = {"enqueue", "_send", "_ack"}


def _real_env(seed=1, share="delta_crdt"):
    env = Gen3Env(num_agents=3, link_profile="wifi24_office", share_policy=share,
                  protocol=ProtocolConfig("e2e_message_arq", encoding="compact"), **SMALL)
    env.reset(seed=seed)
    return env


def _step(env, pol):
    w = env.action_width
    return env.step([(int(v) % w, int(v) // w) for v in pol.act(env)])


def _mark(env):
    return _transport_mark(env.transport), int(env._msg_seq)


def _foreign(env, i):
    """로봇 i가 남에게서 받아 아는 칸(자기 센싱 기록 밖)."""
    own = {(int(x), int(y)) for x, y, _ in env._own_log[i]}
    ys, xs = np.nonzero(env.beliefs[i] != env.UNKNOWN)
    return set(zip(xs.tolist(), ys.tolist())) - own


# ------------------------------------------------------------------------------------------------ C1 콜백 송신 차단
@pytest.mark.parametrize("route", ["helper", "transport"])
@pytest.mark.parametrize("phase", CALLBACK_PHASES)
def test_callback_send_blocked_in_real_env(phase, route):
    """세 콜백 모두, 공통 도우미와 전송 직접 제출 모두 부작용 전에 막힌다. 오류 뒤에도 전송의 제출 경로가 복원된다."""
    env = _real_env()
    pol = env._gen3_share
    original = getattr(pol, phase)
    seen = {}

    def rogue(e, message, *rest):
        before = _mark(e)
        r, s = int(message.receiver), int(message.sender)
        try:
            if route == "helper":
                pol._send_control(e, r, s, {"b": "dc", "t": "x"}, e.transport_clock_s)
            else:
                e.transport.enqueue(_comm.Message(PLAN, r, r, s, 10 ** 6, e.transport_clock_s, {"b": "dc"}), direct=True)
        except ShareContractError:
            seen["unchanged"] = _mark(e) == before
            raise
        return original(e, message, *rest)

    setattr(pol, phase, rogue)
    with pytest.raises(ShareContractError, match="contract C1"):
        _step(env, FrontierBaseline("r0_nearest"))
    assert seen["unchanged"] is True
    assert not PATCHED & set(env.transport.__dict__)                 # 덮은 경로가 오류 뒤에도 원래대로
    assert env.__dict__["_gen3_share_phase"] is None and env.__dict__["_gen3_share_caps"] is None


def test_callback_bypass_detected():
    """막은 경로를 우회한 전송 변경(사건 큐에 직접 넣기)도 콜백이 끝날 때 잡는다."""
    env = _real_env()
    pol = env._gen3_share
    original = pol.on_delivered

    def rogue(e, message, new_cells):
        e.transport._event(e.transport.now + 1.0, "noop", None)
        return original(e, message, new_cells)

    pol.on_delivered = rogue
    with pytest.raises(ShareContractError, match="changed the transport from on_delivered"):
        _step(env, FrontierBaseline("r0_nearest"))


# ------------------------------------------------------------------------------------------------ 전송 ACK 금지
@pytest.mark.parametrize("how", ["enqueue", "_ack", "_send", "counter"])
def test_policy_cannot_create_transport_ack(how):
    """``enqueue`` 단계에서도 정책은 전송 ACK를 만들 수 없다(공개 제출, 내부 ACK 생성, 내부 송신, 순번 직접 변경)."""
    env = _real_env()
    pol = env._gen3_share
    original = pol.enqueue
    seen = {}

    def rogue(e, comm_state, t_s):
        tr = e.transport
        before = _mark(e)
        plan = _comm.Message(PLAN, 0, 0, 1, 10 ** 6, t_s, {"b": "dc"})
        ack = _comm.Message(ACK, 0, 0, 1, 10 ** 6, t_s, {"b": "dc"})
        try:
            if how == "enqueue":
                tr.enqueue(ack)
            elif how == "_ack":
                tr._ack(plan, {"x": 1})
            elif how == "_send":
                tr._send(ack, encode_message(ack), 0, True)
            else:
                tr._ack_seq += 1
        except ShareContractError:
            seen["unchanged"] = _mark(e) == before
            raise
        return original(e, comm_state, t_s)

    pol.enqueue = rogue
    with pytest.raises(ShareContractError, match="transport ACK"):
        _step(env, FrontierBaseline("r0_nearest"))
    if how != "counter":
        assert seen["unchanged"] is True
    assert not PATCHED & set(env.transport.__dict__)


def test_default_policies_are_not_guarded():
    """기존 정책은 집행 경로를 타지 않는다(기본 동작 불변). 기준선은 모두 탄다. [S3] 새 제안 정책(``hybrid_rah``)도
    계약 C1, C4대로 탄다(S3 명세 12.2절)."""
    from sim2d_gen3.share import PROPOSAL_SHARE_POLICIES
    for name in SHARE_POLICIES:
        if name in BASELINE_SHARE_POLICIES:
            cls = __import__("sim2d_gen3.share_baselines", fromlist=["policy_class"]).policy_class(name)
            assert cls.strict_callbacks and cls.enforce_capabilities and cls.report_accept
        elif name in PROPOSAL_SHARE_POLICIES:
            pol = make_policy(name, 3)
            assert pol.strict_callbacks and pol.enforce_capabilities and pol.report_accept and _guarded_policy(pol)
        else:
            assert not _guarded_policy(make_policy(name, 3))


# ------------------------------------------------------------------------------------------------ C4 능력(발행과 수신)
def test_submission_rule():
    caps = np.ones((3, 5), dtype=bool)
    m = _comm.Message(MAP, 0, 0, 1, 1, 0.0, [])
    c = _comm.Message(PLAN, 0, 0, 1, 1, 0.0, {})
    assert submission_allowed(caps, m) and submission_allowed(caps, c)
    caps[0, _CAP_EXPORT] = False                        # 공급자 내보내기: 지도만 막힌다
    assert not submission_allowed(caps, m) and submission_allowed(caps, c)
    caps[0, _CAP_EXPORT] = True
    caps[1, _CAP_ENDPOINT] = False                      # 수신자 끝점: 둘 다 막힌다
    assert not submission_allowed(caps, m) and not submission_allowed(caps, c)
    caps[1, _CAP_ENDPOINT], caps[0, _CAP_ENDPOINT] = True, False
    assert not submission_allowed(caps, m) and not submission_allowed(caps, c)


def test_receive_blocked_then_resumes_receiver_endpoint():
    """직전 링크로 도착했지만 수신자 끝점이 닫힌 지도는 수신에서 막히고 수용 장부에 남는다. 다시 열면 병합이 이어진다."""
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()                                            # 0 -> 1 지도가 진행 중
    f.cap_override[1] = {_CAP_ENDPOINT: False}
    n_sent = len(f.sent)
    f.tick()
    acc = f._gen3_accept
    assert acc["cap_blocked"] == 1 and acc["cap_blocked_bytes"] > 0 and acc["merged"] == 0
    assert f.known(1) == set() and not f.policy.ack_intents and f.policy.counts["app_acks_sent"] == 0
    assert all(1 not in (int(m.sender), int(m.receiver)) for m, _ in f.sent[n_sent:])   # 닫힌 동안 1과의 제출 없음
    f.cap_override.clear()                              # 다시 연다
    f.tick()
    f.tick()
    assert f.known(1) == set(A) and acc["merged"] >= 1 and acc["cap_blocked"] == 1


def test_receive_blocked_supplier_export():
    """같은 규칙: 지도 공급자(송신자)의 내보내기가 닫히면 진행 중이던 지도도 수신에서 막힌다."""
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()
    f.cap_override[0] = {_CAP_EXPORT: False}
    f.tick()
    assert f._gen3_accept["cap_blocked"] == 1 and f._gen3_accept["merged"] == 0 and f.known(1) == set()


def test_receive_blocked_control_endpoints():
    """제어 메시지는 양 끝점 능력. 확인이 도착할 때 받는 로봇의 끝점이 닫혀 있으면 ``on_other`` 없이 제어 장부에 남는다."""
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()
    f.tick()                                            # 1이 병합, 같은 닫기의 enqueue가 1 -> 0 확인을 보냄
    assert f.policy.counts["app_acks_sent"] == 1
    f.cap_override[0] = {_CAP_ENDPOINT: False}
    f.tick()
    assert f._gen3_accept["control_cap_blocked"] == 1 and f._gen3_accept["control_cap_blocked_bytes"] > 0
    assert f.policy.counts["app_acks_received"] == 0 and f.policy.A[0].get(1, 0) == 0


class _Rogue(DeltaCrdtPolicy):
    """능력을 보지 않고 보내는 정책(발행 측 집행 시험용)."""
    mode = "map_helper"

    def enqueue(self, env, comm_state, t_s):
        if self.mode == "map_helper":
            self._send_map(env, 0, 1, [[1, 1, 1]], t_s, pack_meta("dcrdt_delta", 1))
        elif self.mode == "map_raw":
            env.transport.enqueue(_comm.Message(MAP, 0, 0, 1, 10 ** 6, t_s, [[1, 1, 1]]), direct=True,
                                  meta=pack_meta("dcrdt_delta", 1))
        elif self.mode == "control_helper":
            self._send_control(env, 0, 1, {"b": "dc", "t": "x"}, t_s)
        else:
            env.transport.enqueue(_comm.Message(PLAN, 0, 0, 1, 10 ** 6, t_s, {"b": "dc"}), direct=True)


@pytest.mark.parametrize("mode,closed,blocked", [
    ("map_helper", (1, _CAP_ENDPOINT), True), ("map_raw", (1, _CAP_ENDPOINT), True),
    ("map_helper", (0, _CAP_EXPORT), True), ("map_raw", (0, _CAP_EXPORT), True),
    ("control_helper", (1, _CAP_ENDPOINT), True), ("control_raw", (0, _CAP_ENDPOINT), True),
    ("control_helper", (0, _CAP_EXPORT), False), ("control_raw", (0, _CAP_EXPORT), False)])
def test_publish_requires_capabilities(mode, closed, blocked):
    """발행 집행: 공통 도우미와 전송 직접 제출 모두 C4 규칙을 어기면 부작용 전에 ``ShareContractError``. 제어는 내보내기와 무관."""
    f = BaselineFake(2)
    f.links([(0, 1)])
    pol = _Rogue(2)
    pol.name, pol.mode = "delta_crdt", mode
    f._gen3_share = pol
    f.cap_override[closed[0]] = {closed[1]: False}
    before = (f.transport.message_count(), f._msg_seq, _transport_mark(f.transport))
    if blocked:
        with pytest.raises(ShareContractError, match="contract C4"):
            f.open()
        assert (f.transport.message_count(), f._msg_seq, _transport_mark(f.transport)) == before
    else:
        f.open()
        assert f.transport.message_count() == before[0] + 1
    assert set(f.transport.__dict__).isdisjoint({"_send", "_ack"})     # enqueue 단계의 덮개가 걷혔다


def test_capability_read_point_fixed():
    """콜백 안의 ``BaselinePolicy.capabilities``는 도착 반영 시작에 읽은 표다. 단계 밖에서는 지금 표를 읽는다."""
    f = BaselineFake(2)
    f.links([(0, 1)])
    f.sense(0, A)
    f.open()
    pol = f.policy
    original = pol.on_delivered
    seen = []

    def spy(env, message, new_cells):
        env.cap_override[0] = {_CAP_EXPORT: False}      # 콜백 중 바뀐 상태는 이번 단계의 표에 들어가지 않는다
        seen.append(BaselinePolicy.capabilities(env).copy())
        return original(env, message, new_cells)

    pol.on_delivered = spy
    f.tick()
    assert seen and seen[0][0, _CAP_EXPORT]
    assert not BaselinePolicy.capabilities(f)[0, _CAP_EXPORT]          # 단계 밖: 지금 표


def test_capability_toggle_real_env():
    """실제 에피소드에서 로봇 1의 끝점을 한 결정 동안 닫았다가 연다. 닫힌 동안 1과의 제출과 1의 새 수신 칸이 없고, 연 뒤 이어진다."""
    env = _real_env(seed=2)
    pol = FrontierBaseline("r0_nearest")
    real = env._capability_table
    closed = set()

    def table():
        t = np.array(real(), dtype=bool)
        for i in closed:
            t[i, _CAP_ENDPOINT] = False
        return t

    env._capability_table = table
    _step(env, pol)
    closed.add(1)
    n0, foreign0 = env.transport.message_count(), _foreign(env, 1)
    _step(env, pol)
    new = env.transport.message_keys(n0)
    assert new and all(1 not in (int(k[0]), int(k[1])) for k in new)
    assert _foreign(env, 1) == foreign0
    blocked = env._gen3_accept["cap_blocked"] + env._gen3_accept["control_cap_blocked"]
    closed.clear()
    for _ in range(2):
        _step(env, pol)
    assert len(_foreign(env, 1)) > len(foreign0)
    summary = env.gen3_summary()["share"]["accept"]
    assert summary["cap_blocked"] + summary["control_cap_blocked"] == blocked
