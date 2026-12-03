"""Pre-registration Appendix B.4 steps 2-3 on the validation split only (TASK-188).

  --probe            step 2: pair-identity probes (selection_probe) for all seven training seeds and all
                     conditions on selection seeds 20000-20002, as scripts/task180_pair_identity_recheck.py did for
                     three seeds.
  --run TS COND      step 3: one gate-3 condition (B0, P or R1) for training seed TS on validation seeds
                     20000-20014, exactly as scripts/task180_gate3_precalibration.py (same run_condition call and
                     label); R1 uses that seed's B0 producer as environment source (Appendix A.2).
  --campaign         launches the twelve step-3 jobs of the four added seeds (31, 37, 41, 43) in parallel and
                     suspends them while QuantumSelective (TNNLS) computes, as scripts/comm_stress_campaign.py.

Gate-3 results of seeds 7, 13, 29 are reused from TASK180_gate3_precalibration_20261111 (B.4 reruns the
pre-calibration with seven seeds; the three earlier seeds are the same producers, checkpoints, maps and code).
The held-out split is never touched here.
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

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

RUN_ROOT = ROOT / "runs/active_exploration/iotj_training"
OUT_ROOT = ROOT / "results/active_exploration/posttraining/TASK188_gate3_7seed_20261117"
NEW_SEEDS = (31, 37, 41, 43)
ALL_SEEDS = (7, 13, 29, 31, 37, 41, 43)


def producers():
    return json.loads((ROOT / "runs/active_exploration/confirmatory_producers.json").read_text(encoding="utf-8"))


def run_one(ts: int, cond: str):
    import torch
    torch.set_num_threads(2)
    from scripts.task178_heldout_eval import run_condition
    reg = producers()
    prod = RUN_ROOT / reg[("ensemble_ucb" if cond == "P" else "none") + f"_s{ts}"]
    out = OUT_ROOT / f"trainseed_{ts}" / cond
    if out.exists():
        print("SKIP exists", out, flush=True)
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    run_condition(out, prod, cond, "validation", list(range(20000, 20015)), agents=16, track="density_matched",
                  label=f"gate3_ts{ts}", training_seed=ts)


def probe():
    from scripts.task178_heldout_eval import CONDITIONS, selection_probe
    reg = producers()
    rows = []
    for ts in ALL_SEEDS:
        for cond in sorted(CONDITIONS):
            mech = CONDITIONS[cond].mechanism
            prod = RUN_ROOT / reg[(mech if mech else "none") + f"_s{ts}"]
            for p in selection_probe(prod, cond, "validation", [20000, 20001, 20002], agents=16,
                                     track="density_matched"):
                p["training_seed_requested"] = ts
                rows.append(p)
    keys = {(r["selection_seed"], r["map_id"], r["map_sha256"], r["spawn_seed"]) for r in rows}
    by_seed = {}
    for r in rows:
        by_seed.setdefault(r["selection_seed"], set()).add((r["map_id"], r["map_sha256"], r["spawn_seed"]))
    ok = all(len(v) == 1 for v in by_seed.values())
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    (OUT_ROOT / "pair_identity_probes.json").write_text(
        json.dumps({"identical_across_seeds_and_conditions": ok, "n_probes": len(rows), "distinct": len(keys),
                    "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    print("pair identity", "OK" if ok else "MISMATCH", len(rows), "probes", flush=True)


def campaign(workers: int):
    import psutil
    from scripts import cpu_gate
    jobs = [(ts, c) for c in ("B0", "P", "R1") for ts in NEW_SEEDS]
    jobs = [j for j in jobs if not (OUT_ROOT / f"trainseed_{j[0]}" / j[1] / "identity.json").is_file()]
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    (OUT_ROOT / "logs").mkdir(exist_ok=True)
    state = {"started_at": datetime.now(timezone.utc).isoformat(), "events": [], "jobs": {}}
    running, paused, idle = {}, False, 0

    def save():
        (OUT_ROOT / "campaign_state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")

    while jobs or running:
        for j, p in list(running.items()):
            if p.poll() is not None:
                state["jobs"][f"{j[0]}/{j[1]}"]["exit_code"] = p.returncode
                running.pop(j)
        reasons = [r for r in cpu_gate.busy_reasons(sample_seconds=5.0) if "mentions" in r or "working directory" in r]
        if reasons and not paused and running:
            for p in running.values():
                try:
                    psutil.Process(p.pid).suspend()
                except psutil.Error:
                    pass
            paused, idle = True, 0
            state["events"].append({"at": datetime.now(timezone.utc).isoformat(), "suspend": reasons[0][:160]})
        elif paused:
            idle = 0 if reasons else idle + 1
            if idle >= 2:
                for p in running.values():
                    try:
                        psutil.Process(p.pid).resume()
                    except psutil.Error:
                        pass
                paused = False
                state["events"].append({"at": datetime.now(timezone.utc).isoformat(), "resume": True})
        if not paused and not reasons:
            while jobs and len(running) < workers:
                ts, c = jobs.pop(0)
                log = open(OUT_ROOT / "logs" / f"ts{ts}_{c}.log", "w", encoding="utf-8")
                p = subprocess.Popen([sys.executable, "-u", __file__, "--run", str(ts), c], cwd=str(ROOT), stdout=log,
                                     stderr=subprocess.STDOUT,
                                     creationflags=getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
                running[(ts, c)] = p
                state["jobs"][f"{ts}/{c}"] = {"pid": p.pid, "started_at": datetime.now(timezone.utc).isoformat()}
        state["running"] = [f"{a}/{b}" for a, b in running]
        state["pending"] = len(jobs)
        state["paused"] = paused
        save()
        time.sleep(30)
    state["finished_at"] = datetime.now(timezone.utc).isoformat()
    save()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--run", nargs=2, metavar=("TS", "COND"))
    ap.add_argument("--campaign", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    if a.probe:
        probe()
    if a.run:
        run_one(int(a.run[0]), a.run[1])
    if a.campaign:
        campaign(a.workers)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
