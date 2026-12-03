"""Measure axis-E picks ahead of the driver, while later seeds are still training (TASK-188).

scripts/run_axis_e.py trains all five seeds first and only then measures each pick in turn, so on the
overnight schedule the measurements (B0, validation seeds 20000-20014, 13-50 minutes each) would run
for hours after the last training. This helper watches axis_e_state.json and, as soon as a seed is
``verified``, measures its R_cur and R_spd picks in separate processes with exactly the call that
``run_axis_e.measure`` makes (same producer, checkpoint, condition B0, role validation, seeds, horizon,
label, training seed, 2 torch threads).

It never writes into the driver's result directory while measuring: each measurement runs into
``<kind>.ahead_tmp`` and is renamed to ``<kind>`` only after identity.json says COMPLETE and only if the
driver has not created ``<kind>`` itself. The driver's measure() then finds a COMPLETE result, checks
producer, checkpoint hash, seeds, horizon, condition and role against its own request, and reuses it;
on any mismatch it stops instead of mixing results (AUDIT-185 must-fix 4). Evaluation is greedy CPU
inference over fixed seeds, so where it runs does not change the numbers.

The last seed of the list is left to the driver (it measures right after verifying it), so the helper
never races the driver for the same directory. TNNLS CPU work suspends the helper's workers exactly as
scripts/comm_stress_campaign.py does.
"""
from __future__ import annotations

import os

for _var in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_var, "2")

import argparse  # noqa: E402
import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from pathlib import Path  # noqa: E402

import psutil  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

STATE = ROOT / "runs/active_exploration/axis_e_state.json"
RESULTS = ROOT / "results/active_exploration/posttraining/AXIS_E_20261112"
LEDGER = ROOT / "runs/active_exploration/axis_e_measure_ahead.json"
SEEDS = (13, 29, 31, 37)          # 43 (the last) is measured by the driver itself
EVAL_SEEDS = list(range(20000, 20015))


def now():
    return datetime.now(timezone.utc).isoformat()


def worker(seed: int, run: str, pick_file: str) -> int:
    import torch
    torch.set_num_threads(2)
    from scripts import task178_heldout_eval as ev
    kind = ev.checkpoint_kind(pick_file)
    final = RESULTS / f"trainseed_{seed}" / kind
    tmp = final.with_name(kind + ".ahead_tmp")
    if final.exists():
        return 0
    if tmp.exists():
        tmp.rename(tmp.with_name(tmp.name + "_stale_" + time.strftime("%Y%m%d_%H%M%S")))
    tmp.parent.mkdir(parents=True, exist_ok=True)
    ev.run_condition(tmp, Path(run), "B0", "validation", EVAL_SEEDS, agents=16, track="density_matched",
                     max_steps=None, label=f"axisE_ts{seed}_{kind}", training_seed=seed,
                     checkpoint_name=pick_file)
    ident = json.loads((tmp / "identity.json").read_text(encoding="utf-8"))
    if ident.get("status") != "COMPLETE":
        return 3
    if final.exists():          # the driver got there first; keep ours aside, never overwrite
        tmp.rename(tmp.with_name(tmp.name + "_unused"))
        return 0
    tmp.rename(final)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--worker", nargs=3, metavar=("SEED", "RUN", "PICK"))
    ap.add_argument("--interval", type=float, default=60.0)
    args = ap.parse_args()
    if args.worker:
        s, run, pick = args.worker
        return worker(int(s), run, pick)

    from scripts import cpu_gate
    ledger = {"started_at": now(), "pid": os.getpid(), "launched": {}, "events": []}

    def save():
        tmp = LEDGER.with_suffix(".tmp")
        tmp.write_text(json.dumps(ledger, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, LEDGER)

    procs: dict[str, subprocess.Popen] = {}
    paused, idle = False, 0
    save()
    while True:
        st = json.loads(STATE.read_text(encoding="utf-8"))
        stage = st.get("stage")
        for s in SEEDS:
            rec = st.get("seeds", {}).get(str(s), {})
            if rec.get("stage") not in ("verified",) or rec.get("verify_problems"):
                continue
            picks = [rec.get("r_cur")]
            if rec.get("r_spd") and rec["r_spd"]["file"] != rec["r_cur"]["file"]:
                picks.append(rec["r_spd"])
            for p in picks:
                key = f"{s}:{p['file']}"
                if key in ledger["launched"]:
                    continue
                log = open(ROOT / f"runs/active_exploration/axis_e_ahead_s{s}_{p['file'][:10]}.log", "w",
                           encoding="utf-8")
                proc = subprocess.Popen([sys.executable, "-u", __file__, "--worker", str(s), rec["run"], p["file"]],
                                        cwd=str(ROOT), stdout=log, stderr=subprocess.STDOUT,
                                        creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
                procs[key] = proc
                ledger["launched"][key] = {"pid": proc.pid, "at": now()}
                save()
        for key, proc in list(procs.items()):
            code = proc.poll()
            if code is not None:
                ledger["launched"][key].update(exit_code=code, finished_at=now())
                procs.pop(key)
                save()
        reasons = [r for r in cpu_gate.busy_reasons(sample_seconds=5.0) if "mentions" in r or "working directory" in r]
        if reasons and not paused and procs:
            for proc in procs.values():
                try:
                    psutil.Process(proc.pid).suspend()
                except psutil.Error:
                    pass
            paused, idle = True, 0
            ledger["events"].append({"at": now(), "action": "suspend", "reason": reasons[0][:200]})
            save()
        elif paused:
            idle = 0 if reasons else idle + 1
            if idle >= 2:
                for proc in procs.values():
                    try:
                        psutil.Process(proc.pid).resume()
                    except psutil.Error:
                        pass
                paused = False
                ledger["events"].append({"at": now(), "action": "resume"})
                save()
        all_launched = all(any(k.startswith(f"{s}:") for k in ledger["launched"]) for s in SEEDS)
        if (all_launched and not procs) or stage in ("DONE", "FAILED") and not procs:
            break
        time.sleep(args.interval)
    ledger["finished_at"] = now()
    save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
