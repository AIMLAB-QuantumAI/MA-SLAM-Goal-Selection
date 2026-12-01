"""[Gen.3.7] MARBLE형(Ohradzansky 외, Field Robotics 2022) 기준선 자리(이후 단계에서 구현).

등록부(`sim2d_gen3.share_baselines.REGISTRY`)와 정책 이름은 이미 연결되어 있다. 이 모듈의 `MarblePolicy`만 채우고
`IMPLEMENTED = True`로 바꾸면 `make_policy`, 평가 하니스(`--share`), 조건 가드가 그대로 쓴다. 지금 만들면 명확한
`NotImplementedError`가 난다.

명세: `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` 6절(MD1~MD14, 시험 6.6절 14개, 메타 태그 marble_diff, 제어 20.2절 광고·요청).
옵션 이름(조정 격자 `scripts/gen3/tune_select.py`의 `GRID_KEYS`): advert_s(T_b), diff_s(T_d), scope(hop1, component).
공통 계약: `common.BaselinePolicy` 설명(C1 콜백은 의도만 기록, C3 `accept_map`, C4 `direct=True`, C5 `pack_meta`/`unpack_meta`와
`env.transport.delivered_meta`, C6 `_send_map`/`_send_control`), 공통 시험 `tests/gen3/test_share_baselines_common.py`.
"""
from __future__ import annotations

from .common import BaselinePolicy


class MarblePolicy(BaselinePolicy):
    IMPLEMENTED = False
    METHOD_TAG = "mb"
