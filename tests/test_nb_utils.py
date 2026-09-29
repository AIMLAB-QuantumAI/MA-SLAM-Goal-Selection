"""scripts/nb_utils.py: detection of project code that changed after the notebook kernel loaded it, and checkpoint
selection for the visualization notebook (model picker: "best"/"last"/an explicit path)."""
import importlib
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import nb_utils  # noqa: E402


@pytest.fixture
def fake_project(tmp_path, monkeypatch):
    """A throw-away project root holding one module, plus a module outside it that must never be reported."""
    monkeypatch.setattr(nb_utils, "PROJECT_ROOT", tmp_path)
    (tmp_path / "stale_probe_mod.py").write_text("VALUE = 1\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    module = importlib.import_module("stale_probe_mod")
    yield tmp_path / "stale_probe_mod.py", module
    sys.modules.pop("stale_probe_mod", None)


def test_unchanged_project_modules_are_not_reported(fake_project, monkeypatch):
    path, _ = fake_project
    old = time.time() - 3600
    os.utime(path, (old, old))
    monkeypatch.setattr(nb_utils, "_LOADED_AT", time.time())
    assert "stale_probe_mod" not in nb_utils.stale_modules()
    assert nb_utils.warn_if_stale() is False


def test_a_module_edited_after_the_kernel_started_is_reported(fake_project, monkeypatch, capsys):
    path, _ = fake_project
    monkeypatch.setattr(nb_utils, "_LOADED_AT", time.time() - 100)
    future = time.time() + 10
    os.utime(path, (future, future))                       # what saving the file in an editor does
    assert "stale_probe_mod" in nb_utils.stale_modules()
    assert nb_utils.warn_if_stale() is True
    out = capsys.readouterr().out
    assert "stale_probe_mod" in out and "Restart" in out


def test_modules_outside_the_project_root_are_ignored(fake_project, monkeypatch):
    monkeypatch.setattr(nb_utils, "_LOADED_AT", 0.0)       # everything counts as edited after the kernel start
    names = nb_utils.stale_modules()
    assert "stale_probe_mod" in names                      # inside the (fake) root
    assert "os" not in names and "pytest" not in names     # standard library / site-packages are never project code


# ---------------------------------------------------------------------------------------------------------------------
# resolve_checkpoint / list_checkpoints
# ---------------------------------------------------------------------------------------------------------------------
def _touch(path: Path, mtime: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0")
    os.utime(path, (mtime, mtime))


def test_resolve_checkpoint_shorthand_picks_the_most_recently_modified_match(tmp_path):
    now = time.time()
    _touch(tmp_path / "best_run_a.pth", now - 100)
    _touch(tmp_path / "best_run_b.pth", now)  # newer: train.py just overwrote it with a fresh run
    assert nb_utils.resolve_checkpoint("best", tmp_path) == tmp_path / "best_run_b.pth"


def test_resolve_checkpoint_shorthand_raises_when_nothing_matches(tmp_path):
    with pytest.raises(FileNotFoundError):
        nb_utils.resolve_checkpoint("best", tmp_path)
    (tmp_path / "last_run_a.pth").write_bytes(b"\0")  # a "last" file must not satisfy a "best" lookup
    with pytest.raises(FileNotFoundError):
        nb_utils.resolve_checkpoint("best", tmp_path)


def test_resolve_checkpoint_explicit_path_passes_through_unchanged(tmp_path):
    spec = str(tmp_path / "some" / "explicit.pth")  # need not exist: the caller decides what to do with it
    assert nb_utils.resolve_checkpoint(spec, tmp_path) == Path(spec)


def test_resolve_checkpoint_defaults_to_project_root_checkpoints_dir(fake_project, monkeypatch):
    root, _ = fake_project
    root = root.parent  # fake_project's PROJECT_ROOT, see the fixture above
    _touch(root / "checkpoints" / "best_run.pth", time.time())
    assert nb_utils.resolve_checkpoint("best") == root / "checkpoints" / "best_run.pth"


def test_list_checkpoints_reports_files_and_tags_best_and_last(tmp_path, capsys):
    now = time.time()
    _touch(tmp_path / "best_masked_ippo_frontier.pth", now)
    _touch(tmp_path / "last_masked_ippo_frontier.pth", now)
    rows = nb_utils.list_checkpoints(tmp_path)
    assert {r["name"] for r in rows} == {"best_masked_ippo_frontier.pth", "last_masked_ippo_frontier.pth"}
    assert all(r["size"] == 1 for r in rows)  # the 1-byte stub written by _touch
    out = capsys.readouterr().out
    assert "<- best" in out and "<- last" in out


def test_list_checkpoints_empty_or_missing_directory_returns_nothing(tmp_path, capsys):
    assert nb_utils.list_checkpoints(tmp_path / "checkpoints") == []
    assert "checkpoints" in capsys.readouterr().out
    assert nb_utils.list_checkpoints(tmp_path) == []  # exists but empty
    out = capsys.readouterr().out
    assert out  # still prints something, not silently empty


def test_list_archived_models_reads_every_manifest(tmp_path, capsys):
    import json

    archive = tmp_path / "large4_5x5_seed7_2000upd_abc1234"
    archive.mkdir(parents=True)
    manifest = {
        "label": "large4_5x5_seed7_2000upd", "git_commit": "abc1234", "archived_at": "2026-09-29T16:07:15",
        "config": {"num_agents": 4, "map_tiles_x": 5, "map_tiles_y": 5, "seed": 7, "total_updates": 2000},
    }
    (archive / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    rows = nb_utils.list_archived_models(tmp_path)
    assert len(rows) == 1 and rows[0]["label"] == "large4_5x5_seed7_2000upd" and rows[0]["dir"] == archive
    out = capsys.readouterr().out
    assert "large4_5x5_seed7_2000upd" in out and "5x5" in out and "abc1234" in out


def test_list_archived_models_empty_or_missing_directory_returns_nothing(tmp_path, capsys):
    assert nb_utils.list_archived_models(tmp_path / "model") == []
    assert "model" in capsys.readouterr().out
    assert nb_utils.list_archived_models(tmp_path) == []  # exists but empty
    assert capsys.readouterr().out


def test_list_archived_models_skips_an_unreadable_manifest_without_crashing(tmp_path, capsys):
    bad = tmp_path / "broken_xyz"
    bad.mkdir()
    (bad / "manifest.json").write_text("{not json", encoding="utf-8")
    assert nb_utils.list_archived_models(tmp_path) == []
    assert "읽기 실패" in capsys.readouterr().out

