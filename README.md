# Masked Frontier IPPO for Decentralized Active SLAM

This version keeps the assignment constraints:

- decentralized execution: no central goal assignment and no masking of other agents' selected goals;
- RL high-level global planner: shared-parameter IPPO policy selects long-term map goals;
- map-shaped observation: `[num_agents, 5, H, W]` is preserved;
- classical low-level planner: A* executes the selected high-level goal.

## Main algorithmic change

The original code lets PPO choose any of the 1,500 map cells, while A* treats unknown cells as traversable. This version restricts actions to reachable known-free frontier/viewpoint cells with estimated information gain. The mask is a feasibility mask computed from the current known map and current teammate positions already visible in channel 3. It does not use teammate selected goals.

## Files

- `env.py`: environment, LiDAR, frontier/viewpoint action masks, simultaneous movement, reward shaping.
- `model.py`: fully convolutional actor-critic with internal coordinate channels and residual/dilated blocks.
- `train.py`: shared-parameter IPPO with GAE, minibatch PPO, clipped value loss, entropy/lr annealing, evaluation, CSV/JSONL metric logging.
- `visualize_episode.py`: renders an episode as PNG frames, optional GIF, final map, trajectories, coverage/reward curves.
- `analyze_logs.py`: parses `runs/*/metrics.csv` and legacy `logs/*.log`, then writes summaries and learning-curve plots.

## Train

```bash
python train.py --total-updates 2000 --eval-interval 25
```

Harder coordination test:

```bash
python train.py --spawn-mode clustered --total-updates 2500
```

Training now writes:

```text
runs/<run_name>_<timestamp>/
  train.log
  config.json
  metrics.csv
  metrics.jsonl
logs/<run_name>_<timestamp>.log      # legacy text-log copy
checkpoints/best_masked_ippo_frontier.pth
checkpoints/last_masked_ippo_frontier.pth
```

## Visualize an episode

Trained policy:

```bash
python visualize_episode.py \
  --checkpoint checkpoints/best_masked_ippo_frontier.pth \
  --policy trained \
  --gif \
  --show-frontiers \
  --mask-agent 0 \
  --out-dir visualizations/trained_ep
```

Frontier-greedy baseline without a neural checkpoint:

```bash
python visualize_episode.py --policy frontier --steps 100 --gif --out-dir visualizations/frontier_ep
```

Random valid-goal baseline:

```bash
python visualize_episode.py --policy random --steps 100 --gif --out-dir visualizations/random_ep
```

Visualization outputs:

```text
visualizations/<name>/
  frames/step_000.png ...
  episode.gif              # when --gif is passed
  final_map.png
  trajectory.csv
  coverage_curve.png
  reward_curve.png
  summary.json
```

The `--show-frontiers` overlay marks positive information-gain candidate cells. `--mask-agent 0` overlays the actual valid action mask for agent 0. These overlays are for diagnosis and do not change execution.

## Analyze logs

Latest/default runs and logs:

```bash
python analyze_logs.py --out-dir analysis_outputs
```

Specific run or multiple runs:

```bash
python analyze_logs.py runs/masked_ippo_frontier_20260421_120000 runs/masked_ippo_frontier_20260421_130000 --out-dir analysis_compare
```

Analysis outputs:

```text
analysis_outputs/
  summary.json
  summary.txt
  train_reward.png
  train_coverage.png
  train_policy_loss.png
  train_value_loss.png
  train_entropy.png
  train_approx_kl.png
  train_invalid_collisions.png
  eval_reward.png
  eval_coverage.png
  eval_steps.png
```

## Expected qualitative effect

Invalid goals should become nearly zero after action masking. Exploration should improve because the policy no longer wastes probability mass on unreachable, already-known, or non-informative cells. Coordination still emerges implicitly from current teammate positions and distance/overlap penalties, not from a centralized assignment module.
