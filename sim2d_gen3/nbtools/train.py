"""노트북 11(학습)의 도구: 계획표, 실행 상태 판정, 시작 전 점검, 독립 프로세스 시작, 꼬리 읽기, 곡선, 중단·재개, 모델 카드.

계약: ``docs/research/stage1_experiment_framework_plan_20261118.md`` 6절(학습기), 7절(노트북 11).
학습기 쪽 규칙(출력 위치, 잠금, 재개)은 ``sim2d_gen3/learn/trainer.py`` 머리말을 따른다. 이 파일은 학습기를 고치지 않고
**명령을 만들어 독립 프로세스로 띄우고, 학습기가 쓴 파일을 읽기만 한다.**

규약
----
* 실행 스위치가 꺼져 있으면 아무것도 시작하지 않는다(``start_runs(enabled=False)``는 계획만 돌려준다).
* 학습은 노트북 커널과 독립된 프로세스로 시작한다(Windows ``DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP``, 그 밖의
  운영체제는 새 세션). 표준 출력은 파일로 보낸다. 커널을 닫아도 학습은 계속된다.
* 시작 기록(launch record)은 노트북 출력 폴더의 ``launches/``에 쓴다. 학습기 기록(``logs/<이름>/``, ``model/<이름>/``)은
  학습기의 출력 뿌리(``MA_SLAM_GEN3_OUT_ROOT`` 또는 프로젝트 루트, ``trainer.default_out_root``와 같은 규칙)에 생긴다.
* 감시는 메모리를 무한히 늘리지 않는다: ``JsonlTail``은 읽은 위치를 기억하고 최근 행만 고정 길이 큐에 두며,
  ``TextTail``은 파일 끝 일부만 읽는다. 곡선 함수는 그림을 돌려주고 호출자가 ``plt.close``한다(``watch_loop``는 매
  갱신마다 닫는다).
* 보류 집합(``test_*``)은 학습·선택에 들어갈 수 없다(학습기 ``spec_adapter``가 거부). 이 파일은 동결 기록을 만들지 않는다.
"""
from __future__ import annotations

import copy
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from .common import NotebookToolError, safe_join

LAUNCH_FORMAT = "gen2_nb11_launch_v1"
CARD_FORMAT = "gen2_nb11_card_v1"
OUT_ROOT_ENV = "MA_SLAM_GEN3_OUT_ROOT"          # trainer.OUT_ROOT_ENV와 같다(시험으로 대조)
RUNNER_MODULES = {"core": "sim2d_gen3.learn.run", "bc_runner": "sim2d_gen3.learn.modules.bc_runner"}
RUNNER_FILES = {"core": ("sim2d_gen3", "learn", "run.py"),
                "bc_runner": ("sim2d_gen3", "learn", "modules", "bc_runner.py")}
STATE_KO = {"none": "없음", "starting": "시작 중", "running": "실행 중", "completed": "완료", "failed": "실패",
            "stopped": "중단", "stale": "중단(비정상 종료)", "heuristic": "비학습(학습 없음)",
            "unsupported": "미구현"}
INFO_COLORS = {"self": "#1f77b4", "heuristic_guided": "#ff7f0e", "train_privileged": "#2ca02c",
               "heuristic_guided+train_privileged": "#9467bd"}
CHECKPOINT_NAMES = ("best.pt", "last.pt", "e1_bc_last.pt", "e2_ppo_best.pt", "e2_ppo_last.pt")
LINK_NOTICE = ("링크는 측정으로 보정되지 않은 표준 모형 기반 합성 링크(실제와 비슷하게 설계한 합성 링크)다. "
               "학습 곡선과 선택 평가 값은 이 합성 링크 위의 값이며 실측 일반화를 뜻하지 않는다.")

# [F6 X6-01, X6-02] 자원 점검 기본값과 근거(docs/research/proposal/20261119_f6_notes.md 2절).
# 실측: J1a 실제 규모 B0 학습(16대, 240x160, 롤아웃 128, CUDA) 한 프로세스의 커밋 PrivatePageCount 9,565,274,112 바이트
# (약 8.91 GiB, 20261119_real_scale_notes.md 5절). 기본 예상 커밋은 이 값을 올림한 9.5 GiB다.
# 실측값은 기계와 설정에 따라 다르므로 계획표의 expected_commit_gb(노트북 11 EXPECTED_COMMIT_GB)를 바꿀 수 있다.
REAL_SCALE_TRAIN_COMMIT_GB = 9.5      # 실제 규모 학습 한 프로세스(실측 8.91 GiB 올림)
SMALL_TRAIN_COMMIT_GB = 3.0           # 스모크·작은 설정(롤아웃 관측 버퍼 0.25 GiB 미만) 한 프로세스. 추정(실측 전)
EVAL_RUNNER_COMMIT_GB = 4.0           # 평가 실행기(노트북 13) 한 프로세스. 추정(실측 전)
COMMIT_RESERVE_GB = 3.0               # 시작 뒤에도 남아야 할 예비분(커널과 다른 할당)
REAL_SCALE_BUFFER_GB = 16 * 128 * 5 * 240 * 160 * 4 / 2 ** 30   # 실측 설정의 롤아웃 관측 버퍼(약 1.57 GiB)
SMALL_BUFFER_GB = 0.25
GPU_FOREIGN_MB_LIMIT = 4096.0         # 소속 불명 GPU 프로세스가 있을 때 '이 프로젝트 학습 몫'을 뺀 사용량의 상한(MiB)
OWN_TRAIN_GPU_MIB = 6600.0            # 메모리 표시가 없는(WDDM [N/A]) 이 프로젝트 학습 한 개의 GPU 몫. J1a 실측 2.6 -> 9.0 GB
PREFLIGHT_MAX_AGE_S = 900.0           # 시작 함수가 받아들이는 점검 결과의 최대 나이(초). 오래되면 다시 점검한다


# ==================================================================================================== 경로
def learn_out_root(root: Optional[Path] = None) -> Path:
    """학습기 출력 뿌리: ``MA_SLAM_GEN3_OUT_ROOT``, 없으면 프로젝트 루트(``trainer.default_out_root``와 같은 규칙)."""
    value = os.environ.get(OUT_ROOT_ENV)
    if value:
        from .common import check_output_location      # [F3 10번] 봉인 폴더를 가리키면 오류
        return check_output_location(value, root, env_name=OUT_ROOT_ENV)
    if root is None:
        from .common import find_project_root
        root = find_project_root()
    return Path(root).resolve()


def slug(text: str, limit: int = 80) -> str:
    return re.sub(r"[^A-Za-z0-9_.=+-]+", "_", str(text))[:limit].strip("_") or "arm"


# ==================================================================================================== arm 불러오기
@dataclass
class Arm:
    """학습할 arm 하나. ``spec``은 학습기에 넘길 사전(P의 ``ExperimentSpec.to_dict()``와 선택 ``learn`` 구획)."""

    label: str
    spec: Dict[str, Any]
    p_sha256: Optional[str] = None
    source: str = ""

    @property
    def method(self) -> Dict[str, Any]:
        return dict(self.spec.get("method") or {})

    @property
    def info_class(self) -> str:
        return str(self.method.get("info_class") or "self")

    @property
    def plan_id(self) -> Optional[str]:
        return self.method.get("plan_id")


def resolve_arm_source(value: Any, root: Optional[Path] = None) -> Tuple[Optional[Path], str]:
    """``ARM_SOURCE`` 해석: None이면 (None, 설명). 있는 파일·폴더 경로면 그 경로. 아니면 노트북 출력 뿌리
    (``MA_SLAM_GEN3_OUT`` 또는 ``<프로젝트>/outputs/gen3``) 아래 하위 폴더 이름으로 보고 ``matrix.json``을 찾는다.
    찾지 못하면 (None, 이유)이고 호출자는 프리셋 목록을 쓴다."""
    if value is None:
        return None, "ARM_SOURCE=None: 프리셋 목록을 쓴다"
    p = Path(str(value)).expanduser()
    if p.is_absolute() or p.exists():
        if p.exists():
            return p.resolve(), "경로"
        return None, f"{p}가 없다: 프리셋 목록을 쓴다"
    from .common import output_dir
    cand = output_dir(str(value), root=root) / "matrix.json"
    if cand.is_file():
        return cand, f"노트북 10 출력({cand.parent.name})"
    return None, f"{cand}가 없다(노트북 10에서 SAVE_MATRIX=True로 저장하지 않음): 프리셋 목록을 쓴다"


def load_arms(source: Any = None, *, presets: Sequence[str] = (), spec_overrides: Optional[Mapping[str, Any]] = None,
              labels: Optional[Sequence[str]] = None, learn_overrides: Optional[Mapping[str, Any]] = None) -> List[Arm]:
    """arm 목록을 만든다.

    ``source``: 노트북 10이 저장한 ``matrix.json``(또는 그 폴더), arm 파일 하나(``arms/*.json``), 또는 None.
    ``presets``: 프리셋 이름 목록(``source``가 None일 때). ``spec_overrides``: 모든 arm에 같은 점 표기 덮어쓰기
    (예: ``{"train.total_decisions": 200000}``). 덮어쓰면 spec 해시가 노트북 10 행렬과 달라진다.
    ``labels``: 이 이름의 arm만 남긴다. ``learn_overrides``: 학습기 전용 ``learn`` 구획(예: ``{"torch_threads": 2}``).
    """
    from sim2d_gen3.experiment import ArmMatrix, ExperimentSpec
    pairs: List[Tuple[str, Any, str]] = []
    if source is not None:
        p = Path(source)
        if p.is_dir():
            p = p / "matrix.json"
        if not p.is_file():
            raise NotebookToolError(f"{p}가 없다. 노트북 10에서 SAVE_MATRIX=True로 행렬을 저장했는지, 경로가 맞는지 본다.")
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, Mapping) and "arms" in data:
            matrix = ArmMatrix.from_dict(data)
            pairs = [(l, s, str(p)) for l, s in matrix]
        else:
            spec = ExperimentSpec.from_dict(data)
            pairs = [(p.stem, spec, str(p))]
    else:
        if not presets:
            raise NotebookToolError("arm 행렬 경로(ARM_SOURCE)나 프리셋 이름 목록(ARM_PRESETS) 중 하나가 필요하다.")
        for name in presets:
            pairs.append((str(name), ExperimentSpec.preset(str(name)), f"preset:{name}"))
    if labels:
        wanted = [str(x) for x in labels]
        known = [l for l, _s, _src in pairs]
        missing = [w for w in wanted if w not in known]
        if missing:
            raise NotebookToolError(f"arm {missing}가 목록에 없다. 있는 이름: {known}")
        pairs = [x for x in pairs if x[0] in wanted]
    arms = []
    for label, spec, src in pairs:
        if spec_overrides:
            spec = spec.with_(dict(spec_overrides))
        d = spec.to_dict()
        if learn_overrides:
            d["learn"] = dict(learn_overrides)
        arms.append(Arm(label=label, spec=d, p_sha256=spec.spec_sha256(), source=src))
    return arms


# ==================================================================================================== 실행기와 이름
def runner_of(spec: Mapping[str, Any], root: Optional[Path] = None) -> Tuple[str, str]:
    """(실행기 종류, 설명). 종류: ``core``, ``bc_runner``, ``heuristic``, ``unsupported``."""
    method = dict(spec.get("method") or {})
    train = dict(spec.get("train") or {})
    if method.get("kind", "learned") != "learned":
        return "heuristic", "비학습 기준선(학습하지 않는다, 노트북 12·13에서 평가)"
    if method.get("coordination") or method.get("comms"):
        return "unsupported", "조율·통신 슬롯 모듈(3물결)은 학습기가 아직 연결하지 않는다"
    if (dict(spec.get("link") or {}).get("info_structure") or "I0") != "I0":
        return "unsupported", "정보 구조 I2는 Gen3Env에 없다(3물결)"
    stages = list(train.get("stages") or ["ppo"])
    if "bc_pretrain" in stages:
        if root is not None and not Path(root, *RUNNER_FILES["bc_runner"]).is_file():
            return "unsupported", "복제 단계 실행기(bc_runner)가 아직 없다"
        return "bc_runner", "M2c 복제 실행기(E1, 단계에 ppo가 있으면 E2까지)"
    if stages != ["ppo"]:
        return "unsupported", f"train.stages={stages}는 지원하지 않는다"
    if root is not None and not Path(root, *RUNNER_FILES["core"]).is_file():
        return "unsupported", "학습기 실행기(sim2d_gen3/learn/run.py)가 없다"
    return "core", "학습기 코어(PPO)"


def core_spec(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """학습기 코어가 읽는 사전. 복제 실행기 arm은 ``bc_runner.split_stages``처럼 ``train.stages``만 ``["ppo"]``로 바꾼다
    (실행 이름의 해시가 이 사전에서 나온다)."""
    raw = json.loads(json.dumps(spec, default=str))
    stages = list((raw.get("train") or {}).get("stages") or ["ppo"])
    if "bc_pretrain" in stages:
        raw = copy.deepcopy(raw)
        raw.setdefault("train", {})["stages"] = ["ppo"]
    return raw


def learn_config(spec: Mapping[str, Any]):
    """학습기 ``spec_adapter.adapt``(장치 탐색 없음). 실패하면 예외를 그대로 낸다."""
    from sim2d_gen3.learn.spec_adapter import adapt
    return adapt(core_spec(spec), device_probe=False)


def learn_sha8(spec: Mapping[str, Any]) -> Optional[str]:
    """실행 이름 끝의 8자리(``LearnConfig.spec_sha256``). 학습기가 거부하는 spec이면 None."""
    try:
        return learn_config(spec).spec_sha256()[:8]
    except Exception:  # noqa: BLE001
        return None


def run_name_for(spec: Mapping[str, Any], seed: int, timestamp: Optional[str] = None) -> str:
    """학습기와 같은 함수(``LearnConfig.run_name`` -> ``run_naming.run_name_for``)로 이름을 만든다."""
    ts = timestamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    return learn_config(spec).run_name(ts, int(seed))


def budget_info(spec: Mapping[str, Any]) -> Dict[str, Any]:
    train = dict(spec.get("train") or {})
    total = train.get("total_decisions")
    learn = dict(spec.get("learn") or {})
    info = {"total_decisions": total, "budget_factor": float(train.get("budget_factor", 1.0) or 1.0),
            "budget_tag": train.get("budget_factor_tag"), "total_updates": None, "rollout_steps": None,
            "override_updates": learn.get("total_updates")}
    try:
        cfg = learn_config(spec)
        info["rollout_steps"] = cfg.rollout_steps
        if total is not None or learn.get("total_updates") is not None:
            info["total_updates"] = cfg.total_updates()
    except Exception as exc:  # noqa: BLE001
        info["error"] = f"{type(exc).__name__}: {exc}"
    info.update(effective_budget(spec))
    return info


def effective_budget(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """[F3, F2 연계] F2의 ``experiment.budget.effective_decisions(spec)``가 돌려주는 예산 종류(``budget_kind``: ppo,
    bc_plus_ppo, bc_only), 계산 방식(``train.budget_accounting``), BC 결정 수, 실제 총 환경 결정 수(BC 포함, 업데이트 올림 이후).
    노트북 쪽에서 따로 계산하지 않는다. 비학습 arm이거나 계산이 거부되면(예: BC 비용이 총 예산보다 큼) 값은 None이고 이유를
    ``effective_error``에 둔다."""
    out: Dict[str, Any] = {"budget_kind": None, "budget_accounting": None, "bc_env_decisions": None,
                           "total_env_decisions": None, "effective_error": None}
    if dict(spec.get("method") or {}).get("kind", "learned") != "learned":
        return out
    try:
        from sim2d_gen3.experiment.budget import effective_decisions
        e = effective_decisions(spec)
    except Exception as exc:  # noqa: BLE001
        out["effective_error"] = f"{type(exc).__name__}: {exc}"
        return out
    out.update({k: e.get(k) for k in ("budget_kind", "budget_accounting", "bc_env_decisions", "total_env_decisions")})
    return out


# ==================================================================================================== 프로세스
def process_identity(pid: int) -> Optional[float]:
    """프로세스 생성 시각(pid 재사용 구분용). 없으면 None."""
    try:
        import psutil
        return float(psutil.Process(int(pid)).create_time())
    except Exception:  # noqa: BLE001
        return None


def pid_alive(pid: Optional[int], create_time: Optional[float] = None) -> bool:
    """pid가 살아 있고(좀비 아님), ``create_time``을 주면 생성 시각도 같은지."""
    if pid is None:
        return False
    try:
        import psutil
        proc = psutil.Process(int(pid))
        if proc.status() == psutil.STATUS_ZOMBIE:
            return False
        if create_time is not None and abs(proc.create_time() - float(create_time)) > 1.0:
            return False
        return True
    except Exception:  # noqa: BLE001
        return False


def detached_flags() -> int:
    if os.name == "nt":
        return int(subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
    return 0


def child_env(extra: Optional[Mapping[str, str]] = None) -> Dict[str, str]:
    """자식 프로세스 환경: 현재 환경 + 스레드 1 기본값 + UTF-8 출력 + 버퍼 끔 + ``extra``."""
    env = dict(os.environ)
    env.setdefault("NUMBA_NUM_THREADS", "1")
    env.setdefault("OMP_NUM_THREADS", "1")
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"
    env.pop("MPLBACKEND", None)
    if extra:
        env.update({str(k): str(v) for k, v in extra.items()})
    return env


#: [J1a 2026-11-19] Windows 중간 실행기. 실제 작업을 DETACHED로 띄우고 pid만 출력한 뒤 바로 끝난다. 그래서 작업 프로세스의
#: 부모(이 중간 실행기)가 사라져 커널의 ``psutil.Process().children(recursive=True)``에 잡히지 않는다.
_WIN_LAUNCHER = r"""
import json, subprocess, sys
spec = json.loads(sys.stdin.read())
with open(spec["log"], "ab") as log:
    p = subprocess.Popen(spec["cmd"], cwd=spec["cwd"], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                         env=spec["env"], close_fds=True, creationflags=spec["flags"])
sys.stdout.write(json.dumps({"pid": p.pid}))
sys.stdout.flush()
"""


def _launch_orphan_windows(cmd: Sequence[str], *, cwd: Path, log_path: Path, env: Mapping[str, str]) -> int:
    """[J1a] Windows: 중간 실행기를 거쳐 작업을 띄우고 작업 pid를 돌려준다(중간 실행기는 끝까지 기다린다).

    이유: ipykernel 6.x는 커널 종료·재시작 때 ``_progressively_terminate_all_children``으로 커널의 **모든** 자식(재귀,
    Windows에서는 프로세스 그룹을 보지 않음)에 SIGTERM, SIGKILL을 보낸다. DETACHED_PROCESS로 직접 띄운 작업도 부모 pid가
    커널이라 함께 죽었다(nbclient 실측: 커널 종료 직후 작업 프로세스 소멸). 중간 실행기가 끝나면 작업의 부모 pid는 사라진
    프로세스를 가리켜 커널의 자식 목록에서 빠진다."""
    spec = {"cmd": [str(c) for c in cmd], "cwd": str(cwd), "log": str(log_path), "env": dict(env),
            "flags": int(detached_flags())}
    res = subprocess.run([sys.executable, "-I", "-c", _WIN_LAUNCHER], input=json.dumps(spec), capture_output=True,
                         text=True, timeout=120, cwd=str(cwd), env=dict(env),
                         creationflags=int(getattr(subprocess, "CREATE_NO_WINDOW", 0)))
    if res.returncode != 0:
        raise NotebookToolError(f"독립 프로세스 중간 실행기 실패(코드 {res.returncode}): {res.stderr.strip()[-800:]}")
    try:
        return int(json.loads(res.stdout.strip().splitlines()[-1])["pid"])
    except Exception as exc:  # noqa: BLE001
        raise NotebookToolError(f"독립 프로세스 중간 실행기 출력을 읽지 못했다: {res.stdout[-400:]!r}") from exc


def launch_detached(cmd: Sequence[str], *, cwd: Path, log_path: Path, env: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """명령을 독립 프로세스로 띄우고 표준 출력·오류를 ``log_path``로 보낸다. ``{"pid", "create_time"}``.

    [J1a] Windows에서는 중간 실행기를 거쳐 띄운다(:func:`_launch_orphan_windows`). 그래야 노트북 커널을 닫거나 다시
    시작해도 학습·평가·재생 작업이 계속된다."""
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        pid = _launch_orphan_windows(cmd, cwd=Path(cwd), log_path=log_path,
                                     env=dict(env) if env is not None else child_env())
        return {"pid": int(pid), "create_time": process_identity(pid)}
    with open(log_path, "ab") as log:
        kwargs: Dict[str, Any] = dict(cwd=str(cwd), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                      env=dict(env) if env is not None else child_env(), close_fds=True)
        if os.name == "nt":
            kwargs["creationflags"] = detached_flags()
        else:
            kwargs["start_new_session"] = True
        proc = subprocess.Popen([str(c) for c in cmd], **kwargs)
    return {"pid": int(proc.pid), "create_time": process_identity(proc.pid)}


def stop_process(pid: int, create_time: Optional[float] = None, timeout: float = 15.0) -> Dict[str, Any]:
    """프로세스(와 자식들)를 끝낸다: 먼저 terminate, ``timeout`` 뒤에도 살아 있으면 kill. 결과 사전."""
    import psutil
    if not pid_alive(pid, create_time):
        return {"pid": pid, "result": "already_ended"}
    proc = psutil.Process(int(pid))
    procs = [proc] + proc.children(recursive=True)
    for p in procs:
        try:
            p.terminate()
        except psutil.Error:
            pass
    _gone, alive = psutil.wait_procs(procs, timeout=timeout)
    for p in alive:
        try:
            p.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(alive, timeout=timeout)
    return {"pid": pid, "result": "terminated" if not alive else "killed", "children": len(procs) - 1}


def process_memory_mb(pid: Optional[int]) -> Optional[float]:
    try:
        import psutil
        return psutil.Process(int(pid)).memory_info().rss / 2 ** 20
    except Exception:  # noqa: BLE001
        return None


def process_commit_gb(pid: Optional[int]) -> Optional[float]:
    """[F6] 프로세스의 커밋(Windows ``PrivatePageCount``, psutil ``memory_info().private``) GiB. 다른 운영체제는 ``vms``.
    읽지 못하면 None."""
    try:
        import psutil
        mi = psutil.Process(int(pid)).memory_info()
        val = getattr(mi, "private", None)
        if val is None:
            val = getattr(mi, "vms", None)
        return None if val is None else float(val) / 2 ** 30
    except Exception:  # noqa: BLE001
        return None


def train_commit_estimate(spec: Mapping[str, Any]) -> Tuple[float, str]:
    """[F6 X6-02] 학습 한 프로세스의 예상 커밋(GiB)과 근거. 계획표의 ``expected_commit_gb`` 열이다.

    롤아웃 관측 버퍼(로봇 수 x ``rollout_steps`` x 5채널 x 지도 H x W x 4바이트)로 크기를 가른다. 0.25 GiB 미만은 스모크·작은
    설정(:data:`SMALL_TRAIN_COMMIT_GB`, 추정)이다. 그 밖에는 실측(J1a, 8.91 GiB)을 올림한 :data:`REAL_SCALE_TRAIN_COMMIT_GB`
    이며, 버퍼가 실측 설정보다 크면 차이의 2배를 더한다(버퍼와 미니배치 사본을 함께 본 보수적 추정, 실측 전).
    장치(cpu/cuda)로 줄이지 않는다(CPU 실제 규모 학습의 커밋은 측정하지 않았다)."""
    team = spec.get("team") or {}
    course = spec.get("course") or {}
    ppo = (spec.get("train") or {}).get("ppo") or {}
    try:
        n = int(team.get("n_robots") or 16)
        w, h = (int(v) for v in (course.get("map_shape_wh") or (240, 160)))
        roll = int(ppo.get("rollout_steps") or 128)
    except (TypeError, ValueError):
        return REAL_SCALE_TRAIN_COMMIT_GB, "spec에서 크기를 읽지 못해 실제 규모 실측값(8.91 GiB) 올림을 쓴다"
    buf = n * roll * 5 * w * h * 4 / 2 ** 30
    if buf < SMALL_BUFFER_GB:
        return SMALL_TRAIN_COMMIT_GB, f"작은 설정(관측 버퍼 {buf:.2f} GiB < {SMALL_BUFFER_GB}): 추정"
    extra = max(0.0, buf - REAL_SCALE_BUFFER_GB) * 2.0
    if extra > 0:
        return (round(REAL_SCALE_TRAIN_COMMIT_GB + extra, 1),
                f"실측 9.5 GiB + 버퍼 증가분 x2(버퍼 {buf:.2f} GiB, 실측 설정 {REAL_SCALE_BUFFER_GB:.2f}): 추정")
    return REAL_SCALE_TRAIN_COMMIT_GB, f"실제 규모 실측(J1a B0 8.91 GiB) 올림(버퍼 {buf:.2f} GiB)"


# ==================================================================================================== 시작 전 점검
def parse_gpu_query(text: str) -> List[Dict[str, Any]]:
    """``nvidia-smi --query-gpu=index,name,memory.total,memory.used,utilization.gpu --format=csv,noheader,nounits``."""
    rows = []
    for line in str(text).strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 5:
            continue
        def num(v):
            try:
                return float(v)
            except ValueError:
                return None
        rows.append({"index": parts[0], "name": parts[1], "memory_total_mib": num(parts[2]),
                     "memory_used_mib": num(parts[3]), "utilization_pct": num(parts[4])})
    return rows


def parse_compute_apps(text: str) -> List[Dict[str, Any]]:
    """``nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader,nounits``."""
    rows = []
    for line in str(text).strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2 or not parts[0].isdigit():
            continue
        try:
            mem = float(parts[2]) if len(parts) > 2 else None
        except ValueError:
            mem = None
        rows.append({"pid": int(parts[0]), "process_name": parts[1], "used_memory_mib": mem})
    return rows


GPU_ABSENT = "absent"        # [F3 X4B-04] nvidia-smi가 없는 컴퓨터(질의 실패와 구분)


def query_gpu_status(timeout: float = 20.0) -> Any:
    """[F3 X4B-04] GPU 질의 결과를 세 가지로 돌려준다: ``"absent"``(nvidia-smi 없음), ``None``(있는데 질의 실패),
    사전(``query_gpu``와 같은 형식)."""
    if shutil.which("nvidia-smi") is None:
        return GPU_ABSENT
    return query_gpu(timeout)


def query_gpu(timeout: float = 20.0) -> Optional[Dict[str, Any]]:
    """``nvidia-smi``로 GPU 메모리와 계산 프로세스를 읽는다(``scripts/run_queue.py``의 ``gpu_free_mib`` 방식). 없으면 None.
    (없음과 실패를 구분하려면 :func:`query_gpu_status`를 쓴다.)"""
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return None
    try:
        g = subprocess.run([exe, "--query-gpu=index,name,memory.total,memory.used,utilization.gpu",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=timeout,
                           check=True).stdout
        a = subprocess.run([exe, "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=timeout, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return {"gpus": parse_gpu_query(g), "apps": parse_compute_apps(a)}


def _inside(path: Optional[str], root: Path) -> bool:
    if not path:
        return False
    try:
        p = Path(path).resolve()
        r = Path(root).resolve()
        return p == r or r in p.parents
    except Exception:  # noqa: BLE001
        return False


TRAINING_EXE_HINTS = ("python", "pythonw", "isaac", "kit")   # 학습 프로세스로 볼 실행 파일 이름 조각
NOT_TRAINING = "학습 아님(그래픽·일반 앱)"


def classify_gpu_apps(apps: Sequence[Mapping[str, Any]], project_root: Path,
                      own_pids: Iterable[int] = ()) -> List[Dict[str, Any]]:
    """GPU 프로세스를 '이 프로젝트', '다른 프로젝트', '학습 아님(그래픽·일반 앱)'으로 나눈다.

    Windows(WDDM)의 ``nvidia-smi --query-compute-apps``는 탐색기·브라우저 같은 그래픽 앱도 돌려준다(메모리 표시 없음).
    그래서 학습 후보는 실행 파일 이름에 ``python`` 등(``TRAINING_EXE_HINTS``)이 들어간 프로세스로 좁힌다. 학습 후보 중
    작업 폴더나 명령줄의 경로가 이 프로젝트 안이면 '이 프로젝트', 아니면 '다른 프로젝트'다. 실행 파일 이름 대신 권한
    오류가 나오면 '확인하지 못함'이다. [F6 X6-01] '확인하지 못함'은 그 자체로는 막지 않지만, :func:`preflight`가 GPU 총 사용
    메모리에서 이 프로젝트 학습 몫을 뺀 나머지가 ``gpu_foreign_mb_limit``를 넘으면 소속 미확인 점유로 보고 거부한다.

    '이 프로젝트 학습' 열은 ``own_pids``(노트북이 시작한 학습)이거나 이 프로젝트 소속이면서 명령줄에 학습기 모듈
    (``RUNNER_MODULES``)이 있는 프로세스다. 이 프로세스의 GPU 메모리가 표시되지 않으면(WDDM ``[N/A]``) preflight가
    ``own_gpu_mib_each``(기본 :data:`OWN_TRAIN_GPU_MIB`)로 몫을 추정한다.
    """
    own = {int(p) for p in own_pids}
    rows = []
    for app in apps:
        pid = int(app["pid"])
        name = str(app.get("process_name") or "")
        cwd, cmd, exe = None, [], name
        readable = True
        try:
            import psutil
            proc = psutil.Process(pid)
            for attr in ("cwd", "cmdline", "exe"):
                try:
                    val = getattr(proc, attr)()
                except Exception:  # noqa: BLE001
                    val = None
                if attr == "cwd":
                    cwd = val
                elif attr == "cmdline":
                    cmd = list(val or [])
                elif val:
                    exe = val
        except Exception:  # noqa: BLE001
            readable = False
        base = Path(str(exe).replace("\\", "/")).name.lower() if exe else ""
        is_training = any(h in base for h in TRAINING_EXE_HINTS)
        if pid in own:
            owner, why = "이 프로젝트", "노트북 11이 시작한 학습"
        elif "insufficient" in name.lower():
            owner, why = "확인하지 못함", "프로세스 정보를 읽지 못했다(권한), 학습 여부 모름"
        elif not is_training:
            owner, why = NOT_TRAINING, f"실행 파일 {base or name}"
        elif not readable:
            owner, why = "다른 프로젝트", "파이썬 계열인데 작업 폴더를 읽지 못했다(보수적으로 다른 프로젝트로 본다)"
        elif _inside(cwd, project_root) or any(_inside(tok, project_root) for tok in cmd if os.sep in tok or "/" in tok):
            owner, why = "이 프로젝트", "작업 폴더 또는 명령줄 경로가 프로젝트 안"
        else:
            owner, why = "다른 프로젝트", f"파이썬 계열 프로세스, 작업 폴더 {cwd or '알 수 없음'}"
        learner = any(mod in cmd for mod in RUNNER_MODULES.values())
        own_training = owner == "이 프로젝트" and (pid in own or learner)
        rows.append({"pid": pid, "프로세스": name, "GPU 메모리(MiB)": app.get("used_memory_mib"),
                     "소속": owner, "이 프로젝트 학습": "예" if own_training else "-", "근거": why})
    return rows


def commit_status() -> Dict[str, Any]:
    """Windows 커밋 사용량(``GetPerformanceInfo``). 다른 운영체제는 ``psutil`` 가용 메모리로 대신한다.

    [F3 X4B-04] Windows에서 커밋 API가 실패하면 물리 가용 메모리를 커밋 여유로 **대신하지 않는다**: ``commit_free_gb``는 None
    (확인하지 못함)이고 물리 가용 메모리는 ``physical_available_gb``에만 참고로 남긴다. 커밋 한도는 물리 메모리와 다르며,
    물리 가용량으로 통과시키면 커밋 부족으로 학습이 죽는 사고를 막지 못한다."""
    if os.name == "nt":
        error = None
        try:
            import ctypes
            from ctypes import wintypes

            class PERFORMANCE_INFORMATION(ctypes.Structure):  # noqa: N801 - Windows 이름
                _fields_ = [("cb", wintypes.DWORD), ("CommitTotal", ctypes.c_size_t), ("CommitLimit", ctypes.c_size_t),
                            ("CommitPeak", ctypes.c_size_t), ("PhysicalTotal", ctypes.c_size_t),
                            ("PhysicalAvailable", ctypes.c_size_t), ("SystemCache", ctypes.c_size_t),
                            ("KernelTotal", ctypes.c_size_t), ("KernelPaged", ctypes.c_size_t),
                            ("KernelNonpaged", ctypes.c_size_t), ("PageSize", ctypes.c_size_t),
                            ("HandleCount", wintypes.DWORD), ("ProcessCount", wintypes.DWORD),
                            ("ThreadCount", wintypes.DWORD)]

            info = PERFORMANCE_INFORMATION()
            info.cb = ctypes.sizeof(info)
            if ctypes.windll.psapi.GetPerformanceInfo(ctypes.byref(info), info.cb):
                gb = info.PageSize / 2 ** 30
                total, limit = info.CommitTotal * gb, info.CommitLimit * gb
                return {"source": "GetPerformanceInfo", "commit_used_gb": total, "commit_limit_gb": limit,
                        "commit_free_gb": limit - total,
                        "physical_available_gb": info.PhysicalAvailable * gb}
            error = "GetPerformanceInfo가 0을 돌려줬다"
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
        phys = None
        try:
            import psutil
            phys = psutil.virtual_memory().available / 2 ** 30
        except Exception:  # noqa: BLE001
            pass
        return {"source": f"확인하지 못함(Windows 커밋 API 실패: {error})", "commit_used_gb": None,
                "commit_limit_gb": None, "commit_free_gb": None, "physical_available_gb": phys}
    try:
        import psutil
        vm = psutil.virtual_memory()
        return {"source": "psutil.virtual_memory(대체값)", "commit_used_gb": None, "commit_limit_gb": None,
                "commit_free_gb": vm.available / 2 ** 30, "physical_available_gb": vm.available / 2 ** 30}
    except Exception:  # noqa: BLE001
        return {"source": "확인하지 못함", "commit_used_gb": None, "commit_limit_gb": None, "commit_free_gb": None,
                "physical_available_gb": None}


def cpu_gate_reasons(sample_seconds: float = 2.0) -> Optional[List[str]]:
    """``scripts/cpu_gate.py``의 ``busy_reasons``(다른 프로젝트 CPU 계산 감지). 불러오지 못하면 None."""
    try:
        import cpu_gate  # scripts/는 common.setup_paths가 sys.path 뒤에 붙인다
    except Exception:  # noqa: BLE001
        return None
    try:
        return list(cpu_gate.busy_reasons(sample_seconds=sample_seconds))
    except Exception:  # noqa: BLE001
        return None


@dataclass
class Preflight:
    ok: bool
    rows: List[Dict[str, Any]]
    reasons: List[str]
    gpu_apps: List[Dict[str, Any]] = field(default_factory=list)
    commit: Dict[str, Any] = field(default_factory=dict)
    unchecked: List[str] = field(default_factory=list)      # [F3 X4B-04] 확인하지 못한 필수 점검
    forced: List[str] = field(default_factory=list)         # 강제 시작 스위치로 넘긴 미확인 점검(시작 기록에 남는다)
    n_to_start: Optional[int] = None                        # [F6] 이 점검이 허락한 시작 수(0이면 상태 보기용, 시작 불가)
    purpose: Optional[str] = None                           # [F6] train | eval | playback (preflight가 채운다)
    checked_at: float = field(default_factory=time.time)    # [F6] 점검 시각(시작 함수가 나이를 본다)
    need_commit_gb: Optional[float] = None                  # [F6] 이번 시작에 필요한 커밋 여유(GiB)


UNCHECKED_HELP = ("확인하지 못한 점검이 있으면 시작하지 않는다(F3). 원인을 고치고 다시 점검하거나, 위험을 알고 의도적으로 "
                  "건너뛰려면 2절의 FORCE_START_UNCHECKED=True로 둔다(시작 기록에 남는다).")

DEFAULT_EXPECTED_COMMIT_GB = {"train": REAL_SCALE_TRAIN_COMMIT_GB, "eval": EVAL_RUNNER_COMMIT_GB,
                              "playback": EVAL_RUNNER_COMMIT_GB}


def _expected_list(expected: Any, n: int, purpose: str) -> List[float]:
    if expected is None:
        expected = DEFAULT_EXPECTED_COMMIT_GB.get(purpose, REAL_SCALE_TRAIN_COMMIT_GB)
    if isinstance(expected, (int, float)):
        return [float(expected)] * max(0, int(n))
    vals = [float(v) for v in expected]
    if len(vals) != max(0, int(n)):
        top = max(vals) if vals else DEFAULT_EXPECTED_COMMIT_GB.get(purpose, REAL_SCALE_TRAIN_COMMIT_GB)
        return [top] * max(0, int(n))
    return vals


def preflight(project_root: Path, *, n_to_start: int, running: int, max_parallel: int,
              min_commit_free_gb: Optional[float] = None, expected_commit_gb: Any = None,
              reserve_gb: float = COMMIT_RESERVE_GB, running_expected_gb: Optional[float] = None,
              running_commit_gb: Any = "query", gpu_busy_mib: float = 2000.0,
              gpu_foreign_mb_limit: float = GPU_FOREIGN_MB_LIMIT, own_gpu_mib_each: float = OWN_TRAIN_GPU_MIB,
              own_pids: Iterable[int] = (), check_cpu_gate: bool = True,
              gpu: Any = "query", commit: Any = "query", cpu_reasons: Any = "query", device: Optional[str] = None,
              force_unchecked: bool = False, purpose: str = "train") -> Preflight:
    """시작 전 공용 점검(노트북 11 학습, 13 평가, 12 재생). 하나라도 막히면 ``ok=False``이고 ``reasons``에 이유와 고치는 방법이 있다.

    1. 동시 실행 수: 실행 중 + 새로 시작할 수 <= ``max_parallel``.
    2. GPU 점유(:func:`classify_gpu_apps`):
       (a) 이 프로젝트 학습·평가 PID와 그래픽·일반 앱은 제외한다.
       (b) 식별 가능한 **다른 프로젝트 파이썬** GPU 프로세스가 있으면 거부.
       (c) [F6 X6-01] 소속 불명 프로세스(권한 오류)가 있고 GPU 총 사용 메모리에서 이 프로젝트 학습 몫(표시값, 없으면 학습
           하나당 ``own_gpu_mib_each``)을 뺀 나머지가 ``gpu_foreign_mb_limit``(기본 4096 MiB)를 넘으면 **소속 미확인 점유**로
           ``unchecked``에 넣는다(기본 거부, ``force_unchecked``일 때만 통과하고 사유가 남는다). 이 컴퓨터는 권한 오류 PID 1개와
           그래픽 앱을 항상 나열하므로 "소속 불명이 있으면 거부"는 항상 거부가 되어 쓸 수 없다. 유휴 사용량은 약 2.5 GiB다.
       (d) 계산 프로세스 목록이 비었는데 GPU 메모리 사용량이 ``gpu_busy_mib``를 넘으면 거부(기존).
    3. 커밋 여유 [F6 X6-02]: 필요 = 새로 시작할 프로세스들의 예상 커밋 합(``expected_commit_gb``: 숫자 또는 항목별 목록)
       + 실행 중인 같은 종류 프로세스의 남은 증가분(``running_expected_gb`` - 현재 커밋, ``own_pids``에서 측정) + 예비분
       ``reserve_gb``(기본 3 GiB). 즉 "이번 시작 뒤에도 예비분이 남는지"를 본다. 측정하지 못한 실행 중 프로세스(``running``이
       ``own_pids``보다 많을 때)의 커밋은 이미 사용량에 들어 있다고 본다(증가분 0, 표에 적는다). ``min_commit_free_gb``는 예전
       이름이며 ``expected_commit_gb``가 없을 때 한 프로세스의 예상 커밋으로 읽는다(예비분은 그대로 더한다).
       ``n_to_start=0``(상태 보기)이면 필요 0이다.
    4. (선택) ``scripts/cpu_gate.py``의 다른 프로젝트 CPU 계산 감지.

    [F3 X4B-04] **필수 점검이 "확인하지 못함"이면 거부**한다.

    * GPU: ``nvidia-smi``가 있는데 질의가 실패하면(``gpu=None``) 장치와 무관하게 거부한다. ``nvidia-smi``가 없는 컴퓨터
      (``gpu="absent"``)는 ``device="cpu"``일 때만 통과다.
    * 커밋: 값이 없으면(Windows 커밋 API 실패 포함) 거부한다. 물리 가용 메모리로 대신하지 않는다(:func:`commit_status`).
    * cpu_gate: ``check_cpu_gate=True``인데 불러오지 못하면 거부한다.
    * ``force_unchecked=True``(노트북 ``FORCE_START_UNCHECKED``)이면 미확인 점검은 막지 않고 ``forced``에 남긴다. 실제로 막힌
      점검(다른 프로젝트 GPU, 커밋 부족 등)은 강제로 넘기지 않는다.

    ``gpu``, ``commit``, ``cpu_reasons``, ``running_commit_gb``에 값을 주면 질의 대신 그 값을 쓴다(시험용). ``gpu``는
    ``"query"``, ``"absent"``, None(질의 실패), 또는 ``{"gpus": [...], "apps": [...]}``.
    """
    rows: List[Dict[str, Any]] = []
    reasons: List[str] = []
    unchecked: List[str] = []
    own_pid_list = [int(p) for p in own_pids if p is not None]
    slots = int(max_parallel) - int(running)
    ok_par = int(n_to_start) <= max(0, slots)
    rows.append({"점검": "동시 실행 수", "값": f"실행 중 {running}, 시작 {n_to_start}, 한도 {max_parallel}",
                 "결과": "통과" if ok_par else "막힘"})
    if not ok_par:
        reasons.append(f"동시 실행 한도 초과: 실행 중 {running} + 시작 {n_to_start} > MAX_PARALLEL {max_parallel}. "
                       f"선택을 줄이거나 실행 중인 작업이 끝난 뒤 시작한다.")
    g = query_gpu_status() if (isinstance(gpu, str) and gpu == "query") else gpu
    apps: List[Dict[str, Any]] = []
    if isinstance(g, str) and g == GPU_ABSENT:
        if device == "cpu":
            rows.append({"점검": "GPU 점유", "값": "nvidia-smi 없음(GPU 없는 컴퓨터), 장치 cpu", "결과": "통과(CPU 실행)"})
        else:
            rows.append({"점검": "GPU 점유", "값": f"nvidia-smi를 찾지 못했다(장치 설정 {device or 'auto'})",
                         "결과": "확인하지 못함"})
            unchecked.append("GPU 점유: nvidia-smi를 찾지 못했다. GPU가 없는 컴퓨터면 장치를 'cpu'로 두고, GPU가 있으면 "
                             "nvidia-smi가 PATH에 있는지 확인한다")
    elif g is None:
        rows.append({"점검": "GPU 점유", "값": "nvidia-smi 질의 실패", "결과": "확인하지 못함"})
        unchecked.append("GPU 점유: nvidia-smi 질의가 실패했다(다른 프로젝트 GPU 학습 여부를 모른다). 작업 관리자에서 확인한 뒤 "
                         "다시 점검한다")
    else:
        apps = classify_gpu_apps(g.get("apps", []), project_root, own_pid_list)
        other = [a for a in apps if a["소속"] == "다른 프로젝트"]
        unknown = [a for a in apps if a["소속"] == "확인하지 못함"]
        training_like = [a for a in apps if a["소속"] in ("이 프로젝트", "다른 프로젝트")]
        used = sum(float(x.get("memory_used_mib") or 0.0) for x in g.get("gpus", []))
        own_train = [a for a in apps if a.get("이 프로젝트 학습") == "예"]
        own_share = sum(float(a["GPU 메모리(MiB)"]) if a.get("GPU 메모리(MiB)") is not None else float(own_gpu_mib_each)
                        for a in own_train)
        foreign = max(0.0, used - own_share)
        unexplained = (not training_like) and (not g.get("apps")) and used > float(gpu_busy_mib)
        unknown_heavy = bool(unknown) and foreign > float(gpu_foreign_mb_limit)
        result = "막힘" if (other or unexplained) else ("확인하지 못함" if unknown_heavy else "통과")
        rows.append({"점검": "GPU 점유", "값": f"GPU 프로세스 {len(apps)}개 중 다른 프로젝트 파이썬 {len(other)}, "
                                             f"소속 불명 {len(unknown)}, 이 프로젝트 학습 {len(own_train)}; 사용 메모리 "
                                             f"{used:.0f} MiB - 이 프로젝트 학습 몫 {own_share:.0f} = {foreign:.0f} MiB "
                                             f"(소속 불명이 있을 때 한도 {float(gpu_foreign_mb_limit):.0f})",
                     "결과": result})
        if other:
            reasons.append("다른 프로젝트의 파이썬 GPU 프로세스가 있다: "
                           + ", ".join(f"pid {a['pid']} ({a['근거']})" for a in other)
                           + ". 다른 프로젝트 GPU 학습과 병렬로 돌리지 않는다. 그 학습이 끝난 뒤 시작한다.")
        if unexplained:
            reasons.append(f"GPU 계산 프로세스 목록은 비었지만 GPU 메모리 {used:.0f} MiB가 쓰이고 있다(한도 "
                           f"{gpu_busy_mib:.0f} MiB). 다른 학습이 도는지 작업 관리자에서 확인하고, 확실히 아니면 "
                           f"GPU_BUSY_MIB를 올린다.")
        if unknown_heavy:
            unchecked.append("GPU 점유: 소속을 알 수 없는 GPU 프로세스(" + ", ".join(f"pid {a['pid']}" for a in unknown)
                             + f")가 있고 이 프로젝트 학습 몫을 뺀 GPU 사용량 {foreign:.0f} MiB가 한도 "
                             f"{float(gpu_foreign_mb_limit):.0f} MiB를 넘는다(소속 미확인 점유: 다른 프로젝트 학습일 수 "
                             f"있다). 작업 관리자의 GPU 메모리 열에서 누가 쓰는지 확인한 뒤 다시 점검한다")
    # ------------------------------------------------------------------ 커밋
    c = commit_status() if (isinstance(commit, str) and commit == "query") else (commit or {})
    n_new = max(0, int(n_to_start))
    if expected_commit_gb is None and min_commit_free_gb is not None:
        expected_commit_gb = float(min_commit_free_gb)        # 예전 이름(한 프로세스의 예상 커밋)
    exp_list = _expected_list(expected_commit_gb, n_new, purpose)
    new_need = float(sum(exp_list))
    run_exp = float(running_expected_gb) if running_expected_gb is not None else (
        max(exp_list) if exp_list else DEFAULT_EXPECTED_COMMIT_GB.get(purpose, REAL_SCALE_TRAIN_COMMIT_GB))
    if isinstance(running_commit_gb, str) and running_commit_gb == "query":
        measured = [process_commit_gb(p) for p in own_pid_list[:max(0, int(running))]]
    else:
        measured = [None if v is None else float(v) for v in (running_commit_gb or [])]
    measured_ok = [v for v in measured if v is not None]
    gap = sum(max(0.0, run_exp - v) for v in measured_ok) if n_new else 0.0
    n_unmeasured = max(0, int(running) - len(measured_ok))
    need = (new_need + gap + float(reserve_gb)) if n_new else 0.0
    free = c.get("commit_free_gb")
    detail = (f"새 시작 {n_new}개 x 예상 " + "/".join(f"{v:g}" for v in sorted(set(exp_list))) + f" = {new_need:.1f}"
              + f" + 실행 중 증가분 {gap:.1f}(측정 {len(measured_ok)}개"
              + (f", 측정 못한 {n_unmeasured}개는 이미 사용량에 포함으로 봄" if n_unmeasured else "") + ")"
              + f" + 예비 {float(reserve_gb):.1f}") if n_new else "시작 수 0(상태 보기): 필요 0"
    if free is None:
        phys = c.get("physical_available_gb")
        rows.append({"점검": "커밋 여유", "값": f"확인하지 못함({c.get('source', '값 없음')})"
                                             + (f", 참고: 물리 가용 {phys:.1f} GB(커밋 여유로 쓰지 않음)" if phys else ""),
                     "결과": "확인하지 못함"})
        unchecked.append("커밋 여유: 남은 커밋을 확인하지 못했다(물리 가용 메모리로 대신하지 않는다). 커밋 한도를 넘으면 "
                         "학습이 죽는다")
    else:
        ok_c = free >= need
        lim = c.get("commit_limit_gb")
        rows.append({"점검": "커밋 여유", "값": f"남음 {free:.1f} GB" + (f" / 한도 {lim:.1f} GB" if lim else "")
                                             + f", 필요 {need:.1f} GB = {detail} ({c.get('source')})",
                     "결과": "통과" if ok_c else "막힘"})
        if not ok_c:
            reasons.append(f"커밋 여유 부족: 남음 {free:.1f} GB < 필요 {need:.1f} GB({detail}). 시작 뒤 예비분 "
                           f"{float(reserve_gb):.1f} GB가 남지 않으면 커밋 한도를 넘어 학습·평가가 함께 죽을 수 있다. 실행 중인 "
                           f"작업이 끝나기를 기다리거나 다른 작업자·커널을 줄이거나 시작 수를 줄인다. 실측이 다른 설정이면 "
                           f"계획표의 expected_commit_gb(EXPECTED_COMMIT_GB)를 근거와 함께 바꾼다.")
    if check_cpu_gate:
        r = cpu_gate_reasons() if cpu_reasons == "query" else cpu_reasons
        if r is None:
            rows.append({"점검": "다른 프로젝트 CPU 계산(cpu_gate)", "값": "불러오지 못함", "결과": "확인하지 못함"})
            unchecked.append("cpu_gate: scripts/cpu_gate.py를 불러오지 못했거나 표본 수집이 실패했다. 끄려면 "
                             "CHECK_CPU_GATE=False(사용자 결정)")
        else:
            # cpu_gate의 (a) 감시 프로젝트(QuantumSelective 등)와 연관된 계산은 막고, (b) '연관 없는 파이썬'의 높은 CPU는
            # 이 컴퓨터의 다른 작업자일 수 있어 주의로만 보인다.
            assoc = [x for x in r if "unassociated" not in x]
            loose = [x for x in r if "unassociated" in x]
            rows.append({"점검": "다른 프로젝트 CPU 계산(cpu_gate)", "값": "; ".join(r) if r else "없음",
                         "결과": "막힘" if assoc else ("주의(연관 없는 파이썬의 높은 CPU)" if loose else "통과")})
            if assoc:
                reasons.append("감시 중인 다른 프로젝트의 CPU 계산이 돌고 있다(scripts/cpu_gate.py): " + "; ".join(assoc)
                               + ". 끝난 뒤 시작한다.")
    else:
        rows.append({"점검": "다른 프로젝트 CPU 계산(cpu_gate)", "값": "CHECK_CPU_GATE=False", "결과": "건너뜀(사용자 설정)"})
    forced: List[str] = []
    if unchecked:
        if force_unchecked:
            forced = list(unchecked)
            rows.append({"점검": "강제 시작(FORCE_START_UNCHECKED)", "값": f"미확인 {len(unchecked)}개를 넘김: "
                                                                     + "; ".join(unchecked),
                         "결과": "주의(강제, 시작 기록에 남음)"})
            import warnings
            warnings.warn("FORCE_START_UNCHECKED=True: 확인하지 못한 점검을 넘긴다: " + "; ".join(unchecked), stacklevel=2)
        else:
            reasons.extend(f"{u}. {UNCHECKED_HELP}" for u in unchecked)
    return Preflight(ok=not reasons, rows=rows, reasons=reasons, gpu_apps=apps, commit=c, unchecked=unchecked,
                     forced=forced, n_to_start=n_new, purpose=str(purpose), need_commit_gb=need)


def require_preflight(report: Any, *, n: int = 1, what: str = "시작", purpose: Optional[str] = None,
                      max_age_s: Optional[float] = PREFLIGHT_MAX_AGE_S, now: Optional[float] = None) -> List[str]:
    """[F6 X6-03] 시작 함수 안에서 강제하는 공용 점검 확인. 통과하면 강제로 넘긴 미확인 점검 목록(``forced``)을 돌려주고,
    아니면 ``NotebookToolError``로 거부한다(셀이 점검을 빠뜨려도 함수가 막는다).

    거부: 점검 결과 없음, ``ok=False``, 이번 시작 수보다 작은 ``n_to_start``(상태 보기용 ``n_to_start=0`` 점검 포함),
    다른 용도(``purpose``)의 점검, ``max_age_s``보다 오래된 점검(그 사이 자원 상태가 바뀌었을 수 있다)."""
    if report is None:
        raise NotebookToolError(f"{what}을 거부한다: 시작 전 점검(nbtools.train.preflight)을 하지 않았다. 점검 셀을 먼저 실행한다.")
    if not getattr(report, "ok", False):
        why = getattr(report, "reasons", None) or ["점검 실패"]
        raise NotebookToolError(f"시작 전 점검을 통과하지 못해 {what}하지 않는다:\n- " + "\n- ".join(why))
    n_ok = getattr(report, "n_to_start", None)
    if n_ok is not None and int(n_ok) < int(n):
        raise NotebookToolError(f"{what}을 거부한다: 점검이 허락한 시작 수 {n_ok}개 < 이번 시작 {int(n)}개. 이번 시작 수로 "
                                f"다시 점검한다(상태 보기용 점검은 시작에 쓸 수 없다).")
    rp = getattr(report, "purpose", None)
    if purpose is not None and rp is not None and rp != purpose:
        raise NotebookToolError(f"{what}을 거부한다: 점검 용도 {rp!r}가 이번 시작 용도 {purpose!r}와 다르다(커밋 기준이 다르다).")
    at = getattr(report, "checked_at", None)
    t = time.time() if now is None else float(now)
    if max_age_s is not None and at is not None and t - float(at) > float(max_age_s):
        raise NotebookToolError(f"{what}을 거부한다: 점검이 {t - float(at):.0f}초 전 것이다(한도 {float(max_age_s):.0f}초). "
                                f"그 사이 GPU·커밋 상태가 바뀌었을 수 있으니 점검 셀을 다시 실행한다.")
    return list(getattr(report, "forced", None) or [])


# ==================================================================================================== 실행 상태
def _read_json(path: Path) -> Optional[Dict[str, Any]]:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def _write_json(path: Path, data: Mapping[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def launch_key(learn_sha: str, seed: int) -> str:
    return f"{learn_sha}_s{int(seed)}"


def launch_records(launch_dir: Path) -> List[Dict[str, Any]]:
    """시작 기록 전부(최근 시작 순)."""
    d = Path(launch_dir)
    if not d.is_dir():
        return []
    out = []
    for p in d.glob("*.json"):
        r = _read_json(p)
        if isinstance(r, dict) and r.get("format") == LAUNCH_FORMAT:
            r["_path"] = str(p)
            out.append(r)
    return sorted(out, key=lambda r: str(r.get("started_at", "")), reverse=True)


def find_logs_dirs(out_root: Path, learn_sha: str, seed: int) -> List[Path]:
    """``<out_root>/logs/*_<sha8>_s<seed>``(학습기 이름 규칙의 끝 부분), 이름(시각) 순."""
    logs = Path(out_root) / "logs"
    if not logs.is_dir():
        return []
    return sorted(p for p in logs.glob(f"*_{learn_sha}_s{int(seed)}") if p.is_dir())


def run_state(logs_dir: Optional[Path], record: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """한 실행의 상태. 학습기 ``status.json``(RUNNING/STOPPED/COMPLETED/FAILED), 잠금(``run.lock``), 시작 기록의 pid를 함께 본다.

    판정: 프로세스가 살아 있으면 ``running``(기록이 아직 없으면 ``starting``). 죽었으면 status의 상태를 따르되,
    ``RUNNING``인데 프로세스가 없으면 노트북이 중단한 경우 ``stopped``, 아니면 ``stale``(비정상 종료)이다.
    """
    status = _read_json(Path(logs_dir) / "status.json") if logs_dir is not None else None
    lock = _read_json(Path(logs_dir) / "run.lock") if logs_dir is not None else None
    pid, ctime = None, None
    if record is not None:
        pid, ctime = record.get("pid"), record.get("create_time")
    elif status is not None:
        pid = status.get("pid")
    elif lock is not None:
        pid = lock.get("pid")
    alive = pid_alive(pid, ctime)
    st = (status or {}).get("state")
    if status is None and record is None and logs_dir is None:
        code = "none"
    elif alive:
        code = "running" if status is not None else "starting"
    elif st == "COMPLETED":
        code = "completed"
    elif st == "FAILED":
        code = "failed"
    elif st == "STOPPED" or (record is not None and record.get("stopped_at")):
        code = "stopped"
    elif st in ("RUNNING", "STARTING") or record is not None:
        code = "stale"
    else:
        code = "none"
    return {"code": code, "상태": STATE_KO[code], "pid": pid, "alive": alive, "status": status,
            "lock": lock, "logs_dir": str(logs_dir) if logs_dir is not None else None,
            "update": (status or {}).get("update"), "total_updates": (status or {}).get("total_updates"),
            "error": (status or {}).get("error")}


@dataclass
class PlanItem:
    arm: Arm
    seed: int
    runner: str
    runner_note: str
    learn_sha: Optional[str]
    state: Dict[str, Any]
    record: Optional[Dict[str, Any]]
    budget: Dict[str, Any]

    @property
    def key(self) -> Optional[str]:
        return launch_key(self.learn_sha, self.seed) if self.learn_sha else None


def plan(arms: Sequence[Arm], *, seeds: Optional[Sequence[int]] = None, root: Path, out_root: Path,
         launch_dir: Path) -> List[PlanItem]:
    """arm x 시드 계획. ``seeds``가 None이면 각 arm의 ``train.seeds`` 전부(F1: arm마다 같은 목록이어야 한다)."""
    records = launch_records(launch_dir)
    items = []
    for arm in arms:
        runner, note = runner_of(arm.spec, root)
        sha = learn_sha8(arm.spec) if runner in ("core", "bc_runner") else None
        if runner in ("core", "bc_runner") and sha is None:
            try:
                learn_config(arm.spec)
            except Exception as exc:  # noqa: BLE001
                runner, note = "unsupported", f"학습기가 spec을 거부: {type(exc).__name__}: {exc}"
        arm_seeds = [int(s) for s in (seeds if seeds is not None else (arm.spec.get("train") or {}).get("seeds") or [])]
        own = [s for s in arm_seeds if s in [int(x) for x in (arm.spec.get("train") or {}).get("seeds") or []]]
        for seed in arm_seeds:
            if seed not in own:
                raise NotebookToolError(f"시드 {seed}가 arm {arm.label}의 train.seeds에 없다(F1). SEEDS를 고친다.")
            record = None
            if sha is not None:
                key = launch_key(sha, seed)
                record = next((r for r in records if r.get("key") == key), None)
            if runner == "heuristic":
                state = {"code": "heuristic", "상태": STATE_KO["heuristic"], "alive": False}
            elif runner == "unsupported":
                state = {"code": "unsupported", "상태": STATE_KO["unsupported"], "alive": False}
            else:
                dirs = find_logs_dirs(out_root, sha, seed)
                logs = Path(record["logs_dir"]) if record and record.get("logs_dir") else (dirs[-1] if dirs else None)
                if logs is not None and not logs.exists() and record is None:
                    logs = None
                state = run_state(logs, record)
                if logs is None and record is None:
                    state = {"code": "none", "상태": STATE_KO["none"], "alive": False, "logs_dir": None}
            items.append(PlanItem(arm=arm, seed=seed, runner=runner, runner_note=note, learn_sha=sha, state=state,
                                  record=record, budget=budget_info(arm.spec)))
    return items


def estimate_seconds(budget: Mapping[str, Any], bench: Optional[Mapping[str, Any]]) -> Optional[float]:
    """처리량 측정값(``learn.bench`` 결과)으로 대략의 학습 시간. 측정 전이거나 예산이 없으면 None(임의 값을 만들지 않는다)."""
    if not bench or budget.get("total_decisions") is None:
        return None
    spd = bench.get("seconds_per_decision")
    if not spd:
        return None
    # [F3, F2 연계] 실제 총 환경 결정(effective_decisions: BC 포함, 올림 이후)이 있으면 그것을 쓴다
    if budget.get("total_env_decisions") is not None:
        decisions = float(budget["total_env_decisions"])
    else:
        decisions = float(budget["total_decisions"]) * float(budget.get("budget_factor") or 1.0)
    est = decisions * float(spd)
    if bench.get("ppo_update_s") and budget.get("total_updates"):
        est += float(bench["ppo_update_s"]) * float(budget["total_updates"])
    return est


def fmt_duration(seconds: Optional[float]) -> str:
    if seconds is None or not math.isfinite(float(seconds)):
        return "미정"
    s = int(round(float(seconds)))
    if s < 90:
        return f"{s}초"
    if s < 5400:
        return f"{s / 60:.0f}분"
    return f"{s / 3600:.1f}시간"


def item_commit_gb(it: PlanItem) -> Tuple[float, str]:
    """[F6 X6-02] 계획 항목 하나의 예상 커밋(GiB)과 근거(:func:`train_commit_estimate`). 계획표 ``expected_commit_gb`` 열."""
    return train_commit_estimate(it.arm.spec)


def plan_rows(items: Sequence[PlanItem], bench: Optional[Mapping[str, Mapping[str, Any]]] = None) -> List[Dict[str, Any]]:
    """계획표 행. ``bench``: arm 이름 -> 처리량 측정 결과(없으면 예상 시간 '미정')."""
    rows = []
    for it in items:
        b = it.budget
        budget = "미정(None)" if b.get("total_decisions") is None else f"{int(b['total_decisions']):,}"
        if b.get("budget_factor", 1.0) != 1.0:
            budget += f" x{b['budget_factor']:g}" + (f" ({b['budget_tag']})" if b.get("budget_tag") else "")
        if b.get("override_updates") is not None:
            budget += f" [업데이트 {b['override_updates']} 직접 지정: 스모크 전용]"
        est = estimate_seconds(b, (bench or {}).get(it.arm.label)) if it.runner == "core" else None
        st = it.state
        prog = ""
        if st.get("update") is not None and st.get("total_updates"):
            prog = f"{st['update']}/{st['total_updates']}"
        rows.append({"arm": it.arm.label, "ID": it.arm.plan_id or "-", "시드": it.seed, "실행기": it.runner,
                     "spec 해시(P)": (it.arm.p_sha256 or "-")[:12], "학습기 해시": it.learn_sha or "-",
                     "정보 등급": it.arm.info_class, "예산(total_decisions)": budget,
                     "예산 종류": b.get("budget_kind") or ("오류" if b.get("effective_error") else "-"),
                     "예산 계산": b.get("budget_accounting") or "-",
                     "실제 총 환경 결정(BC 포함)": (f"{int(b['total_env_decisions']):,}" if b.get("total_env_decisions") is not None
                                             else ("-" if not b.get("budget_kind") else "미정")),
                     "업데이트 수": b.get("total_updates") if b.get("total_updates") is not None else "-",
                     "예상 시간": fmt_duration(est) if it.runner == "core" else "-",
                     "expected_commit_gb": item_commit_gb(it)[0],
                     "커밋 근거": item_commit_gb(it)[1],
                     "상태": st.get("상태"), "진행": prog or "-"})
    return rows


def fairness_rows(arms: Sequence[Arm]) -> Tuple[bool, List[Dict[str, Any]]]:
    """arm 묶음을 다시 행렬로 만들어 공정성 점검(F1~F12) 요약. (통과 여부, 오류·경고 행)."""
    from sim2d_gen3.experiment import ArmMatrix, ExperimentSpec
    pairs = []
    for a in arms:
        d = {k: v for k, v in a.spec.items() if k != "learn"}
        pairs.append((a.label, ExperimentSpec.from_dict(d)))
    report = ArmMatrix(arms=pairs).validate()
    rows = [{"등급": {"error": "오류", "warning": "경고"}.get(f.severity, f.severity), "ID": f.check_id,
             "내용": f.message, "arm": ", ".join(f.arms) if f.arms else "-"}
            for f in report.all() if f.severity in ("error", "warning")]
    return bool(report.ok), rows


# ==================================================================================================== 시작
def runner_command(runner: str, *, spec_path: Path, seed: int, run_name: str, out_root: Path,
                   device: Optional[str] = None, python: Optional[str] = None, resume: bool = False,
                   allow_manifest_mismatch: bool = False) -> List[str]:
    """학습기 실행 명령(``python -m sim2d_gen3.learn.run ...`` 또는 ``... .modules.bc_runner ...``).

    [F3, F2 연계] ``allow_manifest_mismatch=True``는 재개(``resume``)에서만 학습기에 ``--allow-manifest-mismatch``를 붙인다.
    기본은 거부(저장된 실행 manifest의 지도 내용·링크 조건·소스 해시가 지금과 다르면 학습기가 재개를 거부한다)."""
    if runner not in RUNNER_MODULES:
        raise NotebookToolError(f"실행기 {runner!r}로는 학습을 시작할 수 없다.")
    cmd = [python or sys.executable, "-m", RUNNER_MODULES[runner], "--spec", str(spec_path), "--seed", str(int(seed)),
           "--out-root", str(out_root), "--run-name", run_name]
    if device in ("cpu", "cuda"):
        cmd += ["--device", device]
    if resume:
        if runner != "core":
            raise NotebookToolError("복제 실행기(bc_runner)는 재개를 지원하지 않는다. 새 이름으로 다시 시작한다.")
        cmd += ["--resume", "--break-stale-lock"]
        if allow_manifest_mismatch:
            cmd += ["--allow-manifest-mismatch"]
    elif allow_manifest_mismatch:
        raise NotebookToolError("allow_manifest_mismatch는 재개에서만 쓴다(새 학습에는 비교할 저장 manifest가 없다).")
    return cmd


def start_check(items: Sequence[PlanItem]) -> List[str]:
    """선택한 항목으로 시작해도 되는지(예산 None, 실행기 없음, 이미 실행 중·완료). 막히는 이유 목록."""
    problems = []
    for it in items:
        tag = f"{it.arm.label} 시드 {it.seed}"
        if it.runner in ("heuristic", "unsupported"):
            problems.append(f"{tag}: {STATE_KO[it.runner]}({it.runner_note}). 선택에서 뺀다.")
            continue
        if it.budget.get("total_decisions") is None and it.budget.get("override_updates") is None:
            problems.append(f"{tag}: 학습 예산(train.total_decisions)이 None이다. 처리량을 잰 뒤(4절) 노트북 10에서 예산을 "
                            f"정해 행렬을 다시 저장하거나 SPEC_OVERRIDES에 같은 값을 넣는다(모든 arm 같은 값, F2).")
        if it.state.get("code") in ("running", "starting"):
            problems.append(f"{tag}: 이미 실행 중이다(pid {it.state.get('pid')}). 두 번 시작하지 않는다.")
        if it.state.get("code") == "completed":
            problems.append(f"{tag}: 이미 완료됐다({it.state.get('logs_dir')}). 다시 학습하려면 spec을 바꿔 새 해시로 한다.")
    return problems


def _claim(lock_path: Path, stale_pid_ok: bool = True) -> bool:
    """시작 잠금 파일을 배타적으로 만든다. 남은 잠금의 pid가 끝났으면 치우고 다시 시도한다."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            with open(lock_path, "x", encoding="utf-8") as f:
                json.dump({"pid": os.getpid(), "at": datetime.now().isoformat(timespec="seconds")}, f)
            return True
        except FileExistsError:
            info = _read_json(lock_path) or {}
            if stale_pid_ok and not pid_alive(info.get("pid")):
                try:
                    lock_path.unlink()
                except FileNotFoundError:
                    pass
                continue
            return False
    return False


def start_runs(items: Sequence[PlanItem], *, enabled: bool, root: Path, out_root: Path, out_dir: Path,
               max_parallel: int, device: Optional[str] = None, preflight_report: Optional[Preflight] = None,
               python: Optional[str] = None, extra_env: Optional[Mapping[str, str]] = None,
               command_builder: Optional[Callable[..., List[str]]] = None,
               timestamp: Optional[str] = None, total_max_parallel: Optional[int] = None) -> List[Dict[str, Any]]:
    """선택한 arm x 시드를 독립 프로세스로 시작한다. 결과 행 목록(시작함/건너뜀/거부).

    [F3 X4B-05] 전체 시작 잠금(``launches/start_all.lock``)과 항목 잠금을 잡은 **뒤에** 최신 시작 기록(``launches/<키>.json``)의
    pid·생성 시각과 학습기 기록(``status.json``)을 다시 읽는다. 이미 살아 있으면 ``건너뜀: 이미 실행 중``, 완료됐으면
    ``건너뜀: 이미 완료``다(계획 객체 ``PlanItem.state``는 셀을 다시 실행하면 오래된 값일 수 있어 믿지 않는다).
    ``total_max_parallel``을 주면 잠금 안에서 살아 있는 실행 수를 다시 세어 한도를 넘는 항목은 거부한다.
    점검을 강제로 넘겼으면(``preflight_report.forced``) 시작 기록에 ``forced_unchecked``로 남긴다.

    * ``enabled=False``면 아무것도 시작하지 않고 계획만 돌려준다.
    * ``preflight_report.ok``가 False이거나 ``start_check``가 문제를 찾으면 ``NotebookToolError``로 거부한다.
    * 복제 실행기 arm(``bc_runner``)을 먼저 시작한다.
    * 시작 기록은 ``out_dir/launches/<학습기 해시>_s<시드>.json``, 표준 출력은 ``out_dir/launches/logs/<이름>.out``,
      학습기에 넘긴 spec은 ``out_dir/specs/<arm>_<해시>.json``.
    * ``command_builder``(시험용): ``runner_command``와 같은 키워드를 받아 명령을 돌려준다.
    """
    order = sorted(items, key=lambda it: (it.runner != "bc_runner", it.arm.label, it.seed))
    if not enabled:
        return [{"arm": it.arm.label, "시드": it.seed, "결과": "시작 안 함(스위치 꺼짐)", "실행기": it.runner}
                for it in order]
    problems = start_check(order)
    if problems:
        raise NotebookToolError("시작을 거부한다:\n- " + "\n- ".join(problems))
    require_preflight(preflight_report, n=len(order), what="학습 시작", purpose="train")   # [F6] 함수 안에서도 강제
    if len(order) > int(max_parallel):
        raise NotebookToolError(f"선택 {len(order)}개가 MAX_PARALLEL {max_parallel}보다 많다. 나눠서 시작한다.")
    launch_dir = safe_join(out_dir, "launches")
    spec_dir = safe_join(out_dir, "specs")
    build = command_builder or runner_command
    ts = timestamp or datetime.now().strftime("%Y%m%d_%H%M%S")
    forced = list(getattr(preflight_report, "forced", None) or [])
    results = []
    all_lock = launch_dir / "start_all.lock"
    if not _claim(all_lock):
        return [{"arm": it.arm.label, "시드": it.seed, "결과": "거부: 다른 셀이 학습을 시작하는 중(전체 시작 잠금)"}
                for it in order]
    try:
        for it in order:
            results.append(_start_one(it, launch_dir=launch_dir, spec_dir=spec_dir, root=root, out_root=out_root,
                                      build=build, ts=ts, device=device, python=python, extra_env=extra_env,
                                      forced=forced, total_max_parallel=total_max_parallel))
    finally:
        try:
            all_lock.unlink()
        except FileNotFoundError:
            pass
    return results


def recheck_item(it: PlanItem, *, launch_dir: Path, out_root: Path) -> Optional[str]:
    """[F3 X4B-05] 잠금 안에서 쓰는 재확인: 최신 시작 기록과 학습기 기록을 다시 읽어 이미 실행 중이거나 완료면 이유, 아니면 None."""
    rec = _read_json(Path(launch_dir) / f"{it.key}.json") if it.key else None
    if isinstance(rec, dict) and rec.get("format") == LAUNCH_FORMAT and pid_alive(rec.get("pid"), rec.get("create_time")):
        return f"건너뜀: 이미 실행 중(pid {rec.get('pid')}, {rec.get('run_name')})"
    logs = None
    if isinstance(rec, dict) and rec.get("logs_dir"):
        logs = Path(rec["logs_dir"])
    elif it.learn_sha:
        dirs = find_logs_dirs(out_root, it.learn_sha, it.seed)
        logs = dirs[-1] if dirs else None
    if logs is not None and logs.exists():
        st = run_state(logs, rec if isinstance(rec, dict) else None)
        if st["code"] in ("running", "starting"):
            return f"건너뜀: 이미 실행 중(pid {st.get('pid')})"
        if st["code"] == "completed":
            return f"건너뜀: 이미 완료({logs})"
    return None


def _start_one(it: PlanItem, *, launch_dir: Path, spec_dir: Path, root: Path, out_root: Path, build, ts: str,
               device: Optional[str], python: Optional[str], extra_env: Optional[Mapping[str, str]],
               forced: Sequence[str], total_max_parallel: Optional[int]) -> Dict[str, Any]:
    key = it.key
    lock = launch_dir / f"{key}.lock"
    if not _claim(lock):
        return {"arm": it.arm.label, "시드": it.seed, "결과": "거부: 같은 항목을 다른 셀이 시작 중(잠금)"}
    try:
        again = recheck_item(it, launch_dir=launch_dir, out_root=out_root)
        if again:
            return {"arm": it.arm.label, "시드": it.seed, "결과": again}
        if total_max_parallel is not None:
            n_alive, _pids = running_count(launch_dir)
            if n_alive >= int(total_max_parallel):
                return {"arm": it.arm.label, "시드": it.seed,
                        "결과": f"거부: 동시 실행 한도(잠금 안에서 다시 셈: 실행 중 {n_alive}, 한도 {total_max_parallel})"}
        spec_path = spec_dir / f"{slug(it.arm.label)}_{it.learn_sha}.json"
        spec_dir.mkdir(parents=True, exist_ok=True)
        spec_text = json.dumps(it.arm.spec, indent=2, sort_keys=True, ensure_ascii=False, default=str) + "\n"
        if spec_path.is_file() and spec_path.read_text(encoding="utf-8") != spec_text:
            raise NotebookToolError(f"{spec_path}에 다른 내용이 있다. 같은 학습기 해시인데 내용이 다르면 안 된다.")
        spec_path.write_text(spec_text, encoding="utf-8")
        name = run_name_for(it.arm.spec, it.seed, ts)
        cmd = build(it.runner, spec_path=spec_path, seed=it.seed, run_name=name, out_root=out_root,
                    device=device, python=python)
        log_path = launch_dir / "logs" / f"{name}.out"
        proc = launch_detached(cmd, cwd=root, log_path=log_path, env=child_env(extra_env))
        record = {"format": LAUNCH_FORMAT, "key": key, "arm": it.arm.label, "seed": it.seed, "runner": it.runner,
                  "run_name": name, "pid": proc["pid"], "create_time": proc["create_time"], "cmd": cmd,
                  "stdout_log": str(log_path), "spec_path": str(spec_path), "out_root": str(out_root),
                  "logs_dir": str(Path(out_root) / "logs" / name), "model_dir": str(Path(out_root) / "model" / name),
                  "info_class": it.arm.info_class, "p_sha256": it.arm.p_sha256, "learn_sha8": it.learn_sha,
                  "device": device or "auto", "started_at": datetime.now().isoformat(timespec="seconds"),
                  "forced_unchecked": list(forced)}
        _write_json(launch_dir / f"{key}.json", record)
        out = {"arm": it.arm.label, "시드": it.seed, "결과": "시작함", "pid": proc["pid"], "실행 이름": name,
               "표준 출력": str(log_path)}
        if forced:
            out["강제 시작(확인하지 못한 점검)"] = "; ".join(forced)
        return out
    finally:
        try:
            lock.unlink()
        except FileNotFoundError:
            pass


def running_count(launch_dir: Path) -> Tuple[int, List[int]]:
    """노트북이 시작한 학습 중 살아 있는 수와 pid 목록."""
    pids = [int(r["pid"]) for r in launch_records(launch_dir) if pid_alive(r.get("pid"), r.get("create_time"))]
    return len(pids), pids


# ==================================================================================================== 꼬리 읽기
class JsonlTail:
    """JSONL 파일을 읽은 위치부터만 읽는다. 최근 ``maxlen``행만 남기고, 끝이 잘린 줄은 다음 읽기로 미룬다.

    파일이 줄어들면(새로 쓰임) 처음부터 다시 읽는다. 메모리는 ``maxlen``, 한 번에 읽는 ``max_bytes``, 그리고 한 레코드(줄)의
    최대 크기 ``max_record_bytes``(기본 1 MiB)로 묶인다.

    [F3 X4B-06] 줄바꿈 없이 길어지는 부분 레코드(손상된 로그)가 ``max_record_bytes``를 넘으면 그 레코드를 버리고
    ``oversize``를 1 늘린 뒤 다음 줄바꿈까지 읽은 바이트를 버린다(예전에는 ``_partial``이 상한 없이 커졌다). 한 번에 읽은
    덩어리 안의 완전한 줄도 이 크기를 넘으면 같은 방식으로 버린다.
    """

    def __init__(self, path, maxlen: int = 4000, max_record_bytes: int = 1 << 20) -> None:
        self.path = Path(path)
        self.offset = 0
        self.rows: deque = deque(maxlen=int(maxlen))
        self.total = 0
        self.bad = 0
        self.oversize = 0
        self.max_record_bytes = int(max_record_bytes)
        self._partial = b""
        self._skipping = False

    def read(self, max_bytes: int = 4_000_000) -> int:
        if not self.path.is_file():
            return 0
        size = self.path.stat().st_size
        if size < self.offset:
            self.offset, self._partial, self._skipping = 0, b"", False
            self.rows.clear()
        if size == self.offset:
            return 0
        with open(self.path, "rb") as f:
            f.seek(self.offset)
            chunk = f.read(int(max_bytes))
        self.offset += len(chunk)
        if self._skipping:                       # 버리는 중인 너무 긴 레코드의 나머지
            cut = chunk.find(b"\n")
            if cut < 0:
                return 0
            chunk = chunk[cut + 1:]
            self._skipping = False
        data = self._partial + chunk
        lines = data.split(b"\n")
        self._partial = lines.pop()
        if len(self._partial) > self.max_record_bytes:
            self._partial = b""
            self._skipping = True
            self.oversize += 1
        n = 0
        for line in lines:
            if len(line) > self.max_record_bytes:
                self.oversize += 1
                continue
            line = line.strip()
            if not line:
                continue
            try:
                self.rows.append(json.loads(line.decode("utf-8")))
                n += 1
            except (ValueError, UnicodeDecodeError):
                self.bad += 1
        self.total += n
        return n


def tail_lines(path, n: int = 20, max_bytes: int = 65536) -> List[str]:
    """텍스트 파일 끝 ``n``줄(끝 ``max_bytes``만 읽는다)."""
    p = Path(path)
    if not p.is_file():
        return []
    size = p.stat().st_size
    with open(p, "rb") as f:
        f.seek(max(0, size - int(max_bytes)))
        data = f.read()
    text = data.decode("utf-8", errors="replace")
    lines = text.splitlines()
    if size > max_bytes and lines:
        lines = lines[1:]
    return lines[-int(n):]


# ==================================================================================================== 감시
@dataclass
class RunView:
    """감시 대상 하나(arm x 시드의 한 실행)."""

    label: str
    seed: int
    info_class: str
    logs_dir: Path
    record: Optional[Dict[str, Any]] = None
    tail: Optional[JsonlTail] = None
    memory: deque = field(default_factory=lambda: deque(maxlen=200))

    def metrics_path(self) -> Path:
        p = self.logs_dir / "metrics.jsonl"
        return p if p.is_file() or not (self.logs_dir / "bc_metrics.jsonl").is_file() else self.logs_dir / "bc_metrics.jsonl"

    def refresh(self) -> int:
        if self.tail is None or self.tail.path != self.metrics_path():
            self.tail = JsonlTail(self.metrics_path())
        n = self.tail.read()
        pid = (self.record or {}).get("pid")
        if pid is not None and pid_alive(pid, (self.record or {}).get("create_time")):
            mb = process_memory_mb(pid)
            if mb is not None:
                self.memory.append((time.time(), mb))
        return n


def views_from_plan(items: Sequence[PlanItem]) -> List[RunView]:
    out = []
    for it in items:
        d = it.state.get("logs_dir")
        if d:
            out.append(RunView(label=it.arm.label, seed=it.seed, info_class=it.arm.info_class, logs_dir=Path(d),
                               record=it.record))
    return out


def _last(rows: Iterable[Mapping[str, Any]], mode: str) -> Optional[Mapping[str, Any]]:
    last = None
    for r in rows:
        if r.get("mode") == mode:
            last = r
    return last


def _num(v: Any, fmt: str = "{:.3f}") -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "-"
    if not math.isfinite(f):
        return "NaN" if f != f else str(f)
    return fmt.format(f)


def eta_seconds(rows: Sequence[Mapping[str, Any]], window: int = 20) -> Optional[float]:
    train = [r for r in rows if r.get("mode") == "train" and r.get("update_seconds") is not None]
    if not train:
        return None
    last = train[-1]
    total, upd = last.get("total_updates"), last.get("update")
    if total is None or upd is None:
        return None
    secs = sorted(float(r["update_seconds"]) for r in train[-int(window):])
    med = secs[len(secs) // 2]
    return max(0.0, (int(total) - int(upd)) * med)


def watch_rows(views: Sequence[RunView]) -> List[Dict[str, Any]]:
    """감시 표: 업데이트, 에피소드, 보상, 커버리지, 엔트로피, KL, 클립 비율, 학습률, 처리량, 마지막 선택 평가, 남은 시간."""
    rows = []
    for v in views:
        st = run_state(v.logs_dir, v.record)
        rs = list(v.tail.rows) if v.tail else []
        t = _last(rs, "train") or {}
        e = _last(rs, "eval") or {}
        sel = e.get("selection") or {}
        upd = t.get("update")
        tot = t.get("total_updates")
        rows.append({"arm": v.label, "시드": v.seed, "정보 등급": v.info_class, "상태": st["상태"],
                     "업데이트": f"{upd}/{tot}" if upd is not None else (t.get("stage") or "-"),
                     "에피소드": t.get("episode_count", "-"), "보상": _num(t.get("reward"), "{:.2f}"),
                     "커버리지": _num(t.get("coverage")), "엔트로피": _num(t.get("entropy")),
                     "KL": _num(t.get("approx_kl"), "{:.4f}"), "클립": _num(t.get("clip_frac")),
                     "학습률": _num(t.get("lr"), "{:.2e}"), "결정/초": _num(t.get("decisions_per_s"), "{:.2f}"),
                     "선택 평가": (f"upd {e.get('update', e.get('stage', '-'))}: cov {_num(e.get('coverage'))}, "
                                f"d95 {_num(e.get('d95'), '{:.0f}')}, 검열 {_num(sel.get('censored_rate'), '{:.2f}')}")
                     if e else "-",
                     "남은 시간": fmt_duration(eta_seconds(rs)) if st["code"] == "running" else "-",
                     "메모리(MB)": _num(v.memory[-1][1], "{:.0f}") if v.memory else "-"})
    return rows


def _downsample(xs: Sequence[float], ys: Sequence[float], limit: int = 500):
    n = len(xs)
    if n <= limit:
        return list(xs), list(ys)
    step = int(math.ceil(n / limit))
    return list(xs[::step]), list(ys[::step])


CURVE_KEYS = (("reward", "보상(최근 에피소드)"), ("coverage", "커버리지(최근 에피소드)"), ("entropy", "엔트로피"),
              ("approx_kl", "근사 KL"), ("clip_frac", "클립 비율"))


def curves_figure(views: Sequence[RunView], keys=CURVE_KEYS, limit: int = 500):
    """arm끼리 곡선을 겹쳐 그린다. 색은 정보 등급, 선 모양은 시드 순서. 마지막 칸은 선택 평가 D95.
    그림을 돌려준다(호출자가 ``plt.close(fig)``)."""
    import matplotlib.pyplot as plt
    n = len(keys) + 1
    cols = 3
    rows = int(math.ceil(n / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(4.2 * cols, 2.8 * rows), layout="constrained", squeeze=False)
    styles = ("-", "--", ":", "-.")
    seeds = sorted({v.seed for v in views})
    seen_labels = set()
    for v in views:
        rs = list(v.tail.rows) if v.tail else []
        train = [r for r in rs if r.get("mode") == "train" and r.get("update") is not None]
        ev = [r for r in rs if r.get("mode") == "eval" and r.get("update") is not None and r.get("d95") is not None]
        color = INFO_COLORS.get(v.info_class, "#555555")
        ls = styles[seeds.index(v.seed) % len(styles)]
        lab = f"{v.label} ({v.info_class})"
        show = lab not in seen_labels
        seen_labels.add(lab)
        for ax, (k, _title) in zip(axes.flat, keys):
            pts = [(r["update"], r[k]) for r in train if isinstance(r.get(k), (int, float))]
            if pts:
                x, y = _downsample([p[0] for p in pts], [p[1] for p in pts], limit)
                ax.plot(x, y, ls, color=color, lw=1.2, label=lab if show else None)
        ax = axes.flat[len(keys)]
        if ev:
            x, y = _downsample([r["update"] for r in ev], [r["d95"] for r in ev], limit)
            ax.plot(x, y, ls, marker="o", ms=3, color=color, lw=1.2)
    for ax, (_k, title) in zip(axes.flat, keys):
        ax.set_title(title)
        ax.set_xlabel("업데이트")
    axes.flat[len(keys)].set_title("선택 평가 D95(낮을수록 좋음, 지평에서 검열)")
    axes.flat[len(keys)].set_xlabel("업데이트")
    for ax in list(axes.flat)[n:]:
        ax.axis("off")
    handles, labels = axes.flat[0].get_legend_handles_labels()
    if handles:
        fig.legend(handles, labels, loc="outside lower center", ncol=min(4, len(handles)), fontsize=8)
    if not views:
        axes.flat[0].text(0.5, 0.5, "감시할 실행이 없다", ha="center", va="center", transform=axes.flat[0].transAxes)
    return fig


def health_findings(view: RunView, *, stall_minutes: float = 15.0, now: Optional[float] = None) -> List[Dict[str, Any]]:
    """학습 실패 점검: NaN, 처리량 급락, 메모리 증가, 로그 정지, 실패 상태."""
    now = now or time.time()
    out: List[Dict[str, Any]] = []
    st = run_state(view.logs_dir, view.record)
    rs = list(view.tail.rows) if view.tail else []
    train = [r for r in rs if r.get("mode") == "train"]
    for key in ("reward", "policy_loss", "value_loss", "approx_kl", "entropy"):
        bad = [r.get("update") for r in train if isinstance(r.get(key), float) and not math.isfinite(r[key])]
        if bad:
            out.append({"등급": "오류", "점검": "NaN/무한대", "내용": f"{key}가 업데이트 {bad[:5]}에서 유한하지 않다"})
    dps = [float(r["decisions_per_s"]) for r in train if isinstance(r.get("decisions_per_s"), (int, float))]
    if len(dps) >= 15:
        early = sorted(dps[:-5])[len(dps[:-5]) // 2]
        late = sorted(dps[-5:])[2]
        if early > 0 and late < 0.5 * early:
            out.append({"등급": "경고", "점검": "처리량 급락", "내용": f"최근 결정/초 {late:.2f} < 이전 중앙값 {early:.2f}의 절반"})
    if len(view.memory) >= 3:
        m0, m1 = view.memory[0][1], view.memory[-1][1]
        if m1 > 1.5 * m0 and m1 - m0 > 1024:
            out.append({"등급": "경고", "점검": "메모리 증가", "내용": f"프로세스 메모리 {m0:.0f} -> {m1:.0f} MB"})
    if st["code"] == "running":
        newest = max([p.stat().st_mtime for p in (view.logs_dir / "train.log", view.metrics_path()) if p.is_file()],
                     default=None)
        if newest is not None and now - newest > stall_minutes * 60:
            out.append({"등급": "경고", "점검": "로그 정지",
                        "내용": f"{(now - newest) / 60:.0f}분 동안 로그가 늘지 않았다(한도 {stall_minutes:.0f}분)"})
    if st["code"] in ("failed", "stale"):
        out.append({"등급": "오류", "점검": "실행 실패", "내용": str(st.get("error") or st["상태"])[:300]})
    return [dict(r, arm=view.label, 시드=view.seed) for r in out]


def watch_loop(views: Sequence[RunView], *, show: Callable[[List[RunView]], None], refresh_s: float = 60.0,
               max_refresh: int = 30, max_seconds: float = 1800.0, sleep: Callable[[float], None] = time.sleep) -> int:
    """주기적 갱신. ``show(views)``가 화면을 다시 그린다(호출자가 ``clear_output(wait=True)``와 ``plt.close``를 책임).
    ``max_refresh``번 또는 ``max_seconds``초가 지나거나 모든 실행이 끝나면 멈춘다. 갱신 횟수를 돌려준다."""
    t0 = time.time()
    n = 0
    while n < int(max_refresh) and time.time() - t0 <= float(max_seconds):
        for v in views:
            v.refresh()
        show(list(views))
        n += 1
        if not any(run_state(v.logs_dir, v.record)["code"] in ("running", "starting") for v in views):
            break
        sleep(float(refresh_s))
    return n


# ==================================================================================================== 중단·재개
def stop_run(record: Mapping[str, Any], *, confirm: str, launch_dir: Path) -> Dict[str, Any]:
    """노트북이 시작한 학습 하나를 끝낸다. ``confirm``이 실행 이름과 정확히 같아야 한다(기본 거부)."""
    name = str(record.get("run_name"))
    if str(confirm) != name:
        raise NotebookToolError(f"중단 확인이 실행 이름과 다르다. 정말 끝내려면 STOP_CONFIRM = {name!r}로 둔다(기본 거부).")
    result = stop_process(int(record["pid"]), record.get("create_time"))
    path = Path(launch_dir) / f"{record['key']}.json"
    data = _read_json(path) or dict(record)
    data.pop("_path", None)
    data["stopped_at"] = datetime.now().isoformat(timespec="seconds")
    data["stop_result"] = result
    _write_json(path, data)
    return result


def resume_rows(items: Sequence[PlanItem]) -> List[Dict[str, Any]]:
    """재개 후보 표: 상태, 마지막 업데이트, ``state.pt`` 유무와 시각, 재개 가능 여부."""
    rows = []
    for it in items:
        if it.runner not in ("core", "bc_runner") or it.state.get("code") in ("none", None):
            continue
        rec = it.record or {}
        name = rec.get("run_name") or (Path(it.state["logs_dir"]).name if it.state.get("logs_dir") else None)
        model_dir = Path(rec["model_dir"]) if rec.get("model_dir") else (
            Path(it.state["logs_dir"]).parent.parent / "model" / name if it.state.get("logs_dir") else None)
        st_pt = model_dir / "state.pt" if model_dir else None
        has = bool(st_pt and st_pt.is_file())
        can = it.runner == "core" and has and it.state.get("code") in ("stopped", "stale", "failed")
        why = "재개 가능" if can else (
            "복제 실행기는 재개하지 않음(새 이름으로)" if it.runner == "bc_runner" else
            "실행 중" if it.state.get("code") == "running" else "완료" if it.state.get("code") == "completed" else
            "state.pt 없음" if not has else "해당 없음")
        rows.append({"arm": it.arm.label, "시드": it.seed, "실행 이름": name, "상태": it.state.get("상태"),
                     "업데이트": f"{it.state.get('update')}/{it.state.get('total_updates')}",
                     "state.pt": (datetime.fromtimestamp(st_pt.stat().st_mtime).isoformat(timespec="seconds")
                                  if has else "없음"), "재개": why})
    return rows


def resume_run(item: PlanItem, *, enabled: bool, root: Path, out_dir: Path, preflight_report: Optional[Preflight],
               device: Optional[str] = None, python: Optional[str] = None,
               command_builder: Optional[Callable[..., List[str]]] = None,
               allow_manifest_mismatch: bool = False) -> Dict[str, Any]:
    """중단·비정상 종료된 코어 학습을 같은 이름으로 재개한다(``--resume --break-stale-lock``).

    [F3, F2 연계] 학습기는 저장된 실행 manifest(지도 내용·링크 조건·소스 해시)가 지금과 다르면 재개를 거부한다(기본).
    ``allow_manifest_mismatch=True``면 ``--allow-manifest-mismatch``를 넘기고 시작 기록에 남긴다."""
    rec = item.record
    if not enabled:
        return {"결과": "재개 안 함(스위치 꺼짐)"}
    if rec is None:
        raise NotebookToolError("노트북이 시작한 기록이 없는 실행은 여기서 재개하지 않는다(명령줄에서 --resume으로 한다).")
    if item.runner != "core" or item.state.get("code") not in ("stopped", "stale", "failed"):
        raise NotebookToolError(f"재개할 수 없는 상태다: 실행기 {item.runner}, 상태 {item.state.get('상태')}.")
    require_preflight(preflight_report, n=1, what="학습 재개", purpose="train")              # [F6] 함수 안에서도 강제
    spec_path = Path(rec["model_dir"]) / "spec.json"
    if not spec_path.is_file():
        spec_path = Path(rec["spec_path"])
    build = command_builder or runner_command
    extra = {"allow_manifest_mismatch": True} if allow_manifest_mismatch else {}   # 가짜 실행기 서명과도 맞게 켤 때만 넘긴다
    cmd = build("core", spec_path=spec_path, seed=item.seed, run_name=rec["run_name"], out_root=Path(rec["out_root"]),
                device=device, python=python, resume=True, **extra)
    log_path = Path(rec["stdout_log"])
    proc = launch_detached(cmd, cwd=root, log_path=log_path, env=child_env())
    data = dict(rec)
    data.pop("_path", None)
    data.pop("stopped_at", None)
    data.update(pid=proc["pid"], create_time=proc["create_time"], cmd=cmd,
                resumed_at=datetime.now().isoformat(timespec="seconds"),
                forced_unchecked=list(getattr(preflight_report, "forced", None) or []),
                allow_manifest_mismatch=bool(allow_manifest_mismatch))
    _write_json(safe_join(out_dir, "launches") / f"{rec['key']}.json", data)
    return {"결과": "재개함", "pid": proc["pid"], "실행 이름": rec["run_name"]}


# ==================================================================================================== 모델 카드
def _first_jsonl(path: Path, mode: str) -> Optional[Dict[str, Any]]:
    if not path.is_file():
        return None
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for i, line in enumerate(f):
            if i > 200:
                break
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("mode") == mode:
                return r
    return None


def model_card(view: RunView) -> Dict[str, Any]:
    """한 실행의 모델 카드(spec 해시, 파라미터 수, 결정당 추론 시간, 곡선 요약, 체크포인트, 정보 등급, 한계)."""
    logs = view.logs_dir
    model = logs.parent.parent / "model" / logs.name
    status = _read_json(logs / "status.json") or {}
    cap = _read_json(logs / "capacity.json") or {}
    spec = _read_json(model / "spec.json") or {}
    if view.tail is None:
        view.refresh()
    rs = list(view.tail.rows) if view.tail else []
    first = _first_jsonl(view.metrics_path(), "train") or {}
    last = _last(rs, "train") or {}
    evals = [r for r in rs if r.get("mode") == "eval" and r.get("d95") is not None]
    best_eval = min(evals, key=lambda r: float(r["d95"])) if evals else None
    method = dict(spec.get("method") or {})
    course = dict(spec.get("course") or {})
    train = dict(spec.get("train") or {})
    limits = [LINK_NOTICE]
    info = str(method.get("info_class") or view.info_class)
    if "heuristic_guided" in info:
        limits.append("heuristic_guided: R1 같은 비학습 계획기의 출력을 입력·사전·감독으로 받는다. R1에 가까워지는 이득은 "
                      "안내 신호의 이득일 수 있어 self 등급 arm과 섞어 보고하지 않는다.")
    if "train_privileged" in info:
        limits.append("train_privileged: 학습 때만 critic이 정답 지도를 본다. 실행(평가) 정책은 보지 않는다.")
    if cap.get("f6_warning"):
        limits.append(f"F6 경고: 학습 가능 파라미터가 같은 크기 B0의 {cap.get('param_ratio_vs_b0'):.2f}배다.")
    if (cap.get("budget") or {}).get("total_updates_overridden"):
        limits.append("업데이트 수를 직접 지정한 스모크 실행이다(예산 공정성 F2 밖). 결과를 해석하지 않는다.")
    ckpts = {n: str(model / n) for n in CHECKPOINT_NAMES if (model / n).is_file()}
    selected = status.get("selected_checkpoint")
    return {"format": CARD_FORMAT, "run_name": logs.name, "arm": view.label, "seed": view.seed,
            "method": method.get("name"), "plan_id": method.get("plan_id"), "info_class": info,
            "state": run_state(logs, view.record)["상태"],
            "learn_spec_sha256": learn_sha8(spec) if spec else None,
            "p_spec_sha256": (view.record or {}).get("p_sha256"),
            "trainable_params": cap.get("trainable_params"), "param_ratio_vs_b0": cap.get("param_ratio_vs_b0"),
            "policy_inference_s_per_decision": cap.get("policy_inference_s_per_decision"),
            "throughput_decisions_per_s": cap.get("throughput_decisions_per_s"), "device": cap.get("device"),
            "budget": cap.get("budget"), "updates_done": cap.get("updates_done"),
            "curve": {"first_coverage": first.get("coverage"), "last_coverage": last.get("coverage"),
                      "last_reward": last.get("reward"), "last_entropy": last.get("entropy"),
                      "best_select_d95": best_eval.get("d95") if best_eval else None,
                      "best_select_update": best_eval.get("update") if best_eval else None,
                      "last_select": {k: (evals[-1] or {}).get(k) for k in ("update", "coverage", "d95")} if evals else None},
            "checkpoints": ckpts, "last_checkpoint": status.get("last_checkpoint") or ckpts.get("last.pt"),
            "selected_checkpoint": selected,
            "selection": {"rule": train.get("selection_rule"), "split": course.get("select_set"),
                          "note": "선택은 사전 규칙대로 검증 집합 한 곳에서만 했다(F11). 보류 집합은 쓰지 않았다."},
            "limitations": limits, "created_at": datetime.now().isoformat(timespec="seconds")}


def card_markdown(card: Mapping[str, Any]) -> str:
    c = card.get("curve") or {}
    rows = [("실행 이름", card["run_name"]), ("arm / 시드", f"{card['arm']} / {card['seed']}"),
            ("방법 (ID)", f"{card.get('method')} ({card.get('plan_id') or '-'})"), ("정보 등급", card["info_class"]),
            ("상태", card["state"]), ("학습기 spec 해시", card.get("learn_spec_sha256") or "-"),
            ("P spec 해시", (card.get("p_spec_sha256") or "-")[:16]),
            ("학습 가능 파라미터", card.get("trainable_params") or "-"),
            ("B0 대비 비", _num(card.get("param_ratio_vs_b0"), "{:.2f}")),
            ("결정당 추론 시간(s)", _num(card.get("policy_inference_s_per_decision"), "{:.2e}")),
            ("처리량(결정/초)", _num(card.get("throughput_decisions_per_s"), "{:.2f}")),
            ("완료 업데이트", card.get("updates_done") or "-"),
            ("커버리지 처음 -> 마지막", f"{_num(c.get('first_coverage'))} -> {_num(c.get('last_coverage'))}"),
            ("최고 선택 D95(업데이트)", f"{_num(c.get('best_select_d95'), '{:.0f}')} ({c.get('best_select_update') or '-'})"),
            ("마지막 체크포인트", card.get("last_checkpoint") or "-"),
            ("선택 체크포인트", card.get("selected_checkpoint") or "-"),
            ("선택 규칙 / 집합", f"{(card.get('selection') or {}).get('rule')} / {(card.get('selection') or {}).get('split')}")]
    lines = [f"#### 모델 카드: {card['arm']} 시드 {card['seed']}", "", "| 항목 | 값 |", "|---|---|"]
    lines += [f"| {k} | {str(v).replace('|', '/')} |" for k, v in rows]
    lines += ["", "**알려진 한계**", ""] + [f"- {x}" for x in card.get("limitations", [])]
    return "\n".join(lines)


def write_cards(cards: Sequence[Mapping[str, Any]], out_dir: Path, overwrite: bool = False) -> List[Path]:
    """``out_dir/cards/<실행 이름>.json``과 ``.md``를 쓴다. 이미 있으면 ``overwrite=True``일 때만."""
    d = safe_join(out_dir, "cards")
    d.mkdir(parents=True, exist_ok=True)
    written = []
    for card in cards:
        base = slug(card["run_name"], 160)
        for suffix, text in ((".json", json.dumps(card, ensure_ascii=False, indent=1, default=str) + "\n"),
                             (".md", card_markdown(card) + "\n")):
            p = d / f"{base}{suffix}"
            if p.exists() and not overwrite:
                raise NotebookToolError(f"{p}가 이미 있다. 덮어쓰려면 CARDS_OVERWRITE=True로 둔다.")
            p.write_text(text, encoding="utf-8")
            written.append(p)
    return written


# ==================================================================================================== 처리량 측정
def bench_command(spec_path: Path, *, decisions: int = 20, robots: Optional[int] = None, with_update: bool = True,
                  device: str = "cpu", out: Optional[Path] = None, python: Optional[str] = None) -> List[str]:
    """``python -m sim2d_gen3.learn.bench``(작업 T의 실제 인자 이름) 명령."""
    cmd = [python or sys.executable, "-m", "sim2d_gen3.learn.bench", "--spec", str(spec_path),
           "--decisions", str(int(decisions)), "--device", device]
    if robots is not None:
        cmd += ["--robots", str(int(robots))]
    if with_update:
        cmd.append("--with-update")
    if out is not None:
        cmd += ["--out", str(out)]
    return cmd


def run_bench(arm: Arm, *, root: Path, out_dir: Path, decisions: int = 20, robots: Optional[int] = None,
              device: str = "cpu", timeout: float = 900.0, python: Optional[str] = None) -> Dict[str, Any]:
    """처리량 측정을 자식 프로세스로 한 번 돌리고(기다린다) 결과 JSON을 ``out_dir/bench/``에 남긴다."""
    bench_dir = safe_join(out_dir, "bench")
    bench_dir.mkdir(parents=True, exist_ok=True)
    sha = learn_sha8(arm.spec) or "nosha"
    spec_path = bench_dir / f"{slug(arm.label)}_{sha}_spec.json"
    spec_path.write_text(json.dumps(arm.spec, indent=2, sort_keys=True, ensure_ascii=False, default=str), encoding="utf-8")
    out = bench_dir / f"{slug(arm.label)}_{sha}_d{int(decisions)}_{device}.json"
    cmd = bench_command(spec_path, decisions=decisions, robots=robots, device=device, out=out, python=python)
    proc = subprocess.run(cmd, cwd=str(root), env=child_env(), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)
    if proc.returncode != 0 or not out.is_file():
        raise NotebookToolError(f"처리량 측정 실패(종료 코드 {proc.returncode}):\n{(proc.stdout + proc.stderr)[-1500:]}")
    return json.loads(out.read_text(encoding="utf-8"))


def bench_path(arm: Arm, out_dir: Path, decisions: int, device: str) -> Path:
    sha = learn_sha8(arm.spec) or "nosha"
    return safe_join(out_dir, "bench", f"{slug(arm.label)}_{sha}_d{int(decisions)}_{device}.json")


FAILURE_CHECKLIST = [
    {"증상": "보상·손실이 NaN", "확인": "6절 점검 표 'NaN/무한대'", "대처": "학습률(train.ppo.lr)을 낮춘 새 spec으로 다시 학습한다. 같은 이름 재개로는 고쳐지지 않는다."},
    {"증상": "처리량 급락", "확인": "감시 표 '결정/초', 점검 표 '처리량 급락'", "대처": "다른 프로젝트 학습·작업자 수를 확인한다(1절 표). 동시 실행 수(MAX_PARALLEL)를 줄인다."},
    {"증상": "메모리 증가", "확인": "감시 표 '메모리(MB)', 점검 표 '메모리 증가', 1절 커밋 여유", "대처": "커밋 한도에 가까우면 그 학습을 중단(7절)하고 learn.env_cache_size를 줄인 새 spec으로 다시 한다."},
    {"증상": "로그 정지", "확인": "점검 표 '로그 정지', 표준 출력 꼬리", "대처": "프로세스가 살아 있는데 로그가 멈추면 표준 출력 끝에서 오류를 보고, 필요하면 중단 후 재개한다."},
    {"증상": "상태 '실패'", "확인": "점검 표 '실행 실패', status.json의 error", "대처": "오류 메시지대로 spec을 고친다. 고친 spec은 새 해시이므로 새 실행이 된다."},
    {"증상": "상태 '중단(비정상 종료)'", "확인": "7절 재개 표", "대처": "state.pt가 있으면 RUN_RESUME=True로 재개한다(--break-stale-lock)."},
]

__all__ = ["Arm", "load_arms", "resolve_arm_source", "runner_of", "core_spec", "learn_sha8", "run_name_for", "budget_info", "effective_budget", "plan",
           "plan_rows", "fairness_rows", "PlanItem", "preflight", "Preflight", "query_gpu", "classify_gpu_apps",
           "commit_status", "start_runs", "start_check", "runner_command", "launch_detached", "stop_process",
           "pid_alive", "JsonlTail", "tail_lines", "RunView", "views_from_plan", "watch_rows", "curves_figure",
           "health_findings", "watch_loop", "stop_run", "resume_rows", "resume_run", "model_card", "card_markdown",
           "write_cards", "bench_command", "run_bench", "bench_path", "learn_out_root", "running_count",
           "launch_records", "estimate_seconds", "fmt_duration", "FAILURE_CHECKLIST", "LINK_NOTICE",
           "require_preflight", "train_commit_estimate", "item_commit_gb", "process_commit_gb",
           "REAL_SCALE_TRAIN_COMMIT_GB", "SMALL_TRAIN_COMMIT_GB", "EVAL_RUNNER_COMMIT_GB", "COMMIT_RESERVE_GB",
           "GPU_FOREIGN_MB_LIMIT", "OWN_TRAIN_GPU_MIB", "PREFLIGHT_MAX_AGE_S"]
