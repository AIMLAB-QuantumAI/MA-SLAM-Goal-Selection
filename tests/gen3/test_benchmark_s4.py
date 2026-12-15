"""[Gen.3.8] S4 실행기와 조정 선택 도구(사전등록 `docs/research/proposal/20261207_gen38_prereg.md` 5절, 7절, 8절, 12절).

``share.py``에 Gen.3.8 모듈 옵션이 아직 없으면 옵션 정규화만 대리 함수로 바꿔 계획 수와 기록 규칙을 확인한다.
"""
import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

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
# 평가 동결 커밋(9367e9d)이 실제 사전등록의 phase2_freeze.selected를 채웠다. 아래 시험은 선택 전 상태에서 도구의
# 분기를 보므로 메모리 사본에서만 비운다(파일은 그대로).
PRE["phase2_freeze"]["selected"] = None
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
    assert (a["shards"], a["episodes"]) == (14, 1176)           # CUR, H37, H38 4(L x B), 사전 선택 4 x 2 (v1.1)
    assert (b["shards"], b["episodes"]) == (65, 5460)           # 17 + 17 + 14 + 17
    assert a["shards"] + b["shards"] == PRE["tuning"]["total_settings"] == 79
    assert a["episodes"] + b["episodes"] == PRE["tuning"]["total_episodes"] == 6636
    assert len(full["shards"]) == 14 + 2 * 65                   # 동결은 tune_b의 두 전송 모두
    assert len(PRE["tuning"]["H38"]["candidates"]) == 4         # phi x beta, G 축 없음
    mix = dict(T1, MB="TCP08")
    mixed = Q.stage_layout(PRE, "tune_b", mix, allow_spec=True)["shards"]
    assert {s["transport"] for s in mixed if s["arm"] == "MB"} == {"TCP08"}
    assert {s["transport"] for s in mixed if s["arm"] != "MB"} == {"T1"}


def test_evaluation_counts_and_priorities():
    c = Q.counts(Q.stage_layout(PRE, "eval", allow_spec=True))["by_priority"]
    assert c["P1(required)"]["episodes"] == 29400 and c["P1(required)"]["shards"] == 14 * 7 * 5   # 요인 4 + 전송 6 + 기존 4
    assert c["P2"]["episodes"] == 2100 and c["P3"]["episodes"] == 840
    assert c["P2"]["episodes"] + c["P3"]["episodes"] == 2940


def test_infeasible_literature_is_left_out_and_failed_selection_refused():
    sel = {"status": "SELECTED", "loss_unlatch": True,
           "H38": {"values": {"loss_phi_hi": 0.25, "budget_beta": 1.05}},
           "literature": {a: {"status": "SELECTED", "transport": "TCP08", "share_options": T.literature_grid(PRE, a)[1]}
                          for a in T.LITERATURE}}
    sel["literature"]["DC"] = {"status": "INFEASIBLE", "transport": "T1"}
    layout = Q.stage_layout(_pre(selected=sel), "eval")
    assert Q.counts(layout)["by_priority"]["P1(required)"]["episodes"] == 13 * 2100       # 14팔 - DC
    assert not any(s["arm"] == "DC" for s in layout["shards"])
    assert layout["custom"]["s4e_MB_r4"]["protocol"] == "tcp_like"
    off = _pre(selected=dict(sel, status="FAIL-FUTILE"))
    off["g2r"]["futile_route"]["enabled"] = False                  # v1.3 경로가 꺼져 있으면 FAIL-FUTILE은 평가하지 않는다
    with pytest.raises(Q.QueueError):
        Q.stage_layout(off, "eval")
    for status in ("FAIL-INFEAS", "FAIL-REGRESS", "INVALID"):
        with pytest.raises(Q.QueueError):
            Q.stage_layout(_pre(selected=dict(sel, status=status)), "eval")
    with pytest.raises(Q.QueueError):
        Q.stage_layout(PRE, "eval")


# ------------------------------------------------------------------------------------------------ v1.3: 9.7절 경로
def _futile_sel(drop=()):
    sel = {"status": "FAIL-FUTILE", "loss_unlatch": True,
           "H38": {"values": {"loss_phi_hi": 0.15, "budget_beta": 1.05}},
           "literature": {a: {"status": "SELECTED", "transport": "T1", "share_options": T.literature_grid(PRE, a)[1]}
                          for a in T.LITERATURE}}
    for a in drop:
        sel["literature"][a] = {"status": "INFEASIBLE", "transport": "T1"}
    return sel


def test_futile_route_spec_is_enabled_and_matches_the_tools():
    route = PRE["g2r"]["futile_route"]
    assert route["enabled"] is True and route["proposed_arm"] == T.FUTILE_ROUTE_ARM == "H37"
    assert T.futile_route_problems(PRE) == [] and "v1.3" in PRE["amendment"]
    assert T.eval_route(_pre(selected=_futile_sel())) == T.ROUTE_G2R_H37
    assert T.eval_route(_pre(selected=dict(_futile_sel(), status="SELECTED"))) == T.ROUTE_FULL
    assert T.eval_route(PRE) is None
    # 감사 v1.3 MINOR-5: 세 필드 어긋남과 불리언이 아닌 enabled는 모두 경로 없음(평가 계획 거부)
    for field, value in (("proposed_arm", "H38"), ("when", "FAIL-INFEAS"), ("route", "full")):
        bad = _pre(selected=_futile_sel())
        bad["g2r"]["futile_route"][field] = value
        assert T.eval_route(bad) is None and any(field in m for m in T.futile_route_problems(bad))
        with pytest.raises(Q.QueueError, match=field):
            Q.stage_layout(bad, "eval")
    for value in ("true", 1, None):
        bad = _pre(selected=_futile_sel())
        bad["g2r"]["futile_route"]["enabled"] = value
        assert T.eval_route(bad) is None and T.futile_route_problems(bad) == []
        with pytest.raises(Q.QueueError):
            Q.stage_layout(bad, "eval")
    gone = _pre(selected=_futile_sel())
    del gone["g2r"]["futile_route"]
    assert T.eval_route(gone) is None


def test_futile_route_plan_holds_h37_and_the_feasible_baselines_only():
    layout = Q.stage_layout(_pre(selected=_futile_sel(drop=("DC", "SH"))), "eval")
    arms = {s["arm"] for s in layout["shards"]}
    assert arms == {"H37", "MB", "MO"}
    c = Q.counts(layout)["by_priority"]
    assert set(c) == {"P1(required)"} and c["P1(required)"]["episodes"] == 3 * 2100
    assert c["P1(required)"]["shards"] == 3 * 7 * 5
    assert {v[0] for v in layout["condition_arm"].values()} == arms
    full = Q.stage_layout(_pre(selected=dict(_futile_sel(drop=("DC", "SH")), status="SELECTED")), "eval")
    h37 = {k: v for k, v in layout["custom"].items() if k.startswith("s4e_H37_")}
    assert len(h37) == 7 and h37 == {k: v for k, v in full["custom"].items() if k.startswith("s4e_H37_")}
    assert all("mod_loss" not in v["share_options"] and "mod_budget" not in v["share_options"] for v in h37.values())
    lit = {k: v for k, v in layout["custom"].items() if k.startswith(("s4e_MB_", "s4e_MO_"))}
    assert lit == {k: v for k, v in full["custom"].items() if k.startswith(("s4e_MB_", "s4e_MO_"))}
    assert [s["seeds"] for s in layout["shards"]] == [[s] for _ in range(3 * 7) for s in PRE["evaluation"]["seeds"]]
    with pytest.raises(Q.QueueError, match="literature"):
        Q.stage_layout(_pre(selected=dict(_futile_sel(), literature={})), "eval")
    with pytest.raises(Q.QueueError, match="no literature baseline is feasible"):     # 감사 v1.3 NOTE-1
        Q.stage_layout(_pre(selected=_futile_sel(drop=tuple(T.LITERATURE))), "eval")
    one = Q.stage_layout(_pre(selected=_futile_sel(drop=("MO", "DC", "SH"))), "eval")
    assert {s["arm"] for s in one["shards"]} == {"H37", "MB"}
    assert Q.counts(one)["by_priority"]["P1(required)"]["episodes"] == 2 * 2100


# ------------------------------------------------------------------------------------------------ 팔 옵션(3.1절)
def test_module_option_record_rule():
    values = {"loss_phi_hi": 0.15, "budget_beta": 1.15, "loss_unlatch": False}
    s3 = json.loads((ROOT / "docs/research/proposal/20261202_s3_prereg.json").read_text(encoding="utf-8"))
    h10 = s3["phase2_freeze"]["selected"]["H"]["share_options"]
    assert T.arm_condition(PRE, "H37", "loss30", values)["share_options"] == h10
    assert list(PRE["arms"]["factorial"]) == list(T.FACTORIAL) == ["H38", "H37", "H-L", "H-B"]
    for arm, spec in PRE["arms"]["factorial"].items():
        opts = T.arm_condition(PRE, arm, "loss30", values)["share_options"]
        added = set(opts) - set(h10)
        want = set(spec["added_share_options"]) | ({"loss_unlatch"} if spec["mod_loss"] == "on" else set())
        assert added == want, arm
        assert all(spec[m] == "on" for m in ("mod_loss", "mod_budget") if m in opts)
        assert spec["mod_reach"] == "off" and "mod_reach" not in opts and not any(k.startswith("reach_") for k in opts), arm
    keep = T.arm_condition(PRE, "H38", "loss30", dict(values, loss_unlatch=True))["share_options"]
    assert "loss_unlatch" not in keep
    hr = T.arm_condition(PRE, "HR", "loss30")["share_options"]
    assert hr == dict(h10, mode_lock="relay")
    bad = copy.deepcopy(PRE)                                       # G를 켠 팔은 평가 설계 밖이라 옵션을 만들지 않는다
    bad["arms"]["factorial"]["H-L"]["mod_reach"] = "on"
    with pytest.raises(ValueError, match="mod_reach must be off"):
        T.arm_condition(bad, "H-L", "loss30", values)


def test_pilot_replacements_define_the_h38_grid():
    cands = [{"loss_phi_hi": p, "budget_beta": b, "loss_unlatch": False}
             for p in (0.1, 0.2) for b in (1.15, 1.05)]
    pre = _pre(pilot_replacements={"final_H38_candidates": cands, "loss_unlatch": False})
    got, unlatch = T.h38_candidates(pre)
    assert len(got) == 4 and unlatch is False and all(set(c) == {"loss_phi_hi", "budget_beta"} for c in got)
    assert len([s for s in T.tuning_settings(pre) if s["arm"] == "H38"]) == 4
    assert [(c["loss_phi_hi"], c["budget_beta"]) for c in got] == [(0.1, 1.15), (0.1, 1.05), (0.2, 1.15), (0.2, 1.05)]
    with pytest.raises(ValueError):
        T.h38_candidates(_pre(pilot_replacements=None))          # 시운전 전에는 운영 값이 없다(동결 뒤의 사양과 무관하게 비운 사본)
    with pytest.raises(ValueError):
        T.h38_candidates(_pre(pilot_replacements={"final_H38_candidates": cands[::-1], "loss_unlatch": False}))
    with pytest.raises(ValueError):
        T.h38_candidates(_pre(pilot_replacements={"final_H38_candidates": None, "loss_unlatch": True}))
    with pytest.raises(ValueError):                              # beta 순서는 사양의 순서(1.15, 1.05)다
        T.h38_candidates(_pre(pilot_replacements={"final_H38_candidates": [cands[1], cands[0], cands[3], cands[2]],
                                                  "loss_unlatch": False}))


def test_h38_grid_is_four_candidates_of_l_by_b_and_g_has_no_axis():
    """사양 JSON의 격자는 phi {0.15, 0.25} x beta {1.15, 1.05} 네 후보이고, 시운전이 L 축을 한 값으로 줄이면 둘이다. G의
    축(``reach_kappa_min``)이 들어 있거나 후보 수가 둘, 넷이 아니면 거부한다."""
    got, unlatch = T.h38_candidates(PRE, allow_spec=True)
    assert unlatch is True and len(got) == 4
    assert {(c["loss_phi_hi"], c["budget_beta"]) for c in got} == {(p, b) for p in (0.15, 0.25) for b in (1.15, 1.05)}
    assert T.AXES == ("loss_phi_hi", "budget_beta") and set(T.MODULE_PARAM) == {"mod_loss", "mod_budget"}
    two = [{"loss_phi_hi": 0.15, "budget_beta": b, "loss_unlatch": True} for b in (1.15, 1.05)]
    cands, _ = T.h38_candidates(_pre(pilot_replacements={"final_H38_candidates": two, "loss_unlatch": True}))
    assert len(cands) == 2
    for bad in ([dict(c, reach_kappa_min=1.0) for c in two],                      # G 축이 남은 후보
                [dict(two[0], loss_phi_hi=0.15)] * 3,                             # 후보 수 셋
                two[:1]):                                                         # 후보 수 하나
        with pytest.raises(ValueError):
            T.h38_candidates(_pre(pilot_replacements={"final_H38_candidates": bad, "loss_unlatch": True}))
    pre = _pre(pilot_replacements={"final_H38_candidates": two, "loss_unlatch": True})
    assert len([s for s in T.tuning_settings(pre) if s["arm"] == "H38"]) == 2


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
    assert T.FUTILITY_CONDITIONS == ("loss30",)                                       # v1.1: G와 함께 sub-GHz 검사가 빠졌다
    faster = _eps(d95=lambda c, m, s: 90 if c in T.FUTILITY_CONDITIONS else 130)
    got = T.futility(faster, h37, ref)
    assert got["futile"] is False and list(got["conditions"]) == ["loss30"]
    one = _eps(d95=lambda c, m, s: 90 if c == "loss30" else 100)                     # loss30 빠름, 다른 조건은 보지 않음
    got = T.futility(one, h37, ref)
    assert got["futile"] is False and "sub_ghz_lowrate" not in got["conditions"]
    assert got["conditions"]["loss30"]["mean"] == pytest.approx(-0.1) and not got["conditions"]["loss30"]["futile"]
    assert len(got["conditions"]["loss30"]["map_diffs"]) == 6
    flat = _eps(d95=lambda c, m, s: 100 if c == "loss30" else 90)                    # loss30 차 0 -> 무익, 다른 조건이 빨라도 같다
    got = T.futility(flat, h37, ref)
    assert got["futile"] and got["conditions"]["loss30"]["mean"] == 0
    slower = _eps(d95=lambda c, m, s: 110 if c == "loss30" else 90)
    assert T.futility(slower, h37, ref)["futile"] is True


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
    assert Q.counts(Q.stage_layout(_pre(selected=rec), "eval"))["by_priority"]["P1(required)"]["episodes"] == 13 * 2100
    assert set(rec["H38"]["values"]) == {"loss_phi_hi", "budget_beta"} and "reach_kappa_min" not in rec["H38"]["share_options"]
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
    assert Q.HEAVY["limit"] is None                              # 제한은 S4 run이 도는 동안에만 있다


# ------------------------------------------------------------------------------------------------ 도구 감사 MINOR 1, 2, 4
def _prereg_file(tmp_path, phase=1, **p2):
    pre = _pre(pilot_replacements={"final_H38_candidates": PRE["tuning"]["H38"]["candidates"], "loss_unlatch": True},
               **p2)
    pre["phase"] = phase
    path = tmp_path / f"prereg_{phase}_{len(list(tmp_path.glob('prereg_*')))}.json"
    path.write_text(json.dumps(pre, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def test_select_write_records_cur_failure_without_tune_b(tmp_path, monkeypatch):
    path = _prereg_file(tmp_path)
    tune_a = tmp_path / "tune_a"
    monkeypatch.setattr(T, "preselect_from", lambda pre, ta: {
        "status": "FAIL-INFEAS", "reason": "a CUR episode failed twice (prereg 7.1, S3 5.1)",
        "arm_source_sha256": "a" * 64, "errors": [], "methods": {}})
    args = SimpleNamespace(prereg=str(path), tune_a=str(tune_a), tune_b=None, write=True)
    assert T.cmd_select(args) == 0
    sel = json.loads(path.read_text(encoding="utf-8"))["phase2_freeze"]["selected"]
    assert set(sel) == {"status", "reason", "arm_source_sha256", "loss_unlatch", "report_sha256"}
    assert sel["status"] == "FAIL-INFEAS" and sel["loss_unlatch"] is True and "CUR" in sel["reason"]
    assert (tune_a / "analysis" / "s4_selected.json").is_file()
    assert Q.Q3.s3tune().null_paths(sel) == []
    assert T.cmd_select(args) == 3                                   # 기록된 selected는 덮어쓰지 않는다
    g4 = _load("t_s4_g4", "scripts/gen3/analysis/g4_decide.py")
    res = g4.judge(tmp_path / "s4_eval_none", path)                 # 평가 대기열 없이 사전등록 9.3절 첫 줄
    assert res["gates"]["G4"]["codes"] == ["FAIL-INFEAS"]


def test_select_needs_tune_b_and_refuses_writes_after_phase_2(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "preselect_from", lambda pre, ta: {
        "status": "SELECTED", "arm_source_sha256": "a" * 64, "errors": [], "methods": {}})
    one = SimpleNamespace(prereg=str(_prereg_file(tmp_path)), tune_a=str(tmp_path / "a"), tune_b=None, write=False)
    assert T.cmd_select(one) == 3
    monkeypatch.setattr(T, "preselect_from", lambda *a: pytest.fail("tune_a was read"))
    two = SimpleNamespace(prereg=str(_prereg_file(tmp_path, phase=2)), tune_a="x", tune_b="y", write=True)
    assert T.cmd_select(two) == 3


def test_eval_freeze_write_guard(tmp_path):
    for phase, p2 in ((2, {}), (1, {"plans": {"tune": {"shards": []}, "eval": {"shards": []}}})):
        args = SimpleNamespace(prereg=str(_prereg_file(tmp_path, phase=phase, **p2)), stage="eval", write=True,
                               out=None, seed_root=None)
        with pytest.raises(Q.QueueError, match="evaluation freeze"):
            Q.cmd_freeze_values(args)


def test_tune_b_computes_and_records_the_futility_check(tmp_path, monkeypatch):
    pre = _pre(arm_source_sha256="a" * 64)
    tm = Q.tune()
    early = {"status": "SELECTED", "chosen": "H38_00", "futility": {}}
    monkeypatch.setattr(tm, "preselect_from", lambda p, ta: {
        "status": "SELECTED", "methods": {a: {"transport": "T1"} for a in T.LITERATURE}, "tune_a": str(ta)})
    monkeypatch.setattr(tm, "read_rows", lambda p, ta, stage, transports=None: ([], set(), []))
    monkeypatch.setattr(tm, "early_futility", lambda p, rows, src, failed=frozenset(): dict(early))
    out = tmp_path / "tune_b"
    assert Q.transports_of(pre, out, str(tmp_path / "tune_a")) == T1      # plan: 계산해 기록
    rec = json.loads((out / "analysis" / "s4_futility.json").read_text(encoding="utf-8"))
    assert (rec["status"], rec["chosen"]) == ("SELECTED", "H38_00")
    assert Q.transports_of(pre, out) == T1                                 # run: 기록과 같으면 통과
    early.update(status="FAIL-FUTILE")
    with pytest.raises(Q.QueueError, match="futility check"):
        Q.transports_of(pre, out)                                          # 기록과 다르면 거부
    assert Q.transports_of(pre, tmp_path / "tune_b2", str(tmp_path / "tune_a")) == T1   # FAIL-FUTILE은 보고만
    early.clear()
    early.update(status="INVALID", errors=["H37 failed"])
    with pytest.raises(Q.QueueError, match="cannot be computed"):
        Q.transports_of(pre, tmp_path / "tune_b3", str(tmp_path / "tune_a"))
    monkeypatch.setattr(tm, "preselect_from", lambda p, ta: {      # 기록된 전송과 다시 계산한 전송이 다르면 거부
        "status": "SELECTED", "methods": dict({a: {"transport": "T1"} for a in T.LITERATURE}, MB={"transport": "TCP08"}),
        "tune_a": str(ta)})
    with pytest.raises(Q.QueueError, match="recorded preselection"):
        Q.transports_of(pre, out)


def test_read_rows_refuses_foreign_or_stopped_queues(tmp_path, monkeypatch):
    pre = _pre(plans={"tune": {"shards": []}}, expect={"tune": {"a": 1}})
    monkeypatch.setattr(T.s3(), "read_stage_rows", lambda out, view, kind: ([], set(), []))
    out = tmp_path / "ta"
    out.mkdir()

    def problems(state):
        (out / "queue_state.json").write_text(json.dumps(state), encoding="utf-8")
        return T.read_rows(pre, out, "tune_a")[2]
    assert problems({"stage": "tune_a", "ended": True}) == []
    assert any("not a tune_a" in p for p in problems({"stage": "tune_b", "ended": True}))
    assert any("stopped or skipped" in p for p in problems({"stage": "tune_a", "stopped": True}))
    assert any("stopped or skipped" in p for p in problems({"stage": "tune_a", "skipped": ["x"]}))
    assert T.read_rows(_pre(plans=None, expect=None), out, "tune_a")[2] == [
        "phase2_freeze.plans.tune or expect.tune is not frozen"]


def test_read_rows_refuses_a_queue_that_has_not_ended(tmp_path, monkeypatch):
    """조정 행은 대기열이 끝나기 전에 읽지 않는다(S3 ``read_stage_rows``의 종료 기록 검사를 S4 ``read_rows``가 그대로 쓴다)."""
    pre = _pre(plans={"tune": {"shards": []}}, expect={"tune": {"a": 1}})
    out = tmp_path / "ta"
    out.mkdir()

    def problems(state=None):
        if state is not None:
            (out / "queue_state.json").write_text(json.dumps(state), encoding="utf-8")
        return T.read_rows(pre, out, "tune_a")[2]
    assert any("has not ended" in p for p in problems())                               # 기록 파일 없음
    assert any("has not ended" in p for p in problems({"stage": "tune_a", "ended": False}))
    assert not any("has not ended" in p for p in problems({"stage": "tune_a", "ended": True}))
    # 사전 선택과 선택 도구는 문제가 하나라도 있으면 지표를 계산하기 전에 거부한다
    monkeypatch.setattr(T.queue_mod(), "source_problems", lambda p: [])
    (out / "queue_state.json").write_text(json.dumps({"stage": "tune_a", "ended": False}), encoding="utf-8")
    with pytest.raises(ValueError, match="has not ended"):
        T.preselect_from(pre, out)
    monkeypatch.setattr(T, "collect", lambda *a: pytest.fail("rows were read before the queue ended"))
    args = SimpleNamespace(prereg=str(_prereg_file(tmp_path, plans={"tune": {"shards": []}}, expect={"tune": {"a": 1}})),
                           tune_a=str(out), tune_b=None, write=False)
    with pytest.raises(ValueError, match="has not ended"):
        T.cmd_select(args)


# ------------------------------------------------------------------------------------------------ 도구 감사 MINOR 5(남은 시험)
def _select_and_write(tmp_path, monkeypatch, table):
    """사전 선택은 SELECTED이고 조정 행은 합성 에피소드인 ``select --write``(H38 선택, 무익 검사, 기록 규칙을 실제로 돈다)."""
    path = _prereg_file(tmp_path, arm_source_sha256="a" * 64)
    monkeypatch.setattr(T, "preselect_from", lambda pre, ta: {
        "status": "SELECTED", "arm_source_sha256": "a" * 64, "errors": [],
        "methods": {a: {"transport": "T1", "table": {}} for a in T.LITERATURE}})
    monkeypatch.setattr(T, "read_rows", lambda p, out, stage, transports=None: ([], set(), []))
    _fake_collect(monkeypatch, table)
    args = SimpleNamespace(prereg=str(path), tune_a=str(tmp_path / "ta"), tune_b=str(tmp_path / "tb"), write=True)
    return path, args


def test_select_write_records_h38_all_infeasible_as_fail_infeas(tmp_path, monkeypatch):
    path, args = _select_and_write(tmp_path, monkeypatch,
                                   lambda s: _eps(80, bapp=2000) if s["arm"] == "H38" else _eps(100))   # F-C 2.0 > 1.15
    assert T.cmd_select(args) == 0
    sel = json.loads(path.read_text(encoding="utf-8"))["phase2_freeze"]["selected"]
    assert sel["status"] == "FAIL-INFEAS" and "H38" in sel["reason"] and sel["loss_unlatch"] is True
    assert "H38" not in sel and "futility" not in sel                  # 실행 가능한 후보가 없으니 선택값과 무익 검사 기록이 없다
    assert set(sel["literature"]) == set(T.LITERATURE) and Q.Q3.s3tune().null_paths(sel) == []
    assert (tmp_path / "tb" / "analysis" / "s4_selected.json").is_file()
    assert T.cmd_select(args) == 3                                       # 기록된 selected는 덮어쓰지 않는다
    g4 = _load("t_s4_g4_infeas", "scripts/gen3/analysis/g4_decide.py")
    assert g4.judge(tmp_path / "s4_eval_none", path)["gates"]["G4"]["codes"] == ["FAIL-INFEAS"]


def test_select_write_records_futility_as_fail_futile(tmp_path, monkeypatch):
    path, args = _select_and_write(tmp_path, monkeypatch, lambda s: _eps(100))      # H38이 H37보다 빠르지 않다
    assert T.cmd_select(args) == 0
    sel = json.loads(path.read_text(encoding="utf-8"))["phase2_freeze"]["selected"]
    assert sel["status"] == "FAIL-FUTILE" and "H37" in sel["reason"]
    assert sel["H38"]["candidate"] == "H38_00" and set(sel["H38"]["values"]) == {"loss_phi_hi", "budget_beta"}
    assert set(sel["futility"]) == {"loss30"} and sel["futility"]["loss30"]["futile"] is True    # v1.1은 30% 손실 한 조건
    assert Q.Q3.s3tune().null_paths(sel) == []
    g4 = _load("t_s4_g4_futile", "scripts/gen3/analysis/g4_decide.py")
    written = json.loads(path.read_text(encoding="utf-8"))
    # v1.3(9.7절 경로가 켜진 사양): 평가 계획은 H37과 실행 가능한 기존 방법이고, 판정기는 대기열 종료 전에 행을 읽지 않는다
    assert {s["arm"] for s in Q.stage_layout(written, "eval")["shards"]} == {"H37"} | set(sel["literature"]) - {
        a for a, e in sel["literature"].items() if e["status"] != "SELECTED"}
    with pytest.raises(RuntimeError, match="has not ended"):
        g4.judge(tmp_path / "s4_eval_none", path)
    written["g2r"]["futile_route"]["enabled"] = False                    # 경로를 끄면 v1.2까지의 중단 그대로
    path.write_text(json.dumps(written, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    assert g4.judge(tmp_path / "s4_eval_none", path)["gates"]["G4"]["codes"] == ["FAIL-FUTILE"]
    with pytest.raises(Q.QueueError):                                    # 평가 계획은 만들지 않는다
        Q.stage_layout(written, "eval")


def _synthetic_freeze(tmp_path, monkeypatch):
    """동결 조정 계획 둘(무거운 DC와 CUR)과 그 계획 내용. 출력 폴더(``MA_SLAM_GEN3_OUT``)는 임시 폴더다."""
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out))
    digest = Q.Q3._s1("plan_digest")
    spec = [("s4t_DC00_T1", "DC", [("s4t_DC00_T1_r4", "rate1e4"), ("s4t_DC00_T1_r5", "rate1e5")], 1.0),
            ("s4t_CUR", "CUR", [("s4t_CUR_r4", "rate1e4")], 0.5)]
    shards, plans, cond_arm = [], [], {}
    for name, arm, conds, est in spec:
        plan = {"plan_id": f"pid_{name}", "split": "train_v2", "horizon": 100, "created_at": "t0",
                "units": [{"unit_id": f"R1__{c}__s0", "condition": c, "model": "R1", "seed": 0} for c, _k in conds]}
        q = {"shard": name, "candidate": name[4:], "arm": arm, "stage": "tune_a", "transport": "-",
             "conditions": [c for c, _k in conds], "seeds": [0], "baselines": ["R1"], "priority": 1, "required": True,
             "est_hours": est, "plan_id": plan["plan_id"], "plan_sha256": digest(plan),
             "units": {u["unit_id"]: {"condition": u["condition"], "model": u["model"], "seed": u["seed"]}
                       for u in plan["units"]}}
        cond_arm.update({c: [arm, k] for c, k in conds})
        shards.append(q)
        plans.append(({"shard": name}, plan))
    pre = _pre(plans={"tune": {"shards": shards, "condition_arm": cond_arm}})
    monkeypatch.setattr(Q, "check_stage", lambda prereg, stage: None)
    monkeypatch.setattr(Q, "stage_layout", lambda prereg, stage, transports=None, allow_spec=False:
                        {"shards": [dict(sh) for sh, _p in plans]})
    monkeypatch.setattr(Q, "plans_for", lambda prereg, layout: [(sh, p) for sh, p in plans])
    return SimpleNamespace(pre=pre, out=out, plans=plans, digest=digest, shards=shards)


def test_plan_shards_refuses_a_plan_that_differs_from_the_freeze(tmp_path, monkeypatch):
    """계획 ID가 같아도 내용 해시나 단위가 동결과 다르면 거부하고, 대기열 파일을 쓰지 않는다. 제한은 쓰기 전에 검사한다."""
    s = _synthetic_freeze(tmp_path, monkeypatch)

    def refused(pre, plans, match, name):
        monkeypatch.setattr(Q, "plans_for", lambda prereg, layout: plans)
        out = tmp_path / name
        with pytest.raises(Q.QueueError, match=match):
            Q.plan_shards(pre, "tune_a", out)
        assert not (out / "queue_tune_a.json").exists() and not Q.limits_path(out, "tune_a").exists()
    (dc, p_dc), (cur, p_cur) = s.plans
    refused(s.pre, [(dc, dict(p_dc, horizon=999)), (cur, p_cur)], "differs from the frozen plan", "o1")   # 같은 ID, 다른 내용
    refused(s.pre, [(dc, dict(p_dc, plan_id="other")), (cur, p_cur)], "differs from the frozen plan", "o2")
    units = copy.deepcopy(s.pre)                                       # 같은 ID, 같은 내용 해시, 동결 단위만 다르다
    units["phase2_freeze"]["plans"]["tune"]["shards"][0]["units"]["R1__extra__s0"] = {
        "condition": "x", "model": "R1", "seed": 0}
    refused(units, s.plans, "differs from the frozen plan", "o3")
    monkeypatch.setattr(Q, "stage_layout", lambda prereg, stage, transports=None, allow_spec=False:
                        {"shards": [{"shard": "s4t_DC00_T1"}, {"shard": "s4t_CUR"}, {"shard": "s4t_EXTRA"}]})
    refused(s.pre, s.plans, "the shard set differs from the freeze", "o4")
    monkeypatch.setattr(Q, "stage_layout", lambda prereg, stage, transports=None, allow_spec=False:
                        {"shards": [dict(sh) for sh, _p in s.plans]})
    for bad in (0, -1, True, 1.5):                                       # 잘못된 --max-heavy는 계획 파일을 쓰기 전에 거부한다
        with pytest.raises(Q.QueueError, match="--max-heavy"):
            Q.plan_shards(s.pre, "tune_a", tmp_path / "o5", max_heavy=bad)
    assert not (tmp_path / "out" / "s4t_DC00_T1").exists()


def test_plan_shards_writes_heavy_flags_and_the_limit_into_the_plan_files(tmp_path, monkeypatch):
    s = _synthetic_freeze(tmp_path, monkeypatch)
    queue = Q.plan_shards(s.pre, "tune_a", s.out, max_heavy=2)
    assert [(q["shard"], q["heavy"]) for q in queue] == [("s4t_DC00_T1", True), ("s4t_CUR", False)]
    assert json.loads((s.out / "queue_tune_a.json").read_text(encoding="utf-8")) == queue
    lim = json.loads(Q.limits_path(s.out, "tune_a").read_text(encoding="utf-8"))
    assert lim["stage"] == "tune_a" and lim["max_heavy"] == 2 and "run_max_heavy" not in lim
    assert lim["heavy_shards"] == ["s4t_DC00_T1"] and lim["total_shards"] == 2
    assert [(u["arm"], u["condition"]) for u in lim["heavy_units"]] == [("DC", "rate1e4")]
    assert "not affected" in lim["rule"]
    Q.plan_shards(s.pre, "tune_a", s.out)                                # 값이 없으면 사양 JSON의 기본값
    assert json.loads(Q.limits_path(s.out, "tune_a").read_text(encoding="utf-8"))["max_heavy"] == PRE["execution"]["max_heavy_default"] == 4
    # 같은 동결에서 한도 값만 다르면 결과 계획 파일은 같다(실행 순서와 동시성만 바뀐다)
    assert Q.plan_shards(s.pre, "tune_a", s.out, max_heavy=3) == queue
    rec = Q.write_limits(s.pre, "tune_a", s.out, queue, 4, run=True)     # run은 실제 쓴 값을 따로 남긴다
    assert rec["max_heavy"] == 3 and rec["run_max_heavy"] == 4
    assert [q["plan_sha256"] for q in queue] == [s.digest(p) for _sh, p in s.plans]


def test_verify_queue_refuses_a_queue_or_plan_file_that_differs_from_the_freeze(tmp_path, monkeypatch):
    s = _synthetic_freeze(tmp_path, monkeypatch)
    queue = Q.plan_shards(s.pre, "tune_a", s.out)
    assert Q.verify_queue(s.pre, "tune_a", s.out) == queue
    qpath = s.out / "queue_tune_a.json"

    def broken(mutate):
        data = json.loads(json.dumps(queue))
        mutate(data)
        qpath.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(Q.QueueError, match="differs from the frozen queue"):
            Q.verify_queue(s.pre, "tune_a", s.out)
    broken(lambda d: d.pop())                                            # 조각이 빠졌다
    broken(lambda d: d[0].__setitem__("heavy", False))                   # 무거운 표시를 뺐다
    broken(lambda d: d[1].__setitem__("heavy", True))                    # 무거운 표시를 더했다
    broken(lambda d: d[0].__setitem__("plan_sha256", "0" * 64))
    broken(lambda d: d[0].__setitem__("units", d[0]["units"][:-1]))
    qpath.write_text(json.dumps(queue), encoding="utf-8")
    changed = copy.deepcopy(s.pre)                                       # 사양의 무거운 단위 목록이 바뀌면 표시가 달라진다
    changed["execution"]["heavy_units"] = []
    with pytest.raises(Q.QueueError, match="differs from the frozen queue"):
        Q.verify_queue(changed, "tune_a", s.out)
    path = Path(queue[0]["plan"])                                        # 디스크의 계획 파일이 같은 ID인데 내용이 다르다
    good = path.read_text(encoding="utf-8")
    for edit in (lambda p: p.__setitem__("horizon", 7), lambda p: p.__setitem__("suite_dir", "/other"),
                 lambda p: p.__setitem__("plan_id", "pid_other")):
        plan = json.loads(good)
        edit(plan)
        path.write_text(json.dumps(plan), encoding="utf-8")
        with pytest.raises(Q.QueueError, match="FAIL-FREEZE"):
            Q.verify_queue(s.pre, "tune_a", s.out)
    path.write_text(good, encoding="utf-8")
    assert Q.verify_queue(s.pre, "tune_a", s.out) == queue
    qpath.unlink()
    with pytest.raises(Q.QueueError, match="unreadable"):
        Q.verify_queue(s.pre, "tune_a", s.out)


def test_freeze_values_refuses_nulls_and_an_eval_freeze_on_changed_code(monkeypatch):
    now = Q.code_hashes()
    pilot = {"final_H38_candidates": PRE["tuning"]["H38"]["candidates"], "loss_unlatch": True}
    expect = {"by_condition": {}}
    monkeypatch.setattr(Q, "plans_for", lambda prereg, layout: [])
    monkeypatch.setattr(Q.Q3, "frozen_stage", lambda layout, plans: {"shards": []})
    monkeypatch.setattr(Q.Q3, "expectations", lambda prereg, layout, plans, sha: dict(expect))
    fields = Q.freeze_values(_pre(pilot_replacements=pilot), "tune")
    assert set(fields) == {"harness_sha256", "source_sha256", "arm_source_sha256", "plans", "expect"}
    assert fields["plans"] == {"tune": {"shards": []}} and fields["expect"]["tune"]["harness_sha256"] == now["harness_sha256"]
    with pytest.raises(Q.QueueError, match="null"):                      # 시운전 교체 내역에 null이 있다
        Q.freeze_values(_pre(pilot_replacements=dict(pilot, unknown=None)), "tune")
    expect["bad"] = None                                                 # 기대값에 null이 있다
    with pytest.raises(Q.QueueError, match="null"):
        Q.freeze_values(_pre(pilot_replacements=pilot), "tune")
    del expect["bad"]
    sel = {"status": "SELECTED", "loss_unlatch": True,
           "H38": {"values": {"loss_phi_hi": 0.25, "budget_beta": 1.05}},
           "literature": {a: {"status": "SELECTED", "transport": "T1", "share_options": T.literature_grid(PRE, a)[0]}
                          for a in T.LITERATURE}}
    tuned = dict(now, pilot_replacements=pilot, selected=sel, plans={"tune": {"shards": []}}, expect={"tune": {"a": 1}})
    got = Q.freeze_values(_pre(**tuned), "eval")
    assert set(got) == {"plans", "expect"} and set(got["plans"]) == {"tune", "eval"} and set(got["expect"]) == {"tune", "eval"}
    for key in now:                                                      # 동결 뒤에 코드가 바뀌었다(해시 불일치)
        with pytest.raises(Q.QueueError, match="FAIL-FREEZE.*code changed"):
            Q.freeze_values(_pre(**dict(tuned, **{key: "0" * 64})), "eval")
    expect["bad"] = None
    with pytest.raises(Q.QueueError, match="null"):
        Q.freeze_values(_pre(**tuned), "eval")


# ------------------------------------------------------------------------------------------------ 무거운 조각 동시 실행 제한(사전등록 12절 9)
def _hits(layout):
    units = Q.heavy_units(PRE)
    return [s for s in layout["shards"] if Q.is_heavy(s, layout["condition_arm"], units)]


def test_heavy_units_come_from_the_spec_and_flag_exactly_the_dc_rate1e4_shards():
    units = Q.heavy_units(PRE)
    assert [(u["arm"], u["condition"]) for u in units] == [("DC", "rate1e4")]
    assert Q.default_max_heavy(PRE) == PRE["execution"]["max_heavy_default"] == 4
    assert sorted(s["shard"] for s in _hits(Q.stage_layout(PRE, "tune_a", allow_spec=True))) == [
        "s4t_DC00_T1", "s4t_DC00_TCP08"]
    hit_b = _hits(Q.stage_layout(PRE, "tune_b", T1, allow_spec=True))     # 조정 조각은 7조건 전체가 한 프로세스다
    assert len(hit_b) == int(PRE["arms"]["literature_baselines"]["DC"]["grid_count"]) - 1
    assert {s["arm"] for s in hit_b} == {"DC"}
    assert len(_hits(Q.stage_layout(PRE, "tune", allow_spec=True))) == 2 + 2 * len(hit_b)
    ev = _hits(Q.stage_layout(PRE, "eval", allow_spec=True))              # 평가 조각은 (팔, 조건, 시드) 하나다
    assert sorted(s["shard"] for s in ev) == [f"s4e_DC_r4_s{s}" for s in PRE["evaluation"]["seeds"]]
    assert not _hits({"shards": [], "condition_arm": {}})
    bad = copy.deepcopy(PRE)
    bad["execution"]["heavy_units"] = [{"arm": "DC", "condition": "no_such_condition"}]
    with pytest.raises(Q.QueueError, match="heavy_units"):
        Q.heavy_units(bad)
    bad["execution"]["heavy_units"] = [{"condition": "rate1e4"}]
    with pytest.raises(Q.QueueError, match="heavy_units"):
        Q.heavy_units(bad)
    assert Q.heavy_units(dict(PRE, execution={})) == [] and Q.default_max_heavy(dict(PRE, execution={})) == 1
    for value in (0, -1, True, 1.5, "1", None):
        with pytest.raises(Q.QueueError, match="--max-heavy"):
            Q.check_max_heavy(value)
    assert Q.check_max_heavy(3) == 3


def test_launchable_counts_only_running_heavy_shards(monkeypatch):
    heavy = {"priority": 1, "required": True, "heavy": True}
    light = {"priority": 1, "required": True, "heavy": False}
    running = {"a": (None, heavy, 0.0, None), "b": (None, light, 0.0, None)}
    monkeypatch.setitem(Q.HEAVY, "limit", 1)
    assert Q.launchable(heavy, [], running, 0.0, 18.0) == (False, None)    # 한도에 찼으면 무거운 조각만 기다린다
    assert Q.launchable(light, [heavy], running, 0.0, 18.0) == (True, None)
    assert Q.launchable(heavy, [], {"b": running["b"]}, 0.0, 18.0) == (True, None)
    monkeypatch.setitem(Q.HEAVY, "limit", 2)
    assert Q.launchable(heavy, [], running, 0.0, 18.0) == (True, None)
    monkeypatch.setitem(Q.HEAVY, "limit", None)                           # S3 실행기를 따로 부르면 제한이 없다
    assert Q.launchable(heavy, [], {"a": running["a"], "c": running["a"]}, 0.0, 18.0) == (True, None)
    monkeypatch.setitem(Q.HEAVY, "limit", 1)
    optional = {"priority": 2, "required": False, "heavy": False}         # 우선순위 규칙은 그대로다
    assert Q.launchable(optional, [light], {}, 0.0, 18.0) == (False, None)
    assert Q.launchable(optional, [], {}, 0.0, 18.0) == (True, None)


def _fake_queue(tmp_path, spec):
    return [{"shard": name, "priority": 1, "required": True, "est_hours": est, "plan": f"plan::{name}",
             "out_dir": str(tmp_path / "shards" / name), "plan_id": f"pid{k}", "plan_sha256": "0" * 64,
             "units": [f"u_{name}"], "heavy": heavy} for k, (name, heavy, est) in enumerate(spec)]


def _run_fake(tmp_path, monkeypatch, queue, max_procs, max_heavy):
    """S4 ``cmd_run``을 가짜 프로세스로 돌린다(시뮬레이터를 부르지 않는다). 조각 이름의 시작 순서, 동시 실행 최대 수를 돌려준다."""
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setenv("MA_SLAM_GEN3_OUT", str(out))
    by_plan = {q["plan"]: q for q in queue}
    live, launched, calls = [], [], []
    peak = {"all": 0, "heavy": 0}

    class Proc:
        def __init__(self, args, **kw):
            self.q = by_plan[args[-1]]
            self.life, self.polls, self.pid = (6 if self.q["heavy"] else 2), 0, 1000 + len(launched)
            launched.append(self.q["shard"])
            calls.append(list(args))
            live.append(self.q)
            peak["all"] = max(peak["all"], len(live))
            peak["heavy"] = max(peak["heavy"], sum(1 for x in live if x["heavy"]))

        def poll(self):
            self.polls += 1
            if self.polls <= self.life:
                return None
            units = Path(self.q["out_dir"]) / "results" / "units"
            units.mkdir(parents=True, exist_ok=True)
            for u in self.q["units"]:
                (units / f"{u}.jsonl").write_text("{}\n", encoding="utf-8")
            live.remove(self.q)
            return 0
    monkeypatch.setattr(Q.Q3.subprocess, "Popen", Proc)
    monkeypatch.setattr(Q.Q3.time, "sleep", lambda s: None)
    monkeypatch.setattr(Q.Q3.s1q(), "mem_available_gb", lambda: 100.0)
    monkeypatch.setattr(Q, "verify_queue", lambda prereg, stage, o: queue)
    monkeypatch.setattr(Q.Q3, "verify_queue", lambda prereg, stage, o: queue)
    monkeypatch.setattr(Q.Q3, "plan_file_problems", lambda q, p: [])
    args = SimpleNamespace(stage="tune_a", prereg=None, max_procs=max_procs, min_avail_gb=2.5, max_heavy=max_heavy)
    rc = Q.cmd_run(args)
    events = [json.loads(ln) for ln in (out / "queue_events.jsonl").read_text(encoding="utf-8").splitlines()]
    return SimpleNamespace(out=out, rc=rc, launched=launched, peak=peak, calls=calls, events=events,
                           state=json.loads((out / "queue_state.json").read_text(encoding="utf-8")))


_HEAVY_FIRST = [("H1", True, 3.0), ("H2", True, 2.9), ("H3", True, 2.8), ("N1", False, 0.5), ("N2", False, 0.4),
                ("N3", False, 0.3), ("N4", False, 0.2)]


def test_run_never_exceeds_max_heavy_and_does_not_block_other_shards(tmp_path, monkeypatch):
    queue = _fake_queue(tmp_path, _HEAVY_FIRST)
    r = _run_fake(tmp_path, monkeypatch, queue, max_procs=4, max_heavy=1)
    assert r.rc == 0 and r.state["ended"] is True and r.state["required_complete"] is True
    assert sorted(r.launched) == sorted(q["shard"] for q in queue)      # 모든 조각이 한 번씩 돈다(실패 재시도 없음)
    assert r.launched[:4] == ["H1", "N1", "N2", "N3"]                     # 무거운 H2, H3는 기다리고 가벼운 조각은 막히지 않는다
    assert r.peak["heavy"] == 1 and r.peak["all"] == 4                    # 한도는 지키고 전체 동시 수(max-procs)는 그대로 찬다
    assert r.launched.index("H2") > 0 and r.launched.index("H3") > r.launched.index("H2")
    assert Q.HEAVY["limit"] is None                                       # 끝나면 제한을 푼다
    assert all("--max-heavy" not in " ".join(c) for c in r.calls)         # 한도는 하네스 명령(결과 행과 시드)에 들어가지 않는다
    lim = json.loads(Q.limits_path(r.out, "tune_a").read_text(encoding="utf-8"))
    assert lim["run_max_heavy"] == 1 and lim["heavy_shards"] == ["H1", "H2", "H3"] and lim["total_shards"] == 7
    ev = [e for e in r.events if e["event"] == "heavy_limit"]
    assert len(ev) == 1 and ev[0]["max_heavy"] == 1 and ev[0]["heavy_shards"] == 3


def test_run_with_a_larger_cap_starts_that_many_heavy_shards(tmp_path, monkeypatch):
    queue = _fake_queue(tmp_path, _HEAVY_FIRST)
    r = _run_fake(tmp_path, monkeypatch, queue, max_procs=4, max_heavy=2)
    assert r.launched[:4] == ["H1", "H2", "N1", "N2"] and r.peak["heavy"] == 2 and r.peak["all"] == 4
    assert r.rc == 0 and sorted(r.launched) == sorted(q["shard"] for q in queue)
    assert json.loads(Q.limits_path(r.out, "tune_a").read_text(encoding="utf-8"))["run_max_heavy"] == 2


def test_run_uses_the_spec_default_cap_and_refuses_a_bad_one(tmp_path, monkeypatch):
    cap = PRE["execution"]["max_heavy_default"]
    # 무거운 조각을 기본 한도보다 하나 많이 두어 기본 한도가 실제로 걸리는지 본다.
    spec = [(f"H{k}", True, 3.0 - k / 10) for k in range(1, cap + 2)] + [(f"N{k}", False, 0.5 - k / 10) for k in range(1, 4)]
    queue = _fake_queue(tmp_path, spec)
    r = _run_fake(tmp_path, monkeypatch, queue, max_procs=cap + 2, max_heavy=None)
    assert r.peak["heavy"] == cap and r.launched[:cap + 2] == [f"H{k}" for k in range(1, cap + 1)] + ["N1", "N2"]
    assert r.launched.index(f"H{cap + 1}") > r.launched.index("N2")
    assert [e["max_heavy"] for e in r.events if e["event"] == "heavy_limit"] == [cap]
    for bad in (0, -2):
        with pytest.raises(Q.QueueError, match="--max-heavy"):
            Q.cmd_run(SimpleNamespace(stage="tune_a", prereg=None, max_procs=4, min_avail_gb=2.5, max_heavy=bad))
    assert Q.HEAVY["limit"] is None


def test_run_cap_applies_only_to_heavy_shards_when_there_are_none(tmp_path, monkeypatch):
    spec = [(f"N{k}", False, 1.0 - k / 10) for k in range(6)]
    r = _run_fake(tmp_path, monkeypatch, _fake_queue(tmp_path, spec), max_procs=3, max_heavy=1)
    assert r.peak["heavy"] == 0 and r.peak["all"] == 3 and r.launched[:3] == ["N0", "N1", "N2"]
    assert json.loads(Q.limits_path(r.out, "tune_a").read_text(encoding="utf-8"))["heavy_shards"] == []
