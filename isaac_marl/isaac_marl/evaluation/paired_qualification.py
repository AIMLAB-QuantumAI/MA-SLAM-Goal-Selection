"""Explicit TASK-013 strategy-run serialization and pure pair comparison.

This module deliberately knows nothing about the vendor runtime.  It converts a
completed project-owned strategy-neutral result to a controlled JSON schema and
compares two persisted dictionaries without executing either environment.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
from typing import Mapping


SCHEMA_VERSION = "task013.strategy-run.v1"
COMPARISON_SCHEMA_VERSION = "task013.pair-comparison.v1"
TASK_ID = "TASK-013"
EXPECTED_EXPERIMENT_ID = "EXP-002"
PAIR_TOKEN_PATTERN = re.compile(r"^\d{8}-\d{6}Z$")
STRATEGIES = ("exact", "greedy_sequential")
EXPECTED_RUN_POSITION = {"exact": 1, "greedy_sequential": 2}


class PairedQualificationError(Exception):
    """Base class for public TASK-013 failures."""


class PairedQualificationConfigError(PairedQualificationError):
    """Raised when fixed pair metadata is invalid."""


class PairedQualificationArtifactError(PairedQualificationError):
    """Raised when a strategy result cannot be serialized safely."""


class PairedQualificationMismatchError(PairedQualificationError):
    """Raised when callers require a valid pair but pair gates fail."""


@dataclass(frozen=True)
class StrategyRunQualificationConfig:
    """Immutable field binding for one strategy member of the fixed pair."""

    pair_id: str
    pair_token: str
    experiment_id: str
    strategy: str
    run_order_position: int
    fixed_protocol: Mapping[str, object]
    result_path: str

    def __post_init__(self) -> None:
        if self.experiment_id != EXPECTED_EXPERIMENT_ID:
            raise PairedQualificationConfigError(
                f"experiment_id must equal {EXPECTED_EXPERIMENT_ID}"
            )
        if not isinstance(self.pair_token, str) or not PAIR_TOKEN_PATTERN.fullmatch(
            self.pair_token
        ):
            raise PairedQualificationConfigError(
                "pair_token must use UTC form YYYYMMDD-HHMMSSZ"
            )
        if self.pair_id != f"{self.experiment_id}_{self.pair_token}":
            raise PairedQualificationConfigError(
                "pair_id must equal '<experiment_id>_<pair_token>'"
            )
        if self.strategy not in STRATEGIES:
            raise PairedQualificationConfigError(
                f"strategy must be one of {STRATEGIES}; received {self.strategy!r}"
            )
        if self.run_order_position != EXPECTED_RUN_POSITION[self.strategy]:
            raise PairedQualificationConfigError(
                f"{self.strategy} must use run_order_position="
                f"{EXPECTED_RUN_POSITION[self.strategy]}"
            )
        if not isinstance(self.fixed_protocol, Mapping):
            raise PairedQualificationConfigError("fixed_protocol must be a mapping")
        if not isinstance(self.result_path, str) or not self.result_path.endswith(
            f"/{self.strategy}/rollout.json"
        ):
            raise PairedQualificationConfigError(
                "result_path must end in the strategy-specific rollout.json path"
            )


def _plain(value: object) -> object:
    if value is None or type(value) in (bool, int, str):
        return value
    if type(value) is float:
        if not math.isfinite(value):
            raise PairedQualificationArtifactError("artifact contains NaN or infinity")
        return value
    if isinstance(value, tuple) or isinstance(value, list):
        return [_plain(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    raise PairedQualificationArtifactError(
        f"artifact value has unsupported type {type(value).__name__}"
    )


def _serialize_step(step: object) -> dict[str, object]:
    legacy = step.legacy_step
    executed_columns = legacy.selected_matching_columns
    if step.executed_strategy == "exact":
        expected_columns = step.exact_selected_matching_columns
    elif step.executed_strategy == "greedy_sequential":
        expected_columns = step.greedy_selected_matching_columns
    else:
        raise PairedQualificationArtifactError(
            f"unexpected executed strategy {step.executed_strategy!r}"
        )
    if tuple(executed_columns) != tuple(expected_columns):
        raise PairedQualificationArtifactError(
            "executed matching columns do not match the configured strategy"
        )
    return _plain(
        {
            "step_index": legacy.step_index,
            "consumed_decision_id": legacy.consumed_decision_id,
            "next_decision_id": legacy.next_decision_id,
            "executed_strategy": step.executed_strategy,
            "counterfactual_exact_selected_matching_columns": (
                step.exact_selected_matching_columns
            ),
            "counterfactual_greedy_selected_matching_columns": (
                step.greedy_selected_matching_columns
            ),
            "executed_selected_matching_columns": executed_columns,
            "decoded_executed_external_actions": legacy.decoded_external_actions,
            "decoded_executed_idle_mask": legacy.decoded_idle_mask,
            "exact_assignment_utility": step.exact_total_utility,
            "greedy_assignment_utility": step.greedy_total_utility,
            "exact_minus_greedy_utility": step.exact_minus_greedy_utility,
            "exact_greedy_assignment_difference_count": (
                step.exact_greedy_assignment_difference_count
            ),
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
            "auto_reset": legacy.auto_reset,
            "candidate_valid_edge_count": legacy.valid_candidate_edge_count,
            "candidate_slot_count": legacy.candidate_slot_count,
            "real_selection_count": legacy.real_selection_count,
            "idle_selection_count": legacy.idle_selection_count,
            "all_idle": legacy.all_idle,
            "idle_with_valid_candidate_count": (
                legacy.idle_with_valid_candidate_count
            ),
            "candidate_idle_tie_count": legacy.candidate_idle_tie_count,
            "multiple_best_candidate_tie_count": (
                legacy.multiple_best_candidate_tie_count
            ),
            "selected_on_tie_count": legacy.selected_on_tie_count,
            "independent_duplicate_exists": legacy.independent_duplicate_exists,
            "independent_duplicate_robot_excess": (
                legacy.independent_duplicate_robot_excess
            ),
            "matching_differs_from_independent": (
                legacy.matching_differs_from_independent
            ),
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
    # cumulative_exact_matching_utility is intentionally never read here: in a
    # greedy-executed rich result it is the executed-greedy compatibility value.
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
            "idle_with_valid_candidate_count": (
                legacy.idle_with_valid_candidate_count
            ),
            "candidate_idle_tie_robot_decisions": (
                legacy.candidate_idle_tie_robot_decisions
            ),
            "multiple_best_candidate_tie_robot_decisions": (
                legacy.multiple_best_candidate_tie_robot_decisions
            ),
            "selected_on_tie_robot_decisions": (
                legacy.selected_on_tie_robot_decisions
            ),
            "independent_duplicate_pressure_rounds": (
                legacy.independent_duplicate_pressure_rounds
            ),
            "independent_duplicate_robot_excess": (
                legacy.independent_duplicate_robot_excess
            ),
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
    config: StrategyRunQualificationConfig,
    heuristic: Mapping[str, object],
    runtime: Mapping[str, object],
    vendor_provenance: Mapping[str, object],
    protected_code_sha256: Mapping[str, object],
    cleanup: Mapping[str, object],
) -> dict[str, object]:
    """Convert one completed rich rollout result to explicit JSON primitives."""

    if not isinstance(config, StrategyRunQualificationConfig):
        raise PairedQualificationConfigError(
            "config must be a StrategyRunQualificationConfig"
        )
    config.__post_init__()
    try:
        summary = result.summary
        steps = tuple(result.steps)
    except AttributeError as exc:
        raise PairedQualificationArtifactError(
            "result lacks the strategy-neutral rollout contract"
        ) from exc
    if summary.executed_strategy != config.strategy:
        raise PairedQualificationArtifactError(
            "result executed_strategy does not match qualification config"
        )
    if not steps:
        raise PairedQualificationArtifactError("result must contain at least one step")
    serialized_steps = [_serialize_step(step) for step in steps]
    paired = _plain(
        {
            "cumulative_executed_assignment_utility": (
                summary.cumulative_executed_assignment_utility
            ),
            "cumulative_exact_assignment_utility": (
                summary.cumulative_exact_assignment_utility
            ),
            "cumulative_greedy_assignment_utility": (
                summary.cumulative_greedy_assignment_utility
            ),
            "cumulative_exact_minus_greedy_utility": (
                summary.cumulative_exact_minus_greedy_utility
            ),
            "exact_greedy_disagreement_rounds": (
                summary.exact_greedy_disagreement_rounds
            ),
            "exact_greedy_robot_decision_differences": (
                summary.exact_greedy_robot_decision_differences
            ),
            "exact_solver_latency_seconds_total": sum(
                step.exact_solver_latency_seconds for step in steps
            ),
            "greedy_solver_latency_seconds_total": sum(
                step.greedy_solver_latency_seconds for step in steps
            ),
        }
    )
    artifact = _plain(
        {
            "schema_version": SCHEMA_VERSION,
            "task_id": TASK_ID,
            "experiment_id": config.experiment_id,
            "pair_token": config.pair_token,
            "executed_strategy": config.strategy,
            "run_order_position": config.run_order_position,
            "protocol": config.fixed_protocol,
            "heuristic": heuristic,
            "greedy_robot_order": summary.greedy_robot_order,
            "runtime": runtime,
            "vendor_provenance": vendor_provenance,
            "protected_code_sha256": protected_code_sha256,
            "module_origins": result.module_origins,
            "initial_decision_fingerprint": summary.initial_decision_fingerprint,
            "steps": serialized_steps,
            "realized_episode_summary": _realized_summary(summary),
            "paired_assignment_summary": paired,
            "cleanup": cleanup,
            "limitations": [
                "One fixed map, spawn set, and seed do not establish generalization or statistical significance.",
                "The fingerprint covers only the eight project-visible TASK-006 tensors, not hidden vendor state.",
                "Both solvers run every decision, exact before greedy; total wall time is not an assignment-speed comparison.",
                "Separate solver latencies are descriptive and may contain ordering, cache, or warm-up bias.",
                "Exact tied-optimum selection is implementation-defined; zero utility gap may coexist with different assignments.",
                "Later counterfactual assignment gaps belong to this run's visited trajectory and are not causal cross-run effects.",
                "The fixed shell run order is exact first and greedy second.",
                "No winner, superiority, or learned-policy claim is made.",
            ],
        }
    )
    json.dumps(artifact, sort_keys=True, allow_nan=False)
    return artifact


def atomic_write_json(path: Path, payload: Mapping[str, object]) -> None:
    """Write exactly one strict JSON artifact using a same-directory replace."""

    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise PairedQualificationArtifactError(
            f"result and temporary paths must be absent: {path}"
        )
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


def _record_mismatch(
    mismatches: list[dict[str, object]], gate: str, exact: object, greedy: object
) -> None:
    mismatches.append({"gate": gate, "exact": _plain(exact), "greedy": _plain(greedy)})


def _difference(exact: object, greedy: object) -> object:
    if exact is None or greedy is None:
        return None
    if type(exact) is bool and type(greedy) is bool:
        return int(exact) - int(greedy)
    if type(exact) in (int, float) and type(greedy) in (int, float):
        return exact - greedy
    if isinstance(exact, list) and isinstance(greedy, list) and len(exact) == len(greedy):
        return [_difference(a, b) for a, b in zip(exact, greedy)]
    return None


def _outcome_differences(
    exact: Mapping[str, object], greedy: Mapping[str, object]
) -> dict[str, object]:
    fields = (
        "episode_success",
        "end_reason",
        "decisions_executed",
        "final_transition_coverage",
        "maximum_transition_coverage",
        "first_decision_reaching_0_80",
        "first_decision_reaching_0_90",
        "first_decision_reaching_0_95",
        "total_delta_area",
        "cumulative_team_return",
        "per_robot_return",
        "total_distance",
        "per_robot_distance",
        "collision_robot_events",
        "collision_rounds",
        "real_selections",
        "idle_selections",
        "idle_fraction",
        "all_idle_rounds",
        "trajectory_fingerprint",
    )
    return {
        field: {
            "exact": _plain(exact[field]),
            "greedy": _plain(greedy[field]),
            "exact_minus_greedy": _plain(_difference(exact[field], greedy[field])),
            "equal": exact[field] == greedy[field],
        }
        for field in fields
    }


def build_pair_comparison(
    exact_artifact: Mapping[str, object],
    greedy_artifact: Mapping[str, object],
    *,
    exact_artifact_path: str,
    greedy_artifact_path: str,
    exact_artifact_sha256: str,
    greedy_artifact_sha256: str,
) -> dict[str, object]:
    """Apply persisted pair-validity gates and build one honest comparison."""

    mismatches: list[dict[str, object]] = []
    if exact_artifact.get("executed_strategy") != "exact":
        _record_mismatch(mismatches, "exact_strategy", exact_artifact.get("executed_strategy"), "exact")
    if greedy_artifact.get("executed_strategy") != "greedy_sequential":
        _record_mismatch(mismatches, "greedy_strategy", "greedy_sequential", greedy_artifact.get("executed_strategy"))
    if exact_artifact.get("run_order_position") != 1:
        _record_mismatch(mismatches, "exact_run_order_position", exact_artifact.get("run_order_position"), 1)
    if greedy_artifact.get("run_order_position") != 2:
        _record_mismatch(mismatches, "greedy_run_order_position", 2, greedy_artifact.get("run_order_position"))
    equality_gates = (
        "experiment_id",
        "pair_token",
        "vendor_provenance",
        "protected_code_sha256",
        "protocol",
        "heuristic",
        "greedy_robot_order",
        "initial_decision_fingerprint",
    )
    for gate in equality_gates:
        if exact_artifact.get(gate) != greedy_artifact.get(gate):
            _record_mismatch(mismatches, gate, exact_artifact.get(gate), greedy_artifact.get(gate))
    try:
        exact_first = exact_artifact["steps"][0]
        greedy_first = greedy_artifact["steps"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise PairedQualificationArtifactError(
            "each strategy artifact must contain a first decision"
        ) from exc
    for field in (
        "counterfactual_exact_selected_matching_columns",
        "counterfactual_greedy_selected_matching_columns",
        "exact_greedy_assignment_difference_count",
    ):
        if exact_first.get(field) != greedy_first.get(field):
            _record_mismatch(mismatches, f"first_decision.{field}", exact_first.get(field), greedy_first.get(field))
    tolerance = 1e-5
    for field in (
        "exact_assignment_utility",
        "greedy_assignment_utility",
        "exact_minus_greedy_utility",
    ):
        a, b = exact_first.get(field), greedy_first.get(field)
        if type(a) not in (int, float) or type(b) not in (int, float) or abs(a - b) > tolerance:
            _record_mismatch(mismatches, f"first_decision.{field}", a, b)
    pair_valid = not mismatches
    result: dict[str, object] = {
        "schema_version": COMPARISON_SCHEMA_VERSION,
        "experiment_id": exact_artifact.get("experiment_id"),
        "pair_token": exact_artifact.get("pair_token"),
        "pair_valid": pair_valid,
        "pair_validity_mismatches": mismatches,
        "run_order": ["exact", "greedy_sequential"],
        "shared_protocol": exact_artifact.get("protocol") if pair_valid else None,
        "initial_decision_fingerprint": exact_artifact.get("initial_decision_fingerprint") if pair_valid else None,
        "exact_artifact_path": exact_artifact_path,
        "greedy_artifact_path": greedy_artifact_path,
        "exact_artifact_sha256": exact_artifact_sha256,
        "greedy_artifact_sha256": greedy_artifact_sha256,
        "outcome_comparison_performed": pair_valid,
        "runtime_interpretation": [
            "Both solvers run on every decision and exact is called before greedy.",
            "Total decision and episode wall time include both solvers and cannot rank assignment speed.",
            "Separate solver latencies are descriptive and may contain ordering, cache, and warm-up bias.",
            "No latency superiority claim is made.",
        ],
        "scientific_limitations": [
            "This is one fixed-seed pair, not a multi-seed or statistical evaluation.",
            "Fingerprint equality covers eight project-visible tensors, not every hidden vendor state.",
            "Exact tied-optimum selection is implementation-defined.",
            "The fixed process order exact then greedy is not counterbalanced.",
            "Later counterfactual gaps are trajectory-specific and not causal cross-run comparisons.",
            "No superiority, generalization, significance, or learned-policy claim is supported.",
        ],
    }
    if pair_valid:
        exact_outcome = exact_artifact["realized_episode_summary"]
        greedy_outcome = greedy_artifact["realized_episode_summary"]
        result.update(
            {
                "exact_outcome": exact_outcome,
                "greedy_outcome": greedy_outcome,
                "realized_outcome_differences": _outcome_differences(exact_outcome, greedy_outcome),
                "initial_assignment_comparison": {
                    "exact_selected_matching_columns": exact_first["counterfactual_exact_selected_matching_columns"],
                    "greedy_selected_matching_columns": exact_first["counterfactual_greedy_selected_matching_columns"],
                    "exact_assignment_utility": exact_first["exact_assignment_utility"],
                    "greedy_assignment_utility": exact_first["greedy_assignment_utility"],
                    "exact_minus_greedy_utility": exact_first["exact_minus_greedy_utility"],
                    "assignment_difference_count": exact_first["exact_greedy_assignment_difference_count"],
                    "utilities_tied": exact_first["exact_greedy_utilities_tied"],
                    "cross_artifact_tolerance": tolerance,
                },
                "counterfactual_summary_by_run": {
                    "exact_executed_trajectory": exact_artifact["paired_assignment_summary"],
                    "greedy_executed_trajectory": greedy_artifact["paired_assignment_summary"],
                    "interpretation": "Each summary is conditional on its own executed trajectory; after divergence, later matching problems are not directly paired causal observations.",
                },
            }
        )
    result = _plain(result)
    json.dumps(result, sort_keys=True, allow_nan=False)
    return result


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


__all__ = [
    "COMPARISON_SCHEMA_VERSION",
    "EXPECTED_EXPERIMENT_ID",
    "EXPECTED_RUN_POSITION",
    "PairedQualificationArtifactError",
    "PairedQualificationConfigError",
    "PairedQualificationError",
    "PairedQualificationMismatchError",
    "SCHEMA_VERSION",
    "StrategyRunQualificationConfig",
    "atomic_write_json",
    "build_pair_comparison",
    "serialize_strategy_run",
    "sha256_file",
]
