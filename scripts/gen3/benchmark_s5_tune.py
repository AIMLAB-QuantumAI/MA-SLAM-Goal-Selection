"""S5 조정 도구(명세 ``docs/research/proposal/20261215_s5_baseline_fidelity_spec.md`` v0.4.2 5절, 4.2절 ``s_f`` 규칙).

대상: 새 기준선 KF(``kang_fallback``), KT(``kang_timer``), IK(``iknap_dist``)의 격자와 전송 사전 선택, 제안 P5의 β 3값, IK-B(IK 선택을
P5 허용량 아래에서), 정규화 기준 CUR, 무익 검사 기준 H37. 선택식은 S3 5.5절(``benchmark_s3_tune.selection_rule``)을 S4 도구와 같은
지연 로드 방식으로 그대로 쓴다. 이 도구는 ``scripts/gen3/tune_select.py``(``GRID_KEYS``, S2 동결 계획 해시)와
``docs/research/proposal/20261201_s2_plan_tuning.json``을 바꾸지 않는다: 새 격자는 전용 동결 계획
``docs/research/proposal/20261215_s5_plan_tuning.json``(형식 ``s5_tuning_plan_v1``)에 둔다.

동결 순서
---------
후보 이름은 ``KF00~KF17``, ``KT00~KT17``, ``IK00~IK17``, ``P500~P502``, ``IKB00``이고 순서는 축 순서(바깥에서 안쪽)의 곱 순서다.
KF와 KT의 첫 설정은 원문 값, IK의 첫 설정은 원문에 값이 없는 기준 설정이다(5.1절).

동결 전 파일럿(5.5절)의 판정 함수
--------------------------------
(a) :func:`r_entry_table`, :func:`r_entry_rule`: R 진입 수(서술 통계, 격자는 어떤 경우에도 바꾸지 않는다).
(b) :func:`ik_time_tables`, :func:`ik_period_rule`: IK 풀이 시간 시운전의 비 r_c와 대체 규칙.
(c) :func:`s_f_rule`, :func:`cur_pilot_report`: CUR 기준 실행의 ``s_f``(4.2절 m9 규칙).
(d) :func:`f1_cur_pilot_report`: F1 CUR 실행의 검열 수와 ``carried`` 수.
파일럿 보고 함수는 허용 열(:data:`ALLOWED_COLUMNS`)만 읽는다(:func:`read_columns`가 그 밖의 열을 거부한다). 원 행 파일의 SHA-256은
보고에 적고(:func:`rows_sha256`) 조정 본 실행이 행을 재사용할 때 :func:`reuse_cur_pilot_rows`가 대조한다.

사용:
    python scripts/gen3/benchmark_s5_tune.py plan            (동결 계획 파일을 검사한다)
    python scripts/gen3/benchmark_s5_tune.py plan --write    (계획을 코드에서 다시 만들어 쓴다. 해시 상수를 함께 바꿔야 한다)
    python scripts/gen3/benchmark_s5_tune.py plan --write --from-pilot-b
        (IK 주기와 용량 단위 상한을 사양 JSON ``phase2_freeze.pilot_reports.b.effective``에서 읽어 계획을 다시 쓴다. 사전등록 v0.2.3 (6))
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import statistics
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PLAN_PATH = ROOT / "docs" / "research" / "proposal" / "20261215_s5_plan_tuning.json"
PLAN_FORMAT = "s5_tuning_plan_v1"
#: 계획 파일의 줄바꿈 정규화(CRLF -> LF) SHA-256. 계획을 바꾸면 이 값과 시험이 함께 바뀐다(``tune_select.TUNING_PLAN_SHA256``과 같은 방식).
#: 2026-12-18: 파일럿 (b) 결정(``keep_period_2``: IK ``period_s`` {5, 2}, 단위 상한 4096)으로 다시 만든 계획(사전등록 v0.2.3 (6)).
#: 이전 값(격자 {5, 1})은 e05ed1a3843187d7fa83c708ff998eeddb09957954c76d48c81516d0f0579937.
PLAN_SHA256 = "a5c92a54cbffa1242f52194b0a8aed7c5d2c51a4e9f8e070fbcd6ab1a17d1ff5"
PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261215_s5_prereg.json"
S4_PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261207_gen38_prereg.json"
SPEC = "docs/research/proposal/20261215_s5_baseline_fidelity_spec.md v0.4.2 sections 5.1-5.5"

HORIZON = 1200
N_AGENTS = 16
CHECKPOINT = 25
TUNE_SPLIT = "train_v2"
TUNE_SEEDS = (0, 1)
TUNE_MAPS = 6
CONDITIONS = ("rate1e4", "rate1e5", "loss30", "sub_ghz_lowrate", "cluttered_degraded", "wifi24_office", "wifi5_office")
TARGET_CONDITIONS = ("rate1e4", "sub_ghz_lowrate", "loss30")
TRANSPORTS = ("T1", "TCP08")
REFERENCE = "CUR"
FC_LIMIT = 1.15

#: 새 기준선 이름 -> 공유 정책(등록 이름, 명세 2.2절).
NEW_METHODS = ("KF", "KT", "IK")
SHARE_OF = {"KF": "kang_fallback", "KT": "kang_timer", "IK": "iknap_dist"}
#: 전송 사전 선택(S4 7.2절과 같다): T1 = ``e2e_message_arq``, TCP08 = ``tcp_like`` + 아래 매개변수.
TCP08_PARAMS = {"tcp_initial_rto_s": 1.0, "tcp_min_rto_s": 0.2, "tcp_max_rto_s": 10.0, "tcp_give_up_s": 100.0}

# ------------------------------------------------------------------------------------------------ 격자(5.1절)
KF_PAIRS = ((20, 60), (10, 30), (40, 120))          # (retry_s, phase_s), phase_s = 3 x retry_s(원문 비율)
FAIL_LIMITS = (3, 2, 5)
SCOPES = ("pair", "robot")
KT_PHASES = (60, 30, 120)
KT_FIXED = {"retry_s": 20}
#: 명세 2.2절 C3: 새 기준선 세 종과 IK-B의 stall 타이머 공통 값(S4 ``arms.proposal_common``의 H10과 같다). 스키마의 기본값은
#: ``stall_floor_s`` 5.0, ``stall_kappa`` 4.0이라 계획이 넘기지 않으면 기본값으로 돈다(구현 감사 M1). 모든 격자 후보의 고정 옵션에 넣는다.
C3_STALL = {"window": 3, "stall_floor_s": 10.0, "stall_kappa": 2.0}
#: 5.5절 (b) 1단계가 낮추는 IK 용량 단위 상한(``iknap.DP_MAX_UNITS_CHOICES``). 기본 4096이면 옵션을 넘기지 않는다.
IK_DP_MAX_UNITS = 4096
IK_DP_MAX_UNITS_LOWERED = 1024
IK_DP_CHOICES = (IK_DP_MAX_UNITS, IK_DP_MAX_UNITS_LOWERED)
IK_C = (0.5, 0.25, 1.0)
IK_PERIODS = (5, 1)
IK_PERIODS_FALLBACK = (5, 2)                         # 5.5절 (b) 2단계 대체
IK_BUNDLES = (50, 25, 100)
P5_BETAS = (1.15, 1.05, 1.00)
P5_FIXED = {"mod_budget": "on", "budget_burst_bytes": 1000}
GRID_SIZE = {"KF": 18, "KT": 18, "IK": 18, "P5": 3, "IKB": 1, "CUR": 1, "H37": 1}
#: 축 이름 순서(바깥 -> 안쪽). KF의 첫 축은 (retry_s, phase_s) 쌍이다.
AXES = {"KF": (("retry_s,phase_s", [list(p) for p in KF_PAIRS]), ("fail_limit", list(FAIL_LIMITS)), ("scope", list(SCOPES))),
        "KT": (("phase_s", list(KT_PHASES)), ("fail_limit", list(FAIL_LIMITS)), ("scope", list(SCOPES))),
        "IK": (("c", list(IK_C)), ("period_s", list(IK_PERIODS)), ("ik_bundle", list(IK_BUNDLES))),
        "P5": (("budget_beta", list(P5_BETAS)),)}


def candidate_name(method: str, k: int) -> str:
    return f"{method}{k:02d}"


def kf_grid() -> List[Dict[str, Any]]:
    return [{"retry_s": r, "phase_s": p, "fail_limit": f, "scope": s} for r, p in KF_PAIRS for f in FAIL_LIMITS for s in SCOPES]


def kt_grid() -> List[Dict[str, Any]]:
    return [{"phase_s": p, "fail_limit": f, "scope": s} for p in KT_PHASES for f in FAIL_LIMITS for s in SCOPES]


def ik_grid(periods: Sequence[int] = IK_PERIODS) -> List[Dict[str, Any]]:
    return [{"c": c, "period_s": per, "ik_bundle": b} for c in IK_C for per in periods for b in IK_BUNDLES]


def p5_grid() -> List[Dict[str, Any]]:
    return [dict(P5_FIXED, budget_beta=b) for b in P5_BETAS]


def grid(method: str, ik_periods: Sequence[int] = IK_PERIODS) -> List[Dict[str, Any]]:
    """방법의 격자 옵션(동결 순서). IK는 5.5절 (b) 대체 규칙이 발동했을 때만 ``ik_periods``를 바꾼다."""
    if method == "KF":
        return kf_grid()
    if method == "KT":
        return kt_grid()
    if method == "IK":
        return ik_grid(ik_periods)
    if method == "P5":
        return p5_grid()
    raise ValueError(f"unknown grid method {method!r}")


def fixed_options(method: str, ik_dp_max_units: int = IK_DP_MAX_UNITS) -> Dict[str, Any]:
    """방법의 고정 옵션(C3 stall 값 포함). KT는 ``retry_s``, IK와 IK-B는 상한을 낮췄을 때만 ``ik_dp_max_units``를 더한다."""
    out: Dict[str, Any] = dict(KT_FIXED) if method == "KT" else {}
    out.update(C3_STALL)
    if method in ("IK", "IKB") and int(ik_dp_max_units) != IK_DP_MAX_UNITS:
        out["ik_dp_max_units"] = int(ik_dp_max_units)
    return out


def ikb_options(ik: Mapping[str, Any], beta: float, ik_dp_max_units: int = IK_DP_MAX_UNITS) -> Dict[str, Any]:
    """IK-B(5.1절 표): β = P5 선택값, ``period_s``와 ``ik_bundle`` = IK 선택값, 상한은 허용량(``ik_cap``='budget', ``mod_budget``=on).
    IK의 ``c``는 속도 상한용이라 넣지 않는다(해석: 명세가 IK-B에 ``c``를 정하지 않았다). C3 stall 값을 함께 넣는다."""
    return dict(P5_FIXED, ik_cap="budget", budget_beta=float(beta), period_s=ik["period_s"], ik_bundle=ik["ik_bundle"],
                **fixed_options("IKB", ik_dp_max_units))


def run_counts() -> Dict[str, int]:
    """방법별 실행 수(5.2절): 새 기준선 한 종은 첫 설정 두 전송 + 나머지 17 = 19, P5 3, CUR 1, H37 1, IK-B 1."""
    out = {m: 2 + (GRID_SIZE[m] - 1) for m in NEW_METHODS}
    out.update(P5=GRID_SIZE["P5"], CUR=1, H37=1, IKB=1)
    out["total"] = sum(out.values())
    return out


def episode_counts(per_setting: int = 84) -> Dict[str, int]:
    runs = run_counts()
    out = {m: n * per_setting for m, n in runs.items() if m != "total"}
    out["total"] = runs["total"] * per_setting
    return out


# ------------------------------------------------------------------------------------------------ 계획 파일
class PlanError(ValueError):
    """동결 계획 파일이 없거나 고정 해시·구조와 다르다."""


_MODS: Dict[str, Any] = {}


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"s5t_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def s3():
    return _module("s3_tune", "scripts/gen3/benchmark_s3_tune.py")


def s4():
    return _module("s4_tune", "scripts/gen3/benchmark_s4_tune.py")


def tune_select():
    return _module("tune_select", "scripts/gen3/tune_select.py")


def normalized_sha256(data: bytes) -> str:
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def _load_json(path: Path) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def s4_tuning_maps(path: Path = S4_PREREG_PATH) -> Dict[str, Any]:
    """S4 사전등록의 조정 지도(id 목록과 파일 해시): S5 조정 지도는 이와 같아야 한다(명세 5절, 사전등록 ``tuning.maps.same_as``)."""
    maps = _load_json(path)["tuning"]["maps"]
    return {"ids": list(maps["ids"]), "sha256": dict(maps["sha256"])}


def build_plan(ik_periods: Sequence[int] = IK_PERIODS, ik_dp_max_units: int = IK_DP_MAX_UNITS) -> Dict[str, Any]:
    """5.1~5.3절 동결 계획. 격자는 이 모듈의 상수에서, 조정 지도는 S4 사전등록에서 다시 만든다(``test_s5_grid_frozen_order...``가
    파일과 대조한다). ``ik_dp_max_units``는 5.5절 (b)의 상한 하향 단계가 발동했을 때만 1024다."""
    methods: Dict[str, Any] = {}
    for m in NEW_METHODS:
        # 축 설명은 후보와 같은 격자를 적는다(IK 주기는 5.5절 (b) 대체가 일어나면 ``ik_periods``로 바뀐다)
        axes = [[k, list(ik_periods) if (m, k) == ("IK", "period_s") else v] for k, v in AXES[m]]
        methods[m] = {"share": SHARE_OF[m], "axes": axes,
                      "fixed_options": fixed_options(m, ik_dp_max_units),
                      "transport": "preselect: first setting on T1 and TCP08, the rest on the chosen one",
                      "candidates": [{"name": candidate_name(m, k), "options": o}
                                     for k, o in enumerate(grid(m, ik_periods))]}
    methods["P5"] = {"share": "hybrid_rah", "axes": [[k, v] for k, v in AXES["P5"]], "fixed_options": dict(P5_FIXED),
                     "transport": "tcp_like fixed",
                     "candidates": [{"name": candidate_name("P5", k), "options": o} for k, o in enumerate(p5_grid())]}
    methods["IKB"] = {"share": "iknap_dist", "derived": "ik_cap=budget, budget_beta = P5 choice, period_s and ik_bundle = IK choice",
                      "fixed_options": fixed_options("IKB", ik_dp_max_units),
                      "transport": "the IK choice", "candidates": [{"name": "IKB00", "options": None}]}
    methods["CUR"] = {"share": "all_pairs", "candidates": [{"name": "CUR", "options": {}}]}
    methods["H37"] = {"share": "hybrid_rah", "candidates": [{"name": "H37", "options": {}}]}
    return {"format": PLAN_FORMAT, "spec": SPEC, "split": TUNE_SPLIT, "maps": s4_tuning_maps(),
            "seeds": list(TUNE_SEEDS), "horizon": HORIZON, "agents": N_AGENTS, "checkpoint_decision": CHECKPOINT,
            "conditions": list(CONDITIONS), "faults": "F0", "episodes_per_setting": 84, "reference_arm": REFERENCE,
            "transports": {"T1": {"protocol": "e2e_message_arq", "protocol_params": {}},
                           "TCP08": {"protocol": "tcp_like", "protocol_params": dict(TCP08_PARAMS)}},
            "ik_periods": list(ik_periods), "ik_dp_max_units": int(ik_dp_max_units), "c3_stall": dict(C3_STALL),
            "methods": methods,
            "runs": run_counts(), "episodes": episode_counts(), "fc_limit": FC_LIMIT,
            "selection": "S3 5.5 (CUR-normalised score, map-cluster SE, Bapp25 tie-break, frozen order); exchange filter "
                         "not defined for new policies and counted as passed; F-C applies to P5 only"}


def pilot_b_choice(prereg_path: Path = PREREG_PATH) -> Tuple[Tuple[int, ...], int]:
    """파일럿 (b)의 최종 결정(5.5절 (b) 규칙의 출력): 사양 JSON ``phase2_freeze.pilot_reports.b.effective``의 IK 주기 격자와 용량 단위
    상한. 사전등록 v0.2.3 (6)대로 조정 동결 전에 계획을 이 값으로 다시 만든다. 결정이 없거나 허용 값(:data:`IK_PERIODS`,
    :data:`IK_PERIODS_FALLBACK`, :data:`IK_DP_CHOICES`)이 아니면 :class:`PlanError`."""
    p2 = _load_json(prereg_path).get("phase2_freeze") or {}
    eff = ((p2.get("pilot_reports") or {}).get("b") or {}).get("effective")
    if not isinstance(eff, Mapping):
        raise PlanError("phase2_freeze.pilot_reports.b.effective is missing (pilot (b) has no final decision)")
    raw = list(eff.get("ik_periods") or ())
    if any(isinstance(x, bool) or not isinstance(x, int) for x in raw):
        raise PlanError(f"pilot (b) ik_periods {raw} must be integers")
    periods = tuple(raw)
    dp = eff.get("ik_dp_max_units")
    if periods not in (IK_PERIODS, IK_PERIODS_FALLBACK):
        raise PlanError(f"pilot (b) ik_periods {periods} is neither {IK_PERIODS} nor {IK_PERIODS_FALLBACK}")
    if isinstance(dp, bool) or dp not in IK_DP_CHOICES:
        raise PlanError(f"pilot (b) ik_dp_max_units {dp!r} is not one of {IK_DP_CHOICES}")
    return periods, int(dp)


def plan_text(plan: Mapping[str, Any]) -> str:
    return json.dumps(plan, ensure_ascii=False, indent=1) + "\n"


def load_plan(path: Path = PLAN_PATH, sha256: Optional[str] = None) -> Dict[str, Any]:
    """동결 계획. 줄바꿈 정규화 해시가 상수와 다르거나 구조가 코드의 격자와 다르면 :class:`PlanError`."""
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise PlanError(f"S5 tuning plan not readable: {exc}") from exc
    want = PLAN_SHA256 if sha256 is None else sha256
    got = normalized_sha256(data)
    if got != want:
        raise PlanError(f"S5 tuning plan hash {got} differs from the frozen {want}")
    plan = json.loads(data.decode("utf-8"))
    check_plan(plan)
    return plan


def check_plan(plan: Mapping[str, Any]) -> None:
    """계획이 코드의 격자 상수와 같은지(이름, 순서, 옵션 키), 조정 지도가 S4와 같은지 본다."""
    if plan.get("format") != PLAN_FORMAT or plan.get("split") != TUNE_SPLIT:
        raise PlanError("plan format or split differs")
    if plan.get("seeds") != list(TUNE_SEEDS) or plan.get("horizon") != HORIZON or plan.get("agents") != N_AGENTS:
        raise PlanError("plan seeds, horizon or agents differ")
    if plan.get("conditions") != list(CONDITIONS) or plan.get("faults") != "F0":
        raise PlanError("plan conditions or fault level differ (tuning is F0 only, 7 conditions)")
    maps = plan.get("maps") or {}
    if maps != s4_tuning_maps():
        raise PlanError("plan tuning maps differ from the S4 prereg tuning maps")
    if len(maps.get("ids") or []) != TUNE_MAPS or list(maps["ids"]) != sorted(maps["ids"]):
        raise PlanError("plan must list six tuning maps in map_id order")
    periods = tuple(plan.get("ik_periods") or ())
    if periods not in (IK_PERIODS, IK_PERIODS_FALLBACK):
        raise PlanError(f"plan ik_periods {periods} is neither {IK_PERIODS} nor the frozen fallback {IK_PERIODS_FALLBACK}")
    dp = plan.get("ik_dp_max_units")
    if dp not in IK_DP_CHOICES or isinstance(dp, bool):
        raise PlanError(f"plan ik_dp_max_units {dp!r} is not one of {IK_DP_CHOICES}")
    got = plan.get("methods") or {}
    # 명세 2.2절 C3(구현 감사 M1): 새 기준선 세 종과 IK-B의 고정 옵션이 stall 타이머 세 값을 가진다. 격자 전체 비교 앞에서
    # 따로 검사해, 값이 빠진 계획이 "스키마 기본값으로 도는" 일이 메시지로 드러나게 한다.
    for m in (*NEW_METHODS, "IKB"):
        fixed = (got.get(m) or {}).get("fixed_options")
        if not isinstance(fixed, Mapping) or any(fixed.get(k) != v for k, v in C3_STALL.items()):
            raise PlanError(f"{m}: fixed_options must carry the C3 stall values {C3_STALL} (found {fixed})")
    if plan.get("c3_stall") != C3_STALL:
        raise PlanError(f"plan c3_stall {plan.get('c3_stall')} differs from the frozen {C3_STALL}")
    want = build_plan(periods, dp)
    if set(got) != set(want["methods"]):
        raise PlanError("plan methods differ from the S5 grid")
    for m, entry in want["methods"].items():
        if got[m] != entry:
            names = [c["name"] for c in (got[m].get("candidates") or [])]
            raise PlanError(f"{m}: plan differs from the frozen grid (candidate names {names[:3]}...)")
    for key in ("transports", "runs", "episodes", "fc_limit", "ik_dp_max_units", "c3_stall"):
        if plan.get(key) != want[key]:
            raise PlanError(f"plan {key} differs from the frozen values")


def frozen_candidates(method: str, plan: Optional[Mapping[str, Any]] = None) -> List[Dict[str, Any]]:
    """계획의 후보(동결 순서). 각 항목: ``name``, ``options``."""
    plan = plan or load_plan()
    return list(plan["methods"][method]["candidates"])


# ------------------------------------------------------------------------------------------------ 선택(S3/S4 함수 재사용)
def tuning_view(plan: Mapping[str, Any], prereg: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """S3 도구(``check_tune_row``, ``expected_keys``)가 읽는 사양 모양: ``tuning``(분할, 지도와 해시, 시드, 조건)과 ``conditions``."""
    prereg = prereg or _load_json(PREREG_PATH)
    return {"tuning": {"split": plan["split"], "maps": {"ids": list(plan["maps"]["ids"]), "sha256": dict(plan["maps"]["sha256"])},
                       "seeds": list(plan["seeds"]), "conditions": list(plan["conditions"])},
            "conditions": prereg["conditions"]}


def expected_keys(plan: Mapping[str, Any]) -> List[Tuple[str, str, int]]:
    return s3().expected_keys(tuning_view(plan))


def check_row(plan: Mapping[str, Any], row: Mapping[str, Any]) -> Optional[str]:
    """조정 행의 조건 검사(S3 ``check_tune_row``). 문제가 없으면 None."""
    return s3().check_tune_row(tuning_view(plan), row)


def preselect_method(records: Mapping[str, Mapping[str, Any]], reference) -> Dict[str, Any]:
    """전송 사전 선택(S4 7.2절과 같다, 교환 완료율 필터 없음): 실행 가능한 쪽에서 점수가 작은 전송, 같거나 둘 다 불가면 T1.
    ``records[전송] = {"episodes", "failed": bool}``."""
    keys = sorted(reference)
    table: Dict[str, Dict[str, Any]] = {}
    for t in TRANSPORTS:
        eps = records[t]["episodes"]
        state = s3().feasibility(eps, keys, records[t]["failed"])
        row: Dict[str, Any] = {}
        if set(eps) == set(keys):
            row["score"] = statistics.fmean(s4().z_values(eps, reference).values())
        row.update(state=state, feasible=state == "feasible")
        table[t] = row
    ok = [t for t in TRANSPORTS if table[t]["feasible"]]
    chosen = min(ok, key=lambda t: (table[t]["score"], TRANSPORTS.index(t))) if ok else "T1"
    return {"transport": chosen, "any_feasible": bool(ok), "table": table}


def select_method(episodes: Mapping[str, Mapping[Tuple[str, str, int], Mapping[str, Any]]], order: Sequence[str], reference,
                  failed: Iterable[str] = ()) -> Dict[str, Any]:
    """한 방법의 격자에서 S3 5.5절 선택식(실행 가능성 3항 포함). 교환 완료율 필터는 새 정책에 정의되지 않아 통과로 본다."""
    failed = set(failed)
    keys = sorted(reference)
    records = {n: {"state": s3().feasibility(episodes.get(n, {}), keys, n in failed), "episodes": episodes.get(n, {})}
               for n in order}
    return s3().selection_rule(records, order, reference)


def select_p5(episodes, order: Sequence[str], reference, failed: Iterable[str] = ()) -> Dict[str, Any]:
    """P5의 β 선택: S4 H38 선택과 같은 규칙(실행 가능성 + F-C 생성 바이트 비 1.15 이하, 5절)."""
    return s4().select_h38(episodes, list(order), reference, set(failed))


def report_markdown(result: Mapping[str, Any]) -> str:
    """조정 보고(5.3절): 방법마다 두 전송의 점수와 실행 가능 여부(전송 사전 선택 표)와 선택 결과."""
    def fmt(v):
        return "-" if v is None else (f"{v:.4f}" if isinstance(v, float) else str(v))
    lines = ["# S5 조정 선택 보고", ""]
    for m, pre in (result.get("preselection") or {}).items():
        lines += [f"## {m} 전송 사전 선택", "", "| 전송 | 점수 | 상태 | 선택 |", "|---|---|---|---|"]
        for t, r in pre["table"].items():
            lines.append(f"| {t} | {fmt(r.get('score'))} | {r['state']} | {'선택' if t == pre['transport'] else ''} |")
        lines.append("")
    for m, res in (result.get("selected") or {}).items():
        lines += [f"## {m}: {res['status']}" + (f", 선택 {res['chosen']}" if res.get("chosen") else ""), "",
                  "| 후보 | 상태 | 점수 | SE | Bapp25 정규화 | 검열 |", "|---|---|---|---|---|---|"]
        for n, r in res["table"].items():
            lines.append(f"| {n} | {r['state']} | {fmt(r.get('score'))} | {fmt(r.get('se'))} | "
                         f"{fmt(r.get('bapp25_norm'))} | {fmt(r.get('censored'))} |")
        lines.append("")
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------ 후보 -> 평가 조건, 행 모으기
def candidate_condition(plan: Mapping[str, Any], s4_prereg: Mapping[str, Any], method: str, name: str, cond: str,
                        transport: Optional[str] = None, derived: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """후보와 조건의 평가 조건 사전(``arm_identity_from_setting``의 입력 모양, S4 ``arm_condition``과 같다).

    CUR과 H37은 S4 사전등록의 정의를 그대로 쓰고, P5는 H37 옵션에 β와 모듈 B를 더하며, 새 기준선은 선택한 전송에서 돈다.
    IK-B는 ``derived``(IK-B 옵션)를 받는다. 새 정책은 이 값을 만들 때 ``share.validate_options``를 거치므로 정책이 코드에
    등록되어 있어야 한다."""
    s4m = s4()
    profile = s4_prereg["conditions"][cond]["profile"]
    if method in ("CUR", "H37"):
        return s4m.arm_condition(s4_prereg, method, cond)
    from sim2d_gen3.share import validate_options
    if method == "P5":
        base = s4m.arm_condition(s4_prereg, "H37", cond)
        opts = dict(base.get("share_options") or {})
        opts.update(next(c["options"] for c in plan["methods"]["P5"]["candidates"] if c["name"] == name))
        out = dict(base, share_options=validate_options("hybrid_rah", opts))
        return out
    entry = plan["methods"][method]
    if method == "IKB":
        # 파생 옵션에 계획의 고정 옵션(C3, 상한)을 덧씌운다: 고정 옵션이 이긴다.
        options, share = {**dict(derived or {}), **dict(entry.get("fixed_options") or {})}, SHARE_OF["IK"]
    else:
        options = dict(next(c["options"] for c in entry["candidates"] if c["name"] == name))
        options.update(entry.get("fixed_options") or {})
        share = SHARE_OF[method]
    tr = plan["transports"][transport or "T1"]
    out = {"profile": profile, "protocol": tr["protocol"], "encoding": "compact", "share": share,
           "share_options": validate_options(share, options)}
    if tr["protocol_params"]:
        out["protocol_params"] = dict(tr["protocol_params"])
    return out


# ------------------------------------------------------------------------------------------------ 파일럿 자료 취급(5.5절)
class PilotColumnError(ValueError):
    """파일럿 도구가 허용 열 밖의 열을 읽으려 했다(5.5절 자료 취급)."""


#: 행을 가리키는 식별 열(성능이 아니다).
IDENTITY_COLUMNS = ("condition", "link_profile", "map_id", "seed", "policy", "rules", "split", "arm_id", "share_policy",
                    "protocol")
#: 파일럿별 허용 열(5.5절 자료 취급). (a) R 진입 열, (b) 측정 열, (c) CUR의 D95(도구 안에서만, 보고에는 Q1_c만), (d) 검열과 ``carried``.
ALLOWED_COLUMNS: Dict[str, Tuple[str, ...]] = {
    "a": ("kf_r_entries", "kt_r_entries", "relay_robot_s", "direct_robot_s", "kt_alt_phases", "kf_chain_expiries",
          "kt_chain_expiries", "kf_nonzero_clears", "kt_nonzero_clears", "kt_entry_skipped"),
    "b": ("T_ep", "T_solve", "ik_solves", "ik_all_fit_solves", "ik_zero_capacity_solves", "W"),
    "c": ("d95",),
    "d": ("censored", "carried"),
}
#: 파일럿 (c)가 보고표에 싣는 열(목표 세 조건 D95 원값 36개는 싣지 않는다).
REPORT_FIELDS_C = ("q1", "rule", "s_f", "s_f_per_condition", "pooled_s_f", "n_per_condition", "rows_sha256", "tie")
_SHARE_COLUMNS = frozenset(ALLOWED_COLUMNS["a"]) | {"ik_solves", "ik_all_fit_solves", "ik_zero_capacity_solves"}


def read_columns(row: Mapping[str, Any], pilot: str, columns: Sequence[str], *, decision: Optional[int] = None
                 ) -> Dict[str, Any]:
    """행에서 ``columns``만 읽는다. ``pilot``('a'~'d')의 허용 열과 식별 열 밖의 열이 있으면 :class:`PilotColumnError`(읽지 않는다).
    ``carried``는 ``gen2.checkpoints[str(decision)]``에서 읽는다."""
    if pilot not in ALLOWED_COLUMNS:
        raise PilotColumnError(f"unknown pilot {pilot!r}")
    allowed = set(ALLOWED_COLUMNS[pilot]) | set(IDENTITY_COLUMNS)
    bad = sorted(set(columns) - allowed)
    if bad:
        raise PilotColumnError(f"pilot ({pilot}) may not read columns {bad}; allowed {sorted(ALLOWED_COLUMNS[pilot])}")
    out: Dict[str, Any] = {}
    for c in columns:
        if c == "carried":
            cp = ((row.get("gen2") or {}).get("checkpoints") or {}).get(str(decision))
            out[c] = None if cp is None else cp.get("carried")
        elif c in _SHARE_COLUMNS and c not in row:
            out[c] = ((row.get("gen2") or {}).get("share") or {}).get(c)
        else:
            out[c] = row.get(c)
    return out


def rows_sha256(data: bytes) -> str:
    """원 행 파일(바이트 그대로)의 SHA-256. 보고표에 적고 재사용 때 대조한다."""
    return hashlib.sha256(data).hexdigest()


# ------------------------------------------------------------------------------------------------ (a) R 진입
def r_entry_table(records: Iterable[Mapping[str, Any]], raw_sha256: str) -> Dict[str, Any]:
    """파일럿 (a) 보고표. ``raw_sha256``(원 행 파일의 SHA-256)는 필수이고 64자리 소문자 16진수가 아니면 :class:`PilotReportError`다
    (파일럿 (c), (d)와 같은 규칙, 재감사 N9). ``records``: ``{"setting": "KF00", "transport": "T1", "condition": ..., "row": 결과 행}``.
    칸(설정, 전송, 조건)마다 ``episodes``, ``episodes_with_entry``(R 진입이 1 이상인 에피소드 수), ``entries``(진입 합),
    ``r_time_ratio``(에피소드별 Σrelay_robot_s / Σ(relay_robot_s + direct_robot_s)의 평균, 분모 0이면 0)와 보고용 합계를 낸다.
    허용 열만 읽는다. 모든 칸에 "전송 T1 기준" 주석은 호출 쪽 표에 적는다(첫 설정만 두 전송에서 돈다)."""
    raw_sha256 = require_rows_sha256(raw_sha256)
    cells: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
    for rec in records:
        setting, transport, cond = rec["setting"], rec["transport"], rec["condition"]
        entry_col = "kf_r_entries" if setting.startswith("KF") else "kt_r_entries"
        extra = (("kf_chain_expiries", "kf_nonzero_clears") if setting.startswith("KF")
                 else ("kt_chain_expiries", "kt_nonzero_clears", "kt_alt_phases", "kt_entry_skipped"))
        v = read_columns(rec["row"], "a", (entry_col, "relay_robot_s", "direct_robot_s") + extra)
        entries = int(v[entry_col] or 0)
        relay, direct = float(v["relay_robot_s"] or 0.0), float(v["direct_robot_s"] or 0.0)
        c = cells.setdefault((setting, transport, cond), {"episodes": 0, "episodes_with_entry": 0, "entries": 0,
                                                          "_ratios": [], **{k: 0 for k in extra}})
        c["episodes"] += 1
        c["episodes_with_entry"] += int(entries >= 1)
        c["entries"] += entries
        c["_ratios"].append(relay / (relay + direct) if relay + direct > 0 else 0.0)
        for k in extra:
            c[k] += int(v[k] or 0)
    out_cells = {}
    for key, c in sorted(cells.items()):
        ratios = c.pop("_ratios")
        out_cells["|".join(key)] = dict(c, r_time_ratio=statistics.fmean(ratios))
    return {"pilot": "a", "cells": out_cells, "rows_sha256": raw_sha256,
            "note": "transport T1 basis: only the first setting of a method runs on both transports"}


def r_entry_rule(table: Mapping[str, Any]) -> Dict[str, Any]:
    """파일럿 (a)의 사전 지정 규칙(서술 통계만, 격자는 어떤 경우에도 바꾸지 않는다). KF 또는 KT의 **첫 설정**(``KF00``, ``KT00``)이
    어느 전송에서든 목표 세 조건 중 하나의 에피소드 모두에서 R 진입이 0이면 그 사실을 플래그로 돌려준다(결과 문서가 사실과
    표를 적는다). 진입이 한두 번이면 해당하지 않으며 그 경우를 읽도록 ``r_time_ratio``가 표에 있다."""
    flags = []
    for key, c in (table.get("cells") or {}).items():
        setting, transport, cond = key.split("|")
        if setting not in ("KF00", "KT00") or cond not in TARGET_CONDITIONS:
            continue
        if c["episodes"] >= 1 and c["episodes_with_entry"] == 0:
            flags.append({"setting": setting, "transport": transport, "condition": cond, "episodes": c["episodes"],
                          "r_time_ratio": c["r_time_ratio"],
                          "statement": f"{setting} on {transport} never entered the R phase in any of the {c['episodes']} "
                                       f"episodes of {cond}"})
    return {"flags": flags, "grid_changed": False}


# ------------------------------------------------------------------------------------------------ (b) IK 풀이 시간
IK_R_LIMIT = 2.0                  # 초안 값(5.5절 (b) 규칙)
IK_W_CAP_FROM, IK_W_CAP_TO = 4096, 1024
IK_SETTINGS = ("c0.5_p5", "c0.5_p1", "c1.0_p5", "c1.0_p1")     # 시운전 네 설정(묶음 50). 대체 뒤에는 p1 대신 p2
IK_BASELINE = "KF00"


def ik_time_tables(measurements: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    """파일럿 (b) 보고표. 항목: ``{"setting", "condition", "T_ep", "T_solve", "ik_solves", ...}``(``setting``이 ``KF00``이면 기준).
    조건 c와 설정 S마다 풀이당 평균 s̄_c(S) = ΣT_solve / Σik_solves(초)와 비 r_c(S) = mean T_ep(S) / mean T_ep(KF00)를 낸다.
    ``max_w``는 측정한 풀이 중 단위 수 W의 최댓값이다. 허용 열만 읽는다."""
    by: Dict[Tuple[str, str], List[Mapping[str, Any]]] = {}
    max_w = 0
    for m in measurements:
        v = read_columns(m, "b", ("T_ep", "T_solve", "ik_solves", "ik_all_fit_solves", "ik_zero_capacity_solves", "W"))
        by.setdefault((m["setting"], m["condition"]), []).append(v)
        max_w = max([max_w] + [int(w) for w in (v["W"] or [])])
    conds = sorted({c for _s, c in by})
    s_bar: Dict[str, Dict[str, Optional[float]]] = {}
    ratio: Dict[str, Dict[str, float]] = {}
    for (setting, cond), vs in sorted(by.items()):
        if setting == IK_BASELINE:
            continue
        base = by.get((IK_BASELINE, cond))
        if not base:
            raise ValueError(f"no {IK_BASELINE} reference measurement for condition {cond}")
        solves = sum(int(x["ik_solves"] or 0) for x in vs)
        s_bar.setdefault(setting, {})[cond] = (sum(float(x["T_solve"] or 0.0) for x in vs) / solves) if solves else None
        ratio.setdefault(setting, {})[cond] = (statistics.fmean(float(x["T_ep"]) for x in vs)
                                               / statistics.fmean(float(x["T_ep"]) for x in base))
    return {"pilot": "b", "conditions": conds, "s_bar": s_bar, "r": ratio, "max_w": max_w}


def ik_period_rule(ratio: Mapping[str, Mapping[str, float]], max_w: int, stage: str = "initial",
                   limit: float = IK_R_LIMIT) -> Dict[str, Any]:
    """파일럿 (b)의 조건별 비 규칙(5.5절). ``ratio[설정][조건] = r_c``, 설정 이름은 이름 끝이 ``_p<period_s>``인 것만 판정에 든다.

    * ``stage="initial"``(``period_s`` {5, 1}, 용량 단위 상한 4096): ``period_s`` 1의 설정(c 0.5, c 1.0)을 모두 보아 7조건 r_c의
      최댓값이 ``limit`` 이하이면 ``keep``. 넘으면 측정한 풀이 중 W가 1,024를 넘은 것이 있을 때만 ``lower_cap_and_remeasure``
      (상한 4096 -> 1024, period 1 두 설정 28 에피소드 재측정). W가 없으면 이 단계를 건너뛰고 ``period_fallback``(``period_s``
      {5, 1} -> {5, 2}, period 2 두 설정 28 에피소드 재측정, 총괄에게 알림).
    * ``stage="after_cap"``(상한을 낮춘 뒤 period 1 재측정): 넘지 않으면 ``keep_lowered_cap``, 넘으면 ``period_fallback``.
    * ``stage="after_period2"``(period 2 재측정): 넘지 않으면 ``keep_period_2``, 넘으면 격자를 더 바꾸지 않고
      ``recompute_evaluation_time``(측정한 r_c로 평가 시간을 다시 계산해 총괄에게 알림).
    돌려주는 사전의 ``r_max``는 판정에 쓴 최댓값이다(두 설정 중 큰 쪽이 정한다)."""
    period = {"initial": 1, "after_cap": 1, "after_period2": 2}.get(stage)
    if period is None:
        raise ValueError(f"unknown stage {stage!r}")
    names = [s for s in ratio if s.endswith(f"_p{period}")]
    if len(names) < 1:
        raise ValueError(f"no period_s {period} setting in the ratio table")
    r_max = max(float(v) for s in names for v in ratio[s].values())
    over = r_max > limit
    out: Dict[str, Any] = {"stage": stage, "r_max": r_max, "limit": limit, "settings": sorted(names), "grid_changed": False,
                           "notify": False, "remeasure_episodes": 0}
    if stage == "initial":
        if not over:
            return dict(out, action="keep")
        if int(max_w) > IK_W_CAP_TO:
            return dict(out, action="lower_cap_and_remeasure", cap=IK_W_CAP_TO, remeasure_episodes=28)
        return dict(out, action="period_fallback", periods=list(IK_PERIODS_FALLBACK), grid_changed=True, notify=True,
                    remeasure_episodes=28, skipped_cap_step=True)
    if stage == "after_cap":
        if not over:
            return dict(out, action="keep_lowered_cap", cap=IK_W_CAP_TO)
        return dict(out, action="period_fallback", periods=list(IK_PERIODS_FALLBACK), grid_changed=True, notify=True,
                    remeasure_episodes=28)
    if not over:
        return dict(out, action="keep_period_2", periods=list(IK_PERIODS_FALLBACK), grid_changed=True, notify=True)
    return dict(out, action="recompute_evaluation_time", notify=True)


# ------------------------------------------------------------------------------------------------ (c) CUR 기준 실행과 s_f
S_F_FACTOR = 0.25
CENSORED_D95 = 1200
CUR_PILOT_PER_CONDITION = 12                                                      # 파일럿 (c): 목표 조건마다 CUR 12 에피소드


def q1_nearest_rank(values: Sequence[float]) -> float:
    """하위 사분위(최근순위법): 정렬한 값의 ceil(0.25 n)번째(12개면 작은 쪽 세 번째)."""
    xs = sorted(values)
    if not xs:
        raise ValueError("no values")
    return xs[max(1, math.ceil(0.25 * len(xs))) - 1]


def _round_s_f(x: float) -> Tuple[int, bool]:
    """반올림 ``floor(x + 0.5)``(half-up, 사전등록 ``rounding``: 정확히 .5이면 올림)와 그 동점 여부(구현 감사 m7).
    파이썬 내장 ``round``는 .5에서 짝수 쪽으로 가서(22.5 -> 22) 사전등록과 어긋난다. 분수로 정확히 계산해 부동소수 오차를 피한다."""
    exact = Fraction(x)
    return int((exact + Fraction(1, 2)) // 1), (exact - (exact // 1)) == Fraction(1, 2)


def s_f_rule(d95_by_condition: Mapping[str, Sequence[int]], factor: float = S_F_FACTOR) -> Dict[str, Any]:
    """4.2절 ``s_f`` 규칙(m9). ``d95_by_condition``: 목표 세 조건마다 CUR 12개의 D95(검열된 에피소드는 지평 1200).

    단일 값 s_f = floor(0.25 x 36개의 중앙값 + 0.5)(half-up). 조건 c마다 Q1_c(최근순위법)를 구하고 세 조건 모두 s_f < Q1_c이면
    ``rule`` = ``single``(단일 s_f), 하나라도 어긋나면 ``rule`` = ``per_condition``이고 조건별 s_f_c = floor(0.25 x 그 조건
    중앙값 + 0.5)의 표를 쓴다. ``tie``는 어느 반올림이 정확히 .5였는지(half-up으로 올린 경우)를 적는다."""
    if sorted(d95_by_condition) != sorted(TARGET_CONDITIONS):
        raise ValueError(f"need exactly the target conditions {TARGET_CONDITIONS}")
    short = {c: len(d95_by_condition[c]) for c in TARGET_CONDITIONS if len(d95_by_condition[c]) != CUR_PILOT_PER_CONDITION}
    if short:                                                                     # 재감사 N7: 조건마다 정확히 12개(중앙값과 Q1의 전제)
        raise ValueError(f"need exactly {CUR_PILOT_PER_CONDITION} D95 values per target condition, got {short}")
    vals = {c: [min(int(v), CENSORED_D95) for v in d95_by_condition[c]] for c in TARGET_CONDITIONS}
    pooled = [v for c in TARGET_CONDITIONS for v in vals[c]]
    pooled_s_f, tie = _round_s_f(factor * statistics.median(pooled))
    q1 = {c: q1_nearest_rank(vals[c]) for c in TARGET_CONDITIONS}
    out: Dict[str, Any] = {"q1": q1, "pooled_s_f": pooled_s_f, "n_per_condition": {c: len(vals[c]) for c in TARGET_CONDITIONS}}
    if all(pooled_s_f < q1[c] for c in TARGET_CONDITIONS):
        return dict(out, rule="single", s_f=pooled_s_f, s_f_per_condition=None, tie=tie)
    table, ties = {}, []
    for c in TARGET_CONDITIONS:
        table[c], t = _round_s_f(factor * statistics.median(vals[c]))
        ties.append(t)
    return dict(out, rule="per_condition", s_f=None, s_f_per_condition=table, tie=tie or any(ties))


class PilotReportError(ValueError):
    """파일럿 (c)/(d) 보고에 원 행 파일의 SHA-256이 없거나 모양이 틀렸다(구현 감사 m8)."""


def require_rows_sha256(value: Any) -> str:
    """보고가 적을 원 행 파일 해시: 64자리 소문자 16진수가 아니면 :class:`PilotReportError`(없으면 보고를 만들지 않는다)."""
    if not isinstance(value, str) or len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
        raise PilotReportError(f"the pilot report needs rows_sha256 = SHA-256 (64 lowercase hex) of the raw row file, got {value!r}")
    return value


def cur_pilot_report(rows: Sequence[Mapping[str, Any]], raw_sha256: Optional[str] = None) -> Dict[str, Any]:
    """파일럿 (c) 보고. 목표 세 조건의 행에서 ``d95``만 읽고(허용 열) 보고에는 조건별 Q1_c, 규칙 판정, ``s_f``만 싣는다
    (36개 원값은 싣지 않는다). ``raw_sha256``(원 행 파일의 SHA-256)가 없으면 :class:`PilotReportError`: 재사용 때 대조할
    해시가 보고에 없으면 보고를 만들지 않는다(m8)."""
    sha = require_rows_sha256(raw_sha256)
    d95 = {c: [] for c in TARGET_CONDITIONS}
    for r in rows:
        prof = r.get("link_profile")
        if prof in d95:
            d95[prof].append(int(read_columns(r, "c", ("d95",))["d95"]))
    res = s_f_rule(d95)
    return {"pilot": "c", **{k: res[k] for k in REPORT_FIELDS_C if k in res}, "rows_sha256": sha}


def s_f_table(report_c: Mapping[str, Any]) -> Dict[str, int]:
    """파일럿 (c) 보고의 ``s_f``를 조건별 표로 푼다: ``single``이면 세 조건이 같은 값, ``per_condition``이면 보고의 표."""
    if report_c.get("rule") == "single":
        return {c: int(report_c["s_f"]) for c in TARGET_CONDITIONS}
    if report_c.get("rule") == "per_condition":
        return {c: int(report_c["s_f_per_condition"][c]) for c in TARGET_CONDITIONS}
    raise PilotReportError(f"pilot (c) report has no usable rule: {report_c.get('rule')!r}")


def f1_cur_pilot_report(rows: Sequence[Mapping[str, Any]], s_f_by_condition: Mapping[str, int],
                        raw_sha256: Optional[str] = None) -> Dict[str, Any]:
    """파일럿 (d) 보고: 조건마다 검열된 에피소드 수와 ``s_f``_c + 10 시점의 ``carried``가 참인 에피소드 수(D95 값은 싣지 않는다).
    ``raw_sha256``(원 행 파일의 SHA-256)가 없으면 :class:`PilotReportError`(m8). 보고에 ``rows_sha256``을 싣는다."""
    sha = require_rows_sha256(raw_sha256)
    out: Dict[str, Dict[str, int]] = {c: {"episodes": 0, "censored": 0, "carried_true": 0} for c in TARGET_CONDITIONS}
    for r in rows:
        c = r.get("link_profile")
        if c not in out:
            continue
        v = read_columns(r, "d", ("censored", "carried"), decision=int(s_f_by_condition[c]) + 10)
        out[c]["episodes"] += 1
        out[c]["censored"] += int(bool(v["censored"]))
        out[c]["carried_true"] += int(v["carried"] is True)
    return {"pilot": "d", "conditions": out, "s_f_by_condition": {c: int(s_f_by_condition[c]) for c in TARGET_CONDITIONS},
            "rows_sha256": sha}


def reuse_cur_pilot_rows(report: Mapping[str, Any], data: bytes, plan: Mapping[str, Any],
                         source: Optional[str] = None) -> Dict[str, Any]:
    """조정 본 실행이 CUR 파일럿(c)의 84 에피소드를 CUR 정규화 기준 행으로 재사용해도 되는지(5.5절 (c) 재사용, 자료 취급).

    확인: (1) 행 파일의 SHA-256이 보고표의 값과 같다, (2) 모든 행이 조정 행 검사(``check_tune_row``)를 통과한다, (3) (조건, 지도,
    시드) 키가 계획의 84개와 정확히 같다(중복, 누락, 여분 없음), (4) 모든 행이 CUR 팔(기본 ``all_pairs``, 팔 키 없음)이다.
    ``source``를 주면 ``arm_id``를 다시 계산해 대조한다. 하나라도 통과하지 못하면 ``reusable`` = False이고 본 실행에서 다시 돌며
    합계에 ``extra_episodes`` = 84가 더해진다. 통과하면 ``rows``를 돌려준다."""
    problems: List[str] = []
    want_sha = report.get("rows_sha256")
    got = rows_sha256(data)
    if not want_sha or got != want_sha:
        problems.append(f"row file sha256 {got} differs from the pilot report {want_sha}")
    rows: List[Dict[str, Any]] = []
    for n, line in enumerate(data.decode("utf-8").splitlines()):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError:
                problems.append(f"row {n}: not valid JSON")
    keys = []
    for n, r in enumerate(rows):
        bad = check_row(plan, r) if isinstance(r, dict) else "not an object"
        if bad:
            problems.append(f"row {n}: {bad}")
            continue
        share = ((r.get("gen2") or {}).get("share") or {}).get("policy")
        if share != "all_pairs" or any(k in r for k in ("arm_id", "arm_identity", "share_policy", "share_options")):
            problems.append(f"row {n}: not a CUR (all_pairs) row")
        elif source is not None:
            aid, why = s3().row_arm_id(r, source)
            if why:
                problems.append(f"row {n}: {why}")
        keys.append((r.get("link_profile"), r.get("map_id"), r.get("seed")))
    want_keys = sorted(expected_keys(plan))
    if len(set(keys)) != len(keys):
        problems.append("duplicate (condition, map, seed) keys")
    if sorted(set(keys)) != want_keys:
        problems.append(f"key set differs from the plan's {len(want_keys)} keys ({len(set(keys))} distinct present)")
    ok = not problems
    return {"reusable": ok, "problems": problems, "rows": rows if ok else None, "extra_episodes": 0 if ok else 84}


# ------------------------------------------------------------------------------------------------ CLI
def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S5 tuning plan tool (spec 5.1-5.5)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="check the frozen plan, or rewrite it from the code constants with --write")
    p.add_argument("--write", action="store_true")
    p.add_argument("--path", default=str(PLAN_PATH))
    p.add_argument("--from-pilot-b", action="store_true",
                   help="with --write: take the IK period grid and unit cap from phase2_freeze.pilot_reports.b.effective")
    p.add_argument("--prereg", default=str(PREREG_PATH))
    args = ap.parse_args(argv)
    path = Path(args.path)
    if args.from_pilot_b and not args.write:
        print("FAIL: --from-pilot-b only works with --write", file=sys.stderr)
        return 2
    if args.write:
        if args.from_pilot_b:
            try:
                periods, dp = pilot_b_choice(Path(args.prereg))
            except PlanError as exc:
                print(f"FAIL: {exc}", file=sys.stderr)
                return 1
            text = plan_text(build_plan(periods, dp))
        else:
            # 파일럿 (b) 결정이 기본 격자와 다르면 기본 격자로 덮어쓰지 않는다(조정 감사 N6)
            try:
                chosen = pilot_b_choice(Path(args.prereg))
            except (PlanError, OSError, ValueError):
                chosen = None
            if chosen is not None and chosen != (IK_PERIODS, IK_DP_MAX_UNITS):
                print(f"FAIL: pilot (b) decided periods {chosen[0]} and cap {chosen[1]}; use --write --from-pilot-b", file=sys.stderr)
                return 1
            text = plan_text(build_plan())
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {path}; set PLAN_SHA256 = {normalized_sha256(text.encode('utf-8'))!r}")
        return 0
    try:
        plan = load_plan(path)
    except PlanError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    print(f"PASS: {path.name}; runs {plan['runs']['total']}, episodes {plan['episodes']['total']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
