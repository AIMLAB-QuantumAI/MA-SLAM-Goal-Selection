"""Visualize one decentralized Active-SLAM episode.

Examples:
  python visualize_episode.py --checkpoint checkpoints/best_masked_ippo_frontier.pth --policy trained --gif
  python visualize_episode.py --policy frontier --steps 80 --out-dir viz_frontier
  python visualize_episode.py --policy random --seed 3 --show-frontiers --mask-agent 0
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import fields
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from PIL import Image

from env import MultiAgentExplorationEnv
from model import MARLActorCriticMasked
from train import PPOConfig, flat_to_xy

GridPos = Tuple[int, int]

AGENT_COLORS = ["tab:blue", "tab:orange", "tab:green", "tab:red", "tab:purple", "tab:brown", "tab:pink", "tab:olive"]


def cfg_from_dict(raw: Dict[str, object]) -> PPOConfig:
    valid = {f.name for f in fields(PPOConfig)}
    kwargs = {k: v for k, v in raw.items() if k in valid}
    return PPOConfig(**kwargs)


def make_env_from_cfg(cfg: PPOConfig, spawn_mode: Optional[str] = None) -> MultiAgentExplorationEnv:
    return MultiAgentExplorationEnv(
        num_agents=cfg.num_agents,
        map_width=cfg.map_width,
        map_height=cfg.map_height,
        max_episode_steps=cfg.max_episode_steps,
        target_coverage=cfg.target_coverage,
        spawn_mode=spawn_mode or cfg.spawn_mode,
    )


def load_model(checkpoint_path: Path, device: torch.device) -> Tuple[MARLActorCriticMasked, PPOConfig, Dict[str, object]]:
    if not checkpoint_path.exists():
        raise FileNotFoundError(f"Checkpoint not found: {checkpoint_path}")
    checkpoint = torch.load(checkpoint_path, map_location=device)
    if isinstance(checkpoint, dict) and "config" in checkpoint:
        cfg = cfg_from_dict(checkpoint["config"])
    else:
        cfg = PPOConfig()
    model = MARLActorCriticMasked(cfg.map_width, cfg.map_height, cfg.hidden_dim).to(device)
    state = checkpoint.get("model_state_dict", checkpoint) if isinstance(checkpoint, dict) else checkpoint
    model.load_state_dict(state)
    model.eval()
    return model, cfg, checkpoint if isinstance(checkpoint, dict) else {}


def valid_random_actions(mask: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    actions = []
    for row in mask:
        candidates = np.flatnonzero(row)
        if len(candidates) == 0:
            actions.append(0)
        else:
            actions.append(int(rng.choice(candidates)))
    return np.asarray(actions, dtype=np.int64)


def frontier_greedy_actions(env: MultiAgentExplorationEnv, mask: np.ndarray) -> np.ndarray:
    """Independent greedy frontier/viewpoint baseline.

    This deliberately does not mask teammate-selected goals. Each agent only uses
    the shared map, its current position, and current teammate positions through
    the same feasible mask definition exposed by the environment.
    """
    actions: List[int] = []
    for agent_id, row in enumerate(mask):
        candidates = np.flatnonzero(row)
        if len(candidates) == 0:
            actions.append(0)
            continue
        start = tuple(map(int, env.agent_positions[agent_id]))
        best_flat = int(candidates[0])
        best_score = -float("inf")
        # A full scan is fine for 50x30 maps and visualization use.
        for flat in candidates:
            x = int(flat) % env.map_width
            y = int(flat) // env.map_width
            goal = (x, y)
            gain = float(env._estimate_information_gain(goal))
            path = env._a_star(start, goal)
            distance = float(len(path) - 1) if len(path) > 1 else 0.0
            score = gain - 0.05 * distance
            if score > best_score:
                best_score = score
                best_flat = int(flat)
        actions.append(best_flat)
    return np.asarray(actions, dtype=np.int64)


def trained_actions(model: MARLActorCriticMasked, obs: np.ndarray, mask: np.ndarray, device: torch.device, stochastic: bool) -> np.ndarray:
    obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
    mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
    with torch.no_grad():
        logits, _ = model(obs_t, mask_t)
        if stochastic:
            dist = torch.distributions.Categorical(logits=logits)
            actions = dist.sample()
        else:
            actions = torch.argmax(logits, dim=-1)
    return actions.cpu().numpy().astype(np.int64)


def select_actions(
    policy: str,
    env: MultiAgentExplorationEnv,
    obs: np.ndarray,
    info: Dict[str, object],
    rng: np.random.Generator,
    model: Optional[MARLActorCriticMasked],
    device: torch.device,
    stochastic: bool,
) -> np.ndarray:
    mask = np.asarray(info["action_mask"], dtype=bool)
    if policy == "random":
        return valid_random_actions(mask, rng)
    if policy == "frontier":
        return frontier_greedy_actions(env, mask)
    if policy == "trained":
        if model is None:
            raise ValueError("policy='trained' requires a checkpoint/model")
        return trained_actions(model, obs, mask, device, stochastic=stochastic)
    raise ValueError(f"Unknown policy: {policy}")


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
        mask = np.asarray(info["action_mask"], dtype=bool)[mask_agent].reshape(env.map_height, env.map_width)
        my, mx = np.where(mask)
        if len(mx) > 0:
            ax.scatter(mx, my, s=10, marker="s", facecolors="none", edgecolors="yellow", alpha=0.55, label=f"valid mask a{mask_agent}")

    for agent_id, path in enumerate(trajectories):
        color = AGENT_COLORS[agent_id % len(AGENT_COLORS)]
        if len(path) >= 2:
            xs = [p[0] for p in path]
            ys = [p[1] for p in path]
            ax.plot(xs, ys, linewidth=1.6, color=color, alpha=0.8)
        x, y = map(int, env.agent_positions[agent_id])
        ax.scatter([x], [y], s=90, marker="o", color=color, edgecolors="black", linewidths=1.0, label=f"agent {agent_id}")
        if agent_id < len(goals_xy):
            gx, gy = goals_xy[agent_id]
            ax.scatter([gx], [gy], s=120, marker="*", color=color, edgecolors="black", linewidths=0.8)
            ax.plot([x, gx], [y, gy], linestyle=":", linewidth=1.0, color=color, alpha=0.6)

    coverage = float(info.get("coverage", 0.0))
    ax.set_title(f"step={step} | coverage={coverage:.3f} | ep_reward={episode_reward:.2f}")
    ax.set_xlim(-0.5, env.map_width - 0.5)
    ax.set_ylim(env.map_height - 0.5, -0.5)
    ax.set_xticks(np.arange(-0.5, env.map_width, 5), minor=False)
    ax.set_yticks(np.arange(-0.5, env.map_height, 5), minor=False)
    ax.grid(True, which="major", linewidth=0.25, alpha=0.25)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=140)
    plt.close(fig)


def write_gif(frame_paths: Sequence[Path], gif_path: Path, duration_ms: int = 220) -> None:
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
    parser.add_argument("--checkpoint", default="checkpoints/best_masked_ippo_frontier.pth", help="Checkpoint path for trained policy.")
    parser.add_argument("--policy", choices=["trained", "frontier", "random"], default="trained")
    parser.add_argument("--out-dir", default="visualizations/episode", help="Output directory.")
    parser.add_argument("--steps", type=int, default=None, help="Override max episode steps.")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--spawn-mode", choices=["random", "clustered"], default=None)
    parser.add_argument("--stochastic", action="store_true", help="Sample trained policy instead of greedy argmax.")
    parser.add_argument("--gif", action="store_true", help="Also write episode.gif from saved frames.")
    parser.add_argument("--no-frames", action="store_true", help="Do not keep individual PNG frames. GIF/final plots are still written.")
    parser.add_argument("--show-frontiers", action="store_true", help="Overlay cells with positive estimated information gain.")
    parser.add_argument("--mask-agent", type=int, default=None, help="Overlay valid action mask for one agent id.")
    parser.add_argument("--reveal-gt", action="store_true", help="Show hidden ground-truth walls in gray for debugging/teaching figures.")
    parser.add_argument("--no-cuda", action="store_true")
    args = parser.parse_args()

    device = torch.device("cuda" if (not args.no_cuda and torch.cuda.is_available()) else "cpu")
    out_dir = Path(args.out_dir)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    model = None
    checkpoint_meta: Dict[str, object] = {}
    if args.policy == "trained":
        model, cfg, checkpoint_meta = load_model(Path(args.checkpoint), device)
    else:
        cfg = PPOConfig(seed=args.seed)

    if args.steps is not None:
        cfg.max_episode_steps = int(args.steps)
    cfg.seed = args.seed
    if args.spawn_mode is not None:
        cfg.spawn_mode = args.spawn_mode

    env = make_env_from_cfg(cfg, spawn_mode=args.spawn_mode)
    obs, info = env.reset(seed=args.seed)
    rng = np.random.default_rng(args.seed)
    trajectories: List[List[GridPos]] = [[tuple(map(int, p))] for p in env.agent_positions]
    frame_paths: List[Path] = []
    records: List[Dict[str, object]] = []
    episode_reward = 0.0

    for step in range(cfg.max_episode_steps):
        action_flat = select_actions(args.policy, env, obs, info, rng, model, device, stochastic=args.stochastic)
        goals_xy = flat_to_xy(action_flat, env.map_width)
        frame_path = frames_dir / f"step_{step:03d}.png"
        draw_frame(
            env, info, goals_xy, trajectories, frame_path, step, episode_reward,
            show_frontiers=args.show_frontiers, mask_agent=args.mask_agent, reveal_gt=args.reveal_gt,
        )
        frame_paths.append(frame_path)

        obs, rewards, terminated, truncated, info = env.step(goals_xy)
        episode_reward += float(np.mean(rewards))
        for agent_id, pos in enumerate(env.agent_positions):
            trajectories[agent_id].append(tuple(map(int, pos)))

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
        })
        if terminated or truncated:
            break

    final_path = out_dir / "final_map.png"
    last_goals = [tuple(map(int, p)) for p in env.agent_positions]
    draw_frame(env, info, last_goals, trajectories, final_path, len(records), episode_reward,
               show_frontiers=args.show_frontiers, mask_agent=args.mask_agent, reveal_gt=args.reveal_gt)

    save_records(records, out_dir / "trajectory.csv")
    plot_coverage_curve(records, out_dir / "coverage_curve.png")
    summary = {
        "policy": args.policy,
        "checkpoint": str(args.checkpoint) if args.policy == "trained" else None,
        "seed": args.seed,
        "spawn_mode": cfg.spawn_mode,
        "steps": len(records),
        "episode_reward": episode_reward,
        "final_coverage": float(info.get("coverage", 0.0)),
        "final_explored_free": int(info.get("explored_free", 0)),
        "free_space_total": int(info.get("free_space_total", 0)),
        "total_invalid_goals": int(sum(int(r["invalid_goals"]) for r in records)),
        "total_collisions": int(sum(int(r["collisions"]) for r in records)),
        "checkpoint_eval_stats": checkpoint_meta.get("eval_stats", {}) if checkpoint_meta else {},
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.gif:
        write_gif(frame_paths + [final_path], out_dir / "episode.gif")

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
