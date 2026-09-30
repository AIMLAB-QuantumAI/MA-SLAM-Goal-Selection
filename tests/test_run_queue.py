"""Tests for scripts/run_queue.py. ``run_one`` (which launches a real train.py) is replaced by a fake that writes the
same files train.py + run_campaign would (runs/<name>_<ts>/config.json, checkpoints/campaign/<name>_<hash>/*.pth);
archiving goes through the real archive_run.archive_run against tmp directories."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, mod)
    spec.loader.exec_module(mod)
    return sys.modules[name]


run_queue = _load("run_queue")
archive_run = sys.modules["archive_run"]

HASH = "abc1234"


class FakeTrainer:
    """Stands in for run_campaign.run_one: writes a run dir, then the protected checkpoints, like the real flow."""

    def __init__(self, runs_dir, campaign_dir, fail_times=0, on_call=None):
        self.runs_dir, self.campaign_dir = Path(runs_dir), Path(campaign_dir)
        self.fail_times, self.on_call = fail_times, on_call
        self.calls = []

    def __call__(self, name, overrides, out_dir):
        self.calls.append((name, dict(overrides)))
        if self.on_call:
            self.on_call(name)
        if self.fail_times > 0:
            self.fail_times -= 1
            raise RuntimeError(f"{name}: train.py exited 1")
        run_dir = self.runs_dir / f"{name}_20260930_{len(self.calls):06d}"
        run_dir.mkdir(parents=True)
        (run_dir / "config.json").write_text(json.dumps({"run_name": name, **overrides}), encoding="utf-8")
        (Path(out_dir) / f"{name}.log").write_text(f"stdout of {name}", encoding="utf-8")  # run_one's capture
        protected = self.campaign_dir / f"{name}_{HASH}"
        protected.mkdir(parents=True, exist_ok=True)
        for kind in ("best", "last"):
            (protected / f"{kind}_masked_ippo_frontier.pth").write_bytes(f"{name}-{kind}".encode())
        return {"immutable_dir": str(protected)}


@pytest.fixture(autouse=True)
def _nothing_leaks_into_the_real_folders():
    """Every Queue here must be pointed at tmp dirs; a missing logs_dir/model_dir argument would write into the repo."""
    watched = [ROOT / "logs", ROOT / "model", ROOT / "runs"]
    before = {d: set(p.name for p in d.iterdir()) if d.is_dir() else set() for d in watched}
    yield
    for d in watched:
        new = (set(p.name for p in d.iterdir()) if d.is_dir() else set()) - before[d]
        assert not new, f"test wrote into {d}: {sorted(new)}"


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(archive_run, "git_short_hash", lambda: HASH)
    monkeypatch.setattr(archive_run, "LOGS_DIR", tmp_path / "logs")
    dirs = {k: tmp_path / k for k in ("runs", "campaign", "model", "out", "logs")}
    for d in dirs.values():
        d.mkdir()
    dirs["queue"] = tmp_path / "queue.json"
    return dirs


def _write_queue(path, names, **common):
    path.write_text(json.dumps([{"run_name": n, **common} for n in names]), encoding="utf-8")


def _make_queue(env, trainer, **kw):
    sleeps = kw.pop("sleeps", [])
    return run_queue.Queue(env["queue"], env["out"], env["model"], campaign_dir=env["campaign"], runs_dir=env["runs"],
                           logs_dir=env["logs"], run_one=trainer, git_hash=lambda: HASH, sleep=sleeps.append, **kw)


def _archive_of(env, run_name):
    """The model/ folder whose manifest belongs to ``run_name``."""
    found = [d for d in env["model"].iterdir()
             if json.loads((d / "manifest.json").read_text(encoding="utf-8"))["config"]["run_name"] == run_name]
    assert len(found) == 1, found
    return found[0]


def _records(env):
    path = env["out"] / "queue_manifest.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


# ------------------------------------------------------------------------------------------------------ pure helpers
def test_load_queue_rejects_missing_and_duplicate_run_names(tmp_path):
    p = tmp_path / "q.json"
    p.write_text(json.dumps([{"seed": 7}]), encoding="utf-8")
    with pytest.raises(ValueError, match="no run_name"):
        run_queue.load_queue(p)
    p.write_text(json.dumps([{"run_name": "a"}, {"run_name": "a"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        run_queue.load_queue(p)
    p.write_text(json.dumps({"run_name": "a"}), encoding="utf-8")
    with pytest.raises(ValueError, match="JSON list"):
        run_queue.load_queue(p)


def test_is_archived_matches_the_exact_run_name_whatever_the_folder_is_called(tmp_path):
    new = tmp_path / "20260930_101500_246x146_64agents_large64_C0_mesh"
    old = tmp_path / "large4_5x5_local_v2_seed7_2000upd_2a0a765"          # pre-2026-09-30 folder name
    half = tmp_path / "20260930_111500_246x146_64agents_large64_C3"
    for d in (new, old, half):
        d.mkdir()
    (new / "manifest.json").write_text(json.dumps({"config": {"run_name": "large64_C0_mesh"}}), encoding="utf-8")
    (old / "manifest.json").write_text(json.dumps({"label": "large64_C0", "config": {"run_name": "x"}}), encoding="utf-8")
    assert run_queue.is_archived("large64_C0_mesh", tmp_path)
    assert run_queue.is_archived("large64_C0", tmp_path)          # matched through the legacy label
    assert not run_queue.is_archived("large64_C0_me", tmp_path)   # exact match only
    assert not run_queue.is_archived("large64_C3", tmp_path)      # half-written archive (no manifest) does not count


def test_next_pending_skips_finished_and_archived_entries(tmp_path):
    (tmp_path / "20260930_000000_50x30_4agents_b").mkdir()
    (tmp_path / "20260930_000000_50x30_4agents_b" / "manifest.json").write_text(
        json.dumps({"config": {"run_name": "b"}}), encoding="utf-8")
    entries = [{"run_name": n} for n in ("a", "b", "c")]
    assert run_queue.next_pending(entries, [], tmp_path)["run_name"] == "a"
    assert run_queue.next_pending(entries, ["a"], tmp_path)["run_name"] == "c"
    assert run_queue.next_pending(entries, ["a", "c"], tmp_path) is None


def test_find_run_dir_matches_exactly_and_prefers_the_newest(tmp_path):
    for name in ("large64_C0_20260930_030000", "large64_C0_mesh_20260930_040000", "large64_C0_20260930_050000"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "config.json").write_text("{}", encoding="utf-8")
    newest = tmp_path / "large64_C0_20260930_050000" / "config.json"
    older = tmp_path / "large64_C0_20260930_030000" / "config.json"
    import os
    os.utime(older, (1_000, 1_000))
    os.utime(newest, (2_000, 2_000))
    assert run_queue.find_run_dir("large64_C0", 0.0, tmp_path).name == "large64_C0_20260930_050000"
    with pytest.raises(FileNotFoundError):
        run_queue.find_run_dir("large64_C0", 5_000.0, tmp_path)


def test_parse_nvidia_smi_returns_free_mib_or_none():
    assert run_queue.parse_nvidia_smi("12288, 3964\n") == 12288 - 3964
    assert run_queue.parse_nvidia_smi("[N/A], [N/A]") is None
    assert run_queue.parse_nvidia_smi("") is None


# ----------------------------------------------------------------------------------------------------- queue behaviour
def test_queue_trains_and_archives_every_entry_into_model_dir(env):
    _write_queue(env["queue"], ["r1", "r2"], seed=7)
    trainer = FakeTrainer(env["runs"], env["campaign"])
    finished = _make_queue(env, trainer).run()
    assert finished == ["r1", "r2"] and [c[0] for c in trainer.calls] == ["r1", "r2"]
    assert trainer.calls[0][1] == {"seed": 7}  # run_name is not passed through as a train.py override
    for i, name in enumerate(("r1", "r2"), start=1):
        shared = f"20260930_{i:06d}_50x30_4agents_{name}"                   # the run_naming name
        dest = env["model"] / shared
        assert (dest / "best_masked_ippo_frontier.pth").read_bytes() == f"{name}-best".encode()
        assert json.loads((dest / "manifest.json").read_text(encoding="utf-8"))["label"] == name
        assert (env["logs"] / shared / "stdout.log").read_text(encoding="utf-8") == f"stdout of {name}"
        assert not (env["out"] / f"{name}.log").exists()                    # moved out of the queue folder
    assert [r["status"] for r in _records(env)] == ["archived", "archived"]
    assert [r["name"] for r in _records(env)] == ["20260930_000001_50x30_4agents_r1", "20260930_000002_50x30_4agents_r2"]


def test_a_failed_run_is_retried_once_then_succeeds(env):
    _write_queue(env["queue"], ["r1"])
    trainer = FakeTrainer(env["runs"], env["campaign"], fail_times=1)
    sleeps = []
    _make_queue(env, trainer, sleeps=sleeps, retry_wait_s=123.0).run()
    assert len(trainer.calls) == 2 and sleeps == [123.0]
    assert [r["status"] for r in _records(env)] == ["archived"]


def test_a_run_that_fails_twice_is_recorded_and_the_queue_moves_on(env):
    _write_queue(env["queue"], ["bad", "good"])
    trainer = FakeTrainer(env["runs"], env["campaign"], fail_times=2)
    finished = _make_queue(env, trainer).run()
    assert finished == ["bad", "good"]
    assert [(r["run_name"], r["status"]) for r in _records(env)] == [("bad", "failed"), ("good", "archived")]


def test_stop_file_prevents_the_next_run(env):
    _write_queue(env["queue"], ["r1", "r2"])
    trainer = FakeTrainer(env["runs"], env["campaign"], on_call=lambda name: (env["out"] / "STOP").touch())
    finished = _make_queue(env, trainer).run()
    assert finished == ["r1"] and [c[0] for c in trainer.calls] == ["r1"]


def test_waits_for_gpu_memory_before_starting(env):
    _write_queue(env["queue"], ["r1"])
    readings = iter([1_000, 9_000])
    sleeps = []
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer, sleeps=sleeps, min_free_gpu_mib=7_500, poll_s=60.0,
                free_mib=lambda: next(readings)).run()
    assert sleeps == [60.0] and len(trainer.calls) == 1


def test_protected_but_unarchived_run_is_archived_without_retraining(env):
    _write_queue(env["queue"], ["r1"])
    FakeTrainer(env["runs"], env["campaign"])("r1", {}, env["out"])  # an earlier session trained + protected it
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert trainer.calls == []
    assert (_archive_of(env, "r1") / "manifest.json").exists()


def test_a_commit_during_training_does_not_break_archiving(env):
    """run_one protects the checkpoints under the commit at the END of training; the queue must archive from there
    even though the commit it saw at the start was different (e.g. a documentation commit made mid-run)."""
    _write_queue(env["queue"], ["r1"])
    trainer = FakeTrainer(env["runs"], env["campaign"])           # protects under HASH
    sleeps = []
    queue = run_queue.Queue(env["queue"], env["out"], env["model"], campaign_dir=env["campaign"], runs_dir=env["runs"],
                            logs_dir=env["logs"], run_one=trainer, git_hash=lambda: "0ld5tar", sleep=sleeps.append)
    queue.run()
    assert len(trainer.calls) == 1 and sleeps == []               # archived on the first attempt, no retry wait
    records = _records(env)
    assert [r["status"] for r in records] == ["archived"]
    assert records[0]["protected_dir"].endswith(f"r1_{HASH}")
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"


def test_already_archived_entries_are_skipped_on_restart(env):
    _write_queue(env["queue"], ["r1", "r2"])
    _make_queue(env, FakeTrainer(env["runs"], env["campaign"])).run()
    trainer = FakeTrainer(env["runs"], env["campaign"])
    assert _make_queue(env, trainer).run() == [] and trainer.calls == []


def test_waits_until_the_other_job_is_gone_for_settle_checks_in_a_row(env):
    _write_queue(env["queue"], ["r1"])
    seen = iter([["123 python train_v7_stage1.py"], [], ["124 python train_v7_stage1.py"], [], []])
    sleeps = []
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer, sleeps=sleeps, poll_s=60.0, wait_for_exit=["gate_a_260928"], settle_checks=2,
                processes=lambda patterns: next(seen)).run()
    assert len(trainer.calls) == 1
    assert sleeps == [60.0] * 4  # busy, clear(1/2), busy again -> reset, clear(1/2), clear(2/2) -> start


def test_waits_until_another_queues_lock_path_is_gone(env, tmp_path):
    _write_queue(env["queue"], ["r1"])
    lock = tmp_path / "queue.lock"
    lock.mkdir()
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        if lock.exists():
            lock.rmdir()

    trainer = FakeTrainer(env["runs"], env["campaign"])
    q = run_queue.Queue(env["queue"], env["out"], env["model"], campaign_dir=env["campaign"], runs_dir=env["runs"],
                        logs_dir=env["logs"], run_one=trainer, git_hash=lambda: HASH, sleep=sleep,
                        wait_for_absent=[lock], settle_checks=1)
    q.run()
    assert len(sleeps) == 1 and len(trainer.calls) == 1


def test_stop_while_waiting_for_other_jobs_starts_nothing(env):
    _write_queue(env["queue"], ["r1"])
    trainer = FakeTrainer(env["runs"], env["campaign"])

    def busy_then_stop(patterns):
        (env["out"] / "STOP").touch()
        return ["123 other job"]

    _make_queue(env, trainer, wait_for_exit=["x"], processes=busy_then_stop).run()
    assert trainer.calls == []


def test_cmdline_matches_script_path_tokens_but_not_watcher_command_strings():
    fga = ["bash.exe", "logs/gate_a_260928/code_snapshot/scripts/training/run_gate_a_queue_260928.sh", "gate_a"]
    trainer = ["python.exe", "logs/gate_a_260928/code_snapshot/scripts/training/train_v7_stage1.py", "--epochs", "100"]
    watcher = ["bash.exe", "-c", "until grep -q QUEUE_DONE /c/x/logs/gate_a_260928/driver.log; do sleep 30; done"]
    launcher = ["powershell.exe", "-Command", "&", "python.exe", "scripts/run_queue.py", "--wait-for-exit", "gate_a_260928"]
    assert run_queue.cmdline_matches(fga, ["gate_a_260928"])
    assert run_queue.cmdline_matches(trainer, ["gate_a_260928"])
    assert not run_queue.cmdline_matches(watcher, ["gate_a_260928"])
    assert not run_queue.cmdline_matches(launcher, ["gate_a_260928"])


def test_matching_processes_finds_other_processes_but_not_the_runner_itself(tmp_path):
    import subprocess
    import time as _time

    marker = f"qmarker{_time.time_ns()}"
    script = tmp_path / f"{marker}.py"
    script.write_text("import time; time.sleep(30)\n", encoding="utf-8")
    child = subprocess.Popen([sys.executable, str(script)])
    runner_like = subprocess.Popen([sys.executable, str(script), "run_queue.py"])
    try:
        deadline = _time.time() + 10
        found = []
        while _time.time() < deadline:
            found = run_queue.matching_processes([marker])
            if found:
                break
            _time.sleep(0.2)
        pids = {int(line.split()[0]) for line in found}
        assert child.pid in pids or any(marker in line for line in found)
        assert runner_like.pid not in pids  # its command line mentions run_queue.py, like the launcher's does
    finally:
        import psutil

        for proc in (child, runner_like):  # a venv python.exe is a launcher with the real interpreter as its child
            for sub in psutil.Process(proc.pid).children(recursive=True):
                sub.kill()
            proc.kill()


def test_queue_file_is_reread_so_entries_added_mid_run_are_picked_up(env):
    _write_queue(env["queue"], ["r1"])

    def append_entry(name):
        if name == "r1":
            _write_queue(env["queue"], ["r1", "r2_added_later"])

    trainer = FakeTrainer(env["runs"], env["campaign"], on_call=append_entry)
    assert _make_queue(env, trainer).run() == ["r1", "r2_added_later"]
