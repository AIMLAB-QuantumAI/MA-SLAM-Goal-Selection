"""TASK-188 analysis: aggregate the communication-stress campaign (exploratory, validation maps).

Nominal P/B0/R1 rows are the gate-3 pre-calibration rows (TASK180_gate3_precalibration_20261111), which the
TASK-188 harness reproduced exactly for R1 (training seed 7) and for P (training seed 29), 3/3 pairs each;
nominal R1AB and every stressed row come from the campaign roots. Averaging follows the pre-registration: D95
is averaged over training seeds first, then over the 15 selection seeds (pairs). Intervals are pair bootstraps
stratified by map (10,000 resamples), conditional on the three training seeds; each statistic has its own
generator seeded by (188, crc32(statistic name)). Additions after the independent audit (TASK-188 s.10):
transport-signature checks per level, distinct-episode counts, and censoring sensitivity (complete-case pairs,
censored D95 replaced by twice the horizon).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import zlib

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
GATE3 = ROOT / "results/active_exploration/posttraining/TASK180_gate3_precalibration_20261111"
CAMPAIGN = ROOT / "results/active_exploration/posttraining/TASK188_comm_stress_20261117"
CAMPAIGN_A4 = ROOT / "results/active_exploration/posttraining/TASK188_comm_stress_A4_20261117"  # section 8
LEVELS = ("nominal", "rate1e5", "rate1e4", "loss30")
CONDS = ("P", "B0", "R1", "R1AB", "A4")
TS = (7, 13, 29)
B = 10000


def rows(level: str, cond: str, ts: int):
    if level == "nominal" and cond not in ("R1AB", "A4"):
        f = GATE3 / f"trainseed_{ts}" / cond / "results.jsonl"
    else:
        d = (CAMPAIGN_A4 if cond == "A4" else CAMPAIGN) / level / f"trainseed_{ts}" / cond
        ident = d / "identity.json"
        if not ident.is_file() or json.loads(ident.read_text(encoding="utf-8")).get("status") != "COMPLETE":
            return None
        if not (d / "stress.json").is_file():   # same completeness rule as comm_stress_campaign.done()
            return None
        f = d / "results.jsonl"
    out = {}
    for line in f.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        out[r["seed"]] = r
    return out


def table(level, cond):
    """{seed: {'d95': mean over training seeds, ...}} or None if any training seed is missing."""
    per = [rows(level, cond, ts) for ts in TS]
    if any(p is None for p in per):
        return None
    seeds = sorted(per[0])
    out = {}
    for s in seeds:
        rs = [p[s] for p in per]
        tr = [r["information"].get("transport", {}) for r in rs]
        gen = [t.get("bytes_generated", 0) for t in tr]
        dlv = [t.get("bytes_delivered_unique", 0) for t in tr]
        if len({(r["map_id"], r["spawn_seed"]) for r in rs}) != 1:
            raise RuntimeError(f"{level}/{cond} seed {s}: map or spawn differs across training seeds")
        drops = [set((t.get("drop_reasons") or {}).keys()) for t in tr]
        qw = [(t.get("queue_wait_ticks") or {}).get("mean", 0.0) for t in tr]
        out[s] = {"d95": float(np.mean([r["d95"] for r in rs])), "censored": sum(r["censored"] for r in rs),
                  # 2H sensitivity (pre-registration 4.4 iii): a censored episode counts as twice the horizon
                  "d95_2h": float(np.mean([2 * r["d95"] if r["censored"] else r["d95"] for r in rs])),
                  "key": (rs[0]["map_id"], rs[0]["spawn_seed"]),
                  "distinct": len({(r["d95"], (r["information"].get("transport") or {}).get("bytes_generated"))
                                   for r in rs}),
                  # independent evidence that the override reached the episodes (TASK-188 audit A)
                  "signature": {"loss_drops": all("loss" in x for x in drops),
                                "no_loss_drops": not any("loss" in x for x in drops),
                                "queue_wait_min": float(min(qw)), "queue_wait_max": float(max(qw))},
                  "map": rs[0]["map_family"], "coverage": float(np.mean([r["coverage"] for r in rs])),
                  "delivered_ratio": float(np.mean([d / g if g else np.nan for d, g in zip(dlv, gen)])),
                  "retries": float(np.mean([t.get("retry_count", 0) for t in tr])),
                  "queue_wait_mean": float(np.mean([(t.get("queue_wait_ticks") or {}).get("mean", np.nan) for t in tr])),
                  "latency_mean": float(np.mean([(t.get("end_to_end_latency_ticks") or {}).get("mean", np.nan) for t in tr])),
                  "collisions_per_decision": float(np.mean([r["collisions_per_decision"] for r in rs]))}
    return out


def signature_ok(level: str, t: dict) -> bool:
    """Transport statistics must show the level that was requested: 'loss' drops in every loss30 episode and
    in no other level; mean queueing delay above 2 ticks in every rate-limited episode and below 2 otherwise
    (observed: nominal at most 0.44, rate1e5 at least 2.93; the first threshold of 5 was a guess, see TASK-188 s.10)."""
    for v in t.values():
        g = v["signature"]
        if level == "loss30" and not g["loss_drops"]:
            return False
        if level != "loss30" and not g["no_loss_drops"]:
            return False
        if level.startswith("rate") and g["queue_wait_min"] <= 2.0:
            return False
        if not level.startswith("rate") and g["queue_wait_max"] >= 2.0:
            return False
    return True


def boot(stat, seeds, maps, key):
    # One generator per statistic, seeded by (188, crc32(key)), so an interval does not depend on which other
    # conditions happen to be present when the script runs.
    rng = np.random.default_rng([188, zlib.crc32(key.encode())])
    seeds = np.asarray(seeds)
    strata = {m: seeds[np.asarray(maps) == m] for m in sorted(set(maps))}
    vals = np.empty(B)
    for b in range(B):
        idx = np.concatenate([rng.choice(v, size=len(v), replace=True) for v in strata.values()])
        vals[b] = stat(idx)
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(CAMPAIGN / "analysis.json"))
    args = ap.parse_args()
    T = {(lv, c): table(lv, c) for lv in LEVELS for c in CONDS}
    summary = {}
    for (lv, c), t in T.items():
        if t is None:
            continue
        seeds_t = sorted(t)
        summary[f"{lv}/{c}"] = {
            "mean_d95": float(np.mean([v["d95"] for v in t.values()])),
            "ci95_mean_d95": boot(lambda idx: float(np.mean([t[s]["d95"] for s in idx])), seeds_t,
                                  [t[s]["map"] for s in seeds_t], f"mean:{lv}/{c}"),
            "censored_episodes": int(sum(v["censored"] for v in t.values())),
            "episodes": 3 * len(t),
            # deterministic configurations (R1, R1AB without loss) repeat the same episode for every training
            # seed; this counts the episodes that actually differ (TASK-188 audit F)
            "distinct_episodes": int(sum(v["distinct"] for v in t.values())),
            "signature_ok": signature_ok(lv, t),
            "mean_coverage": float(np.mean([v["coverage"] for v in t.values()])),
            "delivered_ratio": float(np.nanmean([v["delivered_ratio"] for v in t.values()])),
            "retries_per_episode": float(np.mean([v["retries"] for v in t.values()])),
            "queue_wait_ticks_mean": float(np.nanmean([v["queue_wait_mean"] for v in t.values()])),
            "latency_ticks_mean": float(np.nanmean([v["latency_mean"] for v in t.values()])),
            "collisions_per_decision": float(np.mean([v["collisions_per_decision"] for v in t.values()])),
            "per_map_d95": {m: float(np.mean([v["d95"] for v in t.values() if v["map"] == m]))
                            for m in sorted({v["map"] for v in t.values()})},
        }
    comps = {}
    for lv in LEVELS:
        for a, b in (("P", "R1"), ("P", "B0"), ("P", "R1AB"), ("R1AB", "R1"), ("A4", "P"), ("A4", "R1")):
            ta, tb = T.get((lv, a)), T.get((lv, b))
            if ta is None or tb is None:
                continue
            seeds = sorted(ta)
            maps = [ta[s]["map"] for s in seeds]
            da = {s: ta[s]["d95"] for s in seeds}
            db = {s: tb[s]["d95"] for s in seeds}
            diff = lambda idx: float(np.mean([da[s] - db[s] for s in idx]))
            entry = {"mean_diff": diff(seeds), "ci95": boot(diff, seeds, maps, f"diff:{lv}:{a}-{b}"),
                     "ratio": float(np.mean(list(da.values())) / np.mean(list(db.values())))}
            if any(ta[s]["censored"] or tb[s]["censored"] for s in seeds):
                # censoring sensitivity (pre-registration 4.4 ii and iii)
                ha = {s: ta[s]["d95_2h"] for s in seeds}
                hb = {s: tb[s]["d95_2h"] for s in seeds}
                d2 = lambda idx: float(np.mean([ha[s] - hb[s] for s in idx]))
                entry["imputed_2H"] = {"mean_diff": d2(seeds), "ci95": boot(d2, seeds, maps, f"diff2h:{lv}:{a}-{b}")}
                cc = [s for s in seeds if not ta[s]["censored"] and not tb[s]["censored"]]
                entry["complete_case"] = {"n_pairs": len(cc),
                                          "mean_diff": float(np.mean([da[s] - db[s] for s in cc])) if cc else None}
            comps[f"{lv}: {a}-{b}"] = entry
        if lv == "nominal":
            continue
        for a, b in (("P", "R1"), ("P", "R1AB"), ("P", "B0"), ("R1AB", "R1"), ("A4", "R1")):
            need = [(lv, a), ("nominal", a), (lv, b), ("nominal", b)]
            if any(T.get(k) is None for k in need):
                continue
            al, an, bl, bn = (T[k] for k in need)
            seeds = sorted(al)
            maps = [al[s]["map"] for s in seeds]

            def inc(idx, x_l, x_n):
                return float(np.mean([x_l[s]["d95"] for s in idx]) / np.mean([x_n[s]["d95"] for s in idx]) - 1.0)

            stat = lambda idx: inc(idx, al, an) - inc(idx, bl, bn)
            entry = {"increase_a": inc(seeds, al, an), "increase_b": inc(seeds, bl, bn),
                     "diff": stat(seeds), "ci95": boot(stat, seeds, maps, f"inc:{lv}:{a}-{b}")}
            if any(x[s]["censored"] for x in (al, an, bl, bn) for s in seeds):
                def inc2(idx, x_l, x_n):
                    return float(np.mean([x_l[s]["d95_2h"] for s in idx]) / np.mean([x_n[s]["d95_2h"] for s in idx]) - 1.0)
                s2 = lambda idx: inc2(idx, al, an) - inc2(idx, bl, bn)
                entry["imputed_2H"] = {"increase_a": inc2(seeds, al, an), "increase_b": inc2(seeds, bl, bn),
                                       "diff": s2(seeds), "ci95": boot(s2, seeds, maps, f"inc2h:{lv}:{a}-{b}")}
            comps[f"{lv}: increase({a}) - increase({b})"] = entry
    out = {"task": "TASK-188", "status": "exploratory (validation maps)", "bootstrap": {"resamples": B, "rng": "default_rng([188, crc32(statistic key)])",
           "unit": "selection-seed pair, stratified by map"}, "summary": summary, "comparisons": comps,
           "missing": [f"{lv}/{c}" for (lv, c), t in T.items() if t is None]}
    Path(args.out).write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    for k, v in summary.items():
        print(f"{k:16s} D95 {v['mean_d95']:7.1f}  cens {v['censored_episodes']:2d}/{v['episodes']} "
              f"(distinct {v['distinct_episodes']:2d}) sig {'ok' if v['signature_ok'] else 'FAIL'}  "
              f"deliv {v['delivered_ratio']:.3f}  retry {v['retries_per_episode']:7.1f}  "
              f"coll/dec {v['collisions_per_decision']:.2f}")
    for k, v in comps.items():
        print(k, {kk: (round(vv, 3) if isinstance(vv, float) else [round(x, 3) for x in vv]) for kk, vv in v.items()})
    print("missing:", out["missing"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
