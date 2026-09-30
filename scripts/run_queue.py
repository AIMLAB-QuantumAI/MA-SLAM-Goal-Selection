"""Unattended training queue: runs train.py configurations one after another and archives every finished run into
``model/`` so it can be analyzed, visualized and replayed later from ``notebooks/02_analyze_visualize.ipynb``.

Each entry goes through ``run_campaign.run_one`` (checkpoint backup -> train.py -> immutable
``checkpoints/campaign/<run>_<hash>/`` copy) and then ``archive_run.archive_run`` (``model/<name>/`` with the
checkpoints, config.json and a manifest pointing at ``runs/<run>_<ts>/`` and ``logs/<name>/train.log``; ``<name>`` is
the run's shared ``run_naming`` name, ``<YYYYMMDD>_<HHMMSS>_<W>x<H>_<N>agents_<run>``). The run's full stdout, captured
in the queue folder while it trains, is then moved to ``logs/<name>/stdout.log``. The archive is copied from the
immutable ``checkpoints/campaign/`` copy, never from the live ``checkpoints/`` alias. On top of that, for runs nobody
is watching:

- the queue file is re-read before every run, so pending entries can be added, removed or reordered while it runs;
- an entry whose run name already has an archive under ``model/`` (any commit) is skipped, so a restarted queue
  never retrains a finished run; one that was trained and protected but not archived is archived without retraining;
- a failed run is retried once after ``--retry-wait-s``, then recorded as failed, and the queue moves on;
- before the first run it waits until no process whose command line matches ``--wait-for-exit`` is alive and no
  ``--wait-for-absent`` path exists, for ``--settle-checks`` consecutive checks (another project's training queue
  must finish first -- it is never run in parallel with this one);
- before each run it waits until the GPU has ``--min-free-gpu-mib`` free (another job may share the GPU);
- creating ``<out-dir>/STOP`` stops the queue before the next run (checked between runs and while waiting);
- Windows is kept awake while the queue runs.

The queue file has the same format as ``run_campaign.py --grid``: a JSON list of ``{"run_name": ..., <train.py
option without "--">: value, ...}`` objects.

    python scripts/run_queue.py --queue docs/large_scale/campaign_large64_queue.json --out-dir logs/<YYYYMMDD>_<HHMMSS>_queue_<name>
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
sys.dont_write_bytecode = True

import archive_run  # noqa: E402
import run_campaign  # noqa: E402

RUNS_DIR = ROOT / "runs"
MODEL_DIR = ROOT / "model"
LOGS_DIR = ROOT / "logs"
CKPT_GLOB = "*_masked_ippo_frontier.pth"


def load_queue(path: Path) -> List[Dict[str, Any]]:
    entries = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError(f"{path}: expected a JSON list of run entries, got {type(entries).__name__}")
    names = []
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict) or not entry.get("run_name"):
            raise ValueError(f"{path}: entry {i} has no run_name")
        names.append(entry["run_name"])
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ValueError(f"{path}: duplicate run_name(s) {duplicates}")
    return entries


def is_archived(run_name: str, model_dir: Path = MODEL_DIR) -> bool:
    """Some ``model/*/manifest.json`` belongs to this run name (its config's ``run_name`` or its label), whatever
    the folder is called or the commit was -- matched exactly, so ``large64_C0`` is not satisfied by ``large64_C0_mesh``."""
    for manifest_path in Path(model_dir).glob("*/manifest.json"):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if run_name in ((manifest.get("config") or {}).get("run_name"), manifest.get("label")):
            return True
    return False


def next_pending(entries: Iterable[Dict[str, Any]], finished: Iterable[str],
                 model_dir: Path = MODEL_DIR) -> Optional[Dict[str, Any]]:
    """First entry neither handled in this queue session (``finished``: archived or failed) nor archived earlier."""
    finished = set(finished)
    for entry in entries:
        if entry["run_name"] not in finished and not is_archived(entry["run_name"], model_dir):
            return entry
    return None


def find_run_dir(run_name: str, since: float = 0.0, runs_dir: Path = RUNS_DIR) -> Path:
    """Newest ``runs/<run_name>_<YYYYMMDD>_<HHMMSS>/`` (exact name match) whose config.json is no older than ``since``."""
    pattern = re.compile(rf"^{re.escape(run_name)}_\d{{8}}_\d{{6}}$")
    candidates = [p.parent for p in Path(runs_dir).glob("*/config.json")
                  if pattern.match(p.parent.name) and p.stat().st_mtime >= since - 1.0]
    if not candidates:
        raise FileNotFoundError(f"no {runs_dir}/{run_name}_<timestamp>/config.json written after the run started")
    return max(candidates, key=lambda p: (p / "config.json").stat().st_mtime)


def parse_nvidia_smi(text: str) -> Optional[int]:
    """Free MiB on the first GPU from ``nvidia-smi --query-gpu=memory.total,memory.used --format=csv,noheader,nounits``."""
    for line in text.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2:
            try:
                return int(float(parts[0])) - int(float(parts[1]))
            except ValueError:
                return None
    return None


def gpu_free_mib() -> Optional[int]:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=30, check=True).stdout
    except (FileNotFoundError, subprocess.SubprocessError):
        return None
    return parse_nvidia_smi(out)


def cmdline_matches(argv: List[str], patterns: List[str], exclude_substring: str = "run_queue.py") -> bool:
    """A pattern must appear in a single argument token that has no whitespace -- an executable or script path such
    as ``logs/gate_a_260928/.../run_gate_a_queue_260928.sh`` -- not merely somewhere inside a ``-c "..."`` command
    string (a shell loop that only *watches* the other job's log mentions its path too, and must not block us).
    Command lines mentioning ``exclude_substring`` are this runner or its launcher, which carry the patterns as
    their own arguments."""
    if any(exclude_substring in token for token in argv):
        return False
    return any(p in token for token in argv if not any(c.isspace() for c in token) for p in patterns)


def matching_processes(patterns: List[str], exclude_substring: str = "run_queue.py") -> List[str]:
    """``"<pid> <command line>"`` of every other live process whose command line matches (:func:`cmdline_matches`)."""
    import psutil

    me = psutil.Process().pid
    found = []
    for proc in psutil.process_iter(["pid", "cmdline"]):
        try:
            argv = list(proc.info["cmdline"] or [])
        except (psutil.Error, TypeError):
            continue
        if proc.info["pid"] != me and argv and cmdline_matches(argv, patterns, exclude_substring):
            found.append(f"{proc.info['pid']} {' '.join(argv)[:160]}")
    return found


def prevent_sleep() -> bool:
    """Keep Windows awake for as long as this process lives (released automatically when it exits)."""
    if sys.platform != "win32":
        return False
    import ctypes

    ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
    return bool(ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED))


class Queue:
    def __init__(self, queue_path: Path, out_dir: Path, model_dir: Path = MODEL_DIR, min_free_gpu_mib: int = 0,
                 poll_s: float = 300.0, retry_wait_s: float = 600.0,
                 wait_for_exit: Optional[List[str]] = None, wait_for_absent: Optional[List[Path]] = None,
                 settle_checks: int = 2,
                 campaign_dir: Path = run_campaign.CAMPAIGN_DIR, runs_dir: Path = RUNS_DIR, logs_dir: Path = LOGS_DIR,
                 run_one: Callable[..., Optional[Dict[str, Any]]] = run_campaign.run_one,
                 archive: Callable[..., Dict[str, Any]] = archive_run.archive_run,
                 git_hash: Callable[[], str] = run_campaign.git_short_hash,
                 free_mib: Callable[[], Optional[int]] = gpu_free_mib,
                 processes: Callable[[List[str]], List[str]] = matching_processes,
                 sleep: Callable[[float], None] = time.sleep):
        self.queue_path = Path(queue_path)
        self.out_dir = Path(out_dir)
        self.model_dir = Path(model_dir)
        self.campaign_dir = Path(campaign_dir)
        self.runs_dir = Path(runs_dir)
        self.logs_dir = Path(logs_dir)
        self.min_free_gpu_mib = min_free_gpu_mib
        self.poll_s = poll_s
        self.retry_wait_s = retry_wait_s
        self.wait_for_exit = list(wait_for_exit or [])
        self.wait_for_absent = [Path(p) for p in (wait_for_absent or [])]
        self.settle_checks = max(1, settle_checks)
        self._run_one, self._archive, self._git_hash = run_one, archive, git_hash
        self._free_mib, self._processes, self._sleep = free_mib, processes, sleep
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = self.out_dir / "queue.log"
        self.manifest_path = self.out_dir / "queue_manifest.jsonl"
        self.stop_path = self.out_dir / "STOP"

    def log(self, message: str) -> None:
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}"
        print(line, flush=True)
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def record(self, entry: Dict[str, Any]) -> None:
        with self.manifest_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def stop_requested(self) -> bool:
        return self.stop_path.exists()

    def wait_for_other_jobs(self) -> bool:
        """True once no ``wait_for_exit`` process and no ``wait_for_absent`` path has been seen for ``settle_checks``
        consecutive checks; False if STOP appears while waiting."""
        if not self.wait_for_exit and not self.wait_for_absent:
            return True
        clear = 0
        while True:
            if self.stop_requested():
                return False
            blockers = (self._processes(self.wait_for_exit) if self.wait_for_exit else []) + \
                       [f"path {p}" for p in self.wait_for_absent if p.exists()]
            if blockers:
                clear = 0
                self.log(f"waiting for other jobs to finish ({len(blockers)} blocker(s), checking again in "
                         f"{self.poll_s:.0f}s): " + " | ".join(blockers[:3]))
            else:
                clear += 1
                if clear >= self.settle_checks:
                    return True
                self.log(f"other jobs look finished ({clear}/{self.settle_checks} clear checks)")
            self._sleep(self.poll_s)

    def wait_for_gpu(self) -> bool:
        """True once enough GPU memory is free; False if STOP appears while waiting."""
        if self.min_free_gpu_mib <= 0:
            return True
        while True:
            if self.stop_requested():
                return False
            free = self._free_mib()
            if free is None:
                self.log("nvidia-smi unavailable -- not waiting for GPU memory")
                return True
            if free >= self.min_free_gpu_mib:
                return True
            self.log(f"waiting for GPU memory: {free} MiB free < {self.min_free_gpu_mib} MiB needed "
                     f"(checking again in {self.poll_s:.0f}s)")
            self._sleep(self.poll_s)

    def run_entry(self, entry: Dict[str, Any]) -> Dict[str, Any]:
        name = entry["run_name"]
        overrides = {k: v for k, v in entry.items() if k != "run_name"}
        git_hash = self._git_hash()
        protected_dir = self.campaign_dir / f"{name}_{git_hash}"
        t0 = time.time()
        if any(protected_dir.glob(CKPT_GLOB)):
            # trained and protected by an earlier attempt/session, archiving never finished: do not retrain
            self.log(f"{name}: already protected at {protected_dir} -- archiving without retraining")
            run_dir = find_run_dir(name, 0.0, self.runs_dir)
        else:
            result = self._run_one(name, overrides, self.out_dir)
            run_dir = find_run_dir(name, t0, self.runs_dir)
            # run_one names the protected folder with the commit at the END of training; if HEAD moved during the run
            # (e.g. a documentation commit), the folder computed above from the start-time hash does not exist
            if isinstance(result, dict) and result.get("immutable_dir"):
                protected_dir = Path(result["immutable_dir"])
                git_hash = str(result.get("git_commit") or git_hash)
        manifest = self._archive(run_dir, label=name, model_dir=self.model_dir, checkpoints_dir=protected_dir)
        # run_one captured the run's full stdout in the queue folder; keep it with the run's train.log instead
        stdout_src, stdout_dst = self.out_dir / f"{name}.log", self.logs_dir / manifest["name"] / "stdout.log"
        if stdout_src.exists() and not stdout_dst.exists():
            stdout_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(stdout_src), str(stdout_dst))
        return {
            "run_name": name, "status": "archived", "git_commit": git_hash, "overrides": overrides,
            "name": manifest["name"], "run_dir": archive_run._rel_or_abs(run_dir), "log": manifest.get("source_log"),
            "stdout_log": archive_run._rel_or_abs(stdout_dst) if stdout_dst.exists() else None,
            "model_dir": archive_run._rel_or_abs(self.model_dir / manifest["name"]),
            "protected_dir": archive_run._rel_or_abs(protected_dir), "elapsed_s": round(time.time() - t0, 1),
            "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        }

    def run(self) -> List[str]:
        self.log(f"queue start: {self.queue_path} (commit {self._git_hash()}, model dir {self.model_dir})")
        finished: List[str] = []
        while True:
            if self.stop_requested():
                self.log(f"STOP file found ({self.stop_path}) -- stopping before the next run")
                break
            entry = next_pending(load_queue(self.queue_path), finished, self.model_dir)
            if entry is None:
                self.log("queue empty -- every entry is archived or failed")
                break
            name = entry["run_name"]
            if not self.wait_for_other_jobs() or not self.wait_for_gpu():
                self.log(f"STOP file found while waiting -- {name} not started")
                break
            for attempt in (1, 2):
                self.log(f"start {name} (attempt {attempt}/2)")
                try:
                    result = self.run_entry(entry)
                except Exception as exc:  # one bad run must not take the rest of an unattended queue down with it
                    self.log(f"FAILED {name} (attempt {attempt}/2): {exc!r}\n{traceback.format_exc()}")
                    if attempt == 1 and not self.stop_requested():
                        self._sleep(self.retry_wait_s)
                        if self.wait_for_other_jobs() and self.wait_for_gpu():
                            continue
                    self.record({"run_name": name, "status": "failed", "git_commit": self._git_hash(),
                                 "error": repr(exc), "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S")})
                    break
                self.record(result)
                self.log(f"done {name}: {result['model_dir']} ({result['elapsed_s']:.0f}s)")
                break
            finished.append(name)
        return finished


def main(argv: Optional[List[str]] = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--queue", required=True, help="JSON list of {run_name, ...train.py overrides} entries")
    parser.add_argument("--out-dir", default="logs/campaign_queue",
                        help="queue.log, queue_manifest.jsonl, per-run stdout logs and the STOP file live here")
    parser.add_argument("--model-dir", default=str(MODEL_DIR), help="where finished runs are archived (default model/)")
    parser.add_argument("--min-free-gpu-mib", type=int, default=0,
                        help="wait before each run until this much GPU memory is free (0 = do not wait)")
    parser.add_argument("--poll-s", type=float, default=300.0, help="seconds between GPU-memory checks")
    parser.add_argument("--retry-wait-s", type=float, default=600.0, help="seconds to wait before retrying a failed run")
    parser.add_argument("--wait-for-exit", action="append", default=[], metavar="SUBSTRING",
                        help="before each run, wait until no other process's command line contains this (repeatable)")
    parser.add_argument("--wait-for-absent", action="append", default=[], metavar="PATH",
                        help="before each run, wait until this path does not exist, e.g. another queue's lock (repeatable)")
    parser.add_argument("--settle-checks", type=int, default=2,
                        help="consecutive clear checks (--poll-s apart) required before starting (default 2)")
    args = parser.parse_args(argv)

    queue = Queue(Path(args.queue), Path(args.out_dir), Path(args.model_dir), args.min_free_gpu_mib, args.poll_s,
                  args.retry_wait_s, wait_for_exit=args.wait_for_exit,
                  wait_for_absent=[Path(p) for p in args.wait_for_absent], settle_checks=args.settle_checks)
    queue.log(f"sleep prevention: {'on' if prevent_sleep() else 'unavailable'}")
    queue.run()


if __name__ == "__main__":
    main()
