"""Deterministic synthetic CPU/CUDA diagnostic for the TASK-009 baseline."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import platform
import sys
import time

import torch


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
ASSIGNMENT_ROOT = REPOSITORY_ROOT / "isaac_marl" / "isaac_marl" / "goal_assignment"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load project module {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


H = _load("_task009_diagnostic_heuristic", ASSIGNMENT_ROOT / "heuristic_utility.py")
M = _load("_task009_diagnostic_matching", ASSIGNMENT_ROOT / "matching_problem.py")
S = _load("_task009_diagnostic_solver", ASSIGNMENT_ROOT / "exact_matching.py")


def _synchronize(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def _synthetic_inputs(
    environments: int,
    device: torch.device,
    *,
    seed: int,
) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    robots = 4
    candidates = 32
    generator = torch.Generator(device=device).manual_seed(seed)
    pair = torch.rand(
        (environments, robots, candidates, 6),
        generator=generator,
        dtype=torch.float32,
        device=device,
    )
    candidate = torch.rand(
        (environments, candidates, 4),
        generator=generator,
        dtype=torch.float32,
        device=device,
    )
    valid = torch.rand(
        (environments, robots, candidates),
        generator=generator,
        device=device,
    ) < 0.65

    candidate[:, 0, H.INFORMATION_GAIN_INDEX] = 0
    pair[:, :, 0, H.PATH_COST_INDEX] = 0
    candidate[:, 1:3, H.INFORMATION_GAIN_INDEX] = 1
    pair[:, :, 1:3, H.PATH_COST_INDEX] = 0
    valid[:, :, 0:3] = True
    return pair, candidate, valid


def _pipeline(
    pair: torch.Tensor,
    candidate: torch.Tensor,
    valid: torch.Tensor,
    config,
):
    utilities = H.compute_revenue_heuristic_utilities(
        pair, candidate, config=config
    )
    problem = M.assemble_matching_problem(
        utilities.candidate_utilities,
        utilities.idle_utilities,
        valid,
    )
    matching = S.solve_exact_max_weight_matching(
        problem.utilities, problem.valid_mask
    )
    decoded = M.decode_matching_columns(problem, matching.selected_columns)
    return utilities, problem, matching, decoded


def _diagnose_device(
    device_text: str,
    environments: int,
    *,
    seed: int,
) -> dict[str, object]:
    device = torch.device(device_text)
    robots = 4
    candidates = 32
    pair, candidate, valid = _synthetic_inputs(
        environments, device, seed=seed
    )
    config = H.RevenueHeuristicConfig()

    with torch.no_grad():
        _pipeline(pair, candidate, valid, config)
    _synchronize(device)

    with torch.no_grad():
        _synchronize(device)
        pipeline_started = time.perf_counter()

        stage_started = time.perf_counter()
        utilities = H.compute_revenue_heuristic_utilities(
            pair, candidate, config=config
        )
        _synchronize(device)
        scoring_seconds = time.perf_counter() - stage_started

        stage_started = time.perf_counter()
        problem = M.assemble_matching_problem(
            utilities.candidate_utilities,
            utilities.idle_utilities,
            valid,
        )
        _synchronize(device)
        assembly_seconds = time.perf_counter() - stage_started

        stage_started = time.perf_counter()
        matching = S.solve_exact_max_weight_matching(
            problem.utilities, problem.valid_mask
        )
        _synchronize(device)
        solve_seconds = time.perf_counter() - stage_started

        stage_started = time.perf_counter()
        decoded = M.decode_matching_columns(problem, matching.selected_columns)
        _synchronize(device)
        decode_seconds = time.perf_counter() - stage_started
        complete_seconds = time.perf_counter() - pipeline_started

    expected = (
        3.0 * candidate[..., H.INFORMATION_GAIN_INDEX].unsqueeze(1)
        - pair[..., H.PATH_COST_INDEX]
    )
    formula_equal = torch.equal(utilities.candidate_utilities, expected)
    selected_valid = problem.valid_mask.gather(
        2, matching.selected_columns.unsqueeze(2)
    ).squeeze(2)
    invalid_selection_count = int(torch.count_nonzero(~selected_valid).item())

    selected_sorted = matching.selected_columns.sort(dim=1).values
    duplicate_column_count = int(
        torch.count_nonzero(selected_sorted[:, 1:] == selected_sorted[:, :-1]).item()
    )
    real = ~decoded.idle_mask
    same_real = (
        (decoded.actions.unsqueeze(2) == decoded.actions.unsqueeze(1))
        & real.unsqueeze(2)
        & real.unsqueeze(1)
        & torch.triu(
            torch.ones((robots, robots), dtype=torch.bool, device=device),
            diagonal=1,
        ).unsqueeze(0)
    )
    duplicate_real_count = int(torch.count_nonzero(same_real).item())

    private = matching.selected_columns >= candidates
    robot_ids = torch.arange(robots, dtype=torch.int64, device=device).unsqueeze(0)
    wrong_private_count = int(
        torch.count_nonzero(
            private & (matching.selected_columns != candidates + robot_ids)
        ).item()
    )
    gathered = problem.utilities.gather(
        2, matching.selected_columns.unsqueeze(2)
    ).squeeze(2).sum(dim=1)
    score_equal = torch.equal(gathered, matching.total_utility)

    candidate_idle_ties = (
        utilities.candidate_utilities == utilities.idle_utilities.unsqueeze(2)
    )
    valid_candidate_idle_ties = candidate_idle_ties & valid
    masked_candidate = utilities.candidate_utilities.masked_fill(~valid, -torch.inf)
    maximum = masked_candidate.max(dim=2, keepdim=True).values
    maximum_multiplicity = (
        (masked_candidate == maximum) & valid
    ).sum(dim=2)
    maximum_tie_count = int(torch.count_nonzero(maximum_multiplicity > 1).item())

    utility = utilities.candidate_utilities
    valid_count = int(torch.count_nonzero(valid).item())
    positive_valid_count = int(torch.count_nonzero((utility > 0) & valid).item())
    result = {
        "device": str(device),
        "batch_size": environments,
        "robot_count": robots,
        "candidate_count": candidates,
        "seed": seed,
        "information_gain_weight": config.information_gain_weight,
        "path_cost_weight": config.path_cost_weight,
        "idle_utility": config.idle_utility,
        "candidate_utility_shape": list(utility.shape),
        "idle_utility_shape": list(utilities.idle_utilities.shape),
        "dtype": str(utility.dtype),
        "formula_equal": formula_equal,
        "candidate_utility_min": float(utility.min().item()),
        "candidate_utility_max": float(utility.max().item()),
        "candidate_utility_mean": float(utility.mean().item()),
        "valid_candidate_edge_count": valid_count,
        "positive_valid_edge_count": positive_valid_count,
        "real_selection_count": int(torch.count_nonzero(real).item()),
        "idle_selection_count": int(torch.count_nonzero(decoded.idle_mask).item()),
        "candidate_vs_idle_exact_tie_count": int(
            torch.count_nonzero(candidate_idle_ties).item()
        ),
        "valid_candidate_vs_idle_exact_tie_count": int(
            torch.count_nonzero(valid_candidate_idle_ties).item()
        ),
        "maximum_candidate_tie_count": maximum_tie_count,
        "invalid_selection_count": invalid_selection_count,
        "duplicate_matching_column_count": duplicate_column_count,
        "duplicate_real_selection_count": duplicate_real_count,
        "wrong_private_idle_count": wrong_private_count,
        "selected_score_equal": score_equal,
        "scoring_latency_seconds": scoring_seconds,
        "assembly_latency_seconds": assembly_seconds,
        "solve_latency_seconds": solve_seconds,
        "decode_latency_seconds": decode_seconds,
        "complete_pipeline_latency_seconds": complete_seconds,
    }
    expected_shape = (environments, robots, candidates)
    passed = (
        tuple(utility.shape) == expected_shape
        and tuple(utilities.idle_utilities.shape) == (environments, robots)
        and utility.dtype == pair.dtype
        and utilities.idle_utilities.dtype == pair.dtype
        and utility.device == device
        and utilities.idle_utilities.device == device
        and bool(formula_equal)
        and invalid_selection_count == 0
        and duplicate_column_count == 0
        and duplicate_real_count == 0
        and wrong_private_count == 0
        and bool(score_equal)
        and result["valid_candidate_vs_idle_exact_tie_count"] >= environments * robots
        and maximum_tie_count == environments * robots
    )
    result["status"] = "PASS" if passed else "FAILED"
    return result


def main() -> int:
    output: dict[str, object] = {
        "status": "FAILED",
        "python_version": platform.python_version(),
        "pytorch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "gpu_name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
        "thread_configuration": {
            "torch_num_threads": torch.get_num_threads(),
            "torch_num_interop_threads": torch.get_num_interop_threads(),
            "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
            "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
        },
        "warmup_iterations": 1,
        "runs": [],
    }
    exit_code = 1
    try:
        runs = [_diagnose_device("cpu", 512, seed=2026072009)]
        if torch.cuda.is_available():
            runs.append(_diagnose_device("cuda:0", 4096, seed=2026072010))
        output["runs"] = runs
        output["status"] = (
            "PASS" if all(run["status"] == "PASS" for run in runs) else "FAILED"
        )
        exit_code = 0 if output["status"] == "PASS" else 1
    except Exception as exc:
        output["error_type"] = type(exc).__name__
        output["error_message"] = str(exc)
    print(json.dumps(output, sort_keys=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
