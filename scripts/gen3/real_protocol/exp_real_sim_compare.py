"""시뮬레이터 전송 계층 단독 비교기: 같은 궤적을 2노드 링크 하나에 넣어 규약별 지표를 얻는다.

모든 메시지를 노드 0에서 노드 1로 보낸다. ``simulate_trace``는 규약 이름을 인자로 받으므로 새 규약
(``tcp_like``, ``dds_reliable_like``)이 병합되면 같은 함수로 돌린다.
지표 정의는 실제 스택 재생기와 같다(``summarize``): 관찰 마감 ``T_obs`` = 마지막 송신 시각 + ``drain_s``.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib_real_conditions import condition_link, rows_to_messages  # noqa: E402
from lib_real_metrics import DEFAULT_DRAIN_S, summarize  # noqa: E402

from sim2d_gen3.transport import ProtocolConfig, RealisticTransport  # noqa: E402

def simulate_trace(rows, condition: str, protocol: str, encoding: str = "compact", seed: int = 0,
                   drain_s: float = DEFAULT_DRAIN_S, routing: str = "etx"):
    """궤적 ``rows``를 시뮬레이터 전송 계층의 2노드 링크에 넣고 지표 사전을 돌려준다."""
    profile, state, _, overrides = condition_link(condition)
    cfg = ProtocolConfig(protocol, encoding=encoding, routing=routing, **overrides)
    tr = RealisticTransport(2, cfg, profile, seed=seed)
    tr.set_link_state(state)
    index = {}
    original = tr._arrive
    delivered_t = {}

    def arrive(p):
        before = len(tr._seen)
        original(p)
        if len(tr._seen) > before and p[0].kind.name != "ACK":
            delivered_t.setdefault(index[tr._key(p[0])], float(tr.now))
    tr._arrive = arrive
    messages = rows_to_messages(rows)
    t_end = max((r["t_s"] for r in rows), default=0.0) + drain_s
    for k, m in enumerate(messages):
        tr.advance(float(m.created_tick))
        index[tr._key(m)] = k
        tr.enqueue(m)
    tr.advance(t_end)
    met = tr.metrics()
    size_match = all(tr._sizes[tr._key(m)] == rows[k]["bytes"] for k, m in enumerate(messages) if tr._key(m) in tr._sizes)
    return summarize(rows, delivered_t, met["bytes_attempted"], t_end,
                     {"protocol": protocol, "seed": seed, "retry_count": met["retry_count"],
                      "link_retry_count": met["link_retry_count"], "drop_reasons": dict(met["drop_reasons"]),
                      "encoded_size_matches_trace": bool(size_match)})
