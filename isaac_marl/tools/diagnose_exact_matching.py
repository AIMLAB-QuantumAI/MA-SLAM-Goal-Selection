"""Run a bounded synthetic production-shape exact-matching diagnostic."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import statistics
import sys
import time

import torch


SOLVER_PATH = (
    Path(__file__).resolve().parents[1]
    / "isaac_marl"
    / "goal_assignment"
    / "exact_matching.py"
)
MODULE_NAME = "_task004_exact_matching_diagnostic"
SEED = 2026071604
ROBOTS = 4
CANDIDATES = 32
COLUMNS = CANDIDATES + ROBOTS
WARMUP_ITERATIONS = 2
MEASURED_ITERATIONS = 5


def _load_solver():
    spec = importlib.util.spec_from_file_location(MODULE_NAME, SOLVER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load solver spec: {SOLVER_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(MODULE_NAME, None)
        raise
    return module


def _problem(batch_size: int, device: torch.device) -> tuple[torch.Tensor, torch.Tensor]:
    generator = torch.Generator(device=device).manual_seed(SEED)
    utilities = torch.randn(
        (batch_size, ROBOTS, COLUMNS),
        generator=generator,
        device=device,
        dtype=torch.float32,
    )
    valid_mask = torch.zeros(
        (batch_size, ROBOTS, COLUMNS),
        dtype=torch.bool,
        device=device,
    )
    valid_mask[:, :, :CANDIDATES] = torch.rand(
        (batch_size, ROBOTS, CANDIDATES),
        generator=generator,
        device=device,
    ) < 0.65
    for robot in range(ROBOTS):
        valid_mask[:, robot, CANDIDATES + robot] = True
    return utilities, valid_mask


def _synchronize(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def _run_device(solver, device: torch.device, batch_size: int) -> dict[str, object]:
    utilities, valid_mask = _problem(batch_size, device)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
    for _ in range(WARMUP_ITERATIONS):
        solver.solve_exact_max_weight_matching(utilities, valid_mask)
    _synchronize(device)

    latencies_ms: list[float] = []
    result = None
    for _ in range(MEASURED_ITERATIONS):
        _synchronize(device)
        start = time.perf_counter()
        result = solver.solve_exact_max_weight_matching(utilities, valid_mask)
        _synchronize(device)
        latencies_ms.append((time.perf_counter() - start) * 1000.0)
    if result is None:
        raise RuntimeError("diagnostic performed no measured iteration")
    if result.selected_columns.shape != (batch_size, ROBOTS):
        raise RuntimeError(
            f"unexpected selected-column shape: {result.selected_columns.shape}"
        )
    if result.selected_columns.dtype != torch.int64:
        raise RuntimeError(
            f"unexpected selected-column dtype: {result.selected_columns.dtype}"
        )
    if result.selected_columns.device != device:
        raise RuntimeError(
            f"unexpected selected-column device: {result.selected_columns.device}"
        )
    if result.total_utility.shape != (batch_size,):
        raise RuntimeError(f"unexpected total-utility shape: {result.total_utility.shape}")
    if result.total_utility.dtype != utilities.dtype:
        raise RuntimeError(f"unexpected total-utility dtype: {result.total_utility.dtype}")
    if result.total_utility.device != device:
        raise RuntimeError(f"unexpected total-utility device: {result.total_utility.device}")

    selected_valid = valid_mask.gather(
        2,
        result.selected_columns.unsqueeze(2),
    ).squeeze(2)
    sorted_columns = result.selected_columns.sort(dim=1).values
    duplicate_count = int(
        (sorted_columns[:, 1:] == sorted_columns[:, :-1]).sum().item()
    )
    gathered = utilities.gather(
        2,
        result.selected_columns.unsqueeze(2),
    ).squeeze(2).sum(dim=1)
    median_ms = statistics.median(latencies_ms)
    return {
        "batch_size": batch_size,
        "column_count": COLUMNS,
        "device": str(device),
        "duplicate_column_count": duplicate_count,
        "infeasible_count": 0,
        "measured_iterations": MEASURED_ITERATIONS,
        "median_latency_ms": median_ms,
        "selected_columns_device": str(result.selected_columns.device),
        "selected_columns_dtype": str(result.selected_columns.dtype),
        "selected_columns_shape": list(result.selected_columns.shape),
        "peak_cuda_allocation_bytes": (
            int(torch.cuda.max_memory_allocated(device))
            if device.type == "cuda"
            else None
        ),
        "per_environment_latency_ms": median_ms / batch_size,
        "robot_count": ROBOTS,
        "score_equality": bool(torch.equal(result.total_utility, gathered)),
        "selected_column_validity": bool(selected_valid.all().item()),
        "subset_state_count": 1 << ROBOTS,
        "total_utility_device": str(result.total_utility.device),
        "total_utility_dtype": str(result.total_utility.dtype),
        "total_utility_shape": list(result.total_utility.shape),
        "warmup_iterations": WARMUP_ITERATIONS,
    }


def main() -> None:
    solver = _load_solver()
    summary: dict[str, object] = {
        "cpu": _run_device(solver, torch.device("cpu"), 512),
        "cuda": {"available": False},
        "seed": SEED,
    }
    if torch.cuda.is_available():
        summary["cuda"] = {
            "available": True,
            **_run_device(solver, torch.device("cuda:0"), 4096),
        }
    print(json.dumps(summary, sort_keys=True))
    sys.modules.pop(MODULE_NAME, None)


if __name__ == "__main__":
    main()
