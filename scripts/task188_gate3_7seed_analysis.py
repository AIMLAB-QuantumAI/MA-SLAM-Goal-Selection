"""Appendix B.3 decision for the seven-seed gate-3 pre-calibration (validation only, TASK-188).

R_val = sum over pairs of D95(P) / sum of D95(B0), after averaging the training seeds per pair (section 5).
Sign per seed = mean over the 15 pairs of D95(B0) - D95(P) > 0 (the proposal is faster).
B.3: futile if R_val > 0.60 or fewer than 6 of 7 seeds have the proposal faster.
B.5 sensitivity layer: only seeds whose both producers are ADMISSIBLE (reported side by side, never instead).
With --seeds 7 13 29 the script must reproduce TASK-180's analysis.json (R_val 0.4202, delta 156.8).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OLD = ROOT / "results/active_exploration/posttraining/TASK180_gate3_precalibration_20261111"
NEW = ROOT / "results/active_exploration/posttraining/TASK188_gate3_7seed_20261117"


def rows(ts: int, cond: str):
    base = OLD if ts in (7, 13, 29) else NEW
    d = base / f"trainseed_{ts}" / cond
    ident = json.loads((d / "identity.json").read_text(encoding="utf-8"))
    if ident.get("status") != "COMPLETE":
        raise RuntimeError(f"{d} not COMPLETE")
    return {json.loads(l)["seed"]: json.loads(l) for l in (d / "results.jsonl").read_text(encoding="utf-8").splitlines()}


def decide(seeds):
    B = {ts: rows(ts, "B0") for ts in seeds}
    P = {ts: rows(ts, "P") for ts in seeds}
    R = {ts: rows(ts, "R1") for ts in seeds}
    pairs = sorted(B[seeds[0]])
    dB = {s: float(np.mean([B[ts][s]["d95"] for ts in seeds])) for s in pairs}
    dP = {s: float(np.mean([P[ts][s]["d95"] for ts in seeds])) for s in pairs}
    dR = {s: float(np.mean([R[ts][s]["d95"] for ts in seeds])) for s in pairs}
    per_seed = {}
    for ts in seeds:
        diff = float(np.mean([B[ts][s]["d95"] - P[ts][s]["d95"] for s in pairs]))
        per_seed[str(ts)] = {"mean_B0": float(np.mean([B[ts][s]["d95"] for s in pairs])),
                             "mean_P": float(np.mean([P[ts][s]["d95"] for s in pairs])),
                             "mean_diff_B0_minus_P": diff, "proposal_faster": diff > 0,
                             "censored_B0": sum(B[ts][s]["censored"] for s in pairs),
                             "censored_P": sum(P[ts][s]["censored"] for s in pairs)}
    r_val = sum(dP.values()) / sum(dB.values())
    n_pos = sum(v["proposal_faster"] for v in per_seed.values())
    # B.3 fixes the rule only for the seven-seed primary analysis (and 3/3 for the original three seeds);
    # any other subset (the B.5 sensitivity layer) is descriptive and gets no futility verdict.
    need = {7: 6, 3: 3}.get(len(seeds))
    return {"seeds": list(seeds), "R_val": r_val, "delta_bar": float(np.mean([dB[s] - dP[s] for s in pairs])),
            "mean_B0": float(np.mean(list(dB.values()))), "mean_P": float(np.mean(list(dP.values()))),
            "mean_R1": float(np.mean(list(dR.values()))), "ratio_P_over_R1": sum(dP.values()) / sum(dR.values()),
            "n_positive": int(n_pos), "required_positive": need,
            "futile": (bool(r_val > 0.60 or n_pos < need) if need is not None else "descriptive only"),
            "per_seed": per_seed}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[7, 13, 29, 31, 37, 41, 43])
    ap.add_argument("--out")
    a = ap.parse_args()
    res = {"primary_all_seeds": decide(a.seeds)}
    if len(a.seeds) == 7:
        # B.5: seeds 41 and 43 have an ensemble_ucb producer judged not admissible (TASK-183)
        adm = [s for s in a.seeds if s not in (41, 43)]
        res["sensitivity_admissible_only"] = decide(adm)
        res["sensitivity_note"] = "B.5 layer: seeds with both producers ADMISSIBLE; reported alongside, never instead"
    if a.out:
        Path(a.out).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    for k, v in res.items():
        if isinstance(v, dict):
            print(k, "R_val %.4f delta %.2f pos %d/%d futile %s P/R1 %.3f" % (
                v["R_val"], v["delta_bar"], v["n_positive"], len(v["seeds"]), v["futile"], v["ratio_P_over_R1"]))
            for ts, e in v["per_seed"].items():
                print("   ", ts, "B0 %.1f P %.1f diff %+.1f cens %d/%d" % (e["mean_B0"], e["mean_P"],
                      e["mean_diff_B0_minus_P"], e["censored_B0"], e["censored_P"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
