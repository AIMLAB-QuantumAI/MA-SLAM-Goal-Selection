"""Visualize one decentralized Active-SLAM episode.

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
from dataclasses import fields
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from PIL import Image

from env import MultiAgentExplorationEnv
from model import MARLActorCriticMasked
from sim2d import kernels as _kernels
from train import PPOConfig, build_model, flat_to_xy, make_env

GridPos = Tuple[int, int]

AGENT_COLORS = ["tab:blue", "tab:orange", "tab:green", "tab:red", "tab:purple", "tab:brown", "tab:pink", "tab:olive"]


def cfg_from_dict(raw: Dict[str, object]) -> PPOConfig:
    valid = {f.name for f in fields(PPOConfig)}
    kwargs = {k: v for k, v in raw.items() if k in valid}
    return PPOConfig(**kwargs)


def make_env_from_cfg(cfg: PPOConfig) -> MultiAgentExplorationEnv:
    """The exact environment train.py builds for ``cfg`` (docs/large_scale/SPEC_LARGE_SCALE_ENV.md): map tiling,
    obs_mode/local_window, KNN/aux, faults, comm and execution backend all come from the config, so a checkpoint
    trained with any of those enabled evaluates on the environment it was actually trained on, instead of silently
    falling back to the legacy 50x30 single-tile map."""
    return make_env(cfg)


def resolve_checkpoint(spec: str, checkpoints_dir: Path = Path("checkpoints")) -> Path:
    """A checkpoint path from ``spec``: an explicit path, or the shorthand ``"best"``/``"last"``, which picks the
    most recently modified ``checkpoints/{best,last}_*.pth``. train.py always writes under those two fixed names
    (backing up whatever was there before, see nb_utils.backup_checkpoints), so normally there is exactly one match
    for each; the glob only matters if checkpoints from more than one run_name coexist."""
    if spec in ("best", "last"):
        matches = sorted(Path(checkpoints_dir).glob(f"{spec}_*.pth"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not matches:
            raise FileNotFoundError(f"no {spec}_*.pth checkpoint under {checkpoints_dir}")
        return matches[0]
    return Path(spec)


def load_checkpoint(checkpoint_path: Path, device: torch.device) -> Tuple[Any, Dict[str, object], PPOConfig]:
    """The raw checkpoint object, its dict metadata (``{}`` for a bare state_dict checkpoint) and the ``PPOConfig``
    it was trained with (defaults if the checkpoint predates config snapshots)."""
    if not checkpoint_path.exists():
        raise FileNotFoundError(f"Checkpoint not found: {checkpoint_path}")
    checkpoint = torch.load(checkpoint_path, map_location=device)
    meta = checkpoint if isinstance(checkpoint, dict) else {}
    cfg = cfg_from_dict(meta["config"]) if "config" in meta else PPOConfig()
    return checkpoint, meta, cfg


def build_trained_model(env: MultiAgentExplorationEnv, cfg: PPOConfig, checkpoint: Any,
                         device: torch.device) -> MARLActorCriticMasked:
    """The policy network sized for ``env`` (map or local-window input, ``env.aux_dim`` auxiliary input -- the same
    shapes ``train.build_model`` used while training), with the checkpoint's weights loaded."""
    model = build_model(env, cfg).to(device)
    state = checkpoint.get("model_state_dict", checkpoint) if isinstance(checkpoint, dict) else checkpoint
    model.load_state_dict(state)
    model.eval()
    return model


def valid_random_actions(mask: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    actions = []
    for row in mask:
        candidates = np.flatnonzero(row)
        if len(candidates) == 0:
            actions.append(0)
        else:
            actions.append(int(rng.choice(candidates)))
    return np.asarray(actions, dtype=np.int64)


def flat_to_goal_xy(env: MultiAgentExplorationEnv, agent_id: int, flat: int) -> GridPos:
    """Global ``(x, y)`` goal cell for one agent's flat mask index: the map cell in map mode, or the crop cell
    shifted by that agent's position in local mode (mirrors ``env._decode_actions`` / ``sim2d.kernels.crop_to_global``
    -- the mask row is ``local_window**2`` cells centred on the agent there, not the whole map)."""
    if env.obs_mode == "local":
        x, y = _kernels.crop_to_global(env.agent_positions[agent_id], int(flat), env.local_window)
        return int(x), int(y)
    return int(flat) % env.map_width, int(flat) // env.map_width


def decode_goal_xy(env: MultiAgentExplorationEnv, action_flat: np.ndarray) -> List[GridPos]:
    """Global ``(x, y)`` goal cell for every agent's flat action index (batched ``flat_to_goal_xy``, for plotting /
    logging only -- ``env.step`` takes the raw flat indices directly and does this conversion itself internally)."""
    if env.obs_mode == "local":
        gx, gy = _kernels.crop_to_global(env.agent_positions, np.asarray(action_flat), env.local_window)
        return [(int(x), int(y)) for x, y in zip(gx, gy)]
    return flat_to_xy(action_flat, env.map_width)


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
            goal = flat_to_goal_xy(env, agent_id, int(flat))
            gain = float(env._estimate_information_gain(goal))
            path = env._a_star(start, goal)
            distance = float(len(path) - 1) if len(path) > 1 else 0.0
            score = gain - 0.05 * distance
            if score > best_score:
                best_score = score
                best_flat = int(flat)
        actions.append(best_flat)
    return np.asarray(actions, dtype=np.int64)


def trained_actions(model: MARLActorCriticMasked, obs: np.ndarray, mask: np.ndarray, device: torch.device,
                     stochastic: bool, aux: Optional[np.ndarray] = None) -> np.ndarray:
    obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
    mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
    aux_t = torch.as_tensor(aux, dtype=torch.float32, device=device) if aux is not None else None
    with torch.no_grad():
        logits, _ = model(obs_t, mask_t, aux_t)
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
        aux = info.get("aux") if getattr(model, "aux_dim", 0) > 0 else None
        return trained_actions(model, obs, mask, device, stochastic=stochastic, aux=aux)
    raise ValueError(f"Unknown policy: {policy}")


def path_after(env: MultiAgentExplorationEnv, start: GridPos, end: GridPos) -> List[GridPos]:
    """Cells crossed between ``start`` and ``end`` (excluding ``start``), for trajectory plotting.

    One decision can move an agent several cells (up to ``max_travel_per_decision``) along a winding A*-planned
    corridor; a plotted straight line between just the two endpoints can visually cut across a wall corner the
    agent actually walked around, even though ``env.step`` never lets a move land on an occupied cell (a wall move
    is rejected before it happens, see ``resolve_moves`` reason 1 in env.py). Re-planning after the step reproduces
    that corridor: newly revealed cells only ever add information (a cell known free stays free), so the path found
    during the decision is still valid on the post-step map, though a re-plan may pick an equally short alternate
    route where more than one exists -- immaterial for plotting, since either way it never crosses a wall.
    """
    if start == end:
        return []
    path = env._a_star(start, end)
    return [(int(x), int(y)) for x, y in path[1:]] if len(path) > 1 else [end]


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
    parser.add_argument("--steps", type=int, default=None, help="Override max episode steps.")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--spawn-mode", choices=["random", "clustered"], default=None)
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
    cfg.seed = args.seed
    if args.spawn_mode is not None:
        cfg.spawn_mode = args.spawn_mode

    env = make_env_from_cfg(cfg)
    model = build_trained_model(env, cfg, checkpoint_raw, device) if args.policy == "trained" else None
    obs, info = env.reset(seed=args.seed)
    rng = np.random.default_rng(args.seed)
    trajectories: List[List[GridPos]] = [[tuple(map(int, p))] for p in env.agent_positions]
    frame_paths: List[Path] = []
    records: List[Dict[str, object]] = []
    episode_reward = 0.0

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

        obs, rewards, terminated, truncated, info = env.step(action_flat)
        episode_reward += float(np.mean(rewards))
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
        })
        if args.log_every > 0 and (step + 1) % args.log_every == 0:
            r = records[-1]
            print(
                f"step {r['step']:03d}/{cfg.max_episode_steps} | reward {r['mean_reward']:+.3f} | "
                f"epR {r['episode_reward']:+.2f} | coverage {r['coverage']:.3f} | "
                f"invalid {r['invalid_goals']} | collisions {r['collisions']}",
                flush=True,
            )
        if terminated or truncated:
            break

    final_path = out_dir / "final_map.png"
    last_goals = [tuple(map(int, p)) for p in env.agent_positions]
    draw_frame(env, info, last_goals, trajectories, final_path, len(records), episode_reward,
               show_frontiers=args.show_frontiers, mask_agent=args.mask_agent, reveal_gt=args.reveal_gt,
               show_coverage_badge=True)

    save_records(records, out_dir / "trajectory.csv")
    plot_coverage_curve(records, out_dir / "coverage_curve.png")
    gif_duration_ms = max(20, round(BASE_GIF_DURATION_MS / args.speed))
    summary = {
        "policy": args.policy,
        "checkpoint": str(resolved_checkpoint) if resolved_checkpoint is not None else None,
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
