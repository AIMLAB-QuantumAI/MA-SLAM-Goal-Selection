"""Visualize one decentralized Active-SLAM episode.

By default the episode is NOT cut off at a fixed step count: it runs until coverage reaches target_coverage,
until a coverage plateau is detected (--stop-on-plateau, on by default), or until it hits the --max-steps safety
cap (default 2000) -- whichever comes first. This matters for large maps with few agents, where a short fixed
length would cut the replay off long before exploration is actually finished (or has clearly stalled). Pass
--steps for the old fixed-length behavior.

Examples:
  python visualize_episode.py --checkpoint best --policy trained --gif
  python visualize_episode.py --checkpoint checkpoints/best_masked_ippo_frontier.pth --policy trained --gif --speed 2.0 --log-every 5
  python visualize_episode.py --policy frontier --steps 80 --out-dir viz_frontier
  python visualize_episode.py --policy random --seed 3 --show-frontiers --mask-agent 0
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from PIL import Image

from env import MultiAgentExplorationEnv
from episode_runtime import (
    GridPos,
    build_trained_model,
    cfg_from_dict,
    decode_goal_xy,
    flat_to_goal_xy,
    frontier_greedy_actions,
    load_checkpoint,
    make_env_from_cfg,
    path_after,
    resolve_checkpoint,
    select_actions,
    trained_actions,
    valid_random_actions,
)
from sim2d import kernels as _kernels
from sim2d import presets as _presets
from sim2d.maps import tiled_shape
from train import PPOConfig

AGENT_COLORS = ["tab:blue", "tab:orange", "tab:green", "tab:red", "tab:purple", "tab:brown", "tab:pink", "tab:olive"]
LEGEND_MAX_AGENTS = 16  # beyond this a per-agent legend no longer fits beside the map


class DecisionProbe:
    """Per-agent results of the last decision that ``env.py`` computes but does not put in ``info``:

    - ``discovered``: the agent's share of the cells revealed (free or wall) -- a cell swept by ``c`` agents in the
      same micro-step counts ``1 / c`` for each (``DecisionOutcome.discovery_share``, the base of the individual
      discovery reward), so the shares of all agents add up to the step's ``new_free + new_obstacles``;
    - ``moved``: micro-steps in which the agent changed cell (``DecisionOutcome.moved_counts``).

    Read by wrapping the private ``_execute_decision`` of this one env instance, so env.py stays untouched.
    ``available`` is False (and both arrays stay zero) on an env that has no such method.
    """

    def __init__(self, env: MultiAgentExplorationEnv) -> None:
        self.discovered = np.zeros(env.num_agents, dtype=np.float64)
        self.moved = np.zeros(env.num_agents, dtype=np.int64)
        self.available = callable(getattr(env, "_execute_decision", None))
        if self.available:
            inner = env._execute_decision

            def probe(paths, path_len, rewards):
                outcome = inner(paths, path_len, rewards)
                self.discovered = np.asarray(outcome.discovery_share, dtype=np.float64).copy()
                self.moved = np.asarray(outcome.moved_counts, dtype=np.int64).copy()
                return outcome

            env._execute_decision = probe

    def clear(self) -> None:
        self.discovered = np.zeros_like(self.discovered)
        self.moved = np.zeros_like(self.moved)


def tick_step(extent_cells: int, max_labels: int = 12) -> int:
    """Smallest of 5/10/20/25/50/100/... cells giving at most ``max_labels`` labelled ticks along ``extent_cells``."""
    for step in (5, 10, 20, 25, 50, 100, 200, 250, 500):
        if extent_cells / step <= max_labels:
            return step
    return int(np.ceil(extent_cells / max_labels))


def map_rgb(env: MultiAgentExplorationEnv, reveal_gt: bool = False) -> np.ndarray:
    h, w = env.map_height, env.map_width
    img = np.zeros((h, w, 3), dtype=np.float32)
    # Unknown, known free, known occupied.
    img[env.global_map == env.UNKNOWN] = np.array([0.84, 0.84, 0.84])
    img[env.global_map == env.FREE] = np.array([1.00, 1.00, 1.00])
    img[env.global_map == env.OCCUPIED] = np.array([0.08, 0.08, 0.08])
    if reveal_gt:
        hidden_walls = (env.gt_map == env.OCCUPIED) & (env.global_map == env.UNKNOWN)
        img[hidden_walls] = np.array([0.55, 0.55, 0.55])
    return img


def draw_frame(
    env: MultiAgentExplorationEnv,
    info: Dict[str, object],
    goals_xy: Sequence[GridPos],
    trajectories: Sequence[List[GridPos]],
    out_path: Path,
    step: int,
    episode_reward: float,
    show_frontiers: bool = False,
    mask_agent: Optional[int] = None,
    reveal_gt: bool = False,
    show_coverage_badge: bool = False,
    title: Optional[str] = None,
) -> None:
    fig = plt.figure(figsize=(10, 6))
    ax = fig.add_subplot(111)
    ax.imshow(map_rgb(env, reveal_gt=reveal_gt), origin="upper", interpolation="nearest")

    if show_frontiers:
        ig = env._estimate_ig_map()
        fy, fx = np.where(ig > 0)
        if len(fx) > 0:
            ax.scatter(fx, fy, s=8, marker=".", c="cyan", alpha=0.45, label="IG>0 candidate")

    if mask_agent is not None:
        mask = np.asarray(info["action_mask"], dtype=bool)[mask_agent].reshape(env.action_height, env.action_width)
        my, mx = np.where(mask)
        if len(mx) > 0:
            if env.obs_mode == "local":
                # the mask is a local_window crop centred on the agent -- shift crop cells to global map coordinates
                mx, my = _kernels.crop_to_global(env.agent_positions[mask_agent], my * env.action_width + mx, env.local_window)
            ax.scatter(mx, my, s=10, marker="s", facecolors="none", edgecolors="yellow", alpha=0.55, label=f"valid mask a{mask_agent}")

    for agent_id, path in enumerate(trajectories):
        color = AGENT_COLORS[agent_id % len(AGENT_COLORS)]
        if len(path) >= 2:
            xs = [p[0] for p in path]
            ys = [p[1] for p in path]
            ax.plot(xs, ys, linewidth=1.6, color=color, alpha=0.8)
        x, y = map(int, env.agent_positions[agent_id])
        label = f"agent {agent_id}" if env.num_agents <= LEGEND_MAX_AGENTS else None
        ax.scatter([x], [y], s=90, marker="o", color=color, edgecolors="black", linewidths=1.0, label=label)
        if agent_id < len(goals_xy):
            gx, gy = goals_xy[agent_id]
            ax.scatter([gx], [gy], s=120, marker="*", color=color, edgecolors="black", linewidths=0.8)
            ax.plot([x, gx], [y, gy], linestyle=":", linewidth=1.0, color=color, alpha=0.6)

    coverage = float(info.get("coverage", 0.0))
    agents_note = f" | {env.num_agents} agents" if env.num_agents > LEGEND_MAX_AGENTS else ""
    ax.set_title(title or f"step={step} | coverage={coverage:.3f} | ep_reward={episode_reward:.2f}{agents_note}")
    ax.set_xlim(-0.5, env.map_width - 0.5)
    ax.set_ylim(env.map_height - 0.5, -0.5)
    # labelled ticks on whole cells, few enough to stay readable on a 246x146 map; the faint 5-cell grid is kept as
    # unlabelled minor ticks on the cell boundaries
    step_cells = tick_step(max(env.map_width, env.map_height))
    ax.set_xticks(np.arange(0, env.map_width, step_cells))
    ax.set_yticks(np.arange(0, env.map_height, step_cells))
    ax.set_xticks(np.arange(-0.5, env.map_width, 5), minor=True)
    ax.set_yticks(np.arange(-0.5, env.map_height, 5), minor=True)
    ax.tick_params(which="minor", length=0)
    ax.grid(True, which="minor", linewidth=0.25, alpha=0.25)
    if ax.get_legend_handles_labels()[0]:
        ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8)
    if show_coverage_badge:
        # anchored in axes fraction coords (not data coords), so it stays top-right whatever the map size; the
        # legend lives outside the axes (bbox_to_anchor above), so this never overlaps it.
        ax.text(
            0.99, 0.99, f"Explored: {coverage * 100:.1f}%",
            transform=ax.transAxes, ha="right", va="top", fontsize=13, fontweight="bold", color="black",
            bbox=dict(boxstyle="round,pad=0.35", facecolor="white", edgecolor="black", alpha=0.85),
        )
    fig.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


BASE_GIF_DURATION_MS = 220  # per-frame display time at --speed 1.0 (the previous, fixed value)


def write_gif(frame_paths: Sequence[Path], gif_path: Path, duration_ms: int = BASE_GIF_DURATION_MS) -> None:
    if not frame_paths:
        return
    images = [Image.open(p).convert("RGB") for p in frame_paths]
    images[0].save(gif_path, save_all=True, append_images=images[1:], duration=duration_ms, loop=0)
    for im in images:
        im.close()


def plot_coverage_curve(records: Sequence[Dict[str, object]], out_path: Path) -> None:
    steps = [int(r["step"]) for r in records]
    coverages = [float(r["coverage"]) for r in records]
    rewards = [float(r["mean_reward"]) for r in records]

    fig = plt.figure(figsize=(8, 4.5))
    ax = fig.add_subplot(111)
    ax.plot(steps, coverages, label="coverage")
    ax.set_xlabel("step")
    ax.set_ylabel("coverage")
    ax.set_title("Episode coverage curve")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(out_path.with_name("coverage_curve.png"), dpi=160)
    plt.close(fig)

    fig = plt.figure(figsize=(8, 4.5))
    ax = fig.add_subplot(111)
    ax.plot(steps, rewards, label="mean step reward")
    ax.set_xlabel("step")
    ax.set_ylabel("mean reward")
    ax.set_title("Episode reward curve")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(out_path.with_name("reward_curve.png"), dpi=160)
    plt.close(fig)


def save_records(records: Sequence[Dict[str, object]], path: Path) -> None:
    if not records:
        return
    fieldnames = list(records[0].keys())
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(records)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default="best",
                         help="Checkpoint path for trained policy, or the shorthand 'best'/'last' "
                              "(most recently modified checkpoints/{best,last}_*.pth).")
    parser.add_argument("--policy", choices=["trained", "frontier", "random"], default="trained")
    parser.add_argument("--out-dir", default="visualizations/episode", help="Output directory.")
    parser.add_argument("--steps", type=int, default=None,
                         help="Fixed max episode steps, overriding both the checkpoint's own value and --max-steps. "
                              "Use this for a short, deterministic-length replay; leave it unset to let the episode "
                              "run until coverage reaches target_coverage or --stop-on-plateau detects no further "
                              "progress (recommended for large maps/low agent counts, where a fixed short length "
                              "cuts the replay off before exploration is actually done -- see --max-steps).")
    parser.add_argument("--max-steps", type=int, default=2000,
                         help="Hard safety cap on episode length used when --steps is not given (default 2000; "
                              "never shrinks below the checkpoint's own trained episode length). The episode "
                              "normally ends well before this, either via target_coverage or --stop-on-plateau.")
    parser.add_argument("--no-stop-on-plateau", dest="stop_on_plateau", action="store_false", default=True,
                         help="Disable early stopping on a coverage plateau; run until target_coverage/fleet_lost/"
                              "--max-steps instead (by default, plateau detection is on -- see --plateau-window/"
                              "--plateau-eps).")
    parser.add_argument("--plateau-window", type=int, default=100,
                         help="Number of steps to look back for --stop-on-plateau (default 100).")
    parser.add_argument("--plateau-eps", type=float, default=0.005,
                         help="Minimum coverage gain required over --plateau-window steps to NOT count as a "
                              "plateau (default 0.005 = 0.5 percentage points).")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--spawn-mode", choices=["random", "clustered"], default=None)
    parser.add_argument("--num-agents", type=int, default=None, help="Override the checkpoint's/default agent count.")
    parser.add_argument("--fault-preset", default=None,
                         help=f"Override the fault preset; one of {list(_presets.FAULT_PRESET_NAMES)}.")
    parser.add_argument("--map-tiles", default=None,
                         help="Override the map tile grid, e.g. '3x3' (docs/large_scale/SPEC_LARGE_SCALE_ENV.md "
                              "section 4); resolves to the matching map_width/map_height.")
    parser.add_argument("--stochastic", action="store_true", help="Sample trained policy instead of greedy argmax.")
    parser.add_argument("--gif", action="store_true", help="Also write episode.gif from saved frames.")
    parser.add_argument("--speed", type=float, default=1.0,
                         help="Playback speed multiplier for --gif (2.0 = twice as fast, 0.5 = half speed). "
                              "1.0 reproduces the previous fixed frame duration (220 ms/frame).")
    parser.add_argument("--log-every", type=int, default=0,
                         help="Print a progress line (step, reward, coverage, invalid goals, collisions) every N "
                              "steps while the episode runs (0, the default, disables it).")
    parser.add_argument("--smooth-frames", action="store_true",
                         help="Render one frame per grid cell actually crossed instead of one per decision. A "
                              "decision can move an agent up to max_travel_per_decision cells at once (5 by "
                              "default); without this flag the agent marker jumps straight there in a single "
                              "--gif frame, with this flag it glides through the intermediate cells over several "
                              "frames (frame count varies per decision, so nothing moving still costs one frame).")
    parser.add_argument("--no-frames", action="store_true", help="Do not keep individual PNG frames. GIF/final plots are still written.")
    parser.add_argument("--show-frontiers", action="store_true", help="Overlay cells with positive estimated information gain.")
    parser.add_argument("--mask-agent", type=int, default=None, help="Overlay valid action mask for one agent id.")
    parser.add_argument("--reveal-gt", action="store_true", help="Show hidden ground-truth walls in gray for debugging/teaching figures.")
    parser.add_argument("--no-cuda", action="store_true")
    args = parser.parse_args()
    if not args.speed > 0.0:
        raise ValueError(f"--speed must be positive, got {args.speed}")

    device = torch.device("cuda" if (not args.no_cuda and torch.cuda.is_available()) else "cpu")
    out_dir = Path(args.out_dir)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    checkpoint_raw: Any = None
    checkpoint_meta: Dict[str, object] = {}
    resolved_checkpoint: Optional[Path] = None
    if args.policy == "trained":
        resolved_checkpoint = resolve_checkpoint(args.checkpoint)
        checkpoint_raw, checkpoint_meta, cfg = load_checkpoint(resolved_checkpoint, device)
    else:
        cfg = PPOConfig(seed=args.seed)

    if args.steps is not None:
        cfg.max_episode_steps = int(args.steps)
    else:
        # Default replay length is a generous safety cap, not the target -- the loop below normally ends much
        # earlier via target_coverage or --stop-on-plateau. max() never shrinks a checkpoint that was itself
        # trained with a longer horizon than --max-steps.
        cfg.max_episode_steps = max(cfg.max_episode_steps, int(args.max_steps))
    cfg.seed = args.seed
    if args.spawn_mode is not None:
        cfg.spawn_mode = args.spawn_mode
    if args.num_agents is not None:
        cfg.num_agents = int(args.num_agents)
    if args.fault_preset is not None:
        if args.fault_preset not in _presets.FAULT_PRESET_NAMES:
            raise ValueError(f"--fault-preset must be one of {list(_presets.FAULT_PRESET_NAMES)}, got {args.fault_preset!r}")
        cfg.fault_preset = args.fault_preset
    if args.map_tiles is not None:
        try:
            tx, ty = (int(x) for x in args.map_tiles.lower().split("x"))
        except ValueError:
            raise ValueError(f"--map-tiles must look like '3x3', got {args.map_tiles!r}") from None
        cfg.map_tiles_x, cfg.map_tiles_y = tx, ty
        cfg.map_height, cfg.map_width = tiled_shape((tx, ty))

    env = make_env_from_cfg(cfg)
    model = build_trained_model(env, cfg, checkpoint_raw, device) if args.policy == "trained" else None
    obs, info = env.reset(seed=args.seed)
    rng = np.random.default_rng(args.seed)
    if args.stochastic:
        torch.manual_seed(args.seed)  # trained_actions samples via torch.distributions.Categorical
    trajectories: List[List[GridPos]] = [[tuple(map(int, p))] for p in env.agent_positions]
    frame_paths: List[Path] = []
    records: List[Dict[str, object]] = []
    episode_reward = 0.0
    coverage_history: List[float] = []
    plateau_hit = False
    probe = DecisionProbe(env)

    # the state before the first decision: spawn positions and what their first lidar sweep already revealed
    initial_coverage = float(info.get("coverage", 0.0))
    initial_positions = [[int(p[0]), int(p[1])] for p in env.agent_positions]
    draw_frame(env, info, [], trajectories, out_dir / "initial_map.png", 0, 0.0, reveal_gt=args.reveal_gt,
               show_coverage_badge=True,
               title=f"initial state (after reset, before the first decision) | coverage={initial_coverage:.3f} | "
                     f"{env.num_agents} agents")

    for step in range(cfg.max_episode_steps):
        action_flat = select_actions(args.policy, env, obs, info, rng, model, device, stochastic=args.stochastic)
        goals_xy = decode_goal_xy(env, action_flat)  # global coords, for plotting only -- env.step takes the raw flat indices
        start_positions = [(int(p[0]), int(p[1])) for p in env.agent_positions]
        frame_name = f"step_{step:03d}_00.png" if args.smooth_frames else f"step_{step:03d}.png"
        frame_path = frames_dir / frame_name
        draw_frame(
            env, info, goals_xy, trajectories, frame_path, step, episode_reward,
            show_frontiers=args.show_frontiers, mask_agent=args.mask_agent, reveal_gt=args.reveal_gt,
        )
        frame_paths.append(frame_path)

        probe.clear()
        obs, rewards, terminated, truncated, info = env.step(action_flat)
        episode_reward += float(np.mean(rewards))
        agent_rewards = np.asarray(rewards, dtype=np.float64).reshape(-1)
        agent_status = np.asarray(info.get("agent_status", np.zeros(env.num_agents)), dtype=np.int64).reshape(-1)
        end_positions = [(int(p[0]), int(p[1])) for p in env.agent_positions]
        sub_paths = [path_after(env, start_positions[a], end_positions[a]) for a in range(env.num_agents)]

        if args.smooth_frames:
            # one extra frame per cell actually crossed (the longest-moving agent sets the count; agents that
            # finish earlier just hold their final cell for the remaining frames of this decision).
            n_micro = max((len(p) for p in sub_paths), default=0)
            current = list(start_positions)
            for i in range(n_micro):
                for a in range(env.num_agents):
                    if i < len(sub_paths[a]):
                        current[a] = sub_paths[a][i]
                        trajectories[a].append(current[a])
                env.agent_positions[:] = np.asarray(current, dtype=env.agent_positions.dtype)
                sub_frame_path = frames_dir / f"step_{step:03d}_{i + 1:02d}.png"
                draw_frame(
                    env, info, goals_xy, trajectories, sub_frame_path, step, episode_reward,
                    show_frontiers=args.show_frontiers, mask_agent=args.mask_agent, reveal_gt=args.reveal_gt,
                )
                frame_paths.append(sub_frame_path)
            env.agent_positions[:] = np.asarray(end_positions, dtype=env.agent_positions.dtype)  # exact restore
        else:
            for a in range(env.num_agents):
                trajectories[a].extend(sub_paths[a])

        records.append({
            "step": step + 1,
            "mean_reward": float(np.mean(rewards)),
            "episode_reward": episode_reward,
            "coverage": float(info.get("coverage", 0.0)),
            "explored_free": int(info.get("explored_free", 0)),
            "new_free": int(info.get("new_free", 0)),
            "new_obstacles": int(info.get("new_obstacles", 0)),
            "invalid_goals": int(info.get("invalid_goals", 0)),
            "collisions": int(info.get("collisions", 0)),
            "terminated": bool(terminated),
            "truncated": bool(truncated),
            **{f"agent{a}_x": int(env.agent_positions[a][0]) for a in range(env.num_agents)},
            **{f"agent{a}_y": int(env.agent_positions[a][1]) for a in range(env.num_agents)},
            **{f"goal{a}_x": int(goals_xy[a][0]) for a in range(env.num_agents)},
            **{f"goal{a}_y": int(goals_xy[a][1]) for a in range(env.num_agents)},
            # per agent: this step's reward, share of the revealed cells, micro-steps moved, status (0 ACTIVE,
            # 1 ACTUATOR_FAILED, 2 SHUTDOWN) -- empty discovered/moved when the env has no decision probe
            **{f"agent{a}_reward": round(float(agent_rewards[a]), 6) for a in range(env.num_agents)},
            **{f"agent{a}_discovered": (round(float(probe.discovered[a]), 4) if probe.available else "")
               for a in range(env.num_agents)},
            **{f"agent{a}_moved": (int(probe.moved[a]) if probe.available else "") for a in range(env.num_agents)},
            **{f"agent{a}_status": int(agent_status[a]) for a in range(env.num_agents)},
        })
        coverage_history.append(float(info.get("coverage", 0.0)))
        if (args.stop_on_plateau and not terminated and len(coverage_history) > args.plateau_window
                and coverage_history[-1] - coverage_history[-1 - args.plateau_window] < args.plateau_eps):
            plateau_hit = True
        if args.log_every > 0 and (step + 1) % args.log_every == 0:
            r = records[-1]
            print(
                f"step {r['step']:03d}/{cfg.max_episode_steps} | reward {r['mean_reward']:+.3f} | "
                f"epR {r['episode_reward']:+.2f} | coverage {r['coverage']:.3f} | "
                f"invalid {r['invalid_goals']} | collisions {r['collisions']}"
                + (" | plateaued" if plateau_hit else ""),
                flush=True,
            )
        if terminated or truncated or plateau_hit:
            break

    if terminated:
        stop_reason = "target_coverage"
    elif plateau_hit:
        stop_reason = "coverage_plateau"
    elif info.get("fleet_lost", False):
        stop_reason = "fleet_lost"
    else:
        stop_reason = "max_steps"

    final_path = out_dir / "final_map.png"
    last_goals = [tuple(map(int, p)) for p in env.agent_positions]
    draw_frame(env, info, last_goals, trajectories, final_path, len(records), episode_reward,
               show_frontiers=args.show_frontiers, mask_agent=args.mask_agent, reveal_gt=args.reveal_gt,
               show_coverage_badge=True)

    save_records(records, out_dir / "trajectory.csv")
    np.save(out_dir / "known_map_final.npy", np.asarray(env.global_map, dtype=np.int8))  # -1 wall, 0 unknown, 1 free
    plot_coverage_curve(records, out_dir / "coverage_curve.png")
    gif_duration_ms = max(20, round(BASE_GIF_DURATION_MS / args.speed))
    summary = {
        "policy": args.policy,
        "checkpoint": str(resolved_checkpoint) if resolved_checkpoint is not None else None,
        "seed": args.seed,
        "spawn_mode": cfg.spawn_mode,
        "steps": len(records),
        "stop_reason": stop_reason,
        "num_agents": int(env.num_agents),
        "initial_coverage": initial_coverage,
        "initial_positions": initial_positions,
        "episode_reward": episode_reward,
        "final_coverage": float(info.get("coverage", 0.0)),
        "final_explored_free": int(info.get("explored_free", 0)),
        "free_space_total": int(info.get("free_space_total", 0)),
        "total_invalid_goals": int(sum(int(r["invalid_goals"]) for r in records)),
        "total_collisions": int(sum(int(r["collisions"]) for r in records)),
        "checkpoint_eval_stats": checkpoint_meta.get("eval_stats", {}) if checkpoint_meta else {},
        "gif_speed": args.speed,
        "gif_frame_duration_ms": gif_duration_ms if args.gif else None,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.gif:
        write_gif(frame_paths + [final_path], out_dir / "episode.gif", duration_ms=gif_duration_ms)

    if args.no_frames:
        for p in frame_paths:
            p.unlink(missing_ok=True)
        try:
            frames_dir.rmdir()
        except OSError:
            pass

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Outputs written to: {out_dir}")


if __name__ == "__main__":
    main()
