#!/usr/bin/env python3
"""viz-compare helper.

Runs visualize_episode.py for the trained / frontier / random policies and prints a side-by-side
summary parsed from each run's summary.json. Uses the current interpreter (sys.executable) so it
inherits the same numba/torch environment.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
POLICIES = ("trained", "frontier", "random")


def run_policy(policy: str, args, out_dir: Path) -> int:
    cmd = [
        sys.executable, "visualize_episode.py",
        "--policy", policy,
        "--out-dir", str(out_dir),
        "--steps", str(args.steps),
    ]
    if not args.no_gif:
        cmd.append("--gif")
    if args.seed is not None:
        cmd += ["--seed", str(args.seed)]
    if args.spawn_mode:
        cmd += ["--spawn-mode", args.spawn_mode]
    if policy == "trained":
        cmd += ["--checkpoint", args.checkpoint]
    print(f"\n>>> {policy}: {' '.join(cmd)}")
    return subprocess.run(cmd, cwd=REPO).returncode


def pick(d: dict, *needles):
    """Find the first scalar value whose (possibly nested) key contains all needles."""
    flat = {}

    def walk(obj, prefix=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, f"{prefix}{k}.")
        elif isinstance(obj, (int, float)):
            flat[prefix[:-1].lower()] = obj

    walk(d)
    for key, val in flat.items():
        if all(n in key for n in needles):
            return val
    return None


def summarize(out_root: Path) -> None:
    rows = []
    for policy in POLICIES:
        sjson = out_root / policy / "summary.json"
        if not sjson.exists():
            rows.append((policy, "-", "-", "-", "no summary.json"))
            continue
        data = json.loads(sjson.read_text(encoding="utf-8", errors="replace"))
        cov = pick(data, "coverage") or pick(data, "cover")
        rew = pick(data, "reward")
        steps = pick(data, "step") or pick(data, "len")
        gif = out_root / policy / "episode.gif"
        rows.append((policy, _f(cov), _f(rew), _f(steps), "episode.gif" if gif.exists() else "—"))

    width = 76
    print("\n" + "=" * width)
    print(f"{'policy':<10}{'coverage':>12}{'reward':>12}{'steps':>10}   artifact")
    print("-" * width)
    for policy, cov, rew, steps, art in rows:
        print(f"{policy:<10}{cov:>12}{rew:>12}{steps:>10}   {art}")
    print("=" * width)
    print(f"output: {out_root}")


def _f(v) -> str:
    if v is None:
        return "-"
    return f"{v:.3f}" if isinstance(v, float) else str(v)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--checkpoint", default="checkpoints/best_masked_ippo_frontier.pth")
    ap.add_argument("--steps", type=int, default=100)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--spawn-mode", default=None, choices=[None, "random", "clustered"])
    ap.add_argument("--out-root", default="visualizations/compare")
    ap.add_argument("--no-gif", action="store_true")
    args = ap.parse_args()

    out_root = (REPO / args.out_root).resolve()
    for policy in POLICIES:
        rc = run_policy(policy, args, out_root / policy)
        if rc != 0:
            print(f"[viz-compare] WARNING: {policy} exited with code {rc}")
    summarize(out_root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
