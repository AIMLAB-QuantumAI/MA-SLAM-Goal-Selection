"""Notebook 04's helper module (scripts/model_benchmark.py).

Checked: results are matched by the evaluation environment a condition produces (not by its name), the per-cell and
seed-paired statistics on hand-made episodes, and the runner's promises -- a dry run writes nothing, a suite's
conditions file is rewritten only when it changes, and parallel runs return codes in job order after writing each
suite's conditions file once.
"""
import importlib.util
import json
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = "model_benchmark_under_test"
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "model_benchmark.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod   # dataclasses resolve string annotations through sys.modules
    spec.loader.exec_module(mod)
    return mod


mb = _load()

IDEAL_CFG = {"comm_preset": "ideal", "comm_json": None}
MESHLOS_CFG = {"comm_preset": "mesh", "comm_json": {"require_los": True}}
FAULT_A = {"fault_json": {"actuator_rate": 2e-3, "max_failed_fraction": 0.5}}
FAULT_S = {"fault_json": {"shutdown_rate": 5e-3, "max_failed_fraction": 0.5}}


def _model(tmp_path, key="m", seed=7, cfg=None):
    config = {"num_agents": 64, "map_tiles_x": 5, "map_tiles_y": 5, "obs_mode": "local", "seed": seed, **(cfg or IDEAL_CFG)}
    return mb.TrainedModel(key=key, run_name=f"large64_C0_seed{seed}_2000upd", run_dir=tmp_path / "runs" / key,
                           config=config, checkpoints={"last": tmp_path / "model" / key / "last.pth"})


def _suite(name="s", conditions=None):
    return mb.Suite(name, group="64agents_5x5_local", agents=64, map_tiles="5x5", seeds=4,
                    conditions=conditions or {"none": {"comm_preset": "ideal"}, "A": {**FAULT_A, "comm_preset": "ideal"}})


# ------------------------------------------------------------------------------------------- condition matching
def test_signature_is_the_environment_not_the_name():
    sig = mb.condition_signature
    assert sig({}) == sig({"fault_preset": "none"})                                   # no fault keys = no faults
    assert sig({}, IDEAL_CFG) == sig({"comm_preset": "ideal"}, MESHLOS_CFG)          # {} takes the model's own comm
    assert sig({}, MESHLOS_CFG) == sig({"comm_preset": "mesh", "comm_json": {"require_los": True}}, IDEAL_CFG)
    assert sig({}, MESHLOS_CFG) != sig({}, IDEAL_CFG)
    assert sig(FAULT_A) != sig({})
    assert sig({}, IDEAL_CFG, "grid") != sig({}, IDEAL_CFG, "kinematic")


def test_comm_pinned_suite_puts_every_model_in_the_same_environment():
    suite = _suite()
    assert set(suite.signature_names(IDEAL_CFG)) == set(suite.signature_names(MESHLOS_CFG))
    loose = _suite(conditions={"none": {}, "A": FAULT_A})                              # comm left to each model
    assert set(loose.signature_names(IDEAL_CFG)) != set(loose.signature_names(MESHLOS_CFG))


def test_suite_conditions_stay_distinct():
    comm = {"ideal": {"comm_preset": "ideal"}, "R0.5": {"comm_preset": "mesh", "comm_json": {"comm_range": 0.5}},
            "LOS30": {"comm_preset": "mesh", "comm_json": {"require_los": True}}}
    faults = {"none": {"comm_preset": "ideal"}, "A": {**FAULT_A, "comm_preset": "ideal"},
              "S": {**FAULT_S, "comm_preset": "ideal"}}
    for conditions in (comm, faults):
        for cfg in (IDEAL_CFG, MESHLOS_CFG):
            assert len(_suite(conditions=conditions).signature_names(cfg)) == len(conditions)


# ------------------------------------------------------------------------------------------------- statistics
def _rec(model, kind, condition, seed, steps, success, coverage, collisions=0, faults=0, suite="s"):
    return {"model": model, "kind": kind, "condition": condition, "seed": seed, "steps": steps, "success": success,
            "coverage": coverage, "collisions": collisions, "faults": faults, "agents": 64,
            "outcome": "success" if success else "truncated_horizon", "suite": suite}


def test_cell_stats_counts_successes_and_high_collision_episodes():
    recs = [_rec("a", "last", "none", 1, 20, True, 0.96), _rec("a", "last", "none", 2, 120, False, 0.92, collisions=150),
            _rec("a", "last", "none", 3, 30, True, 0.95, faults=2)]
    st = mb.cell_stats(recs)
    assert st["n"] == 3 and st["success"] == 2 and st["truncated"] == 1
    assert st["steps_median"] == 30 and st["steps_success_median"] == 25
    assert st["coverage_fail_mean"] == pytest.approx(0.92)
    assert st["high_collision_rate"] == pytest.approx(1 / 3) and st["high_collision_success"] == 0
    assert st["faults_per_1k_robot_steps"] == pytest.approx(1000 * 2 / (170 * 64))
    assert mb.cell_stats([]) == {}


def test_paired_compares_seed_by_seed():
    ref, other = ("a", "last"), ("b", "last")
    recs = [_rec("a", "last", "none", 1, 20, True, 0.96), _rec("b", "last", "none", 1, 25, True, 0.95),
            _rec("a", "last", "none", 2, 120, False, 0.93), _rec("b", "last", "none", 2, 40, True, 0.95),
            _rec("a", "last", "none", 3, 30, True, 0.95), _rec("b", "last", "none", 3, 120, False, 0.94),
            _rec("b", "last", "none", 4, 22, True, 0.95)]                                 # seed 4 has no partner
    p = mb.paired(recs, ref, other, "none")
    assert p["n"] == 3 and p["seeds"] == [1, 2, 3]
    assert p["transitions"] == {"both_success": 1, "both_fail": 0, "ref_only": 1, "model_only": 1}
    assert p["diffs"] == [5, -80, 90] and p["fewer"] == 1 and p["more"] == 2 and p["dsuccess"] == 0
    assert mb.paired(recs, ref, other, "A") == {"n": 0}
    b = mb.paired_bootstrap(recs, ref, other, "none", n_boot=200)
    assert b["n"] == 3 and b["dsuccess_ci"][0] <= b["dsuccess_rate"] <= b["dsuccess_ci"][1]


def test_tables_refuse_records_from_several_suites():
    recs = [_rec("a", "last", "none", 1, 20, True, 0.96, suite="s1"), _rec("a", "last", "none", 2, 20, True, 0.96, suite="s2")]
    with pytest.raises(ValueError):
        mb.matrix(recs, [("a", "last")], ["none"])
    with pytest.raises(ValueError):
        mb.paired(recs, ("a", "last"), ("a", "last"), "none")


# ----------------------------------------------------------------------------------------------------- runner
def test_dry_run_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(mb, "RESULTS_DIR", tmp_path / "results")
    m, suite = _model(tmp_path), _suite()
    cond_dir, log_dir = tmp_path / "suites", tmp_path / "logs"
    assert mb.run_benchmark(m, "last", suite, cond_dir, log_dir=log_dir, dry_run=True) is None
    assert mb.run_benchmarks([(suite, m, "last")], cond_dir, dry_run=True, workers=4) == [None]
    assert not cond_dir.exists() and not log_dir.exists() and not (tmp_path / "results").exists()
    out = capsys.readouterr().out
    assert "--execution-mode grid" in out and "--seeds-per-cell 4" in out and str(cond_dir / "s.json") in out


def test_conditions_file_is_rewritten_only_when_it_changes(tmp_path):
    suite = _suite()
    path = mb._write_conditions(suite, tmp_path)
    assert json.loads(path.read_text(encoding="utf-8")) == suite.conditions
    before = path.stat().st_mtime_ns
    time.sleep(0.02)
    mb._write_conditions(suite, tmp_path)
    assert path.stat().st_mtime_ns == before
    changed = _suite(conditions={"none": {"comm_preset": "ideal"}})
    mb._write_conditions(changed, tmp_path)
    assert json.loads(path.read_text(encoding="utf-8")) == changed.conditions


def test_parallel_runs_keep_job_order_and_write_conditions_once(tmp_path, monkeypatch):
    written, running, peak = [], [0], [0]
    lock = threading.Lock()

    def fake_run(m, kind, suite, conditions_dir, log_dir=None, dry_run=True, python=None):
        assert not dry_run and (conditions_dir / f"{suite.name}.json") in written   # conditions exist before any run
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.05 * (5 - m.seed))                                               # later jobs finish first
        with lock:
            running[0] -= 1
        return m.seed

    def fake_write(suite, conditions_dir):
        path = conditions_dir / f"{suite.name}.json"
        written.append(path)
        return path

    monkeypatch.setattr(mb, "run_benchmark", fake_run)
    monkeypatch.setattr(mb, "_write_conditions", fake_write)
    s1, s2 = _suite("s1"), _suite("s2")
    jobs = [(s1, _model(tmp_path, "m1", 1), "last"), (s1, _model(tmp_path, "m2", 2), "last"),
            (s2, _model(tmp_path, "m3", 3), "last"), (s2, _model(tmp_path, "m4", 4), "last")]
    assert mb.run_benchmarks(jobs, tmp_path, dry_run=False, workers=3) == [1, 2, 3, 4]
    assert sorted(p.name for p in written) == ["s1.json", "s2.json"]
    assert 1 < peak[0] <= 3
