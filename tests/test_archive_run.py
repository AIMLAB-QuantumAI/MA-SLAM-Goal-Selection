"""Tests for scripts/archive_run.py's pure helpers and archive_run()'s guard rails, using tmp_path throughout so
this suite never touches the live checkpoints/, runs/, logs/ or model/ directories."""
import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location("archive_run", ROOT / "scripts" / "archive_run.py")
archive_run_mod = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault("archive_run", archive_run_mod)
_SPEC.loader.exec_module(archive_run_mod)


NAME = "20260101_000000_50x30_4agents"   # run_naming name of the default _make_run() below


def test_sha256_matches_hashlib_directly(tmp_path):
    import hashlib
    p = tmp_path / "f.bin"
    p.write_bytes(b"checkpoint bytes" * 100)
    assert archive_run_mod._sha256(p) == hashlib.sha256(p.read_bytes()).hexdigest()


def _make_run(tmp_path, name="masked_ippo_frontier_20260101_000000", **cfg_overrides):
    run_dir = tmp_path / "runs" / name
    run_dir.mkdir(parents=True)
    cfg = {"num_agents": 4, "map_tiles_x": 1, "map_tiles_y": 1, "obs_mode": "map", "reward_preset": "legacy",
           "seed": 7, "total_updates": 10}
    cfg.update(cfg_overrides)
    (run_dir / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    return run_dir, cfg


def test_archive_run_copies_checkpoints_and_writes_a_manifest(tmp_path, monkeypatch):
    run_dir, cfg = _make_run(tmp_path)
    ckpt_dir = tmp_path / "checkpoints"
    ckpt_dir.mkdir()
    (ckpt_dir / "best_masked_ippo_frontier.pth").write_bytes(b"best-weights")
    (ckpt_dir / "last_masked_ippo_frontier.pth").write_bytes(b"last-weights")
    monkeypatch.setattr(archive_run_mod, "CHECKPOINTS_DIR", ckpt_dir)
    monkeypatch.setattr(archive_run_mod, "LOGS_DIR", tmp_path / "logs")  # deliberately absent: no log to find
    monkeypatch.setattr(archive_run_mod, "git_short_hash", lambda: "abc1234")

    model_dir = tmp_path / "model"
    manifest = archive_run_mod.archive_run(run_dir, label="test_label", model_dir=model_dir)

    dest = model_dir / NAME
    assert manifest["name"] == NAME and manifest["label"] == "test_label" and manifest["git_commit"] == "abc1234"
    assert (dest / "best_masked_ippo_frontier.pth").read_bytes() == b"best-weights"
    assert (dest / "last_masked_ippo_frontier.pth").read_bytes() == b"last-weights"
    assert (dest / "config.json").exists()
    assert manifest["checkpoints_archived"] == ["best", "last"]
    assert manifest["config"] == cfg
    assert manifest["source_log"] is None
    assert set(manifest["sha256"]) == {"best", "last"}
    assert json.loads((dest / "manifest.json").read_text(encoding="utf-8")) == manifest


def test_archive_run_refuses_to_overwrite_an_existing_archive(tmp_path, monkeypatch):
    run_dir, _ = _make_run(tmp_path)
    ckpt_dir = tmp_path / "checkpoints"
    ckpt_dir.mkdir()
    (ckpt_dir / "best_masked_ippo_frontier.pth").write_bytes(b"x")
    monkeypatch.setattr(archive_run_mod, "CHECKPOINTS_DIR", ckpt_dir)
    monkeypatch.setattr(archive_run_mod, "LOGS_DIR", tmp_path / "logs")
    monkeypatch.setattr(archive_run_mod, "git_short_hash", lambda: "abc1234")

    model_dir = tmp_path / "model"
    archive_run_mod.archive_run(run_dir, label="dup", model_dir=model_dir)
    try:
        archive_run_mod.archive_run(run_dir, label="another label", model_dir=model_dir)  # same run, same folder
        assert False, "expected FileExistsError"
    except FileExistsError:
        pass


def test_archive_run_rejects_a_checkpoint_that_predates_the_run(tmp_path, monkeypatch):
    run_dir, _ = _make_run(tmp_path)
    ckpt_dir = tmp_path / "checkpoints"
    ckpt_dir.mkdir()
    stale = ckpt_dir / "best_masked_ippo_frontier.pth"
    stale.write_bytes(b"stale-from-a-previous-run")
    old_time = (run_dir / "config.json").stat().st_mtime - 3600
    import os
    os.utime(stale, (old_time, old_time))
    monkeypatch.setattr(archive_run_mod, "CHECKPOINTS_DIR", ckpt_dir)
    monkeypatch.setattr(archive_run_mod, "LOGS_DIR", tmp_path / "logs")
    monkeypatch.setattr(archive_run_mod, "git_short_hash", lambda: "abc1234")

    model_dir = tmp_path / "model"
    try:
        archive_run_mod.archive_run(run_dir, label="stale", model_dir=model_dir)
        assert False, "expected RuntimeError"
    except RuntimeError:
        pass
    assert not (model_dir / NAME).exists()  # half-populated archive must be cleaned up


def _archive_with_log(tmp_path, monkeypatch, log_relpath, run_name="masked_ippo_frontier", **cfg):
    run_dir, _ = _make_run(tmp_path, name=f"{run_name}_20260101_000000", run_name=run_name, **cfg)
    ckpt_dir = tmp_path / "checkpoints"
    ckpt_dir.mkdir()
    (ckpt_dir / "best_masked_ippo_frontier.pth").write_bytes(b"x")
    logs_dir = tmp_path / "logs"
    (logs_dir / log_relpath).parent.mkdir(parents=True, exist_ok=True)
    (logs_dir / log_relpath).write_text("log contents", encoding="utf-8")
    monkeypatch.setattr(archive_run_mod, "CHECKPOINTS_DIR", ckpt_dir)
    monkeypatch.setattr(archive_run_mod, "LOGS_DIR", logs_dir)
    monkeypatch.setattr(archive_run_mod, "git_short_hash", lambda: "abc1234")
    return archive_run_mod.archive_run(run_dir, model_dir=tmp_path / "model")


def test_archive_run_finds_the_log_train_py_writes_under_the_shared_name(tmp_path, monkeypatch):
    manifest = _archive_with_log(tmp_path, monkeypatch, f"{NAME}/train.log")
    assert manifest["source_log"].replace("\\", "/").endswith(f"{NAME}/train.log")
    assert (tmp_path / "model" / NAME).is_dir() and manifest["label"] == NAME


def test_archive_run_still_finds_a_pre_2026_09_30_flat_log(tmp_path, monkeypatch):
    manifest = _archive_with_log(tmp_path, monkeypatch, "masked_ippo_frontier_20260101_000000.log")
    assert manifest["source_log"].endswith("masked_ippo_frontier_20260101_000000.log")


def test_archive_folder_carries_map_size_agents_and_non_default_run_name(tmp_path, monkeypatch):
    manifest = _archive_with_log(tmp_path, monkeypatch, "unused.log", run_name="large64_C3_seed7",
                                 num_agents=64, map_tiles_x=5, map_tiles_y=5)
    assert manifest["name"] == "20260101_000000_246x146_64agents_large64_C3_seed7"
    assert (tmp_path / "model" / manifest["name"] / "manifest.json").exists()
