"""Axis E experiment driver -- pre-registration Appendix C (13:22), amended by C.10 (13:51) and C.11.

Sequence, each step held by scripts/cpu_gate.py while QuantumSelective (TNNLS) CPU work runs:

1. prepare the ``none`` producers of Appendix C.10.2 (seeds 13, 29, 31, 37, 43) with the exact options of
   scripts/run_seed_expansion._options and mark them experiment_run.json;
2. for each seed in turn: train it through scripts/axis_e_trainer.supervise (a checkpoint at every
   evaluation, no sealed source touched) and verify it IMMEDIATELY (C.4, C.10.5, C.11), so a
   reproducibility failure on the first seed stops the experiment before the other four are trained:
   a. every eval_uNNNN eval_stats equals the metrics.csv eval row of that update;
   b. the R_cur pick reproduces train.py's best (same weights, same last "Best model saved" line);
   c. the run does not enter the producer pool;
   d. the run equals the registered `none` producer of that seed, cell for cell and weight for weight;
   e. the R_cur / R_spd picks equal the pre-registered prediction table (C.10.3, PREDICTED_PICKS);
3. measure each distinct pick under condition B0 on validation seeds 20000-20014 (C.5);
4. decide per C.6 / C.10.4 and write analysis.json with the descriptive uncertainty of C.10.6 / C.11
   (per-seed sign counts, bootstrap interval, censoring sensitivity, pooled ratio, and the per-pair
   comparison of seeds 13 and 29 R_cur against the gate-3 B0 values).

Restarting after a crash: the driver also supervises training, so if it dies mid-training the trainer
child may still be running. Before relaunching, confirm no process runs
``scripts/axis_e_trainer.py --trainer`` and read the run's job_state.json; ``train_one`` refuses to touch a
run whose job_state is not COMPLETE with exit 0, and C.10.8 decides whether a rerun is allowed.

``--smoke`` runs the same path at toy size (seed 997, 2 updates, evaluation every update, one
validation episode capped at 50 decisions) into separate state and result locations. It checks
the machinery only; its numbers mean nothing.

The process caps NUMBA/OMP/MKL threads at 2 before any numeric import, matching the trainer.
"""
from __future__ import annotations

import os

for _var in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_var, "2")

import argparse  # noqa: E402
import csv  # noqa: E402
import glob  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim2d import iotj_training as old  # noqa: E402
from scripts import axis_e_trainer as axe  # noqa: E402
from scripts import cpu_gate  # noqa: E402
from scripts import gpu_first_training as g  # noqa: E402
from scripts import producer_admissibility as pa  # noqa: E402
from scripts import run_seed_expansion as rse  # noqa: E402

CAMPAIGN_ROOT = ROOT / "runs/active_exploration/iotj_training"
TARGET_COVERAGE = 0.95
IMPROVE_THRESHOLD = 0.10          # Appendix C.6
VALIDATION_SEEDS = list(range(20000, 20015))

MODES = {
    "study": {
        # Appendix C.10.2 (2026-11-12 13:51): every registered `none` seed on which R_cur and R_spd pick
        # different evaluation points. The original 7/29/41 could not satisfy 2-of-3 (AUDIT-185 1.4).
        "seeds": (13, 29, 31, 37, 43),
        "state": ROOT / "runs/active_exploration/axis_e_state.json",
        "results": ROOT / "results/active_exploration/posttraining/AXIS_E_20261112",
        "experiment": "axis_e",
        "overrides": {},
        "eval_seeds": VALIDATION_SEEDS,
        "max_steps": None,
        "expected_evals": 10,
        "check_predictions": True,   # C.10.3 table applies to the study seeds only
    },
    "smoke": {
        "seeds": (997,),
        "state": ROOT / "runs/active_exploration/axis_e_smoke_state.json",
        "results": ROOT / "results/active_exploration/posttraining/AXIS_E_SMOKE_20261112",
        "experiment": "axis_e_smoke",
        "overrides": {"total_updates": 2, "eval_interval": 1, "num_eval_episodes": 1},
        "eval_seeds": [20000],
        "max_steps": 50,
        "expected_evals": 2,
    },
}


# --------------------------------------------------------------------------- state

class State:
    def __init__(self, path: Path):
        self.path = path
        self.data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

    def save(self):
        self.data["heartbeat_at"] = old._now()
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        for i in range(9):
            try:
                os.replace(tmp, self.path)
                return
            except OSError as exc:  # WinError 5/32/33 while a reader holds the file
                if getattr(exc, "winerror", None) not in (5, 32, 33) or i == 8:
                    raise
                time.sleep(min(0.05 * 2 ** i, 1.0))

    def seed(self, s: int) -> dict:
        return self.data.setdefault("seeds", {}).setdefault(str(s), {})


def log(msg: str):
    print(f"[{old._now()}] {msg}", flush=True)


def gate(state: State, label: str):
    """Hold until TNNLS CPU work is idle. `held_since` lets scripts/watch_axis_e.py raise an alarm
    for a long hold instead of the experiment stalling silently (AUDIT-185 1.7)."""
    held_since = []

    def note(msg):
        log(msg)
        if not held_since:
            held_since.append(old._now())
        state.data["gate"] = {"label": label, "message": msg, "at": old._now(), "held_since": held_since[0]}
        state.save()
    state.data["gate"] = {"label": label, "message": "checking", "at": old._now()}
    state.save()
    result = cpu_gate.wait_until_free(log=note, label=label)
    state.data["gate"] = {"label": label, "message": "free", "at": old._now(),
                          "waited_minutes": round(result["waited_seconds"] / 60, 1)}
    state.save()


def lower_priority():
    """BELOW_NORMAL on Windows (AUDIT-185 1.7): if TNNLS work starts mid-step, it gets the CPU first.
    Results do not depend on scheduling -- training here is bit-reproducible (AUDIT-185 1.1) -- so this
    only changes wall time. Child processes created afterwards inherit the class."""
    import psutil
    try:
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 10)
    except (psutil.Error, AttributeError, OSError) as exc:
        log(f"could not lower priority: {exc}")


# --------------------------------------------------------------------------- 1-2 prepare and train

def prepare(state: State, mode: dict, seed: int) -> Path:
    rec = state.seed(seed)
    if rec.get("run"):
        return Path(rec["run"])
    opts = rse._options(seed, "none")
    opts.update(mode["overrides"])
    run = g.prepare_training(opts, rse.MAP_OPTIONS, CAMPAIGN_ROOT, rse.SELECTION, enabled=True)
    axe.mark_experiment(run, experiment=mode["experiment"],
                        purpose="pre-registration Appendix C: per-evaluation checkpoints for selection-rule test",
                        extra={"seed": seed, "appendix": "C"})
    rec.update(run=str(run), stage="prepared", prepared_at=old._now())
    state.save()
    log(f"prepared seed {seed}: {run.name}")
    return run


def train_one(state: State, seed: int, run: Path):
    rec = state.seed(seed)
    job = run / "job_state.json"
    if job.is_file():
        js = json.loads(job.read_text(encoding="utf-8"))
        if js.get("state") == "COMPLETE" and js.get("exit_code") == 0:
            rec["stage"] = "trained"
            state.save()
            return
        raise RuntimeError(f"seed {seed} has job_state {js.get('state')!r}; inspect {run} before resuming")
    gate(state, f"train s{seed}")
    rec.update(stage="training", training_started_at=old._now())
    state.save()
    log(f"training seed {seed} ({run.name})")
    code = axe.supervise(run)
    rec.update(training_exit_code=code, training_finished_at=old._now())
    if code != 0:
        rec["stage"] = "training_failed"
        state.save()
        raise RuntimeError(f"seed {seed} training exited {code}")
    rec["stage"] = "trained"
    state.save()


# --------------------------------------------------------------------------- 3 verify (C.4)

def _metrics_eval_rows(run: Path) -> dict[int, dict]:
    files = glob.glob(str(run / "runs" / "*" / "metrics.csv"))
    if len(files) != 1:
        raise RuntimeError(f"expected one metrics.csv in {run}, found {len(files)}")
    with open(files[0], encoding="utf-8") as fh:
        return {int(float(r["update"])): r for r in csv.DictReader(fh) if r.get("mode") == "eval"}


def _load(path: Path) -> dict:
    import torch
    return torch.load(io.BytesIO(path.read_bytes()), map_location="cpu", weights_only=True)


def eval_points(run: Path) -> list[dict]:
    pts = []
    for path in sorted((run / "checkpoints").glob("eval_u*_masked_ippo_frontier.pth")):
        blob = _load(path)
        st = blob["eval_stats"]
        pts.append({"update": int(blob["update"]), "file": path.name, "coverage": float(st["coverage"]),
                    "steps": float(st["steps"]), "reward": float(st["reward"])})
    return sorted(pts, key=lambda p: p["update"])


def pick_r_cur(points: list[dict]) -> dict:
    """train.py 966-967 and 1132-1137, replayed in update order."""
    import numpy as np
    best_cov, best_rew, chosen = -1.0, -float("inf"), None
    for p in points:
        if p["coverage"] > best_cov or (np.isclose(p["coverage"], best_cov) and p["reward"] > best_rew):
            best_cov, best_rew, chosen = p["coverage"], p["reward"], p
    return chosen


def pick_r_spd(points: list[dict]) -> dict | None:
    """Appendix C.3: coverage >= 0.95, fewest steps, then higher reward, then earlier update."""
    ok = [p for p in points if p["coverage"] >= TARGET_COVERAGE]
    if not ok:
        return None
    return sorted(ok, key=lambda p: (p["steps"], -p["reward"], p["update"]))[0]


REGISTRY = ROOT / "runs/active_exploration/confirmatory_producers.json"

# Pre-registration C.10.3: (R_cur update, R_spd update) per seed, computed from the registered producers'
# training-time evaluation rows before any axis-E run existed. verify() compares the picks to this table.
PREDICTED_PICKS = {13: (70, 100), 29: (50, 90), 31: (100, 70), 37: (60, 100), 43: (50, 90)}

# Gate-3 validation pre-calibration (TASK-180): condition B0 on the registered `none` producers' best
# checkpoints, same 15 selection seeds. R_cur's checkpoint has the same weights as best, so for seeds 13
# and 29 the axis-E R_cur measurement must match these rows pair by pair (C.10.4, C.11).
GATE3_B0 = ROOT / "results/active_exploration/posttraining/TASK180_gate3_precalibration_20261111"


def reproducibility(run: Path, seed: int) -> dict:
    """Compare an axis-E run with the registered `none` producer of the same seed."""
    import torch
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    name = registry.get(f"none_s{seed}")
    if name is None:
        return {"status": "NOT_APPLICABLE", "detail": f"no registered none producer for seed {seed}"}
    ref = CAMPAIGN_ROOT / name

    def table(r):
        f = glob.glob(str(r / "runs" / "*" / "metrics.csv"))
        with open(f[0], encoding="utf-8") as fh:
            return list(csv.reader(fh))
    a, b = table(run), table(ref)
    cells = sum(1 for i in range(min(len(a), len(b))) for j in range(min(len(a[i]), len(b[i]))) if a[i][j] != b[i][j])
    ragged = sum(1 for i in range(min(len(a), len(b))) if len(a[i]) != len(b[i]))  # AUDIT-185R recommendation 1
    wa = _load(run / "checkpoints" / "best_masked_ippo_frontier.pth")["model_state_dict"]
    wb = _load(ref / "checkpoints" / "best_masked_ippo_frontier.pth")["model_state_dict"]
    same_w = wa.keys() == wb.keys() and all(torch.equal(wa[k], wb[k]) for k in wa)
    ok = len(a) == len(b) and ragged == 0 and cells == 0 and same_w
    return {"status": "IDENTICAL" if ok else "MISMATCH", "registered": name,
            "detail": f"rows {len(a)}/{len(b)}, rows with different column counts {ragged}, "
                      f"differing metric cells {cells}, best weights identical {same_w}"}


def verify(state: State, mode: dict, seed: int, run: Path) -> dict:
    import torch
    rec = state.seed(seed)
    problems = []
    points = eval_points(run)
    if len(points) != mode["expected_evals"]:
        problems.append(f"expected {mode['expected_evals']} eval checkpoints, found {len(points)}")

    # a. counter-derived update numbers agree with metrics.csv
    rows = _metrics_eval_rows(run)
    for p in points:
        row = rows.get(p["update"])
        if row is None:
            problems.append(f"no metrics.csv eval row for update {p['update']}")
            continue
        for k in ("coverage", "steps", "reward"):
            if not math.isclose(float(row[k]), p[k], rel_tol=1e-9, abs_tol=1e-9):
                problems.append(f"update {p['update']} {k}: checkpoint {p[k]!r} vs metrics {row[k]!r}")

    # b. R_cur reproduces train.py's best: identical weights
    cur = pick_r_cur(points)
    best_path = run / "checkpoints" / "best_masked_ippo_frontier.pth"
    if cur is None or not best_path.is_file():
        problems.append("no R_cur pick or no best checkpoint")
    else:
        a = _load(run / "checkpoints" / cur["file"])["model_state_dict"]
        b = _load(best_path)["model_state_dict"]
        same = a.keys() == b.keys() and all(torch.equal(a[k], b[k]) for k in a)
        if not same:
            problems.append(f"R_cur pick {cur['file']} weights differ from best checkpoint")

    # b'. ...and matches the last "Best model saved" line of the training log (rounded as logged).
    best_lines = re.findall(r"Best model saved:.*?coverage\s+([0-9.]+)\s+reward\s+(-?[0-9.]+)",
                            "".join(p.read_text(encoding="utf-8", errors="ignore")
                                    for p in (run / "logs").glob("*/train.log")))
    if cur is not None:
        if not best_lines:
            problems.append("no 'Best model saved' line in train.log")
        elif (f"{cur['coverage']:.3f}", f"{cur['reward']:.2f}") != best_lines[-1]:
            problems.append(f"R_cur ({cur['coverage']:.3f}, {cur['reward']:.2f}) != last logged best {best_lines[-1]}")

    # c. the run stays out of the producer pool
    pool = {r["run"] for r in pa.collect(CAMPAIGN_ROOT)}
    if run.name in pool:
        problems.append("experiment run leaked into the producer pool")

    # d. reproducibility (AUDIT-185 must-fix 3): same-seed GPU training is bit-reproducible here, so the
    #    axis-E run must equal the registered `none` producer cell for cell and weight for weight. That is
    #    the direct proof that the wrapper left the trajectory alone, and it is what lets an eval_uNNNN
    #    checkpoint be read as an evaluation point of the registered producer. A mismatch stops the
    #    experiment (fixed before results in Appendix C amendment); it does not continue as an independent run.
    repro = reproducibility(run, seed)
    if repro["status"] == "MISMATCH":
        problems.append(f"not reproducible against registered producer: {repro['detail']}")

    spd = pick_r_spd(points)

    # e. picks equal the pre-registered prediction (C.10.3; AUDIT-185R recommendation 2). Implied by d,
    #    checked directly so a drift between the table and the code cannot pass unnoticed.
    if seed in PREDICTED_PICKS and mode.get("check_predictions"):
        got = (cur["update"] if cur else None, spd["update"] if spd else None)
        if got != PREDICTED_PICKS[seed]:
            problems.append(f"picks {got} differ from the pre-registered prediction {PREDICTED_PICKS[seed]}")

    rec.update(points=points, r_cur=cur, r_spd=spd, verify_problems=problems, reproducibility=repro,
               stage="verified" if not problems else "verify_failed")
    state.save()
    if problems:
        raise RuntimeError(f"seed {seed} failed C.4 verification: {problems}")
    log(f"verified seed {seed}: R_cur u{cur['update']} steps {cur['steps']:.1f} | "
        f"R_spd {('u%d steps %.1f' % (spd['update'], spd['steps'])) if spd else 'undefined'}")
    return rec


# --------------------------------------------------------------------------- 5 measure (C.5)

def measure(state: State, mode: dict, seed: int, run: Path, pick: dict) -> Path:
    from scripts import task178_heldout_eval as ev
    kind = ev.checkpoint_kind(pick["file"])
    out = mode["results"] / f"trainseed_{seed}" / kind
    ident = out / "identity.json"
    if ident.is_file():
        done = json.loads(ident.read_text(encoding="utf-8"))
        if done.get("status") == "COMPLETE":
            # Reuse only a result that provably belongs to this request (AUDIT-185 must-fix 4); otherwise stop
            # rather than mix results from an earlier run into this one.
            ckpt = run / "checkpoints" / pick["file"]
            limit = mode["max_steps"] if mode["max_steps"] is not None else int(
                json.loads((run / "training_config.json").read_text(encoding="utf-8"))["max_episode_steps"])
            expect = {"producer": str(run.resolve()), "checkpoint_sha256": axe.sha256(ckpt),
                      "seeds": list(mode["eval_seeds"]), "max_steps": limit, "condition": "B0", "role": "validation"}
            got = {k: done.get(k) for k in expect}
            got["producer"] = str(Path(got["producer"]).resolve()) if got["producer"] else None
            if got != expect:
                bad = {k: (got[k], expect[k]) for k in expect if got[k] != expect[k]}
                raise RuntimeError(f"completed result in {out} does not match this request: {bad}")
            return out
    if out.exists():  # interrupted earlier: keep it aside rather than overwrite or trust it
        aside = out.with_name(out.name + ".partial_" + time.strftime("%Y%m%d_%H%M%S"))
        shutil.move(str(out), str(aside))
        log(f"moved incomplete {out.name} aside to {aside.name}")
    gate(state, f"measure s{seed} {kind}")
    import torch
    torch.set_num_threads(2)
    state.seed(seed).setdefault("measuring", {})[kind] = {"started_at": old._now(), "out": str(out)}
    state.save()
    log(f"measuring seed {seed} {kind} -> {out}")
    ev.run_condition(out, run, "B0", "validation", mode["eval_seeds"], agents=16, track="density_matched",
                     max_steps=mode["max_steps"], label=f"axisE_ts{seed}_{kind}", training_seed=seed,
                     checkpoint_name=pick["file"])
    state.seed(seed)["measuring"][kind]["finished_at"] = old._now()
    state.save()
    return out


def _rows(out: Path, eval_seeds: list[int]) -> dict[int, dict]:
    rows = {}
    for line in (out / "results.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        rows[int(r["seed"])] = r
    if sorted(rows) != sorted(eval_seeds):
        raise RuntimeError(f"{out}: seeds {sorted(rows)} != {sorted(eval_seeds)}")
    return rows


# --------------------------------------------------------------------------- 6 decide (C.6)

def _ep_len_ratio(run: Path):
    """Instrumentation item: training episode length, upd 81-100 over 3-20 (from episode_count)."""
    files = glob.glob(str(run / "runs" / "*" / "metrics.csv"))
    with open(files[0], encoding="utf-8") as fh:
        tr = [r for r in csv.DictReader(fh) if r.get("mode") == "train"]

    def seg(lo, hi):
        sub = [r for r in tr if lo <= float(r["update"]) <= hi]
        if len(sub) < 2:
            return None
        e0, e1 = float(sub[0]["episode_count"]), float(sub[-1]["episode_count"])
        if e1 <= e0:
            return None
        return (float(sub[-1]["update"]) - float(sub[0]["update"])) * float(rse.ROLLOUT_STEPS) / (e1 - e0)
    a, b = seg(3, 20), seg(81, 100)
    return {"early": a, "late": b, "ratio": (b / a) if a and b else None}


BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_SEED = 20261112
CENSOR_WORST = 2400          # pre-registration 4.4 (iii): censored episodes at 2H


def _rel(cur: list[float], spd: list[float]):
    mc = sum(cur) / len(cur)
    return None if mc == 0 else (mc - sum(spd) / len(spd)) / mc


def uncertainty(res_cur: dict, res_spd: dict) -> dict:
    """Descriptive uncertainty for one seed, fixed in the Appendix C amendment before any result.

    Not part of the decision rule (C.6 decides on the point estimate under censoring rule (i)); a seed
    whose side of the 10 % threshold flips under (ii) or (iii) is flagged "unstable".
    """
    import numpy as np
    keys = sorted(res_cur)
    c = np.array([res_cur[k]["d95"] for k in keys], dtype=float)
    s = np.array([res_spd[k]["d95"] for k in keys], dtype=float)
    diff = c - s
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    idx = rng.integers(0, len(keys), size=(BOOTSTRAP_DRAWS, len(keys)))
    mc, ms = c[idx].mean(axis=1), s[idx].mean(axis=1)
    boots = (mc - ms) / mc
    both = [i for i, k in enumerate(keys) if not res_cur[k]["censored"] and not res_spd[k]["censored"]]
    worst_c = [CENSOR_WORST if res_cur[k]["censored"] else res_cur[k]["d95"] for k in keys]
    worst_s = [CENSOR_WORST if res_spd[k]["censored"] else res_spd[k]["d95"] for k in keys]
    r_i = _rel(list(c), list(s))
    r_ii = _rel([c[i] for i in both], [s[i] for i in both]) if both else None
    r_iii = _rel(worst_c, worst_s)
    side = lambda r: None if r is None else r >= IMPROVE_THRESHOLD
    unstable = any(side(r) is not None and side(r) != side(r_i) for r in (r_ii, r_iii))
    return {
        "pairs_spd_faster": int((diff > 0).sum()), "pairs_spd_slower": int((diff < 0).sum()),
        "pairs_tied": int((diff == 0).sum()),
        "bootstrap_ci95_relative_reduction": [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))],
        "bootstrap": {"draws": BOOTSTRAP_DRAWS, "rng_seed": BOOTSTRAP_SEED, "unit": "validation pair"},
        "censoring_i_horizon": r_i, "censoring_ii_complete_pairs": r_ii, "complete_pairs": len(both),
        "censoring_iii_2H": r_iii, "unstable_under_censoring_sensitivity": bool(unstable),
    }


def pooled(measured: dict[int, tuple[dict, dict]]) -> dict | None:
    """C.11: ratio of pooled means over every measured pair, with a bootstrap that resamples pairs within
    each seed (stratified), so the seed mix is held fixed. Descriptive only; the decision is C.10.4."""
    import numpy as np
    if not measured:
        return None
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    blocks = []
    for s in sorted(measured):
        rc, rs = measured[s]
        keys = sorted(rc)
        blocks.append((np.array([rc[k]["d95"] for k in keys], float), np.array([rs[k]["d95"] for k in keys], float)))
    cur_sum = sum(c.sum() for c, _ in blocks)
    spd_sum = sum(s.sum() for _, s in blocks)
    point = float((cur_sum - spd_sum) / cur_sum)
    draws = np.zeros(BOOTSTRAP_DRAWS)
    cur_tot = np.zeros(BOOTSTRAP_DRAWS)
    spd_tot = np.zeros(BOOTSTRAP_DRAWS)
    for c, s in blocks:
        idx = rng.integers(0, len(c), size=(BOOTSTRAP_DRAWS, len(c)))
        cur_tot += c[idx].sum(axis=1)
        spd_tot += s[idx].sum(axis=1)
    draws = (cur_tot - spd_tot) / cur_tot
    return {"seeds": sorted(measured), "pairs": int(sum(len(c) for c, _ in blocks)),
            "pooled_relative_reduction": point,
            "bootstrap_ci95": [float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))],
            "bootstrap": {"draws": BOOTSTRAP_DRAWS, "rng_seed": BOOTSTRAP_SEED, "unit": "pair within seed (stratified)"},
            "note": "descriptive; the decision is the per-seed 4-of-5 rule (C.10.4)"}


def gate3_crosscheck(seed: int, res_cur: dict) -> dict | None:
    """C.10.4 / C.11: for seeds already measured in gate 3, R_cur must reproduce the B0 rows pair by pair."""
    path = GATE3_B0 / f"trainseed_{seed}" / "B0" / "results.jsonl"
    if not path.is_file():
        return None
    ref = {int(r["seed"]): r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}
    diffs = []
    for k in sorted(set(ref) | set(res_cur)):
        a, b = res_cur.get(k), ref.get(k)
        if a is None or b is None:
            diffs.append({"pair": k, "missing": "axis_e" if a is None else "gate3"})
            continue
        for f in ("d95", "censored", "steps", "coverage"):
            if a.get(f) != b.get(f):
                diffs.append({"pair": k, "field": f, "axis_e": a.get(f), "gate3": b.get(f)})
    return {"status": "REPRODUCED" if not diffs else "EVALUATION_NOT_REPRODUCED",
            "pairs": len(ref), "differences": diffs[:20], "source": str(path.relative_to(ROOT))}


def decide(state: State, mode: dict):
    per_seed, improved, measured = {}, 0, {}
    for s in mode["seeds"]:
        rec = state.seed(s)
        run = Path(rec["run"])
        cur, spd = rec["r_cur"], rec["r_spd"]
        res_cur = _rows(mode["results"] / f"trainseed_{s}" / cur["file"].split("_masked")[0], mode["eval_seeds"])
        d_cur = sum(r["d95"] for r in res_cur.values()) / len(res_cur)
        entry = {"run": run.name, "r_cur": cur, "r_spd": spd, "d95bar_cur": d_cur,
                 "censored_cur": sum(r["censored"] for r in res_cur.values())}
        if mode.get("check_predictions"):
            check = gate3_crosscheck(s, res_cur)
            if check is not None:
                entry["gate3_r_cur_crosscheck"] = check
                if check["status"] != "REPRODUCED":
                    log(f"seed {s}: R_cur does NOT reproduce gate-3 B0 ({len(check['differences'])} differences)")
        if spd is None:
            entry.update(status="R_spd undefined", relative_reduction=None, improved=False)
        elif spd["file"] == cur["file"]:
            entry.update(status="same checkpoint", d95bar_spd=d_cur, relative_reduction=0.0, improved=False)
        else:
            res_spd = _rows(mode["results"] / f"trainseed_{s}" / spd["file"].split("_masked")[0], mode["eval_seeds"])
            d_spd = sum(r["d95"] for r in res_spd.values()) / len(res_spd)
            r = (d_cur - d_spd) / d_cur
            entry.update(status="measured", d95bar_spd=d_spd, relative_reduction=r,
                         improved=bool(r >= IMPROVE_THRESHOLD),
                         censored_spd=sum(x["censored"] for x in res_spd.values()),
                         pair_diffs={str(k): res_cur[k]["d95"] - res_spd[k]["d95"] for k in sorted(res_cur)},
                         uncertainty=uncertainty(res_cur, res_spd))
            measured[s] = (res_cur, res_spd)
            # Read the per-seed verdict together with its uncertainty (AUDIT-185R recommendation 3): an
            # "improved" seed whose interval reaches 0, or that flips under censoring sensitivity, is weak.
            u = entry["uncertainty"]
            notes = []
            if u["bootstrap_ci95_relative_reduction"][0] <= 0:
                notes.append("95% interval includes 0")
            if u["unstable_under_censoring_sensitivity"]:
                notes.append("unstable under censoring sensitivity")
            entry["verdict_note"] = "; ".join(notes) or "interval excludes 0, stable"
        improved += entry["improved"]
        try:
            entry["admissibility_B5"] = pa.judge(run)["verdict"]
        except Exception as exc:  # descriptive only
            entry["admissibility_B5"] = f"error: {exc}"
        try:
            entry["train_episode_length"] = _ep_len_ratio(run)
        except Exception as exc:
            entry["train_episode_length"] = f"error: {exc}"
        per_seed[str(s)] = entry
    need = math.ceil(len(mode["seeds"]) * 2 / 3)   # 2 of 3, 4 of 5 (Appendix C.6 and its amendment)
    verdict = "SELECTION_AXIS_CANDIDATE" if improved >= need else "SELECTION_AXIS_REJECTED"
    analysis = {"appendix": "C", "threshold": IMPROVE_THRESHOLD, "improved_seeds": improved,
                "required": need, "n_seeds": len(mode["seeds"]), "verdict": verdict,
                "unstable_seeds": sorted(int(k) for k, e in per_seed.items()
                                         if (e.get("uncertainty") or {}).get("unstable_under_censoring_sensitivity")),
                "improved_with_interval_including_zero": sorted(
                    int(k) for k, e in per_seed.items()
                    if e.get("improved") and (e.get("uncertainty") or {}).get("bootstrap_ci95_relative_reduction", [1])[0] <= 0),
                "pooled_descriptive": pooled(measured),
                "interpretation": ("REJECTED means 'not >= 10 % on at least 4 of 5 seeds where the rules diverge'; "
                                   "it is not evidence of no selection benefit. CANDIDATE is limited to the three "
                                   "validation maps and to converged producers (seeds 7 and 41 are excluded by "
                                   "construction), and is not a confirmatory claim (C.7, C.10, C.11)."),
                "instrumentation_axis": "adopted regardless of verdict (C.6)",
                "per_seed": per_seed, "decided_at": old._now()}
    mode["results"].mkdir(parents=True, exist_ok=True)
    target = mode["results"] / "analysis.json"
    if target.is_file():
        # A rerun is deterministic, so an existing analysis must agree; if it does not, something changed
        # underneath and a silent overwrite would hide it (AUDIT-185 recommendation 6).
        previous = json.loads(target.read_text(encoding="utf-8"))
        strip = lambda a: {k: v for k, v in a.items() if k != "decided_at"}
        if strip(previous) != strip(json.loads(json.dumps(analysis))):
            raise RuntimeError(f"{target} exists and differs from this recomputation; inspect before overwriting")
    target.write_text(json.dumps(analysis, indent=2, ensure_ascii=False), encoding="utf-8")
    state.data.update(stage="DONE", verdict=verdict, improved_seeds=improved)
    state.save()
    log(f"decision: {verdict} ({improved}/{len(mode['seeds'])} improved)")
    return analysis


# --------------------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()
    mode = MODES["smoke" if args.smoke else "study"]
    lower_priority()
    state = State(mode["state"])
    state.data.setdefault("started_at", old._now())
    if state.data.get("error"):  # keep earlier failures visible instead of overwriting them on restart
        state.data.setdefault("history", []).append(
            {k: state.data.pop(k) for k in ("error", "failed_at", "stage") if k in state.data})
    # "seeds" holds the per-seed records; the plain list lives under a different key.
    state.data.update(mode="smoke" if args.smoke else "study", pid=os.getpid(), stage="running",
                      appendix="C", seed_list=list(mode["seeds"]))
    state.save()
    try:
        if any(not state.seed(s).get("run") for s in mode["seeds"]):
            gate(state, "prepare")  # preparation loads maps for a short while; hold it too
        runs = {s: prepare(state, mode, s) for s in mode["seeds"]}
        # Train and verify seed by seed (AUDIT-185R must-fix 1): a reproducibility failure on the first
        # seed stops here instead of after every remaining seed has been trained.
        state.data["stage"] = "training"
        state.save()
        for s in mode["seeds"]:
            train_one(state, s, runs[s])
            verify(state, mode, s, runs[s])
        state.data["stage"] = "measuring"
        state.save()
        for s in mode["seeds"]:
            rec = state.seed(s)
            measure(state, mode, s, runs[s], rec["r_cur"])
            spd = rec["r_spd"]
            if spd is not None and spd["file"] != rec["r_cur"]["file"]:
                measure(state, mode, s, runs[s], spd)
        decide(state, mode)
        return 0
    except BaseException as exc:
        traceback.print_exc()
        state.data.update(stage="FAILED", error=f"{type(exc).__name__}: {exc}", failed_at=old._now())
        state.save()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
