"""Exhaustive TASK-011 parity against an independent sequential CPU reference."""

from __future__ import annotations

import importlib.util
from itertools import permutations, product
from pathlib import Path
import sys
import unittest

import torch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GREEDY_PATH = PROJECT_ROOT / "isaac_marl" / "goal_assignment" / "greedy_sequential.py"
EXACT_PATH = PROJECT_ROOT / "isaac_marl" / "goal_assignment" / "exact_matching.py"


def _load_module(name: str, path: Path):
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


G = _load_module("_task011_greedy_sequential_exhaustive", GREEDY_PATH)
X = _load_module("_task011_exact_matching_exhaustive", EXACT_PATH)


def sequential_reference_values(
    utility_values: tuple[int, ...],
    mask_values: tuple[bool, ...],
    robot_order: tuple[int, ...],
    *,
    robots: int,
    columns: int,
) -> tuple[tuple[int, ...] | None, int | None, int | None]:
    """Return assignment, score, and failure position without production code."""

    assignment = [-1] * robots
    claimed: set[int] = set()
    for position, robot in enumerate(robot_order):
        available = [
            column
            for column in range(columns)
            if mask_values[robot * columns + column] and column not in claimed
        ]
        if not available:
            return None, None, position
        maximum = max(
            utility_values[robot * columns + column] for column in available
        )
        selected = min(
            column
            for column in available
            if utility_values[robot * columns + column] == maximum
        )
        assignment[robot] = selected
        claimed.add(selected)
    score = sum(
        utility_values[robot * columns + column]
        for robot, column in enumerate(assignment)
    )
    return tuple(assignment), score, None


def globally_feasible(
    mask_values: tuple[bool, ...], robots: int, columns: int
) -> bool:
    return any(
        all(
            mask_values[robot * columns + column]
            for robot, column in enumerate(assignment)
        )
        for assignment in permutations(range(columns), robots)
    )


class ExhaustiveGreedySequentialTests(unittest.TestCase):
    def test_all_93312_order_specific_combinations(self) -> None:
        robots, columns = 2, 3
        utility_matrices = list(product((-1, 0, 1), repeat=robots * columns))
        masks = list(product((False, True), repeat=robots * columns))
        orders = ((0, 1), (1, 0))

        global_mask_indices = [
            index
            for index, mask_values in enumerate(masks)
            if globally_feasible(mask_values, robots, columns)
        ]
        exact_utilities = torch.tensor(
            [
                utility_values
                for utility_values in utility_matrices
                for _ in global_mask_indices
            ],
            dtype=torch.float64,
        ).reshape(-1, robots, columns)
        exact_masks = torch.tensor(
            [
                masks[mask_index]
                for _ in utility_matrices
                for mask_index in global_mask_indices
            ],
            dtype=torch.bool,
        ).reshape(-1, robots, columns)
        exact_result = X.solve_exact_max_weight_matching(exact_utilities, exact_masks)
        exact_scores = exact_result.total_utility.reshape(
            len(utility_matrices), len(global_mask_indices)
        )
        global_mask_position = {
            mask_index: position
            for position, mask_index in enumerate(global_mask_indices)
        }

        feasible_count = 0
        infeasible_count = 0
        selected_column_mismatch = 0
        score_mismatch = 0
        invalid_selection = 0
        duplicate_selection = 0
        exact_below_greedy = 0
        greedy_infeasible_global_feasible = 0

        for order in orders:
            feasible_rows: list[tuple[int, int, tuple[int, ...], int]] = []
            infeasible_groups: dict[tuple[int, bool], list[tuple[int, int]]] = {}
            for utility_index, utility_values in enumerate(utility_matrices):
                for mask_index, mask_values in enumerate(masks):
                    expected, expected_score, failure_position = (
                        sequential_reference_values(
                            utility_values,
                            mask_values,
                            order,
                            robots=robots,
                            columns=columns,
                        )
                    )
                    if expected is None:
                        infeasible_count += 1
                        if mask_index in global_mask_position:
                            greedy_infeasible_global_feasible += 1
                        initially_empty = any(
                            not any(
                                mask_values[
                                    robot * columns : (robot + 1) * columns
                                ]
                            )
                            for robot in range(robots)
                        )
                        key = (int(failure_position), initially_empty)
                        infeasible_groups.setdefault(key, []).append(
                            (utility_index, mask_index)
                        )
                    else:
                        feasible_count += 1
                        assert expected_score is not None
                        feasible_rows.append(
                            (utility_index, mask_index, expected, expected_score)
                        )

            utilities = torch.tensor(
                [utility_matrices[u] for u, _, _, _ in feasible_rows],
                dtype=torch.float64,
            ).reshape(-1, robots, columns)
            valid_mask = torch.tensor(
                [masks[m] for _, m, _, _ in feasible_rows], dtype=torch.bool
            ).reshape(-1, robots, columns)
            production = G.solve_greedy_sequential_matching(
                utilities, valid_mask, robot_order=order
            )
            expected_columns = torch.tensor(
                [expected for _, _, expected, _ in feasible_rows],
                dtype=torch.int64,
            )
            expected_scores = torch.tensor(
                [score for _, _, _, score in feasible_rows], dtype=torch.float64
            )
            selected_column_mismatch += int(
                (production.selected_columns != expected_columns).any(dim=1).sum()
            )
            score_mismatch += int(
                (production.total_utility != expected_scores).sum()
            )
            selected_valid = valid_mask.gather(
                2, production.selected_columns.unsqueeze(2)
            ).squeeze(2)
            invalid_selection += int((~selected_valid.all(dim=1)).sum())
            duplicate_selection += int(
                (
                    production.selected_columns[:, 0]
                    == production.selected_columns[:, 1]
                ).sum()
            )
            expected_exact = torch.tensor(
                [
                    exact_scores[u, global_mask_position[m]]
                    for u, m, _, _ in feasible_rows
                ],
                dtype=torch.float64,
            )
            exact_below_greedy += int(
                (expected_exact < production.total_utility).sum()
            )

            for (failure_position, initially_empty), rows in infeasible_groups.items():
                failing_utilities = torch.tensor(
                    [utility_matrices[u] for u, _ in rows], dtype=torch.float64
                ).reshape(-1, robots, columns)
                failing_masks = torch.tensor(
                    [masks[m] for _, m in rows], dtype=torch.bool
                ).reshape(-1, robots, columns)
                with self.assertRaisesRegex(
                    G.InfeasibleGreedySequentialError,
                    rf"position={failure_position}.*failing batch indices",
                ):
                    G.solve_greedy_sequential_matching(
                        failing_utilities, failing_masks, robot_order=order
                    )
                self.assertIsInstance(initially_empty, bool)

        total = len(utility_matrices) * len(masks) * len(orders)
        print(
            "EXHAUSTIVE_GREEDY "
            f"total_order_specific_combinations={total} "
            f"feasible_count={feasible_count} "
            f"order_specific_infeasible_count={infeasible_count} "
            f"greedy_infeasible_global_feasible={greedy_infeasible_global_feasible} "
            f"selected_column_mismatch={selected_column_mismatch} "
            f"score_mismatch={score_mismatch} "
            f"invalid_selection={invalid_selection} "
            f"duplicate_selection={duplicate_selection} "
            f"exact_below_greedy={exact_below_greedy}"
        )
        self.assertEqual(total, 93_312)
        self.assertEqual(feasible_count + infeasible_count, total)
        self.assertEqual(selected_column_mismatch, 0)
        self.assertEqual(score_mismatch, 0)
        self.assertEqual(invalid_selection, 0)
        self.assertEqual(duplicate_selection, 0)
        self.assertEqual(exact_below_greedy, 0)


if __name__ == "__main__":
    unittest.main()
