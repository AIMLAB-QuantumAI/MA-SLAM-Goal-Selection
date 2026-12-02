"""[Gen.3.7] 기준선 조정의 F-A 선별, 후보 격자, 조정 계획 동결, 공통 선택식. 명세
`docs/research/proposal/20261201_s2_baseline_fidelity_spec.md` 11절(v3.1)과 20.2절, 감사 A-I1 B6.

- ``max_control_sizes()``: 20.2절 제어 메시지의 최대 크기를 실제 인코더(``sim2d.comm.encode_message``, PLAN은 JSON 봉투)로
  다시 계산한다. 제안 syncb 블록 요약은 ``SyncBlockPolicy._summary_payload``로 160 x 240 지도에서 계산한다.
- ``fa_load(...)``: 11.1절 부하식(초/초). 1.0을 넘으면 실행하지 않는다(MOCHA형 최대 헤더 수 경계 후보 두 개는 예외).
- ``candidate_grid(method)``: 11.4절 동결 순서의 후보 옵션 목록(MARBLE 18, MOCHA 18, δ 15, Shi 18, syncb 9).
- ``build_tuning_plan()``, ``load_tuning_plan()``: 조정 계획(``TUNING_PLAN_PATH``)을 만들고 읽는다. 계획은 방법별 후보 이름,
  옵션, F-A 판정과 동결 순서, 선택 대상 팔의 공유 설정, train_v2 정렬 앞 6장(파일 해시와 계열)과 시드 {0, 1}, 조건
  (R1, rate1e4, ``e2e_message_arq``, compact, 16대, 지평 1200, 25결정 시점 기록)을 담는다. 파일 내용의 줄바꿈 정규화 해시를
  ``TUNING_PLAN_SHA256``으로 고정한다.
- ``select(candidates)``, ``feasibility(episodes)``: 공용 선택식(이름 유지). 호출자가 동결 순서의 에피소드 목록을 넘긴다.
- ``select_method(method, rows, failures)``: 운영 선택. 원 평가 행(``eval_suite`` 출력)을 계획에서 계산한 팔 식별자로 후보에
  대응시키고(:func:`check_tune_row`: 팔 정체 재해시와 소스, 지정 옵션과 정책이 실제로 쓰는 유효 옵션, 규약 설정과 프로필
  해시, 조건, 지도), 후보마다 유일한 12키, 재실행·실패 장부, 검열과 지평의 일치, 25결정 바이트의 형·범위·출처를 대조한 뒤
  ``selection_rule``(11.2절 실행 가능성, 11.3절 선택식)을 적용한다. 동률 순서는 계획의 동결 순서이며 입력 순서와 무관하다.
  무효 입력은 ``INVALID``로 끝나고 선택하지 않는다.

MARBLE형, MOCHA형, Shi형 모듈의 ``OPTION_SCHEMA`` 키 이름은 아래 ``GRID_KEYS``와 같아야 한다(구현할 때 이 표를 따른다).

사용:
    python scripts/gen3/tune_select.py write-plan [PATH]
    python scripts/gen3/tune_select.py select --method M --rows A.jsonl[,B.jsonl] [--failures F.json] [--out OUT.json]
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RATE_REF = 1e4                      # 조정 조건 rate1e4(비트/초)
F_REF = 6                           # 기준 접촉 수(11.1절)
SECONDS_PER_DECISION = 5.0          # 결정 1 = 마이크로스텝 5 x 1초
MAP_HW = (160, 240)
N_SOURCES = 16
HORIZON = 1200
TUNE_EPISODES = 12                  # train_v2 정렬 앞 6장 x 시드 {0, 1}
TUNE_SEEDS = (0, 1)
TUNE_MAPS = 6
MAX_CENSORED = 2
CHECKPOINT = 25                     # 25결정 시점 기록(C11)
#: 11.3절 실행 가능성 필터(감사 A-I2 M4, 총괄 결정): 교환 완료율(12.3절 정의) 0.50 이상. G2 FAIL-XCHG와 같은 문턱.
EXCHANGE_LIMIT = 0.50
#: 교환 완료율이 정의되는 방법(``gen2.share.exchange_completion``을 기록하는 기준선). 그 밖의 방법(현행 ``all_pairs``, 제안
#: Relay 계열)은 필터를 통과한 것으로 본다.
EXCHANGE_METHODS = ("marble_diff", "mocha_pull", "delta_crdt", "shi_ogm_sync")

#: 방법별 후보 옵션 키(정책 ``OPTION_SCHEMA`` 이름).
GRID_KEYS = {
    "marble_diff": ("advert_s", "diff_s", "scope"),
    "mocha_pull": ("topic", "sync_s", "insert_s"),
    "delta_crdt": ("period_s", "gc", "gc_period_s"),
    "shi_ogm_sync": ("request_s", "theta_fb", "package_s"),
    "neighbor_relay_syncb": ("block", "sync_period"),
}
MOCHA_TOPIC_HEADERS = {"full": 16, "tile32": 640, "tile16": 2400}
MOCHA_BOUNDARY = {("tile32", 20.0), ("tile16", 40.0)}        # 최대 헤더 수 경계 후보(11.1절)
SYNCB_SUMMARY_BYTES = {4: 475, 8: 175, 16: 104}              # 11.1절 표(``test_fa_loads_table``이 인코더로 확인)

# ------------------------------------------------------------------------------------------------ 조정 계획(B6)
TUNING_PLAN_PATH = ROOT / "docs" / "research" / "proposal" / "20261201_s2_plan_tuning.json"
#: 조정 계획 파일의 줄바꿈 정규화(CRLF -> LF) SHA-256. 계획을 바꾸면 이 값과 시험 고정값이 함께 바뀐다.
TUNING_PLAN_SHA256 = "db98846ac9016213da26edae1b64dae31096d994858db9d80a7720e04f34191d"
TUNING_PLAN_FORMAT = "s2_tuning_plan_v1"
TUNE_SPLIT = "train_v2"
TUNE_AGENTS = 16
#: 11.3절 조정 조건(모든 방법 공통).
TUNE_CONDITION = {"policy": "r1_local_window", "rules": "off", "profile": "rate1e4", "protocol": "e2e_message_arq",
                  "encoding": "compact", "representation": "compact", "queue": "fifo"}
#: 방법 이름 = 공유 정책 이름. 기준선은 1홉 메시지를 direct로(정책 규칙), 제안 syncb는 direct 없음(21절).
METHOD_DIRECT = {"marble_diff": True, "mocha_pull": True, "delta_crdt": True, "shi_ogm_sync": True,
                 "neighbor_relay_syncb": False}

ArmIdFn = Callable[[Dict[str, Any], str], str]


class PlanError(ValueError):
    """동결 계획 파일이 없거나 고정 해시·구조와 다르다."""


# ------------------------------------------------------------------------------------------------ 최대 크기
def _plan_bytes(payload: Dict[str, Any]) -> int:
    from sim2d import comm as _comm
    m = _comm.Message(_comm.MessageKind.PLAN, 15, 15, 14, 2 ** 32 - 1, 0.0, payload)
    return len(_comm.encode_message(m))


def _b64(nbytes: int) -> str:
    return base64.b64encode(b"\xff" * nbytes).decode("ascii")


def max_control_sizes() -> Dict[str, int]:
    """20.2절 표의 최대 크기(바이트). 출처 16, 구간 n = 8, 거래 번호 65535, ``n`` = 2^32 - 1."""
    x, n = 65535, 2 ** 32 - 1
    out = {
        "marble_advert": _plan_bytes({"b": "mb", "t": "bc", "z": _b64(N_SOURCES * (4 + 8 * 4))}),
        "marble_request": _plan_bytes({"b": "mb", "t": "rq", "z": _b64(N_SOURCES * (2 + 8 * 4))}),
        "mocha_list_request": _plan_bytes({"b": "mo", "t": "hl?", "x": x}),
        "mocha_header_request": _plan_bytes({"b": "mo", "t": "rq", "x": x, "z": _b64(6)}),
        "mocha_end": _plan_bytes({"b": "mo", "t": "end", "x": x}),
        "mocha_endack": _plan_bytes({"b": "mo", "t": "endack", "x": x}),
        "mocha_abort": _plan_bytes({"b": "mo", "t": "abort", "x": x}),
        "dcrdt_ack": _plan_bytes({"b": "dc", "t": "ack", "n": n}),
        "shi_request": _plan_bytes({"b": "sh", "t": "req", "z": _b64(N_SOURCES * (7 + 8 * 4))}),
    }
    for topic, headers in MOCHA_TOPIC_HEADERS.items():
        out[f"mocha_list_{topic}"] = _plan_bytes({"b": "mo", "t": "hl", "x": x, "z": _b64(6 * headers)})
    return out


def syncb_summary_bytes(block: int, hw: Tuple[int, int] = MAP_HW) -> int:
    """제안 syncb 블록 요약 한 개의 전송 크기(실제 정책의 페이로드와 실제 인코더)."""
    from types import SimpleNamespace

    from sim2d import comm as _comm
    from sim2d_gen3.share import SyncBlockPolicy
    from sim2d_gen3.transport import encode_compact
    pol = SyncBlockPolicy(1, block=block)
    env = SimpleNamespace(beliefs=np.zeros((1,) + tuple(hw), dtype=np.int8), UNKNOWN=0)
    payload = pol._summary_payload(env, 0)
    m = _comm.Message(_comm.MessageKind(pol.SUMMARY_KIND), 0, 0, 1, 1, 0.0, payload)
    return len(encode_compact(m))


# ------------------------------------------------------------------------------------------------ F-A
def fa_load(method: str, sizes: Optional[Dict[str, int]] = None, **opt: Any) -> float:
    """11.1절 부하(초/초, r = 1e4, 팬아웃 F_REF). 주기 제어가 없는 방법은 0."""
    s = sizes or max_control_sizes()
    k = 8.0 * F_REF / RATE_REF
    if method == "marble_diff":
        return s["marble_advert"] * k / float(opt["advert_s"])
    if method == "mocha_pull":
        per_session = s[f"mocha_list_{opt['topic']}"] + s["mocha_endack"] + s["mocha_list_request"] + s["mocha_end"]
        return per_session * k / float(opt["sync_s"])
    if method == "shi_ogm_sync":
        return s["shi_request"] * k / float(opt["request_s"])
    if method == "neighbor_relay_syncb":
        return SYNCB_SUMMARY_BYTES[int(opt["block"])] * k / (float(opt["sync_period"]) * SECONDS_PER_DECISION)
    if method == "delta_crdt":
        return 0.0
    raise KeyError(method)


def fa_verdict(method: str, opt: Dict[str, Any], sizes: Optional[Dict[str, int]] = None) -> str:
    """``pass``, ``boundary``(MOCHA형 경계 후보, 실행함) 또는 ``excluded``."""
    if method == "mocha_pull" and (opt["topic"], float(opt["sync_s"])) in MOCHA_BOUNDARY:
        return "boundary"
    return "pass" if fa_load(method, sizes, **opt) <= 1.0 else "excluded"


# ------------------------------------------------------------------------------------------------ 격자
def _raw_grid(method: str) -> List[Dict[str, Any]]:
    if method == "marble_diff":
        return [{"advert_s": float(b), "diff_s": float(d), "scope": sc}
                for b in (5, 10, 20) for d in (5, 10, 20) for sc in ("hop1", "component")]
    if method == "mocha_pull":
        return [{"topic": tp, "sync_s": float(t), "insert_s": float(ins)}
                for tp in ("full", "tile32", "tile16") for t in (10, 20, 40, 120) for ins in (1, 5)]
    if method == "delta_crdt":
        out = []
        for ts in (1, 2, 5, 10, 20):
            out.append({"period_s": float(ts), "gc": "same", "gc_period_s": 30.0})
            out.append({"period_s": float(ts), "gc": "fixed", "gc_period_s": 30.0})
            out.append({"period_s": float(ts), "gc": "off", "gc_period_s": 30.0})
        return out
    if method == "shi_ogm_sync":
        return [{"request_s": float(r), "theta_fb": th, "package_s": float(tl)}
                for r in (5, 10, 20) for th in ("8", "32", "inf") for tl in (1, 5)]
    if method == "neighbor_relay_syncb":
        return [{"block": b, "sync_period": float(p)} for b in (4, 8, 16) for p in (5, 10, 20)]
    raise KeyError(method)


def candidate_grid(method: str, sizes: Optional[Dict[str, int]] = None) -> List[Dict[str, Any]]:
    """동결 순서의 실행 후보(F-A 제외 칸은 빠짐). 각 항목 = 옵션 사전."""
    s = sizes or max_control_sizes()
    return [o for o in _raw_grid(method) if fa_verdict(method, o, s) != "excluded"]


def candidate_name(method: str, k: int) -> str:
    """동결 순서 ``k``(0부터)의 후보 이름."""
    return f"{method}/{int(k):02d}"


# ------------------------------------------------------------------------------------------------ 계획 파일
def normalized_sha256(data: bytes) -> str:
    """줄바꿈 정규화(CRLF -> LF) 내용 해시. Windows 체크아웃의 자동 CRLF 변환이 고정 해시를 깨지 않게 한다."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def dump_plan(plan: Dict[str, Any]) -> str:
    return json.dumps(plan, ensure_ascii=True, indent=1, sort_keys=True) + "\n"


def suite_map_records(split: str, count: Optional[int] = None) -> Tuple[List[Dict[str, Any]], str]:
    """지도 스위트에서 ``split``의 ``map_id`` 정렬 지도 기록(앞 ``count``장)과 카탈로그 해시."""
    from sim2d_gen3.map_suite import load_suite_catalog
    cat = load_suite_catalog()
    ids = sorted(cat.ids(split))
    if count is not None:
        ids = ids[:count]
    maps = [{"map_id": m, "family": str(cat.records[m]["family"]),
             "prepared_sha256": str(cat.records[m]["prepared_sha256"])} for m in ids]
    return maps, str(cat.catalog_sha256["catalog.json"])


def setting_of(method: str, options: Dict[str, Any]) -> Dict[str, Any]:
    """선택 대상 팔의 공유 설정(팔 식별자 재계산의 입력)."""
    return {"share": method, "options": dict(sorted(options.items())), "protocol": TUNE_CONDITION["protocol"],
            "encoding": TUNE_CONDITION["encoding"], "representation": TUNE_CONDITION["representation"],
            "queue": TUNE_CONDITION["queue"], "direct": METHOD_DIRECT[method]}


def build_tuning_plan() -> Dict[str, Any]:
    """11절 조정 계획. 지도 스위트와 실제 인코더에서 다시 만든다(``test_tuning_plan_frozen``이 파일과 대조)."""
    sizes = max_control_sizes()
    maps, cat_sha = suite_map_records(TUNE_SPLIT, TUNE_MAPS)
    methods = {}
    for method in GRID_KEYS:
        cands = []
        for k, o in enumerate(candidate_grid(method, sizes)):
            cands.append({"name": candidate_name(method, k), "options": o, "fa": fa_verdict(method, o, sizes),
                          "fa_load": round(fa_load(method, sizes, **o), 6)})
        methods[method] = {"setting": {k: v for k, v in setting_of(method, {}).items() if k != "options"},
                           "candidates": cands}
    return {"format": TUNING_PLAN_FORMAT,
            "spec": "docs/research/proposal/20261201_s2_baseline_fidelity_spec.md v3.1 sections 11.1-11.4, 21",
            "split": TUNE_SPLIT, "suite_catalog_sha256": cat_sha, "maps": maps, "seeds": list(TUNE_SEEDS),
            "horizon": HORIZON, "agents": TUNE_AGENTS, "checkpoint_decision": CHECKPOINT,
            "condition": dict(TUNE_CONDITION), "max_censored": MAX_CENSORED, "reruns_per_key": 1,
            "methods": methods}


def load_tuning_plan(path: Path = TUNING_PLAN_PATH) -> Dict[str, Any]:
    """동결 조정 계획. 파일 해시가 ``TUNING_PLAN_SHA256``과 다르거나 구조가 고정값과 다르면 ``PlanError``."""
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise PlanError(f"tuning plan not readable: {exc}") from exc
    sha = normalized_sha256(data)
    if sha != TUNING_PLAN_SHA256:
        raise PlanError(f"tuning plan hash {sha} differs from the frozen {TUNING_PLAN_SHA256}")
    plan = json.loads(data.decode("utf-8"))
    _check_tuning_plan(plan)
    return plan


def _check_tuning_plan(plan: Dict[str, Any]) -> None:
    if plan.get("format") != TUNING_PLAN_FORMAT or plan.get("split") != TUNE_SPLIT:
        raise PlanError("tuning plan format or split differs")
    if plan.get("seeds") != list(TUNE_SEEDS) or plan.get("horizon") != HORIZON or plan.get("agents") != TUNE_AGENTS:
        raise PlanError("tuning plan seeds, horizon or agents differ from section 11.3")
    if plan.get("condition") != TUNE_CONDITION or plan.get("checkpoint_decision") != CHECKPOINT:
        raise PlanError("tuning plan condition differs from section 11.3")
    maps = plan.get("maps") or []
    ids = [m.get("map_id") for m in maps]
    if len(maps) != TUNE_MAPS or ids != sorted(set(ids)):
        raise PlanError("tuning plan must list six distinct maps in map_id order")
    if set(plan.get("methods") or {}) != set(GRID_KEYS):
        raise PlanError("tuning plan methods differ from GRID_KEYS")
    for method, entry in plan["methods"].items():
        names = [c["name"] for c in entry["candidates"]]
        if names != [candidate_name(method, k) for k in range(len(names))]:
            raise PlanError(f"{method}: candidate names are not in frozen order")
        if any(set(c["options"]) != set(GRID_KEYS[method]) for c in entry["candidates"]):
            raise PlanError(f"{method}: candidate option keys differ from GRID_KEYS")


def frozen_candidates(method: str, plan: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """계획의 후보 목록(동결 순서). 각 항목: ``name``, ``options``, ``fa``, ``fa_load``."""
    plan = plan or load_tuning_plan()
    return list(plan["methods"][method]["candidates"])


def normalized_options(share: str, options: Dict[str, Any]) -> Dict[str, Any]:
    """공유 정책의 옵션 스키마로 정규화(``share.validate_options``). 결과 행의 ``share_options``와 같은 형이다."""
    from sim2d_gen3.share import validate_options
    return dict(validate_options(share, dict(options)))


# ------------------------------------------------------------------------------------------------ 팔 식별자 어댑터
_HARNESS = None


def _harness():
    global _HARNESS
    if _HARNESS is None:
        spec = importlib.util.spec_from_file_location("tune_select_eval_suite", ROOT / "scripts" / "gen3" / "eval_suite.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _HARNESS = mod
    return _HARNESS


def arm_id_for(setting: Dict[str, Any], profile: str, source: Optional[str] = None) -> str:
    """팔 설정과 프로필에서 결과 행의 ``arm_id``를 다시 계산한다(명세 C9).

    공통 쪽 ``sim2d_gen3.share_baselines.arm``의 ``arm_identity_from_setting``을 부른다. ``source``는 팔 소스 해시(없으면
    현재 코드의 ``arm_source_sha256()``)이며, 조정 행을 만든 코드의 동결 해시를 줄 때 쓴다. 그 함수가 없는 옛 판에서는
    평가기와 같은 경로(``make_protocol``, ``protocol_record``, ``profile_hash``, ``arm_identity``)로 구한다."""
    from sim2d_gen3.share_baselines import arm as _arm
    from_setting = getattr(_arm, "arm_identity_from_setting", None)
    if from_setting is not None:
        return str(from_setting(dict(setting), str(profile), source=source)["arm_id"])
    from sim2d_gen3.link_profiles import get_profile, profile_hash
    from sim2d_gen3.transport import protocol_record
    h = _harness()
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r1_local_window", "--seeds", "0",
                                       "--encoding", str(setting["encoding"])])
    proto = h.make_protocol(args, str(setting["protocol"]), str(profile))
    options = setting["options"] if setting["share"] == "all_pairs" else normalized_options(setting["share"], setting["options"])
    return str(_arm.arm_identity(share=setting["share"], share_options=options, protocol_record=protocol_record(proto),
                                 profile=str(profile), profile_hash=profile_hash(get_profile(str(profile))),
                                 info="I0")["arm_id"])


# ------------------------------------------------------------------------------------------------ 원 행 검사(공용)
def is_int(v: Any) -> bool:
    return isinstance(v, (int, np.integer)) and not isinstance(v, (bool, np.bool_))


def is_number(v: Any) -> bool:
    return isinstance(v, (int, float, np.integer, np.floating)) and not isinstance(v, (bool, np.bool_)) \
        and math.isfinite(float(v))


def dig(row: Any, *path: str) -> Any:
    cur = row
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def check_d95_censor(row: Dict[str, Any], horizon: int = HORIZON) -> Optional[str]:
    """D95(1~지평 정수), 검열(참거짓)과 탐색률 궤적의 일치. 검열 행은 궤적 길이가 지평과 같고, 도달 행은 궤적 길이가 D95
    이상이어야 한다(감사 A-I2 M3: ``d95_with_censoring``은 짧은 궤적도 검열로 돌려준다). 문제가 없으면 None, 있으면 사유."""
    from sim2d_gen3.metrics import d95_with_censoring
    d95, cens, trace = row.get("d95"), row.get("censored"), row.get("coverage_trace")
    if not is_int(d95) or not 1 <= int(d95) <= horizon:
        return "d95 is not an integer in 1..horizon"
    if not isinstance(cens, (bool, np.bool_)):
        return "censored is not a bool"
    if not isinstance(trace, (list, tuple)) or not trace or not all(is_number(v) for v in trace):
        return "coverage_trace missing or not finite numbers"
    if (int(d95), bool(cens)) != tuple(d95_with_censoring(trace, horizon, threshold=0.95)):
        return "d95 and censored disagree with coverage_trace at the horizon"
    if bool(cens) and len(trace) != horizon:                  # 감사 A-I2 M3: 조기 중단된 짧은 궤적의 검열 거부
        return "censored row whose coverage_trace is not as long as the horizon"
    if not bool(cens) and len(trace) < int(d95):
        return "coverage_trace is shorter than d95"
    return None


def effective_options(share: str, options: Dict[str, Any]) -> Dict[str, Any]:
    """정책이 실제로 쓰고 ``gen2.share.options``에 기록하는 옵션(감사 A-I2 B-I2-1). 정규화한 지정 옵션으로 정책 인스턴스를
    만들어 그 ``options``를 읽는다. 기존 Relay 계열은 기본값(``cap``, ``near_cells``, ``hold_s``)을 함께 기록하고, 기준선은
    지정한 옵션만 기록한다. 민감도 스위치는 기본값이 아닐 때만 나타나므로 지정하지 않은 스위치가 행에 있으면 다르게 된다."""
    from sim2d_gen3.share import make_policy
    return dict(make_policy(share, TUNE_AGENTS, **normalized_options(share, options)).options)


def recorded_share_options(share: str, options: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """원 행의 ``gen2.share.options`` 기대값. 환경은 정책 ``options``가 비어 있으면 키를 넣지 않는다(``None``)."""
    return effective_options(share, options) or None


_CONDITION_CACHE: Dict[Tuple[str, str, str], Dict[str, Any]] = {}


def expected_condition(profile: str = TUNE_CONDITION["profile"], protocol: str = TUNE_CONDITION["protocol"],
                       encoding: str = TUNE_CONDITION["encoding"]) -> Dict[str, Any]:
    """평가기와 같은 규칙(legacy 사다리 ACK)의 규약 설정(``gen2.protocol_config``와 같은 형)과 프로필 해시."""
    key = (str(profile), str(protocol), str(encoding))
    if key not in _CONDITION_CACHE:
        from sim2d_gen3.link_profiles import get_profile, profile_hash
        from sim2d_gen3.share_baselines.arm import protocol_for
        from sim2d_gen3.transport import protocol_asdict
        _CONDITION_CACHE[key] = {
            "protocol_config": json.loads(json.dumps(protocol_asdict(protocol_for(protocol, profile, encoding)))),
            "profile_hash": str(profile_hash(get_profile(profile)))}
    return _CONDITION_CACHE[key]


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)


def exchange_ok(ex: Any) -> bool:
    """교환 완료율 기록 [분자, 분모]: 비음수 정수 두 개, 분자 ≤ 분모."""
    return (isinstance(ex, (list, tuple)) and len(ex) == 2 and all(is_int(v) for v in ex)
            and 0 <= int(ex[0]) <= int(ex[1]))


def check_tune_row(method: str, row: Dict[str, Any], candidate: Dict[str, Any], source: str) -> Optional[str]:
    """조정 원 행 하나의 정체와 조건(감사 A-I2 B-I2-1, M1). ``candidate``는 행의 ``arm_id``로 찾은 동결 후보, ``source``는
    팔 소스 해시. 문제가 없으면 None, 있으면 사유.

    * ``row["arm_identity"]``를 다시 해시하면 ``row["arm_id"]``이고, 그 ``source``·``share``·``profile``·``share_options``가
      기대값과 같다.
    * ``row["share_options"]``는 정규화한 지정 옵션, ``gen2.share.options``는 정책이 실제로 쓰는 유효 옵션
      (:func:`recorded_share_options`)과 같다.
    * ``gen2.protocol_config``와 ``link_record.profile_hash``가 조정 조건의 값과 같다."""
    from sim2d_gen3.share_baselines.arm import arm_id_of_identity
    norm = normalized_options(method, candidate["options"])
    ident = row.get("arm_identity")
    try:
        if not isinstance(ident, dict) or arm_id_of_identity(ident) != row.get("arm_id"):
            return "arm_identity does not hash to arm_id"
    except ValueError as exc:
        return f"arm_identity invalid: {exc}"
    if (ident.get("source") != source or ident.get("share") != method
            or ident.get("profile") != TUNE_CONDITION["profile"] or ident.get("share_options") != norm):
        return "arm_identity source, share, profile or options differ from the candidate"
    if row.get("share_policy") != method or not isinstance(row.get("share_options"), dict) \
            or row["share_options"] != norm:
        return f"share_policy or share_options differ from candidate {candidate['name']}"
    if dig(row, "gen2", "share", "policy") != method or \
            dig(row, "gen2", "share", "options") != recorded_share_options(method, candidate["options"]):
        return f"gen2.share policy or effective options differ from candidate {candidate['name']}"
    cond = expected_condition()
    if canonical(dig(row, "gen2", "protocol_config")) != canonical(cond["protocol_config"]) \
            or dig(row, "link_record", "profile_hash") != cond["profile_hash"]:
        return "protocol config or profile hash differs from the tuning condition"
    return None


# ------------------------------------------------------------------------------------------------ 선택식
def selection_rule(records: Dict[str, Dict[str, Any]], order: Sequence[str]) -> Dict[str, Any]:
    """11.2절 실행 가능성과 11.3절 선택식. ``records[name]`` = ``{"state": "feasible" | "infeasible" | "censored",
    "episodes": [...], "exchange": [분자 합, 분모 합] 또는 None}``(실행 가능일 때 검증된 12 에피소드: ``map_id``, ``seed``,
    ``d95``, ``bapp25``, ``bctrl25``). ``order``는 계획의 동결 순서이며 모든 이름을 담아야 한다. 동률은 이 순서로 깬다(입력
    순서와 무관).

    실행 가능성 필터(11.3절, 감사 A-I2 M4, 모든 방법 공통): ``exchange``가 있는 후보는 교환 완료율(분자 합 / 분모 합)이
    0.50 이상이어야 선택 대상이다(분모 0이면 미달). ``exchange``가 없거나 None인 후보(완료율이 정의되지 않는 방법)는 통과한
    것으로 본다. 미달 후보의 상태는 ``exchange``이며, 실행 가능 후보가 없으면 ``INFEASIBLE``이다."""
    if sorted(order) != sorted(records) or len(set(order)) != len(order):
        raise ValueError("order must list every candidate exactly once")
    rank = {name: k for k, name in enumerate(order)}
    table: Dict[str, Dict[str, Any]] = {}
    feasible: Dict[str, Dict[Tuple[str, int], Dict[str, Any]]] = {}
    for name in order:
        rec = records[name]
        row: Dict[str, Any] = {"state": rec["state"]}
        if rec.get("episodes"):
            row["censored"] = int(sum(bool(e.get("censored")) for e in rec["episodes"]))
        ex = rec.get("exchange")
        if ex is not None:
            row["exchange"] = [int(ex[0]), int(ex[1])]
            row["exchange_rate"] = (int(ex[0]) / int(ex[1])) if int(ex[1]) else None
            if rec["state"] == "feasible" and (int(ex[1]) == 0 or int(ex[0]) / int(ex[1]) < EXCHANGE_LIMIT):
                row["state"] = "exchange"
        if row["state"] == "feasible":
            eps = rec["episodes"]
            row["score"] = statistics.fmean(float(min(int(e["d95"]), HORIZON)) for e in eps)
            row["bapp25"] = statistics.fmean(float(e["bapp25"]) for e in eps)
            row["bctrl25"] = statistics.fmean(float(e["bctrl25"]) for e in eps)
            feasible[name] = {(str(e["map_id"]), int(e["seed"])): e for e in eps}
        table[name] = row
    if not feasible:
        return {"status": "INFEASIBLE", "chosen": None, "c_star": None, "band": [], "table": table}
    c_star = min(feasible, key=lambda c: (table[c]["score"], rank[c]))
    keys = sorted(feasible[c_star])
    for c in sorted(feasible, key=rank.get):
        if sorted(feasible[c]) != keys:
            raise ValueError(f"candidate {c} does not share the (map, seed) keys of {c_star}")
        if c == c_star:
            table[c]["se"] = 0.0
            continue
        d = [min(int(feasible[c][k]["d95"]), HORIZON) - min(int(feasible[c_star][k]["d95"]), HORIZON) for k in keys]
        table[c]["se"] = statistics.stdev(d) / math.sqrt(len(d))
    band = [c for c in sorted(feasible, key=rank.get) if table[c]["score"] <= table[c_star]["score"] + table[c]["se"]]
    chosen = min(band, key=lambda c: (table[c]["bapp25"], table[c]["bctrl25"], rank[c]))
    return {"status": "SELECTED", "chosen": chosen, "c_star": c_star, "band": band, "table": table}


def _ep_key(e: Dict[str, Any]) -> Tuple[str, int]:
    return (str(e["map_id"]), int(e["seed"]))


def _episode_values_ok(e: Dict[str, Any]) -> bool:
    """선택식 입력 에피소드의 형과 범위: D95는 1~지평 정수, 검열은 참거짓, 25결정 바이트는 0 이상 유한 수."""
    return (is_int(e.get("d95")) and 1 <= int(e["d95"]) <= HORIZON and isinstance(e.get("censored"), (bool, np.bool_))
            and is_int(e.get("seed")) and all(is_number(e.get(k)) and float(e[k]) >= 0 for k in ("bapp25", "bctrl25")))


def feasibility(episodes: Sequence[Dict[str, Any]]) -> str:
    """11.2절(입력 에피소드 목록용 공용 함수). 에피소드 기록: ``map_id``, ``seed``, ``d95``, ``censored``, ``failed``(같은 시드
    재실행까지 실패), ``bapp25``, ``bctrl25``, 선택 ``exchange``([분자, 분모], 있으면 모든 에피소드에). 돌려주는 값:
    ``feasible``, ``infeasible``(실행 실패), ``censored``(검열 3개 이상), ``incomplete``(12개 아님), ``invalid``(형·범위 위반,
    선택 대상 아님). 교환 완료율 필터는 :func:`select`가 :func:`selection_rule`에서 적용한다."""
    if len(episodes) != TUNE_EPISODES or len({_ep_key(e) for e in episodes}) != TUNE_EPISODES:
        return "incomplete"
    if any(bool(e.get("failed")) for e in episodes):
        return "infeasible"
    if not all(_episode_values_ok(e) for e in episodes):
        return "invalid"
    has_ex = [("exchange" in e) for e in episodes]
    if any(has_ex) and not (all(has_ex) and all(exchange_ok(e["exchange"]) for e in episodes)):
        return "invalid"
    if sum(bool(e["censored"]) for e in episodes) > MAX_CENSORED:
        return "censored"
    return "feasible"


def select(candidates: Sequence[Tuple[str, Sequence[Dict[str, Any]]]]) -> Dict[str, Any]:
    """11.3절 공통 선택식(공용 이름 유지). ``candidates`` = [(이름, 에피소드 12개), ...], 목록 순서 = 호출자가 보장하는 동결
    순서. 상태는 :func:`feasibility`, 산식은 :func:`selection_rule`이다. 운영 선택은 계획에서 후보와 순서를 읽는
    :func:`select_method`를 쓴다(감사 A-I1 B6: 이 함수는 이름과 순서를 호출자에게서 받는다)."""
    names = [str(name) for name, _ in candidates]
    if len(set(names)) != len(names):
        raise ValueError("candidate names must be unique")
    records = {}
    for name, eps in candidates:
        state = feasibility(eps)
        ex = None
        if state != "invalid" and eps and all("exchange" in e for e in eps):
            ex = [sum(int(e["exchange"][0]) for e in eps), sum(int(e["exchange"][1]) for e in eps)]
        records[str(name)] = {"state": state, "episodes": list(eps), "exchange": ex}
    return selection_rule(records, names)


def _episode_of(row: Dict[str, Any], method: str = "") -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """검증된 조정 에피소드 기록 또는 무효 사유. 25결정 바이트는 행의 ``gen2.checkpoints["25"]``에서만, 교환 완료율은
    ``gen2.share.exchange_completion``에서만 읽는다(:data:`EXCHANGE_METHODS`는 필수, 그 밖의 방법은 읽지 않는다)."""
    bad = check_d95_censor(row)
    if bad:
        return None, bad
    cp = dig(row, "gen2", "checkpoints", str(CHECKPOINT))
    if not isinstance(cp, dict):
        return None, "checkpoint 25 record missing"
    if not is_int(cp.get("decision")) or int(cp["decision"]) != CHECKPOINT or not isinstance(cp.get("carried"), bool):
        return None, "checkpoint 25 record has a wrong decision or carried flag"
    app, ctrl = cp.get("app_bytes_generated"), cp.get("control_app_bytes")
    if not is_int(app) or not is_int(ctrl) or int(app) < 0 or not 0 <= int(ctrl) <= int(app):
        return None, "checkpoint 25 bytes are not integers with 0 <= control <= app"
    ep = {"map_id": str(row["map_id"]), "seed": int(row["seed"]), "d95": int(row["d95"]),
          "censored": bool(row["censored"]), "bapp25": int(app), "bctrl25": int(ctrl)}
    if method in EXCHANGE_METHODS:
        ex = dig(row, "gen2", "share", "exchange_completion")
        if not exchange_ok(ex):
            return None, "exchange_completion is not [numerator, denominator] non-negative integers with num <= den"
        ep["exchange"] = [int(ex[0]), int(ex[1])]
    return ep, None


def select_method(method: str, rows: Sequence[Dict[str, Any]], failures: Optional[Sequence[Dict[str, Any]]] = None,
                  *, arm_id_fn: Optional[ArmIdFn] = None, arm_source: Optional[str] = None) -> Dict[str, Any]:
    """운영 선택(감사 A-I1 B6, A-I2 B-I2-1·M1). ``rows``는 ``eval_suite``의 원 결과 행(이 방법의 모든 후보, 순서 무관),
    ``failures``는 실행 실패 장부(항목: ``candidate``, ``map_id``, ``seed``, ``attempts``(첫 실행과 같은 시드 재실행의 결과
    목록, ``"failed"`` 또는 ``"ok"``)). ``arm_source``는 조정 행을 만든 코드의 팔 소스 해시(없으면 현재 코드). 돌려주는
    ``status``: ``SELECTED``, ``INFEASIBLE``, ``INVALID``(입력 오류, 선택 없음)."""
    if arm_source is None:
        from sim2d_gen3.share_baselines.arm import arm_source_sha256
        arm_source = arm_source_sha256()
    if arm_id_fn is None:
        def arm_id_fn(setting, profile):
            return arm_id_for(setting, profile, source=arm_source)
    errors: List[str] = []
    out: Dict[str, Any] = {"method": method, "tuning_plan_sha256": TUNING_PLAN_SHA256, "arm_source_sha256": arm_source}
    try:
        plan = load_tuning_plan()
    except PlanError as exc:
        return dict(out, status="INVALID", chosen=None, errors=[str(exc)])
    if method not in plan["methods"]:
        return dict(out, status="INVALID", chosen=None, errors=[f"unknown method {method!r}"])
    cands = frozen_candidates(method, plan)
    order = [c["name"] for c in cands]
    profile = TUNE_CONDITION["profile"]
    settings = {c["name"]: setting_of(method, c["options"]) for c in cands}
    cand_of = {c["name"]: c for c in cands}
    by_id: Dict[str, str] = {}
    for name, st in settings.items():
        aid = arm_id_fn(st, profile)
        if aid in by_id:
            errors.append(f"candidates {by_id[aid]} and {name} have the same arm_id {aid}")
        by_id[aid] = name
    maps = {m["map_id"]: m for m in plan["maps"]}
    keys = [(m, s) for m in sorted(maps) for s in TUNE_SEEDS]
    cond = plan["condition"]
    got: Dict[str, Dict[Tuple[str, int], Dict[str, Any]]] = {n: {} for n in order}
    for k, r in enumerate(rows):
        where = f"row {k}"
        if not isinstance(r, dict):
            errors.append(f"{where}: not an object")
            continue
        name = by_id.get(r.get("arm_id"))
        if name is None:
            errors.append(f"{where}: arm_id {r.get('arm_id')!r} is not a frozen candidate of {method}")
            continue
        bad = check_tune_row(method, r, cand_of[name], arm_source)
        if bad:
            errors.append(f"{where}: {bad}")
            continue
        if (r.get("split") != TUNE_SPLIT or r.get("link_profile") != cond["profile"]
                or r.get("protocol") != cond["protocol"] or r.get("policy") != cond["policy"]
                or r.get("rules") != cond["rules"] or dig(r, "gen2", "transport", "encoding") != cond["encoding"]
                or "protocol_params" in r or r.get("horizon") != HORIZON or r.get("num_agents") != TUNE_AGENTS):
            errors.append(f"{where}: condition differs from the tuning plan")
            continue
        m = maps.get(r.get("map_id"))
        if m is None or r.get("map_sha256") != m["prepared_sha256"] or r.get("map_family") != m["family"]:
            errors.append(f"{where}: map {r.get('map_id')!r} is not a tuning map with the frozen hash and family")
            continue
        if not is_int(r.get("seed")) or int(r["seed"]) not in TUNE_SEEDS:
            errors.append(f"{where}: seed {r.get('seed')!r} is not a tuning seed")
            continue
        key = (str(r["map_id"]), int(r["seed"]))
        if key in got[name]:
            errors.append(f"{where}: duplicate key {key} for {name}")
            continue
        ep, bad = _episode_of(r, method)
        if bad:
            errors.append(f"{where} ({name} {key}): {bad}")
            continue
        got[name][key] = ep
    failed: Dict[str, set] = {n: set() for n in order}
    seen_fail = set()
    for k, f in enumerate(failures or ()):
        where = f"failure {k}"
        if not isinstance(f, dict) or f.get("candidate") not in got:
            errors.append(f"{where}: unknown candidate")
            continue
        if not is_int(f.get("seed")):
            errors.append(f"{where}: seed is not an integer")
            continue
        key = (str(f.get("map_id")), int(f["seed"]))
        att = f.get("attempts")
        if key not in keys:
            errors.append(f"{where}: key {key} is not in the tuning plan")
        elif (f["candidate"], key) in seen_fail:
            errors.append(f"{where}: duplicate failure record")
        elif att not in (["failed", "failed"], ["failed", "ok"]):
            errors.append(f"{where}: attempts must be [failed, failed] or [failed, ok] (one rerun with the same seed)")
        elif att[-1] == "ok" and key not in got[f["candidate"]]:
            errors.append(f"{where}: rerun reported ok but the row is missing")
        elif att[-1] == "failed" and key in got[f["candidate"]]:
            errors.append(f"{where}: rerun reported failed but a row exists")
        elif att[-1] == "failed":
            failed[f["candidate"]].add(key)
        seen_fail.add((f["candidate"], key))
    records: Dict[str, Dict[str, Any]] = {}
    for name in order:
        missing = [k for k in keys if k not in got[name] and k not in failed[name]]
        if missing:
            errors.append(f"{name}: missing keys {missing[:3]}{'...' if len(missing) > 3 else ''} without a failure record")
        eps = [got[name][k] for k in keys if k in got[name]]
        ex = ([sum(e["exchange"][0] for e in eps), sum(e["exchange"][1] for e in eps)]
              if method in EXCHANGE_METHODS else None)
        if failed[name]:
            records[name] = {"state": "infeasible", "episodes": eps, "exchange": ex}
        elif sum(e["censored"] for e in eps) > MAX_CENSORED:
            records[name] = {"state": "censored", "episodes": eps, "exchange": ex}
        else:
            records[name] = {"state": "feasible", "episodes": eps, "exchange": ex}
    if errors:
        return dict(out, status="INVALID", chosen=None, errors=errors)
    res = selection_rule(records, order)
    for c in cands:
        res["table"][c["name"]]["fa"] = c["fa"]
    out.update(res)
    if res["chosen"] is not None:
        out["options"] = dict(settings[res["chosen"]]["options"])
        out["arm_id"] = next(a for a, n in by_id.items() if n == res["chosen"])
    out["errors"] = []
    return out


# ------------------------------------------------------------------------------------------------ CLI
def _read_rows(paths: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for p in str(paths).split(","):
        if p:
            rows += [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Gen.3.7 tuning plan and common selection rule (spec section 11)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    wp = sub.add_parser("write-plan", help="write the frozen tuning plan built from the suite and the encoders")
    wp.add_argument("path", nargs="?", default=str(TUNING_PLAN_PATH))
    sp = sub.add_parser("select", help="select one method's setting from raw evaluation rows")
    sp.add_argument("--method", required=True, choices=sorted(GRID_KEYS))
    sp.add_argument("--rows", required=True, help="comma list of eval_suite JSONL files")
    sp.add_argument("--failures", default=None, help="JSON list of failure records (optional)")
    sp.add_argument("--arm-source", default=None,
                    help="arm source hash of the code that produced the rows (default: the current code)")
    sp.add_argument("--out", default=None, help="write the full selection record here")
    args = ap.parse_args(argv)
    if args.cmd == "write-plan":
        text = dump_plan(build_tuning_plan())
        Path(args.path).write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {args.path} sha256 {normalized_sha256(text.encode('utf-8'))}")
        return 0
    failures = json.loads(Path(args.failures).read_text(encoding="utf-8")) if args.failures else []
    out = select_method(args.method, _read_rows(args.rows), failures, arm_source=args.arm_source)
    text = json.dumps(out, ensure_ascii=True, indent=1, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    return {"SELECTED": 0, "INFEASIBLE": 1}.get(out["status"], 2)


if __name__ == "__main__":
    raise SystemExit(main())
