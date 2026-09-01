"""Focused standard-library tests for TASK-016B spawn split repair."""

from __future__ import annotations

import ast
from dataclasses import replace
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = ROOT / "isaac_marl" / "isaac_marl"
EVALUATION_DIR = PACKAGE_ROOT / "evaluation"
TRAINING_DIR = PACKAGE_ROOT / "training"
PACKAGE = "task016b_repair_test"
V1_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_train_val_spawn_split_v1.json"
V2_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_train_val_spawn_split_v2.json"
SUITE_PATH = ROOT / "isaac_marl" / "configs" / "active_exploration" / "fixed_map_spawn_suite_v1.json"
TASK016_CAPTURES = ROOT / "docs" / "research" / "logs" / "raw" / "TASK-016_training-validation-spawn-split_20260720-230729+0900" / "captures"
REPAIR_PATH = TRAINING_DIR / "spawn_split_repair.py"
CAPTURE_TOOL = ROOT / "isaac_marl" / "tools" / "capture_training_spawn_repair_candidate.py"


def _namespace(name: str, path: Path) -> None:
    module = ModuleType(name)
    module.__path__ = [str(path)]
    module.__package__ = name
    sys.modules[name] = module


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_namespace(PACKAGE, PACKAGE_ROOT)
_namespace(f"{PACKAGE}.evaluation", EVALUATION_DIR)
_namespace(f"{PACKAGE}.training", TRAINING_DIR)
suite_module = _load(f"{PACKAGE}.evaluation.spawn_suite", EVALUATION_DIR / "spawn_suite.py")
split_module = _load(f"{PACKAGE}.training.spawn_split", TRAINING_DIR / "spawn_split.py")
repair = _load(f"{PACKAGE}.training.spawn_split_repair", REPAIR_PATH)


def _strict(path: Path) -> dict[str, object]:
    return json.loads(
        path.read_text(encoding="utf-8"),
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
    )


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _metadata():
    return suite_module.load_fixed_vendor_map(
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.pgm",
        ROOT / "environment" / "rrt_marl" / "map_pohang_open.yaml",
        cell=0.10,
    )


class PublicContractTests(unittest.TestCase):
    """Independently validates public types and artifact safety."""

    def test_public_error_hierarchy_and_frozen_dataclasses(self) -> None:
        for name in (
            "SpawnSplitRepairConfigError", "SpawnSplitRepairGenerationError",
            "SpawnSplitRepairCaptureError", "SpawnSplitRepairValidationError",
            "SpawnSplitRepairArtifactError",
        ):
            self.assertTrue(issubclass(getattr(repair, name), repair.SpawnSplitRepairError))
        for name in (
            "RepairConfiguration", "ReserveCandidate", "ReserveAttempt",
            "AcceptedReplacement", "ReusedCapture", "RepairedRegistry", "ValidationSummary",
        ):
            self.assertTrue(getattr(repair, name).__dataclass_params__.frozen)

    def test_frozen_configuration_and_quotas(self) -> None:
        self.assertEqual(repair.RepairConfiguration().maximum_fresh_attempts, 128)
        with self.assertRaises(repair.SpawnSplitRepairConfigError):
            repair.RepairConfiguration(held_out_minimum_m=1.49)
        with self.assertRaises(repair.SpawnSplitRepairConfigError):
            repair.RepairConfiguration(registry_minimum_m=0.99)
        self.assertEqual(
            repair.TARGET_CONTRACT,
            {
                "TR102": ("training", "medium"), "TR108": ("training", "medium"),
                "TR150": ("training", "medium"), "TR196": ("training", "dispersed"),
                "TR224": ("training", "dispersed"),
                "VA048": ("model_selection_validation", "dispersed"),
                "VA056": ("model_selection_validation", "dispersed"),
            },
        )

    def test_strict_finite_json_and_atomic_write(self) -> None:
        with tempfile.TemporaryDirectory(dir=ROOT / "isaac_marl") as directory:
            path = Path(directory) / "artifact.json"
            repair.atomic_write_json(path, {"finite": 1.0})
            self.assertEqual(_strict(path), {"finite": 1.0})
            self.assertFalse(path.with_name(path.name + ".tmp").exists())
            with self.assertRaises(repair.SpawnSplitRepairArtifactError):
                repair.atomic_write_json(path, {"other": 2})
            bad = Path(directory) / "bad.json"
            bad.write_text('{"value": NaN}', encoding="utf-8")
            with self.assertRaises(repair.SpawnSplitRepairArtifactError):
                repair.strict_load_json(bad)
            nonfinite = Path(directory) / "nonfinite.json"
            with self.assertRaises(repair.SpawnSplitRepairArtifactError):
                repair.atomic_write_json(nonfinite, {"value": float("inf")})
            self.assertFalse(nonfinite.exists())
            self.assertFalse(nonfinite.with_name(nonfinite.name + ".tmp").exists())


class ReproductionAndStaticGateTests(unittest.TestCase):
    """Independently reconstructs the full frozen pool and static reserve gates."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.metadata = _metadata()
        cls.v1 = _strict(V1_PATH)
        cls.suite = _strict(SUITE_PATH)
        cls.reproduction, cls.reserve = repair.reconstruct_v1_and_reserve_order(
            cls.metadata, cls.suite["scenarios"], cls.v1
        )

    def test_exact_v1_pool_and_selection_reproduction(self) -> None:
        self.assertTrue(self.reproduction["passed"])
        self.assertEqual(self.reproduction["total_pool_size"], 12000)
        self.assertEqual(self.reproduction["selected_count"], 300)
        self.assertEqual(self.reproduction["pool_counts"], {name: 4000 for name in split_module.STRATA})
        self.assertEqual(self.reproduction["reserve_counts"], {name: 3900 for name in split_module.STRATA})

    def test_deterministic_outcome_blind_reserve_order(self) -> None:
        second_reproduction, second_reserve = repair.reconstruct_v1_and_reserve_order(
            self.metadata, self.suite["scenarios"], self.v1
        )
        self.assertEqual(self.reproduction["reserve_order_sha256"], second_reproduction["reserve_order_sha256"])
        self.assertEqual(self.reproduction["outcome_inputs_used"], [])
        self.assertEqual(
            [[item.scenario_sha256 for item in self.reserve[name]] for name in split_module.STRATA],
            [[item.scenario_sha256 for item in second_reserve[name]] for name in split_module.STRATA],
        )

    def test_static_stratum_split_and_distance_gates(self) -> None:
        current = [
            item for item in list(self.v1["training_scenarios"]) + list(self.v1["validation_scenarios"])
            if item["scenario_id"] not in repair.FAILED_SCENARIO_IDS
        ]
        candidate = next(
            item for item in self.reserve["medium"]
            if repair.validate_repair_candidate_static_contract(
                item, target_scenario_id="TR102", metadata=self.metadata,
                held_out_scenarios=self.suite["scenarios"], current_registry=current,
            )["passed"]
        )
        passed = repair.validate_repair_candidate_static_contract(
            candidate, target_scenario_id="TR102", metadata=self.metadata,
            held_out_scenarios=self.suite["scenarios"], current_registry=current,
        )
        self.assertTrue(passed["passed"])
        self.assertGreaterEqual(passed["held_out_minimum_distance_m"], 1.50)
        self.assertGreaterEqual(passed["registry_minimum_distance_m"], 1.00)
        wrong = replace(candidate, stratum="dispersed")
        evidence = repair.validate_repair_candidate_static_contract(
            wrong, target_scenario_id="TR102", metadata=self.metadata,
            held_out_scenarios=self.suite["scenarios"], current_registry=current,
        )
        self.assertIn("wrong_stratum", evidence["rejection_reasons"])
        with self.assertRaises(repair.SpawnSplitRepairConfigError):
            repair.validate_repair_candidate_static_contract(
                candidate, target_scenario_id="VA999", metadata=self.metadata,
                held_out_scenarios=self.suite["scenarios"], current_registry=current,
            )
        held_duplicate = {
            "scenario_sha256": candidate.scenario_sha256, "spawns": [list(p) for p in candidate.spawns]
        }
        evidence = repair.validate_repair_candidate_static_contract(
            candidate, target_scenario_id="TR102", metadata=self.metadata,
            held_out_scenarios=[held_duplicate], current_registry=current,
        )
        self.assertIn("held_out_distance_below_1_50_m", evidence["rejection_reasons"])
        updated = current + [{
            "scenario_id": "TR102", "scenario_sha256": candidate.scenario_sha256,
            "spawns": [list(p) for p in candidate.spawns], "split": "training", "stratum": "medium",
        }]
        evidence = repair.validate_repair_candidate_static_contract(
            candidate, target_scenario_id="TR102", metadata=self.metadata,
            held_out_scenarios=self.suite["scenarios"], current_registry=updated,
        )
        self.assertIn("registry_scenario_hash_duplicate", evidence["rejection_reasons"])
        self.assertIn("registry_distance_below_1_00_m", evidence["rejection_reasons"])


class AttemptStateAndReuseTests(unittest.TestCase):
    """Independently validates rejection semantics and provenance reuse."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.v1 = _strict(V1_PATH)
        cls.suite = _strict(SUITE_PATH)
        cls.metadata = _metadata()

    def _state_fixture(self) -> tuple[dict[str, object], list[dict[str, object]]]:
        reserve = {name: [] for name in split_module.STRATA}
        rank_counts = {"medium": 4, "dispersed": 4}
        for stratum, count in rank_counts.items():
            for rank in range(1, count + 1):
                reserve[stratum].append({
                    "reserve_rank": rank, "stratum": stratum,
                    "spawns": [[float(rank), 0.0], [float(rank), 2.0], [float(rank), 4.0], [float(rank), 6.0]],
                    "scenario_sha256": hashlib.sha256(f"{stratum}-{rank}".encode()).hexdigest(),
                    "clearance_per_robot": [1.0] * 4, "continued_farthest_distance": 1.0,
                })
        plan = {
            "schema_version": repair.PLAN_SCHEMA_VERSION,
            "reserve_order": reserve, "reused_captures": [], "held_out_fingerprints": [],
            "reference_capture_contract": {},
        }
        ordered = [
            ("TR102", "medium", 1), ("TR108", "medium", 2), ("TR150", "medium", 3),
            ("TR196", "dispersed", 1), ("TR224", "dispersed", 2),
            ("VA048", "dispersed", 3), ("VA056", "dispersed", 4),
        ]
        payloads = [{
            "target_scenario_id": target, "reserve_rank": rank,
            "artifact_path": f"attempts/{target}.json",
            "initial_decision_fingerprint": hashlib.sha256(target.encode()).hexdigest(),
            "outcome": "accepted",
        } for target, _, rank in ordered]
        return plan, payloads

    def test_candidate_failure_is_persisted_and_skipped(self) -> None:
        plan, payloads = self._state_fixture()
        failed = dict(payloads[0])
        failed["outcome"] = "candidate_failure"
        payloads[0] = failed
        extra = dict(payloads[1])
        extra.update({
            "target_scenario_id": "TR102", "reserve_rank": 2,
            "artifact_path": "attempts/TR102-r2.json",
            "initial_decision_fingerprint": hashlib.sha256(b"TR102-r2").hexdigest(),
        })
        payloads.insert(1, extra)
        # Shift later medium targets because the shared medium reserve cursor advanced.
        payloads[2]["reserve_rank"] = 3
        payloads[3]["reserve_rank"] = 4

        def runtime_reasons(payload, **_kwargs):
            return ["robot_0_zero_valid_real_candidates"] if payload["outcome"] == "candidate_failure" else []

        with mock.patch.object(repair, "validate_repair_candidate_static_contract", return_value={"passed": True, "rejection_reasons": []}), mock.patch.object(repair, "_fresh_capture_runtime_reasons", side_effect=runtime_reasons):
            state = repair.evaluate_attempt_state(
                plan, payloads, metadata=self.metadata,
                held_out_scenarios=self.suite["scenarios"], v1_artifact=self.v1,
            )
        self.assertTrue(state["complete"])
        self.assertEqual(state["runtime_attempt_count"], 8)
        self.assertFalse(state["attempts"][0].accepted)
        self.assertEqual(state["attempts"][0].rejection_reasons, ("robot_0_zero_valid_real_candidates",))
        self.assertTrue(state["attempts"][1].accepted)

    def test_runtime_failure_is_not_candidate_rejection(self) -> None:
        plan, payloads = self._state_fixture()
        with mock.patch.object(repair, "validate_repair_candidate_static_contract", return_value={"passed": True, "rejection_reasons": []}), mock.patch.object(repair, "_fresh_capture_runtime_reasons", side_effect=repair.SpawnSplitRepairCaptureError("construction failure")):
            with self.assertRaises(repair.SpawnSplitRepairCaptureError):
                repair.evaluate_attempt_state(
                    plan, payloads, metadata=self.metadata,
                    held_out_scenarios=self.suite["scenarios"], v1_artifact=self.v1,
                )

    def test_capture_reuse_accepts_exact_and_rejects_changed_field(self) -> None:
        v1_all = list(self.v1["training_scenarios"]) + list(self.v1["validation_scenarios"])
        scenario = next(item for item in v1_all if item["scenario_id"] == "TR000")
        path = TASK016_CAPTURES / "TR000.json"
        payload = _strict(path)
        reference = repair.capture_reference(payload)
        exact = repair.validate_capture_reuse(
            scenario, payload, original_path=path.relative_to(ROOT).as_posix(),
            file_sha256=_sha256(path), bytes_count=path.stat().st_size, reference=reference,
        )
        self.assertTrue(all(exact.gates.values()))
        changed = json.loads(json.dumps(payload))
        changed["field_fingerprints"]["scan"] = "0" * 64
        with self.assertRaises(repair.SpawnSplitRepairValidationError):
            repair.validate_capture_reuse(
                scenario, changed, original_path=path.relative_to(ROOT).as_posix(),
                file_sha256=_sha256(path), bytes_count=path.stat().st_size,
                reference=reference, expected=exact,
            )


class StaticSourceBoundaryTests(unittest.TestCase):
    """Independently validates that pure and capture surfaces stay bounded."""

    def test_pure_module_has_no_vendor_or_runtime_framework_import(self) -> None:
        tree = ast.parse(REPAIR_PATH.read_text(encoding="utf-8"))
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.append(node.module or "")
        forbidden = ("marl_explore", "environment", "isaaclab", "omni", "skrl", "torch")
        self.assertFalse([name for name in imports if name.startswith(forbidden)])

    def test_capture_tool_contains_no_external_step_or_learning_calls(self) -> None:
        tree = ast.parse(CAPTURE_TOOL.read_text(encoding="utf-8"))
        attribute_calls = {
            node.func.attr for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        }
        name_calls = {
            node.func.id for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        self.assertNotIn("step", attribute_calls)
        self.assertFalse(attribute_calls & {"backward", "optimize", "train", "evaluate"})
        self.assertFalse(name_calls & {"policy", "reward", "planner", "rrt", "optimizer"})


class FinalArtifactContractTests(unittest.TestCase):
    """Independently validates the completed v2 artifact when it is present."""

    def setUp(self) -> None:
        if not V2_PATH.exists():
            self.skipTest("v2 artifact is produced only after focused pre-capture tests")
        self.v1 = _strict(V1_PATH)
        self.v2 = _strict(V2_PATH)
        self.all_v1 = list(self.v1["training_scenarios"]) + list(self.v1["validation_scenarios"])
        self.all_v2 = list(self.v2["training_scenarios"]) + list(self.v2["validation_scenarios"])

    def test_counts_quotas_unchanged_and_unique_hashes(self) -> None:
        self.assertEqual((len(self.v2["training_scenarios"]), len(self.v2["validation_scenarios"])), (240, 60))
        self.assertEqual(self.v2["stratum_counts"]["training"], {name: 80 for name in split_module.STRATA})
        self.assertEqual(self.v2["stratum_counts"]["model_selection_validation"], {name: 20 for name in split_module.STRATA})
        old = {item["scenario_id"]: item for item in self.all_v1}
        new = {item["scenario_id"]: item for item in self.all_v2}
        changed = {key for key in new if new[key] != old[key]}
        self.assertEqual(changed, set(repair.FAILED_SCENARIO_IDS))
        self.assertEqual(sum(new[key] == old[key] for key in new), 293)
        self.assertTrue(all(new[item["scenario_id"]] == item for item in self.all_v1 if item["stratum"] == "compact"))
        self.assertEqual(len({item["scenario_sha256"] for item in self.all_v2}), 300)

    def test_fingerprints_repeats_components_and_availability(self) -> None:
        fingerprints = self.v2["primary_reset_fingerprints"]
        self.assertEqual(len(fingerprints), 300)
        self.assertEqual(len(set(fingerprints.values())), 300)
        train = {fingerprints[item["scenario_id"]] for item in self.v2["training_scenarios"]}
        validation = {fingerprints[item["scenario_id"]] for item in self.v2["validation_scenarios"]}
        self.assertFalse(train & validation)
        self.assertEqual(len(self.v2["replacement_manifest"]), 7)
        self.assertEqual(len(self.v2["fresh_capture_manifest"]), 7)
        self.assertEqual(len(self.v2["repeat_capture_manifest"]), 2)
        self.assertTrue(all(item["reproducible"] for item in self.v2["repeat_capture_manifest"]))
        self.assertTrue(all(min(item["valid_candidate_count_per_robot"]) >= 1 for item in self.v2["fresh_capture_manifest"]))
        components = {
            (item["reachable_cache"]["tensor_sha256"], item["reachable_cache"]["area_m2"])
            for item in self.v2["fresh_capture_manifest"]
        }
        self.assertEqual(len(components), 1)


if __name__ == "__main__":
    unittest.main()
