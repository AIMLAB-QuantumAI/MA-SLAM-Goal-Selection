"""[Gen.3.8] 목업 생성기(`scripts/gen3/simulate_gen38.py`)의 합성 시험. 시뮬레이션은 돌리지 않는다."""
import copy
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("t_simulate_gen38", ROOT / "scripts/gen3/simulate_gen38.py")
S = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = S
_spec.loader.exec_module(S)
SPEC = S.load_spec()
H10 = {"stall_floor_s": 10.0, "stall_kappa": 2.0, "window": 3}
L = {"mod_loss": "on", "loss_phi_hi": 0.15}
G = {"mod_reach": "on", "reach_kappa_min": 1.0}
B = {"mod_budget": "on", "budget_beta": 1.15}


def _v10_eight_arm_spec():
    """v1.1 사양 JSON에는 G가 든 네 팔(H-G, H-GB, H-LB, H-LG)과 첫 설정의 ``reach_kappa_min``이 없다. 목업 생성기
    (``simulate_gen38.py``, 05 노트북 목업이 v1.0 팔 여덟 개로 돌았으므로 v1.1에서 바꾸지 않는다)는 여덟 팔을 전제하므로, 이 시험은
    v1.0의 여덟 팔 사양을 현행 JSON에서 만들어 쓴다."""
    spec = copy.deepcopy(SPEC)
    spec["tuning"]["H38"]["first"]["reach_kappa_min"] = 1.0
    fac = spec["arms"]["factorial"]
    for name, mods in (("H38", "LGB"), ("H-L", "L"), ("H-G", "G"), ("H-B", "B"), ("H-GB", "GB"), ("H-LB", "LB"),
                       ("H-LG", "LG")):
        added = {}
        if "L" in mods:
            added.update(mod_loss="on", loss_phi_hi="<H38 selected>")
        if "G" in mods:
            added.update(mod_reach="on", reach_kappa_min="<H38 selected>")
        if "B" in mods:
            added.update(mod_budget="on", budget_beta="<H38 selected>")
        fac[name] = {"added_share_options": added}
    return spec


def test_arm_options_of_the_four_v11_arms_from_the_current_spec():
    """v1.1 사양 JSON의 네 팔. G는 어느 팔에도 켜지지 않고 ``mod_reach``와 ``reach_kappa_min`` 키는 넘기지 않는다."""
    assert set(SPEC["arms"]["factorial"]) == {"H38", "H37", "H-L", "H-B"}
    want = {"H38": {**H10, **L, **B}, "H37": H10, "H-L": {**H10, **L}, "H-B": {**H10, **B}}
    got = {a: S.arm_options(SPEC, a) for a in want}
    assert got == want
    assert all("mod_reach" not in o and "reach_kappa_min" not in o for o in got.values())


def test_arm_options_of_all_eight_arms():
    spec = _v10_eight_arm_spec()
    want = {"H38": {**H10, **L, **G, **B}, "H37": H10, "H-L": {**H10, **L}, "H-G": {**H10, **G},
            "H-B": {**H10, **B}, "H-GB": {**H10, **G, **B}, "H-LB": {**H10, **L, **B}, "H-LG": {**H10, **L, **G}}
    assert {a: S.arm_options(spec, a) for a in S.ARMS} == want
    assert len(S.cases()) == 32
    got = sorted(k for i in range(10) for k in S.parse_shard(f"{i}/10", 32))
    assert got == list(range(32))


def test_factor_ratios_arithmetic():
    base = {"H38": 60, "H37": 100, "H-L": 80, "H-G": 90, "H-B": 100, "H-GB": 75, "H-LB": 66, "H-LG": 50}
    values = {"x": base, "y": {a: 3 * v if a == "H-L" else v for a, v in base.items()}}
    out = S.factor_ratios(values)
    assert out["add_one"]["L"]["x"] == 0.8 and out["add_one"]["L"]["y"] == 2.4
    assert out["add_one"]["L"]["pooled"] == (80 + 240) / 200             # 합의 비
    assert out["add_one"]["L"]["arms"] == "H-L : H37"
    assert out["leave_one_out"]["L"]["x"] == 60 / 75
    assert out["leave_one_out"]["G"]["x"] == 60 / 66
    assert out["leave_one_out"]["B"]["x"] == 60 / 50
    zero = S.factor_ratios({"x": dict(base, H37=0)})
    assert zero["add_one"]["G"]["x"] is None and zero["add_one"]["G"]["pooled"] is None


def test_mock_loss_latch_and_unlatch_times():
    """창 5, m 3, φ 0.5. t=0의 결과(2/3 실패)는 t=1에서 걸쇠를 건다. t=3의 1홉 손실률 0이 해제한다. 해제 뒤 창은 비어
    새 결과 3개(t=4, 5, 6)가 쌓인 t=7에서야 다시 건다."""
    def step(t, failed, samples):
        return {"t": float(t), "failed": failed, "timeouts": 0, "samples": samples}

    steps = [step(0, [True, True, False], 0), step(1, [], 0), step(2, [], 0), step(3, [], 10),
             step(4, [True], 20), step(5, [True], 20), step(6, [True], 20), step(7, [], 20)]
    out = S.mock_loss(steps, phi_hi=0.5, window=5, min_n=3, q_window_s=2.0, q_min_n=4)
    # q_1: t=3은 사본(t=1) 대비 10회 성공이라 0, t=7은 변화가 없어 미정의
    events = {r["t"]: r["event"] for r in out["rows"] if r["event"]}
    assert events == {1.0: "latch", 3.0: "unlatch", 7.0: "latch"}
    assert out["rows"][1]["f_D"] == pytest.approx(2 / 3) and out["rows"][1]["mode"] == "R"
    assert out["rows"][3]["q_1"] == 0.0
    assert out["rows"][4]["f_D"] is None and out["rows"][6]["f_D"] is None and out["rows"][7]["f_D"] == 1.0
    assert (out["latch_count"], out["unlatch_count"]) == (2, 1)


def test_mock_reach_kappa_and_decision():
    line = [[0, 1, 0], [1, 0, 1], [0, 1, 0]]
    sc = [{"name": "line", "adjacency": line, "comp": [0, 0, 0]},
          {"name": "cut", "adjacency": line, "comp": [-1, 0, 0]}]
    rows = S.mock_reach(sc, kappa_min=1.0)["rows"]
    assert [(r["kappa"], r["mode"]) for r in rows[:3]] == [(0.5, "R"), (1.0, "D"), (0.5, "R")]
    assert rows[3]["kappa"] is None and rows[3]["mode"] == "R"
    assert [r["mode"] for r in S.mock_reach(sc[:1], kappa_min=0.5)["rows"]] == ["D", "D", "D"]


def test_mock_budget_curve_and_deferral():
    """β 1.0, B0 100. t=0: A 100, 한도 200, 보호 150(S 150), 요약 60은 210 > 200이라 미룸. t=1: A 200, 한도 300,
    미룬 요약이 나가 S 210, 중계 100은 310 > 300이라 미룸. t=2: 보호 500은 한도와 무관하게 나감."""
    steps = [{"t": 0, "allowance": 100, "sends": [["protected", 150], ["summary", 60]]},
             {"t": 1, "allowance": 100, "sends": [["with_relay", 100]]},
             {"t": 2, "allowance": 0, "sends": [["protected", 500]]}]
    rows = S.mock_budget(steps, beta=1.0, burst_bytes=100)["rows"]
    assert [(r["A"], r["S"], r["limit"]) for r in rows] == [(100, 150, 200.0), (200, 210, 300.0), (200, 710, 300.0)]
    assert [r["deferred"] for r in rows] == [[["summary", 60]], [["with_relay", 100]], [["with_relay", 100]]]


def test_synthetic_demo_shows_each_module():
    demo = S.synthetic_demo()
    assert demo["loss"]["latch_count"] >= 1 and demo["loss"]["unlatch_count"] >= 1
    assert {r["mode"] for r in demo["reach"]["rows"]} == {"R", "D"}
    assert any(r["deferred"] for r in demo["budget"]["rows"])


def test_timeline_reasons_without_policy_reason():
    t = S.Timeline()
    for time_s, mode in ((0, "DR"), (10, "DR"), (20, "RR")):
        t.observe(list(mode), None, float(time_s))
    rec = t.record()
    assert rec["segments"][0] == [[0.0, "D", "start"], [20.0, "R", "rho"]]
    assert rec["segments"][1] == [[0.0, "R", "start"]]
    assert rec["reason_robot_s"] == {"start": 40.0}
    t = S.Timeline()
    t.observe(["R"], ["loss"], 0.0)
    t.observe(["D"], ["rho"], 5.0)
    assert t.record()["reason_robot_s"] == {"loss": 5.0}


def test_cache_reuse_and_summary(tmp_path, monkeypatch):
    spec = _v10_eight_arm_spec()                                         # 여덟 팔 전제는 _v10_eight_arm_spec 설명 참고
    monkeypatch.setattr(S, "load_spec", lambda: spec)
    calls = []

    def fake(cfg, suite_dir):
        calls.append((cfg["condition"], cfg["arm"]))
        n = 100 + S.ARMS.index(cfg["arm"])
        return {"d95": n, "d95r": n, "censored": False, "app_bytes_generated": 10 * n, "delivery_fraction": 1.0,
                "reason_fraction": {"rho": 1.0}, "reason_source": "timeline", "relay_fraction": 0.0,
                "mode_switches": 0, "gate_deferrals": {}, "modules": None}

    assert S.run(tmp_path, "0/2", runner=fake) == 16
    with pytest.raises(S.MockupError):
        S.summarize(tmp_path)
    assert S.run(tmp_path, "", runner=fake) == 16                       # 앞서 만든 16개는 다시 돌리지 않는다
    assert S.run(tmp_path, "", runner=fake) == 0
    assert len(calls) == len(set(calls)) == 32
    out = S.summarize(tmp_path)
    assert out["notice"] == "시연용, 판정 아님" and len(out["episodes"]) == 32
    assert out["ratios"]["d95r"]["add_one"]["L"]["pooled"] == 102 / 101
    assert out["ratios"]["app_bytes_generated"]["leave_one_out"]["B"]["loss30"] == 100 / 107
    with pytest.raises(S.MockupError):                                  # 설정이 다르면 섞지 않는다
        S.run(tmp_path, "", horizon=25, runner=fake)
