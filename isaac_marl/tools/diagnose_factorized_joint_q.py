"""Deterministic synthetic diagnostic for TASK-017 joint-Q primitives."""

from __future__ import annotations

import importlib.util
import json
import math
import os
from pathlib import Path
import platform
import sys
import time
from types import ModuleType

import torch


PROJECT = Path(__file__).resolve().parents[1] / "isaac_marl"
ROOT = "task017_diagnostic"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_namespace(ROOT, PROJECT)
_namespace(f"{ROOT}.goal_assignment", PROJECT / "goal_assignment")
_namespace(f"{ROOT}.integrations", PROJECT / "integrations")
_namespace(f"{ROOT}.integrations.rrt_marl_vendor", PROJECT / "integrations" / "rrt_marl_vendor")
_namespace(f"{ROOT}.learning", PROJECT / "learning")
_load(f"{ROOT}.goal_assignment.exact_matching", PROJECT / "goal_assignment" / "exact_matching.py")
M = _load(f"{ROOT}.goal_assignment.matching_problem", PROJECT / "goal_assignment" / "matching_problem.py")
S = _load(f"{ROOT}.integrations.rrt_marl_vendor.observation_snapshot", PROJECT / "integrations" / "rrt_marl_vendor" / "observation_snapshot.py")
F = _load(f"{ROOT}.learning.factorized_joint_q", PROJECT / "learning" / "factorized_joint_q.py")
J = _load(f"{ROOT}.learning.joint_q_learning", PROJECT / "learning" / "joint_q_learning.py")


def _sync(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def _timed(device: torch.device, function):
    _sync(device)
    started = time.perf_counter()
    value = function()
    _sync(device)
    return value, (time.perf_counter() - started) * 1000.0


def _snapshot(batch: int, device: torch.device) -> object:
    generator = torch.Generator(device=device).manual_seed(2026071700 + batch)
    def rand(shape: tuple[int, ...]) -> torch.Tensor:
        return torch.rand(shape, generator=generator, device=device)
    robots, candidates = 4, 32
    slot = torch.ones((batch, candidates), dtype=torch.bool, device=device)
    slot[:, -2:] = False
    valid = (
        torch.rand((batch, robots, candidates), generator=generator, device=device)
        > 0.25
    ) & slot[:, None, :]
    valid[0, 0] = False
    robot_type = torch.zeros((batch, robots, 2), device=device)
    robot_type[:, :2, 0] = 1
    robot_type[:, 2:, 1] = 1
    return S.CandidateDecisionSnapshot(
        pair_features=rand((batch, robots, candidates, 6)),
        candidate_features=rand((batch, candidates, 4)),
        candidate_slot_mask=slot,
        candidate_valid_mask=valid,
        map_features=rand((batch, 4, 128, 128)),
        scalars=rand((batch, robots, 3)),
        robot_type=robot_type,
        scan=rand((batch, robots, 16)),
    )


def _stats(value: torch.Tensor) -> dict[str, float]:
    detached = value.detach()
    return {
        "max": float(detached.max().cpu()),
        "mean": float(detached.mean().cpu()),
        "min": float(detached.min().cpu()),
        "std": float(detached.std(unbiased=False).cpu()),
    }


def _selection_counts(selection: object, snapshot: object, output: object) -> dict[str, int]:
    problem = M.assemble_matching_problem(
        output.candidate_q, output.idle_q, snapshot.candidate_valid_mask
    )
    columns = selection.selected_matching_columns
    selected_valid = problem.valid_mask.gather(2, columns.unsqueeze(2)).squeeze(2)
    sorted_columns = columns.sort(dim=1).values
    duplicate_columns = (sorted_columns[:, 1:] == sorted_columns[:, :-1]).sum()
    private = columns >= snapshot.candidate_count
    robot_ids = torch.arange(snapshot.robot_count, device=snapshot.device)[None, :]
    wrong_private = (private & (columns != snapshot.candidate_count + robot_ids)).sum()
    actions = selection.decoded_external_actions
    real = ~selection.decoded_idle_mask
    upper = torch.triu(
        torch.ones((snapshot.robot_count, snapshot.robot_count), dtype=torch.bool, device=snapshot.device),
        diagonal=1,
    )
    duplicate_real = (
        (actions[:, :, None] == actions[:, None, :])
        & real[:, :, None]
        & real[:, None, :]
        & upper
    ).sum()
    gathered = J.gather_executed_joint_q(output, snapshot, columns)
    mismatch = ~torch.isclose(gathered, selection.selected_joint_q, rtol=1e-6, atol=1e-6)
    return {
        "duplicate_matching_column_count": int(duplicate_columns.cpu()),
        "duplicate_real_action_count": int(duplicate_real.cpu()),
        "invalid_selected_edge_count": int((~selected_valid).sum().cpu()),
        "selected_q_mismatch_count": int(mismatch.sum().cpu()),
        "wrong_private_idle_count": int(wrong_private.cpu()),
    }


def _run_device(device: torch.device, batch: int) -> dict[str, object]:
    torch.manual_seed(20260717)
    if device.type == "cuda":
        torch.cuda.manual_seed_all(20260717)
    snapshot = _snapshot(batch, device)
    online = F.FactorizedJointQNetwork().to(device)
    target = J.create_frozen_target_network(online)
    parameter_count = sum(parameter.numel() for parameter in online.parameters())

    with torch.no_grad():
        output, forward_ms = _timed(device, lambda: online(snapshot))
        robot_permutation = torch.tensor([2, 0, 3, 1], device=device)
        robot_snapshot = S.CandidateDecisionSnapshot(
            pair_features=snapshot.pair_features[:, robot_permutation],
            candidate_features=snapshot.candidate_features,
            candidate_slot_mask=snapshot.candidate_slot_mask,
            candidate_valid_mask=snapshot.candidate_valid_mask[:, robot_permutation],
            map_features=snapshot.map_features,
            scalars=snapshot.scalars[:, robot_permutation],
            robot_type=snapshot.robot_type[:, robot_permutation],
            scan=snapshot.scan[:, robot_permutation],
        )
        robot_output = online(robot_snapshot)
        robot_error = torch.cat(
            (
                (robot_output.candidate_q - output.candidate_q[:, robot_permutation]).abs().reshape(-1),
                (robot_output.idle_q - output.idle_q[:, robot_permutation]).abs().reshape(-1),
            )
        )
        candidate_permutation = torch.randperm(32, generator=torch.Generator(device=device).manual_seed(70), device=device)
        candidate_snapshot = S.CandidateDecisionSnapshot(
            pair_features=snapshot.pair_features[:, :, candidate_permutation],
            candidate_features=snapshot.candidate_features[:, candidate_permutation],
            candidate_slot_mask=snapshot.candidate_slot_mask[:, candidate_permutation],
            candidate_valid_mask=snapshot.candidate_valid_mask[:, :, candidate_permutation],
            map_features=snapshot.map_features,
            scalars=snapshot.scalars,
            robot_type=snapshot.robot_type,
            scan=snapshot.scan,
        )
        candidate_output = online(candidate_snapshot)
        candidate_error = torch.cat(
            (
                (candidate_output.candidate_q - output.candidate_q[:, :, candidate_permutation]).abs().reshape(-1),
                (candidate_output.idle_q - output.idle_q).abs().reshape(-1),
            )
        )
    greedy, greedy_ms = _timed(
        device,
        lambda: J.select_joint_epsilon_greedy_action(
            online, snapshot, epsilon=0.0, generator=torch.Generator(device=device).manual_seed(81)
        ),
    )
    random_selection, random_ms = _timed(
        device,
        lambda: J.select_joint_epsilon_greedy_action(
            online, snapshot, epsilon=1.0, generator=torch.Generator(device=device).manual_seed(82)
        ),
    )
    selection_counts = _selection_counts(random_selection, snapshot, output)

    reward = torch.linspace(-1, 1, batch * 4, device=device).reshape(batch, 4)
    terminated = torch.zeros((batch,), dtype=torch.bool, device=device)
    truncated = torch.zeros((batch,), dtype=torch.bool, device=device)
    terminated[::11] = True
    truncated[5::13] = True
    batch_data = J.build_factorized_joint_q_transition_batch(
        snapshot,
        greedy.selected_matching_columns,
        reward,
        S.CandidateDecisionSnapshot(
            **{
                name: getattr(snapshot, name).clone()
                for name in S.CandidateDecisionSnapshot.__dataclass_fields__
            }
        ),
        terminated,
        truncated,
    )
    td_result, td_ms = _timed(
        device,
        lambda: J.compute_factorized_joint_td_loss(
            online,
            target,
            batch_data,
            config=J.FactorizedJointQLearningConfig(),
        ),
    )
    _, backward_ms = _timed(device, lambda: td_result.loss.backward())
    gradient_squares = torch.zeros((), device=device)
    gradient_nan_inf = 0
    for parameter in online.parameters():
        if parameter.grad is not None:
            gradient_squares = gradient_squares + parameter.grad.square().sum()
            gradient_nan_inf += int((~torch.isfinite(parameter.grad)).sum().cpu())
    module_gradients = {}
    for name in (
        "robot_encoder",
        "candidate_encoder",
        "pair_encoder",
        "map_encoder",
        "global_context_encoder",
        "pair_fusion",
        "candidate_head",
        "idle_head",
    ):
        module_gradients[name] = any(
            parameter.grad is not None
            and bool(torch.isfinite(parameter.grad).all())
            and bool((parameter.grad != 0).any())
            for parameter in getattr(online, name).parameters()
        )
    tracked = (
        output.candidate_q,
        output.idle_q,
        td_result.predicted_joint_q,
        td_result.next_max_joint_q,
        td_result.td_target,
        td_result.td_error,
        td_result.loss.reshape(1),
    )
    nan_inf_count = sum(int((~torch.isfinite(value)).sum().cpu()) for value in tracked) + gradient_nan_inf
    return {
        "backward_latency_ms": backward_ms,
        "batch_size": batch,
        "candidate_output_stats": _stats(output.candidate_q),
        "candidate_permutation_max_error": float(candidate_error.max().cpu()),
        "candidate_permutation_mismatch_count": int((candidate_error > 1e-6).sum().cpu()),
        "device": str(device),
        "forward_latency_ms": forward_ms,
        "global_online_gradient_norm": float(torch.sqrt(gradient_squares).cpu()),
        "greedy_random_action_disagreement_fraction": float(
            (greedy.selected_matching_columns != random_selection.selected_matching_columns).any(dim=1).float().mean().cpu()
        ),
        "greedy_selection_latency_ms": greedy_ms,
        "idle_output_stats": _stats(output.idle_q),
        "loss": float(td_result.loss.detach().cpu()),
        "module_gradient_presence": module_gradients,
        "nan_inf_count": nan_inf_count,
        "parameter_count": parameter_count,
        "predicted_joint_q_stats": _stats(td_result.predicted_joint_q),
        "random_selection_latency_ms": random_ms,
        "robot_count": 4,
        "robot_permutation_max_error": float(robot_error.max().cpu()),
        "robot_permutation_mismatch_count": int((robot_error > 1e-6).sum().cpu()),
        **selection_counts,
        "target_gradient_tensor_count": sum(parameter.grad is not None for parameter in target.parameters()),
        "target_max_q_stats": _stats(td_result.next_max_joint_q),
        "td_error_stats": _stats(td_result.td_error),
        "td_forward_latency_ms": td_ms,
        "td_target_stats": _stats(td_result.td_target),
        "candidate_count": 32,
    }


def main() -> None:
    devices = [_run_device(torch.device("cpu"), 32)]
    if torch.cuda.is_available():
        devices.append(_run_device(torch.device("cuda:0"), 256))
    result = {
        "cuda_available": torch.cuda.is_available(),
        "cuda_device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "devices": devices,
        "mkl_num_threads": os.environ.get("MKL_NUM_THREADS"),
        "omp_num_threads": os.environ.get("OMP_NUM_THREADS"),
        "python_version": platform.python_version(),
        "pytorch_version": torch.__version__,
        "torch_num_interop_threads": torch.get_num_interop_threads(),
        "torch_num_threads": torch.get_num_threads(),
    }
    if any(not math.isfinite(device["loss"]) or device["nan_inf_count"] != 0 for device in devices):
        raise RuntimeError("synthetic joint-Q diagnostic failed finite-value checks")
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
