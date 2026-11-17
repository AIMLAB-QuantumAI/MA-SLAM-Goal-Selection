"""Per-producer convergence diagnostics for the pre-registration's heterogeneity reporting duty.

TASK-181 found that `none`/seed 7 never converged (eval-coverage std 0.1181 over updates >= 30,
vs 0.0006 for seeds 13 and 29) yet its final-10-update training metrics looked normal, so the
instability was invisible unless the whole eval curve was inspected. It also found that the
`best` selection rule in train.py is coverage-primary with reward only as a tie-break, so a
policy that reaches the same coverage far less efficiently can still be captured as `best`
(seed 7's best: coverage 0.952 / reward -22.21, vs seed 13's best: 0.952 / +218.49).

This script computes, for every producer, the two metrics that identify a non-converged run:
  * eval-coverage standard deviation over updates >= WARMUP (and the count below COV_FLOOR)
  * the number of "Best model saved" events in train.log, with each event's coverage/reward

It also reports the training episode length (axis E instrumentation, pre-registration Appendix
C.6): decisions per finished training episode, reconstructed from the ``episode_count``
increments and ``rollout_steps``, over updates EP_EARLY and EP_LATE. TASK-182 read the *terminal
coverage* of finished episodes as a learning curve; that value is pinned at the 0.95 stop rule and
cannot move, which produced a false "saturated at update 2" diagnosis (TASK-182 section 9,
AUDIT-184 section 2). Episode length is what actually shows whether the policy learns speed.

Read-only: it parses metrics.csv and train.log only. No training, no evaluation, no env.

Usage:
    python scripts/convergence_diagnostics.py                 # all producers in iotj_training
    python scripts/convergence_diagnostics.py --json out.json
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRAINING_ROOT = ROOT / "runs/active_exploration/iotj_training"

WARMUP = 30          # updates before this are treated as warm-up and excluded from the std
COV_FLOOR = 0.90     # an eval below this is counted as a dip
BEST_RE = re.compile(r"Best model saved:.*?coverage\s+([0-9.]+)\s+reward\s+(-?[0-9.]+)")
EP_EARLY = (3, 20)   # update windows for the training episode-length comparison (AUDIT-184 section 3)
EP_LATE = (81, 100)


def _f(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _metrics_rows(run: Path):
    for path in (run / "runs").glob("*/metrics.csv"):
        try:
            return list(csv.DictReader(path.open(encoding="utf-8")))
        except OSError:
            return []
    return []


def _best_events(run: Path):
    events = []
    for path in (run / "logs").glob("*/train.log"):
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for cov, rew in BEST_RE.findall(text):
            events.append({"coverage": _f(cov), "reward": _f(rew)})
    return events


def diagnose(run: Path):
    run = Path(run)
    cfg_path = run / "training_config.json"
    if not cfg_path.is_file():
        return None
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))

    rows = _metrics_rows(run)
    evals = [(_f(r.get("update")), _f(r.get("coverage")), _f(r.get("reward")))
             for r in rows if r.get("mode") == "eval"]
    evals = [(u, c, w) for (u, c, w) in evals if u is not None and c is not None]
    late = [c for (u, c, _) in evals if u >= WARMUP]

    std = mean = lo = None
    if late:
        mean = sum(late) / len(late)
        std = (sum((x - mean) ** 2 for x in late) / len(late)) ** 0.5
        lo = min(late)

    trains = [(_f(r.get("update")), _f(r.get("coverage")), _f(r.get("reward")))
              for r in rows if r.get("mode") == "train"]
    last_update = max((u for (u, _, _) in trains if u is not None), default=None)

    best_events = _best_events(run)
    best_final = best_events[-1] if best_events else {}

    rollout = _f(cfg.get("rollout_steps"))
    train_rows = [r for r in rows if r.get("mode") == "train"]
    ep_early = _episode_length(train_rows, rollout, *EP_EARLY)
    ep_late = _episode_length(train_rows, rollout, *EP_LATE)

    marker = run / "experiment_run.json"  # axis-E runs: not producers (pre-registration Appendix C)
    experiment = None
    if marker.is_file():
        try:
            experiment = json.loads(marker.read_text(encoding="utf-8")).get("experiment") or "experiment"
        except (OSError, ValueError):
            experiment = "experiment"

    return {
        "run": run.name,
        "experiment": experiment,
        "mechanism": cfg.get("exploration_mechanism"),
        "seed": cfg.get("seed"),
        "last_train_update": last_update,
        "eval_count_total": len(evals),
        "eval_count_after_warmup": len(late),
        "eval_cov_mean_after_warmup": mean,
        "eval_cov_std_after_warmup": std,
        "eval_cov_min_after_warmup": lo,
        "eval_dips_below_floor": sum(1 for c in late if c < COV_FLOOR),
        "best_saved_count": len(best_events),
        "best_final_coverage": best_final.get("coverage"),
        "best_final_reward": best_final.get("reward"),
        "warmup_update": WARMUP,
        "coverage_floor": COV_FLOOR,
        # Axis E instrumentation: decisions per finished training episode, early vs late.
        "train_ep_len_early": ep_early,
        "train_ep_len_late": ep_late,
        "train_ep_len_ratio": (ep_late / ep_early) if ep_early and ep_late else None,
    }


def _episode_length(train_rows, rollout, lo, hi):
    """Decisions per finished episode over updates lo..hi, from episode_count increments.

    ``episode_count`` is cumulative, so (updates spanned x rollout_steps) / (episodes finished in
    the window) is the mean episode length there. Returns None when the window is missing or no
    episode finished in it. Quantised by the 15-54 episodes a window holds (AUDIT-184 section 3).
    """
    if not rollout:
        return None
    sub = [r for r in train_rows if (_f(r.get("update")) or 0) >= lo and (_f(r.get("update")) or 0) <= hi]
    if len(sub) < 2:
        return None
    e0, e1 = _f(sub[0].get("episode_count")), _f(sub[-1].get("episode_count"))
    u0, u1 = _f(sub[0].get("update")), _f(sub[-1].get("update"))
    if None in (e0, e1, u0, u1) or e1 <= e0:
        return None
    return (u1 - u0) * rollout / (e1 - e0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path, default=None)
    args = ap.parse_args()

    results = []
    for run in sorted(TRAINING_ROOT.iterdir()):
        if not run.is_dir():
            continue
        row = diagnose(run)
        if row and row["eval_count_total"]:
            results.append(row)

    results.sort(key=lambda r: (str(r["mechanism"]), r["seed"] if r["seed"] is not None else -1))

    header = (f"{'mechanism':14s} {'seed':>5s} {'upd':>4s} {'evals':>6s} "
              f"{'cov_std':>8s} {'cov_min':>8s} {'dips':>5s} {'best#':>6s} "
              f"{'best_cov':>9s} {'best_rew':>10s} {'ep_len':>6s} {'exp':>12s}")
    print(header)
    print("-" * len(header))
    for r in results:
        ratio = r.get("train_ep_len_ratio")
        print(f"{str(r['mechanism']):14s} {str(r['seed']):>5s} "
              f"{(r['last_train_update'] or 0):4.0f} {r['eval_count_after_warmup']:6d} "
              f"{(r['eval_cov_std_after_warmup'] or 0):8.4f} "
              f"{(r['eval_cov_min_after_warmup'] or 0):8.4f} "
              f"{r['eval_dips_below_floor']:5d} {r['best_saved_count']:6d} "
              f"{(r['best_final_coverage'] or 0):9.4f} {(r['best_final_reward'] or 0):10.2f} "
              f"{(f'{ratio:.3f}' if ratio is not None else '-'):>6s} {(r.get('experiment') or ''):>12s}")

    print()
    print(f"cov_std = 업데이트 {WARMUP} 이후 검증 탐색률 표준편차 (클수록 비수렴)")
    print(f"dips    = 업데이트 {WARMUP} 이후 검증 탐색률이 {COV_FLOOR} 미달한 횟수")
    print("best#   = train.log의 'Best model saved' 횟수 (적을수록 갱신이 드물었다는 뜻)")
    print("ep_len  = 학습 에피소드 길이 비율, 업데이트 81-100 / 3-20 (1보다 작으면 속도를 배움)")
    print("exp     = experiment_run.json 표식 (축 E 등). 표식이 있는 run은 producer가 아니다")

    if args.json:
        args.json.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\nJSON 기록: {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
