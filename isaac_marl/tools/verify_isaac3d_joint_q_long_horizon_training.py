"""Independently verify one persisted TERRA-059 long-horizon physical run."""
from __future__ import annotations

import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import sys
from typing import Any


RUN_PREFIX = "TERRA-059_"
DOUBLE_DQN_RUN_PREFIX = "TERRA-072_"
IDEAL_PATH_RUN_PREFIX = "TERRA-078_"
ALL_ROOM_RUN_PREFIX = "TERRA-085_"
RUN_PREFIXES = (RUN_PREFIX, DOUBLE_DQN_RUN_PREFIX, IDEAL_PATH_RUN_PREFIX, ALL_ROOM_RUN_PREFIX)
SUCCESS_COVERAGE = 0.99
EPISODE_HORIZON_S = 96.0
MAX_DECISIONS = 12
MIN_VALIDATION_MEAN_COVERAGE = 0.80
TRAIN_SCENARIOS = 240
VALIDATION_SCENARIOS = 60
WARMUP_TRANSITIONS = 16


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant {value}")


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=_reject_constant)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line, parse_constant=_reject_constant)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _model_sha256(state_dict: dict[str, Any]) -> str:
    digest = hashlib.sha256(b"isaac3d-central-joint-q-state-v1\0")
    for name, tensor in sorted(state_dict.items()):
        digest.update(name.encode("utf-8") + b"\0")
        array = tensor.detach().to("cpu").contiguous().numpy()
        digest.update(str(array.dtype).encode("ascii") + b"\0")
        digest.update(json.dumps(list(array.shape)).encode("ascii") + b"\0")
        digest.update(array.tobytes())
    return digest.hexdigest()


def _reward_is_conserved(row: dict[str, Any]) -> bool:
    return math.isclose(
        float(row["reward_sum_m2"]),
        float(row["team_area_reward_m2"]),
        rel_tol=1e-6,
        abs_tol=1e-6,
    )


def _verify_manifest(root: Path, manifest: dict[str, Any], errors: list[str]) -> None:
    for name, record in manifest.get("artifacts", {}).items():
        path = root / name
        if (
            not path.is_file()
            or _sha256(path) != record.get("sha256")
            or path.stat().st_size != record.get("bytes")
        ):
            errors.append(f"manifest mismatch: {root.name}/{name}")


def _episode_key(row: dict[str, Any]) -> str:
    scenario_id = str(row.get("scenario_id"))
    training_epoch = row.get("training_epoch")
    return (
        scenario_id
        if training_epoch is None
        else f"{scenario_id}@training_epoch={int(training_epoch)}"
    )


def _group_decisions(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[_episode_key(row)].append(row)
    return dict(grouped)


def _verify_episode_lifecycle(
    decisions: list[dict[str, Any]],
    episodes: list[dict[str, Any]],
    *,
    label: str,
    errors: list[str],
    all_room: bool = False,
) -> None:
    grouped = _group_decisions(decisions)
    if set(grouped) != {_episode_key(row) for row in episodes}:
        errors.append(f"{label} episode/decision scenario IDs differ")
        return
    for episode in episodes:
        scenario_id = _episode_key(episode)
        rows = grouped.get(scenario_id, [])
        if not rows or len(rows) > MAX_DECISIONS:
            errors.append(f"{label}/{scenario_id} invalid decision count")
            continue
        if [row.get("decision_index") for row in rows] != list(range(len(rows))):
            errors.append(f"{label}/{scenario_id} decision indices are not contiguous")
        if int(episode.get("episode_decisions", -1)) != len(rows):
            errors.append(f"{label}/{scenario_id} episode decision count mismatch")
        for row in rows[:-1]:
            if row.get("terminated") is not False or row.get("truncated") is not False:
                errors.append(f"{label}/{scenario_id} preterminal row has terminal flag")
            if row.get("end_reason") is not None:
                errors.append(f"{label}/{scenario_id} preterminal row has end reason")
        elapsed = [float(row.get("episode_elapsed_s", -1.0)) for row in rows]
        fractions = [float(row.get("episode_elapsed_fraction", -1.0)) for row in rows]
        if any(after + 1e-9 < before for before, after in zip(elapsed, elapsed[1:])):
            errors.append(f"{label}/{scenario_id} elapsed time is not monotonic")
        if any(
            not math.isclose(fraction, min(time_s / EPISODE_HORIZON_S, 1.0), abs_tol=1e-8)
            for time_s, fraction in zip(elapsed, fractions)
        ):
            errors.append(f"{label}/{scenario_id} elapsed fraction is not physical-time based")
        last = rows[-1]
        terminated = last.get("terminated") is True
        truncated = last.get("truncated") is True
        reason = last.get("end_reason")
        coverage = float(last.get("coverage_after", -1.0))
        final_room = last.get("room_coverage_after") if all_room else None
        room_success = bool(
            isinstance(final_room, dict)
            and final_room.get("all_rooms_at_threshold") is True
            and float(final_room.get("minimum_coverage", -1.0)) >= SUCCESS_COVERAGE
        ) if all_room else True
        success_reason = "all_rooms_coverage_success" if all_room else "coverage_success"
        if terminated == truncated:
            errors.append(f"{label}/{scenario_id} terminal flags are not exclusive")
        if terminated and (
            reason != success_reason or coverage < SUCCESS_COVERAGE or not room_success
        ):
            errors.append(f"{label}/{scenario_id} invalid coverage success")
        if truncated:
            success_reached = coverage >= SUCCESS_COVERAGE and room_success
            if success_reached or reason not in {"time_limit", "decision_limit"}:
                errors.append(f"{label}/{scenario_id} invalid truncation")
            if reason == "time_limit" and elapsed[-1] + 1e-8 < EPISODE_HORIZON_S:
                errors.append(f"{label}/{scenario_id} early time-limit truncation")
            if reason == "decision_limit" and len(rows) != MAX_DECISIONS:
                errors.append(f"{label}/{scenario_id} early decision-limit truncation")
        if any(
            float(row.get("coverage_after", -1.0)) >= SUCCESS_COVERAGE
            and (
                not all_room
                or (
                    isinstance(row.get("room_coverage_after"), dict)
                    and row["room_coverage_after"].get("all_rooms_at_threshold") is True
                )
            )
            and row.get("terminated") is not True
            for row in rows
        ):
            errors.append(f"{label}/{scenario_id} missed 0.99 success boundary")
        if not math.isclose(
            float(episode.get("final_coverage", -1.0)), coverage, abs_tol=1e-12
        ):
            errors.append(f"{label}/{scenario_id} terminal coverage mismatch")
        if episode.get("end_reason") != reason:
            errors.append(f"{label}/{scenario_id} end reason mismatch")


def _verify_room_coverage_rows(
    decisions: list[dict[str, Any]],
    episodes: list[dict[str, Any]],
    *,
    label: str,
    errors: list[str],
) -> None:
    grouped = _group_decisions(decisions)

    def validate(payload: Any, prefix: str) -> tuple[list[float], float] | None:
        if not isinstance(payload, dict):
            errors.append(f"{prefix} room coverage payload missing")
            return None
        try:
            ids = [str(value) for value in payload["room_ids"]]
            names = [str(value) for value in payload["room_names"]]
            known = [int(value) for value in payload["known_free_cells"]]
            total = [int(value) for value in payload["total_cells"]]
            coverage = [float(value) for value in payload["coverage"]]
            minimum = float(payload["minimum_coverage"])
            rooms_at = int(payload["rooms_at_threshold"])
            threshold = float(payload["threshold"])
            score = float(payload["balanced_score_m2"])
        except (KeyError, TypeError, ValueError):
            errors.append(f"{prefix} room coverage payload malformed")
            return None
        if not all(len(values) == 8 for values in (ids, names, known, total, coverage)):
            errors.append(f"{prefix} room coverage does not have eight regions")
            return None
        if len(set(ids)) != 8 or any(value <= 0 for value in total) or sum(total) != 22268:
            errors.append(f"{prefix} room identity/denominator mismatch")
        expected = [value / denominator for value, denominator in zip(known, total)]
        if any(
            value < 0 or value > denominator
            for value, denominator in zip(known, total)
        ) or any(
            not math.isclose(a, b, abs_tol=1e-12) for a, b in zip(coverage, expected)
        ):
            errors.append(f"{prefix} room coverage arithmetic mismatch")
        expected_min = min(coverage)
        expected_rooms_at = sum(value >= SUCCESS_COVERAGE for value in coverage)
        expected_score = 222.68 * sum(coverage) / 8.0
        if (
            not math.isclose(threshold, SUCCESS_COVERAGE, abs_tol=1e-12)
            or not math.isclose(minimum, expected_min, abs_tol=1e-12)
            or rooms_at != expected_rooms_at
            or payload.get("all_rooms_at_threshold") is not (expected_rooms_at == 8)
            or not math.isclose(score, expected_score, abs_tol=1e-9)
        ):
            errors.append(f"{prefix} room summary arithmetic mismatch")
        return coverage, score

    episode_by_id = {_episode_key(row): row for row in episodes}
    for scenario_id, rows in grouped.items():
        prior_after = None
        for row in rows:
            prefix = f"{label}/{scenario_id}/{row.get('decision_index')}"
            before = validate(row.get("room_coverage_before"), f"{prefix}/before")
            after = validate(row.get("room_coverage_after"), f"{prefix}/after")
            if before is None or after is None:
                continue
            if prior_after is not None and any(
                not math.isclose(a, b, abs_tol=1e-12)
                for a, b in zip(prior_after[0], before[0])
            ):
                errors.append(f"{prefix} room coverage continuity mismatch")
            if not math.isclose(
                float(row.get("coverage_objective_score_before_m2", math.nan)),
                before[1], abs_tol=1e-9,
            ) or not math.isclose(
                float(row.get("coverage_objective_score_after_m2", math.nan)),
                after[1], abs_tol=1e-9,
            ):
                errors.append(f"{prefix} balanced objective score mismatch")
            if not math.isclose(
                float(row.get("team_area_reward_m2", math.nan)),
                after[1] - before[1], abs_tol=1e-6,
            ):
                errors.append(f"{prefix} balanced objective reward mismatch")
            prior_after = after
        episode = episode_by_id.get(scenario_id)
        if episode is not None and rows:
            if episode.get("initial_room_coverage") != rows[0].get("room_coverage_before"):
                errors.append(f"{label}/{scenario_id} initial room coverage mismatch")
            if episode.get("final_room_coverage") != rows[-1].get("room_coverage_after"):
                errors.append(f"{label}/{scenario_id} final room coverage mismatch")


def _verify_ideal_motion_rows(
    decisions: list[dict[str, Any]],
    episodes: list[dict[str, Any]],
    *,
    speed_mps: float,
    label: str,
    errors: list[str],
) -> None:
    if not math.isfinite(float(speed_mps)) or float(speed_mps) <= 0.0:
        errors.append("ideal path speed is not finite and positive")
        return
    grouped = _group_decisions(decisions)
    episode_by_id = {_episode_key(row): row for row in episodes}
    for row in decisions:
        scenario_id = _episode_key(row)
        prefix = f"{label}/{scenario_id}/{row.get('decision_index')}"
        if row.get("motion_model") != "ideal_bfs_path_speed":
            errors.append(f"{prefix} motion model mismatch")
            continue
        if not math.isclose(
            float(row.get("ideal_path_speed_mps", math.nan)), float(speed_mps), abs_tol=1e-12
        ):
            errors.append(f"{prefix} speed mismatch")
        try:
            lengths = [float(value) for value in row["path_length_m"]]
            travelled = [float(value) for value in row["path_distance_travelled_m"]]
            travel_time = [float(value) for value in row["path_travel_time_s"]]
            displacement = [float(value) for value in row["euclidean_pose_displacement_m"]]
            statuses = [str(value) for value in row["option_status"]]
            duration = float(row["option_duration_s"])
        except (KeyError, TypeError, ValueError):
            errors.append(f"{prefix} ideal motion telemetry is malformed")
            continue
        arrays = (lengths, travelled, travel_time, displacement, statuses)
        if any(len(values) != 4 for values in arrays):
            errors.append(f"{prefix} ideal motion telemetry does not have four robots")
            continue
        numeric = (*lengths, *travelled, *travel_time, *displacement, duration)
        if not all(math.isfinite(value) for value in numeric) or any(
            value < 0.0 for value in numeric
        ):
            errors.append(f"{prefix} ideal motion telemetry is non-finite or negative")
        if any(after > before + 1e-8 for before, after in zip(lengths, travelled)):
            errors.append(f"{prefix} travelled distance exceeds path length")
        if any(after > before + 1e-8 for before, after in zip(travelled, displacement)):
            errors.append(f"{prefix} pose displacement exceeds charged path distance")
        if any(
            not math.isclose(time_s, distance / speed_mps, abs_tol=1e-8)
            for time_s, distance in zip(travel_time, travelled)
        ):
            errors.append(f"{prefix} path distance/time/speed mismatch")
        if not math.isclose(duration, max(travel_time, default=0.0), abs_tol=1e-8):
            errors.append(f"{prefix} simultaneous option duration mismatch")
        for length, distance, status in zip(lengths, travelled, statuses):
            if status == "idle" and (length > 1e-9 or distance > 1e-9):
                errors.append(f"{prefix} IDLE robot has charged motion")
            elif status == "arrived" and not math.isclose(length, distance, abs_tol=1e-8):
                errors.append(f"{prefix} ARRIVED robot did not complete its path")
            elif status == "timed_out" and not distance + 1e-8 < length:
                errors.append(f"{prefix} horizon-limited robot is not path-limited")
            elif status not in {"idle", "arrived", "timed_out"}:
                errors.append(f"{prefix} invalid ideal motion status {status!r}")
        if row.get("control_intervals") != 0 or row.get("nonzero_wheel_target") is not False:
            errors.append(f"{prefix} ideal motion used physical control")
        if float(row.get("max_control_displacement_m", math.nan)) != 0.0:
            errors.append(f"{prefix} ideal motion reports physical control displacement")
        if (
            row.get("selected_path_unknown_cells") != 0
            or row.get("selected_path_occupied_cells") != 0
        ):
            errors.append(f"{prefix} selected path contains illegal cells")
        if row.get("ideal_pose_update_applied") is not any(value > 1e-12 for value in travelled):
            errors.append(f"{prefix} pose-update flag mismatch")
    for scenario_id, rows in grouped.items():
        episode = episode_by_id.get(scenario_id)
        if episode is None:
            continue
        charged = [
            sum(float(row["path_distance_travelled_m"][robot]) for row in rows)
            for robot in range(4)
        ]
        persisted = [float(value) for value in episode.get("cumulative_distance_m", [])]
        if len(persisted) != 4 or any(
            not math.isclose(a, b, abs_tol=1e-8) for a, b in zip(charged, persisted)
        ):
            errors.append(f"{label}/{scenario_id} cumulative ideal path distance mismatch")


def verify(
    run_root: Path,
    validation_root: Path,
    *,
    repository_root: Path | None = None,
) -> dict[str, Any]:
    import torch

    run_required = (
        "asset_contract.json", "checkpoint.pt", "config.json", "manifest.json",
        "progress.json", "summary.json", "training_decisions.jsonl",
        "training_episodes.jsonl", "updates.jsonl",
    )
    validation_required = (
        "asset_contract.json", "manifest.json", "summary.json",
        "validation_decisions.jsonl", "validation_episodes.jsonl",
    )
    missing = [str(run_root / name) for name in run_required if not (run_root / name).is_file()]
    missing += [
        str(validation_root / name)
        for name in validation_required
        if not (validation_root / name).is_file()
    ]
    if missing:
        raise ValueError(f"missing artifacts: {missing}")

    config = _load_json(run_root / "config.json")
    summary = _load_json(run_root / "summary.json")
    validation_summary = _load_json(validation_root / "summary.json")
    train_decisions = _load_jsonl(run_root / "training_decisions.jsonl")
    train_episodes = _load_jsonl(run_root / "training_episodes.jsonl")
    updates = _load_jsonl(run_root / "updates.jsonl")
    validation_decisions = _load_jsonl(validation_root / "validation_decisions.jsonl")
    validation_episodes = _load_jsonl(validation_root / "validation_episodes.jsonl")
    errors: list[str] = []
    run_id = str(config.get("run_id", ""))
    all_room = run_id.startswith(ALL_ROOM_RUN_PREFIX)
    ideal_path = run_id.startswith((IDEAL_PATH_RUN_PREFIX, ALL_ROOM_RUN_PREFIX))
    double_dqn = run_id.startswith(
        (DOUBLE_DQN_RUN_PREFIX, IDEAL_PATH_RUN_PREFIX, ALL_ROOM_RUN_PREFIX)
    )
    protocol_payload = config.get("protocol", {})
    raw_training_epochs = (
        protocol_payload.get("training_epochs", 1)
        if isinstance(protocol_payload, dict) else None
    )
    if (
        isinstance(raw_training_epochs, bool)
        or not isinstance(raw_training_epochs, int)
        or raw_training_epochs not in (1, 2)
    ):
        errors.append("training epoch count must be 1 or 2")
        training_epochs = 1
    else:
        training_epochs = raw_training_epochs
    if training_epochs != 1 and not all_room:
        errors.append("two training epochs are restricted to TERRA-085")
    expected_training_episodes = TRAIN_SCENARIOS * training_epochs
    if not isinstance(protocol_payload, dict) or any((
        protocol_payload.get("train_scenarios") != TRAIN_SCENARIOS,
        protocol_payload.get("validation_scenarios") != VALIDATION_SCENARIOS,
        protocol_payload.get("decisions_per_scenario") != MAX_DECISIONS,
        protocol_payload.get("epsilon_decay_transitions") != 2400,
        int(protocol_payload.get("replay_capacity", -1))
        != expected_training_episodes * MAX_DECISIONS,
    )):
        errors.append("long-horizon protocol count/schedule mismatch")

    if all_room:
        for path in (run_root / "room_partition.json", validation_root / "room_partition.json"):
            if not path.is_file():
                errors.append(f"missing all-room artifact: {path}")

    if not run_id.startswith(RUN_PREFIXES):
        errors.append("run ID is not an approved long-horizon run")
    expected_config_schema = (
        "terra085-double-dqn-all-room-ideal-path-training-config-v1"
        if all_room else (
            "terra078-double-dqn-ideal-path-training-config-v1"
            if ideal_path else (
            "terra072-double-dqn-long-horizon-training-config-v1"
            if double_dqn else "terra059-long-horizon-training-config-v1"
            )
        )
    )
    if config.get("schema_version") != expected_config_schema:
        errors.append("config schema mismatch")
    if all_room:
        expected_reward = (
            "team_equal-room-coverage-balanced-score-delta-m2_evenly_distributed_across_four_robots"
        )
        if config.get("reward_contract") != expected_reward:
            errors.append("all-room reward contract mismatch")
        contract = config.get("room_coverage_contract", {})
        run_annotation = run_root / "room_partition.json"
        validation_annotation = validation_root / "room_partition.json"
        if run_annotation.is_file() and validation_annotation.is_file():
            annotation_hash = _sha256(run_annotation)
            if (
                annotation_hash != _sha256(validation_annotation)
                or annotation_hash != contract.get("annotation_sha256")
            ):
                errors.append("all-room annotation copies/hash mismatch")
        if repository_root is not None and run_annotation.is_file():
            try:
                from isaac_marl.integrations.isaac3d_goal.occupancy_projection import (
                    load_validated_reachable_component,
                )
                from isaac_marl.integrations.isaac3d_goal.room_coverage import (
                    load_fixed_map_room_partition,
                )
                pgm = repository_root / "environment/rrt_marl/map_pohang_open.pgm"
                yaml = repository_root / "environment/rrt_marl/map_pohang_open.yaml"
                reachable = load_validated_reachable_component(
                    pgm, yaml, occupancy_cell=0.1, seed_world_xy=(-6.4, 0.0),
                    expected_shape=(180, 260), expected_denominator=22268,
                )
                partition = load_fixed_map_room_partition(
                    run_annotation,
                    reachable_mask=reachable,
                    map_pgm=pgm,
                    map_yaml=yaml,
                )
                expected_partition_contract = partition.contract_payload()
                if (
                    summary.get("room_coverage_contract") != expected_partition_contract
                    or validation_summary.get("room_coverage_contract")
                    != expected_partition_contract
                ):
                    errors.append("all-room generated partition contract mismatch")
            except Exception as exc:
                errors.append(f"all-room partition reconstruction failed: {type(exc).__name__}: {exc}")
    lifecycle = config.get("episode_lifecycle", {})
    expected_lifecycle = {
        "mode": (
            "all_rooms_coverage99_ideal_path_time" if all_room else (
                "coverage99_ideal_path_time" if ideal_path else "coverage99_physical_time"
            )
        ),
        "success_coverage": SUCCESS_COVERAGE,
        "episode_horizon_s": EPISODE_HORIZON_S,
        "max_decisions": MAX_DECISIONS,
        "option_timeout_s": None if ideal_path else 8.0,
        "success_precedes_resource_limit": True,
        "elapsed_fraction_source": (
            "ideal_path_distance_over_speed" if ideal_path else "physical_episode_elapsed_s"
        ),
        "minimum_validation_mean_coverage": (
            None if all_room else MIN_VALIDATION_MEAN_COVERAGE
        ),
        **({
            "minimum_validation_mean_minimum_room_coverage": MIN_VALIDATION_MEAN_COVERAGE,
        } if all_room else {}),
    }
    if lifecycle != expected_lifecycle:
        errors.append("episode lifecycle config mismatch")
    expected_summary_schema = (
        "terra085-isaac3d-double-dqn-all-room-ideal-path-long-horizon-v1"
        if all_room else (
            "terra078-isaac3d-double-dqn-ideal-path-long-horizon-v1"
            if ideal_path else (
            "terra072-isaac3d-exact-matching-double-dqn-long-horizon-v1"
            if double_dqn else "terra059-isaac3d-joint-q-long-horizon-v1"
            )
        )
    )
    expected_validation_schema = (
        "terra085-double-dqn-all-room-ideal-path-held-out-validation-v1"
        if all_room else (
            "terra078-double-dqn-ideal-path-held-out-validation-v1"
            if ideal_path else (
            "terra072-double-dqn-held-out-validation-v1"
            if double_dqn else "terra059-held-out-validation-v1"
            )
        )
    )
    if summary.get("schema_version") != expected_summary_schema:
        errors.append("summary schema mismatch")
    if validation_summary.get("schema_version") != expected_validation_schema:
        errors.append("validation summary schema mismatch")
    if double_dqn:
        expected_algorithm = {
            "name": "exact_matching_double_dqn",
            "target_estimator": "double_dqn",
            "next_matching_selector": "online",
            "next_matching_evaluator": "target",
            "assignment": "order_independent_exact_matching",
            "checkpoint_initialization": "fresh_seeded_model_no_checkpoint_load",
        }
        if config.get("algorithm") != expected_algorithm:
            errors.append("Double-DQN algorithm contract mismatch")
        if summary.get("algorithm") != expected_algorithm:
            errors.append("Double-DQN summary contract mismatch")
        trainer_config = config.get("trainer_config", {})
        if trainer_config.get("target_estimator") != "double_dqn":
            errors.append("Double-DQN target estimator is not configured")
        if trainer_config.get("model_id") != "FACTORIZED-MATCHING-DOUBLE-DQN-V1":
            errors.append("Double-DQN model ID mismatch")
    if ideal_path:
        motion = config.get("motion_model", {})
        speed_mps = float(motion.get("speed_mps", math.nan))
        expected_motion = {
            "name": "ideal_bfs_path_speed",
            "speed_mps": speed_mps,
            "path_source": "current_shared_merged_belief_reachable_free_4_neighbor_bfs",
            "execution": "optimal_kinematic_planar_pose_update",
            "simulated_time": "maximum_concurrent_travelled_path_distance_divided_by_speed",
            "wheel_pd_control": False,
            "wall_collisions": "ignored",
            "robot_collisions": "ignored",
            "navigation_root_pose_writes": True,
        }
        if not math.isfinite(speed_mps) or speed_mps <= 0.0 or motion != expected_motion:
            errors.append("ideal path motion config mismatch")
        if summary.get("motion_model") != expected_motion:
            errors.append("ideal path motion summary mismatch")
        if validation_summary.get("motion_model") != expected_motion:
            errors.append("ideal path validation motion mismatch")
    if summary.get("status") != "PASS" or validation_summary.get("status") != "PASS":
        errors.append("runner summaries are not PASS")
    if not summary.get("checks") or not all(summary["checks"].values()):
        errors.append("not every runner check passes")

    if (
        len(train_episodes) != expected_training_episodes
        or len(validation_episodes) != VALIDATION_SCENARIOS
    ):
        errors.append("episode counts mismatch")
    if not 0 < len(train_decisions) <= expected_training_episodes * MAX_DECISIONS:
        errors.append("training decision count outside long-horizon bounds")
    if not 0 < len(validation_decisions) <= VALIDATION_SCENARIOS * MAX_DECISIONS:
        errors.append("validation decision count outside long-horizon bounds")
    maximum_updates = int(config.get("trainer_config", {}).get("maximum_updates", -1))
    expected_updates = min(max(len(train_decisions) - WARMUP_TRANSITIONS + 1, 0), maximum_updates)
    if len(updates) != expected_updates:
        errors.append("optimizer update count mismatch")
    if [row.get("update_index") for row in updates] != list(range(1, len(updates) + 1)):
        errors.append("optimizer indices are not contiguous")

    train_ids = config.get("split", {}).get("training_scenario_ids", [])
    validation_ids = config.get("split", {}).get("validation_scenario_ids", [])
    expected_train_episode_ids = list(train_ids) * training_epochs
    persisted_train_episode_ids = config.get("split", {}).get(
        "training_episode_scenario_ids",
        list(train_ids) if training_epochs == 1 else None,
    )
    if persisted_train_episode_ids != expected_train_episode_ids:
        errors.append("expanded training episode order metadata mismatch")
    if [row.get("scenario_id") for row in train_episodes] != expected_train_episode_ids:
        errors.append("training episode order mismatch")
    if [row.get("scenario_id") for row in validation_episodes] != validation_ids:
        errors.append("validation episode order mismatch")
    if set(train_ids).intersection(validation_ids):
        errors.append("training/validation scenario overlap")
    epoch_telemetry_required = (
        training_epochs > 1
        or config.get("split", {}).get("training_epochs") is not None
    )
    if epoch_telemetry_required:
        expected_train_metadata = {
            (scenario_id, epoch): epoch * TRAIN_SCENARIOS + scenario_index
            for epoch in range(training_epochs)
            for scenario_index, scenario_id in enumerate(train_ids)
        }
        for row in train_episodes:
            key = (row.get("scenario_id"), row.get("training_epoch"))
            if row.get("split_episode_index") != expected_train_metadata.get(key):
                errors.append("training episode epoch/index telemetry mismatch")
                break
        for rows, label in ((train_decisions, "decision"), (updates, "optimizer")):
            if any(
                row.get("split_episode_index")
                != expected_train_metadata.get(
                    (row.get("scenario_id"), row.get("training_epoch"))
                )
                for row in rows
            ):
                errors.append(f"training {label} epoch/index telemetry mismatch")
        validation_index = {
            scenario_id: index for index, scenario_id in enumerate(validation_ids)
        }
        for rows, label in (
            (validation_episodes, "episode"),
            (validation_decisions, "decision"),
        ):
            if any(
                row.get("training_epoch") is not None
                or row.get("split_episode_index")
                != validation_index.get(row.get("scenario_id"))
                for row in rows
            ):
                errors.append(f"validation {label} split-index telemetry mismatch")

    _verify_episode_lifecycle(
        train_decisions, train_episodes, label="training", errors=errors,
        all_room=all_room,
    )
    _verify_episode_lifecycle(
        validation_decisions, validation_episodes, label="validation", errors=errors,
        all_room=all_room,
    )
    if all_room:
        _verify_room_coverage_rows(
            train_decisions, train_episodes, label="training", errors=errors,
        )
        _verify_room_coverage_rows(
            validation_decisions, validation_episodes, label="validation", errors=errors,
        )
    if ideal_path:
        _verify_ideal_motion_rows(
            train_decisions, train_episodes, speed_mps=speed_mps,
            label="training", errors=errors,
        )
        _verify_ideal_motion_rows(
            validation_decisions, validation_episodes, speed_mps=speed_mps,
            label="validation", errors=errors,
        )
        runtime_counts = summary.get("runtime_counts", {})
        counts = summary.get("counts", {})
        if (
            runtime_counts.get("isaac3d_physical_sessions") != 0
            or runtime_counts.get("isaac3d_ideal_path_sessions") != 1
            or int(runtime_counts.get("root_pose_teleports_during_navigation", 0)) <= 0
            or int(counts.get("ideal_navigation_pose_writes", 0))
            != int(runtime_counts.get("root_pose_teleports_during_navigation", -1))
            or int(counts.get("ideal_navigation_forward_updates", 0))
            != int(counts.get("ideal_navigation_batches", -1))
        ):
            errors.append("ideal path runtime counts mismatch")
    for label, rows in (("training", train_decisions), ("validation", validation_decisions)):
        if any(row.get("matching_valid") is not True for row in rows):
            errors.append(f"{label} contains invalid matching")
        if any(not _reward_is_conserved(row) for row in rows):
            errors.append(f"{label} reward conservation mismatch")
    if any(
        float(row.get("epsilon", -1.0)) != 0.0 or row.get("explored") is not False
        for row in validation_decisions
    ):
        errors.append("held-out validation is not greedy")
    finite_keys = (
        "loss", "td_error_mean", "td_error_abs_mean", "predicted_joint_q_mean",
        "td_target_mean", "next_max_joint_q_mean", "grad_norm_pre_clip", "grad_norm_post_clip",
    )
    if any(not math.isfinite(float(row[key])) for row in updates for key in finite_keys):
        errors.append("optimizer telemetry contains NaN/Inf")
    if double_dqn:
        if any(row.get("target_estimator") != "double_dqn" for row in updates):
            errors.append("optimizer telemetry does not prove Double DQN")
        if any(
            not math.isfinite(float(row.get("next_selector_joint_q_mean", math.nan)))
            for row in updates
        ):
            errors.append("Double-DQN selector telemetry contains NaN/Inf")
    if summary.get("validation_isolation") != {
        "optimizer_step_delta": 0,
        "replay_size_delta": 0,
        "transition_count_delta": 0,
    }:
        errors.append("validation isolation counts are nonzero")

    validation_coverages = [float(row["final_coverage"]) for row in validation_episodes]
    validation_mean = sum(validation_coverages) / len(validation_coverages)
    if not all_room and validation_mean < MIN_VALIDATION_MEAN_COVERAGE:
        errors.append("held-out mean coverage is below 0.80")
    persisted_mean = validation_summary.get("final_coverage", {}).get("mean")
    if not math.isclose(float(persisted_mean), validation_mean, abs_tol=1e-12):
        errors.append("held-out mean coverage mismatch")
    validation_mean_min_room_coverage = None
    if all_room:
        validation_min_room_coverages = [
            float(row.get("final_room_coverage", {}).get("minimum_coverage", math.nan))
            for row in validation_episodes
        ]
        validation_mean_min_room_coverage = sum(validation_min_room_coverages) / len(
            validation_min_room_coverages
        )
        if (
            not all(math.isfinite(value) for value in validation_min_room_coverages)
            or validation_mean_min_room_coverage < MIN_VALIDATION_MEAN_COVERAGE
        ):
            errors.append("held-out mean minimum-room coverage is below 0.80")
        persisted_min_room_mean = validation_summary.get(
            "final_minimum_room_coverage", {}
        ).get("mean")
        if not math.isclose(
            float(persisted_min_room_mean), validation_mean_min_room_coverage, abs_tol=1e-12
        ):
            errors.append("held-out mean minimum-room coverage mismatch")

    checkpoint = torch.load(run_root / "checkpoint.pt", map_location="cpu", weights_only=False)
    if double_dqn:
        if checkpoint.get("target_estimator") != "double_dqn":
            errors.append("checkpoint target estimator mismatch")
        if checkpoint.get("model_id") != "FACTORIZED-MATCHING-DOUBLE-DQN-V1":
            errors.append("checkpoint Double-DQN model ID mismatch")
    counts = checkpoint.get("counts", {})
    if (
        counts.get("updates") != len(updates)
        or counts.get("transitions_collected") != len(train_decisions)
        or counts.get("replay_size") != len(train_decisions)
    ):
        errors.append("checkpoint counts mismatch")
    checkpoint_state_sha256 = _model_sha256(checkpoint["online_state"])
    if checkpoint_state_sha256 != summary.get("final_model_sha256"):
        errors.append("checkpoint state mismatch")
    run_manifest = _load_json(run_root / "manifest.json")
    validation_manifest = _load_json(validation_root / "manifest.json")
    _verify_manifest(run_root, run_manifest, errors)
    _verify_manifest(validation_root, validation_manifest, errors)
    if all_room and (
        run_manifest.get("schema_version")
        != "terra085-double-dqn-all-room-ideal-path-training-manifest-v1"
        or validation_manifest.get("schema_version")
        != "terra085-double-dqn-all-room-ideal-path-validation-manifest-v1"
    ):
        errors.append("all-room manifest schema mismatch")

    return {
        "schema_version": (
            "terra085-all-room-long-horizon-verification-v1"
            if all_room else "terra059-long-horizon-verification-v1"
        ),
        "status": "PASS" if not errors else "FAILED",
        "errors": errors,
        "training_scenarios": len(train_episodes),
        "training_epochs": training_epochs,
        "training_transitions": len(train_decisions),
        "optimizer_updates": len(updates),
        "validation_scenarios": len(validation_episodes),
        "validation_decisions": len(validation_decisions),
        "validation_mean_coverage": validation_mean,
        "validation_mean_minimum_room_coverage": validation_mean_min_room_coverage,
        "validation_successes": sum(
            row.get("end_reason") == (
                "all_rooms_coverage_success" if all_room else "coverage_success"
            ) for row in validation_episodes
        ),
        "algorithm": "exact_matching_double_dqn" if double_dqn else "exact_matching_dqn",
        "motion_model": "ideal_bfs_path_speed" if ideal_path else "physical_bfs_lookahead_pd",
        "checkpoint_sha256": _sha256(run_root / "checkpoint.pt"),
        "checkpoint_state_sha256": checkpoint_state_sha256,
        "summary_sha256": _sha256(run_root / "summary.json"),
        "validation_summary_sha256": _sha256(validation_root / "summary.json"),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True)
    parser.add_argument("--run-root", required=True)
    parser.add_argument("--validation-root", required=True)
    args = parser.parse_args(argv)
    repository_root = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repository_root / "isaac_marl").resolve(strict=True)))
    result = verify(
        Path(args.run_root).resolve(strict=True),
        Path(args.validation_root).resolve(strict=True),
        repository_root=repository_root,
    )
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    return 0 if result["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
