"""노트북 12 도구(``sim2d_gen3.nbtools.simulate``) 시험: 작은 지도 집합(val_v2 한 장), 3대, 수 결정.

학습은 하지 않는다. 학습된 모델 경로는 **무작위 초기화 정책**으로 만든 학습기 형식 체크포인트로 점검한다.
"""
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
os.environ.setdefault("MPLBACKEND", "Agg")

from sim2d_gen3.nbtools import common as nbc  # noqa: E402
from sim2d_gen3.nbtools import simulate as nbs  # noqa: E402

nbc.setup_paths(ROOT)
N, T = 3, 6


def _ok():
    """[F6] 재생 함수는 통과한 최신 점검 결과가 있어야 돈다(시험은 합성 통과 결과를 쓴다)."""
    from sim2d_gen3.nbtools.train import Preflight
    return Preflight(ok=True, rows=[], reasons=[], n_to_start=1, purpose="playback")


def _stamp(job):
    """[F6] start_job을 거치지 않고 run_job을 직접 부르는 시험: 부모 점검 통과 기록을 작업 파일에 넣는다."""
    data = json.loads(job.read_text(encoding="utf-8"))
    data["preflight"] = {"ok": True, "checked_at": time.time(), "forced_unchecked": []}
    job.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return job


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    d = tmp_path_factory.mktemp("sim12")
    ids = nbs.suite_ids(ROOT, "val_v2")
    ep = nbs.episode_config(map_id=ids[0], split="val_v2", seed=3, n_robots=N, condition="nominal", max_decisions=T,
                            frame_every=2)
    recs = {}
    for name in ("R0", "R2", "R1+AB"):
        m = nbs.resolve_model(name, [], d)
        r, how = nbs.get_or_run(ROOT, d / "pb", m, ep, run=True, preflight_report=_ok())
        assert how == "새로 실행"
        recs[name] = r
    return {"dir": d, "episode": ep, "records": recs, "ids": ids}


def test_record_arrays_and_meta(work):
    r = work["records"]["R0"]
    a, m = r["arrays"], r["meta"]
    steps = m["result"]["steps"]
    assert a["positions"].shape == (steps + 1, N, 2) and a["goals"].shape == (steps, N, 2)
    assert a["adjacency"].shape == (steps + 1, N, N) and a["rate_bps"].dtype == np.float32
    assert a["coverage"].shape == (steps,) and a["distance_cells"].shape == (steps, N)
    assert list(a["frame_idx"]) == [0, 2, 4, steps] and a["frames"].shape[1:] == a["gt_map"].shape
    assert a["frames"].dtype == np.uint8 and a["frames"].max() <= N
    assert np.allclose(a["coverage"], m["result"]["coverage_trace"], atol=1e-6)
    assert m["info_class"] == "self" and m["pairing_note"] == nbs.PAIRING_NOTE and "합성 링크" in m["link_notice"]
    assert m["visual_hooks"] == 0 and m["model"]["policy"] == "r0_nearest" and m["model"]["rules"] == "off"
    assert work["records"]["R1+AB"]["meta"]["model"]["rules"] == "ab"


def test_same_seed_pairs_map_spawn_and_shadowing(work):
    recs = list(work["records"].values())
    for r in recs[1:]:
        assert np.array_equal(r["arrays"]["gt_map"], recs[0]["arrays"]["gt_map"])
        assert np.array_equal(r["arrays"]["positions"][0], recs[0]["arrays"]["positions"][0])
        assert np.array_equal(r["arrays"]["adjacency"][0], recs[0]["arrays"]["adjacency"][0])
        assert np.allclose(r["arrays"]["rate_bps"][0], recs[0]["arrays"]["rate_bps"][0])


def test_recorder_does_not_change_the_episode(work):
    """기록기 없이 하네스로 같은 에피소드를 돌린 결과와 같다(읽기만 한다)."""
    from sim2d.coordination import CoordinationConfig
    from sim2d_gen3.env import Gen3Env
    from sim2d_gen3.experiment.levels import get_condition, protocol_config
    ep = work["episode"]
    h = nbs.load_harness(ROOT)
    cond = get_condition("nominal")
    suite = h.Suite(h._default_suite(), "val_v2", 16, None)
    loaded = suite.load(ep["map_id"])
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r2_distance_advantage", "--seeds", "3",
                                       "--agents", str(N), "--horizon", str(T)])
    setup = h.policy_setup("r2_distance_advantage")
    env = Gen3Env(map_source=loaded, coordination=CoordinationConfig(**h.RULES["off"]), link_profile=cond.profile,
                  protocol=protocol_config(cond), link_seed_salt=h.map_salt(ep["map_id"]),
                  **h.env_kwargs(args, setup, loaded.metadata))
    try:
        plain = h.run_episode(env, h.policy_runtime(setup, env), seed=3, horizon=T)
    finally:
        env.close()
    rec = work["records"]["R2"]["meta"]["result"]
    for k in ("steps", "d95", "censored", "coverage_trace", "collisions", "invalid_goals", "reward"):
        assert rec[k] == plain[k], k
    assert rec["gen2"]["travel"] == plain["gen2"]["travel"]


def test_cache_reuse_rerun_and_format_guard(work, tmp_path):
    ep, d = work["episode"], work["dir"]
    m = nbs.resolve_model("R0", [], d)
    r, how = nbs.get_or_run(ROOT, d / "pb", m, ep, run=False)
    assert how == "재사용" and r is not None
    other = dict(ep, seed=99)
    assert nbs.get_or_run(ROOT, d / "pb", m, other, run=False) == (None, "없음")
    assert nbs.episode_key(ep) != nbs.episode_key(other)
    assert nbs.episode_key(ep) == nbs.episode_key(dict(ep, unlock_record="x"))    # 잠금 기록 경로는 키에 안 들어간다
    base = tmp_path / "copy"
    nbs.save_record(base, r)
    back = nbs.load_record(base)
    assert back["meta"]["format"] == nbs.PLAYBACK_FORMAT
    assert all(np.array_equal(back["arrays"][k], r["arrays"][k]) for k in r["arrays"])
    meta = json.loads(base.with_suffix(".json").read_text(encoding="utf-8"))
    meta["format"] = "old"
    base.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")
    assert nbs.load_record(base) is None
    assert len(nbs.list_records(d / "pb", ep)) == 3


def test_held_out_requires_frozen_record(tmp_path):
    with pytest.raises(nbc.NotebookToolError, match="보류"):
        nbs.check_split(ROOT, "test_id", None)
    bad = tmp_path / "rec.json"
    bad.write_text(json.dumps({"status": "DRAFT"}), encoding="utf-8")
    with pytest.raises(nbc.NotebookToolError, match="잠금 해제 실패"):
        nbs.check_split(ROOT, "test_family", str(bad))
    assert nbs.check_split(ROOT, "val_v2") is None


def test_resolve_model_names():
    assert nbs.resolve_model("R0b", [], ROOT)["policy"] == "r0_cost_utility"
    assert set(nbs.BASELINE_MODELS) == {"R0", "R0b", "R1", "R2", "R3", "R1+AB"}
    with pytest.raises(nbc.NotebookToolError):
        nbs.resolve_model("R9", [], ROOT)
    with pytest.raises(nbc.NotebookToolError):
        nbs.resolve_model("run:nope", [], ROOT)


def test_summary_and_diagnosis_tables(work):
    recs = list(work["records"].values())
    rows = nbs.summary_rows(recs)
    assert [r["모델"] for r in rows] == ["R0", "R2", "R1+AB"]
    assert all(r["D95"] == f"검열(>{T})" or isinstance(r["D95"], int) for r in rows)
    diags = [nbs.diagnose(r, stuck_window=2) for r in recs]
    drows = nbs.diagnosis_rows(recs, diags)
    assert drows[0]["결정 수"] == recs[0]["meta"]["result"]["steps"]
    assert isinstance(nbs.segment_rows(recs[0], diags[0]), list)


def _synthetic():
    """같은 목표, 막힌 이동, 고착, 단절, 정보 지연을 아는 값으로 만든 기록."""
    T_, n = 10, 3
    pos = np.zeros((T_ + 1, n, 2), np.int16)
    pos[:, 1] = [[5 + t, 5] for t in range(T_ + 1)]
    pos[:, 2] = [[20, 20]] * (T_ + 1)
    goals = np.full((T_, n, 2), -1, np.int16)
    goals[:, 0] = [9, 9]
    goals[:, 2] = [9, 9]                       # 로봇 0과 2가 같은 목표(모든 결정)
    goals[:, 1] = [[6 + t, 5] for t in range(T_)]
    dist = np.zeros((T_, n), np.float32)
    dist[:, 1] = 1.0                           # 로봇 1만 움직인다 -> 0, 2는 막힌 이동이자 고착
    comps = np.array([1, 1, 2, 2, 2, 1, 1, 1, 1, 1], np.int32)
    cov = np.linspace(0.1, 0.6, T_).astype(np.float32)
    bel = np.zeros((T_ + 1, n), np.float32)
    bel[1:] = cov[:, None]
    bel[6:9] = (cov[5:8] - 0.3)[:, None]       # 결정 5~7에서 정보 격차 0.3
    return {"arrays": {"positions": pos, "goals": goals, "active": np.ones((T_ + 1, n), bool),
                       "distance_cells": dist, "n_components": comps, "coverage": cov, "belief_cov": bel,
                       "collisions": np.zeros(T_, np.int32)},
            "meta": {"model": {"label": "syn"}}}


def test_diagnose_known_patterns():
    d = nbs.diagnose(_synthetic(), near_radius=1, stuck_window=4, stuck_cells=0.5, gap_threshold=0.2, min_len=2)
    s = d["summary"]
    assert list(d["series"]["same_goal"]) == [2] * 10 and s["같은 목표 결정 비율"] == 1.0
    assert s["막힌 이동 로봇-결정"] == 20                   # 로봇 0, 2 x 10결정
    assert s["고착 로봇 수"] == 2 and {x["로봇"] for x in d["stuck"]} == {0, 2}
    assert d["segments"]["disconnected"] == [(2, 5)] and s["최대 성분 수"] == 2 and s["성분 수 변화 횟수"] == 2
    assert d["segments"]["late_info"] == [(5, 8)] and s["최대 정보 격차"] == pytest.approx(0.3, abs=1e-5)
    assert nbs._segments(np.array([1, 1, 0, 1, 0, 1, 1, 1]), 2) == [(0, 2), (5, 8)]


def test_figures_and_gif_do_not_accumulate(work, tmp_path):
    import matplotlib.pyplot as plt
    nbc.setup_korean_font(9)
    recs = list(work["records"].values())
    before = len(plt.get_fignums())
    diag = nbs.diagnose(recs[0], stuck_window=2)
    for fig in (nbs.scene_figure(recs[0], diag), nbs.diagnosis_figure(recs[0], diag), nbs.comparison_board(recs)):
        assert fig.axes
        plt.close(fig)
    data = nbs.render_gif(recs[0], tmp_path / "a.gif", max_frames=3)
    assert data[:6] in (b"GIF89a", b"GIF87a") and (tmp_path / "a.gif").read_bytes() == data
    from PIL import Image
    with Image.open(tmp_path / "a.gif") as im:
        assert im.n_frames == 3
    assert len(plt.get_fignums()) == before                     # GIF는 pyplot 그림을 남기지 않는다
    assert nbs.save_outputs(recs, [diag] * 3, tmp_path / "out", enabled=False) == []
    written = nbs.save_outputs(recs[:1], [diag], tmp_path / "out", enabled=True, max_frames=2)
    assert {p.name for p in written} == {"R0.gif", "R0_scene.png", "R0_diagnosis.png", "comparison_board.png"}
    with pytest.raises(nbc.NotebookToolError):
        nbs.save_outputs(recs[:1], [diag], tmp_path / "out", enabled=True, max_frames=2)
    assert len(plt.get_fignums()) == before


def test_render_gif_per_decision_frames_size_and_html(work):
    from PIL import Image
    import io
    rec = work["records"]["R0"]
    assert len(rec["arrays"]["frame_idx"]) == 4 and rec["arrays"]["positions"].shape[0] == 7
    data = nbs.render_gif(rec, max_frames=20)
    with Image.open(io.BytesIO(data)) as im:
        assert im.n_frames == 7
        assert im.size[0] >= 960
        assert im.info.get("duration") == 400
    markup = nbs.gif_html(data, caption="R0 preview")
    assert "data:image/gif;base64," in markup and "width:100%" in markup and "R0 preview" in markup


def test_run_playback_passes_hybrid_share_options_and_records_modes(work):
    from PIL import Image
    import io
    custom = {
        "h10_r4": {
            "profile": "rate1e4",
            "protocol": "tcp_like",
            "encoding": "compact",
            "share": "hybrid_rah",
            "protocol_params": {"tcp_initial_rto_s": 1.0},
            "share_options": {"stall_floor_s": 10.0, "stall_kappa": 2.0, "window": 3},
        }
    }
    ep = nbs.episode_config(map_id=work["ids"][0], split="val_v2", seed=3, n_robots=N,
                            condition="h10_r4", custom_conditions=custom, max_decisions=4, frame_every=1)
    m = nbs.resolve_model("R1", [], work["dir"])
    rec = nbs.run_playback(ROOT, m, ep, preflight_report=_ok())
    res = rec["meta"]["result"]
    assert res["gen2"]["share"]["policy"] == "hybrid_rah"
    assert res["gen2"]["share"]["options"] == {"stall_floor_s": 10.0, "stall_kappa": 2.0, "window": 3}
    hm = rec["arrays"]["hybrid_mode"]
    assert hm.shape == (res["steps"] + 1, N) and hm.dtype == np.int8
    assert set(np.unique(hm)).issubset({0, 1})
    data = nbs.render_gif(rec, max_frames=10)
    with Image.open(io.BytesIO(data)) as im:
        assert im.size[0] == 1008 and im.info.get("duration") == 400


def _make_checkpoint(out_root: Path) -> Path:
    """무작위 초기화 정책(학습 없음)을 학습기 체크포인트 형식으로 저장한다."""
    import train as sealed_train
    from sim2d_gen3.learn import state_io
    from sim2d_gen3.learn.assembly import assemble, build_policy
    from sim2d_gen3.learn.env_factory import EnvFactory
    from sim2d_gen3.learn.evaluate import checkpoint_payload, context_of
    from sim2d_gen3.learn.spec_adapter import adapt
    from sim2d_gen3.learn.testing import small_spec
    spec = small_spec()
    cfg = adapt(spec, device_probe=False)
    name = cfg.run_name("20260101_000000", 7)
    factory = EnvFactory(cfg, cfg.course["train_set"], "train")
    try:
        probe = factory.env(factory.ids[0])
        width, height = sealed_train.policy_input_size(probe)
        bundle = assemble(cfg.method, None, context=context_of(cfg), info_structure="I0")
        sealed_train.set_seed(7)
        policy = build_policy(bundle, map_width=width, map_height=height, hidden_dim=int(cfg.ppo["hidden_dim"]),
                              env_aux_dim=probe.aux_dim)
        env_shape = {"map_width": int(width), "map_height": int(height), "env_aux_dim": int(probe.aux_dim),
                     "local_window": int(probe.local_window), "knn_k": int(probe.knn_k),
                     "action_width": int(probe.action_width), "n_robots": int(probe.num_agents)}
    finally:
        factory.close()
    model = out_root / "model" / name
    logs = out_root / "logs" / name
    model.mkdir(parents=True)
    logs.mkdir(parents=True)
    from sim2d_gen3.experiment.manifest import run_manifest     # [F5 X5-01] 학습기처럼 실행 manifest를 담는다(없으면 기본 거부)
    state_io.atomic_save(checkpoint_payload(policy=policy, bundle=bundle, cfg=cfg, update=0, training_seed=7,
                                            env_shape=env_shape, kind="best",
                                            extra={"run_manifest": run_manifest(cfg, purpose="train")}), model / "best.pt")
    (model / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    (logs / "status.json").write_text(json.dumps({"state": "COMPLETED", "selected_checkpoint": str(model / "best.pt")}))
    return model


def test_learned_checkpoint_goes_through_evaluate_path(work, tmp_path):
    model_dir = _make_checkpoint(tmp_path)
    scan = nbs.scan_models(tmp_path)
    assert [r["실행"] for r in scan] == [model_dir.name] and scan[0]["선택 체크포인트"] == "best.pt"
    (tmp_path / "model" / "legacy_run").mkdir()
    (tmp_path / "model" / "legacy_run" / "best.pt").write_bytes(b"x")   # spec.json 없는 옛 실행은 빼야 한다
    assert len(nbs.scan_models(tmp_path)) == 1
    ref = nbs.resolve_model(f"run:{model_dir.name}", scan, tmp_path)
    assert ref["kind"] == "gen2" and ref["policy"].startswith("gen2:") and len(ref["checkpoint_sha256"]) == 64
    ep = dict(work["episode"], max_decisions=4)
    ep = nbs.episode_config(**{k: ep[k] for k in ("map_id", "split", "seed", "n_robots", "condition", "max_decisions")},
                            frame_every=2)
    rec = nbs.run_playback(ROOT, ref, ep, preflight_report=_ok())
    assert rec["meta"]["decoder"] == "argmax" and rec["meta"]["policy_meta"]["kind"] == "gen2_checkpoint"
    assert rec["arrays"]["actions"].shape[1] == N
    baseline = nbs.run_playback(ROOT, nbs.resolve_model("R0", [], tmp_path), ep, preflight_report=_ok())
    assert np.array_equal(rec["arrays"]["positions"][0], baseline["arrays"]["positions"][0])  # 같은 배치
    sampled = nbs.run_playback(ROOT, ref, ep, decoder="sample", temperature=1.0, preflight_report=_ok())
    assert sampled["meta"]["decoder"] == "sample T=1.0"
    assert nbs.model_key(ref, "sample", 1.0) != nbs.model_key(ref)


def test_job_runs_in_process_and_detached(work, tmp_path):
    from sim2d_gen3.nbtools.train import pid_alive
    ep, d = work["episode"], work["dir"]
    models = [nbs.resolve_model(n, [], d) for n in ("R0", "R2")]
    job = _stamp(nbs.write_job(d / "pb", ROOT, ep, models))
    prog = nbs.run_job(job)
    assert prog["state"] == "COMPLETED" and [x["result"] for x in prog["done"]] == ["재사용", "재사용"]
    assert nbs.start_job(job, enabled=False, root=ROOT)["결과"].startswith("시작 안 함")
    time.sleep(1.1)                                                     # 작업 파일 이름(초 단위)이 겹치지 않게
    job2 = nbs.write_job(d / "pb", ROOT, ep, models)
    started = nbs.start_job(job2, enabled=True, root=ROOT, preflight_report=_ok())
    assert started["결과"] == "시작함"
    launch = json.loads(job2.with_name(job2.stem + ".launch.json").read_text(encoding="utf-8"))
    t0 = time.time()
    while pid_alive(launch["pid"], launch["create_time"]) and time.time() - t0 < 120:
        time.sleep(0.5)
    rows = nbs.job_status(d / "pb", ep)
    mine = next(r for r in rows if r["작업"] == job2.name)
    assert mine["상태"] == "COMPLETED" and mine["진행"] == "2/2", Path(started["표준 출력"]).read_text(encoding="utf-8")


def test_micro_recording_and_gen1_visual_suite(work, tmp_path):
    """마이크로스텝 기록, 그림 1(초기·종료), 부드러운 6fps GIF, 그림 2·3(학습·PPO) 동작을 검증한다."""
    import io
    import matplotlib.pyplot as plt
    from PIL import Image
    from sim2d_gen3.nbtools import catalog as nbcat

    r = work["records"]["R0"]
    a = r["arrays"]
    total_micro = int(a["micro_steps"].sum())
    assert total_micro == T * 5
    assert a["micro_positions"].shape == (total_micro + 1, N, 2) and a["micro_positions"].dtype == np.int16
    assert a["micro_decision"].shape == (total_micro + 1,) and a["micro_decision"][0] == 0
    assert a["micro_coverage"].shape == (total_micro + 1,)
    assert np.all(np.diff(np.nan_to_num(a["micro_coverage"], nan=0.0)) >= -1e-6)
    disc = a["discover_micro"]
    assert disc.shape == a["gt_map"].shape and disc.dtype == np.int32
    assert disc.max() <= total_micro and (disc >= 0).any()

    before = len(plt.get_fignums())
    fig1 = nbs.initial_final_figure(r)
    assert len(fig1.axes) == 2
    png1 = nbs.fig_to_png_bytes(fig1, dpi=90)
    assert png1[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(plt.get_fignums()) == before

    gif_data = nbs.render_episode_gif(r, tmp_path / "ep.gif", max_frames=20, fps=6.0)
    assert gif_data[:6] in (b"GIF89a", b"GIF87a") and (tmp_path / "ep.gif").read_bytes() == gif_data
    with Image.open(io.BytesIO(gif_data)) as im:
        assert im.n_frames == min(20, total_micro + 1) and im.n_frames > T + 1
        assert im.size[0] >= 1000
        assert im.info.get("duration") in (160, 170)

    # 합성 LearnRun으로 그림 2(학습·평가 진행) 및 그림 3(PPO 진단) 검증
    logs = tmp_path / "learn" / "logs" / "20260101_000000_240x160_16agents_gen3_b0_nominal_deadbeef_s7"
    model_d = tmp_path / "learn" / "model" / logs.name
    logs.mkdir(parents=True)
    model_d.mkdir(parents=True)
    rows = [
        {"mode": "train", "update": 1, "reward": 10.0, "coverage": 0.4, "entropy": 5.0,
         "collisions": 80, "invalid_goals": 1, "value_loss": 20.0, "approx_kl": 0.01, "policy_loss": -0.002},
        {"mode": "train", "update": 2, "reward": 20.0, "coverage": 0.7, "entropy": 4.5,
         "collisions": 40, "invalid_goals": 0, "value_loss": 12.0, "approx_kl": 0.005, "policy_loss": -0.001},
        {"mode": "eval", "update": 2, "reward": 22.0, "coverage": 0.85, "steps": 90.0, "d95": 90.0},
    ]
    (logs / "metrics.jsonl").write_text("\n".join(json.dumps(x) for x in rows) + "\n", encoding="utf-8")
    (logs / "status.json").write_text(json.dumps({"update": 2, "best": {"update": 2}}), encoding="utf-8")
    run = nbcat.LearnRun(name=logs.name, root=tmp_path / "learn", model_dir=model_d, logs_dir=logs,
                         status={"update": 2, "best": {"update": 2}}, spec={"method": {"name": "b0"}},
                         capacity={}, seed=7, checkpoints={"best.pt": model_d / "best.pt"})
    syn_rec = {"meta": {"model": {"checkpoint": str(model_d / "best.pt")}}}
    found_run, ck = nbs.find_learn_run_for_record(syn_rec, [run])
    assert found_run is run and ck == "best.pt"
    figs2 = nbs.training_progress_figures(run, ckpt_name=ck)
    figs3 = nbs.ppo_diagnostic_figures(run, ckpt_name=ck)
    assert len(figs2) == 2 and all(len(f.axes) == 2 for f in figs2)
    assert len(figs3) == 3 and all(len(f.axes) == 2 for f in figs3)
    for f in (*figs2, *figs3):
        assert nbs.fig_to_png_bytes(f, dpi=80)[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(plt.get_fignums()) == before
