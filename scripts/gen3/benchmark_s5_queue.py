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

실행기(``run``)는 이 파일에 없다. 새 정책(``kang_fallback``, ``kang_timer``, ``iknap_dist``)이 등록되고 평가 계획이 동결된 뒤에
S4 실행기와 같은 방식으로 붙인다.

    python scripts/gen3/benchmark_s5_queue.py plan [--include DC,SH] [--ik-s 128] [--check-seeds] [--seed-root DIR] [--json]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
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

_MODS: Dict[str, Any] = {}


class QueueError(RuntimeError):
    """대기열 거부(FAIL-FREEZE 등)."""


def _s4q():
    if "s4q" not in _MODS:
        spec = importlib.util.spec_from_file_location("s5q_s4_queue", ROOT / "scripts" / "gen3" / "benchmark_s4_queue.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS["s4q"] = mod
    return _MODS["s4q"]


def load_prereg(path: Optional[Any] = None) -> Dict[str, Any]:
    return json.loads(Path(path or PREREG_PATH).read_text(encoding="utf-8"))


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


# ------------------------------------------------------------------------------------------------ CLI
def cmd_plan(a) -> int:
    prereg = load_prereg(a.prereg)
    include = [x for x in (a.include or "").split(",") if x]
    ik_s = a.ik_s
    decision = downscale(prereg, include, ik_s=ik_s)
    layout = eval_layout(prereg, decision["arms"], decision["policies"], ik_s=ik_s)
    out = {"downscale": decision, "layout": counts(layout)}
    if a.check_seeds:
        out["seed_check"] = check_seeds(prereg, seed_roots(a.seed_root))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if not a.json:
        print("dry run: no queue is written; the run command is not part of this tool yet")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S5 evaluation queue tool (fidelity spec 6.4)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--prereg", default=None)
    p.add_argument("--include", default="", help="comma list of the S4-selected optional literature arms (DC, SH)")
    p.add_argument("--ik-s", type=float, default=None, help="IK and IK-B episode seconds from pilot (b); default is the base time")
    p.add_argument("--check-seeds", action="store_true", help="also run the used-seed check (reads only (split, seed) keys)")
    p.add_argument("--seed-root", action="append", help="extra output tree for the seed check (repeatable)")
    p.add_argument("--json", action="store_true", help="print only the JSON")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    try:
        return {"plan": cmd_plan}[a.cmd](a)
    except QueueError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
