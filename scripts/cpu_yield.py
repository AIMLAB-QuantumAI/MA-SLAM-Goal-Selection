"""Pause the axis-E job while QuantumSelective (TNNLS) computation runs, resume when it stops.

scripts/cpu_gate.py only holds a step *before* it starts. TNNLS analyses start intermittently, so a
training seed (about 67 minutes) or a measurement (13-50 minutes) can still overlap one -- which
happened on 2026-11-12 when ``cc_a2_real_task_gain.py`` started at update 10 of seed 13. This
process closes that gap: every ``--interval`` seconds it checks for *associated* TNNLS CPU work
(cpu_gate's working-directory / command-line association, >= 25 % of a core) and

  * suspends our CPU-heavy process while it is present -- the trainer during training, the driver
    itself during measurement (the driver runs the evaluator in-process);
  * resumes it after ``--clear`` consecutive idle checks.

Why suspension is safe: same-seed training here is bit-reproducible (AUDIT-185 1.1, independently
re-checked), metrics.csv has no wall-clock column, and evaluation is greedy CPU inference over
fixed seeds. Pausing changes wall time only. The supervisor (which writes job_state heartbeats) is
never suspended, so a pause does not look like a stall.

Every pause and resume is written to ``runs/active_exploration/axis_e_yield.json`` so the watcher can
report "paused for TNNLS" instead of an overlap, and so the total paused time is on record. Exits
when the driver is gone, resuming anything it suspended.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import cpu_gate  # noqa: E402

LEDGER = ROOT / "runs/active_exploration/axis_e_yield.json"
# Assembled at runtime so this process's own command line never matches (a lesson from earlier checks).
DRIVER = "run_" + "axis_e.py"
TRAINER = "axis_e_" + "trainer.py"


def _now():
    return datetime.now(timezone.utc).isoformat()


def _ours():
    """(driver, trainer) psutil processes, either may be None. Only python.exe, never shells."""
    driver = trainer = None
    me = os.getpid()
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        if p.pid == me or "python" not in (p.info.get("name") or "").lower():
            continue
        cmd = " ".join(p.info.get("cmdline") or [])
        if DRIVER in cmd and "--smoke" not in cmd:
            driver = p
        elif TRAINER in cmd and "--trainer" in cmd:
            trainer = p
    return driver, trainer


def _tnnls(sample: float) -> list[str]:
    return [r for r in cpu_gate.busy_reasons(sample_seconds=sample)
            if "mentions" in r or "working directory" in r]


def _save(ledger: dict):
    tmp = LEDGER.with_suffix(".tmp")
    tmp.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")
    for i in range(9):
        try:
            os.replace(tmp, LEDGER)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (5, 32, 33) or i == 8:
                raise
            time.sleep(min(0.05 * 2 ** i, 1.0))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=30.0)
    ap.add_argument("--sample", type=float, default=10.0)
    ap.add_argument("--clear", type=int, default=2, help="idle checks in a row before resuming")
    args = ap.parse_args()

    ledger = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.is_file() else {"events": []}
    ledger.update(yield_pid=os.getpid(), started_at=ledger.get("started_at") or _now(), paused=False)
    _save(ledger)
    paused: dict[int, str] = {}   # pid -> role
    idle_streak = 0
    pause_started = None
    try:
        while True:
            driver, trainer = _ours()
            if driver is None:
                break
            # Training: the trainer does the work. Measurement: the driver evaluates in-process.
            target, role = (trainer, "trainer") if trainer is not None else (driver, "driver")
            reasons = _tnnls(args.sample)
            if reasons and not paused:
                # Never suspend the driver while it supervises a trainer: it writes the heartbeats.
                try:
                    target.suspend()
                    paused[target.pid] = role
                    pause_started = time.time()
                    ledger["events"].append({"at": _now(), "action": "suspend", "role": role, "pid": target.pid,
                                             "reason": reasons[0][:200]})
                    ledger["paused"] = True
                    _save(ledger)
                    print(f"[{_now()}] suspended {role} {target.pid}: {reasons[0][:120]}", flush=True)
                except psutil.Error as exc:
                    print(f"[{_now()}] could not suspend {role}: {exc}", flush=True)
                idle_streak = 0
            elif paused:
                idle_streak = 0 if reasons else idle_streak + 1
                if idle_streak >= args.clear:
                    for pid, r in list(paused.items()):
                        try:
                            psutil.Process(pid).resume()
                        except psutil.Error:
                            pass
                        paused.pop(pid)
                    seconds = time.time() - pause_started
                    ledger["events"].append({"at": _now(), "action": "resume", "paused_seconds": round(seconds)})
                    ledger["paused"] = False
                    ledger["total_paused_seconds"] = ledger.get("total_paused_seconds", 0) + round(seconds)
                    _save(ledger)
                    print(f"[{_now()}] resumed after {seconds / 60:.1f} min", flush=True)
                    idle_streak = 0
            time.sleep(args.interval)
    finally:
        for pid in list(paused):
            try:
                psutil.Process(pid).resume()
            except psutil.Error:
                pass
        ledger.update(paused=False, finished_at=_now())
        _save(ledger)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
