"""Run a bounded synthetic matching assembly, exact-solve, and decode diagnostic."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import statistics
import sys
import time

import torch


ASSIGNMENT_ROOT = (
    Path(__file__).resolve().parents[1]
    / "isaac_marl"
    / "goal_assignment"
)
MATCHING_PATH = ASSIGNMENT_ROOT / "matching_problem.py"
SOLVER_PATH = ASSIGNMENT_ROOT / "exact_matching.py"
MATCHING_MODULE_NAME = "_task005_matching_problem_diagnostic"
SOLVER_MODULE_NAME = "_task004_exact_matching_for_task005_diagnostic"
SEED = 2026071905
ROBOTS = 4
CANDIDATES = 32
COLUMNS = CANDIDATES + ROBOTS
WARMUP_ITERATIONS = 2
MEASURED_ITERATIONS = 5


def _load_file(module_name: str, path: Path):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load module spec: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(module_name, None)
        raise
    return module


def _inputs(
    batch_size: int,
    device: torch.device,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    generator = torch.Generator(device=device).manual_seed(SEED)
    candidate_utilities = torch.randn(
        (batch_size, ROBOTS, CANDIDATES),
        generator=generator,
        dtype=torch.float32,
        device=device,
    )
    idle_utilities = 0.1 * torch.randn(
        (batch_size, ROBOTS),
        generator=generator,
        dtype=torch.float32,
        device=device,
    )
    candidate_valid_mask = torch.rand(
        (batch_size, ROBOTS, CANDIDATES),
        generator=generator,
        device=device,
    ) < 0.65
    return candidate_utilities, idle_utilities, candidate_valid_mask


def _synchronize(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def _median_ms(operation, device: torch.device) -> float:
    latencies: list[float] = []
    for _ in range(MEASURED_ITERATIONS):
        _synchronize(device)
        start = time.perf_counter()
        operation()
        _synchronize(device)
        latencies.append((time.perf_counter() - start) * 1000.0)
    return statistics.median(latencies)


def _run_device(
    matching,
    solver,
    device: torch.device,
    batch_size: int,
) -> dict[str, object]:
    candidate, idle, candidate_valid = _inputs(batch_size, device)

    def assemble():
        return matching.assemble_matching_problem(candidate, idle, candidate_valid)

    problem = assemble()
    result = solver.solve_exact_max_weight_matching(
        problem.utilities,
        problem.valid_mask,
    )

    def decode():
        return matching.decode_matching_columns(problem, result.selected_columns)

    def complete_pipeline():
        current_problem = assemble()
        current_result = solver.solve_exact_max_weight_matching(
            current_problem.utilities,
            current_problem.valid_mask,
        )
        return (
            current_problem,
            current_result,
            matching.decode_matching_columns(
                current_problem,
                current_result.selected_columns,
            ),
        )

    for _ in range(WARMUP_ITERATIONS):
        complete_pipeline()
    _synchronize(device)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)

    assembly_ms = _median_ms(assemble, device)
    solve_ms = _median_ms(
        lambda: solver.solve_exact_max_weight_matching(
            problem.utilities,
            problem.valid_mask,
        ),
        device,
    )
    decode_ms = _median_ms(decode, device)
    pipeline_ms = _median_ms(complete_pipeline, device)

    problem, result, decoded = complete_pipeline()
    private_utilities = problem.utilities[:, :, CANDIDATES:]
    private_valid = problem.valid_mask[:, :, CANDIDATES:]
    identity = torch.eye(ROBOTS, dtype=torch.bool, device=device)
    expected_private = identity.unsqueeze(0).expand(batch_size, -1, -1)
    selected_valid = problem.valid_mask.gather(
        2,
        result.selected_columns.unsqueeze(2),
    ).squeeze(2)
    sorted_columns = result.selected_columns.sort(dim=1).values
    duplicate_count = int(
        (sorted_columns[:, 1:] == sorted_columns[:, :-1]).sum().item()
    )
    private_selected = result.selected_columns >= CANDIDATES
    robot_ids = torch.arange(ROBOTS, device=device).unsqueeze(0)
    wrong_private = private_selected & (
        result.selected_columns != CANDIDATES + robot_ids
    )
    gathered = problem.utilities.gather(
        2,
        result.selected_columns.unsqueeze(2),
    ).squeeze(2).sum(dim=1)
    decoded_range_violations = (
        (decoded.actions < 0) | (decoded.actions > CANDIDATES)
    )
    decoded_private_correct = (
        decoded.actions[private_selected] == CANDIDATES
    )
    off_diagonal_private_invalid = bool(
        (~private_valid.masked_select(~expected_private)).all().item()
    )
    off_diagonal_private_neginf = bool(
        torch.isneginf(
            private_utilities.masked_select(~expected_private)
        ).all().item()
    )
    private_diagonal_equal = bool(
        torch.equal(
            torch.diagonal(private_utilities, dim1=1, dim2=2),
            idle,
        )
    )
    private_mask_correct = bool(torch.equal(private_valid, expected_private))

    correctness = {
        "assembled_shape": list(problem.utilities.shape),
        "candidate_prefix_mask_preserved": bool(
            torch.equal(problem.valid_mask[:, :, :CANDIDATES], candidate_valid)
        ),
        "decoded_action_range_violation_count": int(
            decoded_range_violations.sum().item()
        ),
        "decoded_action_shape": list(decoded.actions.shape),
        "decoded_action_dtype": str(decoded.actions.dtype),
        "decoded_action_device": str(decoded.actions.device),
        "decoded_private_action_correct": bool(
            decoded_private_correct.all().item()
        ),
        "duplicate_matching_column_count": duplicate_count,
        "infeasible_count": 0,
        "invalid_selection_count": int((~selected_valid).sum().item()),
        "off_diagonal_private_invalid": off_diagonal_private_invalid,
        "off_diagonal_private_neginf": off_diagonal_private_neginf,
        "private_diagonal_utility_equal": private_diagonal_equal,
        "private_mask_correctness": private_mask_correct,
        "score_equality": bool(torch.equal(result.total_utility, gathered)),
        "wrong_private_column_count": int(wrong_private.sum().item()),
    }
    if not all(
        (
            problem.utilities.shape == (batch_size, ROBOTS, COLUMNS),
            problem.valid_mask.shape == problem.utilities.shape,
            correctness["candidate_prefix_mask_preserved"],
            correctness["decoded_action_range_violation_count"] == 0,
            decoded.actions.shape == (batch_size, ROBOTS),
            decoded.actions.dtype == torch.int64,
            decoded.actions.device == device,
            correctness["decoded_private_action_correct"],
            duplicate_count == 0,
            correctness["invalid_selection_count"] == 0,
            off_diagonal_private_invalid,
            off_diagonal_private_neginf,
            private_diagonal_equal,
            private_mask_correct,
            correctness["score_equality"],
            correctness["wrong_private_column_count"] == 0,
        )
    ):
        raise RuntimeError(f"matching-problem diagnostic failed: {correctness}")

    real_count = int((~private_selected).sum().item())
    idle_count = int(private_selected.sum().item())
    return {
        "assembly_median_latency_ms": assembly_ms,
        "batch_size": batch_size,
        "candidate_count": CANDIDATES,
        "candidate_valid_edge_ratio": float(candidate_valid.float().mean().item()),
        "column_count": COLUMNS,
        "complete_pipeline_median_latency_ms": pipeline_ms,
        **correctness,
        "decode_median_latency_ms": decode_ms,
        "device": str(device),
        "idle_selection_count": idle_count,
        "measured_iterations": MEASURED_ITERATIONS,
        "output_device": str(decoded.actions.device),
        "output_dtype": str(decoded.actions.dtype),
        "peak_cuda_allocation_bytes": (
            int(torch.cuda.max_memory_allocated(device))
            if device.type == "cuda"
            else None
        ),
        "real_selection_count": real_count,
        "robot_count": ROBOTS,
        "solve_median_latency_ms": solve_ms,
        "warmup_iterations": WARMUP_ITERATIONS,
    }


def main() -> None:
    matching = _load_file(MATCHING_MODULE_NAME, MATCHING_PATH)
    solver = _load_file(SOLVER_MODULE_NAME, SOLVER_PATH)
    summary: dict[str, object] = {
        "cpu": _run_device(matching, solver, torch.device("cpu"), 512),
        "cuda": {"available": False},
        "seed": SEED,
    }
    if torch.cuda.is_available():
        summary["cuda"] = {
            "available": True,
            **_run_device(matching, solver, torch.device("cuda:0"), 4096),
        }
    print(json.dumps(summary, sort_keys=True))
    sys.modules.pop(MATCHING_MODULE_NAME, None)
    sys.modules.pop(SOLVER_MODULE_NAME, None)


if __name__ == "__main__":
    main()
