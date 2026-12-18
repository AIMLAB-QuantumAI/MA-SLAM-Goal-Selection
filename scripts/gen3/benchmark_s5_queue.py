"""S5 평가 대기열 도구(`docs/research/proposal/20261215_s5_baseline_fidelity_spec.md` 6.4절, 사전등록 `20261215_s5_prereg.json`
`evaluation`, `scale`, `downscale`). 시뮬레이터와 정책을 바꾸지 않고 결과 행을 열지 않는다.

하는 일
* 봉인 분할 거부: 평가와 조정 분할, 지도 목록, 조각 이름에 ``test_id``, ``test_family``, ``test_external``, ``test_arena``가 있으면
  거부한다(FAIL-FREEZE).
* 사용한 시드 거부: 평가 시드 10~14의 (분할, 시드)가 ``outputs/gen3``와 ``MA_SLAM_SEED_ROOTS``의 출력 루트에 이미 있으면 거부한다. 구현은
  S4 실행기의 ``used_pairs``, ``check_seeds``, ``seed_roots``를 그대로 쓴다(별도 모듈 인스턴스로 읽는다). 행에서는 (분할, 시드) 키만
  쓰고 다른 필드는 읽지 않는다.
* 추정 병렬 시간 ``T = max(P / 10, H)``와 자동 축소(6.4절). P는 모든 에피소드의 직렬 시간 합, H는 DC가 들어올 때만
  DC rate1e4 에피소드 수 x 233 s / ``max_heavy``다. 계산은 분수로 하고 시간 표기는 소수 첫째 자리 반올림(.5는 올림)이다.
* 평가 조각 배치(건조 실행): 팔 x 10칸(F0 7칸, F1 3칸) x 시드의 조각 수와 에피소드 수.

실행 계층(구현 감사 m5, S4 실행기와 같은 구조): 단계 ``pilot_a``~``pilot_d``(동결 전 파일럿 5.5절), ``tune_a``, ``tune_b``, ``tune_c``
(조정 63 실행), ``eval``(평가). S3 실행기(``benchmark_s3_queue.py``)의 계획 생성, 실효 설정 기대값, 해시, 대기열 루프를 별도 모듈
인스턴스로 읽어 그대로 쓰고, 자식 프로세스 명령만 ``child``(이 파일)로 바꿔 끼운다: F1 계획의 ``--faults f1 --fault-s-f`` 전달과
파일럿 (b)의 IK 풀이 시간 측정이 거기서 일어난다. 결과 행과 폴더 배치는 S3 ``read_records``와 ``read_stage_rows``가 읽는 모양 그대로다.

    python scripts/gen3/benchmark_s5_queue.py plan [--include DC,SH] [--ik-s 128] [--check-seeds] [--seed-root DIR] [--json]
    python scripts/gen3/benchmark_s5_queue.py plan --stage pilot_a|pilot_b|pilot_c|pilot_d|tune_a|tune_b|tune_c|eval [--dry-run]
    python scripts/gen3/benchmark_s5_queue.py run --stage ... --max-procs 10 --min-avail-gb 2.5 [--max-heavy 4]
    python scripts/gen3/benchmark_s5_queue.py status --stage ...
    python scripts/gen3/benchmark_s5_queue.py report --pilot a|b|c|d [--write]
    python scripts/gen3/benchmark_s5_queue.py import-cur --from <pilot_c 출력>
    python scripts/gen3/benchmark_s5_queue.py freeze-values --stage tune|eval [--out F.json] [--write]
    python scripts/gen3/benchmark_s5_queue.py select --tune-a A --tune-b B [--tune-c C] [--write]
    python scripts/gen3/benchmark_s5_queue.py futility --s4-tune-b DIR [--s4-tune-a DIR] [--write]
    python scripts/gen3/benchmark_s5_queue.py regress --write <regress_gen39.py --compare 요약 JSON>

동결 쓰기(``freeze-values --write``)는 ``phase``와 ``phase2_freeze`` 말고 사전등록 ``freeze_mask.masked_paths``의 11칸(``FREEZE_PATHS``)만
바꾸고 그 밖의 차이는 거부한다. 조정 동결(위상 0 -> 1)은 ``f1.s_f_rule.s_f``, ``s_f_per_condition``, ``f1.schedule_table.numpy_version``,
``entries``(S4 평가 지도 x 평가 시드 150개)를, 평가 동결(위상 1 -> 2)은 F1 값을 다시 만들어 대조한 뒤(다르면 FAIL-FREEZE)
``arms.<MB|MO|DC|SH>.setting``, ``arms.<DC|SH>.include``, ``downscale.result``를 쓴다. 두 동결 모두 규칙 커밋 가린 해시를 대조하고
(``check_rules_commit``) ``phase2_freeze.status``를 적으며, 평가 동결은 쓰기 전에 판정기(``g5_decide``)가 그 JSON을 받아들이는지 확인한다.

동결 앞 조건(재감사 R-M1, R-m1, R-m2, N5): ``regress --write``가 위상 0에서 ``phase2_freeze.regress``를 한 번 쓰고(회귀 요약은
``regress_gen39.py --compare``), 조정 동결은 그 기록이 PASS(``shadow_base`` 참, 300 + 300 에피소드, 기준 커밋 ``9367e9dd...``)일 때만
쓰며 ``pilot_reports_sha256``을 적는다. ``report --write``는 위상 0에서만 쓴다. 평가 동결은 파일럿 보고 해시와 S4 기록 칸(``s4_queue_end_time``,
``s4_results_first_opened``, ``sealed_decision_recorded``)을 확인하고 시드 검사 결과를 ``phase2_freeze.seed_check``에 적는다. ``select
--write``의 FAIL-INFEAS와 ``futility --write``의 FAIL-FUTILE, FAIL-DATA, ``regress --write``의 FAIL-REGRESS는 판정기가 중단 상태로 읽는다.

출력 위치는 환경변수 ``MA_SLAM_GEN3_OUT``이고 단계마다 다른 폴더를 쓴다. 이 도구는 시험에서 실제 조정, 파일럿, 평가를 돌리지 않는다.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import math
import os
import shutil
import statistics
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261215_s5_prereg.json"

SEALED = ("test_id", "test_family", "test_external", "test_arena")
EVAL_SEEDS = (10, 11, 12, 13, 14)
#: 평가 팔 순서. 필수 여부는 사전등록 JSON의 ``arms.<팔>.required``에서 읽는다.
ARM_ORDER = ("P5", "H37", "CUR", "MB", "MO", "DC", "SH", "KF", "KT", "IK", "IK-B")
OPTIONAL_LITERATURE = ("DC", "SH")
IK_B = "IK-B"
FULL_POLICIES = ("R1", "R1+AB")
REDUCED_POLICIES = ("R1+AB",)
#: 사전등록 ``scale``의 값(읽지 못하면 이 값을 쓴다). 에피소드 직렬 시간(초), DC rate1e4(초), 병렬 계수, 무거운 조각 한도, 상한(시간).
DEFAULT_TIMES = {"default_s": 64, "dc_rate1e4_s": 233, "parallel_factor": 10, "max_heavy": 4, "limit_h": 60}
HEAVY_ARM, HEAVY_CONDITION = "DC", "rate1e4"
PILOT_STAGES = ("pilot_a", "pilot_b", "pilot_c", "pilot_d")
TUNE_STAGES = ("tune_a", "tune_b", "tune_c")
#: 동결 계획(``phase2_freeze.plans``)에서 읽는 단계. 나머지(파일럿, tune_c)는 코드와 단계 기록에서 다시 만든다.
FROZEN_STAGES = ("tune_a", "tune_b", "eval")
STAGES = PILOT_STAGES + TUNE_STAGES + ("eval",)
TARGETS = ("rate1e4", "sub_ghz_lowrate", "loss30")
#: 동결 쓰기가 ``phase2_freeze``와 ``phase`` 밖에서 바꿀 수 있는 칸. 사전등록 ``freeze_mask.masked_paths``의 부분 집합이어야 하고(쓸 때
#: 그 파일의 목록과 대조한다), 이 목록에 없는 칸을 바꾸는 쓰기는 규칙 변경이라 거부한다.
F1_PATHS = ("f1.s_f_rule.s_f", "f1.s_f_rule.s_f_per_condition", "f1.schedule_table.numpy_version", "f1.schedule_table.entries")
ARM_PATHS = ("arms.MB.setting", "arms.MO.setting", "arms.DC.include", "arms.DC.setting", "arms.SH.include", "arms.SH.setting")
DOWNSCALE_PATH = "downscale.result"
FREEZE_PATHS = F1_PATHS + ARM_PATHS + (DOWNSCALE_PATH,)
#: 전송 선택이 없는 설정(CUR, H37, P5)의 조각 ``transport`` 값. 동결 계획(``phase2_freeze.plans``)은 null을 담지 못하므로 null 대신 쓴다.
#: 이 값은 조각 계획(``Q3.shard_spec``)과 해시에 들어가지 않고, 전송 일치 검사(``tune_b``)는 이 설정들을 읽지 않는다.
NO_TRANSPORT = "none"
#: 동결 때 ``phase2_freeze.status``에 적는 값(판정기의 필수 필드이므로 null이 아니어야 한다).
FREEZE_STATUS = {"tune": "tuning frozen", "eval": "frozen"}
#: 조정 동결이 요구하는 회귀 기록(사전등록 8.6절 FAIL-REGRESS: 회귀가 통과하기 전에는 조정과 평가를 시작하지 않는다). 기준 커밋은 S4 평가
#: 동결 커밋(전체 40자), 표본은 ``--shadow-base``의 600 에피소드(기준 300 + 새 코드 300)다.
REGRESS_REF_COMMIT = "9367e9dd6b4f4837cde2b293ead8f086d6ae0a30"
REGRESS_EPISODES = {"base": 300, "new": 300}
#: 평가 동결이 비어 있지 않아야 하는 기록 칸(사전등록 12절: S4 결과를 처음 연 시각, 봉인 결정 기록, S4 대기열 종료 시각).
EVAL_RECORD_FIELDS = ("s4_queue_end_time", "s4_results_first_opened", "sealed_decision_recorded")

_MODS: Dict[str, Any] = {}


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"s5q_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def _s4q():
    return _module("s4_queue", "scripts/gen3/benchmark_s4_queue.py")


def tune_mod():
    return _module("s5_tune", "scripts/gen3/benchmark_s5_tune.py")


def g5_mod():
    return _module("g5_decide", "scripts/gen3/analysis/g5_decide.py")


#: S3 실행기의 별도 인스턴스(S4 실행기와 같은 방식). 아래에서 S5용 함수로 바꿔 끼우므로 다른 곳이 읽은 S3 모듈에는 영향이 없다.
Q3 = _module("s3_queue", "scripts/gen3/benchmark_s3_queue.py")
QueueError = Q3.QueueError
_T3 = Q3.s3tune()


def load_prereg(path: Optional[Any] = None) -> Dict[str, Any]:
    return json.loads(Path(path or PREREG_PATH).read_text(encoding="utf-8"))


Q3.s3tune = lambda: SimpleNamespace(                  # S5에도 S4처럼 우선순위 3 마감이 없다
    load_prereg=lambda p: dict(load_prereg(p), optional_deadline_h=1e9),
    expected_arm_id=_T3.expected_arm_id, null_paths=_T3.null_paths)

#: 자식 명령에 덧붙일 인자(파일럿 (b)의 측정 폴더). ``cmd_run``이 정하고 끝나면 비운다.
CHILD: Dict[str, List[str]] = {"extra": []}


class _SubprocessProxy:
    """S3 대기열 루프가 부르는 ``subprocess``의 대역. ``run_benchmark.py --plan P``를 이 파일의 ``child --plan P``로 바꿔
    실제 ``subprocess.Popen``에 넘긴다(호출 때 전역 ``subprocess.Popen``을 찾으므로 시험이 가짜로 바꿀 수 있다)."""
    DEVNULL = subprocess.DEVNULL

    def __getattr__(self, name: str):
        return getattr(subprocess, name)

    @staticmethod
    def Popen(cmd, *args, **kw):                                   # noqa: N802
        cmd = list(cmd)
        if len(cmd) >= 4 and Path(str(cmd[1])).name == "run_benchmark.py" and cmd[2] == "--plan":
            cmd = [cmd[0], str(Path(__file__).resolve()), "child", "--plan", str(cmd[3])] + list(CHILD["extra"])
        return subprocess.Popen(cmd, *args, **kw)


Q3.subprocess = _SubprocessProxy()


# ------------------------------------------------------------------------------------------------ 봉인 분할과 시드
def refuse_sealed(*values: Any) -> None:
    """봉인 분할 이름이 경로, 사양, 지도, 조각에 나타나면 거부한다(FAIL-FREEZE). 판정은 S4 실행기의 함수다."""
    s4 = _s4q()
    try:
        s4.refuse_sealed(*values)
    except s4.QueueError as exc:
        raise QueueError(str(exc)) from exc


def seed_roots(extra: Optional[Sequence[str]] = None) -> List[Path]:
    """``outputs/gen3``, ``extra``, 환경변수 ``MA_SLAM_SEED_ROOTS``(WSL 출력 루트). 경로만 돌려주고 읽지 않는다."""
    return _s4q().seed_roots(extra)


def check_seeds(prereg: Mapping[str, Any], roots: Optional[Sequence[Path]] = None,
                exclude: Sequence[Path] = ()) -> Dict[str, Any]:
    """평가 시드의 (분할, 시드)가 ``roots``의 계획과 결과 행에 있으면 거부한다. 행에서는 두 키만 쓴다."""
    s4 = _s4q()
    try:
        return s4.check_seeds(prereg, list(roots) if roots is not None else seed_roots(), exclude)
    except s4.QueueError as exc:
        raise QueueError(str(exc)) from exc


def check_prereg(prereg: Mapping[str, Any]) -> None:
    """평가 분할과 지도에 봉인 분할이 없고 평가 시드가 10~14다."""
    ev = prereg["evaluation"]
    refuse_sealed(ev["split"], (prereg.get("tuning") or {}).get("split", ""),
                  *(ev.get("maps", {}).get("ids") or []), *(ev.get("conditions") or []))
    if tuple(ev["seeds"]) != EVAL_SEEDS:
        raise QueueError(f"FAIL-FREEZE: evaluation seeds {list(ev['seeds'])} differ from the frozen {list(EVAL_SEEDS)}")


# ------------------------------------------------------------------------------------------------ 시간 추정
def times_from(prereg: Mapping[str, Any]) -> Dict[str, Fraction]:
    """사전등록 ``scale``에서 읽은 시간 값. 읽지 못한 칸은 ``DEFAULT_TIMES``."""
    scale = prereg.get("scale") or {}
    et = scale.get("episode_times") or {}
    raw = {"default_s": et.get("default_s", scale.get("per_episode_serial_s")),
           "dc_rate1e4_s": et.get("DC_rate1e4_s"),
           "parallel_factor": scale.get("parallel_factor"),
           "max_heavy": (scale.get("estimate") or {}).get("max_heavy"),
           "limit_h": 60}
    return {k: Fraction(DEFAULT_TIMES[k] if raw[k] is None else raw[k]) for k in DEFAULT_TIMES}


def half_up(x: Fraction, digits: int = 1) -> float:
    """소수 ``digits``자리로 반올림하되 .5는 올린다(56.15는 56.2, 72.15는 72.2)."""
    scale = 10 ** digits
    return int((Fraction(x) * scale + Fraction(1, 2)) // 1) / scale


def cells_of(prereg: Mapping[str, Any]) -> List[Dict[str, str]]:
    """평가 칸: F0 일곱 칸(라벨 = 조건 이름)과 F1 세 칸(라벨 = ``<조건>+f1``)."""
    ev = prereg["evaluation"]
    out = [{"label": c, "cond": c, "fault": "F0"} for c in ev["conditions"]]
    out += [{"label": f"{c}+f1", "cond": c, "fault": "F1"} for c in ev["faults"]["F1"]]
    return out


def arm_seconds(arm: str, cond: str, times: Mapping[str, Fraction], ik_s: Optional[Any] = None) -> Fraction:
    """에피소드 하나의 직렬 시간(초): DC rate1e4는 233, IK와 IK-B는 파일럿 (b) 측정값(없으면 기본값), 그 밖에는 64."""
    if arm == HEAVY_ARM and cond == HEAVY_CONDITION:
        return Fraction(times["dc_rate1e4_s"])
    if arm in ("IK", IK_B) and ik_s is not None:
        return Fraction(ik_s)
    return Fraction(times["default_s"])


def _episodes_per_arm_cell(prereg: Mapping[str, Any], policies: Sequence[str]) -> int:
    ev = prereg["evaluation"]
    return int(ev["maps"]["count"]) * len(ev["seeds"]) * len(policies)


def _estimate(prereg: Mapping[str, Any], arms: Sequence[str], policies: Sequence[str],
              times: Mapping[str, Fraction], ik_s: Optional[Any]) -> Dict[str, Any]:
    per_cell = _episodes_per_arm_cell(prereg, policies)
    cells = cells_of(prereg)
    serial = Fraction(0)
    heavy_episodes = 0
    for arm in arms:
        for cell in cells:
            serial += per_cell * arm_seconds(arm, cell["cond"], times, ik_s)
            if arm == HEAVY_ARM and cell["cond"] == HEAVY_CONDITION:
                heavy_episodes += per_cell
    parallel = serial / times["parallel_factor"]
    heavy = Fraction(heavy_episodes) * times["dc_rate1e4_s"] / times["max_heavy"] if HEAVY_ARM in arms else Fraction(0)
    return {"serial_s": serial, "parallel_s": parallel, "heavy_s": heavy, "T_s": max(parallel, heavy),
            "episodes": per_cell * len(cells) * len(arms), "heavy_episodes": heavy_episodes}


def estimate(prereg: Mapping[str, Any], arms: Sequence[str], policies: Sequence[str] = FULL_POLICIES,
             times: Optional[Mapping[str, Any]] = None, ik_s: Optional[Any] = None) -> Dict[str, Any]:
    """추정 병렬 시간 ``T = max(P / parallel_factor, H)``(시간 단위 float과 소수 첫째 자리 반올림 값)."""
    t = dict(times_from(prereg), **{k: Fraction(v) for k, v in (times or {}).items()})
    e = _estimate(prereg, arms, policies, t, ik_s)
    h = lambda s: float(s / 3600)
    return {"arms": list(arms), "policies": list(policies), "cells": len(cells_of(prereg)), "episodes": e["episodes"],
            "serial_h": h(e["serial_s"]), "parallel_h": h(e["parallel_s"]), "heavy_h": h(e["heavy_s"]),
            "heavy_episodes": e["heavy_episodes"], "T_h": h(e["T_s"]), "T_h_rounded": half_up(e["T_s"] / 3600),
            "bound": "heavy" if e["heavy_s"] > e["parallel_s"] else "parallel"}


def required_arms(prereg: Mapping[str, Any]) -> List[str]:
    return [a for a in ARM_ORDER if (prereg["arms"].get(a) or {}).get("required")]


def downscale(prereg: Mapping[str, Any], include: Iterable[str] = (), times: Optional[Mapping[str, Any]] = None,
              ik_s: Optional[Any] = None) -> Dict[str, Any]:
    """6.4절 자동 축소. ``include``는 S4 조정에서 선택된 DC와 SH.

    (1) IK-B를 뺀 구성(필수 팔 + 들어온 DC, SH)의 T가 상한(60시간)을 넘으면 DC와 SH의 조합과 관계없이 정책을 R1+AB 하나로 줄인다.
    (2) IK-B는 (1)을 적용한 뒤 IK-B를 더한 구성의 T가 상한 이하일 때만 넣는다. IK-B는 정책 축소를 일으키지 않는다.
    (3) 그 밖의 축소, 보고 분기, 재량은 없다. 줄인 뒤에도 상한을 넘으면 그대로 평가하고 T를 기록한다.
    """
    check_prereg(prereg)
    chosen = [a for a in OPTIONAL_LITERATURE if a in set(include)]
    unknown = sorted(set(include) - set(OPTIONAL_LITERATURE))
    if unknown:
        raise QueueError(f"only {list(OPTIONAL_LITERATURE)} are optional literature arms, got {unknown}")
    t = dict(times_from(prereg), **{k: Fraction(v) for k, v in (times or {}).items()})
    limit = t["limit_h"] * 3600
    arms = [a for a in ARM_ORDER if a in required_arms(prereg) or a in chosen]
    arms = [a for a in arms if a != IK_B]
    before = _estimate(prereg, arms, FULL_POLICIES, t, ik_s)
    reduced = before["T_s"] > limit
    policies = REDUCED_POLICIES if reduced else FULL_POLICIES
    after = _estimate(prereg, arms, policies, t, ik_s)
    with_ikb = _estimate(prereg, arms + [IK_B], policies, t, ik_s)
    ik_b = with_ikb["T_s"] <= limit
    final_arms = [a for a in ARM_ORDER if a in arms or (ik_b and a == IK_B)]
    final = with_ikb if ik_b else after
    to_h = lambda s: float(s / 3600)
    return {"arms": final_arms, "policies": list(policies), "reduced": reduced, "ik_b_included": ik_b,
            "T_h_without_ik_b_before": to_h(before["T_s"]), "T_h_without_ik_b_after": to_h(after["T_s"]),
            "T_h_with_ik_b": to_h(with_ikb["T_s"]), "T_h": to_h(final["T_s"]), "T_h_rounded": half_up(final["T_s"] / 3600),
            "episodes": final["episodes"], "over_limit_after": final["T_s"] > limit,
            "limit_h": float(t["limit_h"]), "rule": "6.4 automatic downscale (rule 1: R1+AB only when T without IK-B > limit; "
                                                    "rule 2: IK-B only when T with IK-B after rule 1 <= limit; rule 3: nothing else)"}


# ------------------------------------------------------------------------------------------------ 조각 배치
def eval_layout(prereg: Mapping[str, Any], arms: Sequence[str], policies: Sequence[str] = FULL_POLICIES,
                times: Optional[Mapping[str, Any]] = None, ik_s: Optional[Any] = None) -> Dict[str, Any]:
    """팔 x 칸 x 시드 조각. 조각 하나는 지도 전체 x 정책이다."""
    check_prereg(prereg)
    ev = prereg["evaluation"]
    t = dict(times_from(prereg), **{k: Fraction(v) for k, v in (times or {}).items()})
    per_shard = int(ev["maps"]["count"]) * len(policies)
    shards = []
    for arm in arms:
        for cell in cells_of(prereg):
            for s in ev["seeds"]:
                name = f"s5e_{arm}_{cell['label']}_s{s}"
                refuse_sealed(name)
                shards.append({"shard": name, "arm": arm, "cell": cell["label"], "cond": cell["cond"],
                               "fault": cell["fault"], "seed": int(s), "episodes": per_shard,
                               "heavy": arm == HEAVY_ARM and cell["cond"] == HEAVY_CONDITION,
                               "est_hours": float(per_shard * arm_seconds(arm, cell["cond"], t, ik_s) / 3600)})
    return {"split": ev["split"], "maps": int(ev["maps"]["count"]), "policies": list(policies), "shards": shards}


def counts(layout: Mapping[str, Any]) -> Dict[str, Any]:
    arms = sorted({s["arm"] for s in layout["shards"]})
    return {"split": layout["split"], "arms": arms, "policies": layout["policies"], "shards": len(layout["shards"]),
            "heavy_shards": sum(1 for s in layout["shards"] if s["heavy"]),
            "episodes": sum(s["episodes"] for s in layout["shards"]),
            "serial_hours": round(sum(s["est_hours"] for s in layout["shards"]), 3)}


# ================================================================================================ 실행 계층(m5)
def _sha_json(obj: Any) -> str:
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def plan_for(ik_periods: Optional[Sequence[int]] = None, ik_dp: Optional[int] = None) -> Dict[str, Any]:
    """조정 계획: 인자가 없으면 동결 파일(해시 확인), 있으면 파일럿 (b) 재측정용으로 코드에서 만들어 검사한 계획."""
    T = tune_mod()
    if ik_periods is None and ik_dp is None:
        return T.load_plan()
    plan = T.build_plan(tuple(ik_periods or T.IK_PERIODS), int(ik_dp or T.IK_DP_MAX_UNITS))
    T.check_plan(plan)
    return plan


def s4_prereg() -> Dict[str, Any]:
    T = tune_mod()
    return T.s4().load_prereg(T.S4_PREREG_PATH)


def _out() -> Path:
    out = Q3.out_root()
    refuse_sealed(out)
    return out


# ------------------------------------------------------------------------------------------------ 설정과 조각(조정, 파일럿)
def setting_key(st: Mapping[str, Any]) -> str:
    return st["key"] if st.get("key") else (st["candidate"] if not st.get("transport") else f"{st['candidate']}_{st['transport']}")


def tune_settings(plan: Mapping[str, Any], stages: Sequence[str] = ("tune_a", "tune_b")) -> List[Dict[str, Any]]:
    """조정 설정(5.2절): ``tune_a`` = CUR, H37, P5 셋, 새 기준선 첫 설정 x 두 전송(11 조각). ``tune_b`` = 나머지 17 x 두 전송(102 조각 정의,
    실행은 사전 선택이 고른 전송의 51). IK-B는 선택 뒤에 정해지므로 ``tune_c``에서 따로 만든다."""
    T = tune_mod()
    out: List[Dict[str, Any]] = [{"method": "CUR", "candidate": "CUR", "transport": None, "stage": "tune_a"},
                                 {"method": "H37", "candidate": "H37", "transport": None, "stage": "tune_a"}]
    out += [{"method": "P5", "candidate": c["name"], "transport": None, "stage": "tune_a"}
            for c in plan["methods"]["P5"]["candidates"]]
    for m in T.NEW_METHODS:
        for k, c in enumerate(plan["methods"][m]["candidates"]):
            out += [{"method": m, "candidate": c["name"], "transport": t, "stage": "tune_a" if k == 0 else "tune_b"}
                    for t in T.TRANSPORTS]
    return [s for s in out if s["stage"] in stages]


def pilot_a_settings(plan: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """파일럿 (a): KF 18과 KT 18 설정(첫 설정은 두 전송, 나머지는 T1) = 38 실행."""
    T = tune_mod()
    return [{"method": m, "candidate": c["name"], "transport": t, "stage": "pilot_a"}
            for m in ("KF", "KT") for k, c in enumerate(plan["methods"][m]["candidates"])
            for t in (T.TRANSPORTS if k == 0 else ("T1",))]


def pilot_b_settings(plan: Mapping[str, Any], measure: str = "initial") -> List[Dict[str, Any]]:
    """파일럿 (b): IK (c 0.5, 1.0) x (묶음 50) x ``period_s``와 기준 KF00(T1). ``initial``은 계획의 두 주기 모두와 기준(5 x 14 = 70
    에피소드), ``after_cap``과 ``after_period2``는 짧은 주기 두 설정만(28 에피소드)."""
    periods = list(plan["ik_periods"]) if measure == "initial" else [list(plan["ik_periods"])[-1]]
    cands = plan["methods"]["IK"]["candidates"]
    out = []
    for c in (0.5, 1.0):
        for per in periods:
            cand = next(x for x in cands if x["options"]["c"] == c and x["options"]["period_s"] == per
                        and x["options"]["ik_bundle"] == 50)
            out.append({"method": "IK", "candidate": cand["name"], "transport": "T1", "stage": "pilot_b",
                        "key": f"c{str(c).replace('.', '')}_p{per}", "label": f"c{c}_p{per}"})
    if measure == "initial":
        out.append({"method": "KF", "candidate": "KF00", "transport": "T1", "stage": "pilot_b", "key": "KF00", "label": "KF00"})
    return out


def _seconds(method: str, cond: str) -> float:
    key = {"CUR": "CUR", "H37": "H", "P5": "H"}.get(method)
    return 64.0 if key is None else float(Q3.EPISODE_S[key][Q3.COND_ORDER.index(cond)])


def settings_layout(prereg: Mapping[str, Any], plan: Mapping[str, Any], settings: Sequence[Mapping[str, Any]], *,
                    prefix: str = "s5t", conditions: Optional[Sequence[str]] = None, n_maps: Optional[int] = None,
                    seeds: Optional[Sequence[int]] = None, derived: Optional[Mapping[str, Any]] = None,
                    fault: Optional[str] = None) -> Dict[str, Any]:
    """조정과 파일럿의 조각 배치(S3 ``stage_layout``과 같은 모양). 설정마다 조각 하나(조건 목록 x 시드 x 지도 전부 x R1).
    ``fault``는 F1 파일럿 (d)의 ``--fault-s-f`` 문자열이다."""
    T = tune_mod()
    s4p = s4_prereg()
    conds = list(conditions or plan["conditions"])
    refuse_sealed(plan["split"], prefix)
    ids = list(plan["maps"]["ids"])[: (n_maps or len(plan["maps"]["ids"]))]
    seed_list = [int(s) for s in (plan["seeds"] if seeds is None else seeds)]
    custom: Dict[str, Dict[str, Any]] = {}
    arm_of: Dict[str, List[str]] = {}
    shards: List[Dict[str, Any]] = []
    for st in settings:
        key = setting_key(st)
        names = []
        for cond in conds:
            cname = f"{prefix}_{key}_{prereg['conditions'][cond]['prefix']}"
            custom[cname] = T.candidate_condition(plan, s4p, st["method"], st["candidate"], cond, st.get("transport"),
                                                  derived if st["method"] == "IKB" else None)
            arm_of[cname] = [st["method"], cond]
            names.append(cname)
        est = sum(_seconds(st["method"], c) for c in conds) * len(ids) * len(seed_list) / 3600
        shards.append({"shard": f"{prefix}_{key}", "candidate": st["candidate"], "arm": st["method"], "stage": st["stage"],
                       "transport": st.get("transport") or NO_TRANSPORT, "setting": key, "label": st.get("label", key),
                       "conditions": names,
                       "seeds": seed_list, "baselines": ["R1"], "priority": 0 if st["method"] == "CUR" else 1,
                       "required": True, "est_hours": round(est, 3), "fault": "F1" if fault else "F0"})
    out = {"split": plan["split"], "max_maps": len(ids), "maps": ids, "custom": custom, "condition_arm": arm_of,
           "shards": shards}
    if fault:
        out["fault_s_f"] = str(fault)
    return out


def add_f1(plan: Mapping[str, Any], text: str) -> Dict[str, Any]:
    """F1 계획: ``faults`` = ``f1``과 ``fault_s_f``를 계획 본문에 넣고 계획 이름을 다시 계산한다(F0 계획과 이름이 달라진다).
    ``run_benchmark``는 계획에 모르는 키가 있어도 읽기만 하고(필수 키 검사뿐), 자식(``child``)이 이 키를 하네스 인자로 바꾼다."""
    from sim2d_gen3.nbtools import benchmark as nbb
    out = dict(plan, faults="f1", fault_s_f=str(text))
    body = {k: v for k, v in out.items() if k not in ("plan_id", "created_at", "checkpoints", "reference")}
    out["plan_id"] = nbb._sha(body, 12)
    return out


def make_plan(prereg: Mapping[str, Any], layout: Mapping[str, Any], sh: Mapping[str, Any]) -> Dict[str, Any]:
    plan = Q3.build_plan(Q3.shard_spec(layout, sh, prereg))
    if list(plan["maps"]) != list(layout["maps"]):
        raise QueueError(f"{sh['shard']}: the suite maps differ from the layout map list")
    return add_f1(plan, layout["fault_s_f"]) if sh.get("fault") == "F1" else plan


def plans_for(prereg: Mapping[str, Any], layout: Mapping[str, Any]) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
    return [(sh, make_plan(prereg, layout, sh)) for sh in layout["shards"]]


def f1_unit_args(orig):
    """``run_benchmark.unit_args``에 F1 계획의 ``--faults f1 --fault-s-f``를 더한 함수(계획에 ``faults``가 없으면 원래 함수와 같다)."""
    def unit_args(h, plan, unit, out):
        args = orig(h, plan, unit, out)
        if plan.get("faults") == "f1":
            args.faults = "f1"
            args.fault_s_f = str(plan["fault_s_f"])
        return args
    return unit_args


def expectations(prereg: Mapping[str, Any], layout: Mapping[str, Any],
                 plans: Sequence[Tuple[Dict[str, Any], Dict[str, Any]]], source: str) -> Dict[str, Any]:
    """S3 실효 설정 기대값에 F1 인자를 더한 경로(하네스와 같은 경로로 환경을 만들기만 하고 에피소드는 돌리지 않는다).

    F1 조건의 ``fault_config_sha256``: S3 경로(``benchmark_s3_queue.expectations``)는 고장 일정 없이
    ``episode_conditions(env, horizon)``을 불러 F0 값을 적는다. 하네스는 F1 행에 ``_digest({"f1": fault_spec})``를 적으므로
    (``eval_suite.run_episode``와 ``episode_conditions``, ``fault_spec`` = 하네스 계획의 ``fault_specs[링크 프로필]``),
    여기서도 단위마다 하네스가 만든 계획(``build_plan``)의 ``fault_specs``와 그 단위의 링크 프로필로 같은 값을 넘긴다.
    F0 계획은 ``fault_specs``가 없어 ``fault_spec=None``이고 예전 값과 같다. 끝나면 하네스 함수 셋을 되돌린다."""
    rb, h = Q3.runner(), Q3.harness()
    orig_args, orig_build, orig_cond = rb.unit_args, h.build_plan, h.episode_conditions
    with_f1 = f1_unit_args(orig_args)
    cur: Dict[str, Any] = {}

    def unit_args(hh, plan, unit, out):
        cur.clear()
        cur["profile"] = str(unit["profile"])
        return with_f1(hh, plan, unit, out)

    def build_plan(args):
        hp = orig_build(args)
        cur["fault_specs"] = hp.get("fault_specs")
        return hp

    def episode_conditions(env, horizon, *, fault_spec=None):
        if fault_spec is None and cur.get("fault_specs") is not None:
            fault_spec = cur["fault_specs"][cur["profile"]]
        return orig_cond(env, horizon, fault_spec=fault_spec)

    rb.unit_args, h.build_plan, h.episode_conditions = unit_args, build_plan, episode_conditions
    try:
        return Q3.expectations(prereg, layout, plans, source)
    finally:
        rb.unit_args, h.build_plan, h.episode_conditions = orig_args, orig_build, orig_cond


def stage_counts(layout: Mapping[str, Any]) -> Dict[str, Any]:
    eps = lambda s: len(s["conditions"]) * len(s["seeds"]) * len(s["baselines"]) * len(layout["maps"])    # noqa: E731
    return {"split": layout["split"], "maps": len(layout["maps"]), "custom_conditions": len(layout["custom"]),
            "shards": len(layout["shards"]), "episodes": sum(eps(s) for s in layout["shards"]),
            "serial_hours": round(sum(s["est_hours"] for s in layout["shards"]), 3)}


# ------------------------------------------------------------------------------------------------ 평가 값(팔 -> 조건)
def fault_text(report_c: Mapping[str, Any]) -> str:
    """파일럿 (c) 보고의 ``s_f``를 ``--fault-s-f`` 문자열로: ``single``이면 정수 하나, ``per_condition``이면 ``이름=정수`` 쌍(고정 순서)."""
    table = tune_mod().s_f_table(report_c)
    if report_c.get("rule") == "single":
        return str(table[TARGETS[0]])
    return ",".join(f"{c}={table[c]}" for c in TARGETS)


def s4_literature(s4p: Mapping[str, Any]) -> Dict[str, Any]:
    return dict(((s4p.get("phase2_freeze") or {}).get("selected") or {}).get("literature") or {})


def eval_run_spec(prereg: Mapping[str, Any]) -> Dict[str, Any]:
    """평가 동결 때 정하는 실행 값: 포함할 DC와 SH(S4 조정 선택 상태가 SELECTED인 것), IK 시간(파일럿 (b), 선택한 IK의 ``period_s``),
    자동 축소 결과(6.4절), ``--fault-s-f`` 문자열(파일럿 (c)). 선택이나 파일럿 보고가 없으면 거부한다."""
    p2 = prereg.get("phase2_freeze") or {}
    sel = p2.get("selected") or {}
    reps = p2.get("pilot_reports") or {}
    if sel.get("status") != "SELECTED":
        raise QueueError("FAIL-FREEZE: phase2_freeze.selected is missing or not SELECTED (run select --write first)")
    if not reps.get("c"):
        raise QueueError("FAIL-FREEZE: phase2_freeze.pilot_reports.c (s_f) is missing")
    lit = s4_literature(s4_prereg())
    bad = [a for a in ("MB", "MO") if (lit.get(a) or {}).get("status") != "SELECTED"]
    if bad:
        raise QueueError(f"FAIL-INFEAS: S4 selection of required baselines {bad} is not SELECTED (prereg infeasibility)")
    include = [a for a in OPTIONAL_LITERATURE if (lit.get(a) or {}).get("status") == "SELECTED"]
    ik_s = None
    by_period = (reps.get("b") or {}).get("ik_s_by_period") or {}
    period = str(int(sel["IK"]["options"]["period_s"]))
    if period in by_period:
        ik_s = float(by_period[period])
    decision = downscale(prereg, include, ik_s=ik_s)
    return {"include": include, "ik_s": ik_s, "arms": decision["arms"], "policies": decision["policies"],
            "fault_s_f": fault_text(reps["c"]), "downscale": decision}


def eval_arm_values(prereg: Mapping[str, Any], plan: Mapping[str, Any], s4p: Mapping[str, Any], sel: Mapping[str, Any],
                    arms: Sequence[str]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """팔 -> 조건 -> 평가 조건 사전. P5는 선택한 β, 새 기준선은 선택한 설정과 전송, IK-B는 IK 선택과 P5 선택에서 파생한 옵션,
    H37과 CUR은 S4 정의, MB, MO, DC, SH는 S4 조정 선택값(``phase2_freeze.selected.literature``)이다."""
    T = tune_mod()
    T4 = T.s4()
    lit = s4_literature(s4p)
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for arm in arms:
        out[arm] = {}
        for cond in prereg["evaluation"]["conditions"]:
            if arm in ("H37", "CUR"):
                v = T.candidate_condition(plan, s4p, arm, arm, cond)
            elif arm == "P5":
                v = T.candidate_condition(plan, s4p, "P5", sel["P5"]["candidate"], cond)
            elif arm in T.NEW_METHODS:
                v = T.candidate_condition(plan, s4p, arm, sel[arm]["candidate"], cond, sel[arm]["transport"])
            elif arm == IK_B:
                v = T.candidate_condition(plan, s4p, "IKB", "IKB00", cond, sel["IKB"]["transport"], sel["IKB"]["options"])
            else:
                e = lit[arm]
                v = T4.arm_condition(s4p, arm, cond, {"options": e["share_options"], "transport": e["transport"]})
            out[arm][cond] = v
    return out


def eval_stage_layout(prereg: Mapping[str, Any], run: Mapping[str, Any]) -> Dict[str, Any]:
    """평가 조각 배치(``eval_layout``의 조각에 S3 대기열 항목을 더한다). 조각 이름은 ``s5e_<팔>_<칸>_s<시드>``, 사용자 정의 조건 이름은
    ``s5e_<팔>_<접두>``(F0)와 ``s5e_<팔>_<접두>_f1``(F1), ``condition_arm``은 조건 이름 -> [팔, 칸 라벨]이다(판정기가 읽는다).
    평가 지도 목록은 S4 사전등록의 평가 지도와 같아야 한다(30장)."""
    ev = prereg["evaluation"]
    s4p = s4_prereg()
    maps = list(s4p["evaluation"]["maps"]["ids"])
    if len(maps) != int(ev["maps"]["count"]):
        raise QueueError(f"FAIL-FREEZE: S4 evaluation maps {len(maps)} differ from the S5 count {ev['maps']['count']}")
    plan = plan_for()
    sel = (prereg.get("phase2_freeze") or {}).get("selected") or {}
    values = eval_arm_values(prereg, plan, s4p, sel, run["arms"])
    base = eval_layout(prereg, run["arms"], run["policies"], ik_s=run.get("ik_s"))
    custom: Dict[str, Dict[str, Any]] = {}
    arm_of: Dict[str, List[str]] = {}
    for sh in base["shards"]:
        f1 = sh["fault"] == "F1"
        cname = f"s5e_{sh['arm'].replace('-', '')}_{prereg['conditions'][sh['cond']]['prefix']}" + ("_f1" if f1 else "")
        custom[cname] = values[sh["arm"]][sh["cond"]]
        arm_of[cname] = [sh["arm"], sh["cell"]]
        sh.update(stage="eval", conditions=[cname], seeds=[sh["seed"]], baselines=list(base["policies"]),
                  priority=2 if sh["arm"] == IK_B else 1, required=sh["arm"] != IK_B)
    return dict(base, maps=maps, max_maps=len(maps), custom=custom, condition_arm=arm_of, fault_s_f=run["fault_s_f"])


def eval_plan_hash(frozen: Mapping[str, Any], run: Mapping[str, Any]) -> str:
    """평가 계획 해시: 조각마다 (이름, plan_id, plan_sha256)와 ``--fault-s-f``, 팔, 정책의 정규 JSON SHA-256. 동결 때 적고 실행 전에 대조한다."""
    shards = sorted([s["shard"], s["plan_id"], s["plan_sha256"]] for s in frozen["shards"])
    return _sha_json({"shards": shards, "fault_s_f": run["fault_s_f"], "arms": list(run["arms"]),
                      "policies": list(run["policies"])})


# ------------------------------------------------------------------------------------------------ 동결 값과 기록 쓰기
PILOT_KEYS = ("a", "b", "c", "d")


def check_pilots(prereg: Mapping[str, Any], plan: Mapping[str, Any]) -> None:
    """조정 동결 전 조건: 파일럿 보고 네 개가 ``phase2_freeze.pilot_reports``에 있고, (b)의 최종 결정(IK 주기와 용량 단위 상한)이
    조정 계획 파일의 값과 같다. 다르면 계획 파일을 ``plan --write``로 다시 만들고 해시 상수를 바꿔야 한다."""
    reps = (prereg.get("phase2_freeze") or {}).get("pilot_reports") or {}
    missing = [k for k in PILOT_KEYS if not reps.get(k)]
    if missing:
        raise QueueError(f"FAIL-FREEZE: phase2_freeze.pilot_reports is missing {missing} (pre-freeze pilots, prereg pilot)")
    eff = reps["b"].get("effective")
    if not eff:
        raise QueueError("FAIL-FREEZE: pilot (b) has no final decision yet (re-measure as its action says)")
    if list(eff["ik_periods"]) != list(plan["ik_periods"]) or int(eff["ik_dp_max_units"]) != int(plan["ik_dp_max_units"]):
        raise QueueError(f"FAIL-FREEZE: the tuning plan (periods {plan['ik_periods']}, cap {plan['ik_dp_max_units']}) differs from "
                         f"the pilot (b) decision {eff}; rewrite the plan with benchmark_s5_tune.py plan --write --from-pilot-b")


def pilot_reports_hash(prereg: Mapping[str, Any]) -> str:
    """``phase2_freeze.pilot_reports``의 정규 JSON SHA-256. 조정 동결이 적고(``pilot_reports_sha256``) 평가 동결이 다시 계산해 대조한다
    (조정 동결 뒤에 파일럿 보고를 바꾸면 평가 동결이 거부한다)."""
    return _sha_json((prereg.get("phase2_freeze") or {}).get("pilot_reports"))


def check_pilot_hash(prereg: Mapping[str, Any]) -> None:
    """평가 동결 전 대조(FAIL-FREEZE): 지금의 ``pilot_reports``가 조정 동결 때 적은 ``pilot_reports_sha256``과 같아야 한다."""
    want = (prereg.get("phase2_freeze") or {}).get("pilot_reports_sha256")
    if not want:
        raise QueueError("FAIL-FREEZE: phase2_freeze.pilot_reports_sha256 is missing (written by the tuning freeze)")
    got = pilot_reports_hash(prereg)
    if got != want:
        raise QueueError(f"FAIL-FREEZE: phase2_freeze.pilot_reports changed after the tuning freeze (hash {got[:12]}, frozen {str(want)[:12]})")


def check_regress(prereg: Mapping[str, Any]) -> None:
    """조정 동결 전 조건(사전등록 8.6절 FAIL-REGRESS): ``phase2_freeze.regress``가 기록되어 있고 ``state``가 PASS, ``shadow_base``가 참,
    에피소드가 기준 300 + 새 코드 300, 기준 커밋이 :data:`REGRESS_REF_COMMIT`이다. 아니면 조정을 시작하지 않는다."""
    reg = (prereg.get("phase2_freeze") or {}).get("regress")
    if not isinstance(reg, Mapping):
        raise QueueError("FAIL-REGRESS or missing: phase2_freeze.regress is not recorded (run regress_gen39.py --compare, then "
                         "benchmark_s5_queue.py regress --write); tuning does not start")
    eps = reg.get("episodes") if isinstance(reg.get("episodes"), Mapping) else {}
    bad = []
    if reg.get("state") != "PASS":
        bad.append(f"state is {reg.get('state')!r}, not PASS")
    if reg.get("shadow_base") is not True:
        bad.append(f"shadow_base is {reg.get('shadow_base')!r}, not true")
    if {k: eps.get(k) for k in REGRESS_EPISODES} != REGRESS_EPISODES:
        bad.append(f"episodes are {dict(eps)!r}, not {REGRESS_EPISODES}")
    if reg.get("ref_commit") != REGRESS_REF_COMMIT:
        bad.append(f"ref_commit is {reg.get('ref_commit')!r}, not {REGRESS_REF_COMMIT}")
    if bad:
        raise QueueError("FAIL-REGRESS or missing: phase2_freeze.regress " + "; ".join(bad) + "; tuning does not start")
    changed = regress_source_changes(reg)
    if changed:
        raise QueueError("FAIL-FREEZE: the code differs from the code the regression ran (re-audit F-m1): " + "; ".join(changed[:5]))


def _norm_sha(path: Path) -> str:
    """줄바꿈 정규화(CRLF -> LF) SHA-256. 회귀 도구의 불러온 소스 해시(``regress_gen37._norm_sha``)와 같은 식이다."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def regress_source_changes(reg: Mapping[str, Any], root: Path = ROOT) -> List[str]:
    """회귀 새 코드 쪽이 불러온 파일(``new_sources``: 저장소 기준 상대 경로 -> 줄바꿈 정규화 SHA-256)이 지금 작업 트리와 같은지. 다르거나
    없는 파일, 또는 기록에 파일 목록이 없으면 사유 목록(재감사 F-m1: 회귀 통과 기록을 동결할 코드에 묶는다)."""
    src = reg.get("new_sources")
    if not isinstance(src, Mapping) or not src:
        return ["phase2_freeze.regress has no new_sources (per-file hashes of the regressed code)"]
    out: List[str] = []
    for rel, sha in sorted(src.items()):
        p = Path(root) / str(rel)
        if not p.is_file():
            out.append(f"{rel} is missing")
        elif _norm_sha(p) != sha:
            out.append(f"{rel} changed since the regression")
    return out


def regress_record(compare: Mapping[str, Any], compare_sha256: str) -> Dict[str, Any]:
    """``regress_gen39.py --compare``의 요약(``regress_summary.json``)에서 ``phase2_freeze.regress``에 적을 기록(null 없음). PASS와
    FAIL-REGRESS만 받는다(PARTIAL은 시험용 상태라 쓰지 않는다). 커밋이 요약에 없으면(기록이 없는 실패) ``"none"``을 적는다. 요약에 기록 파일
    해시(``record_sha256``)가 있으면 함께 적고, 요약 자체의 SHA-256(``compare_sha256``)과 소스 해시(``source_sha256``)는 항상 적는다."""
    state = compare.get("state")
    if state not in ("PASS", "FAIL-REGRESS"):
        raise QueueError(f"regression state {state!r} is neither PASS nor FAIL-REGRESS (PARTIAL is a smoke-test state); nothing is written")
    eps = compare.get("episodes")
    if not isinstance(eps, Mapping) or not all(_is_count(eps.get(k)) for k in ("reference_code", "new_code")):
        raise QueueError("the regression summary has no episodes.reference_code and episodes.new_code counts")
    # 재감사 F-m2: FAIL-REGRESS는 표본의 차이다(사전등록 8.6절). 300 + 300을 모두 대조한 완전한 비교에서 차이가 있을 때만 적고,
    # 조각 결측, 빈 비교, 설정 오류만 있는 요약은 쓰지 않는다(고쳐서 다시 대조한다).
    complete = (int(eps["reference_code"]) == REGRESS_EPISODES["base"] and int(eps["new_code"]) == REGRESS_EPISODES["new"]
                and eps.get("compared") == REGRESS_EPISODES["new"] and not compare.get("incomplete"))
    if state == "FAIL-REGRESS" and not (complete and compare.get("mismatches")):
        raise QueueError("the FAIL-REGRESS summary is not a complete 300 + 300 comparison with differing episodes (missing "
                         "shards, an empty comparison or a setup problem); fix it and compare again; nothing is written")
    # 재감사 F-m1: PASS는 커밋된 새 코드에서 만든 기록만 받고, 새 코드 쪽이 불러온 파일 해시를 함께 적어 조정 동결 때 대조한다.
    new_sources = (compare.get("sources") or {}).get("new") if isinstance(compare.get("sources"), Mapping) else None
    if state == "PASS":
        commit = str(compare.get("new_commit") or "")
        if compare.get("has_uncommitted_changes") is not False or compare.get("new_uncommitted"):
            raise QueueError("the PASS summary was made from uncommitted new code; commit, record and compare again")
        if len(commit) != 40 or any(c not in "0123456789abcdef" for c in commit.lower()):
            raise QueueError(f"the PASS summary new_commit {commit!r} is not a full 40-character hash")
        if not complete:
            raise QueueError("the PASS summary is not a complete 300 + 300 comparison")
        if not isinstance(new_sources, Mapping) or not new_sources:
            raise QueueError("the PASS summary has no sources.new (per-file hashes of the new code)")
    text = lambda v: str(v) if v else "none"                                  # noqa: E731
    rec: Dict[str, Any] = {"state": state, "ref_commit": text(compare.get("reference_commit")),
                           "new_commit": text(compare.get("new_commit")), "shadow_base": compare.get("shadow_base") is True,
                           "episodes": {"base": int(eps["reference_code"]), "new": int(eps["new_code"])},
                           "compare_sha256": str(compare_sha256),
                           "source_sha256": {str(k): str(v) for k, v in dict(compare.get("source_sha256") or {}).items()}}
    if compare.get("record_sha256"):
        rec["record_sha256"] = copy.deepcopy(compare["record_sha256"])
    if isinstance(new_sources, Mapping) and new_sources:
        rec["new_sources"] = {str(k): str(v) for k, v in sorted(new_sources.items())}
    if state == "FAIL-REGRESS":
        rec["problems"] = [str(x) for x in list(compare.get("problems") or []) + list(compare.get("incomplete") or [])][:20]
    return rec


def check_rules_commit(prereg: Mapping[str, Any]) -> None:
    """동결 전 대조(FAIL-FREEZE): 사양의 가린 해시가 규칙 커밋의 같은 JSON과 같아야 한다(판정기 ``freeze_check``). git을 못 읽는 경우도
    ``freeze_check``가 문제로 돌려주므로 여기서 거부한다."""
    fc = g5_mod().freeze_check(prereg)
    if fc.get("problems"):
        raise QueueError("FAIL-FREEZE: rules commit check: " + "; ".join(fc["problems"][:5]))


def check_eval_records(prereg: Mapping[str, Any]) -> None:
    """평가 동결 전 대조(FAIL-FREEZE): 사전등록 12절이 적게 한 칸(:data:`EVAL_RECORD_FIELDS`)이 비어 있지 않아야 한다."""
    p2 = prereg.get("phase2_freeze") or {}
    empty = [k for k in EVAL_RECORD_FIELDS if p2.get(k) in (None, "")]
    if empty:
        raise QueueError(f"FAIL-FREEZE: phase2_freeze.{empty} must be recorded before the evaluation freeze (prereg 12)")


def get_path(obj: Any, path: str) -> Any:
    """점으로 이은 경로의 값(``f1.s_f_rule.s_f``). 없으면 ``QueueError``. ``[item=...]`` 문법은 이 도구가 쓰지 않는 칸이라 받지 않는다."""
    node = obj
    for key in path.split("."):
        if not isinstance(node, Mapping) or key not in node:
            raise QueueError(f"{path} is not in the prereg JSON")
        node = node[key]
    return node


def _set_path(obj: Dict[str, Any], path: str, value: Any) -> None:
    keys = path.split(".")
    get_path(obj, path)                                                  # 칸이 이미 있어야 한다(새 칸을 만들지 않는다)
    node = obj
    for key in keys[:-1]:
        node = node[key]
    node[keys[-1]] = value


def _illegal_changes(before: Any, after: Any, allowed: set, path: str = "") -> List[str]:
    """``allowed`` 경로(와 그 아래) 밖에서 값이 다른 칸의 경로 목록."""
    if path in allowed:
        return []
    if isinstance(before, dict) and isinstance(after, dict):
        out: List[str] = []
        for k in sorted(set(before) | set(after)):
            sub = f"{path}.{k}" if path else str(k)
            out += [sub] if (k not in before or k not in after) else _illegal_changes(before[k], after[k], allowed, sub)
        return out
    return [path] if before != after else []


def prepare_phase2(path: Any, fields: Mapping[str, Any], *, phase: Optional[int] = None,
                   rule_values: Optional[Mapping[str, Any]] = None) -> Tuple[bytes, Dict[str, Any]]:
    """:func:`write_phase2`가 쓸 바이트와 쓴 뒤의 사양(딕셔너리). 파일은 건드리지 않는다.

    ``fields``는 ``phase2_freeze``에 더하거나 바꿀 키(S5는 파일럿 보고, 선택, 무익 검사 값처럼 S3가 모르는 키를 쓴다), ``phase``는
    새 위상이다. ``rule_values``는 동결 때 채우는 사전등록 규칙 칸(점 경로 -> 값)이고 :data:`FREEZE_PATHS`에 있으면서 그 파일의
    ``freeze_mask.masked_paths``에도 있는 칸만 받는다(없는 칸에 쓰면 규칙 변경이다). 그 밖의 모든 칸이 그대로인지 확인하고, 들여쓰기
    1칸 표준 배치가 아니면 다른 줄까지 바뀌므로 거부한다. 줄바꿈 CRLF는 보존한다."""
    path = Path(path)
    raw = path.read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    before = json.loads(text)
    if json.dumps(before, ensure_ascii=False, indent=1) + "\n" != text:
        raise QueueError(f"{path} is not in the canonical layout (indent 1, ensure_ascii false); refusing to rewrite other lines")
    rules = dict(rule_values or {})
    forbidden = sorted(p for p in rules if p not in FREEZE_PATHS)
    if forbidden:
        raise QueueError(f"refusing to change {forbidden}: besides phase2_freeze and phase only {list(FREEZE_PATHS)} may change")
    masked = set((before.get("freeze_mask") or {}).get("masked_paths") or [])
    unmasked = sorted(p for p in rules if p not in masked)
    if unmasked:
        raise QueueError(f"refusing to change {unmasked}: not in freeze_mask.masked_paths, so a change there is a rule change")
    after = copy.deepcopy(before)
    for k, v in fields.items():
        after["phase2_freeze"][k] = v
    for p, v in rules.items():
        _set_path(after, p, v)
    if phase is not None:
        after["phase"] = phase
    bad = _illegal_changes(before, after, set(rules) | {"phase", "phase2_freeze"})
    if bad:
        raise QueueError(f"refusing to change {bad[:5]}: only phase2_freeze, phase and the masked freeze paths may change")
    out = json.dumps(after, ensure_ascii=False, indent=1) + "\n"
    return (out.replace("\n", "\r\n") if crlf else out).encode("utf-8"), after


def write_phase2(path: Any, fields: Mapping[str, Any], *, phase: Optional[int] = None,
                 rule_values: Optional[Mapping[str, Any]] = None) -> None:
    """``phase2_freeze``에 키를 쓰고 ``phase``를 바꾸며, 동결 때만 ``rule_values``(:data:`FREEZE_PATHS`의 마스크된 규칙 칸)를 쓴다.
    그 밖의 차이는 모두 거부한다. 세부는 :func:`prepare_phase2`."""
    data, _after = prepare_phase2(path, fields, phase=phase, rule_values=rule_values)
    Path(path).write_bytes(data)


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def f1_rule_values(prereg: Mapping[str, Any], report_c: Mapping[str, Any],
                   map_ids: Optional[Sequence[str]] = None) -> Dict[str, Any]:
    """파일럿 (c) 보고와 코드에서 만드는 F1 동결 값(경로 -> 값, :data:`F1_PATHS` 순서).

    * ``f1.s_f_rule.s_f``: 보고의 합친 정수(``pooled_s_f``, 없으면 단일 규칙의 ``s_f``). 조건별 규칙이면 합친 값이 있을 때만 적는다.
    * ``f1.s_f_rule.s_f_per_condition``: 보고의 규칙이 ``per_condition``이면 {rate1e4, sub_ghz_lowrate, loss30} 표, 아니면 null.
    * ``f1.schedule_table.numpy_version``: 일정을 만든 ``numpy.__version__``.
    * ``f1.schedule_table.entries``: S4 평가 지도 x 평가 시드(30 x 5 = 150)의 ``{"<지도>|<시드>": [[단계, 로봇, 종류] x 3]}``.
      로봇과 종류는 하네스 ``f1_schedule``(사전등록 ``f1.schedule_rule``)이고, 단계는 단일 ``s_f``이면 그 값, 조건별 표이면 null이다."""
    import numpy as np
    T = tune_mod()
    single = report_c.get("rule") == "single"
    try:
        table = T.s_f_table(report_c)
        pooled = report_c.get("pooled_s_f")
        s_f = int(report_c["s_f"]) if single else (None if pooled is None else int(pooled))
        per = None if single else {c: int(table[c]) for c in TARGETS}
    except (T.PilotReportError, KeyError, TypeError, ValueError) as exc:
        raise QueueError(f"FAIL-FREEZE: pilot (c) report has no usable s_f ({exc!r})") from exc
    if single and pooled is not None and int(pooled) != s_f:
        raise QueueError(f"FAIL-FREEZE: pilot (c) report is inconsistent: single s_f {s_f} but pooled_s_f {pooled}")
    if not all(_is_count(v) for v in ([s_f] if s_f is not None else []) + list(table.values())):
        raise QueueError("FAIL-FREEZE: pilot (c) s_f values must be non-negative integers")
    ev = prereg["evaluation"]
    ids = list(map_ids) if map_ids is not None else [str(m) for m in s4_prereg()["evaluation"]["maps"]["ids"]]
    n = int((prereg.get("common") or {}).get("n_robots"))
    step = s_f if single else None
    h = Q3.harness()
    entries = {f"{m}|{int(s)}": [[step, int(r), str(k)] for _s, r, k in h.f1_schedule(m, int(s), n, step if step is not None else 0)]
               for m in ids for s in ev["seeds"]}
    return {F1_PATHS[0]: s_f, F1_PATHS[1]: per, F1_PATHS[2]: str(np.__version__), F1_PATHS[3]: entries}


def f1_fault_text(prereg: Mapping[str, Any]) -> str:
    """사양에 동결된 ``f1.s_f_rule``을 ``--fault-s-f`` 문자열로(:func:`fault_text`와 같은 형식): 조건별 표가 있으면 ``이름=정수`` 쌍,
    아니면 단일 정수. 채워지지 않았거나 모양이 틀리면 ``QueueError``."""
    rule = (prereg.get("f1") or {}).get("s_f_rule") or {}
    per, single = rule.get("s_f_per_condition"), rule.get("s_f")
    if isinstance(per, Mapping) and per:
        if sorted(per) != sorted(TARGETS) or not all(_is_count(per[c]) for c in TARGETS):
            raise QueueError(f"FAIL-FREEZE: f1.s_f_rule.s_f_per_condition must hold non-negative integers for {list(TARGETS)}")
        return ",".join(f"{c}={per[c]}" for c in TARGETS)
    if not _is_count(single):
        raise QueueError("FAIL-FREEZE: f1.s_f_rule holds no frozen s_f (not filled by the tuning freeze)")
    return str(single)


def check_f1_frozen(prereg: Mapping[str, Any], run: Optional[Mapping[str, Any]] = None) -> None:
    """평가 동결 전 대조(FAIL-FREEZE): 사양의 ``f1.*`` 네 칸이 파일럿 (c) 보고와 지금 코드에서 다시 만든 값과 같아야 하고, 실행 값의
    ``fault_s_f``(``run``이 있으면)가 ``f1.s_f_rule``과 같아야 한다. 조정 동결 이후 손으로 바꾼 값이나 다른 ``numpy`` 버전은 여기서 걸린다."""
    report_c = ((prereg.get("phase2_freeze") or {}).get("pilot_reports") or {}).get("c")
    if not report_c:
        raise QueueError("FAIL-FREEZE: phase2_freeze.pilot_reports.c (s_f) is missing")
    want = f1_rule_values(prereg, report_c)
    differ = [p for p in F1_PATHS if get_path(prereg, p) != want[p]]
    if differ:
        raise QueueError(f"FAIL-FREEZE: {differ} differ from the values regenerated from pilot_reports.c and the code "
                         "(changed after the tuning freeze, or generated with another numpy version)")
    if run is not None and run.get("fault_s_f") != f1_fault_text(prereg):
        raise QueueError(f"FAIL-FREEZE: eval_run.fault_s_f {run.get('fault_s_f')!r} differs from f1.s_f_rule ({f1_fault_text(prereg)!r})")


def eval_rule_values(prereg: Mapping[str, Any], run: Mapping[str, Any], s4p: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """평가 동결 때 쓰는 규칙 칸(경로 -> 값): ``arms.DC.include``와 ``arms.SH.include``(bool, ``run['include']``와 같고 S4 조정 선택
    상태가 SELECTED인지와 같다), ``arms.<MB|MO|DC|SH>.setting``(S4 ``selected.literature`` 항목의 ``{"transport", "share_options"}``,
    제외된 DC나 SH는 문자열 ``"excluded"``), ``downscale.result``(자동 축소 결정)."""
    lit = s4_literature(s4p if s4p is not None else s4_prereg())
    include = {a: a in set(run["include"]) for a in OPTIONAL_LITERATURE}
    for a in OPTIONAL_LITERATURE:
        if include[a] != ((lit.get(a) or {}).get("status") == "SELECTED"):
            raise QueueError(f"FAIL-FREEZE: eval_run.include differs from the S4 tuning status of {a}")
    out: Dict[str, Any] = {f"arms.{a}.include": include[a] for a in OPTIONAL_LITERATURE}
    for a in ("MB", "MO") + OPTIONAL_LITERATURE:
        if a in OPTIONAL_LITERATURE and not include[a]:
            out[f"arms.{a}.setting"] = "excluded"
        elif (lit.get(a) or {}).get("status") != "SELECTED":
            raise QueueError(f"FAIL-FREEZE: S4 selection of {a} is not SELECTED")
        else:
            out[f"arms.{a}.setting"] = {"transport": lit[a]["transport"], "share_options": lit[a].get("share_options")}
    out[DOWNSCALE_PATH] = copy.deepcopy(dict(run["downscale"]))
    return {p: out[p] for p in ARM_PATHS + (DOWNSCALE_PATH,)}


def freeze_rule_values(prereg: Mapping[str, Any], stage: str, run: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """동결 때 쓰는 사전등록 규칙 칸(경로 -> 값; :func:`write_phase2`의 ``rule_values``). ``tune``(위상 0 -> 1): F1 네 칸. ``eval``(위상
    1 -> 2): 먼저 F1 값을 다시 만들어 대조하고(:func:`check_f1_frozen`) ``arms.*``와 ``downscale.result``를 돌려준다. 평가 실행
    값 ``run``은 :func:`eval_run_spec`의 결과다(없으면 다시 만든다)."""
    if stage == "tune":
        reports = (prereg.get("phase2_freeze") or {}).get("pilot_reports") or {}
        if not reports.get("c"):
            raise QueueError("FAIL-FREEZE: phase2_freeze.pilot_reports.c (s_f) is missing")
        return f1_rule_values(prereg, reports["c"])
    run = dict(run) if run is not None else eval_run_spec(prereg)
    check_f1_frozen(prereg, run)
    return eval_rule_values(prereg, run)


def freeze_values(prereg: Mapping[str, Any], stage: str) -> Dict[str, Any]:
    """``phase2_freeze``에 적을 값. ``tune``: 해시 셋, ``source_hashes``, ``tuning_plan_sha256``, ``plans.tune``(tune_a와 tune_b,
    두 전송 모두 63이 아니라 11 + 102 조각 정의), ``expect.tune``, ``status``. ``eval``: ``plans.eval``, ``expect.eval``, ``eval_run``,
    ``evaluation_plan_sha256``, ``status``(하네스, 소스, 팔 소스 해시는 조정 동결과 같아야 한다). 조정 동결은 회귀 기록이 PASS가 아니면
    거부하고(:func:`check_regress`) ``pilot_reports_sha256``도 적는다. 평가 동결은 파일럿 보고 해시와 12절 기록 칸을 대조한다
    (:func:`check_pilot_hash`, :func:`check_eval_records`). 사양의 규칙 칸(``f1.*``, ``arms.*``, ``downscale.result``)은
    :func:`freeze_rule_values`가 따로 만든다."""
    T = tune_mod()
    p2 = prereg.get("phase2_freeze") or {}
    now = Q3.code_hashes()
    plan = plan_for()
    if stage == "tune":
        check_pilots(prereg, plan)
        check_regress(prereg)
        layout = settings_layout(prereg, plan, tune_settings(plan))
        plans = plans_for(prereg, layout)
        expect = dict(expectations(prereg, layout, plans, now["arm_source_sha256"]), harness_sha256=now["harness_sha256"])
        fields = dict(now, source_hashes=dict(now), tuning_plan_sha256=T.PLAN_SHA256, status=FREEZE_STATUS["tune"],
                      pilot_reports_sha256=pilot_reports_hash(prereg),
                      plans={"tune": Q3.frozen_stage(layout, plans)}, expect={"tune": expect})
        Q3.refuse_nulls({"plans": fields["plans"], "expect": fields["expect"]})
        return fields
    bad = Q3.source_problems(prereg)
    if bad:
        raise QueueError("FAIL-FREEZE: " + "; ".join(bad) + " (the code changed after the tuning freeze)")
    if p2.get("futility_status") != "PASS":
        raise QueueError(f"FAIL-FUTILE or missing: phase2_freeze.futility_status is {p2.get('futility_status')!r}; the evaluation does not start")
    check_pilot_hash(prereg)                                             # 조정 동결 뒤에 파일럿 보고가 바뀌었으면 거부
    check_eval_records(prereg)
    run = eval_run_spec(prereg)
    check_f1_frozen(prereg, run)                                         # 동결된 F1 값과 다시 만든 값이 다르면 무거운 계산 전에 거부
    layout = eval_stage_layout(prereg, run)
    plans = plans_for(prereg, layout)
    expect = dict(expectations(prereg, layout, plans, now["arm_source_sha256"]), harness_sha256=now["harness_sha256"])
    frozen = dict(Q3.frozen_stage(layout, plans), map_sha256=dict(s4_prereg()["evaluation"]["maps"].get("sha256") or {}))
    fields = {"plans": dict(p2["plans"], eval=frozen), "expect": dict(p2["expect"], eval=expect), "eval_run": run,
              "evaluation_plan_sha256": eval_plan_hash(frozen, run), "status": FREEZE_STATUS["eval"]}
    Q3.refuse_nulls({"plans": fields["plans"], "expect": fields["expect"]})
    return fields


def cmd_freeze_values(a) -> int:
    path = Path(a.prereg or PREREG_PATH)
    prereg = load_prereg(path)
    p2 = prereg["phase2_freeze"]
    if a.stage not in ("tune", "eval"):
        raise QueueError("freeze-values takes --stage tune or eval")
    if a.write and a.stage == "tune" and (prereg.get("phase") != 0 or p2.get("plans")):
        raise QueueError("writing the tuning freeze needs phase 0 and no frozen plans")
    if a.write and a.stage == "eval" and (prereg.get("phase") != 1 or (p2.get("plans") or {}).get("eval")):
        raise QueueError("writing the evaluation freeze needs phase 1 and no frozen evaluation plan")
    seed_check = None
    if a.stage == "eval":
        seed_check = json.loads(json.dumps(check_seeds(prereg, seed_roots(a.seed_root), _exclude_current()), default=str))
        print("seed check:", json.dumps(seed_check))
    check_rules_commit(prereg)                                           # 두 동결 모두 규칙 커밋의 가린 해시와 대조한다(git을 못 읽어도 거부)
    if a.write and a.stage == "tune":
        filled = [p for p in F1_PATHS if not _unfilled(get_path(prereg, p))]
        if filled:
            raise QueueError(f"writing the tuning freeze needs unfilled f1 fields; already filled: {filled}")
    fields = freeze_values(prereg, a.stage)
    if seed_check is not None:
        fields["seed_check"] = seed_check                                # 평가 동결이 시드 검사 결과를 기록한다(사전등록 12절)
    rules = freeze_rule_values(prereg, a.stage, fields.get("eval_run"))
    if a.out:
        Path(a.out).write_text(json.dumps(dict(fields, rule_values=rules), ensure_ascii=False, indent=1, default=str),
                               encoding="utf-8")
    for k in ("harness_sha256", "source_sha256", "arm_source_sha256", "evaluation_plan_sha256", "tuning_plan_sha256"):
        if k in fields:
            print(f"{k}: {fields[k]}")
    frozen = fields["plans"][a.stage]
    print(f"plans.{a.stage}: {len(frozen['shards'])} shards (plan_id, plan_sha256 per shard); "
          f"expect.{a.stage}: {len(fields['expect'][a.stage]['by_condition'])} conditions")
    print(f"rule values ({len(rules)} masked paths): " + ", ".join(rules))
    if a.write:
        data, after = prepare_phase2(path, fields, phase=2 if a.stage == "eval" else 1, rule_values=rules)
        if a.stage == "eval":
            bad = judge_freeze_problems(after)
            if bad:
                raise QueueError("FAIL-FREEZE: the judge would refuse the frozen JSON; nothing is written: " + "; ".join(bad[:5]))
        path.write_bytes(data)
        print(f"written to {path}; commit it before run")
    return 0


def _unfilled(value: Any) -> bool:
    """규칙 칸이 아직 채워지지 않았다: null이거나 ``fill_before_freeze``로 시작하는 안내 문구."""
    return value is None or (isinstance(value, str) and value.startswith("fill_before_freeze"))


def judge_freeze_problems(after: Mapping[str, Any], s4p: Optional[Mapping[str, Any]] = None) -> List[str]:
    """동결 뒤 사양을 판정기(``g5_decide``)가 받아들이는지 미리 확인한다(판정기를 고치지 않고 부르기만 한다): 위상 2와 필수 필드에 null이
    없는지(``phase2_problems``), 평가 계획 해시를 판정기가 다시 계산한 값과 같은지(``plan_hash_problems``), 일정표가 평가 지도 x 시드를
    규칙대로 덮는지(``schedule_table_problems``), 비교 집합의 포함 여부가 S4 기록과 같은지(``comparison_set``), 무익 검사 Delta 값이
    모두 유한한 수인지."""
    g = g5_mod()
    s4p = s4p if s4p is not None else s4_prereg()
    maps, _sha = g.eval_maps(s4p)
    out = (list(g.phase2_problems(after)) + list(g.plan_hash_problems(after)) + list(g.schedule_table_problems(after, maps))
           + list(g.comparison_set(after, s4p)["problems"]))
    deltas = (after.get("phase2_freeze") or {}).get("futility_deltas")
    if not isinstance(deltas, Mapping) or not deltas:
        out.append("phase2_freeze.futility_deltas is not a non-empty table")
    else:
        bad = [k for k, v in deltas.items() if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)]
        out += [f"phase2_freeze.futility_deltas has non-finite or non-numeric values at {bad[:3]}"] if bad else []
    return out


def _exclude_current() -> List[Path]:
    v = os.environ.get("MA_SLAM_GEN3_OUT")
    return [Path(v).expanduser()] if v else []


# ------------------------------------------------------------------------------------------------ 단계 기록, 대기열 기대값
def stage_record_path(out: Path, stage: str) -> Path:
    return Path(out) / f"stage_{stage}.json"


def read_stage_record(out: Path, stage: str) -> Dict[str, Any]:
    p = stage_record_path(out, stage)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise QueueError(f"{p} unreadable ({exc}); run plan first")


def derived_layout(prereg: Mapping[str, Any], stage: str, rec: Mapping[str, Any]) -> Dict[str, Any]:
    """동결 계획에 없는 단계(파일럿, tune_c)의 조각 배치: 코드와 단계 기록에서 다시 만든다."""
    plan = plan_for(rec.get("ik_periods"), rec.get("ik_dp_max_units"))
    cur = {"method": "CUR", "candidate": "CUR", "transport": None, "stage": stage}
    if stage == "pilot_a":
        return settings_layout(prereg, plan, pilot_a_settings(plan), prefix="s5pa", conditions=TARGETS)
    if stage == "pilot_b":
        return settings_layout(prereg, plan, pilot_b_settings(plan, rec.get("measure", "initial")), prefix="s5pb",
                               n_maps=2, seeds=[0])
    if stage == "pilot_c":
        return settings_layout(prereg, plan, [cur], prefix="s5t")
    if stage == "pilot_d":
        return settings_layout(prereg, plan, [cur], prefix="s5pd", conditions=TARGETS, fault=rec["fault_s_f"])
    if stage == "tune_c":
        st = {"method": "IKB", "candidate": "IKB00", "transport": rec["transport"], "stage": "tune_c", "key": "IKB00"}
        return settings_layout(prereg, plan, [st], prefix="s5t", derived=rec["ikb_options"])
    raise QueueError(f"stage {stage!r} has no derived layout")


def derived_context(prereg: Mapping[str, Any], stage: str, rec: Mapping[str, Any]):
    layout = derived_layout(prereg, stage, rec)
    plans = plans_for(prereg, layout)
    return layout, plans, Q3.frozen_stage(layout, plans)


def is_heavy(q: Mapping[str, Any]) -> bool:
    """무거운 조각: DC rate1e4(F0와 F1). 사전등록 ``scale.estimate.heavy_shards``."""
    return q.get("arm") == HEAVY_ARM and q.get("cond") == HEAVY_CONDITION


def default_max_heavy(prereg: Mapping[str, Any]) -> int:
    return int(times_from(prereg)["max_heavy"])


def check_stage(prereg: Mapping[str, Any], stage: str) -> None:
    """동결 단계(tune_a, tune_b, eval)의 전제: 위상, 동결 값, 소스 해시, 평가 계획 해시(FAIL-FREEZE)."""
    p2 = prereg.get("phase2_freeze") or {}
    kind = "eval" if stage == "eval" else "tune"
    if stage == "eval" and prereg.get("phase") != 2:
        raise QueueError("FAIL-FREEZE: evaluation needs the phase-2 prereg (freeze-values --stage eval --write, then commit)")
    if stage != "eval" and prereg.get("phase") not in (1, 2):
        raise QueueError("FAIL-FREEZE: tuning needs prereg phase 1 (freeze-values --stage tune --write, then commit)")
    missing = [k for k in ("harness_sha256", "source_sha256", "arm_source_sha256") if not p2.get(k)]
    missing += [f"{k}.{kind}" for k in ("plans", "expect") if not (p2.get(k) or {}).get(kind)]
    if stage == "eval":
        missing += [k for k in ("eval_run", "evaluation_plan_sha256") if not p2.get(k)]
    if missing:
        raise QueueError(f"FAIL-FREEZE: phase2_freeze is missing {missing}")
    nulls = _T3.null_paths({"plans": p2["plans"], "expect": p2["expect"]})
    if nulls:
        raise QueueError(f"FAIL-FREEZE: null at {nulls[:5]} in the frozen plans or expectations")
    bad = Q3.source_problems(prereg)
    if bad:
        raise QueueError("FAIL-FREEZE: " + "; ".join(bad))
    if stage == "eval":
        got = eval_plan_hash(p2["plans"]["eval"], p2["eval_run"])
        if got != p2["evaluation_plan_sha256"]:
            raise QueueError(f"FAIL-FREEZE: the evaluation plan hash {got[:12]} differs from the frozen "
                             f"{str(p2['evaluation_plan_sha256'])[:12]}")


def queue_from(frozen: Mapping[str, Any], stage: str) -> List[Dict[str, Any]]:
    """동결 모양의 조각 목록에서 S3 대기열 항목(+ ``heavy``)."""
    by = {s["shard"]: s for s in frozen["shards"]}
    view = {"phase2_freeze": {"plans": {stage: dict(frozen)}}}
    return [dict(q, heavy=is_heavy(by[q["shard"]])) for q in Q3.expected_queue(view, stage)]


def expected_queue(prereg: Mapping[str, Any], stage: str, out: Optional[Path] = None,
                   transports: Optional[Mapping[str, str]] = None) -> List[Dict[str, Any]]:
    if stage in FROZEN_STAGES:
        check_stage(prereg, stage)
        frozen = prereg["phase2_freeze"]["plans"]["eval" if stage == "eval" else "tune"]
        shards = [q for q in frozen["shards"] if stage == "eval" or (q["stage"] == stage and (
            stage == "tune_a" or q["transport"] == (transports or {})[q["arm"]]))]
        return queue_from(dict(frozen, shards=shards), stage)
    rec = read_stage_record(out, stage)
    if rec.get("code_hashes") != Q3.code_hashes():
        raise QueueError(f"{stage}: the code changed since plan (harness, source or arm source hash differs); plan again")
    if stage == "tune_c":
        bad = Q3.source_problems(prereg)
        if bad:
            raise QueueError("FAIL-FREEZE: " + "; ".join(bad))
    return queue_from(derived_context(prereg, stage, rec)[2], stage)


def _check_out_stage(out: Path, stage: str) -> None:
    for name in (f"queue_{s}.json" for s in STAGES if s != stage):
        if (out / name).is_file():
            raise QueueError(f"{out} already holds {name}; use a separate MA_SLAM_GEN3_OUT per stage")


def limits_path(out: Path, stage: str) -> Path:
    return out / f"queue_{stage}_limits.json"


def check_max_heavy(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise QueueError(f"--max-heavy must be an integer >= 1, got {value!r}")
    return value


def write_limits(prereg: Mapping[str, Any], stage: str, out: Path, queue: Sequence[Mapping[str, Any]],
                 max_heavy: Optional[int] = None, *, run: bool = False) -> Dict[str, Any]:
    path = limits_path(out, stage)
    rec = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    limit = check_max_heavy(default_max_heavy(prereg) if max_heavy is None else max_heavy)
    rec.update(stage=stage, heavy_shards=sorted(q["shard"] for q in queue if q.get("heavy")), total_shards=len(queue),
               rule="shards of DC rate1e4 (F0 and F1) run at most max_heavy at a time; other shards keep the existing "
                    "concurrency; result rows and random seeds are not affected")
    rec["run_max_heavy" if run else "max_heavy"] = limit
    path.write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    return rec


#: 실행 중인 대기열의 무거운 조각 동시 실행 상한. ``cmd_run``이 정하고, ``None``이면 제한하지 않는다.
HEAVY: Dict[str, Optional[int]] = {"limit": None}


def heavy_running(running: Mapping[str, Any]) -> int:
    return sum(1 for r in running.values() if r[1].get("heavy"))


def launchable(q: Mapping[str, Any], pending: Sequence[Mapping[str, Any]], running: Mapping[str, Any],
               elapsed_h: float, deadline_h: float) -> Tuple[bool, Optional[str]]:
    """S4와 같다: 무거운 조각은 이미 도는 무거운 조각이 ``HEAVY["limit"]``개이면 시작하지 않고, 우선순위 2(IK-B)는 필수 조각이 모두
    끝난 뒤 시작한다. 마감 건너뛰기는 없다."""
    limit = HEAVY["limit"]
    if q.get("heavy") and limit is not None and heavy_running(running) >= limit:
        return False, None
    if q["priority"] >= 2 and (any(p["required"] for p in pending) or any(r[1]["required"] for r in running.values())):
        return False, None
    return True, None


# ------------------------------------------------------------------------------------------------ 조정 행 읽기와 선택
def tuning_episodes(prereg: Mapping[str, Any], plan: Mapping[str, Any], out_root: Any, stage: str,
                    transports: Optional[Mapping[str, str]] = None
                    ) -> Tuple[Dict[str, Dict[Tuple[str, str, int], Dict[str, Any]]], set, List[str]]:
    """조정 출력 폴더의 에피소드: ``{설정 키: {(조건, 지도, 시드): {map_id, seed, d95, censored, bapp25, bctrl25, bapp}}}``, 최종 실패
    설정 키, 문제 목록. 동결 대조는 S3 ``read_stage_rows``(조각마다 한 번 불러 어느 설정의 행인지 표시한다)와 조정 행 검사
    (``check_tune_row``), 행의 팔 식별자(``row_arm_id``)와 조각 기대 팔의 대조다. 대기열 종료 기록이 없거나 멈춤, 건너뜀이 있으면 문제다.

    행의 ``condition`` 칸은 실행기의 표시 이름(``정책|규칙|링크|전송``, ``eval_suite``)이라 계획의 조건 이름과 다르다. 행이 속한 조각
    조건은 행의 ``link_profile``과 프로필이 같은 조각 조건(정확히 하나)으로 정하고, 그 조건의 기대 팔과 행의 팔 식별자를 대조한다
    (S3, S4 조정 도구와 같은 연결. 2026-12-18 실제 tune_a 행에서 발견한 구현 오류 수정)."""
    T = tune_mod()
    T3, ts = T.s3(), T.tune_select()
    out_root = Path(out_root)
    refuse_sealed(out_root)
    p2 = prereg.get("phase2_freeze") or {}
    if stage in FROZEN_STAGES:
        frozen, expect = (p2.get("plans") or {}).get("tune"), (p2.get("expect") or {}).get("tune")
        if not frozen or not expect:
            return {}, set(), ["phase2_freeze.plans.tune or expect.tune is not frozen"]
        shards = [q for q in frozen["shards"] if q["stage"] == stage and (
            stage == "tune_a" or q["transport"] == (transports or {}).get(q["arm"]))]
        harness = p2.get("harness_sha256")
    else:
        rec = read_stage_record(out_root, stage)
        layout, plans, frozen = derived_context(prereg, stage, rec)
        now = Q3.code_hashes()
        expect = dict(expectations(prereg, layout, plans, now["arm_source_sha256"]), harness_sha256=now["harness_sha256"])
        shards, harness = frozen["shards"], now["harness_sha256"]
    problems: List[str] = []
    st_path = out_root / "queue_state.json"
    state = json.loads(st_path.read_text(encoding="utf-8")) if st_path.is_file() else {}
    if state.get("stage") != stage:
        problems.append(f"{out_root} is not a {stage} queue output (stage {state.get('stage')!r})")
    if state.get("stopped") or state.get("skipped"):
        problems.append(f"the {stage} queue was stopped or skipped shards; run it to the end")
    tagged: List[Tuple[Mapping[str, Any], Dict[str, Any]]] = []
    for q in shards:
        view = {"tuning": {"maps": {"ids": list(plan["maps"]["ids"])}},
                "phase2_freeze": {"plans": {"tune": {"maps": list(frozen["maps"]), "shards": [q]}},
                                  "s3_expect": {"tune": expect}, "harness_sha256": harness}}
        rows, _failed, probs = T3.read_stage_rows(out_root, view, "tune")
        problems += [p for p in probs if p not in problems]
        tagged += [(q, r) for r in rows]
    failed_shards = set(state.get("failed_final") or [])
    failed = {q["setting"] for q in shards if q["shard"] in failed_shards}
    tview = T.tuning_view(plan, prereg)
    prof_cond = {v["profile"]: c for c, v in prereg["conditions"].items()}
    source = p2.get("arm_source_sha256") or Q3.code_hashes()["arm_source_sha256"]
    custom = frozen["custom_conditions"]
    eps: Dict[str, Dict[Tuple[str, str, int], Dict[str, Any]]] = {}
    for q, row in tagged:
        bad = T3.check_tune_row(tview, row)
        cname = None
        if not bad:
            names = [c for c in q["conditions"] if custom[c]["profile"] == row.get("link_profile")]
            if len(names) == 1:
                cname = names[0]
            else:
                bad = (f"link profile {row.get('link_profile')!r} matches {len(names)} of the shard's conditions "
                       f"(row condition label {row.get('condition')!r})")
        if not bad:
            aid, bad = T3.row_arm_id(row, source)
            if not bad and aid != T3.expected_arm_id(custom[cname], source):
                bad = "row arm id differs from the shard's expected arm"
        ep = None
        if not bad:
            ep, bad = ts._episode_of(row, str(T3.dig(row, "gen2", "share", "policy")))
        bapp = T3.dig(row, "gen2", "transport", "app_bytes_generated")
        if not bad and (not ts.is_int(bapp) or int(bapp) < 0):
            bad = "gen2.transport.app_bytes_generated is not a non-negative integer"
        if bad:
            problems.append(f"{q['shard']} {row.get('map_id')}: {bad}")
            continue
        ep["bapp"] = int(bapp)
        k3 = (prof_cond[row["link_profile"]], ep["map_id"], ep["seed"])
        got = eps.setdefault(q["setting"], {})
        if k3 in got:
            problems.append(f"{q['shard']}: duplicate episode {k3}")
            continue
        got[k3] = ep
    keys = set(T.expected_keys(plan))
    for q in shards:
        if q["setting"] not in failed and set(eps.get(q["setting"], {})) != keys:
            problems.append(f"setting {q['setting']} has {len(eps.get(q['setting'], {}))} of {len(keys)} episodes and no failure record")
    return eps, failed, problems


def preselect(plan: Mapping[str, Any], eps: Mapping[str, Any], failed: Iterable[str]) -> Dict[str, Any]:
    """새 기준선 세 종의 전송 사전 선택(첫 설정 x 두 전송, S4 7.2절과 같은 식): ``{"methods": {방법: 표}, "transports": {방법: 전송}}``."""
    T = tune_mod()
    failed = set(failed)
    if "CUR" in failed or "CUR" not in eps:
        raise ValueError("a CUR episode failed twice or CUR rows are missing; the preselection cannot be computed")
    methods = {}
    for m in T.NEW_METHODS:
        first = plan["methods"][m]["candidates"][0]["name"]
        recs = {t: {"episodes": eps.get(f"{first}_{t}", {}), "failed": f"{first}_{t}" in failed} for t in T.TRANSPORTS}
        methods[m] = T.preselect_method(recs, eps["CUR"])
    return {"methods": methods, "transports": {m: v["transport"] for m, v in methods.items()}}


def preselect_from(prereg: Mapping[str, Any], tune_a: Any) -> Dict[str, Any]:
    plan = plan_for()
    eps, failed, problems = tuning_episodes(prereg, plan, tune_a, "tune_a")
    if problems:
        raise ValueError("; ".join(problems[:10]))
    out = preselect(plan, eps, failed)
    out["tune_a"] = str(tune_a)
    return out


def transports_of(prereg: Mapping[str, Any], out: Path, tune_a: Optional[str] = None) -> Dict[str, str]:
    """``tune_b``의 전송: tune_a 결과에서 다시 계산한다. ``plan``이 근거를 ``analysis/s5_preselect.json``에 남기고 ``run``은 다시 계산한 값이
    그 기록과 같은지 확인한다."""
    record = Path(out) / "analysis" / "s5_preselect.json"
    old = json.loads(record.read_text(encoding="utf-8")) if record.is_file() else None
    src = tune_a or (old or {}).get("tune_a")
    if not src:
        raise QueueError("tune_b needs --tune-a <tune_a output> (plan) before run")
    try:
        got = preselect_from(prereg, Path(src).expanduser())
    except ValueError as exc:
        raise QueueError(f"preselection refused: {exc}") from None
    if old is not None:
        if old["transports"] != got["transports"]:
            raise QueueError(f"the recorded preselection {record} differs from the recomputed one")
    else:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps(got, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return got["transports"]


def select_tuning(plan: Mapping[str, Any], eps: Mapping[str, Any], failed: Iterable[str]) -> Dict[str, Any]:
    """5.3절 선택: 새 기준선 세 종은 사전 선택한 전송의 18 설정에서 S3 5.5 선택식, P5는 3 설정에서 F-C 포함 선택식. 한 방법이라도
    실행 가능한 설정이 없으면 ``FAIL-INFEAS``(평가 시작 안 함)."""
    T = tune_mod()
    failed = set(failed)
    pre = preselect(plan, eps, failed)
    ref = eps["CUR"]
    res: Dict[str, Any] = {"status": "SELECTED", "preselection": pre["methods"], "transports": pre["transports"], "selected": {}}
    for m in T.NEW_METHODS:
        tr = pre["transports"][m]
        names = [c["name"] for c in plan["methods"][m]["candidates"]]
        res["selected"][m] = T.select_method({n: eps.get(f"{n}_{tr}", {}) for n in names}, names, ref,
                                             {n for n in names if f"{n}_{tr}" in failed})
    names = [c["name"] for c in plan["methods"]["P5"]["candidates"]]
    res["selected"]["P5"] = T.select_p5({n: eps.get(n, {}) for n in names}, names, ref, {n for n in names if n in failed})
    bad = [m for m in ("P5",) + tuple(T.NEW_METHODS) if res["selected"][m]["status"] != "SELECTED"]
    if bad:
        res.update(status="FAIL-INFEAS", reason=f"no feasible setting for {bad} (prereg infeasibility.mandatory)")
    return res


def selected_record(plan: Mapping[str, Any], res: Mapping[str, Any], source: str) -> Dict[str, Any]:
    """``phase2_freeze.selected``에 적는 값(null을 넣지 않는다). 평가 팔 값(``eval_arm_values``)이 읽는 모양이다."""
    T = tune_mod()
    rec: Dict[str, Any] = {"status": res["status"], "arm_source_sha256": source}
    if res["status"] != "SELECTED":
        rec["reason"] = res.get("reason", "")
        return rec
    options = lambda m, n: dict(next(c["options"] for c in plan["methods"][m]["candidates"] if c["name"] == n))    # noqa: E731
    p5 = res["selected"]["P5"]["chosen"]
    rec["P5"] = {"candidate": p5, "options": options("P5", p5), "beta": float(options("P5", p5)["budget_beta"])}
    for m in T.NEW_METHODS:
        ch = res["selected"][m]["chosen"]
        rec[m] = {"candidate": ch, "transport": res["transports"][m], "options": options(m, ch)}
    rec["IKB"] = {"transport": rec["IK"]["transport"],
                  "options": T.ikb_options(rec["IK"]["options"], rec["P5"]["beta"], plan["ik_dp_max_units"])}
    rec["ik_periods"], rec["ik_dp_max_units"] = list(plan["ik_periods"]), int(plan["ik_dp_max_units"])
    return rec


def cmd_select(a) -> int:
    T = tune_mod()
    path = Path(a.prereg or PREREG_PATH)
    prereg = load_prereg(path)
    plan = plan_for()
    p2 = prereg.get("phase2_freeze") or {}
    bad = Q3.source_problems(prereg)
    if bad:
        raise QueueError("FAIL-FREEZE: " + "; ".join(bad))
    eps_a, failed_a, pa = tuning_episodes(prereg, plan, a.tune_a, "tune_a")
    transports = preselect(plan, eps_a, failed_a)["transports"] if not pa else None
    eps_b, failed_b, pb = (tuning_episodes(prereg, plan, a.tune_b, "tune_b", transports) if transports else ({}, set(), []))
    eps_c, failed_c, pc = tuning_episodes(prereg, plan, a.tune_c, "tune_c") if a.tune_c else ({}, set(), [])
    problems = pa + pb + pc
    out = Path(a.out_dir) if a.out_dir else _out()
    refuse_sealed(out)
    if problems:
        res: Dict[str, Any] = {"status": "INVALID", "problems": problems}
    else:
        res = select_tuning(plan, {**eps_a, **eps_b, **eps_c}, failed_a | failed_b | failed_c)
        if res["status"] == "SELECTED":
            rec = selected_record(plan, res, p2["arm_source_sha256"])
            res["record"] = rec
            if a.tune_c:
                got = read_stage_record(Path(a.tune_c), "tune_c")["ikb_options"]
                if got != rec["IKB"]["options"]:
                    raise QueueError("the tune_c IK-B options differ from the options derived from the selection")
                keys = T.expected_keys(plan)
                res["ikb_state"] = T.s3().feasibility(eps_c.get("IKB00", {}), keys, "IKB00" in failed_c)
    (out / "analysis").mkdir(parents=True, exist_ok=True)
    (out / "analysis" / "s5_selection.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    if res["status"] == "SELECTED":
        (out / "analysis" / "s5_selection.md").write_text(T.report_markdown(res), encoding="utf-8")
    print(f"selection {res['status']}: {res.get('reason') or res.get('problems', [''])[:3]}")
    if a.write:
        if res["status"] == "INVALID":
            raise QueueError("selection INVALID; nothing is written")
        if p2.get("selected") is not None or prereg.get("phase") != 1:
            raise QueueError("phase2_freeze.selected is already written or the prereg is not in phase 1")
        write_phase2(path, {"selected": res.get("record") or selected_record(plan, res, p2["arm_source_sha256"])})
        print(f"written phase2_freeze.selected to {path}; commit it")
    return 0 if res["status"] == "SELECTED" else 1


# ------------------------------------------------------------------------------------------------ 무익 검사 입력
def s4_side(s4p: Mapping[str, Any], tune_a: Any, tune_b: Any) -> Tuple[Dict[Any, Any], Dict[str, Dict[Any, Any]]]:
    """S4 조정 행(``tune_a``의 CUR와 ``tune_b``의 기존 방법 선택 설정)에서 CUR 에피소드와 S4가 SELECTED한 기존 방법의 에피소드(키
    ``(조건, 지도, 시드)``). 읽기는 S4 도구(``read_rows``, ``collect``)를 쓰고 동결 대조를 한다."""
    T4 = tune_mod().s4()
    lit = s4_literature(s4p)
    transports = {a: lit[a]["transport"] for a in T4.LITERATURE if a in lit}
    rows_a, _fa, pa = T4.read_rows(s4p, Path(tune_a), "tune_a")
    rows_b, _fb, pb = T4.read_rows(s4p, Path(tune_b), "tune_b", transports)
    if pa + pb:
        raise QueueError("S4 tuning rows refused: " + "; ".join((pa + pb)[:5]))
    eps, errors = T4.collect(rows_a + rows_b, s4p, T4.tuning_settings(s4p), s4p["phase2_freeze"]["arm_source_sha256"])
    if errors:
        raise QueueError("S4 tuning rows invalid: " + "; ".join(errors[:5]))
    by_arm = {a: eps[lit[a]["candidate"]] for a in T4.LITERATURE if (lit.get(a) or {}).get("status") == "SELECTED"}
    return eps["CUR"], by_arm


def futility_inputs(plan: Mapping[str, Any], eps: Mapping[str, Any], sel: Mapping[str, Any]
                    ) -> Tuple[Dict[str, Dict[Any, Any]], Dict[Any, Any]]:
    """S5 조정 에피소드에서 선택한 설정의 에피소드: P5, KF, KT, IK(선택 설정)와 H37, 그리고 S5 CUR 기준(파일럿 (c) 행)."""
    out = {"P5": eps[sel["P5"]["candidate"]], "H37": eps["H37"]}
    for m in tune_mod().NEW_METHODS:
        out[m] = eps[f"{sel[m]['candidate']}_{sel[m]['transport']}"]
    return out, eps["CUR"]


def futility_sets(g, mine: Mapping[str, Any], s4_eps: Mapping[str, Any]) -> Tuple[Dict[str, Any], List[str], List[str]]:
    """판정기 ``g``(g5_decide)에 넘길 팔별 에피소드, 포함된 기준선 목록, 기대하는 포함 목록. 포함 목록은 비교 집합 순서(``S_ORDER``)다:
    S5 쪽 KF, KT, IK와 S4 조정에서 SELECTED한 MB, MO, (DC, SH). 기대 목록은 필수 MB, MO, KF, KT, IK와 S4가 SELECTED한 선택 팔이다."""
    episodes = dict(mine, **s4_eps)
    included = [x for x in g.S_ORDER if x in episodes and x not in ("P5", "H37")]
    expected = [x for x in g.S_ORDER if x in ("MB", "MO", "KF", "KT", "IK") or x in s4_eps]
    return episodes, included, expected


def cmd_futility(a) -> int:
    """무익 검사 두 규칙의 입력을 만들어 판정기 ``g5_decide.futility_check``를 부른다(판정기를 고치지 않는다). 읽는 것은 조정 행뿐이다."""
    path = Path(a.prereg or PREREG_PATH)
    prereg = load_prereg(path)
    plan = plan_for()
    p2 = prereg.get("phase2_freeze") or {}
    sel = p2.get("selected") or {}
    if sel.get("status") != "SELECTED":
        raise QueueError("phase2_freeze.selected must be SELECTED before the futility check (select --write)")
    s4p = s4_prereg()
    tb = Path(a.s4_tune_b)
    ta = a.s4_tune_a
    if not ta:
        pre = tb / "analysis" / "s4_preselect.json"
        ta = json.loads(pre.read_text(encoding="utf-8")).get("tune_a") if pre.is_file() else None
    if not ta:
        raise QueueError("--s4-tune-a is needed (no analysis/s4_preselect.json in the S4 tune_b output)")
    eps_a, failed_a, pa = tuning_episodes(prereg, plan, a.tune_a, "tune_a")
    transports = {m: sel[m]["transport"] for m in tune_mod().NEW_METHODS}
    eps_b, failed_b, pb = tuning_episodes(prereg, plan, a.tune_b, "tune_b", transports)
    if pa + pb:
        raise QueueError("S5 tuning rows refused: " + "; ".join((pa + pb)[:5]))
    mine, cur_s5 = futility_inputs(plan, {**eps_a, **eps_b}, sel)
    cur_s4, s4_eps = s4_side(s4p, ta, tb)
    g = g5_mod()
    episodes, included, expected = futility_sets(g, mine, s4_eps)
    res = g.futility_check(episodes, cur_s5, cur_s4, included, expected_included=expected)
    res["included"] = included
    out = Path(a.out_dir) if a.out_dir else _out()
    (out / "analysis").mkdir(parents=True, exist_ok=True)
    (out / "analysis" / "s5_futility.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print(f"futility {res['status']}: {res.get('problems', [])[:3]}")
    if a.write:
        if prereg.get("phase") != 1:
            raise QueueError("the futility result is written only at phase 1 (after the tuning freeze, before the evaluation freeze)")
        if p2.get("futility_status") is not None or p2.get("futility_deltas") is not None:
            raise QueueError("phase2_freeze.futility_status or futility_deltas is already written")
        if res["status"] == "FAIL-DATA":                              # CUR 식별 불일치나 입력 결손: 판정기가 읽는 중단 상태로 기록한다
            fields = {"futility_status": "FAIL-DATA", "futility_problems": [str(x) for x in res.get("problems", [])][:20]}
        else:
            fields = {"futility_deltas": res["futility_deltas"], "futility_status": res["status"]}
        write_phase2(path, fields)
        print(f"written {', '.join(fields)} to {path}; commit it")
    return 0 if res["status"] == "PASS" else 1


def cmd_regress(a) -> int:
    """``regress_gen39.py --compare``의 요약 JSON(``regress_summary.json``, 폴더를 주면 그 안의 파일)에서 ``phase2_freeze.regress``를 만들어
    출력한다. ``--write``는 위상 0에서 한 번만 쓴다(조정 동결 전 회귀가 PASS여야 한다는 사전등록 8.6절). 판정기는 ``state``가 FAIL-REGRESS인
    기록을 중단 상태로 읽는다."""
    path = Path(a.prereg or PREREG_PATH)
    prereg = load_prereg(path)
    src = Path(a.compare)
    src = src / "regress_summary.json" if src.is_dir() else src
    raw = src.read_bytes()
    rec = regress_record(json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest())
    print(json.dumps(rec, ensure_ascii=False, indent=1))
    if a.write:
        if prereg.get("phase") != 0 or (prereg.get("phase2_freeze") or {}).get("regress") is not None:
            raise QueueError("phase2_freeze.regress is written only at phase 0 and only once")
        write_phase2(path, {"regress": rec})
        print(f"written phase2_freeze.regress ({rec['state']}) to {path}; commit it")
    return 0 if rec["state"] == "PASS" else 1


# ------------------------------------------------------------------------------------------------ 파일럿 보고, CUR 재사용
def unit_rows(out: Path, q: Mapping[str, Any]) -> Tuple[List[Dict[str, Any]], bytes]:
    """조각의 끝난 단위 행(단위 이름 순서로 이은 원 바이트와 파싱한 행). 하나라도 없으면 ``QueueError``."""
    d = Path(out) / q["shard"] / "results" / "units"
    data = b""
    for u in sorted(q["units"]):
        p = d / f"{u}.jsonl"
        if not p.is_file():
            raise QueueError(f"{q['shard']}: unit {u} has no finished rows in {d}")
        data += p.read_bytes()
    return [json.loads(ln) for ln in data.decode("utf-8").splitlines() if ln.strip()], data


def pilot_b_measurements(prereg: Mapping[str, Any], out: Path) -> Tuple[List[Dict[str, Any]], bytes]:
    """파일럿 (b) 측정 항목: 행의 ``wall_seconds``(T_ep)와 자식이 쓴 풀이 시간 기록(``measure/<단위>.json``)을 에피소드 순서로 맞춘다."""
    rec = read_stage_record(out, "pilot_b")
    _layout, _plans, frozen = derived_context(prereg, "pilot_b", rec)
    out_m: List[Dict[str, Any]] = []
    blob = b""
    for q in frozen["shards"]:
        for u in sorted(q["units"]):
            rows, data = unit_rows(out, dict(q, units={u: q["units"][u]}))
            blob += data
            side = json.loads((Path(out) / "measure" / f"{u}.json").read_text(encoding="utf-8"))["episodes"]
            if len(side) != len(rows):
                raise QueueError(f"{q['shard']}/{u}: {len(rows)} rows but {len(side)} measured policies (FAIL-DATA)")
            for k, (row, s) in enumerate(zip(rows, side)):
                gs = (row.get("gen2") or {}).get("share") or {}
                n_ik = gs.get("ik_solves")                    # IK가 아니면 열이 없고 풀이 기록도 비어야 한다
                if len(s["W"]) != (int(n_ik) if n_ik is not None else 0):
                    raise QueueError(f"{q['shard']}/{u}: episode {k} has {len(s['W'])} logged solves but the row reports "
                                     f"ik_solves={n_ik} (FAIL-DATA)")
                out_m.append({"setting": q["label"], "condition": row["link_profile"], "T_ep": float(row["wall_seconds"]),
                              "T_solve": float(s["T_solve"]), "W": list(s["W"]), "ik_solves": gs.get("ik_solves"),
                              "ik_all_fit_solves": gs.get("ik_all_fit_solves"),
                              "ik_zero_capacity_solves": gs.get("ik_zero_capacity_solves")})
    return out_m, blob


def pilot_report(prereg: Mapping[str, Any], pilot: str, out: Path, merge: Sequence[Path] = ()) -> Dict[str, Any]:
    """파일럿 보고(허용 열만 읽는 ``benchmark_s5_tune``의 보고 함수 사용). 원 행 파일의 SHA-256은 단위 행 파일을 이름 순서로 이은 바이트의
    SHA-256이다(``rows_sha256``)."""
    T = tune_mod()
    stage = f"pilot_{pilot}"
    rec = read_stage_record(out, stage)
    layout, plans, frozen = derived_context(prereg, stage, rec)
    if pilot == "b":
        meas, blob = pilot_b_measurements(prereg, out)
        merged: Dict[str, List[Dict[str, Any]]] = {}
        for src in list(merge) + [out]:                                   # 뒤의 폴더가 같은 설정을 덮어쓴다
            m, _b = (meas, blob) if Path(src) == Path(out) else pilot_b_measurements(prereg, Path(src))
            for lab in {x["setting"] for x in m}:
                merged[lab] = [x for x in m if x["setting"] == lab]
        allm = [x for v in merged.values() for x in v]
        tables = T.ik_time_tables(allm)
        decision = T.ik_period_rule(tables["r"], tables["max_w"], rec["measure"])
        final = decision["action"] in ("keep", "keep_lowered_cap", "keep_period_2", "recompute_evaluation_time")
        by_period: Dict[str, float] = {}
        for lab, v in merged.items():
            if lab.startswith("c1.0_p"):
                by_period[lab.split("_p")[1]] = statistics.fmean(x["T_ep"] for x in v)
        return {"pilot": "b", "measure": rec["measure"], "tables": tables, "decision": decision,
                "effective": ({"ik_periods": list(rec["ik_periods"]), "ik_dp_max_units": int(rec["ik_dp_max_units"])}
                              if final else None),
                "ik_s_by_period": by_period, "rows_sha256": hashlib.sha256(blob).hexdigest()}
    shard_data = [(q, *unit_rows(out, q)) for q in frozen["shards"]]
    sha = hashlib.sha256(b"".join(d for _q, _r, d in shard_data)).hexdigest()
    if pilot == "a":
        records = [{"setting": q["candidate"], "transport": q["transport"], "condition": r["link_profile"], "row": r}
                   for q, rows, _d in shard_data for r in rows]
        table = T.r_entry_table(records, sha)
        return {"pilot": "a", "table": table, "rule": T.r_entry_rule(table), "rows_sha256": sha}
    rows = [r for _q, rs, _d in shard_data for r in rs]
    if pilot == "c":
        return dict(T.cur_pilot_report(rows, sha), cur_units=sorted(frozen["shards"][0]["units"]))
    return T.f1_cur_pilot_report(rows, T.s_f_table(rec["report_c"]), sha)


def cmd_report(a) -> int:
    """파일럿 보고를 계산해 출력하고, ``--write``면 ``phase2_freeze.pilot_reports.<파일럿>``에 쓴다. 쓰기는 위상 0(조정 동결 전)에서만
    하고 ``--replace``도 마찬가지다(파일럿은 동결 전 단계이고, 조정 동결이 보고 해시를 적는다)."""
    path = Path(a.prereg or PREREG_PATH)
    prereg = load_prereg(path)
    if a.write and prereg.get("phase") != 0:
        raise QueueError(f"FAIL-FREEZE: pilot reports are written only at phase 0 (before the tuning freeze), not at phase "
                         f"{prereg.get('phase')!r}; nothing is written")
    rep = pilot_report(prereg, a.pilot, _out(), [Path(m) for m in (a.merge or [])])
    print(json.dumps(rep, ensure_ascii=False, indent=1, default=str))
    if a.write:
        reps = dict((prereg["phase2_freeze"].get("pilot_reports") or {}))
        if a.pilot in reps and not a.replace:
            raise QueueError(f"pilot_reports.{a.pilot} is already written (use --replace for a re-measurement of pilot b)")
        reps[a.pilot] = rep
        write_phase2(path, {"pilot_reports": reps})
        print(f"written phase2_freeze.pilot_reports.{a.pilot} to {path}; commit it")
    return 0


def cmd_import_cur(a) -> int:
    """파일럿 (c)의 CUR 84 에피소드를 조정(tune_a)의 CUR 기준 행으로 재사용한다: 행 파일 SHA-256, 조정 행 검사, 키 집합, 팔을 확인하고
    (``reuse_cur_pilot_rows``) 단위 파일과 계획 파일을 이 출력 폴더로 복사한다. 하나라도 어긋나면 복사하지 않는다(본 실행이 CUR를 다시 돈다)."""
    from sim2d_gen3.nbtools import benchmark as nbb
    T = tune_mod()
    prereg = load_prereg(a.prereg)
    p2 = prereg.get("phase2_freeze") or {}
    out, src = _out(), Path(a.from_dir).expanduser()
    refuse_sealed(src)
    report = (p2.get("pilot_reports") or {}).get("c")
    if not report:
        raise QueueError("phase2_freeze.pilot_reports.c is missing")
    plan = plan_for()
    _l, _p, frozen_c = derived_context(prereg, "pilot_c", {})
    qc = frozen_c["shards"][0]
    frozen_t = next((q for q in (p2.get("plans") or {}).get("tune", {}).get("shards", []) if q["shard"] == qc["shard"]), None)
    if frozen_t is None or frozen_t["plan_id"] != qc["plan_id"] or frozen_t["plan_sha256"] != qc["plan_sha256"]:
        raise QueueError("the CUR plan differs from the frozen tune_a CUR plan (code changed after the pilot); run CUR in tune_a")
    rows, data = unit_rows(src, qc)
    reuse = T.reuse_cur_pilot_rows(report, data, plan, p2.get("arm_source_sha256"))
    if not reuse["reusable"]:
        raise QueueError("the pilot (c) rows are not reusable (84 extra episodes would run): " + "; ".join(reuse["problems"][:5]))
    sd, dd = src / qc["shard"] / "results" / "units", out / qc["shard"] / "results" / "units"
    dd.mkdir(parents=True, exist_ok=True)
    for u in sorted(qc["units"]):
        meta = json.loads((sd / f"{u}.meta.json").read_text(encoding="utf-8"))
        if meta.get("plan_id") != qc["plan_id"] or meta.get("harness_sha256") != p2.get("harness_sha256"):
            raise QueueError(f"{u}: unit meta plan id or harness hash differs from the freeze")
    for u in sorted(qc["units"]):
        for suffix in (".jsonl", ".meta.json"):
            shutil.copyfile(sd / f"{u}{suffix}", dd / f"{u}{suffix}")
    nbb.write_plan(make_plan(prereg, frozen_to_layout(frozen_c), qc), out / qc["shard"])
    errs = Q3.plan_file_problems(frozen_t, out / qc["shard"] / "plans" / f"{qc['plan_id']}.json")
    if errs:
        raise QueueError("; ".join(errs))
    Q3._s1("event")(out, "import_cur", source=str(src), rows=len(rows), rows_sha256=report["rows_sha256"])
    print(f"imported {len(qc['units'])} CUR units ({len(rows)} rows, sha256 {report['rows_sha256'][:12]}) into {out}")
    return 0


def frozen_to_layout(frozen: Mapping[str, Any]) -> Dict[str, Any]:
    """동결 모양에서 ``Q3.shard_spec``이 읽는 배치로(``custom_conditions`` -> ``custom``)."""
    return {"split": frozen["split"], "maps": list(frozen["maps"]), "max_maps": len(frozen["maps"]),
            "custom": frozen["custom_conditions"], "condition_arm": frozen["condition_arm"], "shards": frozen["shards"]}


# ------------------------------------------------------------------------------------------------ 계획 파일과 대기열 실행
def make_stage_record(prereg: Mapping[str, Any], stage: str, a) -> Dict[str, Any]:
    """파생 단계(파일럿, tune_c)의 입력 기록(``stage_<단계>.json``). 계획과 대기열은 이 기록과 코드에서 다시 만든다."""
    T = tune_mod()
    p2 = prereg.get("phase2_freeze") or {}
    rec: Dict[str, Any] = {"stage": stage, "code_hashes": Q3.code_hashes()}
    if stage == "pilot_b":
        measure = getattr(a, "measure", None) or "initial"
        if measure not in ("initial", "after_cap", "after_period2"):
            raise QueueError(f"--measure must be initial, after_cap or after_period2, got {measure!r}")
        periods = [int(x) for x in (getattr(a, "ik_periods", None) or "5,1").split(",")]
        dp = int(getattr(a, "ik_dp", None) or T.IK_DP_MAX_UNITS)
        rec.update(measure=measure, ik_periods=periods, ik_dp_max_units=dp)
    elif stage == "pilot_d":
        src = getattr(a, "report_c", None)
        rep = json.loads(Path(src).read_text(encoding="utf-8")) if src else (p2.get("pilot_reports") or {}).get("c")
        if not rep:
            raise QueueError("pilot (d) needs the pilot (c) report (--report-c FILE or phase2_freeze.pilot_reports.c)")
        rec.update(fault_s_f=fault_text(rep), report_c={k: rep.get(k) for k in ("rule", "s_f", "s_f_per_condition", "rows_sha256")})
    elif stage == "tune_c":
        plan = plan_for()
        eps_a, fa, pa = tuning_episodes(prereg, plan, a.tune_a, "tune_a")
        pre = preselect(plan, eps_a, fa) if not pa else None
        eps_b, fb, pb = tuning_episodes(prereg, plan, a.tune_b, "tune_b", pre["transports"]) if pre else ({}, set(), [])
        if pa + pb:
            raise QueueError("tune_c needs complete tune_a and tune_b rows: " + "; ".join((pa + pb)[:5]))
        res = select_tuning(plan, {**eps_a, **eps_b}, fa | fb)
        if res["status"] != "SELECTED":
            raise QueueError(f"IK-B cannot be derived: selection {res['status']} {res.get('reason', '')}")
        sel = selected_record(plan, res, "-")
        rec.update(transport=sel["IKB"]["transport"], ikb_options=sel["IKB"]["options"], ik=sel["IK"]["candidate"],
                   p5=sel["P5"]["candidate"], tune_a=str(a.tune_a), tune_b=str(a.tune_b))
    return rec


def plan_shards(prereg: Mapping[str, Any], stage: str, out: Path, a) -> List[Dict[str, Any]]:
    from sim2d_gen3.nbtools import benchmark as nbb, common as nbc
    limit = check_max_heavy(default_max_heavy(prereg) if getattr(a, "max_heavy", None) is None else a.max_heavy)
    _check_out_stage(out, stage)
    if stage in FROZEN_STAGES:
        transports = transports_of(prereg, out, getattr(a, "tune_a", None)) if stage == "tune_b" else None
        queue = expected_queue(prereg, stage, out, transports)             # check_stage가 동결 값과 평가 계획 해시를 확인한다
        if stage == "eval":
            check_seeds(prereg, seed_roots(getattr(a, "seed_root", None)), [out])
            layout = eval_stage_layout(prereg, prereg["phase2_freeze"]["eval_run"])
        else:
            layout = settings_layout(prereg, plan_for(), tune_settings(plan_for()))
            layout = dict(layout, shards=[s for s in layout["shards"] if s["stage"] == stage and (
                stage == "tune_a" or s["transport"] == transports[s["arm"]])])
        frozen = {q["shard"]: q for q in prereg["phase2_freeze"]["plans"]["eval" if stage == "eval" else "tune"]["shards"]}
        plans = plans_for(prereg, layout)
        if sorted(sh["shard"] for sh, _ in plans) != sorted(q["shard"] for q in queue):
            raise QueueError("FAIL-FREEZE: the shard set differs from the freeze")
    else:
        rec = make_stage_record(prereg, stage, a)
        out.mkdir(parents=True, exist_ok=True)
        stage_record_path(out, stage).write_text(json.dumps(rec, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
        layout, plans, fs = derived_context(prereg, stage, rec)
        frozen = {q["shard"]: q for q in fs["shards"]}
        queue = expected_queue(prereg, stage, out)
    for sh, plan in plans:
        q = frozen[sh["shard"]]
        units = {u["unit_id"]: {"condition": u["condition"], "model": u["model"], "seed": int(u["seed"])} for u in plan["units"]}
        if plan["plan_id"] != q["plan_id"] or Q3._s1("plan_digest")(plan) != q["plan_sha256"] or units != q["units"]:
            raise QueueError(f"FAIL-FREEZE: {sh['shard']}: the new plan differs from the frozen plan (code or maps)")
        path = nbb.write_plan(plan, nbc.output_dir(sh["shard"], root=ROOT))
        errs = Q3.plan_file_problems(q, path)
        if errs:
            raise QueueError("; ".join(errs))
    (out / f"queue_{stage}.json").write_text(json.dumps(queue, ensure_ascii=False, indent=1), encoding="utf-8")
    write_limits(prereg, stage, out, queue, limit)
    return queue


def verify_queue(prereg: Mapping[str, Any], stage: str, out: Path) -> List[Dict[str, Any]]:
    refuse_sealed(out)
    _check_out_stage(out, stage)
    transports = transports_of(prereg, out) if stage == "tune_b" else None
    want = expected_queue(prereg, stage, out, transports)
    try:
        got = json.loads((out / f"queue_{stage}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise QueueError(f"queue_{stage}.json unreadable ({exc}); run plan first")
    if got != want:
        raise QueueError(f"queue_{stage}.json differs from the frozen queue; run plan again")
    refuse_sealed(*[q["plan"] for q in want])
    errs = [e for q in want for e in Q3.plan_file_problems(q, Path(q["plan"]))]
    if errs:
        raise QueueError("FAIL-FREEZE: " + "; ".join(errs[:10]))
    if stage == "eval":
        check_seeds(prereg, seed_roots(), [out])
    return want


Q3.verify_queue = verify_queue
Q3.launchable = launchable


def cmd_plan_stage(a) -> int:
    prereg = load_prereg(a.prereg)
    if a.dry_run:
        plan = plan_for()
        if a.stage == "eval":
            print(json.dumps(_legacy_plan(prereg, a), ensure_ascii=False, indent=1))
            return 0
        if a.stage in ("tune_a", "tune_b"):
            layout = settings_layout(prereg, plan, tune_settings(plan, (a.stage,)))
            if a.stage == "tune_b":
                layout["shards"] = [s for s in layout["shards"] if s["transport"] == "T1"]    # 전송 하나가 실행된다(셈용 자리표시)
        else:
            layout = derived_layout(prereg, a.stage, {"measure": "initial", "fault_s_f": "20", "transport": "T1",
                                                      "ikb_options": plan["methods"]["IKB"].get("fixed_options") or {}})
        if not a.no_build:
            plans_for(prereg, layout)
        print(json.dumps(stage_counts(layout), ensure_ascii=False, indent=1))
        return 0
    out = _out()
    out.mkdir(parents=True, exist_ok=True)
    queue = plan_shards(prereg, a.stage, out, a)
    heavy = sum(1 for q in queue if q.get("heavy"))
    Q3._s1("event")(out, "plan", stage=a.stage, shards=len(queue), heavy_shards=heavy)
    print(f"{len(queue)} {a.stage} shards planned ({heavy} heavy); plan ids, units and contents equal the freeze or the stage record")
    return 0


def child_extra(stage: str, out: Path) -> List[str]:
    return ["--measure", str(Path(out) / "measure")] if stage == "pilot_b" else []


def cmd_run(a) -> int:
    out = _out()
    a.prereg = a.prereg or str(PREREG_PATH)
    prereg = load_prereg(a.prereg)
    max_heavy = check_max_heavy(default_max_heavy(prereg) if getattr(a, "max_heavy", None) is None else a.max_heavy)
    queue = verify_queue(prereg, a.stage, out)           # 기록 전에 대기열이 동결과 같은지 확인한다(실행기가 다시 확인한다)
    write_limits(prereg, a.stage, out, queue, max_heavy, run=True)
    Q3._s1("event")(out, "heavy_limit", stage=a.stage, max_heavy=max_heavy, heavy_shards=sum(1 for q in queue if q.get("heavy")))
    HEAVY["limit"] = max_heavy
    CHILD["extra"] = child_extra(a.stage, out)
    try:
        return Q3.cmd_run(a)
    finally:
        HEAVY["limit"] = None
        CHILD["extra"] = []


# ------------------------------------------------------------------------------------------------ 자식 프로세스(조각 하나의 계획 실행)
def install_measure(rb, measure_dir: Path) -> None:
    """파일럿 (b): 정책 생성을 가로채 ``solve_log``를 켜고, 단위가 끝나면 에피소드별 풀이 시간 합과 용량 단위 ``W`` 목록을
    ``<measure_dir>/<단위>.json``에 쓴다(행은 건드리지 않는다).

    에피소드마다 기록하는 정책은 ``Gen3Env.reset``이 끝난 뒤의 ``env._gen3_share``(그 에피소드가 실제로 쓰는 정책) 하나다.
    ``Gen3Env`` 생성자도 ``_gen3_reset_state``를 두 번 불러 정책을 만들므로, 생성된 정책을 모두 세면 에피소드당 셋이 쌓인다
    (2026-12-16 첫 파일럿 (b) 실행에서 2 에피소드에 6개, FAIL-DATA). 행의 ``ik_solves``와 풀이 기록 길이는
    :func:`pilot_b_measurements`가 대조한다."""
    import sim2d_gen3.env as genv
    state: Dict[str, Any] = {"policies": [], "uid": None}
    orig_make, orig_reset = genv.make_policy, genv.Gen3Env.reset

    def make(name, n, **opts):
        pol = orig_make(name, n, **opts)
        if hasattr(pol, "solve_log"):
            pol.solve_log = []
        return pol

    def reset(self, *args, **kwargs):
        res = orig_reset(self, *args, **kwargs)
        state["policies"].append(self._gen3_share)
        return res
    genv.make_policy = make
    genv.Gen3Env.reset = reset
    h = rb.load_harness()
    orig_run, orig_args = h.run, rb.unit_args

    def unit_args(h_, plan, unit, out):
        state.update(policies=[], uid=unit["unit_id"])
        return orig_args(h_, plan, unit, out)

    def run(args):
        res = orig_run(args)
        eps = []
        for pol in state["policies"]:
            log = list(getattr(pol, "solve_log", None) or [])
            eps.append({"T_solve": float(sum(s for s, _w in log)), "W": [int(w) for _s, w in log]})
        Path(measure_dir).mkdir(parents=True, exist_ok=True)
        (Path(measure_dir) / f"{state['uid']}.json").write_text(json.dumps({"unit_id": state["uid"], "episodes": eps}), encoding="utf-8")
        return res
    rb.unit_args, h.run = unit_args, run


def child_main(plan_path: Any, measure: Optional[Any] = None) -> int:
    """대기열이 조각마다 띄우는 자식: ``run_benchmark.run_plan``을 그대로 부르되 F1 계획의 인자를 더한다(``--measure``가 있으면 풀이 시간 측정)."""
    rb = Q3.runner()
    rb.unit_args = f1_unit_args(rb.unit_args)
    if measure:
        install_measure(rb, Path(measure))
    return rb.run_plan(Path(plan_path))


# ------------------------------------------------------------------------------------------------ CLI
def _legacy_plan(prereg: Mapping[str, Any], a) -> Dict[str, Any]:
    include = [x for x in (a.include or "").split(",") if x]
    ik_s = a.ik_s
    decision = downscale(prereg, include, ik_s=ik_s)
    layout = eval_layout(prereg, decision["arms"], decision["policies"], ik_s=ik_s)
    out = {"downscale": decision, "layout": counts(layout)}
    if a.check_seeds:
        out["seed_check"] = check_seeds(prereg, seed_roots(a.seed_root))
    return out


def cmd_plan(a) -> int:
    if getattr(a, "stage", None):
        return cmd_plan_stage(a)
    print(json.dumps(_legacy_plan(load_prereg(a.prereg), a), ensure_ascii=False, indent=1))
    if not a.json:
        print("dry run: no queue is written (use --stage to plan a stage)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="S5 queue tool (pilots, tuning, evaluation; fidelity spec 6.4, prereg 6 to 8)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="without --stage: the evaluation time estimate and automatic downscale (dry run)")
    p.add_argument("--stage", choices=STAGES, default=None)
    p.add_argument("--prereg", default=None)
    p.add_argument("--include", default="", help="comma list of the S4-selected optional literature arms (DC, SH)")
    p.add_argument("--ik-s", type=float, default=None, help="IK and IK-B episode seconds from pilot (b); default is the base time")
    p.add_argument("--check-seeds", action="store_true", help="also run the used-seed check (reads only (split, seed) keys)")
    p.add_argument("--seed-root", action="append", help="extra output tree for the seed check (repeatable)")
    p.add_argument("--json", action="store_true", help="print only the JSON")
    p.add_argument("--dry-run", action="store_true", help="with --stage: count shards and episodes without a freeze")
    p.add_argument("--no-build", action="store_true", help="with --dry-run: do not build the plans")
    p.add_argument("--tune-a", default=None, help="tune_a output folder (tune_b, tune_c)")
    p.add_argument("--tune-b", default=None, help="tune_b output folder (tune_c)")
    p.add_argument("--measure", default=None, help="pilot_b round: initial, after_cap or after_period2")
    p.add_argument("--ik-periods", default=None, help="pilot_b IK period_s list, e.g. 5,1 (or 5,2 after the fallback)")
    p.add_argument("--ik-dp", type=int, default=None, help="pilot_b ik_dp_max_units (4096, or 1024 after the cap step)")
    p.add_argument("--report-c", default=None, help="pilot_d: pilot (c) report JSON (default phase2_freeze.pilot_reports.c)")
    p.add_argument("--max-heavy", type=int, default=None, help="most DC rate1e4 shards running at a time (default scale.estimate.max_heavy)")
    for name in ("run", "status"):
        p = sub.add_parser(name)
        p.add_argument("--stage", required=True, choices=STAGES)
        p.add_argument("--prereg", default=None)
        if name == "run":
            p.add_argument("--max-procs", type=int, default=Q3.DEFAULT_MAX_PROCS)
            p.add_argument("--min-avail-gb", type=float, default=Q3.DEFAULT_MIN_AVAIL_GB)
            p.add_argument("--max-heavy", type=int, default=None)
    p = sub.add_parser("freeze-values")
    p.add_argument("--stage", required=True, choices=("tune", "eval"))
    p.add_argument("--prereg", default=None)
    p.add_argument("--seed-root", action="append")
    p.add_argument("--out", default=None, help="write the computed phase2_freeze fields to this JSON file")
    p.add_argument("--write", action="store_true", help="write them into the prereg JSON (phase 1 for tune, phase 2 for eval)")
    p = sub.add_parser("report")
    p.add_argument("--pilot", required=True, choices=("a", "b", "c", "d"))
    p.add_argument("--prereg", default=None)
    p.add_argument("--merge", action="append", help="pilot_b: earlier output folder whose measurements are merged (repeatable)")
    p.add_argument("--write", action="store_true", help="write phase2_freeze.pilot_reports.<pilot>")
    p.add_argument("--replace", action="store_true", help="replace an existing report (pilot b re-measurement)")
    p = sub.add_parser("import-cur")
    p.add_argument("--from", dest="from_dir", required=True, help="pilot_c output folder")
    p.add_argument("--prereg", default=None)
    p = sub.add_parser("select")
    p.add_argument("--tune-a", required=True)
    p.add_argument("--tune-b", required=True)
    p.add_argument("--tune-c", default=None)
    p.add_argument("--out-dir", default=None)
    p.add_argument("--prereg", default=None)
    p.add_argument("--write", action="store_true", help="write phase2_freeze.selected")
    p = sub.add_parser("futility")
    p.add_argument("--tune-a", required=True, help="S5 tune_a output folder")
    p.add_argument("--tune-b", required=True, help="S5 tune_b output folder")
    p.add_argument("--s4-tune-b", required=True, help="S4 tune_b output folder")
    p.add_argument("--s4-tune-a", default=None, help="S4 tune_a output folder (default: from analysis/s4_preselect.json)")
    p.add_argument("--out-dir", default=None)
    p.add_argument("--prereg", default=None)
    p.add_argument("--write", action="store_true", help="write phase2_freeze.futility_deltas and futility_status (FAIL-DATA: status and problems)")
    p = sub.add_parser("regress", help="record the stage-0 regression result (regress_gen39.py --compare summary) in phase2_freeze.regress")
    p.add_argument("compare", help="regress_summary.json written by regress_gen39.py --compare (or its folder)")
    p.add_argument("--prereg", default=None)
    p.add_argument("--write", action="store_true", help="write phase2_freeze.regress (phase 0, once)")
    p = sub.add_parser("child", help="internal: run one shard plan (used by the queue)")
    p.add_argument("--plan", required=True)
    p.add_argument("--measure", default=None)
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    a = build_parser().parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    if a.cmd == "child":
        return child_main(a.plan, a.measure)
    handlers = {"plan": cmd_plan, "run": cmd_run, "status": Q3.cmd_status, "freeze-values": cmd_freeze_values,
                "report": cmd_report, "import-cur": cmd_import_cur, "select": cmd_select, "futility": cmd_futility,
                "regress": cmd_regress}
    try:
        return handlers[a.cmd](a)
    except (QueueError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
