"""Read-only helper for the S6 design audit.

Reads S5 tuning rows and S5 diagnostic rows (seed 0 or 1 only, never eval*/test*/sealed folders) and prints a few
fields per episode. Run: python -I extract_rows.py <maslam_out_root> <config_dir_glob_substring> ...
No row is modified. Output goes to stdout.
"""
import glob
import json
import os
import re
import sys

root = sys.argv[1]
subs = sys.argv[2:]

FORBIDDEN = re.compile(r"(^|[\\/_])(eval|test)", re.I)


def rows(config_dir):
    units = os.path.join(config_dir, "results", "units")
    for path in sorted(glob.glob(os.path.join(units, "*.jsonl"))):
        name = os.path.basename(path)
        m = re.search(r"__s(\d+)(__|\.)", name)
        if not m or int(m.group(1)) not in (0, 1):
            continue
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield name, json.loads(line)


for top in sorted(os.listdir(root)):
    if FORBIDDEN.search(top):
        continue
    if not top.startswith(("s5_tune_a", "s5_tune_b", "s5_diag")):
        continue
    for cfg in sorted(os.listdir(os.path.join(root, top))):
        if not any(s in cfg for s in subs):
            continue
        cdir = os.path.join(root, top, cfg)
        if not os.path.isdir(cdir):
            continue
        for name, r in rows(cdir):
            g = r.get("gen2", {})
            sh = g.get("share", {})
            print(json.dumps({
                "top": top, "cfg": cfg, "cond": r.get("link_profile"), "map": r.get("map_id", "")[-6:],
                "seed": r.get("seed"), "d95": r.get("d95"), "mean_components": g.get("mean_components"),
                "mean_connected_pairs": g.get("mean_connected_pairs"),
                "relay_fraction": sh.get("relay_fraction"), "relay_robot_s": sh.get("relay_robot_s"),
                "direct_robot_s": sh.get("direct_robot_s"), "mode_switches": sh.get("mode_switches"),
                "rho_hat_max": sh.get("rho_hat_max"), "gate": sh.get("gate_deferrals"),
                "msgs": sh.get("messages"), "relay_messages": sh.get("relay_messages"),
                "direct_messages": sh.get("direct_messages"), "dup": sh.get("duplicate_fraction"),
                "pair_bytes_total": sh.get("pair_bytes_total"), "sync_bytes": sh.get("sync_bytes"),
                "sync_messages": sh.get("sync_messages"),
                "budget": (sh.get("modules") or {}).get("B"),
            }, ensure_ascii=True))
