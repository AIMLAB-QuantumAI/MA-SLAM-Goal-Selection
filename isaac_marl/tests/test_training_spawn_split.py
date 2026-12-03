"""Standard-library tests for TASK-016 fixed-map training/validation spawn split."""

from __future__ import annotations

import ast
import copy
from dataclasses import replace
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
TRAINING_DIR = PACKAGE_ROOT / "training"
SOURCE = TRAINING_DIR / "spawn_split.py"
BUILD_TOOL = ROOT / "isaac_marl" / "tools" / "build_training_spawn_split.py"
CAPTURE_TOOL = ROOT / "isaac_marl" / "tools" / "capture_training_spawn_reset.py"
VALIDATE_TOOL = ROOT / "isaac_marl" / "tools" / "validate_training_spawn_split.py"
PACKAGE = "task016_spawn_split_test"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name); module.__path__ = [str(path)]; module.__package__ = name; sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path); assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module); return module


_namespace(PACKAGE, PACKAGE_ROOT)
_namespace(f"{PACKAGE}.evaluation", EVALUATION_DIR)
_namespace(f"{PACKAGE}.training", TRAINING_DIR)
S14 = _load(f"{PACKAGE}.evaluation.spawn_suite", EVALUATION_DIR / "spawn_suite.py")
M = _load(f"{PACKAGE}.training.spawn_split", SOURCE)


SUITE_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_spawn_suite_v1.json"
TASK014_RAW = ROOT / "docs" / "research" / "logs" / "raw" / "TASK-014_fixed-map-spawn-suite_20260720-193310+0900"


def _strict(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class DistanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.a = ((0.0, 0.0), (2.0, 0.0), (4.0, 0.0), (0.0, 4.0))

    def test_identical_scenario_distance_zero(self):
        self.assertEqual(M.type_aware_spawn_distance(self.a, self.a), 0.0)

    def test_type_aware_bottleneck_distance(self):
        b = ((1.0, 0.0), (3.0, 0.0), (5.0, 0.0), (0.0, 6.0))
        self.assertEqual(M.type_aware_spawn_distance(self.a, b), 2.0)

    def test_locobot_permutation_invariance(self):
        b = (self.a[2], self.a[0], self.a[1], self.a[3])
        self.assertEqual(M.type_aware_spawn_distance(self.a, b), 0.0)

    def test_stretch_identity_preservation(self):
        b = (self.a[3], self.a[1], self.a[2], self.a[0])
        self.assertGreater(M.type_aware_spawn_distance(self.a, b), 0.0)

    def test_held_out_threshold_boundary(self):
        b = tuple((x + 1.5, y) for x, y in self.a)
        self.assertAlmostEqual(M.validate_held_out_exclusion(b, [self.a]), 1.5)

    def test_near_held_out_rejection(self):
        b = tuple((x + 1.49, y) for x, y in self.a)
        with self.assertRaises(M.TrainingSpawnSplitValidationError):
            M.validate_held_out_exclusion(b, [self.a])

    def test_registry_threshold_boundary(self):
        b = tuple((x + 1.0, y) for x, y in self.a)
        self.assertAlmostEqual(M.type_aware_spawn_distance(self.a, b), 1.0)

    def test_near_cross_split_scenario_detected(self):
        b = tuple((x + 0.99, y) for x, y in self.a)
        self.assertLess(M.type_aware_spawn_distance(self.a, b), 1.0)


class GenerationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.suite = _strict(SUITE_PATH)
        cls.metadata = S14.load_fixed_vendor_map(ROOT / "environment/rrt_marl/map_pohang_open.pgm", ROOT / "environment/rrt_marl/map_pohang_open.yaml")
        cls.held_fingerprints = [_strict(TASK014_RAW / f"{item['scenario_id']}.json")["initial_decision_fingerprint"] for item in cls.suite["scenarios"]]
        kwargs = dict(
            held_out_suite_file_sha256=hashlib.sha256(SUITE_PATH.read_bytes()).hexdigest(),
            held_out_suite_sha256=cls.suite["suite_sha256"], held_out_fingerprints=cls.held_fingerprints,
        )
        cls.registry = M.generate_training_validation_spawn_split(cls.metadata, cls.suite["scenarios"], **kwargs)
        cls.artifact = M.registry_to_artifact(cls.registry)
        cls.registry_repeat = M.generate_training_validation_spawn_split(cls.metadata, cls.suite["scenarios"], **kwargs)

    def test_deterministic_generation(self):
        self.assertEqual(self.artifact, M.registry_to_artifact(self.registry_repeat))

    def test_exact_240_60_split_counts(self):
        self.assertEqual((len(self.registry.training_scenarios), len(self.registry.validation_scenarios)), (240, 60))

    def test_exact_per_stratum_counts(self):
        self.assertEqual(self.artifact["stratum_counts"], {"training": {"compact": 80, "medium": 80, "dispersed": 80}, "model_selection_validation": {"compact": 20, "medium": 20, "dispersed": 20}})

    def test_stable_ids(self):
        self.assertEqual([item.scenario_id for item in self.registry.training_scenarios], [f"TR{i:03d}" for i in range(240)])
        self.assertEqual([item.scenario_id for item in self.registry.validation_scenarios], [f"VA{i:03d}" for i in range(60)])

    def test_unique_scenario_hashes(self):
        values = [item.scenario_sha256 for item in self.registry.training_scenarios + self.registry.validation_scenarios]
        self.assertEqual(len(set(values)), 300)

    def test_validation_interleaving_every_fifth(self):
        self.assertEqual(self.registry.generation["validation_positions_within_each_stratum"], list(range(0, 100, 5)))

    def test_stable_split_sha256(self):
        self.assertEqual(self.registry.split_sha256, self.registry_repeat.split_sha256)

    def test_exact_held_out_hash_rejected(self):
        hashes = {item.scenario_sha256 for item in self.registry.training_scenarios + self.registry.validation_scenarios}
        self.assertFalse(hashes & {item["scenario_sha256"] for item in self.suite["scenarios"]})

    def test_exact_train_validation_hash_overlap_rejected(self):
        train = {item.scenario_sha256 for item in self.registry.training_scenarios}
        val = {item.scenario_sha256 for item in self.registry.validation_scenarios}
        self.assertFalse(train & val)

    def test_internal_training_and_validation_separation(self):
        all_items = self.registry.training_scenarios + self.registry.validation_scenarios
        self.assertGreaterEqual(min(item.minimum_distance_to_other_registry_scenario_m for item in all_items), 1.0)

    def test_within_training_near_duplicate_rejection(self):
        values = self.registry.training_scenarios
        self.assertGreaterEqual(min(M.type_aware_spawn_distance(values[i].spawns, values[j].spawns) for i in range(len(values)) for j in range(i + 1, len(values))), 1.0)

    def test_within_validation_near_duplicate_rejection(self):
        values = self.registry.validation_scenarios
        self.assertGreaterEqual(min(M.type_aware_spawn_distance(values[i].spawns, values[j].spawns) for i in range(len(values)) for j in range(i + 1, len(values))), 1.0)

    def test_static_task014_geometry_reused(self):
        for item in self.registry.training_scenarios[:3] + self.registry.validation_scenarios[:3]:
            validated = S14.validate_spawn_scenario(self.metadata, item.spawns, scenario_id=item.scenario_id, stratum=item.stratum)
            self.assertEqual(validated.scenario_sha256, item.scenario_sha256)

    def test_largest_component_requirement(self):
        expected = self.metadata.largest_component_id
        self.assertTrue(all(item.component_id == expected for item in self.registry.training_scenarios + self.registry.validation_scenarios))

    def test_fixed_map_enforcement(self):
        bad = replace(self.metadata, pgm_path=Path("other.pgm"))
        with self.assertRaises(M.TrainingSpawnSplitConfigError):
            M._validate_generation_inputs(bad, self.suite["scenarios"], M.GENERATOR_SEED)

    def test_fixed_robot_sequence_and_all_zero_headings(self):
        self.assertEqual(self.registry.robot_types, ("LoCoBot", "LoCoBot", "LoCoBot", "Stretch"))
        self.assertEqual(self.registry.heading_policy, "all_zero")
        self.assertEqual(M.HEADINGS, (0.0, 0.0, 0.0, 0.0))

    def test_strict_finite_json(self):
        json.dumps(self.artifact, allow_nan=False)

    def test_atomic_write_leaves_no_temporary(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "split.json"
            M.atomic_write_json(path, {"finite": 1.0})
            self.assertTrue(path.is_file()); self.assertFalse(path.with_name(path.name + ".tmp").exists())


def _capture(registry, scenario, *, repeat: bool = False, index: int = 0) -> dict[str, object]:
    fingerprint = _hash(f"fp:{scenario.scenario_id}")
    fields = {name: _hash(f"{scenario.scenario_id}:{name}") for name in M.FINGERPRINT_FIELDS}
    return {
        "schema_version": "task016-training-spawn-reset-capture-v1", "task_id": "TASK-016",
        "split_id": registry.split_id, "split_sha256": registry.split_sha256,
        "scenario_id": scenario.scenario_id, "capture_id": f"{scenario.scenario_id}_repeat" if repeat else scenario.scenario_id,
        "split": scenario.split, "scenario_sha256": scenario.scenario_sha256,
        "protocol": {"scenario_id": scenario.scenario_id, "split": scenario.split, "spawns": [list(v) for v in scenario.spawns], "seed": 2026072010, "num_envs": 1, "expected_robot_count": 4, "expected_candidate_count": 32, "cell": 0.1, "device": "cuda:0", "device_type": "cuda", "constructor_internal_resets": 1, "explicit_resets": 0, "get_obs_calls": 1, "external_steps": 0},
        "map_provenance": {"pgm_sha256": "p", "yaml_sha256": "y"},
        "protected_code_sha256": {"spawn_split.py": "s"},
        "initial_decision_fingerprint": fingerprint, "field_fingerprints": fields,
        "source_observation_schema": {"shapes": "source"}, "projected_snapshot_schema": {"shapes": "projected"},
        "candidate_slot_count": 2 + index % 3, "candidate_valid_edge_count": 8 + index % 4,
        "valid_candidate_count_per_robot": [2, 2, 2, 2], "module_origins": [],
        "reachable_cache": {"tensor_sha256": "r" * 64, "area_m2": 222.68},
        "cleanup": {"sandbox_removed": True, "vendor_modules_after_close": []},
    }


class ResetCaptureValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = GenerationTests.registry
        cls.captures = [_capture(cls.registry, item, index=index) for index, item in enumerate(cls.registry.training_scenarios + cls.registry.validation_scenarios)]
        cls.captures += [_capture(cls.registry, cls.registry.training_scenarios[0], repeat=True), _capture(cls.registry, cls.registry.validation_scenarios[0], repeat=True)]
        cls.held = [_hash(f"held:{index}") for index in range(16)]

    def _summary(self, captures=None, held=None):
        return M.validate_reset_capture_collection(self.registry, captures or copy.deepcopy(self.captures), held or self.held)

    def test_capture_schema_validation(self): self.assertTrue(self._summary().validation_passed)
    def test_complete_fingerprint_uniqueness(self): self.assertEqual(self._summary().unique_primary_fingerprint_count, 300)
    def test_held_out_fingerprint_exclusion(self): self.assertTrue(self._summary().held_out_leakage_exclusion_valid)
    def test_train_validation_fingerprint_disjointness(self): self.assertTrue(self._summary().train_validation_separation_valid)
    def test_repeat_equality(self):
        self.assertTrue(M.compare_training_reset_captures(self.captures[0], self.captures[-2])["reproducible"])
    def test_reachable_hash_equality(self): self.assertTrue(self._summary().real_reset_valid)

    def test_candidate_empty_rejection(self):
        values = copy.deepcopy(self.captures); values[0]["candidate_slot_count"] = 0
        self.assertFalse(M.validate_reset_capture_collection(self.registry, values, self.held).validation_passed)

    def test_zero_valid_candidate_robot_rejection(self):
        values = copy.deepcopy(self.captures); values[0]["valid_candidate_count_per_robot"][2] = 0
        self.assertFalse(M.validate_reset_capture_collection(self.registry, values, self.held).validation_passed)

    def test_protocol_mismatch_rejection(self):
        values = copy.deepcopy(self.captures); values[1]["protocol"]["seed"] = 1
        self.assertFalse(M.validate_reset_capture_collection(self.registry, values, self.held).validation_passed)

    def test_map_hash_mismatch_rejection(self):
        values = copy.deepcopy(self.captures); values[1]["map_provenance"]["pgm_sha256"] = "bad"
        self.assertFalse(M.validate_reset_capture_collection(self.registry, values, self.held).validation_passed)

    def test_code_hash_mismatch_rejection(self):
        values = copy.deepcopy(self.captures); values[1]["protected_code_sha256"]["spawn_split.py"] = "bad"
        self.assertFalse(M.validate_reset_capture_collection(self.registry, values, self.held).validation_passed)

    def test_no_tensor_persisted(self): self.assertNotIn("tensor(", json.dumps(self.captures).lower())


class OutcomeBlindAndStaticTests(unittest.TestCase):
    def test_outcome_blind_generation_and_no_exp003_metric_input(self):
        forbidden = ("aggregate.json", "comparison.json", "auc", "coverage", "collision", "team_return", "episode_success", "exact_minus_greedy")
        for path in (SOURCE, BUILD_TOOL, VALIDATE_TOOL):
            text = path.read_text(encoding="utf-8").lower()
            self.assertFalse(any(token in text for token in forbidden), f"forbidden outcome token in {path}")

    def test_production_module_imports_no_vendor_runtime(self):
        tree = ast.parse(SOURCE.read_text(encoding="utf-8")); names = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import): names.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom): names.append(node.module or "")
        joined = " ".join(names)
        self.assertNotIn("marl_explore", joined); self.assertNotIn("runtime_reset", joined)

    def test_capture_tool_contains_no_external_step_call(self):
        tree = ast.parse(CAPTURE_TOOL.read_text(encoding="utf-8"))
        self.assertFalse(any(isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "step" for node in ast.walk(tree)))

    def test_no_learning_or_policy_components(self):
        forbidden = ("import torch", "optimizer", "training loop", "loss function", "policy inference", "reward logic", "rrt replacement", "scipy", "sklearn")
        for path in (SOURCE, BUILD_TOOL, VALIDATE_TOOL):
            text = path.read_text(encoding="utf-8").lower()
            self.assertFalse(any(token in text for token in forbidden), f"prohibited component in {path}")

    def test_no_subprocess_execution(self):
        for path in (SOURCE, BUILD_TOOL, CAPTURE_TOOL, VALIDATE_TOOL):
            tree = ast.parse(path.read_text(encoding="utf-8")); imports = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
            self.assertNotIn("subprocess", imports)


if __name__ == "__main__":
    unittest.main()
