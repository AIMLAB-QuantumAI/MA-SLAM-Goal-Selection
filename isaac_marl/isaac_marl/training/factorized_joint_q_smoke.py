"""Bounded replay, optimization, and checkpoint primitives for TASK-018.

This module composes protected project-owned interfaces.  It never imports the
third-party package and never owns a vendor environment object beyond a caller-
supplied session scope.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import struct
from typing import Any

import torch
from torch import nn

from ..goal_assignment.matching_problem import DecodedExternalActions
from ..integrations.rrt_marl_vendor.observation_snapshot import CandidateDecisionSnapshot
from ..learning.factorized_joint_q import (
    FactorizedJointQNetwork,
    FactorizedJointQNetworkConfig,
)
from ..learning.joint_q_learning import (
    FactorizedJointQLearningConfig,
    FactorizedJointQTransitionBatch,
    build_factorized_joint_q_transition_batch,
    compute_factorized_joint_td_loss,
    hard_update_target_network,
    select_joint_epsilon_greedy_action,
)


class FactorizedJointQSmokeError(Exception):
    """Base error for the bounded smoke-training implementation."""


class FactorizedJointQSmokeConfigError(FactorizedJointQSmokeError):
    """Raised when the frozen smoke contract is invalid."""


class FactorizedJointQReplayError(FactorizedJointQSmokeError):
    """Raised when bounded replay cannot preserve the TASK-017 contract."""


class FactorizedJointQUpdateError(FactorizedJointQSmokeError):
    """Raised before or during a non-finite or invalid optimizer update."""


class FactorizedJointQCheckpointError(FactorizedJointQSmokeError):
    """Raised when strict checkpoint save or load fails."""


class FactorizedJointQSmokeArtifactError(FactorizedJointQSmokeError):
    """Raised when a strict JSON/JSONL smoke artifact is invalid."""


@dataclass(frozen=True)
class FactorizedJointQSmokeConfig:
    replay_capacity: int = 256
    replay_batch_size: int = 16
    replay_warmup: int = 16
    maximum_updates: int = 48
    target_sync_interval: int = 8
    expected_target_syncs: int = 6
    gradient_clip_norm: float = 10.0
    learning_rate: float = 1.0e-4
    adam_betas: tuple[float, float] = (0.9, 0.999)
    adam_epsilon: float = 1.0e-8
    weight_decay: float = 0.0
    epsilon_start: float = 1.0
    epsilon_end: float = 0.2
    epsilon_decay_transitions: int = 64
    training_cycles: int = 3
    collector_horizon: int = 12
    robot_count: int = 4
    candidate_count: int = 32
    gamma: float = 0.99

    def __post_init__(self) -> None:
        integer_fields = (
            "replay_capacity", "replay_batch_size", "replay_warmup",
            "maximum_updates", "target_sync_interval", "expected_target_syncs",
            "epsilon_decay_transitions", "training_cycles", "collector_horizon",
            "robot_count", "candidate_count",
        )
        for name in integer_fields:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise FactorizedJointQSmokeConfigError(f"{name} must be a positive integer")
        if self.replay_batch_size > self.replay_capacity:
            raise FactorizedJointQSmokeConfigError("replay_batch_size exceeds capacity")
        if self.replay_warmup < self.replay_batch_size:
            raise FactorizedJointQSmokeConfigError("replay_warmup must be at least batch size")
        if self.maximum_updates // self.target_sync_interval != self.expected_target_syncs or self.maximum_updates % self.target_sync_interval:
            raise FactorizedJointQSmokeConfigError("target schedule does not produce expected sync count")
        finite_positive = ("gradient_clip_norm", "learning_rate", "adam_epsilon")
        for name in finite_positive:
            value = float(getattr(self, name))
            if not math.isfinite(value) or value <= 0:
                raise FactorizedJointQSmokeConfigError(f"{name} must be finite and positive")
        for name in ("weight_decay", "gamma", "epsilon_start", "epsilon_end"):
            value = float(getattr(self, name))
            if not math.isfinite(value) or value < 0:
                raise FactorizedJointQSmokeConfigError(f"{name} must be finite and non-negative")
        if self.weight_decay != 0.0 or not 0 <= self.gamma <= 1:
            raise FactorizedJointQSmokeConfigError("weight_decay/gamma violate smoke contract")
        if not 0 <= self.epsilon_end <= self.epsilon_start <= 1:
            raise FactorizedJointQSmokeConfigError("epsilon endpoints must satisfy 0 <= end <= start <= 1")
        if not isinstance(self.adam_betas, tuple) or len(self.adam_betas) != 2:
            raise FactorizedJointQSmokeConfigError("adam_betas must be a pair")
        if any(not math.isfinite(float(x)) or not 0 <= float(x) < 1 for x in self.adam_betas):
            raise FactorizedJointQSmokeConfigError("adam_betas must be finite in [0,1)")


@dataclass(frozen=True)
class ReplaySample:
    batch: FactorizedJointQTransitionBatch
    indices: tuple[int, ...]
    append_ids: tuple[int, ...]
    fingerprint: str


@dataclass(frozen=True)
class OptimizerUpdateResult:
    update_index: int
    loss: float
    predicted_joint_q: Mapping[str, float]
    next_max_joint_q: Mapping[str, float]
    td_target: Mapping[str, float]
    td_error: Mapping[str, float]
    team_reward: Mapping[str, float]
    done_fraction: float
    gradient_tensor_count: int
    pre_clip_gradient_norm: float
    post_clip_gradient_norm: float
    online_parameter_norm: float
    online_parameter_change_norm: float
    target_gradient_tensor_count: int
    target_sync_occurred: bool
    online_target_equal_after_sync: bool
    nan_inf_count: int
    replay_sample_fingerprint: str
    replay_sample_indices: tuple[int, ...]


@dataclass(frozen=True)
class EpisodeResult:
    transitions: tuple[Mapping[str, Any], ...]
    updates: tuple[OptimizerUpdateResult, ...]
    decisions: int
    environment_done: bool
    collector_horizon: bool
    team_return: float


@dataclass(frozen=True)
class CheckpointLoadResult:
    payload: Mapping[str, Any]
    online_fingerprint: str
    target_fingerprint: str
    optimizer_fingerprint: str


@dataclass(frozen=True)
class _ReplayRecord:
    append_id: int
    scenario_id: str
    transition: FactorizedJointQTransitionBatch


SNAPSHOT_FIELDS = (
    "pair_features", "candidate_features", "candidate_slot_mask",
    "candidate_valid_mask", "map_features", "scalars", "robot_type", "scan",
)
CHECKPOINT_SCHEMA = "factorized-joint-q-smoke-checkpoint-v1"
TRAINING_SYMBOLS = ("TC0", "TM0", "TD0", "TC1", "TM1", "TD1")
VALIDATION_SYMBOLS = ("VC0", "VM0", "VD0")


def strict_json_dumps(value: object, *, indent: int | None = None) -> str:
    try:
        return json.dumps(value, sort_keys=True, indent=indent, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise FactorizedJointQSmokeArtifactError(f"value is not strict finite JSON: {exc}") from exc


def _snapshot_from_fields(fields: Mapping[str, torch.Tensor]) -> CandidateDecisionSnapshot:
    return CandidateDecisionSnapshot(**{name: fields[name] for name in SNAPSHOT_FIELDS})


def stack_candidate_decision_snapshots(
    snapshots: Sequence[CandidateDecisionSnapshot],
) -> CandidateDecisionSnapshot:
    if not isinstance(snapshots, Sequence) or not snapshots:
        raise FactorizedJointQReplayError("snapshots must be a non-empty sequence")
    reference = snapshots[0]
    fields: dict[str, torch.Tensor] = {}
    for name in SNAPSHOT_FIELDS:
        tensors = []
        for index, snapshot in enumerate(snapshots):
            if not isinstance(snapshot, CandidateDecisionSnapshot):
                raise FactorizedJointQReplayError(f"snapshot {index} has invalid type")
            tensor = getattr(snapshot, name)
            if tensor.shape[1:] != getattr(reference, name).shape[1:] or tensor.dtype != getattr(reference, name).dtype or tensor.device != getattr(reference, name).device:
                raise FactorizedJointQReplayError(f"snapshot field {name} contract mismatch at index {index}")
            tensors.append(tensor)
        fields[name] = torch.cat(tensors, dim=0).clone()
    return _snapshot_from_fields(fields)


def move_candidate_decision_snapshot(
    snapshot: CandidateDecisionSnapshot, device: str | torch.device,
) -> CandidateDecisionSnapshot:
    target = torch.device(device)
    return _snapshot_from_fields({
        name: getattr(snapshot, name).detach().to(device=target, copy=True)
        for name in SNAPSHOT_FIELDS
    })


def linear_epsilon_schedule(transition_index: int, config: FactorizedJointQSmokeConfig) -> float:
    if isinstance(transition_index, bool) or not isinstance(transition_index, int) or transition_index < 0:
        raise FactorizedJointQSmokeConfigError("transition_index must be non-negative integer")
    denominator = config.epsilon_decay_transitions - 1
    fraction = 1.0 if denominator == 0 else min(transition_index / denominator, 1.0)
    return float(config.epsilon_start + fraction * (config.epsilon_end - config.epsilon_start))


class FactorizedJointQReplayBuffer:
    """Bounded FIFO replay storing validated detached CPU matching transitions."""

    def __init__(self, *, capacity: int, robot_count: int = 4, candidate_count: int = 32) -> None:
        if any(isinstance(x, bool) or not isinstance(x, int) or x < 1 for x in (capacity, robot_count, candidate_count)):
            raise FactorizedJointQReplayError("capacity/R/K must be positive integers")
        self.capacity = capacity
        self.robot_count = robot_count
        self.candidate_count = candidate_count
        self._records: list[_ReplayRecord] = []
        self.append_count = 0
        self.eviction_count = 0
        self.sampled_batch_count = 0
        self.scenario_distribution: Counter[str] = Counter()
        self.candidate_action_count = 0
        self.private_idle_action_count = 0

    def __len__(self) -> int:
        return len(self._records)

    def append(
        self,
        state: CandidateDecisionSnapshot,
        selected_matching_columns: torch.Tensor,
        reward_per_robot: torch.Tensor,
        next_state: CandidateDecisionSnapshot,
        terminated: torch.Tensor,
        truncated: torch.Tensor,
        *,
        scenario_id: str,
    ) -> None:
        if not isinstance(scenario_id, str) or not scenario_id:
            raise FactorizedJointQReplayError("scenario_id must be a non-empty string")
        try:
            batch = build_factorized_joint_q_transition_batch(
                state, selected_matching_columns, reward_per_robot,
                next_state, terminated, truncated,
            )
        except Exception as exc:
            raise FactorizedJointQReplayError(f"TASK-017 replay validation failed: {exc}") from exc
        if batch.batch_size != 1 or batch.robot_count != self.robot_count or batch.candidate_count != self.candidate_count:
            raise FactorizedJointQReplayError("replay requires one E=1 transition with frozen R/K")
        cpu_state = move_candidate_decision_snapshot(batch.state, "cpu")
        cpu_next = move_candidate_decision_snapshot(batch.next_state, "cpu")
        cpu_batch = build_factorized_joint_q_transition_batch(
            cpu_state,
            batch.selected_matching_columns.detach().to("cpu", copy=True),
            batch.reward_per_robot.detach().to("cpu", copy=True),
            cpu_next,
            batch.terminated.detach().to("cpu", copy=True),
            batch.truncated.detach().to("cpu", copy=True),
        )
        self.append_count += 1
        if len(self._records) == self.capacity:
            self._records.pop(0)
            self.eviction_count += 1
        self._records.append(_ReplayRecord(self.append_count, scenario_id, cpu_batch))
        self.scenario_distribution[scenario_id] += 1
        columns = cpu_batch.selected_matching_columns
        self.candidate_action_count += int((columns < self.candidate_count).sum().item())
        self.private_idle_action_count += int((columns >= self.candidate_count).sum().item())

    def sample(
        self, *, batch_size: int, generator: torch.Generator, device: str | torch.device,
    ) -> ReplaySample:
        if not isinstance(generator, torch.Generator) or generator.device.type != "cpu":
            raise FactorizedJointQReplayError("replay generator must be a CPU torch.Generator")
        if isinstance(batch_size, bool) or not isinstance(batch_size, int) or batch_size < 1 or batch_size > len(self):
            raise FactorizedJointQReplayError("batch_size must be in [1, current replay size]")
        indices_tensor = torch.randperm(len(self), generator=generator)[:batch_size]
        indices = tuple(int(x) for x in indices_tensor.tolist())
        records = [self._records[index] for index in indices]
        state_cpu = stack_candidate_decision_snapshots([record.transition.state for record in records])
        next_cpu = stack_candidate_decision_snapshots([record.transition.next_state for record in records])
        selected_cpu = torch.cat([record.transition.selected_matching_columns for record in records], dim=0)
        reward_cpu = torch.cat([record.transition.reward_per_robot for record in records], dim=0)
        terminated_cpu = torch.cat([record.transition.terminated for record in records], dim=0)
        truncated_cpu = torch.cat([record.transition.truncated for record in records], dim=0)
        target = torch.device(device)
        batch = build_factorized_joint_q_transition_batch(
            move_candidate_decision_snapshot(state_cpu, target),
            selected_cpu.to(target, copy=True), reward_cpu.to(target, copy=True),
            move_candidate_decision_snapshot(next_cpu, target),
            terminated_cpu.to(target, copy=True), truncated_cpu.to(target, copy=True),
        )
        append_ids = tuple(record.append_id for record in records)
        framed = strict_json_dumps({"indices": indices, "append_ids": append_ids}).encode("utf-8")
        self.sampled_batch_count += 1
        return ReplaySample(batch, indices, append_ids, hashlib.sha256(framed).hexdigest())

    def metadata(self) -> dict[str, object]:
        return {
            "capacity": self.capacity,
            "final_size": len(self),
            "append_count": self.append_count,
            "eviction_count": self.eviction_count,
            "sampled_batch_count": self.sampled_batch_count,
            "scenario_distribution": dict(sorted(self.scenario_distribution.items())),
            "candidate_action_count": self.candidate_action_count,
            "private_idle_action_count": self.private_idle_action_count,
        }


def _framed(digest: Any, data: bytes) -> None:
    digest.update(struct.pack(">Q", len(data)))
    digest.update(data)


def _tensor_bytes(tensor: torch.Tensor) -> tuple[bytes, bytes, bytes]:
    canonical = tensor.detach().to(device="cpu", copy=True).contiguous()
    shape = strict_json_dumps(list(canonical.shape)).encode("ascii")
    return str(canonical.dtype).encode("ascii"), shape, bytes(canonical.untyped_storage())


def fingerprint_model_state(model_or_state: nn.Module | Mapping[str, torch.Tensor]) -> str:
    state = model_or_state.state_dict() if isinstance(model_or_state, nn.Module) else model_or_state
    if not isinstance(state, Mapping):
        raise FactorizedJointQCheckpointError("model state must be a mapping")
    digest = hashlib.sha256(b"factorized-joint-q-model-state-v1")
    for key in sorted(state):
        tensor = state[key]
        if not isinstance(key, str) or not isinstance(tensor, torch.Tensor):
            raise FactorizedJointQCheckpointError("model state keys/tensors are invalid")
        _framed(digest, key.encode("utf-8"))
        for part in _tensor_bytes(tensor):
            _framed(digest, part)
    return digest.hexdigest()


def _fingerprint_value(digest: Any, value: object) -> None:
    if isinstance(value, torch.Tensor):
        _framed(digest, b"tensor")
        for part in _tensor_bytes(value):
            _framed(digest, part)
    elif isinstance(value, Mapping):
        _framed(digest, b"mapping")
        for key in sorted(value, key=lambda x: (type(x).__name__, repr(x))):
            _framed(digest, f"{type(key).__name__}:{key!r}".encode("utf-8"))
            _fingerprint_value(digest, value[key])
    elif isinstance(value, (list, tuple)):
        _framed(digest, f"sequence:{type(value).__name__}:{len(value)}".encode("ascii"))
        for item in value:
            _fingerprint_value(digest, item)
    elif value is None or isinstance(value, (bool, int, float, str)):
        _framed(digest, strict_json_dumps(value).encode("utf-8"))
    else:
        raise FactorizedJointQCheckpointError(f"unsupported optimizer-state value {type(value).__name__}")


def fingerprint_optimizer_state(optimizer_or_state: torch.optim.Optimizer | Mapping[str, object]) -> str:
    state = optimizer_or_state.state_dict() if isinstance(optimizer_or_state, torch.optim.Optimizer) else optimizer_or_state
    digest = hashlib.sha256(b"factorized-joint-q-optimizer-state-v1")
    _fingerprint_value(digest, state)
    return digest.hexdigest()


def fingerprint_candidate_decision_snapshot(snapshot: CandidateDecisionSnapshot) -> str:
    digest = hashlib.sha256()
    _framed(digest, b"candidate-decision-snapshot-v1")
    for name in SNAPSHOT_FIELDS:
        tensor = getattr(snapshot, name)
        dtype, shape, raw = _tensor_bytes(tensor)
        _framed(digest, name.encode("utf-8")); _framed(digest, dtype)
        # Match the protected TASK-012 framing exactly.
        digest.update(struct.pack(">Q", tensor.ndim))
        for dimension in tensor.shape:
            digest.update(struct.pack(">Q", int(dimension)))
        _framed(digest, raw)
    return digest.hexdigest()


def tensor_sha256(tensor: torch.Tensor) -> str:
    digest = hashlib.sha256(b"task018-tensor-v1")
    for part in _tensor_bytes(tensor):
        _framed(digest, part)
    return digest.hexdigest()


def _stats(tensor: torch.Tensor) -> dict[str, float]:
    value = tensor.detach().to(dtype=torch.float64)
    result = {
        "min": float(value.min().item()), "max": float(value.max().item()),
        "mean": float(value.mean().item()),
        "std": float(value.std(unbiased=False).item()),
    }
    if not all(math.isfinite(x) for x in result.values()):
        raise FactorizedJointQUpdateError("non-finite tensor statistic")
    return result


def _parameter_norm(parameters: Sequence[torch.Tensor]) -> float:
    total = sum(float(torch.sum(p.detach().to(torch.float64) ** 2).item()) for p in parameters)
    return math.sqrt(total)


def _state_equal(first: nn.Module, second: nn.Module) -> bool:
    a, b = first.state_dict(), second.state_dict()
    return tuple(a) == tuple(b) and all(torch.equal(a[key], b[key]) for key in a)


def perform_factorized_joint_q_optimizer_update(
    online_network: FactorizedJointQNetwork,
    target_network: FactorizedJointQNetwork,
    optimizer: torch.optim.Optimizer,
    sample: ReplaySample,
    *,
    update_index: int,
    config: FactorizedJointQSmokeConfig,
) -> OptimizerUpdateResult:
    if update_index < 1 or update_index > config.maximum_updates:
        raise FactorizedJointQUpdateError("update_index outside frozen bounded schedule")
    before = [parameter.detach().clone() for parameter in online_network.parameters()]
    online_network.train()
    optimizer.zero_grad(set_to_none=True)
    result = compute_factorized_joint_td_loss(
        online_network, target_network, sample.batch,
        config=FactorizedJointQLearningConfig(gamma=config.gamma),
    )
    if not bool(torch.isfinite(result.loss)):
        raise FactorizedJointQUpdateError("TD loss is non-finite")
    result.loss.backward()
    gradients = [p.grad for p in online_network.parameters() if p.grad is not None]
    if not gradients or any(not bool(torch.isfinite(g).all()) for g in gradients):
        raise FactorizedJointQUpdateError("online gradients are missing or non-finite")
    target_gradient_count = sum(p.grad is not None for p in target_network.parameters())
    if target_gradient_count:
        raise FactorizedJointQUpdateError("target network received gradients")
    pre_clip = _parameter_norm(gradients)
    returned_norm = torch.nn.utils.clip_grad_norm_(online_network.parameters(), max_norm=config.gradient_clip_norm)
    if not bool(torch.isfinite(returned_norm)):
        raise FactorizedJointQUpdateError("gradient clipping returned non-finite norm")
    post_clip = _parameter_norm(gradients)
    if post_clip > config.gradient_clip_norm + 1e-5:
        raise FactorizedJointQUpdateError("post-clip gradient norm exceeds contract")
    optimizer.step()
    parameters = list(online_network.parameters())
    if any(not bool(torch.isfinite(p).all()) for p in parameters):
        raise FactorizedJointQUpdateError("optimizer produced non-finite parameter")
    change = math.sqrt(sum(float(torch.sum((p.detach().to(torch.float64) - q.to(torch.float64)) ** 2).item()) for p, q in zip(parameters, before, strict=True)))
    if not math.isfinite(change) or change <= 0:
        raise FactorizedJointQUpdateError("optimizer update did not change online parameters")
    sync = update_index % config.target_sync_interval == 0
    if sync:
        hard_update_target_network(online_network, target_network)
    equal = _state_equal(online_network, target_network)
    if sync and not equal:
        raise FactorizedJointQUpdateError("scheduled target sync was not exact")
    if not sync and equal:
        raise FactorizedJointQUpdateError("target synchronized before scheduled update")
    if target_network.training or any(p.requires_grad for p in target_network.parameters()):
        raise FactorizedJointQUpdateError("target must remain eval and frozen")
    return OptimizerUpdateResult(
        update_index=update_index, loss=float(result.loss.detach().item()),
        predicted_joint_q=_stats(result.predicted_joint_q),
        next_max_joint_q=_stats(result.next_max_joint_q), td_target=_stats(result.td_target),
        td_error=_stats(result.td_error), team_reward=_stats(result.team_reward),
        done_fraction=float(result.done.to(torch.float32).mean().item()),
        gradient_tensor_count=len(gradients), pre_clip_gradient_norm=pre_clip,
        post_clip_gradient_norm=post_clip, online_parameter_norm=_parameter_norm(parameters),
        online_parameter_change_norm=change, target_gradient_tensor_count=target_gradient_count,
        target_sync_occurred=sync, online_target_equal_after_sync=equal,
        nan_inf_count=0, replay_sample_fingerprint=sample.fingerprint,
        replay_sample_indices=sample.indices,
    )


def validate_selected_matching_columns(snapshot: CandidateDecisionSnapshot, columns: torch.Tensor) -> dict[str, int]:
    k, r = snapshot.candidate_count, snapshot.robot_count
    real = columns < k
    clamped = columns.clamp(min=0, max=k - 1)
    feasible = snapshot.candidate_valid_mask.gather(2, clamped.unsqueeze(2)).squeeze(2)
    invalid = int((real & ~feasible).sum().item()) + int(((columns < 0) | (columns >= k + r)).sum().item())
    duplicate_columns = 0; duplicate_real = 0; wrong_idle = 0
    for batch in range(snapshot.batch_size):
        row = [int(x) for x in columns[batch].tolist()]
        duplicate_columns += len(row) - len(set(row))
        real_row = [x for x in row if x < k]
        duplicate_real += len(real_row) - len(set(real_row))
        wrong_idle += sum(x >= k and x != k + robot for robot, x in enumerate(row))
    return {
        "invalid_selected_edge_count": invalid,
        "duplicate_matching_column_count": duplicate_columns,
        "duplicate_real_action_count": duplicate_real,
        "wrong_private_idle_count": wrong_idle,
    }


def select_smoke_scenarios(split: Mapping[str, object]) -> dict[str, tuple[dict[str, object], ...]]:
    if split.get("split_id") != "POHANG-SPAWN-TRAIN-VAL-V2":
        raise FactorizedJointQSmokeConfigError("only POHANG-SPAWN-TRAIN-VAL-V2 is permitted")
    evidence: dict[str, Mapping[str, object]] = {}
    reused = split.get("reused_capture_manifest", {})
    if isinstance(reused, Mapping):
        for item in reused.get("captures", []):
            if isinstance(item, Mapping): evidence[str(item.get("scenario_id"))] = item
    for item in split.get("fresh_capture_manifest", []):
        if isinstance(item, Mapping): evidence[str(item.get("scenario_id"))] = item
    primary = split.get("primary_reset_fingerprints", {})
    def choose(key: str, stratum: str, count: int, prefix: str) -> list[dict[str, object]]:
        values = sorted(
            (dict(item) for item in split.get(key, []) if isinstance(item, Mapping) and item.get("stratum") == stratum),
            key=lambda item: str(item.get("scenario_id")),
        )[:count]
        if len(values) != count:
            raise FactorizedJointQSmokeConfigError(f"missing {key}/{stratum} smoke scenarios")
        output = []
        for index, item in enumerate(values):
            scenario_id = str(item["scenario_id"])
            expected = primary.get(scenario_id) if isinstance(primary, Mapping) else None
            if not isinstance(expected, str) or len(expected) != 64:
                raise FactorizedJointQSmokeConfigError(f"missing reset fingerprint for {scenario_id}")
            spawns = []
            for point in item["spawns"]:
                if isinstance(point, str):
                    spawns.append([float(x) for x in point.split()])
                else:
                    spawns.append([float(point[0]), float(point[1])])
            capture = evidence.get(scenario_id, {})
            output.append({
                "symbol": f"{prefix}{index}", "scenario_id": scenario_id,
                "scenario_sha256": item["scenario_sha256"], "split": item["split"],
                "stratum": stratum, "spawns": spawns,
                "expected_initial_decision_fingerprint": expected,
                "expected_field_fingerprints": dict(capture.get("field_fingerprints", {})) if isinstance(capture, Mapping) else {},
            })
        return output
    training = choose("training_scenarios", "compact", 2, "TC") + choose("training_scenarios", "medium", 2, "TM") + choose("training_scenarios", "dispersed", 2, "TD")
    validation = choose("validation_scenarios", "compact", 1, "VC") + choose("validation_scenarios", "medium", 1, "VM") + choose("validation_scenarios", "dispersed", 1, "VD")
    by_symbol = {item["symbol"]: item for item in training}
    schedule = tuple(dict(by_symbol[symbol]) for _ in range(3) for symbol in TRAINING_SYMBOLS)
    return {"training": tuple(training), "validation": tuple(validation), "schedule": schedule}


def _float_list(tensor: torch.Tensor) -> list[float]:
    return [float(x) for x in tensor.detach().cpu().flatten().tolist()]


def run_factorized_joint_q_smoke_episode(
    session_factory: Callable[[], object],
    online_network: FactorizedJointQNetwork,
    target_network: FactorizedJointQNetwork,
    optimizer: torch.optim.Optimizer,
    replay: FactorizedJointQReplayBuffer,
    exploration_generator: torch.Generator,
    replay_generator: torch.Generator,
    *,
    scenario: Mapping[str, object],
    cycle_index: int,
    episode_index: int,
    global_transition_offset: int,
    optimizer_update_offset: int,
    device: str | torch.device,
    config: FactorizedJointQSmokeConfig,
) -> EpisodeResult:
    transitions: list[Mapping[str, Any]] = []
    updates: list[OptimizerUpdateResult] = []
    team_return = 0.0; environment_done = False; reached_horizon = False
    with session_factory() as session:
        decision = session.current_decision
        observed = fingerprint_candidate_decision_snapshot(decision.snapshot)
        if observed != scenario["expected_initial_decision_fingerprint"]:
            raise FactorizedJointQSmokeError(f"initial fingerprint mismatch for {scenario['scenario_id']}")
        for step_index in range(config.collector_horizon):
            transition_index = global_transition_offset + len(transitions)
            epsilon = linear_epsilon_schedule(transition_index, config)
            with torch.no_grad():
                output = online_network(decision.snapshot)
            selection = select_joint_epsilon_greedy_action(
                online_network, decision.snapshot, epsilon=epsilon,
                generator=exploration_generator,
            )
            counts = validate_selected_matching_columns(decision.snapshot, selection.selected_matching_columns)
            if any(counts.values()):
                raise FactorizedJointQSmokeError(f"invalid matching selection: {counts}")
            decoded = DecodedExternalActions(selection.decoded_external_actions, selection.decoded_idle_mask)
            result = session.step(decision_id=decision.decision_id, decoded_actions=decoded)
            done = bool((result.terminated | result.truncated).item())
            reached_horizon = step_index == config.collector_horizon - 1 and not done
            replay.append(
                decision.snapshot, selection.selected_matching_columns, result.reward,
                result.next_decision.snapshot, result.terminated, result.truncated,
                scenario_id=str(scenario["scenario_id"]),
            )
            if len(replay) >= config.replay_warmup and optimizer_update_offset + len(updates) < config.maximum_updates:
                sample = replay.sample(batch_size=config.replay_batch_size, generator=replay_generator, device=device)
                updates.append(perform_factorized_joint_q_optimizer_update(
                    online_network, target_network, optimizer, sample,
                    update_index=optimizer_update_offset + len(updates) + 1,
                    config=config,
                ))
            candidate = selection.selected_matching_columns < config.candidate_count
            reward = _float_list(result.reward)
            team_reward = float(sum(reward)); team_return += team_reward
            transition = {
                "global_transition_index": transition_index,
                "cycle_index": cycle_index, "episode_index": episode_index,
                "scenario_id": scenario["scenario_id"], "scenario_sha256": scenario["scenario_sha256"],
                "stratum": scenario["stratum"], "step_index": step_index,
                "decision_id": decision.decision_id, "epsilon": epsilon,
                "exploration_selected": bool(selection.exploration_mask.item()),
                "selected_matching_columns": selection.selected_matching_columns.detach().cpu().tolist()[0],
                "decoded_external_actions": selection.decoded_external_actions.detach().cpu().tolist()[0],
                "decoded_idle_mask": selection.decoded_idle_mask.detach().cpu().tolist()[0],
                "candidate_valid_edge_count": int(decision.snapshot.candidate_valid_mask.sum().item()),
                "candidate_slot_count": int(decision.snapshot.candidate_slot_mask.sum().item()),
                "candidate_action_count": int(candidate.sum().item()),
                "private_idle_action_count": int((~candidate).sum().item()),
                "reward_per_robot": reward, "team_reward": team_reward,
                "coverage": _float_list(result.metrics.coverage),
                "delta_area": _float_list(result.metrics.delta_area),
                "distance_per_robot": _float_list(result.metrics.distance),
                "collision_mask": result.metrics.collided.detach().cpu().flatten().tolist(),
                "terminated": bool(result.terminated.item()), "truncated": bool(result.truncated.item()),
                "collector_horizon": reached_horizon, "auto_reset": bool(result.auto_reset_mask.item()),
                "replay_size_after_append": len(replay),
                "online_candidate_q": _stats(output.candidate_q), "online_idle_q": _stats(output.idle_q),
                **counts,
            }
            strict_json_dumps(transition)
            transitions.append(transition)
            if done:
                environment_done = True
                break
            decision = result.next_decision
    return EpisodeResult(tuple(transitions), tuple(updates), len(transitions), environment_done, reached_horizon, team_return)


def make_probe_snapshot(*, device: str | torch.device, seed: int = 2026072122) -> CandidateDecisionSnapshot:
    generator = torch.Generator(device="cpu").manual_seed(seed)
    def rand(shape: tuple[int, ...]) -> torch.Tensor:
        return torch.rand(shape, generator=generator, dtype=torch.float32).to(device)
    b, r, k = 2, 4, 32
    slot = torch.ones((b, k), dtype=torch.bool, device=device); slot[:, -1] = False
    valid = slot[:, None, :].expand(b, r, k).clone()
    robot_type = torch.zeros((b, r, 2), device=device); robot_type[..., 0] = 1
    robot_type[:, 1::2, 0] = 0; robot_type[:, 1::2, 1] = 1
    return CandidateDecisionSnapshot(
        pair_features=rand((b, r, k, 6)), candidate_features=rand((b, k, 4)),
        candidate_slot_mask=slot, candidate_valid_mask=valid,
        map_features=rand((b, 4, 128, 128)), scalars=rand((b, r, 3)),
        robot_type=robot_type, scan=rand((b, r, 16)),
    )


def build_checkpoint_probe(network: FactorizedJointQNetwork, *, seed: int = 2026072122) -> dict[str, object]:
    snapshot = make_probe_snapshot(device=next(network.parameters()).device, seed=seed)
    network.eval()
    with torch.no_grad():
        output = network(snapshot)
        selection = select_joint_epsilon_greedy_action(network, snapshot, epsilon=0.0, generator=None)
    return {
        "seed": seed,
        "input_fingerprint": fingerprint_candidate_decision_snapshot(snapshot),
        "candidate_q_sha256": tensor_sha256(output.candidate_q),
        "idle_q_sha256": tensor_sha256(output.idle_q),
        "selected_matching_columns": selection.selected_matching_columns.cpu().tolist(),
        "selected_joint_q": _float_list(selection.selected_joint_q),
    }


def save_factorized_joint_q_checkpoint(path: Path, payload: Mapping[str, object]) -> dict[str, object]:
    if not isinstance(path, Path) or path.exists():
        raise FactorizedJointQCheckpointError("checkpoint path must be a new pathlib.Path")
    required = {
        "schema_version", "task_id", "experiment_id", "model_id", "model_config",
        "learning_config", "smoke_trainer_config", "v2_split_provenance",
        "training_plan_sha256", "online_state_dict", "target_state_dict",
        "optimizer_state_dict", "environment_transition_count", "optimizer_update_count",
        "target_sync_count", "replay_metadata", "seed_roles", "scenario_schedule",
        "initial_online_parameter_fingerprint", "final_online_parameter_fingerprint",
        "target_parameter_fingerprint", "optimizer_state_fingerprint", "checkpoint_probe",
    }
    missing = sorted(required - set(payload))
    if missing or payload.get("schema_version") != CHECKPOINT_SCHEMA:
        raise FactorizedJointQCheckpointError(f"checkpoint payload contract mismatch; missing={missing}")
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    if temporary.exists():
        raise FactorizedJointQCheckpointError("checkpoint temporary path already exists")
    try:
        torch.save(dict(payload), temporary)
        os.replace(temporary, path)
    except Exception as exc:
        if temporary.exists(): temporary.unlink()
        raise FactorizedJointQCheckpointError(f"atomic checkpoint save failed: {exc}") from exc
    data = path.read_bytes()
    return {"path": path.as_posix(), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def load_factorized_joint_q_checkpoint(
    path: Path,
    online_network: FactorizedJointQNetwork,
    target_network: FactorizedJointQNetwork,
    optimizer: torch.optim.Optimizer,
    *,
    expected_model_config: Mapping[str, object],
    expected_learning_config: Mapping[str, object],
    expected_smoke_config: Mapping[str, object],
    expected_v2_file_sha256: str,
    expected_training_plan_sha256: str,
) -> CheckpointLoadResult:
    try:
        payload = torch.load(path, map_location=next(online_network.parameters()).device, weights_only=True)
    except Exception as exc:
        raise FactorizedJointQCheckpointError(f"checkpoint read failed: {exc}") from exc
    if not isinstance(payload, Mapping) or payload.get("schema_version") != CHECKPOINT_SCHEMA:
        raise FactorizedJointQCheckpointError("checkpoint schema mismatch")
    checks = (
        (payload.get("model_config"), dict(expected_model_config), "model config"),
        (payload.get("learning_config"), dict(expected_learning_config), "learning config"),
        (payload.get("smoke_trainer_config"), dict(expected_smoke_config), "smoke config"),
        (payload.get("training_plan_sha256"), expected_training_plan_sha256, "plan hash"),
    )
    for observed, expected, name in checks:
        if observed != expected: raise FactorizedJointQCheckpointError(f"{name} mismatch")
    provenance = payload.get("v2_split_provenance")
    if not isinstance(provenance, Mapping) or provenance.get("file_sha256") != expected_v2_file_sha256:
        raise FactorizedJointQCheckpointError("V2 split provenance mismatch")
    try:
        online_network.load_state_dict(payload["online_state_dict"], strict=True)
        target_network.load_state_dict(payload["target_state_dict"], strict=True)
        optimizer.load_state_dict(payload["optimizer_state_dict"])
    except Exception as exc:
        raise FactorizedJointQCheckpointError(f"strict state load failed: {exc}") from exc
    target_network.eval(); target_network.requires_grad_(False)
    online_fp = fingerprint_model_state(online_network)
    target_fp = fingerprint_model_state(target_network)
    optimizer_fp = fingerprint_optimizer_state(optimizer)
    if online_fp != payload.get("final_online_parameter_fingerprint") or target_fp != payload.get("target_parameter_fingerprint") or optimizer_fp != payload.get("optimizer_state_fingerprint"):
        raise FactorizedJointQCheckpointError("loaded state fingerprint mismatch")
    online_ptrs = {p.untyped_storage().data_ptr() for p in online_network.parameters()}
    if any(p.untyped_storage().data_ptr() in online_ptrs for p in target_network.parameters()):
        raise FactorizedJointQCheckpointError("loaded target shares parameter storage")
    return CheckpointLoadResult(payload, online_fp, target_fp, optimizer_fp)


def config_as_dict(config: FactorizedJointQSmokeConfig) -> dict[str, object]:
    value = asdict(config)
    value["adam_betas"] = list(config.adam_betas)
    return value


__all__ = [
    "CHECKPOINT_SCHEMA", "EpisodeResult", "FactorizedJointQCheckpointError",
    "FactorizedJointQReplayBuffer", "FactorizedJointQReplayError",
    "FactorizedJointQSmokeArtifactError", "FactorizedJointQSmokeConfig",
    "FactorizedJointQSmokeConfigError", "FactorizedJointQSmokeError",
    "FactorizedJointQUpdateError", "OptimizerUpdateResult", "ReplaySample",
    "TRAINING_SYMBOLS", "VALIDATION_SYMBOLS", "build_checkpoint_probe",
    "config_as_dict", "fingerprint_candidate_decision_snapshot",
    "fingerprint_model_state", "fingerprint_optimizer_state",
    "linear_epsilon_schedule", "load_factorized_joint_q_checkpoint",
    "make_probe_snapshot", "move_candidate_decision_snapshot",
    "perform_factorized_joint_q_optimizer_update",
    "run_factorized_joint_q_smoke_episode", "save_factorized_joint_q_checkpoint",
    "select_smoke_scenarios", "stack_candidate_decision_snapshots",
    "strict_json_dumps", "tensor_sha256", "validate_selected_matching_columns",
]
