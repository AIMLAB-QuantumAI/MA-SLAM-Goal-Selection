"""Gen.3.1 rename: the old names keep working and recorded format names did not change.

Contract (docs/governance/RENAME_PLAN_gen2_to_gen3.md): ``sim2d_gen2`` resolves to the same modules as ``sim2d_gen3`` with
one warning, ``Gen2Env`` and ``train_gen2`` stay as aliases, ``MA_SLAM_GEN2_*`` is read when ``MA_SLAM_GEN3_*`` is unset, and
names that are stored in result files, manifests and checkpoints (gen2_*_v1, info["gen2"], gen2: policy prefix) are unchanged.
"""
import os
import pickle
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def run_py(code: str, extra_env: dict = None, warn_error: bool = False):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", NUMBA_NUM_THREADS="1", OMP_NUM_THREADS="1")
    for k in [k for k in env if k.startswith("MA_SLAM_GEN")]:
        del env[k]
    env.update(extra_env or {})
    cmd = [sys.executable] + (["-W", "error::DeprecationWarning"] if warn_error else []) + ["-c", code]
    return subprocess.run(cmd, cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=180)


def test_aliases_point_at_the_new_objects():
    from sim2d_gen3.env import Gen2Env, Gen3Env
    from sim2d_gen3.learn.trainer import train_gen2, train_gen3
    assert Gen2Env is Gen3Env and train_gen2 is train_gen3


def test_old_package_name_warns_and_resolves_to_same_modules():
    code = (
        "import warnings\n"
        "with warnings.catch_warnings(record=True) as w:\n"
        "    warnings.simplefilter('always')\n"
        "    import sim2d_gen2\n"
        "assert any(issubclass(x.category, DeprecationWarning) and 'sim2d_gen3' in str(x.message) for x in w), w\n"
        "import sim2d_gen3.env, sim2d_gen3.nbtools.common, sim2d_gen3.learn.trainer\n"
        "import sim2d_gen2.env as e, sim2d_gen2.nbtools.common as c, sim2d_gen2.learn.trainer as t\n"
        "assert e is sim2d_gen3.env and c is sim2d_gen3.nbtools.common and t is sim2d_gen3.learn.trainer\n"
        "from sim2d_gen2.env import Gen2Env\n"
        "from sim2d_gen2.learn.trainer import train_gen2\n"
        "assert Gen2Env is sim2d_gen3.env.Gen3Env and train_gen2 is t.train_gen3\n"
        "print('OK')\n")
    r = run_py(code)
    assert r.returncode == 0 and "OK" in r.stdout, r.stderr[-600:]


def test_old_package_name_raises_for_unknown_modules():
    r = run_py("import sim2d_gen2\nimport sim2d_gen2.no_such_module\n")
    assert r.returncode != 0 and "ModuleNotFoundError" in r.stderr


def test_python_dash_m_works_with_the_old_package_name():
    # X8-02: runpy asks the loader of the found spec for the code of the module
    for mod in ("sim2d_gen2.learn.run", "sim2d_gen2.experiment.cli"):
        r = run_py(f"import runpy, sys; sys.argv = ['m', '--help']; runpy.run_module('{mod}', run_name='__main__')")
        assert r.returncode == 0 and "usage" in r.stdout.lower(), (mod, r.stderr[-500:])


def test_alias_import_keeps_the_real_spec_and_reload_still_works():
    # X8-03: importing through the old name must not stamp the alias spec on the real module, and reload must re-execute it
    code = chr(10).join([
        'import importlib, warnings',
        "warnings.simplefilter('ignore')",
        'import sim2d_gen3.env as real',
        'name, loader = real.__spec__.name, real.__spec__.loader',
        'import sim2d_gen2.env as alias',
        'assert alias is real',
        "assert real.__spec__.name == 'sim2d_gen3.env' == name and real.__spec__.loader is loader, real.__spec__",
        'cls_before = real.Gen3Env',
        'importlib.reload(real)',
        'assert real.Gen3Env is not cls_before and real.Gen2Env is real.Gen3Env',
        'import sys, sim2d_gen2',
        'importlib.reload(sim2d_gen2)',
        "assert sum(1 for f in sys.meta_path if getattr(f, '_sim2d_alias_finder', False)) == 1",
        "print('OK')",
    ])
    r = run_py(code)
    assert r.returncode == 0 and "OK" in r.stdout, r.stderr[-600:]


def test_new_package_does_not_warn():
    r = run_py("import sim2d_gen3, sim2d_gen3.env, sim2d_gen3.nbtools.common\nprint('OK')", warn_error=True)
    assert r.returncode == 0 and "OK" in r.stdout, r.stderr[-600:]


def test_pickle_stored_with_the_old_module_path_loads_to_the_new_class():
    from sim2d_gen3.baselines import FrontierBaseline
    data = pickle.dumps(FrontierBaseline)
    assert b"sim2d_gen3" in data
    old = data.replace(b"sim2d_gen3", b"sim2d_gen2")          # same length, so the pickle stays valid
    code = ("import pickle, sys\n"
            "obj = pickle.loads(sys.stdin.buffer.read())\n"
            "import sim2d_gen3.baselines as b\n"
            "assert obj is b.FrontierBaseline\nprint('OK')\n")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-c", "import sim2d_gen2\n" + code], cwd=str(ROOT), env=env, input=old,
                       capture_output=True, timeout=180)
    assert r.returncode == 0 and b"OK" in r.stdout, r.stderr[-600:]


def test_legacy_environment_variables_are_honoured_but_do_not_override_the_new_name():
    code = "import os, sim2d_gen3\nprint(os.environ.get('MA_SLAM_GEN3_OUT'), os.environ.get('MA_SLAM_GEN3_SUITE_DIR'))"
    r = run_py(code, {"MA_SLAM_GEN2_OUT": "legacy_out", "MA_SLAM_GEN2_SUITE_DIR": "legacy_suite", "MA_SLAM_GEN3_SUITE_DIR": "new_suite"})
    assert r.returncode == 0 and r.stdout.split() == ["legacy_out", "new_suite"], (r.stdout, r.stderr[-400:])


def test_default_output_root_is_outputs_gen3(monkeypatch, tmp_path):
    import sim2d_gen3.nbtools.common as nbc
    monkeypatch.delenv(nbc.OUTPUT_ENV, raising=False)
    assert nbc.output_root(tmp_path) == (tmp_path / "outputs" / "gen3").resolve()
    assert nbc.OUTPUT_ENV == "MA_SLAM_GEN3_OUT" and nbc.PROJECT_ROOT_ENV == "MA_SLAM_GEN3_PROJECT_ROOT"


def test_recorded_format_names_are_unchanged():
    from sim2d_gen3.experiment import manifest
    from sim2d_gen3.learn import evaluate
    from sim2d_gen3.nbtools import benchmark
    assert manifest.MANIFEST_FORMAT == "gen2_run_manifest_v1"
    assert manifest.EVAL_CONDITION_FORMAT == "gen2_eval_condition_v1"
    assert evaluate.CHECKPOINT_FORMAT == "gen2_learn_v1"
    assert benchmark.ROW_SCHEMA == "gen2_eval_v1" and benchmark.CONDITIONS_SCHEMA == "gen2_conditions_v1"
    assert benchmark.PLAN_FORMAT == "gen2_nb13_plan_v1"


def test_source_identity_lists_only_files_that_exist_under_the_new_names():
    from sim2d_gen3.experiment import manifest
    for rel in manifest.SOURCE_FILES + manifest.EVAL_CONDITION_SOURCE_FILES:
        assert (ROOT / rel).is_file(), rel
        assert "sim2d_gen2" not in rel and "scripts/gen2" not in rel, rel


@pytest.mark.parametrize("rel", ["sim2d_gen3", "scripts/gen3", "tests/gen3", "sim2d_gen2/__init__.py"])
def test_new_folders_exist_and_old_folders_hold_only_the_compat_package(rel):
    assert (ROOT / rel).exists()
    assert not (ROOT / "tests" / "gen2").exists()
    # Gen.2.1: scripts/gen2/ is the home of the Generation 2 section modules of the role notebooks (cells_<role>.py), the real
    # Generation 2. What must not be left there is any Generation 3 file under the old code name (the Gen.3.1 rename moved them).
    old_scripts = ROOT / "scripts" / "gen2"
    left = [] if not old_scripts.exists() else sorted(p.name for p in old_scripts.iterdir() if p.name != "__pycache__")
    assert all(re.fullmatch(r"cells_(setup|train|visualize|aux|benchmark|mockup)\.py", n) for n in left), left
    assert sorted(p.name for p in (ROOT / "sim2d_gen2").iterdir() if p.suffix == ".py") == ["__init__.py"]
