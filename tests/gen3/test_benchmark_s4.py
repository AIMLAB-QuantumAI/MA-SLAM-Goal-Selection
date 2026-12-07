"""[Gen.3.8] S4 실행기와 조정 선택 도구(사전등록 `docs/research/proposal/20261207_gen38_prereg.md` 5절, 7절, 8절, 12절).

``share.py``에 Gen.3.8 모듈 옵션이 아직 없으면 옵션 정규화만 대리 함수로 바꿔 계획 수와 기록 규칙을 확인한다.
"""
import copy
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


T = _load("t_s4_tune", "scripts/gen3/benchmark_s4_tune.py")
Q = _load("t_s4_queue", "scripts/gen3/benchmark_s4_queue.py")
PRE = T.load_prereg()
CONDS = list(PRE["tuning"]["conditions"])
MAPS = list(PRE["tuning"]["maps"]["ids"])
KEYS = [(c, m, s) for c in CONDS for m in MAPS for s in (0, 1)]
T1 = {a: "T1" for a in T.LITERATURE}


def _pre(**p2):
    pre = copy.deepcopy(PRE)
    pre["phase2_freeze"].update(p2)
    return pre


@pytest.fixture(autouse=True)
def _module_options(monkeypatch):
    import sim2d_gen3.share as share
    real = share.validate_options
    if "mod_loss" in share.option_schema("hybrid_rah"):
        return

    def fake(name, options):
        extra = {k: v for k, v in options.items() if k.startswith(("mod_", "loss_", "reach_", "budget_"))}
        out = dict(real(name, {k: v for k, v in options.items() if k not in extra}), **extra)
        return dict(sorted(out.items()))
    monkeypatch.setattr(share, "validate_options", fake)


def _eps(d95=100, censored=False, bapp=1000, exchange=(9, 10)):
    def val(v, k):
        return v(*k) if callable(v) else v
    return {k: {"map_id": k[1], "seed": k[2], "d95": val(d95, k), "censored": val(censored, k), "bapp": val(bapp, k),
                "bapp25": val(bapp, k), "bctrl25": 0, "exchange": list(val(exchange, k))} for k in KEYS}


# ------------------------------------------------------------------------------------------------ 계획 수
def test_tuning_counts_and_substages():
    full = Q.stage_layout(PRE, "tune", allow_spec=True)
    a = Q.counts(Q.stage_layout(PRE, "tune_a", allow_spec=True))
    b = Q.counts(Q.stage_layout(PRE, "tune_b", T1, allow_spec=True))
    assert (a["shards"], a["episodes"]) == (18, 1512)           # CUR, H37, H38 8, 사전 선택 4 x 2
    assert (b["shards"], b["episodes"]) == (65, 5460)           # 17 + 17 + 14 + 17
    assert a["shards"] + b["shards"] == PRE["tuning"]["total_settings"] == 83
    assert a["episodes"] + b["episodes"] == PRE["tuning"]["total_episodes"] == 6972
    assert len(full["shards"]) == 18 + 2 * 65                   # 동결은 tune_b의 두 전송 모두
    mix = dict(T1, MB="TCP08")
    mixed = Q.stage_layout(PRE, "tune_b", mix, allow_spec=True)["shards"]
    assert {s["transport"] for s in mixed if s["arm"] == "MB"} == {"TCP08"}
    assert {s["transport"] for s in mixed if s["arm"] != "MB"} == {"T1"}


def test_evaluation_counts_and_priorities():
    c = Q.counts(Q.stage_layout(PRE, "eval", allow_spec=True))["by_priority"]
    assert c["P1(required)"]["episodes"] == 37800 and c["P1(required)"]["shards"] == 18 * 7 * 5
    assert c["P2"]["episodes"] == 2100 and c["P3"]["episodes"] == 840
    assert c["P2"]["episodes"] + c["P3"]["episodes"] == 2940


def test_infeasible_literature_is_left_out_and_failed_selection_refused():
    sel = {"status": "SELECTED", "loss_unlatch": True,
           "H38": {"values": {"loss_phi_hi": 0.25, "reach_kappa_min": 0.75, "budget_beta": 1.05}},
           "literature": {a: {"status": "SELECTED", "transport": "TCP08", "share_options": T.literature_grid(PRE, a)[1]}
                          for a in T.LITERATURE}}
    sel["literature"]["DC"] = {"status": "INFEASIBLE", "transport": "T1"}
    layout = Q.stage_layout(_pre(selected=sel), "eval")
    assert Q.counts(layout)["by_priority"]["P1(required)"]["episodes"] == 17 * 2100
    assert layout["custom"]["s4e_MB_r4"]["protocol"] == "tcp_like"
    with pytest.raises(Q.QueueError):
        Q.stage_layout(_pre(selected=dict(sel, status="FAIL-FUTILE")), "eval")
    with pytest.raises(Q.QueueError):
        Q.stage_layout(PRE, "eval")


# ------------------------------------------------------------------------------------------------ 팔 옵션(3.1절)
def test_module_option_record_rule():
    values = {"loss_phi_hi": 0.15, "reach_kappa_min": 1.0, "budget_beta": 1.15, "loss_unlatch": False}
    s3 = json.loads((ROOT / "docs/research/proposal/20261202_s3_prereg.json").read_text(encoding="utf-8"))
    h10 = s3["phase2_freeze"]["selected"]["H"]["share_options"]
    assert T.arm_condition(PRE, "H37", "loss30", values)["share_options"] == h10
    for arm, spec in PRE["arms"]["factorial"].items():
        opts = T.arm_condition(PRE, arm, "loss30", values)["share_options"]
        added = set(opts) - set(h10)
        want = set(spec["added_share_options"]) | ({"loss_unlatch"} if spec["mod_loss"] == "on" else set())
        assert added == want, arm
        assert all(spec[m] == "on" for m in ("mod_loss", "mod_reach", "mod_budget") if m in opts)
    keep = T.arm_condition(PRE, "H38", "loss30", dict(values, loss_unlatch=True))["share_options"]
    assert "loss_unlatch" not in keep
    hr = T.arm_condition(PRE, "HR", "loss30")["share_options"]
    assert hr == dict(h10, mode_lock="relay")


def test_pilot_replacements_define_the_h38_grid():
    cands = [{"loss_phi_hi": p, "reach_kappa_min": 1.0, "budget_beta": b, "loss_unlatch": False}
             for p in (0.1, 0.2) for b in (1.15, 1.05)]
    pre = _pre(pilot_replacements={"final_H38_candidates": cands, "loss_unlatch": False})
    got, unlatch = T.h38_candidates(pre)
    assert len(got) == 4 and unlatch is False
    assert len([s for s in T.tuning_settings(pre) if s["arm"] == "H38"]) == 4
    with pytest.raises(ValueError):
        T.h38_candidates(PRE)                                    # 시운전 전에는 운영 값이 없다
    with pytest.raises(ValueError):
        T.h38_candidates(_pre(pilot_replacements={"final_H38_candidates": cands[::-1], "loss_unlatch": False}))
    with pytest.raises(ValueError):
        T.h38_candidates(_pre(pilot_replacements={"final_H38_candidates": None, "loss_unlatch": True}))


# ------------------------------------------------------------------------------------------------ 선택 규칙
def test_fc_filter():
    ref = _eps()
    over = _eps(d95=50, bapp=lambda c, m, s: 1160 if c == "wifi5_office" else 500)   # 한 조건만 1.16
    ok = _eps(d95=90, bapp=1150)                                                       # 정확히 1.15는 통과
    res = T.select_h38({"a": over, "b": ok}, ["a", "b"], ref, set())
    assert res["table"]["a"]["state"] == "bytes" and res["chosen"] == "b"
    assert res["table"]["a"]["fc_ratios"]["wifi5_office"] == pytest.approx(1.16)
    assert T.select_h38({"a": over}, ["a"], ref, set())["status"] == "INFEASIBLE"
    cens = _eps(d95=1200, censored=lambda c, m, s: c == "loss30" and m in MAPS[:2])     # 4/12 검열
    assert T.select_h38({"a": cens}, ["a"], ref, set())["table"]["a"]["state"] == "censored"


def test_futility_rule():
    ref, h37 = _eps(), _eps()
    faster = _eps(d95=lambda c, m, s: 90 if c in T.FUTILITY_CONDITIONS else 130)
    assert T.futility(faster, h37, ref)["futile"] is False
    one = _eps(d95=lambda c, m, s: 90 if c == "loss30" else 100)                     # sub-GHz 차 0 -> 무익
    got = T.futility(one, h37, ref)
    assert got["futile"] and got["conditions"]["sub_ghz_lowrate"]["mean"] == 0
    assert got["conditions"]["loss30"]["mean"] == pytest.approx(-0.1) and not got["conditions"]["loss30"]["futile"]
    assert len(got["conditions"]["loss30"]["map_diffs"]) == 6


def test_transport_preselection_rule():
    ref = _eps()

    def pick(t1, tcp, f1=False, f2=False):
        return T.preselect_method({"T1": {"episodes": t1, "failed": f1}, "TCP08": {"episodes": tcp, "failed": f2}}, ref)
    assert pick(_eps(100), _eps(90))["transport"] == "TCP08"
    assert pick(_eps(100), _eps(100))["transport"] == "T1"                           # 동점
    low = _eps(80, exchange=lambda c, m, s: (4, 10) if c == "rate1e4" else (10, 10))  # 10 kbit/s 0.40
    got = pick(_eps(120), low)
    assert got["transport"] == "T1" and got["table"]["TCP08"]["state"] == "exchange"
    assert got["table"]["TCP08"]["score"] < got["table"]["T1"]["score"]               # 점수는 함께 기록
    both = pick(_eps(100), _eps(50), f1=True, f2=True)
    assert both["transport"] == "T1" and not both["any_feasible"]
    half = _eps(90, exchange=lambda c, m, s: (5, 10) if c == "rate1e4" else (0, 10))  # 0.50은 통과
    assert pick(_eps(100), half)["transport"] == "TCP08"
    assert pick(_eps(100), _eps(90, exchange=(0, 0)))["table"]["TCP08"]["state"] == "exchange"


def _fake_collect(monkeypatch, table):
    monkeypatch.setattr(T, "collect", lambda rows, pre, settings, source: (
        {s["candidate"]: table(s) for s in settings}, []))


def test_select_all_statuses(monkeypatch):
    pre = _pre(pilot_replacements={"final_H38_candidates": PRE["tuning"]["H38"]["candidates"], "loss_unlatch": True})
    presel = {"methods": {a: {"transport": "T1", "table": {}} for a in T.LITERATURE}}

    def table(s):
        if s["arm"] == "H38":
            return _eps(80)
        if s["arm"] == "DC":
            return _eps(90, exchange=(0, 10))
        return _eps(100)
    _fake_collect(monkeypatch, table)
    res = T.select_all(pre, [], "a" * 64, set(), presel)
    assert res["status"] == "SELECTED" and res["H38"]["chosen"] == "H38_00"
    rec = T.selected_record(pre, res)
    assert rec["literature"]["DC"]["g2r"] == "FAIL-INFEAS" and "candidate" not in rec["literature"]["DC"]
    assert rec["literature"]["MB"]["candidate"] == "MB00_T1"
    assert Q.Q3.s3tune().null_paths(rec) == []
    assert "무익 검사" in T.report_markdown(res)
    assert Q.counts(Q.stage_layout(_pre(selected=rec), "eval"))["by_priority"]["P1(required)"]["episodes"] == 35700
    _fake_collect(monkeypatch, lambda s: _eps(100))
    assert T.select_all(pre, [], "a" * 64, set(), presel)["status"] == "FAIL-FUTILE"
    assert T.select_all(pre, [], "a" * 64, {"CUR"}, presel)["status"] == "FAIL-INFEAS"
    _fake_collect(monkeypatch, lambda s: _eps(80, bapp=2000) if s["arm"] == "H38" else _eps(100))
    assert T.select_all(pre, [], "a" * 64, set(), presel)["status"] == "FAIL-INFEAS"


def test_early_futility_uses_tune_a_only(monkeypatch):
    pre = _pre(pilot_replacements={"final_H38_candidates": PRE["tuning"]["H38"]["candidates"], "loss_unlatch": True})
    names = [x["candidate"] for x in T.tuning_settings(pre) if x["arm"] in ("CUR", "H37", "H38")]
    assert all(x["stage"] == "tune_a" for x in T.tuning_settings(pre) if x["candidate"] in names)
    table = {n: _eps(d95=100) for n in names}
    for n in names:
        if n.startswith("H38"):
            table[n] = _eps(d95=90)
    monkeypatch.setattr(T, "collect", lambda *a: (table, []))
    monkeypatch.setattr(T, "completeness", lambda *a: [])
    assert T.early_futility(pre, [], "a" * 64)["status"] == "SELECTED"
    table["H37"] = _eps(d95=80)
    assert T.early_futility(pre, [], "a" * 64)["status"] == "FAIL-FUTILE"
    assert T.early_futility(pre, [], "a" * 64, {"CUR"})["status"] == "FAIL-INFEAS"


# ------------------------------------------------------------------------------------------------ 동결, 봉인, 시드
def test_freeze_mismatch_is_refused(monkeypatch):
    now = {"harness_sha256": "h" * 64, "source_sha256": "s" * 64, "arm_source_sha256": "a" * 64}
    monkeypatch.setattr(Q.Q3, "code_hashes", lambda root=None: dict(now))
    good = _pre(pilot_replacements={"x": 1}, plans={"tune": {"shards": []}}, expect={"tune": {"a": 1}}, **now)
    good["phase"] = 1
    Q.check_stage(good, "tune_a")
    for key in now:
        bad = copy.deepcopy(good)
        bad["phase2_freeze"][key] = "0" * 64
        with pytest.raises(Q.QueueError, match="FAIL-FREEZE"):
            Q.check_stage(bad, "tune_a")
    with pytest.raises(Q.QueueError, match="FAIL-FREEZE"):
        Q.check_stage(good, "eval")
    with pytest.raises(Q.QueueError, match="FAIL-FREEZE"):
        Q.check_stage(dict(PRE, phase=1), "tune_a")


def test_changed_plan_settings_differ_from_the_freeze():
    layout = Q.stage_layout(PRE, "tune_a", allow_spec=True)
    sh = layout["shards"][0]
    one = dict(layout, shards=[sh])
    plan = Q.plans_for(PRE, one)[0][1]
    assert plan["checkpoints"] == [25] and plan["split"] == "train_v2"
    changed = copy.deepcopy(PRE)
    changed["common"]["horizon"] = 600
    assert Q.plans_for(changed, one)[0][1]["plan_id"] != plan["plan_id"]


def test_sealed_split_is_refused():
    for name in Q.SEALED:
        with pytest.raises(Q.QueueError, match="sealed"):
            Q.refuse_sealed(f"/home/x/{name}/out")
        bad = copy.deepcopy(PRE)
        bad["evaluation"]["split"] = name
        with pytest.raises(Q.QueueError, match="sealed"):
            Q.stage_layout(bad, "eval", allow_spec=True)
        row = {"split": name}
        assert T.s3().check_tune_row(PRE, row)


def test_seed_check(tmp_path):
    (tmp_path / "s3" / "plans").mkdir(parents=True)
    (tmp_path / "s3" / "plans" / "p.json").write_text(
        json.dumps({"split": "val_v2", "seeds": [0, 1], "units": [{"seed": 1}]}), encoding="utf-8")
    (tmp_path / "rows").mkdir()
    (tmp_path / "rows" / "u.jsonl").write_text(json.dumps({"split": "train_v2", "seed": 5}) + "\n", encoding="utf-8")
    (tmp_path / "rl").mkdir()
    (tmp_path / "rl" / "spec.json").write_text(json.dumps({"split": "val_v2", "seeds": [7]}), encoding="utf-8")
    got = Q.check_seeds(PRE, [tmp_path])
    assert got["used_seeds"] == [0, 1] and got["plans"] == 1 and got["rows"] == 1
    cur = tmp_path / "current"
    cur.mkdir()
    (cur / "u.jsonl").write_text(json.dumps({"split": "val_v2", "seed": 9}) + "\n", encoding="utf-8")
    Q.check_seeds(PRE, [tmp_path], exclude=[cur])                   # 지금 실행의 출력은 뺀다(재시작)
    with pytest.raises(Q.QueueError, match=r"\[9\]"):
        Q.check_seeds(PRE, [tmp_path])


def test_optional_shards_wait_for_required_ones():
    req, p2 = {"priority": 1, "required": True}, {"priority": 2, "required": False}
    assert Q.launchable(p2, [req], {}, 100.0, 18.0) == (False, None)
    assert Q.launchable({"priority": 3, "required": False}, [], {}, 100.0, 18.0) == (True, None)
    assert Q.Q3.launchable is Q.launchable and Q.Q3.verify_queue is Q.verify_queue
