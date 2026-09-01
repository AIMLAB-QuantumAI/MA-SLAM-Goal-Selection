---
name: train-run
description: Launch a root-sim training run (python train.py) for this active-SLAM RL repo with sensible presets — seeds, spawn mode (random/clustered), update budget — and standardized run naming, then report the resulting runs/<name>_<timestamp>/ output directory. Use when the user wants to start/queue training, run a quick smoke train, compare seeds or spawn modes, or kick off a sweep of the masked-IPPO policy.
---

# train-run — launch a standardized training run

Wraps the root 2D-sim trainer [train.py](../../../train.py). Full CLI is in
[README.md](../../../README.md); this skill picks good defaults and reports where output landed.

## Steps

1. **Pick the Python.** Root sim needs `numba`. Use a Python that has the
   `requirements.txt` deps + numba (NOT the Windows Store `python` stub; NOT necessarily
   `env_isaaclab`). Confirm with the user if unsure which interpreter.
2. **Choose preset from the request:**
   - *smoke* — `--total-updates 5 --eval-interval 5` (just verify it runs / produces a run dir).
   - *short* — `--total-updates 2000 --eval-interval 25` (README default).
   - *coordination* — add `--spawn-mode clustered` (harder; tests dispersion).
   - *seed sweep* — run the chosen preset once per seed in `--seed {0,1,2,...}`.
3. **Build the command(s).** Base form:
   ```bash
   python train.py --total-updates <N> --eval-interval <K> [--spawn-mode random|clustered] [--seed <S>] [--no-cuda]
   ```
   For a sweep, emit one command per seed; do not parallelize unless the user asks (GPU contention).
4. **Run** (foreground for smoke; for long runs, run in background and tell the user how to follow
   `runs/<...>/train.log`).
5. **Report** the created `runs/<run_name>_<timestamp>/` path and confirm `metrics.csv`,
   `metrics.jsonl`, `config.json`, and `checkpoints/best_masked_ippo_frontier.pth` appear.

## Notes

- Default `run_name` is `masked_ippo_frontier`; outputs also copy a legacy log to `logs/`.
- After training, suggest `/analyze-run` to plot curves and `/viz-compare` to inspect behavior.
- For the Isaac Lab low-level task instead, this skill does **not** apply — use
  `python isaac_marl\scripts\train.py --task Isaac-ActiveSLAM-LowLevel-MARL-Direct-v0 ...`
  under `conda activate env_isaaclab` (see `AGENTS.md`).
