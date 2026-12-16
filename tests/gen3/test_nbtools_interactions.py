"""상호작용 보기와 상황별 비교군 도구(``sim2d_gen3.nbtools.interactions``)와 재생 기록기의 상호작용 배열 시험.

합성 기록으로 지표, 표, 그림, GIF를 점검하고, 아주 작은 실제 에피소드(3대, 4결정) 하나로 고장 일정과 기록 배열을 점검한다.
"""
import copy
import os
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLBACKEND", "Agg")

from sim2d_gen3.nbtools import common as nbc  # noqa: E402
from sim2d_gen3.nbtools import interactions as nbi  # noqa: E402
from sim2d_gen3.nbtools import simulate as nbs  # noqa: E402
from sim2d_gen3.nbtools import studies as nbst  # noqa: E402

nbc.setup_paths(ROOT)


def _ok():
    from sim2d_gen3.nbtools.train import Preflight
    return Preflight(ok=True, rows=[], reasons=[], n_to_start=1, purpose="playback")


@pytest.fixture(scope="module")
def s4pre():
    pre = nbst.load_s4_prereg(ROOT)
    assert pre is not None
    return pre


def test_plan_variants_groups_and_dedup(s4pre):
    plan = nbi.scenario_plan(ROOT, s4pre, n_robots=16, s_f=16)
    keys = [v["key"] for v in plan["variants"]]
    assert len(keys) == len(set(keys)) == 11                     # 3 + 4 + 6 - 2 (기준 변형 공유)
    base = next(v for v in plan["variants"] if v["key"] == "R1+AB__H37__none")
    assert base["groups"] == ["rules", "faults", "comm"]
    assert [nbi.variant_label(v, "rules") for v in nbi.group_variants(plan, "rules")] == [
        nbi.RULE_LABELS[r] for r in nbi.RULE_REFS]
    assert [v["arm"] for v in nbi.group_variants(plan, "comm")] == ["H37", "CUR", "MB", "MO", "DC", "SH"]
    cur = next(v for v in plan["variants"] if v["arm"] == "CUR")
    assert cur["condition_name"] == "s4t_CUR_r4" and cur["custom"]["protocol"] == "e2e_message_arq"
    assert plan["split"] == "val_v2" and plan["seed"] not in nbi.S5_EVAL_SEEDS
    h = nbs.load_harness(ROOT)
    full = [list(e) for e in h.f1_schedule(plan["map_id"], plan["seed"], 16, 16)]
    assert plan["f1_schedule"] == full
    fv = {v["fault"]: v["schedule"] for v in nbi.group_variants(plan, "faults")}
    assert fv["none"] == [] and fv["both"] == full and fv["actuator"] == full[:2] and fv["shutdown"] == full[2:]
    assert all(k == "actuator_failed" for _s, _a, k in fv["actuator"]) and fv["shutdown"][0][2] == "shutdown"
    assert len(nbi.plan_rows(plan)) == 11


def test_plan_guards(s4pre):
    with pytest.raises(nbc.NotebookToolError, match="S5"):
        nbi.comm_condition(s4pre, "P5", "rate1e4")
    with pytest.raises(nbc.NotebookToolError, match="링크 조건"):
        nbi.comm_condition(s4pre, "H37", "nominal")
    with pytest.raises(nbc.NotebookToolError, match="비교군"):
        nbi.scenario_plan(ROOT, s4pre, groups=("rules", "weather"))
    sealed = copy.deepcopy(s4pre)
    sealed["phase2_freeze"]["plans"]["eval"]["split"] = "test_id"
    with pytest.raises(nbc.NotebookToolError, match="봉인"):
        nbi.scenario_plan(ROOT, sealed, groups=("rules",))
    s5seed = copy.deepcopy(s4pre)
    s5seed.setdefault("evaluation", {})["seeds"] = [12]
    with pytest.raises(nbc.NotebookToolError, match="S5 평가 시드"):
        nbi.scenario_plan(ROOT, s5seed, groups=("rules",))
    with pytest.raises(nbc.NotebookToolError, match="지도 번호"):
        nbi.scenario_plan(ROOT, s4pre, groups=("rules",), map_index=999)


def test_rules_and_models_and_episode_key():
    h = nbs.load_harness(ROOT)
    assert nbs.rules_kwargs(h, "a") == nbs.EXTRA_RULES["a"] and nbs.rules_kwargs(h, "ab") == h.RULES["ab"]
    with pytest.raises(nbc.NotebookToolError):
        nbs.rules_kwargs(h, "zz")
    assert nbi.rule_model("R1") == nbs.resolve_model("R1", [], ROOT)
    assert nbi.rule_model("R1+AB") == nbs.resolve_model("R1+AB", [], ROOT)
    assert nbi.rule_model("R1+A")["rules"] == "a" and "R1+A" not in nbs.BASELINE_MODELS
    kw = dict(map_id="m", split="val_v2", seed=5, n_robots=4, condition="nominal", max_decisions=10)
    plain = nbs.episode_config(**kw)
    assert "fault_schedule" not in plain and nbs.episode_config(**kw, fault_schedule=[]) == plain
    f = nbs.episode_config(**kw, fault_schedule=[(3, 1, "shutdown")])
    assert f["fault_schedule"] == [[3, 1, "shutdown"]] and nbs.episode_key(f) != nbs.episode_key(plain)


def _synthetic(n=4, T=12, faults=True):
    pos = np.zeros((T + 1, n, 2), np.int16)
    for r in range(n):
        pos[:, r] = [[3 + 4 * r, 3 + t % 5] for t in range(T + 1)]
    st = np.zeros((T + 1, n), np.int8)
    if faults:
        st[5:, 1] = 1
        st[5:, 2] = 2
    ev = np.array([[1, 0, 1, 0, 3, 0], [2, 1, 2, 3, 0, 0], [2, 2, 3, 3, 0, 1], [2, 2, 4, 0, 3, 1],
                   [4, 0, 5, 2, 3, 0], [6, 1, 6, 0, 1, 0], [6, 2, 1, 2, 0, 0]], np.int32)
    pb = np.zeros((T, n, n), np.int64)
    for t in range(T):
        pb[t] = (t + 1) * 100
        np.fill_diagonal(pb[t], 0)
    dm = np.zeros((T, n, n), np.int32)
    dm[:, 0, 1] = 2
    dn = np.zeros((T, n, n), np.int32)
    dn[:, 0, 1] = 5
    cov = np.linspace(0.1, 0.96, T).astype(np.float32)
    bel = np.zeros((T + 1, n), np.float32)
    bel[1:] = cov[:, None] * 0.8
    frames = np.ones((2, 30, 30), np.uint8)
    arrays = {"positions": pos, "status": st, "rule_events": ev, "pair_bytes": pb, "deliv_msgs": dm, "deliv_new": dn,
              "coverage": cov, "belief_cov": bel, "active": np.ones((T + 1, n), bool),
              "adjacency": np.ones((T + 1, n, n), bool), "frames": frames, "frame_idx": np.array([0, T], np.int32),
              "gt_map": np.zeros((30, 30), np.int8), "hybrid_mode": np.zeros((T + 1, n), np.int8)}
    meta = {"model": {"label": "R1+AB"}, "episode": {"max_decisions": 40}, "result": {"d95": T, "censored": False,
                                                                                      "steps": T, "collisions": 0},
            "fault_schedule": [[4, 1, "actuator_failed"], [4, 2, "shutdown"]] if faults else [],
            "fault_events": ([{"step": 4, "agent_index": 1, "kind": "ACTUATOR_FAILED", "cause": "scheduled",
                               "decision": 4},
                              {"step": 4, "agent_index": 2, "kind": "SHUTDOWN", "cause": "scheduled", "decision": 4}]
                             if faults else [])}
    return {"meta": meta, "arrays": arrays}


def test_synthetic_metrics_tables_and_events():
    rec = _synthetic()
    assert nbi.has_interactions(rec)
    m = nbi.episode_metrics(rec)
    assert (m["yields"], m["waits"], m["pushes"], m["retreats"], m["spacings"]) == (2, 1, 1, 1, 1)
    assert m["rule_b"] == 4                                       # 비켜남(4)은 밀어내기의 다른 쪽 기록이라 뺀다
    assert m["relay_events"] == 1 and m["n_actuator"] == 1 and m["n_shutdown"] == 1
    assert m["bytes_sent"] == 12 * 100 * 4 * 3 and m["msgs_delivered"] == 24 and m["new_cells"] == 60
    assert m["d95"] == 12 and not m["censored"]
    rows = nbi.event_rows(rec, per_kind=5)
    assert rows[0]["결정"] == 1 and rows[0]["종류"] == "양보(A)"
    texts = [r["내용"] for r in rows]
    assert "로봇 1이 구동부 고장 상태가 되었다(일정)" in texts and "로봇 2가 셧다운 상태가 되었다(일정)" in texts
    assert "로봇 3이 로봇 0 때문에 제자리에서 기다렸다" in texts
    assert any("중계" in t for t in texts)
    assert [r["결정"] for r in rows] == sorted(r["결정"] for r in rows)
    old = {"meta": rec["meta"], "arrays": {k: v for k, v in rec["arrays"].items() if k != "status"}}
    assert not nbi.has_interactions(old)
    with pytest.raises(nbc.NotebookToolError, match="옛 형식"):
        nbi.interaction_gif(old)


def test_josa():
    assert [nbi._josa(k, "가", "이") for k in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12)] == [
        "이", "이", "가", "이", "가", "가", "이", "이", "이", "가", "이", "가"]


def test_figures_gif_and_grid_do_not_accumulate(s4pre, tmp_path):
    import matplotlib.pyplot as plt
    nbc.setup_korean_font(9)
    plan = nbi.scenario_plan(ROOT, s4pre, n_robots=4, s_f=4)
    recs = {v["key"]: _synthetic(faults=v["fault"] != "none") for v in plan["variants"]}
    before = len(plt.get_fignums())
    figs = [nbi.timeline_figure(recs["R1+AB__H37__both"], title="t"), nbi.pair_figure(recs["R1+AB__H37__both"])]
    figs += [nbi.compare_figure(plan, recs, g) for g in nbi.GROUPS]
    plans = [plan]
    grid = {(plan["map_id"], int(plan["seed"])): recs}
    figs += [nbi.grid_figure(plans, grid, g) for g in nbi.GROUPS]
    assert all(f.axes for f in figs) and len(plt.get_fignums()) == before
    data = nbi.interaction_gif(recs["R1+AB__H37__both"], tmp_path / "a.gif", max_frames=4, label="x")
    assert data[:6] in (b"GIF89a", b"GIF87a") and (tmp_path / "a.gif").read_bytes() == data
    rows = nbi.group_rows(plan, recs, "faults")
    assert [r["비교군"] for r in rows] == [nbi.FAULT_LABELS[f] for f in nbi.FAULTS]
    assert rows[-1]["고장 (구동부/셧다운)"] == "1/1" and rows[0]["고장 (구동부/셧다운)"] == "0/0"
    g = nbi.grid_rows(plans, grid, "rules")
    assert [r["에피소드"] for r in g] == [1, 1, 1] and g[0]["양보 A 평균"] == "2.0"
    assert nbi.grid_rows(plans, {}, "rules")[0]["에피소드"] == 0


def test_real_fault_episode_records_interactions(s4pre, tmp_path):
    """3대 4결정 실제 에피소드: 고장 일정이 상태와 사건에 나타나고 상호작용 배열의 모양이 맞다."""
    plan = nbi.scenario_plan(ROOT, s4pre, groups=("faults",), n_robots=3, s_f=1)
    v = next(x for x in plan["variants"] if x["fault"] == "both")
    ep = nbi.variant_episode(plan, v, horizon=4, frame_every=1)
    rec, how = nbs.get_or_run(ROOT, tmp_path / "pb", nbi.rule_model(v["model_ref"]), ep, run=True,
                              preflight_report=_ok())
    assert how == "새로 실행" and nbi.has_interactions(rec)
    a, meta = rec["arrays"], rec["meta"]
    T = meta["result"]["steps"]
    assert a["status"].shape == (T + 1, 3) and a["rule_events"].shape[1] == 6
    assert a["pair_bytes"].shape == (T, 3, 3) and a["deliv_msgs"].shape == (T, 3, 3) and a["deliv_new"].shape == (T, 3, 3)
    assert np.all(np.diff(a["pair_bytes"].sum(axis=(1, 2))) >= 0)
    assert a["status"][0].tolist() == [0, 0, 0]
    final = a["status"][-1]
    sched = {int(r): k for _s, r, k in v["schedule"]}
    assert sorted(final.tolist()) == [1, 1, 2]
    assert all(final[r] == (1 if k == "actuator_failed" else 2) for r, k in sched.items())
    assert len(meta["fault_events"]) == 3 and all(e["decision"] == 1 for e in meta["fault_events"])
    assert meta["fault_schedule"] == v["schedule"] and meta["rules_config"]["passage_priority"] is True
    back = nbs.load_record(nbs.record_base(tmp_path / "pb", ep, nbi.rule_model(v["model_ref"])))
    assert back is not None and nbi.has_interactions(back)
    r2 = nbi.run_variants(ROOT, dict(plan, variants=[v]), tmp_path / "pb", run=False, horizon=4, frame_every=1, log=None)
    assert list(r2["records"]) == [v["key"]] and r2["status"][0]["기록"] == "있음" and r2["stopped"] is None
