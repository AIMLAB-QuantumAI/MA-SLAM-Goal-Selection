"""Summarise rows_p502.jsonl (output of extract_rows.py) per (top, cfg, condition). Read-only."""
import json
import sys
from collections import defaultdict

path = sys.argv[1]
groups = defaultdict(list)
with open(path, "r", encoding="utf-8-sig") as fh:
    for line in fh:
        line = line.strip()
        if line:
            r = json.loads(line)
            groups[(r["top"], r["cfg"], r["cond"])].append(r)


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else float("nan")


print("top cfg cond n | mean_comp min..max | frac_ep_comp>1 | relay_frac | switches | rho_max(min..max) | q_defer/robot_s | "
      "conn_defer/robot_s | summ_defer/robot_s | S/A | dup")
for key in sorted(groups):
    rs = groups[key]
    comps = [r["mean_components"] for r in rs]
    rob_s = [(r["relay_robot_s"] or 0) + (r["direct_robot_s"] or 0) for r in rs]
    q = [r["gate"]["queue"] / s for r, s in zip(rs, rob_s) if s and r["gate"]]
    c = [r["gate"]["connection"] / s for r, s in zip(rs, rob_s) if s and r["gate"]]
    su = [r["gate"]["summary"] / s for r, s in zip(rs, rob_s) if s and r["gate"]]
    sa = [r["budget"]["sum_S"] / r["budget"]["sum_A"] for r in rs if r["budget"] and r["budget"]["sum_A"]]
    rho = [r["rho_hat_max"] for r in rs if r["rho_hat_max"] is not None]
    print(key[0][:14], key[1], key[2], len(rs), "|", f"{mean(comps):.3f} {min(comps):.3f}..{max(comps):.3f}", "|",
          f"{sum(1 for x in comps if x > 1.0000001)}/{len(rs)}", "|",
          f"{mean([r['relay_fraction'] for r in rs]):.3f}", "|", f"{mean([r['mode_switches'] for r in rs]):.2f}", "|",
          f"{min(rho) if rho else float('nan'):.3f}..{max(rho) if rho else float('nan'):.3f}", "|",
          f"{mean(q):.3f}", "|", f"{mean(c):.3f}", "|", f"{mean(su):.3f}", "|", f"{mean(sa):.3f}", "|",
          f"{mean([r['dup'] for r in rs]):.3f}")
