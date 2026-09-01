"""Exhaustive small-case parity against an independent factorial CPU oracle."""

from __future__ import annotations

import importlib.util
from itertools import permutations, product
from pathlib import Path
import sys
import unittest

import torch


SOLVER_PATH = (
    Path(__file__).resolve().parents[1]
    / "isaac_marl"
    / "goal_assignment"
    / "exact_matching.py"
)
MODULE_NAME = "_task004_exact_matching_exhaustive"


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


S = _load_solver()


def brute_force_values(
    utility_values: tuple[int, ...],
    mask_values: tuple[bool, ...],
    robots: int,
    columns: int,
) -> tuple[int | None, list[tuple[int, ...]]]:
    """Enumerate all injective assignments without using production DP state."""

    best: int | None = None
    optimal: list[tuple[int, ...]] = []
    for assignment in permutations(range(columns), robots):
        if not all(
            mask_values[robot * columns + column]
            for robot, column in enumerate(assignment)
        ):
            continue
        score = sum(
            utility_values[robot * columns + column]
            for robot, column in enumerate(assignment)
        )
        if best is None or score > best:
            best = score
            optimal = [assignment]
        elif score == best:
            optimal.append(assignment)
    return best, optimal


class ExhaustiveExactMatchingTests(unittest.TestCase):
    """Cover the two required exhaustive families without reducing cases."""

    @classmethod
    def tearDownClass(cls) -> None:
        sys.modules.pop(MODULE_NAME, None)

    @staticmethod
    def _assert_infeasible_mask_rejected(
        mask_values: tuple[bool, ...],
        robots: int,
        columns: int,
    ) -> None:
        utilities = torch.zeros((1, robots, columns), dtype=torch.float64)
        mask = torch.tensor(mask_values, dtype=torch.bool).reshape(
            1,
            robots,
            columns,
        )
        row_nonempty = mask.any(dim=2).all()
        expected = S.InfeasibleMatchingError if bool(row_nonempty) else S.MatchingInputError
        with unittest.TestCase().assertRaises(expected):
            S.solve_exact_max_weight_matching(utilities, mask)

    def test_exhaustive_family_1_all_46656_combinations(self) -> None:
        robots, columns = 2, 3
        utility_matrices = list(product((-1, 0, 1), repeat=robots * columns))
        masks = list(product((False, True), repeat=robots * columns))
        zero_utilities = (0,) * (robots * columns)
        feasible_masks: list[tuple[bool, ...]] = []
        infeasible_masks: list[tuple[bool, ...]] = []
        for mask_values in masks:
            best, _ = brute_force_values(
                zero_utilities,
                mask_values,
                robots,
                columns,
            )
            if best is None:
                infeasible_masks.append(mask_values)
            else:
                feasible_masks.append(mask_values)

        for mask_values in infeasible_masks:
            self._assert_infeasible_mask_rejected(mask_values, robots, columns)

        batch_utilities: list[tuple[int, ...]] = []
        batch_masks: list[tuple[bool, ...]] = []
        for mask_values in feasible_masks:
            for utility_values in utility_matrices:
                batch_utilities.append(utility_values)
                batch_masks.append(mask_values)

        utilities = torch.tensor(batch_utilities, dtype=torch.float64).reshape(
            -1,
            robots,
            columns,
        )
        valid_mask = torch.tensor(batch_masks, dtype=torch.bool).reshape(
            -1,
            robots,
            columns,
        )
        result = S.solve_exact_max_weight_matching(utilities, valid_mask)
        selected_rows = result.selected_columns.tolist()
        total_rows = result.total_utility.tolist()

        score_mismatches = 0
        invalid_assignments = 0
        non_optimal_assignments = 0
        for index, (utility_values, mask_values) in enumerate(
            zip(batch_utilities, batch_masks, strict=True)
        ):
            best, optimal = brute_force_values(
                utility_values,
                mask_values,
                robots,
                columns,
            )
            assignment = tuple(selected_rows[index])
            if total_rows[index] != best:
                score_mismatches += 1
            if len(set(assignment)) != robots or not all(
                mask_values[robot * columns + column]
                for robot, column in enumerate(assignment)
            ):
                invalid_assignments += 1
            if assignment not in optimal:
                non_optimal_assignments += 1

        total_combinations = len(utility_matrices) * len(masks)
        print(
            "EXHAUSTIVE_FAMILY1 "
            f"total_combinations={total_combinations} "
            f"feasible_combinations={len(batch_utilities)} "
            f"infeasible_masks={len(infeasible_masks)} "
            f"score_mismatches={score_mismatches} "
            f"invalid_assignments={invalid_assignments} "
            f"non_optimal_assignments={non_optimal_assignments}"
        )
        self.assertEqual(total_combinations, 46656)
        self.assertEqual(
            len(batch_utilities) + len(infeasible_masks) * len(utility_matrices),
            total_combinations,
        )
        self.assertEqual(score_mismatches, 0)
        self.assertEqual(invalid_assignments, 0)
        self.assertEqual(non_optimal_assignments, 0)

    def test_exhaustive_family_2_all_512_masks_three_patterns(self) -> None:
        robots, columns = 3, 3
        masks = list(product((False, True), repeat=robots * columns))
        patterns = (
            tuple(1 << index for index in range(robots * columns)),
            (0,) * (robots * columns),
            tuple(-(1 << index) for index in range(robots * columns)),
        )
        feasible_masks: list[tuple[bool, ...]] = []
        infeasible_masks: list[tuple[bool, ...]] = []
        for mask_values in masks:
            best, _ = brute_force_values(
                patterns[1],
                mask_values,
                robots,
                columns,
            )
            if best is None:
                infeasible_masks.append(mask_values)
            else:
                feasible_masks.append(mask_values)

        for mask_values in infeasible_masks:
            self._assert_infeasible_mask_rejected(mask_values, robots, columns)

        batch_utilities: list[tuple[int, ...]] = []
        batch_masks: list[tuple[bool, ...]] = []
        for mask_values in feasible_masks:
            for utility_values in patterns:
                batch_utilities.append(utility_values)
                batch_masks.append(mask_values)

        utilities = torch.tensor(batch_utilities, dtype=torch.float64).reshape(
            -1,
            robots,
            columns,
        )
        valid_mask = torch.tensor(batch_masks, dtype=torch.bool).reshape(
            -1,
            robots,
            columns,
        )
        result = S.solve_exact_max_weight_matching(utilities, valid_mask)
        selected_rows = result.selected_columns.tolist()
        total_rows = result.total_utility.tolist()
        score_mismatches = 0
        invalid_assignments = 0
        non_optimal_assignments = 0
        for index, (utility_values, mask_values) in enumerate(
            zip(batch_utilities, batch_masks, strict=True)
        ):
            best, optimal = brute_force_values(
                utility_values,
                mask_values,
                robots,
                columns,
            )
            assignment = tuple(selected_rows[index])
            if total_rows[index] != best:
                score_mismatches += 1
            if len(set(assignment)) != robots or not all(
                mask_values[robot * columns + column]
                for robot, column in enumerate(assignment)
            ):
                invalid_assignments += 1
            if assignment not in optimal:
                non_optimal_assignments += 1

        total_pattern_mask_combinations = len(masks) * len(patterns)
        print(
            "EXHAUSTIVE_FAMILY2 "
            f"masks={len(masks)} patterns={len(patterns)} "
            f"total_pattern_mask_combinations={total_pattern_mask_combinations} "
            f"feasible_combinations={len(batch_utilities)} "
            f"infeasible_masks={len(infeasible_masks)} "
            f"score_mismatches={score_mismatches} "
            f"invalid_assignments={invalid_assignments} "
            f"non_optimal_assignments={non_optimal_assignments}"
        )
        self.assertEqual(len(masks), 512)
        self.assertEqual(total_pattern_mask_combinations, 1536)
        self.assertEqual(score_mismatches, 0)
        self.assertEqual(invalid_assignments, 0)
        self.assertEqual(non_optimal_assignments, 0)


if __name__ == "__main__":
    unittest.main()
