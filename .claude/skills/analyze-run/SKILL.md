---
name: analyze-run
description: Parse one or more training runs (runs/*/metrics.csv or legacy logs/*.log) with analyze_logs.py and surface the summary plus the generated learning-curve plots for this active-SLAM RL repo. Use after training, when the user wants to inspect or compare run metrics, plot reward/coverage/loss curves, or check how a run progressed.
---

# analyze-run — summarize and plot training metrics

Wraps [analyze_logs.py](../../../analyze_logs.py), which reads `runs/*/metrics.csv` (and legacy
`logs/*.log`) and writes summaries + learning-curve PNGs.

## Steps

1. **Pick the Python** (same root-sim env used for training).
2. **Choose inputs:**
   - Default (latest/all): no positional args — analyzes `runs/` and `logs/`.
   - Specific run(s): pass one or more run dirs, `metrics.csv` paths, or `.log` files.
3. **Run** from repo root:
   ```bash
   python analyze_logs.py [<run_dir_or_csv> ...] --out-dir analysis_outputs --smooth 7
   ```
   Use a distinct `--out-dir` (e.g. `analysis_compare`) when comparing multiple runs so plots
   don't overwrite the defaults. `--smooth` sets the moving-average window for train curves.
4. **Report:**
   - Print the contents of `analysis_outputs/summary.txt` (and note `summary.json`).
   - List the generated plots (`train_reward.png`, `train_coverage.png`, `eval_coverage.png`,
     `train_policy_loss.png`, `train_invalid_collisions.png`, etc.).
   - Call out anything notable: best eval coverage/reward, invalid-goal/collision trend, whether
     curves are still improving or plateaued.

## Notes

- If a run has no `metrics.csv` (older runs), analyze_logs.py falls back to legacy `logs/*.log`.
- Pair with `/viz-compare` to connect metric trends to actual episode behavior.
