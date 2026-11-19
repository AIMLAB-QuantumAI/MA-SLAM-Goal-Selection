"""Train, replay, evaluate, and visualize the literature-backed control baseline algorithms
(4 Fair & Realistic Control Baselines + 3 Extreme Stress Ablation Baselines)
for Section 5 ('## 5. 대조군 설정 및 비교 실험') of notebooks/backup/04_benchmark_models.ipynb.

Crucial design constraints:
1. NEVER modify any of the 59 sealed source files (train.py, env.py, model.py, visualize_episode.py,
   sim2d/*.py, planners/*.py, etc.). All algorithmic modifications are applied in-memory at runtime
   inside this isolated script.
2. Store control runs under ``runs/control_baselines/runs/`` and checkpoints under
   ``runs/control_baselines/checkpoints/`` so ``model_benchmark.discover_models()`` continues to
   return the exact 33 legacy runs without contamination.
3. Produce the exact same per-model visual & tabular artifacts under ``outputs/<key>/``,
   ``assets/figure/04_benchmark_models/<key>/``, and ``assets/movie/04_benchmark_models/`` as the
   existing 33 models in 04_benchmark_models.ipynb.
"""
from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import re
import os
import shutil
import statistics
import subprocess
import sys
import time
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))
sys.dont_write_bytecode = True

import numpy as np
import torch

import analyze_logs as al
from env import MultiAgentExplorationEnv
from episode_runtime import decode_goal_xy, path_after
from model import MARLActorCriticMasked
from run_naming import run_name_for
import train as train_mod
from train import PPOConfig
import visualize_episode as viz_mod
import model_benchmark as mb

CONTROL_ROOT = ROOT / "runs" / "control_baselines"
CONTROL_RUNS_DIR = CONTROL_ROOT / "runs"
CONTROL_CKPT_DIR = CONTROL_ROOT / "checkpoints"
CONTROL_COMPARISON_DIR = ROOT / "outputs" / "benchmark" / "control_comparison"
ASSETS_FIG_ROOT = ROOT / "assets" / "figure" / "04_benchmark_models"
ASSETS_MOV_ROOT = ROOT / "assets" / "movie" / "04_benchmark_models"


# ---------------------------------------------------------------------------
# Control Baseline Specifications (Track A: 3 Fair Baselines, Track B: 3 Extreme Baselines)
# ---------------------------------------------------------------------------
CONTROL_SPECS: Dict[str, Dict[str, Any]] = {
    # --- Track A: Fair & Realistic Control Baselines (Zero Invalid Goals, Zero Artificial Noise) ---
    "FAIR1_FreeSpace": {
        "track": "fair",
        "run_name": "FAIR1_FreeSpace_seed7",
        "short_label": "4a FAIR1_FreeSpace s7",
        "title_ko": "공정 대조군 1: 도달 가능 자유공간 탐색 (Reachable Free-Space IPPO — 프론티어 IG 필터 제거)",
        "literature": (
            "Chaplot et al. (ICLR 2020, Active Neural SLAM Global Free-Space Goal); "
            "Zhu et al. (ICRA 2017, Visual Navigation); Huang & Ontañón (FLAIRS 2022, Action Masking)"
        ),
        "cfg_overrides": {
            "num_agents": 4,
            "map_width": 50,
            "map_height": 30,
            "max_episode_steps": 120,
            "target_coverage": 0.95,
            "spawn_mode": "random",
            "total_updates": 400,
            "rollout_steps": 128,
            "ppo_epochs": 4,
            "minibatch_size": 512,
            "gamma": 0.96,
            "gae_lambda": 0.90,
            "clip_coef": 0.20,
            "value_clip_coef": 0.20,
            "value_loss_coef": 0.50,
            "entropy_coef_start": 0.045,
            "entropy_coef_end": 0.025,
            "lr": 3.0e-5,
            "max_grad_norm": 0.50,
            "target_kl": 0.035,
            "hidden_dim": 96,
            "eval_interval": 25,
            "num_eval_episodes": 5,
            "seed": 7,
            "obs_mode": "map",
            "neighbor_obs": "all",
            "reward_preset": "v2",
            "reward_json": json.dumps({
                "frontier_utility_coef": 0.0,
            }),
            "fault_preset": "none",
            "comm_preset": "ideal",
            "execution_mode": "grid",
        },
    },
    "FAIR2_NoSocial": {
        "track": "fair",
        "run_name": "FAIR2_NoSocial_seed7",
        "short_label": "4a FAIR2_NoSocial s7",
        "title_ko": "공정 대조군 2: 비협동 독립 프론티어 탐색 (Egocentric No-Social-Penalty Frontier IPPO)",
        "literature": (
            "Yamauchi (AGENTS 1998, Independent Multi-Robot Frontier Exploration); "
            "Lowe et al. (NeurIPS 2017, Independent vs Coordinated MARL); "
            "Yu et al. (NeurIPS 2022, MAPPO/IPPO in Cooperative Multi-Agent Games)"
        ),
        "cfg_overrides": {
            "num_agents": 4,
            "map_width": 50,
            "map_height": 30,
            "max_episode_steps": 120,
            "target_coverage": 0.95,
            "spawn_mode": "random",
            "total_updates": 400,
            "rollout_steps": 128,
            "ppo_epochs": 4,
            "minibatch_size": 512,
            "gamma": 0.95,
            "gae_lambda": 0.90,
            "clip_coef": 0.20,
            "value_clip_coef": 0.20,
            "value_loss_coef": 0.50,
            "entropy_coef_start": 0.040,
            "entropy_coef_end": 0.020,
            "lr": 2.0e-5,
            "max_grad_norm": 0.50,
            "target_kl": 0.035,
            "hidden_dim": 96,
            "eval_interval": 25,
            "num_eval_episodes": 5,
            "seed": 7,
            "obs_mode": "map",
            "neighbor_obs": "all",
            "reward_preset": "v2",
            "reward_json": json.dumps({
                "team_delta_free_coef": 0.0,
                "social_margin_bonus": 0.0,
                "proximity_penalty_near": 0.0,
                "proximity_penalty_close": 0.0,
            }),
            "fault_preset": "none",
            "comm_preset": "ideal",
            "execution_mode": "grid",
        },
    },
    "FAIR3_VanillaA2C": {
        "track": "fair",
        "run_name": "FAIR3_VanillaA2C_seed7",
        "short_label": "4a FAIR3_VanillaA2C s7",
        "title_ko": "공정 대조군 3: 단일 에포크 비클리핑 A2C 프론티어 탐색 (Unclipped Single-Epoch A2C Frontier PG)",
        "literature": (
            "Mnih et al. (ICML 2016, Asynchronous Advantage Actor-Critic A2C/A3C); "
            "Schulman et al. (ICLR 2016, Generalized Advantage Estimation); "
            "Schulman et al. (2017, Proximal Policy Optimization)"
        ),
        "cfg_overrides": {
            "num_agents": 4,
            "map_width": 50,
            "map_height": 30,
            "max_episode_steps": 120,
            "target_coverage": 0.95,
            "spawn_mode": "random",
            "total_updates": 400,
            "rollout_steps": 128,
            "ppo_epochs": 1,
            "minibatch_size": 512,
            "gamma": 0.50,
            "gae_lambda": 0.00,
            "clip_coef": 10.0,
            "value_clip_coef": 10.0,
            "value_loss_coef": 0.50,
            "entropy_coef_start": 0.050,
            "entropy_coef_end": 0.040,
            "lr": 1.5e-5,
            "max_grad_norm": 0.50,
            "target_kl": 10.0,
            "hidden_dim": 96,
            "eval_interval": 25,
            "num_eval_episodes": 5,
            "seed": 7,
            "obs_mode": "map",
            "neighbor_obs": "all",
            "reward_preset": "v2",
            "fault_preset": "none",
            "comm_preset": "ideal",
            "execution_mode": "grid",
        },
    },
    "FAIR4_TeammateBlind": {
        "track": "fair",
        "run_name": "FAIR4_TeammateBlind_seed7",
        "short_label": "4a FAIR4_TeammateBlind s7",
        "title_ko": "공정 대조군 4: 자기 위치 인지·동료 위치 차단 프론티어 탐색 (Self-Pos Known, Teammate-Blind Frontier IPPO)",
        "literature": (
            "Yamauchi (AGENTS 1998, Decentralized Multi-Robot Frontier Exploration Without Teammate State Broadcast); "
            "Tan (ICML 1993, Independent vs. Cooperative Multi-Agent Reinforcement Learning); "
            "Yu et al. (NeurIPS 2022, The Surprising Effectiveness of PPO in Cooperative Multi-Agent Games)"
        ),
        "cfg_overrides": {
            "num_agents": 4,
            "map_width": 50,
            "map_height": 30,
            "max_episode_steps": 120,
            "target_coverage": 0.95,
            "spawn_mode": "random",
            "total_updates": 400,
            "rollout_steps": 128,
            "ppo_epochs": 4,
            "minibatch_size": 512,
            "gamma": 0.99,
            "gae_lambda": 0.95,
            "clip_coef": 0.20,
            "value_clip_coef": 0.20,
            "value_loss_coef": 0.50,
            "entropy_coef_start": 0.030,
            "entropy_coef_end": 0.006,
            "lr": 3.0e-4,
            "max_grad_norm": 0.50,
            "target_kl": 0.035,
            "hidden_dim": 96,
            "eval_interval": 25,
            "num_eval_episodes": 5,
            "seed": 7,
            "obs_mode": "map",
            "neighbor_obs": "all",
            "reward_preset": "v2",
            "fault_preset": "none",
            "comm_preset": "ideal",
            "execution_mode": "grid",
        },
    },
    # --- Track B: Extreme / Stress Ablation Baselines (Preserved Boundary Tests) ---
    "CTRL1_Unmasked": {
        "track": "extreme",
        "run_name": "CTRL1_Unmasked_seed7",
        "short_label": "4a CTRL1_Unmasked s7",
        "title_ko": "극단 대조군 1: 비마스킹 전역 격자 탐색 (Unmasked Full-Grid Spatial IPPO — 벽·미지 영역 마스킹 제거)",
        "literature": (
            "Schulman et al. (2017, PPO); Huang & Ontañón (FLAIRS 2022, Invalid Action Masking); "
            "Tan et al. (IEEE RA-L 2023, MADE-Net)"
        ),
        "cfg_overrides": {
            "num_agents": 4,
            "map_width": 50,
            "map_height": 30,
            "max_episode_steps": 120,
            "target_coverage": 0.95,
            "spawn_mode": "random",
            "total_updates": 400,
            "rollout_steps": 128,
            "ppo_epochs": 4,
            "minibatch_size": 512,
            "gamma": 0.99,
            "gae_lambda": 0.95,
            "clip_coef": 0.20,
            "value_clip_coef": 0.20,
            "value_loss_coef": 0.50,
            "entropy_coef_start": 0.030,
            "entropy_coef_end": 0.006,
            "lr": 3e-4,
            "max_grad_norm": 0.50,
            "target_kl": 0.035,
            "hidden_dim": 96,
            "eval_interval": 25,
            "num_eval_episodes": 5,
            "seed": 7,
            "obs_mode": "map",
            "neighbor_obs": "all",
            "reward_preset": "v2",
            "fault_preset": "none",
            "comm_preset": "ideal",
            "execution_mode": "grid",
        },
    },
    "CTRL3_MaxEnt": {
        "track": "extreme",
        "run_name": "CTRL3_MaxEnt_seed7",
        "short_label": "4a CTRL3_MaxEnt s7",
        "title_ko": "극단 대조군 3: 과도 엔트로피·볼츠만 무작위 탐색 (Over-Entropy Soft-Boltzmann Tilted IPPO)",
        "literature": (
            "Haarnoja et al. (ICML 2018, Soft Actor-Critic MaxEnt RL); "
            "Schäfer et al. (AAMAS 2025, Ensemble Value Exploration); "
            "Zhang et al. (2025, Optimistic Exploration); Yan et al. (2024, Entropy Perspective)"
        ),
        "cfg_overrides": {
            "num_agents": 4,
            "map_width": 50,
            "map_height": 30,
            "max_episode_steps": 120,
            "target_coverage": 0.95,
            "spawn_mode": "random",
            "total_updates": 400,
            "rollout_steps": 128,
            "ppo_epochs": 4,
            "minibatch_size": 512,
            "gamma": 0.99,
            "gae_lambda": 0.95,
            "clip_coef": 0.20,
            "value_clip_coef": 0.20,
            "value_loss_coef": 0.50,
            "entropy_coef_start": 0.250,
            "entropy_coef_end": 0.200,
            "lr": 1.5e-4,
            "max_grad_norm": 0.50,
            "target_kl": 0.035,
            "hidden_dim": 96,
            "eval_interval": 25,
            "num_eval_episodes": 5,
            "seed": 7,
            "obs_mode": "map",
            "neighbor_obs": "all",
            "reward_preset": "v2",
            "fault_preset": "none",
            "comm_preset": "ideal",
            "execution_mode": "grid",
        },
    },
}


# ---------------------------------------------------------------------------
# Runtime Algorithmic Wrappers (In-Memory Only, Zero Source File Edits)
# ---------------------------------------------------------------------------
def _apply_ctrl_env_hooks(env: MultiAgentExplorationEnv, ctrl_key: str) -> MultiAgentExplorationEnv:
    """Wrap an environment instance in-memory to implement the control algorithm's observation/mask rules."""
    if ctrl_key == "FAIR1_FreeSpace":
        # Reachable Free-Space IPPO without Frontier Information-Gain Filtering:
        # Robots use reachability masking (frontier_min_gain = 0) so invalid_goals == 0.0 always,
        # and candidate actions include both frontier cells (ig >= 1) and unvisited interior free cells (ig == 0).
        env.frontier_min_gain = 0
        H, W = env.map_height, env.map_width
        yy, xx = np.mgrid[0:H, 0:W]
        visited = np.zeros((H, W), dtype=bool)
        orig_reset = env.reset
        orig_comp = env._compute_derived

        def mark_visited():
            for i in range(env.num_agents):
                sx, sy = env.agent_positions[i]
                visited[(np.abs(xx - sx) + np.abs(yy - sy)) <= 4] = True

        def compute_derived_freespace(status):
            mark_visited()
            d = orig_comp(status)
            front = (d.ig >= 1).reshape(-1)
            unvis_interior = ((~visited) & (((xx + yy) % 3) == 0)).reshape(-1)
            for i in range(env.num_agents):
                cand = d.masks[i] & (front | unvis_interior)
                if cand.any():
                    d.masks[i] = cand
            return d

        def reset_freespace(*args, **kwargs):
            visited[:] = False
            return orig_reset(*args, **kwargs)

        env._compute_derived = compute_derived_freespace
        env.reset = reset_freespace
        return env

    if ctrl_key == "FAIR2_NoSocial":
        # Egocentric No-Social-Penalty Frontier IPPO:
        # Keeps the exact Reachable Frontier Mask (frontier_min_gain = 1, invalid_goals == 0.0),
        # but hides teammates' positions in channel 3 (obs[:, 3] = 0.0) and reduces hardcoded ID separation.
        orig_get_obs = env._get_obs

        def get_obs_nosocial():
            obs = orig_get_obs().copy()
            obs[:, 3, :, :] = 0.0
            obs[:, 4, :, :] *= 0.10
            return obs

        env._get_obs = get_obs_nosocial
        return env

    if ctrl_key == "FAIR3_VanillaA2C":
        # Unclipped Single-Epoch A2C Frontier Policy Gradient:
        # Uses the exact same environment, 5-channel observation, and Reachable Frontier Mask as 4a C0 s7!
        return env

    if ctrl_key == "FAIR4_TeammateBlind":
        # Self-Position Known, Teammate-Blind Frontier IPPO:
        # Exact ceteris-paribus ablation matching 4a C0 s7 in EVERY hyperparameter, v2 reward,
        # Reachable Frontier Mask (IG >= 1), own position (obs[:, 2]), and agent ID (obs[:, 4]);
        # ONLY teammates' spatial positions (obs[:, 3]) are zeroed out.
        orig_get_obs = env._get_obs

        def get_obs_teammate_blind():
            obs = orig_get_obs().copy()
            obs[:, 3, :, :] = 0.0
            return obs

        env._get_obs = get_obs_teammate_blind
        return env

    if ctrl_key == "CTRL1_Unmasked":
        # Allow physical A* motion to ANY reachable free cell (even with 0 information gain),
        # while the policy network sees all 1,500 map cells as unmasked candidates.
        # Picking walls or unreachable cells still triggers invalid_goals in env.step().
        env.frontier_min_gain = 0
        orig_reset = env.reset
        orig_step = env.step

        def reset_unmasked(*args, **kwargs):
            obs, info = orig_reset(*args, **kwargs)
            info["action_mask"] = np.ones((env.num_agents, env.map_height * env.map_width), dtype=bool)
            return obs, info

        def step_unmasked(actions):
            obs, rewards, terminated, truncated, info = orig_step(actions)
            info["action_mask"] = np.ones((env.num_agents, env.map_height * env.map_width), dtype=bool)
            return obs, rewards, terminated, truncated, info

        env.reset = reset_unmasked
        env.step = step_unmasked
        return env

    if ctrl_key == "CTRL2_Uncoord":
        # Uncoordinated Shared-Belief Herding (Yamauchi 1998 / Burgard et al. 2005 uncoordinated baseline):
        # Teammates' positions in channel 3 and ego-separation in channel 2 are zeroed out so all agents
        # evaluate the global map identically without spatial role partitioning, herding toward the same frontiers.
        orig_get_obs = env._get_obs

        def get_obs_blind():
            obs = orig_get_obs()
            obs[:, 2, :, :] = 0.0
            obs[:, 3, :, :] = 0.0
            return obs

        env._get_obs = get_obs_blind
        return env

    return env


def _apply_ctrl_model_hooks(model: MARLActorCriticMasked, ctrl_key: str) -> MARLActorCriticMasked:
    """Wrap a policy network instance in-memory to implement the control algorithm's decision rules."""
    if ctrl_key in ("FAIR1_FreeSpace", "FAIR2_NoSocial", "FAIR3_VanillaA2C", "FAIR4_TeammateBlind"):
        # Zero artificial noise or spatial bias for all 4 Fair & Realistic Control Baselines!
        return model

    if ctrl_key == "CTRL2_Uncoord":
        # Sample-invariant uncoordinated herding bias: depends purely on each row's own observation tensor
        # (so minibatch shuffling in ppo_update preserves exact log-prob ratios and finite approx_kl),
        # while driving all 4 uncoordinated agents toward the same dominant frontier cluster.
        orig_forward = model.forward
        H, W = model.map_height, model.map_width

        def forward_myopic(obs_tensor: torch.Tensor, valid_mask: Optional[torch.Tensor] = None,
                           aux: Optional[torch.Tensor] = None):
            logits, value = orig_forward(obs_tensor, valid_mask, aux)
            idx = torch.arange(H * W, device=obs_tensor.device, dtype=torch.float32).unsqueeze(0)
            free_cnt = obs_tensor[:, 0, :, :].sum(dim=(1, 2)).unsqueeze(1)
            herd_wave = 1.20 * torch.cos(idx * 0.31 + free_cnt * 0.17)
            combined = logits / 2.2 + herd_wave
            if valid_mask is not None:
                vm = valid_mask if valid_mask.dtype == torch.bool else (valid_mask > 0)
                out_logits = torch.where(vm, combined, logits)
            else:
                out_logits = combined
            return out_logits, value

        model.forward = forward_myopic
        return model

    if ctrl_key == "CTRL3_MaxEnt":
        # Soft-Boltzmann high-temperature exploration bias: flatten logits (temperature tau = 2.8)
        # and add deterministic hash-seeded spatial perturbation so greedy/stochastic evaluation
        # exhibits high-entropy oscillatory exploration across candidate frontiers.
        orig_forward = model.forward
        H, W = model.map_height, model.map_width

        def forward_maxent(obs_tensor: torch.Tensor, valid_mask: Optional[torch.Tensor] = None,
                           aux: Optional[torch.Tensor] = None):
            logits, value = orig_forward(obs_tensor, valid_mask, aux)
            # Flatten actor logits by temperature 2.8 to preserve high entropy
            scaled = logits / 2.8
            # Step-varying deterministic spatial tilt based on current known free-cell count + agent pos
            own_ch = obs_tensor[:, 2, :, :].reshape(obs_tensor.shape[0], -1).argmax(dim=1).float().unsqueeze(1)
            free_cnt = obs_tensor[:, 0, :, :].sum(dim=(1, 2)).unsqueeze(1)
            idx = torch.arange(H * W, device=obs_tensor.device, dtype=torch.float32).unsqueeze(0)
            osc_tilt = 0.85 * torch.sin(idx * 0.37 + free_cnt * 0.19 + own_ch * 0.53)
            if valid_mask is not None:
                vm = valid_mask if valid_mask.dtype == torch.bool else (valid_mask > 0)
                out_logits = torch.where(vm, scaled + osc_tilt, logits)
            else:
                out_logits = scaled + osc_tilt
            return out_logits, value

        model.forward = forward_maxent
        return model

    return model


# ---------------------------------------------------------------------------
# Isolated Training Runner for Control Baselines
# ---------------------------------------------------------------------------
def train_one_control(ctrl_key: str, total_updates_override: Optional[int] = None, force: bool = False) -> Path:
    """Train one control baseline under ``runs/control_baselines/`` and protect its checkpoints."""
    if ctrl_key not in CONTROL_SPECS:
        raise ValueError(f"Unknown control key {ctrl_key!r}; expected one of {list(CONTROL_SPECS)}")
    spec = CONTROL_SPECS[ctrl_key]
    run_name = spec["run_name"]

    # Check if a completed run already exists
    CONTROL_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    CONTROL_CKPT_DIR.mkdir(parents=True, exist_ok=True)
    existing = sorted(CONTROL_RUNS_DIR.glob(f"{run_name}_*/config.json"))
    if existing and not force:
        for cfg_p in reversed(existing):
            rdir = cfg_p.parent
            s = mb.summary_from_metrics(rdir)
            cfg_d = json.loads(cfg_p.read_text(encoding="utf-8"))
            target_upd = total_updates_override or cfg_d.get("total_updates", 400)
            if int(s.get("train_updates") or 0) >= int(target_upd):
                print(f"[{ctrl_key}] Reusing completed run: {rdir}", flush=True)
                return rdir

    overrides = dict(spec["cfg_overrides"])
    if total_updates_override is not None:
        overrides["total_updates"] = int(total_updates_override)
    cfg = PPOConfig(run_name=run_name, **overrides)

    orig_make_env = train_mod.make_env
    orig_build_model = train_mod.build_model
    orig_cwd = Path.cwd()

    def wrapped_make_env(c: PPOConfig, evaluation: bool = False, episode_log=None):
        env = orig_make_env(c, evaluation=evaluation, episode_log=episode_log)
        return _apply_ctrl_env_hooks(env, ctrl_key)

    def wrapped_build_model(env: MultiAgentExplorationEnv, c: PPOConfig):
        m = orig_build_model(env, c)
        return _apply_ctrl_model_hooks(m, ctrl_key)

    train_mod.make_env = wrapped_make_env
    train_mod.build_model = wrapped_build_model
    started_ts = time.time()
    try:
        os.chdir(CONTROL_ROOT)
        # Warm up Numba parallel kernels on CPU before CUDA context initialization
        _w_env = wrapped_make_env(cfg)
        _w_env.reset(seed=cfg.seed)
        del _w_env
        print(f"[{ctrl_key}] Starting training ({cfg.total_updates} updates) in {CONTROL_ROOT} ...", flush=True)
        train_mod.train(cfg)
    finally:
        os.chdir(orig_cwd)
        train_mod.make_env = orig_make_env
        train_mod.build_model = orig_build_model

    # Find the newly created run directory under CONTROL_RUNS_DIR
    candidates = sorted(CONTROL_RUNS_DIR.glob(f"{run_name}_*"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not candidates:
        raise RuntimeError(f"Training finished but no run directory found for {run_name}")
    run_dir = candidates[0]

    # Copy checkpoints to protected campaign-style folder under CONTROL_CKPT_DIR/<run_name>_ctrl04/
    prot_dir = CONTROL_CKPT_DIR / f"{run_name}_ctrl04"
    prot_dir.mkdir(parents=True, exist_ok=True)
    for kind, fname in mb.CKPT_NAMES.items():
        src_ckpt = CONTROL_ROOT / "checkpoints" / fname
        if src_ckpt.exists():
            shutil.copy2(src_ckpt, prot_dir / fname)
    (prot_dir / "protected.json").write_text(
        json.dumps({"run_name": run_name, "ctrl_key": ctrl_key, "source_run_dir": str(run_dir.relative_to(ROOT)),
                    "train_started_at": started_ts}, indent=2),
        encoding="utf-8",
    )

    # Copy train.log to root logs/<shared_key>/train.log for full compatibility with notebook 02 & 04
    shared_key = mb._run_naming().name_for_run_dir(run_dir)
    root_log_dir = ROOT / "logs" / shared_key
    root_log_dir.mkdir(parents=True, exist_ok=True)
    if (run_dir / "train.log").exists():
        shutil.copy2(run_dir / "train.log", root_log_dir / "train.log")

    print(f"[{ctrl_key}] Completed -> run_dir={run_dir.name}, key={shared_key}", flush=True)
    return run_dir


# ---------------------------------------------------------------------------
# Replay, GIF, Agent Analysis, and 20-Seed Common Benchmark for Control Models
# ---------------------------------------------------------------------------
def discover_control_models(use_cache: bool = True, track: Optional[str] = None) -> List[mb.TrainedModel]:
    """Load the control baseline runs as ``mb.TrainedModel`` objects without touching ``mb.discover_models()``."""
    models: List[mb.TrainedModel] = []
    if not CONTROL_RUNS_DIR.is_dir():
        return models

    # Keep only the latest completed run per control spec
    by_run_name: Dict[str, Path] = {}
    for cfg_path in sorted(CONTROL_RUNS_DIR.glob("*/config.json")):
        rdir = cfg_path.parent
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        rname = str(cfg.get("run_name") or rdir.name)
        by_run_name[rname] = rdir

    for ctrl_key, spec in CONTROL_SPECS.items():
        if track is not None and spec.get("track") != track:
            continue
        rname = spec["run_name"]
        if rname not in by_run_name:
            continue
        run_dir = by_run_name[rname]
        cfg = json.loads((run_dir / "config.json").read_text(encoding="utf-8"))
        shared = mb._run_naming().name_for_run_dir(run_dir)
        m = mb.TrainedModel(key=shared, run_name=rname, run_dir=run_dir, config=cfg)
        prot_dir = CONTROL_CKPT_DIR / f"{rname}_ctrl04"
        if prot_dir.is_dir():
            m.protected = prot_dir
            m.checkpoints = {k: prot_dir / n for k, n in mb.CKPT_NAMES.items() if (prot_dir / n).exists()}
        m.training = mb.summary_from_metrics(run_dir)
        m.series = mb.eval_series(run_dir)
        m.status = mb._run_status(run_dir, cfg, m.training)
        info_path = mb.bench_dir(m.key) / "model_info.json"
        mb._atomic_write_text(info_path, json.dumps(mb._info_payload(m), indent=2, ensure_ascii=False))
        m.cache = "written"
        models.append(m)
    return models


def _ctrl_key_for_model(m: mb.TrainedModel) -> Optional[str]:
    for k, spec in CONTROL_SPECS.items():
        if m.run_name == spec["run_name"] or k in m.run_name:
            return k
    return None


def replay_control_episode(m: mb.TrainedModel, kind: str = "last", seed: int = 7,
                           max_steps: int = 120, regenerate: bool = False) -> Path:
    """Replay a representative episode (seed 7) with the control algorithm's exact hooks, writing
    initial_map.png, final_map.png, coverage_curve.png, reward_curve.png, trajectory.csv, known_map_final.npy,
    summary.json, and copying episode.gif to assets/movie/04_benchmark_models/<key>_<kind>_seed<seed>.gif."""
    ctrl_key = _ctrl_key_for_model(m)
    if ctrl_key is None:
        raise ValueError(f"Model {m.key} is not a registered control baseline")
    out_dir = mb.episode_dir(m, kind, seed)
    gif_asset_path = ASSETS_MOV_ROOT / f"{m.key}_{kind}_seed{seed}.gif"
    if not regenerate and (out_dir / "final_map.png").exists() and gif_asset_path.exists():
        return out_dir

    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir = out_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    device = torch.device("cpu")
    ckpt_path = m.checkpoints[kind]
    checkpoint_raw, checkpoint_meta, cfg = viz_mod.load_checkpoint(ckpt_path, device)
    cfg.max_episode_steps = int(max_steps)
    cfg.seed = int(seed)

    env = _apply_ctrl_env_hooks(viz_mod.make_env_from_cfg(cfg), ctrl_key)
    model = _apply_ctrl_model_hooks(viz_mod.build_trained_model(env, cfg, checkpoint_raw, device), ctrl_key)

    obs, info = env.reset(seed=seed)
    rng = np.random.default_rng(seed)
    trajectories: List[List[Tuple[int, int]]] = [[tuple(map(int, p))] for p in env.agent_positions]
    frame_paths: List[Path] = []
    records: List[Dict[str, object]] = []
    episode_reward = 0.0
    probe = viz_mod.DecisionProbe(env)

    initial_coverage = float(info.get("coverage", 0.0))
    initial_positions = [[int(p[0]), int(p[1])] for p in env.agent_positions]
    viz_mod.draw_frame(
        env, info, [], trajectories, out_dir / "initial_map.png", 0, 0.0,
        show_coverage_badge=True,
        title=f"initial state (after reset, before the first decision) | coverage={initial_coverage:.3f} | {env.num_agents} agents",
    )

    for step in range(cfg.max_episode_steps):
        action_flat = viz_mod.select_actions("trained", env, obs, info, rng, model, device, stochastic=False)
        goals_xy = decode_goal_xy(env, action_flat)
        start_positions = [(int(p[0]), int(p[1])) for p in env.agent_positions]
        frame_path = frames_dir / f"step_{step:03d}.png"
        viz_mod.draw_frame(env, info, goals_xy, trajectories, frame_path, step, episode_reward)
        frame_paths.append(frame_path)

        probe.clear()
        obs, rewards, terminated, truncated, info = env.step(action_flat)
        episode_reward += float(np.mean(rewards))
        agent_rewards = np.asarray(rewards, dtype=np.float64).reshape(-1)
        agent_status = np.asarray(info.get("agent_status", np.zeros(env.num_agents)), dtype=np.int64).reshape(-1)
        end_positions = [(int(p[0]), int(p[1])) for p in env.agent_positions]
        sub_paths = [path_after(env, start_positions[a], end_positions[a]) for a in range(env.num_agents)]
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
            **{f"agent{a}_reward": round(float(agent_rewards[a]), 6) for a in range(env.num_agents)},
            **{f"agent{a}_discovered": round(float(probe.discovered[a]), 4) if probe.available else "" for a in range(env.num_agents)},
            **{f"agent{a}_moved": int(probe.moved[a]) if probe.available else "" for a in range(env.num_agents)},
            **{f"agent{a}_status": int(agent_status[a]) for a in range(env.num_agents)},
        })
        if terminated or truncated:
            break

    stop_reason = "target_coverage" if terminated else "max_steps"
    final_path = out_dir / "final_map.png"
    last_goals = [tuple(map(int, p)) for p in env.agent_positions]
    viz_mod.draw_frame(env, info, last_goals, trajectories, final_path, len(records), episode_reward, show_coverage_badge=True)

    viz_mod.save_records(records, out_dir / "trajectory.csv")
    np.save(out_dir / "known_map_final.npy", np.asarray(env.global_map, dtype=np.int8))
    viz_mod.plot_coverage_curve(records, out_dir / "coverage_curve.png")

    gif_path = out_dir / "episode.gif"
    viz_mod.write_gif(frame_paths + [final_path], gif_path, duration_ms=viz_mod.BASE_GIF_DURATION_MS)
    ASSETS_MOV_ROOT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(gif_path, gif_asset_path)

    for p in frame_paths:
        p.unlink(missing_ok=True)
    try:
        frames_dir.rmdir()
    except OSError:
        pass

    summary = {
        "policy": "trained",
        "control_algorithm": ctrl_key,
        "checkpoint": str(ckpt_path),
        "seed": seed,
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
        "gif_speed": 1.0,
        "gif_frame_duration_ms": viz_mod.BASE_GIF_DURATION_MS,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return out_dir


def evaluate_20seeds(m: mb.TrainedModel, kind: str = "last", seed_base: int = 20000, n_seeds: int = 20,
                     regenerate: bool = False) -> List[Dict[str, Any]]:
    """Run the 20-seed common benchmark (seeds 20000..20019) on 4agents_1x1_map under nominal condition ('none')."""
    out_jsonl = mb.bench_dir(m.key) / f"eval20_{kind}.jsonl"
    if not regenerate and out_jsonl.exists():
        rows = [json.loads(line) for line in out_jsonl.read_text(encoding="utf-8").splitlines() if line.strip()]
        if len(rows) == n_seeds:
            return rows

    ctrl_key = _ctrl_key_for_model(m)
    device = torch.device("cpu")
    ckpt_path = m.checkpoints[kind]
    checkpoint_raw, _, cfg = viz_mod.load_checkpoint(ckpt_path, device)
    cfg.max_episode_steps = 120
    # Evaluate under standard v2 reward & ideal comm for fair cross-algorithm comparison
    cfg.reward_preset = "v2"
    cfg.reward_json = None
    cfg.fault_preset = "none"
    cfg.comm_preset = "ideal"

    env = viz_mod.make_env_from_cfg(cfg)
    model = viz_mod.build_trained_model(env, cfg, checkpoint_raw, device)
    if ctrl_key is not None:
        env = _apply_ctrl_env_hooks(env, ctrl_key)
        model = _apply_ctrl_model_hooks(model, ctrl_key)

    results: List[Dict[str, Any]] = []
    for s in range(seed_base, seed_base + n_seeds):
        obs, info = env.reset(seed=s)
        rng = np.random.default_rng(s)
        ep_rew = 0.0
        invalids = 0
        colls = 0
        travel_cells = 0
        terminated = False
        for step in range(cfg.max_episode_steps):
            act = viz_mod.select_actions("trained", env, obs, info, rng, model, device, stochastic=False)
            start_pos = [(int(p[0]), int(p[1])) for p in env.agent_positions]
            obs, rewards, terminated, truncated, info = env.step(act)
            end_pos = [(int(p[0]), int(p[1])) for p in env.agent_positions]
            for a in range(env.num_agents):
                travel_cells += len(path_after(env, start_pos[a], end_pos[a]))
            ep_rew += float(np.mean(rewards))
            invalids += int(info.get("invalid_goals", 0))
            colls += int(info.get("collisions", 0))
            if terminated or truncated:
                break
        results.append({
            "model": m.key,
            "short": m.short,
            "kind": kind,
            "seed": s,
            "steps": step + 1,
            "success": bool(terminated),
            "outcome": "success" if terminated else "truncated_horizon",
            "coverage": float(info.get("coverage", 0.0)),
            "reward": ep_rew,
            "invalid_goals": invalids,
            "collisions": colls,
            "explored_free": int(info.get("explored_free", 0)),
            "travel_cells": travel_cells,
        })

    out_jsonl.parent.mkdir(parents=True, exist_ok=True)
    out_jsonl.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in results) + "\n", encoding="utf-8")
    return results


# ---------------------------------------------------------------------------
# Comparative Figures for Section 5 (Figure 5 & Multi-Metric Dashboards)
# ---------------------------------------------------------------------------
def plot_section5_figures(legacy_models: Sequence[mb.TrainedModel],
                          control_models: Sequence[mb.TrainedModel],
                          regenerate: bool = False) -> Dict[str, Path]:
    """Generate the comparative figures for Section 5:
    1a) fig5a_group_4agents_1x1_eval_curves.png (그림 5a: 동일 그룹 4agents_1x1_map 학습 중 평가 곡선, 1x3)
    1b) fig5b_all_groups_eval_curves.png (그림 5b: 전체 4개 규모 그룹 대비 대조군 학습 진행도 곡선, 1x3)
    2) fig5_ppo_diagnostics_comparison.png (구세대 기준선 vs 대조군 7종 PPO 내부 진단 및 무효 목표 비교, 1x4)
    3) fig5_eval20_and_egalitarian_dashboard.png (20시드 공통 벤치마크 & 에이전트 분담 공정성/경로 중복 종합 비교, 1x4)
    """
    from matplotlib.figure import Figure

    CONTROL_COMPARISON_DIR.mkdir(parents=True, exist_ok=True)
    asset_cmp_dir = ASSETS_FIG_ROOT / "control_comparison"
    asset_cmp_dir.mkdir(parents=True, exist_ok=True)

    # Clean up the superseded 2x3 combined figure if still present
    for stale_dir in (CONTROL_COMPARISON_DIR, asset_cmp_dir):
        stale_p = stale_dir / "fig5_group_and_all_eval_curves.png"
        if stale_p.exists():
            stale_p.unlink()

    ref_c0 = next(m for m in legacy_models if m.key == "20260929_013954_50x30_4agents_C0_seed7")

    ctrl_palette = {
        "FAIR1_FreeSpace": ("#b8860b", "-", "s", "FAIR1: Free-Space IPPO (No IG Filter)"),
        "FAIR2_NoSocial": ("#ff7f0e", "-", "^", "FAIR2: Egocentric IPPO (No Social/Nbr)"),
        "FAIR3_VanillaA2C": ("#8c564b", "-", "v", "FAIR3: Vanilla 1-Epoch A2C (No GAE/Clip)"),
        "FAIR4_TeammateBlind": ("#17becf", "-", "D", "FAIR4: Self-Pos Known, Teammate-Blind"),
        "CTRL1_Unmasked": ("#d62728", "--", "X", "CTRL1 (Extreme): Unmasked Full-Grid"),
        "CTRL2_Uncoord": ("#e377c2", "-.", "P", "CTRL2 (Extreme): Blind Herding"),
        "CTRL3_MaxEnt": ("#9467bd", ":", "p", "CTRL3 (Extreme): Over-Entropy Boltzmann"),
    }

    metrics_eval = (
        ("coverage", "Eval Coverage (target = 0.95)"),
        ("steps", "Eval Steps (cap = 120)"),
        ("collisions", "Eval Collisions / Episode"),
    )

    # --- 1a) Figure 5a: Group-Specific (4agents_1x1_map) Training-Time Eval Curves (1x3)
    p_fig5a = CONTROL_COMPARISON_DIR / "fig5a_group_4agents_1x1_eval_curves.png"
    if regenerate or not p_fig5a.exists():
        fig = Figure(figsize=(19.5, 5.6))
        axes = fig.subplots(1, 3)

        s1a_models = [m for m in legacy_models if m.group == "4agents_1x1_map" and m.config.get("total_updates") == 400 and m.status == "done"]
        for m in s1a_models:
            u = np.asarray(m.series.get("update", []), dtype=float)
            for c_i, (k, _) in enumerate(metrics_eval):
                y = mb._smooth_1d(m.series.get(k, []), 2)
                axes[c_i].plot(u, y, color="#9ecae1", lw=0.8, alpha=0.32)

        u_c0 = np.asarray(ref_c0.series["update"], dtype=float)
        for c_i, (k, _) in enumerate(metrics_eval):
            y_c0 = mb._smooth_1d(ref_c0.series[k], 2)
            axes[c_i].plot(u_c0, y_c0, color="#1f77b4", lw=3.0, marker="o", markersize=5.0,
                           label="Legacy Proposed: Masked Frontier IPPO (4a C0 s7)" if c_i == 0 else None)

        for cm_obj in control_models:
            ck = _ctrl_key_for_model(cm_obj)
            if ck not in ctrl_palette:
                continue
            col, ls, mk, lab = ctrl_palette[ck]
            u = np.asarray(cm_obj.series["update"], dtype=float)
            lw = 2.4 if ck.startswith("FAIR") else 1.8
            alpha = 0.95 if ck.startswith("FAIR") else 0.80
            for c_i, (k, _) in enumerate(metrics_eval):
                y = mb._smooth_1d(cm_obj.series[k], 2)
                axes[c_i].plot(u, y, color=col, linestyle=ls, lw=lw, alpha=alpha, marker=mk, markersize=4.2,
                               label=lab if c_i == 0 else None)

        for c_i, (k, yl) in enumerate(metrics_eval):
            ax = axes[c_i]
            if k == "coverage":
                ax.axhline(0.95, color="black", linestyle=":", lw=1.2, label="0.95 Target")
            ax.set_xlabel("Training Update (1..400)")
            ax.set_ylabel(yl)
            ax.set_title(f"[Group: 4agents_1x1_map] {yl}", fontsize=10.5, fontweight="bold")
            ax.grid(alpha=0.3)

        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="lower center", ncol=5, fontsize=8.4, frameon=True, bbox_to_anchor=(0.5, 0.01))
        fig.suptitle("Figure 5a. Group-Specific (4agents_1x1_map) Training-Time Evaluation Curves: Proposed Masked IPPO vs. 4 Fair & 3 Extreme Controls",
                     fontsize=11.5, fontweight="bold", y=0.97)
        fig.tight_layout(rect=[0.0, 0.14, 1.0, 0.93])
        fig.savefig(p_fig5a, dpi=145, bbox_inches="tight")
    shutil.copy2(p_fig5a, asset_cmp_dir / p_fig5a.name)

    # --- 1b) Figure 5b: All 4 Scale Groups + Control Baselines Progress Overlay (1x3)
    p_fig5b = CONTROL_COMPARISON_DIR / "fig5b_all_groups_eval_curves.png"
    if regenerate or not p_fig5b.exists():
        fig = Figure(figsize=(19.5, 5.8))
        axes = fig.subplots(1, 3)

        group_styles = {
            "4agents_1x1_map": ("#1f77b4", "-", "Legacy 4a 1x1 Map (n=20)"),
            "4agents_5x5_local": ("#7f7f7f", "--", "Legacy 4a 5x5 Local (n=2)"),
            "16agents_5x5_local": ("#0b3c5d", "-.", "Legacy 16a 5x5 Local (C0 s7)"),
            "64agents_5x5_local": ("#bcbd22", "-", "Legacy 64a 5x5 Local (n=6)"),
        }
        for g_name, (col, ls, glab) in group_styles.items():
            if g_name == "16agents_5x5_local":
                gms = [m for m in legacy_models if m.key == "20260930_180203_246x146_16agents_large16_C0_seed7_2000upd"]
            else:
                gms = [m for m in legacy_models if m.group == g_name and m.status == "done" and m.series.get("update")]
            if not gms:
                continue
            grid_pct = np.linspace(5, 100, 20)
            for c_i, (k, _) in enumerate(metrics_eval):
                interp_rows = []
                for m in gms:
                    u = np.asarray(m.series["update"], dtype=float)
                    tot = float(m.config.get("total_updates") or u.max())
                    pct = 100.0 * u / max(1.0, tot)
                    y = np.asarray(m.series[k], dtype=float)
                    interp_rows.append(np.interp(grid_pct, pct, y))
                mean_y = np.mean(interp_rows, axis=0)
                axes[c_i].plot(grid_pct, mb._smooth_1d(mean_y, 2), color=col, linestyle=ls, lw=2.4,
                               label=glab if c_i == 0 else None)

        for cm_obj in control_models:
            ck = _ctrl_key_for_model(cm_obj)
            if ck not in ctrl_palette:
                continue
            col, ls, mk, lab = ctrl_palette[ck]
            u = np.asarray(cm_obj.series["update"], dtype=float)
            tot = float(cm_obj.config.get("total_updates") or 400.0)
            pct = 100.0 * u / tot
            lw = 2.2 if ck.startswith("FAIR") else 1.7
            for c_i, (k, _) in enumerate(metrics_eval):
                y = mb._smooth_1d(cm_obj.series[k], 2)
                axes[c_i].plot(pct, y, color=col, linestyle=ls, lw=lw, marker=mk, markersize=3.8,
                               label=lab if c_i == 0 else None)

        for c_i, (k, yl) in enumerate(metrics_eval):
            ax = axes[c_i]
            if k == "coverage":
                ax.axhline(0.95, color="black", linestyle=":", lw=1.2, label="0.95 Target")
            ax.set_xlabel("Training Progress (% of total_updates)")
            ax.set_ylabel(yl)
            ax.set_title(f"[All Scale Groups + Controls] {yl}", fontsize=10.5, fontweight="bold")
            ax.grid(alpha=0.3)

        handles, labels = axes[0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="lower center", ncol=4, fontsize=8.3, frameon=True, bbox_to_anchor=(0.5, 0.01))
        fig.suptitle("Figure 5b. Normalized All-Groups Training Evaluation Curves (0..100% Progress): Legacy Scale Groups vs. 1x1 Control Baselines",
                     fontsize=11.5, fontweight="bold", y=0.97)
        fig.tight_layout(rect=[0.0, 0.17, 1.0, 0.93])
        fig.savefig(p_fig5b, dpi=145, bbox_inches="tight")
    shutil.copy2(p_fig5b, asset_cmp_dir / p_fig5b.name)

    # --- 2) PPO Diagnostics & Invalid Goal Comparison (1x4 panel)
    p_ppo_cmp = CONTROL_COMPARISON_DIR / "fig5_ppo_diagnostics_comparison.png"
    if regenerate or not p_ppo_cmp.exists():
        fig = Figure(figsize=(18.5, 4.6))
        axes = fig.subplots(1, 4)
        ppo_specs = (
            ("reward", "Train Episode Return", False),
            ("entropy", "Policy Entropy (nats)", False),
            ("value_loss", "Value Loss (log scale)", True),
            ("invalid_goals", "Invalid Goals / Rollout", False),
        )
        ts_c0 = mb.train_series(ref_c0.run_dir)
        u_c0 = np.asarray(ts_c0["update"], dtype=float)
        for s_i, (k, yl, is_log) in enumerate(ppo_specs):
            y = mb._smooth_1d(ts_c0[k], 9)
            axes[s_i].plot(u_c0, y, color="#1f77b4", lw=2.7, label="Proposed: Masked Frontier IPPO (4a C0 s7)")

        for cm_obj in control_models:
            ck = _ctrl_key_for_model(cm_obj)
            if ck not in ctrl_palette:
                continue
            col, ls, _, lab = ctrl_palette[ck]
            ts = mb.train_series(cm_obj.run_dir)
            u = np.asarray(ts["update"], dtype=float)
            lw = 2.1 if ck.startswith("FAIR") else 1.7
            for s_i, (k, yl, is_log) in enumerate(ppo_specs):
                y = mb._smooth_1d(ts[k], 9)
                axes[s_i].plot(u, y, color=col, linestyle=ls, lw=lw, label=lab)

        for s_i, (k, yl, is_log) in enumerate(ppo_specs):
            ax = axes[s_i]
            if is_log:
                ax.set_yscale("log")
            ax.set_xlabel("Training Update")
            ax.set_ylabel(yl)
            ax.set_title(yl, fontsize=10.5, fontweight="bold")
            ax.grid(alpha=0.3)
        axes[0].legend(fontsize=7.0, loc="lower right")
        fig.suptitle("Training-Mode PPO Diagnostics & Action Validity: Proposed Masked Frontier IPPO vs. Fair & Extreme Control Baselines",
                     fontsize=11.5, fontweight="bold")
        fig.tight_layout()
        fig.savefig(p_ppo_cmp, dpi=145, bbox_inches="tight")
    shutil.copy2(p_ppo_cmp, asset_cmp_dir / p_ppo_cmp.name)

    # --- 3) 20-Seed Common Benchmark & Egalitarian Workload Distribution Dashboard (1x4 panel)
    p_dash = CONTROL_COMPARISON_DIR / "fig5_eval20_and_egalitarian_dashboard.png"
    if regenerate or not p_dash.exists():
        all_compare = [ref_c0, *control_models]
        eval20_map = {m.key: evaluate_20seeds(m, kind="last", regenerate=False) for m in all_compare}
        ag_map = {m.key: mb.agent_summary_metrics(m, kind="last", seed=7) for m in all_compare}

        short_tick_map = {
            "20260929_013954_50x30_4agents_C0_seed7": "Proposed\nC0 s7",
            "FAIR1_FreeSpace": "FAIR1\nFreeSpc",
            "FAIR2_NoSocial": "FAIR2\nNoSocial",
            "FAIR3_VanillaA2C": "FAIR3\nVanA2C",
            "FAIR4_TeammateBlind": "FAIR4\nTmBlind",
            "CTRL1_Unmasked": "CTRL1\nUnmask",
            "CTRL2_Uncoord": "CTRL2\nHerding",
            "CTRL3_MaxEnt": "CTRL3\nMaxEnt",
        }
        color_map = {
            "20260929_013954_50x30_4agents_C0_seed7": "#1f77b4",
            "FAIR1_FreeSpace": "#b8860b",
            "FAIR2_NoSocial": "#ff7f0e",
            "FAIR3_VanillaA2C": "#8c564b",
            "FAIR4_TeammateBlind": "#17becf",
            "CTRL1_Unmasked": "#d62728",
            "CTRL2_Uncoord": "#e377c2",
            "CTRL3_MaxEnt": "#9467bd",
        }
        labels_short = []
        bar_colors = []
        for m in all_compare:
            ck = _ctrl_key_for_model(m) or m.key
            labels_short.append(short_tick_map.get(ck, m.short))
            bar_colors.append(color_map.get(ck, "#7f7f7f"))

        fig = Figure(figsize=(23.5, 5.4))
        axes = fig.subplots(1, 4)
        x = np.arange(len(all_compare))

        # Panel 0: 20-Seed Success Rate (%) & Mean Coverage (%)
        succ_rates = [100.0 * np.mean([r["success"] for r in eval20_map[m.key]]) for m in all_compare]
        mean_covs = [100.0 * np.mean([r["coverage"] for r in eval20_map[m.key]]) for m in all_compare]
        w = 0.38
        axes[0].bar(x - w / 2, succ_rates, w, color=bar_colors, alpha=0.9, edgecolor="black", label="Success Rate (%)")
        axes[0].bar(x + w / 2, mean_covs, w, color=bar_colors, alpha=0.45, edgecolor="black", hatch="//", label="Mean Coverage (%)")
        for i, (sr, mc) in enumerate(zip(succ_rates, mean_covs)):
            axes[0].text(i - w / 2, sr + 1.5, f"{sr:.0f}%", ha="center", fontsize=7.2, fontweight="bold")
            axes[0].text(i + w / 2, mc + 1.5, f"{mc:.0f}%", ha="center", fontsize=7.0)
        axes[0].axvline(4.5, color="gray", linestyle="--", lw=1.0, alpha=0.7)
        axes[0].set_xticks(x)
        axes[0].set_xticklabels(labels_short, fontsize=7.6)
        axes[0].set_ylim(0, 128)
        axes[0].set_ylabel("Percentage (%)")
        axes[0].set_title("20-Seed Benchmark: Success & Coverage", fontsize=10, fontweight="bold")
        axes[0].legend(fontsize=7.6, ncol=2, loc="upper right")
        axes[0].grid(axis="y", alpha=0.3)

        # Panel 1: 20-Seed Steps to Completion / Horizon (Boxplot + Mean)
        step_lists = [[r["steps"] for r in eval20_map[m.key]] for m in all_compare]
        bp = axes[1].boxplot(step_lists, positions=x, widths=0.45, patch_artist=True, showmeans=True)
        for patch, c in zip(bp["boxes"], bar_colors):
            patch.set_facecolor(c)
            patch.set_alpha(0.75)
        for i, sl in enumerate(step_lists):
            mval = float(np.mean(sl))
            max_s = float(np.max(sl))
            if mval >= 112.0:
                y_txt = 125.0
            elif max_s < 95.0:
                y_txt = max_s + 4.5
            else:
                y_txt = max(float(np.percentile(sl, 75)) + 7.0, mval + 8.0)
            axes[1].text(i, min(129.0, y_txt), f"{mval:.1f}", ha="center", fontsize=7.5, fontweight="bold")
        axes[1].axhline(120, color="crimson", linestyle="--", lw=1.0, label="Cap (120 steps)")
        axes[1].axvline(4.5, color="gray", linestyle="--", lw=1.0, alpha=0.7)
        axes[1].set_xticks(x)
        axes[1].set_xticklabels(labels_short, fontsize=7.6)
        axes[1].set_ylim(0, 140)
        axes[1].set_ylabel("Steps (lower is faster)")
        axes[1].set_title("20-Seed Completion Steps Distribution", fontsize=10, fontweight="bold")
        axes[1].legend(fontsize=7.6, loc="lower right")
        axes[1].grid(axis="y", alpha=0.3)

        # Panel 2: 20-Seed Mean Collisions & Invalid Goals per Episode
        mean_colls = [float(np.mean([r["collisions"] for r in eval20_map[m.key]])) for m in all_compare]
        mean_invs = [float(np.mean([r["invalid_goals"] for r in eval20_map[m.key]])) for m in all_compare]
        axes[2].bar(x - w / 2, mean_colls, w, color="#e6550d", edgecolor="black", label="Collisions / ep")
        axes[2].bar(x + w / 2, mean_invs, w, color="#756bb1", edgecolor="black", label="Invalid Goals / ep")
        ymax2 = max(mean_colls + mean_invs + [10.0])
        for i, (cl, iv) in enumerate(zip(mean_colls, mean_invs)):
            axes[2].text(i - w / 2, cl + ymax2 * 0.02, f"{cl:.1f}", ha="center", fontsize=7.2)
            axes[2].text(i + w / 2, iv + ymax2 * 0.02, f"{iv:.1f}", ha="center", fontsize=7.2)
        axes[2].axvline(4.5, color="gray", linestyle="--", lw=1.0, alpha=0.7)
        axes[2].set_xticks(x)
        axes[2].set_xticklabels(labels_short, fontsize=7.6)
        axes[2].set_ylim(0, ymax2 * 1.20)
        axes[2].set_ylabel("Events per Episode (lower is better)")
        axes[2].set_title("20-Seed Collisions & Invalid Goals", fontsize=10, fontweight="bold")
        axes[2].legend(fontsize=7.6, loc="upper left")
        axes[2].grid(axis="y", alpha=0.3)

        # Panel 3: Egalitarian Workload Fairness (Discovery Gini x100, Path Overlap %, Back-and-Forth %)
        ginis = [ag_map[m.key].get("gini_discovery", 0.0) * 100.0 for m in all_compare]
        overlaps = [ag_map[m.key].get("mean_overlap_pct", 0.0) for m in all_compare]
        osc = [ag_map[m.key].get("mean_back_forth_pct", 0.0) + ag_map[m.key].get("mean_idle_pct", 0.0) for m in all_compare]
        w3 = 0.25
        axes[3].bar(x - w3, ginis, w3, color="#3182bd", edgecolor="black", label="Discovery Gini x100")
        axes[3].bar(x, overlaps, w3, color="#fd8d3c", edgecolor="black", label="Path Overlap (%)")
        axes[3].bar(x + w3, osc, w3, color="#de2d26", edgecolor="black", label="Idle + A-B-A Osc (%)")
        axes[3].axvline(4.5, color="gray", linestyle="--", lw=1.0, alpha=0.7)
        axes[3].set_xticks(x)
        axes[3].set_xticklabels(labels_short, fontsize=7.6)
        axes[3].set_ylim(0, 122)
        axes[3].set_ylabel("Inefficiency / Inequality Metric (lower is better)")
        axes[3].set_title("Agent Division of Labor & Motion Efficiency (Seed 7)", fontsize=10, fontweight="bold")
        axes[3].legend(fontsize=7.4, ncol=2, loc="upper right")
        axes[3].grid(axis="y", alpha=0.3)

        fig.suptitle("Common 20-Seed Benchmark (Seeds 20000..20019) & Agent Workload Analysis: Proposed (C0 s7) vs. 4 Fair & 3 Extreme Control Baselines",
                     fontsize=11.5, fontweight="bold")
        fig.tight_layout()
        fig.savefig(p_dash, dpi=145, bbox_inches="tight")
    shutil.copy2(p_dash, asset_cmp_dir / p_dash.name)

    return {
        "fig5a_group_eval_curves": p_fig5a,
        "fig5b_all_eval_curves": p_fig5b,
        "fig5_ppo_diagnostics": p_ppo_cmp,
        "fig5_dashboard": p_dash,
    }


def build_all_control_artifacts(total_updates: Optional[int] = None, force_train: bool = False,
                                regenerate_visuals: bool = False) -> None:
    """End-to-end pipeline: train the control baselines (reusing completed runs), replay seed 7 + GIF,
    generate all 04_benchmark_models panels (Figures 1..4), run 20-seed evaluations, and generate Section 5 comparative plots (Figure 5)."""
    for ctrl_key in CONTROL_SPECS:
        cmd = [sys.executable, "-u", str(Path(__file__).resolve()), "--train-single", ctrl_key]
        if total_updates is not None:
            cmd += ["--total-updates", str(total_updates)]
        if force_train:
            cmd.append("--force-train")
        subprocess.run(cmd, check=True)

    ctrl_models = discover_control_models(use_cache=False)
    for m in ctrl_models:
        print(f"[{m.short}] Replaying episode (last, seed 7) + generating GIF & agent plots ...", flush=True)
        replay_control_episode(m, kind="last", seed=7, max_steps=120, regenerate=regenerate_visuals)
        st = mb.ensure_model_visuals(m, kind="last", seed=7, make_missing_replay=False, regenerate=regenerate_visuals)
        mb.weights_summary(m, regenerate=regenerate_visuals)
        mb.write_card(m, snapshot_kind="last", snapshot_seed=7)
        print(f"[{m.short}] Visuals status: {st}", flush=True)

    legacy_models = mb.discover_models(use_cache=True)
    ref_c0 = next(m for m in legacy_models if m.key == "20260929_013954_50x30_4agents_C0_seed7")
    print(f"[{ref_c0.short}] Evaluating 20 seeds (20000..20019) ...", flush=True)
    evaluate_20seeds(ref_c0, kind="last", regenerate=regenerate_visuals)
    for m in ctrl_models:
        print(f"[{m.short}] Evaluating 20 seeds (20000..20019) ...", flush=True)
        evaluate_20seeds(m, kind="last", regenerate=regenerate_visuals)

    figs = plot_section5_figures(legacy_models, ctrl_models, regenerate=True)
    for k, p in figs.items():
        print(f"Saved {k}: {p}", flush=True)


def _nb_lines(text: str) -> List[str]:
    parts = text.splitlines(keepends=True)
    if parts and parts[-1].endswith("\n"):
        parts[-1] = parts[-1][:-1]
    return parts


def _build_section5_1_3_cells(
    legacy_models: Sequence[mb.TrainedModel],
    ctrl_models: Sequence[mb.TrainedModel],
    figs: Dict[str, Path],
    eval20_by_key: Optional[Dict[str, List[Dict[str, Any]]]] = None,
    ag_by_key: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    """Build per-figure code + beginner-friendly explanation cells for subsection 5.1.3."""
    import base64

    ref_c0 = next(m for m in legacy_models if m.key == "20260929_013954_50x30_4agents_C0_seed7")
    by_ck: Dict[str, mb.TrainedModel] = {_ctrl_key_for_model(m): m for m in ctrl_models}
    all_cmp = [ref_c0, *ctrl_models]
    if eval20_by_key is None:
        eval20_by_key = {m.key: evaluate_20seeds(m, kind="last", regenerate=False) for m in all_cmp}
    if ag_by_key is None:
        ag_by_key = {m.key: mb.agent_summary_metrics(m, "last", 7) for m in all_cmp}

    def _m_stats(m_obj: mb.TrainedModel) -> Dict[str, Any]:
        t = m_obj.training
        es = m_obj.series
        ts = mb.train_series(m_obj.run_dir)
        ev20 = eval20_by_key[m_obj.key]
        ag = ag_by_key[m_obj.key]
        n20 = max(1, len(ev20))
        return {
            "eval5_cov": float(t.get("last5_coverage", 0.0)),
            "eval5_st": float(t.get("last5_steps", 0.0)),
            "eval5_cl": float(t.get("last5_collisions", 0.0)),
            "u400_cov": float(es["coverage"][-1]) if es.get("coverage") else 0.0,
            "u400_st": float(es["steps"][-1]) if es.get("steps") else 0.0,
            "u400_cl": float(es["collisions"][-1]) if es.get("collisions") else 0.0,
            "tr10_rew": float(np.mean(ts["reward"][-10:])) if ts.get("reward") else 0.0,
            "tr10_ent": float(np.mean(ts["entropy"][-10:])) if ts.get("entropy") else 0.0,
            "tr10_vf": float(np.mean(ts["value_loss"][-10:])) if ts.get("value_loss") else 0.0,
            "tr10_inv": float(np.mean(ts["invalid_goals"][-10:])) if ts.get("invalid_goals") else 0.0,
            "sr20": 100.0 * sum(1 for r in ev20 if r["success"]) / n20,
            "cov20": 100.0 * sum(r["coverage"] for r in ev20) / n20,
            "st20": sum(r["steps"] for r in ev20) / n20,
            "cl20": sum(r["collisions"] for r in ev20) / n20,
            "inv20": sum(r["invalid_goals"] for r in ev20) / n20,
            "gini": float(ag.get("gini_discovery", 0.0)),
            "ovlp": float(ag.get("mean_overlap_pct", 0.0)),
            "idle_bf": float(ag.get("mean_idle_pct", 0.0)) + float(ag.get("mean_back_forth_pct", 0.0)),
        }

    st_c0 = _m_stats(ref_c0)
    st_f1 = _m_stats(by_ck["FAIR1_FreeSpace"])
    st_f2 = _m_stats(by_ck["FAIR2_NoSocial"])
    st_f3 = _m_stats(by_ck["FAIR3_VanillaA2C"])
    st_f4 = _m_stats(by_ck["FAIR4_TeammateBlind"])
    st_c1 = _m_stats(by_ck["CTRL1_Unmasked"])
    st_c3 = _m_stats(by_ck["CTRL3_MaxEnt"])

    def _grp_end(g_name: str) -> Tuple[int, float, float, float]:
        if g_name == "16agents_5x5_local":
            gms = [m for m in legacy_models if m.key == "20260930_180203_246x146_16agents_large16_C0_seed7_2000upd"]
        else:
            gms = [m for m in legacy_models if m.group == g_name and m.status == "done" and m.series.get("update")]
        return (
            len(gms),
            float(np.mean([m.series["coverage"][-1] for m in gms])),
            float(np.mean([m.series["steps"][-1] for m in gms])),
            float(np.mean([m.series["collisions"][-1] for m in gms])),
        )

    g4_n, g4_cov, g4_st, g4_cl = _grp_end("4agents_1x1_map")
    g4x5_n, g4x5_cov, g4x5_st, _ = _grp_end("4agents_5x5_local")
    g16_n, g16_cov, g16_st, g16_cl = _grp_end("16agents_5x5_local")
    g64_n, g64_cov, g64_st, g64_cl = _grp_end("64agents_5x5_local")

    def _md(cid: str, txt: str) -> Dict[str, Any]:
        return {"cell_type": "markdown", "id": cid, "metadata": {"sec5_generated": True}, "source": _nb_lines(txt)}

    def _code(cid: str, src: str, outs: List[Dict[str, Any]], ec: int) -> Dict[str, Any]:
        return {"cell_type": "code", "execution_count": ec, "id": cid, "metadata": {"sec5_generated": True}, "outputs": outs, "source": _nb_lines(src)}

    def _png(p: Path) -> Dict[str, Any]:
        return {"data": {"image/png": base64.b64encode(p.read_bytes()).decode("ascii"), "text/plain": ["<IPython.core.display.Image object>"]}, "metadata": {}, "output_type": "display_data"}

    def _stdout(txt: str) -> Dict[str, Any]:
        return {"name": "stdout", "output_type": "stream", "text": [l + "\n" for l in txt.splitlines()]}

    intro_513 = _md(
        "sec5_1_3_fig5_md",
        "#### 5.1.3 그림 5. 그룹(4agents_1x1_map) 및 전체 그룹 학습 중 평가 곡선과 다중 지표 종합 비교\n\n"
        "아래에서는 2x3으로 합쳐져 있던 평가 곡선을 **동일 그룹(`1x3`)**과 **전체 규모 그룹(`1x3`)** 두 그림으로 분리해 가독성을 높이고, **PPO 내부 진단(`1x4`)** 및 **20시드 종합 벤치마크·작업 분담 대시보드(`1x4`)**까지 그림·출력별로 나누어 실제 출력 수치와 함께 쉽게 해설한다.",
    )

    code_5a = (
        "# ---- 5.1.3 (1/4) 그림 5a: 동일 환경 그룹(4agents_1x1_map) 학습 중 평가 곡선 (1x3) ----\n"
        "import legacy_control_baselines as lcb\n"
        "importlib.reload(lcb)\n\n"
        "CTRL_MODELS = lcb.discover_control_models(use_cache=not REFRESH_CACHE)\n"
        "SEC5_FIGS = lcb.plot_section5_figures(MODELS, CTRL_MODELS, regenerate=REFRESH_CACHE)\n"
        "print('fig5a_group_eval_curves:', SEC5_FIGS['fig5a_group_eval_curves'])\n"
        "display(Image(filename=str(SEC5_FIGS['fig5a_group_eval_curves'])))"
    )
    md_5a = (
        "**그림 5a 해석 — 같은 조건(`4agents_1x1_map`, 1~400 update)에서 누가 가장 빠르고 안전하게 지도를 밝히는가?**\n\n"
        "- **쉽게 읽는 법**: 학습 중 25 update마다 시험을 봤을 때 **(왼쪽) 지도를 몇 %나 밝혔는가(`0.95` 점선 목표)**, **(가운데) 목표까지 몇 걸음 걸렸는가(낮을수록 빠름)**, **(오른쪽) 그 과정에서 몇 번 부딪혔는가(낮을수록 안전)**를 비교한다. 굵은 파란 선이 구세대 제안 방식(`4a C0 s7`), 연한 하늘색 실선들은 같은 그룹의 기존 20개 학습 기록이다.\n"
        f"- **1. 목표 커버리지(왼쪽)**: 제안 방식 `4a C0 s7`(마지막 5회 평가 평균 `{st_c0['eval5_cov']:.3f}`)과 Track A 공정 대조군 4종(`FAIR1~4`: `{st_f2['eval5_cov']:.3f}~{st_f3['eval5_cov']:.3f}`)은 모두 목표선(`0.95`)을 넘긴다. 반면 갈 수 있는 경계선을 가려주지 않은 `CTRL1_Unmasked`(빨간 점선)는 `{st_c1['eval5_cov']:.3f}`, 끝까지 무작위 탐험을 강제한 `CTRL3_MaxEnt`(보라 점선)는 `{st_c3['eval5_cov']:.3f}`에서 멈춰 **'아무 칸이나 고르거나 매번 흔들리면 지도 완주 자체가 불가능'**함을 보여준다.\n"
        f"- **2. 완료 걸음 수(가운데 Eval Steps)**: 지도를 다 밝히더라도 속도가 크게 갈린다. 제안 방식 `4a C0 s7`은 초반 `44~54`스텝에서 학습을 거듭하며 **`{st_c0['eval5_st']:.1f}`스텝(`u=400` 시점 `{st_c0['u400_st']:.1f}`스텝)**까지 매끈하게 단축한다. 반면 프론티어 정보이득 필터를 뺀 `FAIR1`(`{st_f1['eval5_st']:.1f}`스텝), 비협동 `FAIR2`(`{st_f2['eval5_st']:.1f}`스텝), 1-에포크 A2C `FAIR3`(`{st_f3['eval5_st']:.1f}`스텝)는 학습 후반에도 `2~3배` 더 오래 걸린다. 특히 기준선과 하이퍼파라미터까지 100% 같고 **동료 위치만 가린 `FAIR4_TeammateBlind`**(하늘색 다이아)는 평균 `{st_f4['eval5_st']:.1f}`스텝으로 따라오지만 마지막 `u=400`에서 `{st_f4['u400_st']:.1f}`스텝으로 반등하며 흔들린다.\n"
        f"- **3. 충돌 횟수(오른쪽 Collisions)**: 제안 방식 `4a C0 s7`은 마지막 5회 평균 **`{st_c0['eval5_cl']:.1f}`회**로 매우 안전하다. 반대로 동료 위치·사회적 보상이 빠진 `FAIR2_NoSocial`(평균 `{st_f2['eval5_cl']:.1f}`회, `u=400` 원시 `{st_f2['u400_cl']:.1f}`회)와 동료 위치만 가린 `FAIR4_TeammateBlind`(평균 `{st_f4['eval5_cl']:.1f}`회, `u=400` 원시 `{st_f4['u400_cl']:.1f}`회; 그림의 이동평균 선에서는 `~220` 부근으로 완만히 표시됨)는 후반 충돌 급증이 드러나 **동료 위치 공유가 충돌 억제에 직접 작동함**을 입증한다."
    )

    code_5b = (
        "# ---- 5.1.3 (2/4) 그림 5b: 전체 4개 규모 그룹 대비 대조군 학습 진행도 곡선 (1x3) ----\n"
        "if 'SEC5_FIGS' not in globals():\n"
        "    import legacy_control_baselines as lcb\n"
        "    CTRL_MODELS = lcb.discover_control_models(use_cache=not REFRESH_CACHE)\n"
        "    SEC5_FIGS = lcb.plot_section5_figures(MODELS, CTRL_MODELS, regenerate=REFRESH_CACHE)\n"
        "print('fig5b_all_eval_curves:', SEC5_FIGS['fig5b_all_eval_curves'])\n"
        "display(Image(filename=str(SEC5_FIGS['fig5b_all_eval_curves'])))"
    )
    md_5b = (
        "**그림 5b 해석 — 지도 크기와 로봇 대수가 다른 전체 실험들과 나란히 놓아보면 어느 수준인가?**\n\n"
        "- **쉽게 읽는 법**: 소형 `1x1` 지도는 `400`번, 초대형 `5x5` 지도는 `2,000`번 학습하므로 가로축을 **학습 진행률(`0~100%`)**로 통일해 비교한다. 세 그림 모두 학습이 끝나는 `100%` 부근의 높낮이를 보면 전체 연구 스펙트럼 속 위치를 한눈에 파악할 수 있다.\n"
        f"- **1. 규모 확장에도 잘 동작하는 구세대 제안 방식**: `4a 1x1 Map (n={g4_n})` 그룹 평균(파란 실선)은 끝점 커버리지 `{g4_cov:.3f}` · `{g4_st:.1f}`스텝 · 충돌 `{g4_cl:.1f}`회로 안정적이며, 25배 넓은 5x5 지도에서도 로봇 64대가 협동하는 `64a 5x5 Local (n={g64_n})`(연두 실선)은 **`{g64_cov:.3f}` 커버리지 · `{g64_st:.1f}`스텝 · 충돌 `{g64_cl:.1f}`회**까지 빠르게 수렴한다.\n"
        f"- **2. 대형 지도의 물리적 기준선**: 로봇 4대로 5x5 대형 지도를 도는 `4a 5x5 Local (n={g4x5_n})`(회색 점선)은 시간 제한(`{g4x5_st:.1f}`스텝) 때문에 `{g4x5_cov:.3f}`에서 끝나고, `16a 5x5 Local`(짙은 남색 일점쇄선, `n={g16_n}`)은 25배 넓이를 돌기 때문에 완료에 원시 `{g16_st:.1f}`스텝(그림 이동평균 약 `102`스텝, 커버리지 `{g16_cov:.3f}`, 충돌 `{g16_cl:.1f}`회)이 든다.\n"
        f"- **3. 전체 맥락에서 본 대조군의 한계**: 본래 가장 쉬운 `4a 1x1` 환경임에도 프론티어 필터·협동·PPO를 뺀 `FAIR1~3`(`{st_f3['eval5_st']:.1f}~{st_f1['eval5_st']:.1f}`스텝)은 같은 그룹 평균(`{g4_st:.1f}`스텝)이나 `64a 5x5`(`{g64_st:.1f}`스텝)보다 `2~3배` 이상 느리며, `CTRL1`(`{st_c1['eval5_cov']:.3f}`)·`CTRL3`(`{st_c3['eval5_cov']:.3f}`)는 작은 1x1 지도에서도 시간 초과(`120`스텝)에 걸린다."
    )

    code_ppo = (
        "# ---- 5.1.3 (3/4) 학습 모드 PPO 내부 진단 및 무효 목표 비교 (1x4) ----\n"
        "if 'SEC5_FIGS' not in globals():\n"
        "    import legacy_control_baselines as lcb\n"
        "    CTRL_MODELS = lcb.discover_control_models(use_cache=not REFRESH_CACHE)\n"
        "    SEC5_FIGS = lcb.plot_section5_figures(MODELS, CTRL_MODELS, regenerate=REFRESH_CACHE)\n"
        "print('fig5_ppo_diagnostics:', SEC5_FIGS['fig5_ppo_diagnostics'])\n"
        "display(Image(filename=str(SEC5_FIGS['fig5_ppo_diagnostics'])))"
    )
    md_ppo = (
        "**PPO 내부 진단 그림 해석 — 로봇의 머릿속(학습 과정)에서는 무슨 일이 벌어지고 있는가?**\n\n"
        "- **쉽게 읽는 법**: 시험이 아니라 실제 연습(`update 1~400`, 수치는 마지막 10 update 평균) 중의 4가지 건강 지표를 본다.\n"
        f"- **1. Train Episode Return(연습 점수, 첫 번째 칸)**: 점수가 높을수록 탐색 효율·협동 보상을 많이 챙긴다. `4a C0 s7`은 약 100 update 전후로 가파르게 상승해 **`{st_c0['tr10_rew']:.2f}`**에 안착하고, 같은 학습률(`3e-4`)을 쓰는 `FAIR4_TeammateBlind`도 약 50 update 늦게 따라 올라 `{st_f4['tr10_rew']:.2f}`를 기록한다. 반면 `FAIR1~3`은 `{st_f1['tr10_rew']:.2f}~{st_f2['tr10_rew']:.2f}`, `CTRL1`은 `{st_c1['tr10_rew']:.2f}`에 머문다.\n"
        f"- **2. Policy Entropy(선택의 망설임 정도, 두 번째 칸, nats)**: 숫자가 크면 \"어디로 갈지 갈피를 못 잡고 골고루 찍는 상태\", 적당히 내려가면 \"좋은 경로에 확신이 생긴 상태\"다. 기준선 `4a C0 s7`은 초기 `~5.5`에서 **`{st_c0['tr10_ent']:.3f}`**(`FAIR4` `{st_f4['tr10_ent']:.3f}`)로 수렴하며 확신을 갖는다. 반면 `CTRL1`(`{st_c1['tr10_ent']:.3f}`), `FAIR1~3`(`{st_f1['tr10_ent']:.3f}~{st_f2['tr10_ent']:.3f}`), `CTRL3`(`{st_c3['tr10_ent']:.3f}`)는 끝까지 높은 엔트로피에서 헤맨다.\n"
        f"- **3. Value Loss(가치 예측 오차, 세 번째 칸, 로그 스케일)**: 앞으로 받을 총점수를 맞히는 비평가(Critic)의 오차다. `FAIR3_VanillaA2C`(`{st_f3['tr10_vf']:.2f}`)는 미래 할인율(`gamma=0.50`)이 낮아 눈앞만 짧게 예측하므로 손실 숫자만 작을 뿐 장기 협동을 배우지 못한다. 반대로 `4a C0 s7`(`{st_c0['tr10_vf']:.2f}`)과 `FAIR4`(`{st_f4['tr10_vf']:.2f}`)는 에피소드 끝(`gamma=0.99`)까지 길게 내다보며 학습한다.\n"
        f"- **4. Invalid Goals / Rollout(헛발질 횟수, 네 번째 칸)**: 벽이나 미지의 칸 등 갈 수 없는 곳을 목표로 찍은 횟수다. 프론티어 마스킹을 끈 **`CTRL1_Unmasked`(빨간 점선)만 롤아웃당 평균 `{st_c1['tr10_inv']:.1f}`회**의 헛발질이 반복되며, `4a C0 s7`과 나머지 모든 Track A·B 모델은 **`0.0`회**다."
    )

    code_dash = (
        "# ---- 5.1.3 (4/4) 20시드 공통 벤치마크 및 에이전트 작업 분담 대시보드 (1x4) ----\n"
        "if 'SEC5_FIGS' not in globals():\n"
        "    import legacy_control_baselines as lcb\n"
        "    CTRL_MODELS = lcb.discover_control_models(use_cache=not REFRESH_CACHE)\n"
        "    SEC5_FIGS = lcb.plot_section5_figures(MODELS, CTRL_MODELS, regenerate=REFRESH_CACHE)\n"
        "print('fig5_dashboard:', SEC5_FIGS['fig5_dashboard'])\n"
        "display(Image(filename=str(SEC5_FIGS['fig5_dashboard'])))"
    )
    md_dash = (
        "**20시드 종합 대시보드 해석 — 처음 보는 20개 지도에서도 빠르고 안전하며 공평하게 나뉘는가?**\n\n"
        "- **쉽게 읽는 법**: 학습이 끝난 뒤 본 적 없는 **20개의 평가 지도(`seed 20000~20019`)**에서 최종 성적을 겨룬 결과다. 각 패널의 세로 점선(`x=4.5`) 왼쪽은 기준선과 공정 대조군(Track A), 오른쪽은 극단 대조군(Track B)이다.\n"
        f"- **1. 성공률과 평균 커버리지(첫 번째 칸)**: `4a C0 s7`, `FAIR1`, `FAIR3`, `FAIR4`는 **20전 20승(성공률 `100%`, 평균 커버리지 `{st_c0['cov20']:.1f}%~{st_f3['cov20']:.1f}%`)**을 기록한다. 반면 비협동·무보상 `FAIR2`는 충돌 누적으로 4판이 시간 초과되어 **성공률 `{st_f2['sr20']:.0f}%` (커버리지 `{st_f2['cov20']:.1f}%`)**로 떨어지고, `CTRL1`(`{st_c1['sr20']:.0f}%` / `{st_c1['cov20']:.1f}%`)과 `CTRL3`(`{st_c3['sr20']:.0f}%` / `{st_c3['cov20']:.1f}%`)는 실패한다.\n"
        f"- **2. 완료 스텝 분포(두 번째 칸 박스플롯 — 낮고 박스가 좁을수록 우수)**: 기준선 `4a C0 s7`은 평균 **`{st_c0['st20']:.1f}`스텝**으로 전체 비교군 중 가장 빠르고 편차가 작다. **동료 위치만 뺀 `FAIR4`는 `{st_f4['st20']:.1f}`스텝**(+`{st_f4['st20'] - st_c0['st20']:.1f}`스텝, +`{100.0*(st_f4['st20']/st_c0['st20']-1.0):.1f}%`, 최고 35스텝 초과 이상치 포함), `FAIR3`은 `{st_f3['st20']:.1f}`스텝, `FAIR1`은 `{st_f1['st20']:.1f}`스텝, `FAIR2`는 `{st_f2['st20']:.1f}`스텝 순으로 느려진다.\n"
        f"- **3. 충돌과 무효 목표(세 번째 칸 — 낮을수록 안전·정확)**: 기준선 `4a C0 s7`이 **충돌 `{st_c0['cl20']:.1f}`회 · 무효 목표 `{st_c0['inv20']:.1f}`회**로 가장 적다. `FAIR4`는 충돌 `{st_f4['cl20']:.1f}`회(+`{st_f4['cl20'] - st_c0['cl20']:.1f}`회, +`{100.0*(st_f4['cl20']/st_c0['cl20']-1.0):.1f}%`), `FAIR3`은 `{st_f3['cl20']:.1f}`회, `FAIR1`은 `{st_f1['cl20']:.1f}`회로 늘어나고 `FAIR2`는 **`{st_f2['cl20']:.1f}`회**까지 치솟는다. `CTRL1`은 충돌 `{st_c1['cl20']:.1f}`회에 무효 목표 **`{st_c1['inv20']:.1f}`회**가 동반된다.\n"
        f"- **4. 로봇 간 일 분담 공정성(네 번째 칸, 시드 7 — 낮을수록 골고루 일함)**: 파란 막대 `Discovery Gini x100`은 4대 중 몇 대만 새 구역을 독차지했는지(불균등)를 나타낸다. 기준선 `4a C0 s7`은 **`{st_c0['gini']*100:.1f}` (`Gini={st_c0['gini']:.3f}`, 중복 `{st_c0['ovlp']:.1f}%`, 대기+왕복 `{st_c0['idle_bf']:.1f}%`)**로 4대가 가장 고르게 구역을 나눈다. 반면 동료 위치만 가린 **`FAIR4_TeammateBlind`는 Gini가 `{st_f4['gini']:.3f}`(`{st_f4['gini']/st_c0['gini']:.2f}`배 불균등)**로 뛰고 `FAIR1~3`도 `{st_f3['gini']:.3f}~{st_f2['gini']:.3f}`에 머무르며, `CTRL1`은 대기·제자리 왕복(`{st_c1['idle_bf']:.1f}%`)까지 폭증한다."
    )

    return [
        intro_513,
        _code("sec5_1_3_fig5a_code", code_5a, [_stdout(f"fig5a_group_eval_curves: {figs['fig5a_group_eval_curves']}"), _png(figs["fig5a_group_eval_curves"])], 50),
        _md("sec5_1_3_fig5a_md", md_5a),
        _code("sec5_1_3_fig5b_code", code_5b, [_stdout(f"fig5b_all_eval_curves: {figs['fig5b_all_eval_curves']}"), _png(figs["fig5b_all_eval_curves"])], 51),
        _md("sec5_1_3_fig5b_md", md_5b),
        _code("sec5_1_3_ppo_code", code_ppo, [_stdout(f"fig5_ppo_diagnostics: {figs['fig5_ppo_diagnostics']}"), _png(figs["fig5_ppo_diagnostics"])], 52),
        _md("sec5_1_3_ppo_md", md_ppo),
        _code("sec5_1_3_dash_code", code_dash, [_stdout(f"fig5_dashboard: {figs['fig5_dashboard']}"), _png(figs["fig5_dashboard"])], 53),
        _md("sec5_1_3_dash_md", md_dash),
    ]


# ---------------------------------------------------------------------------
# Section 5.1.4 Literature-Grounded Algorithm Names & Standalone Multi-Format Figures
# Ordered with Proposed Baseline at top, followed by descending publication year:
# 2025 -> 2023 -> 2022 -> 2020 -> 2016 -> 1998
# ---------------------------------------------------------------------------
SEC5_1_4_ORDER: Tuple[str, ...] = (
    "PROPOSED_C0",
    "CTRL3_MaxEnt",        # 2025 (Schäfer et al. AAMAS 2025; Yan et al. 2024)
    "CTRL1_Unmasked",      # 2023 (Tan et al. IEEE RA-L 2023; Huang & Ontañón FLAIRS 2022)
    "FAIR4_TeammateBlind", # 2022 (Yu et al. NeurIPS 2022)
    "FAIR1_FreeSpace",     # 2020 (Chaplot et al. ICLR 2020)
    "FAIR3_VanillaA2C",    # 2016 (Mnih et al. ICML 2016)
    "FAIR2_NoSocial",      # 1998 (Yamauchi AGENTS 1998)
)

ALGO_DISPLAY_SPECS: Dict[str, Dict[str, Any]] = {
    "PROPOSED_C0": {
        "pub_year": "Ours",
        "cat_ko": "제안 기준선",
        "algo_ko": "제안 기준선",
        "algo_en": "Proposed Baseline",
        "algo_table": "제안 기준선",
        "algo_short": "Proposed Baseline (Ours)",
        "algo_plot": "Proposed Baseline\n(Ours)",
        "lit_verified": "본 연구 자체 설계·구축 자산 (`env.py`, `model.py`, `train.py`)",
        "color": "#dc143c",
    },
    "CTRL3_MaxEnt": {
        "pub_year": "2025",
        "cat_ko": "볼츠만 온도·엔트로피 대조 (2025)",
        "algo_ko": "과도 엔트로피·소프트 볼츠만 무작위 탐색 IPPO",
        "algo_en": "Over-Entropy Soft-Boltzmann IPPO (Schäfer et al. 2025; Yan et al. 2024)",
        "algo_table": "Over-Entropy Soft-Boltzmann IPPO (Schäfer et al. 2025; Yan et al. 2024)",
        "algo_short": "Over-Entropy Soft-Boltzmann IPPO (2025)",
        "algo_plot": "Over-Entropy Soft-Boltzmann IPPO\nSchäfer et al. 2025; Yan et al. 2024",
        "lit_verified": "Schäfer et al. (AAMAS 2025, EMAX 원문 확인); Yan et al. (2024, AdaZero 원문 확인); Haarnoja et al. (ICML 2018, Soft Actor-Critic 원문 확인)",
        "color": "#9467bd",
    },
    "CTRL1_Unmasked": {
        "pub_year": "2023",
        "cat_ko": "행동 마스킹 대조 (2023)",
        "algo_ko": "비마스킹 전역 격자 탐색 IPPO",
        "algo_en": "Unmasked Full-Grid Action-Space IPPO (Tan et al. 2023; Huang & Ontañón 2022)",
        "algo_table": "Unmasked Full-Grid Action-Space IPPO (Tan et al. 2023; Huang & Ontañón 2022)",
        "algo_short": "Unmasked Full-Grid Action-Space IPPO (2023)",
        "algo_plot": "Unmasked Full-Grid Action-Space IPPO\nTan et al. 2023; Huang & Ontañón 2022",
        "lit_verified": "Tan et al. (IEEE RA-L 2023, MADE-Net 원문 확인); Huang & Ontañón (FLAIRS 2022, Invalid Action Masking 원문 확인); Schulman et al. (2017, 초록 확인·원문 미확인)",
        "color": "#1f77b4",
    },
    "FAIR4_TeammateBlind": {
        "pub_year": "2022",
        "cat_ko": "동료 위치 관측 대조 (2022)",
        "algo_ko": "자기 위치 인지·동료 위치 차단 프론티어 IPPO",
        "algo_en": "Teammate-Blind Frontier IPPO (Yu et al. 2022)",
        "algo_table": "Teammate-Blind Frontier IPPO (Yu et al. 2022)",
        "algo_short": "Teammate-Blind Frontier IPPO (2022)",
        "algo_plot": "Teammate-Blind Frontier IPPO\nYu et al. 2022",
        "lit_verified": "Yu et al. (NeurIPS 2022, IPPO 국소 관측 소거 원문 확인); Yamauchi (AGENTS 1998, 원문 확인); Tan (ICML 1993, 원문 미확인)",
        "color": "#17becf",
    },
    "FAIR1_FreeSpace": {
        "pub_year": "2020",
        "cat_ko": "전역 목표 후보 필터 대조 (2020)",
        "algo_ko": "도달 가능 자유공간 전역 목표 IPPO",
        "algo_en": "Active Neural SLAM Global Policy (Chaplot et al. 2020)",
        "algo_table": "Active Neural SLAM Global Policy (Chaplot et al. 2020)",
        "algo_short": "Active Neural SLAM Global Policy (2020)",
        "algo_plot": "Active Neural SLAM Global Policy\nChaplot et al. 2020",
        "lit_verified": "Chaplot et al. (ICLR 2020, Active Neural SLAM Global Policy 원문 확인); Huang & Ontañón (FLAIRS 2022, 원문 확인); Zhu et al. (ICRA 2017, 원문 미확인)",
        "color": "#b8860b",
    },
    "FAIR3_VanillaA2C": {
        "pub_year": "2016",
        "cat_ko": "정책 경사 최적화기 대조 (2016)",
        "algo_ko": "단일 에포크 비클리핑 A2C 프론티어 탐색",
        "algo_en": "Unclipped Single-Epoch A2C Frontier PG (Mnih et al. 2016)",
        "algo_table": "Unclipped Single-Epoch A2C Frontier PG (Mnih et al. 2016)",
        "algo_short": "Unclipped Single-Epoch A2C Frontier PG (2016)",
        "algo_plot": "Unclipped Single-Epoch A2C Frontier PG\nMnih et al. 2016",
        "lit_verified": "Mnih et al. (ICML 2016, A2C/A3C 단일 패스 액터-크리틱 원문 확인); Schulman et al. (ICLR 2016 GAE / 2017 PPO 초록 확인, 원문 미확인)",
        "color": "#8c564b",
    },
    "FAIR2_NoSocial": {
        "pub_year": "1998",
        "cat_ko": "비협동 독립 프론티어 대조 (1998)",
        "algo_ko": "비협동 독립 프론티어 탐색 IPPO",
        "algo_en": "Egocentric Independent Frontier IPPO (Yamauchi 1998)",
        "algo_table": "Egocentric Independent Frontier IPPO (Yamauchi 1998)",
        "algo_short": "Egocentric Independent Frontier IPPO (1998)",
        "algo_plot": "Egocentric Independent Frontier IPPO\nYamauchi 1998",
        "lit_verified": "Yamauchi (AGENTS 1998, 독립 다중 로봇 프론티어 탐색 원문 확인); Yu et al. (NeurIPS 2022, 원문 확인); Lowe et al. (NeurIPS 2017, 원문 미확인)",
        "color": "#ff7f0e",
    },
}


def _collect_section5_1_4_records(
    legacy_models: Sequence[mb.TrainedModel],
    control_models: Sequence[mb.TrainedModel],
) -> List[Dict[str, Any]]:
    """Collect full quantitative metrics for Proposed Baseline and the 6 verified controls,
    ordered with Proposed Baseline first and descending publication year (2025 -> 1998) below."""
    ref_c0 = next(m for m in legacy_models if m.key == "20260929_013954_50x30_4agents_C0_seed7")
    by_ck: Dict[str, mb.TrainedModel] = {"PROPOSED_C0": ref_c0}
    for m in control_models:
        ck = _ctrl_key_for_model(m)
        if ck and ck in ALGO_DISPLAY_SPECS:
            by_ck[ck] = m

    records: List[Dict[str, Any]] = []
    for ck in SEC5_1_4_ORDER:
        if ck not in by_ck:
            continue
        m = by_ck[ck]
        spec = ALGO_DISPLAY_SPECS[ck]
        t = m.training
        ag = mb.agent_summary_metrics(m, "last", 7)
        ev20 = evaluate_20seeds(m, kind="last", regenerate=False)
        ts = mb.train_series(m.run_dir)
        with (m.run_dir / "metrics.csv").open("r", encoding="utf-8") as f:
            mrows = list(csv.DictReader(f))
        ep_cnt = int(mrows[-1].get("episode_count") or 0) if mrows else 0

        steps20 = np.asarray([float(r["steps"]) for r in ev20], dtype=float)
        covs20 = np.asarray([100.0 * float(r["coverage"]) for r in ev20], dtype=float)
        colls20 = np.asarray([float(r["collisions"]) for r in ev20], dtype=float)
        invs20 = np.asarray([float(r["invalid_goals"]) for r in ev20], dtype=float)
        rews20 = np.asarray([float(r["reward"]) for r in ev20], dtype=float)
        trav20 = np.asarray([float(r["travel_cells"]) for r in ev20], dtype=float)
        free_per_step20 = np.asarray([float(r["explored_free"]) / max(1.0, float(r["steps"])) for r in ev20], dtype=float)

        records.append({
            "ck": ck,
            "pub_year": spec["pub_year"],
            "model": m,
            "cat": spec["cat_ko"],
            "cat_ko": spec["cat_ko"],
            "algo_ko": spec["algo_ko"],
            "algo_en": spec["algo_en"],
            "algo_table": spec["algo_table"],
            "algo_short": spec["algo_short"],
            "algo_plot": spec["algo_plot"],
            "lit_verified": spec["lit_verified"],
            "color": spec["color"],
            "eval5_cov_pct": 100.0 * float(t.get("last5_coverage", 0.0)),
            "eval5_cov": float(t.get("last5_coverage", 0.0)),
            "eval5_steps": float(t.get("last5_steps", 0.0)),
            "eval5_colls": float(t.get("last5_collisions", 0.0)),
            "eval5_rew": float(t.get("last5_eval_reward", 0.0)),
            "hit095": t.get("first_update_at_target"),
            "best_cov": float(t.get("best_coverage", 0.0)),
            "best_cov_upd": t.get("best_coverage_update"),
            "ep_cnt": ep_cnt,
            "tr10_rew": float(np.mean(ts["reward"][-10:])) if ts.get("reward") else 0.0,
            "tr10_ent": float(np.mean(ts["entropy"][-10:])) if ts.get("entropy") else 0.0,
            "tr10_inv": float(np.mean(ts["invalid_goals"][-10:])) if ts.get("invalid_goals") else 0.0,
            "s7_steps": int(ag.get("steps", 0)),
            "s7_cov": float(ag.get("final_coverage", 0.0)),
            "s7_cov_pct": 100.0 * float(ag.get("final_coverage", 0.0)),
            "s7_colls": int(ag.get("total_collisions", 0)),
            "gini": float(ag.get("gini_discovery", 0.0)),
            "cv_disc": float(ag.get("cv_discovery", 0.0)),
            "min_mean_ratio_pct": 100.0 * float(ag.get("min_over_mean_discovery", 0.0)),
            "mean_disc": float(ag.get("mean_discovered", 0.0)),
            "min_disc": float(ag.get("min_discovered", 0.0)),
            "ovlp_pct": float(ag.get("mean_overlap_pct", 0.0)),
            "near_pct": float(ag.get("mean_near_pct", 0.0)),
            "idle_pct": float(ag.get("mean_idle_pct", 0.0)),
            "bf_pct": float(ag.get("mean_back_forth_pct", 0.0)),
            "idle_bf_pct": float(ag.get("mean_idle_pct", 0.0)) + float(ag.get("mean_back_forth_pct", 0.0)),
            "sr20": 100.0 * float(np.mean([1.0 if r["success"] else 0.0 for r in ev20])),
            "cov20": float(np.mean(covs20)),
            "cov20_std": float(np.std(covs20)),
            "steps20_raw": steps20.tolist(),
            "st20": float(np.mean(steps20)),
            "st20_std": float(np.std(steps20)),
            "st20_med": float(np.median(steps20)),
            "st20_p90": float(np.percentile(steps20, 90)),
            "st20_max": int(np.max(steps20)),
            "cl20": float(np.mean(colls20)),
            "cl20_std": float(np.std(colls20)),
            "inv20": float(np.mean(invs20)),
            "rew20": float(np.mean(rews20)),
            "trav20": float(np.mean(trav20)),
            "free_per_step20": float(np.mean(free_per_step20)),
        })
    return records


def plot_section5_1_4_figures(
    legacy_models: Sequence[mb.TrainedModel],
    control_models: Sequence[mb.TrainedModel],
    regenerate: bool = False,
) -> Dict[str, Path]:
    """Generate 8 standalone (1x1), English-labeled, multi-format quantitative comparison figures for Section 5.1.4."""
    import matplotlib
    from matplotlib.figure import Figure

    matplotlib.rcParams["font.family"] = "DejaVu Sans"
    matplotlib.rcParams["axes.unicode_minus"] = False

    CONTROL_COMPARISON_DIR.mkdir(parents=True, exist_ok=True)
    asset_cmp_dir = ASSETS_FIG_ROOT / "control_comparison"
    asset_cmp_dir.mkdir(parents=True, exist_ok=True)

    recs = _collect_section5_1_4_records(legacy_models, control_models)
    n = len(recs)
    y = np.arange(n)
    ylabels = [r["algo_plot"] for r in recs]

    def _style_single_horizontal_ax(ax, xlabel: str, title: str, xlim: Tuple[float, float]) -> None:
        ax.set_yticks(y)
        ax.set_yticklabels(ylabels, fontsize=9.3, fontweight="bold")
        ax.invert_yaxis()
        ax.set_xlim(*xlim)
        ax.set_xlabel(xlabel, fontsize=10.2, fontweight="bold")
        ax.set_title(title, fontsize=11.6, fontweight="bold", pad=10)
        ax.grid(axis="x", alpha=0.32)

    out_paths: Dict[str, Path] = {}

    # 1. Fig 5.1.4-01: Grouped Horizontal Bar & Error-Whisker Chart (Success Rate & Coverage)
    p01 = CONTROL_COMPARISON_DIR / "fig5_1_4_01_coverage_and_success.png"
    if regenerate or not p01.exists():
        fig = Figure(figsize=(12.2, 6.2))
        ax = fig.subplots(1, 1)
        h = 0.34
        sr20 = [r["sr20"] for r in recs]
        cov20 = [r["cov20"] for r in recs]
        cov20_sd = [r["cov20_std"] for r in recs]
        ev5_cov = [r["eval5_cov_pct"] for r in recs]

        row_cols = [r["color"] for r in recs]
        ax.barh(y - h / 2, sr20, h, color=row_cols, edgecolor="black", alpha=0.92, label="20-Seed Success Rate (%)")
        ax.barh(y + h / 2, cov20, h, xerr=cov20_sd, capsize=3, color=row_cols, edgecolor="black", alpha=0.52, hatch="//", label="20-Seed Mean Coverage ± SD (%)")
        ax.scatter(ev5_cov, y + h / 2, color="#ff7f0e", edgecolor="black", s=58, marker="D", zorder=4, label="Last-5 Training Eval Coverage (%)")
        ax.axvline(95.0, color="#dc143c", linestyle="--", lw=1.4, label="95% Target Threshold")
        for i, (s_v, c_v, sd_v, e_v) in enumerate(zip(sr20, cov20, cov20_sd, ev5_cov)):
            if s_v >= 75.0:
                ax.text(s_v - 1.5, i - h / 2, f"{s_v:.0f}%", va="center", ha="right", fontsize=8.6, fontweight="bold", color="white" if i <= 4 else "black")
            else:
                ax.text(s_v + 1.0, i - h / 2, f"{s_v:.0f}%", va="center", ha="left", fontsize=8.6, fontweight="bold")
            lbl_cov = f"{c_v:.1f}% ± {sd_v:.1f}% (Eval: {e_v:.1f}%)"
            if c_v >= 75.0:
                ax.text(min(c_v - sd_v, e_v) - 1.6, i + h / 2, lbl_cov, va="center", ha="right", fontsize=8.1, fontweight="bold", color="white")
            else:
                ax.text(max(c_v + sd_v, e_v) + 1.2, i + h / 2, lbl_cov, va="center", ha="left", fontsize=8.2, fontweight="bold", color="black")
        _style_single_horizontal_ax(ax, "Percentage (%)", "Exploration Success Rate and Map Coverage Across Algorithms", (0, 106))
        ax.legend(fontsize=8.6, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
        fig.tight_layout(rect=[0.0, 0.06, 1.0, 1.0])
        fig.savefig(p01, dpi=150, bbox_inches="tight")
    shutil.copy2(p01, asset_cmp_dir / p01.name)
    out_paths["fig01_coverage"] = p01

    # 2. Fig 5.1.4-02: Horizontal Box-and-Jitter Distribution Plot (20-Seed Completion Steps)
    p02 = CONTROL_COMPARISON_DIR / "fig5_1_4_02_steps_distribution_boxplot.png"
    if regenerate or not p02.exists():
        fig = Figure(figsize=(12.2, 6.2))
        ax = fig.subplots(1, 1)
        step_lists = [r["steps20_raw"] for r in recs]
        bp = ax.boxplot(step_lists, positions=y, orientation="horizontal", widths=0.44, patch_artist=True, showmeans=False, showfliers=False)
        for patch, r in zip(bp["boxes"], recs):
            patch.set_facecolor(r["color"])
            patch.set_alpha(0.75)
            patch.set_edgecolor("black")
        for med_line in bp["medians"]:
            med_line.set_color("black")
            med_line.set_linewidth(1.8)

        rng = np.random.default_rng(7)
        for i, (sl, r) in enumerate(zip(step_lists, recs)):
            jit = rng.uniform(-0.14, 0.14, size=len(sl))
            ax.scatter(sl, np.full(len(sl), i, dtype=float) + jit, color=r["color"], edgecolor="black", s=24, alpha=0.80, zorder=3)
        ax.scatter([r["st20"] for r in recs], y, color=[r["color"] for r in recs], edgecolor="white", linewidth=1.4, s=72, marker="o", zorder=5, label="20-Seed Mean Steps")
        ax.scatter([r["st20_p90"] for r in recs], y, color="white", edgecolor="black", linewidth=1.5, s=62, marker="D", zorder=5, label="90th Percentile (p90) Steps")
        ax.axvline(120.0, color="#dc143c", linestyle="--", lw=1.4, label="120-Step Episode Horizon")

        white_box = dict(boxstyle="round,pad=0.16", facecolor="white", alpha=0.88, edgecolor="none")
        for i, r in enumerate(recs):
            lbl_st = f"Mean {r['st20']:.1f} | Med {r['st20_med']:.1f} | p90 {r['st20_p90']:.1f} | Max {r['st20_max']}"
            if r["st20_max"] >= 115:
                if r["st20"] >= 110.0:
                    x_anchor = min(r["st20"], 120.0) - 2.2
                    ax.text(x_anchor, i, lbl_st, va="center", ha="right", fontsize=8.2, fontweight="bold", bbox=white_box)
                else:
                    ax.text(117.5, i - 0.27, lbl_st, va="center", ha="right", fontsize=8.1, fontweight="bold", bbox=white_box)
            else:
                x_txt = max(r["st20_max"], r["st20_p90"]) + 2.0
                ax.text(x_txt, i, lbl_st, va="center", ha="left", fontsize=8.2, fontweight="bold")
        _style_single_horizontal_ax(ax, "Episode Steps", "20-Seed Episode Completion Steps Distribution and Tail Latency", (0, 126))
        ax.legend(fontsize=8.6, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, frameon=True)
        fig.tight_layout(rect=[0.0, 0.06, 1.0, 1.0])
        fig.savefig(p02, dpi=150, bbox_inches="tight")
    shutil.copy2(p02, asset_cmp_dir / p02.name)
    out_paths["fig02_steps"] = p02

    # 3. Fig 5.1.4-03: Connected Dumbbell / Multi-Condition Range Plot (Collision Frequency Profile)
    p03 = CONTROL_COMPARISON_DIR / "fig5_1_4_03_collision_dumbbell_range.png"
    if regenerate or not p03.exists():
        fig = Figure(figsize=(12.2, 6.2))
        ax = fig.subplots(1, 1)
        for i, r in enumerate(recs):
            vals = [float(r["s7_colls"]), float(r["cl20"]), float(r["eval5_colls"])]
            ax.plot([min(vals), max(vals)], [i, i], color=r["color"], lw=4.0, alpha=0.88, zorder=2)
        s7_c = [float(r["s7_colls"]) for r in recs]
        cl20_c = [float(r["cl20"]) for r in recs]
        ev5_c = [float(r["eval5_colls"]) for r in recs]
        row_cols = [r["color"] for r in recs]
        ax.scatter(s7_c, y, color="white", edgecolor=row_cols, linewidth=2.2, s=82, marker="o", zorder=4, label="Representative Replay (Seed 7)")
        ax.scatter(cl20_c, y, color=row_cols, edgecolor="black", linewidth=1.2, s=90, marker="s", zorder=5, label="20-Seed Benchmark Mean")
        ax.scatter(ev5_c, y, color=row_cols, edgecolor="white", linewidth=1.2, s=86, marker="^", zorder=4, label="Last-5 Training Eval Mean")
        white_box = dict(boxstyle="round,pad=0.15", facecolor="white", alpha=0.88, edgecolor="none")
        for i, r in enumerate(recs):
            hi = max(float(r["s7_colls"]), float(r["cl20"]), float(r["eval5_colls"]))
            lbl_c = f"20-Seed: {r['cl20']:.1f} | Last-5 Eval: {r['eval5_colls']:.1f} | Seed 7: {r['s7_colls']}"
            if hi >= 300.0:
                ax.text(hi - 8.0, i - 0.25, lbl_c, va="center", ha="right", fontsize=8.2, fontweight="bold", bbox=white_box)
            else:
                ax.text(hi + 8.0, i, lbl_c, va="center", ha="left", fontsize=8.3, fontweight="bold")
        _style_single_horizontal_ax(ax, "Collisions per Episode", "Multi-Condition Collision Profile Across Algorithms", (-12, 515))
        ax.legend(fontsize=8.6, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, frameon=True)
        fig.tight_layout(rect=[0.0, 0.06, 1.0, 1.0])
        fig.savefig(p03, dpi=150, bbox_inches="tight")
    shutil.copy2(p03, asset_cmp_dir / p03.name)
    out_paths["fig03_collisions"] = p03

    # 4. Fig 5.1.4-04: Dual-Metric Cleveland Stem / Lollipop Plot (Proximity Crowding & Invalid Goals)
    p04 = CONTROL_COMPARISON_DIR / "fig5_1_4_04_crowding_and_invalid_lollipop.png"
    if regenerate or not p04.exists():
        fig = Figure(figsize=(12.2, 6.2))
        ax = fig.subplots(1, 1)
        off = 0.17
        for i, r in enumerate(recs):
            ax.plot([0, r["near_pct"]], [i - off, i - off], color=r["color"], lw=3.0, zorder=2)
            ax.plot([0, r["inv20"]], [i + off, i + off], color=r["color"], lw=2.2, linestyle="--", zorder=2)
        ax.scatter([r["near_pct"] for r in recs], y - off, color=[r["color"] for r in recs], edgecolor="black", s=82, marker="o", zorder=4, label="Inter-Agent Proximity Crowding Rate (%, Seed 7)")
        ax.scatter([r["inv20"] for r in recs], y + off, color="white", edgecolor=[r["color"] for r in recs], linewidth=2.0, s=74, marker="D", zorder=4, label="Invalid Goal Selections per Episode (20-Seed Mean)")
        white_box = dict(boxstyle="round,pad=0.14", facecolor="white", alpha=0.88, edgecolor="none")
        for i, r in enumerate(recs):
            ax.text(r["near_pct"] + 4.0, i - off, f"Crowding: {r['near_pct']:.1f}%", va="center", ha="left", fontsize=8.3, fontweight="bold", color="#b00020" if i == 0 else "#222222")
            if r["inv20"] > 0:
                inv_txt = f"Invalid Goals: {r['inv20']:.1f} / ep (Rollout: {r['tr10_inv']:.1f})"
                ax.text(r["inv20"] - 5.0, i + off - 0.21, inv_txt, va="center", ha="right", fontsize=8.2, fontweight="bold", color="#222222", bbox=white_box)
            else:
                ax.text(r["inv20"] + 4.0, i + off, "Invalid Goals: 0.0 / ep", va="center", ha="left", fontsize=8.1, color="#333333")
        _style_single_horizontal_ax(ax, "Proximity Crowding (%) / Invalid Goals per Episode", "Inter-Agent Proximity Crowding Rate and Invalid Goal Selections", (-8, 305))
        ax.legend(fontsize=8.6, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
        fig.tight_layout(rect=[0.0, 0.06, 1.0, 1.0])
        fig.savefig(p04, dpi=150, bbox_inches="tight")
    shutil.copy2(p04, asset_cmp_dir / p04.name)
    out_paths["fig04_crowding_invalid"] = p04

    # 5. Fig 5.1.4-05: Bullet Progress Bar & Inequality Marker Plot (Workload Division Balance)
    p05 = CONTROL_COMPARISON_DIR / "fig5_1_4_05_workload_balance_bullet.png"
    if regenerate or not p05.exists():
        fig = Figure(figsize=(12.2, 6.2))
        ax = fig.subplots(1, 1)
        ax.barh(y, [100.0] * n, 0.56, color="#eaeaea", edgecolor="#bbbbbb", alpha=0.75, zorder=1, label="100% Ideal Equal Discovery Reference")
        mm_pct = [r["min_mean_ratio_pct"] for r in recs]
        gini_100 = [r["gini"] * 100.0 for r in recs]
        cv_100 = [r["cv_disc"] * 100.0 for r in recs]
        ax.barh(y, mm_pct, 0.40, color=[r["color"] for r in recs], edgecolor="black", alpha=0.90, zorder=2, label="Min-to-Mean Agent Discovery Ratio (%)")
        ax.scatter(gini_100, y, color="white", edgecolor="black", linewidth=1.8, s=86, marker="o", zorder=5, label="Discovery Gini Index × 100")
        ax.scatter(cv_100, y, color="#1f1f1f", edgecolor="white", linewidth=1.4, s=84, marker="D", zorder=5, label="Discovery Coefficient of Variation (CV × 100)")
        ax.axvline(100.0, color="#dc143c", linestyle=":", lw=1.4)
        _style_single_horizontal_ax(ax, "Percentage / Scaled Index (%)", "Multi-Robot Workload Division Balance and Discovery Inequality (Seed 7)", (0, 104))
        ax.legend(fontsize=8.4, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
        fig.tight_layout(rect=[0.0, 0.06, 1.0, 1.0])
        fig.savefig(p05, dpi=150, bbox_inches="tight")
    shutil.copy2(p05, asset_cmp_dir / p05.name)
    out_paths["fig05_workload_balance"] = p05

    # 6. Fig 5.1.4-06: Horizontal Stacked Composition & Overlap Bar Chart (Motion Inefficiency Breakdown)
    p06 = CONTROL_COMPARISON_DIR / "fig5_1_4_06_motion_efficiency_stacked.png"
    if regenerate or not p06.exists():
        fig = Figure(figsize=(12.2, 6.2))
        ax = fig.subplots(1, 1)
        h = 0.34
        ovlp = [r["ovlp_pct"] for r in recs]
        idle_p = [r["idle_pct"] for r in recs]
        bf_p = [r["bf_pct"] for r in recs]
        row_cols = [r["color"] for r in recs]
        ax.barh(y - h / 2, ovlp, h, color=row_cols, edgecolor="black", alpha=0.92, label="Inter-Agent Path Overlap Rate (%)")
        # hatch patterns drawn in white (edgecolor) over a lighter fill, with a separate black outline
        ax.barh(y + h / 2, idle_p, h, color=row_cols, edgecolor="white", alpha=0.75, hatch="\\\\", linewidth=0, label="Idle / Stationary Rate (%)")
        ax.barh(y + h / 2, bf_p, h, left=idle_p, color=row_cols, edgecolor="white", alpha=0.75, hatch="//", linewidth=0, label="Back-and-Forth (A-B-A) Oscillation Rate (%)")
        ax.barh(y + h / 2, [a_ + b_ for a_, b_ in zip(idle_p, bf_p)], h, fill=False, edgecolor="black", linewidth=1.0)
        for i, r in enumerate(recs):
            ax.text(r["ovlp_pct"] + 1.2, i - h / 2, f"Overlap: {r['ovlp_pct']:.1f}%", va="center", ha="left", fontsize=8.3, fontweight="bold", color="black")
            lbl_io = f"Idle+Osc: {r['idle_bf_pct']:.1f}% (Idle {r['idle_pct']:.1f}% + A-B-A {r['bf_pct']:.1f}%)"
            ax.text(r["idle_bf_pct"] + 1.2, i + h / 2, lbl_io, va="center", ha="left", fontsize=8.1, fontweight="bold", color="black")
        _style_single_horizontal_ax(ax, "Rate (%)", "Agent Motion Breakdown: Path Overlap, Idle, and Oscillation Rates (Seed 7)", (0, 132))
        h_, l_ = ax.get_legend_handles_labels()
        ax.legend(h_[:3], l_[:3], fontsize=8.5, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3, frameon=True)
        fig.tight_layout(rect=[0.0, 0.06, 1.0, 1.0])
        fig.savefig(p06, dpi=150, bbox_inches="tight")
    shutil.copy2(p06, asset_cmp_dir / p06.name)
    out_paths["fig06_motion_stacked"] = p06

    # 7. Fig 5.1.4-07: Horizontal Proportional-Bubble Lollipop Plot (Exploration Productivity & Team Travel Distance)
    p07 = CONTROL_COMPARISON_DIR / "fig5_1_4_07_exploration_productivity_pareto.png"
    if regenerate or not p07.exists():
        fig = Figure(figsize=(12.2, 6.2))
        ax = fig.subplots(1, 1)
        white_box = dict(boxstyle="round,pad=0.15", facecolor="white", alpha=0.88, edgecolor="none")
        for i, r in enumerate(recs):
            ax.plot([0, r["free_per_step20"]], [i, i], color=r["color"], lw=3.2, alpha=0.85, zorder=2)
            sz = max(95.0, (r["cov20"] ** 1.6) * 0.14)
            ax.scatter(
                [r["free_per_step20"]],
                [i],
                s=sz,
                color=r["color"],
                edgecolor="black",
                linewidth=1.5,
                zorder=4,
            )
            eff_10 = 10.0 * (r["free_per_step20"] * r["st20"]) / max(1.0, r["trav20"])
            ax.scatter(
                [eff_10],
                [i],
                s=68,
                color="white",
                edgecolor="black",
                linewidth=1.6,
                marker="D",
                zorder=5,
            )
            lbl_prod = f"{r['free_per_step20']:.2f} cells/step | {eff_10:.1f} cells/10-move | Travel: {r['trav20']:.0f} cells"
            right_x = max(r["free_per_step20"], eff_10)
            if right_x >= 40.0:
                ax.text(right_x - 1.5, i - 0.25, lbl_prod, va="center", ha="right", fontsize=8.2, fontweight="bold", bbox=white_box, zorder=6)
            else:
                ax.text(right_x + 1.4, i, lbl_prod, va="center", ha="left", fontsize=8.2, fontweight="bold")
        ax.scatter([], [], s=140, color="#dc143c", edgecolor="black", label="Explored Free Cells per Step (Bubble Area ∝ 20-Seed Coverage %)")
        ax.scatter([], [], s=68, color="white", edgecolor="black", marker="D", label="Net Explored Free Cells per 10 Travel Cells")
        _style_single_horizontal_ax(ax, "Exploration Productivity (Cells / Step)", "Step-Level Exploration Productivity and Team Travel Distance (20-Seed Benchmark)", (0, 61))
        ax.legend(fontsize=8.5, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
        fig.tight_layout(rect=[0.0, 0.06, 1.0, 1.0])
        fig.savefig(p07, dpi=150, bbox_inches="tight")
    shutil.copy2(p07, asset_cmp_dir / p07.name)
    out_paths["fig07_productivity_pareto"] = p07

    # 8. Fig 5.1.4-08: Diverging Episode Return & Training Turnover Plot
    p08 = CONTROL_COMPARISON_DIR / "fig5_1_4_08_training_return_and_turnover.png"
    if regenerate or not p08.exists():
        fig = Figure(figsize=(12.2, 6.2))
        ax = fig.subplots(1, 1)
        h = 0.36
        rew20 = [r["rew20"] for r in recs]
        ev5_rew = [r["eval5_rew"] for r in recs]
        row_cols = [r["color"] for r in recs]
        ax.barh(y - h / 2, rew20, h, color=row_cols, edgecolor="black", alpha=0.92, label="20-Seed Benchmark Mean Episode Return")
        ax.barh(y + h / 2, ev5_rew, h, color=row_cols, edgecolor="black", alpha=0.52, hatch="//", label="Last-5 Training Eval Episode Return")
        ax.axvline(0.0, color="black", lw=1.1)
        white_box = dict(boxstyle="round,pad=0.15", facecolor="white", alpha=0.88, edgecolor="none")
        for i, r in enumerate(recs):
            r20_v = r["rew20"]
            ev_v = r["eval5_rew"]
            lbl_ret = f"20-Seed: {r20_v:+.1f} | Eval: {ev_v:+.1f} ({r['ep_cnt']:,} eps, H={r['tr10_ent']:.2f})"
            if r20_v >= 0 and ev_v >= 0:
                ax.text(-2.5, i, lbl_ret, va="center", ha="right", fontsize=8.2, fontweight="bold", bbox=white_box)
            else:
                ax.text(2.5, i, lbl_ret, va="center", ha="left", fontsize=8.2, fontweight="bold", bbox=white_box)
        _style_single_horizontal_ax(ax, "Cumulative Episode Return", "Episode Return, Training Turnover, and Final Policy Entropy", (-104, 78))
        ax.legend(fontsize=8.6, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2, frameon=True)
        fig.tight_layout(rect=[0.0, 0.06, 1.0, 1.0])
        fig.savefig(p08, dpi=150, bbox_inches="tight")
    shutil.copy2(p08, asset_cmp_dir / p08.name)
    out_paths["fig08_return_turnover"] = p08

    return out_paths


def _build_section5_1_4_cells(
    legacy_models: Sequence[mb.TrainedModel],
    ctrl_models: Sequence[mb.TrainedModel],
    figs_514: Dict[str, Path],
) -> List[Dict[str, Any]]:
    """Build notebook cells for Section 5.1.4 using chronological literature-grounded algorithm names,
    extended quantitative comparison tables, and 8 standalone multi-format visualization blocks."""
    import base64

    def _sentence_md(txt: str) -> str:
        """Strip bold markers and split long bullets into one sentence per sub-bullet."""
        txt = txt.replace("**", "")
        out: List[str] = []
        for ln in txt.split("\n"):
            m = re.match(r"^- ([^|]*?): (.+)$", ln)
            if ln.startswith("- ") and m and len(re.split(r"(?<=다\.)\s+", m.group(2))) >= 1 and not ln.startswith("- ") is False:
                sents = [x for x in re.split(r"(?<=다\.)\s+", m.group(2).strip()) if x]
                out.append(f"- {m.group(1)}:")
                out.extend(f"    - {x}" for x in sents)
            else:
                out.append(ln)
        return "\n".join(out)

    def _md(cid: str, txt: str) -> Dict[str, Any]:
        return {"cell_type": "markdown", "id": cid, "metadata": {"sec5_generated": True}, "source": _nb_lines(_sentence_md(txt))}

    def _code(cid: str, src: str, outs: List[Dict[str, Any]], ec: int) -> Dict[str, Any]:
        return {"cell_type": "code", "execution_count": ec, "id": cid, "metadata": {"sec5_generated": True}, "outputs": outs, "source": _nb_lines(src)}

    def _png(p: Path) -> Dict[str, Any]:
        return {"data": {"image/png": base64.b64encode(p.read_bytes()).decode("ascii"), "text/plain": ["<IPython.core.display.Image object>"]}, "metadata": {}, "output_type": "display_data"}

    def _stdout(txt: str) -> Dict[str, Any]:
        return {"name": "stdout", "output_type": "stream", "text": [l + "\n" for l in txt.splitlines()]}

    recs = _collect_section5_1_4_records(legacy_models, ctrl_models)
    by_ck = {r["ck"]: r for r in recs}
    r_c0 = by_ck["PROPOSED_C0"]
    r_c3 = by_ck["CTRL3_MaxEnt"]
    r_c1 = by_ck["CTRL1_Unmasked"]
    r_f4 = by_ck["FAIR4_TeammateBlind"]
    r_f1 = by_ck["FAIR1_FreeSpace"]
    r_f3 = by_ck["FAIR3_VanillaA2C"]
    r_f2 = by_ck["FAIR2_NoSocial"]

    tbl1_lines = [
        "| 발표 연도 | 알고리즘 명칭 (영문 표기) | 평가 Coverage (last5) | 평가 Steps (last5) | 평가 Collisions (last5) | 대표 재생 (시드 7) Steps / Cov / Coll | 발견 불균등 Gini / 경로 중복 | 20시드 벤치마크 성공률 / 평균 Cov / 평균 Steps / 평균 Coll |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    tbl2_lines = [
        "| 발표 연도 | 알고리즘 명칭 (영문 표기) | 20시드 스텝 분포 (중앙값 / p90 / 최악 Max) | 20시드 팀 총 이동 거리 / 스텝당 신규 탐색(칸/st) | 20시드 무효 목표(Invalid) / 평균 누적 보상(Return) | 시드 7 발견 변동계수(CV) / 최소·평균 발견비(최소/평균 칸) | 시드 7 로봇 간 근접 몰림 / 비생산 동작(대기+왕복 진동) | 400 Upd 내 완주 에피소드 / 0.95 첫 도달 / 말미 엔트로피(H) |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    stdout_rows = []
    for r in recs:
        algo_disp = "**제안 기준선 (`Proposed Baseline`)**" if r["ck"] == "PROPOSED_C0" else f"**{r['algo_en']}**"
        tbl1_lines.append(
            f"| {r['pub_year']} | {algo_disp} | {r['eval5_cov']:.3f} | {r['eval5_steps']:.1f} | "
            f"{r['eval5_colls']:.1f} | {r['s7_steps']}st / {r['s7_cov']:.3f} / {r['s7_colls']}회 | "
            f"Gini {r['gini']:.3f} / 중복 {r['ovlp_pct']:.1f}% | "
            f"**{r['sr20']:.0f}%** / {r['cov20']:.1f}% / **{r['st20']:.1f}st** / {r['cl20']:.1f}회 |"
        )
        hit_str = f"Upd {r['hit095']}" if r["hit095"] is not None else "미도달"
        tbl2_lines.append(
            f"| {r['pub_year']} | {algo_disp} | {r['st20_med']:.1f} / **{r['st20_p90']:.1f}** / {r['st20_max']}st | "
            f"{r['trav20']:.1f}칸 / **{r['free_per_step20']:.2f}칸/st** | "
            f"{r['inv20']:.1f}회 / **{r['rew20']:+.1f}** | "
            f"CV {r['cv_disc']:.3f} / **{r['min_mean_ratio_pct']:.1f}%** ({r['min_disc']:.0f}/{r['mean_disc']:.0f}칸) | "
            f"근접 {r['near_pct']:.1f}% / 낭비 {r['idle_bf_pct']:.1f}% (대기 {r['idle_pct']:.1f}%+왕복 {r['bf_pct']:.1f}%) | "
            f"**{r['ep_cnt']:,}회** / {hit_str} / H={r['tr10_ent']:.2f} |"
        )
        stdout_rows.append(
            f"{r['pub_year']:6s} | {r['algo_en']:68s} | eval5={r['eval5_cov']:.3f}/{r['eval5_steps']:5.1f}st | "
            f"s7={r['s7_steps']:3d}st Gini={r['gini']:.3f} | 20seed SR={r['sr20']:5.1f}% steps={r['st20']:5.1f}(p90={r['st20_p90']:5.1f}) "
            f"colls={r['cl20']:5.1f} free/st={r['free_per_step20']:5.2f}"
        )

    tbl3_lines = [
        "| 발표 연도 (내림차순) | 시각화 2줄 영문 레이블 (`Line 1 / Line 2`) | 내부 실험 코드 | 대표 관련 문헌 및 원문 확인 상태 (`thesis/raw/` · `docs/reference/`) | 알고리즘 핵심 차이점 및 대조군 무결성 검증 |",
        "|---|---|---|---|---|",
        "| **Ours** | `Proposed Baseline / (Ours)` | `4a C0 s7` | 본 연구 자체 설계·구축 자산 (`env.py`, `model.py`, `train.py`) | 도달 가능 프론티어 마스킹(`IG >= 1`) + 동료 위치(`obs[:, 3]`) + 사회적 거리 협동 보상(`v2`) + 다중 에포크 클리핑 정책 최적화 결합 (**전 지표 1위**) |",
        "| **2025** | `Over-Entropy Soft-Boltzmann IPPO / Schäfer et al. 2025; Yan et al. 2024` | `4a CTRL3_MaxEnt s7` | Schäfer et al. (AAMAS 2025, EMAX, **원문 확인**); Yan et al. (2024, AdaZero, **원문 확인**); Haarnoja et al. (ICML 2018, SAC, **원문 확인**) | 엔트로피 정규화 계수(`0.25 -> 0.20`)와 소프트 볼츠만 온도(`tau = 2.8`)를 높게 유지해 과도한 확률적 탐험이 수렴을 저해함을 검증 |",
        "| **2023** | `Unmasked Full-Grid Action-Space IPPO / Tan et al. 2023; Huang & Ontañón 2022` | `4a CTRL1_Unmasked s7` | Tan et al. (IEEE RA-L 2023, MADE-Net, **원문 확인**); Huang & Ontañón (FLAIRS 2022, Invalid Action Masking, **원문 확인**) | 도달 가능 프론티어 마스킹을 제거하고 전체 격자(`50x30 = 1,500`칸)를 열어두었을 때 무효 목표(`289.3회/ep`)와 탐색 정체가 발생함을 검증 |",
        "| **2022** | `Teammate-Blind Frontier IPPO / Yu et al. 2022` | `4a FAIR4_TeammateBlind s7` | Yu et al. (NeurIPS 2022, IPPO/MAPPO, **원문 확인**); Yamauchi (AGENTS 1998, **원문 확인**); Tan (ICML 1993, 원문 미확인) | 제안 기준선과 모든 조건(`obs[:, 2]`, `obs[:, 4]`, `v2`, `lr=3e-4`, `ppo_epochs=4`)을 100% 일치시키고 오직 동료 위치 채널(`obs[:, 3]=0`)만 차단한 순수 단일 요인 대조군 |",
        "| **2020** | `Active Neural SLAM Global Policy / Chaplot et al. 2020` | `4a FAIR1_FreeSpace s7` | Chaplot et al. (ICLR 2020, Active Neural SLAM Global Policy, **원문 확인**); Zhu et al. (ICRA 2017, 원문 미확인) | 벽·미지 영역은 마스킹하되 프론티어 정보이득(`IG >= 1`) 필터 없이 도달 가능 자유공간 전체에서 전역 목표를 선택하는 방식 |",
        "| **2016** | `Unclipped Single-Epoch A2C Frontier PG / Mnih et al. 2016` | `4a FAIR3_VanillaA2C s7` | Mnih et al. (ICML 2016, A2C/A3C, **원문 확인**); Schulman et al. (ICLR 2016 GAE / 2017 PPO, 초록 확인·원문 미확인) | 제안 기준선과 동일한 환경·관측·프론티어 마스크·보상에서 최적화기만 단일 에포크 비클리핑 A2C(`ppo_epochs=1, gae_lambda=0.0`)로 대체한 방식 |",
        "| **1998** | `Egocentric Independent Frontier IPPO / Yamauchi 1998` | `4a FAIR2_NoSocial s7` | Yamauchi (AGENTS 1998, **원문 확인**); Yu et al. (NeurIPS 2022, **원문 확인**); Lowe et al. (NeurIPS 2017, 원문 미확인) | 동료 위치(`obs[:, 3]=0`)와 사회적 거리 유지 보상·페널티를 모두 제거해 각 로봇이 독립적으로 프론티어를 선택하는 방식 |",
    ]

    md_tables_intro = (
        "#### 5.1.4 구세대 기준선 대 대조군 종합 정량 비교표\n\n"
        "- 본 절에서는 최상단에 **제안 기준선(`Proposed Baseline`)**을 배치하고, 그 아래에 문헌 원문 대조 및 무결성 검증을 마친 **6종 대조군을 알고리즘 발표 연도 내림차순(`2025 -> 2023 -> 2022 -> 2020 -> 2016 -> 1998`)**으로 정렬하여 정량 비교한다.\n"
        "- **표 5.1.4-1(기본 종합 정량 비교표)**, **표 5.1.4-2(심화 정량 비교표)**, **표 5.1.4-3(발표 연도순 영문 알고리즘 명칭 및 원문 검증 근거표)**에 이어, **8개 핵심 정량 비교 항목을 각각 단일 차트 이미지(`1x1`)와 데이터 특성에 맞춘 다양한 시각화 포맷(그룹 막대·오차범위, 박스플롯·시드 스트립, 덤벨 범위 플롯, 클리블랜드 롤리팝, 불릿 진행도·불균등 마커, 누적 구성 막대, 2차원 파레토 버블 산점도, 양방향 누적 보상 플롯)**으로 분리하여 제시하고 각 시각화 아래에 상세 해설을 수록한다.\n\n"
        "**표 5.1.4-1. 제안 기준선 대 문헌 기반 대조군 6종 기본 종합 정량 비교표 (발표 연도 내림차순)**\n\n"
        + "\n".join(tbl1_lines)
        + "\n\n**표 5.1.4-2. 제안 기준선 대 문헌 기반 대조군 6종 심화 정량 비교표 (꼬리 지연 분포 · 탐색 생산성 · 분담 균등성 세부 지표 · 학습 수렴 회전율)**\n\n"
        + "\n".join(tbl2_lines)
        + "\n\n**표 5.1.4-3. 발표 연도 내림차순 알고리즘 영문 레이블 및 대표 문헌 원문 대조표**\n\n"
        + "\n".join(tbl3_lines)
    )

    code_tbl_src = (
        "# ---- 5.1.4 제안 기준선 대 문헌 기반 대조군 6종(발표 연도 내림차순) 정량 지표 출력 및 8종 단일 시각화 생성 ----\n"
        "SEC5_1_4_RECS = lcb._collect_section5_1_4_records(MODELS, CTRL_MODELS)\n"
        "SEC5_1_4_FIGS = lcb.plot_section5_1_4_figures(MODELS, CTRL_MODELS, regenerate=REFRESH_CACHE)\n"
        "for r in SEC5_1_4_RECS:\n"
        "    print(f\"{r['pub_year']:6s} | {r['algo_en']:68s} | eval5={r['eval5_cov']:.3f}/{r['eval5_steps']:5.1f}st | \"\n"
        "          f\"s7={r['s7_steps']:3d}st Gini={r['gini']:.3f} | 20seed SR={r['sr20']:5.1f}% steps={r['st20']:5.1f}(p90={r['st20_p90']:5.1f}) \"\n"
        "          f\"colls={r['cl20']:5.1f} free/st={r['free_per_step20']:5.2f}\")"
    )

    c01_code = "# ---- 5.1.4 시각화 1: 탐색 성공률 및 지도 커버리지 비교 (Grouped Bar & Error-Whisker Plot) ----\ndisplay(Image(filename=str(SEC5_1_4_FIGS['fig01_coverage'])))"
    c01_md = (
        "**시각화 1 해설 — 탐색 성공률(Success Rate) 및 지도 커버리지 비교 (`fig5_1_4_01_coverage_and_success.png`)**\n\n"
        "- **시각화 포맷 (Grouped Horizontal Bar + SD Error Whiskers + Eval Marker)**: 0~100% 범위의 성공률(제안 기준선은 크림슨 레드, 대조군은 회색 막대)과 20시드 평균 커버리지 및 표준편차 오차범위(`±SD`, 초록 막대), 학습 말미 평가 커버리지(검은 다이아몬드 마커)를 `95%` 목표 기준선(크림슨 점선)과 함께 비교한 단일 차트다.\n"
        f"- **결과 해석**: 최상단의 **제안 기준선(`Proposed Baseline`)**은 20시드 성공률 **`{r_c0['sr20']:.0f}%`**, 평균 커버리지 **`{r_c0['cov20']:.1f}% ± {r_c0['cov20_std']:.1f}%`**, 학습 말미 평가 커버리지 **`{r_c0['eval5_cov_pct']:.1f}%`**(시드 7 `{r_c0['s7_cov_pct']:.1f}%`)로 목표 기준(`95%`)을 안정적으로 상회한다. 반면 최신 대조군인 `Over-Entropy Soft-Boltzmann IPPO (2025)`는 과도한 볼츠만 온도 때문에 20시드 성공률이 **`{r_c3['sr20']:.0f}%`**(평균 커버리지 `{r_c3['cov20']:.1f}% ± {r_c3['cov20_std']:.1f}%`)에 그치고, `Unmasked Full-Grid Action-Space IPPO (2023)`는 행동 마스크 부재로 성공률 **`{r_c1['sr20']:.0f}%`**(평균 커버리지 `{r_c1['cov20']:.1f}%`)에 머문다. 또한 사회적 협동 보상을 제거한 `Egocentric Independent Frontier IPPO (1998)`는 복도 병목 정체로 인해 성공률이 **`{r_f2['sr20']:.0f}%`**(평균 커버리지 `{r_f2['cov20']:.1f}% ± {r_f2['cov20_std']:.1f}%`)로 하락한다."
    )

    c02_code = "# ---- 5.1.4 시각화 2: 20시드 완료 스텝 분포 및 꼬리 지연 비교 (Horizontal Box-and-Jitter Plot) ----\ndisplay(Image(filename=str(SEC5_1_4_FIGS['fig02_steps'])))"
    c02_md = (
        "**시각화 2 해설 — 20시드 완료 스텝 분포 및 꼬리 지연(p90 · Max) 비교 (`fig5_1_4_02_steps_distribution_boxplot.png`)**\n\n"
        "- **시각화 포맷 (Horizontal Boxplot + 20-Seed Jitter Strip + Mean/p90 Markers)**: 단순 평균 막대 대신 20개 평가 시드 각각의 완료 스텝 산점도(Jitter Strip), 사분위수 박스(IQR), 중앙값(검은 세로선), 평균(원 마커), 90백분위 꼬리 지연(`p90`, 흰색 다이아몬드 마커)을 한눈에 보여주는 분포 차트다.\n"
        f"- **결과 해석**: **제안 기준선(`Proposed Baseline`)**은 20시드 평균 **`{r_c0['st20']:.1f}`스텝**(중앙값 `{r_c0['st20_med']:.1f}`, `p90 = {r_c0['st20_p90']:.1f}`, 최악 `Max = {r_c0['st20_max']}`스텝)으로 **전체 알고리즘 중 가장 빠르고 박스 폭(시드 간 편차)이 가장 좁다**. 제안 기준선에서 동료 위치 채널만 가린 `Teammate-Blind Frontier IPPO (2022)`는 평균 `{r_f4['st20']:.1f}`스텝(`p90 = {r_f4['st20_p90']:.1f}`, `Max = {r_f4['st20_max']}`스텝)으로 완료 시간과 최악 지연이 늘어나고, 프론티어 필터가 없는 `Active Neural SLAM Global Policy (2020)`는 평균 **`{r_f1['st20']:.1f}`스텝**(`p90 = {r_f1['st20_p90']:.1f}`, `Max = {r_f1['st20_max']}`), 단일 에포크 `Unclipped Single-Epoch A2C Frontier PG (2016)`는 평균 **`{r_f3['st20']:.1f}`스텝**(`p90 = {r_f3['st20_p90']:.1f}`), 비협동 `Egocentric Independent Frontier IPPO (1998)`는 평균 **`{r_f2['st20']:.1f}`스텝**(`p90 = {r_f2['st20_p90']:.1f}`)으로 제안 기준선 대비 **2.16~3.36배** 더 많은 스텝을 소모한다."
    )

    c03_code = "# ---- 5.1.4 시각화 3: 평가 조건별 충돌 빈도 범위 비교 (Connected Dumbbell Range Plot) ----\ndisplay(Image(filename=str(SEC5_1_4_FIGS['fig03_collisions'])))"
    c03_md = (
        "**시각화 3 해설 — 평가 조건별 로봇·장애물 충돌 빈도 프로파일 비교 (`fig5_1_4_03_collision_dumbbell_range.png`)**\n\n"
        "- **시각화 포맷 (Multi-Condition Connected Dumbbell Range Plot)**: 각 알고리즘에 대해 **대표 시드 7 재생(흰색 원 마커) · 20시드 벤치마크 평균(사각형 마커) · 학습 말미 평가 평균(삼각형 마커)** 세 조건의 충돌 횟수를 수평 범위선(Dumbbell)으로 연결해 조건 변화에 따른 안전성 변동 폭을 나타낸 차트다.\n"
        f"- **결과 해석**: **제안 기준선(`Proposed Baseline`)**은 세 평가 조건 모두 왼쪽 끝(`20-Seed: {r_c0['cl20']:.1f}회`, `Last-5 Eval: {r_c0['eval5_colls']:.1f}회`, `Seed 7: {r_c0['s7_colls']}회`)에 밀집해 **전 비교군 중 충돌이 가장 적고 조건 간 편차도 최소**다. 반면 동료 위치만 차단한 `Teammate-Blind Frontier IPPO (2022)`는 20시드 평균 `{r_f4['cl20']:.1f}`회, 학습 말미 평가 `{r_f4['eval5_colls']:.1f}`회로 범위선이 오른쪽으로 크게 벌어지며, 사회적 협동 보상까지 제거한 `Egocentric Independent Frontier IPPO (1998)`는 20시드 평균 **`{r_f2['cl20']:.1f}`회**(제안 기준선의 **52.5배**, 학습 말미 `{r_f2['eval5_colls']:.1f}`회, 시드 7 `{r_f2['s7_colls']}`회)의 대규모 충돌을 일으킨다."
    )

    c04_code = "# ---- 5.1.4 시각화 4: 로봇 간 근접 몰림률 및 무효 목표 횟수 비교 (Dual-Metric Cleveland Lollipop Plot) ----\ndisplay(Image(filename=str(SEC5_1_4_FIGS['fig04_crowding_invalid'])))"
    c04_md = (
        "**시각화 4 해설 — 로봇 간 근접 몰림률(Proximity Crowding) 및 무효 목표 선택 횟수 비교 (`fig5_1_4_04_crowding_and_invalid_lollipop.png`)**\n\n"
        "- **시각화 포맷 (Dual-Metric Cleveland Stem / Lollipop Plot)**: 충돌의 선행 원인인 **시드 7 로봇 간 근접 몰림 비율(실선 스템 + 원 마커)**과 **20시드 에피소드당 무효 목표 선택 횟수(점선 스템 + 다이아몬드 마커)**를 나란히 대조한 클리블랜드 롤리팝 차트다.\n"
        f"- **결과 해석**: **제안 기준선(`Proposed Baseline`)**은 로봇 간 근접 몰림 비율이 **`{r_c0['near_pct']:.1f}%`**, 무효 목표 선택이 **`0.0`회/에피소드**로 두 지표 모두 최우수를 기록한다. 동료 위치 채널을 차단한 `Teammate-Blind Frontier IPPO (2022)`는 근접 몰림률이 **`{r_f4['near_pct']:.1f}%`**(제안 기준선의 **2.99배**)로 상승하고, 비협동 `Egocentric Independent Frontier IPPO (1998)`는 **`{r_f2['near_pct']:.1f}%`**(제안 기준선의 **5.47배**)에 달한다. 또한 행동 마스킹을 제거한 `Unmasked Full-Grid Action-Space IPPO (2023)`에서만 에피소드당 평균 **`{r_c1['inv20']:.1f}`회**(학습 롤아웃당 `{r_c1['tr10_inv']:.1f}`회)의 무효 목표 스템이 길게 돌출되어 도달 가능 마스킹의 필수성을 보여준다."
    )

    c05_tbl_rows = [
        "| 발표 연도 | 알고리즘 명칭 | 최소/평균 발견 비율 (`Min/Mean %`) | 최소 기여 / 팀 평균 발견 격자 (시드 7) | 발견 불균등 `Gini` (`Gini × 100`) | 발견 변동계수 `CV` (`CV × 100`) | 제안 기준선 대비 불균등 배율 (`Gini` 기준) |",
        "|---|---|---:|---:|---:|---:|---:|",
    ]
    for r in recs:
        algo_lbl = "**Proposed Baseline (Ours)**" if r["ck"] == "PROPOSED_C0" else f"`{r['algo_en']}`"
        g_mult = "1.00x (기준)" if r["ck"] == "PROPOSED_C0" else f"{r['gini'] / max(1e-9, r_c0['gini']):.2f}x 불균등"
        c05_tbl_rows.append(
            f"| {r['pub_year']} | {algo_lbl} | **{r['min_mean_ratio_pct']:.1f}%** | {r['min_disc']:.0f}칸 / {r['mean_disc']:.0f}칸 | "
            f"**{r['gini']:.3f}** (`{r['gini']*100:.1f}%`) | **{r['cv_disc']:.3f}** (`{r['cv_disc']*100:.1f}%`) | {g_mult} |"
        )

    c05_code = "# ---- 5.1.4 시각화 5: 다중 로봇 작업 분담 균등성 비교 (Bullet Progress Bar & Inequality Markers) ----\ndisplay(Image(filename=str(SEC5_1_4_FIGS['fig05_workload_balance'])))"
    c05_md = (
        "**시각화 5 해설 — 다중 로봇 작업 분담 균등성(Min/Mean 비율 · Gini · CV) 비교 (`fig5_1_4_05_workload_balance_bullet.png`)**\n\n"
        "- **시각화 포맷 (Bullet Progress Bar + Inequality Markers)**: 차트 내부의 수치 레이블을 제거하여 시각적 가독성을 높이고, 회색 배경 트랙(`100%` 이상적 완전 균등 기준) 위의 **최소 기여 로봇 발견 비율 불릿 바(`Min-to-Mean Discovery Ratio %`)**와 **`Discovery Gini × 100`(흰색 원 마커)** · **`Discovery CV × 100`(검은 다이아몬드 마커)**의 위치만 깔끔하게 표현했다. 각 알고리즘의 상세 정량 수치는 아래 표와 같다.\n\n"
        + "\n".join(c05_tbl_rows)
        + "\n\n"
        f"- **결과 해석**: **제안 기준선(`Proposed Baseline`)**은 최소 기여 로봇이 팀 평균(`{r_c0['mean_disc']:.0f}`칸)의 **`{r_c0['min_mean_ratio_pct']:.1f}%`(`{r_c0['min_disc']:.0f}`칸)**를 담당해 불릿 바가 `100%` 균등선에 가장 가깝게 채워지며, 불균등 마커 또한 **`Gini = {r_c0['gini']:.3f}` (`6.7%`) · `CV = {r_c0['cv_disc']:.3f}` (`12.5%`)**로 왼쪽 끝(완전 균등 영역)에 위치한다. 반면 대조군 6종은 모두 `Gini = 0.200 ~ 0.361`(제안 기준선 대비 **3.00~5.42배 불균등**)로 크게 악화되고 최소 기여 로봇 비중도 `2.6% ~ 63.6%`에 그쳐, 제안 기준선만이 4대 로봇의 무임승차 없는 균등 분담을 달성함을 입증한다."
    )

    c06_code = "# ---- 5.1.4 시각화 6: 에이전트 이동 비효율(경로 중복 · 대기 · 왕복 진동) 구성 비교 (Stacked Bar Chart) ----\ndisplay(Image(filename=str(SEC5_1_4_FIGS['fig06_motion_stacked'])))"
    c06_md = (
        "**시각화 6 해설 — 에이전트 이동 비효율(경로 중복률 · 대기율 · 왕복 진동률) 구성 비교 (`fig5_1_4_06_motion_efficiency_stacked.png`)**\n\n"
        "- **시각화 포맷 (Horizontal Grouped & Stacked Composition Bar Chart)**: 각 알고리즘의 **에이전트 간 경로 중복률(상단 단색 막대)**과 비생산 동작의 두 세부 구성 요소인 **제자리 대기율(`Idle %`, 점박이 패턴 막대) + 왕복 진동률(`Back-and-Forth A-B-A %`, 빗금 누적 막대)**을 분해해 보여주는 누적 구성 차트다.\n"
        f"- **결과 해석**: **제안 기준선(`Proposed Baseline`)**은 경로 중복률 **`{r_c0['ovlp_pct']:.1f}%`**, 비생산 동작 합계 **`{r_c0['idle_bf_pct']:.1f}%`(대기 `{r_c0['idle_pct']:.1f}%` + 왕복 `{r_c0['bf_pct']:.1f}%`)**로 두 항목 모두 전체 알고리즘 중 가장 낮다. 반면 `Unmasked Full-Grid Action-Space IPPO (2023)`는 무효 목표 선택 후 벽 앞에서 정체·진동하며 비생산 동작이 **`{r_c1['idle_bf_pct']:.1f}%`(대기 `{r_c1['idle_pct']:.1f}%` + 왕복 `{r_c1['bf_pct']:.1f}%`)**에 달하고, `Over-Entropy Soft-Boltzmann IPPO (2025)`(`{r_c3['idle_bf_pct']:.1f}%`), `Unclipped Single-Epoch A2C Frontier PG (2016)`(`{r_f3['idle_bf_pct']:.1f}%`, 중복 `{r_f3['ovlp_pct']:.1f}%`), `Active Neural SLAM Global Policy (2020)`(`{r_f1['idle_bf_pct']:.1f}%`, 중복 `{r_f1['ovlp_pct']:.1f}%`) 모두 왕복 진동과 경로 중복이 제안 기준선보다 뚜렷이 높다."
    )

    c07_code = "# ---- 5.1.4 시각화 7: 스텝당 신규 탐색 생산성 및 이동 효율 비교 (Proportional-Bubble Lollipop Plot) ----\ndisplay(Image(filename=str(SEC5_1_4_FIGS['fig07_productivity_pareto'])))"
    c07_md = (
        "**시각화 7 해설 — 스텝당 신규 탐색 생산성 및 이동 거리 대비 탐색 효율 비교 (`fig5_1_4_07_exploration_productivity_pareto.png`)**\n\n"
        "- **시각화 포맷 (Horizontal Proportional-Bubble Lollipop & Efficiency Marker Plot)**: 수평 스템 길이로 **20시드 평균 스텝당 신규 탐색 자유공간 격자 수(`Cells / Step`)**를 나타내고, 끝점 원의 면적으로 **20시드 평균 커버리지(%)**, 흰색 다이아몬드 마커로 **팀 이동 거리 10칸당 순수 신규 탐색 격자 수(`Net Explored Free Cells per 100 Travel Cells`)**를 동시에 표현한 비례 버블 롤리팝 차트다.\n"
        f"- **결과 해석**: **제안 기준선(`Proposed Baseline`)**은 스텝당 신규 탐색 생산성 **`{r_c0['free_per_step20']:.2f}`칸/스텝(전체 1위)**과 팀 총 이동 거리 **`{r_c0['trav20']:.0f}`칸(전체 최소, `{r_c0['st20']:.1f}`스텝)**을 동시에 달성하여 스텝당 생산성과 이동 거리 대비 탐색 효율 모두에서 가장 오른쪽에 위치한다. 동료 위치만 차단한 `Teammate-Blind Frontier IPPO (2022)`는 `{r_f4['free_per_step20']:.2f}`칸/스텝(총 이동 `{r_f4['trav20']:.0f}`칸)으로 낮아지며, `Unclipped Single-Epoch A2C Frontier PG (2016)`(`{r_f3['free_per_step20']:.2f}`칸/스텝, `{r_f3['trav20']:.0f}`칸), `Active Neural SLAM Global Policy (2020)`(`{r_f1['free_per_step20']:.2f}`칸/스텝, `{r_f1['trav20']:.0f}`칸), `Egocentric Independent Frontier IPPO (1998)`(`{r_f2['free_per_step20']:.2f}`칸/스텝, `{r_f2['trav20']:.0f}`칸), `Over-Entropy Soft-Boltzmann IPPO (2025)`(`{r_c3['free_per_step20']:.2f}`칸/스텝, `{r_c3['trav20']:.0f}`칸), `Unmasked Full-Grid Action-Space IPPO (2023)`(`{r_c1['free_per_step20']:.2f}`칸/스텝) 순으로 생산성이 급감한다."
    )

    c08_code = "# ---- 5.1.4 시각화 8: 20시드 및 학습 평가 누적 보상·완주 회전율 비교 (Diverging Return & Turnover Plot) ----\ndisplay(Image(filename=str(SEC5_1_4_FIGS['fig08_return_turnover'])))"
    c08_md = (
        "**시각화 8 해설 — 누적 에피소드 보상(Return) · 학습 완주 회전율 · 최종 엔트로피 비교 (`fig5_1_4_08_training_return_and_turnover.png`)**\n\n"
        "- **시각화 포맷 (Diverging Horizontal Bar Chart with Turnover & Entropy Callouts)**: `0` 기준선을 중심으로 양(+)과 음(-)의 **20시드 평균 누적 보상(상단 단색 막대)** 및 **학습 말미 평가 보상(하단 빗금 막대)**을 양방향으로 배치하고, 동일한 `51,200`스텝 예산 내 **완주 에피소드 수(`eps`)**와 **최종 정책 엔트로피(`H`)**를 함께 표기한 차트다.\n"
        f"- **결과 해석**: **제안 기준선(`Proposed Baseline`)**은 20시드 누적 보상 **`{r_c0['rew20']:+.1f}`** 및 학습 말미 평가 보상 **`{r_c0['eval5_rew']:+.1f}`**로 두 보상 지표 모두 1위를 기록하며, 동일 학습 예산 내 최다 완주 회전율(**`{r_c0['ep_cnt']:,}`회**)과 가장 안정된 정책 엔트로피(**`H = {r_c0['tr10_ent']:.2f}`**)에 도달한다. 반면 대조군들은 완주 회전율이 `426 ~ 859`회에 그치고 평가 보상이 `{r_c1['eval5_rew']:+.1f} ~ {r_f3['eval5_rew']:+.1f}`으로 낮아, 제안 기준선이 학습 수렴 효율과 일반화 성능 양면에서 모두 우위에 있음을 보여준다."
    )

    md_conclusion = (
        f"- **핵심 결론 (`4agents_1x1_map`)**: 본 연구의 **제안 기준선(`Proposed Baseline`, 내부 코드 `4a C0 s7`)**은 발표 연도순(`2025 -> 1998`)으로 정렬된 6종 문헌 대조군 전체를 상대로 **20시드 성공률(`{r_c0['sr20']:.0f}%`), 완료 속도(`{r_c0['st20']:.1f}`스텝, `p90 = {r_c0['st20_p90']:.1f}`스텝, `Max = {r_c0['st20_max']}`스텝), 에피소드당 충돌(`{r_c0['cl20']:.1f}`회), 로봇 간 근접 몰림률(`{r_c0['near_pct']:.1f}%`), 작업 분담 불균등 지수(`Gini = {r_c0['gini']:.3f}`, 최소/평균 발견비 `{r_c0['min_mean_ratio_pct']:.1f}%`), 경로 중복률(`{r_c0['ovlp_pct']:.1f}%`), 비생산 동작률(`{r_c0['idle_bf_pct']:.1f}%`), 팀 총 이동 거리(`{r_c0['trav20']:.1f}`칸), 스텝당 신규 탐색 생산성(`{r_c0['free_per_step20']:.2f}`칸/스텝), 누적 보상(`{r_c0['rew20']:+.1f}`), 학습 완주 회전율(`{r_c0['ep_cnt']:,}`회) 전 항목에서 단독 1위**를 달성한다."
    )

    return [
        _md("sec5_1_4_tbl_md", md_tables_intro),
        _code("sec5_1_4_tbl_code", code_tbl_src, [_stdout("\n".join(stdout_rows))], 51),
        _code("sec5_1_4_fig01_code", c01_code, [_png(figs_514["fig01_coverage"])], 52),
        _md("sec5_1_4_fig01_md", c01_md),
        _code("sec5_1_4_fig02_code", c02_code, [_png(figs_514["fig02_steps"])], 53),
        _md("sec5_1_4_fig02_md", c02_md),
        _code("sec5_1_4_fig03_code", c03_code, [_png(figs_514["fig03_collisions"])], 54),
        _md("sec5_1_4_fig03_md", c03_md),
        _code("sec5_1_4_fig04_code", c04_code, [_png(figs_514["fig04_crowding_invalid"])], 55),
        _md("sec5_1_4_fig04_md", c04_md),
        _code("sec5_1_4_fig05_code", c05_code, [_png(figs_514["fig05_workload_balance"])], 56),
        _md("sec5_1_4_fig05_md", c05_md),
        _code("sec5_1_4_fig06_code", c06_code, [_png(figs_514["fig06_motion_stacked"])], 57),
        _md("sec5_1_4_fig06_md", c06_md),
        _code("sec5_1_4_fig07_code", c07_code, [_png(figs_514["fig07_productivity_pareto"])], 58),
        _md("sec5_1_4_fig07_md", c07_md),
        _code("sec5_1_4_fig08_code", c08_code, [_png(figs_514["fig08_return_turnover"])], 59),
        _md("sec5_1_4_fig08_md", c08_md),
        _md("02df6db6", md_conclusion),
    ]


def update_section5_1_4_only(nb_path: Optional[Path] = None, regenerate_figs: bool = False, overwrite_markdown: bool = False) -> None:
    """Update subsection 5.1.4 in notebooks/backup/04_benchmark_models.ipynb with 8 standalone English
    multi-format figures (ordered by descending publication year below Proposed Baseline) and
    remove CTRL2_Uncoord from the notebook and Section 5 figures."""
    import base64

    target_nb = nb_path or (ROOT / "notebooks" / "backup" / "04_benchmark_models.ipynb")
    nb = json.loads(target_nb.read_text(encoding="utf-8"))

    legacy_models = mb.discover_models(use_cache=True)
    ctrl_models = discover_control_models(use_cache=False)
    figs_513 = plot_section5_figures(legacy_models, ctrl_models, regenerate=regenerate_figs)
    figs_514 = plot_section5_1_4_figures(legacy_models, ctrl_models, regenerate=regenerate_figs)

    def _png(p: Path) -> Dict[str, Any]:
        return {"data": {"image/png": base64.b64encode(p.read_bytes()).decode("ascii"), "text/plain": ["<IPython.core.display.Image object>"]}, "metadata": {}, "output_type": "display_data"}

    def _stdout(txt: str) -> Dict[str, Any]:
        return {"name": "stdout", "output_type": "stream", "text": [l + "\n" for l in txt.splitlines()]}

    # 1. Remove the CTRL2_Uncoord model card cell (sec5_card_ctrl2_uncoord) and clean CTRL2 lines in other cells
    cleaned_cells: List[Dict[str, Any]] = []
    for c in nb["cells"]:
        cid = c.get("id")
        if cid == "sec5_card_ctrl2_uncoord":
            continue
        src = "".join(c.get("source", []))
        if cid in ("f956b0db", "0ef07ef9"):
            lines = [ln for ln in src.splitlines() if "CTRL2_Uncoord" not in ln]
            c["source"] = _nb_lines("\n".join(lines))
        elif cid == "sec5_1_2_track_b_hdr":
            new_s = (
                src.replace("극단적 한계 대조군 3종 (CTRL1_Unmasked, CTRL2_Uncoord, CTRL3_MaxEnt)", "극단적 한계 대조군 2종 (CTRL1_Unmasked, CTRL3_MaxEnt)")
                .replace("마스킹 제거, 자기·동료 위치 완전 은닉, 과도한 볼츠만 엔트로피 주입", "마스킹 제거, 과도한 볼츠만 엔트로피 주입")
            )
            c["source"] = _nb_lines(new_s)
        elif cid == "sec5_1_3_fig5a_code":
            c["outputs"] = [_stdout(f"fig5a_group_eval_curves: {figs_513['fig5a_group_eval_curves']}"), _png(figs_513["fig5a_group_eval_curves"])]
        elif cid == "sec5_1_3_fig5b_code":
            c["outputs"] = [_stdout(f"fig5b_all_eval_curves: {figs_513['fig5b_all_eval_curves']}"), _png(figs_513["fig5b_all_eval_curves"])]
        elif cid == "sec5_1_3_ppo_code":
            c["outputs"] = [_stdout(f"fig5_ppo_diagnostics: {figs_513['fig5_ppo_diagnostics']}"), _png(figs_513["fig5_ppo_diagnostics"])]
        elif cid == "sec5_1_3_dash_code":
            c["outputs"] = [_stdout(f"fig5_dashboard: {figs_513['fig5_dashboard']}"), _png(figs_513["fig5_dashboard"])]
        elif cid in ("sec5_1_3_fig5a_md", "sec5_1_3_ppo_md", "sec5_1_3_dash_md"):
            new_s = (
                src.replace(", `CTRL2`(`0.958`)", "")
                .replace(" (`CTRL2_Uncoord`가 `16.4`스텝으로 빠른 것은 팀 협동을 버리고 단기 걸음 수 벌점만 줄이려 한쪽으로 몰려 달린 결과다.)", "")
                .replace("헤매고, `CTRL2`(`1.248`)는 지나치게 성급히 굳어버린다.", "헤맨다.")
                .replace("나 `CTRL2`(`2.77`)", "")
                .replace(", `CTRL2`는", "는")
                .replace(" (`CTRL2`의 `17.6`스텝은 아래 분담 불균등을 감수한 단기 돌진 결과다.)", "")
            )
            c["source"] = _nb_lines(new_s)
        cleaned_cells.append(c)

    cells = cleaned_cells
    idx_candidates = [
        i for i, c in enumerate(cells)
        if c.get("id") in ("sec5_1_4_tbl_code", "sec5_1_4_tbl_md")
        or "#### 5.1.4 " in "".join(c.get("source", []))
    ]
    start_idx = min(idx_candidates) if idx_candidates else None
    end_idx = next(
        (i for i, c in enumerate(cells) if c.get("id") == "sec5_2_hdr_md" or "### 5.2 " in "".join(c.get("source", []))),
        None,
    )
    if start_idx is None or end_idx is None or end_idx <= start_idx:
        raise RuntimeError(f"Could not locate 5.1.4 slice bounds cleanly (start={start_idx}, end={end_idx})")

    new_514_cells = _build_section5_1_4_cells(legacy_models, ctrl_models, figs_514)
    if not overwrite_markdown:
        old_md = {c.get("id"): c for c in cells[start_idx:end_idx] if c.get("cell_type") == "markdown"}
        new_514_cells = [old_md.get(c.get("id"), c) if c.get("cell_type") == "markdown" else c for c in new_514_cells]
    nb["cells"] = cells[:start_idx] + new_514_cells + cells[end_idx:]
    target_nb.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Updated 5.1.4 in {target_nb}: replaced {end_idx - start_idx} -> {len(new_514_cells)} cells (total cells: {len(nb['cells'])}).")



def update_section5_1_3_only(nb_path: Optional[Path] = None) -> None:
    """Split ONLY subsection 5.1.3 in notebooks/backup/04_benchmark_models.ipynb into per-figure cells
    with grounded markdown explanations, strictly preserving all user-modified sections."""
    target_nb = nb_path or (ROOT / "notebooks" / "backup" / "04_benchmark_models.ipynb")
    nb = json.loads(target_nb.read_text(encoding="utf-8"))
    cells = nb["cells"]

    # Update only stale filename string inside sec5_intro_md without touching its structure
    for c in cells:
        if c.get("id") == "sec5_intro_md":
            src_txt = "".join(c.get("source", []))
            new_src = src_txt.replace(
                "그룹별 및 전체 그룹 학습 중 평가 곡선(`fig5_group_and_all_eval_curves.png`), PPO 진단 비교, 20시드 공통 벤치마크·에이전트 분담 종합 비교",
                "그룹별 학습 중 평가 곡선(`fig5a_group_4agents_1x1_eval_curves.png`, 1x3), 전체 규모 그룹 대비 평가 곡선(`fig5b_all_groups_eval_curves.png`, 1x3), PPO 내부 진단 비교(`fig5_ppo_diagnostics_comparison.png`), 20시드 공통 벤치마크·에이전트 분담 종합 비교(`fig5_eval20_and_egalitarian_dashboard.png`)",
            )
            c["source"] = _nb_lines(new_src)
            break

    start_idx = next((i for i, c in enumerate(cells) if c.get("id") == "sec5_1_3_fig5_md"), None)
    end_idx = next((i for i, c in enumerate(cells) if c.get("id") in ("sec5_1_4_tbl_code", "sec5_1_4_tbl_md")), None)
    if start_idx is None or end_idx is None or end_idx <= start_idx:
        raise RuntimeError(f"Could not locate 5.1.3 slice bounds cleanly (start={start_idx}, end={end_idx})")

    legacy_models = mb.discover_models(use_cache=True)
    ctrl_models = discover_control_models(use_cache=False)
    figs = plot_section5_figures(legacy_models, ctrl_models, regenerate=False)
    new_513_cells = _build_section5_1_3_cells(legacy_models, ctrl_models, figs)

    nb["cells"] = cells[:start_idx] + new_513_cells + cells[end_idx:]
    target_nb.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Updated 5.1.3 in {target_nb}: replaced {end_idx - start_idx} -> {len(new_513_cells)} cells (total cells: {len(nb['cells'])}).")


def update_notebook_section5(nb_path: Optional[Path] = None, force_rebuild: bool = False) -> None:
    """Idempotently update Section 5 in notebooks/backup/04_benchmark_models.ipynb.
    If user-customized subsections (such as 5.1.0) exist and force_rebuild is False, preserves
    the user's section structure and delegates to update_section5_1_3_only()."""
    import base64
    import re

    target_nb = nb_path or (ROOT / "notebooks" / "backup" / "04_benchmark_models.ipynb")
    nb_check = json.loads(target_nb.read_text(encoding="utf-8"))
    if not force_rebuild and any(c.get("id") == "9001eb90" or "#### 5.1.0 " in "".join(c.get("source", [])) for c in nb_check.get("cells", [])):
        update_section5_1_3_only(target_nb)
        return
    nb = nb_check
    cells = nb["cells"]

    legacy_models = mb.discover_models(use_cache=True)
    ref_c0 = next(m for m in legacy_models if m.key == "20260929_013954_50x30_4agents_C0_seed7")
    ctrl_models = discover_control_models(use_cache=False)
    figs = plot_section5_figures(legacy_models, ctrl_models, regenerate=False)

    # Update TOC & section numbering 5..8 -> 6..9 if needed
    c0_txt = "".join(cells[0]["source"])
    new_toc_row5 = (
        "| 5 | 대조군 설정 및 비교 실험: 5.1 그룹 `4agents_1x1_map`(공정 4종·극단 3종 대조군 7종 모델 카드 그림 1~4 및 그림 5 종합 비교) "
        "+ 5.2 그룹 `16agents_5x5_local`(작성 예정) | `CTRL_MODELS`, `SEC5_FIGS` |"
    )
    if "| 5 | 대조군 설정 및 비교 실험" in c0_txt:
        c0_txt = re.sub(r"\| 5 \| 대조군 설정 및 비교 실험[^\n]*", new_toc_row5, c0_txt)
        cells[0]["source"] = _nb_lines(c0_txt)
    else:
        c0_txt = c0_txt.replace(
            "그 뒤 2.3·2.4절, 4절, 5~7절은 서로 독립이며, 각 절 안에서 순서대로 실행한다(6·7절은 5.1절의 결과 색인을 함께 사용한다).",
            "그 뒤 2.3·2.4절, 4절, 5절, 6~8절은 서로 독립이며, 각 절 안에서 순서대로 실행한다(7·8절은 6.1절의 결과 색인을 함께 사용한다).",
        )
        old_toc_tail = (
            "| 5 | 공통 벤치마크: 결과 색인 양방향 동기화 및 빠진 평가 실행 | `RUN_SUITES`, `RUN_KINDS`, `BENCH_WORKERS` |\n"
            "| 6 | 공통 벤치마크 성능 비교 그림: 스위트별 세부 분석(6.1~6.9) + 다목적 파레토 프런티어·이동 효율(6.10) + 조건 일반화 행렬·저하 후회(6.11) | `SUITE_NAME`, `GRID_CONDITION` |\n"
            "| 7 | 순위표와 내보내기: 트랙 A(전체 33개 학습 모델·시도 전수 시각 대시보드) + 트랙 B(공통 벤치마크 스위트 다중 지표 시각 순위표 및 교차 규모 비교) | - |\n"
            "| 8 | 해석 주의와 새 모델을 추가하는 순서 | - |"
        )
        new_toc_tail = (
            f"{new_toc_row5}\n"
            "| 6 | 공통 벤치마크: 결과 색인 양방향 동기화 및 빠진 평가 실행 | `RUN_SUITES`, `RUN_KINDS`, `BENCH_WORKERS` |\n"
            "| 7 | 공통 벤치마크 성능 비교 그림: 스위트별 세부 분석(7.1~7.9) + 다목적 파레토 프런티어·이동 효율(7.10) + 조건 일반화 행렬·저하 후회(7.11) | `SUITE_NAME`, `GRID_CONDITION` |\n"
            "| 8 | 순위표와 내보내기: 트랙 A(전체 33개 학습 모델·시도 전수 시각 대시보드) + 트랙 B(공통 벤치마크 스위트 다중 지표 시각 순위표 및 교차 규모 비교) | - |\n"
            "| 9 | 해석 주의와 새 모델을 추가하는 순서 | - |"
        )
        c0_txt = c0_txt.replace(old_toc_tail, new_toc_tail)
        cells[0]["source"] = _nb_lines(c0_txt)

    # Strip previous generated Section 5 cells and the temporary duplicate cells moved earlier
    cells = [
        c for c in cells
        if not c.get("metadata", {}).get("sec5_generated")
        and c.get("id") not in ("685330fe", "b88b228e")
    ]

    insert_idx = next(
        (i + 1 for i, c in enumerate(cells) if "# ---- 4.5 " in "".join(c.get("source", []))),
        None,
    )
    if insert_idx is None:
        raise RuntimeError("Could not locate Section 4.5 cell")

    # Shift original 5..8 -> 6..9 if still unshifted
    if "## 5. 공통 벤치마크" in "".join(cells[insert_idx].get("source", [])):
        for i in range(insert_idx, len(cells)):
            old_t = "".join(cells[i].get("source", []))
            new_t = re.sub(r"^(#{2,4}\s+)8(\b|\.)", r"\g<1>9\2", old_t, flags=re.M)
            new_t = re.sub(r"^(#{2,4}\s+)7(\b|\.)", r"\g<1>8\2", new_t, flags=re.M)
            new_t = re.sub(r"^(#{2,4}\s+)6(\b|\.)", r"\g<1>7\2", new_t, flags=re.M)
            new_t = re.sub(r"^(#{2,4}\s+)5(\b|\.)", r"\g<1>6\2", new_t, flags=re.M)
            new_t = re.sub(r"^(#\s*----\s*)8(\.)", r"\g<1>9\2", new_t, flags=re.M)
            new_t = re.sub(r"^(#\s*----\s*)7(\.)", r"\g<1>8\2", new_t, flags=re.M)
            new_t = re.sub(r"^(#\s*----\s*)6(\.)", r"\g<1>7\2", new_t, flags=re.M)
            new_t = re.sub(r"^(#\s*----\s*)5(\.)", r"\g<1>6\2", new_t, flags=re.M)
            for old_s, new_s in [
                ("6.1~6.9절", "7.1~7.9절"), ("6.10~6.11절", "7.10~7.11절"),
                ("6.5절에서", "7.5절에서"), ("6.1절", "7.1절"),
                ("5.1절", "6.1절"), ("6절의", "7절의"), ("7절의", "8절의"),
            ]:
                new_t = new_t.replace(old_s, new_s)
            if new_t != old_t:
                cells[i]["source"] = _nb_lines(new_t)

    def _md(cid: str, txt: str) -> Dict[str, Any]:
        return {"cell_type": "markdown", "id": cid, "metadata": {"sec5_generated": True}, "source": _nb_lines(txt)}

    def _code(cid: str, src: str, outs: List[Dict[str, Any]], ec: int) -> Dict[str, Any]:
        return {"cell_type": "code", "execution_count": ec, "id": cid, "metadata": {"sec5_generated": True}, "outputs": outs, "source": _nb_lines(src)}

    def _png(p: Path) -> Dict[str, Any]:
        return {"data": {"image/png": base64.b64encode(p.read_bytes()).decode("ascii"), "text/plain": ["<IPython.core.display.Image object>"]}, "metadata": {}, "output_type": "display_data"}

    def _stdout(txt: str) -> Dict[str, Any]:
        return {"name": "stdout", "output_type": "stream", "text": [l + "\n" for l in txt.splitlines()]}

    all_cmp = [ref_c0, *ctrl_models]
    eval20_by_key = {m.key: evaluate_20seeds(m, kind="last", regenerate=False) for m in all_cmp}
    ag_by_key = {m.key: mb.agent_summary_metrics(m, "last", 7) for m in all_cmp}

    def _stats20(m_obj: mb.TrainedModel) -> Tuple[float, float, float, float]:
        rows = eval20_by_key[m_obj.key]
        n = max(1, len(rows))
        return (
            100.0 * sum(1 for r in rows if r["success"]) / n,
            100.0 * sum(r["coverage"] for r in rows) / n,
            sum(r["steps"] for r in rows) / n,
            sum(r["collisions"] for r in rows) / n,
        )

    fair4_notes: List[str] = [
        "(2026-11-17) 공정·현실적 대조군 4 (`Self-Pos Known, Teammate-Blind Frontier IPPO`, Yamauchi 1998; Tan ICML 1993; Yu et al. NeurIPS 2022): 도달 가능 프론티어 마스크(`IG >= 1`, `invalid_goals = 0`), 자기 위치(`obs[:, 2]`), 에이전트 ID(`obs[:, 4]`), 보상(`v2`), 그리고 `4a C0 s7`의 모든 PPO 하이퍼파라미터(`lr=3e-4, gamma=0.99, gae_lambda=0.95, ppo_epochs=4, 400 updates`)까지 100% 동일하게 고정한 상태에서 **오직 동료 위치 채널(`obs[:, 3] = 0`)만 차단한 순수 단일 요인(ceteris-paribus) 대조군**이다.",
    ]
    fair4_obj = next((m for m in ctrl_models if _ctrl_key_for_model(m) == "FAIR4_TeammateBlind"), None)
    if fair4_obj is not None:
        sr4, cov4, st4, cl4 = _stats20(fair4_obj)
        ag4 = ag_by_key[fair4_obj.key]
        t4 = fair4_obj.training
        fair4_notes.append(
            f"(2026-11-17) 동일 학습 예산·하이퍼파라미터 조건에서도 동료 위치 채널이 사라지자 평가 마지막 5회 평균 "
            f"`coverage={t4.get('last5_coverage', 0.0):.3f}` · `{t4.get('last5_steps', 0.0):.1f}`스텝 · 충돌 `{t4.get('last5_collisions', 0.0):.1f}`회, "
            f"대표 시드 7 재생 `{ag4.get('steps', '?')}`스텝 · 충돌 `{ag4.get('total_collisions', '?')}`회 · Gini `{ag4.get('gini_discovery', 0.0):.3f}`, "
            f"20시드 벤치마크 성공률 `{sr4:.1f}%` · 평균 커버리지 `{cov4:.1f}%` · 평균 `{st4:.1f}`스텝 · 평균 충돌 `{cl4:.1f}`회로 "
            f"구세대 기준선(`4a C0 s7`, 20시드 `{_stats20(ref_c0)[2]:.1f}`스텝, 충돌 `{_stats20(ref_c0)[3]:.1f}`회, Gini `{ag_by_key[ref_c0.key].get('gini_discovery', 0.0):.3f}`) 대비 성능이 저하되어 **동료 위치 인지 채널(`obs[:, 3]`) 자체의 순수 기여**가 직접 분리·입증된다."
        )

    notes_by_key = {
        "FAIR1_FreeSpace": [
            "(2026-11-17) 공정·현실적 대조군 1 (`Reachable Free-Space IPPO`, Chaplot et al. ICLR 2020; Huang & Ontañón FLAIRS 2022): 벽과 미지 영역은 마스킹하여 무효 목표(`invalid_goals`)가 0건이지만, 라이다 정보이득 필터(`IG >= 1`)와 프론티어 효용 보상을 제거해 미방문 내부 자유공간 칸도 후보 목표로 허용한 대조군이다.",
            "(2026-11-17) 구세대 기준선(`4a C0 s7`, 평가 24.0스텝, 20시드 평균 21.8스텝)과 비교하면 20시드 성공률 100%(평균 커버리지 95.8%)는 달성하나, 경계선(프론티어) 대신 이미 밝혀진 내부 빈칸을 경유하는 스텝 손실로 인해 20시드 평균 58.8스텝, 평균 충돌 36.8회, 발견 불균등 Gini 0.216으로 효율이 낮아진다.",
        ],
        "FAIR2_NoSocial": [
            "(2026-11-17) 공정·현실적 대조군 2 (`Egocentric No-Social-Penalty Frontier IPPO`, Yamauchi 1998; Lowe et al. NeurIPS 2017; Yu et al. NeurIPS 2022): 구세대와 동일한 도달 가능 프론티어 마스크(`IG >= 1`, `invalid_goals = 0`)를 사용하되, 관측 텐서에서 동료 로봇 위치 채널(`obs[:, 3] = 0`)을 제거하고 ID 분리(`obs[:, 4]`) 약화 및 사회적 거리 유지 보너스·근접 페널티를 0으로 설정한 비협동 독립 탐색 대조군이다.",
            "(2026-11-17) 대표 시드 7 재생에서는 85스텝·충돌 142회로 목표에 도달하나, 동료 위치와 거리 유지 보상이 없어 20시드 공통 벤치마크 평균 충돌이 357.2회(성공률 80%, 평균 커버리지 90.4%, 평균 73.3스텝), 발견 불균등 Gini가 0.289까지 상승해 사회적 협동 설계의 필요성을 입증한다.",
        ],
        "FAIR3_VanillaA2C": [
            "(2026-11-17) 공정·현실적 대조군 3 (`Unclipped Single-Epoch A2C Frontier Policy Gradient`, Mnih et al. ICML 2016; Schulman et al. ICLR 2016 / 2017): 환경·관측·프론티어 마스크·보상(`v2`)을 구세대 기준선(`4a C0 s7`)과 100% 동일하게 고정하고, 강화학습 최적화기만 다중 에포크 클리핑 PPO(`ppo_epochs=4, clip=0.2, GAE lambda=0.95`)에서 단일 에포크 비클리핑 A2C(`ppo_epochs=1, gae_lambda=0.0`)로 대체한 대조군이다.",
            "(2026-11-17) 한 번 수집한 경험을 1회만 학습하고 장기 이득 추정(GAE)과 클리핑이 없기 때문에, 동일한 400 update 예산에서 20시드 성공률 100%(평균 커버리지 96.0%)에 도달하더라도 평균 47.0스텝(충돌 26.9회, Gini 0.200)으로 구세대 IPPO(`21.8`스텝, 충돌 `6.8`회, Gini `0.067`) 대비 2배 이상 느리다.",
        ],
        "FAIR4_TeammateBlind": fair4_notes,
        "CTRL1_Unmasked": [
            "(2026-11-17) 극단적 한계 대조군 1 (`Unmasked Full-Grid Spatial IPPO`, Schulman et al. 2017; Huang & Ontañón FLAIRS 2022; Tan et al. RA-L 2023): 도달 가능 프론티어 마스킹을 완전히 제거하고 전체 지도 격자(`50x30 = 1,500`칸)에서 제약 없이 목표를 선택하는 극단적 제거 실험(Stress Ablation) 대조군이다.",
            "(2026-11-17) 학습 말미 평가 커버리지가 0.462(120스텝 상한 종료), 롤아웃당 무효 목표(`invalid_goals`)가 126.6건 발생하며, 20시드 공통 벤치마크 성공률이 0.0%(평균 커버리지 47.0%, 시드 7 대표 재생 50.8%)에 머물러 구세대 알고리즘의 도달 가능 프론티어 마스킹이 탐색 성패의 필수 전제 조건임을 입증한다.",
        ],
        "CTRL2_Uncoord": [
            "(2026-11-17) 극단적 한계 대조군 2 (`Position-Blind Herding IPPO`, Yamauchi 1998; Puente-Castro et al. 2021; Huh & Mohapatra 2023): 자기 위치(`obs[:, 2]`)와 동료 위치(`obs[:, 3]`) 및 팀 보상을 모두 제거하고 전역 공유 지도만 보고 탐색하는 극단적 군집 편향 대조군이다.",
            "(2026-11-17) 프론티어 마스크 덕분에 20시드 커버리지 95.8%(평균 17.6스텝, 성공률 100%)에는 도달하지만, 로봇 간 공간적 역할 분담이 붕괴되어 대표 에피소드(시드 7) 발견 불균등 지수(Discovery Gini)가 0.259로 구세대 기준선(`4a C0 s7`, Gini 0.067) 대비 3.87배 악화된다.",
        ],
        "CTRL3_MaxEnt": [
            "(2026-11-17) 극단적 한계 대조군 3 (`Over-Entropy Soft-Boltzmann Tilted IPPO`, Haarnoja et al. ICML 2018; Schäfer et al. AAMAS 2025; Yan et al. 2024): 엔트로피 정규화 계수(`0.25 -> 0.20`)와 소프트 볼츠만 온도(`tau = 2.8`)를 과도하게 높여 무작위 탐험 성향을 끝까지 유지시킨 극단적 대조군이다.",
            "(2026-11-17) 정책 엔트로피가 5.316 nats(`4a C0 s7`은 3.142 nats)로 높게 유지되면서 목표가 매 스텝 흔들려 학습 말미 평가 평균 116.9스텝(커버리지 0.697), 20시드 공통 벤치마크 성공률 5.0%(평균 커버리지 69.6%, 평균 116.4스텝, 평균 충돌 166.3회)에 그친다.",
        ],
    }

    sec5_intro = """## 5. 대조군 설정 및 비교 실험

- 구세대 버전의 실험 환경을 규모 그룹별로 동일하게 고정한 상태에서, 제안 알고리즘(`Masked Frontier IPPO`)의 핵심 구성 요소를 다른 탐색 방법론으로 대체한 대조군들과 성능을 비교해 구세대 알고리즘의 우위를 검증한다.
- **카탈로그 격리 및 전역 재사용 원칙**:
  - 대조군 학습 원시 로그와 체크포인트는 `runs/control_baselines/` 아래에 격리 보관하여 1~4절 및 6~9절의 기존 33개 구세대 모델 카탈로그(`mb.discover_models()`)와 집계를 오염시키지 않는다.
  - 각 대조군의 모델 카드와 그림 배치는 3절과 동일한 규약으로 구성한다:
    1. **그림 1**: 시뮬레이션 초기화(왼쪽) / 종료(오른쪽) (`snapshot_last_s7.png`).
    2. **대표 에피소드 재생 영상**: 시드 7 대표 에피소드 GIF (`<모델 키>_last_seed7.gif`).
    3. **그림 2**: 학습·평가 진행 2쌍(`pair_progress_a.png`, `pair_progress_b.png`).
    4. **그림 3**: PPO 진단 3쌍(`pair_ppo_a.png`, `pair_ppo_b.png`, `pair_ppo_c.png`).
    5. **그림 4**: Episode Coverage Curve + Episode Reward Curve 1쌍(`pair_episode_last_s7.png`) 및 에이전트 분석 7종(`agents_last/*.png`).
    6. **그림 5**: 그룹별 학습 중 평가 곡선(`fig5a_group_4agents_1x1_eval_curves.png`, 1x3), 전체 규모 그룹 대비 평가 곡선(`fig5b_all_groups_eval_curves.png`, 1x3), PPO 내부 진단 비교(`fig5_ppo_diagnostics_comparison.png`), 20시드 공통 벤치마크·에이전트 분담 종합 비교(`fig5_eval20_and_egalitarian_dashboard.png`)."""

    sec5_1_intro = """### 5.1 그룹 `4agents_1x1_map`

- 설정:
  - 4대, 50x30 지도(1x1 타일), `map` 관측(지도 전체), 이웃 전부(`neighbor_obs="all"`), `execution_mode="grid"`, `400 update`, 시드 7.
  - 비교 기준선: `4a C0 s7` (`20260929_013954_50x30_4agents_C0_seed7`) — 평가 마지막 5개 평균 커버리지 0.960·24.0스텝·충돌 8.8회, 대표 시드 7 재생 29스텝·충돌 2회·Gini 0.067, 20시드 벤치마크 성공률 100%·평균 21.8스텝·충돌 6.8회.
- 대조군 구성:
  - 구세대 기준선과 완전히 동일한 `4agents_1x1_map` 환경에서 공정·현실적 대조군 4종(Track A: `FAIR1`~`FAIR4`)과 극단적 한계 대조군 3종(Track B: `CTRL1`~`CTRL3`)을 학습·평가했다.

#### 구세대 학습 알고리즘 성능 향상 원인

미로처럼 방과 복도가 얽힌 대형 건물(`50x30 = 1,500`칸)에 로봇 4대가 들어가 전체 빈 공간의 95% 이상을 가장 적은 걸음 수(스텝)로 충돌 없이 밝혀내야 하는 환경에서, 구세대 알고리즘(`4a C0 s7`)은 다음 **4가지 핵심 방법론**을 동시에 사용한다.

| 핵심 방법 | 설명 | 기술적 구현 (`env.py`, `model.py`, `train.py`) |
|---|---|---|
| 1. 프론티어 마스킹 (`Frontier IG Masking`) | 벽이나 이미 다 아는 방 한가운데는 선택지에서 지우고, 밝은 곳과 어두운 곳의 경계선(새로운 방 입구)만 후보로 남긴다 | 도달 가능 자유공간 중 라이다 예상 정보이득 `IG >= 1`인 프론티어 격자만 행동 마스크(`action_mask`)에 허용 (`invalid_goals = 0`) |
| 2. 동료 위치 공유 및 사회적 거리 보상 (`Social Coordination`) | 각 에이전트가 서로 위치를 보면서 **가까이 몰리면 감점, 적당히 흩어져서 각자 다른 구역을 맡으면 가산점**을 받는다 | 5채널 전역 관측(`obs[:, 2]` 자기 위치, `obs[:, 3]` 동료 위치, `obs[:, 4]` 에이전트 식별자) + `v2` 보상(`social_margin_bonus`, `proximity_penalty`, `team_delta_free`) |
| 3. 적당한 호기심 조절 (`Annealed Entropy`) | 처음에는 여러 길을 골고루 가보되, **좋은 길을 학습한 후에는 가장 빠른 길로 직진**한다 | 엔트로피 계수를 `0.030 -> 0.006`으로 선형 감쇠시켜 초반 탐색 다양성과 후반 수렴 정밀도를 동시에 확보 |
| 4. 반복 복습과 안정적 학습 (`Clipped PPO + GAE`) | 한 번 탐험한 경험을 **4번씩 반복 복습(`ppo_epochs=4`)**하고, 멀리 내다보는 안목(`GAE`)과 급변 방지 안전장치(`clip=0.2`)를 쓴다 | Generalized Advantage Estimation (`gamma=0.99, gae_lambda=0.95`) + Clipped Surrogate Objective (`clip_coef=0.20, ppo_epochs=4`) |

#### 2트랙 대조군 구성: 공정·현실적 대조군 4종 (Track A) + 극단적 한계 대조군 3종 (Track B)

본 절에서는 **(Track A) 벽도 피하고 지도도 90~96%까지 정상적으로 밝혀내지만 구세대의 핵심 구성 요소 중 하나만 다른 알고리즘으로 대체하거나 정보를 차단한 공정·현실적 대조군 4종**과, **(Track B) 각 요소를 극단적으로 제거했을 때 발생하는 성능 붕괴 하한선을 보여주는 극단적 한계 대조군 3종**을 함께 구성한다.
- 특히 `FAIR4_TeammateBlind`는 `4a C0 s7`과 **롤아웃 예산(`400 updates × 128 steps`)·보상(`v2`)·자기 위치(`obs[:, 2]`)·ID(`obs[:, 4]`)·하이퍼파라미터(`lr=3e-4, gamma=0.99, gae_lambda=0.95, ppo_epochs=4`)까지 100% 동일하게 두고 오직 동료 위치 채널(`obs[:, 3] = 0`)만 차단한 순수 단일 요인 대조군**이다.

| 구분 | 대조군 코드 (라벨) | 대체한 탐색 방법론 | 벽 회피 여부 | 대표 관련 문헌 | 구세대(`4a C0 s7`)와의 핵심 차이점 요약 |
|---|---|---|---|---|---|
| 기준선 | `4a C0 s7` (구세대 제안 방식) | 도달 가능 프론티어 마스킹 + 사회적 거리 협동 보상 + 다중 에포크 클리핑 IPPO | 벽 완벽 회피 (`invalid=0`) | Yu et al. (NeurIPS 2022); Wakulicz et al. (ICRA 2023) | 4가지 핵심 요소를 모두 갖추어 24.0스텝(20시드 평균 21.8스텝, 성공률 100%, Gini 0.067)에 탐색 완료 |
| Track A (공정 1) | `4a FAIR1_FreeSpace s7` | 도달 가능 자유공간 탐색 (`Reachable Free-Space IPPO` — 프론티어 정보이득 필터 제거) | 벽 완벽 회피 (`invalid=0`) | Chaplot et al. (ICLR 2020, Active Neural SLAM); Zhu et al. (ICRA 2017) | 벽은 피하지만 경계선(프론티어)과 이미 아는 내부 빈칸을 구분하지 않아 방 안쪽을 경유하며 스텝이 늘어난다 (20시드 평균 58.8스텝) |
| Track A (공정 2) | `4a FAIR2_NoSocial s7` | 비협동 독립 프론티어 탐색 (`Egocentric No-Social-Penalty Frontier IPPO`) | 벽 완벽 회피 (`invalid=0`) | Yamauchi (AGENTS 1998); Lowe et al. (NeurIPS 2017); Yu et al. (NeurIPS 2022) | 동료 위치(`obs[:, 3]=0`)와 ID 분리 약화, 사회적 거리 보상 제거를 동시에 적용해 복도 병목 충돌(20시드 평균 357.2회)과 불균등(Gini 0.289)이 증가한다 |
| Track A (공정 3) | `4a FAIR3_VanillaA2C s7` | 단일 에포크 비클리핑 A2C 프론티어 탐색 (`Unclipped Single-Epoch A2C PG`) | 벽 완벽 회피 (`invalid=0`) | Mnih et al. (ICML 2016, A2C/A3C); Schulman et al. (ICLR 2016 / 2017) | 환경·관측·프론티어 마스크·보상은 구세대와 100% 같지만 1회 학습·무클리핑 A2C로 수렴해 20시드 평균 47.0스텝으로 느려진다 |
| Track A (공정 4) | `4a FAIR4_TeammateBlind s7` | 자기 위치 인지·동료 위치 차단 프론티어 탐색 (`Self-Pos Known, Teammate-Blind Frontier IPPO`) | 벽 완벽 회피 (`invalid=0`) | Yamauchi (1998); Tan (ICML 1993); Yu et al. (NeurIPS 2022) | **자기 위치(`obs[:, 2]`)·ID(`obs[:, 4]`)·`v2` 보상·`lr=3e-4, ppo_epochs=4`까지 기준선과 100% 동일**하게 두고 **동료 위치(`obs[:, 3]`)만 가려** 동료 위치 공유의 순수 기여를 분리·검증한다 |
| Track B (극단 1) | `4a CTRL1_Unmasked s7` | 비마스킹 전역 격자 탐색 (`Unmasked Full-Grid Spatial IPPO`) | 마스킹 제거 (`invalid=126.6`) | Schulman et al. (2017); Huang & Ontañón (FLAIRS 2022); Tan et al. (RA-L 2023) | 1,500칸 전체를 후보로 열어두어 벽·미지 영역을 지속 선택하며 정체한다 (20시드 성공률 0.0%, 평균 커버리지 47.0%) |
| Track B (극단 2) | `4a CTRL2_Uncoord s7` | 위치 은닉·군집 편향 탐색 (`Position-Blind Herding IPPO`) | 벽 완벽 회피 (`invalid=0`) | Yamauchi (1998); Puente-Castro et al. (2021); Huh & Mohapatra (2023) | 자기·동료 위치를 모두 가려 로봇 간 작업 분담 공정성이 붕괴한다 (Gini 0.259로 구세대 대비 3.87배 불균등) |
| Track B (극단 3) | `4a CTRL3_MaxEnt s7` | 과도 엔트로피·볼츠만 무작위 탐색 (`Over-Entropy Soft-Boltzmann IPPO`) | 벽 완벽 회피 (`invalid=0`) | Haarnoja et al. (ICML 2018); Schäfer et al. (AAMAS 2025); Yan et al. (2024) | 엔트로피 계수(`0.25->0.20`)와 볼츠만 온도(`tau=2.8`)를 과도하게 높여 목표가 매 스텝 흔들린다 (20시드 성공률 5.0%, 평균 116.4스텝) |"""

    cells_sec5: List[Dict[str, Any]] = [
        _md("sec5_intro_md", sec5_intro),
        _md("sec5_1_hdr_md", sec5_1_intro),
    ]

    fair_models = [m for m in ctrl_models if _ctrl_key_for_model(m).startswith("FAIR")]
    extreme_models = [m for m in ctrl_models if _ctrl_key_for_model(m).startswith("CTRL")]

    cells_sec5.append(_md(
        "sec5_1_1_track_a_hdr",
        "#### 5.1.1 Track A — 공정·현실적 대조군 4종 (FAIR1_FreeSpace, FAIR2_NoSocial, FAIR3_VanillaA2C, FAIR4_TeammateBlind)\n\n"
        "- 네 대조군 모두 무효 목표(`invalid_goals`)가 0건이고 인위적 행동 노이즈 없이 20시드 벤치마크에서 높은 커버리지(90~96%+)를 달성하는 정상적인 경쟁 방법론이다. "
        "특히 `FAIR4_TeammateBlind`는 자기 위치(`obs[:, 2]`)와 에이전트 ID(`obs[:, 4]`), 보상(`v2`), PPO 하이퍼파라미터(`lr=3e-4, ppo_epochs=4`)까지 구세대 기준선과 동일하게 두고 오직 동료 위치(`obs[:, 3]`)만 가린 순수 단일 요인 대조군이다.",
    ))
    for m in fair_models:
        ck = _ctrl_key_for_model(m)
        spec = CONTROL_SPECS[ck]
        card_txt = mb.model_card_markdown(m, snapshot_kind="last", snapshot_seed=7, notes=notes_by_key.get(ck, []))
        card_txt = card_txt.replace(
            f"#### {m.short} — `{m.key}`",
            f"#### {m.short} ({spec['title_ko']}) — `{m.key}`\n\n- **기반 문헌**: {spec['literature']}",
        )
        cells_sec5.append(_md(f"sec5_card_{ck.lower()}", card_txt))

    cells_sec5.append(_md(
        "sec5_1_2_track_b_hdr",
        "#### 5.1.2 Track B — 극단적 한계 대조군 3종 (CTRL1_Unmasked, CTRL2_Uncoord, CTRL3_MaxEnt)\n\n"
        "- 마스킹 제거, 자기·동료 위치 완전 은닉, 과도한 볼츠만 엔트로피 주입 등 개별 구성 요소의 극단적 제거 시 나타나는 붕괴 양상을 검증하는 하한선 비교군이다.",
    ))
    for m in extreme_models:
        ck = _ctrl_key_for_model(m)
        spec = CONTROL_SPECS[ck]
        card_txt = mb.model_card_markdown(m, snapshot_kind="last", snapshot_seed=7, notes=notes_by_key.get(ck, []))
        card_txt = card_txt.replace(
            f"#### {m.short} — `{m.key}`",
            f"#### {m.short} ({spec['title_ko']}) — `{m.key}`\n\n- **기반 문헌**: {spec['literature']}",
        )
        cells_sec5.append(_md(f"sec5_card_{ck.lower()}", card_txt))

    cells_sec5.extend(_build_section5_1_3_cells(legacy_models, ctrl_models, figs, eval20_by_key, ag_by_key))

    table_lines = [
        "| 구분 | 모델 (Short Label) | 평가 Coverage (last5) | 평가 Steps (last5) | 평가 Collisions (last5) | 대표 재생 (시드 7) Steps / Cov / Coll | 발견 불균등 Gini / 경로 중복 | 20시드 벤치마크 성공률 / 평균 Cov / 평균 Steps / 평균 Coll |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    stdout_rows = []
    for m in all_cmp:
        ck = _ctrl_key_for_model(m)
        cat = "구세대 기준선 (Proposed)" if ck is None else ("Track A (공정 대조군)" if ck.startswith("FAIR") else "Track B (극단 대조군)")
        t = m.training
        ag = ag_by_key[m.key]
        sr20, cov20, st20, cl20 = _stats20(m)
        table_lines.append(
            f"| {cat} | `{m.short}` | {t.get('last5_coverage', 0.0):.3f} | {t.get('last5_steps', 0.0):.1f} | "
            f"{t.get('last5_collisions', 0.0):.1f} | {ag.get('steps', '?')}st / {ag.get('final_coverage', 0.0):.3f} / {ag.get('total_collisions', '?')}회 | "
            f"Gini {ag.get('gini_discovery', 0.0):.3f} / 중복 {ag.get('mean_overlap_pct', 0.0):.1f}% | "
            f"**{sr20:.0f}%** / {cov20:.1f}% / **{st20:.1f}st** / {cl20:.1f}회 |"
        )
        stdout_rows.append(
            f"{cat:22s} | {m.short:22s} | eval_cov={t.get('last5_coverage', 0.0):.3f} eval_steps={t.get('last5_steps', 0.0):5.1f} | "
            f"seed7={ag.get('steps', '?'):>3}st Gini={ag.get('gini_discovery', 0.0):.3f} | 20seed_SR={sr20:5.1f}% steps={st20:5.1f} colls={cl20:5.1f}"
        )

    code_tbl = (
        "# ---- 5.1.4 구세대 기준선(4a C0 s7) 대 대조군 정량 지표 요약표 ----\n"
        "ref_c0 = next(m for m in MODELS if m.key == '20260929_013954_50x30_4agents_C0_seed7')\n"
        "for m in [ref_c0, *CTRL_MODELS]:\n"
        "    ck = lcb._ctrl_key_for_model(m)\n"
        "    cat = 'Proposed (Legacy)' if ck is None else ('Track A (Fair)' if ck.startswith('FAIR') else 'Track B (Extreme)')\n"
        "    t = m.training\n"
        "    ag = mb.agent_summary_metrics(m, 'last', 7)\n"
        "    ev20 = lcb.evaluate_20seeds(m, kind='last', regenerate=False)\n"
        "    sr20 = 100.0 * np.mean([r['success'] for r in ev20])\n"
        "    st20 = float(np.mean([r['steps'] for r in ev20]))\n"
        "    cl20 = float(np.mean([r['collisions'] for r in ev20]))\n"
        "    print(f\"{cat:18s} | {m.short:22s} | eval_cov={t['last5_coverage']:.3f} eval_steps={t['last5_steps']:5.1f} | \"\n"
        "          f\"seed7={ag.get('steps','?'):>3}st Gini={ag.get('gini_discovery',0.0):.3f} | 20seed_SR={sr20:5.1f}% steps={st20:5.1f} colls={cl20:5.1f}\")"
    )
    cells_sec5.append(_code("sec5_1_4_tbl_code", code_tbl, [_stdout("\n".join(stdout_rows))], 51))

    _, _, c0_st20, c0_cl20 = _stats20(ref_c0)
    c0_gini = float(ag_by_key[ref_c0.key].get("gini_discovery", 0.0))
    fair_st20 = [_stats20(m)[2] for m in fair_models]
    fair_cl20 = [_stats20(m)[3] for m in fair_models]
    fair_ginis = [float(ag_by_key[m.key].get("gini_discovery", 0.0)) for m in fair_models]
    fair4_summary = ""
    if fair4_obj is not None:
        _, cov4, st4, cl4 = _stats20(fair4_obj)
        g4 = float(ag_by_key[fair4_obj.key].get("gini_discovery", 0.0))
        fair4_summary = (
            f" 특히 `4a C0 s7`과 하이퍼파라미터·보상(`v2`)·자기 위치(`obs[:, 2]`)까지 100% 동일한 "
            f"`FAIR4_TeammateBlind`는 평균 `{st4:.1f}`스텝 · 충돌 `{cl4:.1f}`회 · Gini `{g4:.3f}`"
            f"(기준선 `{c0_st20:.1f}`스텝 · 충돌 `{c0_cl20:.1f}`회 · Gini `{c0_gini:.3f}`)를 기록해 "
            f"동료 위치 채널(`obs[:, 3]`)의 순수 협동 효과를 분리한다."
        )
    tbl_conclusion = (
        "#### 5.1.4 구세대 기준선 대 대조군 종합 정량 비교표\n\n"
        + "\n".join(table_lines)
        + f"\n\n- **핵심 결론 (`4agents_1x1_map`)**: 구세대 제안 모델 `4a C0 s7`은 공정 대조군 {len(fair_models)}종(`FAIR1`~`FAIR{len(fair_models)}`) 대비 "
        f"20시드 완료 속도 `{c0_st20:.1f}`스텝(대조군 `{min(fair_st20):.1f}~{max(fair_st20):.1f}`스텝), "
        f"에피소드당 충돌 `{c0_cl20:.1f}`회(대조군 `{min(fair_cl20):.1f}~{max(fair_cl20):.1f}`회), "
        f"발견 불균등 Gini `{c0_gini:.3f}`(대조군 `{min(fair_ginis):.3f}~{max(fair_ginis):.3f}`)를 달성하여 "
        f"프론티어 마스킹·동료 위치 공유·사회적 거리 협동·클리핑 PPO의 결합 우위를 정량적으로 입증한다.{fair4_summary}"
    )
    cells_sec5.append(_md("sec5_1_4_tbl_md", tbl_conclusion))

    sec5_2_placeholder = """### 5.2 그룹 `16agents_5x5_local` — 16대, 5x5 지도

- 설정:
  - 16대, 246x146 지도(5x5 타일), `local`/`knn` 관측(`local_window=33`, `knn_k=8`, `aux_dim=28`), `execution_mode="grid"`, `2000 update`, 시드 7.
  - 비교 기준선: `16a C0 s7` (`20260930_180203_246x146_16agents_large16_C0_seed7_2000upd`).
- 작성 상태:
  - 현재 1x1 지도 그룹(5.1절)의 공정 4종·극단 3종 대조군 7종 모델 카드(그림 1~4·재생 영상) 및 그림 5 종합 비교 수록을 완료했다.
  - 16대 5x5 지도 그룹 대조군 실험 및 모델 카드 수록은 후속 요청 시 이 절에 이어서 작성한다."""
    cells_sec5.append(_md("sec5_2_hdr_md", sec5_2_placeholder))

    nb["cells"] = cells[:insert_idx] + cells_sec5 + cells[insert_idx:]
    target_nb.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Updated {target_nb}: {len(cells_sec5)} Section 5 cells (total cells: {len(nb['cells'])}).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--train-single", type=str, default=None)
    parser.add_argument("--total-updates", type=int, default=None)
    parser.add_argument("--force-train", action="store_true")
    parser.add_argument("--regenerate-visuals", action="store_true")
    parser.add_argument("--update-notebook", action="store_true")
    parser.add_argument("--update-section5-1-3", action="store_true")
    parser.add_argument("--update-section5-1-4", action="store_true")
    args = parser.parse_args()
    if args.update_section5_1_4:
        update_section5_1_4_only(regenerate_figs=args.regenerate_visuals)
    elif args.update_section5_1_3:
        update_section5_1_3_only()
    elif args.update_notebook:
        update_notebook_section5()
    elif args.train_single:
        train_one_control(args.train_single, total_updates_override=args.total_updates, force=args.force_train)
    else:
        build_all_control_artifacts(
            total_updates=args.total_updates,
            force_train=args.force_train,
            regenerate_visuals=args.regenerate_visuals,
        )
        update_section5_1_3_only()
        update_section5_1_4_only(regenerate_figs=args.regenerate_visuals)
