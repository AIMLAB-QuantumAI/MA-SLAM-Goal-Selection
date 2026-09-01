"""Synthetic unit tests for TASK-012 paired assignment and fingerprints."""

from __future__ import annotations

import ast
from dataclasses import replace
import importlib.util
import inspect
from pathlib import Path
import re
import sys
from types import ModuleType
import unittest
from unittest import mock

import torch


PROJECT_PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "isaac_marl"
ASSIGNMENT_DIR = PROJECT_PACKAGE_ROOT / "goal_assignment"
ADAPTER_DIR = PROJECT_PACKAGE_ROOT / "integrations" / "rrt_marl_vendor"
EVALUATION_DIR = PROJECT_PACKAGE_ROOT / "evaluation"
MODULE_PATH = EVALUATION_DIR / "assignment_strategy.py"
ROOT_PACKAGE = "task012_assignment"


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
X = _load(
    f"{ROOT_PACKAGE}.goal_assignment.exact_matching",
    ASSIGNMENT_DIR / "exact_matching.py",
)
G = _load(
    f"{ROOT_PACKAGE}.goal_assignment.greedy_sequential",
    ASSIGNMENT_DIR / "greedy_sequential.py",
)
S = _load(
    f"{ROOT_PACKAGE}.integrations.rrt_marl_vendor.observation_snapshot",
    ADAPTER_DIR / "observation_snapshot.py",
)
A = _load(f"{ROOT_PACKAGE}.evaluation.assignment_strategy", MODULE_PATH)


def config(kind: object, order: tuple[int, ...]) -> object:
    return A.AssignmentStrategyConfig(kind, order)


def make_snapshot(
    *,
    dtype: torch.dtype = torch.float32,
    device: str = "cpu",
) -> object:
    values = torch.arange(1 * 2 * 3 * 6, dtype=dtype, device=device).reshape(1, 2, 3, 6)
    candidate = torch.arange(1 * 3 * 4, dtype=dtype, device=device).reshape(1, 3, 4)
    return S.CandidateDecisionSnapshot(
        pair_features=values / 100,
        candidate_features=candidate / 100,
        candidate_slot_mask=torch.tensor([[True, False, True]], device=device),
        candidate_valid_mask=torch.tensor(
            [[[True, False, True], [False, True, True]]], device=device
        ),
        map_features=torch.arange(
            1 * 4 * 5 * 7, dtype=dtype, device=device
        ).reshape(1, 4, 5, 7) / 1000,
        scalars=torch.arange(6, dtype=dtype, device=device).reshape(1, 2, 3) / 10,
        robot_type=torch.tensor([[[1, 0], [0, 1]]], dtype=dtype, device=device),
        scan=torch.arange(32, dtype=dtype, device=device).reshape(1, 2, 16) / 100,
    )


def clone_snapshot(snapshot: object) -> object:
    return S.CandidateDecisionSnapshot(
        **{name: getattr(snapshot, name).clone() for name in A.SNAPSHOT_FINGERPRINT_FIELDS}
    )


def noncontiguous_same(tensor: torch.Tensor) -> torch.Tensor:
    return tensor.transpose(-1, -2).contiguous().transpose(-1, -2)


class ConfigAndPairedAssignmentTests(unittest.TestCase):
    def test_enum_error_hierarchy_and_explicit_fields(self) -> None:
        self.assertEqual(A.AssignmentStrategyKind.EXACT.value, "exact")
        self.assertEqual(
            A.AssignmentStrategyKind.GREEDY_SEQUENTIAL.value,
            "greedy_sequential",
        )
        self.assertTrue(issubclass(A.AssignmentStrategyConfigError, A.AssignmentStrategyError))
        self.assertTrue(issubclass(A.AssignmentStrategyContractError, A.AssignmentStrategyError))
        with self.assertRaises(TypeError):
            A.AssignmentStrategyConfig()
        with self.assertRaises(TypeError):
            A.AssignmentStrategyConfig(A.AssignmentStrategyKind.EXACT)
        with self.assertRaises(A.AssignmentStrategyConfigError):
            config("exact", (0, 1))

    def test_malformed_orders_are_rejected(self) -> None:
        kind = A.AssignmentStrategyKind.EXACT
        for order in ([0, 1], (0, True), (0, 1.0), (0, 0)):
            with self.subTest(order=order), self.assertRaises(A.AssignmentStrategyConfigError):
                config(kind, order)
        utilities = torch.ones((1, 2, 2))
        mask = torch.ones_like(utilities, dtype=torch.bool)
        for order in ((0,), (0, 2)):
            with self.subTest(order=order), self.assertRaises(A.AssignmentStrategyConfigError):
                A.solve_paired_assignment(utilities, mask, config=config(kind, order))

    def test_strict_example_and_execution_properties(self) -> None:
        utilities = torch.tensor([[[10.0, 9.0], [100.0, 0.0]]])
        mask = torch.ones_like(utilities, dtype=torch.bool)
        exact = A.solve_paired_assignment(
            utilities,
            mask,
            config=config(A.AssignmentStrategyKind.EXACT, (0, 1)),
        )
        self.assertEqual(float(exact.greedy_total_utility[0]), 10.0)
        self.assertEqual(float(exact.exact_total_utility[0]), 109.0)
        self.assertEqual(float(exact.exact_minus_greedy_utility[0]), 99.0)
        self.assertEqual(int(exact.assignment_difference_count[0]), 2)
        self.assertIs(exact.selected_columns, exact.exact_selected_columns)
        self.assertIs(exact.total_utility, exact.exact_total_utility)
        greedy = A.solve_paired_assignment(
            utilities,
            mask,
            config=config(A.AssignmentStrategyKind.GREEDY_SEQUENTIAL, (0, 1)),
        )
        self.assertIs(greedy.selected_columns, greedy.greedy_selected_columns)
        self.assertIs(greedy.total_utility, greedy.greedy_total_utility)

    def test_reverse_order_reaches_exact_and_order_sensitivity_remains(self) -> None:
        utilities = torch.tensor([[[10.0, 9.0], [100.0, 0.0]]])
        mask = torch.ones_like(utilities, dtype=torch.bool)
        forward = A.solve_paired_assignment(
            utilities, mask,
            config=config(A.AssignmentStrategyKind.GREEDY_SEQUENTIAL, (0, 1)),
        )
        reverse = A.solve_paired_assignment(
            utilities, mask,
            config=config(A.AssignmentStrategyKind.GREEDY_SEQUENTIAL, (1, 0)),
        )
        self.assertEqual(float(forward.greedy_total_utility[0]), 10.0)
        self.assertEqual(float(reverse.greedy_total_utility[0]), 109.0)
        self.assertFalse(torch.equal(forward.greedy_selected_columns, reverse.greedy_selected_columns))

    def test_exact_and_greedy_receive_identical_input_objects_once(self) -> None:
        utilities = torch.tensor([[[4.0, 1.0], [2.0, 3.0]]])
        mask = torch.ones_like(utilities, dtype=torch.bool)
        with mock.patch.object(A, "solve_exact_max_weight_matching", wraps=X.solve_exact_max_weight_matching) as exact, mock.patch.object(
            A, "solve_greedy_sequential_matching", wraps=G.solve_greedy_sequential_matching
        ) as greedy:
            A.solve_paired_assignment(
                utilities, mask,
                config=config(A.AssignmentStrategyKind.EXACT, (0, 1)),
            )
        self.assertEqual(exact.call_count, 1)
        self.assertEqual(greedy.call_count, 1)
        self.assertIs(exact.call_args.args[0], utilities)
        self.assertIs(exact.call_args.args[1], mask)
        self.assertIs(greedy.call_args.args[0], utilities)
        self.assertIs(greedy.call_args.args[1], mask)

    def test_equal_score_different_assignment_is_accepted_without_perturbation(self) -> None:
        utilities = torch.zeros((1, 2, 2))
        before = utilities.clone()
        mask = torch.ones_like(utilities, dtype=torch.bool)
        result = A.solve_paired_assignment(
            utilities, mask,
            config=config(A.AssignmentStrategyKind.EXACT, (0, 1)),
        )
        self.assertEqual(float(result.exact_minus_greedy_utility[0]), 0.0)
        self.assertEqual(float(result.exact_total_utility[0]), 0.0)
        self.assertTrue(torch.equal(utilities, before))
        self.assertGreater(int(result.assignment_difference_count[0]), 0)

    def test_masks_private_idle_and_greedy_infeasibility(self) -> None:
        utilities = torch.tensor([[[100.0, 1.0, -10.0, -10.0], [100.0, -10.0, -10.0, 2.0]]])
        mask = torch.tensor([[[False, True, True, False], [False, False, False, True]]])
        result = A.solve_paired_assignment(
            utilities, mask,
            config=config(A.AssignmentStrategyKind.EXACT, (0, 1)),
        )
        selected_valid = mask.gather(2, result.selected_columns.unsqueeze(2)).squeeze(2)
        self.assertTrue(bool(selected_valid.all()))
        infeasible_mask = torch.tensor([[[True, True], [True, False]]])
        with self.assertRaises(G.InfeasibleGreedySequentialError):
            A.solve_paired_assignment(
                torch.tensor([[[10.0, 9.0], [100.0, 0.0]]]),
                infeasible_mask,
                config=config(A.AssignmentStrategyKind.EXACT, (0, 1)),
            )

    def test_cpu_dtypes_no_grad_no_mutation_and_exact_dominance(self) -> None:
        for dtype in (torch.float32, torch.float64):
            with self.subTest(dtype=dtype):
                utilities = torch.tensor(
                    [[[3.0, 2.0, -1.0], [4.0, 1.0, 0.0]]],
                    dtype=dtype,
                    requires_grad=True,
                )
                mask = torch.ones_like(utilities, dtype=torch.bool)
                before = utilities.clone()
                result = A.solve_paired_assignment(
                    utilities, mask,
                    config=config(A.AssignmentStrategyKind.EXACT, (0, 1)),
                )
                self.assertTrue(torch.equal(utilities, before))
                self.assertGreaterEqual(float(result.exact_minus_greedy_utility[0]), -1e-5)
                for tensor in (
                    result.exact_selected_columns,
                    result.greedy_selected_columns,
                    result.exact_total_utility,
                    result.greedy_total_utility,
                    result.exact_minus_greedy_utility,
                    result.assignment_difference_count,
                ):
                    self.assertFalse(tensor.requires_grad)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cuda_device_contract(self) -> None:
        utilities = torch.tensor([[[10.0, 9.0], [100.0, 0.0]]], device="cuda")
        mask = torch.ones_like(utilities, dtype=torch.bool)
        result = A.solve_paired_assignment(
            utilities, mask,
            config=config(A.AssignmentStrategyKind.EXACT, (0, 1)),
        )
        for tensor in (
            result.exact_selected_columns,
            result.greedy_selected_columns,
            result.exact_total_utility,
            result.greedy_total_utility,
            result.exact_minus_greedy_utility,
            result.assignment_difference_count,
        ):
            self.assertEqual(tensor.device.type, "cuda")


class FingerprintTests(unittest.TestCase):
    def test_format_clone_pointer_and_repeat_determinism(self) -> None:
        snapshot = make_snapshot()
        first = A.fingerprint_candidate_decision_snapshot(snapshot)
        second = A.fingerprint_candidate_decision_snapshot(snapshot)
        clone = clone_snapshot(snapshot)
        self.assertRegex(first, r"^[0-9a-f]{64}$")
        self.assertEqual(first, second)
        self.assertEqual(first, A.fingerprint_candidate_decision_snapshot(clone))
        self.assertNotEqual(
            snapshot.pair_features.untyped_storage().data_ptr(),
            clone.pair_features.untyped_storage().data_ptr(),
        )

    def test_noncontiguous_equivalent_snapshot_matches(self) -> None:
        snapshot = make_snapshot()
        fields = {
            name: noncontiguous_same(getattr(snapshot, name))
            for name in A.SNAPSHOT_FINGERPRINT_FIELDS
        }
        self.assertTrue(any(not tensor.is_contiguous() for tensor in fields.values()))
        equivalent = S.CandidateDecisionSnapshot(**fields)
        self.assertEqual(
            A.fingerprint_candidate_decision_snapshot(snapshot),
            A.fingerprint_candidate_decision_snapshot(equivalent),
        )

    def test_every_field_affects_fingerprint_and_input_is_not_mutated(self) -> None:
        snapshot = make_snapshot()
        before = clone_snapshot(snapshot)
        original = A.fingerprint_candidate_decision_snapshot(snapshot)
        for name in A.SNAPSHOT_FINGERPRINT_FIELDS:
            fields = {
                field: getattr(snapshot, field).clone()
                for field in A.SNAPSHOT_FINGERPRINT_FIELDS
            }
            flat = fields[name].reshape(-1)
            flat[0] = ~flat[0] if flat.dtype == torch.bool else flat[0] + 1
            changed = S.CandidateDecisionSnapshot(**fields)
            with self.subTest(field=name):
                self.assertNotEqual(
                    original,
                    A.fingerprint_candidate_decision_snapshot(changed),
                )
        for name in A.SNAPSHOT_FINGERPRINT_FIELDS:
            self.assertTrue(torch.equal(getattr(snapshot, name), getattr(before, name)))

    def test_dtype_and_shape_affect_fingerprint(self) -> None:
        snapshot = make_snapshot()
        dtype_changed = make_snapshot(dtype=torch.float64)
        shape_changed = replace(
            snapshot,
            pair_features=snapshot.pair_features[..., :5].clone(),
        )
        original = A.fingerprint_candidate_decision_snapshot(snapshot)
        self.assertNotEqual(original, A.fingerprint_candidate_decision_snapshot(dtype_changed))
        self.assertNotEqual(original, A.fingerprint_candidate_decision_snapshot(shape_changed))

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is unavailable")
    def test_cpu_cuda_equivalent_snapshots_match(self) -> None:
        cpu = make_snapshot(device="cpu")
        cuda = S.CandidateDecisionSnapshot(
            **{name: getattr(cpu, name).cuda() for name in A.SNAPSHOT_FINGERPRINT_FIELDS}
        )
        self.assertEqual(
            A.fingerprint_candidate_decision_snapshot(cpu),
            A.fingerprint_candidate_decision_snapshot(cuda),
        )

    def test_fingerprint_source_has_no_json_path_time_or_vendor_state(self) -> None:
        source = inspect.getsource(A.fingerprint_candidate_decision_snapshot).lower()
        for forbidden in ("json", "path", "timestamp", "marl_explore", "vendor state"):
            self.assertNotIn(forbidden, source)
        self.assertEqual(A.SNAPSHOT_FINGERPRINT_VERSION, "candidate-decision-snapshot-v1")
        self.assertEqual(len(A.SNAPSHOT_FINGERPRINT_FIELDS), 8)


class StaticStructureTests(unittest.TestCase):
    def test_runtime_has_only_permitted_project_dependencies(self) -> None:
        source = MODULE_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports = []
        calls = []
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
        for forbidden in ("marl_explore", "runtime_session", "numpy", "scipy", "subprocess"):
            self.assertFalse(any(forbidden in item for item in imports), forbidden)
        for forbidden in (
            "assemble_matching_problem", "decode_matching_columns", "step", "reset",
            "backward", "train", "optimizer", "save", "open",
        ):
            self.assertNotIn(forbidden, calls)
        for forbidden in ("torch.nn", "loss", "checkpoint", "savefig"):
            self.assertNotIn(forbidden, source.lower())

    def test_public_signature_has_no_arbitrary_arguments(self) -> None:
        signature = inspect.signature(A.solve_paired_assignment)
        self.assertEqual(list(signature.parameters), ["utilities", "valid_mask", "config"])
        self.assertEqual(signature.parameters["config"].kind, inspect.Parameter.KEYWORD_ONLY)
        fingerprint_signature = inspect.signature(A.fingerprint_candidate_decision_snapshot)
        self.assertEqual(list(fingerprint_signature.parameters), ["snapshot"])


if __name__ == "__main__":
    unittest.main()
