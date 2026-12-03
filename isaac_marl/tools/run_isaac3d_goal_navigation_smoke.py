"""Run exactly one bounded real Isaac 3D physical goal-navigation qualification."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import sys
import traceback
from typing import Any

import numpy as np


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", required=True)
    parser.add_argument("--world-usd", required=True)
    parser.add_argument("--textured-world-usd", required=True)
    parser.add_argument("--locobot-usd", required=True)
    parser.add_argument("--stretch-usd", required=True)
    parser.add_argument("--map-pgm", required=True)
    parser.add_argument("--map-yaml", required=True)
    parser.add_argument("--split-json", required=True)
    parser.add_argument("--asset-contract-json", required=True)
    parser.add_argument("--result-root", required=True)
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--scenario-id", required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--headless", action="store_true", required=True)
    return parser


def _write_json(path: Path, payload: Any) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(row, sort_keys=True, allow_nan=False))
            stream.write("\n")


def _jsonable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return _jsonable(value.tolist())
    if isinstance(value, np.generic):
        return _jsonable(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, list):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _load_tr000(path: Path, scenario_id: str) -> tuple[tuple[float, float], ...]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("split_id") != "POHANG-SPAWN-TRAIN-VAL-V2":
        raise RuntimeError("split JSON is not POHANG-SPAWN-TRAIN-VAL-V2")
    scenarios = [item for item in data["training_scenarios"] if item["scenario_id"] == scenario_id]
    if len(scenarios) != 1 or scenario_id != "TR000":
        raise RuntimeError("TASK-019 requires exactly TR000 from the V2 training split")
    item = scenarios[0]
    if item.get("scenario_sha256") != "0d9f59eaf78afb972443f6b2cc41dd93da8b838bd434e9f81a26020a6a3da056":
        raise RuntimeError("TR000 scenario fingerprint mismatch")
    return tuple((float(x), float(y)) for x, y in item["spawns"])


def _selection_record(problem, selected_columns, decoded) -> dict[str, Any]:
    import torch

    selected_edges = problem.valid_mask.gather(2, selected_columns.unsqueeze(2)).squeeze(2)
    sorted_columns = selected_columns.sort(dim=1).values
    unique = bool((sorted_columns[:, 1:] != sorted_columns[:, :-1]).all())
    real = selected_columns < problem.candidate_count
    real_values = selected_columns.masked_select(real)
    real_unique = int(torch.unique(real_values).numel()) == int(real_values.numel())
    return {
        "selected_matching_columns": selected_columns[0].detach().cpu().tolist(),
        "external_actions": decoded.actions[0].detach().cpu().tolist(),
        "idle_mask": decoded.idle_mask[0].detach().cpu().tolist(),
        "selected_edges_valid": bool(selected_edges.all()),
        "matching_columns_unique": unique,
        "real_candidate_columns_unique": real_unique,
    }


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repository_root = Path(args.repository_root).resolve(strict=True)
    package_root = (repository_root / "isaac_marl").resolve(strict=True)
    sys.path.insert(0, str(package_root))

    if args.experiment_id != "EXP-005" or args.scenario_id != "TR000":
        raise RuntimeError("TASK-019 requires EXP-005 and TR000")
    if args.device != "cuda:0" or not args.headless:
        raise RuntimeError("TASK-019 requires --device cuda:0 --headless")

    paths = {
        name: Path(value).resolve(strict=True)
        for name, value in {
            "world_usd": args.world_usd,
            "textured_world_usd": args.textured_world_usd,
            "locobot_usd": args.locobot_usd,
            "stretch_usd": args.stretch_usd,
            "map_pgm": args.map_pgm,
            "map_yaml": args.map_yaml,
            "split_json": args.split_json,
            "asset_contract_json": args.asset_contract_json,
        }.items()
    }
    result_root = Path(args.result_root).resolve(strict=False)
    spawns = _load_tr000(paths["split_json"], args.scenario_id)

    from isaaclab.app import AppLauncher

    app = AppLauncher(headless=True, device=args.device).app

    import torch

    from isaac_marl.goal_assignment.exact_matching import solve_exact_max_weight_matching
    from isaac_marl.goal_assignment.heuristic_utility import (
        RevenueHeuristicConfig,
        compute_revenue_heuristic_utilities,
    )
    from isaac_marl.goal_assignment.matching_problem import (
        assemble_matching_problem,
        decode_matching_columns,
    )
    from isaac_marl.integrations.isaac3d_goal.asset_contract import (
        Isaac3DGoalConfig,
        load_asset_contract,
        require_output_outside_vendor,
    )
    from isaac_marl.integrations.isaac3d_goal.candidate_provider import FrontierCandidateProvider
    from isaac_marl.integrations.isaac3d_goal.goal_follower import (
        DeterministicGoalFollower,
        FollowerConfig,
    )
    from isaac_marl.integrations.isaac3d_goal.occupancy_projection import (
        GroundPlaneOccupancy,
        load_validated_reachable_component,
    )
    from isaac_marl.integrations.isaac3d_goal.physics_session import Isaac3DPhysicsSession
    from isaac_marl.learning.factorized_joint_q import FactorizedJointQNetwork

    environment_root = (repository_root / "environment").resolve(strict=True)
    require_output_outside_vendor(result_root, environment_root)
    if result_root.exists():
        raise RuntimeError(f"result root already exists; refusing a second smoke: {result_root}")
    config = Isaac3DGoalConfig(
        repository_root=repository_root,
        environment_root=environment_root,
        world_usd=paths["world_usd"],
        textured_world_usd=paths["textured_world_usd"],
        locobot_usd=paths["locobot_usd"],
        stretch_usd=paths["stretch_usd"],
        map_pgm=paths["map_pgm"],
        map_yaml=paths["map_yaml"],
        asset_contract_json=paths["asset_contract_json"],
        result_root=result_root,
        spawns_xy=spawns,
        headings_rad=(0.0, 0.0, 0.0, 0.0),
    )
    asset_contract, bindings = load_asset_contract(config.asset_contract_json)

    result_root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(config.asset_contract_json, result_root / "asset_contract.json")
    (result_root / "figures").mkdir(exist_ok=False)

    decision_rows: list[dict[str, Any]] = []
    physics_rows: list[dict[str, Any]] = []
    trajectories: list[np.ndarray] = []
    trajectory_time: list[float] = []
    goal_distances: list[np.ndarray] = []
    goal_distance_valid: list[np.ndarray] = []
    body_speeds: list[np.ndarray] = []
    contact_forces: list[np.ndarray] = []
    coverage_trace: list[float] = []
    known_free_trace: list[float] = []
    known_occupied_trace: list[float] = []
    frontier_history: list[np.ndarray] = []
    initial_q_record: dict[str, Any] = {}
    error_text = None
    summary: dict[str, Any] = {}
    session = None

    try:
        reachable = load_validated_reachable_component(
            config.map_pgm,
            config.map_yaml,
            occupancy_cell=config.occupancy_cell,
            seed_world_xy=config.spawns_xy[0],
            expected_shape=config.occupancy_shape,
            expected_denominator=22268,
        )
        occupancy = GroundPlaneOccupancy(
            shape=config.occupancy_shape,
            cell=config.occupancy_cell,
            origin_xy=config.occupancy_origin_xy,
            reachable_mask=reachable,
        )
        provider = FrontierCandidateProvider(
            candidate_count=config.candidate_count,
            max_goal_cost_m=config.max_goal_cost_m,
        )
        session = Isaac3DPhysicsSession(config, bindings)
        session.setup()

        physical = session.state()
        initial_root_xy = physical.root_position_xyz[:, :2].copy()
        trajectories.append(initial_root_xy.copy())
        trajectory_time.append(0.0)
        sensor = session.read_sensors(frame_token=0)
        occupancy_stats = occupancy.integrate(sensor.projected_scan)
        coverage_trace.append(occupancy_stats.coverage)
        known_free_trace.append(occupancy_stats.known_free_area_m2)
        known_occupied_trace.append(occupancy_stats.known_occupied_area_m2)
        candidate_batch = provider.build(
            occupancy,
            robot_xy=physical.root_position_xyz[:, :2],
            robot_yaw=physical.root_yaw_rad,
            robot_types=config.robot_types,
            scan=sensor.sector_scan,
            decision_index=0,
            decision_limit=config.decision_limit,
            device=config.device,
        )

        torch.manual_seed(2026072119)
        network = FactorizedJointQNetwork().to(config.device)
        network.eval()
        with torch.no_grad():
            q_output = network(candidate_batch.snapshot)
        q_problem = assemble_matching_problem(
            q_output.candidate_q,
            q_output.idle_q,
            candidate_batch.snapshot.candidate_valid_mask,
        )
        q_matching = solve_exact_max_weight_matching(
            q_problem.utilities,
            q_problem.valid_mask,
        )
        q_decoded = decode_matching_columns(q_problem, q_matching.selected_columns)
        q_selection = _selection_record(q_problem, q_matching.selected_columns, q_decoded)
        initial_q_record = {
            "candidate_q_shape": list(q_output.candidate_q.shape),
            "idle_q_shape": list(q_output.idle_q.shape),
            "candidate_q_finite": bool(torch.isfinite(q_output.candidate_q).all()),
            "idle_q_finite": bool(torch.isfinite(q_output.idle_q).all()),
            "checkpoint_loaded": False,
            "fresh_untrained_network": True,
            "exact_matching": q_selection,
            "exact_matching_valid": q_selection["selected_edges_valid"]
            and q_selection["matching_columns_unique"]
            and q_selection["real_candidate_columns_unique"],
            "private_idle_valid": all(
                (column < config.candidate_count)
                or (column == config.candidate_count + robot)
                for robot, column in enumerate(q_selection["selected_matching_columns"])
            ),
        }

        initial_known_free = occupancy_stats.known_free_area_m2
        all_option_status: list[list[str]] = []
        global_control_tick = 0
        any_nonzero_target = False
        all_selection_valid = True
        all_matching_unique = True
        min_goal_progress = np.zeros(4, dtype=np.float64)

        for decision_index in range(config.decision_limit):
            snapshot = candidate_batch.snapshot
            real_candidate_count = int(snapshot.candidate_slot_mask.sum().detach().cpu())
            if real_candidate_count < 1:
                raise RuntimeError(f"decision {decision_index} has no real frontier candidate")
            utility = compute_revenue_heuristic_utilities(
                snapshot.pair_features,
                snapshot.candidate_features,
                config=RevenueHeuristicConfig(
                    information_gain_weight=3.0,
                    path_cost_weight=1.0,
                    idle_utility=0.0,
                ),
            )
            problem = assemble_matching_problem(
                utility.candidate_utilities,
                utility.idle_utilities,
                snapshot.candidate_valid_mask,
            )
            matching = solve_exact_max_weight_matching(problem.utilities, problem.valid_mask)
            decoded = decode_matching_columns(problem, matching.selected_columns)
            selection = _selection_record(problem, matching.selected_columns, decoded)
            all_selection_valid &= selection["selected_edges_valid"]
            all_matching_unique &= selection["matching_columns_unique"]

            actions = decoded.actions[0].detach().cpu().numpy().astype(np.int64)
            goals: list[tuple[float, float] | None] = []
            paths_for_goals = []
            for robot, action in enumerate(actions):
                if int(action) == config.candidate_count:
                    goals.append(None)
                    paths_for_goals.append(None)
                else:
                    goals.append(tuple(float(value) for value in candidate_batch.candidate_world_xy[action]))
                    paths_for_goals.append(candidate_batch.paths[robot][int(action)])
            pre_state = session.state()
            start_distance = np.asarray(
                [
                    np.nan if goal is None else math.dist(tuple(pre_state.root_position_xyz[r, :2]), goal)
                    for r, goal in enumerate(goals)
                ],
                dtype=np.float64,
            )
            follower = DeterministicGoalFollower(
                FollowerConfig(
                    goal_tolerance_m=config.goal_tolerance,
                    lookahead_m=config.lookahead_m,
                    heading_gain=config.heading_gain,
                    linear_gain=config.linear_gain,
                    option_timeout_s=config.option_timeout_s,
                    linear_speed_limits=config.linear_speed_limits,
                    angular_speed_limits=config.angular_speed_limits,
                    wheel_radii=config.wheel_radii,
                    wheel_bases=config.wheel_bases,
                    stop_on_obstacle_contact=config.stop_on_obstacle_contact,
                ),
                occupancy=occupancy,
                goals_xy=goals,
                paths=paths_for_goals,
                joint_ids=session.wheel_joint_ids,
            )

            option_elapsed = 0.0
            current = pre_state
            max_ticks = math.ceil(
                config.option_timeout_s
                / (config.control_decimation * config.physics_dt)
            )
            for option_tick in range(max_ticks + 1):
                commands = follower.commands(
                    position_xy=current.root_position_xyz[:, :2],
                    yaw_rad=current.root_yaw_rad,
                    contact_state=current.contact_state,
                    elapsed_s=option_elapsed,
                )
                targets = np.asarray(
                    [[command.left_wheel_radps, command.right_wheel_radps] for command in commands],
                    dtype=np.float64,
                )
                any_nonzero_target |= bool(np.any(np.abs(targets) > 1e-6))
                distance_valid = np.asarray(
                    [command.goal_distance_m is not None for command in commands], dtype=np.bool_
                )
                distances = np.asarray(
                    [0.0 if command.goal_distance_m is None else command.goal_distance_m for command in commands],
                    dtype=np.float64,
                )
                if follower.done:
                    break
                current = session.step_commands(commands)
                option_elapsed += config.control_decimation * config.physics_dt
                global_control_tick += 1
                trajectories.append(current.root_position_xyz[:, :2].copy())
                trajectory_time.append(global_control_tick * config.control_decimation * config.physics_dt)
                goal_distances.append(distances.copy())
                goal_distance_valid.append(distance_valid.copy())
                body_speeds.append(np.linalg.norm(current.root_linear_velocity_xyz[:, :2], axis=1))
                contact_forces.append(current.contact_force_norm.copy())
                physics_rows.append(
                    _jsonable(
                        {
                            "control_tick": global_control_tick,
                            "physics_steps": session.physics_steps,
                            "decision_index": decision_index,
                            "option_tick": option_tick,
                            "elapsed_s": option_elapsed,
                            "root_pose": np.concatenate(
                                (current.root_position_xyz, current.root_yaw_rad[:, None]), axis=1
                            ),
                            "root_twist": np.concatenate(
                                (
                                    current.root_linear_velocity_xyz,
                                    current.root_angular_velocity_xyz,
                                ),
                                axis=1,
                            ),
                            "wheel_target_radps": targets,
                            "wheel_measured_velocity_radps": current.wheel_measured_radps,
                            "explicit_wheel_joint_ids": session.wheel_joint_ids,
                            "contact_force_norm": current.contact_force_norm,
                            "contact_state": current.contact_state,
                            "lidar_frame_token": sensor.projected_scan.frame_token,
                            "lidar_beam_counts": sensor.beam_counts,
                            "lidar_hit_counts": sensor.hit_counts,
                            "goal_distance_m": distances,
                            "goal_distance_valid": distance_valid,
                            "navigation_status": [command.status.value for command in commands],
                        }
                    )
                )

            post_state = session.state()
            final_distance = np.asarray(
                [
                    np.nan if goal is None else math.dist(tuple(post_state.root_position_xyz[r, :2]), goal)
                    for r, goal in enumerate(goals)
                ],
                dtype=np.float64,
            )
            progress = np.where(
                np.isfinite(start_distance), start_distance - final_distance, 0.0
            )
            min_goal_progress = np.maximum(min_goal_progress, progress)
            all_option_status.append([status.value for status in follower.status])

            sensor = session.read_sensors(frame_token=decision_index + 1)
            next_stats = occupancy.integrate(sensor.projected_scan)
            coverage_trace.append(next_stats.coverage)
            known_free_trace.append(next_stats.known_free_area_m2)
            known_occupied_trace.append(next_stats.known_occupied_area_m2)
            next_candidate_batch = provider.build(
                occupancy,
                robot_xy=post_state.root_position_xyz[:, :2],
                robot_yaw=post_state.root_yaw_rad,
                robot_types=config.robot_types,
                scan=sensor.sector_scan,
                decision_index=min(decision_index + 1, config.decision_limit - 1),
                decision_limit=config.decision_limit,
                device=config.device,
            )
            frontier_history.append(candidate_batch.candidate_world_xy.copy())
            decision_rows.append(
                _jsonable(
                    {
                        "decision_index": decision_index,
                        "snapshot_shapes": {
                            field: list(getattr(snapshot, field).shape)
                            for field in (
                                "pair_features",
                                "candidate_features",
                                "candidate_slot_mask",
                                "candidate_valid_mask",
                                "map_features",
                                "scalars",
                                "robot_type",
                                "scan",
                            )
                        },
                        "real_candidate_count": real_candidate_count,
                        "valid_candidate_edges": int(snapshot.candidate_valid_mask.sum().detach().cpu()),
                        "heuristic": "3 * information_gain - path_cost",
                        "selection": selection,
                        "goals_xy": goals,
                        "start_goal_distance_m": start_distance,
                        "final_goal_distance_m": final_distance,
                        "goal_progress_m": progress,
                        "option_duration_s": option_elapsed,
                        "option_status": [status.value for status in follower.status],
                        "occupancy_before": occupancy_stats.__dict__,
                        "occupancy_after": next_stats.__dict__,
                        "lidar_beam_counts": sensor.beam_counts,
                        "lidar_hit_counts": sensor.hit_counts,
                        "matching_total_utility": matching.total_utility.detach().cpu().tolist(),
                    }
                )
            )
            occupancy_stats = next_stats
            candidate_batch = next_candidate_batch

        final_state = session.state()
        displacement = np.linalg.norm(
            final_state.root_position_xyz[:, :2] - initial_root_xy, axis=1
        )
        trajectory_array = np.stack(trajectories, axis=0)
        per_step_displacement = (
            np.linalg.norm(np.diff(trajectory_array, axis=0), axis=2)
            if trajectory_array.shape[0] > 1
            else np.zeros((0, 4))
        )
        contact_array = (
            np.stack(contact_forces, axis=0) if contact_forces else np.zeros((0, 4))
        )
        goal_array = (
            np.stack(goal_distances, axis=0) if goal_distances else np.zeros((0, 4))
        )
        goal_valid_array = (
            np.stack(goal_distance_valid, axis=0)
            if goal_distance_valid
            else np.zeros((0, 4), dtype=np.bool_)
        )
        speed_array = np.stack(body_speeds, axis=0) if body_speeds else np.zeros((0, 4))
        frontier_array = (
            np.stack(frontier_history, axis=0)
            if frontier_history
            else np.zeros((0, config.candidate_count, 2))
        )
        finite_all = all(
            np.isfinite(array).all()
            for array in (
                trajectory_array,
                speed_array,
                contact_array,
                goal_array,
                np.asarray(coverage_trace),
                np.asarray(known_free_trace),
            )
        )
        lidar_valid = all(
            tuple(row["lidar_beam_counts"]) == tuple(config.lidar_beams)
            for row in decision_rows
        )
        checks = {
            "isaac_sim_launched": bool(app is not None),
            "physx_steps_positive": session.physics_steps > 0,
            "physical_environments": config.num_envs == 1,
            "four_articulations": session.articulation_count == 4,
            "eight_wheel_joints": sum(len(item) for item in session.wheel_joint_ids) == 8,
            "explicit_wheel_joint_ids": all(
                row["explicit_wheel_joint_ids"] == _jsonable(session.wheel_joint_ids)
                for row in physics_rows
            ),
            "nonzero_wheel_target": any_nonzero_target,
            "root_translation_ge_0_25m": bool(np.max(displacement) >= 0.25),
            "selected_goal_distance_decreased": bool(np.max(min_goal_progress) > 0.0),
            "lidar_expected_beams_every_robot": lidar_valid,
            "occupancy_known_free_increased": occupancy_stats.known_free_area_m2 > initial_known_free,
            "real_candidate_exists": all(row["real_candidate_count"] >= 1 for row in decision_rows),
            "selected_edges_valid": all_selection_valid,
            "matching_columns_unique": all_matching_unique,
            "contacts_finite": bool(np.isfinite(contact_array).all()),
            "no_root_teleport": bool(
                per_step_displacement.size == 0 or np.max(per_step_displacement) < 0.25
            ),
            "all_finite": finite_all,
            "task017_candidate_q_shape": initial_q_record["candidate_q_shape"] == [1, 4, 32],
            "task017_idle_q_shape": initial_q_record["idle_q_shape"] == [1, 4],
            "task017_q_finite": initial_q_record["candidate_q_finite"]
            and initial_q_record["idle_q_finite"],
            "task017_exact_matching_valid": initial_q_record["exact_matching_valid"],
            "task017_private_idle_valid": initial_q_record["private_idle_valid"],
        }
        status = "PASS" if all(checks.values()) else "PARTIAL"
        summary = _jsonable(
            {
                "schema_version": "task019-isaac3d-goal-smoke-v1",
                "status": status,
                "task_id": "TASK-019",
                "experiment_id": args.experiment_id,
                "scenario_id": args.scenario_id,
                "device": config.device,
                "headless": True,
                "num_envs": config.num_envs,
                "robot_count": config.robot_count,
                "candidate_count": config.candidate_count,
                "physics_dt_s": config.physics_dt,
                "control_decimation": config.control_decimation,
                "physics_steps": session.physics_steps,
                "high_level_decisions": len(decision_rows),
                "articulation_count": session.articulation_count,
                "runtime_wheel_joint_ids": session.wheel_joint_ids,
                "runtime_wheel_joint_names": session.wheel_joint_names,
                "initial_root_xy": initial_root_xy,
                "final_root_xy": final_state.root_position_xyz[:, :2],
                "robot_displacement_m": displacement,
                "maximum_robot_displacement_m": float(np.max(displacement)),
                "maximum_goal_progress_m": float(np.max(min_goal_progress)),
                "initial_known_free_area_m2": initial_known_free,
                "final_known_free_area_m2": occupancy_stats.known_free_area_m2,
                "final_coverage": occupancy_stats.coverage,
                "reachable_denominator_cells": occupancy_stats.reachable_denominator_cells,
                "contact_force_max": float(np.max(contact_array)) if contact_array.size else 0.0,
                "option_status": all_option_status,
                "task017_compatibility": initial_q_record,
                "checks": checks,
                "runtime_counts": {
                    "external_2d_vendor_environments": 0,
                    "optimizer_objects": 0,
                    "backward_calls": 0,
                    "training_updates": 0,
                    "checkpoints_loaded": 0,
                    "checkpoints_written": 0,
                    "root_pose_teleports_after_reset": 0,
                },
                "asset_contract_status": asset_contract["status"],
            }
        )
        np.savez_compressed(
            result_root / "diagnostic_arrays.npz",
            trajectory_xy=trajectory_array,
            trajectory_time_s=np.asarray(trajectory_time, dtype=np.float64),
            coverage=np.asarray(coverage_trace, dtype=np.float64),
            known_free_area_m2=np.asarray(known_free_trace, dtype=np.float64),
            known_occupied_area_m2=np.asarray(known_occupied_trace, dtype=np.float64),
            goal_distance_m=goal_array,
            goal_distance_valid=goal_valid_array,
            speed_mps=speed_array,
            contact_force_norm=contact_array,
            occupancy_belief=occupancy.belief,
            reachable_mask=occupancy.reachable_mask,
            frontier_xy=frontier_array,
            occupancy_origin_xy=np.asarray(config.occupancy_origin_xy, dtype=np.float64),
            occupancy_cell_m=np.asarray(config.occupancy_cell, dtype=np.float64),
        )
    except Exception as exc:
        error_text = f"{type(exc).__name__}: {exc}"
        summary = {
            "schema_version": "task019-isaac3d-goal-smoke-v1",
            "status": "PARTIAL",
            "task_id": "TASK-019",
            "experiment_id": args.experiment_id,
            "scenario_id": args.scenario_id,
            "error": error_text,
            "traceback": traceback.format_exc(),
            "physics_steps": 0 if session is None else session.physics_steps,
            "high_level_decisions": len(decision_rows),
            "runtime_counts": {
                "external_2d_vendor_environments": 0,
                "optimizer_objects": 0,
                "backward_calls": 0,
                "training_updates": 0,
                "checkpoints_loaded": 0,
                "checkpoints_written": 0,
                "root_pose_teleports_after_reset": 0,
            },
        }

    _write_jsonl(result_root / "decision_trace.jsonl", decision_rows)
    _write_jsonl(result_root / "physics_trace.jsonl", physics_rows)
    _write_json(result_root / "summary.json", summary)
    print(
        json.dumps(
            {
                "status": summary["status"],
                "result_root": result_root.as_posix(),
                "physics_steps": summary.get("physics_steps", 0),
                "high_level_decisions": summary.get("high_level_decisions", 0),
                "maximum_robot_displacement_m": summary.get("maximum_robot_displacement_m"),
                "final_known_free_area_m2": summary.get("final_known_free_area_m2"),
                "error": error_text,
            },
            sort_keys=True,
            allow_nan=False,
        ),
        flush=True,
    )
    sys.stdout.flush()
    os._exit(0 if summary["status"] == "PASS" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
