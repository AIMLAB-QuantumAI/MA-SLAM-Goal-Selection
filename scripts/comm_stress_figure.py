"""TASK-188 figure: mean D95 per communication level and configuration (vector PDF for the manuscript).

Grouped bars, one group per communication level, one bar per configuration, 95% pair-bootstrap interval
as a thin error bar. Identity is carried by color, hatch, and the legend (palette slots 1, 2, 7, 3, 4 in bar order pass the
validator's CVD and normal-vision checks; two slots are below 3:1 contrast, so hatching is the secondary
encoding). Values are
also printed in the manuscript table, so the figure needs no number on every bar.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGN = ROOT / "results/active_exploration/posttraining/TASK188_comm_stress_20261117"
LEVELS = [("nominal", "Nominal"), ("rate1e5", "Rate/10"), ("rate1e4", "Rate/100"), ("loss30", "Loss 0.3")]
CONDS = [("B0", "B0 (learned, greedy)", "#2a78d6", ""),
         ("P", "P (proposed)", "#eb6834", "//"),
         ("A4", "A4 (P, cycle-breaking)", "#6250d6", "\\\\"),
         ("R1", "R1 (frontier heuristic)", "#1baf7a", ".."),
         ("R1AB", "R1+AB", "#eda100", "xx")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--analysis", default=str(CAMPAIGN / "analysis.json"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--log", action="store_true", help="log-scale y axis")
    args = ap.parse_args()
    s = json.loads(Path(args.analysis).read_text(encoding="utf-8"))["summary"]
    plt.rcParams.update({"font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
                         "font.size": 8, "axes.linewidth": 0.6, "pdf.fonttype": 42})
    fig, ax = plt.subplots(figsize=(3.5, 2.5))
    width = 0.16
    for j, (c, label, color, hatch) in enumerate(CONDS):
        xs, ys, lo, hi = [], [], [], []
        for i, (lv, _) in enumerate(LEVELS):
            v = s.get(f"{lv}/{c}")
            if v is None:
                continue
            xs.append(i + (j - (len(CONDS) - 1) / 2) * width)
            ys.append(v["mean_d95"])
            lo.append(v["mean_d95"] - v["ci95_mean_d95"][0])
            hi.append(v["ci95_mean_d95"][1] - v["mean_d95"])
        ax.bar(xs, ys, width=width * 0.9, color=color, edgecolor="white", linewidth=0.4, hatch=hatch,
               label=label, zorder=2)
        ax.errorbar(xs, ys, yerr=[lo, hi], fmt="none", ecolor="#333333", elinewidth=0.6, capsize=1.5, zorder=3)
    ax.set_xticks(range(len(LEVELS)))
    ax.set_xticklabels([n for _, n in LEVELS])
    ax.set_ylabel(r"Mean $D_{95}$ (decisions)")
    if args.log:
        from matplotlib.ticker import FixedLocator, NullLocator, ScalarFormatter
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(FixedLocator([50, 100, 200, 500, 1000]))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.yaxis.set_major_formatter(ScalarFormatter())
        ax.set_ylim(40, 1500)
    ax.grid(axis="y", color="#dddddd", linewidth=0.5, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, fontsize=7, ncol=2, loc="lower center", bbox_to_anchor=(0.5, 1.0),
              handlelength=1.6, columnspacing=1.0)
    fig.tight_layout(pad=0.3)
    fig.savefig(args.out)
    print("saved", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
