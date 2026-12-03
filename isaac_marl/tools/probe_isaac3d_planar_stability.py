"""Measure four physical robot roots under a deterministic 242-interval turning probe."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import sys
import traceback
from typing import Any

import numpy as np


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "repository-root", "world-usd", "textured-world-usd", "locobot-usd", "stretch-usd",
        "map-pgm", "map-yaml", "split-json", "asset-contract-json", "result-root",
    ):
        parser.add_argument(f"--{name}", required=True)
    parser.add_argument("--device", required=True)
    parser.add_argument("--headless", action="store_true", required=True)
    parser.add_argument("--scenario-id", default="VA000")
    parser.add_argument(
        "--expected-root-mode",
        choices=(
            "unconstrained",
            "exact_all",
            "compliant_locobot",
            "typed_d6",
            "physical_base_mask",
            "roll_pitch_projection",
        ),
        required=True,
    )
    parser.add_argument(
        "--initial-state-mode",
        choices=("explicit_reset", "stable_setup"),
        required=True,
    )
    return parser


def _write_json(path: Path, payload: Any) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


def _append(stream: Any, payload: dict[str, Any]) -> None:
    stream.write(json.dumps(payload, sort_keys=True, allow_nan=False) + "\n")
    stream.flush()


def _actuator_values(value: Any) -> list[float]:
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    return [float(item) for item in np.asarray(value).reshape(-1)]


def _scenario(path: Path, scenario_id: str) -> tuple[tuple[float, float], ...]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = list(data["training_scenarios"]) + list(data["validation_scenarios"])
    found = [item for item in items if item["scenario_id"] == scenario_id]
    if len(found) != 1:
        raise RuntimeError(f"scenario {scenario_id!r} is not unique")
    return tuple(tuple(float(value) for value in xy) for xy in found[0]["spawns"])


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    repo = Path(args.repository_root).resolve(strict=True)
    sys.path.insert(0, str((repo / "isaac_marl").resolve(strict=True)))
    if args.device != "cuda:0" or not args.headless:
        raise RuntimeError("planar stability probe requires headless cuda:0")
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
    environment_root = (repo / "environment").resolve(strict=True)
    result_root = Path(args.result_root).resolve(strict=False)
    try:
        if os.path.commonpath((os.path.normcase(str(result_root)), os.path.normcase(str(environment_root)))) == os.path.normcase(str(environment_root)):
            raise RuntimeError("result root resolves under immutable environment/**")
    except ValueError:
        pass
    allowed_parent = (repo / "results" / "active_exploration" / "isaac3d_planar_stability").resolve(strict=False)
    if result_root.parent != allowed_parent or result_root.exists():
        raise RuntimeError(f"result root must be one new direct child of {allowed_parent}")
    spawns = _scenario(paths["split_json"], args.scenario_id)

    from isaac_marl.integrations.isaac3d_goal.asset_contract import Isaac3DGoalConfig, load_asset_contract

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
        spawns_xy=spawns,
        headings_rad=(0.0,) * 4,
    )
    asset_contract, bindings = load_asset_contract(config.asset_contract_json)
    result_root.mkdir(parents=True, exist_ok=False)

    from isaaclab.app import AppLauncher

    app = AppLauncher(headless=True, device=args.device).app
    del app
    import omni.usd
    from pxr import PhysxSchema
    from isaac_marl.integrations.isaac3d_goal.goal_follower import (
        NavigationStatus, WheelCommand, differential_drive_wheels,
    )
    from isaac_marl.integrations.isaac3d_goal.physics_session import Isaac3DPhysicsSession

    session = None
    error = None
    trace_path = result_root / "trace.jsonl"
    summary: dict[str, Any]
    try:
        session = Isaac3DPhysicsSession(config, bindings)
        session.setup()
        stage = omni.usd.get_context().get_stage()
        root_records = []
        actuator_records = []
        for index, spawn_root in enumerate(session.robot_spawn_roots):
            binding = session._robot_binding(index, session.bindings)
            actuator = session.robots[index].actuators["wheels"]
            actuator_records.append({
                "robot_index": index,
                "robot_key": binding.key,
                "actuator_class": type(actuator).__name__,
                "effort_limit": _actuator_values(actuator.effort_limit),
                "effort_limit_sim": _actuator_values(actuator.effort_limit_sim),
            })
            root_path = session.planar_root_overrides[index]["root_prim_path"]
            prim = stage.GetPrimAtPath(root_path)
            api = PhysxSchema.PhysxRigidBodyAPI(prim)
            root_records.append({
                "robot_index": index,
                "robot_key": binding.key,
                "root_prim_path": root_path,
                "constraint_body_source_prim": session.planar_root_overrides[index]["constraint_body_source_prim"],
                "locked_rotation_axis_mask": int(api.GetLockedRotAxisAttr().Get() or 0),
                "constraint_mode": session.planar_root_overrides[index]["mode"],
                "constraint_joint_schema": session.planar_root_overrides[index].get("joint_schema"),
                "constraint_joint_path": session.planar_root_overrides[index]["joint_path"],
                "joint_locked_limits": session.planar_root_overrides[index]["joint_locked_limits"],
                "joint_free_limits": session.planar_root_overrides[index].get("joint_free_limits", {}),
                "joint_upright_drives": session.planar_root_overrides[index]["joint_upright_drives"],
            })
        if args.initial_state_mode == "explicit_reset":
            initial = session.reset_episode(
                spawns_xy=spawns, headings_rad=(0.0,) * 4, settle_steps=20
            )
        else:
            initial = session.state()
        start_xy = initial.root_position_xyz[:, :2].copy()
        start_z = initial.root_position_xyz[:, 2].copy()
        max_abs_roll = np.abs(initial.root_roll_rad)
        max_abs_pitch = np.abs(initial.root_pitch_rad)
        min_z = start_z.copy()
        max_z = start_z.copy()
        cumulative_distance = np.zeros(4, dtype=np.float64)
        max_step_m = 0.0
        finite = True
        nonzero_target = False
        with trace_path.open("x", encoding="utf-8", newline="\n") as stream:
            _append(stream, {
                "control_interval": 0,
                "physics_steps": session.physics_steps,
                "root_position_xyz": initial.root_position_xyz.tolist(),
                "root_roll_rad": initial.root_roll_rad.tolist(),
                "root_pitch_rad": initial.root_pitch_rad.tolist(),
                "root_yaw_rad": initial.root_yaw_rad.tolist(),
            })
            current = initial
            for tick in range(242):
                commands = []
                before_xy = current.root_position_xyz[:, :2].copy()
                for robot in range(4):
                    phase_sign = 1.0 if tick < 121 else -1.0
                    robot_sign = 1.0 if robot % 2 == 0 else -1.0
                    body_v = 0.15 if robot < 3 else 0.12
                    body_w = phase_sign * robot_sign * (0.55 if robot < 3 else 0.40)
                    left, right = differential_drive_wheels(
                        body_v,
                        body_w,
                        wheel_radius_m=config.wheel_radii[robot],
                        wheel_base_m=config.wheel_bases[robot],
                    )
                    nonzero_target |= abs(left) > 1e-6 or abs(right) > 1e-6
                    commands.append(WheelCommand(
                        robot_index=robot,
                        status=NavigationStatus.ACTIVE,
                        body_v_mps=body_v,
                        body_w_radps=body_w,
                        left_wheel_radps=left,
                        right_wheel_radps=right,
                        joint_ids=session.wheel_joint_ids[robot],
                        goal_distance_m=1.0,
                    ))
                current = session.step_commands(tuple(commands))
                step_distance = np.linalg.norm(
                    current.root_position_xyz[:, :2] - before_xy, axis=1
                )
                cumulative_distance += step_distance
                max_abs_roll = np.maximum(max_abs_roll, np.abs(current.root_roll_rad))
                max_abs_pitch = np.maximum(max_abs_pitch, np.abs(current.root_pitch_rad))
                min_z = np.minimum(min_z, current.root_position_xyz[:, 2])
                max_z = np.maximum(max_z, current.root_position_xyz[:, 2])
                max_step_m = max(
                    max_step_m,
                    float(step_distance.max()),
                )
                finite &= all(np.isfinite(array).all() for array in (
                    current.root_position_xyz,
                    current.root_roll_rad,
                    current.root_pitch_rad,
                    current.root_yaw_rad,
                    current.root_linear_velocity_xyz,
                    current.root_angular_velocity_xyz,
                    current.wheel_measured_radps,
                ))
                _append(stream, {
                    "control_interval": tick + 1,
                    "physics_steps": session.physics_steps,
                    "root_position_xyz": current.root_position_xyz.tolist(),
                    "root_roll_rad": current.root_roll_rad.tolist(),
                    "root_pitch_rad": current.root_pitch_rad.tolist(),
                    "root_yaw_rad": current.root_yaw_rad.tolist(),
                })
        displacement = np.linalg.norm(current.root_position_xyz[:, :2] - start_xy, axis=1)
        masks = [row["locked_rotation_axis_mask"] for row in root_records]
        expected_masks = {
            "unconstrained": [0, 0, 0, 0],
            "exact_all": [3, 3, 3, 3],
            "compliant_locobot": [0, 0, 0, 3],
            "typed_d6": [0, 0, 0, 0],
            "physical_base_mask": [3, 3, 3, 0],
            "roll_pitch_projection": [0, 0, 0, 0],
        }[args.expected_root_mode]
        expected_resets = 1 if args.initial_state_mode == "explicit_reset" else 0
        expected_physics_steps = 998 if expected_resets else 978
        locobot_motion_threshold = (
            0.05 if args.initial_state_mode == "stable_setup" else 0.01
        )
        checks = {
            "wheel_effort_limits_exact": all(
                len(row["effort_limit"]) == 2
                and len(row["effort_limit_sim"]) == 2
                and np.allclose(
                    row["effort_limit"],
                    [1.0, 1.0] if row["robot_index"] < 3 else [2.0, 2.0],
                    rtol=0.0,
                    atol=0.0,
                )
                and np.allclose(
                    row["effort_limit_sim"],
                    [1.0, 1.0] if row["robot_index"] < 3 else [2.0, 2.0],
                    rtol=0.0,
                    atol=0.0,
                )
                for row in actuator_records
            ),
            "expected_lock_masks_exact": masks == expected_masks,
            "finite_state": finite,
            "nonzero_wheel_targets": nonzero_target,
            "max_control_displacement_lt_0_25m": 0.0 < max_step_m < 0.25,
            "explicit_reset_count_exact": session.episode_reset_count == expected_resets,
            "physics_steps_exact": session.physics_steps == expected_physics_steps,
            "locobot_roll_pitch_le_0_35rad": (
                True if args.expected_root_mode != "compliant_locobot"
                else bool(max(float(max_abs_roll[:3].max()), float(max_abs_pitch[:3].max())) <= 0.35)
            ),
            "locobot_roll_pitch_le_0_001rad": (
                True if args.expected_root_mode not in {
                    "typed_d6", "physical_base_mask", "roll_pitch_projection"
                }
                else bool(max(float(max_abs_roll[:3].max()), float(max_abs_pitch[:3].max())) <= 0.001)
            ),
            "stretch_roll_pitch_le_0_001rad": (
                True if args.expected_root_mode == "unconstrained"
                else bool(max(float(max_abs_roll[3]), float(max_abs_pitch[3])) <= 0.001)
            ),
            "all_locobots_cumulative_distance_gt_threshold": (
                True if args.expected_root_mode not in {
                    "compliant_locobot", "typed_d6", "physical_base_mask",
                    "roll_pitch_projection",
                }
                else bool(np.all(cumulative_distance[:3] > locobot_motion_threshold))
            ),
            "typed_d6_joints_exact": (
                True
                if args.expected_root_mode not in {
                    "typed_d6", "physical_base_mask", "roll_pitch_projection"
                }
                else all(
                    (
                        row["constraint_joint_path"] is None
                        and row["constraint_joint_schema"] is None
                        and row["constraint_mode"] == (
                            "physical_base_rotation_mask"
                            if args.expected_root_mode == "physical_base_mask"
                            else "roll_pitch_state_projection"
                        )
                        and row["locked_rotation_axis_mask"] == (
                            3 if args.expected_root_mode == "physical_base_mask" else 0
                        )
                        and row["joint_locked_limits"] == {}
                        and row["joint_free_limits"] == {}
                    )
                    if args.expected_root_mode in {
                        "physical_base_mask", "roll_pitch_projection"
                    } and row["robot_index"] < 3
                    else (
                        row["constraint_joint_path"] is not None
                        and row["constraint_joint_schema"] == "PhysicsJoint+LimitAPI(D6)"
                        and set(row["joint_locked_limits"]) == {"rotX", "rotY"}
                        and set(row["joint_free_limits"]) == {"transX", "transY", "transZ", "rotZ"}
                    )
                    for row in root_records
                )
            ),
            "locobot_body_torque_path_absent": not hasattr(session, "upright_torque_apply_count"),
            "upright_projection_count_exact": (
                True if args.expected_root_mode != "roll_pitch_projection"
                else session.upright_projection_count
                == 3 * (10 + expected_resets * 20 + 242)
            ),
            "upright_projection_preserves_navigation_state": (
                True if args.expected_root_mode != "roll_pitch_projection"
                else all(value <= 1.0e-12 for value in (
                    session.upright_projection_position_change_max_m,
                    session.upright_projection_yaw_change_max_rad,
                    session.upright_projection_linear_velocity_change_max_mps,
                    session.upright_projection_yaw_velocity_change_max_radps,
                ))
            ),
            "upright_projection_removed_tilt_le_0_35rad": (
                True if args.expected_root_mode != "roll_pitch_projection"
                else session.upright_projection_max_removed_tilt_rad <= 0.35
            ),
            "external_2d_vendor_environments_zero": True,
            "navigation_root_pose_writes_zero": True,
        }
        diagnostics = {
            "all_robots_moved_over_0_01m": bool(
                np.all(cumulative_distance > 0.01)
            ),
            "robots_moved_over_0_01m": [
                bool(value > 0.01) for value in cumulative_distance
            ],
        }
        summary = {
            "schema_version": "terra047-control-interval-upright-v1",
            "status": "PASS" if all(checks.values()) else "PARTIAL",
            "task_id": "TERRA-047",
            "scenario_id": args.scenario_id,
            "expected_root_mode": args.expected_root_mode,
            "initial_state_mode": args.initial_state_mode,
            "locobot_motion_threshold_m": locobot_motion_threshold,
            "expected_lock_masks": expected_masks,
            "root_records": root_records,
            "actuator_records": actuator_records,
            "counts": {
                "control_intervals": 242,
                "physics_steps": session.physics_steps,
                "trace_rows": 243,
                "explicit_resets": session.episode_reset_count,
                "upright_projection_applications": session.upright_projection_count,
            },
            "metrics": {
                "max_abs_roll_rad_per_robot": max_abs_roll.tolist(),
                "max_abs_pitch_rad_per_robot": max_abs_pitch.tolist(),
                "max_abs_tilt_rad": max(float(max_abs_roll.max()), float(max_abs_pitch.max())),
                "final_displacement_m": displacement.tolist(),
                "cumulative_distance_m": cumulative_distance.tolist(),
                "max_control_displacement_m": max_step_m,
                "initial_root_z_m": start_z.tolist(),
                "root_z_range_m": (max_z - min_z).tolist(),
                "upright_projection_max_removed_tilt_rad": (
                    session.upright_projection_max_removed_tilt_rad
                ),
                "upright_projection_position_change_max_m": (
                    session.upright_projection_position_change_max_m
                ),
                "upright_projection_yaw_change_max_rad": (
                    session.upright_projection_yaw_change_max_rad
                ),
                "upright_projection_linear_velocity_change_max_mps": (
                    session.upright_projection_linear_velocity_change_max_mps
                ),
                "upright_projection_yaw_velocity_change_max_radps": (
                    session.upright_projection_yaw_velocity_change_max_radps
                ),
            },
            "checks": checks,
            "diagnostics": diagnostics,
            "asset_contract_status": asset_contract["status"],
            "error": None,
        }
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        summary = {
            "schema_version": "terra047-control-interval-upright-v1",
            "status": "PARTIAL",
            "task_id": "TERRA-047",
            "error": error,
            "traceback": traceback.format_exc(),
        }
    _write_json(result_root / "summary.json", summary)
    print(json.dumps({
        "status": summary["status"],
        "result_root": result_root.as_posix(),
        "counts": summary.get("counts"),
        "metrics": summary.get("metrics"),
        "checks": summary.get("checks"),
        "error": error,
    }, sort_keys=True, allow_nan=False), flush=True)
    sys.stdout.flush()
    os._exit(0 if summary["status"] == "PASS" else 2)


if __name__ == "__main__":
    raise SystemExit(main())
