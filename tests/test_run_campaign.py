"""Tests for scripts/run_campaign.py's pure helpers (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md
section 0 hard rule). The actual training + checkpoint-protection flow (run_one) is exercised manually with a tiny
(--total-updates 2) run rather than in the automated suite -- it launches a real train.py subprocess and touches the
live checkpoints/ directory, which this test suite must not do."""
import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("run_campaign", ROOT / "scripts" / "run_campaign.py")
run_campaign = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault("run_campaign", run_campaign)
_SPEC.loader.exec_module(run_campaign)


def test_train_args_always_leads_with_run_name():
    args = run_campaign._train_args("C0_seed7", {})
    assert args == ["--run-name", "C0_seed7"]


def test_train_args_renders_scalars_and_json_payloads():
    args = run_campaign._train_args("C1", {"seed": 7, "total-updates": 400, "reward-json": {"team_scaling_mode": "inv_n"}})
    assert args[:2] == ["--run-name", "C1"]
    assert "--seed" in args and args[args.index("--seed") + 1] == "7"
    assert "--total-updates" in args and args[args.index("--total-updates") + 1] == "400"
    assert "--reward-json" in args
    payload = args[args.index("--reward-json") + 1]
    assert payload == '{"team_scaling_mode": "inv_n"}'


def test_train_args_bool_true_is_a_bare_flag_and_false_is_omitted():
    args = run_campaign._train_args("C0", {"no-cuda": True, "aux-obs": False})
    assert "--no-cuda" in args
    assert "--aux-obs" not in args


def test_train_args_none_is_omitted():
    args = run_campaign._train_args("C0", {"seed": None})
    assert "--seed" not in args


def test_sha256_matches_hashlib_directly(tmp_path):
    p = tmp_path / "f.bin"
    p.write_bytes(b"some checkpoint bytes" * 1000)
    assert run_campaign._sha256(p) == hashlib.sha256(p.read_bytes()).hexdigest()


def test_sha256_differs_for_different_content(tmp_path):
    a, b = tmp_path / "a.bin", tmp_path / "b.bin"
    a.write_bytes(b"one")
    b.write_bytes(b"two")
    assert run_campaign._sha256(a) != run_campaign._sha256(b)


def test_run_one_dry_run_returns_none_without_touching_checkpoints(tmp_path, capsys):
    """The notebook's training-launch cell (01_train_2d_ippo.ipynb section 14) relies on this short-circuit to
    preview a grid without starting train.py or calling backup_checkpoints() -- must stay side-effect-free."""
    result = run_campaign.run_one("C0_seed7", {"seed": 7, "total-updates": 400}, tmp_path, dry_run=True)
    assert result is None
    assert "[dry run] C0_seed7" in capsys.readouterr().out
    assert not (tmp_path / "C0_seed7.log").exists()


def test_run_grid_dry_run_previews_every_entry_and_writes_no_manifest_lines(tmp_path, capsys):
    runs = [{"run_name": "C0_seed7", "seed": 7}, {"run_name": "C3_seed7", "seed": 7, "reward-json": {"team_scaling_mode": "inv_n"}}]
    manifest_path = run_campaign.run_grid(runs, tmp_path, dry_run=True)
    out = capsys.readouterr().out
    assert "[dry run] C0_seed7" in out and "[dry run] C3_seed7" in out
    assert manifest_path == tmp_path / "campaign_manifest.jsonl"
    assert manifest_path.read_text(encoding="utf-8") == ""  # dry run: run_one returned None for every entry


def test_run_one_writes_a_protected_json_marker_after_both_copies_are_verified(tmp_path, monkeypatch):
    """run_one must write a protected.json marker (run_name, git_commit, sha256 of both copied files,
    finished_at) into the immutable dir once both copies are hash-verified, atomically (temp file + os.replace).
    subprocess.run is faked out so this never launches a real train.py or touches the live checkpoints/ directory;
    the fake writes the checkpoint files itself, during the "training" call, so their mtime is naturally after
    run_one's own start time (the same staleness check a real run must also pass)."""
    checkpoints_dir = tmp_path / "checkpoints"
    checkpoints_dir.mkdir()
    monkeypatch.setattr(run_campaign, "CHECKPOINTS_DIR", checkpoints_dir)
    monkeypatch.setattr(run_campaign, "CAMPAIGN_DIR", checkpoints_dir / "campaign")
    monkeypatch.setattr(run_campaign, "backup_checkpoints", lambda **kw: None)
    monkeypatch.setattr(run_campaign, "git_short_hash", lambda: "cafefe1")

    def fake_subprocess_run(cmd, cwd=None, stdout=None, stderr=None):
        import os

        for kind in ("best", "last"):
            p = checkpoints_dir / f"{kind}_masked_ippo_frontier.pth"
            p.write_bytes(f"{kind}-bytes".encode())
            future = time.time() + 5  # comfortably after run_one's own t0, past any filesystem mtime resolution
            os.utime(p, (future, future))

        class _Result:
            returncode = 0

        return _Result()

    monkeypatch.setattr(run_campaign.subprocess, "run", fake_subprocess_run)

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    result = run_campaign.run_one("r1", {}, out_dir)

    marker_path = Path(result["immutable_dir"]) / "protected.json"
    assert marker_path.exists()
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    assert marker["run_name"] == "r1"
    assert marker["git_commit"] == "cafefe1"
    assert marker["sha256"] == result["sha256"]
    assert "finished_at" in marker
    assert isinstance(marker["train_started_at"], float)
    assert not marker_path.with_suffix(".json.tmp").exists()  # no leftover temp file from the atomic write


def _run_one_env(tmp_path, monkeypatch, checkpoint_mtime_offset=5):
    """Common fixture for the crash tests below: a fake ``checkpoints/`` under ``tmp_path`` and a fake
    ``subprocess.run`` that writes both checkpoint files (mtime comfortably after ``run_one``'s own ``t0``) as if
    ``train.py`` had just finished."""
    import os

    checkpoints_dir = tmp_path / "checkpoints"
    checkpoints_dir.mkdir()
    monkeypatch.setattr(run_campaign, "CHECKPOINTS_DIR", checkpoints_dir)
    monkeypatch.setattr(run_campaign, "CAMPAIGN_DIR", checkpoints_dir / "campaign")
    monkeypatch.setattr(run_campaign, "backup_checkpoints", lambda **kw: None)
    monkeypatch.setattr(run_campaign, "git_short_hash", lambda: "cafefe1")

    def fake_subprocess_run(cmd, cwd=None, stdout=None, stderr=None):
        for kind in ("best", "last"):
            p = checkpoints_dir / f"{kind}_masked_ippo_frontier.pth"
            p.write_bytes(f"{kind}-bytes".encode())
            future = time.time() + checkpoint_mtime_offset
            os.utime(p, (future, future))

        class _Result:
            returncode = 0

        return _Result()

    monkeypatch.setattr(run_campaign.subprocess, "run", fake_subprocess_run)
    return checkpoints_dir


def test_run_one_crash_between_checkpoints_leaves_only_the_first_final_and_a_partial(tmp_path, monkeypatch):
    """Each checkpoint is copied to a temp ``<final name>.partial`` sibling, hash-verified, THEN
    ``os.replace()``d onto the final name -- one file at a time -- so a crash simulated right after the first
    checkpoint's replace and before the second's must leave the first checkpoint's FINAL name in place and the
    second only as a ``.partial`` -- never both final names present without ``protected.json``, which is exactly
    the state the queue's legacy no-marker fallback would otherwise accept as a finished run."""
    _run_one_env(tmp_path, monkeypatch)
    real_replace = run_campaign.os.replace
    calls = []

    def crash_on_second_replace(src, dst):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("simulated crash between the two checkpoint copies")
        real_replace(src, dst)

    monkeypatch.setattr(run_campaign.os, "replace", crash_on_second_replace)

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    try:
        run_campaign.run_one("r1", {}, out_dir)
        assert False, "expected the simulated crash to propagate"
    except OSError:
        pass

    immutable_dir = run_campaign.CAMPAIGN_DIR / "r1_cafefe1"
    assert (immutable_dir / "best_masked_ippo_frontier.pth").exists()
    assert not (immutable_dir / "last_masked_ippo_frontier.pth").exists()
    assert (immutable_dir / "last_masked_ippo_frontier.pth.partial").exists()
    assert not (immutable_dir / "protected.json").exists()


def test_run_one_crash_mid_copy_leaves_only_a_partial_and_does_not_block_a_retry(tmp_path, monkeypatch):
    """A crash during the FIRST checkpoint's copy/hash-verify step (before its own ``os.replace``) leaves only
    a ``.partial`` file -- no final-name file at all -- so it must not be a "candidate" (nothing here looks like a
    checkpoint) and must not trip ``run_one``'s own "already holds a protected checkpoint" refusal
    (``any(immutable_dir.glob("*_masked_ippo_frontier.pth"))``) on a retry at the same commit."""
    _run_one_env(tmp_path, monkeypatch)
    real_copy2 = run_campaign.shutil.copy2
    calls = []

    def crash_on_first_copy(src, dst):
        calls.append(1)
        if len(calls) == 1:
            real_copy2(src, dst)  # the .partial file IS written -- a genuine mid-copy crash, not a no-op
            raise RuntimeError("simulated crash mid-copy")
        real_copy2(src, dst)

    monkeypatch.setattr(run_campaign.shutil, "copy2", crash_on_first_copy)

    out_dir = tmp_path / "out"
    out_dir.mkdir()
    try:
        run_campaign.run_one("r1", {}, out_dir)
        assert False, "expected the simulated crash to propagate"
    except RuntimeError:
        pass

    immutable_dir = run_campaign.CAMPAIGN_DIR / "r1_cafefe1"
    assert not list(immutable_dir.glob("*_masked_ippo_frontier.pth"))  # no final name at all
    assert list(immutable_dir.glob("*.partial"))

    # a retry at the same commit must not raise FileExistsError because of the leftover .partial file
    monkeypatch.setattr(run_campaign.shutil, "copy2", real_copy2)
    result = run_campaign.run_one("r1", {}, out_dir)
    assert Path(result["immutable_dir"]) == immutable_dir
    assert not list(immutable_dir.glob("*.partial"))
    assert (immutable_dir / "protected.json").exists()


def test_run_grid_skip_existing_skips_a_run_name_already_protected_at_this_commit(tmp_path, capsys, monkeypatch):
    """A notebook cell re-run after an interruption should resume, not re-raise run_one's FileExistsError."""
    run_name = "__test_run_grid_skip_existing__"  # deliberately not a real campaign run_name -- must not collide
    git_hash = run_campaign.git_short_hash()
    protected = run_campaign.CAMPAIGN_DIR / f"{run_name}_{git_hash}"
    assert not protected.exists(), "a prior failed test run left this fixture directory behind"
    protected.mkdir(parents=True)
    (protected / "best_masked_ippo_frontier.pth").write_bytes(b"x")
    try:
        called = []
        monkeypatch.setattr(run_campaign, "run_one", lambda *a, **k: called.append(a[0]) or None)
        run_campaign.run_grid([{"run_name": run_name, "seed": 7}], tmp_path, dry_run=False, skip_existing=True)
        assert called == []  # run_one must never be called for an already-protected run_name
        assert f"{run_name}: already protected" in capsys.readouterr().out
    finally:
        import shutil
        shutil.rmtree(protected)
