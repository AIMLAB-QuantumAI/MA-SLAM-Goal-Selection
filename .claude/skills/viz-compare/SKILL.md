---
name: viz-compare
description: Render and compare active-SLAM episodes across the trained policy and the frontier-greedy and random baselines in one shot, using visualize_episode.py, then tabulate final coverage/reward/steps from each summary.json and list the GIFs. Use when the user wants to see how the learned policy behaves, compare it against baselines, sanity-check a checkpoint, or produce side-by-side episode GIFs.
---

# viz-compare — trained vs frontier vs random, side by side

Wraps [visualize_episode.py](../../../visualize_episode.py) to roll out the same task under three
policies and summarize them together.

## Steps

1. **Pick the Python** (same env as training — needs `numba`; not the Store stub).
2. **Pick the checkpoint** for the `trained` policy (default
   `checkpoints/best_masked_ippo_frontier.pth`); confirm it exists. The `frontier` and `random`
   baselines need no checkpoint.
3. **Run the helper** from repo root (runs all three and prints a comparison table):
   ```bash
   python .claude/skills/viz-compare/run_compare.py \
       --checkpoint checkpoints/best_masked_ippo_frontier.pth \
       --steps 100 --out-root visualizations/compare
   ```
   Pass `--seed` to align episodes across policies, `--no-gif` to skip GIFs for speed.
4. **Report** the printed table (final coverage / reward / steps per policy) and the per-policy
   output dirs (`visualizations/compare/{trained,frontier,random}/`), each with `episode.gif`,
   `final_map.png`, `trajectory.csv`, `summary.json`.

If you prefer to run the underlying commands directly, the equivalents are:

```bash
python visualize_episode.py --policy trained --checkpoint <ckpt> --gif --out-dir visualizations/compare/trained
python visualize_episode.py --policy frontier --gif --out-dir visualizations/compare/frontier
python visualize_episode.py --policy random   --gif --out-dir visualizations/compare/random
```
