"""노트북 11 도구(``sim2d_gen2.nbtools.train``) 시험.

실제 학습은 시작하지 않는다. 시작·상태·잠금·꼬리 읽기·중단은 몇 줄 로그를 쓰고 끝나는 **가짜 학습 스크립트**로 점검한다.
"""
import json
import os
import sys
import textwrap
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim2d_gen2.nbtools import common as nbc  # noqa: E402
from sim2d_gen2.nbtools import train as nbt  # noqa: E402

FAKE_TRAINER = textwrap.dedent('''
    """가짜 학습기: 학습기와 같은 위치에 status.json, metrics.jsonl, train.log를 쓰고 끝난다."""
    import argparse, json, os, sys, time
    from pathlib import Path
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec"); ap.add_argument("--seed", type=int); ap.add_argument("--out-root")
    ap.add_argument("--run-name"); ap.add_argument("--device", default=None)
    ap.add_argument("--resume", action="store_true"); ap.add_argument("--break-stale-lock", action="store_true")
    ap.add_argument("--sleep", type=float, default=0.0); ap.add_argument("--rows", type=int, default=5)
    a = ap.parse_args()
    logs = Path(a.out_root) / "logs" / a.run_name
    model = Path(a.out_root) / "model" / a.run_name
    logs.mkdir(parents=True, exist_ok=True); model.mkdir(parents=True, exist_ok=True)
    (model / "spec.json").write_text(Path(a.spec).read_text(encoding="utf-8"), encoding="utf-8")
    def status(state, **kw):
        (logs / "status.json").write_text(json.dumps(dict(run_name=a.run_name, state=state, pid=os.getpid(), **kw)))
    status("RUNNING", update=0, total_updates=a.rows)
    with open(logs / "metrics.jsonl", "a", encoding="utf-8") as f, open(logs / "train.log", "a", encoding="utf-8") as g:
        for u in range(1, a.rows + 1):
            f.write(json.dumps({"mode": "train", "update": u, "total_updates": a.rows, "episode_count": u,
                                "reward": 0.1 * u, "coverage": 0.05 * u, "entropy": 1.0 - 0.01 * u,
                                "approx_kl": 0.01, "clip_frac": 0.1, "lr": 3e-4, "decisions_per_s": 50.0,
                                "update_seconds": 0.1}) + "\\n")
            g.write(f"Train | Upd {u}\\n")
        f.write(json.dumps({"mode": "eval", "update": a.rows, "coverage": 0.4, "d95": 900.0,
                            "selection": {"censored_rate": 0.0}}) + "\\n")
    print("fake trainer wrote rows", flush=True)
    time.sleep(a.sleep)
    (model / "last.pt").write_bytes(b"fake")
    (logs / "capacity.json").write_text(json.dumps({"trainable_params": 1234, "param_ratio_vs_b0": 1.0,
                                                    "policy_inference_s_per_decision": 0.001, "f6_warning": False,
                                                    "budget": {"total_updates_overridden": False}, "updates_done": a.rows}))
    status("COMPLETED", update=a.rows, total_updates=a.rows, last_checkpoint=str(model / "last.pt"),
           selected_checkpoint=str(model / "last.pt"))
    print("RESULT " + json.dumps({"run_name": a.run_name, "state": "COMPLETED"}), flush=True)
''')


def _fake_builder(script: Path, extra=()):
    def build(runner, *, spec_path, seed, run_name, out_root, device=None, python=None, resume=False):
        cmd = [sys.executable, str(script), "--spec", str(spec_path), "--seed", str(seed), "--out-root", str(out_root),
               "--run-name", run_name, *extra]
        if resume:
            cmd += ["--resume", "--break-stale-lock"]
        return cmd
    return build


def _ok_preflight():
    return nbt.Preflight(ok=True, rows=[], reasons=[])


def _wait(cond, timeout=30.0):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(0.2)
    return False


@pytest.fixture()
def fake_script(tmp_path):
    p = tmp_path / "fake_trainer.py"
    p.write_text(FAKE_TRAINER, encoding="utf-8")
    return p


@pytest.fixture()
def smoke_arm():
    return nbt.load_arms(presets=["smoke"])[0]


# ---------------------------------------------------------------------------------------------- 경로와 arm
def test_learn_out_root_matches_trainer(monkeypatch, tmp_path):
    from sim2d_gen2.learn import trainer
    assert nbt.OUT_ROOT_ENV == trainer.OUT_ROOT_ENV
    monkeypatch.delenv(nbt.OUT_ROOT_ENV, raising=False)
    assert nbt.learn_out_root(ROOT) == trainer.default_out_root()
    monkeypatch.setenv(nbt.OUT_ROOT_ENV, str(tmp_path))
    assert nbt.learn_out_root(ROOT) == trainer.default_out_root() == tmp_path.resolve()


def test_load_arms_presets_overrides_and_labels():
    arms = nbt.load_arms(presets=["b0_nominal", "m3_privileged_critic"],
                         spec_overrides={"train.total_decisions": 1000}, learn_overrides={"torch_threads": 2})
    assert [a.label for a in arms] == ["b0_nominal", "m3_privileged_critic"]
    assert all(a.spec["train"]["total_decisions"] == 1000 and a.spec["learn"] == {"torch_threads": 2} for a in arms)
    assert arms[1].info_class == "train_privileged"
    only = nbt.load_arms(presets=["b0_nominal", "m3_privileged_critic"], labels=["m3_privileged_critic"])
    assert [a.label for a in only] == ["m3_privileged_critic"]
    with pytest.raises(nbc.NotebookToolError):
        nbt.load_arms(presets=["b0_nominal"], labels=["nope"])
    with pytest.raises(nbc.NotebookToolError):
        nbt.load_arms()


def test_load_arms_from_saved_matrix(tmp_path):
    from sim2d_gen2.experiment import ExperimentSpec, build_matrix
    m = build_matrix(ExperimentSpec.preset("b0_nominal"), [{"method.preset": "b0_nominal", "_label": "b0"},
                                                           {"method.preset": "r1_local_window", "_label": "r1"}],
                     mode="explicit")
    path = m.save(tmp_path / "design")
    arms = nbt.load_arms(path)
    assert [a.label for a in arms] == ["b0", "r1"]
    assert arms[0].p_sha256 == m.spec("b0").spec_sha256()
    assert nbt.load_arms(tmp_path / "design")[1].label == "r1"          # 폴더도 받는다
    p, why = nbt.resolve_arm_source(str(path))
    assert p == path.resolve()
    p, why = nbt.resolve_arm_source("no_such_subdir_xyz", root=ROOT)
    assert p is None and "프리셋" in why
    with pytest.raises(nbc.NotebookToolError):
        nbt.load_arms(tmp_path / "missing.json")


def test_runner_of_kinds():
    arms = {a.label: a for a in nbt.load_arms(presets=["b0_nominal", "m2c_bc_only", "m2c_bc_warmstart", "r1_rules_ab"])}
    assert nbt.runner_of(arms["b0_nominal"].spec, ROOT)[0] == "core"
    assert nbt.runner_of(arms["m2c_bc_only"].spec, ROOT)[0] == "bc_runner"
    assert nbt.runner_of(arms["m2c_bc_warmstart"].spec, ROOT)[0] == "bc_runner"
    assert nbt.runner_of(arms["r1_rules_ab"].spec, ROOT)[0] == "heuristic"
    spec = dict(arms["b0_nominal"].spec, method=dict(arms["b0_nominal"].spec["method"], coordination="hungarian_assignment"))
    assert nbt.runner_of(spec, ROOT)[0] == "unsupported"
    assert nbt.runner_of(arms["b0_nominal"].spec, Path("C:/no_such_root_xyz"))[0] == "unsupported"


def test_core_spec_matches_bc_runner_split_stages():
    from sim2d_gen2.learn.modules.bc_runner import split_stages
    arm = nbt.load_arms(presets=["m2c_bc_warmstart"])[0]
    _stages, _raw, core = split_stages(arm.spec)
    assert nbt.core_spec(arm.spec) == core


def test_run_name_matches_learner_rule(smoke_arm):
    from sim2d_gen2.learn.spec_adapter import adapt
    name = nbt.run_name_for(smoke_arm.spec, 7, "20260101_000000")
    assert name == adapt(smoke_arm.spec, device_probe=False).run_name("20260101_000000", 7)
    assert name.endswith(f"_{nbt.learn_sha8(smoke_arm.spec)}_s7")
    b = nbt.budget_info(smoke_arm.spec)
    assert b["total_decisions"] == 256 and b["total_updates"] == 2


# ---------------------------------------------------------------------------------------------- 상태 판정
def test_run_state_from_files(tmp_path):
    logs = tmp_path / "logs" / "x_abc_s7"
    logs.mkdir(parents=True)
    assert nbt.run_state(None)["code"] == "none"
    (logs / "status.json").write_text(json.dumps({"state": "COMPLETED", "pid": 999999}))
    assert nbt.run_state(logs)["code"] == "completed"
    (logs / "status.json").write_text(json.dumps({"state": "FAILED", "pid": 999999, "error": "boom"}))
    s = nbt.run_state(logs)
    assert s["code"] == "failed" and s["error"] == "boom"
    (logs / "status.json").write_text(json.dumps({"state": "RUNNING", "pid": 999999}))
    assert nbt.run_state(logs)["code"] == "stale"                       # pid가 죽었는데 RUNNING
    assert nbt.run_state(logs, {"pid": 999999, "stopped_at": "t"})["code"] == "stopped"
    (logs / "status.json").write_text(json.dumps({"state": "RUNNING", "pid": os.getpid()}))
    assert nbt.run_state(logs)["code"] == "running"
    assert nbt.pid_alive(os.getpid()) and not nbt.pid_alive(os.getpid(), create_time=1.0)


def test_plan_and_start_check_refuse_none_budget(tmp_path):
    arms = nbt.load_arms(presets=["b0_nominal", "r0_nearest"])
    items = nbt.plan(arms, seeds=[7], root=ROOT, out_root=tmp_path, launch_dir=tmp_path / "launches")
    rows = nbt.plan_rows(items)
    assert [r["실행기"] for r in rows] == ["core", "heuristic"]
    assert rows[0]["예상 시간"] == "미정" and rows[0]["예산(total_decisions)"].startswith("미정")
    problems = nbt.start_check(items)
    assert any("None" in p for p in problems) and any("비학습" in p for p in problems)
    with pytest.raises(nbc.NotebookToolError):
        nbt.plan(arms, seeds=[999], root=ROOT, out_root=tmp_path, launch_dir=tmp_path / "launches")
    # 스위치가 꺼져 있으면 아무것도 시작하지 않는다
    res = nbt.start_runs(items, enabled=False, root=ROOT, out_root=tmp_path, out_dir=tmp_path / "o", max_parallel=1)
    assert all("스위치 꺼짐" in r["결과"] for r in res) and not (tmp_path / "o").exists()
    with pytest.raises(nbc.NotebookToolError):
        nbt.start_runs(items[:1], enabled=True, root=ROOT, out_root=tmp_path, out_dir=tmp_path / "o", max_parallel=1,
                       preflight_report=_ok_preflight())


def test_estimate_seconds_needs_measurement():
    b = {"total_decisions": 1000, "budget_factor": 2.0, "total_updates": 10}
    assert nbt.estimate_seconds(b, None) is None
    assert nbt.estimate_seconds({"total_decisions": None}, {"seconds_per_decision": 0.1}) is None
    assert nbt.estimate_seconds(b, {"seconds_per_decision": 0.1, "ppo_update_s": 1.0}) == pytest.approx(210.0)
    assert nbt.fmt_duration(None) == "미정" and nbt.fmt_duration(30) == "30초"


# ---------------------------------------------------------------------------------------------- 시작·잠금·중단
def test_start_runs_with_fake_trainer_and_duplicate_refusal(tmp_path, fake_script, smoke_arm):
    out_root, out_dir = tmp_path / "learn", tmp_path / "nb11"
    items = nbt.plan([smoke_arm], root=ROOT, out_root=out_root, launch_dir=out_dir / "launches")
    assert len(items) == 1 and items[0].state["code"] == "none"
    with pytest.raises(nbc.NotebookToolError):                         # 점검 실패면 거부
        nbt.start_runs(items, enabled=True, root=ROOT, out_root=out_root, out_dir=out_dir, max_parallel=1,
                       preflight_report=nbt.Preflight(ok=False, rows=[], reasons=["test"]))
    res = nbt.start_runs(items, enabled=True, root=ROOT, out_root=out_root, out_dir=out_dir, max_parallel=1,
                         preflight_report=_ok_preflight(), command_builder=_fake_builder(fake_script))
    assert res[0]["결과"] == "시작함" and res[0]["pid"] > 0
    rec = nbt.launch_records(out_dir / "launches")[0]
    assert rec["run_name"].endswith(f"_{items[0].learn_sha}_s7") and Path(rec["spec_path"]).is_file()
    assert not list((out_dir / "launches").glob("*.lock"))              # 시작 잠금은 풀렸다
    assert _wait(lambda: not nbt.pid_alive(rec["pid"], rec["create_time"]))
    items2 = nbt.plan([smoke_arm], root=ROOT, out_root=out_root, launch_dir=out_dir / "launches")
    assert items2[0].state["code"] == "completed"
    assert any("이미 완료" in p for p in nbt.start_check(items2))
    lines = nbt.tail_lines(rec["stdout_log"], 3)
    assert lines and lines[-1].startswith("RESULT ")


def test_start_lock_blocks_concurrent_start(tmp_path, fake_script, smoke_arm):
    out_root, out_dir = tmp_path / "learn", tmp_path / "nb11"
    items = nbt.plan([smoke_arm], root=ROOT, out_root=out_root, launch_dir=out_dir / "launches")
    lock = out_dir / "launches" / f"{items[0].key}.lock"
    lock.parent.mkdir(parents=True)
    lock.write_text(json.dumps({"pid": os.getpid()}))                   # 살아 있는 다른 셀이 잡은 잠금
    res = nbt.start_runs(items, enabled=True, root=ROOT, out_root=out_root, out_dir=out_dir, max_parallel=1,
                         preflight_report=_ok_preflight(), command_builder=_fake_builder(fake_script))
    assert res[0]["결과"].startswith("거부")
    lock.write_text(json.dumps({"pid": 999999}))                        # 죽은 pid의 잠금은 치우고 시작한다
    res = nbt.start_runs(items, enabled=True, root=ROOT, out_root=out_root, out_dir=out_dir, max_parallel=1,
                         preflight_report=_ok_preflight(), command_builder=_fake_builder(fake_script))
    assert res[0]["결과"] == "시작함"
    rec = nbt.launch_records(out_dir / "launches")[0]
    assert _wait(lambda: not nbt.pid_alive(rec["pid"], rec["create_time"]))


def test_stop_run_requires_exact_confirmation(tmp_path, fake_script, smoke_arm):
    out_root, out_dir = tmp_path / "learn", tmp_path / "nb11"
    items = nbt.plan([smoke_arm], root=ROOT, out_root=out_root, launch_dir=out_dir / "launches")
    nbt.start_runs(items, enabled=True, root=ROOT, out_root=out_root, out_dir=out_dir, max_parallel=1,
                   preflight_report=_ok_preflight(), command_builder=_fake_builder(fake_script, ["--sleep", "60"]))
    rec = nbt.launch_records(out_dir / "launches")[0]
    assert nbt.pid_alive(rec["pid"], rec["create_time"])
    n, pids = nbt.running_count(out_dir / "launches")
    assert n == 1 and pids == [rec["pid"]]
    assert _wait(lambda: (Path(rec["logs_dir"]) / "metrics.jsonl").is_file())
    running = nbt.plan([smoke_arm], root=ROOT, out_root=out_root, launch_dir=out_dir / "launches")
    assert running[0].state["code"] == "running"
    assert any("이미 실행 중" in p for p in nbt.start_check(running))
    with pytest.raises(nbc.NotebookToolError):
        nbt.stop_run(rec, confirm="", launch_dir=out_dir / "launches")
    assert nbt.pid_alive(rec["pid"], rec["create_time"])
    out = nbt.stop_run(rec, confirm=rec["run_name"], launch_dir=out_dir / "launches")
    assert out["result"] in ("terminated", "killed")
    assert not nbt.pid_alive(rec["pid"], rec["create_time"])
    after = nbt.plan([smoke_arm], root=ROOT, out_root=out_root, launch_dir=out_dir / "launches")
    assert after[0].state["code"] == "stopped"
    rows = nbt.resume_rows(after)
    assert rows and rows[0]["state.pt"] == "없음" and rows[0]["재개"] == "state.pt 없음"


def test_launch_detached_survives_and_logs(tmp_path):
    script = tmp_path / "hello.py"
    script.write_text("import sys,time\nprint('hello', flush=True)\nprint('err', file=sys.stderr, flush=True)\n",
                      encoding="utf-8")
    proc = nbt.launch_detached([sys.executable, str(script)], cwd=tmp_path, log_path=tmp_path / "o" / "x.out")
    assert _wait(lambda: not nbt.pid_alive(proc["pid"], proc["create_time"]))
    text = (tmp_path / "o" / "x.out").read_text(encoding="utf-8")
    assert "hello" in text and "err" in text


def test_launch_detached_is_not_a_child_of_the_caller(tmp_path):
    """[J1a] ipykernel은 종료 때 커널의 모든 자식(재귀)을 죽인다. Windows에서 작업은 호출자의 자식이 아니어야 한다."""
    import psutil
    script = tmp_path / "sleep.py"
    script.write_text("import time\nprint('up', flush=True)\ntime.sleep(20)\n", encoding="utf-8")
    proc = nbt.launch_detached([sys.executable, str(script)], cwd=tmp_path, log_path=tmp_path / "s.out")
    try:
        assert nbt.pid_alive(proc["pid"], proc["create_time"])
        kids = {p.pid for p in psutil.Process().children(recursive=True)}
        if os.name == "nt":
            assert proc["pid"] not in kids
        assert _wait(lambda: "up" in (tmp_path / "s.out").read_text(encoding="utf-8"))
    finally:
        nbt.stop_process(proc["pid"], proc["create_time"], timeout=5)
    assert not nbt.pid_alive(proc["pid"], proc["create_time"])


# ---------------------------------------------------------------------------------------------- 꼬리 읽기와 감시
def test_jsonl_tail_offsets_partial_lines_and_bound(tmp_path):
    p = tmp_path / "m.jsonl"
    t = nbt.JsonlTail(p, maxlen=3)
    assert t.read() == 0
    p.write_text("".join(json.dumps({"i": i}) + "\n" for i in range(5)) + '{"i": 5', encoding="utf-8")
    assert t.read() == 5 and [r["i"] for r in t.rows] == [2, 3, 4]       # 최근 3행만
    with open(p, "a", encoding="utf-8") as f:
        f.write("}\nnot json\n")
    assert t.read() == 1 and t.rows[-1]["i"] == 5 and t.bad == 1
    off = t.offset
    assert t.read() == 0 and t.offset == off                            # 새 내용이 없으면 그대로
    p.write_text(json.dumps({"i": 99}) + "\n", encoding="utf-8")         # 파일이 줄면 처음부터
    assert t.read() == 1 and [r["i"] for r in t.rows] == [99]


def test_tail_lines_reads_only_the_end(tmp_path):
    p = tmp_path / "log.txt"
    p.write_text("".join(f"line {i}\n" for i in range(5000)), encoding="utf-8")
    assert nbt.tail_lines(p, 2, max_bytes=200) == ["line 4998", "line 4999"]
    assert nbt.tail_lines(tmp_path / "none.txt") == []


def _fake_run(tmp_path, rows, status="RUNNING", pid=None):
    logs = tmp_path / "logs" / "20260101_000000_240x160_3agents_gen2_B0_abcdef12_s7"
    model = tmp_path / "model" / logs.name
    logs.mkdir(parents=True)
    model.mkdir(parents=True)
    (logs / "metrics.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    (logs / "train.log").write_text("x\n", encoding="utf-8")
    (logs / "status.json").write_text(json.dumps({"state": status, "pid": pid or 999999, "update": len(rows),
                                                  "total_updates": 40,
                                                  "selected_checkpoint": str(model / "best.pt")}))
    (logs / "capacity.json").write_text(json.dumps({"trainable_params": 500, "param_ratio_vs_b0": 2.5,
                                                    "f6_warning": True, "policy_inference_s_per_decision": 0.002,
                                                    "budget": {"total_updates_overridden": True}, "updates_done": 3}))
    spec = nbt.load_arms(presets=["m2a_guidance_channels"])[0].spec
    (model / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    (model / "best.pt").write_bytes(b"x")
    (model / "last.pt").write_bytes(b"x")
    return logs


def test_watch_rows_health_curves_and_card(tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    rows = [{"mode": "train", "update": u, "total_updates": 40, "episode_count": u, "reward": float(u),
             "coverage": 0.01 * u, "entropy": 1.0, "approx_kl": 0.01, "clip_frac": 0.1, "lr": 3e-4,
             "decisions_per_s": 100.0 if u < 15 else 10.0, "update_seconds": 1.0, "policy_loss": 0.1,
             "value_loss": 0.2} for u in range(1, 21)]
    rows[5]["policy_loss"] = float("nan")
    rows.append({"mode": "eval", "update": 20, "coverage": 0.3, "d95": 1200.0, "selection": {"censored_rate": 1.0}})
    logs = _fake_run(tmp_path, rows, status="RUNNING", pid=os.getpid())
    view = nbt.RunView(label="m2a", seed=7, info_class="heuristic_guided", logs_dir=logs,
                       record={"pid": os.getpid(), "p_sha256": "f" * 64})
    assert view.refresh() == 21
    w = nbt.watch_rows([view])[0]
    assert w["상태"] == "실행 중" and w["업데이트"] == "20/40" and "d95 1200" in w["선택 평가"]
    assert w["남은 시간"] != "-" and w["메모리(MB)"] != "-"
    checks = {f["점검"] for f in nbt.health_findings(view, now=time.time())}
    assert "NaN/무한대" in checks and "처리량 급락" in checks
    stale = nbt.health_findings(view, stall_minutes=1, now=time.time() + 3600)
    assert any(f["점검"] == "로그 정지" for f in stale)
    fig = nbt.curves_figure([view])
    assert len(fig.axes) >= 6
    plt.close(fig)
    card = nbt.model_card(view)
    assert card["info_class"] == "heuristic_guided" and card["trainable_params"] == 500
    assert card["selected_checkpoint"].endswith("best.pt") and "best.pt" in card["checkpoints"]
    assert card["curve"]["best_select_d95"] == 1200.0 and card["selection"]["split"] == "val_v2"
    assert any("F6" in x for x in card["limitations"]) and any("스모크" in x for x in card["limitations"])
    assert any("heuristic_guided" in x for x in card["limitations"])
    md = nbt.card_markdown(card)
    assert "모델 카드" in md and "합성 링크" in md
    written = nbt.write_cards([card], tmp_path / "nb")
    assert {p.suffix for p in written} == {".json", ".md"}
    with pytest.raises(nbc.NotebookToolError):
        nbt.write_cards([card], tmp_path / "nb")
    nbt.write_cards([card], tmp_path / "nb", overwrite=True)


def test_watch_loop_is_bounded(tmp_path):
    logs = _fake_run(tmp_path, [{"mode": "train", "update": 1, "total_updates": 2}], pid=os.getpid())
    view = nbt.RunView(label="b0", seed=7, info_class="self", logs_dir=logs, record={"pid": os.getpid()})
    shown, slept = [], []
    n = nbt.watch_loop([view], show=lambda v: shown.append(len(v)), refresh_s=5, max_refresh=4, max_seconds=999,
                       sleep=slept.append)
    assert n == 4 and len(shown) == 4 and slept == [5.0] * 4
    (logs / "status.json").write_text(json.dumps({"state": "COMPLETED", "pid": 999999}))
    view.record = {"pid": 999999}
    n = nbt.watch_loop([view], show=lambda v: None, refresh_s=5, max_refresh=4, max_seconds=999, sleep=slept.append)
    assert n == 1                                                       # 모두 끝나면 바로 멈춘다
    assert nbt.watch_loop([view], show=lambda v: None, max_refresh=10, max_seconds=-1) == 0


# ---------------------------------------------------------------------------------------------- 점검
def test_parse_nvidia_smi_outputs():
    g = nbt.parse_gpu_query("0, NVIDIA GeForce RTX 4070, 12282, 2476, 7\n")
    assert g == [{"index": "0", "name": "NVIDIA GeForce RTX 4070", "memory_total_mib": 12282.0,
                  "memory_used_mib": 2476.0, "utilization_pct": 7.0}]
    a = nbt.parse_compute_apps("1516, [Insufficient Permissions], [N/A]\n9316, C:\\Windows\\explorer.exe, [N/A]\n"
                               "4242, C:\\x\\python.exe, 812\n")
    assert [x["pid"] for x in a] == [1516, 9316, 4242] and a[2]["used_memory_mib"] == 812.0 and a[1]["used_memory_mib"] is None


class _FakeProc:
    """psutil.Process 대역(F3 10번): 자식 프로세스를 띄우지 않고 작업 폴더·명령줄·실행 파일을 정해 둔다."""
    TABLE = {}

    def __init__(self, pid):
        if int(pid) not in self.TABLE:
            import psutil
            raise psutil.NoSuchProcess(int(pid))
        self._info = self.TABLE[int(pid)]

    def cwd(self):
        return self._info["cwd"]

    def cmdline(self):
        return self._info["cmdline"]

    def exe(self):
        return self._info["exe"]


def test_classify_gpu_apps_and_preflight(monkeypatch):
    """작업 폴더가 프로젝트 안/밖인 파이썬 프로세스를 가짜 프로세스 정보로 분류한다. 예전 시험은 실제 자식 프로세스를 tmp_path에서
    띄웠고, tmp_path가 프로젝트 안에 있으면(시험 basetemp를 프로젝트 안에 둔 경우) 기대가 틀렸다(감사 X4b 2절)."""
    import psutil
    outside = Path(ROOT.anchor) / "__f3_other_project__" / "work"          # 프로젝트 밖(존재하지 않아도 된다)
    exe = sys.executable
    _FakeProc.TABLE = {101: {"cwd": str(ROOT), "cmdline": [exe, "-m", "x"], "exe": exe},
                       102: {"cwd": str(outside), "cmdline": [exe, "-c", "pass"], "exe": exe},
                       103: {"cwd": str(outside), "cmdline": [exe, str(ROOT / "scripts" / "x.py")], "exe": exe},
                       987654: {"cwd": "C:/Windows", "cmdline": [], "exe": "C:/Windows/explorer.exe"}}
    monkeypatch.setattr(psutil, "Process", _FakeProc)
    apps = [{"pid": 101, "process_name": exe, "used_memory_mib": None},
            {"pid": 102, "process_name": exe, "used_memory_mib": 900.0},
            {"pid": 103, "process_name": exe, "used_memory_mib": 100.0},
            {"pid": 1516, "process_name": "[Insufficient Permissions]", "used_memory_mib": None},
            {"pid": 987654, "process_name": "C:/Windows/explorer.exe", "used_memory_mib": None}]
    rows = {r["pid"]: r["소속"] for r in nbt.classify_gpu_apps(apps, ROOT)}
    assert rows[101] == "이 프로젝트"                        # 작업 폴더가 프로젝트 루트
    assert rows[102] == "다른 프로젝트"                      # 작업 폴더가 프로젝트 밖
    assert rows[103] == "이 프로젝트"                        # 명령줄 경로가 프로젝트 안
    assert rows[1516] == "확인하지 못함" and rows[987654] == nbt.NOT_TRAINING
    assert nbt.classify_gpu_apps(apps[1:2], ROOT, own_pids=[102])[0]["소속"] == "이 프로젝트"
    gpu = {"gpus": [{"memory_used_mib": 3000.0}], "apps": apps}
    commit_ok = {"commit_free_gb": 40.0, "commit_limit_gb": 80.0, "source": "test"}
    pf = nbt.preflight(ROOT, n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=6, gpu=gpu,
                       commit=commit_ok, cpu_reasons=[])
    assert not pf.ok and any("다른 프로젝트의 파이썬 GPU" in r for r in pf.reasons)
    quiet = {"gpus": [{"memory_used_mib": 500.0}], "apps": []}
    pf = nbt.preflight(ROOT, n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=6, gpu=quiet,
                       commit=commit_ok, cpu_reasons=["pid 1 (unassociated python) at 99% of a core: x"])
    assert pf.ok and any("주의" in r["결과"] for r in pf.rows)
    busy_mem = {"gpus": [{"memory_used_mib": 5000.0}], "apps": []}
    assert not nbt.preflight(ROOT, n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=6, gpu=busy_mem,
                             commit=commit_ok, cpu_reasons=[]).ok
    assert not nbt.preflight(ROOT, n_to_start=2, running=0, max_parallel=4, min_commit_free_gb=30, gpu=quiet,
                             commit=commit_ok, cpu_reasons=[]).ok                       # 커밋 60 GB 필요
    assert not nbt.preflight(ROOT, n_to_start=1, running=1, max_parallel=1, min_commit_free_gb=1, gpu=quiet,
                             commit=commit_ok, cpu_reasons=[]).ok                       # 동시 실행 한도
    assert not nbt.preflight(ROOT, n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=1, gpu=quiet,
                             commit=commit_ok, cpu_reasons=["pid 2 (command mentions 'tnnls') at 50% of a core"]).ok


def test_runner_commands_parse_with_real_parsers(tmp_path):
    from sim2d_gen2.learn import run as learn_run
    from sim2d_gen2.learn.modules import bc_runner
    cmd = nbt.runner_command("core", spec_path=tmp_path / "s.json", seed=7, run_name="n", out_root=tmp_path,
                             device="cpu", python="py")
    a = learn_run.make_parser().parse_args(cmd[3:])
    assert cmd[1:3] == ["-m", "sim2d_gen2.learn.run"] and a.seed == 7 and a.run_name == "n" and a.device == "cpu"
    r = learn_run.make_parser().parse_args(nbt.runner_command("core", spec_path=tmp_path / "s.json", seed=7,
                                                              run_name="n", out_root=tmp_path, resume=True)[3:])
    assert r.resume and r.break_stale_lock
    b = bc_runner.make_parser().parse_args(nbt.runner_command("bc_runner", spec_path=tmp_path / "s.json", seed=13,
                                                              run_name="m", out_root=tmp_path)[3:])
    assert b.seed == 13 and b.run_name == "m"
    with pytest.raises(nbc.NotebookToolError):
        nbt.runner_command("bc_runner", spec_path=tmp_path, seed=7, run_name="m", out_root=tmp_path, resume=True)
    bench_src = (ROOT / "sim2d_gen2" / "learn" / "bench.py").read_text(encoding="utf-8")
    for flag in nbt.bench_command(tmp_path / "s.json", robots=4, out=tmp_path / "o.json"):
        if flag.startswith("--"):
            assert f'"{flag}"' in bench_src, flag
