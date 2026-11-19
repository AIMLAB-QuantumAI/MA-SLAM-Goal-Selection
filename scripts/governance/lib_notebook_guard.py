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
from typing import List, Optional

_REV = re.compile(r"^Gen\.([1-9][0-9]*)\.(0|[1-9][0-9]*)$")


class LegacyLocked(RuntimeError):
    """동결 세대 절을 잠금 해제 없이 실행하려 했다."""


class LegacyGuardMissing(RuntimeError):
    """동결 세대 절의 실행 게이트가 이 셸에 없다(절 첫 셀을 아직 실행하지 않았다)."""


def confirm_phrase(revision: str) -> str:
    """확인 문구. 개정 표기가 들어가므로 다른 세대·개정의 문구를 복사해 쓰면 거부된다."""
    if not _REV.match(revision):
        raise ValueError(f"개정 표기가 Gen.N.R 형식이 아니다: {revision!r}")
    return f"{revision} 실행 확인"


def require_legacy_unlock(revision: str, lock: bool, confirm: str) -> None:
    """`lock`이 거짓이고 `confirm`이 정확히 `"<revision> 실행 확인"`일 때만 통과한다. 아니면 LegacyLocked."""
    expected = confirm_phrase(revision)
    if lock is not False:
        raise LegacyLocked(f"{revision}는 동결 세대다. 잠금을 풀고(표준 셀은 LEGACY_LOCK = False, 조립 노트북의 절은 절 제어 셀의 GEN<N>_UNLOCKED = True) "
                           f"LEGACY_CONFIRM = {expected!r}를 적은 뒤에만 실행한다. 저장된 결과는 '저장된 결과 보기' 셀로 본다.")
    if not isinstance(confirm, str) or confirm.strip() != expected:
        raise LegacyLocked(f"확인 문구가 맞지 않는다. LEGACY_CONFIRM = {expected!r}를 그대로 적는다.")


# ---------------------------------------------------------------------------------------------- 실행 게이트(Gen.2.1)
# 동결 세대 절에 옮겨 놓은 원본 코드 셀은 "스위치가 꺼져 있으면 아무 일 없이 끝나야" 한다(오류도 아니다). 셀 안에서 예외를
# 던지면 오류 상태가 되어 '모두 실행'이 거기서 멈추고, 들여쓰기를 하면 원본 글자가 바뀐다. 그래서 절 첫 셀이 IPython 입력
# 변환기(게이트)를 걸어 두고, 변환기가 스위치(`RUN_GEN<N>_SECTION`)가 꺼진 동안 표지 줄 아래의 원본 코드를 빈 줄로 바꾼다.
# 게이트가 없는 셸에서는 셀 앞머리의 `require_legacy_gate()`가 원본 코드보다 먼저 멈춘다(잠금 없이 도는 일이 없다).
LEGACY_MARKER_RE = re.compile(r"^# ----- 원본 코드 시작: Generation ([1-9][0-9]*) -----\s*$")


def legacy_marker(generation: int) -> str:
    """셀 앞머리와 원본 코드 사이의 표지 줄(이 줄 아래는 원본 그대로다)."""
    if not isinstance(generation, int) or isinstance(generation, bool) or generation < 1:
        raise ValueError(f"세대 번호는 1 이상의 정수여야 한다: {generation!r}")
    return f"# ----- 원본 코드 시작: Generation {generation} -----"


def _current_shell():
    try:
        from IPython import get_ipython
    except ImportError:                                    # pragma: no cover - IPython이 없는 환경
        return None
    return get_ipython()


def legacy_gate_transformer(lines: List[str]) -> List[str]:
    """IPython 입력 변환기: 표지 줄 아래를 스위치가 꺼진 동안 빈 줄로 바꾼다(줄 수는 그대로여서 줄 번호가 맞는다)."""
    for i, line in enumerate(lines):
        m = LEGACY_MARKER_RE.match(line.rstrip("\r\n"))
        if not m:
            continue
        shell = _current_shell()
        ns = getattr(shell, "user_ns", None) or {}
        if ns.get(f"RUN_GEN{int(m.group(1))}_SECTION", False):      # 켜짐: 원본 코드를 그대로 둔다(잠금은 셀 앞머리가 본다)
            return lines
        return list(lines[:i + 1]) + ["\n" if tail.endswith("\n") else "" for tail in lines[i + 1:]]
    return lines


legacy_gate_transformer._legacy_gate = True            # type: ignore[attr-defined]


def install_legacy_gate(shell=None) -> bool:
    """이 셸에 실행 게이트(입력 변환기)를 건다. 새로 걸었으면 True, 이미 있으면 False. IPython 셸이 없으면 LegacyGuardMissing."""
    shell = shell if shell is not None else _current_shell()
    if shell is None or not hasattr(shell, "input_transformers_post"):
        raise LegacyGuardMissing("IPython 셸이 아니어서 실행 게이트를 걸 수 없다. 노트북 커널에서 실행한다.")
    if any(getattr(f, "_legacy_gate", False) for f in shell.input_transformers_post):
        return False
    shell.input_transformers_post.append(legacy_gate_transformer)
    return True


def has_legacy_gate(shell=None) -> bool:
    shell = shell if shell is not None else _current_shell()
    return bool(shell is not None and any(getattr(f, "_legacy_gate", False)
                                          for f in getattr(shell, "input_transformers_post", [])))


def require_legacy_gate(shell=None) -> None:
    """원본 코드 셀 앞머리가 부른다: 게이트가 없으면 원본 코드가 잠금 없이 실행될 수 있으므로 LegacyGuardMissing으로 멈춘다."""
    if not has_legacy_gate(shell):
        raise LegacyGuardMissing("실행 게이트가 없다. 이 절의 첫 셀(절 제어 셀)을 먼저 실행한다. 게이트 없이는 원본 코드를 실행하지 않는다.")


def split_legacy_cell(source: str, generation: Optional[int] = None):
    """표지 줄로 셀을 (앞머리, 원본 코드)로 나눈다. 표지가 없으면 None. 원본 코드는 표지 줄 다음 줄부터 끝까지 한 글자도 바꾸지 않는다."""
    pos = 0
    for line in source.splitlines(keepends=True):
        m = LEGACY_MARKER_RE.match(line.rstrip("\r\n"))
        if m and (generation is None or int(m.group(1)) == generation):
            return source[:pos + len(line)], source[pos + len(line):]
        pos += len(line)
    return None
