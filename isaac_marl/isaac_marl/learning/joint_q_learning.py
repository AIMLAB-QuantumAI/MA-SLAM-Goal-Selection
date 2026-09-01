"""Matching-constrained replay, action selection, and DQN/Double-DQN TD primitives."""

from __future__ import annotations

import copy
from dataclasses import dataclass
import math

import torch
from torch import nn

from ..goal_assignment.exact_matching import solve_exact_max_weight_matching
from ..goal_assignment.matching_problem import (
    assemble_matching_problem,
    decode_matching_columns,
)
from ..integrations.rrt_marl_vendor.observation_snapshot import (
    CandidateDecisionSnapshot,
)
from .factorized_joint_q import (
    FactorizedJointQNetwork,
    FactorizedJointQOutput,
    _validate_snapshot_contract,
)


class FactorizedJointQLearningError(Exception):
    """Base class for public joint-Q learning primitive failures."""


class FactorizedJointQLearningConfigError(FactorizedJointQLearningError):
    """Raised when the Bellman configuration is invalid."""


class FactorizedJointQReplayError(FactorizedJointQLearningError):
    """Raised when a replay transition violates its contract."""


class FactorizedJointQActionError(FactorizedJointQLearningError):
    """Raised when matching-constrained selection or gather is invalid."""


class FactorizedJointQTargetError(FactorizedJointQLearningError):
    """Raised when target-network state is incompatible."""


@dataclass(frozen=True)
class FactorizedJointQLearningConfig:
    """Canonical scalar configuration for the matching-constrained TD objective."""

    gamma: float = 0.99
    target_estimator: str = "dqn"

    def __post_init__(self) -> None:
        value = self.gamma
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise FactorizedJointQLearningConfigError(
                f"gamma must be a finite number in [0, 1]; got {value!r}"
            )
        if not math.isfinite(float(value)) or not 0 <= float(value) <= 1:
            raise FactorizedJointQLearningConfigError(
                f"gamma must be a finite number in [0, 1]; got {value!r}"
            )
        if self.target_estimator not in {"dqn", "double_dqn"}:
            raise FactorizedJointQLearningConfigError(
                "target_estimator must be 'dqn' or 'double_dqn'; "
                f"got {self.target_estimator!r}"
            )


@dataclass(frozen=True)
class FactorizedJointQTransitionBatch:
    """Storage-isolated replay batch retaining private matching columns."""

    state: CandidateDecisionSnapshot
    selected_matching_columns: torch.Tensor
    reward_per_robot: torch.Tensor
    next_state: CandidateDecisionSnapshot
    terminated: torch.Tensor
    truncated: torch.Tensor

    @property
    def team_reward(self) -> torch.Tensor:
        return self.reward_per_robot.sum(dim=1)

    @property
    def done(self) -> torch.Tensor:
        return self.terminated | self.truncated

    @property
    def batch_size(self) -> int:
        return self.state.batch_size

    @property
    def robot_count(self) -> int:
        return self.state.robot_count

    @property
    def candidate_count(self) -> int:
        return self.state.candidate_count

    @property
    def device(self) -> torch.device:
        return self.state.device

    @property
    def dtype(self) -> torch.dtype:
        return self.state.dtype


@dataclass(frozen=True)
class JointEpsilonGreedySelection:
    """One joint-feasible matching selection and its decoded action contract."""

    selected_matching_columns: torch.Tensor
    decoded_external_actions: torch.Tensor
    decoded_idle_mask: torch.Tensor
    exploration_mask: torch.Tensor
    greedy_matching_columns: torch.Tensor
    random_matching_columns: torch.Tensor
    selected_joint_q: torch.Tensor


@dataclass(frozen=True)
class FactorizedJointTDResult:
    """All scalar/vector diagnostics for the configured Bellman objective."""

    loss: torch.Tensor
    predicted_joint_q: torch.Tensor
    td_target: torch.Tensor
    td_error: torch.Tensor
    team_reward: torch.Tensor
    done: torch.Tensor
    next_max_joint_q: torch.Tensor
    next_selected_matching_columns: torch.Tensor
    next_selector_joint_q: torch.Tensor
    target_estimator: str


def _snapshot_fields(snapshot: CandidateDecisionSnapshot) -> tuple[torch.Tensor, ...]:
    return (
        snapshot.pair_features,
        snapshot.candidate_features,
        snapshot.candidate_slot_mask,
        snapshot.candidate_valid_mask,
        snapshot.map_features,
        snapshot.scalars,
        snapshot.robot_type,
        snapshot.scan,
    )


def _clone_detached_snapshot(
    snapshot: CandidateDecisionSnapshot,
) -> CandidateDecisionSnapshot:
    return CandidateDecisionSnapshot(
        pair_features=snapshot.pair_features.detach().clone(),
        candidate_features=snapshot.candidate_features.detach().clone(),
        candidate_slot_mask=snapshot.candidate_slot_mask.detach().clone(),
        candidate_valid_mask=snapshot.candidate_valid_mask.detach().clone(),
        map_features=snapshot.map_features.detach().clone(),
        scalars=snapshot.scalars.detach().clone(),
        robot_type=snapshot.robot_type.detach().clone(),
        scan=snapshot.scan.detach().clone(),
    )


def _require_output(
    output: FactorizedJointQOutput,
    snapshot: CandidateDecisionSnapshot,
) -> None:
    if not isinstance(output, FactorizedJointQOutput):
        raise FactorizedJointQActionError(
            "network output must be FactorizedJointQOutput; "
            f"got {type(output).__name__}"
        )
    expected_candidate = (
        snapshot.batch_size,
        snapshot.robot_count,
        snapshot.candidate_count,
    )
    expected_idle = (snapshot.batch_size, snapshot.robot_count)
    if tuple(output.candidate_q.shape) != expected_candidate:
        raise FactorizedJointQActionError(
            f"candidate_q shape must be {expected_candidate}; "
            f"got {tuple(output.candidate_q.shape)}"
        )
    if tuple(output.idle_q.shape) != expected_idle:
        raise FactorizedJointQActionError(
            f"idle_q shape must be {expected_idle}; got {tuple(output.idle_q.shape)}"
        )
    for name, tensor in (
        ("candidate_q", output.candidate_q),
        ("idle_q", output.idle_q),
    ):
        if tensor.dtype != snapshot.dtype or tensor.device != snapshot.device:
            raise FactorizedJointQActionError(
                f"{name} must match snapshot dtype/device "
                f"{snapshot.dtype}/{snapshot.device}; got {tensor.dtype}/{tensor.device}"
            )
        if not bool(torch.isfinite(tensor).all()):
            raise FactorizedJointQActionError(f"{name} must contain only finite values")


def _validate_matching_columns(
    snapshot: CandidateDecisionSnapshot,
    selected_matching_columns: torch.Tensor,
) -> None:
    if not isinstance(selected_matching_columns, torch.Tensor):
        raise FactorizedJointQReplayError(
            "selected_matching_columns must be a torch.Tensor"
        )
    zeros_candidate = torch.zeros(
        (
            snapshot.batch_size,
            snapshot.robot_count,
            snapshot.candidate_count,
        ),
        dtype=snapshot.dtype,
        device=snapshot.device,
    )
    zeros_idle = torch.zeros(
        (snapshot.batch_size, snapshot.robot_count),
        dtype=snapshot.dtype,
        device=snapshot.device,
    )
    try:
        problem = assemble_matching_problem(
            zeros_candidate,
            zeros_idle,
            snapshot.candidate_valid_mask,
        )
        decode_matching_columns(problem, selected_matching_columns)
    except Exception as exc:
        raise FactorizedJointQReplayError(
            f"selected matching columns violate the matching contract: {exc}"
        ) from exc


def build_factorized_joint_q_transition_batch(
    state: CandidateDecisionSnapshot,
    selected_matching_columns: torch.Tensor,
    reward_per_robot: torch.Tensor,
    next_state: CandidateDecisionSnapshot,
    terminated: torch.Tensor,
    truncated: torch.Tensor,
) -> FactorizedJointQTransitionBatch:
    """Validate, clone, and detach one replay transition batch."""

    current = _validate_snapshot_contract(state)
    following = _validate_snapshot_contract(next_state)
    if current != following:
        raise FactorizedJointQReplayError(
            "current and next snapshots must have identical B/R/K/dtype/device contracts"
        )
    batch_size, robot_count, _, dtype, device = current
    transition_tensors = {
        "selected_matching_columns": selected_matching_columns,
        "reward_per_robot": reward_per_robot,
        "terminated": terminated,
        "truncated": truncated,
    }
    for name, tensor in transition_tensors.items():
        if not isinstance(tensor, torch.Tensor):
            raise FactorizedJointQReplayError(
                f"{name} must be a torch.Tensor; got {type(tensor).__name__}"
            )
    if tuple(selected_matching_columns.shape) != (batch_size, robot_count):
        raise FactorizedJointQReplayError(
            f"selected_matching_columns shape must be {(batch_size, robot_count)}; "
            f"got {tuple(selected_matching_columns.shape)}"
        )
    if selected_matching_columns.dtype != torch.int64:
        raise FactorizedJointQReplayError(
            "selected_matching_columns dtype must be torch.int64; "
            f"got {selected_matching_columns.dtype}"
        )
    if tuple(reward_per_robot.shape) != (batch_size, robot_count):
        raise FactorizedJointQReplayError(
            f"reward_per_robot shape must be {(batch_size, robot_count)}; "
            f"got {tuple(reward_per_robot.shape)}"
        )
    if reward_per_robot.dtype != dtype:
        raise FactorizedJointQReplayError(
            f"reward_per_robot dtype must be {dtype}; got {reward_per_robot.dtype}"
        )
    for name, tensor in (("terminated", terminated), ("truncated", truncated)):
        if tuple(tensor.shape) != (batch_size,) or tensor.dtype != torch.bool:
            raise FactorizedJointQReplayError(
                f"{name} must have shape {(batch_size,)} and dtype torch.bool; "
                f"got {tuple(tensor.shape)} and {tensor.dtype}"
            )
    for name, tensor in transition_tensors.items():
        if tensor.device != device:
            raise FactorizedJointQReplayError(
                f"{name} device must be {device}; got {tensor.device}"
            )
    if not bool(torch.isfinite(reward_per_robot).all()):
        indices = torch.nonzero(~torch.isfinite(reward_per_robot), as_tuple=False)[
            :8
        ].cpu().tolist()
        raise FactorizedJointQReplayError(
            f"reward_per_robot contains non-finite values at indices {indices}"
        )
    _validate_matching_columns(state, selected_matching_columns)
    return FactorizedJointQTransitionBatch(
        state=_clone_detached_snapshot(state),
        selected_matching_columns=selected_matching_columns.detach().clone(),
        reward_per_robot=reward_per_robot.detach().clone(),
        next_state=_clone_detached_snapshot(next_state),
        terminated=terminated.detach().clone(),
        truncated=truncated.detach().clone(),
    )


def _validate_replay_batch(batch: FactorizedJointQTransitionBatch) -> None:
    if not isinstance(batch, FactorizedJointQTransitionBatch):
        raise FactorizedJointQReplayError(
            "batch must be a FactorizedJointQTransitionBatch"
        )
    current = _validate_snapshot_contract(batch.state)
    following = _validate_snapshot_contract(batch.next_state)
    if current != following:
        raise FactorizedJointQReplayError(
            "current and next snapshots must have identical B/R/K/dtype/device contracts"
        )
    tensors = _snapshot_fields(batch.state) + _snapshot_fields(batch.next_state) + (
        batch.selected_matching_columns,
        batch.reward_per_robot,
        batch.terminated,
        batch.truncated,
    )
    if any(tensor.requires_grad or tensor.grad_fn is not None for tensor in tensors):
        raise FactorizedJointQReplayError(
            "all replay tensors must be detached and require no gradients"
        )
    if tuple(batch.reward_per_robot.shape) != (batch.batch_size, batch.robot_count):
        raise FactorizedJointQReplayError("reward_per_robot has an invalid shape")
    if batch.reward_per_robot.dtype != batch.dtype or batch.reward_per_robot.device != batch.device:
        raise FactorizedJointQReplayError("reward_per_robot dtype/device is invalid")
    if not bool(torch.isfinite(batch.reward_per_robot).all()):
        raise FactorizedJointQReplayError("reward_per_robot must contain finite values")
    for name, tensor in (("terminated", batch.terminated), ("truncated", batch.truncated)):
        if tuple(tensor.shape) != (batch.batch_size,) or tensor.dtype != torch.bool:
            raise FactorizedJointQReplayError(f"{name} contract is invalid")
        if tensor.device != batch.device:
            raise FactorizedJointQReplayError(f"{name} device is invalid")
    _validate_matching_columns(batch.state, batch.selected_matching_columns)


def gather_executed_joint_q(
    output: FactorizedJointQOutput,
    snapshot: CandidateDecisionSnapshot,
    selected_matching_columns: torch.Tensor,
) -> torch.Tensor:
    """Gather and sum the replay-selected assembled unary utilities."""

    _validate_snapshot_contract(snapshot)
    _require_output(output, snapshot)
    try:
        problem = assemble_matching_problem(
            output.candidate_q,
            output.idle_q,
            snapshot.candidate_valid_mask,
        )
        decode_matching_columns(problem, selected_matching_columns)
    except Exception as exc:
        raise FactorizedJointQActionError(
            f"cannot gather selected matching columns: {exc}"
        ) from exc
    return problem.utilities.gather(
        2, selected_matching_columns.unsqueeze(2)
    ).squeeze(2).sum(dim=1)


def select_joint_epsilon_greedy_action(
    network: nn.Module,
    snapshot: CandidateDecisionSnapshot,
    *,
    epsilon: float,
    generator: torch.Generator | None = None,
) -> JointEpsilonGreedySelection:
    """Select one feasible joint matching using per-batch-item exploration."""

    if not isinstance(network, nn.Module):
        raise FactorizedJointQActionError("network must be a torch.nn.Module")
    _validate_snapshot_contract(snapshot)
    if isinstance(epsilon, bool) or not isinstance(epsilon, (int, float)):
        raise FactorizedJointQActionError(
            f"epsilon must be a finite number in [0, 1]; got {epsilon!r}"
        )
    if not math.isfinite(float(epsilon)) or not 0 <= float(epsilon) <= 1:
        raise FactorizedJointQActionError(
            f"epsilon must be a finite number in [0, 1]; got {epsilon!r}"
        )
    if generator is not None and not isinstance(generator, torch.Generator):
        raise FactorizedJointQActionError("generator must be torch.Generator or None")
    with torch.no_grad():
        output = network(snapshot)
        _require_output(output, snapshot)
        problem = assemble_matching_problem(
            output.candidate_q,
            output.idle_q,
            snapshot.candidate_valid_mask,
        )
        greedy = solve_exact_max_weight_matching(problem.utilities, problem.valid_mask)
        try:
            random_utilities = torch.rand(
                problem.utilities.shape,
                dtype=problem.utilities.dtype,
                device=problem.utilities.device,
                generator=generator,
            )
            exploration_mask = torch.rand(
                (snapshot.batch_size,),
                device=snapshot.device,
                generator=generator,
            ) < float(epsilon)
        except RuntimeError as exc:
            raise FactorizedJointQActionError(
                "generator must be compatible with the snapshot device"
            ) from exc
        random_result = solve_exact_max_weight_matching(
            random_utilities, problem.valid_mask
        )
        selected = torch.where(
            exploration_mask[:, None],
            random_result.selected_columns,
            greedy.selected_columns,
        )
        decoded = decode_matching_columns(problem, selected)
        selected_joint_q = gather_executed_joint_q(output, snapshot, selected)
    return JointEpsilonGreedySelection(
        selected_matching_columns=selected,
        decoded_external_actions=decoded.actions,
        decoded_idle_mask=decoded.idle_mask,
        exploration_mask=exploration_mask,
        greedy_matching_columns=greedy.selected_columns,
        random_matching_columns=random_result.selected_columns,
        selected_joint_q=selected_joint_q,
    )


def compute_factorized_joint_td_loss(
    online_network: nn.Module,
    target_network: nn.Module,
    batch: FactorizedJointQTransitionBatch,
    *,
    config: FactorizedJointQLearningConfig,
) -> FactorizedJointTDResult:
    """Compute exact-matching DQN or Double-DQN squared TD loss.

    ``dqn`` selects and evaluates the next matching with the target network.  ``double_dqn``
    selects the exact next matching with the online network and evaluates those fixed matching
    columns with the target network.  In both modes the target path is gradient-free.
    """

    if not isinstance(online_network, nn.Module) or not isinstance(target_network, nn.Module):
        raise FactorizedJointQLearningError(
            "online_network and target_network must be torch.nn.Module instances"
        )
    if not isinstance(config, FactorizedJointQLearningConfig):
        raise FactorizedJointQLearningConfigError(
            "config must be a FactorizedJointQLearningConfig"
        )
    _validate_replay_batch(batch)
    current_output = online_network(batch.state)
    predicted_joint_q = gather_executed_joint_q(
        current_output,
        batch.state,
        batch.selected_matching_columns,
    )
    with torch.no_grad():
        if config.target_estimator == "double_dqn":
            selector_output = online_network(batch.next_state)
        else:
            selector_output = target_network(batch.next_state)
        _require_output(selector_output, batch.next_state)
        selector_problem = assemble_matching_problem(
            selector_output.candidate_q,
            selector_output.idle_q,
            batch.next_state.candidate_valid_mask,
        )
        next_matching = solve_exact_max_weight_matching(
            selector_problem.utilities,
            selector_problem.valid_mask,
        )
        next_selector_joint_q = next_matching.total_utility
        if config.target_estimator == "double_dqn":
            evaluator_output = target_network(batch.next_state)
            next_max_joint_q = gather_executed_joint_q(
                evaluator_output,
                batch.next_state,
                next_matching.selected_columns,
            )
        else:
            next_max_joint_q = next_selector_joint_q
        team_reward = batch.team_reward
        done = batch.done
        bootstrap = (~done).to(dtype=batch.dtype) * next_max_joint_q
        td_target = team_reward + float(config.gamma) * bootstrap
    td_error = predicted_joint_q - td_target
    loss = torch.mean(td_error ** 2)
    return FactorizedJointTDResult(
        loss=loss,
        predicted_joint_q=predicted_joint_q,
        td_target=td_target,
        td_error=td_error,
        team_reward=team_reward,
        done=done,
        next_max_joint_q=next_max_joint_q,
        next_selected_matching_columns=next_matching.selected_columns,
        next_selector_joint_q=next_selector_joint_q,
        target_estimator=config.target_estimator,
    )


def create_frozen_target_network(
    online_network: FactorizedJointQNetwork,
) -> FactorizedJointQNetwork:
    """Create an independent, exactly equal, inference-only target network."""

    if not isinstance(online_network, FactorizedJointQNetwork):
        raise FactorizedJointQTargetError(
            "online_network must be FactorizedJointQNetwork"
        )
    target = copy.deepcopy(online_network)
    target.eval()
    target.requires_grad_(False)
    for online_parameter, target_parameter in zip(
        online_network.parameters(), target.parameters(), strict=True
    ):
        if online_parameter.untyped_storage().data_ptr() == target_parameter.untyped_storage().data_ptr():
            raise FactorizedJointQTargetError("target parameters share storage with online parameters")
    return target


def hard_update_target_network(
    online_network: FactorizedJointQNetwork,
    target_network: FactorizedJointQNetwork,
) -> None:
    """Copy a compatible online state into the independent frozen target."""

    if not isinstance(online_network, FactorizedJointQNetwork) or not isinstance(
        target_network, FactorizedJointQNetwork
    ):
        raise FactorizedJointQTargetError(
            "both networks must be FactorizedJointQNetwork instances"
        )
    if online_network.config != target_network.config:
        raise FactorizedJointQTargetError("network configurations are incompatible")
    online_state = online_network.state_dict()
    target_state = target_network.state_dict()
    if tuple(online_state) != tuple(target_state):
        raise FactorizedJointQTargetError("network state keys are incompatible")
    for key in online_state:
        if tuple(online_state[key].shape) != tuple(target_state[key].shape):
            raise FactorizedJointQTargetError(
                f"network state shape is incompatible for {key}"
            )
    try:
        target_network.load_state_dict(online_state, strict=True)
    except Exception as exc:
        raise FactorizedJointQTargetError("target state copy failed") from exc
    target_network.eval()
    target_network.requires_grad_(False)


__all__ = [
    "FactorizedJointQActionError",
    "FactorizedJointQLearningConfig",
    "FactorizedJointQLearningConfigError",
    "FactorizedJointQLearningError",
    "FactorizedJointQReplayError",
    "FactorizedJointQTargetError",
    "FactorizedJointQTransitionBatch",
    "FactorizedJointTDResult",
    "JointEpsilonGreedySelection",
    "build_factorized_joint_q_transition_batch",
    "compute_factorized_joint_td_loss",
    "create_frozen_target_network",
    "gather_executed_joint_q",
    "hard_update_target_network",
    "select_joint_epsilon_greedy_action",
]
