"""Tests for scripts/run_queue.py. ``run_one`` (which launches a real train.py) is replaced by a fake that writes the
same files train.py + run_campaign would (runs/<name>_<ts>/config.json, checkpoints/campaign/<name>_<hash>/*.pth);
archiving goes through the real archive_run.archive_run against tmp directories."""
import dataclasses
import hashlib
import importlib.util
import json
import re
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
run_campaign = sys.modules["run_campaign"]

import train  # noqa: E402 -- repo root is already on sys.path (tests/conftest.py)

HASH = "abc1234"
LARGE64_QUEUE = json.loads((ROOT / "docs" / "large_scale" / "campaign_large64_queue.json").read_text(encoding="utf-8"))


def _queue_entry(run_name):
    return next(e for e in LARGE64_QUEUE if e["run_name"] == run_name)


def _train_config(run_name, overrides):
    """A run's config.json exactly as train.py writes it (``dataclasses.asdict(PPOConfig)``) for ``overrides``,
    round-tripped through the same CLI args ``run_campaign._train_args`` builds and train.py's own parser -- so a
    mismatch test exercises the real key names and the real ``--*-json`` string encoding, not a guess at them."""
    args = run_campaign._train_args(run_name, overrides)
    return dataclasses.asdict(train.parse_args(args))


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
        return {"immutable_dir": str(protected), "git_commit": HASH}  # matches the real run_one: the commit at the
        # end of training, which may differ from the caller's git_hash() if HEAD moved mid-run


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


@pytest.mark.parametrize("run_name", [
    "large16_actuator_seed7_2000upd",  # fault-json
    "large64_C3_seed7_2000upd",        # reward-json
    "large64_meshlos_seed7_2000upd",   # comm-json
])
def test_config_mismatches_is_empty_for_real_queue_entries_against_their_own_config(run_name):
    """A config.json built exactly the way train.py writes it, from a real tonight's-queue entry's own overrides,
    must never be reported as a mismatch against those same overrides -- a false positive here would wrongly fail
    a run that was never touched."""
    entry = _queue_entry(run_name)
    overrides = {k: v for k, v in entry.items() if k != "run_name"}
    config = _train_config(run_name, overrides)
    assert run_queue.config_mismatches(config, overrides) == []


def test_config_mismatches_flags_a_changed_json_override():
    entry = _queue_entry("large64_C3_seed7_2000upd")
    old_overrides = {k: v for k, v in entry.items() if k != "run_name"}
    config = _train_config(entry["run_name"], old_overrides)
    changed = dict(old_overrides, **{"reward-json": {"team_scaling_mode": "mean"}})
    assert run_queue.config_mismatches(config, changed) == ["reward-json"]


def test_config_mismatches_flags_a_changed_map_tiles():
    """"map-tiles" has no single config.json field of its own (it becomes map_tiles_x/map_tiles_y/map_width/
    map_height in train.py's parse_args) -- it is compared against map_tiles_x/map_tiles_y directly, mirroring
    train.py's own "TXxTY" parsing."""
    entry = _queue_entry("large64_C3_seed7_2000upd")
    old_overrides = {k: v for k, v in entry.items() if k != "run_name"}
    config = _train_config(entry["run_name"], old_overrides)
    tiles_changed = dict(old_overrides, **{"map-tiles": "3x3"})
    assert run_queue.config_mismatches(config, tiles_changed) == ["map-tiles"]
    tiles_unchanged = dict(old_overrides, **{"map-tiles": "5x5"})
    assert run_queue.config_mismatches(config, tiles_unchanged) == []


def test_config_mismatches_skips_map_tiles_it_cannot_parse_or_that_the_config_lacks():
    entry = _queue_entry("large64_C3_seed7_2000upd")
    old_overrides = {k: v for k, v in entry.items() if k != "run_name"}
    config = _train_config(entry["run_name"], old_overrides)
    # a value that does not parse as train.py's own simple "TXxTY" rule is skipped, never guessed at
    weird = dict(old_overrides, **{"map-tiles": "not-a-size"})
    assert run_queue.config_mismatches(config, weird) == []
    # a config missing map_tiles_x/map_tiles_y (e.g. a very old config.json) is also skipped, not guessed at
    stripped_config = {k: v for k, v in config.items() if k not in ("map_tiles_x", "map_tiles_y")}
    changed = dict(old_overrides, **{"map-tiles": "3x3"})
    assert run_queue.config_mismatches(stripped_config, changed) == []


def test_config_mismatches_flags_a_json_override_the_entry_no_longer_passes():
    """A JSON-override option (reward/fault/comm/robot-limits-json) present in the folder's own config.json but
    absent from the entry's current overrides means the run that folder holds was trained with something this
    entry no longer requests -- that must be reported too, not just a changed value for a key both sides pass."""
    entry = _queue_entry("large64_C3_seed7_2000upd")
    old_overrides = {k: v for k, v in entry.items() if k != "run_name"}  # includes reward-json
    config = _train_config(entry["run_name"], old_overrides)
    new_overrides = {k: v for k, v in old_overrides.items() if k != "reward-json"}
    assert run_queue.config_mismatches(config, new_overrides) == ["reward-json"]


def test_config_mismatches_does_not_flag_an_absent_json_override_when_the_config_field_is_empty():
    entry = _queue_entry("large64_C0_seed7_2000upd")  # no reward/fault/comm/robot-limits-json override at all
    overrides = {k: v for k, v in entry.items() if k != "run_name"}
    config = _train_config(entry["run_name"], overrides)
    assert run_queue.config_mismatches(config, overrides) == []
    # an override explicitly set to an empty JSON object must not count as "the folder holds a real override"
    # either, once the entry stops passing it
    overrides_with_empty = dict(overrides, **{"reward-json": {}})
    config_empty = _train_config(entry["run_name"], overrides_with_empty)
    without_it = {k: v for k, v in overrides_with_empty.items() if k != "reward-json"}
    assert run_queue.config_mismatches(config_empty, without_it) == []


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
    # the manifest keeps both: the commit seen at the start (identifies the train.py code that actually ran) and the
    # commit run_one reports at the end (which is what the protected checkpoints are actually keyed by)
    assert records[0]["git_commit_start"] == "0ld5tar" and records[0]["git_commit"] == HASH
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"


def test_manifest_falls_back_to_the_start_hash_when_run_one_reports_no_commit(env):
    """A ``run_one`` that (like some fakes, or a dry run) returns no ``git_commit`` must not leave the manifest
    without one -- fall back to the hash seen at the start of the run."""
    _write_queue(env["queue"], ["r1"])
    trainer = FakeTrainer(env["runs"], env["campaign"])

    def no_commit(name, overrides, out_dir):
        result = trainer(name, overrides, out_dir)
        result.pop("git_commit", None)
        return result

    _make_queue(env, no_commit).run()
    records = _records(env)
    assert records[0]["git_commit_start"] == HASH and records[0]["git_commit"] == HASH


def test_already_protected_is_found_even_if_head_moved_since_protecting(env):
    """The pre-check for 'trained and protected but not archived' must not be keyed to the *current* commit -- an
    earlier session may have protected checkpoints under an older HEAD, and HEAD can move (e.g. a documentation
    commit) before this queue process (re)starts."""
    import os

    _write_queue(env["queue"], ["r1"])
    FakeTrainer(env["runs"], env["campaign"])("r1", {}, env["out"])  # an earlier session trained + protected it
    run_dir = next(env["runs"].glob("r1_*"))
    protected = env["campaign"] / f"r1_{HASH}"
    os.utime(run_dir / "config.json", (1_000, 1_000))
    for p in protected.glob("*.pth"):
        os.utime(p, (2_000, 2_000))  # checkpoints newer than the run's own config.json: protecting finished
    trainer = FakeTrainer(env["runs"], env["campaign"])
    queue = run_queue.Queue(env["queue"], env["out"], env["model"], campaign_dir=env["campaign"], runs_dir=env["runs"],
                            logs_dir=env["logs"], run_one=trainer, git_hash=lambda: "headmovedsince", sleep=lambda s: None)
    queue.run()
    assert trainer.calls == []  # not retrained
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"
    # the manifest must record the commit the recovered checkpoints are actually keyed by (HASH, read back from the
    # protected folder's own name), not "headmovedsince" -- the commit this queue process merely happens to be
    # checked out to while re-checking, which never trained anything here. git_commit_start is unknown here: this
    # process never trained r1 itself (an earlier session did), so it has no record of what HEAD was when that
    # training actually began, and must not report today's HEAD as if it were that
    records = _records(env)
    assert records[0]["git_commit"] == HASH and records[0]["git_commit_start"] is None


def test_a_run_that_crashed_before_protecting_is_retrained(env):
    """A checkpoint directory whose own checkpoints predate the only ``runs/r1_*`` folder's ``config.json``
    cannot be paired with anything (:meth:`Queue._pair_run_dir` requires the run dir's ``config.json`` to be no
    LATER than the protection's oldest checkpoint) -- under the old rule this was phrased as "checkpoint mtime
    older than the newest config.json"; explicit pairing reaches the same retrain outcome by finding no pairable
    run dir at all for this (complete but unpaired) protection, and sets it aside instead of leaving it in place."""
    import os

    _write_queue(env["queue"], ["r1"])
    trainer = FakeTrainer(env["runs"], env["campaign"])
    trainer("r1", {}, env["out"])  # an earlier, finished + protected attempt (call 1)
    run_dir = next(env["runs"].glob("r1_*"))
    protected = env["campaign"] / f"r1_{HASH}"
    os.utime(run_dir / "config.json", (2_000, 2_000))
    for p in protected.glob("*.pth"):
        os.utime(p, (1_000, 1_000))  # older than the run's own config.json: this attempt crashed before protecting
    _make_queue(env, trainer).run()
    assert len(trainer.calls) == 2  # retrained (call 2), not silently archived from the stale checkpoint
    assert list(env["campaign"].glob("r1_*__unpaired_*"))  # the unpairable complete protection was set aside


def test_recovers_complete_protection_paired_with_its_older_run_dir_despite_a_later_crashed_attempt(env):
    """A COMPLETE, unarchived protection must stay findable even after a LATER
    attempt wrote a newer ``config.json`` and then crashed before protecting -- archived from the protection's own
    (older) paired run dir, never retrained, and the manifest's ``run_dir`` is that paired one, not the later
    attempt's."""
    import os

    _write_queue(env["queue"], ["r1"])
    trainer = FakeTrainer(env["runs"], env["campaign"])
    trainer("r1", {}, env["out"])  # attempt 1: finished + protected
    old_run_dir = next(env["runs"].glob("r1_*"))
    protected = env["campaign"] / f"r1_{HASH}"
    os.utime(old_run_dir / "config.json", (1_000, 1_000))
    for p in protected.glob("*.pth"):
        os.utime(p, (2_000, 2_000))
    # attempt 2: a fresh runs/ dir with a newer config.json, then crashed before protecting anything
    new_run_dir = env["runs"] / "r1_20260930_999999"
    new_run_dir.mkdir(parents=True)
    (new_run_dir / "config.json").write_text(json.dumps({"run_name": "r1"}), encoding="utf-8")
    os.utime(new_run_dir / "config.json", (3_000, 3_000))  # newer than the protection's own checkpoints

    trainer2 = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer2).run()
    assert trainer2.calls == []  # not retrained
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"
    records = _records(env)
    assert records[0]["run_dir"].replace("\\", "/").endswith(old_run_dir.name)  # the paired (older) run dir


def test_complete_protection_with_no_run_dir_at_all_is_set_aside_as_unpaired_and_retrained(env):
    """A complete protection whose ``runs/`` entry is entirely missing (e.g. pruned) cannot be archived
    correctly -- nothing records which run produced it -- so it must be set aside (never deleted) before retraining,
    not left in place where it would trip ``run_one``'s own "already protected" refusal."""
    _write_queue(env["queue"], ["r1"])
    protected = env["campaign"] / f"r1_{HASH}"
    protected.mkdir(parents=True)
    for kind in ("best", "last"):
        (protected / f"{kind}_masked_ippo_frontier.pth").write_bytes(f"stale-{kind}".encode())
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert len(trainer.calls) == 1  # retrained
    unpaired = list(env["campaign"].glob("r1_*__unpaired_*"))
    assert len(unpaired) == 1
    assert (unpaired[0] / "best_masked_ippo_frontier.pth").read_bytes() == b"stale-best"  # renamed, not deleted
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"  # the fresh copy


def _protect_with_marker(protected, started_at, mtime):
    """A complete protection as the current run_campaign.run_one writes it: both files plus protected.json."""
    import os

    protected.mkdir(parents=True)
    hashes = {}
    for kind in ("best", "last"):
        p = protected / f"{kind}_masked_ippo_frontier.pth"
        p.write_bytes(f"marked-{kind}".encode())
        os.utime(p, (mtime, mtime))
        hashes[kind] = run_campaign._sha256(p)
    marker = {"run_name": "r1", "git_commit": HASH, "sha256": hashes, "train_started_at": started_at}
    (protected / "protected.json").write_text(json.dumps(marker), encoding="utf-8")


def _old_run_dir(env, name, config_mtime):
    import os

    run_dir = env["runs"] / name
    run_dir.mkdir(parents=True)
    (run_dir / "config.json").write_text(json.dumps({"run_name": "r1"}), encoding="utf-8")
    os.utime(run_dir / "config.json", (config_mtime, config_mtime))
    return run_dir


def test_marker_start_time_keeps_an_earlier_run_dir_from_being_taken_for_a_removed_producer(env):
    """The run dir that produced a marked protection was removed, but an EARLIER run dir of the same name remains:
    its config.json predates the marker's train_started_at, so it is not paired; the protection is set aside as
    unpaired and the entry is retrained, instead of archiving these checkpoints with another run's logs."""
    _write_queue(env["queue"], ["r1"])
    _old_run_dir(env, "r1_20260929_000001", 1_000)
    _protect_with_marker(env["campaign"] / f"r1_{HASH}", started_at=3_000.0, mtime=5_000)
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert len(trainer.calls) == 1  # retrained
    unpaired = list(env["campaign"].glob("r1_*__unpaired_*"))
    assert len(unpaired) == 1
    assert (unpaired[0] / "best_masked_ippo_frontier.pth").read_bytes() == b"marked-best"  # renamed, not deleted


def test_marker_start_time_pairs_the_producer_over_an_earlier_run_dir(env):
    """With both the producing run dir (config.json written after train_started_at) and an earlier run dir present,
    the producer is paired and archived without retraining."""
    _write_queue(env["queue"], ["r1"])
    _old_run_dir(env, "r1_20260929_000001", 1_000)
    producer = _old_run_dir(env, "r1_20260929_000002", 3_010)
    _protect_with_marker(env["campaign"] / f"r1_{HASH}", started_at=3_000.0, mtime=5_000)
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert trainer.calls == []  # not retrained
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"marked-best"
    assert _records(env)[0]["run_dir"].replace("\\", "/").endswith(producer.name)


def test_two_complete_protections_of_the_same_name_use_the_newest_pairable_one(env):
    """When two COMPLETE, unarchived protections exist for the same run name (e.g. left over from two separate
    manual/queue sessions), the one archived is the newest by checkpoint mtime among those that ARE pairable, not
    simply the newest folder."""
    import os

    _write_queue(env["queue"], ["r1"])
    older_run = env["runs"] / "r1_20260930_000001"
    older_run.mkdir(parents=True)
    (older_run / "config.json").write_text(json.dumps({"run_name": "r1"}), encoding="utf-8")
    os.utime(older_run / "config.json", (1_000, 1_000))
    older_protected = env["campaign"] / "r1_olderhash"
    older_protected.mkdir(parents=True)
    for kind in ("best", "last"):
        p = older_protected / f"{kind}_masked_ippo_frontier.pth"
        p.write_bytes(f"older-{kind}".encode())
        os.utime(p, (2_000, 2_000))

    newer_run = env["runs"] / "r1_20260930_000002"
    newer_run.mkdir(parents=True)
    (newer_run / "config.json").write_text(json.dumps({"run_name": "r1"}), encoding="utf-8")
    os.utime(newer_run / "config.json", (3_000, 3_000))
    newer_protected = env["campaign"] / "r1_newerhash"
    newer_protected.mkdir(parents=True)
    for kind in ("best", "last"):
        p = newer_protected / f"{kind}_masked_ippo_frontier.pth"
        p.write_bytes(f"newer-{kind}".encode())
        os.utime(p, (4_000, 4_000))

    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert trainer.calls == []  # neither protection is retrained
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"newer-best"


def test_crash_between_checkpoint_copies_leaves_a_finalized_first_checkpoint_and_a_partial_second(env):
    """``run_campaign.run_one`` now copies each checkpoint to a temp ``.partial`` sibling, hash-verifies it,
    then ``os.replace()``s it onto the final name -- one file at a time. A crash between the two (``best``
    finalized, ``last`` only a leftover ``.partial``) must not be mistaken for a completed protection -- it must be
    quarantined and retrained, the same as any other incomplete folder, and the leftover ``.partial`` must never be
    treated as a checkpoint anywhere."""
    _write_queue(env["queue"], ["r1"])
    stale = env["campaign"] / f"r1_{HASH}"
    stale.mkdir(parents=True)
    (stale / "best_masked_ippo_frontier.pth").write_bytes(b"stale-best")  # finalized before the crash
    (stale / "last_masked_ippo_frontier.pth.partial").write_bytes(b"stale-last-partial")  # crash before the replace
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert len(trainer.calls) == 1  # retrained: this folder is not a completed protection
    quarantined = list(env["campaign"].glob("r1_*__incomplete_*"))
    assert len(quarantined) == 1
    assert (quarantined[0] / "best_masked_ippo_frontier.pth").read_bytes() == b"stale-best"
    assert (quarantined[0] / "last_masked_ippo_frontier.pth.partial").read_bytes() == b"stale-last-partial"
    assert (_archive_of(env, "r1") / "last_masked_ippo_frontier.pth").read_bytes() == b"r1-last"


def test_a_failed_archive_after_protecting_is_retried_without_retraining(env):
    """If ``_archive`` raises after ``run_one`` already protected the checkpoints, attempt 2 must reuse that
    protected directory (``self._protected[name]``) instead of training ``name`` again."""
    _write_queue(env["queue"], ["r1"])
    trainer = FakeTrainer(env["runs"], env["campaign"])
    archive_calls = []

    def flaky_archive(*args, **kwargs):
        archive_calls.append(1)
        if len(archive_calls) == 1:
            raise RuntimeError("disk full")
        return archive_run.archive_run(*args, **kwargs)

    sleeps = []
    queue = run_queue.Queue(env["queue"], env["out"], env["model"], campaign_dir=env["campaign"], runs_dir=env["runs"],
                            logs_dir=env["logs"], run_one=trainer, archive=flaky_archive, git_hash=lambda: HASH,
                            sleep=sleeps.append)
    queue.run()
    assert len(trainer.calls) == 1 and len(archive_calls) == 2  # one train, one failed + one retried archive
    assert [r["status"] for r in _records(env)] == ["archived"]
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"


def test_same_process_retry_after_head_move_keeps_the_original_start_hash(env):
    """Same setup as above (a failed archive retried without retraining), but HEAD moves between the two attempts.
    git_commit_start must stay the commit this process actually saw when IT started training r1 (remembered in
    self._start_hash), and git_commit must stay the protected folder's own hash -- neither may drift to whatever
    HEAD the retry happens to see."""
    _write_queue(env["queue"], ["r1"])
    trainer = FakeTrainer(env["runs"], env["campaign"])
    archive_calls = []

    def flaky_archive(*args, **kwargs):
        archive_calls.append(1)
        if len(archive_calls) == 1:
            raise RuntimeError("disk full")
        return archive_run.archive_run(*args, **kwargs)

    # the queue's own start-of-run log line reads the hash once before r1 is even started; the training attempt
    # reads it again right before calling run_one -- everything after that (a retry re-checking, or logging a
    # failure) sees HEAD having since moved on
    hashes = iter(["beforestart", "startcommit"])

    def git_hash():
        return next(hashes, "movedcommit")

    queue = run_queue.Queue(env["queue"], env["out"], env["model"], campaign_dir=env["campaign"], runs_dir=env["runs"],
                            logs_dir=env["logs"], run_one=trainer, archive=flaky_archive, git_hash=git_hash,
                            sleep=lambda s: None)
    queue.run()
    assert len(trainer.calls) == 1 and len(archive_calls) == 2
    records = _records(env)
    assert [r["status"] for r in records] == ["archived"]
    assert records[0]["git_commit_start"] == "startcommit"
    assert records[0]["git_commit"] == HASH


def test_protected_dir_with_only_best_checkpoint_is_not_a_completed_protection(env):
    """``run_campaign.run_one`` copies best THEN last and raises if either source is missing, so a completed
    protection always has both files. A folder holding only ``best_*.pth`` means protecting was cut short partway
    through -- it must not be archived as if the run were done; the run must be retrained."""
    _write_queue(env["queue"], ["r1"])
    partial = env["campaign"] / f"r1_{HASH}"
    partial.mkdir(parents=True)
    (partial / "best_masked_ippo_frontier.pth").write_bytes(b"stale-best-only")
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert len(trainer.calls) == 1  # retrained: a best-only folder is not a completed protection
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"  # the fresh copy
    assert (_archive_of(env, "r1") / "last_masked_ippo_frontier.pth").read_bytes() == b"r1-last"
    # the stale, incomplete folder is set aside rather than deleted, and no longer matches the candidate pattern
    quarantined = list(env["campaign"].glob("r1_*__incomplete_*"))
    assert len(quarantined) == 1
    assert (quarantined[0] / "best_masked_ippo_frontier.pth").read_bytes() == b"stale-best-only"
    assert not re.match(rf"^r1_[^_]+$", quarantined[0].name)


def test_incomplete_protection_at_the_commit_being_retrained_no_longer_blocks_run_one(env):
    """Without quarantining first, an incomplete folder left at the SAME commit the entry is about to be
    (re)trained under sits exactly where run_campaign.run_one is about to write, and its own "already holds a
    protected checkpoint" refusal (any(immutable_dir.glob(...))) makes the run neither trainable nor archivable.
    This models that real refusal directly, rather than going through FakeTrainer."""
    _write_queue(env["queue"], ["r1"])
    partial = env["campaign"] / f"r1_{HASH}"
    partial.mkdir(parents=True)
    (partial / "best_masked_ippo_frontier.pth").write_bytes(b"stale-best-only")  # incomplete: only best

    def refusing_run_one(name, overrides, out_dir):
        target = env["campaign"] / f"{name}_{HASH}"
        if any(target.glob("*_masked_ippo_frontier.pth")):
            raise FileExistsError(
                f"{name}: {target} already holds a protected checkpoint from an earlier run of this same "
                f"run_name at this same commit -- refusing to overwrite it."
            )
        run_dir = env["runs"] / f"{name}_20260930_000001"
        run_dir.mkdir(parents=True)
        (run_dir / "config.json").write_text(json.dumps({"run_name": name}), encoding="utf-8")
        target.mkdir(parents=True)
        for kind in ("best", "last"):
            (target / f"{kind}_masked_ippo_frontier.pth").write_bytes(f"{name}-{kind}".encode())
        return {"immutable_dir": str(target), "git_commit": HASH}

    queue = run_queue.Queue(env["queue"], env["out"], env["model"], campaign_dir=env["campaign"], runs_dir=env["runs"],
                            logs_dir=env["logs"], run_one=refusing_run_one, git_hash=lambda: HASH, sleep=lambda s: None)
    queue.run()
    assert [r["status"] for r in _records(env)] == ["archived"]
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"
    assert list(env["campaign"].glob("r1_*__incomplete_*"))  # the stale folder was set aside, not left in place


def test_quarantine_renames_incomplete_and_unpaired_folders_but_not_a_paired_complete_one(env):
    """:meth:`Queue._quarantine_unusable_protected_dirs` must leave a completed protection that IS paired
    with a runs/ dir untouched (that one is archived instead of retraining), but set aside both a completed
    protection with no pairable run dir at all ("__unpaired_") and an incomplete one ("__incomplete_"), and must
    not touch a different run_name's folder."""
    import os

    run_dir = env["runs"] / "r1_20260930_000001"
    run_dir.mkdir(parents=True)
    (run_dir / "config.json").write_text(json.dumps({"run_name": "r1"}), encoding="utf-8")
    os.utime(run_dir / "config.json", (1_000, 1_000))

    complete_paired = env["campaign"] / f"r1_{HASH}"
    complete_paired.mkdir(parents=True)
    for kind in ("best", "last"):
        p = complete_paired / f"{kind}_masked_ippo_frontier.pth"
        p.write_bytes(f"r1-{kind}".encode())
        os.utime(p, (2_000, 2_000))  # newer than run_dir/config.json -> pairable

    complete_unpaired = env["campaign"] / "r1_orphan0"
    complete_unpaired.mkdir(parents=True)
    for kind in ("best", "last"):
        (complete_unpaired / f"{kind}_masked_ippo_frontier.pth").write_bytes(f"orphan-{kind}".encode())
        # no runs/r1_* dir predates these checkpoints other than the one already paired with complete_paired above,
        # and it is far newer than that run dir too, but nothing stops a second complete folder from also pairing
        # with the same run dir -- so backdate this one's checkpoints to before the run dir even exists instead
        os.utime(complete_unpaired / f"{kind}_masked_ippo_frontier.pth", (500, 500))

    incomplete_same_run = env["campaign"] / "r1_def5678"
    incomplete_same_run.mkdir(parents=True)
    (incomplete_same_run / "best_masked_ippo_frontier.pth").write_bytes(b"only-best")
    incomplete_other_run = env["campaign"] / "r2_abc0000"
    incomplete_other_run.mkdir(parents=True)
    (incomplete_other_run / "best_masked_ippo_frontier.pth").write_bytes(b"other")

    queue = _make_queue(env, FakeTrainer(env["runs"], env["campaign"]))
    queue._quarantine_unusable_protected_dirs("r1")

    assert complete_paired.exists()  # paired with run_dir -- must never be renamed
    assert not complete_unpaired.exists()
    assert list(env["campaign"].glob("r1_orphan0__unpaired_*"))
    assert not incomplete_same_run.exists()
    assert list(env["campaign"].glob("r1_def5678__incomplete_*"))
    assert incomplete_other_run.exists()  # a different run_name's folder must not be touched


def test_is_complete_protection_legacy_folder_with_no_marker_and_both_files(env):
    d = env["campaign"] / "r1_x"
    d.mkdir(parents=True)
    for kind in ("best", "last"):
        (d / f"{kind}_masked_ippo_frontier.pth").write_bytes(b"x")
    queue = _make_queue(env, FakeTrainer(env["runs"], env["campaign"]))
    assert queue._is_complete_protection(d)


def test_is_complete_protection_marker_present_and_hashes_match(env):
    d = env["campaign"] / "r1_x"
    d.mkdir(parents=True)
    hashes = {}
    for kind in ("best", "last"):
        p = d / f"{kind}_masked_ippo_frontier.pth"
        p.write_bytes(f"{kind}-bytes".encode())
        hashes[kind] = hashlib.sha256(p.read_bytes()).hexdigest()
    (d / "protected.json").write_text(
        json.dumps({"run_name": "r1", "git_commit": "x", "sha256": hashes, "finished_at": "2026-09-30T00:00:00"}),
        encoding="utf-8")
    queue = _make_queue(env, FakeTrainer(env["runs"], env["campaign"]))
    assert queue._is_complete_protection(d)


def test_is_complete_protection_marker_present_but_hash_mismatch_is_incomplete(env):
    """A protected.json marker written after both copies were verified, but a "last" file that no longer matches
    the recorded sha256 (a crash truncated a LATER, still-running copy after the marker was written) must not be
    mistaken for a finished protection -- file presence alone is not proof of a finished copy."""
    d = env["campaign"] / "r1_x"
    d.mkdir(parents=True)
    hashes = {}
    for kind in ("best", "last"):
        p = d / f"{kind}_masked_ippo_frontier.pth"
        p.write_bytes(f"{kind}-bytes".encode())
        hashes[kind] = hashlib.sha256(p.read_bytes()).hexdigest()
    (d / "protected.json").write_text(
        json.dumps({"run_name": "r1", "git_commit": "x", "sha256": hashes, "finished_at": "2026-09-30T00:00:00"}),
        encoding="utf-8")
    (d / "last_masked_ippo_frontier.pth").write_bytes(b"truncated")  # corrupted after the marker was written
    queue = _make_queue(env, FakeTrainer(env["runs"], env["campaign"]))
    assert not queue._is_complete_protection(d)


def test_marker_present_with_matching_hashes_is_reused_without_retraining(env):
    """Marker present + hashes match -> reused."""
    _write_queue(env["queue"], ["r1"])
    FakeTrainer(env["runs"], env["campaign"])("r1", {}, env["out"])  # earlier session: run_dir + protected files
    protected = env["campaign"] / f"r1_{HASH}"
    hashes = {kind: hashlib.sha256((protected / f"{kind}_masked_ippo_frontier.pth").read_bytes()).hexdigest()
              for kind in ("best", "last")}
    (protected / "protected.json").write_text(
        json.dumps({"run_name": "r1", "git_commit": HASH, "sha256": hashes, "finished_at": "2026-09-30T00:00:00"}),
        encoding="utf-8")
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert trainer.calls == []
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"


def test_marker_present_but_truncated_last_is_set_aside_and_retrained(env):
    """Marker present + a truncated/modified last -> set aside and retrained."""
    _write_queue(env["queue"], ["r1"])
    protected = env["campaign"] / f"r1_{HASH}"
    protected.mkdir(parents=True)
    hashes = {}
    for kind in ("best", "last"):
        p = protected / f"{kind}_masked_ippo_frontier.pth"
        p.write_bytes(f"r1-{kind}".encode())
        hashes[kind] = hashlib.sha256(p.read_bytes()).hexdigest()
    (protected / "protected.json").write_text(
        json.dumps({"run_name": "r1", "git_commit": HASH, "sha256": hashes, "finished_at": "2026-09-30T00:00:00"}),
        encoding="utf-8")
    (protected / "last_masked_ippo_frontier.pth").write_bytes(b"truncated")
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert len(trainer.calls) == 1  # retrained
    quarantined = list(env["campaign"].glob("r1_*__incomplete_*"))
    assert len(quarantined) == 1
    assert (quarantined[0] / "protected.json").exists()  # renamed, not deleted
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"  # the fresh copy


def test_no_marker_but_both_files_present_is_reused_legacy(env):
    """No marker + both files -> reused (legacy). Same as test_protected_but_unarchived_run_is_archived_
    without_retraining, kept as its own case to name the legacy behaviour explicitly."""
    _write_queue(env["queue"], ["r1"])
    FakeTrainer(env["runs"], env["campaign"])("r1", {}, env["out"])  # an earlier session, no protected.json marker
    trainer = FakeTrainer(env["runs"], env["campaign"])
    _make_queue(env, trainer).run()
    assert trainer.calls == []
    assert (_archive_of(env, "r1") / "best_masked_ippo_frontier.pth").read_bytes() == b"r1-best"


def test_recovery_raises_instead_of_archiving_a_reused_name_with_changed_overrides(env):
    """A reused run_name whose overrides changed since an old, unarchived protection was made must not have that
    old protection silently archived under the new entry -- and must not be retrained either, since the old
    checkpoints are exactly what's blocking a fresh run_one from writing there. It must fail loudly instead."""
    run_name = "changed_c3"
    old_overrides = {k: v for k, v in _queue_entry("large64_C3_seed7_2000upd").items() if k != "run_name"}
    config = _train_config(run_name, old_overrides)
    run_dir = env["runs"] / f"{run_name}_20260930_000001"
    run_dir.mkdir(parents=True)
    (run_dir / "config.json").write_text(json.dumps(config), encoding="utf-8")
    protected = env["campaign"] / f"{run_name}_{HASH}"
    protected.mkdir(parents=True)
    for kind in ("best", "last"):
        (protected / f"{kind}_masked_ippo_frontier.pth").write_bytes(f"{run_name}-{kind}".encode())

    new_overrides = dict(old_overrides, **{"reward-json": {"team_scaling_mode": "mean"}})  # changed since protecting
    env["queue"].write_text(json.dumps([{"run_name": run_name, **new_overrides}]), encoding="utf-8")

    trainer = FakeTrainer(env["runs"], env["campaign"])
    sleeps = []
    queue = run_queue.Queue(env["queue"], env["out"], env["model"], campaign_dir=env["campaign"], runs_dir=env["runs"],
                            logs_dir=env["logs"], run_one=trainer, git_hash=lambda: HASH, sleep=sleeps.append,
                            retry_wait_s=5.0)
    queue.run()
    assert trainer.calls == []  # never retrained, and never archived the mismatched checkpoints under this entry
    records = _records(env)
    assert len(records) == 1 and records[0]["status"] == "failed"
    assert "reward-json" in records[0]["error"]
    assert list(env["model"].iterdir()) == []  # nothing archived under the changed entry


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
