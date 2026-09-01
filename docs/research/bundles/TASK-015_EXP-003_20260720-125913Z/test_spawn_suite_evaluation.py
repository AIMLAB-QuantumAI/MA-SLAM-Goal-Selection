from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = ROOT / "isaac_marl/isaac_marl/evaluation/spawn_suite_evaluation.py"
TOOLS = (
    ROOT / "isaac_marl/tools/build_spawn_suite_evaluation_plan.py",
    ROOT / "isaac_marl/tools/run_spawn_suite_strategy.py",
    ROOT / "isaac_marl/tools/compare_spawn_suite_pair.py",
    ROOT / "isaac_marl/tools/aggregate_spawn_suite_evaluation.py",
)
SPEC = importlib.util.spec_from_file_location("task015_test_module", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
M = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = M
SPEC.loader.exec_module(M)


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def make_suite() -> dict[str, object]:
    strata = ["baseline"] + ["compact"] * 5 + ["medium"] * 5 + ["dispersed"] * 5
    scenarios = []
    for index, scenario_id in enumerate(M.SCENARIO_IDS):
        if scenario_id == "S00_baseline":
            spawns = [[8.0, -2.5], [8.0, 0.0], [8.0, 2.7], [8.0, -5.0]]
        else:
            spawns = [[float(index + r), float(index - r)] for r in range(4)]
        scenarios.append(
            {
                "scenario_id": scenario_id,
                "scenario_sha256": _hash(f"scenario:{scenario_id}"),
                "stratum": strata[index],
                "split": "held_out_evaluation",
                "spawns": spawns,
            }
        )
    return {
        "suite_id": M.SUITE_ID,
        "scenario_count": 16,
        "classification": "held_out_evaluation",
        "suite_sha256": M.EXPECTED_SUITE_CANONICAL_SHA256,
        "map": {
            "pgm": "environment/rrt_marl/map_pohang_open.pgm",
            "yaml": "environment/rrt_marl/map_pohang_open.yaml",
            "pgm_sha256": _hash("pgm"),
            "yaml_sha256": _hash("yaml"),
        },
        "scenarios": scenarios,
    }


def make_plan() -> dict[str, object]:
    suite = make_suite()
    captures = {
        scenario_id: {
            "scenario_sha256": suite["scenarios"][index]["scenario_sha256"],
            "initial_decision_fingerprint": _hash(f"initial:{scenario_id}"),
            "field_fingerprints": {f"field_{i}": _hash(f"{scenario_id}:{i}") for i in range(8)},
        }
        for index, scenario_id in enumerate(M.SCENARIO_IDS)
    }
    return M.build_evaluation_plan(
        suite,
        {"validation_passed": True, "failures": []},
        captures,
        suite_token="20260720-120000Z",
        suite_path="isaac_marl/configs/active_exploration/fixed_map_spawn_suite_v1.json",
        suite_file_sha256=M.EXPECTED_SUITE_FILE_SHA256,
        validation_path="docs/research/audits/TASK-014_FIXED_MAP_SPAWN_SUITE_VALIDATION.json",
        validation_sha256=M.EXPECTED_TASK014_VALIDATION_SHA256,
        vendor_snapshot_sha256=_hash("vendor"),
        protected_code_sha256={"isaac_marl/code.py": _hash("code")},
        result_root="results/active_exploration/assignment_strategy_spawn_suite/EXP-003_20260720-120000Z",
    )


def make_result(strategy: str) -> object:
    exact_columns = (0, 1, 2, 3)
    greedy_columns = (0, 1, 2, 3)
    legacy_step = SimpleNamespace(
        step_index=0,
        consumed_decision_id=0,
        next_decision_id=1,
        selected_matching_columns=exact_columns if strategy == "exact" else greedy_columns,
        decoded_external_actions=(0, 1, 2, 3),
        decoded_idle_mask=(False, False, False, False),
        reward_per_robot=(1.0, 1.0, 1.0, 1.0),
        team_reward=4.0,
        coverage=0.96,
        delta_area=10.0,
        distance_per_robot=(1.0, 1.0, 1.0, 1.0),
        team_distance=4.0,
        collision_mask=(False, False, False, False),
        collision_robot_event_count=0,
        terminated=True,
        truncated=False,
        auto_reset=True,
        valid_candidate_edge_count=16,
        candidate_slot_count=8,
        real_selection_count=4,
        idle_selection_count=0,
        all_idle=False,
        idle_with_valid_candidate_count=0,
        candidate_idle_tie_count=0,
        multiple_best_candidate_tie_count=0,
        selected_on_tie_count=0,
        independent_duplicate_exists=False,
        independent_duplicate_robot_excess=0,
        matching_differs_from_independent=False,
        scoring_latency_seconds=0.1,
        assembly_latency_seconds=0.1,
        solver_latency_seconds=0.1,
        decode_latency_seconds=0.1,
        external_step_latency_seconds=0.1,
        total_decision_latency_seconds=0.5,
    )
    step = SimpleNamespace(
        legacy_step=legacy_step,
        executed_strategy=strategy,
        exact_selected_matching_columns=exact_columns,
        greedy_selected_matching_columns=greedy_columns,
        exact_total_utility=4.0,
        greedy_total_utility=4.0,
        exact_minus_greedy_utility=0.0,
        exact_greedy_assignment_difference_count=0,
        exact_greedy_assignments_differ=False,
        exact_greedy_utilities_tied=True,
        exact_solver_latency_seconds=0.01,
        greedy_solver_latency_seconds=0.02,
    )
    legacy_summary = SimpleNamespace(
        decisions_executed=1,
        end_reason="terminated",
        episode_success=True,
        episode_truncated=False,
        final_transition_coverage=0.96,
        maximum_transition_coverage=0.96,
        first_decision_reaching_0_80=0,
        first_decision_reaching_0_90=0,
        first_decision_reaching_0_95=0,
        total_delta_area=10.0,
        cumulative_team_return=4.0,
        per_robot_return=(1.0, 1.0, 1.0, 1.0),
        total_distance=4.0,
        per_robot_distance=(1.0, 1.0, 1.0, 1.0),
        collision_robot_events=0,
        collision_rounds=0,
        real_selections=4,
        idle_selections=0,
        idle_fraction=0.0,
        all_idle_rounds=0,
        idle_with_valid_candidate_count=0,
        candidate_idle_tie_robot_decisions=0,
        multiple_best_candidate_tie_robot_decisions=0,
        selected_on_tie_robot_decisions=0,
        independent_duplicate_pressure_rounds=0,
        independent_duplicate_robot_excess=0,
        cumulative_exclusivity_cost=0.0,
        wall_clock_open_seconds=1.0,
        wall_clock_decision_seconds=1.0,
        wall_clock_close_seconds=1.0,
        wall_clock_total_seconds=3.0,
        simulated_time_available=False,
        trajectory_fingerprint=_hash(f"trajectory:{strategy}"),
    )
    summary = SimpleNamespace(
        legacy_summary=legacy_summary,
        executed_strategy=strategy,
        greedy_robot_order=(0, 1, 2, 3),
        initial_decision_fingerprint="",
        cumulative_executed_assignment_utility=4.0,
        cumulative_exact_assignment_utility=4.0,
        cumulative_greedy_assignment_utility=4.0,
        cumulative_exact_minus_greedy_utility=0.0,
        exact_greedy_disagreement_rounds=0,
        exact_greedy_robot_decision_differences=0,
    )
    return SimpleNamespace(
        steps=(step,),
        summary=summary,
        module_origins=(("marl_explore.env", "environment/rrt_marl/marl_explore/env.py"),),
        terminal_next_snapshot_was_post_auto_reset=True,
        rng_states_restored=True,
    )


def make_run_artifact(plan: dict[str, object], scenario_id: str, strategy: str) -> dict[str, object]:
    scenario = M.scenario_from_plan(plan, scenario_id)
    result = make_result(strategy)
    result.summary.initial_decision_fingerprint = scenario["expected_initial_decision_fingerprint"]
    metadata = M.ScenarioRunMetadata(
        suite_token=plan["suite_token"],
        scenario_id=scenario_id,
        scenario_sha256=scenario["scenario_sha256"],
        spawns=tuple(tuple(point) for point in scenario["spawns"]),
        expected_initial_decision_fingerprint=scenario["expected_initial_decision_fingerprint"],
        strategy=strategy,
        run_order_position=M.strategy_position(scenario_id, strategy),
        result_path=f"{plan['result_root']}/scenarios/{scenario_id}/{strategy}/rollout.json",
    )
    return M.serialize_strategy_run(
        result,
        metadata=metadata,
        evaluation_plan_sha256=_hash("plan"),
        fixed_protocol=plan["fixed_protocol"],
        heuristic={"formula": "3*information_gain-path_cost"},
        runtime={"execution_counts": {"external_steps": 1}},
        vendor_provenance={"snapshot_sha256": plan["vendor_snapshot_sha256"]},
        protected_code_sha256=plan["protected_code_sha256"],
        cleanup={"sandbox_removed": True, "vendor_modules_after_close": []},
    )


def make_pair(plan: dict[str, object], scenario_id: str = "S00_baseline") -> tuple[dict[str, object], dict[str, object]]:
    return make_run_artifact(plan, scenario_id, "exact"), make_run_artifact(plan, scenario_id, "greedy_sequential")


def compare(plan: dict[str, object], exact: dict[str, object], greedy: dict[str, object]) -> dict[str, object]:
    return M.build_scenario_pair_comparison(
        plan,
        exact,
        greedy,
        evaluation_plan_sha256=_hash("plan"),
        exact_artifact_path="exact/rollout.json",
        greedy_artifact_path="greedy/rollout.json",
        exact_artifact_sha256=_hash("exact"),
        greedy_artifact_sha256=_hash("greedy"),
    )


def make_comparisons(plan: dict[str, object]) -> dict[str, dict[str, object]]:
    result = {}
    for index, scenario_id in enumerate(M.SCENARIO_IDS):
        scenario = M.scenario_from_plan(plan, scenario_id)
        exact = {metric.name: float(index + 2) for metric in M.ALL_METRICS}
        greedy = {metric.name: float(index + 1) for metric in M.ALL_METRICS}
        exact["episode_success"] = bool(index % 2 == 0)
        greedy["episode_success"] = bool(index % 3 == 0)
        result[scenario_id] = {
            "scenario_id": scenario_id,
            "scenario_sha256": scenario["scenario_sha256"],
            "expected_initial_decision_fingerprint": scenario["expected_initial_decision_fingerprint"],
            "stratum": scenario["stratum"],
            "process_order": scenario["process_order"],
            "pair_valid": True,
            "exact_endpoint_values": exact,
            "greedy_endpoint_values": greedy,
            "raw_exact_minus_greedy_differences": {
                metric.name: float(exact[metric.name]) - float(greedy[metric.name])
                for metric in M.ALL_METRICS
            },
            "counterfactual_summary_by_run": {
                trajectory: {
                    "cumulative_exact_minus_greedy_utility": 1.0,
                    "exact_greedy_disagreement_rounds": 1,
                    "exact_greedy_robot_decision_differences": 1,
                    "exact_solver_latency_seconds_total": 0.1,
                    "greedy_solver_latency_seconds_total": 0.2,
                }
                for trajectory in ("exact_executed_trajectory", "greedy_executed_trajectory")
            },
        }
    return result


class PlanTests(unittest.TestCase):
    def test_task014_suite_hash_gate(self) -> None:
        suite = make_suite()
        captures = {sid: {"scenario_sha256": suite["scenarios"][i]["scenario_sha256"], "initial_decision_fingerprint": _hash(sid), "field_fingerprints": {str(j): _hash(f"{sid}{j}") for j in range(8)}} for i, sid in enumerate(M.SCENARIO_IDS)}
        with self.assertRaises(M.SpawnSuiteEvaluationConfigError):
            M.build_evaluation_plan(suite, {"validation_passed": True, "failures": []}, captures, suite_token="20260720-120000Z", suite_path="suite.json", suite_file_sha256="0" * 64, validation_path="validation.json", validation_sha256=M.EXPECTED_TASK014_VALIDATION_SHA256, vendor_snapshot_sha256=_hash("vendor"), protected_code_sha256={"x": _hash("x")}, result_root="results/EXP-003_20260720-120000Z")

    def test_exact_scenario_count_requirement(self) -> None:
        plan = make_plan(); plan["scenario_count"] = 15
        with self.assertRaises(M.SpawnSuiteEvaluationConfigError): M.validate_evaluation_plan(plan)

    def test_scenario_id_validation(self) -> None:
        plan = make_plan(); plan["scenario_ids"][1] = "bad"
        with self.assertRaises(M.SpawnSuiteEvaluationConfigError): M.validate_evaluation_plan(plan)

    def test_scenario_hash_validation(self) -> None:
        plan = make_plan(); plan["scenarios"][0]["scenario_sha256"] = "bad"
        with self.assertRaises(M.SpawnSuiteEvaluationConfigError): M.validate_evaluation_plan(plan)

    def test_expected_fingerprint_propagation(self) -> None:
        plan = make_plan(); scenario = M.scenario_from_plan(plan, "S08")
        self.assertEqual(scenario["expected_initial_decision_fingerprint"], _hash("initial:S08"))

    def test_counterbalance_is_exactly_eight_and_eight(self) -> None:
        plan = make_plan(); self.assertEqual(plan["counterbalance"]["exact_first_count"], 8); self.assertEqual(plan["counterbalance"]["greedy_first_count"], 8)

    def test_s00_uses_suite_persisted_spawns(self) -> None:
        self.assertEqual(M.scenario_from_plan(make_plan(), "S00_baseline")["spawns"], [[8.0, -2.5], [8.0, 0.0], [8.0, 2.7], [8.0, -5.0]])

    def test_exp002_cannot_be_reused(self) -> None:
        plan = make_plan(); self.assertEqual(plan["experiment_id"], "EXP-003"); self.assertNotIn("EXP-002", plan["result_root"])

    def test_strategy_position_validation(self) -> None:
        self.assertEqual(M.strategy_position("S00_baseline", "exact"), 1); self.assertEqual(M.strategy_position("S01", "greedy_sequential"), 1)
        plan = make_plan(); scenario = M.scenario_from_plan(plan, "S01")
        with self.assertRaises(M.SpawnSuiteEvaluationConfigError):
            M.ScenarioRunMetadata(plan["suite_token"], "S01", scenario["scenario_sha256"], tuple(tuple(v) for v in scenario["spawns"]), scenario["expected_initial_decision_fingerprint"], "exact", 1, f"{plan['result_root']}/scenarios/S01/exact/rollout.json")

    def test_stratum_counts(self) -> None:
        plan = make_plan(); counts = {name: sum(s["stratum"] == name for s in plan["scenarios"]) for name in ("baseline", "compact", "medium", "dispersed")}; self.assertEqual(counts, {"baseline": 1, "compact": 5, "medium": 5, "dispersed": 5})


class SerializationAndPairTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = make_plan()

    def test_exact_artifact_serialization(self) -> None:
        artifact = make_run_artifact(self.plan, "S00_baseline", "exact"); self.assertEqual(artifact["executed_strategy"], "exact"); self.assertEqual(artifact["steps"][0]["executed_selected_matching_columns"], [0, 1, 2, 3])

    def test_greedy_artifact_serialization(self) -> None:
        artifact = make_run_artifact(self.plan, "S01", "greedy_sequential"); self.assertEqual(artifact["run_order_position"], 1); self.assertTrue(artifact["initial_fingerprint_match"])

    def test_no_legacy_exact_utility_mislabeling(self) -> None:
        text = json.dumps(make_run_artifact(self.plan, "S00_baseline", "greedy_sequential")); self.assertNotIn("cumulative_exact_matching_utility", text)

    def test_counterfactual_columns_not_labeled_executed(self) -> None:
        step = make_run_artifact(self.plan, "S00_baseline", "exact")["steps"][0]; self.assertIn("counterfactual_greedy_selected_matching_columns", step); self.assertNotIn("decoded_counterfactual_external_actions", step)

    def test_pair_accepts_matching_fingerprints(self) -> None:
        exact, greedy = make_pair(self.plan); self.assertTrue(compare(self.plan, exact, greedy)["pair_valid"])

    def test_pair_rejects_expected_fingerprint_mismatch(self) -> None:
        exact, greedy = make_pair(self.plan); exact["observed_initial_decision_fingerprint"] = "0" * 64; self.assertFalse(compare(self.plan, exact, greedy)["pair_valid"])

    def test_pair_rejects_cross_run_fingerprint_mismatch(self) -> None:
        exact, greedy = make_pair(self.plan); greedy["observed_initial_decision_fingerprint"] = "1" * 64; self.assertFalse(compare(self.plan, exact, greedy)["pair_valid"])

    def test_pair_rejects_spawn_mismatch(self) -> None:
        exact, greedy = make_pair(self.plan); greedy["spawns"][0][0] += 1.0; self.assertFalse(compare(self.plan, exact, greedy)["pair_valid"])

    def test_pair_rejects_scenario_hash_mismatch(self) -> None:
        exact, greedy = make_pair(self.plan); greedy["scenario_sha256"] = "0" * 64; self.assertFalse(compare(self.plan, exact, greedy)["pair_valid"])

    def test_pair_rejects_code_hash_mismatch(self) -> None:
        exact, greedy = make_pair(self.plan); greedy["protected_code_sha256"] = {"x": "0" * 64}; self.assertFalse(compare(self.plan, exact, greedy)["pair_valid"])

    def test_pair_rejects_first_columns_mismatch(self) -> None:
        exact, greedy = make_pair(self.plan); greedy["steps"][0]["counterfactual_exact_selected_matching_columns"] = [3, 2, 1, 0]; self.assertFalse(compare(self.plan, exact, greedy)["pair_valid"])

    def test_pair_rejects_first_utility_mismatch(self) -> None:
        exact, greedy = make_pair(self.plan); greedy["steps"][0]["exact_assignment_utility"] += 0.1; self.assertFalse(compare(self.plan, exact, greedy)["pair_valid"])

    def test_zero_gap_with_different_assignment_is_accepted(self) -> None:
        exact, greedy = make_pair(self.plan)
        for artifact in (exact, greedy):
            artifact["steps"][0]["counterfactual_greedy_selected_matching_columns"] = [1, 0, 2, 3]
            artifact["steps"][0]["exact_greedy_assignment_difference_count"] = 2
        self.assertTrue(compare(self.plan, exact, greedy)["pair_valid"])


class EndpointAndStatisticsTests(unittest.TestCase):
    def test_restricted_auc_termination(self) -> None:
        self.assertAlmostEqual(M.restricted_coverage_auc_60([0.5, 0.75]), (1.25 + 58 * 0.75) / 60)

    def test_restricted_auc_runner_horizon(self) -> None:
        values = np.linspace(0.1, 0.9, 60); self.assertAlmostEqual(M.restricted_coverage_auc_60(values), float(values.mean()))

    def test_post_auto_reset_snapshot_not_used(self) -> None:
        artifact = make_run_artifact(make_plan(), "S00_baseline", "exact"); artifact["terminal_next_snapshot_was_post_auto_reset"] = True; self.assertAlmostEqual(M.compute_episode_endpoints(artifact)["restricted_coverage_auc_60"], 0.96)

    def test_restricted_decisions_to_95_reached(self) -> None:
        self.assertEqual(M.restricted_decisions_to_95([0.5, 0.95]), 2)

    def test_restricted_decisions_to_95_unreached(self) -> None:
        self.assertEqual(M.restricted_decisions_to_95([0.5, 0.94]), 61)

    def test_paired_difference_direction_higher(self) -> None:
        summary = M.summarize_paired_metric([2, 3], [1, 1], specification=M.MetricSpecification("x", "higher", "secondary"), resamples=100); self.assertEqual(summary["direction_adjusted_improvements"], [1.0, 2.0])

    def test_paired_difference_direction_lower(self) -> None:
        summary = M.summarize_paired_metric([1, 2], [2, 4], specification=M.MetricSpecification("x", "lower", "secondary"), resamples=100); self.assertEqual(summary["direction_adjusted_improvements"], [1.0, 2.0])

    def test_bootstrap_repeatability(self) -> None:
        a = M.deterministic_bootstrap_mean_interval([1, -1, 2], resamples=500); b = M.deterministic_bootstrap_mean_interval([1, -1, 2], resamples=500); self.assertEqual(a, b)

    def test_bootstrap_resamples_paired_differences(self) -> None:
        differences = np.asarray([9.0, -9.0]); rng = np.random.default_rng(7); indices = rng.integers(0, 2, size=(100, 2)); expected = tuple(float(v) for v in np.quantile(differences[indices].mean(axis=1), (0.025, 0.975), method="linear")); self.assertEqual(M.deterministic_bootstrap_mean_interval(differences, seed=7, resamples=100), expected)

    def test_known_zero_bootstrap_fixture(self) -> None:
        self.assertEqual(M.deterministic_bootstrap_mean_interval([0, 0, 0]), (0.0, 0.0))

    def test_cohens_dz_fixture(self) -> None:
        self.assertAlmostEqual(M.cohens_dz([1, 2, 3]), 2.0)

    def test_zero_variance_cohens_dz_is_null(self) -> None:
        self.assertIsNone(M.cohens_dz([1, 1, 1]))

    def test_rank_biserial_fixture(self) -> None:
        self.assertAlmostEqual(M.paired_rank_biserial([1, 2, -3]), 0.0)

    def test_all_zero_rank_biserial(self) -> None:
        self.assertEqual(M.paired_rank_biserial([0, 0]), 0.0)

    def test_favorable_tie_unfavorable_counts(self) -> None:
        summary = M.summarize_paired_metric([2, 1, 0], [1, 1, 1], specification=M.MetricSpecification("x", "higher", "secondary"), resamples=100); self.assertEqual((summary["exact_favorable_scenario_count"], summary["tie_scenario_count"], summary["greedy_favorable_scenario_count"]), (1, 1, 1))

    def test_binary_success_pair_table(self) -> None:
        summary = M.summarize_binary_success([True, True, False, False], [True, False, True, False]); self.assertEqual((summary["both_success"], summary["exact_only_success"], summary["greedy_only_success"], summary["neither_success"]), (1, 1, 1, 1))


class AggregateTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plan = make_plan(); self.comparisons = make_comparisons(self.plan)

    def build(self, comparisons=None):
        return M.build_aggregate_result(self.plan, comparisons if comparisons is not None else self.comparisons, evaluation_plan_sha256=_hash("plan"), artifact_manifest={})

    def test_primary_includes_all_sixteen(self) -> None:
        aggregate = self.build(); self.assertEqual(aggregate["primary_analysis_n16"]["scenario_count"], 16)

    def test_sensitivity_excludes_s00(self) -> None:
        aggregate = self.build(); ids = aggregate["generated_only_sensitivity_n15"]["scenario_ids"]; self.assertEqual(len(ids), 15); self.assertNotIn("S00_baseline", ids)

    def test_process_order_counts_are_eight_eight(self) -> None:
        aggregate = self.build(); groups = aggregate["run_order_descriptive_summary"]; self.assertEqual(groups["exact_first"]["scenario_count"], 8); self.assertEqual(groups["greedy_first"]["scenario_count"], 8)

    def test_missing_scenario_prevents_complete_aggregate(self) -> None:
        incomplete = dict(self.comparisons); incomplete.pop("S15"); aggregate = self.build(incomplete); self.assertEqual(aggregate["status"], "PARTIAL"); self.assertIsNone(aggregate["primary_analysis_n16"])

    def test_invalid_pair_prevents_complete_aggregate(self) -> None:
        invalid = copy.deepcopy(self.comparisons); invalid["S03"]["pair_valid"] = False; aggregate = self.build(invalid); self.assertEqual(aggregate["status"], "PARTIAL")

    def test_stratum_descriptions_are_noninferential(self) -> None:
        aggregate = self.build(); self.assertFalse(aggregate["stratum_descriptive_summaries"]["compact"]["inferential_interval_computed"])

    def test_interval_limitation_text_present(self) -> None:
        self.assertEqual(self.build()["interval_interpretation"], M.INTERVAL_INTERPRETATION)

    def test_latency_limitation_text_present(self) -> None:
        self.assertIn("exact is evaluated before greedy", self.build()["latency_interpretation"])

    def test_no_pvalue_winner_or_composite_fields(self) -> None:
        keys = set()
        def visit(value):
            if isinstance(value, dict):
                keys.update(value); [visit(item) for item in value.values()]
            elif isinstance(value, list): [visit(item) for item in value]
        visit(self.build()); joined = " ".join(keys).lower(); self.assertNotIn("p_value", joined); self.assertNotIn("pvalue", joined); self.assertNotIn("winner", joined); self.assertNotIn("composite", joined)


class ArtifactAndStaticTests(unittest.TestCase):
    def test_strict_json_rejects_nonfinite(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"; path.write_text('{"x": NaN}', encoding="utf-8")
            with self.assertRaises(M.SpawnSuiteEvaluationArtifactError): M.strict_load_json(path)

    def test_atomic_write_leaves_no_temporary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "result.json"; M.atomic_write_json(path, {"x": 1}); self.assertTrue(path.is_file()); self.assertFalse(path.with_name("result.json.tmp").exists())

    def test_no_tensor_or_vendor_object_persisted(self) -> None:
        artifact = make_run_artifact(make_plan(), "S00_baseline", "exact"); json.dumps(artifact, allow_nan=False); self.assertNotIn("tensor(", json.dumps(artifact).lower())

    def test_pure_module_imports_no_vendor_runtime(self) -> None:
        tree = ast.parse(MODULE_PATH.read_text(encoding="utf-8")); imports = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}; imports |= {node.module or "" for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}; joined = " ".join(imports); self.assertNotIn("marl_explore", joined); self.assertNotIn("runtime_session", joined); self.assertNotIn("torch", joined); self.assertNotIn("scipy", joined)

    def test_project_code_contains_no_subprocess_execution(self) -> None:
        for path in (MODULE_PATH,) + TOOLS:
            tree = ast.parse(path.read_text(encoding="utf-8")); imports = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}; self.assertNotIn("subprocess", imports)

    def test_pure_comparator_aggregator_have_no_vendor_import(self) -> None:
        for path in TOOLS[2:]:
            text = path.read_text(encoding="utf-8"); self.assertNotIn("marl_explore", text); self.assertNotIn("runtime_session", text)

    def test_no_prohibited_research_components_added(self) -> None:
        module_text = MODULE_PATH.read_text(encoding="utf-8").lower(); self.assertNotIn("import torch", module_text); self.assertNotIn("optimizer", module_text); self.assertNotIn("training loop", module_text); self.assertNotIn("rrt replacement", module_text)


if __name__ == "__main__":
    unittest.main()
