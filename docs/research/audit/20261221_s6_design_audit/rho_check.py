"""Read-only: robot-seconds of rho_hat per bin for P502 (tune_a, seeds 0 and 1) per condition.
Usage: python -I rho_check.py <maslam_out_root>
"""
import glob
import json
import os
import re
import sys

root = sys.argv[1]
cfg = os.path.join(root, "s5_tune_a_20261218", "s5t_P502", "results", "units")
by_cond = {}
for path in sorted(glob.glob(os.path.join(cfg, "*.jsonl"))):
    m = re.search(r"__s(\d+)__", os.path.basename(path))
    if not m or int(m.group(1)) not in (0, 1):
        continue
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            g = r["gen2"]["share"]
            hist = g["modules"]["rho_hist"]
            by_cond.setdefault(r["link_profile"], []).append(
                (r["map_id"][-6:], r["seed"], g["rho_hat_max"], g["relay_fraction"], hist))

for cond, items in sorted(by_cond.items()):
    print("==", cond)
    for mp, seed, rmax, rf, hist in items:
        total = sum(hist)
        above_hi = sum(hist[25:]) / total if total else 0
        lo_band = sum(hist[20:25]) / total if total else 0
        below_lo = sum(hist[:13]) / total if total else 0
        print(f"  map {mp} seed {seed} rho_max {rmax} relay_frac {rf} t(rho>=0.25) {above_hi:.4f} "
              f"t(0.20..0.25) {lo_band:.4f} t(rho<0.13) {below_lo:.4f}")
