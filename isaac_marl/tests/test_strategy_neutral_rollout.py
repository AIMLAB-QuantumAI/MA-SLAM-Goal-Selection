"""Synthetic FakeSession tests for the TASK-012 strategy-neutral rollout."""

from __future__ import annotations

from dataclasses import asdict, replace
import importlib.util
import json
import random
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest import mock

import numpy as np
import torch


PROJECT_PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "isaac_marl"
ADAPTER_DIR = PROJECT_PACKAGE_ROOT / "integrations" / "rrt_marl_vendor"
ASSIGNMENT_DIR = PROJECT_PACKAGE_ROOT / "goal_assignment"
EVALUATION_DIR = PROJECT_PACKAGE_ROOT / "evaluation"
ROOT_PACKAGE = "task012_rollout"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_namespace(ROOT_PACKAGE, PROJECT_PACKAGE_ROOT)
_namespace(f"{ROOT_PACKAGE}.goal_assignment", ASSIGNMENT_DIR)
_namespace(f"{ROOT_PACKAGE}.integrations", PROJECT_PACKAGE_ROOT / "integrations")
_namespace(f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor", ADAPTER_DIR)
_namespace(f"{ROOT_PACKAGE}.evaluation", EVALUATION_DIR)
for short in ("exact_matching", "greedy_sequential", "matching_problem", "heuristic_utility"):
    _load(f"{ROOT_PACKAGE}.goal_assignment.{short}", ASSIGNMENT_DIR / f"{short}.py")
boundary_module = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.boundary", ADAPTER_DIR / "boundary.py"
)
snapshot_module = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.observation_snapshot",
    ADAPTER_DIR / "observation_snapshot.py",
)
reset_module = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.runtime_reset",
    ADAPTER_DIR / "runtime_reset.py",
)
session_module = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.runtime_session",
    ADAPTER_DIR / "runtime_session.py",
)
assignment_module = _load(
    f"{ROOT_PACKAGE}.evaluation.assignment_strategy",
    EVALUATION_DIR / "assignment_strategy.py",
)
heuristic_module = sys.modules[f"{ROOT_PACKAGE}.goal_assignment.heuristic_utility"]
rollout_module = _load(
    f"{ROOT_PACKAGE}.evaluation.heuristic_rollout",
    EVALUATION_DIR / "heuristic_rollout.py",
)


def make_snapshot(
    *,
    strict: bool = False,
    marker: float = 0.0,
    dtype: torch.dtype = torch.float64,
    device: str = "cpu",
) -> object:
    robots = candidates = 2
    pair = torch.zeros((1, robots, candidates, 6), dtype=dtype, device=device)
    candidate = torch.zeros((1, candidates, 4), dtype=dtype, device=device)
    if strict:
        pair[0, :, :, 2] = torch.tensor(
            [[0.90, 0.00], [0.00, 0.09]], dtype=dtype, device=device
        )
        candidate[0, :, 0] = torch.tensor([1.0, 0.09], dtype=dtype, device=device)
    candidate[..., 1] = 1.0
    maps = torch.zeros((1, 4, 128, 128), dtype=dtype, device=device)
    maps[0, 0, 0, 0] = marker
    return snapshot_module.CandidateDecisionSnapshot(
        pair_features=pair,
        candidate_features=candidate,
        candidate_slot_mask=torch.ones((1, candidates), dtype=torch.bool, device=device),
        candidate_valid_mask=torch.ones((1, robots, candidates), dtype=torch.bool, device=device),
        map_features=maps,
        scalars=torch.zeros((1, robots, 3), dtype=dtype, device=device),
        robot_type=torch.tensor([[[1, 0], [0, 1]]], dtype=dtype, device=device),
        scan=torch.zeros((1, robots, 16), dtype=dtype, device=device),
    )


def step_spec(*, terminated: bool = False, truncated: bool = False, coverage: float = 0.5) -> dict[str, object]:
    return {"terminated": terminated, "truncated": truncated, "coverage": coverage}


class FakeSession:
    def __init__(self, snapshots: list[object], specs: list[dict[str, object]], *, step_error: BaseException | None = None) -> None:
        assert len(snapshots) == len(specs) + 1
        self.snapshots = snapshots
        self.specs = specs
        self.step_error = step_error
        self.step_count = 0
        self.close_count = 0
        self.received_ids: list[int] = []
        self.received_actions: list[tuple[int, ...]] = []
        first = snapshots[0]
        self.metadata = session_module.VendorSessionMetadata(
            module_origins=(("synthetic", "project-only"),),
            cache_root=Path("synthetic-cache"),
            runs_root=Path("synthetic-runs"),
            batch_size=1,
            robot_count=2,
            candidate_count=2,
            source_observation_device=str(first.device),
        )

    @property
    def current_decision(self) -> object:
        return session_module.VendorDecisionState(0, self.snapshots[0])

    def step(self, *, decision_id: int, decoded_actions: object) -> object:
        self.received_ids.append(decision_id)
        self.received_actions.append(tuple(int(v) for v in decoded_actions.actions[0].cpu().tolist()))
        if self.step_error is not None:
            raise self.step_error
        if decision_id != self.step_count:
            raise AssertionError((decision_id, self.step_count))
        spec = self.specs[self.step_count]
        current = self.snapshots[self.step_count]
        dtype, device = current.dtype, current.device
        self.step_count += 1
        terminated = torch.tensor([spec["terminated"]], dtype=torch.bool, device=device)
        truncated = torch.tensor([spec["truncated"]], dtype=torch.bool, device=device)
        return session_module.VendorStepResult(
            consumed_decision_id=decision_id,
            next_decision=session_module.VendorDecisionState(
                self.step_count, self.snapshots[self.step_count]
            ),
            reward=torch.tensor([[1.0, -0.5]], dtype=dtype, device=device),
            terminated=terminated,
            truncated=truncated,
            auto_reset_mask=terminated | truncated,
            metrics=session_module.VendorStepMetrics(
                coverage=torch.tensor([spec["coverage"]], dtype=dtype, device=device),
                delta_area=torch.tensor([1.0], dtype=dtype, device=device),
                distance=torch.tensor([[2.0, 3.0]], dtype=dtype, device=device),
                collided=torch.tensor([[False, False]], dtype=torch.bool, device=device),
                frontiers_exist=torch.tensor([True], dtype=torch.bool, device=device),
            ),
        )

    def close(self) -> None:
        self.close_count += 1

    def __enter__(self) -> "FakeSession":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> bool:
        self.close()
        return False


def contains_tensor(value: object) -> bool:
    if isinstance(value, torch.Tensor):
        return True
    if isinstance(value, (tuple, list, set)):
        return any(contains_tensor(item) for item in value)
    if isinstance(value, dict):
        return any(contains_tensor(item) for item in value.values())
    if hasattr(value, "__dataclass_fields__"):
        return any(contains_tensor(item) for item in vars(value).values())
    return False


class StrategyNeutralRolloutTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        repository = Path(self.temporary.name) / "repo"
        environment = repository / "environment"
        package = environment / "rrt_marl" / "marl_explore"
        package.mkdir(parents=True)
        for name in ("__init__", "config", "env", "frontier", "planner", "sensing"):
            (package / f"{name}.py").write_text("", encoding="utf-8")
        pgm = environment / "rrt_marl" / "map.pgm"
        yaml = environment / "rrt_marl" / "map.yaml"
        pgm.write_text("P2\n1 1\n255\n254\n", encoding="ascii")
        yaml.write_text("resolution: 0.1\n", encoding="ascii")
        outputs = repository / "outputs"
        boundary = boundary_module.VendorAdapterConfig(
            repository_root=repository.resolve(),
            environment_root=environment,
            map_inputs=(pgm, yaml),
            mutable_outputs=boundary_module.MutableOutputRoots(
                cache=outputs / "cache", runs=outputs / "runs",
                checkpoints=outputs / "checkpoints", results=outputs / "results",
                plots=outputs / "plots", temporary=outputs / "temporary",
            ),
        ).resolve_and_validate()
        self.reset_config = reset_module.VendorResetConfig(
            boundary=boundary, map_pgm=pgm.resolve(), map_yaml=yaml.resolve(),
            spawns=((0.0, 0.0), (1.0, 0.0)), num_envs=1, device="cpu",
            cell=0.1, expected_robot_count=2, expected_candidate_count=2,
        )
        self.heuristic = heuristic_module.RevenueHeuristicConfig(100.0, 100.0, -100.0)

    def legacy_config(self, *, maximum: int = 3, heuristic: object | None = None) -> object:
        return rollout_module.HeuristicRolloutConfig(
            self.reset_config,
            heuristic or self.heuristic,
            2026072012,
            maximum,
            "SYNTHETIC-TASK-012",
        )

    def rich_config(self, kind: object, *, order: tuple[int, ...] = (0, 1), maximum: int = 3, heuristic: object | None = None) -> object:
        return rollout_module.StrategyNeutralHeuristicRolloutConfig(
            self.legacy_config(maximum=maximum, heuristic=heuristic),
            assignment_module.AssignmentStrategyConfig(kind, order),
        )

    def run_fake(self, session: FakeSession, kind: object, **kwargs: object) -> object:
        with mock.patch.object(rollout_module, "open_vendor_environment_session", return_value=session):
            return rollout_module.run_strategy_neutral_revenue_heuristic_rollout(
                self.rich_config(kind, maximum=len(session.specs), **kwargs)
            )


class ExecutionAndPairedMetricTests(StrategyNeutralRolloutTestCase):
    def test_exact_and_greedy_execute_different_actions_and_not_counterfactual(self) -> None:
        snapshot = make_snapshot(strict=True)
        exact_session = FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        exact = self.run_fake(exact_session, assignment_module.AssignmentStrategyKind.EXACT)
        greedy_session = FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        greedy = self.run_fake(greedy_session, assignment_module.AssignmentStrategyKind.GREEDY_SEQUENTIAL)
        self.assertEqual(exact_session.received_actions, [(1, 0)])
        self.assertEqual(greedy_session.received_actions, [(0, 1)])
        self.assertEqual(exact.steps[0].exact_total_utility, 109.0)
        self.assertEqual(exact.steps[0].greedy_total_utility, 10.0)
        self.assertEqual(exact.steps[0].exact_minus_greedy_utility, 99.0)
        self.assertEqual(exact.steps[0].exact_greedy_assignment_difference_count, 2)
        self.assertNotIn(tuple(exact.steps[0].greedy_selected_matching_columns), exact_session.received_actions)
        self.assertNotIn(tuple(greedy.steps[0].exact_selected_matching_columns), greedy_session.received_actions)

    def test_one_problem_per_decision_and_decode_only_selected_property(self) -> None:
        snapshot = make_snapshot(strict=True)
        session = FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        paired_results = []
        decoded_inputs = []
        original_pair = rollout_module.solve_paired_assignment
        original_decode = rollout_module.decode_matching_columns

        def pair(*args: object, **kwargs: object) -> object:
            result = original_pair(*args, **kwargs)
            paired_results.append(result)
            return result

        def decode(problem: object, selected: torch.Tensor) -> object:
            decoded_inputs.append(selected)
            return original_decode(problem, selected)

        with mock.patch.object(rollout_module, "solve_paired_assignment", side_effect=pair) as paired, mock.patch.object(
            rollout_module, "decode_matching_columns", side_effect=decode
        ) as decoder:
            self.run_fake(session, assignment_module.AssignmentStrategyKind.EXACT)
        self.assertEqual(paired.call_count, 1)
        self.assertEqual(decoder.call_count, 1)
        self.assertIs(decoded_inputs[0], paired_results[0].selected_columns)

    def test_equal_score_different_assignment_is_recorded(self) -> None:
        snapshot = make_snapshot()
        neutral = heuristic_module.RevenueHeuristicConfig(1.0, 0.0, 0.0)
        result = self.run_fake(
            FakeSession([snapshot, snapshot], [step_spec(terminated=True)]),
            assignment_module.AssignmentStrategyKind.EXACT,
            heuristic=neutral,
        )
        step = result.steps[0]
        self.assertEqual(step.exact_minus_greedy_utility, 0.0)
        self.assertTrue(step.exact_greedy_utilities_tied)
        self.assertTrue(step.exact_greedy_assignments_differ)

    def test_three_step_summary_cumulative_metrics_and_ids(self) -> None:
        snapshots = [make_snapshot(strict=True) for _ in range(4)]
        session = FakeSession(
            snapshots,
            [step_spec(), step_spec(), step_spec(terminated=True, coverage=0.95)],
        )
        result = self.run_fake(session, assignment_module.AssignmentStrategyKind.GREEDY_SEQUENTIAL)
        self.assertEqual(session.received_ids, [0, 1, 2])
        self.assertEqual(result.summary.cumulative_exact_assignment_utility, 327.0)
        self.assertEqual(result.summary.cumulative_greedy_assignment_utility, 30.0)
        self.assertEqual(result.summary.cumulative_exact_minus_greedy_utility, 297.0)
        self.assertEqual(result.summary.cumulative_executed_assignment_utility, 30.0)
        self.assertEqual(result.summary.exact_greedy_disagreement_rounds, 3)
        self.assertEqual(result.summary.exact_greedy_robot_decision_differences, 6)
        self.assertEqual(result.summary.greedy_robot_order, (0, 1))


class FingerprintControlAndCompatibilityTests(StrategyNeutralRolloutTestCase):
    def test_same_and_changed_initial_snapshot_fingerprints(self) -> None:
        first = make_snapshot(strict=True)
        same = make_snapshot(strict=True)
        changed = make_snapshot(strict=True, marker=0.25)
        first_result = self.run_fake(FakeSession([first, first], [step_spec(terminated=True)]), assignment_module.AssignmentStrategyKind.EXACT)
        same_result = self.run_fake(FakeSession([same, same], [step_spec(terminated=True)]), assignment_module.AssignmentStrategyKind.GREEDY_SEQUENTIAL)
        changed_result = self.run_fake(FakeSession([changed, changed], [step_spec(terminated=True)]), assignment_module.AssignmentStrategyKind.EXACT)
        self.assertEqual(first_result.summary.initial_decision_fingerprint, same_result.summary.initial_decision_fingerprint)
        self.assertNotEqual(first_result.summary.initial_decision_fingerprint, changed_result.summary.initial_decision_fingerprint)

    def test_post_auto_reset_snapshot_is_not_scored_or_fingerprinted(self) -> None:
        initial = make_snapshot(strict=True)
        post_reset = make_snapshot(marker=0.75)
        session = FakeSession([initial, post_reset], [step_spec(terminated=True, coverage=0.95)])
        with mock.patch.object(rollout_module, "fingerprint_candidate_decision_snapshot", wraps=assignment_module.fingerprint_candidate_decision_snapshot) as fingerprinter, mock.patch.object(
            rollout_module, "compute_revenue_heuristic_utilities", wraps=heuristic_module.compute_revenue_heuristic_utilities
        ) as scorer:
            result = self.run_fake(session, assignment_module.AssignmentStrategyKind.EXACT)
        self.assertEqual(fingerprinter.call_count, 1)
        self.assertEqual(scorer.call_count, 1)
        self.assertTrue(result.terminal_next_snapshot_was_post_auto_reset)

    def test_horizon_termination_and_truncation(self) -> None:
        snapshot = make_snapshot(strict=True)
        horizon = self.run_fake(
            FakeSession([snapshot, snapshot, snapshot], [step_spec(), step_spec()]),
            assignment_module.AssignmentStrategyKind.EXACT,
        )
        self.assertEqual(horizon.summary.legacy_summary.end_reason, "runner_horizon")
        terminated = self.run_fake(
            FakeSession([snapshot, snapshot], [step_spec(terminated=True)]),
            assignment_module.AssignmentStrategyKind.EXACT,
        )
        truncated = self.run_fake(
            FakeSession([snapshot, snapshot], [step_spec(truncated=True)]),
            assignment_module.AssignmentStrategyKind.EXACT,
        )
        self.assertEqual(terminated.summary.legacy_summary.end_reason, "terminated")
        self.assertEqual(truncated.summary.legacy_summary.end_reason, "truncated")

    def test_cleanup_rng_tensor_free_and_strict_json(self) -> None:
        python_before = random.getstate()
        numpy_before = np.random.get_state()
        torch_before = torch.get_rng_state().clone()
        snapshot = make_snapshot(strict=True)
        session = FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        result = self.run_fake(session, assignment_module.AssignmentStrategyKind.EXACT)
        self.assertEqual(session.close_count, 1)
        self.assertTrue(result.rng_states_restored)
        self.assertEqual(random.getstate(), python_before)
        numpy_after = np.random.get_state()
        self.assertEqual(numpy_after[0], numpy_before[0])
        self.assertTrue(np.array_equal(numpy_after[1], numpy_before[1]))
        self.assertEqual(numpy_after[2:], numpy_before[2:])
        self.assertTrue(torch.equal(torch.get_rng_state(), torch_before))
        self.assertFalse(contains_tensor(result))
        json.dumps(asdict(result), sort_keys=True, allow_nan=False)

    def test_cleanup_after_failure(self) -> None:
        snapshot = make_snapshot(strict=True)
        session = FakeSession(
            [snapshot, snapshot], [step_spec()],
            step_error=session_module.VendorStepExecutionError("synthetic"),
        )
        with self.assertRaises(session_module.VendorStepExecutionError):
            self.run_fake(session, assignment_module.AssignmentStrategyKind.EXACT)
        self.assertEqual(session.close_count, 1)

    def test_legacy_exact_wrapper_projection_and_fingerprint_determinism(self) -> None:
        snapshot = make_snapshot(strict=True)
        first_session = FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        with mock.patch.object(rollout_module, "open_vendor_environment_session", return_value=first_session):
            legacy = rollout_module.run_revenue_heuristic_rollout(self.legacy_config(maximum=1))
        self.assertIsInstance(legacy, rollout_module.HeuristicRolloutResult)
        self.assertEqual(first_session.received_actions, [(1, 0)])
        second_session = FakeSession([make_snapshot(strict=True), make_snapshot(strict=True)], [step_spec(terminated=True)])
        with mock.patch.object(rollout_module, "open_vendor_environment_session", return_value=second_session):
            second = rollout_module.run_revenue_heuristic_rollout(self.legacy_config(maximum=1))
        self.assertEqual(legacy.summary.trajectory_fingerprint, second.summary.trajectory_fingerprint)


if __name__ == "__main__":
    unittest.main()
