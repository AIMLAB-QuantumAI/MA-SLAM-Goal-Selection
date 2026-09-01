"""Pure-tensor assemble, exact-solve, and decode integration tests."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import unittest

import torch


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ASSIGNMENT_ROOT = PROJECT_ROOT / "isaac_marl" / "goal_assignment"
MATCHING_PATH = ASSIGNMENT_ROOT / "matching_problem.py"
SOLVER_PATH = ASSIGNMENT_ROOT / "exact_matching.py"
MATCHING_MODULE_NAME = "_task005_matching_problem_e2e"
SOLVER_MODULE_NAME = "_task004_exact_matching_for_task005"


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


M = _load_file(MATCHING_MODULE_NAME, MATCHING_PATH)
S = _load_file(SOLVER_MODULE_NAME, SOLVER_PATH)


class MatchingProblemEndToEndTests(unittest.TestCase):
    """Exercise the explicit assemble -> exact solve -> decode pipeline."""

    @classmethod
    def tearDownClass(cls) -> None:
        sys.modules.pop(MATCHING_MODULE_NAME, None)
        sys.modules.pop(SOLVER_MODULE_NAME, None)

    def run_pipeline(
        self,
        candidate_utilities: torch.Tensor,
        idle_utilities: torch.Tensor,
        candidate_valid_mask: torch.Tensor,
    ):
        problem = M.assemble_matching_problem(
            candidate_utilities,
            idle_utilities,
            candidate_valid_mask,
        )
        result = S.solve_exact_max_weight_matching(
            problem.utilities,
            problem.valid_mask,
        )
        decoded = M.decode_matching_columns(problem, result.selected_columns)
        environments, robots, candidates = candidate_utilities.shape
        self.assertEqual(problem.utilities.shape, (environments, robots, candidates + robots))
        self.assertEqual(result.selected_columns.shape, (environments, robots))
        self.assertEqual(decoded.actions.shape, (environments, robots))
        self.assertEqual(decoded.actions.dtype, torch.int64)
        self.assertEqual(decoded.actions.device, candidate_utilities.device)
        selected_valid = problem.valid_mask.gather(
            2,
            result.selected_columns.unsqueeze(2),
        ).squeeze(2)
        self.assertTrue(bool(selected_valid.all()))
        sorted_columns = result.selected_columns.sort(dim=1).values
        if robots > 1:
            self.assertFalse(bool((sorted_columns[:, 1:] == sorted_columns[:, :-1]).any()))
        gathered = problem.utilities.gather(
            2,
            result.selected_columns.unsqueeze(2),
        ).squeeze(2).sum(dim=1)
        torch.testing.assert_close(result.total_utility, gathered)
        private = result.selected_columns >= candidates
        robot_ids = torch.arange(robots, device=result.selected_columns.device).unsqueeze(0)
        self.assertTrue(
            bool(
                (
                    ~private
                    | (result.selected_columns == candidates + robot_ids)
                ).all()
            )
        )
        self.assertTrue(torch.equal(decoded.idle_mask, private))
        self.assertTrue(
            torch.equal(
                decoded.actions[~private],
                result.selected_columns[~private],
            )
        )
        if bool(private.any()):
            self.assertTrue(bool((decoded.actions[private] == candidates).all()))
        return problem, result, decoded

    def test_all_candidates_invalid_selects_unique_private_idle_and_decodes_all_k(self) -> None:
        environments, robots, candidates = 2, 4, 3
        candidate = torch.full((environments, robots, candidates), 1000.0)
        idle = torch.zeros((environments, robots))
        valid = torch.zeros_like(candidate, dtype=torch.bool)
        _, result, decoded = self.run_pipeline(candidate, idle, valid)
        expected_columns = torch.arange(candidates, candidates + robots).expand(environments, -1)
        self.assertTrue(torch.equal(result.selected_columns, expected_columns))
        self.assertTrue(bool((decoded.actions == candidates).all()))
        self.assertEqual(len(set(result.selected_columns[0].tolist())), robots)
        self.assertEqual(len(set(decoded.actions[0].tolist())), 1)

    def test_strong_real_candidates_produce_expected_exclusive_assignment(self) -> None:
        candidate = torch.tensor(
            [[[20.0, 1.0, 2.0], [3.0, 19.0, 4.0], [5.0, 6.0, 18.0]]]
        )
        idle = torch.zeros((1, 3))
        valid = torch.ones_like(candidate, dtype=torch.bool)
        _, result, decoded = self.run_pipeline(candidate, idle, valid)
        self.assertEqual(result.selected_columns.tolist(), [[0, 1, 2]])
        self.assertEqual(decoded.actions.tolist(), [[0, 1, 2]])

    def test_negative_candidates_make_idle_preferable(self) -> None:
        candidate = -torch.arange(1.0, 13.0).reshape(1, 4, 3)
        idle = torch.zeros((1, 4))
        valid = torch.ones_like(candidate, dtype=torch.bool)
        _, result, decoded = self.run_pipeline(candidate, idle, valid)
        self.assertEqual(result.selected_columns.tolist(), [[3, 4, 5, 6]])
        self.assertEqual(decoded.actions.tolist(), [[3, 3, 3, 3]])

    def test_mixed_real_and_private_assignment_is_selected(self) -> None:
        candidate = torch.tensor(
            [[
                [12.0, 1.0, 0.0],
                [1.0, 11.0, 0.0],
                [-3.0, -4.0, -5.0],
                [0.0, 1.0, 10.0],
            ]]
        )
        idle = torch.zeros((1, 4))
        valid = torch.ones_like(candidate, dtype=torch.bool)
        _, result, decoded = self.run_pipeline(candidate, idle, valid)
        self.assertEqual(result.selected_columns.tolist(), [[0, 1, 5, 2]])
        self.assertEqual(decoded.actions.tolist(), [[0, 1, 3, 2]])

    def test_invalid_high_utility_edges_are_never_selected(self) -> None:
        candidate = torch.tensor([[[1000.0, 5.0], [6.0, 1000.0]]])
        idle = torch.full((1, 2), -10.0)
        valid = torch.tensor([[[False, True], [True, False]]])
        _, result, decoded = self.run_pipeline(candidate, idle, valid)
        self.assertEqual(result.selected_columns.tolist(), [[1, 0]])
        self.assertEqual(decoded.actions.tolist(), [[1, 0]])

    def test_batched_environments_choose_different_patterns(self) -> None:
        candidate = torch.tensor(
            [
                [[9.0, 1.0], [1.0, 8.0]],
                [[-5.0, -4.0], [7.0, -6.0]],
            ]
        )
        idle = torch.zeros((2, 2))
        valid = torch.ones_like(candidate, dtype=torch.bool)
        _, result, decoded = self.run_pipeline(candidate, idle, valid)
        self.assertEqual(result.selected_columns[0].tolist(), [0, 1])
        self.assertEqual(result.selected_columns[1].tolist(), [2, 0])
        self.assertEqual(decoded.actions.tolist(), [[0, 1], [2, 0]])

    def test_float32_and_float64_cpu_pipeline(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                candidate = torch.tensor(
                    [[[8.0, 1.0], [2.0, 7.0]]],
                    dtype=dtype,
                )
                problem, result, decoded = self.run_pipeline(
                    candidate,
                    torch.zeros((1, 2), dtype=dtype),
                    torch.ones_like(candidate, dtype=torch.bool),
                )
                self.assertEqual(problem.utilities.dtype, dtype)
                self.assertEqual(result.total_utility.dtype, dtype)
                self.assertEqual(decoded.actions.device.type, "cpu")

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_pipeline_and_unique_optimum_match_cpu(self) -> None:
        generator = torch.Generator(device="cpu").manual_seed(2026071905)
        candidate_cpu = torch.randn(
            (8, 4, 7),
            generator=generator,
            dtype=torch.float64,
        )
        offsets = torch.arange(8 * 4 * 7, dtype=torch.float64).reshape(8, 4, 7)
        candidate_cpu = candidate_cpu + offsets * 1e-5
        idle_cpu = torch.full((8, 4), -20.0, dtype=torch.float64)
        valid_cpu = torch.ones_like(candidate_cpu, dtype=torch.bool)
        _, cpu_result, cpu_decoded = self.run_pipeline(
            candidate_cpu,
            idle_cpu,
            valid_cpu,
        )
        _, cuda_result, cuda_decoded = self.run_pipeline(
            candidate_cpu.cuda(),
            idle_cpu.cuda(),
            valid_cpu.cuda(),
        )
        self.assertEqual(cuda_result.selected_columns.device.type, "cuda")
        self.assertEqual(cuda_decoded.actions.device.type, "cuda")
        self.assertTrue(
            torch.equal(
                cpu_result.selected_columns,
                cuda_result.selected_columns.cpu(),
            )
        )
        self.assertTrue(
            torch.equal(
                cpu_decoded.actions,
                cuda_decoded.actions.cpu(),
            )
        )
        torch.testing.assert_close(
            cpu_result.total_utility,
            cuda_result.total_utility.cpu(),
        )


if __name__ == "__main__":
    unittest.main()
