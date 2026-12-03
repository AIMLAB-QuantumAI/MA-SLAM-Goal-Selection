"""OWNER: PILOT — project-owned trainer for the centralized exact-matching joint-Q (V-18).

Orchestrates the protected TASK-017/018 matching primitives with a configured TD estimator:

- selection: ``select_joint_epsilon_greedy_action`` (joint-matching epsilon; never per-robot),
- loss:      ``compute_factorized_joint_td_loss`` (DQN or exact-matching Double DQN),
- target:    ``create_frozen_target_network`` + ``hard_update_target_network``.

The 3D snapshot enters through :func:`central_q.adapter.to_candidate_decision_snapshot`; transitions
are stored in the memory-safe :class:`central_q.replay.CentralJointQReplay`.

**Time-limit bootstrap (D-P4, default True).** ``learning`` zeroes the bootstrap on
``done = terminated | truncated``. To keep the value target correct across a *time-limit* truncation
without editing ``learning``, the replay passes an all-False ``truncated`` to the reused batch
builder when ``time_limit_bootstrap`` is True (the true ``truncated`` is still stored + logged). This
is a deliberate, documented bypass, reproducible via the config flag (E3-08).

This module trains; it launches nothing on import and touches no Isaac.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import hashlib

import torch

from ...contracts import CONTRACT_VERSIONS, Decision3DSnapshot
from ...synthetic import make_synthetic_snapshot
from .adapter import to_candidate_decision_snapshot
from .replay import CentralJointQReplay
from ....integrations.rrt_marl_vendor.observation_snapshot import (
    CandidateDecisionSnapshot,
)
from ....learning.factorized_joint_q import (
    FactorizedJointQNetwork,
    FactorizedJointQNetworkConfig,
)
from ....learning.joint_q_learning import (
    FactorizedJointQLearningConfig,
    compute_factorized_joint_td_loss,
    create_frozen_target_network,
    hard_update_target_network,
    select_joint_epsilon_greedy_action,
)

CHECKPOINT_SCHEMA = "central3d-joint-q-checkpoint-v1"
_EIGHT_GIB = 8 * 1024**3


class CentralTrainerError(Exception):
    """Raised on invalid central trainer configuration or use."""


@dataclass
class CentralTrainerConfig:
    """Scalar configuration for the central joint-Q trainer (mirrors the JSON config)."""

    experiment_id: str = "central3d_smoke"
    model_id: str = "FACTORIZED-MATCHING-JOINT-Q-V1"
    device: str = "cpu"
    # optimizer
    learning_rate: float = 1e-4
    betas: tuple[float, float] = (0.9, 0.999)
    adam_eps: float = 1e-8
    weight_decay: float = 0.0
    grad_clip_global_norm: float = 10.0
    gamma: float = 0.99
    target_estimator: str = "dqn"
    # replay
    replay_capacity: int = 256
    batch_size: int = 16
    warmup_transitions: int = 16
    map_codec: str = "float32"
    storage_device: str = "cpu"
    verify_lossless: bool = True
    # target
    hard_sync_interval_updates: int = 8
    # exploration
    epsilon_start: float = 1.0
    epsilon_end: float = 0.2
    epsilon_decay_transitions: int = 64
    # objective
    time_limit_bootstrap: bool = True
    # schedule
    maximum_updates: int = 48
    # seeds
    seed_model_init: int = 0
    seed_exploration: int = 0
    seed_replay: int = 0
    seed_probe: int = 0
    # network
    embedding_dim: int = 64
    fusion_dim: int = 128
    head_hidden_dim: int = 128


@dataclass
class _GradClipStats:
    pre_clip: list = field(default_factory=list)
    post_clip: list = field(default_factory=list)
    clip_hits: int = 0


class CentralJointQTrainer:
    """Owns the online/target networks, optimizer, replay, epsilon schedule, and telemetry."""

    def __init__(self, config: CentralTrainerConfig) -> None:
        if not isinstance(config, CentralTrainerConfig):
            raise CentralTrainerError("config must be a CentralTrainerConfig")
        self.config = config
        self.device = torch.device(config.device)

        torch.manual_seed(int(config.seed_model_init))
        net_cfg = FactorizedJointQNetworkConfig(
            embedding_dim=config.embedding_dim,
            fusion_dim=config.fusion_dim,
            head_hidden_dim=config.head_hidden_dim,
        )
        self.online = FactorizedJointQNetwork(net_cfg).to(self.device)
        self.target = create_frozen_target_network(self.online)
        self.optimizer = torch.optim.Adam(
            self.online.parameters(),
            lr=config.learning_rate,
            betas=tuple(config.betas),
            eps=config.adam_eps,
            weight_decay=config.weight_decay,
        )
        self.learning_config = FactorizedJointQLearningConfig(
            gamma=config.gamma,
            target_estimator=config.target_estimator,
        )
        self.replay = CentralJointQReplay(
            capacity=config.replay_capacity,
            map_codec=config.map_codec,
            storage_device=config.storage_device,
            sample_seed=config.seed_replay,
            verify_lossless=config.verify_lossless,
        )
        self._explore_gen = torch.Generator(device=self.device).manual_seed(
            int(config.seed_exploration)
        )
        self.transitions_collected = 0
        self.updates = 0
        self.target_sync_count = 0
        self.metrics: list[dict] = []
        self.grad_clip = _GradClipStats()

    # -- memory estimate ---------------------------------------------------- #
    def estimated_replay_bytes(self, *, robots: int = 4, candidates: int = 32,
                               height: int = 128, width: int = 128) -> dict:
        """Analytic replay memory estimate (before any push) + an >8 GiB warning."""

        f = 4  # float32 bytes
        nonmap_per_snapshot = (
            robots * candidates * 6 * f  # pair
            + candidates * 4 * f          # candidate
            + candidates * 1              # slot mask (bool)
            + robots * candidates * 1     # valid mask (bool)
            + robots * 3 * f              # scalars
            + robots * 2 * f              # robot_type
            + robots * 16 * f            # scan
        )
        map_per_snapshot = self.replay.codec.bytes_per_snapshot(4, height, width)
        per_snapshot = nonmap_per_snapshot + map_per_snapshot
        per_transition = (
            2 * per_snapshot + robots * 8 + robots * f + 1 + 1  # cols(int64)+reward+flags
        )
        total = per_transition * self.config.replay_capacity
        return {
            "map_codec": self.replay.codec.name,
            "bytes_per_snapshot_map": map_per_snapshot,
            "bytes_per_transition_estimate": per_transition,
            "replay_capacity": self.config.replay_capacity,
            "expected_replay_bytes": total,
            "expected_replay_gib": round(total / 1024**3, 4),
            "exceeds_8gib": bool(total > _EIGHT_GIB),
        }

    # -- exploration schedule ----------------------------------------------- #
    @property
    def epsilon(self) -> float:
        c = self.config
        denom = max(int(c.epsilon_decay_transitions) - 1, 1)
        frac = min(self.transitions_collected / denom, 1.0)
        return float(c.epsilon_start + frac * (c.epsilon_end - c.epsilon_start))

    # -- collection --------------------------------------------------------- #
    def select(self, state: Decision3DSnapshot):
        """Return the reused joint epsilon-greedy selection for a C1 state (on the trainer device)."""

        vendor = to_candidate_decision_snapshot(state)
        return select_joint_epsilon_greedy_action(
            self.online, vendor, epsilon=self.epsilon, generator=self._explore_gen
        )

    @staticmethod
    def _slice_vendor(vendor: CandidateDecisionSnapshot, index: int) -> CandidateDecisionSnapshot:
        sl = slice(index, index + 1)
        return CandidateDecisionSnapshot(
            pair_features=vendor.pair_features[sl],
            candidate_features=vendor.candidate_features[sl],
            candidate_slot_mask=vendor.candidate_slot_mask[sl],
            candidate_valid_mask=vendor.candidate_valid_mask[sl],
            map_features=vendor.map_features[sl],
            scalars=vendor.scalars[sl],
            robot_type=vendor.robot_type[sl],
            scan=vendor.scan[sl],
        )

    def observe(
        self,
        state: Decision3DSnapshot,
        selected_matching_columns: torch.Tensor,
        reward_per_robot: torch.Tensor,
        next_state: Decision3DSnapshot,
        terminated: torch.Tensor,
        truncated: torch.Tensor,
        *,
        scenario_id: str,
        decision_index: int,
    ) -> None:
        """Adapt + split a (B,R) transition into B=1 records and push them to the replay."""

        vendor_state = to_candidate_decision_snapshot(state)
        vendor_next = to_candidate_decision_snapshot(next_state)
        batch = vendor_state.batch_size
        for b in range(batch):
            self.replay.push(
                self._slice_vendor(vendor_state, b),
                selected_matching_columns[b : b + 1],
                reward_per_robot[b : b + 1],
                self._slice_vendor(vendor_next, b),
                terminated[b : b + 1],
                truncated[b : b + 1],
                scenario_id=f"{scenario_id}-env{b}",
                decision_index=decision_index,
            )
            self.transitions_collected += 1

    # -- update ------------------------------------------------------------- #
    def _grad_norms(self) -> float:
        grads = [p.grad.detach() for p in self.online.parameters() if p.grad is not None]
        if not grads:
            return 0.0
        return float(torch.norm(torch.stack([g.norm() for g in grads])))

    def update(self) -> dict | None:
        """Run at most one optimizer step; return the telemetry row or None if not ready/done."""

        if self.updates >= int(self.config.maximum_updates):
            return None
        if len(self.replay) < int(self.config.warmup_transitions):
            return None

        records = self.replay.sample(int(self.config.batch_size))
        assembled = self.replay.assemble_training_batch(
            records,
            time_limit_bootstrap=self.config.time_limit_bootstrap,
            device=self.device,
        )
        self.optimizer.zero_grad(set_to_none=True)
        result = compute_factorized_joint_td_loss(
            self.online, self.target, assembled.batch, config=self.learning_config
        )
        result.loss.backward()
        clip = float(self.config.grad_clip_global_norm)
        pre_clip = float(
            torch.nn.utils.clip_grad_norm_(self.online.parameters(), clip)
        )
        post_clip = self._grad_norms()
        clip_hit = bool(pre_clip > clip)
        self.optimizer.step()
        self.updates += 1

        self.grad_clip.pre_clip.append(pre_clip)
        self.grad_clip.post_clip.append(post_clip)
        self.grad_clip.clip_hits += int(clip_hit)

        did_sync = False
        if self.updates % int(self.config.hard_sync_interval_updates) == 0:
            hard_update_target_network(self.online, self.target)
            self.target_sync_count += 1
            did_sync = True

        row = {
            "t": self.updates,
            "kind": "update",
            "update_index": self.updates,
            "loss": float(result.loss),
            "td_error_mean": float(result.td_error.mean()),
            "td_error_abs_mean": float(result.td_error.abs().mean()),
            "predicted_joint_q_mean": float(result.predicted_joint_q.mean()),
            "td_target_mean": float(result.td_target.mean()),
            "next_max_joint_q_mean": float(result.next_max_joint_q.mean()),
            "next_selector_joint_q_mean": float(result.next_selector_joint_q.mean()),
            "target_estimator": result.target_estimator,
            "grad_norm_pre_clip": pre_clip,
            "grad_norm_post_clip": post_clip,
            "clip_hit": clip_hit,
            "lr": float(self.optimizer.param_groups[0]["lr"]),
            "epsilon": self.epsilon,
            "replay_size": len(self.replay),
            "target_sync_count": self.target_sync_count,
            "target_synced_this_update": did_sync,
            "time_limit_bootstrap": bool(self.config.time_limit_bootstrap),
            "true_truncated_count": int(assembled.true_truncated.sum()),
        }
        self.metrics.append(row)
        return row

    # -- grad clip diagnostic ---------------------------------------------- #
    def grad_clip_diagnosis(self, *, exp004_pre_clip_mean: float = 23.55) -> dict:
        """Summarise grad-clip pressure; propose lr/clip candidates if clip_hit ratio >= 0.8."""

        n = len(self.grad_clip.pre_clip)
        if n == 0:
            return {"updates": 0, "clip_hit_ratio": None, "note": "no updates"}
        pre = torch.tensor(self.grad_clip.pre_clip)
        ratio = self.grad_clip.clip_hits / n
        diag = {
            "updates": n,
            "clip_hit_ratio": round(ratio, 4),
            "pre_clip_mean": round(float(pre.mean()), 4),
            "pre_clip_max": round(float(pre.max()), 4),
            "pre_clip_min": round(float(pre.min()), 4),
            "clip": float(self.config.grad_clip_global_norm),
            "lr": float(self.config.learning_rate),
            "exp004_pre_clip_mean": exp004_pre_clip_mean,
        }
        if ratio >= 0.8:
            lr = self.config.learning_rate
            clip = self.config.grad_clip_global_norm
            diag["high_clip_pressure"] = True
            diag["proposed_candidates"] = [
                {"name": "lower_lr", "learning_rate": lr / 3.0, "grad_clip_global_norm": clip,
                 "rationale": "reduce step size so raw grad norm falls below clip more often"},
                {"name": "raise_clip", "learning_rate": lr, "grad_clip_global_norm": clip * 2.5,
                 "rationale": "let larger-but-consistent grads through; monitor loss stability"},
                {"name": "lower_lr_and_raise_clip", "learning_rate": lr / 2.0,
                 "grad_clip_global_norm": clip * 2.0,
                 "rationale": "combined; most conservative wrt divergence"},
            ]
            diag["note"] = "clip_hit_ratio>=0.8: propose (do not sweep) — see candidates"
        else:
            diag["high_clip_pressure"] = False
            diag["note"] = "clip_hit_ratio<0.8: lr/clip acceptable for the smoke"
        return diag

    # -- probe + checkpoint ------------------------------------------------- #
    def _probe(self) -> dict:
        """Deterministic fixed-input output fingerprint (used for checkpoint round-trip)."""

        snap = make_synthetic_snapshot(
            batch=2, layers=1, seed=int(self.config.seed_probe), device=self.device
        )
        vendor = to_candidate_decision_snapshot(snap)
        was_training = self.online.training
        self.online.eval()
        with torch.no_grad():
            out = self.online(vendor)
        if was_training:
            self.online.train()
        flat = torch.cat(
            (out.candidate_q.reshape(-1), out.idle_q.reshape(-1))
        ).to(torch.float64).cpu()
        digest = hashlib.sha256(flat.numpy().tobytes()).hexdigest()
        return {
            "probe_seed": int(self.config.seed_probe),
            "probe_sha256": digest,
            "candidate_q_mean": float(out.candidate_q.mean()),
            "idle_q_mean": float(out.idle_q.mean()),
        }

    def checkpoint_payload(self, *, run_id: str, config_sha256: str) -> dict:
        """Assemble a fully self-describing checkpoint dict (schema central3d-joint-q-checkpoint-v1)."""

        return {
            "schema_version": CHECKPOINT_SCHEMA,
            "run_id": run_id,
            "experiment_id": self.config.experiment_id,
            "model_id": self.config.model_id,
            "config_sha256": config_sha256,
            "contract_versions": dict(CONTRACT_VERSIONS),
            "online_state": self.online.state_dict(),
            "target_state": self.target.state_dict(),
            "optimizer_state": self.optimizer.state_dict(),
            "counts": {
                "updates": self.updates,
                "transitions_collected": self.transitions_collected,
                "target_sync_count": self.target_sync_count,
                "replay_size": len(self.replay),
            },
            "seed_roles": {
                "model_init": self.config.seed_model_init,
                "exploration": self.config.seed_exploration,
                "replay": self.config.seed_replay,
                "probe": self.config.seed_probe,
            },
            "time_limit_bootstrap": bool(self.config.time_limit_bootstrap),
            "target_estimator": self.config.target_estimator,
            "map_codec": self.replay.codec.name,
            "probe": self._probe(),
        }

    def reproduce_probe(self) -> dict:
        """Recompute the deterministic probe (for load-time verification)."""

        return self._probe()


__all__ = [
    "CHECKPOINT_SCHEMA",
    "CentralJointQTrainer",
    "CentralTrainerConfig",
    "CentralTrainerError",
]
