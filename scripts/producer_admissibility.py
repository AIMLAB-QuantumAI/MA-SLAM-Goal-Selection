"""Decide whether a trained producer may be used, per pre-registration Appendix B.5.

TASK-182 section 8.3 found a hole in the pipeline: a run whose validation coverage never
reached the training target still saves a `best` checkpoint, and that checkpoint enters the
paired comparison with the same standing as a converged one. `ensemble_ucb` seed 41 never
exceeded 0.7580 across all 100 updates (reward -1309.66) yet was indistinguishable from the
other six seeds downstream. This script makes that distinction explicit and recorded.

The rule is a single condition fixed in Appendix B.5.2:

    admissible  <=>  best checkpoint validation coverage >= target_coverage (0.95)

The threshold is `target_coverage`, the episode-termination criterion the training code has
always used (env.py:882) -- it was not chosen by looking at any result distribution, and no
second threshold exists, so there is no combination of cut-offs to select among.

What this script deliberately does NOT do (Appendix B.5.3): it never drops a seed from the
primary analysis. The primary endpoint is computed over all seeds regardless of this verdict.
Admissibility is a pre-declared sensitivity layer, reported alongside -- never instead of --
the all-seed result, whichever is more favourable. `cov_std` and `dips` are reported for
context but take no part in the verdict.

Usage:
    python scripts/producer_admissibility.py                       # every run under the campaign root
    python scripts/producer_admissibility.py --run <run-dir>       # one run
    python scripts/producer_admissibility.py --json out.json       # machine-readable
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.convergence_diagnostics import diagnose  # noqa: E402

CAMPAIGN_ROOT = ROOT / "runs/active_exploration/iotj_training"

# Appendix B.5.2. Fall back to this only when a run's config omits the field; a run that
# declares its own target_coverage is judged against the target it was actually trained for.
DEFAULT_TARGET_COVERAGE = 0.95

ADMISSIBLE = "ADMISSIBLE"
NOT_ADMISSIBLE = "NOT_ADMISSIBLE"
UNDETERMINED = "UNDETERMINED"  # no best checkpoint recorded; not a pass and not a failure
NOT_FINISHED = "NOT_FINISHED"  # still training or never confirmed -- not judged at all

# A run that has not finished is NOT judged. Reading the `best` line of a run still in
# progress yields whatever the policy happened to reach so far, which would be scored as a
# failure purely because training has not got there yet (observed on `none` seed 31 mid-run).
# The B.5 criterion only applies to a producer whose training actually ended.


def _run_state(run: Path) -> dict:
    path = Path(run) / "job_state.json"
    if not path.is_file():
        return {"state": "PREPARED"}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"state": "UNKNOWN"}


def _is_finished(state: dict) -> bool:
    """COMPLETE_CONFIRMED in the evidence taxonomy (scripts/training_result_summary.py)."""
    return state.get("state") == "COMPLETE" and state.get("exit_code") == 0


def _target_coverage(run: Path) -> float:
    cfg_path = Path(run) / "training_config.json"
    if cfg_path.is_file():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cfg = {}
        value = cfg.get("target_coverage")
        if isinstance(value, (int, float)):
            return float(value)
    return DEFAULT_TARGET_COVERAGE


def _declares_mechanism(run: Path) -> bool:
    """True when the run config carries `exploration_mechanism`.

    The field was introduced with the exploration-mechanism study; runs from before it
    (2026-11-04 and earlier) belong to the previous IoTJ producers, not to this
    pre-registered comparison. Their behaviour is byte-identical to the `none` branch, which
    is exactly why they would silently pass as B0 producers and make "which run is the
    baseline" ambiguous for seeds 13 and 29. Selecting on this field settles it on provenance
    rather than on a timestamp tie-break.
    """
    cfg_path = Path(run) / "training_config.json"
    if not cfg_path.is_file():
        return False
    try:
        return "exploration_mechanism" in json.loads(cfg_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False


def judge(run: Path) -> dict | None:
    """Return the B.5 verdict for one run directory, or None if it is not a producer."""
    diag = diagnose(Path(run))
    if diag is None:
        return None

    target = _target_coverage(run)
    best_cov = diag.get("best_final_coverage")
    state = _run_state(run)
    finished = _is_finished(state)

    if not finished:
        # Do not read a verdict off an unfinished run -- see the NOT_FINISHED note above.
        verdict = NOT_FINISHED
        reason = "run state %r exit_code %r; not judged" % (
            state.get("state"), state.get("exit_code"))
        best_cov = None
    elif best_cov is None:
        verdict = UNDETERMINED
        reason = "no `Best model saved` line in the training log"
    elif best_cov >= target:
        verdict = ADMISSIBLE
        reason = "best checkpoint coverage %.4f >= target %.2f" % (best_cov, target)
    else:
        verdict = NOT_ADMISSIBLE
        reason = "best checkpoint coverage %.4f < target %.2f" % (best_cov, target)

    return {
        "run": diag["run"],
        # Runs created before `exploration_mechanism` existed are legacy `none` producers:
        # that branch is byte-identical to the default path, so None normalises to "none".
        "mechanism": diag.get("mechanism") or "none",
        "seed": diag.get("seed"),
        "verdict": verdict,
        "reason": reason,
        "finished": finished,
        "target_coverage": target,
        "best_final_coverage": best_cov,
        # Context only -- Appendix B.5.2 keeps these out of the verdict.
        "best_final_reward": diag.get("best_final_reward") if finished else None,
        "eval_cov_std_after_warmup": diag.get("eval_cov_std_after_warmup") if finished else None,
        "eval_dips_below_floor": diag.get("eval_dips_below_floor") if finished else None,
        "last_train_update": diag.get("last_train_update"),
        "criterion": "pre-registration Appendix B.5.2 (fixed 2026-11-12 00:20 KST)",
    }


def _rank(row: dict) -> tuple:
    """Order candidate runs for one producer; the largest wins.

    1. finished beats unfinished -- an abandoned attempt never outranks a completed one.
    2. a run with a saved `best` checkpoint beats one without, which rules out smoke runs
       (`ensemble_ucb` seed 7 has a COMPLETE run with zero `Best model saved` lines).
    3. otherwise the most recent, following the Appendix A.5 precedent where a fresh re-run
       supersedes the run it replaced.
    """
    return (row["finished"], row.get("best_final_coverage") is not None, row["run"])


EXPERIMENT_MARKER = "experiment_run.json"  # written by scripts/axis_e_trainer.mark_experiment


def _is_experiment_run(run: Path) -> bool:
    """Runs made for a side experiment (axis E) share seeds with registered producers and are newer,
    so the "most recent finished run" tie-break would let them replace a registered producer.
    They are excluded from the pool unless asked for (pre-registration Appendix C.2)."""
    return (Path(run) / EXPERIMENT_MARKER).is_file()


def collect(root: Path, include_legacy: bool = False, include_experiments: bool = False) -> list[dict]:
    """One row per (mechanism, seed), with the superseded runs recorded, not hidden.

    A producer can own several run directories -- an aborted attempt, a redo after the
    WinError 5 supervisor crash (Appendix A.5), a smoke run, an unstarted sibling. Picking one
    silently would bury a real ambiguity about which run is the producer, so every rejected
    candidate is listed under `superseded` on the row that won.

    Runs predating the `exploration_mechanism` field are excluded unless `include_legacy`,
    since they belong to the earlier IoTJ producers rather than to this comparison. Runs marked
    with `experiment_run.json` (axis E) are excluded unless `include_experiments`.
    """
    buckets: dict[tuple, list[dict]] = {}
    for run in sorted(Path(root).glob("*/")):
        if not include_legacy and not _declares_mechanism(run):
            continue
        if not include_experiments and _is_experiment_run(run):
            continue
        row = judge(run)
        if row is None or row.get("seed") is None:
            continue
        buckets.setdefault((row["mechanism"], row["seed"]), []).append(row)

    out = []
    for candidates in buckets.values():
        candidates.sort(key=_rank)
        winner = candidates[-1]
        winner["superseded"] = [
            {"run": c["run"], "finished": c["finished"],
             "best_final_coverage": c.get("best_final_coverage")}
            for c in candidates[:-1]
        ]
        out.append(winner)
    return out


def _fmt(value, spec="%.4f"):
    return "-" if value is None else spec % value


def render(rows: list[dict]) -> str:
    lines = ["mechanism      seed  verdict         best_cov  best_reward   cov_std  dips",
             "-" * 78]
    for r in sorted(rows, key=lambda x: (str(x.get("mechanism")), x.get("seed") or 0)):
        lines.append("%-13s %5s  %-14s %8s  %11s  %8s  %4s" % (
            r.get("mechanism"), r.get("seed"), r["verdict"],
            _fmt(r.get("best_final_coverage")),
            _fmt(r.get("best_final_reward"), "%.2f"),
            _fmt(r.get("eval_cov_std_after_warmup")),
            r.get("eval_dips_below_floor") if r.get("eval_dips_below_floor") is not None else "-",
        ))

    lines.append("")
    for mech in sorted({str(r.get("mechanism")) for r in rows}):
        sub = [r for r in rows if str(r.get("mechanism")) == mech]
        ok = sorted(r["seed"] for r in sub if r["verdict"] == ADMISSIBLE)
        no = sorted(r["seed"] for r in sub if r["verdict"] == NOT_ADMISSIBLE)
        pending = sorted(r["seed"] for r in sub if r["verdict"] == NOT_FINISHED)
        line = "%-13s admissible=%s  not_admissible=%s" % (mech, ok, no)
        if pending:
            line += "  not_finished=%s" % pending
        lines.append(line)

    # Appendix B.5.3: a pair survives the sensitivity layer only if BOTH arms are admissible.
    # The two arms of the pre-registered comparison; other mechanisms are single-seed probes.
    arms = ("none", "ensemble_ucb")
    if all(any(str(r.get("mechanism")) == m for r in rows) for m in arms):
        sa = {r["seed"] for r in rows if str(r.get("mechanism")) == arms[0] and r["verdict"] == ADMISSIBLE}
        sb = {r["seed"] for r in rows if str(r.get("mechanism")) == arms[1] and r["verdict"] == ADMISSIBLE}
        all_a = {r["seed"] for r in rows if str(r.get("mechanism")) == arms[0]}
        all_b = {r["seed"] for r in rows if str(r.get("mechanism")) == arms[1]}
        lines.append("")
        lines.append("primary analysis pairs (ALL seeds, no exclusion): %s" % sorted(all_a & all_b))
        lines.append("sensitivity-layer pairs (both arms admissible)  : %s" % sorted(sa & sb))

    # Surface producers that own more than one finished run: which directory *is* the
    # producer is a real question, and quietly answering it would hide the ambiguity.
    ambiguous = [r for r in rows
                 if sum(1 for c in r.get("superseded", []) if c["finished"]) and r["finished"]]
    if ambiguous:
        lines.append("")
        lines.append("AMBIGUOUS -- more than one finished run for the same producer:")
        for r in sorted(ambiguous, key=lambda x: (str(x["mechanism"]), x["seed"])):
            lines.append("  %s seed %s -> chose %s" % (r["mechanism"], r["seed"], r["run"]))
            for c in r["superseded"]:
                if c["finished"]:
                    lines.append("      superseded %s (best_cov %s)" % (
                        c["run"], _fmt(c["best_final_coverage"])))

    lines.append("")
    lines.append("NOTE: the primary endpoint uses ALL seeds. This verdict feeds a pre-declared")
    lines.append("      sensitivity layer only and must be reported beside the all-seed result.")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", type=Path, default=None, help="judge a single run directory")
    ap.add_argument("--root", type=Path, default=CAMPAIGN_ROOT)
    ap.add_argument("--json", type=Path, default=None, help="write the verdicts as JSON")
    ap.add_argument("--include-legacy", action="store_true",
                    help="also judge runs from before the `exploration_mechanism` field")
    ap.add_argument("--include-experiments", action="store_true",
                    help="also judge runs marked experiment_run.json (axis E)")
    args = ap.parse_args()

    rows = [judge(args.run)] if args.run else collect(args.root, args.include_legacy, args.include_experiments)
    rows = [r for r in rows if r is not None]
    if not rows:
        print("no producer runs found")
        return 1

    print(render(rows))
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\nwrote %s" % args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
