"""Synthetic standard-library tests for TASK-013 qualification artifacts."""

from __future__ import annotations

import ast
import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "isaac_marl" / "isaac_marl" / "evaluation" / "paired_qualification.py"
RUN_TOOL = ROOT / "isaac_marl" / "tools" / "run_assignment_strategy_qualification.py"
COMPARE_TOOL = ROOT / "isaac_marl" / "tools" / "compare_assignment_strategy_pair.py"
SPEC = importlib.util.spec_from_file_location("task013_test_module", SOURCE)
assert SPEC is not None and SPEC.loader is not None
Q = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = Q
SPEC.loader.exec_module(Q)


def _legacy_step(columns: tuple[int, ...]) -> SimpleNamespace:
    return SimpleNamespace(
        step_index=0, consumed_decision_id=0, next_decision_id=1,
        selected_matching_columns=columns,
        decoded_external_actions=columns, decoded_idle_mask=(False, False),
        real_selection_count=2, idle_selection_count=0, all_idle=False,
        valid_candidate_edge_count=4, candidate_slot_count=2,
        robots_with_valid_candidate=2, idle_with_valid_candidate_count=0,
        valid_candidate_utility_minimum=1.0, valid_candidate_utility_maximum=2.0,
        valid_candidate_utility_mean=1.5, matching_total_utility=3.0,
        independent_unconstrained_utility=4.0, exclusivity_cost=1.0,
        candidate_idle_tie_count=0, multiple_best_candidate_tie_count=0,
        selected_on_tie_count=0, independent_duplicate_robot_excess=1,
        independent_duplicate_exists=True, matching_differs_from_independent=True,
        reward_per_robot=(1.0, 2.0), team_reward=3.0, coverage=0.9,
        delta_area=5.0, distance_per_robot=(2.0, 3.0), team_distance=5.0,
        collision_mask=(False, True), collision_robot_event_count=1,
        frontiers_exist=True, terminated=True, truncated=False, auto_reset=True,
        scoring_latency_seconds=0.01, assembly_latency_seconds=0.02,
        solver_latency_seconds=0.03, decode_latency_seconds=0.01,
        external_step_latency_seconds=0.10, total_decision_latency_seconds=0.20,
    )


def _legacy_summary() -> SimpleNamespace:
    return SimpleNamespace(
        decisions_executed=1, end_reason="terminated", episode_success=True,
        episode_truncated=False, final_transition_coverage=0.9,
        maximum_transition_coverage=0.9, first_decision_reaching_0_80=0,
        first_decision_reaching_0_90=0, first_decision_reaching_0_95=None,
        total_delta_area=5.0, cumulative_team_return=3.0,
        per_robot_return=(1.0, 2.0), total_distance=5.0,
        per_robot_distance=(2.0, 3.0), collision_robot_events=1,
        collision_rounds=1, real_selections=2, idle_selections=0,
        idle_fraction=0.0, all_idle_rounds=0, idle_with_valid_candidate_count=0,
        mean_valid_edge_count=4.0, mean_candidate_slot_count=2.0,
        candidate_idle_tie_robot_decisions=0,
        multiple_best_candidate_tie_robot_decisions=0,
        selected_on_tie_robot_decisions=0,
        independent_duplicate_pressure_rounds=1,
        independent_duplicate_robot_excess=1,
        cumulative_exact_matching_utility=999.0,
        cumulative_exclusivity_cost=1.0, wall_clock_open_seconds=0.1,
        wall_clock_decision_seconds=0.2, wall_clock_close_seconds=0.1,
        wall_clock_total_seconds=0.4, simulated_time_available=False,
        trajectory_fingerprint="a" * 64,
    )


def _result(strategy: str, *, gap: float = 1.0, differ: int = 2) -> SimpleNamespace:
    exact_columns = (1, 0)
    greedy_columns = (0, 1)
    executed = exact_columns if strategy == "exact" else greedy_columns
    step = SimpleNamespace(
        legacy_step=_legacy_step(executed), executed_strategy=strategy,
        greedy_robot_order=(0, 1), exact_selected_matching_columns=exact_columns,
        greedy_selected_matching_columns=greedy_columns, exact_total_utility=4.0,
        greedy_total_utility=4.0-gap, exact_minus_greedy_utility=gap,
        exact_greedy_assignment_difference_count=differ,
        exact_greedy_assignments_differ=differ > 0,
        exact_greedy_utilities_tied=gap == 0.0,
        exact_solver_latency_seconds=0.03, greedy_solver_latency_seconds=0.01,
    )
    summary = SimpleNamespace(
        legacy_summary=_legacy_summary(), executed_strategy=strategy,
        greedy_robot_order=(0, 1), initial_decision_fingerprint="f" * 64,
        cumulative_executed_assignment_utility=4.0 if strategy == "exact" else 4.0-gap,
        cumulative_exact_assignment_utility=4.0,
        cumulative_greedy_assignment_utility=4.0-gap,
        cumulative_exact_minus_greedy_utility=gap,
        exact_greedy_disagreement_rounds=int(differ > 0),
        exact_greedy_robot_decision_differences=differ,
    )
    return SimpleNamespace(
        steps=(step,), summary=summary,
        module_origins=(("marl_explore.env", "vendor/env.py"),),
        source_observation_device="cpu",
        terminal_next_snapshot_was_post_auto_reset=True,
        rng_states_restored=True,
    )


def _config(strategy: str) -> object:
    position = 1 if strategy == "exact" else 2
    return Q.StrategyRunQualificationConfig(
        pair_id="EXP-002_20260720-071500Z", pair_token="20260720-071500Z",
        experiment_id="EXP-002", strategy=strategy, run_order_position=position,
        fixed_protocol={
            "map_pgm":"environment/map.pgm", "map_yaml":"environment/map.yaml",
            "map_pgm_sha256":"1"*64, "map_yaml_sha256":"2"*64,
            "spawns":[[8.0,0.0],[8.0,2.7]], "seed":2026072010,
            "maximum_decisions":60, "num_envs":1,
            "expected_robot_count":2, "expected_candidate_count":2,
            "cell":0.1, "device":"cpu", "device_type":"cpu",
        },
        result_path=f"results/EXP-002_20260720-071500Z/{strategy}/rollout.json",
    )


def _artifact(strategy: str, *, gap: float = 1.0, differ: int = 2) -> dict[str, object]:
    return Q.serialize_strategy_run(
        _result(strategy, gap=gap, differ=differ), config=_config(strategy),
        heuristic={"information_gain_weight":3.0,"path_cost_weight":1.0,"idle_utility":0.0},
        runtime={"selected_device":"cpu","execution_counts":{"external_steps":1}},
        vendor_provenance={"snapshot_sha256":"v"*64,"file_count":207,"total_bytes":1},
        protected_code_sha256={"exact_matching.py":"e"*64},
        cleanup={"sandbox_removed":True,"vendor_modules_after_close":[]},
    )


def _compare(exact: dict[str, object], greedy: dict[str, object]) -> dict[str, object]:
    return Q.build_pair_comparison(
        exact, greedy, exact_artifact_path="pair/exact/rollout.json",
        greedy_artifact_path="pair/greedy_sequential/rollout.json",
        exact_artifact_sha256="a"*64, greedy_artifact_sha256="b"*64,
    )


class SerializationTests(unittest.TestCase):
    def test_exact_strategy_serialization(self):
        self.assertEqual(_artifact("exact")["executed_strategy"], "exact")

    def test_greedy_strategy_serialization(self):
        self.assertEqual(_artifact("greedy_sequential")["executed_strategy"], "greedy_sequential")

    def test_all_required_top_level_sections(self):
        artifact = _artifact("exact")
        required = {"schema_version","task_id","experiment_id","pair_token","executed_strategy","run_order_position","protocol","heuristic","greedy_robot_order","runtime","vendor_provenance","protected_code_sha256","module_origins","initial_decision_fingerprint","steps","realized_episode_summary","paired_assignment_summary","cleanup","limitations"}
        self.assertTrue(required.issubset(artifact))

    def test_no_tensor_or_vendor_object(self):
        json.dumps(_artifact("exact"), allow_nan=False)

    def test_strict_json(self):
        self.assertIn('"executed_strategy"', json.dumps(_artifact("exact"), allow_nan=False))

    def test_non_finite_rejected(self):
        result = _result("exact")
        result.summary.legacy_summary.final_transition_coverage = float("nan")
        with self.assertRaises(Q.PairedQualificationArtifactError):
            Q.serialize_strategy_run(result, config=_config("exact"), heuristic={}, runtime={}, vendor_provenance={}, protected_code_sha256={}, cleanup={})

    def test_legacy_cumulative_field_absent(self):
        text = json.dumps(_artifact("greedy_sequential"))
        self.assertNotIn("cumulative_exact_matching_utility", text)
        self.assertNotIn("999.0", text)

    def test_four_canonical_cumulative_fields_present(self):
        summary = _artifact("greedy_sequential")["paired_assignment_summary"]
        for field in ("cumulative_executed_assignment_utility","cumulative_exact_assignment_utility","cumulative_greedy_assignment_utility","cumulative_exact_minus_greedy_utility"):
            self.assertIn(field, summary)

    def test_exact_executed_columns(self):
        step = _artifact("exact")["steps"][0]
        self.assertEqual(step["executed_selected_matching_columns"], [1,0])
        self.assertEqual(step["decoded_executed_external_actions"], [1,0])

    def test_greedy_executed_columns(self):
        step = _artifact("greedy_sequential")["steps"][0]
        self.assertEqual(step["executed_selected_matching_columns"], [0,1])
        self.assertEqual(step["decoded_executed_external_actions"], [0,1])

    def test_counterfactual_columns_explicitly_labeled(self):
        step = _artifact("exact")["steps"][0]
        self.assertIn("counterfactual_exact_selected_matching_columns", step)
        self.assertIn("counterfactual_greedy_selected_matching_columns", step)

    def test_executed_mismatch_rejected(self):
        result = _result("exact")
        result.steps[0].legacy_step.selected_matching_columns = (0,1)
        with self.assertRaises(Q.PairedQualificationArtifactError):
            Q.serialize_strategy_run(result, config=_config("exact"), heuristic={}, runtime={}, vendor_provenance={}, protected_code_sha256={}, cleanup={})

    def test_separate_result_paths(self):
        self.assertNotEqual(_config("exact").result_path, _config("greedy_sequential").result_path)

    def test_atomic_write_has_no_temporary(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"rollout.json"
            Q.atomic_write_json(path, _artifact("exact"))
            self.assertTrue(path.is_file())
            self.assertFalse((Path(directory)/"rollout.json.tmp").exists())

    def test_atomic_write_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"rollout.json"
            Q.atomic_write_json(path, _artifact("exact"))
            with self.assertRaises(Q.PairedQualificationArtifactError):
                Q.atomic_write_json(path, _artifact("exact"))

    def test_exact_run_position_validation(self):
        data = _config("exact").__dict__.copy(); data["run_order_position"] = 2
        with self.assertRaises(Q.PairedQualificationConfigError): Q.StrategyRunQualificationConfig(**data)

    def test_greedy_run_position_validation(self):
        data = _config("greedy_sequential").__dict__.copy(); data["run_order_position"] = 1
        with self.assertRaises(Q.PairedQualificationConfigError): Q.StrategyRunQualificationConfig(**data)


class ComparatorTests(unittest.TestCase):
    def setUp(self):
        self.exact = _artifact("exact")
        self.greedy = _artifact("greedy_sequential")

    def test_accepts_identical_pair_state(self): self.assertTrue(_compare(self.exact,self.greedy)["pair_valid"])
    def test_rejects_fingerprint_mismatch(self):
        self.greedy["initial_decision_fingerprint"]="0"*64; self.assertFalse(_compare(self.exact,self.greedy)["pair_valid"])
    def test_rejects_seed_mismatch(self):
        self.greedy["protocol"]["seed"]+=1; self.assertFalse(_compare(self.exact,self.greedy)["pair_valid"])
    def test_rejects_map_mismatch(self):
        self.greedy["protocol"]["map_pgm"]="other"; self.assertFalse(_compare(self.exact,self.greedy)["pair_valid"])
    def test_rejects_spawn_mismatch(self):
        self.greedy["protocol"]["spawns"][0][0]=9.0; self.assertFalse(_compare(self.exact,self.greedy)["pair_valid"])
    def test_rejects_code_hash_mismatch(self):
        self.greedy["protected_code_sha256"]["exact_matching.py"]="x"*64; self.assertFalse(_compare(self.exact,self.greedy)["pair_valid"])
    def test_rejects_first_exact_columns_mismatch(self):
        self.greedy["steps"][0]["counterfactual_exact_selected_matching_columns"]=[0,1]; self.assertFalse(_compare(self.exact,self.greedy)["pair_valid"])
    def test_rejects_first_greedy_columns_mismatch(self):
        self.greedy["steps"][0]["counterfactual_greedy_selected_matching_columns"]=[1,0]; self.assertFalse(_compare(self.exact,self.greedy)["pair_valid"])
    def test_rejects_first_utility_mismatch(self):
        self.greedy["steps"][0]["exact_assignment_utility"]+=0.1; self.assertFalse(_compare(self.exact,self.greedy)["pair_valid"])
    def test_zero_gap_different_assignments_accepted(self):
        self.exact=_artifact("exact",gap=0.0,differ=2); self.greedy=_artifact("greedy_sequential",gap=0.0,differ=2)
        self.assertTrue(_compare(self.exact,self.greedy)["pair_valid"])
    def test_invalid_pair_has_no_realized_comparison(self):
        self.greedy["protocol"]["seed"]+=1; result=_compare(self.exact,self.greedy)
        self.assertFalse(result["outcome_comparison_performed"]); self.assertNotIn("realized_outcome_differences",result)
    def test_valid_realized_delta(self):
        self.greedy["realized_episode_summary"]["cumulative_team_return"]=1.5
        result=_compare(self.exact,self.greedy)
        self.assertEqual(result["realized_outcome_differences"]["cumulative_team_return"]["exact_minus_greedy"],1.5)
    def test_no_winner_or_significance_key(self):
        def keys(value):
            if isinstance(value,dict):
                return set(value).union(*(keys(v) for v in value.values()))
            if isinstance(value,list): return set().union(*(keys(v) for v in value),set())
            return set()
        observed=keys(_compare(self.exact,self.greedy)); self.assertNotIn("winner",observed); self.assertNotIn("significance",observed)
    def test_latency_limitations_present(self):
        self.assertTrue(any("exact is called before greedy" in text for text in _compare(self.exact,self.greedy)["runtime_interpretation"]))
    def test_counterfactual_limitations_present(self):
        self.assertIn("own executed trajectory", _compare(self.exact,self.greedy)["counterfactual_summary_by_run"]["interpretation"])


class StaticTests(unittest.TestCase):
    def test_no_subprocess(self):
        for path in (SOURCE,RUN_TOOL,COMPARE_TOOL): self.assertNotIn("subprocess",path.read_text(encoding="utf-8"))
    def test_no_direct_vendor_import(self):
        for path in (SOURCE,RUN_TOOL,COMPARE_TOOL):
            tree=ast.parse(path.read_text(encoding="utf-8")); names=[]
            for node in ast.walk(tree):
                if isinstance(node,ast.Import): names += [a.name for a in node.names]
                elif isinstance(node,ast.ImportFrom): names.append(node.module or "")
            self.assertFalse(any(name=="marl_explore" or name.startswith("marl_explore.") for name in names))
    def test_no_training_or_model_import(self):
        for path in (SOURCE,RUN_TOOL,COMPARE_TOOL):
            tree=ast.parse(path.read_text(encoding="utf-8")); imports=[n.module or "" for n in ast.walk(tree) if isinstance(n,ast.ImportFrom)]
            self.assertFalse(any(any(word in name.lower() for word in ("trainer","optimizer","model","rrt")) for name in imports))
    def test_exp001_never_referenced_by_tools(self):
        self.assertNotIn("EXP-001",RUN_TOOL.read_text(encoding="utf-8")+COMPARE_TOOL.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
