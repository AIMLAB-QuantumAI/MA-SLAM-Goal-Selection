"""Communication-stress evaluation (TASK-188, exploratory, validation maps only).

Runs one condition of ``scripts/task178_heldout_eval.run_condition`` with the producer's transport
configuration replaced by a stressed one. Nothing sealed is edited: the evaluator borrows the keyword
arguments of ``train.make_env(cfg, evaluation=True)``; this module wraps ``train.make_env`` inside its own
process so that the borrowed ``transport_config`` is the stressed copy. Every other field (maps, spawn
stream, sensing, travel, comm range, reward, coordination rules, horizon) is the evaluator's.

Levels (fixed in the TASK-188 protocol before any stressed episode was run):
  nominal   no override (harness-equivalence check against gate-3 rows)
  rate1e5   rate_bps 1e5   (10x below the producer's 1e6 bits per tick)
  rate1e4   rate_bps 1e4   (100x below)
  loss30    loss_probability 0.3 at the nominal rate (exercises acknowledgement and retransmission)

Condition ``R1AB`` (exploratory, not in the pre-registration) is the non-learned local-frontier heuristic
with rules A and B; rule-A re-selection uses the same heuristic over the restricted mask, mirroring how
``P`` re-selects with its own policy. It separates what the rules contribute from what learning
contributes.

Validation role only: the held-out roles are refused here, so this module can never open a test map.
"""
from __future__ import annotations

import os

for _var in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_var, "2")

import argparse  # noqa: E402
import dataclasses  # noqa: E402
import json  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LEVELS = {
    "nominal": {},
    "rate1e5": {"rate_bps": 1.0e5},
    "rate1e4": {"rate_bps": 1.0e4},
    "loss30": {"loss_probability": 0.3},
}
VALIDATION_SEEDS = list(range(20000, 20015))
PRODUCERS = ROOT / "runs/active_exploration/confirmatory_producers.json"
RUN_ROOT = ROOT / "runs/active_exploration/iotj_training"


def producer_for(condition: str, training_seed: int) -> Path:
    reg = json.loads(PRODUCERS.read_text(encoding="utf-8"))
    key = ("ensemble_ucb" if condition in ("P", "A1", "A4") else "none") + f"_s{training_seed}"
    return RUN_ROOT / reg[key]


def install(level: str, condition: str):
    """Patch train.make_env (transport override) and register R1AB; returns the override dict."""
    import train
    from scripts import posttraining_frontier as pf
    from scripts import task178_heldout_eval as ev

    override = dict(LEVELS[level])
    original = train.make_env

    def stressed_make_env(cfg, *args, **kwargs):
        env = original(cfg, *args, **kwargs)
        tc = env._kwargs.get("transport_config")
        if override:
            if tc is None:
                raise RuntimeError("producer env has no transport_config to stress")
            env._kwargs["transport_config"] = dataclasses.replace(tc, **override)
        return env

    train.make_env = stressed_make_env

    if condition == "R1AB":
        ev.CONDITIONS["R1AB"] = ev.Condition(None, "local_frontier", ev.RULES_AB,
                                             "exploratory TASK-188: heuristic with rules A and B")
        base_cls = ev._heldout_env_class()

        def frontier_reselect(obs, mask, aux):
            m = np.asarray(mask, dtype=np.uint8)
            return pf.select_actions(np.asarray(obs), {"action_mask": m})

        class FrontierRuleEnv(base_cls):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                self.set_reselect_fn(frontier_reselect)

        ev._heldout_env_class = lambda: FrontierRuleEnv
    return override


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", required=True, choices=sorted(LEVELS))
    ap.add_argument("--condition", required=True, choices=["B0", "P", "R1", "R1AB", "A4"])
    ap.add_argument("--training-seed", type=int, required=True)
    ap.add_argument("--out-root", required=True)
    ap.add_argument("--seeds", type=int, nargs="*", default=VALIDATION_SEEDS)
    args = ap.parse_args(argv)

    import torch
    torch.set_num_threads(2)
    override = install(args.level, args.condition)
    from scripts import task178_heldout_eval as ev

    out = Path(args.out_root) / args.level / f"trainseed_{args.training_seed}" / args.condition
    producer = producer_for(args.condition, args.training_seed)
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = {"task": "TASK-188", "status": "exploratory", "level": args.level, "transport_override": override,
            "condition": args.condition, "training_seed": args.training_seed, "producer": str(producer),
            "seeds": list(args.seeds), "role": "validation",
            "note": "validation maps were already used for checkpoint selection; nothing here is confirmatory"}
    ev.run_condition(out, producer, args.condition, "validation", list(args.seeds), agents=16,
                     track="density_matched", label=f"stress_{args.level}_ts{args.training_seed}",
                     training_seed=args.training_seed)
    ident = json.loads((out / "identity.json").read_text(encoding="utf-8"))
    applied = (ident.get("official_env_probe") or {}).get("transport_config") or {}
    for k, v in override.items():
        if applied.get(k) != v:
            raise RuntimeError(f"override {k}={v} not applied: {applied.get(k)}")
    meta["applied_transport_config"] = applied
    (out / "stress.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
