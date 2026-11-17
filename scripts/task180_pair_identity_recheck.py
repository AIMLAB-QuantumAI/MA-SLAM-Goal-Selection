import json, sys
from pathlib import Path
ROOT = Path("C:/AIMLAB/projects/MA-SLAM-Goal-Selection").resolve()
sys.path.insert(0, str(ROOT))
from scripts.task178_heldout_eval import selection_probe, CONDITIONS

producers = json.loads((ROOT/"runs/active_exploration/confirmatory_producers.json").read_text())
run_root = ROOT/"runs/active_exploration/iotj_training"

seeds = [20000, 20001, 20002]
training_seeds = [7, 13, 29]

def producer_for(condition, ts):
    mech = CONDITIONS[condition].mechanism
    if mech is None:
        # R1: per appendix A.2, use that seed's B0 (none) producer as env source
        return producers[f"none_s{ts}"]
    return producers[f"{mech}_s{ts}"]

rows = []
for ts in training_seeds:
    for cond in sorted(CONDITIONS):
        prod = run_root / producer_for(cond, ts)
        probes = selection_probe(prod, cond, "validation", seeds, agents=16, track="density_matched")
        for p in probes:
            p["training_seed_requested"] = ts
            rows.append(p)
            print(ts, cond, p["selection_seed"], p["map_id"], p["map_sha256"][:16], p["spawn_seed"], flush=True)

out = ROOT/"results/active_exploration/posttraining/TASK180_pair_identity_20261111/probes.json"
out.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
print("WROTE", out)
