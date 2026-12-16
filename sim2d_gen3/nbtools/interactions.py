"""3세대 시뮬레이션의 로봇 사이 상호작용(규칙 A·B, 통신, 고장) 보기와 상황별 비교군 도구.

``05_mockup`` 8절(지도 한 장, 시드 하나에서 비교군마다 재생하고 상호작용을 그림으로 본다)과 ``04_benchmark`` 15절(지도와
시드 몇 개에서 같은 비교군을 반복해 평균을 본다)이 쓴다. 재생은 ``nbtools.simulate``(``get_or_run``, 공용 점검)를 그대로 쓰고,
이 모듈은 비교군 목록을 만들고 재생 기록을 읽어 표, 그림, GIF로 바꾼다.

비교군
------
* 규칙(``rules``): R1(규칙 없음), R1+A(규칙 A만, 보기용 조합 ``simulate.EXTRA_RULES["a"]``), R1+AB(규칙 A와 B). 통신은 기준
  팔(기본 H37), 고장 없음.
* 고장(``faults``): 고장 없음, 구동부 고장 2대, 셧다운 1대, 구동부 고장 2대 + 셧다운 1대. R1+AB, 기준 팔. 고장 로봇과 시점은
  S5 F1 일정 규칙(``eval_suite.f1_schedule``)에서 가져온다. 같은 (지도, 시드, 팀 크기)의 F1 일정에서 앞의 두 로봇이 구동부
  고장, 셋째가 셧다운이며, 부분 비교군은 그 일정에서 해당 항목만 남긴다. 고장 시점 기본값은 S5 파일럿 (c)가 정한 16결정이다.
* 통신(``comm``): CUR(전체 쌍 공유, 종단 메시지 ARQ, compact 부호화), H37(S3 하이브리드 RAH), MB(MARBLE형), MO(MOCHA형),
  DC(δ-CRDT형), SH(Shi형). R1+AB, 고장 없음. 조건 설정은 S4 사전등록 사양 JSON에 동결된 값을 그대로 쓴다(CUR은 조정 계획의
  ``s4t_CUR_<접미사>``, 나머지는 평가 계획의 ``s4e_<팔>_<접미사>``).

세 비교군이 함께 쓰는 기준 변형(R1+AB, 기준 팔, 고장 없음)은 한 번만 돌린다.

규칙 사건의 뜻(``CoordinatedEnv.event_log``, 로봇 a와 b)
------------------------------------------------------
* 양보(규칙 A): 서로를 아는 두 로봇의 목표가 반경 안에 있으면 남은 경로가 긴 a가 목표를 b에게 넘기고 새 목표를 고른다.
* 기다림(규칙 B): a가 b 때문에 이번 마이크로스텝에 멈춘다(우선인 b가 지나갈 칸이거나 b가 비키지 못하는 칸).
* 밀어내기(규칙 B): a가 길을 막은 b를 옆 칸으로 비키게 한다. b 쪽 기록은 비켜남이다(같은 사건의 양쪽이라 합계에는 넣지 않는다).
* 물러남(규칙 B): 통로에서 마주 오는 b를 위해 a가 통로 밖으로 물러난다.
* 간격 유지(규칙 B): a가 우선인 b와 안전 거리 안으로 들어가지 않으려고 멈춘다.
* 중계 필요: 두 로봇이 구동부가 고장 난 로봇을 거친 통신으로만 서로를 알 때 1이다.

경계
----
봉인 시험 세트(``test*``)와 S5 평가 시드(10~14)는 거부한다. S5 새 팔(KF, KT, IK, IK-B, P5)은 S5 판정 전이라 넣지 않는다.
판정 규칙, 평가 코드, 사전등록 파일은 읽기만 한다. 결과는 에피소드 하나(또는 작은 반복)의 시연이며 판정 수치가 아니다.
"""
from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from . import simulate as nbs
from .common import NotebookToolError

SCENARIO_REL = "scenario_compare_20261216"
SCENARIO_GRID_REL = "scenario_grid_20261216"
S5_EVAL_SEEDS = frozenset(range(10, 15))
S5_NEW_ARMS = ("KF", "KT", "IK", "IKB", "IK-B", "P5")
DEFAULT_S_F = 16
GROUPS = ("rules", "faults", "comm")
GROUP_TITLES = {"rules": "규칙 비교군", "faults": "고장 비교군", "comm": "통신 방식 비교군"}
RULE_REFS = ("R1", "R1+A", "R1+AB")
RULE_POLICY: Dict[str, Tuple[str, str]] = {"R1": ("r1_local_window", "off"), "R1+A": ("r1_local_window", "a"),
                                           "R1+AB": ("r1_local_window", "ab")}
RULE_LABELS = {"R1": "규칙 없음 (R1)", "R1+A": "규칙 A만 (R1+A)", "R1+AB": "규칙 A+B (R1+AB)"}
FAULTS = ("none", "actuator", "shutdown", "both")
FAULT_PICK: Dict[str, Tuple[int, ...]] = {"none": (), "actuator": (0, 1), "shutdown": (2,), "both": (0, 1, 2)}
FAULT_LABELS = {"none": "고장 없음", "actuator": "구동부 고장 2대", "shutdown": "셧다운 1대",
                "both": "구동부 고장 2대 + 셧다운 1대"}
COMM_ARMS = ("CUR", "H37", "MB", "MO", "DC", "SH")
COMM_LABELS = {"CUR": "CUR (전체 쌍 공유)", "H37": "H37 (S3 RAH)", "MB": "MB (MARBLE형)", "MO": "MO (MOCHA형)",
               "DC": "DC (δ-CRDT형)", "SH": "SH (Shi형)"}
#: 링크 프로필 -> S4 조건 이름 접미사(``studies.S4_COND_SUFFIX``와 같다).
COND_SUFFIX = {"rate1e4": "r4", "rate1e5": "r5", "loss30": "l30", "sub_ghz_lowrate": "sg",
               "cluttered_degraded": "cl", "wifi24_office": "w24", "wifi5_office": "w5"}
COND_LABELS = {"rate1e4": "10 kbit/s", "rate1e5": "100 kbit/s", "loss30": "30% 손실", "sub_ghz_lowrate": "sub-GHz",
               "cluttered_degraded": "혼잡 Wi-Fi", "wifi24_office": "사무실 Wi-Fi 2.4 GHz",
               "wifi5_office": "사무실 Wi-Fi 5 GHz"}
#: 규칙 사건 코드(``simulate.RULE_EVENT_CODES``) -> 표기.
EVENT_LABELS = {1: "양보(A)", 2: "기다림(B)", 3: "밀어내기(B)", 4: "비켜남(B)", 5: "물러남(B)", 6: "간격 유지(B)", 9: "기타"}
#: 규칙 B 합계에 넣는 코드(비켜남 4는 밀어내기 3의 다른 쪽 기록이라 뺀다).
RULE_B_CODES = (2, 3, 5, 6)
STATUS_LABELS = {0: "정상", 1: "구동부 고장", 2: "셧다운"}
INTERACTION_KEYS = ("rule_events", "status")


# ==================================================================================================== 비교군 목록
def _p2(prereg: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    return dict(((prereg or {}).get("phase2_freeze")) or {})


def s4_eval_space(s4_prereg: Optional[Mapping[str, Any]]) -> Tuple[str, List[str], List[int]]:
    """S4 평가 계획의 (분할, 지도 목록, 시드 목록). 봉인 세트이거나 계획이 없으면 ``NotebookToolError``."""
    plan = (_p2(s4_prereg).get("plans") or {}).get("eval") or {}
    if not plan:
        raise NotebookToolError("S4 사전등록 사양 JSON에 평가 계획(phase2_freeze.plans.eval)이 없다.")
    split = str(plan.get("split"))
    if split.startswith("test"):
        raise NotebookToolError(f"{split}은 봉인 시험 세트라 재생하지 않는다.")
    ev = (s4_prereg or {}).get("evaluation") or {}
    maps = [str(m) for m in (plan.get("maps") or (ev.get("maps") or {}).get("ids") or [])]
    seeds = [int(s) for s in (ev.get("seeds") or [])]
    if not seeds:
        seeds = sorted({int(s) for sh in plan.get("shards") or [] for s in sh.get("seeds") or []})
    if not maps or not seeds:
        raise NotebookToolError("S4 평가 계획에서 지도나 시드 목록을 읽지 못했다.")
    return split, maps, seeds


def comm_condition(s4_prereg: Optional[Mapping[str, Any]], arm: str, condition: str) -> Tuple[str, Dict[str, Any]]:
    """통신 팔의 동결 조건 (이름, 설정). CUR은 S4 조정 계획, 나머지는 S4 평가 계획에서 읽는다."""
    if arm in S5_NEW_ARMS:
        raise NotebookToolError(f"{arm}은 S5의 새 팔이라 S5 판정 전에는 넣지 않는다.")
    if condition not in COND_SUFFIX:
        raise NotebookToolError(f"링크 조건 {condition!r}을 모른다. {list(COND_SUFFIX)} 중 하나다.")
    plans = _p2(s4_prereg).get("plans") or {}
    if arm == "CUR":
        name, custom = f"s4t_CUR_{COND_SUFFIX[condition]}", ((plans.get("tune") or {}).get("custom_conditions") or {})
    else:
        name, custom = f"s4e_{arm}_{COND_SUFFIX[condition]}", ((plans.get("eval") or {}).get("custom_conditions") or {})
    cc = custom.get(name)
    if not cc:
        raise NotebookToolError(f"S4 사양 JSON에 동결 조건 {name}이 없다.")
    if cc.get("profile") != condition:
        raise NotebookToolError(f"{name}의 프로필 {cc.get('profile')}이 {condition}과 다르다.")
    return name, dict(cc)


def rule_model(ref: str) -> Dict[str, Any]:
    """비교군 정책 이름(R1, R1+A, R1+AB) -> ``simulate.resolve_model``과 같은 모양의 모델 설명(R1, R1+AB는 그 결과와 같다)."""
    if ref not in RULE_POLICY:
        raise NotebookToolError(f"비교군 정책 {ref!r}을 모른다. {list(RULE_POLICY)} 중 하나다.")
    pol, rules = RULE_POLICY[ref]
    return {"label": ref, "kind": "baseline", "policy": pol, "rules": rules, "info_class": "self",
            "checkpoint": None, "checkpoint_sha256": None}


def scenario_plan(root: Path, s4_prereg: Optional[Mapping[str, Any]], *, groups: Sequence[str] = GROUPS,
                  condition: str = "rate1e4", base_arm: str = "H37", comm_arms: Sequence[str] = COMM_ARMS,
                  map_index: int = 0, seed_index: int = 0, n_robots: int = 16, s_f: int = DEFAULT_S_F) -> Dict[str, Any]:
    """비교군 재생 목록. 지도와 시드는 결과를 보기 전에 정한 규칙으로 S4 평가 계획에서 고른다(``map_index`` 번째 지도,
    ``seed_index`` 번째 시드). 같은 변형(정책, 통신 팔, 고장)은 한 번만 넣고 어느 비교군에 속하는지 ``groups``에 적는다."""
    bad = [g for g in groups if g not in GROUPS]
    if bad:
        raise NotebookToolError(f"비교군 {bad}을 모른다. {list(GROUPS)} 중에서 고른다.")
    split, maps, seeds = s4_eval_space(s4_prereg)
    if not (0 <= int(map_index) < len(maps)) or not (0 <= int(seed_index) < len(seeds)):
        raise NotebookToolError(f"지도 번호는 0~{len(maps) - 1}, 시드 번호는 0~{len(seeds) - 1} 안에서 고른다.")
    map_id, seed = maps[int(map_index)], int(seeds[int(seed_index)])
    if seed in S5_EVAL_SEEDS:
        raise NotebookToolError(f"시드 {seed}는 S5 평가 시드(10~14)라 쓰지 않는다.")
    n = int(n_robots)
    full: List[Tuple[int, int, str]] = []
    if "faults" in groups:
        h = nbs.load_harness(Path(root))
        full = [tuple(e) for e in h.f1_schedule(map_id, seed, n, int(s_f))]
    variants: Dict[str, Dict[str, Any]] = {}

    def add(group: str, ref: str, arm: str, fault: str) -> None:
        key = f"{ref}__{arm}__{fault}"
        v = variants.get(key)
        if v is None:
            name, custom = comm_condition(s4_prereg, arm, condition)
            sched = [list(full[i]) for i in FAULT_PICK[fault]]
            v = {"key": key, "stem": key.replace("+", "p"), "model_ref": ref, "arm": arm, "fault": fault,
                 "condition_name": name, "custom": custom, "schedule": sched, "groups": []}
            variants[key] = v
        v["groups"].append(group)

    for g in groups:
        if g == "rules":
            for ref in RULE_REFS:
                add(g, ref, base_arm, "none")
        elif g == "faults":
            for f in FAULTS:
                add(g, "R1+AB", base_arm, f)
        else:
            for arm in comm_arms:
                add(g, "R1+AB", arm, "none")
    return {"split": split, "map_id": map_id, "seed": seed, "condition": condition, "base_arm": base_arm,
            "s_f": int(s_f), "n_robots": n, "groups": list(groups), "f1_schedule": [list(e) for e in full],
            "map_index": int(map_index), "seed_index": int(seed_index), "variants": list(variants.values())}


def variant_label(v: Mapping[str, Any], group: Optional[str] = None) -> str:
    """비교군 안에서의 이름(규칙 비교군은 규칙, 고장 비교군은 고장, 통신 비교군은 팔)."""
    g = group or (v.get("groups") or ["comm"])[0]
    if g == "rules":
        return RULE_LABELS.get(v["model_ref"], v["model_ref"])
    if g == "faults":
        return FAULT_LABELS.get(v["fault"], v["fault"])
    return COMM_LABELS.get(v["arm"], v["arm"])


def group_variants(plan: Mapping[str, Any], group: str) -> List[Dict[str, Any]]:
    return [v for v in plan.get("variants") or [] if group in v.get("groups", [])]


def plan_rows(plan: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """재생 목록 표(비교군, 정책, 통신 팔, 고장 일정, 조건 이름)."""
    rows = []
    for v in plan.get("variants") or []:
        sched = "; ".join(f"결정 {s}에 로봇 {a} {STATUS_LABELS[1] if k == 'actuator_failed' else STATUS_LABELS[2]}"
                          for s, a, k in v["schedule"]) or "없음"
        rows.append({"변형": v["key"], "비교군": ", ".join(GROUP_TITLES[g] for g in v["groups"]),
                     "정책(규칙)": RULE_LABELS.get(v["model_ref"], v["model_ref"]),
                     "통신 팔": COMM_LABELS.get(v["arm"], v["arm"]), "고장 일정": sched,
                     "조건 이름": f"`{v['condition_name']}`"})
    return rows


def variant_episode(plan: Mapping[str, Any], v: Mapping[str, Any], *, horizon: int = 1200,
                    frame_every: Optional[int] = 1) -> Dict[str, Any]:
    """변형 하나의 에피소드 설정(``simulate.episode_config``). 고장이 없으면 일정 키가 없다."""
    fe = int(frame_every) if frame_every else int(horizon)
    return nbs.episode_config(map_id=plan["map_id"], split=plan["split"], seed=int(plan["seed"]),
                              n_robots=int(plan["n_robots"]), condition=v["condition_name"], max_decisions=int(horizon),
                              custom_conditions={v["condition_name"]: dict(v["custom"])}, frame_every=fe,
                              fault_schedule=v["schedule"] or None)


# ==================================================================================================== 재생
def has_interactions(record: Optional[Mapping[str, Any]]) -> bool:
    arr = (record or {}).get("arrays") or {}
    return all(k in arr for k in INTERACTION_KEYS)


def run_variants(root: Path, plan: Mapping[str, Any], playback_dir: Path, *, run: bool = False, rerun: bool = False,
                 horizon: int = 1200, frame_every: Optional[int] = 1,
                 log: Optional[Callable[[str], None]] = print) -> Dict[str, Any]:
    """캐시 우선 재생. 기록이 있으면 읽고, 없으면 ``run=True``일 때만 공용 점검(``playback_preflight``)을 통과한 뒤 돌려 저장한다.
    점검에 실패하면 그 뒤로는 돌리지 않고(저장본 읽기는 계속) 이유를 ``stopped``에 남긴다.

    돌려주는 사전: ``records``(변형 키 -> 기록), ``status``(표 행), ``stopped``(None 또는 (변형, 이유 목록))."""
    records: Dict[str, Any] = {}
    status: List[Dict[str, Any]] = []
    stopped = None
    for v in plan.get("variants") or []:
        ep = variant_episode(plan, v, horizon=horizon, frame_every=frame_every)
        model = rule_model(v["model_ref"])
        rec, how = nbs.get_or_run(root, playback_dir, model, ep, run=False)
        if rec is not None and not has_interactions(rec):
            rec, how = None, "옛 형식"
        if (rec is None or rerun) and run and stopped is None:
            pf = nbs.playback_preflight(root, playback_dir, ep)
            if not pf.ok:
                stopped = (v["key"], list(pf.reasons))
            else:
                rec, how = nbs.get_or_run(root, playback_dir, model, ep, run=True, rerun=rerun, preflight_report=pf)
                if log is not None:
                    log(f"{v['key']}: {how} ({float(rec['meta'].get('wall_seconds') or 0):.0f}초)")
        if rec is not None:
            records[v["key"]] = rec
        status.append({"변형": v["key"], "기록": ("있음" if rec is not None else
                                                ("옛 형식(다시 재생 필요)" if how == "옛 형식" else "없음"))})
    return {"records": records, "status": status, "stopped": stopped}


# ==================================================================================================== 지표
def _res(record: Mapping[str, Any]) -> Dict[str, Any]:
    return dict(((record.get("meta") or {}).get("result")) or {})


def _min_knowledge(record: Mapping[str, Any]) -> Optional[np.ndarray]:
    arr = record.get("arrays") or {}
    bc = arr.get("belief_cov")
    if bc is None or np.asarray(bc).size == 0:
        return None
    bc = np.asarray(bc, float)
    act = arr.get("active")
    act = np.ones_like(bc, bool) if act is None else np.asarray(act, bool)
    st = arr.get("status")
    if st is not None and np.asarray(st).shape == bc.shape:
        act = act & (np.asarray(st) != 2)                      # 셧다운 로봇은 지식 최솟값에서 뺀다
    with np.errstate(all="ignore"):
        return np.nanmin(np.where(act, bc, np.nan), axis=1)


def k_at(record: Mapping[str, Any], decision: int = 25) -> Optional[float]:
    """``decision`` 결정 시점의 최저 로봇 지식(셧다운이 아닌 로봇 중 정답 자유 칸을 가장 적게 아는 로봇의 비율)."""
    curve = _min_knowledge(record)
    if curve is None or len(curve) == 0:
        return None
    v = float(curve[min(int(decision), len(curve) - 1)])
    return None if math.isnan(v) else v


def event_counts(record: Mapping[str, Any]) -> Dict[int, int]:
    ev = np.asarray((record.get("arrays") or {}).get("rule_events", np.zeros((0, 6))), np.int64).reshape(-1, 6)
    return {int(c): int((ev[:, 2] == c).sum()) for c in EVENT_LABELS}


def episode_metrics(record: Mapping[str, Any]) -> Dict[str, Any]:
    """기록 하나의 요약 지표(표와 집계가 쓴다)."""
    arr = record.get("arrays") or {}
    res = _res(record)
    ev = np.asarray(arr.get("rule_events", np.zeros((0, 6))), np.int64).reshape(-1, 6)
    counts = event_counts(record)
    ab = np.isin(ev[:, 2], (1,) + RULE_B_CODES)
    pb = arr.get("pair_bytes")
    sent = float(np.asarray(pb)[-1].sum()) if pb is not None and np.asarray(pb).shape[0] else None
    dm, dn = arr.get("deliv_msgs"), arr.get("deliv_new")
    st = np.asarray(arr["status"]) if "status" in arr else None
    H = int(((record.get("meta") or {}).get("episode") or {}).get("max_decisions") or 1200)
    return {"d95": None if res.get("censored") else res.get("d95"), "censored": bool(res.get("censored")),
            "horizon": H, "steps": res.get("steps"), "k25": k_at(record, 25),
            "yields": counts.get(1, 0), "rule_b": int(sum(counts.get(c, 0) for c in RULE_B_CODES)),
            "waits": counts.get(2, 0), "pushes": counts.get(3, 0), "retreats": counts.get(5, 0),
            "spacings": counts.get(6, 0), "relay_events": int(ev[ab, 5].sum()) if ev.size else 0,
            "bytes_sent": sent, "msgs_delivered": None if dm is None else int(np.asarray(dm).sum()),
            "new_cells": None if dn is None else int(np.asarray(dn).sum()),
            "n_actuator": None if st is None else int((st == 1).any(axis=0).sum()),
            "n_shutdown": None if st is None else int((st == 2).any(axis=0).sum()),
            "collisions": res.get("collisions")}


def _d95_text(m: Mapping[str, Any]) -> Any:
    return f"검열(>{m['horizon']})" if m["censored"] else m["d95"]


def _f(v: Any, fmt: str = "{:.3f}") -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "-"
    return fmt.format(v)


def group_rows(plan: Mapping[str, Any], records: Mapping[str, Any], group: str) -> List[Dict[str, Any]]:
    """비교군 하나의 요약 표(에피소드 하나의 시연 값)."""
    rows = []
    for v in group_variants(plan, group):
        rec = records.get(v["key"])
        name = variant_label(v, group)
        if rec is None:
            rows.append({"비교군": name, "D95": "기록 없음"})
            continue
        m = episode_metrics(rec)
        rows.append({"비교군": name, "D95": _d95_text(m), "K25 최저 로봇 지식": _f(m["k25"]),
                     "양보 A": m["yields"], "기다림 B": m["waits"], "밀어내기 B": m["pushes"],
                     "물러남 B": m["retreats"], "간격 유지 B": m["spacings"], "중계 필요": m["relay_events"],
                     "도착 지도 메시지": _f(m["msgs_delivered"], "{:,}"), "새로 채운 칸": _f(m["new_cells"], "{:,}"),
                     "보낸 MB": _f(None if m["bytes_sent"] is None else m["bytes_sent"] / 1e6, "{:.2f}"),
                     "고장 (구동부/셧다운)": f"{_f(m['n_actuator'], '{}')}/{_f(m['n_shutdown'], '{}')}"})
    return rows


_EVENT_TEXT = {1: "로봇 {a}{a_ga} 로봇 {b}에게 목표를 양보하고 새 목표를 골랐다",
               2: "로봇 {a}{a_ga} 로봇 {b} 때문에 제자리에서 기다렸다",
               3: "로봇 {a}{a_ga} 길을 막은 로봇 {b}{b_reul} 옆 칸으로 비키게 했다",
               4: "로봇 {a}{a_ga} 로봇 {b}에게 길을 비켜 경로를 벗어났다",
               5: "로봇 {a}{a_ga} 통로에서 마주 오는 로봇 {b}{b_reul} 위해 물러났다",
               6: "로봇 {a}{a_ga} 로봇 {b}{b_wa} 안전 거리를 지키려고 멈췄다",
               9: "로봇 {a}{a_wa} 로봇 {b} 사이의 기타 규칙 사건"}
_CAUSE_TEXT = {"scheduled": "일정"}


def _josa(num: int, vowel: str, consonant: str) -> str:
    """숫자 뒤 조사: 끝자리를 읽은 소리가 받침 없이 끝나면(2 이, 4 사, 5 오, 9 구) ``vowel``, 아니면 ``consonant``."""
    return vowel if int(num) % 10 in (2, 4, 5, 9) else consonant


def _event_text(code: int, a: int, b: int) -> str:
    return _EVENT_TEXT.get(int(code), _EVENT_TEXT[9]).format(
        a=int(a), b=int(b), a_ga=_josa(a, "가", "이"), a_wa=_josa(a, "와", "과"), b_reul=_josa(b, "를", "을"),
        b_wa=_josa(b, "와", "과"))


def event_rows(record: Mapping[str, Any], per_kind: int = 3, limit: int = 24) -> List[Dict[str, Any]]:
    """쉬운 말 사건 표: 고장 사건 전부와 규칙 사건 종류마다 가장 이른 ``per_kind``개를 시간 순서로(최대 ``limit``행)."""
    arr = record.get("arrays") or {}
    meta = record.get("meta") or {}
    items: List[Tuple[int, int, str, str]] = []
    for e in meta.get("fault_events") or []:
        kind = str(e.get("kind", ""))
        label = STATUS_LABELS[1] if kind.upper().startswith("ACTUATOR") else (
            STATUS_LABELS[2] if kind.upper().startswith("SHUTDOWN") else kind)
        who = int(e.get("agent_index", -1))
        cause = _CAUSE_TEXT.get(str(e.get("cause", "scheduled")), str(e.get("cause")))
        items.append((int(e.get("decision", e.get("step", 0))), -1, "고장",
                      f"로봇 {who}{_josa(who, '가', '이')} {label} 상태가 되었다({cause})"))
    ev = np.asarray(arr.get("rule_events", np.zeros((0, 6))), np.int64).reshape(-1, 6)
    for code in sorted(EVENT_LABELS):
        sel = ev[ev[:, 2] == code][:per_kind]
        for d, micro, c, a, b, relay in sel:
            txt = _event_text(int(c), int(a), int(b))
            if relay:
                txt += " (구동부가 고장 난 로봇의 중계로 서로를 알았다)"
            items.append((int(d), int(micro), EVENT_LABELS.get(int(c), "기타"), txt))
    items.sort(key=lambda x: (x[0], x[1]))
    return [{"결정": d, "마이크로스텝": "-" if m < 0 else m, "종류": k, "내용": t} for d, m, k, t in items[:limit]]


# ==================================================================================================== 그림
def _figure(w: float, h: float):
    from matplotlib.figure import Figure
    return Figure(figsize=(w, h), layout="constrained")


def _per_decision(ev: np.ndarray, codes: Sequence[int], T: int) -> np.ndarray:
    sel = ev[np.isin(ev[:, 2], list(codes))]
    d = sel[:, 0]
    d = d[(d >= 0) & (d < T)]
    return np.bincount(d, minlength=T)[:T] if T > 0 else np.zeros(0, int)


def _xmax(record: Mapping[str, Any], T: int) -> int:
    res = _res(record)
    if res.get("d95") is not None and not res.get("censored"):
        return int(min(T, max(30, math.ceil(float(res["d95"]) * 1.15))))
    return T


def _fault_lines(ax, record: Mapping[str, Any]) -> None:
    for s in sorted({int(e[0]) for e in ((record.get("meta") or {}).get("fault_schedule") or [])}):
        ax.axvline(s + 0.5, color="#c0504d", lw=1.0, ls="--")


def timeline_figure(record: Mapping[str, Any], title: Optional[str] = None, xmax: Optional[int] = None):
    """결정별 상호작용 시간표 4칸: (1) 규칙 사건 수(A 양보, B 합계), (2) 보낸 바이트와 도착한 지도 메시지, (3) 로봇 상태
    (하이브리드 모드 R/D, 구동부 고장, 셧다운), (4) 팀 탐색률과 최저 로봇 지식. 빨간 점선은 고장 일정 시점이다."""
    from matplotlib.colors import ListedColormap
    arr = record["arrays"]
    T = int(np.asarray(arr["coverage"]).shape[0])
    x = np.arange(1, T + 1)
    xm = int(xmax) if xmax else _xmax(record, T)
    ev = np.asarray(arr.get("rule_events", np.zeros((0, 6))), np.int64).reshape(-1, 6)
    fig = _figure(10.5, 8.4)
    axes = fig.subplots(4, 1, sharex=True, gridspec_kw={"height_ratios": [1, 1, 1.3, 1.1]})
    a_cnt, b_cnt = _per_decision(ev, (1,), T), _per_decision(ev, RULE_B_CODES, T)
    axes[0].bar(x, a_cnt, width=1.0, color="#ff7f0e", label="양보 (규칙 A)")
    axes[0].bar(x, b_cnt, width=1.0, bottom=a_cnt, color="#9467bd", alpha=0.8, label="기다림·밀어내기·물러남·간격 (규칙 B)")
    axes[0].set_ylabel("규칙 사건 수")
    axes[0].legend(loc="upper right", fontsize=8)
    ax = axes[1]
    pb = arr.get("pair_bytes")
    if pb is not None and np.asarray(pb).shape[0]:
        tot = np.asarray(pb, float).sum(axis=(1, 2))
        ax.bar(x, np.diff(np.concatenate([[0.0], tot])) / 1e3, width=1.0, color="#4c9be8", label="보낸 바이트 (kB)")
    ax.set_ylabel("보낸 kB")
    dm = arr.get("deliv_msgs")
    if dm is not None and np.asarray(dm).shape[0]:
        ax2 = ax.twinx()
        ax2.plot(x, np.asarray(dm).sum(axis=(1, 2)), color="black", lw=1.0, label="도착한 지도 메시지")
        ax2.set_ylabel("도착 메시지")
        ax2.legend(loc="upper right", fontsize=8)
    ax.legend(loc="upper left", fontsize=8)
    ax = axes[2]
    st = np.asarray(arr["status"], int) if "status" in arr else None
    if st is not None:
        cat = np.where(st == 1, 2, np.where(st == 2, 3, 0))
        hm = arr.get("hybrid_mode")
        if hm is not None and np.asarray(hm).shape == st.shape:
            cat = np.where((cat == 0) & (np.asarray(hm) == 1), 1, cat)
        cmap = ListedColormap(["#d9ead3", "#6aa84f", "#f6b26b", "#434343"])
        ax.imshow(cat[: T + 1].T, aspect="auto", cmap=cmap, vmin=-0.5, vmax=3.5, interpolation="nearest",
                  extent=(-0.5, cat.shape[0] - 0.5, cat.shape[1] - 0.5, -0.5))
        ax.set_ylabel("로봇 번호")
        ax.text(1.0, 1.02, "연두: 정상(D 모드)  초록: 정상(R 모드)  주황: 구동부 고장  검정: 셧다운", transform=ax.transAxes,
                ha="right", va="bottom", fontsize=8)
    else:
        ax.text(0.5, 0.5, "상태 기록 없음(옛 형식)", ha="center", va="center", transform=ax.transAxes)
    ax = axes[3]
    ax.plot(x, np.asarray(arr["coverage"], float), color="black", lw=1.4, label="팀 탐색률")
    mk = _min_knowledge(record)
    if mk is not None:
        ax.plot(np.arange(len(mk)), mk, color="#1f77b4", lw=1.2, label="최저 로봇 지식")
    ax.axhline(0.95, color="#7f7f7f", lw=0.8, ls=":")
    ax.set_ylim(0, 1.02)
    ax.set_ylabel("비율")
    ax.set_xlabel("결정")
    ax.legend(loc="lower right", fontsize=8)
    for a_ in axes:
        _fault_lines(a_, record)
        a_.grid(alpha=0.25)
    axes[0].set_xlim(0, xm + 0.5)
    if title:
        fig.suptitle(title, fontsize=11)
    return fig


def _pair_matrix(ev: np.ndarray, codes: Sequence[int], n: int) -> np.ndarray:
    m = np.zeros((n, n), np.int64)
    sel = ev[np.isin(ev[:, 2], list(codes))]
    ok = (sel[:, 3] >= 0) & (sel[:, 3] < n) & (sel[:, 4] >= 0) & (sel[:, 4] < n)
    np.add.at(m, (sel[ok, 3], sel[ok, 4]), 1)
    return m


def pair_figure(record: Mapping[str, Any], title: Optional[str] = None):
    """로봇 쌍 행렬 3칸: (1) 양보(행 로봇이 열 로봇에게), (2) 규칙 B(행 로봇이 열 로봇 때문에 기다림·비킴·물러남·간격 유지),
    (3) 에피소드 동안 보낸 바이트(행 = 출발 로봇, 열 = 받는 로봇, MB). 고장 난 로봇의 번호는 빨간색이다."""
    arr = record["arrays"]
    n = int(np.asarray(arr["positions"]).shape[1])
    ev = np.asarray(arr.get("rule_events", np.zeros((0, 6))), np.int64).reshape(-1, 6)
    mats = [(_pair_matrix(ev, (1,), n), "양보 (규칙 A)", "양보한 로봇", "양보받은 로봇", "Oranges", "{:d}"),
            (_pair_matrix(ev, RULE_B_CODES, n), "규칙 B 사건", "멈추거나 비킨 로봇", "우선 로봇", "Purples", "{:d}")]
    pb = arr.get("pair_bytes")
    if pb is not None and np.asarray(pb).shape[0]:
        mats.append((np.asarray(pb, float)[-1] / 1e6, "보낸 바이트 (MB)", "출발 로봇", "받는 로봇", "Blues", "{:.2f}"))
    st = np.asarray(arr["status"]) if "status" in arr else None
    failed = set(np.flatnonzero((st != 0).any(axis=0)).tolist()) if st is not None else set()
    fig = _figure(4.2 * len(mats), 4.2)
    axes = fig.subplots(1, len(mats))
    axes = np.atleast_1d(axes)
    for ax, (m, ttl, ylab, xlab, cmap, _fmt) in zip(axes, mats):
        top = float(m.max()) if m.size else 0.0
        im = ax.imshow(m, cmap=cmap, interpolation="nearest", vmin=0.0, vmax=top if top > 0 else 1.0)
        fig.colorbar(im, ax=ax, shrink=0.8)
        ax.set_title(f"{ttl}, 합 {_f(float(m.sum()), _fmt if _fmt != '{:d}' else '{:.0f}')}", fontsize=10)
        ax.set_ylabel(ylab)
        ax.set_xlabel(xlab)
        ax.set_xticks(range(n))
        ax.set_yticks(range(n))
        ax.tick_params(labelsize=7)
        for lab in list(ax.get_xticklabels()) + list(ax.get_yticklabels()):
            try:
                if int(lab.get_text().replace("−", "-")) in failed:
                    lab.set_color("#c0504d")
            except ValueError:
                pass
    if title:
        fig.suptitle(title, fontsize=11)
    return fig


def compare_figure(plan: Mapping[str, Any], records: Mapping[str, Any], group: str, xmax: Optional[int] = None):
    """비교군 하나의 곡선 3칸: 팀 탐색률, 최저 로봇 지식, 비교군별 셋째 칸(규칙: 누적 규칙 사건, 고장: 정상 로봇 수,
    통신: 누적 보낸 MB)."""
    vs = [v for v in group_variants(plan, group) if records.get(v["key"]) is not None]
    fig = _figure(13.0, 3.8)
    if not vs:
        ax = fig.add_subplot(1, 1, 1)
        ax.text(0.5, 0.5, f"{GROUP_TITLES.get(group, group)} 기록이 없다", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return fig
    axes = fig.subplots(1, 3)
    last = 0
    third = {"rules": "누적 규칙 사건 (A + B)", "faults": "정상 로봇 수", "comm": "누적 보낸 MB"}[group]
    for v in vs:
        rec = records[v["key"]]
        arr = rec["arrays"]
        cov = np.asarray(arr["coverage"], float)
        T = cov.shape[0]
        last = max(last, _xmax(rec, T))
        lab = variant_label(v, group)
        axes[0].plot(np.arange(1, T + 1), cov, lw=1.3, label=lab)
        mk = _min_knowledge(rec)
        if mk is not None:
            axes[1].plot(np.arange(len(mk)), mk, lw=1.3, label=lab)
        if group == "rules":
            ev = np.asarray(arr.get("rule_events", np.zeros((0, 6))), np.int64).reshape(-1, 6)
            y = np.cumsum(_per_decision(ev, (1,) + RULE_B_CODES, T))
            axes[2].plot(np.arange(1, T + 1), y, lw=1.3, label=lab)
        elif group == "faults":
            st = arr.get("status")
            if st is not None:
                axes[2].step(np.arange(np.asarray(st).shape[0]), (np.asarray(st) == 0).sum(axis=1), where="post",
                             lw=1.3, label=lab)
        else:
            pb = arr.get("pair_bytes")
            if pb is not None and np.asarray(pb).shape[0]:
                axes[2].plot(np.arange(1, T + 1), np.asarray(pb, float).sum(axis=(1, 2)) / 1e6, lw=1.3, label=lab)
    xm = int(xmax) if xmax else max(30, last)
    for ax, ttl in zip(axes, ("팀 탐색률", "최저 로봇 지식", third)):
        ax.set_title(ttl, fontsize=10)
        ax.set_xlim(0, xm)
        ax.set_xlabel("결정")
        ax.grid(alpha=0.3)
        if group == "faults":
            _fault_lines(ax, records[vs[-1]["key"]])
    for ax in axes[:2]:
        ax.set_ylim(0, 1.02)
        ax.axhline(0.95, color="#7f7f7f", lw=0.8, ls=":")
    axes[2].legend(fontsize=8, loc="best")
    fig.suptitle(f"{GROUP_TITLES.get(group, group)}: {COND_LABELS.get(plan['condition'], plan['condition'])}, "
                 f"지도 {plan['map_id']}, 시드 {plan['seed']}, {plan['n_robots']}대 (에피소드 하나의 시연)", fontsize=10)
    return fig


# ==================================================================================================== GIF
def interaction_gif(record: Mapping[str, Any], path: Optional[Path] = None, *, max_frames: int = 120, fps: float = 2.5,
                    dpi: int = 90, width_in: float = 9.5, tail: int = 12, colors: int = 96,
                    label: Optional[str] = None) -> bytes:
    """상호작용 GIF. 프레임마다 직전 프레임 뒤에 일어난 일을 겹쳐 그린다: 파란 화살표는 도착한 지도 메시지(보낸 로봇에서
    받는 로봇으로), 주황 고리와 점선은 양보(고리 = 양보한 로봇, 점선 = 양보받은 로봇까지), 보라 네모는 규칙 B로 멈추거나 비킨
    로봇, 빨간 X는 구동부 고장, 검은 X는 셧다운이다. 회색 선은 통신 연결이다."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.collections import LineCollection
    from matplotlib.figure import Figure
    from PIL import Image
    a = record["arrays"]
    if not has_interactions(record):
        raise NotebookToolError("이 기록에는 상호작용 배열이 없다(옛 형식). 다시 재생한다.")
    pos = np.asarray(a["positions"])
    adj = np.asarray(a["adjacency"])
    frames = np.asarray(a["frames"])
    fidx = np.asarray(a["frame_idx"], np.int64)
    st = np.asarray(a["status"], int)
    ev = np.asarray(a["rule_events"], np.int64).reshape(-1, 6)
    dm = np.asarray(a["deliv_msgs"]) if "deliv_msgs" in a else None
    cov = np.asarray(a["coverage"], float)
    T = cov.shape[0]
    n = pos.shape[1]
    gt = np.asarray(a["gt_map"])
    H, W = gt.shape
    cols = nbs._robot_colors(n)
    end = _xmax(record, T)
    times = np.unique(np.linspace(0, end, min(max(2, int(max_frames)), end + 1)).round().astype(int))
    name = label or record["meta"]["model"]["label"]
    fig = Figure(figsize=(float(width_in), float(width_in) * H / W + 0.95), dpi=dpi)
    canvas = FigureCanvasAgg(fig)
    images = []
    prev = 0
    try:
        for t in times:
            t = int(t)
            fig.clear()
            ax = fig.add_axes([0.01, 0.01, 0.98, 0.86])
            nbs._background(ax, gt)
            if fidx.size:
                fi = max(0, min(len(frames) - 1, int(np.searchsorted(fidx, t, side="right")) - 1))
                known = frames[fi].astype(float) / max(1, n)
                ax.imshow(np.ma.masked_where(known <= 0, known), cmap="Blues", alpha=0.35, vmin=0, vmax=1,
                          origin="lower")
            ti = min(t, pos.shape[0] - 1)
            ii, jj = np.nonzero(np.triu(adj[ti], 1))
            if ii.size:
                ax.add_collection(LineCollection([[pos[ti, p], pos[ti, q]] for p, q in zip(ii, jj)],
                                                 colors="#9e9e9e", linewidths=0.7, alpha=0.6))
            nbs._paths(ax, pos, cols, upto=ti, tail=tail)
            win = (ev[:, 0] >= prev) & (ev[:, 0] < t)
            n_msgs = 0
            if dm is not None and t > prev:
                cnt = dm[prev:t].sum(axis=0)
                n_msgs = int(cnt.sum())
                ss, rr = np.nonzero(cnt)
                if ss.size:
                    p0 = pos[ti, ss].astype(float)
                    d = pos[ti, rr].astype(float) - p0
                    ax.quiver(p0[:, 0], p0[:, 1], d[:, 0], d[:, 1], angles="xy", scale_units="xy", scale=1,
                              color="#1f5fbf", alpha=0.55, width=0.003, headwidth=4, headlength=5, zorder=2)
            ys = ev[win & (ev[:, 2] == 1)]
            for _d, _m, _c, ra, rb, _r in ys:
                ax.plot([pos[ti, ra, 0], pos[ti, rb, 0]], [pos[ti, ra, 1], pos[ti, rb, 1]], ls="--", color="#ff7f0e",
                        lw=1.2, zorder=3)
            if ys.size:
                ax.scatter(pos[ti, ys[:, 3], 0], pos[ti, ys[:, 3], 1], s=230, facecolors="none", edgecolors="#ff7f0e",
                           linewidths=2.0, zorder=4)
            bs = ev[win & np.isin(ev[:, 2], RULE_B_CODES)]
            if bs.size:
                who = np.unique(bs[:, 3])
                ax.scatter(pos[ti, who, 0], pos[ti, who, 1], s=170, marker="s", facecolors="none",
                           edgecolors="#7b3fb5", linewidths=1.6, zorder=4)
            si = min(t, st.shape[0] - 1)
            ok = st[si] == 0
            ax.scatter(pos[ti, ok, 0], pos[ti, ok, 1], s=42, c=[cols[r] for r in np.flatnonzero(ok)], edgecolors="k",
                       linewidths=0.7, zorder=5)
            for code, color in ((1, "#d62728"), (2, "black")):
                sel = st[si] == code
                if sel.any():
                    ax.scatter(pos[ti, sel, 0], pos[ti, sel, 1], s=90, marker="X", c=color, edgecolors="white",
                               linewidths=0.8, zorder=6)
            ax.set_xlim(-0.5, W - 0.5)
            ax.set_ylim(-0.5, H - 0.5)
            c = cov[t - 1] if 0 < t <= T else float("nan")
            n_a, n_b = int(ys.shape[0]), int(bs.shape[0])
            fig.text(0.01, 0.985, f"{name}  결정 {t}  탐색률 {c:.3f}  양보 {n_a}  규칙 B {n_b}  도착 메시지 {n_msgs}  "
                                  f"고장 {int((st[si] == 1).sum())}  셧다운 {int((st[si] == 2).sum())}",
                     fontsize=12, va="top")
            fig.text(0.01, 0.935, "파란 화살표: 도착한 지도 메시지  주황 고리·점선: 양보  보라 네모: 규칙 B  "
                                  "빨간 X: 구동부 고장  검은 X: 셧다운  회색 선: 통신 연결", fontsize=9, va="top", color="#444")
            canvas.draw()
            rgba = np.asarray(canvas.buffer_rgba())
            images.append(Image.fromarray(rgba[:, :, :3].copy()).convert("P", palette=Image.Palette.ADAPTIVE,
                                                                          colors=int(colors)))
            prev = t
    finally:
        fig.clear()
        del canvas, fig
    buf = io.BytesIO()
    images[0].save(buf, format="GIF", save_all=True, append_images=images[1:],
                   duration=max(20, int(round(1000.0 / float(fps)))), loop=0, optimize=True)
    data = buf.getvalue()
    if path is not None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(data)
    return data


# ==================================================================================================== 반복 집계(04_benchmark 15절)
def grid_plans(root: Path, s4_prereg: Optional[Mapping[str, Any]], *, n_maps: int = 3, n_seeds: int = 2,
               **kw: Any) -> List[Dict[str, Any]]:
    """S4 평가 계획의 앞 ``n_maps``장 지도 x 앞 ``n_seeds``개 시드마다 :func:`scenario_plan` 하나(결과를 보기 전에 정한 규칙)."""
    _split, maps, seeds = s4_eval_space(s4_prereg)
    if int(n_maps) < 1 or int(n_seeds) < 1 or int(n_maps) > len(maps) or int(n_seeds) > len(seeds):
        raise NotebookToolError(f"지도는 1~{len(maps)}장, 시드는 1~{len(seeds)}개 안에서 고른다.")
    return [scenario_plan(root, s4_prereg, map_index=i, seed_index=j, **kw)
            for i in range(int(n_maps)) for j in range(int(n_seeds))]


def run_grid(root: Path, plans: Sequence[Mapping[str, Any]], playback_dir: Path, *, run: bool = False,
             rerun: bool = False, horizon: int = 1200, log: Optional[Callable[[str], None]] = print) -> Dict[str, Any]:
    """반복 재생(캐시 우선). 프레임은 처음과 끝만 남겨 기록을 작게 둔다. 점검에 실패하면 그 뒤로는 돌리지 않는다."""
    out: Dict[Tuple[str, int], Dict[str, Any]] = {}
    status, stopped = [], None
    for p in plans:
        r = run_variants(root, p, playback_dir, run=run and stopped is None, rerun=rerun, horizon=horizon,
                         frame_every=None, log=log)
        out[(p["map_id"], int(p["seed"]))] = r["records"]
        stopped = stopped or r["stopped"]
        have = sum(1 for s in r["status"] if s["기록"] == "있음")
        status.append({"지도": p["map_id"], "시드": p["seed"], "기록 있음": f"{have}/{len(r['status'])}"})
    return {"records": out, "status": status, "stopped": stopped}


def grid_rows(plans: Sequence[Mapping[str, Any]], grid: Mapping[Tuple[str, int], Mapping[str, Any]],
              group: str) -> List[Dict[str, Any]]:
    """비교군 하나의 반복 평균 표(에피소드 수, D95 평균(검열은 지평 값으로), 검열 수, K25 평균, 사건과 바이트 평균)."""
    if not plans:
        return []
    rows = []
    for v in group_variants(plans[0], group):
        ms = []
        for p in plans:
            rec = (grid.get((p["map_id"], int(p["seed"]))) or {}).get(v["key"])
            if rec is not None:
                ms.append(episode_metrics(rec))
        name = variant_label(v, group)
        if not ms:
            rows.append({"비교군": name, "에피소드": 0})
            continue

        def mean(key: str, scale: float = 1.0) -> Optional[float]:
            vals = [float(m[key]) / scale for m in ms if m.get(key) is not None]
            return float(np.mean(vals)) if vals else None

        d95r = [float(m["horizon"] if m["censored"] else m["d95"]) for m in ms]
        rows.append({"비교군": name, "에피소드": len(ms), "D95 평균 (검열은 지평)": _f(float(np.mean(d95r)), "{:.1f}"),
                     "검열": sum(1 for m in ms if m["censored"]), "K25 평균": _f(mean("k25")),
                     "양보 A 평균": _f(mean("yields"), "{:.1f}"), "규칙 B 평균": _f(mean("rule_b"), "{:.1f}"),
                     "보낸 MB 평균": _f(mean("bytes_sent", 1e6), "{:.2f}"),
                     "도착 메시지 평균": _f(mean("msgs_delivered"), "{:,.0f}")})
    return rows


def grid_figure(plans: Sequence[Mapping[str, Any]], grid: Mapping[Tuple[str, int], Mapping[str, Any]], group: str):
    """비교군 하나의 반복 결과 3칸: D95(점 = 에피소드, 가로선 = 평균, 검열은 지평 값), K25, 규칙 사건(A, B) 또는 보낸 MB."""
    fig = _figure(13.0, 3.9)
    vs = group_variants(plans[0], group) if plans else []
    if not vs:
        ax = fig.add_subplot(1, 1, 1)
        ax.text(0.5, 0.5, "기록이 없다", ha="center", va="center", transform=ax.transAxes)
        ax.set_axis_off()
        return fig
    axes = fig.subplots(1, 3)
    names = [variant_label(v, group) for v in vs]
    third_key, third_title = (("bytes_sent", "보낸 MB") if group == "comm" else ("ab", "규칙 사건 (A + B)"))
    for k, v in enumerate(vs):
        ms = [episode_metrics(r) for p in plans
              for r in [(grid.get((p["map_id"], int(p["seed"]))) or {}).get(v["key"])] if r is not None]
        if not ms:
            continue
        jit = (np.arange(len(ms)) - (len(ms) - 1) / 2) * 0.06
        d = [float(m["horizon"] if m["censored"] else m["d95"]) for m in ms]
        axes[0].scatter(k + jit, d, s=16, color="#1f77b4", alpha=0.7)
        axes[0].hlines(np.mean(d), k - 0.3, k + 0.3, color="black", lw=2)
        kk = [float(m["k25"]) for m in ms if m["k25"] is not None]
        if kk:
            axes[1].scatter(k + jit[: len(kk)], kk, s=16, color="#2ca02c", alpha=0.7)
            axes[1].hlines(np.mean(kk), k - 0.3, k + 0.3, color="black", lw=2)
        if third_key == "bytes_sent":
            y = [float(m["bytes_sent"]) / 1e6 for m in ms if m["bytes_sent"] is not None]
        else:
            y = [float(m["yields"] + m["rule_b"]) for m in ms]
        if y:
            axes[2].scatter(k + jit[: len(y)], y, s=16, color="#9467bd", alpha=0.7)
            axes[2].hlines(np.mean(y), k - 0.3, k + 0.3, color="black", lw=2)
    for ax, ttl in zip(axes, ("D95 (결정, 작을수록 빠름)", "K25 최저 로봇 지식 (클수록 좋음)", third_title)):
        ax.set_xticks(range(len(vs)))
        ax.set_xticklabels(names, rotation=25, ha="right", fontsize=8)
        ax.set_title(ttl, fontsize=10)
        ax.grid(alpha=0.3, axis="y")
    fig.suptitle(f"{GROUP_TITLES.get(group, group)}: 지도 {len({p['map_id'] for p in plans})}장 x 시드 "
                 f"{len({p['seed'] for p in plans})}개 (점 = 에피소드, 가로선 = 평균, 판정 아님)", fontsize=10)
    return fig


__all__ = ["SCENARIO_REL", "SCENARIO_GRID_REL", "GROUPS", "GROUP_TITLES", "RULE_REFS", "FAULTS", "COMM_ARMS",
           "DEFAULT_S_F", "S5_EVAL_SEEDS", "s4_eval_space", "comm_condition", "rule_model", "scenario_plan",
           "variant_label", "group_variants", "plan_rows", "variant_episode", "has_interactions", "run_variants",
           "k_at", "event_counts", "episode_metrics", "group_rows", "event_rows", "timeline_figure", "pair_figure",
           "compare_figure", "interaction_gif", "grid_plans", "run_grid", "grid_rows", "grid_figure"]
