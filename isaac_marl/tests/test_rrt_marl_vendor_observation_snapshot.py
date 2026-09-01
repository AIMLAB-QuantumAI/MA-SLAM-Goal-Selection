"""Tests for the project-owned vendor observation decision snapshot."""

import ast
import importlib.util
from pathlib import Path
import sys
import unittest

import torch


MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "isaac_marl"
    / "integrations"
    / "rrt_marl_vendor"
    / "observation_snapshot.py"
)
SPEC = importlib.util.spec_from_file_location(
    "task006_observation_snapshot", MODULE_PATH
)
assert SPEC is not None and SPEC.loader is not None
snapshot_module = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = snapshot_module
SPEC.loader.exec_module(snapshot_module)

CandidateDecisionSnapshot = snapshot_module.CandidateDecisionSnapshot
VendorObservationError = snapshot_module.VendorObservationError
VendorObservationInputError = snapshot_module.VendorObservationInputError
VendorObservationSchemaError = snapshot_module.VendorObservationSchemaError
build_snapshot = snapshot_module.build_candidate_decision_snapshot


def make_observation(
    *,
    batch_size: int = 1,
    robot_count: int = 4,
    candidate_count: int = 32,
    dtype: torch.dtype = torch.float32,
    device: torch.device | str = "cpu",
) -> dict[str, torch.Tensor]:
    device = torch.device(device)
    cand = torch.zeros(
        (batch_size, robot_count, candidate_count, 13),
        dtype=dtype,
        device=device,
    )
    environment_index = torch.arange(
        batch_size, dtype=dtype, device=device
    ).view(batch_size, 1, 1)
    robot_index = torch.arange(
        robot_count, dtype=dtype, device=device
    ).view(1, robot_count, 1)
    candidate_index = torch.arange(
        candidate_count, dtype=dtype, device=device
    ).view(1, 1, candidate_count)
    denominator = float(max(candidate_count - 1, 1))

    cand[..., 0] = candidate_index / denominator + robot_index * 0.01
    cand[..., 1] = -candidate_index / denominator + environment_index * 0.01
    cand[..., 2] = (candidate_index / float(candidate_count)).expand(
        batch_size, robot_count, candidate_count
    )
    shared_information = (
        candidate_index / float(candidate_count)
    ).expand(batch_size, robot_count, candidate_count)
    cand[..., 3] = shared_information

    reachable = ((robot_index.long() + candidate_index.long()) % 3 != 0).to(dtype)
    reachable = reachable.expand(batch_size, robot_count, candidate_count)
    cand[..., 4] = reachable
    real_candidate = (candidate_index.long() % 5 != 0).to(dtype)
    real_candidate = real_candidate.expand(batch_size, robot_count, candidate_count)
    cand[..., 5] = real_candidate

    cand[..., 6] = 0.2 + robot_index * 0.01
    cand[..., 7] = 0.3 + robot_index * 0.01
    shared_distance = (
        1.0 - candidate_index / float(candidate_count)
    ).expand(batch_size, robot_count, candidate_count)
    cand[..., 8] = shared_distance
    cand[..., 9] = (
        2.0 * candidate_index / denominator - 1.0
    ).expand(batch_size, robot_count, candidate_count)
    cand[..., 10] = (
        1.0 - 2.0 * candidate_index / denominator
    ).expand(batch_size, robot_count, candidate_count)
    cand[..., 11] = (
        0.25 + 0.5 * candidate_index / float(candidate_count)
    ).expand(batch_size, robot_count, candidate_count)
    cand[..., 12] = 0.4 + robot_index * 0.01

    mask = torch.zeros(
        (batch_size, robot_count, candidate_count + 1),
        dtype=torch.bool,
        device=device,
    )
    mask[..., :candidate_count] = (reachable == 1) & (real_candidate == 1)
    mask[..., candidate_count] = True

    global_map = torch.empty(
        (batch_size, 5, 128, 128), dtype=dtype, device=device
    )
    for channel in range(5):
        global_map[:, channel].fill_(float(channel) / 5.0)

    scalars = torch.empty(
        (batch_size, robot_count, 3), dtype=dtype, device=device
    )
    scalars[..., 0] = 0.25
    scalars[..., 1] = 0.5
    scalars[..., 2] = 0.75

    robot_type = torch.zeros(
        (batch_size, robot_count, 2), dtype=dtype, device=device
    )
    robot_type[..., 0] = 1
    if robot_count > 1:
        robot_type[:, -1, 0] = 0
        robot_type[:, -1, 1] = 1

    scan = torch.linspace(0, 1, 16, dtype=dtype, device=device)
    scan = scan.view(1, 1, 16).expand(batch_size, robot_count, 16).clone()

    return {
        "cand": cand,
        "mask": mask,
        "global_map": global_map,
        "scalars": scalars,
        "robot_type": robot_type,
        "scan": scan,
    }


def project(observation: dict[str, torch.Tensor]) -> CandidateDecisionSnapshot:
    return build_snapshot(
        observation,
        expected_robot_count=int(observation["cand"].shape[1]),
        expected_candidate_count=int(observation["cand"].shape[2]),
    )


def snapshot_tensors(snapshot: CandidateDecisionSnapshot) -> dict[str, torch.Tensor]:
    return {
        field: getattr(snapshot, field)
        for field in CandidateDecisionSnapshot.__dataclass_fields__
    }


class ObservationSnapshotTests(unittest.TestCase):
    def test_error_hierarchy(self) -> None:
        self.assertTrue(issubclass(VendorObservationInputError, VendorObservationError))
        self.assertTrue(issubclass(VendorObservationSchemaError, VendorObservationError))

    def test_basic_projection_e1_r4_k32(self) -> None:
        observation = make_observation()
        snapshot = project(observation)
        self.assertEqual(snapshot.batch_size, 1)
        self.assertEqual(snapshot.robot_count, 4)
        self.assertEqual(snapshot.candidate_count, 32)
        self.assertEqual(snapshot.dtype, torch.float32)
        self.assertEqual(snapshot.device, torch.device("cpu"))

    def test_smaller_generic_projection(self) -> None:
        observation = make_observation(batch_size=2, robot_count=2, candidate_count=5)
        snapshot = project(observation)
        self.assertEqual(snapshot.pair_features.shape, (2, 2, 5, 6))
        self.assertEqual(snapshot.candidate_features.shape, (2, 5, 4))

    def test_exact_output_shapes(self) -> None:
        snapshot = project(make_observation(batch_size=2, robot_count=3, candidate_count=7))
        expected = {
            "pair_features": (2, 3, 7, 6),
            "candidate_features": (2, 7, 4),
            "candidate_slot_mask": (2, 7),
            "candidate_valid_mask": (2, 3, 7),
            "map_features": (2, 4, 128, 128),
            "scalars": (2, 3, 3),
            "robot_type": (2, 3, 2),
            "scan": (2, 3, 16),
        }
        for field, shape in expected.items():
            with self.subTest(field=field):
                self.assertEqual(tuple(getattr(snapshot, field).shape), shape)

    def test_exact_source_index_mapping(self) -> None:
        observation = make_observation(batch_size=2, robot_count=3, candidate_count=7)
        snapshot = project(observation)
        torch.testing.assert_close(
            snapshot.pair_features,
            observation["cand"][..., list(snapshot_module.PAIR_SOURCE_INDICES)],
            rtol=0,
            atol=0,
        )
        torch.testing.assert_close(
            snapshot.candidate_features,
            observation["cand"][:, 0, :, list(snapshot_module.CANDIDATE_SOURCE_INDICES)],
            rtol=0,
            atol=0,
        )
        torch.testing.assert_close(
            snapshot.map_features,
            observation["global_map"][:, list(snapshot_module.STABLE_MAP_CHANNELS)],
            rtol=0,
            atol=0,
        )

    def test_shared_feature_robot_axis_collapse(self) -> None:
        observation = make_observation(robot_count=4, candidate_count=6)
        snapshot = project(observation)
        for robot in range(4):
            torch.testing.assert_close(
                snapshot.candidate_features,
                observation["cand"][:, robot, :, list(snapshot_module.CANDIDATE_SOURCE_INDICES)],
                rtol=0,
                atol=0,
            )

    def test_candidate_slot_mask_construction(self) -> None:
        observation = make_observation(candidate_count=9)
        snapshot = project(observation)
        expected = observation["cand"][:, 0, :, 5] == 1
        self.assertTrue(torch.equal(snapshot.candidate_slot_mask, expected))
        self.assertEqual(snapshot.candidate_slot_mask.dtype, torch.bool)

    def test_candidate_feasibility_prefix_preservation(self) -> None:
        observation = make_observation(candidate_count=9)
        snapshot = project(observation)
        self.assertTrue(
            torch.equal(snapshot.candidate_valid_mask, observation["mask"][..., :9])
        )

    def test_idle_source_column_validation(self) -> None:
        observation = make_observation(candidate_count=5)
        observation["mask"][0, 2, 5] = False
        with self.assertRaisesRegex(VendorObservationSchemaError, "IDLE"):
            project(observation)

    def test_missing_key_rejection(self) -> None:
        observation = make_observation()
        del observation["scan"]
        with self.assertRaisesRegex(VendorObservationSchemaError, "missing"):
            build_snapshot(
                observation, expected_robot_count=4, expected_candidate_count=32
            )

    def test_extra_key_rejection(self) -> None:
        observation = make_observation()
        observation["extra"] = torch.tensor(0)
        with self.assertRaisesRegex(VendorObservationSchemaError, "extra"):
            project(observation)

    def test_rank_rejection_for_every_field(self) -> None:
        for field in ("cand", "mask", "global_map", "scalars", "robot_type", "scan"):
            with self.subTest(field=field):
                observation = make_observation()
                observation[field] = observation[field].squeeze(0)
                with self.assertRaises(VendorObservationSchemaError):
                    build_snapshot(
                        observation,
                        expected_robot_count=4,
                        expected_candidate_count=32,
                    )

    def test_shape_rejection_for_every_field(self) -> None:
        replacements = {
            "cand": (1, 4, 32, 14),
            "mask": (1, 4, 34),
            "global_map": (1, 6, 128, 128),
            "scalars": (1, 4, 4),
            "robot_type": (1, 4, 3),
            "scan": (1, 4, 17),
        }
        for field, shape in replacements.items():
            with self.subTest(field=field):
                observation = make_observation()
                tensor = observation[field]
                observation[field] = torch.zeros(shape, dtype=tensor.dtype)
                with self.assertRaises(VendorObservationSchemaError):
                    build_snapshot(
                        observation,
                        expected_robot_count=4,
                        expected_candidate_count=32,
                    )

    def test_robot_count_mismatch_rejection(self) -> None:
        with self.assertRaisesRegex(VendorObservationSchemaError, "cand shape"):
            build_snapshot(
                make_observation(), expected_robot_count=3, expected_candidate_count=32
            )

    def test_candidate_count_mismatch_rejection(self) -> None:
        with self.assertRaisesRegex(VendorObservationSchemaError, "cand shape"):
            build_snapshot(
                make_observation(), expected_robot_count=4, expected_candidate_count=31
            )

    def test_invalid_expected_counts_rejected_as_input_errors(self) -> None:
        observation = make_observation()
        for robot_count, candidate_count in ((0, 32), (4, 0), (True, 32), (4, 1.5)):
            with self.subTest(robot_count=robot_count, candidate_count=candidate_count):
                with self.assertRaises(VendorObservationInputError):
                    build_snapshot(
                        observation,
                        expected_robot_count=robot_count,
                        expected_candidate_count=candidate_count,
                    )

    def test_floating_dtype_mismatch_rejection(self) -> None:
        observation = make_observation()
        observation["scan"] = observation["scan"].double()
        with self.assertRaisesRegex(VendorObservationSchemaError, "floating tensors"):
            project(observation)

    def test_unsupported_dtype_rejection(self) -> None:
        observation = make_observation(dtype=torch.float16)
        with self.assertRaisesRegex(VendorObservationSchemaError, "float32 or torch.float64"):
            project(observation)

    def test_boolean_mask_requirement(self) -> None:
        observation = make_observation()
        observation["mask"] = observation["mask"].float()
        with self.assertRaisesRegex(VendorObservationSchemaError, "torch.bool"):
            project(observation)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is not available")
    def test_device_mismatch_rejection(self) -> None:
        observation = make_observation()
        observation["scan"] = observation["scan"].cuda()
        with self.assertRaisesRegex(VendorObservationSchemaError, "device"):
            project(observation)

    def test_non_finite_value_rejection(self) -> None:
        observation = make_observation()
        observation["cand"][0, 0, 0, 6] = float("inf")
        with self.assertRaisesRegex(VendorObservationSchemaError, "non-finite"):
            project(observation)

    def test_shared_candidate_feature_mismatch_rejection(self) -> None:
        observation = make_observation()
        observation["cand"][0, 1, 0, 3] += 0.01
        with self.assertRaisesRegex(VendorObservationSchemaError, "bitwise equal"):
            project(observation)

    def test_shared_signed_zero_mismatch_rejection(self) -> None:
        observation = make_observation()
        observation["cand"][:, :, 0, 3] = 0.0
        observation["cand"][0, 1, 0, 3] = -0.0
        with self.assertRaisesRegex(VendorObservationSchemaError, "bitwise equal"):
            project(observation)

    def test_non_binary_reachability_rejection(self) -> None:
        observation = make_observation()
        observation["cand"][0, 0, 0, 4] = 0.5
        with self.assertRaisesRegex(VendorObservationSchemaError, "reachable"):
            project(observation)

    def test_non_binary_candidate_validity_rejection(self) -> None:
        observation = make_observation()
        observation["cand"][:, :, 0, 5] = 0.5
        with self.assertRaisesRegex(VendorObservationSchemaError, "real_candidate"):
            project(observation)

    def test_candidate_valid_mask_implication_violation_rejection(self) -> None:
        observation = make_observation()
        observation["cand"][0, 0, 0, 4] = 0
        observation["mask"][0, 0, 0] = True
        with self.assertRaisesRegex(VendorObservationSchemaError, "subset"):
            project(observation)

    def test_robot_type_one_hot_rejection(self) -> None:
        observation = make_observation()
        observation["robot_type"][0, 0] = torch.tensor([1.0, 1.0])
        with self.assertRaisesRegex(VendorObservationSchemaError, "one-hot"):
            project(observation)

    def test_bounded_range_rejection(self) -> None:
        cases = (
            ("cand.path_cost", lambda obs: obs["cand"].__setitem__((0, 0, 0, 2), 1.1)),
            ("cand.information_gain", lambda obs: obs["cand"].__setitem__((0, 0, 0, 3), -0.1)),
            ("cand.nearest_robot_distance", lambda obs: obs["cand"].__setitem__((0, 0, 0, 8), 1.1)),
            ("cand.bearing_cos", lambda obs: obs["cand"].__setitem__((0, 0, 0, 9), -1.1)),
            ("cand.bearing_sin", lambda obs: obs["cand"].__setitem__((0, 0, 0, 10), 1.1)),
            ("cand.openness", lambda obs: obs["cand"].__setitem__((0, 0, 0, 11), 1.1)),
            ("global_map", lambda obs: obs["global_map"].__setitem__((0, 0, 0, 0), 1.1)),
            ("scalars", lambda obs: obs["scalars"].__setitem__((0, 0, 0), -0.1)),
            ("scan", lambda obs: obs["scan"].__setitem__((0, 0, 0), 1.1)),
        )
        for name, mutate in cases:
            with self.subTest(field=name):
                observation = make_observation()
                mutate(observation)
                with self.assertRaises(VendorObservationSchemaError):
                    project(observation)

    def test_non_contiguous_valid_inputs(self) -> None:
        observation = make_observation(batch_size=2, robot_count=3, candidate_count=7)
        non_contiguous = {}
        for field, tensor in observation.items():
            expanded_shape = list(tensor.shape)
            expanded_shape[-1] *= 2
            backing = torch.empty(expanded_shape, dtype=tensor.dtype, device=tensor.device)
            view = backing[..., ::2]
            view.copy_(tensor)
            self.assertFalse(view.is_contiguous())
            non_contiguous[field] = view
        snapshot = project(non_contiguous)
        self.assertEqual(snapshot.pair_features.shape, (2, 3, 7, 6))

    def test_input_to_output_storage_independence(self) -> None:
        observation = make_observation(candidate_count=6)
        snapshot = project(observation)
        before = {name: tensor.clone() for name, tensor in snapshot_tensors(snapshot).items()}
        for tensor in observation.values():
            if tensor.dtype == torch.bool:
                tensor.logical_not_()
            else:
                tensor.add_(7)
        for name, expected in before.items():
            with self.subTest(field=name):
                self.assertTrue(torch.equal(getattr(snapshot, name), expected))

    def test_output_to_input_storage_independence(self) -> None:
        observation = make_observation(candidate_count=6)
        source_before = {name: tensor.clone() for name, tensor in observation.items()}
        snapshot = project(observation)
        for tensor in snapshot_tensors(snapshot).values():
            tensor.zero_()
        for name, expected in source_before.items():
            with self.subTest(field=name):
                self.assertTrue(torch.equal(observation[name], expected))

    def test_all_outputs_have_new_source_storage(self) -> None:
        observation = make_observation(candidate_count=6)
        snapshot = project(observation)
        source_pointers = {
            tensor.untyped_storage().data_ptr() for tensor in observation.values()
        }
        for name, tensor in snapshot_tensors(snapshot).items():
            with self.subTest(field=name):
                self.assertNotIn(tensor.untyped_storage().data_ptr(), source_pointers)

    def test_autograd_connectivity_for_retained_fields(self) -> None:
        observation = make_observation(candidate_count=6)
        floating = [
            tensor for tensor in observation.values() if tensor.is_floating_point()
        ]
        for tensor in floating:
            tensor.requires_grad_(True)
        snapshot = project(observation)
        loss = sum(
            tensor.sum()
            for tensor in snapshot_tensors(snapshot).values()
            if tensor.is_floating_point()
        )
        gradients = torch.autograd.grad(loss, floating)
        self.assertTrue(all(gradient is not None for gradient in gradients))
        self.assertTrue(all(bool((gradient != 0).any()) for gradient in gradients))

    def test_no_gradient_path_from_excluded_candidate_history(self) -> None:
        observation = make_observation(candidate_count=6)
        observation["cand"].requires_grad_(True)
        snapshot = project(observation)
        loss = snapshot.pair_features.sum() + snapshot.candidate_features.sum()
        (gradient,) = torch.autograd.grad(loss, observation["cand"])
        excluded = gradient[..., list(snapshot_module.EXCLUDED_HISTORY_SOURCE_INDICES)]
        self.assertEqual(torch.count_nonzero(excluded).item(), 0)

    def test_no_gradient_path_from_excluded_goal_map_channel(self) -> None:
        observation = make_observation(candidate_count=6)
        observation["global_map"].requires_grad_(True)
        snapshot = project(observation)
        (gradient,) = torch.autograd.grad(
            snapshot.map_features.sum(), observation["global_map"]
        )
        self.assertEqual(
            torch.count_nonzero(gradient[:, snapshot_module.EXCLUDED_GOAL_MAP_CHANNEL]).item(),
            0,
        )

    def test_robot_permutation_equivariance(self) -> None:
        observation = make_observation(batch_size=2, robot_count=4, candidate_count=7)
        baseline = project(observation)
        permutation = torch.tensor([2, 0, 3, 1])
        permuted = dict(observation)
        for field in ("cand", "mask", "scalars", "robot_type", "scan"):
            permuted[field] = observation[field][:, permutation]
        result = project(permuted)
        for field in ("pair_features", "candidate_valid_mask", "scalars", "robot_type", "scan"):
            with self.subTest(field=field):
                self.assertTrue(
                    torch.equal(getattr(result, field), getattr(baseline, field)[:, permutation])
                )
        for field in ("candidate_features", "candidate_slot_mask", "map_features"):
            with self.subTest(field=field):
                self.assertTrue(torch.equal(getattr(result, field), getattr(baseline, field)))

    def test_candidate_permutation_equivariance(self) -> None:
        candidate_count = 7
        observation = make_observation(batch_size=2, robot_count=4, candidate_count=candidate_count)
        baseline = project(observation)
        permutation = torch.tensor([4, 1, 6, 0, 3, 5, 2])
        permuted = dict(observation)
        permuted["cand"] = observation["cand"][:, :, permutation]
        permuted["mask"] = torch.cat(
            [observation["mask"][:, :, permutation], observation["mask"][..., candidate_count:]],
            dim=-1,
        )
        result = project(permuted)
        self.assertTrue(torch.equal(result.pair_features, baseline.pair_features[:, :, permutation]))
        self.assertTrue(torch.equal(result.candidate_features, baseline.candidate_features[:, permutation]))
        self.assertTrue(torch.equal(result.candidate_slot_mask, baseline.candidate_slot_mask[:, permutation]))
        self.assertTrue(
            torch.equal(result.candidate_valid_mask, baseline.candidate_valid_mask[:, :, permutation])
        )
        for field in ("map_features", "scalars", "robot_type", "scan"):
            with self.subTest(field=field):
                self.assertTrue(torch.equal(getattr(result, field), getattr(baseline, field)))

    def test_history_feature_perturbation_invariance(self) -> None:
        observation = make_observation(candidate_count=6)
        baseline = project(observation)
        perturbed = {name: tensor.clone() for name, tensor in observation.items()}
        perturbed["cand"][..., list(snapshot_module.EXCLUDED_HISTORY_SOURCE_INDICES)] += 13
        result = project(perturbed)
        for field, expected in snapshot_tensors(baseline).items():
            with self.subTest(field=field):
                self.assertTrue(torch.equal(getattr(result, field), expected))

    def test_goal_map_perturbation_invariance(self) -> None:
        observation = make_observation(candidate_count=6)
        baseline = project(observation)
        perturbed = {name: tensor.clone() for name, tensor in observation.items()}
        channel = snapshot_module.EXCLUDED_GOAL_MAP_CHANNEL
        perturbed["global_map"][:, channel] = 1 - perturbed["global_map"][:, channel]
        result = project(perturbed)
        for field, expected in snapshot_tensors(baseline).items():
            with self.subTest(field=field):
                self.assertTrue(torch.equal(getattr(result, field), expected))

    def test_cpu_float32(self) -> None:
        snapshot = project(make_observation(dtype=torch.float32))
        self.assertTrue(all(t.device.type == "cpu" for t in snapshot_tensors(snapshot).values()))
        self.assertEqual(snapshot.dtype, torch.float32)

    def test_cpu_float64(self) -> None:
        snapshot = project(make_observation(dtype=torch.float64))
        self.assertTrue(all(t.device.type == "cpu" for t in snapshot_tensors(snapshot).values()))
        self.assertEqual(snapshot.dtype, torch.float64)

    @unittest.skipUnless(torch.cuda.is_available(), "CUDA is not available")
    def test_cuda_behavior(self) -> None:
        observation = make_observation(device="cuda")
        snapshot = project(observation)
        self.assertEqual(snapshot.device.type, "cuda")
        self.assertTrue(all(t.device.type == "cuda" for t in snapshot_tensors(snapshot).values()))

    def test_static_import_allowlist(self) -> None:
        tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
        self.assertEqual(imports, {"collections", "dataclasses", "torch"})

    def test_static_absence_of_filesystem_writes_and_subprocess_calls(self) -> None:
        source = MODULE_PATH.read_text(encoding="utf-8")
        tree = ast.parse(source)
        forbidden_roots = {"os", "pathlib", "subprocess", "shutil", "tempfile"}
        imported_roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported_roots.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported_roots.add(node.module.split(".")[0])
        self.assertTrue(forbidden_roots.isdisjoint(imported_roots))
        self.assertNotIn("open(", source)
        self.assertNotIn("write_text", source)
        self.assertNotIn("write_bytes", source)

    def test_static_absence_of_vendor_runtime_and_environment_calls(self) -> None:
        source = MODULE_PATH.read_text(encoding="utf-8")
        lowered = source.lower()
        for forbidden in (
            "marl_explore",
            "isaaclab",
            "isaac sim",
            "skrl",
            "gymnasium",
            "scipy",
            "numpy",
            ".reset(",
            ".step(",
            "commit_one",
            "apply_tentative",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, lowered)


if __name__ == "__main__":
    unittest.main()
