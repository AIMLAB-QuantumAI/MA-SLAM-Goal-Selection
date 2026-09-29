"""Multi-axis episode comparison sweep (docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md).

Runs one fixed policy (a checkpoint, or the rule-based ``frontier``/``random`` baselines) over a grid of
(agent count x fault preset x map size) cells, ``--seeds-per-cell`` seeds each, to completion (no training, no
gradient updates), and writes per-episode + per-cell aggregate statistics. Entirely headless: it imports
``episode_runtime`` (not ``visualize_episode``), which never imports matplotlib.

Output layout, under ``--out-dir/--tag`` (default ``results/compare_episodes/<policy>_<timestamp>``):
  grid.json       -- the grid, seed count, policy/checkpoint, execution_mode, git commit hash, start time
  episodes.jsonl  -- one line per (cell, seed): raw per-episode metrics, including ``scaling_term_sums`` (the
                     episode-summed, already team-scaled team total of each ``env.TEAM_SCALING_ELIGIBLE_TERMS``
                     entry -- ``env.py``'s ``track_scaling_terms`` instrumentation, docs/large_scale/
                     SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md section 7). Comparing this across an
                     ``--agent-counts`` sweep is the cross-N invariance check that ``mean(rewards)`` alone cannot do.
  summary.json    -- one entry per cell: mean/std/min/max of the core metrics + underpowered/high_variance flags
  summary.csv     -- summary.json flattened to a table (stdlib csv, no pandas)

    python scripts/compare_episodes.py --checkpoint best --agent-counts 4,16,64 \
        --fault-presets none,shutdown_light,actuator_light --map-tiles 1x1,3x3,5x5 --seeds-per-cell 10
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402
import torch  # noqa: E402

from env import TEAM_SCALING_ELIGIBLE_TERMS  # noqa: E402
from episode_runtime import (  # noqa: E402
    build_trained_model,
    load_checkpoint,
    make_env_from_cfg,
    path_after,
    resolve_checkpoint,
    select_actions,
)
from sim2d import presets as _presets  # noqa: E402
from sim2d.maps import tiled_shape  # noqa: E402
from train import PPOConfig  # noqa: E402

UNDERPOWERED_THRESHOLD = 5.0      # cell-wide expected fault events below this are flagged (fault_preset != "none" only)
HIGH_VARIANCE_CV = 0.15           # coverage's coefficient of variation (std/mean) above this is flagged


# --------------------------------------------------------------------------------------------------------------- grid
def _parse_int_list(text: str, name: str) -> List[int]:
    try:
        values = [int(x) for x in text.split(",") if x.strip()]
    except ValueError:
        raise ValueError(f"{name} must be a comma-separated list of integers, got {text!r}") from None
    if not values:
        raise ValueError(f"{name} must name at least one value, got {text!r}")
    for v in values:
        if v < 1:
            raise ValueError(f"{name} entries must be positive, got {v}")
    return values


def _parse_map_tiles(text: str) -> List[Tuple[int, int]]:
    tiles = []
    for token in text.split(","):
        token = token.strip()
        if not token:
            continue
        try:
            tx, ty = token.lower().split("x")
            tx, ty = int(tx), int(ty)
        except ValueError:
            raise ValueError(f"map_tiles entries must look like '5x5', got {token!r}") from None
        if tx < 1 or ty < 1:
            raise ValueError(f"map_tiles entries must be positive, got {token!r}")
        tiles.append((tx, ty))
    if not tiles:
        raise ValueError(f"--map-tiles must name at least one tile grid, got {text!r}")
    return tiles


def _parse_fault_presets(text: str) -> List[str]:
    names = [x.strip() for x in text.split(",") if x.strip()]
    if not names:
        raise ValueError(f"--fault-presets must name at least one preset, got {text!r}")
    unknown = sorted(set(names) - set(_presets.FAULT_PRESET_NAMES))
    if unknown:
        raise ValueError(f"unknown fault preset(s) {unknown}; available: {list(_presets.FAULT_PRESET_NAMES)}")
    return names


@dataclass
class GridCell:
    agent_count: int
    fault_preset: str
    map_tiles: Tuple[int, int]

    @property
    def key(self) -> str:
        w, h = tiled_shape(self.map_tiles)[1], tiled_shape(self.map_tiles)[0]
        return f"agents={self.agent_count},fault={self.fault_preset},map={w}x{h}"


def build_grid(agent_counts: List[int], fault_presets: List[str], map_tiles: List[Tuple[int, int]]) -> List[GridCell]:
    return [GridCell(a, f, m) for a in agent_counts for f in fault_presets for m in map_tiles]


def expected_fault_events_nominal(agent_count: int, max_episode_steps: int, fault_preset: str) -> float:
    """``agent_count * max_episode_steps * (shutdown_rate + actuator_rate)`` -- a nominal approximation, not the
    exact expectation (ignores caps, protect_last_active and early termination; see the design doc section 0)."""
    cfg = _presets.fault_preset(fault_preset)
    if cfg is None:
        return 0.0
    return agent_count * max_episode_steps * (cfg.shutdown_rate + cfg.actuator_rate)


# --------------------------------------------------------------------------------------------------------- one episode
def run_episode(
    cell: GridCell, seed: int, policy: str, checkpoint_raw: Any, checkpoint_meta: Dict[str, object],
    base_cfg: PPOConfig, device: torch.device, execution_mode: str,
) -> Dict[str, Any]:
    height, width = tiled_shape(cell.map_tiles)
    cfg = PPOConfig(**{**vars(base_cfg), "num_agents": cell.agent_count, "map_tiles_x": cell.map_tiles[0],
                        "map_tiles_y": cell.map_tiles[1], "map_width": width, "map_height": height,
                        "fault_preset": cell.fault_preset, "execution_mode": execution_mode, "seed": seed})
    env = make_env_from_cfg(cfg)
    env.track_scaling_terms = True  # cheap (a few float64[N] arrays/step); lets us verify cross-N team-sum
    # invariance of the scaling-eligible terms directly (docs/large_scale/SPEC_ABLATION_CAMPAIGN_REWARD_COOPERATION.md
    # section 7) instead of mean(rewards), which cannot distinguish a flat team total from one scaling with N.
    model = build_trained_model(env, cfg, checkpoint_raw, device) if policy == "trained" else None
    obs, info = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    n = env.num_agents

    status_counts = np.zeros((n, 3), dtype=np.int64)
    travel_cells = np.zeros(n, dtype=np.int64)
    reconstruction_failed = np.zeros(n, dtype=bool)
    fault_events: List[Dict[str, Any]] = []
    collision_counts = {"wall": 0, "agent": 0, "dynamic": 0}
    episode_reward = 0.0
    collisions_total = 0
    steps = 0
    invalid_goals_total = 0
    scaling_term_sums = {term: 0.0 for term in TEAM_SCALING_ELIGIBLE_TERMS}

    while True:
        action_flat = select_actions(policy, env, obs, info, rng, model, device, stochastic=False)
        start_positions = [(int(p[0]), int(p[1])) for p in env.agent_positions]
        obs, rewards, terminated, truncated, info = env.step(action_flat)
        steps += 1
        # counted after step(), not before: this is the status each decision actually left the fleet in, so a robot
        # shut down by its own last decision is credited that decision instead of never being counted as such
        status_counts[np.arange(n), np.asarray(info["agent_status"])] += 1
        episode_reward += float(np.mean(rewards))
        invalid_goals_total += int(info.get("invalid_goals", 0))
        collisions_total += int(info.get("collisions", 0))
        for k in collision_counts:
            collision_counts[k] += int(info.get("collision_counts", {}).get(k, 0))
        for term, value in info.get("scaling_term_sums", {}).items():
            scaling_term_sums[term] += float(value)
        for ev in info.get("fault_events", []):
            fault_events.append({"step": ev["step"], "agent_id": ev["agent_id"], "kind": str(ev["kind"]), "cause": ev["cause"]})
        end_positions = [(int(p[0]), int(p[1])) for p in env.agent_positions]
        for a in range(n):
            start, end = start_positions[a], end_positions[a]
            if start == end:
                continue
            sub_path = path_after(env, start, end)
            travel_cells[a] += len(sub_path)
            manhattan = abs(end[0] - start[0]) + abs(end[1] - start[1])
            if len(sub_path) == 1 and manhattan > 1:
                reconstruction_failed[a] = True  # path_after fell back to [end]; not a genuine 1-cell move
        if terminated or truncated:
            break

    fleet_lost = bool(info.get("fleet_lost", False))
    outcome = "success" if terminated else ("fleet_lost" if fleet_lost else "truncated_horizon")
    status_fraction = (status_counts / max(steps, 1)).tolist()

    return {
        "cell": cell.key,
        "agent_count": cell.agent_count,
        "fault_preset": cell.fault_preset,
        "map_tiles": f"{cell.map_tiles[0]}x{cell.map_tiles[1]}",
        "seed": seed,
        "policy": policy,
        "checkpoint": str(checkpoint_meta.get("_path", "")) or None,
        "steps": steps,
        "episode_reward": episode_reward,
        "final_coverage": float(info.get("coverage", 0.0)),
        "final_explored_free": int(info.get("explored_free", 0)),
        "total_invalid_goals": invalid_goals_total,
        "total_collisions": collisions_total,
        "collision_counts": collision_counts,
        "outcome": outcome,
        "strict_moves": bool(env.strict_moves),
        "agent_travel_cells_approx": travel_cells.tolist(),
        "path_after_reconstruction_failed": reconstruction_failed.tolist(),
        "agent_status_fraction": status_fraction,
        "expected_fault_events_nominal": expected_fault_events_nominal(cell.agent_count, cfg.max_episode_steps, cell.fault_preset),
        "observed_fault_events": fault_events,
        "scaling_term_sums": scaling_term_sums,
        # episodes terminate as soon as coverage hits target_coverage, and that happens in far fewer steps at higher
        # agent counts -- comparing raw per-episode totals across --agent-counts confounds the scaling-invariance
        # question with this episode-length effect. Dividing by steps controls for it (section 7 interpretation note).
        "scaling_term_sums_per_step": {term: value / max(steps, 1) for term, value in scaling_term_sums.items()},
    }


# ---------------------------------------------------------------------------------------------------------- aggregate
def _stats(values: List[float]) -> Dict[str, float]:
    return {
        "mean": statistics.fmean(values), "std": statistics.pstdev(values) if len(values) > 1 else 0.0,
        "min": min(values), "max": max(values),
    }


def aggregate_cell(cell_key: str, episodes: List[Dict[str, Any]], seeds_per_cell: int) -> Dict[str, Any]:
    coverage = [e["final_coverage"] for e in episodes]
    entry: Dict[str, Any] = {
        "cell": cell_key,
        "n_episodes": len(episodes),
        "coverage": _stats(coverage),
        "episode_reward": _stats([e["episode_reward"] for e in episodes]),
        "steps": _stats([float(e["steps"]) for e in episodes]),
        "invalid_goals": _stats([float(e["total_invalid_goals"]) for e in episodes]),
        "collisions": _stats([float(e["total_collisions"]) for e in episodes]),
        "travel_cells_avg": _stats([float(np.mean(e["agent_travel_cells_approx"])) for e in episodes]),
        "outcomes": {o: sum(1 for e in episodes if e["outcome"] == o) for o in ("success", "truncated_horizon", "fleet_lost")},
        "scaling_term_sums": {
            term: _stats([float(e["scaling_term_sums"][term]) for e in episodes]) for term in TEAM_SCALING_ELIGIBLE_TERMS
        },
        "scaling_term_sums_per_step": {
            term: _stats([float(e["scaling_term_sums_per_step"][term]) for e in episodes])
            for term in TEAM_SCALING_ELIGIBLE_TERMS
        },
    }
    fault_preset = episodes[0]["fault_preset"]
    expected_total = episodes[0]["expected_fault_events_nominal"] * seeds_per_cell
    entry["expected_fault_events_total_nominal"] = expected_total
    # "collision" has no shutdown_rate/actuator_rate at all (it fires from impact_threshold instead), so the nominal
    # rate-based formula is always 0 for it -- that is not evidence of being underpowered, just a formula mismatch;
    # exempt it the same way "none" is exempt. "mixed" has real nonzero rates on top of collision_breakdown, so it
    # keeps the flag (still an incomplete count, but not always-zero).
    entry["underpowered"] = fault_preset not in ("none", "collision") and expected_total < UNDERPOWERED_THRESHOLD
    cov_mean = entry["coverage"]["mean"]
    cv = (entry["coverage"]["std"] / cov_mean) if cov_mean > 0 else 0.0
    entry["high_variance"] = cv > HIGH_VARIANCE_CV
    return entry


def write_summary_csv(summary: List[Dict[str, Any]], path: Path) -> None:
    if not summary:
        return
    rows = []
    for entry in summary:
        row = {"cell": entry["cell"], "n_episodes": entry["n_episodes"], "underpowered": entry["underpowered"],
               "high_variance": entry["high_variance"]}
        for metric in ("coverage", "episode_reward", "steps", "invalid_goals", "collisions", "travel_cells_avg"):
            for stat, value in entry[metric].items():
                row[f"{metric}_{stat}"] = value
        for outcome, count in entry["outcomes"].items():
            row[f"outcome_{outcome}"] = count
        for term, term_stats in entry["scaling_term_sums"].items():
            for stat, value in term_stats.items():
                row[f"scaling_{term}_{stat}"] = value
        for term, term_stats in entry["scaling_term_sums_per_step"].items():
            for stat, value in term_stats.items():
                row[f"scaling_{term}_per_step_{stat}"] = value
        rows.append(row)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


# --------------------------------------------------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--policy", choices=["trained", "frontier", "random"], default="trained")
    parser.add_argument("--checkpoint", default="best", help="'best'/'last' or an explicit path (policy=trained only)")
    parser.add_argument("--agent-counts", default="4,16,64")
    parser.add_argument("--fault-presets", default="none,shutdown_light,actuator_light")
    parser.add_argument("--map-tiles", default="1x1,3x3,5x5")
    parser.add_argument("--seeds-per-cell", type=int, default=10)
    parser.add_argument("--seed-base", type=int, default=0)
    parser.add_argument("--execution-mode", choices=["grid", "kinematic"], default="grid")
    parser.add_argument("--tag", default=None)
    parser.add_argument("--out-dir", default="results/compare_episodes")
    parser.add_argument("--render-worst-n", type=int, default=0,
                         help="after the sweep, re-render the K worst episodes by --render-metric via visualize_episode.py")
    parser.add_argument("--render-metric", default="final_coverage", help="episodes.jsonl field to rank worst-first for --render-worst-n")
    parser.add_argument("--no-cuda", action="store_true")
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    args = build_parser().parse_args(argv)
    if args.seeds_per_cell < 1:
        raise ValueError(f"--seeds-per-cell must be a positive integer, got {args.seeds_per_cell}")
    agent_counts = _parse_int_list(args.agent_counts, "--agent-counts")
    fault_presets = _parse_fault_presets(args.fault_presets)
    map_tiles = _parse_map_tiles(args.map_tiles)
    grid = build_grid(agent_counts, fault_presets, map_tiles)

    device = torch.device("cuda" if (not args.no_cuda and torch.cuda.is_available()) else "cpu")
    checkpoint_raw: Any = None
    checkpoint_meta: Dict[str, object] = {}
    resolved_checkpoint: Optional[Path] = None
    base_cfg = PPOConfig()
    if args.policy == "trained":
        resolved_checkpoint = resolve_checkpoint(args.checkpoint)
        checkpoint_raw, checkpoint_meta, base_cfg = load_checkpoint(resolved_checkpoint, device)
        checkpoint_meta["_path"] = str(resolved_checkpoint)
        if base_cfg.obs_mode == "map" and any(t != (base_cfg.map_tiles_x, base_cfg.map_tiles_y) for t in map_tiles):
            print(f"warning: checkpoint trained obs_mode='map' at map_tiles={base_cfg.map_tiles_x}x"
                  f"{base_cfg.map_tiles_y}; evaluating it at a different map size loads and runs, but "
                  "generalization to that map size has not been separately verified (see "
                  "docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md section 0).", file=sys.stderr)

    tag = args.tag or f"{args.policy}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    out_dir = Path(args.out_dir) / tag
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        commit = None
    grid_meta = {
        "policy": args.policy, "checkpoint": str(resolved_checkpoint) if resolved_checkpoint else None,
        "agent_counts": agent_counts, "fault_presets": fault_presets,
        "map_tiles": [f"{tx}x{ty}" for tx, ty in map_tiles], "seeds_per_cell": args.seeds_per_cell,
        "seed_base": args.seed_base, "execution_mode": args.execution_mode, "n_cells": len(grid),
        "git_commit": commit, "started_at": datetime.now().isoformat(),
    }
    (out_dir / "grid.json").write_text(json.dumps(grid_meta, indent=2), encoding="utf-8")

    episodes_path = out_dir / "episodes.jsonl"
    by_cell: Dict[str, List[Dict[str, Any]]] = {}
    with episodes_path.open("w", encoding="utf-8") as f:
        for cell in grid:
            for i in range(args.seeds_per_cell):
                seed = args.seed_base + i
                episode = run_episode(cell, seed, args.policy, checkpoint_raw, checkpoint_meta, base_cfg, device,
                                       args.execution_mode)
                f.write(json.dumps(episode) + "\n")
                by_cell.setdefault(cell.key, []).append(episode)
            print(f"done: {cell.key} ({args.seeds_per_cell} seeds)")

    summary = [aggregate_cell(key, eps, args.seeds_per_cell) for key, eps in by_cell.items()]
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    write_summary_csv(summary, out_dir / "summary.csv")

    for entry in summary:
        flags = " ".join(f for f, on in (("UNDERPOWERED", entry["underpowered"]), ("HIGH_VARIANCE", entry["high_variance"])) if on)
        print(f"{entry['cell']}: coverage={entry['coverage']['mean']:.3f}±{entry['coverage']['std']:.3f} "
              f"steps={entry['steps']['mean']:.1f} {flags}")

    if args.render_worst_n > 0:
        all_episodes = [e for eps in by_cell.values() for e in eps]
        worst = sorted(all_episodes, key=lambda e: e.get(args.render_metric, 0.0))[: args.render_worst_n]
        print(f"--render-worst-n {args.render_worst_n}: re-rendering via visualize_episode.py is not wired up for "
              "non-default agent counts/fault presets/map sizes yet (visualize_episode.py has no such CLI overrides "
              "-- see docs/large_scale/SPEC_EPISODE_COMPARISON_FRAMEWORK.md section 3.5/6 item 11). Worst episodes:")
        for e in worst:
            print(f"  {e['cell']} seed={e['seed']} {args.render_metric}={e.get(args.render_metric)}")

    print(f"Outputs written to: {out_dir}")


if __name__ == "__main__":
    main()
