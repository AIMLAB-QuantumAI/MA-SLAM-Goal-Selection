"""Unit tests for matching-problem assembly and external-action decoding."""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError
import importlib.util
from pathlib import Path
import sys
import unittest

import torch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = (
    PROJECT_ROOT / "isaac_marl" / "goal_assignment" / "matching_problem.py"
)
PACKAGE_INIT_PATH = (
    PROJECT_ROOT / "isaac_marl" / "goal_assignment" / "__init__.py"
)
MODULE_NAME = "_task005_matching_problem_unit"


def _load_module():
    """Load only the TASK-005 file, avoiding top-level Gym registration."""

    spec = importlib.util.spec_from_file_location(MODULE_NAME, MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load matching-problem spec: {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(MODULE_NAME, None)
        raise
    return module


M = _load_module()


def _representative_problem(
    *,
    dtype: torch.dtype = torch.float32,
    device: str | torch.device = "cpu",
):
    candidate = torch.arange(24, dtype=dtype, device=device).reshape(2, 4, 3)
    idle = torch.tensor(
        [[-1.0, -2.0, -3.0, -4.0], [-5.0, -6.0, -7.0, -8.0]],
        dtype=dtype,
        device=device,
    )
    valid = torch.tensor(
        [
            [
                [True, False, True],
                [True, True, False],
                [False, True, True],
                [True, False, False],
            ],
            [
                [False, True, True],
                [True, False, True],
                [True, True, False],
                [False, False, True],
            ],
        ],
        dtype=torch.bool,
        device=device,
    )
    return candidate, idle, valid


class MatchingProblemAssemblyContractTests(unittest.TestCase):
    """Verify shapes, private-IDLE construction, dtypes, and devices."""

    @classmethod
    def tearDownClass(cls) -> None:
        sys.modules.pop(MODULE_NAME, None)

    def assert_private_contract(
        self,
        problem,
        candidate: torch.Tensor,
        idle: torch.Tensor,
        valid: torch.Tensor,
    ) -> None:
        environments, robots, candidates = candidate.shape
        self.assertEqual(problem.utilities.shape, (environments, robots, candidates + robots))
        self.assertEqual(problem.valid_mask.shape, problem.utilities.shape)
        torch.testing.assert_close(
            problem.utilities[:, :, :candidates],
            candidate,
            equal_nan=True,
        )
        self.assertTrue(torch.equal(problem.valid_mask[:, :, :candidates], valid))
        private_utilities = problem.utilities[:, :, candidates:]
        private_valid = problem.valid_mask[:, :, candidates:]
        identity = torch.eye(robots, dtype=torch.bool, device=candidate.device)
        expected_valid = identity.unsqueeze(0).expand(environments, -1, -1)
        self.assertTrue(torch.equal(private_valid, expected_valid))
        torch.testing.assert_close(torch.diagonal(private_utilities, dim1=1, dim2=2), idle)
        self.assertTrue(bool(torch.isneginf(private_utilities.masked_select(~expected_valid)).all()))
        self.assertEqual(problem.candidate_count, candidates)
        self.assertEqual(problem.batch_size, environments)
        self.assertEqual(problem.robot_count, robots)
        self.assertEqual(problem.column_count, candidates + robots)
        self.assertEqual(problem.external_idle_action, candidates)
        self.assertEqual(problem.utilities.dtype, candidate.dtype)
        self.assertEqual(problem.valid_mask.dtype, torch.bool)
        self.assertEqual(problem.utilities.device, candidate.device)
        self.assertEqual(problem.valid_mask.device, candidate.device)

    def test_basic_e1_r1_k1_contract(self) -> None:
        candidate = torch.tensor([[[2.5]]], dtype=torch.float32)
        idle = torch.tensor([[0.25]], dtype=torch.float32)
        valid = torch.tensor([[[True]]])
        problem = M.assemble_matching_problem(candidate, idle, valid)
        self.assert_private_contract(problem, candidate, idle, valid)
        self.assertEqual(problem.utilities.tolist(), [[[2.5, 0.25]]])
        self.assertEqual(problem.valid_mask.tolist(), [[[True, True]]])

    def test_representative_e2_r4_k3_contract(self) -> None:
        candidate, idle, valid = _representative_problem()
        self.assert_private_contract(
            M.assemble_matching_problem(candidate, idle, valid),
            candidate,
            idle,
            valid,
        )

    def test_float32_and_float64_are_preserved_on_cpu(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                candidate, idle, valid = _representative_problem(dtype=dtype)
                problem = M.assemble_matching_problem(candidate, idle, valid)
                self.assert_private_contract(problem, candidate, idle, valid)
                self.assertEqual(problem.utilities.device.type, "cpu")

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_output_stays_on_cuda(self) -> None:
        candidate, idle, valid = _representative_problem(device="cuda:0")
        problem = M.assemble_matching_problem(candidate, idle, valid)
        self.assert_private_contract(problem, candidate, idle, valid)
        self.assertEqual(problem.utilities.device.type, "cuda")

    def test_data_classes_are_frozen(self) -> None:
        candidate, idle, valid = _representative_problem()
        problem = M.assemble_matching_problem(candidate, idle, valid)
        with self.assertRaises(FrozenInstanceError):
            problem.candidate_count = 9
        decoded = M.decode_matching_columns(
            problem,
            torch.tensor([[0, 4, 1, 6], [1, 4, 5, 2]], dtype=torch.int64),
        )
        with self.assertRaises(FrozenInstanceError):
            decoded.actions = torch.zeros_like(decoded.actions)

    def test_public_error_hierarchy(self) -> None:
        self.assertTrue(issubclass(M.MatchingProblemInputError, M.MatchingProblemError))
        self.assertTrue(issubclass(M.MatchingDecodeError, M.MatchingProblemError))


class MatchingProblemSnapshotAndGradientTests(unittest.TestCase):
    """Verify storage independence without breaking utility autograd connectivity."""

    def test_input_mutation_cannot_change_assembled_snapshot(self) -> None:
        candidate, idle, valid = _representative_problem()
        problem = M.assemble_matching_problem(candidate, idle, valid)
        assembled_utilities = problem.utilities.clone()
        assembled_valid = problem.valid_mask.clone()
        candidate.fill_(99.0)
        idle.fill_(88.0)
        valid.logical_not_()
        torch.testing.assert_close(problem.utilities, assembled_utilities, equal_nan=True)
        self.assertTrue(torch.equal(problem.valid_mask, assembled_valid))

    def test_assembled_mutation_cannot_change_inputs(self) -> None:
        candidate, idle, valid = _representative_problem()
        candidate_before = candidate.clone()
        idle_before = idle.clone()
        valid_before = valid.clone()
        problem = M.assemble_matching_problem(candidate, idle, valid)
        problem.utilities.fill_(123.0)
        problem.valid_mask.logical_not_()
        self.assertTrue(torch.equal(candidate, candidate_before))
        self.assertTrue(torch.equal(idle, idle_before))
        self.assertTrue(torch.equal(valid, valid_before))

    def test_returned_tensors_share_no_storage_with_inputs(self) -> None:
        candidate, idle, valid = _representative_problem()
        problem = M.assemble_matching_problem(candidate, idle, valid)
        output_utility_ptr = problem.utilities.untyped_storage().data_ptr()
        output_mask_ptr = problem.valid_mask.untyped_storage().data_ptr()
        self.assertNotEqual(output_utility_ptr, candidate.untyped_storage().data_ptr())
        self.assertNotEqual(output_utility_ptr, idle.untyped_storage().data_ptr())
        self.assertNotEqual(output_mask_ptr, valid.untyped_storage().data_ptr())

    def test_candidate_and_idle_gradients_remain_connected(self) -> None:
        candidate = torch.tensor(
            [[[1.0, 2.0], [3.0, 4.0]]],
            dtype=torch.float64,
            requires_grad=True,
        )
        idle = torch.tensor([[5.0, 6.0]], dtype=torch.float64, requires_grad=True)
        valid = torch.ones_like(candidate, dtype=torch.bool)
        problem = M.assemble_matching_problem(candidate, idle, valid)
        self.assertTrue(problem.utilities.requires_grad)
        private_diagonal = torch.diagonal(problem.utilities[:, :, 2:], dim1=1, dim2=2)
        loss = problem.utilities[:, :, :2].sum() + private_diagonal.sum()
        loss.backward()
        self.assertTrue(torch.equal(candidate.grad, torch.ones_like(candidate)))
        self.assertTrue(torch.equal(idle.grad, torch.ones_like(idle)))

    def test_off_diagonal_private_entries_have_zero_idle_gradient(self) -> None:
        candidate = torch.zeros((1, 2, 1), requires_grad=True)
        idle = torch.tensor([[1.0, 2.0]], requires_grad=True)
        problem = M.assemble_matching_problem(
            candidate,
            idle,
            torch.ones_like(candidate, dtype=torch.bool),
        )
        off_diagonal = problem.utilities[0, 0, 2]
        safe_value = torch.nan_to_num(off_diagonal, neginf=0.0)
        idle_gradient = torch.autograd.grad(safe_value, idle)[0]
        self.assertTrue(torch.equal(idle_gradient, torch.zeros_like(idle)))


class MatchingProblemFiniteAndInputTests(unittest.TestCase):
    """Exercise valid/non-finite semantics and every assembly input rejection."""

    def test_invalid_candidate_nonfinite_values_are_preserved_and_masked(self) -> None:
        values = (float("nan"), float("inf"), float("-inf"))
        for value in values:
            with self.subTest(value=value):
                candidate = torch.tensor([[[4.0, value]]])
                idle = torch.tensor([[0.0]])
                valid = torch.tensor([[[True, False]]])
                problem = M.assemble_matching_problem(candidate, idle, valid)
                self.assertFalse(bool(problem.valid_mask[0, 0, 1]))
                if value != value:
                    self.assertTrue(bool(torch.isnan(problem.utilities[0, 0, 1])))
                else:
                    self.assertEqual(float(problem.utilities[0, 0, 1]), value)

    def test_nonfinite_valid_candidates_are_rejected_with_indices(self) -> None:
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                candidate = torch.tensor([[[0.0, value]]])
                with self.assertRaisesRegex(M.MatchingProblemInputError, r"\[0, 0, 1\]"):
                    M.assemble_matching_problem(
                        candidate,
                        torch.tensor([[0.0]]),
                        torch.ones_like(candidate, dtype=torch.bool),
                    )

    def test_nonfinite_idle_utilities_are_rejected_with_indices(self) -> None:
        for value in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value):
                with self.assertRaisesRegex(M.MatchingProblemInputError, r"\[0, 0\]"):
                    M.assemble_matching_problem(
                        torch.tensor([[[1.0]]]),
                        torch.tensor([[value]]),
                        torch.tensor([[[True]]]),
                    )

    def test_non_tensor_inputs_are_rejected(self) -> None:
        tensor3 = torch.ones((1, 1, 1))
        tensor2 = torch.ones((1, 1))
        mask = torch.ones((1, 1, 1), dtype=torch.bool)
        cases = (([], tensor2, mask), (tensor3, [], mask), (tensor3, tensor2, []))
        for args in cases:
            with self.subTest(position=type(next(value for value in args if isinstance(value, list))).__name__):
                with self.assertRaises(M.MatchingProblemInputError):
                    M.assemble_matching_problem(*args)

    def test_wrong_ranks_are_rejected(self) -> None:
        cases = (
            (torch.ones((1, 1)), torch.ones((1, 1)), torch.ones((1, 1, 1), dtype=torch.bool)),
            (torch.ones((1, 1, 1)), torch.ones((1, 1, 1)), torch.ones((1, 1, 1), dtype=torch.bool)),
            (torch.ones((1, 1, 1)), torch.ones((1, 1)), torch.ones((1, 1), dtype=torch.bool)),
        )
        for args in cases:
            with self.subTest(shapes=[tuple(value.shape) for value in args]):
                with self.assertRaises(M.MatchingProblemInputError):
                    M.assemble_matching_problem(*args)

    def test_idle_batch_and_robot_mismatches_are_rejected(self) -> None:
        candidate = torch.ones((2, 3, 4))
        mask = torch.ones_like(candidate, dtype=torch.bool)
        for shape in ((1, 3), (2, 2)):
            with self.subTest(shape=shape):
                with self.assertRaisesRegex(M.MatchingProblemInputError, "shape"):
                    M.assemble_matching_problem(candidate, torch.ones(shape), mask)

    def test_candidate_mask_shape_mismatch_is_rejected(self) -> None:
        with self.assertRaisesRegex(M.MatchingProblemInputError, "matching"):
            M.assemble_matching_problem(
                torch.ones((1, 2, 3)),
                torch.ones((1, 2)),
                torch.ones((1, 2, 4), dtype=torch.bool),
            )

    def test_unsupported_and_mismatched_utility_dtypes_are_rejected(self) -> None:
        for dtype in (torch.int64, torch.float16, torch.bfloat16):
            with self.subTest(dtype=dtype):
                candidate = torch.ones((1, 1, 1), dtype=dtype)
                with self.assertRaises(M.MatchingProblemInputError):
                    M.assemble_matching_problem(
                        candidate,
                        torch.ones((1, 1), dtype=dtype),
                        torch.ones_like(candidate, dtype=torch.bool),
                    )
        with self.assertRaisesRegex(M.MatchingProblemInputError, "identical dtypes"):
            M.assemble_matching_problem(
                torch.ones((1, 1, 1), dtype=torch.float32),
                torch.ones((1, 1), dtype=torch.float64),
                torch.ones((1, 1, 1), dtype=torch.bool),
            )

    def test_non_boolean_candidate_mask_is_rejected(self) -> None:
        with self.assertRaisesRegex(M.MatchingProblemInputError, "torch.bool"):
            M.assemble_matching_problem(
                torch.ones((1, 1, 1)),
                torch.ones((1, 1)),
                torch.ones((1, 1, 1)),
            )

    def test_empty_batch_robot_and_candidate_dimensions_are_rejected(self) -> None:
        for shape in ((0, 1, 1), (1, 0, 1), (1, 1, 0)):
            with self.subTest(shape=shape):
                candidate = torch.empty(shape)
                idle = torch.empty(shape[:2])
                mask = torch.empty(shape, dtype=torch.bool)
                with self.assertRaises(M.MatchingProblemInputError):
                    M.assemble_matching_problem(candidate, idle, mask)

    def test_noncontiguous_inputs_assemble_without_cast_or_transfer(self) -> None:
        candidate = torch.arange(24.0).reshape(1, 2, 12)[..., ::2]
        idle = torch.arange(4.0).reshape(1, 4)[:, ::2]
        mask = torch.ones((1, 2, 12), dtype=torch.bool)[..., ::2]
        self.assertFalse(candidate.is_contiguous())
        self.assertFalse(idle.is_contiguous())
        self.assertFalse(mask.is_contiguous())
        problem = M.assemble_matching_problem(candidate, idle, mask)
        self.assertEqual(problem.utilities.dtype, candidate.dtype)
        self.assertEqual(problem.utilities.device, candidate.device)
        torch.testing.assert_close(problem.utilities[:, :, :6], candidate)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_utility_and_mask_device_mismatches_are_rejected(self) -> None:
        candidate = torch.ones((1, 1, 1), device="cpu")
        idle_cuda = torch.ones((1, 1), device="cuda:0")
        mask_cpu = torch.ones((1, 1, 1), dtype=torch.bool)
        with self.assertRaisesRegex(M.MatchingProblemInputError, "same device"):
            M.assemble_matching_problem(candidate, idle_cuda, mask_cpu)
        with self.assertRaisesRegex(M.MatchingProblemInputError, "same device"):
            M.assemble_matching_problem(
                candidate,
                torch.ones((1, 1)),
                mask_cpu.cuda(),
            )


class MatchingProblemDecodeTests(unittest.TestCase):
    """Verify real/private decode semantics and fail-closed selected validation."""

    @staticmethod
    def problem(environments: int = 1, robots: int = 4, candidates: int = 3):
        candidate = torch.zeros((environments, robots, candidates))
        idle = torch.zeros((environments, robots))
        valid = torch.ones_like(candidate, dtype=torch.bool)
        return M.assemble_matching_problem(candidate, idle, valid)

    def test_one_real_and_one_private_idle_decode(self) -> None:
        problem = self.problem(robots=1, candidates=2)
        real = M.decode_matching_columns(problem, torch.tensor([[1]], dtype=torch.int64))
        idle = M.decode_matching_columns(problem, torch.tensor([[2]], dtype=torch.int64))
        self.assertEqual(real.actions.tolist(), [[1]])
        self.assertEqual(real.idle_mask.tolist(), [[False]])
        self.assertEqual(idle.actions.tolist(), [[2]])
        self.assertEqual(idle.idle_mask.tolist(), [[True]])

    def test_mixed_real_and_idle_decode_contract(self) -> None:
        problem = self.problem(environments=2)
        selected = torch.tensor(
            [[0, 4, 2, 6], [3, 1, 5, 0]],
            dtype=torch.int64,
        )
        decoded = M.decode_matching_columns(problem, selected)
        self.assertEqual(decoded.actions.tolist(), [[0, 3, 2, 3], [3, 1, 3, 0]])
        self.assertEqual(
            decoded.idle_mask.tolist(),
            [[False, True, False, True], [True, False, True, False]],
        )
        self.assertEqual(decoded.actions.shape, (2, 4))
        self.assertEqual(decoded.actions.dtype, torch.int64)
        self.assertEqual(decoded.actions.device, selected.device)
        self.assertEqual(decoded.idle_mask.dtype, torch.bool)
        self.assertEqual(decoded.idle_mask.device, selected.device)
        self.assertTrue(bool(((decoded.actions >= 0) & (decoded.actions <= 3)).all()))

    def test_four_unique_private_columns_decode_to_repeated_k(self) -> None:
        problem = self.problem()
        selected = torch.tensor([[3, 4, 5, 6]], dtype=torch.int64)
        decoded = M.decode_matching_columns(problem, selected)
        self.assertEqual(len(set(selected[0].tolist())), 4)
        self.assertEqual(decoded.actions.tolist(), [[3, 3, 3, 3]])
        self.assertEqual(decoded.idle_mask.tolist(), [[True, True, True, True]])

    def test_selected_column_type_rank_shape_and_dtype_failures(self) -> None:
        problem = self.problem()
        cases = (
            [],
            torch.tensor([0, 1, 2, 3], dtype=torch.int64),
            torch.zeros((2, 4), dtype=torch.int64),
            torch.zeros((1, 4), dtype=torch.int32),
        )
        for selected in cases:
            with self.subTest(value=type(selected).__name__):
                with self.assertRaises(M.MatchingDecodeError):
                    M.decode_matching_columns(problem, selected)

    def test_negative_and_too_large_columns_are_rejected_with_indices(self) -> None:
        problem = self.problem()
        for selected in (
            torch.tensor([[-1, 1, 2, 3]], dtype=torch.int64),
            torch.tensor([[0, 1, 2, 7]], dtype=torch.int64),
        ):
            with self.subTest(selected=selected.tolist()):
                with self.assertRaisesRegex(M.MatchingDecodeError, "offending"):
                    M.decode_matching_columns(problem, selected)

    def test_duplicate_real_and_private_matching_columns_are_rejected(self) -> None:
        problem = self.problem()
        for selected in (
            torch.tensor([[0, 0, 2, 6]], dtype=torch.int64),
            torch.tensor([[3, 3, 5, 6]], dtype=torch.int64),
        ):
            with self.subTest(selected=selected.tolist()):
                with self.assertRaisesRegex(M.MatchingDecodeError, "unique"):
                    M.decode_matching_columns(problem, selected)

    def test_invalid_real_candidate_edge_is_rejected(self) -> None:
        candidate = torch.zeros((1, 2, 2))
        valid = torch.tensor([[[False, True], [True, True]]])
        problem = M.assemble_matching_problem(candidate, torch.zeros((1, 2)), valid)
        with self.assertRaisesRegex(M.MatchingDecodeError, "selected matching edge"):
            M.decode_matching_columns(
                problem,
                torch.tensor([[0, 1]], dtype=torch.int64),
            )

    def test_cross_robot_private_idle_is_rejected_even_if_mask_is_corrupted(self) -> None:
        problem = self.problem(robots=2, candidates=2)
        selected = torch.tensor([[3, 0]], dtype=torch.int64)
        with self.assertRaisesRegex(M.MatchingDecodeError, "own private"):
            M.decode_matching_columns(problem, selected)
        problem.valid_mask[0, 0, 3] = True
        with self.assertRaisesRegex(M.MatchingDecodeError, "own private"):
            M.decode_matching_columns(problem, selected)

    def test_valid_private_idle_selection_is_accepted(self) -> None:
        problem = self.problem(robots=2, candidates=2)
        decoded = M.decode_matching_columns(
            problem,
            torch.tensor([[2, 3]], dtype=torch.int64),
        )
        self.assertEqual(decoded.actions.tolist(), [[2, 2]])

    def test_non_matching_problem_is_rejected(self) -> None:
        with self.assertRaisesRegex(M.MatchingDecodeError, "MatchingProblem"):
            M.decode_matching_columns(
                object(),
                torch.tensor([[0]], dtype=torch.int64),
            )

    def test_malformed_problem_column_count_mask_dtype_and_shape_are_rejected(self) -> None:
        selected = torch.tensor([[0, 1]], dtype=torch.int64)
        malformed = (
            M.MatchingProblem(
                utilities=torch.zeros((1, 2, 4)),
                valid_mask=torch.ones((1, 2, 4), dtype=torch.bool),
                candidate_count=1,
            ),
            M.MatchingProblem(
                utilities=torch.zeros((1, 2, 4)),
                valid_mask=torch.ones((1, 2, 4)),
                candidate_count=2,
            ),
            M.MatchingProblem(
                utilities=torch.zeros((1, 2, 4)),
                valid_mask=torch.ones((1, 2, 3), dtype=torch.bool),
                candidate_count=2,
            ),
        )
        for problem in malformed:
            with self.subTest(shape=tuple(problem.valid_mask.shape), dtype=problem.valid_mask.dtype):
                with self.assertRaises(M.MatchingDecodeError):
                    M.decode_matching_columns(problem, selected)

    def test_other_malformed_problem_contracts_are_rejected(self) -> None:
        selected = torch.tensor([[0]], dtype=torch.int64)
        malformed = (
            M.MatchingProblem(torch.zeros((1, 2)), torch.ones((1, 2), dtype=torch.bool), 1),
            M.MatchingProblem(torch.zeros((1, 1, 2), dtype=torch.float16), torch.ones((1, 1, 2), dtype=torch.bool), 1),
            M.MatchingProblem(torch.zeros((1, 1, 2)), torch.ones((1, 1, 2), dtype=torch.bool), 0),
        )
        for problem in malformed:
            with self.subTest(problem=problem):
                with self.assertRaises(M.MatchingDecodeError):
                    M.decode_matching_columns(problem, selected)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_selected_column_device_mismatch_is_rejected_and_cuda_decodes(self) -> None:
        problem_cpu = self.problem(robots=1, candidates=1)
        with self.assertRaisesRegex(M.MatchingDecodeError, "same device"):
            M.decode_matching_columns(
                problem_cpu,
                torch.tensor([[0]], dtype=torch.int64, device="cuda:0"),
            )
        candidate = torch.zeros((1, 1, 1), device="cuda:0")
        problem_cuda = M.assemble_matching_problem(
            candidate,
            torch.zeros((1, 1), device="cuda:0"),
            torch.ones_like(candidate, dtype=torch.bool),
        )
        selected = torch.tensor([[1]], dtype=torch.int64, device="cuda:0")
        decoded = M.decode_matching_columns(problem_cuda, selected)
        self.assertEqual(decoded.actions.device.type, "cuda")
        self.assertEqual(decoded.idle_mask.device.type, "cuda")


class MatchingProblemStaticStructureTests(unittest.TestCase):
    """Enforce the isolated pure-tensor implementation boundary statically."""

    def test_runtime_has_no_forbidden_import_call_or_environment_batch_loop(self) -> None:
        source = MODULE_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(MODULE_PATH))
        forbidden_roots = {
            "environment",
            "isaaclab",
            "isaacsim",
            "marl_explore",
            "numpy",
            "scipy",
            "skrl",
            "subprocess",
        }
        write_calls = {
            "open",
            "Path.write_bytes",
            "Path.write_text",
            "os.mkdir",
            "os.makedirs",
            "torch.save",
        }
        forbidden_runtime_calls = {
            "ExploreMARLEnv",
            "construct_environment",
            "reset",
            "step",
            "subprocess.run",
            "subprocess.Popen",
        }
        imports: list[str] = []
        calls: list[str] = []
        loops: list[str] = []

        def qualified(node: ast.AST) -> str:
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
            elif isinstance(node, (ast.For, ast.AsyncFor)):
                loops.append(qualified(node.target))

        self.assertFalse(any(name.split(".", 1)[0] in forbidden_roots for name in imports))
        self.assertFalse(any(call in write_calls for call in calls))
        self.assertFalse(any(call in forbidden_runtime_calls for call in calls))
        self.assertEqual(loops, [])

    def test_package_initializer_has_no_external_import_or_execution(self) -> None:
        source = PACKAGE_INIT_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(PACKAGE_INIT_PATH))
        imports = [
            node.module or ""
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        ]
        top_level_calls = [node for node in tree.body if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call)]
        self.assertFalse(any("marl_explore" in name or "environment" in name for name in imports))
        self.assertEqual(top_level_calls, [])


if __name__ == "__main__":
    unittest.main()
