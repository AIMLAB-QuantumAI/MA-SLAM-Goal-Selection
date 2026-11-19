"""스모크: CPU로 2업데이트 학습(CLI) -> 체크포인트 -> 같은 시드 재실행 비교 -> 중단·재개 비교 -> 평가 5결정 ->
``eval_suite --policy gen2:`` 한 줄 -> 로그가 기존 정규식으로 파싱됨 -> 잠금. 로봇 3대, 학습 지도 2장, 선택 지도 1장.

재개 허용 오차: 중단 없는 실행과 파라미터·학습 기록이 **비트 단위로 같아야** 한다(최대 차이 0).
"""
import json
import os
import re
import socket
from pathlib import Path

import numpy as np
import pytest
import torch

from sim2d_gen2.learn import run as learn_run
from sim2d_gen2.learn import state_io
from sim2d_gen2.learn.env_factory import load_eval_suite
from sim2d_gen2.learn.evaluate import evaluate_policy, load_policy_checkpoint
from sim2d_gen2.learn.spec_adapter import SpecAdapterError
from sim2d_gen2.learn.testing import small_spec
from sim2d_gen2.learn.trainer import RunLock, RunLockedError, train_gen2

torch.set_num_threads(2)

# copied verbatim from notebooks/07_benchmark_models.ipynb (the existing train.log readers)
TRAIN_LINE_RE = re.compile(
    r"Upd\s+(\d+)/\s*(\d+)\s*\|\s*epR\s+([-0-9.]+)\s*\|\s*cov\s+([-0-9.]+)\s*\|"
    r"\s*newFree\s+(\d+)\s*\|\s*invalid\s+(\d+)\s*\|\s*coll\s+(\d+)\s*\|"
    r"\s*pi\s+([-0-9.eE+]+)\s*\|\s*vf\s+([-0-9.eE+]+)\s*\|\s*ent\s+([-0-9.eE+]+)\s*\|"
    r"\s*kl\s+([-0-9.eE+]+)\s*\|\s*clip\s+([-0-9.eE+]+)\s*\|\s*lr\s+([-0-9.eE+]+)"
)
EVAL_LINE_RE = re.compile(
    r"Eval\s*\|\s*Upd\s+(\d+)\s*\|\s*reward\s+([-0-9.]+)\s*\|\s*coverage\s+([-0-9.]+)\s*\|"
    r"\s*steps\s+([-0-9.]+)\s*\|\s*invalid\s+([-0-9.]+)\s*\|\s*coll\s+([-0-9.]+)"
)
BEST_SAVE_LINE_RE = re.compile(r"Best model saved:\s*(\S+)\s*\|\s*coverage\s+([-0-9.]+)\s+reward\s+([-0-9.]+)")


@pytest.fixture(scope="module")
def first_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("gen2_runs")
    spec_path = root / "spec.json"
    spec_path.write_text(json.dumps(small_spec()), encoding="utf-8")
    assert learn_run.main(["--spec", str(spec_path), "--out-root", str(root), "--run-name", "run_a", "--quiet"]) == 0
    return root


def _train_rows(root: Path, name: str):
    lines = (root / "logs" / name / "metrics.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(x) for x in lines]


def _params(root: Path, name: str, file: str = "last.pt"):
    return state_io.load(root / "model" / name / file)["model_state_dict"]


def _max_diff(a, b) -> float:
    assert list(a) == list(b)
    return max(float((a[k].float() - b[k].float()).abs().max()) for k in a)


def test_training_outputs_and_log_format(first_run):
    logs, model = first_run / "logs" / "run_a", first_run / "model" / "run_a"
    status = json.loads((logs / "status.json").read_text(encoding="utf-8"))
    assert status["state"] == "COMPLETED" and status["update"] == 2
    assert status["selected_checkpoint"].endswith("best.pt")
    for f in ("best.pt", "last.pt", "state.pt", "spec.json"):
        assert (model / f).is_file(), f
    assert not (logs / "run.lock").exists()
    text = (logs / "train.log").read_text(encoding="utf-8")
    train_lines = [m.groups() for m in TRAIN_LINE_RE.finditer(text)]
    eval_lines = [m.groups() for m in EVAL_LINE_RE.finditer(text)]
    assert [int(t[0]) for t in train_lines] == [1, 2] and all(int(t[1]) == 2 for t in train_lines)
    assert [int(e[0]) for e in eval_lines] == [2]
    assert BEST_SAVE_LINE_RE.search(text)
    rows = _train_rows(first_run, "run_a")
    assert [r["mode"] for r in rows] == ["train", "train", "eval"]
    assert rows[1]["env_decisions"] == 8 and "selection" in rows[2]
    cap = json.loads((logs / "capacity.json").read_text(encoding="utf-8"))
    assert cap["trainable_params"] == cap["b0_trainable_params"] and cap["param_ratio_vs_b0"] == 1.0
    assert cap["decisions"] == 8 and cap["policy_inference_s_per_decision"] > 0
    assert cap["throughput_decisions_per_s"] > 0
    print("throughput (3 robots, small setting, rough):", round(cap["throughput_decisions_per_s"], 2),
          "decisions/s; per decision", {k: round(v, 4) for k, v in cap["per_decision_s"].items()})
    select = sorted((logs / "select").glob("upd_*.jsonl"))
    assert [p.name for p in select] == ["upd_00002.jsonl"]
    row = json.loads(select[0].read_text(encoding="utf-8").splitlines()[0])
    assert set(load_eval_suite().ROW_KEYS) <= set(row) and row["split"] == "val_v2"


def test_same_seed_gives_same_curve(first_run):
    train_gen2(small_spec(), out_root=str(first_run), run_name="run_b", console=False)
    a, b = _train_rows(first_run, "run_a"), _train_rows(first_run, "run_b")
    keys = ("policy_loss", "value_loss", "entropy", "approx_kl", "reward", "coverage", "new_free")
    for ra, rb in zip(a[:2], b[:2]):
        assert {k: ra[k] for k in keys} == {k: rb[k] for k in keys}
    diff = _max_diff(_params(first_run, "run_a"), _params(first_run, "run_b"))
    print("same seed, two runs: max parameter diff", diff)
    assert diff == 0.0


def test_stop_and_resume_matches_uninterrupted(first_run):
    out = train_gen2(small_spec(), out_root=str(first_run), run_name="run_c", stop_after_updates=1, console=False)
    assert out["status"]["state"] == "STOPPED" and not (first_run / "model" / "run_c" / "last.pt").exists()
    with pytest.raises(FileExistsError, match="--resume"):
        train_gen2(small_spec(), out_root=str(first_run), run_name="run_c", console=False)
    with pytest.raises(SpecAdapterError, match="spec_sha256"):
        train_gen2(small_spec(**{"train.ppo.lr": 1e-3}), out_root=str(first_run), run_name="run_c", resume=True,
                   console=False)
    out = train_gen2(small_spec(), out_root=str(first_run), run_name="run_c", resume=True, console=False)
    assert out["status"]["state"] == "COMPLETED"
    diff = _max_diff(_params(first_run, "run_a"), _params(first_run, "run_c"))
    print("stop at 1 + resume vs uninterrupted: max parameter diff", diff)
    assert diff == 0.0
    a, c = _train_rows(first_run, "run_a"), _train_rows(first_run, "run_c")
    assert [r["policy_loss"] for r in a if r["mode"] == "train"] == [r["policy_loss"] for r in c if r["mode"] == "train"]


def test_lock_refuses_second_start_and_recovers_stale(tmp_path):
    logs = tmp_path / "logs" / "locked"
    logs.mkdir(parents=True)
    lock = logs / "run.lock"
    lock.write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname()}), encoding="utf-8")
    with pytest.raises(RunLockedError, match="실행 중"):
        train_gen2(small_spec(), out_root=str(tmp_path), run_name="locked", console=False)
    lock.write_text(json.dumps({"pid": 2 ** 31 - 7, "host": socket.gethostname()}), encoding="utf-8")
    with pytest.raises(RunLockedError, match="break-stale-lock"):
        RunLock(lock, "locked").acquire()
    held = RunLock(lock, "locked")
    held.acquire(break_stale=True)
    assert json.loads(lock.read_text(encoding="utf-8"))["pid"] == os.getpid()
    assert list(logs.glob("run.lock.stale_*"))
    held.release()
    assert not lock.exists()
    lock.write_text(json.dumps({"pid": os.getpid(), "host": "another-host"}), encoding="utf-8")
    with pytest.raises(RunLockedError, match="다른 호스트"):
        RunLock(lock, "locked").acquire(break_stale=True)


def test_evaluate_checkpoint_five_decisions_and_eval_suite_line(first_run, tmp_path):
    best = first_run / "model" / "run_a" / "best.pt"
    policy, bundle, cfg, payload = load_policy_checkpoint(best)
    assert payload["kind"] == "best" and bundle.is_b0 and not policy.training
    rows = evaluate_policy(checkpoint=str(best), seeds=[0], max_maps=1, horizon=5)
    assert len(rows) == 1 and rows[0]["steps"] == 5 and rows[0]["censored"] is True
    h = load_eval_suite()
    assert set(h.ROW_KEYS) <= set(rows[0])
    for key in ("d95", "censored", "steps", "coverage", "collisions", "map_id", "seed", "gen2"):
        assert key in rows[0]
    with pytest.raises(RuntimeError, match="BLOCKED"):
        evaluate_policy(checkpoint=str(best), split="test_id", seeds=[0], max_maps=1, horizon=5)
    out = tmp_path / "rows.jsonl"
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", f"gen2:{best}", "--seeds", "0",
                                       "--max-maps", "1", "--agents", "3", "--horizon", "5", "--out", str(out)])
    harness_rows = h.run(args)
    assert len(harness_rows) == 1 and harness_rows[0]["policy_meta"]["kind"] == "gen2_checkpoint"
    assert harness_rows[0]["condition"].startswith("gen2|off|") and harness_rows[0]["steps"] == 5
    assert harness_rows[0]["training_seed"] == 7
    # the harness path and the learner path act the same on the same map, seed and link
    same = evaluate_policy(checkpoint=str(best), seeds=[0], max_maps=1, horizon=5,
                           condition=("legacy_equivalent", "e2e_message_arq"))
    assert same[0]["coverage_trace"] == harness_rows[0]["coverage_trace"]


def test_held_out_sets_never_enter_training(tmp_path):
    with pytest.raises(SpecAdapterError, match="F10"):
        train_gen2(small_spec(**{"course.train_set": "test_id"}), out_root=str(tmp_path), console=False)
    assert not (tmp_path / "logs").exists()
