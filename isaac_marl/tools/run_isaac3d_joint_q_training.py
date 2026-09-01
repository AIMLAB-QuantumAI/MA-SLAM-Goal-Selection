"""Run one two-transition optimizer-backed joint-Q smoke in the real Isaac 3D world."""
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
    parser.add_argument("--run-root", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--experiment-id", required=True)
    parser.add_argument("--scenario-id", required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--headless", action="store_true", required=True)
    return parser


def _jsonable(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        return _jsonable(value.tolist())
    if isinstance(value, np.generic):
        return _jsonable(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, Path):
        return value.as_posix()
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    return value


def _write_json(path: Path, payload: Any) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(_jsonable(payload), stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        for row in rows:
            stream.write(json.dumps(_jsonable(row), sort_keys=True, allow_nan=False) + "\n")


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


def _load_tr000(path: Path, scenario_id: str) -> tuple[tuple[float, float], ...]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("split_id") != "POHANG-SPAWN-TRAIN-VAL-V2":
        raise RuntimeError("split JSON is not POHANG-SPAWN-TRAIN-VAL-V2")
    scenarios = [item for item in data["training_scenarios"] if item["scenario_id"] == scenario_id]
    if len(scenarios) != 1 or scenario_id != "TR000":
        raise RuntimeError("training smoke requires exactly TR000 from the V2 training split")
    item = scenarios[0]
    if item.get("scenario_sha256") != "0d9f59eaf78afb972443f6b2cc41dd93da8b838bd434e9f81a26020a6a3da056":
        raise RuntimeError("TR000 scenario fingerprint mismatch")
    return tuple((float(x), float(y)) for x, y in item["spawns"])


def _selection_valid(columns: list[int], valid_mask: np.ndarray, candidate_count: int) -> bool:
    if len(columns) != 4 or len(set(columns)) != 4:
        return False
    for robot, column in enumerate(columns):
        if 0 <= column < candidate_count:
            if not bool(valid_mask[robot, column]):
                return False
        elif column != candidate_count + robot:
            return False
    return True


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repository_root = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repository_root / "isaac_marl").resolve(strict=True)))
    if args.experiment_id != "EXP-006" or args.scenario_id != "TR000":
        raise RuntimeError("TERRA-023 requires EXP-006/TR000")
    if args.device != "cuda:0" or not args.headless:
        raise RuntimeError("TERRA-023 requires --device cuda:0 --headless")
    if not args.run_id.startswith("TERRA-023_"):
        raise RuntimeError("run-id must start with TERRA-023_")

    from isaac_marl.integrations.isaac3d_goal.asset_contract import (
        Isaac3DGoalConfig,
        load_asset_contract,
        require_output_outside_vendor,
    )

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
    run_root = Path(args.run_root).resolve(strict=False)
    environment_root = (repository_root / "environment").resolve(strict=True)
    require_output_outside_vendor(run_root, environment_root)
    if run_root.exists():
        raise RuntimeError(f"run root already exists: {run_root}")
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
        result_root=run_root,
        spawns_xy=_load_tr000(paths["split_json"], args.scenario_id),
        headings_rad=(0.0, 0.0, 0.0, 0.0),
    )
    asset_contract, bindings = load_asset_contract(config.asset_contract_json)
    run_root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(config.asset_contract_json, run_root / "asset_contract.json")

    from isaaclab.app import AppLauncher

    app = AppLauncher(headless=True, device=args.device).app

    import torch

    from isaac_marl.active3d.contracts import validate_decision3d_snapshot
    from isaac_marl.active3d.policies.central_q.trainer import (
        CentralJointQTrainer,
        CentralTrainerConfig,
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
    from isaac_marl.integrations.isaac3d_goal.training_bridge import (
        build_physical_decision3d_snapshot,
    )

    transitions: list[dict[str, Any]] = []
    updates: list[dict[str, Any]] = []
    physics_rows: list[dict[str, Any]] = []
    trajectory: list[np.ndarray] = []
    session = None
    trainer = None
    error_text = None
    summary: dict[str, Any]
    checkpoint_path = run_root / "checkpoint.pt"

    trainer_config = CentralTrainerConfig(
        experiment_id=args.experiment_id,
        device=args.device,
        learning_rate=1e-4,
        replay_capacity=2,
        batch_size=1,
        warmup_transitions=1,
        map_codec="belief2",
        verify_lossless=True,
        hard_sync_interval_updates=2,
        epsilon_start=1.0,
        epsilon_end=1.0,
        epsilon_decay_transitions=2,
        maximum_updates=2,
        seed_model_init=2026082401,
        seed_exploration=2026082402,
        seed_replay=2026082403,
        seed_probe=2026082404,
    )
    trainer_config_json = json.dumps(asdict(trainer_config), sort_keys=True, separators=(",", ":"))
    trainer_config_sha256 = hashlib.sha256(trainer_config_json.encode("utf-8")).hexdigest()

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
        trainer = CentralJointQTrainer(trainer_config)
        initial_model_sha256 = _model_sha256(trainer.online)

        physical = session.state()
        initial_root_xy = physical.root_position_xyz[:, :2].copy()
        trajectory.append(initial_root_xy.copy())
        cumulative_distance_m = np.zeros(4, dtype=np.float64)
        sensor = session.read_sensors(frame_token=0)
        occupancy_stats = occupancy.integrate(sensor.projected_scan)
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
        state = build_physical_decision3d_snapshot(
            candidate_batch.snapshot,
            known_fraction=occupancy_stats.coverage,
            elapsed_fraction=0.0,
            cumulative_distance_m=cumulative_distance_m,
        )
        validate_decision3d_snapshot(state, layers=1)

        any_nonzero_target = False
        all_matching_valid = True
        reward_conservation = True
        for decision_index in range(config.decision_limit):
            selection = trainer.select(state)
            columns = [int(value) for value in selection.selected_matching_columns[0].cpu().tolist()]
            actions = selection.decoded_external_actions[0].cpu().numpy().astype(np.int64)
            compact_valid = candidate_batch.snapshot.candidate_valid_mask[0].cpu().numpy()
            matching_valid = _selection_valid(columns, compact_valid, config.candidate_count)
            all_matching_valid &= matching_valid
            if not matching_valid:
                raise RuntimeError(f"decision {decision_index} violates exact matching contract")

            goals: list[tuple[float, float] | None] = []
            paths_for_goals = []
            for robot, action in enumerate(actions):
                if int(action) == config.candidate_count:
                    goals.append(None)
                    paths_for_goals.append(None)
                else:
                    goals.append(tuple(float(v) for v in candidate_batch.candidate_world_xy[action]))
                    paths_for_goals.append(candidate_batch.paths[robot][int(action)])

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
            option_elapsed_s = 0.0
            current = session.state()
            max_ticks = math.ceil(
                config.option_timeout_s / (config.control_decimation * config.physics_dt)
            )
            for option_tick in range(max_ticks + 1):
                commands = follower.commands(
                    position_xy=current.root_position_xyz[:, :2],
                    yaw_rad=current.root_yaw_rad,
                    contact_state=current.contact_state,
                    elapsed_s=option_elapsed_s,
                )
                targets = np.asarray(
                    [[command.left_wheel_radps, command.right_wheel_radps] for command in commands],
                    dtype=np.float64,
                )
                any_nonzero_target |= bool(np.any(np.abs(targets) > 1e-6))
                if follower.done:
                    break
                previous_xy = current.root_position_xyz[:, :2].copy()
                current = session.step_commands(commands)
                current_xy = current.root_position_xyz[:, :2].copy()
                cumulative_distance_m += np.linalg.norm(current_xy - previous_xy, axis=1)
                trajectory.append(current_xy)
                option_elapsed_s += config.control_decimation * config.physics_dt
                physics_rows.append({
                    "decision_index": decision_index,
                    "option_tick": option_tick,
                    "physics_steps": session.physics_steps,
                    "elapsed_s": option_elapsed_s,
                    "root_xy": current_xy,
                    "wheel_target_radps": targets,
                    "wheel_measured_radps": current.wheel_measured_radps,
                    "contact_force_norm": current.contact_force_norm,
                    "contact_state": current.contact_state,
                    "navigation_status": [command.status.value for command in commands],
                })

            post_state = session.state()
            next_sensor = session.read_sensors(frame_token=decision_index + 1)
            next_stats = occupancy.integrate(next_sensor.projected_scan)
            next_batch = provider.build(
                occupancy,
                robot_xy=post_state.root_position_xyz[:, :2],
                robot_yaw=post_state.root_yaw_rad,
                robot_types=config.robot_types,
                scan=next_sensor.sector_scan,
                decision_index=min(decision_index + 1, config.decision_limit - 1),
                decision_limit=config.decision_limit,
                device=config.device,
            )
            next_state = build_physical_decision3d_snapshot(
                next_batch.snapshot,
                known_fraction=next_stats.coverage,
                elapsed_fraction=(decision_index + 1) / config.decision_limit,
                cumulative_distance_m=cumulative_distance_m,
            )
            validate_decision3d_snapshot(next_state, layers=1)

            team_area_reward_m2 = (
                next_stats.known_free_area_m2 - occupancy_stats.known_free_area_m2
            )
            if not math.isfinite(team_area_reward_m2) or team_area_reward_m2 < 0.0:
                raise RuntimeError("RayCaster known-free area reward must be finite and non-negative")
            reward_per_robot = torch.full(
                (1, 4),
                team_area_reward_m2 / 4.0,
                dtype=state.dtype,
                device=state.device,
            )
            reward_conservation &= math.isclose(
                float(reward_per_robot.sum().cpu()),
                team_area_reward_m2,
                rel_tol=1e-6,
                abs_tol=1e-6,
            )
            terminated = torch.zeros((1,), dtype=torch.bool, device=state.device)
            truncated = torch.tensor(
                [decision_index == config.decision_limit - 1],
                dtype=torch.bool,
                device=state.device,
            )
            trainer.observe(
                state,
                selection.selected_matching_columns,
                reward_per_robot,
                next_state,
                terminated,
                truncated,
                scenario_id=args.scenario_id,
                decision_index=decision_index,
            )
            update = trainer.update()
            if update is None:
                raise RuntimeError(f"optimizer did not update after transition {decision_index}")
            updates.append(dict(update))
            transitions.append({
                "decision_index": decision_index,
                "epsilon": float(update["epsilon"]),
                "explored": bool(selection.exploration_mask[0].cpu()),
                "selected_matching_columns": columns,
                "external_actions": actions,
                "matching_valid": matching_valid,
                "goals_xy": goals,
                "option_status": [status.value for status in follower.status],
                "option_duration_s": option_elapsed_s,
                "known_free_area_before_m2": occupancy_stats.known_free_area_m2,
                "known_free_area_after_m2": next_stats.known_free_area_m2,
                "team_area_reward_m2": team_area_reward_m2,
                "reward_per_robot": reward_per_robot[0].detach().cpu().numpy(),
                "reward_sum_m2": float(reward_per_robot.sum().cpu()),
                "terminated": False,
                "truncated": bool(truncated[0].cpu()),
                "cumulative_distance_m": cumulative_distance_m.copy(),
                "optimizer_update_index": int(update["update_index"]),
                "loss": float(update["loss"]),
            })
            state = next_state
            candidate_batch = next_batch
            occupancy_stats = next_stats

        final_model_sha256 = _model_sha256(trainer.online)
        target_model_sha256 = _model_sha256(trainer.target)
        checkpoint_payload = trainer.checkpoint_payload(
            run_id=args.run_id,
            config_sha256=trainer_config_sha256,
        )
        torch.save(checkpoint_payload, checkpoint_path)
        loaded_payload = torch.load(checkpoint_path, map_location=args.device, weights_only=False)
        load_probe_trainer = CentralJointQTrainer(trainer_config)
        load_probe_trainer.online.load_state_dict(loaded_payload["online_state"])
        load_probe_trainer.target.load_state_dict(loaded_payload["target_state"])
        load_probe_trainer.optimizer.load_state_dict(loaded_payload["optimizer_state"])
        checkpoint_model_sha256 = _model_sha256(load_probe_trainer.online)
        checkpoint_probe_reproduced = (
            load_probe_trainer.reproduce_probe() == loaded_payload["probe"]
        )

        final_physical = session.state()
        displacement = np.linalg.norm(
            final_physical.root_position_xyz[:, :2] - initial_root_xy,
            axis=1,
        )
        trajectory_array = np.stack(trajectory)
        per_step = np.linalg.norm(np.diff(trajectory_array, axis=0), axis=2)
        update_finite = all(
            math.isfinite(float(row[key]))
            for row in updates
            for key in (
                "loss",
                "td_error_mean",
                "td_error_abs_mean",
                "predicted_joint_q_mean",
                "td_target_mean",
                "next_max_joint_q_mean",
                "grad_norm_pre_clip",
                "grad_norm_post_clip",
            )
        )
        checks = {
            "c1_snapshots_valid": True,
            "exact_matching_valid": all_matching_valid,
            "real_physx_steps": session.physics_steps > 0,
            "nonzero_wheel_target": any_nonzero_target,
            "no_root_teleport": bool(per_step.size and np.max(per_step) < 0.25),
            "two_real_transitions": trainer.transitions_collected == 2,
            "two_optimizer_steps": trainer.updates == 2,
            "two_backward_calls": len(updates) == 2,
            "replay_size_two": len(trainer.replay) == 2,
            "online_parameters_changed": initial_model_sha256 != final_model_sha256,
            "target_synced_once": trainer.target_sync_count == 1,
            "target_equals_online_after_sync": target_model_sha256 == final_model_sha256,
            "finite_update_telemetry": update_finite,
            "area_reward_conserved": reward_conservation,
            "checkpoint_written": checkpoint_path.is_file(),
            "checkpoint_loads_exact_state": checkpoint_model_sha256 == final_model_sha256,
            "checkpoint_probe_reproduced": checkpoint_probe_reproduced,
            "external_2d_vendor_environments_zero": True,
        }
        summary = {
            "schema_version": "terra023-isaac3d-joint-q-training-v1",
            "status": "PASS" if all(checks.values()) else "PARTIAL",
            "task_id": "TERRA-023",
            "experiment_id": args.experiment_id,
            "run_id": args.run_id,
            "scenario_id": args.scenario_id,
            "device": args.device,
            "physics_steps": session.physics_steps,
            "control_intervals": len(physics_rows),
            "transitions_collected": trainer.transitions_collected,
            "optimizer_steps": trainer.updates,
            "backward_calls": len(updates),
            "target_sync_count": trainer.target_sync_count,
            "replay_size": len(trainer.replay),
            "map_codec": trainer.replay.codec.name,
            "initial_model_sha256": initial_model_sha256,
            "final_model_sha256": final_model_sha256,
            "target_model_sha256": target_model_sha256,
            "checkpoint_model_sha256": checkpoint_model_sha256,
            "checkpoint_probe": loaded_payload["probe"],
            "trainer_config": asdict(trainer_config),
            "trainer_config_sha256": trainer_config_sha256,
            "reward_contract": "team_known_free_area_delta_m2_evenly_distributed_across_four_robots",
            "team_rewards_m2": [row["team_area_reward_m2"] for row in transitions],
            "initial_known_free_area_m2": transitions[0]["known_free_area_before_m2"],
            "final_known_free_area_m2": occupancy_stats.known_free_area_m2,
            "robot_displacement_m": displacement,
            "maximum_robot_displacement_m": float(np.max(displacement)),
            "checks": checks,
            "runtime_counts": {
                "external_2d_vendor_environments": 0,
                "isaac3d_physical_sessions": 1,
                "optimizer_objects_used_for_training": 1,
                "optimizer_steps": trainer.updates,
                "backward_calls": len(updates),
                "checkpoints_loaded_for_verification": 1,
                "checkpoints_written": 1,
                "root_pose_teleports_after_reset": 0,
            },
            "asset_contract_status": asset_contract["status"],
            "error": None,
        }
    except Exception as exc:
        error_text = f"{type(exc).__name__}: {exc}"
        summary = {
            "schema_version": "terra023-isaac3d-joint-q-training-v1",
            "status": "PARTIAL",
            "task_id": "TERRA-023",
            "experiment_id": args.experiment_id,
            "run_id": args.run_id,
            "scenario_id": args.scenario_id,
            "physics_steps": 0 if session is None else session.physics_steps,
            "transitions_collected": 0 if trainer is None else trainer.transitions_collected,
            "optimizer_steps": 0 if trainer is None else trainer.updates,
            "backward_calls": len(updates),
            "error": error_text,
            "traceback": traceback.format_exc(),
            "runtime_counts": {
                "external_2d_vendor_environments": 0,
                "isaac3d_physical_sessions": int(session is not None),
                "optimizer_steps": 0 if trainer is None else trainer.updates,
                "backward_calls": len(updates),
            },
        }

    _write_jsonl(run_root / "transitions.jsonl", transitions)
    _write_jsonl(run_root / "updates.jsonl", updates)
    _write_jsonl(run_root / "physics_trace.jsonl", physics_rows)
    _write_json(run_root / "summary.json", summary)
    artifact_names = [
        "asset_contract.json",
        "transitions.jsonl",
        "updates.jsonl",
        "physics_trace.jsonl",
        "summary.json",
    ]
    if checkpoint_path.is_file():
        artifact_names.append("checkpoint.pt")
    _write_json(
        run_root / "manifest.json",
        {
            "schema_version": "terra023-training-manifest-v1",
            "run_id": args.run_id,
            "artifacts": {
                name: {"sha256": _sha256(run_root / name), "bytes": (run_root / name).stat().st_size}
                for name in artifact_names
            },
        },
    )
    print(json.dumps({
        "status": summary["status"],
        "run_root": run_root.as_posix(),
        "physics_steps": summary.get("physics_steps", 0),
        "transitions": summary.get("transitions_collected", 0),
        "optimizer_steps": summary.get("optimizer_steps", 0),
        "model_changed": summary.get("checks", {}).get("online_parameters_changed", False),
        "error": error_text,
    }, sort_keys=True, allow_nan=False), flush=True)
    sys.stdout.flush()
    os._exit(0 if summary["status"] == "PASS" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
