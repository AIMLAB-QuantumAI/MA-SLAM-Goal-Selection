"""Synthetic tests for the bounded TASK-010 heuristic rollout runner."""

from __future__ import annotations

import ast
from dataclasses import asdict, replace
import importlib.util
import json
import os
from pathlib import Path
import random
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
TOOL_PATH = Path(__file__).resolve().parents[1] / "tools" / "run_heuristic_rollout.py"
ROOT_PACKAGE = "task010_project"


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

exact_module = _load(
    f"{ROOT_PACKAGE}.goal_assignment.exact_matching",
    ASSIGNMENT_DIR / "exact_matching.py",
)
matching_module = _load(
    f"{ROOT_PACKAGE}.goal_assignment.matching_problem",
    ASSIGNMENT_DIR / "matching_problem.py",
)
heuristic_module = _load(
    f"{ROOT_PACKAGE}.goal_assignment.heuristic_utility",
    ASSIGNMENT_DIR / "heuristic_utility.py",
)
boundary_module = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.boundary",
    ADAPTER_DIR / "boundary.py",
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
rollout_module = _load(
    f"{ROOT_PACKAGE}.evaluation.heuristic_rollout",
    EVALUATION_DIR / "heuristic_rollout.py",
)

CandidateDecisionSnapshot = snapshot_module.CandidateDecisionSnapshot
VendorDecisionState = session_module.VendorDecisionState
VendorSessionMetadata = session_module.VendorSessionMetadata
VendorStepMetrics = session_module.VendorStepMetrics
VendorStepResult = session_module.VendorStepResult
VendorStepExecutionError = session_module.VendorStepExecutionError
RevenueHeuristicConfig = heuristic_module.RevenueHeuristicConfig
HeuristicRolloutConfig = rollout_module.HeuristicRolloutConfig
run_rollout = rollout_module.run_revenue_heuristic_rollout


def make_snapshot(
    *,
    gains: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0),
    costs: torch.Tensor | None = None,
    valid: torch.Tensor | None = None,
    dtype: torch.dtype = torch.float32,
    device: str = "cpu",
) -> object:
    robots = 4
    candidates = len(gains)
    pair = torch.zeros((1, robots, candidates, 6), dtype=dtype, device=device)
    if costs is None:
        pair[..., 2] = 1.0
    else:
        pair[..., 2] = costs.to(dtype=dtype, device=device)
    candidate = torch.zeros((1, candidates, 4), dtype=dtype, device=device)
    candidate[..., 0] = torch.tensor(gains, dtype=dtype, device=device)
    candidate[..., 1] = 1.0
    if valid is None:
        valid = torch.ones((1, robots, candidates), dtype=torch.bool, device=device)
    else:
        valid = valid.to(device=device, dtype=torch.bool)
    return CandidateDecisionSnapshot(
        pair_features=pair,
        candidate_features=candidate,
        candidate_slot_mask=torch.ones(
            (1, candidates), dtype=torch.bool, device=device
        ),
        candidate_valid_mask=valid,
        map_features=torch.zeros((1, 4, 128, 128), dtype=dtype, device=device),
        scalars=torch.zeros((1, robots, 3), dtype=dtype, device=device),
        robot_type=torch.tensor(
            [[[1, 0], [1, 0], [1, 0], [0, 1]]], dtype=dtype, device=device
        ),
        scan=torch.zeros((1, robots, 16), dtype=dtype, device=device),
    )


def step_spec(
    *,
    coverage: float = 0.5,
    reward: tuple[float, ...] = (-0.1, -0.1, -0.1, -0.1),
    delta: float = 0.0,
    distance: tuple[float, ...] = (0.0, 0.0, 0.0, 0.0),
    collision: tuple[bool, ...] = (False, False, False, False),
    terminated: bool = False,
    truncated: bool = False,
    frontiers: bool = True,
) -> dict[str, object]:
    return {
        "coverage": coverage,
        "reward": reward,
        "delta": delta,
        "distance": distance,
        "collision": collision,
        "terminated": terminated,
        "truncated": truncated,
        "frontiers": frontiers,
    }


class FakeSession:
    def __init__(
        self,
        snapshots: list[object],
        specifications: list[dict[str, object]],
        *,
        step_error: BaseException | None = None,
    ) -> None:
        assert len(snapshots) == len(specifications) + 1
        self.snapshots = snapshots
        self.specifications = specifications
        self.step_error = step_error
        self.step_count = 0
        self.close_count = 0
        self.received_decision_ids: list[int] = []
        self.received_actions: list[torch.Tensor] = []
        first = snapshots[0]
        self.metadata = VendorSessionMetadata(
            module_origins=(("marl_explore", "synthetic-only"),),
            cache_root=Path("synthetic-cache"),
            runs_root=Path("synthetic-runs"),
            batch_size=1,
            robot_count=4,
            candidate_count=first.candidate_count,
            source_observation_device=str(first.device),
        )

    @property
    def current_decision(self) -> object:
        return VendorDecisionState(0, self.snapshots[0])

    def step(self, *, decision_id: int, decoded_actions: object) -> object:
        self.received_decision_ids.append(decision_id)
        self.received_actions.append(decoded_actions.actions.clone())
        if self.step_error is not None:
            raise self.step_error
        if decision_id != self.step_count:
            raise AssertionError((decision_id, self.step_count))
        spec = self.specifications[self.step_count]
        device = self.snapshots[self.step_count].device
        dtype = self.snapshots[self.step_count].dtype
        self.step_count += 1
        terminated = torch.tensor([spec["terminated"]], dtype=torch.bool, device=device)
        truncated = torch.tensor([spec["truncated"]], dtype=torch.bool, device=device)
        return VendorStepResult(
            consumed_decision_id=decision_id,
            next_decision=VendorDecisionState(
                self.step_count, self.snapshots[self.step_count]
            ),
            reward=torch.tensor([spec["reward"]], dtype=dtype, device=device),
            terminated=terminated,
            truncated=truncated,
            auto_reset_mask=terminated | truncated,
            metrics=VendorStepMetrics(
                coverage=torch.tensor([spec["coverage"]], dtype=dtype, device=device),
                delta_area=torch.tensor([spec["delta"]], dtype=dtype, device=device),
                distance=torch.tensor([spec["distance"]], dtype=dtype, device=device),
                collided=torch.tensor([spec["collision"]], dtype=torch.bool, device=device),
                frontiers_exist=torch.tensor(
                    [spec["frontiers"]], dtype=torch.bool, device=device
                ),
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
    if isinstance(value, dict):
        return any(contains_tensor(k) or contains_tensor(v) for k, v in value.items())
    if isinstance(value, (tuple, list, set)):
        return any(contains_tensor(item) for item in value)
    if hasattr(value, "__dataclass_fields__"):
        return any(contains_tensor(v) for v in vars(value).values())
    return False


class RolloutTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.repository = Path(self.temporary.name) / "repository"
        environment = self.repository / "environment"
        rrt = environment / "rrt_marl"
        package = rrt / "marl_explore"
        package.mkdir(parents=True)
        for name in (
            "__init__", "config", "env", "frontier", "planner", "sensing"
        ):
            (package / f"{name}.py").write_text("", encoding="utf-8")
        self.map_pgm = rrt / "map.pgm"
        self.map_yaml = rrt / "map.yaml"
        self.map_pgm.write_text("P2\n1 1\n255\n254\n", encoding="ascii")
        self.map_yaml.write_text("resolution: 0.1\n", encoding="ascii")
        outputs = self.repository / "outputs"
        boundary = boundary_module.VendorAdapterConfig(
            repository_root=self.repository.resolve(),
            environment_root=environment,
            map_inputs=(self.map_pgm, self.map_yaml),
            mutable_outputs=boundary_module.MutableOutputRoots(
                cache=outputs / "cache",
                runs=outputs / "runs",
                checkpoints=outputs / "checkpoints",
                results=outputs / "results",
                plots=outputs / "plots",
                temporary=outputs / "temporary",
            ),
        ).resolve_and_validate()
        self.reset_config = reset_module.VendorResetConfig(
            boundary=boundary,
            map_pgm=self.map_pgm.resolve(),
            map_yaml=self.map_yaml.resolve(),
            spawns=((8.0, 0.0), (8.0, 2.7), (8.0, -2.5), (8.0, -5.0)),
            num_envs=1,
            device="cpu",
            cell=0.1,
            expected_robot_count=4,
            expected_candidate_count=4,
        )

    def config(
        self,
        *,
        maximum_decisions: int = 4,
        heuristic: object | None = None,
        reset_config: object | None = None,
    ) -> object:
        return HeuristicRolloutConfig(
            reset_config=reset_config or self.reset_config,
            heuristic_config=heuristic or RevenueHeuristicConfig(),
            seed=2026072010,
            maximum_decisions=maximum_decisions,
            experiment_id="EXP-TEST",
        )

    def run_fake(self, session: FakeSession, config: object | None = None) -> object:
        with mock.patch.object(
            rollout_module, "open_vendor_environment_session", return_value=session
        ):
            return run_rollout(config or self.config(maximum_decisions=len(session.specifications)))


class ConfigTests(RolloutTestCase):
    def test_error_hierarchy_and_canonical_config(self) -> None:
        for error in (
            rollout_module.HeuristicRolloutConfigError,
            rollout_module.HeuristicRolloutContractError,
            rollout_module.HeuristicRolloutExecutionError,
        ):
            self.assertTrue(issubclass(error, rollout_module.HeuristicRolloutError))
        config = self.config(maximum_decisions=60)
        self.assertEqual(config.reset_config.num_envs, 1)
        self.assertEqual(config.heuristic_config.information_gain_weight, 3.0)
        self.assertEqual(config.heuristic_config.path_cost_weight, 1.0)
        self.assertEqual(config.heuristic_config.idle_utility, 0.0)

    def test_rejects_num_envs_other_than_one(self) -> None:
        with self.assertRaises(rollout_module.HeuristicRolloutConfigError):
            self.config(reset_config=replace(self.reset_config, num_envs=2))

    def test_rejects_bool_noninteger_and_out_of_range_seed(self) -> None:
        for seed in (True, 1.5, "1", -1, 2**63):
            with self.subTest(seed=seed):
                with self.assertRaises(rollout_module.HeuristicRolloutConfigError):
                    HeuristicRolloutConfig(
                        self.reset_config, RevenueHeuristicConfig(), seed, 1
                    )

    def test_rejects_invalid_decision_horizon(self) -> None:
        for horizon in (True, 1.5, "1", 0, 61):
            with self.subTest(horizon=horizon):
                with self.assertRaises(rollout_module.HeuristicRolloutConfigError):
                    HeuristicRolloutConfig(
                        self.reset_config,
                        RevenueHeuristicConfig(),
                        0,
                        horizon,
                    )

    def test_custom_valid_heuristic_is_available_for_synthetic_test(self) -> None:
        config = self.config(
            heuristic=RevenueHeuristicConfig(2.0, 0.5, -0.25)
        )
        self.assertEqual(config.heuristic_config.idle_utility, -0.25)


class ControlFlowTests(RolloutTestCase):
    def test_one_step_terminated_and_no_step_after_done(self) -> None:
        snapshot = make_snapshot()
        session = FakeSession(
            [snapshot, make_snapshot()], [step_spec(terminated=True, coverage=0.95)]
        )
        result = self.run_fake(session, self.config(maximum_decisions=4))
        self.assertEqual(result.summary.end_reason, "terminated")
        self.assertTrue(result.summary.episode_success)
        self.assertEqual(session.step_count, 1)
        self.assertEqual(session.received_decision_ids, [0])

    def test_one_step_truncated(self) -> None:
        snapshot = make_snapshot()
        result = self.run_fake(
            FakeSession([snapshot, make_snapshot()], [step_spec(truncated=True)])
        )
        self.assertEqual(result.summary.end_reason, "truncated")
        self.assertFalse(result.summary.episode_success)
        self.assertTrue(result.summary.episode_truncated)

    def test_terminated_and_truncated_reason(self) -> None:
        snapshot = make_snapshot()
        result = self.run_fake(
            FakeSession(
                [snapshot, make_snapshot()],
                [step_spec(terminated=True, truncated=True)],
            )
        )
        self.assertEqual(result.summary.end_reason, "terminated_and_truncated")

    def test_multistep_decision_ids_then_termination(self) -> None:
        snapshots = [make_snapshot() for _ in range(4)]
        session = FakeSession(
            snapshots,
            [step_spec(), step_spec(), step_spec(terminated=True, coverage=0.95)],
        )
        result = self.run_fake(session)
        self.assertEqual(result.summary.decisions_executed, 3)
        self.assertEqual(session.received_decision_ids, [0, 1, 2])
        self.assertEqual([s.consumed_decision_id for s in result.steps], [0, 1, 2])
        self.assertEqual([s.next_decision_id for s in result.steps], [1, 2, 3])

    def test_runner_horizon_stops_without_another_step(self) -> None:
        snapshots = [make_snapshot() for _ in range(3)]
        session = FakeSession(snapshots, [step_spec(), step_spec()])
        result = self.run_fake(session, self.config(maximum_decisions=2))
        self.assertEqual(result.summary.end_reason, "runner_horizon")
        self.assertEqual(session.step_count, 2)

    def test_post_auto_reset_snapshot_is_not_scored(self) -> None:
        first = make_snapshot()
        post_reset = make_snapshot(gains=(1.0, 1.0, 1.0, 1.0))
        session = FakeSession(
            [first, post_reset], [step_spec(terminated=True, coverage=0.95)]
        )
        original = rollout_module.compute_revenue_heuristic_utilities
        with mock.patch.object(
            rollout_module,
            "compute_revenue_heuristic_utilities",
            wraps=original,
        ) as scorer:
            result = self.run_fake(session, self.config(maximum_decisions=4))
        self.assertEqual(scorer.call_count, 1)
        self.assertTrue(result.terminal_next_snapshot_was_post_auto_reset)


class PipelineAndCoordinationTests(RolloutTestCase):
    def test_all_negative_candidate_revenue_is_all_idle(self) -> None:
        snapshot = make_snapshot()
        result = self.run_fake(
            FakeSession([snapshot, make_snapshot()], [step_spec(terminated=True)])
        )
        step = result.steps[0]
        self.assertTrue(step.all_idle)
        self.assertEqual(step.decoded_external_actions, (4, 4, 4, 4))
        self.assertEqual(step.selected_matching_columns, (4, 5, 6, 7))
        self.assertEqual(step.idle_with_valid_candidate_count, 4)

    def test_positive_revenue_produces_exclusive_real_selections(self) -> None:
        costs = torch.ones((1, 4, 4))
        costs[0, torch.arange(4), torch.arange(4)] = 0
        snapshot = make_snapshot(gains=(1.0, 1.0, 1.0, 1.0), costs=costs)
        result = self.run_fake(
            FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        )
        actions = result.steps[0].decoded_external_actions
        self.assertEqual(set(actions), {0, 1, 2, 3})
        self.assertEqual(result.steps[0].real_selection_count, 4)

    def test_candidate_validity_object_is_passed_unchanged_to_assembly(self) -> None:
        snapshot = make_snapshot()
        observed: list[torch.Tensor] = []
        original = rollout_module.assemble_matching_problem

        def capture(candidate: object, idle: object, validity: torch.Tensor) -> object:
            observed.append(validity)
            return original(candidate, idle, validity)

        with mock.patch.object(
            rollout_module, "assemble_matching_problem", side_effect=capture
        ):
            self.run_fake(
                FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
            )
        self.assertIs(observed[0], snapshot.candidate_valid_mask)

    def test_invalid_high_utility_edge_is_never_selected(self) -> None:
        valid = torch.ones((1, 4, 2), dtype=torch.bool)
        valid[..., 0] = False
        snapshot = make_snapshot(gains=(1.0, 0.0), valid=valid)
        result = self.run_fake(
            FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        )
        self.assertNotIn(0, result.steps[0].decoded_external_actions)

    def test_one_shared_candidate_remains_exclusive_and_idle_repeats(self) -> None:
        snapshot = make_snapshot(gains=(1.0,), costs=torch.zeros((1, 4, 1)))
        result = self.run_fake(
            FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        )
        actions = result.steps[0].decoded_external_actions
        self.assertEqual(actions.count(0), 1)
        self.assertEqual(actions.count(1), 3)
        self.assertEqual(len(set(result.steps[0].selected_matching_columns)), 4)

    def test_gathered_score_and_independent_upper_bound_hold(self) -> None:
        snapshot = make_snapshot(gains=(1.0, 0.5, 0.0, 0.0))
        result = self.run_fake(
            FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        )
        step = result.steps[0]
        self.assertLessEqual(
            step.matching_total_utility,
            step.independent_unconstrained_utility + 1e-5,
        )
        self.assertGreaterEqual(step.exclusivity_cost, -1e-5)

    def test_exact_ties_and_independent_duplicate_pressure_are_counted(self) -> None:
        snapshot = make_snapshot(
            gains=(0.0, 0.0), costs=torch.zeros((1, 4, 2))
        )
        result = self.run_fake(
            FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        )
        step = result.steps[0]
        self.assertEqual(step.candidate_idle_tie_count, 4)
        self.assertEqual(step.multiple_best_candidate_tie_count, 4)
        self.assertEqual(step.selected_on_tie_count, 4)
        self.assertEqual(step.independent_duplicate_robot_excess, 3)
        self.assertTrue(step.independent_duplicate_exists)
        self.assertTrue(step.matching_differs_from_independent)
        self.assertEqual(result.summary.independent_duplicate_pressure_rounds, 1)


class MetricAggregationTests(RolloutTestCase):
    def aggregate_result(self) -> object:
        snapshots = [make_snapshot() for _ in range(4)]
        specs = [
            step_spec(
                coverage=0.79,
                reward=(1.0, 2.0, 3.0, 4.0),
                delta=1.0,
                distance=(1.0, 0.0, 2.0, 0.0),
                collision=(True, False, True, False),
            ),
            step_spec(
                coverage=0.80,
                reward=(0.5, 0.5, 0.5, 0.5),
                delta=2.0,
                distance=(0.0, 1.0, 0.0, 1.0),
                collision=(False, False, False, False),
            ),
            step_spec(
                coverage=0.95,
                reward=(-1.0, -2.0, -3.0, -4.0),
                delta=3.0,
                distance=(2.0, 2.0, 2.0, 2.0),
                collision=(False, True, False, False),
                terminated=True,
            ),
        ]
        return self.run_fake(FakeSession(snapshots, specs))

    def test_coverage_thresholds_and_delta_area(self) -> None:
        summary = self.aggregate_result().summary
        self.assertEqual(summary.first_decision_reaching_0_80, 1)
        self.assertEqual(summary.first_decision_reaching_0_90, 2)
        self.assertEqual(summary.first_decision_reaching_0_95, 2)
        self.assertAlmostEqual(summary.total_delta_area, 6.0)
        self.assertAlmostEqual(summary.maximum_transition_coverage, 0.95, places=6)

    def test_team_and_per_robot_return_accumulation(self) -> None:
        summary = self.aggregate_result().summary
        self.assertEqual(summary.per_robot_return, (0.5, 0.5, 0.5, 0.5))
        self.assertAlmostEqual(summary.cumulative_team_return, 2.0)

    def test_distance_collision_events_and_rounds(self) -> None:
        summary = self.aggregate_result().summary
        self.assertEqual(summary.per_robot_distance, (3.0, 3.0, 4.0, 3.0))
        self.assertAlmostEqual(summary.total_distance, 13.0)
        self.assertEqual(summary.collision_robot_events, 3)
        self.assertEqual(summary.collision_rounds, 2)

    def test_real_idle_counts_fraction_and_means(self) -> None:
        summary = self.aggregate_result().summary
        self.assertEqual(summary.real_selections, 0)
        self.assertEqual(summary.idle_selections, 12)
        self.assertEqual(summary.idle_fraction, 1.0)
        self.assertEqual(summary.all_idle_rounds, 3)
        self.assertEqual(summary.idle_with_valid_candidate_count, 12)
        self.assertEqual(summary.mean_valid_edge_count, 16.0)
        self.assertEqual(summary.mean_candidate_slot_count, 4.0)


class ResultAndStateTests(RolloutTestCase):
    def test_result_is_tensor_free_vendor_free_and_json_serializable(self) -> None:
        snapshot = make_snapshot()
        result = self.run_fake(
            FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        )
        self.assertFalse(contains_tensor(result))
        for value in vars(result).values():
            self.assertNotIsInstance(value, ModuleType)
            self.assertNotEqual(type(value).__name__, "ExploreMARLEnv")
        json.dumps(asdict(result), sort_keys=True, allow_nan=False)

    def test_trajectory_fingerprint_is_deterministic(self) -> None:
        first_snapshot = make_snapshot()
        first = self.run_fake(
            FakeSession(
                [first_snapshot, first_snapshot], [step_spec(terminated=True)]
            )
        )
        second_snapshot = make_snapshot()
        second = self.run_fake(
            FakeSession(
                [second_snapshot, second_snapshot], [step_spec(terminated=True)]
            )
        )
        self.assertEqual(
            first.summary.trajectory_fingerprint,
            second.summary.trajectory_fingerprint,
        )

    def test_python_numpy_and_torch_cpu_rng_states_are_restored(self) -> None:
        python_before = random.getstate()
        numpy_before = np.random.get_state()
        torch_before = torch.get_rng_state().clone()
        snapshot = make_snapshot()
        session = FakeSession([snapshot, snapshot], [step_spec(terminated=True)])

        def open_and_consume(config: object) -> FakeSession:
            random.random()
            np.random.random()
            torch.rand(3)
            return session

        with mock.patch.object(
            rollout_module,
            "open_vendor_environment_session",
            side_effect=open_and_consume,
        ):
            result = run_rollout(self.config(maximum_decisions=1))
        self.assertTrue(result.rng_states_restored)
        self.assertEqual(random.getstate(), python_before)
        numpy_after = np.random.get_state()
        self.assertEqual(numpy_after[0], numpy_before[0])
        self.assertTrue(np.array_equal(numpy_after[1], numpy_before[1]))
        self.assertEqual(numpy_after[2:], numpy_before[2:])
        self.assertTrue(torch.equal(torch.get_rng_state(), torch_before))

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_rng_states_and_cuda_path(self) -> None:
        before = [state.clone() for state in torch.cuda.get_rng_state_all()]
        snapshot = make_snapshot(device="cuda:0")
        session = FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        config = self.config(
            maximum_decisions=1,
            reset_config=replace(self.reset_config, device="cuda:0"),
        )
        result = self.run_fake(session, config)
        after = torch.cuda.get_rng_state_all()
        self.assertTrue(all(torch.equal(a, b) for a, b in zip(after, before)))
        self.assertEqual(result.source_observation_device, "cuda:0")

    def test_cpu_float32_and_float64_paths(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                snapshot = make_snapshot(dtype=dtype)
                result = self.run_fake(
                    FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
                )
                self.assertEqual(result.summary.decisions_executed, 1)

    def test_session_closes_after_success(self) -> None:
        snapshot = make_snapshot()
        session = FakeSession([snapshot, snapshot], [step_spec(terminated=True)])
        self.run_fake(session)
        self.assertEqual(session.close_count, 1)

    def test_session_closes_after_scoring_failure(self) -> None:
        snapshot = make_snapshot()
        session = FakeSession([snapshot, snapshot], [step_spec()])
        with mock.patch.object(
            rollout_module,
            "compute_revenue_heuristic_utilities",
            side_effect=heuristic_module.HeuristicUtilityInputError("synthetic"),
        ):
            with self.assertRaises(heuristic_module.HeuristicUtilityInputError):
                self.run_fake(session)
        self.assertEqual(session.close_count, 1)

    def test_session_closes_after_step_failure(self) -> None:
        snapshot = make_snapshot()
        session = FakeSession(
            [snapshot, snapshot],
            [step_spec()],
            step_error=VendorStepExecutionError("synthetic"),
        )
        with self.assertRaises(VendorStepExecutionError):
            self.run_fake(session)
        self.assertEqual(session.close_count, 1)


class StaticStructureTests(unittest.TestCase):
    def test_runtime_has_no_direct_vendor_model_training_or_mutation_import(self) -> None:
        source = (EVALUATION_DIR / "heuristic_rollout.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports: list[str] = []
        calls: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name.lower() for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append((node.module or "").lower())
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    calls.append(node.func.id.lower())
                elif isinstance(node.func, ast.Attribute):
                    calls.append(node.func.attr.lower())
        for forbidden in (
            "marl_explore", "skrl", "isaaclab", "isaacsim", "subprocess"
        ):
            self.assertFalse(any(forbidden in item for item in imports), forbidden)
        for forbidden in (
            "backward", "optimizer", "train", "evaluate", "save", "savefig",
            "commit_one", "apply_tentative", "reset", "popen", "check_call",
        ):
            self.assertNotIn(forbidden, calls)
        self.assertNotIn("torch.nn.Module", source)

    def test_runtime_has_no_checkpoint_plot_or_result_writer(self) -> None:
        tree = ast.parse((EVALUATION_DIR / "heuristic_rollout.py").read_text(encoding="utf-8"))
        attributes = {
            node.func.attr.lower()
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        self.assertEqual(
            attributes
            & {"write_text", "write_bytes", "open", "save", "savefig", "replace"},
            set(),
        )

    def test_cli_has_no_direct_vendor_import_subprocess_model_or_checkpoint(self) -> None:
        source = TOOL_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name.lower() for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append((node.module or "").lower())
        for forbidden in (
            "marl_explore", "subprocess", "skrl", "isaaclab", "isaacsim"
        ):
            self.assertFalse(any(forbidden in item for item in imports), forbidden)
        for forbidden in ("torch.nn.Module", "optimizer", "load_state_dict", "savefig"):
            self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
