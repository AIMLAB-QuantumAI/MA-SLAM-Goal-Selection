"""Synthetic replay, Bellman, exploration, and target-copy tests for TASK-017."""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError, replace
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
import unittest
from unittest import mock

import torch
from torch import nn


PROJECT = Path(__file__).resolve().parents[1] / "isaac_marl"
ROOT = "task017_learning"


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


_namespace(ROOT, PROJECT)
_namespace(f"{ROOT}.goal_assignment", PROJECT / "goal_assignment")
_namespace(f"{ROOT}.integrations", PROJECT / "integrations")
_namespace(f"{ROOT}.integrations.rrt_marl_vendor", PROJECT / "integrations" / "rrt_marl_vendor")
_namespace(f"{ROOT}.learning", PROJECT / "learning")
X = _load(f"{ROOT}.goal_assignment.exact_matching", PROJECT / "goal_assignment" / "exact_matching.py")
M = _load(f"{ROOT}.goal_assignment.matching_problem", PROJECT / "goal_assignment" / "matching_problem.py")
S = _load(f"{ROOT}.integrations.rrt_marl_vendor.observation_snapshot", PROJECT / "integrations" / "rrt_marl_vendor" / "observation_snapshot.py")
F = _load(f"{ROOT}.learning.factorized_joint_q", PROJECT / "learning" / "factorized_joint_q.py")
J = _load(f"{ROOT}.learning.joint_q_learning", PROJECT / "learning" / "joint_q_learning.py")


def make_snapshot(
    batch: int = 2,
    robots: int = 2,
    candidates: int = 3,
    *,
    dtype: torch.dtype = torch.float32,
    device: str | torch.device = "cpu",
) -> object:
    generator = torch.Generator(device="cpu").manual_seed(917 + batch + robots + candidates)
    def rand(shape: tuple[int, ...]) -> torch.Tensor:
        return torch.rand(shape, generator=generator, dtype=dtype).to(device)
    slot = torch.ones((batch, candidates), dtype=torch.bool, device=device)
    valid = slot[:, None].expand(batch, robots, candidates).clone()
    robot_type = torch.zeros((batch, robots, 2), dtype=dtype, device=device)
    robot_type[..., 0] = 1
    robot_type[:, 1::2, 0] = 0
    robot_type[:, 1::2, 1] = 1
    return S.CandidateDecisionSnapshot(
        pair_features=rand((batch, robots, candidates, 6)),
        candidate_features=rand((batch, candidates, 4)),
        candidate_slot_mask=slot,
        candidate_valid_mask=valid,
        map_features=rand((batch, 4, 128, 128)),
        scalars=rand((batch, robots, 3)),
        robot_type=robot_type,
        scan=rand((batch, robots, 16)),
    )


def clone_snapshot(snapshot: object) -> object:
    return S.CandidateDecisionSnapshot(
        **{name: getattr(snapshot, name).clone() for name in S.CandidateDecisionSnapshot.__dataclass_fields__}
    )


class TableNetwork(nn.Module):
    def __init__(self, candidate_q: torch.Tensor, idle_q: torch.Tensor) -> None:
        super().__init__()
        self.candidate_q = nn.Parameter(candidate_q.clone())
        self.idle_q = nn.Parameter(idle_q.clone())
        self.calls = 0

    def forward(self, snapshot: object) -> object:
        self.calls += 1
        return F.FactorizedJointQOutput(self.candidate_q, self.idle_q)


def known_network(snapshot: object) -> TableNetwork:
    candidate = torch.zeros(
        (snapshot.batch_size, snapshot.robot_count, snapshot.candidate_count),
        dtype=snapshot.dtype,
        device=snapshot.device,
    )
    candidate[:, 0, 0] = 10
    if snapshot.robot_count > 1 and snapshot.candidate_count > 1:
        candidate[:, 1, 0] = 9
        candidate[:, 1, 1] = 8
    idle = torch.full(
        (snapshot.batch_size, snapshot.robot_count),
        -1.0,
        dtype=snapshot.dtype,
        device=snapshot.device,
    )
    return TableNetwork(candidate, idle)


def valid_columns(snapshot: object) -> torch.Tensor:
    base = torch.arange(snapshot.robot_count, device=snapshot.device, dtype=torch.int64)
    return base.unsqueeze(0).expand(snapshot.batch_size, -1).clone()


def all_idle_columns(snapshot: object) -> torch.Tensor:
    base = snapshot.candidate_count + torch.arange(
        snapshot.robot_count, device=snapshot.device, dtype=torch.int64
    )
    return base.unsqueeze(0).expand(snapshot.batch_size, -1).clone()


def make_batch(
    snapshot: object,
    *,
    columns: torch.Tensor | None = None,
    reward: torch.Tensor | None = None,
    terminated: torch.Tensor | None = None,
    truncated: torch.Tensor | None = None,
) -> object:
    batch = snapshot.batch_size
    robots = snapshot.robot_count
    return J.build_factorized_joint_q_transition_batch(
        snapshot,
        valid_columns(snapshot) if columns is None else columns,
        torch.ones((batch, robots), dtype=snapshot.dtype, device=snapshot.device) if reward is None else reward,
        clone_snapshot(snapshot),
        torch.zeros((batch,), dtype=torch.bool, device=snapshot.device) if terminated is None else terminated,
        torch.zeros((batch,), dtype=torch.bool, device=snapshot.device) if truncated is None else truncated,
    )


class ReplayContractTests(unittest.TestCase):
    def test_error_hierarchy_frozen_config_and_properties(self) -> None:
        for error in (
            J.FactorizedJointQLearningConfigError,
            J.FactorizedJointQReplayError,
            J.FactorizedJointQActionError,
            J.FactorizedJointQTargetError,
        ):
            self.assertTrue(issubclass(error, J.FactorizedJointQLearningError))
        config = J.FactorizedJointQLearningConfig()
        self.assertEqual(config.gamma, 0.99)
        with self.assertRaises(FrozenInstanceError):
            config.gamma = 0.5
        for value in (-0.1, 1.1, float("nan"), True):
            with self.subTest(value=value), self.assertRaises(J.FactorizedJointQLearningConfigError):
                J.FactorizedJointQLearningConfig(value)
        snapshot = make_snapshot()
        reward = torch.tensor([[1.0, 2.0], [-3.0, 4.0]])
        batch = make_batch(snapshot, reward=reward, terminated=torch.tensor([True, False]), truncated=torch.tensor([False, True]))
        self.assertTrue(torch.equal(batch.team_reward, torch.tensor([3.0, 1.0])))
        self.assertTrue(torch.equal(batch.done, torch.tensor([True, True])))
        self.assertEqual((batch.batch_size, batch.robot_count, batch.candidate_count), (2, 2, 3))

    def test_builder_clones_detaches_and_is_bidirectionally_storage_independent(self) -> None:
        snapshot = make_snapshot()
        for tensor in (snapshot.pair_features, snapshot.candidate_features, snapshot.map_features, snapshot.scalars, snapshot.robot_type, snapshot.scan):
            tensor.requires_grad_(True)
        columns = valid_columns(snapshot)
        reward = torch.ones((2, 2), requires_grad=True)
        next_snapshot = clone_snapshot(snapshot)
        batch = J.build_factorized_joint_q_transition_batch(
            snapshot, columns, reward, next_snapshot,
            torch.zeros(2, dtype=torch.bool), torch.zeros(2, dtype=torch.bool),
        )
        replay_tensors = [
            *(getattr(batch.state, name) for name in S.CandidateDecisionSnapshot.__dataclass_fields__),
            *(getattr(batch.next_state, name) for name in S.CandidateDecisionSnapshot.__dataclass_fields__),
            batch.selected_matching_columns, batch.reward_per_robot, batch.terminated, batch.truncated,
        ]
        self.assertTrue(all(not tensor.requires_grad and tensor.grad_fn is None for tensor in replay_tensors))
        source_before = snapshot.pair_features.detach().clone()
        batch_before = batch.state.pair_features.clone()
        snapshot.pair_features.data.add_(10)
        self.assertTrue(torch.equal(batch.state.pair_features, batch_before))
        batch.state.pair_features.add_(20)
        torch.testing.assert_close(snapshot.pair_features.detach(), source_before + 10)
        self.assertNotEqual(batch.state.pair_features.untyped_storage().data_ptr(), snapshot.pair_features.untyped_storage().data_ptr())

    def test_matching_column_validation_rejections(self) -> None:
        snapshot = make_snapshot(1, 2, 3)
        reward = torch.zeros((1, 2))
        flags = torch.zeros(1, dtype=torch.bool)
        invalid_cases = (
            torch.tensor([0, 1]),
            torch.tensor([[0, 1]], dtype=torch.int32),
            torch.tensor([[-1, 1]]),
            torch.tensor([[0, 5]]),
            torch.tensor([[0, 0]]),
            torch.tensor([[4, 0]]),
            torch.tensor([[3, 3]]),
        )
        snapshot.candidate_valid_mask[0, 0, 2] = False
        invalid_cases += (torch.tensor([[2, 1]]),)
        for columns in invalid_cases:
            with self.subTest(columns=columns), self.assertRaises(J.FactorizedJointQReplayError):
                J.build_factorized_joint_q_transition_batch(snapshot, columns, reward, clone_snapshot(snapshot), flags, flags)

    def test_valid_all_private_idle_and_collapsed_idle_rejection(self) -> None:
        snapshot = make_snapshot(1, 4, 3)
        batch = make_batch(snapshot, columns=all_idle_columns(snapshot))
        self.assertEqual(batch.selected_matching_columns.tolist(), [[3, 4, 5, 6]])
        with self.assertRaises(J.FactorizedJointQReplayError):
            make_batch(snapshot, columns=torch.full((1, 4), 3, dtype=torch.int64))

    def test_reward_shape_dtype_finite_and_snapshot_mismatch_rejection(self) -> None:
        snapshot = make_snapshot()
        with self.assertRaises(J.FactorizedJointQReplayError):
            make_batch(snapshot, reward=torch.ones(2))
        with self.assertRaises(J.FactorizedJointQReplayError):
            make_batch(snapshot, reward=torch.ones((2, 2), dtype=torch.float64))
        bad = torch.ones((2, 2)); bad[0, 0] = float("inf")
        with self.assertRaises(J.FactorizedJointQReplayError):
            make_batch(snapshot, reward=bad)
        with self.assertRaises(J.FactorizedJointQReplayError):
            J.build_factorized_joint_q_transition_batch(snapshot, valid_columns(snapshot), torch.ones((2, 2)), make_snapshot(2, 2, 4), torch.zeros(2, dtype=torch.bool), torch.zeros(2, dtype=torch.bool))


class JointGatherTests(unittest.TestCase):
    def test_exact_hand_gather_and_selected_gradients_only(self) -> None:
        snapshot = make_snapshot(1, 2, 3, dtype=torch.float64)
        candidate = torch.tensor([[[1., 2., 3.], [4., 5., 6.]]], dtype=torch.float64, requires_grad=True)
        idle = torch.tensor([[7., 8.]], dtype=torch.float64, requires_grad=True)
        output = F.FactorizedJointQOutput(candidate, idle)
        candidate_columns = torch.tensor([[2, 1]])
        value = J.gather_executed_joint_q(output, snapshot, candidate_columns)
        self.assertEqual(value.tolist(), [8.0])
        value.sum().backward()
        expected = torch.zeros_like(candidate); expected[0, 0, 2] = 1; expected[0, 1, 1] = 1
        self.assertTrue(torch.equal(candidate.grad, expected))
        self.assertTrue(idle.grad is None or torch.equal(idle.grad, torch.zeros_like(idle)))
        candidate.grad = None
        idle_columns = torch.tensor([[3, 4]])
        J.gather_executed_joint_q(output, snapshot, idle_columns).sum().backward()
        self.assertTrue(torch.equal(idle.grad, torch.ones_like(idle)))
        self.assertTrue(candidate.grad is None or torch.equal(candidate.grad, torch.zeros_like(candidate)))

    def test_current_gather_never_calls_exact_solver(self) -> None:
        snapshot = make_snapshot(1, 2, 3)
        output = known_network(snapshot)(snapshot)
        with mock.patch.object(J, "solve_exact_max_weight_matching", wraps=X.solve_exact_max_weight_matching) as solver:
            J.gather_executed_joint_q(output, snapshot, valid_columns(snapshot))
        self.assertEqual(solver.call_count, 0)


class BellmanObjectiveTests(unittest.TestCase):
    def test_double_dqn_online_matching_selects_and_target_network_evaluates(self) -> None:
        snapshot = make_snapshot(1, 2, 2)
        online = TableNetwork(
            torch.tensor([[[10.0, 0.0], [0.0, 9.0]]]),
            torch.full((1, 2), -10.0),
        )
        target = TableNetwork(
            torch.tensor([[[1.0, 100.0], [100.0, 2.0]]]),
            torch.full((1, 2), -10.0),
        )
        result = J.compute_factorized_joint_td_loss(
            online,
            target,
            make_batch(snapshot),
            config=J.FactorizedJointQLearningConfig(
                gamma=1.0,
                target_estimator="double_dqn",
            ),
        )
        self.assertEqual(result.next_selected_matching_columns.tolist(), [[0, 1]])
        self.assertEqual(result.next_selector_joint_q.tolist(), [19.0])
        self.assertEqual(result.next_max_joint_q.tolist(), [3.0])
        self.assertEqual(result.target_estimator, "double_dqn")
        self.assertEqual(online.calls, 2)
        self.assertEqual(target.calls, 1)
        self.assertFalse(result.td_target.requires_grad)

    def test_target_estimator_rejects_unknown_algorithm(self) -> None:
        with self.assertRaisesRegex(
            J.FactorizedJointQLearningConfigError,
            "target_estimator",
        ):
            J.FactorizedJointQLearningConfig(target_estimator="softmax_actor_critic")

    def test_nonterminal_formula_exact_mse_and_target_network_selection(self) -> None:
        snapshot = make_snapshot(2, 2, 3)
        online = known_network(snapshot)
        target_candidate = torch.tensor([[[1., 5., 0.], [4., 0., 3.]], [[2., 0., 1.], [1., 6., 0.]]])
        target = TableNetwork(target_candidate, torch.zeros((2, 2)))
        reward = torch.tensor([[1., 2.], [-1., 4.]])
        batch = make_batch(snapshot, reward=reward)
        result = J.compute_factorized_joint_td_loss(online, target, batch, config=J.FactorizedJointQLearningConfig(0.5))
        self.assertEqual(result.next_selected_matching_columns.tolist(), [[1, 0], [0, 1]])
        expected_next = torch.tensor([9., 8.])
        expected_reward = torch.tensor([3., 3.])
        expected_target = expected_reward + 0.5 * expected_next
        torch.testing.assert_close(result.next_max_joint_q, expected_next)
        torch.testing.assert_close(result.td_target, expected_target)
        torch.testing.assert_close(result.loss, torch.mean((result.predicted_joint_q - expected_target) ** 2))
        self.assertEqual(online.calls, 1)
        self.assertEqual(target.calls, 1)

    def test_terminated_truncated_and_auto_reset_next_state_zero_bootstrap(self) -> None:
        snapshot = make_snapshot(2, 2, 3)
        reward = torch.tensor([[1., 2.], [3., 4.]])
        batch = make_batch(snapshot, reward=reward, terminated=torch.tensor([True, False]), truncated=torch.tensor([False, True]))
        target = TableNetwork(torch.full((2, 2, 3), 1000.), torch.full((2, 2), 1000.))
        result = J.compute_factorized_joint_td_loss(known_network(snapshot), target, batch, config=J.FactorizedJointQLearningConfig())
        self.assertTrue(torch.equal(result.td_target, reward.sum(dim=1)))

    def test_gamma_zero_one_and_unclipped_team_reward(self) -> None:
        snapshot = make_snapshot(1, 2, 3)
        reward = torch.tensor([[1000., -3.]])
        batch = make_batch(snapshot, reward=reward)
        online = known_network(snapshot)
        target = known_network(snapshot)
        zero = J.compute_factorized_joint_td_loss(online, target, batch, config=J.FactorizedJointQLearningConfig(0))
        one = J.compute_factorized_joint_td_loss(online, target, batch, config=J.FactorizedJointQLearningConfig(1))
        self.assertEqual(float(zero.td_target), 997.0)
        self.assertEqual(float(one.td_target), 997.0 + float(one.next_max_joint_q))

    def test_private_idle_and_mixed_next_optima(self) -> None:
        snapshot = make_snapshot(2, 2, 2)
        candidate = torch.tensor([[[-10., -10.], [-10., -10.]], [[5., -10.], [-10., -10.]]])
        idle = torch.tensor([[1., 2.], [0., 3.]])
        result = J.compute_factorized_joint_td_loss(known_network(snapshot), TableNetwork(candidate, idle), make_batch(snapshot), config=J.FactorizedJointQLearningConfig())
        self.assertEqual(result.next_selected_matching_columns[0].tolist(), [2, 3])
        self.assertEqual(result.next_selected_matching_columns[1].tolist(), [0, 3])

    def test_target_no_grad_online_finite_grad_and_solver_called_once(self) -> None:
        snapshot = make_snapshot(2, 2, 3)
        online = known_network(snapshot)
        target = known_network(snapshot)
        with mock.patch.object(J, "solve_exact_max_weight_matching", wraps=X.solve_exact_max_weight_matching) as solver:
            result = J.compute_factorized_joint_td_loss(online, target, make_batch(snapshot), config=J.FactorizedJointQLearningConfig())
        self.assertEqual(solver.call_count, 1)
        self.assertFalse(result.td_target.requires_grad)
        result.loss.backward()
        self.assertTrue(any(p.grad is not None and bool(torch.isfinite(p.grad).all()) for p in online.parameters()))
        self.assertTrue(all(p.grad is None for p in target.parameters()))


class EpsilonExplorationTests(unittest.TestCase):
    def test_epsilon_validation_and_zero_one_semantics(self) -> None:
        snapshot = make_snapshot(8, 2, 3)
        network = known_network(snapshot)
        for value in (-0.1, 1.1, float("nan"), True):
            with self.subTest(value=value), self.assertRaises(J.FactorizedJointQActionError):
                J.select_joint_epsilon_greedy_action(network, snapshot, epsilon=value)
        zero = J.select_joint_epsilon_greedy_action(network, snapshot, epsilon=0, generator=torch.Generator().manual_seed(1))
        one = J.select_joint_epsilon_greedy_action(network, snapshot, epsilon=1, generator=torch.Generator().manual_seed(1))
        self.assertTrue(torch.equal(zero.selected_matching_columns, zero.greedy_matching_columns))
        self.assertTrue(torch.equal(one.selected_matching_columns, one.random_matching_columns))
        self.assertFalse(bool(zero.exploration_mask.any()))
        self.assertTrue(bool(one.exploration_mask.all()))

    def test_per_environment_mixing_and_seed_replayability(self) -> None:
        snapshot = make_snapshot(64, 2, 3)
        network = known_network(snapshot)
        first = J.select_joint_epsilon_greedy_action(network, snapshot, epsilon=0.5, generator=torch.Generator().manual_seed(77))
        second = J.select_joint_epsilon_greedy_action(network, snapshot, epsilon=0.5, generator=torch.Generator().manual_seed(77))
        third = J.select_joint_epsilon_greedy_action(network, snapshot, epsilon=1, generator=torch.Generator().manual_seed(78))
        self.assertTrue(bool(first.exploration_mask.any()))
        self.assertTrue(bool((~first.exploration_mask).any()))
        self.assertTrue(torch.equal(first.selected_matching_columns, second.selected_matching_columns))
        self.assertTrue(torch.equal(first.exploration_mask, second.exploration_mask))
        self.assertGreater(torch.count_nonzero(first.random_matching_columns != third.random_matching_columns).item(), 0)

    def test_every_selection_is_valid_unique_decoded_and_q_gathered(self) -> None:
        snapshot = make_snapshot(32, 4, 6)
        network = known_network(snapshot)
        selection = J.select_joint_epsilon_greedy_action(network, snapshot, epsilon=1, generator=torch.Generator().manual_seed(9))
        output = network(snapshot)
        problem = M.assemble_matching_problem(output.candidate_q, output.idle_q, snapshot.candidate_valid_mask)
        selected_valid = problem.valid_mask.gather(2, selection.selected_matching_columns.unsqueeze(2)).squeeze(2)
        self.assertTrue(bool(selected_valid.all()))
        self.assertFalse(bool((selection.selected_matching_columns.sort(1).values[:, 1:] == selection.selected_matching_columns.sort(1).values[:, :-1]).any()))
        real = ~selection.decoded_idle_mask
        actions = selection.decoded_external_actions
        duplicates = (actions[:, :, None] == actions[:, None, :]) & real[:, :, None] & real[:, None, :]
        duplicates &= torch.triu(torch.ones((4, 4), dtype=torch.bool), diagonal=1)
        self.assertFalse(bool(duplicates.any()))
        expected = J.gather_executed_joint_q(output, snapshot, selection.selected_matching_columns)
        torch.testing.assert_close(selection.selected_joint_q, expected)
        self.assertTrue(torch.equal(selection.decoded_idle_mask, selection.selected_matching_columns >= snapshot.candidate_count))

    def test_zero_real_candidates_force_private_idle_and_repeated_external_idle(self) -> None:
        snapshot = make_snapshot(3, 4, 5)
        snapshot.candidate_valid_mask.zero_()
        selection = J.select_joint_epsilon_greedy_action(known_network(snapshot), snapshot, epsilon=1, generator=torch.Generator().manual_seed(3))
        self.assertTrue(torch.equal(selection.selected_matching_columns, all_idle_columns(snapshot)))
        self.assertTrue(bool((selection.decoded_external_actions == 5).all()))
        self.assertTrue(bool(selection.decoded_idle_mask.all()))

    def test_one_robot_without_real_candidate_uses_own_idle(self) -> None:
        snapshot = make_snapshot(4, 3, 5)
        snapshot.candidate_valid_mask[:, 1] = False
        selection = J.select_joint_epsilon_greedy_action(known_network(snapshot), snapshot, epsilon=1, generator=torch.Generator().manual_seed(4))
        self.assertTrue(bool((selection.selected_matching_columns[:, 1] == 6).all()))

    def test_greedy_q_is_not_mutated_and_random_path_is_joint(self) -> None:
        snapshot = make_snapshot(8, 2, 3)
        network = known_network(snapshot)
        before = [p.detach().clone() for p in network.parameters()]
        J.select_joint_epsilon_greedy_action(network, snapshot, epsilon=0.5, generator=torch.Generator().manual_seed(2))
        self.assertTrue(all(torch.equal(p, b) for p, b in zip(network.parameters(), before, strict=True)))
        source = (PROJECT / "learning" / "joint_q_learning.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        calls = [node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))]
        self.assertIn("solve_exact_max_weight_matching", calls)
        self.assertNotIn("argmax", calls)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_generator_behavior(self) -> None:
        snapshot = make_snapshot(8, 2, 3, device="cuda")
        generator = torch.Generator(device="cuda").manual_seed(22)
        result = J.select_joint_epsilon_greedy_action(known_network(snapshot), snapshot, epsilon=0.5, generator=generator)
        self.assertEqual(result.selected_matching_columns.device.type, "cuda")


class TargetCopyTests(unittest.TestCase):
    def test_independent_frozen_equal_target_and_hard_update(self) -> None:
        torch.manual_seed(5)
        online = F.FactorizedJointQNetwork()
        target = J.create_frozen_target_network(online)
        self.assertIsNot(online, target)
        self.assertFalse(target.training)
        self.assertTrue(all(not p.requires_grad for p in target.parameters()))
        for (name_o, value_o), (name_t, value_t) in zip(online.state_dict().items(), target.state_dict().items(), strict=True):
            self.assertEqual(name_o, name_t)
            self.assertTrue(torch.equal(value_o, value_t))
        for online_parameter, target_parameter in zip(online.parameters(), target.parameters(), strict=True):
            self.assertNotEqual(online_parameter.untyped_storage().data_ptr(), target_parameter.untyped_storage().data_ptr())
        target_before = [p.clone() for p in target.parameters()]
        with torch.no_grad():
            next(iter(online.parameters())).add_(1)
        self.assertTrue(all(torch.equal(p, b) for p, b in zip(target.parameters(), target_before, strict=True)))
        online_before = [p.clone() for p in online.parameters()]
        J.hard_update_target_network(online, target)
        self.assertTrue(all(torch.equal(a, b) for a, b in zip(online.state_dict().values(), target.state_dict().values(), strict=True)))
        self.assertTrue(all(torch.equal(p, b) for p, b in zip(online.parameters(), online_before, strict=True)))

    def test_incompatible_target_rejected(self) -> None:
        online = F.FactorizedJointQNetwork()
        target = F.FactorizedJointQNetwork(F.FactorizedJointQNetworkConfig(embedding_dim=32))
        with self.assertRaises(J.FactorizedJointQTargetError):
            J.hard_update_target_network(online, target)
        with self.assertRaises(J.FactorizedJointQTargetError):
            J.create_frozen_target_network(object())


class StaticLearningStructureTests(unittest.TestCase):
    def test_no_forbidden_runtime_or_objective_structure(self) -> None:
        source = (PROJECT / "learning" / "joint_q_learning.py").read_text(encoding="utf-8")
        lowered = source.lower()
        for forbidden in (
            "marl_explore", "runtime_session", "numpy", "scipy", "skrl",
            "isaaclab", "isaacsim", "subprocess", "optimizer", ".reset(",
            ".step(", "checkpoint", "replay-file", "double dqn", "huber",
            "reward clipping", "target clipping", "policy gradient", "actor network",
        ):
            self.assertNotIn(forbidden, lowered)
        tree = ast.parse(source)
        calls = [
            node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name))
        ]
        self.assertNotIn("save", calls)
        self.assertNotIn("open", calls)


if __name__ == "__main__":
    unittest.main()
