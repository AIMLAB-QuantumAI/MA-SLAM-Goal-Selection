"""Helpers shared by the notebooks: stream a subprocess into the cell output and tee it to a log file.

The training scripts run as subprocesses (``python -u``) instead of being imported, so the notebooks do not
change how ``train.py`` logs. Its own ``runs/<run>_<ts>/`` and ``logs/`` files are still written; the tee copy
under ``runs/active_exploration/notebook_logs/`` is the notebook-side record of the same stdout/stderr stream.
"""
from __future__ import annotations

import json
import math
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(os.environ.get("MASLAM_ROOT", Path(__file__).resolve().parents[1]))
LOG_DIR = Path(os.environ.get("MASLAM_NOTEBOOK_LOG_DIR", PROJECT_ROOT / "runs" / "active_exploration" / "notebook_logs"))
PYTHON = sys.executable

_NATIVE_CRASH_CODES = {0xC0000005, -1073741819}

# When this kernel first imported this helper (cell 1 of a notebook). Python keeps every imported module in memory, so
# editing a project file afterwards changes nothing in a running kernel until it is restarted.
_LOADED_AT = time.time()


def stale_modules() -> list[str]:
    """Names of project modules (under ``PROJECT_ROOT``, not the virtual environment) whose source file was modified
    after this kernel started, i.e. the kernel still runs the old code of them."""
    stale = []
    for name, module in list(sys.modules.items()):
        file = getattr(module, "__file__", None)
        if not file:
            continue
        try:
            path = Path(file).resolve()
            if PROJECT_ROOT.resolve() not in path.parents or ".venvs" in path.parts or "site-packages" in path.parts:
                continue
            if path.stat().st_mtime > _LOADED_AT:
                stale.append(name)
        except OSError:
            continue
    return sorted(stale)


def warn_if_stale() -> bool:
    """Print a warning and return True when the kernel runs outdated project code (restart the kernel to fix it)."""
    names = stale_modules()
    if names:
        print(f"! 이 커널이 코드를 불러온 뒤 파일이 바뀌었습니다: {', '.join(names[:6])}{' ...' if len(names) > 6 else ''}")
        print("  셀을 다시 실행해도 옛 코드로 돌아갑니다. 커널을 다시 시작(Restart)한 뒤 위에서부터 실행하세요.")
    return bool(names)


def _pump(pipe, lines: "queue.Queue[str | None]") -> None:
    for line in iter(pipe.readline, ""):
        lines.put(line)
    lines.put(None)


def run_streaming(cmd, name, cwd=None, env=None, live_plot=None, plot_every=20.0, dry_run=False):
    """Run ``cmd``, print its output live in the cell and tee it to ``LOG_DIR/<name>_<timestamp>.log``.

    ``live_plot`` is an optional zero-argument callable (see :func:`make_metrics_plot`) invoked every
    ``plot_every`` seconds and once more at the end. Interrupting the cell terminates the child process.
    Returns the exit code, or ``None`` for a dry run.
    """
    cmd = [str(c) for c in cmd]
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{name}_{datetime.now():%Y%m%d_%H%M%S}.log"
    print("$", " ".join(cmd))
    print("log:", log_path)
    if dry_run:
        print("(dry run - not started)")
        return None

    child_env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", **(env or {})}
    proc = subprocess.Popen(
        cmd, cwd=str(cwd or PROJECT_ROOT), env=child_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1,
    )
    lines: "queue.Queue[str | None]" = queue.Queue()
    threading.Thread(target=_pump, args=(proc.stdout, lines), daemon=True).start()

    last_plot = 0.0
    with open(log_path, "w", encoding="utf-8") as log:
        try:
            while True:
                try:
                    line = lines.get(timeout=1.0)
                except queue.Empty:
                    line = ""
                if line is None:
                    break
                if line:
                    print(line, end="", flush=True)
                    log.write(line)
                    log.flush()
                if live_plot is not None and time.time() - last_plot >= plot_every:
                    live_plot()
                    last_plot = time.time()
        except KeyboardInterrupt:
            print("\n[interrupted] terminating the child process ...")
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()

    rc = proc.wait()
    if live_plot is not None:
        live_plot()
    print(f"[exit {rc}]")
    if rc in _NATIVE_CRASH_CODES:
        print("native crash (0xC0000005). On this machine setting CUDA_VISIBLE_DEVICES=-1 causes it; keep the GPU "
              "visible and use the script's own CPU switch (e.g. --no-cuda) instead.")
    return rc


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    for text in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(text))
        except json.JSONDecodeError:
            pass  # the writer may be mid-line
    return rows


def _series(rows: list[dict], key: str) -> tuple[list[float], list[float]]:
    xs, ys = [], []
    for r in rows:
        try:
            x, y = float(r["update"]), float(r[key])
        except (KeyError, TypeError, ValueError):
            continue  # missing values are written as ""
        if not (math.isnan(x) or math.isnan(y)):
            xs.append(x)
            ys.append(y)
    return xs, ys


def make_metrics_plot(started_at: float | None = None, smooth: int = 7):
    """Return a callable that redraws coverage/reward of the newest ``runs/*/metrics.jsonl`` in place.

    Only run directories modified after ``started_at`` (default: 2 s ago) are considered, so an older run is
    never plotted by mistake. Train points are smoothed with a moving average; eval points are drawn as markers.
    """
    started_at = time.time() - 2.0 if started_at is None else started_at
    state = {"handle": None}

    def update() -> None:
        try:
            import matplotlib.pyplot as plt
            import numpy as np
            from IPython.display import display
        except ImportError:
            return
        candidates = []
        for p in (PROJECT_ROOT / "runs").glob("*/metrics.jsonl"):
            try:
                if p.stat().st_mtime >= started_at:
                    candidates.append(p)
            except OSError:
                pass
        if not candidates:
            return
        rows = _read_jsonl(max(candidates, key=lambda p: p.stat().st_mtime))
        train = [r for r in rows if r.get("mode") == "train"]
        evals = [r for r in rows if r.get("mode") == "eval"]
        if not train and not evals:
            return

        fig, axes = plt.subplots(1, 2, figsize=(11, 3.2))
        for ax, key in zip(axes, ("coverage", "reward")):
            tx, ty = _series(train, key)
            if ty:
                ax.plot(tx, ty, alpha=0.25, color="tab:blue")
                w = min(smooth, len(ty))
                if w > 1:
                    ax.plot(tx[w - 1:], np.convolve(ty, np.ones(w) / w, mode="valid"), color="tab:blue", label="train")
                else:
                    ax.plot(tx, ty, color="tab:blue", label="train")
            ex, ey = _series(evals, key)
            if ey:
                ax.plot(ex, ey, "o-", color="tab:orange", label="eval")
            ax.set_title(key)
            ax.set_xlabel("update")
            ax.grid(alpha=0.3)
            ax.legend(loc="best")
        fig.tight_layout()
        if state["handle"] is None:
            state["handle"] = display(fig, display_id=True)
        else:
            state["handle"].update(fig)
        plt.close(fig)

    return update


def start_training(settings, dry_run: bool = False, name: str = "train_2d_ippo"):
    """The one call a training-launch cell needs to make, so commenting out this single line skips training
    entirely without disturbing anything else in the notebook -- e.g. when a campaign/grid cell runs instead.
    Never leave two launch cells enabled at once: both would fight over the same fixed
    ``checkpoints/{best,last}_masked_ippo_frontier.pth`` path train.py always writes to.

    Returns ``(return_code, started_at)`` -- pass ``started_at`` to :func:`summarize_run` afterwards.
    """
    started = time.time()
    rc = run_streaming([PYTHON, "-u", "train.py", *settings.to_args()], name,
                        live_plot=make_metrics_plot(started), dry_run=dry_run)
    return rc, started


def start_detached(cmd, name: str, cwd=None, env=None, dry_run: bool = False) -> dict | None:
    """Launch ``cmd`` as a process independent of this kernel: output goes straight to
    ``LOG_DIR/<name>_<timestamp>.log`` (no pipe back to this process), so closing or restarting the kernel,
    interrupting a cell, or even this Python process crashing does not touch the child. It does **not** survive an
    actual machine reboot -- nothing short of a Windows service/scheduled task does, and this does not create one.

    Returns ``{"log_path": Path, "pid": int, "started_at": float}`` (or ``None`` for a dry run); pass the dict to
    :func:`watch_log` -- from this kernel or a fresh one after a restart, any time, as often as you like.
    """
    cmd = [str(c) for c in cmd]
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    started_at = time.time()
    log_path = LOG_DIR / f"{name}_{datetime.now():%Y%m%d_%H%M%S}.log"
    print("$", " ".join(cmd))
    print("log:", log_path, "(detached -- survives kernel restart/interrupt, not a machine reboot)")
    if dry_run:
        print("(dry run - not started)")
        return None

    child_env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", **(env or {})}
    log_file = open(log_path, "w", encoding="utf-8")
    popen_kwargs: dict = {}
    if sys.platform == "win32":
        # CREATE_NEW_PROCESS_GROUP: Ctrl+C in this console does not reach the child.
        # DETACHED_PROCESS: the child gets no console of its own and outlives this process.
        popen_kwargs["creationflags"] = 0x00000200 | 0x00000008
    else:
        popen_kwargs["start_new_session"] = True  # POSIX equivalent: new session, detached from this controlling tty
    proc = subprocess.Popen(
        cmd, cwd=str(cwd or PROJECT_ROOT), env=child_env, stdout=log_file, stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL, close_fds=True, **popen_kwargs,
    )
    log_file.close()  # the child already holds its own OS-level handle to the file; this process does not need it
    print(f"started pid={proc.pid}; this cell returned immediately, training keeps running if you close this kernel")
    return {"log_path": log_path, "pid": proc.pid, "started_at": started_at}


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        import ctypes
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        exit_code = ctypes.c_ulong()
        ctypes.windll.kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code))
        ctypes.windll.kernel32.CloseHandle(handle)
        STILL_ACTIVE = 259
        return exit_code.value == STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def watch_log(handle: dict, poll_s: float = 20.0, max_polls: int | None = None) -> None:
    """Follow a :func:`start_detached` run: print new log lines and redraw the coverage/reward plot every
    ``poll_s`` seconds (reuses :func:`make_metrics_plot`, which reads ``runs/*/metrics.jsonl`` directly -- not the
    log file -- so the curve is correct regardless of who started the run or how many times this cell is re-run).

    Interrupting this cell (Kernel > Interrupt, or the stop button) only stops *watching*; the detached process in
    ``handle`` is untouched and keeps training. Re-run this same cell (same ``handle``) any time, including after a
    full kernel restart, to resume watching -- it always re-reads the log and the run's metrics file from scratch.
    Stops on its own once the process has exited and prints its final status.
    """
    log_path: Path = handle["log_path"]
    pid: int = handle["pid"]
    started_at: float = handle["started_at"]
    live_plot = make_metrics_plot(started_at)
    seen = 0
    polls = 0
    try:
        while True:
            if log_path.exists():
                lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                for line in lines[seen:]:
                    print(line)
                seen = len(lines)
            live_plot()
            alive = _pid_alive(pid)
            if not alive:
                print(f"[pid {pid} has exited -- watch stopped on its own]")
                break
            polls += 1
            if max_polls is not None and polls >= max_polls:
                print(f"[stopped after {max_polls} polls; process pid={pid} is still running -- re-run to keep watching]")
                break
            time.sleep(poll_s)
    except KeyboardInterrupt:
        print(f"\n[stopped watching -- pid={pid} keeps running untouched; re-run this cell to resume watching]")


def backup_checkpoints(enabled: bool = True, dry_run: bool = False) -> Path | None:
    """Copy the existing ``checkpoints/*.pth`` to ``checkpoints/backups/<timestamp>/``.

    ``train.py`` saves under fixed names (``best_``/``last_masked_ippo_frontier.pth``), so a new run overwrites them.
    Returns the backup directory, or ``None`` when nothing was copied.
    """
    if not enabled:
        print("checkpoint backup: disabled")
        return None
    src = PROJECT_ROOT / "checkpoints"
    files = sorted(src.glob("*.pth")) if src.is_dir() else []
    if not files:
        print("checkpoint backup: no existing checkpoints to protect")
        return None
    dest = src / "backups" / datetime.now().strftime("%Y%m%d_%H%M%S")
    for f in files:
        print(f"checkpoint backup: {'would copy' if dry_run else 'copy'} {f.name} -> {dest.relative_to(PROJECT_ROOT)}/")
    if dry_run:
        return None
    dest.mkdir(parents=True)
    for f in files:
        shutil.copy2(f, dest / f.name)
    return dest


def resolve_checkpoint(spec: str, checkpoints_dir: Path | None = None) -> Path:
    """A checkpoint path from ``spec``: an explicit path, or the shorthand ``"best"``/``"last"``, which picks the
    most recently modified ``checkpoints/{best,last}_*.pth``. Mirrors ``visualize_episode.resolve_checkpoint`` --
    duplicated here (not imported) so this module stays torch-free (see :func:`preflight`'s docstring)."""
    checkpoints_dir = Path(checkpoints_dir) if checkpoints_dir is not None else PROJECT_ROOT / "checkpoints"
    if spec in ("best", "last"):
        matches = sorted(checkpoints_dir.glob(f"{spec}_*.pth"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not matches:
            raise FileNotFoundError(f"no {spec}_*.pth checkpoint under {checkpoints_dir}")
        return matches[0]
    return Path(spec)


def list_checkpoints(checkpoints_dir: Path | None = None) -> list[dict]:
    """Print the checkpoints under ``checkpoints/`` (top-level only, not ``backups/``) with size/mtime, tagging
    whichever one ``"best"``/``"last"`` would resolve to -- so a notebook's ``CHECKPOINT`` variable can be set by
    reading this list, either to one of those two shorthands or to an explicit file name. Returns the same rows as
    a list of dicts. File metadata only: no torch import in this kernel."""
    checkpoints_dir = Path(checkpoints_dir) if checkpoints_dir is not None else PROJECT_ROOT / "checkpoints"
    files = sorted(checkpoints_dir.glob("*.pth")) if checkpoints_dir.is_dir() else []
    if not files:
        print(f"체크포인트가 없습니다: {checkpoints_dir}")
        return []
    tags: dict[Path, list[str]] = {}
    for shorthand in ("best", "last"):
        try:
            tags.setdefault(resolve_checkpoint(shorthand, checkpoints_dir), []).append(shorthand)
        except FileNotFoundError:
            pass
    rows = []
    print(f"{'name':40s}  {'size':>12s}  mtime")
    for f in files:
        stat = f.stat()
        rows.append({"name": f.name, "path": f, "size": stat.st_size, "mtime": datetime.fromtimestamp(stat.st_mtime)})
        tag = f"  <- {'/'.join(tags[f])}" if f in tags else ""
        print(f"{f.name:40s}  {stat.st_size:>10,d} B  {datetime.fromtimestamp(stat.st_mtime):%Y-%m-%d %H:%M}{tag}")
    print('CHECKPOINT = "best" 또는 "last"로 지정하면 위에서 표시된 파일을 자동으로 고른다. 직접 경로도 그대로 쓸 수 있다.')
    return rows


def list_archived_models(model_dir: Path | None = None) -> list[dict]:
    """Print every run ``scripts/archive_run.py`` has archived under ``model/`` (label, agent/map config, seed,
    updates, git commit, when) by reading each archive's ``manifest.json``. Unlike ``checkpoints/best_*.pth``/
    ``last_*.pth`` (overwritten by the next run, see :func:`backup_checkpoints`), these directories are permanent
    -- pass one of their ``best_masked_ippo_frontier.pth`` paths as a notebook's ``CHECKPOINT`` to reload it.
    Returns the parsed manifests as a list of dicts."""
    model_dir = Path(model_dir) if model_dir is not None else PROJECT_ROOT / "model"
    manifests = sorted(model_dir.glob("*/manifest.json")) if model_dir.is_dir() else []
    if not manifests:
        print(f"보관된 모델이 없습니다: {model_dir} (scripts/archive_run.py로 만든다)")
        return []
    rows = []
    print(f"{'name (model/ = logs/ = outputs/ folder)':62s}  {'seed':>4s}  {'updates':>7s}  commit    archived_at")
    for path in manifests:  # folder names start with the training start time, so this is training order
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            print(f"  ! {path}: 읽기 실패 ({exc})")
            continue
        cfg = manifest.get("config", {})
        rows.append({**manifest, "dir": path.parent})
        print(f"{path.parent.name:62s}  {cfg.get('seed', '?'):>4}  {cfg.get('total_updates', '?'):>7}  "
              f"{manifest.get('git_commit', '?'):8s}  {manifest.get('archived_at', '?')}")
    print('노트북 02에서 MODEL_LABEL = "<위 name>"으로 지정하면 그 실행의 결과를 본다.')
    return rows


def preflight(train_script: str = "train.py") -> None:
    """Print what a training launch from this kernel would run on, without starting one.

    Interpreter and package versions, GPU load, torch/CUDA and the ``PPOConfig`` defaults (read in a subprocess, so
    the kernel itself never imports torch), and what already exists under ``checkpoints/``, ``runs/`` and ``logs/``.
    """
    import importlib.metadata as md

    print(f"python : {sys.version.split()[0]}  {sys.executable}")
    missing = []
    for pkg in ("numpy", "torch", "gymnasium", "matplotlib", "pillow", "numba"):
        try:
            version = md.version(pkg)
        except md.PackageNotFoundError:
            version = "MISSING"
            missing.append(pkg)
        print(f"  {pkg:11s}{version}")
    if missing:
        print(f"  ! missing in this kernel: {', '.join(missing)}. Select a kernel that has them (conda env_2dsimul, or the project .venvs).")

    try:
        line = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=15,
        ).stdout.strip().splitlines()[0]
        name, used, total = [x.strip() for x in line.split(",")]
        free = int(total) - int(used)
        print(f"gpu    : {name}  used {used}/{total} MiB (free {free} MiB)")
        if free < 4096:
            print("  ! the GPU is mostly taken by other jobs; consider NO_CUDA = True")
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        print("gpu    : nvidia-smi unavailable")

    probe = ("import dataclasses, json, torch; from train import PPOConfig; "
             "print(json.dumps({'torch': torch.__version__, 'cuda': torch.cuda.is_available(), "
             "'cfg': dataclasses.asdict(PPOConfig())}))")
    r = None
    try:
        r = subprocess.run([PYTHON, "-B", "-c", probe], cwd=str(PROJECT_ROOT), capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=180)
        info = json.loads(r.stdout.strip().splitlines()[-1])
    except (subprocess.SubprocessError, ValueError, IndexError):
        print("import check: FAILED")
        if r is not None:
            print(r.stderr[-600:])
    else:
        print(f"torch  : {info['torch']}  cuda_available={info['cuda']}   ({train_script} imports cleanly)")
        cfg = info["cfg"]
        keys = ("total_updates", "rollout_steps", "eval_interval", "num_eval_episodes", "seed", "num_agents",
                "map_width", "map_height", "max_episode_steps", "spawn_mode", "cuda")
        print("defaults (PPOConfig): " + ", ".join(f"{k}={cfg[k]}" for k in keys))
        if cfg["total_updates"] >= 10000:
            print(f"  ! the default total_updates is {cfg['total_updates']}; set TOTAL_UPDATES explicitly")

    print("existing artifacts:")
    ckpt = PROJECT_ROOT / "checkpoints"
    for f in sorted(ckpt.glob("*.pth")) if ckpt.is_dir() else []:
        print(f"  checkpoints/{f.name}  {f.stat().st_size:,} B  {datetime.fromtimestamp(f.stat().st_mtime):%Y-%m-%d %H:%M}")
    runs = [d for d in (PROJECT_ROOT / "runs").glob("*") if d.is_dir() and (d / "metrics.csv").exists()]
    logs = list((PROJECT_ROOT / "logs").glob("*/train.log"))
    print(f"  runs/: {len(runs)} run dirs with metrics, logs/: {len(logs)} run logs")


def summarize_run(started_at: float | None = None) -> None:
    """Print the outcome of the newest run started after ``started_at``: last train/eval rows, best eval, checkpoints."""
    started_at = 0.0 if started_at is None else started_at
    candidates = []
    for p in (PROJECT_ROOT / "runs").glob("*/metrics.jsonl"):
        try:
            if p.stat().st_mtime >= started_at:
                candidates.append(p)
        except OSError:
            pass
    if not candidates:
        print("no run found after the given start time")
        return
    path = max(candidates, key=lambda p: p.stat().st_mtime)
    rows = _read_jsonl(path)
    train = [r for r in rows if r.get("mode") == "train"]
    evals = [r for r in rows if r.get("mode") == "eval"]
    print(f"run dir : {path.parent.relative_to(PROJECT_ROOT)}  ({len(train)} train rows, {len(evals)} eval rows)")
    if train:
        last = train[-1]
        print(f"last train update {last.get('update')}: reward {last.get('reward')}, coverage {last.get('coverage')}, "
              f"invalid {last.get('invalid_goals')}, collisions {last.get('collisions')}")
    if evals:
        best = max(evals, key=lambda r: (_num(r.get("coverage")), _num(r.get("reward"))))
        print(f"best eval (update {best.get('update')}): coverage {best.get('coverage')}, reward {best.get('reward')}")
    for name in ("best_masked_ippo_frontier.pth", "last_masked_ippo_frontier.pth"):
        f = PROJECT_ROOT / "checkpoints" / name
        if f.exists():
            print(f"checkpoint {name}: {f.stat().st_size:,} B, {datetime.fromtimestamp(f.stat().st_mtime):%Y-%m-%d %H:%M}")


def _num(x) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return float("-inf")
