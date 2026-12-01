"""[Gen.3.7] 기존 다중 로봇 지도 공유 방법 기준선 꾸러미(명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md`).

연결 방법(이후 작업자용)
------------------------
* 등록부는 ``REGISTRY``(정책 이름 -> (모듈 이름, 클래스 이름))이며 **이후 작업자는 고치지 않는다**. MARBLE형, MOCHA형, Shi형의
  자리는 이미 있다. 각 모듈(``marble.py``, ``mocha.py``, ``shi.py``)의 클래스를 채우고 ``IMPLEMENTED = True``로 바꾸면
  ``sim2d_gen3.share.make_policy``, 평가 하니스(``--share``), 조건 가드가 그대로 그 클래스를 쓴다.
* 정책 이름은 ``sim2d_gen3.share.BASELINE_SHARE_POLICIES``에 이미 들어 있다(``SHARE_POLICIES``에도 포함).
* 클래스는 ``common.BaselinePolicy``를 상속한다. 지켜야 할 계약은 그 클래스 설명(명세 5절 C1~C11)에 있다:
  콜백은 의도만 기록하고 발행은 ``enqueue``에서(C1, 환경이 검사), 병합 전 수용은 ``accept_map``(C3), 1홉 의미의 메시지는
  ``direct=True``(C4), 업무 식별자는 ``COM3`` 메타 꼬리로 바이트에 싣는다(C5, ``common.pack_meta``/``unpack_meta``, 태그는
  ``common.META_TAGS``), 제어 메시지는 ``PLAN`` 종류 JSON(명세 20.2절)으로 ``_send_control``을 쓴다.
* 옵션은 클래스의 ``OPTION_SCHEMA``(이름 -> ``common.OptionSpec``)로 선언한다. 하니스의 ``--share-opts``는 이 스키마로 형을
  바꾸고 검증한다(C2). 옵션 이름과 값은 조정 격자 ``scripts/gen3/tune_select.py``의 ``GRID_KEYS``와 ``_raw_grid``를 따른다
  (``tests/gen3/test_tune_select.py::test_tuning_select_rule``이 구현된 방법의 격자를 스키마로 검증한다).
* 공통 계약 시험은 ``tests/gen3/test_share_baselines_common.py``, 방법별 시험은 ``tests/gen3/test_share_baselines_<방법>.py``에
  명세의 시험 이름 그대로 둔다(MARBLE형 6.6절 14개, MOCHA형 7.6절 19개, Shi형 9.5절 16개).
"""
from __future__ import annotations

import importlib
from typing import Any, Dict

from .common import BaselinePolicy, OptionSpec, normalize_option_values

#: 정책 이름 -> (모듈, 클래스). 이후 작업자는 이 표를 고치지 않는다.
REGISTRY: Dict[str, tuple] = {
    "delta_crdt": ("delta_crdt", "DeltaCrdtPolicy"),
    "no_map": ("no_map", "NoMapPolicy"),
    "marble_diff": ("marble", "MarblePolicy"),
    "mocha_pull": ("mocha", "MochaPolicy"),
    "shi_ogm_sync": ("shi", "ShiPolicy"),
}

BASELINE_NAMES = tuple(REGISTRY)


def policy_class(name: str):
    """등록된 기준선 클래스(구현 여부와 무관하게 돌려준다)."""
    if name not in REGISTRY:
        raise ValueError(f"unknown baseline share policy {name!r}; choose from {BASELINE_NAMES}")
    module, cls = REGISTRY[name]
    return getattr(importlib.import_module(f"{__name__}.{module}"), cls)


def normalize_options(name: str, schema: Dict[str, OptionSpec], options: Dict[str, Any]) -> Dict[str, Any]:
    return normalize_option_values(name, schema, options)


def make_baseline(name: str, num_agents: int, **options: Any) -> BaselinePolicy:
    cls = policy_class(name)
    if not getattr(cls, "IMPLEMENTED", False):
        raise NotImplementedError(
            f"share policy {name!r} is registered but not implemented yet: fill {cls.__module__}.{cls.__name__} "
            f"(spec docs/research/proposal/20261201_s2_baseline_fidelity_spec.md) and set IMPLEMENTED = True")
    policy = cls(num_agents, **options)
    policy.name = name
    return policy
