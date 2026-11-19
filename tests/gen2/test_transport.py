"""CPU 전송 계약 시험. 모든 시각은 초이며 wire와 응용 바이트를 구분한다."""
from dataclasses import replace
import numpy as np
import pytest
from sim2d.comm import Message, MessageKind, encode_message
from sim2d_gen2.link_profiles import get_profile
from sim2d_gen2.link_model import LinkState
from sim2d_gen2.transport import ProtocolConfig, RealisticTransport, encode_compact, decode_compact


def msg(seq=0, receiver=1, payload=None, sender=0):
    return Message(MessageKind.MAP_DELTA,sender,sender,receiver,seq,0.,
                   [[1,2,-1]] if payload is None else payload)


def state(n=2, rate=800., per=0., edges=None, distance=1.):
    rates = np.full((n,n),rate)
    np.fill_diagonal(rates,0)
    if edges is not None:
        rates[:] = 0
        for u,v,r in edges:
            rates[u,v] = rates[v,u] = r
    return LinkState(0.,np.full((n,n),distance),np.zeros((n,n),int),
                     np.zeros((n,n)), rates,np.full((n,n),per),rates > 0)


def make(name='unreliable', n=2, per=0., rate=800., retries=0, efficiency=1., cs=0., **kw):
    p = replace(get_profile('wifi5_office'), max_link_retries=retries,
                mac_efficiency=efficiency,cs_range_m=cs,per_ref_bytes=len(encode_message(msg())))
    t = RealisticTransport(n,ProtocolConfig(name,**kw),p,17)
    t.set_link_state(state(n,rate,per))
    return t


def test_single_link_exact_seconds_and_start_rate_snapshot():
    t = make(efficiency=.5)
    m = msg()
    length = len(encode_message(m))
    t.enqueue(m)
    t.set_link_state(state(rate=80.))
    finish = 8*length/(800*.5)
    t.advance(finish-1e-8)
    assert not t.apply_delivered()
    t.advance(finish)
    assert t.apply_delivered() == [m]
    assert t.metrics()['latency_mean_s'] == pytest.approx(finish)


def test_frame_loss_matches_reference_with_absolute_tolerance_003():
    t = make(per=.3, rate=1e8)
    for i in range(2500):
        t.enqueue(msg(i))
    t.advance(20)
    m = t.metrics()
    assert m['loss_trials'] == 2500
    assert abs(m['loss_failures']/2500-.3) < .03
    assert m['retry_count'] == m['link_retry_count'] == 0


def test_link_retries_expend_airtime_and_unreliable_disables_them():
    for name, expected in [('hop_arq_only',3),('unreliable',1)]:
        t = make(name,per=1.,retries=2)
        t.enqueue(msg())
        t.advance(100)
        m = t.metrics()
        assert m['bytes_attempted'] == expected*len(encode_message(msg()))
        assert m['link_retry_count'] == expected-1
        assert not t.apply_delivered()


def test_inflight_and_waiting_link_down_drop():
    t = make()
    t.enqueue(msg())
    t.enqueue(msg(1))
    t.set_link_state(state(rate=0.))
    t.advance(100)
    assert not t.apply_delivered()
    assert t.metrics()['link_down_drops'] == 2


def test_chain_hop_airtime_and_forwarding_gate():
    t = make(n=3)
    t.set_link_state(state(3,edges=[(0,1,800.),(1,2,800.)]))
    m = msg(receiver=2)
    t.enqueue(m)
    t.advance(20)
    assert t.apply_delivered() == [m]
    assert t.metrics()['bytes_attempted'] == 2*len(encode_message(m))
    assert t.metrics()['latency_mean_s'] == pytest.approx(2*8*len(encode_message(m))/800)
    t = make(n=3)
    t.set_link_state(state(3,edges=[(0,1,800.),(1,2,800.)]))
    t.forwarding_enabled[1] = False
    assert not t.enqueue(m)


def test_etx_airtime_chooses_faster_two_hops_than_bfs():
    s = state(3,edges=[(0,2,100.),(0,1,10000.),(1,2,10000.)])
    a,b = make(n=3),make(n=3,routing='hops')
    a.set_link_state(s)
    b.set_link_state(s)
    assert a._route(0,2) == (0,1,2)
    assert b._route(0,2) == (0,2)


def test_more_active_carrier_sense_neighbors_reduce_throughput():
    durations = []
    for n in (2,3,4):
        t = make(n=n,cs=10.)
        for i in range(n-1):
            t.enqueue(msg(i,receiver=n-1,sender=i))
        t.advance(100)
        durations.append(t.metrics()['latency_max_s'])
    assert durations[0] < durations[1] < durations[2]


@pytest.mark.parametrize('name',['unreliable','hop_arq_only','e2e_message_arq','fragment_selective_repeat'])
def test_protocol_partial_fragment_loss_semantics(name):
    t = make(name,per=.1,rate=1e6,mtu=80,ack_timeout_s=.1,max_retries=2)
    class Once:
        def __init__(self): self.i=0
        def random(self):
            self.i += 1
            return 0. if self.i == 1 else 1.
    t._rng = Once()
    m = msg(payload=[[i,i,-1] for i in range(40)])
    t.enqueue(m)
    t.advance(10)
    delivered = t.apply_delivered()
    assert delivered == ([m] if name in ('e2e_message_arq','fragment_selective_repeat') else [])
    assert t.metrics()['retry_count'] == (1 if delivered else 0)
    if delivered:
        assert t.metrics()['unacknowledged_backlog'] == 0


def test_selective_repeat_sends_only_missing_fragment():
    totals=[]
    for name in ('e2e_message_arq','fragment_selective_repeat'):
        t=make(name,per=.1,rate=1e6,mtu=100,ack_timeout_s=.1,max_retries=1)
        class Once:
            def __init__(self): self.i=0
            def random(self):
                self.i+=1
                return 0. if self.i==1 else 1.
        t._rng=Once()
        source_frames=[]
        original_queue=t._queue
        def record(packet):
            if packet[0].kind != MessageKind.ACK and packet[3] == 0:
                source_frames.append(packet[5])
            return original_queue(packet)
        t._queue=record
        m=msg(payload=[[i,i,-1] for i in range(300)])
        t.enqueue(m)
        t.advance(10)
        assert t.apply_delivered()==[m]
        totals.append(len(source_frames))
        count=len(t._frames(t._encode(m)))
        assert len(source_frames) == (2*count if name == 'e2e_message_arq' else count+1)
    # Fragment ACK overhead exists; inspect surviving acknowledged indices too.
    assert len(t._acked[t._key(m)]) == len(t._frames(t._encode(m)))
    assert t.metrics()['retry_count']==1


def test_queue_capacity_and_overflow():
    length=len(encode_message(msg()))
    t=make(queue_capacity_bytes=length)
    assert t.enqueue(msg())
    assert t.enqueue(msg(1))
    assert not t.enqueue(msg(2))
    assert t.metrics()['queued_bytes']==length
    t.advance(10)
    assert len(t.apply_delivered())==2
    assert t.metrics()['drop_reasons']['overflow']==1


def test_compact_roundtrip_size_and_transport():
    m=msg(payload=[[i,100-i,(-1,0,1,2)[i%4]] for i in range(100)])
    data=encode_compact(m)
    assert decode_compact(data)==m
    assert len(data)==45+4+200+1+25  # first y=100 uses two varint bytes
    assert len(data)<len(encode_message(m))
    t=make('fragment_selective_repeat',encoding='compact',mtu=80,rate=1e6,ack_timeout_s=.2)
    t.enqueue(m)
    t.advance(10)
    assert t.apply_delivered()==[m]


@pytest.mark.parametrize('name',['unreliable','hop_arq_only','e2e_message_arq','fragment_selective_repeat'])
def test_unique_application_envelope_bytes_generated_equals_delivered_dropped_inflight(name):
    """단위는 고유 응용 봉투 바이트다. ACK, 조각 헤더, 재전송 사본을 제외한다."""
    twins=[make(name,per=.4,retries=1,mtu=80,ack_timeout_s=2) for _ in range(2)]
    for t in twins:
        for i in range(5): t.enqueue(msg(i,payload=[[j,j,-1] for j in range(30)]))
        for now in (0.,.1,2.,10.,1000.):
            t.advance(now)
            m=t.metrics()
            assert m['app_bytes_generated']==m['app_bytes_delivered']+m['app_bytes_dropped']+m['app_bytes_in_flight']
            assert m['app_bytes_in_flight']>=0
        assert m['app_bytes_in_flight']==0
    assert twins[0].metrics()==twins[1].metrics()




def test_independent_byte_ledger_expected_overflow_and_delivery():
    """생성한 세 응용 봉투 중 하나는 송신, 하나는 큐, 하나는 넘침 폐기다."""
    length=len(encode_message(msg()))
    t=make(queue_capacity_bytes=length)
    for i in range(3): t.enqueue(msg(i))
    m=t.metrics()
    assert (m['app_bytes_generated'],m['app_bytes_delivered'],m['app_bytes_dropped'],m['app_bytes_in_flight'])==(3*length,0,length,2*length)
    t.advance(10)
    m=t.metrics()
    assert (m['app_bytes_delivered'],m['app_bytes_dropped'],m['app_bytes_in_flight'])==(2*length,length,0)


def test_e2e_loss_free_behavior_matches_original_seconds():
    from sim2d.comm import CommTransport,TransportConfig
    a=make('e2e_message_arq',ack_timeout_s=100,mtu=80)
    b=CommTransport(a.adjacency,TransportConfig(rate_bps=800,mtu=80,ack_timeout=100))
    m=msg(payload=[[i,i,-1] for i in range(30)])
    for t in (a,b):
        t.enqueue(m)
        t.advance(30)
    assert a.apply_delivered()==b.apply_delivered()==[m]
    for key in ('bytes_generated','bytes_attempted','bytes_received','bytes_delivered_unique',
                'end_to_end_latency_ticks','retry_count','unacknowledged_backlog'):
        assert a.metrics()[key]==b.metrics()[key]


def test_lost_message_ack_retransmits_without_duplicate_delivery():
    t=make('e2e_message_arq',per=.4,ack_timeout_s=2,max_retries=1)
    class Sequence:
        def __init__(self): self.seq=iter([1.,0.,1.,1.])
        def random(self): return next(self.seq)
    t._rng=Sequence()
    t.enqueue(msg())
    t.advance(20)
    assert t.apply_delivered()==[msg()]
    assert not t.apply_delivered()
    assert t.metrics()['retry_count']==1
    assert t.metrics()['app_bytes_dropped']==0
    assert t.metrics()['unacknowledged_backlog']==0


def test_selective_fragment_ack_identities_distinct_under_fragmentation():
    t=make('fragment_selective_repeat',mtu=60,rate=1e6,ack_timeout_s=.1)
    identities=[]
    original_send=t._send
    def record(message,encoded,attempt,generated=False):
        if message.kind==MessageKind.ACK:
            identities.append(t._key(message))
        return original_send(message,encoded,attempt,generated)
    t._send=record
    t.enqueue(msg(payload=[[i,i,-1] for i in range(40)]))
    t.advance(10)
    assert len(t.apply_delivered())==1
    assert len(identities)>1 and len(set(identities))==len(identities)
    assert not t._pending


def test_retry_exhaustion_keeps_unacknowledged_backlog_separate_from_delivery():
    t=make('e2e_message_arq',per=1.,max_retries=1)
    t.enqueue(msg())
    t.advance(100)
    m=t.metrics()
    assert m['unacknowledged_backlog']==m['undelivered_backlog']==1
    assert m['app_bytes_dropped']==len(encode_message(msg()))
    assert m['app_bytes_in_flight']==0
