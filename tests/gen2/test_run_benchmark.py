"""노트북 13 평가 실행기(``scripts/gen2/run_benchmark.py``) 시험: ``--dry-run``, 아주 작은 스모크(지도 1장, 4대, 최대 20결정,
비학습 기준선), 끝난 단위 건너뛰기, 멈춤 파일, 보류 집합 잠금(종료 코드 3), 다른 실행기 잠금(종료 코드 4), 남은 조각 정리.

학습·GPU를 쓰지 않는다. 스모크는 CPU에서 수 초다.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
RUNNER = ROOT / "scripts" / "gen2" / "run_benchmark.py"

from sim2d_gen2.nbtools import benchmark as nbb  # noqa: E402
from sim2d_gen2.nbtools import common as nbc  # noqa: E402
from sim2d_gen2.nbtools import simulate as nbs  # noqa: E402

nbc.setup_paths(ROOT)


def _env():
    return dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", NUMBA_NUM_THREADS="1",
                OMP_NUM_THREADS="1")


def _run(plan_path, *extra, timeout=300):
    return subprocess.run([sys.executable, str(RUNNER), "--plan", str(plan_path), *extra], cwd=str(ROOT), env=_env(),
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def _plan(out, *, models=("R0",), conds=("nominal",), split="val_v2", unlock=None, horizon=20):
    maps = nbs.suite_ids(ROOT, "val_v2")[:1]
    plan = nbb.make_plan(models=nbb.baseline_models(list(models)), conditions=nbb.resolve_conditions(list(conds)),
                         split=split, maps=maps, seeds=[0], n_robots=4, horizon=horizon, unlock_record=unlock)
    return plan, nbb.write_plan(plan, out)


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    out = tmp_path_factory.mktemp("nb13run")
    plan, path = _plan(out, models=("R0", "R1"), conds=("nominal", "legacy_loss30"))
    proc = _run(path)
    return out, plan, path, proc


def test_dry_run_lists_pending_without_running(tmp_path):
    plan, path = _plan(tmp_path)
    proc = _run(path, "--dry-run")
    assert proc.returncode == 0, proc.stdout[-2000:]
    data = json.loads(proc.stdout)
    assert data["units_pending"] == 1 and data["episodes_pending"] == 1 and data["max_decisions_pending"] == 20
    assert data["harness_check"]["episodes"] == 1 and data["unlock"] is None
    assert not nbb.bench_dirs(tmp_path)["units"].exists()
    assert not (nbb.bench_dirs(tmp_path)["plans"] / f"{plan['plan_id']}.progress.json").exists()


def test_smoke_runs_all_units_and_writes_harness_rows(smoke):
    out, plan, path, proc = smoke
    assert proc.returncode == 0, proc.stdout[-3000:]
    assert "RESULT" in proc.stdout
    dirs = nbb.bench_dirs(out)
    for u in plan["units"]:
        assert nbb.unit_state(dirs["units"], u["unit_id"]) == "완료"
        meta = json.loads(nbb.unit_paths(dirs["units"], u["unit_id"])["meta"].read_text(encoding="utf-8"))
        assert meta["unit"]["condition"] == u["condition"] and meta["seconds"] > 0
    prog = json.loads((dirs["plans"] / f"{plan['plan_id']}.progress.json").read_text(encoding="utf-8"))
    assert prog["state"] == "COMPLETED" and prog["done_this_run"] == 4 and not prog["failed"]
    assert not dirs["lock"].exists()
    res = nbb.load_results([dirs["units"]], unit_ids=[u["unit_id"] for u in plan["units"]])
    assert len(res.rows) == 4 and res.arms() == ["R0", "R1"] and res.conditions() == ["legacy_loss30", "nominal"]
    assert res.warnings == []                                   # 하네스가 메타데이터 키와 link_record를 모두 넣는다
    r = res.rows[0]
    assert r["horizon"] == 20 and r["num_agents"] == 4 and r["d95_recheck"] is True and r["params"] == 0
    checks, flagged, _ = nbb.integrity_check(res, plan=plan, reference="R1", units_dir=dirs["units"])
    assert not any(c["등급"] == "오류" for c in checks) and not flagged
    assert nbb.episode_seconds_from_meta(plan, dirs["units"]).keys() == {"R0", "R1"}


def test_second_run_skips_finished_units(smoke):
    out, plan, path, _ = smoke
    proc = _run(path)
    assert proc.returncode == 0
    prog = json.loads((nbb.bench_dirs(out)["plans"] / f"{plan['plan_id']}.progress.json").read_text(encoding="utf-8"))
    assert prog["done_this_run"] == 0 and prog["pending_at_start"] == 0


def test_stop_file_and_stale_part(tmp_path):
    plan, path = _plan(tmp_path, models=("R0", "R1"))
    dirs = nbb.bench_dirs(tmp_path)
    part = nbb.unit_paths(dirs["units"], plan["units"][0]["unit_id"])["part"]
    part.parent.mkdir(parents=True, exist_ok=True)
    part.write_text("{broken\n", encoding="utf-8")                # 중단된 단위의 조각
    proc = _run(path, "--max-units", "1")
    assert proc.returncode == 0, proc.stdout[-2000:]
    assert nbb.unit_state(dirs["units"], plan["units"][0]["unit_id"]) == "완료" and not part.exists()
    nbb.request_stop(tmp_path)
    proc = _run(path)
    prog = json.loads((dirs["plans"] / f"{plan['plan_id']}.progress.json").read_text(encoding="utf-8"))
    assert proc.returncode == 0 and prog["state"] == "STOPPED" and prog["done_this_run"] == 0
    assert nbb.unit_state(dirs["units"], plan["units"][1]["unit_id"]) == "대기"


def test_heldout_without_frozen_record_is_blocked(tmp_path):
    plan, path = _plan(tmp_path, split="test_id")
    proc = _run(path)
    assert proc.returncode == 3 and "BLOCKED" in proc.stdout
    proc = _run(path, "--dry-run")
    assert proc.returncode == 3
    assert not nbb.bench_dirs(tmp_path)["units"].exists()


def test_busy_lock_refuses_second_runner(tmp_path):
    from sim2d_gen2.nbtools.train import process_identity
    plan, path = _plan(tmp_path)
    lock = nbb.bench_dirs(tmp_path)["lock"]
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(json.dumps({"pid": os.getpid(), "create_time": process_identity(os.getpid()), "plan_id": "x"}),
                    encoding="utf-8")
    proc = _run(path)
    assert proc.returncode == 4 and "BUSY" in proc.stdout
    owner = nbb.lock_owner(tmp_path)
    assert owner["alive"] and owner["pid"] == os.getpid()
    lock.write_text(json.dumps({"pid": 999999, "create_time": 1.0}), encoding="utf-8")     # 끝난 프로세스의 잠금
    assert not nbb.lock_owner(tmp_path)["alive"]


def test_bad_plan_file(tmp_path):
    p = tmp_path / "plans" / "x.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps({"format": "other"}), encoding="utf-8")
    assert _run(p).returncode == 2
    assert _run(tmp_path / "missing.json").returncode == 2


def test_learned_checkpoint_unit_goes_through_harness(tmp_path):
    """학습기 형식 체크포인트(무작위 초기화, 학습 없음)를 ``gen2:`` 정책으로 평가하고 메타데이터 키가 채워지는지 본다."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("sim_helper", Path(__file__).with_name("test_nbtools_simulate.py"))
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    learn = tmp_path / "learn"
    model_dir = helper._make_checkpoint(learn)
    trained, scan = nbb.trained_models("scan", learn)
    assert len(trained) == 1 and trained[0].label == model_dir.name and trained[0].kind == "gen2"
    models = nbb.baseline_models(["R1"]) + trained
    maps = nbs.suite_ids(ROOT, "val_v2")[:1]
    out = tmp_path / "out"
    plan = nbb.make_plan(models=models, conditions=nbb.resolve_conditions(["nominal"]), split="val_v2", maps=maps,
                         seeds=[0], n_robots=4, horizon=12)
    path = nbb.write_plan(plan, out)
    proc = _run(path)
    assert proc.returncode == 0, proc.stdout[-3000:]
    res = nbb.load_results([nbb.bench_dirs(out)["units"]])
    assert res.warnings == [] and len(res.rows) == 2
    info = nbb.arm_info(res)
    learned = next(a for a in res.arms() if a != "R1")
    assert info[learned]["kind"] == "learned" and info[learned]["training_seeds"] == [7]
    assert isinstance(info[learned]["params"], int) and info[learned]["params"] > 0
    assert info[learned]["info_class"] == "self" and info[learned]["decoder"] == "argmax"
    c = nbb.compare_all(res, reference="R1", n_boot=50)[0]
    assert c["arm"] == learned and c["n_training_seeds"] == 1 and not c.get("error")
    cap = {r["arm"]: r for r in nbb.capacity_rows(res, learn_root=learn)}
    assert cap[learned]["결정당 추론(ms, 평가)"] != nbb.UNKNOWN
