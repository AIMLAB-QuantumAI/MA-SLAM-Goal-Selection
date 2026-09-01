import argparse
import csv
import json
import logging
import os
import random
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import torch
import torch.nn.functional as F  # kept for convenient custom extensions
import torch.optim as optim

from env import MultiAgentExplorationEnv
from model import MARLActorCriticMasked


@dataclass
class PPOConfig:
    num_agents: int = 4
    map_width: int = 50
    map_height: int = 30
    max_episode_steps: int = 120
    target_coverage: float = 0.95
    spawn_mode: str = "random"  # "clustered" is harder and tests symmetry breaking more clearly.

    total_updates: int = 50000
    rollout_steps: int = 128
    ppo_epochs: int = 4
    minibatch_size: int = 512
    gamma: float = 0.99
    gae_lambda: float = 0.95
    clip_coef: float = 0.20
    value_clip_coef: float = 0.20
    value_loss_coef: float = 0.50
    entropy_coef_start: float = 0.030
    entropy_coef_end: float = 0.006
    lr: float = 3e-4
    max_grad_norm: float = 0.50
    target_kl: float = 0.035

    hidden_dim: int = 96
    eval_interval: int = 25
    num_eval_episodes: int = 5
    seed: int = 7
    cuda: bool = True
    run_name: str = "masked_ippo_frontier"


class RolloutBuffer:
    def __init__(self):
        self.obs = []
        self.masks = []
        self.actions = []
        self.log_probs = []
        self.values = []
        self.rewards = []
        self.dones = []

    def append(self, obs, masks, actions, log_probs, values, rewards, done: bool) -> None:
        self.obs.append(np.asarray(obs, dtype=np.float32))
        self.masks.append(np.asarray(masks, dtype=bool))
        self.actions.append(np.asarray(actions, dtype=np.int64))
        self.log_probs.append(np.asarray(log_probs, dtype=np.float32))
        self.values.append(np.asarray(values, dtype=np.float32))
        self.rewards.append(np.asarray(rewards, dtype=np.float32))
        self.dones.append(float(done))


def setup_logging(run_name: str) -> Tuple[logging.Logger, str]:
    os.makedirs("logs", exist_ok=True)
    os.makedirs("checkpoints", exist_ok=True)
    os.makedirs("runs", exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = os.path.join("runs", f"{run_name}_{timestamp}")
    os.makedirs(run_dir, exist_ok=True)
    run_log_path = os.path.join(run_dir, "train.log")
    legacy_log_path = os.path.join("logs", f"{run_name}_{timestamp}.log")

    logger = logging.getLogger(run_name)
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    for handler in (logging.FileHandler(run_log_path), logging.FileHandler(legacy_log_path), logging.StreamHandler()):
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.propagate = False
    return logger, run_dir


class MetricWriter:
    """CSV/JSONL metric writer for later analysis.

    The text log remains human-readable, while metrics.csv is machine-readable.
    Each row is one training update or one evaluation point.
    """

    FIELDNAMES = [
        "mode", "update", "total_updates", "episode_count", "reward", "coverage", "steps",
        "new_free", "invalid_goals", "collisions", "policy_loss", "value_loss", "entropy",
        "approx_kl", "clip_frac", "entropy_coef", "lr", "best_eval_coverage", "best_eval_reward",
    ]

    def __init__(self, run_dir: str, cfg: PPOConfig):
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        (self.run_dir / "config.json").write_text(json.dumps(asdict(cfg), indent=2, ensure_ascii=False), encoding="utf-8")
        self.csv_path = self.run_dir / "metrics.csv"
        self.jsonl_path = self.run_dir / "metrics.jsonl"
        self._csv_file = self.csv_path.open("w", encoding="utf-8", newline="")
        self._jsonl_file = self.jsonl_path.open("w", encoding="utf-8")
        self._writer = csv.DictWriter(self._csv_file, fieldnames=self.FIELDNAMES)
        self._writer.writeheader()

    def write(self, row: Dict[str, object]) -> None:
        normalized = {key: row.get(key, "") for key in self.FIELDNAMES}
        self._writer.writerow(normalized)
        self._csv_file.flush()
        self._jsonl_file.write(json.dumps(normalized, ensure_ascii=False) + "\n")
        self._jsonl_file.flush()

    def close(self) -> None:
        self._csv_file.close()
        self._jsonl_file.close()


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True


def make_env(cfg: PPOConfig) -> MultiAgentExplorationEnv:
    return MultiAgentExplorationEnv(
        num_agents=cfg.num_agents,
        map_width=cfg.map_width,
        map_height=cfg.map_height,
        max_episode_steps=cfg.max_episode_steps,
        target_coverage=cfg.target_coverage,
        spawn_mode=cfg.spawn_mode,
    )


def flat_to_xy(actions: np.ndarray, width: int) -> List[Tuple[int, int]]:
    return [(int(a) % width, int(a) // width) for a in actions]


def select_actions(model, obs: np.ndarray, mask: np.ndarray, device: torch.device):
    obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
    mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
    with torch.no_grad():
        logits, values = model(obs_t, mask_t)
        dist = torch.distributions.Categorical(logits=logits)
        actions = dist.sample()
        log_probs = dist.log_prob(actions)
    return actions.cpu().numpy(), log_probs.cpu().numpy(), values.squeeze(-1).cpu().numpy()


def compute_gae(buffer: RolloutBuffer, last_values: np.ndarray, cfg: PPOConfig, device: torch.device):
    rewards = torch.as_tensor(np.stack(buffer.rewards), dtype=torch.float32, device=device)
    values = torch.as_tensor(np.stack(buffer.values), dtype=torch.float32, device=device)
    dones = torch.as_tensor(np.asarray(buffer.dones), dtype=torch.float32, device=device)
    last_values_t = torch.as_tensor(last_values, dtype=torch.float32, device=device)
    T, N = rewards.shape
    advantages = torch.zeros((T, N), dtype=torch.float32, device=device)
    last_gae = torch.zeros(N, dtype=torch.float32, device=device)
    for t in reversed(range(T)):
        next_value = last_values_t if t == T - 1 else values[t + 1]
        nonterminal = 1.0 - dones[t]
        delta = rewards[t] + cfg.gamma * next_value * nonterminal - values[t]
        last_gae = delta + cfg.gamma * cfg.gae_lambda * nonterminal * last_gae
        advantages[t] = last_gae
    returns = advantages + values
    return advantages, returns


def ppo_update(model, optimizer, buffer: RolloutBuffer, advantages, returns, cfg: PPOConfig, device: torch.device, update_idx: int):
    T = len(buffer.rewards)
    batch_size = T * cfg.num_agents
    b_obs = torch.as_tensor(np.stack(buffer.obs), dtype=torch.float32, device=device).reshape(batch_size, 5, cfg.map_height, cfg.map_width)
    b_masks = torch.as_tensor(np.stack(buffer.masks), dtype=torch.bool, device=device).reshape(batch_size, cfg.map_height * cfg.map_width)
    b_actions = torch.as_tensor(np.stack(buffer.actions), dtype=torch.long, device=device).reshape(batch_size)
    b_old_log_probs = torch.as_tensor(np.stack(buffer.log_probs), dtype=torch.float32, device=device).reshape(batch_size)
    b_old_values = torch.as_tensor(np.stack(buffer.values), dtype=torch.float32, device=device).reshape(batch_size)
    b_adv = advantages.reshape(batch_size)
    b_returns = returns.reshape(batch_size)
    b_adv = (b_adv - b_adv.mean()) / (b_adv.std(unbiased=False) + 1e-8)

    frac = 1.0 - (update_idx - 1.0) / max(1.0, float(cfg.total_updates))
    entropy_coef = cfg.entropy_coef_end + (cfg.entropy_coef_start - cfg.entropy_coef_end) * frac
    lr_now = cfg.lr * max(0.10, frac)
    for group in optimizer.param_groups:
        group["lr"] = lr_now

    indices = torch.arange(batch_size, device=device)
    approx_kls, clip_fracs, pi_losses, vf_losses, entropies = [], [], [], [], []
    for _ in range(cfg.ppo_epochs):
        perm = indices[torch.randperm(batch_size, device=device)]
        early_stop = False
        for start in range(0, batch_size, cfg.minibatch_size):
            mb_idx = perm[start:start + cfg.minibatch_size]
            logits, new_values = model(b_obs[mb_idx], b_masks[mb_idx])
            new_values = new_values.squeeze(-1)
            dist = torch.distributions.Categorical(logits=logits)
            new_log_probs = dist.log_prob(b_actions[mb_idx])
            entropy = dist.entropy().mean()

            log_ratio = new_log_probs - b_old_log_probs[mb_idx]
            ratio = torch.exp(log_ratio)
            unclipped = -b_adv[mb_idx] * ratio
            clipped = -b_adv[mb_idx] * torch.clamp(ratio, 1.0 - cfg.clip_coef, 1.0 + cfg.clip_coef)
            policy_loss = torch.max(unclipped, clipped).mean()

            value_pred_clipped = b_old_values[mb_idx] + torch.clamp(new_values - b_old_values[mb_idx], -cfg.value_clip_coef, cfg.value_clip_coef)
            value_loss_unclipped = (new_values - b_returns[mb_idx]).pow(2)
            value_loss_clipped = (value_pred_clipped - b_returns[mb_idx]).pow(2)
            value_loss = 0.5 * torch.max(value_loss_unclipped, value_loss_clipped).mean()

            loss = policy_loss + cfg.value_loss_coef * value_loss - entropy_coef * entropy
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), cfg.max_grad_norm)
            optimizer.step()

            with torch.no_grad():
                approx_kl = ((ratio - 1.0) - log_ratio).mean().item()
                clip_frac = ((ratio - 1.0).abs() > cfg.clip_coef).float().mean().item()
                approx_kls.append(approx_kl)
                clip_fracs.append(clip_frac)
                pi_losses.append(policy_loss.item())
                vf_losses.append(value_loss.item())
                entropies.append(entropy.item())
                if approx_kl > cfg.target_kl:
                    early_stop = True
        if early_stop:
            break

    return {
        "policy_loss": float(np.mean(pi_losses)) if pi_losses else 0.0,
        "value_loss": float(np.mean(vf_losses)) if vf_losses else 0.0,
        "entropy": float(np.mean(entropies)) if entropies else 0.0,
        "approx_kl": float(np.mean(approx_kls)) if approx_kls else 0.0,
        "clip_frac": float(np.mean(clip_fracs)) if clip_fracs else 0.0,
        "entropy_coef": float(entropy_coef),
        "lr": float(lr_now),
    }


def evaluate(env: MultiAgentExplorationEnv, model: MARLActorCriticMasked, cfg: PPOConfig, device: torch.device):
    model.eval()
    rewards_all, coverages, steps_all, invalids, collisions = [], [], [], [], []
    with torch.no_grad():
        for ep in range(cfg.num_eval_episodes):
            obs, info = env.reset(seed=cfg.seed + 10_000 + ep)
            mask = info["action_mask"]
            total_reward, total_invalid, total_collisions = 0.0, 0, 0
            final_coverage = float(info["coverage"])
            for step in range(cfg.max_episode_steps):
                obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
                mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
                logits, _ = model(obs_t, mask_t)
                actions = torch.argmax(logits, dim=-1).cpu().numpy()
                obs, rewards, terminated, truncated, info = env.step(flat_to_xy(actions, env.map_width))
                mask = info["action_mask"]
                total_reward += float(np.mean(rewards))
                total_invalid += int(info["invalid_goals"])
                total_collisions += int(info["collisions"])
                final_coverage = float(info["coverage"])
                if terminated or truncated:
                    break
            rewards_all.append(total_reward)
            coverages.append(final_coverage)
            steps_all.append(step + 1)
            invalids.append(total_invalid)
            collisions.append(total_collisions)
    model.train()
    return {
        "reward": float(np.mean(rewards_all)),
        "coverage": float(np.mean(coverages)),
        "steps": float(np.mean(steps_all)),
        "invalid_goals": float(np.mean(invalids)),
        "collisions": float(np.mean(collisions)),
    }


def train(cfg: PPOConfig) -> None:
    logger, run_dir = setup_logging(cfg.run_name)
    metrics = MetricWriter(run_dir, cfg)
    set_seed(cfg.seed)
    device = torch.device("cuda" if cfg.cuda and torch.cuda.is_available() else "cpu")
    logger.info("=== Masked Frontier IPPO for Decentralized Active SLAM ===")
    logger.info(json.dumps(asdict(cfg), indent=2, ensure_ascii=False))
    logger.info("device=%s", device)
    logger.info("run_dir=%s", run_dir)

    env = make_env(cfg)
    eval_env = make_env(cfg)
    obs, info = env.reset(seed=cfg.seed)
    mask = info["action_mask"]
    model = MARLActorCriticMasked(env.map_width, env.map_height, cfg.hidden_dim).to(device)
    optimizer = optim.Adam(model.parameters(), lr=cfg.lr, eps=1e-5)

    best_eval_coverage = -1.0
    best_eval_reward = -float("inf")
    running_rewards, running_coverages = [], []
    current_ep_reward = 0.0

    try:
        for update in range(1, cfg.total_updates + 1):
            buffer = RolloutBuffer()
            rollout_invalids = rollout_collisions = rollout_new_free = 0
            for _ in range(cfg.rollout_steps):
                actions, log_probs, values = select_actions(model, obs, mask, device)
                next_obs, rewards, terminated, truncated, next_info = env.step(flat_to_xy(actions, env.map_width))
                done = bool(terminated or truncated)
                buffer.append(obs, mask, actions, log_probs, values, rewards, done)
                current_ep_reward += float(np.mean(rewards))
                rollout_invalids += int(next_info["invalid_goals"])
                rollout_collisions += int(next_info["collisions"])
                rollout_new_free += int(next_info["new_free"])
                if done:
                    running_rewards.append(current_ep_reward)
                    running_coverages.append(float(next_info["coverage"]))
                    current_ep_reward = 0.0
                    obs, info = env.reset()
                    mask = info["action_mask"]
                else:
                    obs = next_obs
                    mask = next_info["action_mask"]

            with torch.no_grad():
                obs_t = torch.as_tensor(obs, dtype=torch.float32, device=device)
                mask_t = torch.as_tensor(mask, dtype=torch.bool, device=device)
                _, last_values_t = model(obs_t, mask_t)
                last_values = last_values_t.squeeze(-1).cpu().numpy()
            advantages, returns = compute_gae(buffer, last_values, cfg, device)
            stats = ppo_update(model, optimizer, buffer, advantages, returns, cfg, device, update)

            recent_reward = float(np.mean(running_rewards[-10:])) if running_rewards else current_ep_reward
            recent_coverage = float(np.mean(running_coverages[-10:])) if running_coverages else float(info.get("coverage", 0.0))
            metrics.write({
                "mode": "train",
                "update": update,
                "total_updates": cfg.total_updates,
                "episode_count": len(running_rewards),
                "reward": recent_reward,
                "coverage": recent_coverage,
                "new_free": rollout_new_free,
                "invalid_goals": rollout_invalids,
                "collisions": rollout_collisions,
                "policy_loss": stats["policy_loss"],
                "value_loss": stats["value_loss"],
                "entropy": stats["entropy"],
                "approx_kl": stats["approx_kl"],
                "clip_frac": stats["clip_frac"],
                "entropy_coef": stats["entropy_coef"],
                "lr": stats["lr"],
                "best_eval_coverage": best_eval_coverage,
                "best_eval_reward": best_eval_reward,
            })

            if update % 5 == 0:
                logger.info(
                    "Train | Upd %4d/%4d | epR %.2f | cov %.3f | newFree %3d | invalid %2d | coll %2d | pi %.4f | vf %.4f | ent %.3f | kl %.4f | clip %.3f | lr %.2e",
                    update, cfg.total_updates, recent_reward, recent_coverage, rollout_new_free, rollout_invalids, rollout_collisions,
                    stats["policy_loss"], stats["value_loss"], stats["entropy"], stats["approx_kl"], stats["clip_frac"], stats["lr"],
                )

            if update % cfg.eval_interval == 0:
                eval_stats = evaluate(eval_env, model, cfg, device)
                logger.info(
                    "Eval  | Upd %4d | reward %.2f | coverage %.3f | steps %.1f | invalid %.1f | coll %.1f",
                    update, eval_stats["reward"], eval_stats["coverage"], eval_stats["steps"], eval_stats["invalid_goals"], eval_stats["collisions"],
                )
                metrics.write({
                    "mode": "eval",
                    "update": update,
                    "total_updates": cfg.total_updates,
                    "episode_count": len(running_rewards),
                    "reward": eval_stats["reward"],
                    "coverage": eval_stats["coverage"],
                    "steps": eval_stats["steps"],
                    "invalid_goals": eval_stats["invalid_goals"],
                    "collisions": eval_stats["collisions"],
                    "best_eval_coverage": best_eval_coverage,
                    "best_eval_reward": best_eval_reward,
                })
                improved = (eval_stats["coverage"] > best_eval_coverage) or (
                    np.isclose(eval_stats["coverage"], best_eval_coverage) and eval_stats["reward"] > best_eval_reward
                )
                if improved:
                    best_eval_coverage = eval_stats["coverage"]
                    best_eval_reward = eval_stats["reward"]
                    save_path = os.path.join("checkpoints", "best_masked_ippo_frontier.pth")
                    torch.save({"model_state_dict": model.state_dict(), "config": asdict(cfg), "eval_stats": eval_stats}, save_path)
                    logger.info("*** Best model saved: %s | coverage %.3f reward %.2f ***", save_path, best_eval_coverage, best_eval_reward)

        torch.save({"model_state_dict": model.state_dict(), "config": asdict(cfg)}, os.path.join("checkpoints", "last_masked_ippo_frontier.pth"))
    finally:
        metrics.close()


def parse_args() -> PPOConfig:
    parser = argparse.ArgumentParser()
    parser.add_argument("--total-updates", type=int, default=PPOConfig.total_updates)
    parser.add_argument("--rollout-steps", type=int, default=PPOConfig.rollout_steps)
    parser.add_argument("--eval-interval", type=int, default=PPOConfig.eval_interval)
    parser.add_argument("--seed", type=int, default=PPOConfig.seed)
    parser.add_argument("--spawn-mode", choices=["random", "clustered"], default=PPOConfig.spawn_mode)
    parser.add_argument("--no-cuda", action="store_true")
    args = parser.parse_args()
    return PPOConfig(
        total_updates=args.total_updates,
        rollout_steps=args.rollout_steps,
        eval_interval=args.eval_interval,
        seed=args.seed,
        spawn_mode=args.spawn_mode,
        cuda=not args.no_cuda,
    )


if __name__ == "__main__":
    train(parse_args())
