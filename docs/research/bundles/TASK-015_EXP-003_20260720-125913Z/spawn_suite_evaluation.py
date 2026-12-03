"""Pure TASK-015 plan, serialization, pair, and paired-statistics logic.

This module deliberately has no vendor-runtime, PyTorch, Isaac, or subprocess
dependency.  Real episodes are supplied as completed project-owned result objects;
all comparison and aggregation consumes persisted JSON primitives only.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
from typing import Iterable, Mapping, Sequence

import numpy as np


TASK_ID = "TASK-015"
EXPERIMENT_ID = "EXP-003"
SUITE_ID = "POHANG-SPAWN-EVAL-V1"
EXPECTED_SUITE_FILE_SHA256 = "a58e3a4c943e060600e49045ef5b05e4184fb51ce101936f026f87b919794cee"
EXPECTED_SUITE_CANONICAL_SHA256 = "a50fd9918d8da0da72b167dffbf3d04cd669b5f9aa8c5e79efd55e6b90d47d24"
EXPECTED_TASK014_VALIDATION_SHA256 = "9b456f6c711819a5674a99f65eb48a98bb5f412591d94a250accff9c250b9def"
PLAN_SCHEMA_VERSION = "task015.spawn-suite-evaluation-plan.v1"
RUN_SCHEMA_VERSION = "task015.spawn-suite-strategy-run.v1"
COMPARISON_SCHEMA_VERSION = "task015.spawn-suite-pair-comparison.v1"
AGGREGATE_SCHEMA_VERSION = "task015.spawn-suite-aggregate.v1"
SUITE_TOKEN_PATTERN = re.compile(r"^\d{8}-\d{6}Z$")
SCENARIO_IDS = ("S00_baseline",) + tuple(f"S{i:02d}" for i in range(1, 16))
EXACT_FIRST_SCENARIOS = frozenset(
    ("S00_baseline", "S02", "S04", "S06", "S08", "S10", "S12", "S14")
)
GREEDY_FIRST_SCENARIOS = frozenset(set(SCENARIO_IDS) - EXACT_FIRST_SCENARIOS)
STRATEGIES = ("exact", "greedy_sequential")
GREEDY_ORDER = (0, 1, 2, 3)
FIXED_SEED = 2026072010
MAXIMUM_DECISIONS = 60
BOOTSTRAP_SEED = 2026072015
BOOTSTRAP_RESAMPLES = 20000
INTERVAL_LEVEL = 0.95
FLOAT32_TOLERANCE = 1e-5
INTERVAL_INTERPRETATION = (
    "Descriptive paired scenario-resampling interval conditional on the deterministic "
    "POHANG-SPAWN-EVAL-V1 suite; not a population-generalization confidence interval."
)
LATENCY_INTERPRETATION = (
    "Both solvers run on every decision and exact is evaluated before greedy inside the "
    "protected TASK-012 core. Process-order counterbalancing does not remove that "
    "intra-decision ordering, so solver and episode latency are descriptive only."
)


class SpawnSuiteEvaluationError(Exception):
    """Base class for public TASK-015 failures."""


class SpawnSuiteEvaluationConfigError(SpawnSuiteEvaluationError):
    """Raised when the immutable plan or fixed protocol is invalid."""


class SpawnSuiteEvaluationArtifactError(SpawnSuiteEvaluationError):
    """Raised when a strict artifact cannot be read or written."""


class SpawnSuitePairMismatchError(SpawnSuiteEvaluationError):
    """Raised when a caller requires a valid pair but pair gates fail."""


class SpawnSuiteStatisticsError(SpawnSuiteEvaluationError):
    """Raised when paired statistics inputs violate their contract."""


@dataclass(frozen=True)
class MetricSpecification:
    """One predeclared numeric endpoint and its favorable direction."""

    name: str
    direction: str
    classification: str

    def __post_init__(self) -> None:
        if not self.name:
            raise SpawnSuiteEvaluationConfigError("metric name must be non-empty")
        if self.direction not in ("higher", "lower"):
            raise SpawnSuiteEvaluationConfigError(
                f"metric {self.name} direction must be higher or lower"
            )
        if self.classification not in ("primary", "secondary", "descriptive"):
            raise SpawnSuiteEvaluationConfigError(
                f"metric {self.name} classification is invalid"
            )


@dataclass(frozen=True)
class EvaluationPlan:
    """Validated immutable binding for the predeclared suite plan."""

    suite_token: str
    result_root: str
    scenario_ids: tuple[str, ...]
    primary_analysis: tuple[str, ...]
    sensitivity_analysis: tuple[str, ...]
    bootstrap_seed: int
    bootstrap_resamples: int
    interval_level: float


@dataclass(frozen=True)
class ScenarioRunMetadata:
    """Immutable metadata for one configured strategy episode."""

    suite_token: str
    scenario_id: str
    scenario_sha256: str
    spawns: tuple[tuple[float, float], ...]
    expected_initial_decision_fingerprint: str
    strategy: str
    run_order_position: int
    result_path: str

    def __post_init__(self) -> None:
        if not SUITE_TOKEN_PATTERN.fullmatch(self.suite_token):
            raise SpawnSuiteEvaluationConfigError("suite token must be YYYYMMDD-HHMMSSZ")
        if self.scenario_id not in SCENARIO_IDS:
            raise SpawnSuiteEvaluationConfigError("unknown scenario ID")
        if not re.fullmatch(r"[0-9a-f]{64}", self.scenario_sha256):
            raise SpawnSuiteEvaluationConfigError("scenario SHA-256 is invalid")
        if len(self.spawns) != 4 or any(len(point) != 2 for point in self.spawns):
            raise SpawnSuiteEvaluationConfigError("scenario spawns must have shape (4,2)")
        if not re.fullmatch(
            r"[0-9a-f]{64}", self.expected_initial_decision_fingerprint
        ):
            raise SpawnSuiteEvaluationConfigError("expected initial fingerprint is invalid")
        if self.strategy not in STRATEGIES:
            raise SpawnSuiteEvaluationConfigError("invalid strategy")
        expected = strategy_position(self.scenario_id, self.strategy)
        if self.run_order_position != expected:
            raise SpawnSuiteEvaluationConfigError(
                f"{self.scenario_id} {self.strategy} requires run-order position {expected}"
            )
        suffix = f"/scenarios/{self.scenario_id}/{self.strategy}/rollout.json"
        if not self.result_path.endswith(suffix):
            raise SpawnSuiteEvaluationConfigError(
                f"result path must end with {suffix}"
            )


@dataclass(frozen=True)
class ScenarioPairComparison:
    """Validated summary binding for one persisted exact/greedy pair."""

    scenario_id: str
    scenario_sha256: str
    pair_valid: bool
    mismatch_count: int
    exact_initial_fingerprint: str
    greedy_initial_fingerprint: str


@dataclass(frozen=True)
class PairedStatisticalSummary:
    """One numeric paired summary over a fixed scenario set."""

    metric: str
    direction: str
    count: int
    mean_difference: float
    bootstrap_interval: tuple[float, float]
    cohens_dz: float | None
    rank_biserial: float


@dataclass(frozen=True)
class AggregateResult:
    """Top-level aggregate validity binding."""

    status: str
    scenario_count: int
    pair_valid_count: int
    all_pairs_valid: bool


PRIMARY_METRIC = MetricSpecification(
    "restricted_coverage_auc_60", "higher", "primary"
)
SECONDARY_METRICS = (
    MetricSpecification("final_transition_coverage", "higher", "secondary"),
    MetricSpecification("maximum_transition_coverage", "higher", "secondary"),
    MetricSpecification("total_delta_area", "higher", "secondary"),
    MetricSpecification("cumulative_team_return", "higher", "secondary"),
    MetricSpecification("episode_success", "higher", "secondary"),
    MetricSpecification("restricted_decisions_to_95", "lower", "secondary"),
    MetricSpecification("total_distance", "lower", "secondary"),
    MetricSpecification("collision_robot_events", "lower", "secondary"),
    MetricSpecification("collision_rounds", "lower", "secondary"),
    MetricSpecification("decisions_executed", "lower", "secondary"),
)
DESCRIPTIVE_METRICS = (
    MetricSpecification("real_selections", "higher", "descriptive"),
    MetricSpecification("idle_selections", "lower", "descriptive"),
    MetricSpecification("idle_fraction", "lower", "descriptive"),
    MetricSpecification("all_idle_rounds", "lower", "descriptive"),
    MetricSpecification(
        "cumulative_exact_minus_greedy_assignment_utility", "higher", "descriptive"
    ),
    MetricSpecification("assignment_disagreement_rounds", "lower", "descriptive"),
    MetricSpecification(
        "robot_decision_assignment_differences", "lower", "descriptive"
    ),
    MetricSpecification("exact_solver_latency_seconds_total", "lower", "descriptive"),
    MetricSpecification("greedy_solver_latency_seconds_total", "lower", "descriptive"),
)
INFERENTIAL_METRICS = (PRIMARY_METRIC,) + SECONDARY_METRICS
ALL_METRICS = INFERENTIAL_METRICS + DESCRIPTIVE_METRICS


def _plain(value: object) -> object:
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise SpawnSuiteEvaluationArtifactError("artifact contains NaN or infinity")
        return value
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        result = float(value)
        if not math.isfinite(result):
            raise SpawnSuiteEvaluationArtifactError("artifact contains NaN or infinity")
        return result
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    raise SpawnSuiteEvaluationArtifactError(
        f"unsupported artifact value {type(value).__name__}"
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def strict_load_json(path: Path) -> dict[str, object]:
    def reject(value: str) -> object:
        raise SpawnSuiteEvaluationArtifactError(
            f"non-finite JSON constant {value} in {path}"
        )

    try:
        result = json.loads(Path(path).read_text(encoding="utf-8"), parse_constant=reject)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SpawnSuiteEvaluationArtifactError(f"could not load strict JSON {path}") from exc
    if not isinstance(result, dict):
        raise SpawnSuiteEvaluationArtifactError(f"JSON root must be an object: {path}")
    return result


def atomic_write_json(path: Path, payload: Mapping[str, object]) -> None:
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise SpawnSuiteEvaluationArtifactError(
            f"result and temporary paths must be absent: {path}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with temporary.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(_plain(payload), stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()


def strategy_order(scenario_id: str) -> tuple[str, str]:
    if scenario_id not in SCENARIO_IDS:
        raise SpawnSuiteEvaluationConfigError(f"unknown scenario ID {scenario_id!r}")
    if scenario_id in EXACT_FIRST_SCENARIOS:
        return ("exact", "greedy_sequential")
    return ("greedy_sequential", "exact")


def strategy_position(scenario_id: str, strategy: str) -> int:
    if strategy not in STRATEGIES:
        raise SpawnSuiteEvaluationConfigError(f"unknown strategy {strategy!r}")
    return strategy_order(scenario_id).index(strategy) + 1


def _metric_artifacts() -> tuple[dict[str, object], list[dict[str, object]]]:
    primary = {
        "name": PRIMARY_METRIC.name,
        "direction": PRIMARY_METRIC.direction,
        "formula": "(sum(c_1..c_T) + (60 - T) * c_T) / 60",
        "transition_count_contract": "1 <= T <= 60",
        "terminal_carry_forward": True,
        "post_auto_reset_snapshot_used": False,
        "interpretation": "Restricted decision-index coverage mean through decision 60; not simulated-time AUC.",
    }
    secondary = [
        {
            "name": item.name,
            "direction": item.direction,
            "classification": item.classification,
        }
        for item in SECONDARY_METRICS
    ]
    return primary, secondary


def build_evaluation_plan(
    suite: Mapping[str, object],
    validation: Mapping[str, object],
    task014_captures: Mapping[str, Mapping[str, object]],
    *,
    suite_token: str,
    suite_path: str,
    suite_file_sha256: str,
    validation_path: str,
    validation_sha256: str,
    vendor_snapshot_sha256: str,
    protected_code_sha256: Mapping[str, str],
    result_root: str,
) -> dict[str, object]:
    """Build the complete immutable plan before any real TASK-015 episode."""

    if not SUITE_TOKEN_PATTERN.fullmatch(suite_token):
        raise SpawnSuiteEvaluationConfigError("suite token must use YYYYMMDD-HHMMSSZ")
    if suite.get("suite_id") != SUITE_ID or suite.get("scenario_count") != 16:
        raise SpawnSuiteEvaluationConfigError("protected suite identity/count mismatch")
    if suite.get("classification") != "held_out_evaluation":
        raise SpawnSuiteEvaluationConfigError("suite must be held_out_evaluation")
    if suite_file_sha256 != EXPECTED_SUITE_FILE_SHA256:
        raise SpawnSuiteEvaluationConfigError("protected suite file SHA-256 mismatch")
    if validation_sha256 != EXPECTED_TASK014_VALIDATION_SHA256:
        raise SpawnSuiteEvaluationConfigError("TASK-014 validation SHA-256 mismatch")
    if suite.get("suite_sha256") != EXPECTED_SUITE_CANONICAL_SHA256:
        raise SpawnSuiteEvaluationConfigError("canonical suite SHA-256 mismatch")
    if not validation.get("validation_passed") or validation.get("failures"):
        raise SpawnSuiteEvaluationConfigError("TASK-014 validation did not pass")
    scenarios = suite.get("scenarios")
    if not isinstance(scenarios, list) or [item.get("scenario_id") for item in scenarios] != list(SCENARIO_IDS):
        raise SpawnSuiteEvaluationConfigError("suite scenario IDs/order mismatch")
    if set(task014_captures) != set(SCENARIO_IDS):
        raise SpawnSuiteEvaluationConfigError("TASK-014 primary capture set mismatch")
    scenario_records: list[dict[str, object]] = []
    for source in scenarios:
        scenario_id = str(source["scenario_id"])
        capture = task014_captures[scenario_id]
        if capture.get("scenario_sha256") != source.get("scenario_sha256"):
            raise SpawnSuiteEvaluationConfigError(
                f"{scenario_id} TASK-014 capture scenario hash mismatch"
            )
        expected = capture.get("initial_decision_fingerprint")
        fields = capture.get("field_fingerprints")
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise SpawnSuiteEvaluationConfigError(
                f"{scenario_id} expected initial fingerprint is invalid"
            )
        if not isinstance(fields, Mapping) or len(fields) != 8:
            raise SpawnSuiteEvaluationConfigError(
                f"{scenario_id} must supply eight TASK-014 field fingerprints"
            )
        order = strategy_order(scenario_id)
        scenario_records.append(
            {
                "scenario_id": scenario_id,
                "scenario_sha256": source["scenario_sha256"],
                "stratum": source["stratum"],
                "split": source["split"],
                "spawns": source["spawns"],
                "expected_initial_decision_fingerprint": expected,
                "expected_field_fingerprints": dict(fields),
                "process_order": list(order),
                "run_order_positions": {order[0]: 1, order[1]: 2},
            }
        )
    primary, secondary = _metric_artifacts()
    plan = {
        "schema_version": PLAN_SCHEMA_VERSION,
        "task_id": TASK_ID,
        "experiment_id": EXPERIMENT_ID,
        "suite_token": suite_token,
        "suite_id": SUITE_ID,
        "result_root": result_root,
        "suite_provenance": {
            "path": suite_path,
            "file_sha256": suite_file_sha256,
            "canonical_sha256": suite["suite_sha256"],
            "classification": suite["classification"],
        },
        "task014_validation_provenance": {
            "path": validation_path,
            "sha256": validation_sha256,
            "validation_passed": True,
        },
        "vendor_snapshot_sha256": vendor_snapshot_sha256,
        "map": {
            "pgm": suite["map"]["pgm"],
            "yaml": suite["map"]["yaml"],
            "pgm_sha256": suite["map"]["pgm_sha256"],
            "yaml_sha256": suite["map"]["yaml_sha256"],
        },
        "protected_code_sha256": dict(protected_code_sha256),
        "fixed_protocol": {
            "num_envs": 1,
            "expected_robot_count": 4,
            "expected_candidate_count": 32,
            "cell": 0.10,
            "device": "cuda:0",
            "device_type": "cuda",
            "seed": FIXED_SEED,
            "maximum_decisions": MAXIMUM_DECISIONS,
            "information_gain_weight": 3.0,
            "path_cost_weight": 1.0,
            "idle_utility": 0.0,
            "greedy_robot_order": list(GREEDY_ORDER),
            "heading_policy": "all_zero",
        },
        "counterbalance": {
            "exact_first_scenarios": sorted(EXACT_FIRST_SCENARIOS, key=SCENARIO_IDS.index),
            "greedy_first_scenarios": sorted(GREEDY_FIRST_SCENARIOS, key=SCENARIO_IDS.index),
            "exact_first_count": 8,
            "greedy_first_count": 8,
            "classification": "fixed design-control schedule; not randomized",
        },
        "scenario_count": 16,
        "scenario_ids": list(SCENARIO_IDS),
        "scenarios": scenario_records,
        "primary_endpoint": primary,
        "secondary_endpoints": secondary,
        "descriptive_only_metrics": [
            {"name": item.name, "direction": item.direction}
            for item in DESCRIPTIVE_METRICS
        ],
        "bootstrap": {
            "seed": BOOTSTRAP_SEED,
            "resamples": BOOTSTRAP_RESAMPLES,
            "interval_level": INTERVAL_LEVEL,
            "resample_unit": "paired spawn scenario",
            "method": "deterministic percentile bootstrap of paired mean differences",
        },
        "primary_analysis_set": list(SCENARIO_IDS),
        "generated_only_sensitivity_set": list(SCENARIO_IDS[1:]),
        "interval_interpretation": INTERVAL_INTERPRETATION,
        "statistical_test_policy": (
            "No null-hypothesis tests, significance thresholds, or population claims are computed."
        ),
        "limitations": [
            "One fixed vendor map and a deterministic designed spawn suite.",
            "S00 uses the TASK-014 suite-persisted canonical LoCoBot order and does not reuse EXP-002.",
            "Initial fingerprints cover eight project-visible tensors, not hidden vendor state.",
            "Exact tied-optimum selection remains implementation-defined.",
            LATENCY_INTERPRETATION,
            "Process order is counterbalanced 8/8 as a design control, not randomized treatment assignment.",
            "No training, learned policy, universal superiority, or population-generalization claim is planned.",
        ],
        "immutable_after_creation": True,
    }
    validate_evaluation_plan(plan)
    json.dumps(_plain(plan), sort_keys=True, allow_nan=False)
    return _plain(plan)


def validate_evaluation_plan(plan: Mapping[str, object]) -> EvaluationPlan:
    if plan.get("schema_version") != PLAN_SCHEMA_VERSION:
        raise SpawnSuiteEvaluationConfigError("evaluation plan schema mismatch")
    if plan.get("task_id") != TASK_ID or plan.get("experiment_id") != EXPERIMENT_ID:
        raise SpawnSuiteEvaluationConfigError("evaluation plan task/experiment mismatch")
    token = plan.get("suite_token")
    if not isinstance(token, str) or not SUITE_TOKEN_PATTERN.fullmatch(token):
        raise SpawnSuiteEvaluationConfigError("evaluation plan suite token is invalid")
    if plan.get("suite_id") != SUITE_ID or plan.get("scenario_count") != 16:
        raise SpawnSuiteEvaluationConfigError("evaluation plan suite/count mismatch")
    if tuple(plan.get("scenario_ids", ())) != SCENARIO_IDS:
        raise SpawnSuiteEvaluationConfigError("evaluation plan scenario ID order mismatch")
    scenarios = plan.get("scenarios")
    if not isinstance(scenarios, list) or len(scenarios) != 16:
        raise SpawnSuiteEvaluationConfigError("evaluation plan scenario records mismatch")
    if [item.get("scenario_id") for item in scenarios] != list(SCENARIO_IDS):
        raise SpawnSuiteEvaluationConfigError("evaluation plan scenario records are out of order")
    hashes = [item.get("scenario_sha256") for item in scenarios]
    if len(set(hashes)) != 16 or not all(
        isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
        for value in hashes
    ):
        raise SpawnSuiteEvaluationConfigError("evaluation plan scenario hashes are invalid")
    exact_first = sum(item.get("process_order", [None])[0] == "exact" for item in scenarios)
    greedy_first = sum(
        item.get("process_order", [None])[0] == "greedy_sequential" for item in scenarios
    )
    if exact_first != 8 or greedy_first != 8:
        raise SpawnSuiteEvaluationConfigError("evaluation plan must be counterbalanced 8/8")
    for item in scenarios:
        scenario_id = str(item["scenario_id"])
        if tuple(item.get("process_order", ())) != strategy_order(scenario_id):
            raise SpawnSuiteEvaluationConfigError(
                f"{scenario_id} process order differs from the predeclared schedule"
            )
        positions = item.get("run_order_positions")
        if not isinstance(positions, Mapping) or any(
            positions.get(strategy) != strategy_position(scenario_id, strategy)
            for strategy in STRATEGIES
        ):
            raise SpawnSuiteEvaluationConfigError(
                f"{scenario_id} run-order positions are invalid"
            )
        if item.get("split") != "held_out_evaluation":
            raise SpawnSuiteEvaluationConfigError(f"{scenario_id} is not held out")
        if len(item.get("spawns", ())) != 4:
            raise SpawnSuiteEvaluationConfigError(f"{scenario_id} spawn shape is invalid")
        expected = item.get("expected_initial_decision_fingerprint")
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise SpawnSuiteEvaluationConfigError(
                f"{scenario_id} expected initial fingerprint is invalid"
            )
    protocol = plan.get("fixed_protocol")
    expected_protocol = {
        "num_envs": 1,
        "expected_robot_count": 4,
        "expected_candidate_count": 32,
        "cell": 0.10,
        "device": "cuda:0",
        "device_type": "cuda",
        "seed": FIXED_SEED,
        "maximum_decisions": MAXIMUM_DECISIONS,
        "information_gain_weight": 3.0,
        "path_cost_weight": 1.0,
        "idle_utility": 0.0,
        "greedy_robot_order": list(GREEDY_ORDER),
        "heading_policy": "all_zero",
    }
    if protocol != expected_protocol:
        raise SpawnSuiteEvaluationConfigError("fixed evaluation protocol mismatch")
    bootstrap = plan.get("bootstrap")
    if not isinstance(bootstrap, Mapping) or (
        bootstrap.get("seed") != BOOTSTRAP_SEED
        or bootstrap.get("resamples") != BOOTSTRAP_RESAMPLES
        or bootstrap.get("interval_level") != INTERVAL_LEVEL
    ):
        raise SpawnSuiteEvaluationConfigError("bootstrap protocol mismatch")
    primary = tuple(plan.get("primary_analysis_set", ()))
    sensitivity = tuple(plan.get("generated_only_sensitivity_set", ()))
    if primary != SCENARIO_IDS or sensitivity != SCENARIO_IDS[1:]:
        raise SpawnSuiteEvaluationConfigError("analysis sets mismatch")
    root = plan.get("result_root")
    if not isinstance(root, str) or not root.endswith(f"/{EXPERIMENT_ID}_{token}"):
        raise SpawnSuiteEvaluationConfigError("result root does not bind the suite token")
    return EvaluationPlan(
        suite_token=token,
        result_root=root,
        scenario_ids=SCENARIO_IDS,
        primary_analysis=primary,
        sensitivity_analysis=sensitivity,
        bootstrap_seed=BOOTSTRAP_SEED,
        bootstrap_resamples=BOOTSTRAP_RESAMPLES,
        interval_level=INTERVAL_LEVEL,
    )


def scenario_from_plan(plan: Mapping[str, object], scenario_id: str) -> Mapping[str, object]:
    validate_evaluation_plan(plan)
    for scenario in plan["scenarios"]:
        if scenario["scenario_id"] == scenario_id:
            return scenario
    raise SpawnSuiteEvaluationConfigError(f"scenario {scenario_id!r} is absent")


def _serialize_step(step: object, metadata: ScenarioRunMetadata) -> dict[str, object]:
    legacy = step.legacy_step
    if step.executed_strategy == "exact":
        expected_columns = step.exact_selected_matching_columns
    elif step.executed_strategy == "greedy_sequential":
        expected_columns = step.greedy_selected_matching_columns
    else:
        raise SpawnSuiteEvaluationArtifactError("unexpected executed strategy")
    if tuple(legacy.selected_matching_columns) != tuple(expected_columns):
        raise SpawnSuiteEvaluationArtifactError(
            "executed columns do not match the configured strategy"
        )
    return _plain(
        {
            "scenario_id": metadata.scenario_id,
            "scenario_sha256": metadata.scenario_sha256,
            "step_index": legacy.step_index,
            "consumed_decision_id": legacy.consumed_decision_id,
            "next_decision_id": legacy.next_decision_id,
            "executed_strategy": step.executed_strategy,
            "counterfactual_exact_selected_matching_columns": step.exact_selected_matching_columns,
            "counterfactual_greedy_selected_matching_columns": step.greedy_selected_matching_columns,
            "executed_selected_matching_columns": legacy.selected_matching_columns,
            "decoded_executed_external_actions": legacy.decoded_external_actions,
            "decoded_executed_idle_mask": legacy.decoded_idle_mask,
            "exact_assignment_utility": step.exact_total_utility,
            "greedy_assignment_utility": step.greedy_total_utility,
            "exact_minus_greedy_utility": step.exact_minus_greedy_utility,
            "exact_greedy_assignment_difference_count": step.exact_greedy_assignment_difference_count,
            "exact_greedy_assignments_differ": step.exact_greedy_assignments_differ,
            "exact_greedy_utilities_tied": step.exact_greedy_utilities_tied,
            "exact_solver_latency_seconds": step.exact_solver_latency_seconds,
            "greedy_solver_latency_seconds": step.greedy_solver_latency_seconds,
            "reward_per_robot": legacy.reward_per_robot,
            "team_reward": legacy.team_reward,
            "coverage": legacy.coverage,
            "delta_area": legacy.delta_area,
            "distance_per_robot": legacy.distance_per_robot,
            "team_distance": legacy.team_distance,
            "collision_mask": legacy.collision_mask,
            "collision_robot_event_count": legacy.collision_robot_event_count,
            "terminated": legacy.terminated,
            "truncated": legacy.truncated,
            "done": bool(legacy.terminated or legacy.truncated),
            "auto_reset": legacy.auto_reset,
            "candidate_valid_edge_count": legacy.valid_candidate_edge_count,
            "candidate_slot_count": legacy.candidate_slot_count,
            "real_selection_count": legacy.real_selection_count,
            "idle_selection_count": legacy.idle_selection_count,
            "all_idle": legacy.all_idle,
            "idle_with_valid_candidate_count": legacy.idle_with_valid_candidate_count,
            "candidate_idle_tie_count": legacy.candidate_idle_tie_count,
            "multiple_best_candidate_tie_count": legacy.multiple_best_candidate_tie_count,
            "selected_on_tie_count": legacy.selected_on_tie_count,
            "independent_duplicate_exists": legacy.independent_duplicate_exists,
            "independent_duplicate_robot_excess": legacy.independent_duplicate_robot_excess,
            "matching_differs_from_independent": legacy.matching_differs_from_independent,
            "wall_clock": {
                "scoring_seconds": legacy.scoring_latency_seconds,
                "assembly_seconds": legacy.assembly_latency_seconds,
                "executed_solver_seconds": legacy.solver_latency_seconds,
                "decode_seconds": legacy.decode_latency_seconds,
                "external_step_seconds": legacy.external_step_latency_seconds,
                "total_decision_seconds": legacy.total_decision_latency_seconds,
            },
        }
    )


def _realized_summary(summary: object) -> dict[str, object]:
    legacy = summary.legacy_summary
    # The legacy cumulative_exact_matching_utility field is intentionally not read:
    # for a greedy-executed run it contains executed-greedy compatibility data.
    return _plain(
        {
            "decisions_executed": legacy.decisions_executed,
            "end_reason": legacy.end_reason,
            "episode_success": legacy.episode_success,
            "episode_truncated": legacy.episode_truncated,
            "final_transition_coverage": legacy.final_transition_coverage,
            "maximum_transition_coverage": legacy.maximum_transition_coverage,
            "first_decision_reaching_0_80": legacy.first_decision_reaching_0_80,
            "first_decision_reaching_0_90": legacy.first_decision_reaching_0_90,
            "first_decision_reaching_0_95": legacy.first_decision_reaching_0_95,
            "total_delta_area": legacy.total_delta_area,
            "cumulative_team_return": legacy.cumulative_team_return,
            "per_robot_return": legacy.per_robot_return,
            "total_distance": legacy.total_distance,
            "per_robot_distance": legacy.per_robot_distance,
            "collision_robot_events": legacy.collision_robot_events,
            "collision_rounds": legacy.collision_rounds,
            "real_selections": legacy.real_selections,
            "idle_selections": legacy.idle_selections,
            "idle_fraction": legacy.idle_fraction,
            "all_idle_rounds": legacy.all_idle_rounds,
            "idle_with_valid_candidate_count": legacy.idle_with_valid_candidate_count,
            "candidate_idle_tie_robot_decisions": legacy.candidate_idle_tie_robot_decisions,
            "multiple_best_candidate_tie_robot_decisions": legacy.multiple_best_candidate_tie_robot_decisions,
            "selected_on_tie_robot_decisions": legacy.selected_on_tie_robot_decisions,
            "independent_duplicate_pressure_rounds": legacy.independent_duplicate_pressure_rounds,
            "independent_duplicate_robot_excess": legacy.independent_duplicate_robot_excess,
            "cumulative_exclusivity_cost": legacy.cumulative_exclusivity_cost,
            "wall_clock_open_seconds": legacy.wall_clock_open_seconds,
            "wall_clock_decision_seconds": legacy.wall_clock_decision_seconds,
            "wall_clock_close_seconds": legacy.wall_clock_close_seconds,
            "wall_clock_total_seconds": legacy.wall_clock_total_seconds,
            "simulated_time_available": legacy.simulated_time_available,
            "trajectory_fingerprint": legacy.trajectory_fingerprint,
        }
    )


def serialize_strategy_run(
    result: object,
    *,
    metadata: ScenarioRunMetadata,
    evaluation_plan_sha256: str,
    fixed_protocol: Mapping[str, object],
    heuristic: Mapping[str, object],
    runtime: Mapping[str, object],
    vendor_provenance: Mapping[str, object],
    protected_code_sha256: Mapping[str, object],
    cleanup: Mapping[str, object],
) -> dict[str, object]:
    metadata.__post_init__()
    try:
        summary = result.summary
        steps = tuple(result.steps)
    except AttributeError as exc:
        raise SpawnSuiteEvaluationArtifactError(
            "result lacks the strategy-neutral rollout contract"
        ) from exc
    if not steps:
        raise SpawnSuiteEvaluationArtifactError("strategy run contains no transition")
    if summary.executed_strategy != metadata.strategy:
        raise SpawnSuiteEvaluationArtifactError("executed strategy mismatch")
    serialized_steps = [_serialize_step(step, metadata) for step in steps]
    paired = _plain(
        {
            "cumulative_executed_assignment_utility": summary.cumulative_executed_assignment_utility,
            "cumulative_exact_assignment_utility": summary.cumulative_exact_assignment_utility,
            "cumulative_greedy_assignment_utility": summary.cumulative_greedy_assignment_utility,
            "cumulative_exact_minus_greedy_utility": summary.cumulative_exact_minus_greedy_utility,
            "exact_greedy_disagreement_rounds": summary.exact_greedy_disagreement_rounds,
            "exact_greedy_robot_decision_differences": summary.exact_greedy_robot_decision_differences,
            "exact_solver_latency_seconds_total": sum(
                item.exact_solver_latency_seconds for item in steps
            ),
            "greedy_solver_latency_seconds_total": sum(
                item.greedy_solver_latency_seconds for item in steps
            ),
        }
    )
    observed = summary.initial_decision_fingerprint
    artifact = {
        "schema_version": RUN_SCHEMA_VERSION,
        "task_id": TASK_ID,
        "experiment_id": EXPERIMENT_ID,
        "suite_token": metadata.suite_token,
        "suite_id": SUITE_ID,
        "evaluation_plan_sha256": evaluation_plan_sha256,
        "scenario_id": metadata.scenario_id,
        "scenario_sha256": metadata.scenario_sha256,
        "spawns": metadata.spawns,
        "executed_strategy": metadata.strategy,
        "run_order_position": metadata.run_order_position,
        "protocol": fixed_protocol,
        "heuristic": heuristic,
        "greedy_robot_order": summary.greedy_robot_order,
        "runtime": runtime,
        "vendor_provenance": vendor_provenance,
        "protected_code_sha256": protected_code_sha256,
        "module_origins": result.module_origins,
        "expected_initial_decision_fingerprint": metadata.expected_initial_decision_fingerprint,
        "observed_initial_decision_fingerprint": observed,
        "initial_fingerprint_match": observed
        == metadata.expected_initial_decision_fingerprint,
        "steps": serialized_steps,
        "realized_episode_summary": _realized_summary(summary),
        "paired_assignment_summary": paired,
        "terminal_next_snapshot_was_post_auto_reset": result.terminal_next_snapshot_was_post_auto_reset,
        "rng_states_restored": result.rng_states_restored,
        "cleanup": cleanup,
        "limitations": [
            "One fixed map and deterministic designed spawn condition.",
            "The initial fingerprint covers eight project-visible tensors, not hidden vendor state.",
            "Both solvers run on every decision, exact before greedy; only the configured strategy is decoded and executed.",
            "Counterfactual columns are never external actions.",
            "Exact tied-optimum selection is implementation-defined.",
            "Later counterfactual gaps are conditional on this run's visited trajectory.",
            LATENCY_INTERPRETATION,
        ],
    }
    artifact = _plain(artifact)
    json.dumps(artifact, sort_keys=True, allow_nan=False)
    return artifact


def restricted_coverage_auc_60(coverages: Sequence[float]) -> float:
    values = np.asarray(tuple(coverages), dtype=np.float64)
    if values.ndim != 1 or not 1 <= values.size <= MAXIMUM_DECISIONS:
        raise SpawnSuiteStatisticsError("coverage sequence length must be in [1,60]")
    if not np.isfinite(values).all() or ((values < 0.0) | (values > 1.0)).any():
        raise SpawnSuiteStatisticsError("coverage values must be finite and in [0,1]")
    return float((values.sum() + (MAXIMUM_DECISIONS - values.size) * values[-1]) / MAXIMUM_DECISIONS)


def restricted_decisions_to_95(coverages: Sequence[float]) -> int:
    values = np.asarray(tuple(coverages), dtype=np.float64)
    if values.ndim != 1 or not 1 <= values.size <= MAXIMUM_DECISIONS:
        raise SpawnSuiteStatisticsError("coverage sequence length must be in [1,60]")
    if not np.isfinite(values).all() or ((values < 0.0) | (values > 1.0)).any():
        raise SpawnSuiteStatisticsError("coverage values must be finite and in [0,1]")
    reached = np.flatnonzero(values >= 0.95 - 1e-6)
    return int(reached[0] + 1) if reached.size else 61


def compute_episode_endpoints(artifact: Mapping[str, object]) -> dict[str, object]:
    steps = artifact.get("steps")
    summary = artifact.get("realized_episode_summary")
    paired = artifact.get("paired_assignment_summary")
    if not isinstance(steps, list) or not steps or not isinstance(summary, Mapping) or not isinstance(paired, Mapping):
        raise SpawnSuiteEvaluationArtifactError("run artifact lacks episode evidence")
    coverages = [float(step["coverage"]) for step in steps]
    if len(steps) != summary.get("decisions_executed"):
        raise SpawnSuiteEvaluationArtifactError("step count differs from decisions_executed")
    endpoints = {
        "restricted_coverage_auc_60": restricted_coverage_auc_60(coverages),
        "final_transition_coverage": float(summary["final_transition_coverage"]),
        "maximum_transition_coverage": float(summary["maximum_transition_coverage"]),
        "total_delta_area": float(summary["total_delta_area"]),
        "cumulative_team_return": float(summary["cumulative_team_return"]),
        "episode_success": bool(summary["episode_success"]),
        "restricted_decisions_to_95": restricted_decisions_to_95(coverages),
        "total_distance": float(summary["total_distance"]),
        "collision_robot_events": int(summary["collision_robot_events"]),
        "collision_rounds": int(summary["collision_rounds"]),
        "decisions_executed": int(summary["decisions_executed"]),
        "real_selections": int(summary["real_selections"]),
        "idle_selections": int(summary["idle_selections"]),
        "idle_fraction": float(summary["idle_fraction"]),
        "all_idle_rounds": int(summary["all_idle_rounds"]),
        "cumulative_exact_minus_greedy_assignment_utility": float(
            paired["cumulative_exact_minus_greedy_utility"]
        ),
        "assignment_disagreement_rounds": int(
            paired["exact_greedy_disagreement_rounds"]
        ),
        "robot_decision_assignment_differences": int(
            paired["exact_greedy_robot_decision_differences"]
        ),
        "exact_solver_latency_seconds_total": float(
            paired["exact_solver_latency_seconds_total"]
        ),
        "greedy_solver_latency_seconds_total": float(
            paired["greedy_solver_latency_seconds_total"]
        ),
    }
    return _plain(endpoints)


def _record_mismatch(
    mismatches: list[dict[str, object]], gate: str, exact: object, greedy: object
) -> None:
    mismatches.append({"gate": gate, "exact": _plain(exact), "greedy": _plain(greedy)})


def _raw_difference(exact: object, greedy: object) -> float:
    if type(exact) is bool and type(greedy) is bool:
        return float(int(exact) - int(greedy))
    if type(exact) in (int, float) and type(greedy) in (int, float):
        result = float(exact) - float(greedy)
        if not math.isfinite(result):
            raise SpawnSuiteEvaluationArtifactError("non-finite endpoint difference")
        return result
    raise SpawnSuiteEvaluationArtifactError("endpoint values must be numeric")


def build_scenario_pair_comparison(
    plan: Mapping[str, object],
    exact_artifact: Mapping[str, object],
    greedy_artifact: Mapping[str, object],
    *,
    evaluation_plan_sha256: str,
    exact_artifact_path: str,
    greedy_artifact_path: str,
    exact_artifact_sha256: str,
    greedy_artifact_sha256: str,
) -> dict[str, object]:
    """Apply persisted pair gates and compute predeclared per-scenario endpoints."""

    validated = validate_evaluation_plan(plan)
    scenario_id = exact_artifact.get("scenario_id")
    if not isinstance(scenario_id, str):
        raise SpawnSuiteEvaluationArtifactError("exact artifact lacks scenario ID")
    scenario = scenario_from_plan(plan, scenario_id)
    mismatches: list[dict[str, object]] = []
    if exact_artifact.get("executed_strategy") != "exact":
        _record_mismatch(mismatches, "exact_strategy", exact_artifact.get("executed_strategy"), "exact")
    if greedy_artifact.get("executed_strategy") != "greedy_sequential":
        _record_mismatch(mismatches, "greedy_strategy", "greedy_sequential", greedy_artifact.get("executed_strategy"))
    for artifact, strategy in ((exact_artifact, "exact"), (greedy_artifact, "greedy_sequential")):
        expected_position = strategy_position(scenario_id, strategy)
        if artifact.get("run_order_position") != expected_position:
            _record_mismatch(
                mismatches,
                f"{strategy}.run_order_position",
                artifact.get("run_order_position"),
                expected_position,
            )
    equality_gates = (
        "experiment_id",
        "suite_token",
        "suite_id",
        "evaluation_plan_sha256",
        "scenario_id",
        "scenario_sha256",
        "spawns",
        "protocol",
        "heuristic",
        "greedy_robot_order",
        "vendor_provenance",
        "protected_code_sha256",
        "expected_initial_decision_fingerprint",
    )
    for gate in equality_gates:
        if exact_artifact.get(gate) != greedy_artifact.get(gate):
            _record_mismatch(mismatches, gate, exact_artifact.get(gate), greedy_artifact.get(gate))
    plan_expectations = {
        "experiment_id": EXPERIMENT_ID,
        "suite_token": validated.suite_token,
        "suite_id": SUITE_ID,
        "evaluation_plan_sha256": evaluation_plan_sha256,
        "scenario_sha256": scenario["scenario_sha256"],
        "spawns": scenario["spawns"],
        "protocol": plan["fixed_protocol"],
        "protected_code_sha256": plan["protected_code_sha256"],
        "expected_initial_decision_fingerprint": scenario[
            "expected_initial_decision_fingerprint"
        ],
    }
    for gate, expected in plan_expectations.items():
        if exact_artifact.get(gate) != expected:
            mismatches.append(
                {"gate": f"plan.{gate}", "observed": _plain(exact_artifact.get(gate)), "expected": _plain(expected)}
            )
    expected_fingerprint = scenario["expected_initial_decision_fingerprint"]
    exact_observed = exact_artifact.get("observed_initial_decision_fingerprint")
    greedy_observed = greedy_artifact.get("observed_initial_decision_fingerprint")
    if exact_observed != expected_fingerprint:
        mismatches.append({"gate": "exact.expected_initial_fingerprint", "observed": exact_observed, "expected": expected_fingerprint})
    if greedy_observed != expected_fingerprint:
        mismatches.append({"gate": "greedy.expected_initial_fingerprint", "observed": greedy_observed, "expected": expected_fingerprint})
    try:
        exact_first = exact_artifact["steps"][0]
        greedy_first = greedy_artifact["steps"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise SpawnSuiteEvaluationArtifactError("each artifact must contain a first decision") from exc
    for field in (
        "counterfactual_exact_selected_matching_columns",
        "counterfactual_greedy_selected_matching_columns",
        "exact_greedy_assignment_difference_count",
        "consumed_decision_id",
    ):
        if exact_first.get(field) != greedy_first.get(field):
            _record_mismatch(mismatches, f"first_decision.{field}", exact_first.get(field), greedy_first.get(field))
    for field in (
        "exact_assignment_utility",
        "greedy_assignment_utility",
        "exact_minus_greedy_utility",
    ):
        left, right = exact_first.get(field), greedy_first.get(field)
        if type(left) not in (int, float) or type(right) not in (int, float) or abs(float(left) - float(right)) > FLOAT32_TOLERANCE:
            _record_mismatch(mismatches, f"first_decision.{field}", left, right)
    pair_valid = not mismatches
    result: dict[str, object] = {
        "schema_version": COMPARISON_SCHEMA_VERSION,
        "task_id": TASK_ID,
        "experiment_id": EXPERIMENT_ID,
        "suite_token": validated.suite_token,
        "suite_id": SUITE_ID,
        "evaluation_plan_sha256": evaluation_plan_sha256,
        "scenario_id": scenario_id,
        "scenario_sha256": scenario["scenario_sha256"],
        "stratum": scenario["stratum"],
        "spawns": scenario["spawns"],
        "process_order": scenario["process_order"],
        "expected_initial_decision_fingerprint": expected_fingerprint,
        "exact_observed_initial_decision_fingerprint": exact_observed,
        "greedy_observed_initial_decision_fingerprint": greedy_observed,
        "pair_valid": pair_valid,
        "pair_validity_mismatches": mismatches,
        "exact_artifact": {"path": exact_artifact_path, "sha256": exact_artifact_sha256},
        "greedy_artifact": {"path": greedy_artifact_path, "sha256": greedy_artifact_sha256},
        "outcome_comparison_performed": pair_valid,
        "primary_endpoint_definition": plan["primary_endpoint"],
        "secondary_endpoint_definitions": plan["secondary_endpoints"],
        "latency_interpretation": LATENCY_INTERPRETATION,
        "scientific_limitations": [
            "Scenario-conditional deterministic pair on one fixed map.",
            "Fingerprint equality does not cover hidden vendor state.",
            "Exact tied-optimum selection is implementation-defined.",
            "Process order is counterbalanced across scenarios, not within a scenario.",
            "Later counterfactual gaps are trajectory-specific and not causal cross-run observations.",
            "No universal superiority or population-generalization conclusion is produced.",
        ],
    }
    if pair_valid:
        exact_endpoints = compute_episode_endpoints(exact_artifact)
        greedy_endpoints = compute_episode_endpoints(greedy_artifact)
        differences = {
            metric.name: _raw_difference(
                exact_endpoints[metric.name], greedy_endpoints[metric.name]
            )
            for metric in ALL_METRICS
        }
        result.update(
            {
                "exact_outcome": exact_artifact["realized_episode_summary"],
                "greedy_outcome": greedy_artifact["realized_episode_summary"],
                "exact_endpoint_values": exact_endpoints,
                "greedy_endpoint_values": greedy_endpoints,
                "raw_exact_minus_greedy_differences": differences,
                "first_decision_paired_evidence": {
                    "exact_selected_matching_columns": exact_first[
                        "counterfactual_exact_selected_matching_columns"
                    ],
                    "greedy_selected_matching_columns": exact_first[
                        "counterfactual_greedy_selected_matching_columns"
                    ],
                    "exact_assignment_utility": exact_first["exact_assignment_utility"],
                    "greedy_assignment_utility": exact_first["greedy_assignment_utility"],
                    "exact_minus_greedy_utility": exact_first[
                        "exact_minus_greedy_utility"
                    ],
                    "assignment_difference_count": exact_first[
                        "exact_greedy_assignment_difference_count"
                    ],
                    "utility_tolerance": FLOAT32_TOLERANCE,
                },
                "counterfactual_summary_by_run": {
                    "exact_executed_trajectory": exact_artifact[
                        "paired_assignment_summary"
                    ],
                    "greedy_executed_trajectory": greedy_artifact[
                        "paired_assignment_summary"
                    ],
                    "interpretation": (
                        "Each summary is conditional on its own executed trajectory; later "
                        "matching problems are not directly paired causal observations."
                    ),
                },
            }
        )
    result = _plain(result)
    json.dumps(result, sort_keys=True, allow_nan=False)
    return result


def deterministic_bootstrap_mean_interval(
    paired_differences: Sequence[float],
    *,
    seed: int = BOOTSTRAP_SEED,
    resamples: int = BOOTSTRAP_RESAMPLES,
    interval_level: float = INTERVAL_LEVEL,
) -> tuple[float, float]:
    values = np.asarray(tuple(paired_differences), dtype=np.float64)
    if values.ndim != 1 or values.size < 1 or not np.isfinite(values).all():
        raise SpawnSuiteStatisticsError("paired differences must be a finite vector")
    if type(seed) is not int or type(resamples) is not int or resamples < 1:
        raise SpawnSuiteStatisticsError("bootstrap seed/resamples are invalid")
    if not 0.0 < interval_level < 1.0:
        raise SpawnSuiteStatisticsError("interval level must be in (0,1)")
    if np.all(values == values[0]):
        return (float(values[0]), float(values[0]))
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, values.size, size=(resamples, values.size))
    means = values[indices].mean(axis=1)
    alpha = (1.0 - interval_level) / 2.0
    lower, upper = np.quantile(means, (alpha, 1.0 - alpha), method="linear")
    return (float(lower), float(upper))


def cohens_dz(direction_adjusted_differences: Sequence[float]) -> float | None:
    values = np.asarray(tuple(direction_adjusted_differences), dtype=np.float64)
    if values.ndim != 1 or values.size < 2 or not np.isfinite(values).all():
        raise SpawnSuiteStatisticsError("Cohen's dz requires at least two finite pairs")
    standard_deviation = float(values.std(ddof=1))
    if standard_deviation == 0.0:
        return None
    return float(values.mean() / standard_deviation)


def paired_rank_biserial(direction_adjusted_differences: Sequence[float]) -> float:
    values = np.asarray(tuple(direction_adjusted_differences), dtype=np.float64)
    if values.ndim != 1 or values.size < 1 or not np.isfinite(values).all():
        raise SpawnSuiteStatisticsError("rank-biserial input must be a finite vector")
    nonzero = values[values != 0.0]
    if nonzero.size == 0:
        return 0.0
    absolute = np.abs(nonzero)
    order = np.argsort(absolute, kind="stable")
    ranks = np.empty(nonzero.size, dtype=np.float64)
    sorted_values = absolute[order]
    start = 0
    while start < nonzero.size:
        end = start + 1
        while end < nonzero.size and sorted_values[end] == sorted_values[start]:
            end += 1
        ranks[order[start:end]] = (start + 1 + end) / 2.0
        start = end
    positive = float(ranks[nonzero > 0.0].sum())
    negative = float(ranks[nonzero < 0.0].sum())
    total = positive + negative
    return float((positive - negative) / total)


def summarize_paired_metric(
    exact_values: Sequence[float],
    greedy_values: Sequence[float],
    *,
    specification: MetricSpecification,
    seed: int = BOOTSTRAP_SEED,
    resamples: int = BOOTSTRAP_RESAMPLES,
) -> dict[str, object]:
    specification.__post_init__()
    exact = np.asarray(tuple(exact_values), dtype=np.float64)
    greedy = np.asarray(tuple(greedy_values), dtype=np.float64)
    if exact.ndim != 1 or greedy.ndim != 1 or exact.size != greedy.size or exact.size < 2:
        raise SpawnSuiteStatisticsError("paired metric vectors must have equal length >=2")
    if not np.isfinite(exact).all() or not np.isfinite(greedy).all():
        raise SpawnSuiteStatisticsError("paired metric vectors must be finite")
    raw = exact - greedy
    adjusted = raw if specification.direction == "higher" else -raw
    interval = deterministic_bootstrap_mean_interval(
        raw, seed=seed, resamples=resamples, interval_level=INTERVAL_LEVEL
    )
    dz = cohens_dz(adjusted)
    result = {
        "metric": specification.name,
        "direction": specification.direction,
        "scenario_count": int(exact.size),
        "exact_values": exact.tolist(),
        "greedy_values": greedy.tolist(),
        "raw_exact_minus_greedy_differences": raw.tolist(),
        "direction_adjusted_improvements": adjusted.tolist(),
        "exact_mean": float(exact.mean()),
        "exact_median": float(np.median(exact)),
        "greedy_mean": float(greedy.mean()),
        "greedy_median": float(np.median(greedy)),
        "paired_difference_mean": float(raw.mean()),
        "paired_difference_median": float(np.median(raw)),
        "paired_difference_sample_standard_deviation": float(raw.std(ddof=1)),
        "paired_difference_minimum": float(raw.min()),
        "paired_difference_maximum": float(raw.max()),
        "paired_mean_difference_bootstrap_interval_95": list(interval),
        "cohens_dz_direction_adjusted": dz,
        "cohens_dz_note": (
            "null because direction-adjusted paired differences have zero sample standard deviation"
            if dz is None
            else "finite standardized mean of direction-adjusted paired differences"
        ),
        "paired_rank_biserial_direction_adjusted": paired_rank_biserial(adjusted),
        "exact_favorable_scenario_count": int(np.sum(adjusted > 0.0)),
        "tie_scenario_count": int(np.sum(adjusted == 0.0)),
        "greedy_favorable_scenario_count": int(np.sum(adjusted < 0.0)),
        "bootstrap_seed": seed,
        "bootstrap_resamples": resamples,
        "interval_interpretation": INTERVAL_INTERPRETATION,
    }
    return _plain(result)


def summarize_binary_success(
    exact_success: Sequence[bool], greedy_success: Sequence[bool]
) -> dict[str, object]:
    exact = np.asarray(tuple(bool(v) for v in exact_success), dtype=np.float64)
    greedy = np.asarray(tuple(bool(v) for v in greedy_success), dtype=np.float64)
    if exact.size != greedy.size or exact.size < 2:
        raise SpawnSuiteStatisticsError("binary success vectors must have equal length >=2")
    raw = exact - greedy
    return _plain(
        {
            "scenario_count": int(exact.size),
            "exact_successes": int(exact.sum()),
            "greedy_successes": int(greedy.sum()),
            "both_success": int(np.sum((exact == 1) & (greedy == 1))),
            "exact_only_success": int(np.sum((exact == 1) & (greedy == 0))),
            "greedy_only_success": int(np.sum((exact == 0) & (greedy == 1))),
            "neither_success": int(np.sum((exact == 0) & (greedy == 0))),
            "paired_risk_difference": float(raw.mean()),
            "paired_risk_difference_bootstrap_interval_95": list(
                deterministic_bootstrap_mean_interval(raw)
            ),
            "bootstrap_seed": BOOTSTRAP_SEED,
            "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
            "interval_interpretation": INTERVAL_INTERPRETATION,
        }
    )


def _analysis_summary(
    scenario_ids: Sequence[str], comparisons: Mapping[str, Mapping[str, object]]
) -> dict[str, object]:
    result: dict[str, object] = {
        "scenario_ids": list(scenario_ids),
        "scenario_count": len(scenario_ids),
        "numeric_endpoint_summaries": {},
    }
    for specification in INFERENTIAL_METRICS:
        exact = [
            float(comparisons[sid]["exact_endpoint_values"][specification.name])
            for sid in scenario_ids
        ]
        greedy = [
            float(comparisons[sid]["greedy_endpoint_values"][specification.name])
            for sid in scenario_ids
        ]
        result["numeric_endpoint_summaries"][specification.name] = summarize_paired_metric(
            exact, greedy, specification=specification
        )
    result["binary_success_summary"] = summarize_binary_success(
        [bool(comparisons[sid]["exact_endpoint_values"]["episode_success"]) for sid in scenario_ids],
        [bool(comparisons[sid]["greedy_endpoint_values"]["episode_success"]) for sid in scenario_ids],
    )
    result["interval_interpretation"] = INTERVAL_INTERPRETATION
    return _plain(result)


def _descriptive_group(
    scenario_ids: Sequence[str], comparisons: Mapping[str, Mapping[str, object]]
) -> dict[str, object]:
    metrics: dict[str, object] = {}
    for specification in INFERENTIAL_METRICS:
        exact = np.asarray(
            [float(comparisons[sid]["exact_endpoint_values"][specification.name]) for sid in scenario_ids]
        )
        greedy = np.asarray(
            [float(comparisons[sid]["greedy_endpoint_values"][specification.name]) for sid in scenario_ids]
        )
        metrics[specification.name] = {
            "direction": specification.direction,
            "exact_mean": float(exact.mean()),
            "greedy_mean": float(greedy.mean()),
            "raw_paired_difference_mean": float((exact - greedy).mean()),
        }
    return _plain({"scenario_ids": list(scenario_ids), "scenario_count": len(scenario_ids), "metrics": metrics, "inferential_interval_computed": False})


def build_aggregate_result(
    plan: Mapping[str, object],
    comparisons: Mapping[str, Mapping[str, object]],
    *,
    evaluation_plan_sha256: str,
    artifact_manifest: Mapping[str, object],
) -> dict[str, object]:
    validated = validate_evaluation_plan(plan)
    expected = set(SCENARIO_IDS)
    provided = set(comparisons)
    missing = sorted(expected - provided, key=SCENARIO_IDS.index)
    extra = sorted(provided - expected)
    invalid = sorted(
        (sid for sid in expected & provided if not comparisons[sid].get("pair_valid")),
        key=SCENARIO_IDS.index,
    )
    metadata_mismatches = []
    for sid in expected & provided:
        scenario = scenario_from_plan(plan, sid)
        comparison = comparisons[sid]
        if comparison.get("scenario_sha256") != scenario["scenario_sha256"]:
            metadata_mismatches.append(f"{sid}:scenario_sha256")
        if comparison.get("expected_initial_decision_fingerprint") != scenario["expected_initial_decision_fingerprint"]:
            metadata_mismatches.append(f"{sid}:expected_initial_decision_fingerprint")
    complete = not missing and not extra and not invalid and not metadata_mismatches
    base: dict[str, object] = {
        "schema_version": AGGREGATE_SCHEMA_VERSION,
        "task_id": TASK_ID,
        "experiment_id": EXPERIMENT_ID,
        "suite_token": validated.suite_token,
        "suite_id": SUITE_ID,
        "status": "PASS" if complete else "PARTIAL",
        "suite_provenance": plan["suite_provenance"],
        "evaluation_plan_sha256": evaluation_plan_sha256,
        "vendor_provenance": {
            "snapshot_sha256": plan["vendor_snapshot_sha256"],
            "map": plan["map"],
        },
        "protected_code_sha256": plan["protected_code_sha256"],
        "fixed_protocol": plan["fixed_protocol"],
        "scenario_count": 16,
        "pair_valid_count": sum(
            bool(comparisons[sid].get("pair_valid")) for sid in expected & provided
        ),
        "all_pairs_valid": complete,
        "missing_scenarios": missing,
        "unexpected_scenarios": extra,
        "invalid_pair_scenarios": invalid,
        "metadata_mismatches": sorted(metadata_mismatches),
        "scenario_results": {
            sid: {
                "scenario_sha256": comparisons[sid].get("scenario_sha256"),
                "stratum": comparisons[sid].get("stratum"),
                "process_order": comparisons[sid].get("process_order"),
                "pair_valid": comparisons[sid].get("pair_valid"),
                "exact_endpoint_values": comparisons[sid].get("exact_endpoint_values"),
                "greedy_endpoint_values": comparisons[sid].get("greedy_endpoint_values"),
                "raw_exact_minus_greedy_differences": comparisons[sid].get(
                    "raw_exact_minus_greedy_differences"
                ),
            }
            for sid in SCENARIO_IDS
            if sid in comparisons
        },
        "primary_endpoint": plan["primary_endpoint"],
        "secondary_endpoints": plan["secondary_endpoints"],
        "interval_interpretation": INTERVAL_INTERPRETATION,
        "latency_interpretation": LATENCY_INTERPRETATION,
        "artifact_manifest": artifact_manifest,
        "scientific_limitations": [
            "Task execution validity and pair validity are separate from strategy outcomes.",
            "Results are conditional on one fixed map and the deterministic designed POHANG-SPAWN-EVAL-V1 suite.",
            "The S00 tuple uses TASK-014 canonical homogeneous-LoCoBot ordering.",
            "Initial fingerprints do not capture hidden vendor state.",
            "Exact tied-optimum selection is implementation-defined.",
            LATENCY_INTERPRETATION,
            "The 8/8 process-order schedule is a diagnostic design control, not randomized causal evidence.",
            "No null-hypothesis tests, population-generalization claims, or learned-policy evidence are produced.",
        ],
    }
    if not complete:
        base.update(
            {
                "primary_analysis_n16": None,
                "generated_only_sensitivity_n15": None,
                "stratum_descriptive_summaries": None,
                "run_order_descriptive_summary": None,
                "counterfactual_assignment_summary": None,
                "partial_reason": "The complete predeclared n=16 paired analysis was not available; no incomplete-subset intervals were computed.",
            }
        )
        return _plain(base)
    ordered = {sid: comparisons[sid] for sid in SCENARIO_IDS}
    primary = _analysis_summary(SCENARIO_IDS, ordered)
    sensitivity = _analysis_summary(SCENARIO_IDS[1:], ordered)
    strata = {
        name: _descriptive_group(
            [sid for sid in SCENARIO_IDS if ordered[sid]["stratum"] == name], ordered
        )
        for name in ("baseline", "compact", "medium", "dispersed")
    }
    run_order = {
        "exact_first": {
            **_descriptive_group(
                [sid for sid in SCENARIO_IDS if sid in EXACT_FIRST_SCENARIOS], ordered
            ),
            "interpretation": "Diagnostic for possible process-order drift; not randomized or causal.",
        },
        "greedy_first": {
            **_descriptive_group(
                [sid for sid in SCENARIO_IDS if sid in GREEDY_FIRST_SCENARIOS], ordered
            ),
            "interpretation": "Diagnostic for possible process-order drift; not randomized or causal.",
        },
    }
    counterfactual = {}
    for trajectory in ("exact_executed_trajectory", "greedy_executed_trajectory"):
        keys = (
            "cumulative_exact_minus_greedy_utility",
            "exact_greedy_disagreement_rounds",
            "exact_greedy_robot_decision_differences",
            "exact_solver_latency_seconds_total",
            "greedy_solver_latency_seconds_total",
        )
        counterfactual[trajectory] = {
            key: {
                "scenario_values": {
                    sid: ordered[sid]["counterfactual_summary_by_run"][trajectory][key]
                    for sid in SCENARIO_IDS
                },
                "mean": float(
                    np.mean(
                        [
                            ordered[sid]["counterfactual_summary_by_run"][trajectory][key]
                            for sid in SCENARIO_IDS
                        ]
                    )
                ),
            }
            for key in keys
        }
    counterfactual["interpretation"] = (
        "Each run's counterfactual assignment summary is conditional on its own executed "
        "trajectory and is not a causal cross-run comparison."
    )
    base.update(
        {
            "primary_analysis_n16": primary,
            "generated_only_sensitivity_n15": sensitivity,
            "stratum_descriptive_summaries": strata,
            "run_order_descriptive_summary": run_order,
            "counterfactual_assignment_summary": counterfactual,
        }
    )
    result = _plain(base)
    json.dumps(result, sort_keys=True, allow_nan=False)
    return result


__all__ = [
    "AGGREGATE_SCHEMA_VERSION",
    "AggregateResult",
    "BOOTSTRAP_RESAMPLES",
    "BOOTSTRAP_SEED",
    "COMPARISON_SCHEMA_VERSION",
    "DESCRIPTIVE_METRICS",
    "EXACT_FIRST_SCENARIOS",
    "EXPERIMENT_ID",
    "EvaluationPlan",
    "GREEDY_FIRST_SCENARIOS",
    "INTERVAL_INTERPRETATION",
    "MetricSpecification",
    "PLAN_SCHEMA_VERSION",
    "PRIMARY_METRIC",
    "RUN_SCHEMA_VERSION",
    "SCENARIO_IDS",
    "SECONDARY_METRICS",
    "SUITE_ID",
    "ScenarioPairComparison",
    "ScenarioRunMetadata",
    "SpawnSuiteEvaluationArtifactError",
    "SpawnSuiteEvaluationConfigError",
    "SpawnSuiteEvaluationError",
    "SpawnSuitePairMismatchError",
    "SpawnSuiteStatisticsError",
    "TASK_ID",
    "atomic_write_json",
    "build_aggregate_result",
    "build_evaluation_plan",
    "build_scenario_pair_comparison",
    "cohens_dz",
    "compute_episode_endpoints",
    "deterministic_bootstrap_mean_interval",
    "paired_rank_biserial",
    "restricted_coverage_auc_60",
    "restricted_decisions_to_95",
    "scenario_from_plan",
    "serialize_strategy_run",
    "sha256_file",
    "strategy_order",
    "strategy_position",
    "strict_load_json",
    "summarize_binary_success",
    "summarize_paired_metric",
    "validate_evaluation_plan",
]
