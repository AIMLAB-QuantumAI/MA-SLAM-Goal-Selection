"""노트북 실행 보조: 동결 세대 절의 잠금(`LEGACY_LOCK`)과 확인 문구 검사(표준 라이브러리만).

세대 코드가 임포트해도 되는 거버넌스 모듈이다(레지스트리 `importable_by_generations`).
표준 사용법은 docs/governance/NOTEBOOK_STANDARD.md 6절.

    from scripts.governance.lib_notebook_guard import require_legacy_unlock
    RUN_GEN1_TRAIN = False
    LEGACY_LOCK = True
    LEGACY_CONFIRM = ""            # 실행하려면 "Gen.1.0 실행 확인"을 그대로 적는다
    if RUN_GEN1_TRAIN:
        require_legacy_unlock("Gen.1.0", LEGACY_LOCK, LEGACY_CONFIRM)
        ...
"""
from __future__ import annotations

import re

_REV = re.compile(r"^Gen\.([1-9][0-9]*)\.(0|[1-9][0-9]*)$")


class LegacyLocked(RuntimeError):
    """동결 세대 절을 잠금 해제 없이 실행하려 했다."""


def confirm_phrase(revision: str) -> str:
    """확인 문구. 개정 표기가 들어가므로 다른 세대·개정의 문구를 복사해 쓰면 거부된다."""
    if not _REV.match(revision):
        raise ValueError(f"개정 표기가 Gen.N.R 형식이 아니다: {revision!r}")
    return f"{revision} 실행 확인"


def require_legacy_unlock(revision: str, lock: bool, confirm: str) -> None:
    """`lock`이 거짓이고 `confirm`이 정확히 `"<revision> 실행 확인"`일 때만 통과한다. 아니면 LegacyLocked."""
    expected = confirm_phrase(revision)
    if lock is not False:
        raise LegacyLocked(f"{revision}는 동결 세대다. LEGACY_LOCK = False로 바꾸고 LEGACY_CONFIRM = {expected!r}를 "
                           "적은 뒤에만 실행한다. 저장된 결과는 '저장된 결과 보기' 셀로 본다.")
    if not isinstance(confirm, str) or confirm.strip() != expected:
        raise LegacyLocked(f"확인 문구가 맞지 않는다. LEGACY_CONFIRM = {expected!r}를 그대로 적는다.")
