"""Synthetic order-sensitivity diagnostic for TASK-011 greedy assignment."""

from __future__ import annotations

import importlib.util
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import sys
import time
from types import ModuleType

import torch


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
GREEDY_PATH = (
    REPOSITORY_ROOT
    / "isaac_marl"
    / "isaac_marl"
    / "goal_assignment"
    / "greedy_sequential.py"
)
EXACT_PATH = (
    REPOSITORY_ROOT
    / "isaac_marl"
    / "isaac_marl"
    / "goal_assignment"
    / "exact_matching.py"
)
SEED = 2026072011
ROBOTS = 4
CANDIDATES = 32
COLUMNS = CANDIDATES + ROBOTS
ORDERS = tuple(permutations(range(ROBOTS)))
CANONICAL_ORDER = (0, 1, 2, 3)
REVERSE_ORDER = (3, 2, 1, 0)


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load module spec: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


def _sync(device: torch.device) -> None:
    if device.type == "cuda":
        torch.cuda.synchronize(device)


def _timed(device: torch.device, operation):
    _sync(device)
    started = time.perf_counter()
    result = operation()
    _sync(device)
    return result, (time.perf_counter() - started) * 1000.0


def _validate_result(
    result,
    utilities: torch.Tensor,
    valid_mask: torch.Tensor,
) -> tuple[int, int, int, int]:
    environments, robots, _ = utilities.shape
    selected_valid = valid_mask.gather(
        2, result.selected_columns.unsqueeze(2)
    ).squeeze(2)
    sorted_columns = result.selected_columns.sort(dim=1).values
    duplicates = (sorted_columns[:, 1:] == sorted_columns[:, :-1]).any(dim=1)
    private = result.selected_columns >= CANDIDATES
    robot_ids = torch.arange(robots, device=utilities.device).unsqueeze(0)
    wrong_private = private & (
        result.selected_columns != CANDIDATES + robot_ids
    )
    gathered = utilities.gather(
        2, result.selected_columns.unsqueeze(2)
    ).squeeze(2).sum(dim=1)
    score_mismatch = gathered != result.total_utility
    return (
        int((~selected_valid).sum().item()),
        int(duplicates.sum().item()),
        int(wrong_private.sum().item()),
        int(score_mismatch.sum().item()),
    )


def _device_diagnostic(
    greedy: ModuleType,
    exact: ModuleType,
    *,
    device: torch.device,
    environments: int,
) -> dict[str, object]:
    generator = torch.Generator(device=device).manual_seed(SEED)
    utilities = torch.randn(
        (environments, ROBOTS, COLUMNS),
        dtype=torch.float32,
        device=device,
        generator=generator,
    )
    valid_mask = torch.zeros_like(utilities, dtype=torch.bool)
    valid_mask[:, :, :CANDIDATES] = (
        torch.rand(
            (environments, ROBOTS, CANDIDATES),
            device=device,
            generator=generator,
        )
        < 0.35
    )
    robot_ids = torch.arange(ROBOTS, device=device)
    valid_mask[:, robot_ids, CANDIDATES + robot_ids] = True

    canonical, canonical_ms = _timed(
        device,
        lambda: greedy.solve_greedy_sequential_matching(
            utilities, valid_mask, robot_order=CANONICAL_ORDER
        ),
    )
    reverse, reverse_ms = _timed(
        device,
        lambda: greedy.solve_greedy_sequential_matching(
            utilities, valid_mask, robot_order=REVERSE_ORDER
        ),
    )

    def run_all_orders():
        return tuple(
            greedy.solve_greedy_sequential_matching(
                utilities, valid_mask, robot_order=order
            )
            for order in ORDERS
        )

    all_results, all_orders_ms = _timed(device, run_all_orders)
    exact_result, exact_ms = _timed(
        device,
        lambda: exact.solve_exact_max_weight_matching(utilities, valid_mask),
    )

    invalid_count = 0
    duplicate_count = 0
    wrong_private_count = 0
    score_mismatch_count = 0
    for result in all_results:
        invalid, duplicate, wrong_private, score_mismatch = _validate_result(
            result, utilities, valid_mask
        )
        invalid_count += invalid
        duplicate_count += duplicate
        wrong_private_count += wrong_private
        score_mismatch_count += score_mismatch
    for result in (canonical, reverse):
        invalid, duplicate, wrong_private, score_mismatch = _validate_result(
            result, utilities, valid_mask
        )
        invalid_count += invalid
        duplicate_count += duplicate
        wrong_private_count += wrong_private
        score_mismatch_count += score_mismatch

    all_columns = torch.stack(
        tuple(result.selected_columns for result in all_results), dim=0
    )
    all_scores = torch.stack(
        tuple(result.total_utility for result in all_results), dim=0
    )
    best_scores = all_scores.max(dim=0).values
    worst_scores = all_scores.min(dim=0).values
    tolerance = 1e-5
    canonical_gap = exact_result.total_utility - canonical.total_utility
    reverse_gap = exact_result.total_utility - reverse.total_utility
    exact_below_any = int(
        (
            exact_result.total_utility.unsqueeze(0) + tolerance < all_scores
        ).sum().item()
    )
    if exact_below_any:
        raise RuntimeError(
            f"exact utility was below greedy in {exact_below_any} comparisons"
        )
    if invalid_count or duplicate_count or wrong_private_count or score_mismatch_count:
        raise RuntimeError(
            "greedy diagnostic contract failure: "
            f"invalid={invalid_count}, duplicate={duplicate_count}, "
            f"wrong_private={wrong_private_count}, "
            f"score_mismatch={score_mismatch_count}"
        )

    canonical_idle = int((canonical.selected_columns >= CANDIDATES).sum().item())
    reverse_idle = int((reverse.selected_columns >= CANDIDATES).sum().item())
    assignment_changes = (
        all_columns != all_columns[0:1]
    ).any(dim=2).any(dim=0)
    score_changes = ~torch.isclose(
        all_scores,
        all_scores[0:1],
        rtol=tolerance,
        atol=tolerance,
    ).all(dim=0)
    return {
        "device": str(device),
        "batch_size": environments,
        "robot_count": ROBOTS,
        "candidate_count": CANDIDATES,
        "column_count": COLUMNS,
        "robot_order_count": len(ORDERS),
        "canonical_order": list(CANONICAL_ORDER),
        "reverse_order": list(REVERSE_ORDER),
        "canonical_greedy_mean_utility": float(canonical.total_utility.mean()),
        "reverse_greedy_mean_utility": float(reverse.total_utility.mean()),
        "exact_mean_utility": float(exact_result.total_utility.mean()),
        "canonical_mean_exact_gap": float(canonical_gap.mean()),
        "canonical_maximum_exact_gap": float(canonical_gap.max()),
        "reverse_mean_exact_gap": float(reverse_gap.mean()),
        "fraction_canonical_greedy_equals_exact": float(
            torch.isclose(
                canonical.total_utility,
                exact_result.total_utility,
                rtol=tolerance,
                atol=tolerance,
            ).to(torch.float64).mean()
        ),
        "fraction_reverse_greedy_equals_exact": float(
            torch.isclose(
                reverse.total_utility,
                exact_result.total_utility,
                rtol=tolerance,
                atol=tolerance,
            ).to(torch.float64).mean()
        ),
        "fraction_best_of_24_greedy_orders_equals_exact": float(
            torch.isclose(
                best_scores,
                exact_result.total_utility,
                rtol=tolerance,
                atol=tolerance,
            ).to(torch.float64).mean()
        ),
        "fraction_environments_assignment_changes_across_orders": float(
            assignment_changes.to(torch.float64).mean()
        ),
        "fraction_environments_score_changes_across_orders": float(
            score_changes.to(torch.float64).mean()
        ),
        "mean_best_minus_worst_greedy_score": float(
            (best_scores - worst_scores).mean()
        ),
        "maximum_best_minus_worst_greedy_score": float(
            (best_scores - worst_scores).max()
        ),
        "canonical_real_selection_count": environments * ROBOTS - canonical_idle,
        "canonical_idle_selection_count": canonical_idle,
        "reverse_real_selection_count": environments * ROBOTS - reverse_idle,
        "reverse_idle_selection_count": reverse_idle,
        "invalid_selection_count": invalid_count,
        "duplicate_column_count": duplicate_count,
        "wrong_private_idle_count": wrong_private_count,
        "gathered_score_mismatch_count": score_mismatch_count,
        "exact_below_greedy_count": exact_below_any,
        "canonical_latency_ms": canonical_ms,
        "reverse_latency_ms": reverse_ms,
        "all_24_orders_latency_ms": all_orders_ms,
        "exact_solver_latency_ms": exact_ms,
    }


def main() -> int:
    greedy = _load("_task011_greedy_diagnostic", GREEDY_PATH)
    exact = _load("_task011_exact_diagnostic", EXACT_PATH)
    devices = [
        _device_diagnostic(
            greedy, exact, device=torch.device("cpu"), environments=512
        )
    ]
    if torch.cuda.is_available():
        devices.append(
            _device_diagnostic(
                greedy, exact, device=torch.device("cuda:0"), environments=4096
            )
        )
    payload = {
        "seed": SEED,
        "python_version": platform.python_version(),
        "pytorch_version": torch.__version__,
        "cuda_available": torch.cuda.is_available(),
        "cuda_device": (
            torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
        ),
        "torch_num_threads": torch.get_num_threads(),
        "torch_num_interop_threads": torch.get_num_interop_threads(),
        "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
        "MKL_NUM_THREADS": os.environ.get("MKL_NUM_THREADS"),
        "devices": devices,
    }
    print(json.dumps(payload, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
