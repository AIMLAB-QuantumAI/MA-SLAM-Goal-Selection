"""TASK-188 campaign: run the communication-stress jobs of scripts/comm_stress_eval.py in parallel.

* At most ``--workers`` evaluation processes at once (each capped at 2 threads, BELOW_NORMAL priority).
* QuantumSelective (TNNLS) work has priority: every ``--interval`` seconds the associated-CPU check of
  scripts/cpu_gate.py runs (working-directory / command-line association only, as scripts/cpu_yield.py);
  while it reports work, running workers are suspended and nothing new starts. Two idle checks in a row
  resume them. Evaluation is greedy (or deterministic heuristic) CPU inference over fixed seeds, so a
  pause changes wall time only.
* A job whose identity.json is COMPLETE and has stress.json is skipped (restart-safe); an incomplete
  output directory is moved aside, never reused.

Job order is fixed in the TASK-188 protocol: the heuristic-with-rules control at the nominal level, then
P, R1, R1AB at every stressed level, then B0 (slowest) last.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import cpu_gate  # noqa: E402

PY = sys.executable
SEEDS = (7, 13, 29)
STRESSED = ("rate1e4", "rate1e5", "loss30")


def now():
    return datetime.now(timezone.utc).isoformat()


def jobs(jobset: str = "main"):
    if jobset == "a4":   # TASK-188 section 8 (fixed 01:55 KST before any A4 result)
        return [(lv, "A4", s) for lv in ("loss30", "nominal", "rate1e4", "rate1e5") for s in SEEDS]
    out = [("nominal", "R1AB", s) for s in SEEDS]
    for cond in ("P", "R1", "R1AB", "B0"):
        for level in STRESSED:
            for s in SEEDS:
                out.append((level, cond, s))
    return out


def out_dir(root: Path, job) -> Path:
    level, cond, s = job
    return root / level / f"trainseed_{s}" / cond


def done(root: Path, job) -> bool:
    d = out_dir(root, job)
    ident = d / "identity.json"
    if not ident.is_file() or not (d / "stress.json").is_file():
        return False
    return json.loads(ident.read_text(encoding="utf-8")).get("status") == "COMPLETE"


def tnnls_busy(sample: float) -> list[str]:
    return [r for r in cpu_gate.busy_reasons(sample_seconds=sample) if "mentions" in r or "working directory" in r]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--interval", type=float, default=30.0)
    ap.add_argument("--sample", type=float, default=5.0)
    ap.add_argument("--jobset", choices=["main", "a4"], default="main")
    args = ap.parse_args()
    root = Path(args.root)
    root.mkdir(parents=True, exist_ok=True)
    state_path = root / "campaign_state.json"
    logs = root / "logs"
    logs.mkdir(exist_ok=True)
    state = {"started_at": now(), "pid": os.getpid(), "events": [], "jobs": {}}

    def save():
        tmp = state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, state_path)

    pending = [j for j in jobs(args.jobset) if not done(root, j)]
    running: dict[tuple, subprocess.Popen] = {}
    paused = False
    idle = 0
    pause_t0 = None
    state["total_paused_seconds"] = 0
    save()
    while pending or running:
        for job, proc in list(running.items()):
            code = proc.poll()
            if code is not None:
                key = "/".join(map(str, job))
                state["jobs"][key].update(exit_code=code, finished_at=now(), complete=done(root, job))
                running.pop(job)
                save()
        reasons = tnnls_busy(args.sample)
        if reasons and not paused and running:
            for proc in running.values():
                try:
                    psutil.Process(proc.pid).suspend()
                except psutil.Error:
                    pass
            paused, idle, pause_t0 = True, 0, time.time()
            state["events"].append({"at": now(), "action": "suspend", "reason": reasons[0][:200]})
            save()
        elif paused:
            idle = 0 if reasons else idle + 1
            if idle >= 2:
                for proc in running.values():
                    try:
                        psutil.Process(proc.pid).resume()
                    except psutil.Error:
                        pass
                secs = round(time.time() - pause_t0)
                state["total_paused_seconds"] += secs
                state["events"].append({"at": now(), "action": "resume", "paused_seconds": secs})
                paused = False
                save()
        if not paused and not reasons:
            while pending and len(running) < args.workers:
                job = pending.pop(0)
                d = out_dir(root, job)
                if d.exists():
                    aside = d.with_name(d.name + ".partial_" + time.strftime("%Y%m%d_%H%M%S"))
                    shutil.move(str(d), str(aside))
                level, cond, s = job
                key = "/".join(map(str, job))
                log = open(logs / f"{level}_{cond}_ts{s}.log", "w", encoding="utf-8")
                proc = subprocess.Popen([PY, "-u", str(ROOT / "scripts/comm_stress_eval.py"), "--level", level,
                                         "--condition", cond, "--training-seed", str(s), "--out-root", str(root)],
                                        cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT,
                                        creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
                running[job] = proc
                state["jobs"][key] = {"pid": proc.pid, "started_at": now()}
                save()
        state["heartbeat_at"] = now()
        state["paused"] = paused
        state["running"] = ["/".join(map(str, j)) for j in running]
        state["pending"] = len(pending)
        save()
        time.sleep(args.interval)
    state["finished_at"] = now()
    save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
