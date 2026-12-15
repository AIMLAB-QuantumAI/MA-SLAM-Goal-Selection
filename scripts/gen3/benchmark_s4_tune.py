"""S4 조정 선택 도구(사전등록 `docs/research/proposal/20261207_gen38_prereg.md` 5절, 7절, 사양 JSON ``tuning``).

대상: 제안 H38 격자, 무익 검사의 H37, 기존 지도 공유 방법 네 종(MB, MO, DC, SH)의 전송 사전 선택과 격자.
선택식은 S3 5.5절(``benchmark_s3_tune.selection_rule``)을 그대로 쓴다.

* z(c, k, e) = min(D95, 1200) / Ȳ_ref(k), Ȳ_ref(k) = CUR의 조건 k 12 에피소드 평균(S3 사전등록 5.5절 1). 점수와 무익
  검사(S4 7.3절)가 같은 z를 쓴다.
* 실행 가능 = S3 5.5절 3(재실행 뒤 실패 없음, 모든 조건에서 검열 ≤ 2/12). 기존 방법은 S2 11.3절 교환 완료율 0.50 이상
  (10 kbit/s 12 에피소드의 분자 합 / 분모 합)을 더하고, H38은 F-C(조건마다 12 에피소드 에피소드 생성 바이트 합의 비,
  후보 대 CUR ≤ 1.15)를 더한다.

사용:
    python scripts/gen3/benchmark_s4_tune.py preselect --tune-a <tune_a 출력>
    python scripts/gen3/benchmark_s4_tune.py select --tune-a <tune_a 출력> --tune-b <tune_b 출력> [--write]
    (tune_a에서 CUR이 실패해 사전 선택이 FAIL-INFEAS이면 ``--tune-b`` 없이 그 상태를 기록한다.)
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PREREG_PATH = ROOT / "docs" / "research" / "proposal" / "20261207_gen38_prereg.json"
PHASE2_FIELDS = ("pilot_replacements", "selected", "plans", "expect", "harness_sha256", "source_sha256",
                 "arm_source_sha256")
REFERENCE = "CUR"
#: v1.1: L과 B의 2² 요인 배치. G(``mod_reach``)는 모든 팔에서 ``off``이고 격자 축이 없다(사전등록 5.1절, 7.3절).
FACTORIAL = ("H38", "H37", "H-L", "H-B")
COMPARATORS = ("CUR", "TCP", "DDS", "E2E", "RP", "RS")
LITERATURE = ("MB", "MO", "DC", "SH")
TRANSPORTS = ("T1", "TCP08")
AXES = ("loss_phi_hi", "budget_beta")
#: 모듈 옵션 -> 그 모듈의 조정 매개변수(사전등록 5.1절).
MODULE_PARAM = {"mod_loss": "loss_phi_hi", "mod_budget": "budget_beta"}
FC_LIMIT = 1.15
EXCHANGE_LIMIT = 0.50
EXCHANGE_CONDITION = "rate1e4"
FUTILITY_CONDITIONS = ("loss30",)
#: v1.3(사전등록 9.7절 경로): G4 FAIL-FUTILE 뒤 연구 책임자가 고른 G2r 단독 평가의 제안 팔.
FUTILE_ROUTE_ARM = "H37"
ROUTE_FULL, ROUTE_G2R_H37 = "full", "g2r_h37"

_MODS: Dict[str, Any] = {}


def _module(name: str, rel: str):
    if name not in _MODS:
        spec = importlib.util.spec_from_file_location(f"s4t_{name}", ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _MODS[name] = mod
    return _MODS[name]


def s3():
    return _module("s3_tune", "scripts/gen3/benchmark_s3_tune.py")


def tune_select():
    return _module("tune_select", "scripts/gen3/tune_select.py")


def queue_mod():
    return _module("s4_queue", "scripts/gen3/benchmark_s4_queue.py")


def load_prereg(path: Optional[Path] = None) -> Dict[str, Any]:
    return json.loads(Path(path or PREREG_PATH).read_text(encoding="utf-8"))


def futile_route_problems(prereg: Mapping[str, Any]) -> List[str]:
    """사양 JSON ``g2r.futile_route``(v1.3)가 켜져 있을 때 이 도구의 상수와 어긋난 곳. 꺼져 있거나 없으면 빈 목록."""
    route = (prereg.get("g2r") or {}).get("futile_route")
    if not isinstance(route, Mapping) or route.get("enabled") is not True:
        return []
    out = []
    if route.get("proposed_arm") != FUTILE_ROUTE_ARM:
        out.append(f"g2r.futile_route.proposed_arm {route.get('proposed_arm')!r} is not {FUTILE_ROUTE_ARM!r}")
    if route.get("when") != "FAIL-FUTILE":
        out.append(f"g2r.futile_route.when {route.get('when')!r} is not 'FAIL-FUTILE'")
    if route.get("route") != ROUTE_G2R_H37:
        out.append(f"g2r.futile_route.route {route.get('route')!r} is not {ROUTE_G2R_H37!r}")
    return out


def eval_route(prereg: Mapping[str, Any]) -> Optional[str]:
    """평가 경로. ``full``: ``phase2_freeze.selected`` 상태 SELECTED(9.3~9.5절 세 관문). ``g2r_h37``: 상태 FAIL-FUTILE이고
    사양 JSON ``g2r.futile_route``(v1.3, 9.7절 연구 책임자 결정)가 켜져 있으며 도구 상수와 맞는다(H37을 제안 팔로 하는 G2r만).
    그 밖(선택 없음, 다른 중단 상태, 경로 꺼짐, 경로 사양 어긋남)은 None이다(평가 계획 없음)."""
    sel = (prereg.get("phase2_freeze") or {}).get("selected") or {}
    status = sel.get("status")
    if status == "SELECTED":
        return ROUTE_FULL
    route = (prereg.get("g2r") or {}).get("futile_route")
    if (status == "FAIL-FUTILE" and isinstance(route, Mapping) and route.get("enabled") is True
            and not futile_route_problems(prereg)):
        return ROUTE_G2R_H37
    return None


# ------------------------------------------------------------------------------------------------ 후보와 팔
def h38_candidates(prereg: Mapping[str, Any], allow_spec: bool = False) -> Tuple[List[Dict[str, float]], bool]:
    """(H38 후보(동결 순서), ``loss_unlatch``). 6.2절 시운전 교체 뒤 값은 ``phase2_freeze.pilot_replacements``의
    ``final_H38_candidates``와 ``loss_unlatch``(``gen38_pilot.py``가 쓰는 키)에서 읽는다. 없으면 ``allow_spec``(건조
    실행)일 때만 사양 JSON 값."""
    pilot = (prereg.get("phase2_freeze") or {}).get("pilot_replacements")
    if pilot is None:
        if not allow_spec:
            raise ValueError("phase2_freeze.pilot_replacements is not frozen (stage 0 pilot, prereg 6.2)")
        cands, unlatch = prereg["tuning"]["H38"]["candidates"], True
    else:
        if not pilot.get("final_H38_candidates") or not isinstance(pilot.get("loss_unlatch"), bool):
            raise ValueError("pilot_replacements needs 'final_H38_candidates' (non-empty: a signal separation failure "
                             "blocks tuning) and 'loss_unlatch' (bool)")
        cands, unlatch = pilot["final_H38_candidates"], pilot["loss_unlatch"]
        if any(c.get("loss_unlatch", unlatch) is not unlatch for c in cands):
            raise ValueError("loss_unlatch of the candidates differs from pilot_replacements.loss_unlatch")
    extra = sorted({k for c in cands for k in c if k not in AXES and k != "loss_unlatch"})
    if extra:
        raise ValueError(f"H38 candidates carry keys outside the L x B grid {extra} (module G is excluded in v1.1)")
    cands = [{k: float(c[k]) for k in AXES} for c in cands]
    axes = [list(dict.fromkeys(c[k] for c in cands)) for k in AXES]
    product = [dict(zip(AXES, v)) for v in itertools.product(*axes)]
    beta = [float(x) for x in next(v for k, v in prereg["tuning"]["H38"]["order"] if k == "budget_beta")]
    if (cands != product or len(cands) not in (2, 4) or axes[0] != sorted(axes[0]) or axes[1] != beta):
        raise ValueError("H38 candidates are not the frozen grid order (phi ascending, beta as listed; 4, or 2 when "
                         "the L axis is reduced to one value)")
    return cands, unlatch


def literature_method(prereg: Mapping[str, Any], arm: str) -> str:
    return str(prereg["arms"]["literature_baselines"][arm]["share"])


def literature_grid(prereg: Mapping[str, Any], arm: str) -> List[Dict[str, Any]]:
    """S2 11.4절 격자(동결 조정 계획 파일의 순서, F-A 제외 칸 없음)."""
    out = [dict(c["options"]) for c in tune_select().frozen_candidates(literature_method(prereg, arm))]
    want = int(prereg["arms"]["literature_baselines"][arm]["grid_count"])
    if len(out) != want:
        raise ValueError(f"{arm}: the S2 grid has {len(out)} settings, the prereg says {want}")
    return out


def transport_setting(prereg: Mapping[str, Any], transport: str) -> Tuple[str, Dict[str, Any]]:
    if transport == "T1":                      # CUR과 같은 규칙(legacy 사다리 ACK 10초, 현실 프로필 2초, 재시도 3)
        return "e2e_message_arq", {}
    if transport == "TCP08":
        return "tcp_like", dict(prereg["tuning"]["literature"]["transport_preselection"]["TCP08"])
    raise ValueError(f"unknown transport {transport!r}")


def proposal_options(prereg: Mapping[str, Any], arm: str, values: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """제안 계열의 ``share_options``(3.1절, 5.1절): H10 옵션 + 켠 모듈의 ``mod_*``와 조정 매개변수. 꺼진 모듈의 키는 넣지
    않는다. ``loss_unlatch``는 시운전이 해제를 끈 경우(거짓)에 L이 켜진 팔에만 더한다."""
    out = dict(prereg["arms"]["proposal_common"]["share_options"])
    if arm in ("HR", "HD"):
        out["mode_lock"] = prereg["arms"]["auxiliary"][arm]["added_share_options"]["mode_lock"]
        return out
    spec = prereg["arms"]["factorial"][arm]
    if spec.get("mod_reach", "off") != "off":
        raise ValueError(f"arm {arm}: mod_reach must be off (module G is excluded from the evaluation design, v1.1)")
    for mod, param in MODULE_PARAM.items():
        if spec[mod] != "on":
            continue
        out[mod] = "on"
        out[param] = (values or {})[param]
        if mod == "mod_loss" and (values or {}).get("loss_unlatch", True) is False:
            out["loss_unlatch"] = False
    return out


def arm_condition(prereg: Mapping[str, Any], arm: str, cond: str, value: Optional[Mapping[str, Any]] = None
                  ) -> Dict[str, Any]:
    """팔과 조건의 평가 조건 사전. ``value``: 제안 요인 팔은 H38 값(``AXES``와 ``loss_unlatch``), 기존 방법은
    ``{"options", "transport"}``."""
    arms = prereg["arms"]
    out: Dict[str, Any] = {"profile": prereg["conditions"][cond]["profile"], "encoding": "compact"}
    params: Dict[str, Any] = {}
    options: Dict[str, Any] = {}
    if arm in FACTORIAL or arm in ("HR", "HD"):
        common = arms["proposal_common"]
        share, protocol, params = common["share"], common["protocol"], dict(common["protocol_params"])
        options = proposal_options(prereg, arm, value)
    elif arm in COMPARATORS:
        spec = arms["transport_comparators"][arm]
        share, protocol = spec["share"], spec["protocol"]
        params, options = dict(spec["protocol_params"]), dict(spec["share_options"])
    elif arm == "NM":
        share, protocol = arms["auxiliary"]["NM"]["share"], arms["auxiliary"]["NM"]["protocol"]
    elif arm in LITERATURE:
        share = literature_method(prereg, arm)
        protocol, params = transport_setting(prereg, value["transport"])
        options = dict(value["options"])
    else:
        raise ValueError(f"unknown arm {arm!r}")
    out["protocol"] = protocol
    if share != "all_pairs":
        out["share"] = share
    if options:
        from sim2d_gen3.share import validate_options
        out["share_options"] = validate_options(share, options)
    if params:
        out["protocol_params"] = params
    return out


def tuning_settings(prereg: Mapping[str, Any], allow_spec: bool = False) -> List[Dict[str, Any]]:
    """조정 설정 전체(하위 단계와 전송 포함). ``tune_a``: CUR, H37, H38 후보, 기존 방법 첫 설정 x 두 전송. ``tune_b``:
    기존 방법 나머지 격자 x **두 전송**(동결은 두 전송 모두, 실행은 사전 선택이 고른 전송만)."""
    cands, unlatch = h38_candidates(prereg, allow_spec)

    def rec(name, arm, stage, value=None, transport="-", k=0):
        return {"candidate": name, "arm": arm, "stage": stage, "value": value, "transport": transport, "k": k}
    out = [rec(REFERENCE, "CUR", "tune_a"), rec("H37", "H37", "tune_a")]
    out += [rec(f"H38_{k:02d}", "H38", "tune_a", dict(c, loss_unlatch=unlatch), k=k) for k, c in enumerate(cands)]
    for stage, pick in (("tune_a", lambda k: k == 0), ("tune_b", lambda k: k > 0)):
        for arm in LITERATURE:
            for k, opts in enumerate(literature_grid(prereg, arm)):
                if pick(k):
                    out += [rec(f"{arm}{k:02d}_{t}", arm, stage, {"options": opts, "transport": t}, t, k)
                            for t in TRANSPORTS]
    return out


def setting_conditions(prereg: Mapping[str, Any], setting: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {c: arm_condition(prereg, setting["arm"], c, setting["value"]) for c in prereg["tuning"]["conditions"]}


# ------------------------------------------------------------------------------------------------ 행 -> 에피소드
def collect(rows: Sequence[Any], prereg: Mapping[str, Any], settings: Sequence[Mapping[str, Any]], source: str
            ) -> Tuple[Dict[str, Dict[Tuple[str, str, int], Dict[str, Any]]], List[str]]:
    """행 -> {설정 이름: {(조건, 지도, 시드): 에피소드}}와 오류 목록. 설정은 (조건, arm_id, protocol_params)로 찾는다."""
    T3 = s3()
    table: Dict[Tuple[str, str, str], str] = {}
    for st in settings:
        for cond, ac in setting_conditions(prereg, st).items():
            key = (cond, T3.expected_arm_id(ac, source), T3.params_key(ac.get("protocol_params")))
            if table.setdefault(key, st["candidate"]) != st["candidate"]:
                raise ValueError(f"settings {table[key]} and {st['candidate']} share the key {key}")
    profile_cond = {v["profile"]: c for c, v in prereg["conditions"].items()}
    out: Dict[str, Dict[Tuple[str, str, int], Dict[str, Any]]] = {}
    errors: List[str] = []
    for n, r in enumerate(rows):
        if not isinstance(r, dict):
            errors.append(f"row {n}: not an object")
            continue
        bad = T3.check_tune_row(prereg, r)
        if not bad:
            aid, bad = T3.row_arm_id(r, source)
        if bad:
            errors.append(f"row {n}: {bad}")
            continue
        cond = profile_cond[r["link_profile"]]
        name = table.get((cond, aid, T3.params_key(r.get("protocol_params"))))
        if name is None:
            errors.append(f"row {n}: arm {aid} with protocol_params {r.get('protocol_params')} is not a tuning setting")
            continue
        policy = T3.dig(r, "gen2", "share", "policy")
        ep, bad = tune_select()._episode_of(r, str(policy))
        bapp = T3.dig(r, "gen2", "transport", "app_bytes_generated")
        if not bad and (not tune_select().is_int(bapp) or int(bapp) < 0):
            bad = "gen2.transport.app_bytes_generated is not a non-negative integer"
        if bad:
            errors.append(f"row {n}: {bad}")
            continue
        ep["bapp"] = int(bapp)
        key3 = (cond, ep["map_id"], ep["seed"])
        got = out.setdefault(name, {})
        if key3 in got:
            errors.append(f"row {n}: duplicate episode {key3} of {name}")
            continue
        got[key3] = ep
    return out, errors


def completeness(eps: Mapping[str, Any], names: Sequence[str], keys: Sequence[Tuple[str, str, int]],
                 failed: Set[str]) -> List[str]:
    return [f"setting {n} has {len(eps.get(n, {}))} of {len(keys)} episodes and no failure record"
            for n in names if n not in failed and set(eps.get(n, {})) != set(keys)]


# ------------------------------------------------------------------------------------------------ 실행 가능성
def reference_means(reference: Mapping[Tuple[str, str, int], Mapping[str, Any]]) -> Dict[str, float]:
    conds = {c for c, _m, _s in reference}
    return {c: statistics.fmean(min(int(e["d95"]), s3().HORIZON) for k, e in reference.items() if k[0] == c)
            for c in conds}


def z_values(episodes, reference) -> Dict[Tuple[str, str, int], float]:
    ybar = reference_means(reference)
    return {k: min(int(e["d95"]), s3().HORIZON) / ybar[k[0]] for k, e in episodes.items()}


def exchange_sum(episodes: Mapping[Tuple[str, str, int], Mapping[str, Any]]) -> Tuple[int, int]:
    ex = [e["exchange"] for k, e in episodes.items() if k[0] == EXCHANGE_CONDITION]
    return sum(int(v[0]) for v in ex), sum(int(v[1]) for v in ex)


def exchange_state(state: str, episodes) -> Tuple[str, List[int]]:
    num, den = exchange_sum(episodes)
    if state == "feasible" and (den == 0 or num / den < EXCHANGE_LIMIT):
        state = "exchange"
    return state, [num, den]


def fc_ratios(episodes, reference) -> Dict[str, float]:
    """F-C(7.3절): 조건마다 에피소드 생성 응용 바이트 합의 비(후보 대 CUR, 지도 6장 x 시드 2)."""
    out = {}
    for c in sorted({k[0] for k in reference}):
        num = sum(int(e["bapp"]) for k, e in episodes.items() if k[0] == c)
        den = sum(int(e["bapp"]) for k, e in reference.items() if k[0] == c)
        out[c] = (num / den) if den else (0.0 if num == 0 else math.inf)
    return out


# ------------------------------------------------------------------------------------------------ 선택
def preselect_method(records: Mapping[str, Mapping[str, Any]], reference) -> Dict[str, Any]:
    """7.2절 전송 사전 선택. ``records[전송] = {"episodes", "failed": bool}``. 실행 가능한 쪽에서 점수가 작은 전송, 같거나
    둘 다 불가면 T1."""
    keys = sorted(reference)
    table: Dict[str, Dict[str, Any]] = {}
    for t in TRANSPORTS:
        eps = records[t]["episodes"]
        state = s3().feasibility(eps, keys, records[t]["failed"])
        row: Dict[str, Any] = {}
        if set(eps) == set(keys):
            row["score"] = statistics.fmean(z_values(eps, reference).values())
            state, row["exchange"] = exchange_state(state, eps)
        row.update(state=state, feasible=state == "feasible")
        table[t] = row
    ok = [t for t in TRANSPORTS if table[t]["feasible"]]
    chosen = min(ok, key=lambda t: (table[t]["score"], TRANSPORTS.index(t))) if ok else "T1"
    return {"transport": chosen, "any_feasible": bool(ok), "table": table}


def preselect(prereg: Mapping[str, Any], rows: Sequence[Any], source: str, failed: Set[str] = frozenset()
              ) -> Dict[str, Any]:
    """tune_a 행에서 네 방법의 전송을 고른다. ``status``: ``SELECTED``, ``FAIL-INFEAS``(CUR 실패), ``INVALID``."""
    settings = [s for s in tuning_settings(prereg) if s["stage"] == "tune_a"]
    eps, errors = collect(rows, prereg, settings, source)
    keys = s3().expected_keys(prereg)
    out: Dict[str, Any] = {"arm_source_sha256": source, "errors": errors, "methods": {}}
    if REFERENCE in failed:
        return dict(out, status="FAIL-INFEAS", reason="a CUR episode failed twice (prereg 7.1, S3 5.1)")
    errors += completeness(eps, [s["candidate"] for s in settings], keys, failed)
    if errors:
        return dict(out, status="INVALID")
    for arm in LITERATURE:
        names = {t: f"{arm}00_{t}" for t in TRANSPORTS}
        out["methods"][arm] = preselect_method(
            {t: {"episodes": eps.get(n, {}), "failed": n in failed} for t, n in names.items()}, eps[REFERENCE])
    return dict(out, status="SELECTED")


def select_h38(candidates: Mapping[str, Mapping[str, Any]], order: Sequence[str], reference, failed: Set[str]
               ) -> Dict[str, Any]:
    """H38 후보 중 S3 5.5 실행 가능성과 F-C를 만족하는 것에서 S3 5.5 선택식."""
    keys = sorted(reference)
    records, ratios = {}, {}
    for n in order:
        eps = candidates.get(n, {})
        state = s3().feasibility(eps, keys, n in failed)
        if state == "feasible":
            ratios[n] = fc_ratios(eps, reference)
            if any(v > FC_LIMIT for v in ratios[n].values()):
                state = "bytes"
        records[n] = {"state": state, "episodes": eps}
    res = s3().selection_rule(records, order, reference)
    for n, r in ratios.items():
        res["table"][n]["fc_ratios"] = r
    return res


def futility(h38, h37, reference) -> Dict[str, Any]:
    """7.3절 무익 검사(v1.1: 30% 손실만). 조건마다 d_m = 지도 m의 평균(z(H38) - z(H37))(시드 2), 6장 평균 ≥ 0이면 무익."""
    za, zb = z_values(h38, reference), z_values(h37, reference)
    out: Dict[str, Any] = {"conditions": {}}
    for c in FUTILITY_CONDITIONS:
        keys = sorted(k for k in reference if k[0] == c)
        d = {m: statistics.fmean(za[k] - zb[k] for k in keys if k[1] == m) for m in sorted({k[1] for k in keys})}
        mean = statistics.fmean(d.values())
        out["conditions"][c] = {"map_diffs": d, "mean": mean, "futile": mean >= 0}
    out["futile"] = any(v["futile"] for v in out["conditions"].values())
    return out


def select_all(prereg: Mapping[str, Any], rows: Sequence[Any], source: str, failed: Set[str],
               preselection: Mapping[str, Any]) -> Dict[str, Any]:
    """tune_a와 tune_b 행 전체의 선택. ``status``: ``SELECTED``, ``FAIL-INFEAS``, ``FAIL-FUTILE``, ``INVALID``.
    기존 방법의 실행 불가는 전체 상태를 바꾸지 않는다(G2r FAIL-INFEAS, 평가에서 뺀다)."""
    transports = {a: preselection["methods"][a]["transport"] for a in LITERATURE}
    settings = [s for s in tuning_settings(prereg)
                if s["arm"] not in LITERATURE or s["transport"] == transports[s["arm"]] or s["stage"] == "tune_a"]
    eps, errors = collect(rows, prereg, settings, source)
    keys = s3().expected_keys(prereg)
    _cands, unlatch = h38_candidates(prereg)
    out: Dict[str, Any] = {"arm_source_sha256": source, "errors": errors, "loss_unlatch": unlatch,
                           "preselection": dict(preselection["methods"]), "literature": {}}
    if REFERENCE in failed:
        return dict(out, status="FAIL-INFEAS", reason="a CUR episode failed twice (prereg 7.1, S3 5.1)")
    errors += completeness(eps, [s["candidate"] for s in settings], keys, failed)
    if errors:
        return dict(out, status="INVALID")
    ref = eps[REFERENCE]
    for arm in LITERATURE:
        t = transports[arm]
        mine = [s for s in settings if s["arm"] == arm and s["transport"] == t]
        order = [s["candidate"] for s in mine]
        records = {}
        exchange = {}
        for n in order:
            e = eps.get(n, {})
            state = s3().feasibility(e, keys, n in failed)
            if set(e) == set(keys):
                state, exchange[n] = exchange_state(state, e)
            records[n] = {"state": state, "episodes": e}
        res = s3().selection_rule(records, order, ref)
        for n, ex in exchange.items():
            res["table"][n]["exchange"] = ex
        res["transport"] = t
        if res["chosen"]:
            res["options"] = next(s["value"]["options"] for s in mine if s["candidate"] == res["chosen"])
        out["literature"][arm] = res
    h = [s for s in settings if s["arm"] == "H38"]
    res = select_h38(eps, [s["candidate"] for s in h], ref, failed)
    out["H38"] = res
    if res["status"] != "SELECTED":
        return dict(out, status="FAIL-INFEAS", reason="every H38 candidate is infeasible (S3 5.5 step 3 or F-C)")
    res["values"] = {k: v for k, v in next(s["value"] for s in h if s["candidate"] == res["chosen"]).items()
                     if k in AXES}
    h37 = eps.get("H37", {})
    if set(h37) != set(keys):
        errors.append("H37 failed: the futility check (prereg 7.3) cannot be computed")
        return dict(out, status="INVALID")
    out["futility"] = futility(eps[res["chosen"]], h37, ref)
    if out["futility"]["futile"]:
        return dict(out, status="FAIL-FUTILE", reason="H38 is not faster than H37 on a target condition (prereg 7.3)")
    return dict(out, status="SELECTED")


def early_futility(prereg: Mapping[str, Any], rows: Sequence[Any], source: str, failed: Set[str] = frozenset()
                   ) -> Dict[str, Any]:
    """첫 하위 단계(tune_a)만으로 H38 선택과 7.3절 무익 검사를 계산한다(15절 6). H38 후보, H37, CUR이 모두 tune_a에
    있으므로 뒤의 ``select``와 같은 값이 나온다. 여기서는 보고만 하고, 평가를 막는 판정은 ``select`` 결과가 한다."""
    settings = [s for s in tuning_settings(prereg) if s["arm"] in (REFERENCE, "H37", "H38")]
    names = [s["candidate"] for s in settings]
    eps, errors = collect(rows, prereg, [s for s in tuning_settings(prereg) if s["stage"] == "tune_a"], source)
    keys = s3().expected_keys(prereg)
    if REFERENCE in failed:
        return {"status": "FAIL-INFEAS", "reason": "a CUR episode failed twice (prereg 7.1, S3 5.1)"}
    errors += completeness(eps, names, keys, failed)
    if errors:
        return {"status": "INVALID", "errors": errors}
    res = select_h38(eps, [s["candidate"] for s in settings if s["arm"] == "H38"], eps[REFERENCE], failed)
    if res["status"] != "SELECTED":
        return {"status": "FAIL-INFEAS", "reason": "every H38 candidate is infeasible (S3 5.5 step 3 or F-C)"}
    h37 = eps.get("H37", {})
    if set(h37) != set(keys):
        return {"status": "INVALID", "errors": ["H37 failed: the futility check (prereg 7.3) cannot be computed"]}
    fut = futility(eps[res["chosen"]], h37, eps[REFERENCE])
    return {"status": "FAIL-FUTILE" if fut["futile"] else "SELECTED", "chosen": res["chosen"], "futility": fut}


def selected_record(prereg: Mapping[str, Any], result: Mapping[str, Any]) -> Dict[str, Any]:
    """``phase2_freeze.selected``에 옮겨 적는 값(null을 넣지 않는다: 값이 없으면 키를 뺀다)."""
    rec: Dict[str, Any] = {"status": result["status"], "arm_source_sha256": result["arm_source_sha256"],
                           "loss_unlatch": result["loss_unlatch"]}
    if "reason" in result:
        rec["reason"] = result["reason"]
    h = result.get("H38") or {}
    if h.get("values"):
        values = dict(h["values"], loss_unlatch=result["loss_unlatch"])
        rec["H38"] = {"candidate": h["chosen"], "values": h["values"],
                      "share_options": arm_condition(prereg, "H38", "loss30", values)["share_options"]}
    if result.get("futility"):
        rec["futility"] = {c: {"mean": v["mean"], "futile": v["futile"]}
                           for c, v in result["futility"]["conditions"].items()}
    lit: Dict[str, Any] = {}
    for arm, res in (result.get("literature") or {}).items():
        protocol, params = transport_setting(prereg, res["transport"])
        entry = {"status": res["status"], "transport": res["transport"], "protocol": protocol,
                 "protocol_params": params, "preselection": result["preselection"][arm]["table"]}
        if res["status"] == "SELECTED":
            entry.update(candidate=res["chosen"], share_options=res["options"])
        else:
            entry["g2r"] = "FAIL-INFEAS"
        lit[arm] = entry
    if lit:
        rec["literature"] = lit
    return rec


def report_markdown(result: Mapping[str, Any]) -> str:
    def fmt(v):
        return "-" if v is None else (f"{v:.4f}" if isinstance(v, float) else str(v))
    lines = ["# S4 조정 선택 보고", "", f"- 상태: {result['status']}"]
    if result.get("reason"):
        lines.append(f"- 사유: {result['reason']}")
    lines += [f"- 팔 소스 해시: `{result['arm_source_sha256'][:16]}`", f"- loss_unlatch: {result.get('loss_unlatch')}"]
    if result.get("errors"):
        lines += ["", "## 입력 오류", ""] + [f"- {e}" for e in result["errors"][:50]]
    if result.get("preselection"):
        lines += ["", "## 전송 사전 선택", "", "| 방법 | 전송 | 점수 | 상태 | 교환(분자, 분모) | 선택 |", "|---|---|---|---|---|---|"]
        for arm, p in result["preselection"].items():
            for t, r in p["table"].items():
                lines.append(f"| {arm} | {t} | {fmt(r.get('score'))} | {r['state']} | {r.get('exchange', '-')} | "
                             f"{'선택' if t == p['transport'] else ''} |")
    blocks = ([("H38", result["H38"])] if result.get("H38") else []) + list((result.get("literature") or {}).items())
    for arm, res in blocks:
        lines += ["", f"## {arm}: {res['status']}" + (f", 선택 {res['chosen']}" if res.get("chosen") else ""), ""]
        if res["status"] != "SELECTED":
            lines.append("실행 가능한 후보가 없다(FAIL-INFEAS).")
            lines.append("")
        lines += ["| 후보 | 상태 | 점수 | SE | Bapp25 정규화 | 검열 |", "|---|---|---|---|---|---|"]
        for n, r in res["table"].items():
            lines.append(f"| {n} | {r['state']} | {fmt(r.get('score'))} | {fmt(r.get('se'))} | "
                         f"{fmt(r.get('bapp25_norm'))} | {fmt(r.get('censored'))} |")
    if result.get("futility"):
        lines += ["", "## 무익 검사", "", "| 조건 | 지도별 평균 차의 평균 | 무익 |", "|---|---|---|"]
        lines += [f"| {c} | {v['mean']:.5f} | {v['futile']} |" for c, v in result["futility"]["conditions"].items()]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------------ 출력 폴더 읽기
def read_rows(prereg: Mapping[str, Any], out_root: Path, stage: str, transports: Optional[Mapping[str, str]] = None
              ) -> Tuple[List[Dict[str, Any]], Set[str], List[str]]:
    """하위 단계 출력 폴더의 행, 최종 실패 설정 이름, 문제 목록. 동결 대조는 S3 ``read_stage_rows``를 쓴다."""
    queue_mod().refuse_sealed(out_root)
    p2 = prereg.get("phase2_freeze") or {}
    frozen = (p2.get("plans") or {}).get("tune")
    if not frozen or not (p2.get("expect") or {}).get("tune"):
        return [], set(), ["phase2_freeze.plans.tune or expect.tune is not frozen"]
    shards = [q for q in frozen["shards"] if q["stage"] == stage
              and (stage == "tune_a" or q["transport"] == (transports or {}).get(q["arm"]))]
    view = {"tuning": prereg["tuning"],
            "phase2_freeze": {"plans": {"tune": dict(frozen, shards=shards)}, "s3_expect": {"tune": p2["expect"]["tune"]},
                              "harness_sha256": p2.get("harness_sha256")}}
    rows, failed, problems = s3().read_stage_rows(out_root, view, "tune")
    state_path = Path(out_root) / "queue_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
    if state.get("stage") != stage:
        problems.append(f"{out_root} is not a {stage} queue output (stage {state.get('stage')!r})")
    if state.get("stopped") or state.get("skipped"):
        problems.append(f"the {stage} queue was stopped or skipped shards; run it to the end")
    return rows, failed, problems


def preselect_from(prereg: Mapping[str, Any], tune_a: Path) -> Dict[str, Any]:
    """tune_a 출력에서 사전 선택(동결 대조 포함). 문제가 있으면 ``ValueError``."""
    problems = queue_mod().source_problems(prereg)
    rows, failed, more = read_rows(prereg, tune_a, "tune_a")
    if problems + more:
        raise ValueError("; ".join((problems + more)[:10]))
    out = preselect(prereg, rows, prereg["phase2_freeze"]["arm_source_sha256"], failed)
    out["tune_a"] = str(Path(tune_a))
    return out


def cmd_preselect(a) -> int:
    prereg = load_prereg(a.prereg)
    tune_a = Path(a.tune_a).expanduser()
    out = preselect_from(prereg, tune_a)
    rows, failed, _ = read_rows(prereg, tune_a, "tune_a")
    early = early_futility(prereg, rows, prereg["phase2_freeze"]["arm_source_sha256"], failed)
    blob = json.dumps(early, ensure_ascii=False, indent=1, default=str)
    (tune_a / "analysis").mkdir(parents=True, exist_ok=True)
    (tune_a / "analysis" / "s4_futility.json").write_text(blob, encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
    print("H38 and futility (prereg 7.3, section 15 item 6):")
    print(blob)
    return 0 if out["status"] == early["status"] == "SELECTED" else 1


def write_refusal(prereg: Mapping[str, Any]) -> Optional[str]:
    """``select --write``의 덮어쓰기 방지: 이미 기록된 ``selected``나 평가 동결(phase 2) 뒤에는 쓰지 않는다."""
    if prereg.get("phase") == 2:
        return "the prereg is already phase 2 (evaluation freeze); phase2_freeze.selected is not rewritten"
    if (prereg.get("phase2_freeze") or {}).get("selected"):
        return "phase2_freeze.selected is already written; it is not overwritten"
    return None


def cur_failure_result(prereg: Mapping[str, Any], pre: Mapping[str, Any]) -> Dict[str, Any]:
    """tune_a에서 CUR이 재실행 뒤에도 실패한 경우의 선택 결과(9.3절 FAIL-INFEAS). tune_b 없이 기록한다."""
    _cands, unlatch = h38_candidates(prereg)
    return {"status": "FAIL-INFEAS", "reason": pre.get("reason") or "a CUR episode failed twice (prereg 7.1, S3 5.1)",
            "arm_source_sha256": pre["arm_source_sha256"], "loss_unlatch": unlatch,
            "errors": list(pre.get("errors") or []), "preselection": {}}


def cmd_select(a) -> int:
    prereg = load_prereg(a.prereg)
    if a.write and write_refusal(prereg):
        print(f"refused: {write_refusal(prereg)}", file=sys.stderr)
        return 3
    tune_a = Path(a.tune_a).expanduser()
    pre = preselect_from(prereg, tune_a)
    if pre["status"] == "FAIL-INFEAS":
        result = cur_failure_result(prereg, pre)
        analysis = tune_a / "analysis"
    elif pre["status"] != "SELECTED":
        print(f"refused: preselection {pre['status']}: {pre.get('reason') or pre['errors'][:5]}", file=sys.stderr)
        return 1
    elif not a.tune_b:
        print("refused: select needs --tune-b <tune_b output> when the preselection is SELECTED", file=sys.stderr)
        return 3
    else:
        tune_b = Path(a.tune_b).expanduser()
        rows_a, failed_a, _ = read_rows(prereg, tune_a, "tune_a")
        transports = {arm: pre["methods"][arm]["transport"] for arm in LITERATURE}
        rows_b, failed_b, problems = read_rows(prereg, tune_b, "tune_b", transports)
        if problems:
            print("refused:\n  " + "\n  ".join(problems[:20]), file=sys.stderr)
            return 3
        result = select_all(prereg, rows_a + rows_b, prereg["phase2_freeze"]["arm_source_sha256"],
                            failed_a | failed_b, pre)
        analysis = tune_b / "analysis"
    analysis.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(result, ensure_ascii=False, indent=1, default=str)
    (analysis / "s4_tune_select.json").write_text(blob, encoding="utf-8")
    (analysis / "s4_tune_select.md").write_text(report_markdown(result), encoding="utf-8")
    rec = selected_record(prereg, result)
    rec["report_sha256"] = hashlib.sha256(blob.encode("utf-8")).hexdigest()
    (analysis / "s4_selected.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rec, ensure_ascii=False, indent=1))
    if result["status"] == "INVALID":
        return 1
    if a.write:
        s3().write_phase2(Path(a.prereg or PREREG_PATH), {"selected": rec})
        print(f"phase2_freeze.selected written to {a.prereg or PREREG_PATH}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="S4 tuning selection (prereg section 7)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("preselect", "select"):
        p = sub.add_parser(name)
        p.add_argument("--tune-a", required=True)
        p.add_argument("--prereg", default=None)
        if name == "select":
            p.add_argument("--tune-b", default=None, help="tune_b output (not needed when CUR failed in tune_a)")
            p.add_argument("--write", action="store_true", help="write phase2_freeze.selected into the prereg JSON")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    try:
        return {"preselect": cmd_preselect, "select": cmd_select}[a.cmd](a)
    except (ValueError, queue_mod().QueueError) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
