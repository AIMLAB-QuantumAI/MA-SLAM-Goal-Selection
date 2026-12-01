"""[Gen.3.7] 기준선 조정의 F-A 선별, 후보 격자, 공통 선택식. 명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md`
11절(v3.1)과 20.2절.

- ``max_control_sizes()``: 20.2절 제어 메시지의 최대 크기를 실제 인코더(``sim2d.comm.encode_message``, PLAN은 JSON 봉투)로
  다시 계산한다. 제안 syncb 블록 요약은 ``SyncBlockPolicy._summary_payload``로 160 x 240 지도에서 계산한다.
- ``fa_load(...)``: 11.1절 부하식(초/초). 1.0을 넘으면 실행하지 않는다(MOCHA형 최대 헤더 수 경계 후보 두 개는 예외).
- ``candidate_grid(method)``: 11.4절 동결 순서의 후보 옵션 목록(MARBLE 18, MOCHA 18, δ 15, Shi 18, syncb 9).
- ``select(candidates)``: 11.2절 실행 가능성과 11.3절 선택식.

MARBLE형, MOCHA형, Shi형 모듈의 ``OPTION_SCHEMA`` 키 이름은 아래 ``GRID_KEYS``와 같아야 한다(구현할 때 이 표를 따른다).
``test_tuning_select_rule``은 구현된 방법(``IMPLEMENTED = True``)의 후보가 그 스키마 검증을 통과하는지 확인한다.

사용: python scripts/gen3/tune_select.py SCORES.json    (SCORES = {후보 이름: [에피소드 기록, ...]}, 순서 = 동결 순서)
"""
from __future__ import annotations

import base64
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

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


# ------------------------------------------------------------------------------------------------ 선택식
def _ep_key(e: Dict[str, Any]) -> Tuple[str, int]:
    return (str(e["map_id"]), int(e["seed"]))


def feasibility(episodes: Sequence[Dict[str, Any]]) -> str:
    """11.2절. 에피소드 기록: ``map_id``, ``seed``, ``d95``, ``censored``, ``failed``(같은 시드 재실행까지 실패), ``bapp25``,
    ``bctrl25``. 돌려주는 값: ``feasible``, ``infeasible``(실행 실패), ``censored``(검열 3개 이상), ``incomplete``(12개 아님)."""
    if len(episodes) != TUNE_EPISODES or len({_ep_key(e) for e in episodes}) != TUNE_EPISODES:
        return "incomplete"
    if any(bool(e.get("failed")) for e in episodes):
        return "infeasible"
    if sum(bool(e["censored"]) for e in episodes) > MAX_CENSORED:
        return "censored"
    return "feasible"


def _d95r(e: Dict[str, Any]) -> float:
    return float(min(int(e["d95"]), HORIZON))


def select(candidates: Sequence[Tuple[str, Sequence[Dict[str, Any]]]]) -> Dict[str, Any]:
    """11.3절 공통 선택식. ``candidates`` = [(이름, 에피소드 12개), ...], 순서 = 동결 순서.

    돌려주는 값: ``status``(``SELECTED`` 또는 ``INFEASIBLE``), ``chosen``, ``c_star``, ``band``(후보 집합 S, 동결 순서),
    ``table``(후보별 상태, 점수, SE, 25결정 바이트 평균)."""
    order = {name: k for k, (name, _) in enumerate(candidates)}
    table: Dict[str, Dict[str, Any]] = {}
    feasible: Dict[str, Dict[Tuple[str, int], Dict[str, Any]]] = {}
    for name, eps in candidates:
        st = feasibility(eps)
        row: Dict[str, Any] = {"state": st}
        if st == "feasible":
            row["score"] = statistics.fmean(_d95r(e) for e in eps)
            row["bapp25"] = statistics.fmean(float(e["bapp25"]) for e in eps)
            row["bctrl25"] = statistics.fmean(float(e["bctrl25"]) for e in eps)
            feasible[name] = {_ep_key(e): e for e in eps}
        table[name] = row
    if not feasible:
        return {"status": "INFEASIBLE", "chosen": None, "c_star": None, "band": [], "table": table}
    c_star = min(feasible, key=lambda c: (table[c]["score"], order[c]))
    keys = sorted(feasible[c_star])
    for c in feasible:
        if set(feasible[c]) != set(keys):
            raise ValueError(f"candidate {c} does not share the (map, seed) keys of {c_star}")
        if c == c_star:
            table[c]["se"] = 0.0
            continue
        d = [_d95r(feasible[c][k]) - _d95r(feasible[c_star][k]) for k in keys]
        table[c]["se"] = statistics.stdev(d) / math.sqrt(len(d))
    band = [c for c in sorted(feasible, key=order.get) if table[c]["score"] <= table[c_star]["score"] + table[c]["se"]]
    chosen = min(band, key=lambda c: (table[c]["bapp25"], table[c]["bctrl25"], order[c]))
    return {"status": "SELECTED", "chosen": chosen, "c_star": c_star, "band": band, "table": table}


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    data = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    out = select(list(data.items()))
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if out["status"] == "SELECTED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
