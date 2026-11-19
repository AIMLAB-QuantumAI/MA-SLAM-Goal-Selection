"""F3 수정 시험(감사 X4b): 시작 전 점검의 미확인 처리(X4B-04), 시작 셀 중복 시작(X4B-05), 로그 꼬리 상한(X4B-06),
출력 폴더 환경변수의 봉인 폴더 거부(10번).

감사 재현 입력(``.tmp/x4_audit/x4b_repro.py``, ``x4b_launch.py``)을 고정한다. 실제 프로세스를 띄우지 않는다(``launch_detached``를
가짜 함수로 바꾼다). 시험 끝에 이 시험이 남긴 자식 프로세스가 없음을 단언한다.
"""
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim2d_gen3.nbtools import common as nbc  # noqa: E402
from sim2d_gen3.nbtools import train as nbt  # noqa: E402

COMMIT_OK = {"commit_free_gb": 40.0, "commit_limit_gb": 80.0, "source": "test"}
QUIET = {"gpus": [{"memory_used_mib": 100.0}], "apps": []}


def _children():
    import psutil
    return {p.pid for p in psutil.Process().children(recursive=True)}


@pytest.fixture(autouse=True)
def no_leftover_children():
    before = _children()
    yield
    assert _children() - before == set(), "시험이 자식 프로세스를 남겼다"


# ---------------------------------------------------------------------------------------------- X4B-04
def test_unknown_checks_refuse_start():
    """감사 재현: gpu=None, commit_free_gb=None, cpu_reasons=None이면 예전에는 ok=True, reasons=[]였다."""
    pf = nbt.preflight(ROOT, n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=10, gpu=None,
                       commit={"commit_free_gb": None}, cpu_reasons=None)
    assert pf.ok is False and len(pf.unchecked) == 3 and len(pf.reasons) == 3
    assert any("GPU" in r for r in pf.reasons) and any("커밋" in r for r in pf.reasons)
    assert any("cpu_gate" in r for r in pf.reasons)


def test_each_unknown_alone_refuses():
    kw = dict(n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=1)
    assert not nbt.preflight(ROOT, gpu=None, commit=COMMIT_OK, cpu_reasons=[], **kw).ok
    assert not nbt.preflight(ROOT, gpu=QUIET, commit={"commit_free_gb": None}, cpu_reasons=[], **kw).ok
    assert not nbt.preflight(ROOT, gpu=QUIET, commit=COMMIT_OK, cpu_reasons=None, **kw).ok
    assert nbt.preflight(ROOT, gpu=QUIET, commit=COMMIT_OK, cpu_reasons=None, check_cpu_gate=False, **kw).ok


def test_cpu_run_without_nvidia_smi_differs_from_query_failure():
    kw = dict(n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=1, commit=COMMIT_OK, cpu_reasons=[])
    assert nbt.preflight(ROOT, gpu=nbt.GPU_ABSENT, device="cpu", **kw).ok                 # GPU 없는 컴퓨터, CPU 실행
    assert not nbt.preflight(ROOT, gpu=nbt.GPU_ABSENT, device=None, **kw).ok               # 장치 auto: 미확인
    assert not nbt.preflight(ROOT, gpu=nbt.GPU_ABSENT, device="cuda", **kw).ok
    assert not nbt.preflight(ROOT, gpu=None, device="cpu", **kw).ok                        # 질의 실패는 CPU도 거부


def test_force_switch_passes_only_unknowns_and_is_recorded(tmp_path):
    kw = dict(n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=1, cpu_reasons=[])
    with pytest.warns(UserWarning, match="FORCE_START_UNCHECKED"):
        pf = nbt.preflight(ROOT, gpu=None, commit=COMMIT_OK, force_unchecked=True, **kw)
    assert pf.ok and pf.forced and any("강제" in r["점검"] for r in pf.rows)
    busy = {"gpus": [{"memory_used_mib": 9000.0}], "apps": []}
    with pytest.warns(UserWarning):
        assert not nbt.preflight(ROOT, gpu=busy, commit={"commit_free_gb": None}, force_unchecked=True, **kw).ok
    # 강제 시작은 시작 기록에 남는다
    it, out = _item(tmp_path)
    with patch.object(nbt, "launch_detached", _fake_launch([])), patch.object(nbt, "run_name_for", lambda *a, **k: "f3run"):
        res = nbt.start_runs([it], enabled=True, root=ROOT, out_root=out, out_dir=out, max_parallel=1,
                             preflight_report=pf, command_builder=lambda *a, **k: ["never_executed"])
    assert res[0]["결과"] == "시작함" and "강제 시작(확인하지 못한 점검)" in res[0]
    rec = json.loads((out / "launches" / f"{it.key}.json").read_text(encoding="utf-8"))
    assert rec["forced_unchecked"] == pf.forced


@pytest.mark.skipif(os.name != "nt", reason="Windows 커밋 API 경로")
def test_windows_commit_api_failure_is_not_replaced_by_physical_memory(monkeypatch):
    import ctypes
    monkeypatch.setattr(ctypes.windll.psapi, "GetPerformanceInfo", lambda *a: 0)
    c = nbt.commit_status()
    assert c["commit_free_gb"] is None and c["source"].startswith("확인하지 못함")
    assert c["physical_available_gb"] is not None
    pf = nbt.preflight(ROOT, n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=1, gpu=QUIET, commit=c,
                       cpu_reasons=[])
    assert not pf.ok and any("물리 가용 메모리로 대신하지 않는다" in r for r in pf.reasons)


# ---------------------------------------------------------------------------------------------- X4B-05
def _item(tmp_path, state=None):
    a = nbt.Arm("audit", {"method": {"name": "B0"}})
    it = nbt.PlanItem(a, 7, "runner", "", "12345678", state or {"code": "none"}, None, {"total_decisions": 1})
    out = tmp_path / "x4b_launch"
    return it, out


def _fake_launch(calls):
    def fake(*args, **kwargs):
        calls.append(args)
        return {"pid": os.getpid(), "create_time": nbt.process_identity(os.getpid())}
    return fake


def test_same_plan_item_twice_starts_once(tmp_path):
    """감사 재현(x4b_launch.py): 같은 PlanItem과 통과한 점검을 두 번 넘기면 예전에는 두 번 모두 '시작함'(launch_calls=2)."""
    it, out = _item(tmp_path)
    calls = []
    ok = nbt.Preflight(True, [], [])
    with patch.object(nbt, "launch_detached", _fake_launch(calls)), \
            patch.object(nbt, "run_name_for", lambda *a, **k: "audit_run"):
        results = [nbt.start_runs([it], enabled=True, root=ROOT, out_root=out, out_dir=out, max_parallel=1,
                                  preflight_report=ok, command_builder=lambda *a, **kw: ["never_executed"])
                   for _ in range(2)]
    assert len(calls) == 1
    assert results[0][0]["결과"] == "시작함" and results[1][0]["결과"].startswith("건너뜀: 이미 실행 중")
    assert not list((out / "launches").glob("*.lock"))


def test_completed_run_is_skipped_even_with_stale_plan_state(tmp_path):
    it, out = _item(tmp_path)
    logs = out / "logs" / "old_run_12345678_s7"
    logs.mkdir(parents=True)
    (logs / "status.json").write_text(json.dumps({"state": "COMPLETED", "pid": 999999}), encoding="utf-8")
    calls = []
    with patch.object(nbt, "launch_detached", _fake_launch(calls)):
        res = nbt.start_runs([it], enabled=True, root=ROOT, out_root=out, out_dir=out / "nb", max_parallel=1,
                             preflight_report=nbt.Preflight(True, [], []),
                             command_builder=lambda *a, **kw: ["never_executed"])
    assert calls == [] and res[0]["결과"].startswith("건너뜀: 이미 완료")


def test_total_parallel_limit_is_recounted_inside_the_lock(tmp_path):
    it, out = _item(tmp_path)
    launches = out / "launches"
    launches.mkdir(parents=True)
    other = {"format": nbt.LAUNCH_FORMAT, "key": "other_s1", "pid": os.getpid(),
             "create_time": nbt.process_identity(os.getpid()), "started_at": "2026-11-19T00:00:00"}
    (launches / "other_s1.json").write_text(json.dumps(other), encoding="utf-8")      # 다른 셀이 이미 시작한 실행
    calls = []
    with patch.object(nbt, "launch_detached", _fake_launch(calls)):
        res = nbt.start_runs([it], enabled=True, root=ROOT, out_root=out, out_dir=out, max_parallel=1,
                             preflight_report=nbt.Preflight(True, [], []), total_max_parallel=1,
                             command_builder=lambda *a, **kw: ["never_executed"])
    assert calls == [] and "동시 실행 한도" in res[0]["결과"]


def test_global_start_lock_held_by_live_cell_refuses(tmp_path):
    it, out = _item(tmp_path)
    (out / "launches").mkdir(parents=True)
    (out / "launches" / "start_all.lock").write_text(json.dumps({"pid": os.getpid()}), encoding="utf-8")
    res = nbt.start_runs([it], enabled=True, root=ROOT, out_root=out, out_dir=out, max_parallel=1,
                         preflight_report=nbt.Preflight(True, [], []), command_builder=lambda *a, **kw: ["x"])
    assert res[0]["결과"].startswith("거부: 다른 셀이 학습을 시작하는 중")


# ---------------------------------------------------------------------------------------------- X4B-06
def test_partial_record_is_bounded(tmp_path):
    """감사 재현: 줄바꿈 없는 10,000바이트를 max_bytes=1000으로 10번 읽으면 예전에는 _partial이 10,000바이트였다."""
    p = tmp_path / "long.jsonl"
    p.write_bytes(b"x" * 10000)
    t = nbt.JsonlTail(p, max_record_bytes=4096)
    for _ in range(10):
        t.read(max_bytes=1000)
    assert len(t._partial) <= 4096 and t.oversize == 1
    with open(p, "ab") as f:
        f.write(b"yyyy\n" + json.dumps({"ok": 1}).encode() + b"\n")
    while t.read(max_bytes=1000):
        pass
    t.read(max_bytes=1000)
    assert [r for r in t.rows] == [{"ok": 1}] and t.bad == 0 and t.oversize == 1


def test_default_record_bound_is_one_mebibyte(tmp_path):
    p = tmp_path / "big.jsonl"
    p.write_bytes(b"z" * (3 << 20))
    t = nbt.JsonlTail(p)
    assert t.max_record_bytes == 1 << 20
    for _ in range(8):
        t.read(max_bytes=1 << 19)
    assert len(t._partial) <= (1 << 20) and t.oversize == 1


def test_overlong_complete_line_inside_chunk_is_dropped(tmp_path):
    p = tmp_path / "m.jsonl"
    p.write_bytes(b'{"a": "' + b"q" * 300 + b'"}\n' + json.dumps({"b": 2}).encode() + b"\n")
    t = nbt.JsonlTail(p, max_record_bytes=100)
    assert t.read() == 1 and list(t.rows) == [{"b": 2}] and t.oversize == 1


# ---------------------------------------------------------------------------------------------- 10번(c)
@pytest.mark.parametrize("sealed", ["sim2d", "controllers", "planners", "safety", "sim2d/sub", "env.py"])
def test_output_env_vars_refuse_sealed_locations(monkeypatch, sealed):
    target = str(ROOT / sealed)
    monkeypatch.setenv(nbc.OUTPUT_ENV, target)
    with pytest.raises(nbc.NotebookToolError, match="봉인"):
        nbc.output_root(ROOT)
    monkeypatch.delenv(nbc.OUTPUT_ENV)
    monkeypatch.setenv(nbt.OUT_ROOT_ENV, target)
    with pytest.raises(nbc.NotebookToolError, match="봉인"):
        nbt.learn_out_root(ROOT)


def test_output_env_vars_allow_normal_locations(monkeypatch, tmp_path):
    monkeypatch.setenv(nbc.OUTPUT_ENV, str(ROOT / "outputs" / "gen3_test"))
    assert nbc.output_root(ROOT) == (ROOT / "outputs" / "gen3_test").resolve()
    monkeypatch.setenv(nbt.OUT_ROOT_ENV, str(ROOT))                          # 학습기 기본 뿌리(프로젝트 루트)는 허용
    assert nbt.learn_out_root(ROOT) == ROOT.resolve()
    monkeypatch.setenv(nbt.OUT_ROOT_ENV, str(tmp_path))
    assert nbt.learn_out_root(ROOT) == tmp_path.resolve()
