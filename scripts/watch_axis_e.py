"""Emit one line whenever the axis-E experiment changes state, including every failure mode.

Lessons carried over from scripts/watch_seed_expansion.py: silence must never stand in for
"still running". So besides progress this emits on

  * stage FAILED / training_failed / verify_failed, or a non-zero exit code;
  * the driver process (scripts/run_axis_e.py) disappearing while the experiment is unfinished;
  * a stale heartbeat -- the driver's state file during measurement, the run's job_state.json
    during training -- older than ``--stale-after`` seconds;
  * QuantumSelective (TNNLS) CPU work appearing while this experiment runs. The CPU gate only
    holds a step *before* it starts; once training or a measurement is under way an overlap can
    still happen, and the user asked to be told rather than to have it pass silently.

Prints a line only when something changes and exits once the experiment reaches DONE or FAILED.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
STATE_PATHS = {"study": ROOT / "runs/active_exploration/axis_e_state.json",
               "smoke": ROOT / "runs/active_exploration/axis_e_smoke_state.json"}


def _age(stamp):
    if not stamp:
        return None
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(stamp).astimezone(timezone.utc)).total_seconds()
    except ValueError:
        return None


def _driver_alive(pid) -> bool:
    try:
        p = psutil.Process(int(pid))
        return "run_axis_e.py" in " ".join(p.cmdline())
    except (psutil.Error, TypeError, ValueError):
        return False


def _tnnls_cpu() -> list[str]:
    """Associated (TNNLS) reasons only. Our own trainer is an unassociated busy python by design,
    so the gate's fallback reason would always fire here and is ignored."""
    from scripts import cpu_gate
    return [r for r in cpu_gate.busy_reasons(sample_seconds=10)
            if "mentions" in r or "working directory" in r]


def _eval_rows(out) -> int:
    try:
        return sum(1 for _ in (Path(out) / "results.jsonl").open(encoding="utf-8"))
    except OSError:
        return 0


def signature(path: Path, stale_after: float) -> tuple[str, bool]:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return (f"STATE-UNREADABLE: {exc}", False)
    stage = d.get("stage")
    parts, alarms = [f"stage={stage}"], []
    seeds = d.get("seeds") or {}
    for s in d.get("seed_list") or sorted(seeds, key=int):
        rec = seeds.get(str(s), {})
        piece = f"s{s}:{rec.get('stage', 'pending')}"
        if rec.get("stage") == "training" and rec.get("run"):
            try:
                job = json.loads((Path(rec["run"]) / "job_state.json").read_text(encoding="utf-8"))
                upd = ((job.get("progress") or {}).get("train") or {}).get("update")
                piece += f"(upd {int(upd)})" if upd is not None else ""
                age = _age(job.get("heartbeat_at"))
                if age is not None and age > stale_after:
                    alarms.append(f"s{s} training heartbeat stale {int(age // 60)}m")
                if job.get("state") in ("FAILED", "UNKNOWN"):
                    alarms.append(f"s{s} job_state {job.get('state')}")
            except (OSError, ValueError):
                pass
        for kind, m in (rec.get("measuring") or {}).items():
            if not m.get("finished_at"):
                piece += f"[{kind} {_eval_rows(m.get('out'))}/15]"
        if rec.get("stage") in ("training_failed", "verify_failed"):
            alarms.append(f"s{s} {rec.get('stage')}: {rec.get('verify_problems') or rec.get('training_exit_code')}")
        parts.append(piece)
    gate = d.get("gate") or {}
    if gate.get("message", "").startswith("[cpu_gate"):
        parts.append("gate=HELD")
        held = _age(gate.get("held_since"))
        # The gate waits without a limit; an unrelated busy python would otherwise stall the whole
        # experiment silently (AUDIT-185 1.7). Report it once it has held for an hour.
        if held is not None and held > 3600:
            alarms.append(f"CPU gate holding {int(held // 60)}m at {gate.get('label')}: {gate.get('message')[:140]}")
    finished = stage in ("DONE", "FAILED")
    if stage == "FAILED":
        alarms.append(f"FAILED: {d.get('error')}")
    if stage == "DONE":
        parts.append(f"verdict={d.get('verdict')} improved={d.get('improved_seeds')}")
    if not finished:
        if not _driver_alive(d.get("pid")):
            alarms.append("DRIVER GONE -- experiment unfinished with no run_axis_e.py process")
        age = _age(d.get("heartbeat_at"))
        measuring = stage == "measuring"
        if measuring and age is not None and age > 3 * 3600:
            alarms.append(f"driver state untouched for {int(age // 60)}m during measurement")
        # Overlap only means something while one of our steps is executing. While the driver waits at
        # the CPU gate it is the gate doing its job, not an overlap.
        executing = (not gate.get("message", "").startswith("[cpu_gate")) and gate.get("message") != "checking" and (
            any(r.get("stage") == "training" for r in seeds.values())
            or any(not m.get("finished_at") for r in seeds.values() for m in (r.get("measuring") or {}).values()))
        # scripts/cpu_yield.py suspends our CPU-heavy process while TNNLS computes; a pause is the intended
        # outcome, not an overlap. Its absence while we execute is itself worth an alarm.
        ledger = {}
        try:
            ledger = json.loads((ROOT / "runs/active_exploration/axis_e_yield.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        if ledger.get("paused"):
            parts.append("PAUSED-for-TNNLS")
        if ledger.get("total_paused_seconds"):
            parts.append(f"paused_total={int(ledger['total_paused_seconds'] // 60)}m")
        if executing and not ledger.get("paused"):
            tnnls = _tnnls_cpu()
            if tnnls:
                alarms.append("TNNLS CPU WORK OVERLAPPING: " + " | ".join(tnnls[:2]))
        yield_alive = False
        try:
            yield_alive = "cpu_yield.py" in " ".join(psutil.Process(int(ledger.get("yield_pid"))).cmdline())
        except (psutil.Error, TypeError, ValueError):
            pass
        if not yield_alive:
            alarms.append("cpu_yield not running -- mid-step TNNLS overlap is no longer prevented")
    line = " ".join(parts)
    if alarms:
        line += "  ||  ALARM: " + "; ".join(alarms)
    return line, finished


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=sorted(STATE_PATHS), default="study")
    ap.add_argument("--interval", type=float, default=300.0)
    ap.add_argument("--stale-after", type=float, default=900.0)
    args = ap.parse_args()
    import sys
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    path = STATE_PATHS[args.mode]
    previous = None
    while True:
        line, finished = signature(path, args.stale_after)
        # Progress counters (update number, measured episodes) change constantly; strip only those so
        # the line is emitted when a stage, a verdict or an alarm changes -- not every poll.
        # TNNLS pauses toggle every few minutes; they are shown in each emitted line but do not by
        # themselves trigger one (only stage changes and alarms do).
        coarse = re.sub(r"\(upd [^)]*\)|\[[^\]]*\d+/15\]| PAUSED-for-TNNLS| paused_total=\d+m", "", line)
        if coarse != previous:
            print(line, flush=True)
            previous = coarse
        if finished:
            print("watch ending", flush=True)
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
