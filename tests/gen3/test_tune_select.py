"""[Gen.3.7] 조정 선별, 조정 계획 동결, 선택식 시험(명세 11절, 20.2절, 감사 A-I1 B6). 합성 행만 쓰며 조정을 실행하지 않는다."""
import copy
import hashlib
import importlib.util
import json
import random
from pathlib import Path

import pytest

from sim2d_gen3 import share_baselines
from sim2d_gen3.share import validate_options

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("tune_select", ROOT / "scripts" / "gen3" / "tune_select.py")
ts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ts)

MAPS = [f"m{k}" for k in range(6)]


def _eps(d95, censored=(), bapp=1000.0, bctrl=100.0):
    """선택식 입력용 12 에피소드. ``d95``는 정수 하나(모두 같음) 또는 12개 목록."""
    vals = d95 if isinstance(d95, list) else [d95] * 12
    keys = [(m, s) for m in MAPS for s in (0, 1)]
    return [{"map_id": m, "seed": s, "d95": int(v), "censored": k in censored, "bapp25": bapp, "bctrl25": bctrl}
            for k, ((m, s), v) in enumerate(zip(keys, vals))]


def _rec(eps, state=None):
    if state is None:
        state = "censored" if sum(e["censored"] for e in eps) > ts.MAX_CENSORED else "feasible"
    return {"state": state, "episodes": eps}


def test_fa_loads_table():
    sizes = ts.max_control_sizes()
    assert sizes == {"marble_advert": 839, "marble_request": 799, "mocha_list_request": 75, "mocha_header_request": 89,
                     "mocha_end": 75, "mocha_endack": 78, "mocha_abort": 77, "dcrdt_ack": 80, "shi_request": 904,
                     "mocha_list_full": 209, "mocha_list_tile32": 5201, "mocha_list_tile16": 19281}
    assert {b: ts.syncb_summary_bytes(b) for b in (4, 8, 16)} == ts.SYNCB_SUMMARY_BYTES == {4: 475, 8: 175, 16: 104}

    def load(method, **o):
        return round(ts.fa_load(method, sizes, **o), 2)
    assert [load("marble_diff", advert_s=t) for t in (1, 5, 10, 20)] == [4.03, 0.81, 0.40, 0.20]
    for topic, want in (("full", [0.21, 0.10, 0.05, 0.02]), ("tile32", [2.61, 1.30, 0.65, 0.22]),
                        ("tile16", [9.36, 4.68, 2.34, 0.78])):
        assert [load("mocha_pull", topic=topic, sync_s=t) for t in (10, 20, 40, 120)] == want
    assert [load("shi_ogm_sync", request_s=t) for t in (2, 5, 10, 20)] == [2.17, 0.87, 0.43, 0.22]
    syncb = [round(ts.fa_load("neighbor_relay_syncb", sizes, block=b, sync_period=p), 3)
             for b in (4, 8, 16) for p in (5, 10, 20)]
    assert syncb == [0.091, 0.046, 0.023, 0.034, 0.017, 0.008, 0.020, 0.010, 0.005]
    assert ts.fa_load("delta_crdt", sizes, period_s=1.0) == 0.0
    assert ts.fa_verdict("marble_diff", {"advert_s": 1.0}, sizes) == "excluded"
    assert ts.fa_verdict("shi_ogm_sync", {"request_s": 2.0}, sizes) == "excluded"
    assert ts.fa_verdict("mocha_pull", {"topic": "tile32", "sync_s": 20.0}, sizes) == "boundary"
    assert ts.fa_verdict("mocha_pull", {"topic": "tile16", "sync_s": 40.0}, sizes) == "boundary"
    assert ts.fa_verdict("mocha_pull", {"topic": "tile16", "sync_s": 20.0}, sizes) == "excluded"


def test_tuning_select_rule():
    sizes = ts.max_control_sizes()
    counts = {m: len(ts.candidate_grid(m, sizes)) for m in ts.GRID_KEYS}
    assert counts == {"marble_diff": 18, "mocha_pull": 18, "delta_crdt": 15, "shi_ogm_sync": 18,
                      "neighbor_relay_syncb": 9}
    mocha = ts.candidate_grid("mocha_pull", sizes)
    assert [(o["topic"], o["sync_s"]) for o in mocha[8:]] == [("tile32", 20.0)] * 2 + [("tile32", 40.0)] * 2 + \
        [("tile32", 120.0)] * 2 + [("tile16", 40.0)] * 2 + [("tile16", 120.0)] * 2
    assert ts.candidate_grid("neighbor_relay_syncb")[0] == {"block": 4, "sync_period": 5.0}
    for method in ts.GRID_KEYS:                                   # grid keys match the implemented option schemas
        grid = ts.candidate_grid(method, sizes)
        assert all(tuple(o) == ts.GRID_KEYS[method] for o in grid)
        if method in share_baselines.REGISTRY and share_baselines.policy_class(method).IMPLEMENTED:
            for o in grid:
                validate_options(method, o)

    # c* = lowest score; the band keeps candidates within one paired SE; the band picks the fewest app bytes
    recs = {"a": _rec(_eps(100, bapp=900.0)),
            "b": _rec(_eps([100, 104] * 6, bapp=500.0)),       # score 102, SE ~ 0.60: outside the band
            "c": _rec(_eps([99, 101] * 6, bapp=400.0)),        # score 100, SE ~ 0.30: inside the band, fewer bytes
            "d": {"state": "infeasible", "episodes": _eps(90)[1:]},
            "e": _rec(_eps(80, censored={0, 1, 2}))}           # 3 censored episodes: not feasible
    out = ts.selection_rule(recs, ["a", "b", "c", "d", "e"])
    assert out["status"] == "SELECTED" and out["c_star"] == "a" and out["band"] == ["a", "c"] and out["chosen"] == "c"
    assert out["table"]["d"]["state"] == "infeasible" and out["table"]["e"]["state"] == "censored"
    assert out["table"]["c"]["se"] == pytest.approx(0.30151134, rel=1e-6)

    # ties: control bytes, then freeze order (the order argument, not the dict order); c* ties go to the earlier one
    recs = {"f3": _rec(_eps(100, bapp=500.0, bctrl=80.0)), "f2": _rec(_eps(100, bapp=500.0, bctrl=80.0)),
            "f1": _rec(_eps(100, bapp=500.0, bctrl=90.0))}
    out = ts.selection_rule(recs, ["f1", "f2", "f3"])
    assert out["c_star"] == "f1" and out["band"] == ["f1", "f2", "f3"] and out["chosen"] == "f2"
    out = ts.selection_rule(recs, ["f3", "f1", "f2"])
    assert out["c_star"] == "f3" and out["chosen"] == "f3"
    none = ts.selection_rule({"x": {"state": "infeasible", "episodes": []}, "y": _rec(_eps(100, censored={0, 1, 2}))},
                             ["x", "y"])
    assert none["status"] == "INFEASIBLE" and none["chosen"] is None
    capped = ts.selection_rule({"p": _rec(_eps(1500)), "q": _rec(_eps(1200, bapp=1.0))}, ["p", "q"])
    assert capped["table"]["p"]["score"] == 1200.0 and capped["chosen"] == "q"
    with pytest.raises(ValueError, match="order"):
        ts.selection_rule({"p": _rec(_eps(100))}, ["p", "q"])


# ------------------------------------------------------------------------------------------------ 동결 계획과 원 행(B6)
def test_tuning_plan_frozen():
    plan = ts.load_tuning_plan()
    assert plan == ts.build_tuning_plan()
    data = ts.TUNING_PLAN_PATH.read_bytes()
    assert ts.normalized_sha256(data) == ts.TUNING_PLAN_SHA256
    assert [m["map_id"] for m in plan["maps"]] == sorted(m["map_id"] for m in plan["maps"])
    assert {m["family"] for m in plan["maps"]} == {"factory"} and plan["seeds"] == [0, 1]
    assert plan["condition"] == {"policy": "r1_local_window", "rules": "off", "profile": "rate1e4",
                                 "protocol": "e2e_message_arq", "encoding": "compact", "representation": "compact",
                                 "queue": "fifo"}
    for method, entry in plan["methods"].items():
        assert [c["options"] for c in entry["candidates"]] == ts.candidate_grid(method)
        assert [c["name"] for c in entry["candidates"]] == [ts.candidate_name(method, k)
                                                            for k in range(len(entry["candidates"]))]
    fa = [c["fa"] for c in plan["methods"]["mocha_pull"]["candidates"]]
    assert fa.count("boundary") == 4 and fa.count("pass") == 14
    with pytest.raises(ts.PlanError, match="hash"):
        ts.load_tuning_plan(ts.TUNING_PLAN_PATH.parent / "20261201_s2_baseline_fidelity_spec.md")


def _fake_arm_id(setting, profile):
    blob = json.dumps([setting, profile], sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:12]


SRC = "c" * 64                                   # synthetic arm source hash shared by the rows and the selection
_IDENT = {}


def _identity(method, cand):
    """후보의 실제 팔 정체(공통 팔 모듈, 소스 ``SRC``)."""
    from sim2d_gen3.share_baselines.arm import arm_identity_from_setting
    key = (method, cand["name"])
    if key not in _IDENT:
        _IDENT[key] = arm_identity_from_setting(ts.setting_of(method, cand["options"]), "rate1e4", source=SRC)
    return _IDENT[key]


PLAN = None


def _plan():
    global PLAN
    if PLAN is None:
        PLAN = ts.load_tuning_plan()
    return PLAN


def _trace(d95, censored):
    return [0.5] * ts.HORIZON if censored else [0.5] * (d95 - 1) + [0.96]


def _trow(method, cand, m, s, d95, censored=False, app=1000, ctrl=100, exchange=(7, 10)):
    """합성 원 행. 팔 정체, 유효 옵션, 규약 설정, 프로필 해시는 실제 행과 같은 규칙으로 채운다(감사 A-I2 B-I2-1, M1)."""
    norm = ts.normalized_options(method, cand["options"])
    ident = _identity(method, cand)
    cond = ts.expected_condition()
    share = {"policy": method}
    rec = ts.recorded_share_options(method, cand["options"])
    if rec is not None:
        share["options"] = dict(rec)
    if method in ts.EXCHANGE_METHODS:
        share["exchange_completion"] = list(exchange)
    return {"split": "train_v2", "link_profile": "rate1e4", "protocol": "e2e_message_arq",
            "policy": "r1_local_window", "rules": "off", "map_id": m["map_id"], "map_family": m["family"],
            "map_sha256": m["prepared_sha256"], "seed": s, "horizon": 1200, "num_agents": 16,
            "d95": 1200 if censored else d95, "censored": censored, "coverage_trace": _trace(d95, censored),
            "share_policy": method, "share_options": dict(norm),
            "arm_id": ident["arm_id"], "arm_identity": copy.deepcopy(ident["identity"]),
            "link_record": {"profile_name": "rate1e4", "profile_hash": cond["profile_hash"]},
            "gen2": {"transport": {"encoding": "compact"}, "share": share,
                     "protocol_config": copy.deepcopy(cond["protocol_config"]),
                     "checkpoints": {"25": {"decision": 25, "carried": False, "app_bytes_generated": app,
                                            "control_app_bytes": ctrl}}}}


def _method_rows(method="marble_diff"):
    """후보 k의 D95 = 300 - 5k(마지막 후보가 가장 빠름), 응용 바이트는 후보마다 다름."""
    plan = _plan()
    rows = []
    for k, cand in enumerate(ts.frozen_candidates(method, plan)):
        for mi, m in enumerate(plan["maps"]):
            for s in (0, 1):
                rows.append(_trow(method, cand, m, s, 300 - 5 * k + (mi + s) % 3, app=1000 + 10 * k, ctrl=100))
    return rows


def _select(rows, failures=None, method="marble_diff"):
    return ts.select_method(method, rows, failures, arm_source=SRC)


def test_tune_select_raw_rows_and_order_independence():
    rows = _method_rows()
    out = _select(rows)
    assert out["status"] == "SELECTED" and out["errors"] == []
    assert out["c_star"] == "marble_diff/17" and out["chosen"] == "marble_diff/17"
    assert out["options"] == ts.frozen_candidates("marble_diff")[17]["options"]
    assert out["tuning_plan_sha256"] == ts.TUNING_PLAN_SHA256
    shuffled = list(rows)
    random.Random(5).shuffle(shuffled)
    again = _select(shuffled)
    assert {k: again[k] for k in ("chosen", "c_star", "band", "table")} == \
        {k: out[k] for k in ("chosen", "c_star", "band", "table")}
    # ties: every candidate scores the same -> the frozen order decides, whatever the row order
    tie = [dict(r, d95=300, coverage_trace=_trace(300, False)) for r in rows]
    for r in tie:
        r["gen2"] = copy.deepcopy(r["gen2"])
        r["gen2"]["checkpoints"]["25"]["app_bytes_generated"] = 500
    random.Random(9).shuffle(tie)
    res = _select(tie)
    assert res["chosen"] == "marble_diff/00" and res["band"] == [f"marble_diff/{k:02d}" for k in range(18)]


def test_tune_select_not_in_grid_rejected():
    """감사 반례: 격자 밖 후보 ``not-in-grid``(임의 지도, 시드 90)의 유일 12행이 선택되던 경우."""
    rows = _method_rows()
    plan = _plan()
    rogue = {"name": "not-in-grid", "options": {"advert_s": 2.0, "diff_s": 2.0, "scope": "hop1"}}
    for k in range(12):
        r = _trow("marble_diff", rogue, plan["maps"][0], 0, 10)
        r["map_id"], r["seed"] = f"anything_{k}", 90
        rows.append(r)
    out = _select(rows)
    assert out["status"] == "INVALID" and out["chosen"] is None
    assert any("not a frozen candidate" in e for e in out["errors"])
    rows = _method_rows()                                          # a frozen candidate's row on a foreign seed
    rows.append(dict(rows[0], seed=90))
    assert _select(rows)["status"] == "INVALID"


@pytest.mark.parametrize("case", ["d95_minus_one", "negative_app_bytes", "control_above_app", "censored_not_bool",
                                  "censored_disagrees", "float_seed", "foreign_map_hash", "wrong_split",
                                  "duplicate_key", "missing_checkpoint", "options_mismatch", "short_censored_trace",
                                  "trace_shorter_than_d95", "exchange_missing", "exchange_above_den",
                                  "exchange_float"])
def test_tune_select_invalid_rows(case):
    """감사 반례(D95 -1, 음수 응용 바이트)와 형·범위·출처 검사: 하나라도 어기면 선택하지 않는다."""
    rows = _method_rows()
    r = rows[40] = copy.deepcopy(rows[40])
    cp = r["gen2"]["checkpoints"]["25"]
    if case == "d95_minus_one":
        r["d95"] = -1
    elif case == "negative_app_bytes":
        cp["app_bytes_generated"] = -5
    elif case == "control_above_app":
        cp["control_app_bytes"] = cp["app_bytes_generated"] + 1
    elif case == "censored_not_bool":
        r["censored"] = 0
    elif case == "censored_disagrees":
        r["censored"], r["d95"] = True, 1200                       # the trace reaches 0.95 earlier
    elif case == "float_seed":
        r["seed"] = float(r["seed"])
    elif case == "foreign_map_hash":
        r["map_sha256"] = "0" * 64
    elif case == "wrong_split":
        r["split"] = "val_v2"
    elif case == "duplicate_key":
        rows.append(copy.deepcopy(r))
    elif case == "missing_checkpoint":
        del r["gen2"]["checkpoints"]
    elif case == "short_censored_trace":                       # A-I2 M3: an early stop marked as censored
        r["censored"], r["d95"], r["coverage_trace"] = True, 1200, [0.5] * 10
    elif case == "trace_shorter_than_d95":
        r["coverage_trace"] = r["coverage_trace"][:5]
    elif case == "exchange_missing":                           # A-I2 M4: the filter needs the exchange record
        del r["gen2"]["share"]["exchange_completion"]
    elif case == "exchange_above_den":
        r["gen2"]["share"]["exchange_completion"] = [11, 10]
    elif case == "exchange_float":
        r["gen2"]["share"]["exchange_completion"] = [7.0, 10]
    elif case == "options_mismatch":
        r["share_options"] = dict(r["share_options"], scope="component" if r["share_options"]["scope"] == "hop1"
                                  else "hop1")
    out = _select(rows)
    assert out["status"] == "INVALID" and out["chosen"] is None and out["errors"]


def test_tune_select_missing_candidate():
    """감사 반례: 빠진 후보를 탐지하지 않던 경우."""
    rows = [r for r in _method_rows() if r["arm_id"] != _method_rows()[0]["arm_id"]]
    out = _select(rows)
    assert out["status"] == "INVALID" and any("marble_diff/00: missing keys" in e for e in out["errors"])
    rows = _method_rows()[:-1]                                     # one key of the last candidate
    assert _select(rows)["status"] == "INVALID"


def test_tune_select_failure_ledger():
    rows = _method_rows()
    plan = _plan()
    last = ts.frozen_candidates("marble_diff", plan)[17]
    m0 = plan["maps"][0]["map_id"]
    dropped = [r for r in rows if not (r["arm_id"] == rows[-1]["arm_id"] and r["map_id"] == m0 and r["seed"] == 0)]
    fail = [{"candidate": last["name"], "map_id": m0, "seed": 0, "attempts": ["failed", "failed"]}]
    out = _select(dropped, fail)                                   # rerun failed again: that candidate is infeasible
    assert out["status"] == "SELECTED" and out["table"][last["name"]]["state"] == "infeasible"
    assert out["chosen"] == "marble_diff/16"
    for bad in ([dict(fail[0], attempts=["failed"])],                       # rerun not done
                [dict(fail[0], attempts=["failed", "failed", "ok"])],       # more than one rerun
                [dict(fail[0], attempts=["failed", "ok"])],                 # rerun ok but the row is missing
                fail + fail,                                                 # duplicate record
                [dict(fail[0], candidate="not-in-grid")]):
        assert _select(dropped, bad)["status"] == "INVALID"
    assert _select(rows, fail)["status"] == "INVALID"              # failed twice but the row exists
    ok = [{"candidate": last["name"], "map_id": m0, "seed": 0, "attempts": ["failed", "ok"]}]
    assert _select(rows, ok)["chosen"] == "marble_diff/17"         # the rerun row is used


def test_tune_select_all_infeasible_and_duplicate_arm_ids():
    rows = _method_rows()
    plan = _plan()
    fails, keep = [], []
    first = {}
    for r in rows:
        k = (r["arm_id"], r["map_id"], r["seed"])
        if r["arm_id"] not in first:
            first[r["arm_id"]] = (r["map_id"], r["seed"])
        if first[r["arm_id"]] == (r["map_id"], r["seed"]):
            continue
        keep.append(r)
    names = {r["arm_id"]: None for r in rows}
    for k, cand in enumerate(ts.frozen_candidates("marble_diff", plan)):
        fails.append({"candidate": cand["name"], "map_id": plan["maps"][0]["map_id"], "seed": 0,
                      "attempts": ["failed", "failed"]})
    out = _select(keep, fails)
    assert out["status"] == "INFEASIBLE" and out["chosen"] is None and len(names) == 18
    out = ts.select_method("marble_diff", rows, None, arm_id_fn=lambda s, p: "same")
    assert out["status"] == "INVALID" and any("same arm_id" in e for e in out["errors"])


def test_tune_select_real_arm_ids():
    """공통 쪽 팔 식별자(``share_baselines.arm.arm_id_from_setting``)로 모든 동결 후보의 식별자가 계산되고 서로 다르다."""
    from sim2d_gen3.share_baselines import arm as _arm
    plan = _plan()
    seen = {}
    for method in plan["methods"]:
        for cand in ts.frozen_candidates(method, plan):
            setting = ts.setting_of(method, cand["options"])
            aid = ts.arm_id_for(setting, "rate1e4")
            assert aid == _arm.arm_id_from_setting(setting, "rate1e4") and len(aid) == 12
            assert aid not in seen, (cand["name"], seen.get(aid))
            seen[aid] = cand["name"]
    assert len(seen) == 18 + 18 + 15 + 18 + 9


def test_select_public_formula_rejects_invalid_values():
    """공용 선택식 ``select``도 감사 반례(D95 -1, 음수 응용 바이트)를 선택 가능으로 두지 않는다."""
    good = _eps(100, bapp=900.0)
    fast = _eps(50, bapp=100.0)
    fast[3]["d95"] = -1
    cheap = _eps(100, bapp=-5.0)
    out = ts.select([("good", good), ("fast", fast), ("cheap", cheap)])
    assert out["chosen"] == "good" and out["table"]["fast"]["state"] == "invalid"
    assert out["table"]["cheap"]["state"] == "invalid"
    assert ts.feasibility(_eps(100)[:11]) == "incomplete"
    assert ts.feasibility([dict(e, failed=(k == 0)) for k, e in enumerate(_eps(100))]) == "infeasible"
    with pytest.raises(ValueError, match="unique"):
        ts.select([("a", good), ("a", good)])


# ------------------------------------------------------------------------------------------------ 실제 원 행(A-I2)
REAL = Path(__file__).resolve().parent / "fixtures" / "gen37_real_eval_rows.json"


def _real():
    return json.loads(REAL.read_text(encoding="utf-8"))


@pytest.mark.parametrize("method", list(ts.GRID_KEYS))
def test_tune_select_real_eval_rows(method):
    """감사 A-I2 B-I2-1: 실제 ``eval_suite.py``가 만든 조정 원 행(방법마다 동결 후보 하나, train_v2 첫 지도, 시드 0)이 행 검증을
    모두 통과한다. 남는 오류는 실행하지 않은 다른 키의 결측뿐이다. syncb 행은 ``gen2.share.options``에 기본값을 담는다."""
    real = _real()
    row = real["tune"][method]
    src = row["arm_identity"]["source"]
    cand = next(c for c in ts.frozen_candidates(method) if c["name"] == real["candidates"][method])
    assert ts.check_tune_row(method, row, cand, src) is None
    out = ts.select_method(method, [row], arm_source=src)
    assert out["status"] == "INVALID"
    assert not [e for e in out["errors"] if e.startswith("row ")], out["errors"][:3]
    assert all(": missing keys" in e for e in out["errors"])
    assert not any(e.startswith(cand["name"] + ":") and "('" + row["map_id"] + "', 0)" in e
                   for e in out["errors"])                          # the real row filled its own key
    if method == "neighbor_relay_syncb":
        assert row["gen2"]["share"]["options"] == {"block": 4, "cap": 400, "hold_s": None, "near_cells": 40.0,
                                                   "sync_period": 5.0}
        assert row["share_options"] == {"block": 4, "sync_period": 5.0}


@pytest.mark.parametrize("case", ["identity_tampered", "identity_rehashed_source", "protocol_config", "profile_hash",
                                  "effective_options_without_defaults", "sensitivity_switch",
                                  "share_options_with_defaults", "gen2_policy"])
def test_tune_select_forged_real_row(case):
    """감사 A-I2 M1: 팔 정체 위조, 규약 설정·프로필 해시 위조, 유효 옵션·지정 옵션 혼동은 행 오류로 거부된다."""
    from sim2d_gen3.share_baselines.arm import arm_id_of_identity
    row = copy.deepcopy(_real()["tune"]["neighbor_relay_syncb"])
    src = row["arm_identity"]["source"]
    if case == "identity_tampered":
        row["arm_identity"] = {"tampered": True}
    elif case == "identity_rehashed_source":                     # a self-consistent identity from another source
        row["arm_identity"]["source"] = "0" * 64
        row["arm_id"] = arm_id_of_identity(row["arm_identity"])
    elif case == "protocol_config":
        row["gen2"]["protocol_config"]["ack_timeout_s"] = 999.0
    elif case == "profile_hash":
        row["link_record"]["profile_hash"] = "0" * 64
    elif case == "effective_options_without_defaults":
        row["gen2"]["share"]["options"] = dict(row["share_options"])
    elif case == "sensitivity_switch":
        row["gen2"]["share"]["options"]["i0_positions"] = False
    elif case == "share_options_with_defaults":
        row["share_options"] = dict(row["gen2"]["share"]["options"])
    elif case == "gen2_policy":
        row["gen2"]["share"]["policy"] = "neighbor_relay_prio"
    out = ts.select_method("neighbor_relay_syncb", [row], arm_source=src)
    assert out["status"] == "INVALID" and any(e.startswith("row 0") for e in out["errors"]), case


def test_selection_exchange_filter():
    """감사 A-I2 M4(명세 11.3절 필터): 교환 완료율 < 0.50 후보는 선택 대상이 아니다. 0.50은 통과, 분모 0은 미달, 완료율이
    정의되지 않는 후보(None)는 통과한 것으로 본다. 남는 후보가 없으면 INFEASIBLE."""
    recs = {"fast": dict(_rec(_eps(80, bapp=100.0)), exchange=[49, 100]),
            "edge": dict(_rec(_eps(100, bapp=900.0)), exchange=[50, 100]),
            "zero": dict(_rec(_eps(70)), exchange=[0, 0]),
            "none": dict(_rec(_eps(120)), exchange=None)}
    out = ts.selection_rule(recs, ["fast", "edge", "zero", "none"])
    assert out["table"]["fast"]["state"] == "exchange" and out["table"]["zero"]["state"] == "exchange"
    assert out["table"]["fast"]["exchange_rate"] == 0.49 and out["table"]["zero"]["exchange_rate"] is None
    assert out["table"]["edge"]["state"] == "feasible" and out["table"]["none"]["state"] == "feasible"
    assert out["c_star"] == "edge" and out["chosen"] == "edge"
    low = ts.selection_rule({"a": dict(_rec(_eps(80)), exchange=[1, 10])}, ["a"])
    assert low["status"] == "INFEASIBLE" and low["chosen"] is None
    eps_low = [dict(e, exchange=[4, 10]) for e in _eps(50)]          # public select: exchange on every episode
    eps_ok = [dict(e, exchange=[6, 10]) for e in _eps(100)]
    out = ts.select([("low", eps_low), ("ok", eps_ok), ("plain", _eps(200))])
    assert out["table"]["low"]["state"] == "exchange" and out["chosen"] == "ok"
    mixed = _eps(100)
    mixed[0] = dict(mixed[0], exchange=[1, 2])
    assert ts.feasibility(mixed) == "invalid"


def test_tune_select_exchange_filter_raw_rows():
    """운영 선택에서 가장 빠른 후보의 교환 완료율이 0.40이면 그 후보는 ``exchange`` 상태로 빠지고 다음 후보가 선택된다.
    모든 후보가 미달이면 INFEASIBLE(G2 FAIL-INFEAS). 제안 Relay 계열은 교환 기록 없이 선택된다."""
    rows = _method_rows()
    last = rows[-1]["arm_id"]
    for k, r in enumerate(rows):
        if r["arm_id"] == last:
            rows[k] = copy.deepcopy(r)
            rows[k]["gen2"]["share"]["exchange_completion"] = [4, 10]
    out = _select(rows)
    assert out["status"] == "SELECTED" and out["table"]["marble_diff/17"]["state"] == "exchange"
    assert out["table"]["marble_diff/17"]["exchange"] == [48, 120] and out["chosen"] == "marble_diff/16"
    low = copy.deepcopy(_method_rows())
    for r in low:
        r["gen2"]["share"]["exchange_completion"] = [0, 3]
    assert _select(low)["status"] == "INFEASIBLE"
    syncb = _method_rows("neighbor_relay_syncb")
    assert all("exchange_completion" not in r["gen2"]["share"] for r in syncb)
    res = _select(syncb, method="neighbor_relay_syncb")
    assert res["status"] == "SELECTED" and "exchange" not in res["table"][res["chosen"]]
