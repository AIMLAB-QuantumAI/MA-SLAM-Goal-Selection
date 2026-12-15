"""S5 판정기: 관문 G5(F0 일곱 칸)와 G5F(F1 세 칸)(`docs/research/proposal/20261215_s5_prereg.json` ``g5``, ``g5f``, ``statistics``,
``futility``, ``freeze_mask``, 명세 6.4절 시험 목록). 결과 행을 읽기만 한다.

재사용(``g4_decide.py``, ``g2_decide.py``, ``g3_decide.py``는 고치지 않는다)
- ``g4_decide.Data``, ``cell``, ``effect``, ``flatten_row``: 색인 행렬 하나를 모든 칸에 쓰는 비와 재표집, 칸 값, 값 규칙.
- ``g2_decide``: +∞ 분위수, p값, Holm, 무악화 칸, 교환 완료율 형 검사.
확장: 비교 집합 S와 N을 인자로 받고(고정 상수 ``LITERATURE``에 기대지 않는다), 우월 칸이 두 목표 조건, H37 무회귀(FAIL-REG), K_f10 지식 칸,
F1 상대 검열 칸, 교환 완료율은 MB, MO, DC, SH에만, C2 바이트 칸과 C4 칸, 기준선별 C3 문장 자격(``c3_statements``), 첫 줄의 비교 집합과
제외 팔, F1 일정의 팔 사이 동일성(FAIL-DATA), 무익 검사 (i)(ii)와 CUR 동일성 검사, 규칙 커밋 가린 해시 대조(FAIL-FREEZE).

비교 집합. S는 호출자가 정하지 않는다. 사전등록 ``arms.DC.include``, ``arms.SH.include``에서 만들고 S4 조정 기록
(``20261207_gen38_prereg.json`` ``phase2_freeze.selected.literature``, 상태 ``SELECTED``가 포함)과 대조한다(:func:`comparison_set`).
둘이 다르거나 채워지지 않았으면 FAIL-FREEZE다. 제외된 팔이 있으면 첫 줄에 이름을 적고 일반 문장(``general_statement_allowed``)은 거짓이다.

경계 비교. 한계와 맞닿는 비교(검열 상한, 기준선 검열 0.25, 교환 완료율 0.50, 무익 검사 0과 +0.05)는 모두 :data:`TOL` = 1e-12 하나로 같은
쪽에 넣는다(:func:`at_most`, :func:`at_least`).

판정 경로. :func:`flatten_row`는 원 행 하나의 값 규칙을, :func:`judge_records`는 단위 기록을 동결 계획과 맞춰 판정 행으로 만들고
:func:`decide`를 부르며, :func:`judge`는 운영 경로다(``queue_state.json``의 ``ended``가 참이기 전에는 행을 읽지 않고 봉인 분할 경로는 거부한다).

사용:
    python scripts/gen3/analysis/g5_decide.py freeze-check [--prereg <사양>]
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261215_s5_prereg.json"
PREREG_RELPATH = "docs/research/proposal/20261215_s5_prereg.json"
S4_PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261207_gen38_prereg.json"
#: 규칙 커밋(사전등록 JSON, 충실 명세, 사전등록 문서가 감사를 통과한 커밋). ``phase2_freeze.rules_commit.commit``는 가려진 칸이라 이 상수가
#: 기준이다. 다른 커밋을 대조하려면 이 상수를 고치는 규칙 변경으로만 한다.
RULES_COMMIT = "dc7559a75dcef7e2e8c8439be66ac5f0262f7835"
#: 경계 비교의 허용 오차 하나(부동소수 오차가 한계와 같은 값을 반대쪽으로 넘기지 않게 한다).
TOL = 1e-12
B_DEFAULT = 10_000
SEED = 20261201
ALPHA = 0.025
NI_MARGIN = 1.05
KNOW_MARGIN = 0.95
BCENS_LIMIT = 0.25
XCHG_LIMIT = 0.50
CENS_SLACK, CENS_CAP = 0.02, 0.05
XCHG_CONDITION = "rate1e4"
#: F1(고장 축)을 평가하는 조건 셋(사전등록 ``evaluation.faults.F1``). 칸 라벨은 ``<조건>+f1``.
F1_CONDITIONS = ("rate1e4", "sub_ghz_lowrate", "loss30")
POLICIES = ("R1", "R1+AB")
GATES = ("G5", "G5F")
PROPOSED, H37, CUR = "P5", "H37", "CUR"
#: 비교 집합 S의 표준 순서(첫 줄과 표에 쓴다). DC와 SH는 S4 조정 상태에 따라 들어온다.
S_ORDER = ("MB", "MO", "DC", "SH", "KF", "KT", "IK")
S_REQUIRED = ("MB", "MO", "KF", "KT", "IK")
EXCHANGE_ARMS = ("MB", "MO", "DC", "SH")
OPTIONAL_ARM = "IK-B"
OPTIONAL_LITERATURE = ("DC", "SH")
#: 평가 정책 집합은 둘 다(풀링 집합 포함) 또는 자동 축소(사전등록 ``downscale.rule_1``)의 R1+AB 하나뿐이다.
POLICY_CHOICES = (("R1", "R1+AB"), ("R1+AB",))
HORIZON = 1200
TEAM_SIZE = 16
F1_KINDS = ("actuator_failed", "actuator_failed", "shutdown")
F1_POST_FAULT_GAP = 10
FAULT_ROW_KEYS = ("faults", "fault_spec", "fault_spec_sha256", "fault_schedule", "fault_events")
#: 실패 코드 표시 순서(사전등록 ``g5.fail_codes_display_order``). G5F는 FAIL-BCENS와 FAIL-XCHG를 판정하지 않는다.
FAIL_ORDER = ("FAIL-FREEZE", "FAIL-REGRESS", "FAIL-INFEAS", "FAIL-FUTILE", "FAIL-DATA", "FAIL-KEYS", "FAIL-VALUE",
              "FAIL-BCENS", "FAIL-XCHG", "FAIL-PERF", "FAIL-NEG", "FAIL-REG", "FAIL-CENS", "FAIL-KNOW")
NOT_AT_F1 = ("FAIL-BCENS", "FAIL-XCHG")
LABEL = "개발 세트(val_v2) 새 시드 비교"
EXCLUDE_REASON = "조정 실행 불가"
#: 무익 검사(사전등록 ``futility``)
FUTILITY_I_CONDITION = "sub_ghz_lowrate"
FUTILITY_II_CONDITIONS = ("rate1e4", "sub_ghz_lowrate")
DELTA_LIMIT = 0.05
TUNING_EPISODES = 84
TUNING_PER_CONDITION = 12
#: ``phase2_freeze``의 필수 필드(판정 경로가 읽는다). ``plans``와 ``expect``의 구조는 S4와 같다고 가정한다(``plans.eval``: ``maps``,
#: ``map_families``, ``condition_arm``, ``shards``; ``expect.eval``: ``harness_sha256``, ``by_condition``, ``by_model`` ...).
PHASE2_FIELDS = ("status", "rules_commit", "selected", "evaluation_plan_sha256", "tuning_plan_sha256", "source_hashes",
                 "futility_deltas", "plans", "expect")
SOURCE_HASH_KEYS = ("harness_sha256", "source_sha256", "arm_source_sha256")

_MODS: Dict[str, Any] = {}


def at_most(value: float, limit: float) -> bool:
    """``value <= limit``를 :data:`TOL` 안에서(한계와 같은 값은 통과)."""
    return float(value) <= float(limit) + TOL


def at_least(value: float, limit: float) -> bool:
    """``value >= limit``를 :data:`TOL` 안에서(한계와 같은 값은 통과)."""
    return float(value) >= float(limit) - TOL


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"g5_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def g4():
    return _module("g4_decide", "scripts/gen3/analysis/g4_decide.py")


def g3():
    return g4().g3()


def g2():
    return g4().g2()


def s4tune():
    return g4().s4tune()


def load_prereg(path: Optional[Path] = None) -> Dict[str, Any]:
    return json.loads(Path(path or PREREG_PATH).read_text(encoding="utf-8"))


def load_s4_record(path: Optional[Path] = None) -> Dict[str, Any]:
    """S4 사전등록 JSON(조정 기록 ``phase2_freeze.selected``와 평가 지도 ``evaluation.maps``가 있는 파일). 읽기만 한다."""
    return json.loads(Path(path or S4_PREREG_PATH).read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------------ 비교 집합(S4 기록과 대조)
def include_flag(value: Any) -> Optional[bool]:
    """``arms.<DC|SH>.include`` 값 -> 참, 거짓, 또는 채워지지 않음(None). 문자열은 included/excluded 계열만 읽고 ``fill_before_freeze``
    같은 안내 문구는 채워지지 않은 것으로 본다."""
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("true", "yes", "include", "included"):
            return True
        if text in ("false", "no", "exclude", "excluded"):
            return False
    return None


def s4_inclusion(s4_record: Optional[Mapping[str, Any]]) -> Dict[str, Optional[bool]]:
    """S4 조정 기록에서 DC와 SH의 포함 여부(``selected.literature.<팔>.status == 'SELECTED'``). 기록에 팔이 없으면 None."""
    lit = (((s4_record or {}).get("phase2_freeze") or {}).get("selected") or {}).get("literature")
    out: Dict[str, Optional[bool]] = {}
    for arm in OPTIONAL_LITERATURE:
        entry = lit.get(arm) if isinstance(lit, Mapping) else None
        out[arm] = None if not isinstance(entry, Mapping) else entry.get("status") == "SELECTED"
    return out


def comparison_set(prereg: Mapping[str, Any], s4_record: Optional[Mapping[str, Any]] = None, *,
                   stop: bool = False) -> Dict[str, Any]:
    """비교 집합 S와 제외 팔. S = 필수 다섯(MB, MO, KF, KT, IK) + ``arms.DC.include``, ``arms.SH.include``가 참인 팔(표준 순서).
    ``excluded`` = {DC, SH} - S. S4 조정 기록(``s4_record``, 없으면 파일에서 읽는다)의 포함 여부와 다르거나 ``include``가 채워지지
    않았으면 ``problems``에 적는다(FAIL-FREEZE). 돌려주는 값은 ``{"S", "excluded", "problems", "s4_included"}``.

    ``stop=True``는 튜닝 중단 판정용이다(사전등록 8.7절: DC와 SH의 제외는 S4 조정 선택 상태만으로 정한다). ``include``는 평가 동결 때
    채워지므로 S와 제외 팔은 S4 기록(``selected.literature.<팔>.status == 'SELECTED'``)에서 읽고, ``include``가 이미 채워져 있을 때만
    S4 기록과 대조한다(다르면 문제). ``fill_before_freeze`` 안내 문구 그대로인 칸은 문제가 아니다."""
    problems: List[str] = []
    if s4_record is None:
        try:
            s4_record = load_s4_record()
        except (OSError, ValueError) as exc:
            problems.append(f"the S4 tuning record cannot be read ({exc})")
            s4_record = {}
    theirs = s4_inclusion(s4_record)
    arms = prereg.get("arms") or {}
    included: List[str] = []
    for arm in OPTIONAL_LITERATURE:
        raw = (arms.get(arm) or {}).get("include") if isinstance(arms.get(arm), Mapping) else None
        flag = include_flag(raw)
        if flag is None and not stop:
            problems.append(f"arms.{arm}.include {raw!r} is not filled with true or false")
        if theirs[arm] is None:
            problems.append(f"the S4 record has no phase2_freeze.selected.literature.{arm}")
        if flag is not None and theirs[arm] is not None and flag != theirs[arm]:
            problems.append(f"arms.{arm}.include is {flag} but the S4 tuning record says "
                            f"{'SELECTED' if theirs[arm] else 'not SELECTED'} for {arm}")
        if (theirs[arm] is True) if stop else flag:
            included.append(arm)
    S = [a for a in S_ORDER if a in S_REQUIRED or a in included]
    return {"S": S, "excluded": [a for a in OPTIONAL_LITERATURE if a not in included], "problems": problems,
            "s4_included": theirs}


def policy_problem(policies: Sequence[str]) -> Optional[str]:
    """정책 집합은 (R1, R1+AB) 둘 또는 R1+AB 하나만 받는다(사전등록 ``downscale``). 그 밖은 사유 문자열."""
    pols = tuple(policies)
    if len(set(pols)) != len(pols) or tuple(p for p in POLICIES if p in pols) not in POLICY_CHOICES \
            or set(pols) - set(POLICIES):
        return f"policies {list(pols)!r} are neither the pair {list(POLICIES)} nor ['R1+AB'] alone"
    return None


# ------------------------------------------------------------------------------------------------ 사양과 칸 정의
def f1_label(cond: str) -> str:
    """F1 칸 라벨(사전등록 ``fault_axis.cell_label_rule``): ``<조건>+f1``."""
    return f"{cond}+f1"


def strata(prereg: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    """관문별 칸 정의. G5는 F0 일곱 조건, G5F는 F1 세 조건(라벨 ``<조건>+f1``)."""
    ev = prereg["evaluation"]
    f1 = [f1_label(c) for c in ev["faults"]["F1"]]
    return {"G5": {"conds": list(ev["conditions"]), "sup": list(prereg["g5"]["superiority"]["conditions"]), "kfield": "k25",
                   "cap": CENS_CAP, "f1": False},
            "G5F": {"conds": f1, "sup": list(prereg["g5f"]["superiority"]["conditions"]), "kfield": "kf10", "cap": None,
                    "f1": True}}


def spec_problems(prereg: Mapping[str, Any]) -> List[str]:
    """사양 JSON과 이 판정기 상수의 어긋남(FAIL-FREEZE). 키가 없어도 예외를 내지 않는다."""
    out: List[str] = []
    st = prereg.get("statistics") or {}
    for key, want in (("alpha", ALPHA), ("ni_margin", NI_MARGIN), ("know_margin", KNOW_MARGIN), ("B", B_DEFAULT),
                      ("baseline_censoring_limit", BCENS_LIMIT), ("exchange_limit", XCHG_LIMIT)):
        if st.get(key) != want:
            out.append(f"statistics.{key} {st.get(key)!r} differs from the judge's {want!r}")
    if str(SEED) not in str(st.get("rng", "")):
        out.append(f"statistics.rng does not name the seed {SEED}")
    g5 = prereg.get("g5") or {}
    if tuple(g5.get("fail_codes_display_order") or ()) != FAIL_ORDER:
        out.append("g5.fail_codes_display_order differs from the judge's code order")
    ev = prereg.get("evaluation") or {}
    if tuple(ev.get("seeds") or ()) != (10, 11, 12, 13, 14):
        out.append(f"evaluation.seeds {ev.get('seeds')!r} differ from 10-14")
    f1 = list((ev.get("faults") or {}).get("F1") or [])
    if not f1 or not set(f1) <= set(ev.get("conditions") or ()):
        out.append("evaluation.faults.F1 is not a subset of evaluation.conditions")
    elif sorted(f1) != sorted(F1_CONDITIONS):
        out.append(f"evaluation.faults.F1 {f1!r} differ from the F1 conditions {list(F1_CONDITIONS)}")
    sup0 = list(((g5.get("superiority") or {}).get("conditions")) or [])
    sup1 = list((((prereg.get("g5f") or {}).get("superiority")) or {}).get("conditions") or [])
    if sup0 != [XCHG_CONDITION, "sub_ghz_lowrate"]:
        out.append(f"g5.superiority.conditions {sup0!r} differ from the judge's")
    if sup1 != [f1_label(c) for c in sup0]:
        out.append(f"g5f.superiority.conditions {sup1!r} are not the F1 labels of the G5 target conditions")
    return out


def table_keys() -> Tuple[str, ...]:
    """판정 행의 키: g4 판정 행(S3 판정 행 + 교환 완료율) + K_f10, 고장 일정, 고장 사건 일치 표지, K_f10 시점 기록의 ``carried``
    (8.9절 이월 비율 보고용). F0 행은 None, None, True, None."""
    return tuple(g4().table_keys()) + ("kf10", "schedule", "events_ok", "carried")


def pol_sets(policies: Sequence[str]) -> Tuple[Tuple[str, Tuple[str, ...]], ...]:
    """정책 집합. 두 정책이면 R1, R1+AB, pooled. 정책 하나만 평가했으면 풀링 집합을 버리고 그 정책 하나(축소 규칙)."""
    pols = tuple(policies)
    if len(pols) == 1:
        return ((pols[0], pols),)
    return tuple((p, (p,)) for p in pols) + (("pooled", pols),)


# ------------------------------------------------------------------------------------------------ 원 행 -> 판정 행
def f1_frozen(prereg: Mapping[str, Any], cond: str) -> Dict[str, Any]:
    """동결된 F1 값. ``cond``는 기본 조건 이름(``+f1`` 없이)이다. ``s_f``는 ``f1.s_f_rule.s_f_per_condition``이 표이면 그 조건의 값,
    아니면 ``f1.s_f_rule.s_f``다. ``entries``는 ``f1.schedule_table.entries``(채워졌을 때만, 형식 ``{"<지도>|<시드>": [[단계, 로봇,
    종류], ...]}``). ``n``은 ``common.n_robots``. 읽을 수 없으면 ``problem``에 사유가 있다."""
    G3 = g3()
    f1 = prereg.get("f1") or {}
    rule = f1.get("s_f_rule") or {}
    per, single = rule.get("s_f_per_condition"), rule.get("s_f")
    s_f, scope, table, problem = None, None, None, None
    if isinstance(per, Mapping) and per:
        if not all(G3.is_int(v) and int(v) >= 0 for v in per.values()):
            problem = "f1.s_f_rule.s_f_per_condition holds a value that is not a non-negative integer"
        elif cond not in per:
            problem = f"f1.s_f_rule.s_f_per_condition has no s_f for {cond!r}"
        else:
            s_f, scope, table = int(per[cond]), "per_condition", {str(k): int(v) for k, v in per.items()}
    elif G3.is_int(single) and int(single) >= 0:
        s_f, scope = int(single), "single"
    else:
        problem = "f1.s_f_rule holds no frozen s_f (s_f or s_f_per_condition is not filled with integers)"
    entries = (f1.get("schedule_table") or {}).get("entries")
    n = (prereg.get("common") or {}).get("n_robots")
    return {"s_f": s_f, "scope": scope, "table": table, "entries": entries if isinstance(entries, Mapping) else None,
            "n": int(n) if G3.is_int(n) and int(n) >= 3 else TEAM_SIZE, "problem": problem}


class DataProblem(str):
    """:func:`flatten_row`가 돌려주는 문제 사유 가운데 FAIL-DATA로 읽을 것(동결 일정표와 다른 일정, 사전등록 4절). 문자열이므로 코드를
    모르는 호출자는 그대로 쓰고, :func:`judge_records`만 이 형으로 FAIL-DATA와 FAIL-VALUE를 가른다."""


def flatten_row(row: Mapping[str, Any], arm: str, cond: str, policy: str, family: str, *, f1: bool = False,
                prereg: Optional[Mapping[str, Any]] = None) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """원 행 하나의 값 규칙(g4 ``flatten_row`` + F1 규칙). ``cond``는 칸 라벨이다(F1이면 ``<조건>+f1``). F0 행에는 고장 키가 없어야
    하고, F1 행은 ``faults == 'f1'``, ``fault_spec.s_f``, 서로 다른 로봇 셋(번호는 0 이상 N 미만)의 일정(구동부 고장 2 + 셧다운 1,
    모두 ``s_f``), 사건 목록, ``steps``, 그리고 결정 ``s_f`` + 10의 시점 기록(``decision``, ``carried``, ``min_robot_knowledge``)을
    가져야 한다. ``kf10``은 그 시점의 최소 로봇 지식이고 일찍 끝난 에피소드의 이월 값(``carried``)도 같은 방식으로 읽는다.
    ``prereg``를 주면 F1 행을 동결 값과도 대조한다: ``fault_spec.s_f``가 동결 ``s_f``(단일 값 또는 조건별 표)와 같아야 하고
    (``s_f_table``이 있으면 표도), ``f1.schedule_table.entries``가 채워져 있으면 일정의 (로봇, 종류) 열이 그 표의 ``<지도>|<시드>``
    항목과 같아야 한다(다르면 :class:`DataProblem`: 사전등록 4절, 동결 일정표와 다른 일정은 FAIL-DATA). 판정 행의 ``carried``는 그 시점
    기록의 이월 표지다(F0 행은 None)."""
    flat, bad = g4().flatten_row(row, arm, cond, policy, family)
    if bad:
        return None, bad
    out = dict(flat, kf10=None, schedule=None, events_ok=True, carried=None)
    present = [k for k in FAULT_ROW_KEYS if k in row]
    if not f1:
        return (None, f"an F0 row carries fault keys {present}") if present else (out, None)
    G3 = g3()
    frozen = f1_frozen(prereg, cond[:-len("+f1")] if cond.endswith("+f1") else cond) if prereg is not None else None
    n_robots = frozen["n"] if frozen else TEAM_SIZE
    spec = row.get("fault_spec")
    if row.get("faults") != "f1" or not isinstance(spec, Mapping) or not G3.is_int(spec.get("s_f")) or int(spec["s_f"]) < 0:
        return None, "an F1 row needs faults == 'f1' and fault_spec.s_f (a non-negative integer)"
    s_f = int(spec["s_f"])
    sched, events, steps = row.get("fault_schedule"), row.get("fault_events"), row.get("steps")
    if not (isinstance(sched, (list, tuple)) and len(sched) == 3
            and all(isinstance(e, (list, tuple)) and len(e) == 3 and G3.is_int(e[0]) and G3.is_int(e[1])
                    and isinstance(e[2], str) for e in sched)):
        return None, "fault_schedule is not three (step, agent, kind) entries"
    if (tuple(e[2] for e in sched) != F1_KINDS or any(int(e[0]) != s_f for e in sched)
            or any(not 0 <= int(e[1]) < n_robots for e in sched) or len({int(e[1]) for e in sched}) != 3):
        return None, (f"fault_schedule is not two actuator_failed and one shutdown of three distinct robots (0 <= index < "
                      f"{n_robots}) at s_f")
    if frozen is not None:
        if frozen["problem"]:
            return None, frozen["problem"]
        if s_f != frozen["s_f"]:
            return None, f"fault_spec.s_f {s_f} differs from the frozen s_f {frozen['s_f']}"
        recorded = spec.get("s_f_table")
        if frozen["table"] is not None:
            if not isinstance(recorded, Mapping) or {str(k): v for k, v in recorded.items()} != frozen["table"]:
                return None, "fault_spec.s_f_table differs from the frozen per-condition s_f table"
        elif recorded:
            return None, "fault_spec.s_f_table is set but the frozen s_f is a single value"
        if frozen["entries"] is not None:
            want = frozen["entries"].get(f"{row.get('map_id')}|{row.get('seed')}")
            if not (isinstance(want, (list, tuple)) and len(want) == 3
                    and all(isinstance(e, (list, tuple)) and len(e) == 3 and G3.is_int(e[1]) for e in want)):
                return None, f"no frozen fault schedule for {row.get('map_id')}|{row.get('seed')} in f1.schedule_table.entries"
            if [(int(e[1]), str(e[2])) for e in want] != [(int(e[1]), str(e[2])) for e in sched]:
                return None, DataProblem("fault_schedule robots or kinds differ from f1.schedule_table.entries")
    if not isinstance(events, (list, tuple)) or not G3.is_int(steps) or int(steps) < 1:
        return None, "fault_events is not a list or steps is not a positive integer"
    cp = G3.dig(row, "gen2", "checkpoints", str(s_f + F1_POST_FAULT_GAP))
    if (not isinstance(cp, Mapping) or not G3.is_int(cp.get("decision")) or int(cp["decision"]) != s_f + F1_POST_FAULT_GAP
            or not isinstance(cp.get("carried"), (bool, np.bool_))):
        return None, f"checkpoint {s_f + F1_POST_FAULT_GAP} missing, decision differs or carried is not a bool"
    k = cp.get("min_robot_knowledge")
    if not G3.is_number(k) or not 0.0 <= float(k) <= 1.0:
        return None, f"min_robot_knowledge at checkpoint {s_f + F1_POST_FAULT_GAP} is not a finite number in [0, 1]"
    # 사건은 결정 s_f가 실행된 에피소드(steps > s_f)에만 있고, 그 에피소드에서는 일정과 같은 (로봇, 종류) 셋이 s_f에 나타난다.
    want = sorted((int(a), str(kd)) for _s, a, kd in sched) if int(steps) > s_f else []
    ok = (len(events) == len(want) and all(isinstance(e, Mapping) and e.get("step") == s_f for e in events)
          and sorted((e.get("agent_index"), str(e.get("kind")).lower()) for e in events if isinstance(e, Mapping)) == want)
    out.update(kf10=float(k), schedule=tuple((int(a), int(b), str(c)) for a, b, c in sched), events_ok=bool(ok),
               carried=bool(cp["carried"]))
    return out, None


# ------------------------------------------------------------------------------------------------ 칸
def _holm_family(p_by_key: Mapping[str, float], order: Sequence[str]) -> List[str]:
    return g2().holm(dict(p_by_key), list(order), ALPHA)


def gate(data, prereg: Mapping[str, Any], gname: str, S: Sequence[str], N: Sequence[str], policies: Sequence[str],
         proposed: str = PROPOSED, h37: str = H37) -> Tuple[List[str], Dict[str, Any], Dict[str, Any]]:
    """G5 또는 G5F의 칸. ``S``(우월과 무악화 대상)와 ``N``(검열과 지식 대상 = S + H37)은 인자다(고정 상수에 기대지 않는다).
    돌려주는 값은 (코드, 칸, 부가: 개별 문장, C2, C4, C3). 칸 키는 g4 ``gate_g2r``와 같다(``<조건>|<기준선>|<집합>``)."""
    G4, G = g4(), g2()
    st = strata(prereg)[gname]
    f1, conds, sup, kfield = st["f1"], st["conds"], st["sup"], st["kfield"]
    sets, pooled, P = pol_sets(policies), tuple(policies), proposed
    cells: Dict[str, Dict[str, Any]] = {k: {} for k in ("superiority", "no_harm", "regression", "censoring", "knowledge",
                                                        "baseline_censoring", "exchange")}
    xchg_bad: List[str] = []
    for base in S:                                                   # 교환 완료율은 MB, MO, DC, SH에만(F0)
        if f1 or base not in EXCHANGE_ARMS:
            continue
        per = {}
        for p in pooled:
            ex = [data.row(base, XCHG_CONDITION, p, m, s)["exchange"] for m in data.map_ids for s in data.seeds]
            per[p] = {"num": int(sum(v[0] for v in ex)), "den": int(sum(v[1] for v in ex))}
        num, den = sum(v["num"] for v in per.values()), sum(v["den"] for v in per.values())
        ok = den > 0 and at_least(num / den, XCHG_LIMIT)
        cells["exchange"][base] = {"num": num, "den": den, "rate": num / den if den else None, "per_policy": per, "pass": bool(ok)}
        if not ok:
            xchg_bad.append(base)
    for base in S:
        for cond in sup:                                             # 우월: 풀링, 모든 칸에서 p_sup ≤ 0.025(교집합-합집합)
            c = G4.cell(data, [P], [base], cond, pooled)
            cells["superiority"][f"{cond}|{base}"] = dict(c, **{"pass": bool(c["p_sup"] <= ALPHA)})
        for cond in conds:
            for label, pols in sets:                                 # 무악화(S), 무회귀(H37), 지식(N)
                c = G4.cell(data, [P], [base], cond, pols)
                cells["no_harm"][f"{cond}|{base}|{label}"] = dict(
                    c, **{"pass": bool(G.no_worse_cell(c["p_ni"], c["p_worse"], c["point"]))})
            for p in policies:
                cb = data.censor_rate(base, cond, p)
                cells["baseline_censoring"][f"{cond}|{base}|{p}"] = {"c_B": cb, "pass": bool(at_most(cb, BCENS_LIMIT))}
    for cond in conds:
        for label, pols in sets:
            c = G4.cell(data, [P], [h37], cond, pols)
            cells["regression"][f"{cond}|{h37}|{label}"] = dict(c, **{"pass": bool(G.no_worse_cell(c["p_ni"], c["p_worse"], c["point"]))})
    for base in N:
        for cond in conds:
            for label, pols in sets:
                kp, kd = data.ratio([P], [base], cond, pols, kfield)
                p_kni = G.p_at_most(kd, KNOW_MARGIN)
                cells["knowledge"][f"{cond}|{base}|{label}"] = {"point": kp, "ci": G4.interval(kd), "p_kni": p_kni,
                                                                "pass": bool(p_kni <= ALPHA)}
            for p in policies:
                ch, cb = data.censor_rate(P, cond, p), data.censor_rate(base, cond, p)
                limit = cb + CENS_SLACK if st["cap"] is None else min(cb + CENS_SLACK, st["cap"])
                cells["censoring"][f"{cond}|{base}|{p}"] = {f"c_{P}": ch, "c_B": cb, "pass": bool(at_most(ch, limit))}
    parts = [("baseline_censoring", "FAIL-BCENS"), ("exchange", "FAIL-XCHG"), ("superiority", "FAIL-PERF"),
             ("no_harm", "FAIL-NEG"), ("regression", "FAIL-REG"), ("censoring", "FAIL-CENS"), ("knowledge", "FAIL-KNOW")]
    codes = [code for part, code in parts if not (f1 and code in NOT_AT_F1) and not all(v["pass"] for v in cells[part].values())]
    # 개별 문장: 우월 칸 전체의 Holm 가족(|S| x 2 칸, 0.025). 개별 문장은 기준선의 두 칸이 모두 기각될 때만이다.
    order = [f"{cond}|{base}" for base in S for cond in sup]
    rejected = _holm_family({k: cells["superiority"][k]["p_sup"] for k in order}, order)
    statements = [b for b in S if all(f"{c}|{b}" in rejected for c in sup) and b not in xchg_bad]
    extra: Dict[str, Any] = {"statements": statements, "holm_family_size": len(order), "holm_rejected": rejected,
                             "exchange_skipped": [a for a in list(S) + [h37] if a not in EXCHANGE_ARMS or f1]}
    if not f1:
        c2, c4 = {}, {}
        for base in S:                                               # C2: 바이트 비의 p_c2 = (1 + #{R*_bytes ≥ 1.00}) / (B + 1)
            for cond in sup:
                pt, dr = data.ratio([P], [base], cond, pooled, "bapp")
                p_c2 = G.p_at_least(dr, 1.0)
                c2[f"{cond}|{base}"] = {"point": pt, "ci": G4.interval(dr), "p_c2": p_c2, "supported": bool(p_c2 <= ALPHA)}
        c2_rej = _holm_family({k: v["p_c2"] for k, v in c2.items()}, order)
        extra["c2"] = {"cells": c2, "holm_rejected": c2_rej, "gating": False,
                       "statements": [b for b in S if all(f"{c}|{b}" in c2_rej for c in sup)]}
        for cond in sup:                                             # C4: P5 대 H37, 두 칸만의 Holm 가족
            c = G4.cell(data, [P], [h37], cond, pooled)
            c4[cond] = dict(c, **{"p_sup": c["p_sup"]})
        c4_rej = _holm_family({k: v["p_sup"] for k, v in c4.items()}, list(sup))
        extra["c4"] = {"cells": c4, "holm_rejected": c4_rej, "gating": False,
                       "reduced_d95": {c: c in c4_rej for c in sup}}
    else:
        # C3 문장 자격: 기준선의 F1 검열이 두 목표 F1 조건 모두에서 정책별로 0.25 이하(판정 칸이 아니다)
        c3 = {}
        for base in S:
            rates = {f"{cond}|{p}": data.censor_rate(base, cond, p) for cond in sup for p in policies}
            c3[base] = {"c_B": rates, "eligible": bool(all(at_most(v, BCENS_LIMIT) for v in rates.values())),
                        "per_policy": {p: bool(all(at_most(rates[f"{cond}|{p}"], BCENS_LIMIT) for cond in sup)) for p in policies}}
        ref = {f"{cond}|{p}": {"P5": data.censor_rate(P, cond, p),
                               "CUR": data.censor_rate(CUR, cond, p) if (CUR, cond, p, data.map_ids[0], data.seeds[0]) in data.rows else None}
               for cond in sup for p in policies}
        extra["c3"] = {"bases": c3, "reference_rates": ref, "gating": False,
                       "descriptive_p5_over_h37": {c: data.ratio([P], [h37], c, pooled)[0] for c in sup}}
        # C3 문장(사전등록 ``g5f.c3_sentence``, ``g5f.statement``): G5F가 PASS일 때만, 기준선의 F1 검열이 두 목표 조건 모두 정책별
        # 0.25 이하일 때만 쓴다. 다른 문장(``statements``)과 따로 낸다. 정책별 목록은 그 정책의 검열만으로 본 자격이다.
        passed = not codes
        extra["c3_statements"] = [b for b in statements if c3[b]["eligible"]] if passed else []
        extra["c3_statements_by_policy"] = {p: ([b for b in statements if c3[b]["per_policy"][p]] if passed else [])
                                            for p in policies}
    return codes, cells, extra


def count_cells(cells: Mapping[str, Mapping[str, Any]], f1: bool = False) -> Dict[str, int]:
    out = {k: len(v) for k, v in cells.items()}
    out["total"] = sum(out.values())
    return out


def first_line(gname: str, state: str, S: Sequence[str], excluded: Sequence[str] = (), codes: Sequence[str] = (),
               reason: str = EXCLUDE_REASON) -> str:
    """첫 줄(사전등록 ``g5.first_line_format``): ``G5: PASS (비교 집합 MB MO KF KT IK, DC SH 제외: 조정 실행 불가) [개발 세트(val_v2)
    새 시드 비교]``. 제외된 팔과 사유는 제외가 있을 때만, 실패 코드는 있을 때만 적는다."""
    inner = "비교 집합 " + " ".join(S)
    if excluded:
        inner += f", {' '.join(excluded)} 제외: {reason}"
    if codes:
        inner += f"; {' '.join(codes)}"
    return f"{gname}: {state} ({inner}) [{LABEL}]"


def _verdict(gname: str, codes: Iterable[str], cells: Mapping[str, Any], S: Sequence[str], excluded: Sequence[str],
             reason: str = EXCLUDE_REASON, **extra: Any) -> Dict[str, Any]:
    present = set(codes)
    ordered = [c for c in FAIL_ORDER if c in present and not (gname == "G5F" and c in NOT_AT_F1)]
    state = "PASS" if not ordered else "FAIL"
    general = (not excluded) and state == "PASS"
    return {"state": state, "codes": ordered, "first_line": first_line(gname, state, S, excluded, ordered, reason),
            "comparison_set": list(S), "excluded": list(excluded), "cells": dict(cells),
            "general_statement_allowed": bool(general), **extra}


def arm_table(data, arms: Sequence[str], conds: Sequence[str], policies: Sequence[str], fields: Sequence[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for arm in arms:
        out[arm] = {}
        for cond in conds:
            out[arm][cond] = {}
            for label, pols in pol_sets(policies):
                row = {f: float(np.mean(data.values(arm, cond, pols, f))) for f in fields}
                n = len(data.map_ids) * len(data.seeds) * len(pols)
                row["censored"] = sum(bool(data.row(arm, cond, p, m, s)["censored"]) for p in pols
                                      for m in data.map_ids for s in data.seeds) / n
                out[arm][cond][label] = row
    return out


# ------------------------------------------------------------------------------------------------ 판정
def decide(table: Sequence[Mapping[str, Any]], maps: Sequence[Tuple[str, str]], prereg: Mapping[str, Any], *,
           S: Optional[Sequence[str]] = None, policies: Sequence[str] = POLICIES, b: int = B_DEFAULT,
           excluded: Optional[Sequence[str]] = None, ik_b: bool = False,
           pre_codes: Optional[Mapping[str, Sequence[str]]] = None, errors: Optional[List[str]] = None,
           present_keys: Iterable[tuple] = (), exclusion_reason: str = EXCLUDE_REASON,
           s4_record: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """판정 행(:func:`table_keys`)의 G5와 G5F. 필수 팔은 P5, H37, CUR와 ``S``다(``ik_b``이면 IK-B를 기술 표에만 더한다).

    비교 집합 ``S``와 제외 팔은 :func:`comparison_set`이 사전등록 ``arms.DC.include``, ``arms.SH.include``에서 만들고 S4 조정 기록
    (``s4_record``, 없으면 파일)과 대조한다. 호출자가 ``S``나 ``excluded``를 주면 그 값이 만든 값과 같아야 하고 다르면 두 관문 모두
    FAIL-FREEZE다(값을 고치지 않고 거부한다). ``policies``는 (R1, R1+AB) 둘 또는 R1+AB 하나뿐이다(자동 축소). 관문마다 입력 완전성
    (FAIL-KEYS, FAIL-DATA)과 F1 일정의 팔 사이 동일성(FAIL-DATA)을 먼저 보고, 그 관문에 코드가 없을 때만 통계를 낸다. 통계를 낼 수
    없는데 코드가 하나도 없는 관문은 FAIL-DATA다(칸 없는 PASS는 없다). ``b``는 시험 전용이다."""
    errors = list(errors or [])
    codes = {g: list((pre_codes or {}).get(g, ())) for g in GATES}

    def freeze_fail(msg: str) -> None:
        errors.append(msg)
        for g in GATES:
            codes[g].append("FAIL-FREEZE")

    for m in spec_problems(prereg):
        freeze_fail(f"prereg spec: {m}")
    cs = comparison_set(prereg, s4_record)
    for m in cs["problems"]:
        freeze_fail(f"comparison set: {m}")
    if S is not None and sorted(S) != sorted(cs["S"]):
        freeze_fail(f"the supplied comparison set {list(S)} differs from the one derived from arms.include and the S4 record "
                    f"{cs['S']}")
    if excluded is not None and sorted(excluded) != sorted(cs["excluded"]):
        freeze_fail(f"the supplied excluded arms {list(excluded)} differ from the derived {cs['excluded']}")
    S, excluded = list(cs["S"]), list(cs["excluded"])
    N = list(S) + [H37]
    pol_bad = policy_problem(policies)
    if pol_bad:
        freeze_fail(pol_bad)
    policies = tuple(policies) if pol_bad else tuple(p for p in POLICIES if p in set(policies))
    st = strata(prereg)
    seeds = [int(s) for s in prereg["evaluation"]["seeds"]]
    maps = sorted((str(m), str(f)) for m, f in maps)
    family = dict(maps)
    required = [PROPOSED, H37, CUR] + list(S)
    allowed = set(required) | ({OPTIONAL_ARM} if ik_b else set())
    stratum_of = {c: g for g in GATES for c in st[g]["conds"]}
    keys_expected = set(table_keys())
    seen: Dict[tuple, Mapping[str, Any]] = {}
    bad_arms: set = set()

    def flag(cond: Optional[str], code: str, msg: str) -> None:
        errors.append(msg)
        for g in ([stratum_of[cond]] if cond in stratum_of else GATES):
            codes[g].append(code)

    for n, r in enumerate(table):
        if not isinstance(r, Mapping) or set(r) != keys_expected:
            flag(None, "FAIL-KEYS", f"table row {n}: keys")
            continue
        arm, cond = r["arm"], r["cond"]
        key = (arm, cond, r["policy"], r["map_id"], int(r["seed"]))
        if (arm not in allowed or cond not in stratum_of or r["policy"] not in policies or key[4] not in seeds
                or r["family"] != family.get(r["map_id"]) or key in seen):
            flag(cond, "FAIL-KEYS", f"table row {n}: key {key} duplicate or outside the plan")
            bad_arms.add(arm)
            continue
        if arm in S and arm in EXCHANGE_ARMS and cond == XCHG_CONDITION and not g2().exchange_ok(r["exchange"]):
            flag(cond, "FAIL-VALUE", f"table row {n}: exchange completion of {arm} at {cond} is not [numerator, denominator]")
            bad_arms.add(arm)
            continue
        seen[key] = r
    schedules: Dict[tuple, set] = {}
    unusable: set = set()                        # F1 필드가 빠진 행: 값을 읽을 수 없어 기술 표에서도 뺀다(키는 결측이 아니라 이 사유로 막힌다)
    for key, r in list(seen.items()):
        if stratum_of[key[1]] == "G5F":
            if r["schedule"] is None or r["kf10"] is None or not isinstance(r["carried"], (bool, np.bool_)):
                flag(key[1], "FAIL-DATA", f"F1 row {key}: schedule, kf10 or carried missing")
                unusable.add(key)
                del seen[key]
                continue
            schedules.setdefault((key[1], key[3], key[4]), set()).add(tuple(r["schedule"]))
            if r["events_ok"] is not True:
                flag(key[1], "FAIL-DATA", f"F1 row {key}: fault_events do not match fault_schedule")
        elif r["schedule"] is not None or r["kf10"] is not None or r["carried"] is not None:
            flag(key[1], "FAIL-VALUE", f"F0 row {key}: carries F1 fields")
    for k, v in sorted(schedules.items()):
        if len(v) > 1:
            flag(k[0], "FAIL-DATA", f"fault schedules differ across arms for (condition, map, seed) {k}")

    def full(arm: str, g: str) -> set:
        return {(arm, c, p, m, s) for c in st[g]["conds"] for p in policies for m, _ in maps for s in seeds}

    for g in GATES:
        expected = set().union(*[full(a, g) for a in required])
        missing = expected - set(seen) - set(present_keys) - unusable
        if missing:
            errors.append(f"{g}: missing {len(missing)} keys, first {sorted(missing)[:3]}")
            codes[g].append("FAIL-DATA")
    idx = g2().bootstrap_indices([f for _m, f in maps], b=b, seed=SEED)
    resample_sha = hashlib.sha256(idx.tobytes()).hexdigest()
    data = g4().Data(seen, maps, seeds, idx, b)
    gates: Dict[str, Any] = {}
    extras: Dict[str, Any] = {}
    for g in GATES:
        cells: Dict[str, Any] = {}
        extra: Dict[str, Any] = {"c3_statements": [], "c3_statements_by_policy": {p: [] for p in policies}} if st[g]["f1"] else {}
        blocked = bool(codes[g]) or not all(full(a, g) <= set(seen) for a in required)
        if not blocked:
            more, cells, extra = gate(data, prereg, g, S, N, policies)
            codes[g] += more
        elif not codes[g]:                           # 막힌 관문은 코드 없이 PASS가 되지 않는다(pre_codes가 빠져도 마찬가지)
            errors.append(f"{g}: required rows are absent from the table and no failure code was passed in")
            codes[g].append("FAIL-DATA")
        gates[g] = _verdict(g, codes[g], cells, S, excluded, reason=exclusion_reason, cell_counts=count_cells(cells), **extra)
        extras[g] = extra
    arms: Dict[str, Any] = {}
    if not any("FAIL-FREEZE" in codes[g] for g in GATES):
        for g in GATES:
            names = [a for a in required + ([OPTIONAL_ARM] if ik_b else []) if a not in bad_arms and full(a, g) <= set(seen)]
            fields = ("d95", "bapp", "bapp25", "k25") + (("kf10", "carried") if st[g]["f1"] else ())
            arms[g] = arm_table(data, names, st[g]["conds"], policies, fields)
        if ik_b and OPTIONAL_ARM not in arms.get("G5", {}):
            errors.append("IK-B omitted from the descriptive table: keys incomplete")
    return {"gates": gates, "arms": arms, "comparison_set": S, "excluded": list(excluded), "policies": list(policies),
            "resample_sha256": resample_sha, "errors": errors, "b": b,
            "statement_scope": LABEL if not excluded else f"{LABEL}; 비교 집합 {' '.join(S)}"}


# ------------------------------------------------------------------------------------------------ 원 행: 동결, 값, 판정 경로
def phase2_problems(prereg: Mapping[str, Any]) -> List[str]:
    """FAIL-FREEZE (1): ``phase``가 2이고 ``phase2_freeze``에 필수 필드(:data:`PHASE2_FIELDS`)가 모두 있으며 그 필드들 안에 null이 없다.
    null 검사는 판정이 읽는 필수 필드에만 건다. 파일럿 보고(``pilot_reports``)와 기록용 칸(``s4_queue_end_time`` 등)은 규칙상 null을
    담을 수 있다(예: 단일 ``s_f``일 때 조건별 표)."""
    out: List[str] = []
    if prereg.get("phase") != 2:
        out.append(f"prereg phase is {prereg.get('phase')!r}, not 2")
    p2 = prereg.get("phase2_freeze")
    if not isinstance(p2, Mapping):
        return out + ["phase2_freeze is missing or not an object"]
    out += [f"phase2_freeze.{k} is missing" for k in PHASE2_FIELDS if k not in p2]
    out += [f"phase2_freeze.{path} is null"
            for path in g3().s3tune().null_paths({k: p2[k] for k in PHASE2_FIELDS if k in p2})]
    return out


def evaluation_plan_hash(frozen: Mapping[str, Any], run: Mapping[str, Any]) -> str:
    """평가 계획 해시를 판정기 안에서 따로 다시 계산한다(대기열 ``eval_plan_hash``와 같은 식이지만 그 코드를 가져오지 않는다): 조각마다
    ``[shard, plan_id, plan_sha256]``(이 목록 순서로 정렬), ``eval_run.fault_s_f``, ``arms``, ``policies``의 정규 JSON(키 정렬, 구분자
    ``,``와 ``:``, ``ensure_ascii`` 거짓)의 SHA-256."""
    shards = sorted([s["shard"], s["plan_id"], s["plan_sha256"]] for s in frozen["shards"])
    payload = {"shards": shards, "fault_s_f": run["fault_s_f"], "arms": list(run["arms"]), "policies": list(run["policies"])}
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def plan_hash_problems(prereg: Mapping[str, Any]) -> List[str]:
    """FAIL-FREEZE (4): ``phase2_freeze.evaluation_plan_sha256``이 ``plans.eval``과 ``eval_run``에서 다시 계산한 값과 같아야 한다
    (사전등록 8.6절: 평가 계획 해시는 동결 불일치 항목이다). ``eval_run``이 없거나 계산에 필요한 칸이 없으면 문제다. ``eval_run``의 다른
    칸(예: null일 수 있는 ``ik_s``)은 보지 않는다."""
    p2 = prereg.get("phase2_freeze")
    if not isinstance(p2, Mapping):
        return []
    frozen, run = (p2.get("plans") or {}).get("eval"), p2.get("eval_run")
    if not isinstance(run, Mapping):
        return ["phase2_freeze.eval_run is missing, so evaluation_plan_sha256 cannot be recomputed"]
    try:
        got = evaluation_plan_hash(frozen, run)
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return [f"evaluation_plan_sha256 cannot be recomputed from plans.eval and eval_run ({type(exc).__name__}: {exc})"]
    want = p2.get("evaluation_plan_sha256")
    if want != got:
        return [f"phase2_freeze.evaluation_plan_sha256 {str(want)[:12]} differs from the value recomputed from plans.eval and "
                f"eval_run ({got[:12]})"]
    return []


TUNE_STOP_FIELDS = ("status", "rules_commit", "selected", "tuning_plan_sha256", "source_hashes")


def stop_codes(prereg: Mapping[str, Any]) -> List[str]:
    """튜닝이나 평가 시작을 막는 기록의 코드를 :data:`FAIL_ORDER` 순서로(사전등록 8.6, 8.7절). ``phase2_freeze.regress.state``가
    FAIL-REGRESS, ``phase2_freeze.selected.status``가 FAIL-INFEAS, FAIL-REGRESS, FAIL-FUTILE 가운데 하나, ``phase2_freeze.futility_status``가
    FAIL-FUTILE 또는 FAIL-DATA(CUR 식별 불일치)이면 그 코드를 낸다. 하나라도 있으면 판정은 행을 읽지 않는다."""
    p2 = prereg.get("phase2_freeze")
    if not isinstance(p2, Mapping):
        return []
    found = set()
    reg = p2.get("regress")
    if isinstance(reg, Mapping) and reg.get("state") == "FAIL-REGRESS":
        found.add("FAIL-REGRESS")
    sel = p2.get("selected")
    if isinstance(sel, Mapping) and sel.get("status") in STOP_STATES:
        found.add(str(sel["status"]))
    if p2.get("futility_status") in FUTILITY_STOPS:
        found.add(str(p2["futility_status"]))
    return [c for c in FAIL_ORDER if c in found]


def stop_problems(prereg: Mapping[str, Any], stops: Sequence[str]) -> List[str]:
    """FAIL-FREEZE (중단 상태): 중단 시점에 있어야 하는 기록만 본다. 평가 동결 때 채우는 칸(``evaluation_plan_sha256``, ``plans.eval``,
    ``expect.eval``, 평가 규칙 칸)은 보지 않는다.

    * FAIL-REGRESS: ``phase2_freeze.regress`` 기록이 있고 null이 없다(위상은 0이어도 된다, 회귀는 조정 동결 앞이다).
    * 그 밖의 중단(FAIL-INFEAS, FAIL-FUTILE, 무익 검사의 FAIL-DATA): 위상 1 또는 2, 그리고 조정 동결이 쓴 필드(:data:`TUNE_STOP_FIELDS`,
      ``plans.tune``, ``expect.tune``)가 있고 null이 아니다. FAIL-FUTILE이면 ``futility_deltas``(그 검사가 같이 쓴 표)도 있어야 한다."""
    p2 = prereg.get("phase2_freeze")
    if not isinstance(p2, Mapping):
        return ["phase2_freeze is missing or not an object"]
    nulls = g3().s3tune().null_paths
    out: List[str] = []
    if "FAIL-REGRESS" in stops:
        reg = p2.get("regress")
        if not isinstance(reg, Mapping) or not reg:
            out.append("phase2_freeze.regress is missing or not a record")
        else:
            out += [f"phase2_freeze.regress.{p} is null" for p in nulls(dict(reg))]
    if any(c != "FAIL-REGRESS" for c in stops):
        if prereg.get("phase") not in (1, 2):
            out.append(f"prereg phase is {prereg.get('phase')!r}, not 1 or 2 (the tuning freeze is not written)")
        out += [f"phase2_freeze.{k} is missing" for k in TUNE_STOP_FIELDS if k not in p2]
        out += [f"phase2_freeze.{k} is missing" for k in ("plans", "expect") if not isinstance(p2.get(k), Mapping)]
        for k in ("plans", "expect"):
            if isinstance(p2.get(k), Mapping) and "tune" not in p2[k]:
                out.append(f"phase2_freeze.{k}.tune is missing")
        have = {k: p2[k] for k in TUNE_STOP_FIELDS if k in p2}
        for k in ("plans", "expect"):
            if isinstance(p2.get(k), Mapping) and "tune" in p2[k]:
                have[k] = {"tune": p2[k]["tune"]}
        out += [f"phase2_freeze.{p} is null" for p in nulls(have)]
        if "FAIL-FUTILE" in stops:
            deltas = p2.get("futility_deltas")
            if not isinstance(deltas, Mapping) or not deltas:
                out.append("phase2_freeze.futility_deltas is not a non-empty table")
            else:
                out += [f"phase2_freeze.futility_deltas.{p} is null" for p in nulls(dict(deltas))]
    return out


def f1_robots(map_id: str, seed: int, n: int) -> List[Tuple[int, str]]:
    """F1 일정의 (로봇, 종류) 열을 사전등록 ``f1.schedule_rule``대로 판정기 안에서 따로 만든다(하네스 코드를 가져오지 않는다).
    ``sha256("s5-f1|v1|{map_id}|{seed}|{N}")`` 앞 8바이트(빅 엔디언) -> ``numpy.random.default_rng`` -> ``choice(N, 3, replace=False)``."""
    digest = hashlib.sha256(f"s5-f1|v1|{map_id}|{int(seed)}|{int(n)}".encode("utf-8")).digest()
    r = np.random.default_rng(int.from_bytes(digest[:8], "big")).choice(int(n), size=3, replace=False)
    return [(int(r[i]), F1_KINDS[i]) for i in range(3)]


def schedule_table_problems(prereg: Mapping[str, Any], map_ids: Sequence[str]) -> List[str]:
    """FAIL-FREEZE: 동결 일정표 ``f1.schedule_table.entries``가 평가 지도 x 평가 시드 전부(150)를 덮고, 각 항목의 (로봇, 종류) 열이
    규칙으로 다시 만든 값과 같아야 한다(사전등록 ``schedule_table.entries``: the test compares generated values with this table).
    단계 열은 단일 ``s_f``이면 그 값, 조건별 표이면 null이다."""
    f1 = prereg.get("f1") or {}
    table = (f1.get("schedule_table") or {}).get("entries")
    if not isinstance(table, Mapping):
        return ["f1.schedule_table.entries is not a frozen table"]
    seeds = [int(s) for s in ((prereg.get("evaluation") or {}).get("seeds") or [])]
    n = (prereg.get("common") or {}).get("n_robots")
    n = int(n) if g3().is_int(n) else TEAM_SIZE
    frozen = f1_frozen(prereg, F1_CONDITIONS[0])
    step = frozen["s_f"] if frozen["scope"] == "single" else None
    want_keys = {f"{m}|{s}" for m in map_ids for s in seeds}
    out: List[str] = []
    if not want_keys:
        out.append("no evaluation maps or seeds to check f1.schedule_table.entries against")
    if set(map(str, table)) != want_keys:
        out.append(f"f1.schedule_table.entries keys differ from the evaluation maps x seeds "
                   f"({len(table)} entries, {len(want_keys)} expected)")
    bad = []
    for key in sorted(want_keys & set(map(str, table))):
        m, _, s = key.rpartition("|")
        got = table[key]
        ok = (isinstance(got, (list, tuple)) and len(got) == 3
              and all(isinstance(e, (list, tuple)) and len(e) == 3 and g3().is_int(e[1]) for e in got)
              and [(int(e[1]), str(e[2])) for e in got] == f1_robots(m, int(s), n)
              and all((e[0] is None and step is None) or (step is not None and g3().is_int(e[0]) and int(e[0]) == step)
                      for e in got))
        if not ok:
            bad.append(key)
    if bad:
        out.append(f"f1.schedule_table.entries differ from the rule for {len(bad)} entries, first {bad[:3]}")
    return out


def source_hash_problems(prereg: Mapping[str, Any], root: Path = ROOT) -> List[str]:
    """지금 코드의 하네스, 소스 묶음, 팔 소스 해시가 ``phase2_freeze.source_hashes``의 동결 값과 같은지(다르면 문제 목록). 구조
    (``harness_sha256``, ``source_sha256``, ``arm_source_sha256``)는 S3와 S4의 ``phase2_freeze`` 필드를 한 객체에 모은 것이라고 가정한다."""
    frozen = (prereg.get("phase2_freeze") or {}).get("source_hashes")
    if not isinstance(frozen, Mapping):
        return ["phase2_freeze.source_hashes is not a recorded hash set"]
    now = g3().s3queue().code_hashes(root)
    return [f"{k} now {now[k][:12]} differs from the frozen {str(frozen.get(k))[:12]} (checkout the freeze commit)"
            for k in SOURCE_HASH_KEYS if frozen.get(k) != now[k]]


def eval_maps(s4_record: Optional[Mapping[str, Any]]) -> Tuple[List[str], Dict[str, str]]:
    """평가 지도 목록과 해시. S5 사전등록 ``evaluation.maps``는 S4의 같은 칸을 가리키므로(``same_as``) S4 JSON에서 읽는다."""
    maps = ((s4_record or {}).get("evaluation") or {}).get("maps") or {}
    return [str(m) for m in maps.get("ids") or []], {str(k): str(v) for k, v in (maps.get("sha256") or {}).items()}


STOP_STATES = ("FAIL-REGRESS", "FAIL-INFEAS", "FAIL-FUTILE")           # phase2_freeze.selected.status가 가질 수 있는 중단 값
FUTILITY_STOPS = ("FAIL-FUTILE", "FAIL-DATA")                           # phase2_freeze.futility_status가 가질 수 있는 중단 값


def default_row_check(row: Mapping[str, Any], unit: Mapping[str, Any], expect: Mapping[str, Any], view: Mapping[str, Any],
                      cname: str, source: Any) -> Optional[str]:
    """행 하나의 동결 대조: 실효 설정(S3 ``settings_problem``)과 팔 식별(``identity_problem``). 문제 사유 또는 None."""
    G3 = g3()
    try:
        return G3.settings_problem(row, unit, expect, view) or G3.identity_problem(row, expect["by_condition"][cname], source)
    except (KeyError, TypeError, AttributeError, ValueError) as exc:        # 동결 기대값이 없거나 모양이 다르면 읽을 수 없는 동결
        return f"no usable frozen expectation ({type(exc).__name__}: {exc})"


def judge_records(records: Sequence[Mapping[str, Any]], prereg: Mapping[str, Any], *, out_root: str = "",
                  source_problems: Sequence[str] = (), load_problems: Sequence[Mapping[str, Any]] = (), b: int = B_DEFAULT,
                  s4_record: Optional[Mapping[str, Any]] = None, freeze_loader=None,
                  row_check=default_row_check) -> Dict[str, Any]:
    """``records``는 ``g3_decide.read_records``의 단위 기록(``shard``, ``unit_id``, ``unit``, ``meta``, ``rows``, ``plan_id``,
    ``plan_ok``). 동결 불일치(``phase2_freeze`` 필드, 규칙 커밋 가린 해시, 소스 해시, 봉인 분할, 비교 집합, 평가 지도, 평가 계획의 팔과
    칸, F1 ``s_f``)는 두 관문 모두 FAIL-FREEZE, 키와 값 문제는 그 행의 관문에만, IK-B(판정하지 않는 절제 팔)의 문제는 그 표만 생략한다.
    F1 칸은 ``rate1e4``, ``loss30``, ``sub_ghz_lowrate``의 ``<조건>+f1``뿐이고 행은 체크포인트 25와 ``s_f + 10``을 가져야 한다
    (:func:`flatten_row`). 튜닝이 중단된 상태(:func:`stop_codes`가 비어 있지 않다: 회귀 기록 FAIL-REGRESS, 선택 기록 FAIL-INFEAS와
    FAIL-FUTILE, 무익 검사 FAIL-FUTILE과 FAIL-DATA)는 행을 읽지 않고 그 코드만 낸다. 이 경우 :func:`stop_problems`가 중단 시점에 있는
    기록만 보고(위상 0은 FAIL-REGRESS만 허용), 비교 집합은 S4 기록의 선택 상태에서 읽는다(``include`` 칸은 채워졌을 때만 대조).
    규칙 커밋 가린 해시 대조는 두 경우 모두 한다. ``row_check``와 ``freeze_loader``(기본은 :func:`git_reference`)는 시험에서 바꾼다."""
    G3 = g3()
    sealed = G3.TEST_PATH
    stops = stop_codes(prereg)
    freeze: List[str] = [] if stops else phase2_problems(prereg) + plan_hash_problems(prereg)
    if s4_record is None:
        try:
            s4_record = load_s4_record()
        except (OSError, ValueError) as exc:
            freeze.append(f"the S4 tuning record cannot be read ({exc})")
            s4_record = {}
    if sealed.search(str(out_root).replace("\\", "/")):
        freeze.append(f"sealed split name in the output path {out_root}")
    freeze += list(source_problems)
    fc = freeze_check(prereg, loader=freeze_loader or git_reference)
    freeze += [f"rules commit: {m}" for m in fc["problems"]]
    st = strata(prereg)
    stratum_of = {c: g for g in GATES for c in st[g]["conds"]}
    p2 = prereg.get("phase2_freeze") or {}
    if stops:
        freeze += stop_problems(prereg, stops)
        cs = comparison_set(prereg, s4_record, stop=True)
        freeze += [f"comparison set: {m}" for m in cs["problems"]]
        S, excluded = cs["S"], cs["excluded"]
        selected = p2.get("selected") or {}
        notes = [f"tuning stop {c}" for c in stops]
        if isinstance(selected, Mapping) and selected.get("reason"):
            notes.append(f"selection reason: {selected['reason']}")
        if p2.get("futility_problems"):
            notes.append("futility problems: " + "; ".join(str(x) for x in list(p2["futility_problems"])[:3]))
        errors = freeze + notes + ["the evaluation is not judged"]
        codes = list(stops) + (["FAIL-FREEZE"] if freeze else [])
        ordered = [c for c in FAIL_ORDER if c in codes]
        gates = {g: _verdict(g, ordered, {}, S, excluded) for g in GATES}
        return {"gates": gates, "arms": {}, "comparison_set": S, "excluded": excluded, "policies": [],
                "resample_sha256": None, "errors": errors, "b": b, "statement_scope": LABEL, "rules_commit_check": fc,
                "stop_codes": list(stops)}
    cs = comparison_set(prereg, s4_record)
    freeze += [f"comparison set: {m}" for m in cs["problems"]]
    S, excluded = cs["S"], cs["excluded"]
    plans = (p2.get("plans") or {}).get("eval") or {}
    expect = (p2.get("expect") or {}).get("eval") or {}
    arm_of = plans.get("condition_arm") or {}
    hashes_frozen = p2.get("source_hashes")
    source = hashes_frozen.get("arm_source_sha256") if isinstance(hashes_frozen, Mapping) else None
    ids, map_hashes = eval_maps(s4_record)
    maps = sorted((plans.get("map_families") or {}).items())
    if [m for m, _ in maps] != sorted(ids):
        freeze.append("frozen evaluation maps differ from the S4 evaluation maps (ids)")
    if isinstance(plans.get("map_sha256"), Mapping) and {k: str(v) for k, v in plans["map_sha256"].items()} != {
            m: map_hashes.get(m) for m in ids}:
        freeze.append("frozen evaluation map hashes differ from the S4 evaluation maps")
    ev = dict(prereg.get("evaluation") or {})
    view = dict(prereg, evaluation=dict(ev, maps=dict(ev.get("maps") or {}, ids=ids, sha256=map_hashes)))
    required = [PROPOSED, H37, CUR] + list(S)
    pairs = {(v[0], v[1]) for v in arm_of.values() if isinstance(v, (list, tuple)) and len(v) == 2}
    plan_arms = {a for a, _c in pairs}
    all_cells = [c for g in GATES for c in st[g]["conds"]]
    if not set(required) <= plan_arms or not plan_arms <= set(required) | {OPTIONAL_ARM}:
        freeze.append(f"frozen evaluation plan arms {sorted(plan_arms)} differ from the required arms {sorted(required)}"
                      f" (plus {OPTIONAL_ARM} optionally)")
    if {c for _a, c in pairs} - set(all_cells):
        freeze.append(f"frozen evaluation plan cells {sorted({c for _a, c in pairs} - set(all_cells))} are not among the 7 F0 and "
                      f"3 F1 cells")
    lacking = sorted((a, c) for a in required for c in all_cells if (a, c) not in pairs)
    if lacking:
        freeze.append(f"frozen evaluation plan lacks {len(lacking)} (arm, cell) pairs of the required arms, first {lacking[:3]}")
    for cond in st["G5F"]["conds"]:
        bad = f1_frozen(prereg, cond[:-len("+f1")])["problem"]
        if bad:
            freeze.append(bad)
    if not any(f1_frozen(prereg, c)["problem"] for c in F1_CONDITIONS):
        freeze += schedule_table_problems(prereg, ids)
    models = {str(u.get("model")) for s in plans.get("shards") or [] if isinstance(s, Mapping)
              for u in (s.get("units") or {}).values() if isinstance(u, Mapping)} or {str(r["unit"]["model"]) for r in records}
    policies = tuple(sorted(models))
    expect_hash = expect.get("harness_sha256")
    pre: Dict[str, List[str]] = {g: [] for g in GATES}
    errors: List[str] = []
    aux_bad: Dict[str, str] = {}
    present: set = set()
    table: List[Dict[str, Any]] = []

    def problem(arm: Optional[str], cell: Optional[str], code: str, msg: str, keys: Iterable[tuple] = ()) -> None:
        if arm == OPTIONAL_ARM and code != "FAIL-FREEZE":
            aux_bad.setdefault(str(arm), msg)
            return
        errors.append(msg)
        present.update(keys)
        for g in ([stratum_of[cell]] if (cell in stratum_of and code != "FAIL-FREEZE") else GATES):
            pre[g].append(code)

    for lp in load_problems:
        if lp.get("code"):
            problem(lp.get("arm"), None, str(lp["code"]), str(lp["msg"]))
        elif lp.get("arm") == OPTIONAL_ARM:
            aux_bad.setdefault(str(lp["arm"]), str(lp["msg"]))
        else:                                                    # 읽을 수 없는 단위: 그 키가 결측이 되어 FAIL-DATA
            errors.append(str(lp["msg"]))

    def row_key(r: Any, arm: str, cell: str, model: str) -> Optional[tuple]:
        return (arm, cell, model, str(r.get("map_id")), r.get("seed")) if isinstance(r, Mapping) else None

    fam = dict(maps)
    for rec in records:
        unit, shard = rec["unit"], rec["shard"]
        cname = unit["condition"]
        pair = arm_of.get(cname)
        arm, cell = pair if isinstance(pair, (list, tuple)) and len(pair) == 2 else (None, None)
        if arm is None:
            problem(None, None, "FAIL-KEYS", f"{shard}/{rec['unit_id']}: condition {cname!r} is not in the frozen plan")
            continue
        all_keys = [k for k in (row_key(r, arm, cell, unit["model"]) for r in rec["rows"]) if k is not None]
        if sealed.search(shard) or not rec.get("plan_ok", True):
            problem(arm, cell, "FAIL-FREEZE", f"{shard}: plan file or shard name differs from the freeze", all_keys)
            continue
        meta = rec.get("meta") or {}
        if (meta.get("plan_id") != rec.get("plan_id") or meta.get("harness_sha256") != expect_hash
                or list(meta.get("maps") or []) != list(plans.get("maps") or [])):
            problem(arm, cell, "FAIL-FREEZE", f"{shard}/{rec['unit_id']}: meta plan id, harness hash or maps differ", all_keys)
            continue
        f1 = str(cell).endswith("+f1")
        for row in rec["rows"]:
            key = row_key(row, arm, cell, unit["model"])
            if key is None:
                problem(arm, cell, "FAIL-VALUE", f"{shard}/{rec['unit_id']}: a row is not a JSON object")
                continue
            where = f"{shard}/{rec['unit_id']} {row.get('map_id')}"
            if any(sealed.search(str(row.get(k, ""))) for k in ("split", "role")):
                freeze.append(f"{where}: sealed split in the row")
                present.add(key)
                continue
            bad = row_check(row, unit, expect, view, cname, source)
            if bad:
                problem(arm, cell, "FAIL-FREEZE", f"{where}: {bad}", [key])
                continue
            flat, bad = flatten_row(row, arm, cell, unit["model"], fam.get(row["map_id"], ""), f1=f1, prereg=prereg)
            if bad:
                problem(arm, cell, "FAIL-DATA" if isinstance(bad, DataProblem) else "FAIL-VALUE", f"{where}: {bad}", [key])
                continue
            table.append(flat)
    if freeze:
        errors = freeze + errors
        for g in GATES:
            pre[g].append("FAIL-FREEZE")
    res = decide(table, maps, prereg, policies=policies, b=b, ik_b=OPTIONAL_ARM in plan_arms and OPTIONAL_ARM not in aux_bad,
                 pre_codes=pre, errors=errors, present_keys=present, s4_record=s4_record)
    if aux_bad:
        res["errors"] = res["errors"] + [f"{a} omitted from the descriptive table: {m}" for a, m in aux_bad.items()]
    res["errors"] = list(dict.fromkeys(res["errors"]))          # decide가 비교 집합 문제를 다시 적으므로 같은 문장은 한 번만
    res["rules_commit_check"] = fc
    return res


def judge(out_root: Path, prereg_path: Optional[Path] = None, b: int = B_DEFAULT, *, s4_path: Optional[Path] = None,
          freeze_loader=None, source_check=source_hash_problems) -> Dict[str, Any]:
    """운영 경로(``g4_decide.judge``와 같은 규칙). 튜닝이 중단된 상태(:func:`stop_codes`가 비어 있지 않다)와 봉인 분할 이름이 든 경로는
    평가 대기열 없이, 행을 읽지 않고 판정한다(중단 코드, FAIL-FREEZE). 그 밖에는 대기열 종료 기록(``queue_state.json``의 ``ended``가
    참) 전에 결과 행을 읽지 않고 ``RuntimeError``로 거부한다. 행은 S3 ``read_records``로 읽고 :func:`judge_records`가 동결 계획과 맞춘
    뒤 :func:`decide`를 부른다."""
    prereg = load_prereg(prereg_path)
    s4 = load_s4_record(s4_path) if s4_path else None
    if stop_codes(prereg) or g3().TEST_PATH.search(str(out_root).replace("\\", "/")):
        return judge_records([], prereg, out_root=str(out_root), b=b, s4_record=s4, freeze_loader=freeze_loader)
    state_path = Path(out_root) / "queue_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    if state.get("ended") is not True:
        raise RuntimeError("the evaluation queue has not ended; G5 is computed only after the queue end record")
    records, problems = g3().read_records(Path(out_root), prereg)
    return judge_records(records, prereg, out_root=str(out_root), source_problems=source_check(prereg),
                         load_problems=problems, b=b, s4_record=s4, freeze_loader=freeze_loader)


# ------------------------------------------------------------------------------------------------ 무익 검사(조정 자료만)
def _d95_of(row: Any) -> Optional[int]:
    return int(row["d95"]) if isinstance(row, Mapping) and g3().is_int(row.get("d95")) else None


def cur_identity(cur_s4: Mapping[Tuple[str, str, int], Mapping[str, Any]],
                 cur_s5: Mapping[Tuple[str, str, int], Mapping[str, Any]], expected: int = TUNING_EPISODES) -> Dict[str, Any]:
    """S4와 S5의 CUR 조정 행 D95를 (조건, 지도, 시드) 키별로 대조한다. 키 집합이 다르거나 84개가 아니거나 한 키라도 D95가 다르거나
    정수 D95가 없는 행이 있으면 FAIL-DATA(``ok`` 거짓)이고 평가를 시작하지 않는다. 읽는 것은 조정 행의 D95뿐이다."""
    problems: List[str] = []
    a, c = set(cur_s4), set(cur_s5)
    if a != c:
        problems.append(f"key sets differ: only S4 {sorted(a - c, key=str)[:3]}, only S5 {sorted(c - a, key=str)[:3]}")
    if len(a) != expected or len(c) != expected:
        problems.append(f"CUR tuning episodes are {len(a)} (S4) and {len(c)} (S5), not {expected}")
    unreadable = sorted((k for src in (cur_s4, cur_s5) for k, e in src.items() if _d95_of(e) is None), key=str)
    if unreadable:
        problems.append(f"{len(unreadable)} CUR rows have no integer d95, first {unreadable[:3]}")
    diff = sorted((k for k in a & c if _d95_of(cur_s4[k]) != _d95_of(cur_s5[k])), key=str)
    if diff:
        problems.append(f"{len(diff)} CUR D95 values differ, first {diff[:3]}")
    return {"ok": not problems, "code": None if not problems else "FAIL-DATA", "n_s4": len(a), "n_s5": len(c),
            "problems": problems}


def _z(episodes, reference):
    """z = min(D95, 1200) / (그 조건의 CUR 조정 에피소드 12개의 min(D95, 1200) 평균). 같은 에피소드의 CUR D95로 나누지 않는다
    (조건 평균 정규화, ``benchmark_s4_tune.z_values``와 ``reference_means``). 지평 1200 상한은 분자와 기준 평균 양쪽에 걸린다."""
    return s4tune().z_values(episodes, reference)


def futility_i(p5, h37, reference, cond: str = FUTILITY_I_CONDITION) -> Dict[str, Any]:
    """(i) B의 전제: ``cond``(sub_ghz_lowrate)의 12 에피소드(지도 6장 x 시드 2, R1)에서 지도별 평균 d_m = 평균(z(P5) - z(H37)), 지도 평균이
    0 이상이면(:data:`TOL` 안에서) FAIL-FUTILE.

    z의 정의(``benchmark_s4_tune.z_values``): z = min(D95, 1200)을 그 조건의 CUR 조정 에피소드 12개(지도 6장 x 시드 2)의
    min(D95, 1200) 평균으로 나눈 값이다. 같은 에피소드의 CUR D95로 나누지 않는다(조건 평균 정규화). 지도마다 CUR D95가 크게 달라도
    기준은 조건당 하나라 z의 차는 ``(D95(P5) - D95(H37)) / 조건 평균``이다."""
    za, zb = _z(p5, reference), _z(h37, reference)
    keys = sorted(k for k in reference if k[0] == cond)
    d = {m: statistics.fmean(za[k] - zb[k] for k in keys if k[1] == m) for m in sorted({k[1] for k in keys})}
    mean = statistics.fmean(d.values())
    return {"condition": cond, "map_diffs": d, "mean": mean, "futile": bool(at_least(mean, 0.0))}


def futility_ii(p5, baselines: Mapping[str, Mapping[Any, Any]], reference_s5, references: Optional[Mapping[str, Any]] = None,
                conds: Sequence[str] = FUTILITY_II_CONDITIONS, limit: float = DELTA_LIMIT) -> Dict[str, Any]:
    """(ii) 기준선 격차: 포함된 기준선 X와 목표 조건 c마다 Delta(X, c) = 지도 6장에 대한, 그 지도 c 에피소드의 평균(z(P5) - z(X))의 평균.
    Delta가 한 칸이라도 +0.05 이상이면(:data:`TOL` 안에서) FAIL-FUTILE. P5, KF, KT, IK는 S5 조정 행과 S5 CUR, MB, MO, DC, SH는 S4 조정
    행과 S4 CUR 기준(``references[X]``)이다. 모든 Delta는 동결 기록(``phase2_freeze.futility_deltas``)에 쓴다.

    z는 규칙 (i)와 같다: min(D95, 1200)을 해당 기준(CUR)의 그 조건 12 에피소드 min(D95, 1200) 평균으로 나눈다(조건 평균 정규화).
    같은 에피소드의 CUR D95가 아니다."""
    za = _z(p5, reference_s5)
    deltas: Dict[str, float] = {}
    for base, eps in baselines.items():
        ref = (references or {}).get(base, reference_s5)
        zx = _z(eps, ref)
        for c in conds:
            keys = sorted(k for k in za if k[0] == c)
            per_map = {m: statistics.fmean(za[k] - zx[k] for k in keys if k[1] == m) for m in sorted({k[1] for k in keys})}
            deltas[f"{base}|{c}"] = statistics.fmean(per_map.values())
    hit = sorted(k for k, v in deltas.items() if at_least(v, limit))
    return {"deltas": deltas, "limit": limit, "futile": bool(hit), "futile_cells": hit}


def _episode_problems(name: str, eps: Any, keys: Optional[set]) -> List[str]:
    """조정 에피소드 사전 하나의 형식: ``(조건, 지도, 시드)`` 키, ``keys``와 같은 키 집합, 정수 ``d95`` >= 1(D95는 min(D95, 1200)로 센다)."""
    if not isinstance(eps, Mapping):
        return [f"{name}: not a mapping of (condition, map, seed) -> episode"]
    if any(not (isinstance(k, tuple) and len(k) == 3) for k in eps):
        return [f"{name}: a key is not (condition, map, seed)"]
    out: List[str] = []
    if keys is not None and set(eps) != keys:
        gap = sorted(set(eps) ^ keys, key=str)
        out.append(f"{name}: {len(eps)} episodes whose keys differ from the {len(keys)} CUR tuning keys in {len(gap)} places, "
                   f"first {gap[:3]}")
    bad = sorted((k for k, e in eps.items() if _d95_of(e) is None or _d95_of(e) < 1), key=str)
    if bad:
        out.append(f"{name}: {len(bad)} episodes have no integer d95 >= 1, first {bad[:3]}")
    return out


def futility_problems(episodes: Mapping[str, Mapping[Any, Any]], cur_s5, cur_s4, included: Sequence[str],
                      references: Optional[Mapping[str, Any]] = None, expected_included: Optional[Sequence[str]] = None
                      ) -> List[str]:
    """무익 검사 입력의 완전성(FAIL-DATA 사유 목록): CUR 두 쪽과 P5, H37, 포함된 모든 기준선이 같은 84개 (조건, 지도, 시드) 키를 갖고
    조건 일곱 곳에 12개씩이며(목표 조건 포함) 정수 D95를 가진다. 포함된 기준선은 비교 집합의 서로 다른 팔이어야 하고 에피소드가
    있어야 한다. ``expected_included``(:func:`comparison_set`의 S)를 주면 ``included``가 그와 같아야 한다(포함된 팔의 빠뜨림 방지)."""
    out: List[str] = []
    if not isinstance(episodes, Mapping):
        return ["episodes is not a mapping of arm -> tuning episodes"]
    inc = list(included)
    if len(set(inc)) != len(inc) or any(a not in S_ORDER for a in inc):
        out.append(f"included baselines {inc} are not distinct arms of the comparison set {list(S_ORDER)}")
    if expected_included is not None and sorted(inc) != sorted(expected_included):
        out.append(f"included baselines {inc} differ from the comparison set {list(expected_included)}")
    for name, cur in (("CUR (S5)", cur_s5), ("CUR (S4)", cur_s4)):
        out += _episode_problems(name, cur, None)
    if out:
        return out
    keys = set(cur_s5)
    conds = sorted({k[0] for k in keys})
    if len(keys) != TUNING_EPISODES or any(sum(1 for k in keys if k[0] == c) != TUNING_PER_CONDITION for c in conds):
        out.append(f"CUR (S5) holds {len(keys)} episodes over {len(conds)} conditions, not {TUNING_EPISODES} with "
                   f"{TUNING_PER_CONDITION} per condition")
    missing_cond = [c for c in (FUTILITY_I_CONDITION,) + tuple(FUTILITY_II_CONDITIONS) if c not in conds]
    if missing_cond:
        out.append(f"CUR (S5) has no episodes for the target conditions {sorted(set(missing_cond))}")
    for arm in [PROPOSED, H37] + inc:
        if arm not in episodes:
            out.append(f"episodes of {arm} are missing")
        else:
            out += _episode_problems(arm, episodes[arm], keys)
    for arm, ref in (references or {}).items():
        out += _episode_problems(f"references[{arm}]", ref, keys)
    return out


def futility_check(episodes: Mapping[str, Mapping[Any, Any]], cur_s5, cur_s4, included: Sequence[str], *,
                   references: Optional[Mapping[str, Any]] = None, expected_included: Optional[Sequence[str]] = None
                   ) -> Dict[str, Any]:
    """무익 검사 전체: 입력 완전성과 CUR 동일성(FAIL-DATA) -> (i) -> (ii). ``episodes[팔] = {(조건, 지도, 시드): {"d95": ...}}``(P5, H37,
    포함된 기준선). 기준선 기준은 ``references``에 없으면 MB, MO, DC, SH는 S4 CUR, 나머지는 S5 CUR을 쓴다. 팔이나 키가 빠졌거나 84개가
    아니면 예외 없이 ``status`` FAIL-DATA와 ``problems``를 돌려준다(규칙은 계산하지 않는다). ``expected_included``는
    :func:`futility_problems`를 본다."""
    ident = cur_identity(cur_s4, cur_s5)
    problems = ident["problems"] + futility_problems(episodes, cur_s5, cur_s4, included, references, expected_included)
    if problems:
        return {"status": "FAIL-DATA", "identity": ident, "problems": problems, "rule_i": None, "rule_ii": None,
                "futility_deltas": None}
    refs = {a: (cur_s4 if a in EXCHANGE_ARMS else cur_s5) for a in included}
    refs.update(references or {})
    r1 = futility_i(episodes[PROPOSED], episodes[H37], cur_s5)
    r2 = futility_ii(episodes[PROPOSED], {a: episodes[a] for a in included}, cur_s5, refs)
    status = "FAIL-FUTILE" if (r1["futile"] or r2["futile"]) else "PASS"
    return {"status": status, "identity": ident, "problems": [], "rule_i": r1, "rule_ii": r2, "futility_deltas": r2["deltas"]}


# ------------------------------------------------------------------------------------------------ 규칙 커밋 가린 해시(freeze_mask)
def _tokens(path: str) -> List[str]:
    return re.findall(r"\[[^\]]*\]|[^.\[\]]+", path)


def _set_null(node: Any, tokens: Sequence[str]) -> bool:
    """``tokens``가 가리키는 칸을 null로 만든다. 마지막 키는 부모가 있으면 없어도 만든다(양쪽에 같은 모양을 남긴다). 부모가 없으면 건너뛴다."""
    head, rest = tokens[0], tokens[1:]
    if head.startswith("["):                                            # [item=<이름>]: 목록 안에서 그 필드가 같은 항목
        field, _, value = head[1:-1].partition("=")
        if not isinstance(node, list):
            return False
        hit = [e for e in node if isinstance(e, dict) and e.get(field) == value]
        if not hit:
            return False
        if not rest:                                                    # 항목 자체를 가린다
            for e in hit:
                node[node.index(e)] = None
            return True
        return any([_set_null(e, rest) for e in hit])
    if not isinstance(node, dict):
        return False
    if not rest:
        node[head] = None
        return True
    return _set_null(node[head], rest) if head in node else False


def mask_paths(obj: Mapping[str, Any], paths: Sequence[str]) -> Tuple[Dict[str, Any], List[str]]:
    """``paths``의 칸을 null로 가린 사본과 해석하지 못한 경로 목록. 경로 문법: 점으로 이은 키, ``[item=<이름>]``은 목록에서 ``item`` 필드가 같은 항목."""
    out = copy.deepcopy(dict(obj))
    unresolved = [p for p in paths if not _set_null(out, _tokens(p))]
    return out, unresolved


def masked_hash(obj: Mapping[str, Any], paths: Sequence[str]) -> Tuple[str, List[str]]:
    """가린 사양의 정규 직렬화(키 정렬, 구분자 ``,``와 ``:``, ``ensure_ascii`` 거짓, UTF-8)의 SHA-256."""
    masked, unresolved = mask_paths(obj, paths)
    text = json.dumps(masked, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest(), unresolved


def git_reference(commit: str, relpath: str = PREREG_RELPATH) -> Dict[str, Any]:
    """규칙 커밋에 저장된 사양 JSON(``git show <commit>:<경로>``, 읽기만 한다)."""
    res = subprocess.run(["git", "show", f"{commit}:{relpath}"], cwd=str(ROOT), capture_output=True, check=True)
    return json.loads(res.stdout.decode("utf-8"))


def freeze_check(prereg: Mapping[str, Any], reference: Optional[Mapping[str, Any]] = None, loader=git_reference, *,
                 allow_injected: bool = False) -> Dict[str, Any]:
    """평가 동결 때 사양 JSON의 가린 해시를 규칙 커밋 :data:`RULES_COMMIT`의 같은 JSON의 해시와 대조한다(FAIL-FREEZE). 가릴 칸
    목록은 **규칙 커밋의** ``freeze_mask.masked_paths``를 두 쪽에 모두 쓴다. ``freeze_mask`` 자체는 가리지 않으므로 목록을 바꾸면 해시가
    달라진다.

    기준 사양은 항상 ``loader(RULES_COMMIT)``(기본은 ``git show``, 읽기만 한다)다. ``phase2_freeze.rules_commit.commit``은 가려진
    칸이라 기준이 되지 못하고, 그 값이 상수와 다르거나 없으면 FAIL-FREEZE다. ``reference``(이미 읽은 사양)는 시험용 주입이라
    ``allow_injected=True``일 때만 받고, 아니면 거부한다. 판정 경로와 CLI는 주입하지 않는다. 결과의 ``reference_source``는 ``git``
    또는 ``injected``다."""
    problems: List[str] = []
    commit = ((prereg.get("phase2_freeze") or {}).get("rules_commit") or {}).get("commit")
    if commit != RULES_COMMIT:
        problems.append(f"phase2_freeze.rules_commit.commit {commit!r} differs from the rules commit {RULES_COMMIT}")
    source = "injected" if (reference is not None and allow_injected) else "git"
    if source == "git":
        if reference is not None:
            problems.append("an injected reference JSON is not accepted; the reference is the JSON at the rules commit")
        try:
            reference = loader(RULES_COMMIT)
        except (subprocess.CalledProcessError, OSError, ValueError) as exc:
            reference = None
            problems.append(f"the JSON at the rules commit {RULES_COMMIT[:12]} cannot be read ({exc})")
    if reference is None:
        return {"ok": False, "code": "FAIL-FREEZE", "problems": problems, "hash": None, "reference_hash": None,
                "commit": commit, "rules_commit": RULES_COMMIT, "reference_source": source, "unresolved": []}
    paths = list((reference.get("freeze_mask") or {}).get("masked_paths") or [])
    if not paths:
        problems.append("the rules-commit JSON has no freeze_mask.masked_paths")
    h, bad_now = masked_hash(prereg, paths)
    r, bad_ref = masked_hash(reference, paths)
    if h != r:
        problems.append("masked hash of this JSON differs from the rules commit (a rule field changed after the rules commit)")
    return {"ok": not problems, "code": None if not problems else "FAIL-FREEZE", "problems": problems, "hash": h,
            "reference_hash": r, "commit": commit, "rules_commit": RULES_COMMIT, "reference_source": source,
            "unresolved": sorted(set(bad_now) | set(bad_ref))}


# ------------------------------------------------------------------------------------------------ CLI
def cmd_freeze_check(a) -> int:
    prereg = load_prereg(a.prereg)
    res = freeze_check(prereg)
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res["ok"] else 2


def cmd_judge(a) -> int:
    out_root = Path(a.out_root or os.environ.get("MA_SLAM_GEN3_OUT", "")).expanduser()
    if not str(a.out_root or os.environ.get("MA_SLAM_GEN3_OUT", "")) and not stop_codes(load_prereg(a.prereg)):
        print("refused: give --out-root or MA_SLAM_GEN3_OUT", file=sys.stderr)       # 튜닝 중단 판정은 평가 출력이 없어도 된다
        return 3
    try:
        res = judge(out_root, a.prereg, s4_path=a.s4_prereg)
    except RuntimeError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3
    text = json.dumps(res, ensure_ascii=False, indent=1, default=str)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
    for g in GATES:
        print(res["gates"][g]["first_line"])
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S5 judge (G5, G5F) and freeze tools")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("freeze-check", help="compare the masked hash of the prereg JSON with the rules commit")
    p.add_argument("--prereg", default=None)
    p = sub.add_parser("judge", help="judge the evaluation output after the queue end record")
    p.add_argument("--out-root", default=None, help="evaluation queue output (default MA_SLAM_GEN3_OUT)")
    p.add_argument("--prereg", default=None)
    p.add_argument("--s4-prereg", default=None, help="S4 prereg JSON with the tuning record (default: the S4 file in docs/)")
    p.add_argument("--out", default=None, help="report JSON (default: not written)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    return {"freeze-check": cmd_freeze_check, "judge": cmd_judge}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
