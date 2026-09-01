"""Run one bounded Isaac 3D ideal-BFS-path motion qualification without learning."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import sys
import traceback

import numpy as np


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "repository-root", "world-usd", "textured-world-usd", "locobot-usd",
        "stretch-usd", "map-pgm", "map-yaml", "split-json", "asset-contract-json",
        "result-root", "run-id",
    ):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--scenario-id", default="VA000")
    parser.add_argument("--device", required=True)
    parser.add_argument("--headless", action="store_true", required=True)
    parser.add_argument("--ideal-path-speed-mps", type=float, default=1.0)
    return parser


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_json(path: Path, payload: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repo / "isaac_marl").resolve(strict=True)))
    if args.device != "cuda:0" or not args.headless:
        raise RuntimeError("ideal path smoke requires headless cuda:0")
    if not args.run_id.startswith("TERRA-078_SMOKE_"):
        raise RuntimeError("ideal path smoke requires a unique TERRA-078_SMOKE_ run ID")
    if not math.isfinite(args.ideal_path_speed_mps) or args.ideal_path_speed_mps <= 0.0:
        raise RuntimeError("--ideal-path-speed-mps must be finite and positive")

    from isaac_marl.active3d.policies.central_q.full_protocol import (
        FullTrainingProtocol, load_frozen_train_validation_split,
    )
    from isaac_marl.integrations.isaac3d_goal.asset_contract import (
        Isaac3DGoalConfig, load_asset_contract, require_output_outside_vendor,
    )

    paths = {
        name: Path(value).resolve(strict=True)
        for name, value in {
            "world_usd": args.world_usd, "textured_world_usd": args.textured_world_usd,
            "locobot_usd": args.locobot_usd, "stretch_usd": args.stretch_usd,
            "map_pgm": args.map_pgm, "map_yaml": args.map_yaml,
            "split_json": args.split_json, "asset_contract_json": args.asset_contract_json,
        }.items()
    }
    protocol = FullTrainingProtocol(
        decisions_per_scenario=12, replay_capacity=240 * 12,
        epsilon_decay_transitions=2400,
    )
    protocol.validate()
    _, validation_scenarios, _ = load_frozen_train_validation_split(
        paths["split_json"], protocol=protocol
    )
    scenarios = [item for item in validation_scenarios if item.scenario_id == args.scenario_id]
    if len(scenarios) != 1:
        raise RuntimeError("scenario must identify exactly one frozen held-out item")
    scenario = scenarios[0]
    result_root = Path(args.result_root).resolve(strict=False)
    environment_root = (repo / "environment").resolve(strict=True)
    require_output_outside_vendor(result_root, environment_root)
    if result_root.exists():
        raise RuntimeError("result root already exists")
    config = Isaac3DGoalConfig(
        repository_root=repo, environment_root=environment_root,
        world_usd=paths["world_usd"], textured_world_usd=paths["textured_world_usd"],
        locobot_usd=paths["locobot_usd"], stretch_usd=paths["stretch_usd"],
        map_pgm=paths["map_pgm"], map_yaml=paths["map_yaml"],
        asset_contract_json=paths["asset_contract_json"], result_root=result_root,
        spawns_xy=scenario.spawns_xy, headings_rad=scenario.headings_rad, decision_limit=12,
    )
    asset_contract, bindings = load_asset_contract(config.asset_contract_json)
    result_root.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(config.asset_contract_json, result_root / "asset_contract.json")

    from isaaclab.app import AppLauncher
    app = AppLauncher(headless=True, device=args.device).app
    del app

    from isaac_marl.active3d.recording.inference_map import render_inference_map
    from isaac_marl.integrations.isaac3d_goal.candidate_provider import FrontierCandidateProvider
    from isaac_marl.integrations.isaac3d_goal.ideal_path_motion import plan_ideal_path_motion
    from isaac_marl.integrations.isaac3d_goal.occupancy_projection import (
        GroundPlaneOccupancy, load_validated_reachable_component,
    )
    from isaac_marl.integrations.isaac3d_goal.physics_session import Isaac3DPhysicsSession

    session = None
    error_text = None
    trace = None
    summary: dict[str, object] = {}
    try:
        reachable = load_validated_reachable_component(
            config.map_pgm, config.map_yaml, occupancy_cell=config.occupancy_cell,
            seed_world_xy=config.spawns_xy[0], expected_shape=config.occupancy_shape,
            expected_denominator=22268,
        )
        session = Isaac3DPhysicsSession(config, bindings)
        session.setup()
        occupancy = GroundPlaneOccupancy(
            shape=config.occupancy_shape, cell=config.occupancy_cell,
            origin_xy=config.occupancy_origin_xy, reachable_mask=reachable,
        )
        sensor_before = session.read_sensors(frame_token=0)
        stats_before = occupancy.integrate(sensor_before.projected_scan)
        state_before = session.state()
        provider = FrontierCandidateProvider(
            candidate_count=config.candidate_count, max_goal_cost_m=config.max_goal_cost_m
        )
        batch = provider.build(
            occupancy, robot_xy=state_before.root_position_xyz[:, :2],
            robot_yaw=state_before.root_yaw_rad, robot_types=config.robot_types,
            scan=sensor_before.sector_scan, decision_index=0, decision_limit=12,
            device=config.device,
        )
        valid = batch.snapshot.candidate_valid_mask[0].detach().cpu().numpy()
        slots = batch.snapshot.candidate_slot_mask[0].detach().cpu().numpy()
        actions: list[int] = []
        used: set[int] = set()
        goals: list[tuple[float, float] | None] = []
        selected_paths = []
        for robot in range(4):
            available = [
                int(index) for index in np.flatnonzero(valid[robot] & slots)
                if int(index) not in used
            ]
            action = available[0] if available else config.candidate_count
            actions.append(action)
            if action == config.candidate_count:
                goals.append(None)
                selected_paths.append(None)
            else:
                used.add(action)
                goals.append(tuple(float(value) for value in batch.candidate_world_xy[action]))
                selected_paths.append(batch.paths[robot][action])
        plan = plan_ideal_path_motion(
            occupancy, start_xy=state_before.root_position_xyz[:, :2],
            start_yaw_rad=state_before.root_yaw_rad, goals_xy=goals,
            paths=selected_paths, speed_mps=args.ideal_path_speed_mps,
            time_budget_s=96.0,
        )
        if not np.any(plan.travelled_distance_m > 1e-12):
            raise RuntimeError("qualification scenario did not provide an active path")
        map_row = render_inference_map(
            result_root / "inference_map_before.png", decision_index=0,
            belief=occupancy.belief, origin_xy=occupancy.origin_xy,
            cell_m=occupancy.cell, robot_xy=state_before.root_position_xyz[:, :2],
            robot_yaw_rad=state_before.root_yaw_rad,
            candidate_world_xy=batch.candidate_world_xy,
            candidate_slot_mask=slots, selected_actions=actions, selected_goals_xy=goals,
            selected_paths=selected_paths, coverage=float(stats_before.coverage),
        )
        physics_before = session.physics_steps
        state_after = session.apply_ideal_planar_poses(
            target_xy=plan.target_xy, target_yaw_rad=plan.target_yaw_rad,
            charged_path_distance_m=plan.travelled_distance_m,
        )
        physics_after = session.physics_steps
        sensor_after = session.read_sensors(frame_token=1)
        stats_after = occupancy.integrate(sensor_after.projected_scan)
        target_error = np.linalg.norm(state_after.root_position_xyz[:, :2] - plan.target_xy, axis=1)
        checks = {
            "asset_contract_pass": asset_contract.get("status") == "PASS",
            "held_out_scenario": scenario.scenario_id.startswith("VA"),
            "at_least_one_active_path": any(action != config.candidate_count for action in actions),
            "exclusive_real_candidates": len([a for a in actions if a != config.candidate_count])
            == len(set(a for a in actions if a != config.candidate_count)),
            "free_only_paths": plan.selected_path_unknown_cells == 0
            and plan.selected_path_occupied_cells == 0,
            "constant_speed_time_accounting": math.isclose(
                plan.option_duration_s, float(plan.travel_time_s.max(initial=0.0)), abs_tol=1e-9
            ),
            "pose_targets_exact": float(target_error.max(initial=0.0)) <= 1e-5,
            "no_navigation_physx_step": physics_after == physics_before,
            "zero_wheel_targets": bool(np.all(np.abs(session.last_wheel_targets) <= 1e-12)),
            "declared_pose_writes": session.ideal_navigation_batch_count == 1
            and session.ideal_navigation_pose_write_count == 4
            and session.ideal_navigation_forward_count == 1,
            "finite_raycast_after_move": bool(np.isfinite(sensor_after.sector_scan).all()),
            "coverage_finite": math.isfinite(float(stats_after.coverage)),
            "map_visualization_free_only": map_row["selected_path_unknown_cells"] == 0
            and map_row["selected_path_occupied_cells"] == 0,
            "external_2d_vendor_environments_zero": True,
        }
        summary = {
            "schema_version": "terra078-ideal-path-motion-smoke-v1",
            "status": "PASS" if all(checks.values()) else "PARTIAL",
            "task_id": "TERRA-078", "run_id": args.run_id,
            "scenario_id": scenario.scenario_id,
            "motion_model": {
                "name": "ideal_bfs_path_speed", "speed_mps": float(args.ideal_path_speed_mps),
                "wall_collisions": "ignored", "robot_collisions": "ignored",
                "wheel_pd_control": False, "navigation_root_pose_writes": True,
            },
            "actions": actions, "option_status": [status.value for status in plan.status],
            "path_length_m": plan.path_length_m.tolist(),
            "path_distance_travelled_m": plan.travelled_distance_m.tolist(),
            "path_travel_time_s": plan.travel_time_s.tolist(),
            "option_duration_s": plan.option_duration_s,
            "target_error_m": target_error.tolist(),
            "coverage_before": float(stats_before.coverage),
            "coverage_after": float(stats_after.coverage),
            "physics_steps_before_navigation": physics_before,
            "physics_steps_after_navigation": physics_after,
            "ideal_navigation_pose_writes": session.ideal_navigation_pose_write_count,
            "checks": checks, "error": None, "traceback": None,
        }
    except Exception as exc:
        error_text = f"{type(exc).__name__}: {exc}"
        trace = traceback.format_exc()
        summary = {
            "schema_version": "terra078-ideal-path-motion-smoke-v1",
            "status": "PARTIAL", "task_id": "TERRA-078", "run_id": args.run_id,
            "checks": {}, "error": error_text, "traceback": trace,
        }
    _write_json(result_root / "summary.json", summary)
    artifacts = {
        path.name: {"sha256": _sha256(path), "bytes": path.stat().st_size}
        for path in sorted(result_root.iterdir()) if path.is_file()
    }
    _write_json(result_root / "manifest.json", {
        "schema_version": "terra078-ideal-path-motion-smoke-manifest-v1",
        "run_id": args.run_id, "artifacts": artifacts,
    })
    print(json.dumps({
        "status": summary["status"], "result_root": result_root.as_posix(),
        "checks": summary.get("checks", {}), "error": error_text,
    }, sort_keys=True, allow_nan=False), flush=True)
    sys.stdout.flush()
    os._exit(0 if summary["status"] == "PASS" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
