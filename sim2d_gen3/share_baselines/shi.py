"""[Gen.3.7] Shi형(Shi 외, IROS 2024) 기준선 자리(이후 단계에서 구현).

등록부(`sim2d_gen3.share_baselines.REGISTRY`)와 정책 이름은 이미 연결되어 있다. 이 모듈의 `ShiPolicy`만 채우고
`IMPLEMENTED = True`로 바꾸면 `make_policy`, 평가 하니스(`--share`), 조건 가드가 그대로 쓴다. 지금 만들면 명확한
`NotImplementedError`가 난다.

명세: `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` 9절(SQ1~SQ10, 시험 9.5절 16개, 메타 태그 shi_package·shi_snapshot, Shi-R 표현은 transport.encode_com3의 표현 태그 1로 추가).
옵션 이름(조정 격자 `scripts/gen3/tune_select.py`의 `GRID_KEYS`): request_s(T_r), theta_fb("8", "32", "inf"), package_s(t_l).
공통 계약: `common.BaselinePolicy` 설명(C1 콜백은 의도만 기록, C3 `accept_map`, C4 `direct=True`, C5 `pack_meta`/`unpack_meta`와
`env.transport.delivered_meta`, C6 `_send_map`/`_send_control`), 공통 시험 `tests/gen3/test_share_baselines_common.py`.
"""
from __future__ import annotations

from .common import BaselinePolicy


class ShiPolicy(BaselinePolicy):
    IMPLEMENTED = False
    METHOD_TAG = "sh"
