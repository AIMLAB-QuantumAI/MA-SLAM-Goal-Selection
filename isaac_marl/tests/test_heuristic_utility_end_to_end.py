"""Pure-tensor TASK-009 score -> assemble -> exact solve -> decode tests."""

from __future__ import annotations

import ast
import importlib.util
from pathlib import Path
import sys
import unittest

import torch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ASSIGNMENT_ROOT = PROJECT_ROOT / "isaac_marl" / "goal_assignment"
HEURISTIC_PATH = ASSIGNMENT_ROOT / "heuristic_utility.py"
MATCHING_PATH = ASSIGNMENT_ROOT / "matching_problem.py"
SOLVER_PATH = ASSIGNMENT_ROOT / "exact_matching.py"


def _load(module_name: str, path: Path):
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(module_name, None)
        raise
    return module


H = _load("_task009_heuristic_e2e", HEURISTIC_PATH)
M = _load("_task005_matching_for_task009", MATCHING_PATH)
S = _load("_task004_solver_for_task009", SOLVER_PATH)


def projected_features(
    gains: torch.Tensor,
    costs: torch.Tensor,
) -> tuple[torch.Tensor, torch.Tensor]:
    environments, robots, candidates = costs.shape
    if gains.shape != (environments, candidates):
        raise ValueError("test fixture gains/costs mismatch")
    pair = torch.zeros(
        (environments, robots, candidates, 6),
        dtype=costs.dtype,
        device=costs.device,
    )
    candidate = torch.zeros(
        (environments, candidates, 4),
        dtype=costs.dtype,
        device=costs.device,
    )
    pair[..., H.PATH_COST_INDEX] = costs
    candidate[..., H.INFORMATION_GAIN_INDEX] = gains
    return pair, candidate


class HeuristicUtilityEndToEndTests(unittest.TestCase):
    @classmethod
    def tearDownClass(cls) -> None:
        for name in (
            "_task009_heuristic_e2e",
            "_task005_matching_for_task009",
            "_task004_solver_for_task009",
        ):
            sys.modules.pop(name, None)

    def run_pipeline(
        self,
        gains: torch.Tensor,
        costs: torch.Tensor,
        valid: torch.Tensor,
        *,
        config=None,
    ):
        pair, candidate = projected_features(gains, costs)
        if config is None:
            config = H.RevenueHeuristicConfig()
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

        environments, robots, candidates = costs.shape
        selected_valid = problem.valid_mask.gather(
            2, matching.selected_columns.unsqueeze(2)
        ).squeeze(2)
        self.assertTrue(bool(selected_valid.all()))
        sorted_columns = matching.selected_columns.sort(dim=1).values
        if robots > 1:
            self.assertFalse(bool((sorted_columns[:, 1:] == sorted_columns[:, :-1]).any()))
        gathered = problem.utilities.gather(
            2, matching.selected_columns.unsqueeze(2)
        ).squeeze(2).sum(dim=1)
        torch.testing.assert_close(gathered, matching.total_utility)

        private = matching.selected_columns >= candidates
        robot_ids = torch.arange(
            robots, dtype=torch.int64, device=costs.device
        ).unsqueeze(0)
        self.assertTrue(
            bool((~private | (matching.selected_columns == candidates + robot_ids)).all())
        )
        self.assertTrue(torch.equal(decoded.idle_mask, private))
        self.assertTrue(
            torch.equal(decoded.actions[~private], matching.selected_columns[~private])
        )
        if bool(private.any()):
            self.assertTrue(bool((decoded.actions[private] == candidates).all()))
        for environment in range(environments):
            real_actions = decoded.actions[environment][~decoded.idle_mask[environment]]
            self.assertEqual(real_actions.numel(), torch.unique(real_actions).numel())
        return utilities, problem, matching, decoded

    def test_all_negative_revenues_select_all_private_idle(self) -> None:
        gains = torch.zeros((1, 3))
        costs = torch.full((1, 4, 3), 0.5)
        valid = torch.ones_like(costs, dtype=torch.bool)
        _, _, matching, decoded = self.run_pipeline(gains, costs, valid)
        self.assertEqual(matching.selected_columns.tolist(), [[3, 4, 5, 6]])
        self.assertEqual(decoded.actions.tolist(), [[3, 3, 3, 3]])

    def test_all_candidate_edges_invalid_select_all_idle_regardless_of_revenue(self) -> None:
        gains = torch.ones((2, 3))
        costs = torch.zeros((2, 4, 3))
        valid = torch.zeros_like(costs, dtype=torch.bool)
        _, _, matching, decoded = self.run_pipeline(gains, costs, valid)
        expected = torch.arange(3, 7).expand(2, -1)
        self.assertTrue(torch.equal(matching.selected_columns, expected))
        self.assertTrue(bool((decoded.actions == 3).all()))

    def test_one_strong_candidate_is_exclusive_and_others_idle(self) -> None:
        gains = torch.tensor([[1.0, 0.0, 0.0]])
        costs = torch.ones((1, 4, 3))
        costs[0, :, 0] = torch.tensor([0.0, 0.1, 0.2, 0.3])
        valid = torch.ones_like(costs, dtype=torch.bool)
        _, _, matching, decoded = self.run_pipeline(gains, costs, valid)
        self.assertEqual(decoded.actions[0, 0].item(), 0)
        self.assertEqual(torch.count_nonzero(~decoded.idle_mask).item(), 1)
        self.assertEqual(torch.count_nonzero(matching.selected_columns < 3).item(), 1)

    def test_four_robot_specific_strong_candidates_assign_expected_diagonal(self) -> None:
        gains = torch.ones((1, 4))
        costs = torch.ones((1, 4, 4))
        costs[0, torch.arange(4), torch.arange(4)] = 0
        valid = torch.ones_like(costs, dtype=torch.bool)
        _, _, matching, decoded = self.run_pipeline(gains, costs, valid)
        self.assertEqual(matching.selected_columns.tolist(), [[0, 1, 2, 3]])
        self.assertEqual(decoded.actions.tolist(), [[0, 1, 2, 3]])

    def test_two_robots_preferring_same_shared_candidate_use_it_at_most_once(self) -> None:
        gains = torch.ones((1, 1))
        costs = torch.tensor([[[0.0], [0.2]]])
        valid = torch.ones_like(costs, dtype=torch.bool)
        _, _, matching, decoded = self.run_pipeline(gains, costs, valid)
        self.assertEqual(torch.count_nonzero(decoded.actions == 0).item(), 1)
        self.assertEqual(torch.count_nonzero(decoded.idle_mask).item(), 1)
        self.assertEqual(matching.total_utility.item(), 3.0)

    def test_global_matching_beats_duplicate_argmax_with_loser_forced_idle(self) -> None:
        gains = torch.tensor([[1.0, 0.9]])
        costs = torch.tensor([[[0.0, 0.0], [0.1, 1.0]]])
        valid = torch.ones_like(costs, dtype=torch.bool)
        utilities, _, matching, decoded = self.run_pipeline(gains, costs, valid)
        independent = utilities.candidate_utilities.argmax(dim=2)
        self.assertEqual(independent.tolist(), [[0, 0]])
        duplicate_repair_score = utilities.candidate_utilities[0, 0, 0]
        self.assertGreater(matching.total_utility.item(), duplicate_repair_score.item())
        self.assertEqual(decoded.actions.tolist(), [[1, 0]])
        self.assertAlmostEqual(matching.total_utility.item(), 5.6, places=5)

    def test_invalid_high_revenue_edge_is_never_selected(self) -> None:
        gains = torch.tensor([[1.0, 0.6]])
        costs = torch.zeros((1, 2, 2))
        valid = torch.tensor([[[False, True], [True, True]]])
        _, _, matching, decoded = self.run_pipeline(gains, costs, valid)
        self.assertEqual(matching.selected_columns.tolist(), [[1, 0]])
        self.assertEqual(decoded.actions.tolist(), [[1, 0]])

    def test_mixed_real_and_private_idle_assignment(self) -> None:
        gains = torch.tensor([[1.0, 0.8, 0.0]])
        costs = torch.ones((1, 4, 3))
        costs[0, 0, 0] = 0
        costs[0, 1, 1] = 0
        valid = torch.ones_like(costs, dtype=torch.bool)
        _, _, _, decoded = self.run_pipeline(gains, costs, valid)
        self.assertEqual(torch.count_nonzero(~decoded.idle_mask).item(), 2)
        self.assertEqual(set(decoded.actions[0][~decoded.idle_mask[0]].tolist()), {0, 1})

    def test_batched_environments_produce_different_patterns(self) -> None:
        gains = torch.tensor([[1.0, 0.0], [0.0, 1.0]])
        costs = torch.ones((2, 2, 2))
        costs[0, 0, 0] = 0
        costs[1, 1, 1] = 0
        valid = torch.ones_like(costs, dtype=torch.bool)
        _, _, _, decoded = self.run_pipeline(gains, costs, valid)
        self.assertEqual(decoded.actions.tolist(), [[0, 2], [2, 1]])

    def test_float32_and_float64_end_to_end(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                gains = torch.tensor([[1.0, 0.5]], dtype=dtype)
                costs = torch.tensor([[[0.0, 1.0], [1.0, 0.0]]], dtype=dtype)
                valid = torch.ones_like(costs, dtype=torch.bool)
                utilities, problem, matching, decoded = self.run_pipeline(
                    gains, costs, valid
                )
                self.assertEqual(utilities.candidate_utilities.dtype, dtype)
                self.assertEqual(problem.utilities.dtype, dtype)
                self.assertEqual(matching.total_utility.dtype, dtype)
                self.assertEqual(decoded.actions.device.type, "cpu")

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_end_to_end(self) -> None:
        gains = torch.tensor([[1.0, 0.5]], device="cuda:0")
        costs = torch.tensor(
            [[[0.0, 1.0], [1.0, 0.0]]], device="cuda:0"
        )
        valid = torch.ones_like(costs, dtype=torch.bool)
        utilities, problem, matching, decoded = self.run_pipeline(gains, costs, valid)
        self.assertEqual(utilities.candidate_utilities.device.type, "cuda")
        self.assertEqual(problem.utilities.device.type, "cuda")
        self.assertEqual(matching.selected_columns.device.type, "cuda")
        self.assertEqual(decoded.actions.device.type, "cuda")

    def test_tied_problem_attains_optimum_without_assignment_assertion(self) -> None:
        gains = torch.zeros((2, 3), dtype=torch.float64)
        costs = torch.zeros((2, 4, 3), dtype=torch.float64)
        valid = torch.ones_like(costs, dtype=torch.bool)
        utilities, _, matching, _ = self.run_pipeline(gains, costs, valid)
        self.assertTrue(torch.equal(matching.total_utility, torch.zeros(2, dtype=torch.float64)))
        self.assertEqual(
            torch.count_nonzero(
                utilities.candidate_utilities == utilities.idle_utilities.unsqueeze(2)
            ).item(),
            2 * 4 * 3,
        )

    def test_exact_zero_candidate_idle_ties_are_counted(self) -> None:
        gains = torch.tensor([[0.0, 0.5]])
        costs = torch.tensor([[[0.0, 1.0], [0.0, 1.0]]])
        valid = torch.ones_like(costs, dtype=torch.bool)
        utilities, _, matching, _ = self.run_pipeline(gains, costs, valid)
        ties = utilities.candidate_utilities == utilities.idle_utilities.unsqueeze(2)
        self.assertEqual(torch.count_nonzero(ties).item(), 2)
        self.assertAlmostEqual(matching.total_utility.item(), 0.5)

    def test_selected_real_actions_equal_real_matching_columns(self) -> None:
        gains = torch.tensor([[1.0, 0.8, 0.0]])
        costs = torch.ones((1, 4, 3))
        costs[0, 0, 0] = 0
        costs[0, 1, 1] = 0
        valid = torch.ones_like(costs, dtype=torch.bool)
        _, _, matching, decoded = self.run_pipeline(gains, costs, valid)
        real = matching.selected_columns < 3
        self.assertTrue(torch.equal(decoded.actions[real], matching.selected_columns[real]))


class HeuristicEndToEndStaticTests(unittest.TestCase):
    def test_no_epsilon_or_index_dependent_bias_in_runtime_source(self) -> None:
        source = HEURISTIC_PATH.read_text(encoding="utf-8")
        lowered = source.lower()
        self.assertNotIn("epsilon", lowered)
        tree = ast.parse(source, filename=str(HEURISTIC_PATH))
        names = {
            node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Name)
        }
        self.assertFalse(
            {"robot_index", "candidate_index", "robot_ids", "candidate_ids"} & names
        )
        calls = {
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertTrue(
            {
                "assemble_matching_problem",
                "solve_exact_max_weight_matching",
                "decode_matching_columns",
            }.isdisjoint(calls)
        )


if __name__ == "__main__":
    unittest.main()
