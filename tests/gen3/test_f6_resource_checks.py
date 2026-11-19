"""F6: 감사 X6(노트북 설계) 결함 수정 시험.

* X6-01: GPU 소속 미확인 점유(소속 불명 PID + 이 프로젝트 학습 몫을 뺀 사용량 > ``gpu_foreign_mb_limit``)는 ``unchecked``로
  기본 거부, ``force_unchecked``일 때만 통과하고 사유가 남는다. 이 컴퓨터의 유휴 목록(권한 오류 PID 1개 + 그래픽 앱, 약 2.5 GiB)과
  이 프로젝트 학습이 도는 상태는 거부하지 않는다.
* X6-02: 학습 커밋 기본 문턱 = 예상 커밋(실제 규모 9.5 GiB, 스모크 3 GiB) + 실행 중 증가분 + 예비 3 GiB. X6 재현(실행 중 1, 한도 2,
  시작 1, 여유 8.7 GiB)은 거부, 13 GiB 이상은 허용.
* X6-03: 재생 시작 함수(``start_job``, ``get_or_run``, ``run_playback``, ``run_job``)가 점검 없이 호출되면 거부. 시작 함수 공용 확인
  (``require_preflight``)이 학습·평가 시작에도 걸린다.
* X6-06: 출력 위치 환경변수의 드라이브 상대 경로와 상대 경로 거부.

실제 프로세스를 띄우지 않는다(실행기는 가짜 함수로 바꾼다). GPU·커밋·CPU 값은 합성 입력이다.
"""
import ast
import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim2d_gen3.nbtools import benchmark as nbb  # noqa: E402
from sim2d_gen3.nbtools import common as nbc  # noqa: E402
from sim2d_gen3.nbtools import simulate as nbs  # noqa: E402
from sim2d_gen3.nbtools import train as nbt  # noqa: E402
from sim2d_gen3.nbtools.common import NotebookToolError  # noqa: E402

nbc.setup_paths(ROOT)
COMMIT_20 = {"commit_free_gb": 20.0, "commit_limit_gb": 86.0, "source": "test"}
OUTSIDE = Path(ROOT.anchor) / "__f6_other_project__"
EXE = sys.executable


def _children():
    import psutil
    return {p.pid for p in psutil.Process().children(recursive=True)}


@pytest.fixture(autouse=True)
def no_leftover_children():
    before = _children()
    yield
    assert _children() - before == set(), "시험이 자식 프로세스를 남겼다"


class _FakeProc:
    TABLE = {}

    def __init__(self, pid):
        if pid not in self.TABLE:
            import psutil
            raise psutil.NoSuchProcess(pid)
        self._i = self.TABLE[pid]

    def cwd(self):
        return self._i["cwd"]

    def cmdline(self):
        return self._i["cmdline"]

    def exe(self):
        return self._i["exe"]


# 2026-11-19 이 컴퓨터의 nvidia-smi --query-compute-apps 출력 일부(메모리는 모두 [N/A])
IDLE_APPS_TEXT = """1516, [Insufficient Permissions], [N/A]
9316, C:\\Windows\\explorer.exe, [N/A]
11908, C:\\Windows\\SystemApps\\Microsoft.Windows.StartMenuExperienceHost_cw5n1h2txyewy\\StartMenuExperienceHost.exe, [N/A]
11528, C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe, [N/A]
23704, C:\\Users\\x\\AppData\\Local\\Programs\\orca\\Orca.exe, [N/A]
"""
B0_PID = 67804


@pytest.fixture
def fake_procs(monkeypatch):
    import psutil
    _FakeProc.TABLE = {
        9316: {"cwd": "C:/Windows", "cmdline": [], "exe": "C:/Windows/explorer.exe"},
        11908: {"cwd": "C:/Windows", "cmdline": [], "exe": "C:/Windows/StartMenuExperienceHost.exe"},
        11528: {"cwd": "C:/x", "cmdline": [], "exe": "C:/Program Files/Google/Chrome/Application/chrome.exe"},
        23704: {"cwd": "C:/x", "cmdline": [], "exe": "C:/x/Orca.exe"},
        B0_PID: {"cwd": str(ROOT), "cmdline": [EXE, "-m", "sim2d_gen3.learn.run", "--spec", "s.json"], "exe": EXE},
        4242: {"cwd": str(OUTSIDE), "cmdline": [EXE, "train.py"], "exe": EXE},
        5151: {"cwd": str(ROOT / "notebooks"), "cmdline": [EXE, "-m", "ipykernel_launcher"], "exe": EXE},
    }
    monkeypatch.setattr(psutil, "Process", _FakeProc)


def _gpu(used, extra_apps_text=""):
    return {"gpus": [{"memory_used_mib": float(used)}],
            "apps": nbt.parse_compute_apps(IDLE_APPS_TEXT + extra_apps_text)}


def _pf(gpu, **kw):
    base = dict(n_to_start=1, running=0, max_parallel=1, commit=COMMIT_20, cpu_reasons=[], device="cpu")
    base.update(kw)
    return nbt.preflight(ROOT, gpu=gpu, **base)


# ---------------------------------------------------------------------------------------------- X6-01
def test_idle_machine_listing_is_not_refused(fake_procs):
    """이 컴퓨터의 유휴 상태: 권한 오류 PID 1개 + 그래픽 앱, 사용 약 2.5 GiB -> 거부하지 않는다."""
    pf = _pf(_gpu(2560))
    assert pf.ok and pf.unchecked == [], pf.reasons
    row = next(r for r in pf.rows if r["점검"] == "GPU 점유")
    assert row["결과"] == "통과" and "소속 불명 1" in row["값"]


def test_own_training_running_is_not_refused(fake_procs):
    """이 프로젝트 B0 학습(메모리 [N/A])이 도는 상태(2026-11-19 실측 8,778 MiB): 학습 몫 6,600 MiB를 빼면 2,178 MiB."""
    pf = _pf(_gpu(8778, f"{B0_PID}, {EXE}, [N/A]\n"))
    assert pf.ok and pf.unchecked == [], pf.reasons
    own = [a for a in pf.gpu_apps if a["pid"] == B0_PID][0]
    assert own["소속"] == "이 프로젝트" and own["이 프로젝트 학습"] == "예"


def test_x6_repro_unknown_gpu_owner_is_refused_by_default(fake_procs):
    """감사 재현: 소속 불명 + GPU 9000 MiB + 커밋 20 GiB. 예전에는 ok=True, unchecked=[]."""
    gpu = {"gpus": [{"memory_used_mib": 9000.0}],
           "apps": [{"pid": 99999999, "process_name": "[Insufficient Permissions]", "used_memory_mib": None}]}
    pf = nbt.preflight(ROOT, n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=6, device="cpu", gpu=gpu,
                       commit=COMMIT_20, cpu_reasons=[])
    assert not pf.ok and any("소속을 알 수 없는 GPU" in u for u in pf.unchecked)
    assert next(r for r in pf.rows if r["점검"] == "GPU 점유")["결과"] == "확인하지 못함"
    with pytest.warns(UserWarning, match="FORCE_START_UNCHECKED"):
        forced = nbt.preflight(ROOT, n_to_start=1, running=0, max_parallel=1, min_commit_free_gb=6, device="cpu",
                               gpu=gpu, commit=COMMIT_20, cpu_reasons=[], force_unchecked=True)
    assert forced.ok and any("소속을 알 수 없는 GPU" in f for f in forced.forced)
    row = next(r for r in forced.rows if r["점검"].startswith("강제 시작"))
    assert "소속을 알 수 없는 GPU" in row["값"]                      # 사유가 표(와 시작 기록)에 남는다


def test_unknown_owner_with_own_kernel_is_not_counted_as_training(fake_procs):
    """이 프로젝트 커널(학습기 아님)의 몫은 빼지 않는다: 소속 불명 + 이 프로젝트 커널 + 9000 MiB -> 미확인으로 거부."""
    pf = _pf(_gpu(9000, "5151, " + EXE + ", [N/A]\n"))
    assert not pf.ok and pf.unchecked
    assert [a for a in pf.gpu_apps if a["pid"] == 5151][0]["이 프로젝트 학습"] == "-"


def test_limit_is_an_argument_and_known_memory_is_used(fake_procs):
    gpu = _gpu(9500, f"{B0_PID}, {EXE}, 7000\n")                      # 표시된 학습 몫 7000 -> 남는 2500
    assert _pf(gpu).ok
    assert not _pf(gpu, gpu_foreign_mb_limit=2000).ok                  # 한도를 낮추면 거부
    assert _pf(_gpu(6000), gpu_foreign_mb_limit=8000).ok               # 한도를 올리면 통과


def test_other_project_python_still_refused_even_with_force(fake_procs):
    gpu = _gpu(3000, f"4242, {EXE}, 900\n")
    pf = _pf(gpu)
    assert not pf.ok and any("다른 프로젝트의 파이썬 GPU" in r for r in pf.reasons)
    with pytest.warns(UserWarning):
        assert not _pf(_gpu(9000, f"4242, {EXE}, 900\n"), force_unchecked=True).ok


# ---------------------------------------------------------------------------------------------- X6-02
def _commit(free):
    return {"commit_free_gb": float(free), "commit_limit_gb": 86.0, "source": "test"}


QUIET = {"gpus": [{"memory_used_mib": 100.0}], "apps": []}


def test_x6_repro_commit_default_refuses_and_13gb_allows():
    """감사 재현: 실행 중 1, 한도 2, 새 시작 1, 여유 약 8.7 GiB. 기본(실제 규모 9.5 + 예비 3 = 12.5)은 거부, 13 GiB는 허용."""
    kw = dict(n_to_start=1, running=1, max_parallel=2, gpu=QUIET, cpu_reasons=[], device="cpu")
    pf = nbt.preflight(ROOT, commit=_commit(8.7), **kw)
    assert not pf.ok and any("커밋 여유 부족" in r for r in pf.reasons) and pf.need_commit_gb == pytest.approx(12.5)
    assert nbt.preflight(ROOT, commit=_commit(13.0), **kw).ok
    # 감사 probe처럼 예전 이름 6을 넘겨도 예비분이 더해져 8.7 GiB에서는 거부된다(6 + 3 = 9)
    assert not nbt.preflight(ROOT, commit=_commit(8.7), min_commit_free_gb=6, **kw).ok


def test_running_growth_is_counted_when_measured():
    """실행 중 학습의 지금 커밋을 재면 남은 증가분을 더한다: 막 시작한 학습(2 GiB)은 7.5 GiB가 더 늘 수 있다."""
    kw = dict(n_to_start=1, running=1, max_parallel=2, gpu=QUIET, cpu_reasons=[], device="cpu")
    just_started = nbt.preflight(ROOT, commit=_commit(15.0), running_commit_gb=[2.0], **kw)
    assert not just_started.ok and just_started.need_commit_gb == pytest.approx(9.5 + 7.5 + 3.0)
    steady = nbt.preflight(ROOT, commit=_commit(13.0), running_commit_gb=[8.91], **kw)
    assert not steady.ok and steady.need_commit_gb == pytest.approx(9.5 + 0.59 + 3.0)
    assert nbt.preflight(ROOT, commit=_commit(13.2), running_commit_gb=[8.91], **kw).ok


def test_expected_commit_per_item_and_status_view():
    kw = dict(running=0, max_parallel=4, gpu=QUIET, cpu_reasons=[], device="cpu")
    pf = nbt.preflight(ROOT, n_to_start=2, expected_commit_gb=[9.5, 3.0], commit=_commit(15.0), **kw)
    assert pf.need_commit_gb == pytest.approx(15.5) and not pf.ok
    view = nbt.preflight(ROOT, n_to_start=0, commit=_commit(1.0), **kw)
    assert view.ok and view.need_commit_gb == 0.0 and view.n_to_start == 0


def _spec(n, roll, wh):
    return {"team": {"n_robots": n}, "course": {"map_shape_wh": list(wh)}, "train": {"ppo": {"rollout_steps": roll}}}


def test_train_commit_estimate_real_scale_and_smoke():
    gb, why = nbt.train_commit_estimate(_spec(16, 128, (240, 160)))
    assert gb == nbt.REAL_SCALE_TRAIN_COMMIT_GB == 9.5 and "8.91" in why
    gb, why = nbt.train_commit_estimate(_spec(4, 16, (60, 40)))
    assert gb == nbt.SMALL_TRAIN_COMMIT_GB == 3.0 and "작은 설정" in why
    gb, _ = nbt.train_commit_estimate(_spec(32, 128, (240, 160)))
    assert gb > 9.5                                                   # 버퍼가 실측 설정보다 크면 더 크게 본다
    from sim2d_gen3.experiment.presets import get_preset
    real = get_preset("b0_nominal").to_dict()
    assert nbt.train_commit_estimate(real)[0] == 9.5


def test_notebook11_defaults_and_plan_column():
    nb = json.loads((ROOT / "notebooks" / "backup" / "11_gen2_train.ipynb").read_text(encoding="utf-8"))
    cells = {c["id"]: "".join(c["source"]) for c in nb["cells"]}
    consts = {}
    for node in ast.walk(ast.parse(cells["nb11-vars"])):
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant):
            consts[node.targets[0].id] = node.value.value
    assert "MIN_COMMIT_FREE_GB" not in consts
    assert consts["EXPECTED_COMMIT_GB"] is None and consts["COMMIT_RESERVE_GB"] == 3.0
    assert consts["GPU_FOREIGN_MB_LIMIT"] == 4096
    text = "\n".join(cells.values())
    assert "실측 전" not in cells["nb11-vars"] and "8.91" in text
    assert "expected_commit_gb=" in cells["nb11-start-check"] and "reserve_gb=COMMIT_RESERVE_GB" in cells["nb11-start-check"]
    a = nbt.Arm("b0", _spec(16, 128, (240, 160)))
    it = nbt.PlanItem(a, 7, "core", "", "12345678", {"code": "none"}, None, {"total_decisions": 1})
    row = nbt.plan_rows([it])[0]
    assert row["expected_commit_gb"] == 9.5 and "실측" in row["커밋 근거"]


def test_notebook13_eval_check_uses_common_function_with_eval_purpose():
    nb = json.loads((ROOT / "notebooks" / "backup" / "13_gen2_benchmark.ipynb").read_text(encoding="utf-8"))
    cells = {c["id"]: "".join(c["source"]) for c in nb["cells"]}
    assert "nbt.preflight(" in cells["nb13-start-check"] and 'purpose="eval"' in cells["nb13-start-check"]
    assert "reserve_gb=COMMIT_RESERVE_GB" in cells["nb13-start-check"]
    assert "MIN_COMMIT_FREE_GB" not in "".join(cells.values())


# ---------------------------------------------------------------------------------------------- 시작 함수 강제
def _ok(purpose, n=1, age=0.0):
    return nbt.Preflight(ok=True, rows=[], reasons=[], n_to_start=n, purpose=purpose, checked_at=time.time() - age)


def test_require_preflight_rules():
    with pytest.raises(NotebookToolError, match="하지 않았다"):
        nbt.require_preflight(None)
    with pytest.raises(NotebookToolError, match="통과하지 못해"):
        nbt.require_preflight(nbt.Preflight(ok=False, rows=[], reasons=["x"]))
    with pytest.raises(NotebookToolError, match="상태 보기용"):
        nbt.require_preflight(_ok("train", n=0))
    with pytest.raises(NotebookToolError, match="용도"):
        nbt.require_preflight(_ok("train"), purpose="playback")
    with pytest.raises(NotebookToolError, match="초 전"):
        nbt.require_preflight(_ok("train", age=nbt.PREFLIGHT_MAX_AGE_S + 5), purpose="train")
    assert nbt.require_preflight(_ok("train", n=2), n=2, purpose="train") == []


def test_start_runs_and_start_eval_enforce_inside(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(nbt, "launch_detached", lambda *a, **k: calls.append(a) or {"pid": 1, "create_time": 0.0})
    it = nbt.PlanItem(nbt.Arm("f6", {"method": {"name": "B0"}}), 7, "runner", "", "12345678", {"code": "none"}, None,
                      {"total_decisions": 1})
    status_view = nbt.preflight(ROOT, n_to_start=0, running=0, max_parallel=1, gpu=QUIET, commit=_commit(50),
                                cpu_reasons=[], device="cpu")
    for bad in (None, status_view, _ok("train", age=nbt.PREFLIGHT_MAX_AGE_S + 5), _ok("eval")):
        with pytest.raises(NotebookToolError):
            nbt.start_runs([it], enabled=True, root=ROOT, out_root=tmp_path, out_dir=tmp_path, max_parallel=1,
                           preflight_report=bad, command_builder=lambda *a, **k: ["never"])
    plan = {"split": "val_v2", "unlock_record": None, "plan_id": "f6", "units": []}
    for bad in (None, _ok("train"), _ok("eval", age=nbt.PREFLIGHT_MAX_AGE_S + 5)):
        with pytest.raises(NotebookToolError):
            nbb.start_eval(plan, enabled=True, root=ROOT, out_dir=tmp_path / "bench", preflight_report=bad)
    assert calls == []


# ---------------------------------------------------------------------------------------------- X6-03 재생
@pytest.fixture
def episode():
    ids = nbs.suite_ids(ROOT, "val_v2")
    return nbs.episode_config(map_id=ids[0], split="val_v2", seed=0, n_robots=3, condition="nominal", max_decisions=3)


MODEL = {"label": "R0", "policy": "r0_nearest", "rules": "off", "kind": "baseline"}


def test_playback_functions_refuse_without_check(tmp_path, episode, monkeypatch):
    launched = []
    monkeypatch.setattr(nbt, "launch_detached", lambda *a, **k: launched.append(a) or {"pid": 1, "create_time": 0.0})
    job = nbs.write_job(tmp_path / "pb", ROOT, episode, [MODEL])
    with pytest.raises(NotebookToolError, match="하지 않았다"):
        nbs.start_job(job, enabled=True, root=ROOT)                     # 감사 X6-03 재현: 예전에는 '시작함'
    with pytest.raises(NotebookToolError):
        nbs.start_job(job, enabled=True, root=ROOT, preflight_report=_ok("train"))     # 다른 용도
    with pytest.raises(NotebookToolError):
        nbs.start_job(job, enabled=True, root=ROOT,
                      preflight_report=nbt.Preflight(ok=False, rows=[], reasons=["커밋 여유 부족"]))
    assert launched == []
    with pytest.raises(NotebookToolError, match="점검 기록이 없다"):
        nbs.run_job(job)                                               # start_job을 거치지 않은 작업 파일
    with pytest.raises(NotebookToolError):
        nbs.get_or_run(ROOT, tmp_path / "pb", MODEL, episode, run=True)
    with pytest.raises(NotebookToolError):
        nbs.run_playback(ROOT, MODEL, episode)
    assert nbs.get_or_run(ROOT, tmp_path / "pb", MODEL, episode, run=False) == (None, "없음")   # 읽기만은 점검 불필요


def test_start_job_with_check_records_it_and_refuses_second_job(tmp_path, episode, monkeypatch):
    launched = []
    me = {"pid": os.getpid(), "create_time": nbt.process_identity(os.getpid())}
    monkeypatch.setattr(nbt, "launch_detached", lambda *a, **k: launched.append(a) or dict(me))
    job = nbs.write_job(tmp_path / "pb", ROOT, episode, [MODEL])
    out = nbs.start_job(job, enabled=True, root=ROOT, preflight_report=_ok("playback"))
    assert out["결과"] == "시작함" and len(launched) == 1
    data = json.loads(job.read_text(encoding="utf-8"))
    assert data["preflight"]["ok"] is True and data["preflight"]["forced_unchecked"] == []
    time.sleep(1.1)
    job2 = nbs.write_job(tmp_path / "pb", ROOT, episode, [MODEL])
    again = nbs.start_job(job2, enabled=True, root=ROOT, preflight_report=_ok("playback"))
    assert again["결과"].startswith("거부: 재생 작업이 이미 돌고 있다") and len(launched) == 1
    assert len(nbs.running_playback_jobs(tmp_path / "pb")) == 1


def test_playback_preflight_estimate_and_gate(tmp_path, episode):
    ep16 = dict(episode, n_robots=16, max_decisions=1200, frame_every=20)
    gb_val, why = nbs.playback_commit_estimate(ep16, (160, 240))
    gb_arena, _ = nbs.playback_commit_estimate(ep16, (625, 625))
    gb_unknown, why_u = nbs.playback_commit_estimate(ep16, None)
    assert 3.0 < gb_val < gb_arena == gb_unknown and "실측 전" in why and "625" in why_u
    kw = dict(gpu=QUIET, cpu_reasons=[])
    pf = nbs.playback_preflight(ROOT, tmp_path / "pb", ep16, map_hw=(625, 625), commit=_commit(5.0), **kw)
    assert not pf.ok and pf.purpose == "playback" and pf.rows[0]["점검"] == "재생 예상 커밋"
    assert pf.need_commit_gb == pytest.approx(gb_arena + 3.0)
    ok = nbs.playback_preflight(ROOT, tmp_path / "pb", ep16, map_hw=(625, 625), commit=_commit(20.0), **kw)
    assert ok.ok and nbt.require_preflight(ok, purpose="playback") == []
    gpu_bad = {"gpus": [{"memory_used_mib": 9000.0}],
               "apps": [{"pid": 99999999, "process_name": "[Insufficient Permissions]", "used_memory_mib": None}]}
    assert not nbs.playback_preflight(ROOT, tmp_path / "pb", ep16, map_hw=(160, 240), commit=_commit(20.0),
                                      gpu=gpu_bad, cpu_reasons=[]).ok
    shape = nbs.map_shape_hw(ROOT, "val_v2", episode["map_id"])
    assert shape is not None and len(shape) == 2


def test_notebook12_run_cell_checks_before_both_modes():
    nb = json.loads((ROOT / "notebooks" / "backup" / "12_gen2_simulate.ipynb").read_text(encoding="utf-8"))
    cells = {c["id"]: "".join(c["source"]) for c in nb["cells"]}
    run = cells["nb12-playback-run"]
    assert run.index("nbs.playback_preflight(") < run.index("nbs.start_job(")
    assert "preflight_report=PLAYBACK_PREFLIGHT" in run and run.count("nbs.playback_preflight(") == 2
    assert "nbs.playback_preflight(" in cells["nb12-playback-check"]
    assert "FORCE_START_UNCHECKED = False" in cells["nb12-vars"]


# ---------------------------------------------------------------------------------------------- X6-06
def test_output_location_requires_absolute(monkeypatch, tmp_path):
    with pytest.raises(NotebookToolError, match="드라이브 상대 경로"):
        nbc.check_output_location("C:AIMLAB/foo", ROOT)                 # 감사 재현: 예전에는 <프로젝트>/AIMLAB/foo
    with pytest.raises(NotebookToolError, match="상대 경로"):
        nbc.check_output_location("outputs/gen3/x", ROOT)
    assert nbc.check_output_location(str(tmp_path), ROOT) == tmp_path.resolve()
    monkeypatch.setenv(nbc.OUTPUT_ENV, "C:AIMLAB/foo")
    with pytest.raises(NotebookToolError, match="절대 경로로 고친다"):
        nbc.output_root(ROOT)
    monkeypatch.setenv(nbt.OUT_ROOT_ENV, "relative/learn")
    with pytest.raises(NotebookToolError, match="상대 경로"):
        nbt.learn_out_root(ROOT)
