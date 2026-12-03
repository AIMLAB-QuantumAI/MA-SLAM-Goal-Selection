"""Focused standard-library tests for TASK-016A pure diagnostic contracts."""

from __future__ import annotations

import ast
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = (
    ROOT / "isaac_marl" / "isaac_marl" / "training" / "candidate_availability_audit.py"
)
CAPTURE_PATH = ROOT / "isaac_marl" / "tools" / "capture_failed_spawn_candidate_diagnostic.py"
COMPARATOR_PATH = (
    ROOT / "isaac_marl" / "tools" / "compare_failed_spawn_candidate_diagnostics.py"
)


def load_module():
    name = f"task016a_test_module_{id(object())}"
    spec = importlib.util.spec_from_file_location(name, MODULE_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load candidate availability audit module")
    module = importlib.util.module_from_spec(spec)
    import sys
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def diagnostic_payload(
    scenario_id="TR102",
    suffix="a",
    *,
    real_count=32,
    valid=(0, 32, 28, 6),
    reachable=None,
):
    if reachable is None:
        reachable = valid
    edge_count = sum(valid)
    passed = real_count >= 1 and edge_count >= 4 and min(valid) >= 1
    zero_valid = [index for index, value in enumerate(valid) if value == 0]
    zero_reachable = [index for index, value in enumerate(reachable) if value == 0]
    reasons = [] if passed else [
        *([] if real_count else ["no_real_candidate_slots"]),
        *([] if edge_count >= 4 else ["total_valid_candidate_edges_below_4"]),
        *(f"robot_{index}_zero_valid_real_candidates" for index in zero_valid),
    ]
    candidate_table = []
    for slot in range(32):
        real = slot < real_count
        candidate_table.append({
            "slot_index": slot,
            "real": real,
            "information_gain": 0.5 if real else 0.0,
            "openness": 0.5 if real else 0.0,
            "valid_robot_indices": [
                robot for robot, count in enumerate(valid) if real and slot < count
            ],
            "reachable_robot_indices": [
                robot for robot, count in enumerate(reachable) if real and slot < count
            ],
        })
    return {
        "schema_version": "task016a-candidate-availability-diagnostic-v1",
        "task_id": "TASK-016A",
        "split_id": "POHANG-SPAWN-TRAIN-VAL-V1",
        "split_sha256": "1" * 64,
        "split_file_sha256": "2" * 64,
        "scenario_id": scenario_id,
        "capture_id": f"{scenario_id}-{suffix}",
        "split": "training" if scenario_id.startswith("TR") else "model_selection_validation",
        "stratum": "medium",
        "scenario_sha256": "3" * 64,
        "spawns": [[0.0, 0.0], [1.0, 0.0], [2.0, 0.0], [3.0, 0.0]],
        "map_provenance": {"pgm_sha256": "4" * 64, "yaml_sha256": "5" * 64},
        "protected_code_sha256": {"capture": "6" * 64},
        "runtime": {"device": "cuda:0", "finite": 1.0},
        "protocol": {"seed": 2026072010, "external_steps": 0},
        "initial_decision_fingerprint": "7" * 64,
        "field_fingerprints": {
            name: str(index + 1) * 64
            for index, name in enumerate((
                "pair_features", "candidate_features", "candidate_slot_mask",
                "candidate_valid_mask", "map_features", "scalars", "robot_type", "scan",
            ))
        },
        "source_observation_schema": {"cand": [1, 4, 32, 13]},
        "projected_snapshot_schema": {"pair_features": [1, 4, 32, 6]},
        "candidate_contract_passed": passed,
        "candidate_contract_failure_reasons": reasons,
        "candidate_slot_count": real_count,
        "real_candidate_slot_count": real_count,
        "candidate_valid_edge_count": edge_count,
        "valid_candidate_count_per_robot": list(valid),
        "reachable_candidate_count_per_robot": list(reachable),
        "unreachable_real_candidate_count_per_robot": [real_count - value for value in reachable],
        "zero_valid_robot_indices": zero_valid,
        "zero_reachable_robot_indices": zero_reachable,
        "candidate_valid_for_any_robot_count": max(valid, default=0),
        "candidate_valid_for_all_robots_count": min(valid, default=0),
        "per_candidate_valid_robot_count_histogram": {"0": 0, "1": 0, "2": 0, "3": 0, "4": 0},
        "per_candidate_reachable_robot_count_histogram": {"0": 0, "1": 0, "2": 0, "3": 0, "4": 0},
        "normalized_path_cost_per_robot": {
            "minimum_maximum": [{"minimum": 0.0, "maximum": 1.0}] * 4,
            "count_at_normalized_cap": [0, 0, 0, 0],
        },
        "candidate_information_gain": {"minimum": 0.0, "maximum": 1.0, "mean": 0.5},
        "candidate_openness": {"minimum": 0.0, "maximum": 1.0, "mean": 0.5},
        "valid_mask_equals_real_and_reachable_check": {"matches": True, "mismatch_count": 0},
        "reset_ban_state_expectation": {
            "source_expected_active_ban_count": 0,
            "mask_difference_count": 0,
            "consistent_with_no_active_ban": True,
        },
        "reachable_cache": {"tensor_sha256": "8" * 64, "area_m2": 100.0},
        "candidate_table": candidate_table,
        "module_origins": [],
        "cleanup": {"sandbox_removed": True},
        "vendor_pre_integrity": {"issue_count": 0},
        "vendor_post_integrity": {"issue_count": 0},
    }


def full_capture_set(**kwargs):
    captures = []
    for scenario_id in ("TR102", "TR108", "TR150", "TR196", "TR224", "VA048", "VA056"):
        for suffix in ("a", "b"):
            captures.append(diagnostic_payload(scenario_id, suffix, **kwargs))
    return captures


class ErrorHierarchyTests(unittest.TestCase):
    def test_public_errors_derive_from_common_base(self):
        module = load_module()
        for name in (
            "CandidateAvailabilityAuditConfigError",
            "CandidateAvailabilityAuditArtifactError",
            "CandidateAvailabilityAuditMismatchError",
        ):
            self.assertTrue(issubclass(getattr(module, name), module.CandidateAvailabilityAuditError))

    def test_actual_schema_failure_is_distinct_from_candidate_contract_failure(self):
        module = load_module()
        failed_contract = module.validate_scenario_diagnostic(diagnostic_payload())
        self.assertFalse(failed_contract.candidate_contract_passed)
        broken = diagnostic_payload()
        del broken["runtime"]
        with self.assertRaises(module.CandidateAvailabilityAuditArtifactError):
            module.validate_scenario_diagnostic(broken)


class DiagnosticSchemaTests(unittest.TestCase):
    def test_candidate_contract_pass(self):
        module = load_module()
        item = module.validate_scenario_diagnostic(
            diagnostic_payload(real_count=1, valid=(1, 1, 1, 1))
        )
        self.assertTrue(item.candidate_contract_passed)

    def test_candidate_contract_fail_preserves_zero_indices(self):
        module = load_module()
        item = module.validate_scenario_diagnostic(diagnostic_payload())
        self.assertFalse(item.candidate_contract_passed)
        self.assertEqual(item.zero_valid_robot_indices, (0,))
        self.assertEqual(item.zero_reachable_robot_indices, (0,))

    def test_strict_schema_rejects_missing_and_extra_keys(self):
        module = load_module()
        for mutation in ("missing", "extra"):
            with self.subTest(mutation=mutation):
                payload = diagnostic_payload()
                if mutation == "missing":
                    del payload["runtime"]
                else:
                    payload["undeclared"] = True
                with self.assertRaises(module.CandidateAvailabilityAuditArtifactError):
                    module.validate_scenario_diagnostic(payload)

    def test_valid_mask_equality_schema_is_enforced(self):
        module = load_module()
        payload = diagnostic_payload()
        payload["valid_mask_equals_real_and_reachable_check"] = {
            "matches": True, "mismatch_count": 1,
        }
        with self.assertRaises(module.CandidateAvailabilityAuditArtifactError):
            module.validate_scenario_diagnostic(payload)

    def test_candidate_table_must_cover_at_most_and_exactly_32_slots(self):
        module = load_module()
        for length in (31, 33):
            with self.subTest(length=length):
                payload = diagnostic_payload()
                if length == 31:
                    payload["candidate_table"].pop()
                else:
                    payload["candidate_table"].append(copy.deepcopy(payload["candidate_table"][-1]))
                with self.assertRaises(module.CandidateAvailabilityAuditArtifactError):
                    module.validate_scenario_diagnostic(payload)

    def test_non_json_tensor_like_object_is_rejected(self):
        module = load_module()
        payload = diagnostic_payload()
        payload["runtime"]["raw_tensor"] = object()
        with self.assertRaises(module.CandidateAvailabilityAuditArtifactError):
            module.validate_scenario_diagnostic(payload)


class PersistenceTests(unittest.TestCase):
    def test_failed_contract_can_be_persisted_and_loaded(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "capture.json"
            module.atomic_write_json(path, diagnostic_payload())
            self.assertTrue(path.exists())
            self.assertFalse(module.validate_scenario_diagnostic(module.strict_load_json(path)).candidate_contract_passed)
            self.assertFalse(path.with_name(path.name + ".tmp").exists())

    def test_strict_finite_json_rejects_nan(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "bad.json"
            path.write_text('{"value": NaN}', encoding="utf-8")
            with self.assertRaises(module.CandidateAvailabilityAuditArtifactError):
                module.strict_load_json(path)

    def test_atomic_write_does_not_overwrite(self):
        module = load_module()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "capture.json"
            module.atomic_write_json(path, diagnostic_payload())
            with self.assertRaises(module.CandidateAvailabilityAuditArtifactError):
                module.atomic_write_json(path, diagnostic_payload())
            self.assertFalse(path.with_name(path.name + ".tmp").exists())


class VerdictTests(unittest.TestCase):
    def test_identical_starvation_is_confirmed(self):
        module = load_module()
        summary = module.diagnose_candidate_availability(full_capture_set())
        self.assertEqual(summary.verdict, "CONFIRMED_PER_ROBOT_REACHABILITY_STARVATION")
        self.assertEqual(len(summary.comparisons), 7)
        self.assertTrue(all(item.reproducible for item in summary.comparisons))

    def test_slot_failure_has_candidate_slot_verdict(self):
        module = load_module()
        summary = module.diagnose_candidate_availability(
            full_capture_set(real_count=0, valid=(0, 0, 0, 0))
        )
        self.assertEqual(summary.verdict, "CANDIDATE_SLOT_GENERATION_FAILURE")

    def test_same_seed_fingerprint_mismatch_is_nondeterministic(self):
        module = load_module()
        captures = full_capture_set()
        captures[1]["initial_decision_fingerprint"] = "f" * 64
        summary = module.diagnose_candidate_availability(captures)
        self.assertEqual(summary.verdict, "NONDETERMINISTIC_RESET_FAILURE")

    def test_incomplete_evidence_is_unresolved(self):
        module = load_module()
        summary = module.diagnose_candidate_availability(full_capture_set()[:-1])
        self.assertEqual(summary.verdict, "UNRESOLVED")


class RepairContractTests(unittest.TestCase):
    def test_exact_quotas_v1_history_and_unaffected_count(self):
        module = load_module()
        artifact = module.repair_contract_to_artifact(module.build_frozen_repair_contract(
            "CONFIRMED_PER_ROBOT_REACHABILITY_STARVATION"
        ))
        self.assertEqual(artifact["replacement_quotas"], {
            "training": {"medium": 3, "dispersed": 2},
            "model_selection_validation": {"dispersed": 2},
        })
        self.assertEqual(artifact["unaffected_scenario_count"], 293)
        self.assertIn("immutable", artifact["v1_artifact_policy"])
        self.assertEqual(artifact["proposed_v2_split_id"], "POHANG-SPAWN-TRAIN-VAL-V2")
        self.assertEqual(artifact["contract"]["selection"]["policy_outcome_inputs"], [])
        self.assertFalse(artifact["contract"]["v2_proposal"]["created_by_task016a"])


class StaticProhibitionTests(unittest.TestCase):
    def test_pure_and_comparator_imports_are_bounded(self):
        for path in (MODULE_PATH, COMPARATOR_PATH):
            with self.subTest(path=path.name):
                tree = ast.parse(path.read_text(encoding="utf-8"))
                imports = {
                    alias.name
                    for node in ast.walk(tree)
                    if isinstance(node, ast.Import)
                    for alias in node.names
                } | {
                    node.module or ""
                    for node in ast.walk(tree)
                    if isinstance(node, ast.ImportFrom)
                }
                forbidden = ("marl_explore", "runtime_reset", "persistent_session", "rollout", "scipy", "numpy")
                self.assertFalse(any(any(token in name.lower() for token in forbidden) for name in imports))

    def test_capture_has_no_external_step_reset_commit_or_learning_call(self):
        source = CAPTURE_PATH.read_text(encoding="utf-8")
        for token in (".step(", ".reset(", "commit_one(", "apply_tentative(", "optimizer.", "backward(", "loss("):
            with self.subTest(token=token):
                self.assertNotIn(token, source)

    def test_no_policy_result_or_statistical_comparison_import(self):
        sources = "\n".join(
            path.read_text(encoding="utf-8").lower()
            for path in (MODULE_PATH, CAPTURE_PATH, COMPARATOR_PATH)
        )
        for token in ("exp-003", "comparison.json", "scipy", "statistics", "mannwhitney", "ttest"):
            with self.subTest(token=token):
                self.assertNotIn(token, sources)


if __name__ == "__main__":
    unittest.main()
