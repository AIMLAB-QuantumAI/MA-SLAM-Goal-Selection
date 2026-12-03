"""Analyze Active-SLAM IPPO training logs.

Supports both:
1. New structured runs: runs/<run_name>/metrics.csv
2. Legacy text logs: logs/*.log

Outputs summary JSON/TXT and separate PNG plots. No pandas dependency.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


TRAIN_RE = re.compile(
    r"Train\s*\|\s*Upd\s*(?P<update>\d+)\s*/\s*(?P<total_updates>\d+)\s*\|\s*"
    r"epR\s*(?P<reward>[-+0-9.eE]+)\s*\|\s*cov\s*(?P<coverage>[-+0-9.eE]+)\s*\|\s*"
    r"newFree\s*(?P<new_free>\d+)\s*\|\s*invalid\s*(?P<invalid_goals>\d+)\s*\|\s*coll\s*(?P<collisions>\d+)\s*\|\s*"
    r"pi\s*(?P<policy_loss>[-+0-9.eE]+)\s*\|\s*vf\s*(?P<value_loss>[-+0-9.eE]+)\s*\|\s*"
    r"ent\s*(?P<entropy>[-+0-9.eE]+)\s*\|\s*kl\s*(?P<approx_kl>[-+0-9.eE]+)\s*\|\s*"
    r"clip\s*(?P<clip_frac>[-+0-9.eE]+)\s*\|\s*lr\s*(?P<lr>[-+0-9.eE]+)"
)

EVAL_RE = re.compile(
    r"Eval\s*\|\s*Upd\s*(?P<update>\d+)\s*\|\s*reward\s*(?P<reward>[-+0-9.eE]+)\s*\|\s*"
    r"coverage\s*(?P<coverage>[-+0-9.eE]+)\s*\|\s*steps\s*(?P<steps>[-+0-9.eE]+)\s*\|\s*"
    r"invalid\s*(?P<invalid_goals>[-+0-9.eE]+)\s*\|\s*coll\s*(?P<collisions>[-+0-9.eE]+)"
)

OLD_TRAIN_RE = re.compile(
    r"Train\s*\|\s*Ep:\s*(?P<update>\d+)\s*\|\s*Reward:\s*(?P<reward>[-+0-9.eE]+)\s*\|\s*"
    r"Steps:\s*(?P<steps>\d+)\s*\|\s*Loss:\s*(?P<loss>[-+0-9.eE]+)"
)
OLD_EVAL_RE = re.compile(
    r"Eval\s*\|\s*Ep:\s*(?P<update>\d+)\s*\|\s*Mean Reward:\s*(?P<reward>[-+0-9.eE]+)"
)


def float_or_nan(value: object) -> float:
    if value is None or value == "":
        return math.nan
    try:
        return float(value)
    except (TypeError, ValueError):
        return math.nan


def int_or_none(value: object):
    val = float_or_nan(value)
    if math.isnan(val):
        return None
    return int(val)


def discover_inputs(inputs: Sequence[str]) -> List[Path]:
    if not inputs:
        # logs/<name>/train.log is a copy of runs/<run>/train.log under the shared run_naming name; reading both would
        # count every run twice under two names, so the default reads runs/ only
        inputs = ["runs"]
    paths: List[Path] = []
    for raw in inputs:
        p = Path(raw)
        if not p.exists():
            continue
        if p.is_file():
            paths.append(p)
            continue
        metrics = sorted(p.rglob("metrics.csv"))
        logs = sorted(p.rglob("*.log"))
        paths.extend(metrics)
        # Avoid double-counting run_dir/train.log when metrics.csv exists in same folder.
        metric_parents = {m.parent.resolve() for m in metrics}
        paths.extend([log for log in logs if log.parent.resolve() not in metric_parents])
    # Stable unique order.
    seen = set()
    unique = []
    for p in paths:
        key = str(p.resolve())
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def run_name_from_path(path: Path) -> str:
    if path.name in ("metrics.csv", "train.log"):  # runs/<run>/..., logs/<name>/train.log
        return path.parent.name
    return path.stem


def load_metrics_csv(path: Path) -> List[Dict[str, object]]:
    rows = []
    run = run_name_from_path(path)
    with path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            row = dict(row)
            row["run"] = run
            row["source"] = str(path)
            rows.append(row)
    return rows


def load_legacy_log(path: Path) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    run = run_name_from_path(path)
    with path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = TRAIN_RE.search(line)
            if m:
                row = m.groupdict()
                row.update({"mode": "train", "run": run, "source": str(path)})
                rows.append(row)
                continue
            m = EVAL_RE.search(line)
            if m:
                row = m.groupdict()
                row.update({"mode": "eval", "run": run, "source": str(path)})
                rows.append(row)
                continue
            m = OLD_TRAIN_RE.search(line)
            if m:
                row = m.groupdict()
                row.update({"mode": "train", "run": run, "source": str(path), "policy_loss": row.pop("loss")})
                rows.append(row)
                continue
            m = OLD_EVAL_RE.search(line)
            if m:
                row = m.groupdict()
                row.update({"mode": "eval", "run": run, "source": str(path)})
                rows.append(row)
    return rows


def load_rows(paths: Sequence[Path]) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for p in paths:
        if p.name == "metrics.csv":
            rows.extend(load_metrics_csv(p))
        else:
            rows.extend(load_legacy_log(p))
    # Normalize common numeric keys in-place.
    numeric_keys = [
        "update", "total_updates", "episode_count", "reward", "coverage", "steps", "new_free",
        "invalid_goals", "collisions", "policy_loss", "value_loss", "entropy", "approx_kl",
        "clip_frac", "entropy_coef", "lr", "best_eval_coverage", "best_eval_reward",
    ]
    for row in rows:
        for key in numeric_keys:
            if key in row:
                row[key] = float_or_nan(row[key])
    return rows


def group_by_run(rows: Sequence[Dict[str, object]]):
    grouped = defaultdict(list)
    for row in rows:
        grouped[str(row.get("run", "unknown"))].append(row)
    return grouped


def moving_average(values: np.ndarray, window: int) -> np.ndarray:
    if window <= 1 or len(values) < 2:
        return values
    window = min(window, len(values))
    kernel = np.ones(window, dtype=np.float64)
    # divide by how many real samples fall inside the window: a plain mode="same" convolution zero-pads the ends and
    # drags the first/last window//2 points toward 0 (a finished run looked like it collapsed on its last update)
    sums = np.convolve(np.asarray(values, dtype=np.float64), kernel, mode="same")
    counts = np.convolve(np.ones(len(values), dtype=np.float64), kernel, mode="same")
    return sums / counts


def numeric_xy(rows: Sequence[Dict[str, object]], mode: str, y_key: str):
    filtered = [r for r in rows if r.get("mode") == mode]
    xs, ys = [], []
    for r in filtered:
        x = float_or_nan(r.get("update"))
        y = float_or_nan(r.get(y_key))
        if not math.isnan(x) and not math.isnan(y):
            xs.append(x)
            ys.append(y)
    if not xs:
        return np.asarray([]), np.asarray([])
    order = np.argsort(xs)
    return np.asarray(xs, dtype=float)[order], np.asarray(ys, dtype=float)[order]


def plot_metric(rows: Sequence[Dict[str, object]], mode: str, y_key: str, out_path: Path, smooth: int = 1, ylabel: str | None = None):
    grouped = group_by_run(rows)
    any_data = False
    fig = plt.figure(figsize=(9, 5))
    ax = fig.add_subplot(111)
    for run, run_rows in grouped.items():
        xs, ys = numeric_xy(run_rows, mode, y_key)
        if len(xs) == 0:
            continue
        any_data = True
        ys_plot = moving_average(ys, smooth) if mode == "train" else ys
        ax.plot(xs, ys_plot, label=run)
    if not any_data:
        plt.close(fig)
        return False
    ax.set_xlabel("update")
    ax.set_ylabel(ylabel or y_key)
    ax.set_title(f"{mode}: {y_key}")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=160)
    plt.close(fig)
    return True


def plot_two_train_metrics(rows: Sequence[Dict[str, object]], y1: str, y2: str, out_path: Path, smooth: int = 1):
    grouped = group_by_run(rows)
    any_data = False
    fig = plt.figure(figsize=(9, 5))
    ax = fig.add_subplot(111)
    for run, run_rows in grouped.items():
        for key, linestyle in ((y1, "-"), (y2, "--")):
            xs, ys = numeric_xy(run_rows, "train", key)
            if len(xs) == 0:
                continue
            any_data = True
            ax.plot(xs, moving_average(ys, smooth), linestyle=linestyle, label=f"{run}:{key}")
    if not any_data:
        plt.close(fig)
        return False
    ax.set_xlabel("update")
    ax.set_ylabel("count")
    ax.set_title(f"train: {y1} and {y2}")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=160)
    plt.close(fig)
    return True


def summarize(rows: Sequence[Dict[str, object]]) -> Dict[str, object]:
    summary: Dict[str, object] = {}
    for run, run_rows in group_by_run(rows).items():
        train_rows = sorted([r for r in run_rows if r.get("mode") == "train"], key=lambda r: float_or_nan(r.get("update")))
        eval_rows = sorted([r for r in run_rows if r.get("mode") == "eval"], key=lambda r: float_or_nan(r.get("update")))
        item: Dict[str, object] = {
            "num_train_rows": len(train_rows),
            "num_eval_rows": len(eval_rows),
            "source_files": sorted({str(r.get("source", "")) for r in run_rows if r.get("source")}),
        }
        if train_rows:
            last = train_rows[-1]
            last10 = train_rows[-10:]
            item.update({
                "last_train_update": int_or_none(last.get("update")),
                "last_train_reward": float_or_nan(last.get("reward")),
                "last_train_coverage": float_or_nan(last.get("coverage")),
                "last10_train_reward_mean": float(np.nanmean([float_or_nan(r.get("reward")) for r in last10])),
                "last10_train_coverage_mean": float(np.nanmean([float_or_nan(r.get("coverage")) for r in last10])),
                "last10_invalid_goals_mean": float(np.nanmean([float_or_nan(r.get("invalid_goals")) for r in last10])),
                "last10_collisions_mean": float(np.nanmean([float_or_nan(r.get("collisions")) for r in last10])),
            })
        if eval_rows:
            best_cov = max(eval_rows, key=lambda r: (-math.inf if math.isnan(float_or_nan(r.get("coverage"))) else float_or_nan(r.get("coverage")), float_or_nan(r.get("reward"))))
            best_reward = max(eval_rows, key=lambda r: -math.inf if math.isnan(float_or_nan(r.get("reward"))) else float_or_nan(r.get("reward")))
            final_eval = eval_rows[-1]
            item.update({
                "best_eval_coverage": float_or_nan(best_cov.get("coverage")),
                "best_eval_coverage_update": int_or_none(best_cov.get("update")),
                "best_eval_coverage_reward": float_or_nan(best_cov.get("reward")),
                "best_eval_reward": float_or_nan(best_reward.get("reward")),
                "best_eval_reward_update": int_or_none(best_reward.get("update")),
                "final_eval_coverage": float_or_nan(final_eval.get("coverage")),
                "final_eval_reward": float_or_nan(final_eval.get("reward")),
                "final_eval_steps": float_or_nan(final_eval.get("steps")),
            })
        summary[run] = item
    return summary


def write_summary_files(summary: Dict[str, object], out_dir: Path) -> None:
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = []
    for run, item in summary.items():
        lines.append(f"[{run}]")
        for key, value in item.items():
            if key == "source_files":
                continue
            lines.append(f"  {key}: {value}")
        lines.append("")
    (out_dir / "summary.txt").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="*", help="metrics.csv, log file, run dir, or logs/runs directory. Defaults to runs.")
    parser.add_argument("--out-dir", default="analysis_outputs", help="Directory for summary files and PNG plots.")
    parser.add_argument("--smooth", type=int, default=7, help="Moving-average window for train curves.")
    args = parser.parse_args()

    paths = discover_inputs(args.inputs)
    if not paths:
        raise SystemExit("No metrics.csv or .log files found. Run training first or pass explicit paths.")
    rows = load_rows(paths)
    if not rows:
        raise SystemExit("Input files were found, but no recognizable metric rows were parsed.")

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = summarize(rows)
    write_summary_files(summary, out_dir)

    plot_specs = [
        ("train", "reward", "train_reward.png", "mean episode reward"),
        ("train", "coverage", "train_coverage.png", "coverage"),
        ("train", "policy_loss", "train_policy_loss.png", "policy loss"),
        ("train", "value_loss", "train_value_loss.png", "value loss"),
        ("train", "entropy", "train_entropy.png", "policy entropy"),
        ("train", "approx_kl", "train_approx_kl.png", "approx KL"),
        ("eval", "reward", "eval_reward.png", "mean eval reward"),
        ("eval", "coverage", "eval_coverage.png", "eval coverage"),
        ("eval", "steps", "eval_steps.png", "eval steps"),
    ]
    written = []
    for mode, key, name, ylabel in plot_specs:
        if plot_metric(rows, mode, key, out_dir / name, smooth=args.smooth, ylabel=ylabel):
            written.append(name)
    if plot_two_train_metrics(rows, "invalid_goals", "collisions", out_dir / "train_invalid_collisions.png", smooth=args.smooth):
        written.append("train_invalid_collisions.png")

    print(f"Parsed {len(rows)} metric rows from {len(paths)} file(s).")
    print(f"Output directory: {out_dir}")
    print("Written plots:", ", ".join(written) if written else "none")


if __name__ == "__main__":
    main()
