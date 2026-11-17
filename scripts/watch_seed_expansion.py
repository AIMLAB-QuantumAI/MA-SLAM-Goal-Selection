"""Emit one line whenever the seed-expansion campaign changes state, including failures.

The previous watch reported only the campaign state and the completed-seed count. That filter
is silent on every way the run can go wrong, and silence is indistinguishable from "still
training". It cost about seven hours on 2026-11-11: the `ensemble_ucb` arm finished at 21:28
and the driver then span on an already-complete campaign (a dict-vs-string comparison bug),
but the watch kept quiet because `done4/4` never changed.

So this emits on the failure signatures too:

  * campaign state FAILED / TIMEOUT / READ_ERROR, or any run state that is not
    PREPARED / RUNNING / COMPLETE,
  * the driver process disappearing while the campaign is unfinished -- exactly the stall
    above, which no state field reports,
  * the supervisor heartbeat going stale (default 15 min) while a run claims to be RUNNING,
  * the state file being unreadable.

Prints one line per change and exits once `final_state` is set, so the watch ends by itself
on a normal finish.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / "runs/active_exploration/iotj_seed_expansion_state.json"

ARMS = ("ensemble_ucb", "none")
EXPECTED_RUN_STATES = {"PREPARED", "RUNNING", "COMPLETE"}
DRIVERS = ("run_seed_expansion.py", "resume_seed_expansion_none.py")


def _driver_alive() -> bool:
    """True if a seed-expansion driver process exists.

    Uses WMIC/CIM rather than a PID file: the stall being guarded against left the state file
    untouched, so only the process table distinguishes "running" from "died quietly".
    """
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" |"
             " Select-Object -ExpandProperty CommandLine) -join \"`n\""],
            capture_output=True, text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return True  # cannot tell -- do not cry wolf
    return any(name in out for name in DRIVERS)


def _heartbeat(camp: dict) -> str | None:
    """Read `heartbeat_at` from the campaign's own state file.

    It cannot be taken from the expansion state snapshot: `_run_campaign` now normalises
    `campaign_state` to a bare string before writing (the dict-vs-string fix), which drops
    every field except the state itself. Reading the snapshot would leave this guard silently
    dead on exactly the arm that is currently running.
    """
    path = camp.get("campaign")
    if not path:
        return None
    try:
        return json.loads(
            (Path(path) / "campaign_state.json").read_text(encoding="utf-8")
        ).get("heartbeat_at")
    except (OSError, ValueError):
        return None


def _age_seconds(stamp: str | None) -> float | None:
    if not stamp:
        return None
    try:
        return (datetime.now(timezone.utc)
                - datetime.fromisoformat(stamp).astimezone(timezone.utc)).total_seconds()
    except ValueError:
        return None


def signature(stale_after: float) -> tuple[str, bool]:
    """Return (line, finished). The line changes whenever something worth saying changes."""
    try:
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return ("STATE-UNREADABLE: %s" % exc, False)

    parts, alarms = [], []
    unfinished = False

    for arm in ARMS:
        camp = state.get("campaign_%s" % arm)
        if not camp:
            parts.append("%s:pending" % arm)
            unfinished = True
            continue

        cs = camp.get("campaign_state")
        if isinstance(cs, dict):   # written by the pre-fix driver; still seen on finished arms
            cs = cs.get("state")
        heartbeat = _heartbeat(camp)

        runs = camp.get("run_states") or []
        done = sum(1 for r in runs if r.get("state") == "COMPLETE")
        parts.append("%s:%s:done%d/%d" % (arm, cs, done, len(runs) or 4))

        if cs in ("FAILED", "TIMEOUT") or (cs or "").startswith("READ_ERROR"):
            alarms.append("%s campaign %s" % (arm, cs))
        if cs != "COMPLETE":
            unfinished = True

        for r in runs:
            if r.get("state") not in EXPECTED_RUN_STATES:
                alarms.append("%s seed %s state %s" % (arm, r.get("seed"), r.get("state")))
            if r.get("exit_code") not in (None, 0):
                alarms.append("%s seed %s exit %s" % (arm, r.get("seed"), r.get("exit_code")))

        age = _age_seconds(heartbeat)
        if age is not None and age > stale_after and any(r.get("state") == "RUNNING" for r in runs):
            alarms.append("%s heartbeat stale %dm" % (arm, age // 60))

    final = state.get("final_state")
    parts.append("final=%s" % final)

    # The stall that went unnoticed: campaign unfinished, nothing driving it.
    if final is None and unfinished and not _driver_alive():
        alarms.append("DRIVER GONE -- campaign unfinished with no driver process")

    line = " | ".join(parts)
    if alarms:
        line += "  ||  ALARM: " + "; ".join(alarms)
    return (line, final is not None)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=float, default=300.0)
    ap.add_argument("--stale-after", type=float, default=900.0,
                    help="seconds without a heartbeat before warning")
    args = ap.parse_args()

    previous = None
    while True:
        line, finished = signature(args.stale_after)
        if line != previous:
            print(line, flush=True)
            previous = line
        if finished:
            print("watch ending: final_state set", flush=True)
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    raise SystemExit(main())
