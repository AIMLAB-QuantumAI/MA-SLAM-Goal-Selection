"""Unit, seeded-reference, and structure tests for TASK-011 greedy matching."""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError
import importlib.util
import inspect
import math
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


G = _load_module("_task011_greedy_sequential_unit", GREEDY_PATH)
X = _load_module("_task011_exact_matching_unit", EXACT_PATH)


def sequential_reference(
    utilities: torch.Tensor,
    valid_mask: torch.Tensor,
    robot_order: tuple[int, ...],
) -> tuple[tuple[int, ...], float] | None:
    """Independent ordinary-Python CPU reference for one environment."""

    if utilities.device.type != "cpu" or valid_mask.device.type != "cpu":
        raise ValueError("reference tensors must be on CPU")
    values = utilities.tolist()
    validity = valid_mask.tolist()
    assignment = [-1] * len(values)
    claimed: set[int] = set()
    for robot in robot_order:
        available = [
            column
            for column, is_valid in enumerate(validity[robot])
            if is_valid and column not in claimed
        ]
        if not available:
            return None
        maximum = max(values[robot][column] for column in available)
        selected = min(
            column for column in available if values[robot][column] == maximum
        )
        assignment[robot] = selected
        claimed.add(selected)
    score = sum(values[robot][column] for robot, column in enumerate(assignment))
    return tuple(assignment), float(score)


class GreedySequentialTestCase(unittest.TestCase):
    """Shared result-contract assertions."""

    def assert_valid_result(
        self,
        utilities: torch.Tensor,
        valid_mask: torch.Tensor,
        robot_order: tuple[int, ...],
    ):
        result = G.solve_greedy_sequential_matching(
            utilities, valid_mask, robot_order=robot_order
        )
        environments, robots, _ = utilities.shape
        self.assertEqual(result.selected_columns.shape, (environments, robots))
        self.assertEqual(result.selected_columns.dtype, torch.int64)
        self.assertEqual(result.selected_columns.device, utilities.device)
        self.assertEqual(result.total_utility.shape, (environments,))
        self.assertEqual(result.total_utility.dtype, utilities.dtype)
        self.assertEqual(result.total_utility.device, utilities.device)
        self.assertEqual(result.robot_order, robot_order)
        selected_valid = valid_mask.gather(
            2, result.selected_columns.unsqueeze(2)
        ).squeeze(2)
        self.assertTrue(bool(selected_valid.all()))
        if robots > 1:
            sorted_columns = result.selected_columns.sort(dim=1).values
            self.assertFalse(
                bool((sorted_columns[:, 1:] == sorted_columns[:, :-1]).any())
            )
        gathered = utilities.gather(
            2, result.selected_columns.unsqueeze(2)
        ).squeeze(2).sum(dim=1)
        self.assertTrue(torch.equal(result.total_utility, gathered))
        self.assertFalse(result.selected_columns.requires_grad)
        self.assertFalse(result.total_utility.requires_grad)
        return result


class GreedySequentialBasicTests(GreedySequentialTestCase):
    def test_error_hierarchy_and_frozen_result(self) -> None:
        self.assertTrue(issubclass(G.GreedySequentialInputError, G.GreedySequentialError))
        self.assertTrue(issubclass(G.GreedySequentialOrderError, G.GreedySequentialError))
        self.assertTrue(
            issubclass(G.InfeasibleGreedySequentialError, G.GreedySequentialError)
        )
        result = self.assert_valid_result(
            torch.tensor([[[1.0]]]), torch.tensor([[[True]]]), (0,)
        )
        with self.assertRaises(FrozenInstanceError):
            result.robot_order = (1,)

    def test_one_robot_one_column(self) -> None:
        result = self.assert_valid_result(
            torch.tensor([[[3.5]]]), torch.tensor([[[True]]]), (0,)
        )
        self.assertEqual(result.selected_columns.tolist(), [[0]])

    def test_one_robot_multiple_columns(self) -> None:
        utilities = torch.tensor([[[-2.0, 4.0, 1.0]]], dtype=torch.float64)
        result = self.assert_valid_result(
            utilities, torch.ones_like(utilities, dtype=torch.bool), (0,)
        )
        self.assertEqual(result.selected_columns.tolist(), [[1]])

    def test_two_robots_unique_greedy_assignment(self) -> None:
        utilities = torch.tensor([[[9.0, 1.0], [2.0, 8.0]]])
        result = self.assert_valid_result(
            utilities, torch.ones_like(utilities, dtype=torch.bool), (0, 1)
        )
        self.assertEqual(result.selected_columns.tolist(), [[0, 1]])

    def test_four_robots_nontrivial_order(self) -> None:
        utilities = torch.tensor(
            [[
                [9.0, 1.0, 2.0, 3.0, 4.0],
                [8.0, 7.0, 6.0, 5.0, 4.0],
                [0.0, 10.0, 1.0, 2.0, 3.0],
                [1.0, 2.0, 11.0, 3.0, 4.0],
            ]]
        )
        result = self.assert_valid_result(
            utilities, torch.ones_like(utilities, dtype=torch.bool), (2, 0, 3, 1)
        )
        self.assertEqual(result.selected_columns.tolist(), [[0, 3, 1, 2]])

    def test_all_negative_utilities(self) -> None:
        utilities = torch.tensor([[[-1.0, -9.0, -4.0], [-3.0, -2.0, -8.0]]])
        result = self.assert_valid_result(
            utilities, torch.ones_like(utilities, dtype=torch.bool), (0, 1)
        )
        self.assertEqual(result.selected_columns.tolist(), [[0, 1]])

    def test_mixed_utilities_and_unused_valid_columns(self) -> None:
        utilities = torch.tensor([[[2.0, -1.0, 7.0, 0.0], [8.0, 6.0, -4.0, 3.0]]])
        result = self.assert_valid_result(
            utilities, torch.ones_like(utilities, dtype=torch.bool), (0, 1)
        )
        self.assertEqual(result.selected_columns.tolist(), [[2, 0]])
        self.assertEqual(float(result.total_utility[0]), 15.0)

    def test_invalid_high_utility_edges_are_not_selected(self) -> None:
        utilities = torch.tensor([[[1000.0, 3.0], [2.0, 1000.0]]])
        mask = torch.tensor([[[False, True], [True, False]]])
        result = self.assert_valid_result(utilities, mask, (0, 1))
        self.assertEqual(result.selected_columns.tolist(), [[1, 0]])

    def test_invalid_nan_and_infinities_are_ignored(self) -> None:
        utilities = torch.tensor(
            [[[float("nan"), 2.0, float("inf")], [1.0, float("-inf"), 3.0]]]
        )
        mask = torch.tensor([[[False, True, False], [True, False, True]]])
        result = self.assert_valid_result(utilities, mask, (0, 1))
        self.assertEqual(result.selected_columns.tolist(), [[1, 2]])

    def test_non_contiguous_valid_inputs(self) -> None:
        utility_base = torch.tensor(
            [[[8.0, 99.0, 1.0, 99.0], [2.0, 99.0, 7.0, 99.0]]]
        )
        mask_base = torch.tensor(
            [[[True, False, True, False], [True, False, True, False]]]
        )
        utilities = utility_base[..., ::2]
        mask = mask_base[..., ::2]
        self.assertFalse(utilities.is_contiguous())
        self.assertFalse(mask.is_contiguous())
        result = self.assert_valid_result(utilities, mask, (0, 1))
        self.assertEqual(result.selected_columns.tolist(), [[0, 1]])

    def test_inputs_are_not_modified_and_outputs_have_no_grad(self) -> None:
        utilities = torch.tensor(
            [[[5.0, 1.0], [2.0, 4.0]]], requires_grad=True
        )
        mask = torch.ones_like(utilities, dtype=torch.bool)
        utilities_before = utilities.detach().clone()
        mask_before = mask.clone()
        result = self.assert_valid_result(utilities, mask, (0, 1))
        self.assertTrue(torch.equal(utilities.detach(), utilities_before))
        self.assertTrue(torch.equal(mask, mask_before))
        self.assertFalse(result.total_utility.requires_grad)

    def test_repeated_execution_is_deterministic(self) -> None:
        utilities = torch.zeros((5, 3, 5), dtype=torch.float32)
        mask = torch.ones_like(utilities, dtype=torch.bool)
        first = self.assert_valid_result(utilities, mask, (2, 0, 1))
        second = G.solve_greedy_sequential_matching(
            utilities, mask, robot_order=(2, 0, 1)
        )
        self.assertTrue(torch.equal(first.selected_columns, second.selected_columns))
        self.assertTrue(torch.equal(first.total_utility, second.total_utility))

    def test_exact_tie_selects_smallest_column(self) -> None:
        utilities = torch.tensor([[[5.0, 5.0, 4.0]]])
        result = self.assert_valid_result(
            utilities, torch.ones_like(utilities, dtype=torch.bool), (0,)
        )
        self.assertEqual(result.selected_columns.tolist(), [[0]])

    def test_candidate_idle_tie_prefers_lower_real_column(self) -> None:
        utilities = torch.tensor([[[0.0, 0.0]]])
        result = self.assert_valid_result(
            utilities, torch.ones_like(utilities, dtype=torch.bool), (0,)
        )
        self.assertEqual(result.selected_columns.tolist(), [[0]])

    def test_robot_order_is_preserved(self) -> None:
        utilities = torch.ones((2, 4, 6))
        mask = torch.ones_like(utilities, dtype=torch.bool)
        canonical = self.assert_valid_result(utilities, mask, (0, 1, 2, 3))
        reverse = self.assert_valid_result(utilities, mask, (3, 2, 1, 0))
        self.assertEqual(canonical.robot_order, (0, 1, 2, 3))
        self.assertEqual(reverse.robot_order, (3, 2, 1, 0))


class GreedySequentialInputAndOrderTests(unittest.TestCase):
    def test_non_tensor_inputs_are_rejected(self) -> None:
        tensor = torch.ones((1, 1, 1))
        mask = torch.ones_like(tensor, dtype=torch.bool)
        with self.assertRaisesRegex(G.GreedySequentialInputError, "utilities"):
            G.solve_greedy_sequential_matching([], mask, robot_order=(0,))
        with self.assertRaisesRegex(G.GreedySequentialInputError, "valid_mask"):
            G.solve_greedy_sequential_matching(tensor, [], robot_order=(0,))

    def test_rank_and_shape_mismatch_rejection(self) -> None:
        with self.assertRaisesRegex(G.GreedySequentialInputError, "rank 3"):
            G.solve_greedy_sequential_matching(
                torch.ones((1, 2)), torch.ones((1, 2), dtype=torch.bool), robot_order=(0,)
            )
        with self.assertRaisesRegex(G.GreedySequentialInputError, "shape"):
            G.solve_greedy_sequential_matching(
                torch.ones((1, 1, 2)), torch.ones((1, 1, 1), dtype=torch.bool), robot_order=(0,)
            )

    def test_mask_dtype_and_utility_dtype_rejection(self) -> None:
        utilities = torch.ones((1, 1, 1))
        with self.assertRaisesRegex(G.GreedySequentialInputError, "torch.bool"):
            G.solve_greedy_sequential_matching(
                utilities, torch.ones_like(utilities), robot_order=(0,)
            )
        for dtype in (torch.float16, torch.int64, torch.complex64):
            with self.subTest(dtype=dtype), self.assertRaisesRegex(
                G.GreedySequentialInputError, "float32 or torch.float64"
            ):
                values = torch.ones((1, 1, 1), dtype=dtype)
                G.solve_greedy_sequential_matching(
                    values, torch.ones_like(values, dtype=torch.bool), robot_order=(0,)
                )

    def test_empty_dimensions_and_m_less_than_r_rejection(self) -> None:
        cases = [
            (torch.empty((0, 1, 1)), (0,), "batch size"),
            (torch.empty((1, 0, 1)), (), "robot count"),
            (torch.empty((1, 1, 0)), (0,), "column count"),
            (torch.ones((1, 2, 1)), (0, 1), "M must be >= robot count"),
        ]
        for utilities, order, message in cases:
            with self.subTest(shape=utilities.shape), self.assertRaisesRegex(
                G.GreedySequentialInputError, message
            ):
                G.solve_greedy_sequential_matching(
                    utilities,
                    torch.ones_like(utilities, dtype=torch.bool),
                    robot_order=order,
                )

    def test_valid_nonfinite_entries_are_rejected(self) -> None:
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value), self.assertRaisesRegex(
                G.GreedySequentialInputError, "non-finite valid"
            ):
                utilities = torch.tensor([[[value]]])
                G.solve_greedy_sequential_matching(
                    utilities, torch.tensor([[[True]]]), robot_order=(0,)
                )

    def test_initially_empty_robot_is_explicitly_infeasible(self) -> None:
        utilities = torch.ones((1, 2, 2))
        mask = torch.tensor([[[True, False], [False, False]]])
        with self.assertRaisesRegex(
            G.InfeasibleGreedySequentialError,
            r"robot index=1.*position=1.*batch indices=\[0\]",
        ):
            G.solve_greedy_sequential_matching(
                utilities, mask, robot_order=(0, 1)
            )

    def test_robot_order_must_be_a_tuple(self) -> None:
        utilities = torch.ones((1, 2, 2))
        mask = torch.ones_like(utilities, dtype=torch.bool)
        with self.assertRaisesRegex(G.GreedySequentialOrderError, "must be a tuple"):
            G.solve_greedy_sequential_matching(
                utilities, mask, robot_order=[0, 1]
            )

    def test_robot_order_length_duplicate_missing_and_range_rejection(self) -> None:
        utilities = torch.ones((1, 3, 3))
        mask = torch.ones_like(utilities, dtype=torch.bool)
        cases = (
            ((0, 1), "length"),
            ((0, 1, 1), "duplicate"),
            ((0, 1, 4), "missing"),
        )
        for order, message in cases:
            with self.subTest(order=order), self.assertRaisesRegex(
                G.GreedySequentialOrderError, message
            ):
                G.solve_greedy_sequential_matching(
                    utilities, mask, robot_order=order
                )

    def test_bool_and_non_integer_order_entries_are_rejected(self) -> None:
        utilities = torch.ones((1, 2, 2))
        mask = torch.ones_like(utilities, dtype=torch.bool)
        for order in ((False, 1), (0, 1.0)):
            with self.subTest(order=order), self.assertRaisesRegex(
                G.GreedySequentialOrderError, "integer excluding bool"
            ):
                G.solve_greedy_sequential_matching(
                    utilities, mask, robot_order=order
                )

    def test_order_specific_infeasibility_and_batch_indices(self) -> None:
        utilities = torch.tensor(
            [
                [[10.0, 9.0], [100.0, 0.0]],
                [[10.0, 9.0], [100.0, 0.0]],
                [[10.0, 9.0], [100.0, 0.0]],
            ]
        )
        mask = torch.tensor(
            [
                [[True, True], [True, True]],
                [[True, True], [True, False]],
                [[True, True], [True, False]],
            ]
        )
        with self.assertRaisesRegex(
            G.InfeasibleGreedySequentialError,
            r"robot index=1.*position=1.*batch indices=\[1, 2\]",
        ):
            G.solve_greedy_sequential_matching(
                utilities, mask, robot_order=(0, 1)
            )

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_device_mismatch_is_rejected(self) -> None:
        utilities = torch.ones((1, 1, 1), device="cpu")
        mask = torch.ones((1, 1, 1), dtype=torch.bool, device="cuda")
        with self.assertRaisesRegex(G.GreedySequentialInputError, "same device"):
            G.solve_greedy_sequential_matching(
                utilities, mask, robot_order=(0,)
            )


class GreedySequentialScientificBehaviorTests(GreedySequentialTestCase):
    def test_strict_suboptimality_and_reverse_order_optimum(self) -> None:
        utilities = torch.tensor([[[10.0, 9.0], [100.0, 0.0]]])
        mask = torch.ones_like(utilities, dtype=torch.bool)
        forward = self.assert_valid_result(utilities, mask, (0, 1))
        reverse = self.assert_valid_result(utilities, mask, (1, 0))
        exact = X.solve_exact_max_weight_matching(utilities, mask)
        self.assertEqual(forward.selected_columns.tolist(), [[0, 1]])
        self.assertEqual(float(forward.total_utility[0]), 10.0)
        self.assertEqual(reverse.selected_columns.tolist(), [[1, 0]])
        self.assertEqual(float(reverse.total_utility[0]), 109.0)
        self.assertEqual(float(exact.total_utility[0]), 109.0)

    def test_order_sensitivity_changes_assignment_and_score(self) -> None:
        utilities = torch.tensor([[[10.0, 9.0], [100.0, 0.0]]])
        mask = torch.ones_like(utilities, dtype=torch.bool)
        forward = G.solve_greedy_sequential_matching(
            utilities, mask, robot_order=(0, 1)
        )
        reverse = G.solve_greedy_sequential_matching(
            utilities, mask, robot_order=(1, 0)
        )
        self.assertFalse(torch.equal(forward.selected_columns, reverse.selected_columns))
        self.assertFalse(torch.equal(forward.total_utility, reverse.total_utility))

    def test_exact_and_greedy_agree_under_greedy_choice_property(self) -> None:
        utilities = torch.tensor([[[9.0, 2.0, 1.0], [1.0, 8.0, 2.0]]])
        mask = torch.ones_like(utilities, dtype=torch.bool)
        greedy = self.assert_valid_result(utilities, mask, (0, 1))
        exact = X.solve_exact_max_weight_matching(utilities, mask)
        self.assertTrue(torch.equal(greedy.selected_columns, exact.selected_columns))
        self.assertTrue(torch.equal(greedy.total_utility, exact.total_utility))

    def test_private_idle_pattern_is_feasible_and_owned(self) -> None:
        environments, robots, candidates = 3, 4, 3
        columns = candidates + robots
        utilities = torch.full((environments, robots, columns), 1000.0)
        mask = torch.zeros_like(utilities, dtype=torch.bool)
        for robot in range(robots):
            mask[:, robot, candidates + robot] = True
            utilities[:, robot, candidates + robot] = -float(robot)
        result = self.assert_valid_result(utilities, mask, (3, 1, 0, 2))
        expected = torch.tensor(
            [[candidates + robot for robot in range(robots)]] * environments
        )
        self.assertTrue(torch.equal(result.selected_columns.cpu(), expected))
        for robot in range(robots):
            self.assertTrue(
                bool((result.selected_columns[:, robot] == candidates + robot).all())
            )

    def test_mixed_real_and_private_idle_has_no_cross_idle_selection(self) -> None:
        environments, robots, candidates = 2, 4, 2
        columns = candidates + robots
        utilities = torch.full((environments, robots, columns), -100.0)
        mask = torch.zeros_like(utilities, dtype=torch.bool)
        mask[:, :, :candidates] = True
        for robot in range(robots):
            mask[:, robot, candidates + robot] = True
            utilities[:, robot, candidates + robot] = 0.0
        utilities[:, 0, 0] = 5.0
        utilities[:, 1, 1] = 4.0
        result = self.assert_valid_result(utilities, mask, (0, 1, 2, 3))
        for robot in range(robots):
            selected = result.selected_columns[:, robot]
            private = selected >= candidates
            self.assertTrue(bool((~private | (selected == candidates + robot)).all()))


class GreedySequentialDeviceAndSeededTests(GreedySequentialTestCase):
    def test_cpu_float32_and_float64(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                utilities = torch.tensor(
                    [[[4.0, 1.0, 0.0], [2.0, 3.0, -1.0]]], dtype=dtype
                )
                result = self.assert_valid_result(
                    utilities,
                    torch.ones_like(utilities, dtype=torch.bool),
                    (0, 1),
                )
                self.assertEqual(result.total_utility.dtype, dtype)
                self.assertEqual(result.total_utility.device.type, "cpu")

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_device_preservation_and_cpu_parity(self) -> None:
        utilities_cpu = torch.tensor(
            [[[10.0, 9.0, 1.0], [4.0, 8.0, 7.0]]], dtype=torch.float64
        )
        mask_cpu = torch.ones_like(utilities_cpu, dtype=torch.bool)
        cpu = self.assert_valid_result(utilities_cpu, mask_cpu, (1, 0))
        cuda = self.assert_valid_result(
            utilities_cpu.cuda(), mask_cpu.cuda(), (1, 0)
        )
        self.assertEqual(cuda.selected_columns.device.type, "cuda")
        self.assertEqual(cuda.total_utility.device.type, "cuda")
        self.assertTrue(torch.equal(cpu.selected_columns, cuda.selected_columns.cpu()))
        self.assertTrue(torch.equal(cpu.total_utility, cuda.total_utility.cpu()))

    def test_seeded_random_reference_and_exact_dominance(self) -> None:
        generator = torch.Generator(device="cpu").manual_seed(2026072011)
        cases = 0
        for robots in (1, 2, 3, 4):
            orders = [(tuple(range(robots)))]
            reverse = tuple(reversed(range(robots)))
            if reverse not in orders:
                orders.append(reverse)
            if robots == 3:
                orders.append((1, 2, 0))
            if robots == 4:
                orders.append((2, 0, 3, 1))
            for columns in (robots, robots + 1, robots + 3, robots + 5):
                for dtype in (torch.float32, torch.float64):
                    for density in (0.15, 0.80):
                        utilities = torch.randn(
                            (2, robots, columns), dtype=dtype, generator=generator
                        )
                        mask = torch.rand(
                            (2, robots, columns), generator=generator
                        ) < density
                        private_start = columns - robots
                        mask[:, :, private_start:] = False
                        robot_ids = torch.arange(robots)
                        mask[:, robot_ids, private_start + robot_ids] = True
                        for order in orders:
                            greedy = self.assert_valid_result(
                                utilities, mask, order
                            )
                            exact = X.solve_exact_max_weight_matching(
                                utilities, mask
                            )
                            tolerance = 1e-5 if dtype == torch.float32 else 1e-12
                            self.assertTrue(
                                bool(
                                    (
                                        exact.total_utility + tolerance
                                        >= greedy.total_utility
                                    ).all()
                                )
                            )
                            for environment in range(2):
                                reference = sequential_reference(
                                    utilities[environment], mask[environment], order
                                )
                                self.assertIsNotNone(reference)
                                expected_columns, expected_score = reference
                                self.assertEqual(
                                    tuple(greedy.selected_columns[environment].tolist()),
                                    expected_columns,
                                )
                                self.assertTrue(
                                    math.isclose(
                                        float(greedy.total_utility[environment]),
                                        expected_score,
                                        rel_tol=tolerance,
                                        abs_tol=tolerance,
                                    )
                                )
                                cases += 1
        print(f"SEEDED_RANDOM seed=2026072011 cases={cases} mismatches=0")
        self.assertEqual(cases, 288)


class GreedySequentialStructureTests(unittest.TestCase):
    def test_public_signature_requires_explicit_keyword_order(self) -> None:
        signature = inspect.signature(G.solve_greedy_sequential_matching)
        self.assertEqual(list(signature.parameters), ["utilities", "valid_mask", "robot_order"])
        order = signature.parameters["robot_order"]
        self.assertEqual(order.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(order.default, inspect.Parameter.empty)

    def test_only_permitted_dependencies_and_single_order_loop(self) -> None:
        source = GREEDY_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(GREEDY_PATH))
        imports: list[str] = []
        calls: list[str] = []
        loops = []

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
            elif isinstance(node, (ast.For, ast.While)):
                loops.append(node)

        allowed_import_roots = {"__future__", "dataclasses", "torch"}
        self.assertTrue(
            all(name.split(".", 1)[0] in allowed_import_roots for name in imports),
            imports,
        )
        forbidden_calls = {
            "solve_exact_max_weight_matching",
            "assemble_matching_problem",
            "decode_matching_columns",
            "open",
            "subprocess.run",
            "subprocess.Popen",
            "torch.save",
        }
        self.assertFalse(forbidden_calls.intersection(calls), calls)
        self.assertEqual(len(loops), 1)
        loop = loops[0]
        self.assertIsInstance(loop, ast.For)
        self.assertIsInstance(loop.target, ast.Name)
        self.assertEqual(loop.target.id, "robot")
        self.assertIsInstance(loop.iter, ast.Name)
        self.assertEqual(loop.iter.id, "robot_order")

    def test_forbidden_runtime_and_learning_tokens_absent(self) -> None:
        source = GREEDY_PATH.read_text(encoding="utf-8").lower()
        forbidden = (
            "marl_explore",
            "environment/",
            "runtime_session",
            "heuristic_utility",
            "exact_matching",
            "matching_problem",
            "scipy",
            "numpy",
            "networkx",
            "subprocess",
            "optimizer",
            "neural network",
            ".backward(",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
