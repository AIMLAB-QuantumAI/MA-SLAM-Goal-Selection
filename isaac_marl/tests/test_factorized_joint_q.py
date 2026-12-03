"""Synthetic contract tests for the TASK-017 factorized joint-Q network."""

from __future__ import annotations

import ast
from dataclasses import FrozenInstanceError, replace
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType
import unittest

import torch
from torch import nn


PROJECT = Path(__file__).resolve().parents[1] / "isaac_marl"
ROOT = "task017_network"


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
_namespace(f"{ROOT}.integrations", PROJECT / "integrations")
_namespace(
    f"{ROOT}.integrations.rrt_marl_vendor",
    PROJECT / "integrations" / "rrt_marl_vendor",
)
_namespace(f"{ROOT}.learning", PROJECT / "learning")
S = _load(
    f"{ROOT}.integrations.rrt_marl_vendor.observation_snapshot",
    PROJECT / "integrations" / "rrt_marl_vendor" / "observation_snapshot.py",
)
F = _load(
    f"{ROOT}.learning.factorized_joint_q",
    PROJECT / "learning" / "factorized_joint_q.py",
)


def make_snapshot(
    batch: int = 1,
    robots: int = 4,
    candidates: int = 32,
    *,
    dtype: torch.dtype = torch.float32,
    device: str | torch.device = "cpu",
) -> object:
    generator = torch.Generator(device="cpu").manual_seed(1700 + batch + robots + candidates)
    def rand(shape: tuple[int, ...]) -> torch.Tensor:
        value = torch.rand(shape, generator=generator, dtype=dtype)
        return value.to(device=device)
    pair = rand((batch, robots, candidates, 6))
    pair[..., :2] = pair[..., :2] * 2 - 1
    candidate = rand((batch, candidates, 4))
    slot = torch.ones((batch, candidates), dtype=torch.bool, device=device)
    if candidates > 2:
        slot[:, -1] = False
    valid = slot[:, None, :].expand(batch, robots, candidates).clone()
    if candidates > 1:
        robot_ids = torch.arange(robots, device=device)
        valid[:, robot_ids, robot_ids % (candidates - 1)] = False
    maps = rand((batch, 4, 128, 128))
    scalars = rand((batch, robots, 3))
    robot_type = torch.zeros((batch, robots, 2), dtype=dtype, device=device)
    robot_type[..., 0] = 1
    robot_type[:, 1::2, 0] = 0
    robot_type[:, 1::2, 1] = 1
    scan = rand((batch, robots, 16))
    return S.CandidateDecisionSnapshot(
        pair_features=pair,
        candidate_features=candidate,
        candidate_slot_mask=slot,
        candidate_valid_mask=valid,
        map_features=maps,
        scalars=scalars,
        robot_type=robot_type,
        scan=scan,
    )


def network_for(snapshot: object) -> nn.Module:
    torch.manual_seed(20260721)
    return F.FactorizedJointQNetwork().to(
        device=snapshot.device, dtype=snapshot.dtype
    )


def tensors(snapshot: object) -> dict[str, torch.Tensor]:
    return {
        name: getattr(snapshot, name)
        for name in S.CandidateDecisionSnapshot.__dataclass_fields__
    }


def noncontiguous_equivalent(value: torch.Tensor) -> torch.Tensor:
    shape = list(value.shape)
    shape[-1] *= 2
    backing = torch.empty(shape, dtype=value.dtype, device=value.device)
    view = backing[..., ::2]
    view.copy_(value)
    assert not view.is_contiguous()
    return view


class NetworkConfigAndShapeTests(unittest.TestCase):
    def test_public_error_hierarchy_and_frozen_defaults(self) -> None:
        for error in (
            F.FactorizedJointQConfigError,
            F.FactorizedJointQInputError,
            F.FactorizedJointQContractError,
        ):
            self.assertTrue(issubclass(error, F.FactorizedJointQError))
        config = F.FactorizedJointQNetworkConfig()
        self.assertEqual((config.embedding_dim, config.fusion_dim), (64, 128))
        self.assertEqual((config.head_hidden_dim, config.head_init_scale), (128, 1e-3))
        with self.assertRaises(FrozenInstanceError):
            config.embedding_dim = 1
        output = F.FactorizedJointQOutput(torch.zeros(1), torch.zeros(1))
        with self.assertRaises(FrozenInstanceError):
            output.idle_q = torch.ones(1)

    def test_config_validation(self) -> None:
        for kwargs in (
            {"embedding_dim": 0}, {"fusion_dim": True},
            {"head_hidden_dim": 1.5}, {"head_init_scale": 0},
            {"head_init_scale": float("nan")},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(F.FactorizedJointQConfigError):
                F.FactorizedJointQNetworkConfig(**kwargs)
        with self.assertRaises(F.FactorizedJointQConfigError):
            F.FactorizedJointQNetwork(object())

    def test_exact_and_generic_output_shapes(self) -> None:
        for shape in ((1, 4, 32), (2, 3, 5), (1, 1, 1)):
            with self.subTest(shape=shape):
                snapshot = make_snapshot(*shape)
                output = network_for(snapshot)(snapshot)
                self.assertEqual(tuple(output.candidate_q.shape), shape)
                self.assertEqual(tuple(output.idle_q.shape), shape[:2])
                self.assertTrue(bool(torch.isfinite(output.candidate_q).all()))
                self.assertTrue(bool(torch.isfinite(output.idle_q).all()))

    def test_cpu_float32_and_float64(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                snapshot = make_snapshot(1, 2, 4, dtype=dtype)
                output = network_for(snapshot)(snapshot)
                self.assertEqual(output.candidate_q.dtype, dtype)
                self.assertEqual(output.idle_q.dtype, dtype)
                self.assertEqual(output.candidate_q.device.type, "cpu")

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_float32_and_float64(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                snapshot = make_snapshot(1, 2, 4, dtype=dtype, device="cuda")
                output = network_for(snapshot)(snapshot)
                self.assertEqual(output.candidate_q.dtype, dtype)
                self.assertEqual(output.candidate_q.device.type, "cuda")

    def test_invalid_slots_and_zero_valid_robots_stay_finite(self) -> None:
        snapshot = make_snapshot(2, 4, 6)
        snapshot.candidate_valid_mask[0, 0] = False
        snapshot.candidate_slot_mask[1] = False
        snapshot.candidate_valid_mask[1] = False
        output = network_for(snapshot)(snapshot)
        self.assertTrue(bool(torch.isfinite(output.candidate_q).all()))
        self.assertTrue(bool(torch.isfinite(output.idle_q).all()))
        self.assertTrue(bool(torch.isfinite(output.candidate_q[~snapshot.candidate_valid_mask]).all()))

    def test_all_real_invalid_is_matchable_by_private_idle(self) -> None:
        snapshot = make_snapshot(1, 4, 5)
        snapshot.candidate_valid_mask.zero_()
        output = network_for(snapshot)(snapshot)
        assignment = PROJECT / "goal_assignment"
        _namespace(f"{ROOT}.goal_assignment", assignment)
        matching = _load(f"{ROOT}.goal_assignment.matching_problem_for_network", assignment / "matching_problem.py")
        exact = _load(f"{ROOT}.goal_assignment.exact_matching_for_network", assignment / "exact_matching.py")
        problem = matching.assemble_matching_problem(output.candidate_q, output.idle_q, snapshot.candidate_valid_mask)
        selected = exact.solve_exact_max_weight_matching(problem.utilities, problem.valid_mask).selected_columns
        self.assertTrue(torch.equal(selected, torch.arange(5, 9).reshape(1, 4)))


class NetworkInputContractTests(unittest.TestCase):
    def test_non_snapshot_rejected(self) -> None:
        with self.assertRaises(F.FactorizedJointQInputError):
            F.FactorizedJointQNetwork()(object())

    def test_rank_and_shape_rejection_for_every_field(self) -> None:
        baseline = make_snapshot(1, 2, 4)
        for name, value in tensors(baseline).items():
            with self.subTest(field=name):
                malformed = replace(baseline, **{name: value[..., :-1]})
                with self.assertRaises(F.FactorizedJointQContractError):
                    network_for(baseline)(malformed)
        with self.assertRaises(F.FactorizedJointQContractError):
            network_for(baseline)(replace(baseline, pair_features=baseline.pair_features.squeeze(0)))

    def test_dtype_and_parameter_dtype_mismatch_rejection(self) -> None:
        snapshot = make_snapshot(1, 2, 4)
        with self.assertRaises(F.FactorizedJointQContractError):
            network_for(snapshot)(replace(snapshot, scan=snapshot.scan.double()))
        double_snapshot = make_snapshot(1, 2, 4, dtype=torch.float64)
        with self.assertRaisesRegex(F.FactorizedJointQContractError, "parameter"):
            F.FactorizedJointQNetwork()(double_snapshot)
        unsupported = replace(snapshot, pair_features=snapshot.pair_features.half())
        with self.assertRaises(F.FactorizedJointQContractError):
            network_for(snapshot)(unsupported)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_input_and_parameter_device_mismatch_rejection(self) -> None:
        cpu = make_snapshot(1, 2, 4)
        with self.assertRaises(F.FactorizedJointQContractError):
            network_for(cpu)(replace(cpu, scan=cpu.scan.cuda()))
        cuda = make_snapshot(1, 2, 4, device="cuda")
        with self.assertRaisesRegex(F.FactorizedJointQContractError, "parameter"):
            F.FactorizedJointQNetwork()(cuda)

    def test_nonfinite_and_subset_violation_rejection(self) -> None:
        snapshot = make_snapshot(1, 2, 4)
        bad = snapshot.pair_features.clone()
        bad[0, 0, 0, 0] = float("nan")
        with self.assertRaisesRegex(F.FactorizedJointQContractError, "non-finite"):
            network_for(snapshot)(replace(snapshot, pair_features=bad))
        slot = snapshot.candidate_slot_mask.clone()
        slot[0, 0] = False
        valid = snapshot.candidate_valid_mask.clone()
        valid[0, 0, 0] = True
        with self.assertRaisesRegex(F.FactorizedJointQContractError, "subset"):
            network_for(snapshot)(replace(snapshot, candidate_slot_mask=slot, candidate_valid_mask=valid))


class NetworkSymmetryAndInfluenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.snapshot = make_snapshot(2, 4, 7)
        self.network = network_for(self.snapshot).eval()

    def test_robot_permutation_equivariance(self) -> None:
        baseline = self.network(self.snapshot)
        permutation = torch.tensor([2, 0, 3, 1])
        permuted = replace(
            self.snapshot,
            pair_features=self.snapshot.pair_features[:, permutation],
            candidate_valid_mask=self.snapshot.candidate_valid_mask[:, permutation],
            scalars=self.snapshot.scalars[:, permutation],
            robot_type=self.snapshot.robot_type[:, permutation],
            scan=self.snapshot.scan[:, permutation],
        )
        result = self.network(permuted)
        torch.testing.assert_close(result.candidate_q, baseline.candidate_q[:, permutation])
        torch.testing.assert_close(result.idle_q, baseline.idle_q[:, permutation])

    def test_candidate_permutation_equivariance_and_idle_invariance(self) -> None:
        baseline = self.network(self.snapshot)
        permutation = torch.tensor([4, 1, 6, 0, 3, 5, 2])
        permuted = replace(
            self.snapshot,
            pair_features=self.snapshot.pair_features[:, :, permutation],
            candidate_features=self.snapshot.candidate_features[:, permutation],
            candidate_slot_mask=self.snapshot.candidate_slot_mask[:, permutation],
            candidate_valid_mask=self.snapshot.candidate_valid_mask[:, :, permutation],
        )
        result = self.network(permuted)
        torch.testing.assert_close(result.candidate_q, baseline.candidate_q[:, :, permutation])
        torch.testing.assert_close(result.idle_q, baseline.idle_q)

    def test_clone_noncontiguous_and_repeat_determinism(self) -> None:
        baseline = self.network(self.snapshot)
        noncontiguous = S.CandidateDecisionSnapshot(
            **{name: noncontiguous_equivalent(value) for name, value in tensors(self.snapshot).items()}
        )
        first = self.network(noncontiguous)
        second = self.network(noncontiguous)
        torch.testing.assert_close(first.candidate_q, baseline.candidate_q)
        torch.testing.assert_close(first.idle_q, baseline.idle_q)
        self.assertTrue(torch.equal(first.candidate_q, second.candidate_q))
        self.assertTrue(torch.equal(first.idle_q, second.idle_q))

    def test_map_robot_candidate_pair_and_validity_context_affect_outputs(self) -> None:
        baseline = self.network(self.snapshot)
        changes = {
            "map": replace(self.snapshot, map_features=torch.zeros_like(self.snapshot.map_features)),
            "robot": replace(self.snapshot, scalars=torch.zeros_like(self.snapshot.scalars)),
            "candidate": replace(self.snapshot, candidate_features=torch.zeros_like(self.snapshot.candidate_features)),
            "pair": replace(self.snapshot, pair_features=torch.zeros_like(self.snapshot.pair_features)),
        }
        for name, changed in changes.items():
            with self.subTest(context=name):
                output = self.network(changed)
                self.assertGreater(torch.count_nonzero(output.candidate_q != baseline.candidate_q).item(), 0)
        valid = self.snapshot.candidate_valid_mask.clone()
        valid[:, 0] = False
        changed_idle = self.network(replace(self.snapshot, candidate_valid_mask=valid)).idle_q
        self.assertGreater(torch.count_nonzero(changed_idle[:, 0] != baseline.idle_q[:, 0]).item(), 0)

    def test_no_index_embeddings_and_parameter_bound(self) -> None:
        names = " ".join(name.lower() for name, _ in self.network.named_modules())
        self.assertNotIn("robot_index", names)
        self.assertNotIn("candidate_index", names)
        self.assertFalse(any(isinstance(module, nn.Embedding) for module in self.network.modules()))
        self.assertLess(sum(parameter.numel() for parameter in self.network.parameters()), 2_000_000)


class NetworkGradientAndStructureTests(unittest.TestCase):
    def test_backward_reaches_all_required_modules_without_output_detach(self) -> None:
        snapshot = make_snapshot(2, 3, 5)
        network = network_for(snapshot)
        output = network(snapshot)
        self.assertTrue(output.candidate_q.requires_grad)
        self.assertTrue(output.idle_q.requires_grad)
        (output.candidate_q.sum() + output.idle_q.sum()).backward()
        for name in (
            "robot_encoder", "candidate_encoder", "pair_encoder", "map_encoder",
            "candidate_head", "idle_head",
        ):
            gradients = [p.grad for p in getattr(network, name).parameters()]
            self.assertTrue(any(g is not None and bool(torch.isfinite(g).all()) and bool((g != 0).any()) for g in gradients), name)

    def test_final_scalar_heads_are_nonzero_small_initialized(self) -> None:
        network = F.FactorizedJointQNetwork()
        for head in (network.candidate_head, network.idle_head):
            final = head[-1]
            self.assertIsInstance(final, nn.Linear)
            self.assertGreater(torch.count_nonzero(final.weight).item(), 0)
            self.assertLessEqual(float(final.weight.abs().max()), 1e-3)
            self.assertEqual(torch.count_nonzero(final.bias).item(), 0)

    def test_config_artifact_matches_source_defaults(self) -> None:
        path = Path(__file__).resolve().parents[1] / "configs" / "active_exploration" / "factorized_joint_q_v1.json"
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
        config = F.FactorizedJointQNetworkConfig()
        self.assertEqual(data["schema_version"], "factorized-matching-joint-q-v1")
        self.assertEqual(data["model_id"], "FACTORIZED-MATCHING-JOINT-Q-V1")
        self.assertEqual(data["architecture"]["embedding_dimension"], config.embedding_dim)
        self.assertEqual(data["architecture"]["fusion_dimension"], config.fusion_dim)
        self.assertEqual(data["architecture"]["head_hidden"], config.head_hidden_dim)
        self.assertEqual(data["architecture"]["head_init_scale"], config.head_init_scale)
        self.assertNotIn("timestamp", raw.lower())

    def test_static_network_dependency_and_structure_contract(self) -> None:
        path = PROJECT / "learning" / "factorized_joint_q.py"
        source = path.read_text(encoding="utf-8")
        lowered = source.lower()
        tree = ast.parse(source)
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name.lower() for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append((node.module or "").lower())
        for forbidden in (
            "marl_explore", "runtime_session", "exact_matching", "matching_problem",
            "numpy", "scipy", "skrl", "isaaclab", "isaacsim",
        ):
            self.assertFalse(any(forbidden in item for item in imports), forbidden)
        for forbidden in (
            "optimizer", ".reset(", ".step(", "subprocess", "checkpoint",
            "robot_index_embedding", "candidate_index_embedding", "huber",
            "reward clipping", "target clipping", "actor network",
        ):
            self.assertNotIn(forbidden, lowered)


if __name__ == "__main__":
    unittest.main()
