"""Run the exact-matching joint-Q baseline on the fixed 240/60 Isaac split."""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import traceback
from typing import Any, TextIO

import numpy as np


LONG_HORIZON_RUN_PREFIX = "TERRA-059_"
DOUBLE_DQN_RUN_PREFIX = "TERRA-072_"
IDEAL_PATH_RUN_PREFIX = "TERRA-078_"
ALL_ROOM_RUN_PREFIX = "TERRA-085_"
LONG_HORIZON_MAX_DECISIONS = 12
LONG_HORIZON_SECONDS = 96.0
LONG_HORIZON_SUCCESS_COVERAGE = 0.99
LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE = 0.80


def _is_long_horizon_run(run_id: str) -> bool:
    return str(run_id).startswith(
        (
            LONG_HORIZON_RUN_PREFIX,
            DOUBLE_DQN_RUN_PREFIX,
            IDEAL_PATH_RUN_PREFIX,
            ALL_ROOM_RUN_PREFIX,
        )
    )


def _is_double_dqn_run(run_id: str) -> bool:
    return str(run_id).startswith(
        (DOUBLE_DQN_RUN_PREFIX, IDEAL_PATH_RUN_PREFIX, ALL_ROOM_RUN_PREFIX)
    )


def _is_ideal_path_run(run_id: str) -> bool:
    return str(run_id).startswith((IDEAL_PATH_RUN_PREFIX, ALL_ROOM_RUN_PREFIX))


def _is_all_room_run(run_id: str) -> bool:
    return str(run_id).startswith(ALL_ROOM_RUN_PREFIX)


def _physical_elapsed_fraction(elapsed_s: float, horizon_s: float) -> float:
    elapsed = float(elapsed_s)
    horizon = float(horizon_s)
    if not math.isfinite(elapsed) or elapsed < 0.0:
        raise ValueError("elapsed_s must be finite and non-negative")
    if not math.isfinite(horizon) or horizon <= 0.0:
        raise ValueError("horizon_s must be finite and positive")
    return min(max(elapsed / horizon, 0.0), 1.0)


def _episode_boundary(
    *,
    coverage: float,
    elapsed_s: float,
    decision_index: int,
    success_coverage: float = LONG_HORIZON_SUCCESS_COVERAGE,
    horizon_s: float = LONG_HORIZON_SECONDS,
    max_decisions: int = LONG_HORIZON_MAX_DECISIONS,
    room_coverages: tuple[float, ...] | list[float] | None = None,
    require_all_rooms: bool = False,
) -> tuple[bool, bool, str | None]:
    values = (float(coverage), float(elapsed_s), float(success_coverage), float(horizon_s))
    if not all(math.isfinite(value) for value in values):
        raise ValueError("episode boundary inputs must be finite")
    if not 0.0 < success_coverage <= 1.0 or elapsed_s < 0.0 or horizon_s <= 0.0:
        raise ValueError("invalid episode boundary threshold/time")
    if isinstance(decision_index, bool) or int(decision_index) < 0:
        raise ValueError("decision_index must be a non-negative integer")
    if isinstance(max_decisions, bool) or int(max_decisions) < 1:
        raise ValueError("max_decisions must be a positive integer")
    if require_all_rooms:
        if not room_coverages:
            raise ValueError("all-room boundary requires non-empty room_coverages")
        if not all(math.isfinite(float(value)) for value in room_coverages):
            raise ValueError("room coverages must be finite")
        all_rooms_reached = all(float(value) >= success_coverage for value in room_coverages)
    else:
        all_rooms_reached = True
    if coverage >= success_coverage and all_rooms_reached:
        return True, False, (
            "all_rooms_coverage_success" if require_all_rooms else "coverage_success"
        )
    if elapsed_s + 1e-9 >= horizon_s:
        return False, True, "time_limit"
    if int(decision_index) + 1 >= int(max_decisions):
        return False, True, "decision_limit"
    return False, False, None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "repository-root", "world-usd", "textured-world-usd", "locobot-usd",
        "stretch-usd", "map-pgm", "map-yaml", "split-json", "asset-contract-json",
        "run-root", "validation-root", "run-id",
    ):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--experiment-id", default="EXP-007")
    parser.add_argument("--device", required=True)
    parser.add_argument("--headless", action="store_true", required=True)
    parser.add_argument(
        "--motion-model", choices=("physical_pd", "ideal_path"), default="physical_pd"
    )
    parser.add_argument("--ideal-path-speed-mps", type=float, default=1.0)
    parser.add_argument("--room-partition-json")
    parser.add_argument("--training-epochs", type=int, default=1)
    return parser


def _jsonable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return _jsonable(value.tolist())
    if isinstance(value, np.generic):
        return _jsonable(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError("strict artifacts reject NaN/Inf")
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _write_json(path: Path, payload: Any, *, exclusive: bool = True) -> None:
    mode = "x" if exclusive else "w"
    with path.open(mode, encoding="utf-8", newline="\n") as stream:
        json.dump(_jsonable(payload), stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _atomic_json(path: Path, payload: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    _write_json(temporary, payload, exclusive=False)
    os.replace(temporary, path)


def _append(stream: TextIO, row: dict[str, Any]) -> None:
    stream.write(json.dumps(_jsonable(row), sort_keys=True, allow_nan=False) + "\n")
    stream.flush()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _model_sha256(model: Any) -> str:
    digest = hashlib.sha256(b"isaac3d-central-joint-q-state-v1\0")
    for name, tensor in sorted(model.state_dict().items()):
        digest.update(name.encode("utf-8") + b"\0")
        array = tensor.detach().to("cpu").contiguous().numpy()
        digest.update(str(array.dtype).encode("ascii") + b"\0")
        digest.update(json.dumps(list(array.shape)).encode("ascii") + b"\0")
        digest.update(array.tobytes())
    return digest.hexdigest()


def _selection_valid(columns: list[int], valid_mask: np.ndarray, candidates: int) -> bool:
    if len(columns) != 4 or len(set(columns)) != 4:
        return False
    return all(
        bool(valid_mask[robot, column]) if 0 <= column < candidates
        else column == candidates + robot
        for robot, column in enumerate(columns)
    )


def _candidate_validity_diagnostics(
    candidate_batch: Any, occupancy: Any, robot_xy: np.ndarray
) -> dict[str, Any]:
    snapshot = candidate_batch.snapshot
    slots = snapshot.candidate_slot_mask[0].detach().to("cpu")
    valid = snapshot.candidate_valid_mask[0].detach().to("cpu")
    path_steps = np.asarray(candidate_batch.path_steps, dtype=np.int32)
    if path_steps.shape != tuple(valid.shape):
        raise RuntimeError("candidate path-step diagnostics do not match valid-mask shape")
    real_edges = np.broadcast_to(slots.numpy()[None, :], path_steps.shape)
    connected = real_edges & (path_steps >= 0)
    valid_np = valid.numpy()
    over_cost = connected & ~valid_np
    disconnected = real_edges & (path_steps < 0)
    minimum_connected_cost_m = []
    for robot in range(path_steps.shape[0]):
        robot_steps = path_steps[robot, connected[robot]]
        minimum_connected_cost_m.append(
            float(robot_steps.min() * occupancy.cell) if robot_steps.size else None
        )
    cells = [
        tuple(int(value) for value in occupancy.world_to_cell(xy, clip=True))
        for xy in np.asarray(robot_xy, dtype=np.float64)
    ]
    return {
        "real_candidate_count": int(slots.sum()),
        "valid_candidate_edges": int(valid.sum()),
        "valid_candidate_edges_per_robot": [int(value) for value in valid.sum(dim=1)],
        "connected_candidate_edges": int(connected.sum()),
        "connected_candidate_edges_per_robot": [int(value) for value in connected.sum(axis=1)],
        "over_cost_candidate_edges": int(over_cost.sum()),
        "over_cost_candidate_edges_per_robot": [int(value) for value in over_cost.sum(axis=1)],
        "disconnected_candidate_edges": int(disconnected.sum()),
        "disconnected_candidate_edges_per_robot": [int(value) for value in disconnected.sum(axis=1)],
        "minimum_connected_path_cost_m_per_robot": minimum_connected_cost_m,
        "robot_cells": cells,
        "robot_cell_belief": [int(occupancy.belief[cell]) for cell in cells],
        "robot_cell_reachable": [bool(occupancy.reachable_mask[cell]) for cell in cells],
    }


def _stats(values: list[float]) -> dict[str, float | int | None]:
    if not values:
        return {"count": 0, "mean": None, "std": None, "min": None, "median": None, "max": None}
    array = np.asarray(values, dtype=np.float64)
    if not np.isfinite(array).all():
        raise RuntimeError("summary metric contains NaN/Inf")
    return {
        "count": int(array.size), "mean": float(array.mean()), "std": float(array.std()),
        "min": float(array.min()), "median": float(np.median(array)), "max": float(array.max()),
    }


def _signed_known_free_area_delta(after_m2: float, before_m2: float) -> float:
    """Return the finite signed area delta; FREE may be reclassified OCCUPIED."""

    after = float(after_m2)
    before = float(before_m2)
    reward = after - before
    if not all(math.isfinite(value) for value in (after, before, reward)):
        raise RuntimeError("known-free area reward must be finite")
    return reward


def _room_stats_payload(stats: Any | None) -> dict[str, Any] | None:
    if stats is None:
        return None
    return {
        "room_ids": list(stats.room_ids),
        "room_names": list(stats.room_names),
        "known_free_cells": list(stats.known_free_cells),
        "total_cells": list(stats.total_cells),
        "coverage": list(stats.coverage),
        "minimum_coverage": float(stats.minimum_coverage),
        "rooms_at_threshold": int(stats.rooms_at_threshold),
        "all_rooms_at_threshold": bool(stats.all_rooms_at_threshold),
        "threshold": float(stats.threshold),
        "balanced_score_m2": float(stats.balanced_score_m2),
    }


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repo / "isaac_marl").resolve(strict=True)))
    if args.device != "cuda:0" or not args.headless:
        raise RuntimeError("full physical training requires headless cuda:0")
    allowed_run_prefixes = (
        "TERRA-025_", "TERRA-027_", "TERRA-029_", "TERRA-051_",
        LONG_HORIZON_RUN_PREFIX, DOUBLE_DQN_RUN_PREFIX, IDEAL_PATH_RUN_PREFIX,
        ALL_ROOM_RUN_PREFIX,
    )
    if args.experiment_id != "EXP-007" or not args.run_id.startswith(allowed_run_prefixes):
        raise RuntimeError(
            "full physical training requires EXP-007 and an approved TERRA full-run ID"
        )

    from isaac_marl.active3d.policies.central_q.full_protocol import (
        FullTrainingProtocol, load_frozen_train_validation_split,
    )
    from isaac_marl.integrations.isaac3d_goal.asset_contract import (
        Isaac3DGoalConfig, load_asset_contract, require_output_outside_vendor,
    )

    long_horizon = _is_long_horizon_run(args.run_id)
    double_dqn = _is_double_dqn_run(args.run_id)
    ideal_path = _is_ideal_path_run(args.run_id)
    all_room = _is_all_room_run(args.run_id)
    if ideal_path != (args.motion_model == "ideal_path"):
        raise RuntimeError(
            "TERRA-078/TERRA-085 IDs require --motion-model ideal_path and every other run "
            "requires physical_pd"
        )
    if all_room != bool(args.room_partition_json):
        raise RuntimeError(
            "TERRA-085 IDs require --room-partition-json and every other run forbids it"
        )
    if isinstance(args.training_epochs, bool) or args.training_epochs not in (1, 2):
        raise RuntimeError("--training-epochs must be 1 or 2")
    if args.training_epochs != 1 and not all_room:
        raise RuntimeError("only TERRA-085 all-room runs may use two training epochs")
    if not math.isfinite(args.ideal_path_speed_mps) or args.ideal_path_speed_mps <= 0.0:
        raise RuntimeError("--ideal-path-speed-mps must be finite and positive")
    protocol = (
        FullTrainingProtocol(
            training_epochs=args.training_epochs,
            decisions_per_scenario=LONG_HORIZON_MAX_DECISIONS,
            replay_capacity=(
                240 * args.training_epochs * LONG_HORIZON_MAX_DECISIONS
            ),
            epsilon_decay_transitions=2400,
        )
        if long_horizon
        else FullTrainingProtocol()
    )
    protocol.validate()
    paths = {
        name: Path(value).resolve(strict=True)
        for name, value in {
            "world_usd": args.world_usd, "textured_world_usd": args.textured_world_usd,
            "locobot_usd": args.locobot_usd, "stretch_usd": args.stretch_usd,
            "map_pgm": args.map_pgm, "map_yaml": args.map_yaml,
            "split_json": args.split_json, "asset_contract_json": args.asset_contract_json,
        }.items()
    }
    room_partition_path = (
        Path(args.room_partition_json).resolve(strict=True) if all_room else None
    )
    training_scenarios, validation_scenarios, split_metadata = (
        load_frozen_train_validation_split(paths["split_json"], protocol=protocol)
    )
    split_metadata["training_epochs"] = protocol.training_epochs
    split_metadata["training_episode_scenario_ids"] = [
        scenario.scenario_id
        for _epoch in range(protocol.training_epochs)
        for scenario in training_scenarios
    ]
    run_root = Path(args.run_root).resolve(strict=False)
    validation_root = Path(args.validation_root).resolve(strict=False)
    environment_root = (repo / "environment").resolve(strict=True)
    require_output_outside_vendor(run_root, environment_root)
    require_output_outside_vendor(validation_root, environment_root)
    if room_partition_path is not None:
        require_output_outside_vendor(room_partition_path, environment_root)
    if run_root.exists() or validation_root.exists() or run_root == validation_root:
        raise RuntimeError("run/validation roots must be distinct and not already exist")
    config = Isaac3DGoalConfig(
        repository_root=repo, environment_root=environment_root,
        world_usd=paths["world_usd"], textured_world_usd=paths["textured_world_usd"],
        locobot_usd=paths["locobot_usd"], stretch_usd=paths["stretch_usd"],
        map_pgm=paths["map_pgm"], map_yaml=paths["map_yaml"],
        asset_contract_json=paths["asset_contract_json"], result_root=run_root,
        spawns_xy=training_scenarios[0].spawns_xy,
        headings_rad=training_scenarios[0].headings_rad,
        decision_limit=protocol.decisions_per_scenario,
    )
    asset_contract, bindings = load_asset_contract(config.asset_contract_json)
    run_root.mkdir(parents=True, exist_ok=False)
    validation_root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(config.asset_contract_json, run_root / "asset_contract.json")
    shutil.copyfile(config.asset_contract_json, validation_root / "asset_contract.json")
    if room_partition_path is not None:
        shutil.copyfile(room_partition_path, run_root / "room_partition.json")
        shutil.copyfile(room_partition_path, validation_root / "room_partition.json")

    from isaaclab.app import AppLauncher
    app = AppLauncher(headless=True, device=args.device).app
    del app

    import torch
    from isaac_marl.active3d.contracts import validate_decision3d_snapshot
    from isaac_marl.active3d.policies.central_q.adapter import to_candidate_decision_snapshot
    from isaac_marl.active3d.policies.central_q.trainer import CentralJointQTrainer, CentralTrainerConfig
    from isaac_marl.integrations.isaac3d_goal.candidate_provider import FrontierCandidateProvider
    from isaac_marl.integrations.isaac3d_goal.goal_follower import DeterministicGoalFollower, FollowerConfig
    from isaac_marl.integrations.isaac3d_goal.ideal_path_motion import (
        IDEAL_PATH_MOTION_MODEL, plan_ideal_path_motion,
    )
    from isaac_marl.integrations.isaac3d_goal.occupancy_projection import (
        GroundPlaneOccupancy, load_validated_reachable_component,
    )
    from isaac_marl.integrations.isaac3d_goal.room_coverage import (
        load_fixed_map_room_partition,
    )
    from isaac_marl.integrations.isaac3d_goal.physics_session import Isaac3DPhysicsSession
    from isaac_marl.integrations.isaac3d_goal.training_bridge import build_physical_decision3d_snapshot
    from isaac_marl.learning.joint_q_learning import select_joint_epsilon_greedy_action

    trainer_config = CentralTrainerConfig(
        experiment_id=args.experiment_id,
        model_id=(
            "FACTORIZED-MATCHING-DOUBLE-DQN-V1"
            if double_dqn else "FACTORIZED-MATCHING-JOINT-Q-V1"
        ),
        device=args.device, learning_rate=1e-4,
        replay_capacity=protocol.replay_capacity, batch_size=protocol.batch_size,
        warmup_transitions=protocol.warmup_transitions, map_codec="belief2", verify_lossless=True,
        hard_sync_interval_updates=protocol.hard_sync_interval_updates,
        epsilon_start=protocol.epsilon_start, epsilon_end=protocol.epsilon_end,
        epsilon_decay_transitions=protocol.epsilon_decay_transitions,
        maximum_updates=protocol.optimizer_updates,
        seed_model_init=2026082501, seed_exploration=2026082502,
        seed_replay=2026082503, seed_probe=2026082504,
        target_estimator="double_dqn" if double_dqn else "dqn",
    )
    algorithm_contract = {
        "name": "exact_matching_double_dqn" if double_dqn else "exact_matching_dqn",
        "target_estimator": trainer_config.target_estimator,
        "next_matching_selector": "online" if double_dqn else "target",
        "next_matching_evaluator": "target",
        "assignment": "order_independent_exact_matching",
        "checkpoint_initialization": "fresh_seeded_model_no_checkpoint_load",
    }
    motion_contract = (
        {
            "name": IDEAL_PATH_MOTION_MODEL,
            "speed_mps": float(args.ideal_path_speed_mps),
            "path_source": "current_shared_merged_belief_reachable_free_4_neighbor_bfs",
            "execution": "optimal_kinematic_planar_pose_update",
            "simulated_time": "maximum_concurrent_travelled_path_distance_divided_by_speed",
            "wheel_pd_control": False,
            "wall_collisions": "ignored",
            "robot_collisions": "ignored",
            "navigation_root_pose_writes": True,
        }
        if ideal_path else {
            "name": "physical_bfs_lookahead_pd",
            "speed_mps": None,
            "path_source": "current_shared_merged_belief_reachable_free_4_neighbor_bfs",
            "execution": "wheel_driven_physx",
            "simulated_time": "physx_control_intervals",
            "wheel_pd_control": True,
            "wall_collisions": "physx_active",
            "robot_collisions": "physx_active",
            "navigation_root_pose_writes": False,
        }
    )
    config_payload = {
        "schema_version": (
            "terra085-double-dqn-all-room-ideal-path-training-config-v1"
            if all_room else (
                "terra078-double-dqn-ideal-path-training-config-v1"
                if ideal_path else (
                "terra072-double-dqn-long-horizon-training-config-v1"
                if double_dqn else (
                "terra059-long-horizon-training-config-v1"
                if long_horizon else "terra025-full-training-config-v1"
                )
                )
            )
        ), "run_id": args.run_id,
        "experiment_id": args.experiment_id, "protocol": asdict(protocol),
        "derived_counts": {
            "training_transitions": protocol.training_transitions,
            "optimizer_updates": protocol.optimizer_updates,
            "validation_decisions": protocol.validation_decisions,
            "explicit_resets": protocol.explicit_resets,
            "target_syncs": protocol.target_syncs,
        },
        "trainer_config": asdict(trainer_config), "algorithm": algorithm_contract,
        "motion_model": motion_contract,
        "split": split_metadata,
        "reward_contract": (
            "team_equal-room-coverage-balanced-score-delta-m2_evenly_distributed_across_four_robots"
            if all_room else
            "team_known_free_area_delta_m2_evenly_distributed_across_four_robots"
        ),
        **({
            "room_coverage_contract": {
                "annotation_file": "room_partition.json",
                "annotation_sha256": _sha256(room_partition_path),
                "semantic_provenance": "project_owned_visual_annotation_not_vendor_ground_truth",
                "success": "global_and_every_declared_region_coverage_at_least_0.99",
                "reward": (
                    "reachable_area_m2_times_mean_room_coverage_delta; equal room weight; "
                    "same maximum scale as global reachable area"
                ),
                "validation_gate": "mean_final_minimum_room_coverage_at_least_0.80",
            },
        } if all_room and room_partition_path is not None else {}),
        "validation_policy": "held_out_epsilon_zero_exact_matching_no_replay_no_optimizer",
        "episode_lifecycle": {
            "mode": (
                "all_rooms_coverage99_ideal_path_time" if all_room else (
                    "coverage99_ideal_path_time" if ideal_path else (
                    "coverage99_physical_time" if long_horizon else "legacy_two_decision"
                    )
                )
            ),
            "success_coverage": (
                LONG_HORIZON_SUCCESS_COVERAGE if long_horizon else None
            ),
            "episode_horizon_s": LONG_HORIZON_SECONDS if long_horizon else None,
            "max_decisions": protocol.decisions_per_scenario,
            "option_timeout_s": None if ideal_path else config.option_timeout_s,
            "success_precedes_resource_limit": bool(long_horizon),
            "elapsed_fraction_source": (
                "ideal_path_distance_over_speed" if ideal_path else (
                    "physical_episode_elapsed_s" if long_horizon else "decision_index"
                )
            ),
            "minimum_validation_mean_coverage": (
                LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE
                if long_horizon and not all_room else None
            ),
            **({
                "minimum_validation_mean_minimum_room_coverage": (
                    LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE
                ),
            } if all_room else {}),
        },
    }
    config_sha256 = hashlib.sha256(
        json.dumps(_jsonable(config_payload), sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    config_payload["config_sha256"] = config_sha256
    _write_json(run_root / "config.json", config_payload)

    session = None
    trainer = None
    error_text = None
    train_decisions = 0
    validation_decisions = 0
    train_episodes = 0
    validation_episodes = 0
    update_rows = 0
    matching_valid_all = True
    reward_conserved_all = True
    finite_physics_all = True
    ideal_motion_valid_all = True
    max_control_displacement_m = 0.0
    max_ideal_pose_displacement_m = 0.0
    max_ideal_pose_target_error_m = 0.0
    max_reset_xy_error_m = 0.0
    max_reset_yaw_error_rad = 0.0
    frame_token = 0
    initial_model_sha256 = None
    final_model_sha256 = None
    checkpoint_model_sha256 = None
    checkpoint_probe_reproduced = False
    train_returns: list[float] = []
    train_final_coverages: list[float] = []
    validation_returns: list[float] = []
    validation_final_coverages: list[float] = []
    train_final_min_room_coverages: list[float] = []
    validation_final_min_room_coverages: list[float] = []
    train_successes = 0
    validation_successes = 0
    train_end_reasons: dict[str, int] = {}
    validation_end_reasons: dict[str, int] = {}
    validation_updates_before = None
    validation_replay_before = None
    validation_transitions_before = None
    checkpoint_path = run_root / "checkpoint.pt"
    room_partition = None

    def save_checkpoint(path: Path) -> None:
        temporary = path.with_name(f".{path.name}.tmp")
        torch.save(trainer.checkpoint_payload(run_id=args.run_id, config_sha256=config_sha256), temporary)
        os.replace(temporary, path)

    def progress(
        phase: str,
        scenario_id: str,
        training_epoch: int | None,
        split_episode_index: int,
    ) -> None:
        payload = {
            "schema_version": (
                "terra089-two-epoch-progress-v1"
                if protocol.training_epochs > 1 else "terra025-progress-v1"
            ), "phase": phase,
            "scenario_id": scenario_id, "train_episodes": train_episodes,
            "training_epochs": protocol.training_epochs,
            "training_epoch": training_epoch,
            "split_episode_index": split_episode_index,
            "train_decisions": train_decisions, "validation_episodes": validation_episodes,
            "validation_decisions": validation_decisions,
            "transitions": 0 if trainer is None else trainer.transitions_collected,
            "optimizer_steps": 0 if trainer is None else trainer.updates,
            "explicit_resets": 0 if session is None else session.episode_reset_count,
            "physics_steps": 0 if session is None else session.physics_steps,
        }
        _atomic_json(run_root / "progress.json", payload)
        print(json.dumps(payload, sort_keys=True), flush=True)

    try:
        reachable = load_validated_reachable_component(
            config.map_pgm, config.map_yaml, occupancy_cell=config.occupancy_cell,
            seed_world_xy=config.spawns_xy[0], expected_shape=config.occupancy_shape,
            expected_denominator=22268,
        )
        if all_room:
            room_partition = load_fixed_map_room_partition(
                room_partition_path,
                reachable_mask=reachable,
                map_pgm=config.map_pgm,
                map_yaml=config.map_yaml,
            )
        session = Isaac3DPhysicsSession(config, bindings)
        session.setup()
        trainer = CentralJointQTrainer(trainer_config)
        initial_model_sha256 = _model_sha256(trainer.online)

        train_decision_path = run_root / "training_decisions.jsonl"
        train_episode_path = run_root / "training_episodes.jsonl"
        update_path = run_root / "updates.jsonl"
        validation_decision_path = validation_root / "validation_decisions.jsonl"
        validation_episode_path = validation_root / "validation_episodes.jsonl"

        with (
            train_decision_path.open("x", encoding="utf-8", newline="\n") as train_stream,
            train_episode_path.open("x", encoding="utf-8", newline="\n") as train_episode_stream,
            update_path.open("x", encoding="utf-8", newline="\n") as update_stream,
            validation_decision_path.open("x", encoding="utf-8", newline="\n") as validation_stream,
            validation_episode_path.open("x", encoding="utf-8", newline="\n") as validation_episode_stream,
        ):
            all_scenarios = tuple(
                [
                    (
                        "training", item, epoch,
                        epoch * len(training_scenarios) + scenario_index,
                    )
                    for epoch in range(protocol.training_epochs)
                    for scenario_index, item in enumerate(training_scenarios)
                ]
                + [
                    ("validation", item, None, scenario_index)
                    for scenario_index, item in enumerate(validation_scenarios)
                ]
            )
            for overall_index, (
                phase, scenario, training_epoch, split_episode_index,
            ) in enumerate(all_scenarios):
                scenario_physics_start = session.physics_steps
                if overall_index:
                    start_state = session.reset_episode(
                        spawns_xy=scenario.spawns_xy,
                        headings_rad=scenario.headings_rad,
                        settle_steps=20,
                    )
                else:
                    start_state = session.state()
                reset_xy = np.linalg.norm(
                    start_state.root_position_xyz[:, :2] - np.asarray(scenario.spawns_xy), axis=1
                )
                reset_yaw = np.abs(
                    (start_state.root_yaw_rad - np.asarray(scenario.headings_rad) + math.pi)
                    % (2.0 * math.pi) - math.pi
                )
                max_reset_xy_error_m = max(max_reset_xy_error_m, float(reset_xy.max()))
                max_reset_yaw_error_rad = max(max_reset_yaw_error_rad, float(reset_yaw.max()))
                if float(reset_xy.max()) > 0.05 or float(reset_yaw.max()) > 0.03:
                    raise RuntimeError(f"{scenario.scenario_id} reset tolerance failed")

                occupancy = GroundPlaneOccupancy(
                    shape=config.occupancy_shape, cell=config.occupancy_cell,
                    origin_xy=config.occupancy_origin_xy, reachable_mask=reachable,
                )
                provider = FrontierCandidateProvider(
                    candidate_count=config.candidate_count, max_goal_cost_m=config.max_goal_cost_m,
                )
                cumulative_distance_m = np.zeros(4, dtype=np.float64)
                sensor = session.read_sensors(frame_token=frame_token)
                frame_token += 1
                occupancy_stats = occupancy.integrate(sensor.projected_scan)
                room_stats = (
                    room_partition.stats(
                        occupancy.belief, threshold=LONG_HORIZON_SUCCESS_COVERAGE
                    )
                    if room_partition is not None else None
                )
                physical = session.state()
                candidate_batch = provider.build(
                    occupancy, robot_xy=physical.root_position_xyz[:, :2],
                    robot_yaw=physical.root_yaw_rad, robot_types=config.robot_types,
                    scan=sensor.sector_scan, decision_index=0,
                    decision_limit=config.decision_limit, device=config.device,
                )
                state = build_physical_decision3d_snapshot(
                    candidate_batch.snapshot, known_fraction=occupancy_stats.coverage,
                    elapsed_fraction=0.0, cumulative_distance_m=cumulative_distance_m,
                )
                validate_decision3d_snapshot(state, layers=1)
                initial_area = float(occupancy_stats.known_free_area_m2)
                initial_coverage = float(occupancy_stats.coverage)
                initial_room_stats = room_stats
                episode_return = 0.0
                episode_control_intervals = 0
                episode_elapsed_s = 0.0
                episode_decisions = 0
                episode_end_reason: str | None = None

                for decision_index in range(config.decision_limit):
                    decision_physical = session.state()
                    candidate_diagnostics = _candidate_validity_diagnostics(
                        candidate_batch,
                        occupancy,
                        decision_physical.root_position_xyz[:, :2],
                    )
                    if phase == "training":
                        selection = trainer.select(state)
                        epsilon = trainer.epsilon
                    else:
                        trainer.online.eval()
                        selection = select_joint_epsilon_greedy_action(
                            trainer.online, to_candidate_decision_snapshot(state), epsilon=0.0,
                            generator=None,
                        )
                        epsilon = 0.0
                    columns = [int(value) for value in selection.selected_matching_columns[0].cpu().tolist()]
                    actions = selection.decoded_external_actions[0].cpu().numpy().astype(np.int64)
                    compact_valid = candidate_batch.snapshot.candidate_valid_mask[0].cpu().numpy()
                    matching_valid = _selection_valid(columns, compact_valid, config.candidate_count)
                    matching_valid_all &= matching_valid
                    if not matching_valid:
                        raise RuntimeError(f"{scenario.scenario_id}/{decision_index} invalid matching")
                    goals: list[tuple[float, float] | None] = []
                    goal_paths = []
                    for robot, action in enumerate(actions):
                        if int(action) == config.candidate_count:
                            goals.append(None)
                            goal_paths.append(None)
                        else:
                            goals.append(tuple(float(v) for v in candidate_batch.candidate_world_xy[action]))
                            goal_paths.append(candidate_batch.paths[robot][int(action)])
                    option_budget_s = (
                        LONG_HORIZON_SECONDS - episode_elapsed_s
                        if ideal_path else (
                            min(config.option_timeout_s, LONG_HORIZON_SECONDS - episode_elapsed_s)
                            if long_horizon else config.option_timeout_s
                        )
                    )
                    if option_budget_s <= 0.0:
                        raise RuntimeError("long-horizon option has no remaining simulated time")
                    option_elapsed_s = 0.0
                    control_intervals = 0
                    nonzero_wheel_target = False
                    option_max_step_m = 0.0
                    ideal_pose_update_applied = False
                    option_path_length_m = None
                    option_travelled_distance_m = None
                    option_travel_time_s = None
                    option_euclidean_displacement_m = None
                    selected_path_unknown_cells = None
                    selected_path_occupied_cells = None
                    if ideal_path:
                        plan = plan_ideal_path_motion(
                            occupancy,
                            start_xy=decision_physical.root_position_xyz[:, :2],
                            start_yaw_rad=decision_physical.root_yaw_rad,
                            goals_xy=goals,
                            paths=goal_paths,
                            speed_mps=float(args.ideal_path_speed_mps),
                            time_budget_s=option_budget_s,
                        )
                        if bool(np.any(plan.travelled_distance_m > 1e-12)):
                            current = session.apply_ideal_planar_poses(
                                target_xy=plan.target_xy,
                                target_yaw_rad=plan.target_yaw_rad,
                                charged_path_distance_m=plan.travelled_distance_m,
                            )
                            ideal_pose_update_applied = True
                        else:
                            current = session.state()
                        target_error = np.linalg.norm(
                            current.root_position_xyz[:, :2] - plan.target_xy, axis=1
                        )
                        max_ideal_pose_target_error_m = max(
                            max_ideal_pose_target_error_m,
                            float(target_error.max(initial=0.0)),
                        )
                        ideal_motion_valid = bool(
                            np.all(target_error <= 1e-5)
                            and np.all(
                                plan.euclidean_displacement_m
                                <= plan.travelled_distance_m + 1e-8
                            )
                            and plan.selected_path_unknown_cells == 0
                            and plan.selected_path_occupied_cells == 0
                        )
                        ideal_motion_valid_all &= ideal_motion_valid
                        if not ideal_motion_valid:
                            raise RuntimeError("ideal path execution contract failed")
                        cumulative_distance_m += plan.travelled_distance_m
                        option_elapsed_s = plan.option_duration_s
                        option_status = [status.value for status in plan.status]
                        option_path_length_m = plan.path_length_m.copy()
                        option_travelled_distance_m = plan.travelled_distance_m.copy()
                        option_travel_time_s = plan.travel_time_s.copy()
                        option_euclidean_displacement_m = plan.euclidean_displacement_m.copy()
                        selected_path_unknown_cells = plan.selected_path_unknown_cells
                        selected_path_occupied_cells = plan.selected_path_occupied_cells
                        max_ideal_pose_displacement_m = max(
                            max_ideal_pose_displacement_m,
                            float(plan.euclidean_displacement_m.max(initial=0.0)),
                        )
                        finite_physics_all &= all(np.isfinite(array).all() for array in (
                            current.root_position_xyz, current.root_yaw_rad,
                            current.root_linear_velocity_xyz, current.wheel_measured_radps,
                            current.contact_force_norm,
                        ))
                    else:
                        follower = DeterministicGoalFollower(
                            FollowerConfig(
                                goal_tolerance_m=config.goal_tolerance,
                                lookahead_m=config.lookahead_m,
                                heading_gain=config.heading_gain,
                                linear_gain=config.linear_gain,
                                option_timeout_s=option_budget_s,
                                linear_speed_limits=config.linear_speed_limits,
                                angular_speed_limits=config.angular_speed_limits,
                                wheel_radii=config.wheel_radii,
                                wheel_bases=config.wheel_bases,
                                stop_on_obstacle_contact=config.stop_on_obstacle_contact,
                            ),
                            occupancy=occupancy, goals_xy=goals, paths=goal_paths,
                            joint_ids=session.wheel_joint_ids,
                        )
                        current = session.state()
                        max_ticks = math.ceil(
                            option_budget_s / (config.control_decimation * config.physics_dt)
                        )
                        for _ in range(max_ticks + 1):
                            commands = follower.commands(
                                position_xy=current.root_position_xyz[:, :2],
                                yaw_rad=current.root_yaw_rad,
                                contact_state=current.contact_state,
                                elapsed_s=option_elapsed_s,
                            )
                            targets = np.asarray(
                                [[command.left_wheel_radps, command.right_wheel_radps]
                                 for command in commands],
                                dtype=np.float64,
                            )
                            nonzero_wheel_target |= bool(np.any(np.abs(targets) > 1e-6))
                            if follower.done:
                                break
                            before_xy = current.root_position_xyz[:, :2].copy()
                            current = session.step_commands(commands)
                            after_xy = current.root_position_xyz[:, :2].copy()
                            distance = np.linalg.norm(after_xy - before_xy, axis=1)
                            cumulative_distance_m += distance
                            option_max_step_m = max(
                                option_max_step_m, float(distance.max(initial=0.0))
                            )
                            finite_physics_all &= all(np.isfinite(array).all() for array in (
                                current.root_position_xyz, current.root_yaw_rad,
                                current.root_linear_velocity_xyz, current.wheel_measured_radps,
                                current.contact_force_norm,
                            ))
                            option_elapsed_s += config.control_decimation * config.physics_dt
                            control_intervals += 1
                        option_status = [status.value for status in follower.status]
                        max_control_displacement_m = max(
                            max_control_displacement_m, option_max_step_m
                        )
                    episode_control_intervals += control_intervals
                    episode_elapsed_s += option_elapsed_s

                    next_physical = session.state()
                    next_sensor = session.read_sensors(frame_token=frame_token)
                    frame_token += 1
                    next_stats = occupancy.integrate(next_sensor.projected_scan)
                    next_room_stats = (
                        room_partition.stats(
                            occupancy.belief, threshold=LONG_HORIZON_SUCCESS_COVERAGE
                        )
                        if room_partition is not None else None
                    )
                    next_batch = provider.build(
                        occupancy, robot_xy=next_physical.root_position_xyz[:, :2],
                        robot_yaw=next_physical.root_yaw_rad, robot_types=config.robot_types,
                        scan=next_sensor.sector_scan,
                        decision_index=min(decision_index + 1, config.decision_limit - 1),
                        decision_limit=config.decision_limit, device=config.device,
                    )
                    next_state = build_physical_decision3d_snapshot(
                        next_batch.snapshot, known_fraction=next_stats.coverage,
                        elapsed_fraction=(
                            _physical_elapsed_fraction(episode_elapsed_s, LONG_HORIZON_SECONDS)
                            if long_horizon
                            else (decision_index + 1) / config.decision_limit
                        ),
                        cumulative_distance_m=cumulative_distance_m,
                    )
                    validate_decision3d_snapshot(next_state, layers=1)
                    reward = _signed_known_free_area_delta(
                        (
                            next_room_stats.balanced_score_m2
                            if next_room_stats is not None
                            else next_stats.known_free_area_m2
                        ),
                        (
                            room_stats.balanced_score_m2
                            if room_stats is not None
                            else occupancy_stats.known_free_area_m2
                        ),
                    )
                    reward_per_robot = torch.full(
                        (1, 4), reward / 4.0, dtype=state.dtype, device=state.device,
                    )
                    conserved = math.isclose(float(reward_per_robot.sum().cpu()), reward, rel_tol=1e-6, abs_tol=1e-6)
                    reward_conserved_all &= conserved
                    if not conserved:
                        raise RuntimeError("team reward is not conserved")
                    update = None
                    if long_horizon:
                        terminated, truncated, end_reason = _episode_boundary(
                            coverage=float(next_stats.coverage),
                            elapsed_s=episode_elapsed_s,
                            decision_index=decision_index,
                            room_coverages=(
                                next_room_stats.coverage
                                if next_room_stats is not None else None
                            ),
                            require_all_rooms=all_room,
                        )
                    else:
                        terminated = False
                        truncated = decision_index == config.decision_limit - 1
                        end_reason = "decision_limit" if truncated else None
                    if phase == "training":
                        trainer.observe(
                            state, selection.selected_matching_columns, reward_per_robot, next_state,
                            torch.tensor([terminated], dtype=torch.bool, device=state.device),
                            torch.tensor([truncated], dtype=torch.bool, device=state.device),
                            scenario_id=scenario.scenario_id, decision_index=decision_index,
                        )
                        update = trainer.update()
                        if update is not None:
                            update_row = {
                                "scenario_id": scenario.scenario_id,
                                "training_epoch": training_epoch,
                                "split_episode_index": split_episode_index,
                                "decision_index": decision_index,
                                **update,
                            }
                            _append(update_stream, update_row)
                            update_rows += 1
                    row = {
                        "phase": phase, "scenario_id": scenario.scenario_id,
                        "scenario_sha256": scenario.scenario_sha256,
                        "training_epoch": training_epoch,
                        "split_episode_index": split_episode_index,
                        "decision_index": decision_index, "epsilon": float(epsilon),
                        "explored": bool(selection.exploration_mask[0].cpu()),
                        "selected_matching_columns": columns, "external_actions": actions,
                        "matching_valid": matching_valid, "selected_joint_q": float(selection.selected_joint_q[0].cpu()),
                        "goals_xy": goals, "option_status": option_status,
                        "motion_model": motion_contract["name"],
                        "ideal_path_speed_mps": (
                            float(args.ideal_path_speed_mps) if ideal_path else None
                        ),
                        "ideal_pose_update_applied": ideal_pose_update_applied,
                        "path_length_m": option_path_length_m,
                        "path_distance_travelled_m": option_travelled_distance_m,
                        "path_travel_time_s": option_travel_time_s,
                        "euclidean_pose_displacement_m": option_euclidean_displacement_m,
                        "selected_path_unknown_cells": selected_path_unknown_cells,
                        "selected_path_occupied_cells": selected_path_occupied_cells,
                        "option_duration_s": option_elapsed_s,
                        "control_intervals": control_intervals, "physics_steps_total": session.physics_steps,
                        "nonzero_wheel_target": nonzero_wheel_target,
                        "max_control_displacement_m": option_max_step_m,
                        "known_free_area_before_m2": float(occupancy_stats.known_free_area_m2),
                        "known_free_area_after_m2": float(next_stats.known_free_area_m2),
                        "coverage_before": float(occupancy_stats.coverage),
                        "coverage_after": float(next_stats.coverage),
                        **({
                            "coverage_objective_score_before_m2": float(
                                room_stats.balanced_score_m2
                            ),
                            "coverage_objective_score_after_m2": float(
                                next_room_stats.balanced_score_m2
                            ),
                            "room_coverage_before": _room_stats_payload(room_stats),
                            "room_coverage_after": _room_stats_payload(next_room_stats),
                        } if all_room else {}),
                        "terminated": terminated, "truncated": truncated,
                        "end_reason": end_reason,
                        "success_coverage_threshold": (
                            LONG_HORIZON_SUCCESS_COVERAGE if long_horizon else None
                        ),
                        "episode_elapsed_s": episode_elapsed_s,
                        "episode_elapsed_fraction": (
                            _physical_elapsed_fraction(episode_elapsed_s, LONG_HORIZON_SECONDS)
                            if long_horizon else (decision_index + 1) / config.decision_limit
                        ),
                        "team_area_reward_m2": reward, "reward_sum_m2": float(reward_per_robot.sum().cpu()),
                        "cumulative_distance_m": cumulative_distance_m.copy(),
                        "optimizer_update_index": None if update is None else int(update["update_index"]),
                        **candidate_diagnostics,
                    }
                    if phase == "training":
                        _append(train_stream, row)
                        train_decisions += 1
                    else:
                        _append(validation_stream, row)
                        validation_decisions += 1
                    episode_return += reward
                    episode_decisions += 1
                    state, candidate_batch, occupancy_stats, room_stats = (
                        next_state, next_batch, next_stats, next_room_stats
                    )
                    if terminated or truncated:
                        episode_end_reason = end_reason
                        break

                episode_row = {
                    "phase": phase, "scenario_id": scenario.scenario_id,
                    "scenario_sha256": scenario.scenario_sha256,
                    "training_epoch": training_epoch,
                    "split_episode_index": split_episode_index,
                    "episode_return_m2": episode_return,
                    "initial_known_free_area_m2": initial_area,
                    "final_known_free_area_m2": float(occupancy_stats.known_free_area_m2),
                    "initial_coverage": initial_coverage, "final_coverage": float(occupancy_stats.coverage),
                    "coverage_gain": float(occupancy_stats.coverage) - initial_coverage,
                    **({
                        "initial_room_coverage": _room_stats_payload(initial_room_stats),
                        "final_room_coverage": _room_stats_payload(room_stats),
                    } if all_room else {}),
                    "cumulative_distance_m": cumulative_distance_m,
                    "motion_model": motion_contract["name"],
                    "ideal_path_speed_mps": (
                        float(args.ideal_path_speed_mps) if ideal_path else None
                    ),
                    "control_intervals": episode_control_intervals,
                    "episode_elapsed_s": episode_elapsed_s,
                    "episode_decisions": episode_decisions,
                    "terminated": episode_end_reason in {
                        "coverage_success", "all_rooms_coverage_success"
                    },
                    "truncated": episode_end_reason in {"time_limit", "decision_limit"},
                    "end_reason": episode_end_reason,
                    "success_coverage_threshold": (
                        LONG_HORIZON_SUCCESS_COVERAGE if long_horizon else None
                    ),
                    "physics_steps": session.physics_steps - scenario_physics_start,
                    "reset_xy_error_m": reset_xy, "reset_yaw_error_rad": reset_yaw,
                    "explicit_reset_count_total": session.episode_reset_count,
                }
                if phase == "training":
                    _append(train_episode_stream, episode_row)
                    train_episodes += 1
                    train_returns.append(episode_return)
                    train_final_coverages.append(float(occupancy_stats.coverage))
                    if room_stats is not None:
                        train_final_min_room_coverages.append(
                            float(room_stats.minimum_coverage)
                        )
                    train_successes += int(episode_end_reason in {
                        "coverage_success", "all_rooms_coverage_success"
                    })
                    train_end_reasons[episode_end_reason or "missing"] = (
                        train_end_reasons.get(episode_end_reason or "missing", 0) + 1
                    )
                    if train_episodes % 20 == 0:
                        save_checkpoint(run_root / "checkpoint_latest.pt")
                else:
                    _append(validation_episode_stream, episode_row)
                    validation_episodes += 1
                    validation_returns.append(episode_return)
                    validation_final_coverages.append(float(occupancy_stats.coverage))
                    if room_stats is not None:
                        validation_final_min_room_coverages.append(
                            float(room_stats.minimum_coverage)
                        )
                    validation_successes += int(episode_end_reason in {
                        "coverage_success", "all_rooms_coverage_success"
                    })
                    validation_end_reasons[episode_end_reason or "missing"] = (
                        validation_end_reasons.get(episode_end_reason or "missing", 0) + 1
                    )
                if phase == "training" and train_episodes == protocol.training_episodes:
                    validation_updates_before = trainer.updates
                    validation_replay_before = len(trainer.replay)
                    validation_transitions_before = trainer.transitions_collected
                progress(
                    phase, scenario.scenario_id, training_epoch, split_episode_index,
                )

        final_model_sha256 = _model_sha256(trainer.online)
        save_checkpoint(checkpoint_path)
        loaded = torch.load(checkpoint_path, map_location=args.device, weights_only=False)
        probe_trainer = CentralJointQTrainer(trainer_config)
        probe_trainer.online.load_state_dict(loaded["online_state"])
        probe_trainer.target.load_state_dict(loaded["target_state"])
        probe_trainer.optimizer.load_state_dict(loaded["optimizer_state"])
        checkpoint_model_sha256 = _model_sha256(probe_trainer.online)
        checkpoint_probe_reproduced = probe_trainer.reproduce_probe() == loaded["probe"]
    except Exception as exc:
        error_text = f"{type(exc).__name__}: {exc}"
        if trainer is not None:
            try:
                save_checkpoint(run_root / "checkpoint_partial.pt")
            except Exception:
                pass
        traceback_text = traceback.format_exc()
    else:
        traceback_text = None

    validation_optimizer_delta = None if validation_updates_before is None or trainer is None else trainer.updates - validation_updates_before
    validation_replay_delta = None if validation_replay_before is None or trainer is None else len(trainer.replay) - validation_replay_before
    validation_transition_delta = None if validation_transitions_before is None or trainer is None else trainer.transitions_collected - validation_transitions_before
    update_finite = bool(trainer is not None and all(
        math.isfinite(float(row[key])) for row in trainer.metrics for key in (
            "loss", "td_error_mean", "td_error_abs_mean", "predicted_joint_q_mean",
            "td_target_mean", "next_max_joint_q_mean", "next_selector_joint_q_mean",
            "grad_norm_pre_clip", "grad_norm_post_clip",
        )
    ))
    expected_optimizer_updates = min(
        max(train_decisions - protocol.warmup_transitions + 1, 0),
        protocol.optimizer_updates,
    )
    validation_coverage_stats = _stats(validation_final_coverages)
    validation_mean_coverage = validation_coverage_stats["mean"]
    training_min_room_coverage_stats = _stats(train_final_min_room_coverages)
    validation_min_room_coverage_stats = _stats(validation_final_min_room_coverages)
    validation_mean_min_room_coverage = validation_min_room_coverage_stats["mean"]
    checks = {
        "complete_training_scenarios": train_episodes == protocol.training_episodes,
        "complete_training_transitions": trainer is not None and (
            trainer.transitions_collected == train_decisions
            and (0 < train_decisions <= protocol.training_transitions if long_horizon
                 else train_decisions == protocol.training_transitions)
        ),
        "complete_optimizer_updates": trainer is not None and (
            trainer.updates == expected_optimizer_updates and update_rows == expected_optimizer_updates
        ),
        "complete_validation_scenarios": validation_episodes == protocol.validation_scenarios,
        "complete_validation_decisions": (
            0 < validation_decisions <= protocol.validation_decisions
            if long_horizon else validation_decisions == protocol.validation_decisions
        ),
        "validation_optimizer_steps_zero": validation_optimizer_delta == 0,
        "validation_replay_additions_zero": validation_replay_delta == 0 and validation_transition_delta == 0,
        "explicit_reset_count": session is not None and session.episode_reset_count == protocol.explicit_resets,
        "reset_tolerances": max_reset_xy_error_m <= 0.05 and max_reset_yaw_error_rad <= 0.03,
        "exact_matching_valid": matching_valid_all,
        "reward_conserved": reward_conserved_all,
        "finite_physics": finite_physics_all,
        "navigation_execution_contract": (
            ideal_motion_valid_all
            and session is not None
            and session.ideal_navigation_batch_count > 0
            and session.ideal_navigation_pose_write_count
            == 4 * session.ideal_navigation_batch_count
            and session.ideal_navigation_forward_count
            == session.ideal_navigation_batch_count
            and max_ideal_pose_target_error_m <= 1e-5
            if ideal_path else 0.0 < max_control_displacement_m < 0.25
        ),
        "no_undeclared_navigation_teleport": (
            session is not None and session.ideal_navigation_pose_write_count > 0
            if ideal_path else (
                session is not None and session.ideal_navigation_pose_write_count == 0
            )
        ),
        "finite_update_telemetry": update_finite,
        "target_sync_count": trainer is not None and (
            trainer.target_sync_count
            == expected_optimizer_updates // protocol.hard_sync_interval_updates
        ),
        "online_parameters_changed": initial_model_sha256 is not None and initial_model_sha256 != final_model_sha256,
        "checkpoint_loads_exact_state": final_model_sha256 is not None and final_model_sha256 == checkpoint_model_sha256,
        "checkpoint_probe_reproduced": checkpoint_probe_reproduced,
        "external_2d_vendor_environments_zero": True,
        "held_out_split_disjoint": set(split_metadata["training_scenario_ids"]).isdisjoint(split_metadata["validation_scenario_ids"]),
        "terminal_lifecycle_complete": (
            (not long_horizon) or (
                sum(train_end_reasons.values()) == protocol.training_episodes
                and sum(validation_end_reasons.values()) == protocol.validation_scenarios
                and "missing" not in train_end_reasons
                and "missing" not in validation_end_reasons
            )
        ),
        "validation_mean_coverage_gate": (
            (not long_horizon) or all_room or (
                validation_mean_coverage is not None
                and float(validation_mean_coverage)
                >= LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE
            )
        ),
        **({
            "validation_mean_min_room_coverage_gate": (
                validation_mean_min_room_coverage is not None
                and float(validation_mean_min_room_coverage)
                >= LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE
            ),
            "room_partition_contract": (
                room_partition is not None
                and room_partition.reachable_cells == 22268
                and room_partition.room_count == 8
            ),
        } if all_room else {}),
        "target_estimator_contract": trainer is not None and (
            trainer.config.target_estimator == ("double_dqn" if double_dqn else "dqn")
            and trainer.config.model_id == (
                "FACTORIZED-MATCHING-DOUBLE-DQN-V1"
                if double_dqn else "FACTORIZED-MATCHING-JOINT-Q-V1"
            )
        ),
    }
    status = "PASS" if error_text is None and all(checks.values()) else "PARTIAL"
    summary = {
        "schema_version": (
            "terra085-isaac3d-double-dqn-all-room-ideal-path-long-horizon-v1"
            if all_room else (
                "terra078-isaac3d-double-dqn-ideal-path-long-horizon-v1"
                if ideal_path else (
                "terra072-isaac3d-exact-matching-double-dqn-long-horizon-v1"
                if double_dqn else (
                    "terra059-isaac3d-joint-q-long-horizon-v1"
                    if long_horizon else "terra025-isaac3d-joint-q-full-training-v1"
                )
                )
            )
        ),
        "status": status,
        "task_id": (
            "TERRA-085" if all_room else (
                "TERRA-078" if ideal_path else (
                "TERRA-072" if double_dqn else (
                    "TERRA-059" if long_horizon else "TERRA-025"
                )
                )
            )
        ),
        "experiment_id": args.experiment_id,
        "run_id": args.run_id, "device": args.device, "config_sha256": config_sha256,
        "counts": {
            "training_scenarios": train_episodes, "training_decisions": train_decisions,
            "transitions_collected": 0 if trainer is None else trainer.transitions_collected,
            "optimizer_steps": 0 if trainer is None else trainer.updates,
            "backward_calls": update_rows,
            "target_sync_count": 0 if trainer is None else trainer.target_sync_count,
            "validation_scenarios": validation_episodes, "validation_decisions": validation_decisions,
            "explicit_resets": 0 if session is None else session.episode_reset_count,
            "physics_steps": 0 if session is None else session.physics_steps,
            "ideal_navigation_batches": (
                0 if session is None else session.ideal_navigation_batch_count
            ),
            "ideal_navigation_pose_writes": (
                0 if session is None else session.ideal_navigation_pose_write_count
            ),
            "ideal_navigation_forward_updates": (
                0 if session is None else session.ideal_navigation_forward_count
            ),
        },
        "validation_isolation": {
            "optimizer_step_delta": validation_optimizer_delta,
            "replay_size_delta": validation_replay_delta,
            "transition_count_delta": validation_transition_delta,
        },
        "training_metrics": {
            "episode_return_m2": _stats(train_returns),
            "final_coverage": _stats(train_final_coverages),
            **({
                "final_minimum_room_coverage": training_min_room_coverage_stats,
            } if all_room else {}),
        },
        "validation_metrics": {
            "episode_return_m2": _stats(validation_returns),
            "final_coverage": validation_coverage_stats,
            **({
                "final_minimum_room_coverage": validation_min_room_coverage_stats,
            } if all_room else {}),
        },
        "algorithm": algorithm_contract,
        "motion_model": motion_contract,
        **({
            "room_coverage_contract": room_partition.contract_payload(),
        } if all_room and room_partition is not None else {}),
        "episode_lifecycle": {
            "success_coverage": LONG_HORIZON_SUCCESS_COVERAGE if long_horizon else None,
            "episode_horizon_s": LONG_HORIZON_SECONDS if long_horizon else None,
            "max_decisions": protocol.decisions_per_scenario,
            "minimum_validation_mean_coverage": (
                LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE
                if long_horizon and not all_room else None
            ),
            **({
                "minimum_validation_mean_minimum_room_coverage": (
                    LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE
                ),
                "success_definition": (
                    "global_and_every_declared_region_coverage_at_least_0.99"
                ),
            } if all_room else {}),
            "training_successes": train_successes,
            "validation_successes": validation_successes,
            "training_end_reasons": train_end_reasons,
            "validation_end_reasons": validation_end_reasons,
        },
        "gradient_diagnosis": None if trainer is None else trainer.grad_clip_diagnosis(),
        "initial_model_sha256": initial_model_sha256,
        "final_model_sha256": final_model_sha256,
        "checkpoint_model_sha256": checkpoint_model_sha256,
        "max_reset_xy_error_m": max_reset_xy_error_m,
        "max_reset_yaw_error_rad": max_reset_yaw_error_rad,
        "max_control_displacement_m": max_control_displacement_m,
        "max_ideal_pose_displacement_m": max_ideal_pose_displacement_m,
        "max_ideal_pose_target_error_m": max_ideal_pose_target_error_m,
        "checks": checks,
        "runtime_counts": {
            "external_2d_vendor_environments": 0,
            "isaac3d_scene_sessions": int(session is not None),
            "isaac3d_physical_sessions": int(session is not None and not ideal_path),
            "isaac3d_ideal_path_sessions": int(session is not None and ideal_path),
            "optimizer_objects_used_for_training": int(trainer is not None),
            "validation_optimizer_steps": 0 if validation_optimizer_delta is None else validation_optimizer_delta,
            "root_pose_teleports_during_navigation": (
                0 if session is None else session.ideal_navigation_pose_write_count
            ),
        },
        "asset_contract_status": asset_contract["status"],
        "validation_root": validation_root.as_posix(),
        "error": error_text, "traceback": traceback_text,
    }
    _write_json(run_root / "summary.json", summary)
    validation_summary = {
        "schema_version": (
            "terra085-double-dqn-all-room-ideal-path-held-out-validation-v1"
            if all_room else (
                "terra078-double-dqn-ideal-path-held-out-validation-v1"
                if ideal_path else (
                "terra072-double-dqn-held-out-validation-v1"
                if double_dqn else (
                    "terra059-held-out-validation-v1"
                    if long_horizon else "terra025-held-out-validation-v1"
                )
                )
            )
        ), "status": status,
        "run_id": args.run_id, "checkpoint_model_sha256": checkpoint_model_sha256,
        "algorithm": algorithm_contract,
        "motion_model": motion_contract,
        "scenarios": validation_episodes, "decisions": validation_decisions,
        "optimizer_step_delta": validation_optimizer_delta,
        "replay_size_delta": validation_replay_delta,
        "transition_count_delta": validation_transition_delta,
        "episode_return_m2": _stats(validation_returns),
        "final_coverage": validation_coverage_stats,
        **({
            "final_minimum_room_coverage": validation_min_room_coverage_stats,
            "room_coverage_contract": room_partition.contract_payload(),
        } if all_room and room_partition is not None else {}),
        "success_coverage": LONG_HORIZON_SUCCESS_COVERAGE if long_horizon else None,
        "minimum_mean_coverage": (
            LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE
            if long_horizon and not all_room else None
        ),
        **({
            "minimum_mean_minimum_room_coverage": (
                LONG_HORIZON_MIN_VALIDATION_MEAN_COVERAGE
            ),
        } if all_room else {}),
        "successes": validation_successes, "end_reasons": validation_end_reasons,
        "error": error_text,
    }
    _write_json(validation_root / "summary.json", validation_summary)

    run_names = [name for name in (
        "asset_contract.json", "config.json", "progress.json", "training_decisions.jsonl",
        "training_episodes.jsonl", "updates.jsonl", "checkpoint_latest.pt", "checkpoint.pt",
        "checkpoint_partial.pt", "summary.json", "room_partition.json",
    ) if (run_root / name).is_file()]
    validation_names = [name for name in (
        "asset_contract.json", "validation_decisions.jsonl", "validation_episodes.jsonl",
        "summary.json", "room_partition.json",
    ) if (validation_root / name).is_file()]
    _write_json(run_root / "manifest.json", {
        "schema_version": (
            "terra085-double-dqn-all-room-ideal-path-training-manifest-v1"
            if all_room else (
                "terra078-double-dqn-ideal-path-training-manifest-v1"
                if ideal_path else (
                "terra072-double-dqn-training-manifest-v1" if double_dqn else (
                    "terra059-training-manifest-v1" if long_horizon
                    else "terra025-training-manifest-v1"
                )
                )
            )
        ), "run_id": args.run_id,
        "artifacts": {name: {"sha256": _sha256(run_root / name), "bytes": (run_root / name).stat().st_size} for name in run_names},
        "validation_root": validation_root.as_posix(),
    })
    _write_json(validation_root / "manifest.json", {
        "schema_version": (
            "terra085-double-dqn-all-room-ideal-path-validation-manifest-v1"
            if all_room else (
                "terra078-double-dqn-ideal-path-validation-manifest-v1"
                if ideal_path else (
                "terra072-double-dqn-validation-manifest-v1" if double_dqn else (
                    "terra059-validation-manifest-v1" if long_horizon
                    else "terra025-validation-manifest-v1"
                )
                )
            )
        ), "run_id": args.run_id,
        "artifacts": {name: {"sha256": _sha256(validation_root / name), "bytes": (validation_root / name).stat().st_size} for name in validation_names},
    })
    print(json.dumps({
        "status": status, "run_root": run_root.as_posix(),
        "validation_root": validation_root.as_posix(), "counts": summary["counts"],
        "error": error_text,
    }, sort_keys=True, allow_nan=False), flush=True)
    sys.stdout.flush()
    os._exit(0 if status == "PASS" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
