"""S3 조정 선택 도구(사전등록 `docs/research/proposal/20261202_s3_prereg.md` 5절, 사양 JSON ``tuning``).

방법 H(하이브리드), TCP, DDS, E2E마다 동결 격자의 후보 중 하나를 고른다. 공통 선택식(5.5절)은 네 방법에 똑같이 쓴다.

1. 정규화: 조건 k의 기준 평균 Ȳ_ref(k) = CUR의 12 에피소드 min(D95, 1200) 평균, z = min(D95, 1200) / Ȳ_ref(k).
2. 점수 = 84개 (조건, 에피소드) z의 평균. 3. 실행 가능 = 재실행 뒤에도 실패한 에피소드가 없고 모든 조건에서 검열 ≤ 2/12.
4. c* = 실행 가능 후보 중 점수 최소(같으면 동결 순서). 5. 지도 군집 SE: 지도 6장마다 14개 (조건, 시드)의 z(c) - z(c*) 평균
   d_m, SE_c = sd(d_m, 자유도 1 보정) / sqrt(6), c*이면 0. 6. S = {점수 ≤ 점수(c*) + SE_c}.
7. S에서 25결정 생성 응용 바이트를 CUR의 조건별 25결정 생성 바이트 평균으로 나눈 값의 84개 평균이 가장 작은 후보,
8. 같으면 25결정 제어 응용 바이트를 같은 분모로 나눈 값의 평균, 그다음 동결 순서. 9. 분모 0이면 분자 0일 때 0, 아니면 +∞.
10. 한 방법의 후보가 모두 실행 불가이거나 CUR 에피소드가 재실행 뒤에도 실패하면 FAIL-INFEAS(G3, 7.6절).

행의 식별(5.6절, 감사 A-S3 BLOCKER 2): ``all_pairs`` 후보(CUR, TCP, DDS, E2E)의 행에는 계약 C9대로 팔 키가 없으므로
``gen2.share.policy``가 ``all_pairs``이고 요약 키가 기본 정책의 것인지 확인한 뒤 행의 규약 설정(``gen2.protocol_config``를
``transport.protocol_record`` 형으로 정규화), 프로필 이름과 해시, 정보 구조, 동결 팔 소스 해시로 ``arm_id``를 다시 구한다.
``hybrid_rah`` 후보는 행의 ``arm_id``가 ``arm_identity``를 다시 해시한 값과 같은지 확인한다. 후보는 (조건, ``arm_id``,
``protocol_params``)로 찾는다. 사다리 조건의 CUR과 E2E 첫 후보(ACK 10초, 재시도 3)처럼 실효 설정이 같아 ``arm_id``가 같은
후보는 행의 ``protocol_params`` 유무와 값으로 가른다(CUR 행에는 없다). 한 조건 안에서 팔마다 ``arm_id``가 유일하다고
가정하지 않는다. D95와 검열, 25결정 바이트는 ``tune_select``의 검사(``check_d95_censor``와 ``_episode_of``)를 그대로 쓴다.
``scripts/gen3/tune_select.py``는 고치지 않는다.

사용:
    python scripts/gen3/benchmark_s3_tune.py select [--out-root <조정 출력>] [--write]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261202_s3_prereg.json"
HORIZON = 1200
CHECKPOINT = 25
N_AGENTS = 16
METHODS = ("H", "TCP", "DDS", "E2E")
REFERENCE = "CUR"
MAX_CENSORED = 2
#: 팔 -> 공유 정책(사양 JSON ``arms``와 같다).
ARM_SHARE = {"H": "hybrid_rah", "HB": "hybrid_rah", "HR": "hybrid_rah", "HD": "hybrid_rah", "CUR": "all_pairs",
             "TCP": "all_pairs", "DDS": "all_pairs", "E2E": "all_pairs", "TCP_P1": "all_pairs", "DDS_P1": "all_pairs",
             "RP": "neighbor_relay_prio", "RS": "neighbor_relay_syncb"}
POLICY_RUNS = {"R1": ("r1_local_window", "off"), "R1+AB": ("r1_local_window", "ab")}
#: 기본 ``all_pairs`` 행의 ``gen2.share`` 키(``g2_decide.ALL_PAIRS_SHARE_KEYS``와 같다).
ALL_PAIRS_SHARE_KEYS = frozenset({"policy", "messages", "rewinds", "cells_sent", "cells_received", "duplicate_cells",
                                  "duplicate_fraction", "max_pair_bytes_sent", "pair_bytes_total",
                                  "min_robot_knowledge", "mean_robot_knowledge"})
TEST_SPLITS = ("test_id", "test_family", "test_external", "test_arena")

_MODS: Dict[str, Any] = {}


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"s3_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def tune_select():
    return _module("tune_select", "scripts/gen3/tune_select.py")


# ------------------------------------------------------------------------------------------------ 사양 읽기와 쓰기
def load_prereg(path: Optional[Path] = None) -> Dict[str, Any]:
    return json.loads(Path(path or PREREG_PATH).read_text(encoding="utf-8"))


def write_phase2(path: Path, fields: Mapping[str, Any], phase: Optional[int] = None) -> None:
    """사양 JSON의 ``phase2_freeze``에 ``fields``를 쓴다(1단계 값은 바꾸지 않는다, 사전등록 1절 2). 지금 파일을 같은 형식으로
    다시 만들 수 없으면(손으로 고친 형식) 쓰지 않고 ``ValueError``. ``phase``를 주면 그 값으로 바꾼다."""
    raw = Path(path).read_bytes()
    crlf = b"\r\n" in raw
    text = raw.decode("utf-8").replace("\r\n", "\n")
    obj = json.loads(text)
    if json.dumps(obj, ensure_ascii=False, indent=1) + "\n" != text and json.dumps(obj, ensure_ascii=False, indent=1) != text:
        raise ValueError(f"{path}: the file is not in the canonical layout (indent 1); refusing to rewrite it")
    before = {k: v for k, v in obj.items() if k not in ("phase2_freeze", "phase")}
    unknown = set(fields) - set(obj["phase2_freeze"])
    if unknown:
        raise ValueError(f"phase2_freeze has no fields {sorted(unknown)}")
    obj["phase2_freeze"].update(fields)
    if phase is not None:
        obj["phase"] = int(phase)
    assert {k: v for k, v in obj.items() if k not in ("phase2_freeze", "phase")} == before
    out = json.dumps(obj, ensure_ascii=False, indent=1) + ("\n" if text.endswith("\n") else "")
    if crlf:
        out = out.replace("\n", "\r\n")
    Path(path).write_bytes(out.encode("utf-8"))


def conditions(prereg: Mapping[str, Any]) -> Dict[str, Dict[str, str]]:
    """조건 이름 -> {"prefix", "profile"}(사양 JSON ``conditions``)."""
    return {k: dict(v) for k, v in prereg["conditions"].items()}


def candidates(prereg: Mapping[str, Any], method: str) -> List[Tuple[str, Dict[str, Any]]]:
    """방법의 후보(동결 순서). 이름은 ``<방법><번호 두 자리>``(예: H00, TCP03)."""
    grid = prereg["tuning"]["grids"][method]
    return [(f"{method}{k:02d}", dict(c)) for k, c in enumerate(grid["candidates"])]


def arm_condition(prereg: Mapping[str, Any], arm: str, cond: str, value: Optional[Mapping[str, Any]] = None
                  ) -> Dict[str, Any]:
    """팔과 조건의 평가 조건 사전(``LinkCondition`` 필드: profile, protocol, encoding, share, share_options,
    protocol_params). 조정하는 팔(H, TCP, DDS, E2E)은 ``value``(H는 공유 옵션, 나머지는 규약 매개변수)를 받는다. HR과 HD는
    ``value``가 H의 선택 옵션이다."""
    spec = prereg["arms"][arm]
    out: Dict[str, Any] = {"profile": prereg["conditions"][cond]["profile"], "protocol": spec["protocol"],
                           "encoding": spec["encoding"]}
    share = spec["share"]
    params = dict(spec["protocol_params"]) if isinstance(spec.get("protocol_params"), dict) else {}
    options = dict(spec["share_options"]) if isinstance(spec.get("share_options"), dict) else {}
    if arm == "H":
        options = dict(value or {})
    elif arm in ("HR", "HD"):
        options = dict(value or {})
        options["mode_lock"] = "relay" if arm == "HR" else "direct"
    elif arm in ("TCP", "DDS", "E2E"):
        params = dict(value or {})
    if share != "all_pairs":
        out["share"] = share
    if options:
        from sim2d_gen3.share import validate_options
        out["share_options"] = validate_options(share, options)
    if params:
        out["protocol_params"] = params
    return out


def setting_of(cond: Mapping[str, Any]) -> Dict[str, Any]:
    """평가 조건 사전 -> 팔 설정(``arm.arm_identity_from_setting``의 입력)."""
    return {"share": cond.get("share", "all_pairs"), "options": dict(cond.get("share_options") or {}),
            "protocol": cond["protocol"], "encoding": cond.get("encoding", "compact"),
            "protocol_params": dict(cond.get("protocol_params") or {})}


def expected_arm_id(cond: Mapping[str, Any], source: str) -> str:
    from sim2d_gen3.share_baselines.arm import arm_identity_from_setting
    return arm_identity_from_setting(setting_of(cond), cond["profile"], source=source)["arm_id"]


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, default=str)


def params_key(params: Any) -> str:
    return canonical(dict(params)) if params else "none"


# ------------------------------------------------------------------------------------------------ 행의 팔 식별(두 경로)
def dig(row: Any, *path: str) -> Any:
    cur = row
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return None
        cur = cur[p]
    return cur


def row_arm_id(row: Mapping[str, Any], source: str) -> Tuple[Optional[str], Optional[str]]:
    """행의 ``arm_id``(사전등록 10절 3의 두 경로)와 오류 사유. ``all_pairs`` 행은 팔 키가 없어야 하고 재계산 경로, 그 밖의
    공유 정책은 행의 ``arm_id``가 ``arm_identity``를 다시 해시한 값이고 그 ``source``가 동결 값이어야 한다."""
    from sim2d_gen3.share_baselines.arm import all_pairs_identity_of_row, arm_id_of_identity
    share_rec = dig(row, "gen2", "share")
    policy = share_rec.get("policy") if isinstance(share_rec, dict) else None
    arm_keys = [k for k in ("arm_id", "arm_identity", "share_policy", "share_options") if k in row]
    if policy == "all_pairs":
        if arm_keys:
            return None, f"all_pairs row carries arm keys {arm_keys} (contract C9)"
        if not set(share_rec) <= ALL_PAIRS_SHARE_KEYS:
            return None, "all_pairs row has share summary keys of another policy"
        try:
            return all_pairs_identity_of_row(row, source)["arm_id"], None
        except (ValueError, KeyError, TypeError) as exc:
            return None, f"all_pairs identity cannot be recomputed: {exc}"
    aid, ident = row.get("arm_id"), row.get("arm_identity")
    try:
        if not isinstance(ident, dict) or arm_id_of_identity(ident) != aid:
            return None, "arm_identity does not hash to arm_id"
    except ValueError as exc:
        return None, f"arm_identity invalid: {exc}"
    if ident.get("source") != source:
        return None, "arm_identity source differs from the frozen arm source"
    if policy is None or row.get("share_policy") != policy or ident.get("share") != policy:
        return None, "share policy of the row, its arm identity and gen2.share differ"
    if ident.get("profile") != row.get("link_profile"):
        return None, "arm_identity profile differs from the row's link_profile"
    opts = row.get("share_options")
    if not isinstance(opts, dict) or ident.get("share_options") != opts:
        return None, "share_options of the row differ from its arm identity"
    if share_rec.get("options") != recorded_options(policy, opts):
        return None, "gen2.share.options differ from the options the policy records"
    return aid, None


_RECORDED: Dict[Tuple[str, str], Any] = {}


def recorded_options(policy: str, options: Mapping[str, Any]) -> Any:
    """``tune_select.recorded_share_options``(정책이 실제로 쓰고 ``gen2.share.options``에 기록하는 옵션)의 기억값."""
    key = (str(policy), canonical(dict(options)))
    if key not in _RECORDED:
        _RECORDED[key] = tune_select().recorded_share_options(policy, dict(options))
    return _RECORDED[key]


# ------------------------------------------------------------------------------------------------ 조정 표
def tuning_table(prereg: Mapping[str, Any], source: str) -> Dict[Tuple[str, str, str], Tuple[str, str]]:
    """(조건, arm_id, protocol_params 키) -> (방법 또는 CUR, 후보 이름). 키가 겹치면 ``ValueError``."""
    out: Dict[Tuple[str, str, str], Tuple[str, str]] = {}
    entries = [(REFERENCE, REFERENCE, None)] + [(m, name, c) for m in METHODS for name, c in candidates(prereg, m)]
    for cond in prereg["tuning"]["conditions"]:
        for method, name, value in entries:
            arm = REFERENCE if method == REFERENCE else method
            ac = arm_condition(prereg, arm, cond, value)
            key = (cond, expected_arm_id(ac, source), params_key(ac.get("protocol_params")))
            if key in out:
                raise ValueError(f"tuning candidates {out[key]} and {(method, name)} share the key {key}")
            out[key] = (method, name)
    return out


def check_tune_row(prereg: Mapping[str, Any], row: Mapping[str, Any]) -> Optional[str]:
    """조정 행의 조건(분할, 지도와 해시, 시드, 정책, 지평, 팀, 인코딩). 문제가 없으면 None."""
    t = prereg["tuning"]
    if row.get("split") != t["split"] or any(s in json.dumps(row.get("role", "")) for s in TEST_SPLITS):
        return f"split {row.get('split')!r} is not the tuning split {t['split']!r}"
    if row.get("map_id") not in t["maps"]["sha256"] or row.get("map_sha256") != t["maps"]["sha256"][row["map_id"]]:
        return f"map {row.get('map_id')!r} or its hash is not a tuning map"
    if row.get("seed") not in t["seeds"]:
        return f"seed {row.get('seed')!r} is not a tuning seed"
    if (row.get("policy"), row.get("rules")) != POLICY_RUNS["R1"]:
        return "tuning rows use R1 (r1_local_window, rules off)"
    if row.get("horizon") != HORIZON or row.get("num_agents") != N_AGENTS:
        return "horizon or team size differs"
    if dig(row, "gen2", "encoding") != "compact":
        return "encoding is not compact"
    cond = next((c for c, v in prereg["conditions"].items() if v["profile"] == row.get("link_profile")), None)
    if cond is None or cond not in t["conditions"]:
        return f"link profile {row.get('link_profile')!r} is not a tuning condition"
    return None


def collect(rows: Sequence[Any], prereg: Mapping[str, Any], source: str
            ) -> Tuple[Dict[str, Dict[Tuple[str, str, int], Dict[str, Any]]], List[str]]:
    """행 -> {후보 이름: {(조건, 지도, 시드): 에피소드}}와 오류 목록."""
    table = tuning_table(prereg, source)
    profile_cond = {v["profile"]: c for c, v in prereg["conditions"].items()}
    out: Dict[str, Dict[Tuple[str, str, int], Dict[str, Any]]] = {}
    errors: List[str] = []
    for k, r in enumerate(rows):
        where = f"row {k}"
        if not isinstance(r, dict):
            errors.append(f"{where}: not an object")
            continue
        bad = check_tune_row(prereg, r)
        if bad:
            errors.append(f"{where}: {bad}")
            continue
        aid, bad = row_arm_id(r, source)
        if bad:
            errors.append(f"{where}: {bad}")
            continue
        cond = profile_cond[r["link_profile"]]
        hit = table.get((cond, aid, params_key(r.get("protocol_params"))))
        if hit is None:
            errors.append(f"{where}: arm {aid} with protocol_params {r.get('protocol_params')} is not a tuning candidate")
            continue
        ep, bad = tune_select()._episode_of(r)
        if bad:
            errors.append(f"{where}: {bad}")
            continue
        key = (cond, ep["map_id"], ep["seed"])
        got = out.setdefault(hit[1], {})
        if key in got:
            errors.append(f"{where}: duplicate episode {key} of {hit[1]}")
            continue
        got[key] = ep
    return out, errors


# ------------------------------------------------------------------------------------------------ 선택식(5.5절)
def _ratio(num: float, den: float) -> float:
    if den == 0:
        return 0.0 if num == 0 else math.inf
    return float(num) / float(den)


def feasibility(episodes: Mapping[Tuple[str, str, int], Mapping[str, Any]], expected: Iterable[Tuple[str, str, int]],
                failed: bool) -> str:
    """5.5절 3: ``failed``(재실행 뒤에도 실패한 에피소드가 있음)면 ``infeasible``, 키가 계획과 다르면 ``incomplete``,
    어느 조건에서든 검열이 12개 중 3개 이상이면 ``censored``, 아니면 ``feasible``."""
    if failed:
        return "infeasible"
    if set(episodes) != set(expected):
        return "incomplete"
    per: Dict[str, int] = {}
    for (cond, _m, _s), e in episodes.items():
        per[cond] = per.get(cond, 0) + int(bool(e["censored"]))
    return "censored" if any(v > MAX_CENSORED for v in per.values()) else "feasible"


def selection_rule(records: Mapping[str, Mapping[str, Any]], order: Sequence[str],
                   reference: Mapping[Tuple[str, str, int], Mapping[str, Any]]) -> Dict[str, Any]:
    """5.5절 선택식. ``records[이름] = {"state", "episodes": {(조건, 지도, 시드): {d95, censored, bapp25, bctrl25}}}``,
    ``reference``는 CUR의 같은 키 에피소드. 동률은 ``order``(동결 순서)."""
    if sorted(order) != sorted(records) or len(set(order)) != len(order):
        raise ValueError("order must list every candidate exactly once")
    rank = {n: k for k, n in enumerate(order)}
    conds = sorted({c for c, _m, _s in reference})
    ybar = {c: statistics.fmean(min(int(e["d95"]), HORIZON) for (cc, _m, _s), e in reference.items() if cc == c)
            for c in conds}
    bbar = {c: statistics.fmean(float(e["bapp25"]) for (cc, _m, _s), e in reference.items() if cc == c) for c in conds}
    keys = sorted(reference)
    table: Dict[str, Dict[str, Any]] = {}
    z: Dict[str, Dict[Tuple[str, str, int], float]] = {}
    for name in order:
        rec = records[name]
        row: Dict[str, Any] = {"state": rec["state"]}
        eps = rec.get("episodes") or {}
        if eps:
            row["censored"] = int(sum(bool(e["censored"]) for e in eps.values()))
        if rec["state"] == "feasible":
            if sorted(eps) != keys:
                raise ValueError(f"candidate {name} does not have the reference's (condition, map, seed) keys")
            z[name] = {k: min(int(eps[k]["d95"]), HORIZON) / ybar[k[0]] for k in keys}
            row["score"] = statistics.fmean(z[name].values())
            row["bapp25_norm"] = statistics.fmean(_ratio(float(eps[k]["bapp25"]), bbar[k[0]]) for k in keys)
            row["bctrl25_norm"] = statistics.fmean(_ratio(float(eps[k]["bctrl25"]), bbar[k[0]]) for k in keys)
        table[name] = row
    if not z:
        return {"status": "INFEASIBLE", "chosen": None, "c_star": None, "band": [], "table": table,
                "reference": {"ybar": ybar, "bapp25_mean": bbar}}
    c_star = min(z, key=lambda c: (table[c]["score"], rank[c]))
    maps = sorted({m for _c, m, _s in keys})
    for c in sorted(z, key=rank.get):
        if c == c_star:
            table[c]["se"] = 0.0
            continue
        d = [statistics.fmean(z[c][k] - z[c_star][k] for k in keys if k[1] == m) for m in maps]
        table[c]["map_diffs"] = d
        table[c]["se"] = statistics.stdev(d) / math.sqrt(len(d))
    band = [c for c in sorted(z, key=rank.get) if table[c]["score"] <= table[c_star]["score"] + table[c]["se"]]
    chosen = min(band, key=lambda c: (table[c]["bapp25_norm"], table[c]["bctrl25_norm"], rank[c]))
    return {"status": "SELECTED", "chosen": chosen, "c_star": c_star, "band": band, "table": table,
            "reference": {"ybar": ybar, "bapp25_mean": bbar}}


def expected_keys(prereg: Mapping[str, Any]) -> List[Tuple[str, str, int]]:
    t = prereg["tuning"]
    return [(c, m, int(s)) for c in t["conditions"] for m in t["maps"]["ids"] for s in t["seeds"]]


def select_all(rows: Sequence[Any], prereg: Mapping[str, Any], source: str, failed: Iterable[str] = ()) -> Dict[str, Any]:
    """운영 선택. ``failed``는 재실행 뒤에도 실패한 후보 이름(CUR 포함). 돌려주는 ``status``: ``SELECTED``(네 방법 모두 선택),
    ``FAIL-INFEAS``(한 방법이 실행 불가이거나 CUR 실패), ``INVALID``(입력 오류, 선택하지 않음)."""
    failed = set(failed)
    eps, errors = collect(rows, prereg, source)
    keys = expected_keys(prereg)
    out: Dict[str, Any] = {"arm_source_sha256": source, "errors": errors, "methods": {}}
    ref = eps.get(REFERENCE, {})
    if REFERENCE in failed:
        out.update(status="FAIL-INFEAS", reason="a CUR episode failed twice (prereg 5.1)")
        return out
    if set(ref) != set(keys):
        errors.append(f"reference CUR has {len(ref)} of {len(keys)} episodes")
    for m in METHODS:
        for name, _c in candidates(prereg, m):
            got = eps.get(name, {})
            if name not in failed and set(got) != set(keys):
                errors.append(f"candidate {name} has {len(got)} of {len(keys)} episodes and no failure record")
    if errors:
        out["status"] = "INVALID"
        return out
    infeasible = []
    for m in METHODS:
        cands = candidates(prereg, m)
        order = [n for n, _ in cands]
        records = {n: {"state": feasibility(eps.get(n, {}), keys, n in failed), "episodes": eps.get(n, {})}
                   for n in order}
        res = selection_rule(records, order, ref)
        value = dict(cands)[res["chosen"]] if res["chosen"] else None
        res["value"] = value
        out["methods"][m] = res
        if res["status"] != "SELECTED":
            infeasible.append(m)
    out["status"] = "FAIL-INFEAS" if infeasible else "SELECTED"
    if infeasible:
        out["reason"] = f"every candidate of {infeasible} is infeasible (prereg 5.5 step 10)"
    return out


#: RFC 6298 2.5의 권고 최대 RTO 하한(상한을 둔다면 60초 이상, 사전등록 5.3절).
RFC6298_MAX_RTO_FLOOR_S = 60.0


def tcp_advisory_flag(params: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """사전등록 5.3절: TCP 선택값의 ``tcp_max_rto_s``가 60초 미만(격자의 10초, 2초)이면 결과에 "규격 권고 밖 조정"으로
    표시한다(감사 A-I3 MINOR-3). 선택에는 영향이 없다."""
    value = (params or {}).get("tcp_max_rto_s")
    outside = value is not None and float(value) < RFC6298_MAX_RTO_FLOOR_S
    out: Dict[str, Any] = {"rfc6298_outside_advisory": bool(outside)}
    if outside:
        out["note"] = "규격 권고 밖 조정(RFC 6298 2.5: 최대 RTO를 둔다면 60초 이상)"
    return out


def selected_record(result: Mapping[str, Any]) -> Dict[str, Any]:
    """``phase2_freeze.selected``에 쓰는 값. H는 공유 옵션, TCP·DDS·E2E는 규약 매개변수."""
    rec: Dict[str, Any] = {"status": result["status"], "arm_source_sha256": result["arm_source_sha256"]}
    for m, res in result.get("methods", {}).items():
        key = "share_options" if m == "H" else "protocol_params"
        rec[m] = {"candidate": res.get("chosen"), key: res.get("value")}
        if m == "TCP":
            rec[m].update(tcp_advisory_flag(res.get("value")))
    if "reason" in result:
        rec["reason"] = result["reason"]
    return rec


# ------------------------------------------------------------------------------------------------ 출력 폴더 읽기
def expected_unit(expect: Mapping[str, Any], cond_name: str, model: str) -> Dict[str, Any]:
    """동결 기대값(``s3_expect[단계]``)에서 조건 x 정책의 실효 설정(정책, 규칙, 조건, 실행 기록, 규약 설정 전체)을 조립한다."""
    bc, bm = expect["by_condition"][cond_name], expect["by_model"][model]
    return {"policy": bm["policy"], "rules": bm["rules"],
            "conditions": {**expect["conditions_common"], **bc["conditions"], **bm["conditions"]},
            "env": {**expect["env"], "harness_sha256": expect["harness_sha256"]},
            "protocol_config": bc["protocol_config"]}


def tune_settings_problem(row: Any, unit: Mapping[str, Any], expect: Mapping[str, Any]) -> Optional[str]:
    """조정 행의 실효 설정이 ``s3_expect["tune"]``과 같은지(사전등록 10절 6: 조정 단계도 같은 동결, 감사 A-I3 MINOR-1).
    문제가 없으면 None."""
    if not isinstance(row, dict):
        return "row is not an object"
    try:
        want = expected_unit(expect, unit["condition"], unit["model"])
    except KeyError as exc:
        return f"no frozen expectation for {exc}"
    if row.get("seed") != unit.get("seed"):
        return f"seed {row.get('seed')!r} differs from the unit"
    if row.get("policy") != want["policy"] or row.get("rules") != want["rules"]:
        return "policy or rules differ from the frozen model"
    cond = {k: v for k, v in (row.get("conditions") or {}).items() if k not in ("map_sha256", "map_content_sha256")}
    if cond != want["conditions"]:
        diff = sorted(k for k in set(cond) | set(want["conditions"]) if cond.get(k) != want["conditions"].get(k))
        return f"effective conditions differ from s3_expect: {diff[:6]}"
    if row.get("env") != want["env"]:
        return "run record (env) differs from s3_expect"
    if dig(row, "gen2", "protocol_config") != want["protocol_config"]:
        return "protocol config differs from s3_expect"
    return None


#: ``phase2_freeze``의 필수 필드(사전등록 10절 1).
PHASE2_FIELDS = ("selected", "plans", "s3_expect", "harness_sha256", "source_sha256", "arm_source_sha256")
#: 값이 null이어도 되는 필드 이름(조건에 없는 공유 옵션과 규약 매개변수, 시간 기준 포기를 끈 TCP형, 선택 사유).
NULLABLE_KEYS = frozenset({"share_options", "protocol_params", "tcp_give_up_s", "reason"})


def null_paths(obj: Any, path: str = "", allow: Iterable[str] = NULLABLE_KEYS) -> List[str]:
    """``obj`` 안의 null 위치(점 경로). ``allow`` 이름의 키 값은 null이어도 된다(감사 A-I3 MINOR-4)."""
    allow = frozenset(allow)
    if obj is None:
        return [path or "(root)"]
    out: List[str] = []
    if isinstance(obj, Mapping):
        for k, v in obj.items():
            if v is None and str(k) in allow:
                continue
            out += null_paths(v, f"{path}.{k}" if path else str(k), allow)
    elif isinstance(obj, (list, tuple)):
        for k, v in enumerate(obj):
            out += null_paths(v, f"{path}[{k}]", allow)
    return out


def read_stage_rows(out_root: Path, prereg: Mapping[str, Any], stage: str = "tune"
                    ) -> Tuple[List[Dict[str, Any]], Set[str], List[str]]:
    """대기열 출력 폴더의 결과 행, 최종 실패 조각의 후보 이름, 문제 목록. 대기열 종료 기록이 없으면 문제로 남긴다.
    조각의 계획 파일 내용(``plan_file_problems``), 단위 메타의 계획 ID·하네스 해시·지도 목록, 행의 실효 설정
    (``s3_expect[단계]``)을 동결 값과 대조한다(감사 A-I3 MINOR-1). 소스 묶음 해시는 :func:`cmd_select`가 대조한다."""
    out_root = Path(out_root)
    problems: List[str] = []
    st_path = out_root / "queue_state.json"
    state = json.loads(st_path.read_text(encoding="utf-8")) if st_path.is_file() else {}
    if not state.get("ended"):
        problems.append("the queue has not ended (queue_state.json ended != true)")
    p2 = prereg.get("phase2_freeze") or {}
    plans = p2.get("plans") or {}
    frozen = {q["shard"]: q for q in (plans.get(stage) or {}).get("shards", [])}
    if not frozen:
        problems.append(f"no frozen {stage} plans in phase2_freeze.plans")
    expect = (p2.get("s3_expect") or {}).get(stage) or {}
    if not expect:
        problems.append(f"no frozen {stage} expectations in phase2_freeze.s3_expect")
    maps = list((plans.get(stage) or {}).get("maps") or prereg["tuning"]["maps"]["ids"])
    harness = p2.get("harness_sha256")
    queue = _module("s3_queue", "scripts/gen3/benchmark_s3_queue.py")
    rows: List[Dict[str, Any]] = []
    for shard, q in sorted(frozen.items()):
        units = out_root / shard / "results" / "units"
        if not units.is_dir():
            continue
        bad_plan = queue.plan_file_problems(q, out_root / shard / "plans" / f"{q['plan_id']}.json")
        if bad_plan:
            problems += bad_plan
            continue
        for uid in sorted(q["units"]):
            path, meta_path = units / f"{uid}.jsonl", units / f"{uid}.meta.json"
            if not path.is_file():
                continue
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                lines = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            except (OSError, ValueError):
                problems.append(f"{shard}/{uid}: unit meta or rows missing or unreadable")
                continue
            if meta.get("plan_id") != q["plan_id"] or meta.get("harness_sha256") != harness:
                problems.append(f"{shard}/{uid}: plan id or harness hash differs from the freeze")
                continue
            if list(meta.get("maps") or []) != maps:
                problems.append(f"{shard}/{uid}: map list differs from the freeze")
                continue
            unit = dict(q["units"][uid], unit_id=uid)
            for row in lines:
                bad = tune_settings_problem(row, unit, expect) if expect else "no frozen expectations"
                if bad:
                    where = row.get("map_id") if isinstance(row, dict) else "?"
                    problems.append(f"{shard}/{uid} {where}: {bad}")
                    continue
                rows.append(row)
    failed = {frozen[s]["candidate"] for s in state.get("failed_final", []) if s in frozen}
    return rows, failed, problems


def cmd_select(a) -> int:
    prereg = load_prereg(a.prereg)
    out_root = Path(a.out_root or os.environ.get("MA_SLAM_GEN3_OUT", "")).expanduser()
    if not str(a.out_root or os.environ.get("MA_SLAM_GEN3_OUT", "")):
        print("refused: give --out-root or MA_SLAM_GEN3_OUT", file=sys.stderr)
        return 3
    source = (prereg.get("phase2_freeze") or {}).get("arm_source_sha256")
    if not source:
        print("refused: phase2_freeze.arm_source_sha256 is not frozen (benchmark_s3_queue.py freeze --stage tune)",
              file=sys.stderr)
        return 3
    rows, failed, problems = read_stage_rows(out_root, prereg, "tune")
    problems = _module("s3_queue", "scripts/gen3/benchmark_s3_queue.py").source_problems(prereg) + problems
    if problems:
        print("refused:\n  " + "\n  ".join(problems[:20]), file=sys.stderr)
        return 3
    result = select_all(rows, prereg, source, failed)
    report = out_root / "analysis" / "s3_tune_select.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(result, ensure_ascii=False, indent=1, default=str)
    report.write_text(blob, encoding="utf-8")
    rec = selected_record(result)
    rec["report_sha256"] = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    print(json.dumps(rec, ensure_ascii=False, indent=1))
    if result["status"] == "INVALID":
        return 1
    if a.write:
        write_phase2(Path(a.prereg or PREREG_PATH), {"selected": rec})
        print(f"phase2_freeze.selected written to {a.prereg or PREREG_PATH}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S3 tuning selection (prereg section 5)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("select")
    p.add_argument("--out-root", default=None, help="tuning queue output (default MA_SLAM_GEN3_OUT)")
    p.add_argument("--prereg", default=None, help="prereg JSON (default the frozen S3 file)")
    p.add_argument("--write", action="store_true", help="write phase2_freeze.selected into the prereg JSON")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    return {"select": cmd_select}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
