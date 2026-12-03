"""Unit and seeded-oracle tests for the exact matching solver."""

from __future__ import annotations

import ast
import importlib.util
from itertools import permutations
import math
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
MODULE_NAME = "_task004_exact_matching_unit"


def _load_solver():
    """Load only the solver file, avoiding top-level Gym registration."""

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


def brute_force_cpu_oracle(
    utilities: torch.Tensor,
    valid_mask: torch.Tensor,
) -> tuple[float | None, list[tuple[int, ...]]]:
    """Enumerate injective assignments independently on CPU."""

    if utilities.device.type != "cpu" or valid_mask.device.type != "cpu":
        raise ValueError("the independent oracle accepts CPU tensors only")
    rows = utilities.tolist()
    mask = valid_mask.tolist()
    robots = len(rows)
    columns = len(rows[0])
    best: float | None = None
    optimal: list[tuple[int, ...]] = []
    for assignment in permutations(range(columns), robots):
        if not all(mask[robot][column] for robot, column in enumerate(assignment)):
            continue
        score = sum(rows[robot][column] for robot, column in enumerate(assignment))
        if best is None or score > best:
            best = score
            optimal = [assignment]
        elif score == best:
            optimal.append(assignment)
    return best, optimal


class ExactMatchingBasicTests(unittest.TestCase):
    """Verify basic optimality, result contracts, masks, and ties."""

    @classmethod
    def tearDownClass(cls) -> None:
        sys.modules.pop(MODULE_NAME, None)

    def assert_valid_result(
        self,
        utilities: torch.Tensor,
        valid_mask: torch.Tensor,
    ):
        result = S.solve_exact_max_weight_matching(utilities, valid_mask)
        environments, robots, _ = utilities.shape
        self.assertEqual(result.selected_columns.shape, (environments, robots))
        self.assertEqual(result.selected_columns.dtype, torch.int64)
        self.assertEqual(result.selected_columns.device, utilities.device)
        self.assertEqual(result.total_utility.shape, (environments,))
        self.assertEqual(result.total_utility.dtype, utilities.dtype)
        self.assertEqual(result.total_utility.device, utilities.device)
        selected_valid = valid_mask.gather(
            2,
            result.selected_columns.unsqueeze(2),
        ).squeeze(2)
        self.assertTrue(bool(selected_valid.all()))
        sorted_columns = result.selected_columns.sort(dim=1).values
        if robots > 1:
            self.assertFalse(
                bool((sorted_columns[:, 1:] == sorted_columns[:, :-1]).any())
            )
        gathered = utilities.gather(
            2,
            result.selected_columns.unsqueeze(2),
        ).squeeze(2).sum(dim=1)
        self.assertTrue(torch.equal(result.total_utility, gathered))
        self.assertFalse(result.selected_columns.requires_grad)
        self.assertFalse(result.total_utility.requires_grad)
        return result

    def assert_oracle_optimal(
        self,
        utilities: torch.Tensor,
        valid_mask: torch.Tensor,
    ):
        result = self.assert_valid_result(utilities, valid_mask)
        for batch in range(utilities.shape[0]):
            best, optimal = brute_force_cpu_oracle(
                utilities[batch],
                valid_mask[batch],
            )
            self.assertIsNotNone(best)
            self.assertTrue(
                math.isclose(
                    float(result.total_utility[batch]),
                    float(best),
                    rel_tol=1e-6,
                    abs_tol=1e-6,
                )
            )
            self.assertIn(tuple(result.selected_columns[batch].tolist()), optimal)
        return result

    def test_one_robot_one_valid_column(self) -> None:
        utilities = torch.tensor([[[3.5]]], dtype=torch.float32)
        result = self.assert_oracle_optimal(utilities, torch.ones_like(utilities, dtype=torch.bool))
        self.assertEqual(result.selected_columns.tolist(), [[0]])

    def test_one_robot_several_columns(self) -> None:
        utilities = torch.tensor([[[-2.0, 4.0, 1.0]]], dtype=torch.float64)
        result = self.assert_oracle_optimal(utilities, torch.ones_like(utilities, dtype=torch.bool))
        self.assertEqual(result.selected_columns.tolist(), [[1]])

    def test_two_robots_obvious_unique_optimum(self) -> None:
        utilities = torch.tensor([[[9.0, 1.0], [2.0, 8.0]]])
        result = self.assert_oracle_optimal(utilities, torch.ones_like(utilities, dtype=torch.bool))
        self.assertEqual(result.selected_columns.tolist(), [[0, 1]])

    def test_four_robots_unique_nontrivial_optimum(self) -> None:
        utilities = torch.tensor(
            [[
                [1.0, 12.0, 0.0, 2.0, 3.0, 4.0],
                [2.0, 1.0, 13.0, 0.0, 4.0, 3.0],
                [14.0, 2.0, 1.0, 3.0, 0.0, 4.0],
                [0.0, 3.0, 2.0, 15.0, 4.0, 1.0],
            ]],
            dtype=torch.float64,
        )
        result = self.assert_oracle_optimal(utilities, torch.ones_like(utilities, dtype=torch.bool))
        self.assertEqual(result.selected_columns.tolist(), [[1, 2, 0, 3]])

    def test_all_utilities_negative(self) -> None:
        utilities = torch.tensor([[[-1.0, -9.0, -4.0], [-3.0, -2.0, -8.0]]])
        self.assert_oracle_optimal(utilities, torch.ones_like(utilities, dtype=torch.bool))

    def test_zero_utilities_multiple_optima_are_deterministic(self) -> None:
        utilities = torch.zeros((3, 3, 5), dtype=torch.float32)
        mask = torch.ones_like(utilities, dtype=torch.bool)
        first = self.assert_valid_result(utilities, mask)
        second = S.solve_exact_max_weight_matching(utilities, mask)
        self.assertTrue(torch.equal(first.selected_columns, second.selected_columns))
        self.assertTrue(
            torch.equal(
                first.selected_columns,
                first.selected_columns[0:1].expand_as(first.selected_columns),
            )
        )
        best, optimal = brute_force_cpu_oracle(utilities[0], mask[0])
        self.assertEqual(best, 0.0)
        self.assertIn(tuple(first.selected_columns[0].tolist()), optimal)

    def test_mixed_positive_negative_and_extra_columns(self) -> None:
        utilities = torch.tensor(
            [[[-5.0, 7.0, -2.0, 0.0], [6.0, -4.0, 1.0, -3.0]]]
        )
        result = self.assert_oracle_optimal(utilities, torch.ones_like(utilities, dtype=torch.bool))
        self.assertEqual(result.selected_columns.tolist(), [[1, 0]])

    def test_valid_column_can_remain_optimally_unused(self) -> None:
        utilities = torch.tensor([[[10.0, 0.0, -50.0], [0.0, 9.0, -60.0]]])
        result = self.assert_oracle_optimal(utilities, torch.ones_like(utilities, dtype=torch.bool))
        self.assertNotIn(2, result.selected_columns[0].tolist())

    def test_invalid_high_utility_edges_are_never_selected(self) -> None:
        utilities = torch.tensor([[[1000.0, 4.0], [3.0, 1000.0]]])
        mask = torch.tensor([[[False, True], [True, False]]])
        result = self.assert_oracle_optimal(utilities, mask)
        self.assertEqual(result.selected_columns.tolist(), [[1, 0]])

    def test_nonfinite_invalid_edges_are_ignored(self) -> None:
        utilities = torch.tensor(
            [[[float("nan"), 4.0, float("inf")], [3.0, float("-inf"), 2.0]]]
        )
        mask = torch.tensor([[[False, True, False], [True, False, True]]])
        result = self.assert_valid_result(utilities, mask)
        self.assertEqual(result.selected_columns.tolist(), [[1, 0]])

    def test_valid_nonfinite_edges_are_rejected(self) -> None:
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                utilities = torch.tensor([[[value]]], dtype=torch.float32)
                with self.assertRaisesRegex(S.MatchingInputError, "finite"):
                    S.solve_exact_max_weight_matching(
                        utilities,
                        torch.ones_like(utilities, dtype=torch.bool),
                    )

    def test_robot_without_valid_edge_is_rejected(self) -> None:
        utilities = torch.zeros((1, 2, 2))
        mask = torch.tensor([[[True, False], [False, False]]])
        with self.assertRaisesRegex(S.MatchingInputError, "\[0, 1\]"):
            S.solve_exact_max_weight_matching(utilities, mask)

    def test_global_infeasibility_is_rejected_with_batch_indices(self) -> None:
        utilities = torch.zeros((3, 2, 2))
        mask = torch.ones_like(utilities, dtype=torch.bool)
        mask[1] = torch.tensor([[True, False], [True, False]])
        with self.assertRaisesRegex(S.InfeasibleMatchingError, "\[1\]"):
            S.solve_exact_max_weight_matching(utilities, mask)

    def test_noncontiguous_inputs_are_supported(self) -> None:
        base = torch.tensor(
            [[
                [9.0, -1.0, 1.0, -1.0, 0.0, -1.0],
                [2.0, -1.0, 8.0, -1.0, 0.0, -1.0],
            ]]
        )
        utilities = base[..., ::2]
        mask_base = torch.ones_like(base, dtype=torch.bool)
        valid_mask = mask_base[..., ::2]
        self.assertFalse(utilities.is_contiguous())
        self.assertFalse(valid_mask.is_contiguous())
        self.assert_oracle_optimal(utilities, valid_mask)

    def test_requires_grad_input_returns_discrete_diagnostics_without_grad(self) -> None:
        utilities = torch.tensor(
            [[[5.0, 1.0], [2.0, 4.0]]],
            requires_grad=True,
        )
        result = self.assert_valid_result(
            utilities,
            torch.ones_like(utilities, dtype=torch.bool),
        )
        self.assertFalse(result.total_utility.requires_grad)


class ExactMatchingInputContractTests(unittest.TestCase):
    """Exercise every declared input-contract rejection."""

    def test_non_tensor_inputs_are_rejected(self) -> None:
        with self.assertRaisesRegex(S.MatchingInputError, "utilities"):
            S.solve_exact_max_weight_matching([], torch.ones((1, 1, 1), dtype=torch.bool))
        with self.assertRaisesRegex(S.MatchingInputError, "valid_mask"):
            S.solve_exact_max_weight_matching(torch.ones((1, 1, 1)), [])

    def test_rank_two_utilities_are_rejected(self) -> None:
        with self.assertRaisesRegex(S.MatchingInputError, "rank 3"):
            S.solve_exact_max_weight_matching(torch.ones((2, 2)), torch.ones((2, 2), dtype=torch.bool))

    def test_shape_mismatch_is_rejected(self) -> None:
        with self.assertRaisesRegex(S.MatchingInputError, "shape"):
            S.solve_exact_max_weight_matching(
                torch.ones((1, 2, 2)),
                torch.ones((1, 2, 3), dtype=torch.bool),
            )

    def test_non_boolean_mask_is_rejected(self) -> None:
        with self.assertRaisesRegex(S.MatchingInputError, "torch.bool"):
            S.solve_exact_max_weight_matching(torch.ones((1, 1, 1)), torch.ones((1, 1, 1)))

    def test_unsupported_utility_dtypes_are_rejected(self) -> None:
        for dtype in (torch.int64, torch.float16, torch.bfloat16):
            with self.subTest(dtype=dtype):
                utilities = torch.ones((1, 1, 1), dtype=dtype)
                with self.assertRaisesRegex(S.MatchingInputError, str(dtype).replace("torch.", "")):
                    S.solve_exact_max_weight_matching(
                        utilities,
                        torch.ones_like(utilities, dtype=torch.bool),
                    )

    def test_empty_batch_robot_and_column_dimensions_are_rejected(self) -> None:
        shapes = ((0, 1, 1), (1, 0, 1), (1, 1, 0))
        for shape in shapes:
            with self.subTest(shape=shape):
                utilities = torch.empty(shape)
                with self.assertRaises(S.MatchingInputError):
                    S.solve_exact_max_weight_matching(
                        utilities,
                        torch.ones_like(utilities, dtype=torch.bool),
                    )

    def test_fewer_columns_than_robots_is_rejected(self) -> None:
        utilities = torch.ones((1, 3, 2))
        with self.assertRaisesRegex(S.MatchingInputError, "M must be >= robot count R"):
            S.solve_exact_max_weight_matching(
                utilities,
                torch.ones_like(utilities, dtype=torch.bool),
            )

    def test_max_robots_contract_and_capacity_are_enforced(self) -> None:
        utilities = torch.ones((1, 2, 2))
        mask = torch.ones_like(utilities, dtype=torch.bool)
        for value in (0, True, 1.5):
            with self.subTest(max_robots=value):
                with self.assertRaises(S.MatchingInputError):
                    S.solve_exact_max_weight_matching(
                        utilities,
                        mask,
                        max_robots=value,
                    )
        with self.assertRaisesRegex(S.MatchingProblemTooLargeError, "R=2"):
            S.solve_exact_max_weight_matching(utilities, mask, max_robots=1)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_device_mismatch_is_rejected(self) -> None:
        utilities = torch.ones((1, 1, 1), device="cpu")
        mask = torch.ones((1, 1, 1), dtype=torch.bool, device="cuda")
        with self.assertRaisesRegex(S.MatchingInputError, "same device"):
            S.solve_exact_max_weight_matching(utilities, mask)


class ExactMatchingArchitectureTests(unittest.TestCase):
    """Prove generic compatibility with shared real and private-IDLE columns."""

    @staticmethod
    def private_idle_mask() -> torch.Tensor:
        robots, candidates = 4, 3
        mask = torch.zeros((1, robots, candidates + robots), dtype=torch.bool)
        mask[:, :, :candidates] = True
        for robot in range(robots):
            mask[:, robot, candidates + robot] = True
        return mask

    def test_all_robots_can_use_their_own_private_idle_columns(self) -> None:
        utilities = torch.full((1, 4, 7), -10.0)
        for robot in range(4):
            utilities[0, robot, 3 + robot] = 0.0
        mask = self.private_idle_mask()
        result = S.solve_exact_max_weight_matching(utilities, mask)
        self.assertEqual(result.selected_columns.tolist(), [[3, 4, 5, 6]])
        for robot, column in enumerate(result.selected_columns[0].tolist()):
            self.assertEqual(column, 3 + robot)

    def test_mixed_real_and_private_idle_assignment_is_exact(self) -> None:
        utilities = torch.full((1, 4, 7), -20.0)
        utilities[0, :, :3] = torch.tensor(
            [
                [12.0, 1.0, 0.0],
                [1.0, 11.0, 0.0],
                [-3.0, -4.0, -5.0],
                [0.0, 1.0, 10.0],
            ]
        )
        for robot in range(4):
            utilities[0, robot, 3 + robot] = 0.0
        mask = self.private_idle_mask()
        result = S.solve_exact_max_weight_matching(utilities, mask)
        self.assertEqual(result.selected_columns.tolist(), [[0, 1, 5, 2]])
        selected = result.selected_columns[0].tolist()
        self.assertEqual(len(set(column for column in selected if column < 3)), 3)
        for robot, column in enumerate(selected):
            if column >= 3:
                self.assertEqual(column, 3 + robot)


class ExactMatchingDeviceAndRandomTests(unittest.TestCase):
    """Check CPU dtypes, CUDA parity, and seeded brute-force parity."""

    def test_cpu_float32_and_float64_stay_on_cpu(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                utilities = torch.tensor(
                    [[[7.0, 1.0, 0.0], [2.0, 6.0, 3.0]]],
                    dtype=dtype,
                )
                result = S.solve_exact_max_weight_matching(
                    utilities,
                    torch.ones_like(utilities, dtype=torch.bool),
                )
                self.assertEqual(result.selected_columns.device.type, "cpu")
                self.assertEqual(result.total_utility.device.type, "cpu")
                self.assertEqual(result.total_utility.dtype, dtype)
                best, optimal = brute_force_cpu_oracle(
                    utilities[0],
                    torch.ones_like(utilities[0], dtype=torch.bool),
                )
                self.assertEqual(float(result.total_utility[0]), best)
                self.assertIn(tuple(result.selected_columns[0].tolist()), optimal)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_device_and_unique_optimum_match_cpu(self) -> None:
        utilities_cpu = torch.tensor(
            [[
                [100.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
                [7.0, 90.0, 8.0, 9.0, 10.0, 11.0, 12.0],
                [13.0, 14.0, 80.0, 15.0, 16.0, 17.0, 18.0],
                [19.0, 20.0, 21.0, 70.0, 22.0, 23.0, 24.0],
            ]],
            dtype=torch.float64,
        )
        mask_cpu = torch.ones_like(utilities_cpu, dtype=torch.bool)
        best, optimal = brute_force_cpu_oracle(utilities_cpu[0], mask_cpu[0])
        self.assertEqual(len(optimal), 1)
        cpu_result = S.solve_exact_max_weight_matching(utilities_cpu, mask_cpu)
        utilities_cuda = utilities_cpu.cuda()
        mask_cuda = mask_cpu.cuda()
        cuda_result = S.solve_exact_max_weight_matching(utilities_cuda, mask_cuda)
        self.assertEqual(cuda_result.selected_columns.device.type, "cuda")
        self.assertEqual(cuda_result.total_utility.device.type, "cuda")
        self.assertEqual(float(cuda_result.total_utility.cpu()[0]), best)
        self.assertTrue(
            torch.equal(cpu_result.selected_columns, cuda_result.selected_columns.cpu())
        )

    def test_seeded_random_oracle_parity(self) -> None:
        seed = 2026071604
        generator = torch.Generator(device="cpu").manual_seed(seed)
        cases = 0
        mismatches = 0
        for robots in (1, 2, 3, 4):
            for columns in (robots, robots + 1, robots + 3, robots + 5):
                for dtype in (torch.float32, torch.float64):
                    for sign in ("negative", "positive", "mixed"):
                        for density in (0.35, 0.85):
                            raw = torch.randn(
                                (robots, columns),
                                generator=generator,
                                dtype=dtype,
                            )
                            if sign == "negative":
                                utilities = -raw.abs() - 0.125
                            elif sign == "positive":
                                utilities = raw.abs() + 0.125
                            else:
                                utilities = raw
                            mask = torch.rand(
                                (robots, columns),
                                generator=generator,
                            ) < density
                            mask[torch.arange(robots), torch.arange(robots)] = True
                            best, optimal = brute_force_cpu_oracle(utilities, mask)
                            self.assertIsNotNone(best)
                            result = S.solve_exact_max_weight_matching(
                                utilities.unsqueeze(0),
                                mask.unsqueeze(0),
                            )
                            assignment = tuple(result.selected_columns[0].tolist())
                            tolerance = 1e-5 if dtype == torch.float32 else 1e-12
                            if not math.isclose(
                                float(result.total_utility[0]),
                                float(best),
                                rel_tol=tolerance,
                                abs_tol=tolerance,
                            ) or assignment not in optimal:
                                mismatches += 1
                            cases += 1
        print(
            "RANDOM_ORACLE "
            f"seed={seed} cases={cases} mismatches={mismatches}"
        )
        self.assertEqual(cases, 192)
        self.assertEqual(mismatches, 0)


class ExactMatchingStructureTests(unittest.TestCase):
    """Enforce the production algorithm and dependency structure statically."""

    def test_no_forbidden_dependency_factorial_or_batch_loop(self) -> None:
        source = SOLVER_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(SOLVER_PATH))
        forbidden_imports = {"scipy", "numpy", "networkx", "marl_explore", "environment"}
        imports: list[str] = []
        calls: list[str] = []
        loop_targets: list[str] = []

        def qualified(node) -> str:
            parts: list[str] = []
            while isinstance(node, ast.Attribute):
                parts.append(node.attr)
                node = node.value
            if isinstance(node, ast.Name):
                parts.append(node.id)
            return ".".join(reversed(parts))

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append(node.module or "")
            elif isinstance(node, ast.Call):
                calls.append(qualified(node.func))
            elif isinstance(node, ast.For):
                loop_targets.append(qualified(node.target))

        self.assertFalse(
            any(name.split(".", 1)[0] in forbidden_imports for name in imports)
        )
        self.assertNotIn("linear_sum_assignment", source)
        self.assertNotIn("permutations", source)
        self.assertFalse(any(call.endswith(".numpy") or call == "numpy" for call in calls))
        self.assertEqual(sorted(loop_targets), ["column", "column", "robot"])
        self.assertNotIn("batch", loop_targets)


if __name__ == "__main__":
    unittest.main()
