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
