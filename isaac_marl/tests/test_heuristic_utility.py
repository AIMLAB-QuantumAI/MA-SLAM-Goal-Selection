"""Pure-tensor unit tests for the TASK-009 revenue heuristic."""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError
import importlib.util
from pathlib import Path
import sys
import unittest

import torch


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "isaac_marl"
    / "goal_assignment"
    / "heuristic_utility.py"
)
MODULE_NAME = "_task009_heuristic_utility_unit"


def _load_module():
    spec = importlib.util.spec_from_file_location(MODULE_NAME, MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load heuristic module: {MODULE_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[MODULE_NAME] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(MODULE_NAME, None)
        raise
    return module


H = _load_module()


def make_features(
    *,
    environments: int = 1,
    robots: int = 1,
    candidates: int = 1,
    dtype: torch.dtype = torch.float32,
    device: str | torch.device = "cpu",
) -> tuple[torch.Tensor, torch.Tensor]:
    pair = torch.zeros(
        (environments, robots, candidates, 6), dtype=dtype, device=device
    )
    candidate = torch.zeros(
        (environments, candidates, 4), dtype=dtype, device=device
    )
    pair[..., H.PATH_COST_INDEX] = 0.25
    candidate[..., H.INFORMATION_GAIN_INDEX] = 0.5
    return pair, candidate


def score(
    pair: torch.Tensor,
    candidate: torch.Tensor,
    config=None,
):
    if config is None:
        config = H.RevenueHeuristicConfig()
    return H.compute_revenue_heuristic_utilities(
        pair, candidate, config=config
    )


class HeuristicFormulaAndConfigTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        sys.modules.pop(MODULE_NAME, None)

    def test_error_hierarchy(self) -> None:
        self.assertTrue(issubclass(H.HeuristicUtilityInputError, H.HeuristicUtilityError))
        self.assertTrue(issubclass(H.HeuristicUtilityConfigError, H.HeuristicUtilityError))

    def test_config_and_result_dataclasses_are_frozen(self) -> None:
        config = H.RevenueHeuristicConfig()
        with self.assertRaises(FrozenInstanceError):
            config.idle_utility = 1.0
        result = score(*make_features())
        with self.assertRaises(FrozenInstanceError):
            result.idle_utilities = torch.ones((1, 1))

    def test_canonical_config_values(self) -> None:
        config = H.RevenueHeuristicConfig()
        self.assertEqual(config.information_gain_weight, 3.0)
        self.assertEqual(config.path_cost_weight, 1.0)
        self.assertEqual(config.idle_utility, 0.0)

    def test_basic_e1_r1_k1_formula(self) -> None:
        pair, candidate = make_features()
        pair[..., 2] = 0.4
        candidate[..., 0] = 0.7
        result = score(pair, candidate)
        torch.testing.assert_close(
            result.candidate_utilities,
            torch.tensor([[[1.7]]]),
        )
        self.assertEqual(result.idle_utilities.tolist(), [[0.0]])

    def test_representative_e2_r4_k32_exact_formula_and_shapes(self) -> None:
        pair, candidate = make_features(environments=2, robots=4, candidates=32)
        pair[..., 2] = torch.linspace(0, 1, 32).view(1, 1, 32)
        candidate[..., 0] = torch.linspace(1, 0, 32).view(1, 32)
        result = score(pair, candidate)
        expected = 3.0 * candidate[..., 0].unsqueeze(1) - pair[..., 2]
        self.assertTrue(torch.equal(result.candidate_utilities, expected))
        self.assertEqual(result.candidate_utilities.shape, (2, 4, 32))
        self.assertEqual(result.idle_utilities.shape, (2, 4))

    def test_information_gain_broadcasts_across_robots(self) -> None:
        pair, candidate = make_features(robots=4, candidates=3)
        pair[..., 2] = 0
        candidate[..., 0] = torch.tensor([[0.1, 0.2, 0.3]])
        result = score(pair, candidate)
        expected = (3 * candidate[..., 0]).unsqueeze(1).expand(1, 4, 3)
        self.assertTrue(torch.equal(result.candidate_utilities, expected))

    def test_robot_specific_path_cost_changes_only_that_robot_utility(self) -> None:
        pair, candidate = make_features(robots=3, candidates=2)
        candidate[..., 0] = 1
        pair[0, :, :, 2] = torch.tensor([[0.0, 0.2], [0.4, 0.6], [0.8, 1.0]])
        result = score(pair, candidate)
        self.assertTrue(
            torch.equal(result.candidate_utilities, 3 - pair[..., 2])
        )
        torch.testing.assert_close(
            result.candidate_utilities[0, :, 0],
            torch.tensor([3.0, 2.6, 2.2]),
        )

    def test_idle_utility_is_constant_per_robot(self) -> None:
        pair, candidate = make_features(environments=2, robots=4, candidates=5)
        config = H.RevenueHeuristicConfig(idle_utility=-0.75)
        result = score(pair, candidate, config)
        self.assertTrue(torch.equal(result.idle_utilities, torch.full((2, 4), -0.75)))
        self.assertFalse(result.idle_utilities.requires_grad)

    def test_custom_valid_configuration(self) -> None:
        pair, candidate = make_features(robots=2, candidates=2, dtype=torch.float64)
        config = H.RevenueHeuristicConfig(
            information_gain_weight=2,
            path_cost_weight=0.5,
            idle_utility=1,
        )
        result = score(pair, candidate, config)
        expected = 2 * candidate[..., 0].unsqueeze(1) - 0.5 * pair[..., 2]
        self.assertTrue(torch.equal(result.candidate_utilities, expected))
        self.assertTrue(torch.equal(result.idle_utilities, torch.ones((1, 2), dtype=torch.float64)))

    def test_invalid_bool_string_and_tensor_config_values(self) -> None:
        for field in (
            "information_gain_weight",
            "path_cost_weight",
            "idle_utility",
        ):
            for value in (True, "1.0", torch.tensor(1.0)):
                with self.subTest(field=field, value=repr(value)):
                    kwargs = {field: value}
                    with self.assertRaises(H.HeuristicUtilityConfigError):
                        H.RevenueHeuristicConfig(**kwargs)

    def test_nonfinite_config_values(self) -> None:
        for field in (
            "information_gain_weight",
            "path_cost_weight",
            "idle_utility",
        ):
            for value in (float("nan"), float("inf"), float("-inf")):
                with self.subTest(field=field, value=value):
                    with self.assertRaisesRegex(H.HeuristicUtilityConfigError, "finite"):
                        H.RevenueHeuristicConfig(**{field: value})

    def test_invalid_weight_signs(self) -> None:
        for value in (0, -1):
            with self.subTest(information_gain_weight=value):
                with self.assertRaisesRegex(H.HeuristicUtilityConfigError, "greater than 0"):
                    H.RevenueHeuristicConfig(information_gain_weight=value)
        with self.assertRaisesRegex(H.HeuristicUtilityConfigError, "greater than or equal"):
            H.RevenueHeuristicConfig(path_cost_weight=-0.1)

    def test_wrong_config_object_is_rejected(self) -> None:
        pair, candidate = make_features()
        with self.assertRaisesRegex(H.HeuristicUtilityConfigError, "RevenueHeuristicConfig"):
            H.compute_revenue_heuristic_utilities(pair, candidate, config={})


class HeuristicInputContractTests(unittest.TestCase):
    def test_non_tensor_pair_input(self) -> None:
        _, candidate = make_features()
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "pair_features"):
            score([], candidate)

    def test_non_tensor_candidate_input(self) -> None:
        pair, _ = make_features()
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "candidate_features"):
            score(pair, [])

    def test_pair_rank_failure(self) -> None:
        _, candidate = make_features()
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "rank 4"):
            score(torch.zeros((1, 1, 6)), candidate)

    def test_candidate_rank_failure(self) -> None:
        pair, _ = make_features()
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "rank 3"):
            score(pair, torch.zeros((1, 4)))

    def test_pair_feature_dimension_failure(self) -> None:
        _, candidate = make_features()
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "exactly 6"):
            score(torch.zeros((1, 1, 1, 7)), candidate)

    def test_candidate_feature_dimension_failure(self) -> None:
        pair, _ = make_features()
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "exactly 4"):
            score(pair, torch.zeros((1, 1, 5)))

    def test_batch_mismatch(self) -> None:
        pair, _ = make_features(environments=2)
        candidate = torch.zeros((1, 1, 4))
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "batch"):
            score(pair, candidate)

    def test_candidate_count_mismatch(self) -> None:
        pair, _ = make_features(candidates=2)
        candidate = torch.zeros((1, 3, 4))
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "candidate dimension"):
            score(pair, candidate)

    def test_empty_batch_robot_and_candidate_dimensions(self) -> None:
        for pair_shape, candidate_shape in (
            ((0, 1, 1, 6), (0, 1, 4)),
            ((1, 0, 1, 6), (1, 1, 4)),
            ((1, 1, 0, 6), (1, 0, 4)),
        ):
            with self.subTest(pair_shape=pair_shape):
                with self.assertRaises(H.HeuristicUtilityInputError):
                    score(torch.empty(pair_shape), torch.empty(candidate_shape))

    def test_dtype_mismatch(self) -> None:
        pair, candidate = make_features()
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "identical dtypes"):
            score(pair, candidate.double())

    def test_unsupported_float16_bfloat16_and_integer(self) -> None:
        for dtype in (torch.float16, torch.bfloat16, torch.int64):
            with self.subTest(dtype=dtype):
                pair = torch.zeros((1, 1, 1, 6), dtype=dtype)
                candidate = torch.zeros((1, 1, 4), dtype=dtype)
                with self.assertRaisesRegex(H.HeuristicUtilityInputError, "float32 or torch.float64"):
                    score(pair, candidate)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_device_mismatch(self) -> None:
        pair, candidate = make_features()
        with self.assertRaisesRegex(H.HeuristicUtilityInputError, "same device"):
            score(pair, candidate.cuda())

    def test_nonfinite_input_rejection(self) -> None:
        for field in ("pair", "candidate"):
            for value in (float("nan"), float("inf"), float("-inf")):
                with self.subTest(field=field, value=value):
                    pair, candidate = make_features()
                    if field == "pair":
                        pair[0, 0, 0, 5] = value
                    else:
                        candidate[0, 0, 3] = value
                    with self.assertRaisesRegex(H.HeuristicUtilityInputError, "finite"):
                        score(pair, candidate)

    def test_path_cost_range_rejection_reports_field(self) -> None:
        for value in (-0.01, 1.01):
            pair, candidate = make_features()
            pair[0, 0, 0, 2] = value
            with self.assertRaisesRegex(H.HeuristicUtilityInputError, "path_cost"):
                score(pair, candidate)

    def test_information_gain_range_rejection_reports_field(self) -> None:
        for value in (-0.01, 1.01):
            pair, candidate = make_features()
            candidate[0, 0, 0] = value
            with self.assertRaisesRegex(H.HeuristicUtilityInputError, "information_gain"):
                score(pair, candidate)

    def test_noncontiguous_valid_inputs(self) -> None:
        pair_source, candidate_source = make_features(
            environments=2, robots=4, candidates=7
        )
        pair_backing = torch.empty((2, 4, 7, 12))
        candidate_backing = torch.empty((2, 7, 8))
        pair = pair_backing[..., ::2]
        candidate = candidate_backing[..., ::2]
        pair.copy_(pair_source)
        candidate.copy_(candidate_source)
        self.assertFalse(pair.is_contiguous())
        self.assertFalse(candidate.is_contiguous())
        result = score(pair, candidate)
        self.assertEqual(result.candidate_utilities.shape, (2, 4, 7))


class HeuristicStorageAutogradDeviceAndPermutationTests(unittest.TestCase):
    def test_cpu_float32_and_float64(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                pair, candidate = make_features(
                    environments=2, robots=4, candidates=7, dtype=dtype
                )
                result = score(pair, candidate)
                self.assertEqual(result.candidate_utilities.dtype, dtype)
                self.assertEqual(result.idle_utilities.dtype, dtype)
                self.assertEqual(result.candidate_utilities.device.type, "cpu")

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_behavior(self) -> None:
        pair, candidate = make_features(
            environments=2, robots=4, candidates=7, device="cuda:0"
        )
        result = score(pair, candidate)
        self.assertEqual(result.candidate_utilities.device.type, "cuda")
        self.assertEqual(result.idle_utilities.device.type, "cuda")

    def test_output_storage_independence(self) -> None:
        pair, candidate = make_features(robots=2, candidates=3)
        result = score(pair, candidate)
        pointers = {
            pair.untyped_storage().data_ptr(),
            candidate.untyped_storage().data_ptr(),
        }
        self.assertNotIn(result.candidate_utilities.untyped_storage().data_ptr(), pointers)
        self.assertNotIn(result.idle_utilities.untyped_storage().data_ptr(), pointers)

    def test_input_mutation_cannot_change_existing_result(self) -> None:
        pair, candidate = make_features(robots=2, candidates=3)
        result = score(pair, candidate)
        candidate_before = result.candidate_utilities.clone()
        idle_before = result.idle_utilities.clone()
        pair.add_(10)
        candidate.add_(20)
        self.assertTrue(torch.equal(result.candidate_utilities, candidate_before))
        self.assertTrue(torch.equal(result.idle_utilities, idle_before))

    def test_output_mutation_cannot_change_inputs(self) -> None:
        pair, candidate = make_features(robots=2, candidates=3)
        pair_before = pair.clone()
        candidate_before = candidate.clone()
        result = score(pair, candidate)
        result.candidate_utilities.fill_(99)
        result.idle_utilities.fill_(88)
        self.assertTrue(torch.equal(pair, pair_before))
        self.assertTrue(torch.equal(candidate, candidate_before))

    def test_information_gain_and_path_cost_gradient_coefficients(self) -> None:
        pair, candidate = make_features(dtype=torch.float64)
        pair.requires_grad_(True)
        candidate.requires_grad_(True)
        result = score(pair, candidate)
        pair_gradient, candidate_gradient = torch.autograd.grad(
            result.candidate_utilities[0, 0, 0], (pair, candidate)
        )
        self.assertEqual(pair_gradient[0, 0, 0, 2].item(), -1.0)
        self.assertEqual(candidate_gradient[0, 0, 0].item(), 3.0)
        self.assertEqual(torch.count_nonzero(pair_gradient[..., [0, 1, 3, 4, 5]]).item(), 0)
        self.assertEqual(torch.count_nonzero(candidate_gradient[..., [1, 2, 3]]).item(), 0)

    def test_custom_gradient_coefficients(self) -> None:
        pair, candidate = make_features(dtype=torch.float64)
        pair.requires_grad_(True)
        candidate.requires_grad_(True)
        config = H.RevenueHeuristicConfig(2.5, 0.25, 0.0)
        result = score(pair, candidate, config)
        pair_gradient, candidate_gradient = torch.autograd.grad(
            result.candidate_utilities[0, 0, 0], (pair, candidate)
        )
        self.assertEqual(pair_gradient[0, 0, 0, 2].item(), -0.25)
        self.assertEqual(candidate_gradient[0, 0, 0].item(), 2.5)

    def test_robot_permutation_equivariance(self) -> None:
        pair, candidate = make_features(environments=2, robots=4, candidates=7)
        pair[..., 2] = torch.rand((2, 4, 7), generator=torch.Generator().manual_seed(9))
        baseline = score(pair, candidate)
        permutation = torch.tensor([2, 0, 3, 1])
        permuted = score(pair[:, permutation], candidate)
        self.assertTrue(
            torch.equal(permuted.candidate_utilities, baseline.candidate_utilities[:, permutation])
        )
        self.assertTrue(
            torch.equal(permuted.idle_utilities, baseline.idle_utilities[:, permutation])
        )

    def test_candidate_permutation_equivariance(self) -> None:
        pair, candidate = make_features(environments=2, robots=4, candidates=7)
        pair[..., 2] = torch.rand((2, 4, 7), generator=torch.Generator().manual_seed(10))
        candidate[..., 0] = torch.rand((2, 7), generator=torch.Generator().manual_seed(11))
        baseline = score(pair, candidate)
        permutation = torch.tensor([4, 1, 6, 0, 3, 5, 2])
        permuted = score(pair[:, :, permutation], candidate[:, permutation])
        self.assertTrue(
            torch.equal(permuted.candidate_utilities, baseline.candidate_utilities[:, :, permutation])
        )
        self.assertTrue(torch.equal(permuted.idle_utilities, baseline.idle_utilities))

    def test_repeated_execution_determinism(self) -> None:
        pair, candidate = make_features(environments=2, robots=4, candidates=7)
        first = score(pair, candidate)
        second = score(pair, candidate)
        self.assertTrue(torch.equal(first.candidate_utilities, second.candidate_utilities))
        self.assertTrue(torch.equal(first.idle_utilities, second.idle_utilities))

    def test_no_candidate_or_robot_index_bias_and_exact_ties_preserved(self) -> None:
        pair, candidate = make_features(environments=2, robots=4, candidates=7)
        pair[..., 2] = 0.5
        candidate[..., 0] = 1.0 / 6.0
        result = score(pair, candidate)
        self.assertTrue(torch.equal(result.candidate_utilities, torch.zeros((2, 4, 7))))
        self.assertEqual(torch.unique(result.candidate_utilities).tolist(), [0.0])


class HeuristicStaticStructureTests(unittest.TestCase):
    def test_runtime_import_and_call_boundary(self) -> None:
        source = MODULE_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(MODULE_PATH))
        imports: list[str] = []
        calls: list[str] = []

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

        allowed_roots = {"__future__", "dataclasses", "math", "torch"}
        self.assertTrue(all(name.split(".", 1)[0] in allowed_roots for name in imports))
        forbidden_calls = {
            "assemble_matching_problem",
            "solve_exact_max_weight_matching",
            "decode_matching_columns",
            "open_vendor_environment_session",
            "ExploreMARLEnv",
            "subprocess.run",
            "subprocess.Popen",
            "open",
            "torch.save",
        }
        self.assertTrue(forbidden_calls.isdisjoint(calls))

    def test_runtime_contains_no_prohibited_framework_or_lifecycle_token(self) -> None:
        lowered = MODULE_PATH.read_text(encoding="utf-8").lower()
        for token in (
            "marl_explore",
            "environment/",
            "vendor adapter",
            "runtime_session",
            "numpy",
            "scipy",
            "skrl",
            "isaaclab",
            "isaac sim",
            "optimizer",
            "training loop",
            "evaluation loop",
            ".reset(",
            ".step(",
            "write_text",
            "write_bytes",
            "epsilon",
        ):
            with self.subTest(token=token):
                self.assertNotIn(token, lowered)


if __name__ == "__main__":
    unittest.main()
