"""[Gen.3.7] 무지도 대조군(명세 10절). 지도 메시지를 보내지 않는다. 위치와 목표는 환경의 I0가 그대로 공유한다(통신이 전혀 없다는
뜻이 아니다). 각 로봇의 믿음은 자기 센싱만으로 채워지고 팀 지표는 계속 집계된다. Bayer & Faigl 방법 전체를 재현하지 않으며
그 방법에 대한 우위는 주장하지 않는다(총괄 결정, `cresr_p`와 S-POS는 구현하지 않음)."""
from __future__ import annotations

from typing import Any

from .common import BaselinePolicy


class NoMapPolicy(BaselinePolicy):
    IMPLEMENTED = True
    METHOD_TAG = "nm"
    SENDS_MAPS = False                  # [Gen.3.7] 팔 선언(C9): 지도 메시지 없음(표현 'none'), direct 사용 없음
    USES_DIRECT = False

    def enqueue(self, env: Any, comm_state: Any, t_s: float) -> None:
        return None
