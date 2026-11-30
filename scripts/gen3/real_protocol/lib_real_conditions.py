"""재생 조건: 2노드 링크 하나의 속도, 손실, 지연, 대기열을 시뮬레이터 프로필에서 읽고, 궤적 파일을 읽는다.

조건(프로필 이름)
* ``nominal``  : ``wifi5_office``. 두 노드를 10 m 떨어뜨리고 벽 2개(그늘 0 dB)를 두었을 때의 속도와 오류율을 링크 모형으로
  계산한다. 모형이 정하는 값을 그대로 쓰며 측정으로 보정한 값이 아니다.
* ``rate1e4``  : 속도 1e4 bit/s, 손실 0(``legacy_rate100``의 프로필).
* ``loss30``   : 속도 1e6 bit/s, 프레임 크기와 무관한 손실 0.3(``legacy_loss30``의 프로필).
legacy 프로필이면 규약에 ACK 10초(``levels.protocol_overrides``)를 붙인다.
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sim2d_gen3.link_model import LinkModel, LinkState  # noqa: E402
from sim2d_gen3.link_profiles import get_profile  # noqa: E402
from sim2d_gen3.experiment.levels import protocol_overrides  # noqa: E402
from lib_real_linkemu import LinkParams  # noqa: E402
from lib_real_trace import load_trace  # noqa: E402,F401

CONDITIONS = {"nominal": "wifi5_office", "rate1e4": "rate1e4", "loss30": "loss30"}
NOMINAL_DISTANCE_M, NOMINAL_WALLS = 10.0, 2


def two_node_state(profile):
    """프로필의 2노드 링크 상태. legacy 프로필은 속도표의 값, nominal은 10 m + 벽 2개의 모형 값."""
    p = replace(profile, shadow_sigma_db=0.0)
    cells = int(round(NOMINAL_DISTANCE_M / p.cell_size_m))
    grid = np.zeros((3, cells + 5), dtype=np.int8)
    for x in (cells // 2 - 2, cells // 2 + 2)[:NOMINAL_WALLS]:
        grid[:, x] = -1
    pos = np.array([[0, 1], [cells, 1]], dtype=np.int64)
    model = LinkModel(p, 2, seed=0)
    state = model.update(pos, grid, 0.0)
    if state.rate_bps[0, 1] <= 0:
        raise ValueError("two-node link is down for this profile")
    return state


def condition_link(name: str, queue_bytes: int = 1_000_000):
    """(프로필, LinkState, 모사기 파라미터, 규약 덮어쓰기)를 돌려준다."""
    profile = get_profile(CONDITIONS[name])
    state = two_node_state(profile)
    params = LinkParams(rate_bps=float(state.rate_bps[0, 1]), delay_s=0.0,
                        loss=profile.fixed_frame_loss, per_ref=float(state.per_ref[0, 1]),
                        per_ref_bytes=int(profile.per_ref_bytes), queue_bytes=queue_bytes,
                        mac_efficiency=float(profile.mac_efficiency))
    return profile, state, params, protocol_overrides(profile.name)


def rows_to_messages(rows):
    """재생용 메시지(전송 계층의 ``Message``): 모든 메시지를 노드 0에서 노드 1로 보낸다(경로 선택의 영향 제거)."""
    from sim2d.comm import Message, MessageKind
    return [Message(MessageKind.MAP_DELTA, 0, 0, 1, int(r["key"][3]), float(r["t_s"]), r["payload"]) for r in rows]
