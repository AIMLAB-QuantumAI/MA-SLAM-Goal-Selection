"""scripts/nb_utils.py: detection of project code that changed after the notebook kernel loaded it."""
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

