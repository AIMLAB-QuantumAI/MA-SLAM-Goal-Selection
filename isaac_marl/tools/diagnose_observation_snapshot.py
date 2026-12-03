"""Bounded synthetic diagnostic for the TASK-006 observation snapshot."""

import importlib.util
import json
import os
from pathlib import Path
import platform
import sys
import time

import torch


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "isaac_marl"
    / "integrations"
    / "rrt_marl_vendor"
    / "observation_snapshot.py"
)
SPEC = importlib.util.spec_from_file_location(
    "task006_diagnostic_observation_snapshot", MODULE_PATH
)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError(f"could not load observation snapshot module from {MODULE_PATH}")
snapshot_module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = snapshot_module
SPEC.loader.exec_module(snapshot_module)

CandidateDecisionSnapshot = snapshot_module.CandidateDecisionSnapshot
build_snapshot = snapshot_module.build_candidate_decision_snapshot


def make_observation(batch_size: int, device: torch.device) -> dict[str, torch.Tensor]:
    robot_count = 4
    candidate_count = 32
    dtype = torch.float32
    cand = torch.zeros(
        (batch_size, robot_count, candidate_count, 13),
        dtype=dtype,
        device=device,
    )
    robot_index = torch.arange(robot_count, dtype=dtype, device=device).view(1, 4, 1)
    candidate_index = torch.arange(candidate_count, dtype=dtype, device=device).view(
        1, 1, 32
    )
    cand[..., 0] = candidate_index / 31.0 + robot_index * 0.01
    cand[..., 1] = -candidate_index / 31.0
    cand[..., 2] = candidate_index / 32.0
    cand[..., 3] = candidate_index / 32.0
    reachable = ((robot_index.long() + candidate_index.long()) % 3 != 0).to(dtype)
    cand[..., 4] = reachable
    real_candidate = (candidate_index.long() % 5 != 0).to(dtype)
    cand[..., 5] = real_candidate
    cand[..., 6] = 0.2 + robot_index * 0.01
    cand[..., 7] = 0.3 + robot_index * 0.01
    cand[..., 8] = 1.0 - candidate_index / 32.0
    cand[..., 9] = 2.0 * candidate_index / 31.0 - 1.0
    cand[..., 10] = 1.0 - 2.0 * candidate_index / 31.0
    cand[..., 11] = 0.25 + candidate_index / 64.0
    cand[..., 12] = 0.4 + robot_index * 0.01

    mask = torch.zeros(
        (batch_size, robot_count, candidate_count + 1),
        dtype=torch.bool,
        device=device,
    )
    mask[..., :candidate_count] = (reachable == 1) & (real_candidate == 1)
    mask[..., candidate_count] = True

    global_map = torch.empty(
        (batch_size, 5, 128, 128), dtype=dtype, device=device
    )
    for channel in range(5):
        global_map[:, channel].fill_(float(channel) / 5.0)

    scalars = torch.empty((batch_size, robot_count, 3), dtype=dtype, device=device)
    scalars[..., 0] = 0.25
    scalars[..., 1] = 0.5
    scalars[..., 2] = 0.75
    robot_type = torch.zeros(
        (batch_size, robot_count, 2), dtype=dtype, device=device
    )
    robot_type[..., 0] = 1
    robot_type[:, -1, 0] = 0
    robot_type[:, -1, 1] = 1
    scan = torch.linspace(0, 1, 16, dtype=dtype, device=device)
    scan = scan.view(1, 1, 16).expand(batch_size, robot_count, 16).clone()
    return {
        "cand": cand,
        "mask": mask,
        "global_map": global_map,
        "scalars": scalars,
        "robot_type": robot_type,
        "scan": scan,
    }


def tensors(snapshot: CandidateDecisionSnapshot) -> dict[str, torch.Tensor]:
    return {
        field: getattr(snapshot, field)
        for field in CandidateDecisionSnapshot.__dataclass_fields__
    }


def mismatch_count(actual: torch.Tensor, expected: torch.Tensor) -> int:
    return int(torch.count_nonzero(actual != expected).item())


def synchronize(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def run_diagnostic(device: torch.device, batch_size: int) -> dict[str, object]:
    robot_count = 4
    candidate_count = 32
    observation = make_observation(batch_size, device)
    synchronize(device)
    started = time.perf_counter()
    baseline = build_snapshot(
        observation,
        expected_robot_count=robot_count,
        expected_candidate_count=candidate_count,
    )
    synchronize(device)
    latency_ms = (time.perf_counter() - started) * 1000.0

    expected_shapes = {
        "pair_features": (batch_size, robot_count, candidate_count, 6),
        "candidate_features": (batch_size, candidate_count, 4),
        "candidate_slot_mask": (batch_size, candidate_count),
        "candidate_valid_mask": (batch_size, robot_count, candidate_count),
        "map_features": (batch_size, 4, 128, 128),
        "scalars": (batch_size, robot_count, 3),
        "robot_type": (batch_size, robot_count, 2),
        "scan": (batch_size, robot_count, 16),
    }
    actual_shapes = {
        field: list(getattr(baseline, field).shape) for field in expected_shapes
    }
    if any(tuple(actual_shapes[field]) != shape for field, shape in expected_shapes.items()):
        raise RuntimeError(f"projected shape mismatch: {actual_shapes}")

    mapping_mismatch_count = 0
    mapping_mismatch_count += mismatch_count(
        baseline.pair_features,
        observation["cand"][..., list(snapshot_module.PAIR_SOURCE_INDICES)],
    )
    mapping_mismatch_count += mismatch_count(
        baseline.candidate_features,
        observation["cand"][:, 0, :, list(snapshot_module.CANDIDATE_SOURCE_INDICES)],
    )
    mapping_mismatch_count += mismatch_count(
        baseline.map_features,
        observation["global_map"][:, list(snapshot_module.STABLE_MAP_CHANNELS)],
    )

    shared_candidate_mismatch_count = 0
    for robot in range(robot_count):
        shared_candidate_mismatch_count += mismatch_count(
            baseline.candidate_features,
            observation["cand"][:, robot, :, list(snapshot_module.CANDIDATE_SOURCE_INDICES)],
        )

    valid_prefix = observation["mask"][..., :candidate_count]
    invalid_mask_consistency_count = int(
        torch.count_nonzero(
            valid_prefix
            & ~(
                (observation["cand"][..., 4] == 1)
                & (observation["cand"][..., 5] == 1)
            )
        ).item()
    )
    invalid_mask_consistency_count += mismatch_count(
        baseline.candidate_valid_mask, valid_prefix
    )
    invalid_mask_consistency_count += mismatch_count(
        baseline.candidate_slot_mask, observation["cand"][:, 0, :, 5] == 1
    )

    source_storage = {
        tensor.untyped_storage().data_ptr() for tensor in observation.values()
    }
    storage_alias_count = sum(
        tensor.untyped_storage().data_ptr() in source_storage
        for tensor in tensors(baseline).values()
    )

    robot_permutation = torch.tensor([2, 0, 3, 1], device=device)
    robot_input = dict(observation)
    for field in ("cand", "mask", "scalars", "robot_type", "scan"):
        robot_input[field] = observation[field][:, robot_permutation]
    robot_result = build_snapshot(
        robot_input,
        expected_robot_count=robot_count,
        expected_candidate_count=candidate_count,
    )
    robot_permutation_mismatch_count = 0
    for field in ("pair_features", "candidate_valid_mask", "scalars", "robot_type", "scan"):
        robot_permutation_mismatch_count += mismatch_count(
            getattr(robot_result, field), getattr(baseline, field)[:, robot_permutation]
        )
    for field in ("candidate_features", "candidate_slot_mask", "map_features"):
        robot_permutation_mismatch_count += mismatch_count(
            getattr(robot_result, field), getattr(baseline, field)
        )
    del robot_result, robot_input

    candidate_permutation = torch.arange(candidate_count - 1, -1, -1, device=device)
    candidate_input = dict(observation)
    candidate_input["cand"] = observation["cand"][:, :, candidate_permutation]
    candidate_input["mask"] = torch.cat(
        [
            observation["mask"][:, :, candidate_permutation],
            observation["mask"][..., candidate_count:],
        ],
        dim=-1,
    )
    candidate_result = build_snapshot(
        candidate_input,
        expected_robot_count=robot_count,
        expected_candidate_count=candidate_count,
    )
    candidate_permutation_mismatch_count = 0
    candidate_permutation_mismatch_count += mismatch_count(
        candidate_result.pair_features,
        baseline.pair_features[:, :, candidate_permutation],
    )
    candidate_permutation_mismatch_count += mismatch_count(
        candidate_result.candidate_features,
        baseline.candidate_features[:, candidate_permutation],
    )
    candidate_permutation_mismatch_count += mismatch_count(
        candidate_result.candidate_slot_mask,
        baseline.candidate_slot_mask[:, candidate_permutation],
    )
    candidate_permutation_mismatch_count += mismatch_count(
        candidate_result.candidate_valid_mask,
        baseline.candidate_valid_mask[:, :, candidate_permutation],
    )
    for field in ("map_features", "scalars", "robot_type", "scan"):
        candidate_permutation_mismatch_count += mismatch_count(
            getattr(candidate_result, field), getattr(baseline, field)
        )
    del candidate_result, candidate_input

    history_input = dict(observation)
    history_input["cand"] = observation["cand"].clone()
    history_input["cand"][
        ..., list(snapshot_module.EXCLUDED_HISTORY_SOURCE_INDICES)
    ] += 13
    history_result = build_snapshot(
        history_input,
        expected_robot_count=robot_count,
        expected_candidate_count=candidate_count,
    )
    history_leakage_mismatch_count = sum(
        mismatch_count(getattr(history_result, field), expected)
        for field, expected in tensors(baseline).items()
    )
    del history_result, history_input

    goal_input = dict(observation)
    goal_input["global_map"] = observation["global_map"].clone()
    goal_channel = snapshot_module.EXCLUDED_GOAL_MAP_CHANNEL
    goal_input["global_map"][:, goal_channel] = (
        1 - goal_input["global_map"][:, goal_channel]
    )
    goal_result = build_snapshot(
        goal_input,
        expected_robot_count=robot_count,
        expected_candidate_count=candidate_count,
    )
    goal_map_leakage_mismatch_count = sum(
        mismatch_count(getattr(goal_result, field), expected)
        for field, expected in tensors(baseline).items()
    )
    del goal_result, goal_input

    dtype_device_mismatch_count = sum(
        tensor.dtype not in (torch.bool, observation["cand"].dtype)
        or tensor.device != device
        for tensor in tensors(baseline).values()
    )
    correctness_counts = {
        "mapping_mismatch_count": mapping_mismatch_count,
        "shared_candidate_mismatch_count": shared_candidate_mismatch_count,
        "robot_permutation_mismatch_count": robot_permutation_mismatch_count,
        "candidate_permutation_mismatch_count": candidate_permutation_mismatch_count,
        "history_leakage_mismatch_count": history_leakage_mismatch_count,
        "goal_map_leakage_mismatch_count": goal_map_leakage_mismatch_count,
        "storage_alias_count": storage_alias_count,
        "invalid_mask_consistency_count": invalid_mask_consistency_count,
        "dtype_device_mismatch_count": dtype_device_mismatch_count,
    }
    if any(correctness_counts.values()):
        raise RuntimeError(f"diagnostic correctness failure: {correctness_counts}")

    return {
        "device": str(device),
        "batch_size": batch_size,
        "R": robot_count,
        "K": candidate_count,
        "dtype": str(baseline.dtype),
        "projected_dimensions": actual_shapes,
        "latency_ms": latency_ms,
        **correctness_counts,
    }


def main() -> None:
    runs = [run_diagnostic(torch.device("cpu"), 512)]
    if torch.cuda.is_available():
        runs.append(run_diagnostic(torch.device("cuda:0"), 4096))
    output = {
        "python_version": platform.python_version(),
        "pytorch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_device": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "torch_num_threads": torch.get_num_threads(),
        "torch_num_interop_threads": torch.get_num_interop_threads(),
        "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
        "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
        "runs": runs,
    }
    print(json.dumps(output, sort_keys=True))


if __name__ == "__main__":
    main()
