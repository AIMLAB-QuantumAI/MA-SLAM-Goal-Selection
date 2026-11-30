"""시뮬레이터 단독 비교기와 실제 스택 재생기가 공유하는 지표 정의(numpy만 쓴다).

관찰 마감 ``T_obs``(시뮬레이션 초)는 마지막 송신 시각 + ``drain_s``다. ``delivered_t``는 행 번호(궤적 행의 위치)에서
전달 완료 시각(시뮬레이션 초)으로 가는 사전이며, ``T_obs`` 뒤의 전달은 세지 않는다.
"""
from __future__ import annotations

import numpy as np

DEFAULT_DRAIN_S = 60.0
METRIC_KEYS = ("delivery_ratio", "byte_delivery_ratio", "latency_mean_s", "latency_p95_s", "throughput_bps",
               "wire_to_app_ratio")


def summarize(rows, delivered_t, wire_bytes, t_obs, extra=None):
    n = len(rows)
    ok = [k for k in delivered_t if delivered_t[k] <= t_obs]
    lat = [delivered_t[k] - rows[k]["t_s"] for k in ok]
    b_off = sum(r["bytes"] for r in rows)
    b_del = sum(rows[k]["bytes"] for k in ok)
    out = {"n_messages": n, "bytes_offered": b_off, "n_delivered": len(ok),
           "delivery_ratio": len(ok) / n if n else 0.0, "bytes_delivered": b_del,
           "byte_delivery_ratio": b_del / b_off if b_off else 0.0,
           "latency_mean_s": float(np.mean(lat)) if lat else None,
           "latency_p95_s": float(np.percentile(lat, 95)) if lat else None,
           "throughput_bps": 8.0 * b_del / t_obs if t_obs > 0 else 0.0,
           "wire_bytes": int(wire_bytes), "wire_to_app_ratio": wire_bytes / b_off if b_off else None,
           "t_obs_s": t_obs}
    if extra:
        out.update(extra)
    return out
