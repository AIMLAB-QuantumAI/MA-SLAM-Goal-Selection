import json, sys
from pathlib import Path
ROOT = Path("C:/AIMLAB/projects/MA-SLAM-Goal-Selection").resolve()
sys.path.insert(0, str(ROOT))
from scripts.task178_heldout_eval import run_condition

producers = json.loads((ROOT/"runs/active_exploration/confirmatory_producers.json").read_text())
run_root = ROOT/"runs/active_exploration/iotj_training"

TS = int(sys.argv[1])
OUT_ROOT = ROOT/"results/active_exploration/posttraining/TASK180_gate3_precalibration_20261111"
seeds = list(range(20000, 20015))

none_prod = run_root / producers[f"none_s{TS}"]
ucb_prod = run_root / producers[f"ensemble_ucb_s{TS}"]

jobs = [
    ("B0", none_prod),
    ("P", ucb_prod),
    ("R1", none_prod),  # appendix A.2: R1 uses that seed's B0 producer as env source
]

for cond, prod in jobs:
    out_dir = OUT_ROOT / f"trainseed_{TS}" / cond
    if out_dir.exists():
        print("SKIP exists", out_dir, flush=True)
        continue
    print("START", TS, cond, prod, flush=True)
    run_condition(out_dir, prod, cond, "validation", seeds, agents=16, track="density_matched",
                  label=f"gate3_ts{TS}", training_seed=TS)
    print("DONE", TS, cond, flush=True)
print("ALL DONE training_seed", TS, flush=True)
