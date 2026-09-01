"""Pure TASK-016A comparator for the fourteen persisted reset diagnostics."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
from types import ModuleType


ROOT = Path(__file__).resolve().parents[2]
AUDIT_MODULE = (
    ROOT / "isaac_marl" / "isaac_marl" / "training" / "candidate_availability_audit.py"
)
FAILED_IDS = ("TR102", "TR108", "TR150", "TR196", "TR224", "VA048", "VA056")
CPU_REVIEW_HYPOTHESIS = {
    "TR102": [0, 32, 28, 6],
    "TR108": [21, 0, 0, 32],
    "TR150": [0, 32, 32, 12],
    "TR196": [30, 0, 31, 20],
    "TR224": [32, 3, 29, 0],
    "VA048": [7, 32, 0, 32],
    "VA056": [30, 0, 9, 25],
}
DIAGNOSIS_JSON = (
    ROOT / "docs" / "research" / "audits"
    / "TASK-016A_CANDIDATE_AVAILABILITY_DIAGNOSIS.json"
)
DIAGNOSIS_MARKDOWN = DIAGNOSIS_JSON.with_suffix(".md")
REPAIR_JSON = DIAGNOSIS_JSON.with_name("TASK-016A_SPLIT_REPAIR_CONTRACT.json")


def _load_audit_module() -> ModuleType:
    name = "task016a_pure_candidate_availability_audit"
    spec = importlib.util.spec_from_file_location(name, AUDIT_MODULE)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"could not load pure audit module: {AUDIT_MODULE}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _canonical_sha256(payload: object) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _atomic_write_text(path: Path, content: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    if path.exists() or temporary.exists():
        raise RuntimeError(f"immutable output path must be absent: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        temporary.write_text(content, encoding="utf-8", newline="\n")
        os.replace(temporary, path)
    except BaseException:
        if temporary.exists():
            temporary.unlink()
        raise


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--captures", required=True)
    return parser.parse_args()


def _source_semantics() -> dict[str, object]:
    return {
        "line_references": {
            "candidate_refresh": "environment/rrt_marl/marl_explore/env.py:74-96",
            "global_frontier_detection": "environment/rrt_marl/marl_explore/frontier.py:20-32",
            "per_robot_planner_cost": [
                "environment/rrt_marl/marl_explore/env.py:83-96",
                "environment/rrt_marl/marl_explore/planner.py:83-138",
            ],
            "action_mask_real_reach_not_banned": "environment/rrt_marl/marl_explore/env.py:104-113",
            "reset_ban_initialization": "environment/rrt_marl/marl_explore/env.py:55-71",
            "idle_always_valid": "environment/rrt_marl/marl_explore/env.py:104-113",
            "candidate_mask_returned_by_get_obs": "environment/rrt_marl/marl_explore/env.py:376-427",
            "K_MAX_GOAL_COST_frontier_cluster": "environment/rrt_marl/marl_explore/config.py:70-80",
        },
        "distinctions": {
            "ground_truth_reachable_component": (
                "A map-level connected component persisted by the controlled cache path; "
                "it is not the per-candidate action mask."
            ),
            "initial_belief_space_path_reachability": (
                "Per robot and candidate, planner cost is finite below MAX_GOAL_COST and "
                "becomes candidate source feature 4."
            ),
            "global_frontier_slot_representation": (
                "Frontier clusters generate a shared K-slot coordinate/real-candidate axis."
            ),
            "robot_specific_action_validity": (
                "Each real-candidate edge is real & reachable & not_banned; IDLE is separately valid."
            ),
        },
    }


def _capture_summary(item: object, path: Path) -> dict[str, object]:
    payload = item.payload
    return {
        "capture_id": item.capture_id,
        "path": path.relative_to(ROOT).as_posix(),
        "artifact_sha256": _sha256(path),
        "artifact_bytes": path.stat().st_size,
        "scenario_sha256": item.scenario_sha256,
        "split": item.split,
        "stratum": item.stratum,
        "candidate_contract_passed": item.candidate_contract_passed,
        "candidate_contract_failure_reasons": list(item.candidate_contract_failure_reasons),
        "candidate_slot_count": item.candidate_slot_count,
        "real_candidate_slot_count": item.real_candidate_slot_count,
        "candidate_valid_edge_count": item.candidate_valid_edge_count,
        "valid_candidate_count_per_robot": list(item.valid_candidate_count_per_robot),
        "reachable_candidate_count_per_robot": list(item.reachable_candidate_count_per_robot),
        "unreachable_real_candidate_count_per_robot": list(
            item.unreachable_real_candidate_count_per_robot
        ),
        "zero_valid_robot_indices": list(item.zero_valid_robot_indices),
        "zero_reachable_robot_indices": list(item.zero_reachable_robot_indices),
        "candidate_valid_for_any_robot_count": payload["candidate_valid_for_any_robot_count"],
        "candidate_valid_for_all_robots_count": payload["candidate_valid_for_all_robots_count"],
        "per_candidate_valid_robot_count_histogram": payload[
            "per_candidate_valid_robot_count_histogram"
        ],
        "per_candidate_reachable_robot_count_histogram": payload[
            "per_candidate_reachable_robot_count_histogram"
        ],
        "normalized_path_cost_per_robot": payload["normalized_path_cost_per_robot"],
        "candidate_information_gain": payload["candidate_information_gain"],
        "candidate_openness": payload["candidate_openness"],
        "valid_mask_equals_real_and_reachable": item.valid_mask_equals_real_and_reachable,
        "reset_ban_state_consistent": item.reset_ban_state_consistent,
        "reachable_cache_sha256": item.reachable_tensor_sha256,
        "reachable_area_m2": item.reachable_area_m2,
        "initial_decision_fingerprint": item.initial_decision_fingerprint,
        "field_fingerprints": dict(item.field_fingerprints),
    }


def _markdown(payload: dict[str, object]) -> str:
    lines = [
        "# TASK-016A Candidate Availability Diagnosis",
        "",
        f"Verdict: `{payload['verdict']}`",
        "",
        "## Scope and protocol",
        "",
        "This report compares two fresh-process CUDA reset-only captures for each of the "
        "seven TASK-016 failures. Each process constructed one environment, used the "
        "constructor's single reset, called project `get_obs()` once, and called external "
        "`step()` zero times. A failed candidate-availability contract was retained as evidence.",
        "",
        "## Source-backed candidate-mask semantics",
        "",
        "- Candidate refresh: `environment/rrt_marl/marl_explore/env.py:74-96`.",
        "- Global frontier detection: `environment/rrt_marl/marl_explore/frontier.py:20-32`.",
        "- Per-robot planner cost: `environment/rrt_marl/marl_explore/env.py:83-96` and "
        "`environment/rrt_marl/marl_explore/planner.py:83-138`.",
        "- Action mask (`real & reach & not_banned`) and always-valid IDLE: "
        "`environment/rrt_marl/marl_explore/env.py:104-113`.",
        "- Reset ban initialization and candidate refresh: "
        "`environment/rrt_marl/marl_explore/env.py:55-71`.",
        "- Candidate mask returned by `get_obs()`: "
        "`environment/rrt_marl/marl_explore/env.py:376-427`.",
        "- `K`, `MAX_GOAL_COST`, and frontier-cluster configuration: "
        "`environment/rrt_marl/marl_explore/config.py:70-80`.",
        "",
        "The ground-truth reachable component is the map-level connected component cached "
        "by the vendor runtime. Initial belief-space path reachability is a per-robot, "
        "per-candidate planner result bounded by `MAX_GOAL_COST`. Global frontier detection "
        "creates the shared K-slot representation. Robot-specific action validity then "
        "combines `real & reach & not_banned`; IDLE is outside that real-candidate prefix.",
        "",
        "## Per-scenario evidence",
        "",
        "| Scenario | Slots | Valid per robot | Reachable per robot | Zero-valid robots | CPU hypothesis | Repeated |",
        "|---|---:|---|---|---|---|---|",
    ]
    captures = payload["captures"]
    comparisons = {item["scenario_id"]: item for item in payload["comparisons"]}
    hypotheses = payload["cpu_review_hypothesis_comparison"]
    for scenario_id in FAILED_IDS:
        item = captures[f"{scenario_id}-a"]
        repeated = comparisons[scenario_id]["reproducible"]
        cpu_match = hypotheses[scenario_id]["exact_match"]
        lines.append(
            f"| {scenario_id} | {item['candidate_slot_count']} | "
            f"{item['valid_candidate_count_per_robot']} | "
            f"{item['reachable_candidate_count_per_robot']} | "
            f"{item['zero_valid_robot_indices']} | {cpu_match} | {repeated} |"
        )
    lines.extend([
        "",
        "All seven a/b comparisons apply scenario, complete/field fingerprint, candidate "
        "count, candidate-table, reachable-cache, protocol, code-hash, and map-hash gates. "
        "The JSON companion contains every gate result and both capture summaries.",
        "",
        "## Interpretation",
        "",
        "The verdict distinguishes a shared-slot generation failure from robot-specific "
        "planner reachability starvation. It does not evaluate policy quality, rewards, "
        "training outcomes, or episode behavior. Candidate availability at reset is only a "
        "future split-eligibility gate.",
        "",
        "## Frozen future repair",
        "",
        "The v1 split remains immutable historical `PARTIAL` evidence. The separately "
        "persisted repair contract proposes `POHANG-SPAWN-TRAIN-VAL-V2`, replaces only the "
        "seven diagnosed IDs with training medium/dispersed and validation dispersed quotas "
        "of 3/2/2, preserves the other 293 scenarios, and forbids policy-outcome selection. "
        "TASK-016A creates no v2 split and selects no replacement.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    args = _args()
    if not sys.dont_write_bytecode or os.environ.get("PYTHONDONTWRITEBYTECODE") != "1":
        raise RuntimeError("comparator requires python -B and PYTHONDONTWRITEBYTECODE=1")
    capture_root = Path(args.captures).resolve(strict=True)
    audit = _load_audit_module()
    paths = {
        f"{scenario_id}-{suffix}": capture_root / f"{scenario_id}-{suffix}.json"
        for scenario_id in FAILED_IDS for suffix in ("a", "b")
    }
    existing_json = sorted(path.name for path in capture_root.glob("*.json"))
    expected_json = sorted(path.name for path in paths.values())
    if existing_json != expected_json:
        raise RuntimeError(
            f"capture directory must contain exactly fourteen expected files; "
            f"expected={expected_json}, found={existing_json}"
        )
    raw = {capture_id: audit.strict_load_json(path) for capture_id, path in paths.items()}
    diagnostics = {
        capture_id: audit.validate_scenario_diagnostic(payload)
        for capture_id, payload in raw.items()
    }
    summary = audit.diagnose_candidate_availability(list(raw.values()))
    comparisons = []
    for item in summary.comparisons:
        comparison = asdict(item)
        comparison["mismatches"] = list(comparison["mismatches"])
        comparisons.append(comparison)
    cpu_comparison = {}
    for scenario_id in FAILED_IDS:
        measured = list(diagnostics[f"{scenario_id}-a"].valid_candidate_count_per_robot)
        expected = CPU_REVIEW_HYPOTHESIS[scenario_id]
        cpu_comparison[scenario_id] = {
            "hypothesized_valid_candidate_count_per_robot": expected,
            "measured_valid_candidate_count_per_robot": measured,
            "exact_match": measured == expected,
            "signed_difference": [measured[index] - expected[index] for index in range(4)],
        }
    diagnosis_base = {
        "schema_version": audit.DIAGNOSIS_SCHEMA_VERSION,
        "task_id": "TASK-016A",
        "verdict": summary.verdict,
        "scenario_count": summary.scenario_count,
        "capture_count": summary.capture_count,
        "failed_scenario_ids": list(FAILED_IDS),
        "captures": {
            capture_id: _capture_summary(diagnostics[capture_id], paths[capture_id])
            for capture_id in paths
        },
        "comparisons": comparisons,
        "zero_valid_robot_indices": {
            key: list(value) for key, value in summary.zero_valid_robot_indices.items()
        },
        "zero_reachable_robot_indices": {
            key: list(value) for key, value in summary.zero_reachable_robot_indices.items()
        },
        "candidate_contract_failure_reasons": {
            key: list(value)
            for key, value in summary.candidate_contract_failure_reasons.items()
        },
        "cpu_review_hypothesis_comparison": cpu_comparison,
        "source_semantics": _source_semantics(),
        "failures": list(summary.failures),
        "scope": {
            "environment_constructions": 14,
            "constructor_internal_resets": 14,
            "explicit_resets": 0,
            "project_get_obs_calls": 14,
            "external_steps": 0,
            "policy_episodes": 0,
            "model_inferences": 0,
            "training_runs": 0,
            "v2_split_created": False,
            "replacement_selected": False,
        },
    }
    diagnosis = dict(diagnosis_base)
    diagnosis["diagnosis_canonical_sha256"] = _canonical_sha256(diagnosis_base)
    if summary.verdict != "CONFIRMED_PER_ROBOT_REACHABILITY_STARVATION":
        raise RuntimeError(
            f"verdict {summary.verdict} does not authorize the frozen 3/2/2 repair contract"
        )
    repair = audit.repair_contract_to_artifact(
        audit.build_frozen_repair_contract(summary.verdict)
    )
    audit.atomic_write_json(DIAGNOSIS_JSON, diagnosis)
    audit.atomic_write_json(REPAIR_JSON, repair)
    _atomic_write_text(DIAGNOSIS_MARKDOWN, _markdown(diagnosis))
    print(json.dumps({
        "status": "PASS",
        "verdict": summary.verdict,
        "scenario_count": summary.scenario_count,
        "capture_count": summary.capture_count,
        "reproducible_pair_count": sum(item.reproducible for item in summary.comparisons),
        "cpu_hypothesis_exact_match_count": sum(
            item["exact_match"] for item in cpu_comparison.values()
        ),
        "diagnosis_json": DIAGNOSIS_JSON.relative_to(ROOT).as_posix(),
        "diagnosis_json_sha256": _sha256(DIAGNOSIS_JSON),
        "diagnosis_markdown": DIAGNOSIS_MARKDOWN.relative_to(ROOT).as_posix(),
        "diagnosis_markdown_sha256": _sha256(DIAGNOSIS_MARKDOWN),
        "repair_contract": REPAIR_JSON.relative_to(ROOT).as_posix(),
        "repair_contract_sha256": _sha256(REPAIR_JSON),
        "repair_contract_canonical_sha256": repair["contract_sha256"],
    }, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
