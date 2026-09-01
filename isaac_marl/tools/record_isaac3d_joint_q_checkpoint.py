"""Replay one held-out scenario from a joint-Q checkpoint and record actual Isaac RGB."""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
import os
from pathlib import Path
import sys
import traceback
from typing import Any, TextIO


def _sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "repository-root", "checkpoint", "training-config", "source-training-summary",
        "source-training-manifest", "source-validation-decisions", "world-usd",
        "textured-world-usd", "locobot-usd", "stretch-usd", "map-pgm", "map-yaml",
        "split-json", "asset-contract-json", "result-root", "recording-id",
    ):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--scenario-id", default="VA000")
    parser.add_argument("--device", required=True)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--inference-map-viz", action="store_true")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--ideal-presentation-speedup", type=float, default=4.0)
    return parser


def _write_json(path: Path, payload: Any) -> None:
    from isaac_marl.active3d.recording import jsonable

    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(jsonable(payload), stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _append(stream: TextIO, payload: dict[str, Any]) -> None:
    from isaac_marl.active3d.recording import jsonable

    stream.write(json.dumps(jsonable(payload), sort_keys=True, allow_nan=False) + "\n")
    stream.flush()


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _recording_lifecycle(training_config: dict[str, Any]) -> dict[str, Any]:
    protocol = training_config.get("protocol")
    if not isinstance(protocol, dict):
        raise RuntimeError("training config requires a protocol object")
    decision_limit = protocol.get("decisions_per_scenario")
    if not isinstance(decision_limit, int) or isinstance(decision_limit, bool) or decision_limit <= 0:
        raise RuntimeError("protocol decisions_per_scenario must be a positive integer")

    source = training_config.get("episode_lifecycle", {})
    if source is None:
        source = {}
    if not isinstance(source, dict):
        raise RuntimeError("episode_lifecycle must be an object")
    mode = source.get("mode", "legacy_two_decision")
    if mode not in {
        "legacy_two_decision",
        "coverage99_physical_time",
        "coverage99_ideal_path_time",
    }:
        raise RuntimeError(f"unsupported checkpoint recording lifecycle: {mode!r}")
    declared_limit = source.get("max_decisions")
    if declared_limit is not None and declared_limit != decision_limit:
        raise RuntimeError("episode lifecycle max_decisions disagrees with protocol")

    motion = training_config.get("motion_model", {})
    if motion is None:
        motion = {}
    if not isinstance(motion, dict):
        raise RuntimeError("motion_model must be an object")
    ideal_path = mode == "coverage99_ideal_path_time"
    motion_model = str(motion.get("name", "physical_bfs_lookahead_pd"))
    if ideal_path and motion_model != "ideal_bfs_path_speed":
        raise RuntimeError("ideal-path lifecycle requires ideal_bfs_path_speed motion model")
    if not ideal_path and motion_model == "ideal_bfs_path_speed":
        raise RuntimeError("ideal-path motion model requires coverage99_ideal_path_time lifecycle")
    if ideal_path:
        ideal_path_speed_mps = float(motion.get("speed_mps"))
        if not math.isfinite(ideal_path_speed_mps) or ideal_path_speed_mps <= 0.0:
            raise RuntimeError("ideal-path speed_mps must be finite and positive")
        # Isaac3DGoalConfig still owns the unused physical follower field.  Keep its historical
        # positive value without treating it as an ideal-path timeout.
        option_timeout_s = 8.0
    else:
        ideal_path_speed_mps = None
        option_timeout_s = float(source.get("option_timeout_s", 8.0))
        if not math.isfinite(option_timeout_s) or option_timeout_s <= 0.0:
            raise RuntimeError("option_timeout_s must be finite and positive")
    horizon_s = source.get("episode_horizon_s")
    success_coverage = source.get("success_coverage")
    if mode in {"coverage99_physical_time", "coverage99_ideal_path_time"}:
        horizon_s = float(horizon_s)
        success_coverage = float(success_coverage)
        if not math.isfinite(horizon_s) or horizon_s <= 0.0:
            raise RuntimeError("long-horizon episode_horizon_s must be finite and positive")
        if not math.isfinite(success_coverage) or not 0.0 < success_coverage <= 1.0:
            raise RuntimeError("long-horizon success_coverage must be in (0, 1]")
    else:
        horizon_s = None
        success_coverage = None
    return {
        "mode": mode,
        "decision_limit": decision_limit,
        "option_timeout_s": option_timeout_s,
        "episode_horizon_s": horizon_s,
        "success_coverage": success_coverage,
        "motion_model": motion_model,
        "ideal_path_speed_mps": ideal_path_speed_mps,
    }


def _load_source_decisions(
    path: Path, scenario_id: str, *, maximum_decisions: int
) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    selected = [row for row in rows if row.get("scenario_id") == scenario_id]
    if not selected or len(selected) > maximum_decisions:
        raise RuntimeError(
            f"source validation trace requires 1..{maximum_decisions} {scenario_id} decisions"
        )
    indices = [row.get("decision_index") for row in selected]
    if indices != list(range(len(selected))):
        raise RuntimeError(f"source validation trace has non-contiguous {scenario_id} decisions")
    if len(selected) < maximum_decisions and not (
        bool(selected[-1].get("terminated")) or bool(selected[-1].get("truncated"))
    ):
        raise RuntimeError("short source validation trace must end in termination or truncation")
    return selected


def _signed_area_delta(after_m2: float, before_m2: float) -> float:
    reward = float(after_m2) - float(before_m2)
    if not math.isfinite(reward):
        raise RuntimeError("known-free area delta is not finite")
    return reward


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repo / "isaac_marl").resolve(strict=True)))
    if args.device != "cuda:0":
        raise RuntimeError("physical checkpoint recording requires cuda:0")
    if args.headless:
        raise RuntimeError(
            "this Isaac Sim 5.1 stack requires the verified GUI viewport path for RGB capture"
        )
    if not args.recording_id.startswith("TERRA-032_"):
        raise RuntimeError("recording ID must start with TERRA-032_")

    paths = {
        name: Path(value).resolve(strict=True)
        for name, value in {
            "checkpoint": args.checkpoint,
            "training_config": args.training_config,
            "source_training_summary": args.source_training_summary,
            "source_training_manifest": args.source_training_manifest,
            "source_validation_decisions": args.source_validation_decisions,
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
    environment_root = (repo / "environment").resolve(strict=True)
    result_root = Path(args.result_root).resolve(strict=False)
    if result_root == environment_root or environment_root in result_root.parents:
        raise RuntimeError("mutable recording output must remain outside environment/**")
    allowed_result_parent = (
        repo / "results" / "active_exploration" / "isaac3d_checkpoint_recordings"
    ).resolve(strict=False)
    if result_root.parent != allowed_result_parent:
        raise RuntimeError(f"result root must be a direct child of {allowed_result_parent}")
    if result_root.exists():
        raise RuntimeError("recording result root must not already exist")
    result_root.mkdir(parents=True, exist_ok=False)
    inference_map_root = result_root / "inference_maps" if args.inference_map_viz else None
    if inference_map_root is not None:
        inference_map_root.mkdir(parents=False, exist_ok=False)

    if args.width < 1280 or args.height < 720:
        raise RuntimeError("physical evidence recording must be at least 1280x720")
    training_config = _load_json(paths["training_config"])
    lifecycle = _recording_lifecycle(training_config)
    source_decisions = _load_source_decisions(
        paths["source_validation_decisions"],
        args.scenario_id,
        maximum_decisions=lifecycle["decision_limit"],
    )
    source_decision_count = len(source_decisions)
    source_summary = _load_json(paths["source_training_summary"])
    source_manifest = _load_json(paths["source_training_manifest"])
    checkpoint_sha256 = _sha256(paths["checkpoint"])
    source_checkpoint_sha256 = source_manifest["artifacts"]["checkpoint.pt"]["sha256"]

    # GUI Kit must launch before *any* project-package import: the GUI experience supplies its own
    # NumPy extension path and rejects a preloaded Conda NumPy binary.
    from isaaclab.app import AppLauncher

    app_launcher = AppLauncher(headless=False, device=args.device, enable_cameras=True)
    simulation_app = app_launcher.app
    del simulation_app

    import numpy as np
    import torch
    from isaac_marl.active3d.policies.central_q.full_protocol import (
        FullTrainingProtocol, load_frozen_train_validation_split,
    )
    from isaac_marl.active3d.contracts import validate_decision3d_snapshot
    from isaac_marl.active3d.policies.central_q.adapter import to_candidate_decision_snapshot
    from isaac_marl.active3d.policies.central_q.trainer import (
        CHECKPOINT_SCHEMA, CentralJointQTrainer, CentralTrainerConfig,
    )
    from isaac_marl.active3d.recording import (
        CheckpointVideoError, DeterministicVideoWriter, IsaacOverheadRgbCamera,
        VideoSpec, model_state_sha256, selection_is_valid, sha256_file,
    )
    from isaac_marl.integrations.isaac3d_goal.candidate_provider import FrontierCandidateProvider
    from isaac_marl.integrations.isaac3d_goal.goal_follower import (
        DeterministicGoalFollower, FollowerConfig,
    )
    from isaac_marl.integrations.isaac3d_goal.ideal_path_motion import (
        IDEAL_PATH_MOTION_MODEL, plan_ideal_path_motion, sample_ideal_path_pose,
    )
    from isaac_marl.integrations.isaac3d_goal.occupancy_projection import (
        GroundPlaneOccupancy, load_validated_reachable_component,
    )
    from isaac_marl.integrations.isaac3d_goal.physics_session import Isaac3DPhysicsSession
    from isaac_marl.integrations.isaac3d_goal.training_bridge import (
        build_physical_decision3d_snapshot,
    )
    from isaac_marl.integrations.isaac3d_goal.asset_contract import (
        Isaac3DGoalConfig, load_asset_contract,
    )
    from isaac_marl.learning.joint_q_learning import select_joint_epsilon_greedy_action
    from isaac_marl.active3d.recording.inference_map import render_inference_map

    ideal_path = lifecycle["motion_model"] == IDEAL_PATH_MOTION_MODEL
    presentation_speedup = float(args.ideal_presentation_speedup)
    if ideal_path and (
        not math.isfinite(presentation_speedup) or presentation_speedup <= 0.0
    ):
        raise RuntimeError("ideal presentation speedup must be finite and positive")
    # Physical recordings preserve the established 15 Hz sampling contract.  Ideal-path
    # recordings render evidence-only samples at the delivery frame rate.
    spec = VideoSpec(
        width=args.width,
        height=args.height,
        sample_fps=30 if ideal_path else 15,
    )
    spec.validate()
    protocol = FullTrainingProtocol()
    _, validation_scenarios, split_metadata = load_frozen_train_validation_split(
        paths["split_json"], protocol=protocol
    )
    matching_scenarios = [
        item for item in validation_scenarios if item.scenario_id == args.scenario_id
    ]
    if len(matching_scenarios) != 1:
        raise RuntimeError(f"scenario {args.scenario_id!r} is not exactly one frozen held-out entry")
    scenario = matching_scenarios[0]
    config = Isaac3DGoalConfig(
        repository_root=repo,
        environment_root=environment_root,
        world_usd=paths["world_usd"],
        textured_world_usd=paths["textured_world_usd"],
        locobot_usd=paths["locobot_usd"],
        stretch_usd=paths["stretch_usd"],
        map_pgm=paths["map_pgm"],
        map_yaml=paths["map_yaml"],
        asset_contract_json=paths["asset_contract_json"],
        result_root=result_root,
        spawns_xy=scenario.spawns_xy,
        headings_rad=scenario.headings_rad,
        decision_limit=lifecycle["decision_limit"],
        option_timeout_s=lifecycle["option_timeout_s"],
    )
    asset_contract, bindings = load_asset_contract(config.asset_contract_json)

    session = None
    writer = None
    camera = None
    trainer = None
    error_text = None
    traceback_text = None
    video_stats: dict[str, Any] | None = None
    frame_rows: list[dict[str, Any]] = []
    decision_rows: list[dict[str, Any]] = []
    presentation_records: list[dict[str, Any]] = []
    inference_map_rows: list[dict[str, Any]] = []
    frame_hashes: list[str] = []
    luminance_std: list[float] = []
    exact_matching_valid = True
    source_action_match = True
    source_motion_match = True
    finite_physics = True
    nonzero_wheel_target = False
    cumulative_distance_m = np.zeros(4, dtype=np.float64)
    max_control_displacement_m = 0.0
    max_ideal_pose_target_error_m = 0.0
    max_presentation_step_m = 0.0
    selected_path_unknown_cells_total = 0
    selected_path_occupied_cells_total = 0
    reset_xy_error_m = float("inf")
    reset_yaw_error_rad = float("inf")
    initial_coverage = None
    final_coverage = None
    episode_return_m2 = 0.0
    frame_token = 0
    physical_time_s = 0.0
    checkpoint_model_sha256 = None
    checkpoint_probe_reproduced = False
    checkpoint_schema_valid = False
    checkpoint_config_matches = False
    optimizer_steps_before = None
    replay_before = None
    transitions_before = None

    frame_trace_path = result_root / "frame_trace.jsonl"
    decision_trace_path = result_root / "decisions.jsonl"
    try:
        checkpoint = torch.load(paths["checkpoint"], map_location=args.device, weights_only=False)
        checkpoint_schema_valid = checkpoint.get("schema_version") == CHECKPOINT_SCHEMA
        checkpoint_config_matches = (
            checkpoint.get("config_sha256") == training_config.get("config_sha256")
        )
        if not checkpoint_schema_valid or not checkpoint_config_matches:
            raise RuntimeError("checkpoint schema/config identity does not match the full run")
        trainer_payload = dict(training_config["trainer_config"])
        trainer_payload["device"] = args.device
        trainer = CentralJointQTrainer(CentralTrainerConfig(**trainer_payload))
        trainer.online.load_state_dict(checkpoint["online_state"])
        trainer.online.eval()
        checkpoint_model_sha256 = model_state_sha256(trainer.online)
        checkpoint_probe_reproduced = trainer.reproduce_probe() == checkpoint.get("probe")
        if checkpoint_model_sha256 != source_summary.get("checkpoint_model_sha256"):
            raise RuntimeError("loaded model hash does not match source training summary")
        if not checkpoint_probe_reproduced:
            raise RuntimeError("checkpoint deterministic probe did not reproduce")
        optimizer_steps_before = trainer.updates
        replay_before = len(trainer.replay)
        transitions_before = trainer.transitions_collected

        reachable = load_validated_reachable_component(
            config.map_pgm,
            config.map_yaml,
            occupancy_cell=config.occupancy_cell,
            seed_world_xy=config.spawns_xy[0],
            expected_shape=config.occupancy_shape,
            expected_denominator=22268,
        )
        session = Isaac3DPhysicsSession(config, bindings)
        session.setup()
        camera = IsaacOverheadRgbCamera(
            session.sim,
            app=app_launcher.app,
            scratch_root=result_root,
            spec=spec,
        )
        camera.finalize_after_initial_reset()
        start_state = session.reset_episode(
            spawns_xy=scenario.spawns_xy, headings_rad=scenario.headings_rad, settle_steps=20
        )
        reset_xy = np.linalg.norm(
            start_state.root_position_xyz[:, :2] - np.asarray(scenario.spawns_xy), axis=1
        )
        reset_yaw = np.abs(
            (start_state.root_yaw_rad - np.asarray(scenario.headings_rad) + math.pi)
            % (2.0 * math.pi) - math.pi
        )
        reset_xy_error_m = float(reset_xy.max())
        reset_yaw_error_rad = float(reset_yaw.max())
        if reset_xy_error_m > 0.05 or reset_yaw_error_rad > 0.03:
            raise RuntimeError("held-out reset tolerance failed")

        occupancy = GroundPlaneOccupancy(
            shape=config.occupancy_shape,
            cell=config.occupancy_cell,
            origin_xy=config.occupancy_origin_xy,
            reachable_mask=reachable,
        )
        provider = FrontierCandidateProvider(
            candidate_count=config.candidate_count, max_goal_cost_m=config.max_goal_cost_m
        )
        sensor = session.read_sensors(frame_token=frame_token)
        frame_token += 1
        occupancy_stats = occupancy.integrate(sensor.projected_scan)
        initial_coverage = float(occupancy_stats.coverage)
        physical = session.state()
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

        writer = DeterministicVideoWriter(result_root, spec)
        with (
            frame_trace_path.open("x", encoding="utf-8", newline="\n") as frame_stream,
            decision_trace_path.open("x", encoding="utf-8", newline="\n") as decision_stream,
        ):
            def capture_frame(
                *,
                decision_index: int,
                goals: list[Any],
                status: list[str],
                simulated_time_s: float | None = None,
                presentation_phase: str = "source_boundary",
            ) -> None:
                frame_time_s = (
                    physical_time_s if simulated_time_s is None else float(simulated_time_s)
                )
                frame = camera.capture()
                gray = frame.astype(np.float64).mean(axis=2)
                luminance_std.append(float(gray.std()))
                frame_sha = writer.append(
                    frame,
                    hud_lines=(
                        f"EXP-007 checkpoint | held-out {scenario.scenario_id} | epsilon=0",
                        f"decision {decision_index + 1}/{source_decision_count} | "
                        f"{'ideal' if ideal_path else 'physical'} t={frame_time_s:05.2f}s | "
                        f"PhysX steps={session.physics_steps}",
                        "robots=" + np.array2string(
                            session.state().root_position_xyz[:, :2], precision=2, suppress_small=True
                        ),
                        f"goals={goals} | status={status}",
                    ),
                )
                frame_hashes.append(frame_sha)
                current_state = session.state()
                row = {
                    "frame_index": len(frame_rows),
                    "decision_index": decision_index,
                    "physical_time_s": frame_time_s,
                    "presentation_phase": presentation_phase,
                    "motion_model": lifecycle["motion_model"],
                    "physics_steps_total": session.physics_steps,
                    "raw_png_sha256": frame_sha,
                    "root_position_xyz": current_state.root_position_xyz,
                    "root_yaw_rad": current_state.root_yaw_rad,
                    "wheel_measured_radps": current_state.wheel_measured_radps,
                    "contact_force_norm": current_state.contact_force_norm,
                    "contact_state": current_state.contact_state,
                    "goals_xy": goals,
                    "option_status": status,
                    "luminance_std": luminance_std[-1],
                }
                frame_rows.append(row)
                _append(frame_stream, row)

            if not ideal_path:
                capture_frame(decision_index=0, goals=[None] * 4, status=["reset"] * 4)
            for decision_index in range(source_decision_count):
                selection = select_joint_epsilon_greedy_action(
                    trainer.online,
                    to_candidate_decision_snapshot(state),
                    epsilon=0.0,
                    generator=None,
                )
                columns = [
                    int(value)
                    for value in selection.selected_matching_columns[0].detach().cpu().tolist()
                ]
                actions = selection.decoded_external_actions[0].detach().cpu().numpy().astype(np.int64)
                valid_mask = candidate_batch.snapshot.candidate_valid_mask[0].detach().cpu().numpy()
                matching_valid = selection_is_valid(columns, valid_mask, config.candidate_count)
                exact_matching_valid &= matching_valid
                if not matching_valid:
                    raise RuntimeError(f"invalid exact matching at decision {decision_index}")
                expected = source_decisions[decision_index]
                action_match = (
                    columns == [int(value) for value in expected["selected_matching_columns"]]
                    and actions.tolist() == [int(value) for value in expected["external_actions"]]
                )
                source_action_match &= action_match

                goals: list[tuple[float, float] | None] = []
                goal_paths = []
                for robot, action in enumerate(actions):
                    if int(action) == config.candidate_count:
                        goals.append(None)
                        goal_paths.append(None)
                    else:
                        goals.append(
                            tuple(float(value) for value in candidate_batch.candidate_world_xy[action])
                        )
                        goal_paths.append(candidate_batch.paths[robot][int(action)])
                if inference_map_root is not None:
                    decision_physical = session.state()
                    inference_map_rows.append(
                        render_inference_map(
                            inference_map_root / f"decision_{decision_index:03d}.png",
                            belief=occupancy.belief,
                            origin_xy=occupancy.origin_xy,
                            cell_m=occupancy.cell,
                            robot_xy=decision_physical.root_position_xyz[:, :2],
                            robot_yaw_rad=decision_physical.root_yaw_rad,
                            candidate_world_xy=candidate_batch.candidate_world_xy,
                            candidate_slot_mask=candidate_batch.snapshot.candidate_slot_mask[0].detach().cpu().numpy(),
                            selected_paths=goal_paths,
                            selected_goals_xy=goals,
                            selected_actions=actions,
                            decision_index=decision_index,
                            coverage=occupancy_stats.coverage,
                        )
                    )
                option_elapsed_s = 0.0
                control_intervals = 0
                option_start_xy = session.state().root_position_xyz[:, :2].copy()
                option_path_length_m = None
                option_travelled_distance_m = None
                option_travel_time_s = None
                option_euclidean_displacement_m = None
                selected_path_unknown_cells = None
                selected_path_occupied_cells = None
                ideal_pose_update_applied = False
                if ideal_path:
                    remaining_s = float(lifecycle["episode_horizon_s"]) - physical_time_s
                    if remaining_s <= 0.0:
                        raise RuntimeError("ideal-path replay has no remaining simulated time")
                    decision_physical = session.state()
                    plan = plan_ideal_path_motion(
                        occupancy,
                        start_xy=decision_physical.root_position_xyz[:, :2],
                        start_yaw_rad=decision_physical.root_yaw_rad,
                        goals_xy=goals,
                        paths=goal_paths,
                        speed_mps=float(lifecycle["ideal_path_speed_mps"]),
                        time_budget_s=remaining_s,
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
                    if (
                        np.any(target_error > 1e-5)
                        or plan.selected_path_unknown_cells != 0
                        or plan.selected_path_occupied_cells != 0
                    ):
                        raise RuntimeError("ideal-path recording execution contract failed")
                    cumulative_distance_m += plan.travelled_distance_m
                    option_elapsed_s = plan.option_duration_s
                    physical_time_s += option_elapsed_s
                    option_status = [item.value for item in plan.status]
                    option_path_length_m = plan.path_length_m.copy()
                    option_travelled_distance_m = plan.travelled_distance_m.copy()
                    option_travel_time_s = plan.travel_time_s.copy()
                    option_euclidean_displacement_m = plan.euclidean_displacement_m.copy()
                    selected_path_unknown_cells = plan.selected_path_unknown_cells
                    selected_path_occupied_cells = plan.selected_path_occupied_cells
                    selected_path_unknown_cells_total += plan.selected_path_unknown_cells
                    selected_path_occupied_cells_total += plan.selected_path_occupied_cells
                    finite_physics &= all(
                        np.isfinite(array).all()
                        for array in (
                            current.root_position_xyz,
                            current.root_yaw_rad,
                            current.root_linear_velocity_xyz,
                            current.wheel_measured_radps,
                            current.contact_force_norm,
                        )
                    )
                else:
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
                        paths=goal_paths,
                        joint_ids=session.wheel_joint_ids,
                    )
                    current = session.state()
                    max_ticks = math.ceil(
                        config.option_timeout_s / (config.control_decimation * config.physics_dt)
                    )
                    for _ in range(max_ticks + 1):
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
                        nonzero_wheel_target |= bool(np.any(np.abs(targets) > 1e-6))
                        if follower.done:
                            break
                        # Capture before advancing physics.  In particular, never render after the
                        # option's final PhysX step and before the next high-level RayCaster read:
                        # that boundary must stay identical to the headless training runner.
                        capture_frame(
                            decision_index=decision_index,
                            goals=goals,
                            status=[item.value for item in follower.status],
                        )
                        before_xy = current.root_position_xyz[:, :2].copy()
                        current = session.step_commands(commands)
                        after_xy = current.root_position_xyz[:, :2].copy()
                        delta = np.linalg.norm(after_xy - before_xy, axis=1)
                        cumulative_distance_m += delta
                        max_control_displacement_m = max(
                            max_control_displacement_m, float(delta.max())
                        )
                        finite_physics &= all(
                            np.isfinite(array).all()
                            for array in (
                                current.root_position_xyz,
                                current.root_yaw_rad,
                                current.root_linear_velocity_xyz,
                                current.wheel_measured_radps,
                                current.contact_force_norm,
                            )
                        )
                        option_elapsed_s += config.control_decimation * config.physics_dt
                        physical_time_s += config.control_decimation * config.physics_dt
                        control_intervals += 1
                    option_status = [item.value for item in follower.status]

                next_physical = session.state()
                next_sensor = session.read_sensors(frame_token=frame_token)
                frame_token += 1
                next_stats = occupancy.integrate(next_sensor.projected_scan)
                next_batch = provider.build(
                    occupancy,
                    robot_xy=next_physical.root_position_xyz[:, :2],
                    robot_yaw=next_physical.root_yaw_rad,
                    robot_types=config.robot_types,
                    scan=next_sensor.sector_scan,
                    decision_index=min(decision_index + 1, config.decision_limit - 1),
                    decision_limit=config.decision_limit,
                    device=config.device,
                )
                next_state = build_physical_decision3d_snapshot(
                    next_batch.snapshot,
                    known_fraction=next_stats.coverage,
                    elapsed_fraction=(
                        min(1.0, physical_time_s / lifecycle["episode_horizon_s"])
                        if lifecycle["episode_horizon_s"] is not None
                        else (decision_index + 1) / config.decision_limit
                    ),
                    cumulative_distance_m=cumulative_distance_m,
                )
                validate_decision3d_snapshot(next_state, layers=1)
                reward = _signed_area_delta(
                    next_stats.known_free_area_m2, occupancy_stats.known_free_area_m2
                )
                episode_return_m2 += reward
                motion_match = True
                if ideal_path:
                    expected_path_length = np.asarray(expected["path_length_m"], dtype=np.float64)
                    expected_travelled = np.asarray(
                        expected["path_distance_travelled_m"], dtype=np.float64
                    )
                    expected_travel_time = np.asarray(
                        expected["path_travel_time_s"], dtype=np.float64
                    )
                    motion_match = bool(
                        expected.get("motion_model") == IDEAL_PATH_MOTION_MODEL
                        and expected.get("option_status") == option_status
                        and math.isclose(
                            float(expected["option_duration_s"]),
                            option_elapsed_s,
                            rel_tol=0.0,
                            abs_tol=1e-6,
                        )
                        and np.allclose(
                            expected_path_length,
                            option_path_length_m,
                            rtol=0.0,
                            atol=1e-6,
                        )
                        and np.allclose(
                            expected_travelled,
                            option_travelled_distance_m,
                            rtol=0.0,
                            atol=1e-6,
                        )
                        and np.allclose(
                            expected_travel_time,
                            option_travel_time_s,
                            rtol=0.0,
                            atol=1e-6,
                        )
                        and math.isclose(
                            float(expected["coverage_before"]),
                            float(occupancy_stats.coverage),
                            rel_tol=0.0,
                            abs_tol=1e-12,
                        )
                        and math.isclose(
                            float(expected["coverage_after"]),
                            float(next_stats.coverage),
                            rel_tol=0.0,
                            abs_tol=1e-12,
                        )
                        and math.isclose(
                            float(expected["team_area_reward_m2"]),
                            reward,
                            rel_tol=0.0,
                            abs_tol=1e-9,
                        )
                    )
                    source_motion_match &= motion_match
                    presentation_records.append(
                        {
                            "decision_index": decision_index,
                            "plan": plan,
                            "goals": list(goals),
                            "final_status": list(option_status),
                            "start_time_s": physical_time_s - option_elapsed_s,
                        }
                    )
                row = {
                    "scenario_id": scenario.scenario_id,
                    "scenario_sha256": scenario.scenario_sha256,
                    "split": "model_selection_validation",
                    "decision_index": decision_index,
                    "epsilon": 0.0,
                    "explored": bool(selection.exploration_mask[0].detach().cpu()),
                    "selected_matching_columns": columns,
                    "external_actions": actions,
                    "matching_valid": matching_valid,
                    "source_action_match": action_match,
                    "source_motion_match": motion_match,
                    "selected_joint_q": float(selection.selected_joint_q[0].detach().cpu()),
                    "goals_xy": goals,
                    "option_status": option_status,
                    "option_duration_s": option_elapsed_s,
                    "control_intervals": control_intervals,
                    "option_displacement_m": np.linalg.norm(
                        next_physical.root_position_xyz[:, :2] - option_start_xy, axis=1
                    ),
                    "known_free_area_before_m2": occupancy_stats.known_free_area_m2,
                    "known_free_area_after_m2": next_stats.known_free_area_m2,
                    "coverage_before": occupancy_stats.coverage,
                    "coverage_after": next_stats.coverage,
                    "team_area_reward_m2": reward,
                    "cumulative_distance_m": cumulative_distance_m.copy(),
                    "physics_steps_total": session.physics_steps,
                    "motion_model": lifecycle["motion_model"],
                    "ideal_path_speed_mps": lifecycle["ideal_path_speed_mps"],
                    "ideal_pose_update_applied": ideal_pose_update_applied,
                    "path_length_m": option_path_length_m,
                    "path_distance_travelled_m": option_travelled_distance_m,
                    "path_travel_time_s": option_travel_time_s,
                    "euclidean_pose_displacement_m": option_euclidean_displacement_m,
                    "selected_path_unknown_cells": selected_path_unknown_cells,
                    "selected_path_occupied_cells": selected_path_occupied_cells,
                    "nonzero_wheel_target": nonzero_wheel_target,
                }
                decision_rows.append(row)
                _append(decision_stream, row)
                state, candidate_batch, occupancy_stats = next_state, next_batch, next_stats
            final_coverage = float(occupancy_stats.coverage)
            # Ideal-path display interpolation is deliberately deferred until every source
            # RayCaster observation, policy decision, coverage value and reward has reproduced.
            # These zero-time presentation writes therefore cannot enter the scientific replay.
            if ideal_path:
                if len(presentation_records) != source_decision_count:
                    raise RuntimeError("ideal presentation record count does not match source")
                first_plan = presentation_records[0]["plan"]
                session.apply_presentation_planar_poses(
                    target_xy=first_plan.start_xy,
                    target_yaw_rad=first_plan.start_yaw_rad,
                )
                presentation_previous_xy = first_plan.start_xy.copy()
                capture_frame(
                    decision_index=0,
                    goals=[None] * 4,
                    status=["reset"] * 4,
                    simulated_time_s=0.0,
                    presentation_phase="reset",
                )
                for presentation in presentation_records:
                    plan = presentation["plan"]
                    presentation_frames = math.ceil(
                        plan.option_duration_s * spec.encoding_fps / presentation_speedup
                    )
                    if presentation_frames == 0:
                        session.apply_presentation_planar_poses(
                            target_xy=plan.target_xy,
                            target_yaw_rad=plan.target_yaw_rad,
                        )
                        capture_frame(
                            decision_index=int(presentation["decision_index"]),
                            goals=presentation["goals"],
                            status=presentation["final_status"],
                            simulated_time_s=float(presentation["start_time_s"]),
                            presentation_phase="source_boundary",
                        )
                        continue
                    for presentation_index in range(1, presentation_frames + 1):
                        presentation_elapsed_s = min(
                            plan.option_duration_s,
                            presentation_index
                            * presentation_speedup
                            / spec.encoding_fps,
                        )
                        sample = sample_ideal_path_pose(
                            plan,
                            elapsed_s=presentation_elapsed_s,
                        )
                        current = session.apply_presentation_planar_poses(
                            target_xy=sample.target_xy,
                            target_yaw_rad=sample.target_yaw_rad,
                        )
                        presentation_delta = np.linalg.norm(
                            current.root_position_xyz[:, :2] - presentation_previous_xy,
                            axis=1,
                        )
                        max_presentation_step_m = max(
                            max_presentation_step_m,
                            float(presentation_delta.max(initial=0.0)),
                        )
                        presentation_previous_xy = current.root_position_xyz[:, :2].copy()
                        at_boundary = (
                            sample.elapsed_s + 1e-12 >= plan.option_duration_s
                        )
                        capture_frame(
                            decision_index=int(presentation["decision_index"]),
                            goals=presentation["goals"],
                            status=(
                                presentation["final_status"]
                                if at_boundary
                                else [
                                    "idle" if goal is None else "active"
                                    for goal in presentation["goals"]
                                ]
                            ),
                            simulated_time_s=(
                                float(presentation["start_time_s"]) + sample.elapsed_s
                            ),
                            presentation_phase=(
                                "source_boundary"
                                if at_boundary
                                else "interpolated_ideal_path"
                            ),
                        )
            else:
                # The physical capture ordering remains frozen by D-039.
                capture_frame(
                    decision_index=source_decision_count - 1,
                    goals=goals,
                    status=option_status,
                )
        video_stats = writer.close()
    except Exception as exc:
        error_text = f"{type(exc).__name__}: {exc}"
        traceback_text = traceback.format_exc()
        if writer is not None and not writer.closed:
            try:
                writer.abort()
            except Exception as abort_exc:
                error_text += f"; writer abort failed: {type(abort_exc).__name__}: {abort_exc}"

    optimizer_steps_after = None if trainer is None else trainer.updates
    replay_after = None if trainer is None else len(trainer.replay)
    transitions_after = None if trainer is None else trainer.transitions_collected
    inference_map_manifest_path = None
    if inference_map_root is not None:
        inference_map_manifest_path = inference_map_root / "manifest.json"
        _write_json(
            inference_map_manifest_path,
            {
                "schema_version": "inference-map-visualization-v1",
                "semantic_contract": "robot_centric_crops_of_shared_merged_belief",
                "source_map_tensor": "shared map_features free/unknown/occupied/robots",
                "frames": inference_map_rows,
            },
        )
    encoded_contract = bool(
        video_stats is not None
        and video_stats["unique_frame_count"] == len(frame_rows)
        and video_stats["encoded_frame_count"] == len(frame_rows) * spec.duplicate_factor
        and video_stats["video_bytes"] > 0
        and video_stats["frame_archive_bytes"] > 0
    )
    checks = {
        "checkpoint_file_hash_matches_manifest": checkpoint_sha256 == source_checkpoint_sha256,
        "checkpoint_schema_valid": checkpoint_schema_valid,
        "checkpoint_config_matches": checkpoint_config_matches,
        "checkpoint_model_matches_source": checkpoint_model_sha256 == source_summary.get("checkpoint_model_sha256"),
        "checkpoint_probe_reproduced": checkpoint_probe_reproduced,
        "held_out_scenario": scenario.scenario_id in split_metadata["validation_scenario_ids"],
        "decision_count_matches_source": len(decision_rows) == source_decision_count,
        "epsilon_zero": all(row["epsilon"] == 0.0 and not row["explored"] for row in decision_rows),
        "exact_matching_valid": exact_matching_valid,
        "source_actions_reproduced": source_action_match,
        "optimizer_steps_zero": optimizer_steps_before == optimizer_steps_after == 0,
        "replay_mutations_zero": replay_before == replay_after == 0 and transitions_before == transitions_after == 0,
        "explicit_reset_once": session is not None and session.episode_reset_count == 1,
        "reset_tolerances": reset_xy_error_m <= 0.05 and reset_yaw_error_rad <= 0.03,
        "finite_physics": finite_physics,
        "actual_isaac_rgb_nonblank": bool(luminance_std and min(luminance_std) > 1.0),
        "rgb_frames_change": len(set(frame_hashes)) > 1,
        "encoded_artifact_contract": encoded_contract,
        "inference_map_visualizations": (
            inference_map_root is None
            or (
                len(inference_map_rows) == source_decision_count
                and all(
                    row["selected_path_unknown_cells"] == 0
                    and row["selected_path_occupied_cells"] == 0
                    for row in inference_map_rows
                )
            )
        ),
        "external_2d_vendor_environments_zero": True,
    }
    if ideal_path:
        checks.update(
            {
                "source_ideal_motion_reproduced": source_motion_match,
                "wheel_targets_zero": not nonzero_wheel_target,
                "control_intervals_zero": all(
                    int(row["control_intervals"]) == 0 for row in decision_rows
                ),
                "declared_ideal_pose_writes": bool(
                    session is not None
                    and session.ideal_navigation_batch_count > 0
                    and session.ideal_navigation_pose_write_count
                    == 4 * session.ideal_navigation_batch_count
                    and session.ideal_navigation_forward_count
                    == session.ideal_navigation_batch_count
                ),
                "ideal_pose_target_error": max_ideal_pose_target_error_m <= 1e-5,
                "free_only_selected_paths": (
                    selected_path_unknown_cells_total == 0
                    and selected_path_occupied_cells_total == 0
                ),
                "ideal_distance_positive": bool(np.any(cumulative_distance_m > 0.01)),
                "physical_control_displacement_zero": max_control_displacement_m == 0.0,
                "smooth_presentation_steps": max_presentation_step_m <= 0.14,
                "presentation_pose_writes_separate": bool(
                    session is not None
                    and session.presentation_pose_batch_count > 0
                    and session.presentation_pose_write_count
                    == 4 * session.presentation_pose_batch_count
                    and session.presentation_forward_count
                    == session.presentation_pose_batch_count
                ),
            }
        )
    else:
        checks.update(
            {
                "nonzero_wheel_target": nonzero_wheel_target,
                "all_robots_moved": bool(np.all(cumulative_distance_m > 0.01)),
                "no_navigation_teleport": 0.0 < max_control_displacement_m < 0.25,
                "root_pose_teleports_during_navigation_zero": True,
            }
        )
    status = "PASS" if error_text is None and all(checks.values()) else "PARTIAL"
    summary = {
        "schema_version": (
            "terra084-checkpoint-smooth-ideal-path-recording-v1"
            if ideal_path else "terra032-checkpoint-physical-recording-v1"
        ),
        "status": status,
        "task_id": "TERRA-084" if ideal_path else "TERRA-032",
        "recording_id": args.recording_id,
        "scenario_id": scenario.scenario_id,
        "scenario_sha256": scenario.scenario_sha256,
        "source_run_id": source_summary.get("run_id"),
        "checkpoint_path": paths["checkpoint"].as_posix(),
        "checkpoint_sha256": checkpoint_sha256,
        "checkpoint_model_sha256": checkpoint_model_sha256,
        "source_decision_count": source_decision_count,
        "episode_lifecycle": lifecycle,
        "counts": {
            "decisions": len(decision_rows),
            "control_intervals": sum(int(row["control_intervals"]) for row in decision_rows),
            "physics_steps": 0 if session is None else session.physics_steps,
            "explicit_resets": 0 if session is None else session.episode_reset_count,
            "optimizer_steps": 0 if optimizer_steps_after is None else optimizer_steps_after,
            "replay_size": 0 if replay_after is None else replay_after,
            "transitions_collected": 0 if transitions_after is None else transitions_after,
            "unique_rgb_frames": len(frame_rows),
            "encoded_video_frames": 0 if video_stats is None else video_stats["encoded_frame_count"],
            "inference_map_frames": len(inference_map_rows),
            "ideal_navigation_batches": (
                0 if session is None else session.ideal_navigation_batch_count
            ),
            "ideal_navigation_pose_writes": (
                0 if session is None else session.ideal_navigation_pose_write_count
            ),
            "presentation_pose_batches": (
                0 if session is None else session.presentation_pose_batch_count
            ),
            "presentation_pose_writes": (
                0 if session is None else session.presentation_pose_write_count
            ),
        },
        "motion_model": training_config.get("motion_model"),
        "metrics": {
            "initial_coverage": initial_coverage,
            "final_coverage": final_coverage,
            "coverage_gain": None if initial_coverage is None or final_coverage is None else final_coverage - initial_coverage,
            "episode_return_m2": episode_return_m2,
            "cumulative_distance_m": cumulative_distance_m,
            "physical_duration_s": None if ideal_path else physical_time_s,
            "simulated_duration_s": physical_time_s,
            "max_control_displacement_m": max_control_displacement_m,
            "max_ideal_pose_target_error_m": max_ideal_pose_target_error_m,
            "max_presentation_step_m": max_presentation_step_m,
            "selected_path_unknown_cells": selected_path_unknown_cells_total,
            "selected_path_occupied_cells": selected_path_occupied_cells_total,
            "min_frame_luminance_std": None if not luminance_std else min(luminance_std),
            "unique_raw_frame_hashes": len(set(frame_hashes)),
        },
        "reset": {
            "max_xy_error_m": reset_xy_error_m,
            "max_yaw_error_rad": reset_yaw_error_rad,
        },
        "video": video_stats,
        "checks": checks,
        "runtime_counts": {
            "isaac3d_physical_sessions": int(session is not None and not ideal_path),
            "isaac3d_ideal_path_sessions": int(session is not None and ideal_path),
            "external_2d_vendor_environments": 0,
            "root_pose_teleports_during_navigation": (
                0 if session is None else session.ideal_navigation_pose_write_count
            ),
            "presentation_only_root_pose_writes": (
                0 if session is None else session.presentation_pose_write_count
            ),
            "backward_calls": 0,
            "optimizer_step_calls": 0,
        },
        "asset_contract_status": asset_contract["status"],
        "error": error_text,
        "traceback": traceback_text,
    }
    _write_json(result_root / "summary.json", summary)

    if video_stats is not None and camera is not None:
        frame_trace_sha = sha256_file(frame_trace_path)
        decision_trace_sha = sha256_file(decision_trace_path)
        video_manifest = {
            "schema_version": "active-exploration-video-manifest-v1",
            "classification": (
                "held_out_checkpoint_ideal_path_smooth_replay"
                if ideal_path else "held_out_checkpoint_physical_replay"
            ),
            "recording_id": args.recording_id,
            "scenario": {
                "id": scenario.scenario_id,
                "sha256": scenario.scenario_sha256,
                "split": "model_selection_validation",
                "seed": None,
            },
            "source": {
                "run_id": source_summary.get("run_id"),
                "checkpoint_path": paths["checkpoint"].as_posix(),
                "checkpoint_sha256": checkpoint_sha256,
                "checkpoint_model_sha256": checkpoint_model_sha256,
                "training_summary_sha256": sha256_file(paths["source_training_summary"]),
                "validation_decisions_sha256": sha256_file(paths["source_validation_decisions"]),
            },
            "camera": camera.manifest(),
            "encoding": {
                **asdict(spec),
                "duplicate_factor": spec.duplicate_factor,
                "unique_frame_count": video_stats["unique_frame_count"],
                "encoded_frame_count": video_stats["encoded_frame_count"],
                "duration_s": video_stats["encoded_duration_s"],
                "sampling_note": (
                    f"Ideal-path poses are presentation-only interpolated at 30 FPS and "
                    f"{presentation_speedup:g}x simulated-time speed after all source RayCaster "
                    "observations and policy decisions have reproduced."
                    if ideal_path else
                    "Each 15 Hz post-control RGB sample is repeated exactly twice at 30 FPS; "
                    "no interpolation or smoothing."
                ),
            },
            "inference_map_visualization": (
                None
                if inference_map_manifest_path is None
                else {
                    "directory": "inference_maps",
                    "manifest": "inference_maps/manifest.json",
                    "manifest_sha256": sha256_file(inference_map_manifest_path),
                    "frames": len(inference_map_rows),
                    "semantic_contract": "robot_centric_crops_of_shared_merged_belief",
                }
            ),
            "artifacts": {
                "checkpoint_episode.mp4": {
                    "bytes": video_stats["video_bytes"],
                    "sha256": video_stats["video_sha256"],
                },
                "camera_frames.zip": {
                    "bytes": video_stats["frame_archive_bytes"],
                    "sha256": video_stats["frame_archive_sha256"],
                    "entries": video_stats["unique_frame_count"],
                },
                "frame_trace.jsonl": {
                    "bytes": frame_trace_path.stat().st_size,
                    "sha256": frame_trace_sha,
                    "rows": len(frame_rows),
                },
                "decisions.jsonl": {
                    "bytes": decision_trace_path.stat().st_size,
                    "sha256": decision_trace_sha,
                    "rows": len(decision_rows),
                },
                "summary.json": {
                    "bytes": (result_root / "summary.json").stat().st_size,
                    "sha256": sha256_file(result_root / "summary.json"),
                },
            },
            "limitations": (
                [
                    f"This is one {scenario.scenario_id} replay, not a new performance estimate or algorithm comparison.",
                    f"{scenario.scenario_id} was already part of the 60-scenario held-out validation; this is behavioral audit evidence, not an independent test split.",
                    "The overhead camera is evidence-only and is not a policy observation.",
                    "TERRA-078 navigation is a kinematic pose-write ablation, not physical controller evidence.",
                    f"Intermediate RGB uses evidence-only {presentation_speedup:g}x interpolation along the already-validated FREE-only BFS path.",
                    "No intermediate presentation pose is sensed or used by the policy, reward, termination, or source replay.",
                ]
                if ideal_path else
                [
                    f"This is one {scenario.scenario_id} replay, not a new performance estimate or algorithm comparison.",
                    f"{scenario.scenario_id} was already part of the 60-scenario held-out validation; this is behavioral audit evidence, not an independent test split.",
                    "The overhead camera is evidence-only and is not a policy observation.",
                    "RGB is sampled after each 4-step control interval at 15 Hz and repeated without interpolation for 30 FPS delivery.",
                ]
            ),
        }
        _write_json(result_root / "video_manifest.json", video_manifest)
    print(
        json.dumps(
            {
                "status": status,
                "result_root": result_root.as_posix(),
                "counts": summary["counts"],
                "checks": checks,
                "error": error_text,
            },
            sort_keys=True,
            allow_nan=False,
        ),
        flush=True,
    )
    sys.stdout.flush()
    os._exit(0 if status == "PASS" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
